#!/usr/bin/env python3
"""Profile registry, validation and lightweight detection for qaq-ops-bench."""

from __future__ import annotations

import argparse
import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "profiles" / "registry.json"
PROTECTED = {"tenant_id", "project_id", "source_ref", "content_hash", "status", "profile_id", "profile_version"}
REQUIRED_ROOT = {"schema_version", "profile_id", "profile_version", "profile_kind", "description"}
ALLOWED_TABLES = {"visibility", "mapping", "status_mapping", "timeline", "liveness", "credit", "defaults", "compatibility"}


def load_registry() -> dict[str, Any]:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def profile_by_id(profile_id: str) -> dict[str, Any]:
    for profile in load_registry()["profiles"]:
        if profile["id"] == profile_id:
            return profile
    raise SystemExit(f"unknown profile: {profile_id}")


def validate_profile(profile_id: str) -> dict[str, Any]:
    entry = profile_by_id(profile_id)
    path = ROOT / "profiles" / entry["file"]
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    errors = []
    missing = REQUIRED_ROOT - set(data)
    unknown = set(data) - REQUIRED_ROOT - ALLOWED_TABLES
    if missing:
        errors.append(f"missing root keys: {sorted(missing)}")
    if unknown:
        errors.append(f"unknown root keys: {sorted(unknown)}")
    if data.get("schema_version") != "1":
        errors.append("schema_version must be '1'")
    if data.get("profile_id") != profile_id:
        errors.append(f"profile_id mismatch: file={data.get('profile_id')} registry={profile_id}")
    if data.get("profile_kind") != "governance":
        errors.append("profile_kind must be 'governance'")

    visibility = data.get("visibility", {})
    hidden = set(visibility.get("hide", []))
    protected = set(visibility.get("protect", []))
    if hidden & PROTECTED:
        errors.append(f"protected fields hidden: {sorted(hidden & PROTECTED)}")
    if not PROTECTED <= protected:
        errors.append(f"protected fields missing: {sorted(PROTECTED - protected)}")

    bands = data.get("timeline", {}).get("distance_bands", [])
    if not bands:
        errors.append("timeline.distance_bands is empty")
    else:
        if bands[-1].get("max") != -1:
            errors.append("last timeline band must use max=-1")
        for index, band in enumerate(bands):
            multiplier = band.get("multiplier")
            if not isinstance(multiplier, (int, float)) or not 0 <= multiplier <= 1:
                errors.append(f"invalid multiplier at band {index}")
            if index and band.get("max") != -1 and bands[index - 1].get("max") >= band.get("max"):
                errors.append(f"timeline bands not ordered at {index}")

    credit = data.get("credit", {})
    if credit.get("formula") != "credit-v1":
        errors.append("credit.formula must be 'credit-v1'")
    if credit.get("fresh_source") not in {"entry_status", "business_timeline"}:
        errors.append("invalid credit.fresh_source")
    if credit.get("anchor_source") not in {"anchor_state", "source_precision"}:
        errors.append("invalid credit.anchor_source")

    result = {
        "profile_id": profile_id,
        "file": entry["file"],
        "kind": entry["kind"],
        "status": entry["status"],
        "config_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "valid": not errors,
        "errors": errors,
    }
    if errors:
        raise SystemExit(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def list_profiles() -> list[dict[str, Any]]:
    output = []
    for entry in load_registry()["profiles"]:
        result = validate_profile(entry["id"])
        output.append({**entry, **result})
    return output


def detect_profile(corpus: Path) -> dict[str, Any]:
    corpus = corpus.resolve()
    if not corpus.exists():
        raise SystemExit(f"corpus not found: {corpus}")
    files = [path for path in corpus.rglob("*") if path.is_file()]
    names = [path.name.lower() for path in files]
    product_signals = {
        "meeting_notes": sum(1 for name in names if "meeting" in name),
        "project_plans": sum(1 for name in names if "plan" in name),
        "structured_rules": sum(1 for path in files if path.suffix == ".structured"),
    }
    engineering_signals = {
        "git_metadata": int(any(path.name == ".git" for path in files)),
        "api_or_cli_docs": 0,
    }
    for path in files:
        if path.suffix.lower() not in {".md", ".txt"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
        except OSError:
            continue
        if any(token in text for token in ["api", "cli", "deployment", "repository", "commit"]):
            engineering_signals["api_or_cli_docs"] += 1

    product_score = sum(product_signals.values())
    engineering_score = sum(engineering_signals.values())
    if product_score > engineering_score:
        recommended = "product_ops_v1"
        confidence = min(0.95, 0.55 + 0.05 * product_score)
    elif engineering_score > product_score:
        recommended = "engineering_v1"
        confidence = min(0.95, 0.55 + 0.05 * engineering_score)
    else:
        recommended = None
        confidence = 0.0
    return {
        "corpus": str(corpus.relative_to(ROOT)) if corpus.is_relative_to(ROOT) else str(corpus),
        "recommended_profile": recommended,
        "confidence": confidence,
        "product_signals": product_signals,
        "engineering_signals": engineering_signals,
        "note": "Heuristic recommendation only; explicit profile selection is still required.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list", help="list and validate registered profiles")
    validate_parser = subparsers.add_parser("validate", help="validate one profile")
    validate_parser.add_argument("profile_id")
    detect_parser = subparsers.add_parser("detect", help="recommend a profile from corpus metadata")
    detect_parser.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    args = parser.parse_args()

    if args.command == "list":
        print(json.dumps(list_profiles(), ensure_ascii=False, indent=2))
    elif args.command == "validate":
        print(json.dumps(validate_profile(args.profile_id), ensure_ascii=False, indent=2))
    elif args.command == "detect":
        print(json.dumps(detect_profile(args.corpus), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
