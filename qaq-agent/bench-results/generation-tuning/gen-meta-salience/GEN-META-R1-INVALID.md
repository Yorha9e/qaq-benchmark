# GEN-META-1 R1 无效记录（2026-12-05）

> 状态：**invalid（已封存；R2 运行中）**  
> 后台任务：`bash-na018zm1`  
> 处置：按施工契约 §11 停止；不运行 meta_header / meta_role 臂，不进行 judge-v3，不产出实验判定。R1 产物已移至 E 盘 `gen-meta-salience/r1-invalid/`。

## 1. 失败事实

- baseline 臂完成 24 行，但 `erb_project_related_0379` 生成失败：
  - `finish_reason=length`；
  - `completion_tokens=64000`；
  - `answer=""`；
  - `latency_ms=244806`；
  - `error="llm: output truncated (finish_reason=length)"`。
- 该行 trace 的 `generate` 事件同样记录 `answer_len=0`、`finish_reason=length`、`tokens=67387`。
- 失败模式与最终回归 r1 的 `erb_constrained_0403` 一致：两次均观察到 `completion_tokens=64000` 且 `finish_reason=length`，即使配置为 `max_tokens=131072`；**这不是已确认的上游硬上限**。
- 用户反馈上游显示客户端主动断开连接；需区分“收到 `[DONE]` 后正常关闭”与“异常中途断开”。本轮未读取或修改 `gemini-shim.exe` 的配置与日志。

## 2. 影响

- GEN-META R1 不产生有效配对结果；baseline 数字不得进入交付汇总。
- `meta_header` 与 `meta_role` 未运行，judge-v3 未运行。
- 实验脚本按预期 fail-closed，保留了 baseline 原始结果、meta 与 trace，未静默跳过错误行。
- 最终回归 r2 仍待用户确认，GEN-META 不替代 `erb_constrained_0403` 小样本验证。

## 3. 产物

E 盘封存目录：`<QAQ_RESULTS>/bench-results/gen-meta-salience/r1-invalid/`

- `baseline-modeB.jsonl`
- `baseline-modeB.jsonl.meta.json`
- `baseline-modeB.log`
- `traces/gen-meta-baseline-r1/t_2bc7ed4cb09fcfc6.jsonl`
- `build-qaq-bench.log`
- `build-qaq-judge-v3.log`

## 4. 后续验证（2026-12-05）

- QAQ SSE 客户端已二次修复：应用层 per-host 信号量、排队与请求超时解耦；`[DONE]` 后 2 秒排空并合并尾随 usage；截断流 fail-closed；增加关闭语义诊断。
- `erb_project_related_0379` 单题重跑通过：46.2s、`stop/done_eof`、非空答案。
- `erb_constrained_0403` 单题重跑通过：22.0s、`stop/done_eof`、非空答案、judge correct=1。
- GEN-META R2 最终版已有效完成（run label `r2-final`），两臂均不推广；R1 数字仍不得进入交付汇总。
