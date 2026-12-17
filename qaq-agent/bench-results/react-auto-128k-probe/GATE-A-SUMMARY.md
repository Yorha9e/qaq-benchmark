# Gate A 摘要：REACT-1 128K 有限抽样重跑

> generated_at：2026-12-05T06:23:48Z  
> status：**completed_negative**  
> 结论：**Gate A 不通过，不扩展 Gate B。**

## 样本与配置

- 题目：`erb_project_related_0365`、`erb_project_related_0379`、`erb_basic_0031`。
- Mode A/B × baseline/react_fixed/react_auto，共 18 行。
- 模型：`step-5-preview`；`reasoning_effort=max`、`context_window=1000000`、`max_output_tokens=131072`。
- `temperature=0`、SSE、`gen-v2` + baseline L4、`fuse_desc`、初始 k=6。
- ReAct 预算：最多 2 轮、4 个 follow-up query、fixed 12 条/auto 16 条证据、循环 120 秒。
- baseline 使用统一 128K 配置重新生成，未复用历史 512 结果。

## 完整性

- 18/18 行完成，0 error、0 length、0 空答案、0 judge error、0 `saw_done=false`。
- Planner token-limit：**0**。
- query drift：**0**。
- `run-manifest.json` 记录 model/max_tokens/effort/context/temperature/stream 与输入/脚本/结果哈希。

## 关键指标

| 指标 | baseline | react_fixed | react_auto |
|---|---:|---:|---:|
| GT 文档覆盖 | 9/36 = 25.00% | 16/36 = 44.44% | 18/36 = 50.00% |
| fact coverage | 14/92 = 15.22% | 19/92 = 20.65% | 19/92 = 20.65% |
| judge correct | 2/5 = 40% | 2/4 = 50% | 2/4 = 50% |
| content correct | 2/5 = 40% | 2/4 = 50% | 2/4 = 50% |
| arbitration 行 | 1 | 2 | 2 |
| ref_strict | 100% | 100% | 100% |
| crosstalk question | 0% | 0% | 0% |
| token p50 | 13,636.5 | 20,434.5 | 23,035.0 |
| token max | 14,731 | 31,490 | 29,966 |
| latency p50 (ms) | 46,360.5 | 61,169.0 | 73,812.0 |
| latency max (ms) | 96,689 | 103,019 | 91,078 |

judge/content 的分子均为 2，分母因 arbitration 从 5 变为 4，**不能解释为质量提升**。

## Planner 行为

- `react_fixed`：6/6 exactly one search；5/6 仍因 evidence budget 耗尽。
- `react_auto`：
  - 主动 `planner_finish`：**0/6**；
  - early-exit：1/6；
  - budget-exhausted：5/6；
  - no-new-evidence stop：1/6；
  - 简单题 Mode A：2 次 query 后 no-new-evidence，不是一轮 finish；
  - 简单题 Mode B：1 次 query 后直接填满 16 条证据预算；
  - 复杂题：4/4 都执行了补检索。

## 门禁判定

通过项：

- Planner 128K 下 0 截断。
- 0 生成错误、0 length、0 空答案、0 judge error。
- query drift=0。
- ref_strict 与 crosstalk 不恶化。
- react_fixed exactly-one-search 契约通过。
- 复杂题均能补检索。

失败项：

- `react_auto` 仍无主动 finish，5/6 预算耗尽，简单题不能稳定一轮退出。
- GT/fact 提升未转化为 judge/content correct；分子仍为 2。
- `react_fixed` token max 相比 baseline +113.76%，超过 +50% 护栏。
- `react_auto` token p50 +68.91%、token max +103.43%、latency p50 +59.22%，超过 +50% 护栏。

## 结论

128K 解决了 Planner 截断，但没有解决 ReAct-auto 的适配行为：它仍然倾向于填满证据预算，而不是在覆盖足够时主动 finish。覆盖/fact 的增量也未转化为答案质量。

因此本轮状态为 `completed_negative`，**不扩展 6 题 Gate B，不进入生产或默认检索链路**。最终回归 r2 仍待用户单独确认。

## 产物

- `summary.json`：完整质量、循环、成本与 verdict。
- `gate-a-verdict.json`：机器可读门禁判定。
- `run-manifest.json`：配置与输入/脚本/结果哈希。
- `rows/`：18 个逐行原子结果。
- `baseline-modeA.jsonl` / `baseline-modeB.jsonl`：统一 128K 配置重新生成的 baseline。
