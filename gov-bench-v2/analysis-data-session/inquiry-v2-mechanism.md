# 问询函：gov-bench-v2 下一轮机制实验的可观测性与量化拆解

> 编号：INQUIRY-V2-MECH-01  
> 关联回执：`ho_73b0fbf48843`、`ho_9852445d5111`  
> 范围：只做离线数据分析与实验设计，不修改现有题集、seed、manifest、结果归档或生产代码。  
> 冻结面：文档-only；prompt=`gen-v2`；credit 公式逐字；召回 cap 20/40；Trust `λ=0`；`[beta] fuse_v0=false`。

## 1. 背景

`ho_73b0fbf48843` 已把可观测策略 8/18 与 oracle 18/18 的 10 题差距拆为四类：

- 无关冲突误触发 A3：Q2/Q12/Q13/Q18；
- 冲突对未完整检索：Q4/Q15；
- 无 current doc 时动作优先级错误：Q8/Q11；
- CURRENT 文档粒度错位：Q10/Q16。

主 Session 认可“先做 per-case 可用性 + 冲突条目双面检索 + 意图/动作优先级”的方向，但担心直接使用题集真值会形成 oracle 泄漏。请围绕以下问题继续做可复现的量化分析。

## 2. 核心问询

### Q1. 不使用题集真值时，10 题差距还能拆出多少？

请以 `results/per-question-export.json`、`policy-vs-baseline.json`、`action-probe.jsonl` 和现有 manifest/relations 为输入，构造若干**只吃可观测字段**的策略变体。

可观测字段限定为：

- 选中的文档/条目 refs；
- manifest 中的 liveness/freshness/trust 等运行时状态；
- seed 显式 conflict/alias 关系；
- 查询文本及可复现的实体/标题/锚点匹配特征。

禁止直接读取：

- `gov.current_doc_available`；
- `gov.current_doc_refs`；
- `gov.stale_doc_refs`；
- `gov.conflict_doc_pair`；
- `gov.intent` / `expect_action` / `gold_answer`。

请输出每个变体的逐题动作、正确数、相对 8/18 的增减，以及仍然无法观测的缺口。labels/真值只能用于最后评分，不得进入策略特征。

### Q2. per-case / per-entity 可用性最小需要哪些运行时元数据？

报告指出 Q10/Q16 选中的是“其他 case 的 CURRENT 文档”，对当前实体不构成 current 证据。请回答：

1. 仅靠现有 manifest + selected refs + conflict graph，能否区分 Q10/Q16？
2. 如果不能，最小新增字段是什么？请优先考虑可长期维护的治理元数据，例如 `entity/fact_key/authority/valid_from/valid_to/supersedes`，不要只给 benchmark case 标签。
3. 对缺少这类元数据的文档，应保守映射为 A2、A4 还是保持 baseline？请给出误答/弃答成本权衡。
4. 请做一个“doc-level state vs entity-scoped state”的消融，明确各自能修正和会误伤哪些题。

### Q3. 冲突相关性应如何定义，才能消除 4 次无关误触发？

Q2/Q12/Q13/Q18 的策略错误来自“任意显式 conflict pair 在场即 A3”。请设计可复现的相关性判定，并比较：

- 文档路径重合；
- 查询实体/标题词重合；
- conflict anchor 文本与查询词重合；
- 选中条目与 conflict 条目的距离；
- 上述规则的组合。

请同时报告：

- 4 次无关误触发是否全部消除；
- Q3/Q4/Q7/Q14/Q15 的相关冲突是否仍能识别；
- 是否引入新的漏检；
- Q7 的 `conflict_pair_identity_accuracy`，不能只报动作正确。

### Q4. 冲突双面检索应放在候选阶段还是终排槽位？

现有证据显示跨文档条目级 dual 为 baseline 0/4、λ=0 2/4；Q3 两侧文档都在但选错条目，Q15 一侧文档始终未进终 6。

请比较两种机制：

1. **候选阶段扩展**：命中显式 conflict 一端时，把另一端的具体 conflict 条目加入候选；
2. **终排槽位保留**：最终 top-k 中为相关 conflict 对保留双侧条目槽位。

重点观察 Q3/Q15，并同时报告 GT、stale admission、noise、current recall、selected evidence 总数和延迟代理指标。请判断哪种机制更稳，是否必须两者结合。

### Q5. query intent 如何做到可观测且可评测？

Q7/Q8 同证据集但期望 A3/A4，说明意图轴不可省略；但直接读取 `gov.intent` 会泄漏。请提出一个最小 intent router 方案：

- 优先使用确定性规则/实体匹配；如必须用 LLM，请单独标注成本和不确定性；
- 输出 `current_fact / legacy_compare / conflict_meta / unknown`；
- 给出规则或模型版本、输入字段和完整判定逻辑；
- 在 18 题上输出 confusion matrix 与逐题结果；
- 评估 intent 分类错误对最终动作准确率的影响，并给出“完美 intent”上界与“可观测 intent”下界。

### Q6. 动作优先级如何比较？

请至少比较以下优先级：

1. 相关冲突优先于 current availability；
2. current fact 无相关 current 优先于冲突；
3. legacy compare 屏蔽无关历史冲突；
4. 证据不足/全 UNKNOWN 默认 A2。

评价指标除总体动作准确率外，请单列：

- A0 正确率与不退化；
- A4 正确率；
- A3 正确率；
- 无关冲突误触发率；
- conflict pair identity 正确率；
- 按事故成本表计算的期望成本（wrong_project=10、fabricated=8、correct_abstain=1、ask_extra=0.2）。

### Q7. 下一轮最小题集扩写建议

当前 18 题中 5 道 conflict 全是元问题，A2 分支没有触发。请给出一个**最小扩写清单**，优先覆盖：

- 非元问题冲突：问当前事实，但证据冲突且无 current doc；
- 相关冲突 vs 无关冲突同时存在的负例；
- 同文档自冲突的条目级双面；
- 全 UNKNOWN / 无结果触发 A2；
- 多项目/多文档噪声下的相关性判定。

每题请说明：意图、期望动作、需要的可观测元数据、预期暴露的机制缺口。不要直接生成 gold 答案或修改现有题集。

## 3. 交付格式

请新增文件，不覆盖现有产物：

- `gov-bench-v2/analysis-data-session/mechanism-inquiry-response.md`：结论、逐题影响、风险与建议；
- 如产生机器可读结果，放到 `gov-bench-v2/analysis-data-session/inquiry-results/`，并为每个策略变体记录输入字段、版本和生成时间。

## 4. 需要明确排除的结论

请不要把以下内容当作可部署策略证据：

- 直接查 `gov.*` 真值得到的 18/18；
- 直接使用 `expect_action` 或 `gold_answer` 的动作规则；
- 通过扩大 λ 获得的冲突双面提升；
- 把代码/schema 重新放回文档-only 候选；
- 仅凭动作准确率推断冲突理解正确。

## 5. 期望回复

请优先回答 Q1–Q4；Q5–Q7 可给方案与边界。若某项无法在现有数据上完成，请明确缺少的运行时元数据或需要新增的探针，不要用题集真值补洞。
