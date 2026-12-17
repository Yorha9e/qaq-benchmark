#!/usr/bin/env python3
"""One-command runner for a multi-profile benchmark suite."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str]) -> None:
    print("[run]", " ".join(str(part) for part in command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_raw(run_dir: Path) -> Path:
    candidates = sorted(run_dir.glob("*/raw.jsonl"), key=lambda path: path.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"no raw.jsonl found under {run_dir}")
    return candidates[-1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", default="ops-recall-35")
    parser.add_argument("--profiles", nargs="+")
    parser.add_argument("--reuse-raw", type=Path)
    parser.add_argument("--skip-recall", action="store_true")
    args = parser.parse_args()

    suite_path = ROOT / "suites" / f"{args.suite}.json"
    suite = load_json(suite_path)
    run_id = f"{args.suite}-{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H-%M-%SZ')}"
    run_dir = ROOT / "results" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    profiles = args.profiles or suite["default_profiles"]
    registry = load_json(ROOT / "profiles" / "registry.json")
    registered = {item["id"] for item in registry["profiles"]}
    unknown = set(profiles) - registered
    if unknown:
        raise SystemExit(f"unknown profiles: {sorted(unknown)}")

    raw_path = args.reuse_raw.resolve() if args.reuse_raw else None
    if raw_path is None and not args.skip_recall:
        base_config = load_json(ROOT / "config" / "recall-bench.json")
        recall_config = {
            **base_config,
            "k": suite["retrieval_k"],
            "top_k": suite["top_k"],
            "questions": suite["questions"],
            "out": str(run_dir),
            "arm_name": "raw-recall",
        }
        config_path = run_dir / "recall-config.json"
        config_path.write_text(json.dumps(recall_config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        run(["node", "--check", "scripts/run-recall.mjs"])
        run(["node", "scripts/run-recall.mjs", str(config_path)])
        raw_path = latest_raw(run_dir)
    elif raw_path is None:
        raise SystemExit("--skip-recall requires --reuse-raw")

    if args.reuse_raw:
        raw_summary = raw_path.parent / "summary.json"
        if raw_summary.exists():
            report_raw_dir = run_dir / "raw"
            report_raw_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(raw_summary, report_raw_dir / "summary.json")

    run([sys.executable, "scripts/extract-timeline.py"])
    run([sys.executable, "scripts/extract-relations.py"])
    replay_dir = run_dir / "profile-replay"
    run([
        sys.executable,
        "scripts/replay-profiles.py",
        "--raw", str(raw_path),
        "--out", str(replay_dir),
        "--timeline", str(ROOT / suite["timeline"]),
        "--relations", str(ROOT / suite["relations"]),
        "--profiles", *profiles,
    ])

    manifest = {
        "schema_version": "qaq-profile-suite-run-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "suite_id": args.suite,
        "suite_path": str(suite_path.relative_to(ROOT)),
        "run_dir": str(run_dir.relative_to(ROOT)),
        "profiles": profiles,
        "raw_path": str(raw_path.relative_to(ROOT)),
        "timeline": suite["timeline"],
        "relations": suite["relations"],
        "top_k": suite["top_k"],
        "report_outputs": ["report.html", "profile-metrics.csv", "question-metrics.csv"],
    }
    (run_dir / "suite-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    run([sys.executable, "scripts/render_report.py", "--run-dir", str(run_dir)])
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
