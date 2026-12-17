#!/usr/bin/env python3
"""Offline reference replay for engineering_v1 and product_ops_v1 profiles.

This is a benchmark-side reference implementation, not the qaq-arch runtime.
It reads the raw candidate pool produced by run-recall.mjs and applies the
profile contract to score and rank the same hits.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import tomllib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def unique(values):
    return list(dict.fromkeys(value for value in values if value))


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def mean(values):
    cleaned = [value for value in values if isinstance(value, (int, float)) and math.isfinite(value)]
    return sum(cleaned) / len(cleaned) if cleaned else None


def clip(value: float) -> float:
    return min(1.0, max(0.0, value))


def auth_for(source_type: str, alias: bool) -> float:
    base = {"formal": 1.0, "project_doc": 0.9, "meeting": 0.7, "chat": 0.5}.get(source_type, 0.5)
    return base * 0.9 if alias else base


def fresh_for(status: str) -> float:
    return {"active": 1.0, "pending": 0.6, "historical": 0.25, "deprecated": 0.0}.get(status, 0.6)


def anchor_for(state: str) -> float:
    return {"resolved": 1.0, "drifted": 0.6, "unknown": 0.6, "unresolved": 0.0}.get(state, 0.0)


def scope_fit_for(scope: str, allowed: set[str]) -> float:
    if scope == "global":
        return 0.7
    if any(scope == f"project:{project}" for project in allowed):
        return 1.0
    return 0.4


def source_precision(source_ref: str) -> float:
    if "#" in source_ref and "~" in source_ref:
        return 1.0
    if "#" in source_ref:
        return 0.6
    return 0.0


def event_matches_hit(event: dict[str, Any], hit: dict[str, Any]) -> bool:
    if event.get("doc_path") != hit.get("doc_path"):
        return False
    event_ref = event.get("source_ref", "")
    hit_ref = hit.get("source_ref", "")
    if not event_ref or not hit_ref:
        return False
    return hit_ref == event_ref or hit_ref.startswith(event_ref) or event_ref.startswith(hit_ref)


def timeline_multiplier(distance: int, bands: list[dict[str, Any]]) -> float:
    for band in bands:
        maximum = band.get("max")
        if maximum == -1 or distance <= maximum:
            return float(band.get("multiplier", 1.0))
    return float(bands[-1].get("multiplier", 1.0)) if bands else 1.0


def timeline_signal(
    hit: dict[str, Any],
    events: list[dict[str, Any]],
    profile: dict[str, Any],
) -> dict[str, Any]:
    matching = [event for event in events if event_matches_hit(event, hit)]
    if not matching:
        return {
            "fresh": fresh_for(hit.get("status", "")),
            "coverage": "NOT_COVERED",
            "distance": None,
            "event_ids": [],
            "reason": "no_matching_timeline_event",
        }

    by_topic = defaultdict(list)
    for event in events:
        by_topic[(event.get("project_id"), event.get("topic_key"))].append(event)

    candidates = []
    for event in matching:
        status = event.get("status")
        if status in {"effective", "confirmed"}:
            base = 1.0
        elif status in {"proposed", "conflicted"}:
            base = 0.6
        elif status == "historical":
            base = 0.25
        elif status == "deprecated":
            base = 0.0
        else:
            base = fresh_for(hit.get("status", ""))
        topic_events = by_topic[(event.get("project_id"), event.get("topic_key"))]
        later = [item for item in topic_events if item.get("sequence", 0) > event.get("sequence", 0)]
        distance = len(later)
        multiplier = timeline_multiplier(distance, profile.get("timeline", {}).get("distance_bands", []))
        candidates.append({
            "fresh": base * multiplier,
            "distance": distance,
            "event_id": event.get("event_id"),
            "status": status,
            "base_fresh": base,
            "multiplier": multiplier,
        })

    chosen = min(candidates, key=lambda item: item["fresh"])
    return {
        "fresh": chosen["fresh"],
        "coverage": "COVERED",
        "distance": chosen["distance"],
        "event_ids": unique(item["event_id"] for item in matching),
        "reason": "business_timeline",
        "details": candidates,
    }


def relation_indexes(relations: list[dict[str, Any]]) -> dict[str, Any]:
    conflict_refs = set()
    duplicate_refs = set()
    override_targets = defaultdict(set)
    for relation in relations:
        relation_type = relation.get("relation_type")
        if relation_type == "conflicts_with":
            conflict_refs.add(relation.get("from_ref"))
            conflict_refs.add(relation.get("to_ref"))
        elif relation_type == "duplicate":
            duplicate_refs.add(relation.get("from_ref"))
        elif relation_type == "overrides":
            override_targets[relation.get("to_ref")].add(relation.get("project_id"))
    return {
        "conflict_refs": conflict_refs,
        "duplicate_refs": duplicate_refs,
        "override_targets": override_targets,
    }


def score_hits(
    hits: list[dict[str, Any]],
    allowed: set[str],
    profile: dict[str, Any],
    events: list[dict[str, Any]],
    top_k: int,
    relations: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if not hits:
        return []
    indexes = relation_indexes(relations or [])
    sims = [float(hit.get("sim") or 0.0) for hit in hits]
    minimum, maximum = min(sims), max(sims)
    scored = []
    for hit, sim in zip(hits, sims):
        norm_sim = 0.5 if maximum - minimum < 1e-12 else (sim - minimum) / (maximum - minimum)
        status_mapping = profile.get("status_mapping", {})
        status = status_mapping.get(hit.get("status"), hit.get("status"))
        credit_cfg = profile.get("credit", {})
        timeline = timeline_signal(hit, events, profile) if credit_cfg.get("fresh_source") == "business_timeline" else {
            "fresh": fresh_for(status),
            "coverage": "N/A",
            "distance": None,
            "event_ids": [],
            "reason": "entry_status",
        }
        source_ref = hit.get("source_ref", "")
        relation_flags = {
            "conflict": source_ref in indexes["conflict_refs"],
            "duplicate": source_ref in indexes["duplicate_refs"],
            "overridden": bool((indexes["override_targets"].get(source_ref) or set()) & allowed),
        }
        fresh = timeline["fresh"]
        if relation_flags["overridden"]:
            fresh = min(fresh, 0.25)
        auth = auth_for(hit.get("source_type", ""), hit.get("alias", False))
        if relation_flags["duplicate"]:
            auth *= 0.9
        signal = {
            "fresh": fresh,
            "auth": auth,
            "scope_fit": scope_fit_for(hit.get("scope", ""), allowed),
            "anchor": source_precision(source_ref)
            if credit_cfg.get("anchor_source") == "source_precision"
            else anchor_for(hit.get("anchor_state", "")),
            "conflict": 1.0 if hit.get("conflict") or relation_flags["conflict"] else 0.0,
        }
        credit = clip(
            0.30 * signal["fresh"]
            + 0.30 * signal["auth"]
            + 0.25 * signal["scope_fit"]
            + 0.15 * signal["anchor"]
            - 0.30 * signal["conflict"]
        )
        fuse = 0.60 * norm_sim + 0.40 * credit
        scored.append({
            **hit,
            "status": status,
            "norm_sim": norm_sim,
            "signal": signal,
            "credit": credit,
            "fuse": fuse,
            "timeline": timeline,
            "relation_flags": relation_flags,
        })
    scored.sort(key=lambda item: (-item["fuse"], item.get("source_ref", "")))
    return scored[:top_k]


def evaluate_row(
    row: dict[str, Any],
    profile: dict[str, Any],
    events: list[dict[str, Any]],
    top_k: int,
    relations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    allowed = set(row.get("allowed_project_ids") or [])
    expected_docs = unique(row.get("expected_docs") or [])
    hits = row.get("hits") or []
    top = score_hits(hits, allowed, profile, events, top_k, relations)
    top_docs = unique(hit.get("doc_path") for hit in top)
    top_set = set(top_docs)
    expected_set = set(expected_docs)
    hit_docs = unique(hit.get("doc_path") for hit in hits)
    hit_set = set(hit_docs)
    qualified_docs = unique(hit.get("doc_path") for hit in hits if hit.get("qualified"))
    qualified_set = set(qualified_docs)

    out_of_domain = []
    if allowed:
        for hit in hits:
            global_hit = (
                hit.get("scope") == "global"
                or hit.get("project_id") == "global"
                or str(hit.get("doc_path", "")).startswith("global/")
            )
            if not global_hit and hit.get("project_id") not in allowed:
                out_of_domain.append(hit)
    stale = [hit for hit in hits if hit.get("status") in {"historical", "deprecated"}]
    is_conflict = "conflict" in str(row.get("type", "")) or row.get("expect_action") == "A3"
    conflict_dual = None
    if is_conflict and len(expected_docs) >= 2:
        conflict_dual = all(doc in hit_set for doc in expected_docs)

    timeline_covered = sum(1 for hit in top if hit["timeline"]["coverage"] == "COVERED")
    return {
        "qid": row.get("qid"),
        "type": row.get("type"),
        "expected_docs": expected_docs,
        "allowed_project_ids": sorted(allowed),
        "gt_doc_recall_pool": ratio(len(expected_set & hit_set), len(expected_docs)),
        "gt_doc_recall_qualified": ratio(len(expected_set & qualified_set), len(expected_docs)),
        "gt_doc_recall_topk": ratio(len(expected_set & top_set), len(expected_docs)),
        "gt_docs_in_topk": [doc for doc in expected_docs if doc in top_set],
        "gt_docs_displaced": [doc for doc in expected_docs if doc in hit_set and doc not in top_set],
        "out_of_domain_rate": ratio(len(out_of_domain), len(hits)),
        "stale_admission_rate": ratio(len(stale), len(hits)),
        "conflict_dual_recall": conflict_dual,
        "timeline_coverage": ratio(timeline_covered, len(top)),
        "avg_fresh": mean([hit["signal"]["fresh"] for hit in top]),
        "topk": [
            {
                "source_ref": hit.get("source_ref"),
                "doc_path": hit.get("doc_path"),
                "project_id": hit.get("project_id"),
                "status": hit.get("status"),
                "source_type": hit.get("source_type"),
                "credit": hit["credit"],
                "fuse": hit["fuse"],
                "signal": hit["signal"],
                "timeline": hit["timeline"],
                "relation_flags": hit["relation_flags"],
            }
            for hit in top
        ],
    }


def summarize(rows: list[dict[str, Any]], profile: dict[str, Any]) -> dict[str, Any]:
    with_gt = [row for row in rows if row["expected_docs"]]
    conflict_rows = [row for row in rows if row["conflict_dual_recall"] is not None]
    hidden = profile.get("visibility", {}).get("hide", [])
    protected = set(profile.get("visibility", {}).get("protect", []))
    return {
        "profile_id": profile["profile_id"],
        "profile_version": profile["profile_version"],
        "questions": len(rows),
        "questions_with_gt": len(with_gt),
        "gt_doc_recall_pool_mean": mean([row["gt_doc_recall_pool"] for row in with_gt]),
        "gt_doc_recall_qualified_mean": mean([row["gt_doc_recall_qualified"] for row in with_gt]),
        "gt_doc_recall_topk_mean": mean([row["gt_doc_recall_topk"] for row in with_gt]),
        "full_topk_recall_questions": sum(1 for row in with_gt if row["gt_doc_recall_topk"] == 1.0),
        "gt_displaced_total": sum(len(row["gt_docs_displaced"]) for row in with_gt),
        "out_of_domain_rate_mean": mean([row["out_of_domain_rate"] for row in rows]),
        "stale_admission_rate_mean": mean([row["stale_admission_rate"] for row in rows]),
        "conflict_dual_recall_mean": mean([float(row["conflict_dual_recall"]) for row in conflict_rows]),
        "timeline_coverage_mean": mean([row["timeline_coverage"] for row in rows])
        if profile.get("credit", {}).get("fresh_source") == "business_timeline"
        else None,
        "avg_fresh_mean": mean([row["avg_fresh"] for row in rows]),
        "hidden_fields": hidden,
        "protected_fields_ok": not (set(hidden) & protected),
    }


def pct(value):
    return "N/A" if value is None else f"{value * 100:.1f}%"


def markdown(summaries: list[dict[str, Any]]) -> str:
    lines = [
        "# QAQ 产运 Profile 离线回放对比",
        "",
        "| metric | " + " | ".join(item["profile_id"] for item in summaries) + " |",
        "|---|---:|",
    ]
    metrics = [
        ("questions", "questions"),
        ("with GT", "questions_with_gt"),
        ("GT recall@pool", "gt_doc_recall_pool_mean"),
        ("GT recall@qualified", "gt_doc_recall_qualified_mean"),
        ("GT recall@top-k", "gt_doc_recall_topk_mean"),
        ("full top-k recall", "full_topk_recall_questions"),
        ("GT displaced", "gt_displaced_total"),
        ("out-of-domain", "out_of_domain_rate_mean"),
        ("stale admission", "stale_admission_rate_mean"),
        ("conflict dual recall", "conflict_dual_recall_mean"),
        ("timeline coverage", "timeline_coverage_mean"),
        ("avg fresh", "avg_fresh_mean"),
    ]
    for label, key in metrics:
        values = []
        for item in summaries:
            value = item[key]
            if key in {"questions", "questions_with_gt", "full_topk_recall_questions", "gt_displaced_total"}:
                values.append(str(value))
            else:
                values.append(pct(value))
        lines.append(f"| {label} | " + " | ".join(values) + " |")
    lines.extend(["", "## 说明", "", "- 同一 raw candidate pool，仅 Profile 不同。", "- 这是 benchmark 参考实现，不是 qaq-arch 运行时。", "- Timeline 来源由 run manifest 中的 `timeline_path` 记录。", "- 无 Timeline 覆盖时回退 entry status，并显式记 `NOT_COVERED`。"])
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--profiles", nargs="+", default=["engineering_v1", "product_ops_v1"])
    parser.add_argument("--timeline", type=Path, default=ROOT / "config" / "timeline-events.jsonl")
    parser.add_argument("--relations", type=Path)
    args = parser.parse_args()

    raw_path = args.raw.resolve()
    timeline_path = args.timeline.resolve()
    relations_path = args.relations.resolve() if args.relations else None
    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = load_jsonl(raw_path)
    events = load_jsonl(timeline_path)
    relations = load_jsonl(relations_path) if relations_path else []

    summaries = []
    all_outputs = {}
    for profile_name in args.profiles:
        profile_path = ROOT / "profiles" / f"{profile_name}.toml"
        profile = tomllib.loads(profile_path.read_text(encoding="utf-8"))
        evaluated = [evaluate_row(row, profile, events, args.top_k, relations) for row in rows if not row.get("error")]
        summary = summarize(evaluated, profile)
        summaries.append(summary)
        all_outputs[profile_name] = evaluated
        (out_dir / f"{profile_name}.jsonl").write_text(
            "\n".join(json.dumps(row, ensure_ascii=False) for row in evaluated) + "\n",
            encoding="utf-8",
        )

    comparison = {
        "schema_version": "qaq-ops-profile-replay-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_path": str(raw_path.relative_to(ROOT)),
        "raw_sha256": sha256(raw_path),
        "top_k": args.top_k,
        "timeline_path": str(timeline_path.relative_to(ROOT)),
        "timeline_events_sha256": sha256(timeline_path),
        "relations_path": str(relations_path.relative_to(ROOT)) if relations_path else None,
        "relations_sha256": sha256(relations_path) if relations_path else None,
        "profiles": summaries,
    }
    (out_dir / "profile-comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "profile-comparison.md").write_text(markdown(summaries), encoding="utf-8")
    print(json.dumps(comparison, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
