# G1 Phase 1 配对样本（2026-12-04）

> 规模：24 行（Mode A 11、Mode B 13）。  
> 设计：20 条 judge-v3 unsupported/meta 切片 + 4 条对照；gen-v2 与 gen-v4 同题、同检索/credit/路由、同 SSE 配置、temperature=0、并发 2。

## 切片

| 切片 | 数量 | 说明 |
|---|---:|---|
| unsupported_or_overreach | 16 | judge-v3 检出的真实问题或语义过度延伸 |
| meta_false_positive | 4 | `erb_metadata_0061`、`erb_constrained_0402`、`erb_constrained_0397`、`erb_metadata_0066` |
| control_negative | 2 | `erb_semantic_0292`、`erb_metadata_0014` |
| control_a3 | 1 | `erb_conflicting_info_0429` |
| control_global | 1 | `sup_007`，合理 global 例外引用 |

## 运行口径

- 基线：`config-step-128k-sse.toml`，gen-v2。
- 候选：`config-gen-v4-g1.toml`，gen-v4。
- 输出目录：`bench-results/generation-tuning/gen-v4-g1/`。
- 每题保留 result JSONL 与 trace；候选不覆盖 G0。
- Phase 1 通过后才进入 205 题 Mode A/B + gov + 反馈 + B1/B2 + judge-v3 全量回归。
