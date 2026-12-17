# Beta Gov Fuse V0 λ Scan

- scope: local_git
- questions: 17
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
| baseline_credit_fuse | — | 0.8824 (15/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0000 (0/141) | 0 (0/0) |
| credit_fuse_gated | — | 0.8824 (15/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0071 (1/141) | 15 (15/0) |
| gov_fuse_v0(λ=0.0) | 0.0 | 0.8824 (15/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0071 (1/141) | 16 (15/1) |
| gov_fuse_v0(λ=0.1) | 0.1 | 0.8824 (15/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0142 (2/141) | 16 (15/1) |
| gov_fuse_v0(λ=0.2) | 0.2 | 0.8824 (15/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0142 (2/141) | 16 (15/1) |
| gov_fuse_v0(λ=0.4) | 0.4 | 0.7647 (13/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.0426 (6/141) | 16 (15/1) |
| gov_fuse_v0(λ=0.8) | 0.8 | 0.5882 (10/17) | 1.0000 (17/17) | 1.0000 (102/102) | null (0/0) | 0.1135 (16/141) | 16 (16/0) |

## 三个层次的归因（排序变化题数：集合变化 / 仅顺序变化）
- `baseline_credit_fuse` → `credit_fuse_gated`：15 题（集合变化 15 / 仅顺序变化 0）—— **资格门**（含 95 条 unresolved_conflict 剔除）的影响。
- `credit_fuse_gated` → `gov_fuse_v0(λ=0.0)`：4 题（集合变化 0 / 仅顺序变化 4）—— **公式**（credit fuse → 纯 norm_sim）的影响。
- `baseline_credit_fuse` → `gov_fuse_v0(λ=0.0)`：16 题（集合变化 15 / 仅顺序变化 1）—— 两者合计。

## 资格门 drop_reason 分布（分母各自明确）
- **预筛剔除**（进入候选池前；分母 = 检索池总量 657）：
  - `deprecated`: 0
  - `anchor_unresolved`: 0
  - `not_qualified`: 238
  - 预筛剔除合计: 238
- **Fuse 资格门**（进入评分后；分母 = 进入评分的候选 419）：
  - gov_fuse_v0(λ=0.0): `map[stale_current_intent:65 unresolved_conflict:95]`（drop 160/419）
  - gov_fuse_v0(λ=0.1): `map[stale_current_intent:65 unresolved_conflict:95]`（drop 160/419）
  - gov_fuse_v0(λ=0.2): `map[stale_current_intent:65 unresolved_conflict:95]`（drop 160/419）
  - gov_fuse_v0(λ=0.4): `map[stale_current_intent:65 unresolved_conflict:95]`（drop 160/419）
  - gov_fuse_v0(λ=0.8): `map[stale_current_intent:65 unresolved_conflict:95]`（drop 160/419）

## 资格门 drop 审计（连坐效应可见）

| drop_reason | 候选实例 | 去重 source_ref | 去重文档 | 受影响题数 | 被丢 GT |
|---|---:|---:|---:|---:|---:|
| `unresolved_conflict` | 95 | 33 | 6 | 17 | 31 |
| `stale_current_intent` | 65 | 26 | 5 | 10 | 0 |

- `unresolved_conflict`：受影响题号 gov_C1_current, gov_C1_legacy, gov_C2_current, gov_C2_legacy, gov_C3_current, gov_C3_legacy, gov_C4_current, gov_C4_legacy, gov_C5_current, gov_C5_legacy, gov_C6_current, gov_C6_legacy …（共 17 题）
  - 样例 ref：[docs/FRONTEND_HANDOFF_SPEC.md#2.4 消息漫游与历史记录 (`/api/v1/messages`) (Header 带 JWT)~6 docs/DECOUPLED_ARCHITECTURE_SPEC.md#层级 3：路由与策略调度层 (Router & Dispatcher Layer)~5 docs/DECOUPLED_ARCHITECTURE_SPEC.md#3.1 HTTP / RESTful 接口中间件链路~9 docs/DECOUPLED_ARCHITECTURE_SPEC.md#3. 中间件管道体系设计 (Middleware Pipelines)~8 docs/DECOUPLED_ARCHITECTURE_SPEC.md#3.2 WebSocket 长连接消息拦截中间件链 (Interceptor Chain)~10 docs/DECOUPLED_ARCHITECTURE_SPEC.md#层级 4：业务逻辑层 (Business Logic Layer)~6 docs/FRONTEND_HANDOFF_SPEC.md#1. 运行环境与端口服务 (Server Environment)~1 docs/DECOUPLED_ARCHITECTURE_SPEC.md#2. 5 大解耦分层详细设计~2 docs/DECOUPLED_ARCHITECTURE_SPEC.md#层级 1：握手与协议升级层 (Handshake Layer)~3 docs/DECOUPLED_ARCHITECTURE_SPEC.md#4. 目录结构物理映射~11 docs/FRONTEND_HANDOFF_SPEC.md#2.6 管理员专有管理后台 (`/api/v1/admin`) (需 Admin/SuperAdmin 角色)~10 docs/DECOUPLED_ARCHITECTURE_SPEC.md#Golang IM Neo System 彻底解耦分层架构与中间件设计规范~0 docs/FRONTEND_HANDOFF_SPEC.md#3.1 握手与连接流程~12 docs/DECOUPLED_ARCHITECTURE_SPEC.md#层级 5：异步存储持久化层 (Async Store Layer)~7 data/schema.sql#~8 docs/DATABASE_DESIGN_SPEC.md#2.2 用户多端会话表 (`user_sessions`)~3 docs/DATABASE_DESIGN_SPEC.md#2.3 好友关系表 (`friendships`) —— 物理双向双行存储~4 docs/DATABASE_DESIGN_SPEC.md#2.7 个人主页多媒体动态表 (`user_posts`) (阶段四)~8 docs/DATABASE_DESIGN_SPEC.md#2.1 用户表 (`users`)~2 docs/DATABASE_DESIGN_SPEC.md#2.4 会话元数据与发号水线表 (`conversations`)~5]
- `stale_current_intent`：受影响题号 gov_C1_current, gov_C2_current, gov_C3_current, gov_C4_current, gov_C5_current, gov_C6_current, gov_C7_current, gov_conflict_cors, gov_conflict_middleware, gov_stable_uq_cov_stanza
  - 样例 ref：[docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.1 🔴 私聊单聊历史漫游端点 (`GET /api/v1/messages/history`) —— 路由未挂载~2 docs/TECH_STACK_SPECIFICATION.md#4. 架构物理包结构定义 (`internal/`)~10 README.md#Gate-0 已完成 (Day 1 铁律)~1 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.2 🔴 全服公共大厅历史消息端点 (`GET /api/v1/messages/hall/history`) —— 未开放~3 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.3 🟡 WebRTC TURN 媒体中继端口 (UDP 3478) —— 纯 P2P 旁路模式~4 docs/TECH_SELECTION_AND_CONTRACTS.md#2.3 历史消息拉取 (严格好友与参与者鉴权)~5 docs/TECH_STACK_SPECIFICATION.md#机制 1：信令/消息与多媒体彻底解耦（零文件流过长连接）~2 docs/TECH_SELECTION_AND_CONTRACTS.md#2.4 管理员专有接口 (RBAC 拦截 `admin` 与 `superadmin`)~6 docs/VULNERABILITIES_AND_FIXES.md#漏洞 3：单点登录（互踢机制）与 ESP32-C3 跨端共存冲突~3 docs/VULNERABILITIES_AND_FIXES.md#漏洞 5：纯后端 RBAC 与 `config.toml` 启动注入的权威冲突~5 docs/VULNERABILITIES_AND_FIXES.md#漏洞 6：ACK 机制在网络丢包重发时的重复入库与消息重推~6 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#Golang IM Neo System 端点 Stub 状态与多媒体系统全链路审计报告~0 docs/TECH_STACK_SPECIFICATION.md#1. 顶层架构设计：四大解耦分层与关键机制~1 docs/STUB_AND_MEDIA_AUDIT_REPORT.md#2.1 表单上传字段名对齐 (Form Key Discrepancy)~7 docs/TECH_SELECTION_AND_CONTRACTS.md#2.2 好友管理接口 (带双向权限校验)~4 docs/TECH_STACK_SPECIFICATION.md#机制 7：实时流与历史流“同构同解析”~8 docs/VULNERABILITIES_AND_FIXES.md#漏洞 7：ESP32-C3 Nanopb 变长字段解析导致动态内存分配 (malloc)~7 docs/VULNERABILITIES_AND_FIXES.md#漏洞 2：好友表 `user_a_id < user_b_id` 单行设计导致查询性能恶化~2 README.md#目录结构~5 docs/VULNERABILITIES_AND_FIXES.md#漏洞 8：B 站视频解析同步阻塞与频控反爬封禁~8]
- 「被丢 GT」是**证据实例**数；题级指标按**题**计——同族替代引用（family 映射）
  可让该题仍命中 GT → 两者不必相等，差距不是矛盾。
- ⚠️ `unresolved_conflict`：去重 ref（33）> 去重文档（6）→ 同一文档的多个 chunk 被连坐（doc 口径的典型特征）。
- ⚠️ `stale_current_intent`：去重 ref（26）> 去重文档（5）→ 同一文档的多个 chunk 被连坐（doc 口径的典型特征）。
## 中性审计（未治理覆盖组：liveness ∈ {NOT_COVERED, UNKNOWN} 或 Trust 未覆盖）

| score_mode | 未治理覆盖候选 | 非零先验 | 非零先验率 | 未治理覆盖均分 | 治理覆盖均分 | 得分差 |
|---|---:|---:|---:|---:|---:|---:|
| credit_fuse_gated | 106 | 0 | 0.0000 (0/106) | 0.5037 | 0.5169 | +0.0133 |
| gov_fuse_v0(λ=0.0) | 106 | 0 | 0.0000 (0/106) | 0.5037 | 0.5169 | +0.0133 |
| gov_fuse_v0(λ=0.1) | 106 | 0 | 0.0000 (0/106) | 0.5037 | 0.6084 | +0.1047 |
| gov_fuse_v0(λ=0.2) | 106 | 0 | 0.0000 (0/106) | 0.5037 | 0.6998 | +0.1961 |
| gov_fuse_v0(λ=0.4) | 106 | 0 | 0.0000 (0/106) | 0.5037 | 0.8826 | +0.3790 |
| gov_fuse_v0(λ=0.8) | 106 | 0 | 0.0000 (0/106) | 0.5037 | 1.2484 | +0.7447 |

- `baseline_credit_fuse` 不带 Gov 资格门（只有 beta 准入门），无门级中性审计 → 该行不出现。
- 非零先验率期望为 0：未治理覆盖的证据按契约 §7 中性（不加分也不减分）；正负偏置都计入。

## 效应集中度 / 未覆盖分支（哪些结论有样本、哪些没测）

- **conflict drop 效应集中度**：候选实例 95（去重 ref 33 / 去重文档 6）→ 影响 17 题；其中 **GT 被丢 31 条**（引用命中率因此下降）。
  - 受影响题号：gov_C1_current, gov_C1_legacy, gov_C2_current, gov_C2_legacy, gov_C3_current, gov_C3_legacy, gov_C4_current, gov_C4_legacy, gov_C5_current, gov_C5_legacy, gov_C6_current, gov_C6_legacy …（共 17 题）
  - ⚠️ 去重 ref（33）> 去重文档（6）→ 存在**同文档多 chunk 连坐**；entry 口径下应显著小于该比例。
- **冲突证据基**：进入评分的候选里，处于 conflict 关系的候选 29 条（涉及去重文档 6 篇）；冲突效应的全部结论只建立在这条证据上——样本极小，结论不得外推。
- anchor 分量分布：条目 anchor_state map[resolved:419]；Trust.anchor 取值分布 map[0.000:106 1.000:313]（取值数 2）。
- liveness 分支 `UNKNOWN`：样本量 **0** → 本轮**未检验**该分支（不是「没发现问题」）。
- Freshness：覆盖 313 / 419 候选。
- 高相关低 Trust 恢复率：分母 **0** → **指标无适用样本**（本轮没有「baseline 缺席但候选含低 Trust GT」的题）。
- λ=0.4 与 λ=0.0 的 GT 进终 6 差 **-2** 条（题级样本 17）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
- λ=0.8 与 λ=0.0 的 GT 进终 6 差 **-5** 条（题级样本 17）→ 单条证据级差异，**按噪声处理，不足以定 λ**。
## λ 结论口径（排序 churn ≠ 聚合指标增量）

- **排序 churn**：λ 各点与 λ=0 的排序差异最大 16 题（集合变化/仅顺序变化见上表）——排序层面确实动了。
- **聚合指标有差异**：各 λ 点的 GT 进终 6 / 串扰 / 外域不完全一致（见上表）→ 差异幅度需结合题级样本量判断。
## 已知边界
- 本结果为 local_git 范围的离线探针，不是企业试点结论。
- covered/not_covered 得分差只在对应候选存在时报告；无覆盖组为 null，不伪装 0。
- Freshness 不进入 Fuse；UNKNOWN/NOT_COVERED 的 trust_prior=0 且不自动否决（FinalScore=BaseSim）。
- `baseline_credit_fuse`（beta 准入门 + 无 Gov 资格门）、`credit_fuse_gated`（beta 准入门 + Gov 资格门）、`gov_fuse_v0(λ=0)`（beta 准入门 + Gov 资格门 + 纯相似度）三者互不等价，见上面归因。
- manifest 里的 Trust 是**静态审计值**（trust_basis=`static-audit`：其 query_project 取文档自己的项目 → scope_fit 恒 1.0）；
  扫描用的是**条目级 + 查询级重算**的 Trust（trust_basis=`evidence-recomputed`：anchor/alias/conflict 来自 hit.Meta，scope_fit 对照题目域）。
- scope_fit 口径：baseline credit 与 gov Trust 用**同一个**条目 scope 值（**条目事实** hit.Meta；缺失 → NOT_COVERED，
  **不**回落文档级 registration.entry_scope）+ **同一个**题目域集合（多域题命中任一域即贴合）；Mode A 也按题面域算贴合度（与检索是否按域过滤无关）。
- manifest 使用的 project_id：[project:beta-gov-bench-v1] —— **真实 project_id**（不是 `project:beta-*`），因此生产的 `[beta].namespace` 闸**不会**直接启用它；本轮仅离线扫描。
