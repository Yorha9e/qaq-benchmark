# pi 0379 深度证据包实验（2026-12-05）

> generated_at：2026-12-05T13:45:51Z  
> 状态：**completed**（v3/v6/v7 与 critic 已收口；泛化 v5 作为功能候选保留，单次结果不用于选臂）  
> 目标：修复 v2 Mode A `0379` 的精确 DB 命令缺口与 artifact 命名回归，不修改 prompt、不扩大样本。

## 1. 问题定位

- v2 Mode A `0379` 的 Jira 文档长 7,482 字符，`query_term_window` 只返回 `[0,1200)`；`pg_stat_activity` / `pg_terminate_backend` 位于后段。
- v2 Mode A 的 broad query 中，`confluence/dsid_d64cf51ff…#Auditability and artifacts~28` 排第 18，未进入 top-6；该文档是 `upgrade-plan.json` 与 5 个 audit event 名的唯一承载处。
- 定向查询可稳定取到两类证据，因此问题在“复杂题的证据选择/摘录策略”，不在模型生成或 scope 过滤。

## 2. 实现

- [fact] 新增 `deepEvidenceIntent(query)`：仅当 query 同时具有 artifact/audit/change-management 与 operator/recover/rollback/migration/postgres 意图时启用深度证据包。
- [fact] 新增 `selectDeepHits`：保留 top-6，并最多补 2 条 audit/artifact section hit、2 条命令信号 hit；仍按原始排名输出。
- [fact] `relevantExcerpt` 新增第二窗口：除 query-term 最佳窗口外，如果全文命中命令信号（`pg_stat_activity`、`pg_terminate_backend`、`kubectl exec`、`psql -c`、rollback 命令等），追加命令所在窗口。
- [fact] 每个 hit 记录 `excerpt_windows` 与 `excerpt_strategy`，可审计窗口来源。
- [fact] scope 过滤仍在证据选择之前执行，深度证据包不会重新引入外域 hit。
- [fact] 未修改 system prompt、user prompt、模型参数或生产默认链路。

## 3. 测试

- [fact] `query-tool.test.mjs` 6/6 通过，新增“复杂操作/审计题补 section 证据与命令窗口”用例。
- [fact] 真实后端 broad query 验证：返回 8 条命中；Jira 为 `query_term_window+signal_window`，含 `pg_stat_activity` / `pg_terminate_backend`；`Auditability and artifacts` 文档进入结果，含 `upgrade-plan.json` 与 5 个 audit event。
- [fact] `node --check query-tool.mjs`、`node --check run-bench.mjs` 通过。

## 4. v3 运行结果

| Mode | QID | evidence refs | 外域证据 | 未检索引用 | tokens | latency |
|---|---|---:|---:|---:|---:|---:|
| A | `0379` | 16 | 0 | 0 | 32,891 | 91.0s |
| A | `0031` | 14 | 0 | 0 | 19,139 | 18.8s |
| A | `0429` | 12 | 0 | 0 | 15,926 | 15.7s |
| B | `0379` | 41 | 0 | 0 | 118,743 | 83.9s |
| B | `0031` | 16 | 0 | 0 | 38,597 | 19.2s |
| B | `0429` | 78 | 0 | 0 | 116,959 | 24.2s |

- [fact] 6/6 无运行错误；evidence/citation crosstalk 均为 0；`unretrieved_refs` 均为 0。
- [fact] Mode A/B `0379` 答案均覆盖：`pg_stat_activity`、`pg_terminate_backend`、`upgrade-plan.json`、`upgrade_started`、`precheck_passed`、`backup_completed`、`upgrade_completed`、`rollback_invoked`、plan ID + execution ID。
- [fact] Mode A 的 artifact 命名回归已修复；Mode B 保持原有覆盖。

## 5. JudgeV3 v6 与当前判断

| 臂 | fact | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | evidence refs | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pi-combo-multidomain-scope-v2 | 78.13% | 4/4 | 4/4 | 2/6 | 0 | 0 | 26.3 | 52,944 | 34.2s |
| **pi-combo-multidomain-scope-v3-deep** | **75.00%** | **3/3** | **3/3** | **3/6** | **0** | **0** | **29.5** | **57,043** | **42.1s** |

- [fact] v3 Mode A `0379` 5/16→6/16，但仍 arbitration；Mode B `0379` 6/16→4/16，仍 arbitration。
- [fact] v3 Mode A 冲突题 8/8 correct=1→7/8 arbitration；Mode B 冲突题保持 8/8 correct=1。
- [fact] v3 的 3 行自动可判行全部 correct，但分母从 4 降为 3；不能与 v2 的 4/4 直接比较。
- [fact] 深度证据包在证据层修复了 DB 命令与 artifact 命名，但没有把 `0379` 转成确定判定。
- [fact] JudgeV3 指出剩余缺口主要是答案综合完整性：停止 data-plane 变更、support bundle 含 upgrade trace、scale down control-plane、精确 report 文件名/字段、restore 事件与恢复顺序；同时存在额外断言无法核验。
- [decision] v3 保留为“证据覆盖诊断臂”，不替代 v2 的聚合最佳地位。
- [decision] 下一步进入 prompt/答案综合纪律调优，不再继续扩大检索深度；重点是把已进入上下文的证据完整、无额外断言地组织出来。
- [open] critic 复审将判定 v3 是否值得作为复杂题的可选深度模式，以及 arbitration 中哪些是答案问题、哪些是 judge 噪声。

## 6. v3 critic 收口

- [fact] critic 判定 v3 不比 v2 更可合入：深度信号贴合本基准答案键，Mode B `0379` tokens +136%，arbitration 2→3，自动分母 4→3。
- [fact] critic 证明 A-0429 的 8/8→7/8 与 v3 代码无关：deep 未触发、工具路径等价、语料/题集/judge pin 相同，但查询串、证据集、答案与判定改变。
- [fact] 3 题微基准存在显著 run-to-run 方差；单次逐行 delta 不足以选臂，后续需至少 3 次重复并先人工仲裁。
- [decision] v3 保留为 eval-only 诊断臂，不进入推荐策略。

## 7. 深度机制泛化（v4/v5）

- [fact] section 信号改为通用词：artifact/audit/precheck/rollback/restore/supportability/evidence/persisted state，不再写死 GT 标题。
- [fact] 命令信号改为 shell/CLI/code-block 结构模式，按查询词覆盖、数据库命令具体度与 flag 密度评分选择窗口，不再写死 gold 命令。
- [fact] 深查询后端候选池扩到 k=50；模型可见证据采用全局预算：最多 10 条、18,000 字符，fan-out 跨域交错后共享预算。
- [fact] `modelPayload` 进一步隐藏 `domain_queries[].raw_response_bytes`；`answer_refs` 支持反引号、方括号与带 `~block` 的裸 ref；manifest v2 记录 runner 文件 hash；row 记录 response IDs 与 retrieval correlation IDs。
- [fact] 单测 8/8；真实多域验证返回 10 条、12,053 字符，仍含 DB 命令与 artifact 命名。
- [fact] v4 首轮泛化运行 Mode A 未稳定拿到 artifact 文档；k=50 后，v5 Mode A/B 均拿到 artifact 文档，Mode A 采用 `plan.json`、Mode B 采用 `upgrade-plan.json`。
### 7.1 JudgeV3 v7

| 臂 | fact | judge correct | content correct | arbitration | citation crosstalk | evidence crosstalk | unretrieved refs | evidence refs | tokens | latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| pi-combo-multidomain-scope-v2 | 78.13% | 4/4 | 4/4 | 2/6 | 0 | 0 | 0 | 26.3 | 52,944 | 34.2s |
| pi-combo-multidomain-scope-v3-deep | 75.00% | 3/3 | 3/3 | 3/6 | 0 | 0 | 0 | 29.5 | 57,043 | 42.1s |
| **pi-combo-multidomain-scope-v5-k50** | **77.08%** | **3/4** | **3/4** | **2/6** | **0** | **0** | **0.17** | **35.8** | **61,332** | **38.6s** |

- [fact] v5 Mode A `0379` 7/16，为当前最高；Mode B `0379` 5/16；两条仍 arbitration。
- [fact] v5 Mode A 冲突题 7/8 correct=0；Mode B 冲突题 8/8 correct=1。
- [fact] v5 双 crosstalk 为 0；6 行仅 1 条未检索引用，来自裸 ref 检测的残余误报。
- [decision] v5 作为泛化深度模式的功能候选保留；v2 仍是聚合最佳候选，但不据单次结果做最终选臂。
- [decision] 下一步先做至少 3 次重复与人工仲裁，再进入 prompt 调优；不再继续调整检索深度。

## 8. 产物

- `qaq-agent/bench-harness/pi-query-bench/query-tool.mjs`
- `qaq-agent/bench-harness/pi-query-bench/query-tool.test.mjs`
- `qaq-agent/bench-harness/pi-query-bench/run-bench.mjs`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-v3-deep-modeA.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-v3-deep-modeB.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/requests/pi-combo-multidomain-scope-v3-deep/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring-scope-v3-deep/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison-v6.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON-V6.md`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-v4-general-modeA/B.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/pi-combo-multidomain-scope-v5-k50-modeA/B.jsonl`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/requests/pi-combo-multidomain-scope-v5-k50/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/scoring-scope-v5-k50/`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/variant-comparison-v7.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench-variants/VARIANT-COMPARISON-V7.md`

## 9. 阶段决策（2026-12-05 追加）

- [decision] **架构方向**：QAQ 服务端负责召回/治理，harness 作为客户端与生成侧，plugin 是连接契约。
- [decision] **评测方向**：benchmark 全面改用 pi harness；自定义 harness 降级为历史基线。
- [fact] 两条决策独立：plugin 是产品架构，pi 是评测运行时。
- [decision] 多次运行与人工仲裁降为 P2，不再阻塞 plugin 打包与 pi benchmark 迁移。
- [open] plugin 正式打包与 205 题 pi benchmark 主入口尚未完成。

