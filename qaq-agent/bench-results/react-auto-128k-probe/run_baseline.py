#!/usr/bin/env python3
"""Reproduce the archived baseline Mode A/B inputs for the ReAct probe.

This wrapper only invokes the existing qaq-bench runner.  It does not modify
production code or the ReAct probe implementation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[1]
MODES = ("A", "B")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.tmp-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def build_command(args: argparse.Namespace, mode: str) -> list[str]:
    output = Path(args.output_dir) / f"baseline-mode{mode}.jsonl"
    return [
        "go", "run", "./cmd/qaq-bench", "run",
        "-config", str(Path(args.config).resolve()),
        "-server", args.server,
        "-token", args.token,
        "-baseline", "enhanced",
        "-claims", f"mode{mode}",
        "-mode", "full",
        "-order", "grouped",
        "-set", str(Path(args.questions).resolve()),
        "-out", str(output.resolve()),
        "-trace-dir", str((Path(args.output_dir) / "traces").resolve()),
        "-run-id", f"react-probe-baseline-mode{mode}",
        "-concurrency", str(args.concurrency),
        "-seed", str(args.seed),
        "-temperature", str(args.temperature),
        "-db", str(Path(args.db).resolve()),
    ]


def load_qids(path: Path) -> list[str]:
    qids: list[str] = []
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            text = line.strip()
            if not text:
                continue
            try:
                row = json.loads(text)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"invalid JSON in {path} line {line_no}: {exc}") from exc
            qid = str(row.get("qid") or "")
            if not qid:
                raise RuntimeError(f"empty qid in {path} line {line_no}")
            qids.append(qid)
    if len(qids) != len(set(qids)):
        raise RuntimeError(f"duplicate qid in {path}")
    return qids


def run_baseline(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    commands = {mode: build_command(args, mode) for mode in MODES}
    if args.dry_run:
        return {"dry_run": True, "commands": commands}

    expected_qids = load_qids(Path(args.questions))
    for mode in MODES:
        output = output_dir / f"baseline-mode{mode}.jsonl"
        if output.exists() and not args.force:
            raise RuntimeError(f"refusing to overwrite {output}; use --force")
        subprocess.run(commands[mode], cwd=REPO_ROOT, check=True)
        actual_qids = load_qids(output)
        if set(actual_qids) != set(expected_qids) or len(actual_qids) != len(expected_qids):
            raise RuntimeError(f"baseline mode {mode} qid set does not match questions")

    script_names = (
        "main.go", "probe.go", "react.go", "probe_test.go",
        "analyze_probe.py", "test_analyze_probe.py",
        "run_baseline.py", "test_run_baseline.py",
    )
    inputs = {
        "questions": Path(args.questions).resolve(),
        "config": Path(args.config).resolve(),
        "db": Path(args.db).resolve(),
    }
    manifest = {
        "schema_version": "react-auto-probe-baseline-run-v1",
        "commands": commands,
        "inputs": {name: {"path": str(path), "sha256": sha256_file(path)} for name, path in inputs.items()},
        "scripts": {name: {"path": str(SCRIPT_DIR / name), "sha256": sha256_file(SCRIPT_DIR / name)} for name in script_names},
        "results": {
            f"mode{mode}": {
                "path": str((output_dir / f"baseline-mode{mode}.jsonl").resolve()),
                "sha256": sha256_file(output_dir / f"baseline-mode{mode}.jsonl"),
                "rows": len(expected_qids),
            }
            for mode in MODES
        },
    }
    atomic_write_json(output_dir / "baseline-run-manifest.json", manifest)
    return manifest


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", default=str(SCRIPT_DIR / "questions-3.jsonl"))
    parser.add_argument("--config", default=str(REPO_ROOT / "config-step-128k-sse.toml"))
    parser.add_argument("--db", default=str(REPO_ROOT / "bench.db"))
    parser.add_argument("--server", default="http://127.0.0.1:8096")
    parser.add_argument("--token", default="bench-token")
    parser.add_argument("--output-dir", default="<QAQ_RESULTS>/bench-results/react-auto-128k-probe")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--temperature", type=float, default=0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    manifest = run_baseline(args)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
