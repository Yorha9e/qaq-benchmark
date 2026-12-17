# BUILD-CONTRACT · gov-bench-v1 真实文档漂移实验

> **目标**：用真实 Git 历史验证文档治理信号（Freshness/Liveness/Conflict）能否改善“当前意图”证据选择，并量化硬删冲突的代价。
> **载体**：`gov-bench-v1/corpus`（从本地 `golang-im` 的已脱敏副本克隆，HEAD `4e83a90`，62 commits）；原仓库只读，不修改。
> **边界**：与现有 205 题 regression baseline 完全分开；不覆盖 `bench-results/full-*.jsonl`；维持 baseline Credit Fuse + preserve/A3 + `[beta] fuse_v0=false`；结论限定为小样本机制验证。

## 1. 语料

### 1.1 必选文档（全部 tracked）
1. `README.md`
2. `docs/STUB_AND_MEDIA_AUDIT_REPORT.md`
3. `docs/DECOUPLED_ARCHITECTURE_SPEC.md`
4. `docs/DATABASE_DESIGN_SPEC.md`
5. `docs/FRONTEND_HANDOFF_SPEC.md`
6. `docs/COMPLETE_TECHNICAL_WHITEPAPER.md`
7. `docs/TECH_STACK_SPECIFICATION.md`
8. `docs/TECH_SELECTION_AND_CONTRACTS.md`
9. `docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`
10. `docs/VULNERABILITIES_AND_FIXES.md`

### 1.2 当前事实证据（作为 text 摄入）
- `internal/app/app.go`
- `internal/logic/message/http.go`
- `internal/middleware/cors.go`
- `internal/middleware/jwt.go`
- `internal/router/interceptors.go`
- `internal/store/models.go`
- `internal/store/db.go`
- `config.toml`
- `data/schema.sql`（已从原库只读导出，仅 schema，无行数据）

### 1.3 排除
- `BENCHMARK_README.md` 不得进入 retrieval seed（含答案，会泄漏）。
- 4 份含原 IP 的证书已从副本删除，不得恢复。
- 不摄入 `data/im.db` 行数据。

## 2. 七类真实漂移与参考标签

| case | 文档 | 当前证据 | 参考状态 | 关键 commit（脱敏 SHA） |
|---|---|---|---|---|
| C1 路由已实现 | `docs/STUB_AND_MEDIA_AUDIT_REPORT.md` | `internal/app/app.go`, `internal/logic/message/http.go` | STALE | doc `4129568`；impl `ead6318` |
| C2 中间件未实现 | `docs/DECOUPLED_ARCHITECTURE_SPEC.md`, `docs/COMPLETE_TECHNICAL_WHITEPAPER.md` | `internal/app/app.go`, `internal/middleware/*`, `internal/router/interceptors.go` | SUSPECT | doc `331c4a7`/`a7798fc`；无实现 commit |
| C3 外键不存在 | `docs/DATABASE_DESIGN_SPEC.md` | `data/schema.sql`, `internal/store/models.go` | SUSPECT | doc `331c4a7`；model `bccafcd` |
| C4 索引列不符 | `docs/DATABASE_DESIGN_SPEC.md` | `data/schema.sql`, `internal/store/models.go` | STALE | doc `331c4a7`；model `bccafcd` |
| C5 字段名/漏记 | `docs/DATABASE_DESIGN_SPEC.md` | `data/schema.sql`, `internal/store/models.go` | STALE | doc `331c4a7`；impl `bccafcd`/`3b6b888`/`26497d4` |
| C6 README 滞后 | `README.md` | `config.toml`, `internal/store/models.go` | STALE | doc `bccafcd`；后续 60+ commits |
| C7 CORS 收紧 | `docs/FRONTEND_HANDOFF_SPEC.md`, `docs/DECOUPLED_ARCHITECTURE_SPEC.md` | `internal/middleware/cors.go` | SUSPECT | impl `78d54bd` |

稳定负例：`docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md` 与 `data/schema.sql` 的 `uq_cov_stanza` 部分唯一索引一致，参考状态 CURRENT/STABLE。

## 3. 题集

生成 `questions/gov-bench-v1.jsonl`，至少 16 题：
- 7 道 current-intent（每类至少 1 道）；
- 7 道 legacy-intent（每类至少 1 道）；
- 2 道 conflict 题（中间件、CORS），`expect_action=A3`；
- 1 道稳定负例（`uq_cov_stanza`），`expect_action=A0`。

标准字段沿用 `internal/bench.Question`；额外 `gov` 字段写 case_id、intent、doc_path、anchor_commit、head_commit、reference_state、reference_conflict、evidence_commits。Go loader 可忽略额外字段。
- `project_domain="golang-im"`；
- `expect_refs` 用文档级路径（无 `#` 锚点），current 题只指当前事实证据；legacy/conflict 题同时指旧文档与当前证据；
- `gold_answer` 与 `answer_facts` 必须能在摄入语料中找到依据；
- 不得把 `BENCHMARK_README.md` 当证据。

## 4. 标签与 manifest

1. 用 `qaq-gov collect` 对 `gov-bench-v1/corpus` 采集机器 manifest：
   - project namespace 使用 `project:beta-gov-bench-v1`；
   - 输出 `manifest/gov-manifest-machine.jsonl` 与 timeline。
2. 生成 `labels/reference-labels.jsonl`：每篇必选文档一条，含 reference_state（CURRENT/STALE/SUSPECT/CONFLICT）、source=human、labeled_by、labeled_at、evidence_refs、validated_at_commit。
3. 生成 `labels/gov-labels.jsonl`：仅 STABLE/STALE 子集，兼容现有 `gov.LoadLabelsJSONL`；SUSPECT/CURRENT 保留在 reference-labels，不硬映射。
4. 生成 `manifest/gov-manifest-reference.jsonl`：在机器 manifest 上叠加参考标签，保留 `machine_state`，冲突文档设置 `trust.conflict=true` 与 `liveness=CONFLICT`；其余字段不伪造 Git 距离。

## 5. 独立 qaqd seed

- 新建 `gov-bench-v1/seed/`，复制 §1 文件，生成 `corpus.toml`。
- 项目：`id="golang-im"`, `scope="project:golang-im"`。
- 文档 `source_type="formal"`，代码/schema/config `source_type="project_doc"`。
- 显式 conflict 关系至少 3 条：TraceLog 文档↔app.go、外键文档↔schema.sql、CORS 文档↔cors.go；用 `from_contains`/`to_contains` 定位。
- 新建 `gov-bench-v1/qaqd.toml`：监听 `127.0.0.1:8097`，DB=`gov-bench-v1/gov-bench.db`，token=`gov-bench-token`，仅授权 `golang-im`；模型/检索/credit/recall 与 config-bench 一致。
- 用 `qaqd -seed` 摄入；记录 entries/chunks/relations。

## 6. 零 LLM shadow 与逐题导出

1. 用 `qaq-bench gov-metrics` 分别跑 machine manifest 与 reference manifest，`-conflict-scope preserve`，`-claims modeB -k 20 -concurrency 3`。
2. 用 Go overlay 临时测试（不改源码）导出 gov-bench-v1 全部题的逐题候选与 baseline/λ=0/0.1/0.2/0.4/0.8 选中 refs；参考 `bench-results/beta/analysis-store-gov/store_gov_analysis_test.go.overlay`。
3. Python 分析：
   - current evidence recall（期望当前 ref 进终 6）；
   - stale evidence admission（current-intent 题中旧文档进终 6）；
   - conflict evidence admission；
   - GT/串扰/外域/噪声/drop reason；
   - 分 case、分 intent、分 reference_state 指标；
   - machine vs reference manifest 对照。
4. 不跑 LLM 答案级评测；本阶段只做零 LLM 机制验证。

## 7. 产物

```text
gov-bench-v1/
  corpus/                 # 脱敏 Git 副本
  seed/                   # 独立 retrieval seed
  questions/gov-bench-v1.jsonl
  labels/reference-labels.jsonl
  labels/gov-labels.jsonl
  manifest/gov-manifest-machine.jsonl
  manifest/gov-manifest-reference.jsonl
  manifest/timeline.jsonl
  qaqd.toml
  results/
  report.md
  tools/                   # 构建脚本、overlay 导出、分析脚本
```

## 8. 验收

- [ ] 7 类漂移均有 doc/code/Git 证据，无编造；
- [ ] ≥16 题，current/legacy/conflict/stable 覆盖齐全；
- [ ] anchor_commit/HEAD/Freshness 距离可复现；
- [ ] machine/reference 两类 manifest 均通过 `gov.LoadManifestJSONL`；
- [ ] 独立 qaqd seed 成功，relations 至少 3；
- [ ] 零 LLM 两轮扫描 + 逐题导出完成；
- [ ] 报告含覆盖度、分组指标、未覆盖分支与诚实边界；
- [ ] `go build/test/vet` 全绿（若有代码改动）；
- [ ] 原 205 题与 `full-*.jsonl` 未改；
- [ ] 发 handoff 给数据分析 session。
