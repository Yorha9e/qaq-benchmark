# pi-agent-core vs 自定义 Harness 配对 Benchmark（2026-12-05）

> generated_at：2026-12-05T10:20:17Z  
> 状态：**completed**  
> 结论：**不能直接定性为自定义 Harness 有问题；pi 提升覆盖，但精度、仲裁与成本明显恶化。**

## 1. 实验设置

- 样本：6 题 × Mode A/B = 12 个配对。
- 复杂题：`erb_project_related_0365/0367/0379/0353`。
- 简单题：`erb_basic_0031`。
- 冲突题：`erb_conflicting_info_0429`。
- 模型：`step-5-preview`、`reasoning_effort=max`、`context_window=1000000`、`max_output_tokens=131072`、`temperature=0`、SSE。
- 对照臂：
  - CLI baseline：当前 `qaq-agent` enhanced pipeline，gen-v2 + baseline L4 + fuse_desc + top-6；
  - pi-agent-core：干净 Harness，仅一个 `query` 工具，查询词窗口摘录，最多 6 次 query、8 turns。
- 两侧均使用同一 JudgeV3 与同一 DB 证据导出。

## 2. 数据卫生

- CLI baseline：12/12，0 error、0 length、0 空答案。
- pi-agent-core：12/12，0 error、0 length、0 空答案。
- pi 每题平均 6 次 query、4 turns；模型请求参数均记录为 max/1M/128K/temperature=0/effort=max。

## 3. 聚合结果

| 指标 | CLI baseline | pi-agent-core | 解读 |
|---|---:|---:|---|
| fact coverage | 41.68% | 49.68% | +8.0pp，覆盖提升 |
| judge correct | 16.67% | 20.00% | 表面上升，但分母受 arbitration 影响，不能直接比较 |
| content correct | 33.33% | 60.00% | 同样受分母影响 |
| arbitration 行 | 0/12 | 7/12 | pi 额外断言/不可核验断言显著增加 |
| crosstalk citations | 1 | 0 | pi 串扰更低 |
| 平均证据数 | 6.00 | 24.08 | pi 证据预算大幅膨胀 |
| 平均 tokens | 12,647 | 107,166 | 约 8.47 倍 |
| 平均 latency | 55.2s | 59.9s | +8.4% |
| 平均 tool calls | 0 | 6 | pi 全部打满 query 预算 |
| 平均 turns | — | 4 | — |

配对差值脚本把 arbitration 的 `correct=None` 按 0 计入，因此 paired judge/content delta 为 -8.3pp；这反映的是“pi 更多行无法自动判对”，不是质量提升。

## 4. 分题型结果

### 复杂题（8 行）

- baseline fact coverage：12.52%。
- pi fact coverage：24.52%，约翻倍。
- 但 pi 6/8 行进入 arbitration，自动 correct 全部为 0 或 None。
- Judge 主要原因：遗漏核心 SLO/阈值/审计细节，同时增加大量无证据或不可核验的额外断言。

### 简单题（2 行）

- 两侧 fact coverage 均为 100%。
- CLI baseline 2/2 correct。
- pi Mode B correct；Mode A 因额外声称“证据缺少 Acceptance Tests 段落”被判错，而该段落实际存在。
- 说明 pi 的覆盖优势在简单题上消失，额外断言反而造成精度损失。

### 冲突题（2 行）

- 两侧 fact coverage 均为 100%。
- 两侧 correct 均为 0：都没有按 A3 要求把矛盾作为未消解双面冲突呈现并请求确认。
- 说明动作/冲突语义不是 pi Harness 自动解决的问题。

## 5. 结论

1. **pi Harness 确实改变了行为**：更多 query、更多证据、更高 fact coverage、更低串扰。
2. **但没有证明自定义 Harness 有 bug**：pi 的 judge correct 没有稳定提升，arbitration 从 0 增至 7/12，token 约 8.5 倍。
3. 当前 pi 配置是**覆盖优先、精度失控**：系统提示鼓励安全/审计/背景补充，工具预算 6 次全部打满，导致额外断言和不可核验内容增多。
4. 因此当前不能直接定性为“Harness 问题”。更准确的说法是：**Harness、prompt、工具预算和输出纪律共同影响结果；pi 路线需要先收紧精度，再做纯 Harness 对照。**

## 6. 下一步建议

- 增加 pi strict 臂：最多 3 次 query、禁止未要求的背景/安全/审计补充、只允许直接证据断言。
- 或者给两臂使用同一 system prompt 与同一证据预算，隔离 Harness runtime。
- 在 strict 臂上复跑同样 12 行；若 pi 仍不能提升 judge correct，才能更 confidently 归因于 Harness/tool-loop。

## 7. 产物

- `<QAQ_RESULTS>/bench-results/pi-query-bench/comparison.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench/COMPARISON.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench/PAIRED-ANSWERS.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench/scoring/`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
- `qaq-agent/bench-harness/pi-query-bench/score.py`

## 8. 后续阶段决策（2026-12-05 追加）

> 本节记录后续路线决策，不改写 §1–§7 的历史实验结论。

- [decision] **架构方向**：QAQ 作为服务端，负责知识存储、索引、召回、治理与证据返回；harness 作为客户端与生成侧，负责 LLM 调用、工具循环、聊天上下文与答案生成；plugin 是两者之间的工具/契约适配层。
- [decision] **评测方向**：后续 benchmark 全面使用 pi harness 作为运行时；自定义 harness 降级为历史基线/对照，不再作为主 benchmark 入口。
- [fact] 两条决策独立：plugin 是产品架构方向，pi 是评测基础设施选择。benchmark 通过 pi 调用 plugin/QAQ 服务，但不反过来证明 plugin 架构本身。
- [fact] pi scope v2 / 泛化 v5 已证明现有 harness 能承载 QAQ 工具链并改善生成侧诊断结果；这支持评测迁移，但不冻结单次效应量。
- [decision] 多次运行与人工仲裁降为后续质量加固项，不再阻塞架构与 benchmark 迁移。
