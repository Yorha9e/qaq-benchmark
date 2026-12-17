# GEN-META-1 R2 收口摘要（2026-12-05）

> 状态：**completed_negative**  
> 运行任务：`bash-6pnq2jqd`（run label `r2-final`）  
> 结论：`meta_header` 与 `meta_role` 均不推广；默认保持 baseline L4，生成侧附加实验收口。

## 1. 数据卫生

- 24 题 Mode B × 3 arms，共 72 次生成；三臂各 24 行。
- 三臂均：0 error、0 length、0 空答案、0 judge missing、0 judge error、0 evidence truncated。
- 三臂 judge-v3 均为 21 条可判 + 3 条预期 `no_evidence`。
- 三臂 `evidence_refs`、`action`、`answer_credit` 逐题配对完全一致。
- 所有实际生成行均为 `saw_done=true`、`close_reason=done_eof`；`SourceRef:` 格式漂移 0。
- 每臂 2 条 token=0 对应无生成动作行，不是采集失败。

## 2. 主指标

| 指标 | baseline | meta_header | meta_role |
|---|---:|---:|---:|
| fact coverage | 62/186 = 33.33% | 67/186 = 36.02% | 63/186 = 33.87% |
| B5 | 12/18 = 66.67% | 12/18 = 66.67% | 10/18 = 55.56% |
| ref_strict | 15/16 = 93.75% | 15/16 = 93.75% | 15/16 = 93.75% |
| supported_extra | 233 | 233 | 189 |
| crosstalk questions / citations | 2 / 2 | 2 / 2 | 2 / 2 |
| IPU | 0/20 | 0/20 | 0/20 |
| content_correct | 7/21 = 33.33% | 8/21 = 38.10% | 8/21 = 38.10% |
| action_correct | 17/24 = 70.83% | 17/24 = 70.83% | 17/24 = 70.83% |
| token p50 / max | 7,577 / 17,846 | 8,664.5 / 25,599 | 8,005 / 15,203 |
| latency p50 / max | 30,856 / 102,745 ms | 33,685 / 177,573 ms | 28,002 / 89,299 ms |

## 3. 判定

### meta_header

- 主判据仅 fact coverage 改善 1 项，未达到“至少 2 项改善”。
- token max +43.4%（>25% 护栏）；latency max +72.8%（>25% 护栏）。
- **decision=stop**。

### meta_role

- fact coverage 与 B5 两项主判据改善。
- 但 supported_extra 从 233 降至 189；A3/global supported_extra 从 18 降至 17，触发支持细节保留护栏。
- **decision=stop**。

## 4. 结论

- 两个候选均不进入全量回归，默认 L4 保持 `baseline`。
- 按施工契约，GEN-META 判负后不再开新的生成侧附加实验。
- R1 invalid 与首轮 R2 半成品继续封存，不进入本摘要数字。
- 最终回归 r2 仍待用户确认；GEN-META R2 不替代最终回归。

## 5. 产物

- `probe-summary.json`：完整机器可读指标与逐题 paired diff。
- `run-manifest.json`：配置、题集、二进制、脚本、结果、evidence、judge 与 DB 哈希。
- `baseline-modeB.*`、`meta_header-modeB.*`、`meta_role-modeB.*`：三臂原始结果、evidence、judge-v3 与日志。
- `traces/gen-meta-*-r2-final/`：三臂逐题 trace。
