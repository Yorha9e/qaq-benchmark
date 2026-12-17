#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""阳性对照 pre-flight gate（折叠 bug 教训固化，来自数据分析 session 提案 ho_653601a913fb）。

原理：行为校验（重放 vs 归档）抓不到"两侧同错"的 bug——折叠 bug 期间保真率 100% 就是证明。
已知阳性对照（query 与 GT 的对应关系先验已知）是唯一不依赖比对的检测。

对照构造（零标注）：从 bench.db 抽 N 条**非 alias** 条目（alias 会被正典组去重合法折叠，
不适合做对照；见 ho_653601a913fb 实施细化①），用其 chunk 正文前 120 字直接作 query——
与自身 sim≈1.0，GT 必然命中。

断言链（分级）：响应命中 → qualified → sim-rank≤6。
- 硬失败（metrics_valid=False）：not_in_hits（折叠 bug 签名）/ not_qualified（门槛失守）；
- 软警告（记录不作废）：sim_rank>6——budget=6 剪枝政策挤掉词法冠军是已知行为
  （"在场未用"账），与测量健康无关；fuse=0.6·norm(sim)+0.4·credit 是 sim 主导，
  不用 RRF 序 rank 当门槛（3 路共识会把单路 sim 冠军压到 RRF 后段，实测教训）。

失败语义：任一对照失败 → 返回 metrics_valid=False，调用方必须中止当轮评测并标记无效。

附带检测器：folded/pool > 20% 报警（折叠异常签名；erb_metadata_0061 案发时 folded=13/40）。

用法：
  python bench-results/analysis/precheck.py              # 只跑对照 gate
  （absent_rank_probe.py 在主流程前 import 本模块自动 gate）
"""
import json
import os
import sqlite3
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
DB = os.path.join(ROOT, "bench.db")
CORPUS = os.path.join(ROOT, "bench-corpus", "seed")
SERVER = "http://127.0.0.1:8096"
TOKEN = "bench-token"
CONTROLS_PER_DOMAIN = 2
FOLDED_WARN_RATIO = 0.20
CONTROL_RANK_OK = 6  # 自查询应进池内前 6（≈终 6 条）


def retrieve(query, k=40):
    body = json.dumps({"query": query, "k": k}).encode()
    req = urllib.request.Request(
        SERVER + "/v1/retrieve", data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN},
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def hit_path(h):
    return ((h.get("meta") or {}).get("source_ref") or "").split("#", 1)[0].strip()


def folded_check(resp, label, warnings):
    """folded/pool > 20% 报警（对照与常规查询通用）。"""
    pool = resp.get("pool_size") or len(resp.get("hits") or [])
    folded = resp.get("folded") or 0
    if pool > 0 and folded / pool > FOLDED_WARN_RATIO:
        warnings.append("%s: folded/pool=%.2f (%d/%d) 超阈值 %.0f%%" % (
            label, folded / pool, folded, pool, FOLDED_WARN_RATIO * 100))
    return folded, pool


def build_controls():
    """从 bench.db 抽非 alias 条目建对照集：query=chunk 正文前 120 字，GT=entry path。"""
    con = sqlite3.connect(DB)
    alias_ids = {r[0] for r in con.execute(
        "select from_id from relations where relation in ('alias','duplicate')")}
    rows = list(con.execute(
        "select e.id, e.path, c.text from entries e join chunks c "
        "on c.chunk_id = 'c_' || substr(e.id, 3)"))
    con.close()
    by_domain = {}
    for eid, path, text in rows:
        if eid in alias_ids or not text:
            continue
        dom = path.split("/")[0]
        by_domain.setdefault(dom, []).append((eid, path, text))
    controls = []
    for dom in sorted(by_domain):
        for eid, path, text in by_domain[dom][:CONTROLS_PER_DOMAIN]:
            controls.append({"id": eid, "path": path, "query": text[:120], "domain": dom})
    return controls


def run_controls():
    """跑阳性对照。返回 (metrics_valid, report)。"""
    controls = build_controls()
    report = {"n": len(controls), "items": [], "warnings": [], "metrics_valid": True}
    if len(controls) < 3:
        report["metrics_valid"] = False
        report["items"].append({"stage_failed": "control_set_empty", "n": len(controls)})
        return False, report
    for c in controls:
        item = {"id": c["id"], "path": c["path"], "domain": c["domain"]}
        try:
            resp = retrieve(c["query"])
        except Exception as e:  # 网关/服务不可达同样判无效
            item["stage_failed"] = "retrieve_error:%s" % e
            report["items"].append(item)
            report["metrics_valid"] = False
            continue
        folded, pool = folded_check(resp, "control:" + c["domain"], report["warnings"])
        hits = resp.get("hits") or []
        rank = None
        qual = None
        sim = None
        for i, h in enumerate(hits, 1):
            if hit_path(h) == c["path"]:
                rank = i
                qual = (h.get("meta") or {}).get("qualified")
                sim = h.get("sim")
                break
        # 终 6 条代理：客户端 fuse=0.6·norm(sim)+0.4·credit 是 sim 主导，
        # 对照条目（active、credit 不垫底）按 sim 排序 ≤6 即认为会进终剪枝集。
        # 不用 RRF 序 rank≤6 当门槛——3 路共识会把单路 sim 冠军压到 RRF 后段（实测教训）。
        sim_rank = None
        if rank is not None:
            sim_sorted = sorted(hits, key=lambda h: -(h.get("sim") or 0))
            for i, h in enumerate(sim_sorted, 1):
                if hit_path(h) == c["path"]:
                    sim_rank = i
                    break
        item.update({"rank": rank, "sim_rank": sim_rank, "sim": sim,
                     "qualified": qual, "folded": folded, "pool": pool})
        # 分级判定：not_in_hits / not_qualified = 测量故障（硬失败，作废当轮——
        # 折叠 bug 的签名就是 not_in_hits）；sim_rank>6 = 剪枝压力（软警告——
        # budget=6 挤掉词法冠军是已知政策行为（"在场未用"账），不作废指标）。
        if rank is None:
            item["stage_failed"] = "not_in_hits"
        elif not qual:
            item["stage_failed"] = "not_qualified"
        elif sim_rank is not None and sim_rank > CONTROL_RANK_OK:
            item["warn"] = "sim_rank>6(剪枝压力)"
        if "stage_failed" in item:
            report["metrics_valid"] = False
        report["items"].append(item)
    return report["metrics_valid"], report


if __name__ == "__main__":
    ok, rep = run_controls()
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    print("metrics_valid:", ok)
    raise SystemExit(0 if ok else 1)
