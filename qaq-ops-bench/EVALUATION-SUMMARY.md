# QAQ 产运 Benchmark 评估总结

> **generated_at**：2026-12-05T14:52:04Z  
> **status**：`minimal_recall_and_profile_evaluation_completed`  
> **范围**：35 题产运与对抗题、离线 Profile 回放、Timeline/关系自动抽取；不包含 LLM、judge、OCR/ASR 或真实企业数据

## 1. 评估链路

```text
产运语料 + 35 题
  → 五路召回 + RRF
  → raw candidate pool
  → credit-v1 离线重放
  → engineering / product_ops Profile
  → Timeline 消融
  → Timeline 自动抽取
  → 关系自动抽取
  → 关系感知回放
```

## 2. 召回基线

| 指标 | 结果 |
|---|---:|
| 题数 | 35 |
| 有 GT | 17 |
| GT recall@pool | 100% |
| GT recall@qualified | 100% |
| GT recall@RRF-top-k | 76.5% |
| GT recall@credit-top-k | 100% |
| conflict dual recall | 100% |
| out-of-domain | 0% |
| stale admission | 0% |

结论：产运 GT 已全部进入召回池，credit 重放恢复了 RRF top-k 的遗漏。

## 3. Profile 回放

| Profile | GT top-k | GT displaced | Timeline coverage |
|---|---:|---:|---:|
| engineering_v1 | 100% | 0 | N/A |
| product_ops_v1（人工 Timeline） | 100% | 0 | 24.8% |
| product_ops_v1（自动 Timeline） | 100% | 0 | 41.0% |
| product_ops_no_timeline | 100% | 0 | N/A |
| product_ops_no_status_mapping | 100% | 0 | 41.0% |

结论：

- Profile 切换不伤害召回；
- Timeline 改变 4 题 top-k 构成；
- status mapping 在当前 canonical status 数据上无差异；
- 自动 Timeline 明显提升覆盖。

## 4. Timeline 自动抽取

| 指标 | 结果 |
|---|---:|
| 人工事件 | 16 |
| 自动候选事件 | 38 |
| 人工事件召回 | 100% |
| 命中状态准确率 | 100% |
| 自动事件策展匹配率 | 42.1% |

结论：结构化规则和会议状态关键词抽取可行；42.1% 不是精确率，人工集只是子集。

## 5. 关系自动抽取

| 关系类型 | 真值 | 自动 | 命中 | 召回 |
|---|---:|---:|---:|---:|
| duplicate | 2 | 2 | 2 | 100% |
| proposes_change | 2 | 2 | 2 | 100% |
| conflicts_with | 3 | 3 | 3 | 100% |
| overrides | 1 | 1 | 1 | 100% |
| confirms | 1 | 2 | 1 | 100% |
| **总计** | **9** | **10** | **9** | **100%** |

结论：当前小样例上关系抽取可全覆盖；额外 1 条 confirms 是合理扩展；supersede 无正例，暂不能评估。

## 6. 关系感知回放

- 自动关系改变 3 题 top-k 构成；
- GT top-k 仍为 100%；
- GT displaced 为 0；
- conflict 双面保留；
- override 生效后被覆盖通用规则让位；
- duplicate 来源权威下降。

## 7. 总体结论

1. 产运文档可以复用现有五路召回与 credit 机制；
2. Profile 切换可以在 benchmark 内独立验证，不依赖架构运行时；
3. 自动 Timeline 与关系抽取在本小样例上可行；
4. 当前主要风险是关系误报和主题误归，不是召回不到；
5. 当前 35 题冻结为合成机制验证集；扩大语料与否定/隐含关系评测等待真实业务数据；
6. 架构侧实现后，用本 benchmark 做契约、parity 和权限验收；
7. 当前缺乏产运侧真实语料资源，因此大部分调优仍使用开发侧文档语料；构建多 Profile 的目的是在获得产运语料后，可快速切换不同领域配置进行测试，而无需重写 benchmark 基座。

## 8. 产物索引

- `results/raw-recall-2026-12-05T14-38-10-059Z/`
- `results/profile-replay-2026-12-05/`
- `results/profile-ablation-2026-12-05/`
- `results/profile-auto-timeline-2026-12-05/`
- `results/profile-relation-aware-2026-12-05/`
- `results/timeline-extraction-eval.json/.md`
- `results/relation-extraction-eval.json/.md`
- `config/timeline-events.auto.jsonl`
- `config/relations.auto.jsonl`
