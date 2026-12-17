"""B2: auditable fact/question answer-support evaluation for the 205-question run3 arms."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping, Sequence

from common import (
    FamilyIndex,
    KnownRefExtractor,
    doc_path,
    gt_present_evidence,
    markdown_escape,
    matching_citations,
    metric,
    percent,
)


QUESTION_STATUSES = (
    "fully_supported",
    "partially_supported",
    "unsupported",
    "unjudgeable",
)
FACT_STATUSES = (
    "supported",
    "unsupported_citation",
    "contradicted",
    "unjudgeable",
)

# Archived legacy bucket (qaq-agent/bench-results/analysis/attribution.json,
# bucket ``B5_cited_gt_but_wrong``).  It is *not* the same metric as the
# family-aware ``b5_legacy_bucket`` recomputed here: the legacy bucket matches
# expect_refs at path level, applies the routing-priority gate and does not
# require the GT to be present in ``evidence_refs``.
LEGACY_B5_REFERENCE = {
    "source": "qaq-agent/bench-results/analysis/attribution.json",
    "bucket": "B5_cited_gt_but_wrong",
    "generated_at": "2026-11-30T17:05:02",
    "counts": {"enhanced-modeA": 43, "enhanced-modeB": 41},
    "semantics": (
        "旧 attribute.py 口径：expect_refs 与 citations 均按 path 级比较（剥离锚点，"
        "不做家族回退）；命中 GT 且 judge 判错；且必须先通过 route_ok 路由优先级判定"
        "（A0→A2/A3 记 route_should_ask、A0→A4 记 route_overanswer 等都不算 B5）；"
        "不要求 GT 出现在 evidence_refs 中。"
    ),
}

B2_DEFINITIONS = {
    "fact_supported": "judge.facts.verdict=1，且该题引用（结构化 citations 与答案文本中提取的已知 SourceRef 合并）中至少一条命中 GT expect_refs。",
    "fact_unsupported_citation": "judge.facts.verdict=1，但合并后的引用中没有任何一条命中 GT；不等于没有引用，也不等于语义错误。",
    "fact_contradicted": "judge.facts.verdict=0；沿用 judge-v1 标签，其原始含义包含未覆盖/矛盾/编造。",
    "fact_unjudgeable": "无 GT 标签、缺 judge/facts、judge 出错或 verdict 非法，不能评估引用支撑。",
    "question_fully_supported": "可判定题的全部 facts 均为 supported。",
    "question_partially_supported": "可判定题至少一个 fact supported，且至少一个 fact 非 supported。",
    "question_unsupported": "可判定题没有任何 supported fact。",
    "question_unjudgeable": "缺结果、无 GT refs、缺/空 facts、judge 出错或存在非法 verdict；不按错误答案计。",
    "gt_cited": "合并引用（结构化 citations + 答案文本中提取的已知 SourceRef）中至少一条按 bench.RefMatchedWithFamily 命中 expect_refs。",
    "gt_cited_structured_only": "仅用结构化 citations 判定 GT 命中（与生产 bench 的引用口径一致），用于披露合并记账带来的差异。",
    "gt_present": "evidence_refs 按同一家族口径命中 GT；字段缺失时为 unknown，不推断为缺席。",
    "b5": "GT 在场（true）且 GT 被引用（true）且 judge.correct=0；分母=同时满足 GT 在场/被引且有可用 judge 的题。",
    "b5_legacy_bucket": "附加兼容视图：当前家族口径下的 B5 且 observed action=A0。它**不等于**旧 attribute.py 的 B5_cited_gt_but_wrong（归档 43/41）：旧口径是 path 级 GT 匹配 + route_ok 路由优先级 + 不要求 GT 在 evidence_refs 在场；两者差异见 b5_legacy_compat。",
    "b5_legacy_archived_semantics": "按旧 attribute.py 口径复算的 B5_cited_gt_but_wrong（path 级 GT 匹配 + route_ok 路由优先级），用于与归档 43/41 对齐核对。",
    "ref_strict": "复刻 bench.ScoreResultWithFamily：constrained 用引用子集，其余用 ref_hit；仅 machine 有 GT 题适用（仅用结构化 citations）。",
}

B2_LIMITATIONS = [
    "引用支撑≠语义蕴含：supported 只表示 judge 判该 fact 正确且答案记录了 GT citation，不证明该 citation 在语义上蕴含该 fact；从答案文本提取 SourceRef 也只是字面引用记账，不构成语义蕴含证据。",
    "答案文本 SourceRef 合并：结构化 citations 之外，另从 answer 文本中提取题集已知的 SourceRef（文档路径+可选锚点）并入引用账本；文本提及不等于证据支撑（例如“该文档不应作为依据”也会被记为提及），故同时保留 gt_cited_structured_only 供对照。",
    "judge.facts 没有 fact→citation 对齐字段，因此 fact-level 使用题级“任一 GT citation”代理；同题不同 fact 会共享同一引用支撑信号。fact 分母只含实际观察到的 judge.facts；空 facts 不伪造 fact 行，题级记 unjudgeable。",
    "judge-v1 是同一模型族自评（temperature=0）；verdict=0 在原 prompt 中包含未覆盖、矛盾或编造，本报告按需求沿用 contradicted 标签，但不等同于严格的逻辑矛盾。",
    "unsupported_citation 的精确含义是“合并后的引用里没有记录到 GT citation”；答案仍可能引用了非 GT 证据。",
    "无 expect_refs 的 41 题没有 GT 引用真值，fact/question 均记 unjudgeable，不强行判 unsupported。",
    "家族匹配完整复刻 Go：同文档锚点严格优先；只有严格未命中才允许 alias/duplicate 同族文档回退，因此跨文档家族回退本身不保留锚点约束；conflict/supersede 不并入家族。",
    "evidence_refs 字段缺失时 GT 在场为 unknown，不能断言 B5；citations 字段缺失时没有结构化引用记录，verdict=1 记 unsupported_citation（答案文本引用仍会计入合并账本）。",
    "metrics.ref_hit/ref_strict 保留归档值并与当前 bench.db 家族口径复算值交叉核对；复算不写回原始结果。",
    "B5 主口径按需求只要求 GT 在场、引 GT、judge 错，不附加 A0；旧 B5 bucket 的 A0 条件另列，避免混淆。",
    "b5_legacy_bucket 与归档 43/41 不是同一指标：口径差异（path 级 vs 家族匹配、route_ok 优先级、GT 在场要求）逐项列在 b5_legacy_compat；不得把 43/41 写成 52/49，也不得把 52/49 说成归档值。",
    "question-level 只聚合 judge.facts，不直接使用 judge.correct；因此 fully_supported 仍可能与 judge.correct=0/B5 共存（ModeB 有 1 题），表示要点级支撑与整体判错并存。",
]


def _bool_or_none(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _int_verdict(value: Any) -> int | None:
    if type(value) is int and value in (0, 1):
        return value
    return None


def legacy_routing_bucket(expect: str, actual: str) -> str:
    """Reproduce the archived attribute.py routing-priority classification."""
    if expect == actual:
        return "route_ok"
    if expect == "A1" and actual == "A0":
        return "route_ok"
    if actual == "A0" and expect in ("A2", "A3"):
        return "route_should_ask"
    if actual == "A0" and expect == "A4":
        return "route_overanswer"
    if actual == "A0" and expect == "A1":
        return "route_ok"
    if actual in ("A2", "A3", "A4") and expect == "A0":
        return "route_overcautious"
    if actual in ("A2", "A3", "A4") and expect in ("A1", "A2", "A3"):
        return "route_wrong_grade"
    return "route_other"


def _citation_view(citations: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "source_ref": str(citation.get("source_ref") or ""),
            "domain": citation.get("domain"),
            "resolve": citation.get("resolve"),
        }
        for citation in citations
    ]


def _all_citations_match_gt(
    gt_refs: Sequence[str], citations: Sequence[Mapping[str, Any]], family: FamilyIndex
) -> bool:
    if not citations:
        return False
    for citation in citations:
        cite_ref = str(citation.get("source_ref") or "")
        if not any(family.match(expect_ref, cite_ref).matched for expect_ref in gt_refs):
            return False
    return True


def _merge_citations(
    citations: Sequence[Mapping[str, Any]], answer_text_refs: Sequence[str]
) -> list[dict[str, Any]]:
    """Structured citations first, then source_refs extracted from the answer text."""
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for citation in citations:
        ref = str(citation.get("source_ref") or "")
        if not ref or ref in seen:
            continue
        seen.add(ref)
        merged.append(
            {
                "source_ref": ref,
                "domain": citation.get("domain"),
                "resolve": citation.get("resolve"),
                "origin": "structured_citations",
            }
        )
    for ref in answer_text_refs:
        if not ref or ref in seen:
            continue
        seen.add(ref)
        merged.append(
            {
                "source_ref": ref,
                "domain": None,
                "resolve": None,
                "origin": "answer_text",
            }
        )
    return merged


def evaluate_b2_arm(
    arm: str,
    questions: Mapping[str, Mapping[str, Any]],
    results: Mapping[str, Mapping[str, Any]],
    family: FamilyIndex,
    *,
    generated_at: str,
    provenance: Mapping[str, Any],
    expected_questions: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    if expected_questions is not None and len(questions) != expected_questions:
        raise ValueError(
            f"B2 {arm} question set must contain {expected_questions} rows, got {len(questions)}"
        )
    unknown = sorted(set(results) - set(questions))
    if unknown:
        raise ValueError(f"B2 {arm} has result qids absent from question labels: {unknown[:5]}")

    # Known source_ref universe: every expect_refs document of the question
    # set.  Answer-text references are extracted against this universe only, so
    # the accounting stays anchored to references the evaluation knows about.
    known_docs = sorted(
        {
            doc_path(str(ref))
            for question in questions.values()
            for ref in (question.get("expect_refs") or [])
            if doc_path(str(ref))
        }
    )
    extractor = KnownRefExtractor(known_docs)

    question_rows: list[dict[str, Any]] = []
    fact_rows: list[dict[str, Any]] = []
    for qid, question in questions.items():
        result = results.get(qid)
        gt_refs: list[str] = []
        seen_gt: set[str] = set()
        for value in question.get("expect_refs") or []:
            ref = str(value)
            if ref and ref not in seen_gt:
                seen_gt.add(ref)
                gt_refs.append(ref)
        has_gt = bool(gt_refs)
        result = result or {}
        result_present = qid in results
        action = str(result.get("action") or "").upper()
        answer = str(result.get("answer") or "")

        raw_citations = result.get("citations")
        citations_recorded = isinstance(raw_citations, list)
        citations: list[Mapping[str, Any]] = [
            item
            for item in (raw_citations if citations_recorded else [])
            if isinstance(item, dict)
        ]
        citation_refs = [str(citation.get("source_ref") or "") for citation in citations]

        # Citation accounting: structured citations plus the known source_refs
        # that the answer text mentions.  Text mentions are literal references,
        # not evidence of entailment.
        text_occurrences = extractor.occurrences(answer)
        answer_text_refs: list[str] = []
        for occurrence in text_occurrences:
            ref = occurrence["observed_ref"]
            if ref and ref not in answer_text_refs:
                answer_text_refs.append(ref)
        merged_citations = _merge_citations(citations, answer_text_refs)
        merged_citation_refs = [item["source_ref"] for item in merged_citations]

        gt_citation_matches = (
            matching_citations(gt_refs, merged_citations, family) if has_gt else []
        )
        gt_cited: bool | None = bool(gt_citation_matches) if has_gt else None
        matched_citation_refs = {match["source_ref"] for match in gt_citation_matches}
        non_gt_citation_refs = [
            ref for ref in merged_citation_refs if ref not in matched_citation_refs
        ]
        structured_gt_matches = (
            matching_citations(gt_refs, citations, family) if has_gt else []
        )
        gt_cited_structured_only: bool | None = (
            bool(structured_gt_matches) if has_gt else None
        )

        raw_evidence = result.get("evidence_refs")
        evidence_recorded = isinstance(raw_evidence, list)
        evidence_refs = [str(ref) for ref in raw_evidence] if evidence_recorded else []
        gt_evidence_matches = gt_present_evidence(gt_refs, evidence_refs, family) if has_gt else []
        gt_present: bool | None
        if not has_gt:
            gt_present = None
        elif evidence_recorded:
            gt_present = bool(gt_evidence_matches)
        else:
            gt_present = None
        gt_present_and_cited: bool | None
        if not has_gt:
            gt_present_and_cited = None
        elif gt_present is True and gt_cited is True:
            gt_present_and_cited = True
        elif gt_present is False or gt_cited is False:
            gt_present_and_cited = False
        else:
            gt_present_and_cited = None

        raw_judge = result.get("judge")
        judge = raw_judge if isinstance(raw_judge, dict) else None
        judge_present = judge is not None
        judge_error = str((judge or {}).get("error") or "").strip()
        judge_correct = _int_verdict((judge or {}).get("correct"))
        judge_usable = bool(judge_present and not judge_error and judge_correct is not None)
        raw_facts = (judge or {}).get("facts")
        facts_valid = isinstance(raw_facts, list)
        facts: list[Any] = raw_facts if facts_valid else []

        arm_facts: list[dict[str, Any]] = []
        for index, raw_fact in enumerate(facts):
            fact = raw_fact if isinstance(raw_fact, dict) else {}
            verdict = _int_verdict(fact.get("verdict"))
            if not has_gt:
                status, reason = "unjudgeable", "no_gt_refs"
            elif not judge_present:
                status, reason = "unjudgeable", "missing_judge"
            elif judge_error:
                status, reason = "unjudgeable", "judge_error"
            elif not facts_valid:
                status, reason = "unjudgeable", "invalid_facts"
            elif verdict is None:
                status, reason = "unjudgeable", "invalid_verdict"
            elif verdict == 0:
                status, reason = "contradicted", "judge_verdict_0"
            elif gt_cited:
                status, reason = "supported", "verdict_1_with_gt_citation"
            else:
                status, reason = "unsupported_citation", "verdict_1_without_gt_citation"
            fact_row = {
                "arm": arm,
                "qid": qid,
                "fact_index": index,
                "fact": fact.get("fact"),
                "verdict": verdict,
                "judge_reason": fact.get("reason"),
                "status": status,
                "reason": reason,
                "gt_cited": gt_cited,
                "gt_citation_matches": gt_citation_matches,
                "support_scope": "question_level_any_gt_citation_proxy",
            }
            arm_facts.append(fact_row)
            fact_rows.append(fact_row)

        if not result_present:
            unjudgeable_reasons = ["missing_result"]
        else:
            unjudgeable_reasons = []
            if not has_gt:
                unjudgeable_reasons.append("no_gt_refs")
            if not judge_present:
                unjudgeable_reasons.append("missing_judge")
            elif judge_error:
                unjudgeable_reasons.append("judge_error")
            elif not facts_valid:
                unjudgeable_reasons.append("invalid_facts")
            elif not facts:
                unjudgeable_reasons.append("no_facts")
            elif any(fact["status"] == "unjudgeable" for fact in arm_facts):
                unjudgeable_reasons.append("invalid_fact_verdict")

        fact_counts = Counter(fact["status"] for fact in arm_facts)
        if unjudgeable_reasons:
            question_status = "unjudgeable"
        elif fact_counts["supported"] == len(arm_facts):
            question_status = "fully_supported"
        elif fact_counts["supported"] > 0:
            question_status = "partially_supported"
        else:
            question_status = "unsupported"

        if gt_present_and_cited is True:
            if judge_usable:
                b5: bool | None = judge_correct == 0
            else:
                b5 = None
        elif gt_present_and_cited is False:
            b5 = False
        else:
            # No GT labels or unknown GT presence: B5 is not assertable.
            b5 = None
        b5_legacy_bucket = bool(b5 and action == "A0") if b5 is not None else None
        in_place_unused: bool | None
        if not has_gt or not citations_recorded:
            in_place_unused = None
        else:
            in_place_unused = gt_present is True and gt_cited is False

        # ---- archived (legacy) B5 bucket, recomputed for compatibility ----
        # attribute.py matched expect_refs/citations at path level, applied the
        # routing-priority gate and did not require the GT to be present in
        # evidence_refs.  Recomputing it here keeps the archived 43/41 and the
        # family-aware number side by side without pretending they are equal.
        expect_action = str(
            result.get("expect_action") or question.get("expect_action") or ""
        )
        legacy_route_bucket = legacy_routing_bucket(expect_action, action)
        legacy_gt_paths = {doc_path(ref) for ref in gt_refs if doc_path(ref)}
        legacy_citation_paths = {
            doc_path(str(citation.get("source_ref") or ""))
            for citation in citations
            if doc_path(str(citation.get("source_ref") or ""))
        }
        legacy_path_gt_cited = bool(legacy_gt_paths & legacy_citation_paths)
        judge_wrong = bool(judge_usable and judge_correct == 0)
        legacy_b5 = bool(
            legacy_route_bucket == "route_ok"
            and action == "A0"
            and legacy_path_gt_cited
            and judge_wrong
        )
        # Decomposition of the gap between the archived bucket and the
        # family-aware recomputation.
        legacy_bucket_path_level_no_route = bool(
            action == "A0" and legacy_path_gt_cited and judge_wrong
        )
        legacy_bucket_family_no_route = bool(
            action == "A0" and gt_cited is True and judge_wrong
        )

        archived_metrics = result.get("metrics") if isinstance(result.get("metrics"), dict) else {}
        archived_ref_hit = _bool_or_none(archived_metrics.get("ref_hit"))
        archived_ref_strict = _bool_or_none(archived_metrics.get("ref_strict"))
        archived_ref_applicable = _bool_or_none(archived_metrics.get("ref_applicable"))
        machine_gt = str(question.get("judging") or "") != "rubric" and has_gt
        recomputed_ref_hit: bool | None = None
        recomputed_ref_strict: bool | None = None
        recomputed_machine_ok: bool | None = None
        recomputed_ref_hit_merged: bool | None = None
        recomputed_ref_strict_merged: bool | None = None
        if machine_gt:
            # Production bench computes ref_hit/ref_strict from the structured
            # citations only; the merged view (structured + answer text) is
            # reported separately so the archived cross-check stays faithful.
            recomputed_ref_hit = bool(gt_cited_structured_only)
            subset = _all_citations_match_gt(gt_refs, citations, family)
            recomputed_ref_strict = (
                subset if str(question.get("type") or "") == "constrained" else recomputed_ref_hit
            )
            recomputed_machine_ok = bool(
                recomputed_ref_strict and judge_usable and judge_correct == 1
            )
            recomputed_ref_hit_merged = bool(gt_cited)
            subset_merged = _all_citations_match_gt(gt_refs, merged_citations, family)
            recomputed_ref_strict_merged = (
                subset_merged
                if str(question.get("type") or "") == "constrained"
                else recomputed_ref_hit_merged
            )
        ref_hit_matches_archived = (
            archived_ref_hit == recomputed_ref_hit
            if archived_ref_applicable is True
            and archived_ref_hit is not None
            and recomputed_ref_hit is not None
            else None
        )
        ref_strict_matches_archived = (
            archived_ref_strict == recomputed_ref_strict
            if archived_ref_applicable is True
            and archived_ref_strict is not None
            and recomputed_ref_strict is not None
            else None
        )

        question_row = {
            "arm": arm,
            "qid": qid,
            "status": question_status,
            "unjudgeable_reasons": unjudgeable_reasons,
            "type": question.get("type"),
            "judging": question.get("judging"),
            "split": question.get("split"),
            "expect_action": question.get("expect_action"),
            "actual_action": action,
            "result_present": result_present,
            "result_error": result.get("error") or "",
            "answer_chars": len(answer),
            "judge_present": judge_present,
            "judge_usable": judge_usable,
            "judge_error": judge_error,
            "judge_correct": judge_correct,
            "facts_total": len(arm_facts),
            "fact_counts": {status: fact_counts[status] for status in FACT_STATUSES},
            "has_gt_refs": has_gt,
            "gt_refs": gt_refs,
            "citations_recorded": citations_recorded,
            "citation_count": len(citations),
            "citation_refs": citation_refs,
            "citations": _citation_view(citations),
            "answer_text_ref_count": len(answer_text_refs),
            "answer_text_refs": answer_text_refs,
            "merged_citation_count": len(merged_citations),
            "merged_citation_refs": merged_citation_refs,
            "merged_citations": merged_citations,
            "non_gt_citation_refs": non_gt_citation_refs,
            "gt_cited": gt_cited,
            "gt_cited_structured_only": gt_cited_structured_only,
            "gt_citation_matches": gt_citation_matches,
            "evidence_refs_recorded": evidence_recorded,
            "evidence_refs": evidence_refs,
            "gt_present": gt_present,
            "gt_evidence_matches": gt_evidence_matches,
            "gt_present_and_cited": gt_present_and_cited,
            "in_place_unused": in_place_unused,
            "b5": b5,
            "b5_legacy_bucket": b5_legacy_bucket,
            "legacy_route_bucket": legacy_route_bucket,
            "legacy_path_gt_cited": legacy_path_gt_cited,
            "legacy_b5_archived_semantics": legacy_b5,
            "legacy_b5_path_level_no_route": legacy_bucket_path_level_no_route,
            "legacy_b5_family_no_route": legacy_bucket_family_no_route,
            "archived_metrics_present": bool(archived_metrics),
            "archived_ref_applicable": archived_ref_applicable,
            "archived_ref_hit": archived_ref_hit,
            "archived_ref_strict": archived_ref_strict,
            "recomputed_ref_hit": recomputed_ref_hit,
            "recomputed_ref_strict": recomputed_ref_strict,
            "recomputed_ref_hit_merged": recomputed_ref_hit_merged,
            "recomputed_ref_strict_merged": recomputed_ref_strict_merged,
            "recomputed_machine_ok": recomputed_machine_ok,
            "ref_hit_matches_archived": ref_hit_matches_archived,
            "ref_strict_matches_archived": ref_strict_matches_archived,
        }
        question_rows.append(question_row)

    question_counts = Counter(row["status"] for row in question_rows)
    fact_counts = Counter(row["status"] for row in fact_rows)
    judgeable_den = len(question_rows) - question_counts["unjudgeable"]
    metrics = {
        name: metric(question_counts[name], len(question_rows), B2_DEFINITIONS[f"question_{name}"])
        for name in QUESTION_STATUSES
    }
    judgeable_metrics = {
        name: metric(question_counts[name], judgeable_den, f"可判定题内 {name} 占比；分母=全部题-unjudgeable。")
        for name in QUESTION_STATUSES
        if name != "unjudgeable"
    }
    fact_metrics = {
        name: metric(fact_counts[name], len(fact_rows), B2_DEFINITIONS[f"fact_{name}"])
        for name in FACT_STATUSES
    }

    gt_rows = [row for row in question_rows if row["has_gt_refs"]]
    b5_candidates = [row for row in question_rows if row["gt_present_and_cited"] is True]
    b5_den_rows = [row for row in b5_candidates if row["judge_usable"]]
    b5_rows = [row for row in question_rows if row["b5"] is True]
    b5_by_status = Counter(row["status"] for row in b5_rows)
    machine_rows = [row for row in question_rows if row["recomputed_ref_hit"] is not None]
    support_by_ref_strict: dict[str, dict[str, int]] = {}
    support_by_ref_hit: dict[str, dict[str, int]] = {}
    for status in QUESTION_STATUSES:
        support_by_ref_strict[status] = {
            "true": sum(row["status"] == status and row["recomputed_ref_strict"] is True for row in question_rows),
            "false": sum(row["status"] == status and row["recomputed_ref_strict"] is False for row in question_rows),
            "N/A": sum(row["status"] == status and row["recomputed_ref_strict"] is None for row in question_rows),
        }
        support_by_ref_hit[status] = {
            "true": sum(row["status"] == status and row["recomputed_ref_hit"] is True for row in question_rows),
            "false": sum(row["status"] == status and row["recomputed_ref_hit"] is False for row in question_rows),
            "N/A": sum(row["status"] == status and row["recomputed_ref_hit"] is None for row in question_rows),
        }

    # ---- legacy B5 compatibility block (archived vs recomputed) ----
    legacy_archived_count = sum(
        row["legacy_b5_archived_semantics"] is True for row in question_rows
    )
    legacy_path_no_route = sum(
        row["legacy_b5_path_level_no_route"] is True for row in question_rows
    )
    legacy_family_no_route = sum(
        row["legacy_b5_family_no_route"] is True for row in question_rows
    )
    legacy_bucket_count = sum(
        row["b5_legacy_bucket"] is True for row in question_rows
    )
    legacy_reference = LEGACY_B5_REFERENCE["counts"].get(
        "enhanced-modeA" if arm == "ModeA" else "enhanced-modeB"
    )
    b5_legacy_compat = {
        "archived_legacy_bucket": {
            "source": LEGACY_B5_REFERENCE["source"],
            "bucket": LEGACY_B5_REFERENCE["bucket"],
            "count": legacy_reference,
            "semantics": LEGACY_B5_REFERENCE["semantics"],
        },
        "recomputed_archived_semantics": {
            "count": legacy_archived_count,
            "matches_archived": legacy_archived_count == legacy_reference,
        },
        "recomputed_family_aware_a0_bucket": {
            "count": legacy_bucket_count,
            "field": "b5_legacy_bucket",
            "semantics": B2_DEFINITIONS["b5_legacy_bucket"],
        },
        "delta_decomposition": {
            "archived_legacy_semantics": legacy_archived_count,
            "plus_route_priority_gate_removed": legacy_path_no_route,
            "plus_family_matching_applied": legacy_family_no_route,
            "plus_gt_presence_required": legacy_bucket_count,
            "delta_route_priority": legacy_path_no_route - legacy_archived_count,
            "delta_family_matching": legacy_family_no_route - legacy_path_no_route,
            "delta_gt_presence": legacy_bucket_count - legacy_family_no_route,
            "note": (
                "b5_legacy_bucket（家族口径）与归档 B5_cited_gt_but_wrong（43/41）不是同一指标："
                "差异来自 path 级 vs 家族匹配、route_ok 路由优先级、GT 在场要求三项。"
            ),
        },
        "do_not_conflate": (
            f"归档值 {legacy_reference} 与本复算 {legacy_bucket_count} 不可互换；"
            "报告与结论中不得把归档 43/41 写成家族口径复算值。"
        ),
    }

    summary = {
        "arm": arm,
        "generated_at": generated_at,
        "inputs": provenance,
        "family": family.provenance(),
        "definitions": B2_DEFINITIONS,
        "coverage": {
            "questions": len(question_rows),
            "result_rows": len(results),
            "missing_results": sum(not row["result_present"] for row in question_rows),
            "with_gt_refs": len(gt_rows),
            "without_gt_refs": len(question_rows) - len(gt_rows),
            "judge_present": sum(row["judge_present"] for row in question_rows),
            "judge_usable": sum(row["judge_usable"] for row in question_rows),
            "empty_or_missing_facts": sum(not row["facts_total"] for row in question_rows),
            "citations_recorded": sum(row["citations_recorded"] for row in question_rows),
            "citations_missing": sum(not row["citations_recorded"] for row in question_rows),
            "evidence_refs_recorded": sum(row["evidence_refs_recorded"] for row in question_rows),
            "evidence_refs_missing": sum(not row["evidence_refs_recorded"] for row in question_rows),
            "facts_total": len(fact_rows),
            "known_source_ref_universe": len(known_docs),
            "rows_with_answer_text_refs": sum(
                bool(row.get("answer_text_refs")) for row in question_rows
            ),
            "answer_text_ref_instances": sum(
                len(row.get("answer_text_refs") or []) for row in question_rows
            ),
            "rows_where_merged_gt_cited_differs": sum(
                row["gt_cited"] is not None
                and row["gt_cited_structured_only"] is not None
                and row["gt_cited"] != row["gt_cited_structured_only"]
                for row in question_rows
            ),
        },
        "question_status": {
            "counts": {status: question_counts[status] for status in QUESTION_STATUSES},
            "rates_all_questions": {
                status: metrics[status]["rate"] for status in QUESTION_STATUSES
            },
            "rates_judgeable_questions": {
                status: (
                    judgeable_metrics[status]["rate"]
                    if status in judgeable_metrics
                    else None
                )
                for status in QUESTION_STATUSES
            },
            "judgeable_denominator": judgeable_den,
        },
        "fact_status": {
            "counts": {status: fact_counts[status] for status in FACT_STATUSES},
            "rates_all_facts": {status: fact_metrics[status]["rate"] for status in FACT_STATUSES},
        },
        "gt_flow": {
            "gt_cited": sum(row["gt_cited"] is True for row in gt_rows),
            "gt_not_cited": sum(row["gt_cited"] is False for row in gt_rows),
            "gt_cited_structured_only": sum(
                row["gt_cited_structured_only"] is True for row in gt_rows
            ),
            "gt_present": sum(row["gt_present"] is True for row in gt_rows),
            "gt_absent": sum(row["gt_present"] is False for row in gt_rows),
            "gt_presence_unknown": sum(row["gt_present"] is None for row in gt_rows),
            "gt_present_and_cited": len(b5_candidates),
            "in_place_unused": sum(row["in_place_unused"] is True for row in question_rows),
            "b5_denominator": len(b5_den_rows),
            "b5": len(b5_rows),
            "b5_rate": metric(len(b5_rows), len(b5_den_rows), B2_DEFINITIONS["b5"])["rate"],
            "b5_candidate_without_usable_judge": len(b5_candidates) - len(b5_den_rows),
            "b5_legacy_bucket": legacy_bucket_count,
            "b5_legacy_compat": b5_legacy_compat,
            "b5_by_question_status": {
                status: b5_by_status[status] for status in QUESTION_STATUSES
            },
            "b5_qids": [row["qid"] for row in b5_rows],
        },
        "metrics_cross_check": {
            "machine_gt_rows": len(machine_rows),
            "archived_ref_hit_true": sum(row["archived_ref_hit"] is True for row in machine_rows),
            "recomputed_ref_hit_true": sum(row["recomputed_ref_hit"] is True for row in machine_rows),
            "archived_ref_strict_true": sum(row["archived_ref_strict"] is True for row in machine_rows),
            "recomputed_ref_strict_true": sum(row["recomputed_ref_strict"] is True for row in machine_rows),
            "recomputed_ref_hit_true_merged": sum(
                row["recomputed_ref_hit_merged"] is True for row in machine_rows
            ),
            "recomputed_ref_strict_true_merged": sum(
                row["recomputed_ref_strict_merged"] is True for row in machine_rows
            ),
            "ref_hit_mismatches": sum(row["ref_hit_matches_archived"] is False for row in machine_rows),
            "ref_strict_mismatches": sum(row["ref_strict_matches_archived"] is False for row in machine_rows),
            "ref_hit_comparison_na": sum(row["ref_hit_matches_archived"] is None for row in machine_rows),
            "ref_strict_comparison_na": sum(row["ref_strict_matches_archived"] is None for row in machine_rows),
            "support_by_recomputed_ref_strict": support_by_ref_strict,
            "support_by_recomputed_ref_hit": support_by_ref_hit,
            "note": (
                "ref_hit/ref_strict 复算只使用结构化 citations（与生产 bench 口径一致）；"
                "合并答案文本引用后的口径单列在 *_merged 字段。"
            ),
        },
        "limitations": B2_LIMITATIONS,
        "artifacts": {
            "per_question_json": f"b2-{arm}-per-question.json",
            "per_question_csv": f"b2-{arm}-per-question.csv",
            "facts_jsonl": f"b2-{arm}-facts.jsonl",
            "facts_csv": f"b2-{arm}-facts.csv",
            "arm_summary_json": f"b2-{arm}-summary.json",
        },
    }
    return summary, question_rows, fact_rows


def combine_b2_summaries(
    arm_summaries: Mapping[str, Mapping[str, Any]], generated_at: str
) -> dict[str, Any]:
    if set(arm_summaries) != {"ModeA", "ModeB"}:
        raise ValueError("B2 combined summary requires exactly ModeA and ModeB")
    mode_a, mode_b = arm_summaries["ModeA"], arm_summaries["ModeB"]
    paired = {
        "question_count_delta_B_minus_A": {
            status: mode_b["question_status"]["counts"][status]
            - mode_a["question_status"]["counts"][status]
            for status in QUESTION_STATUSES
        },
        "fact_count_delta_B_minus_A": {
            status: mode_b["fact_status"]["counts"][status]
            - mode_a["fact_status"]["counts"][status]
            for status in FACT_STATUSES
        },
        "b5_delta_B_minus_A": mode_b["gt_flow"]["b5"] - mode_a["gt_flow"]["b5"],
        "recomputed_ref_strict_true_delta_B_minus_A": (
            mode_b["metrics_cross_check"]["recomputed_ref_strict_true"]
            - mode_a["metrics_cross_check"]["recomputed_ref_strict_true"]
        ),
        "note": "描述性配对差分，不是显著性检验，也不改变历史 run3 结论。",
    }
    return {
        "schema_version": "answer-quality-b2-v1",
        "generated_at": generated_at,
        "definitions": B2_DEFINITIONS,
        "arms": arm_summaries,
        "paired_B_minus_A": paired,
        "limitations": B2_LIMITATIONS,
        "artifacts": {
            "summary_json": "b2-summary.json",
            "summary_md": "b2-summary.md",
            "modeA_summary_json": "b2-ModeA-summary.json",
            "modeB_summary_json": "b2-ModeB-summary.json",
        },
    }


def render_b2_markdown(summary: Mapping[str, Any]) -> str:
    lines = [
        "# B2 答案支撑度评测（205 题 baseline run3）",
        "",
        f"- generated_at: `{summary['generated_at']}`",
        "- 数据: `full-enhanced-modeA.jsonl` / `full-enhanced-modeB.jsonl`；GT 来自 `bench-questions-v0.jsonl`。",
        "- 家族: `bench.db` alias/duplicate 连通分量；同文档锚点严格优先，strict miss 后才走同族回退。",
        "",
        "> **引用支撑≠语义蕴含。** 本报告是 judge verdict 与 citation 记账的交叉视图，不是逐句 NLI 或人工语义标注。",
        "",
    ]
    for arm in ("ModeA", "ModeB"):
        item = summary["arms"][arm]
        coverage = item["coverage"]
        lines.extend(
            [
                f"## {arm}",
                "",
                f"- 覆盖: {coverage['questions']} 题；有 GT {coverage['with_gt_refs']}，无 GT {coverage['without_gt_refs']}；facts {coverage['facts_total']}。",
                f"- 字段: citations 缺失 {coverage['citations_missing']}；evidence_refs 缺失 {coverage['evidence_refs_missing']}；空/缺 facts {coverage['empty_or_missing_facts']}。",
                "",
                "### Question-level",
                "",
                "| 状态 | Count | /全部205 | /可判定 |",
                "|---|---:|---:|---:|",
            ]
        )
        for status in QUESTION_STATUSES:
            lines.append(
                f"| {status} | {item['question_status']['counts'][status]} | "
                f"{percent(item['question_status']['rates_all_questions'][status])} | "
                f"{percent(item['question_status']['rates_judgeable_questions'][status])} |"
            )
        lines.extend(
            [
                "",
                "### Fact-level",
                "",
                "| 状态 | Count | /全部facts |",
                "|---|---:|---:|",
            ]
        )
        for status in FACT_STATUSES:
            lines.append(
                f"| {status} | {item['fact_status']['counts'][status]} | "
                f"{percent(item['fact_status']['rates_all_facts'][status])} |"
            )
        flow = item["gt_flow"]
        cross = item["metrics_cross_check"]
        compat = flow["b5_legacy_compat"]
        lines.extend(
            [
                "",
                "### GT / B5 / ref 交叉",
                "",
                f"- GT cited（合并引用）: **{flow['gt_cited']}**（仅结构化 citations: **{flow['gt_cited_structured_only']}**）；GT present: **{flow['gt_present']}**；presence unknown: **{flow['gt_presence_unknown']}**；在场未用: **{flow['in_place_unused']}**。",
                f"- B5: **{flow['b5']}/{flow['b5_denominator']} = {percent(flow['b5_rate'])}**。",
                f"- B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **{compat['archived_legacy_bucket']['count']}**；按归档语义复算 = **{compat['recomputed_archived_semantics']['count']}**（一致={compat['recomputed_archived_semantics']['matches_archived']}）；家族口径 A0 bucket `b5_legacy_bucket` = **{compat['recomputed_family_aware_a0_bucket']['count']}**。两者口径不同，不可互换。",
                f"- 差异分解（归档 → 去掉 route_ok 优先级 → 家族匹配 → 再要求 GT 在场）："
                f"**{compat['delta_decomposition']['archived_legacy_semantics']} → "
                f"{compat['delta_decomposition']['plus_route_priority_gate_removed']} → "
                f"{compat['delta_decomposition']['plus_family_matching_applied']} → "
                f"{compat['delta_decomposition']['plus_gt_presence_required']}**。",
                f"- B5 by question status: `{flow['b5_by_question_status']}`。",
                f"- machine GT ref_hit: archived **{cross['archived_ref_hit_true']}** vs recomputed **{cross['recomputed_ref_hit_true']}**；mismatch **{cross['ref_hit_mismatches']}**。",
                f"- machine GT ref_strict: archived **{cross['archived_ref_strict_true']}** vs recomputed **{cross['recomputed_ref_strict_true']}**；mismatch **{cross['ref_strict_mismatches']}**。",
                f"- 合并答案文本引用后的 ref_hit/ref_strict true: **{cross['recomputed_ref_hit_true_merged']}** / **{cross['recomputed_ref_strict_true_merged']}**（仅记账口径变化，非语义蕴含）。",
                "",
            ]
        )
    lines.extend(["## Mode B − Mode A（描述性）", ""])
    for key, value in summary["paired_B_minus_A"].items():
        if key == "note":
            continue
        lines.append(f"- {key}: `{value}`")
    lines.extend(["", "## 口径与局限", ""])
    lines.extend(f"- {item}" for item in summary["limitations"])
    lines.append("")
    return "\n".join(lines)
