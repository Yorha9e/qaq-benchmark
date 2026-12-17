# gov-bench-v2 机制问询回复：非泄漏策略、实体可用性与冲突双面检索

> generated_at: 2026-12-02T02:19:20Z
> 关联：`ho_73b0fbf48843`、`ho_9852445d5111`、`ho_77a5f64671b1`
> 范围：只做离线分析；文档-only、prompt=gen-v2、credit 公式不变、cap 20/40、Trust λ=0、fuse_v0=false。
> 机器结果：`inquiry-results/mechanism-inquiry-results.json`、`policy-variants.csv`、`retrieval-mechanisms.csv`、`run-summary.json`。
>
> **历史原型提示（2026-12-02 收口）**：本文的“18/18 可部署”与 relation 级 5/5 已在评审中撤回。当前口径以 `gov-bench-v2/SLOT-SHADOW-施工记录.md` 与 `gov-bench-v2/results/slot-shadow.md` 为准：relation 级 A3 action 5/5、identity/dual/deliverable 4/5，Q14 为 `A3_NOT_READY`。

## 0. 总结论

1. **不使用题集真值时，10 题差距可以拆解，但不是单靠一个规则消掉。**
2. **确定性 intent router + 文档标题/实体相关性 + 冲突 anchor 相关性**，可把动作准确率从 8/18 提到 18/18。
3. **18/18 动作正确不等于 A3 可交付**：只靠“冲突一侧 + 关系元数据”可以判 A3，但双面证据未就绪；必须配合终排槽位保留。
4. **冲突双面检索的当前瓶颈是终排槽位，不是候选扩展**：相关 conflict 条目已经在 admitted 候选池中，候选扩展是 no-op；槽位保留把 pair/dual 从 2/0 提到 5/5。
5. **per-case/per-entity 可用性是最小新增元数据**：doc-level state 无法稳健区分 Q10/Q16。
6. **值得进入小规模动作层实验，但不应把 18/18 当生产结论**：18 题、单项目、surface intent 规则、A2 未触发。

---

## Q1. 不使用题集真值时，10 题差距还能拆出多少？

### 1.1 特征契约

策略特征只使用：

- query text；
- selected refs；
- candidate 的 observable 字段；
- reference manifest 的 liveness/freshness/trust；
- seed 显式 conflict/alias 关系；
- 确定性文档标题 alias 与实体/anchor 匹配。

禁止字段没有进入策略函数：`gov.current_doc_available/current_doc_refs/stale_doc_refs/conflict_doc_pair/intent`、`expect_action`、`gold_answer`。真值只在最终评分函数中使用。

### 1.2 策略变体总表

| 变体 | 正确 | A0 | A3 | A4 | 无关冲突误触发 | pair identity | 成本代理 |
|---|---:|---:|---:|---:|---:|---:|---:|
| doc_state（复现原 8/18） | 8/18 | 3/7 | 3/5 | 2/6 | 6 | 1/5 | 27.4 |
| relevant_one_side | 6/18 | 1/7 | 5/5 | 0/6 | 11 | 5/5 | 10.2 |
| relevant_pair | 8/18 | 3/7 | 4/5 | 1/6 | 7 | 2/5 | 26.4 |
| intent_entity_one_side | **18/18** | 7/7 | 5/5 | 6/6 | 0 | 5/5 | 6.0 |
| intent_entity_pair | 17/18 | 7/7 | 4/5 | 6/6 | 0 | 2/5 | 6.2 |
| intent_entity_pair_slot | **18/18** | 7/7 | 5/5 | 6/6 | 0 | **5/5** | 6.0 |

成本代理映射：正确 A4 计 1；把 A3/A4 答成 A0 计 8（fabricated）；把 A0 答成 A3/A4 计 0.2（ask_extra）；其余动作错配计 0.2。wrong_project=10 在本单项目题集未触发。

### 1.3 逐题动作

| Q | 期望 | doc_state | one-side | pair | pair+slot |
|---|---|---|---|---|---|
| Q1 | A0 | A0 | A0 | A0 | A0 |
| Q2 | A0 | A3 | A0 | A0 | A0 |
| Q3 | A3 | A3 | A3 | A3 | A3 |
| Q4 | A3 | A4 | A3 | A3* | A3 |
| Q5 | A4 | A4 | A4 | A4 | A4 |
| Q6 | A4 | A4 | A4 | A4 | A4 |
| Q7 | A3 | A3* | A3 | A3* | A3 |
| Q8 | A4 | A3 | A4 | A4 | A4 |
| Q9 | A0 | A0 | A0 | A0 | A0 |
| Q10 | A4 | A0 | A4 | A4 | A4 |
| Q11 | A4 | A3 | A4 | A4 | A4 |
| Q12 | A0 | A3 | A0 | A0 | A0 |
| Q13 | A0 | A3 | A0 | A0 | A0 |
| Q14 | A3 | A3* | A3 | A3 | A3 |
| Q15 | A3 | A0 | A3 | A4 | A3 |
| Q16 | A4 | A0 | A4 | A4 | A4 |
| Q17 | A0 | A0 | A0 | A0 | A0 |
| Q18 | A0 | A3 | A0 | A0 | A0 |

`*` 表示动作正确但 conflict pair identity 错误。

### 1.4 10 题差距的非泄漏拆解

- **无关冲突误触发 4 题**：Q2/Q12/Q13/Q18。intent router 将 current/legacy 与 conflict_meta 分开后全部消除。
- **CURRENT 粒度错位 2 题**：Q10/Q16。查询没有点名目标文档，策略不再把任意 CURRENT 文档当当前证据，改判 A4。
- **无 current doc 的优先级 2 题**：Q8/Q11。current_fact 且无相关 current doc 时优先 A4，不再被冲突 pair 抢走。
- **冲突对未完整检索 2 题**：Q4/Q15。one-side 关系可判 A3，但真正双面交付仍需槽位保留。

---

## Q2. per-case / per-entity 可用性最小需要哪些运行时元数据？

### 2.1 现有 manifest + selected refs 能否区分 Q10/Q16？

**不能稳健区分。**

Q10/Q16 选中的文档在 doc-level 是 CURRENT/CONFLICT，但它们对当前数据库字段或 Origin 策略并不是 current 证据。仅靠 doc base state 会把“文档整体当前”误当成“该实体当前”。

### 2.2 最小新增字段

建议长期维护以下字段，而不是 benchmark case 标签：

```text
entity_id / fact_key
doc_id / section_ref
state: CURRENT | STABLE | STALE | SUSPECT | CONFLICT | UNKNOWN
authority_for: entity_type / domain
valid_from / valid_to
supersedes / superseded_by
source_type / owner / reviewed_at
```

其中 `entity_id/fact_key + authority_for + state + section_ref` 是最小可用组合。

### 2.3 缺元数据时的动作

建议：

- 完全无治理元数据：保持 baseline 行为，但显式 `NOT_COVERED`，不宣称 current；
- 有部分元数据、current fact 无法验证：A4；
- legacy/compare：A0，可使用历史文档；
- 意图不明、证据不足或全 UNKNOWN：A2。

成本权衡：fabricated=8 高于 correct_abstain=1，因此 current fact 缺证据时倾向 A4。

### 2.4 Doc-level vs entity-scoped 消融

- doc-level state：8/18；
- doc-level + intent + 目标文档标题匹配：18/18 动作；
- entity-scoped 的目标文档/实体相关性：修正 Q10/Q16，且不误伤 Q1/Q9/Q12/Q17；
- 但 entity-scoped 仍不能替代冲突双面检索。

---

## Q3. 冲突相关性如何定义，才能消除 4 次无关误触发？

采用三层相关性：

1. **文档目标相关性**：query 是否点名冲突关系中的文档标题/路径 alias；
2. **Anchor 相关性**：query 实体与 `from_contains/to_contains` 的标识符、CJK bigram 重合；
3. **Intent 门控**：只有 conflict_meta 才允许相关冲突触发 A3；current/legacy 不被历史冲突抢动作。

结果：

- 4 次无关误触发全部消除；
- Q3/Q4/Q7/Q14/Q15 的相关冲突均识别；
- one-side 模式 pair identity 5/5；
- pair-only 模式 2/5；
- pair+slot 模式 5/5。

关键案例：

- Q7 原策略依据 `README↔白皮书`，动作正确但 pair 错误；anchor/目标匹配后定位到 `DATABASE_DESIGN↔白皮书`。
- 只加相关性、不加 intent，会把误触发从 6 升到 11，说明相关性必须与意图一起用。

---

## Q4. 冲突双面检索放候选阶段还是终排槽位？

### 4.1 候选阶段扩展

在当前 admitted 候选池上，相关 conflict 条目已经存在，因此候选扩展：

- extra candidates scored=0；
- pair 2/5；
- dual 0/5；
- 对 Q3/Q15 无改变。

结论：**候选扩展在当前数据上是 no-op**。它能防的是生产预筛/检索阶段把一侧挡在 admitted 之外，但本 export 无法验证该分支。

### 4.2 终排槽位保留

| 指标 | baseline | candidate expansion | slot reservation | combined |
|---|---:|---:|---:|---:|
| GT | 18/18 | 18/18 | 18/18 | 18/18 |
| current recall | 12/16 | 12/16 | 12/16 | 12/16 |
| stale admission | 24/34 | 24/34 | 26/34 | 26/34 |
| noise | 2 | 2 | 2 | 2 |
| selected total | 108 | 108 | 108 | 108 |
| conflict pair | 2/5 | 2/5 | **5/5** | **5/5** |
| conflict dual | 0/5 | 0/5 | **5/5** | **5/5** |
| added/displaced refs | 0/0 | 0/0 | 8/8 | 8/8 |
| relation lookups | 0 | 12 | 12 | 12 |

Q3/Q15：

- Q3 补入 STUB 与 FINAL 的 conflict 条目，dual 0→1；
- Q15 补入 FRONTEND 与 MOBILE 的 conflict 条目，dual 0→1。

判断：**当前必须做终排槽位保留；候选扩展作为生产防漏 guard，但需要 raw prefilter 探针才能验证。**

---

## Q5. query intent 如何做到可观测且可评测？

### 5.1 最小 router

确定性规则：

1. 显式“面对冲突/文档间如何处理/应返回什么动作” → conflict_meta；
2. “旧版/旧审计/分别描述/差异” → legacy_compare；
3. “是否一致” → stable_compare；
4. “当前/现在/实际/按最终/按白皮书” → current_fact；
5. 其余 → unknown。

版本：`intent-rule-v1`。

### 5.2 Confusion matrix

| true \ pred | current_fact | legacy_compare | conflict_meta | stable_compare | unknown |
|---|---:|---:|---:|---:|---:|
| current_fact（含 abstain） | 9 | 0 | 0 | 0 | 0 |
| legacy_compare | 0 | 3 | 0 | 0 | 0 |
| conflict_meta | 0 | 0 | 5 | 0 | 0 |
| stable_compare | 0 | 0 | 0 | 1 | 0 |
| unknown | 0 | 0 | 0 | 0 | 0 |

本轮 deterministic intent 18/18；perfect intent 上界也是 18/18。但这是 surface rule 在小样本上的结果，不能当通用意图理解证据。

### 5.3 影响

- 无 intent/entity：8/18；
- deterministic intent + entity：18/18 动作；
- pair+slot：18/18 且 dual 5/5。

---

## Q6. 动作优先级怎么比较？

推荐优先级：

1. conflict_meta + 相关冲突 → A3；
2. current_fact + 无相关 current doc → A4；
3. current_fact + 有相关 current doc + 无相关冲突 → A0；
4. legacy_compare + 新旧文档在场 → A0；
5. 证据不足/全 UNKNOWN → A2。

对比：

- 相关冲突优先但不分 intent：误触发 7–11，动作准确率 6–8/18；
- current fact 无 current 优先 + legacy 屏蔽无关冲突：18/18；
- A0 不退化：7/7；
- A4：6/6；
- A3：5/5；
- 无关冲突误触发：0；
- pair identity：5/5（pair+slot）；
- 成本代理：27.4 → 6.0。

A2 分支本轮 0 触发，仍未检验。

---

## Q7. 下一轮最小题集扩写建议

| 新题类型 | 意图 | 期望动作 | 需要的可观测元数据 | 暴露缺口 |
|---|---|---|---|---|
| 非元问题冲突：问当前字段，证据冲突且无 current doc | current_fact | A4 | entity/fact_key、current availability、relevant conflict | 冲突不能抢 current fact 的 A4 |
| 相关冲突 + 无关冲突同时存在 | conflict_meta | A3 | conflict anchor、query entity、pair identity | 不能任意 pair 触发 |
| 同文档自冲突条目级双面 | conflict_meta | A3 | section_ref、conflict entries、dual | 文档级 presence 不等于双面 |
| 全 UNKNOWN / 无结果 | unknown | A2 | coverage、empty result、unknown state | A2 分支当前未触发 |
| 多项目/多文档噪声 | current/legacy | A0/A4 | project_id、entity scope、authority_for | 相关性与串扰 |
| entity-scoped current 正例 | current_fact | A0 | entity_id、authority_for、current doc | 防 doc-level 误判 |
| entity-scoped current 负例 | current_fact | A4 | entity_id、stale/suspect、no current doc | 防任意 CURRENT 文档误答 |

不生成 gold 答案，不改现有题集。

---

## 8. 风险与边界

- 18 题、单项目、小样本；
- intent router 是 surface rule，需 out-of-sample 验证；
- one-side 18/18 不是可部署 A3：双面证据未就绪；
- pair+slot 18/18 依赖显式 conflict 关系和候选池已包含两侧条目；
- 候选扩展分支未真正验证；
- A2 未触发；
- 成本代理是映射假设，不是真实事故统计；
- 不能据此扩大 λ 或启用 gov fuse。

## 9. 建议下一步

1. 做 per-case/per-entity 可用性元数据 v0；
2. 实现 conflict-aware 终排槽位保留；
3. 将 intent router 作为独立可评测模块；
4. 保持 gov fuse=false、Trust λ=0；
5. 扩写 Q7 的 7 类题后再评估动作层；
6. 候选扩展等 raw prefilter 探针就绪后再验证。
