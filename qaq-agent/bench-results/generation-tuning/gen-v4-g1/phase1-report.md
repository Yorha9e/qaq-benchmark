# G1 Phase 1 结果：gen-v4 未通过，停止 Phase 2

> 状态：**`stopped_phase1`**  
> 决定：保持 gen-v2 默认；gen-v4 作为负结果候选留档，不进入全量回归。

## 1. 运行口径

- 24 行配对样本：Mode A 11、Mode B 13。
- gen-v2 与 gen-v4 的 evidence_refs、signals、action、answer_credit 完全一致。
- 四组生成均 error=0、length=0、judge missing=0。
- judge-v3 同口径复评，证据上限 120000，0 truncated。

## 2. 总体

| 指标 | gen-v2 | gen-v4 |
|---|---:|---:|
| supported_extra claims | 199 | 211 |
| unsupported_extra claims | 12 | 13 |
| unverifiable_extra claims | 24 | 16 |
| arbitration rows | 14 | 12 |
| rows with unsupported | 9 | 8 |

主判据 unsupported **未下降**（12→13），触发停止条件。

## 3. 分切片

### unsupported / overreach

| Mode | gen-v2 unsupported | gen-v4 unsupported | gen-v2 supported | gen-v4 supported |
|---|---:|---:|---:|---:|
| A | 5 | 7 | 87 | 83 |
| B | 7 | 6 | 63 | 79 |

- Mode A 表面退化：unsupported 5→7，但增量全部来自 `sup_010` 同答案的 judge 抽取噪声（1→3）；真实退化是 supported 87→83。
- Mode B 改善：unsupported 7→6、supported 63→79。
- 5 条 `sup_*` A3 模板题在 gen-v2/gen-v4 下答案逐字相同，judge-v3 计数仍变化；后续 prompt effect 分析必须排除这类模板噪声。

### meta false positive

- 4 条 meta 切片均未出现 unsupported；gen-v4 没有把误报变成真错。
- supported 基本持平（A 3→3，B 31→30）。

### 对照

- negative/abstention：supported 7→12，unsupported 保持 0，细节更完整。
- 合理 global：supported 3→4，arbitration 1→0，保留合理引用。
- **A3 对照：supported 5→0**，正确证据支持细节被删除，触发独立停止条件。

## 4. 其他护栏

- crosstalk questions：A 2→2、B 1→1；citations A 3→2、B 1→1。
- escalation_ok：A 10→10、B 11→11。
- judge-v2 correct：A 2→1、B 1→1；machine_ok A 1→0、B 0→0。
- token/latency 有所下降，但不能抵消主判据与 A3 细节退化。

## 5. 结论

- 根因修正：gen-v4 的真实问题是**支持细节过度删除**（`erb_basic_0054` 15→9、`erb_high_level_0477` 7→5、A3 对照 5→0）；Mode A unsupported 上升主要来自 A3 模板同答案的 judge 抽取噪声。
- 按 `BUILD-CONTRACT-G1.md` 停止条件，不进入 Phase 2。
- 保留 gen-v2 为默认；gen-v4 产物作为负结果留档。
- G1 不再继续堆 prompt 约束，降级为后续 shadow 断言审计或生成后 claim→evidence 核验；若未来重做，只约束 negative/abstention/background，并排除 A3 模板噪声。
- 当前优先进入 G2 证据顺序分层抽样；契约待用户确认。
- 在用户确认前不修改 prompt、不重跑全量。
