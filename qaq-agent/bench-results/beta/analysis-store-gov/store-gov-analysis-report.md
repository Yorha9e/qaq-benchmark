# Store Gov 三轮对照：独立只读复核

> generated_at: 2026-12-01T10:57:34Z | input: `store-gov-per-question.json` | scope: 本机 205 题 / Mode B / 零 LLM

## 1. 总结论

- **保留 baseline Credit Fuse**；`[beta] fuse_v0=false`。
- **冲突继续 preserve/A3**；entry/doc 硬删都判负。
- **Trust 先验没有稳健增量**：全量 GT 题命中不变，但选中 GT 实例 319→308，低相关噪声 58→61。
- **不做广泛答案级复测**；当前样本不足以支持 λ>0 的收益假设。
- Gov 层继续作为审计/观测层，等待 STALE/SUSPECT/UNKNOWN、anchor drift 和 Freshness 样本。

## 2. 总表复现

| arm | GT | 串扰 | 外域 | 噪声 |
|---|---:|---:|---:|---:|
| baseline | 149/164 | 11/169 | 12/1010 | 58/3315 |
| lambda_0.0 | 149/164 | 11/169 | 12/1010 | 56/3315 |
| lambda_0.1 | 149/164 | 11/169 | 12/1010 | 57/3315 |
| lambda_0.2 | 149/164 | 11/169 | 12/1010 | 58/3315 |
| lambda_0.4 | 149/164 | 11/169 | 12/1010 | 58/3315 |
| lambda_0.8 | 149/164 | 10/169 | 11/1010 | 61/3315 |

注：GT/串扰/外域使用有 domain 的 169 题口径；低相关噪声使用全部 205 题口径，与归档指标一致。全 205 题选中证据总数为 1,226，domain 口径为 1,010。

## 3. λ=0 与 λ=0.8 的题级归因

### 3.1 λ=0 的噪声 −2

- `sup_011`：噪声 2→1。
- `sup_023`：噪声 1→0。

结论：λ=0 的收益来自去掉 Credit、只按相似度排序，不是 Trust 先验。

### 3.2 λ=0.8 的变化

- `sup_004`：ΔGT=0，Δ串扰=0，Δ外域=0，Δ噪声=1。
- `sup_013`：ΔGT=0，Δ串扰=0，Δ外域=0，Δ噪声=1。
- `sup_010`：ΔGT=0，Δ串扰=0，Δ外域=0，Δ噪声=1。
- `sup_011`：ΔGT=0，Δ串扰=-1，Δ外域=-1，Δ噪声=0。

- 串扰/外域各 −1 全部来自 `sup_011`，即 22-entry 合成项目中的单题效应。
- **纠正原报告**：`sup_011` 噪声保持 2→2；λ=0.8 的噪声 +3 来自 `sup_004`、`sup_013`、`sup_010`，各 +1。
- `proj-ember` 9 题内部：串扰 6→5，但噪声 10→12，收益与代价同时出现。

## 4. Trust 子集

### 4.1 选中证据构成

#### source_type

| group | baseline selected | λ=0.8 selected | baseline GT | λ=0.8 GT | baseline noise | λ=0.8 noise |
|---|---:|---:|---:|---:|---:|---:|
| chat | 86 | 72 | 14 | 10 | 2 | 2 |
| formal | 423 | 458 | 136 | 143 | 22 | 23 |
| meeting | 152 | 130 | 52 | 47 | 6 | 5 |
| project_doc | 565 | 566 | 117 | 108 | 28 | 31 |

#### alias

| group | baseline selected | λ=0.8 selected | baseline GT | λ=0.8 GT | baseline noise | λ=0.8 noise |
|---|---:|---:|---:|---:|---:|---:|
| alias | 186 | 134 | 52 | 46 | 3 | 2 |
| non_alias | 1040 | 1092 | 267 | 262 | 55 | 59 |

#### scope_fit

| group | baseline selected | λ=0.8 selected | baseline GT | λ=0.8 GT | baseline noise | λ=0.8 noise |
|---|---:|---:|---:|---:|---:|---:|
| 0.4 | 210 | 208 | 0 | 0 | 6 | 6 |
| 0.7 | 38 | 39 | 1 | 1 | 16 | 16 |
| 1.0 | 978 | 979 | 318 | 307 | 36 | 39 |

#### trust

| group | baseline selected | λ=0.8 selected | baseline GT | λ=0.8 GT | baseline noise | λ=0.8 noise |
|---|---:|---:|---:|---:|---:|---:|
| <0.7 | 40 | 19 | 0 | 0 | 2 | 1 |
| >=0.7 | 1186 | 1207 | 319 | 308 | 56 | 60 |

要点：

- λ=0.8 提升 formal 选中量（423→458），但 project_doc/meeting/chat 的 GT 实例分别下降 117→108、52→47、14→10。
- alias GT 实例 52→46；没有 alias 子集收益。
- scope_fit=1.0 的 GT 实例 318→307，噪声 36→39；scope_fit=0.7 只减少 1 条串扰，噪声不变。
- Trust<0.7 的选中证据 40→19，全部是噪声；但高相关低 Trust GT 分母为 0，无法检验恢复能力。
- 没有任何题级子集出现 GT 提升；唯一可见收益是 `proj-ember` 串扰单题。

### 4.2 题级子集

#### primary_domain

| group | N | GT baseline→λ0.8 | 串扰 baseline→λ0.8 | 噪声 baseline→λ0.8 |
|---|---:|---:|---:|---:|
| (none) | 36 | 0→0 | 0→0 | 9→10 |
| confluence | 55 | 53→53 | 0→0 | 7→7 |
| fireflies | 7 | 7→7 | 0→0 | 1→1 |
| github | 11 | 10→10 | 0→0 | 0→0 |
| global | 4 | 0→0 | 0→0 | 10→10 |
| gmail | 7 | 6→6 | 0→0 | 0→0 |
| google_drive | 16 | 14→14 | 0→0 | 7→7 |
| hubspot | 6 | 2→2 | 0→0 | 0→0 |
| jira | 25 | 25→25 | 0→0 | 7→7 |
| linear | 11 | 9→9 | 0→0 | 0→0 |
| proj-beacon | 3 | 3→3 | 2→2 | 1→1 |
| proj-ember | 9 | 9→9 | 6→5 | 10→12 |
| proj-tide | 3 | 2→2 | 3→3 | 4→4 |
| slack | 12 | 9→9 | 0→0 | 2→2 |

#### multi_domain

| group | N | GT baseline→λ0.8 | 串扰 baseline→λ0.8 | 噪声 baseline→λ0.8 |
|---|---:|---:|---:|---:|
| multi | 41 | 39→39 | 0→0 | 1→1 |
| single | 164 | 110→110 | 11→10 | 57→60 |

#### gt_source

| group | N | GT baseline→λ0.8 | 串扰 baseline→λ0.8 | 噪声 baseline→λ0.8 |
|---|---:|---:|---:|---:|
| (no_gt) | 45 | 0→0 | 1→1 | 21→22 |
| chat | 10 | 9→9 | 0→0 | 2→2 |
| chat\|formal | 3 | 3→3 | 0→0 | 0→0 |
| chat\|formal\|meeting\|project_doc | 4 | 4→4 | 0→0 | 0→0 |
| chat\|formal\|project_doc | 3 | 3→3 | 0→0 | 0→0 |
| chat\|project_doc | 1 | 1→1 | 0→0 | 0→0 |
| formal | 25 | 24→24 | 1→1 | 8→8 |
| formal\|meeting | 8 | 7→7 | 3→3 | 2→2 |
| formal\|meeting\|project_doc | 1 | 1→1 | 0→0 | 1→1 |
| formal\|project_doc | 19 | 19→19 | 2→2 | 1→1 |
| meeting | 13 | 13→13 | 1→1 | 3→3 |
| meeting\|project_doc | 6 | 5→5 | 3→2 | 3→5 |
| project_doc | 67 | 60→60 | 0→0 | 17→17 |

#### gt_alias

| group | N | GT baseline→λ0.8 | 串扰 baseline→λ0.8 | 噪声 baseline→λ0.8 |
|---|---:|---:|---:|---:|
| alias | 30 | 28→28 | 0→0 | 1→1 |
| non_alias | 175 | 121→121 | 11→10 | 57→60 |

## 5. 冲突硬删成本

| scope | drop 实例 | GT 实例 | 非冲突连坐 | 受影响题 | 最终失 GT 题 | 家族替代保住 |
|---|---:|---:|---:|---:|---:|---:|
| entry | 19 | 12 | 0 | 10 | 1 | 7 |
| doc | 57 | 32 | 38 | 13 | 5 | 4 |

- entry 最终只掉 `sup_020` 一题；7 题丢掉 GT 实例但由家族替代保住，另 2 题未丢 GT。
- doc 最终掉 5 题：`sup_010`、`sup_011`、`sup_013`、`sup_014`、`sup_020`；38 条非冲突 chunk 连坐是额外成本。
- 硬删还会让冲突伙伴不在剪枝集，`conflictFlag=false`，A3 双面卡片被吞掉，因此 preserve 是唯一生产语义。

## 6. 多域口径差

- 多域题 41/205；多域 Trust 与单项目 Trust 改动了 30 题的选中集合。
- Trust 值变化候选实例 1960/7988；先验平均绝对差 0.4286。
- 多域 λ=0.8：GT 39，噪声 1。
- 单项目 λ=0.8：GT 38，噪声 12。

结论：多域口径不是小差异。若生产 pipeline 只使用单个路由项目，Trust 先参会明显恶化多域题；在路由口径统一前，不应启用 λ>0。

## 7. 零方差与未检验分支

- candidate_total: 7988
- anchor_state_counts: {'resolved': 7988}
- trust_anchor_counts: {'1.000': 7988}
- liveness_state_counts: {'CURRENT': 7988}
- freshness_coverage_counts: {'NOT_COVERED': 7988}
- conflict_candidate_count: 19，conflict_candidate_docs: 2

因此本轮不能外推：STALE/SUSPECT/UNKNOWN、Freshness、anchor drift、大规模冲突、企业真实项目。

## 8. 是否值得答案级复测

**建议：跳过广泛答案级复测。**

理由：

1. 没有题级 GT 提升；
2. 唯一串扰收益来自 22-entry 合成项目单题；
3. 噪声与选中 GT 实例同时恶化；
4. 多域口径差可能主导结果；
5. 关键治理分支零样本/零方差。

若一定要做，只建议预注册一个 `proj-ember` 机制探针，明确它是单项目合成样本，不把它当普遍收益；预期收益上限是串扰 −1，代价是噪声 +2，不值得 LLM 成本。

## 9. 建议下一步

1. 保持 baseline Credit Fuse 与 preserve/A3；
2. Gov 继续做审计和观测；
3. 补 STALE/SUSPECT/UNKNOWN、anchor drift、Freshness 样本；
4. 扩大 conflict 样本；
5. 统一多域题的生产路由口径；
6. 在有明确零 LLM 收益后再考虑答案级子集评测。
