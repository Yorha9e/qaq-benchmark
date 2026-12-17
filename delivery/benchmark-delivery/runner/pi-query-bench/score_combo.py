#!/usr/bin/env python3
"""Score one pi arm and merge it into the existing comparison."""

from __future__ import annotations

import json
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import score_variants
from score_variants import RESULTS, QUESTIONS, SCORING, ARMS, load_jsonl, score_arm, metrics, mean, crosstalk, evidence_crosstalk


def aggregate_arm(rows: list[dict[str, Any]], arm: str) -> dict[str, Any]:
    return {
        "fact_coverage": mean([row[arm]["judge"]["fact_coverage"] for row in rows]),
        "judge_correct": mean([row[arm]["judge"]["correct"] for row in rows]),
        "content_correct": mean([row[arm]["judge"]["content_correct"] for row in rows]),
        "arbitration_rows": sum(row[arm]["judge"]["arbitration"] for row in rows),
        "judge_error_rows": sum(bool(row[arm]["judge"]["error"]) for row in rows),
        "run_error_rows": sum(bool(row[arm]["error"]) for row in rows),
        "crosstalk_citations": sum(row[arm]["crosstalk"] for row in rows),
        "crosstalk_evidence": sum(row[arm].get("evidence_crosstalk", 0) for row in rows),
        "unretrieved_refs": mean([row[arm].get("unretrieved_refs") for row in rows]),
        "unretrieved_refs_rows": sum(row[arm].get("unretrieved_refs") is not None for row in rows),
        "evidence": mean([row[arm]["evidence"] for row in rows]),
        "tokens": mean([row[arm]["tokens"] for row in rows]),
        "latency_ms": mean([row[arm]["latency_ms"] for row in rows]),
        "tool_calls": mean([row[arm]["tool_calls"] for row in rows]),
        "turns": mean([row[arm]["turns"] for row in rows]),
    }


def main() -> None:
    arm_name = os.environ.get("PI_ARM", "pi-combo")
    previous_name = os.environ.get("PI_PREVIOUS", "variant-comparison.json")
    output_json = os.environ.get("PI_OUTPUT_JSON", "variant-comparison-v2.json")
    output_md = os.environ.get("PI_OUTPUT_MD", "VARIANT-COMPARISON-V2.md")
    schema_version = os.environ.get("PI_SCHEMA", "pi-query-bench-variants-comparison-v2")
    scoring_dir = Path(os.environ.get("PI_SCORING_DIR", str(SCORING)))
    score_variants.SCORING = scoring_dir
    scoring_dir.mkdir(parents=True, exist_ok=True)
    questions = {row["id"]: row for row in load_jsonl(QUESTIONS)}
    judged = {mode: score_arm(arm_name, mode) for mode in ("A", "B")}
    raw = {mode: {row["qid"]: row for row in load_jsonl(RESULTS / f"{arm_name}-mode{mode}.jsonl")} for mode in ("A", "B")}
    previous = json.loads((RESULTS / previous_name).read_text(encoding="utf-8"))
    rows = previous["rows"]
    arms = list(previous.get("aggregate", {}).keys())
    if arm_name not in arms:
        arms.append(arm_name)
    raw_by_arm: dict[str, dict[str, dict[str, Any]]] = {}
    for arm in arms:
        raw_by_arm[arm] = {}
        for mode in ("A", "B"):
            result_path = RESULTS / f"{arm}-mode{mode}.jsonl"
            if result_path.exists():
                raw_by_arm[arm][mode] = {row["qid"]: row for row in load_jsonl(result_path)}
    for row in rows:
        mode = row["mode"]
        qid = row["qid"]
        question = questions[qid]
        result = raw[mode][qid]
        result_scope = result.get("evidence_scope") or {}
        row[arm_name] = {
            "judge": metrics(judged[mode][qid]),
            "crosstalk": crosstalk(result, question),
            "evidence_crosstalk": evidence_crosstalk(result, question),
            "unretrieved_refs": int(result_scope["unretrieved_refs"]) if "unretrieved_refs" in result_scope else None,
            "evidence": len(result.get("evidence_refs") or []),
            "tokens": (result.get("tokens") or {}).get("total_tokens"),
            "latency_ms": result.get("latency_ms"),
            "tool_calls": result.get("tool_calls"),
            "turns": result.get("turns"),
            "error": result.get("error") or "",
            "answer": result.get("answer") or "",
        }
        for arm in arms:
            if arm == arm_name:
                continue
            prior_result = raw_by_arm.get(arm, {}).get(mode, {}).get(qid)
            if prior_result is not None:
                row[arm]["evidence_crosstalk"] = evidence_crosstalk(prior_result, question)
                prior_scope = prior_result.get("evidence_scope") or {}
                row[arm]["unretrieved_refs"] = int(prior_scope["unretrieved_refs"]) if "unretrieved_refs" in prior_scope else None
            else:
                row[arm].setdefault("evidence_crosstalk", 0)
                row[arm]["unretrieved_refs"] = None
    aggregate = {arm: aggregate_arm(rows, arm) for arm in arms}
    summary = {
        "schema_version": schema_version,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "aggregate": aggregate,
        "rows": rows,
    }
    (RESULTS / output_json).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# pi query budget / prompt discipline variants",
        "",
        f"- generated_at: {summary['generated_at']}",
        f"- rows: {len(rows)}",
        "",
        "| Arm | fact coverage | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | unretrieved refs | evidence | tokens | latency ms | tool calls | turns |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in arms:
        a = aggregate[arm]
        lines.append(
            f"| {arm} | {a['fact_coverage']} | {a['judge_correct']} | {a['content_correct']} | "
            f"{a['arbitration_rows']} | {a['crosstalk_citations']} | {a['crosstalk_evidence']} | {a['unretrieved_refs'] if a['unretrieved_refs'] is not None else 'n/a'} | {a['evidence']} | {a['tokens']} | "
            f"{a['latency_ms']} | {a['tool_calls']} | {a['turns']} |"
        )
    lines.extend(["", "| Mode | QID | Arm | facts | correct | arbitration | evidence | tokens | calls |", "|---|---|---|---:|---:|---:|---:|---:|---:|"])
    for row in rows:
        for arm in arms:
            j = row[arm]["judge"]
            lines.append(
                f"| {row['mode']} | {row['qid']} | {arm} | {j['facts_covered']}/{j['facts_total']} | "
                f"{j['correct']} | {j['arbitration']} | {row[arm]['evidence']} | {row[arm]['tokens']} | {row[arm]['tool_calls']} |"
            )
    (RESULTS / output_md).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(RESULTS / output_md)


if __name__ == "__main__":
    main()
