# G0 r1 运行事故记录（2026-12-03）

> 状态：**初始 r1 invalid；最终已通过 SSE 恢复为 `completed_with_transport_recovery`**  
> 原因：并发 5 下出现上游 HTTP 502 超时，导致 judge missing；后续确认 non-streaming 请求触发上游响应头超时，SSE 恢复后完成有效基线。

## 运行口径

- 配置：`qaq-agent/config-step-128k.toml`
- 配置 SHA-256：`fba623322f6cbe07a811739768bca284d8f00316874f65afc5ebe340d855e121`
- model：`step-5-preview`
- max_tokens：`131072`
- temperature：`0`
- prompt / judge：`gen-v2 / judge-v2`
- concurrency：`5`
- 任务：`bash-se1se83i`
- 任务时间：`2026-12-03T13:49:17Z` → `2026-12-03T14:34:34Z`

## 结果

| 项 | Mode A | Mode B |
|---|---:|---:|
| total | 205 | 205 |
| HTTP 502 / error | 14 | 6 |
| length | 0 | 0 |
| judge missing | 14 | 6 |
| judge accuracy | 47.64% | 39.20% |
| machine_ok | 41/123 | 53/131 |
| crosstalk questions | 29/151 | 3/162 |
| crosstalk citations | 52/271 | 3/315 |
| token p50 / p95 | 8,992 / 15,601 | 8,300 / 17,088 |
| latency p50 / p95 | 14,754ms / 82,828ms | 10,692ms / 79,220ms |

- Mode A 结果 SHA-256：`62f79743a030e3619286d0609e15358fd6e73d95da3500cee9e84b0137889f1a`
- Mode B 结果 SHA-256：`8bb14140239572300d3ec492a29847dab08e0c58667f2055239d4727990361a2`
- 错误信息均为 `HTTP 502 ... http2: timeout awaiting response headers`，上游域名为 `api.stepfun.ai` 或 `api.stepfun.com`。
- 失败题全部为 `expect_action=A0`；答案为空、completion tokens=0，因此 judge missing 与 error 行一一对应。

## 失败题目

### Mode A（14）

`erb_project_related_0368`, `erb_project_related_0364`, `erb_project_related_0351`, `erb_project_related_0379`, `erb_project_related_0353`, `erb_project_related_0367`, `erb_project_related_0371`, `erb_project_related_0365`, `erb_project_related_0374`, `erb_project_related_0342`, `erb_constrained_0402`, `erb_completeness_0431`, `erb_completeness_0445`, `erb_basic_0043`

### Mode B（6）

`erb_project_related_0371`, `erb_project_related_0362`, `erb_project_related_0365`, `erb_project_related_0374`, `erb_project_related_0373`, `erb_constrained_0402`

## 恢复过程

| 轮次 | 并发 | Mode A 错误 | Mode B 错误 | 说明 |
|---|---:|---:|---:|---|
| r1 | 5 | 14 | 6 | 首次全量运行 |
| retry1 | 5 | 10 | 6 | 只补失败题；出现 429（实际网关上限 8）与 key 冷却 503 |
| retry2 | 5 | 9 | 5 | 继续只补失败题 |
| retry3 | 3 | 4 | 3 | 降并发后救回 7 题 |
| retry4 | 1 | 3 | 2 | 用户切换国内渠道后补跑；错误仍为 `api.stepfun.com` 502 |
| retry5 | 1 | 3 | 2 | 最后 5 题仍全部约 60 秒 502 |

- 单题诊断：`erb_project_related_0368` 在并发 1 下 37 秒成功，`error=0`、`judge missing=0`；同一题在并发 5 下连续约 61 秒 502。
- 最终未解决的 5 题在 retry5 中全部返回 `HTTP 502 ... http2: timeout awaiting response headers`，上游域名为 `api.stepfun.com`。
- 结论：不是截断，也不是 judge rubric 问题；剩余阻塞为上游响应头超时。继续重复同一通道预计无法获得有效全量基线。

## 部分合并产物

已按 r1 原题序合并所有成功行，未用错误行补位：

- `full-enhanced-modeA-r1-partial.jsonl`：202/205，`error=0`、`length=0`、`judge missing=0`。
- `full-enhanced-modeB-r1-partial.jsonl`：203/205，`error=0`、`length=0`、`judge missing=0`。
- `G0-r1-recovery-manifest.json`：逐题来源 run、各轮哈希、未解题与部分摘要。

部分产物**不是有效 G0 基线**，不进入 G1 候选比较。

### SSE 恢复前未解决题目

- Mode A：`erb_project_related_0364`, `erb_project_related_0374`, `erb_completeness_0445`
- Mode B：`erb_project_related_0371`, `erb_project_related_0365`

## 最终处置

- 状态：**`completed_with_transport_recovery`**。
- 为 LLM 客户端增加默认关闭的 `stream` 开关；SSE 重跑后 5 题全部生成成功，并修复 1 个 judge 502 与 1 个历史 judge 503。
- 最终基线：`full-enhanced-modeA-r1-final.jsonl` 205/205、`full-enhanced-modeB-r1-final.jsonl` 205/205，均 `error=0`、`length=0`、`judge missing=0`、`judge error=0`。
- 传输方式：Mode A 201 non-streaming + 4 SSE；Mode B 203 non-streaming + 2 SSE；模型、max_tokens、temperature、prompt 与 judge rubric 未变。
- 保留 r1–retry8 全部产物与 trace；最终汇总见 `G0-final-summary.md`，逐题溯源见 `G0-r1-recovery-manifest.json`。
