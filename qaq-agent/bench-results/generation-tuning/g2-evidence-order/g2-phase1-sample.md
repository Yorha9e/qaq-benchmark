# G2 Phase 1 分层样本（2026-12-04）

> 规模：24 题（bench205 18 + gov current/stale 6）。  
> 运行：205 题使用 Mode A；gov 使用同一证据顺序单轴。基线 `fuse_desc`，候选 `status_grouped` / `domain_grouped`。

## 分层

| 来源 | 切片 | 数量 |
|---|---|---:|
| bench205 | project_related | 3 |
| bench205 | metadata | 2 |
| bench205 | completeness | 2 |
| bench205 | constrained | 3 |
| bench205 | conflicting_info / A3 | 4 |
| bench205 | negative / abstention | 2 |
| bench205 | global | 2 |
| gov | current / legacy / conflict / abstain | 6 |

## 判定

- 证据 SourceRef 多重集必须完全一致。
- 只统计 `order_applied=true && order_diff_count>0 && action∈{A0,A1}` 的顺序效果题。
- A3 模板题与答案逐字相同题标 `order_no_effect=true`，不进入主效应分母。
- 至少两个确定性主判据改善且无护栏退化才进入 Phase 2。
- token/latency 以 p50、max、总 token 为主，p95 仅披露。
