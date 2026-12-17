#!/usr/bin/env python3
"""Analyze the 4-question recall budget probe and apply its decision rules."""
from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
QAQ = ROOT / "qaq-agent"
sys.path.insert(0, str(QAQ / "bench-results/analysis/answer-quality"))
from common import load_family, load_questions, load_results, sha256_file  # noqa: E402
from b2_support import evaluate_b2_arm  # noqa: E402

ARMS = ("baseline_k6", "budget_k12", "budget_k12_diverse")
MODES = ("modeA", "modeB")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def doc(ref: str) -> str:
    return str(ref).split("#", 1)[0]


def percentile(values: list[int], p: float) -> int | None:
    if not values:
        return None
    vals = sorted(values)
    if len(vals) == 1:
        return vals[0]
    k = (len(vals) - 1) * p
    lo, hi = math.floor(k), math.ceil(k)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo))


def rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 6) if denominator else None


def judge_state(row: dict) -> dict:
    judge = row.get("judge") or {}
    correct = judge.get("correct")
    usable = isinstance(judge, dict) and not judge.get("error") and type(correct) is int and correct in (0, 1)
    return {"usable": usable, "correct": correct == 1 if usable else None}


def metric_bool(row: dict, key: str, *, applicable_only: bool = False) -> bool | None:
    metrics = row.get("metrics") or {}
    if applicable_only and not metrics.get("ref_applicable"):
        return None
    value = metrics.get(key)
    return value if isinstance(value, bool) else None


def fact_state(judge_v3: dict) -> tuple[int, int] | None:
    facts = judge_v3.get("facts")
    if not isinstance(facts, list) or not facts:
        return None
    covered = sum(f.get("verdict") == 1 for f in facts if isinstance(f, dict))
    return covered, len(facts)


def paired_metric(baseline: dict, candidate: dict, state, *, higher_better: bool = True) -> dict:
    wins = losses = ties = 0
    changed = []
    for qid in sorted(set(baseline) & set(candidate)):
        b = state(baseline[qid])
        c = state(candidate[qid])
        if b is None or c is None:
            continue
        if b == c:
            ties += 1
            continue
        candidate_better = c > b if higher_better else c < b
        if candidate_better:
            wins += 1
        else:
            losses += 1
        changed.append({"qid": qid, "baseline": b, "candidate": c})
    return {"wins": wins, "losses": losses, "ties": ties, "net": wins - losses, "changed": changed}


def citation_accuracy(rows: dict) -> dict:
    applicable = [r for r in rows.values() if (r.get("metrics") or {}).get("ref_applicable")]
    den = len(applicable)
    hit = sum(bool((r.get("metrics") or {}).get("ref_hit")) for r in applicable)
    subset = sum(bool((r.get("metrics") or {}).get("ref_subset")) for r in applicable)
    strict = sum(bool((r.get("metrics") or {}).get("ref_strict")) for r in applicable)
    return {
        "applicable_rows": den,
        "ref_hit": hit,
        "ref_hit_rate": rate(hit, den),
        "ref_subset": subset,
        "ref_subset_rate": rate(subset, den),
        "ref_strict": strict,
        "ref_strict_rate": rate(strict, den),
    }


def token_stats(rows: dict) -> dict:
    values = {key: [] for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    cached = []
    cached_unknown = 0
    for row in rows.values():
        tokens = row.get("tokens") or {}
        for key in values:
            value = tokens.get(key)
            if type(value) is int and value >= 0:
                values[key].append(value)
        value = tokens.get("cached_tokens")
        if type(value) is int and value >= 0:
            cached.append(value)
        else:
            cached_unknown += 1
    out = {}
    for key, vals in values.items():
        out[key] = {
            "p50": percentile(vals, 0.50),
            "p95": percentile(vals, 0.95),
            "max": max(vals) if vals else None,
            "sum": sum(vals),
        }
    out["cached_tokens"] = {
        "known_rows": len(cached),
        "unknown_rows": cached_unknown,
        "known_sum": sum(cached),
        "known_p50": percentile(cached, 0.50),
        "known_p95": percentile(cached, 0.95),
    }
    return out


def main() -> None:
    questions = load_questions(HERE / "questions-4.jsonl")
    family = load_family(QAQ / "bench.db")
    generated_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
    current_label_keys = ("expect_current_refs", "current_refs", "gold_current_refs")
    current_labels_available = any(any(q.get(key) for key in current_label_keys) for q in questions.values())
    report = {
        "schema_version": "recall-budget-probe-summary-v2",
        "generated_at": generated_at,
        "questions": len(questions),
        "provenance": {
            "questions_sha256": sha256_file(HERE / "questions-4.jsonl"),
            "run_manifest_sha256": sha256_file(HERE / "run-manifest.json"),
            "binary_hashes_recorded": False,
            "note": "run-manifest 记录 config/questions/results/evidence/judge 哈希；未记录 qaq-bench/qaq-judge-v3 二进制哈希。",
        },
        "coverage_disclosure": {
            "current_citation_recall": {
                "available": current_labels_available,
                "value": None,
                "reason": "题集未提供 current 引用标签，无法计算 current citation recall。" if not current_labels_available else "已提供 current 标签。",
            }
        },
        "arms": {},
    }
    loaded = {arm: {mode: load_results(HERE / f"{arm}-{mode}.jsonl") for mode in MODES} for arm in ARMS}
    judge_v3_rows = {
        arm: {mode: {r["qid"]: r.get("judge_v3") or {} for r in load_jsonl(HERE / f"{arm}-{mode}.judge-v3.jsonl")} for mode in MODES}
        for arm in ARMS
    }

    for arm in ARMS:
        report["arms"][arm] = {}
        for mode in MODES:
            stem = f"{arm}-{mode}"
            rows = loaded[arm][mode]
            jrows = judge_v3_rows[arm][mode]
            b2, _, _ = evaluate_b2_arm(
                f"{arm}-{mode}", questions, rows, family,
                generated_at=generated_at, provenance={}, expected_questions=4,
            )
            gt_docs = {qid: {doc(ref) for ref in q.get("expect_refs", [])} for qid, q in questions.items()}
            evidence_docs = {qid: {doc(ref) for ref in r.get("evidence_refs", [])} for qid, r in rows.items()}
            citations = {qid: r.get("citations", []) for qid, r in rows.items()}
            domains = {qid: set(r.get("domains", [])) for qid, r in rows.items()}
            cross_citations = 0
            for qid, cites in citations.items():
                for c in cites:
                    ref = c.get("source_ref") or c.get("ref") or ""
                    cdom = ref.split("/", 1)[0] if "/" in ref else ""
                    if cdom and domains[qid] and cdom not in domains[qid]:
                        cross_citations += 1
            out_domain_evidence = 0
            evidence_total = 0
            for qid, row in rows.items():
                for ref in row.get("evidence_refs", []):
                    evidence_total += 1
                    domain = str(ref).split("/", 1)[0] if "/" in str(ref) else ""
                    if domain and domains[qid] and domain not in domains[qid]:
                        out_domain_evidence += 1
            facts_total = sum(len(j.get("facts") or []) for j in jrows.values())
            facts_covered = sum(f.get("verdict") == 1 for j in jrows.values() for f in (j.get("facts") or []))
            lat = [int(r.get("latency_ms") or 0) for r in rows.values()]
            states = {qid: judge_state(r) for qid, r in rows.items()}
            judge_den = sum(s["usable"] for s in states.values())
            judge_correct = sum(s["correct"] is True for s in states.values())
            machine_values = [metric_bool(r, "machine_ok") for r in rows.values()]
            machine_den = sum(v is not None for v in machine_values)
            machine_ok = sum(v is True for v in machine_values)
            acc = citation_accuracy(rows)
            budget = 6 if arm == "baseline_k6" else 12
            report["arms"][arm][mode] = {
                "rows": len(rows),
                "error_rows": sum(bool(r.get("error")) for r in rows.values()),
                "length_rows": sum(r.get("finish_reason") == "length" for r in rows.values()),
                "empty_answer_rows": sum(not str(r.get("answer") or "").strip() for r in rows.values()),
                "judge_missing_rows": sum(not isinstance((r.get("judge") or {}).get("correct"), int) for r in rows.values()),
                "judge_error_rows": sum(bool((r.get("judge") or {}).get("error")) for r in rows.values()),
                "judge_usable_rows": judge_den,
                "judge_correct": judge_correct,
                "judge_accuracy": rate(judge_correct, judge_den),
                "machine_denominator": machine_den,
                "machine_ok": machine_ok,
                "machine_accuracy": rate(machine_ok, machine_den),
                "judge_v3_arbitration_rows": sum(bool(j.get("arbitration_needed")) for j in jrows.values()),
                "judge_v3_unsupported_claims": sum(len(j.get("unsupported_extra") or []) for j in jrows.values()),
                "judge_v3_evidence_truncated_rows": sum(bool(j.get("evidence_truncated")) for j in jrows.values()),
                "gt_doc_coverage": {qid: len(evidence_docs[qid] & gt_docs[qid]) for qid in questions},
                "gt_doc_total": {qid: len(gt_docs[qid]) for qid in questions},
                "fact_coverage": {"covered": facts_covered, "total": facts_total},
                "b5": b2["gt_flow"]["b5"],
                "b5_denominator": b2["gt_flow"]["b5_denominator"],
                "in_place_unused": b2["gt_flow"]["in_place_unused"],
                "ref_hit": acc["ref_hit"],
                "ref_subset": acc["ref_subset"],
                "ref_strict": acc["ref_strict"],
                "citation_accuracy": acc,
                "crosstalk_questions": sum(bool((r.get("metrics") or {}).get("has_crosstalk")) for r in rows.values()),
                "crosstalk_citations": cross_citations,
                "out_of_domain_evidence": {"count": out_domain_evidence, "total": evidence_total, "rate": rate(out_domain_evidence, evidence_total)},
                "action_correct": sum(bool((r.get("metrics") or {}).get("escalation_ok")) for r in rows.values()),
                "document_diversity": {qid: len(evidence_docs[qid]) for qid in questions},
                "token_stats": token_stats(rows),
                "token_p50": token_stats(rows)["total_tokens"]["p50"],
                "token_p95": token_stats(rows)["total_tokens"]["p95"],
                "token_max": token_stats(rows)["total_tokens"]["max"],
                "latency_ms_p50": percentile(lat, 0.50),
                "latency_ms_p95": percentile(lat, 0.95),
                "latency_ms_max": max(lat) if lat else None,
                "selection_guardrails": {
                    "budget": budget,
                    "max_selected_count": max(len(r.get("evidence_refs") or []) for r in rows.values()),
                    "within_budget": all(len(r.get("evidence_refs") or []) <= budget for r in rows.values()),
                    "replaced_added_recorded": all(isinstance(r.get("selection_replaced_refs"), list) and isinstance(r.get("selection_added_refs"), list) for r in rows.values()),
                },
                "selection_replaced_refs": {qid: r.get("selection_replaced_refs", []) for qid, r in rows.items()},
                "selection_added_refs": {qid: r.get("selection_added_refs", []) for qid, r in rows.items()},
            }

    for mode in MODES:
        base_rows = loaded["baseline_k6"][mode]
        base_top6 = {qid: list(r.get("evidence_refs") or [])[:6] for qid, r in base_rows.items()}
        for arm in ("budget_k12", "budget_k12_diverse"):
            rows = loaded[arm][mode]
            retained = sum(len(set(base_top6[qid]) & set(r.get("evidence_refs") or [])) for qid, r in rows.items())
            report["arms"][arm][mode]["baseline_top6_retained"] = retained
            report["arms"][arm][mode]["baseline_top6_total"] = sum(len(v) for v in base_top6.values())
            if arm == "budget_k12":
                report["arms"][arm][mode]["selection_guardrails"]["baseline_top6_preserved_per_qid"] = {
                    qid: set(base_top6[qid]).issubset(set(r.get("evidence_refs") or [])) for qid, r in rows.items()
                }
            base_j = judge_v3_rows["baseline_k6"][mode]
            cand_j = judge_v3_rows[arm][mode]
            report["arms"][arm][mode]["paired_diff_vs_baseline"] = {
                "valid_pairs": len(set(base_rows) & set(rows)),
                "judge_correct": paired_metric(base_rows, rows, lambda r: judge_state(r)["correct"]),
                "machine_ok": paired_metric(base_rows, rows, lambda r: metric_bool(r, "machine_ok")),
                "ref_hit": paired_metric(base_rows, rows, lambda r: metric_bool(r, "ref_hit", applicable_only=True)),
                "ref_subset": paired_metric(base_rows, rows, lambda r: metric_bool(r, "ref_subset", applicable_only=True)),
                "ref_strict": paired_metric(base_rows, rows, lambda r: metric_bool(r, "ref_strict", applicable_only=True)),
                "action_correct": paired_metric(base_rows, rows, lambda r: metric_bool(r, "escalation_ok")),
                "crosstalk": paired_metric(base_rows, rows, lambda r: metric_bool(r, "has_crosstalk"), higher_better=False),
                "fact_coverage_rate": paired_metric(base_j, cand_j, lambda j: (fact_state(j)[0] / fact_state(j)[1]) if fact_state(j) else None),
                "gt_doc_coverage": paired_metric(
                    base_rows, rows,
                    lambda r: len({doc(ref) for ref in r.get("evidence_refs", [])} & {doc(ref) for ref in questions[r["qid"]].get("expect_refs", [])}),
                ),
            }

    (HERE / "probe-summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
