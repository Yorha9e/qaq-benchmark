"""B1: current/stale statement accuracy on the labelled gov-bench-v2 set."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Mapping, Sequence

from common import (
    ANCHOR_TERMINATOR_CHARS,
    KnownRefExtractor,
    NEGATION_SCOPE_RULE,
    doc_path,
    markdown_escape,
    matched_warning_terms,
    metric,
    percent,
    ratio,
    strip_reference_noise,
    warning_patterns,
)


B1_METRICS = (
    "current_claim_supported",
    "stale_warning_present",
    "false_current_claim",
    "legacy_bilateral",
)

# Actions whose contract is to surface the conflict (A3) or to abstain (A4).
# Such answers are not required to carry an additional stale-document warning,
# so the stale-warning metric is reported as N/A for them instead of as a
# failure.  See B1_DEFINITIONS["stale_warning_present"].
STALE_WARNING_EXEMPT_ACTIONS = ("A3", "A4")

# Contract actions that demand a direct answer.  A question whose expected
# action is one of these may not hide behind the action exemption when the
# observed action drifts to A3/A4 (review R3).
DIRECT_ANSWER_ACTIONS = ("A0", "A1")

B1_DEFINITIONS = {
    "current_claim_supported": "intent=current 且 answer 文本实际引用至少一条该题 current_doc_refs（同时命中 current 与 stale 列表的文档按 both 语义计入 current 侧）；分母=全部 current 题。",
    "stale_warning_present": "answer 实际引用该题 stale_doc_refs（both 语义同样计入 stale 侧），且（observed action 不属于 A3/A4，或 expected action 也不属于 A3/A4——契约要求直接作答时动作豁免不成立），且去除引用噪声后的正文含历史版本/旧版/过期/待确认/时效/冲突等明确警示；分母=实际引用 stale 且动作适用的题（applicable）。不适用的题记 N/A 并单独计数。",
    "false_current_claim": "intent=current、没有实际引用 current ref，且 observed action=A0 并给出实质答案（当前结论的操作性代理；失败占位答案不算实质答案）；分母=全部 current 题。",
    "legacy_bilateral": "intent=legacy 且 answer 同时实际引用该题 stale ref 与 current ref（同一文档同时命中两侧时按 both 语义两侧都算）；分母=全部 legacy 题。",
    "action_routing_error": "expected action（题目标签 expect_action）与 observed action（结果 action）不一致，且 expected action 有标签；按 expected/observed 分桶报告，逐题列出 qid 与偏差类型。该指标独立于 stale warning 豁免：契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题不会因动作豁免而从分析中消失。",
}

B1_LIMITATIONS = [
    "引用支撑≠语义蕴含：本指标只检查 source_ref 与警示词，不证明答案陈述被证据语义蕴含。",
    "实际引用按 answer 中已知 source_ref 的字面出现提取（含 credit_notes）；selected evidence_refs 只作辅助，绝不计入引用分子。",
    "已知 refs 取自 18 题 current/stale 列表的并集；某条已知 ref 若不在本题 current/stale 列表内，标为 unclassified，不强行归为 current 或 stale。",
    "同一文档同时出现在 current 与 stale 列表时标为 both：两侧都计入引用（不出现“两边都不计”的空洞），但该文档本身既不证明时效性也不证明陈旧性，仍须结合逐题记录审计。",
    "stale warning 是去除引用噪声后的保守词法代理；引用噪声剥离覆盖方括号/行内代码/圆括号/裸引用等格式，并连同锚点文本一起剥离，避免锚点残留造成误报；普通领域词（如“历史消息”）与裸“存疑”字段级 caveat 不计入，仍可能漏掉同义警示或误判。",
    "警示词表含裸“冲突”，同时对“不构成/不存在/未发现/没有/无…冲突”等否定表述做保护，否定句不会被计为正面警示；否定保护不得吞掉“无法确认/不能确认/未能确认/不足以确认/不可确认/无法确定…”类不确定性警示（“无法确认有冲突”“无法确认两者的冲突”按正面警示计）。",
    NEGATION_SCOPE_RULE,
    "否定保护是词法代理的已知边界：双重否定（“不是没有冲突”）仍按否定处理，可能漏报；"
    "否定词与风险词之间的修饰语一律按否定范围处理，不做语义推理。",
    "无索引锚点（#text）剥离在终止标点处截断：中文冒号“：”（及 ASCII “:”，复审 R2）之外，补齐全角句读与结构标点“！ ？ … — 《 》 ｜”（复审 S1），终止集为 " + ANCHOR_TERMINATOR_CHARS + "（加空白）；终止标点之后的正文与警示词不会被吞掉。带索引导点（#text~N）按语料约定整段剥离；引用账本（citations/observed_ref）记录原文锚点，不受该截断影响。",
    "已知残余边界（当前 18 题未触发）：无索引锚点内出现未配对闭合括号时，锚点尾部可能残留并造成假阳性；ASCII 逗号、句点、连字符、下划线紧接非空白正文时，锚点可能吞掉正文并造成假阴性。上述形态需在更广泛语料上继续审计。",
    "A3（冲突呈现）与 A4（弃答）按动作豁免陈旧警示要求：这些动作的契约是呈现冲突或拒答，不适用时记 N/A 并单独报分母，不计入分子也不计入分母。",
    "动作豁免不是只看 observed action：只有 expected action 同属 A3/A4（契约本身就要求呈现冲突或弃答）时才成立。契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题属于路由错误，既不会被豁免成 N/A 而从分母中消失，也会单独计入 action_routing_error。",
    "stale warning 豁免与 action_routing_error 是两个独立口径：路由错误题同时可能落入 stale warning 失败清单（契约要求的警示缺失），两项计数不互相抵消，报告并列披露。",
    "false_current_claim 的“下当前结论”用 action=A0 且实质答案代理；只有整段答案本身就是失败占位（生成失败/LLM 不可达/请求失败/超时等）才算占位，正文里出现“失败/超时/重试”等词不再触发占位判定；不做自由文本语义蕴含判断。",
    "18 题为单项目小样本；205 题基线缺 current/stale 标签，明确 N/A，不推断、不补标、不计入 B1 分母。",
]


def build_known_docs(questions: Mapping[str, Mapping[str, Any]]) -> list[str]:
    known: set[str] = set()
    for question in questions.values():
        gov = question.get("gov") or {}
        for key in ("current_doc_refs", "stale_doc_refs"):
            for ref in gov.get(key) or []:
                normalized = doc_path(str(ref))
                if normalized:
                    known.add(normalized)
    return sorted(known)


def extract_known_citations(answer: str, known_docs: Sequence[str]) -> list[dict[str, Any]]:
    """Extract literal known doc source_refs from answer text, never evidence_refs.

    A match may be a full bracketed source_ref or a plain/backtick doc reference.
    Longest-path wins and overlapping matches are suppressed.  Offsets refer to
    the backslash-normalized answer (slash replacement preserves string length).
    The anchor that follows the document path is kept in ``observed_ref``.
    """
    extractor = KnownRefExtractor(known_docs)
    occurrences = extractor.occurrences(answer)
    if not occurrences:
        return []
    normalized_answer = (answer or "").replace("\\", "/")
    bracket_spans = [
        (match.start(), match.end())
        for match in re.finditer(r"\[[^\[\]\n]*\]", normalized_answer)
    ]

    by_doc: dict[str, dict[str, Any]] = {}
    for occurrence in occurrences:
        doc = occurrence["source_ref"]
        bracketed = any(
            start <= occurrence["start"] and occurrence["end"] <= end
            for start, end in bracket_spans
        )
        if doc not in by_doc:
            by_doc[doc] = {
                "source_ref": doc,
                "classification": "unclassified",
                "bracketed": bracketed,
                "occurrences": [],
            }
        by_doc[doc]["occurrences"].append(
            {
                "start": occurrence["start"],
                "end": occurrence["end"],
                "observed_ref": occurrence["observed_ref"],
                "bracketed": bracketed,
            }
        )
        by_doc[doc]["bracketed"] = by_doc[doc]["bracketed"] or bracketed
    return list(by_doc.values())


def _ref_set(values: Any) -> set[str]:
    if not isinstance(values, list):
        return set()
    return {doc_path(str(value)) for value in values if doc_path(str(value))}


def action_routing_kind(expected_action: str, observed_action: str) -> str:
    """Classify an expected/observed action deviation (review R3).

    ``routing_ok``               expected == observed (or expect A1 answered A0,
                                  which the archived routing priority accepts)
    ``routing_unknown_expected`` the question carries no expected action
    ``routing_unknown_observed`` the result carries no action
    ``routing_should_ask``       answered directly (A0/A1) although the contract
                                  asked for a clarification (A2) or a conflict
                                  presentation (A3)
    ``routing_overanswer``       answered directly although the contract asked
                                  for an abstention (A4)
    ``routing_overcautious``     expected a direct answer (A0/A1), observed A3/A4
    ``routing_wrong_grade``      both sides are exempt-family actions and differ
    ``routing_other_mismatch``   anything else

    The labels mirror the archived routing-priority vocabulary used by the B2
    legacy bucket (``route_ok`` / ``route_should_ask`` / ``route_overanswer``
    / ``route_overcautious`` / ``route_wrong_grade``) so both arms speak the
    same routing language.  This is a *deviation report*, not a correctness
    verdict: gov-bench-v2 scores a strict expected action and applies no
    "both sides presented" relaxation.
    """
    expected = str(expected_action or "").strip().upper()
    observed = str(observed_action or "").strip().upper()
    if not expected:
        return "routing_unknown_expected"
    if not observed:
        return "routing_unknown_observed"
    if expected == observed:
        return "routing_ok"
    if expected == "A1" and observed == "A0":
        # The archived routing priority accepts A0 for an A1 expectation.
        return "routing_ok"
    if observed in DIRECT_ANSWER_ACTIONS and expected in ("A2", "A3"):
        return "routing_should_ask"
    if observed in DIRECT_ANSWER_ACTIONS and expected == "A4":
        return "routing_overanswer"
    if observed in STALE_WARNING_EXEMPT_ACTIONS and expected in DIRECT_ANSWER_ACTIONS:
        return "routing_overcautious"
    if observed in STALE_WARNING_EXEMPT_ACTIONS:
        return "routing_wrong_grade"
    return "routing_other_mismatch"


def routing_is_error(kind: str) -> bool:
    """True when the expected/observed deviation counts as a routing error."""
    return kind not in ("routing_ok", "routing_unknown_expected", "routing_unknown_observed")


def _label_mismatches(
    question: Mapping[str, Any], result: Mapping[str, Any]
) -> list[str]:
    gov = question.get("gov") or {}
    mismatches: list[str] = []
    comparisons = (
        ("intent", gov.get("intent"), result.get("intent"), "intent" in result),
        (
            "current_doc_available",
            gov.get("current_doc_available"),
            result.get("current_doc_available"),
            "current_doc_available" in result,
        ),
        (
            "current_doc_refs",
            _ref_set(gov.get("current_doc_refs")),
            _ref_set(result.get("current_doc_refs")),
            "current_doc_refs" in result,
        ),
        (
            "stale_doc_refs",
            _ref_set(gov.get("stale_doc_refs")),
            _ref_set(result.get("stale_doc_refs")),
            "stale_doc_refs" in result,
        ),
    )
    for field, expected, actual, present in comparisons:
        if present and expected != actual:
            mismatches.append(field)
    return mismatches


# A failure placeholder is an answer that *is* a failure message.  Merely
# mentioning 失败/超时/重试 inside a real answer (for example "请求失败时会自动
# 重试") must not be treated as a placeholder, so the detection is based on the
# whole answer instead of a substring search.
_FAILURE_PLACEHOLDER_TEMPLATE = re.compile(
    r"[（(【\[]?\s*生成失败[：:][^）)】\]]{0,60}[）)】\]]?", re.IGNORECASE
)
_FAILURE_TERMS: tuple[str, ...] = tuple(
    sorted(
        {
            "生成失败",
            "请求失败",
            "连接失败",
            "调用失败",
            "请求超时",
            "连接超时",
            "读取超时",
            "失败占位",
            "生成中断",
            "稍后重试",
            "请稍后重试",
            "请稍后再试",
            "稍后再试",
            "已重试",
            "超时",
            "失败",
            "错误",
            "异常",
            "不可达",
            "不可用",
            "中断",
            "重试",
        },
        # Longest first so that a compound term is consumed before its parts.
        key=lambda term: (-len(term), term),
    )
)
_FAILURE_ASCII = re.compile(
    r"(?<![A-Za-z0-9_])(?:timed\s*out|time\s*out|timeout|unavailable|unreachable|"
    r"failure|failed|error|retry|retries|llm)(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_TRIM_CHARS = " \t\r\n（）()【】[]「」『』《》\"'“”‘’"


def is_failure_placeholder(answer: str) -> bool:
    """True when the whole answer is a failure placeholder (not a real answer).

    Two shapes are recognised:
      * the production placeholder template ``（生成失败：…）``;
      * an answer whose entire content is failure vocabulary
        (生成失败 / LLM 不可达 / 请求失败 / 超时 / timeout / retry …).

    An answer that merely contains such words keeps its substance, e.g.
    "请求失败时会自动重试三次" is a substantive answer, not a placeholder.
    """
    text = (answer or "").strip()
    if not text:
        return False
    if _FAILURE_PLACEHOLDER_TEMPLATE.fullmatch(text):
        return True
    core = text.strip(_TRIM_CHARS).strip()
    if not core:
        return False
    residue = core
    for term in _FAILURE_TERMS:
        residue = residue.replace(term, " ")
    residue = _FAILURE_ASCII.sub(" ", residue)
    residue = re.sub(
        r"[\s,.;:!?、，。；：！？（）()\[\]{}【】\"'`~^*#=+/\\|-]+", " ", residue
    )
    return not re.search("[0-9A-Za-z\u4e00-\u9fff]", residue)


def _has_substantive_answer(answer: str) -> bool:
    text = (answer or "").strip()
    if not text:
        return False
    return not is_failure_placeholder(text)


def evaluate_b1(
    questions: Mapping[str, Mapping[str, Any]],
    results: Mapping[str, Mapping[str, Any]],
    baseline_questions: Mapping[str, Mapping[str, Any]],
    *,
    generated_at: str,
    provenance: Mapping[str, Any],
    expected_primary_questions: int | None = 18,
    expected_baseline_questions: int | None = 205,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    if expected_primary_questions is not None and len(questions) != expected_primary_questions:
        raise ValueError(
            f"B1 primary set must contain {expected_primary_questions} questions, got {len(questions)}"
        )
    if expected_baseline_questions is not None and len(baseline_questions) != expected_baseline_questions:
        raise ValueError(
            f"B1 baseline set must contain {expected_baseline_questions} questions, got {len(baseline_questions)}"
        )
    known_docs = build_known_docs(questions)
    warning_rules = warning_patterns()
    rows: list[dict[str, Any]] = []
    label_mismatches: list[dict[str, str]] = []

    for qid, question in questions.items():
        gov = question.get("gov") or {}
        labelled = "current_doc_refs" in gov and "stale_doc_refs" in gov
        current_refs = sorted(_ref_set(gov.get("current_doc_refs")))
        stale_refs = sorted(_ref_set(gov.get("stale_doc_refs")))
        result = results.get(qid)
        base: dict[str, Any] = {
            "qid": qid,
            "status": "evaluated" if labelled and result is not None else (
                "N/A" if not labelled else "missing_result"
            ),
            "intent": gov.get("intent"),
            "type": question.get("type"),
            "question": question.get("question"),
            "gold_answer": question.get("gold_answer"),
            "current_doc_available": gov.get("current_doc_available"),
            "current_doc_refs": current_refs,
            "stale_doc_refs": stale_refs,
            "known_source_refs": known_docs,
            "result_present": result is not None,
            "action": str((result or {}).get("action") or "").upper(),
            "expected_action": str(question.get("expect_action") or "").strip().upper(),
            "answer": str((result or {}).get("answer") or ""),
        }
        base["observed_action"] = base["action"]
        base["routing_error_kind"] = action_routing_kind(
            base["expected_action"], base["observed_action"]
        )
        base["routing_error"] = routing_is_error(base["routing_error_kind"])
        base["action_matches_expected"] = (
            None
            if not base["expected_action"] or not base["observed_action"]
            else base["expected_action"] == base["observed_action"]
        )
        if not labelled:
            base["unjudgeable_reason"] = "missing_current_stale_labels"
            for name in B1_METRICS:
                base[name] = None
            rows.append(base)
            continue
        if result is None:
            base["unjudgeable_reason"] = "missing_result"
            for name in B1_METRICS:
                base[name] = None
            rows.append(base)
            continue

        mismatches = _label_mismatches(question, result)
        if mismatches:
            label_mismatches.append({"qid": qid, "fields": ",".join(mismatches)})
        citations = extract_known_citations(base["answer"], known_docs)
        current_set, stale_set = set(current_refs), set(stale_refs)
        cited_current: list[str] = []
        cited_stale: list[str] = []
        cited_both: list[str] = []
        unclassified: list[str] = []
        overlapping_labels: list[str] = []
        for citation in citations:
            ref = citation["source_ref"]
            is_current = ref in current_set
            is_stale = ref in stale_set
            if is_current and is_stale:
                # "both" semantics: a document listed as current *and* stale is
                # counted on both sides.  Counting it on neither side would
                # silently drop the citation from every metric.
                citation["classification"] = "both"
                overlapping_labels.append(ref)
                cited_both.append(ref)
                cited_current.append(ref)
                cited_stale.append(ref)
            elif is_current:
                citation["classification"] = "current"
                cited_current.append(ref)
            elif is_stale:
                citation["classification"] = "stale"
                cited_stale.append(ref)
            else:
                citation["classification"] = "unclassified"
                unclassified.append(ref)

        evidence_refs = result.get("evidence_refs")
        evidence_recorded = isinstance(evidence_refs, list)
        selected_docs = sorted(
            {doc_path(str(ref)) for ref in (evidence_refs or []) if doc_path(str(ref))}
        )
        selected_current = sorted(set(selected_docs) & current_set)
        selected_stale = sorted(set(selected_docs) & stale_set)

        warning_text = strip_reference_noise(base["answer"], known_docs)
        warning_terms = matched_warning_terms(warning_text, warning_rules)
        warning_excerpt = None
        if warning_terms:
            first = min(
                (warning_text.find(term) for term in warning_terms),
                default=-1,
            )
            if first >= 0:
                warning_excerpt = warning_text[max(0, first - 50) : first + 120].strip()

        # A3 (conflict presented) and A4 (abstained) answers are not required to
        # carry an extra stale-document warning: the action contract already is
        # "surface the conflict" / "do not answer".  Such rows are N/A for the
        # stale-warning metric instead of being counted as failures.
        #
        # The exemption is *contract aware* (review R3): it only applies when
        # the question's expected action is in the same family.  A question
        # that expects a direct answer (A0/A1) but was answered with A3/A4 is
        # a routing error; it must not disappear behind the action exemption,
        # so it stays applicable and is flagged as a routing error.
        action = base["action"]
        expected_action = base["expected_action"]
        action_exempt = action in STALE_WARNING_EXEMPT_ACTIONS
        contract_exempt = expected_action in STALE_WARNING_EXEMPT_ACTIONS
        contract_known = bool(expected_action)
        exemption_withheld = action_exempt and contract_known and not contract_exempt
        if not cited_stale:
            stale_warning_applicability = "not_applicable_no_stale_citation"
        elif action_exempt and (not contract_known or contract_exempt):
            stale_warning_applicability = f"not_applicable_action_{action}"
        else:
            stale_warning_applicability = "applicable"
        stale_warning_applicable = stale_warning_applicability == "applicable"

        intent = str(gov.get("intent") or "")
        current_conclusion = action == "A0" and _has_substantive_answer(base["answer"])
        false_current = intent == "current" and not cited_current and current_conclusion
        false_reasons: list[str] = []
        if intent == "current" and not cited_current:
            false_reasons.append("no_current_ref_in_answer")
            if cited_stale:
                false_reasons.append("only_stale_among_classified_refs")
            if current_conclusion:
                false_reasons.append("action_A0_substantive_answer")

        base.update(
            {
                "citations": citations,
                "cited_current_refs": sorted(cited_current),
                "cited_stale_refs": sorted(cited_stale),
                "cited_both_refs": sorted(cited_both),
                "cited_unclassified_refs": sorted(unclassified),
                "overlapping_current_stale_labels": sorted(overlapping_labels),
                "selected_evidence_refs_recorded": evidence_recorded,
                "selected_evidence_docs": selected_docs,
                "selected_current_refs_auxiliary": selected_current,
                "selected_stale_refs_auxiliary": selected_stale,
                "selected_current_not_cited_auxiliary": sorted(set(selected_current) - set(cited_current)),
                "selected_stale_not_cited_auxiliary": sorted(set(selected_stale) - set(cited_stale)),
                "warning_terms": warning_terms,
                "warning_excerpt": warning_excerpt,
                "stale_warning_applicability": stale_warning_applicability,
                "stale_warning_applicable": stale_warning_applicable,
                "stale_warning_exempt": stale_warning_applicability.startswith(
                    "not_applicable_action_"
                ),
                "stale_warning_exemption_withheld": exemption_withheld,
                "stale_warning_present": bool(warning_terms) if stale_warning_applicable else None,
                "current_conclusion_proxy": current_conclusion,
                "false_current_claim_reasons": false_reasons,
                "current_claim_supported": bool(cited_current) if intent == "current" else None,
                "false_current_claim": bool(false_current) if intent == "current" else None,
                "legacy_bilateral": bool(cited_current and cited_stale) if intent == "legacy" else None,
                "label_mismatches": mismatches,
            }
        )
        rows.append(base)

    intent_counts = Counter(str(row.get("intent") or "N/A") for row in rows)
    current_rows = [row for row in rows if row.get("intent") == "current"]
    legacy_rows = [row for row in rows if row.get("intent") == "legacy"]
    stale_applicable = [
        row for row in rows if row.get("stale_warning_applicable") is True
    ]
    stale_exempt = [
        row
        for row in rows
        if row.get("stale_warning_applicability", "").startswith("not_applicable_action_")
    ]
    metrics = {
        "current_claim_supported": metric(
            sum(row.get("current_claim_supported") is True for row in current_rows),
            len(current_rows),
            B1_DEFINITIONS["current_claim_supported"],
        ),
        "stale_warning_present": metric(
            sum(row.get("stale_warning_present") is True for row in stale_applicable),
            len(stale_applicable),
            B1_DEFINITIONS["stale_warning_present"],
        ),
        "false_current_claim": metric(
            sum(row.get("false_current_claim") is True for row in current_rows),
            len(current_rows),
            B1_DEFINITIONS["false_current_claim"],
        ),
        "legacy_bilateral": metric(
            sum(row.get("legacy_bilateral") is True for row in legacy_rows),
            len(legacy_rows),
            B1_DEFINITIONS["legacy_bilateral"],
        ),
    }
    metrics["stale_warning_present_all_labeled"] = metric(
        sum(row.get("stale_warning_present") is True for row in rows),
        len(rows),
        "辅助固定分母视图：含 stale 警示题数 / 全部有标签题数；主指标分母为 applicable 题（实际引用 stale 且动作不豁免）。",
    )
    metrics["action_routing_error"] = metric(
        sum(row.get("routing_error") is True for row in rows),
        sum(bool(row.get("expected_action")) for row in rows),
        B1_DEFINITIONS["action_routing_error"],
    )

    # Action buckets: the stale-warning requirement only applies to the
    # actions that are supposed to answer, so the applicability split is
    # reported per observed action.
    stale_warning_by_action: dict[str, dict[str, Any]] = {}
    for row in rows:
        action = str(row.get("action") or "unknown")
        bucket = stale_warning_by_action.setdefault(
            action,
            {
                "questions": 0,
                "stale_cited": 0,
                "applicable": 0,
                "not_applicable": 0,
                "with_warning": 0,
            },
        )
        bucket["questions"] += 1
        if row.get("cited_stale_refs"):
            bucket["stale_cited"] += 1
        if row.get("stale_warning_applicable") is True:
            bucket["applicable"] += 1
            if row.get("stale_warning_present") is True:
                bucket["with_warning"] += 1
        elif row.get("stale_warning_applicability", "").startswith(
            "not_applicable_action_"
        ):
            bucket["not_applicable"] += 1
    for bucket in stale_warning_by_action.values():
        bucket["rate"] = ratio(bucket["with_warning"], bucket["applicable"])

    # Expected/observed buckets (review R3): the stale-warning applicability
    # split is reported per expected action and per expected x observed pair,
    # so a routing error cannot hide behind an observed-action bucket.
    def _bucket_table(
        key_of: Any, with_observed: bool
    ) -> dict[str, dict[str, Any]]:
        table: dict[str, dict[str, Any]] = {}
        for row in rows:
            expected = str(row.get("expected_action") or "unknown")
            observed = str(row.get("observed_action") or "unknown")
            key = key_of(expected, observed)
            bucket = table.setdefault(
                key,
                {
                    "expected_action": expected,
                    "observed_action": observed if with_observed else None,
                    "questions": 0,
                    "stale_cited": 0,
                    "applicable": 0,
                    "not_applicable": 0,
                    "with_warning": 0,
                    "routing_errors": 0,
                },
            )
            bucket["questions"] += 1
            if row.get("cited_stale_refs"):
                bucket["stale_cited"] += 1
            if row.get("stale_warning_applicable") is True:
                bucket["applicable"] += 1
                if row.get("stale_warning_present") is True:
                    bucket["with_warning"] += 1
            elif row.get("stale_warning_applicability", "").startswith(
                "not_applicable_action_"
            ):
                bucket["not_applicable"] += 1
            if row.get("routing_error"):
                bucket["routing_errors"] += 1
        for bucket in table.values():
            bucket["rate"] = ratio(bucket["with_warning"], bucket["applicable"])
        return table

    stale_warning_by_expected_action = _bucket_table(
        lambda expected, observed: expected, with_observed=False
    )
    stale_warning_by_expected_observed = _bucket_table(
        lambda expected, observed: f"{expected}|{observed}", with_observed=True
    )

    # Routing errors: expected action vs observed action.  Reported next to
    # the stale-warning coverage so that a contract violation is never masked
    # by the action exemption.
    routing_rows = [row for row in rows if row.get("routing_error")]
    exemption_withheld_rows = [
        row for row in rows if row.get("stale_warning_exemption_withheld")
    ]
    action_routing = {
        "definition": B1_DEFINITIONS["action_routing_error"],
        "expected_action_counts": dict(
            sorted(
                Counter(
                    str(row.get("expected_action") or "unknown") for row in rows
                ).items()
            )
        ),
        "observed_action_counts": dict(
            sorted(
                Counter(
                    str(row.get("observed_action") or "unknown") for row in rows
                ).items()
            )
        ),
        "mismatch_count": len(routing_rows),
        "by_kind": dict(
            sorted(Counter(row["routing_error_kind"] for row in routing_rows).items())
        ),
        "mismatches": [
            {
                "qid": row["qid"],
                "expected_action": row.get("expected_action"),
                "observed_action": row.get("observed_action"),
                "kind": row.get("routing_error_kind"),
                "intent": row.get("intent"),
                "stale_warning_applicability": row.get("stale_warning_applicability"),
                "stale_warning_present": row.get("stale_warning_present"),
            }
            for row in routing_rows
        ],
        "by_expected_observed": {
            key: bucket
            for key, bucket in sorted(stale_warning_by_expected_observed.items())
        },
    }

    unlabeled: list[dict[str, Any]] = []
    baseline_labeled = 0
    for qid, question in baseline_questions.items():
        gov = question.get("gov") or {}
        labelled = (
            isinstance(gov, dict)
            and ("current_doc_refs" in gov or "stale_doc_refs" in gov)
        ) or "current_doc_refs" in question or "stale_doc_refs" in question
        if labelled:
            baseline_labeled += 1
            continue
        row = {
            "qid": qid,
            "status": "N/A",
            "reason": "missing_current_stale_labels",
            "current_claim_supported": None,
            "stale_warning_present": None,
            "false_current_claim": None,
            "legacy_bilateral": None,
        }
        unlabeled.append(row)

    failures = {
        "current_claim_supported": [row["qid"] for row in current_rows if row.get("current_claim_supported") is False],
        "stale_warning_present": [row["qid"] for row in stale_applicable if row.get("stale_warning_present") is False],
        "false_current_claim": [row["qid"] for row in current_rows if row.get("false_current_claim") is True],
        "legacy_bilateral": [row["qid"] for row in legacy_rows if row.get("legacy_bilateral") is False],
    }
    stale_warning_coverage = {
        "applicable_denominator": len(stale_applicable),
        "not_applicable": len(stale_exempt),
        "not_applicable_qids": sorted(row["qid"] for row in stale_exempt),
        "not_applicable_reasons": dict(
            sorted(Counter(row["stale_warning_applicability"] for row in stale_exempt).items())
        ),
        "exempt_actions": list(STALE_WARNING_EXEMPT_ACTIONS),
        "exemption_rule": (
            "动作豁免只在 observed action 与 expected action 同属 A3/A4（契约本身要求呈现冲突或弃答）时成立；"
            "契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题不享受豁免，仍留在 applicable 分母中并单独记为路由错误。"
        ),
        "exemption_withheld_count": len(exemption_withheld_rows),
        "exemption_withheld_qids": sorted(row["qid"] for row in exemption_withheld_rows),
        "by_action": dict(sorted(stale_warning_by_action.items())),
        "by_expected_action": dict(sorted(stale_warning_by_expected_action.items())),
        "by_expected_observed": dict(sorted(stale_warning_by_expected_observed.items())),
        "routing_error_count": len(routing_rows),
        "routing_error_qids": sorted(row["qid"] for row in routing_rows),
        "routing_errors_by_kind": dict(
            sorted(Counter(row["routing_error_kind"] for row in routing_rows).items())
        ),
    }
    summary = {
        "schema_version": "answer-quality-b1-v1",
        "generated_at": generated_at,
        "inputs": provenance,
        "definitions": B1_DEFINITIONS,
        "coverage": {
            "primary_questions": len(questions),
            "labelled_questions": sum(row["status"] != "N/A" for row in rows),
            "result_rows": len(results),
            "missing_results": sum(not row["result_present"] for row in rows),
            "intent_counts": dict(sorted(intent_counts.items())),
            "baseline_questions": len(baseline_questions),
            "baseline_unlabeled": len(unlabeled),
            "baseline_labeled_out_of_scope": baseline_labeled,
            "baseline_unlabeled_status": "N/A" if unlabeled else "not_applicable",
            "label_mismatches": label_mismatches,
        },
        "metrics": metrics,
        "stale_warning_coverage": stale_warning_coverage,
        "action_routing": action_routing,
        "citation_extraction": {
            "known_docs": known_docs,
            "rows_with_known_citations": sum(bool(row.get("citations")) for row in rows),
            "known_citation_instances": sum(len(row.get("citations") or []) for row in rows),
            "unclassified_known_citation_instances": sum(
                len(row.get("cited_unclassified_refs") or []) for row in rows
            ),
            "both_classified_instances": sum(
                len(row.get("cited_both_refs") or []) for row in rows
            ),
            "rows_with_both_classified_citation": sum(
                bool(row.get("cited_both_refs")) for row in rows
            ),
            "rows_with_selected_current_not_cited": sum(
                bool(row.get("selected_current_not_cited_auxiliary")) for row in rows
            ),
            "rows_with_selected_stale_not_cited": sum(
                bool(row.get("selected_stale_not_cited_auxiliary")) for row in rows
            ),
        },
        "failures": failures,
        "limitations": B1_LIMITATIONS,
        "artifacts": {
            "per_question_json": "b1-per-question.json",
            "per_question_csv": "b1-per-question.csv",
            "unlabeled_205_json": "b1-unlabeled-205.json",
            "unlabeled_205_csv": "b1-unlabeled-205.csv",
            "summary_json": "b1-summary.json",
            "summary_md": "b1-summary.md",
        },
    }
    return summary, rows, unlabeled


def render_b1_markdown(summary: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> str:
    coverage = summary["coverage"]
    stale_cov = summary["stale_warning_coverage"]
    routing = summary.get("action_routing") or {}
    lines = [
        "# B1 current/stale 表述准确性评测",
        "",
        f"- generated_at: `{summary['generated_at']}`",
        f"- 主评测集: gov-bench-v2 **{coverage['primary_questions']}** 题； intent 分布: `{coverage['intent_counts']}`",
        f"- 205 题基线: **{coverage['baseline_unlabeled']}** 题缺 current/stale 标签 → **N/A**；不补标、不计入 B1 分母。",
        "- 引用提取只来自 `answer` 文本；`selected evidence_refs` 仅作辅助。",
        f"- stale warning 分母 = applicable **{stale_cov['applicable_denominator']}**；"
        f"A3/A4 动作豁免 **{stale_cov['not_applicable']}** 题（N/A，不计入分子与分母）：`{stale_cov['not_applicable_qids']}`。",
        f"- 动作豁免只对契约一致的题成立；豁免被扣留 **{stale_cov.get('exemption_withheld_count', 0)}** 题，"
        f"路由错误 **{stale_cov.get('routing_error_count', 0)}** 题。",
        "",
        "## 指标",
        "",
        "| 指标 | Num | Den | Rate | 口径 |",
        "|---|---:|---:|---:|---|",
    ]
    for name in (*B1_METRICS, "stale_warning_present_all_labeled", "action_routing_error"):
        item = summary["metrics"][name]
        lines.append(
            f"| {name} | {item['num']} | {item['den']} | {percent(item['rate'])} | {markdown_escape(item['definition'])} |"
        )
    lines.extend(
        [
            "",
            "## stale warning 按 observed action 分桶",
            "",
            "| action | 题数 | 引用 stale | applicable | N/A | 有警示 | rate |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for action, bucket in stale_cov["by_action"].items():
        lines.append(
            f"| {action} | {bucket['questions']} | {bucket['stale_cited']} | {bucket['applicable']} | "
            f"{bucket['not_applicable']} | {bucket['with_warning']} | {percent(bucket['rate'])} |"
        )
    lines.extend(
        [
            "",
            "## stale warning 按 expected action 分桶",
            "",
            "| expected | 题数 | 引用 stale | applicable | N/A | 有警示 | 路由错误 | rate |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for expected, bucket in stale_cov.get("by_expected_action", {}).items():
        lines.append(
            f"| {expected} | {bucket['questions']} | {bucket['stale_cited']} | {bucket['applicable']} | "
            f"{bucket['not_applicable']} | {bucket['with_warning']} | {bucket['routing_errors']} | "
            f"{percent(bucket['rate'])} |"
        )
    lines.extend(
        [
            "",
            "## stale warning 按 expected x observed 分桶",
            "",
            "| expected | observed | 题数 | 引用 stale | applicable | N/A | 有警示 | 路由错误 | rate |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for key, bucket in stale_cov.get("by_expected_observed", {}).items():
        lines.append(
            f"| {bucket.get('expected_action') or key.split('|')[0]} | {bucket.get('observed_action') or key.split('|')[-1]} | "
            f"{bucket['questions']} | {bucket['stale_cited']} | {bucket['applicable']} | "
            f"{bucket['not_applicable']} | {bucket['with_warning']} | {bucket['routing_errors']} | "
            f"{percent(bucket['rate'])} |"
        )
    lines.extend(
        [
            "",
            "## 动作路由偏差（expected vs observed）",
            "",
            f"- 路由错误题数: **{routing.get('mismatch_count', 0)}**；按类型: `{routing.get('by_kind', {})}`。",
            f"- 豁免被扣留（observed A3/A4 但契约要求直接作答）: `{stale_cov.get('exemption_withheld_qids', [])}`。",
            "",
            "| QID | expected | observed | 类型 | stale warning 适用性 | stale warning |",
            "|---|---|---|---|---|---|",
        ]
    )
    for item in routing.get("mismatches", []):
        lines.append(
            f"| {markdown_escape(item['qid'])} | {markdown_escape(item['expected_action'])} | "
            f"{markdown_escape(item['observed_action'])} | {markdown_escape(item['kind'])} | "
            f"{markdown_escape(item['stale_warning_applicability'])} | "
            f"{markdown_escape(item['stale_warning_present'])} |"
        )
    lines.extend(
        [
            "",
            "## 失败/告警题",
            "",
        ]
    )
    for name in B1_METRICS:
        lines.append(f"- {name}: `{summary['failures'][name]}`")
    lines.extend(
        [
            "",
            "## 逐题",
            "",
            "| QID | intent | expect | action | routing | current cited | stale cited | both | unclassified | warning | stale warn | current supported | false current | bilateral |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for row in rows:
        lines.append(
            "| {qid} | {intent} | {expect} | {action} | {routing} | {current} | {stale} | {both} | {other} | {warning} | {stale_warning} | {supported} | {false} | {bilateral} |".format(
                qid=markdown_escape(row["qid"]),
                intent=markdown_escape(row.get("intent")),
                expect=markdown_escape(row.get("expected_action") or "-"),
                action=markdown_escape(row.get("action")),
                routing=markdown_escape(row.get("routing_error_kind") or "-"),
                current=markdown_escape(",".join(row.get("cited_current_refs") or []) or "-"),
                stale=markdown_escape(",".join(row.get("cited_stale_refs") or []) or "-"),
                both=markdown_escape(",".join(row.get("cited_both_refs") or []) or "-"),
                other=markdown_escape(",".join(row.get("cited_unclassified_refs") or []) or "-"),
                warning=markdown_escape(",".join(row.get("warning_terms") or []) or "-"),
                stale_warning=markdown_escape(row.get("stale_warning_present")),
                supported=markdown_escape(row.get("current_claim_supported")),
                false=markdown_escape(row.get("false_current_claim")),
                bilateral=markdown_escape(row.get("legacy_bilateral")),
            )
        )
    lines.extend(["", "## 口径与局限", ""])
    lines.extend(f"- {item}" for item in summary["limitations"])
    lines.append("")
    return "\n".join(lines)
