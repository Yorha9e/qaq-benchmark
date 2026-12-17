#!/usr/bin/env python3
"""Synthetic negative-control demo: candidate regression must fail the feedback gate."""
from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("FEEDBACK_DEMO_DIR", str(ROOT / "results" / "feedback-shadow-demo-v2")))
BASE = os.environ.get("FEEDBACK_DEMO_BASE", "http://127.0.0.1:8099")
TOKEN = "feedback-demo-token"
SCOPE = "project:proj-alpha"
DB = OUT / "demo.db"
CONFIG = OUT / "config.toml"
QAQ_GOV = ROOT.parent / "qaq-agent" / "bin" / "qaq-gov.exe"


def request(method: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", f"Bearer {TOKEN}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def state() -> dict:
    query = urllib.parse.urlencode({"scope": SCOPE})
    rows = request("GET", f"/v1/feedback/state?{query}").get("states", [])
    return rows[0] if rows else {"state_version": 0, "state_hash": ""}


def run_cli(args: list[str]) -> dict:
    proc = subprocess.run([str(QAQ_GOV), *args], cwd=ROOT.parent / "qaq-agent", capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"qaq-gov {' '.join(args)} failed: {proc.stdout}\n{proc.stderr}")
    return json.loads([line for line in proc.stdout.splitlines() if line.strip()][-1])


def main() -> None:
    before = state()
    baseline = json.loads((OUT / "baseline-metrics.json").read_text(encoding="utf-8"))
    candidate = json.loads(json.dumps(baseline))
    candidate["gt"]["num"] = max(0, candidate["gt"]["num"] - 1)
    candidate["a0"]["num"] = max(0, candidate["a0"]["num"] - 1)
    candidate["in_place_unused"]["num"] = min(candidate["in_place_unused"]["den"], candidate["in_place_unused"]["num"] + 1)
    candidate["run_meta"] = {
        "synthetic": True,
        "kind": "synthetic_negative_control",
        "derived_from": "feedback-shadow-demo-v2/baseline-metrics.json",
        "mutation": "gt_num-1,a0_num-1,in_place_unused_num+1",
    }
    candidate_path = OUT / "candidate-synthetic-negative-control.json"
    candidate_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    gate = run_cli([
        "feedback-gate", "-db", str(DB), "-config", str(CONFIG),
        "-baseline", str(OUT / "baseline-metrics.json"),
        "-candidate", str(candidate_path),
        "-scope", SCOPE, "-state-version", str(before["state_version"]),
        "-actor", "demo-negative-control", "-reason", "synthetic candidate regression",
        "-out", str(OUT / "gate-fail.json"), "-out-md", str(OUT / "gate-fail.md"),
    ])
    after = state()
    if gate.get("verdict") != "fail":
        raise RuntimeError(f"expected fail, got {gate}")
    if after["state_version"] != before["state_version"] or after["state_hash"] != before["state_hash"]:
        raise RuntimeError(f"fail gate advanced state: before={before} after={after}")
    if after.get("shadow_validated"):
        raise RuntimeError("fail gate must not set shadow_validated")

    summary = {
        "schema_version": "feedback-gate-fail-demo-v1",
        "ok": True,
        "synthetic": True,
        "before": before,
        "gate": gate,
        "after": after,
        "state_unchanged": True,
        "applied_to_runtime": False,
    }
    (OUT / "gate-fail-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "verdict": gate["verdict"], "state_unchanged": True, "summary": str(OUT / "gate-fail-summary.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
