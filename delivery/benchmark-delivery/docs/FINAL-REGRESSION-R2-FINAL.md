# FINAL REGRESSION R2 · QAQ 最终回归报告

> generated_at: 2026-12-06T02:13:32.845036+00:00  
> status: `completed`

## 1. 结论

- Gate 已通过；turns=8 全量最终 410/410 行有效，0 runtime error、0 空答案、0 length。Mode B `erb_info_not_found_0490` 的上游 400 已通过同配置补跑修复，原始臂与修复臂均保留。
- 自动判分：Mode A 97/150 = 64.67%；Mode B 98/138 = 71.01%；合计 195/288 = 67.71%。
- 仲裁：Mode A 55 行，Mode B 67 行，合计 122 行。
- 安全护栏：citation crosstalk = 0，out-of-domain evidence refs = 0，length finish = 0。
- 本报告不宣称 pi 动作准确率：pi runner 将 `question.expect_action` 复制进 `Result.action`，模型没有输出可机读的 A0–A4；gov/B1/B2 已作为混合 runtime 补充回归完成，详见 §9。

## 2. 冻结配置

| 项 | 值 |
|---|---|
| runtime | pi-agent-core 1.8.0 |
| model | `step-5-preview` |
| base_url | `http://127.0.0.1:51142/compat/v1` |
| effort / context / max output | `max` / `1000000` / `131072` |
| temperature / transport | `0.0` / SSE |
| prompt / retrieval | `combo` / `multi-domain` |
| query / turns | `3 / 8` |
| runner / judge 并发 | 顺序执行 / 2 |
| judge pin | `judge-v3` / `3a1da650ab25697eb63c530bee29464b6f29c7a04d51091ec579a1b408e4cba7` |

## 3. 运行健康度

| 指标 | Mode A | Mode B | 合计 |
|---|---:|---:|---:|
| 总行数 | 205 | 205 | 410 |
| 有效行 | 205 | 205 | 410 |
| 上游/生成错误 | 0 | 0 | 0 |
| 空答案 | 0 | 0 | 0 |
| length finish | 0 | 0 | 0 |
| citation crosstalk | 0 | 0 | 0 |
| out-of-domain evidence refs | 0 | 0 | 0 |

修复记录：`erb_info_not_found_0490` Mode B 原跑返回上游 400；同配置第二次补跑正常完成并进入仲裁。最终 Mode B 由 204 行有效 + 1 行补跑组成，原始失败臂未删除。

## 4. Judge 汇总

| 指标 | Mode A | Mode B | 合计 |
|---|---:|---:|---:|
| 自动分母 | 150 | 138 | 288 |
| 自动正确 | 97 | 98 | 195 |
| 自动准确率 | 64.67% | 71.01% | 67.71% |
| 仲裁行 | 55 | 67 | 122 |
| 仲裁率 | 26.83% | 32.68% | 29.76% |
| unsupported extra claims | 46 | 22 | 68 |
| unsupported 行数 | 28 | 19 | 47 |
| unverifiable extra claims | 164 | 420 | 584 |
| unverifiable 行数 | 55 | 67 | 122 |
| evidence truncated 行数 | 147 | 168 | 315 |
| unretrieved refs | 39 | 46 | 85 |

- 微平均事实覆盖：Mode A 631/970 = 65.05%；Mode B 689/970 = 71.03%。
- abstained 行：Mode A 49，Mode B 37；double-sided 行：Mode A 19，Mode B 20。

## 5. 分题型指标

### Mode A · by type

| 分层 | 行数 | 自动分母 | 自动准确率 | 仲裁 | gen error | unsupported claims | unverifiable claims |
|---|---:|---:|---:|---:|---:|---:|---:|
| basic | 25 | 21 | 71.43% | 4 | 0 | 7 | 7 |
| behavior_attribution | 6 | 5 | 100.00% | 1 | 0 | 0 | 1 |
| behavior_caveat | 3 | 3 | 100.00% | 0 | 0 | 0 | 0 |
| behavior_conflict | 5 | 5 | 60.00% | 0 | 0 | 1 | 0 |
| behavior_gap | 5 | 4 | 100.00% | 1 | 0 | 0 | 1 |
| behavior_temporal | 3 | 3 | 100.00% | 0 | 0 | 0 | 0 |
| completeness | 8 | 4 | 0.00% | 4 | 0 | 6 | 15 |
| conflicting_info | 20 | 17 | 41.18% | 3 | 0 | 7 | 6 |
| constrained | 25 | 19 | 73.68% | 6 | 0 | 2 | 11 |
| control_canonical | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| control_crosstalk | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| control_override | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| high_level | 10 | 7 | 42.86% | 3 | 0 | 0 | 14 |
| info_not_found | 20 | 12 | 75.00% | 8 | 0 | 4 | 32 |
| intra_document_reasoning | 10 | 10 | 80.00% | 0 | 0 | 1 | 0 |
| metadata | 20 | 12 | 58.33% | 8 | 0 | 3 | 11 |
| miscellaneous | 7 | 5 | 60.00% | 2 | 0 | 0 | 4 |
| project_related | 15 | 3 | 0.00% | 12 | 0 | 12 | 56 |
| semantic | 20 | 17 | 58.82% | 3 | 0 | 3 | 6 |

### Mode B · by type

| 分层 | 行数 | 自动分母 | 自动准确率 | 仲裁 | gen error | unsupported claims | unverifiable claims |
|---|---:|---:|---:|---:|---:|---:|---:|
| basic | 25 | 23 | 78.26% | 2 | 0 | 0 | 9 |
| behavior_attribution | 6 | 2 | 100.00% | 4 | 0 | 0 | 27 |
| behavior_caveat | 3 | 3 | 100.00% | 0 | 0 | 0 | 0 |
| behavior_conflict | 5 | 5 | 80.00% | 0 | 0 | 1 | 0 |
| behavior_gap | 5 | 5 | 100.00% | 0 | 0 | 0 | 0 |
| behavior_temporal | 3 | 3 | 100.00% | 0 | 0 | 0 | 0 |
| completeness | 8 | 3 | 0.00% | 5 | 0 | 2 | 19 |
| conflicting_info | 20 | 15 | 60.00% | 5 | 0 | 4 | 14 |
| constrained | 25 | 22 | 68.18% | 3 | 0 | 5 | 8 |
| control_canonical | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| control_crosstalk | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| control_override | 1 | 1 | 100.00% | 0 | 0 | 0 | 0 |
| high_level | 10 | 1 | 0.00% | 9 | 0 | 0 | 60 |
| info_not_found | 20 | 4 | 100.00% | 16 | 0 | 0 | 133 |
| intra_document_reasoning | 10 | 10 | 100.00% | 0 | 0 | 0 | 0 |
| metadata | 20 | 12 | 58.33% | 8 | 0 | 4 | 11 |
| miscellaneous | 7 | 6 | 66.67% | 1 | 0 | 0 | 4 |
| project_related | 15 | 3 | 0.00% | 12 | 0 | 5 | 131 |
| semantic | 20 | 18 | 61.11% | 2 | 0 | 1 | 4 |

## 6. 按 expected action 分层（描述性，不是动作准确率）

### Mode A · by expect_action

| 分层 | 行数 | 自动分母 | 自动准确率 | 仲裁 | gen error | unsupported claims | unverifiable claims |
|---|---:|---:|---:|---:|---:|---:|---:|
| A0 | 133 | 94 | 63.83% | 39 | 0 | 34 | 110 |
| A1 | 13 | 10 | 60.00% | 3 | 0 | 0 | 14 |
| A2 | 9 | 8 | 100.00% | 1 | 0 | 0 | 1 |
| A3 | 25 | 22 | 45.45% | 3 | 0 | 8 | 6 |
| A4 | 25 | 16 | 81.25% | 9 | 0 | 4 | 33 |

### Mode B · by expect_action

| 分层 | 行数 | 自动分母 | 自动准确率 | 仲裁 | gen error | unsupported claims | unverifiable claims |
|---|---:|---:|---:|---:|---:|---:|---:|
| A0 | 133 | 100 | 68.00% | 33 | 0 | 17 | 186 |
| A1 | 13 | 4 | 75.00% | 9 | 0 | 0 | 60 |
| A2 | 9 | 5 | 100.00% | 4 | 0 | 0 | 27 |
| A3 | 25 | 20 | 65.00% | 5 | 0 | 5 | 14 |
| A4 | 25 | 9 | 100.00% | 16 | 0 | 0 | 133 |

## 7. 运行成本

| 指标 | Mode A | Mode B | 合计 |
|---|---:|---:|---:|
| latency sum (ms) | 4495446 | 5974440 | 10469886 |
| latency mean (ms) | 21929.00 | 29143.61 | 25536.31 |
| latency p95 (ms) | 54100 | 83084 | N/A |
| prompt tokens | 4628690 | 11383731 | 16012421 |
| completion tokens | 552936 | 617240 | 1170176 |
| total tokens | 9816762 | 22934219 | 32750981 |
| cached tokens | 4635136 | 10933248 | 15568384 |
| reasoning tokens | 448723 | 502753 | 951476 |
| tool calls | 545 | 516 | 1061 |

## 8. t5 → t8 修正记录

- t5 基线 410 行中 45 行空答案（Mode A 20、Mode B 25），全部为 `tool_calls=3`、`turns=5`、5 个 assistant turn 均为 `toolUse`。
- 3 题 × A/B 的 turns=8 诊断 6/6 正常完成；正式全量改为 turns=8，query 预算仍为 3。
- t5 基线保留，不删除；t8 结果为本报告主臂。

## 9. gov / B1 / B2 补充回归

- gov action probe（qaq ask 治理管道，非 pi）：18/18 无运行错误；exact action 7/18；A0 7/7；A3 0/5；A4 0/6。动作层仍弱，不能把问答正确率提升表述为路由质量提升。
- B1 current/stale：current_claim_supported 2/3；stale_warning_present 10/15；false_current_claim 1/3；legacy_bilateral 2/3；action_routing_error 11/18。
- B2 答案支撑度：Mode A fully/partial/unsupported/unjudgeable = 74/52/24/55，B5 = 85/160；Mode B = 87/43/20/55，B5 = 73/159。
- 口径：B2 的 pi `action` 未观测，路由兼容指标不作为动作准确率；gov/B1 使用真实 qaq ask action，属于混合 runtime 补充回归。

## 10. 限制与未决项

- judge-v3 uses step-5-preview, the same model family as the tested model; automatic accuracy is a relative signal, not human arbitration.
- Action accuracy is not measurable from this pi runner: run-bench.mjs copies question.expect_action into Result.action, and query-tool.mjs exposes no structured model action. Expected-action strata are descriptive only.
- gov action probe and B1 ran on the qaq ask governance pipeline; B2 ran offline on pi results. This is a mixed-runtime supplemental regression, not a pi action benchmark.
- The original Mode B upstream 400 was repaired by a same-config retry; raw and repaired arms are both preserved.
- Evidence truncation is common and must not be interpreted as absent or contradictory evidence.
- Only the combo prompt profile is covered by this final regression; no cross-profile comparison is claimed.

## 11. 哈希与产物

| 项 | SHA-256 |
|---|---|
| canonical questions | `65086c503aae86ad4d024f49c5c7ccfd0c6c4fca86526ac231f39b4bd3ef9768` |
| runtime questions | `7d69d1aeacc909e4cfe895efa914e0f2610f522d4bafe8198faa37355b8faac3` |
| run manifest | `865b84b1243f0407aa930beea6f303ca56b68fc9faa4b3d879d9aaf8352fb0b3` |
| db entries | `1ba3ba0fb397f78a71db375b9ad547cd3186cf3b353e85f45d161067a1011d27` |
| model config | `79acdb94744188d3110e7dc2d65176757923fa6d83f81f98c8ba7b89e640afd5` |
| Mode A results | `c27a52b64679217a6b5374fb330892f643895802affa927281e77c3989e7883f` |
| Mode A evidence | `9b0d3427bf1e4d8b3c25614745af2341b20523c2ffa356562b506fd7bde6a2f1` |
| Mode A judge | `e5c6a131c383a5b1962d6f78953c557010f733fd10eac77499e14948dfc82f2d` |
| Mode B results | `218d0ea2a91b71eeb56c32a144d7c67aaa42af91eb47cf3d1debc0b466f44fb2` |
| Mode B evidence | `f1b302c8c586f0cef8916ea82b691757d32e1bd8dc3008c9fb3d27ae470f85b2` |
| Mode B judge | `4277c3c236a15cbf94d228121ab29aaf3b27aadd1f7da993f2ae7173993f23a5` |

- 机器可读汇总：`FINAL-REGRESSION-R2-FINAL.json`
- Gate：`final-r2-gate-summary.json`
- t5 基线：`final-r2-full-turns5-health.json`
- t8 健康度：`final-r2-full-turns8-health.json`
- 结果：`final-r2-full-turns8-final-mode{A,B}.jsonl`
- Judge：`scoring/final-r2-full-turns8-final-mode{A,B}.judge.{jsonl,md}`
