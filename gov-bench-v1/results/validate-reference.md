# Beta Gov Benchmark Extension

- schema_version: gov-v2
- scope: local_git
- documents: 31

## 覆盖类（n/N）

| metric | n/N | rate |
|---|---:|---:|
| Timeline 项目覆盖率 | 1/1 | 1.0000 |
| anchor_commit 绑定率 | 31/31 | 1.0000 |
| Trust 可计算率 | 31/31 | 1.0000 |
| Freshness 可计算率 | 31/31 | 1.0000 |
| Liveness 已检查率 | 31/31 | 1.0000 |
| NOT_COVERED 占比 | 0/31 | 0.0000 |
| UNKNOWN 占比 | 30/31 | 0.9677 |
| 结果 gov 块覆盖率 | 0/0 | null |
| 逐证据 Trust 覆盖率 | 0/0 | null |
| 逐证据 Freshness 覆盖率 | 0/0 | null |
| 逐证据 Liveness 覆盖率 | 0/0 | null |
| 逐证据 Fuse 覆盖率 | 0/0 | null |

## 人工标签质量类（n/N）

| known-stable 命中 | 0/1 | 0.0000 |
| known-stale 命中 | 0/2 | 0.0000 |
| STABLE 误标率 | 0/1 | 0.0000 |
| STALE 漏判率 | 2/2 | 1.0000 |
| SUSPECT 精确率 | 0/0 | null |

## 状态分布
- NOT_COVERED: 0
- UNKNOWN: 30
- CURRENT: 1
- STABLE: 0
- SUSPECT: 0
- STALE: 0
- CONFLICT: 0

## 口径与边界（避免误读）

- **baseline 标签**：`baseline_credit_fuse` = 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**；
  它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`）。两者不可混称。
- 人工标签对照：matched=3（其余见上表）。
- 结果级覆盖度（结果 gov 块 / 逐证据 Trust·Freshness·Liveness·Fuse）本轮全为 **0/0** →
  **本轮未注入 -results**（结果级覆盖度**未检验**，不是「质量为 0」）。
- manifest 的 Trust 是**静态审计值**（trust_basis=`static-audit`：query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描使用**条目级 + 查询级**重算的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。

> 原 benchmark 硬护栏（gt_cited/gt_absent/在场未用/串扰/外域/machine_ok/B5/延迟/token）口径未修改；本报告只增加 gov 命名空间字段与分组。
