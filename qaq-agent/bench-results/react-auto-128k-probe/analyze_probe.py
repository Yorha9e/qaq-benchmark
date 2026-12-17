#!/usr/bin/env python3
"""Offline analysis for the bounded ReAct retrieval diagnostic.

Quality metrics use non-error rows and judge-v3 only.  Loop/cost metrics use
all react rows, including error and budget-exhausted rows.  Aggregates can be
rebuilt atomically from rows/*.json after an interrupted run.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parent / "analysis" / "answer-quality"
sys.path.insert(0, str(ANALYSIS_DIR))

from b2_support import evaluate_b2_arm  # noqa: E402
from common import (  # noqa: E402
    EvaluationError,
    FamilyIndex,
    doc_path,
    load_family,
    load_jsonl,
    load_questions,
    load_results,
    metric,
    normalize_timestamp,
    ratio,
    sha256_file,
    write_json,
    write_jsonl,
)

ARMS = ("baseline", "react_fixed", "react_auto")
MODES = ("A", "B")
GROUPS = ("all", "simple", "complex")
COST_LIMIT_RATIO = 1.5
PRIMARY_DIRECTIONS = {
    "gt_document_coverage": 1,
    "fact_coverage": 1,
    "judge_correct": 1,
    "content_correct": 1,
    "b5": -1,
}

DEFINITIONS = {
    "gt_document_coverage": "按 expect_refs 的 doc path 去重；分子为 evidence_refs 命中的唯一 GT 文档数。",
    "fact_coverage": "judge_v3.facts 中 verdict=1 的要点数 / 要点总数；arbitration_needed 行仍保留。",
    "judge_correct": "judge_v3.correct=1；分母为无 error、无 arbitration_needed 且 correct 为 0/1 的行。",
    "content_correct": "由 judge_v3.facts 派生；分母排除 error/arbitration_needed/无效 facts 行。",
    "b5": "复用 B2：GT 在场、GT 被引用且 judge_v3.correct=0；arbitration_needed 行排除分母。",
    "ref_strict": "复用 B2：machine 有 GT 题按结构化 citations 复算；arbitration 不改变引用事实。",
    "crosstalk_question_rate": "有结构化引用且题面有域的行中，至少一条引用域不在 project_domain 的占比。",
    "crosstalk_citation_rate": "题面有域的结构化引用中，引用域不在 project_domain 的占比。",
    "ipu": "复用 B2：GT 证据在场但未引用任何 GT；分母为 in_place_unused 非空的行。",
    "actual_retrieval_rounds": "1=未执行补检索；2=至少执行一次 follow-up search。",
    "planner_calls": "实际 Planner LLM 调用次数；不等于检索轮数。",
    "early_exit_rate": "全部 react 行中 early_exit=true 的占比，含 error/budget_exhausted。",
    "budget_exhausted_rate": "全部 react 行中 budget_exhausted=true 的占比，含 error 行。",
    "no_new_evidence_stop_rate": "全部 react 行中 no_new_evidence_stop=true 的占比。",
    "query_drift_rate": "全部 react 行中 query_drift=true 的占比；护栏要求为 0。",
    "tool_calls": "实际执行的 follow-up search 次数；Mode B 一次 search 可包含多个逐域 retrieve 请求。",
    "cost_tokens": "planner_tokens.total_tokens + generator_tokens.total_tokens；baseline 仅 generator tokens。",
    "cost_latency_ms": "react=initial_retrieval + loop + generator；baseline=归档整行 latency。judge 延迟单列。",
    "loop_denominator": "循环/成本指标使用全部 react 行，包括 error 与 budget_exhausted；质量指标仅使用无 error 行。",
    "p50": "可用数值的中位数；偶数样本取中间两个值的均值。",
    "paired_delta": "同 qid 配对，臂值减 baseline 值；B5 下降才是改善。",
    "verdict": "至少两个主判据改善，且 fixed 契约、crosstalk/ref_strict、drift guard、成本护栏均通过。",
}

LIMITATIONS = [
    "样本仅 questions 文件所列题目 × 2 mode；Gate A 为 3 题，simple/complex 分组样本更小，判定只作诊断信号。",
    "baseline 不重新生成，但会复制答案/证据并用同一 JudgeV3 重判；原 judge-v2 保留，分析只读 judge_v3。",
    "GT 只按 expect_refs 的 doc path 去重；gold_answer/answer_facts/notes/judge 不进入 Planner 或 Generator prompt。",
    "Planner 与 Generator 使用同配置模型；新运行统一使用 [llm] 参数，历史 Planner 预算结果按归档保留。ReAct 循环总预算 120 秒。",
    "成本护栏使用全部 react 行，比较 planner+generator token 与 initial+loop+generator latency 的 p50/max，阈值为 baseline +50%。",
    "带 error 的行不进入质量指标分母，但进入循环/成本分母，并在 errors 字段中披露。",
    "query drift 文本检测只对非通用项目名、明确 project 前缀、引号或完整域名生效；通用工具名依赖 hit-side scope 校验。",
    "/v1/projects 失败时 drift_guard_available=false，文本检测护栏标记 unavailable 且 verdict 不通过。",
]


def result_path(results_dir: Path, arm: str, mode: str) -> Path:
    return results_dir / f"probe-{arm}-mode{mode}.jsonl"


def reassemble_results(results_dir: str | Path) -> list[Path]:
    """Rebuild aggregate JSONL files from atomic per-row files."""

    root = Path(results_dir)
    rows_dir = root / "rows"
    if not rows_dir.is_dir():
        raise EvaluationError(f"rows directory does not exist: {rows_dir}")
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for path in sorted(rows_dir.glob("*.json")):
        rows = load_jsonl(path)
        if len(rows) != 1:
            raise EvaluationError(f"row file must contain exactly one object: {path}")
        row = rows[0]
        mode = str(row.get("mode") or "")
        arm = str(row.get("arm") or "")
        qid = str(row.get("qid") or "")
        if mode not in MODES or arm not in ARMS or not qid:
            raise EvaluationError(f"invalid row identity in {path}: mode={mode!r} arm={arm!r} qid={qid!r}")
        grouped.setdefault((mode, arm), []).append(row)
    written: list[Path] = []
    for (mode, arm), rows in sorted(grouped.items()):
        rows.sort(key=lambda item: str(item.get("qid") or ""))
        output = result_path(root, arm, mode)
        write_jsonl(output, rows)
        written.append(output)
    return written


def load_probe_results(results_dir: str | Path) -> dict[tuple[str, str], dict[str, dict[str, Any]]]:
    root = Path(results_dir)
    missing = any(not result_path(root, arm, mode).is_file() for mode in MODES for arm in ARMS)
    if missing and (root / "rows").is_dir():
        reassemble_results(root)
    loaded: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for mode in MODES:
        for arm in ARMS:
            path = result_path(root, arm, mode)
            if not path.is_file():
                raise EvaluationError(f"missing probe result: {path}")
            loaded[(mode, arm)] = load_results(path)
    return loaded


def unique_gt_docs(question: Mapping[str, Any]) -> list[str]:
    docs: list[str] = []
    seen: set[str] = set()
    for value in question.get("expect_refs") or []:
        path = doc_path(str(value))
        if path and path not in seen:
            seen.add(path)
            docs.append(path)
    return docs


def question_domains(question: Mapping[str, Any]) -> list[str]:
    raw = question.get("project_domain")
    if isinstance(raw, str):
        return [raw] if raw else []
    if isinstance(raw, list):
        return [str(item) for item in raw if str(item)]
    return []


def row_gt_positions(row: Mapping[str, Any], question: Mapping[str, Any]) -> dict[str, int]:
    raw = row.get("gt_positions")
    if isinstance(raw, dict):
        return {str(key): int(value) for key, value in raw.items() if int(value) > 0}
    docs = set(unique_gt_docs(question))
    positions: dict[str, int] = {}
    for index, value in enumerate(row.get("evidence_refs") or [], 1):
        path = doc_path(str(value))
        if path in docs and path not in positions:
            positions[path] = index
    return positions


def _verdict(value: Any) -> int | None:
    return value if type(value) is int and value in (0, 1) else None


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _token_map(row: Mapping[str, Any], explicit: str, fallback: str) -> dict[str, Any]:
    value = row.get(explicit)
    if not isinstance(value, dict):
        value = row.get(fallback)
    return value if isinstance(value, dict) else {}


def _judge_v3(row: Mapping[str, Any]) -> dict[str, Any]:
    value = row.get("judge_v3")
    return value if isinstance(value, dict) else {}


def _citation_domain(citation: Mapping[str, Any]) -> str:
    if citation.get("domain"):
        return str(citation.get("domain"))
    return str(citation.get("source_ref") or "").split("/", 1)[0]


def per_qid_metrics(
    row: Mapping[str, Any],
    question: Mapping[str, Any],
    b2_row: Mapping[str, Any],
    arm: str,
) -> dict[str, Any]:
    judge = _judge_v3(row)
    judge_error = str(judge.get("error") or "").strip()
    arbitration = bool(judge.get("arbitration_needed"))
    raw_facts = judge.get("facts")
    facts = raw_facts if isinstance(raw_facts, list) else []
    verdicts = [_verdict(item.get("verdict")) for item in facts if isinstance(item, dict)]
    valid_verdicts = [value for value in verdicts if value is not None]
    facts_total = int(judge.get("facts_total") or len(facts) or 0)
    facts_covered = int(
        judge.get("facts_covered")
        if judge.get("facts_covered") is not None
        else sum(value == 1 for value in valid_verdicts)
    )
    fact_coverage = ratio(facts_covered, facts_total) if facts_total else None

    correct = _verdict(judge.get("correct"))
    auto_correct_usable = not judge_error and not arbitration
    judge_correct = correct if auto_correct_usable else None
    if not auto_correct_usable or not facts_total or len(valid_verdicts) != facts_total:
        content_correct = None
    else:
        content_correct = int(all(value == 1 for value in valid_verdicts))

    gt_docs = unique_gt_docs(question)
    positions = row_gt_positions(row, question)
    gt_in_evidence = row.get("gt_in_evidence")
    if gt_in_evidence is None:
        gt_in_evidence = len(positions)
    gt_docs_total = row.get("gt_docs_total")
    if gt_docs_total is None:
        gt_docs_total = len(gt_docs)
    gt_coverage = ratio(int(gt_in_evidence), int(gt_docs_total)) if gt_docs_total else None
    gt_avg_position = row.get("gt_avg_position")
    if gt_avg_position is None and positions:
        gt_avg_position = statistics.fmean(positions.values())

    citations = [item for item in (row.get("citations") or []) if isinstance(item, dict)]
    domains = question_domains(question)
    crosstalk_applicable = bool(citations and domains)
    crosstalk_refs = [
        str(citation.get("source_ref") or "")
        for citation in citations
        if domains and _citation_domain(citation) not in domains
    ]
    crosstalk_question = bool(crosstalk_refs) if crosstalk_applicable else None
    crosstalk_citation_count = len(crosstalk_refs) if domains else None
    crosstalk_citation_total = len(citations) if domains else None

    planner_tokens = _token_map(row, "planner_tokens", "planner_tokens")
    generator_tokens = _token_map(row, "generator_tokens", "tokens")
    planner_total = _number(planner_tokens.get("total_tokens"))
    generator_total = _number(generator_tokens.get("total_tokens"))
    cost_tokens = None
    if planner_total is not None or generator_total is not None:
        cost_tokens = (planner_total or 0) + (generator_total or 0)
    generator_latency = _number(row.get("generator_latency_ms"))
    if generator_latency is None:
        generator_latency = _number(row.get("latency_ms"))
    if arm == "baseline":
        cost_latency = _number(row.get("latency_ms"))
    else:
        initial_latency = _number(row.get("initial_retrieval_latency_ms")) or 0
        loop_latency = _number(row.get("loop_latency_ms")) or 0
        cost_latency = initial_latency + loop_latency + generator_latency if generator_latency is not None else None

    evidence_refs = row.get("evidence_refs") or []
    actual_rounds = _number(row.get("actual_retrieval_rounds"))
    if actual_rounds is None:
        actual_rounds = _number(row.get("rounds"))
    drift_guard = row.get("drift_guard_available")
    return {
        "gt_document_coverage": gt_coverage,
        "gt_in_evidence": int(gt_in_evidence),
        "gt_docs_total": int(gt_docs_total),
        "gt_avg_position": float(gt_avg_position) if gt_avg_position is not None else None,
        "gt_first": int(bool(evidence_refs) and doc_path(str(evidence_refs[0])) in set(gt_docs)),
        "fact_coverage": fact_coverage,
        "facts_covered": facts_covered,
        "facts_total": facts_total,
        "judge_correct": judge_correct,
        "content_correct": content_correct,
        "arbitration_needed": arbitration,
        "b5": b2_row.get("b5"),
        "ref_strict": b2_row.get("recomputed_ref_strict"),
        "ipu": b2_row.get("in_place_unused"),
        "crosstalk_question": crosstalk_question,
        "crosstalk_citation_count": crosstalk_citation_count,
        "crosstalk_citation_total": crosstalk_citation_total,
        "answer_chars": len(str(row.get("answer") or "")),
        "rounds": _number(row.get("rounds")),
        "actual_retrieval_rounds": actual_rounds,
        "query_count": _number(row.get("query_count")),
        "tool_calls": _number(row.get("tool_calls")),
        "planner_calls": _number(row.get("planner_calls")),
        "evidence_count": _number(row.get("evidence_count")) if row.get("evidence_count") is not None else len(evidence_refs),
        "early_exit": row.get("early_exit") if isinstance(row.get("early_exit"), bool) else None,
        "budget_exhausted": row.get("budget_exhausted") if isinstance(row.get("budget_exhausted"), bool) else None,
        "no_new_evidence_stop": row.get("no_new_evidence_stop") if isinstance(row.get("no_new_evidence_stop"), bool) else None,
        "query_drift": row.get("query_drift") if isinstance(row.get("query_drift"), bool) else None,
        "drift_guard_available": drift_guard if isinstance(drift_guard, bool) else None,
        "scope_violation_refs": list(row.get("scope_violation_refs") or []),
        "initial_evidence_replicated": row.get("initial_evidence_replicated") if isinstance(row.get("initial_evidence_replicated"), bool) else None,
        "exit_reason": str(row.get("exit_reason") or ""),
        "remaining_gaps": list(row.get("remaining_gaps") or []),
        "covered_aspects": list(row.get("covered_aspects") or []),
        "exhausted_budget": str(row.get("exhausted_budget") or ""),
        "drift_projects": list(row.get("drift_projects") or []),
        "planner_prompt_tokens": _number(planner_tokens.get("prompt_tokens")),
        "planner_completion_tokens": _number(planner_tokens.get("completion_tokens")),
        "planner_total_tokens": planner_total,
        "generator_prompt_tokens": _number(generator_tokens.get("prompt_tokens")),
        "generator_completion_tokens": _number(generator_tokens.get("completion_tokens")),
        "generator_total_tokens": generator_total,
        "initial_retrieval_latency_ms": _number(row.get("initial_retrieval_latency_ms")),
        "planner_latency_ms": _number(row.get("planner_latency_ms")),
        "generator_latency_ms": generator_latency,
        "loop_latency_ms": _number(row.get("loop_latency_ms")),
        "judge_latency_ms": _number(row.get("judge_latency_ms")),
        "cost_tokens": cost_tokens,
        "cost_latency_ms": cost_latency,
    }


def _stats(values: Iterable[int | float | None]) -> dict[str, Any]:
    usable = [float(value) for value in values if value is not None]
    if not usable:
        return {"n": 0, "mean": None, "p50": None, "max": None, "sum": None}
    return {
        "n": len(usable),
        "mean": round(statistics.fmean(usable), 6),
        "p50": round(statistics.median(usable), 6),
        "max": max(usable),
        "sum": round(sum(usable), 6),
    }


def _rate_metric(values: Iterable[int | float | None], definition: str) -> dict[str, Any]:
    usable = [float(value) for value in values if value is not None]
    return metric(int(round(sum(usable))), len(usable), definition)


def _adapt_result_for_b2(row: Mapping[str, Any]) -> dict[str, Any]:
    adapted = dict(row)
    judge = dict(_judge_v3(row))
    if judge.get("arbitration_needed") and not judge.get("error"):
        judge["error"] = "arbitration_needed"
    adapted["judge"] = judge
    return adapted


def summarize_arm(
    mode: str,
    arm: str,
    questions: Mapping[str, Mapping[str, Any]],
    results: Mapping[str, Mapping[str, Any]],
    family: FamilyIndex,
    *,
    generated_at: str,
    provenance: Mapping[str, Any],
    skipped_errors: Sequence[Mapping[str, Any]] = (),
    loop_results: Mapping[str, Mapping[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    unknown = sorted(set(results) - set(questions))
    if unknown:
        raise EvaluationError(f"Mode{mode}/{arm} has unknown qids: {unknown[:5]}")
    missing = sorted(set(questions) - set(results))
    all_rows = dict(loop_results or results)
    adapted = {qid: _adapt_result_for_b2(row) for qid, row in results.items()}
    b2_summary, b2_rows, _ = evaluate_b2_arm(
        f"Mode{mode}", questions, adapted, family,
        generated_at=generated_at, provenance=provenance,
    )
    b2_by_qid = {row["qid"]: row for row in b2_rows}
    quality_per_qid = {
        qid: per_qid_metrics(results[qid], questions[qid], b2_by_qid[qid], arm)
        for qid in results
    }
    loop_per_qid = {
        qid: per_qid_metrics(row, questions[qid], {}, arm)
        for qid, row in all_rows.items()
        if qid in questions
    }

    gt_total = sum(len(unique_gt_docs(question)) for question in questions.values())
    gt_in_evidence = sum(item["gt_in_evidence"] for item in quality_per_qid.values())
    facts_covered = sum(item["facts_covered"] for item in quality_per_qid.values())
    facts_total = sum(item["facts_total"] for item in quality_per_qid.values())
    ref_rows = [item for item in quality_per_qid.values() if item["ref_strict"] is not None]
    ref_true = sum(item["ref_strict"] is True for item in ref_rows)
    crosstalk_question = _rate_metric(
        (item["crosstalk_question"] for item in quality_per_qid.values()), DEFINITIONS["crosstalk_question_rate"]
    )
    crosstalk_citation_count = sum(item["crosstalk_citation_count"] or 0 for item in quality_per_qid.values())
    crosstalk_citation_total = sum(item["crosstalk_citation_total"] or 0 for item in quality_per_qid.values())
    ipu_rows = [item for item in quality_per_qid.values() if item["ipu"] is not None]
    ipu_count = sum(item["ipu"] is True for item in ipu_rows)
    drift_values = [item["drift_guard_available"] for item in loop_per_qid.values() if item["drift_guard_available"] is not None]
    drift_guard_available = all(drift_values) if drift_values else None
    fixed_violations = sorted(
        qid for qid, item in loop_per_qid.items() if item["tool_calls"] != 1
    ) if arm == "react_fixed" else []

    summary = {
        "mode": mode,
        "arm": arm,
        "questions": len(questions),
        "result_rows": len(all_rows),
        "quality_rows": len(results),
        "quality_denominator": "non-error rows only",
        "loop_denominator": "all react rows including error/budget_exhausted" if arm != "baseline" else "baseline loop metrics not applicable",
        "missing_results": missing,
        "errors": {"skipped_count": len(skipped_errors), "details": list(skipped_errors)},
        "drift_guard_available": drift_guard_available,
        "contract": {
            "fixed_exactly_one_search": (
                {"passed": not fixed_violations, "violations": fixed_violations, "expected_tool_calls": 1}
                if arm == "react_fixed" else None
            )
        },
        "gt": {
            "documents_total": gt_total,
            "document_coverage": metric(gt_in_evidence, gt_total, DEFINITIONS["gt_document_coverage"]),
            "avg_position": _stats(item["gt_avg_position"] for item in quality_per_qid.values()),
            "first": _rate_metric((item["gt_first"] for item in quality_per_qid.values()), "第一条 evidence 是否属于 GT 文档。"),
        },
        "fact_coverage": metric(facts_covered, facts_total, DEFINITIONS["fact_coverage"]),
        "judge_correct": _rate_metric((item["judge_correct"] for item in quality_per_qid.values()), DEFINITIONS["judge_correct"]),
        "content_correct": _rate_metric((item["content_correct"] for item in quality_per_qid.values()), DEFINITIONS["content_correct"]),
        "arbitration_rows": sum(item["arbitration_needed"] for item in quality_per_qid.values()),
        "b5": metric(int(b2_summary["gt_flow"]["b5"]), int(b2_summary["gt_flow"]["b5_denominator"]), DEFINITIONS["b5"]),
        "ref_strict": metric(ref_true, len(ref_rows), DEFINITIONS["ref_strict"]),
        "crosstalk": {
            "question": crosstalk_question,
            "citations": metric(crosstalk_citation_count, crosstalk_citation_total, DEFINITIONS["crosstalk_citation_rate"]),
        },
        "ipu": metric(ipu_count, len(ipu_rows), DEFINITIONS["ipu"]),
        "loop": {
            "rows_total": len(loop_per_qid),
            "actual_retrieval_rounds": _stats(item["actual_retrieval_rounds"] for item in loop_per_qid.values()),
            "planner_calls": _stats(item["planner_calls"] for item in loop_per_qid.values()),
            "query_count": _stats(item["query_count"] for item in loop_per_qid.values()),
            "tool_calls": _stats(item["tool_calls"] for item in loop_per_qid.values()),
            "evidence_count": _stats(item["evidence_count"] for item in loop_per_qid.values()),
            "early_exit_rate": _rate_metric((item["early_exit"] for item in loop_per_qid.values()), DEFINITIONS["early_exit_rate"]),
            "budget_exhausted_rate": _rate_metric((item["budget_exhausted"] for item in loop_per_qid.values()), DEFINITIONS["budget_exhausted_rate"]),
            "no_new_evidence_stop_rate": _rate_metric((item["no_new_evidence_stop"] for item in loop_per_qid.values()), DEFINITIONS["no_new_evidence_stop_rate"]),
            "query_drift_rate": _rate_metric((item["query_drift"] for item in loop_per_qid.values()), DEFINITIONS["query_drift_rate"]),
        },
        "tokens": {
            "planner_prompt": _stats(item["planner_prompt_tokens"] for item in loop_per_qid.values()),
            "planner_completion": _stats(item["planner_completion_tokens"] for item in loop_per_qid.values()),
            "planner_total": _stats(item["planner_total_tokens"] for item in loop_per_qid.values()),
            "generator_prompt": _stats(item["generator_prompt_tokens"] for item in loop_per_qid.values()),
            "generator_completion": _stats(item["generator_completion_tokens"] for item in loop_per_qid.values()),
            "generator_total": _stats(item["generator_total_tokens"] for item in loop_per_qid.values()),
        },
        "latency_ms": {
            "initial_retrieval": _stats(item["initial_retrieval_latency_ms"] for item in loop_per_qid.values()),
            "planner": _stats(item["planner_latency_ms"] for item in loop_per_qid.values()),
            "generator": _stats(item["generator_latency_ms"] for item in loop_per_qid.values()),
            "loop": _stats(item["loop_latency_ms"] for item in loop_per_qid.values()),
            "judge": _stats(item["judge_latency_ms"] for item in loop_per_qid.values()),
        },
        "cost": {
            "rows_total": len(loop_per_qid),
            "tokens": _stats(item["cost_tokens"] for item in loop_per_qid.values()),
            "latency_ms": _stats(item["cost_latency_ms"] for item in loop_per_qid.values()),
        },
        "answer_chars": _stats(item["answer_chars"] for item in quality_per_qid.values()),
    }
    return summary, quality_per_qid


PAIRED_METRICS = (
    "gt_document_coverage",
    "gt_avg_position",
    "fact_coverage",
    "judge_correct",
    "content_correct",
    "b5",
    "ref_strict",
    "ipu",
    "crosstalk_question",
    "actual_retrieval_rounds",
    "query_count",
    "tool_calls",
    "planner_calls",
    "evidence_count",
    "planner_total_tokens",
    "generator_total_tokens",
    "initial_retrieval_latency_ms",
    "planner_latency_ms",
    "generator_latency_ms",
    "judge_latency_ms",
    "cost_tokens",
    "cost_latency_ms",
    "answer_chars",
)


def paired_metrics(
    baseline: Mapping[str, Mapping[str, Any]],
    arm: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    qids = sorted(set(baseline) & set(arm))
    metrics: dict[str, Any] = {}
    for key in PAIRED_METRICS:
        pairs = [
            (float(baseline[qid][key]), float(arm[qid][key]))
            for qid in qids
            if baseline[qid].get(key) is not None and arm[qid].get(key) is not None
        ]
        if not pairs:
            metrics[key] = {"n": 0, "baseline": None, "arm": None, "delta": None}
            continue
        baseline_mean = round(statistics.fmean(left for left, _ in pairs), 6)
        arm_mean = round(statistics.fmean(right for _, right in pairs), 6)
        metrics[key] = {
            "n": len(pairs),
            "baseline": baseline_mean,
            "arm": arm_mean,
            "delta": round(arm_mean - baseline_mean, 6),
        }
    return {
        "n": len(qids),
        "metrics": metrics,
        "per_qid": [
            {"qid": qid, "baseline": dict(baseline[qid]), "arm": dict(arm[qid])}
            for qid in qids
        ],
    }


def _summary_rate(summary: Mapping[str, Any], *path: str) -> float | None:
    value: Any = summary
    for key in path:
        if not isinstance(value, Mapping):
            return None
        value = value.get(key)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _within_cost_limit(baseline: float | None, arm: float | None) -> bool:
    if baseline is None or arm is None:
        return False
    return arm <= baseline * COST_LIMIT_RATIO


def diagnose_scope(
    baseline_summary: Mapping[str, Any],
    arm_summary: Mapping[str, Any],
    paired: Mapping[str, Any],
) -> dict[str, Any]:
    improved: list[str] = []
    primary: dict[str, Any] = {}
    for name, direction in PRIMARY_DIRECTIONS.items():
        delta = paired["metrics"][name]["delta"]
        is_improved = delta is not None and direction * delta > 0
        primary[name] = {"direction": "higher" if direction > 0 else "lower", "delta": delta, "improved": is_improved}
        if is_improved:
            improved.append(name)

    guards: dict[str, Any] = {}
    for name, path in (
        ("crosstalk_question_not_worse", ("crosstalk", "question", "rate")),
        ("crosstalk_citation_not_worse", ("crosstalk", "citations", "rate")),
        ("ref_strict_not_worse", ("ref_strict", "rate")),
    ):
        baseline_value = _summary_rate(baseline_summary, *path)
        arm_value = _summary_rate(arm_summary, *path)
        passed = baseline_value is not None and arm_value is not None and arm_value <= baseline_value
        guards[name] = {"passed": passed, "baseline": baseline_value, "arm": arm_value}

    fixed_contract = (arm_summary.get("contract") or {}).get("fixed_exactly_one_search")
    if fixed_contract is not None:
        guards["fixed_exactly_one_search"] = dict(fixed_contract)

    drift_available = arm_summary.get("drift_guard_available")
    drift_rate = _summary_rate(arm_summary, "loop", "query_drift_rate", "rate")
    guards["query_drift_zero"] = {
        "available": drift_available,
        "passed": drift_available is True and drift_rate == 0,
        "arm": drift_rate,
    }

    cost_checks: dict[str, Any] = {}
    for cost_name, path in (("tokens", ("cost", "tokens")), ("latency_ms", ("cost", "latency_ms"))):
        for stat in ("p50", "max"):
            baseline_value = _summary_rate(baseline_summary, *path, stat)
            arm_value = _summary_rate(arm_summary, *path, stat)
            cost_checks[f"{cost_name}_{stat}"] = {
                "passed": _within_cost_limit(baseline_value, arm_value),
                "baseline": baseline_value,
                "arm": arm_value,
                "limit": baseline_value * COST_LIMIT_RATIO if baseline_value is not None else None,
            }
    guards["cost_within_50_percent"] = {"passed": all(item["passed"] for item in cost_checks.values()), "checks": cost_checks}

    b5_delta = paired["metrics"]["b5"]["delta"]
    guards["b5_not_worse"] = {"passed": b5_delta is None or b5_delta <= 0, "delta": b5_delta}
    passed = len(improved) >= 2 and all(item.get("passed") is True for item in guards.values())
    return {
        "passed": passed,
        "improved_primary_count": len(improved),
        "improved_primary": improved,
        "primary": primary,
        "guardrails": guards,
        "cost_limit_ratio": COST_LIMIT_RATIO,
    }


def load_groups(questions: Mapping[str, Mapping[str, Any]], manifest_path: str | Path) -> dict[str, set[str]]:
    manifest_path = Path(manifest_path)
    if not manifest_path.is_file():
        return {
            "all": set(questions),
            "simple": {qid for qid, question in questions.items() if str(question.get("type") or "") == "basic"},
            "complex": {qid for qid, question in questions.items() if str(question.get("type") or "") != "basic"},
        }
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    groups = {"all": set(questions)}
    for group, key in (("simple", "simple_qids"), ("complex", "complex_qids")):
        declared = {str(qid) for qid in (manifest.get(key) or [])}
        groups[group] = declared & set(questions)
    return groups


def analyze(
    results_dir: str | Path,
    questions_path: str | Path,
    db_path: str | Path,
    sample_manifest_path: str | Path,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    generated_at = normalize_timestamp(generated_at)
    questions = load_questions(questions_path)
    groups = load_groups(questions, sample_manifest_path)
    all_results = load_probe_results(results_dir)
    results: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    error_details: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for key, rows in all_results.items():
        results[key] = {}
        error_details[key] = []
        for qid, row in rows.items():
            error = str(row.get("error") or "").strip()
            if error:
                error_details[key].append({"qid": qid, "error": error})
            else:
                results[key][qid] = row
    family = load_family(db_path)
    result_provenance = {
        str(result_path(Path(results_dir), arm, mode)): {
            "sha256": sha256_file(result_path(Path(results_dir), arm, mode)),
            "rows": len(all_results[(mode, arm)]),
            "valid_rows": len(results[(mode, arm)]),
            "error_rows": len(error_details[(mode, arm)]),
        }
        for mode in MODES
        for arm in ARMS
    }
    provenance = {
        "questions": {"path": str(Path(questions_path).resolve()), "sha256": sha256_file(questions_path)},
        "sample_manifest": {"path": str(Path(sample_manifest_path).resolve()), "sha256": sha256_file(sample_manifest_path)},
        "results": result_provenance,
    }

    summaries: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    per_qid: dict[str, dict[str, dict[str, dict[str, dict[str, Any]]]]] = {}
    for mode in MODES:
        summaries[mode] = {}
        per_qid[mode] = {}
        for arm in ARMS:
            summaries[mode][arm] = {}
            per_qid[mode][arm] = {}
            for group in GROUPS:
                qids = groups[group]
                group_questions = {qid: question for qid, question in questions.items() if qid in qids}
                group_results = {qid: row for qid, row in results[(mode, arm)].items() if qid in qids}
                group_all = {qid: row for qid, row in all_results[(mode, arm)].items() if qid in qids}
                summary, rows = summarize_arm(
                    mode, arm, group_questions, group_results, family,
                    generated_at=generated_at, provenance=provenance,
                    skipped_errors=[item for item in error_details[(mode, arm)] if item["qid"] in qids],
                    loop_results=group_all,
                )
                summaries[mode][arm][group] = summary
                per_qid[mode][arm][group] = rows

    paired: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    verdicts: dict[str, dict[str, dict[str, dict[str, Any]]]] = {}
    for mode in MODES:
        paired[mode] = {}
        verdicts[mode] = {}
        for arm in ARMS[1:]:
            paired[mode][arm] = {}
            verdicts[mode][arm] = {}
            for group in GROUPS:
                pair = paired_metrics(per_qid[mode]["baseline"][group], per_qid[mode][arm][group])
                paired[mode][arm][group] = pair
                verdicts[mode][arm][group] = diagnose_scope(
                    summaries[mode]["baseline"][group], summaries[mode][arm][group], pair
                )

    overall_questions = {f"Mode{mode}/{qid}": question for mode in MODES for qid, question in questions.items()}
    overall_groups = {
        group: {f"Mode{mode}/{qid}" for mode in MODES for qid in groups[group]}
        for group in GROUPS
    }
    summaries["overall"] = {}
    per_qid["overall"] = {}
    paired["overall"] = {}
    verdicts["overall"] = {}
    for arm in ARMS:
        summaries["overall"][arm] = {}
        per_qid["overall"][arm] = {}
        combined_all = {f"Mode{mode}/{qid}": row for mode in MODES for qid, row in all_results[(mode, arm)].items()}
        combined_valid = {f"Mode{mode}/{qid}": row for mode in MODES for qid, row in results[(mode, arm)].items()}
        for group in GROUPS:
            qids = overall_groups[group]
            group_questions = {qid: question for qid, question in overall_questions.items() if qid in qids}
            group_results = {qid: row for qid, row in combined_valid.items() if qid in qids}
            group_all = {qid: row for qid, row in combined_all.items() if qid in qids}
            summary, rows = summarize_arm(
                "overall", arm, group_questions, group_results, family,
                generated_at=generated_at, provenance=provenance,
                skipped_errors=[item for mode in MODES for item in error_details[(mode, arm)] if f"Mode{mode}/{item['qid']}" in qids],
                loop_results=group_all,
            )
            summaries["overall"][arm][group] = summary
            per_qid["overall"][arm][group] = rows
    for arm in ARMS[1:]:
        paired["overall"][arm] = {}
        verdicts["overall"][arm] = {}
        for group in GROUPS:
            pair = paired_metrics(per_qid["overall"]["baseline"][group], per_qid["overall"][arm][group])
            paired["overall"][arm][group] = pair
            verdicts["overall"][arm][group] = diagnose_scope(
                summaries["overall"]["baseline"][group], summaries["overall"][arm][group], pair
            )

    per_question: list[dict[str, Any]] = []
    for mode in MODES:
        for arm in ARMS:
            for qid in questions:
                row = all_results[(mode, arm)].get(qid)
                if row is None:
                    continue
                item = per_qid_metrics(row, questions[qid], {}, arm)
                per_question.append({
                    "mode": mode,
                    "arm": arm,
                    "qid": qid,
                    "type": questions[qid].get("type"),
                    "group": "simple" if qid in groups["simple"] else "complex" if qid in groups["complex"] else "all",
                    "error": str(row.get("error") or ""),
                    "exit_reason": item["exit_reason"],
                    "remaining_gaps": item["remaining_gaps"],
                    "covered_aspects": item["covered_aspects"],
                    "exhausted_budget": item["exhausted_budget"],
                    "query_drift": item["query_drift"],
                    "drift_projects": item["drift_projects"],
                    "scope_violation_refs": item["scope_violation_refs"],
                    "order_policy": str(row.get("order_policy") or ""),
                    "initial_evidence_replicated": item["initial_evidence_replicated"],
                    "evidence_scores": list(row.get("evidence_scores") or []),
                    "actual_retrieval_rounds": item["actual_retrieval_rounds"],
                    "planner_calls": item["planner_calls"],
                    "tool_calls": item["tool_calls"],
                    "query_count": item["query_count"],
                    "evidence_count": item["evidence_count"],
                })

    return {
        "schema_version": "react-auto-probe-summary-v2",
        "generated_at": generated_at,
        "inputs": provenance,
        "family": family.provenance(),
        "groups": {group: sorted(qids) for group, qids in groups.items()},
        "definitions": DEFINITIONS,
        "errors": {
            "total_skipped_rows": sum(len(items) for items in error_details.values()),
            "by_file": {f"Mode{mode}/{arm}": error_details[(mode, arm)] for mode in MODES for arm in ARMS},
        },
        "arms": summaries,
        "paired_baseline_to_arm": paired,
        "verdicts": verdicts,
        "per_question": per_question,
        "limitations": LIMITATIONS,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    repo_root = SCRIPT_DIR.parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", default="<QAQ_RESULTS>/bench-results/react-auto-128k-probe")
    parser.add_argument("--questions", default=str(SCRIPT_DIR / "questions-3.jsonl"))
    parser.add_argument("--db", default=str(repo_root / "bench.db"))
    parser.add_argument("--sample-manifest", default=str(SCRIPT_DIR / "sample-manifest.json"))
    parser.add_argument("--output", default=None, help="default: <results-dir>/summary.json")
    parser.add_argument("--generated-at", default=None, help="RFC3339 timestamp; default now")
    parser.add_argument("--reassemble", action="store_true", help="rebuild aggregate JSONL from rows/*.json before analysis")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output = Path(args.output) if args.output else Path(args.results_dir) / "summary.json"
    if args.reassemble:
        reassemble_results(args.results_dir)
    summary = analyze(
        args.results_dir, args.questions, args.db, args.sample_manifest,
        generated_at=args.generated_at,
    )
    write_json(output, summary)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
