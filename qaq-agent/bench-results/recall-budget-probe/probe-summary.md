# 召回预算定向探针结果（2026-12-04）

> 状态：**completed；不推广候选，默认保持 k=6**  
> 范围：4 道硬核 project_related 题 × Mode A/B × 3 arms，共 24 组。  
> 配置：SSE、temperature=0、并发 2；只改最终证据预算/选择，不改召回、credit、路由、prompt 或 judge。  
> 分析口径：`probe-summary.json` schema v2；原始结果与 manifest 哈希已复核。

## 1. 数据卫生

| 指标 | baseline k=6 A/B | k=12 A/B | k=12 diverse A/B |
|---|---:|---:|---:|
| rows | 4/4 | 4/4 | 4/4 |
| error | 0/0 | 0/0 | 0/0 |
| length | 0/0 | 0/0 | 0/0 |
| 空答案 | 0/0 | 0/0 | 0/0 |
| judge missing | 0/0 | 0/0 | 0/0 |
| judge error | 0/0 | 0/0 | 0/0 |
| evidence truncated | 0/0 | 0/0 | 0/0 |
| judge-v3 arbitration | 2/2 | 3/2 | 2/2 |
| judge-v3 unsupported extra | 0/0 | 0/0 | 0/0 |

## 2. 答案质量与引用约束

| 指标 | baseline k=6 A/B | k=12 A/B | k=12 diverse A/B |
|---|---:|---:|---:|
| judge correct | 0/4 · 0/4 | 0/4 · 0/4 | 0/4 · 0/4 |
| machine_ok | 0/4 · 0/4 | 0/4 · 0/4 | 0/4 · 0/4 |
| ref_hit | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| ref_subset | 0/4 · 0/4 | **1/4 · 1/4** | 0/4 · 0/4 |
| ref_strict | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| B5 | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |
| IPU | 0 · 0 | 0 · 0 | 0 · 0 |
| action_correct | 4/4 · 4/4 | 4/4 · 4/4 | 4/4 · 4/4 |

- 4 题全部 `judge.correct=0`、`machine_ok=false`，因此答案正确率主判据在本题集上无法区分三臂。
- `project_related` 的 `ref_strict` 实际走 `ref_hit`，恒为 4/4；真正有区分度的是 `ref_subset`。
- k=12 在 Mode A/B 均让 `0367` 的 `ref_subset` false→true；diverse 又回落到 false。

## 3. 配对逐题差分

| 候选 / Mode | judge W/L/T | machine W/L/T | ref_subset W/L/T | crosstalk W/L/T |
|---|---:|---:|---:|---:|
| k=12 / A | 0/0/4 | 0/0/4 | **1/0/3** | 0/0/4 |
| k=12 / B | 0/0/4 | 0/0/4 | **1/0/3** | 0/0/4 |
| diverse / A | 0/0/4 | 0/0/4 | 0/0/4 | **0/1/3** |
| diverse / B | 0/0/4 | 0/0/4 | 0/0/4 | 0/0/4 |

- k=12 的唯一引用约束收益是 `0367 ref_subset` 转正。
- diverse 在 Mode A 让 `0379` 新增 crosstalk，触发硬护栏。

## 4. GT 文档覆盖

| Mode | qid | GT 总数 | k=6 | k=12 | k=12 diverse |
|---|---|---:|---:|---:|---:|
| A | `erb_project_related_0365` | 9 | 2 | 4 | 4 |
| A | `erb_project_related_0367` | 9 | 3 | 5 | 7 |
| A | `erb_project_related_0379` | 8 | 2 | 5 | 7 |
| A | `erb_project_related_0353` | 2 | 1 | 1 | 1 |
| B | `erb_project_related_0365` | 9 | 1 | 4 | 4 |
| B | `erb_project_related_0367` | 9 | 3 | 5 | 8 |
| B | `erb_project_related_0379` | 8 | 2 | 5 | 8 |
| B | `erb_project_related_0353` | 2 | 2 | 2 | 2 |

- k=12 明显提升 `0367/0379` 覆盖，符合漏斗审计预期。
- `0365` 即使 k=12/diverse 仍只有 4/9，确认不是单纯预算问题，需要查询分解或补充召回。
- `0353` Mode A 仍为 1/2，预算无效；Mode B 已 2/2，低 fact coverage 属于生成利用问题。

## 5. Fact coverage（judge-v3）

| Mode | k=6 | k=12 | k=12 diverse |
|---|---:|---:|---:|
| A | 4/66 | 8/66 | 18/66 |
| B | 5/66 | 12/66 | 17/66 |

配对看，k=12 在 A/B 各提升 2 题 fact coverage；diverse 在 A 提升 4 题、B 提升 3 题，但这是覆盖信号，不等于答案正确率。

## 6. 外域证据比例

| Mode | k=6 | k=12 | k=12 diverse |
|---|---:|---:|---:|
| A | 2/24（8.3%） | 7/48（14.6%） | **12/48（25.0%）** |
| B | 0/24（0%） | 0/48（0%） | 0/48（0%） |

- Mode A 的外域证据比例随预算扩大显著上升；diverse 的 25% 是比 crosstalk  citation 数更全面的风险信号。
- Mode B 本题集未出现外域证据。

## 7. 成本与延迟

| 指标 | k=6 A/B | k=12 A/B | k=12 diverse A/B |
|---|---:|---:|---:|
| total token p50 | 12,444 / 14,769 | 18,876 / 20,881 | 30,862 / 25,726 |
| total token p95 | 14,885 / 20,513 | 27,285 / 24,585 | 34,718 / 33,635 |
| latency p50 | 62.6s / 61.9s | 73.0s / 88.0s | 92.9s / 80.6s |
| latency p95 | 75.2s / 91.4s | 96.2s / 107.1s | 99.2s / 102.6s |
| cached tokens（已知求和） | 512 / 0 | 256 / 0 | 11,008 / 0 |
| cached tokens 未知行 | 0 / 1 | 0 / 1 | 0 / 1 |

- k=12 的 token p50 增加约 41%–52%，latency p50 增加约 17%–42%。
- diverse 的 token p50 增加约 74%–148%，latency p50 增加约 30%–49%。
- Mode B 的 `0353` 有 1 行 `cached_tokens=-1`，按未知处理，不纳入已知求和。

## 8. Baseline top-6 保留与替换

- k=12：Mode A/B 均保留 24/24 条 baseline top-6 refs，且逐题 `baseline top-6 ⊆ selected top-12` 全部为 true。
- k=12 diverse：Mode A 保留 19/24，Mode B 保留 18/24；被替换 refs 已逐题记录在结果 JSON 的 `selection_replaced_refs`。
- 三臂均满足 selected count ≤ budget，`selection_replaced_refs` / `selection_added_refs` 均为数组。

## 9. 证据边界

- 题集没有 current 引用标签，**无法计算 current citation recall**；本报告不伪造该指标。
- 4 题样本全部 judge/machine 判错，只能证明“覆盖/约束/成本”变化，不能证明答案正确率提升。
- `run-manifest.json` 记录 config/questions/results/evidence/judge 哈希，但**未记录 qaq-bench/qaq-judge-v3 二进制哈希**；严格复现仍缺二进制指纹。
- 选择器默认路径、NaN fuse 映射、A1→A0 元数据、gate=0 A2 策略归属等由 Go 单测与 critic 复审覆盖。

## 10. 判定

### budget_k12

- 主判据改善：GT document coverage、fact coverage、`0367 ref_subset`。
- 未改善：judge、machine_ok、ref_hit、ref_strict、B5、IPU、crosstalk、action_correct。
- 护栏：token/latency 明显上升；Mode A 外域证据比例 8.3%→14.6%。
- **结论：不推广到全局或动态 budget。** 可作为“复杂题覆盖 vs 成本”的负结果留档。

### budget_k12_diverse

- GT document coverage 与 fact coverage 进一步提升。
- 但丢失 k=12 的 `ref_subset` 收益，Mode A crosstalk 1→2、外域证据比例升至 25%，token/latency 更高，baseline top-6 保留率降至 79%/75%。
- **结论：不推广。** 文档多样性不能替代相关性、成本与串扰护栏。

### 0365 / 0353 专项结论

- `0365`：需要查询分解、补充召回或多子问题覆盖，不再继续加 k。
- `0353` Mode A：需要补召回；Mode B：需要生成利用/答案组织优化。

## 11. 最终决定

- 默认保持 `context_budget=6 + fuse_desc`。
- 本轮探针不进入生产配置，不改默认值。
- 结果作为交付材料中的“覆盖—约束—成本”权衡证据保留。

## 12. 产物

- `run-manifest.json`：24 组运行、配置与结果哈希。
- `probe-summary.json`：schema v2 机器可读指标，含 paired diff、P95、cached tokens、外域证据与证据边界。
- `baseline_k6-*.jsonl` / `budget_k12-*.jsonl` / `budget_k12_diverse-*.jsonl`：逐题结果。
- `*.evidence.jsonl` / `*.judge-v3.jsonl`：证据 sidecar 与 judge-v3 复评。
- `traces/`：逐题 trace。
