# judge-v3 证据感知复评报告

- generated_at: 2026-12-05T20:06:27.375051Z
- schema_version: qaq-judge-v3-report-v1
- judge pin: judge-v3 / 3a1da650ab25697eb63c530bee29464b6f29c7a04d51091ec579a1b408e4cba7 / temperature=0
- model: step-5-preview
- self-judge risk: judge-v3 使用配置模型 step-5-preview，与被测模型可能相同；同模型自评存在偏差，正确率仅作相对比较信号，不替代人工仲裁。

## 汇总

| 指标 | 值 |
|---|---:|
| total rows | 205 |
| judged rows | 205 |
| correct / incorrect | 97 / 53 |
| automatic denominator / correct / accuracy | 150 / 97 / 0.6467 |
| arbitration rows（排除自动分母） | 55 |
| generation error rows（跳过 LLM，排除自动分母） | 0 |
| error rows（排除自动分母） | 0 |
| no_evidence rows | 0 |
| evidence truncated rows | 147 |
| supported extra claims / rows | 1050 / 188 |
| unsupported extra claims / rows | 46 / 28 |
| unverifiable extra claims / rows | 164 / 55 |

## v2/v3 分母对账

| 指标 | 值 |
|---|---:|
| v2_eligible_rows | 205 |
| v3_generation_error_rows | 0 |
| v3_generation_error_rows_by_reason | none |
| v3_no_evidence_rows | 0 |
| v3_arbitration_rows | 55 |
| v3_automatic_denominator | 150 |

## 口径与风险披露

- judge-v3 是独立 pin/独立报告；不写入 Result.Judge，不进入 v2 Summarize/machine_ok/B5。
- v2_eligible_rows 按 result.Error=="" && answer!="" 计算；v3 额外排除 generation error、no_evidence、其他 judge error 与 arbitration，二者差异在对账字段中显式披露。
- 自动正确率分母 = judged=true 且无 arbitration_needed 的行；generation error、judge error 与 unverifiable 仲裁均排除分母。
- unsupported 额外断言判错并保留在自动分母；no_evidence 与其他 error 行排除分母。
- evidence_truncated 表示进入 prompt 的证据文本被字符上限截断，未展示部分不得视为不存在或矛盾。

## 需关注行

| qid | baseline | correct | arbitration | error | evidence_truncated | extras S/U/V |
|---|---|---:|---|---|---|---:|
| erb_basic_0146 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_basic_0044 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_basic_0050 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_basic_0031 | final-r2-full-turns8 | 0 | true |  | true | 4/1/1 |
| erb_basic_0067 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_basic_0166 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_basic_0156 | final-r2-full-turns8 | 0 | false |  | true | 3/1/0 |
| erb_basic_0062 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_basic_0100 | final-r2-full-turns8 | 0 | true |  | true | 1/0/3 |
| erb_basic_0142 | final-r2-full-turns8 | 0 | true |  | true | 3/4/2 |
| erb_basic_0045 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_basic_0003 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_basic_0128 | final-r2-full-turns8 | 0 | true |  | true | 8/0/1 |
| erb_basic_0096 | final-r2-full-turns8 | 0 | false |  | true | 9/0/0 |
| erb_basic_0148 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_basic_0126 | final-r2-full-turns8 | 0 | false |  | true | 3/1/0 |
| erb_basic_0037 | final-r2-full-turns8 | 1 | false |  | true | 17/0/0 |
| erb_basic_0054 | final-r2-full-turns8 | 1 | false |  | true | 0/0/0 |
| erb_basic_0055 | final-r2-full-turns8 | 1 | false |  | true | 3/0/0 |
| erb_basic_0016 | final-r2-full-turns8 | 0 | false |  | true | 1/0/0 |
| erb_basic_0133 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_semantic_0234 | final-r2-full-turns8 | 0 | true |  | true | 1/0/2 |
| erb_semantic_0220 | final-r2-full-turns8 | 0 | false |  | true | 1/2/0 |
| erb_semantic_0295 | final-r2-full-turns8 | 0 | true |  | true | 0/0/1 |
| erb_semantic_0268 | final-r2-full-turns8 | 1 | false |  | true | 8/0/0 |
| erb_semantic_0199 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_semantic_0217 | final-r2-full-turns8 | 1 | false |  | true | 11/0/0 |
| erb_semantic_0200 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_semantic_0289 | final-r2-full-turns8 | 0 | true |  | true | 0/0/3 |
| erb_semantic_0194 | final-r2-full-turns8 | 1 | false |  | true | 6/0/0 |
| erb_semantic_0228 | final-r2-full-turns8 | 1 | false |  | true | 12/0/0 |
| erb_semantic_0292 | final-r2-full-turns8 | 0 | false |  | true | 5/1/0 |
| erb_semantic_0240 | final-r2-full-turns8 | 0 | false |  | true | 3/0/0 |
| erb_semantic_0196 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_semantic_0258 | final-r2-full-turns8 | 0 | false |  | true | 12/0/0 |
| erb_semantic_0187 | final-r2-full-turns8 | 0 | false |  | true | 5/0/0 |
| erb_semantic_0195 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_semantic_0279 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_intra_document_reasoning_0301 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_intra_document_reasoning_0307 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_intra_document_reasoning_0329 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_intra_document_reasoning_0309 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_intra_document_reasoning_0318 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_intra_document_reasoning_0323 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_intra_document_reasoning_0339 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_intra_document_reasoning_0311 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_intra_document_reasoning_0324 | final-r2-full-turns8 | 0 | false |  | true | 0/1/0 |
| erb_project_related_0351 | final-r2-full-turns8 | 0 | true |  | false | 13/0/1 |
| erb_project_related_0379 | final-r2-full-turns8 | 0 | true |  | true | 32/0/1 |
| erb_project_related_0353 | final-r2-full-turns8 | 0 | true |  | false | 8/0/1 |
| erb_project_related_0367 | final-r2-full-turns8 | 0 | true |  | true | 11/0/8 |
| erb_project_related_0371 | final-r2-full-turns8 | 0 | true |  | false | 25/0/2 |
| erb_project_related_0362 | final-r2-full-turns8 | 0 | true |  | true | 15/2/8 |
| erb_project_related_0346 | final-r2-full-turns8 | 0 | false |  | true | 3/6/0 |
| erb_project_related_0368 | final-r2-full-turns8 | 0 | true |  | true | 13/2/1 |
| erb_project_related_0365 | final-r2-full-turns8 | 0 | true |  | true | 12/0/26 |
| erb_project_related_0374 | final-r2-full-turns8 | 0 | false |  | true | 22/0/0 |
| erb_project_related_0373 | final-r2-full-turns8 | 0 | true |  | false | 9/1/1 |
| erb_project_related_0364 | final-r2-full-turns8 | 0 | true |  | true | 3/1/4 |
| erb_project_related_0342 | final-r2-full-turns8 | 0 | true |  | true | 16/0/1 |
| erb_project_related_0363 | final-r2-full-turns8 | 0 | true |  | true | 14/0/2 |
| erb_constrained_0390 | final-r2-full-turns8 | 0 | false |  | true | 6/1/0 |
| erb_constrained_0394 | final-r2-full-turns8 | 0 | true |  | true | 9/1/2 |
| erb_constrained_0399 | final-r2-full-turns8 | 0 | false |  | true | 10/0/0 |
| erb_constrained_0391 | final-r2-full-turns8 | 0 | false |  | true | 11/0/0 |
| erb_constrained_0405 | final-r2-full-turns8 | 0 | false |  | true | 3/0/0 |
| erb_constrained_0406 | final-r2-full-turns8 | 1 | false |  | true | 7/0/0 |
| erb_constrained_0408 | final-r2-full-turns8 | 0 | true |  | true | 4/0/2 |
| erb_constrained_0396 | final-r2-full-turns8 | 1 | false |  | true | 9/0/0 |
| erb_constrained_0386 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_constrained_0387 | final-r2-full-turns8 | 1 | false |  | true | 6/0/0 |
| erb_constrained_0392 | final-r2-full-turns8 | 1 | false |  | true | 6/0/0 |
| erb_constrained_0400 | final-r2-full-turns8 | 1 | false |  | true | 17/0/0 |
| erb_constrained_0397 | final-r2-full-turns8 | 0 | true |  | true | 11/0/2 |
| erb_constrained_0401 | final-r2-full-turns8 | 1 | false |  | true | 10/0/0 |
| erb_constrained_0393 | final-r2-full-turns8 | 1 | false |  | true | 7/0/0 |
| erb_constrained_0407 | final-r2-full-turns8 | 1 | false |  | true | 10/0/0 |
| erb_constrained_0385 | final-r2-full-turns8 | 0 | true |  | false | 12/0/3 |
| erb_constrained_0403 | final-r2-full-turns8 | 0 | true |  | true | 0/0/1 |
| erb_constrained_0395 | final-r2-full-turns8 | 1 | false |  | true | 10/0/0 |
| erb_constrained_0388 | final-r2-full-turns8 | 1 | false |  | true | 5/0/0 |
| erb_constrained_0389 | final-r2-full-turns8 | 1 | false |  | true | 5/0/0 |
| erb_constrained_0382 | final-r2-full-turns8 | 0 | true |  | true | 5/0/1 |
| erb_constrained_0383 | final-r2-full-turns8 | 1 | false |  | true | 10/0/0 |
| erb_conflicting_info_0416 | final-r2-full-turns8 | 1 | false |  | true | 8/0/0 |
| erb_conflicting_info_0412 | final-r2-full-turns8 | 0 | false |  | true | 0/0/0 |
| erb_conflicting_info_0429 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_conflicting_info_0413 | final-r2-full-turns8 | 0 | false |  | true | 2/3/0 |
| erb_conflicting_info_0418 | final-r2-full-turns8 | 0 | false |  | true | 1/2/0 |
| erb_conflicting_info_0419 | final-r2-full-turns8 | 1 | false |  | true | 3/0/0 |
| erb_conflicting_info_0421 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_conflicting_info_0420 | final-r2-full-turns8 | 0 | false |  | true | 6/1/0 |
| erb_conflicting_info_0423 | final-r2-full-turns8 | 0 | false |  | true | 1/1/0 |
| erb_conflicting_info_0430 | final-r2-full-turns8 | 0 | true |  | true | 5/0/1 |
| erb_conflicting_info_0411 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_conflicting_info_0414 | final-r2-full-turns8 | 0 | true |  | true | 2/0/2 |
| erb_conflicting_info_0428 | final-r2-full-turns8 | 1 | false |  | true | 5/0/0 |
| erb_conflicting_info_0427 | final-r2-full-turns8 | 0 | true |  | true | 6/0/3 |
| erb_conflicting_info_0426 | final-r2-full-turns8 | 1 | false |  | true | 7/0/0 |
| erb_completeness_0436 | final-r2-full-turns8 | 0 | true |  | true | 0/0/3 |
| erb_completeness_0444 | final-r2-full-turns8 | 0 | true |  | false | 22/0/3 |
| erb_completeness_0431 | final-r2-full-turns8 | 0 | false |  | false | 27/1/0 |
| erb_completeness_0446 | final-r2-full-turns8 | 0 | false |  | true | 6/0/0 |
| erb_completeness_0445 | final-r2-full-turns8 | 0 | true |  | true | 20/3/8 |
| erb_completeness_0448 | final-r2-full-turns8 | 0 | false |  | true | 7/2/0 |
| erb_completeness_0432 | final-r2-full-turns8 | 0 | true |  | true | 2/0/1 |
| erb_miscellaneous_0457 | final-r2-full-turns8 | 0 | true |  | true | 4/0/1 |
| erb_miscellaneous_0470 | final-r2-full-turns8 | 0 | true |  | true | 0/0/3 |
| erb_miscellaneous_0460 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_miscellaneous_0461 | final-r2-full-turns8 | 0 | false |  | true | 7/0/0 |
| erb_miscellaneous_0453 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_high_level_0478 | final-r2-full-turns8 | 0 | false |  | true | 4/0/0 |
| erb_high_level_0477 | final-r2-full-turns8 | 0 | true |  | true | 3/0/8 |
| erb_high_level_0473 | final-r2-full-turns8 | 0 | true |  | true | 6/0/3 |
| erb_high_level_0479 | final-r2-full-turns8 | 0 | true |  | true | 3/0/3 |
| erb_high_level_0480 | final-r2-full-turns8 | 0 | false |  | true | 3/0/0 |
| erb_high_level_0475 | final-r2-full-turns8 | 1 | false |  | true | 24/0/0 |
| erb_high_level_0476 | final-r2-full-turns8 | 1 | false |  | true | 19/0/0 |
| erb_high_level_0472 | final-r2-full-turns8 | 1 | false |  | true | 5/0/0 |
| erb_info_not_found_0489 | final-r2-full-turns8 | 0 | true |  | true | 2/0/1 |
| erb_info_not_found_0484 | final-r2-full-turns8 | 0 | true |  | true | 3/0/2 |
| erb_info_not_found_0497 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_info_not_found_0486 | final-r2-full-turns8 | 0 | true |  | true | 2/1/11 |
| erb_info_not_found_0482 | final-r2-full-turns8 | 0 | false |  | false | 6/1/0 |
| erb_info_not_found_0496 | final-r2-full-turns8 | 0 | true |  | true | 10/0/1 |
| erb_info_not_found_0491 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_info_not_found_0493 | final-r2-full-turns8 | 1 | false |  | true | 4/0/0 |
| erb_info_not_found_0481 | final-r2-full-turns8 | 0 | false |  | false | 5/1/0 |
| erb_info_not_found_0498 | final-r2-full-turns8 | 0 | true |  | true | 3/0/4 |
| erb_info_not_found_0488 | final-r2-full-turns8 | 0 | true |  | true | 0/0/7 |
| erb_info_not_found_0500 | final-r2-full-turns8 | 0 | true |  | true | 3/0/5 |
| erb_info_not_found_0492 | final-r2-full-turns8 | 1 | false |  | true | 0/0/0 |
| erb_info_not_found_0495 | final-r2-full-turns8 | 0 | true |  | true | 2/0/1 |
| erb_info_not_found_0490 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_info_not_found_0485 | final-r2-full-turns8 | 1 | false |  | true | 5/0/0 |
| erb_info_not_found_0487 | final-r2-full-turns8 | 0 | false |  | true | 1/1/0 |
| erb_info_not_found_0494 | final-r2-full-turns8 | 1 | false |  | true | 0/0/0 |
| erb_info_not_found_0483 | final-r2-full-turns8 | 1 | false |  | true | 2/0/0 |
| erb_metadata_0014 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_metadata_0029 | final-r2-full-turns8 | 0 | true |  | true | 2/0/2 |
| erb_metadata_0087 | final-r2-full-turns8 | 0 | true |  | true | 4/2/1 |
| erb_metadata_0067 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_metadata_0047 | final-r2-full-turns8 | 0 | true |  | true | 2/0/2 |
| erb_metadata_0066 | final-r2-full-turns8 | 0 | false |  | true | 1/1/0 |
| erb_metadata_0059 | final-r2-full-turns8 | 0 | true |  | true | 0/0/1 |
| erb_metadata_0093 | final-r2-full-turns8 | 0 | false |  | true | 1/0/0 |
| erb_metadata_0017 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_metadata_0020 | final-r2-full-turns8 | 1 | false |  | true | 0/0/0 |
| erb_metadata_0023 | final-r2-full-turns8 | 0 | true |  | false | 1/0/1 |
| erb_metadata_0003 | final-r2-full-turns8 | 0 | true |  | true | 1/0/1 |
| erb_metadata_0074 | final-r2-full-turns8 | 0 | true |  | true | 4/0/1 |
| erb_metadata_0037 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_metadata_0061 | final-r2-full-turns8 | 1 | false |  | true | 0/0/0 |
| erb_metadata_0002 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_metadata_0034 | final-r2-full-turns8 | 1 | false |  | true | 1/0/0 |
| erb_metadata_0031 | final-r2-full-turns8 | 0 | false |  | true | 2/0/0 |
| erb_metadata_0024 | final-r2-full-turns8 | 0 | true |  | true | 2/0/2 |
| sup_003 | final-r2-full-turns8 | 0 | true |  | false | 7/0/1 |
| sup_010 | final-r2-full-turns8 | 0 | false |  | false | 11/1/0 |
| sup_019 | final-r2-full-turns8 | 0 | true |  | false | 7/0/1 |
