# pi 多域检索实验：冲突题修复与剩余边界（2026-12-05）

> generated_at：2026-12-05T12:23:52Z  
> 状态：**completed**  
> 策略：combo prompt + Mode B 多域 fan-out；query 留空时对每个 allowed_project_id 各检索一次并合并去重。

## 1. 实验设置

- 样本：`erb_project_related_0379`、`erb_basic_0031`、`erb_conflicting_info_0429` × Mode A/B。
- 对照：同题 baseline、pi-current、pi-budget3、pi-strict、pi-combo、pi-combo-multidomain。
- 多域臂：combo prompt、query 上限 3、turns 上限 5。
- 修复：单域 question 在多域策略下必须显式使用唯一允许域，不能退化成全域检索。

## 2. 六臂量化结果

| 臂 | fact | judge correct | arbitration | crosstalk | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 71.88% | 2/5 | 1/6 | 0 | 11.2k | 34.8s |
| pi-current | 76.04% | 1/2 | 4/6 | 0 | 146.8k | 45.7s |
| pi-budget3 | 79.17% | 0/2 | 4/6 | 2 | 30.3k | 35.5s |
| pi-strict | 59.38% | 2/3 | 3/6 | 2 | 33.9k | 27.4s |
| pi-combo | 63.54% | 3/4 | 2/6 | 0 | 75.3k | 32.5s |
| **pi-combo-multidomain** | **73.96%** | **3/4** | **2/6** | **0** | **66.9k** | **37.7s** |

多域臂相比单域 combo：fact 63.54%→73.96%，tokens 75.3k→66.9k，arbitration 维持 2/6，crosstalk 维持 0。

## 3. 人工复核

独立 critic 对修复后 6 个答案评分：

- Mode A：26/30。
- Mode B：27/30。
- 总体：**53/60 = 8.83/10**，6/6 pass。
- 相比单域 combo 的 48/60，提升主要来自 Mode B 冲突题 **2/10 → 10/10**。

## 4. 冲突题：多域检索决定性修复

### 修复前

- Mode B 的 3 次 query 全部 `project_id=github`；
- google_drive post-merge 文档 0 hit；
- 答案只讲旧 PR 的 opt-in 行为；
- JudgeV3 2/8 facts，人工 2/10。

### 修复后

- 每次 query 同时检索 `github` 与 `google_drive`；
- 决定性 post-merge 文档进入 evidence；
- 答案完整呈现双方实质、source_ref、未消解状态与部署版本确认；
- JudgeV3 **8/8 facts、correct=1、无 arbitration**；
- 人工 **10/10**。

这支持用户的判断：**A3 冲突题的生成侧缺口，实际是检索覆盖缺口。**

## 5. 复杂题 `0379` 仍未解决

- Mode A 5/16 facts，Mode B 4/16 facts，均需 arbitration。
- 缺失主要集中在：
  - `plan.json`、`precheck-report.json`、`backup-report.json`、`upgrade-report.json`、`rollback-report.json`；
  - support bundle 与 upgrade trace；
  - 完整 audit event/field 枚举；
  - Mode B 缺 scale down control-plane 与 data-plane guard。
- 这些精确 artifact 名称在两种模式的 evidence sidecar 中都未出现，说明**不是继续加域能解决**，需要定向检索 Auditing/supportability section 或增加 evidence pack 工具。

## 6. 新发现的工程边界

1. **单域 scope bug 已修复**：多域策略下唯一允许域会显式过滤，不再全域泄漏。
2. **Mode A 仍未做 hit-side scope 过滤**：evidence_refs 仍可能含外域文档；当前 crosstalk=0 只统计最终 citations，看不见上下文污染。
3. **多域 fan-out 增加广度，不增加深度**：每域仍只返回前 6 条，3 次 query 可能不足以覆盖深层 audit section。
4. **JudgeV3 同模型自评 + arbitration**：3/6 行仍无法自动判对，量化结果只能作方向信号。

## 7. 结论

- 多域检索是当前最明确有效的修复：它把 Mode B 冲突题从错误单面回答变成正确双面确认。
- 用户的判断在冲突/A3 场景成立：所谓生成侧问题，很大一部分是决定性证据未进入上下文。
- 但不能推广到所有复杂题：`0379` 的 artifacts/audit 缺口需要定向证据检索，不是简单多域。
- 下一步应做两件事：
  1. 对 Mode A 也启用 hit-side scope 过滤；
  2. 为复杂操作题增加 Auditing/supportability section 的定向 query 或 evidence pack。

## 8. 产物

- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison-v3.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON-V3.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring-scope-fix/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/requests/pi-combo-multidomain/`
- `qaq-agent/bench-harness/pi-query-bench/query-tool.mjs`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
