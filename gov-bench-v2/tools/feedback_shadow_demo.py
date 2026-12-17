#!/usr/bin/env python3
"""Live feedback-shadow closed-loop demo against an isolated qaqd on 127.0.0.1:8099."""
from __future__ import annotations

import json
import os
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("FEEDBACK_DEMO_DIR", str(ROOT / "results" / "feedback-shadow-demo")))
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
    return request("GET", f"/v1/feedback/state?{query}")


def first_state() -> dict:
    rows = state().get("states", [])
    return rows[0] if rows else {"state_version": 0, "state_hash": ""}


def run_cli(args: list[str]) -> dict:
    proc = subprocess.run([str(QAQ_GOV), *args], cwd=ROOT.parent / "qaq-agent", capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"qaq-gov {' '.join(args)} failed: {proc.stdout}\n{proc.stderr}")
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ingest = request("POST", "/v1/ingest", {
        "path": "demo.md",
        "format": "structured",
        "content": "规则: 超时 = 60 秒\n规则: 连接池 = 200",
        "scope": SCOPE,
        "project_id": "proj-alpha",
        "source_type": "formal",
    })
    entries = request("POST", "/v1/entries", {"op": "search", "project_id": "proj-alpha"}).get("entries", [])
    refs = [e["source_ref"] for e in entries if e.get("source_ref")]
    if len(refs) < 2:
        raise RuntimeError(f"demo needs at least 2 refs, got {refs}")

    before = first_state()
    down = request("POST", "/v1/feedback", {
        "trace_id": "trace-feedback-demo",
        "type": "down",
        "content": "demo down",
        "feedback_scope": SCOPE,
        "target_refs": [{"ref": refs[0]}],
        "entity_id": "timeout",
        "fact_key": "timeout_seconds",
        "expected_action": "A0",
        "reason": "demo review",
        "idempotency_key": "demo-down-1",
        "expected_state_version": before["state_version"],
    })
    after_down = first_state()

    correction = request("POST", "/v1/feedback", {
        "trace_id": "trace-feedback-demo",
        "type": "correction",
        "content": "demo correction",
        "feedback_scope": SCOPE,
        "target_refs": [{"ref": refs[0]}, {"ref": refs[1]}],
        "entity_id": "timeout",
        "fact_key": "timeout_seconds",
        "correction_content": "两份文档口径冲突，需复核",
        "correction_kind": "conflict",
        "reason": "demo conflict",
        "idempotency_key": "demo-correction-1",
        "expected_state_version": after_down["state_version"],
    })
    after_correction = first_state()
    version_before_gate = after_correction["state_version"]
    hash_before_gate = after_correction["state_hash"]

    gate = run_cli([
        "feedback-gate", "-db", str(DB), "-config", str(CONFIG),
        "-baseline", str(OUT / "baseline-metrics.json"),
        "-candidate", str(OUT / "candidate-metrics.json"),
        "-scope", SCOPE, "-state-version", str(version_before_gate),
        "-actor", "demo-runner", "-reason", "demo gate pass",
        "-out", str(OUT / "gate.json"), "-out-md", str(OUT / "gate.md"),
    ])
    after_gate = first_state()

    rollback = run_cli([
        "feedback-rollback", "-db", str(DB), "-config", str(CONFIG),
        "-scope", SCOPE, "-to-version", str(version_before_gate),
        "-expected-state-version", str(after_gate["state_version"]),
        "-actor", "demo-runner", "-reason", "demo rollback",
        "-out", str(OUT / "rollback.json"), "-out-md", str(OUT / "rollback.md"),
    ])
    after_rollback = first_state()

    replay = run_cli([
        "feedback-replay", "-db", str(DB), "-scope", SCOPE,
        "-out", str(OUT / "replay.json"), "-out-md", str(OUT / "replay.md"),
    ])
    replay_doc = json.loads((OUT / "replay.json").read_text(encoding="utf-8"))
    if not replay_doc.get("chain_verified"):
        raise RuntimeError("replay chain_verified=false")
    if replay_doc.get("mismatches"):
        raise RuntimeError(f"replay mismatches: {replay_doc['mismatches']}")
    if after_rollback["state_hash"] != hash_before_gate:
        raise RuntimeError("rollback did not restore historical state_hash")

    summary = {
        "schema_version": "feedback-shadow-demo-v1",
        "ok": True,
        "ingest_event_seq": ingest.get("event_seq"),
        "refs": refs,
        "down": down,
        "after_down": after_down,
        "correction": correction,
        "after_correction": after_correction,
        "gate": gate,
        "after_gate": after_gate,
        "rollback": rollback,
        "after_rollback": after_rollback,
        "replay": replay,
        "replay_items": len(replay_doc.get("items", [])),
        "rollback_hash_restored": True,
        "applied_to_runtime": False,
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "summary": str(OUT / "summary.json"), "replay_items": summary["replay_items"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
