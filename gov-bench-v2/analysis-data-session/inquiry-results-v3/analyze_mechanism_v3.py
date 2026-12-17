#!/usr/bin/env python3
"""gov-bench-v2 mechanism inquiry v3.

Implements the pre-construction P1 closures:
- P1-A: legacy requires CURRENT/STABLE on one side and STALE/SUSPECT/LEGACY
  or an explicit legacy marker on the other side; UNKNOWN cannot pass.
- P1-B: runtime deliverable_action is computed per predicted relation and never
  reads true_pair; offline scoring checks identity and dual readiness on the
  same relation.
- reserved_ref_precision is computed from annotated relevant refs;
- displaced GT refs are split into document-level and entry-level counts.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import tomllib
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(__file__).resolve().parents[2]
V2_SCRIPT = HERE.parent / "inquiry-results-v2" / "analyze_mechanism_v2.py"

spec = importlib.util.spec_from_file_location("gov_v2", V2_SCRIPT)
v2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v2)
v1 = v2.v1

OUT = HERE
SCHEMA_VERSION = "gov-bench-v2-mechanism-inquiry-v3"


def relation_id(rel: dict) -> str:
    return "|".join([rel["from_path"], rel["to_path"], rel.get("from_contains", ""), rel.get("to_contains", "")])


def legacy_state_gate(query_text: str, selected_refs: list[str], q: dict, manifest: dict, manifest_kind: str) -> dict:
    selected_docs = {v1.doc_of_ref(r) for r in selected_refs}
    targets = set(v1.mentioned_docs(query_text))
    selected_targets = sorted(targets & selected_docs)
    current_side, legacy_side, unknown_side = [], [], []
    explicit_legacy = []
    for doc in selected_targets:
        state = v2.state_of(manifest, doc, manifest_kind)
        if state in {"CURRENT", "STABLE"}:
            current_side.append(doc)
        elif state in {"STALE", "SUSPECT", "LEGACY"}:
            legacy_side.append(doc)
        else:
            unknown_side.append(doc)
        for c in v2.selected_candidates(q, selected_refs):
            if c["doc"] == doc and c.get("status") in {"historical", "legacy"}:
                explicit_legacy.append(doc)
    ready = bool(current_side) and bool(legacy_side or explicit_legacy)
    return {
        "ready": ready,
        "selected_targets": selected_targets,
        "current_side": sorted(set(current_side)),
        "legacy_side": sorted(set(legacy_side)),
        "explicit_legacy": sorted(set(explicit_legacy)),
        "unknown_side": sorted(set(unknown_side)),
    }


def relation_readiness(q: dict, rels: list[dict], selected_refs: list[str]) -> list[dict]:
    selected = set(selected_refs)
    out = []
    for rel in rels:
        left, right = v1.conflict_entries(q, rel)
        left_selected = [c["ref"] for c in left if c["ref"] in selected]
        right_selected = [c["ref"] for c in right if c["ref"] in selected]
        out.append({
            "relation_id": relation_id(rel),
            "from": rel["from_path"],
            "to": rel["to_path"],
            "pair_identity_pred": relation_id(rel),
            "left_conflict_refs": left_selected,
            "right_conflict_refs": right_selected,
            "dual_ready": bool(left_selected and right_selected),
        })
    return out


def policy_v3(query_text: str, selected_refs: list[str], q: dict, manifest: dict, relations: list[dict], manifest_kind: str, conflict_mode: str) -> dict:
    intent = v1.intent_router(query_text)
    selected_docs = {v1.doc_of_ref(r) for r in selected_refs}
    targets = set(v1.mentioned_docs(query_text))
    rels = v1.relevant_relations(query_text, relations, selected_docs, require_one_side=True)
    if conflict_mode in {"pair", "slot"}:
        rels = [r for r in rels if v1.pair_selected(r, selected_docs)]
    readiness = relation_readiness(q, rels, selected_refs)

    if intent == "conflict_meta":
        action = "A3" if rels else "A4"
        deliverable = "A3" if any(r["dual_ready"] for r in readiness) else ("A3_NOT_READY" if action == "A3" else action)
        return {
            "action": action,
            "deliverable_action": deliverable,
            "reason": "conflict_meta_relevant" if rels else "conflict_meta_without_ready_pair",
            "intent": intent,
            "targets": sorted(targets),
            "relevant_relations": rels,
            "relation_readiness": readiness,
        }

    if intent == "legacy_compare":
        gate = legacy_state_gate(query_text, selected_refs, q, manifest, manifest_kind)
        action = "A0" if gate["ready"] else "A2"
        return {
            "action": action,
            "deliverable_action": action,
            "reason": "legacy_state_gate_pass" if gate["ready"] else "legacy_state_gate_fail",
            "intent": intent,
            "targets": sorted(targets),
            "legacy_gate": gate,
            "relevant_relations": [],
            "relation_readiness": [],
        }

    if intent == "stable_compare":
        selected_targets = sorted(targets & selected_docs)
        action = "A0" if len(selected_targets) >= 2 else "A2"
        return {
            "action": action,
            "deliverable_action": action,
            "reason": "stable_compare_dual_docs" if action == "A0" else "stable_compare_insufficient_docs",
            "intent": intent,
            "targets": sorted(targets),
            "selected_targets": selected_targets,
            "relevant_relations": [],
            "relation_readiness": [],
        }

    if intent == "current_fact":
        matches = []
        for c in v2.selected_candidates(q, selected_refs):
            state = v2.state_of(manifest, c["doc"], manifest_kind)
            if state not in {"CURRENT", "STABLE"}:
                continue
            em = v2.entity_match_score(query_text, c)
            if em["match"]:
                matches.append({"ref": c["ref"], "doc": c["doc"], "state": state, "entity_match": em})
        action = "A0" if matches else "A4"
        return {
            "action": action,
            "deliverable_action": action,
            "reason": "entity_current_match" if matches else "no_entity_current_match",
            "intent": intent,
            "targets": sorted(targets),
            "entity_matches": matches,
            "relevant_relations": [],
            "relation_readiness": [],
        }

    return {
        "action": "A2",
        "deliverable_action": "A2",
        "reason": "unknown_intent_or_evidence",
        "intent": intent,
        "targets": sorted(targets),
        "relevant_relations": [],
        "relation_readiness": [],
    }


def score_row(qid: str, variant: str, result: dict, expected: str, true_pair: list[str]) -> dict:
    pred = result["action"]
    readiness = result.get("relation_readiness", [])
    true_set = set(true_pair)
    identity_rows = [r for r in readiness if {r["from"], r["to"]} == true_set]
    identity_correct = bool(identity_rows) if result.get("intent") == "conflict_meta" else None
    same_relation_deliverable = any(r["dual_ready"] for r in identity_rows)
    runtime_deliverable = result["deliverable_action"]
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
        "legacy_gate": result.get("legacy_gate"),
        "predicted_relations": readiness,
        "conflict_pair_identity": identity_correct,
        "conflict_dual_ready": any(r["dual_ready"] for r in readiness) if result.get("intent") == "conflict_meta" else False,
        "same_relation_deliverable": same_relation_deliverable if result.get("intent") == "conflict_meta" else False,
        "deliverable_action": runtime_deliverable,
        "A3_action_correct": expected == "A3" and pred == "A3",
        "A3_deliverable_correct": expected == "A3" and pred == "A3" and identity_correct and same_relation_deliverable,
    }


def summarize(rows: list[dict]) -> dict:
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


def main():
    generated_at = datetime.now(timezone.utc).isoformat()
    question_rows = v2.load_jsonl(v2.QUESTIONS_PATH)
    feature_questions = {q["id"]: {"id": q["id"], "text": q["question"]} for q in question_rows}
    truth = {q["id"]: {"expect_action": q["expect_action"], "expect_refs": q["expect_refs"], "gov": q["gov"]} for q in question_rows}
    export = json.loads(v2.EXPORT_PATH.read_text(encoding="utf-8"))
    run = next(r for r in export["runs"] if r["manifest_kind"] == "reference" and r["conflict_scope"] == "preserve")
    qmap = {q["id"]: q for q in run["questions"]}
    manifests = {kind: {m["doc_path"]: m for m in v2.load_jsonl(path)} for kind, path in v2.MANIFEST_PATHS.items()}
    seed = tomllib.loads(v2.SEED_PATH.read_text(encoding="utf-8"))
    relations = seed.get("relations", [])

    slot_refs = {qid: v1.mechanism_slot_reservation(qmap[qid], qmap[qid]["arms"]["baseline"]["refs"], fq["text"], relations)["refs"] for qid, fq in feature_questions.items()}
    variants = {"entity_one_side": "one_side", "entity_pair": "pair", "entity_pair_slot": "slot"}
    policy_rows = []
    for manifest_kind, manifest in manifests.items():
        for qid, fq in feature_questions.items():
            q = qmap[qid]
            for variant, mode in variants.items():
                refs = slot_refs[qid] if mode == "slot" and v1.intent_router(fq["text"]) == "conflict_meta" else q["arms"]["baseline"]["refs"]
                result = policy_v3(fq["text"], refs, q, manifest, relations, manifest_kind, mode)
                row = score_row(qid, f"{manifest_kind}:{variant}", result, truth[qid]["expect_action"], truth[qid]["gov"].get("conflict_doc_pair", []))
                row["manifest_kind"] = manifest_kind
                policy_rows.append(row)
    policy_summary = {f"{kind}:{variant}": summarize([r for r in policy_rows if r["variant"] == f"{kind}:{variant}"]) for kind in manifests for variant in variants}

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

    # Slot reservation metrics with real precision and GT split.
    mechanism_rows = []
    for qid, fq in feature_questions.items():
        q = qmap[qid]
        base_refs = q["arms"]["baseline"]["refs"]
        intent = v1.intent_router(fq["text"])
        mechanisms = {
            "baseline": {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "added_refs": []},
            "candidate_expansion_admitted_only": v1.mechanism_candidate_expansion(q, base_refs, fq["text"], relations),
            "slot_reservation": v1.mechanism_slot_reservation(q, base_refs, fq["text"], relations),
        }
        for name, mech in mechanisms.items():
            if intent != "conflict_meta" and name != "baseline":
                mech = {"refs": base_refs, "extra_candidates_scored": 0, "relation_lookups": 0, "added_refs": []}
            metrics = v2.selection_metrics(q, mech["refs"], truth[qid])
            mechanism_rows.append({"id": qid, "intent": intent, "mechanism": name, **metrics, "extra_candidates_scored": mech["extra_candidates_scored"], "relation_lookups": mech["relation_lookups"], "added_refs": mech.get("added_refs", []), "refs": mech["refs"]})

    base_by_id = {r["id"]: set(r["refs"]) for r in mechanism_rows if r["mechanism"] == "baseline"}
    mechanism_summary = {}
    for name in ["baseline", "candidate_expansion_admitted_only", "slot_reservation"]:
        rows = [r for r in mechanism_rows if r["mechanism"] == name]
        conflict_rows = [r for r in rows if r["intent"] == "conflict_meta"]
        reserved = []
        displaced_entry_gt = 0
        displaced_doc_gt = set()
        irrelevant_reserved = 0
        for r in conflict_rows:
            added = set(r["refs"]) - base_by_id[r["id"]]
            true_docs = set(truth[r["id"]]["gov"].get("conflict_doc_pair", []))
            for ref in added:
                reserved.append(ref)
                if v1.doc_of_ref(ref) not in true_docs:
                    irrelevant_reserved += 1
            displaced = base_by_id[r["id"]] - set(r["refs"])
            gt_docs = set(truth[r["id"]]["expect_refs"])
            for ref in displaced:
                if v1.doc_of_ref(ref) in gt_docs:
                    displaced_entry_gt += 1
                    displaced_doc_gt.add(v1.doc_of_ref(ref))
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
            "added_refs": sum(len(set(r["refs"]) - base_by_id[r["id"]]) for r in conflict_rows),
            "displaced_refs": sum(len(base_by_id[r["id"]] - set(r["refs"])) for r in conflict_rows),
            "reserved_refs": len(reserved),
            "reserved_ref_precision": (len(reserved) - irrelevant_reserved) / len(reserved) if reserved else None,
            "irrelevant_reserved_refs": irrelevant_reserved,
            "displaced_gt_entry_refs": displaced_entry_gt,
            "displaced_gt_doc_refs": len(displaced_doc_gt),
            "dual_ready_rate": sum(r["conflict_dual"] for r in conflict_rows) / len(conflict_rows) if conflict_rows else None,
            "extra_candidates_scored": sum(r["extra_candidates_scored"] for r in rows),
            "relation_lookups": sum(r["relation_lookups"] for r in rows),
        }

    # Counterfactual tests.
    counterfactuals = []
    q13 = feature_questions["Q13"]["text"]
    q13_refs = qmap["Q13"]["arms"]["baseline"]["refs"]
    readme_ref = next((r for r in q13_refs if v1.doc_of_ref(r) == "README.md"), None)
    white_ref = next((r for r in q13_refs if v1.doc_of_ref(r) == "docs/COMPLETE_TECHNICAL_WHITEPAPER.md"), None)
    for label, refs in [("empty", []), ("single", [readme_ref] if readme_ref else []), ("dual_unknown", [r for r in [readme_ref, white_ref] if r])]:
        result = policy_v3(q13, refs, qmap["Q13"], manifests["machine"], relations, "machine", "one_side")
        counterfactuals.append({"test": f"legacy_{label}", "query": q13, "selected_refs": refs, "result": result})
    # Synthetic state-valid dual using a copy of the machine manifest.
    valid_manifest = json.loads(json.dumps(manifests["machine"]))
    valid_manifest["README.md"]["liveness"]["state"] = "STALE"
    valid_manifest["docs/COMPLETE_TECHNICAL_WHITEPAPER.md"]["liveness"]["state"] = "CURRENT"
    result = policy_v3(q13, [r for r in [readme_ref, white_ref] if r], qmap["Q13"], valid_manifest, relations, "machine", "one_side")
    counterfactuals.append({"test": "legacy_dual_state_valid", "query": q13, "selected_refs": [r for r in [readme_ref, white_ref] if r], "result": result})

    no_title = {
        "Q1": "当前统一消息漫游、私聊历史别名、大厅历史别名分别是哪些 GET 路由，分页游标和 limit 如何规定？",
        "Q9": "当前修改个人资料 API（PUT /api/v1/profile）更新哪些字段？",
        "Q12": "当前 config.toml 包含哪些配置区块，database.busy_timeout 与 media.allowed_file_exts 分别是什么？",
    }
    for qid, text in no_title.items():
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v3(text, refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"current_no_title:{qid}", "query": text, "selected_refs": refs, "result": result})
    irrelevant_title = {
        "Q10": "按前端交接文档，当前 users 表是否含 nickname，user_posts 的 B 站字段与链接预览字段如何命名？",
        "Q16": "按移动端交付文档，当前后端允许哪些 Origin，私有局域网 IP 通配是否默认开启？",
    }
    for qid, text in irrelevant_title.items():
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v3(text, refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"current_irrelevant_title:{qid}", "query": text, "selected_refs": refs, "result": result})
    for qid in ["Q4", "Q7", "Q14", "Q15"]:
        q = qmap[qid]
        refs = q["arms"]["baseline"]["refs"]
        result = policy_v3(feature_questions[qid]["text"], refs, q, manifests["reference"], relations, "reference", "one_side")
        counterfactuals.append({"test": f"natural_conflict:{qid}", "query": feature_questions[qid]["text"], "selected_refs": refs, "result": result})

    result = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "construction_decision": {
            "slot_reservation_shadow": "approved",
            "action_layer": "frozen_until_P1_A_P1_B_and_expansion",
            "frozen": ["gov_fuse", "trust_lambda", "prompt_gen_v2", "credit_formula", "cap_20_40", "code_recall"],
        },
        "feature_contract": {
            "allowed": ["query_text", "selected_refs", "candidate_observable_fields", "manifest_runtime_state", "explicit_conflict_alias_relations", "doc_title_alias_entity_features"],
            "forbidden": ["gov.current_doc_available", "gov.current_doc_refs", "gov.stale_doc_refs", "gov.conflict_doc_pair", "gov.intent", "expect_action", "gold_answer"],
            "reference_human_label": "offline upper-bound only; never runtime",
        },
        "policy_summary": policy_summary,
        "policy_rows": policy_rows,
        "intent_summary": intent_summary,
        "mechanism_summary": mechanism_summary,
        "mechanism_rows": mechanism_rows,
        "counterfactual_tests": counterfactuals,
        "P1_A": "legacy state gate requires CURRENT/STABLE plus STALE/SUSPECT/LEGACY or explicit legacy marker; UNKNOWN fails.",
        "P1_B": "runtime deliverable is per predicted relation; offline identity and dual readiness must match on the same relation.",
    }
    (OUT / "mechanism-inquiry-results-v3.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUT / "policy-variants-v3.csv").open("w", encoding="utf-8", newline="") as f:
        fields = ["id", "manifest_kind", "variant", "predicted_action", "expected_action", "correct", "cost_proxy", "intent", "reason", "conflict_pair_identity", "conflict_dual_ready", "same_relation_deliverable", "deliverable_action"]
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for r in policy_rows:
            w.writerow({k: r[k] for k in fields})
    with (OUT / "retrieval-mechanisms-v3.csv").open("w", encoding="utf-8", newline="") as f:
        fields = ["id", "intent", "mechanism", "gt", "current_hit", "current_expected", "stale_hit", "stale_expected", "noise", "selected", "conflict_pair_hit", "conflict_dual", "extra_candidates_scored", "relation_lookups"]
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for r in mechanism_rows:
            w.writerow({k: r[k] for k in fields})
    (OUT / "counterfactual-tests-v3.json").write_text(json.dumps(counterfactuals, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"generated_at": generated_at, "policy_summary": policy_summary, "intent_correct": intent_summary["correct"], "mechanism_summary": mechanism_summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
