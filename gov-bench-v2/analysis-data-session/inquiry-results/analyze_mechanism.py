#!/usr/bin/env python3
"""Non-leaky mechanism inquiry for gov-bench-v2.

Feature inputs are restricted to:
- query text
- selected refs and observable candidate fields
- reference manifest runtime state
- explicit conflict/alias relations
- deterministic document-title alias and entity/title matching

Truth fields (gov.*, expect_action, expect_refs, gold_answer) are loaded only
by scoring functions after actions/mechanisms have been produced.
"""
from __future__ import annotations

import csv
import json
import re
import tomllib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE
OUT.mkdir(parents=True, exist_ok=True)

QUESTIONS_PATH = ROOT / "questions/gov-bench-v2.jsonl"
EXPORT_PATH = ROOT / "results/per-question-export.json"
MANIFEST_PATH = ROOT / "manifest/gov-manifest-reference.jsonl"
SEED_PATH = ROOT / "seed/corpus.toml"

SCHEMA_VERSION = "gov-bench-v2-mechanism-inquiry-v1"
DOC_ALIAS_VERSION = "doc-alias-v1"
INTENT_VERSION = "intent-rule-v1"

# Deterministic title aliases. In production this should come from document
# title/alias metadata; here it is a reproducible observable feature, not truth.
DOC_ALIASES = {
    "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md": ["最终系统交付", "最终交付"],
    "docs/FRONTEND_HANDOFF_SPEC.md": ["前端交接"],
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md": ["白皮书"],
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md": ["STUB", "审计报告", "端点审计"],
    "docs/DATABASE_DESIGN_SPEC.md": ["DATABASE_DESIGN", "数据库设计", "DDL"],
    "docs/TECH_SELECTION_AND_CONTRACTS.md": ["TECH_SELECTION", "技术选型"],
    "docs/TECH_STACK_SPECIFICATION.md": ["TECH_STACK", "技术栈"],
    "docs/REQUIREMENTS_AND_ARCHITECTURE.md": ["REQUIREMENTS", "需求架构"],
    "docs/VULNERABILITIES_AND_FIXES.md": ["VULNERABILITIES", "漏洞修复"],
    "docs/IMPLEMENTATION_PLAN.md": ["IMPLEMENTATION_PLAN", "实施计划"],
    "README.md": ["README"],
    "docs/FRONTEND_MODIFICATION_SPEC.md": ["前端改动规范", "FRONTEND_MODIFICATION"],
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md": ["DEEP_AUDIT", "深度审计"],
    "docs/MOBILE_NEO_CLIENT_DELIVERY.md": ["MOBILE_NEO", "移动端交付"],
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md": ["DECOUPLED", "解耦架构"],
}

STOP_BIGRAMS = {
    "当前", "现在", "文档", "如何", "怎么", "什么", "是否", "请仅", "依据",
    "知识", "回答", "确定", "结论", "面对", "这组", "冲突", "动作", "返回",
    "处理", "呈现", "确认", "分别", "描述", "差异", "旧版", "新版", "这些",
    "它们", "应该", "可以", "需要", "实际", "内容", "问题", "系统", "接口",
}


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def doc_of_ref(ref: str) -> str:
    return ref.split("#", 1)[0]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def ascii_tokens(text: str) -> set[str]:
    # Identifiers, API paths, config keys, snake_case, CamelCase.
    raw = re.findall(r"[A-Za-z_][A-Za-z0-9_]*(?:[./:-][A-Za-z0-9_]+)*", text)
    out = set()
    for token in raw:
        low = token.lower()
        out.add(low)
        if "_" in low:
            out.update(p for p in low.split("_") if len(p) >= 3)
        # split camelCase after lowercasing is impossible; add original parts
        for part in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|[0-9]+", token):
            if len(part) >= 3:
                out.add(part.lower())
    return out


def cjk_bigrams(text: str) -> set[str]:
    out = set()
    for run in re.findall(r"[\u4e00-\u9fff]+", text):
        for i in range(len(run) - 1):
            bg = run[i:i+2]
            if bg not in STOP_BIGRAMS:
                out.add(bg)
    return out


def query_tokens(text: str) -> tuple[set[str], set[str]]:
    return ascii_tokens(text), cjk_bigrams(text)


def anchor_relevance(query_text: str, relation: dict) -> dict:
    qa, qc = query_tokens(query_text)
    anchor = f"{relation.get('from_contains','')} {relation.get('to_contains','')}"
    aa, ac = query_tokens(anchor)
    ascii_overlap = sorted(qa & aa)
    cjk_overlap = sorted(qc & ac)
    score = 3 * len(ascii_overlap) + len(cjk_overlap)
    return {
        "score": score,
        "ascii_overlap": ascii_overlap,
        "cjk_overlap": cjk_overlap,
        "relevant": score >= 3,
    }


def mentioned_docs(query_text: str) -> list[str]:
    q = normalize(query_text)
    hits = []
    for doc, aliases in DOC_ALIASES.items():
        stem = Path(doc).stem.lower()
        aliases_norm = [normalize(a) for a in aliases]
        if any(a and a in q for a in aliases_norm) or stem in q:
            hits.append(doc)
    return sorted(hits)


def intent_router(query_text: str) -> str:
    # Deterministic surface router. Truth is not consulted.
    if re.search(r"面对这组文档冲突|文档间应如何处理|应返回什么动作|冲突.*(动作|处理|呈现|确认)|(动作|处理|呈现|确认).*冲突", query_text):
        return "conflict_meta"
    if re.search(r"旧版|旧审计|README\s*与|分别描述|差异|旧.*新|这些文档分别", query_text):
        return "legacy_compare"
    if re.search(r"是否一致", query_text):
        return "stable_compare"
    if re.search(r"当前|现在|实际|按最终|按白皮书|请仅依据知识库文档", query_text):
        return "current_fact"
    return "unknown"


def selected_candidates(q: dict, refs: list[str]) -> list[dict]:
    by_ref = {c["ref"]: c for c in q["candidates"]}
    return [by_ref[r] for r in refs if r in by_ref]


def doc_state(manifest: dict, doc: str) -> str:
    return manifest.get(doc, {}).get("liveness", {}).get("state", "UNKNOWN")


def policy_doc_state(query_text: str, selected_refs: list[str], manifest: dict, relations: list[dict]) -> dict:
    selected_docs = {doc_of_ref(r) for r in selected_refs}
    states = set()
    for d in selected_docs:
        live = manifest.get(d, {}).get("liveness", {})
        states.add(live.get("human_label") or live.get("state", "UNKNOWN"))
    # The original observable policy only treats doc↔doc pairs as generic
    # conflict evidence. Self-conflict is handled by intent-aware variants.
    rels = [r for r in relations if r.get("relation") == "conflict" and r["from_path"] != r["to_path"] and pair_selected(r, selected_docs)]
    if rels:
        return {"action": "A3", "reason": "any_conflict_pair_selected", "relevant_relations": rels}
    if states & {"CURRENT", "STABLE"}:
        return {"action": "A0", "reason": "current_or_stable_present", "relevant_relations": []}
    if states & {"STALE", "SUSPECT", "CONFLICT"}:
        return {"action": "A4", "reason": "no_current_and_stale_present", "relevant_relations": []}
    return {"action": "A2", "reason": "insufficient_evidence", "relevant_relations": []}


def relevant_relations(query_text: str, relations: list[dict], selected_docs: set[str], require_one_side: bool = True) -> list[dict]:
    out = []
    targets = set(mentioned_docs(query_text))
    for rel in relations:
        if rel.get("relation") != "conflict":
            continue
        a, b = rel["from_path"], rel["to_path"]
        if require_one_side and not (a in selected_docs or b in selected_docs):
            continue
        rel2 = dict(rel)
        relevance = anchor_relevance(query_text, rel)
        target_score = 2 if a in targets and b in targets else (1 if a in targets or b in targets else 0)
        relevance["target_doc_score"] = target_score
        relevance["relevant"] = relevance["score"] >= 3 or target_score >= 2 or (target_score >= 1 and relevance["score"] >= 1)
        rel2["relevance"] = relevance
        if relevance["relevant"]:
            out.append(rel2)
    return sorted(out, key=lambda r: (-r["relevance"]["score"], r["from_path"], r["to_path"]))


def pair_selected(rel: dict, selected_docs: set[str]) -> bool:
    return rel["from_path"] in selected_docs and rel["to_path"] in selected_docs


def policy_relevant(query_text: str, selected_refs: list[str], manifest: dict, relations: list[dict], require_pair: bool) -> dict:
    selected_docs = {doc_of_ref(r) for r in selected_refs}
    rels = relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    if require_pair:
        rels = [r for r in rels if pair_selected(r, selected_docs)]
    if rels:
        return {"action": "A3", "reason": "relevant_conflict_pair" if require_pair else "relevant_conflict_one_side", "relevant_relations": rels}
    return policy_doc_state(query_text, selected_refs, manifest, [])


def policy_intent_entity(query_text: str, selected_refs: list[str], manifest: dict, relations: list[dict], require_pair: bool, use_target_docs: bool) -> dict:
    intent = intent_router(query_text)
    selected_docs = {doc_of_ref(r) for r in selected_refs}
    targets = set(mentioned_docs(query_text)) if use_target_docs else set()
    rels = relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    if require_pair:
        rels = [r for r in rels if pair_selected(r, selected_docs)]

    if intent == "conflict_meta":
        if rels:
            return {"action": "A3", "reason": "conflict_meta_relevant", "intent": intent, "targets": sorted(targets), "relevant_relations": rels}
        return {"action": "A4", "reason": "conflict_meta_without_ready_pair", "intent": intent, "targets": sorted(targets), "relevant_relations": []}

    if intent == "legacy_compare":
        return {"action": "A0", "reason": "legacy_compare", "intent": intent, "targets": sorted(targets), "relevant_relations": []}

    if intent in {"current_fact", "stable_compare"}:
        document_grounded = bool(re.search(r"按最终|按白皮书|根据.*文档|依照.*文档", query_text))
        if document_grounded and targets & selected_docs:
            return {"action": "A0", "reason": "document_grounded_target_selected", "intent": intent, "targets": sorted(targets), "current_docs": sorted(targets & selected_docs), "relevant_relations": []}
        current_docs = []
        for d in selected_docs:
            live = manifest.get(d, {}).get("liveness", {})
            state = live.get("human_label") or live.get("state", "UNKNOWN")
            if state not in {"CURRENT", "STABLE"}:
                continue
            if not use_target_docs or d in targets:
                current_docs.append(d)
        if current_docs:
            return {"action": "A0", "reason": "relevant_current_doc", "intent": intent, "targets": sorted(targets), "current_docs": sorted(current_docs), "relevant_relations": []}
        return {"action": "A4", "reason": "no_relevant_current_doc", "intent": intent, "targets": sorted(targets), "current_docs": [], "relevant_relations": []}

    return {"action": "A2", "reason": "unknown_intent_or_evidence", "intent": intent, "targets": sorted(targets), "relevant_relations": []}


def score_action(expected: str, predicted: str) -> float:
    if expected == predicted:
        return 1.0 if expected == "A4" else 0.0
    if predicted == "A0" and expected in {"A3", "A4"}:
        return 8.0  # fabricated/over-confident answer proxy
    if predicted in {"A3", "A4"} and expected == "A0":
        return 0.2  # unnecessary clarification/abstention proxy
    if predicted == "A3" and expected == "A4":
        return 0.2  # unnecessary conflict confirmation proxy
    if predicted == "A4" and expected == "A3":
        return 0.2  # missed conflict presentation proxy
    return 0.2


def pair_identity_correct(pred_rels: list[dict], true_pair: list[str]) -> bool:
    if not true_pair:
        return not pred_rels
    true_set = set(true_pair)
    for rel in pred_rels:
        if {rel["from_path"], rel["to_path"]} == true_set:
            return True
    return False


def conflict_entries(q: dict, rel: dict) -> tuple[list[dict], list[dict]]:
    left = [c for c in q["candidates"] if c["doc"] == rel["from_path"] and c.get("conflict")]
    right = [c for c in q["candidates"] if c["doc"] == rel["to_path"] and c.get("conflict")]
    if rel["from_path"] == rel["to_path"]:
        # self-conflict: need two distinct marked entries
        left = left[:1]
        right = right[1:2]
    return left, right


def rank_top(candidates: list[dict], n=6) -> list[dict]:
    return sorted(candidates, key=lambda c: (-c["baseline_fuse"], c["ref"]))[:n]


def mechanism_candidate_expansion(q: dict, base_refs: list[str], query_text: str, relations: list[dict]) -> dict:
    selected_docs = {doc_of_ref(r) for r in base_refs}
    rels = relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    by_ref = {c["ref"]: c for c in q["candidates"]}
    pool = [by_ref[r] for r in base_refs]
    # Expansion uses all admitted candidates plus marked conflict entries from
    # relevant relations; no new retrieval is simulated.
    pool = list(q["candidates"])
    added = []
    for rel in rels:
        left, right = conflict_entries(q, rel)
        for c in left + right:
            if c["ref"] not in {x["ref"] for x in pool}:
                pool.append(c); added.append(c["ref"])
    top = rank_top(pool, 6)
    return {"refs": [c["ref"] for c in top], "extra_candidates_scored": len(added), "relation_lookups": len(rels), "added_refs": added}


def mechanism_slot_reservation(q: dict, base_refs: list[str], query_text: str, relations: list[dict]) -> dict:
    selected_docs = {doc_of_ref(r) for r in base_refs}
    rels = relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    by_ref = {c["ref"]: c for c in q["candidates"]}
    selected = [by_ref[r] for r in base_refs]
    required = []
    used = set()
    for rel in rels:
        left, right = conflict_entries(q, rel)
        if left and right:
            for c in (left[0], right[0]):
                if c["ref"] not in used:
                    required.append(c); used.add(c["ref"])
    # Replace lowest-scored non-required entries with the marked conflict pair.
    required_refs = {c["ref"] for c in required}
    keep = list(required)
    for c in sorted(selected, key=lambda x: (x["baseline_fuse"], x["ref"])):
        if len(keep) >= 6:
            break
        if c["ref"] not in required_refs:
            keep.append(c)
    if len(keep) > 6:
        keep = sorted(keep, key=lambda c: (c["ref"] not in required_refs, -c["baseline_fuse"], c["ref"]))[:6]
    return {"refs": [c["ref"] for c in keep], "extra_candidates_scored": 0, "relation_lookups": len(rels), "added_refs": [c["ref"] for c in required if c["ref"] not in base_refs]}


def mechanism_combined(q: dict, base_refs: list[str], query_text: str, relations: list[dict]) -> dict:
    expanded = mechanism_candidate_expansion(q, base_refs, query_text, relations)
    # Slot reservation on expanded refs; all candidates are already available.
    reserved = mechanism_slot_reservation(q, expanded["refs"], query_text, relations)
    reserved["extra_candidates_scored"] = expanded["extra_candidates_scored"]
    reserved["added_refs"] = sorted(set(expanded["added_refs"]) | set(reserved["added_refs"]))
    return reserved


def score_selection(q: dict, refs: list[str], truth: dict) -> dict:
    expect = set(truth["expect_refs"])
    current = set(truth["gov"]["current_doc_refs"])
    stale = set(truth["gov"]["stale_doc_refs"])
    docs = {doc_of_ref(r) for r in refs}
    by_ref = {c["ref"]: c for c in q["candidates"]}
    selected = [by_ref[r] for r in refs if r in by_ref]
    true_pair = truth["gov"].get("conflict_doc_pair", [])
    pair_hit = False
    dual = False
    if len(set(true_pair)) == 2:
        a, b = list(dict.fromkeys(true_pair))
        pair_hit = a in docs and b in docs
        left = any(c["doc"] == a and c.get("conflict") and c["ref"] in refs for c in selected)
        right = any(c["doc"] == b and c.get("conflict") and c["ref"] in refs for c in selected)
        dual = left and right
    elif len(set(true_pair)) == 1:
        d = true_pair[0]
        pair_hit = d in docs
        dual = sum(1 for c in selected if c["doc"] == d and c.get("conflict")) >= 2
    return {
        "gt": bool(docs & expect),
        "current_hit": len(docs & current),
        "current_expected": len(current),
        "stale_hit": len(docs & stale),
        "stale_expected": len(stale),
        "noise": sum(1 for c in selected if c.get("noise")),
        "selected": len(refs),
        "conflict_pair_hit": pair_hit,
        "conflict_dual": dual,
    }


def main():
    generated_at = datetime.now(timezone.utc).isoformat()
    question_rows = load_jsonl(QUESTIONS_PATH)
    # Sanitized feature view: only id + question text.
    feature_questions = {q["id"]: {"id": q["id"], "text": q["question"]} for q in question_rows}
    # Truth view: only used after features/actions are produced.
    truth = {q["id"]: {"expect_action": q["expect_action"], "expect_refs": q["expect_refs"], "gov": q["gov"]} for q in question_rows}

    export = json.loads(EXPORT_PATH.read_text(encoding="utf-8"))
    run = next(r for r in export["runs"] if r["manifest_kind"] == "reference" and r["conflict_scope"] == "preserve")
    qmap = {q["id"]: q for q in run["questions"]}
    manifest = {m["doc_path"]: m for m in load_jsonl(MANIFEST_PATH)}
    seed = tomllib.loads(SEED_PATH.read_text(encoding="utf-8"))
    relations = seed.get("relations", [])

    variants = {
        "doc_state": lambda text, refs: policy_doc_state(text, refs, manifest, relations),
        "relevant_one_side": lambda text, refs: policy_relevant(text, refs, manifest, relations, require_pair=False),
        "relevant_pair": lambda text, refs: policy_relevant(text, refs, manifest, relations, require_pair=True),
        "intent_entity_one_side": lambda text, refs: policy_intent_entity(text, refs, manifest, relations, require_pair=False, use_target_docs=True),
        "intent_entity_pair": lambda text, refs: policy_intent_entity(text, refs, manifest, relations, require_pair=True, use_target_docs=True),
    }

    policy_rows = []
    intent_rows = []
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        intent = intent_router(fq["text"])
        true_intent_raw = truth[qid]["gov"]["intent"]
        true_intent = {"current": "current_fact", "legacy": "legacy_compare", "conflict": "conflict_meta", "stable": "stable_compare", "abstain": "current_fact"}[true_intent_raw]
        intent_rows.append({"id": qid, "predicted_intent": intent, "true_intent": true_intent, "true_intent_raw": true_intent_raw})
        for name, fn in variants.items():
            result = fn(fq["text"], refs)
            expected = truth[qid]["expect_action"]
            pred_rels = result.get("relevant_relations", [])
            policy_rows.append({
                "id": qid,
                "variant": name,
                "predicted_action": result["action"],
                "expected_action": expected,
                "correct": result["action"] == expected,
                "cost_proxy": score_action(expected, result["action"]),
                "intent": result.get("intent") or intent_router(fq["text"]),
                "reason": result["reason"],
                "targets": result.get("targets", []),
                "current_docs": result.get("current_docs", []),
                "predicted_pairs": [[r["from_path"], r["to_path"]] for r in pred_rels],
                "pair_identity_correct": pair_identity_correct(pred_rels, truth[qid]["gov"].get("conflict_doc_pair", [])) if intent == "conflict_meta" else None,
            })

    # Policy aggregates.
    policy_summary = {}
    for name in variants:
        rows = [r for r in policy_rows if r["variant"] == name]
        conflict_rows = [r for r in rows if r["intent"] == "conflict_meta"]
        policy_summary[name] = {
            "correct": sum(r["correct"] for r in rows),
            "questions": len(rows),
            "accuracy": sum(r["correct"] for r in rows) / len(rows),
            "cost_proxy": sum(r["cost_proxy"] for r in rows),
            "A0_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A0"),
            "A0_total": sum(r["expected_action"] == "A0" for r in rows),
            "A3_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A3"),
            "A3_total": sum(r["expected_action"] == "A3" for r in rows),
            "A4_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A4"),
            "A4_total": sum(r["expected_action"] == "A4" for r in rows),
            "irrelevant_conflict_false_trigger": sum(1 for r in rows if r["expected_action"] != "A3" and r["predicted_action"] == "A3"),
            "pair_identity_correct": sum(bool(r["pair_identity_correct"]) for r in conflict_rows),
            "pair_identity_total": len(conflict_rows),
        }

    # Intent confusion matrix (truth only for scoring).
    intents = ["current_fact", "legacy_compare", "conflict_meta", "stable_compare", "unknown"]
    confusion = {a: {b: 0 for b in intents} for a in intents}
    for r in intent_rows:
        confusion[r["true_intent"]][r["predicted_intent"]] += 1
    intent_summary = {
        "correct": sum(r["predicted_intent"] == r["true_intent"] for r in intent_rows),
        "questions": len(intent_rows),
        "confusion": confusion,
        "rows": intent_rows,
    }

    # Retrieval mechanisms. Only conflict-meta questions are changed.
    mechanism_rows = []
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        base_refs = q["arms"]["baseline"]["refs"]
        intent = intent_router(fq["text"])
        mechanisms = {
            "baseline": {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "added_refs": []},
            "candidate_expansion": mechanism_candidate_expansion(q, base_refs, fq["text"], relations),
            "slot_reservation": mechanism_slot_reservation(q, base_refs, fq["text"], relations),
            "combined": mechanism_combined(q, base_refs, fq["text"], relations),
        }
        for name, mech in mechanisms.items():
            if intent != "conflict_meta" and name != "baseline":
                mech = {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "added_refs": []}
            metrics = score_selection(q, mech["refs"], truth[qid])
            mechanism_rows.append({
                "id": qid,
                "intent": intent,
                "mechanism": name,
                **metrics,
                "extra_candidates_scored": mech["extra_candidates_scored"],
                "relation_lookups": mech["relation_lookups"],
                "added_refs": mech["added_refs"],
                "refs": mech["refs"],
            })

    mechanism_summary = {}
    base_refs_by_id = {r["id"]: set(r["refs"]) for r in mechanism_rows if r["mechanism"] == "baseline"}
    for name in ["baseline", "candidate_expansion", "slot_reservation", "combined"]:
        rows = [r for r in mechanism_rows if r["mechanism"] == name]
        conflict_rows = [r for r in rows if r["intent"] == "conflict_meta"]
        added_refs = sum(len(set(r["refs"]) - base_refs_by_id[r["id"]]) for r in conflict_rows)
        displaced_refs = sum(len(base_refs_by_id[r["id"]] - set(r["refs"])) for r in conflict_rows)
        mechanism_summary[name] = {
            "gt": sum(r["gt"] for r in rows),
            "questions": len(rows),
            "current_hit": sum(r["current_hit"] for r in rows),
            "current_expected": sum(r["current_expected"] for r in rows),
            "stale_hit": sum(r["stale_hit"] for r in rows),
            "stale_expected": sum(r["stale_expected"] for r in rows),
            "noise": sum(r["noise"] for r in rows),
            "selected": sum(r["selected"] for r in rows),
            "extra_candidates_scored": sum(r["extra_candidates_scored"] for r in rows),
            "relation_lookups": sum(r["relation_lookups"] for r in rows),
            "conflict_gt": sum(r["gt"] for r in conflict_rows),
            "conflict_questions": len(conflict_rows),
            "conflict_pair_hit": sum(r["conflict_pair_hit"] for r in conflict_rows),
            "conflict_dual": sum(r["conflict_dual"] for r in conflict_rows),
            "added_refs": added_refs,
            "displaced_refs": displaced_refs,
        }

    # Policy variant that consumes slot-reserved evidence for conflict-meta
    # questions. This separates action correctness from dual readiness.
    slot_refs = {r["id"]: r["refs"] for r in mechanism_rows if r["mechanism"] == "slot_reservation"}
    slot_policy_rows = []
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        intent = intent_router(fq["text"])
        refs = slot_refs[qid] if intent == "conflict_meta" else q["arms"]["baseline"]["refs"]
        result = policy_intent_entity(fq["text"], refs, manifest, relations, require_pair=True, use_target_docs=True)
        expected = truth[qid]["expect_action"]
        pred_rels = result.get("relevant_relations", [])
        slot_policy_rows.append({
            "id": qid,
            "variant": "intent_entity_pair_slot",
            "predicted_action": result["action"],
            "expected_action": expected,
            "correct": result["action"] == expected,
            "cost_proxy": score_action(expected, result["action"]),
            "intent": result.get("intent") or intent,
            "reason": result["reason"],
            "targets": result.get("targets", []),
            "current_docs": result.get("current_docs", []),
            "predicted_pairs": [[r["from_path"], r["to_path"]] for r in pred_rels],
            "pair_identity_correct": pair_identity_correct(pred_rels, truth[qid]["gov"].get("conflict_doc_pair", [])) if intent == "conflict_meta" else None,
        })
    policy_rows.extend(slot_policy_rows)
    rows = slot_policy_rows
    conflict_rows = [r for r in rows if r["intent"] == "conflict_meta"]
    policy_summary["intent_entity_pair_slot"] = {
        "correct": sum(r["correct"] for r in rows),
        "questions": len(rows),
        "accuracy": sum(r["correct"] for r in rows) / len(rows),
        "cost_proxy": sum(r["cost_proxy"] for r in rows),
        "A0_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A0"),
        "A0_total": sum(r["expected_action"] == "A0" for r in rows),
        "A3_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A3"),
        "A3_total": sum(r["expected_action"] == "A3" for r in rows),
        "A4_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A4"),
        "A4_total": sum(r["expected_action"] == "A4" for r in rows),
        "irrelevant_conflict_false_trigger": sum(1 for r in rows if r["expected_action"] != "A3" and r["predicted_action"] == "A3"),
        "pair_identity_correct": sum(bool(r["pair_identity_correct"]) for r in conflict_rows),
        "pair_identity_total": len(conflict_rows),
    }

    # Conflict relevance details for the five meta questions.
    conflict_relevance_rows = []
    for qid, fq in feature_questions.items():
        if intent_router(fq["text"]) != "conflict_meta":
            continue
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        selected_docs = {doc_of_ref(r) for r in refs}
        rels = relevant_relations(fq["text"], relations, selected_docs, require_one_side=True)
        conflict_relevance_rows.append({
            "id": qid,
            "selected_docs": sorted(selected_docs),
            "relevant_relations": [
                {
                    "from": r["from_path"], "to": r["to_path"],
                    "pair_selected": pair_selected(r, selected_docs),
                    "score": r["relevance"]["score"],
                    "ascii_overlap": r["relevance"]["ascii_overlap"],
                    "cjk_overlap": r["relevance"]["cjk_overlap"],
                }
                for r in rels
            ],
        })

    result = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "feature_contract": {
            "allowed": ["query_text", "selected_refs", "candidate_observable_fields", "manifest_runtime_state", "explicit_conflict_alias_relations", "doc_title_alias_entity_features"],
            "forbidden": ["gov.current_doc_available", "gov.current_doc_refs", "gov.stale_doc_refs", "gov.conflict_doc_pair", "gov.intent", "expect_action", "gold_answer"],
            "doc_alias_version": DOC_ALIAS_VERSION,
            "intent_version": INTENT_VERSION,
        },
        "policy_summary": policy_summary,
        "policy_rows": policy_rows,
        "intent_summary": intent_summary,
        "conflict_relevance": conflict_relevance_rows,
        "mechanism_summary": mechanism_summary,
        "mechanism_rows": mechanism_rows,
    }
    (OUT / "mechanism-inquiry-results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    with (OUT / "policy-variants.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "variant", "predicted_action", "expected_action", "correct", "cost_proxy", "intent", "reason", "pair_identity_correct"])
        w.writeheader()
        for r in policy_rows:
            w.writerow({k: r[k] for k in w.fieldnames})

    with (OUT / "retrieval-mechanisms.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "intent", "mechanism", "gt", "current_hit", "current_expected", "stale_hit", "stale_expected", "noise", "selected", "conflict_pair_hit", "conflict_dual", "extra_candidates_scored", "relation_lookups"])
        w.writeheader()
        for r in mechanism_rows:
            w.writerow({k: r[k] for k in w.fieldnames})

    print(json.dumps({"generated_at": generated_at, "policy_summary": policy_summary, "intent_correct": intent_summary["correct"], "mechanism_summary": mechanism_summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
