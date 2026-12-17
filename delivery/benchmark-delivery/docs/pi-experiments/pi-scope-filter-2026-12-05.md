# pi Mode A hit-side scope 过滤实验（2026-12-05）

> generated_at：2026-12-05T13:06:13Z  
> 状态：**completed**（v4/v5 与两轮 critic 已收口；v2 可作为候选合入，但保留 `0379` 仲裁与 Mode A 回归项）  
> 策略：combo prompt + Mode B 多域 fan-out + 所有 query 的 hit-side scope 过滤；保留 `global`，仅允许 `allowed_project_ids`。

## 1. 实验设置

- 样本：`erb_project_related_0379`、`erb_basic_0031`、`erb_conflicting_info_0429` × Mode A/B。
- v4 臂：`pi-combo-multidomain-scope`；修复后 v2 臂：`pi-combo-multidomain-scope-v2`。
- 对照：`pi-combo-multidomain`（canonical v3）。
- 模型与预算：`step-5-preview`、effort=max、context=1M、max output=128K、temperature=0、SSE、query≤3、turns≤5。
- 过滤位置：`query-tool.mjs` 在 backend response 返回后、compact/raw 返回模型前按 allowed domains 过滤；global 保留。
- 统计口径：`evidence_scope.out_of_domain_refs` 与 citation crosstalk 分开记录。

## 2. 实现与测试

- [fact] `query-tool.mjs` 新增 `applyScopeFilter`：raw/compact 两条路径都过滤，过滤发生在 top-6 compact 之前。
- [fact] `run-bench.mjs` 新增 `evidence_scope`：记录允许域、global 数、外域证据数、外域率与被过滤 hit 数；citations 保留 project/scope 元数据。
- [fact] `score_variants.py` / `score_combo.py` 新增 evidence crosstalk，与 citation crosstalk 分列。
- [fact] `query-tool.test.mjs` 5/5 通过：外域过滤、global 保留、raw=true 过滤、显式外域 project_id 拒绝、空 allowlist fail-closed、fan-out raw 统计。
- [fact] 真实后端集成验证通过：单域空 `project_id` 过滤 28 条外域 hit；raw 空 `project_id` 过滤 23 条外域 hit。
- [fact] `node --check run-bench.mjs`、`node --check query-tool.mjs`、`python -m py_compile score_variants.py score_combo.py` 均通过。

## 3. 运行结果

| Mode | QID | 旧臂外域证据 | 新臂外域证据 | 新臂过滤 hit | 新臂 evidence refs | tokens | latency |
|---|---|---:|---:|---:|---:|---:|---:|
| A | `0379` | 1（gmail） | 0 | 0 | 18 | 29,834 | 46.6s |
| A | `0031` | 0 | 0 | 0 | 35 | 94,191 | 21.7s |
| A | `0429` | 2（linear） | 0 | 23 | 16 | 18,680 | 12.7s |
| B | `0379` | 0 | 0 | 0 | 37 | 107,443 | 87.2s |
| B | `0031` | 0 | 0 | 0 | 7 | 42,327 | 17.0s |
| B | `0429` | 0 | 0 | 0 | 76 | 136,773 | 33.4s |

- [fact] 6/6 行无运行错误、无空答案。
- [fact] 旧臂 Mode A evidence crosstalk=3、citation crosstalk=0；新臂两者均为 0。
- [fact] 过滤实际生效：Mode A 冲突题共过滤 23 条外域 hit；旧证据中的 `linear` 不再进入模型上下文。

## 4. JudgeV3 v4

| 臂 | fact | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | evidence refs | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pi-combo-multidomain | 73.96% | 3/4 | 3/4 | 2/6 | 0 | 3 | 16.0 | 66,888 | 37.7s |
| **pi-combo-multidomain-scope** | **71.88%** | **2/5** | **2/5** | **1/6** | **0** | **0** | **31.5** | **71,541** | **36.4s** |

- [fact] scope 过滤把 evidence crosstalk 3→0、arbitration 2/6→1/6；fact coverage 73.96%→71.88%，judge/content correct 3/4→2/5，tokens +7.0%，latency -3.3%。
- [fact] 冲突题 A/B 新臂均 7/8 facts；唯一失败项是 rubric 的“旧 PR 必须标为 outdated”。新答案按 A3 契约呈现“冲突未消解并请求确认”，没有擅自判定 supersede，因此该项是评分口径与动作语义的张力，不是 scope 泄漏。
- [fact] `0379` v4 Mode A 4/16、Mode B 5/16；artifacts/audit 名称实际已覆盖 `upgrade-plan.json`、audit event 与字段，真正缺的是域内 `pg_stat_activity` / `pg_terminate_backend`。

## 5. v4 答案复核

- [fact] Mode A/B 冲突题仍保留双方实质、source_ref、未消解状态与部署版本确认；scope 过滤没有破坏 A3 双面语义。
- [fact] Mode A/B 简单题仍覆盖 control-plane、CLI fallback、验证命令与预期 `local-only`。
- [fact] `0379` 的 artifacts/audit 名称并不缺；缺的是 Jira 事故文档后段的精确 DB 诊断/终止命令。

## 6. v4 阶段性结论

1. [fact] Mode A hit-side scope 过滤已消除本样本的 evidence 外域污染，且 citation crosstalk 保持 0。
2. [fact] scope 过滤与多域 fan-out 可并存：Mode B 冲突题保持双面呈现，Mode A 不再泄漏外域证据。
3. [fact] scope 过滤不解决域内深度：`0379` 仍缺精确 DB 命令，下一步需定向 section/evidence pack 或多窗口摘录。
4. [fact] v4 是“scope 卫生优先”的权衡：污染与 arbitration 下降，但 fact/judge 小幅回退、证据规模与 token 上升；不能据此替代 v3 成为全面更优臂。

## 7. 独立 critic 复审与修复

- [fact] critic 判定 scope 隔离路径无 P0；新臂 6/6 行零外域 evidence、零外域 citation。——来源：`agent-100`。
- [fact] critic 人工评分：A/B `0379` 6.5/7.5，A/B `0031` 9.0/9.5，A/B `0429` 6.5/7.0，总体 **46/60**。
- [fact] P1-1 空 allowlist fail-open 属实，已修复：`createQueryTool` / `callQuery` 在空 allowlist 时于后端调用前抛错。
- [fact] P1-2 域内 gold 证据丢失属实。将 `scope_filter`、`raw_response_bytes`、`allowed_project_ids` 移出模型可见 payload 后，v2 Mode B `0379` 恢复精确 DB 命令；Mode A 仍未恢复。
- [correction] critic 的 P1-3“旧臂比新臂晚 10 分钟”不成立。
  - 新证据：新臂 manifest `13:06:13Z`，旧臂 `12:16:36Z`；旧臂更早。两边 `db_entries_sha256` 均为 `1ba3ba0f…1011d27`，questions hash 相同。
  - 新结论：时间顺序与语料快照一致；n=3 与同模型自评仍有噪声，但不能归因于旧臂更晚跑。
- [fact] P2 已修：fan-out `returned_hits` 改为合并后模型可见数；global 按唯一 hit 计数；raw fan-out 保留 folded/pool_size/correlation_ids；新增 `unretrieved_refs`；真实后端验证单域空 project 过滤 28 条、raw 空 project 过滤 23 条。

## 8. 修复后 v2 聚焦复跑

| Mode | QID | evidence refs | 外域证据 | 未检索引用 | tokens | latency |
|---|---|---:|---:|---:|---:|---:|
| A | `0379` | 12 | 0 | 0 | 40,239 | 57.9s |
| A | `0031` | 12 | 0 | 0 | 38,980 | 31.5s |
| A | `0429` | 11 | 0 | 0 | 16,993 | 15.4s |
| B | `0379` | 33 | 0 | 0 | 50,234 | 58.5s |
| B | `0031` | 12 | 0 | 0 | 38,804 | 15.6s |
| B | `0429` | 78 | 0 | 0 | 132,416 | 26.2s |

- [fact] v2 6/6 无运行错误；evidence/citation crosstalk 均为 0；`unretrieved_refs` 均为 0。
- [fact] v2 Mode B `0379` 的 trace 与答案重新出现 `pg_stat_activity` / `pg_terminate_backend`，说明审计元数据进入模型可见 payload 确实改变了取数行为。
- [fact] v2 Mode A `0379` 仍缺精确命令：Jira 文档 7,482 字符，但 `query_term_window` 只返回 `[0,1200)`，精确命令位于后段；这是摘录窗口/章节深度问题，不是 scope 过滤。

### 8.1 JudgeV3 v5

| 臂 | fact | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | unretrieved refs | evidence refs | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pi-combo-multidomain | 73.96% | 3/4 | 3/4 | 2/6 | 0 | 3 | 0 | 16.0 | 66,888 | 37.7s |
| pi-combo-multidomain-scope | 71.88% | 2/5 | 2/5 | 1/6 | 0 | 0 | 0 | 31.5 | 71,541 | 36.4s |
| **pi-combo-multidomain-scope-v2** | **78.13%** | **4/4** | **4/4** | **2/6** | **0** | **0** | **0** | **26.3** | **52,944** | **34.2s** |

- [fact] v2 相比 v3：fact 73.96%→78.13%，judge/content correct 3/4→4/4，evidence crosstalk 3→0，tokens 66,888→52,944（-20.8%），latency 37.7s→34.2s。
- [fact] v2 冲突题 A/B 均 8/8、correct=1；简单题均 4/4、correct=1；`0379` A/B 为 5/16、6/16，仍各 1 条 arbitration。
- [fact] v2 的 6 行 `unretrieved_refs` 均为 0，没有出现答案引用未检索证据的计数。

## 9. v2 critic 复审

- [fact] v2 critic 判定“比 v1 更可合入”，无 P0；P1-1 fail-open 已彻底修复，P2-5/P2-6 已修复。
- [fact] v2 人工评分：A/B `0379` 6.5/8.0，A/B `0031` 9.0/9.5，A/B `0429` 8.0/8.5，总体 **49.5/60**。
- [fact] Mode A `0379` 出现 v1→v2 回归：丢失 `upgrade-plan.json` 与 5 个 audit event 名；原因是 payload 净化改变取数后，唯一承载 canonical 命名的域内文档未进入 evidence。Mode B 仍保留。
- [fact] Mode A `0379` 仍缺 `pg_stat_activity` / `pg_terminate_backend`；Mode B 已恢复。
- [fact] judge/content 4/4 的分母是 4，两条 `0379` 仍在 arbitration；不能表述为“v2 正确率 100%”。
- [fact] 对照可比性已确认：三臂 `db_entries_sha256`、questions hash、judge pin 一致；critic 撤回“旧臂更晚跑”的结论。
- [open] 遗留 P2：`domain_queries[].raw_response_bytes` 仍模型可见；`answer_refs` 只认反引号；`unretrieved_refs` 仅 v2 有真值；空 `project_domain` 会中断整轮；global 仍缺真实集成种子。

## 10. 当前结论

1. [fact] scope 过滤已消除污染，fail-open 与关键统计问题已修复。
2. [fact] v2 是当前最佳候选臂，但不是无条件最优：两条 `0379` 仍仲裁，Mode A 存在 artifact 命名回归。
3. [decision] v2 可作为候选合入，但交付叙事必须写清“4/4 是已裁决子集，不能表述为 100% 正确率”。
4. [decision] 下一步做 `0379` 的多窗口摘录或 Auditing/supportability evidence pack，同时修复 Mode A artifact 命名回归。
5. [open] 最终回归 r2 仍未启动。

## 11. 产物

- `qaq-agent/bench-harness/pi-query-bench/query-tool.mjs`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
- `qaq-agent/bench-harness/pi-query-bench/query-tool.test.mjs`
- `qaq-agent/bench-harness/pi-query-bench/score_variants.py`
- `qaq-agent/bench-harness/pi-query-bench/score_combo.py`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-modeA/B.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/requests/pi-combo-multidomain-scope/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring-scope-filter/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-v2-modeA/B.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/requests/pi-combo-multidomain-scope-v2/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring-scope-v2/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison-v5.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON-V5.md`
