# Benchmark 扩展设计：Trust / Freshness / Liveness

> **generated_at**：2026-12-01T02:07:58Z | **状态**：设计草案 | **目标**：在不破坏现有 benchmark 基线的前提下，增加文档治理能力的可计算、可分组、可审计指标。
> **边界**：当前只在本机仓库和本地语料验证；企业内部指标必须等真实载体接入后再报告。

---

## 1. 设计原则

1. **基线冻结**：现有 Mode A/B/naive 和已有指标保持可复现。
2. **增量加字段**：新信号作为新字段和新分簇，不覆盖旧结果。
3. **本机与企业分开报告**：明确标注 `local_git` / `pilot_enterprise`。
4. **覆盖度优先**：先报告有没有数据，再报告分数。
5. **UNKNOWN 不自动否决**：指标必须能识别覆盖偏差。
6. **机器信号与人工标签分开**：Freshness 是计算值，Liveness 是状态/标签。
7. **GC 不进入 V0 验收**：只验证标记、软隔离和审计，不验证自动删除。

---

## 2. 新增逐题/逐证据字段

### 2.1 Trust

```text
trust.auth
trust.scope_fit
trust.anchor
trust.alias_penalty
trust.score
trust.explanation
trust.source
```

要求：

- 保留分量，不只存总分；
- 记录来源类型和映射版本；
- 不存上传方自报的最终 Trust。

### 2.2 Freshness

```text
freshness.anchor_commit
freshness.head_commit
freshness.commit_distance
freshness.changed_loc_distance
freshness.release_distance
freshness.wall_time_distance
freshness.coverage
freshness.metric_version
```

要求：

- 距离是原始计算值；
- 不把距离直接当 Liveness；
- 无 Git 覆盖时显式 `NOT_COVERED`。

### 2.3 Liveness

```text
liveness.state
liveness.confidence
liveness.source
liveness.evidence_refs
liveness.human_label
liveness.labeled_by
liveness.labeled_at
liveness.validated_at_commit
liveness.superseded_by
```

状态建议：

```text
NOT_COVERED
UNKNOWN
CURRENT
STABLE
SUSPECT
STALE
CONFLICT
```

要求：

- 机器状态与人工标签分开；
- `STABLE/STALE` 必须可审计；
- `UNKNOWN` 与 `NOT_COVERED` 严格区分。

### 2.4 Fuse

```text
fuse.base_sim
fuse.trust_prior
fuse.trust_weight
fuse.freshness_delta
fuse.liveness_delta
fuse.relation_boost
fuse.final
fuse.eligible
fuse.drop_reason
```

要求：

- 每个修正项可回放；
- 资格门删除原因必须落盘；
- V0 只启用 `base_sim + trust_prior`。

---

## 3. 新增聚合指标

### 3.1 覆盖指标

- Git Timeline 项目覆盖率；
- 文档 anchor commit 绑定率；
- Trust 可计算率；
- Freshness 可计算率；
- Liveness 已检查率；
- `NOT_COVERED` 占比；
- `UNKNOWN` 占比。

### 3.2 Freshness 指标

- commit distance 分布：P50/P90/P95；
- changed LOC distance 分布；
- release distance 分布；
- 高风险距离文档占比；
- 距离与人工 `stale/suspect` 标签的相关性；
- 稳定项目与快速项目的分布差异。

### 3.3 Liveness 指标

- `STABLE` 误标率；
- `STALE` 漏判率；
- `SUSPECT` 精确率；
- `SUSPECT` 复核转化率；
- `UNKNOWN` 被错误否决率；
- `NOT_COVERED` 被错误降权率；
- 状态迁移可追溯率。

### 3.4 Trust 指标

- Trust 分量缺失率；
- Trust 与人工“来源可靠性”标签一致性；
- 高相关低 Trust 证据被冤杀率；
- 低 Trust 证据进入最终证据集比例；
- Trust 解释字段完整率。

### 3.5 Fuse 指标

- V0 Fuse 相对 baseline 的排序变化；
- 高相关证据恢复率；
- 低相关噪声进入率；
- 资格门删除率及原因分布；
- `covered / not_covered` 两组的得分差；
- Trust 权重敏感性。

### 3.6 问答护栏

现有指标继续作为硬护栏：

- `gt_cited`；
- `gt_absent`；
- 在场未用；
- 串扰；
- 证据集外域；
- `machine_ok`；
- B5；
- judge 正确率；
- 延迟与 token 成本。

---

## 4. 数据集分片

### 4.1 本机 Git 仓库

- 文档路径；
- anchor commit；
- HEAD；
- Owner/来源；
- 人工标注子集。

### 4.2 合成时间线场景

用于验证机制边界：

- 快速迭代项目；
- 稳定项目；
- 代码先变、文档后变；
- 文档已追上代码；
- 实体重命名；
- 实体删除；
- legacy 查询；
- 无 Git 覆盖文档。

### 4.3 真实试点项目

仅在获得真实载体后启用：

- 多文档真实项目；
- 企业 GitLab；
- 人工稳定/过时标签；
- 运营复核记录。

报告必须标注 `pilot_enterprise`，不得与本机结果混算。

---

## 5. 实验矩阵

| 实验 | 变量 | 目的 |
|---|---|---|
| E0 | 当前 baseline | 冻结参照 |
| E1 | Trust-only Fuse | 验证 Trust 先验是否减少冤杀 |
| E2 | Freshness shadow | 只计算和分簇，不影响答案 |
| E3 | Liveness gate | 验证 STALE 当前意图排除、UNKNOWN 中性 |
| E4 | 关系 boost | 后续实验，V0 不启用 |
| E5 | 企业 manifest | 复赛/决赛试点 |

每个实验必须同题、同语料、同预算，并报告覆盖度。

---

## 6. 核心验收标准

### V0 必须通过

- 本机 Timeline/Freshness 可复现；
- Trust 分量完整；
- `NOT_COVERED/UNKNOWN` 不被自动否决；
- E1 不降低 `gt_cited`；
- 串扰、外域不恶化；
- 所有新字段有 provenance；
- 报告明确写“本机调参”。

### 进入真实试点前

- 至少一个真实项目完成 manifest 接入；
- 人工标注样本达到可分析规模；
- 覆盖偏差可量化；
- 运营复核流程可执行；
- shadow mode 不改变线上答案。

---

## 7. 诚实报告模板

每次 benchmark 报告必须包含：

```text
数据范围：local_git / pilot_enterprise
仓库/项目：
语料版本：
HEAD：
指标版本：
Trust 映射版本：
Freshness 指标版本：
Liveness 标签来源：
覆盖度：
未覆盖占比：
已知限制：
结论适用范围：
```

禁止把本机调参结果表述为企业已验证效果。

---

## 8. 当前不做

- 自动 GC 评分；
- 完整依赖图覆盖率；
- 企业级权限指标；
- Orbit 图谱效果；
- 关系级联召回收益；
- 未接入真实数据的企业准确率。

---

## 9. 关联文档

- `演进路线-文档治理聚合问答Agent-2026-12-01.md`
- `需求调研-企业GitLab文档治理接入-2026-12-01.md`
- `产品文档-Credit与项目时间线-v0-2026-11-30.md`
- `交流分析session过程-Credit迭代讨论-2026-11-30.md`
