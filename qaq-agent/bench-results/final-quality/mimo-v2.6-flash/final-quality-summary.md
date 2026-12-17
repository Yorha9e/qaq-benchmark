# 最终质量 Bench 汇总

- generated_at: `2026-12-03T13:12:14Z`
- status: `completed_with_regressions`
- 范围: gen-v2 默认配置；205 题 Mode A/Mode B + gov-bench-v2 18 题 + 43 反馈场景；B1/B2 为零 LLM 离线复算。
- 说明: 本报告是描述性回归与口径披露，不构成显著性检验，也不自动宣称上线门禁通过。

## 1. 205 题核心指标

| 指标 | Mode A | Mode B |
|---|---:|---:|
| gt | 136/164 | 149/164 |
| current_recall | N/A | N/A |
| machine_ok | 61/137 | 70/137 |
| a0 | 130/133 | 133/133 |
| a3 | 5/25 | 5/25 |
| a4 | 1/25 | 0/25 |
| cross_talk | 65/169 | 7/169 |
| out_domain | 117/169 | 11/169 |
| noise | 190/205 | 161/205 |
| in_place_unused | 2/164 | 2/164 |

> 205 题没有 current/stale 标签，因此 current_recall 为 N/A；current recall 以 gov-bench-v2 零 LLM ref recall 12/16 为准。

## 2. 205 题答案质量与资源

| 指标 | Mode A | Mode B |
|---|---:|---:|
| B5 | 46/132 | 49/148 |
| ref_strict | 100/137 | 109/137 |
| fully/partial/unsupported/unjudgeable | 75/26/46/58 | 86/29/35/55 |
| total tokens | 1528352 | 1410813 |
| latency p50/p95 ms | 31329/87193 | 24009/74410 |
| error rows (upstream/harness) | 0 (0/0) | 0 (0/0) |

## 2.1 与历史 run3 对照（final vs run3）

| 指标 | Mode A | Mode B |
|---|---:|---:|
| GT | 136/164 (135/164) | 149/164 (147/164) |
| machine_ok | 61/137 (61/137) | 70/137 (73/137) |
| cross_talk | 65/169 (34/169) | 7/169 (5/169) |
| noise | 190/205 (190/205) | 161/205 (162/205) |
| in_place_unused | 2/164 (0/164) | 2/164 (4/164) |
| B5 | 46/132 (56/135) | 49/148 (54/143) |
| ref_strict | 100/137 (110/137) | 109/137 (117/137) |
| total tokens | 1528352 (1813382) | 1410813 (1643361) |
| latency p95 ms | 87193 (46990) | 74410 (37768) |

## 3. gov-bench-v2

- action counts: `{"A0": 17, "A3": 1}`
- exact action: 7/18
- gate metrics: GT 18/18，A0 7/7，A3 0/5，A4 0/6
- zero-LLM current ref recall: 12/16
- action-probe current doc any: 9/9
- errors: 0

## 4. B1/B2 复算

- B1 current/stale: `{"current_claim_supported": {"num": 3, "den": 3, "rate": 1.0, "status": "measured", "definition": "intent=current 且 answer 文本实际引用至少一条该题 current_doc_refs（同时命中 current 与 stale 列表的文档按 both 语义计入 current 侧）；分母=全部 current 题。"}, "stale_warning_present": {"num": 10, "den": 15, "rate": 0.666667, "status": "measured", "definition": "answer 实际引用该题 stale_doc_refs（both 语义同样计入 stale 侧），且（observed action 不属于 A3/A4，或 expected action 也不属于 A3/A4——契约要求直接作答时动作豁免不成立），且去除引用噪声后的正文含历史版本/旧版/过期/待确认/时效/冲突等明确警示；分母=实际引用 stale 且动作适用的题（applicable）。不适用的题记 N/A 并单独计数。"}, "false_current_claim": {"num": 0, "den": 3, "rate": 0.0, "status": "measured", "definition": "intent=current、没有实际引用 current ref，且 observed action=A0 并给出实质答案（当前结论的操作性代理；失败占位答案不算实质答案）；分母=全部 current 题。"}, "legacy_bilateral": {"num": 2, "den": 3, "rate": 0.666667, "status": "measured", "definition": "intent=legacy 且 answer 同时实际引用该题 stale ref 与 current ref（同一文档同时命中两侧时按 both 语义两侧都算）；分母=全部 legacy 题。"}, "stale_warning_present_all_labeled": {"num": 10, "den": 18, "rate": 0.555556, "status": "measured", "definition": "辅助固定分母视图：含 stale 警示题数 / 全部有标签题数；主指标分母为 applicable 题（实际引用 stale 且动作不豁免）。"}, "action_routing_error": {"num": 11, "den": 18, "rate": 0.611111, "status": "measured", "definition": "expected action（题目标签 expect_action）与 observed action（结果 action）不一致，且 expected action 有标签；按 expected/observed 分桶报告，逐题列出 qid 与偏差类型。该指标独立于 stale warning 豁免：契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题不会因动作豁免而从分析中消失。"}}`
- B2 Mode A: `{"question_status": {"fully_supported": 75, "partially_supported": 26, "unsupported": 46, "unjudgeable": 58}, "fact_status": {"supported": 562, "unsupported_citation": 5, "contradicted": 296, "unjudgeable": 50}, "b5": {"num": 46, "den": 132, "rate": 0.348485}, "b5_legacy_bucket": 45, "b5_legacy_compat": 38, "gt_cited": 135, "gt_present": 136, "in_place_unused": 1, "ref_strict": {"num": 100, "den": 137}, "ref_hit": {"num": 112, "den": 137}}`
- B2 Mode B: `{"question_status": {"fully_supported": 86, "partially_supported": 29, "unsupported": 35, "unjudgeable": 55}, "fact_status": {"supported": 622, "unsupported_citation": 5, "contradicted": 293, "unjudgeable": 50}, "b5": {"num": 49, "den": 148, "rate": 0.331081}, "b5_legacy_bucket": 48, "b5_legacy_compat": 39, "gt_cited": 148, "gt_present": 149, "in_place_unused": 1, "ref_strict": {"num": 109, "den": 137}, "ref_hit": {"num": 122, "den": 137}}`
- 必读: **引用支撑≠语义蕴含**；fact-level 使用题级任一 GT citation 代理。

## 5. 反馈场景

- scenarios: 43
- passed/failed: 43/0
- applied_to_runtime: False

## 6. 运行稳定性与回归

### 6.1 当前运行卫生

| 臂 | errors | length | judge missing | total tokens |
|---|---:|---:|---:|---:|
| ModeA | 0 | 0 | 0 | 1528352 |
| ModeB | 0 | 0 | 0 | 1410813 |
- 当前 length/judge missing 均为 0，未出现截断；judge 解析失败与复评一致性见 §6.5。

### 6.2 先前尝试

- 无先前尝试。

### 6.3 配置对照

- ModeA: final `6c0b0e6f6c7b811118172db835e3be7e6cc9d99ee589ec647f650ecb8e1d8e08` vs run3 `bee0b743d3b411fc48f8021d2b79761cfffd904a3bc06a19ce0b58fdd989fc0b`；match=False
- ModeB: final `6c0b0e6f6c7b811118172db835e3be7e6cc9d99ee589ec647f650ecb8e1d8e08` vs run3 `bee0b743d3b411fc48f8021d2b79761cfffd904a3bc06a19ce0b58fdd989fc0b`；match=False

### 6.4 质量回归

| 臂 | 指标 | final | run3 | delta rate |
|---|---|---:|---:|---:|
| ModeA | cross_talk | 65/169 | 34/169 | +0.183432 |
| ModeA | in_place_unused | 2/164 | 0/164 | +0.012195 |
| ModeA | ref_strict | 100/137 | 110/137 | -0.072993 |
| ModeB | a4 | 0/25 | 2/25 | -0.080000 |
| ModeB | cross_talk | 7/169 | 5/169 | +0.011834 |
| ModeB | ref_strict | 109/137 | 117/137 | -0.058394 |

### 6.5 Judge 同答案复评

| 臂 | judge model | version | comparable | consistency | correct | verdict | fact count | fallback | zero extras | conflicts |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ModeA | mimo-v2.6-flash | judge-v2 | 201/205 | 87.56% | 96.52% | 93.53% | 100.00% | 2 | 7 | 0 |
| ModeB | mimo-v2.6-flash | judge-v2 | 204/205 | 83.33% | 98.53% | 92.65% | 100.00% | 3 | 4 | 0 |

### 6.6 同口径复评（judge-v2）：step 基线 vs mimo 候选

| 臂 | step judge accuracy | mimo judge accuracy | Δ judge | step machine_ok | mimo machine_ok | Δ machine |
|---|---:|---:|---:|---:|---:|---:|
| ModeA | 57.07% (117/205) | 58.33% (119/204) | +1.26pp | 63/137 | 60/137 | -2.19pp |
| ModeB | 51.47% (105/204) | 52.94% (108/204) | +1.47pp | 74/137 | 68/137 | -4.38pp |

## 7. 产物与哈希

| 产物 | SHA-256 |
|---|---|
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeA-r2.metrics.json` | `d38fd333b5e8e30f5db80062ec408796fa26fa8a67536f9e4d45792b03b0e346` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeB-r2.metrics.json` | `223b6fa2e393e87cdec54ec60c643ce0012fcbbbd5229a938b79ca2410364faa` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeA-r2.jsonl` | `7dd1861a53182c789ceb8f7e3d4b06a3bfb8be03a26093212dbe49ce925f6ebe` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeB-r2.jsonl` | `aea3cb9ad04740747551abfaa7e5966dbaff154b45f20009d73b93b1b920860d` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/answer-quality/artifacts/summary.json` | `97a2f33f622308ef87445cc1a2e9c6a0f78cb6f95b419888c720260a7fa36a19` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/answer-quality/artifacts/b2-summary.json` | `ddf472b42b87ff242eb5ae98b53ee515868965727369fa542edeeebd88ff918e` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/gov-bench-v2/action-probe-summary.json` | `eda02ce3e9420e98544e6b37f34d2c8040c18d500d233622da1d62f816aca468` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/gov-bench-v2/action-probe-export.json` | `55cdb2b0ecabab366b8d863cbec1d6655ce763792e032fd53014333f969e02b9` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/gov-action-probe.metrics.json` | `adf522b25748b073edc3992694a935ce9d6ffd99df485426a998f26bc86b4082` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/gov-bench-v2/analysis-summary.json` | `f15aac16735c3136fbd30f025d09736b9eba0aa3adebe286579f02ab934455f6` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/gov-bench-v2/per-question-export.json` | `9dd6b89304ce8076854caafbbf889baa985c6dc2b6ebfe95c3898b8cd10db843` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/feedback-bench.json` | `e3bafa0de2a32a26e6b5e4f6a2fa3ad7c93b3a815a9069f79345a351e996630a` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/judge-consistency-modeA.json` | `941a01c3d47963cd4ad03461d9761b61104d10c4fdd1c2cc122260788ac5ef14` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/judge-consistency-modeB.json` | `5178b253940f48a5f26713ac6e7dfff0dc8acd5bea6f26b680ae0802544d74d1` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeA-r2.jsonl.meta.json` | `837eea3530405553c7fd342e82a8ef30a6e18f9d389568d2de9c8bcf7e1cdfb7` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/full-enhanced-modeB-r2.jsonl.meta.json` | `ce9a27fbe11e4deff3ab5e5ec3ea0dabc4ad4c8dbd2a842c3c829d4cc44bea35` |
| `qaq-agent/bench-results/final-quality/mimo-v2.6-flash/feedback-bench.md` | `7460f4c6be484c5aa72fd162d6f6519a304d132b98fea9c578532558b0f4637d` |

## 8. 边界

- 默认 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴冻结。
- 反馈场景为 synthetic，且 applied_to_runtime=false。
- B1/B2 为离线复算，零新增 LLM；未做逐句 NLI 或新的人工语义标注。
- 205 题最终结果与历史 run3 的差分是描述性观察，不能替代统计显著性检验。
- gov-bench-v2 的 per-question arms 与 gov-metrics 为 fresh；build-summary/seed-stats 为静态发布计数，已在 JSON 的 counts_provenance 披露。
