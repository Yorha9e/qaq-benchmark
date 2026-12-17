#!/usr/bin/env python3
"""Run GEN-META-1: three L4-format arms, Mode B only, then judge-v3.

Raw outputs, traces, logs, and temporary files live under QAQ_E_ROOT. The
repository keeps only the sample, scripts, and compact run manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

QAQ = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
QUESTIONS = OUT / "questions-24.jsonl"
SAMPLE_MANIFEST = OUT / "sample-manifest.json"
ARMS = {
    "baseline": ("config-step-128k-sse.toml", "baseline"),
    "meta_header": ("config-gen-meta-header.toml", "meta_header"),
    "meta_role": ("config-gen-meta-role.toml", "meta_role"),
}
MIN_FREE_BYTES = 50 * 1024**3


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def atomic_write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def prepare_path(path: Path, force: bool) -> None:
    if not path.exists():
        return
    if not force:
        raise SystemExit(f"refusing to overwrite {path}")
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def ensure_manifest_replace_allowed(path: Path, force: bool) -> None:
    if path.exists() and not force:
        raise SystemExit(f"refusing to overwrite {path}")


def run(cmd: list[str], log: Path, env: dict[str, str]) -> None:
    with log.open("w", encoding="utf-8") as handle:
        handle.write(utc_now() + "\n")
        handle.write(" ".join(cmd) + "\n")
        handle.flush()
        subprocess.run(cmd, cwd=QAQ, env=env, stdout=handle, stderr=subprocess.STDOUT, check=True)


def validate_sample_manifest(sample_path: Path, questions_path: Path) -> dict:
    sample = json.loads(sample_path.read_text(encoding="utf-8"))
    rows = load_jsonl(questions_path)
    qids = [row["id"] for row in rows]
    if sha(questions_path) != sample.get("questions_sha256"):
        raise SystemExit("sample-manifest questions_sha256 mismatch")
    if len(qids) != sample.get("expected_rows_per_arm") or len(set(qids)) != len(qids):
        raise SystemExit("questions-24.jsonl row count/uniqueness mismatch")
    roster = [qid for stratum in sample.get("strata", {}).values() for qid in stratum]
    if qids != roster or len(set(roster)) != len(roster):
        raise SystemExit("questions-24.jsonl qid roster/order mismatch")
    if "erb_constrained_0403" in qids:
        raise SystemExit("erb_constrained_0403 must not be in GEN-META-1 sample")
    if not any(item.get("qid") == "erb_constrained_0403" for item in sample.get("excluded", [])):
        raise SystemExit("sample-manifest must explicitly exclude erb_constrained_0403")
    return sample


def binary_build_commands() -> list[tuple[Path, list[str], str]]:
    return [
        (QAQ / "bin" / "qaq-bench.exe", ["go", "build", "-o", "bin/qaq-bench.exe", "./cmd/qaq-bench"], "build-qaq-bench.log"),
        (QAQ / "bin" / "qaq-judge-v3.exe", ["go", "build", "-o", "bin/qaq-judge-v3.exe", "./cmd/qaq-judge-v3"], "build-qaq-judge-v3.log"),
    ]


def build_binaries(env: dict[str, str], log_dir: Path) -> None:
    (QAQ / "bin").mkdir(parents=True, exist_ok=True)
    for binary, command, log_name in binary_build_commands():
        run(command, log_dir / log_name, env)
        if not binary.is_file():
            raise SystemExit(f"go build did not produce {binary}")


def validate_result(path: Path, expected_format: str, expected_qids: list[str]) -> None:
    rows = load_jsonl(path)
    if len(rows) != len(expected_qids):
        raise SystemExit(f"result row count mismatch: {path} rows={len(rows)} want={len(expected_qids)}")
    by_qid = {row.get("qid"): row for row in rows}
    if set(by_qid) != set(expected_qids) or len(by_qid) != len(rows):
        raise SystemExit(f"result qid mismatch or duplicates: {path}")
    for row in rows:
        if row.get("l4_format") != expected_format:
            raise SystemExit(f"result l4_format mismatch: {path} qid={row.get('qid')} got={row.get('l4_format')}")
        if row.get("error") or row.get("finish_reason") == "length" or not str(row.get("answer") or "").strip():
            raise SystemExit(f"invalid generation row: {path} qid={row.get('qid')}")


def is_no_evidence_judge(judge: dict) -> bool:
    return judge.get("judged") is False and judge.get("error") == "no_evidence"


def validate_judge(path: Path, expected_qids: list[str]) -> int:
    rows = load_jsonl(path)
    if len(rows) != len(expected_qids):
        raise SystemExit(f"judge row count mismatch: {path} rows={len(rows)} want={len(expected_qids)}")
    by_qid = {row.get("qid"): row for row in rows}
    if set(by_qid) != set(expected_qids) or len(by_qid) != len(rows):
        raise SystemExit(f"judge qid mismatch or duplicates: {path}")
    no_evidence_rows = 0
    for row in rows:
        judge = row.get("judge_v3") or {}
        if is_no_evidence_judge(judge):
            if judge.get("truncated") or judge.get("evidence_truncated"):
                raise SystemExit(f"no_evidence judge row is truncated: {path} qid={row.get('qid')}")
            no_evidence_rows += 1
            continue
        if not judge.get("judged") or judge.get("error") or judge.get("truncated") or judge.get("evidence_truncated"):
            raise SystemExit(f"invalid judge-v3 row: {path} qid={row.get('qid')} judge={judge}")
    return no_evidence_rows


def validate_paired_invariants(result_paths: dict[str, Path], expected_qids: list[str]) -> None:
    loaded = {arm: {row["qid"]: row for row in load_jsonl(path)} for arm, path in result_paths.items()}
    baseline = loaded["baseline"]
    for arm in ("meta_header", "meta_role"):
        for qid in expected_qids:
            base, candidate = baseline[qid], loaded[arm][qid]
            for field in ("evidence_refs", "action", "answer_credit"):
                if candidate.get(field) != base.get(field):
                    raise SystemExit(f"paired invariant broken: arm={arm} qid={qid} field={field}")
            base_conflict = bool((base.get("signals") or {}).get("conflict_flag"))
            candidate_conflict = bool((candidate.get("signals") or {}).get("conflict_flag"))
            if candidate_conflict != base_conflict:
                raise SystemExit(f"paired conflict invariant broken: arm={arm} qid={qid}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="allow replacing this probe's existing outputs")
    parser.add_argument("--run-label", default="r1", help="trace/run id label, e.g. r2")
    parser.add_argument("--server", default="http://127.0.0.1:8096")
    parser.add_argument("--token", default="bench-token")
    args = parser.parse_args()

    e_root = Path(os.environ.get("QAQ_E_ROOT", "qaq-results"))
    run_root = e_root / "bench-results" / "gen-meta-salience"
    tmp_root = e_root / "tmp"
    run_root.mkdir(parents=True, exist_ok=True)
    tmp_root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(run_root.anchor).free < MIN_FREE_BYTES:
        raise SystemExit("E: free space below 50GiB")

    env = os.environ.copy()
    env.update({"TMP": str(tmp_root), "TEMP": str(tmp_root), "TMPDIR": str(tmp_root), "QAQ_E_ROOT": str(e_root)})
    sample = validate_sample_manifest(SAMPLE_MANIFEST, QUESTIONS)
    expected_qids = [row["id"] for row in load_jsonl(QUESTIONS)]

    manifest_paths = (OUT / "run-manifest.json", run_root / "run-manifest.json")
    for path in manifest_paths:
        ensure_manifest_replace_allowed(path, args.force)
    build_logs = [run_root / log_name for _, _, log_name in binary_build_commands()]
    for path in build_logs:
        prepare_path(path, args.force)
    build_binaries(env, run_root)

    bench_binary = QAQ / "bin" / "qaq-bench.exe"
    judge_binary = QAQ / "bin" / "qaq-judge-v3.exe"
    judge_config = QAQ / "config-step-128k-sse-judge-v3.toml"
    db_path = QAQ / "bench.db"
    for required in (bench_binary, judge_binary, judge_config, db_path):
        if not required.is_file():
            raise SystemExit(f"required binary/config/db not found: {required}")

    manifest: dict = {
        "schema_version": "gen-meta-salience-run-v1",
        "generated_at": utc_now(),
        "mode": "modeB",
        "claims_mode": "modeB",
        "order": "grouped",
        "concurrency": 2,
        "temperature": 0,
        "max_tokens": 131072,
        "stream": True,
        "questions": str(QUESTIONS),
        "questions_sha256": sha(QUESTIONS),
        "sample_manifest": str(SAMPLE_MANIFEST),
        "sample_manifest_sha256": sha(SAMPLE_MANIFEST),
        "sample_validation": "passed",
        "excluded_qids": [item["qid"] for item in sample.get("excluded", [])],
        "bench_db": str(db_path),
        "binaries": {
            "qaq-bench": {"path": str(bench_binary), "sha256": sha(bench_binary), "rebuilt": True},
            "qaq-judge-v3": {"path": str(judge_binary), "sha256": sha(judge_binary), "rebuilt": True},
        },
        "scripts": {
            "run_probe.py": sha(Path(__file__).resolve()),
            "analyze_probe.py": sha(OUT / "analyze_probe.py"),
        },
        "runtime_root": str(run_root),
        "arms": {},
    }

    result_paths: dict[str, Path] = {}
    for arm, (config_name, expected_format) in ARMS.items():
        config = QAQ / config_name
        stem = f"{arm}-modeB"
        result = run_root / f"{stem}.jsonl"
        result_meta = run_root / f"{stem}.jsonl.meta.json"
        evidence = run_root / f"{stem}.evidence.jsonl"
        evidence_manifest = run_root / f"{stem}.evidence-manifest.json"
        judge = run_root / f"{stem}.judge-v3.jsonl"
        judge_md = run_root / f"{stem}.judge-v3.md"
        judge_summary = run_root / f"{stem}.judge-v3.json"
        trace_dir = run_root / "traces" / f"gen-meta-{arm}-{args.run_label}"
        outputs = [result, result_meta, evidence, evidence_manifest, judge, judge_md, judge_summary, trace_dir]
        outputs += [run_root / f"{stem}.log", run_root / f"{stem}.evidence.log", run_root / f"{stem}.judge-v3.log"]
        for path in outputs:
            prepare_path(path, args.force)

        run_id = f"gen-meta-{arm}-{args.run_label}"
        common = [
            str(bench_binary), "run",
            "-config", config_name,
            "-server", args.server,
            "-token", args.token,
            "-baseline", "enhanced",
            "-claims", "modeB",
            "-mode", "full",
            "-order", "grouped",
            "-set", str(QUESTIONS),
            "-concurrency", "2",
            "-temperature", "0",
            "-db", str(db_path),
        ]
        run(common + ["-out", str(result), "-trace-dir", str(run_root / "traces"), "-run-id", run_id], run_root / f"{stem}.log", env)
        validate_result(result, expected_format, expected_qids)
        result_paths[arm] = result

        run([
            str(bench_binary), "evidence-export",
            "-results", str(result), "-questions", str(QUESTIONS),
            "-db", str(db_path), "-out", str(run_root / stem),
        ], run_root / f"{stem}.evidence.log", env)
        run([
            str(judge_binary),
            "-config", judge_config.name,
            "-results", str(result), "-questions", str(QUESTIONS),
            "-evidence", str(evidence),
            "-out", str(judge), "-out-md", str(judge_md),
            "-concurrency", "2",
        ], run_root / f"{stem}.judge-v3.log", env)
        no_evidence_rows = validate_judge(judge, expected_qids)

        manifest["arms"][arm] = {
            "config": config_name,
            "config_sha256": sha(config),
            "l4_format": expected_format,
            "result": str(result),
            "result_sha256": sha(result),
            "evidence": str(evidence),
            "evidence_sha256": sha(evidence),
            "judge_v3": str(judge),
            "judge_v3_sha256": sha(judge),
            "expected_no_evidence_rows": no_evidence_rows,
            "bench_db_sha256": sha(db_path),
            "trace_dir": str(trace_dir),
        }
        print(f"done {stem}", flush=True)

    validate_paired_invariants(result_paths, expected_qids)
    manifest["paired_invariants"] = "passed"
    payload = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    for path in manifest_paths:
        atomic_write_text(path, payload)


if __name__ == "__main__":
    main()
