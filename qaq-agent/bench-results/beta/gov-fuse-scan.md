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
