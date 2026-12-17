# pi query 预算与 prompt 纪律变体实验（2026-12-05）

> generated_at：2026-12-05T11:18:15Z  
> 状态：**completed**  
> 样本：`erb_project_related_0379`、`erb_basic_0031`、`erb_conflicting_info_0429` × Mode A/B，共 6 行/臂。

## 1. 变体

| 臂 | prompt | query 预算 | turns |
|---|---|---:|---:|
| baseline | 当前 qaq-agent gen-v2 | — | — |
| `pi-current` | coverage prompt | 6 | 8 |
| `pi-budget3` | coverage prompt | 3 | 5 |
| `pi-strict` | 严格精简/禁止额外补充 | 3 | 5 |

模型、端点、effort=max、context=1M、max output=128K、temperature=0、SSE、JudgeV3 全部一致。

## 2. 聚合结果

| 臂 | fact coverage | judge correct | content correct | arbitration | crosstalk | 平均证据 | tokens | latency ms | query |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 71.88% | 2/5 = 40% | 80% | 1/6 | 0 | 6.0 | 11,193 | 34.8s | — |
| `pi-current` | 76.04% | 1/2 = 50% | 100% | 4/6 | 0 | 20.17 | 146,768 | 45.7s | 6 |
| `pi-budget3` | **79.17%** | **0/2 = 0%** | 100% | 4/6 | **2** | 14.0 | **30,270** | 35.5s | 3 |
| `pi-strict` | **59.38%** | **2/3 = 66.7%** | 66.7% | 3/6 | **2** | 11.17 | 33,907 | **27.4s** | 2.5 |

注意：judge correct 分母会排除 arbitration，样本极小，不能把 66.7% 当作稳定胜出。

## 3. 关键观察

### 只压 query 预算

- tokens 从 146.8k 降到 30.3k，约 **-79%**。
- fact coverage 反而略升到 79.17%。
- 但 arbitration 仍为 4/6，judge correct 降至 0/2，crosstalk 0→2。
- 结论：**预算钳制能显著降本，但不能单独解决精度/仲裁问题。**

### 严格 prompt 纪律

- tokens 34k、latency 27.4s，都是 pi 臂最低。
- arbitration 4/6→3/6，auto judge correct 2/3。
- 但 fact coverage 76.04%→59.38%，冲突题两侧均从 8/8 降到 **4/8**。
- strict 冲突题只引用旧 PR，漏掉 post-merge 的 auto-enable/private opt-out 关键事实，说明“禁止补充”过度精简会破坏 A3 双面语义。
- 结论：**严格 prompt 能降低冗长，但不能简单一刀切；必须显式保留冲突双面与确认动作。**

## 4. 结论

1. query 预算和 prompt 纪律都有效，但解决的是不同问题：
   - 预算主要控制成本；
   - prompt 主要控制额外断言与冗长；
   - 两者都不能替代检索覆盖和 A3 动作规则。
2. 当前最佳方向不是“越严格越好”，而是：
   - query 上限 3；
   - 禁止无证据额外断言；
   - 但显式要求 A3 双面呈现、旧/新版本对比与确认动作；
   - 对复杂题保留必要的 artifacts/audit 覆盖。
3. 本轮仍不能定性为 Harness runtime 问题；更像预算、prompt 与动作语义的联合治理问题。

## 5. 产物

- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring/`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
- `qaq-agent/bench-harness/pi-query-bench/score_variants.py`
