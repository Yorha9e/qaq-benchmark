#!/usr/bin/env python3
"""Heuristic relation extraction for product-ops timeline events."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "config" / "timeline-events.auto.jsonl"
GROUND_TRUTH = ROOT / "config" / "relation-ground-truth.jsonl"
AUTO_OUT = ROOT / "config" / "relations.auto.jsonl"
EVAL_OUT = ROOT / "results" / "relation-extraction-eval.json"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def relation_key(relation: dict[str, Any]):
    return relation.get("relation_type"), relation.get("from_ref"), relation.get("to_ref")


def add_relation(
    output: list[dict[str, Any]],
    seen: set,
    relation_type: str,
    source: dict[str, Any],
    target: dict[str, Any],
    evidence: str,
) -> None:
    key = (relation_type, source["source_ref"], target["source_ref"])
    if key in seen:
        return
    seen.add(key)
    output.append({
        "relation_id": f"auto-rel-{len(output) + 1:03d}",
        "relation_type": relation_type,
        "from_ref": source["source_ref"],
        "to_ref": target["source_ref"],
        "project_id": source.get("project_id"),
        "topic_key": source.get("topic_key"),
        "evidence": evidence,
    })


def canonical_target(formal: list[dict[str, Any]], source: dict[str, Any]) -> dict[str, Any] | None:
    candidates = [item for item in formal if item.get("sequence", 0) < source.get("sequence", 0)]
    if not candidates:
        candidates = formal
    if not candidates:
        return None
    structured = [item for item in candidates if ".structured" in item.get("source_ref", "")]
    return (structured or candidates)[-1]


def extract(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped = defaultdict(list)
    for event in events:
        grouped[(event.get("project_id"), event.get("topic_key"))].append(event)
    for items in grouped.values():
        items.sort(key=lambda item: item.get("sequence", 0))

    output: list[dict[str, Any]] = []
    seen = set()
    global_by_topic = defaultdict(list)
    for event in events:
        if event.get("project_id") == "global" and event.get("status") == "effective":
            global_by_topic[event.get("topic_key")].append(event)

    for (project, topic), items in grouped.items():
        formal = [item for item in items if item.get("event_type") == "rule_effective" and item.get("status") == "effective"]
        for source in items:
            status = source.get("status")
            value = source.get("value", "")
            if status == "proposed" and source.get("event_type") == "meeting_decision":
                target = canonical_target(formal, source)
                if target:
                    if any(token in value for token in ["尚待", "未明确替代"]):
                        add_relation(output, seen, "conflicts_with", source, target, "pending口径 explicitly does not replace the current rule")
                    else:
                        add_relation(output, seen, "proposes_change", source, target, "proposed or pending change to an existing rule")
            elif status == "conflicted":
                candidates = [
                    item for item in items
                    if item is not source
                    and item.get("sequence", 0) < source.get("sequence", 0)
                    and item.get("status") in {"effective", "proposed", "conflicted"}
                ]
                for target in candidates:
                    add_relation(output, seen, "conflicts_with", source, target, "explicit unresolved conflict or request to choose between口径")
            elif status == "confirmed" and source.get("event_type") == "meeting_decision":
                target = canonical_target(formal, source)
                if target:
                    relation_type = "duplicate" if any(token in value for token in ["重申", "复述", "以正式规则文档为准"]) else "confirms"
                    add_relation(output, seen, relation_type, source, target, "meeting restates or confirms a formal rule")

        for source in items:
            value = source.get("value", "")
            if source.get("project_id") != "global" and source.get("event_type") == "rule_effective" and any(token in value for token in ["覆盖", "例外"]):
                for target in global_by_topic.get(topic, []):
                    add_relation(output, seen, "overrides", source, target, "project exception explicitly overrides global rule")

    return output


def evaluate(ground_truth: list[dict[str, Any]], auto: list[dict[str, Any]]) -> dict[str, Any]:
    gt_map = {relation_key(item): item for item in ground_truth}
    auto_map = {relation_key(item): item for item in auto}
    matched = set(gt_map) & set(auto_map)
    types = sorted({item["relation_type"] for item in ground_truth} | {item["relation_type"] for item in auto})
    by_type = {}
    for relation_type in types:
        gt_keys = {key for key in gt_map if key[0] == relation_type}
        auto_keys = {key for key in auto_map if key[0] == relation_type}
        type_matched = gt_keys & auto_keys
        by_type[relation_type] = {
            "ground_truth": len(gt_keys),
            "auto": len(auto_keys),
            "matched": len(type_matched),
            "recall": len(type_matched) / len(gt_keys) if gt_keys else None,
            "auto_match_ratio": len(type_matched) / len(auto_keys) if auto_keys else None,
        }
    return {
        "ground_truth_relations": len(ground_truth),
        "auto_relations": len(auto),
        "matched_relations": len(matched),
        "overall_recall": len(matched) / len(ground_truth) if ground_truth else None,
        "overall_auto_match_ratio": len(matched) / len(auto) if auto else None,
        "by_type": by_type,
        "unmatched_ground_truth": [gt_map[key] for key in sorted(set(gt_map) - set(auto_map))],
        "unmatched_auto": [auto_map[key] for key in sorted(set(auto_map) - set(gt_map))],
    }


def main() -> None:
    events = load_jsonl(EVENTS)
    auto = extract(events)
    AUTO_OUT.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in auto) + "\n", encoding="utf-8")
    evaluation = evaluate(load_jsonl(GROUND_TRUTH), auto)
    EVAL_OUT.parent.mkdir(parents=True, exist_ok=True)
    EVAL_OUT.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in evaluation.items() if not key.startswith("unmatched_")}, ensure_ascii=False, indent=2))
    print(f"auto_relations={AUTO_OUT}")
    print(f"evaluation={EVAL_OUT}")


if __name__ == "__main__":
    main()
