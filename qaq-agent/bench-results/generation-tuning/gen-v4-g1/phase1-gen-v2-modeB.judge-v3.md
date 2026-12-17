# judge-v3 证据感知复评报告

- generated_at: 2026-12-04T01:27:53.5423617Z
- schema_version: qaq-judge-v3-report-v1
- judge pin: judge-v3 / 3a1da650ab25697eb63c530bee29464b6f29c7a04d51091ec579a1b408e4cba7 / temperature=0
- model: step-5-preview
- self-judge risk: judge-v3 使用配置模型 step-5-preview，与被测模型可能相同；同模型自评存在偏差，正确率仅作相对比较信号，不替代人工仲裁。

## 汇总

| 指标 | 值 |
|---|---:|
| total rows | 13 |
| judged rows | 13 |
| correct / incorrect | 0 / 4 |
| automatic denominator / correct / accuracy | 4 / 0 / 0.0000 |
| arbitration rows（排除自动分母） | 9 |
| generation error rows（跳过 LLM，排除自动分母） | 0 |
| error rows（排除自动分母） | 0 |
| no_evidence rows | 0 |
| evidence truncated rows | 0 |
| supported extra claims / rows | 97 / 13 |
| unsupported extra claims / rows | 7 / 5 |
| unverifiable extra claims / rows | 16 / 9 |

## v2/v3 分母对账

| 指标 | 值 |
|---|---:|
| v2_eligible_rows | 13 |
| v3_generation_error_rows | 0 |
| v3_generation_error_rows_by_reason | none |
| v3_no_evidence_rows | 0 |
| v3_arbitration_rows | 9 |
| v3_automatic_denominator | 4 |

## 口径与风险披露

- judge-v3 是独立 pin/独立报告；不写入 Result.Judge，不进入 v2 Summarize/machine_ok/B5。
- v2_eligible_rows 按 result.Error=="" && answer!="" 计算；v3 额外排除 generation error、no_evidence、其他 judge error 与 arbitration，二者差异在对账字段中显式披露。
- 自动正确率分母 = judged=true 且无 arbitration_needed 的行；generation error、judge error 与 unverifiable 仲裁均排除分母。
- unsupported 额外断言判错并保留在自动分母；no_evidence 与其他 error 行排除分母。
- evidence_truncated 表示进入 prompt 的证据文本被字符上限截断，未展示部分不得视为不存在或矛盾。

## 需关注行

| qid | baseline | correct | arbitration | error | evidence_truncated | extras S/U/V |
|---|---|---:|---|---|---|---:|
| erb_project_related_0342 | enhanced | 0 | true |  | false | 13/1/2 |
| erb_constrained_0397 | enhanced | 0 | true |  | false | 7/0/2 |
| erb_semantic_0240 | enhanced | 0 | true |  | false | 11/0/2 |
| sup_014 | enhanced | 0 | true |  | false | 4/1/1 |
| sup_013 | enhanced | 0 | true |  | false | 4/1/2 |
| sup_010 | enhanced | 0 | true |  | false | 6/3/2 |
| sup_011 | enhanced | 0 | true |  | false | 3/0/2 |
| sup_020 | enhanced | 0 | true |  | false | 3/1/2 |
| sup_007 | enhanced | 0 | true |  | false | 3/0/1 |
