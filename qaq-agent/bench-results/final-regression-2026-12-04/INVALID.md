# 最终回归事故记录（2026-12-04）

> 状态：**invalid，停止后排查**  
> 处置：用户要求立即停止；Mode B 未运行；本次数字不进入交付汇总。

## Mode A 205 题异常

- `erb_constrained_0403`：`finish_reason=length`，completion_tokens=64000，answer 为空，latency=248865ms。说明 128k 配置下仍出现实际长度截断，且本次有效输出上限表现为 64000 completion tokens。
- `erb_metadata_0087`：生成阶段连接被拒绝（51142 connectex）。
- `sup_008`：生成阶段连接被拒绝（51142 connectex）。
- `erb_semantic_0213`：生成成功，但 judge 阶段连接被拒绝（51142 connectex）。

## client disconnected

- 本地结果与日志中没有字面量 `client disconnected`；该症状可能来自用户侧客户端或本地兼容网关。
- bench 的 `chatWithRetry` 只对 `net.Error` 重试一次；网关以 HTTP 502/503 文本返回的 `client disconnected`、timeout、EOF 等不会进入网络错误重试分支。
- 这与此前多轮手动补跑才能清空错误的现象一致。

## 结论

- 截断未完全修复：至少 1 题命中 64000 completion 上限并产生空答案。
- 本次最终回归无效；Mode B 未运行，数字不进入交付汇总。

## Bench 套件修复（2026-12-04）

- 新增 `internal/llm.ChatWithRetry`：瞬态网络错误、HTTP 408/429/5xx、client disconnected/timeout/EOF/限流等重试一次；调用方取消/到期不重试。
- 非流式响应体读取错误不再吞掉，`unexpected EOF` 可触发重试。
- `finish_reason=length` 与空答案在 Mode A/Mode B 都明确置为 `Result.Error` 并跳过 judge。
- Mode B 单域生成失败不再以占位文本静默判错；A1 可选升级失败两臂都保留有效 A1 答案。
- 生产 CLI/飞书管道默认不重试；只有 bench 注入重试，避免生产超时翻倍。
- errored row 不再进入 escalation 分母。
- `go test/vet/build`、race 测试通过；critic 三轮复审最终无 P0/P1/P2。

## 仍待排查

- 本地兼容网关是否存在 64k 输出上限、响应头超时或断连日志。
- 确认 `max_tokens=131072` 在网关/上游侧是否实际生效。
- 在网关问题确认前不重跑最终全量回归；可先用单题/小样本验证。
