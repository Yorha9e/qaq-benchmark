# gov-bench-v1 zero-LLM analysis

- generated_at: `2026-12-01T14:37:48Z`
- score_mode 三层：`baseline_credit_fuse`（原 credit fuse，无 Gov 资格门）/ `credit_fuse_gated`（原 credit fuse + Gov 资格门）/ `gov_fuse_v0(λ=…)`（Gov 资格门 + V0 公式）。
- GT: strict document path; no alias family mapping.
- `global_conflict_doc_hit_rate` 是全库口径（终 6 出现任一全局 conflict 文档），**不是本题冲突暴露**；题限定口径见 `question_conflict_exposure`。
- Built-in path-domain crosstalk/out-domain is retained for audit but is not a valid cross-project measure for this path-style corpus; use project_id metrics.

## Overall

| manifest | arm | score_mode | GT | current ref recall | current q-any | stale admission | global conflict hit | question conflict exposure | noise | project-id out-domain | drops |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| machine | baseline | baseline_credit_fuse | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | gated_baseline | credit_fuse_gated | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | lambda_0.0 | gov_fuse_v0(λ=0.0) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | lambda_0.1 | gov_fuse_v0(λ=0.1) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | lambda_0.2 | gov_fuse_v0(λ=0.2) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | lambda_0.4 | gov_fuse_v0(λ=0.4) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| machine | lambda_0.8 | gov_fuse_v0(λ=0.8) | 15/17 | 18/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| reference | baseline | baseline_credit_fuse | 15/17 | 17/33 | 12/17 | 13/17 | 11/17 | 11/17 | 0 | 0/102 | {} |
| reference | gated_baseline | credit_fuse_gated | 15/17 | 17/33 | 12/17 | 12/17 | 12/17 | 11/17 | 1 | 0/102 | {"stale_current_intent": 23} |
| reference | lambda_0.0 | gov_fuse_v0(λ=0.0) | 15/17 | 18/33 | 12/17 | 11/17 | 11/17 | 11/17 | 0 | 0/102 | {"stale_current_intent": 23} |
| reference | lambda_0.1 | gov_fuse_v0(λ=0.1) | 15/17 | 16/33 | 12/17 | 13/17 | 15/17 | 11/17 | 3 | 0/102 | {"stale_current_intent": 23} |
| reference | lambda_0.2 | gov_fuse_v0(λ=0.2) | 15/17 | 15/33 | 12/17 | 13/17 | 15/17 | 11/17 | 5 | 0/102 | {"stale_current_intent": 23} |
| reference | lambda_0.4 | gov_fuse_v0(λ=0.4) | 14/17 | 7/33 | 6/17 | 14/17 | 15/17 | 12/17 | 8 | 0/102 | {"stale_current_intent": 23} |
| reference | lambda_0.8 | gov_fuse_v0(λ=0.8) | 10/17 | 0/33 | 0/17 | 14/17 | 15/17 | 12/17 | 14 | 0/102 | {"stale_current_intent": 23} |

## Current-intent focus

| manifest | arm | GT | current ref recall | stale doc admission | global conflict hit | question conflict exposure |
|---|---|---:|---:|---:|---:|---:|
| machine | baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | gated_baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | lambda_0.0 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | lambda_0.1 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | lambda_0.2 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | lambda_0.4 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| machine | lambda_0.8 | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| reference | baseline | 5/7 | 7/13 | 5/7 | 4/7 | 4/7 |
| reference | gated_baseline | 5/7 | 7/13 | 4/7 | 5/7 | 4/7 |
| reference | lambda_0.0 | 5/7 | 7/13 | 3/7 | 4/7 | 4/7 |
| reference | lambda_0.1 | 5/7 | 7/13 | 4/7 | 7/7 | 4/7 |
| reference | lambda_0.2 | 5/7 | 6/13 | 4/7 | 7/7 | 4/7 |
| reference | lambda_0.4 | 4/7 | 4/13 | 5/7 | 7/7 | 5/7 |
| reference | lambda_0.8 | 0/7 | 0/13 | 5/7 | 7/7 | 5/7 |

## Conflict-intent focus

| manifest | arm | GT | global conflict doc evidence | global conflict flag evidence | question conflict exposure |
|---|---|---:|---:|---:|---:|
| machine | baseline | 2/2 | 3 | 1 | 4 |
| machine | gated_baseline | 2/2 | 3 | 1 | 4 |
| machine | lambda_0.0 | 2/2 | 5 | 4 | 7 |
| machine | lambda_0.1 | 2/2 | 5 | 4 | 7 |
| machine | lambda_0.2 | 2/2 | 5 | 4 | 7 |
| machine | lambda_0.4 | 2/2 | 5 | 4 | 7 |
| machine | lambda_0.8 | 2/2 | 5 | 4 | 7 |
| reference | baseline | 2/2 | 3 | 1 | 4 |
| reference | gated_baseline | 2/2 | 4 | 1 | 5 |
| reference | lambda_0.0 | 2/2 | 5 | 4 | 7 |
| reference | lambda_0.1 | 2/2 | 6 | 3 | 7 |
| reference | lambda_0.2 | 2/2 | 6 | 3 | 7 |
| reference | lambda_0.4 | 2/2 | 6 | 3 | 6 |
| reference | lambda_0.8 | 2/2 | 6 | 3 | 6 |

## Machine vs reference selected-set changes

| arm | same | set changed | order only |
|---|---:|---:|---:|
| baseline | 17 | 0 | 0 |
| gated_baseline | 10 | 7 | 0 |
| lambda_0.0 | 10 | 7 | 0 |
| lambda_0.1 | 2 | 13 | 2 |
| lambda_0.2 | 2 | 15 | 0 |
| lambda_0.4 | 2 | 15 | 0 |
| lambda_0.8 | 2 | 15 | 0 |
