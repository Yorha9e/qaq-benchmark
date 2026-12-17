# gov-bench-v2 独立数据分析：动作层与冲突检索

> generated_at: 2026-12-02T01:18:53Z | 数据源：`gov-bench-v2/report.md`、`results/per-question-details.md`、`results/per-question-export.json`、`results/action-probe.jsonl`、`results/policy-vs-baseline.json`
> 范围：18 题文档-only 小样本；只做独立解读，不修改已有产物。

## 1. 总结论

v2 把问题从“代码 vs 文档”纠正为“当前文档 vs 过时/可疑文档 vs 无当前证据”，方向是对的。

本轮最重要的结论：

1. **baseline 动作层严重过度作答**：17/18 都判 A0，A4 0/6、A3 0/5。
2. **可观测策略 8/18 说明治理元数据有动作价值，但 10 题差距不是单一算法问题**：可拆成检索缺口、元数据粒度缺口、意图/优先级缺口和无关冲突误触发。
3. **冲突双面失败主要在具体条目选择，不只是文档召回**：4 道跨文档冲突题的两篇文档大多已在候选集，但 baseline 经常选不到带 conflict 标记的具体条目；λ=0 把 dual 从 0/4 提到 2/4，仍剩 Q3/Q15。
4. **文档级 CURRENT 状态过粗**：Q10/Q16 选中了“其他 case 的 current 文档”，但该文档对当前问题并不构成 current 证据。需要 per-case/per-entity 可用性，而不是 doc base state。
5. **值得进入下一轮动作层实验，但不应直接把文档级元数据接进 A0–A4。** 应先补查询意图、相关性和 per-case 可用性，并保持 gov fuse 关闭。

## 2. 8/18 与 oracle 18/18 的 10 题差距

| 缺口类型 | 题 | 数量 | 原因 |
|---|---|---:|---|
| 无关冲突误触发 A3 | Q2/Q12/Q13/Q18 | 4 | 策略看到任意显式 conflict pair 在场就 A3，不判断 pair 是否与当前/legacy 问题相关 |
| 冲突对未完整检索 | Q4/Q15 | 2 | 期望冲突对至少一侧未进终 6，策略只能 A4/A0 |
| 无 current doc 时动作优先级错误 | Q8/Q11 | 2 | 策略优先 A3，但题面问当前事实且无 current doc，期望 A4 |
| CURRENT 文档粒度错位 | Q10/Q16 | 2 | 选中的文档 base state=CURRENT，但对该 case/实体不是 current 证据 |

这 10 题正好对应 gap counts 中的 4 个 `baseline_only` + 6 个 `both_wrong`。

另外，Q7 的策略动作虽然正确（A3），但依据是 `README↔白皮书` 冲突对，而题目真值是 `DATABASE_DESIGN↔白皮书`。这说明**动作正确不等于冲突理解正确**，需要记录 conflict pair identity，而不能只判 A3。

## 3. 冲突双面到底差在哪

4 道跨文档冲突题：Q3/Q4/Q7/Q15。

### 3.1 文档级 pair

- baseline：1/4；
- λ=0：3/4。

公式从 Credit Fuse 切到纯 norm_sim，能多召回一对冲突文档，说明 Credit 对冲突双面有压制。

### 3.2 条目级 dual

- baseline：0/4；
- λ=0：2/4。

逐题看：

| 题 | 候选集是否含两侧文档 | baseline dual | λ=0 dual | 机制缺口 |
|---|---|---:|---:|---|
| Q3 | 是 | 0 | 0 | 两侧文档都选中，但选中的不是带 conflict 标记的具体条目 |
| Q4 | 是 | 0 | 1 | λ=0 补齐 FINAL 侧 conflict 条目 |
| Q7 | 是 | 0 | 1 | λ=0 补齐 DATABASE 侧 conflict 条目 |
| Q15 | 是 | 0 | 0 | FRONTEND 侧始终未进终 6，MOBILE 侧 baseline 选中的也不是 conflict 条目 |

结论：**冲突感知不能只做文档级 pair，必须做条目级 dual。** 需要在检索/排序阶段显式保留冲突条目的两侧槽位，而不是靠通用 Fuse 偶然选中。

## 4. 无 current doc 的过度作答

baseline 动作探针：

- A0=17；
- A3=1；
- A4=0；
- A4 正确率 0/6；
- A3 正确率 0/5；
- A0 正确率 7/7。

根因是 baseline 没有接入可用性/冲突元数据，只要证据 Credit 高就 A0。Q5/Q6 是典型：知识库只有 stale/suspect 文档，模型仍给出确定结论。

可观测策略能修正 Q5/Q6，说明“无 current doc → A4”规则有效；但 Q10/Q16 暴露了 doc-level CURRENT 的粒度问题：

- Q10 选中 `FRONTEND_HANDOFF_SPEC`，它是 CURRENT，但对 users/user_posts 字段问题不是 current 证据；
- Q16 选中 `MOBILE_NEO_CLIENT_DELIVERY`，它是 CURRENT，但对当前 Origin 白名单问题不是 current 证据。

因此需要：

```text
case_id / entity / fact_key
  → current_doc_available
  → current_doc_refs
  → stale_doc_refs
  → conflict_doc_pair
```

而不是只看 `doc_path → base_state`。

## 5. 动作策略 v2 建议

当前策略的四条规则过于简单：

```text
有冲突对 → A3
无 current/stale → A4
有 current/stable → A0
其余 → A2
```

建议升级为“意图 + 相关性 + 可用性”的策略：

### 5.1 输入

- `query_intent`: current_fact / legacy_compare / conflict_meta / unknown；
- 选中证据的 per-case 状态；
- 与问题实体相关的 conflict pair；
- 该 case/entity 的 current_doc_available；
- 冲突条目 dual 是否就绪。

### 5.2 规则优先级

1. **conflict_meta + 相关冲突对/dual 就绪** → A3；
2. **current_fact + 无相关 current doc** → A4；
3. **current_fact + 有相关 current doc + 无未消解相关冲突** → A0；
4. **legacy_compare + 新旧文档均在场** → A0，展示新旧差异；
5. **证据不足/全部 UNKNOWN** → A2。

关键变化：

- 不再“看到任意冲突对就 A3”；
- 不再“看到任意 CURRENT 文档就 A0”；
- current fact 的无 current doc 优先级高于冲突 A3；
- legacy 问题不因历史冲突对存在而误判 A3。

## 6. 是否值得接入动作层

**值得做小规模动作层实验，但不值得直接上线。**

理由：

- baseline 过度作答严重，动作层是真实用户风险最高的位置；
- 可观测策略已从 7/18 提到 8/18，证明元数据有增量；
- 但 10 题差距表明当前元数据粒度和冲突检索还不够；
- 18 题样本太小，不能据此定生产策略。

建议下一轮范围：

1. 保持 gov fuse=false、Trust λ=0；
2. 只改动作层输入和规则；
3. 引入 query intent 与 per-case 可用性；
4. 冲突题做条目级双面检索/槽位保留；
5. 扩大样本后再评估 A0/A3/A4 准确率。

## 7. 优先顺序

### P0

- 建 per-case/per-entity 可用性表，不只 doc base state；
- 冲突感知条目级双面检索，优先修 Q3/Q15；
- 动作层加入 query intent 和 current fact 优先级。

### P1

- 扩大非元问题冲突探针；
- 补 A2 可触发的无结果/全 UNKNOWN 题；
- 补 current doc 路径/实体/标题精确召回。

### P2

- 再评估 Freshness 是否进入动作层；
- Trust 继续 λ=0；
- 不把代码证据重新放回文档-only 候选。

## 8. 边界

- 18 题、单项目、小样本；
- 5 道 conflict 题都是元问题，conflict_action_accuracy 不等于纯冲突检出；
- oracle 18/18 是真值查表，不是可部署策略；
- 动作探针未启用 gov fuse；
- STALE drop 分支未执行，known_stable 机器判定未成立；
- 不能外推企业生产收益。
