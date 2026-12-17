#!/usr/bin/env python3
"""Run the gov-bench-v2 action probe into the final-quality directory.

The published gov-bench-v2/results tree is read-only input. This wrapper reuses
the existing probe implementation but redirects all writes to a new run dir.
Run run_gov_zero_llm.py --phase export first, then this probe, then --phase analyze.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
GOV = ROOT / "gov-bench-v2"
OUT = Path(__file__).resolve().parent / "gov-bench-v2"


def main() -> None:
    spec = importlib.util.spec_from_file_location("gov_action_probe", GOV / "tools" / "action_probe.py")
    if spec is None or spec.loader is None:
        raise SystemExit("cannot load gov-bench-v2 action probe")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.CONFIG = ROOT / "qaq-agent" / "config-mimo-v2.6-flash.toml"
    module.QAQ = ROOT / "qaq-agent" / "bin" / "qaq.exe"

    OUT.mkdir(parents=True, exist_ok=True)
    export = OUT / "per-question-export.json"
    fingerprint_path = OUT / "per-question-export.fingerprint.json"
    if not export.is_file() or not fingerprint_path.is_file():
        raise SystemExit("run_gov_zero_llm.py --phase export first; missing export/fingerprint")
    fingerprint = json.loads(fingerprint_path.read_text(encoding="utf-8"))
    actual = hashlib.sha256(export.read_bytes()).hexdigest()
    if actual != fingerprint.get("sha256"):
        raise SystemExit("per-question-export fingerprint mismatch; rerun --phase export")
    export_doc = json.loads(export.read_text(encoding="utf-8"))
    flag_tables = []
    for run in export_doc.get("runs", []):
        table = {}
        for question in run.get("questions", []):
            for candidate in question.get("candidates", []):
                table[(question["id"], candidate["ref"])] = bool(candidate.get("conflict"))
        flag_tables.append(table)
    if flag_tables and any(table != flag_tables[0] for table in flag_tables[1:]):
        raise SystemExit("conflict flags differ across export runs; refuse ambiguous last-wins merge")
    sidecar = {
        "schema_version": "gov-action-probe-export-v1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "export_sha256": actual,
        "export_path": str(export),
    }
    (OUT / "action-probe-export.json").write_text(json.dumps(sidecar, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    module.RESULTS = OUT
    module.main()
    if hashlib.sha256(export.read_bytes()).hexdigest() != actual:
        raise SystemExit("export changed during action probe; rerun probe")


if __name__ == "__main__":
    main()
