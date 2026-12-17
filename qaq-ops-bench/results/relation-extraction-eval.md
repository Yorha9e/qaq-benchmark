# 关系自动抽取评估

> **generated_at**：2026-12-05T14:52:04Z  
> **抽取器**：`scripts/extract-relations.py`  
> **自动关系**：`config/relations.auto.jsonl`

| 关系类型 | 真值 | 自动 | 命中 | 召回 |
|---|---:|---:|---:|---:|
| duplicate | 2 | 2 | 2 | 100% |
| proposes_change | 2 | 2 | 2 | 100% |
| conflicts_with | 3 | 3 | 3 | 100% |
| overrides | 1 | 1 | 1 | 100% |
| confirms | 1 | 2 | 1 | 100% |
| **总计** | **9** | **10** | **9** | **100%** |

## 解释

- 9 条人工关系全部抽到；
- 额外 1 条 `confirms` 是潮汐复盘会确认月度预算口径，属于合理扩展；
- `supersedes` 当前没有正例，因此不报告召回率；
- 关系抽取仍依赖主题分组、状态关键词和正典优先规则，不是通用语义推理。

## 当前边界

- 能抽 duplicate、proposes、conflict、override、confirm；
- 对一句多主题、跨文档隐含关系、否定语义仍可能误归；
- 高影响关系仍需人工复核；
- 需要更大真实语料验证泛化。
