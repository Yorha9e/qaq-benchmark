# 产运 Profile 消融与自动 Timeline 评估

> **generated_at**：2026-12-05T14:47:58Z  
> **raw run**：`results/raw-recall-2026-12-05T14-38-10-059Z/`  
> **范围**：benchmark 内参考实现；不包含 LLM、judge、OCR/ASR 或真实企业数据

## 1. Profile 消融

| Profile | GT top-k | GT displaced | Timeline coverage | avg fresh |
|---|---:|---:|---:|---:|
| engineering_v1 | 100% | 0 | N/A | 100% |
| product_ops_v1 | 100% | 0 | 24.8% | 96.7% |
| product_ops_no_timeline | 100% | 0 | N/A | 100% |
| product_ops_no_status_mapping | 100% | 0 | 24.8% | 96.7% |

结论：

- Timeline 会改变 4 题的 top-k 构成，但没有造成 GT 丢失；
- status mapping 消融在当前数据上无差异，因为 raw hit 的 status 已经是 canonical 值；
- Timeline 的主要价值是改变排序与新鲜度语义，不是提高原始召回。

## 2. 自动 Timeline 抽取

抽取器：`scripts/extract-timeline.py`

输入：

- 4 份结构化规则；
- 3 份项目方案；
- 4 份会议纪要；
- 1 份部门通用规则。

输出：38 条候选事件。

与 16 条人工策展事件对账：

| 指标 | 结果 |
|---|---:|
| curated event recall | 100% |
| matched status accuracy | 100% |
| auto event curated match ratio | 42.1% |

说明：

- 42.1% 不是精确率；人工策展集只是子集，抽取器额外产出了未被策展的候选事件；
- 结构化规则和会议状态关键词的抽取效果较好；
- supersede / conflict 关系仍主要依赖人工策展，尚未自动推断。

## 3. 自动 Timeline 回放

使用 `config/timeline-events.auto.jsonl` 回放：

- product_ops GT top-k：100%；
- GT displaced：0；
- conflict dual recall：100%；
- Timeline coverage：41.0%；
- avg fresh：95.95%。

相比人工策展 Timeline：

- 覆盖从 24.8% 提升到 41.0%；
- 只有 2 题的 top-k 集合发生变化；
- GT 召回保持 100%。

## 4. 结论

1. 产运 Profile 可以完全在 benchmark 侧验证，不需要等架构运行时；
2. 自动抽取结构化规则与会议事件可行；
3. 当前最缺的是关系抽取：supersede、conflict、project exception；
4. 下一步应评估关系抽取规则，并把自动事件接入持续回归；
5. 架构侧实现后，可直接用本 benchmark 做契约与 parity 验收。
