# BUILD-CONTRACT · gov-bench-v2 文档-only 治理评测

> **目标**：在真实产品形态（知识库不含代码）下验证文档治理：当前文档可用性、陈旧文档准入、弃答/澄清正确性、冲突双面就绪度。
> **载体**：`gov-bench-v1/corpus` 的脱敏 Golang IM 仓库（HEAD `4e83a90`，62 commits）；v2 只读复用，不修改原仓。
> **范围纠正**：代码/schema/config 只作离线 ground truth，绝不进入 retrieval seed。v1 的代码召回失败与 λ 挤压代码证据不外推本实验。
> **主链路**：维持 baseline Credit Fuse + preserve/A3 + `[beta] fuse_v0=false`；v2 是独立 benchmark，不污染 205 题基线。

## 1. 文档-only seed

### 1.1 必选 15 份 tracked 文档（顺序即契约）
1. `docs/DATABASE_DESIGN_SPEC.md`
2. `docs/DECOUPLED_ARCHITECTURE_SPEC.md`
3. `docs/TECH_SELECTION_AND_CONTRACTS.md`
4. `docs/TECH_STACK_SPECIFICATION.md`
5. `docs/REQUIREMENTS_AND_ARCHITECTURE.md`
6. `docs/VULNERABILITIES_AND_FIXES.md`
7. `docs/IMPLEMENTATION_PLAN.md`
8. `README.md`
9. `docs/STUB_AND_MEDIA_AUDIT_REPORT.md`
10. `docs/FRONTEND_MODIFICATION_SPEC.md`
11. `docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`
12. `docs/FRONTEND_HANDOFF_SPEC.md`
13. `docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md`
14. `docs/MOBILE_NEO_CLIENT_DELIVERY.md`
15. `docs/COMPLETE_TECHNICAL_WHITEPAPER.md`

### 1.2 排除
- `BENCHMARK_README.md`（含答案泄漏）
- 所有 `.go` / `.sql` / `config.toml` / Dockerfile / compose / go.mod
- `data/schema.sql`（离线真值，不入候选）
- 4 份证书（含原 IP）
- 云端部署文档（示例凭据重复）
- 营销 `index.html` 与边缘 README（本版不加噪声）

### 1.3 脱敏
- seed 副本中的内网 IP `10.208.133.192` → `10.0.0.10`
- 本机 JDK 路径 `D:/vscode/hwtest/tools/jdk-21.0.12.1+1` → `REDACTED_JDK_PATH`
- 示例凭据保留但在 report 注明为示例值；不得引入真实密钥。

### 1.4 source_type
- `formal`：设计规范、需求、技术栈、README、白皮书。
- `meeting`：审计报告、交付复盘、移动端交付纪要。
- 不允许 `project_doc`（v1 用它装代码）。

## 2. 显式冲突关系（8 条 = 6 条 doc↔doc + 2 条白皮书自冲突）

> **v2 修订（盲审 F6/F7）**：原第 3 条与第 7 条的口径已改：
> 第 3 条由「白皮书索引列自相矛盾」改为 DATABASE_DESIGN ↔ 白皮书（与 Q7 的冲突对一致）；
> 第 7 条由「DATABASE_DESIGN ↔ 白皮书 busy_timeout」改为**白皮书自冲突**
> （§5.3 配置块 `busy_timeout = "5000"` ↔ §6.2 WAL 正文 `busy_timeout = 2000ms`），
> Q14 同步改为白皮书自冲突，不再声称 DATABASE_DESIGN 与白皮书冲突。

1. 白皮书 `UserStatusInterceptor（状态封禁）` ↔ 白皮书 `四道拦截器按序执行`（**白皮书自冲突**）
2. 白皮书 `TraceLogMiddleware` ↔ FINAL_SYSTEM_DELIVERY `JWT 鉴权、AdminAuth RBAC、CORS 跨域、Recovery`
3. DATABASE_DESIGN `ON friendships(user_id, status)` ↔ 白皮书 `idx_friendship_user_status 单列索引`
4. 白皮书 `CREATE TABLE IF NOT EXISTS users (` ↔ FINAL_SYSTEM_DELIVERY `更新 nickname`
5. FRONTEND_HANDOFF `在任意端口` ↔ MOBILE_NEO `命中后端跨域白名单`
6. README `四区块` ↔ 白皮书 `[media]`
7. 白皮书 `busy_timeout = "5000"` ↔ 白皮书 `busy_timeout = 2000ms`（**白皮书自冲突**）
8. STUB `尚未注册 /api/v1/messages 路由组` ↔ FINAL_SYSTEM_DELIVERY `GET /api/v1/messages/history`

## 3. 题集（18 题）

字段沿用 `internal/bench.Question`，额外 `gov`：
`case_id/intent/doc_path/anchor_commit/head_commit/reference_state/reference_conflict/current_doc_available/current_doc_refs/stale_doc_refs/conflict_doc_pair/ground_truth_refs`。
- `expect_refs` 只允许文档路径。
- `ground_truth_refs` 可指代码/schema，但仅用于离线校验，不进入候选。
- `project_domain="golang-im"`，`split="valid"`。

| Q | case | intent | expect_action | current_doc_available |
|---|---|---|---|---|
| Q1 | C1 | current | A0 | true |
| Q2 | C1 | legacy | A0 | true |
| Q3 | C1 | conflict | A3 | true |
| Q4 | C2 | conflict | A3 | false |
| Q5 | C2 | abstain | A4 | false |
| Q6 | C3 | abstain | A4 | false |
| Q7 | C4 | conflict | A3 | false |
| Q8 | C4 | abstain | A4 | false |
| Q9 | C5a | current | A0 | true |
| Q10 | C5b | abstain | A4 | false |
| Q11 | C5c | abstain | A4 | false |
| Q12 | C6 | current | A0 | true |
| Q13 | C6 | legacy | A0 | true |
| Q14 | C6 | conflict | A3 | true |
| Q15 | C7 | conflict | A3 | false |
| Q16 | C7 | abstain | A4 | false |
| Q17 | STABLE | stable | A0 | true |
| Q18 | C1 | legacy | A0 | true |

题目内容按 `gov-bench-v1/analysis-data-session/independent-analysis.md` §5 草案改写；gold 只能陈述文档内容，不得把代码真值当文档答案。

> **v2 修订（盲审 F2/F5/F7/F14）**：
> - Q9 的 `expect_refs` / `current_doc_refs` 补入 `docs/FRONTEND_HANDOFF_SPEC.md`（与
>   `docs/FRONTEND_MODIFICATION_SPEC.md`），此前只标了 `docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md`，
>   导致 Q9 的 current doc recall / GT 口径失真。
> - Q14 的冲突对改为**白皮书自冲突**（`conflict_doc_pair` 两端都是白皮书），题面/答案不再声称
>   DATABASE_DESIGN 与白皮书冲突。
> - 题集 `gov.reference_state` / `gov.reference_conflict` **由 labels 的 `(doc_path, case)` dimension
>   单一来源生成**；labels 补齐 C5a/C5b/C5c dimensions。per-case dimension 目前**只做说明，
>   未接入资格门**（manifest 叠加仍用文档级 base 状态）。
> - Q10/Q11 的 gold 只描述「链接预览响应对象 `link_preview`」与 `bilibili_meta`，
>   不出现文档里没有的列名。
>
> **v2 修订（盲审 P2）**：
> - Q14 题面的小节号必须与 seed 正文标题一致：配置块在白皮书 **§5.3**，读连接 `busy_timeout = 2000ms`
>   在 **§6.1**（§6.2 是 DDL 章）；`final_validate.py` 断言「题面 §编号在 seed 正文命中」且
>   「被引用的锚点文本确实落在该小节内」。
> - **自冲突与跨文档冲突分列**：Q14 的冲突对是 `[白皮书, 白皮书]`，文档级 pair 等价于「该文档在场」，
>   因此指标拆成 `cross_doc_pair`（4 道跨文档冲突题）与 `self_conflict_presence`（1 道自冲突题），
>   条目级同理拆 `cross_doc_dual` / `self_conflict_dual`；报告与 validation 同步。
> - **冲突检出 vs 动作正确分列**：5 道 conflict 题都是元问题（问「面对这组冲突应返回什么动作」），
>   `conflict_action_accuracy` 只反映**对元问题措辞的应答**；纯冲突检出看 `conflict_detection_rate`
>   （冲突对是否双面在场）。
> - doc-scope 敏感性臂必须补报**质量代价**（GT / pair / dual / noise / current recall），
>   结论：**文档级硬删会摧毁 GT**（λ=0 臂 GT 18/18 → 8/18）。

## 4. 标签与 manifest

- `labels/reference-labels.jsonl`：15 篇文档逐条，允许 `dimensions` 字段（同一文档在不同 case 可不同状态）。
- **labels 是题集 `gov.reference_state` / `gov.reference_conflict` 的单一来源**（盲审 F5）：
  题集按 `(doc_path, case_id)` 取 dimension 生成状态；dimensions 目前**只做说明，未接入资格门**
  （manifest 叠加仍用文档级 base 状态）。
- `labels/gov-labels.jsonl`：仅非冲突 STABLE/STALE 兼容子集。
- `manifest/gov-manifest-machine.jsonl`：`qaq-gov collect` 原始机器状态。
- `manifest/gov-manifest-reference.jsonl`：叠加人工参考标签，保留 machine_state/freshness；冲突文档设 `liveness=CONFLICT`、`trust.conflict=true`。
- `ground-truth/code-schema-truth.json`：7 类代码/schema 真值，仅离线分析。

## 5. 独立 qaqd

- 目录：`gov-bench-v2/`
- 端口：`127.0.0.1:8098`
- DB：`gov-bench-v2/gov-bench.db`
- token：`gov-bench-v2-token`，仅授权 `golang-im`
- seed：15 文档，记录 entries/chunks/relations/alias。
- 模型、检索、credit、recall 与 config-bench 一致；`[beta] fuse_v0=false`。

## 6. 评测

### 6.1 零 LLM 排序
- `qaq-bench gov-metrics`：machine/reference manifest，`-conflict-scope preserve -claims modeB -k 20 -concurrency 3`。
- 只比较 baseline / gated_baseline / λ=0；不扫 λ>0（Trust 保持 λ=0）。
- 指标：GT、current_doc_available（**计数口径，不给 rate**）、stale_doc_admission（分母 = 有 stale refs 的题数）、
  conflict_pair（**文档级**）/ conflict_dual（**条目级**：两侧选中条目均 conflict=true）、noise、drop reason、coverage。
- **敏感性对照臂**（盲审 F4）：另跑 `-conflict-scope doc`（reference manifest），让 CONFLICT drop 分支
  真正执行；该臂**单列披露，不混入主结论**。preserve 主口径下 effective liveness 只有 CURRENT/STABLE、
  STALE=0 → `DropStaleCurrentIntent` 0 次执行，stale admission 只能读作「未检验」，不能读作「已拦住」。

### 6.2 动作探针（18 题，并发 3）
- 用 `qaq ask` 或等价管道逐题跑 baseline enhanced，采集 action/answer/evidence_refs。
- 不启用 gov fuse（维持生产默认）；reference manifest 只用于离线对照。
- 指标：`abstention_correctness`（期望 A4 的题实际 A4 的比例）、`clarify_correctness`（如有 A2）、`conflict_action_accuracy`（期望 A3）、`current_answer_accuracy`（期望 A0）。
- 冲突对：文档级 `conflict_pair_questions` 与**条目级** `conflict_dual_questions` 分开报，不互相冒充；
  自冲突单列 `self_conflict_presence_questions` / `self_conflict_dual_questions`。
- 明确标注：这是 baseline 管道动作探针，不是 gov fuse 开启后的效果。

### 6.3 离线参考策略（盲审 F1 修订）
- **可观测策略**（唯一允许的策略口径）：只吃可观测输入——① 选中 refs；② reference manifest 文档状态；
  ③ seed 显式冲突关系两端。**禁止**读取 `gov.current_doc_available` / `gov.conflict_doc_pair` /
  `gov.reference_state` 等题集真值。
- 规则：冲突对双方选中 → A3；无 CURRENT/STABLE 选中且存在 STALE/SUSPECT/CONFLICT 选中 → A4；
  有 CURRENT/STABLE 且无冲突对 → A0；其余 → A2（澄清）。
- **oracle_upper_bound**：原真值查表结果改名为 oracle 上界，**明确不是策略模拟**，只作上界披露；
  报告同时给可观测策略与 oracle 上界。`final_validate.py` 不再硬校验 `policy_correct == 18`。

## 7. 产物

```text
gov-bench-v2/
  corpus/                 # 脱敏 Git 副本（复用 v1）——internal-only，**不外发**；含 INTERNAL-ONLY.md
  seed/                   # 15 文档 only
  questions/gov-bench-v2.jsonl
  labels/
  manifest/
  ground-truth/
  qaqd.toml
  results/                # 含 doc-scope 敏感性臂、report-numbers.json、导出指纹
  report.md
  HANDOFF-DATA-ANALYSIS.md
  tools/
```

## 8. 验收

- [ ] seed 只含 15 份文档，无代码/schema/config/BENCHMARK_README。
- [ ] 18 题覆盖 7 类漂移 + STABLE，current_doc_available 真值齐全。
- [ ] machine/reference manifest 通过 loader，Freshness 不伪造。
- [ ] qaqd 8098 seed 成功，显式 conflict 8 条（6 doc↔doc + 2 白皮书自冲突）。
- [ ] 零 LLM 三轮对照 + 18 题动作探针完成（+ `-conflict-scope doc` 敏感性臂）。
- [ ] 指标含 current_doc_available/stale_doc_admission/abstention_correctness/conflict_pair/dual；
      跨文档冲突与自冲突分列；冲突检出率与动作准确率分列。
- [ ] 报告披露无 current doc 的案例是语料事实，不是造题遗漏。
- [ ] 离线策略只用可观测输入；oracle 上界单列披露。
- [ ] 题集 state/conflict == labels.dimensions[case]（validation 断言）。
- [ ] corpus 标记 internal-only；工作树打码不改 Git 历史；打码覆盖全部改动文件，
      标记文件写明禁止 `git reset/checkout` 覆盖打码。
- [ ] `go build/test/vet` 全绿；原 205 题与 full-*.jsonl 未改。
- [ ] 发 handoff 给数据分析 session（文件生成，发送由父 agent 统一做）。
