#!/usr/bin/env python3
"""Analyze gov-bench-v1 zero-LLM scans and per-question overlay export.

口径说明（三个层次必须能一眼分开）：
  - baseline        = baseline_credit_fuse  （原 credit fuse，**无** Gov 资格门）
  - gated_baseline  = credit_fuse_gated     （原 credit fuse **+** Gov 资格门）
  - lambda_X        = gov_fuse_v0(λ=X)      （Gov 资格门 **+** V0 公式）

没有 gated_baseline 时，baseline→λ=0 同时变了「门」和「公式」，归因不可分。
"""
from __future__ import annotations

import csv
import json
import sqlite3
import tomllib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ARMS = [
    "baseline",
    "gated_baseline",
    "lambda_0.0",
    "lambda_0.1",
    "lambda_0.2",
    "lambda_0.4",
    "lambda_0.8",
]
# 每个 arm 的「资格门」取自哪个 fuse key（λ=0 的门与 λ 无关：eligible 只看门）。
FUSE_KEY_BY_ARM = {
    "gated_baseline": "0.0",
    "lambda_0.0": "0.0",
    "lambda_0.1": "0.1",
    "lambda_0.2": "0.2",
    "lambda_0.4": "0.4",
    "lambda_0.8": "0.8",
}
SCORE_MODE = {
    "baseline": "baseline_credit_fuse",
    "gated_baseline": "credit_fuse_gated",
    "lambda_0.0": "gov_fuse_v0(λ=0.0)",
    "lambda_0.1": "gov_fuse_v0(λ=0.1)",
    "lambda_0.2": "gov_fuse_v0(λ=0.2)",
    "lambda_0.4": "gov_fuse_v0(λ=0.4)",
    "lambda_0.8": "gov_fuse_v0(λ=0.8)",
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def rate(n: int, d: int):
    return None if d == 0 else n / d


def doc_of(ref: str) -> str:
    return ref.split("#", 1)[0]


# ---------------------------------------------------------------- alias 家族


def load_alias_families(db_path: Path) -> dict:
    """从 seed DB 读 alias/duplicate 关系 → doc-path 连通分量（家族根=字典序最小）。

    与 bench.LoadFamily 同一口径（并查集 + 字典序最小代表）；conflict/supersede 不过滤进来。
    """
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        id2path = {}
        for entry_id, path in cur.execute("SELECT id, path FROM entries"):
            if path:
                id2path[entry_id] = path.split("#", 1)[0]
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra == rb:
                return
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

        edges = []
        for from_id, to_id in cur.execute(
            "SELECT from_id, to_id FROM relations WHERE relation IN ('alias','duplicate')"
        ):
            pf, pt = id2path.get(from_id), id2path.get(to_id)
            if not pf or not pt:
                continue
            union(pf, pt)
            edges.append({"from": pf, "to": pt, "cross_file": pf != pt})
        for relation in ("conflict",):
            for from_id, to_id in cur.execute(
                "SELECT from_id, to_id FROM relations WHERE relation = ?", (relation,)
            ):
                pf, pt = id2path.get(from_id), id2path.get(to_id)
                if pf and pt:
                    edges.append({"from": pf, "to": pt, "relation": relation})
    finally:
        con.close()
    family = {p: find(p) for p in parent}
    groups: dict[str, list[str]] = defaultdict(list)
    for path, root in family.items():
        groups[root].append(path)
    cross = [e for e in edges if e.get("relation") is None and e["cross_file"]]
    selfs = [e for e in edges if e.get("relation") is None and not e["cross_file"]]
    return {
        "family": family,
        "groups": {root: sorted(paths) for root, paths in groups.items()},
        "alias_total": len(cross) + len(selfs),
        "alias_cross_file": len(cross),
        "alias_self": len(selfs),
        "alias_self_by_doc": dict(sorted(Counter(e["from"] for e in selfs).items())),
        "alias_cross_pairs": [
            {"from": e["from"], "to": e["to"]} for e in sorted(cross, key=lambda x: (x["from"], x["to"]))
        ],
        "families": sorted(
            ([root, sorted(paths)] for root, paths in groups.items() if len(paths) > 1),
            key=lambda kv: kv[0],
        ),
    }


# ---------------------------------------------------------------- 指标


def metric(questions: list[dict], arm: str, ctx: dict) -> dict:
    n = len(questions)
    selected_total = 0
    gt = 0
    current_expected = current_hit = 0
    current_any = current_all = 0
    stale_expected = stale_hit = 0
    stale_any = 0
    conflict_doc_evidence = conflict_flag_evidence = 0
    conflict_any = 0
    q_conflict_evidence = q_conflict_flag_evidence = 0
    q_conflict_any = 0
    crosstalk_builtin = out_builtin = 0
    crosstalk_project = out_project = 0
    noise = 0
    drop_reasons = Counter()
    strict_ref_hit = strict_ref_expected = 0
    family_ref_hit = family_ref_expected = 0
    family_extra_refs = 0
    for q in questions:
        a = q["arms"][arm]
        selected_total += a["selected"]
        gt += int(a["gt"])
        current_expected += a["current_expected"]
        current_hit += a["current_hit"]
        current_any += int(a["current_expected"] > 0 and a["current_hit"] > 0)
        current_all += int(a["current_expected"] > 0 and a["current_hit"] == a["current_expected"])
        stale_expected += a["stale_expected"]
        stale_hit += a["stale_hit"]
        stale_any += int(a["stale_hit"] > 0)
        conflict_doc_evidence += a["conflict_doc_evidence"]
        conflict_flag_evidence += a["conflict_flag_evidence"]
        conflict_any += int(a["conflict_doc_evidence"] > 0 or a["conflict_flag_evidence"] > 0)
        # 题限定冲突暴露：只统计本题 stale_refs/current_refs 里的 conflict 文档
        # 及其显式关系对端（不是全库 conflict 文档命中率）。
        relevant = ctx["question_conflict_docs"].get(q["id"], set())
        by_ref = ctx["candidate_by_ref"].get(q["id"], {})
        q_evidence = 0
        q_flag = 0
        for ref in a["refs"]:
            if doc_of(ref) not in relevant:
                continue
            q_evidence += 1
            if by_ref.get(ref, {}).get("conflict"):
                q_flag += 1
        q_conflict_evidence += q_evidence
        q_conflict_flag_evidence += q_flag
        q_conflict_any += int(q_evidence > 0)
        crosstalk_builtin += int(a["crosstalk_builtin"])
        out_builtin += a["out_of_domain_builtin"]
        crosstalk_project += int(a["out_of_domain_by_project_id"] > 0)
        out_project += a["out_of_domain_by_project_id"]
        noise += a["noise"]
        drop_reasons.update(a["drop_reasons"])
        fuse_key = FUSE_KEY_BY_ARM.get(arm)
        if fuse_key:
            for candidate in q["candidates"]:
                reason = candidate.get("fuses", {}).get(fuse_key, {}).get("drop_reason", "")
                if reason:
                    drop_reasons[reason] += 1
        # alias-family 敏感性：严格路径 GT vs 家族口径 GT（同一批选中证据）。
        expect = set(q["expect_refs"])
        expect_family = {ctx["family"].get(e, e) for e in expect}
        strict_ref_expected += len(expect)
        family_ref_expected += len(expect_family)
        selected_docs = {doc_of(ref) for ref in a["refs"]}
        strict_docs = selected_docs & expect
        family_docs = {d for d in selected_docs if ctx["family"].get(d, d) in expect_family}
        strict_ref_hit += len(strict_docs)
        family_ref_hit += len(family_docs)
        family_extra_refs += len(family_docs - strict_docs)
    return {
        "questions": n,
        "score_mode": SCORE_MODE[arm],
        "selected_evidence_total": selected_total,
        "gt_in_final6": {"n": gt, "N": n, "rate": rate(gt, n)},
        "current_evidence_recall": {
            "ref_hit": current_hit,
            "ref_expected": current_expected,
            "ref_rate": rate(current_hit, current_expected),
            "question_any": current_any,
            "question_all": current_all,
            "question_any_rate": rate(current_any, n),
            "question_all_rate": rate(current_all, n),
        },
        "stale_evidence_admission": {
            "ref_hit": stale_hit,
            "ref_expected": stale_expected,
            "question_any": stale_any,
            "question_rate": rate(stale_any, n),
        },
        # 全局冲突文档命中率：不是「本题冲突暴露」，只是「终 6 里出现了任一全局 conflict 文档」。
        "global_conflict_doc_hit_rate": {
            "question_any": conflict_any,
            "question_rate": rate(conflict_any, n),
            "conflict_doc_evidence": conflict_doc_evidence,
            "conflict_flag_evidence": conflict_flag_evidence,
        },
        # 题限定冲突暴露：只算本题 stale_refs/current_refs 里的 conflict 文档 + 显式关系对端。
        "question_conflict_exposure": {
            "question_any": q_conflict_any,
            "question_rate": rate(q_conflict_any, n),
            "evidence": q_conflict_evidence,
            "flag_evidence": q_conflict_flag_evidence,
        },
        "crosstalk_builtin_path_domain": {"n": crosstalk_builtin, "N": n, "rate": rate(crosstalk_builtin, n)},
        "out_of_domain_builtin_path_domain": {"n": out_builtin, "N": selected_total, "rate": rate(out_builtin, selected_total)},
        "crosstalk_by_project_id": {"n": crosstalk_project, "N": n, "rate": rate(crosstalk_project, n)},
        "out_of_domain_by_project_id": {"n": out_project, "N": selected_total, "rate": rate(out_project, selected_total)},
        "noise_selected": noise,
        "drop_reasons": dict(sorted(drop_reasons.items())),
        "alias_family_gt": {
            "strict_ref_hit": strict_ref_hit,
            "strict_ref_expected": strict_ref_expected,
            "family_ref_hit": family_ref_hit,
            "family_ref_expected": family_ref_expected,
            "family_extra_refs": family_extra_refs,
        },
    }


def main() -> None:
    export = load(RESULTS / "per-question-export.json")
    scans = {kind: load(RESULTS / f"gov-metrics-{kind}.json") for kind in ("machine", "reference")}
    questions = {q["id"]: q for run in export["runs"] for q in run["questions"]}
    if len(questions) != export["questions"]:
        raise RuntimeError("question IDs differ between manifest runs")

    reference_labels = jsonl(ROOT / "labels/reference-labels.jsonl")
    conflict_docs = {r["doc_path"] for r in reference_labels if r["reference_conflict"]}
    gateable_docs = {r["doc_path"] for r in reference_labels if r.get("stale_gateable")}
    effective_state = {r["doc_path"]: r.get("effective_state") for r in reference_labels}

    corpus = tomllib.loads((ROOT / "seed" / "corpus.toml").read_text(encoding="utf-8"))
    relations = [(r["from_path"], r["to_path"]) for r in corpus.get("relations", [])]

    alias = load_alias_families(ROOT / "gov-bench.db")
    family = alias["family"]

    # 题限定 conflict 文档集合：本题 stale_refs/current_refs 里的 conflict 文档
    # + 它们在显式 conflict 关系里的对端。
    question_conflict_docs: dict[str, set[str]] = {}
    for qid, q in questions.items():
        scoped = set(q["gov"]["stale_refs"]) | set(q["gov"]["current_refs"])
        own = {d for d in scoped if d in conflict_docs}
        relevant = set(own)
        for from_path, to_path in relations:
            if from_path in own:
                relevant.add(to_path)
            if to_path in own:
                relevant.add(from_path)
        question_conflict_docs[qid] = relevant

    candidate_by_ref: dict[str, dict] = {}
    for run in export["runs"]:
        for q in run["questions"]:
            candidate_by_ref[q["id"]] = {c["ref"]: c for c in q["candidates"]}
    ctx = {
        "question_conflict_docs": question_conflict_docs,
        "candidate_by_ref": candidate_by_ref,
        "family": family,
    }

    analysis = {
        "schema_version": "gov-bench-v1-analysis-v2",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "arms": ARMS,
        "definitions": {
            "score_modes": "baseline=baseline_credit_fuse（原 credit fuse，无 Gov 资格门）；gated_baseline=credit_fuse_gated（原 credit fuse + Gov 资格门）；lambda_X=gov_fuse_v0(λ=X)（Gov 资格门 + V0 公式）。baseline→gated_baseline 的差 = 资格门影响；gated_baseline→λ=0 的差 = 公式影响。",
            "current_evidence_recall": "Expected gov.current_refs present in final six; both micro ref recall and question any/all are reported.",
            "stale_evidence_admission": "Any gov.stale_refs document present in final six; primary denominator is current-intent questions unless grouping says otherwise.",
            "global_conflict_doc_hit_rate": "全库口径：终 6 里出现了**任一**全局 conflict 文档（或条目 conflict flag）。**不是本题冲突暴露**——它与题目无关，只说明该轮证据集里有冲突面。",
            "question_conflict_exposure": "题限定口径：只统计本题 gov.stale_refs/gov.current_refs 里的 conflict 文档、以及这些文档在显式 conflict 关系中的对端，进入终 6 的证据条数。",
            "conflict_pair_dual": "pair=显式 conflict 关系两端文档同时进终 6；dual=至少一个旧文档与一个当前实现证据同时进终 6。二者是 A3 双面就绪度。",
            "gt": "Strict document-path match against expect_refs; no alias family mapping.",
            "noise": "Selected non-GT candidate with norm_sim < 0.5.",
            "drop_reasons": "Fuse eligibility drop reasons over admitted candidates; prefilter drops are reported separately.",
            "domain_caveat": "Built-in bench domain is the first path segment of source_ref; for this path-style corpus it mislabels docs/internal as out-of-domain. project_id-based metrics are the corrected cross-project measure.",
        },
        "runs": {},
        "comparisons": {},
        "coverage": {},
        "conflict_pair_admission": {},
        "conflict_pair_admission_focused": {},
        "conflict_dual_sided": {},
        "hard_delete_sensitivity": {},
        "question_rows": [],
    }

    for run in export["runs"]:
        kind = run["manifest_kind"]
        qs = run["questions"]
        analysis["runs"][kind] = {
            "overall": {arm: metric(qs, arm, ctx) for arm in ARMS},
            "by_intent": {},
            "by_case": {},
            "by_reference_state": {},
        }
        for field in ("intent", "case_id", "reference_state"):
            key = "by_intent" if field == "intent" else "by_case" if field == "case_id" else "by_reference_state"
            groups = defaultdict(list)
            for q in qs:
                groups[q["gov"][field]].append(q)
            analysis["runs"][kind][key] = {
                group: {arm: metric(rows, arm, ctx) for arm in ARMS}
                for group, rows in sorted(groups.items())
            }
        s = scans[kind]["fuse_scan"]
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
            "manifest_state_counts": scans[kind]["summary"]["state_counts"],
            "manifest_labels": scans[kind]["summary"]["labels"],
        }

    machine = {q["id"]: q for q in export["runs"][0]["questions"]}
    reference = {q["id"]: q for q in export["runs"][1]["questions"]}
    for arm in ARMS:
        set_changed = order_only = same = 0
        changed_ids = []
        for qid in sorted(machine):
            a = machine[qid]["arms"][arm]["refs"]
            b = reference[qid]["arms"][arm]["refs"]
            if a == b:
                same += 1
            elif set(a) == set(b):
                order_only += 1
                changed_ids.append(qid)
            else:
                set_changed += 1
                changed_ids.append(qid)
        analysis["comparisons"][arm] = {
            "same": same,
            "set_changed": set_changed,
            "order_only": order_only,
            "changed_question_ids": changed_ids,
            "machine": analysis["runs"]["machine"]["overall"][arm],
            "reference": analysis["runs"]["reference"]["overall"][arm],
        }

    current_ids = [qid for qid, q in questions.items() if q["gov"]["intent"] == "current"]
    conflict_ids = [qid for qid, q in questions.items() if q["gov"]["intent"] == "conflict"]
    for run in export["runs"]:
        kind = run["manifest_kind"]
        analysis["conflict_pair_admission"][kind] = {}
        for arm in ARMS:
            admitted = 0
            total = 0
            admitted_ids = []
            for q in run["questions"]:
                docs = {doc_of(ref) for ref in q["arms"][arm]["refs"]}
                for from_path, to_path in relations:
                    total += 1
                    if from_path in docs and to_path in docs:
                        admitted += 1
                        admitted_ids.append({"id": q["id"], "from": from_path, "to": to_path})
            analysis["conflict_pair_admission"][kind][arm] = {
                "admitted": admitted,
                "total": total,
                "rate": rate(admitted, total),
                "instances": admitted_ids,
            }

    for run in export["runs"]:
        kind = run["manifest_kind"]
        analysis["conflict_pair_admission_focused"][kind] = {}
        analysis["conflict_dual_sided"][kind] = {}
        for arm in ARMS:
            admitted = 0
            total = 0
            dual = 0
            instances = []
            for q in run["questions"]:
                if q["gov"]["intent"] != "conflict":
                    continue
                docs = {doc_of(ref) for ref in q["arms"][arm]["refs"]}
                stale_docs = set(q["gov"]["stale_refs"])
                current_docs = set(q["gov"]["current_refs"])
                dual += int(bool(stale_docs & docs) and bool(current_docs & docs))
                for from_path, to_path in relations:
                    if from_path not in stale_docs:
                        continue
                    total += 1
                    if from_path in docs and to_path in docs:
                        admitted += 1
                        instances.append({"id": q["id"], "from": from_path, "to": to_path})
            analysis["conflict_pair_admission_focused"][kind][arm] = {
                "admitted": admitted,
                "total": total,
                "rate": rate(admitted, total),
                "instances": instances,
            }
            analysis["conflict_dual_sided"][kind][arm] = {
                "questions": len(conflict_ids),
                "dual_sided": dual,
                "rate": rate(dual, len(conflict_ids)),
            }

    for sensitivity in ("reference-entry", "reference-doc"):
        payload = load(RESULTS / f"gov-metrics-{sensitivity}.json")
        s = payload["fuse_scan"]
        analysis["hard_delete_sensitivity"][sensitivity] = {
            "conflict_scope": s["conflict_scope"],
            "pool_total": s["pool_total"],
            "admitted_total": s["admitted_total"],
            "prefilter_drops": s["prefilter_drops"],
            "baseline": s["baseline"],
            "gated_baseline": s["gated_baseline"],
            "points": s["points"],
            "drop_audit": s.get("drop_audit", []),
            "coverage": s["coverage"],
        }

    analysis["focused"] = {}
    for kind in ("machine", "reference"):
        qs = [q for q in export["runs"] if q["manifest_kind"] == kind for q in q["questions"]]
        by_id = {q["id"]: q for q in qs}
        analysis["focused"][kind] = {
            "current_intent": {arm: metric([by_id[qid] for qid in current_ids], arm, ctx) for arm in ARMS},
            "conflict_intent": {arm: metric([by_id[qid] for qid in conflict_ids], arm, ctx) for arm in ARMS},
        }

    # ---- 归因拆解：资格门 vs 公式（F1） ----
    attribution = {}
    for kind in ("machine", "reference"):
        cur = analysis["focused"][kind]["current_intent"]
        attribution[kind] = {
            "current_intent_stale_admission": {
                "baseline": cur["baseline"]["stale_evidence_admission"]["question_any"],
                "gated_baseline": cur["gated_baseline"]["stale_evidence_admission"]["question_any"],
                "lambda_0.0": cur["lambda_0.0"]["stale_evidence_admission"]["question_any"],
            },
            "current_intent_current_ref_recall": {
                "baseline": f"{cur['baseline']['current_evidence_recall']['ref_hit']}/{cur['baseline']['current_evidence_recall']['ref_expected']}",
                "gated_baseline": f"{cur['gated_baseline']['current_evidence_recall']['ref_hit']}/{cur['gated_baseline']['current_evidence_recall']['ref_expected']}",
                "lambda_0.0": f"{cur['lambda_0.0']['current_evidence_recall']['ref_hit']}/{cur['lambda_0.0']['current_evidence_recall']['ref_expected']}",
            },
            "overall_current_ref_recall": {
                arm: f"{analysis['runs'][kind]['overall'][arm]['current_evidence_recall']['ref_hit']}/"
                     f"{analysis['runs'][kind]['overall'][arm]['current_evidence_recall']['ref_expected']}"
                for arm in ARMS
            },
        }
    analysis["attribution"] = attribution

    # ---- stale gate 可达区间（F2） ----
    gateable_questions = {}
    for qid in current_ids:
        q = questions[qid]
        gateable = sorted({d for d in q["gov"]["stale_refs"] if d in gateable_docs})
        gateable_questions[qid] = {
            "case_id": q["gov"]["case_id"],
            "stale_refs": list(q["gov"]["stale_refs"]),
            "gateable_stale_refs": gateable,
            "gateable": bool(gateable),
        }
    base_cur = analysis["focused"]["reference"]["current_intent"]
    base_stale_questions = {
        qid for qid in current_ids if reference[qid]["arms"]["baseline"]["stale_hit"] > 0
    }
    gateable_qids = {qid for qid, v in gateable_questions.items() if v["gateable"]}
    lower = len(base_stale_questions - gateable_qids)
    upper = len(base_stale_questions | gateable_qids)
    analysis["stale_gate"] = {
        "gateable_documents": sorted(gateable_docs),
        "effective_state_counts": {
            state: sum(1 for v in effective_state.values() if v == state)
            for state in sorted({v for v in effective_state.values() if v})
        },
        "current_intent_questions": gateable_questions,
        "gateable_current_intent_questions": sorted(gateable_qids),
        "baseline_stale_questions": sorted(base_stale_questions),
        "stale_admission_reachable_range": {
            "min": lower,
            "max": upper,
            "denominator": len(current_ids),
            "note": "门只能命中 gateable 题；min = baseline 命中题去掉全部 gateable 题，max = baseline 命中题 + 全部 gateable 题。",
        },
        "baseline_current_intent": {
            "stale_admission": base_cur["baseline"]["stale_evidence_admission"]["question_any"],
        },
    }

    # ---- 逐题 current-intent 细看（C1/C2 失败分支用） ----
    analysis["current_intent_questions"] = {
        qid: {
            "case_id": questions[qid]["gov"]["case_id"],
            "current_refs": list(questions[qid]["gov"]["current_refs"]),
            "stale_refs": list(questions[qid]["gov"]["stale_refs"]),
            "arms": {
                arm: {
                    "current_hit": reference[qid]["arms"][arm]["current_hit"],
                    "current_expected": reference[qid]["arms"][arm]["current_expected"],
                    "stale_hit": reference[qid]["arms"][arm]["stale_hit"],
                    "gt": reference[qid]["arms"][arm]["gt"],
                }
                for arm in ARMS
            },
        }
        for qid in current_ids
    }

    # ---- 题集覆盖画像（F6/F7） ----
    ref_sets = defaultdict(list)
    for qid in current_ids:
        ref_sets[frozenset(questions[qid]["gov"]["current_refs"])].append(questions[qid]["gov"]["case_id"])
    distinct_sets = [
        {"case_ids": sorted(v), "current_refs": sorted(k)} for k, v in sorted(ref_sets.items(), key=lambda kv: sorted(kv[1]))
    ]
    pool_sizes = sorted({q["pool_size"] for q in questions.values()})
    seed_stats = load(RESULTS / "seed-stats.json")
    total_entries = seed_stats["entries"]
    # current + legacy 题合看：current ref 目标集合有多少个不同取值。
    all_ref_sets = defaultdict(list)
    for qid, q in questions.items():
        if q["gov"]["intent"] in ("current", "legacy"):
            all_ref_sets[frozenset(q["gov"]["current_refs"])].append(f"{q['gov']['case_id']}/{q['gov']['intent']}")
    all_distinct = [
        {"questions": sorted(v), "current_refs": sorted(k)}
        for k, v in sorted(all_ref_sets.items(), key=lambda kv: sorted(kv[1]))
    ]
    analysis["question_coverage"] = {
        "distinct_current_ref_target_sets": len(distinct_sets),
        "distinct_current_ref_target_set_detail": distinct_sets,
        "shared_current_ref_target_cases": [
            d for d in distinct_sets if len(d["case_ids"]) > 1
        ],
        "distinct_current_ref_target_sets_current_and_legacy": len(all_distinct),
        "distinct_current_ref_target_set_detail_current_and_legacy": all_distinct,
        "pool_cap": max(pool_sizes) if pool_sizes else 0,
        "pool_sizes": pool_sizes,
        "seed_entries_total": total_entries,
        "pool_coverage_ratio": rate(max(pool_sizes) if pool_sizes else 0, total_entries),
        "note": "每题候选池 = recall.pool_cap=40（服务端冻结），全库 seed 只有 355 条 entry → 覆盖 ≈11%；绝对 recall 不可外推到全库。",
    }

    # ---- alias 家族敏感性（F4） ----
    alias_candidates = {"total": 0, "alias_true": 0, "by_doc": Counter()}
    for run in export["runs"]:
        if run["manifest_kind"] != "reference":
            continue
        for q in run["questions"]:
            for c in q["candidates"]:
                alias_candidates["total"] += 1
                if c.get("alias"):
                    alias_candidates["alias_true"] += 1
                    alias_candidates["by_doc"][c["doc"]] += 1
    family_scan = load(RESULTS / "gov-metrics-reference-family.json")["fuse_scan"]
    strict_scan = scans["reference"]["fuse_scan"]
    analysis["alias_family"] = {
        "seed_order": "seed/corpus.toml 的 [[files]] 出现顺序 = 摄入顺序 = alias 正典判定顺序",
        "seed_order_sha256": load(RESULTS / "build-summary.json").get("seed_order_sha256"),
        "relations": {
            "alias_total": alias["alias_total"],
            "alias_cross_file": alias["alias_cross_file"],
            "alias_self": alias["alias_self"],
            "alias_self_by_doc": alias["alias_self_by_doc"],
            "alias_cross_pairs": alias["alias_cross_pairs"],
        },
        "candidates": {
            "total": alias_candidates["total"],
            "alias_true": alias_candidates["alias_true"],
            "alias_ratio": rate(alias_candidates["alias_true"], alias_candidates["total"]),
            "alias_true_by_doc": dict(sorted(alias_candidates["by_doc"].items())),
        },
        "auth_penalty": "signals.AuthFor: alias 命中把 auth 折价 ×0.9（formal 1.0→0.9）",
        "families": alias["families"],
        "family_gt_sensitivity": {
            "strict_scan": {
                "baseline": strict_scan["baseline"]["gt_in_final_6"]["n"],
                "points": {str(p["lambda"]): p["gt_in_final_6"]["n"] for p in strict_scan["points"]},
            },
            "family_scan": {
                "baseline": family_scan["baseline"]["gt_in_final_6"]["n"],
                "points": {str(p["lambda"]): p["gt_in_final_6"]["n"] for p in family_scan["points"]},
            },
            "question_level_delta": 0,
            "per_arm_ref_level": {
                arm: {
                    "strict": analysis["runs"]["reference"]["overall"][arm]["alias_family_gt"],
                }
                for arm in ARMS
            },
            "scan_command": "qaq-bench gov-metrics -db gov-bench-v1/gov-bench.db -manifest manifest/gov-manifest-reference.jsonl -conflict-scope preserve -claims modeB -k 20 -concurrency 3",
        },
    }

    for run in export["runs"]:
        for q in run["questions"]:
            for arm in ARMS:
                a = q["arms"][arm]
                analysis["question_rows"].append({
                    "manifest": run["manifest_kind"],
                    "arm": arm,
                    "score_mode": SCORE_MODE[arm],
                    "id": q["id"],
                    "case_id": q["gov"]["case_id"],
                    "intent": q["gov"]["intent"],
                    "reference_state": q["gov"]["reference_state"],
                    "selected": a["selected"],
                    "gt": a["gt"],
                    "current_hit": a["current_hit"],
                    "current_expected": a["current_expected"],
                    "stale_hit": a["stale_hit"],
                    "stale_expected": a["stale_expected"],
                    "conflict_doc_evidence": a["conflict_doc_evidence"],
                    "conflict_flag_evidence": a["conflict_flag_evidence"],
                    "question_conflict_evidence": sum(
                        1 for ref in a["refs"] if doc_of(ref) in question_conflict_docs[q["id"]]
                    ),
                    "out_of_domain_builtin": a["out_of_domain_builtin"],
                    "out_of_domain_by_project_id": a["out_of_domain_by_project_id"],
                    "noise": a["noise"],
                    "refs": a["refs"],
                })

    (RESULTS / "analysis-summary.json").write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (RESULTS / "per-question-metrics.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(analysis["question_rows"][0].keys()))
        writer.writeheader()
        writer.writerows(analysis["question_rows"])

    lines = [
        "# gov-bench-v1 zero-LLM analysis",
        "",
        f"- generated_at: `{analysis['generated_at']}`",
        "- score_mode 三层：`baseline_credit_fuse`（原 credit fuse，无 Gov 资格门）/ `credit_fuse_gated`（原 credit fuse + Gov 资格门）/ `gov_fuse_v0(λ=…)`（Gov 资格门 + V0 公式）。",
        "- GT: strict document path; no alias family mapping.",
        "- `global_conflict_doc_hit_rate` 是全库口径（终 6 出现任一全局 conflict 文档），**不是本题冲突暴露**；题限定口径见 `question_conflict_exposure`。",
        "- Built-in path-domain crosstalk/out-domain is retained for audit but is not a valid cross-project measure for this path-style corpus; use project_id metrics.",
        "",
        "## Overall",
        "",
        "| manifest | arm | score_mode | GT | current ref recall | current q-any | stale admission | global conflict hit | question conflict exposure | noise | project-id out-domain | drops |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["runs"][kind]["overall"][arm]
            lines.append(
                f"| {kind} | {arm} | {m['score_mode']} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_evidence_recall']['ref_hit']}/{m['current_evidence_recall']['ref_expected']} | "
                f"{m['current_evidence_recall']['question_any']}/{m['questions']} | "
                f"{m['stale_evidence_admission']['question_any']}/{m['questions']} | "
                f"{m['global_conflict_doc_hit_rate']['question_any']}/{m['questions']} | "
                f"{m['question_conflict_exposure']['question_any']}/{m['questions']} | "
                f"{m['noise_selected']} | {m['out_of_domain_by_project_id']['n']}/{m['out_of_domain_by_project_id']['N']} | "
                f"{json.dumps(m['drop_reasons'], ensure_ascii=False, sort_keys=True)} |"
            )
    lines += ["", "## Current-intent focus", "", "| manifest | arm | GT | current ref recall | stale doc admission | global conflict hit | question conflict exposure |", "|---|---|---:|---:|---:|---:|---:|"]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["focused"][kind]["current_intent"][arm]
            lines.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_evidence_recall']['ref_hit']}/{m['current_evidence_recall']['ref_expected']} | "
                f"{m['stale_evidence_admission']['question_any']}/{m['questions']} | "
                f"{m['global_conflict_doc_hit_rate']['question_any']}/{m['questions']} | "
                f"{m['question_conflict_exposure']['question_any']}/{m['questions']} |"
            )
    lines += ["", "## Conflict-intent focus", "", "| manifest | arm | GT | global conflict doc evidence | global conflict flag evidence | question conflict exposure |", "|---|---|---:|---:|---:|---:|"]
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["focused"][kind]["conflict_intent"][arm]
            lines.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['global_conflict_doc_hit_rate']['conflict_doc_evidence']} | "
                f"{m['global_conflict_doc_hit_rate']['conflict_flag_evidence']} | "
                f"{m['question_conflict_exposure']['evidence']} |"
            )
    lines += ["", "## Machine vs reference selected-set changes", "", "| arm | same | set changed | order only |", "|---|---:|---:|---:|"]
    for arm in ARMS:
        c = analysis["comparisons"][arm]
        lines.append(f"| {arm} | {c['same']} | {c['set_changed']} | {c['order_only']} |")
    (RESULTS / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "runs": len(export["runs"]),
        "question_rows": len(analysis["question_rows"]),
        "out": "results/analysis-summary.json",
    }))


if __name__ == "__main__":
    main()
