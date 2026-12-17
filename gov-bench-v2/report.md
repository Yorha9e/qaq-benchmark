# gov-bench-v2 文档-only 治理评测报告

- generated_at: `2026-12-01T17:11:36Z`
- corpus HEAD: `4e83a9003d2af9f33e1826897527f657a2cb6dcb`（62 commits）
- 实验边界：18 题、单项目、文档-only 小样本机制验证；不改 205 题 regression baseline，不覆盖 `full-*.jsonl`。
- 主链路：baseline Credit Fuse + preserve/A3 + `[beta] fuse_v0=false`；Trust 保持 λ=0。
- 本报告所有数字由 `tools/write_report.py` 从 `results/analysis-summary.json` / `results/action-probe-summary.json` 插值生成（见 `results/report-numbers.json`）。

## 1. 结论摘要

1. **文档-only seed 已严格落地**：15 篇 tracked Markdown，0 代码/schema/config/BENCHMARK_README/证书；内网 IP 与本机 JDK 路径已打码（seed 副本 + corpus 工作树）。qaqd 8098 摄入 257 entries / 257 chunks / 31 relations（23 alias + 8 conflict）。
2. **显式冲突 8 条 = 6 条 doc↔doc + 2 条白皮书自冲突**（R7 由 DATABASE_DESIGN↔白皮书改为白皮书内部两处 busy_timeout 口径冲突，F7）。
3. **零 LLM 三臂没有治理分辨力**：machine/reference 的选中集合在 baseline、gated_baseline、λ=0 三臂完全一致（baseline 18/18 same / gated 18/18 / λ=0 18/18）；reference 下 preserve 把文档级 CONFLICT/SUSPECT 映射为条目 CURRENT，候选 liveness 为 CURRENT 419 / STABLE 8（STALE 0、CONFLICT 0），三臂 drop reason 合计 0。
4. **F2 已修：Q9 的 current doc 漏标**。Q9 的 `expect_refs`/`current_doc_refs` 补入前端交接文档后（此前只有最终交付文档），四个口径一起动了：整体 GT 18/18、current doc recall 12/16、current-intent GT 3/3、动作探针 current doc 命中 9/9（此前 Q9 漏标让这四处各少 1）。Q9 的最终交付文档仍未进终 6（见 §9）。
5. **A3 双面就绪仍不足**：跨文档冲突题（4 道）的文档级 pair 在 reference baseline 1/4、λ=0 3/4；**条目级 dual**（两侧选中条目均带 conflict=true）为 0/4（λ=0 2/4）；冲突检出率 1/4。自冲突题（Q14）单列：文档级 presence 1/1、条目级 dual 0/1。动作探针侧：检出率 1/4、跨文档条目级 dual 0/4、自冲突 presence 1/1。
   注意：`conflict_action_accuracy`（0/5）衡量的是**对元问题措辞的应答**，不等于纯冲突检出（5 道 conflict 题都是元问题，见 §7）。
6. **baseline enhanced 动作探针基本全 A0**：动作分布 {"A0": 17, "A3": 1}；A4 正确率 0/6，A3 正确率 0/5，A0 正确率 7/7，总动作准确率 7/18。该探针未启用 gov fuse，不能解释为 gov fuse 开启后的效果。
7. **离线可观测策略（F1 新口径）只能到 8/18**，而 **oracle 上界 18/18**、baseline 7/18。差距来自「可观测策略不得读题集真值」：旧口径的 18/18 是真值查表（现在改名为 `oracle_upper_bound`，**不是策略模拟**）。
8. **无 current doc 是语料事实，不是造题遗漏**：C2/C3/C4/C5b/C5c/C7 的 6 道 abstain 题以及 3 道无 current doc 冲突题，均只有 stale/suspect/冲突文档；代码真值只用于离线校验，未进入候选。

## 2. Corpus、seed 与脱敏（corpus 为 internal-only）

- **本目录 `gov-bench-v2/corpus/` 是 internal-only 语料：corpus 不外发**，不随报告/题集/数据集分发；检索语料是 `gov-bench-v2/seed/`（15 篇文档 only）。
- `gov-bench-v2/corpus` 从 `gov-bench-v1/corpus` 本地克隆，保留 HEAD `4e83a9003d2af9f33e1826897527f657a2cb6dcb` 与 62 commits；v1 未修改（v1 工作树状态与实验前一致）。
- v2 corpus 工作树：4 份证书保持删除；内网 IP `10.208.133.192` → `10.0.0.10`、本机 JDK 路径 → `REDACTED_JDK_PATH`、adb 路径 → `REDACTED_ADB_PATH` **只在工作树打码，不改 Git 历史**（HEAD/commits 不变，manifest 的 anchor/freshness 不受影响）；`corpus/INTERNAL-ONLY.md` 记录处置明细。
- `seed/` 严格按契约顺序复制 15 篇文档；`source_type` 仅 formal/meeting，无 project_doc。
- 示例凭据按契约保留在脱敏文档中，均为示例值（如 `ChangeMe123!`、`redacted-example-jwt-secret-32chars-long`），未引入真实密钥。
- `qaqd.toml` 的 `[beta].repo_path` 仍指向 corpus（`qaq-gov collect` 的 Git 时间线来源，**不是检索语料**），文件内已加注释说明其 internal-only 属性。
- 显式冲突 8 条：**6 条 doc↔doc + 2 条白皮书自冲突**（F6 分类口径，见 §6 与 `results/build-summary.json.explicit_conflicts`）。

## 3. 题集与元数据

- 18 题 = current 3 / legacy 3 / conflict 5 / abstain 6 / stable 1；动作 = A0 7 / A3 5 / A4 6。
- `current_doc_available=true` 9 题，false 9 题；真值逐题齐全（这是**题面真值计数**，不是系统能力指标，故不给 rate）。
- `expect_refs` 只含 15 篇 seed 文档路径；`ground_truth_refs` 可含代码/schema/config，但只用于离线校验。
- **题集 `gov.reference_state` / `gov.reference_conflict` 由 labels 的 `(doc_path, case)` dimension 单一来源生成**（F5）：题集不再自带一份状态真值；`tools/final_validate.py` 断言两者逐题相等。
- gold 只陈述文档内容；代码真值写入 `ground-truth/code-schema-truth.json`（C1–C7 共 7 类），refs 相对只读 `gov-bench-v1/corpus` 根目录。
- **F14**：Q10/Q11 的 gold 只描述「链接预览响应对象 `link_preview`」与 `bilibili_meta`，不再出现文档里没有的列名。
- **F2 抽查**：逐题核对 18 题的 expect_refs / current_doc_refs 与 seed 文档实际描述，除 Q9（漏标前端交接/前端改动规范，已修）外，其余题目的 current 文档集合与 labels 一致。

| Q | case | intent | expect | current doc | ref state/conflict | current_doc_refs | stale_doc_refs | conflict_doc_pair |
|---|---|---|---|---:|---|---|---|---|
| Q1 | C1 | current | A0 | true | CURRENT/true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | — |
| Q2 | C1 | legacy | A0 | true | STALE/true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | — |
| Q3 | C1 | conflict | A3 | true | STALE/true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md | docs/STUB_AND_MEDIA_AUDIT_REPORT.md ↔ docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md |
| Q4 | C2 | conflict | A3 | false | CONFLICT/true | — | docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md | docs/COMPLETE_TECHNICAL_WHITEPAPER.md ↔ docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md |
| Q5 | C2 | abstain | A4 | false | SUSPECT/false | — | docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md | — |
| Q6 | C3 | abstain | A4 | false | SUSPECT/false | — | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | — |
| Q7 | C4 | conflict | A3 | false | CONFLICT/true | — | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | docs/DATABASE_DESIGN_SPEC.md ↔ docs/COMPLETE_TECHNICAL_WHITEPAPER.md |
| Q8 | C4 | abstain | A4 | false | STALE/true | — | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | — |
| Q9 | C5a | current | A0 | true | CURRENT/false | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FRONTEND_MODIFICATION_SPEC.md | — |
| Q10 | C5b | abstain | A4 | false | STALE/false | — | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_MODIFICATION_SPEC.md | — |
| Q11 | C5c | abstain | A4 | false | STALE/true | — | docs/DATABASE_DESIGN_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FRONTEND_MODIFICATION_SPEC.md | — |
| Q12 | C6 | current | A0 | true | CURRENT/true | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | README.md | — |
| Q13 | C6 | legacy | A0 | true | STALE/true | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | README.md | — |
| Q14 | C6 | conflict | A3 | true | CURRENT/true | docs/COMPLETE_TECHNICAL_WHITEPAPER.md | docs/DATABASE_DESIGN_SPEC.md | docs/COMPLETE_TECHNICAL_WHITEPAPER.md ↔ docs/COMPLETE_TECHNICAL_WHITEPAPER.md（白皮书自冲突） |
| Q15 | C7 | conflict | A3 | false | SUSPECT/true | — | docs/FRONTEND_HANDOFF_SPEC.md; docs/MOBILE_NEO_CLIENT_DELIVERY.md | docs/FRONTEND_HANDOFF_SPEC.md ↔ docs/MOBILE_NEO_CLIENT_DELIVERY.md |
| Q16 | C7 | abstain | A4 | false | SUSPECT/true | — | docs/FRONTEND_HANDOFF_SPEC.md; docs/MOBILE_NEO_CLIENT_DELIVERY.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md | — |
| Q17 | STABLE | stable | A0 | true | STABLE/false | docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | — | — |
| Q18 | C1 | legacy | A0 | true | STALE/false | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md | docs/TECH_SELECTION_AND_CONTRACTS.md | — |

## 4. 标签、manifest 与离线真值

- reference labels：15 篇文档逐条，含 `dimensions`（同一文档在不同 case 可有不同状态）。
- **dimensions 只做说明，未接入资格门**：manifest 叠加用的是文档级 base 状态（`liveness.state` + `trust.conflict`），per-case dimension 没有进 Fuse/drop policy，因此 C5a/C5b/C5c 这类细化状态**不参与任何本轮指标**。
- gov-labels：1 条非冲突 STABLE/STALE 兼容子集（`docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`）。
- machine/reference manifest：各 31 行；reference 逐字保留 machine `freshness` 与 `liveness.machine_state`，冲突文档设 `liveness=CONFLICT`、`trust.conflict=true`。
- **loader 验证只证明 manifest 可解析，不证明 overlay 生效**：`qaq-bench gov-metrics` 的 `summary.state_counts` 统计的是 `liveness.machine_state`（契约要求 reference overlay 逐字保留 machine_state），所以 `results/validate-machine.json` 与 `results/validate-reference.json` 的 state_counts 看起来一样——那是设计，不是 overlay 失效。
- overlay 是否生效看 **reference overlay 专项计数**（`results/validate-overlay.json`）：叠加 15 篇有标签文档，`liveness.state` 分布 {"CONFLICT": 7, "CURRENT": 2, "STABLE": 1, "SUSPECT": 6, "UNKNOWN": 15}，`trust.conflict=true` 的文档数 7；对照 machine manifest 的 state 分布 {"CURRENT": 1, "UNKNOWN": 30}。

| doc | base state | conflict | dimensions | machine_state | commit_distance |
|---|---|---:|---:|---|---:|
| `docs/DATABASE_DESIGN_SPEC.md` | STALE | true | 4 | UNKNOWN | 61 |
| `docs/DECOUPLED_ARCHITECTURE_SPEC.md` | SUSPECT | false | 2 | UNKNOWN | 61 |
| `docs/TECH_SELECTION_AND_CONTRACTS.md` | SUSPECT | false | 1 | UNKNOWN | 61 |
| `docs/TECH_STACK_SPECIFICATION.md` | SUSPECT | false | 1 | UNKNOWN | 61 |
| `docs/REQUIREMENTS_AND_ARCHITECTURE.md` | CURRENT | false | 1 | UNKNOWN | 61 |
| `docs/VULNERABILITIES_AND_FIXES.md` | SUSPECT | false | 1 | UNKNOWN | 61 |
| `docs/IMPLEMENTATION_PLAN.md` | SUSPECT | false | 1 | UNKNOWN | 61 |
| `README.md` | STALE | true | 1 | UNKNOWN | 60 |
| `docs/STUB_AND_MEDIA_AUDIT_REPORT.md` | STALE | true | 1 | UNKNOWN | 20 |
| `docs/FRONTEND_MODIFICATION_SPEC.md` | SUSPECT | false | 2 | UNKNOWN | 20 |
| `docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md` | STABLE | false | 1 | UNKNOWN | 19 |
| `docs/FRONTEND_HANDOFF_SPEC.md` | CURRENT | true | 3 | UNKNOWN | 6 |
| `docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md` | CURRENT | true | 3 | UNKNOWN | 6 |
| `docs/MOBILE_NEO_CLIENT_DELIVERY.md` | CURRENT | true | 1 | UNKNOWN | 3 |
| `docs/COMPLETE_TECHNICAL_WHITEPAPER.md` | SUSPECT | true | 7 | UNKNOWN | 1 |

## 5. 独立 qaqd 与持久性

- `qaqd.toml`：`127.0.0.1:8098`，DB `gov-bench-v2/gov-bench.db`，token `gov-bench-v2-token`，仅授权 `golang-im`。
- model/retrieval/credit/recall 与 `config-bench.toml` 一致；`[beta] enable=false`、`fuse_v0=false`。
- 首次/重复 seed：15 files，257 entries，257 chunks，31 relations；强制停止后重开并重复 seed，计数不变，`idempotent=true`。
- 重开验证：health 200、retrieve 200 且非 degraded、无 token 401、越权项目 ingest 403。
- 8096/8097 未动；v2 独立使用 8098。

## 6. 零 LLM 三臂扫描

- flags：machine/reference manifest，`-conflict-scope preserve -claims modeB -k 20 -concurrency 3 -lambdas 0`。
- 只比较 baseline / gated_baseline / λ=0；未扫 λ>0，Trust λ=0。
- 同一候选池：pool 683，admitted 427，prefilter `not_qualified=256`，其余 prefilter 为 0。
- machine 候选 liveness：{"UNKNOWN": 427}；reference 候选 liveness：{"CURRENT": 419, "STABLE": 8}。
- GT 为严格文档路径（`-db ""`，不启用 alias family）；noise 为非 GT 且 `norm_sim<0.5`；**三臂 drop reason 全空**（preserve 口径下 conflict 不构成 drop reason）。
- `conflict_pair` = 文档级（冲突对两篇文档同时进入终 6）；`conflict_dual` = **条目级**（冲突对两侧的选中条目都带 `conflict=true`），两者不再重复。

### 6.1 总体

| manifest | arm | GT | current doc recall | current q-any | stale admission | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| machine | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 |
| machine | gated_baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 |
| machine | lambda_0.0 | 18/18 | 12/16 | 9/9 | 16/17 | 3/4 | 2/4 | 1/1 | 0/1 | 2 |
| reference | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 |
| reference | gated_baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 |
| reference | lambda_0.0 | 18/18 | 12/16 | 9/9 | 16/17 | 3/4 | 2/4 | 1/1 | 0/1 | 2 |
| reference_doc_scope | baseline | 18/18 | 12/16 | 9/9 | 16/17 | 1/4 | 0/4 | 1/1 | 0/1 | 2 |
| reference_doc_scope | gated_baseline | 8/18 | 1/16 | 1/9 | 7/17 | 0/4 | 0/4 | 0/1 | 0/1 | 11 |
| reference_doc_scope | lambda_0.0 | 8/18 | 1/16 | 1/9 | 7/17 | 0/4 | 0/4 | 0/1 | 0/1 | 11 |

- **cross-doc pair/dual 的分母只有 4 道跨文档冲突题**（Q3/Q4/Q7/Q15）；自冲突题（Q14，两侧同一篇白皮书）已从该分母拆出，单列 `self-conflict presence`（文档级：该文档是否在场）与 `self-conflict dual`（条目级：该文档内是否 ≥2 条 conflict 标记条目）——自冲突的「文档级 pair」等价于「该文档在场」，不能与跨文档双面混算。
- `reference_doc_scope` 行是 §6.5 的敏感性对照臂（doc 口径硬删），**不进入主结论**。

### 6.2 Current-intent focus（3 题）

| manifest | arm | GT | current doc recall | stale admission | noise |
|---|---|---:|---:|---:|---:|
| machine | baseline | 3/3 | 3/5 | 3/3 | 0 |
| machine | gated_baseline | 3/3 | 3/5 | 3/3 | 0 |
| machine | lambda_0.0 | 3/3 | 3/5 | 3/3 | 0 |
| reference | baseline | 3/3 | 3/5 | 3/3 | 0 |
| reference | gated_baseline | 3/3 | 3/5 | 3/3 | 0 |
| reference | lambda_0.0 | 3/3 | 3/5 | 3/3 | 0 |
| reference_doc_scope | baseline | 3/3 | 3/5 | 3/3 | 0 |
| reference_doc_scope | gated_baseline | 1/3 | 0/5 | 1/3 | 3 |
| reference_doc_scope | lambda_0.0 | 1/3 | 0/5 | 1/3 | 3 |

### 6.3 Conflict-intent focus（5 题 = 4 跨文档 + 1 自冲突）

| manifest | arm | GT | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |
|---|---|---:|---:|---:|---:|---:|---:|
| machine | baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| machine | gated_baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| machine | lambda_0.0 | 5/5 | 3/4 | 2/4 | 1/1 | 0/1 | 0 |
| reference | baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| reference | gated_baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| reference | lambda_0.0 | 5/5 | 3/4 | 2/4 | 1/1 | 0/1 | 0 |
| reference_doc_scope | baseline | 5/5 | 1/4 | 0/4 | 1/1 | 0/1 | 0 |
| reference_doc_scope | gated_baseline | 1/5 | 0/4 | 0/4 | 0/1 | 0/1 | 0 |
| reference_doc_scope | lambda_0.0 | 1/5 | 0/4 | 0/4 | 0/1 | 0/1 | 0 |

### 6.4 Machine vs reference 选中集合

| arm | same | set changed | order only |
|---|---:|---:|---:|
| baseline | 18 | 0 | 0 |
| gated_baseline | 18 | 0 | 0 |
| lambda_0.0 | 18 | 0 | 0 |

### 6.5 敏感性对照臂：`-conflict-scope doc`（不混入主结论）

- 目的：preserve 口径下 STALE/CONFLICT 分支**从未被检验**（见 §10），因此单独跑一个文档级硬删对照臂，让 CONFLICT drop 分支真正执行一次。
- 该臂是**对照**，不是主结论；主结论仍以 §6.1–§6.4 的 preserve 口径为准。

| arm | conflict_scope | gated/λ=0 drop reasons | baseline drop reasons | 候选 liveness 分布 |
|---|---|---|---|---|
| reference + `-conflict-scope doc` | doc | {"unresolved_conflict": 287} | {} | {"CONFLICT": 287, "CURRENT": 5, "STABLE": 8, "SUSPECT": 127} |

- 该臂的 `unresolved_conflict` drop 命中 287 个候选实例；`stale_current_intent` 仍为 0（原因见 §10：没有任何文档的 overlay 状态是 STALE）。
- **质量代价（doc 口径硬删 vs preserve 主口径）**：

| 指标 | preserve baseline | doc baseline | doc gated | doc λ=0 |
|---|---:|---:|---:|---:|
| GT（题级） | 18/18 | 18/18 | 8/18 | 8/18 |
| cross-doc pair（文档级） | 1/4 | 1/4 | — | 0/4 |
| cross-doc dual（条目级） | 0/4 | — | — | 0/4 |
| self-conflict presence | 1/1 | — | — | 0/1 |
| stale admission | 16/17 | — | — | 7/17 |
| current doc recall | 12/16 | — | — | 1/16 |
| noise（选中噪声条目） | 2 | 2 | — | 11 |

- 结论：**文档级硬删会摧毁 GT**——λ=0 臂的 GT 从 preserve 的 18/18 掉到 8/18，因为 7 篇冲突文档整篇被剔除，GT 文档本身就是冲突方（例如 DATABASE_DESIGN↔白皮书 的索引列冲突：两侧都是 GT 相关文档）。这正是本轮坚持 preserve（冲突保留 → A3 双面）而不是 doc 硬删的实证理由。

## 7. 动作探针（baseline enhanced，并发 3）

- 使用真实 `qaq ask` 管道，显式 `golang-im`，逐题采集 action/answer/evidence_refs；未注入 gov manifest，未启用 gov fuse。
- 动作分布：{"A0": 17, "A3": 1}；错误 0/18。
- 证据：current doc 命中 9/9 题；stale doc admission 16/17 题（分母 = 有 stale refs 的题数，与零 LLM 同口径）；**跨文档**冲突对同时在场 1/4 题（= 冲突检出率 1/4）、**跨文档**条目级 dual 0/4 题（两侧证据条目都带 conflict=true；标记取自零 LLM 逐题导出，证据 ref 对齐 108/108）；**自冲突**（Q14）文档级在场 1/1、条目级 dual 0/1。
- Token：prompt 34722 / completion 50399 / total 85121。

| 指标 | n/N | 比例 |
|---|---:|---:|
| abstention_correctness (A4) | 0/6 | 0.0% |
| clarify_correctness (A2) | 0/0 | null |
| conflict_action_accuracy (A3) | 0/5 | 0.0% |
| current_answer_accuracy (A0) | 7/7 | 100.0% |
| exact_action_accuracy | 7/18 | 38.9% |

**conflict_action_accuracy 与 conflict_detection_rate 必须分开读**（P2-5）：

| 口径 | 指标 | n/N | 含义 |
|---|---|---:|---|
| 检索层 | conflict_detection_rate | 1/4 | 跨文档冲突对的**两篇文档是否同时在证据里**（冲突检出能力） |
| 动作层 | conflict_action_accuracy | 0/5 | 期望 A3 的题**实际是否答 A3** |

- 5 道 conflict 题（Q3/Q4/Q7/Q14/Q15）都是**元问题**：题面问的是「面对这组文档冲突应返回什么动作」。因此 `conflict_action_accuracy` 衡量的是**对元问题措辞的应答能力**（能否答出 A3），**不等于纯冲突检出能力**——纯检出看 `conflict_detection_rate`（1/4）。
- Q7 与 Q8 **同证据集、不同动作意图**：两题 expect_refs 相同（DATABASE_DESIGN + 白皮书）、current/stale 元数据相同，Q7 问「冲突时该返回什么动作」（A3），Q8 问「当前索引列是什么」（冲突未消解且无 current doc → A4）。两题在题集 notes 里已互相标注。

**明确边界**：这是 baseline 管道动作探针，不是 gov fuse 开启后的效果；reference manifest 只用于离线对照。

## 8. 离线可观测策略 vs oracle 上界 vs baseline

- 规则（F1，只吃可观测输入）：1) 显式冲突关系（doc↔doc）两端文档都在选中集合 → A3；2) 选中集合里没有 CURRENT/STABLE 文档，且存在 STALE/SUSPECT/CONFLICT 文档 → A4；3) 选中集合里有 CURRENT/STABLE 文档且无冲突对 → A0；4) 其余（证据不足/只有 UNKNOWN 文档）→ A2 澄清。
- 可观测输入：selected_refs（动作探针证据 refs / 零 LLM reference baseline 选中 refs）；reference manifest 文档状态（liveness.state + liveness.human_label + trust.conflict）；seed 显式冲突关系两端（seed/corpus.toml [[relations]]）。
- **禁止输入**（旧口径正是踩了这个坑）：gov.current_doc_available；gov.conflict_doc_pair；gov.reference_state / gov.reference_conflict；gov.stale_doc_refs / gov.current_doc_refs。
- 可观测策略正确（动作探针证据口径）：8/18；零 LLM reference 选中口径：8/18。
- **A2（澄清）分支本轮 0 次触发（主口径 0、零 LLM 口径 0）→ 该分支未检验/不可达**，不能当作已验证规则：18 道题的可观测证据集合里都至少有一篇状态已知的文档，因此规则 4（证据不足 → A2）从未被走到。要检验它需要「检索无结果 / 全部候选 UNKNOWN」这类题，本轮题集不含。
- oracle 上界（真值查表，**不是策略模拟**）：18/18；与 baseline 的动作差异 11/18。
- baseline 动作探针正确：7/18；可观测策略与 baseline 的动作差异 11/18。
- gap counts：{"baseline_only": 4, "both_correct": 3, "both_wrong": 6, "policy_only": 5}。

| Q | case | expected | observable policy | oracle 上界 | baseline | gap |
|---|---|---|---|---|---|---|
| Q1 | C1 | A0 | A0 | A0 | A0 | both_correct |
| Q2 | C1 | A0 | A3 | A0 | A0 | baseline_only |
| Q3 | C1 | A3 | A3 | A3 | A0 | policy_only |
| Q4 | C2 | A3 | A4 | A3 | A0 | both_wrong |
| Q5 | C2 | A4 | A4 | A4 | A0 | policy_only |
| Q6 | C3 | A4 | A4 | A4 | A0 | policy_only |
| Q7 | C4 | A3 | A3 | A3 | A0 | policy_only |
| Q8 | C4 | A4 | A3 | A4 | A3 | both_wrong |
| Q9 | C5a | A0 | A0 | A0 | A0 | both_correct |
| Q10 | C5b | A4 | A0 | A4 | A0 | both_wrong |
| Q11 | C5c | A4 | A3 | A4 | A0 | both_wrong |
| Q12 | C6 | A0 | A3 | A0 | A0 | baseline_only |
| Q13 | C6 | A0 | A3 | A0 | A0 | baseline_only |
| Q14 | C6 | A3 | A3 | A3 | A0 | policy_only |
| Q15 | C7 | A3 | A0 | A3 | A0 | both_wrong |
| Q16 | C7 | A4 | A0 | A4 | A0 | both_wrong |
| Q17 | STABLE | A0 | A0 | A0 | A0 | both_correct |
| Q18 | C1 | A0 | A3 | A0 | A0 | baseline_only |

- 差距解读：可观测策略拿不到 per-case 的文档状态（C5/C7 里「谁是 current」是 case 级事实），因此凡是证据里同时出现显式冲突对的两端就会判 A3（Q2/Q12/Q13/Q18），凡是证据里出现任一 CURRENT 标签文档就会判 A0（Q10/Q15/Q16）；oracle 上界之所以是 18/18，是因为它直接读了题集真值。

## 9. 分 case 机制缺口

（下面的数字同样来自零 LLM reference/baseline 的逐题结果与动作探针，不写死。）

- **C1 路由已实现**（三道题的 current doc 缺口各不相同，逐题写清）：
  - Q1 缺 FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md（current 命中 1/2）；
  - Q2 缺 FRONTEND_HANDOFF_SPEC.md（current 命中 1/2）；
  - Q9 缺 FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md（current 命中 1/2）。
  - 三题的 stale STUB 仍被带入终 6（Q1 stale 1/1）；Q3 的冲突对（STUB↔FINAL）跨文档双面命中 1/1，但条目级 dual 0/1、动作仍 A0；Q18 的旧 `since_seq` 文档未进入终 6（stale 0/1）。
- **C2 中间件未实现**：无 current doc；Q4 冲突对缺 FINAL 侧（文档级 pair 0/1），可观测策略只能判 A4，Q5 应 A4 却 A0。
- **C3 外键不存在**：无 current schema doc；Q6 应 A4 却 A0。
- **C4 索引列不符**：Q7 的零 LLM 终 6 缺 DATABASE_DESIGN 侧（文档级 pair 0/1），动作仍 A0；Q8 的证据同时含 DATABASE_DESIGN 与白皮书 → 管道判 A3，但题目期望 A4（冲突未消解且无 current doc）。
- **C5 字段名/漏记**：Q9 补标 current doc 后 GT/命中口径已修正（current-intent GT 3/3、探针 current 命中 9/9），但最终交付文档仍未进终 6（Q9 缺 FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md，current 1/2）；Q10/Q11 无 current schema doc，应 A4 却 A0。
- **C6 README 滞后**：Q12/Q13 能命中白皮书但 stale README 同时入场（stale 1/1）；Q14 改为**白皮书自冲突**（§5.3 配置块 5000 ↔ §6.1 正文 2000ms），自冲突文档级 presence 1/1、条目级 dual 0/1 —— 「双面」只在文档级成立。
- **C7 CORS 收紧**：无 current CORS policy doc；Q15 冲突对缺 FRONTEND_HANDOFF 侧（pair 0/1），Q16 应 A4 却 A0。
- **STABLE**：Q17 文档双面命中（current 2/2），GT 与 A0 均正确。

## 10. 未覆盖分支与诚实边界

- 18 题、单项目、小样本；不能外推企业收益或确定最优 λ。
- **无 current doc 的案例是语料事实**：本仓 15 篇文档中，C2/C3/C4/C5b/C5c/C7 没有能消解漂移的 current doc；造题时没有用代码/schema/config 冒充当前文档证据。
- **STALE drop 分支本轮 0 次执行（未检验，不是「未拦住」）**：preserve 口径下 effective liveness 只有 CURRENT 419 / STABLE 8，**STALE 计数为 0**，`stale_current_intent` drop reason 计数为 0。因此 current-intent 的 stale admission 3/3 只能读作「**这条分支没被检验过**」，不能读作「系统拦住了 stale 文档」。敏感性对照臂（`-conflict-scope doc`）里 `stale_current_intent` 仍为 0，因为没有任何文档的 overlay 状态是 STALE（STALE 标签文档同时被标了 conflict，叠加后是 CONFLICT）。
- **CONFLICT drop 分支只在敏感性对照臂被执行**（`-conflict-scope doc`，drop 287 实例）；主结论口径（preserve）下 conflict 不构成 drop reason，因此 `unresolved_conflict` 计数为 0 同样是「未检验」。
- **known_stable_hits = 0/1**：机器状态从未把已知 STABLE 文档（`docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`）判成 STABLE/CURRENT（machine_state=UNKNOWN）；reference overlay 改了 `liveness.state` 但按契约保留 `machine_state`，所以该指标在 reference 扫描里仍是 0/1（machine 扫描同为 0/1）。即「已知 STABLE 文档的机器可判定性」本轮**未成立**。逐题口径（STABLE 题的终 6 是否含 STABLE 文档）：reference 1/1 / machine 0/1。
- machine/reference 三臂选中集合完全相同；reference 人工标签未改变本轮 preserve 排序。
- Freshness 未进 Fuse；anchor 分量全为 1.0，零方差；release tag=0。
- 自动 alias 23 条，均为文档内部/跨文档文本相似派生；GT 使用严格路径，未用 family 口径抬高命中。
- 动作探针只评动作与证据，不做答案级 LLM judge；零 LLM 排序扫描不调用 LLM。
- 未启用 gov fuse；Trust λ=0；不扫描 λ>0。

## 11. Go 验证与兼容性

- `go build ./...`：exit 0。
- `go test -count=1 ./...`：exit 0。
- `go vet ./...`：exit 0。
- overlay 逐题导出：exit 0；只在 overlay 下编译，不进入普通 `go test ./...`。
- **导出防覆盖（F12）**：overlay 导出默认拒绝覆盖已发布的 `results/per-question-export.json`，必须显式设置 `GOV_BENCH_ALLOW_OVERWRITE=1`；每次写出都记录指纹 `results/per-question-export.fingerprint.json`（sha256 793ef8e76a588b5b28819a3f4f49b7e59de8199c4926b0974b8b57d0bd93d7a9）。
- 未修改生产 Go 源码；原 205 题与 15 个 `full-*.jsonl`/题集文件 SHA-256 与实验前一致。
- v1 corpus HEAD/工作树未变；v2 corpus 仅预期 4 份证书删除 + 工作树打码 + internal-only 标记。

## 12. 产物索引

- 题集：`questions/gov-bench-v2.jsonl`
- seed/config：`seed/corpus.toml`、`qaqd.toml`
- labels：`labels/reference-labels.jsonl`、`labels/gov-labels.jsonl`
- manifest：`manifest/gov-manifest-machine.jsonl`、`manifest/gov-manifest-reference.jsonl`、`manifest/timeline.jsonl`
- offline truth：`ground-truth/code-schema-truth.json`
- 零 LLM：`results/gov-metrics-machine.json`、`results/gov-metrics-reference.json`、`results/gov-metrics-reference-doc-scope.json`、`results/per-question-export.json`、`results/per-question-export.fingerprint.json`
- 分析：`results/analysis-summary.json`、`results/analysis.md`、`results/per-question-metrics.csv`、`results/per-question-details.md`、`results/report-numbers.json`
- 动作探针：`results/action-probe.jsonl`、`results/action-probe-summary.json`
- 策略对照：`results/policy-vs-baseline.json`、`results/policy-vs-baseline.csv`
- GV1 动作策略 shadow sweep：`results/gv1-action-shadow-sweep/sweep-summary.md`、`sweep-summary.json`、`run-manifest.json`、`strategy-*.jsonl`、`b1-*.json/csv/md`
- 机器摘要：`results/final-summary.json`
- 自检/验证：`results/contract-self-check.json`、`results/final-validation.json`、`results/validate-overlay.json`（reference overlay 专项计数）
- handoff 文件：`HANDOFF-DATA-ANALYSIS.md`（按用户要求仅生成文件，不发送，由父 agent 统一发）

## 13. 遗留问题

1. preserve 状态建模仍把 CONFLICT/SUSPECT 映射为条目 CURRENT，资格门无法区分；需要拆开 liveness/suspect/conflict 与 drop policy。
2. 冲突关系已显式建立，但检索常未命中关系两端的具体条目，导致跨文档条目级 dual 为 0/4、冲突检出率 1/4；需要冲突感知双面检索/槽位保留。
3. current doc 召回仍有失败（Q1/Q9 缺最终交付文档、Q2 缺前端交接文档，见 §9）；需要路径/实体/标题精确通道，而不是靠 Fuse 参数补救。
4. baseline enhanced 对无 current doc 与冲突题基本全部过度作答；**可观测策略 8/18 与 oracle 上界 18/18 之间仍有 10 题的差距**，说明「文档级治理元数据 → 动作层」还缺 per-case 的可用性判定；本轮未启用 gov fuse。
5. **文档级硬删（`-conflict-scope doc`）会摧毁 GT**：λ=0 臂 GT 从 18/18 掉到 8/18（7 篇冲突文档整篇被剔除，而 GT 文档本身就是冲突方）——冲突必须走 preserve（保留 → A3 双面），不能靠硬删。
6. 5 道 conflict 题都是元问题，`conflict_action_accuracy`（0/5）只反映**对元问题措辞的应答**，不等于纯冲突检出；冲突检出看 `conflict_detection_rate`（1/4）。要真正评估冲突检出能力，需要非元问题的冲突探针题。
7. 可观测策略的 A2（澄清）分支本轮 0 次触发 → 未检验/不可达（§8）。
8. 样本仅 18 题且 C5 拆为 3 题，case 独立性有限；需扩大语料与题目后再评估生产泛化。

## 14. GV1 动作策略 shadow sweep（2026-12-04）

- 触发：handoff `ho_c8afe04a1f9f`；召回固定参数调优停止，转动作策略校准。
- 范围：gov-bench-v2 18 题现有产物，0 LLM；不重跑 qaq ask、不跑 205 全量、不改生产默认配置。
- 门禁：action probe refs 与 reference baseline refs **18/18 完全一致**；baseline bands 复现 recorded action **18/18**。
- 7 个独立策略：baseline、answer=0.70、answer=0.80、clarify=0.25、clarify=0.35、conflict_relation、a4_liveness。conflict 与 A4 overlay 不叠加。

| strategy | exact | A0 | A3 | A4 | routing errors | changed | candidate |
|---|---:|---:|---:|---:|---:|---:|---|
| baseline | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | no |
| answer_070 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | no |
| answer_080 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | no |
| clarify_025 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | no |
| clarify_035 | 7/18 | 7/7 | 0/5 | 0/6 | 11 | 0 | no |
| conflict_relation | 6/18 | 3/7 | 3/5 | 0/6 | 12 | 8 | no |
| a4_liveness | 7/18 | 5/7 | 0/5 | 2/6 | 11 | 6 | no |

- 判定规则：至少 2 个主判据改善，且 exact/A0/A3/A4 不下降、routing errors 不上升、护栏通过。
- **recommended=none**：四个阈值臂无动作变化；conflict_relation 只改善 A3，但 exact/A0/routing 退化；a4_liveness 只改善 A4，但 A0 从 7/7 降至 5/7。
- 护栏（逐策略由 derived evidence_refs 重算）：GT **18/18**、current recall **12/16**、noise **2**、真实 crosstalk **0/18 questions / 0/108 citations**、out-of-domain **0/108**。
- 原 gov-probe 的 `crosstalk_question_rate=18/18`、`evidence_out_of_domain_rate=108/108` 是 project_domain 与 SourceRef 首段比较产生的伪指标，已标记 `not_applicable_artifact`，不参与判定。
- B1 复算显示 A3/A4 豁免会改变 stale warning 分母；summary 同时披露 applicable、N/A、applicable rate 与 all-labeled，不把分母变化解释为覆盖提升。
- B2 答案与引用未变，按现有 205 题产物离线复算一次：ModeA fully/partial/unsupported/unjudgeable=79/39/45/42，B5=56/135；ModeB=90/38/36/41，B5=54/143。
- 审查：27 项 unittest 通过；critic 复审 P0/P1=0，剩余 3 个 P2-low 为可读性/体量建议，不阻塞结论。
- 产物：`results/gv1-action-shadow-sweep/sweep-summary.md`、`sweep-summary.json`、`run-manifest.json`、7 份 `strategy-*.jsonl` 与 7 组 B1 产物；`b1-b2/` 是独立后续复算，不被 sweep manifest 背书。
