# pi combo 策略实验：预算 3 + 严格证据 + A3 双面（2026-12-05）

> generated_at：2026-12-05T11:34:53Z  
> 状态：**completed**  
> 样本：`erb_project_related_0379`、`erb_basic_0031`、`erb_conflicting_info_0429` × Mode A/B。

## 1. 组合策略

- query 上限 3、turns 上限 5；
- 只允许直接证据断言，禁止无依据背景/扩展；
- 复杂操作题保留步骤、安全门槛、验证与 artifacts/audit；
- 冲突/版本歧义必须双面呈现、明确未消解并请求确认；
- 覆盖后停止 query。

## 2. 五臂量化结果

| 臂 | fact | judge correct | arbitration | crosstalk | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 71.88% | 2/5 | 1/6 | 0 | 11.2k | 34.8s |
| pi-current | 76.04% | 1/2 | 4/6 | 0 | 146.8k | 45.7s |
| pi-budget3 | 79.17% | 0/2 | 4/6 | 2 | 30.3k | 35.5s |
| pi-strict | 59.38% | 2/3 | 3/6 | 2 | 33.9k | 27.4s |
| **pi-combo** | **63.54%** | **3/4** | **2/6** | **0** | **75.3k** | **32.5s** |

combo 在自动可判正确率、arbitration 和 crosstalk 上最好，但 fact coverage 低于 current/budget3，成本也高于两个轻量臂。

## 3. 人工复核

独立 critic 按同一 0–10 rubric 评分：

- Mode A：28/30。
  - `0379` 9/10；
  - `basic_0031` 9/10；
  - `conflict_0429` **10/10**。
- Mode B：20/30。
  - `0379` 8/10；
  - `basic_0031` 10/10；
  - `conflict_0429` **2/10**。
- 总体：48/60 = 8.0/10。

## 4. 关键发现

### A3 冲突题

- Mode A 已完全修复 strict 的回归：双方实质内容、source_ref、未消解状态、部署版本确认全部出现，JudgeV3 correct=1。
- Mode B 仍失败：3 次 query 全部 `project_id=github`，google_drive 的 post-merge 纠正文档 0 hit，第 4 次查询被预算拦截。
- 这不是 prompt 失效，而是**scope 固定 + query 预算**导致决定性证据未进入上下文。

### 复杂操作题 `0379`

- 两行人工 9/10、8/10，操作安全与引用保真较好。
- 仍缺完整 artifacts 文件名与 audit event 字段；Mode A 是检索缺口，Mode B 部分是证据已在场但未完整输出。
- 说明 combo prompt 能保住必要结构，但不能替代检索覆盖。

### 简单题

- 两行均 4/4 facts、JudgeV3 correct=1。
- 之前 Mode B 的“10 秒审计要求”没有再次出现。

## 5. 结论

1. combo 是目前最均衡的 pi 策略：自动判对 3/4、arbitration 2/6、crosstalk 0。
2. 但 combo 不是全面胜出：fact coverage 仍低于 current/budget3，token 仍约 baseline 的 6.7 倍。
3. 当前最大瓶颈已从 prompt 纪律转向**冲突题的多域检索覆盖**：Mode B 把 query 固定在单一 project_id，3 次预算内无法覆盖所有相关域。
4. 下一步不应继续加严 prompt，而应增加冲突题的多域检索策略，例如每个允许域至少一次 query，或对冲突题放宽到 2×域数预算。

## 6. 产物

- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison-v2.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON-V2.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring/pi-combo-mode*.judge.*`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
- `qaq-agent/bench-harness/pi-query-bench/score_combo.py`
