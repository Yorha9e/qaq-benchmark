#!/usr/bin/env python3
"""Compute same-rubric rejudge metrics from a judge-consistency report."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", required=True)
    parser.add_argument("--consistency", required=True)
    parser.add_argument("--questions", default="bench-questions/bench-questions-v0.jsonl")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    results = load_jsonl(Path(args.results))
    consistency = load_json(Path(args.consistency))
    questions = {q["id"]: q for q in load_jsonl(Path(args.questions))}
    rows = {r["qid"]: r for r in consistency["rows"]}
    summary = consistency["summary"]

    judge_usable = judge_correct = 0
    machine_den = machine_ok = 0
    fallback = zero_extras = conflicts = 0
    error_counts = {}
    for r in results:
        q = questions[r["qid"]]
        rep = rows.get(r["qid"]) or {}
        j = rep.get("repeat_judge") or {}
        usable = bool(j) and not j.get("error") and bool(j.get("fact_count_match"))
        if usable:
            judge_usable += 1
            judge_correct += int(j.get("correct") == 1)
        if j.get("error"):
            error_counts[j["error"]] = error_counts.get(j["error"], 0) + 1
        fallback += int(bool(j.get("fact_alignment_fallback")))
        zero_extras += int(bool(j.get("zero_fact_extras_discarded")))
        conflicts += int(bool(j.get("verdict_correct_conflict")))
        if q.get("judging") == "machine" and q.get("expect_refs"):
            machine_den += 1
            metrics = r.get("metrics") or {}
            if usable and j.get("correct") == 1 and metrics.get("ref_strict"):
                machine_ok += 1

    report = {
        "schema_version": "qaq-same-rubric-rejudge-v1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "results_path": args.results,
        "results_sha256": sha(Path(args.results)),
        "consistency_path": args.consistency,
        "consistency_sha256": sha(Path(args.consistency)),
        "questions_path": args.questions,
        "questions_sha256": sha(Path(args.questions)),
        "judge_model": summary.get("judge_model"),
        "judge_prompt_version": summary.get("judge_prompt_version"),
        "judge_prompt_sha256": summary.get("judge_prompt_sha256"),
        "rows": len(results),
        "judge_usable": judge_usable,
        "judge_correct": judge_correct,
        "judge_accuracy": judge_correct / judge_usable if judge_usable else None,
        "machine_ok": {"num": machine_ok, "den": machine_den, "rate": machine_ok / machine_den if machine_den else None},
        "fact_alignment_fallback_rows": fallback,
        "zero_fact_extras_discarded_rows": zero_extras,
        "verdict_correct_conflict_rows": conflicts,
        "repeat_judge_errors": error_counts,
        "note": "Uses repeat_judge (current rubric) only; original judge is not mixed into the numerator or denominator.",
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "out": args.out, "judge_accuracy": report["judge_accuracy"], "machine_ok": report["machine_ok"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
