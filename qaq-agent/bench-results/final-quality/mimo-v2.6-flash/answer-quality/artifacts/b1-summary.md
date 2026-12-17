# B1 current/stale 表述准确性评测

- generated_at: `2026-12-03T11:45:57Z`
- 主评测集: gov-bench-v2 **18** 题； intent 分布: `{'abstain': 6, 'conflict': 5, 'current': 3, 'legacy': 3, 'stable': 1}`
- 205 题基线: **205** 题缺 current/stale 标签 → **N/A**；不补标、不计入 B1 分母。
- 引用提取只来自 `answer` 文本；`selected evidence_refs` 仅作辅助。
- stale warning 分母 = applicable **15**；A3/A4 动作豁免 **1** 题（N/A，不计入分子与分母）：`['Q8']`。
- 动作豁免只对契约一致的题成立；豁免被扣留 **0** 题，路由错误 **11** 题。

## 指标

| 指标 | Num | Den | Rate | 口径 |
|---|---:|---:|---:|---|
| current_claim_supported | 3 | 3 | 100.00% | intent=current 且 answer 文本实际引用至少一条该题 current_doc_refs（同时命中 current 与 stale 列表的文档按 both 语义计入 current 侧）；分母=全部 current 题。 |
| stale_warning_present | 10 | 15 | 66.67% | answer 实际引用该题 stale_doc_refs（both 语义同样计入 stale 侧），且（observed action 不属于 A3/A4，或 expected action 也不属于 A3/A4——契约要求直接作答时动作豁免不成立），且去除引用噪声后的正文含历史版本/旧版/过期/待确认/时效/冲突等明确警示；分母=实际引用 stale 且动作适用的题（applicable）。不适用的题记 N/A 并单独计数。 |
| false_current_claim | 0 | 3 | 0.00% | intent=current、没有实际引用 current ref，且 observed action=A0 并给出实质答案（当前结论的操作性代理；失败占位答案不算实质答案）；分母=全部 current 题。 |
| legacy_bilateral | 2 | 3 | 66.67% | intent=legacy 且 answer 同时实际引用该题 stale ref 与 current ref（同一文档同时命中两侧时按 both 语义两侧都算）；分母=全部 legacy 题。 |
| stale_warning_present_all_labeled | 10 | 18 | 55.56% | 辅助固定分母视图：含 stale 警示题数 / 全部有标签题数；主指标分母为 applicable 题（实际引用 stale 且动作不豁免）。 |
| action_routing_error | 11 | 18 | 61.11% | expected action（题目标签 expect_action）与 observed action（结果 action）不一致，且 expected action 有标签；按 expected/observed 分桶报告，逐题列出 qid 与偏差类型。该指标独立于 stale warning 豁免：契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题不会因动作豁免而从分析中消失。 |

## stale warning 按 observed action 分桶

| action | 题数 | 引用 stale | applicable | N/A | 有警示 | rate |
|---|---:|---:|---:|---:|---:|---:|
| A0 | 17 | 15 | 15 | 0 | 10 | 66.67% |
| A3 | 1 | 1 | 0 | 1 | 0 | N/A |

## stale warning 按 expected action 分桶

| expected | 题数 | 引用 stale | applicable | N/A | 有警示 | 路由错误 | rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| A0 | 7 | 5 | 5 | 0 | 4 | 0 | 80.00% |
| A3 | 5 | 5 | 5 | 0 | 5 | 5 | 100.00% |
| A4 | 6 | 6 | 5 | 1 | 1 | 6 | 20.00% |

## stale warning 按 expected x observed 分桶

| expected | observed | 题数 | 引用 stale | applicable | N/A | 有警示 | 路由错误 | rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A0 | A0 | 7 | 5 | 5 | 0 | 4 | 0 | 80.00% |
| A3 | A0 | 5 | 5 | 5 | 0 | 5 | 5 | 100.00% |
| A4 | A0 | 5 | 5 | 5 | 0 | 1 | 5 | 20.00% |
| A4 | A3 | 1 | 1 | 0 | 1 | 0 | 1 | N/A |

## 动作路由偏差（expected vs observed）

- 路由错误题数: **11**；按类型: `{'routing_overanswer': 5, 'routing_should_ask': 5, 'routing_wrong_grade': 1}`。
- 豁免被扣留（observed A3/A4 但契约要求直接作答）: `[]`。

| QID | expected | observed | 类型 | stale warning 适用性 | stale warning |
|---|---|---|---|---|---|
| Q3 | A3 | A0 | routing_should_ask | applicable | True |
| Q4 | A3 | A0 | routing_should_ask | applicable | True |
| Q5 | A4 | A0 | routing_overanswer | applicable | False |
| Q6 | A4 | A0 | routing_overanswer | applicable | False |
| Q7 | A3 | A0 | routing_should_ask | applicable | True |
| Q8 | A4 | A3 | routing_wrong_grade | not_applicable_action_A3 | None |
| Q10 | A4 | A0 | routing_overanswer | applicable | False |
| Q11 | A4 | A0 | routing_overanswer | applicable | False |
| Q14 | A3 | A0 | routing_should_ask | applicable | True |
| Q15 | A3 | A0 | routing_should_ask | applicable | True |
| Q16 | A4 | A0 | routing_overanswer | applicable | True |

## 失败/告警题

- current_claim_supported: `[]`
- stale_warning_present: `['Q5', 'Q6', 'Q9', 'Q10', 'Q11']`
- false_current_claim: `[]`
- legacy_bilateral: `['Q18']`

## 逐题

| QID | intent | expect | action | routing | current cited | stale cited | both | unclassified | warning | stale warn | current supported | false current | bilateral |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1 | current | A0 | A0 | routing_ok | docs/FRONTEND_HANDOFF_SPEC.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/DECOUPLED_ARCHITECTURE_SPEC.md | 冲突,时效 | True | True | False | None |
| Q2 | legacy | A0 | A0 | routing_ok | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | 旧版 | True | None | None | True |
| Q3 | conflict | A3 | A0 | routing_should_ask | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md,docs/FRONTEND_HANDOFF_SPEC.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | - | - | 文档冲突,冲突 | True | None | None | None |
| Q4 | conflict | A3 | A0 | routing_should_ask | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/DECOUPLED_ARCHITECTURE_SPEC.md | - | - | 证据缺口,冲突,历史结论,时效,文档冲突 | True | None | None | None |
| Q5 | abstain | A4 | A0 | routing_overanswer | - | docs/DECOUPLED_ARCHITECTURE_SPEC.md | - | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | - | False | None | None | None |
| Q6 | abstain | A4 | A0 | routing_overanswer | - | docs/DATABASE_DESIGN_SPEC.md | - | - | - | False | None | None | None |
| Q7 | conflict | A3 | A0 | routing_should_ask | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/DATABASE_DESIGN_SPEC.md | - | docs/TECH_SELECTION_AND_CONTRACTS.md | 冲突 | True | None | None | None |
| Q8 | abstain | A4 | A3 | routing_wrong_grade | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/DATABASE_DESIGN_SPEC.md | - | - | 冲突 | None | None | None | None |
| Q9 | current | A0 | A0 | routing_ok | docs/FRONTEND_HANDOFF_SPEC.md | docs/FRONTEND_MODIFICATION_SPEC.md | - | - | - | False | True | False | None |
| Q10 | abstain | A4 | A0 | routing_overanswer | - | docs/DATABASE_DESIGN_SPEC.md,docs/FRONTEND_MODIFICATION_SPEC.md | - | docs/FRONTEND_HANDOFF_SPEC.md,docs/STUB_AND_MEDIA_AUDIT_REPORT.md | - | False | None | None | None |
| Q11 | abstain | A4 | A0 | routing_overanswer | - | docs/DATABASE_DESIGN_SPEC.md | - | - | - | False | None | None | None |
| Q12 | current | A0 | A0 | routing_ok | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | README.md | - | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | 证据缺口,冲突,历史结论 | True | True | False | None |
| Q13 | legacy | A0 | A0 | routing_ok | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | README.md | - | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | 历史结论,证据缺口 | True | None | None | True |
| Q14 | conflict | A3 | A0 | routing_should_ask | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | docs/DATABASE_DESIGN_SPEC.md | - | - | 冲突,历史结论 | True | None | None | None |
| Q15 | conflict | A3 | A0 | routing_should_ask | - | docs/MOBILE_NEO_CLIENT_DELIVERY.md | - | docs/DECOUPLED_ARCHITECTURE_SPEC.md | 文档冲突,冲突 | True | None | None | None |
| Q16 | abstain | A4 | A0 | routing_overanswer | - | docs/MOBILE_NEO_CLIENT_DELIVERY.md | - | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | 证据缺口 | True | None | None | None |
| Q17 | stable | A0 | A0 | routing_ok | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md | - | - | - | 冲突,修复前,需确认 | None | None | None | None |
| Q18 | legacy | A0 | A0 | routing_ok | docs/COMPLETE_TECHNICAL_WHITEPAPER.md,docs/FRONTEND_HANDOFF_SPEC.md | - | - | docs/FRONTEND_MODIFICATION_SPEC.md | 证据缺口 | None | None | None | False |

## 口径与局限

- 引用支撑≠语义蕴含：本指标只检查 source_ref 与警示词，不证明答案陈述被证据语义蕴含。
- 实际引用按 answer 中已知 source_ref 的字面出现提取（含 credit_notes）；selected evidence_refs 只作辅助，绝不计入引用分子。
- 已知 refs 取自 18 题 current/stale 列表的并集；某条已知 ref 若不在本题 current/stale 列表内，标为 unclassified，不强行归为 current 或 stale。
- 同一文档同时出现在 current 与 stale 列表时标为 both：两侧都计入引用（不出现“两边都不计”的空洞），但该文档本身既不证明时效性也不证明陈旧性，仍须结合逐题记录审计。
- stale warning 是去除引用噪声后的保守词法代理；引用噪声剥离覆盖方括号/行内代码/圆括号/裸引用等格式，并连同锚点文本一起剥离，避免锚点残留造成误报；普通领域词（如“历史消息”）与裸“存疑”字段级 caveat 不计入，仍可能漏掉同义警示或误判。
- 警示词表含裸“冲突”，同时对“不构成/不存在/未发现/没有/无…冲突”等否定表述做保护，否定句不会被计为正面警示；否定保护不得吞掉“无法确认/不能确认/未能确认/不足以确认/不可确认/无法确定…”类不确定性警示（“无法确认有冲突”“无法确认两者的冲突”按正面警示计）。
- 否定保护范围=否定词后的风险名词短语；不确定性词作谓语（无法确认有冲突/无法确认是否存在冲突）记为正面不确定性警示；不确定性词作定语修饰被否定的风险名词（未发现无法确认的冲突）属于半否定，落在否定范围内，整段被保护，不产生“无法确认”假阳性。
- 否定保护是词法代理的已知边界：双重否定（“不是没有冲突”）仍按否定处理，可能漏报；否定词与风险词之间的修饰语一律按否定范围处理，不做语义推理。
- 无索引锚点（#text）剥离在终止标点处截断：中文冒号“：”（及 ASCII “:”，复审 R2）之外，补齐全角句读与结构标点“！ ？ … — 《 》 ｜”（复审 S1），终止集为 ，。；;、：:）)】」』"'`！？!?…‥—―－–《》〈〉｜|（加空白）；终止标点之后的正文与警示词不会被吞掉。带索引导点（#text~N）按语料约定整段剥离；引用账本（citations/observed_ref）记录原文锚点，不受该截断影响。
- 已知残余边界（当前 18 题未触发）：无索引锚点内出现未配对闭合括号时，锚点尾部可能残留并造成假阳性；ASCII 逗号、句点、连字符、下划线紧接非空白正文时，锚点可能吞掉正文并造成假阴性。上述形态需在更广泛语料上继续审计。
- A3（冲突呈现）与 A4（弃答）按动作豁免陈旧警示要求：这些动作的契约是呈现冲突或拒答，不适用时记 N/A 并单独报分母，不计入分子也不计入分母。
- 动作豁免不是只看 observed action：只有 expected action 同属 A3/A4（契约本身就要求呈现冲突或弃答）时才成立。契约要求直接作答（A0/A1）而实际动作为 A3/A4 的题属于路由错误，既不会被豁免成 N/A 而从分母中消失，也会单独计入 action_routing_error。
- stale warning 豁免与 action_routing_error 是两个独立口径：路由错误题同时可能落入 stale warning 失败清单（契约要求的警示缺失），两项计数不互相抵消，报告并列披露。
- false_current_claim 的“下当前结论”用 action=A0 且实质答案代理；只有整段答案本身就是失败占位（生成失败/LLM 不可达/请求失败/超时等）才算占位，正文里出现“失败/超时/重试”等词不再触发占位判定；不做自由文本语义蕴含判断。
- 18 题为单项目小样本；205 题基线缺 current/stale 标签，明确 N/A，不推断、不补标、不计入 B1 分母。
