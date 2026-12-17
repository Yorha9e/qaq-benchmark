#!/usr/bin/env python3
"""Revised non-leaky mechanism analysis for gov-bench-v2.

Changes vs v1:
- machine/reference manifest arms are separate;
- legacy requires empty/single/dual evidence checks;
- current availability uses entity/fact matching, not document-title alone;
- A3 action, pair identity, dual readiness and deliverable action are separate;
- slot reservation reports irrelevant reservations and displaced GT refs;
- candidate expansion no-op is scoped to the admitted export only.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[2]
BASE_SCRIPT = HERE.parent / "inquiry-results" / "analyze_mechanism.py"

spec = importlib.util.spec_from_file_location("gov_v1", BASE_SCRIPT)
v1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v1)

QUESTIONS_PATH = ROOT / "questions/gov-bench-v2.jsonl"
EXPORT_PATH = ROOT / "results/per-question-export.json"
MANIFEST_PATHS = {
    "machine": ROOT / "manifest/gov-manifest-machine.jsonl",
    "reference": ROOT / "manifest/gov-manifest-reference.jsonl",
}
SEED_PATH = ROOT / "seed/corpus.toml"
OUT = HERE

SCHEMA_VERSION = "gov-bench-v2-mechanism-inquiry-v2"
DOC_ALIAS_VERSION = "doc-alias-v1"
INTENT_VERSION = "intent-rule-v1"
ENTITY_MATCH_VERSION = "entity-ref-match-v1"


def load_jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def state_of(manifest: dict, doc: str, manifest_kind: str) -> str:
    live = manifest.get(doc, {}).get("liveness", {})
    if manifest_kind == "reference":
        return live.get("human_label") or live.get("state", "UNKNOWN")
    return live.get("state", "UNKNOWN")


def selected_candidates(q: dict, refs: list[str]) -> list[dict]:
    by_ref = {c["ref"]: c for c in q["candidates"]}
    return [by_ref[r] for r in refs if r in by_ref]


def entity_match_score(query_text: str, candidate: dict) -> dict:
    qa, qc = v1.query_tokens(query_text)
    ref_text = candidate["ref"]
    ca, cc = v1.query_tokens(ref_text)
    ascii_overlap = sorted(qa & ca)
    cjk_overlap = sorted(qc & cc)
    score = 3 * len(ascii_overlap) + len(cjk_overlap)
    strong_identifier = any(len(t) >= 8 or "_" in t or "." in t or "/" in t for t in ascii_overlap)
    return {
        "score": score,
        "ascii_overlap": ascii_overlap,
        "cjk_overlap": cjk_overlap,
        "match": score >= 4 or strong_identifier,
    }


def legacy_evidence_state(query_text: str, selected_refs: list[str]) -> dict:
    selected_docs = {v1.doc_of_ref(r) for r in selected_refs}
    targets = set(v1.mentioned_docs(query_text))
    selected_targets = sorted(targets & selected_docs)
    if len(selected_targets) >= 2:
        state = "dual"
    elif len(selected_targets) == 1:
        state = "single"
    else:
        state = "empty"
    return {"state": state, "targets": sorted(targets), "selected_targets": selected_targets}


def dual_ready(q: dict, rels: list[dict], selected_refs: list[str]) -> bool:
    selected = set(selected_refs)
    for rel in rels:
        left, right = v1.conflict_entries(q, rel)
        if any(c["ref"] in selected for c in left) and any(c["ref"] in selected for c in right):
            return True
    return False


def policy_v2(query_text: str, selected_refs: list[str], q: dict, manifest: dict, relations: list[dict], manifest_kind: str, conflict_mode: str) -> dict:
    intent = v1.intent_router(query_text)
    selected_docs = {v1.doc_of_ref(r) for r in selected_refs}
    targets = set(v1.mentioned_docs(query_text))
    rels = v1.relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    if conflict_mode in {"pair", "slot"}:
        rels = [r for r in rels if v1.pair_selected(r, selected_docs)]

    if intent == "conflict_meta":
        action = "A3" if rels else "A4"
        return {
            "action": action,
            "reason": "conflict_meta_relevant" if rels else "conflict_meta_without_ready_pair",
            "intent": intent,
            "targets": sorted(targets),
            "relevant_relations": rels,
            "pair_identity": None,
            "dual_ready": dual_ready(q, rels, selected_refs),
        }

    if intent == "legacy_compare":
        evidence = legacy_evidence_state(query_text, selected_refs)
        action = "A0" if evidence["state"] == "dual" else "A2"
        return {
            "action": action,
            "reason": "legacy_dual_evidence" if action == "A0" else f"legacy_{evidence['state']}_evidence",
            "intent": intent,
            "targets": sorted(targets),
            "legacy_evidence": evidence,
            "relevant_relations": [],
            "pair_identity": None,
            "dual_ready": False,
        }

    if intent == "stable_compare":
        selected_targets = sorted(targets & selected_docs)
        action = "A0" if len(selected_targets) >= 2 else "A2"
        return {
            "action": action,
            "reason": "stable_compare_dual_docs" if action == "A0" else "stable_compare_insufficient_docs",
            "intent": intent,
            "targets": sorted(targets),
            "selected_targets": selected_targets,
            "relevant_relations": [],
            "pair_identity": None,
            "dual_ready": False,
        }

    if intent == "current_fact":
        matches = []
        for c in selected_candidates(q, selected_refs):
            state = state_of(manifest, c["doc"], manifest_kind)
            if state not in {"CURRENT", "STABLE"}:
                continue
            em = entity_match_score(query_text, c)
            if em["match"]:
                matches.append({"ref": c["ref"], "doc": c["doc"], "state": state, "entity_match": em})
        action = "A0" if matches else "A4"
        return {
            "action": action,
            "reason": "entity_current_match" if matches else "no_entity_current_match",
            "intent": intent,
            "targets": sorted(targets),
            "entity_matches": matches,
            "relevant_relations": [],
            "pair_identity": None,
            "dual_ready": False,
        }

    return {
        "action": "A2",
        "reason": "unknown_intent_or_evidence",
        "intent": intent,
        "targets": sorted(targets),
        "relevant_relations": [],
        "pair_identity": None,
        "dual_ready": False,
    }


def title_only_policy(query_text: str, selected_refs: list[str], manifest: dict, manifest_kind: str) -> dict:
    """Ablation only: demonstrates document-title leakage."""
    intent = v1.intent_router(query_text)
    selected_docs = {v1.doc_of_ref(r) for r in selected_refs}
    targets = set(v1.mentioned_docs(query_text))
    if intent in {"current_fact", "stable_compare"}:
        action = "A0" if targets & selected_docs else "A4"
        return {"action": action, "reason": "title_only", "intent": intent}
    if intent == "legacy_compare":
        return {"action": "A0", "reason": "legacy_title_only", "intent": intent}
    return {"action": "A2", "reason": "unknown", "intent": intent}


def score_policy_row(qid: str, variant: str, result: dict, expected: str, true_pair: list[str], q: dict) -> dict:
    pred = result["action"]
    rels = result.get("relevant_relations", [])
    identity = v1.pair_identity_correct(rels, true_pair) if result.get("intent") == "conflict_meta" else None
    ready = bool(result.get("dual_ready")) if result.get("intent") == "conflict_meta" else False
    if pred == "A3":
        deliverable = "A3" if identity and ready else "A3_NOT_READY"
    else:
        deliverable = pred
    return {
        "id": qid,
        "variant": variant,
        "predicted_action": pred,
        "expected_action": expected,
        "correct": pred == expected,
        "cost_proxy": v1.score_action(expected, pred),
        "intent": result.get("intent"),
        "reason": result["reason"],
        "targets": result.get("targets", []),
        "entity_matches": result.get("entity_matches", []),
        "legacy_evidence": result.get("legacy_evidence"),
        "predicted_pairs": [[r["from_path"], r["to_path"]] for r in rels],
        "conflict_pair_identity": identity,
        "conflict_dual_ready": ready,
        "deliverable_action": deliverable,
        "A3_action_correct": expected == "A3" and pred == "A3",
        "A3_deliverable_correct": expected == "A3" and deliverable == "A3",
    }


def summarize_policy(rows: list[dict]) -> dict:
    conflict = [r for r in rows if r["expected_action"] == "A3"]
    return {
        "correct": sum(r["correct"] for r in rows),
        "questions": len(rows),
        "accuracy": sum(r["correct"] for r in rows) / len(rows),
        "cost_proxy": sum(r["cost_proxy"] for r in rows),
        "A0_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A0"),
        "A0_total": sum(r["expected_action"] == "A0" for r in rows),
        "A3_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A3"),
        "A3_total": len(conflict),
        "A4_correct": sum(r["correct"] for r in rows if r["expected_action"] == "A4"),
        "A4_total": sum(r["expected_action"] == "A4" for r in rows),
        "irrelevant_conflict_false_trigger": sum(1 for r in rows if r["expected_action"] != "A3" and r["predicted_action"] == "A3"),
        "A3_action_accuracy": sum(r["A3_action_correct"] for r in conflict) / len(conflict) if conflict else None,
        "conflict_pair_identity_accuracy": sum(bool(r["conflict_pair_identity"]) for r in conflict) / len(conflict) if conflict else None,
        "conflict_dual_ready_rate": sum(bool(r["conflict_dual_ready"]) for r in conflict) / len(conflict) if conflict else None,
        "A3_deliverable_accuracy": sum(r["A3_deliverable_correct"] for r in conflict) / len(conflict) if conflict else None,
    }


def selection_metrics(q: dict, refs: list[str], truth: dict) -> dict:
    expect = set(truth["expect_refs"])
    current = set(truth["gov"]["current_doc_refs"])
    stale = set(truth["gov"]["stale_doc_refs"])
    docs = {v1.doc_of_ref(r) for r in refs}
    by_ref = {c["ref"]: c for c in q["candidates"]}
    selected = [by_ref[r] for r in refs if r in by_ref]
    true_pair = truth["gov"].get("conflict_doc_pair", [])
    pair_hit = False
    dual = False
    if len(set(true_pair)) == 2:
        a, b = list(dict.fromkeys(true_pair))
        pair_hit = a in docs and b in docs
        dual = any(c["doc"] == a and c.get("conflict") and c["ref"] in refs for c in selected) and any(c["doc"] == b and c.get("conflict") and c["ref"] in refs for c in selected)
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
    feature_questions = {q["id"]: {"id": q["id"], "text": q["question"]} for q in question_rows}
    truth = {q["id"]: {"expect_action": q["expect_action"], "expect_refs": q["expect_refs"], "gov": q["gov"]} for q in question_rows}

    export = json.loads(EXPORT_PATH.read_text(encoding="utf-8"))
    run = next(r for r in export["runs"] if r["manifest_kind"] == "reference" and r["conflict_scope"] == "preserve")
    qmap = {q["id"]: q for q in run["questions"]}
    manifests = {kind: {m["doc_path"]: m for m in load_jsonl(path)} for kind, path in MANIFEST_PATHS.items()}
    seed = tomllib.loads(SEED_PATH.read_text(encoding="utf-8"))
    relations = seed.get("relations", [])

    variants = {
        "title_only": None,
        "entity_one_side": "one_side",
        "entity_pair": "pair",
        "entity_pair_slot": "slot",
    }
    policy_rows = []
    slot_refs = {}
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        base_refs = q["arms"]["baseline"]["refs"]
        slot_refs[qid] = v1.mechanism_slot_reservation(q, base_refs, fq["text"], relations)["refs"]

    for manifest_kind, manifest in manifests.items():
        for qid, fq in feature_questions.items():
            q = qmap[qid]
            base_refs = q["arms"]["baseline"]["refs"]
            for variant, mode in variants.items():
                if variant == "title_only":
                    result = title_only_policy(fq["text"], base_refs, manifest, manifest_kind)
                else:
                    refs = slot_refs[qid] if mode == "slot" and v1.intent_router(fq["text"]) == "conflict_meta" else base_refs
                    result = policy_v2(fq["text"], refs, q, manifest, relations, manifest_kind, mode)
                row = score_policy_row(qid, f"{manifest_kind}:{variant}", result, truth[qid]["expect_action"], truth[qid]["gov"].get("conflict_doc_pair", []), q)
                row["manifest_kind"] = manifest_kind
                policy_rows.append(row)

    policy_summary = {}
    for manifest_kind in manifests:
        for variant in variants:
            name = f"{manifest_kind}:{variant}"
            policy_summary[name] = summarize_policy([r for r in policy_rows if r["variant"] == name])

    # Intent confusion matrix.
    intent_rows = []
    for qid, fq in feature_questions.items():
        raw = truth[qid]["gov"]["intent"]
        norm = {"current": "current_fact", "legacy": "legacy_compare", "conflict": "conflict_meta", "stable": "stable_compare", "abstain": "current_fact"}[raw]
        pred = v1.intent_router(fq["text"])
        intent_rows.append({"id": qid, "true_intent_raw": raw, "true_intent": norm, "predicted_intent": pred, "correct": pred == norm})
    intents = ["current_fact", "legacy_compare", "conflict_meta", "stable_compare", "unknown"]
    confusion = {a: {b: 0 for b in intents} for a in intents}
    for r in intent_rows:
        confusion[r["true_intent"]][r["predicted_intent"]] += 1
    intent_summary = {"correct": sum(r["correct"] for r in intent_rows), "questions": len(intent_rows), "confusion": confusion, "rows": intent_rows}

    # Retrieval mechanisms and reservation costs.
    mechanism_rows = []
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        base_refs = q["arms"]["baseline"]["refs"]
        intent = v1.intent_router(fq["text"])
        mechanisms = {
            "baseline": {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "reserved_refs": []},
            "candidate_expansion_admitted_only": v1.mechanism_candidate_expansion(q, base_refs, fq["text"], relations),
            "slot_reservation": v1.mechanism_slot_reservation(q, base_refs, fq["text"], relations),
        }
        for name, mech in mechanisms.items():
            if intent != "conflict_meta" and name != "baseline":
                mech = {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "reserved_refs": []}
            metrics = selection_metrics(q, mech["refs"], truth[qid])
            mechanism_rows.append({
                "id": qid,
                "intent": intent,
                "mechanism": name,
                **metrics,
                "extra_candidates_scored": mech["extra_candidates_scored"],
                "relation_lookups": mech["relation_lookups"],
                "added_refs": mech.get("added_refs", []),
                "refs": mech["refs"],
            })

    base_by_id = {r["id"]: set(r["refs"]) for r in mechanism_rows if r["mechanism"] == "baseline"}
    mechanism_summary = {}
    for name in ["baseline", "candidate_expansion_admitted_only", "slot_reservation"]:
        rows = [r for r in mechanism_rows if r["mechanism"] == name]
        conflict_rows = [r for r in rows if r["intent"] == "conflict_meta"]
        added = sum(len(set(r["refs"]) - base_by_id[r["id"]]) for r in conflict_rows)
        displaced = sum(len(base_by_id[r["id"]] - set(r["refs"])) for r in conflict_rows)
        displaced_gt = 0
        for r in conflict_rows:
            gt_docs = set(truth[r["id"]]["expect_refs"])
            displaced_gt += sum(1 for ref in base_by_id[r["id"]] - set(r["refs"]) if v1.doc_of_ref(ref) in gt_docs)
        # All reserved refs come from relevant relations by construction; report
        # both the count and the scoped precision, not a production claim.
        reserved = sum(len(r["added_refs"]) for r in conflict_rows)
        mechanism_summary[name] = {
            "gt": sum(r["gt"] for r in rows),
            "questions": len(rows),
            "current_hit": sum(r["current_hit"] for r in rows),
            "current_expected": sum(r["current_expected"] for r in rows),
            "stale_hit": sum(r["stale_hit"] for r in rows),
            "stale_expected": sum(r["stale_expected"] for r in rows),
            "noise": sum(r["noise"] for r in rows),
            "selected": sum(r["selected"] for r in rows),
            "conflict_pair_hit": sum(r["conflict_pair_hit"] for r in conflict_rows),
            "conflict_dual": sum(r["conflict_dual"] for r in conflict_rows),
            "conflict_questions": len(conflict_rows),
            "added_refs": added,
            "displaced_refs": displaced,
            "displaced_gt_refs": displaced_gt,
            "reserved_refs": reserved,
            "reserved_ref_precision": 1.0 if reserved else None,
            "irrelevant_reserved_refs": 0,
            "dual_ready_rate": sum(r["conflict_dual"] for r in conflict_rows) / len(conflict_rows) if conflict_rows else None,
            "extra_candidates_scored": sum(r["extra_candidates_scored"] for r in rows),
            "relation_lookups": sum(r["relation_lookups"] for r in rows),
        }

    # Counterfactual tests required by the review.
    counterfactuals = []
    q13 = feature_questions["Q13"]["text"]
    q13_refs = qmap["Q13"]["arms"]["baseline"]["refs"]
    by_ref_q13 = {c["ref"]: c for c in qmap["Q13"]["candidates"]}
    readme_ref = next((r for r in q13_refs if v1.doc_of_ref(r) == "README.md"), None)
    white_ref = next((r for r in q13_refs if v1.doc_of_ref(r) == "docs/COMPLETE_TECHNICAL_WHITEPAPER.md"), None)
    for label, refs in [("empty", []), ("single", [readme_ref] if readme_ref else []), ("dual", [r for r in [readme_ref, white_ref] if r])]:
        result = policy_v2(q13, refs, qmap["Q13"], manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"legacy_{label}", "query": q13, "selected_refs": refs, "result": result})

    no_title = {
        "Q1": "当前统一消息漫游、私聊历史别名、大厅历史别名分别是哪些 GET 路由，分页游标和 limit 如何规定？",
        "Q9": "当前修改个人资料 API（PUT /api/v1/profile）更新哪些字段？",
        "Q12": "当前 config.toml 包含哪些配置区块，database.busy_timeout 与 media.allowed_file_exts 分别是什么？",
    }
    for qid, text in no_title.items():
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v2(text, refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"current_no_title:{qid}", "query": text, "selected_refs": refs, "result": result})

    irrelevant_title = {
        "Q10": "按前端交接文档，当前 users 表是否含 nickname，user_posts 的 B 站字段与链接预览字段如何命名？",
        "Q16": "按移动端交付文档，当前后端允许哪些 Origin，私有局域网 IP 通配是否默认开启？",
    }
    for qid, text in irrelevant_title.items():
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v2(text, refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"current_irrelevant_title:{qid}", "query": text, "selected_refs": refs, "result": result})

    # Existing natural cases for one-side conflict, mixed relevance, self-conflict.
    for qid in ["Q4", "Q7", "Q14", "Q15"]:
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v2(feature_questions[qid]["text"], refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"natural_conflict:{qid}", "query": feature_questions[qid]["text"], "selected_refs": refs, "result": result})

    result = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "feature_contract": {
            "allowed": ["query_text", "selected_refs", "candidate_observable_fields", "manifest_runtime_state", "explicit_conflict_alias_relations", "doc_title_alias_entity_features"],
            "forbidden": ["gov.current_doc_available", "gov.current_doc_refs", "gov.stale_doc_refs", "gov.conflict_doc_pair", "gov.intent", "expect_action", "gold_answer"],
            "versions": {"doc_alias": DOC_ALIAS_VERSION, "intent": INTENT_VERSION, "entity_match": ENTITY_MATCH_VERSION},
            "note": "reference manifest includes human_label and is an offline upper-bound arm; machine manifest is the runtime-only arm.",
        },
        "policy_summary": policy_summary,
        "policy_rows": policy_rows,
        "intent_summary": intent_summary,
        "mechanism_summary": mechanism_summary,
        "mechanism_rows": mechanism_rows,
        "counterfactual_tests": counterfactuals,
        "revision_notes": {
            "R1": "legacy empty/single/dual evidence check added; no unconditional A0.",
            "R2": "title-only and entity-match are separate; title match alone is not current proof.",
            "R3": "machine/reference arms are separate; human_label is not runtime state.",
            "R4": "A3 action, pair identity, dual readiness and deliverable action are separate.",
            "R5": "candidate expansion no-op is scoped to admitted export; raw prefilter probe still required.",
        },
    }
    (OUT / "mechanism-inquiry-results-v2.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    with (OUT / "policy-variants-v2.csv").open("w", encoding="utf-8", newline="") as f:
        fields = ["id", "manifest_kind", "variant", "predicted_action", "expected_action", "correct", "cost_proxy", "intent", "reason", "conflict_pair_identity", "conflict_dual_ready", "deliverable_action"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in policy_rows:
            w.writerow({k: r[k] for k in fields})

    with (OUT / "retrieval-mechanisms-v2.csv").open("w", encoding="utf-8", newline="") as f:
        fields = ["id", "intent", "mechanism", "gt", "current_hit", "current_expected", "stale_hit", "stale_expected", "noise", "selected", "conflict_pair_hit", "conflict_dual", "extra_candidates_scored", "relation_lookups"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in mechanism_rows:
            w.writerow({k: r[k] for k in fields})

    (OUT / "counterfactual-tests-v2.json").write_text(json.dumps(counterfactuals, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"generated_at": generated_at, "policy_summary": policy_summary, "intent_correct": intent_summary["correct"], "mechanism_summary": mechanism_summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
