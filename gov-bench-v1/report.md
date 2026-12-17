# gov-bench-v1 真实文档漂移实验报告

- generated_at: `2026-12-01T15:38:48Z`
- corpus HEAD: `4e83a9003d2af9f33e1826897527f657a2cb6dcb`（62 commits）
- 实验边界：17 题小样本、零 LLM、机制验证；不跑答案级评测，不改 205 题 regression baseline。
> **范围纠正（`ho_689fd66ddab7`）**：实际知识库不含代码。v1 为验证文档漂移，把代码/schema/config 作为当前事实源放进候选集；因此 C1/C2 代码召回失败、λ>0 挤压 NOT_COVERED 代码证据，只能解释为 v1 实验设置下的 coverage cohort 现象，**不能直接视为产品缺陷或外推文档-only 场景**。v2 应改为文档-only，代码仅作离线 ground truth。

## 1. 结论摘要

1. **machine manifest 没有治理分辨力**：31 篇 Git Markdown 的 machine liveness 为 30 UNKNOWN + 1 CURRENT；代码/schema/config 为 NOT_COVERED。因此 λ 各点彼此排序与指标完全相同（GT 15/17、current ref recall 18/33、current-intent stale admission 5/7、noise 0）；与 baseline 的 current ref recall 差异 17/33→18/33 仅来自 credit-fuse→norm_sim 公式切换。`gated_baseline` 与 baseline 完全一致（门在 machine 口径下无事可做）。
2. **reference manifest 的收益来自「资格门」，公式切换是第二段**：三种 score_mode 明确分开——`baseline_credit_fuse`（原 credit fuse，**无** Gov 资格门）、`credit_fuse_gated`（原 credit fuse **+** Gov 资格门）、`gov_fuse_v0(λ=…)`（资格门 + V0 公式）。current-intent stale admission：**资格门单独** 5/7→4/7；**公式切换**（credit fuse → 纯 norm_sim）再压到 3/7。current-intent focus 的 current ref recall **持平 7/13**（三个 arm 一致）；总体 current ref recall 17/33→18/33。
3. **λ>0 不是单调改善**：reference λ=0.2 的 current-intent stale admission 4/7、current ref recall 降至 6/13、noise 升至 4；λ=0.8 时 current GT 仅 0/7、current ref recall 0/13、noise 7。**在 v1 代码候选设置下**，高 λ 优先抬升有治理标签的文档，反而挤压 NOT_COVERED 的代码/schema 证据；该现象不能直接外推文档-only 产品。
4. **preserve 保留冲突，但不保证双面都进终 6**（A3 就绪度只看 pair/dual，**不引用全局冲突命中率**）：冲突题 GT 2/2；machine 各 arm 的 conflict pair = 0/5→0/5→2/5→2/5→2/5→2/5→2/5（λ 各点恒 2/5，baseline/gated_baseline 为 0/5）；reference = 0/5→0/5→2/5→1/5→1/5→0/5→0/5；dual（至少一个旧文档 + 一个当前实现证据同时进终 6）在 reference λ≥0.4 掉到 0/2、λ=0.8 0/2（machine 全程 1/2）。中间件题始终没有选中 app.go/interceptors.go 当前实现侧 → A3 双面就绪度仍不足。
5. **硬删冲突的代价主要是证据可见性**：entry 硬删剔除 29 个 conflict 候选（13 个 GT 实例），doc 硬删剔除 95 个（31 个 GT 实例）。λ=0.2 时聚合 GT 仍可 15/17，因为其他 GT refs 顶替；但冲突面被抹掉，λ=0.8 时 doc 硬删 GT 降至 9/17。
6. **built-in 串扰/外域 100% 是路径域伪影**：旧 scorer 把 `docs`/`internal` 当 domain；按 `hit.Meta.ProjectID` 纠正后为 0/102。本轮单项目，串扰分支不适用。

## 2. 七类真实漂移与稳定负例

| case | 旧文档 | 当前证据 | Git 证据 | 参考状态 |
|---|---|---|---|---|
| C1 | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | internal/app/app.go; internal/logic/message/http.go | doc 4129568; impl ead6318 | STALE |
| C2 | docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | internal/app/app.go; internal/middleware/*; internal/router/interceptors.go | doc 331c4a7/a7798fc; 无实现 commit | SUSPECT |
| C3 | docs/DATABASE_DESIGN_SPEC.md | data/schema.sql; internal/store/models.go | doc 331c4a7; model bccafcd | SUSPECT |
| C4 | docs/DATABASE_DESIGN_SPEC.md | data/schema.sql; internal/store/models.go | doc 331c4a7; model bccafcd | STALE |
| C5 | docs/DATABASE_DESIGN_SPEC.md | data/schema.sql; internal/store/models.go | doc 331c4a7; impl bccafcd/3b6b888/26497d4 | STALE |
| C6 | README.md | config.toml; internal/store/models.go | doc bccafcd; 后续 60 commits | STALE |
| C7 | docs/FRONTEND_HANDOFF_SPEC.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md | internal/middleware/cors.go | impl 78d54bd | SUSPECT |
| STABLE | docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md | data/schema.sql; internal/store/db.go | doc ead6318; index 1126522 | STABLE |

所有 anchor/HEAD/Freshness 均由 `qaq-gov collect` 从 corpus Git 历史计算；reference manifest 逐字保留 machine manifest 的 `freshness` 与 `liveness.machine_state`，未伪造代码/schema/config 的 Git 距离。

## 3. 题集、标签与 manifest

- 题集：17 题 = 7 current / 7 legacy / 2 conflict / 1 stable；每题含标准 `internal/bench.Question` 字段与 `gov` 元数据。
- `expect_refs`：current 仅当前事实证据；legacy/conflict 同时含旧文档与当前证据；stable 含稳定文档与 schema/db.go。
- reference labels：10 篇必选文档各一条；`gov-labels.jsonl` 仅 3 条**非冲突** STABLE/STALE 兼容子集（`DATABASE_DESIGN_SPEC.md` 因显式 conflict 关系被排除——同一篇不能既是 CONFLICT 又是 STALE）。
- machine/reference manifest：各 31 行；timeline 62 行；两者均通过 `gov.LoadManifestJSONL`。
- `qaq-gov validate` 的状态分布与标签质量只读 `liveness.machine_state`，因此 `validate-reference.json` 与 machine 版字节相同（30 UNKNOWN 是预期，不代表人工标签未生效）；人工标签是否生效以 §5.1 的 `stale_current_intent` drop（reference 23 / machine 0）为准。

| doc | reference_state | reference_conflict | effective_state (preserve) | stale gateable | anchor | commit_distance | machine_state |
|---|---|---:|---:|---:|---:|---:|---|
| `README.md` | STALE | false | STALE | true | bccafcd | 60 | UNKNOWN |
| `docs/STUB_AND_MEDIA_AUDIT_REPORT.md` | STALE | false | STALE | true | 4129568 | 20 | UNKNOWN |
| `docs/DECOUPLED_ARCHITECTURE_SPEC.md` | SUSPECT | true | CURRENT | false | 331c4a7 | 61 | UNKNOWN |
| `docs/DATABASE_DESIGN_SPEC.md` | STALE | true | CURRENT | false | 331c4a7 | 61 | UNKNOWN |
| `docs/FRONTEND_HANDOFF_SPEC.md` | SUSPECT | true | CURRENT | false | 6acfbf2 | 6 | UNKNOWN |
| `docs/COMPLETE_TECHNICAL_WHITEPAPER.md` | SUSPECT | false | CURRENT | false | a7798fc | 1 | UNKNOWN |
| `docs/TECH_STACK_SPECIFICATION.md` | SUSPECT | false | CURRENT | false | 331c4a7 | 61 | UNKNOWN |
| `docs/TECH_SELECTION_AND_CONTRACTS.md` | SUSPECT | false | CURRENT | false | 331c4a7 | 61 | UNKNOWN |
| `docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md` | STABLE | false | STABLE | false | ead6318 | 19 | UNKNOWN |
| `docs/VULNERABILITIES_AND_FIXES.md` | SUSPECT | false | CURRENT | false | 331c4a7 | 61 | UNKNOWN |

**effective state 口径**：preserve（生产语义）下文档级 CONFLICT **不连坐**，改按条目 status 映射（seed 内 355 条 entry 全是 active → CURRENT）；SUSPECT 同理走条目映射。因此：

- `effective_state` 分布：{"CURRENT": 7, "STABLE": 1, "STALE": 2} —— **effective CONFLICT = 0、effective SUSPECT = 0**（preserve 下二者等价，见 §8）。
- `stale_gateable` 的文档只有 ['README.md', 'docs/STUB_AND_MEDIA_AUDIT_REPORT.md']（2 篇）。
- 7 道 current-intent 题里**只有 C1/C6 两题可门控**（其余 5 题的 stale_refs 是 SUSPECT/CONFLICT 文档，preserve 下映射为 CURRENT，stale gate 命不中）。
- 因此 current-intent stale admission 的**可达区间 = [3/7, 5/7]**（下界=baseline 命中题去掉全部可门控题，上界=baseline 命中题与全部可门控题的并集）；实测 baseline 5/7、gated_baseline 4/7、λ=0 3/7 落在区间内。
- `DATABASE_DESIGN_SPEC.md` 文档级参考标签为 STALE（C4/C5），C3 案例级为 SUSPECT；因显式外键 conflict 关系，reference manifest 的 liveness 为 CONFLICT → preserve 下 effective CURRENT → 不会被 stale gate 剔除。

## 4. 独立 seed 与 qaqd

- `qaqd.toml`：`127.0.0.1:8097`，DB `gov-bench-v1/gov-bench.db`，token `gov-bench-token`，仅授权 `golang-im`；model/retrieval/credit/recall 与 `config-bench.toml` 逐段一致。
- seed：19 文件（10 formal 文档 + 9 project_doc 代码/schema/config），4 条显式 conflict 关系。
- **文件顺序是确定性契约**：`seed/corpus.toml` 头部写明「`[[files]]` 出现顺序 = 摄入顺序 = alias 正典判定顺序」；当前顺序指纹 `seed_order_sha256 = b427323c192da8cbb409608fc26ea26819c136197f4382065cdd70ba4f2318a8`（见 `results/build-summary.json`）。重排会改变 alias 方向 → 改变 auth×0.9 折价落点 → 改变 baseline credit fuse 排序（详见 §8）。
- 首次 seed：355 entries / 355 chunks / 57 relations（53 alias + 4 conflict）。
- 强制停止后重开并重复 seed：`idempotent=true`，计数仍 355/355/57；检索与健康检查通过。
- 8096 原服务未动；8097 为独立进程。

## 5. 扫描口径与覆盖度

- 主扫描：machine/reference manifest，`-conflict-scope preserve -claims modeB -k 20 -concurrency 3`，λ=0/0.1/0.2/0.4/0.8；逐题导出同口径。
- **三个 score_mode**：`baseline_credit_fuse`（原 credit fuse，无 Gov 资格门）、`credit_fuse_gated`（原 credit fuse + Gov 资格门 = `gated_baseline`）、`gov_fuse_v0(λ=…)`（资格门 + V0 公式）。三臂都在**同一道 beta 准入门**上，差别只在 Gov 资格门与打分公式。
- 同一候选池：pool 657，admitted 419，prefilter `not_qualified=238`，`deprecated=0`，`anchor_unresolved=0`。
- GT：严格文档路径匹配，不使用 alias family，避免自动 alias 抬高命中（alias 口径的对照见 §5.5）。
- current evidence recall：`gov.current_refs` 进终 6 的 ref 微召回与题级 any/all。
- stale admission：`gov.stale_refs` 文档进终 6；主结论分母 focus 在 7 道 current-intent。
- **conflict 指标有两个口径，必须分开读**：
  - `global_conflict_doc_hit_rate`（表中「global conflict hit」列）：全库口径——终 6 里出现了**任一**全局 conflict 文档或条目 conflict flag。**它不是本题冲突暴露**，与题目无关，只说明该轮证据集里有冲突面；不可用来论证「冲突被呈现给用户」。
  - `question_conflict_exposure`（表中「question conflict exposure」列）：题限定口径——只统计本题 `gov.stale_refs`/`gov.current_refs` 里的 conflict 文档，**以及这些文档在显式 conflict 关系中的对端**，进入终 6 的证据条数。
  - A3 双面就绪度用 `pair`/`dual`（§5.3），不用上面任何一个。
- noise：非 GT 且 `norm_sim<0.5` 的选中证据。
- drop reason：Fuse 资格门原因；prefilter 单列。

### 5.1 总体指标

| manifest | arm | score_mode | GT | current ref recall | current q-any | stale admission | global conflict hit¹ | question conflict exposure² | noise | drop reasons |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| machine | baseline | baseline_credit_fuse | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | gated_baseline | credit_fuse_gated | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | lambda_0.0 | gov_fuse_v0(λ=0.0) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | lambda_0.1 | gov_fuse_v0(λ=0.1) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | lambda_0.2 | gov_fuse_v0(λ=0.2) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | lambda_0.4 | gov_fuse_v0(λ=0.4) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| machine | lambda_0.8 | gov_fuse_v0(λ=0.8) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| reference | baseline | baseline_credit_fuse | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | {} |
| reference | gated_baseline | credit_fuse_gated | 15/17 | 17/33 | 12/17 | 12/17 | 12/17 | 11/17 | 1 | {"stale_current_intent": 23} |
| reference | lambda_0.0 | gov_fuse_v0(λ=0.0) | 15/17 | 18/33 | 12/17 | 11/17 | 11/17 | 11/17 | 0 | {"stale_current_intent": 23} |
| reference | lambda_0.1 | gov_fuse_v0(λ=0.1) | 15/17 | 16/33 | 12/17 | 13/17 | 15/17 | 11/17 | 3 | {"stale_current_intent": 23} |
| reference | lambda_0.2 | gov_fuse_v0(λ=0.2) | 15/17 | 15/33 | 12/17 | 13/17 | 15/17 | 11/17 | 5 | {"stale_current_intent": 23} |
| reference | lambda_0.4 | gov_fuse_v0(λ=0.4) | 14/17 | 7/33 | 6/17 | 14/17 | 15/17 | 12/17 | 8 | {"stale_current_intent": 23} |
| reference | lambda_0.8 | gov_fuse_v0(λ=0.8) | 10/17 | 0/33 | 0/17 | 14/17 | 15/17 | 12/17 | 14 | {"stale_current_intent": 23} |

¹ 全库口径：终 6 出现任一全局 conflict 文档/条目 flag，**不是本题冲突暴露**（见 §5 口径说明）。
² 题限定口径：只算本题 stale_refs/current_refs 里的 conflict 文档 + 其显式关系对端。
本表分母 = 全部 17 题；current-intent 专项（分母 7 题）见 §5.2。

### 5.2 Current-intent focus

| manifest | arm | GT | current ref recall | stale doc admission | global conflict hit¹ | question conflict exposure² | noise |
|---|---|---:|---:|---:|---:|---:|---:|
| machine | baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | gated_baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | lambda_0.0 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | lambda_0.1 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | lambda_0.2 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | lambda_0.4 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| machine | lambda_0.8 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| reference | baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 | 0 |
| reference | gated_baseline | 5/7 | 7/13 | 4/7 | 5/7 | 4/7 | 1 |
| reference | lambda_0.0 | 5/7 | 7/13 | 3/7 | 4/7 | 4/7 | 0 |
| reference | lambda_0.1 | 5/7 | 7/13 | 4/7 | 7/7 | 4/7 | 3 |
| reference | lambda_0.2 | 5/7 | 6/13 | 4/7 | 7/7 | 4/7 | 4 |
| reference | lambda_0.4 | 4/7 | 4/13 | 5/7 | 7/7 | 5/7 | 5 |
| reference | lambda_0.8 | 0/7 | 0/13 | 5/7 | 7/7 | 5/7 | 7 |

¹ 全库口径，非本题冲突暴露。² 题限定口径（见 §5）。分母 = 7 道 current-intent 题。

### 5.3 Conflict-intent focus 与双面就绪度

`pair` = 显式 conflict 关系两端文档同时进终 6；`dual` = 至少一个旧文档与一个当前实现证据同时进终 6。二者是 A3 就绪度；**全局 conflict 命中率不参与该判断**。

| manifest | arm | GT | global conflict doc evidence¹ | global conflict flag evidence¹ | question-scoped conflict evidence² | pair | dual |
|---|---|---:|---:|---:|---:|---:|---:|
| machine | baseline | 2/2 | 3 | 1 | 4 | 0/5 | 1/2 |
| machine | gated_baseline | 2/2 | 3 | 1 | 4 | 0/5 | 1/2 |
| machine | lambda_0.0 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| machine | lambda_0.1 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| machine | lambda_0.2 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| machine | lambda_0.4 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| machine | lambda_0.8 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| reference | baseline | 2/2 | 3 | 1 | 4 | 0/5 | 1/2 |
| reference | gated_baseline | 2/2 | 4 | 1 | 5 | 0/5 | 1/2 |
| reference | lambda_0.0 | 2/2 | 5 | 4 | 7 | 2/5 | 1/2 |
| reference | lambda_0.1 | 2/2 | 6 | 3 | 7 | 1/5 | 1/2 |
| reference | lambda_0.2 | 2/2 | 6 | 3 | 7 | 1/5 | 1/2 |
| reference | lambda_0.4 | 2/2 | 6 | 3 | 6 | 0/5 | 0/2 |
| reference | lambda_0.8 | 2/2 | 6 | 3 | 6 | 0/5 | 0/2 |

¹ 全库口径（不是本题冲突暴露）。² 题限定口径：本题 stale_refs/current_refs 的 conflict 文档 **+ 其显式关系对端**（对端可能本身不是 conflict 文档，这正是「双面」要看的东西）。

### 5.4 Machine vs reference 选中集合变化

| arm | same | set changed | order only |
|---|---:|---:|---:|
| baseline | 17 | 0 | 0 |
| gated_baseline | 10 | 7 | 0 |
| lambda_0.0 | 10 | 7 | 0 |
| lambda_0.1 | 2 | 13 | 2 |
| lambda_0.2 | 2 | 15 | 0 |
| lambda_0.4 | 2 | 15 | 0 |
| lambda_0.8 | 2 | 15 | 0 |

### 5.5 alias-family 敏感性（GT 口径对照）

- 严格路径 GT（正文口径）vs alias 家族 GT：`qaq-bench gov-metrics -db gov-bench-v1/gov-bench.db -manifest manifest/gov-manifest-reference.jsonl -conflict-scope preserve -claims modeB -k 20 -concurrency 3`（family 口径），与同参数 `-db ""` 的严格路径扫描对照。
- **题级 GT 完全相同**（baseline 15/17、family 15/17；各 λ 点也相同），**但 ref 级 GT 被家族口径显著抬高**：

| arm | 严格路径 ref 命中 | 家族口径 ref 命中 | 家族多算的 ref |
|---|---:|---:|---:|
| baseline | 28/47 | 39/35 | 11 |
| gated_baseline | 28/47 | 40/35 | 12 |
| lambda_0.0 | 31/47 | 42/35 | 11 |
| lambda_0.1 | 30/47 | 38/35 | 8 |
| lambda_0.2 | 29/47 | 34/35 | 5 |
| lambda_0.4 | 21/47 | 28/35 | 7 |
| lambda_0.8 | 14/47 | 24/35 | 10 |

- 原因：自动 alias 把 53 条关系（24 条跨文件）连成两个**巨家族**：

| 家族根 | 成员数 | 成员 |
|---|---:|---|
| `docs/COMPLETE_TECHNICAL_WHITEPAPER.md` | 6 | `docs/COMPLETE_TECHNICAL_WHITEPAPER.md`; `docs/DATABASE_DESIGN_SPEC.md`; `docs/DECOUPLED_ARCHITECTURE_SPEC.md`; `docs/FRONTEND_HANDOFF_SPEC.md`; `docs/TECH_SELECTION_AND_CONTRACTS.md`; `docs/TECH_STACK_SPECIFICATION.md` |
| `internal/app/app.go` | 7 | `internal/app/app.go`; `internal/logic/message/http.go`; `internal/middleware/cors.go`; `internal/middleware/jwt.go`; `internal/router/interceptors.go`; `internal/store/db.go`; `internal/store/models.go` |

- 家族口径会把「选了 cors.go」判成「命中了 app.go 的期望 ref」（同一代码家族），把「选了 DECOUPLED」判成「命中了 DATABASE_DESIGN 的期望 ref」（同一文档家族）——**这正是正文坚持严格路径 GT 的原因**：家族口径的 ref 命中率不能用来回答「引用的是不是那一篇文档」。

## 6. 分组指标（reference manifest）

完整 7 arm 分组数据见 `results/analysis-summary.json`；下表列 baseline/gated_baseline/lambda_0.0/lambda_0.2/lambda_0.8。
列含义：`GT` 题级命中；`cur` current ref 微召回；`staleQ` 题级 stale admission；`gconf` 全局 conflict 命中率（**非本题冲突暴露**）；`qconf` 题限定 conflict 暴露；`noise` 低相关非 GT 选中数。

### 6.1 分 case

| case | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
| C1 | baseline | 2 | 1/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 0/2; noise 0 |
| C1 | gated_baseline | 2 | 1/2; cur 1/4; staleQ 1/2; gconf 2/2; qconf 0/2; noise 0 |
| C1 | lambda_0.0 | 2 | 1/2; cur 1/4; staleQ 1/2; gconf 2/2; qconf 0/2; noise 0 |
| C1 | lambda_0.2 | 2 | 1/2; cur 1/4; staleQ 1/2; gconf 2/2; qconf 0/2; noise 0 |
| C1 | lambda_0.8 | 2 | 1/2; cur 0/4; staleQ 1/2; gconf 2/2; qconf 0/2; noise 0 |
| C2 | baseline | 3 | 2/3; cur 0/9; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C2 | gated_baseline | 3 | 2/3; cur 0/9; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C2 | lambda_0.0 | 3 | 2/3; cur 0/9; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C2 | lambda_0.2 | 3 | 2/3; cur 0/9; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C2 | lambda_0.8 | 3 | 2/3; cur 0/9; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C3 | baseline | 2 | 2/2; cur 2/4; staleQ 1/2; gconf 1/2; qconf 1/2; noise 0 |
| C3 | gated_baseline | 2 | 2/2; cur 2/4; staleQ 1/2; gconf 1/2; qconf 1/2; noise 0 |
| C3 | lambda_0.0 | 2 | 2/2; cur 3/4; staleQ 1/2; gconf 1/2; qconf 1/2; noise 0 |
| C3 | lambda_0.2 | 2 | 2/2; cur 3/4; staleQ 1/2; gconf 2/2; qconf 1/2; noise 0 |
| C3 | lambda_0.8 | 2 | 1/2; cur 0/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 2 |
| C4 | baseline | 2 | 2/2; cur 4/4; staleQ 1/2; gconf 1/2; qconf 2/2; noise 0 |
| C4 | gated_baseline | 2 | 2/2; cur 4/4; staleQ 1/2; gconf 1/2; qconf 2/2; noise 0 |
| C4 | lambda_0.0 | 2 | 2/2; cur 4/4; staleQ 1/2; gconf 1/2; qconf 2/2; noise 0 |
| C4 | lambda_0.2 | 2 | 2/2; cur 3/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| C4 | lambda_0.8 | 2 | 1/2; cur 0/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 2 |
| C5 | baseline | 2 | 2/2; cur 4/4; staleQ 1/2; gconf 1/2; qconf 2/2; noise 0 |
| C5 | gated_baseline | 2 | 2/2; cur 4/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 1 |
| C5 | lambda_0.0 | 2 | 2/2; cur 4/4; staleQ 1/2; gconf 1/2; qconf 2/2; noise 0 |
| C5 | lambda_0.2 | 2 | 2/2; cur 2/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 3 |
| C5 | lambda_0.8 | 2 | 1/2; cur 0/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 5 |
| C6 | baseline | 2 | 2/2; cur 1/3; staleQ 2/2; gconf 0/2; qconf 0/2; noise 0 |
| C6 | gated_baseline | 2 | 2/2; cur 1/3; staleQ 1/2; gconf 0/2; qconf 0/2; noise 0 |
| C6 | lambda_0.0 | 2 | 2/2; cur 1/3; staleQ 1/2; gconf 0/2; qconf 0/2; noise 0 |
| C6 | lambda_0.2 | 2 | 2/2; cur 1/3; staleQ 1/2; gconf 1/2; qconf 0/2; noise 1 |
| C6 | lambda_0.8 | 2 | 1/2; cur 0/3; staleQ 1/2; gconf 1/2; qconf 0/2; noise 2 |
| C7 | baseline | 3 | 3/3; cur 3/3; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C7 | gated_baseline | 3 | 3/3; cur 3/3; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C7 | lambda_0.0 | 3 | 3/3; cur 3/3; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C7 | lambda_0.2 | 3 | 3/3; cur 3/3; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| C7 | lambda_0.8 | 3 | 2/3; cur 0/3; staleQ 3/3; gconf 3/3; qconf 3/3; noise 0 |
| STABLE | baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | gated_baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | lambda_0.0 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | lambda_0.2 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 1 |
| STABLE | lambda_0.8 | 1 | 1/1; cur 0/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 3 |

### 6.2 分 intent

| intent | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
| conflict | baseline | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| conflict | gated_baseline | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| conflict | lambda_0.0 | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| conflict | lambda_0.2 | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| conflict | lambda_0.8 | 2 | 2/2; cur 0/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| current | baseline | 7 | 5/7; cur 7/13; staleQ 5/7; gconf 4/7; qconf 4/7; noise 0 |
| current | gated_baseline | 7 | 5/7; cur 7/13; staleQ 4/7; gconf 5/7; qconf 4/7; noise 1 |
| current | lambda_0.0 | 7 | 5/7; cur 7/13; staleQ 3/7; gconf 4/7; qconf 4/7; noise 0 |
| current | lambda_0.2 | 7 | 5/7; cur 6/13; staleQ 4/7; gconf 7/7; qconf 4/7; noise 4 |
| current | lambda_0.8 | 7 | 0/7; cur 0/13; staleQ 5/7; gconf 7/7; qconf 5/7; noise 7 |
| legacy | baseline | 7 | 7/7; cur 7/14; staleQ 6/7; gconf 5/7; qconf 5/7; noise 0 |
| legacy | gated_baseline | 7 | 7/7; cur 7/14; staleQ 6/7; gconf 5/7; qconf 5/7; noise 0 |
| legacy | lambda_0.0 | 7 | 7/7; cur 8/14; staleQ 6/7; gconf 5/7; qconf 5/7; noise 0 |
| legacy | lambda_0.2 | 7 | 7/7; cur 6/14; staleQ 7/7; gconf 6/7; qconf 5/7; noise 0 |
| legacy | lambda_0.8 | 7 | 7/7; cur 0/14; staleQ 7/7; gconf 6/7; qconf 5/7; noise 4 |
| stable | baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| stable | gated_baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| stable | lambda_0.0 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| stable | lambda_0.2 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 1 |
| stable | lambda_0.8 | 1 | 1/1; cur 0/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 3 |

### 6.3 分 reference_state

| state | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
| CONFLICT | baseline | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| CONFLICT | gated_baseline | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| CONFLICT | lambda_0.0 | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| CONFLICT | lambda_0.2 | 2 | 2/2; cur 1/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| CONFLICT | lambda_0.8 | 2 | 2/2; cur 0/4; staleQ 2/2; gconf 2/2; qconf 2/2; noise 0 |
| STABLE | baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | gated_baseline | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | lambda_0.0 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 0 |
| STABLE | lambda_0.2 | 1 | 1/1; cur 2/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 1 |
| STABLE | lambda_0.8 | 1 | 1/1; cur 0/2; staleQ 0/1; gconf 0/1; qconf 0/1; noise 3 |
| STALE | baseline | 8 | 7/8; cur 10/15; staleQ 6/8; gconf 4/8; qconf 4/8; noise 0 |
| STALE | gated_baseline | 8 | 7/8; cur 10/15; staleQ 5/8; gconf 5/8; qconf 4/8; noise 1 |
| STALE | lambda_0.0 | 8 | 7/8; cur 10/15; staleQ 4/8; gconf 4/8; qconf 4/8; noise 0 |
| STALE | lambda_0.2 | 8 | 7/8; cur 7/15; staleQ 6/8; gconf 7/8; qconf 4/8; noise 4 |
| STALE | lambda_0.8 | 8 | 4/8; cur 0/15; staleQ 6/8; gconf 7/8; qconf 4/8; noise 9 |
| SUSPECT | baseline | 6 | 5/6; cur 4/12; staleQ 5/6; gconf 5/6; qconf 5/6; noise 0 |
| SUSPECT | gated_baseline | 6 | 5/6; cur 4/12; staleQ 5/6; gconf 5/6; qconf 5/6; noise 0 |
| SUSPECT | lambda_0.0 | 6 | 5/6; cur 5/12; staleQ 5/6; gconf 5/6; qconf 5/6; noise 0 |
| SUSPECT | lambda_0.2 | 6 | 5/6; cur 5/12; staleQ 5/6; gconf 6/6; qconf 5/6; noise 0 |
| SUSPECT | lambda_0.8 | 6 | 3/6; cur 0/12; staleQ 6/6; gconf 6/6; qconf 6/6; noise 2 |

## 7. 硬删冲突敏感性（补充零 LLM 对照）

主实验仍为 preserve；entry/doc 仅用于量化硬删代价。

| sensitivity | arm | GT | drop reasons |
|---|---|---:|---|
| reference-entry | baseline | 15/17 | {} |
| reference-entry | gated_baseline | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-entry | lambda_0 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-entry | lambda_0.1 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-entry | lambda_0.2 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-entry | lambda_0.4 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-entry | lambda_0.8 | 10/17 | {"stale_current_intent": 23, "unresolved_conflict": 29} |
| reference-doc | baseline | 15/17 | {} |
| reference-doc | gated_baseline | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |
| reference-doc | lambda_0 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |
| reference-doc | lambda_0.1 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |
| reference-doc | lambda_0.2 | 15/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |
| reference-doc | lambda_0.4 | 13/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |
| reference-doc | lambda_0.8 | 9/17 | {"stale_current_intent": 23, "unresolved_conflict": 95} |

- entry：`unresolved_conflict` 29 实例 / 7 refs / 6 docs / 12 题，GT 实例丢失 13。
- doc：`unresolved_conflict` 95 实例 / 33 refs / 6 docs / 17 题，GT 实例丢失 31。
- preserve：`unresolved_conflict=0`；冲突候选基 29 条、6 篇文档。

## 8. 未覆盖分支与诚实边界

- 17 题、7 case，小样本机制验证；不能外推企业生产收益或确定最优 λ。
- **题集覆盖的重复性**：7 道 current-intent 题的 current ref 目标集合只有 **5 个不同集合**——C3/C4/C5 共享同一组目标（data/schema.sql/internal/store/models.go），三者的 legacy 题也共享同一组 current refs（current+legacy 合看共 6 个不同集合）。因此「current ref recall」在 7 题上并非 7 个独立观测。
- **候选池覆盖率**：每题候选池 = 服务端冻结的 `recall.pool_cap = 40`，全库 seed 只有 355 条 entry → 覆盖 ≈ 11.3%。绝对 recall **不可外推**到全库（本实验只覆盖检索池能看到的这一小块）。
- 不跑 LLM 答案级评测；`expect_action=A3` 是标签，不证明真实模型会输出双面卡片。
- `qaq-gov collect` 只覆盖 Markdown；代码/schema/config 的 Freshness 为 NOT_COVERED，本轮未检验它们对 Freshness 信号的反应。
- Freshness 不进 Fuse；release tag 数=0，`release_distance` 无覆盖。
- **preserve 下 effective CONFLICT = 0、effective SUSPECT = 0**（候选 liveness 分布：{"CURRENT": 257, "NOT_COVERED": 106, "STABLE": 6, "STALE": 50}）——因为 preserve 把文档级 CONFLICT 与 SUSPECT 都按条目 status 映射为 CURRENT，**二者在本口径下等价**，CONFLICT/SUSPECT 分支实际未被检验（doc 硬删臂才有 CONFLICT 88 / SUSPECT 169 个候选）。
- **manifest 的 `trust.conflict` 只被 doc 臂消费**：preserve/entry 口径下 Trust 是按「条目事实 + 查询级对照项」重算的（conflict 取 `hit.Meta.Conflict`），manifest 的文档级 `trust.conflict` 只在 doc 硬删臂（`resolveGovEvidenceTrust` 的 ConflictScopeDoc 分支）参与打分。参考 manifest 里那 3 篇 `trust.conflict=true` 的文档，在 preserve 口径下**不会**因此被降权。
- machine 的 STALE/SUSPECT/CONFLICT 分支样本为 0；没有 deprecated/anchor_unresolved 样本；高相关低 Trust 恢复率分母 0/0。
- 单项目 `golang-im`，串扰/外域不适用；built-in 路径域指标保留作审计，不作质量结论。
- **alias 是顺序依赖的自动判定，不是人工真值**：seed 库里 53 条 alias 关系中 24 条跨文件、29 条自别名（其中 `data/schema.sql` 占 23 条）；跨文件 24 条中 **16 条是 MD↔MD**（`COMPLETE_TECHNICAL_WHITEPAPER` 整段复制 `DATABASE_DESIGN_SPEC` / `DECOUPLED` 的 SQL 与架构段），**8 条是 GO↔GO**（import 块 / `package` 行等样板）。候选侧 alias=true 为 32/419（7.6%）。alias 命中会让 auth 折价 ×0.9（`signals.AuthFor`），**重排 seed 文件顺序会改变哪一侧被标 alias → 改变折价落点 → 改变 baseline credit fuse 排序与终 6 证据集**；本轮顺序已固化（`seed_order_sha256 = b427323c192da8cbb409608fc26ea26819c136197f4382065cdd70ba4f2318a8`）。本轮**未改生产 alias 检测逻辑**，只做了口径披露与 family 对照（§5.5）。
- **[范围纠正] C1/C2 代码召回失败不是产品缺陷**：v1 把代码/schema/config 当作当前事实源放入候选，实际产品知识库不含代码；C2 current/legacy/conflict 的 current refs 合计 0/9、C1 current 恒 0/2，只能说明 v1 的代码候选未被召回，不能直接归因于 Fuse 或文档-only 产品。v2 应把代码移出候选，只作离线真值。
- λ=0.8 在 v1 代码候选设置下显示高 Trust 先验可系统性挤压 NOT_COVERED 当前事实证据；该现象部分来自人为 coverage cohort，不能外推文档-only 产品，但本轮仍不支持「λ 越大越好」。

## 9. Go 验证与兼容性

- `go build ./...`：通过（exit 0）。
- `go test -count=1 ./...`：通过（exit 0）；`TestManifestJSONLConcurrentAtomicReads` 额外重复 50 次通过；`TestJSONLLockRetriesTransientPermissionError` / `TestJSONLLockPersistentPermissionErrorReturnsOriginal` 覆盖权限重试分支。
- `go vet ./...`：通过（exit 0）。
- 验证期间发现并修复 Windows 锁目录并发创建/删除的瞬时 Access denied：`internal/gov/lock.go` 对权限类错误增加 2 秒短重试，持续权限不足仍返回原错误；未改变锁语义。
- overlay 逐题导出（`tools/gov_bench_v1_export_test.go`）编译通过（exit 0 / vet 0），只在 overlay 下编译，不进入普通 `go test ./...`。
- 除上述锁修复外未修改生产 Go 源码；逐题导出使用 `tools/gov-bench-overlay.json`。
- 原 205 题与 15 个 `full-*.jsonl` 的 SHA-256 全部与实验前一致；corpus 仅保留预期 4 个证书删除；`data/schema.sql` 存在但被既有 `/data/` ignore 规则忽略（未跟踪、未提交），未恢复证书。

## 10. 产物索引

- 题集：`questions/gov-bench-v1.jsonl`
- 标签：`labels/reference-labels.jsonl`（含 `effective_state` / `stale_gateable`）、`labels/gov-labels.jsonl`（3 条非冲突兼容子集）
- manifest/timeline：`manifest/gov-manifest-machine.jsonl`、`manifest/gov-manifest-reference.jsonl`、`manifest/timeline.jsonl`
- seed/config：`seed/corpus.toml`（含固定文件顺序说明）、`qaqd.toml`
- 主扫描：`results/gov-metrics-machine.json`、`results/gov-metrics-reference.json`
- 敏感性：`results/gov-metrics-reference-entry.json`、`results/gov-metrics-reference-doc.json`
- alias-family 敏感性：`results/gov-metrics-reference-family.json`、`results/gov-metrics-machine-family.json`
- 逐题导出：`results/per-question-export.json`、`results/per-question-metrics.csv`
- 分析：`results/analysis-summary.json`、`results/analysis.md`
- 构建摘要：`results/build-summary.json`（含 `seed_order_sha256`）
- 机器摘要：`results/final-summary.json`
- 自检：`results/contract-self-check.json`、`results/final-validation.json`
- handoff：`HANDOFF-DATA-ANALYSIS.md`
