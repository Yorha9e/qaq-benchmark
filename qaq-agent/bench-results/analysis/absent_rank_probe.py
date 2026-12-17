#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B3 重探针：GT 缺席行的候选池排名（零 LLM，只读 + 只发检索查询）。

问题：GT 不进剪枝集的 ~25% 是 top_k 参数问题还是召回方式问题？
方法：对归因出的 gt_absent 行重放 /v1/retrieve（K=100），找 expect_refs 的最优排名：
  rank ≤ 6    —— 在剪枝集范围内（被 min_sim/排序挤出，属参数/排序问题）
  rank 7–20   —— 在 top_k=20 池内被 fuse/budget 剪掉（参数问题，调 top_k/budget 可救）
  rank 21–100 —— top_k=20 截断（调大 top_k 可救，看该 rank 的 sim 是否过 min_sim）
  not_in_response —— 不在 ≤pool_cap 的 RRF 响应里（≠任何深度找不到；旧名 gt_rank>100 曾误导叙事）
重放口径：Mode A/naive 全域无 filter；Mode B 按域 {"project_id": domain} 隔离、多域合并。
保真校验：trace 剪枝 6 条的 (source_ref, sim) 应全部出现在重放 top-100 且 sim 一致。

用法：python bench-results/analysis/absent_rank_probe.py   （qaq-agent/ 下；需 qaqd 8096 + ollama）
输出：bench-results/analysis/absent_rank_probe.json + stdout
"""
import datetime
import json
import os
import urllib.request
from collections import Counter, defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
SERVER = "http://127.0.0.1:8096"
TOKEN = "bench-token"
K_PROBE = 100
MIN_SIM = 0.55
QF = os.path.join(ROOT, "bench-questions", "bench-questions-v0.jsonl")
CONFIGS = {
    "enhanced-modeA": ("bench-results/full-enhanced-modeA.jsonl", "bench-results/traces/full-enhanced-modeA", "global"),
    "enhanced-modeB": ("bench-results/full-enhanced-modeB.jsonl", "bench-results/traces/full-enhanced-modeB", "scoped"),
    "naive-rag": ("bench-results/full-naive-rag.jsonl", "bench-results/traces/full-naive-rag", "global"),
}


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def ref_path(ref):
    return (ref or "").split("#", 1)[0].strip()


def retrieve(query, project=None):
    body = {"query": query, "k": K_PROBE}
    if project:
        body["filter"] = {"project_id": project}
    req = urllib.request.Request(
        SERVER + "/v1/retrieve", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN},
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def hit_ref(h):
    meta = h.get("meta") or {}
    return meta.get("source_ref") or h.get("source_ref") or ""


def gt_rank(hits, exp_paths):
    """expect_refs（path 级）在 hits 里的最优排名（1-based）；未命中返回 None。"""
    best = None
    ranks = []
    for i, h in enumerate(hits, 1):
        if ref_path(hit_ref(h)) in exp_paths:
            ranks.append(i)
            if best is None:
                best = i
    return best, ranks


def trace_pruned(tdir, trace_id):
    p = os.path.join(tdir, trace_id + ".jsonl")
    if not trace_id or not os.path.exists(p):
        return []
    for line in open(p, encoding="utf-8"):
        e = json.loads(line)
        if e.get("kind") == "retrieve":
            return (e.get("fields") or {}).get("hits") or []
    return []


def main():
    # pre-flight：阳性对照 gate（折叠 bug 教训固化，ho_653601a913fb）——
    # 对照不过当轮指标作废（行为校验抓不到"两侧同错"，只有已知阳性能抓）。
    import precheck
    ok, ctrl = precheck.run_controls()
    qs = {q["id"]: q for q in load_jsonl(QF)}
    out = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
           "k_probe": K_PROBE, "min_sim": MIN_SIM,
           "precheck": ctrl, "metrics_valid": ok, "configs": {}}
    if not ok:
        op = os.path.join(ROOT, "bench-results", "analysis", "absent_rank_probe.json")
        os.makedirs(os.path.dirname(op), exist_ok=True)
        with open(op, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("PRECHECK FAILED — metrics_valid=False，本轮数据无效已中止：")
        print(json.dumps(ctrl, ensure_ascii=False)[:600])
        raise SystemExit(1)
    print("precheck: %d/%d 对照通过" % (
        sum(1 for it in ctrl["items"] if "stage_failed" not in it), ctrl["n"]))
    for name, (res_path, tdir, plan) in CONFIGS.items():
        rows = load_jsonl(os.path.join(ROOT, res_path))
        buckets = Counter()
        detail = []
        validate_ok = validate_n = 0
        fold_warnings = []
        for r in rows:
            q = qs.get(r["qid"])
            if not q:
                continue
            exp_paths = {ref_path(x) for x in (q.get("expect_refs") or [])}
            if not exp_paths:
                continue
            ev = {ref_path(x) for x in (r.get("evidence_refs") or [])}
            cit = {ref_path(c.get("source_ref", "")) for c in (r.get("citations") or [])}
            if exp_paths & (ev | cit):
                continue  # 只探 gt_absent 行
            # 重放检索
            if plan == "global":
                pools = [retrieve(q["question"])]
            else:
                doms = r.get("domains") or ([q.get("project_domain")] if q.get("project_domain") else [])
                doms = [d for d in doms if d]
                pools = [retrieve(q["question"], project=d) for d in (doms or [None])]
            # 折叠率警报（折叠 bug 教训固化：folded/pool>20% 即异常签名）
            for p in pools:
                precheck.folded_check(p, "%s:%s" % (name, r["qid"]), fold_warnings)
            # 多域合并（按 sim 归并去重，保序）
            seen, merged = set(), []
            for p in pools:
                for h in p.get("hits") or []:
                    cr = hit_ref(h)
                    if cr and cr in seen:
                        continue
                    if cr:
                        seen.add(cr)
                    merged.append(h)
            merged.sort(key=lambda h: -(h.get("sim") or 0))
            rank, ranks = gt_rank(merged, exp_paths)
            if rank is None:
                # 正名：不在响应里（≤pool_cap 的 RRF 响应），≠"任何深度找不到"——
                # 旧名 gt_rank>100 曾喂出"百名外盲区"错叙事（2026-11-30 纠正）。
                b = "not_in_response"
            elif rank <= 6:
                b = "rank<=6"
            elif rank <= 20:
                b = "rank7-20"
            elif rank <= 50:
                b = "rank21-50"
            else:
                b = "rank51-100"
            buckets[b] += 1
            sim_at = None
            if rank:
                sim_at = merged[rank - 1].get("sim")
            detail.append({
                "qid": r["qid"], "type": r.get("type"), "bucket": b, "rank": rank,
                "all_ranks": ranks[:5], "sim_at_rank": sim_at,
                "pass_min_sim": (sim_at is not None and sim_at >= MIN_SIM),
                "pool": len(merged),
            })
            # 保真校验：trace 剪枝 hits 的 (path, sim) 是否在重放池中
            for th in trace_pruned(tdir, r.get("trace_id")):
                tsim = th.get("sim")
                ok = False
                for h in merged:
                    if ref_path(hit_ref(h)) == ref_path(th.get("source_ref", "")) and abs((h.get("sim") or 0) - (tsim or 0)) < 0.015:
                        ok = True
                        break
                validate_n += 1
                if ok:
                    validate_ok += 1
        found = [d for d in detail if d["rank"]]
        ranks_sorted = sorted(d["rank"] for d in found)
        out["configs"][name] = {
            "absent_rows": len(detail),
            "buckets": dict(buckets),
            "median_rank_of_found": ranks_sorted[len(ranks_sorted) // 2] if ranks_sorted else None,
            "mean_rank_of_found": round(sum(ranks_sorted) / len(ranks_sorted), 1) if ranks_sorted else None,
            "sim_at_rank_pass_min_sim": sum(1 for d in found if d["pass_min_sim"]),
            "validation": {"checked": validate_n, "matched": validate_ok,
                           "rate": round(validate_ok / validate_n, 3) if validate_n else None},
            "folded_warnings": fold_warnings,
            "detail": sorted(detail, key=lambda d: (d["rank"] is None, d["rank"] or 0)),
        }

    op = os.path.join(ROOT, "bench-results", "analysis", "absent_rank_probe.json")
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    for name, r in out["configs"].items():
        print("=" * 60)
        print(name, "| absent_rows:", r["absent_rows"], "| 重放保真:", r["validation"])
        print("  buckets:", r["buckets"])
        print("  found 中位排名:", r["median_rank_of_found"], "| 均值:", r["mean_rank_of_found"],
              "| 该 rank 过 min_sim 的:", r["sim_at_rank_pass_min_sim"])
    print("=" * 60)
    print("written:", op)


if __name__ == "__main__":
    main()
