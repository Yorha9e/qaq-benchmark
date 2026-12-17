# judge-v3 证据感知复评报告

- generated_at: 2026-12-03T19:17:05.9400731Z
- schema_version: qaq-judge-v3-report-v1
- judge pin: judge-v3 / 3a1da650ab25697eb63c530bee29464b6f29c7a04d51091ec579a1b408e4cba7 / temperature=0
- model: step-5-preview
- self-judge risk: judge-v3 使用配置模型 step-5-preview，与被测模型可能相同；同模型自评存在偏差，正确率仅作相对比较信号，不替代人工仲裁。

## 汇总

| 指标 | 值 |
|---|---:|
| total rows | 205 |
| judged rows | 199 |
| correct / incorrect | 97 / 60 |
| automatic denominator / correct / accuracy | 157 / 97 / 0.6178 |
| arbitration rows（排除自动分母） | 42 |
| generation error rows（跳过 LLM，排除自动分母） | 0 |
| error rows（排除自动分母） | 6 |
| no_evidence rows | 6 |
| evidence truncated rows | 0 |
| supported extra claims / rows | 1503 / 191 |
| unsupported extra claims / rows | 12 / 8 |
| unverifiable extra claims / rows | 66 / 42 |

## v2/v3 分母对账

| 指标 | 值 |
|---|---:|
| v2_eligible_rows | 205 |
| v3_generation_error_rows | 0 |
| v3_generation_error_rows_by_reason | none |
| v3_no_evidence_rows | 6 |
| v3_arbitration_rows | 42 |
| v3_automatic_denominator | 157 |

## 口径与风险披露

- judge-v3 是独立 pin/独立报告；不写入 Result.Judge，不进入 v2 Summarize/machine_ok/B5。
- v2_eligible_rows 按 result.Error=="" && answer!="" 计算；v3 额外排除 generation error、no_evidence、其他 judge error 与 arbitration，二者差异在对账字段中显式披露。
- 自动正确率分母 = judged=true 且无 arbitration_needed 的行；generation error、judge error 与 unverifiable 仲裁均排除分母。
- unsupported 额外断言判错并保留在自动分母；no_evidence 与其他 error 行排除分母。
- evidence_truncated 表示进入 prompt 的证据文本被字符上限截断，未展示部分不得视为不存在或矛盾。

## 需关注行

| qid | baseline | correct | arbitration | error | evidence_truncated | extras S/U/V |
|---|---|---:|---|---|---|---:|
| erb_metadata_0061 | enhanced | 0 | false |  | false | 1/1/0 |
| erb_conflicting_info_0414 | enhanced | 0 | true |  | false | 3/0/1 |
| erb_basic_0054 | enhanced | 0 | true |  | false | 13/1/1 |
| erb_semantic_0199 | enhanced | 0 | true |  | false | 5/0/2 |
| erb_semantic_0195 | enhanced | 0 | true |  | false | 1/0/4 |
| erb_miscellaneous_0453 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_metadata_0017 | enhanced | 0 | true |  | false | 7/0/1 |
| erb_metadata_0031 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_project_related_0367 | enhanced | 0 | true |  | false | 17/0/1 |
| erb_project_related_0371 | enhanced | 0 | true |  | false | 18/0/2 |
| erb_project_related_0362 | enhanced | 0 | true |  | false | 25/0/1 |
| erb_project_related_0365 | enhanced | 0 | true |  | false | 24/0/3 |
| erb_project_related_0373 | enhanced | 0 | true |  | false | 16/0/1 |
| erb_project_related_0342 | enhanced | 0 | true |  | false | 13/0/1 |
| erb_project_related_0363 | enhanced | 0 | true |  | false | 22/0/1 |
| erb_constrained_0381 | enhanced | 0 | true |  | false | 7/0/1 |
| erb_constrained_0386 | enhanced | 0 | true |  | false | 1/0/1 |
| erb_constrained_0402 | enhanced | 0 | true |  | false | 15/0/1 |
| erb_constrained_0397 | enhanced | 0 | true |  | false | 10/0/1 |
| erb_constrained_0382 | enhanced | 0 | true |  | false | 7/0/1 |
| erb_conflicting_info_0417 | enhanced | 0 | true |  | false | 6/0/1 |
| erb_conflicting_info_0415 | enhanced | 0 | true |  | false | 4/0/1 |
| erb_conflicting_info_0418 | enhanced | 0 | true |  | false | 4/0/1 |
| erb_completeness_0431 | enhanced | 0 | true |  | false | 23/2/2 |
| erb_completeness_0445 | enhanced | 0 | true |  | false | 50/0/2 |
| erb_basic_0158 | enhanced | 0 | true |  | false | 2/0/4 |
| erb_semantic_0240 | enhanced | 0 | true |  | false | 6/0/3 |
| erb_metadata_0066 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_metadata_0003 | enhanced | 0 | true |  | false | 2/0/2 |
| erb_basic_0126 | enhanced | 0 | true |  | false | 5/0/1 |
| erb_basic_0100 | enhanced | 0 | true |  | false | 3/0/1 |
| erb_semantic_0295 | enhanced | 0 | true |  | false | 4/0/1 |
| erb_constrained_0399 | enhanced | 0 | true |  | false | 17/0/1 |
| erb_basic_0037 | enhanced | 0 | true |  | false | 9/0/1 |
| erb_semantic_0289 | enhanced | 0 | true |  | false | 20/0/2 |
| erb_semantic_0194 | enhanced | 0 | true |  | false | 12/0/2 |
| erb_conflicting_info_0423 | enhanced | 0 | true |  | false | 3/0/1 |
| erb_metadata_0074 | enhanced | 0 | true |  | false | 5/0/2 |
| erb_semantic_0208 | enhanced | 0 | true |  | false | 5/0/1 |
| sup_014 | enhanced | 0 | true |  | false | 4/2/1 |
| sup_013 | enhanced | 0 | true |  | false | 8/1/1 |
| sup_012 | enhanced | 0 | true |  | false | 6/0/4 |
| sup_010 | enhanced | 0 | true |  | false | 5/2/3 |
| sup_011 | enhanced | 0 | true |  | false | 4/2/1 |
| sup_016 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0477 | enhanced | 0 | false |  | false | 5/1/0 |
| erb_high_level_0479 | enhanced | 0 | true |  | false | 9/0/2 |
| erb_high_level_0480 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| erb_high_level_0472 | enhanced | 0 | false | no_evidence | false | 0/0/0 |
| sup_005 | enhanced | 0 | true |  | false | 5/0/1 |
