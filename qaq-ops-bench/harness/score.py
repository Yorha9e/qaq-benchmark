#!/usr/bin/env python3
"""Score CLI baseline and pi-agent-core results with the same JudgeV3."""

from __future__ import annotations

import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
QAQ_AGENT = ROOT
BENCH = QAQ_AGENT / "bin" / "qaq-bench.exe"
JUDGE = QAQ_AGENT / "bin" / "qaq-judge-v3.exe"
CONFIG = QAQ_AGENT / "config-step-128k-sse.toml"
DB = QAQ_AGENT / "bench.db"
RESULTS = Path("<QAQ_RESULTS>/bench-results/pi-query-bench")
QUESTIONS = RESULTS / "questions-6.jsonl"
SCORING = RESULTS / "scoring"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(part) for part in cmd))
    subprocess.run(cmd, cwd=QAQ_AGENT, check=True)


def judge_metrics(row: dict[str, Any]) -> dict[str, Any]:
    judge = row.get("judge_v3") or {}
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


def mean(values: list[float | int | None]) -> float | None:
    usable = [float(value) for value in values if value is not None]
    return round(statistics.fmean(usable), 6) if usable else None


def score_arm(arm: str, mode: str) -> dict[str, Any]:
    result_path = RESULTS / f"{arm}-mode{mode}.jsonl"
    base = SCORING / f"{arm}-mode{mode}"
    evidence_path = Path(str(base) + ".evidence.jsonl")
    judge_path = SCORING / f"{arm}-mode{mode}.judge.jsonl"
    judge_md = SCORING / f"{arm}-mode{mode}.judge.md"
    run([
        str(BENCH), "evidence-export",
        "-results", str(result_path),
        "-questions", str(QUESTIONS),
        "-db", str(DB),
        "-out", str(base),
    ])
    run([
        str(JUDGE),
        "-config", str(CONFIG),
        "-results", str(result_path),
        "-questions", str(QUESTIONS),
        "-evidence", str(evidence_path),
        "-out", str(judge_path),
        "-out-md", str(judge_md),
        "-concurrency", "2",
    ])
    return {row["qid"]: row for row in load_jsonl(judge_path)}


def crosstalk(row: dict[str, Any], question: dict[str, Any]) -> dict[str, int]:
    domains = question.get("project_domain")
    if isinstance(domains, str):
        domains = [domains]
    domains = set(domains or [])
    citations = row.get("citations") or []
    bad = sum(
        1 for citation in citations
        if domains and (citation.get("domain") or str(citation.get("source_ref") or "").split("/", 1)[0]) not in domains
    )
    return {"bad": bad, "total": len(citations)}


def main() -> None:
    SCORING.mkdir(parents=True, exist_ok=True)
    questions = {row["id"]: row for row in load_jsonl(QUESTIONS)}
    judged: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    raw_results: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for arm in ("baseline", "pi"):
        for mode in ("A", "B"):
            judged[(arm, mode)] = score_arm(arm, mode)
            raw_results[(arm, mode)] = {row["qid"]: row for row in load_jsonl(RESULTS / f"{arm}-mode{mode}.jsonl")}

    rows: list[dict[str, Any]] = []
    for mode in ("A", "B"):
        for qid, question in questions.items():
            baseline = judged[("baseline", mode)][qid]
            pi = judged[("pi", mode)][qid]
            baseline_raw = raw_results[("baseline", mode)][qid]
            pi_raw = raw_results[("pi", mode)][qid]
            rows.append({
                "mode": mode,
                "qid": qid,
                "type": question.get("type"),
                "baseline": judge_metrics(baseline),
                "pi": judge_metrics(pi),
                "baseline_crosstalk": crosstalk(baseline_raw, question),
                "pi_crosstalk": crosstalk(pi_raw, question),
                "baseline_evidence": len(baseline_raw.get("evidence_refs") or []),
                "pi_evidence": len(pi_raw.get("evidence_refs") or []),
                "baseline_tokens": (baseline_raw.get("tokens") or {}).get("total_tokens"),
                "pi_tokens": (pi_raw.get("tokens") or {}).get("total_tokens"),
                "baseline_latency_ms": baseline_raw.get("latency_ms"),
                "pi_latency_ms": pi_raw.get("latency_ms"),
                "pi_tool_calls": pi_raw.get("tool_calls"),
                "pi_turns": pi_raw.get("turns"),
                "pi_error": pi_raw.get("error") or "",
                "baseline_answer": baseline_raw.get("answer") or "",
                "pi_answer": pi_raw.get("answer") or "",
            })

    aggregate: dict[str, Any] = {}
    for arm in ("baseline", "pi"):
        aggregate[arm] = {
            "fact_coverage": mean([row[arm]["fact_coverage"] for row in rows]),
            "judge_correct": mean([row[arm]["correct"] for row in rows]),
            "content_correct": mean([row[arm]["content_correct"] for row in rows]),
            "arbitration_rows": sum(row[arm]["arbitration"] for row in rows),
            "error_rows": sum(bool(row[arm]["error"]) for row in rows),
            "crosstalk_citations": sum(row[f"{arm}_crosstalk"]["bad"] for row in rows),
            "citations_total": sum(row[f"{arm}_crosstalk"]["total"] for row in rows),
            "evidence": mean([row[f"{arm}_evidence"] for row in rows]),
            "tokens": mean([row[f"{arm}_tokens"] for row in rows]),
            "latency_ms": mean([row[f"{arm}_latency_ms"] for row in rows]),
        }
    aggregate["pi"]["tool_calls"] = mean([row["pi_tool_calls"] for row in rows])
    aggregate["pi"]["turns"] = mean([row["pi_turns"] for row in rows])
    aggregate["pi"]["run_errors"] = sum(bool(row["pi_error"]) for row in rows)
    aggregate["paired"] = {
        "fact_coverage_delta": mean([(row["pi"]["fact_coverage"] or 0) - (row["baseline"]["fact_coverage"] or 0) for row in rows]),
        "judge_correct_delta": mean([(row["pi"]["correct"] or 0) - (row["baseline"]["correct"] or 0) for row in rows]),
        "content_correct_delta": mean([(row["pi"]["content_correct"] or 0) - (row["baseline"]["content_correct"] or 0) for row in rows]),
    }
    summary = {
        "schema_version": "pi-query-bench-comparison-v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "questions_sha256": __import__("hashlib").sha256(QUESTIONS.read_bytes()).hexdigest(),
        "aggregate": aggregate,
        "rows": rows,
    }
    (RESULTS / "comparison.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# CLI baseline vs pi-agent-core",
        "",
        f"- generated_at: {summary['generated_at']}",
        f"- rows: {len(rows)}",
        f"- baseline fact coverage: {aggregate['baseline']['fact_coverage']}",
        f"- pi fact coverage: {aggregate['pi']['fact_coverage']}",
        f"- baseline judge correct: {aggregate['baseline']['judge_correct']}",
        f"- pi judge correct: {aggregate['pi']['judge_correct']}",
        f"- baseline content correct: {aggregate['baseline']['content_correct']}",
        f"- pi content correct: {aggregate['pi']['content_correct']}",
        f"- paired fact delta: {aggregate['paired']['fact_coverage_delta']}",
        f"- paired judge delta: {aggregate['paired']['judge_correct_delta']}",
        f"- paired content delta: {aggregate['paired']['content_correct_delta']}",
        f"- crosstalk citations baseline/pi: {aggregate['baseline']['crosstalk_citations']}/{aggregate['pi']['crosstalk_citations']}",
        f"- tokens baseline/pi: {aggregate['baseline']['tokens']}/{aggregate['pi']['tokens']}",
        f"- latency ms baseline/pi: {aggregate['baseline']['latency_ms']}/{aggregate['pi']['latency_ms']}",
        f"- pi tool calls/turns: {aggregate['pi']['tool_calls']}/{aggregate['pi']['turns']}",
        "",
        "| Mode | QID | Type | baseline facts | pi facts | baseline correct | pi correct | baseline evidence | pi evidence | pi calls |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['mode']} | {row['qid']} | {row['type']} | "
            f"{row['baseline']['facts_covered']}/{row['baseline']['facts_total']} | "
            f"{row['pi']['facts_covered']}/{row['pi']['facts_total']} | "
            f"{row['baseline']['correct']} | {row['pi']['correct']} | "
            f"{row['baseline_evidence']} | {row['pi_evidence']} | {row['pi_tool_calls']} |"
        )
    (RESULTS / "COMPARISON.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    answer_lines = ["# Paired answers", ""]
    for row in rows:
        answer_lines.extend([
            f"## Mode {row['mode']} / {row['qid']}",
            "",
            "### CLI baseline",
            "",
            row["baseline_answer"],
            "",
            "### pi-agent-core",
            "",
            row["pi_answer"],
            "",
        ])
    (RESULTS / "PAIRED-ANSWERS.md").write_text("\n".join(answer_lines), encoding="utf-8")
    print(RESULTS / "COMPARISON.md")


if __name__ == "__main__":
    main()
