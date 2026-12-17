# gov-bench-v2 · 反馈闭环 Shadow 施工记录

> 时间：2026-12-02  
> 契约：`qaq-agent/BUILD-CONTRACT-FEEDBACK-SHADOW.md`  
> 状态：实现、审查闭环、独立 live demo、205 题零 LLM regression 均完成；无新增回归。

## 1. 目标与边界

把“反馈只入哈希链”升级为：

```text
反馈事件 → scoped shadow 状态 → 失效代次 → regression gate → rollback / replay
```

严格边界：

- 不写真实 `entries/relations/chunks/vectors`；
- 不重建或失效 baseline vector/recall 索引；
- 不接入 pipeline 动作层；
- 不调用 LLM；
- `applied_to_runtime=false`；
- gov fuse、Trust λ、prompt、credit、cap、路由轴继续冻结。

## 2. 实现落点

### 新增

- `qaq-agent/internal/feedback/{types,canonical,projection,gate,replay}.go`：纯事件契约、幂等 key、确定性投影、回归门、回放。
- `qaq-agent/internal/store/feedback_idempotency_test.go`：原子幂等与哈希链测试。
- `qaq-agent/internal/server/feedback_test.go`、`feedback_regression_test.go`、`feedback_cache_test.go`、`feedback_final_test.go`、`feedback_concurrency_test.go`。
- `qaq-agent/cmd/qaq-gov/feedback.go`、`feedback_test.go`、`feedback_regression_test.go`、`snapshot_regression_test.go`。
- `gov-bench-v2/tools/feedback_shadow_demo.py`：独立 live demo。

### 修改

- `internal/model/model.go`：反馈请求/响应增量扩展。
- `internal/store/{store,events,snapshot}.go`：幂等表、原子追加、增量读取、WAL 快照告警修正。
- `internal/server/{feedback,http,service,claims}.go`：鉴权、scope、版本绑定、状态/回放/回归/回滚 API、并发锁纪律。
- `internal/config/config.go`：`[beta] feedback_shadow=false`。
- `cmd/qaq-gov/main.go`：新增 `feedback-replay/feedback-gate/feedback-rollback`。
- `qaq-agent/README.md`：反馈闭环 Shadow 章节。

## 3. 核心语义

- 事件仍进原有 SHA256 哈希链；
- 幂等键包含 actor，避免不同用户投票被吞；
- ref 绑定当前 active/max-version entry；旧绑定标记 `STALE_BINDING` 并退出 gate；
- up/confirm 更新 shadow reputation；down 标记 review；correction 写 would-be supersede/conflict；gap 只登记；
- `cache_epoch/invalidation_required` 只描述 shadow 派生物，不声称真实索引已刷新；
- regression pass 只标 `shadow_validated=true`，不推进 runtime；
- rollback 追加事件，恢复历史 state hash；
- 增量投影缓存：bindings 变化重建，否则只吸收新事件；读路径也在 `feedbackMu` 内消费投影；
- 写路径逐条校验新批次链；已折叠前缀由缓存信任，完整性 oracle 是重建与读路径 `VerifyChain`；
- WAL 非空才提示少读风险；健康关闭库 strict snapshot 通过。

## 4. 审查闭环

- long-coder 实现；
- code-critic 首轮：P0=0、P1=3、P2=9；
- code-reviewer 修复 P1-01..03、P2-04..12；
- code-critic 复审：R-01 WAL 谓词、R-02 重复投影；
- code-reviewer 修复缓存与快照；
- code-critic 终审：F-01 增量链校验、F-02 读路径缓存；
- code-reviewer 修复后引入 P0-01 读写竞态；
- code-reviewer 修锁纪律并加并发测试；
- code-critic 发现并发测试不够强、replay 内嵌事件缺元数据；
- code-reviewer 强化确定性探针并同步 transition event；
- code-critic 最终结论：**CLEAN，findings=[]**；
- 全量 `go build/vet/test` 与 `go test -race ./...` 全绿。

## 5. 独立 live demo

临时服务：`127.0.0.1:8099`，独立 DB：`gov-bench-v2/results/feedback-shadow-demo/demo.db`，不污染 benchmark。

产物：

- `results/feedback-shadow-demo/summary.json`
- `gate.json/.md`
- `rollback.json/.md`
- `replay.json/.md`
- `replay-strict.json/.md`

实测：

1. ingest 生成 2 个 refs；
2. down → state version 1，`review=PENDING_REVIEW`，`cache_epoch=1`；
3. correction conflict → state version 2，两侧 `would_be_liveness=CONFLICT`，`cache_epoch=2`；
4. regression gate → **pass**，state version 3，`shadow_validated=true`，`applied_to_runtime=false`；
5. rollback 到 version 2 → state hash 与 gate 前逐字一致；
6. replay → 6 条 timeline items，`chain_verified=true`、`mismatches=0`；
7. writer 打开时 replay 显式披露 WAL 少读风险；checkpoint 后 `-strict-snapshot` 通过。

## 6. 回归

### 已通过

- 全量 Go build/test/vet/race；
- gov-bench-v2 slot shadow 反馈后复测：GT 18/18、current 12/16、stale 27/34、noise 2、selected 108、文档级 pair/dual 5/5、relation 级 A3 5/5+4/5+4/5+4/5，与反馈前逐项一致；
- 输出：`gov-bench-v2/results/feedback-shadow-regression/`。
- 205 题 Mode A/Mode B、legacy/beta 零 LLM evidence replay 与既有资格门归档逐项一致，无新增回归；
- 输出：`qaq-agent/bench-results/feedback-shadow-regression/`。

| 归档 | gate | matched | mismatched | skipped |
|---|---|---:|---:|---:|
| Mode A | legacy | 193/205 | 12 | 0 |
| Mode A | beta | 77/205 | 128 | 0 |
| Mode B | legacy | 129/205 | 40 | 36 |
| Mode B | beta | 147/205 | 22 | 36 |

## 7. 下一步

1. 更新 `HANDOFF-QAQ-v2打磨与上线.md`、全局交接与数据分析状态索引；
2. 发送回执给数据分析 session；
3. 反馈闭环保持 shadow；自动动作层继续冻结；
4. 后续进入 gen-v3 前，先评审 PRD 的反馈场景题与 regression gate 输入。
