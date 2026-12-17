# 架构设计 Session Brief：QAQ 高性能、可扩展、行为等价演进

> **generated_at**：2026-12-05T00:00:00Z  
> **用途**：启动架构设计 session，讨论高性能、资源效率、可扩展性与 adapter 标准化  
> **定位**：设计讨论优先，不要求本轮完成全部实现  
> **核心约束**：行为等价、主链路不退化、可观测、可回滚

---

## 1. 当前系统与阶段

QAK/QAQ 是面向多项目并行、知识密集型团队的知识问答 Agent Harness。

当前已完成：

- 五路召回 + RRF；
- Credit Fuse 基线；
- Trust / Freshness / Liveness 治理字段；
- 冲突条目级槽位保留 + shadow；
- 反馈闭环 shadow；
- regression gate、rollback、replay；
- gov-bench-v1/v2/v3、Store Gov、G0、judge-v2/v3、G1/G2/GEN-META、GT oracle、GV1 等机制验证；
- 默认保持 gen-v2、fuse_desc、context_budget=6。

本次架构演进只解决：

- 性能与资源效率；
- 吞吐与并发；
- 可扩展性；
- 模块边界；
- adapter 契约；
- 运行稳定性与可观测性。

不改变：

- 召回语义；
- credit 公式；
- 动作路由；
- 治理状态；
- prompt 内容；
- 默认参数；
- benchmark 题集与已发布结果。

---

## 2. 性能基线

### 2.1 Step 128k 正式基线

| 指标 | Mode A | Mode B |
|---|---:|---:|
| latency p50 | 14.754s | 10.692s |
| latency p95 | 57.709s | 53.048s |
| token p50 | 9,697 | 8,766 |
| error/length/judge missing | 0/0/0 | 0/0/0 |

### 2.2 MiMo 候选

| 指标 | Mode A | Mode B |
|---|---:|---:|
| latency p50 | 31.329s | 24.009s |
| latency p95 | 87.193s | 74.410s |
| 有效 completion tok/s | 约 34.9 | 约 37.0 |
| Step 有效 tok/s | 约 142.4 | 约 135.9 |

结论：MiMo token 更少但有效输出速度约慢 3.7–4 倍，说明模型服务/推理吞吐是重要瓶颈。

### 2.3 已知运行问题

- non-streaming 请求约 60 秒响应头超时；
- SSE 需要流式排空、尾随 usage 合并、截断 fail-closed；
- LLM 客户端需要 per-host 信号量，排队时间不能计入请求超时；
- 生成占端到端延迟绝大部分；
- 证据包增大显著推高 token 与延迟；
- SQLite/WAL 快照存在少读风险；
- feedback 投影缓存涉及共享可变状态与锁纪律。

---

## 3. 当前代码地图

| 模块 | 职责 |
|---|---|
| `cmd/qaqd` | 服务端 |
| `cmd/qaq-bench` | benchmark runner |
| `cmd/qaq-gov` | 治理采集/shadow/feedback CLI |
| `internal/server` | HTTP、鉴权、retrieve、feedback API |
| `internal/pipeline` | 检索 → credit/fuse → 动作 → 生成 → 引用回验 |
| `internal/recall` | dense/BM25/entity/title/time + RRF |
| `internal/credit` | 证据信用、归一化、fuse、动作阈值 |
| `internal/gov` | Trust/Freshness/Liveness、gov fuse |
| `internal/slots` | 冲突槽位保留与 shadow |
| `internal/feedback` | 事件投影、regression、rollback、replay |
| `internal/store` | SQLite、事件哈希链、快照 |
| `internal/vector` | 向量检索 |
| `internal/llm` | OpenAI 兼容 LLM/SSE 客户端 |
| `internal/adapter` | md/text/structured 文档解析 |

---

## 4. 架构设计目标

### 4.1 行为等价

- 同一输入下，answer/action/evidence/credit/citations/prompt body 逐字不变；
- shadow 开关行为不变；
- benchmark 质量指标不退化；
- 所有重构有 snapshot/replay/contract test。

### 4.2 高性能

- 降低 p50/p95 延迟；
- 提高吞吐与并发；
- 减少排队、重试、重复 embedding；
- 控制 token 与内存；
- 提高缓存命中率；
- 避免无界并发。

### 4.3 可扩展性

- 多项目/多租户隔离；
- 水平扩展检索与生成；
- adapter 可插拔；
- 存储可迁移；
- 事件/反馈可回放。

### 4.4 可观测与可回滚

- 每阶段耗时、token、队列、缓存命中可观测；
- 灰度开关；
- 一键回滚；
- 审计链完整。

---

## 5. 重点讨论问题

### 5.1 工作负载与 SLO

- 目标 QPS、并发、p50/p95/p99；
- 读写比例；
- 平均/长尾 prompt 长度；
- 多项目并行规模；
- 可用性与错误预算。

### 5.2 并发模型

- 检索 fan-out 并发；
- embedding 批量/池化；
- LLM per-host 信号量与队列；
- 生成并发上限；
- 背压与超时；
- SSE 连接管理。

### 5.3 缓存策略

- query embedding cache；
- 召回结果 cache；
- prompt/evidence cache；
- feedback projection cache；
- 缓存失效与版本绑定；
- 多项目缓存隔离。

### 5.4 检索与生成解耦

- 检索、治理、生成是否异步化；
- 流式生成与证据预取；
- 分阶段预算；
- ReAct/Adaptive RAG 的预算调度；
- 生成失败降级。

### 5.5 存储与事件

- SQLite 适用边界；
- WAL/checkpoint 策略；
- 事件哈希链与投影缓存；
- 读写分离；
- 反馈状态版本与回滚。

### 5.6 Adapter

- SourceAdapter 契约；
- 文档解析、切块、entry/chunk 生成；
- 批量摄入；
- 增量更新；
- 失败重试与幂等；
- 企业 GitLab/Confluence 接入预留。

### 5.7 迁移与回滚

- 分阶段重构顺序；
- feature flag；
- shadow 对照；
- snapshot/contract/regression 测试；
- 回滚路径。

---

## 6. 建议架构原则

- **行为等价优先**：先证明不变，再谈性能；
- **生成与检索解耦**：避免 LLM 阻塞检索线程；
- **有界并发**：所有队列、信号量、预算都有上限；
- **缓存显式版本化**：不能出现脏缓存；
- **adapter 只做适配**：不重建企业治理系统；
- **shadow 先行**：新架构先影子运行；
- **可观测性内建**：每个阶段都有耗时、token、错误和版本；
- **回滚默认可用**：任何优化都能关闭并恢复基线。

---

## 7. 非目标

- 不开启自动动作层；
- 不启用 gov fuse；
- 不调 Trust λ；
- 不改 prompt/credit/cap/路由；
- 不把代码/schema/config 放回文档-only 候选；
- 不实现完整企业权限/审批；
- 不建设完整代码依赖图；
- 不在本轮重跑所有 benchmark。

---

## 8. 现有设计资产

- `qaq-agent/bench-results/analysis/架构与Adapter设计提案-2026-12-03.md`
- `qaq-agent/ADAPTER-CONTRACT-DRAFT.md`
- `qaq-agent/bench-results/analysis/diagrams/arch-map-qaq-2026-12-02.html`
- `qaq-agent/bench-results/analysis/diagrams/diagram-data-flow-2026-12-02.html`
- `qaq-agent/bench-results/analysis/diagrams/diagram-governance-state-machine-2026-12-02.html`
- `qaq-agent/bench-results/analysis/diagrams/diagram-feedback-loop-2026-12-02.html`
- `qaq-agent/BUILD-CONTRACT-SLOT-SHADOW.md`
- `qaq-agent/BUILD-CONTRACT-FEEDBACK-SHADOW.md`

---

## 9. 后续数据预留

架构设计应预留以下数据插槽：

- `final_regression_r2`：最终质量与性能基线；
- `react_1`：自适应召回循环的轮数、query、预算消耗；
- `load_test`：QPS、p50/p95/p99、内存、CPU、缓存命中；
- `adapter_contract`：企业接入契约版本；
- `migration_plan`：分阶段迁移与回滚方案。

缺失数据标 `pending / 待回填`，不得编造。

---

## 10. 建议产出

1. 目标架构图（当前 vs 目标）；
2. 性能瓶颈清单与优先级；
3. 并发/缓存/存储/adapter 设计方案；
4. 分阶段迁移路线；
5. 行为等价与性能验收指标；
6. 风险与回滚方案；
7. 待决策问题清单。

---

## 11. 验收原则

- 行为等价测试通过；
- benchmark 质量不退化；
- p50/p95 或吞吐有可测量改善；
- 无无界并发/无界队列；
- 缓存可失效、可回滚；
- adapter 契约可独立测试；
- 所有阶段可观测、可审计。
