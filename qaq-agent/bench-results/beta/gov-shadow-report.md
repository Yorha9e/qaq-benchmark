# Beta Gov Shadow Report

- generated_at: 2026-12-01T05:40:31Z
- scope: **local_git**
- schema_version: gov-v2
- 结论边界：本机 Git/本地语料机制验证，不代表企业 GitLab 权限、审批或生产覆盖。

## 1. 仓库与性能

| repo | HEAD | branch | commits | merges | tags/releases | docs | covered | duration_ms |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `D:/vscode/dsh` | `1355e1f7cd7417833eacb92ac4b272b0c2254a01` | port/alasol-on-dsh | 25877 | 9645 | 38/38 | 5329 | 5329 | 54764 |
| `D:/vscode/alasol-gui` | `e2250ae805e76c7401f03addd85609c00fd863ae` | master | 31 | 0 | 0/0 | 5 | 5 | 317 |
- 非 Git 语料文档：8723（Freshness/Liveness 显式 `NOT_COVERED`）。

## 2. 覆盖类指标（n/N）

| metric | n/N | rate |
|---|---:|---:|
| Timeline 项目覆盖率 | 2/2 | 1.0000 |
| anchor_commit 绑定率 | 5334/14057 | 0.3795 |
| Trust 可计算率 | 14057/14057 | 1.0000 |
| Freshness 可计算率 | 5334/14057 | 0.3795 |
| Liveness 已检查率 | 5334/14057 | 0.3795 |
| NOT_COVERED 占比 | 8723/14057 | 0.6205 |
| UNKNOWN 占比 | 5334/14057 | 0.3795 |

## 3. Liveness 状态分布

- NOT_COVERED: 8723
- UNKNOWN: 5334
- CURRENT: 0
- STABLE: 0
- SUSPECT: 0
- STALE: 0
- CONFLICT: 0

## 4. 人工标签对照

- 标签数：12（STABLE=5，STALE=7）
- 匹配结果：matched=12 / total=12（未匹配 0 条——不静默丢弃，否则会抬高分母的说服力）

| metric | n/N | rate |
|---|---:|---:|
| known-stable 命中（机器 CURRENT/STABLE） | 0/5 | 0.0000 |
| known-stale 命中（机器 STALE） | 0/7 | 0.0000 |
| STABLE 误标率（人工 STABLE 且机器 STALE/CONFLICT） | 0/5 | 0.0000 |
| STALE 漏判率（人工 STALE 且机器非 STALE） | 7/7 | 1.0000 |
| SUSPECT 精确率（预测 SUSPECT 且人工 STALE） | 0/0 | null |

| project | doc | human | machine | hit |
|---|---|---|---|---|
| `project:beta-gov` | `.agents/notes/README.md` | STABLE | UNKNOWN | false |
| `project:beta-gov` | `.agents/notes/archived/AGENTS.md` | STALE | UNKNOWN | false |
| `project:beta-gov` | `.agents/notes/archived/architecture/2026-06-11-content-block-vocabulary.md` | STALE | UNKNOWN | false |
| `project:beta-gov` | `.agents/notes/archived/architecture/2026-07-05-windows-jsonl-durable-publish.md` | STALE | UNKNOWN | false |
| `project:beta-gov` | `.agents/notes/implemented/architecture/2026-09-08-desktop-bundled-runtime-and-external-plugins.md` | STABLE | UNKNOWN | false |
| `project:beta-gov` | `.agents/notes/implemented/architecture/2026-10-20-session-team-mode.zh.md` | STABLE | UNKNOWN | false |
| `project:beta-gov` | `README.md` | STABLE | UNKNOWN | false |
| `project:beta-gov-alasol-gui` | `DELIVERY.md` | STALE | UNKNOWN | false |
| `project:beta-gov-alasol-gui` | `GUI-CONTRACT.md` | STALE | UNKNOWN | false |
| `project:beta-gov-alasol-gui` | `README.md` | STALE | UNKNOWN | false |
| `project:beta-gov-alasol-gui` | `REPORT.md` | STALE | UNKNOWN | false |
| `project:beta-gov-alasol-gui` | `THEME-HANDOFF.md` | STABLE | UNKNOWN | false |

## 5. Shadow 行为不变自证

- 确定性 replay 前后对照：status=ok，compared=15，diff_count=0
- projection: `qid, baseline, claims_mode, action, a2_subtype, answer, answer_credit, citations, evidence_refs, signals, metrics, double_sided, error, finish_reason`
- 排除字段：trace_id/run_id/run_at/latency_ms/tokens/judge（运行元数据与评判开销，不作为检索/答案行为投影）。
- proof_note: 确定性 replay：前后同 15 题、同检索、同证据，core+full 投影逐题一致（diff=0）。实跑（真实模型 step-5-preview，temperature=0）单独披露：core 投影 0/15 有差异，full 投影 12/15 有差异（自由文本答案/引用/派生 metrics 的采样噪声；core 投影在历次实跑中可能出现 0–1 题差异，来自 P1 路由的模型采样，不来自 gov 层）。
- 确定性 replay 逐题 diff = **空**。
- **对照口径声明**：before/after 两份结果都由**当前代码**产出（WP 之前的二进制未留存）。
  因此该对照证明的是「开启 gov 后行为零变化」，**不能**证明「与 WP 之前的代码逐字一致」；
  「旧口径未被破坏」另由 §8 兼容决策保证（benchmark runner 默认 legacy 资格门，冻结归档口径）。
- **实跑（真实模型）对照单独披露**：确定性 replay 不能代表真实模型的采样噪声，两者必须分开看。
  - 实跑对照：model=step-5-preview，temperature=0.00，rows=15
  - core 投影（action/answer_credit/evidence_refs/signals/double_sided）：diff=0/15
  - full 投影（core + 自由文本 answer/citations/metrics）：diff=12/15 —— 采样差异如实列出，不冒充逐字一致
  - 差异字段分布：answer=12, citations=4, metrics=4
  - note: Live free-form answers/citations are sampler-dependent; core 投影若有差异，来源是模型采样（例如 P1 路由的 intent/project 推断），不是 gov 层——gov 只写 manifest 与结果扩展块，不参与检索/排序/答案。

## 6. Fuse V0 与遗留边界

- `[beta] fuse_v0=false` 保持默认关；shadow 只写 manifest，不参与检索/排序/答案。
- λ 离线扫描由 `qaq-bench gov-metrics -server ...` 产出；Freshness 不进 Fuse，UNKNOWN/NOT_COVERED 中性。
- 距离是 Git 版本间隔，不是代码依赖图；changed_loc_distance 在“anchor=最后实质变更”定义下为 0。
- `release_distance` = 到**最近可达 release tag** 的 commit 间隔（只算 release tag，方向记 provenance）；`metric_version=git-distance-v2`。
- 人工标签为本地人工复核样本，不是企业审批或永久 STABLE 授权；V0 不做自动 GC。
