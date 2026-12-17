# B2 答案支撑度评测（205 题 baseline run3）

- generated_at: `2026-12-03T15:48:16.273611Z`
- 数据: `full-enhanced-modeA.jsonl` / `full-enhanced-modeB.jsonl`；GT 来自 `bench-questions-v0.jsonl`。
- 家族: `bench.db` alias/duplicate 连通分量；同文档锚点严格优先，strict miss 后才走同族回退。

> **引用支撑≠语义蕴含。** 本报告是 judge verdict 与 citation 记账的交叉视图，不是逐句 NLI 或人工语义标注。

## ModeA

- 覆盖: 205 题；有 GT 164，无 GT 41；facts 970。
- 字段: citations 缺失 0；evidence_refs 缺失 6；空/缺 facts 25。

### Question-level

| 状态 | Count | /全部205 | /可判定 |
|---|---:|---:|---:|
| fully_supported | 57 | 27.80% | 38.00% |
| partially_supported | 47 | 22.93% | 31.33% |
| unsupported | 46 | 22.44% | 30.67% |
| unjudgeable | 55 | 26.83% | N/A |

### Fact-level

| 状态 | Count | /全部facts |
|---|---:|---:|
| supported | 565 | 58.25% |
| unsupported_citation | 11 | 1.13% |
| contradicted | 344 | 35.46% |
| unjudgeable | 50 | 5.15% |

### GT / B5 / ref 交叉

- GT cited（合并引用）: **133**（仅结构化 citations: **133**）；GT present: **136**；presence unknown: **3**；在场未用: **3**。
- B5: **77/133 = 57.89%**。
- B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **43**；按归档语义复算 = **62**（一致=False）；家族口径 A0 bucket `b5_legacy_bucket` = **72**。两者口径不同，不可互换。
- 差异分解（归档 → 去掉 route_ok 优先级 → 家族匹配 → 再要求 GT 在场）：**62 → 70 → 72 → 72**。
- B5 by question status: `{'fully_supported': 8, 'partially_supported': 47, 'unsupported': 17, 'unjudgeable': 5}`。
- machine GT ref_hit: archived **111** vs recomputed **111**；mismatch **0**。
- machine GT ref_strict: archived **107** vs recomputed **107**；mismatch **0**。
- 合并答案文本引用后的 ref_hit/ref_strict true: **111** / **107**（仅记账口径变化，非语义蕴含）。

## ModeB

- 覆盖: 205 题；有 GT 164，无 GT 41；facts 970。
- 字段: citations 缺失 0；evidence_refs 缺失 34；空/缺 facts 25。

### Question-level

| 状态 | Count | /全部205 | /可判定 |
|---|---:|---:|---:|
| fully_supported | 64 | 31.22% | 42.67% |
| partially_supported | 45 | 21.95% | 30.00% |
| unsupported | 41 | 20.00% | 27.33% |
| unjudgeable | 55 | 26.83% | N/A |

### Fact-level

| 状态 | Count | /全部facts |
|---|---:|---:|
| supported | 562 | 57.94% |
| unsupported_citation | 4 | 0.41% |
| contradicted | 354 | 36.49% |
| unjudgeable | 50 | 5.15% |

### GT / B5 / ref 交叉

- GT cited（合并引用）: **148**（仅结构化 citations: **148**）；GT present: **149**；presence unknown: **0**；在场未用: **1**。
- B5: **84/148 = 56.76%**。
- B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **41**；按归档语义复算 = **62**（一致=False）；家族口径 A0 bucket `b5_legacy_bucket` = **80**。两者口径不同，不可互换。
- 差异分解（归档 → 去掉 route_ok 优先级 → 家族匹配 → 再要求 GT 在场）：**62 → 75 → 80 → 80**。
- B5 by question status: `{'fully_supported': 10, 'partially_supported': 45, 'unsupported': 25, 'unjudgeable': 4}`。
- machine GT ref_hit: archived **123** vs recomputed **123**；mismatch **0**。
- machine GT ref_strict: archived **121** vs recomputed **121**；mismatch **0**。
- 合并答案文本引用后的 ref_hit/ref_strict true: **123** / **121**（仅记账口径变化，非语义蕴含）。

## Mode B − Mode A（描述性）

- question_count_delta_B_minus_A: `{'fully_supported': 7, 'partially_supported': -2, 'unsupported': -5, 'unjudgeable': 0}`
- fact_count_delta_B_minus_A: `{'supported': -3, 'unsupported_citation': -7, 'contradicted': 10, 'unjudgeable': 0}`
- b5_delta_B_minus_A: `7`
- recomputed_ref_strict_true_delta_B_minus_A: `14`

## 口径与局限

- 引用支撑≠语义蕴含：supported 只表示 judge 判该 fact 正确且答案记录了 GT citation，不证明该 citation 在语义上蕴含该 fact；从答案文本提取 SourceRef 也只是字面引用记账，不构成语义蕴含证据。
- 答案文本 SourceRef 合并：结构化 citations 之外，另从 answer 文本中提取题集已知的 SourceRef（文档路径+可选锚点）并入引用账本；文本提及不等于证据支撑（例如“该文档不应作为依据”也会被记为提及），故同时保留 gt_cited_structured_only 供对照。
- judge.facts 没有 fact→citation 对齐字段，因此 fact-level 使用题级“任一 GT citation”代理；同题不同 fact 会共享同一引用支撑信号。fact 分母只含实际观察到的 judge.facts；空 facts 不伪造 fact 行，题级记 unjudgeable。
- judge-v1 是同一模型族自评（temperature=0）；verdict=0 在原 prompt 中包含未覆盖、矛盾或编造，本报告按需求沿用 contradicted 标签，但不等同于严格的逻辑矛盾。
- unsupported_citation 的精确含义是“合并后的引用里没有记录到 GT citation”；答案仍可能引用了非 GT 证据。
- 无 expect_refs 的 41 题没有 GT 引用真值，fact/question 均记 unjudgeable，不强行判 unsupported。
- 家族匹配完整复刻 Go：同文档锚点严格优先；只有严格未命中才允许 alias/duplicate 同族文档回退，因此跨文档家族回退本身不保留锚点约束；conflict/supersede 不并入家族。
- evidence_refs 字段缺失时 GT 在场为 unknown，不能断言 B5；citations 字段缺失时没有结构化引用记录，verdict=1 记 unsupported_citation（答案文本引用仍会计入合并账本）。
- metrics.ref_hit/ref_strict 保留归档值并与当前 bench.db 家族口径复算值交叉核对；复算不写回原始结果。
- B5 主口径按需求只要求 GT 在场、引 GT、judge 错，不附加 A0；旧 B5 bucket 的 A0 条件另列，避免混淆。
- b5_legacy_bucket 与归档 43/41 不是同一指标：口径差异（path 级 vs 家族匹配、route_ok 优先级、GT 在场要求）逐项列在 b5_legacy_compat；不得把 43/41 写成 52/49，也不得把 52/49 说成归档值。
- question-level 只聚合 judge.facts，不直接使用 judge.correct；因此 fully_supported 仍可能与 judge.correct=0/B5 共存（ModeB 有 1 题），表示要点级支撑与整体判错并存。
