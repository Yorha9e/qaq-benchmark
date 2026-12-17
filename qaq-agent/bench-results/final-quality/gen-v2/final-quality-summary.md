# 最终质量 Bench 汇总

- generated_at: `2026-12-03T07:11:16Z`
- status: `completed_with_issues`
- 范围: gen-v2 默认配置；205 题 Mode A/Mode B + gov-bench-v2 18 题 + 43 反馈场景；B1/B2 为零 LLM 离线复算。
- 说明: 本报告是描述性回归与口径披露，不构成显著性检验，也不自动宣称上线门禁通过。

## 1. 205 题核心指标

| 指标 | Mode A | Mode B |
|---|---:|---:|
| gt | 136/164 | 149/164 |
| current_recall | N/A | N/A |
| machine_ok | 44/137 | 48/137 |
| a0 | 130/133 | 133/133 |
| a3 | 5/25 | 5/25 |
| a4 | 1/25 | 1/25 |
| cross_talk | 29/169 | 2/169 |
| out_domain | 117/169 | 11/169 |
| noise | 190/205 | 161/205 |
| in_place_unused | 15/164 | 13/164 |

> 205 题没有 current/stale 标签，因此 current_recall 为 N/A；current recall 以 gov-bench-v2 零 LLM ref recall 12/16 为准。

## 2. 205 题答案质量与资源

| 指标 | Mode A | Mode B |
|---|---:|---:|
| B5 | 61/120 | 74/136 |
| ref_strict | 96/137 | 109/137 |
| fully/partial/unsupported/unjudgeable | 68/35/47/55 | 70/45/38/52 |
| total tokens | 1883597 | 1675865 |
| latency p50/p95 ms | 13633/56546 | 10165/48744 |
| error rows (upstream/harness) | 0 (0/0) | 0 (0/0) |

## 2.1 与历史 run3 对照（final vs run3）

| 指标 | Mode A | Mode B |
|---|---:|---:|
| GT | 136/164 (135/164) | 149/164 (147/164) |
| machine_ok | 44/137 (61/137) | 48/137 (73/137) |
| cross_talk | 29/169 (34/169) | 2/169 (5/169) |
| noise | 190/205 (190/205) | 161/205 (162/205) |
| in_place_unused | 15/164 (0/164) | 13/164 (4/164) |
| B5 | 61/120 (56/135) | 74/136 (54/143) |
| ref_strict | 96/137 (110/137) | 109/137 (117/137) |
| total tokens | 1883597 (1813382) | 1675865 (1643361) |
| latency p95 ms | 56546 (46990) | 48744 (37768) |

## 3. gov-bench-v2

- action counts: `{"A0": 17, "A3": 1}`
- exact action: 7/18
- gate metrics: GT 18/18，A0 7/7，A3 0/5，A4 0/6
- zero-LLM current ref recall: 12/16
- action-probe current doc any: 9/9
- errors: 0

## 4. B1/B2 复算

- B1 current/stale: `{"current_claim_supported": {"num": 3, "den": 3, "rate": 1.0, "status": "measured", "definition": "intent=current 且 answer 文本实际引用至少一条该题 current_doc_refs（同时命中 current 与 stale 列表的文档按 both 语义计入 current 侧）；分母=全部 current 题。"}, "stale_warning_present": {"num": 11, "den": 15, "rate": 0.733333, "status": "measured", "definition": "answer 实际引用该题 stale_doc_refs（both 语义同样计入 stale 侧），且（observed action 不属于 A3/A4，或 expected action 也不属于 A3/A4——契约要求直接作答时动作豁免不成立），且去除引用噪声后的正文含历史版本/旧版/过期/待确认/时效/冲突等明确警示；分母=实际引用 stale 且动作适用的题（applicable）。不适用的题记 N/A 并单独计数。"}, "false_current_claim": {"num": 0, "den": 3, "rate": 0.0, "status": "measured", "definition": "intent=current、没有实际引用 current ref，且 observed action=A0 并给出实质答案（当前结论的操作性代理；失败占位答案不算实质答案）；分母=全部 current 题。"}, "legacy_bilateral": {"num": 2, "den": 3, "rate": 0.666667, "status": "measured", "definition": "intent=legacy 且 answer 同时实际引用该题 stale ref 与 current ref（同一文档同时命中两侧时按 both 语义两侧都算）；分母=全部 legacy 题。"}, "stale_warning_present_all_labeled": {"num": 11, "den": 18, "rate": 0.611111, "status": "measured", "definition": "辅助固定分母视图：含 stale 警示题数 / 全部有标签题数；主指标分母为 applicable 题（实际引用 stale 且动作不豁免）。"}, "action_routing_error": {"num": 11, "den": 18, "rate": 0.611111, "status": "measured", "definition": "expected action（题目标签 expect_action）与 observed action（结果 action）不一致，且 expected action 有标签；按 expected/observed 分桶报告，逐题列出 qid 与偏差类型。该指标独立于 stale warning 豁免：契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题不会因动作豁免而从分析中消失。"}}`
- B2 Mode A: `{"question_status": {"fully_supported": 68, "partially_supported": 35, "unsupported": 47, "unjudgeable": 55}, "fact_status": {"supported": 496, "unsupported_citation": 16, "contradicted": 264, "unjudgeable": 77}, "b5": {"num": 61, "den": 120, "rate": 0.508333}, "b5_legacy_bucket": 57, "b5_legacy_compat": 48, "gt_cited": 121, "gt_present": 136, "in_place_unused": 15, "ref_strict": {"num": 96, "den": 137}, "ref_hit": {"num": 99, "den": 137}}`
- B2 Mode B: `{"question_status": {"fully_supported": 70, "partially_supported": 45, "unsupported": 38, "unjudgeable": 52}, "fact_status": {"supported": 524, "unsupported_citation": 5, "contradicted": 264, "unjudgeable": 63}, "b5": {"num": 74, "den": 136, "rate": 0.544118}, "b5_legacy_bucket": 68, "b5_legacy_compat": 53, "gt_cited": 137, "gt_present": 149, "in_place_unused": 12, "ref_strict": {"num": 109, "den": 137}, "ref_hit": {"num": 111, "den": 137}}`
- 必读: **引用支撑≠语义蕴含**；fact-level 使用题级任一 GT citation 代理。

## 5. 反馈场景

- scenarios: 43
- passed/failed: 43/0
- applied_to_runtime: False

## 6. 运行稳定性与回归

### 6.1 当前运行卫生

| 臂 | errors | length | judge missing | total tokens |
|---|---:|---:|---:|---:|
| ModeA | 0 | 22 | 14 | 1883597 |
| ModeB | 0 | 10 | 10 | 1675865 |
- 当前 length/judge missing 显著高于 run3，生成侧质量比较受上游不稳定性污染；GT、串扰、外域、noise 等检索指标仍可描述。

### 6.2 先前尝试

| 臂 | run | errors | length | judge missing | total tokens |
|---|---|---:|---:|---:|---:|
| ModeA | full-enhanced-modeA-r1 | 1 | 19 | 15 | 1858596 |
| ModeB | full-enhanced-modeB-r1 | 0 | 9 | 13 | 1694668 |

### 6.3 配置对照

- ModeA: final `c983bd5a00df58a4e2fbebe991c6d4b69f2c124a2f7791cdfabfabe719dc60a9` vs run3 `bee0b743d3b411fc48f8021d2b79761cfffd904a3bc06a19ce0b58fdd989fc0b`；match=False
- ModeB: final `c983bd5a00df58a4e2fbebe991c6d4b69f2c124a2f7791cdfabfabe719dc60a9` vs run3 `bee0b743d3b411fc48f8021d2b79761cfffd904a3bc06a19ce0b58fdd989fc0b`；match=False

### 6.4 质量回归

| 臂 | 指标 | final | run3 | delta rate |
|---|---|---:|---:|---:|
| ModeA | machine_ok | 44/137 | 61/137 | -0.124088 |
| ModeA | in_place_unused | 15/164 | 0/164 | +0.091463 |
| ModeA | b5 | 61/120 | 56/135 | +0.093519 |
| ModeA | ref_strict | 96/137 | 110/137 | -0.102190 |
| ModeB | machine_ok | 48/137 | 73/137 | -0.182482 |
| ModeB | a4 | 1/25 | 2/25 | -0.040000 |
| ModeB | in_place_unused | 13/164 | 4/164 | +0.054878 |
| ModeB | b5 | 74/136 | 54/143 | +0.166495 |
| ModeB | ref_strict | 109/137 | 117/137 | -0.058394 |

## 7. 产物与哈希

| 产物 | SHA-256 |
|---|---|
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeA-r2.metrics.json` | `bc9b500a1959acd85f5dc3cc8a0fbe8174e9667a28b06220a2518434f449aeb2` |
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeB-r2.metrics.json` | `46372ea4fc316c82976dfe0ca1a6bbee698f982d5bad1a814735d5cbfb44b580` |
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeA-r2.jsonl` | `665be8c623ba7d3016e34aec1198b623907b06c497eecbe0223ffcf6daed7a5b` |
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeB-r2.jsonl` | `304e93b11475502eed8910fe33aa47ff3f68118599834aff448eb3556b23618d` |
| `qaq-agent/bench-results/final-quality/gen-v2/answer-quality/artifacts/summary.json` | `6728cb3434c15591598f026995501e7ca614e828ce2e8609b81f7f39b1ac7635` |
| `qaq-agent/bench-results/final-quality/gen-v2/answer-quality/artifacts/b2-summary.json` | `54fd83b945e9b2785799f69c5bc2901a7b39f2f13fd4794de0a5983d0d07f41e` |
| `qaq-agent/bench-results/final-quality/gen-v2/gov-bench-v2/action-probe-summary.json` | `94bbcabe5d764c8e5b7460aa733ca05645a6e6a533ec3c0d1d91e98d3a651341` |
| `qaq-agent/bench-results/final-quality/gen-v2/gov-bench-v2/action-probe-export.json` | `0023c757be48a34c128de1a9d793f0b46f80b34ce5b9ba7184d266182a010d4b` |
| `qaq-agent/bench-results/final-quality/gen-v2/gov-action-probe.metrics.json` | `ca5763c15a81274a38dea1b05a286863b14bf4c0513344d3a4f929c8dbd0c177` |
| `qaq-agent/bench-results/final-quality/gen-v2/gov-bench-v2/analysis-summary.json` | `0eeab5a2dbc71252d8dfe56a52a0eed93b5de2a143dcb9a3357c0e9625bed993` |
| `qaq-agent/bench-results/final-quality/gen-v2/gov-bench-v2/per-question-export.json` | `49e2a367ee3dcfebeeb96e782debb82b9f115f07e1b0e7dc21e9af4d7ebe0ad8` |
| `qaq-agent/bench-results/final-quality/gen-v2/feedback-bench.json` | `1490fa95e17ad343096bee445f6a609d2a27ee5a3a3527460dc5c6dac9141a26` |
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeA-r2.jsonl.meta.json` | `b34c8c300336a31342c6ffc962d80c508bf169284477c13d32be2ee5caf0bbae` |
| `qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeB-r2.jsonl.meta.json` | `53eabcfe35b7623e63831fc6daa9c519a8f4cb23c75d55676136cc060ce6db4b` |
| `qaq-agent/bench-results/final-quality/gen-v2/feedback-bench.md` | `607c2f88f8b490104d06e6b256bdae226a36a154d71e980210943778a65769c1` |

## 8. 边界

- 默认 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴冻结。
- 反馈场景为 synthetic，且 applied_to_runtime=false。
- B1/B2 为离线复算，零新增 LLM；未做逐句 NLI 或新的人工语义标注。
- 205 题最终结果与历史 run3 的差分是描述性观察，不能替代统计显著性检验。
- gov-bench-v2 的 per-question arms 与 gov-metrics 为 fresh；build-summary/seed-stats 为静态发布计数，已在 JSON 的 counts_provenance 披露。
