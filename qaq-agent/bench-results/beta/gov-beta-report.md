# Beta 文档治理聚合施工报告（WP1–WP7 · 盲审修复轮 F1–F15 + 复审轮 R1–R9 + P1-new/P2 补齐轮）

> 范围：`local_git` + 本地 bench-corpus；不是企业 GitLab/生产权限/审批试点结论。
> 代码基线：`github.com/Yorha9e/qaq-agent`；治理 schema：**`gov-v2`**；Freshness：`git-distance-v2`；Trust：`signals-v1`。
> 本版按复审意见（R1–R9）重做：§8 冻结面优先、Fuse 中性、λ 三层归因、距离口径、影子自证如实披露、schema 显式迁移。
> **最新一轮（P1-new / P2-a..P2-i）**：生产管道 gov fuse 改 **preserve 语义**（冲突保留 → A3 双面）、
> 扫描新增 `conflict_scope=preserve` 臂并把 entry/doc 改称**硬删对照**、报告边界补齐（见 §2.3）。

## 1. 交付结论

- WP1–WP7 与 §8 已落地；原 benchmark 题集、归档结果（`bench-results/full-*.jsonl` 未被覆盖）、credit 公式、召回 cap 20/40、prompt gen-v2、路由轴未改。
- `[beta]` 默认 `enable=false`、`fuse_v0=false`、`namespace="project:beta-gov"`、`schema_version="gov-v2"`。
- **§8 兼容决策（冻结面优先）**：bench runner 资格门**默认 legacy**（raw `sim>=min_sim`），复现归档；新统一门是**显式 opt-in**（`[bench].qualification_mode=beta`）。生产管道固定 **beta**（线上既有口径，行为零变化）。
- **归档是「混合口径」产物**（本轮新查明）：Mode A 与 Mode B 多域题走 runner（旧口径 legacy）；Mode B 单域题走 pipeline（服务端逐路资格 beta）。证据集级重放逐组验证了这个混合结构（§5.2）。
- Fuse V0 的 Trust 先验只对**已治理覆盖**状态生效；`fuse_v0=true` 但无治理覆盖文档时**拒绝启用**（不再静默退化）。
- **生产管道 gov fuse = preserve 语义**（本轮）：conflict **不是** drop reason（冲突双方保留 → `conflictFlag=true` → A3 双面）；liveness 用**条目 status** 映射（不用文档级 CONFLICT）；Trust 按**条目事实 + 当前问题项目**重算（`trust_basis=evidence-recomputed`）。扫描侧同口径臂 = `-conflict-scope preserve`（**须显式指定**）；`entry`（默认）/`doc` 是**硬删对照臂**。
- λ 扫描按**三层**归因：资格门影响 7 题、公式影响 95 题、合计 98 题；λ=0…0.8 完全相同（候选池无治理覆盖文档 → 先验恒 0）→ 结论：**在本语料/本指标集上无可测增量（≠无作用）**。
- 零新增第三方依赖；Git 采集使用标准库 `os/exec`。

## 2. 复审问题修复清单（R 编号 → 处理）

| R | 问题 | 处理 | 证据 |
|---|---|---|---|
| R1 | `evidence_replay.go` 把 Mode B 单域题设成 global plan → 对 Mode B 归档**系统性假失配** | Mode B（含单域）一律按题面域过滤（`planScoped`），与生产 pipeline 的 project filter 一致；无域 Mode B（依赖 LLM 路由）离线不可复现 → 明确跳过并计入 skipped；补 Mode B 单域/多域/无域计划测试 | `internal/bench/evidence_replay.go`、`TestReplayPlanMatchesProductionRetrieval` |
| R2 | 报告归因不准：12 条差异并非全是换位；「仍在库」缺校验 | 差异形态分类（swap/missing_only/extra_only/mixed）落到逐行与汇总；新增 `missing_still_in_corpus` 逐条服务端 resolve 校验（在库/已不在库计数） | `evidence-replay-modeA.json`（legacy：swap 10 + missing_only 2；12 条缺失**全部仍在库**） |
| R3 | 预筛 drop（来自 9882 池）与 Fuse drop（来自 7988）合并后用 7988 做分母 | 预筛 drop 移出 per-point map，独立成 `prefilter_drops`（分母 = 检索池总量 `pool_total`）；Fuse 门 drop 留在 per-point（分母 = 进入评分的候选 `admitted_total`）；字段改名 `prefilter_candidate_total` → `prefilter_dropped_total`，文案改「预筛剔除」 | `gov-fuse-scan.md`「资格门 drop_reason 分布（分母各自明确）」 |
| R4 | gov-v1 缺必需 registration 会被静默降级 | schema 升 **`gov-v2`**；加载 gov-v1 仍可用，但**显式**写 notice 并把 Trust 降级为 NOT_COVERED（不静默、不改写原 schema_version）；配置只接受 gov-v2；shadow/gov-metrics 输出 notice 计数 | `internal/gov/gov.go`、`TestLegacySchemaLoadsWithExplicitNotice`、`gov-shadow-report.md` |
| R5 | 探针 qual mode 被 config legacy 覆盖，CLI 又被 flag 默认 beta 覆盖 | 默认来源统一：CLI flag 默认**空**=沿用配置；库路径只读 `[bench].gov_probe_qualification_mode`，未配置 → 探针默认 beta；bench runner 的键**不影响**探针 | `TestScanGovFuseQualificationModeSource` |
| R6 | `fuse_v0=true` 但 manifest 全是 UNKNOWN/NOT_COVERED → trust_prior 全 0，排序静默退化为纯相似度 | **fail-closed**：`SetGovFuse` 检测到 0 份「已治理覆盖」文档即拒绝启用并给清晰错误（不是 warn） | `internal/pipeline/pipeline.go`、`TestGovFuseNotCoveredNeutralAndLambdaValidation` |
| R7 | `IsCurrentIntent` 否决词过宽 | 收紧为真正「旧版 vs 新版/当前**版本名词**」组合：`新版本/新版/最新版/当前版本/现行版本`（去掉「现在/目前/最新/现状/差异/区别/不同/对比/更新后」等泛化词） | `internal/gov/liveness.go`、`TestIsCurrentIntentTightenedVeto` |
| R8 | `[retrieval].qualification_mode` 只被 bench runner 读，pipeline 固定 beta，易误解 | 键迁到独立 `[bench]` 段并**一消费者一键**：`qualification_mode`（runner，缺省 legacy）、`gov_probe_qualification_mode`（探针，缺省 beta）；注释写明「生产管道固定 beta，本段对生产无效」；`qaq-gov` 回落 `repo_path` 时 namespace/schema 取**同一份配置** | `internal/config/config.go`、`config.toml`/`config-bench.toml` 的 `[bench]` 段、`TestCollectFallsBackToBetaRepoPath` |
| R9 | λ=0 与 baseline 仍差 19 条 conflict drop，公式与门的影响混在一起 | 新增 **`credit_fuse_gated`** 对照点（原公式 + 新资格门），三层归因：baseline→gated = **7 题**（资格门，19 条 conflict 剔除），gated→λ=0 = **95 题**（公式），合计 98 题 | `gov-fuse-scan.md`「三个层次的归因」 |

## 2.1 最终复审修复（P2-1 / P2-2 / P2-3）

| P2 | 问题 | 处理 | 证据 |
|---|---|---|---|
| P2-1 | `qaq-bench run` 在 `fuse_v0=true` 时：Mode B 单域走 pipeline/gov fuse，Mode A 与 Mode B 多域走 runner/credit fuse → 混合口径且结果无标记 | **显式拒绝**（不改冻结行为）：`qaq-bench run` 入口直接报错 `bench.GovFuseUnsupportedErr`，说明混合口径原因并指向 `qaq-bench gov-metrics` 离线扫描；runner/assembled 路径再加一道库级护栏（`runAssembled` 返回同一错误） | `cmd/qaq-bench/main.go`、`internal/bench/gov.go`、`internal/bench/runner.go`、`TestRunAssembledRejectsGovFuse` |
| P2-2 | `not_covered_false_downweight_rate` 因 TrustPriorAllowed 恒 0 而**恒真**，且只测负 prior 漏掉正偏置 | 改为检测 `abs(prior) > 1e-9`（**正负偏置都算**），重命名为 **`not_covered_nonzero_prior_rate`**；分组口径从「Freshness 覆盖」改为**治理覆盖**（liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）——「无 Git 时间线」不等于「未治理」；补正负偏置与浮点噪声测试 | `internal/gov/metrics.go`、`TestSummarizeFuseDetectsBothPriorSigns` |
| P2-3 | `credit_fuse_gated` 对照点传 nil observations → JSON 的 `covered_not_covered` 块为空 | 对照点与 λ 点一样带 **门级 observations**（同一道门、同一候选集），JSON/MD 对称；λ 点的 observations 改为覆盖**全部**候选（含被门剔除的），否则 `unknown_false_reject_rate` 看不到被拒的 UNKNOWN 文档（恒真）；MD 报告新增「中性审计」表 | `internal/bench/gov_probe.go`、`TestScanGovFuseGatedBaselineHasCoverageAudit`、`gov-fuse-scan.md` |

## 2.2 Store 适配器与 gov 扫描口径修正（code-reviewer 轮 · P0-1/P0-2/P0-3/P1-1..P1-4/P2-1..P2-7）

> 触发：store adapter 因**1 条 entry 级 conflict**把 2 篇文档整篇标 CONFLICT，
> gov 资格门因此剔除 57 条候选，其中 **38 条是同文档的非冲突 chunk**；
> `149→144` 的 5 条 GT 全部落在这些题上。生产既有语义是 **entry 级 conflict + A3 双面**，
> 不是整篇删除。

| 编号 | 问题 | 处理 | 证据 |
|---|---|---|---|
| **P0-1** | 文档级 conflict 连坐：整篇文档的 chunk 全被剔除 | 探针新增 `conflict_scope=preserve\|entry\|doc`（**默认 preserve = 目标生产语义 A3**；`entry` = **条目级硬删对照**、`doc` = **文档级硬删对照**，两者逐字保留旧行为作敏感性对照）。preserve 口径：资格门**不**把 conflict 当 drop reason（冲突双方保留 → conflictFlag → A3 双面卡片）；liveness 用**条目 status** 映射，manifest 的文档级 CONFLICT **不连坐**非冲突 chunk；Trust 按条目事实 + 查询级对照项重算 | `internal/bench/gov_probe.go`（`ConflictScope` / `resolveGovEvidenceTrust`）、`cmd/qaq-bench` `-conflict-scope`、`TestScanGovFuseConflictScopeEntryVsDoc`、`TestScanGovFusePreserveKeepsConflictBothSides` |
| **P0-1（审计）** | 连坐效应被一个计数掩盖 | 新增 **drop 审计**：`candidate_instances` / `unique_source_refs` / `unique_docs` / `affected_questions` / `gt_dropped` / `question_ids` / `sample_refs`（去重 ref ≫ 去重文档 = 连坐的直接证据） | `GovFuseScan.DropAudit`、`TestScanGovFusePartialConflictKeepsSiblingChunks` |
| **P0-2** | `baseline_credit_fuse` 被读成 legacy 归档 baseline（3,729） | 报告首屏与表格说明改口径：baseline = **beta 准入门 + 无 Gov 资格门**；显式写「**不是** legacy 归档 baseline」。`ScoreMode` 常量保留（机器可读字段不变） | `RenderGovFuseReport` / `RenderGovBenchReport` |
| **P0-3** | 报告缺「效应集中度 / 未覆盖分支」 | 新增该小节：conflict drop 的题数 / 去重 ref / 去重文档 / GT 回退数；STALE/SUSPECT/UNKNOWN 样本量 0 → **未检验**；Freshness 全 `NOT_COVERED` → **本轮不测 Freshness**；中性审计 N=0 → **空集，未检验**；人工标签 matched=0 → **不适用（标签属 git 语料）**；高相关低 Trust 恢复率分母 0 → **指标无适用样本**；λ 与 λ=0 的单条证据差异 → **按噪声处理，不足以定 λ** | `renderGovScanBoundaries` / `renderGovLambdaNoise` |
| **P1-1** | `OpenReadOnly` 注释说「不创建文件」但实际会建 `-shm`/`-wal` | 注释改为**事实**：不创建主库、不迁移；但 WAL 模式下 SQLite 会在**库目录**创建 sidecar → **库目录必须可写** | `internal/store/store.go`、`TestOpenReadOnlySidecarBehavior` |
| **P1-2** | WAL 缺失 → 静默少读（读到 checkpoint 前的状态） | `collect-store` 摘要新增 `entries`/`relations`/`distinct_paths`/`wal_present`/`wal_bytes`/`journal_mode`；journal_mode=wal 且 `-wal` 缺失或为空 → **显式 warning**（stdout JSON + stderr + manifest provenance）；`-strict-snapshot` → fail-closed | `internal/store/snapshot.go`、`cmd/qaq-gov` `-strict-snapshot` |
| **P1-3** | store adapter 拿自己的 project 当 query_project → scope_fit 恒 1.0、anchor 恒 1.0、Trust 只 8 档 | **查询感知 + 条目感知** Trust：`signals.ScopeFitForProjects`（多域口径，`ScopeFitFor` 复用它）、`gov.TrustForEvidence`（从原始注册字段 + 条目事实重算）、`buildGovProbeCandidates` 用 `q.Domains()` 做对照项；baseline credit 与 gov Trust 用**同一** scope 值 + 同一域集合 | `internal/signals/signals.go`、`internal/gov/trust.go`、`TestTrustForEvidenceIsQueryAware` |
| **P1-4** | alias 用文档级 all-alias 惩罚整篇 | entry 口径用 `hit.Meta.Alias`；manifest provenance 留 `alias_entry_ids`/`alias_entry_count` 供审计 | `resolveGovEvidenceTrust`、`TestCollectStoreRecordsEntryLevelFacts` |
| **P2-1** | trust_score 未夹紧/未校验 | `TrustScore` 夹到 [0,1]（NaN→0）；`Normalize` 校验 trust_score ∈ [0,1]；上传方的分仍不被采信（重算覆盖） | `internal/gov/trust.go`、`TestTrustScoreClampedAndValidated` |
| **P2-2** | 「排序变化题数」把集合变化与顺序变化混在一起 | 拆成 **集合变化** / **仅顺序变化**（baseline↔gated、gated↔λ 都输出）；旧字段 `ranking_changed_questions` 保持「任何差异都算」的旧语义 | `GovFusePoint`、`TestScanGovFuseRankingSplitSetVsOrder` |
| **P2-3** | store manifest 用真实 project_id，易被误读成已接生产 | 报告写明：manifest 用**真实 project_id**（非 `project:beta-*`）→ 生产的 `[beta].namespace` 闸**不会**直接启用；本轮**仅离线扫描** | `RenderGovFuseReport` / `RenderGovBenchReport` |
| **P2-4** | 关键场景缺测试 | 补：entry/doc 冲突、部分冲突、OpenReadOnly sidecar、store manifest → 扫描端到端 | `internal/bench/gov_conflict_scope_test.go`、`internal/store/snapshot_test.go` |
| **P2-5** | `ScanGovFuse(nil cfg)` 会 panic | 显式报错（nil config 不猜默认值） | `TestScanGovFuseNilConfigFailsClosed` |
| **P2-6** | 人工标签 matched=0 被读成「质量 0」 | 报告写「**不适用**（标签属 git 语料）」 | `RenderGovBenchReport` |
| **P2-7** | gov 与 bench 各写一套路径归一化 | gov 导出 `NormalizeDocPath`，bench `docPrefix` 复用（反斜杠 → 正斜杠） | `internal/gov/gov.go`、`internal/bench/scorer.go` |

## 2.3 生产管道与扫描对齐（P1-new：preserve 语义）+ 报告边界补齐（P2）

> 触发：生产管道的 gov fuse 仍用 **manifest 文档级 liveness + 静态 Trust**——开 fuse 会**整篇连坐**
> 并把冲突方删掉 → `conflictFlag=false` → **A3 双面卡片被抑制**（产品既有语义是
> 「冲突双方保留 → conflictFlag 置位 → A3 双面呈现」）。本轮把管道改成 **preserve 语义**，
> 并给扫描补上同名口径的臂（`conflict_scope=preserve`，**须显式指定**；默认仍是 entry 硬删对照臂）。

| 编号 | 问题 | 处理 | 证据 |
|---|---|---|---|
| **P1-new-1** | 生产管道 gov fuse：manifest 文档级 liveness/conflict + 静态 Trust；开 fuse 会整篇连坐、把冲突方删掉 → A3 被吞 | 管道改 **preserve 语义**：① conflict **不再**是 drop reason（`UnresolvedConflict=false`）；② liveness 用**条目 status 映射**（active→CURRENT / pending→SUSPECT / historical\|deprecated→STALE），**不用** manifest 文档级 CONFLICT；③ Trust 用 `gov.TrustForEvidence` 按**条目事实（anchor/alias/conflict 来自 hit.Meta）+ 当前问题项目**重算；④ 其余资格门保留（deprecated / 锚点不可引用 / 当前意图 STALE） | `internal/pipeline/pipeline.go`（`govEvidenceTrust` / `govEntryLivenessState`）、`internal/gov/liveness.go`（`gov.EntryLivenessState` = 管道与扫描的**单一实现**）、`TestGovFusePreservesConflictForA3`、`TestGovFuseEntryStatusLivenessNotDocConflict`、`TestGovFuseUsesQueryAwareTrust` |
| **P1-new-2** | 扫描没有「冲突保留」的生产语义臂，entry 臂其实是硬删 | 探针新增 `conflict_scope=preserve`（**目标生产语义**）：conflict 不当 drop reason，冲突双方保留 → 交给既有 A3 逻辑；`entry`（默认，保持既有默认不变）/`doc` 保留为**硬删对照臂**；CLI 与报告文案同步改称（不再把 entry 写成生产语义）；**与生产管道对齐必须显式 `-conflict-scope preserve`** | `internal/bench/gov_probe.go`（`ConflictScope` / `conflictIsDropReason` / `unresolvedConflict`）、`cmd/qaq-bench` `-conflict-scope`、`TestScanGovFusePreserveKeepsConflictBothSides` |
| **P2-a** | 冲突效应的样本量没写清，易被读成「一般性结论」 | 报告写明**冲突证据基**：全库仅 **1 条 conflict 关系 / 2 个 entry**（`proj-ember/ember-plan.md` ↔ `proj-ember/ember-meeting.txt`）→ 冲突效应的一切结论只建立在这一条关系上，**不得外推**；扫描报告新增「冲突证据基」小节（进入评分的冲突候选数 / 涉及文档数） | 本报告 §7.4；`GovScanCoverage.ConflictCandidateCount/ConflictCandidateDocs`、`renderGovScanBoundaries` |
| **P2-b** | anchor 分量的方差没披露 → 容易把「anchor 恒 1.0」读成「anchor 已被检验且无效」 | 报告写明**anchor 分量零方差**：检索池 **9,882/9,882** 命中 `anchor_state=resolved` → 进入评分候选的 `Trust.anchor` **恒为 1.000**（取值分布只有一个键）→ **本轮未检验 anchor 差异**（≠ anchor 无用）；扫描报告新增「anchor 分量零方差」披露 | 本报告 §7.4；`GovScanCoverage.AnchorStateCounts/TrustAnchorCounts`、`renderGovTrustAnchorVariance` |
| **P2-c** | drop audit 的「GT 被丢 12 条」与题级「只掉 1 题」看着矛盾 | 写清口径差：「被丢 GT」是**证据实例**数，题级指标按**题**计——受影响的 10 题里有 **9 题**靠**家族映射**（同族替代引用）仍命中 GT → 149→148 只掉 1 题；两个数字不矛盾 | 本报告 §7.4；扫描报告「资格门 drop 审计」小节 |
| **P2-d** | λ 结论写成了「排序 churn」式描述，易读成「λ 有效果/无效果」 | 结论改写为「**在本语料 / 本指标集上无可测增量（≠无作用）**」，并注明：排序 churn 很大（最多 108 题）但**聚合指标无分辨率**（各 λ 点的 GT 进终 6 / 串扰 / 外域一致）→ 「测不出」只说明当前样本与指标没有分辨力 | 本报告 §7.3；扫描报告新增「λ 结论口径（排序 churn ≠ 聚合指标增量）」小节 |
| **P2-e** | manifest 里的静态 Trust 没有「基准」标记，非扫描消费者容易误用 | manifest 的 Trust 新增 **`trust_basis`** 字段（+ provenance）：静态审计值标 `static-audit`（其 query_project 取文档自己的项目 → scope_fit 恒 1.0），条目级重算标 `evidence-recomputed` | `internal/gov/gov.go`、`internal/gov/trust.go`、`internal/gov/store.go`、`internal/gov/git.go`、`internal/gov/corpus.go`、`TestTrustBasisMarksStaticAudit` |
| **P2-f** | `resolveGovEntryScope` 注释与实现方向错：条目 scope 缺失时**静默回落**文档级 registration.entry_scope | 条目 scope 只认**条目事实**（`hit.Meta.Scope`）；缺失时**不**回落文档级 scope，显式 `NOT_COVERED`（宁可未知，也不假装知道）→ gov Trust 显式不覆盖（中性），baseline credit 走邻域档（credit 无「未知」档，属冻结面）。注释与实现一并纠正 | `internal/bench/gov_probe.go`（`resolveGovEntryScope`）、`TestResolveGovEntryScopeDoesNotFallbackToDocScope` |
| **P2-g** | 死代码 `govTrustScopeNoteUnused`（占位注释，无调用） | 删除 | `internal/bench/gov_probe.go` |
| **P2-h** | metrics 报告的结果级覆盖度 0/0 行会被读成「质量 0」 | 结果级覆盖度全为 0/0 时写明「**本轮未注入 -results**」（**未检验**，不是质量 0） | `internal/bench/gov.go`、`TestRenderGovBenchReportZeroResultCoverageNote` |
| **P2-i** | `TrustScore` 夹取后，`trust_explanation` 仍显示未夹取的分量 → 解释与分数对不上 | 分量先**各自夹到 [0,1]** 再合成；解释显示**夹取后**的分量（读者可按解释复算分数）；分量 NaN/Inf → 整体 fail-closed 记 0 | `internal/gov/trust.go`（`TrustScore` / `ClampTrustComponent` / `trustComponents` / `ExplainTrust`）、`TestTrustExplanationMatchesClampedScore` |

**与 beta 契约 §7 的关系（如实披露）**：契约 §7 的 `eligible` 写的是「… && 不是未消解 CONFLICT」。
本轮**生产管道路径**按**产品既有语义**（冲突双方保留 → `conflictFlag` → A3 双面）改为 preserve，
即该条在**生产管道**里不作为 drop reason；`gov.FuseV0` 这个**原语**保留原语义（硬删两臂仍用它），
由调用方（管道 preserve / 扫描 preserve|entry|doc）显式传参。
gov fuse 仍默认关闭（`[beta] fuse_v0=false` + namespace 闸）→ **线上行为不变**。

**重跑要求（父 agent）**：

```bash
# 三轮：preserve（**目标生产语义 A3**，与生产管道对齐）/ entry（条目级硬删对照，默认）/ doc（文档级硬删对照 = 修正前对照臂）
qaq-bench gov-metrics -server <qaqd> -manifest bench-results/beta/gov-store-manifest.jsonl \
  -conflict-scope preserve -fuse-out bench-results/beta/store-gov-fuse-scan-preserve.json
qaq-bench gov-metrics -server <qaqd> -manifest bench-results/beta/gov-store-manifest.jsonl \
  -conflict-scope entry    -fuse-out bench-results/beta/store-gov-fuse-scan-entry.json
qaq-bench gov-metrics -server <qaqd> -manifest bench-results/beta/gov-store-manifest.jsonl \
  -conflict-scope doc      -fuse-out bench-results/beta/store-gov-fuse-scan-doc.json
```

> 本轮**不跑**完整 205 题扫描（父 agent 跑 preserve 臂）。旧产物
> `store-gov-entry-fuse-scan.*` / `store-gov-doc-fuse-scan.*` 是**修正前**代码产出，仅作对照。
>
> 可选：想让 store manifest 带上新的 `trust_basis=static-audit` provenance，可重跑
> `qaq-gov collect-store -db bench.db -out bench-results/beta/gov-store-manifest.jsonl`
> （**只影响 provenance 字段，不影响扫描数字**；`trust_basis` 是**追加字段**，schema 仍为 `gov-v2`，旧 manifest 可直接读）。

## 3. WP1–WP4：契约、采集、Trust、Liveness

| 项目 | 结果 | 证据 |
|---|---|---|
| 字段契约 | identity/trust/freshness/liveness/fuse/provenance 全量落地；原始信号与派生分分字段保存；**schema `gov-v2`** | `internal/gov/gov.go` |
| 持久化 | 独立 JSONL；临时文件 + fsync + rename；跨进程 mkdir 锁 + 心跳；损坏行 fail-closed | `internal/gov/persistence.go`, `lock.go` |
| Git Timeline | commit/parent/merge/tag/release 全量识别 | `bench-results/beta/dsh-timeline.jsonl` |
| dsh 全量 | 25,877 commits、9,645 merges、38 tags/releases、5,329 docs；**55.7 s**（≤5 min） | `gov-metrics.json` |
| alasol-gui 冒烟 | 31 commits、5 docs；322 ms | `gov-metrics.json` |
| 距离三件套 | `commit_distance` = 精确 DAG 祖先差；`release_distance` = **到最近可达 release tag 的 commit 间隔**（只算 release tag，方向记 provenance）；`changed_loc_distance` 在「anchor=最后实质变更」定义下为 0 | `internal/gov/git.go` |
| 无 Git 覆盖 | 8,723 条 corpus 文档显式 `NOT_COVERED`；非 Git CLI 冒烟同样显式标注 | `gov-non-git.jsonl` |
| Trust | 复用 `signals.AuthFor/ScopeFitFor/AnchorFor`；conflict 独立；**必须**带 `registration` 原始字段，否则显式 `NOT_COVERED`（gov-v1 旧文件带 notice） | `internal/gov/trust.go` |
| Liveness | 七态、机器/人工分离；STABLE/STALE 审计字段齐全；V0 不自动 GC | `internal/gov/liveness.go` |
| 人工标签 | 12 条（STABLE=5，STALE=7），**matched 12/12，未匹配 0** | `bench-corpus/beta/gov-labels.jsonl`、`gov-shadow-report.md` §4 |

组合 manifest：14,057 条；Git covered 5,334 条，非 Git `NOT_COVERED` 8,723 条；Trust 可计算 14,057/14,057；**manifest notice 计数 0**（全部由当前代码 collect，schema gov-v2）。

## 4. WP5：benchmark 只加不改

- `Result` 新增可选 `gov` 块；未注入 manifest 时旧结果形状不变。
- `qaq-bench gov-metrics` 输出覆盖类、人工标签质量类、Fuse 类、**资格门对照**；每个比率带 `n/N`，`N=0` 时为 `null`。
- 15 题 gov 字段冒烟：结果 gov 块 15/15；逐证据 Trust 61/64；Freshness/Liveness 0/64（该候选池全部来自非 Git corpus，诚实为空）；Fuse 0/64（实际 Fuse 未开启）。
- 旧硬护栏字段与公式未改；见 `gov-bench-metrics.json` / `.md`。

## 5. §8 资格门：冻结面优先（实证）

### 5.1 同一候选池的新旧门对照（真实检索数据，205 题，k=20，modeB）

| 口径 | admitted | 占比 |
|---|---:|---:|
| legacy（raw `sim>=min_sim`，旧归档冻结口径） | 3,729 | 0.3774 |
| beta（服务端逐路资格，生产管道口径） | 7,988 | 0.8083 |

- 检索池总量 9,882；两者都收 3,729；仅 legacy 收 0；**仅 beta 收 4,259**（raw sim 区间 `[0.2168, 0.5500]`，全部低于 `min_sim=0.55`）；都不收 1,894。
- 结论：beta 门会把这些命中带进证据集 → evidence / answer_credit / citations / 硬护栏输入**都会变**。

### 5.2 证据集级重放（`qaq-bench evidence-replay`，零 LLM）

对归档用**当前检索 + 当前代码**重放**最终证据集**（检索计划与归档运行时一致）：

| 归档 | 资格门 | 一致 / 总数 | 差异形态 | 缺失 ref 仍在库 |
|---|---|---:|---|---:|
| `full-enhanced-modeA.jsonl`（全部走 runner） | legacy | **193 / 205** | swap 10、missing_only 2 | 12 / 12 |
| `full-enhanced-modeA.jsonl` | beta | 77 / 205 | swap 80、extra_only 24、mixed 24 | 130 / 130 |
| `full-enhanced-modeB.jsonl`（单域走 pipeline，多域走 runner） | legacy | 129 / 205（单域 88/128，多域 **41/41**） | swap 10、missing_only 29、mixed 1 | 129 / 129 |
| `full-enhanced-modeB.jsonl` | beta | 147 / 205（单域 **117/128**，多域 30/41） | swap 16、extra_only 4、mixed 2 | 20 / 20 |

- Mode B 有 36 题无 `project_domain`（生产走 P1 路由）→ 离线不可复现，明确跳过（skipped=36），不假装一致。
- **关键结论（本轮新查明）**：归档是**混合口径**产物——runner 行（Mode A、Mode B 多域）只有 legacy 能复现（多域 41/41），pipeline 行（Mode B 单域）只有 beta 能复现（117/128）。现行实现正好对应：runner=legacy、pipeline=beta。两种口径**不能**互相替换（这正是 F1「冻结面优先」的实证依据）。
- 12 条 legacy 差异 = **10 条换位 + 2 条少 1 条**（`erb_conflicting_info_0412`、`sup_022`）；缺失的 12 条 source_ref **全部仍在库**（服务端 resolve 校验），差异来自归档与重放之间的语料/相似度漂移，不是口径差异。
- 明细：`evidence-replay-modeA.json` / `.md`、`evidence-replay-modeB.json` / `.md`。

### 5.3 rescore 的口径声明（不再声称能证明证据集不变）

`qaq-bench rescore -diff-out` 输出 `scope=metrics_only` 与口径说明：rescore 只重算机判 metrics（ref_hit/ref_subset/ref_strict/machine_ok/double_sided），归档行不含 hits，**diff=0 不能**证明证据集/answer_credit/citations 未变；证据集层面的证明见 §5.2。产物：`rescore-diff.json`（rows=15，changed_rows=0，scope=metrics_only）。

## 6. WP6：shadow 行为不变自证（如实披露）

- shadow 对 dsh + alasol-gui + 8,723 条 corpus compute+record，不参与检索/排序/答案。
- **确定性 replay**（OpenAI 兼容测试替身）：前后同 15 题（enhanced/modeB、温度 0、并发 3），投影含 action/answer/answer_credit/citations/evidence_refs/signals/metrics/double_sided **+ error/finish_reason**；`compared=15`，`diff_count=0`。
- **实跑（真实模型 step-5-preview，temperature=0）**：core 投影 **0/15** 有差异、full 投影 **12/15** 有差异（自由文本答案/引用/派生 metrics 的采样噪声）。历次实跑中 core 投影出现过 0–1 题差异，已定位为 `sup_006` 的 P1 路由采样噪声（两次 `route` 事件的 intent/ambiguous 不同 → 一边 A0 一边 A2），与 gov 层无关。明细：`gov-shadow-live-diff.json`。
- **口径声明**：before/after 两份结果都由当前代码产出（WP 前二进制未留存）→ 该对照证明「开启 gov 后行为零变化」，**不**证明「与 WP 之前逐字一致」；后者由 §5 的冻结口径保证。
- 详细报告：`gov-shadow-report.md`；机器可读 diff：`gov-shadow-diff.json`（replay）与 `gov-shadow-live-diff.json`（实跑）。

## 7. WP7：Fuse V0 单变量 λ 扫描（重跑，三层归因）

> ⚠️ **口径提示（本轮 code-reviewer 修正后重跑要求）**：本节数字由**修正前**的扫描代码产出。
> 修正后（entry 级 conflict 口径 + 查询级 Trust，见 §2.2）**必须重跑**才能得到可比数字；
> 父 agent 将分别跑 `conflict_scope=preserve` / `entry` / `doc` 三轮。
> `doc` 臂**逐字等价于本节旧行为**（= 修正前对照基线）；`entry` 臂是**条目级硬删对照**（默认，保持既有默认不变）；
> `preserve` 臂才是**目标生产语义**：conflict 不当 drop reason，冲突双方保留 → A3 双面（**与生产管道同口径**）。

零 LLM，205 题，modeB，**k=20**（= 生产 top_k），并发 3，检索池 9,882，预筛剔除 1,894，进入评分候选 7,988（其中合格 eligible 7,969），终 6 证据 1,010 条，资格门 `beta`（与生产管道同口径）。

> **baseline 口径声明（防误读）**：下表的 `baseline_credit_fuse` = 原 `0.6*norm_sim + 0.4*credit`，
> 但它**仍在 beta 准入门上**、只是**没有 Gov 资格门**；它**不是** legacy 归档 baseline
> （legacy = raw `sim>=min_sim`，admitted 3,729）。三者（baseline / gated / λ）都在**同一道 beta 准入门**上，
> 差别只在 Gov 资格门与打分公式。

| score_mode | λ | GT 进终 6 | 串扰题率 | 证据外域率 | 高相关低Trust恢复率 | 低相关噪声进入率 | 排序变化题数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `baseline_credit_fuse` | — | 0.9085 (149/164) | 0.0651 (11/169) | 0.0119 (12/1010) | null (0/0) | 0.0175 (58/3315) | 0 |
| `credit_fuse_gated` | — | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0205 (68/3315) | 7 |
| `gov_fuse_v0(λ=0.0)` | 0.0 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| `gov_fuse_v0(λ=0.1)` | 0.1 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| `gov_fuse_v0(λ=0.2)` | 0.2 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| `gov_fuse_v0(λ=0.4)` | 0.4 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| `gov_fuse_v0(λ=0.8)` | 0.8 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |

### 7.1 三层归因（R9）

- `baseline_credit_fuse` → `credit_fuse_gated`：**7 题** —— **资格门**的影响（其中 19 条 `unresolved_conflict` 剔除）。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：**95 题** —— **公式**（credit fuse → 纯 norm_sim）的影响。
- 合计 98 题 —— 与「baseline → λ=0」的 98 题一致（7 + 95 中有 4 题重叠）。

### 7.2 drop_reason 分母（R3）

- **预筛剔除**（进入候选池前）：`not_qualified` 1,894、`deprecated` 0、`anchor_unresolved` 0 —— 合计 1,894，**分母 = 检索池总量 9,882**。
- **Fuse 资格门**（进入评分后）：`unresolved_conflict` 19 —— **分母 = 进入评分的候选 7,988**（其中通过门、参与排序的 eligible 集合 7,969）。
- 两类 drop 不再混在同一张表里用同一个分母。

### 7.3 中性验收与 λ 结论

- 中性审计（**非零先验率**，正负偏置都算）：`not_covered_nonzero_prior_rate = 0/7,988`（率 0）——未治理覆盖的证据**没有**拿到任何非零先验；`covered_mean_score = null`（候选池无治理覆盖文档，不伪装 0）。分组口径 = **治理覆盖**（liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖），不再是 Freshness 覆盖——「无 Git 时间线」不等于「未治理」。
- **λ 家族全平的原因（诚实结论）**：本地候选池的 Liveness 全部是 `NOT_COVERED`（非 Git 语料）——按契约 §7「UNKNOWN/NOT_COVERED 中性」，这些候选 `trust_prior=0`，Trust 先验根本不会生效，因此 λ=0…0.8 结果完全相同。**本地语料无法为 Trust 先验提供任何证据**；此前的「排序变化 93–109 题」是 F2 缺陷（对未治理文档加权）造成的假象。
- **λ 结论（口径化）**：**在本语料 / 本指标集上无可测增量（≠无作用）**。
  - 排序 churn 很大（λ 各点与 λ=0 的排序差异最多 **98 题**），但**聚合指标无分辨率**——各 λ 点的 GT 进终 6 / 串扰题率 / 证据外域率**完全一致**。
  - 「测不出」只说明**当前样本与当前指标集**对这个变量没有分辨力，**不能**推出 Trust 先验无用；也**不能**由排序 churn 推出行为变好（churn 可能是纯次序噪声）。
  - 操作建议不变：**无 λ 推荐开启；保持 `[beta] fuse_v0=false`**；且 `fuse_v0=true` 时若 manifest 无治理覆盖文档，管道会**拒绝启用**（R6）。
- 完整曲线：`gov-fuse-scan.json` / `.md`。

### 7.4 效应边界（本轮补齐的披露项）

| 项 | 事实 | 含义 |
|---|---|---|
| **冲突证据基** | 全库**仅 1 条 conflict 关系 / 2 个 entry**（`proj-ember/ember-plan.md` ↔ `proj-ember/ember-meeting.txt`；库内 relations：alias 1,635 / **conflict 1** / duplicate 2） | 冲突效应的一切结论只建立在这一条关系上；**不得外推**为「文档治理普遍如此」。§2.2 的「57 条候选被剔、其中 38 条为同文档非冲突 chunk」正是这 1 条关系在 doc 硬删臂下的**连坐放大**。 |
| **anchor 分量零方差** | 检索池 **9,882/9,882** 命中 `anchor_state=resolved`（store 语料条目全为 active）→ 进入评分候选的 `Trust.anchor` **恒为 1.000**（取值分布只有一个键） | **本轮未检验 anchor 差异**（anchor 对先验无区分力）——**≠ anchor 无用**。要检验 anchor，必须引入 drifted/unresolved 锚点的语料。 |
| **drop audit 的两个数字** | entry 硬删对照臂：`unresolved_conflict` 19 条候选（去重 ref 2 / 去重文档 2）→ 受影响 **10 题**、**被丢 GT 12 条（证据实例）**；题级 GT 进终 6 只从 **149 → 148（掉 1 题）** | 「被丢 GT 12 条」是**证据实例**数，题级指标按**题**计：受影响的 10 题里有 **9 题**靠**家族映射**（同族替代引用）仍命中 GT → 两个数字**不矛盾**，差距来自家族映射而不是统计错误。 |
| **doc 硬删对照臂** | 57 条候选被剔（去重 ref 10 / 文档 2）→ 13 题受影响、被丢 GT 32 条；题级 **149 → 144（掉 5 题）** | 整篇连坐把同文档的**非冲突 chunk** 一起删掉（38 条），是「文档级 conflict 连坐」的直接证据。 |
| **preserve（生产语义）臂** | conflict **不是** drop reason → 冲突双方保留 → `conflictFlag=true` → **A3 双面卡片** | 这才是产品既有语义（**须用 `-conflict-scope preserve` 显式跑**）；硬删两臂（entry 默认 / doc）只是**对照**。 |

> preserve 臂的数字待父 agent 重跑后补入（见 §2.3 重跑要求）。

## 8. 验证

| 命令 | 结果 |
|---|---|
| `go build ./...` | PASS |
| `go test -count=1 ./...`（本轮口径修正后） | PASS |
| `go test -race -count=1 ./internal/gov ./internal/bench ./internal/store ./internal/signals ./cmd/qaq-gov ./cmd/qaq-bench` | PASS |
| `qaq-gov collect-store -db bench.db`（本轮重生成 store manifest） | PASS：entries 13,856 / relations 1,638 / distinct_paths 8,825；journal_mode=wal、`-wal` 空 → **显式快照警告**（不静默少读） |
| `go test -count=1 ./...` | PASS（19 个有测试的包全绿，另 3 个包无测试文件） |
| `go vet ./...` | PASS |
| `go test -race -count=1 ./internal/gov ./internal/bench ./internal/pipeline ./internal/signals ./internal/config ./cmd/qaq-gov ./cmd/qaq` | PASS |
| `qaq-gov collect`（dsh 25,877 commit 全量） | PASS，55.7 s，5,329 docs 全覆盖，schema gov-v2 |
| `qaq-gov collect`（alasol-gui / 非 Git / `[beta].repo_path` 回落） | PASS，reopen 正确，namespace 取自同一份配置 |
| `qaq-gov shadow`（replay before/after + 实跑 live-diff） | PASS，14,057 manifest，notice 计数 0，replay diff=0，实跑 core 0/15、full 12/15 如实披露 |
| `qaq-gov live-diff` | PASS（实跑对照可复现） |
| `qaq-bench gov-metrics`（λ 扫描 + 资格门对照） | PASS，205 题，k=20，三层归因；对照点与 λ 点的中性审计对称 |
| `qaq-bench run` + `fuse_v0=true` | PASS（显式拒绝：非零退出、无结果文件、无 LLM 开销）；`fuse_v0=false` 的 run 正常 |
| `qaq-bench evidence-replay`（证据集级重放） | PASS，Mode A：legacy 193/205、beta 77/205；Mode B：legacy 129/205、beta 147/205（36 题无域跳过） |
| `qaq-bench rescore -diff-out` | PASS，rows=15，changed_rows=0，scope=metrics_only |
| `qaq ask` | PASS，A0，6 条 evidence |
| 跨进程 JSONL 竞争写 | PASS，两个子进程各 25 次写后 reopen 正常；活锁不被抢（心跳）、死锁 30 s 回收 |
| **本轮（preserve 语义 + 报告边界）** `go build ./...` | PASS |
| **本轮** `go vet ./...` | PASS |
| **本轮** `go test -count=1 ./...` | PASS（全部有测试的包全绿） |
| **本轮** `go test -race -count=1 ./internal/gov ./internal/bench ./internal/pipeline ./internal/store ./internal/signals ./internal/config ./cmd/qaq-gov ./cmd/qaq-bench ./cmd/qaq` | PASS |
| **本轮** `qaq-bench gov-metrics`（无 `-results`、无 `-server`） | PASS：metrics 报告渲染正常；结果级覆盖度 0/0 行已注明「本轮未注入 -results」 |
| **本轮** 完整 205 题扫描 | **未跑**（按要求由父 agent 跑 preserve 臂） |

## 9. 改动文件（R1–R9 + 本轮口径修正）

- `internal/bench/evidence_replay.go`：Mode B 按域过滤（R1）、差异形态分类 + 在库校验（R2）、按域数量分组一致率、`RenderEvidenceReplayReport`。
- `internal/bench/gov_probe.go`：`credit_fuse_gated` 对照点与三层归因（R9）、预筛/Fuse drop 分母分离与字段改名（R3）、探针 qual mode 来源（R5）、渲染同步。
- `internal/bench/gov.go`：`manifest_notices` 输出（R4）。
- `internal/bench/runner.go`：资格门来源改 `[bench].qualification_mode`（R8）。
- `internal/bench/gov_scan_mode_test.go`（新增）：R1/R5/R3/R9 测试。
- `internal/config/config.go`：新增 `[bench]` 段（一消费者一键）、schema 只接受 gov-v2（R4/R8）。
- `internal/gov/gov.go`：`SchemaVersion=gov-v2`、`LegacySchemaVersion`、`Notices`、旧 schema 显式降级（R4）。
- `internal/gov/liveness.go`：`IsCurrentIntent` 否决词收紧（R7）。
- `internal/gov/persistence.go`：`ManifestNotices` / `CountNotices`。
- `internal/pipeline/pipeline.go`：`SetGovFuse` fail-closed（R6）。
- `cmd/qaq-gov/main.go`：配置单一来源（namespace/schema/repo_path 同源，R8）、manifest notice 披露（R4）。
- `cmd/qaq-bench/main.go`：evidence-replay 支持多归档 + 出 .md；`gov-metrics` flag 默认空、notice 输出；`rescore` 口径声明。
- 配置：`config.toml`、`config-bench.toml`、`bench-results/beta/config-replay.toml` 的 `[beta].schema_version=gov-v2` 与新增 `[bench]` 段。
- 测试：`internal/bench/gov_scan_mode_test.go`（新）、`internal/gov/liveness_test.go`、`internal/gov/gov_test.go`、`internal/config/config_test.go`、`internal/pipeline/gov_fuse_test.go`、`cmd/qaq-gov/main_test.go`。
- **本轮（store 适配器 / gov 扫描口径）**：
  - `internal/signals/signals.go`：`ScopeFitForProjects`（多域口径；`ScopeFitFor` 复用它）。
  - `internal/gov/trust.go`：`TrustForEvidence`（查询感知 + 条目感知）、`TrustScore` 夹紧 [0,1]。
  - `internal/gov/gov.go`：`TrustRegistration.QueryProjects`、`NormalizeDocPath`、trust_score 区间校验。
  - `internal/gov/store.go`：条目级 provenance（`conflict_entry_ids` / `alias_entry_ids`）、文档级 conflict 的显式 notice、`CollectStoreWithStats`。
  - `internal/bench/gov_probe.go`：`ConflictScope`（entry/doc）、查询级 Trust、drop 审计、排序变化拆分、覆盖度统计、报告边界小节。
  - `internal/bench/gov.go`：报告「口径与边界」小节（baseline 标签 / 人工标签不适用 / 真实 project_id）。
  - `internal/bench/scorer.go`：`docPrefix` 复用 `gov.NormalizeDocPath`。
  - `internal/store/store.go` + `internal/store/snapshot.go`（新）：`OpenReadOnly` 副作用事实说明、`JournalMode`、`SnapshotInfo`（WAL 缺失/为空告警 + strict fail-closed）。
  - `cmd/qaq-gov/main.go`：`collect-store` 摘要新增快照规模与 WAL 字段、显式 warning、`-strict-snapshot`。
  - `cmd/qaq-bench/main.go`：`gov-metrics -conflict-scope entry|doc`。
  - 测试（新增）：`internal/bench/gov_conflict_scope_test.go`、`internal/bench/gov_report_scope_test.go`、`internal/gov/trust_test.go`、`internal/store/snapshot_test.go`；改：`internal/gov/store_test.go`、`internal/signals/signals_test.go`。
- **本轮（生产管道 preserve 语义 + 报告边界补齐 · P1-new / P2-a..P2-i）**：
  - `internal/pipeline/pipeline.go`：gov fuse 改 **preserve 语义**（conflict 不当 drop reason）+ **查询/条目感知 Trust**（`govEvidenceTrust`）、条目级 liveness（`govEntryLivenessState`）。
  - `internal/gov/liveness.go`：新增 `EntryLivenessStatus` / `EntryLivenessState`（**管道与扫描的单一 liveness 口径**：文档级 CONFLICT 不连坐）。
  - `internal/gov/trust.go`：`TrustScore` 分量夹取后再合成 + 解释显示夹取后分量（`ClampTrustComponent` / `trustComponents`）、`TrustForEvidence` 标 `evidence-recomputed`。
  - `internal/gov/gov.go`：`Trust.TrustBasis` 字段 + `Normalize` 标 `static-audit`。
  - `internal/gov/store.go` / `git.go` / `corpus.go`：provenance `trust_basis=static-audit`。
  - `internal/bench/gov_probe.go`：`ConflictScope` 增 **preserve**（目标生产语义 A3；默认仍是 entry）、`conflictIsDropReason` / `unresolvedConflict`、`resolveGovEntryScope` 改为条目事实（缺则 NOT_COVERED）、`govEntryLivenessState`、删除死代码 `govTrustScopeNoteUnused`、覆盖度新增冲突证据基 / anchor 方差、报告新增「冲突证据基」「anchor 分量零方差」「λ 结论口径」小节、文案改称「条目级/文档级**硬删对照**」。
  - `internal/bench/gov.go`：结果级覆盖度 0/0 时注明「本轮未注入 -results」；`trust_basis` 文案。
  - `cmd/qaq-bench/main.go`：`-conflict-scope preserve|entry|doc`。
  - 测试（新增/改）：`internal/pipeline/gov_fuse_test.go`（A3 保全 / 查询感知 Trust / 条目级 liveness）、`internal/bench/gov_conflict_scope_test.go`（preserve 臂 / entry scope 不回落）、`internal/bench/gov_report_scope_test.go`（口径改称 / 0/0 注明）、`internal/bench/gov_probe_test.go`（drop_reason 断言改用 entry 硬删臂）、`internal/gov/trust_test.go`（trust_basis / 解释与分数一致）。

## 10. 关键决策

1. **冻结面优先**：bench runner 资格门默认 legacy 复现归档；新统一门是显式 opt-in；pipeline 保持线上既有 beta 语义（行为零变化）。两者共用同一 helper、两种语义。
2. **配置一消费者一键**：`[bench].qualification_mode`（runner）与 `[bench].gov_probe_qualification_mode`（探针）分开，避免「改了它等于改了线上检索」的误解。
3. Trust 只从**原始注册字段**机械重算；上传方给的分/解释一律丢弃；缺注册字段 → 显式 `NOT_COVERED`；gov-v1 旧文件带 notice 显式降级（schema 升 gov-v2）。
4. Liveness V0 保守：Git 距离只产生 UNKNOWN/CURRENT，不凭距离自动 STALE；STABLE 必须人工审计。
5. Fuse 的 Trust 先验只对已治理覆盖状态生效；UNKNOWN/NOT_COVERED 中性；**无治理覆盖文档时拒绝启用**（fail-closed，不静默退化）。
6. λ 实验必须带同族 λ=0 对照点**和** `credit_fuse_gated` 对照点，否则「公式变了」与「门变了」无法归因。
7. 影子行为自证：确定性 replay 与真实模型实跑**分开披露**，并写明 before/after 的口径边界。
8. **conflict 是「呈现」问题，不是「删除」问题**：产品既有语义是「冲突双方保留 → conflictFlag → A3 双面」。因此 gov 资格门**不**把 conflict 当 drop reason（`preserve`），entry/doc 两条硬删臂只作**敏感性对照**——扫描要复现生产必须显式 `-conflict-scope preserve`（默认保持 `entry` 不变，不静默改口径）。
9. **文档级状态不连坐条目**：manifest 的文档级 CONFLICT 只说明「这篇文档里有冲突条目」，不能据此把同文档的其它条目打成不可用；liveness 的单一实现放在 `gov.EntryLivenessState`，管道与扫描共用。

## 11. 遗留问题与诚实边界

- 8,723 条非 Git corpus 文档没有 Freshness/Liveness 覆盖；这是数据边界，不用墙钟或 0 伪装。
- 人工标签由 coding agent 逐条复核整理，不是企业组织人工审批或永久 STALE 授权；12 条标签全部命中 manifest（未匹配 0）。
- 机器 Liveness 对 5,334 条 Git 文档均为 UNKNOWN；known-stale 命中 0/7、漏判 7/7，符合 V0「不自动判 STALE」的保守设计，也说明自动状态机尚未达到运营命中要求。
- `changed_loc_distance` 在 anchor=文档最后实质变更的定义下恒为 0（构造值，不是逐文档实测 diff）；它不是代码依赖距离。
- **λ 扫描在本地语料上无法区分 λ**（无治理覆盖候选）；要得到 λ 结论，需要有治理覆盖文档的语料或人工标注扩展。**在本语料/本指标集上无可测增量（≠无作用）**——排序 churn 很大但聚合指标无分辨率。
- **本轮（preserve 语义）后，§7 的扫描数字尚未重跑**：`preserve`（目标生产语义）/ `entry`（条目级硬删对照，默认）/ `doc`（文档级硬删对照）三轮 store 扫描由父 agent 执行；本轮**不跑**完整 205 题扫描。
- 生产管道的 gov fuse 已改 **preserve 语义**（conflict 不当 drop reason、条目级 liveness、查询/条目感知 Trust）；但 `[beta] fuse_v0=false` 默认关 + namespace 闸 → **线上行为未变**（本轮只改 beta 路径）。
- store manifest 的 `trust.registration.query_project` 仍是「文档自己的项目」（静态审计值，scope_fit 恒 1.0，**trust_basis=`static-audit`**）；查询级 Trust（`evidence-recomputed`）只在扫描/管道里算，不回写 manifest。
- **冲突证据基极小**：全库仅 1 条 conflict 关系 / 2 个 entry → 冲突相关结论不得外推；**anchor 分量零方差**（9,882/9,882 resolved → Trust.anchor 恒 1.000）→ 本轮**未检验 anchor 差异**。
- 管道与扫描的**条目 scope 口径**：条目 scope 只认条目事实（`hit.Meta.Scope`）；缺失时显式 `NOT_COVERED`，**不**回落文档级 registration（宁可未知，也不假装知道）→ 这类条目在 gov fuse 里**中性**（无 Trust 先验）。
- 证据集重放与归档仍有 12/205（Mode A）不一致：10 条换位 + 2 条少 1 条；缺失的 12 条 source_ref **全部仍在库**（已逐条校验）→ 属归档与重放之间的语料/相似度漂移。
- Mode B 有 36 题无 `project_domain`，生产依赖 LLM 路由 → 离线不可复现，已明确跳过（不假装一致）。
- 老 Git（<2.31）走 `-m` 兼容路径：与 `--diff-merges=first-parent` 语义等价（单测逐字段比对），但未在真实老 Git 上跑过。
- 祖先位集内存预算 512 MiB：超过即 fail-closed 报错（不静默近似）；超大仓需拆分或调大预算。
- JSONL 锁靠心跳续命（5 s）；进程被强杀后依赖 30 s 陈旧回收。
- 临时 qaqd/replay 已停止；复现实验需按本报告命令重新启动。

## 12. §10 验收清单

- [x] gov 字段契约落地（schema_version/provenance，原始与派生分离；Trust 带 registration 原始字段；schema gov-v2）
- [x] `qaq-gov collect`：dsh 25,877 commit 全量 55.7 s；距离可复现（`git-distance-v2`）；NOT_COVERED 正确
- [x] Trust 分量可解释且**机械重算**；conflict 不入 trust；上传方伪造被拒；旧 schema 显式提示
- [x] Liveness 七态 + 12 条人工标签对照（matched 12/12，未匹配显式披露）
- [x] benchmark 扩展覆盖度/分组指标；**原指标零口径变化**（runner 默认 legacy 资格门）
- [x] §8 冻结面优先：候选池对照 + 证据集级重放（Mode A legacy 193/205、beta 77/205；Mode B 归档为混合口径，逐组验证）
- [x] shadow 行为自证：replay 逐题 diff=空；实跑采样差异（core 0/15、full 12/15）如实披露
- [x] Fuse V0 λ 曲线 + 同族 λ=0 对照 + `credit_fuse_gated` 对照（三层归因）+ 资格门 drop_reason 分母各自明确；默认关；无治理覆盖时拒绝启用
- [x] `qaq-bench run` 遇 `fuse_v0=true` 显式拒绝（混合口径不静默）；中性指标改为非零先验率（正负偏置都查）且非恒真；对照点带 observations，JSON/MD 对称
- [x] **生产管道 gov fuse = preserve 语义**：conflict 不当 drop reason、条目级 liveness、查询/条目感知 Trust；冲突双方都进剪枝集 → `conflictFlag=true` → A3 双面
- [x] 扫描与管道同口径：`conflict_scope=preserve`（默认）/ `entry`（条目级硬删对照）/ `doc`（文档级硬删对照）；报告口径改称与边界披露齐备（冲突证据基 / anchor 零方差 / λ 结论口径 / 0/0 未注入 -results）
- [x] `go build ./...`、`go test -count=1 ./...`、`go vet ./...`、相关包 `-race` 全绿
- [x] beta 结果报告 + 未决清单落 `bench-results/beta/`
