# Timeline 自动抽取评估

> **generated_at**：2026-12-05T14:47:58Z  
> **抽取器**：`scripts/extract-timeline.py`  
> **自动事件**：`config/timeline-events.auto.jsonl`

| 指标 | 结果 |
|---|---:|
| 人工策展事件 | 16 |
| 自动候选事件 | 38 |
| 命中人工事件 | 16 |
| curated event recall | 100% |
| matched status accuracy | 100% |
| auto event curated match ratio | 42.1% |

## 解释

- `curated event recall`：人工事件是否都被抽到；
- `matched status accuracy`：命中事件的状态是否一致；
- `auto event curated match ratio`：自动事件中有多少能在人工子集找到对应；它不是精确率，因为人工集不完整。

## 当前边界

- 能抽规则、会议提议、确认和明确冲突；
- 尚不能可靠自动推断 supersede / conflict 关系；
- 主题抽取依赖别名表和关键词，复杂一句多主题仍可能误归；
- 需要人工复核高影响关系。
