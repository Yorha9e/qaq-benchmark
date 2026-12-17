# REACT-1 受限自适应召回诊断摘要（2026-12-05）

> 状态：**completed_negative**  
> 运行任务：`bash-7l6xhj5p`  
> 范围：4 复杂 + 2 简单题，Mode A/B，baseline / react_fixed / react_auto 三臂，共 36 行；0 失败行、0 judge error。  
> 性质：shadow diagnostic，不进入生产或默认检索链路。  
> **配置变更说明**：本摘要记录的是用户覆盖前的 512-token Planner 历史运行。2026-12-05 用户已将所有模型调用统一为 `reasoning_effort="max"`、`context_window=1000000`、`max_output_tokens=131072`；后续运行不得沿用 512，本摘要数字仍只代表历史 512 预算实验。

## 1. 实验边界

- Planner 只输出 search/finish，max_tokens=512；最终答案仍用 gen-v2 + baseline L4。
- 初始 top-6；最多 2 轮、4 个 follow-up query、fixed 12 条/auto 16 条证据、ReAct 循环 120 秒。
- search 绑定原项目/scope；重复 query 不召回；跨项目漂移停止。
- baseline 答案用同一 JudgeV3 重判，保证三臂质量口径一致。

## 2. 总体质量

| 指标 | baseline | react_fixed | react_auto |
|---|---:|---:|---:|
| GT 文档覆盖 | 20/60 = 33.33% | 33/60 = 55.00% | 26/60 = 43.33% |
| fact coverage | 27/148 = 18.24% | 38/148 = 25.68% | 32/148 = 21.62% |
| judge correct | 4/10 = 40.00% | 4/9 = 44.44% | 4/9 = 44.44% |
| content correct | 4/10 = 40.00% | 4/9 = 44.44% | 4/9 = 44.44% |
| B5 | 6/10 = 60.00% | 5/8 = 62.50% | 5/9 = 55.56% |
| ref_strict | 12/12 = 100% | 11/12 = 91.67% | 12/12 = 100% |
| crosstalk questions | 1/12 = 8.33% | 1/11 = 9.09% | 1/12 = 8.33% |
| crosstalk citations | 1/46 = 2.17% | 1/69 = 1.45% | 1/59 = 1.69% |
| IPU | 0/12 | 1/12 = 8.33% | 0/12 |

- 两臂都有 GT 覆盖与 fact coverage 提升，但 judge/content correct 没有实际增量（分母变化主要来自 arbitration 剔除）。
- 复杂题 baseline / fixed / auto 的 judge correct 均为 **0**；更多证据没有转化为完整正确答案。
- 简单题 baseline 已全部正确；ReAct 只增加证据与成本，没有质量收益。

## 3. 循环与成本

| 指标 | baseline | react_fixed | react_auto |
|---|---:|---:|---:|
| 实际检索轮数 | 1.00 | 2.00 | 1.67 |
| Planner 调用 | 0 | 1.00 | 1.08 |
| follow-up query | 0 | 1.00 | 0.67 |
| 最终证据数 | 6.00 | 11.58 | 12.00 |
| early-exit rate | n/a | 2/12 = 16.67% | 0/12 = 0% |
| budget-exhausted rate | n/a | 10/12 = 83.33% | 12/12 = 100% |
| query drift | 0 | 0 | 0 |
| token p50 | 13,875.5 | 18,462.5 | 20,483.5 |
| token max | 17,416 | 31,699 | 29,586 |
| latency p50 | 62,770.5ms | 51,987ms | 58,067ms |
| latency max | 116,674ms | 111,465ms | 121,238ms |

### 退出原因

- `react_fixed`：10/12 命中 evidence budget，2/12 正常完成单次补检索。
- `react_auto`：12/12 全部 budget exhausted；其中 5/12 为 Planner 512-token 截断，7/12 为 evidence budget。
- `react_auto` 没有任何一次 Planner 主动 finish，简单题也没有倾向一轮退出。
- query drift 为 0；部分 Mode A 补检索命中越界文档被丢弃并记录，但未进入最终证据。

## 4. 判定

- **react_fixed 不推广**：GT 覆盖与 fact coverage 两项改善，但 judge/content 无增量；token max +82%、ref_strict 下降、Mode A crosstalk question 率上升，护栏失败。
- **react_auto 不推广**：预算耗尽率 100%，Planner 512-token 对 step-5-preview 过紧；没有体现 search/finish 自适应，简单题不早退，成本上限失败。
- 本实验再次支持 GT oracle 结论：当前主瓶颈仍是生成利用/推理，而不是检索轮数或证据数量。
- 若未来重做 Planner，需要先解决 512-token reasoning 截断与“强制填满证据预算”的行为；这属于新实验，不在本轮自动开启。

## 5. 产物

- `summary.json`：完整质量、循环、成本、paired 与 verdict。
- `run-manifest.json`：baseline 输入、配置、脚本、结果与 DB 哈希。
- `probe-{arm}-mode{A|B}.jsonl`：三臂聚合结果。
- `rows/`：36 个逐行结果，含 tool_calls、exit_reason、remaining_gaps 与预算消耗。
