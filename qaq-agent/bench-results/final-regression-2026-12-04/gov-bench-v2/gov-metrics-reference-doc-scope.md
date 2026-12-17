# Beta Gov Benchmark Extension

- schema_version: gov-v2
- scope: local_git
- documents: 31

## 覆盖类（n/N）

| metric | n/N | rate |
|---|---:|---:|
| Timeline 项目覆盖率 | 1/1 | 1.0000 |
| anchor_commit 绑定率 | 31/31 | 1.0000 |
| Trust 可计算率 | 31/31 | 1.0000 |
| Freshness 可计算率 | 31/31 | 1.0000 |
| Liveness 已检查率 | 31/31 | 1.0000 |
| NOT_COVERED 占比 | 0/31 | 0.0000 |
| UNKNOWN 占比 | 30/31 | 0.9677 |
| 结果 gov 块覆盖率 | 0/0 | null |
| 逐证据 Trust 覆盖率 | 0/0 | null |
| 逐证据 Freshness 覆盖率 | 0/0 | null |
| 逐证据 Liveness 覆盖率 | 0/0 | null |
| 逐证据 Fuse 覆盖率 | 0/0 | null |

## 人工标签质量类（n/N）

| known-stable 命中 | 0/1 | 0.0000 |
| known-stale 命中 | 0/0 | null |
| STABLE 误标率 | 0/1 | 0.0000 |
| STALE 漏判率 | 0/0 | null |
| SUSPECT 精确率 | 0/0 | null |

## 状态分布
- NOT_COVERED: 0
- UNKNOWN: 30
- CURRENT: 1
- STABLE: 0
- SUSPECT: 0
- STALE: 0
- CONFLICT: 0

## §8 资格门对照（同一候选池，legacy vs beta）

- questions: 18；候选池命中总数: 683；min_sim: 0.55
| 口径 | admitted | 占比 |
|---|---:|---:|
| legacy（raw sim>=min_sim，旧归档冻结口径） | 175 | 0.2562 |
| beta（服务端逐路资格，生产管道口径） | 427 | 0.6252 |

- 两者都收: 175；仅 legacy 收: 0；**仅 beta 收**: 252；都不收: 256
- 仅 beta 收的命中的 raw sim 区间: [0.2861, 0.5493]（都低于 min_sim=0.55——服务端逐路资格放行、raw 门槛挡掉）
- 样例: `[docs/STUB_AND_MEDIA_AUDIT_REPORT.md#2.3 权限隔离机制 (Access Isolation & Public vs Private)~9 docs/FRONTEND_HANDOFF_SPEC.md#2.6 管理员专有管理后台 (`/api/v1/admin`) (需 Admin/SuperAdmin 角色)~10 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#7.4.1 WebSocket 接入~44 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#附录：源文档索引~105 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#13.1 交付验证清单~102 docs/FRONTEND_HANDOFF_SPEC.md#2.2 用户发现与通讯录广场 (`/api/v1/users`) (Header 带 JWT)~4 docs/FRONTEND_MODIFICATION_SPEC.md#2. 好友关系链模块 (`/api/v1/friends`) (Header 带 JWT)~3 docs/FRONTEND_MODIFICATION_SPEC.md#3. 群聊管理模块 (`/api/v1/groups`) (Header 带 JWT)~4 docs/DATABASE_DESIGN_SPEC.md#2.5 核心消息历史表 (`messages`)~6 docs/VULNERABILITIES_AND_FIXES.md#漏洞 6：ACK 机制在网络丢包重发时的重复入库与消息重推~6 docs/FRONTEND_HANDOFF_SPEC.md#2.5 群聊管理模块 (`/api/v1/groups`) (Header 带 JWT)~7 docs/MOBILE_NEO_CLIENT_DELIVERY.md#Mobile Neo 客户端交付与基线说明（Warm Sand 流体交互重构）~0 docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#Golang IM Neo System 最终系统交付与全景技术复盘文档~0 docs/TECH_SELECTION_AND_CONTRACTS.md#2.3 历史消息拉取 (严格好友与参与者鉴权)~5 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#附录：源文档索引~105 docs/FRONTEND_MODIFICATION_SPEC.md#二、 前端审核与适配清单 (Audit Fixes)~7 docs/TECH_STACK_SPECIFICATION.md#机制 7：实时流与历史流“同构同解析”~8 docs/FRONTEND_HANDOFF_SPEC.md#4. 前端组件与交互设计建议 (UI/UX 模块划分)~14 docs/FRONTEND_HANDOFF_SPEC.md#2.4 消息漫游与历史记录 (`/api/v1/messages`) (Header 带 JWT)~6 docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#4.1 核心 RESTful 端点汇总~4]`
- 结论：beta 门会把「仅 beta 收」的命中带进证据集 → evidence/answer_credit/citations/硬护栏输入都会变；
  因此旧 benchmark 归档**不能**用 beta 门重算（会破坏可复现性）。


# Beta Gov Fuse V0 λ Scan

- scope: local_git
- questions: 18
- claims_mode: modeB
- k: 20
- concurrency: 3
- qualification_mode: beta（候选池准入门口径；**所有臂**都在这道门上）
- conflict_scope: **doc**（文档级**硬删对照**：manifest 标 CONFLICT 的**整篇**文档被剔除（旧行为，敏感性对照臂））
  → 本臂是**硬删对照**，**不是**生产语义（conflict 被当 drop reason → conflictFlag 可能为 false → A3 被抑制）；
    要复现生产管道口径请显式跑 `-conflict-scope preserve`（冲突保留 → A3 双面卡片）。
- baseline（`baseline_credit_fuse`）= 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**。
  ⚠️ 它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`，admitted 3729）；两者不可混称、不可互相替代。
- 实验点: `norm_sim + λ*(2*trust-1)`（score_mode=`gov_fuse_v0(λ=…)`）；λ=0 是**同族对照点**（纯 norm_sim、同资格门、无先验）。
- 指标定义: 零 LLM；同一检索候选池、同一 context_budget=6；Freshness 不进 Fuse；UNKNOWN/NOT_COVERED 中性（trust_prior=0，FinalScore=BaseSim）。低相关=norm_sim<0.5 且非 GT；高相关低 Trust=baseline GT 缺席但候选含 Trust<0.7 的 GT。score_mode 区分三个层次：baseline_credit_fuse（**beta 准入门**、**无 Gov 资格门**）、credit_fuse_gated（**beta 准入门** + Gov 资格门）、gov_fuse_v0(λ=…)（beta 准入门 + Gov 资格门 + V0 公式）；λ=0 是同族对照点（纯 norm_sim、同资格门、无先验）。baseline_credit_fuse **不是** legacy 归档 baseline（legacy=raw sim>=min_sim）；三个臂都在**同一道 beta 准入门**上，差别只在 Gov 资格门与打分公式。drop_reason 分母：预筛剔除用检索池总量，Fuse 资格门用进入评分的候选数。

| score_mode | λ | GT进终6 | 串扰题率 | 证据外域率 | 高相关低Trust恢复率 | 低相关噪声进入率 | 排序变化(集合/仅顺序) |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline_credit_fuse | — | 1.0000 (18/18) | 1.0000 (18/18) | 1.0000 (108/108) | null (0/0) | 0.0417 (2/48) | 0 (0/0) |
| credit_fuse_gated | — | 0.8889 (16/18) | 1.0000 (18/18) | 1.0000 (94/94) | null (0/0) | 0.1458 (7/48) | 18 (18/0) |
| gov_fuse_v0(λ=0.0) | 0.0 | 0.8333 (15/18) | 1.0000 (18/18) | 1.0000 (94/94) | null (0/0) | 0.1458 (7/48) | 18 (18/0) |

## 三个层次的归因（排序变化题数：集合变化 / 仅顺序变化）
- `baseline_credit_fuse` → `credit_fuse_gated`：18 题（集合变化 18 / 仅顺序变化 0）—— **资格门**（含 287 条 unresolved_conflict 剔除）的影响。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：6 题（集合变化 1 / 仅顺序变化 5）—— **公式**（credit fuse → 纯 norm_sim）的影响。
- `baseline_credit_fuse` → `gov_fuse_v0(λ=0.0)`：18 题（集合变化 18 / 仅顺序变化 0）—— 两者合计。

## 资格门 drop_reason 分布（分母各自明确）
- **预筛剔除**（进入候选池前；分母 = 检索池总量 683）：
  - `deprecated`: 0
  - `anchor_unresolved`: 0
  - `not_qualified`: 256
  - 预筛剔除合计: 256
- **Fuse 资格门**（进入评分后；分母 = 进入评分的候选 427）：
  - gov_fuse_v0(λ=0.0): `map[unresolved_conflict:287]`（drop 287/427）

## 资格门 drop 审计（连坐效应可见）

| drop_reason | 候选实例 | 去重 source_ref | 去重文档 | 受影响题数 | 被丢 GT |
|---|---:|---:|---:|---:|---:|
| `unresolved_conflict` | 287 | 97 | 7 | 18 | 216 |

- `unresolved_conflict`：受影响题号 Q1, Q10, Q11, Q12, Q13, Q14, Q15, Q16, Q17, Q18, Q2, Q3 …（共 18 题）
  - 样例 ref：[docs/FRONTEND_HANDOFF_SPEC.md#2.4 消息漫游与历史记录 (`/api/v1/messages`) (Header 带 JWT)~6 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.1 🔴 私聊单聊历史漫游端点 (`GET /api/v1/messages/history`) —— 路由未挂载~2 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.2 🔴 全服公共大厅历史消息端点 (`GET /api/v1/messages/hall/history`) —— 未开放~3 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#4.4 吸纳成熟 IM 经验的 7 大核心机制~20 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#4.5 消息发送全链路（Send Pipeline）~21 docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#4.1 核心 RESTful 端点汇总~4 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#7.4 RESTful 接口全景~43 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#3. 建议的补全与对齐计划~12 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#层级 3：路由与策略调度层（`internal/router/`）~16 docs/FRONTEND_HANDOFF_SPEC.md#Golang IM Neo System 前端开发与接口接线全景交接文档~0 docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#5. 项目工程目录清单~6 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1. 系统全量端点 Stub 与未挂载状态清单~1 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#2.3 权限隔离机制 (Access Isolation & Public vs Private)~9 docs/FRONTEND_HANDOFF_SPEC.md#2.6 管理员专有管理后台 (`/api/v1/admin`) (需 Admin/SuperAdmin 角色)~10 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#7.4.1 WebSocket 接入~44 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#附录：源文档索引~105 docs/COMPLETE_TECHNICAL_WHITEPAPER.md#13.1 交付验证清单~102 docs/FRONTEND_HANDOFF_SPEC.md#2.2 用户发现与通讯录广场 (`/api/v1/users`) (Header 带 JWT)~4 docs/DATABASE_DESIGN_SPEC.md#2.5 核心消息历史表 (`messages`)~6 docs/FRONTEND_HANDOFF_SPEC.md#2.5 群聊管理模块 (`/api/v1/groups`) (Header 带 JWT)~7]
- 「被丢 GT」是**证据实例**数；题级指标按**题**计——同族替代引用（family 映射）
  可让该题仍命中 GT → 两者不必相等，差距不是矛盾。
- ⚠️ `unresolved_conflict`：去重 ref（97）> 去重文档（7）→ 同一文档的多个 chunk 被连坐（doc 口径的典型特征）。
## 中性审计（未治理覆盖组：liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）

| score_mode | 未治理覆盖候选 | 非零先验 | 非零先验率 | 未治理覆盖均分 | 治理覆盖均分 | 得分差 |
|---|---:|---:|---:|---:|---:|---:|
| credit_fuse_gated | 0 | 0 | null (0/0) | null | 0.5918 | null |
| gov_fuse_v0(λ=0.0) | 0 | 0 | null (0/0) | null | 0.5918 | null |

- `baseline_credit_fuse` 不带 Gov 资格门（只有 beta 准入门），无门级中性审计 → 该行不出现。
- 非零先验率期望为 0：未治理覆盖的证据按契约 §7 中性（不加分也不减分）；正负偏置都计入。

## 效应集中度 / 未覆盖分支（哪些结论有样本、哪些没测）

- **conflict drop 效应集中度**：候选实例 287（去重 ref 97 / 去重文档 7）→ 影响 18 题；其中 **GT 被丢 216 条**（引用命中率因此下降）。
  - 受影响题号：Q1, Q10, Q11, Q12, Q13, Q14, Q15, Q16, Q17, Q18, Q2, Q3 …（共 18 题）
  - ⚠️ 去重 ref（97）> 去重文档（7）→ 存在**同文档多 chunk 连坐**；entry 口径下应显著小于该比例。
- **冲突证据基**：进入评分的候选里，处于 conflict 关系的候选 42 条（涉及去重文档 7 篇）；冲突效应的全部结论只建立在这条证据上——样本极小，结论不得外推。
- **anchor 分量零方差**：候选 427/427 的 anchor_state=`resolved` → Trust.anchor 恒为 1.000（取值分布 map[1.000:427]）→ **本轮未检验 anchor 差异**（anchor 对先验无区分力，不是「anchor 无用」）。
- liveness 分支 `STALE`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- liveness 分支 `UNKNOWN`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- Freshness：覆盖 427 / 427 候选。
- 中性审计：未治理覆盖组 **N=0**（空集，**未检验**）——本轮候选全部落在「已治理覆盖」组。
- 高相关低 Trust 恢复率：分母 **0** → **指标无适用样本**（本轮没有「baseline 缺席但候选含低 Trust GT」的题）。
## λ 结论口径（排序 churn ≠ 聚合指标增量）

- **排序 churn**：λ 各点与 λ=0 的排序差异最大 18 题（集合变化/仅顺序变化见上表）——排序层面确实动了。
- **聚合指标无分辨率**：各 λ 点的 GT 进终 6（15/18）、串扰题率（18/18）、证据外域率（94/94）**完全一致**。
- 结论：**在本语料 / 本指标集上无可测增量（≠无作用）**——「测不出」只说明当前样本与指标没有分辨力，
  不能推出 Trust 先验无用；也不能由排序 churn 推出行为变好。
## 已知边界
- 本结果为 local_git 范围的离线探针，不是企业试点结论。
- covered/not_covered 得分差只在对应候选存在时报告；无覆盖组为 null，不伪装 0。
- Freshness 不进入 Fuse；UNKNOWN/NOT_COVERED 的 trust_prior=0 且不自动否决（FinalScore=BaseSim）。
- `baseline_credit_fuse`（beta 准入门 + 无 Gov 资格门）、`credit_fuse_gated`（beta 准入门 + Gov 资格门）、`gov_fuse_v0(λ=0)`（beta 准入门 + Gov 资格门 + 纯相似度）三者互不等价，见上面归因。
- manifest 里的 Trust 是**静态审计值**（trust_basis=`static-audit`：其 query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描用的是**条目级 + 查询级重算**的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。
- scope_fit 口径：baseline credit 与 gov Trust 用**同一个**条目 scope 值（**条目事实** hit.Meta；缺失 → NOT_COVERED，
  **不**回落文档级 registration.entry_scope）+ **同一个**题目域集合（多域题命中任一域即贴合）；Mode A 也按题面域算贴合度（与检索是否按域过滤无关）。
- manifest 使用的 project_id：[project:beta-gov-bench-v2] —— **真实 project_id**（不是 `project:beta-*`），因此生产的 `[beta].namespace` 闸**不会**直接启用它；本轮仅离线扫描。


## 口径与边界（避免误读）

- **baseline 标签**：`baseline_credit_fuse` = 原 `0.6*norm_sim + 0.4*credit`，但**准入门仍是 beta**、只是**没有 Gov 资格门**；
  它**不是** legacy 归档 baseline（legacy = raw `sim>=min_sim`）。两者不可混称。
- 本轮 conflict_scope = **doc**（文档级**硬删对照**：manifest 标 CONFLICT 的**整篇**文档被剔除（旧行为，敏感性对照臂））。
- manifest 使用的 project_id：[project:beta-gov-bench-v2]
  → 这是**真实 project_id**（不是 `project:beta-*`），因此生产的 `[beta].namespace` 闸**不会**直接启用它；本轮仅离线扫描。
- 人工标签对照：matched=1（其余见上表）。
- 结果级覆盖度（结果 gov 块 / 逐证据 Trust·Freshness·Liveness·Fuse）本轮全为 **0/0** →
  **本轮未注入 -results**（结果级覆盖度**未检验**，不是「质量为 0」）。
- manifest 的 Trust 是**静态审计值**（trust_basis=`static-audit`：query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描使用**条目级 + 查询级**重算的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。

> 原 benchmark 硬护栏（gt_cited/gt_absent/在场未用/串扰/外域/machine_ok/B5/延迟/token）口径未修改；本报告只增加 gov 命名空间字段与分组。
