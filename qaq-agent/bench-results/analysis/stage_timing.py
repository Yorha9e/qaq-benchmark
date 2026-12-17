#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分阶段耗时聚合（离线零 LLM）。

从 full-* traces 的事件时间戳拆阶段（事件 ts = 该阶段完成时刻，相邻差 = 阶段耗时）：
  route_attribution  turn_start → attribution/route   （P1 路由/归属；bench 显式带域时≈0）
  retrieve           → retrieve                       （查询 embedding + 召回 + credit/fuse/剪枝）
  trigger            → trigger/action                 （触发表，纯规则）
  generate           → generate                       （LLM 生成，绝对大头）
  wrapup             → turn_end                       （收尾/落盘）
不完整 trace（无 turn_end，如网关中断 ERR 行）单列计数、不进统计。

用法：python bench-results/analysis/stage_timing.py   （qaq-agent/ 下运行）
输出：bench-results/analysis/stage_timing.json + stdout 表
"""
import datetime
import json
import glob
import os

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
DIRS = {
    "enhanced-modeA": "bench-results/traces/full-enhanced-modeA",
    "enhanced-modeB": "bench-results/traces/full-enhanced-modeB",
    "naive-rag": "bench-results/traces/full-naive-rag",
    "bare-llm": "bench-results/traces/full-bare-llm",
}
STAGES = ["route_attribution", "retrieve", "trigger", "generate", "wrapup", "total"]


def pct(sorted_vals, p):
    if not sorted_vals:
        return None
    k = max(0, min(len(sorted_vals) - 1, int(round(p * (len(sorted_vals) - 1)))))
    return sorted_vals[k]


def stats(vals):
    if not vals:
        return {"n": 0}
    s = sorted(vals)
    return {
        "n": len(s),
        "min": s[0],
        "p50": pct(s, 0.50),
        "p95": pct(s, 0.95),
        "max": s[-1],
        "mean": round(sum(s) / len(s), 1),
    }


def parse_trace(path):
    """返回 {kind: ts}（同 kind 取首现）+ 事件序列。"""
    events = []
    for line in open(path, encoding="utf-8"):
        e = json.loads(line)
        events.append((e.get("kind"), e.get("ts")))
    return events


def stage_deltas(events):
    """按语义阶段算耗时；返回 (deltas dict, complete bool)。"""
    first = {}
    for kind, ts in events:
        if kind and kind not in first:
            first[kind] = ts
    complete = "turn_end" in first and "turn_start" in first
    if not complete:
        return None, False
    t0, t1 = first["turn_start"], first["turn_end"]
    # 锚点：retrieve / trigger(action) / generate 的完成 ts
    at_trg = first.get("trigger", first.get("action"))
    at_gen = first.get("generate")
    out = {}
    # 路由/归属段：turn_start → attribution（无 attribution 事件则并进 retrieve 段起点）
    at_attr = first.get("attribution", first.get("route"))
    if at_attr is not None:
        out["route_attribution"] = at_attr - t0
        retrieve_start = at_attr
    else:
        out["route_attribution"] = None
        retrieve_start = t0
    if "retrieve" in first:
        out["retrieve"] = first["retrieve"] - retrieve_start
        after_retrieve = first["retrieve"]
    else:
        out["retrieve"] = None
        after_retrieve = retrieve_start
    if at_trg is not None:
        out["trigger"] = at_trg - after_retrieve
        after_trigger = at_trg
    else:
        out["trigger"] = None
        after_trigger = after_retrieve
    if at_gen is not None:
        out["generate"] = at_gen - after_trigger
        out["wrapup"] = t1 - at_gen
    # 无 generate 事件（ERR/未完成生成）：不合成，留 None
    out["total"] = t1 - t0
    return out, True


def main():
    report = {}
    for name, rel in DIRS.items():
        tdir = os.path.join(ROOT, rel)
        per_stage = {st: [] for st in STAGES}
        incomplete = 0
        negative = 0
        files = sorted(glob.glob(os.path.join(tdir, "*.jsonl")))
        for f in files:
            deltas, ok = stage_deltas(parse_trace(f))
            if not ok:
                incomplete += 1
                continue
            for st in STAGES:
                v = deltas.get(st)
                if v is None:
                    continue
                if v < 0:
                    negative += 1
                    continue
                per_stage[st].append(v)
        report[name] = {
            "traces": len(files),
            "incomplete": incomplete,
            "negative_dropped": negative,
            "stages": {st: stats(per_stage[st]) for st in STAGES},
        }

    op = os.path.join(ROOT, "bench-results", "analysis", "stage_timing.json")
    os.makedirs(os.path.dirname(op), exist_ok=True)
    with open(op, "w", encoding="utf-8") as f:
        json.dump({**report, "generated_at": datetime.datetime.now().isoformat(timespec="seconds")},
                  f, ensure_ascii=False, indent=1)

    # stdout 表
    for name, r in report.items():
        print("=" * 72)
        print(name, "| traces:", r["traces"], "| incomplete:", r["incomplete"],
              "| negative_dropped:", r["negative_dropped"])
        print("  %-18s %6s %10s %10s %10s %10s %10s" % ("stage", "n", "min", "p50", "p95", "max", "mean"))
        for st in STAGES:
            s = r["stages"][st]
            if s["n"] == 0:
                print("  %-18s %6d %10s" % (st, 0, "-"))
                continue
            print("  %-18s %6d %10d %10d %10d %10d %10.1f" % (
                st, s["n"], s["min"], s["p50"], s["p95"], s["max"], s["mean"]))
    print("=" * 72)
    print("written:", op)


if __name__ == "__main__":
    main()
