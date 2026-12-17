# G0 正式基线汇总（2026-12-03）

> 状态：**`completed_with_transport_recovery`**  
> 基线：`step-5-preview + max_tokens=131072 + temperature=0 + gen-v2 + judge-v2`  
> 数据卫生：Mode A/B 均 205/205，`error=0`、`length=0`、`judge missing=0`、`judge error=0`。

## 1. 核心指标

| 指标 | Mode A | Mode B |
|---|---:|---:|
| judge correct | 92/205（44.88%） | 78/205（38.05%） |
| machine_ok | 42/137（30.66%） | 53/137（38.69%） |
| ref_hit | 111/205 | 123/205 |
| ref_strict | 107/137 | 121/137 |
| crosstalk questions | 32/205 | 3/205 |
| escalation_ok | 146/205 | 146/205 |
| fact_count_match | 205/205 | 205/205 |
| fact_alignment_fallback | 12 | 8 |
| verdict_correct_conflict | 8 | 10 |
| total tokens | 1,894,478 | 1,681,585 |
| token p50 / p95 | 9,697 / 16,562 | 8,766 / 17,088 |
| latency p50 / p95 | 14,754ms / 57,709ms | 10,692ms / 53,048ms |
| latency max | 122,188ms | 120,529ms |

## 2. SSE 恢复结论

- 初始 non-streaming 全量运行出现 20 次上游 HTTP 502；多轮补跑后仍有 5 题稳定在约 60 秒返回 `http2: timeout awaiting response headers`。
- 为 LLM 客户端增加默认关闭的 `stream` 开关，支持 OpenAI 兼容 SSE 聚合；`internal/llm`、`internal/config`、`internal/bench` 测试、全量构建与 `go vet` 通过。
- 使用 `config-step-128k-sse.toml` 只重跑剩余 5 题，全部生成成功；随后用 SSE 修复 1 个 judge 502 和 1 个历史 judge 503。
- 最终 Mode A 201 行为 non-streaming、4 行为 SSE；Mode B 203 行为 non-streaming、2 行为 SSE。模型、max_tokens、temperature、prompt 与 judge rubric 均未改变。

## 3. 产物

- `full-enhanced-modeA-r1-final.jsonl`：SHA-256 `72eb7ed723f8e0314bad9930c394d70edff83913c3102eae26bfc849bf58027d`
- `full-enhanced-modeB-r1-final.jsonl`：SHA-256 `d61eaf56ba2a23b3d63d8f4b450f70632ccad90c9abb3630457f2bda643b1ede`
- `G0-r1-recovery-manifest.json`：逐题来源 run、各轮哈希、传输方式与最终摘要。
- `G0-r1-invalid-summary.md`：初始事故与恢复过程。
- `config-step-128k.toml`：non-streaming 基线配置。
- `config-step-128k-sse.toml`：SSE 恢复配置。

## 4. 边界

- 当前有效基线是**混合传输恢复**，不是单次纯 non-streaming 或纯 SSE 全量运行；模型与评分口径不变，但传输方式已逐行记录。
- 若要求严格单传输可复现，应后续用 SSE 全量重跑一次；当前结果满足阶段计划的数据卫生门禁，可进入 G0 剩余回归与候选分析。

## 5. G0 剩余回归

### gov-bench-v2

- 18 题 action probe：A0 17、A3 1，errors 0。
- current answer accuracy 7/7；exact action 7/18。
- observable policy 8/18；oracle upper bound 18/18；action differences 11。
- 零 LLM export、machine/reference/doc-scope metrics 与 analysis 已刷新到 G0 目录，未覆盖已发布 gov results。

### B1 current/stale

- current claim supported 2/3；false current claim 1/3。
- stale warning present 10/15；legacy bilateral 2/3。
- action routing error 11/18，其中 overanswer 5、should-ask 5、wrong-grade 1。

### B2 答案支撑度

| 指标 | Mode A | Mode B |
|---|---:|---:|
| fully / partial / unsupported / unjudgeable | 57 / 47 / 46 / 55 | 64 / 45 / 41 / 55 |
| B5 | 77/133 | 84/148 |
| in-place unused | 3 | 1 |
| ref_hit / ref_strict 复算 | 111 / 107 | 123 / 121 |

### 反馈场景

- 43/43 通过，`synthetic=true`，`applied_to_runtime=false`。

### judge consistency

- Mode A：205/205 可比；fully consistent 168/205=81.95%；correct agreement 187/205=91.22%；verdict agreement 185/205=90.24%；fact count agreement 205/205；original/repeat judge errors 均为 0。
- Mode B r1：仅 155/205 可比，50 次 repeat judge 网络错误（DNS/TLS/连接重置），该轮不作为完整一致性结果。
- Mode B r2：205/205 可比；fully consistent 176/205=85.85%；correct agreement 189/205=92.20%；verdict agreement 189/205=92.20%；fact count agreement 205/205；original/repeat judge errors 均为 0。
- G0 最终回归总账：`G0-regression-summary.json`，状态 `completed`。

### judge-v3 证据感知复评

- 金标准切片：18/18 原争议细节 supported；Mode A 0 unsupported/0 arbitration；Mode B 额外检出 1 条真实来源归属错误；0 evidence truncated。
- Mode A 全量：199 judged、157 automatic denominator、97 correct=61.78%；42 arbitration、6 no-evidence；supported/unsupported/unverifiable claims=1503/12/66。
- Mode B 全量：171 judged、142 automatic denominator、81 correct=57.04%；29 arbitration、34 no-evidence；supported/unsupported/unverifiable claims=1186/17/50。
- 同题可比子集：Mode A v2→v3 修复 14、新增判错 6、净增 8；Mode B 修复 17、新增判错 5、净增 12。
- v3 自动正确率分母与 v2 不同，不能直接比较；详细对账见 `judge-v3-vs-v2.md`。

## 6. 失败样例初判

- Mode A crosstalk 32/165，但 B5 交集仅 7；引用纪律主要改善串扰与事故成本，不应宣称能解决大部分 B5。
- judge-v3 修复了 judge-v2 的证据盲区 false negative，并引入更严格的 A3 动作门禁；v2/v3 应双轴保留，不静默替换。
- G1 方向升级为“断言—证据边界”；详细分析见 `G0-failure-analysis.md` 与 `judge-v3-vs-v2.md`。
