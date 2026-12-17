#!/usr/bin/env python3
"""Lightweight timeline extractor for the product-ops benchmark.

This is deliberately heuristic. It parses structured rules, project plans and
meeting notes into candidate timeline events, then compares them with the
curated timeline. It is not a production extractor.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
ALIASES = json.loads((ROOT / "config" / "topic-aliases.json").read_text(encoding="utf-8"))
CURATED = ROOT / "config" / "timeline-events.jsonl"
AUTO_OUT = ROOT / "config" / "timeline-events.auto.jsonl"
EVAL_OUT = ROOT / "results" / "timeline-extraction-eval.json"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def infer_topics(text: str) -> list[str]:
    topics = []
    for alias, topic in ALIASES.items():
        if alias in text and topic not in topics:
            topics.append(topic)
    keyword_map = [
        ("归因", "attribution_window"),
        ("预算", "monthly_budget"),
        ("素材审核", "material_review"),
        ("人群包", "audience_update"),
        ("日报", "daily_report"),
        ("深夜", "night_bidding"),
        ("换证", "license_renewal"),
        ("品牌搜索指数", "brand_search_index"),
    ]
    for keyword, topic in keyword_map:
        if keyword in text and topic not in topics:
            topics.append(topic)
    if "万元" in text and "口径" in text and "monthly_budget" not in topics:
        topics.append("monthly_budget")
    return topics


def meeting_status(text: str) -> str | None:
    if any(token in text for token in ["请项目负责人尽快明确", "两个口径差异", "冲突"]):
        return "conflicted"
    if any(token in text for token in ["尚待", "未明确替代", "提出", "建议", "设想", "列入", "待定", "暂不调整", "下期试点"]):
        return "proposed"
    if any(token in text for token in ["维持", "确认", "同意", "以正式规则文档为准", "运转正常", "稳定在"]):
        return "confirmed"
    return None


def plan_status(text: str) -> str | None:
    if "经部门批准" in text:
        return "confirmed"
    if any(token in text for token in ["生效", "覆盖部门通用"]):
        return "effective"
    if any(token in text for token in ["预算上限", "资质过期", "品牌搜索指数"]):
        return "effective"
    return None


def parse_structured() -> list[dict[str, Any]]:
    events = []
    for path in sorted(CORPUS.glob("proj-*/*.structured")):
        project = path.parent.name
        rel = path.relative_to(CORPUS).as_posix()
        index = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            parts = [part.strip() for part in stripped.split("|")]
            if len(parts) < 4:
                index += 1
                continue
            key, value, effective_at, status = parts[:4]
            topic = ALIASES.get(key)
            if not topic:
                index += 1
                continue
            canonical_status = "effective" if status == "active" else status
            events.append({
                "project_id": project,
                "topic_key": topic,
                "event_type": "rule_effective",
                "status": canonical_status,
                "source_ref": f"{rel}#~{index}",
                "doc_path": rel,
                "occurred_at": None,
                "effective_at": effective_at or None,
                "value": value,
            })
            index += 1
    return events


def parse_global_policy() -> list[dict[str, Any]]:
    path = CORPUS / "global" / "global-policy.md"
    rel = path.relative_to(CORPUS).as_posix()
    section = ""
    section_index = -1
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("##"):
            section = stripped.lstrip("#").strip()
            section_index += 1
            continue
        if not stripped or section_index < 0:
            continue
        topics = infer_topics(stripped)
        for topic in topics:
            events.append({
                "project_id": "global",
                "topic_key": topic,
                "event_type": "rule_effective",
                "status": "effective",
                "source_ref": f"{rel}#{section}~{section_index}",
                "doc_path": rel,
                "occurred_at": None,
                "effective_at": None,
                "value": stripped,
            })
    return events


def parse_plans() -> list[dict[str, Any]]:
    events = []
    for path in sorted(CORPUS.glob("proj-*/*plan.md")):
        project = path.parent.name
        rel = path.relative_to(CORPUS).as_posix()
        section = ""
        section_index = -1
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("##"):
                section = stripped.lstrip("#").strip()
                section_index += 1
                continue
            if not stripped or section_index < 0:
                continue
            status = plan_status(stripped)
            topics = infer_topics(stripped)
            if status:
                for topic in topics:
                    events.append({
                        "project_id": project,
                        "topic_key": topic,
                        "event_type": "rule_effective",
                        "status": status,
                        "source_ref": f"{rel}#{section}~{section_index}",
                        "doc_path": rel,
                        "occurred_at": None,
                        "effective_at": None,
                        "value": stripped,
                    })
    return events


def parse_meetings() -> list[dict[str, Any]]:
    events = []
    for path in sorted(CORPUS.glob("*/*meeting.txt")):
        project = path.parent.name
        rel = path.relative_to(CORPUS).as_posix()
        current_date = None
        index = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            date_match = re.search(r"(20\d{2}-\d{2}-\d{2})", stripped)
            if date_match:
                current_date = date_match.group(1)
            status = meeting_status(stripped)
            topics = infer_topics(stripped)
            if status:
                for topic in topics:
                    events.append({
                        "project_id": project,
                        "topic_key": topic,
                        "event_type": "meeting_decision",
                        "status": status,
                        "source_ref": f"{rel}#~{index}",
                        "doc_path": rel,
                        "occurred_at": current_date,
                        "effective_at": None,
                        "value": stripped,
                    })
            index += 1
    return events


def finalize(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped = defaultdict(list)
    for event in events:
        grouped[(event["project_id"], event["topic_key"])].append(event)
    output = []
    for (project, topic), items in grouped.items():
        for sequence, event in enumerate(items, start=1):
            output.append({
                "event_id": f"auto-{project}-{topic}-{sequence}",
                "project_id": project,
                "topic_key": topic,
                "event_type": event["event_type"],
                "sequence": sequence,
                "status": event["status"],
                "source_ref": event["source_ref"],
                "doc_path": event["doc_path"],
                "occurred_at": event["occurred_at"],
                "effective_at": event["effective_at"],
                "supersedes": [],
                "conflicts": [],
                "value": event["value"],
            })
    return output


def event_key(event: dict[str, Any]):
    return event.get("source_ref"), event.get("topic_key")


def evaluate(curated: list[dict[str, Any]], auto: list[dict[str, Any]]) -> dict[str, Any]:
    curated_map = {event_key(event): event for event in curated}
    auto_map = {event_key(event): event for event in auto}
    matched_keys = set(curated_map) & set(auto_map)
    status_matches = sum(1 for key in matched_keys if curated_map[key]["status"] == auto_map[key]["status"])
    return {
        "curated_events": len(curated),
        "auto_events": len(auto),
        "matched_events": len(matched_keys),
        "curated_event_recall": len(matched_keys) / len(curated) if curated else None,
        "auto_event_curated_match_ratio": len(matched_keys) / len(auto) if auto else None,
        "matched_status_accuracy": status_matches / len(matched_keys) if matched_keys else None,
        "unmatched_curated": [curated_map[key] for key in sorted(set(curated_map) - set(auto_map))],
        "unmatched_auto": [auto_map[key] for key in sorted(set(auto_map) - set(curated_map))],
    }


def main() -> None:
    events = finalize(parse_structured() + parse_global_policy() + parse_plans() + parse_meetings())
    AUTO_OUT.write_text("\n".join(json.dumps(event, ensure_ascii=False) for event in events) + "\n", encoding="utf-8")
    curated = load_jsonl(CURATED)
    evaluation = evaluate(curated, events)
    EVAL_OUT.parent.mkdir(parents=True, exist_ok=True)
    EVAL_OUT.write_text(json.dumps(evaluation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in evaluation.items() if not key.startswith("unmatched_")}, ensure_ascii=False, indent=2))
    print(f"auto_events={AUTO_OUT}")
    print(f"evaluation={EVAL_OUT}")


if __name__ == "__main__":
    main()
