# 产运 Profile 离线回放分析

> **generated_at**：2026-12-05T14:42:52Z  
> **raw run**：`results/raw-recall-2026-12-05T14-38-10-059Z/`  
> **范围**：同一 raw candidate pool，仅切换 `engineering_v1` / `product_ops_v1`；benchmark 参考实现，不是 qaq-arch 运行时

## 1. 总体结果

| 指标 | engineering_v1 | product_ops_v1 |
|---|---:|---:|
| 题数 | 35 | 35 |
| 有 GT | 17 | 17 |
| GT recall@pool | 100% | 100% |
| GT recall@qualified | 100% | 100% |
| GT recall@top-k | 100% | 100% |
| full top-k recall | 17/17 | 17/17 |
| GT displaced | 0 | 0 |
| out-of-domain | 0% | 0% |
| stale admission | 0% | 0% |
| conflict dual recall | 100% | 100% |
| timeline coverage | N/A | 24.8% |
| avg fresh | 100% | 96.7% |

## 2. 关键判断

1. **产运 Profile 没有伤害召回。**  
   同一候选池下，两套 Profile 的 GT top-k 都是 100%，没有 GT 被挤出。

2. **产运 Profile 改变了排序语义。**  
   35 题中有 4 题的 top-k 集合发生变化，主要涉及 Timeline 覆盖的规则、会议提议和冲突事件。

3. **Timeline 覆盖仍不足。**  
   当前只为关键主题策展了 16 条事件，top-k 命中中只有 24.8% 能匹配 Timeline；其余回退 entry status 并显式 `NOT_COVERED`。这证明接缝可用，也说明后续需要自动抽取事件。

4. **冲突仍被保留。**  
   星火预算冲突题中，方案与会议口径都留在 top-k，冲突双面召回保持 100%。

## 3. 典型样例

### sup_008：潮汐归因窗口

- 正式规则：fresh 1.0 → 0.9，因为同一主题后续有会议提议；
- 会议 15 天提议：fresh 0.6，状态为 proposed；
- 正式规则仍排第一，提议被降权但保留可查。

### sup_010 / sup_013：星火预算冲突

- 项目方案：fresh 0.9；
- 会议 50 万口径：fresh 0.54；
- 两个口径都保留，conflict 关系未被 Profile 抹掉。

### sup_025：灯塔日报例外

- 项目例外仍排第一；
- 通用规则与项目规则都保留；
- Timeline 没有改变最终 GT 覆盖。

## 4. 边界

- 这是 benchmark 内参考实现，不是架构侧正式运行时；
- Timeline 事件是人工策展的最小样例，不是自动抽取结果；
- 没有运行 LLM、judge、OCR/ASR；
- 结果只说明 Profile 语义在当前产运语料上可跑、不伤召回，不代表真实企业效果。

## 5. 下一步

1. 扩充 Timeline 事件覆盖；
2. 增加 Profile 消融：关闭 Timeline、关闭 status mapping；
3. 等架构侧实现后，用同一 benchmark 做契约与 parity 验收；
4. 再决定是否进入 pi 端到端问答。
