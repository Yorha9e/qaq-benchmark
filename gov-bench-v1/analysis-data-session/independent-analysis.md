# gov-bench-v1 独立数据分析

> generated_at: 2026-12-01T15:31:33Z | 数据源：`gov-bench-v1/report.md`、`results/per-question-export.json`、`results/per-question-metrics.csv`、`results/analysis-summary.json`
> 范围：17 题小样本、零 LLM、机制验证；不修改已有产物，不代表企业级结论。

## 1. 总结论

这轮最有价值的不是得到一个可用的 λ，而是把失败定位清楚了：

1. **当前证据召回失败主要发生在 Fuse 之前**：7 道 current-intent 题共有 13 个当前证据文档目标，其中 4 个在预筛后就不在候选集里；其余 9 个里 baseline 只选中 7 个。
2. **λ>0 会系统性挤压 NOT_COVERED 的代码证据**：λ=0.8 时 current 证据命中从 7/13 降到 0/13。不是 Trust 没用，而是当前 Trust 先验只奖励已治理文档，代码/ schema/config 反而保持中性，形成覆盖偏差。
3. **preserve 语义不应抹掉 SUSPECT/CONFLICT 状态**：当前实现把文档级 SUSPECT/CONFLICT 按条目 active 映射为 CURRENT，导致 effective SUSPECT=0、effective CONFLICT=0。preserve 应该只表示“不硬删”，不应该表示“状态消失”。
4. **A3 就绪度仍然不足**：reference 的 dual 在 λ≥0.4 从 1/2 降到 0/2；高 λ 会把当前实现侧证据挤出去。
5. **Freshness 可以作为复核优先级，但本轮没有检验它对 Fuse 的价值**：代码/schema/config 全部 NOT_COVERED，Freshness 也未进 Fuse。
6. **不建议做答案级复测**：应先修当前证据召回、状态建模和冲突双面检索，再谈排序参数。

## 2. 当前证据失败解剖

### 2.1 量化：预筛损失 vs 排序损失

7 道 current-intent 题：

| 指标 | 数量 |
|---|---:|
| 当前证据文档目标 | 13 |
| 预筛后仍在候选集 | 9 |
| 预筛后已缺失 | 4 |
| baseline 选中 | 7 |
| λ=0.8 选中 | 0 |

缺失的 4 个目标全部集中在 C1/C2：

- C1：`internal/app/app.go`、`internal/logic/message/http.go`；
- C2：`internal/app/app.go`、`internal/router/interceptors.go`。

### 2.2 C1：资格门把唯一的代码命中挡掉了

对 `gov_C1_current` 直接重放服务端检索：

- 原始 hits=40，pool=40；
- `internal/app/app.go#~5` 在原始命中中；
- `sim=0.4955`；
- `matched_by=['time']`；
- `qualified=false`；
- `internal/logic/message/http.go` 未出现在原始 hits。

因此 C1 的失败不是 Fuse 排序，而是：

```text
代码证据没有获得有效通道资格 → 预筛剔除 → 终 6 只剩文档
```

资格门确实能把 STALE 文档从 5/7 压到 4/7、λ=0 压到 3/7，但 C1 去掉旧文档后没有当前代码证据补位，只是被其他文档填充。

### 2.3 C2：混合失败

对 `gov_C2_current` 直接重放：

- `internal/router/interceptors.go#~27`：`sim=0.5003`，`matched_by=['time']`，`qualified=false`；
- `internal/router/interceptors.go#~1`：`sim=0.4003`，`qualified=false`；
- `internal/middleware/jwt.go#~1`：`sim=0.5010`，`matched_by=['title']`，`qualified=true`；
- `internal/middleware/jwt.go#~5`：`sim=0.4525`，`qualified=true`；
- `internal/app/app.go` 未出现在原始 hits。

预筛后只剩 `jwt.go` 两个 chunk 进入候选，但它们的归一化相关性只有 0.2234 和 0，最终排在大量文档之后。

所以 C2 是三类问题叠加：

1. app.go 没召回；
2. interceptors.go 召回但不合格；
3. jwt.go 合格但相关性归一化后过低，且 Trust/NOT_COVERED 无法加分。

## 3. λ 退化的真正原因：覆盖偏差

reference manifest 下：

- 文档：已治理，Trust=1.0，λ>0 获得正先验；
- 代码/schema/config：`NOT_COVERED`，Trust 不可计算，先验恒 0。

因此 λ 越大，文档相对代码的加分越大。结果是：

| arm | current ref recall | current GT | noise |
|---|---:|---:|---:|
| baseline | 7/13 | 5/7 | 0 |
| λ=0 | 7/13 | 5/7 | 0 |
| λ=0.2 | 6/13 | 5/7 | 4 |
| λ=0.4 | 4/13 | 4/7 | 5 |
| λ=0.8 | 0/13 | 0/7 | 7 |

这不是“Trust 信号无效”，而是**把 Trust 先验跨覆盖 cohort 直接相加**造成的系统偏差。

下一轮如果仍要测 Trust，应该至少满足以下之一：

- 只在相同覆盖 cohort 内比较；
- Trust 只做同分/近似同分 tie-breaker；
- 不使用正先验，只测试低 Trust 负向降级；
- 给当前实现证据独立的 `current_fact` 信号，而不是靠 Trust 补救。

## 4. 资格门边界与状态建模问题

### 4.1 可达区间

7 道 current-intent 题中只有 C1/C6 的旧文档是 STALE 且可被 stale gate 命中。其余旧文档是 SUSPECT/CONFLICT，preserve 下被映射为 CURRENT。

因此 current-intent stale admission 的理论可达区间是：

```text
[3/7, 5/7]
```

实测：

```text
baseline 5/7 → gated 4/7 → λ=0 3/7
```

资格门已经接近当前状态建模下的下界，继续调 λ 不可能突破。

### 4.2 preserve 不应抹掉状态

当前 effective 分布：

```text
CURRENT 257 / NOT_COVERED 106 / STABLE 6 / STALE 50
CONFLICT 0 / SUSPECT 0
```

原因是 preserve 把文档级 CONFLICT/SUSPECT 都按条目 status 映射为 CURRENT。

这会把“存在冲突但先保留”误写成“内容当前有效”，导致 C2/C7 的 suspect/conflict 文档仍被当 CURRENT 使用。

建议 V2 拆成：

```text
liveness_state: CURRENT | STALE | UNKNOWN | ...
suspect_flag: true | false
conflict_flag: true | false
drop_policy: preserve | entry | doc
```

preserve 只控制 drop policy，不覆盖 liveness/suspect/conflict 状态。

## 5. A3 双面就绪度

A3 需要旧文档侧和当前实现侧同时进入终 6。本轮 reference：

| arm | pair | dual |
|---|---:|---:|
| baseline | 0/5 | 1/2 |
| λ=0 | 2/5 | 1/2 |
| λ=0.1 | 1/5 | 1/2 |
| λ=0.2 | 1/5 | 1/2 |
| λ=0.4 | 0/5 | 0/2 |
| λ=0.8 | 0/5 | 0/2 |

关键案例：

- middleware 冲突题始终没有把 `app.go/jwt.go/interceptors.go` 当前实现侧完整送入终 6；
- CORS 冲突题在 λ=0/0.1/0.2 还能保留 `cors.go`，λ≥0.4 后当前实现侧被挤出去。

因此不能靠增大 Trust 权重解决 A3。需要冲突感知的双面检索/槽位保留：

- 检测到 conflict intent 或显式 conflict 关系时，分别检索旧文档侧和当前实现侧；
- 至少保留每侧一个证据槽；
- 用 pair/dual 作为验收，不看全局 conflict hit。

## 6. Freshness 观察

reference 文档的 commit distance 与参考标签：

| 文档 | 参考标签 | distance |
|---|---|---:|
| README | STALE | 60 |
| STUB_AND_MEDIA_AUDIT | STALE | 20 |
| DATABASE_DESIGN | STALE/CONFLICT | 61 |
| DECOUPLED | SUSPECT/CONFLICT | 61 |
| FRONTEND_HANDOFF | SUSPECT/CONFLICT | 6 |
| COMPLETE_WHITEPAPER | SUSPECT | 1 |
| TECH_STACK | SUSPECT | 61 |
| TECH_SELECTION | SUSPECT | 61 |
| VULNERABILITIES | SUSPECT | 61 |
| DEEP_AUDIT | STABLE | 19 |

观察：

- distance≥50 的 6 篇全是 STALE/SUSPECT，没有 STABLE；
- 但 distance=19 是 STABLE，distance=20 是 STALE，边界非常近；
- distance=1/6 也存在 SUSPECT。

所以 Freshness 适合做：

- 复核优先级；
- 风险提示；
- 触发 Liveness 检查；

不适合单独做：

- 硬 STALE 判定；
- 大权重 Fuse 修正；
- 跨项目统一阈值。

本轮 Freshness 未进 Fuse，代码/schema/config 也未覆盖，因此不能得出 Freshness 排序收益结论。

## 7. Alias 与领域指标问题

### 7.1 Alias

- 53 条 alias，24 条跨文件；
- 形成 6 成员文档家族和 7 成员代码家族；
- family 口径把 ref 命中从 28/47 抬到 39/35；
- 题级 GT 不变，但 ref 级明显虚高。

建议：

- 正文继续使用严格路径 GT；
- V2 benchmark 禁用跨文件自动 alias，或要求人工确认；
- 不允许 alias 家族把“选了 cors.go”算成“命中 app.go”。

### 7.2 领域指标

built-in `docs/internal` 路径域导致串扰/外域 100%，按 `project_id` 纠正后为 0/102。

建议：

- 路径型语料使用 project_id 判域；
- built-in 路径域仅保留作审计，不作质量结论。

## 8. 样本边界

- 17 题、7 case；
- 候选池 cap=40，只覆盖全库约 11%；
- current ref 目标只有 5 个不同集合，C3/C4/C5 不独立；
- 单项目，串扰分支不适用；
- 没有 LLM 答案级评测；
- machine manifest 的 λ 各点完全相同，因为 30 UNKNOWN + 代码 NOT_COVERED，先验恒 0。

因此本轮不能外推企业收益或确定最优 λ。

## 9. 下一步建议

### P0：先修当前证据召回

- C1/C2 中题面明确点名的代码文件，应通过路径/实体/标题精确匹配获得资格；
- 统计 `current_ref_candidate_rate`，先确保当前事实证据进入候选；
- 不允许用 Fuse 参数修复预筛缺失。

### P0：拆开状态与 drop policy

- preserve 只控制是否硬删；
- SUSPECT/CONFLICT 状态保留；
- CONFLICT 触发 A3，不触发普通 stale gate；
- SUSPECT 触发复核/保留作答，不映射 CURRENT。

### P1：冲突双面检索

- conflict intent 下分别检索旧文档侧和当前实现侧；
- 保留双面槽位；
- 用 pair/dual 验收。

### P1：Freshness 独立实验

- 只做复核优先级和风险分簇；
- 补代码/schema/config 的 Git 覆盖；
- 不直接进 Fuse。

### P2：Trust 后续实验

- 保持 λ=0；
- 如需测试，只在同覆盖 cohort 内或做 tie-breaker；
- 不使用跨 cohort 正先验。

### P2：Alias/领域口径

- benchmark 禁用跨文件自动 alias；
- 路径型语料改用 project_id 判域。

## 10. 是否值得答案级复测

**不值得现在做。**

理由：

- 当前证据有 4/13 在 Fuse 前缺失；
- λ>0 已证明会挤压当前实现证据；
- SUSPECT/CONFLICT 状态被 preserve 抹掉；
- A3 dual 在高 λ 下归零；
- Freshness 尚未真正进入实验。

应先完成 P0 两项，再跑零 LLM 复测；只有 current ref candidate rate 和 pair/dual 都改善后，才考虑答案级评测。

---

## 11. 重要范围纠正：实际知识库不含代码（2026-12-01 更新）

用户指出：实际知识库主要包含文档、会议、Issue、PR 等文本知识，不包含代码。gov-bench-v1 为了验证“文档是否落后于实现”，把代码/schema/config 作为当前事实源 seed 进候选集，才产生了“代码证据 vs 文档证据”的取舍。

因此需要收窄前面的结论：

- `[correction]` C1/C2 的代码召回失败不能直接视为产品缺陷；它首先是 benchmark 期望了产品并不拥有的证据类型。
- `[correction]` λ>0 挤压 NOT_COVERED 代码证据的现象，部分来自 benchmark 人为制造的 coverage cohort 差异；不能直接外推到文档-only 知识库。
- `[fact]` 仍然成立的是：preserve 不应抹掉 SUSPECT/CONFLICT；跨覆盖 cohort 的 Trust 正先验可能产生偏差；A3 需要双面证据；Freshness 更适合复核优先级；alias/路径域口径需要修正。

面向真实产品，gov-bench-v2 应改为文档-only：

- 当前证据来自最新文档、发布说明、ADR、迁移文档、API 文档等；
- 代码只作为离线 ground truth，不进入知识库候选；
- 当只有 STALE/SUSPECT 文档、没有当前文档时，正确动作是保留作答、澄清或 fail-closed，而不是期待代码证据补位；
- 核心指标改为 `current_doc_available`、`stale_doc_admission`、`abstention_correctness`、`conflict_doc_pair/dual`；
- Trust 仍保持 λ=0，直到文档-only 实验证明有稳定收益。

因此本轮最稳健的结论是：**先修状态建模和文档-only benchmark，不要再把代码召回失败当成 Fuse 参数问题。**
