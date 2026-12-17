#!/usr/bin/env python3
"""Refresh gov-bench-v2 zero-LLM export and analysis into final-quality.

Phases:
  export  - refresh export + gov-metrics (run this first)
  analyze - run analysis after run_gov_action_probe.py consumed the same export
The published gov-bench-v2/results tree is never overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
GOV = REPO / "gov-bench-v2"
QAQ = REPO / "qaq-agent"
OUT = HERE / "gov-bench-v2"
TMP_ROOT = HERE / "gov-zero-llm-root"


def verify_export() -> str:
    export = OUT / "per-question-export.json"
    fingerprint_path = OUT / "per-question-export.fingerprint.json"
    if not export.is_file() or not fingerprint_path.is_file():
        raise SystemExit("missing export/fingerprint; run --phase export first")
    fingerprint = json.loads(fingerprint_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(export.read_bytes()).hexdigest()
    if digest != fingerprint.get("sha256"):
        raise SystemExit("per-question-export fingerprint mismatch")
    return digest


def export_phase() -> None:
    TMP_ROOT.mkdir(parents=True, exist_ok=True)
    (TMP_ROOT / "results").mkdir(parents=True, exist_ok=True)
    for rel in ("qaqd.toml", "questions", "manifest", "labels"):
        src = GOV / rel
        dst = TMP_ROOT / rel
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)

    env = os.environ.copy()
    env["GOV_BENCH_ROOT"] = str(TMP_ROOT)
    env["GOV_BENCH_ALLOW_OVERWRITE"] = "1"
    subprocess.run(
        [
            "go", "test", "-count=1", "-v",
            "-overlay=" + str(GOV / "tools" / "gov-bench-overlay.json"),
            "./internal/bench", "-run", "TestGovBenchV2AnalysisExport",
        ],
        cwd=QAQ,
        env=env,
        check=True,
    )

    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("per-question-export.json", "per-question-export.fingerprint.json"):
        shutil.copy2(TMP_ROOT / "results" / name, OUT / name)
    verify_export()
    for name in ("build-summary.json", "seed-stats.json"):
        shutil.copy2(GOV / "results" / name, OUT / name)

    common = [
        str(QAQ / "bin" / "qaq-bench.exe"), "gov-metrics",
        "-config", str(GOV / "qaqd.toml"),
        "-labels", str(GOV / "labels" / "gov-labels.jsonl"),
        "-server", "http://127.0.0.1:8098",
        "-token", "gov-bench-v2-token",
        "-set", str(GOV / "questions" / "gov-bench-v2.jsonl"),
        "-db", str(GOV / "gov-bench.db"),
        "-claims", "modeB", "-concurrency", "3", "-k", "20",
        "-qualification-mode", "beta", "-lambdas", "0",
    ]
    for manifest, scope, out_name in (
        ("gov-manifest-machine.jsonl", "preserve", "gov-metrics-machine.json"),
        ("gov-manifest-reference.jsonl", "preserve", "gov-metrics-reference.json"),
        ("gov-manifest-reference.jsonl", "doc", "gov-metrics-reference-doc-scope.json"),
    ):
        subprocess.run(
            common + [
                "-manifest", str(GOV / "manifest" / manifest),
                "-conflict-scope", scope,
                "-out", str(OUT / out_name),
            ],
            cwd=QAQ,
            check=True,
        )


def analyze_phase() -> None:
    for name in ("action-probe.jsonl", "action-probe-summary.json", "action-probe-export.json"):
        if not (OUT / name).is_file():
            raise SystemExit(f"run_gov_action_probe.py after --phase export; missing {OUT / name}")
    digest = verify_export()
    sidecar = json.loads((OUT / "action-probe-export.json").read_text(encoding="utf-8"))
    if sidecar.get("export_sha256") != digest:
        raise SystemExit("action probe consumed a different export; rerun probe after export phase")

    spec = importlib.util.spec_from_file_location("gov_analyze_results", GOV / "tools" / "analyze_results.py")
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load gov-bench-v2 analyzer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.RESULTS = OUT
    module.main()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("export", "analyze"), required=True)
    args = parser.parse_args()
    if args.phase == "export":
        export_phase()
    else:
        analyze_phase()


if __name__ == "__main__":
    main()
