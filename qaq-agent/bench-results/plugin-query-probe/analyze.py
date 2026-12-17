#!/usr/bin/env python3
"""Compare the plugin query ReAct arm with the frozen CLI baseline."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def judge_metrics(judge: dict[str, Any] | None) -> dict[str, Any]:
    if not judge:
        return {"facts_total": 0, "facts_covered": 0, "fact_coverage": None, "correct": None, "content_correct": None, "arbitration": False, "error": "missing"}
    facts = judge.get("facts") or []
    verdicts = [item.get("verdict") for item in facts if isinstance(item, dict)]
    valid = [value for value in verdicts if type(value) is int and value in (0, 1)]
    total = int(judge.get("facts_total") or len(facts) or 0)
    covered = int(judge.get("facts_covered") if judge.get("facts_covered") is not None else sum(value == 1 for value in valid))
    correct = judge.get("correct") if type(judge.get("correct")) is int and judge.get("correct") in (0, 1) else None
    arbitration = bool(judge.get("arbitration_needed"))
    content_correct = None
    if total and len(valid) == total and not arbitration and not judge.get("error"):
        content_correct = int(all(value == 1 for value in valid))
    return {
        "facts_total": total,
        "facts_covered": covered,
        "fact_coverage": covered / total if total else None,
        "correct": correct if not arbitration and not judge.get("error") else None,
        "content_correct": content_correct,
        "arbitration": arbitration,
        "error": judge.get("error") or "",
    }


def mean_n(values: list[float | int | None]) -> dict[str, Any]:
    usable = [float(value) for value in values if value is not None]
    return {"n": len(usable), "mean": round(statistics.fmean(usable), 6) if usable else None}


def crosstalk(citations: list[dict[str, Any]], domains: set[str]) -> dict[str, int]:
    bad = sum(1 for c in citations if domains and (c.get("domain") or str(c.get("source_ref") or "").split("/", 1)[0]) not in domains)
    return {"bad": bad, "total": len(citations)}


def analyze(results_dir: Path, questions_path: Path) -> dict[str, Any]:
    questions = {row["id"]: row for row in load_jsonl(questions_path)}
    manifest = json.loads((results_dir / "run-manifest.json").read_text(encoding="utf-8"))
    expected_results = manifest.get("results") or {}
    rows: list[dict[str, Any]] = []
    result_hashes: dict[str, str] = {}
    for mode in ("A", "B"):
        result_path = results_dir / f"plugin-mode{mode}.jsonl"
        actual_hash = sha256(result_path)
        expected = expected_results.get(f"mode{mode}") or {}
        if actual_hash != expected.get("sha256"):
            raise RuntimeError(f"result hash mismatch for mode {mode}: {actual_hash} != {expected.get('sha256')}")
        loaded = load_jsonl(result_path)
        if len(loaded) != expected.get("rows"):
            raise RuntimeError(f"result row count mismatch for mode {mode}: {len(loaded)} != {expected.get('rows')}")
        result_hashes[result_path.name] = actual_hash
        for row in loaded:
            q = questions[row["qid"]]
            domains = q.get("project_domain")
            if isinstance(domains, str):
                domains = [domains]
            domains = set(domains or [])
            baseline = judge_metrics(row.get("baseline_judge_v3"))
            plugin = judge_metrics(row.get("judge_v3"))
            rows.append({
                "mode": row["mode"],
                "qid": row["qid"],
                "question": row["question"],
                "error": row.get("error") or "",
                "exit_reason": row.get("exit_reason"),
                "query_drift": bool(row.get("query_drift")),
                "scope_violation_refs": row.get("scope_violation_refs") or [],
                "planner_calls": row.get("planner_calls"),
                "query_count": row.get("query_count"),
                "evidence_count": row.get("evidence_count"),
                "gt_in_evidence": row.get("gt_in_evidence"),
                "gt_docs_total": row.get("gt_docs_total"),
                "baseline_gt_in_evidence": row.get("baseline_gt_in_evidence"),
                "baseline_gt_docs_total": row.get("baseline_gt_docs_total"),
                "baseline": baseline,
                "plugin": plugin,
                "baseline_crosstalk": crosstalk(row.get("baseline_citations") or [], domains),
                "plugin_crosstalk": crosstalk(row.get("citations") or [], domains),
                "baseline_tokens": (row.get("baseline_tokens") or {}).get("total_tokens"),
                "plugin_tokens": (row.get("tokens") or {}).get("total_tokens"),
                "planner_tokens": (row.get("planner_tokens") or {}).get("total_tokens"),
                "baseline_latency_ms": row.get("baseline_latency_ms"),
                "plugin_latency_ms": row.get("latency_ms"),
                "loop_latency_ms": row.get("loop_latency_ms"),
                "followup_queries": row.get("followup_queries") or [],
                "baseline_answer": row.get("baseline_answer") or "",
                "plugin_answer": row.get("answer") or "",
            })
    aggregate = {
        "rows": len(rows),
        "errors": sum(bool(row["error"]) for row in rows),
        "drift_rows": sum(row["query_drift"] for row in rows),
        "scope_violation_refs": sum(len(row["scope_violation_refs"]) for row in rows),
        "baseline_fact_coverage": mean_n([row["baseline"]["fact_coverage"] for row in rows]),
        "plugin_fact_coverage": mean_n([row["plugin"]["fact_coverage"] for row in rows]),
        "baseline_fact_coverage_failure_penalized": mean_n([row["baseline"]["fact_coverage"] or 0 for row in rows]),
        "plugin_fact_coverage_failure_penalized": mean_n([row["plugin"]["fact_coverage"] or 0 for row in rows]),
        "baseline_judge_correct": mean_n([row["baseline"]["correct"] for row in rows]),
        "plugin_judge_correct": mean_n([row["plugin"]["correct"] for row in rows]),
        "baseline_judge_correct_failure_penalized": mean_n([row["baseline"]["correct"] or 0 for row in rows]),
        "plugin_judge_correct_failure_penalized": mean_n([row["plugin"]["correct"] or 0 for row in rows]),
        "judge_denominator_mismatch": mean_n([row["baseline"]["correct"] for row in rows])["n"] != mean_n([row["plugin"]["correct"] for row in rows])["n"],
        "baseline_content_correct": mean_n([row["baseline"]["content_correct"] for row in rows]),
        "plugin_content_correct": mean_n([row["plugin"]["content_correct"] for row in rows]),
        "baseline_content_correct_failure_penalized": mean_n([row["baseline"]["content_correct"] or 0 for row in rows]),
        "plugin_content_correct_failure_penalized": mean_n([row["plugin"]["content_correct"] or 0 for row in rows]),
        "baseline_gt_coverage": mean_n([row["baseline_gt_in_evidence"] / row["baseline_gt_docs_total"] if row["baseline_gt_docs_total"] else None for row in rows]),
        "plugin_gt_coverage": mean_n([row["gt_in_evidence"] / row["gt_docs_total"] if row["gt_docs_total"] else None for row in rows]),
        "baseline_crosstalk_citations": sum(row["baseline_crosstalk"]["bad"] for row in rows),
        "plugin_crosstalk_citations": sum(row["plugin_crosstalk"]["bad"] for row in rows),
        "plugin_queries": sum(row["query_count"] or 0 for row in rows),
        "plugin_evidence": mean_n([row["evidence_count"] for row in rows]),
        "plugin_tokens": mean_n([(row["plugin_tokens"] or 0) + (row["planner_tokens"] or 0) for row in rows]),
        "baseline_tokens": mean_n([row["baseline_tokens"] for row in rows]),
        "plugin_latency_ms": mean_n([(row["plugin_latency_ms"] or 0) + (row["loop_latency_ms"] or 0) for row in rows]),
        "baseline_latency_ms": mean_n([row["baseline_latency_ms"] for row in rows]),
    }
    return {
        "schema_version": "plugin-query-probe-summary-v2",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "result_sha256": result_hashes,
        "aggregate": aggregate,
        "rows": rows,
    }


def write_markdown(path: Path, summary: dict[str, Any]) -> None:
    a = summary["aggregate"]
    lines = [
        "# Plugin Query ReAct vs CLI Baseline",
        "",
        f"- generated_at: {summary['generated_at']}",
        f"- rows: {a['rows']}",
        f"- errors: {a['errors']}",
        f"- drift rows: {a['drift_rows']} | scope violation refs: {a['scope_violation_refs']}",
        f"- baseline fact coverage: {a['baseline_fact_coverage']['mean']} (n={a['baseline_fact_coverage']['n']})",
        f"- plugin fact coverage: {a['plugin_fact_coverage']['mean']} (n={a['plugin_fact_coverage']['n']})",
        f"- failure-penalized fact coverage baseline/plugin: {a['baseline_fact_coverage_failure_penalized']['mean']}/{a['plugin_fact_coverage_failure_penalized']['mean']}",
        f"- baseline judge correct: {a['baseline_judge_correct']['mean']} (n={a['baseline_judge_correct']['n']})",
        f"- plugin judge correct: {a['plugin_judge_correct']['mean']} (n={a['plugin_judge_correct']['n']})",
        f"- failure-penalized judge correct baseline/plugin: {a['baseline_judge_correct_failure_penalized']['mean']}/{a['plugin_judge_correct_failure_penalized']['mean']}",
        f"- judge denominator mismatch: {a['judge_denominator_mismatch']}",
        f"- baseline GT coverage: {a['baseline_gt_coverage']['mean']} (n={a['baseline_gt_coverage']['n']})",
        f"- plugin GT coverage: {a['plugin_gt_coverage']['mean']} (n={a['plugin_gt_coverage']['n']})",
        f"- crosstalk citations baseline/plugin: {a['baseline_crosstalk_citations']}/{a['plugin_crosstalk_citations']}",
        "",
    ]
    for row in summary["rows"]:
        lines.extend([
            f"## Mode {row['mode']} / {row['qid']}",
            "",
            f"**Question:** {row['question']}",
            "",
            f"**Exit:** `{row['exit_reason']}` | queries={row['query_count']} | evidence={row['evidence_count']} | error={row['error'] or 'none'}",
            "",
            "### CLI baseline",
            "",
            row["baseline_answer"] or "(empty)",
            "",
            "### Plugin query + ReAct",
            "",
            row["plugin_answer"] or "(empty)",
            "",
            "### Judge",
            "",
            f"- baseline: facts={row['baseline']['facts_covered']}/{row['baseline']['facts_total']}, correct={row['baseline']['correct']}, arbitration={row['baseline']['arbitration']}",
            f"- plugin: facts={row['plugin']['facts_covered']}/{row['plugin']['facts_total']}, correct={row['plugin']['correct']}, arbitration={row['plugin']['arbitration']}",
            "",
            "### Query trace",
            "",
        ])
        for trace in row["followup_queries"]:
            lines.append(f"- `{trace.get('status')}` query={trace.get('query')!r} project_id={trace.get('project_id')!r} added={len(trace.get('added_refs') or [])} scope_violations={len(trace.get('scope_violation_refs') or [])}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", default="<QAQ_RESULTS>/bench-results/plugin-query-probe")
    parser.add_argument("--questions", default="<QAQ_ROOT>/qaq-agent/bench-results/react-auto-128k-probe/questions-3.jsonl")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()
    results_dir = Path(args.results_dir)
    summary = analyze(results_dir, Path(args.questions))
    output = Path(args.output) if args.output else results_dir / "summary.json"
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_markdown(results_dir / "COMPARE.md", summary)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
