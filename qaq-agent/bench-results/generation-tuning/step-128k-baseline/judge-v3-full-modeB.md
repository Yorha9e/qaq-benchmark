# judge-v3 证据感知复评报告

- generated_at: 2026-12-03T20:34:47.0470767Z
- schema_version: qaq-judge-v3-report-v1
- judge pin: judge-v3 / 3a1da650ab25697eb63c530bee29464b6f29c7a04d51091ec579a1b408e4cba7 / temperature=0
- model: step-5-preview
- self-judge risk: judge-v3 使用配置模型 step-5-preview，与被测模型可能相同；同模型自评存在偏差，正确率仅作相对比较信号，不替代人工仲裁。

## 汇总

| 指标 | 值 |
|---|---:|
| total rows | 205 |
| judged rows | 171 |
| correct / incorrect | 81 / 61 |
| automatic denominator / correct / accuracy | 142 / 81 / 0.5704 |
| arbitration rows（排除自动分母） | 29 |
| generation error rows（跳过 LLM，排除自动分母） | 0 |
| error rows（排除自动分母） | 34 |
| no_evidence rows | 34 |
| evidence truncated rows | 0 |
| supported extra claims / rows | 1186 / 160 |
| unsupported extra claims / rows | 17 / 12 |
| unverifiable extra claims / rows | 50 / 29 |

## v2/v3 分母对账

| 指标 | 值 |
|---|---:|
| v2_eligible_rows | 205 |
| v3_generation_error_rows | 0 |
| v3_generation_error_rows_by_reason | none |
| v3_no_evidence_rows | 34 |
| v3_arbitration_rows | 29 |
| v3_automatic_denominator | 142 |

## 口径与风险披露

- judge-v3 是独立 pin/独立报告；不写入 Result.Judge，不进入 v2 Summarize/machine_ok/B5。
- v2_eligible_rows 按 result.Error=="" && answer!="" 计算；v3 额外排除 generation error、no_evidence、其他 judge error 与 arbitration，二者差异在对账字段中显式披露。
- 自动正确率分母 = judged=true 且无 arbitration_needed 的行；generation error、judge error 与 unverifiable 仲裁均排除分母。
- unsupported 额外断言判错并保留在自动分母；no_evidence 与其他 error 行排除分母。
- evidence_truncated 表示进入 prompt 的证据文本被字符上限截断，未展示部分不得视为不存在或矛盾。

## 需关注行

| qid | baseline | correct | arbitration | error | evidence_truncated | extras S/U/V |
|---|---|---:|---|---|---|---:|
| erb_conflicting_info_0416 | enhanced | 0 | true |  | false | 5/0/2 |
| erb_miscellaneous_0461 | enhanced | 0 | true |  | false | 3/0/1 |
| erb_basic_0128 | enhanced | 0 | true |  | false | 9/0/1 |
| erb_semantic_0234 | enhanced | 0 | true |  | false | 8/0/1 |
| erb_project_related_0379 | enhanced | 0 | true |  | false | 34/0/1 |
| erb_project_related_0371 | enhanced | 0 | true |  | false | 24/0/2 |
| erb_project_related_0362 | enhanced | 0 | true |  | false | 21/0/3 |
| erb_project_related_0374 | enhanced | 0 | true |  | false | 23/0/1 |
| erb_project_related_0373 | enhanced | 0 | true |  | false | 13/0/2 |
| erb_project_related_0342 | enhanced | 0 | false |  | false | 19/1/0 |
| erb_constrained_0402 | enhanced | 0 | true |  | false | 12/1/1 |
| erb_constrained_0397 | enhanced | 0 | false |  | false | 7/1/0 |
| erb_constrained_0382 | enhanced | 0 | true |  | false | 4/0/2 |
| erb_conflicting_info_0417 | enhanced | 0 | true |  | false | 6/0/1 |
| erb_conflicting_info_0425 | enhanced | 0 | true |  | false | 4/0/1 |
| erb_completeness_0431 | enhanced | 0 | true |  | false | 14/0/5 |
| erb_completeness_0432 | enhanced | 0 | false |  | false | 6/1/0 |
| erb_miscellaneous_0457 | enhanced | 0 | true |  | false | 8/0/2 |
| erb_metadata_0023 | enhanced | 0 | true |  | false | 7/0/1 |
| erb_metadata_0024 | enhanced | 0 | true |  | false | 4/0/2 |
| erb_semantic_0240 | enhanced | 0 | false |  | false | 14/1/0 |
| erb_metadata_0066 | enhanced | 0 | true |  | false | 6/1/2 |
| erb_basic_0043 | enhanced | 0 | true |  | false | 13/0/2 |
| erb_semantic_0220 | enhanced | 0 | true |  | false | 12/0/1 |
| erb_semantic_0295 | enhanced | 0 | true |  | false | 4/0/1 |
| erb_constrained_0399 | enhanced | 0 | true |  | false | 13/1/1 |
| erb_semantic_0289 | enhanced | 0 | true |  | false | 12/0/3 |
| erb_conflicting_info_0423 | enhanced | 0 | true |  | false | 1/0/1 |
| erb_metadata_0087 | enhanced | 0 | true |  | false | 8/0/1 |
| sup_014 | enhanced | 0 | true |  | false | 7/1/3 |
| sup_013 | enhanced | 0 | false |  | false | 8/2/0 |
| sup_012 | enhanced | 0 | true |  | false | 4/0/2 |
| sup_010 | enhanced | 0 | false |  | false | 9/3/0 |
| sup_011 | enhanced | 0 | true |  | false | 8/2/2 |
| sup_020 | enhanced | 0 | true |  | false | 4/2/2 |
| erb_high_level_0478 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0477 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0473 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0471 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0479 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0480 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0475 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0474 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0476 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0472 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0499 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0489 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0484 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0497 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0486 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0482 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0496 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0491 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0493 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0481 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0498 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0488 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0500 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0492 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0495 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0490 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0485 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0487 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_info_not_found_0483 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_004 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_002 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_003 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_005 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_001 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
