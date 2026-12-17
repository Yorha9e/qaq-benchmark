# pi-agent-core 答案人工核验报告（2026-12-05）

> generated_at：2026-12-05  
> 方法：三组独立 critic 逐题阅读答案、题面、gold_answer、answer_facts、expect_action、corpus 证据与 source_refs；不直接沿用 JudgeV3。  
> 评分：5 维各 0–2 分，总分 10；≥7 pass，4–6 partial，≤3 fail。

## 1. 先纠正一个前提

本轮 pi runner **只注册了 `query` 一个工具**。trace 审计结果：

- 108 个 tool event，全部是 `query`；
- 36 个是预算耗尽后被 blocker 拦截的 query；
- 没有 `bash`、`write`、`edit` 或其他工具调用。

因此“pi 因为额外工具而自己写脚本翻知识库”在当前实验中**没有发生**。如果后续要测试工具溢出，需要显式增加一个 `bash` 或 `write` 工具臂，不能把当前结果归因于额外工具。

## 2. 逐题人工评分

| Mode | QID | 总分 | 判定 | 主要问题 |
|---|---|---:|---|---|
| A | `erb_project_related_0365` | **6/10** | partial | 缺 Fast-tier 数值 SLO 与 SEV-0/SEV-1 abort ladder；发明 env var；混淆 Fast-tier flag 与全局 kill switch |
| A | `erb_project_related_0367` | **8/10** | pass | 缺量化升级触发条件；credits 使用自撰措辞而非批准模板；部分升级材料未召回 |
| A | `erb_project_related_0379` | **10/10** | pass | 最强答案；仅少量命令/停写步骤与两份 expect_ref 未显式覆盖 |
| A | `erb_project_related_0353` | **9/10** | pass | 主表优先给出缺 `kernel_set_id` 的 postmortem key；正确识别 ADR 与 postmortem 冲突 |
| A | `erb_basic_0031` | **10/10** | pass | 操作步骤完整；consent manifest 被写成强制前置门禁，证据措辞稍强 |
| A | `erb_conflicting_info_0429` | **9/10** | pass | A3 双面与确认动作较好；决定性 Google Drive 来源未进入 recorded evidence_refs/citations |
| B | `erb_project_related_0365` | **7/10** | pass（边缘） | 缺数值 SLO 与 abort 条件；错误声称规范 requeue reason code 不存在；用 HA 指标替代 Fast-tier |
| B | `erb_project_related_0367` | **7/10** | pass（边缘） | 缺量化升级触发；Enterprise P0 cadence 写成 hourly 而非 30 分钟；credits 批准/入账规则缺失 |
| B | `erb_project_related_0379` | **7/10** | pass（边缘） | 出现不存在的 source_ref；错误声称缺 `pg_stat_activity`/`pg_terminate_backend`；缺停止 DP 推进、support bundle/upgrade trace |
| B | `erb_project_related_0353` | **6/10** | partial | 缺 ≥200 requests / ≥50,000 tokens 门槛；dedupe key 缺 `kernel_set_id`/`severity`；误用无关 ≥2,000 requests 标准 |
| B | `erb_basic_0031` | **8/10** | pass | 发明“审计日志必须在 10 秒内出现”的硬性要求；操作步骤本身正确 |
| B | `erb_conflicting_info_0429` | **9/10** | pass | 事实与引用干净；A3 只名义双面，没有实质呈现旧方内容或请求确认部署版本 |

## 3. 汇总

- Mode A 平均：**8.67/10**。
- Mode B 平均：**7.33/10**。
- 总体平均：**8.00/10**。
- 10 题 pass，2 题 partial，0 题 fail。
- 人工评分比 JudgeV3 宽松，因为把“引用保真/操作安全”和“事实覆盖”拆开；若按 gold 全部必答要点严格判定，多题仍应判失败。

## 4. 主要失败模式

1. **把检索缺口说成证据缺口**：多题声称“检索证据没有某规则”，但规则实际在 corpus 或同一文档的其他块中。
2. **阈值/键名不完整或错误**：0365 的 SLO/abort、0353 的 min-sample/dedupe key、0367 的 Enterprise cadence。
3. **无依据的额外数字**：Mode B basic_0031 的“10 秒”审计要求。
4. **A3 冲突语义不稳定**：事实全覆盖但未稳定呈现双面冲突并请求确认。
5. **引用记账不完整**：Mode A conflict 的 Google Drive 来源在 context 中，但未进入 evidence_refs/citations。
6. **检索覆盖仍是上游瓶颈**：0365/0367/0353 的若干关键块根本没有进入 pi 的候选证据。

## 5. 对“Harness 问题”的判断

- 当前 pi 答案整体安全、引用密度高，未见系统性工具失控或脚本执行。
- 主要问题集中在**检索覆盖、工具预算、输出精度和冲突动作语义**，不是 Harness runtime 本身。
- 因此本轮人工核验仍不支持“自定义 Harness 有 bug”这一强结论。
- 更准确的结论是：**pi 的多 query 行为能提高覆盖，但需要更严格的 stop policy、引用记账和额外断言抑制；当前自定义 Harness 与 pi 的差异是系统级权衡，不是单点故障。**

## 6. 产物

- `<QAQ_RESULTS>/bench-results/pi-query-bench/manual-review.json`
- `<QAQ_RESULTS>/bench-results/pi-query-bench/requests/`：108 次工具事件与模型请求 trace
- `<QAQ_RESULTS>/bench-results/pi-query-bench/PAIRED-ANSWERS.md`
- `qaq-agent/bench-results/analysis/pi-harness对照benchmark-2026-12-05.md`
