# Beta Gov Fuse V0 λ Scan

- scope: store
- questions: 205
- claims_mode: modeB
- k: 20
- concurrency: 3
- qualification_mode: beta（候选池准入门口径；**所有臂**都在这道门上）
- conflict_scope: **entry**（条目级**硬删对照**：只剔除**参与 conflict 的那一条 entry**（同文档其它 chunk 保留）；不是生产语义）
  → 本臂是**硬删对照**，**不是**生产语义（conflict 被当 drop reason → conflictFlag 可能为 false → A3 被抑制）；
    要复现生产管道口径请显式跑 `-conflict-scope preserve`（冲突保留 → A3 双面卡片）。
- baseline（`baseline_credit_fuse`）= 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**。
  ⚠️ 它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`，admitted 3729）；两者不可混称、不可互相替代。
- 实验点: `norm_sim + λ*(2*trust-1)`（score_mode=`gov_fuse_v0(λ=…)`）；λ=0 是**同族对照点**（纯 norm_sim、同资格门、无先验）。
- 指标定义: 零 LLM；同一检索候选池、同一 context_budget=6；Freshness 不进 Fuse；UNKNOWN/NOT_COVERED 中性（trust_prior=0，FinalScore=BaseSim）。低相关=norm_sim<0.5 且非 GT；高相关低 Trust=baseline GT 缺席但候选含 Trust<0.7 的 GT。score_mode 区分三个层次：baseline_credit_fuse（**beta 准入门**、**无 Gov 资格门**）、credit_fuse_gated（**beta 准入门** + Gov 资格门）、gov_fuse_v0(λ=…)（beta 准入门 + Gov 资格门 + V0 公式）；λ=0 是同族对照点（纯 norm_sim、同资格门、无先验）。baseline_credit_fuse **不是** legacy 归档 baseline（legacy=raw sim>=min_sim）；三个臂都在**同一道 beta 准入门**上，差别只在 Gov 资格门与打分公式。drop_reason 分母：预筛剔除用检索池总量，Fuse 资格门用进入评分的候选数。

| score_mode | λ | GT进终6 | 串扰题率 | 证据外域率 | 高相关低Trust恢复率 | 低相关噪声进入率 | 排序变化(集合/仅顺序) |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline_credit_fuse | — | 0.9085 (149/164) | 0.0651 (11/169) | 0.0119 (12/1010) | null (0/0) | 0.0175 (58/3315) | 0 (0/0) |
| credit_fuse_gated | — | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0205 (68/3315) | 7 (7/0) |
| gov_fuse_v0(λ=0.0) | 0.0 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 (55/43) |
| gov_fuse_v0(λ=0.1) | 0.1 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 70 (30/40) |
| gov_fuse_v0(λ=0.2) | 0.2 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0205 (68/3315) | 30 (12/18) |
| gov_fuse_v0(λ=0.4) | 0.4 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0205 (68/3315) | 72 (43/29) |
| gov_fuse_v0(λ=0.8) | 0.8 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0214 (71/3315) | 108 (81/27) |

## 三个层次的归因（排序变化题数：集合变化 / 仅顺序变化）
- `baseline_credit_fuse` → `credit_fuse_gated`：7 题（集合变化 7 / 仅顺序变化 0）—— **资格门**（含 19 条 unresolved_conflict 剔除）的影响。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：95 题（集合变化 49 / 仅顺序变化 46）—— **公式**（credit fuse → 纯 norm_sim）的影响。
- `baseline_credit_fuse` → `gov_fuse_v0(λ=0.0)`：98 题（集合变化 55 / 仅顺序变化 43）—— 两者合计。

## 资格门 drop_reason 分布（分母各自明确）
- **预筛剔除**（进入候选池前；分母 = 检索池总量 9882）：
  - `deprecated`: 0
  - `anchor_unresolved`: 0
  - `not_qualified`: 1894
  - 预筛剔除合计: 1894
- **Fuse 资格门**（进入评分后；分母 = 进入评分的候选 7988）：
  - gov_fuse_v0(λ=0.0): `map[unresolved_conflict:19]`（drop 19/7988）
  - gov_fuse_v0(λ=0.1): `map[unresolved_conflict:19]`（drop 19/7988）
  - gov_fuse_v0(λ=0.2): `map[unresolved_conflict:19]`（drop 19/7988）
  - gov_fuse_v0(λ=0.4): `map[unresolved_conflict:19]`（drop 19/7988）
  - gov_fuse_v0(λ=0.8): `map[unresolved_conflict:19]`（drop 19/7988）

## 资格门 drop 审计（连坐效应可见）

| drop_reason | 候选实例 | 去重 source_ref | 去重文档 | 受影响题数 | 被丢 GT |
|---|---:|---:|---:|---:|---:|
| `unresolved_conflict` | 19 | 2 | 2 | 10 | 12 |

- `unresolved_conflict`：受影响题号 sup_003, sup_009, sup_010, sup_011, sup_012, sup_013, sup_014, sup_020, sup_021, sup_023
  - 样例 ref：[proj-ember/ember-meeting.txt#~2 proj-ember/ember-plan.md#项目概况~0]
- 「被丢 GT」是**证据实例**数；题级指标按**题**计——同族替代引用（family 映射）
  可让该题仍命中 GT → 两者不必相等，差距不是矛盾。
## 中性审计（未治理覆盖组：liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）

| score_mode | 未治理覆盖候选 | 非零先验 | 非零先验率 | 未治理覆盖均分 | 治理覆盖均分 | 得分差 |
|---|---:|---:|---:|---:|---:|---:|
| credit_fuse_gated | 0 | 0 | null (0/0) | null | 0.5388 | null |
| gov_fuse_v0(λ=0.0) | 0 | 0 | null (0/0) | null | 0.5388 | null |
| gov_fuse_v0(λ=0.1) | 0 | 0 | null (0/0) | null | 0.6193 | null |
| gov_fuse_v0(λ=0.2) | 0 | 0 | null (0/0) | null | 0.6997 | null |
| gov_fuse_v0(λ=0.4) | 0 | 0 | null (0/0) | null | 0.8606 | null |
| gov_fuse_v0(λ=0.8) | 0 | 0 | null (0/0) | null | 1.1824 | null |

- `baseline_credit_fuse` 不带 Gov 资格门（只有 beta 准入门），无门级中性审计 → 该行不出现。
- 非零先验率期望为 0：未治理覆盖的证据按契约 §7 中性（不加分也不减分）；正负偏置都计入。

## 效应集中度 / 未覆盖分支（哪些结论有样本、哪些没测）

- **conflict drop 效应集中度**：候选实例 19（去重 ref 2 / 去重文档 2）→ 影响 10 题；其中 **GT 被丢 12 条**（引用命中率因此下降）。
  - 受影响题号：sup_003, sup_009, sup_010, sup_011, sup_012, sup_013, sup_014, sup_020, sup_021, sup_023
- **冲突证据基**：进入评分的候选里，处于 conflict 关系的候选 19 条（涉及去重文档 2 篇）；冲突效应的全部结论只建立在这条证据上——样本极小，结论不得外推。
- **anchor 分量零方差**：候选 7988/7988 的 anchor_state=`resolved` → Trust.anchor 恒为 1.000（取值分布 map[1.000:7988]）→ **本轮未检验 anchor 差异**（anchor 对先验无区分力，不是「anchor 无用」）。
- liveness 分支 `STALE`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- liveness 分支 `SUSPECT`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- liveness 分支 `UNKNOWN`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- Freshness：全部候选 `NOT_COVERED` → **本轮不测 Freshness**（store 语料无 Git 时间线）。
- 中性审计：未治理覆盖组 **N=0**（空集，**未检验**）——本轮候选全部落在「已治理覆盖」组。
- 高相关低 Trust 恢复率：分母 **0** → **指标无适用样本**（本轮没有「baseline 缺席但候选含低 Trust GT」的题）。
## λ 结论口径（排序 churn ≠ 聚合指标增量）

- **排序 churn**：λ 各点与 λ=0 的排序差异最大 108 题（集合变化/仅顺序变化见上表）——排序层面确实动了。
- **聚合指标无分辨率**：各 λ 点的 GT 进终 6（148/164）、串扰题率（13/169）、证据外域率（14/1010）**完全一致**。
- 结论：**在本语料 / 本指标集上无可测增量（≠无作用）**——「测不出」只说明当前样本与指标没有分辨力，
  不能推出 Trust 先验无用；也不能由排序 churn 推出行为变好。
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
