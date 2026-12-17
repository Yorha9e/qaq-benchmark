# GV1 action policy shadow sweep

- generated_at: `2026-12-04T15:57:04.362036Z`
- 范围: 18 题离线 shadow sweep；0 LLM；未改生产 Go/config；未改原始结果。
- 校验: qids **18**，refs 完全一致 **18**，baseline bands 复现 recorded action **18/18**。

## 核心指标

| strategy | exact | A0 | A3 | A4 | routing errors | changed | B1 routing errors | candidate |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| baseline | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | 11 | no |
| answer_070 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | 11 | no |
| answer_080 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | 11 | no |
| clarify_025 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | 11 | no |
| clarify_035 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | 11 | no |
| conflict_relation | 6/18 | 3/7 | 3/5 | 0/6 | 12 | 8 | 12 | no |
| a4_liveness | 7/18 | 5/7 | 0/5 | 2/6 | 11 | 6 | 11 | no |

## 推荐判定

- 规则: candidate iff at least 2 primary criteria improve, no primary criterion regresses (exact/A0/A3/A4 cannot decrease and routing_error_total cannot increase), and guardrails pass。
- recommended: **none**。
- 各策略改善/退化数量:
  - baseline: 改善 **0** `[]`；退化 `[]`；no_regression=True；guardrails=True。
  - answer_070: 改善 **0** `[]`；退化 `[]`；no_regression=True；guardrails=True。
  - answer_080: 改善 **0** `[]`；退化 `[]`；no_regression=True；guardrails=True。
  - clarify_025: 改善 **0** `[]`；退化 `[]`；no_regression=True；guardrails=True。
  - clarify_035: 改善 **0** `[]`；退化 `[]`；no_regression=True；guardrails=True。
  - conflict_relation: 改善 **1** `['A3_correct']`；退化 `['exact_action', 'A0_correct', 'routing_error_total']`；no_regression=False；guardrails=True。
  - a4_liveness: 改善 **1** `['A4_correct']`；退化 `['A0_correct']`；no_regression=False；guardrails=True。

## 护栏（reference baseline 零 LLM，策略不改证据）

- GT: **18/18**；current recall: **12/16**；noise: **2**。
- 真实 crosstalk: **0/18 questions**，**0/108 citations**。
- out-of-domain: **0/108**。
- 全部策略护栏通过: **True**；依据: each strategy's derived evidence_refs were compared with reference baseline refs, then crosstalk/out-domain/GT/current/noise were recomputed and required to equal 0/0, 0/108, 18/18, 12/16, 2。
- raw disclosure: crosstalk_question_rate=`not_applicable_artifact`；evidence_out_of_domain_rate=`not_applicable_artifact`，均不参与 candidate 判定。

## B1 stale warning 分母提醒

派生结果只改 action/reason。B1 stale warning 的 applicable 分母会随 A3/A4 豁免变化，必须同时查看 applicable_denominator、not_applicable、applicable rate 与 all_labeled；不能仅凭 applicable rate 上升解释为覆盖提升。

| strategy | applicable | N/A | applicable rate | all-labeled |
|---|---:|---:|---:|---:|
| baseline | 10/15 | 1 | 66.67% | 10/18 (55.56%) |
| answer_070 | 10/15 | 1 | 66.67% | 10/18 (55.56%) |
| answer_080 | 10/15 | 1 | 66.67% | 10/18 (55.56%) |
| clarify_025 | 10/15 | 1 | 66.67% | 10/18 (55.56%) |
| clarify_035 | 10/15 | 1 | 66.67% | 10/18 (55.56%) |
| conflict_relation | 7/11 | 5 | 63.64% | 7/18 (38.89%) |
| a4_liveness | 8/11 | 5 | 72.73% | 8/18 (44.44%) |

## Changed qids 与路由错误分桶

- baseline: changed=`[]`；routing_errors=`{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- answer_070: changed=`[]`；routing_errors=`{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- answer_080: changed=`[]`；routing_errors=`{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- clarify_025: changed=`[]`；routing_errors=`{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- clarify_035: changed=`[]`；routing_errors=`{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- conflict_relation: changed=`['Q2', 'Q3', 'Q7', 'Q11', 'Q12', 'Q13', 'Q14', 'Q18']`；routing_errors=`{'routing_overanswer': 4, 'routing_overcautious': 4, 'routing_should_ask': 2, 'routing_wrong_grade': 2}`。
- a4_liveness: changed=`['Q4', 'Q5', 'Q6', 'Q12', 'Q13', 'Q14']`；routing_errors=`{'routing_overanswer': 3, 'routing_overcautious': 2, 'routing_should_ask': 3, 'routing_wrong_grade': 3}`。

## 口径

- `conflict_relation` 只取 `relation=='conflict'`；跨文档要求双方选中，自冲突要求同文档至少 2 条 flagged selected candidates；它是相对 analyze_results 的扩展（后者无 self-conflict dual），当前语料行为无差异。
- `a4_liveness` 是 isolated A4 overlay，不是完整 observable policy：base=human_label or state；staleish 只看 base STALE/SUSPECT 或 state CONFLICT；A4 优先于 recorded conflict。
- 五个 bands/recorded-conflict 臂均为单变量阈值实验。
- 派生 JSONL 只覆盖 `action`/`reason`，答案、引用、credit、conflict_flag 等字段原样保留。
- B1 复用现有 `evaluate_b1`；205 题基线仅用于 unlabeled N/A。
