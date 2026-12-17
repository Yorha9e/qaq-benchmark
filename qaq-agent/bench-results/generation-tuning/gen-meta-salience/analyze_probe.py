#!/usr/bin/env python3
"""Analyze GEN-META-1 outputs and apply the contract's decision rules."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
QAQ = HERE.parents[2]
sys.path.insert(0, str(QAQ / "bench-results/analysis/answer-quality"))
from common import load_family, load_questions, load_results, sha256_file  # noqa: E402
from b2_support import evaluate_b2_arm  # noqa: E402

ARMS = ("baseline", "meta_header", "meta_role")
PRIMARY_METRICS = (
    "fact_coverage_rate",
    "b5_rate",
    "ref_strict_rate",
    "supported_extra_per_row",
    "crosstalk_questions",
    "crosstalk_citations",
    "in_place_unused_rate",
)
HIGHER_BETTER = {
    "fact_coverage_rate": True,
    "b5_rate": False,
    "ref_strict_rate": True,
    "supported_extra_per_row": True,
    "crosstalk_questions": False,
    "crosstalk_citations": False,
    "in_place_unused_rate": False,
}
ZERO_COLUMNS = (
    "error_rows",
    "length_rows",
    "empty_answer_rows",
    "judge_missing_rows",
    "judge_error_rows",
    "evidence_truncated_rows",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def percentile(values: list[int | float], p: float) -> float | None:
    if not values:
        return None
    vals = sorted(values)
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def ratio(candidate: float | None, baseline: float | None) -> float | None:
    if candidate is None or baseline in (None, 0):
        return None
    return round(candidate / baseline, 6)


def metric_bool(row: dict, key: str) -> bool | None:
    value = (row.get("metrics") or {}).get(key)
    return value if isinstance(value, bool) else None


def is_no_evidence_judge(judge: dict) -> bool:
    return judge.get("judged") is False and judge.get("error") == "no_evidence"


def domain_of(source_ref: str) -> str:
    return source_ref.split("/", 1)[0] if "/" in source_ref else source_ref


def question_domains(question: dict) -> set[str]:
    value = question.get("project_domain")
    if isinstance(value, str):
        return {value}
    if isinstance(value, list):
        return {str(item) for item in value if str(item)}
    return set()


def citation_domain(citation: dict) -> str:
    if "domain" in citation:
        return str(citation.get("domain") or "")
    ref = str(citation.get("source_ref") or citation.get("ref") or "")
    return domain_of(ref)


def crosstalk_counts(rows: dict[str, dict], questions: dict[str, dict]) -> tuple[int, int]:
    citation_count = 0
    for qid, row in rows.items():
        domains = question_domains(questions[qid])
        if not domains:
            continue
        for citation in row.get("citations") or []:
            if citation_domain(citation) not in domains:
                citation_count += 1
    question_count = sum(bool((row.get("metrics") or {}).get("has_crosstalk")) for row in rows.values())
    return question_count, citation_count


def source_ref_format_drift(rows: dict[str, dict]) -> dict:
    answer_lines = 0
    citation_entries = 0
    for row in rows.values():
        answer_lines += sum("SourceRef:" in line for line in str(row.get("answer") or "").splitlines())
        for citation in row.get("citations") or []:
            ref = str(citation.get("source_ref") or citation.get("ref") or "")
            citation_entries += "SourceRef:" in ref
    return {
        "answer_lines": answer_lines,
        "citation_entries": citation_entries,
        "total": answer_lines + citation_entries,
    }


def ref_strict_stats(rows: dict[str, dict]) -> tuple[int, int]:
    applicable = [row for row in rows.values() if (row.get("metrics") or {}).get("ref_applicable") is True]
    hit = sum(metric_bool(row, "ref_strict") is True for row in applicable)
    return hit, len(applicable)


def judge_map(path: Path) -> dict[str, dict]:
    return {row["qid"]: row.get("judge_v3") or {} for row in load_jsonl(path)}


def arm_metrics(arm: str, rows: dict[str, dict], judges: dict[str, dict], questions: dict[str, dict], family, generated_at: str) -> dict:
    b2, question_rows, _ = evaluate_b2_arm(
        arm, questions, rows, family,
        generated_at=generated_at, provenance={}, expected_questions=24,
    )
    b5_count = b2["gt_flow"]["b5"]
    b5_denominator = b2["gt_flow"]["b5_denominator"]
    b5_rate = rate(b5_count, b5_denominator)
    ipu_count = b2["gt_flow"]["in_place_unused"]
    ipu_denominator = sum(row.get("in_place_unused") is not None for row in question_rows)
    ipu_rate = rate(ipu_count, ipu_denominator)

    facts_total = sum(len(judge.get("facts") or []) for judge in judges.values())
    facts_covered = sum(judge.get("facts_covered", 0) for judge in judges.values())
    supported_extra = sum(len(judge.get("supported_extra") or []) for judge in judges.values())
    judged = [judge for judge in judges.values() if judge.get("judged") and not judge.get("error")]
    content_correct = sum(judge.get("correct") == 1 for judge in judged)
    action_values = [metric_bool(row, "escalation_ok") for row in rows.values()]
    action_values = [value for value in action_values if value is not None]
    ref_hit, ref_denominator = ref_strict_stats(rows)
    ref_rate = rate(ref_hit, ref_denominator)
    crosstalk_questions, crosstalk_citations = crosstalk_counts(rows, questions)
    tokens = [row.get("tokens") or {} for row in rows.values()]
    total_tokens = [value for token in tokens if isinstance((value := token.get("total_tokens")), int) and value >= 0]
    latencies = [row.get("latency_ms") for row in rows.values() if isinstance(row.get("latency_ms"), int)]
    no_evidence_action_rows = sum(row.get("action") == "A4" for row in rows.values())
    expected_no_evidence_rows = sum(is_no_evidence_judge(judge) for judge in judges.values())
    arbitration = sum(bool(judge.get("arbitration_needed")) for judge in judges.values())
    special_qids = {
        qid for qid in questions
        if qid.startswith("erb_conflicting_info_") or qid in {"sup_010", "sup_014", "erb_high_level_0477"}
    }
    special_judges = [judges[qid] for qid in special_qids if qid in judges]
    special_judged = [judge for judge in special_judges if judge.get("judged") and not judge.get("error")]
    return {
        "rows": len(rows),
        "fact_coverage": {"covered": facts_covered, "total": facts_total, "rate": rate(facts_covered, facts_total)},
        "fact_coverage_rate": rate(facts_covered, facts_total),
        "b5": {"count": b5_count, "denominator": b5_denominator, "rate": b5_rate},
        "b5_rate": b5_rate,
        "in_place_unused": {"count": ipu_count, "denominator": ipu_denominator, "rate": ipu_rate},
        "in_place_unused_rate": ipu_rate,
        "ref_strict": {"hit": ref_hit, "denominator": ref_denominator, "rate": ref_rate},
        "ref_strict_rate": ref_rate,
        "supported_extra": supported_extra,
        "supported_extra_per_row": rate(supported_extra, len(rows)),
        "content_correct": {"correct": content_correct, "denominator": len(judged), "rate": rate(content_correct, len(judged))},
        "action_correct": {"correct": sum(value is True for value in action_values), "denominator": len(action_values), "rate": rate(sum(value is True for value in action_values), len(action_values))},
        "arbitration_rows": arbitration,
        "no_evidence_action_rows": no_evidence_action_rows,
        "expected_no_evidence_rows": expected_no_evidence_rows,
        "arbitration_or_no_evidence_rows": sum(
            bool(judges[qid].get("arbitration_needed"))
            or rows[qid].get("action") == "A4"
            or is_no_evidence_judge(judges[qid])
            for qid in rows
        ),
        "crosstalk_questions": crosstalk_questions,
        "crosstalk_citations": crosstalk_citations,
        "source_ref_format_drift": source_ref_format_drift(rows),
        "a3_global": {
            "qids": sorted(special_qids),
            "supported_extra": sum(len(judge.get("supported_extra") or []) for judge in special_judges),
            "content_correct": rate(sum(judge.get("correct") == 1 for judge in special_judged), len(special_judged)),
            "content_correct_denominator": len(special_judged),
        },
        "token_total": {"p50": percentile(total_tokens, 0.50), "max": max(total_tokens) if total_tokens else None},
        "latency_ms": {"p50": percentile(latencies, 0.50), "max": max(latencies) if latencies else None},
        "error_rows": sum(bool(row.get("error")) for row in rows.values()),
        "length_rows": sum(row.get("finish_reason") == "length" for row in rows.values()),
        "empty_answer_rows": sum(not str(row.get("answer") or "").strip() for row in rows.values()),
        "judge_missing_rows": sum(not judge.get("judged") and not is_no_evidence_judge(judge) for judge in judges.values()),
        "judge_error_rows": sum(bool(judge.get("error")) and not is_no_evidence_judge(judge) for judge in judges.values()),
        "evidence_truncated_rows": sum(bool(judge.get("evidence_truncated")) for judge in judges.values()),
    }


def zero_error_guardrail(metrics: dict) -> bool:
    return all(metrics.get(key) == 0 for key in ZERO_COLUMNS)


def compare_arms(baseline: dict, candidate: dict, baseline_rows: dict[str, dict], candidate_rows: dict[str, dict], questions: dict[str, dict]) -> dict:
    primary = {}
    for key in PRIMARY_METRICS:
        base_value, cand_value = baseline[key], candidate[key]
        improved = False
        if base_value is not None and cand_value is not None:
            improved = cand_value > base_value if HIGHER_BETTER[key] else cand_value < base_value
        primary[key] = {"baseline": base_value, "candidate": cand_value, "improved": improved}
    primary_wins = sum(item["improved"] for item in primary.values())
    token_p50_ratio = ratio(candidate["token_total"]["p50"], baseline["token_total"]["p50"])
    token_max_ratio = ratio(candidate["token_total"]["max"], baseline["token_total"]["max"])
    latency_p50_ratio = ratio(candidate["latency_ms"]["p50"], baseline["latency_ms"]["p50"])
    latency_max_ratio = ratio(candidate["latency_ms"]["max"], baseline["latency_ms"]["max"])
    baseline_zero = zero_error_guardrail(baseline)
    candidate_zero = zero_error_guardrail(candidate)
    guardrails = {
        "baseline_zero_error_length_empty_judge_evidence_truncated": baseline_zero,
        "zero_error_length_empty_judge_evidence_truncated": baseline_zero and candidate_zero,
        "paired_evidence_action_credit": all(
            candidate_rows[qid].get("evidence_refs") == baseline_rows[qid].get("evidence_refs")
            and candidate_rows[qid].get("action") == baseline_rows[qid].get("action")
            and candidate_rows[qid].get("answer_credit") == baseline_rows[qid].get("answer_credit")
            for qid in questions
        ),
        "supported_extra_not_decreased": candidate["supported_extra"] >= baseline["supported_extra"],
        "crosstalk_not_increased": candidate["crosstalk_questions"] <= baseline["crosstalk_questions"] and candidate["crosstalk_citations"] <= baseline["crosstalk_citations"],
        "a3_global_supported_extra_not_decreased": candidate["a3_global"]["supported_extra"] >= baseline["a3_global"]["supported_extra"],
        "a3_global_content_correct_not_decreased": (candidate["a3_global"]["content_correct"] or 0) >= (baseline["a3_global"]["content_correct"] or 0),
        "arbitration_no_evidence_not_increased": candidate["arbitration_or_no_evidence_rows"] <= baseline["arbitration_or_no_evidence_rows"],
        "token_p50_within_15pct": token_p50_ratio is not None and token_p50_ratio <= 1.15,
        "token_max_within_25pct": token_max_ratio is not None and token_max_ratio <= 1.25,
        "latency_p50_within_15pct": latency_p50_ratio is not None and latency_p50_ratio <= 1.15,
        "latency_max_within_25pct": latency_max_ratio is not None and latency_max_ratio <= 1.25,
    }
    return {
        "primary": primary,
        "primary_wins": primary_wins,
        "guardrails": guardrails,
        "guardrails_passed": all(guardrails.values()),
        "cost_ratios": {
            "token_p50": token_p50_ratio,
            "token_max": token_max_ratio,
            "latency_p50": latency_p50_ratio,
            "latency_max": latency_max_ratio,
        },
        "decision": "advance_to_full_regression" if primary_wins >= 2 and all(guardrails.values()) else "stop",
    }


def paired_metric(baseline: dict[str, dict], candidate: dict[str, dict], state, *, higher_better: bool = True) -> dict:
    wins = losses = ties = 0
    changed = []
    for qid in sorted(set(baseline) & set(candidate)):
        base, cand = state(baseline[qid]), state(candidate[qid])
        if base is None or cand is None:
            continue
        if base == cand:
            ties += 1
            continue
        candidate_better = cand > base if higher_better else cand < base
        if candidate_better:
            wins += 1
        else:
            losses += 1
        changed.append({"qid": qid, "baseline": base, "candidate": cand})
    return {"wins": wins, "losses": losses, "ties": ties, "net": wins - losses, "changed": changed}


def ref_strict_state(row: dict) -> bool | None:
    if (row.get("metrics") or {}).get("ref_applicable") is not True:
        return None
    return metric_bool(row, "ref_strict")


def judge_correct_state(judge: dict) -> int | None:
    if not judge.get("judged") or judge.get("error"):
        return None
    return 1 if judge.get("correct") == 1 else 0


def supported_extra_state(judge: dict) -> int | None:
    if is_no_evidence_judge(judge):
        return None
    return len(judge.get("supported_extra") or [])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="allow replacing probe-summary.json")
    args = parser.parse_args()
    run_root = Path(os.environ.get("QAQ_E_ROOT", "qaq-results")) / "bench-results" / "gen-meta-salience"
    summary_paths = [HERE / "probe-summary.json", run_root / "probe-summary.json"]
    for path in summary_paths:
        if path.exists() and not args.force:
            raise SystemExit(f"refusing to overwrite {path}")

    questions = load_questions(HERE / "questions-24.jsonl")
    family = load_family(QAQ / "bench.db")
    generated_at = utc_now()
    rows = {arm: load_results(run_root / f"{arm}-modeB.jsonl") for arm in ARMS}
    judges = {arm: judge_map(run_root / f"{arm}-modeB.judge-v3.jsonl") for arm in ARMS}
    metrics = {
        arm: arm_metrics(arm, rows[arm], judges[arm], questions, family, generated_at)
        for arm in ARMS
    }
    baseline = metrics["baseline"]
    paired: dict[str, dict] = {}
    for arm in ("meta_header", "meta_role"):
        paired[arm] = compare_arms(baseline, metrics[arm], rows["baseline"], rows[arm], questions)
        paired[arm]["per_question"] = {
            "fact_coverage_rate": paired_metric(judges["baseline"], judges[arm], lambda j: rate(j.get("facts_covered", 0), len(j.get("facts") or []))),
            "ref_strict": paired_metric(rows["baseline"], rows[arm], ref_strict_state),
            "supported_extra": paired_metric(judges["baseline"], judges[arm], supported_extra_state),
            "crosstalk": paired_metric(rows["baseline"], rows[arm], lambda r: metric_bool(r, "has_crosstalk"), higher_better=False),
            "content_correct": paired_metric(judges["baseline"], judges[arm], judge_correct_state),
            "action_correct": paired_metric(rows["baseline"], rows[arm], lambda r: metric_bool(r, "escalation_ok")),
        }

    report = {
        "schema_version": "gen-meta-salience-summary-v1",
        "generated_at": generated_at,
        "questions": len(questions),
        "baseline_guardrails_passed": zero_error_guardrail(baseline),
        "provenance": {
            "questions_sha256": sha256_file(HERE / "questions-24.jsonl"),
            "run_manifest_sha256": sha256_file(HERE / "run-manifest.json"),
            "run_probe_sha256": sha256_file(HERE / "run_probe.py"),
            "analyze_probe_sha256": sha256_file(HERE / "analyze_probe.py"),
        },
        "arms": metrics,
        "paired_vs_baseline": paired,
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    for path in summary_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
