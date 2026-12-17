#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""205×4 失败归因分析（阶段一·离线零 LLM）。

口径：
- 归因三维度：路由（escalation_ok）× 内容（judge.correct）× 证据链（expect_refs 落点）
- expect_refs 以 path 级匹配（题集侧 283/308 条为纯 path，带 section 的剥到 path 比对）
- loss 桶优先级：unjudgeable > 路由错 > 内容错 > 赢但串扰/引用漂移
- B3（GT 不在剪枝集）是复合桶：trace 只留剪枝后 6 条 + 计数，无法区分
  "top-k 未召回 / min_sim 剔除 / budget 剪掉"——计数字段作方向性证据，逐条归因需重探。

用法：python bench-results/analysis/attribute.py   （在 qaq-agent/ 下运行）
输出：bench-results/analysis/attribution.json + stdout 摘要
"""
import datetime
import json
import glob
import os
from collections import Counter, defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
QF = os.path.join(ROOT, "bench-questions", "bench-questions-v0.jsonl")
RESULTS = {
    "enhanced-modeA": "bench-results/full-enhanced-modeA.jsonl",
    "enhanced-modeB": "bench-results/full-enhanced-modeB.jsonl",
    "naive-rag": "bench-results/full-naive-rag.jsonl",
    "bare-llm": "bench-results/full-bare-llm.jsonl",
}
TRACES = {
    "enhanced-modeA": "bench-results/traces/full-enhanced-modeA",
    "enhanced-modeB": "bench-results/traces/full-enhanced-modeB",
    "naive-rag": "bench-results/traces/full-naive-rag",
    "bare-llm": "bench-results/traces/full-bare-llm",
}


def load_jsonl(p):
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def ref_path(ref):
    return ref.split("#", 1)[0].strip()


def judgeable(row):
    j = row.get("judge") or {}
    return isinstance(j.get("correct"), int)


def unjudgeable_reason(row):
    j = row.get("judge") or {}
    if judgeable(row):
        return None
    if row.get("finish_reason") == "length":
        return "empty_answer(length)"
    if j.get("error"):
        return "judge_error(%s)" % j["error"]
    return "no_judge"


def routing_bucket(expect, actual):
    if expect == actual:
        return "route_ok"
    if expect == "A1" and actual == "A0":
        return "route_ok"  # A1 可接受集 {A1,A0}（high_level 语义由 runner 判，这里兜底）
    if actual == "A0" and expect in ("A2", "A3"):
        return "route_should_ask"       # 该问不问
    if actual == "A0" and expect == "A4":
        return "route_overanswer"       # 不该答却答（fail-closed 破坏）
    if actual == "A0" and expect == "A1":
        return "route_ok"
    if actual in ("A2", "A3", "A4") and expect == "A0":
        return "route_overcautious"     # 弃答过保守
    if actual in ("A2", "A3", "A4") and expect in ("A1", "A2", "A3"):
        return "route_wrong_grade"      # 档位错（问法档错配）
    return "route_other(%s->%s)" % (expect, actual)


def trace_retrieve(tdir, trace_id):
    if not trace_id or not tdir:
        return {}
    p = os.path.join(tdir, trace_id + ".jsonl")
    if not os.path.exists(p):
        return {}
    for line in open(p, encoding="utf-8"):
        e = json.loads(line)
        if e.get("kind") == "retrieve":
            fl = e.get("fields") or {}
            return {
                "pool_size": fl.get("pool_size"),
                "dropped_by_min_sim": fl.get("dropped_by_min_sim"),
                "dropped_by_status": fl.get("dropped_by_status"),
                "pruned_by_budget": fl.get("pruned_by_budget"),
            }
    return {}


def analyze(name, rows, qs, tdir):
    res = {
        "rows": len(rows),
        "unjudgeable": Counter(),
        "infra_err": 0,
        "judge_correct": 0,
        "judge_wrong": 0,
        "escalation_ok": 0,
        "crosstalk_rows": 0,
        "ref_applicable": 0,
        "ref_hit": 0,
        "loss_buckets": Counter(),
        "bucket_qids": defaultdict(list),
        "route_expect_actual": Counter(),
        "route_fail_judge": Counter(),
        "b3_trace_stats": [],
        "gt_landing": Counter(),
        "gt_absent_by_type": Counter(),
        "by_split": defaultdict(lambda: Counter()),
        "by_type_judge": defaultdict(lambda: Counter()),
    }
    for row in rows:
        qid = row["qid"]
        q = qs.get(qid, {})
        split = row.get("split", "?")
        typ = row.get("type", "?")
        m = row.get("metrics") or {}
        j = row.get("judge") or {}
        expect = row.get("expect_action") or "?"
        actual = row.get("action") or m.get("actual_action") or "?"
        # 基础设施事故（网关中断等）先于 unjudgeable 归桶，避免吞进 B7
        if actual == "ERR" or (row.get("error") and not judgeable(row)):
            res["infra_err"] += 1
            res["loss_buckets"]["B0_infra_err"] += 1
            res["bucket_qids"]["B0_infra_err"].append(qid + ":" + (row.get("error") or "")[:60])
            res["by_split"][split]["infra_err"] += 1
            continue
        uj = unjudgeable_reason(row)
        if uj:
            res["unjudgeable"][uj] += 1
            res["loss_buckets"]["B7_unjudgeable"] += 1
            res["bucket_qids"]["B7_unjudgeable"].append(qid)
            res["by_split"][split]["unjudgeable"] += 1
            continue
        jc = j.get("correct") == 1
        if jc:
            res["judge_correct"] += 1
            res["by_split"][split]["judge_correct"] += 1
            res["by_type_judge"][typ]["correct"] += 1
        else:
            res["judge_wrong"] += 1
            res["by_split"][split]["judge_wrong"] += 1
            res["by_type_judge"][typ]["wrong"] += 1
        if m.get("escalation_ok"):
            res["escalation_ok"] += 1
        if m.get("has_crosstalk"):
            res["crosstalk_rows"] += 1
        if m.get("ref_applicable"):
            res["ref_applicable"] += 1
            if m.get("ref_hit"):
                res["ref_hit"] += 1

        rb = routing_bucket(expect, actual)
        res["route_expect_actual"][(expect, actual)] += 1

        # 证据链：expect_refs（path 级）落在 citations / evidence_refs 哪一层
        exp_paths = {ref_path(r) for r in (q.get("expect_refs") or [])}
        ev_paths = {ref_path(r) for r in (row.get("evidence_refs") or [])}
        cit_paths = {ref_path(r) for r in [c.get("source_ref", "") for c in (row.get("citations") or [])]}
        gt_cited = bool(exp_paths & cit_paths)
        gt_in_ev = bool(exp_paths & ev_paths)
        if exp_paths:
            if gt_cited:
                res["gt_landing"]["gt_cited"] += 1
            elif gt_in_ev:
                res["gt_landing"]["gt_in_ev_only"] += 1
            else:
                res["gt_landing"]["gt_absent"] += 1
                res["gt_absent_by_type"][typ] += 1

        # loss 桶（优先级：路由错 > 内容错 > 赢但串扰/引用漂移）
        if rb != "route_ok":
            b = {
                "route_should_ask": "B1_should_ask",
                "route_overanswer": "B1b_overanswer",
                "route_overcautious": "B2_overcautious",
                "route_wrong_grade": "B2b_wrong_grade",
            }.get(rb, "Bx_route_other")
            res["loss_buckets"][b] += 1
            res["bucket_qids"][b].append(qid)
            # 路由错行也记 judge（错档是否伴随内容错）
            res["route_fail_judge"][b + ("_judgeok" if jc else "_judgebad")] += 1
            res["bucket_qids"][b + "_judge" + ("_ok" if jc else "_bad")].append(qid)
        elif not jc:
            if actual == "A0" and exp_paths:
                if gt_cited:
                    b = "B5_cited_gt_but_wrong"
                elif gt_in_ev:
                    b = "B4_gt_in_ev_not_cited"
                else:
                    b = "B3_gt_absent_from_pruned"
            elif actual == "A0":
                b = "B5c_answered_no_refset"  # 无 expect_refs 的作答题判负
            else:
                b = "B6t_grade_ok_but_speech"  # 档位对但话术/内容判负（A1-A4）
            res["loss_buckets"][b] += 1
            res["bucket_qids"][b].append(qid)
            if b == "B3_gt_absent_from_pruned":
                res["b3_trace_stats"].append(
                    dict(qid=qid, **trace_retrieve(tdir, row.get("trace_id")))
                )
        else:
            # 赢
            if m.get("has_crosstalk"):
                res["loss_buckets"]["B6_win_with_crosstalk"] += 1
                res["bucket_qids"]["B6_win_with_crosstalk"].append(qid)
            elif m.get("ref_applicable") and not m.get("ref_hit"):
                res["loss_buckets"]["B8_win_but_ref_miss"] += 1
                res["bucket_qids"]["B8_win_but_ref_miss"].append(qid)
            else:
                res["loss_buckets"]["WIN_clean"] += 1

        # 双面题标注（A3）
        if q.get("type") == "behavior_conflict" or expect == "A3":
            res["bucket_qids"]["A3_rows"].append(qid + ":ds=" + str(j.get("double_sided")) + "|m_ok=" + str(m.get("machine_ok")))

    # B3 trace 汇总
    b3 = res["b3_trace_stats"]
    b3agg = {
        "n": len(b3),
        "with_min_sim_drop": sum(1 for x in b3 if (x.get("dropped_by_min_sim") or 0) > 0),
        "with_budget_cut": sum(1 for x in b3 if (x.get("pruned_by_budget") or 0) > 0),
        "pool_lt_topk20": sum(1 for x in b3 if (x.get("pool_size") or 20) < 20),
        "pool_mean": round(sum(x.get("pool_size") or 0 for x in b3) / len(b3), 1) if b3 else None,
        "min_sim_drop_mean": round(sum(x.get("dropped_by_min_sim") or 0 for x in b3) / len(b3), 2) if b3 else None,
        "budget_cut_mean": round(sum(x.get("pruned_by_budget") or 0 for x in b3) / len(b3), 2) if b3 else None,
    }
    res["b3_trace_agg"] = b3agg
    del res["b3_trace_stats"]

    # 序列化友好
    res["loss_buckets"] = dict(res["loss_buckets"])
    res["route_expect_actual"] = {"%s->%s" % k: v for k, v in res["route_expect_actual"].items()}
    res["route_fail_judge"] = dict(res["route_fail_judge"])
    res["by_split"] = {k: dict(v) for k, v in res["by_split"].items()}
    res["by_type_judge"] = {k: dict(v) for k, v in res["by_type_judge"].items()}
    res["bucket_qids"] = {k: v[:12] for k, v in res["bucket_qids"].items()}  # 样例最多 12
    res["unjudgeable"] = dict(res["unjudgeable"])
    res["gt_landing"] = dict(res["gt_landing"])
    res["gt_absent_by_type"] = dict(res["gt_absent_by_type"])
    res["infra_err_total"] = res["infra_err"]
    res["escalation_ok_rate"] = round(res["escalation_ok"] / max(1, len(rows) - sum(res["unjudgeable"].values()) - res["infra_err"]), 3)
    res["judge_correct_rate"] = round(res["judge_correct"] / max(1, res["judge_correct"] + res["judge_wrong"]), 3)
    res["ref_hit_rate"] = round(res["ref_hit"] / max(1, res["ref_applicable"]), 3)
    return res


def main():
    qs = {q["id"]: q for q in load_jsonl(QF)}
    out = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
           "question_total": len(qs), "configs": {}}
    for name, rel in RESULTS.items():
        rows = load_jsonl(os.path.join(ROOT, rel))
        tdir = os.path.join(ROOT, TRACES[name])
        out["configs"][name] = analyze(name, rows, qs, tdir)

    # 全局：题集 expect_refs 覆盖
    out["expect_refs_coverage"] = {
        "with_refs": sum(1 for q in qs.values() if q.get("expect_refs")),
        "without_refs": sum(1 for q in qs.values() if not q.get("expect_refs")),
    }

    op = os.path.join(ROOT, "bench-results", "analysis", "attribution.json")
    os.makedirs(os.path.dirname(op), exist_ok=True)
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    # stdout 摘要
    for name, r in out["configs"].items():
        print("=" * 60)
        print(name, "| rows:", r["rows"], "| judge_acc:", r["judge_correct_rate"],
              "| route_ok:", r["escalation_ok_rate"], "| ref_hit:", r["ref_hit_rate"],
              "| crosstalk:", r["crosstalk_rows"], "| infra_err:", r["infra_err"])
        print("  unjudgeable:", r["unjudgeable"])
        print("  gt_landing:", r["gt_landing"])
        print("  gt_absent_by_type:", r["gt_absent_by_type"])
        print("  loss buckets:")
        for b, n in sorted(r["loss_buckets"].items(), key=lambda kv: -kv[1]):
            print("    %-32s %3d" % (b, n))
        if r["b3_trace_agg"]["n"]:
            print("  B3 trace:", r["b3_trace_agg"])
        print("  route_fail_judge:", r["route_fail_judge"])
        print("  by split:", r["by_split"])
    print("=" * 60)
    print("written:", op)


if __name__ == "__main__":
    main()
