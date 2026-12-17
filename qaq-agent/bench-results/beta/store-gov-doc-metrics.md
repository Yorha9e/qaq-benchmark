# Beta Gov Benchmark Extension

- schema_version: gov-v2
- scope: store
- documents: 8825

## 覆盖类（n/N）

| metric | n/N | rate |
|---|---:|---:|
| Timeline 项目覆盖率 | 0/13 | 0.0000 |
| anchor_commit 绑定率 | 0/8825 | 0.0000 |
| Trust 可计算率 | 8825/8825 | 1.0000 |
| Freshness 可计算率 | 0/8825 | 0.0000 |
| Liveness 已检查率 | 8825/8825 | 1.0000 |
| NOT_COVERED 占比 | 0/8825 | 0.0000 |
| UNKNOWN 占比 | 0/8825 | 0.0000 |
| 结果 gov 块覆盖率 | 0/0 | null |
| 逐证据 Trust 覆盖率 | 0/0 | null |
| 逐证据 Freshness 覆盖率 | 0/0 | null |
| 逐证据 Liveness 覆盖率 | 0/0 | null |
| 逐证据 Fuse 覆盖率 | 0/0 | null |

## 人工标签质量类（n/N）

| known-stable 命中 | 0/0 | null |
| known-stale 命中 | 0/0 | null |
| STABLE 误标率 | 0/0 | null |
| STALE 漏判率 | 0/0 | null |
| SUSPECT 精确率 | 0/0 | null |

## 状态分布
- NOT_COVERED: 0
- UNKNOWN: 0
- CURRENT: 8823
- STABLE: 0
- SUSPECT: 0
- STALE: 0
- CONFLICT: 2

## manifest 显式提示（旧 schema 降级等；不静默）
- store conflict 为**文档级聚合**：本文件有 1 个条目参与 conflict 关系 → 文档 Liveness=CONFLICT；同文档的**非冲突条目**不应连坐，条目级判定请用 hit.meta.conflict（见 provenance.raw.conflict_entry_ids）

## §8 资格门对照（同一候选池，legacy vs beta）

- questions: 205；候选池命中总数: 9882；min_sim: 0.55
| 口径 | admitted | 占比 |
|---|---:|---:|
| legacy（raw sim>=min_sim，旧归档冻结口径） | 3729 | 0.3774 |
| beta（服务端逐路资格，生产管道口径） | 7988 | 0.8083 |

- 两者都收: 3729；仅 legacy 收: 0；**仅 beta 收**: 4259；都不收: 1894
- 仅 beta 收的命中的 raw sim 区间: [0.2168, 0.5500]（都低于 min_sim=0.55——服务端逐路资格放行、raw 门槛挡掉）
- 样例: `[github/dsid_8170deb02b6644bea692e5dcafcb1f4b.md#v1 param gateway + structured-response coercion for /v1/chat.completions~0 github/dsid_321f050a1173469fb4a461b5cd96d170.md#chat.completions: normalize response framing + expanded params mapping for OpenAI parity~0 github/dsid_c7860fdbc17a48b0b6c5f9a0c5e3d054.md#Coalescing Invoker: grace-period batching, deterministic injection, and structured-output streaming compatibility~0 github/dsid_65a20b1510884e868adff38e59c95e13.md#Add quantization quality sanity suite (golden prompts + lightweight scoring)~0 github/dsid_8262846551a145ae9ec4ea1c78a7f1c7.md#Three-way SDK protocol normalization, stream helpers, and graceful reauth + compatibility bumps~0 github/dsid_9ec4dad2e8d54ac8923f009ef8b67d10.md#Introduce atomic lint adapter and rollbackable release quiesce~0 github/dsid_a560a94faf9c40ec9782d125d94fc009.md#Load shedding: consistent Retry-After + correlation IDs; document client retry contract~0 github/dsid_34d52b8276474367af6601ec28a50758.md#Orthogonal session adapter and explainable retry profiles across SDKs~0 github/dsid_8e75a79be9814d618e1c6c46ca44fdb2.md#Introduce token saliency smokecheck and CI soft-fail adapter~0 github/dsid_86ef5fa73b2f40d3a8ab01378805e707.md#openai-bridge: v13 Responses compatibility - forward seed + structured attrs passthrough~0 github/dsid_87e7d66185b94baab69a554ad9bdc614.md#Add RAG + agent quickstart template walkthrough (setup, run, observability)~0 github/dsid_0c31df4fece5415a8658d41705e2c93c.md#policy transparency endpoint and kms pseudonymization adapter~0 github/dsid_7b7fa7dcb38742859aa5277220e4a67b.md#Introduce onboarding compatibility linter and release-impact estimator~0 github/dsid_f7df8b6bc3094b4998610058d0990afd.md#Implementation notes - Cardinality: the dashboard does NOT group by raw request path. It uses normalized route_id (template) and requires users to select an experiment_id for most by-variant panels. We avoid “group by {route_id, experiment_id, variant_id, model_id, region}” in single queries unless the user is already scoped down.~5 github/dsid_289090eb43224d088cdc6fcdc57dcbff.md#Introduce sparse-metadata inference + heuristic compatibility layer and release-note synth~0 github/dsid_4b955668c96f4ec3a119a33780f97d61.md#Add Quickstart Templates troubleshooting page (common errors + fixes)~0 github/dsid_291cbd5ea9524941887b6b872a708156.md#Introduce universal cost-onramp templates and quant safelist adapter~0 github/dsid_ae455bffe226412c9973991ef2d34a72.md#gateway: return 409 + standardized error payload for residency policy violations~0 github/dsid_eb60a5f24a2a4eb0807ba8a42324df8b.md#Add CI smoke tests for streaming + tool-calling + retrieval (flake-mitigated)~0 github/dsid_f7df8b6bc3094b4998610058d0990afd.md#Data sources / metric expectations This dashboard assumes the router/runtime emits experiment dimensions on key metrics and/or spans, as implemented in the core monorepo (see redwood PRs: request context plumbing + OTel tagging). The queries here are written to tolerate partial rollout by falling back to "All variants" if variant tags are absent.~3]`
- 结论：beta 门会把「仅 beta 收」的命中带进证据集 → evidence/answer_credit/citations/硬护栏输入都会变；
  因此旧 benchmark 归档**不能**用 beta 门重算（会破坏可复现性）。


# Beta Gov Fuse V0 λ Scan

- scope: store
- questions: 205
- claims_mode: modeB
- k: 20
- concurrency: 3
- qualification_mode: beta（候选池准入门口径；**所有臂**都在这道门上）
- conflict_scope: **doc**（文档级**硬删对照**：manifest 标 CONFLICT 的**整篇**文档被剔除（旧行为，敏感性对照臂））
  → 本臂是**硬删对照**，**不是**生产语义（conflict 被当 drop reason → conflictFlag 可能为 false → A3 被抑制）；
    要复现生产管道口径请显式跑 `-conflict-scope preserve`（冲突保留 → A3 双面卡片）。
- baseline（`baseline_credit_fuse`）= 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**。
  ⚠️ 它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`，admitted 3729）；两者不可混称、不可互相替代。
- 实验点: `norm_sim + λ*(2*trust-1)`（score_mode=`gov_fuse_v0(λ=…)`）；λ=0 是**同族对照点**（纯 norm_sim、同资格门、无先验）。
- 指标定义: 零 LLM；同一检索候选池、同一 context_budget=6；Freshness 不进 Fuse；UNKNOWN/NOT_COVERED 中性（trust_prior=0，FinalScore=BaseSim）。低相关=norm_sim<0.5 且非 GT；高相关低 Trust=baseline GT 缺席但候选含 Trust<0.7 的 GT。score_mode 区分三个层次：baseline_credit_fuse（**beta 准入门**、**无 Gov 资格门**）、credit_fuse_gated（**beta 准入门** + Gov 资格门）、gov_fuse_v0(λ=…)（beta 准入门 + Gov 资格门 + V0 公式）；λ=0 是同族对照点（纯 norm_sim、同资格门、无先验）。baseline_credit_fuse **不是** legacy 归档 baseline（legacy=raw sim>=min_sim）；三个臂都在**同一道 beta 准入门**上，差别只在 Gov 资格门与打分公式。drop_reason 分母：预筛剔除用检索池总量，Fuse 资格门用进入评分的候选数。

| score_mode | λ | GT进终6 | 串扰题率 | 证据外域率 | 高相关低Trust恢复率 | 低相关噪声进入率 | 排序变化(集合/仅顺序) |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline_credit_fuse | — | 0.9085 (149/164) | 0.0651 (11/169) | 0.0119 (12/1010) | null (0/0) | 0.0175 (58/3315) | 0 (0/0) |
| credit_fuse_gated | — | 0.8780 (144/164) | 0.0828 (14/169) | 0.0209 (21/1006) | null (0/0) | 0.0256 (85/3315) | 12 (12/0) |
| gov_fuse_v0(λ=0.0) | 0.0 | 0.8720 (143/164) | 0.0828 (14/169) | 0.0219 (22/1006) | null (0/0) | 0.0259 (86/3315) | 102 (60/42) |
| gov_fuse_v0(λ=0.1) | 0.1 | 0.8780 (144/164) | 0.0828 (14/169) | 0.0209 (21/1006) | null (0/0) | 0.0256 (85/3315) | 75 (35/40) |
| gov_fuse_v0(λ=0.2) | 0.2 | 0.8780 (144/164) | 0.0828 (14/169) | 0.0209 (21/1006) | null (0/0) | 0.0256 (85/3315) | 38 (17/21) |
| gov_fuse_v0(λ=0.4) | 0.4 | 0.8780 (144/164) | 0.0828 (14/169) | 0.0209 (21/1006) | null (0/0) | 0.0256 (85/3315) | 78 (47/31) |
| gov_fuse_v0(λ=0.8) | 0.8 | 0.8780 (144/164) | 0.0828 (14/169) | 0.0199 (20/1006) | null (0/0) | 0.0256 (85/3315) | 108 (81/27) |

## 三个层次的归因（排序变化题数：集合变化 / 仅顺序变化）
- `baseline_credit_fuse` → `credit_fuse_gated`：12 题（集合变化 12 / 仅顺序变化 0）—— **资格门**（含 57 条 unresolved_conflict 剔除）的影响。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：94 题（集合变化 49 / 仅顺序变化 45）—— **公式**（credit fuse → 纯 norm_sim）的影响。
- `baseline_credit_fuse` → `gov_fuse_v0(λ=0.0)`：102 题（集合变化 60 / 仅顺序变化 42）—— 两者合计。

## 资格门 drop_reason 分布（分母各自明确）
- **预筛剔除**（进入候选池前；分母 = 检索池总量 9882）：
  - `deprecated`: 0
  - `anchor_unresolved`: 0
  - `not_qualified`: 1894
  - 预筛剔除合计: 1894
- **Fuse 资格门**（进入评分后；分母 = 进入评分的候选 7988）：
  - gov_fuse_v0(λ=0.0): `map[unresolved_conflict:57]`（drop 57/7988）
  - gov_fuse_v0(λ=0.1): `map[unresolved_conflict:57]`（drop 57/7988）
  - gov_fuse_v0(λ=0.2): `map[unresolved_conflict:57]`（drop 57/7988）
  - gov_fuse_v0(λ=0.4): `map[unresolved_conflict:57]`（drop 57/7988）
  - gov_fuse_v0(λ=0.8): `map[unresolved_conflict:57]`（drop 57/7988）

## 资格门 drop 审计（连坐效应可见）

| drop_reason | 候选实例 | 去重 source_ref | 去重文档 | 受影响题数 | 被丢 GT |
|---|---:|---:|---:|---:|---:|
| `unresolved_conflict` | 57 | 10 | 2 | 13 | 32 |

- `unresolved_conflict`：受影响题号 sup_001, sup_003, sup_004, sup_005, sup_009, sup_010, sup_011, sup_012, sup_013, sup_014, sup_020, sup_021 …（共 13 题）
  - 样例 ref：[proj-ember/ember-plan.md#人群策略~2 proj-ember/ember-meeting.txt#~3 proj-ember/ember-meeting.txt#~2 proj-ember/ember-plan.md#预算审批链~1 proj-ember/ember-plan.md#项目概况~0 proj-ember/ember-plan.md#素材规范~3 proj-ember/ember-meeting.txt#~5 proj-ember/ember-meeting.txt#~0 proj-ember/ember-meeting.txt#~4 proj-ember/ember-plan.md#排期与复盘~4]
- 「被丢 GT」是**证据实例**数；题级指标按**题**计——同族替代引用（family 映射）
  可让该题仍命中 GT → 两者不必相等，差距不是矛盾。
- ⚠️ `unresolved_conflict`：去重 ref（10）> 去重文档（2）→ 同一文档的多个 chunk 被连坐（doc 口径的典型特征）。
## 中性审计（未治理覆盖组：liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）

| score_mode | 未治理覆盖候选 | 非零先验 | 非零先验率 | 未治理覆盖均分 | 治理覆盖均分 | 得分差 |
|---|---:|---:|---:|---:|---:|---:|
| credit_fuse_gated | 0 | 0 | null (0/0) | null | 0.5388 | null |
| gov_fuse_v0(λ=0.0) | 0 | 0 | null (0/0) | null | 0.5388 | null |
| gov_fuse_v0(λ=0.1) | 0 | 0 | null (0/0) | null | 0.6253 | null |
| gov_fuse_v0(λ=0.2) | 0 | 0 | null (0/0) | null | 0.7117 | null |
| gov_fuse_v0(λ=0.4) | 0 | 0 | null (0/0) | null | 0.8846 | null |
| gov_fuse_v0(λ=0.8) | 0 | 0 | null (0/0) | null | 1.2303 | null |

- `baseline_credit_fuse` 不带 Gov 资格门（只有 beta 准入门），无门级中性审计 → 该行不出现。
- 非零先验率期望为 0：未治理覆盖的证据按契约 §7 中性（不加分也不减分）；正负偏置都计入。

## 效应集中度 / 未覆盖分支（哪些结论有样本、哪些没测）

- **conflict drop 效应集中度**：候选实例 57（去重 ref 10 / 去重文档 2）→ 影响 13 题；其中 **GT 被丢 32 条**（引用命中率因此下降）。
  - 受影响题号：sup_001, sup_003, sup_004, sup_005, sup_009, sup_010, sup_011, sup_012, sup_013, sup_014, sup_020, sup_021 …（共 13 题）
  - ⚠️ 去重 ref（10）> 去重文档（2）→ 存在**同文档多 chunk 连坐**；entry 口径下应显著小于该比例。
- **冲突证据基**：进入评分的候选里，处于 conflict 关系的候选 19 条（涉及去重文档 2 篇）；冲突效应的全部结论只建立在这条证据上——样本极小，结论不得外推。
- **anchor 分量零方差**：候选 7988/7988 的 anchor_state=`resolved` → Trust.anchor 恒为 1.000（取值分布 map[1.000:7988]）→ **本轮未检验 anchor 差异**（anchor 对先验无区分力，不是「anchor 无用」）。
- liveness 分支 `STALE`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- liveness 分支 `SUSPECT`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- liveness 分支 `UNKNOWN`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- Freshness：全部候选 `NOT_COVERED` → **本轮不测 Freshness**（store 语料无 Git 时间线）。
- 中性审计：未治理覆盖组 **N=0**（空集，**未检验**）——本轮候选全部落在「已治理覆盖」组。
- 高相关低 Trust 恢复率：分母 **0** → **指标无适用样本**（本轮没有「baseline 缺席但候选含低 Trust GT」的题）。
- λ=0.1 与 λ=0.0 的 GT 进终 6 差 **1** 条（题级样本 164）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
- λ=0.2 与 λ=0.0 的 GT 进终 6 差 **1** 条（题级样本 164）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
- λ=0.4 与 λ=0.0 的 GT 进终 6 差 **1** 条（题级样本 164）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
- λ=0.8 与 λ=0.0 的 GT 进终 6 差 **1** 条（题级样本 164）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
## λ 结论口径（排序 churn ≠ 聚合指标增量）

- **排序 churn**：λ 各点与 λ=0 的排序差异最大 108 题（集合变化/仅顺序变化见上表）——排序层面确实动了。
- **聚合指标有差异**：各 λ 点的 GT 进终 6 / 串扰 / 外域不完全一致（见上表）→ 差异幅度需结合题级样本量判断。
## 已知边界
- 本结果为 store 范围的离线探针，不是企业试点结论。
- covered/not_covered 得分差只在对应候选存在时报告；无覆盖组为 null，不伪装 0。
- Freshness 不进入 Fuse；UNKNOWN/NOT_COVERED 的 trust_prior=0 且不自动否决（FinalScore=BaseSim）。
- `baseline_credit_fuse`（beta 准入门 + 无 Gov 资格门）、`credit_fuse_gated`（beta 准入门 + Gov 资格门）、`gov_fuse_v0(λ=0)`（beta 准入门 + Gov 资格门 + 纯相似度）三者互不等价，见上面归因。
- manifest 里的 Trust 是**静态审计值**（trust_basis=`static-audit`：其 query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描用的是**条目级 + 查询级重算**的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。
- scope_fit 口径：baseline credit 与 gov Trust 用**同一个**条目 scope 值（**条目事实** hit.Meta；缺失 → NOT_COVERED，
  **不**回落文档级 registration.entry_scope）+ **同一个**题目域集合（多域题命中任一域即贴合）；Mode A 也按题面域算贴合度（与检索是否按域过滤无关）。
- manifest 使用的 project_id：[global project:confluence project:fireflies project:github project:gmail project:google_drive project:hubspot project:jira project:linear project:proj-beacon project:proj-ember project:proj-tide project:slack] —— **真实 project_id**（不是 `project:beta-*`），因此生产的 `[beta].namespace` 闸**不会**直接启用它；本轮仅离线扫描。


## 口径与边界（避免误读）

- **baseline 标签**：`baseline_credit_fuse` = 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**；
  它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`）。两者不可混称。
- 本轮 conflict_scope = **doc**（文档级**硬删对照**：manifest 标 CONFLICT 的**整篇**文档被剔除（旧行为，敏感性对照臂））。
- manifest 使用的 project_id：[global project:confluence project:fireflies project:github project:gmail project:google_drive project:hubspot project:jira project:linear project:proj-beacon project:proj-ember project:proj-tide project:slack]
  → 这是**真实 project_id**（不是 `project:beta-*`），因此生产的 `[beta].namespace` 闸**不会**直接启用它；本轮仅离线扫描。
- 人工标签对照：matched=0 → **不适用**（人工标签属 git 语料；本轮 manifest 不是那套语料，
  指标不成立，不要把 0/0 读成「质量为 0」）。
- 结果级覆盖度（结果 gov 块 / 逐证据 Trust·Freshness·Liveness·Fuse）本轮全为 **0/0** →
  **本轮未注入 -results**（结果级覆盖度**未检验**，不是「质量为 0」）。
- manifest 的 Trust 是**静态审计值**（trust_basis=`static-audit`：query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描使用**条目级 + 查询级**重算的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。

> 原 benchmark 硬护栏（gt_cited/gt_absent/在场未用/串扰/外域/machine_ok/B5/延迟/token）口径未修改；本报告只增加 gov 命名空间字段与分组。
