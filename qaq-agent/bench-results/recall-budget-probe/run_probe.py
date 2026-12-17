#!/usr/bin/env python3
"""Run the 4-question recall budget probe: 3 arms x Mode A/B, then judge-v3."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
QAQ = ROOT / "qaq-agent"
OUT = Path(__file__).resolve().parent
QUESTIONS = OUT / "questions-4.jsonl"

ARMS = {
    "baseline_k6": "config-step-128k-sse.toml",
    "budget_k12": "config-recall-budget-k12.toml",
    "budget_k12_diverse": "config-recall-budget-k12-diverse.toml",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(cmd: list[str], log: Path) -> None:
    with log.open("w", encoding="utf-8") as fh:
        fh.write(datetime.now(timezone.utc).isoformat() + "\n")
        fh.flush()
        subprocess.run(cmd, cwd=QAQ, stdout=fh, stderr=subprocess.STDOUT, check=True)


def main() -> None:
    (OUT / "traces").mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": "recall-budget-probe-run-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "questions": str(QUESTIONS.relative_to(ROOT)),
        "questions_sha256": sha(QUESTIONS),
        "concurrency": 2,
        "temperature": 0,
        "arms": {},
    }
    for arm, config_name in ARMS.items():
        config = QAQ / config_name
        manifest["arms"][arm] = {"config": config_name, "config_sha256": sha(config), "modes": {}}
        for mode in ("modeA", "modeB"):
            stem = f"{arm}-{mode}"
            result = OUT / f"{stem}.jsonl"
            evidence = OUT / f"{stem}.evidence.jsonl"
            judge = OUT / f"{stem}.judge-v3.jsonl"
            for path in (result, evidence, judge):
                if path.exists():
                    raise SystemExit(f"refusing to overwrite {path}")
            run_id = f"recall-budget-{arm}-{mode}-r1"
            common = [
                str(QAQ / "bin" / "qaq-bench.exe"), "run",
                "-config", config_name,
                "-server", "http://127.0.0.1:8096",
                "-token", "bench-token",
                "-baseline", "enhanced",
                "-claims", mode,
                "-mode", "full",
                "-order", "grouped",
                "-set", str(QUESTIONS),
                "-concurrency", "2",
                "-temperature", "0",
                "-db", "bench.db",
            ]
            run(common + ["-out", str(result), "-trace-dir", str(OUT / "traces"), "-run-id", run_id], OUT / f"{stem}.log")
            run([
                str(QAQ / "bin" / "qaq-bench.exe"), "evidence-export",
                "-results", str(result), "-questions", str(QUESTIONS),
                "-db", "bench.db", "-out", str(OUT / stem),
            ], OUT / f"{stem}.evidence.log")
            run([
                str(QAQ / "bin" / "qaq-judge-v3.exe"),
                "-config", "config-step-128k-sse-judge-v3.toml",
                "-results", str(result), "-questions", str(QUESTIONS),
                "-evidence", str(evidence),
                "-out", str(judge), "-out-md", str(OUT / f"{stem}.judge-v3.md"),
                "-concurrency", "2",
            ], OUT / f"{stem}.judge-v3.log")
            manifest["arms"][arm]["modes"][mode] = {
                "result": str(result.relative_to(ROOT)),
                "result_sha256": sha(result),
                "evidence": str(evidence.relative_to(ROOT)),
                "evidence_sha256": sha(evidence),
                "judge_v3": str(judge.relative_to(ROOT)),
                "judge_v3_sha256": sha(judge),
            }
            print(f"done {stem}", flush=True)
    (OUT / "run-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
