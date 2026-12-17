#!/usr/bin/env python3
"""Import text knowledge and media assets into the benchmark corpus."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TEXT_FORMATS = {"md", "txt", "structured", "jsonl"}
ASSET_FORMATS = {"pdf", "docx", "pptx", "xlsx", "png", "jpg", "jpeg", "webp", "mp3", "mp4"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    manifest_path = args.manifest.resolve()
    if not manifest_path.is_relative_to(ROOT.parent):
        raise SystemExit("manifest must stay inside the project workspace")
    manifest = load_json(manifest_path)
    if manifest.get("schema_version") != "1":
        raise SystemExit("unsupported manifest schema_version")
    import_id = manifest.get("import_id", "")
    if not ID_PATTERN.fullmatch(import_id):
        raise SystemExit("invalid import_id")

    imported = []
    for index, source in enumerate(manifest.get("sources", [])):
        source_path = (manifest_path.parent / source["source"]).resolve()
        if not source_path.is_relative_to(ROOT.parent):
            raise SystemExit(f"source escapes workspace: {source_path}")
        if not source_path.exists() or not source_path.is_file():
            raise SystemExit(f"source not found: {source_path}")
        project = source.get("project_id", "global") or "global"
        if not ID_PATTERN.fullmatch(project):
            raise SystemExit(f"invalid project_id: {project}")
        scope = source.get("scope") or ("global" if project == "global" else f"project:{project}")
        source_type = source.get("source_type", "project_doc")
        fmt = source.get("format") or source_path.suffix.lstrip(".").lower()
        if fmt not in TEXT_FORMATS | ASSET_FORMATS:
            raise SystemExit(f"unsupported format: {fmt}")
        digest = sha256(source_path)
        if fmt in TEXT_FORMATS:
            destination = ROOT / "corpus" / project / source_path.name
        else:
            destination = ROOT / "corpus" / "assets" / project / source_path.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if sha256(destination) == digest:
                action = "skipped_identical"
            elif args.force:
                shutil.copy2(source_path, destination)
                action = "overwritten"
            else:
                raise SystemExit(f"destination exists with different content: {destination}")
        else:
            shutil.copy2(source_path, destination)
            action = "copied"
        imported.append({
            "index": index,
            "source": str(source_path.relative_to(ROOT.parent)),
            "destination": str(destination.relative_to(ROOT)),
            "project_id": project,
            "scope": scope,
            "source_type": source_type,
            "format": fmt,
            "title": source.get("title") or source_path.stem,
            "tags": source.get("tags") or [],
            "effective_at": source.get("effective_at"),
            "sha256": digest,
            "bytes": source_path.stat().st_size,
            "action": action,
        })

    out_dir = ROOT / "corpus" / "imports"
    out_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "schema_version": "1",
        "import_id": import_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "description": manifest.get("description", ""),
        "sources": imported,
    }
    (out_dir / f"{import_id}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    toml_lines = [
        f"# Imported by {import_id}",
        f"# generated_at: {record['generated_at']}",
        "",
    ]
    for item in imported:
        if item["format"] not in TEXT_FORMATS:
            continue
        toml_lines.extend([
            "[[files]]",
            f"path = {toml_string(item['destination'].removeprefix('corpus/'))}",
            f"format = {toml_string(item['format'])}",
            f"scope = {toml_string(item['scope'])}",
            f"project_id = {toml_string(item['project_id'])}",
            f"source_type = {toml_string(item['source_type'])}",
            "",
        ])
    (out_dir / f"{import_id}.toml").write_text("\n".join(toml_lines), encoding="utf-8")
    print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
