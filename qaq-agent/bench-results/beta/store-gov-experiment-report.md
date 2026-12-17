# Store Governance Adapter 对照实验报告（2026-12-01）

> **目标**：在同一批召回候选上，验证“治理资格门 + Trust 先验”相对现有 Credit Fuse 是否有增量。
> **范围**：本机 `bench.db` + 205 题 + Store 治理投影；不是企业生产试点。
> **结论**：**保留 baseline Credit Fuse，`[beta] fuse_v0=false`；Gov 层先定位为审计/观测层。** 冲突保留（preserve）是唯一可考虑的生产语义，但当前语料下 Gov 资格门是 no-op，Trust 先验无稳健增量。

## 1. 实验设计

### 1.1 被测机制

```text
同一召回候选池（beta 准入门，admitted=7,988）
  ├─ baseline_credit_fuse：0.6·norm_sim + 0.4·credit，无 Gov 资格门
  ├─ credit_fuse_gated：加 Gov 资格门，仍用 Credit Fuse
  └─ gov_fuse_v0(λ)：Gov 资格门 + norm_sim + λ·(2·trust−1)
```

- 205 题，Mode B，k=20，并发 3，零 LLM。
- 所有臂共用同一候选池、同一预筛、同一 context_budget=6。
- **baseline 不是 legacy 归档 baseline**：legacy 门只收 3,729 条，本实验所有臂都在 beta 门的 7,988 条上。

### 1.2 Store Governance Adapter

只读投影现有 SQLite 治理事实，不模拟 Git：

- 13,856 entries / 1,638 relations / 8,825 distinct doc paths；
- 8,823 CURRENT、2 CONFLICT（全库仅 1 条 conflict 关系 / 2 个 entry）；
- Trust 可计算 8,825/8,825；
- Freshness 0/8,825，全部显式 `NOT_COVERED`；
- alias 文档 1,539；
- 快照摘要：`journal_mode=wal`、`wal_bytes=0`，工具给出保守警告；实际 entries/relations 与上一轮一致，未发现少读。

### 1.3 三种 conflict 口径

| 口径 | 行为 | 用途 |
|---|---|---|
| **preserve** | conflict 不作为 drop reason，冲突双方保留，交给 A3 双面逻辑 | **目标生产语义**，已同步到 pipeline |
| entry | 只删 `hit.Meta.Conflict=true` 的条目 | 条目级硬删对照 |
| doc | manifest 文档级 CONFLICT 整篇剔除 | 文档级连坐敏感性对照 |

## 2. 结果

### 2.1 Preserve（目标生产语义）

| score_mode | λ | GT 进终 6 | 串扰题率 | 证据外域率 | 低相关噪声进入率 |
|---|---:|---:|---:|---:|---:|
| baseline_credit_fuse | — | 149/164 | 11/169 | 12/1010 | 58/3315 |
| credit_fuse_gated | — | **149/164** | **11/169** | **12/1010** | **58/3315** |
| gov_fuse_v0 | 0.0 | 149/164 | 11/169 | 12/1010 | **56/3315** |
| gov_fuse_v0 | 0.1 | 149/164 | 11/169 | 12/1010 | 57/3315 |
| gov_fuse_v0 | 0.2 | 149/164 | 11/169 | 12/1010 | 58/3315 |
| gov_fuse_v0 | 0.4 | 149/164 | 11/169 | 12/1010 | 58/3315 |
| gov_fuse_v0 | 0.8 | 149/164 | **10/169** | **11/1010** | **61/3315** |

**解读**：
- preserve 下 Gov 资格门 **drop=0**，baseline 与 gated 逐题集合完全相同 → 当前语料上资格门是 no-op。
- GT 进终 6 对所有 λ 恒为 149，无增益也无损失；但选中 GT 实例 319→308，formal 选中 GT 136→143，project_doc/meeting/chat 分别 117→108、52→47、14→10。
- λ=0.8 的串扰/外域各少 1，全部来自 `sup_011` 一题一条证据（global 文档被降权，换成项目内 INDEX）；**该题噪声保持 2→2**。
- λ=0.8 的噪声 +3 来自 `sup_004`、`sup_013`、`sup_010`，各 +1；不是 `sup_011`。
- λ=0 的噪声 −2 来自 `sup_011` 和 `sup_023`，是“丢掉 credit、只按相似度排”的公式效应，不是 Trust 先验的功劳。
- 排序 churn 很大（λ=0.8：106 题变化，其中 78 题集合变化），但 4 个聚合指标分辨率不足以辨认 ±1/±3 条证据的差异。

### 2.2 Entry / Doc 硬删对照

| 口径 | drop 实例 | 去重 ref | 去重 doc | 受影响题 | GT 实例被丢 | baseline GT | gated GT |
|---|---:|---:|---:|---:|---:|---:|---:|
| preserve | 0 | 0 | 0 | 0 | 0 | 149/164 | 149/164 |
| entry | 19 | 2 | 2 | 10 | 12 | 149/164 | **148/164** |
| doc | 57 | 10 | 2 | 13 | 32 | 149/164 | **144/164** |

- entry 的 12 个 GT 实例只造成 **1 题**命中率下降（`sup_020`）：10 题中 7 题丢掉 GT 实例但由家族替代保住，另 2 题未丢 GT。
- doc 的 57 条中有 38 条是同文档非冲突 chunk 连坐，额外造成 4 题 GT 损失；最终掉 5 题：`sup_010`、`sup_011`、`sup_013`、`sup_014`、`sup_020`。
- 硬删冲突还会让冲突伙伴不在剪枝集，`conflictFlag=false`，**A3 双面卡片被吞掉**。这是不能用硬删的根本原因。

## 3. 结论

1. **保留 baseline Credit Fuse**：三个口径下 baseline 都是最优或并列最优。
2. **冲突走 preserve/A3，不走硬删**：entry/doc 硬删都会丢 GT，且与生产 A3 语义冲突。
3. **Trust 先验替换 credit 无稳健增量**：在本语料、164 题、4 个聚合指标的分辨率下无可测收益；不能外推为“Trust 无用”或“治理信号无价值”。
4. **Gov 层先作审计/观测层**：当前可观测的是冲突、权威、别名、覆盖度与快照完整性；Freshness、Liveness 漂移、anchor 差异在本语料上不可观测。
5. **保持 `[beta] fuse_v0=false`**：preserve 语义已落地 pipeline，但默认关闭；未来启用前必须补更有区分度的治理样本。
6. **跳过广泛答案级复测**：没有题级 GT 提升，唯一串扰收益来自 22-entry 合成项目单题，且噪声与选中 GT 实例同时恶化。

## 4. 本轮未检验的分支

- STALE / SUSPECT / UNKNOWN：0 样本；
- Freshness：全部 `NOT_COVERED`；
- anchor 差异：候选 7,988/7,988 全 resolved，Trust.anchor 恒 1.0；
- 中性审计：未治理覆盖组 N=0，空集未检验；
- 高相关低 Trust 恢复率：分母 0，无适用样本；
- 人工标签：12 条均属 git 语料，与 store manifest 0 匹配；
- **多域口径差**：41/205 题为多域；多域 Trust 与单项目 Trust 改动 30 题选中集合，1,960/7,988 个候选 Trust 值变化，先验平均绝对差 0.4286。多域 λ=0.8 为 GT 39、噪声 1；单项目 λ=0.8 为 GT 38、噪声 12。路由口径统一前不应启用 λ>0。

## 5. 下一步达到“可测治理排序”的最小条件

1. 补 STALE/SUSPECT/UNKNOWN 真实样本；
2. 补 drifted/unresolved anchor 样本；
3. 非 Git 文档通过 Manifest 提供 Freshness/Liveness；
4. 扩大 conflict 样本，避免 1 条关系决定结论；
5. 增加题级 diff 输出，区分集合变化与纯顺序变化；
6. 在有明确零 LLM 收益后，再跑答案级子集评测。

## 6. 产物与验证

- Adapter：`internal/gov/store.go`、`internal/store/{store,entries,snapshot}.go`、`cmd/qaq-gov collect-store`。
- 扫描：`internal/bench/gov_probe.go` 的 `preserve|entry|doc`、drop audit、查询感知 Trust。
- 生产管道：`internal/pipeline/pipeline.go` preserve + A3 保护。
- 结果：
  - `bench-results/beta/store-gov-preserve-{metrics,fuse-scan}.{json,md}`
  - `bench-results/beta/store-gov-entry-{metrics,fuse-scan}.{json,md}`
  - `bench-results/beta/store-gov-doc-{metrics,fuse-scan}.{json,md}`
  - 修正前留档：`store-gov-pre-fix-*`
- 独立分析回执：`ho_0b38f9204233`；产物在 `bench-results/beta/analysis-store-gov/`（报告、摘要、205 题×3 scope 明细、复现脚本）。
- 审查：code-critic 两轮 + code-reviewer 两轮，最终 **P0/P1=0**；三轮产物可逐位复现。
- 验证：`go build ./...`、`go test -count=1 ./...`、`go vet ./...`、相关包 `-race` 全绿。
