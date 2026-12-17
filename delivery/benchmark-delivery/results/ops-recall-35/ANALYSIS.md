# 关系感知 Profile 回放分析

> **generated_at**：2026-12-05T14:52:04Z  
> **输入**：自动 Timeline + 自动关系  
> **范围**：benchmark 参考实现，不是 qaq-arch 运行时

## 1. 总体结果

| 指标 | product_ops_v1 |
|---|---:|
| GT recall@pool | 100% |
| GT recall@qualified | 100% |
| GT recall@top-k | 100% |
| GT displaced | 0 |
| conflict dual recall | 100% |
| out-of-domain | 0% |
| stale admission | 0% |
| Timeline coverage | 40.5% |
| avg fresh | 95.5% |

## 2. 关系感知带来的变化

相比仅使用自动 Timeline：

- 3 题 top-k 集合发生变化；
- GT top-k 仍为 100%；
- 没有 GT 被挤出；
- 冲突题仍保留双方证据；
- 灯塔日报例外题中，被覆盖的 global 规则让出 top-k 位置；
- 星火预算题中，冲突会议条目仍保留，但排序受 conflict 惩罚影响。

## 3. 结论

自动关系已经能实际参与 Profile 排序，并产生符合预期的语义变化：

- duplicate 降低复述来源权威；
- conflict 降低冲突条目信用但保留双面证据；
- override 降低被覆盖通用规则的当前权重；
- proposes_change 通过 Timeline 状态降权。

当前没有伤害召回，但关系误报仍可能改变 top-k，因此关系抽取需要持续回归和人工复核。
