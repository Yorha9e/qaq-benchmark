# Beta Gov Benchmark Extension

- schema_version: gov-v2
- scope: local_git
- documents: 14057

## 覆盖类（n/N）

| metric | n/N | rate |
|---|---:|---:|
| Timeline 项目覆盖率 | 2/2 | 1.0000 |
| anchor_commit 绑定率 | 5334/14057 | 0.3795 |
| Trust 可计算率 | 14057/14057 | 1.0000 |
| Freshness 可计算率 | 5334/14057 | 0.3795 |
| Liveness 已检查率 | 5334/14057 | 0.3795 |
| NOT_COVERED 占比 | 8723/14057 | 0.6205 |
| UNKNOWN 占比 | 5334/14057 | 0.3795 |
| 结果 gov 块覆盖率 | 15/15 | 1.0000 |
| 逐证据 Trust 覆盖率 | 61/64 | 0.9531 |
| 逐证据 Freshness 覆盖率 | 0/64 | 0.0000 |
| 逐证据 Liveness 覆盖率 | 0/64 | 0.0000 |
| 逐证据 Fuse 覆盖率 | 0/64 | 0.0000 |

## 人工标签质量类（n/N）

| known-stable 命中 | 0/5 | 0.0000 |
| known-stale 命中 | 0/7 | 0.0000 |
| STABLE 误标率 | 0/5 | 0.0000 |
| STALE 漏判率 | 7/7 | 1.0000 |
| SUSPECT 精确率 | 0/0 | null |

## 状态分布
- NOT_COVERED: 8723
- UNKNOWN: 5334
- CURRENT: 0
- STABLE: 0
- SUSPECT: 0
- STALE: 0
- CONFLICT: 0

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

- scope: local_git
- questions: 205
- claims_mode: modeB
- k: 20
- concurrency: 3
- qualification_mode: beta（候选池资格门口径）
- baseline: 原 `0.6*norm_sim + 0.4*credit`（score_mode=`baseline_credit_fuse`）。
- 实验点: `norm_sim + λ*(2*trust-1)`（score_mode=`gov_fuse_v0(λ=…)`）；λ=0 是**同族对照点**（纯 norm_sim、同资格门、无先验）。
- 指标定义: 零 LLM；同一检索候选池、同一 context_budget=6；Freshness 不进 Fuse；UNKNOWN/NOT_COVERED 中性（trust_prior=0，FinalScore=BaseSim）。低相关=norm_sim<0.5 且非 GT；高相关低 Trust=baseline GT 缺席但候选含 Trust<0.7 的 GT。score_mode 区分三个层次：baseline_credit_fuse（原公式、无门）、credit_fuse_gated（原公式 + 新资格门）、gov_fuse_v0(λ=…)（新门 + V0 公式）；λ=0 是同族对照点（纯 norm_sim、同资格门、无先验）。drop_reason 分母：预筛剔除用检索池总量，Fuse 资格门用进入评分的候选数。

| score_mode | λ | GT进终6 | 串扰题率 | 证据外域率 | 高相关低Trust恢复率 | 低相关噪声进入率 | 排序变化题数 |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline_credit_fuse | — | 0.9085 (149/164) | 0.0651 (11/169) | 0.0119 (12/1010) | null (0/0) | 0.0175 (58/3315) | 0 |
| credit_fuse_gated | — | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0205 (68/3315) | 7 |
| gov_fuse_v0(λ=0.0) | 0.0 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| gov_fuse_v0(λ=0.1) | 0.1 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| gov_fuse_v0(λ=0.2) | 0.2 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| gov_fuse_v0(λ=0.4) | 0.4 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |
| gov_fuse_v0(λ=0.8) | 0.8 | 0.9024 (148/164) | 0.0769 (13/169) | 0.0139 (14/1010) | null (0/0) | 0.0202 (67/3315) | 98 |

## 三个层次的归因（排序变化题数）
- `baseline_credit_fuse` → `credit_fuse_gated`：7 题 —— **资格门**（含 19 条 unresolved_conflict 剔除）的影响。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：95 题 —— **公式**（credit fuse → 纯 norm_sim）的影响。
- `baseline_credit_fuse` → `gov_fuse_v0(λ=0.0)`：98 题 —— 两者合计。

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

## 中性审计（未治理覆盖组：liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）

| score_mode | 未治理覆盖候选 | 非零先验 | 非零先验率 | 未治理覆盖均分 | 治理覆盖均分 | 得分差 |
|---|---:|---:|---:|---:|---:|---:|
| credit_fuse_gated | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |
| gov_fuse_v0(λ=0.0) | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |
| gov_fuse_v0(λ=0.1) | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |
| gov_fuse_v0(λ=0.2) | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |
| gov_fuse_v0(λ=0.4) | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |
| gov_fuse_v0(λ=0.8) | 7988 | 0 | 0.0000 (0/7988) | 0.5388 | null | null |

- `baseline_credit_fuse` 不带资格门（生产旧口径），无门级中性审计 → 该行不出现。
- 非零先验率期望为 0：未治理覆盖的证据按契约 §7 中性（不加分也不减分）；正负偏置都计入。

## 已知边界
- 本结果为 local_git/本地语料离线探针，不是企业试点结论。
- covered/not_covered 得分差只在对应候选存在时报告；无覆盖组为 null，不伪装 0。
- Freshness 不进入 Fuse；UNKNOWN/NOT_COVERED 的 trust_prior=0 且不自动否决（FinalScore=BaseSim）。
- `baseline_credit_fuse`（原公式无门）、`credit_fuse_gated`（原公式+新门）、`gov_fuse_v0(λ=0)`（新门+纯相似度）三者互不等价，见上面归因。


> 原 benchmark 硬护栏（gt_cited/gt_absent/在场未用/串扰/外域/machine_ok/B5/延迟/token）口径未修改；本报告只增加 gov 命名空间字段与分组。
