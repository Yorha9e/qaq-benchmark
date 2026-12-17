#!/usr/bin/env python3
"""Score baseline/current/budget3/strict on the same three questions."""

from __future__ import annotations

import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

QAQ_AGENT = Path(__file__).resolve().parents[2]
BENCH = QAQ_AGENT / "bin" / "qaq-bench.exe"
JUDGE = QAQ_AGENT / "bin" / "qaq-judge-v3.exe"
CONFIG = QAQ_AGENT / "config-step-128k-sse.toml"
DB = QAQ_AGENT / "bench.db"
RESULTS = Path("<QAQ_RESULTS>/bench-results/pi-query-bench-variants")
QUESTIONS = RESULTS / "questions-3.jsonl"
SCORING = RESULTS / "scoring"
ARMS = ("baseline", "pi-current", "pi-budget3", "pi-strict")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(cmd: list[str]) -> None:
    print("+", " ".join(str(part) for part in cmd))
    subprocess.run(cmd, cwd=QAQ_AGENT, check=True)


def score_arm(arm: str, mode: str) -> dict[str, dict[str, Any]]:
    result_path = RESULTS / f"{arm}-mode{mode}.jsonl"
    base = SCORING / f"{arm}-mode{mode}"
    evidence = Path(str(base) + ".evidence.jsonl")
    out = SCORING / f"{arm}-mode{mode}.judge.jsonl"
    out_md = SCORING / f"{arm}-mode{mode}.judge.md"
    run([str(BENCH), "evidence-export", "-results", str(result_path), "-questions", str(QUESTIONS), "-db", str(DB), "-out", str(base)])
    run([str(JUDGE), "-config", str(CONFIG), "-results", str(result_path), "-questions", str(QUESTIONS), "-evidence", str(evidence), "-out", str(out), "-out-md", str(out_md), "-concurrency", "2"])
    return {row["qid"]: row for row in load_jsonl(out)}


def metrics(row: dict[str, Any]) -> dict[str, Any]:
    judge = row.get("judge_v3") or {}
    facts = judge.get("facts") or []
    verdicts = [item.get("verdict") for item in facts if isinstance(item, dict)]
    valid = [value for value in verdicts if type(value) is int and value in (0, 1)]
    total = int(judge.get("facts_total") or len(facts) or 0)
    covered = int(judge.get("facts_covered") if judge.get("facts_covered") is not None else sum(value == 1 for value in valid))
    correct = judge.get("correct") if type(judge.get("correct")) is int and judge.get("correct") in (0, 1) else None
    arbitration = bool(judge.get("arbitration_needed"))
    content = None
    if total and len(valid) == total and not arbitration and not judge.get("error"):
        content = int(all(value == 1 for value in valid))
    return {
        "facts_total": total,
        "facts_covered": covered,
        "fact_coverage": covered / total if total else None,
        "correct": correct if not arbitration and not judge.get("error") else None,
        "content_correct": content,
        "arbitration": arbitration,
        "error": judge.get("error") or "",
    }


def mean(values: list[float | int | None]) -> float | None:
    usable = [float(value) for value in values if value is not None]
    return round(statistics.fmean(usable), 6) if usable else None


def question_domains(question: dict[str, Any]) -> set[str]:
    domains = question.get("project_domain")
    if isinstance(domains, str):
        domains = [domains]
    return set(domains or [])


def is_global_item(item: dict[str, Any]) -> bool:
    return (
        item.get("scope") == "global"
        or item.get("project_id") == "global"
        or item.get("domain") == "global"
        or str(item.get("source_ref") or "").split("/", 1)[0] == "global"
    )


def crosstalk(row: dict[str, Any], question: dict[str, Any]) -> int:
    domains = question_domains(question)
    return sum(
        1 for citation in (row.get("citations") or [])
        if domains
        and not is_global_item(citation)
        and (citation.get("domain") or str(citation.get("source_ref") or "").split("/", 1)[0]) not in domains
    )


def evidence_crosstalk(row: dict[str, Any], question: dict[str, Any]) -> int:
    scope = row.get("evidence_scope") or {}
    if "out_of_domain_refs" in scope:
        return int(scope.get("out_of_domain_refs") or 0)
    domains = question_domains(question)
    return sum(
        1 for ref in (row.get("evidence_refs") or [])
        if domains
        and str(ref).split("/", 1)[0] != "global"
        and str(ref).split("/", 1)[0] not in domains
    )


def main() -> None:
    SCORING.mkdir(parents=True, exist_ok=True)
    questions = {row["id"]: row for row in load_jsonl(QUESTIONS)}
    judged: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    raw: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for arm in ARMS:
        for mode in ("A", "B"):
            judged[(arm, mode)] = score_arm(arm, mode)
            raw[(arm, mode)] = {row["qid"]: row for row in load_jsonl(RESULTS / f"{arm}-mode{mode}.jsonl")}

    rows: list[dict[str, Any]] = []
    for mode in ("A", "B"):
        for qid, question in questions.items():
            item: dict[str, Any] = {"mode": mode, "qid": qid, "type": question.get("type")}
            for arm in ARMS:
                item[arm] = {
                    "judge": metrics(judged[(arm, mode)][qid]),
                    "crosstalk": crosstalk(raw[(arm, mode)][qid], question),
                    "evidence_crosstalk": evidence_crosstalk(raw[(arm, mode)][qid], question),
                    "evidence": len(raw[(arm, mode)][qid].get("evidence_refs") or []),
                    "tokens": (raw[(arm, mode)][qid].get("tokens") or {}).get("total_tokens"),
                    "latency_ms": raw[(arm, mode)][qid].get("latency_ms"),
                    "tool_calls": raw[(arm, mode)][qid].get("tool_calls"),
                    "turns": raw[(arm, mode)][qid].get("turns"),
                    "error": raw[(arm, mode)][qid].get("error") or "",
                    "answer": raw[(arm, mode)][qid].get("answer") or "",
                }
            rows.append(item)

    aggregate: dict[str, Any] = {}
    for arm in ARMS:
        aggregate[arm] = {
            "fact_coverage": mean([row[arm]["judge"]["fact_coverage"] for row in rows]),
            "judge_correct": mean([row[arm]["judge"]["correct"] for row in rows]),
            "content_correct": mean([row[arm]["judge"]["content_correct"] for row in rows]),
            "arbitration_rows": sum(row[arm]["judge"]["arbitration"] for row in rows),
            "judge_error_rows": sum(bool(row[arm]["judge"]["error"]) for row in rows),
            "run_error_rows": sum(bool(row[arm]["error"]) for row in rows),
            "crosstalk_citations": sum(row[arm]["crosstalk"] for row in rows),
            "crosstalk_evidence": sum(row[arm]["evidence_crosstalk"] for row in rows),
            "evidence": mean([row[arm]["evidence"] for row in rows]),
            "tokens": mean([row[arm]["tokens"] for row in rows]),
            "latency_ms": mean([row[arm]["latency_ms"] for row in rows]),
            "tool_calls": mean([row[arm]["tool_calls"] for row in rows]),
            "turns": mean([row[arm]["turns"] for row in rows]),
        }
    summary = {
        "schema_version": "pi-query-bench-variants-comparison-v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "aggregate": aggregate,
        "rows": rows,
    }
    (RESULTS / "variant-comparison.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# pi query budget / prompt discipline variants",
        "",
        f"- generated_at: {summary['generated_at']}",
        f"- rows: {len(rows)}",
        "",
        "| Arm | fact coverage | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | evidence | tokens | latency ms | tool calls | turns |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        a = aggregate[arm]
        lines.append(
            f"| {arm} | {a['fact_coverage']} | {a['judge_correct']} | {a['content_correct']} | "
            f"{a['arbitration_rows']} | {a['crosstalk_citations']} | {a['crosstalk_evidence']} | {a['evidence']} | {a['tokens']} | "
            f"{a['latency_ms']} | {a['tool_calls']} | {a['turns']} |"
        )
    lines.extend(["", "| Mode | QID | Arm | facts | correct | arbitration | evidence | tokens | calls |", "|---|---|---|---:|---:|---:|---:|---:|---:|"])
    for row in rows:
        for arm in ARMS:
            j = row[arm]["judge"]
            lines.append(
                f"| {row['mode']} | {row['qid']} | {arm} | {j['facts_covered']}/{j['facts_total']} | "
                f"{j['correct']} | {j['arbitration']} | {row[arm]['evidence']} | {row[arm]['tokens']} | {row[arm]['tool_calls']} |"
            )
    (RESULTS / "VARIANT-COMPARISON.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(RESULTS / "VARIANT-COMPARISON.md")


if __name__ == "__main__":
    main()
