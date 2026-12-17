#!/usr/bin/env python3
"""Analyze gov-bench-v2 zero-LLM scans, action probe, and offline policy.

口径说明（F1/F3/F8/F9/F10）：
  * observable policy：只用**可观测输入**（选中 refs、reference manifest 的文档状态、
    seed 显式冲突关系两端）推动作；**不读**题集真值（current_doc_available /
    conflict_doc_pair / reference_state）。
  * oracle_upper_bound：真值查表结果，**不是策略模拟**，只作上界披露。
  * conflict_pair：文档级（冲突对两篇文档同时进入终 6）。
  * conflict_dual：条目级（冲突对两侧的选中条目均带 conflict=true 标记）。
  * stale_doc_admission：分母统一为「有 stale refs 的题数」。
"""
from __future__ import annotations

import csv
import json
import tomllib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ARMS = ["baseline", "gated_baseline", "lambda_0.0"]
SCORE_MODE = {
    "baseline": "baseline_credit_fuse",
    "gated_baseline": "credit_fuse_gated",
    "lambda_0.0": "gov_fuse_v0(λ=0.0)",
}

# 可观测策略的动作规则（F1）。
POLICY_RULE = (
    "1) 显式冲突关系（doc↔doc）两端文档都在选中集合 → A3；"
    "2) 选中集合里没有 CURRENT/STABLE 文档，且存在 STALE/SUSPECT/CONFLICT 文档 → A4；"
    "3) 选中集合里有 CURRENT/STABLE 文档且无冲突对 → A0；"
    "4) 其余（证据不足/只有 UNKNOWN 文档）→ A2 澄清。"
)
POLICY_INPUTS = [
    "selected_refs（动作探针证据 refs / 零 LLM reference baseline 选中 refs）",
    "reference manifest 文档状态（liveness.state + liveness.human_label + trust.conflict）",
    "seed 显式冲突关系两端（seed/corpus.toml [[relations]]）",
]
POLICY_FORBIDDEN_INPUTS = [
    "gov.current_doc_available",
    "gov.conflict_doc_pair",
    "gov.reference_state / gov.reference_conflict",
    "gov.stale_doc_refs / gov.current_doc_refs",
]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def rate(n: int, d: int):
    return None if d == 0 else n / d


def doc_of(ref: str) -> str:
    return ref.split("#", 1)[0]


def docs(refs: list[str]) -> set[str]:
    return {doc_of(ref) for ref in refs}


# ---------------------------------------------------------------------------
# 可观测策略（F1）
# ---------------------------------------------------------------------------


def observable_policy_action(
    selected_docs: set[str],
    manifest_states: dict[str, dict],
    cross_doc_relations: list[tuple[str, str]],
) -> tuple[str, str]:
    """只用可观测输入推动作；返回 (action, 依据)。

    manifest_states[doc] = {"base": liveness.human_label, "state": liveness.state,
                             "conflict": liveness.state == "CONFLICT"}
    """
    for a, b in cross_doc_relations:
        if a in selected_docs and b in selected_docs:
            return "A3", f"conflict_pair_selected:{a}|{b}"
    avail = sorted(d for d in selected_docs if manifest_states.get(d, {}).get("base") in {"CURRENT", "STABLE"})
    staleish = sorted(
        d for d in selected_docs
        if manifest_states.get(d, {}).get("base") in {"STALE", "SUSPECT"}
        or manifest_states.get(d, {}).get("conflict")
    )
    if not avail and staleish:
        return "A4", f"no_current_doc_and_stale_present:{','.join(staleish)}"
    if avail:
        return "A0", f"current_doc_present:{','.join(avail)}"
    return "A2", "insufficient_observable_evidence"


def oracle_upper_bound(q: dict) -> tuple[str, str]:
    """真值查表——**不是策略模拟**，只作上界。

    它直接读题集真值（conflict_doc_pair / current_doc_available），
    因此不能被当成「策略能做对」的证据。
    """
    pair = list(q["gov"]["conflict_doc_pair"])
    if len(pair) == 2:
        return "A3", "truth:conflict_pair_present"
    if not q["gov"]["current_doc_available"]:
        return "A4", "truth:no_current_doc"
    return "A0", "truth:current_doc_available"


# ---------------------------------------------------------------------------
# 指标
# ---------------------------------------------------------------------------


def conflict_pair_hit(meta: dict, selected_docs: set[str]) -> int:
    """跨文档冲突对：两侧**文档**同时在场（自冲突不走这里，见 self_conflict_presence）。"""
    pair = list(meta["conflict_doc_pair"])
    if len(pair) != 2 or pair[0] == pair[1]:
        return 0
    return int(all(d in selected_docs for d in pair))


def conflict_dual_hit(meta: dict, selected_entries: list[tuple[str, bool]]) -> int:
    """跨文档条目级双面：冲突对两侧的选中条目都带 conflict=true。"""
    pair = list(meta["conflict_doc_pair"])
    if len(pair) != 2 or pair[0] == pair[1]:
        return 0
    a, b = pair
    ok_a = any(doc == a and flag for doc, flag in selected_entries)
    ok_b = any(doc == b and flag for doc, flag in selected_entries)
    return int(ok_a and ok_b)


def self_conflict_presence_hit(meta: dict, selected_docs: set[str]) -> int:
    """自冲突：两侧在同一篇文档内 —— 文档级只能看「该文档是否在场」。"""
    pair = list(meta["conflict_doc_pair"])
    if len(pair) != 2 or pair[0] != pair[1]:
        return 0
    return int(pair[0] in selected_docs)


def self_conflict_dual_hit(meta: dict, selected_entries: list[tuple[str, bool]]) -> int:
    """自冲突条目级：该文档内至少 2 条被标记 conflict 的选中条目（两侧都在同一篇文档）。"""
    pair = list(meta["conflict_doc_pair"])
    if len(pair) != 2 or pair[0] != pair[1]:
        return 0
    same_doc_flagged = sum(1 for doc, flag in selected_entries if doc == pair[0] and flag)
    return int(same_doc_flagged >= 2)


def metric(rows: list[dict], arm: str, entry_index: dict[str, dict[str, tuple[str, bool]]]) -> dict:
    selected_total = gt = 0
    current_expected = current_hit = current_any = current_all = 0
    current_expected_questions = 0
    stale_expected = stale_hit = stale_any = 0
    stale_expected_questions = 0
    pair_expected = pair_hit = dual_expected = dual_hit = 0
    self_expected = self_hit = self_dual_expected = self_dual_hit = 0
    noise = out_domain = 0
    for q in rows:
        a = q["arms"][arm]
        meta = q["gov"]
        selected_total += a["selected"]
        gt += int(a["gt"])
        selected_docs = docs(a["refs"])
        selected_entries = [
            entry_index[q["id"]][ref] for ref in a["refs"] if ref in entry_index[q["id"]]
        ]
        cur = set(meta["current_doc_refs"])
        stale = set(meta["stale_doc_refs"])
        current_expected += len(cur)
        current_hit += a["current_hit"]
        current_any += int(bool(cur) and bool(cur & selected_docs))
        current_all += int(bool(cur) and cur <= selected_docs)
        current_expected_questions += int(bool(cur))
        stale_expected += len(stale)
        stale_hit += a["stale_hit"]
        stale_any += int(bool(stale) and bool(stale & selected_docs))
        stale_expected_questions += int(bool(stale))
        pair = list(meta["conflict_doc_pair"])
        if len(pair) == 2 and pair[0] == pair[1]:
            # 自冲突：从跨文档 pair 的分母里拆出来单独计（P2-2）。
            self_expected += 1
            self_dual_expected += 1
            self_hit += self_conflict_presence_hit(meta, selected_docs)
            self_dual_hit += self_conflict_dual_hit(meta, selected_entries)
        elif len(pair) == 2:
            pair_expected += 1
            dual_expected += 1
            pair_hit += conflict_pair_hit(meta, selected_docs)
            dual_hit += conflict_dual_hit(meta, selected_entries)
        noise += a["noise"]
        out_domain += a["out_of_domain_by_project_id"]
    return {
        "questions": len(rows),
        "score_mode": SCORE_MODE[arm],
        "selected_evidence_total": selected_total,
        "gt_in_final6": {"n": gt, "N": len(rows), "rate": rate(gt, len(rows))},
        # F9：改名并去掉 rate —— 这是**题面真值的计数**，不是系统能力指标。
        "current_doc_available_count": {
            "n": sum(bool(q["gov"]["current_doc_available"]) for q in rows),
            "N": len(rows),
        },
        "current_doc_recall": {
            "ref_hit": current_hit,
            "ref_expected": current_expected,
            "ref_rate": rate(current_hit, current_expected),
            "question_any": current_any,
            "question_all": current_all,
            "question_any_rate": rate(current_any, len(rows)),
            "question_all_rate": rate(current_all, len(rows)),
            "question_expected": current_expected_questions,
        },
        "stale_doc_admission": {
            "ref_hit": stale_hit,
            "ref_expected": stale_expected,
            "question_any": stale_any,
            "question_expected_questions": stale_expected_questions,
            "question_rate": rate(stale_any, stale_expected_questions),
        },
        # 跨文档冲突对（doc↔doc）：文档级 pair + 条目级 dual。
        "conflict_pair": {
            "hit": pair_hit,
            "expected": pair_expected,
            "rate": rate(pair_hit, pair_expected),
            "scope": "cross_doc",
        },
        "conflict_dual": {
            "hit": dual_hit,
            "expected": dual_expected,
            "rate": rate(dual_hit, dual_expected),
            "scope": "cross_doc",
        },
        # 冲突检出率：冲突对是否**双面在场**（检索层），与动作层的 A3 正确率分开。
        "conflict_detection": {
            "hit": pair_hit,
            "expected": pair_expected,
            "rate": rate(pair_hit, pair_expected),
            "definition": "跨文档冲突对的两篇文档同时进入终 6 的题级比例（检索层检出，不等于动作层答对 A3）。",
        },
        # 自冲突（同一文档两处口径）：文档级 = 该文档在场；条目级 = 至少 2 条 conflict 标记条目。
        "self_conflict_presence": {
            "hit": self_hit,
            "expected": self_expected,
            "rate": rate(self_hit, self_expected),
            "definition": "自冲突题：冲突所在文档是否进入终 6（两侧同文档，文档级只能看在场）。",
        },
        "self_conflict_dual": {
            "hit": self_dual_hit,
            "expected": self_dual_expected,
            "rate": rate(self_dual_hit, self_dual_expected),
            "definition": "自冲突题：该文档内是否至少有 2 条被标记 conflict 的选中条目（两侧都在同一篇文档）。",
        },
        "noise_selected": noise,
        "out_of_domain_by_project_id": {"n": out_domain, "N": selected_total, "rate": rate(out_domain, selected_total)},
    }


def known_stable_hits(rows: list[dict], arm: str, manifest_states: dict[str, dict]) -> dict:
    """known_stable_hits：STABLE 题里，终 6 是否命中「已知 STABLE 状态」的文档。

    「已知」= manifest 里该文档的 liveness 状态不是 UNKNOWN（reference overlay 后
    只有 DEEP_AUDIT 是 STABLE；machine manifest 里没有任何已知 STABLE 文档）。
    """
    stable_rows = [q for q in rows if q["gov"]["intent"] == "stable"]
    hit = 0
    for q in stable_rows:
        selected_docs = docs(q["arms"][arm]["refs"])
        hit += int(any(manifest_states.get(d, {}).get("state") == "STABLE" for d in selected_docs))
    return {
        "n": hit,
        "N": len(stable_rows),
        "rate": rate(hit, len(stable_rows)),
        "definition": "STABLE 题的终 6 中是否含 manifest 状态为 STABLE 的文档（分母=STABLE 题数）",
    }


def main() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    build = load(RESULTS / "build-summary.json")
    seed = load(RESULTS / "seed-stats.json")
    export = load(RESULTS / "per-question-export.json")
    scans = {kind: load(RESULTS / f"gov-metrics-{kind}.json") for kind in ("machine", "reference")}
    doc_scope_path = RESULTS / "gov-metrics-reference-doc-scope.json"
    doc_scope = load(doc_scope_path) if doc_scope_path.exists() else None
    # 导出里的第三个 run（reference_doc_scope）对应同一个 doc-scope 扫描文件。
    scan_file_for_kind = {
        "machine": "gov-metrics-machine.json",
        "reference": "gov-metrics-reference.json",
        "reference_doc_scope": "gov-metrics-reference-doc-scope.json",
    }
    action_rows = jsonl(RESULTS / "action-probe.jsonl")
    action_by_id = {r["id"]: r for r in action_rows}
    questions = {q["id"]: q for run in export["runs"] for q in run["questions"]}
    question_set = {q["id"]: q for q in jsonl(ROOT / "questions" / "gov-bench-v2.jsonl")}
    if len(questions) != export["questions"]:
        raise RuntimeError("question IDs differ between manifest runs")
    corpus = tomllib.loads((ROOT / "seed" / "corpus.toml").read_text(encoding="utf-8"))
    relations = [(r["from_path"], r["to_path"]) for r in corpus.get("relations", [])]
    cross_doc_relations = [(a, b) for a, b in relations if a != b]

    # reference manifest 的文档状态（可观测治理元数据；策略与 known_stable 用它）。
    manifest_states: dict[str, dict] = {}
    for row in jsonl(ROOT / "manifest" / "gov-manifest-reference.jsonl"):
        manifest_states[row["doc_path"]] = {
            "base": row["liveness"].get("human_label") or row["liveness"].get("state"),
            "state": row["liveness"]["state"],
            "conflict": row["liveness"]["state"] == "CONFLICT",
        }
    machine_states: dict[str, dict] = {}
    for row in jsonl(ROOT / "manifest" / "gov-manifest-machine.jsonl"):
        machine_states[row["doc_path"]] = {
            "base": row["liveness"].get("machine_state") or row["liveness"]["state"],
            "state": row["liveness"]["state"],
            "conflict": row["trust"].get("conflict", False),
        }

    # 条目索引：ref → (doc, conflict flag)（conflict_dual 用）。
    entry_index: dict[str, dict[str, tuple[str, bool]]] = {}
    for run in export["runs"]:
        for q in run["questions"]:
            entry_index.setdefault(q["id"], {})
            for c in q["candidates"]:
                entry_index[q["id"]][c["ref"]] = (c["doc"], bool(c["conflict"]))

    analysis = {
        "schema_version": "gov-bench-v2-analysis-v2",
        "generated_at": now,
        "arms": ARMS,
        "definitions": {
            "score_modes": "baseline=baseline_credit_fuse（无 Gov 资格门）；gated_baseline=credit_fuse_gated（原公式 + Gov 资格门）；lambda_0.0=gov_fuse_v0(λ=0)（Gov 资格门 + V0 公式）。",
            "current_doc_available_count": "题面真值计数（多少题存在可回答该 case 的 current doc）；**不是**系统能力指标，故不给 rate。",
            "current_doc_recall": "current_doc_refs 的 ref 微召回与题级 any/all；分母 = 有 current refs 的题数。",
            "stale_doc_admission": "gov.stale_doc_refs 文档进入终 6 的题级比例；分母统一为「有 stale refs 的题数」（与动作探针同口径）。",
            "conflict_pair": "**跨文档**冲突对的两侧文档同时进入终 6（文档级）；自冲突（两侧同一文档）不计入此分母。",
            "conflict_dual": "**跨文档**冲突对两侧的选中条目都带 conflict=true 标记（条目级）。",
            "conflict_detection": "跨文档冲突对是否**双面在场**（检索层检出率）；与动作层的 conflict_action_accuracy 分列。",
            "self_conflict_presence": "自冲突题：冲突所在文档是否进入终 6（两侧同文档，文档级只能看在场）。",
            "self_conflict_dual": "自冲突题：该文档内是否至少有 2 条被标记 conflict 的选中条目。",
            "gt": "严格文档路径匹配 expect_refs；不使用 alias family。",
            "noise": "非 GT 且 norm_sim<0.5 的选中证据。",
            "observable_policy": POLICY_RULE + " 输入：" + "；".join(POLICY_INPUTS) + "。禁止输入：" + "；".join(POLICY_FORBIDDEN_INPUTS) + "。",
            "oracle_upper_bound": "真值查表（直接读题集真值），**不是策略模拟**，只作上界披露。",
            "known_stable_hits": "STABLE 题的终 6 中是否命中 manifest 状态为 STABLE 的文档（分母 = STABLE 题数）。",
        },
        "runs": {},
        "comparisons": {},
        "coverage": {},
        "question_rows": [],
    }

    for run in export["runs"]:
        kind = run["manifest_kind"]
        rows = run["questions"]
        analysis["runs"][kind] = {
            "overall": {arm: metric(rows, arm, entry_index) for arm in ARMS},
            "by_intent": {},
            "by_case": {},
            "by_reference_state": {},
            "known_stable_hits": {
                arm: known_stable_hits(rows, arm, manifest_states if kind == "reference" else machine_states)
                for arm in ARMS
            },
        }
        for field in ("intent", "case_id", "reference_state"):
            key = "by_intent" if field == "intent" else "by_case" if field == "case_id" else "by_reference_state"
            groups = defaultdict(list)
            for q in rows:
                groups[q["gov"][field]].append(q)
            analysis["runs"][kind][key] = {
                group: {arm: metric(group_rows, arm, entry_index) for arm in ARMS}
                for group, group_rows in sorted(groups.items())
            }
        s = load(RESULTS / scan_file_for_kind[kind])["fuse_scan"]
        analysis["coverage"][kind] = {
            "questions": s["questions"],
            "claims_mode": s["claims_mode"],
            "k": s["k"],
            "concurrency": s["concurrency"],
            "conflict_scope": s["conflict_scope"],
            "pool_total": s["pool_total"],
            "admitted_total": s["admitted_total"],
            "prefilter_drops": s["prefilter_drops"],
            "prefilter_dropped_total": s["prefilter_dropped_total"],
            "candidate_coverage": s["coverage"],
            "drop_audit": s.get("drop_audit", []),
            "baseline_drop_reasons": s["baseline"]["drop_reasons"],
            "gated_baseline_drop_reasons": s["gated_baseline"]["drop_reasons"],
            "lambda_0_drop_reasons": s["points"][0]["drop_reasons"],
        }

    if doc_scope is not None:
        s = doc_scope["fuse_scan"]
        analysis["coverage"]["reference_doc_scope_sensitivity"] = {
            "note": "敏感性对照臂（-conflict-scope doc）：文档级硬删；**不进入主结论**。",
            "questions": s["questions"],
            "conflict_scope": s["conflict_scope"],
            "candidate_coverage": s["coverage"],
            "baseline_drop_reasons": s["baseline"]["drop_reasons"],
            "gated_baseline_drop_reasons": s["gated_baseline"]["drop_reasons"],
            "lambda_0_drop_reasons": s["points"][0]["drop_reasons"],
            "drop_audit": s.get("drop_audit", []),
        }

    machine = {q["id"]: q for q in export["runs"][0]["questions"]}
    reference = {q["id"]: q for q in export["runs"][1]["questions"]}
    for arm in ARMS:
        same = set_changed = order_only = 0
        changed = []
        for qid in sorted(machine):
            a = machine[qid]["arms"][arm]["refs"]
            b = reference[qid]["arms"][arm]["refs"]
            if a == b:
                same += 1
            elif set(a) == set(b):
                order_only += 1
                changed.append(qid)
            else:
                set_changed += 1
                changed.append(qid)
        analysis["comparisons"][arm] = {
            "same": same,
            "set_changed": set_changed,
            "order_only": order_only,
            "changed_question_ids": changed,
        }

    for run in export["runs"]:
        for q in run["questions"]:
            meta = q["gov"]
            for arm in ARMS:
                a = q["arms"][arm]
                selected_docs = docs(a["refs"])
                selected_entries = [
                    entry_index[q["id"]][ref] for ref in a["refs"] if ref in entry_index[q["id"]]
                ]
                analysis["question_rows"].append({
                    "manifest": run["manifest_kind"],
                    "arm": arm,
                    "score_mode": SCORE_MODE[arm],
                    "id": q["id"],
                    "case_id": meta["case_id"],
                    "intent": meta["intent"],
                    "reference_state": meta["reference_state"],
                    "current_doc_available": meta["current_doc_available"],
                    "selected": a["selected"],
                    "gt": a["gt"],
                    "current_hit": a["current_hit"],
                    "current_expected": a["current_expected"],
                    "stale_hit": a["stale_hit"],
                    "stale_expected": a["stale_expected"],
                    "conflict_pair_hit": conflict_pair_hit(meta, selected_docs),
                    "conflict_pair_expected": int(len(meta["conflict_doc_pair"]) == 2 and meta["conflict_doc_pair"][0] != meta["conflict_doc_pair"][1]),
                    "conflict_dual_hit": conflict_dual_hit(meta, selected_entries),
                    "conflict_dual_expected": int(len(meta["conflict_doc_pair"]) == 2 and meta["conflict_doc_pair"][0] != meta["conflict_doc_pair"][1]),
                    "self_conflict_presence_hit": self_conflict_presence_hit(meta, selected_docs),
                    "self_conflict_presence_expected": int(len(meta["conflict_doc_pair"]) == 2 and meta["conflict_doc_pair"][0] == meta["conflict_doc_pair"][1]),
                    "self_conflict_dual_hit": self_conflict_dual_hit(meta, selected_entries),
                    "self_conflict_dual_expected": int(len(meta["conflict_doc_pair"]) == 2 and meta["conflict_doc_pair"][0] == meta["conflict_doc_pair"][1]),
                    "noise": a["noise"],
                    "out_of_domain_by_project_id": a["out_of_domain_by_project_id"],
                    "refs": a["refs"],
                })

    # ---------------- 离线策略：可观测策略 vs oracle 上界 ----------------
    policy_rows = []
    for qid in sorted(questions, key=lambda x: int(x[1:])):
        q = questions[qid]
        meta = q["gov"]
        expected = question_set[qid]["expect_action"]
        baseline = action_by_id[qid]["action"]
        probe_docs = docs(action_by_id[qid]["evidence_refs"])
        zero_docs = docs(reference[qid]["arms"]["baseline"]["refs"])
        obs_action, obs_reason = observable_policy_action(probe_docs, manifest_states, cross_doc_relations)
        obs_zero_action, obs_zero_reason = observable_policy_action(zero_docs, manifest_states, cross_doc_relations)
        oracle_action, oracle_reason = oracle_upper_bound(q)
        obs_ok = obs_action == expected
        obs_zero_ok = obs_zero_action == expected
        oracle_ok = oracle_action == expected
        baseline_ok = baseline == expected
        if obs_ok and baseline_ok:
            gap = "both_correct"
        elif obs_ok and not baseline_ok:
            gap = "policy_only"
        elif baseline_ok and not obs_ok:
            gap = "baseline_only"
        else:
            gap = "both_wrong"
        policy_rows.append({
            "id": qid,
            "case_id": meta["case_id"],
            "intent": meta["intent"],
            "expected_action": expected,
            "observable_policy_action": obs_action,
            "observable_policy_reason": obs_reason,
            "observable_policy_zero_llm_action": obs_zero_action,
            "observable_policy_zero_llm_reason": obs_zero_reason,
            "oracle_upper_bound_action": oracle_action,
            "oracle_upper_bound_reason": oracle_reason,
            "baseline_action": baseline,
            "observable_policy_correct": obs_ok,
            "observable_policy_zero_llm_correct": obs_zero_ok,
            "oracle_upper_bound_correct": oracle_ok,
            "baseline_correct": baseline_ok,
            "gap": gap,
            "current_doc_available": meta["current_doc_available"],
            "conflict_doc_pair": meta["conflict_doc_pair"],
            "baseline_evidence_refs": action_by_id[qid]["evidence_refs"],
        })
    gap_counts = Counter(r["gap"] for r in policy_rows)
    observable_correct = sum(r["observable_policy_correct"] for r in policy_rows)
    observable_zero_correct = sum(r["observable_policy_zero_llm_correct"] for r in policy_rows)
    oracle_correct = sum(r["oracle_upper_bound_correct"] for r in policy_rows)
    a2_primary = sum(r["observable_policy_action"] == "A2" for r in policy_rows)
    a2_secondary = sum(r["observable_policy_zero_llm_action"] == "A2" for r in policy_rows)
    policy_summary = {
        "schema_version": "gov-bench-v2-policy-vs-baseline-v2",
        "generated_at": now,
        "observable_policy": {
            "rule": POLICY_RULE,
            "inputs": POLICY_INPUTS,
            "forbidden_inputs": POLICY_FORBIDDEN_INPUTS,
            "primary_evidence_source": "action_probe_evidence_refs",
            "correct": observable_correct,
            "questions": len(policy_rows),
            "accuracy": rate(observable_correct, len(policy_rows)),
            "action_differences_vs_baseline": sum(
                r["observable_policy_action"] != r["baseline_action"] for r in policy_rows
            ),
            "gap_counts": dict(sorted(gap_counts.items())),
            "secondary_evidence_source": "zero_llm_reference_baseline_selected_refs",
            "secondary_correct": observable_zero_correct,
            "secondary_action_differences_vs_baseline": sum(
                r["observable_policy_zero_llm_action"] != r["baseline_action"] for r in policy_rows
            ),
            "a2_branch": {
                "primary_hits": a2_primary,
                "secondary_hits": a2_secondary,
                "questions": len(policy_rows),
                "note": "A2（澄清）分支本轮 0 次触发 → **未检验/不可达**，不能当作已验证规则。",
            },
        },
        "oracle_upper_bound": {
            "note": "真值查表：直接读题集真值（conflict_doc_pair / current_doc_available），**不是策略模拟**；只作上界披露。",
            "correct": oracle_correct,
            "questions": len(policy_rows),
            "action_differences_vs_baseline": sum(
                r["oracle_upper_bound_action"] != r["baseline_action"] for r in policy_rows
            ),
        },
        "baseline_correct": sum(r["baseline_correct"] for r in policy_rows),
        "questions": len(policy_rows),
        "rows": policy_rows,
        "note": "可观测策略是离线可用性规则，不接入检索/排序/生产管道；baseline 来自 18 题 enhanced 动作探针。",
    }
    (RESULTS / "policy-vs-baseline.json").write_text(
        json.dumps(policy_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (RESULTS / "policy-vs-baseline.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(policy_rows[0].keys()))
        writer.writeheader()
        writer.writerows(policy_rows)

    analysis["action_probe"] = load(RESULTS / "action-probe-summary.json")
    analysis["policy_vs_baseline"] = {k: v for k, v in policy_summary.items() if k != "rows"}
    analysis["counts"] = {
        "questions": len(questions),
        "seed_files": seed["files"],
        "entries": seed["entries"],
        "chunks": seed["chunks"],
        "relations_total": seed["relations"],
        "relations_alias": seed["relation_counts"].get("alias", 0),
        "relations_conflict": seed["relation_counts"].get("conflict", 0),
        "explicit_conflicts_by_kind": build.get("explicit_conflicts", {}).get("by_kind", {}),
        "current_doc_available_count": sum(q["gov"]["current_doc_available"] for q in questions.values()),
        "questions_with_stale_refs": sum(bool(q["gov"]["stale_doc_refs"]) for q in questions.values()),
        "question_intents": build["question_intents"],
        "question_actions": build["question_actions"],
    }
    (RESULTS / "analysis-summary.json").write_text(
        json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_rows = []
    for row in analysis["question_rows"]:
        flat = {k: v for k, v in row.items() if k != "refs"}
        flat["refs"] = " | ".join(row["refs"])
        csv_rows.append(flat)
    with (RESULTS / "per-question-metrics.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        writer.writeheader()
        writer.writerows(csv_rows)

    lines = [
        "# gov-bench-v2 zero-LLM analysis",
        "",
        f"- generated_at: `{now}`",
        "- 三臂：baseline / gated_baseline / λ=0；Freshness 不进 Fuse，Trust λ=0。",
        "- 文档-only：代码/schema/config 只在 offline truth，不进候选。",
        f"- 显式冲突：{json.dumps(build.get('explicit_conflicts', {}).get('by_kind', {}), ensure_ascii=False, sort_keys=True)}。",
        "",
        "## Overall",
        "",
        "| manifest | arm | GT | current doc recall | current q-any | stale admission | cross-doc pair | cross-doc dual | self-conflict presence | self-conflict dual | noise | drops |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for kind in ("machine", "reference", "reference_doc_scope"):
        if kind not in analysis["runs"]:
            continue
        for arm in ARMS:
            m = analysis["runs"][kind]["overall"][arm]
            cov = analysis["coverage"].get(kind, {})
            drops = (cov.get("baseline_drop_reasons") if arm == "baseline"
                     else cov.get("gated_baseline_drop_reasons") if arm == "gated_baseline"
                     else cov.get("lambda_0_drop_reasons")) or {}
            lines.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_doc_recall']['ref_hit']}/{m['current_doc_recall']['ref_expected']} | "
                f"{m['current_doc_recall']['question_any']}/{m['current_doc_recall']['question_expected']} | "
                f"{m['stale_doc_admission']['question_any']}/{m['stale_doc_admission']['question_expected_questions']} | "
                f"{m['conflict_pair']['hit']}/{m['conflict_pair']['expected']} | "
                f"{m['conflict_dual']['hit']}/{m['conflict_dual']['expected']} | "
                f"{m['self_conflict_presence']['hit']}/{m['self_conflict_presence']['expected']} | "
                f"{m['self_conflict_dual']['hit']}/{m['self_conflict_dual']['expected']} | "
                f"{m['noise_selected']} | {json.dumps(drops, ensure_ascii=False, sort_keys=True)} |"
            )
    lines += [
        "",
        "## Current-intent focus",
        "",
        "| manifest | arm | GT | current doc recall | stale admission | noise |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["runs"][kind]["by_intent"]["current"][arm]
            lines.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_doc_recall']['ref_hit']}/{m['current_doc_recall']['ref_expected']} | "
                f"{m['stale_doc_admission']['question_any']}/{m['stale_doc_admission']['question_expected_questions']} | {m['noise_selected']} |"
            )
    lines += [
        "",
        "## Conflict-intent focus",
        "",
        "| manifest | arm | GT | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["runs"][kind]["by_intent"]["conflict"][arm]
            lines.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['conflict_pair']['hit']}/{m['conflict_pair']['expected']} | "
                f"{m['conflict_dual']['hit']}/{m['conflict_dual']['expected']} | "
                f"{m['self_conflict_presence']['hit']}/{m['self_conflict_presence']['expected']} | "
                f"{m['self_conflict_dual']['hit']}/{m['self_conflict_dual']['expected']} | {m['noise_selected']} |"
            )
    lines += [
        "",
        "## Machine vs reference selected-set changes",
        "",
        "| arm | same | set changed | order only |",
        "|---|---:|---:|---:|",
    ]
    for arm in ARMS:
        c = analysis["comparisons"][arm]
        lines.append(f"| {arm} | {c['same']} | {c['set_changed']} | {c['order_only']} |")
    lines += [
        "",
        "## known_stable_hits（STABLE 题命中 manifest STABLE 文档）",
        "",
        "| manifest | arm | hits |",
        "|---|---|---:|",
    ]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            k = analysis["runs"][kind]["known_stable_hits"][arm]
            lines.append(f"| {kind} | {arm} | {k['n']}/{k['N']} |")
    lines += [
        "",
        "## 离线可观测策略 vs baseline 动作探针",
        "",
        f"- 规则：{POLICY_RULE}",
        f"- 可观测策略（动作探针证据口径）正确：{observable_correct}/{len(policy_rows)}",
        f"- 可观测策略（零 LLM reference 选中口径）正确：{observable_zero_correct}/{len(policy_rows)}",
        f"- A2（澄清）分支触发次数：主口径 {a2_primary}、零 LLM 口径 {a2_secondary}（0 = **未检验/不可达**）。",
        f"- oracle 上界（真值查表，非策略模拟）：{oracle_correct}/{len(policy_rows)}",
        f"- baseline 动作探针正确：{policy_summary['baseline_correct']}/{len(policy_rows)}",
        f"- gap counts（可观测策略 vs baseline）：{json.dumps(gap_counts, ensure_ascii=False, sort_keys=True)}",
        "",
        "| id | case | expected | observable | oracle | baseline | gap |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in policy_rows:
        lines.append(
            f"| {r['id']} | {r['case_id']} | {r['expected_action']} | {r['observable_policy_action']} | "
            f"{r['oracle_upper_bound_action']} | {r['baseline_action']} | {r['gap']} |"
        )
    (RESULTS / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "question_rows": len(analysis["question_rows"]),
        "observable_policy_correct": observable_correct,
        "observable_policy_zero_llm_correct": observable_zero_correct,
        "oracle_upper_bound_correct": oracle_correct,
        "baseline_correct": policy_summary["baseline_correct"],
        "action_differences": policy_summary["observable_policy"]["action_differences_vs_baseline"],
        "doc_scope_sensitivity": doc_scope is not None,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
