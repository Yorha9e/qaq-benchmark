#!/usr/bin/env python3
"""Back up QAQ-related Temp artifacts to E: without deleting the originals.

Large repository copies are deduplicated file-by-file against the current QAQ
repository. Identical files are recorded in the manifest but not copied;
unique or changed files are copied with their original relative paths.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


LARGE_COPY_NAMES = {
    "qaq-probe",
    "qaq-copy",
    "qaqcopy",
    "qaqcopy2",
    "qaqcopy3",
    "qaqcopy4",
    "qaqcopy5",
    "qcopy",
}

EXCLUDED_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
}

SENSITIVE_NAMES = {
    ".env",
    "id_rsa",
    "id_ed25519",
    "qaq-feishu-probe.toml",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIR_NAMES or name.startswith("go-build") or name.startswith("kimimock")


def is_sensitive(path: Path) -> bool:
    return path.name.lower() in SENSITIVE_NAMES or path.name.lower().startswith(".env.")


def iter_files(root: Path) -> Iterable[Path]:
    for current, dirnames, filenames in os.walk(root):
        current_path = Path(current)
        dirnames[:] = sorted(
            name for name in dirnames if not is_excluded_dir(name)
        )
        for filename in sorted(filenames):
            yield current_path / filename


def select_temp_entries(temp_root: Path) -> list[Path]:
    entries: list[Path] = []
    for path in sorted(temp_root.iterdir(), key=lambda item: item.name.lower()):
        name = path.name
        if not (
            name.lower().startswith("qaq")
            or name.lower().startswith("qcopy")
            or name == "g1mut"
            or name == "g2probe2"
            or name == "bench-results-backup"
            or name.startswith("TestFeedbackReopen")
        ):
            continue
        if path.is_dir() and is_excluded_dir(name):
            continue
        entries.append(path)
    return entries


def relative_to(path: Path, root: Path) -> Path:
    return path.relative_to(root)


def copy_verified(source: Path, destination: Path, expected_hash: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(destination.name + ".part")
    if partial.exists():
        partial.unlink()
    shutil.copy2(source, partial)
    actual_hash = sha256_file(partial)
    if actual_hash != expected_hash:
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"hash mismatch while copying: {source}")
    os.replace(partial, destination)


def verify_copied_files(records: list[dict]) -> None:
    for record in records:
        if record["status"] != "copied":
            continue
        destination = Path(record["destination"])
        actual_hash = sha256_file(destination)
        if actual_hash != record["sha256"]:
            raise RuntimeError(f"hash mismatch after copy: {destination}")


def main() -> int:
    script_path = Path(__file__).resolve()
    repo_default = script_path.parents[3]
    parser = argparse.ArgumentParser()
    parser.add_argument("--temp-root", type=Path, default=Path("<HOME>/AppData/Local/Temp"))
    parser.add_argument("--repo", type=Path, default=repo_default)
    parser.add_argument("--dest", type=Path, default=Path("<QAQ_RESULTS>/backups/c-temp-2026-12-04"))
    parser.add_argument("--execute", action="store_true", help="perform copies; default is dry-run")
    parser.add_argument("--force", action="store_true", help="allow a non-empty destination")
    args = parser.parse_args()

    temp_root = args.temp_root.resolve()
    repo = args.repo.resolve()
    dest = args.dest.resolve()
    if not temp_root.is_dir():
        raise SystemExit(f"Temp root not found: {temp_root}")
    if not repo.is_dir():
        raise SystemExit(f"Repo root not found: {repo}")
    if dest.exists() and any(dest.iterdir()) and not args.force:
        raise SystemExit(f"Destination is not empty: {dest}")

    free_bytes = shutil.disk_usage(dest.anchor).free
    if free_bytes < 50 * 1024**3:
        raise SystemExit(f"E: free space below 50GiB: {free_bytes}")

    entries = select_temp_entries(temp_root)
    records: list[dict] = []
    skipped_dirs: list[dict] = []
    copied_bytes = 0
    same_bytes = 0

    for entry in entries:
        if entry.is_file():
            files = [entry]
            source_root = temp_root
        else:
            files = list(iter_files(entry))
            source_root = entry

        for source in files:
            source_rel = relative_to(source, source_root)
            repo_rel = source_rel if entry.name in LARGE_COPY_NAMES else None
            repo_file = repo / repo_rel if repo_rel is not None else None
            record = {
                "timestamp": utc_now(),
                "source": str(source),
                "source_root": str(source_root),
                "relative_source": str(source_rel),
                "repo_relative": str(repo_rel) if repo_rel is not None else None,
                "size": source.stat().st_size,
            }

            if is_sensitive(source):
                record.update({"status": "skipped_sensitive", "sha256": None, "destination": None})
                records.append(record)
                continue

            source_hash = sha256_file(source)
            record["sha256"] = source_hash
            if repo_file is not None and repo_file.is_file() and repo_file.stat().st_size == source.stat().st_size:
                repo_hash = sha256_file(repo_file)
                if repo_hash == source_hash:
                    record.update({"status": "same_as_repo", "destination": None})
                    records.append(record)
                    same_bytes += source.stat().st_size
                    continue

            destination = dest / entry.name / source_rel
            record["destination"] = str(destination)
            if args.execute:
                copy_verified(source, destination, source_hash)
            record["status"] = "copied" if args.execute else "would_copy"
            records.append(record)
            copied_bytes += source.stat().st_size

    summary = {
        "generated_at": utc_now(),
        "mode": "execute" if args.execute else "dry_run",
        "temp_root": str(temp_root),
        "repo": str(repo),
        "destination": str(dest),
        "selected_entries": [str(path) for path in entries],
        "files": len(records),
        "copied_files": sum(record["status"] == "copied" for record in records),
        "would_copy_files": sum(record["status"] == "would_copy" for record in records),
        "same_as_repo_files": sum(record["status"] == "same_as_repo" for record in records),
        "skipped_sensitive_files": sum(record["status"] == "skipped_sensitive" for record in records),
        "copied_bytes": copied_bytes,
        "same_as_repo_bytes": same_bytes,
        "excluded_dir_names": sorted(EXCLUDED_DIR_NAMES),
        "excluded_dir_prefixes": ["go-build*", "kimimock*"],
    }

    if args.execute:
        verify_copied_files(records)
        dest.mkdir(parents=True, exist_ok=True)
        manifest_path = dest / "manifest.jsonl"
        sums_path = dest / "SHA256SUMS.txt"
        summary_path = dest / "summary.json"
        with manifest_path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        with sums_path.open("w", encoding="utf-8", newline="\n") as handle:
            for record in records:
                if record["status"] == "copied":
                    destination = Path(record["destination"])
                    relative_destination = destination.relative_to(dest)
                    handle.write(f"{record['sha256']}  {relative_destination.as_posix()}\n")
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - CLI must fail closed with a clear message
        print(f"BACKUP FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
