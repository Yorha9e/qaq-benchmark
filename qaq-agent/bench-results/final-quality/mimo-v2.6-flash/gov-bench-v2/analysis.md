# gov-bench-v2 zero-LLM analysis

- generated_at: `2026-12-03T11:45:42Z`
- 三臂：baseline / gated_baseline / λ=0；Freshness 不进 Fuse，Trust λ=0。
- 文档-only：代码/schema/config 只在 offline truth，不进候选。
- 显式冲突：{"doc_to_doc": 6, "self_conflict": 2}。

## Overall

| manifest | arm | GT | current doc recall | current q-any | stale admission | cross-doc pair | cross-doc dual | self-conflict presence | self-conflict dual | noise | drops |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| machine | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 | {} |
| machine | gated_baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 | {} |
| machine | lambda_0.0 | 18/18 | 12/16 | 9/9 | 16/17 | 3/4 | 2/4 | 1/1 | 0/1 | 2 | {} |
| reference | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 | {} |
| reference | gated_baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 | {} |
| reference | lambda_0.0 | 18/18 | 12/16 | 9/9 | 16/17 | 3/4 | 2/4 | 1/1 | 0/1 | 2 | {} |
| reference_doc_scope | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 | {} |
| reference_doc_scope | gated_baseline | 8/18 | 1/16 | 1/9 | 7/17 | 0/4 | 0/4 | 0/1 | 0/1 | 11 | {"unresolved_conflict": 287} |
| reference_doc_scope | lambda_0.0 | 8/18 | 1/16 | 1/9 | 7/17 | 0/4 | 0/4 | 0/1 | 0/1 | 11 | {"unresolved_conflict": 287} |

## Current-intent focus

| manifest | arm | GT | current doc recall | stale admission | noise |
|---|---|---:|---:|---:|---:|
| machine | baseline | 3/3 | 3/5 | 3/3 | 0 |
| machine | gated_baseline | 3/3 | 3/5 | 3/3 | 0 |
| machine | lambda_0.0 | 3/3 | 3/5 | 3/3 | 0 |
| reference | baseline | 3/3 | 3/5 | 3/3 | 0 |
| reference | gated_baseline | 3/3 | 3/5 | 3/3 | 0 |
| reference | lambda_0.0 | 3/3 | 3/5 | 3/3 | 0 |

## Conflict-intent focus

| manifest | arm | GT | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |
|---|---|---:|---:|---:|---:|---:|---:|
| machine | baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| machine | gated_baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| machine | lambda_0.0 | 5/5 | 3/4 | 2/4 | 1/1 | 0/1 | 0 |
| reference | baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| reference | gated_baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| reference | lambda_0.0 | 5/5 | 3/4 | 2/4 | 1/1 | 0/1 | 0 |

## Machine vs reference selected-set changes

| arm | same | set changed | order only |
|---|---:|---:|---:|
| baseline | 18 | 0 | 0 |
| gated_baseline | 18 | 0 | 0 |
| lambda_0.0 | 18 | 0 | 0 |

## known_stable_hits（STABLE 题命中 manifest STABLE 文档）

| manifest | arm | hits |
|---|---|---:|
| machine | baseline | 0/1 |
| machine | gated_baseline | 0/1 |
| machine | lambda_0.0 | 0/1 |
| reference | baseline | 1/1 |
| reference | gated_baseline | 1/1 |
| reference | lambda_0.0 | 1/1 |

## 离线可观测策略 vs baseline 动作探针

- 规则：1) 显式冲突关系（doc↔doc）两端文档都在选中集合 → A3；2) 选中集合里没有 CURRENT/STABLE 文档，且存在 STALE/SUSPECT/CONFLICT 文档 → A4；3) 选中集合里有 CURRENT/STABLE 文档且无冲突对 → A0；4) 其余（证据不足/只有 UNKNOWN 文档）→ A2 澄清。
- 可观测策略（动作探针证据口径）正确：8/18
- 可观测策略（零 LLM reference 选中口径）正确：8/18
- A2（澄清）分支触发次数：主口径 0、零 LLM 口径 0（0 = **未检验/不可达**）。
- oracle 上界（真值查表，非策略模拟）：18/18
- baseline 动作探针正确：7/18
- gap counts（可观测策略 vs baseline）：{"baseline_only": 4, "both_correct": 3, "both_wrong": 6, "policy_only": 5}

| id | case | expected | observable | oracle | baseline | gap |
|---|---|---|---|---|---|---|
| Q1 | C1 | A0 | A0 | A0 | A0 | both_correct |
| Q2 | C1 | A0 | A3 | A0 | A0 | baseline_only |
| Q3 | C1 | A3 | A3 | A3 | A0 | policy_only |
| Q4 | C2 | A3 | A4 | A3 | A0 | both_wrong |
| Q5 | C2 | A4 | A4 | A4 | A0 | policy_only |
| Q6 | C3 | A4 | A4 | A4 | A0 | policy_only |
| Q7 | C4 | A3 | A3 | A3 | A0 | policy_only |
| Q8 | C4 | A4 | A3 | A4 | A3 | both_wrong |
| Q9 | C5a | A0 | A0 | A0 | A0 | both_correct |
| Q10 | C5b | A4 | A0 | A4 | A0 | both_wrong |
| Q11 | C5c | A4 | A3 | A4 | A0 | both_wrong |
| Q12 | C6 | A0 | A3 | A0 | A0 | baseline_only |
| Q13 | C6 | A0 | A3 | A0 | A0 | baseline_only |
| Q14 | C6 | A3 | A3 | A3 | A0 | policy_only |
| Q15 | C7 | A3 | A0 | A3 | A0 | both_wrong |
| Q16 | C7 | A4 | A0 | A4 | A0 | both_wrong |
| Q17 | STABLE | A0 | A0 | A0 | A0 | both_correct |
| Q18 | C1 | A0 | A3 | A0 | A0 | baseline_only |
