# PRD v0.1：文档治理聚合问答 Agent——最小闭环

> **generated_at**：2026-12-03T02:30:40Z  
> **状态**：gen-v3 入口完成并判负 / 交付阻塞项恢复（current-stale、答案支撑度、架构-adapter）  
> **产品 owner**：QAQ 项目组  
> **受众**：产品、运营、研发、评测、交付  
> **关联**：`产品文档-Credit与项目时间线-v0-2026-11-30.md`、`gov-bench-v2/analysis-data-session/mechanism-inquiry-response-v3.md`

---

## 1. 产品背景

知识问答系统的准确性不仅取决于“能否找到文档”，还取决于“找到的文档是否仍然有效”。

当前系统已具备：

- 五路召回 + RRF；
- SourceRef 可回查引用；
- A0–A4 动作路由；
- 反馈事件入哈希链；
- Store Gov 治理投影；
- gov-bench-v1/v2/v3 机制验证。

但仍有三个产品问题：

1. **旧文档可能比新文档更“像答案”**，仅靠文本相似度容易误用；
2. **冲突文档可能只进来一侧**，系统无法稳定呈现双面冲突；
3. **用户反馈只被记录，未被消费**，无法及时修正证据状态。

本 PRD 定义最小闭环，交付一个**可观测、可反馈、可回归、可回滚**的治理层，不直接改变 baseline 问答主链路。

---

## 2. 产品定位

### 2.1 一句话定义

在现有知识问答 Agent 外增加一层文档治理闭环：

> 采集 Trust / Freshness / Liveness → 识别冲突与风险 → 生成 shadow 决策 → 消费用户反馈 → 回归验证 → 审计回放。

### 2.2 产品原则

- 召回解决“找得到”；
- 治理解决“能不能信、怎么用”；
- 生成解决“怎么说才对”；
- 最小闭环先可观测，再逐步自动化；
- 主链路不退化；
- 所有状态可解释、可审计、可回滚。

---

## 3. 产品目标

### 3.1 MVP 目标

- 每条证据可展示 Trust / Freshness / Liveness / Conflict；
- 冲突题可保留双侧具体 conflict 条目；
- 可输出 shadow would-be action / evidence；
- 用户 👍/👎/correction/gap 可进入闭环；
- 反馈可更新 scoped 证据状态；
- 更新后可运行 regression；
- 全链路可审计回放；
- baseline 问答指标不退化。

### 3.2 非目标

本阶段明确不做：

- 自动动作层生产接入；
- intent router 生产接入；
- entity availability resolver 生产接入；
- gov fuse；
- Trust λ 调优；
- prompt=gen-v2 修改；
- credit 公式修改；
- 召回 cap 20/40 修改；
- 代码/schema/config 重新进入文档-only 候选；
- 自动 GC；
- 完整代码依赖图；
- 企业级多租户治理。

---

## 4. 目标用户与场景

| 用户 | 核心诉求 | 场景 |
|---|---|---|
| 问答用户 | 得到当前可信答案 | 询问当前接口、配置、流程 |
| 文档负责人 | 知道哪些文档需更新 | 代码已变、文档未变 |
| 知识运营 | 批量发现风险 | 项目密集发布后筛查 |
| 项目管理员 | 确认稳定/过时 | 核心文档长期有效或已迁移 |
| 审核人员 | 理解决策依据 | 为什么标记 stable/stale/conflict |

---

## 5. User Stories

- US-1：作为问答用户，我希望看到证据的治理状态，以便判断答案是否当前可信。
- US-2：作为文档负责人，我希望及时知道文档落后于项目，以便更新。
- US-3：作为运营，我希望批量查看 suspect/conflict 文档，而不是逐份排查。
- US-4：作为项目管理员，我希望确认 stable/stale，并留下审计记录。
- US-5：作为审核人员，我希望回放每一次状态变化和回归结果。
- US-6：作为开发者，我希望通过 beta 开关启用治理能力，而不影响 baseline。

---

## 6. 功能需求

### FR-1 治理信号采集

**要求**：

- 采集 Trust：auth、scope_fit、anchor、alias、conflict；
- 采集 Freshness：commit_distance、changed_loc_distance、release_distance、coverage；
- 采集 Liveness：state、confidence、source、evidence_refs；
- 无覆盖显式 `NOT_COVERED`；
- reference human_label 与 machine state 分列。

**验收**：

- 字段可序列化；
- 每条信号带 provenance；
- machine/reference 不混用；
- 缺字段不伪造。

### FR-2 冲突条目级槽位保留

**要求**：

- 只对 conflict_meta 查询生效；
- 只使用显式 conflict 关系和候选 conflict 标记；
- 在 top-k 中保留相关冲突对双侧条目；
- 不硬删冲突；
- 不扩大召回 cap；
- 自冲突必须两条不同 conflict entries；
- 多冲突对确定性排序并记录未满足对。

**验收**：

- 输出 refs 去重且不超过 top-k；
- 无相关冲突时输出与输入逐字一致；
- 缺关系/缺标记 fail-open 到 baseline；
- 重复运行结果一致；
- 记录 reserved/displaced refs。

### FR-3 Shadow 决策

**要求**：

- 输出 predicted_action；
- 输出 predicted conflict pairs；
- 输出 relation-level pair identity pred / dual ready；
- 输出 deliverable_action；
- one-side A3 标记 `A3_NOT_READY`；
- shadow 不改变线上真实回答。

**验收**：

- runtime 不读取题集真值；
- 不读取 reference human_label；
- identity 与 dual ready 来自同一条 predicted relation；
- shadow 开关关闭时行为逐字不变。

### FR-4 反馈闭环

**要求**：

- 支持 up/down/correction/gap/confirm；
- 反馈绑定 trace_id、refs、entity/fact scope；
- up/confirm 更新 evidence reputation；
- down 标记待复核；
- correction 创建 supersede/conflict 并更新 Liveness；
- gap 只登记缺口；
- 反馈事件入哈希链。

**验收**：

- 反馈幂等；
- scope 隔离；
- 版本绑定；
- 可回滚；
- 不无差别修改 Source Authority。

### FR-5 Regression Gate

**要求**：

- 反馈状态更新后触发 regression；
- 回归集包括 205 题 baseline、gov-bench-v2、反馈场景题；
- 输出 GT、串扰、外域、noise、current recall、A0/A3/A4 指标；
- 不退化才允许生效；
- 退化则保留 shadow 并告警。

**验收**：

- 回归可重复；
- 结果可审计；
- 支持回滚；
- 不调用 LLM 的回归可快速执行。

### FR-6 审计与回放

**要求**：

- 记录反馈、状态变更、shadow 决策、回归结果；
- 支持按 trace_id / doc / entity 回放；
- 记录版本、操作者、时间、原因。

**验收**：

- 审计链完整；
- 回放结果确定；
- 可解释每次状态变化。

---

## 7. 非功能需求

- **安全性**：反馈需鉴权；scope 权限硬执行；
- **隐私**：文档与索引可不出网；LLM 通道数据边界显式声明；
- **性能**：治理信号采集不阻塞主检索；shadow 异步；
- **可维护性**：adapter 接口标准化；manifest 版本化；
- **可回滚性**：所有 beta 能力可开关；
- **确定性**：无 LLM 的槽位保留与回归必须确定；
- **兼容性**：baseline 行为不变。

---

## 8. 数据与接口契约

### 8.1 Manifest 最小字段

```text
schema_version
project_id
source_system
repo
doc_id / doc_path
doc_version
anchor_commit / head_commit
owner
source_type
trust
freshness
liveness
provenance
```

### 8.2 Shadow 输出

```text
predicted_action
predicted_conflict_pairs
conflict_pair_identity_pred
conflict_dual_ready
deliverable_action
reserved_refs
displaced_refs
irrelevant_reserved_refs
displaced_gt_doc_refs
displaced_gt_entry_refs
reason_codes
```

### 8.3 反馈事件

```text
trace_id
type
target_refs
entity_id / fact_key
feedback_scope
expected_action
correction_content
actor
timestamp
```

---

## 9. 指标与验收

### 9.1 治理指标

- Timeline 覆盖率；
- anchor commit 绑定率；
- Trust/Freshness/Liveness 可计算率；
- NOT_COVERED / UNKNOWN 占比；
- conflict pair / dual ready；
- A3 deliverable accuracy；
- reserved ref precision；
- irrelevant reserved refs；
- displaced GT doc/entry refs。

### 9.2 问答护栏

- GT 在场率不下降；
- 串扰不上升；
- 证据集外域不上升；
- 在场未用不恶化；
- `machine_ok` 不下降；
- baseline 答案逐字不变（shadow 模式）。

### 9.3 产品验收

- 字段可采集；
- 状态可解释；
- 冲突可双面；
- 反馈可消费；
- 回归可运行；
- 审计可回放；
- 主链路不退化。

---

## 10. 发布与回滚

### 10.1 发布方式

- baseline 默认路径不变；
- 治理能力通过 beta 开关启用；
- slot reservation 仅在 conflict_meta + beta 开关下生效；
- shadow 默认开启，自动动作默认关闭。

### 10.2 回滚条件

- GT / 串扰 / 外域 / noise 退化；
- shadow 结果异常；
- 反馈更新造成非预期状态变化；
- 回归失败；
- 审计链不完整。

### 10.3 回滚方式

- 关闭 beta 开关；
- 恢复上一状态版本；
- 保留事件与回归记录；
- 不影响 baseline 问答。

---

## 11. 风险与依赖

| 风险 | 影响 | 缓解 |
|---|---|---|
| 治理信号覆盖不足 | UNKNOWN 过多 | NOT_COVERED 显式标记；不自动否决 |
| 反馈污染 | 错误状态被放大 | scope、限流、去重、衰减、回归门 |
| 冲突槽位挤占 GT | 证据成本上升 | 记录 displaced GT；限制保留数 |
| 人工标签混入 runtime | 结论不可复现 | machine/reference 双臂 |
| 重构改变语义 | 回归失效 | 行为等价重构、快照测试 |
| adapter 接口不一致 | 接入成本高 | 统一 manifest 契约 |

---

## 12. 未决问题

- Freshness 主指标最终选提交数、变更行数还是加权组合；
- 自动动作层何时开启；
- entity availability resolver 的最小生产 schema；
- 项目画像/指纹是否进入 Stage 2；
- 企业 GitLab/Confluence adapter 优先级；
- GC 是否长期保持实验状态。

---

## 13. 后续路线

### Phase 1：治理最小闭环（本次）

- 字段采集；
- 槽位保留；
- shadow；
- 反馈闭环；
- regression；
- 审计回放。

### Phase 2：生成侧优化（已启动，G0 基线待运行）

- 旧 gen-v3 单轴 Evidence Ledger 已判负回滚，不恢复旧四约束方案；
- 正式基线：`step-5-preview + max_tokens=131072 + gen-v2 + judge-v2`；
- 优先优化 B5、在场未用、ref_strict、judge/machine_ok；
- 单轴候选依次探索引用纪律、证据使用、时效/冲突呈现、输出与缓存；
- 阶段计划与停止条件见 `bench-results/analysis/生成侧调优阶段启动-2026-12-03.md`。

### Phase 3：架构与 adapter

- 行为等价重构；
- adapter 标准化；
- 企业治理源接入。

### Phase 4：自动治理

- intent router；
- entity resolver；
- gov fuse / Trust λ；
- 项目画像；
- 自动 GC 建议。

---

## 14. Definition of Done

- [ ] PRD 评审通过；
- [ ] MVP 范围与非目标确认；
- [ ] 数据契约冻结；
- [x] 槽位保留 + shadow 实现；
- [x] 反馈闭环 shadow 实现（独立 live demo 通过）；
- [x] regression gate 实现（pass/fail 纯函数 + CLI/API）；
- [x] 205 题全量 LLM 回归（r1/r2 已完成；r2 状态 `completed_with_issues`，上游截断/judge 缺失已披露；零 LLM evidence replay 与既有归档逐项一致）；
- [x] gov-bench-v2 复现（18 题 live slot shadow 已通过）；
- [x] 审计回放验证（chain_verified、mismatches=0）；
- [x] beta 开关与 rollback 验证（历史 state hash 恢复）；
- [x] current/stale 表述准确性评测（gov-bench-v2 18 题；205 题无标签，明确 N/A）；
- [x] 答案支撑度评测（205 题 judge facts + citations/evidence_refs；引用支撑≠语义蕴含）；
- [x] 架构/adapter 设计提案与契约草案（实现正式降级为后续演进，不作为本次阻塞项）；
- [ ] 产品/代码/评测三视角验收。

> 2026-12-02 实测口径：18 题 live GT 18/18、current recall 12/16、noise 2、selected 108 不变；文档级 pair/dual 5/5；relation 级 A3 action 5/5、identity/dual/deliverable 4/5。Q14 真伙伴未召回 → `A3_NOT_READY`。stale admission 24/34→27/34，displaced GT doc/entry 3/5。详见 `gov-bench-v2/results/slot-shadow.md`。
>
> 反馈闭环 live demo：down/correction → state version 2 → regression gate pass（version 3）→ rollback 到 version 2（历史 hash 逐字恢复）→ replay 6 条事件、chain_verified=true、mismatches=0；checkpoint 后 strict snapshot 通过。反馈状态 `applied_to_runtime=false`。详见 `gov-bench-v2/FEEDBACK-SHADOW-施工记录.md`。
>
> current/stale 与答案支撑度补测：B1 current_claim_supported 2/3、stale_warning_present 10/15、false_current_claim 1/3、legacy_bilateral 2/3、action_routing_error 11/18；205 题无 current/stale 标签，明确 N/A。B2 Mode A fully/partial/unsupported/unjudgeable=79/39/45/42，Mode B=90/38/36/41；答案支撑度 B5=56/135、54/143。归档 `B5_cited_gt_but_wrong` 另为 43/41，家族兼容视图为 52/49，三者不可混用；旧交付表 `≈50/53` 已按归档纠正。B2 是 judge verdict 与 citation 记账的交叉视图，**引用支撑≠语义蕴含**。详见 `bench-results/analysis/answer-quality/artifacts/summary.md` 与 `bench-results/analysis/B5-口径澄清与旧表纠正-2026-12-03.md`。
>
> B3 架构/adapter 设计提案已落盘 `bench-results/analysis/架构与Adapter设计提案-2026-12-03.md`，覆盖目标架构、模块边界、SourceAdapter 契约、性能/资源方向与 P0–P5 计划；**仅设计，未实现**，不作为本次阻塞项。
>
> 最终质量 bench（r2）：205 题 Mode A GT 136/164、machine_ok 44/137、cross_talk 29/169、B5 61/120；Mode B GT 149/164、machine_ok 48/137、cross_talk 2/169、B5 74/136。Mode A/B length=22/10、judge missing=14/10，生成侧比较受上游截断污染，状态 `completed_with_issues`。gov-bench-v2 fresh GT 18/18、current recall 12/16、exact action 7/18；43 反馈场景 43/43。详见 `qaq-agent/bench-results/final-quality/gen-v2/final-quality-summary.md`。

## 15. gen-v3 入口门槛

- [x] 冻结 A0/A3/A4 指标语义，补 per-class precision/recall 与混淆矩阵正确数。
- [x] baseline/candidate 两臂来自真实 benchmark 运行，带 run_id/generated_at/来源。
- [x] 完成 candidate 退化 → gate fail → shadow 不推进 → runtime 不变的 live demo。
- [x] 补反馈场景 benchmark：down、correction+supersede、correction+conflict、gap、up/confirm，以及 scope、版本绑定、幂等、STALE_BINDING、rollback、replay。
- [x] gate 口径与反馈场景收紧后，205 + gov-bench-v2 全量回归通过。

gen-v3 单轴实验已判负并回滚 gen-v2；入口门槛已完成，current/stale 与答案支撑度补测已完成。行为等价架构重构与 adapter 实现正式降级为设计提案/契约草案/后续演进，不作为本次交付阻塞项。详见 `gov-bench-v2/GEN-V3-入口计划.md`、`qaq-agent/bench-results/gen-v3/FINAL-REPORT.md` 与 `bench-results/analysis/计划偏差与范围确认-2026-12-03.md`。
