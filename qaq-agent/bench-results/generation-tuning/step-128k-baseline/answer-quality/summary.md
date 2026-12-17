# Answer-quality evaluation summary

- generated_at: `2026-12-03T15:48:16.273611Z`
- 范围: 只读离线分析；未改生产代码、未改原始结果、未调用 LLM。

## B1 current/stale（gov-bench-v2 18 题）

- 205 题基线缺标签: **205 N/A**。
- stale warning 分母 = applicable **15**；A3/A4 豁免 **1** 题记 N/A。
- 动作豁免只对契约一致（expected 同属 A3/A4）的题成立；豁免被扣留 **0** 题；expected vs observed 路由错误 **11** 题。
| 指标 | Num | Den | Rate |
|---|---:|---:|---:|
| current_claim_supported | 2 | 3 | 66.67% |
| stale_warning_present | 10 | 15 | 66.67% |
| false_current_claim | 1 | 3 | 33.33% |
| legacy_bilateral | 2 | 3 | 66.67% |
| action_routing_error | 11 | 18 | 61.11% |

## B2 答案支撑度（205 题 baseline；本次输入见 b2-summary.json provenance）

- ModeA: fully **57**, partially **47**, unsupported **46**, unjudgeable **55**； B5 **77/133 = 57.89%**。
  - B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **43**（按归档语义复算 = **62**，一致=False）；家族口径 `b5_legacy_bucket` = **72**。两者口径不同，不可互换。
- ModeB: fully **64**, partially **45**, unsupported **41**, unjudgeable **55**； B5 **84/148 = 56.76%**。
  - B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **41**（按归档语义复算 = **62**，一致=False）；家族口径 `b5_legacy_bucket` = **80**。两者口径不同，不可互换。

## 必读口径

- **引用支撑≠语义蕴含**；B2 fact-level 使用题级任一 GT citation 代理，没有 fact→citation 对齐。
- B2 引用记账 = 结构化 citations + 答案文本中提取的已知 SourceRef（合并）；文本提及仍是字面引用，不是语义蕴含。
- B1 warning 是词法信号（含裸“冲突”，并对否定表述做保护）；否定保护不吞掉“无法确认”类警示。
- B1 否定保护采用半否定语义：不确定性词作谓语（无法确认有冲突）记正面警示；不确定性词作定语修饰被否定的风险名词（未发现无法确认的冲突）落在否定范围内，不产生假阳性。
- B1 无索引锚点剥离在终止标点处截断（中文/ASCII 冒号 + 全角 ！ ？ … — 《 》 ｜ 等），终止标点后的正文与警示词不会被吞掉；引用账本不受影响。
- B1 A3/A4 动作豁免陈旧警示只对契约一致（expected 同属 A3/A4）的题成立；契约要求直接作答而实际 A3/A4 的题不豁免，另计路由错误（expected/observed 分桶）。
- B1 false current 的“当前结论”以 A0 实质答案为操作性代理；只有整段是失败占位才算占位。
- 同一文档同时在 current/stale 列表时按 both 语义两侧都计入，不出现“两边都不计”。
- B2 无 GT refs 的题记 unjudgeable；evidence_refs 缺失时 GT 在场为 unknown。
- 详见 `b1-summary.md` 与 `b2-summary.md`；逐题与 fact 原始判定字段均留在同目录。
