#!/usr/bin/env python3
"""Offline summary for the GT-front / GT-inject / GT-oracle probe.

The script is read-only with respect to benchmark inputs.  It reuses the
answer-quality family and B2 helpers so B5/ref_strict keep the archived
semantics, while adding document-level GT position/coverage and paired deltas.
"""

from __future__ import annotations

import argparse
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
    load_questions,
    load_results,
    metric,
    normalize_timestamp,
    ratio,
    sha256_file,
    write_json,
)

ARMS = ("baseline", "gt_front", "gt_inject", "gt_oracle")
MODES = ("A", "B")
SIGNIFICANT_DELTA = 0.25

DEFINITIONS = {
    "gt_document_coverage": "按 question.expect_refs 的 doc path 去重；分子为当前臂 evidence_refs 命中的唯一 GT 文档数。",
    "gt_in_candidate_pool": "通过 bench 资格门（deprecated/unresolved 丢弃，signals.QualifiedFor）的候选池中至少出现一次的 GT 文档数。K=20 仅是 retrieve 请求值，服务端可能返回更大 RRF 池。",
    "gt_avg_position": "每个在场 GT 文档首次出现位置（1-based）的算术均值；缺席文档不进入位置分母。",
    "gt_first": "当前臂第一条 evidence 是否属于 GT 文档。",
    "fact_coverage": "judge_v3.facts 中 verdict=1 的要点数 / 要点总数。",
    "judge_correct": "judge_v3.correct=1；分母为无 error 且 correct 为 0/1 的行。",
    "content_correct": "由 judge_v3.facts 派生：要点非空且全部 verdict=1；不含动作/额外断言仲裁。",
    "b5": "GT 在场、GT 被引用且 judge_v3.correct=0；分母为 GT 在场且被引用且有可用 judge 的题。",
    "ref_strict": "复用 answer-quality/b2_support.py：machine 有 GT 题按结构化 citations 复算；constrained 用引用子集。",
    "gt_not_in_pool": "通过资格门的候选池完全缺失的 GT 文档；按题与文档两种粒度披露。",
    "gt_dropped_due_budget": "GT 已可取得（候选池命中或 gt_oracle 已加载）但因 top-k 未入选；not_in_pool 且未加载的文档不计入。",
    "paired_delta": "同 qid 配对，臂值减 baseline 值；B5 下降才是改善，位置/成本下降才是改善。",
}

LIMITATIONS = [
    "样本仅 4 题 × 2 mode；0.25 的显著阈值对应 4 题中的 1 题或 8 题中的 2 题，只能作为诊断信号。",
    "GT 只按 expect_refs 的 doc path 去重；不把 gold_answer、answer_facts、notes 或 judge 标签注入生成 prompt。",
    "gt_oracle 是 oracle 上界，不是生产召回方案；它只补候选池外的 GT 文档，并用 config embedding 模型按 question/block cosine 选块。",
    "content_correct 是 facts 全对的派生量，不等于 judge_v3.correct；后者还包含额外断言与动作契约。",
    "B5/ref_strict 复用现有家族口径；GT document coverage/position 则严格使用 doc path，不跨家族回退。",
    "候选池已按 bench 资格门过滤；K=20 是请求值，服务端可能返回更大 RRF 池，raw/qualified pool size 逐行披露。",
    "带 error 的结果行不进入指标分母，并在 errors 字段中披露。",
]


def result_path(results_dir: Path, arm: str, mode: str) -> Path:
    return results_dir / f"probe-{arm}-mode{mode}.jsonl"


def load_probe_results(results_dir: str | Path) -> dict[tuple[str, str], dict[str, dict[str, Any]]]:
    root = Path(results_dir)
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


def per_qid_metrics(
    row: Mapping[str, Any],
    question: Mapping[str, Any],
    b2_row: Mapping[str, Any],
) -> dict[str, Any]:
    judge = row.get("judge_v3")
    judge = judge if isinstance(judge, dict) else {}
    judge_error = str(judge.get("error") or "").strip()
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
    judge_correct = correct if not judge_error else None
    if judge_error or not facts_total or len(valid_verdicts) != facts_total:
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
    gt_first = row.get("gt_first_count")
    if gt_first is None:
        refs = row.get("evidence_refs") or []
        gt_first = int(bool(refs) and doc_path(str(refs[0])) in set(gt_docs))

    tokens = row.get("tokens") if isinstance(row.get("tokens"), dict) else {}
    return {
        "gt_document_coverage": gt_coverage,
        "gt_in_evidence": int(gt_in_evidence),
        "gt_docs_total": int(gt_docs_total),
        "gt_avg_position": float(gt_avg_position) if gt_avg_position is not None else None,
        "gt_first": int(gt_first or 0),
        "gt_in_candidate_pool": int(row.get("gt_in_candidate_pool") or 0),
        "raw_pool_size": int(row.get("raw_pool_size") or 0),
        "qualified_pool_size": int(row.get("qualified_pool_size") or 0),
        "gt_not_in_pool": bool(row.get("gt_not_in_pool")),
        "gt_dropped_due_budget": bool(row.get("gt_dropped_due_budget")),
        "fact_coverage": fact_coverage,
        "facts_covered": facts_covered,
        "facts_total": facts_total,
        "judge_correct": judge_correct,
        "content_correct": content_correct,
        "b5": b2_row.get("b5"),
        "ref_strict": b2_row.get("recomputed_ref_strict"),
        "answer_chars": len(str(row.get("answer") or "")),
        "prompt_tokens": _number(tokens.get("prompt_tokens")),
        "completion_tokens": _number(tokens.get("completion_tokens")),
        "total_tokens": _number(tokens.get("total_tokens")),
        "cached_tokens": _number(tokens.get("cached_tokens")),
        "latency_ms": _number(row.get("latency_ms")),
    }


def _number(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _rate_metric(values: Iterable[int | float | None], definition: str) -> dict[str, Any]:
    usable = [float(value) for value in values if value is not None]
    return metric(int(round(sum(usable))), len(usable), definition)


def _stats(values: Iterable[int | float | None]) -> dict[str, Any]:
    usable = [float(value) for value in values if value is not None]
    if not usable:
        return {"n": 0, "mean": None, "min": None, "max": None, "sum": None}
    return {
        "n": len(usable),
        "mean": round(statistics.fmean(usable), 6),
        "min": min(usable),
        "max": max(usable),
        "sum": round(sum(usable), 6),
    }


def _adapt_result_for_b2(row: Mapping[str, Any]) -> dict[str, Any]:
    adapted = dict(row)
    judge = row.get("judge_v3")
    if judge is None:
        judge = row.get("judge")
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
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    unknown = sorted(set(results) - set(questions))
    if unknown:
        raise EvaluationError(f"Mode{mode}/{arm} has unknown qids: {unknown[:5]}")
    missing = sorted(set(questions) - set(results))

    adapted = {qid: _adapt_result_for_b2(row) for qid, row in results.items()}
    b2_summary, b2_rows, _ = evaluate_b2_arm(
        f"Mode{mode}", questions, adapted, family,
        generated_at=generated_at, provenance=provenance,
    )
    b2_by_qid = {row["qid"]: row for row in b2_rows}
    per_qid = {
        qid: per_qid_metrics(results[qid], questions[qid], b2_by_qid[qid])
        for qid in results
    }

    gt_total = sum(len(unique_gt_docs(question)) for question in questions.values())
    gt_in_evidence = sum(item["gt_in_evidence"] for item in per_qid.values())
    gt_in_candidate_pool = sum(item["gt_in_candidate_pool"] for item in per_qid.values())
    positions = [
        position
        for qid in results
        for position in row_gt_positions(results[qid], questions[qid]).values()
    ]
    gt_qids = [qid for qid, question in questions.items() if unique_gt_docs(question)]
    full_coverage = sum(
        qid in per_qid
        and per_qid[qid]["gt_in_evidence"] == per_qid[qid]["gt_docs_total"]
        for qid in gt_qids
    )
    facts_covered = sum(item["facts_covered"] for item in per_qid.values())
    facts_total = sum(item["facts_total"] for item in per_qid.values())
    judge_correct = _rate_metric(
        (item["judge_correct"] for item in per_qid.values()), DEFINITIONS["judge_correct"]
    )
    content_correct = _rate_metric(
        (item["content_correct"] for item in per_qid.values()), DEFINITIONS["content_correct"]
    )
    b5_denominator = int(b2_summary["gt_flow"]["b5_denominator"])
    b5_count = int(b2_summary["gt_flow"]["b5"])
    ref_rows = [item for item in per_qid.values() if item["ref_strict"] is not None]
    ref_true = sum(item["ref_strict"] is True for item in ref_rows)
    not_in_pool_qids = sorted(qid for qid, item in per_qid.items() if item["gt_not_in_pool"])
    dropped_qids = sorted(qid for qid, item in per_qid.items() if item["gt_dropped_due_budget"])
    oracle_selections = [
        selection
        for row in results.values()
        for selection in (row.get("oracle_selections") or [])
        if isinstance(selection, dict)
    ]

    summary = {
        "mode": mode,
        "arm": arm,
        "questions": len(questions),
        "result_rows": len(results),
        "missing_results": missing,
        "errors": {
            "skipped_count": len(skipped_errors),
            "details": list(skipped_errors),
        },
        "gt": {
            "documents_total": gt_total,
            "document_coverage": metric(gt_in_evidence, gt_total, DEFINITIONS["gt_document_coverage"]),
            "full_coverage": metric(full_coverage, len(gt_qids), "至少一个 GT 文档的题中，全部 GT 文档均在场的题占比；缺失结果按未覆盖计。"),
            "in_candidate_pool": metric(gt_in_candidate_pool, gt_total, DEFINITIONS["gt_in_candidate_pool"]),
            "avg_position": _stats(positions),
            "first": _rate_metric((item["gt_first"] for item in per_qid.values()), DEFINITIONS["gt_first"]),
            "not_in_pool": {
                "questions": len(not_in_pool_qids),
                "qids": not_in_pool_qids,
                "documents": sum(
                    len(results[qid].get("gt_not_in_pool_docs") or []) for qid in not_in_pool_qids
                ),
            },
            "dropped_due_budget": {
                "questions": len(dropped_qids),
                "qids": dropped_qids,
                "documents": sum(
                    len(results[qid].get("gt_dropped_due_budget_docs") or []) for qid in dropped_qids
                ),
            },
        },
        "candidate_pool": {
            "raw_size": _stats(item["raw_pool_size"] for item in per_qid.values()),
            "qualified_size": _stats(item["qualified_pool_size"] for item in per_qid.values()),
        },
        "oracle": {
            "selections": len(oracle_selections),
            "candidate_blocks": sum(int(item.get("candidate_blocks") or 0) for item in oracle_selections),
            "methods": sorted({str(item.get("method") or "") for item in oracle_selections if item.get("method")}),
        },
        "fact_coverage": metric(facts_covered, facts_total, DEFINITIONS["fact_coverage"]),
        "judge_correct": judge_correct,
        "content_correct": content_correct,
        "b5": metric(b5_count, b5_denominator, DEFINITIONS["b5"]),
        "ref_strict": metric(ref_true, len(ref_rows), DEFINITIONS["ref_strict"]),
        "answer_chars": _stats(item["answer_chars"] for item in per_qid.values()),
        "tokens": {
            key: _stats(item[key] for item in per_qid.values())
            for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cached_tokens")
        },
        "latency_ms": _stats(item["latency_ms"] for item in per_qid.values()),
        "judge_v3_errors": sum(
            bool(str((results[qid].get("judge_v3") or {}).get("error") or "").strip())
            for qid in results
        ),
    }
    return summary, per_qid


PAIRED_METRICS = (
    "gt_document_coverage",
    "gt_avg_position",
    "gt_first",
    "fact_coverage",
    "judge_correct",
    "content_correct",
    "b5",
    "ref_strict",
    "answer_chars",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "latency_ms",
    "gt_not_in_pool",
    "gt_dropped_due_budget",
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
            {
                "qid": qid,
                "baseline": dict(baseline[qid]),
                "arm": dict(arm[qid]),
            }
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


def diagnose_scope(
    summaries: Mapping[str, Mapping[str, Any]],
    paired: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    front = paired["gt_front"]["metrics"]
    inject = paired["gt_inject"]["metrics"]
    front_quality = [
        front[name]["delta"] for name in ("judge_correct", "content_correct")
        if front[name]["delta"] is not None
    ]
    inject_quality = [
        inject[name]["delta"] for name in ("judge_correct", "content_correct")
        if inject[name]["delta"] is not None
    ]
    front_delta = max(front_quality) if front_quality else None
    inject_delta = max(inject_quality) if inject_quality else None
    fact_delta = inject["fact_coverage"]["delta"]
    oracle_inject_deltas = [
        _summary_rate(summaries["gt_oracle"], name, "rate")
        - _summary_rate(summaries["gt_inject"], name, "rate")
        for name in ("judge_correct", "content_correct")
        if _summary_rate(summaries["gt_oracle"], name, "rate") is not None
        and _summary_rate(summaries["gt_inject"], name, "rate") is not None
    ]
    oracle_delta = max(oracle_inject_deltas) if oracle_inject_deltas else None
    not_in_pool = int(summaries["gt_inject"]["gt"]["not_in_pool"]["questions"])
    baseline_quality = [
        inject[name]["baseline"] for name in ("judge_correct", "content_correct")
        if inject[name].get("baseline") is not None
    ]
    baseline_below_ceiling = any(value < 1 for value in baseline_quality)

    candidates = {
        "position_attention_bottleneck": front_delta is not None and front_delta >= SIGNIFICANT_DELTA,
        "coverage_recall_bottleneck": (
            inject_delta is not None and front_delta is not None
            and inject_delta >= SIGNIFICANT_DELTA and front_delta < SIGNIFICANT_DELTA
        ),
        "supplemental_recall_bottleneck": not_in_pool > 0 and oracle_delta is not None and oracle_delta > 0,
        "generation_utilization_bottleneck": (
            inject_delta is not None and inject_delta <= 0 and baseline_below_ceiling
        ),
        "coverage_signal_not_answer_quality": (
            fact_delta is not None and inject_delta is not None
            and fact_delta > 0 and inject_delta <= 0
        ),
    }
    priority = (
        "position_attention_bottleneck",
        "coverage_recall_bottleneck",
        "supplemental_recall_bottleneck",
        "generation_utilization_bottleneck",
        "coverage_signal_not_answer_quality",
    )
    selected = next((key for key in priority if candidates[key]), None)
    flags = {key: key == selected for key in priority}
    conclusion_text = {
        "position_attention_bottleneck": "GT-front 带来明显答案质量改善：位置/注意力可能是瓶颈。",
        "coverage_recall_bottleneck": "GT-inject 明显改善而 GT-front 未达阈值：证据覆盖/召回可能是瓶颈。",
        "supplemental_recall_bottleneck": "候选池缺 GT 且 GT-oracle 相对 GT-inject 改善：查询分解/补充召回值得优先排查。",
        "generation_utilization_bottleneck": "GT-inject 后答案质量未改善：生成利用/推理可能是瓶颈。",
        "coverage_signal_not_answer_quality": "fact coverage 提升但答案质量未提升：覆盖信号不能直接等同于答案质量。",
    }
    conclusions = [conclusion_text[selected]] if selected else [
        "当前样本未触发明确瓶颈阈值，或 inject delta 不可用；不下因果结论。"
    ]
    return {
        "significant_delta": SIGNIFICANT_DELTA,
        "observed": {
            "gt_front_quality_delta": front_delta,
            "gt_inject_quality_delta": inject_delta,
            "gt_inject_fact_coverage_delta": fact_delta,
            "gt_oracle_minus_gt_inject_quality_delta": oracle_delta,
            "gt_not_in_pool_questions": not_in_pool,
            "baseline_below_ceiling": baseline_below_ceiling,
        },
        "flags": flags,
        "conclusions": conclusions,
    }


def analyze(
    results_dir: str | Path,
    questions_path: str | Path,
    db_path: str | Path,
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    generated_at = normalize_timestamp(generated_at)
    questions = load_questions(questions_path)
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
        "results": result_provenance,
    }

    summaries: dict[str, dict[str, Any]] = {}
    per_qid: dict[str, dict[str, dict[str, Any]]] = {}
    for mode in MODES:
        summaries[mode] = {}
        per_qid[mode] = {}
        for arm in ARMS:
            summary, rows = summarize_arm(
                mode, arm, questions, results[(mode, arm)], family,
                generated_at=generated_at, provenance=provenance,
                skipped_errors=error_details[(mode, arm)],
            )
            summaries[mode][arm] = summary
            per_qid[mode][arm] = rows

    paired: dict[str, Any] = {}
    for mode in MODES:
        paired[mode] = {
            arm: paired_metrics(per_qid[mode]["baseline"], per_qid[mode][arm])
            for arm in ARMS[1:]
        }
    overall_baseline = {
        f"Mode{mode}/{qid}": row
        for mode in MODES
        for qid, row in per_qid[mode]["baseline"].items()
    }
    paired["overall"] = {}
    for arm in ARMS[1:]:
        overall_arm = {
            f"Mode{mode}/{qid}": row
            for mode in MODES
            for qid, row in per_qid[mode][arm].items()
        }
        paired["overall"][arm] = paired_metrics(overall_baseline, overall_arm)

    overall_summaries = {
        arm: {
            "judge_correct": _combined_rate(summaries[mode][arm]["judge_correct"] for mode in MODES),
            "content_correct": _combined_rate(summaries[mode][arm]["content_correct"] for mode in MODES),
            "gt": {
                "not_in_pool": {
                    "questions": sum(summaries[mode][arm]["gt"]["not_in_pool"]["questions"] for mode in MODES)
                }
            },
        }
        for arm in ARMS
    }
    diagnosis = {
        mode: diagnose_scope(summaries[mode], paired[mode]) for mode in MODES
    }
    diagnosis["overall"] = diagnose_scope(overall_summaries, paired["overall"])

    return {
        "schema_version": "gt-injection-probe-summary-v2",
        "generated_at": generated_at,
        "inputs": provenance,
        "family": family.provenance(),
        "definitions": DEFINITIONS,
        "errors": {
            "total_skipped_rows": sum(len(items) for items in error_details.values()),
            "by_file": {
                f"Mode{mode}/{arm}": error_details[(mode, arm)]
                for mode in MODES
                for arm in ARMS
            },
        },
        "arms": summaries,
        "paired_baseline_to_arm": paired,
        "bottleneck_diagnosis": diagnosis,
        "limitations": LIMITATIONS,
    }


def _combined_rate(metrics: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    rows = list(metrics)
    numerator = sum(int(row.get("num") or 0) for row in rows)
    denominator = sum(int(row.get("den") or 0) for row in rows)
    return {"num": numerator, "den": denominator, "rate": ratio(numerator, denominator)}


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    repo_root = SCRIPT_DIR.parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", default="<QAQ_RESULTS>/bench-results/gt-injection-probe")
    parser.add_argument("--questions", default=str(SCRIPT_DIR / "questions-4.jsonl"))
    parser.add_argument("--db", default=str(repo_root / "bench.db"))
    parser.add_argument("--output", default=None, help="default: <results-dir>/summary.json")
    parser.add_argument("--generated-at", default=None, help="RFC3339 timestamp; default now")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output = Path(args.output) if args.output else Path(args.results_dir) / "summary.json"
    summary = analyze(
        args.results_dir, args.questions, args.db, generated_at=args.generated_at
    )
    write_json(output, summary)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
