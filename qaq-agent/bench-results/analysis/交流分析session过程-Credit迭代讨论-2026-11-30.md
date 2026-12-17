# 交流分析 Session 过程：Credit 迭代讨论

> **generated_at**：2026-11-30T15:27:49Z | **阶段**：Credit 角色定义与项目时间线讨论 | **状态**：讨论中，架构未定稿
> **性质**：记录本轮从“Credit 随时间衰减”到“Git Timeline + Freshness + Liveness”的完整思考过程；错误不删除，候选方案不冒充决策。
> **关联**：`未决问题-存活验证与项目迭代画像-2026-11-30.md`、`阶段总结-召回侧收官与credit迭代启动-2026-11-30.md`

---

## 0. 30 秒恢复

- 本轮起点是用户指出：Credit 如果完全依赖文档更新时间，快速迭代项目会“文档还没衰减就已经过时”，稳定项目又会“权威文档因时间被无谓削弱”。
- 讨论先后经过：项目迭代信号 → Git Timeline → 实体依赖图 → 平台能力边界 → 本地/CI 索引 → A/B 路线 → 级联召回与 GC → Trust/Freshness/Liveness → UNKNOWN 覆盖偏差。
- 用户最后校正了 Freshness 的含义：**Freshness 不依赖真实依赖关系，只表示当前 Git HEAD 与文档版本之间的距离；可以用提交数、代码变更行数或其他间隔指标。**
- 当前明确方向：**Git Timeline 作为事件源；A（文档到实体/文件的关系索引）优先；B（传统完整依赖图）推后；路由问题暂缓。**
- 仍未定案：Freshness 的具体度量与阈值、Liveness 状态机、Credit 角色边界、GC 传播规则、关系级联召回参数。

---

## 1. 起点：定时衰减无法适应不同项目速度

用户提出的问题非常具体：

- 快速迭代项目：文本还没有到定时衰减周期，内容可能已经过时；
- 稳定项目：权威文档可能很少变化，却会因“很久没更新”被定时削弱；
- 因此需要一种随项目真实迭代更新的 Credit 机制，并可能形成项目侧写/指纹。

当时的判断是：方向成立，但不能把“项目迭代次数”直接映射成“所有文档统一扣分”。项目级迭代太粗，改了计费模块不应该让认证文档一起失效。

**本轮第一个关键区分：**

```text
项目变更事件 → 受影响实体/模块 → 依赖这些实体的证据 → 更新 Liveness
```

而不是：

```text
项目迭代 +1 → 全项目所有文档 Credit 下降
```

---

## 2. 从“项目迭代步数”到“项目真实变更”

讨论进一步发现，“迭代次数”本身也不够准确：

- commit 数噪声大；
- PR 数受拆分方式影响；
- 文档 ingest 数只代表知识接入，不代表研发迭代；
- 真正有用的是语义变化：符号删除、API 变更、配置迁移、方案替换。

因此提出项目画像/指纹的方向，包括：

- 领域速度；
- 权威事实源；
- 工程节奏；
- 当前实体清单；
- 迁移/废弃关系；
- 各模块变更速度。

但此时还没有决定具体存储和计算方式。

---

## 3. Git Timeline 的提出

用户提出：维护项目 Git 记录，用 Git 历史获得实体变更信息，并在公司内部传播。

这里形成了一个重要认识：

- **Git 回答“项目发生了什么变化”；**
- **依赖图回答“这个变化影响了谁”。**

Git 是必要的事实源，但不是完整依赖关系来源。

当前代码事实也支持这一判断：

- `[fact]` 现有 `events` 主要记录知识 `ingest` 和用户 `feedback`，不是项目研发迭代。来源：`internal/server/service.go:269`、`internal/server/feedback.go:16`。
- `[fact]` 现有 `adapter` 只负责 md/text/structured 内容切块，不是代码仓库事件适配器。来源：`internal/adapter/adapter.go:1`。
- `[fact]` `entries` 已保存 `version / supersedes_id / created_seq / updated_seq`，`events` 已保存 `seq / wall_ts`，可以作为 Timeline 的基础零件。来源：`internal/store/store.go:48`、`internal/store/store.go:94`。

---

## 4. 依赖图难点与平台能力边界

用户担心：QAQ 无法承载 GitLab 级复杂任务，除非预留外部代码仓库接口；同时询问大部分代码仓库是否已有自动依赖图能力。

本轮做了官方资料核对，结论是：**大多数平台有自动化能力，但不等于大多数仓库有“我们需要的实体依赖图”。**

### 4.1 包依赖图不等于代码依赖图

- GitHub Dependency Graph 主要来自清单和锁文件，描述仓库依赖的包和生态系统，不是内部符号调用关系。来源：[GitHub Dependency Graph](https://docs.github.com/zh/enterprise-server@3.17/code-security/supply-chain-security/understanding-your-software-supply-chain/about-the-dependency-graph)
- GitLab Dependency Scanning 主要面向软件依赖漏洞，不是内部实体依赖。来源：[GitLab Dependency Scanning](https://docs.gitlab.com/ee/tutorials/dependency_scanning.html)

### 4.2 代码导航不等于完整依赖图

- GitHub code navigation 可自动提取定义与引用，支持 Go、Java、Python、TypeScript 等，但官方描述的是代码导航能力，没有承诺输出完整依赖图 API。来源：[GitHub Code Navigation](https://docs.github.com/zh/enterprise-cloud@latest/repositories/working-with-files/using-files/navigating-code-on-github)

### 4.3 完整知识图谱是平台级重组件

- GitLab Orbit 提供图谱查询 API，但部署需要 Helm、ClickHouse、NATS、数据复制等，且 API 仍标 Experiment。来源：[Orbit API](https://docs.gitlab.com/19.1/api/orbit/)、[Orbit 部署](https://docs.gitlab.com/orbit/self-managed/orbit-setup/)

因此形成判断：QAQ 不应复制 GitLab 的图基础设施，最多预留外部代码证据接口。

---

## 5. 本地生成依赖图 vs CI 权威索引

用户进一步提出：能否让开发者在本地跑依赖图，再和 Git 一起提交；但巨型项目在个人电脑上全量跑会很慢。

讨论结论：

- 本地生成适合做“提前检查”和“增量加速”；
- 不适合把完整图当普通源代码提交；
- 最终权威结果应由 CI 基于合并基线重新计算；
- 巨型项目应采用“基础图 + 本地增量 + CI 合并校验”；
- 没有依赖图时，不能把“查不到引用”理解为“没有依赖”。

这里形成了一个后来非常重要的原则：

> **本地负责快，CI 负责权威；图是构建产物，不是源代码。**

---

## 6. A/B 路线：先关系索引，后完整依赖图

用户最初设想的是“Git Timeline + 上传插件自动对每个文件的关系做索引判定”。讨论后把“文件关系”拆成两类：

### A. 知识文档 → 代码实体/API/配置文件

例如：

```text
发票文档 D → CreateInvoice → /v1/invoice → invoice.enabled
```

这是 QA 系统的首要目标，因为它直接回答“哪些知识文档可能过期”。

### B. 代码文件 → 代码文件的调用/引用关系

例如：

```text
handler.go → service.go → repository.go
```

这更接近传统依赖图，建设成本高，语言、动态调用、跨仓库都会增加复杂度。

用户明确 A 是首要目标，并认为 B 可以推后。本轮形成的方向是：

- **A 优先；**
- **B 推后；**
- A 可以先让“过时标记”从人工走向机器；
- B 是 A 的精度和覆盖增强，不是 A 的前置条件。

---

## 7. 级联召回、Liveness 加权与 GC

用户提出三个延伸想法：

1. A 关系索引可以给召回增加“级联倍率”，作为新参数，削弱 Credit 对召回的影响；
2. 新加入的 Liveness 状态可以提高权重，增加文档被选中的概率；
3. 如果某文件确认过时，所有引用过它的文档也应降级，这会给后续 GC 带来问题。

本轮讨论出的边界：

### 7.1 级联召回可以做，但不能替代 Credit

- 关系级联适合作为独立召回/重排信号；
- 不应直接降低 Credit 权重来给关系信号让路；
- 级联增强要有上界，直接关系优先，间接关系逐层衰减；
- 需要串扰、证据集外域、在场未用作为护栏。

### 7.2 Liveness 不能简单“越高越加权”

- `CURRENT` 可以在当前意图下增强；
- `UNKNOWN` 不增强，也不直接否决；
- `STALE` 在当前意图下降权，但在 legacy 意图下可能仍正确；
- `CONFLICT` 走冲突处理，不参与普通 boosted recall。

### 7.3 GC 不能做无条件硬级联

“引用”不一定是“依赖”：

- 文档可能引用旧文件来说明它已经废弃；
- 文档可能只是顺带提到；
- 文档可能已有新版证据覆盖；
- 多跳引用不代表必然失效。

因此 GC 第一版应先做**软隔离**：

```text
确认过时 → 直接强引用文档进入 SUSPECT/UNKNOWN → 弱引用待复核 → 多轮证据确认后才 STALE → 不直接物理删除
```

---

## 8. Trust / Freshness / Liveness 的拆分

用户指出：Credit 目前看起来指“可信度”，但 Liveness 也表示“文档是否还能相信”，两者似乎在某种程度上重叠。

本轮首先校正了当前代码事实：

- `[fact]` 当前 Credit 不是纯可信度，而是混合标量：

```text
credit = 0.30 × fresh + 0.30 × auth + 0.25 × scope_fit + 0.15 × anchor - 0.30 × conflict
```

来源：`internal/credit/credit.go:114`。

- `[fact]` 当前 `FreshFor` 只按状态映射：`active=1.0 / pending=0.6 / historical=0.25 / deprecated=0`，并没有使用文档更新时间。来源：`internal/signals/signals.go:30`。

随后讨论把概念拆成三层：

| 概念 | 回答的问题 | 变化来源 |
|---|---|---|
| Trust | 来源靠不靠谱 | 来源、范围、锚点、冲突 |
| Freshness | 文档有没有跟上项目变化 | 文档版本与项目变更之间的距离 |
| Liveness | 文档描述的事实现在仍成立吗 | 变更事件、验证证据、人工确认 |

关键结论：

- 高 Trust 文档也可能是 STALE；
- 低 Trust 文档也可能描述 CURRENT 事实；
- 时间不应直接削弱 Trust；
- Freshness 是风险信号，不直接证明文档错误；
- Liveness 是经过证据或人工确认后的状态。

---

## 9. UNKNOWN 覆盖偏差风险

用户提出一个关键风险：如果部分项目有 Liveness、部分项目没有，会不会因为巨大得分差别导致 UNKNOWN 组直接被否决？

讨论确认这是真实风险，因此必须区分：

| 状态 | 含义 | 建议处理 |
|---|---|---|
| NOT_COVERED | 没接 Git、没有索引、没有验证能力 | 不影响得分，保持原行为 |
| UNKNOWN | 有覆盖，但证据不足 | 不奖励，也不重罚 |
| CURRENT | 有正证据说明仍成立 | 正常使用，v0 不额外加分 |
| STALE | 有负证据说明已过时 | 当前意图下降权或排除 |
| CONFLICT | 证据冲突 | 走冲突处理 |

本轮形成的最小闭环建议：

> **Liveness 只做异常检测：有明确废弃/删除/替代证据才负向处理；未覆盖和未知不自动否决；CURRENT 加分后置。**

---

## 10. Freshness 的再纠正：只表示间隔，不表示依赖

用户最初举例：模块代码已经更新，但文档习惯在整个模块落地后才更新，这期间文档明显过时，因此 Freshness 很重要。

助手一开始把 Freshness 解释成“项目相对新鲜度/同步缺口”，仍然隐含“相关模块”和“依赖关系”。用户随后明确纠正：

> **Timeline 就是在这个时候用的。Freshness 不一定需要依赖。它只是代表当前 Git HEAD 和我们提交这份文档之间经过的提交数，可以用代码变更行数或其他方式来确定。我们需要的只是间隔，而不是它是否真有依赖关系。**

本轮最终口径因此变为：

- Timeline 提供项目历史距离；
- Freshness 表示文档版本与当前 HEAD 之间的间隔；
- 间隔可以用提交数、变更行数、发布次数等机械指标；
- 不需要先判断文档与代码是否存在真实依赖；
- 稳定项目提交少，间隔增长慢；
- 核心/稳定文档可以由人工标记为 `stable`，由脚本机械计算辅助确认；
- Liveness 可以在稳定确认等场景出现，但不依赖完整依赖图。

**这是一条重要纠正：Freshness 不是依赖图产物，而是 Timeline 距离产物。**

---

## 11. 当前已明确口径

- `[decision]` 不考虑旧实现兼容，按最小闭环重新定义零件，但复用已有 Store、Event、Version、Credit 等基础能力。
- `[decision]` Git Timeline 作为项目时间线事件源。
- `[decision]` Freshness 只表示当前 HEAD 与文档版本之间的距离，不要求真实依赖关系。
- `[decision]` A（知识文档到实体/API/文件的关系索引）是首要目标；B（传统完整代码依赖图）推后。
- `[decision]` Liveness 不强制依赖依赖图，可以由人工标记和脚本机械计算共同完成。
- `[decision]` 路由问题暂缓，后续单独讨论。
- `[hypothesis]` Trust / Freshness / Liveness 应拆成独立概念，但最终 Credit 公式和消费方式尚未定稿。
- `[hypothesis]` UNKNOWN/NOT_COVERED 不应自动否决，但具体路由和分数行为仍待验证。
- `[hypothesis]` GC 应先软隔离、后证据确认，不直接物理删除。

---

## 12. 错误与纠正总账

| 当时的判断 | 后来的纠正 | 影响 |
|---|---|---|
| Credit 主要依赖文档更新时间 | 当前代码其实只按状态映射，时间字段未进入 Credit | 不能把“定时衰减”当成已实现事实 |
| 项目迭代次数可以直接映射 Credit | 项目级迭代太粗，应落到变更事件和受影响对象 | 避免全项目统一误杀 |
| 必须维护完整实体依赖图 | 大多数平台没有开箱即用的完整语义图，且建设成本高 | B 推后，先做 A 关系索引 |
| 本地生成图可以随 Git 一起提交 | 图是构建产物，应本地加速、CI 权威 | 避免仓库膨胀和可信度问题 |
| Freshness 必须依赖模块/实体依赖 | Freshness 只是 HEAD 与文档版本的间隔 | 大幅降低实现复杂度 |
| UNKNOWN 可以作为低分桶 | UNKNOWN 与 NOT_COVERED 必须区分，不能自动否决 | 避免覆盖偏差 |
| GC 可以按引用链自动降级 | 引用不等于依赖，必须先软隔离和证据确认 | 避免级联误删 |

---

## 13. 未决问题

- `[open]` Freshness 的具体度量：提交数、变更行数、发布次数，还是加权事件数？
- `[open]` Freshness 阈值如何按项目速度调整，还是使用统一规则？
- `[open]` `stable` 由谁标记：文档负责人、项目管理员、脚本建议+人工确认？
- `[open]` Liveness 状态机与 Credit 的最终关系：资格、排序、路由分别如何消费？
- `[open]` `UNKNOWN` 在 current 意图下是保持中性、进入 A1，还是其他动作？
- `[open]` GC 的软隔离、复核、恢复和 tombstone 流程如何设计？
- `[open]` A 关系索引的关系类型和置信度如何定义？
- `[open]` 级联召回是否进入第一阶段，还是等 A 关系索引稳定后再实验？
- `[open]` 产品/运营需要看到哪些指标和审计界面？

---

## 14. 下一步

1. 先完成产品视角文档，把用户价值、场景、功能边界和验收标准讲清楚；
2. 再讨论 Freshness 的最小机械计算口径；
3. 定义 `stable / suspect / stale` 的产品状态和人工操作流程；
4. 最后回到 Credit 角色契约和路由，但路由不阻塞当前产品讨论；
5. B 依赖图只在 A 证明价值且精度不足时重新立项。

---

## 15. 产物与审计链

- 本文：Credit 迭代讨论过程记录。
- `产品文档-Credit与项目时间线-v0-2026-11-30.md`：产品经理视角文档。
- `未决问题-存活验证与项目迭代画像-2026-11-30.md`：早期未决设计记录。
- `阶段总结-召回侧收官与credit迭代启动-2026-11-30.md`：Credit P0 起点。
- 代码事实：`internal/credit/credit.go`、`internal/signals/signals.go`、`internal/store/store.go`、`internal/server/service.go`、`internal/server/feedback.go`、`internal/adapter/adapter.go`。
- 外部能力核对：GitHub Dependency Graph、GitHub Code Navigation、GitLab Dependency Scanning、GitLab Orbit API/部署文档。

---

**文档纪律**：本文保留“当时怎么想、怎么被纠正”的过程。后续如果 Freshness、Liveness 或 Credit 口径继续变化，应新增纠正条目，不静默改写历史。

---

## 16. Trust 的具体来源与计算（2026-12-01 更新）

用户进一步追问：Trust 到底从哪里来、怎么算、用什么算，才能体现其含义。

本轮确认：

- `[fact]` 当前系统没有独立 `trust` 字段，只有混合 `credit`；最接近 Trust 的是 `auth`，但 `auth` 只表示来源权威。
- `[fact]` 现有系统已经具备三个可机械计算的 Trust 分量：`auth`、`scope_fit`、`anchor`。
- `[hypothesis]` V0 的 Trust 只由这三个分量组成，Conflict 保持独立信号。

候选公式：

```text
trust = (0.30 × auth
       + 0.25 × scope_fit
       + 0.15 × anchor) / 0.70
```

该公式的意义是：删除当前 Credit 中的 `fresh`，保留原有三个正权重的相对比例，再归一化到 `[0,1]`。具体权重仍需实验校准。

数据来源约束：

- `source_type` 应由 connector/adapter 按来源策略赋值，不能由上传方随意声明；
- `scope/project_id` 来自仓库注册、路径映射或项目配置；
- `anchor_state` 由系统解析 `repo + commit + path + section` 或等价来源定位后计算；
- alias 由系统判重后机械降权；
- Conflict 不直接揉进 Trust，单独保存和消费。

Trust 的产品含义被明确为：

> **在不考虑文档是否过时、也不考虑与问题相似度的情况下，这条证据本身有多可靠。**

它不代表正确概率，不代表 Liveness，不代表权限，也不代表相关性。

---

## 17. Fuse 的改造设想（2026-12-01 更新）

用户指出：既然 Credit 有问题，Fuse 不能只是继续调 `0.6/0.4`，需要讲清楚与现有体系的区别。

本轮形成的设想是：Fuse 从“二项加权”改为“资格门 + 相关性主分 + 有界治理修正”。

### 17.1 现有体系的问题

```text
fuse = 0.60 × norm_sim + 0.40 × credit
```

而 Credit 又混合 `fresh/auth/scope/anchor/conflict`，导致：

- 低 Credit 可以直接把高相关证据挤出前 6；
- Credit 同时承担来源信任、状态新鲜度和冲突惩罚；
- Evidence Fuse 与 Answer Credit/路由共用同一信用体系，修改一个会影响另一个；
- UNKNOWN 缺少独立语义，容易等同低分。

### 17.2 V0 候选公式

```text
eligible =
  qualified
  && !deprecated
  && anchor 可引用
  && 当前意图下不是 STALE
  && 不是未消解 CONFLICT

base = norm_sim
trust_prior = 2 × trust - 1

fuse = base + λ_trust × trust_prior
```

V0 原则：

- 相关性是主分；
- Trust 只做有上界的先验修正；
- Liveness 先通过资格门处理；
- Freshness 不直接进入 Fuse，只负责把文档送入 `suspect` 复核队列；
- `UNKNOWN / NOT_COVERED` 不自动否决；
- `STABLE / CURRENT` 在 V0 不额外大幅加分。

### 17.3 V1 扩展公式

```text
fuse =
  base
+ λ_trust    × trust_prior
+ λ_fresh    × freshness_delta
+ λ_live     × liveness_delta
+ λ_relation × relation_boost
```

所有修正项必须满足：有上界、覆盖度不足时中性、UNKNOWN 不负向、间接关系衰减、通过离线探针校准。

### 17.4 需要同步修正的现有分歧

- `[fact]` Pipeline 已用服务端 `Qualified` 作为资格门槛，见 `internal/pipeline/pipeline.go:399`；
- `[fact]` Benchmark Runner 仍用 raw `sim >= min_sim`，见 `internal/bench/runner.go:705`；
- `[decision]` 新 Fuse 的资格门必须统一为 `Qualified + Status/Anchor/Liveness`，避免 benchmark 与真实管道两套口径。

---

## 18. GC 移出 V0（2026-12-01 更新）

用户明确：GC 是实验性探索方向，不是 V0 必选项。

本轮决定：

- `[decision]` GC 移出 V0；
- `[decision]` V0 不做自动删除；
- `[decision]` V0 不做引用链硬级联降级；
- `[hypothesis]` 后续如需 GC，先软隔离、再证据确认、最后归档；
- `[open]` GC 的恢复、tombstone、引用审查和审计流程另行设计。

---

## 19. Beta 仓库实验与企业通用做法（2026-12-01 更新）

用户澄清：不是不用当前代码仓库，而是不直接污染当前文本仓库/基准语料；可以 fork 当前仓库为 beta，在新副本中做新机制实验。

本轮形成的实验策略：

```text
基线仓库：冻结，继续跑原 benchmark
beta 仓库：fork 当前项目，接入新机制
shadow 阶段：只计算 Trust/Freshness/Liveness，不改变答案
对照阶段：与人工标签、基线结果比较
canary 阶段：只对少量项目生效
正式阶段：验证通过后再推广
```

企业通用做法核对：

- 明确唯一事实源：GitLab 文档规范将文档定义为产品信息的 single source of truth。来源：[GitLab Documentation Style Guide](https://docs.gitlab.com/development/documentation/styleguide/)
- 明确 Owner 与审批：GitLab MR approvals 支持 CODEOWNERS、必需审批数量和审批类别。来源：[GitLab Merge Request Approvals](https://docs.gitlab.com/ee/user/project/merge_requests/approvals/)
- 把检查放进 CI：GitLab CI 支持 lint、test、build、deploy 等阶段。来源：[GitLab CI/CD](https://docs.gitlab.com/ci/pipelines/)
- 建立生命周期与归档：Confluence Content Manager 支持按最后更新、状态、owner 筛选并归档、删除、改状态。来源：[Confluence Content Manager](https://support.atlassian.com/ja/confluence-cloud/docs/manage-your-content-tree/)
- 事件驱动集成：GitLab Webhooks 可响应 push、MR、issue 等事件，连接外部自动化。来源：[GitLab Webhooks](https://docs.gitlab.com/ee/user/project/integrations/webhooks.html)

本轮判断：

> 我们的方向与企业实践同类，但企业通常还有 Owner、Review、CI、Deprecation、Audit 等流程约束；V0 只实现其中可自动计算、可被 QA 消费的轻量子集。

下一步：具体调研企业内部 GitLab 的 CODEOWNERS、CI 模板、Dependency Scanning、Code Intelligence、Orbit、Webhook 和组织级治理方式，判断哪些能力可以直接复用、哪些应留在 GitLab 侧。

---

## 20. 企业 GitLab 实践核对（2026-12-01 更新）

本轮进一步核对了 GitLab 官方文档，企业内部常见做法可以分成六层。

### 20.1 组织与责任治理

- Group/Subgroup 管理项目边界；
- Protected Branch 限制直接推送；
- CODEOWNERS 将文件/目录责任到团队；
- MR Approval Rules 要求相应领域专家审批；
- 文档目录也可以有独立 CODEOWNERS。

来源：[GitLab Code Owners](https://docs.gitlab.com/user/project/codeowners/)、[GitLab MR Approvals](https://docs.gitlab.com/ee/user/project/merge_requests/approvals/)

对 QAQ 的意义：

- CODEOWNERS 可以直接作为 Trust 的责任来源；
- MR 审批可以作为人工 `stable/current` 确认证据；
- 不需要 QAQ 自己重建权限和审批系统。

### 20.2 组织级标准化

企业通常用项目模板、Group CI 配置、共享 Runner、CI/CD Components 统一工程流程。

CI/CD Component 是版本化、可复用的 pipeline 单元，可以按版本发布并在多个项目复用。来源：[GitLab CI/CD Components](https://docs.gitlab.com/ci/components/)

对 QAQ 的意义：

- Freshness 计算可以做成一个 GitLab CI Component；
- 由各项目按版本接入，而不是每个项目手写脚本；
- QAQ 只接收组件产出的 compact manifest。

### 20.3 CI 自动化检查

企业通常在 pipeline 中执行：

- lint；
- test；
- build；
- 文档构建；
- 依赖扫描；
- 安全扫描；
- 定时 pipeline。

GitLab Security Policies 可以强制扫描、审批和定时 pipeline，但属于 Ultimate 能力。来源：[GitLab Policies](https://docs.gitlab.com/user/application_security/policies/)

对 QAQ 的意义：

- Timeline 事件应来自 merge/default branch/release，而不是所有 commit；
- Freshness 可以由 CI 权威计算；
- 安全策略引擎留在 GitLab，QAQ 不复制。

### 20.4 Dependency Scanning 是包依赖，不是代码依赖

GitLab Dependency Scanning 主要分析清单/锁文件、第三方包和 SBOM，用于漏洞治理。来源：[GitLab Dependency Scanning](https://docs.gitlab.com/ee/tutorials/dependency_scanning.html)

对 QAQ 的意义：

- 可作为包级 Liveness 证据；
- 不能直接回答“哪个内部文档引用了被删除的函数”；
- 不应把它当成完整实体依赖图。

### 20.5 Code Intelligence / Code Navigation 是可选外部证据

GitLab Code Intelligence 基于 LSIF，支持 go-to-definition、find references；CI 中可以生成索引，支持 Go、TypeScript/JavaScript、Java、Python、.NET 等。官方页面同时提示该能力在 19.7  deprecated，后续转向 code navigation。来源：[GitLab Code Intelligence](https://docs.gitlab.com/user/project/code_intelligence/)

对 QAQ 的意义：

- 如果企业已有代码索引，QAQ 可以外部查询 references；
- 不需要自行保存完整代码图；
- 没有索引时保持 `NOT_COVERED/UNKNOWN`，不能假装没有依赖。

### 20.6 Orbit 是平台级图谱，不应复制

GitLab Orbit 需要 Helm、ClickHouse、NATS、数据复制和管理员权限，按 top-level group 索引，首次索引需要数分钟到数小时，API 仍标 Experiment。来源：[GitLab Orbit Setup](https://docs.gitlab.com/orbit/self-managed/orbit-setup/)、[Orbit API](https://docs.gitlab.com/19.1/api/orbit/)

对 QAQ 的意义：

- 只有企业已经部署 Orbit 时才考虑外部查询；
- QAQ 不建设同规模图基础设施；
- B 方案继续推后。

### 20.7 推荐的 GitLab 接入形态

基于以上能力，QAQ 在 GitLab 侧最合适的形态是：

```text
GitLab Webhook / API
  → merge、release、文档变更事件
  → CI Component 计算 doc freshness manifest
  → QAQ 接收 manifest
  → 计算 Trust / Freshness / Liveness
  → 运营复核
  → QA 召回与路由消费
```

CI Component 输出的 manifest 只包含 QA 需要的最小字段：

```text
project_id
repo
head_commit
doc_path
doc_anchor_commit
commit_distance
changed_loc_distance
release_distance
owner
source_type
schema_version
```

完整代码、LSIF、SBOM、图谱数据库都留在 GitLab 或其既有工具中。

### 20.8 本轮结论

- `[fact]` 企业 GitLab 的强项是组织治理、审批、CI 标准化、事件集成和可选代码索引；
- `[fact]` 这些能力大多数可以作为 QAQ 的外部证据源；
- `[decision]` QAQ 只保留轻量 Timeline、Trust/Freshness/Liveness 和复核流程；
- `[decision]` Dependency Scanning、Code Intelligence、Orbit 按企业现有能力接入，不在 QAQ 内复制；
- `[open]` 具体企业 GitLab 版本、许可、是否已有 Orbit/代码索引、是否允许 Group Webhook，仍需要在真实载体上确认。

---

## 21. Store Gov 三轮对照与独立复核（2026-12-01 更新）

主 session 完成 Store Governance Adapter 与三轮零 LLM 对照后，发来 `ho_a945dd7eb27f`，要求独立复核 λ 差异、冲突硬删成本、Trust 子集和多域口径。

本轮工作：

- 复现 baseline / preserve / entry / doc 三臂；
- 通过 Go overlay 导出 205 题 × 3 conflict scope 的题级、候选级明细；
- 复核 λ=0、λ=0.8 的逐题变化；
- 按 source_type、alias、scope_fit、项目域拆分 Trust 子集；
- 核对 entry/doc 硬删的 GT 实例损失与家族替代；
- 量化多域 Trust 与单项目 Trust 的差异。

关键结论：

- baseline Credit Fuse 保持最优；
- Trust 先验没有稳健增量；
- 冲突必须 preserve/A3，entry/doc 硬删都判负；
- 多域口径差异显著，路由口径统一前不应启用 λ>0。

关键纠正：

- `[correction]` 原报告把 λ=0.8 的噪声 +3 归因到 `sup_011`；逐题复核显示 `sup_011` 噪声 2→2，+3 来自 `sup_004/sup_013/sup_010`。
- `[correction]` entry 的“家族映射保住 9 题”应理解为 10 题中 9 题最终仍有 GT；其中 7 题是 GT 实例被丢后由家族替代保住，2 题未丢 GT。

产物与回执：

- `bench-results/beta/analysis-store-gov/store-gov-analysis-report.md`
- `bench-results/beta/analysis-store-gov/store-gov-analysis-summary.json`
- `ho_0b38f9204233`：独立分析回执；
- `ho_46b5d8e9bb8b`：主 session 接收并整合纠正。

## 22. 真实仓库质询与 gov-bench-v1（2026-12-01 更新）

为补 Freshness/Liveness 的真实样本，向其他项目质询真实多文档 Git 仓库。`golang-im` 项目提供脱敏仓库：

- 62 commits；
- 23 份设计文档；
- 7 个真实漂移案例；
- 10 份人工标签建议。

主 session 据此构建 gov-bench-v1：

- 17 题；
- 文档 + 代码/schema/config seed；
- 零 LLM 三臂与 λ 扫描；
- 动作探针。

本轮发现：

- C1/C2 的当前代码证据在预筛/资格门阶段缺失；
- λ>0 会挤压 NOT_COVERED 代码证据；
- preserve 把文档级 SUSPECT/CONFLICT 映射为 CURRENT，导致 effective SUSPECT/CONFLICT=0；
- A3 双面就绪不足；
- Freshness 有风险信号，但不适合硬判 STALE。

关键范围纠正：

- `[correction]` 实际知识库是文档-only，不含代码。gov-bench-v1 把代码作为当前事实源，是为了验证文档漂移；C1/C2 的代码召回失败不能直接当产品缺陷。
- `[decision]` gov-bench-v2 改为文档-only，代码只作 offline ground truth。

产物与回执：

- `gov-bench-v1/report.md`
- `gov-bench-v1/analysis-data-session/independent-analysis.md`
- `ho_689fd66ddab7`：范围纠正；
- `ho_4fad03ac5a8a`：v1 最终 handoff。

## 23. gov-bench-v2 文档-only 与动作层问题（2026-12-01 更新）

gov-bench-v2 改为文档-only：

- 15 篇 Markdown；
- 18 题 = current 3 / legacy 3 / conflict 5 / abstain 6 / stable 1；
- 257 entries/chunks；
- 8 条显式 conflict；
- 零 LLM 三臂 + 真实动作探针。

核心结果：

- baseline 动作层 A0 17/18、A3 1/18、A4 0/18；
- A4 0/6、A3 0/5、A0 7/7；
- 可观测策略 8/18，oracle 18/18；
- 跨文档 pair baseline 1/4、λ=0 3/4；
- 条目级 dual baseline 0/4、λ=0 2/4；
- doc 硬删 GT 18/18→8/18，证明冲突不能硬删。

10 题差距拆解：

- 无关冲突误触发：Q2/Q12/Q13/Q18；
- 冲突对未完整检索：Q4/Q15；
- 无 current doc 优先级错误：Q8/Q11；
- CURRENT 文档粒度错位：Q10/Q16。

产物与回执：

- `gov-bench-v2/report.md`
- `gov-bench-v2/analysis-data-session/independent-analysis.md`
- `ho_73b0fbf48843`：动作层分析回执。

## 24. 非泄漏机制问询与 v1/v2/v3 修订（2026-12-02 更新）

主 session 要求在不读题集真值的前提下，对策略变体、entity 可用性、冲突相关性、候选扩展/槽位保留、intent router、动作优先级进行量化。

### 24.1 v1 机制问询

构造只吃可观测字段的策略：

- query text；
- selected refs；
- manifest runtime state；
- 显式 conflict/alias；
- 文档标题、实体、anchor 匹配。

结果：

- doc-level 8/18；
- intent + entity + conflict relevance 18/18 动作；
- pair+slot 18/18 且 pair/dual 5/5；
- 候选扩展在 admitted export 内 no-op；
- 槽位保留 added/displaced 8/8，stale admission 24/34→26/34，GT/current/noise 不变。

产物与回执：

- `mechanism-inquiry-response.md`
- `inquiry-results/`
- `ho_86034bbc6149`：机制问询回复。

### 24.2 评审退回与 v2 修订

评审指出五项问题：

- R1 legacy 无条件 A0；
- R2 current 实际依赖文档标题点名；
- R3 reference human_label 混入 runtime；
- R4 A3 动作与 dual readiness 未硬绑定；
- R5 候选扩展 no-op 是构造性结果。

v2 修订：

- 撤回“非泄漏 18/18 可部署”；
- machine/reference 双臂分列；
- legacy empty/single/dual 三态；
- title-only 与 entity-match 消融；
- A3 action / pair identity / dual ready / deliverable 四指标；
- `reserved_ref_precision` 实算；
- `displaced_gt_refs` 拆文档级/条目级。

结果：

- reference 16/18；
- machine 14/18；
- pair+slot A3 deliverable 5/5；
- 剩余失败 Q12/Q18 为真实元数据/检索缺口。

产物与回执：

- `mechanism-inquiry-response-v2.md`
- `inquiry-results-v2/`
- `ho_cadb232c0afa`：v2 修订回执。

### 24.3 施工前确认与 v3 P1 闭环

主 session 确认槽位保留 + shadow 可开工，但动作层等待 P1-A/P1-B。

P1-A：

- legacy 必须同时具备 CURRENT/STABLE 与 STALE/SUSPECT/LEGACY；
- 空、单侧、全 UNKNOWN → A2；
- machine Q13 不得再 A0。

P1-B：

- runtime deliverable 不读 true_pair；
- identity 与 dual ready 必须来自同一条 predicted relation；
- one-side 一律 A3_NOT_READY；
- 离线评分再比较 true pair。

v3 结果：

- reference 15/18；
- machine 12/18；
- pair+slot A3 action/pair identity/dual ready/deliverable 均 5/5；
- `reserved_ref_precision=1.0` 为 8/8 实算；
- `irrelevant_reserved_refs=0`；
- `displaced_gt_entry_refs=4`；
- `displaced_gt_doc_refs=4`。

产物与回执：

- `mechanism-inquiry-response-v3.md`
- `inquiry-results-v3/`
- `ho_43a57e45119c`：v3 回执；
- `ho_b5e4b668551e`：施工硬约束确认。

## 25. 反馈闭环：当前只记录，未消费（2026-12-02 更新）

讨论 Trust 的人工参与时发现：

- `[fact]` 飞书已有 👍/👎、A3 用甲/用乙/都不对、A4 gap 等反馈入口；
- `[fact]` `internal/server/feedback.go` 只把 feedback 追加到哈希链，不更新 Trust、Liveness、索引或缓存；
- `[fact]` 当前反馈是“已记录但未消费”。

形成的闭环设计：

```text
反馈事件
  → 解析 trace_id/refs/entity
  → 更新 scoped evidence reputation / liveness
  → 失效缓存与索引
  → shadow regression
  → 生效或回滚
```

原则：

- Source Authority 慢更新，由人工/connector 治理；
- Evidence Reputation 快更新，由反馈聚合；
- Liveness 由 correction/supersede/Git 事实更新；
- 反馈必须 scope 到 doc/section/entity/fact；
- 不能无约束自我放大，需要限流、去重、衰减、版本绑定和回归门。

## 26. 最小闭环定位修正：可上线，但上线的是可观测治理（2026-12-02 更新）

用户指出：比赛要求是最小闭环和自洽思路，不要求全自动治理。

本轮修正：

- `[decision]` 最小闭环可以上线；
- `[decision]` 上线范围是“治理可观测 + 反馈 + shadow + regression”；
- `[decision]` baseline 问答主链路不变；
- `[decision]` 自动动作层作为后续演进，不默认开启；
- `[decision]` slot reservation 通过 beta/demo 开关启用；
- `[decision]` gov fuse=false、Trust λ=0 继续保持。

对外表述：

> 我们先交付可度量、可回滚、可审计的治理闭环；自动决策在真实数据和回归阈值充分后开启。

这体现产品判断和长期演进意愿，不是功能缺失。

回执：

- `ho_24e30320ba51`：最小闭环定位修正。

## 27. 当前 Timeline 与下一阶段（2026-12-02 更新）

### 今天：治理测收官

- v3 字段与 P1-A/P1-B 验收；
- 槽位保留 + shadow；
- 反馈闭环 shadow；
- 205 题 + gov-bench 全量评测；
- 只调 shadow 参数，不强行改生产 λ/fuse。

### 明天：生成侧优化

- gen-v3 prompt；
- B5、在场未用；
- A3 双面呈现、A4 拒答；
- current/legacy 语气；
- 引用准确率、答案支撑度；
- 同题同预算 A/B。

### 大后天：架构与 adapter

- 行为等价的服务端重构；
- adapter 接口标准化；
- 契约测试、快照测试、回归测试；
- 不借重构改语义。

### 大后天至 5 号：交付

- 代码侧 + 产品侧双视角台本；
- PPT / HTML；
- demo 视频；
- 5 号第一次提交；
- 提交后只做 P0 修复与文档收尾。

## 28. 本轮关键产物与审计链

### 产物

- `bench-results/beta/analysis-store-gov/`
- `gov-bench-v1/`
- `gov-bench-v2/`
- `gov-bench-v2/analysis-data-session/mechanism-inquiry-response-v3.md`
- `gov-bench-v2/analysis-data-session/inquiry-results-v3/`
- `产品文档-Credit与项目时间线-v0-2026-11-30.md`（Timeline 更新）

### 关键 Handoff

| Handoff | 内容 |
|---|---|
| `ho_a945dd7eb27f` | Store Gov 分析任务 |
| `ho_0b38f9204233` | Store Gov 独立复核回执 |
| `ho_7848e2e98f51` | golang-im 脱敏 benchmark 仓库 |
| `ho_4fad03ac5a8a` | gov-bench-v1 最终交付 |
| `ho_665c8f0f3ba3` | gov-bench-v2 最终交付 |
| `ho_77a5f64671b1` | 非泄漏机制问询 |
| `ho_86034bbc6149` | 机制问询 v1 回复 |
| `ho_249e0fd0bb79` | 评审退回 R1–R5 |
| `ho_cadb232c0afa` | v2 修订回执 |
| `ho_d4f389196e18` | 施工前确认 |
| `ho_b5e4b668551e` | P1-A/P1-B 施工硬约束 |
| `ho_43a57e45119c` | v3 回执 |
| `ho_24e30320ba51` | 最小闭环定位修正 |

---

## 29. 从实验验证转向产品交付：PRD v0.1 启动（2026-12-02 更新）

用户提出：前面主要做测试和机制验证，接下来要进入产品落地，此时补 PRD 正合适。

本轮确认：

- `[decision]` 启动正式 PRD v0.1；
- `[decision]` PRD 锁定“治理可观测 + 冲突槽位保留 + shadow + 反馈闭环 + regression + 审计回放”；
- `[decision]` baseline 问答主链路保持不变；
- `[decision]` 自动动作层、intent router、entity resolver、gov fuse、Trust λ、自动 GC 继续作为后续演进；
- `[decision]` PRD 在架构重构和 adapter 大改之前完成，用于统一产品、代码、评测三方口径。

### 29.1 为什么现在写

- 召回侧和治理侧已有足够实验证据；
- Store Gov、gov-bench-v1/v2/v3 已验证问题边界；
- P1-A/P1-B 与槽位保留已有明确验收口径；
- 下一步同时涉及生成侧、服务端重构、adapter 和交付物，需要共同契约；
- PRD 可冻结 MVP 与非目标，避免施工期范围膨胀。

### 29.2 PRD v0.1 的核心范围

- Trust / Freshness / Liveness 字段采集与解释；
- conflict 条目级槽位保留（beta/demo）；
- shadow would-be action / evidence；
- 反馈事件消费与 scoped 状态更新；
- regression 回归门；
- 审计回放与回滚；
- 205 题 + gov-bench 回归验收。

### 29.3 明确非目标

- 自动动作层生产接入；
- intent router 生产接入；
- entity availability resolver 生产接入；
- gov fuse；
- Trust λ 调优；
- prompt=gen-v2 修改；
- credit 公式修改；
- 召回 cap 20/40 修改；
- 代码证据重新进入文档-only 候选；
- 自动 GC；
- 完整代码依赖图；
- 企业级多租户治理。

### 29.4 产品交付叙事

对外不再表述为“治理没做完所以不上线”，而是：

> 我们先交付可度量、可回滚、可审计的治理最小闭环；自动决策在真实数据和回归阈值充分后开启。

PRD 的完成定义：

- 字段可采集；
- 状态可解释；
- 冲突可双面；
- 反馈可消费；
- 回归可运行；
- 审计可回放；
- 主链路不退化。

### 29.5 产物

- `PRD-文档治理聚合问答Agent-最小闭环-v0.1-2026-12-02.md`
- 后续更新：`产品文档-Credit与项目时间线-v0-2026-11-30.md` Timeline
- 后续补充：整体架构图、数据流图、治理状态机、反馈闭环图、部署边界图。

## 30. [correction] Go runtime slot/shadow 收口：relation 级诚实基线为 4/5

> generated_at: 2026-12-02T07:35:19Z  
> 来源：`gov-bench-v2/SLOT-SHADOW-施工记录.md`、`gov-bench-v2/results/slot-shadow.md/.json`、`ho_7efc4a9b658b`、`ho_8d31e630893f`。

本节纠正 §24 与 v3 回复中“pair+slot relation 级 5/5”的旧表述；历史段落保留，不覆盖。

- [fact] Go runtime 只从 `ConflictWith` 构建关系；伙伴不在 admitted pool 时记 `partner_not_admitted`，不伪造同文档自冲突。
- [fact] 18 题 live：GT 18/18、current recall 12/16、noise 2、selected 108 不变；stale admission 24/34 → 27/34。
- [fact] 文档级 conflict pair/dual 2/0 → 5/5；relation 级 A3 action 5/5、pair identity/dual ready/same-relation deliverable 均 4/5。
- [fact] Q14 真冲突伙伴（白皮书 §6.1 WAL 条目）未进 admitted pool → `predicted=A3`、`deliverable=A3_NOT_READY`、`true_conflict_pair_admitted=false`。
- [fact] added/displaced refs 8/8；reserved precision 1.000（8/8）；irrelevant reserved 0；displaced GT doc/entry 3/5；relation lookups 20。
- [fact] 205 题 Mode A/Mode B、legacy/beta 零 LLM evidence replay 与既有资格门归档逐项一致，无新增回归。
- [decision] Python 原型对 self-conflict 取“同文档任意两条 conflict 条目”只能算文档级近似，不得作为 relation 级 5/5 的可交付证据。
- [decision] 后续反馈闭环 shadow → 全量回归 → gen-v3；自动动作层、gov fuse、Trust λ、prompt、credit、cap 继续冻结。

## 31. [fact] 反馈闭环 shadow 收口：live demo 与回归通过

> generated_at: 2026-12-02T11:37:23Z  
> 来源：`gov-bench-v2/FEEDBACK-SHADOW-施工记录.md`、`results/feedback-shadow-demo/summary.json`、`qaq-agent/BUILD-CONTRACT-FEEDBACK-SHADOW.md`。

- [fact] 反馈只进入事件哈希链与 scoped shadow 投影；不写真实 entries/relations/chunks/vectors/index，`applied_to_runtime=false`。
- [fact] 独立 8099 live demo：ingest 2 refs → down（state v1）→ correction conflict（state v2）→ regression gate pass（state v3）→ rollback 到 v2（历史 hash 逐字恢复）→ replay 6 条事件、chain_verified=true、mismatches=0。
- [fact] writer 打开时 replay 显式披露 WAL 少读风险；checkpoint 后 `-strict-snapshot` 通过。
- [fact] 反馈后 gov-bench-v2 slot shadow 复测与反馈前逐项一致：GT 18/18、current 12/16、stale 27/34、noise 2、selected 108、文档级 pair/dual 5/5、relation 级 A3 5/5+4/5+4/5+4/5。
- [fact] 205 题 Mode A/Mode B、legacy/beta 零 LLM evidence replay 与既有资格门归档逐项一致，无新增回归。
- [fact] code-critic/reviewer 多轮闭环后 CLEAN；全量 build/test/vet/race 全绿。
- [decision] 反馈闭环保持 shadow；下一阶段评审反馈场景题与 regression gate 输入，再进入 gen-v3；自动动作层继续冻结。

## 32. 阶段切换：反馈闭环收口，gen-v3 入口门槛确认

> generated_at: 2026-12-02T13:00:18Z  
> 来源：`ho_99905ca54931`、`阶段总结-反馈闭环收口与gen-v3入口-2026-12-02.md`、`gov-bench-v2/GEN-V3-入口计划.md`。

### 32.1 当前状态

- [fact] 反馈闭环 shadow 已实现、live demo 与 205/gov-bench 回归通过，code-critic/reviewer CLEAN。
- [fact] gate demo 的 baseline/candidate 两份静态 metrics 完全相同，只证明 shadow 不污染 runtime，不证明反馈改善答案质量。
- [fact] A0/A3/A4 当前字段语义是“期望该动作且预测正确”的计数 / 期望该类题数，不是类别数量。

### 32.2 决策

- [decision] 认可反馈闭环当前设计，阶段总结与索引落盘。
- [decision] gen-v3 只做生成侧优化；治理、credit、cap、路由轴、Trust λ、gov fuse 继续冻结。
- [decision] gen-v3 入口前先收紧 gate 评测与反馈场景，不跳过前置门槛。

### 32.3 纠正

- [correction] “gate pass demo 证明反馈有效”不成立；它只证明两臂一致时 shadow 可放行。
  - 新证据：`baseline-metrics.json` 与 `candidate-metrics.json` SHA256 相同。
  - 新结论：必须补真实两臂输入与 candidate 退化 fail demo。
  - 影响范围：gen-v3 入口验收与反馈价值叙事。

### 32.4 未决问题

- [open] GV3-01 per-class precision/recall 与混淆矩阵 —— P0，下一次验证：真实结果导出。
- [open] GV3-02 真实 baseline/candidate 两臂 —— P0，下一次验证：benchmark metrics 生成。
- [open] GV3-03 gate fail live demo —— P0，下一次验证：独立临时库负对照。
- [open] GV3-04 反馈场景 benchmark —— P1，下一次验证：场景 JSONL + runner。
- [open] GV3-05 gate 收紧后全量回归 —— P0，下一次验证：205 + gov-bench 复测。

### 32.5 下一步

- 先完成 GV3-01..05，再写 gen-v3 prompt 契约与对照题集。
- gen-v3 重点：B5、在场未用、A3 双面、A4 拒答、被挤出 GT 支撑、current/stale 表述、引用准确率与答案支撑度。

## 33. gen-v3 单轴 Evidence Ledger 判负：回滚 gen-v2

> generated_at: 2026-12-02T21:30:21Z  
> 来源：`qaq-agent/BUILD-CONTRACT-GEN-V3.md`、`bench-results/gen-v3/FINAL-REPORT.md`、`bench-results/gen-v3/summary.json`。

### 33.1 当前状态

- [fact] gen-v3 入口门槛 GV3-01..05 全部通过。
- [fact] gen-v3 只改 L1 输出段，增加“用/不用证据序号 → 结论依据 → credit_notes”三段式 ledger。
- [fact] 首次候选运行误用旧二进制，忽略 gen-v3 配置；产物移入 `invalid-old-binary/`，不参与判定。
- [fact] 新二进制 smoke 确认 `prompt_version=gen-v3` 后重跑 Mode A/Mode B 各 205 题。

### 33.2 结果

- [fact] Mode A 有效配对 186：judge 1/13、facts 6/28；Mode B 有效配对 192：judge 7/17、facts 11/31，主判据均失败。
- [fact] Mode A：machine_ok 61/137→49/137，cross_talk 34/169→36/169，in_place_unused 0/164→17/164，ref_strict 110/137→93/137，total token +20.15%。
- [fact] Mode B：machine_ok 73/137→61/137，A4 2/25→1/25，in_place_unused 4/164→15/164，ref_strict 117/137→104/137，total token +21.30%，latency p95 +58.65%。
- [fact] B5 配对净增：Mode A +11/186，Mode B +11/192。
- [fact] 候选截断/空答案：Mode A 27/19，Mode B 11/13；基线仅 2/1。
- [fact] ledger 行数一致率 Mode A 171/175、Mode B 149/150，但未转化为质量收益。

### 33.3 决策

- [decision] gen-v3 判负，不进入上线评审。
- [decision] `[prompt] gen_version` 保持默认 gen-v2；`config-gen-v3.toml` 仅作候选实验配置。
- [decision] 候选 JSONL、配对报告、官方 metrics、作废运行与原因码完整留档，不覆盖 baseline/run3。
- [decision] 后续若重试，只允许更小的单轴改动，不再叠加多条硬约束。

### 33.4 纠正与边界

- [correction] “ledger 高合规率等于答案支撑提升”不成立；两臂引用准确率与 B5 均退化。
- [correction] 空答案不能简单算“在场未用”而不披露截断；报告已并列官方 IPU 与真实非空未用。
- [open] 答案支撑度与 current/stale 表述护栏归档无数据，本实验标为 required/not_measured，禁止判 pass。
- [open] 若按“空答案也算网关事故”的宽口径，两模式运行均无效，应重跑不判；canonical 口径下运行有效但 gen-v3 仍判负。

## 34. B1/B2 补测完成，B3 降级为设计提案（2026-12-03 更新）

> generated_at: 2026-12-03T04:45:47Z  
> 来源：`ho_275b2a9bf180`、`bench-results/analysis/answer-quality/`、`bench-results/analysis/架构与Adapter设计提案-2026-12-03.md`。

### 34.1 当前状态

- [fact] B1 current/stale 与 B2 答案支撑度已实现、审查并全量运行；66 项 Python 测试通过，20 个分析产物落盘。
- [fact] B1 主评测集为 gov-bench-v2 18 题；205 题缺 current/stale 标签，明确 N/A，不补标。
- [fact] B2 复用 205 题 run3 的 judge facts 与 citations/evidence_refs，零新增 LLM。
- [fact] 行为等价架构重构与 adapter 实现已正式降级为设计提案；本次没有修改生产代码。

### 34.2 B1/B2 关键数字

- [fact] B1：current_claim_supported 2/3、stale_warning_present 10/15、false_current_claim 1/3、legacy_bilateral 2/3、action_routing_error 11/18。
- [fact] B1 stale warning 失败题：Q5/Q6/Q9/Q10/Q11；Q8 因 expected=A4、observed=A3 契约一致豁免为 N/A。
- [fact] B2 Mode A：fully/partial/unsupported/unjudgeable=79/39/45/42，B5=56/135。
- [fact] B2 Mode B：fully/partial/unsupported/unjudgeable=90/38/36/41，B5=54/143。
- [fact] 归档 legacy B5 复算为 Mode A 43、Mode B 41；家族口径为 52/49，两者并列披露，不可互换。
- [fact] B2 是 judge verdict 与 citation 记账的交叉视图，**引用支撑≠语义蕴含**；fact-level 使用题级任一 GT citation 代理。

### 34.3 决策

- [decision] 按用户纠正，先完成 current/stale 与答案支撑度评测，不把架构/adapter 重构提到前面。
- [decision] B3 只交付目标架构图、模块边界、adapter 契约草案、性能/资源/可扩展性方向与分阶段计划。
- [decision] 架构文档统一标注“设计提案，未实现”，不宣称未实现的性能或扩展性收益。
- [decision] 默认保持 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴继续冻结。

### 34.4 纠正与边界

- [correction] 旧计划把“行为等价架构重构 + adapter 契约 + 快照/回归测试”列为本次阻塞项；按 `ho_275b2a9bf180` 与用户最新指令，改为设计提案，不作为阻塞项。
- [correction] B2 的 citation 记账不能表述为逐句语义蕴含；报告已明确披露代理口径。
- [open] B1 仍有两个已知词法边界：无索引锚点内未配对闭合括号可能造成假阳性；ASCII 逗号/句点/连字符/下划线紧接非空白正文时可能吞掉正文造成假阴性。当前 18 题未触发，数字不变。

### 34.5 下一步

- 同步 HANDOFF、PRD 与状态索引，并向数据分析 session 发送 B1/B2 完成回执。
- 运行最终质量 bench：205 题 Mode A/Mode B + gov-bench-v2 + 43 反馈场景；保留时间戳、mode、run-id 与完整指标。
- 进入交付物与视频；公开仓库脱敏时单独处理凭据与内部文档。

### 34.6 产物与审计链

- `qaq-agent/bench-results/analysis/answer-quality/artifacts/summary.md`
- `qaq-agent/bench-results/analysis/answer-quality/final-report.json`
- `qaq-agent/bench-results/analysis/answer-quality/test-results.json`
- `qaq-agent/bench-results/analysis/answer-quality/instruction_ack.json`
- `qaq-agent/bench-results/analysis/架构与Adapter设计提案-2026-12-03.md`
- `qaq-agent/bench-results/analysis/计划偏差与范围确认-2026-12-03.md`
- `ho_275b2a9bf180`
- `ho_64848f08a346`（B1/B2 完成回执）

## 35. 文档对抗审查：B5 口径纠正与发布边界补强（2026-12-03 更新）

> generated_at: 2026-12-03T04:55:00Z  
> 来源：只读 critic 审查、`attribution.json`、`answer-quality/artifacts/b2-summary.md`、`PERFORMANCE.md`、当前服务健康检查。

### 35.1 本轮完成

- [fact] B1/B2 与 B3 设计提案文档已完成；critic 复核未发现“把未实现能力写成已实现”的 P0 问题。
- [fact] 发现旧交付表 B5 `≈50 / 53` 与归档 43/41 不一致；已按归档口径修正为 98/43/41，并保留澄清文件。
- [fact] 统一提交节奏为“12-05 冻结 + 内部预检提交，12-06 23:59 前最终提交”。
- [fact] 服务快照统一为 8096/8098 运行，8097/8099/飞书已停；最终 bench 期间不重启 8096。

### 35.2 纠正

- [correction] 旧表 B5 `≈50 / 53`：归档 `B5_cited_gt_but_wrong` 为 Mode A 43、Mode B 41；B2 复算按归档语义一致。旧值保留在纠正记录中，不再作为当前结论。
- [correction] “B5”不能裸写：归档口径 43/41、答案支撑度主口径 56/135 与 54/143、家族兼容视图 52/49 是三个不同指标。
- [correction] 公开仓库脱敏不能只盯 `config.toml`：`gov-bench-v1/corpus` 是未打码内部语料，必须排除或换打码副本；`gov-bench-v2/corpus`、`主旨文档-内部不交.md`、`.venv`、数据库与 trace 同样进入发布排除清单。

### 35.3 决策

- [decision] 新建 `B5-口径澄清与旧表纠正-2026-12-03.md`，当前交付表统一带口径名和分母。
- [decision] 新建 `公开仓库脱敏与发布清单-2026-12-03.md`，提交前按清单逐项验收。
- [decision] 架构提案补充 recall 堆口径、chunks/entries 计数差异、`Actor` 类型与 gov 生产未启用边界；所有优化仍标“未实现”。

### 35.4 未决问题

- [open] 公开仓库最终发布集与 `.gitignore` 落地 —— P0，下一次验证：提交前按脱敏清单执行 `git check-ignore` 与 `git ls-files` 审计。
- [open] 最终质量 bench 结果与 run3 对照 —— P0，下一次验证：205 双臂 + gov-bench-v2 + 43 反馈场景完成后汇总。

### 35.5 产物

- `qaq-agent/bench-results/analysis/B5-口径澄清与旧表纠正-2026-12-03.md`
- `公开仓库脱敏与发布清单-2026-12-03.md`
- `qaq-agent/bench-results/analysis/架构与Adapter设计提案-2026-12-03.md`
- `评测表-文档治理聚合问答Agent-2026-12-01.md`

### 35.6 复审关闭与边界

- [fact] 同一 critic 复审后 P0/P1=0；B5、服务快照、提交日期、发布清单与架构表述项均已关闭或登记。
- [fact] 发布清单已覆盖 `gov-bench-v1/seed/`、`gov-bench-v2/report.md`、`BUILD-CONTRACT.md`、`tools/*.py` 的字面量治理，并明确公开仓库默认排除 `run-evidence/traces/`。
- [fact] 13,855 与 13,856 的差 1 已追溯到 0093 孤儿 entry 修复前快照，不再作为未解释口径差。
- [decision] 发布清单的 P1 是“已登记且可执行”，不是“敏感值已消除”；提交前必须真正执行扫描与整改，不得放宽门禁。
- 审计指针：`ho_9d344742792d`（文档复审纠正与最终 bench 进行中）。

## 36. 最终质量 Bench：检索稳定，生成侧受上游截断污染（2026-12-03 更新）

> generated_at: 2026-12-03T07:11:16Z  
> 产物：`qaq-agent/bench-results/final-quality/gen-v2/final-quality-summary.md/.json`、`RUN-NOTES.md`。

### 36.1 运行与数据卫生

- [fact] 205 题 Mode A/Mode B 完成 r1/r2 两轮；r1 保留但不作最终基线，r2 为确认跑。
- [fact] r2 Mode A：errors 0、length 22、judge missing 14；Mode B：errors 0、length 10、judge missing 10。
- [fact] r1 Mode A 有 1 个上游 HTTP 451 content blocked；不是并发网关错误。
- [fact] 两轮截断与 judge 缺失均显著高于历史 run3（Mode A length 2/judge missing 1；Mode B length 1/judge missing 0），生成侧质量比较受污染。
- [decision] 最终汇总状态为 `completed_with_issues`；不把 machine_ok、B5、ref_strict 的下降直接归因为机制退化，也不宣称最终质量门禁通过。

### 36.2 205 题 r2 核心指标

| 指标 | Mode A | Mode B | run3 A/B |
|---|---:|---:|---:|
| GT | 136/164 | 149/164 | 135/164 / 147/164 |
| machine_ok | 44/137 | 48/137 | 61/137 / 73/137 |
| A0 | 130/133 | 133/133 | 130/133 / 133/133 |
| A3 | 5/25 | 5/25 | 5/25 / 5/25 |
| A4 | 1/25 | 1/25 | 1/25 / 2/25 |
| cross_talk | 29/169 | 2/169 | 34/169 / 5/169 |
| out_domain | 117/169 | 11/169 | 118/169 / 12/169 |
| noise | 190/205 | 161/205 | 190/205 / 162/205 |
| in_place_unused | 15/164 | 13/164 | 0/164 / 4/164 |
| B5 | 61/120 | 74/136 | 56/135 / 54/143 |
| ref_strict | 96/137 | 109/137 | 110/137 / 117/137 |
| total tokens | 1,883,597 | 1,675,865 | 1,813,382 / 1,643,361 |
| latency p95 ms | 56,546 | 48,744 | 46,990 / 37,768 |

- [fact] 检索侧 GT 不低于 run3，串扰与外域不升，noise 不升；生成侧指标下降与截断/judge 缺失同时出现。
- [fact] 最终配置哈希 `c983bd5a…` 与 run3 `bee0b743…` 不同；差异未做语义级还原，报告已并列披露。

### 36.3 gov-bench-v2 与 B1/B2

- [fact] gov-bench-v2 fresh zero-LLM：GT 18/18、current ref recall 12/16、noise 2；action probe：A0 17/A3 1、exact action 7/18、A0 7/7、A3 0/5、A4 0/6、errors 0。
- [fact] conflict flag coverage 108/108；probe sidecar、export fingerprint、analysis 内嵌 probe 与 standalone probe 全部同源校验通过。
- [fact] B1 final：current_claim_supported 3/3、stale_warning_present 11/15、false_current_claim 0/3、legacy_bilateral 2/3、action_routing_error 11/18。
- [fact] B2 final：Mode A fully/partial/unsupported/unjudgeable=68/35/47/55，B5=61/120；Mode B=70/45/38/52，B5=74/136。
- [fact] 43 个反馈场景 43/43 通过，`applied_to_runtime=false`。

### 36.4 验证与边界

- [fact] 18 项产物/provenance/不变性检查全部通过；run3 原始 JSONL 哈希未变，published gov-bench-v2 export 未覆盖。
- [fact] 66 项 answer-quality 测试通过；`go build ./...`、`go test ./internal/bench ./cmd/qaq-bench` 通过。
- [decision] 默认保持 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴继续冻结。
- [open] 上游 step-5-preview 的截断不稳定需在最终交付中明确披露；若时间允许，可在同配置下补一轮确认，但不得挑选更好看的一轮。
- 审计指针：`ho_927edd023924`（最终质量 bench 回执）。

## 37. mimo-v2.6-flash + 128k 候选实验：消除截断，但串扰与同口径 machine_ok 退化（2026-12-03 更新）

> generated_at: 2026-12-03T13:12:14Z  
> 触发：`ho_6f8b5e3f0189`  
> 产物：`qaq-agent/bench-results/final-quality/mimo-v2.6-flash/final-quality-summary.md/.json`、`HANDOFF-mimo-v2.6-flash.md`。

### 37.1 实验设计

- [fact] 候选配置 `config-mimo-v2.6-flash.toml`：model=`mimo-v2.6-flash`、max_tokens=131072、temperature=0；检索/credit/cap/路由/治理参数冻结。
- [fact] judge-v2 冻结：要点数契约、零要点丢弃、文本匹配重排+fallback、correct=模型整体 AND 全部 verdict、prompt hash/temperature 落盘、失败重试一次。
- [decision] 这是模型 + 输出预算 + judge rubric 联合切换，不单独归因于 128k。

### 37.2 205 题结果

| 指标 | Mode A | Mode B |
|---|---:|---:|
| GT | 136/164 | 149/164 |
| machine_ok | 61/137 | 70/137 |
| cross_talk | 65/169 | 7/169 |
| in_place_unused | 2/164 | 2/164 |
| length | 0 | 0 |
| judge missing | 0 | 0 |

- [fact] Mode A 平均引用数 1.93→3.36，cross_talk 29→65，新增串扰主要来自模型多引外域证据。
- [fact] Mode B machine_ok 48→70，但 cross_talk 2→7。
- [fact] 候选同答案复评：Mode A 87.56%、Mode B 83.33%；correct agreement 96.52%/98.53%，verdict agreement 93.53%/92.65%。

### 37.3 judge-v2 同口径复评

- [fact] Mode A：step judge 57.07% vs mimo 58.33%（+1.26pp）；machine_ok 63/137 vs 60/137（-2.19pp）。
- [fact] Mode B：step judge 51.47% vs mimo 52.94%（+1.47pp）；machine_ok 74/137 vs 68/137（-4.38pp）。
- [correction] 不能用 candidate 原口径 machine_ok 70/137 对比 step 原口径 48/137 宣称模型增益；两臂 judge rubric 不同，必须使用 judge-v2 同口径复评。

### 37.4 其他验收

- [fact] gov-bench-v2 fresh GT 18/18、current recall 12/16、exact action 7/18、errors 0；conflict flag coverage 108/108。
- [fact] 43 反馈场景 43/43，`applied_to_runtime=false`。
- [fact] B1/B2 已复算；66 项 answer-quality 测试、build/test/vet 与 provenance 校验通过。

### 37.5 决策

- [decision] 默认配置暂不切换：mimo 消除截断并略升 judge accuracy，但 Mode A 串扰显著上升、同口径 machine_ok 两臂均下降；保留为候选实验。
- [decision] 不覆盖 `config.toml` / `config-bench.toml`，不覆盖 run3、step final r2 或 gov 已发布 results。
- [open] 若后续继续优化，需要单独研究引用约束或跨域证据惩罚，且不能混入本轮联合切换结论。
- 审计指针：`ho_6f8b5e3f0189`（任务）、`ho_6b139b046fe0`（启动回执）、`ho_8cc6235f37c4`（最终回执）。

## 38. 128k 输出能力验证与正式 step 实验前门禁（2026-12-03 更新）

> generated_at: 2026-12-03T13:29:47Z  
> 触发：用户要求先证明 128k 输出预算可用，再准备切回 step 做正式实验；实验前必须更新文档并向用户回报。

### 38.1 新增事实

- [fact] `mimo-v2.6-flash` 端点接受 `max_tokens=131072`；最小 smoke 返回 `finish_reason=stop`、`content=OK`。
- [fact] 205 题 Mode A/B 全量运行 `finish_reason=length` 均为 0，judge missing 均为 0。
- [fact] 当前实测最大 completion tokens 为 Mode A 7,261、Mode B 9,347，未触顶。
- [fact] 验证文档与 smoke 原始记录已落盘：`qaq-agent/bench-results/final-quality/mimo-v2.6-flash/128k输出能力验证-2026-12-03.md`、`128k-smoke.json`。

### 38.2 解释边界

- [correction] “128k 可正常输出”只能表述为“端点接受 131072 上限且当前负载不触顶”，不能表述为“模型单次可生成 128k token”或“128k 必然优于 8k/32k”。
- [decision] 正式 step 实验是下一阶段候选，不属于 mimo 联合切换的结论。

### 38.3 决策与未决问题

- [decision] 当前不启动正式 step 实验，不修改默认 `config.toml` / `config-bench.toml`。
- [open] 正式实验拟切回 `step-5-preview`；是否保留 `max_tokens=131072` 需先确认。
- [open] 实验前必须更新正式配置、run-id、输出目录与验收口径，并向用户回报后再启动。

## 39. 阶段切换：正式进入生成侧调优，先建 step + 128k + judge-v2 基线（2026-12-03 更新）

> generated_at: 2026-12-03T13:35:00Z  
> 触发：用户要求更新阶段文档并准备进入生成侧调优。  
> 产物：`qaq-agent/bench-results/analysis/生成侧调优阶段启动-2026-12-03.md`、`qaq-agent/config-step-128k.toml`。

### 39.1 当前状态

- [fact] mimo + 128k 候选实验与 128k 输出能力验证均已完成。
- [fact] 正式生成侧调优基线已定义为 `step-5-preview + max_tokens=131072 + temperature=0 + gen-v2 + judge-v2`。
- [fact] 新配置 `config-step-128k.toml` 已创建；相对 `config-bench.toml` 仅 max_tokens 与 temperature 两处差异。
- [open] G0 正式基线尚未运行；候选 prompt 尚未创建或修改。

### 39.2 决策

- [decision] 正式进入生成侧调优阶段，但先跑 G0 基线，再改 prompt。
- [decision] 生成侧调优只允许单变量候选；检索、credit、cap、路由、治理、动作层继续冻结。
- [decision] 统一使用 judge-v2，禁止候选与基线混用 judge rubric。
- [decision] 不恢复旧 gen-v3 beta 四约束，不重试完整 Evidence Ledger。

### 39.3 实验队列

- [fact] G0：step + 128k + judge-v2 正式基线，待运行。
- [hypothesis] G1：引用纪律，降低跨项目/外域证据引用。
- [hypothesis] G2：证据使用，降低 B5 与在场未用。
- [hypothesis] G3：时效/冲突呈现，改善 current/stale 与 A3 双面。
- [hypothesis] G4：输出与缓存，稳定格式与缓存命中。

### 39.4 停止条件

- [decision] 基线出现 length/judge missing/网关事故 → 运行无效，修复后重跑。
- [decision] 候选 GT/串扰/外域/noise/A0/A3/A4 任一恶化 → 判负回滚。
- [decision] B5/ref_strict/在场未用无改善 → 无收益回滚。
- [decision] token p50 或 latency p95 增幅超过 15% → 判负。
- [decision] judge consistency 或 fact count 契约失稳 → 判负。

### 39.5 下一步

- [open] 向用户回报阶段文档与 G0 baseline 配置，确认后启动 baseline。
- [open] baseline 完成后，基于真实失败样例选择 G1–G4 的第一个单轴候选。

## 40. 压缩恢复索引 handoff 落盘（2026-12-03 更新）

> generated_at: 2026-12-03T13:42:41Z  
> 触发：用户要求编写索引类 handoff，便于上下文压缩后读回状态。

- [fact] 新增 `HANDOFF-QAQ-压缩恢复-2026-12-03.md`，作为压缩恢复第一入口。
- [fact] 全局交接升级为 v24，数据分析 HANDOFF 读取顺序已指向压缩恢复索引。
- [decision] 压缩恢复索引只记录当前焦点、下一步、冻结面、关键数字、产物指针与审计 ID；完整历史仍由 `HANDOFF-QAQ-现状交接.md` 承担。
- [open] G0 基线仍待用户确认后运行；候选 prompt 未修改。

## 41. 生成侧调优收口与最终回归（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：G0/judge-v3/G1/G2 阶段收口，进入最终全量回归与交付。

### 41.1 G0 与 SSE

- [fact] G0 正式基线为 `step-5-preview + 131072 + temperature=0 + gen-v2 + judge-v2`；205 题 Mode A/B 均 205/205，四项数据卫生门禁全零。
- [fact] non-streaming 请求触发上游约 60 秒响应头超时；新增默认关闭的 SSE 开关后完成恢复。最终 Mode A 201 non-streaming + 4 SSE，Mode B 203 non-streaming + 2 SSE。
- [fact] gov-bench-v2 fresh 18 题 errors 0；43 反馈场景 43/43；B1/B2 已复算；judge consistency 两臂 205/205 可比且零 repeat 错误。

### 41.2 judge-v3

- [fact] 新增 evidence sidecar、`qaq-bench evidence-export`、`qaq-judge-v3`；judge-v2 prompt/hash/`Result.Judge` 不变。
- [fact] 18 条金标准切片全部平反原争议细节，并额外检出 1 条真实来源归属错误。
- [fact] 全量 v3：Mode A 157 自动分母/97 correct、42 arbitration、6 no-evidence；Mode B 142 自动分母/81 correct、29 arbitration、34 no-evidence；0 truncated。
- [decision] v2/v3 互补双轴保留，不静默替换历史分数。

### 41.3 G1/G2 负结果

- [fact] G1 `gen-v4` Phase 1：supported 199→211、unsupported 12→13；真实退化为支持细节过度删除，Mode A unsupported 增量来自 A3 模板同答案 judge 噪声。G1 暂停。
- [fact] G2 r1 因 51142 上游拒绝连接作废；r2 数据卫生全零。status_grouped 0/24 重排 no-effect；domain_grouped 205 10/18 重排，仅 crosstalk 改善 1，supported_extra 103→72。G2 停止，不进入 Phase 2。
- [decision] 默认保持 gen-v2 + fuse_desc，不再重跑已否定变体。

### 41.4 架构与交付

- [fact] 架构设计提案定稿为“设计完成、未实现”；新增 `qaq-agent/ADAPTER-CONTRACT-DRAFT.md`。
- [fact] 新增无凭据 `qaq-agent/config.example.toml`，TOML 解析通过。
- [fact] 最终 205 题 Mode A/B 回归运行中；gov 零 LLM 导出与 43 反馈场景已完成，B1/B2 待回归后复算。
- [decision] PPT、双视角台本与 60s 视频待最终闭环跑完后完成，不提前冻结数字。
- [open] 完成最终回归、回填交付叙事/治理/阶段文档、执行公开仓库脱敏与提交前一致性检查。

### 41.5 审计指针

- G0/judge-v3：`ho_5e6a9d0273ec`、`ho_76300fad7b21`、`ho_347f7eeaf1f3`。
- G1：`ho_266d8658d42f`、`ho_0ede9cdfadc4`。
- G2：`ho_d08255b6084e`、`ho_353b16d6f0c0`、`ho_ad511bad005f`。
- 阶段总结：`阶段总结-生成侧调优收口-2026-12-04.md`。

## 42. 最终回归事故、bench 修复与暂停（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：最终全量回归出现 length/连接拒绝，用户要求立即停止；修复 bench 后选择暂停等待网关排查。

### 42.1 当前状态

- 最终回归 Mode A 205 题完成但无效；Mode B 未运行。
- Bench 套件已完成三轮 critic 修复，当前无 P0/P1/P2。
- 本地兼容网关的 64k 输出上限、响应头超时与断连仍待排查。
- 用户决定暂停等待；不重跑最终回归，不回填交付数字，不制作 PPT/台本/视频。

### 42.2 本轮新增事实

- [fact] `erb_constrained_0403` 在最终回归中 `finish_reason=length`、completion_tokens=64000、answer 为空、latency=248865ms。——来源：`qaq-agent/bench-results/final-regression-2026-12-04/full-enhanced-modeA-final.jsonl`。
- [fact] 同次运行另有 2 次生成阶段与 1 次 judge 阶段的 51142 连接拒绝。——来源：同一结果文件。
- [fact] 原 `chatWithRetry` 只重试 `net.Error`，文本型 HTTP 502/503 `client disconnected` 不重试；非流式响应体读取错误被吞掉。——来源：`internal/bench/runner.go`、`internal/llm/llm.go` 修复前代码。
- [fact] 修复后瞬态 408/429/5xx、client disconnected、timeout/EOF、限流等重试一次；length/空答案在 Mode A/B 都 fail-closed；Mode B 失败不再静默判错；生产默认不重试。——来源：`internal/llm/retry.go`、`internal/pipeline/pipeline.go`、`internal/bench/runner.go`。
- [fact] `go test/vet/build`、race 测试通过；critic 三轮复审最终无 P0/P1/P2。——来源：`instruction_ack.json` 与 critic 回执。

### 42.3 决策

- [decision] 最终回归 r1 判 invalid，所有数字不进入交付汇总。——决策人：用户，2026-12-04。
- [decision] 先修 bench 套件，再排查网关；当前暂停等待用户确认网关状态。——决策人：用户，2026-12-04。
- [decision] 默认冻结 gen-v2 + fuse_desc + step-5-preview + 131072 + SSE；bench 修复不改变模型、prompt、检索、credit、路由或治理。
- [decision] 最终回归有效前不制作 PPT、双视角台本与 60s 视频。

### 42.4 纠正

- [correction] 旧结论：最终 205 题回归正在运行，随后回填数字。
  - 新证据：Mode A 1 题 length、3 次连接拒绝；Mode B 未运行。
  - 新结论：最终回归 invalid，已停止。
  - 影响范围：最终交付数字、PPT/台本/视频全部暂停。
- [correction] 旧结论：131072 输出预算已验证可用。
  - 新证据：最终回归出现 completion=64000 的 length 空答案。
  - 新结论：只能确认端点接受 131072 参数，不能确认实际可用输出达到 128k；有效上限可能受网关/上游 64k 限制。
  - 影响范围：交付叙事不得宣称“128k 可正常输出”，只能表述为“配置上限 131072，曾出现 64k 截断，网关上限待查”。
- [correction] 旧结论：bench 已能处理网关瞬态错误。
  - 新证据：文本型 502/503、非流式断连、Mode B 失败占位均未覆盖。
  - 新结论：bench 存在系统性重试与 fail-closed 缺口。
  - 影响范围：此前多轮手动补跑才能清空错误；本轮已完成代码修复与回归测试。

### 42.5 未决问题

- [open] 本地兼容网关是否存在 64k 输出上限或 reasoning token 上限。——状态：exploring；优先级：P0；下一次验证：用户确认网关配置/日志。
- [open] `client disconnected` 是否来自网关、上游还是客户端；对应超时与重连策略是什么。——状态：exploring；优先级：P0；下一次验证：网关侧日志与单题复现。
- [open] 最终回归何时重跑、采用何种并发与超时策略。——状态：deferred；优先级：P0；依赖：网关问题确认。
- [open] PPT/台本/视频在最终回归有效后启动。——状态：deferred；优先级：P1。

### 42.6 下一步与依赖

- 用户确认网关恢复或调整后，先检查 64k/超时/断连配置。
- 用包含 `erb_constrained_0403` 的单题/小样本验证 bench 修复与网关行为。
- 小样本通过后再重跑最终 205 题 Mode A/B、gov action probe、B1/B2。
- 最终回归有效后才回填交付数字并制作 PPT/台本/视频。

### 42.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-04 | 最终回归 Mode A 完成 | `bench-results/final-regression-2026-12-04/full-enhanced-modeA-final.jsonl` | 1 length + 3 连接拒绝，运行 invalid |
| 2026-12-04 | 用户要求停止 | 后台任务 `bash-l1u8mn5n` 被 kill | Mode B 未运行 |
| 2026-12-04 | Bench 修复与 critic 复审 | `internal/llm/retry.go`、`internal/bench/runner_resilience_test.go`、`instruction_ack.json` | 重试/fail-closed/Mode A-B 一致性修复，critic CLEAN |
| 2026-12-04 | 用户选择暂停 | 会话决策 | 等待网关排查，不重跑、不制作 PPT |

## 43. 召回预算定向探针收口（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：网关恢复后，按 `ho_db4cbe565c84` 执行最后一轮 4 题 × Mode A/B × 3 arms 定向探针。

### 43.1 当前状态

- 24 组运行全部完成，数据卫生全零：error/length/judge missing/judge error 均为 0。
- 默认仍保持 `context_budget=6 + fuse_desc`；k=12 与 diverse 均不推广。
- 最终全量回归仍未重跑；本轮只验证复杂题预算/选择权衡。

### 43.2 新增事实

- [fact] k=12 提升 GT 文档覆盖与 fact coverage，但 B5/ref_strict/IPU/crosstalk/action_correct 无改善。——来源：`bench-results/recall-budget-probe/probe-summary.json`。
- [fact] k=12 token p50 增加约 41%–52%，latency p50 增加约 17%–42%。——来源：同上。
- [fact] k=12 diverse 进一步提升 GT/fact，但 Mode A crosstalk 1→2，token p50 +74%–148%，latency p50 +30%–49%，baseline top-6 保留率降至 A 19/24、B 18/24。——来源：同上。
- [fact] `0365` 即使 k=12/diverse 仍只有 4/9 GT docs；`0353` Mode A 仍 1/2，Mode B 2/2。——来源：同上。
- [fact] 选择器与 pipeline/bench 接入通过 critic 三轮复审，无 P0/P1/P2。——来源：`instruction_ack.json` 与 critic 回执。

### 43.3 决策

- [decision] `budget_k12` 不推广到全局或动态 budget。
- [decision] `budget_k12_diverse` 不推广。
- [decision] 默认保持 k=6 + fuse_desc；本轮作为“覆盖—成本—质量”权衡负结果留档。
- [decision] `0365` 后续方向转为查询分解/补充召回，不再继续加 k；`0353` Mode A 补召回、Mode B 优化生成利用。

### 43.4 纠正

- [correction] 旧假设：复杂题 GT 缺席主要靠扩大 context budget 解决。
  - 新证据：k=12/diverse 提升覆盖与 fact，但答案质量指标不改善且成本显著上升。
  - 新结论：预算不是当前主要瓶颈，不能为覆盖指标单独牺牲成本与串扰护栏。
  - 影响范围：默认 k=6 不变，动态 budget 不进入本轮交付。
- [correction] 旧假设：文档多样性选择可能无代价改善覆盖。
  - 新证据：diverse 增加 Mode A 串扰、显著提高 token/延迟，并替换部分 baseline top-6。
  - 新结论：多样性不能替代相关性/成本/串扰护栏。
  - 影响范围：diverse 不进入生产配置。

### 43.5 未决问题

- [open] 最终全量回归是否在探针通过后重跑。——状态：deferred；优先级：P0；依赖：用户确认。
- [open] `erb_constrained_0403` 的 64k length 是否仍存在。——状态：exploring；优先级：P0；下一次验证：最终回归或单题复现。
- [open] `0365` 的查询分解/补充召回是否值得后续立项。——状态：deferred；优先级：P1。

### 43.6 下一步

- 更新交付叙事、评测表、阶段总结与 handoff。
- 用户确认后决定是否重跑最终全量回归。
- 最终回归有效后再制作 PPT/台本/视频并执行发布检查。

### 43.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-04 | 探针代码实现与审查 | `BUILD-CONTRACT-RECALL-BUDGET-PROBE.md`、`internal/credit/selection.go` | 支持 k12/diverse，默认不变 |
| 2026-12-04 | 24 组探针运行 | `bench-results/recall-budget-probe/run-manifest.json` | 数据卫生全零 |
| 2026-12-04 | 指标分析与判定 | `probe-summary.md` / `probe-summary.json` | 候选不推广，默认 k=6 |
| 2026-12-04 | 回传数据分析 session | `ho_ebcdf6fa9655` | 收口结论同步 |

### 43.8 阶段收口索引与压缩恢复

- [fact] `HANDOFF-QAQ-阶段收口-2026-12-04.md` 已作为新 session/上下文压缩第一入口，明确“生成侧调优与最终回归尝试已收口”。——来源：本文件与阶段总结。
- [fact] 探针产物、`ho_db4cbe565c84` / `ho_ebcdf6fa9655` 与“最终回归 r2 待确认”状态已同步到现状交接、数据分析索引和未决问题文档。——来源：本轮文档更新。
- [decision] 当前不启动最终全量回归 r2；先由用户确认，再按“含 `erb_constrained_0403` 小样本 → 全量 Mode A/B → gov/B1/B2”顺序恢复。——决策人：用户待确认，2026-12-04。
- [open] `erb_constrained_0403` 的 64k length 仍未验证；PPT/台本/视频继续延期。——状态：deferred；优先级：P0/P1。

### 43.9 探针契约补全与审查纠正

- [correction] 旧 summary 只披露 `ref_strict`、B5、IPU、crosstalk 与 p50，未覆盖施工契约要求的 paired diff、judge/machine 分轴、`ref_hit/ref_subset`、P95、cached tokens、空答案与 evidence truncated。
  - 新证据：原始 24 组结果与 judge-v3 sidecar 仍在，`analyze_probe.py` 已升级为 schema v2 并补算全部缺失指标。
  - 新结论：k=12 的唯一引用约束收益是 `0367 ref_subset` 0→1；diverse 丢失该收益。Mode A 外域证据比例 8.3%→14.6%→25.0%，是比 crosstalk citation 数更完整的风险信号。
  - 影响范围：探针结论仍为“不推广”，但证据更完整；handoff、阶段总结与数据分析索引已同步。
- [fact] 4 题全部 `judge.correct=0`、`machine_ok=false`，`ref_hit/ref_strict` 恒为 4/4；本题集只能比较覆盖、约束与成本，不能证明答案正确率提升。——来源：`probe-summary.json` schema v2。
- [fact] 题集没有 current 引用标签，current citation recall 不可计算；run-manifest 未记录 qaq-bench/qaq-judge-v3 二进制哈希。——来源：`questions-4.jsonl`、`run-manifest.json`。
- [decision] 保留两个证据边界，不伪造 current recall，不把当前二进制哈希追溯写成运行时事实。
- [open] 若后续复跑探针，应在 run-manifest 中增加二进制哈希与数据库快照哈希。——状态：captured；优先级：P2。

## 44. GV1 动作策略 shadow sweep 收口（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：执行 handoff `ho_c8afe04a1f9f`，在 gov-bench-v2 18 题上校准 A0/A3/A4 动作策略。

### 44.1 当前状态

- 18 题 × 7 策略零 LLM shadow sweep 完成；baseline 动作 18/18 复现，action probe refs 与 reference baseline refs 18/18 一致。
- 四个阈值臂无动作变化；conflict_relation 与 a4_liveness 均出现主判据退化。
- **recommended=none**；生产默认配置、自动动作层与反馈 runtime 不变。
- 27 项 unittest 通过；critic 复审 P0/P1=0，剩余 3 个 P2-low 不阻塞。

### 44.2 新增事实

- [fact] baseline exact=7/18、A0=7/7、A3=0/5、A4=0/6、routing errors=11。——来源：`gov-bench-v2/results/gv1-action-shadow-sweep/sweep-summary.json`。
- [fact] conflict_relation exact=6/18、A0=3/7、A3=3/5、routing errors=12；a4_liveness exact=7/18、A0=5/7、A4=2/6、routing errors=11。——来源：同上。
- [fact] 逐策略动态护栏重算：GT 18/18、current recall 12/16、noise 2、真实 crosstalk 0/18 questions·0/108 citations、out-domain 0/108。——来源：同上。
- [fact] B1 stale warning 的 applicable 分母随 A3/A4 豁免变化；summary 同时披露 applicable、N/A、rate 与 all-labeled。——来源：`b1-*.json` 与 `sweep-summary.md`。

### 44.3 决策

- [decision] candidate 必须至少 2 个主判据改善，且 exact/A0/A3/A4 不下降、routing errors 不上升、护栏通过。
- [decision] GV1 无可推广策略，保持生产默认动作配置；Adaptive RAG 与自动动作层继续延期。
- [decision] B1/B2 后续复算独立存放，不由 sweep manifest 背书。

### 44.4 纠正

- [correction] 首轮实现把 a4_liveness 推荐为候选，忽略了 A0 7→3 的退化。
  - 新证据：独立复核发现推荐规则未包含 A0 非退化约束。
  - 新结论：候选规则加入 A0 并要求所有主判据无退化；修正后 a4_liveness 的 A0 为 7→5，仍不候选。
  - 影响范围：GV1 最终结论从 `a4_liveness` 改为 `none`。
- [correction] 首轮 summary 使用 gov-probe 的 crosstalk=18/18、out-domain=108/108 作为护栏。
  - 新证据：Go 侧将 `project_domain` 与 SourceRef 首段比较，产生伪指标。
  - 新结论：改用 candidate `project_id` 与 `project_domain` 计算真实 crosstalk，并使用 `out_of_domain_by_project_id`；真实值均为 0。
  - 影响范围：伪指标移入 `raw_disclosure/not_applicable_artifact`，不参与判定。
- [correction] 首轮 manifest 将外部 `b1-b2/` 产物重新签入 sweep。
  - 新证据：critic P1 指出 `--force` 会为陈旧后续产物背书。
  - 新结论：manifest 只签本次 30 个载荷文件；`b1-b2/` 独立并加 NOTICE。
  - 影响范围：GV1 溯源链已修复。

### 44.5 未决问题

- [open] 当前 18 题没有 per-case 可用性真值接入，conflict/A4 单变量臂都会误伤同证据集的其他意图题。——状态：captured；优先级：P1；下一次验证：设计 case-scoped 动作输入，不读题集真值。
- [open] 最终回归 r2 仍待用户确认；GV1 不替代 `erb_constrained_0403` 小样本验证。——状态：deferred；优先级：P0。

### 44.6 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-04 | GV1 sweep 实现与首轮运行 | `tools/gv1_action_shadow_sweep.py`、`results/gv1-action-shadow-sweep/` | 7 策略指标产出 |
| 2026-12-04 | 独立复核发现推荐/护栏口径问题 | critic `agent-80` 首轮 findings | 打回修正 |
| 2026-12-04 | 修复 P1/P2 并重跑 | 27 tests、manifest 30 payload hashes | recommended=none，P0/P1=0 |
| 2026-12-04 | 文档同步 | `gov-bench-v2/report.md` §14、阶段 handoff | GV1 正式收口 |
| 2026-12-04 | 回传数据分析 session | `ho_f43a41497034` | 逐策略指标、护栏与 recommended=none 同步 |

## 45. 治理阶段闭环与 GEN-META 计划落盘（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：用户要求先完成前一阶段治理的阶段闭环，并将下一阶段计划写入文档；GEN-META 任务 `ho_d3f5b23b2f71` 尚未开始。

### 45.1 当前状态

- 治理机制探索与 GV1 动作策略校准已收口，`recommended=none`，生产默认配置不变。
- GEN-META-1 计划已批准并写入 `qaq-agent/BUILD-CONTRACT-GEN-META-SALIENCE.md`，状态 `approved_not_started`。
- C 盘 Temp 去重备份已决策但尚未执行；不删除 C 盘原目录。
- 最终回归 r2 仍 deferred，GEN-META 不替代 `erb_constrained_0403` 小样本验证。

### 45.2 新增事实

- [fact] GV1 18 题 × 7 策略零 LLM 扫描完成，baseline 动作 18/18 复现、refs 18/18 一致；四阈值臂无变化，conflict/A4 臂均主判据退化。——来源：`gov-bench-v2/results/gv1-action-shadow-sweep/sweep-summary.json`。
- [fact] GEN-META 样本已核验为 24 题，覆盖 project_related、metadata、completeness、constrained、A3、negative/abstention、global 与 current/stale；故意排除 `erb_constrained_0403`。——来源：`bench-questions/bench-questions-v0.jsonl` 与计划样本表。
- [fact] `qaq-bench` 默认结果与 trace 是相对路径 `bench-results/...`，正常从 `qaq-agent` 启动落 D 盘；Go 测试 `t.TempDir()` 与线程库异常回退可能使用 C 盘 Temp。——来源：`cmd/qaq-bench/main.go`、`cmd/qaq/main.go`、`cmd/qaq-feishu/main.go`。
- [fact] C 盘约 38GB 可用、E 盘约 483GB 可用；Temp 中约 10GB 为旧 QAQ 仓库副本，含少量 unique/changed 文件，另有约 192MB `bench-copy.db`。——来源：本机目录与 SHA-256 比对结果。

### 45.3 决策

- [decision] 治理阶段正式闭环；GV1 不推广，自动动作层、Trust λ、gov fuse 与反馈 runtime 保持冻结。
- [decision] GEN-META-1 只改 L4 呈现，新增独立 `l4_format`，`gen_version` 保持 gen-v2；若判负，不再开新的生成侧附加实验。
- [decision] 新实验重产物放 E 盘，D 盘只保留样本、脚本与紧凑总结。
- [decision] GEN-META 开跑前先做 C 盘 Temp 去重备份并校验 SHA-256；只复制，不删除原目录。
- [decision] 最终回归 r2 仍待用户确认，先跑含 `erb_constrained_0403` 的小样本。

### 45.4 纠正

- [correction] 旧担忧：bench 结果默认保存到 C 盘 Temp。
  - 新证据：`qaq-bench` 默认 `-out bench-results/results.jsonl`、`-trace-dir bench-results/traces`，均为相对路径；只有测试与异常回退使用 Temp。
  - 新结论：不必迁移既有 bench 归档，但新实验必须显式使用 E 盘并设置临时环境变量。
  - 影响范围：磁盘纪律与 Temp 备份计划。
- [correction] 旧假设：Temp 旧目录都是可清理的无用缓存。
  - 新证据：大目录主要是重复仓库副本，但包含少量独有测试、审查脚本、历史结果与旧 DB。
  - 新结论：先去重备份有用产物，再谈清理；当前不删除任何 C 盘目录。

### 45.5 未决问题

- [open] C 盘 Temp 去重备份尚未执行。——状态：decided；优先级：P1；下一次验证：运行 `backup_c_temp.py` 并校验 E 盘哈希。
- [open] GEN-META-1 尚未实施。——状态：decided；优先级：P1；依赖：ISS-GM-01。
- [open] per-case 动作可用性输入仍缺失。——状态：captured；优先级：P1；当前不阻塞 GEN-META。
- [open] 最终回归 r2 与 `erb_constrained_0403` 64k length 仍未验证。——状态：deferred；优先级：P0。

### 45.6 下一步与依赖

- 先执行 Temp 备份门禁，确认 E 盘哈希清单。
- 再按施工契约实现 L4 format、配置、测试与 24 题样本。
- 三臂实验与 critic 复审后，决定是否进入全量回归或生成侧收口。
- 最终回归恢复与交付物料制作仍按原门禁执行。

### 45.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-04 | 治理阶段闭环总结 | `阶段总结-治理阶段闭环与GV1收口-2026-12-04.md` | 固定 GV1 负结果与下一阶段边界 |
| 2026-12-04 | GEN-META 施工契约落盘 | `qaq-agent/BUILD-CONTRACT-GEN-META-SALIENCE.md` | 计划 approved_not_started |
| 2026-12-04 | GEN-META/磁盘未决问题 | `bench-results/analysis/未决问题-GEN-META与磁盘-2026-12-04.md` | 备份、实验、per-case 输入与回归关系入账 |
| 2026-12-04 | C 盘 Temp 只读比对 | 目录清单与 SHA-256 比对 | 确认需备份 unique/changed 产物，尚未执行 |

## 46. 压缩恢复索引落盘（2026-12-04 更新）

> generated_at: 2026-12-04  
> 触发：开启下一阶段前需要压缩上下文并读回状态；本轮只写索引，不启动 Temp 备份或 GEN-META。

### 46.1 当前状态

- 新增 `HANDOFF-QAQ-压缩恢复-2026-12-04.md`，作为压缩后的第一入口。
- 阶段收口、现状交接、数据分析索引、历史压缩恢复入口与 v2 交接文档均已统一指向新索引。
- 治理阶段仍为闭环状态；GV1 recommended=none；GEN-META approved_not_started；Temp 备份未执行；最终回归 r2 未启动。

### 46.2 决策

- [decision] 新索引只承担“30 秒恢复 + 读取顺序 + 下一步 + 禁止项”，完整历史仍由 `HANDOFF-QAQ-现状交接.md` 承担。
- [decision] 压缩后先确认无活跃 benchmark、Temp 备份未执行、GEN-META 未开始、最终回归 r2 未启动、默认配置未切换。
- [decision] 本轮不执行备份、不修改代码、不运行实验。

### 46.3 未决问题

- [open] Temp 去重备份尚未执行。——状态：decided；优先级：P1。
- [open] GEN-META-1 尚未开始。——状态：decided；优先级：P1；依赖：Temp 备份。
- [open] 最终回归 r2 与 `erb_constrained_0403` 64k length 仍未验证。——状态：deferred；优先级：P0。

### 46.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-04 | 压缩恢复索引落盘 | `HANDOFF-QAQ-压缩恢复-2026-12-04.md` | 新 session 第一入口 |
| 2026-12-04 | 交接入口统一 | 阶段收口/现状交接/数据分析索引/历史恢复/v2 交接 | 避免压缩后读错旧状态 |

## 47. GEN-META-1 实施、审查与开跑（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：用户要求读回压缩恢复状态并进入新阶段测试；Temp 备份门禁通过后启动 GEN-META-1。

### 47.1 当前状态

- C 盘 Temp 去重备份已完成：81,925 个文件纳入清单，63,167 个与当前仓库一致，18,757 个独特/变更文件复制到 E 盘，独立哈希复核失败 0；C 盘原目录未删除。
- GEN-META-1 的 `l4_format`、prompt 渲染、配置、pipeline/bench/trace 字段、A1 升级路径与 24 题样本已实现。
- 首轮 critic 发现 4 个 P0、2 个 P1 及若干 P2；修复后复审 P0/P1/P2=0。
- 24 题 Mode B × 3 臂实验已启动，后台任务 `bash-na018zm1`；原始结果、evidence、judge-v3 与 trace 写 E 盘。

### 47.2 新增事实

- [fact] Temp 备份复制 3,129,983,057 字节，生成 `manifest.jsonl`、`SHA256SUMS.txt` 与 `summary.json`；独立复核 18,757 个复制文件全部哈希一致。——来源：E 盘备份清单与本轮复核脚本。
- [fact] baseline L4 golden 字节不变；`fill` 改为单次确定性替换，含 `{status}`/`{text}` 的证据正文不再被二次替换。——来源：`internal/prompt/l4_format_test.go` 与全量测试。
- [fact] 两个候选配置与 `config-step-128k-sse.toml` 仅差 `[prompt].l4_format`。——来源：`internal/config/l4_format_test.go`。
- [fact] 24 题样本哈希与 roster 已预注册校验，明确排除 `erb_constrained_0403`；按期望动作派生 L4 影响题为 16 题。——来源：`sample-manifest.json`、`test_genmeta.py`。

### 47.3 决策

- [decision] 使用 `config-step-128k-sse.toml` 作为 baseline，候选仅改 `l4_format`；并发 2、SSE、temperature=0、max_tokens=131072。
- [decision] 实验脚本在开跑前自动重建 `qaq-bench` 与 `qaq-judge-v3`，避免陈旧二进制 silently 忽略新配置。
- [decision] judge-v3 `no_evidence` 是预期类别，单列统计，不计入 judge missing/error 护栏。
- [decision] 最终回归 r2 仍待用户确认，GEN-META 不替代截断题小样本验证。

### 47.4 纠正

- [correction] 首轮实现存在脚本仓库路径多拼一层、分析指标键名不匹配、no_evidence 被误判为 judge 错误、陈旧二进制风险等问题。
  - 新证据：critic 首轮 4 个 P0、2 个 P1；复审逐项复现。
  - 新结论：修复路径、自动构建、no_evidence 语义、指标键与分母、baseline 护栏、样本哈希和 manifest 原子写入。
  - 影响范围：首跑直到复审通过后才启动，避免无效生成浪费。
- [correction] 旧担忧是 bench 结果默认落 C 盘 Temp；新实验已显式使用 E 盘运行根与 E 盘临时目录。
  - 新证据：`run_probe.py` 的 `QAQ_E_ROOT`、`TMP/TEMP/TMPDIR` 与绝对 `-out/-trace-dir`。
  - 新结论：GEN-META 重产物不复用 C 盘 Temp。

### 47.5 未决问题

- [open] GEN-META 三臂结果尚未产出，不能判断 metadata salience 是否有效。——状态：implementing；优先级：P1；下一次验证：等待 `bash-na018zm1` 完成后运行 `analyze_probe.py`。
- [open] 最终回归 r2 与 `erb_constrained_0403` 64k length 仍未验证。——状态：deferred；优先级：P0。

### 47.6 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | Temp 去重备份执行与复核 | `backup_c_temp.py`、E 盘 `c-temp-2026-12-04` 备份清单 | ISS-GM-01 关闭，不删除 C 盘原目录 |
| 2026-12-05 | GEN-META 实现与单测 | `internal/prompt/l4_format_test.go` 等、`test_genmeta.py` | 全仓 Go 测试与 9 项 Python 单测通过 |
| 2026-12-05 | critic 复审 | 首轮 findings 与复审报告 | P0/P1/P2=0，允许开跑 |
| 2026-12-05 | 三臂实验启动 | 后台任务 `bash-na018zm1` | 24×3 生成与 judge-v3 运行中 |

## 48. GEN-META-1 R1 截断事故与阻塞（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：GEN-META baseline 臂在 `erb_project_related_0379` 命中 64000 completion 上限，按契约停止。

### 48.1 当前状态

- GEN-META R1 **invalid / blocked**；baseline 24 行完成，但 1 行 length/空答案，meta_header 与 meta_role 未运行，judge-v3 未运行。
- 失败模式与最终回归 r1 的 `erb_constrained_0403` 一致：配置 `max_tokens=131072`，实际 `completion_tokens=64000`、`finish_reason=length`、答案为空。
- 本机 `127.0.0.1:51142` 监听进程为 `gemini-shim.exe`；本轮未读取或修改其配置与日志。

### 48.2 新增事实

- [fact] `erb_project_related_0379` 的 `completion_tokens=64000`、`latency_ms=244806`、`answer=""`、`error="llm: output truncated (finish_reason=length)"`。——来源：E 盘 `baseline-modeB.jsonl`。
- [fact] 对应 trace 的 `generate` 事件记录 `answer_len=0`、`finish_reason=length`、`tokens=67387`。——来源：`traces/gen-meta-baseline-r1/t_2bc7ed4cb09fcfc6.jsonl`。
- [fact] 实验脚本按预期 fail-closed，未跳过错误行，未静默进入候选臂。——来源：`bash-na018zm1` 退出码 1 与 R1 invalid 记录。

### 48.3 决策

- [decision] 按施工契约 §11 立即停止 GEN-META R1；不产出指标判定，不使用 baseline 数字回填交付。
- [decision] 先确认 `gemini-shim.exe` / 上游的 64000 completion 上限或 reasoning 占额行为，再做单题/小样本验证。
- [decision] 小样本通过前不重跑 GEN-META 三臂，也不启动最终回归 r2。

### 48.4 未决问题

- [open] `gemini-shim.exe` 是否固定 64000 completion 上限，或模型 reasoning 是否占满 completion 额度。——状态：captured；优先级：P0；下一次验证：用户授权后只读检查网关配置/日志，或由用户确认上限。
- [open] GEN-META 结果仍缺失。——状态：blocked；优先级：P1；依赖：64k 截断问题解决。
- [open] 最终回归 r2 与 `erb_constrained_0403` 仍未验证。——状态：deferred；优先级：P0。

### 48.5 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | GEN-META R1 失败 | `bash-na018zm1`、E 盘 baseline 结果与 trace | R1 invalid，meta 臂未运行 |
| 2026-12-05 | invalid 记录落盘 | `GEN-META-R1-INVALID.md` | 保留事故证据与下一步门禁 |
| 2026-12-05 | 网关进程定位 | `51142 → gemini-shim.exe` | 截断排查范围收敛到本地 shim/上游 |

## 49. 截断归因纠正：64000 是观察值，不是已确认上限（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：用户反馈上游显示错误均为客户端主动断开，而非上游报错；重新检查 QAQ 调用链后纠正归因。

### 49.1 新增事实

- [fact] QAQ 的 pipeline/bench 没有 240/250 秒 context deadline；LLM HTTP 客户端仅有 300 秒总超时。——来源：`internal/llm/llm.go`、`internal/pipeline`、`internal/bench`、`cmd/qaq-bench/main.go`。
- [fact] 失败行 `latency_ms=244806`，低于 300 秒 HTTP 超时；SSE 解析器在收到 `[DONE]` 或 EOF 后返回并关闭响应体。——来源：`baseline-modeB.jsonl` 与 `internal/llm/llm.go:173-235`。
- [fact] 上游明确返回了 `finish_reason=length` 与 `completion_tokens=64000`；但“64000 是上游硬上限”尚未证实。——来源：E 盘结果与 trace。
- [fact] 用户观察上游日志显示客户端主动断开；当前缺少 `[DONE]`、content/reasoning 长度与关闭原因的逐请求诊断。——来源：用户反馈。

### 49.2 纠正

- [correction] §48 将“实际输出上限表现为 64000”写得过强。
  - 新证据：调用链无 240/250 秒 deadline；上游反馈客户端主动断开；缺少 SSE 关闭语义诊断。
  - 新结论：R1 仍 invalid，但根因是“SSE length/空答案/主动断开”的归因问题，不能直接认定为上游 64000 硬上限。
  - 影响范围：GEN-META 与最终回归 r2 继续保持阻塞；文档不再把 64000 当作已确认配置上限。

### 49.3 决策

- [decision] 在归因澄清前不再发起生成；不读取或修改工作区外的 `gemini-shim.exe` 配置/日志。
- [decision] 下一步先给 QAQ SSE 客户端补最小诊断：是否收到 `[DONE]`、content/reasoning 字符数、finish_reason、usage 与关闭原因；再用单题复现。
- [decision] 诊断区分“正常 `[DONE]` 后关闭”与“异常中途断开”后，才决定修客户端、调请求参数或调整 prompt。

### 49.4 未决问题

- [open] `finish_reason=length` 是上游真实结束原因，还是客户端关闭后被网关归类。——状态：captured；优先级：P0。
- [open] 64000 completion tokens 是否全部为 reasoning，或包含未解析的 content。——状态：captured；优先级：P0。
- [open] GEN-META 三臂结果仍缺失。——状态：blocked；优先级：P1。

## 50. LLM 客户端修复、单题验证与 GEN-META R2 启动（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：用户确认上游无限制，要求修复客户端并发/SSE 关闭问题并重跑失败题。

### 50.1 新增事实

- [fact] `internal/llm/llm.go` 现在共享克隆自默认传输层的 `http.Transport`，`MaxConnsPerHost=1`、`MaxIdleConnsPerHost=1`；generation/judge 在同 host 上串行。——来源：代码与 `TestDefaultTransportSerializesConcurrentRequests`（20 次通过）。
- [fact] SSE 收到 `[DONE]` 后继续扫描到 EOF，并记录 `saw_done/content_chars/reasoning_chars/close_reason`。——来源：`internal/llm/llm.go`、pipeline/bench trace 与单测。
- [fact] `erb_project_related_0379` 单题重跑成功：`finish_reason=stop`、`latency_ms=46229`、completion=7804、`saw_done=true`、`close_reason=done_eof`、content_chars=4627、reasoning_chars=24244。——来源：E 盘 `diagnostics/client-fix-rerun-0379.jsonl` 与 trace。
- [fact] `erb_constrained_0403` 单题重跑成功：`finish_reason=stop`、`latency_ms=22015`、completion=3732、`saw_done=true`、`close_reason=done_eof`、content_chars=1487、reasoning_chars=12752；judge correct=1。——来源：E 盘 `diagnostics/client-fix-rerun-0403.jsonl` 与 trace。
- [fact] R1 产物已封存到 E 盘 `gen-meta-salience/r1-invalid/`；R2 使用独立 run label `r2`，后台任务 `bash-8k87h7es`。——来源：文件系统与运行命令。

### 50.2 纠正

- [correction] R1 后将排查重点转向网关上限，方向错误。
  - 新证据：用户确认上游无限制；客户端缺少 host 级并发限制，且 `[DONE]` 后立即关闭；修复后两道历史失败题均正常结束。
  - 新结论：当前证据支持客户端 SSE 关闭/并发问题，而非网关 64000 硬上限；R1 仍 invalid，但不再归因于网关。
  - 影响范围：GEN-META R2 已启动；最终回归 r2 仍需用户确认。

### 50.3 决策

- [decision] 保留 R1 为 invalid 审计样本，不覆盖；R2 在新 run label 下运行。
- [decision] R2 仍按 24 题 Mode B × 3 arms、并发 2、SSE、temperature=0、max_tokens=131072；LLM 传输层每 host 1 连接。
- [decision] R2 完成后运行 `analyze_probe.py`，并重点检查 `saw_done/close_reason`、错误行与配对不变量。

### 50.4 未决问题

- [open] GEN-META R2 三臂结果尚未产出。——状态：implementing；优先级：P1；下一次验证：等待 `bash-8k87h7es`。
- [open] LLM 稳定性修复的 critic 复审仍在后台；单题实证已通过。——状态：captured；优先级：P2。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 50.5 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | LLM 并发/SSE 修复 | `internal/llm/llm.go`、trace 诊断字段 | 同 host 串行，DONE 后排空到 EOF |
| 2026-12-05 | 0379 单题重跑 | `diagnostics/client-fix-rerun-0379.jsonl` | 46.2s，stop/done_eof，非空答案 |
| 2026-12-05 | 0403 单题重跑 | `diagnostics/client-fix-rerun-0403.jsonl` | 22.0s，stop/done_eof，judge correct=1 |
| 2026-12-05 | R1 封存 | `gen-meta-salience/r1-invalid/` | 保留事故证据，不覆盖 |
| 2026-12-05 | R2 启动 | 后台任务 `bash-8k87h7es` | 24×3 生成与 judge-v3 运行中 |

## 51. LLM 稳定性二次修复与 R2 最终重启（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：critic 指出首轮客户端修复存在排队超时、HTTP/2 未限流、DONE 后排空丢答案等 P0；中止 R2 后完成二次修复。

### 51.1 新增事实

- [fact] 首轮 R2 `bash-8k87h7es` 已停止，半成品封存到 E 盘 `gen-meta-salience/r2-aborted/`；未产生有效结论。——来源：TaskStop 与文件系统。
- [fact] 并发限制改为包级 per-host 应用层信号量，在 `http.Client.Do` 前 acquire、body 关闭后 release；排队不计入 300s 请求超时，HTTP/1.1/HTTP/2 同效。——来源：`internal/llm/llm.go` 与 critic 第二轮复审。
- [fact] `[DONE]` 后继续用同一 scanner 排空并合并尾随 usage，2 秒上限；超时/错误保留答案与诊断；无 `[DONE]` 的截断流 fail-closed。——来源：`internal/llm/llm.go` 与测试。
- [fact] 最终代码单题验证 `erb_project_related_0379`：43.0s、total_tokens=9436、`stop/done_eof`、content_chars=4709、reasoning_chars=19516、答案非空。——来源：E 盘 `diagnostics/client-final-0379.jsonl` 与 trace。
- [fact] critic 第二轮结论 P0=0；尾随 usage P1 已进一步修复并通过 `go test ./internal/llm -count=20`。——来源：critic 报告与 coder 验证。

### 51.2 决策

- [decision] 使用最终代码重新启动 GEN-META R2，run label `r2-final`，后台任务 `bash-6pnq2jqd`。
- [decision] 保留 `r1-invalid` 与 `r2-aborted` 为审计样本，不覆盖、不混入结果。
- [decision] R2 完成后必须同时检查 token 非零、`saw_done/close_reason`、错误行与配对不变量，再运行分析脚本。

### 51.3 未决问题

- [open] GEN-META R2 最终结果尚未产出。——状态：implementing；优先级：P1；下一次验证：等待 `bash-6pnq2jqd`。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 51.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 首轮 R2 中止 | `bash-8k87h7es`、`r2-aborted/` | 避免无效数据继续积累 |
| 2026-12-05 | LLM 二次修复 | 应用层信号量、SSE 排空/usage/空流修复 | P0=0，P1 尾随 usage 修复 |
| 2026-12-05 | 最终 0379 单题验证 | `diagnostics/client-final-0379.jsonl` | 43.0s，9436 tokens，done_eof |
| 2026-12-05 | R2 最终重启 | 后台任务 `bash-6pnq2jqd` | 24×3 生成与 judge-v3 运行中 |

## 52. GEN-META-1 R2 收口：两臂均不推广（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：R2 最终版三臂生成与 judge-v3 全部完成，配对分析判定两臂均 stop。

### 52.1 新增事实

- [fact] R2 三臂各 24 行，均 0 error、0 length、0 空答案、0 judge missing、0 judge error、0 evidence truncated；judge-v3 各 21 条可判 + 3 条预期 `no_evidence`。——来源：`probe-summary.json` 与独立复核脚本。
- [fact] 三臂 `evidence_refs`、`action`、`answer_credit` 逐题完全一致；实际生成行均 `saw_done=true`、`close_reason=done_eof`；`SourceRef:` 格式漂移 0。——来源：三臂结果/trace 与独立复核。
- [fact] baseline：fact coverage 62/186=33.33%、B5 12/18=66.67%、ref_strict 15/16=93.75%、supported_extra=233、crosstalk=2 questions/2 citations、IPU=0/20。——来源：`probe-summary.json`。
- [fact] meta_header：fact coverage 67/186=36.02%，仅 1 项主判据改善；token max +43.4%、latency max +72.8%，超过 25% 护栏。——来源：同上。
- [fact] meta_role：fact coverage 63/186=33.87%、B5 10/18=55.56%，两项主判据改善；但 supported_extra 233→189，A3/global supported_extra 18→17，触发支持细节保留护栏。——来源：同上。

### 52.2 决策

- [decision] GEN-META-1 状态 `completed_negative`；`meta_header` 与 `meta_role` 均不推广，默认 L4 保持 baseline。
- [decision] 按施工契约，GEN-META 判负后不再开新的生成侧附加实验。
- [decision] R1 invalid、首轮 R2 半成品与 R2 有效结果分开归档；只有 R2 数字可进入交付材料。
- [decision] 最终回归 r2 仍待用户确认；GEN-META R2 不替代最终回归。

### 52.3 纠正

- [correction] R1 后曾怀疑网关 64000 上限；客户端二次修复后，0379/0403 单题与 R2 三臂均正常结束。
  - 新证据：R2 0 length/0 error，所有生成行 `done_eof`；0379/0403 单题通过。
  - 新结论：R1 主因是客户端 SSE 关闭/并发实现，不是已确认的网关上限。
  - 影响范围：网关配置未修改；客户端修复保留为正式能力。

### 52.4 未决问题

- [open] 最终回归 r2 尚未运行；`erb_constrained_0403` 仅完成单题验证。——状态：deferred；优先级：P0；下一次验证：用户确认后先小样本再全量。
- [open] per-case 动作可用性输入仍缺失。——状态：captured；优先级：P1；当前不阻塞交付收尾。

### 52.5 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | R2 三臂完成 | `bash-6pnq2jqd`、三臂结果/evidence/judge/trace | 有效数据集，0 生成错误 |
| 2026-12-05 | 配对分析 | `probe-summary.json`、`GEN-META-R2-SUMMARY.md` | 两臂均 stop |
| 2026-12-05 | 阶段总结 | `阶段总结-GEN-META收口-2026-12-05.md` | 生成侧附加实验收口 |
| 2026-12-05 | 回传数据分析 session | `ho_e94053bc8715` | R2 指标、护栏与 completed_negative 同步 |

## 53. GT-front / GT-inject oracle 诊断启动（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：读取数据分析 session handoff `ho_655578e7199f`，新增离线 oracle 诊断，区分证据位置、覆盖与生成利用瓶颈；不改生产代码/配置。

### 53.1 新增事实

- [fact] 四题样本为 `erb_project_related_0365/0367/0379/0353`，Mode A/B 共 8 个组合；只使用 `expect_refs` 文档级 GT，不注入 gold answer/facts/judge 标签。——来源：`bench-results/gt-injection-probe/sample-manifest.json`。
- [fact] GT 覆盖核查发现 Mode B 多题 GT 未进候选池，因此保留可选 `gt_oracle` 作为独立第四臂；oracle 只补候选池外 GT。——来源：候选池只读核查。
- [fact] baseline Mode A/B 各 4 行已完成；baseline 输入已备份并锁定 SHA-256，探针输出改名 `probe-{arm}-mode*.jsonl`，不会覆盖 baseline。——来源：E 盘 `gt-injection-probe/baseline-inputs-backup/` 与运行清单。
- [fact] 离线运行器已完成并通过 critic 复审 P0/P1=0；支持四臂、逐行落盘、error 行继续、候选资格门、embedding cosine oracle 选块。——来源：`bench-results/gt-injection-probe/` 与复审报告。
- [fact] 32 次生成 + 32 次 judge-v3 诊断已启动，后台任务 `bash-5ec3vcit`；Ollama 两文本数组 embedding 探针通过（1024 维）。——来源：运行命令与 embedding 探针。

### 53.2 决策

- [decision] 本实验是 oracle diagnostic，不是生产候选；不进入 runtime、默认配置或交付性能声明。
- [decision] 四臂为 baseline / gt_front / gt_inject / gt_oracle；top-k=6，模型、prompt、温度、SSE、judge-v3 与 GEN-META 冻结面一致。
- [decision] 结果只用于决定后续投入召回/排序还是生成侧；GEN-META R2 负结果继续留档，但不由本诊断改写。

### 53.3 未决问题

- [open] GT oracle 诊断结果尚未产出。——状态：implementing；优先级：P1；下一次验证：等待 `bash-5ec3vcit` 完成后运行 `analyze_probe.py`。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 53.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 读取诊断 handoff | `ho_655578e7199f` | 确立 GT-front/inject/oracle 实验边界 |
| 2026-12-05 | 样本与 baseline | `questions-4.jsonl`、baseline Mode A/B | 8 组合基线就绪 |
| 2026-12-05 | 运行器实现与审查 | `main.go`、`probe.go`、`analyze_probe.py` | P0/P1=0，允许运行 |
| 2026-12-05 | 32 次诊断启动 | 后台任务 `bash-5ec3vcit` | 四臂 × 8 组合运行中 |

## 54. GT oracle 诊断收口：生成利用/推理是当前主瓶颈（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：32 次生成与 32 次 judge-v3 全部完成，0 失败行；四臂配对分析完成。

### 54.1 新增事实

- [fact] 32/32 行完成，0 error、0 judge error；baseline 输入运行前后字节一致。——来源：`run-status.json`、`run-manifest.json`。
- [fact] baseline GT 文档覆盖 16/56=28.57%，fact coverage 12/132=9.09%；gt_front 覆盖不变、位置显著前移，但质量指标不变。——来源：`summary.json`。
- [fact] gt_inject GT 覆盖 33/56=58.93%，fact coverage 35/132=26.52%；gt_oracle 覆盖 34/56=60.71%，fact coverage 36/132=27.27%。——来源：同上。
- [fact] 四臂 × 8 组合的 judge correct 与 content correct 全部为 0；B5 保持 100%，ref_strict 保持 100%。——来源：同上。
- [fact] 逐题 judge 理由显示遗漏集中在安全回滚门槛、状态/trace 采集、恢复流程与审计 artifacts，不是引用格式或证据不存在。——来源：0379 等题 judge-v3 facts/summary。

### 54.2 判定

- [decision] 位置/注意力不是当前主瓶颈：gt_front 将 GT 平均位置降到约 1.71、GT 首位率升到 100%，但答案质量无变化。
- [decision] 证据覆盖与候选池外补召回有收益，但不足以带来正确答案：gt_inject/oracle 显著提升 GT 覆盖与 fact coverage，judge 仍全零。
- [decision] 当前最明确的瓶颈是生成利用/推理：即使 GT 文档覆盖约 61%，模型仍只覆盖约 27% 的固定要点。
- [decision] 后续优先投入生成侧综合、答案完整性与推理链路，不再继续堆召回/排序；本诊断不进入生产。
- [decision] 样本仅 4 题且 judge 全零，结论作为诊断信号，不宣称统计显著性。

### 54.3 未决问题

- [open] 生成侧具体应优先改 prompt 结构、推理步骤还是答案校验，需要后续小样本实验。——状态：captured；优先级：P1。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 54.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 32 次诊断完成 | `bash-5ec3vcit`、`probe-*.jsonl`、`rows/` | 0 失败行 |
| 2026-12-05 | 四臂分析 | `summary.json`、`GT-ORACLE-SUMMARY.md` | 生成利用/推理瓶颈诊断 |
| 2026-12-05 | 输入与产物哈希 | `run-manifest.json`、`baseline-inputs-backup/` | baseline 未被覆盖，可复盘 |
| 2026-12-05 | 回传数据分析 session | `ho_d55959be9d60` | GT oracle 指标与生成利用/推理瓶颈同步 |

## 55. REACT-1 受限自适应召回诊断启动（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：读取数据分析 session handoff `ho_a84f923dbd14`，实现 baseline / react_fixed / react_auto 三臂 shadow 诊断；不改生产默认值。

### 55.1 新增事实

- [fact] 样本为 4 道复杂题 + 2 道简单对照题，Mode A/B 共 12 个组合；baseline 12 行已完成，0 error/judge error。——来源：`bench-results/react-auto-probe/questions-6.jsonl`、baseline 结果。
- [fact] Planner 使用独立 512-token SSE 客户端，只输出 search/finish；补检索绑定原项目/scope，重复 query 不召回，跨项目漂移停止。——来源：`bench-results/react-auto-probe/react.go`。
- [fact] 硬预算为最多 2 轮、4 个 follow-up query、fixed 12 条/auto 16 条证据、ReAct 循环 120 秒；达到上限记录 `budget_exhausted`。——来源：`sample-manifest.json` 与运行器。
- [fact] 运行器经 critic 多轮复审，P0/P1=0；baseline 用同一 JudgeV3 重判，循环/成本指标包含 error 行。——来源：critic 复审与测试。
- [fact] 三臂诊断已启动，后台任务 `bash-7l6xhj5p`；逐行产物写 E 盘 `bench-results/react-auto-probe/rows/`。——来源：运行命令与 `run-status.json`。

### 55.2 决策

- [decision] react_fixed 保证 exactly one search；react_auto 可在补检索轮内多次 search，最多 4 query，模型自选 finish。
- [decision] 本实验只作诊断，不进入 runtime、生产配置或默认检索链路。
- [decision] 最终答案仍用 gen-v2 + baseline L4；模型、温度、SSE、credit、路由、动作层、judge-v3 冻结。

### 55.3 未决问题

- [open] REACT-1 三臂结果尚未产出。——状态：implementing；优先级：P1；下一次验证：等待 `bash-7l6xhj5p` 完成后运行 `analyze_probe.py`。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 55.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 读取 ReAct handoff | `ho_a84f923dbd14` | 确立三臂与预算契约 |
| 2026-12-05 | 六题 baseline | `baseline-modeA/B.jsonl` | 12 组合基线就绪 |
| 2026-12-05 | 运行器实现与审查 | `main.go`、`react.go`、`probe.go`、`analyze_probe.py` | P0/P1=0，允许运行 |
| 2026-12-05 | 三臂诊断启动 | 后台任务 `bash-7l6xhj5p` | baseline/fixed/auto 运行中 |

## 56. REACT-1 收口：补召回有覆盖收益，但无答案质量收益（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：36 行三臂诊断全部完成，0 失败行；质量、循环、成本与退出行为分析完成。

### 56.1 新增事实

- [fact] 36/36 行完成，0 error、0 judge error；baseline 输入未被覆盖。——来源：`run-status.json`、`run-manifest.json`。
- [fact] baseline GT 覆盖 20/60=33.33%、fact coverage 27/148=18.24%；react_fixed 覆盖 33/60=55.00%、fact 38/148=25.68%；react_auto 覆盖 26/60=43.33%、fact 32/148=21.62%。——来源：`summary.json`。
- [fact] 三臂 judge correct 分别为 4/10、4/9、4/9，content correct 同值；复杂题三臂均为 0，简单题 baseline 已全部正确。——来源：同上。
- [fact] react_auto 12/12 全部 budget exhausted，其中 5/12 为 Planner 512-token 截断，7/12 为 evidence budget；early-exit=0，没有任何 Planner 主动 finish。——来源：逐题 exit_reason 与 loop 统计。
- [fact] react_fixed 10/12 命中 evidence budget；token max 17,416→31,699（+82%），react_auto 29,586（+70%），超过 +50% 护栏。——来源：成本统计与 verdict。
- [fact] query drift=0；react_fixed ref_strict 100%→91.67%，Mode A crosstalk question 率 16.67%→20.00%，护栏失败。——来源：`summary.json`。

### 56.2 判定

- [decision] REACT-1 状态 `completed_negative`；react_fixed 与 react_auto 均不推广，不进入生产或默认检索链路。
- [decision] 补召回能提升 GT 覆盖与 fact coverage，但未转化为 judge/content correct；复杂题仍全部答错，继续支持“生成利用/推理是当前主瓶颈”。
- [decision] react_auto 未体现自适应：Planner 512-token 对 step-5-preview 过紧，且系统倾向填满证据预算；简单题不早退。
- [decision] 若未来重做 Planner，需先解决 reasoning 截断与证据预算填充行为；属于新实验，本轮不自动开启。
- [decision] 样本仅 6 题，结论作为诊断信号，不宣称统计显著性。

### 56.3 未决问题

- [open] 生成侧具体应优先改 prompt 结构、推理步骤还是答案校验，仍需用户确认后设计。——状态：captured；优先级：P1。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 56.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 36 行诊断完成 | `bash-7l6xhj5p`、`probe-*.jsonl`、`rows/` | 0 失败行 |
| 2026-12-05 | 三臂分析 | `summary.json`、`REACT-1-SUMMARY.md` | 两臂均不推广 |
| 2026-12-05 | 输入与产物哈希 | `run-manifest.json` | baseline 未覆盖，可复盘 |
| 2026-12-05 | 回传数据分析 session | `ho_feb74b490c5e` | ReAct 三臂指标、退出行为与负结果同步 |

## 57. LLM 参数统一：effort=max、context=1M、output=128K（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：用户指出 Planner 512 上限不应被当作全局 LLM 配置，要求所有模型调用统一拉满。

### 57.1 新增事实

- [fact] `LLMConfig` 新增 `ReasoningEffort`、`ContextWindow`、`MaxOutputTokens`，默认分别为 `max`、`1000000`、`131072`；`EffectiveMaxTokens()` 优先使用 `max_output_tokens`。——来源：`internal/config/config.go`。
- [fact] `llm.NewFromConfig` 统一创建 Generator、Planner、Judge；wire 发送 `max_tokens=131072`、`reasoning_effort="max"`、`context_window=1000000`，不重复发送 `max_output_tokens`。——来源：`internal/llm/llm.go` 与请求测试。
- [fact] ReAct Planner 已移除 512 硬编码，运行时使用 `cfg.LLM.EffectiveMaxTokens()`；历史 512 结果保留，不覆盖。——来源：`bench-results/react-auto-probe/main.go`、`sample-manifest.json`。
- [fact] 最小 SSE 冒烟通过：`finish_reason=stop`、`[DONE]`、0.904 秒、content=OK、reasoning_tokens=8，网关接受三个参数。——来源：`<QAQ_RESULTS>/bench-results/llm-config-smoke.json`。
- [fact] `go test ./...`、`go vet ./...`、ReAct 13 项与 GT oracle 8 项 Python 测试通过。——来源：本轮验证命令。

### 57.2 决策

- [decision] 后续所有模型调用统一使用 `reasoning_effort="max"`、`context_window=1000000`、`max_output_tokens=131072`；不得在单个实验中静默降低。
- [decision] ReAct 512-token 结果标记为历史预算实验；是否用 128K 预算重跑由用户确认，本轮不自动重跑。
- [decision] Judge 仍固定 temperature=0，模型名与 base_url 不变；只统一 token/effort/context 参数。

### 57.3 未决问题

- [open] 是否用 128K Planner 预算重跑 REACT-1，或直接进入最终回归 r2。——状态：captured；优先级：P1；下一次验证：用户确认。
- [open] 最终回归 r2 仍待用户确认。——状态：deferred；优先级：P0。

### 57.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | LLM 参数统一改造 | `internal/config`、`internal/llm`、各调用方 | 消除局部 512/旧构造器漂移 |
| 2026-12-05 | 配置与测试更新 | 5 个实际配置、ReAct manifest、全量测试 | 默认 max/1M/128K |
| 2026-12-05 | SSE 冒烟 | `llm-config-smoke.json` | 网关接受新参数并正常 stop |
| 2026-12-05 | 回传数据分析 session | `ho_dcfe927707b3` | 统一 LLM 参数与历史 512 边界同步 |

## 58. 阶段收口：生成侧诊断与 LLM 参数统一（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：GT oracle、REACT-1 两轮诊断完成，LLM 参数统一改造与冒烟验证完成；阶段进入用户决策点。

### 58.1 当前状态

- GT oracle 与 REACT-1 均为 `completed_negative`，不进入生产或默认检索链路。
- LLM 参数已统一为 `reasoning_effort="max"`、`context_window=1000000`、`max_output_tokens=131072`，Generator、Planner、Judge 全部走 `NewFromConfig`。
- 当前无活跃 benchmark；下一步由用户确认用 128K Planner 重跑 REACT-1，或进入最终回归 r2。
- 最终回归 r1 仍 invalid；最终回归 r2 未启动。

### 58.2 新增事实

- [fact] GT oracle 32/32 完成：baseline GT 覆盖 28.57%、fact 9.09%；gt_inject 覆盖 58.93%、fact 26.52%；gt_oracle 覆盖 60.71%、fact 27.27%；四臂 judge/content 全为 0。——来源：`gt-injection-probe/summary.json`。
- [fact] REACT-1 36/36 完成：baseline GT 覆盖 33.33%、fact 18.24%；react_fixed 覆盖 55.00%、fact 25.68%；react_auto 覆盖 43.33%、fact 21.62%；三臂 judge 为 4/10、4/9、4/9。——来源：`react-auto-probe/summary.json`。
- [fact] REACT-1 历史 512 预算下，react_auto 12/12 预算耗尽，5/12 为 Planner token 截断，early-exit=0；react_fixed token max +82%，ref_strict 下降。——来源：同上。
- [fact] LLM 参数统一后最小 SSE 冒烟通过：`stop/[DONE]`、0.904 秒、content=OK、reasoning_tokens=8。——来源：`<QAQ_RESULTS>/bench-results/llm-config-smoke.json`。
- [fact] `go test ./...`、`go vet ./...`、ReAct 13 项与 GT oracle 8 项 Python 测试通过。——来源：本轮验证命令。

### 58.3 决策

- [decision] GT oracle 与 REACT-1 均不推广；不再继续堆召回轮数、证据数量或排序变体。
- [decision] 当前主瓶颈仍判定为生成利用/推理；后续实验围绕答案综合、完整性与校验设计，需用户确认后立项。
- [decision] LLM 参数固定 max/1M/128K，任何调用方不得重新硬编码更低预算。
- [decision] REACT-1 512 结果保留为历史预算实验；是否用 128K 重跑由用户决定，本轮不自动重跑。
- [decision] 最终回归 r2 继续等待用户确认；GEN-META、GT oracle、REACT-1 均不能替代最终回归。

### 58.4 纠正

- [correction] 把 handoff 的 Planner 512-token 预算误当成全局 LLM 配置。
  - 新证据：用户明确要求 effort=max、context=1M、output=128K；统一配置后冒烟通过。
  - 新结论：512 只是历史 ReAct 实验预算，不是项目默认；所有模型调用统一使用 max/1M/128K。
  - 影响范围：ReAct Planner、Generator、Judge 与各 CLI/bench 调用方；历史结果不回填。
- [correction] R1 后曾怀疑网关存在 64000 输出硬上限。
  - 新证据：客户端修复后 0403 单题、GEN-META R2、GT oracle、REACT-1 最终生成均未再出现 length/空答案。
  - 新结论：R1 主因是客户端 SSE 关闭/并发实现，不是已确认的网关上限。
  - 影响范围：网关未修改；客户端修复保留为正式能力。
- [correction] REACT-1 中覆盖/fact 提升曾被期待转化为答案质量。
  - 新证据：judge/content 无实际增量，复杂题三臂均为 0。
  - 新结论：覆盖信号不等于答案质量，生成利用/推理仍是当前主瓶颈。

### 58.5 未决问题

- [open] 是否用 128K Planner 预算重跑 REACT-1。——状态：captured；优先级：P1；下一次验证：用户确认后使用新运行目录与统一 LLM 配置。
- [open] 生成侧下一步是改 prompt 结构、推理步骤还是答案校验。——状态：captured；优先级：P1；下一次验证：用户确认方向后设计小样本。
- [open] 最终回归 r2 尚未运行。——状态：deferred；优先级：P0；下一次验证：用户确认后先跑含 `erb_constrained_0403` 的小样本，再跑全量 Mode A/B、gov action probe、B1/B2。

### 58.6 下一步与依赖

- 若用户选择重跑 REACT-1：使用 128K Planner、统一 max/1M/128K 配置、新 run label/目录，不覆盖历史 512 结果。
- 若用户选择最终回归 r2：先小样本验证 0403，再全量回归；通过后才回填交付数字与制作物料。
- 两条路径都依赖用户明确确认；本轮不自动启动。

### 58.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | GT oracle 收口 | `GT-ORACLE-SUMMARY.md`、`ho_d55959be9d60` | 定位生成利用/推理瓶颈 |
| 2026-12-05 | REACT-1 收口 | `REACT-1-SUMMARY.md`、`ho_feb74b490c5e` | 两臂不推广，512 预算负结果留档 |
| 2026-12-05 | LLM 参数统一 | `internal/config`、`internal/llm`、`ho_dcfe927707b3` | max/1M/128K 唯一入口 |
| 2026-12-05 | SSE 冒烟 | `llm-config-smoke.json` | 网关接受新参数并正常 stop |

## 59. 有限抽样重跑阶段索引落盘（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：用户要求写索引类 handoff，准备进入有限抽样重跑阶段并压缩读回状态。

### 59.1 当前状态

- 新增 `HANDOFF-QAQ-有限抽样重跑-2026-12-05.md`，作为新阶段第一入口。
- 旧压缩恢复索引与现状交接已统一指向新入口。
- 当前无活跃 benchmark；有限抽样样本尚未最终锁定。
- 新阶段默认对象为 REACT-1 128K 预算重跑，必须重新生成 baseline，不得复用历史 512 结果。

### 59.2 决策

- [decision] 进入有限抽样重跑阶段，先小样本门禁，再决定是否扩展。
- [decision] 建议 Gate A 使用 2 道复杂题 `erb_project_related_0365/0379` + 1 道简单题 `erb_basic_0031`，Mode A/B × 3 臂 = 18 行；该样本为建议，待用户确认。
- [decision] Gate A 通过后再扩展到原 6 题 36 行；若 Planner 仍截断、auto 不早退、质量无改善或成本护栏失败，则停止。
- [decision] 新运行使用 `react-auto-128k-probe/` 新目录与统一 max/1M/128K 配置，不覆盖历史 `react-auto-probe/`。

### 59.3 未决问题

- [open] 有限抽样具体 qid/数量是否按 3 题 Gate A 执行。——状态：captured；优先级：P1；下一次验证：用户确认。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 59.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 新阶段索引落盘 | `HANDOFF-QAQ-有限抽样重跑-2026-12-05.md` | 压缩后第一入口 |
| 2026-12-05 | 旧入口统一 | 压缩恢复索引、现状交接 | 避免读回旧阶段状态 |
| 2026-12-05 | 有限抽样门禁建议 | 3 题 Gate A → 6 题 Gate B | 样本待用户确认 |

## 60. 架构演进 P0/P1 决策、接口冻结与跨 Session 审批闭环（2026-12-05 更新）

> generated_at: 2026-12-05  
> 触发：读取 user-global handoff `ho_b4caa3e83d50`，完成架构演进方向、12 个未决项、两轮跨 Session 审批与 8 个接口冻结项；用户要求将 handoff→wait→审批回写流程技能化。

### 60.1 当前状态

- 架构 P0/P1 共 12 个未决项已完成高层决策，状态均为 `decided`。
- 8 个施工前 P0 接口冻结项已定案，审批结论为 `approve_with_changes`，状态 `approved_for_construction`。
- 4 个 P0 correctness 细节需并入 Protobuf/OpenAPI/schema 定稿；不属于架构返工。
- 本轮只更新设计与文档，未修改生产代码、配置或评测产物。

### 60.2 新增事实

- [fact] 首版定位为单机内部服务，面向单组织内多项目并行的知识密集型产品与运营团队；目标规模、QPS、SLO 与内部技术栈未知。——来源：用户讨论。
- [fact] 架构采用 `qaqd` API/Query、`qaq-worker` 写入/构建、`qaq-index` 检索三进程全隔离；首版同机、按可拆机设计；SQLite/WAL 事实源，worker 单写，qaqd 只读；qaqd↔qaq-index 使用 gRPC/Protobuf。——来源：`未决问题-架构演进缺失面-2026-12-05.md` ARCH-01。
- [fact] 对外使用 HTTP/JSON + OpenAPI，版本采用 `/v1 + schema_version`；上传采用两段式 job + upload/commit；新写路径异步化，旧 `/v1` 同步接口保留一个发布周期适配。——来源：ARCH-02、`接口冻结-架构演进-2026-12-05.md` §1。
- [fact] tenant 命名空间、tenant 事件链、新 ID 带 tenant 前缀、SourceRef + CitationEnvelope、索引/缓存租户隔离已冻结。——来源：ARCH-03、接口冻结 §4/§7。
- [fact] qaqd 计算 query embedding；qaq-index 返回 raw pool + 折叠代表，代表正文内联、超限截断并可 fetch；新增 `fetch_evidence/fetch_document`。——来源：接口冻结 §2/§3。
- [fact] 新 Plugin 不做快照降级；旧客户端仅在 qaqd 传输故障且未收到权威响应时读快照；权威 4xx/5xx 一律不降级。——来源：接口冻结 §5。
- [fact] SQLite 读事务、worker 写事务、job lease、snapshot manifest + artifact URI 原子发布、expand/contract 迁移已冻结。——来源：接口冻结 §6/§7。
- [fact] 演示版硬门为构建/契约/权限/smoke/行为等价；性能只记录与告警，不设发布硬门。——来源：接口冻结 §8。
- [fact] 架构审批 handoff `ho_cea926981f00` 返回 `approve_with_changes`；接口冻结审批 handoff `ho_ac284f23ad76` 返回 `approve_with_changes`，批准进入施工。——来源：workspace 黑板 `arch-review/2026-12-05-p0-p1`、`arch-review/2026-12-05-interface-freeze`。

### 60.3 决策

- [decision] 采用单机内部服务先行、预留 SaaS 演进边界的路线；不提前引入 Postgres、Kafka、Kubernetes、外部向量库或配置中心。
- [decision] 保留 `qaqd` 与 Harness 生成平面分离；qaqd 返回 EvidenceBundle，不绑定最终答案、prompt 或 action。
- [decision] 其他 Harness 通过 Plugin/tool 接入；Plugin Core + Trae 适配优先，pi/OpenAI SDK 作为演示 Harness 兜底。
- [decision] 演示版业务工具全开，但用户鉴权、写 scope、tenant/project/org 隔离不绕过；admin 工具不暴露。
- [decision] 新 Plugin 写 API 全异步 job；旧同步 API 仅作一个发布周期兼容适配。
- [decision] 容量验收以 qaqd 工具 QPS 为主，2 vCPU/4GB 作为低配参考节点；实际容量数字待压测。
- [decision] 将“发送 handoff → 等待黑板审批 → 记录 verdict”的协作流程固化为项目 skill。

### 60.4 纠正

- [correction] 将“服务端轻”理解为代码量或部署轻。
  - 新证据：用户明确目标为低 CPU、低内存服务器仍能承受大量请求。
  - 新结论：优化对象是在线热路径、资源占用与吞吐，不是削减服务端职责。
- [correction] 将上传 skill 理解为通用文档格式转换。
  - 新证据：用户明确 skill 指 Markdown 正文与 metadata 的双重规范化，接近 `phase-doc-keeper`。
  - 新结论：当前上传不覆盖 OCR、PDF/DOCX 解析、企业源 adapter 或完整治理推断。
- [correction] 将 qaqd 返回格式称为“标准 QAQ Harness 格式”。
  - 新证据：完整 Harness 格式会耦合 prompt、credit、action 与生成策略。
  - 新结论：qaqd 返回 EvidenceBundle；Plugin 负责转换成宿主 Harness 格式。
- [correction] 曾建议短期先循环现有 `/v1/ingest`，后续再补正式端点。
  - 新证据：用户要求端点与函数契约尽早确定。
  - 新结论：上传端点与函数契约提前定义，并采用两段式 job + upload/commit。
- [correction] 架构提案曾把 qaqd 描述为直接负责 ingest/feedback/索引。
  - 新证据：三进程全隔离与 worker 单写决策。
  - 新结论：qaqd 负责 API/Query，worker 负责写入/构建/反馈投影，qaq-index 负责召回。
- [correction] ARCH-10 曾写“每阶段必须通过性能门禁”，与 ARCH-12“性能只记录”冲突。
  - 新证据：用户明确当前只做简易 bench 与批量指标记录。
  - 新结论：行为等价、契约、权限、故障注入与回滚演练是硬门；性能仅记录与告警。

### 60.5 未决问题

- [open] 4 个 P0 契约细节并入 Protobuf/OpenAPI/schema：幂等键作用域、正文截断默认值、旧同步适配错误映射、mTLS dev/local 模式。——状态：decided；优先级：P0；下一次验证：schema 定稿评审。
- [open] P1 澄清：qualified 过滤归属、各 job type 终态、迁移期旧二进制写入限制、旧 config 兼容适配。——状态：captured；优先级：P1。
- [open] 实际容量曲线、2 vCPU/4GB 压测数字与真实机调优尚未完成。——状态：deferred；优先级：P1；下一次验证：实现简易 bench 后运行。
- [open] Protobuf/OpenAPI、三进程组件图、tenant 迁移脚本与实施任务拆解尚未落盘。——状态：captured；优先级：P0；下一次验证：进入契约草案阶段。

### 60.6 下一步与依赖

- 先起草三进程组件图、`qaq.index.v1` Protobuf、WorkerCommand、EvidenceBundle/CitationEnvelope/PolicySnapshot/OpenAPI schema。
- 将 4 个 P0 correctness 细节并入 schema，再进入实现任务拆解。
- 实现顺序遵循 shadow + canary、expand/contract、按 tenant/project 回滚。
- 本轮审批只代表架构与接口方向获批，不代表代码已实现。

### 60.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 读取架构 handoff | `ho_b4caa3e83d50` | 启动架构演进讨论 |
| 2026-12-05 | P0/P1 未决项决策 | `未决问题-架构演进缺失面-2026-12-05.md` | 12 项高层决策定案 |
| 2026-12-05 | 架构方向审批 | `ho_cea926981f00`、`arch-review/2026-12-05-p0-p1` | approve_with_changes，提出 8 个冻结项 |
| 2026-12-05 | 接口冻结 | `接口冻结-架构演进-2026-12-05.md` | 8 项接口与一致性定案 |
| 2026-12-05 | 接口冻结审批 | `ho_ac284f23ad76`、`arch-review/2026-12-05-interface-freeze` | 批准进入施工，4 个契约细节并入 |
| 2026-12-05 | 协作流程技能化 | `.agents/skills/handoff-review-loop/SKILL.md` | 固化 handoff→wait→审批回写流程 |
| 2026-12-05 | 新架构施工目录初始化 | `qaq-arch/README.md` | 独立施工场所，现有 qaq-agent 不动 |
| 2026-12-05 | 新架构落地索引 handoff | `HANDOFF-QAQ-新架构落地-2026-12-05.md` | 压缩后第一入口，读回架构、审批、施工目录与下一步 |

## 61. 阶段切换：等待主 session 实验数据与架构落地报告（2026-12-05 更新）

> generated_at: 2026-12-05T06:16:55Z  
> 触发：架构 P0/P1 与接口冻结已批准施工，新架构施工目录已初始化；用户明确下一阶段任务是等待主 session 实验数据发回与架构 session 架构落地报告。

### 61.1 当前状态

- 架构方向与 8 个接口冻结项已审批通过，结论为 `approve_with_changes`，批准进入施工。
- 4 个 P0 correctness 细节需并入 Protobuf/OpenAPI/schema：幂等键作用域、正文截断默认值、旧同步适配错误映射、mTLS dev/local 模式。
- 新架构施工目录 `qaq-arch/` 已初始化，现有 `qaq-agent/` 不动。
- 主 session 实验数据尚未发回；架构 session 落地报告尚未生成。
- 本阶段不新增实验、不改生产默认配置、不开启自动动作层。

### 61.2 本轮新增事实

- [fact] 架构审批黑板 `arch-review/2026-12-05-p0-p1` 与 `arch-review/2026-12-05-interface-freeze` 均已写入 `approve_with_changes`。——来源：workspace 黑板。
- [fact] 接口冻结主文档状态为 `approved_for_construction`，8 个 P0 冻结项已覆盖前置审批问题。——来源：`qaq-agent/bench-results/analysis/接口冻结-架构演进-2026-12-05.md`、`未决问题-架构演进缺失面-2026-12-05.md` §5.5。
- [fact] 新架构落地索引 `HANDOFF-QAQ-新架构落地-2026-12-05.md` 已落盘，作为架构施工阶段第一入口。——来源：过程文档 §60.7。
- [fact] LLM 参数已统一为 `reasoning_effort="max"`、`context_window=1000000`、`max_output_tokens=131072`；历史 512 Planner 结果不回填。——来源：过程文档 §57–§58。

### 61.3 决策

- [decision] 当前进入“等待实验数据 + 等待架构落地报告”阶段，不并行开启新实验。
- [decision] 主 session 实验数据到回后，先做有效性与口径复核，再决定是否进入交付数字冻结。
- [decision] 架构 session 落地报告到回后，先审批契约、行为等价、权限、故障与回滚证据，再认可架构落地。
- [decision] 自动动作层、gov fuse、Trust λ、prompt、credit、cap、路由继续冻结；反馈 `applied_to_runtime=false`。

### 61.4 未决问题

- [open] 主 session 实验数据是否已完成、运行是否有效、是否可进入交付汇总。——状态：captured；优先级：P0；下一次验证：等待 handoff/报告后复核。
- [open] 最终回归 r2 是否已由主 session 执行并冻结哈希。——状态：deferred；优先级：P0；下一次验证：等待主 session 回执。
- [open] 架构 session 的 Protobuf/OpenAPI/schema 是否已并入 4 个 P0 correctness 细节。——状态：implementing；优先级：P0；下一次验证：架构落地报告评审。
- [open] 三进程行为等价、权限对抗、故障注入、快照发布与回滚演练是否通过。——状态：captured；优先级：P0；下一次验证：架构落地报告与测试产物。
- [open] P1 澄清项：qualified 过滤归属、各 job type 终态、迁移期旧二进制写入限制、旧 config 兼容适配。——状态：captured；优先级：P1。

### 61.5 下一步与依赖

- 等待主 session 发回实验数据：复核 run validity、config/effort/max output provenance、质量指标、成本/延迟与回归哈希。
- 等待架构 session 发回落地报告：复核契约冻结、三进程拓扑、SQLite/WAL 一致性、jobs/outbox、CitationEnvelope、迁移回滚与验收门禁。
- 两份报告到回前，不更新交付数字、不制作最终 PPT/视频、不宣称架构已实现。

### 61.6 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 架构方向审批 | `arch-review/2026-12-05-p0-p1`、`ho_cea926981f00` | 三进程与 12 项高层决策获批 |
| 2026-12-05 | 接口冻结审批 | `arch-review/2026-12-05-interface-freeze`、`ho_ac284f23ad76` | 8 项冻结项获批，4 个契约细节并入 |
| 2026-12-05 | 新架构施工目录初始化 | `qaq-arch/README.md` | 架构施工进入独立目录 |
| 2026-12-05 | 进入等待阶段 | 本文件 §61 | 下一阶段等待实验数据与架构落地报告 |

## 62. REACT-1 128K Gate A 收口：截断清零，但自适应与成本门禁失败（2026-12-05 更新）

> generated_at：2026-12-05T06:23:48Z  
> 触发：用户确认按 3 题 Gate A 方案立即实验；Mode A/B baseline 与 ReAct 三臂全部完成。

### 62.1 当前状态

- Gate A 18/18 行完成，0 error、0 length、0 空答案、0 judge error。
- 状态为 `completed_negative`：Gate A 不通过，不扩展 6 题 Gate B。
- 最终回归 r2 仍未启动，不能被本轮有限抽样替代。

### 62.2 本轮新增事实

- [fact] 样本为 `erb_project_related_0365`、`erb_project_related_0379`、`erb_basic_0031`，Mode A/B × 3 臂共 18 行；baseline 使用统一 128K 配置重新生成。——来源：`bench-results/react-auto-128k-probe/questions-3.jsonl`、`run-manifest.json`。
- [fact] Planner token-limit=0；`react_auto` 主动 `planner_finish`=0/6，budget-exhausted=5/6，early-exit=1/6。——来源：`summary.json` 与 `rows/`。
- [fact] 简单题 Mode A 执行 2 次 query 后 no-new-evidence，Mode B 一次 query 后填满 16 条证据预算；复杂题 4/4 均执行补检索。——来源：逐题 `exit_reason`、`query_count`、`evidence_count`。
- [fact] baseline GT 覆盖 25.00%、fact 15.22%；react_fixed 44.44%/20.65%；react_auto 50.00%/20.65%。judge/content correct 分子均为 2，分母因 arbitration 从 5 变为 4，不能解释为质量提升。——来源：`summary.json`。
- [fact] ref_strict 三臂均 100%，crosstalk 与 query drift 均 0；react_fixed exactly-one-search 6/6 通过。——来源：`summary.json`。
- [fact] react_fixed token max 31,490，较 baseline +113.76%；react_auto token p50 +68.91%、token max +103.43%、latency p50 +59.22%，均超过 +50% 成本护栏。——来源：`summary.json`、`gate-a-verdict.json`。

### 62.3 决策

- [decision] Gate A 判定不通过，不扩展 Gate B，不进入生产或默认检索链路。
- [decision] 128K 解决了 Planner 截断，但没有解决 ReAct-auto 的适配行为；后续若继续该方向，需要重新设计 stop policy、证据预算或 Planner prompt，而不是继续增加 token。
- [decision] 覆盖/fact 提升仍未转化为 judge/content correct；生成利用/推理瓶颈判断维持。
- [decision] 最终回归 r2 继续等待用户单独确认。

### 62.4 纠正

- [correction] 旧假设：REACT-1 的负结果主要由 Planner 512-token 截断造成。
  - 新证据：128K 下 token-limit=0，但 auto 仍无主动 finish、5/6 预算耗尽，成本护栏继续失败。
  - 新结论：512 截断是历史运行问题，但不是 ReAct-auto 失败的唯一或主要原因。
  - 影响范围：后续不再把“提高 Planner 预算”视为 ReAct 路线的充分修复。
- [correction] 旧期待：GT/fact 覆盖提升可能转化为答案质量。
  - 新证据： judge/content correct 分子仍为 2，arbitration 分母变化造成表面比例上升。
  - 新结论：覆盖增量仍不等于答案质量增量。

### 62.5 未决问题

- [open] 是否停止 ReAct 路线并转入最终回归 r2，或重新设计 Planner stop policy/证据预算后再做新实验。——状态：captured；优先级：P1；下一次验证：用户确认方向。
- [open] 最终回归 r2 尚未运行。——状态：deferred；优先级：P0；下一次验证：用户确认后先跑含 `erb_constrained_0403` 的小样本，再跑全量 Mode A/B、gov action probe、B1/B2。

### 62.6 下一步与依赖

- 向用户汇报 Gate A 负结果与停止依据。
- 若用户选择继续 ReAct：先设计新的 stop policy 与预算实验，不直接扩大样本。
- 若用户选择收口：进入最终回归 r2 的用户确认环节。

### 62.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 读取重跑建议 | `ho_3a1ef647b6e0`、`实验整合与有限重跑请求-2026-12-05.md` | 作为建议评估，未直接替代 Gate A |
| 2026-12-05 | Gate A baseline | `bash-nxa59y8m`、`baseline-modeA/B.jsonl` | 6/6 stop/[DONE]，0 error |
| 2026-12-05 | Gate A 三臂 | `bash-rkcg3nsk`、`rows/`、`run-manifest.json` | 18/18 完成，0 失败 |
| 2026-12-05 | Gate A 分析 | `summary.json`、`gate-a-verdict.json`、`GATE-A-SUMMARY.md` | 不通过，不扩展 Gate B |

## 63. Gate A 冻结为真实 Harness + Plugin 实验对照组（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户怀疑当前自定义 Harness 的模型调用实现可能存在问题，要求将 Gate A 存为后续真实 Harness + Plugin 实验的对照组。

### 63.1 当前状态

- Gate A 产物已冻结为 `frozen_control`，生成 `control-group-manifest.json`，记录 29 个产物与源脚本哈希。
- 对照组定位为“当前 Go Harness 直接模型调用”，不是已知正确的黄金基线。
- 后续真实 Harness + Plugin 实验必须写入新目录，不得覆盖或回填本对照组。

### 63.2 本轮新增事实

- [fact] 冻结清单覆盖 baseline、6 个 probe 文件、18 个 row、summary、gate verdict、run manifest 与源脚本哈希。——来源：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/control-group-manifest.json`。
- [fact] 对照组保留完整配置 provenance：model、base_url、effort=max、context=1M、max output=128K、temperature=0、SSE、prompt 与检索预算。——来源：`run-manifest.json`。
- [hypothesis] 当前自定义 Harness 的模型调用实现可能存在请求形状、SSE、重试、prompt 组装或 tool-loop 差异；尚未由真实 Harness + Plugin 对照验证。

### 63.3 决策

- [decision] Gate A 负结果继续有效，但只代表“当前自定义 Harness 调用链下”的表现，不能单独归因于 ReAct 方法本身。
- [decision] 后续真实 Harness + Plugin 实验必须同题、同 Mode、同模型参数、同 prompt/judge 口径逐题配对。
- [decision] 分歧时先排查请求参数映射、prompt/证据序列化、SSE 生命周期、tool-loop/stop policy，再比较质量指标。
- [decision] 在对照完成前，不重跑、不覆盖、不回填 Gate A 产物。

### 63.4 纠正

- [correction] 旧结论边界：Gate A negative 被直接视为 ReAct-auto 方法在当前配置下的失败。
  - 新证据：用户提出模型调用实现可能存在差异，且当前对照组缺少真实 Harness + Plugin 的调用链对照。
  - 新结论：保留“当前 Harness 下 auto 无主动 finish、预算耗尽、成本失败”的事实；但“ReAct 方法本身无效”仍为未验证结论。
  - 影响范围：后续实验解释、交付叙事与路线决策必须带上调用链对照组边界。

### 63.5 未决问题

- [open] 当前自定义 Harness 的模型调用是否与真实 Harness + Plugin 存在行为差异。——状态：captured；优先级：P0；下一次验证：用同题同配置运行真实 Harness + Plugin，并按 `CONTROL-GROUP.md` 的契约做请求与结果 diff。

### 63.6 下一步与依赖

- 当前不新增实验，保留对照组。
- 真实 Harness + Plugin 实验就绪后，先复现 Gate A 18 行，再决定是否需要重新解释或重跑 ReAct 路线。
- 最终回归 r2 仍待用户单独确认。

### 63.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 用户提出模型调用嫌疑 | 用户讨论 | 新增未验证假设，不改写 Gate A 事实 |
| 2026-12-05 | 冻结对照组 | `CONTROL-GROUP.md`、`control-group-manifest.json` | 29 个产物哈希固化，禁止覆盖 |
| 2026-12-05 | 更新结论边界 | 本文件 §63 | Gate A negative 绑定当前 Harness 调用链 |

## 64. omkc Plugin Query 真实 Harness 实验（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户纠正实验方向，要求把 `query` 作为插件安装到 omkc，由真实 Harness 直接调用并观察回答。

### 64.1 当前状态

- `qaq-query` 插件已安装到 `<HOME>/.omkc/plugins/managed/qaq-query/`，工具名为 `query`。
- 两个新 omkc 进程已完成真实工具调用；当前会话需 `/reload` 后才能直接使用新工具。
- 简单题答案正确，与 CLI baseline 基本一致；复杂题答案定性上更完整，但尚未做同 JudgeV3 配对复评。
- 自定义 `plugin-query-probe` ReAct 实验已停止，不作为真实 Harness 结论。

### 64.2 本轮新增事实

- [fact] `/v1/retrieve` 返回候选池而非最终 top-k：简单题 `k=1` 仍返回 38 个 hit、212,911 bytes。——来源：`<QAQ_RESULTS>/bench-results/omkc-plugin-query/simple-raw.json`。
- [fact] 头部 800 字截断会切掉答案：Top1 文档的操作步骤位于第 4041 字附近，真实 omkc  initially 只能回答证据不足。——来源：真实 omkc 冒烟与 `simple-compact.json`。
- [fact] 查询词窗口摘录可解决问题：Top1 摘录窗口 `[3548,4748]` 同时包含 local-only 切换与验证命令，紧凑响应约 10,621 bytes。——来源：`simple-compact.json`、`experiment-summary.json`。
- [fact] 真实 omkc 在简单题上给出 consent check、控制面切换、CLI fallback、status 验证四步，覆盖 4/4 facts，与 CLI baseline 同为正确。——来源：真实 omkc 输出与 Gate A baseline JudgeV3。
- [fact] 真实 omkc 在复杂题 `erb_project_related_0379` 上主动跨域查询并 follow-up，答案补充了停止推进、scale down CP、rollback eligibility、PoNR、restore fallback、artifacts/audit events；CLI baseline 仅 3/16 facts。——来源：真实 omkc 输出与 Gate A baseline JudgeV3。

### 64.3 决策

- [decision] 真实 Harness + Plugin 路线可行，后续以 omkc plugin 实验为主，不再用自定义 ReAct probe 替代。
- [decision] `query` 默认返回前 6 个 hit 的查询词窗口摘录；`raw=true` 仅用于诊断，不进入正常答题上下文。
- [decision] 复杂题的单次定性改善不直接写成 benchmark 增益；下一步必须做同题、同 JudgeV3 配对评测。
- [decision] 当前会话先 `/reload` 加载插件，再保存完整 tool call/raw return/final answer trace。

### 64.4 纠正

- [correction] 把“真实 Harness + Plugin 实验”误解为在 `qaq-agent` 内再写一个 ReAct runner。
  - 新证据：用户明确要求安装到 omkc，由真实 Harness 调用 `query`。
  - 新结论：自定义 probe 已停止；唯一有效路径是 omkc 插件工具调用。
  - 影响范围：`bench-results/plugin-query-probe/` 仅保留为实现归档，不参与结论。
- [correction] 把工具返回过大/截断视为模型能力问题。
  - 新证据：原始 k=1 返回 38 hits/213KB；800 字头部截断切掉答案，查询词窗口摘录后模型立即答对。
  - 新结论：工具结果 shaping 是当前一等集成问题，不能归因于模型不会用工具。

### 64.5 未决问题

- [open] 复杂题上真实 omkc 的定性更完整是否能转化为稳定 JudgeV3 增益。——状态：captured；优先级：P1；下一次验证：4–6 道复杂题同题配对复评。
- [open] 当前会话加载插件后的完整 tool trace 尚未保存。——状态：captured；优先级：P1；下一次验证：`/reload` 后直接调用 `query` 并归档。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 64.6 下一步与依赖

- 用户在当前会话执行 `/reload`。
- 用 `query` 直接复现简单题与复杂题，保存 tool call、raw/compact return 与 final answer。
- 建立 CLI baseline vs omkc plugin 的配对 benchmark，固定 compact/raw 策略后再比较质量。

### 64.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 安装 omkc 插件 | `omkc-plugins/qaq-query/`、`~/.omkc/plugins/managed/qaq-query/` | 真实 Harness 可发现 `query` |
| 2026-12-05 | 原始返回诊断 | `simple-raw.json`、`simple-compact.json` | 发现候选池膨胀与截断问题 |
| 2026-12-05 | 简单题真实调用 | 新 omkc 进程回答 | 与 CLI baseline 同为正确 |
| 2026-12-05 | 复杂题真实调用 | 新 omkc 进程跨域查询与综合 | 定性更完整，待正式复评 |
| 2026-12-05 | 实验总结 | `omkc-plugin-query实验-2026-12-05.md`、`experiment-summary.json` | 固化结论与下一步 |

## 65. pi-agent-core 干净 Harness 配对 Benchmark（2026-12-05 更新）

> generated_at：2026-12-05T10:20:17Z  
> 触发：用户建议拉取干净 Harness 避免 omkc 插件干扰；选择 pi-agent-core，完成 6 题 × Mode A/B 配对实验。

### 65.1 当前状态

- pi-agent-core 1.8.0 已本地安装，runner 仅注册一个 `query` 工具。
- 6 题 × Mode A/B 的 CLI baseline 与 pi 臂均 12/12 完成，0 error、0 length、0 空答案。
- JudgeV3 配对评分完成。
- 结论：**不能直接定性为自定义 Harness 有问题；pi 提升覆盖，但精度、仲裁与成本恶化。**

### 65.2 本轮新增事实

- [fact] 模型参数固定为 `step-5-preview + effort=max + context=1M + max output=128K + temperature=0 + SSE`；pi 请求 trace 已记录。——来源：`pi-query-bench/run-manifest.json`、`requests/`。
- [fact] baseline fact coverage 41.68%，pi 49.68%（+8.0pp）；复杂题 12.52%→24.52%。——来源：`comparison.json`。
- [fact] baseline judge correct 16.67%，pi 20.00%，但 pi arbitration 从 0/12 增至 7/12，自动正确率分母不同，不能直接宣称质量提升。——来源：`scoring/*.judge.jsonl`、`comparison.json`。
- [fact] pi crosstalk citations 1→0，但平均证据 6→24.08、tokens 12,647→107,166（约 8.47 倍）、latency 55.2s→59.9s。——来源：`comparison.json`。
- [fact] 简单题两侧 fact 均 100%，pi Mode A 因错误声称证据缺段落而判错；冲突题两侧 fact 均 100%，但都未按 A3 处理未消解冲突。——来源：JudgeV3 summary。
- [fact] pi 每题平均 6 次 query、4 turns，query 预算全部打满。——来源：`pi-modeA/B.jsonl`。

### 65.3 决策

- [decision] 不把本轮结果解释为“pi Harness 全面优于自定义 Harness”。
- [decision] 当前 pi 配置属于覆盖优先、精度失控；需要 strict 臂或共享 prompt/证据预算后才能隔离 Harness runtime。
- [decision] 保留本轮为负结果/权衡证据，不进入生产或默认链路。
- [decision] 最终回归 r2 仍待用户单独确认。

### 65.4 纠正

- [correction] 旧假设：换成干净 Harness 后可以直接证明自定义 Harness 有问题。
  - 新证据：pi fact coverage 提升，但 arbitration 0→7/12、token 约 8.5 倍，judge correct 无稳定提升。
  - 新结论：Harness 改变行为，但当前差异同时包含 prompt、工具预算、证据量和输出纪律，不能单独归因于 Harness。
  - 影响范围：后续必须增加 strict 臂或共享 prompt/预算对照。
- [correction] 旧期待：更多 query 和证据会带来更完整、更正确的答案。
  - 新证据：复杂题 fact 翻倍但仍全部判错；额外断言与不可核验断言显著增加。
  - 新结论：覆盖提升不等于答案正确，精度与动作语义必须单独度量。

### 65.5 未决问题

- [open] pi strict 臂（最多 3 query、禁止额外背景/安全/审计补充）能否在保留覆盖的同时降低 arbitration。——状态：captured；优先级：P1；下一次验证：同 12 行复跑。
- [open] 共享 system prompt 与证据预算后，Harness runtime 是否仍产生稳定差异。——状态：captured；优先级：P1；下一次验证：2×2 对照。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 65.6 下一步与依赖

- 先向用户汇报本轮负结果/权衡结论。
- 若用户认可，再运行 pi strict 臂；不直接扩大样本或进入生产。
- 最终回归 r2 继续等待用户确认。

### 65.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 拉取 pi 并安装运行库 | `bench-harness/pi/`、`bench-harness/pi-query-bench/` | 干净 Harness 环境就绪 |
| 2026-12-05 | 6 题 baseline | `baseline-modeA/B.jsonl` | 12/12，0 失败 |
| 2026-12-05 | 6 题 pi 臂 | `pi-modeA/B.jsonl`、`requests/` | 12/12，0 失败，trace 完整 |
| 2026-12-05 | JudgeV3 配对评分 | `comparison.json`、`COMPARISON.md`、`PAIRED-ANSWERS.md` | 覆盖提升但精度/仲裁/成本恶化 |
| 2026-12-05 | 实验总结 | `pi-harness对照benchmark-2026-12-05.md` | 不能直接定性为 Harness 问题 |

## 66. pi 答案人工核验与工具 trace 审计（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户要求直接人工核验 pi 答案，并怀疑 pi 因额外工具而自行写脚本/翻知识库。

### 66.1 当前状态

- 三组独立 critic 完成 12 个 pi 答案的人工评分，不直接沿用 JudgeV3。
- 工具 trace 审计完成：108 个 tool event 全部为 `query`，没有 `bash/write/edit` 等额外工具。
- 人工评分总体平均 8.00/10；10 pass、2 partial、0 fail。
- 结论仍不支持“自定义 Harness 有 bug”；主要问题在检索覆盖、阈值/键名、输出精度与 A3 语义。

### 66.2 本轮新增事实

- [fact] pi runner 只注册 `query`；108 个工具事件全为 query，其中 36 个为预算耗尽后的 blocker 事件。——来源：`requests/*.json` tool trace。
- [fact] Mode A 人工平均 8.67/10，Mode B 7.33/10；`0379` Mode A 10/10，`0365` Mode A 6/10，`0353` Mode B 6/10。——来源：`manual-review.json`。
- [fact] 主要缺陷包括：0365 缺数值 SLO/SEV abort 并发明 env var；0367 缺量化升级条件与 Enterprise cadence；0353 Mode B 缺 min-sample 且 dedupe key 缺字段；basic Mode B 发明“10 秒”审计要求；冲突题 A3 语义不稳定。——来源：人工核验报告。
- [fact] 多题把检索缺口表述为“证据缺口”，但缺失材料实际在 corpus 或同文档其他块中。——来源：critic 对 corpus 的逐条核对。
- [fact] Mode A 冲突题决定性 Google Drive 来源在 context 中，但未进入 recorded evidence_refs/citations，导致机器可核验性下降。——来源：request trace 与 row/citation 对比。

### 66.3 决策

- [decision] 当前不能把 pi 结果归因于额外工具；若要测试工具溢出，必须显式增加 bash/write 工具臂。
- [decision] 人工评分作为独立质量视图保留；严格 JudgeV3 继续作为另一轴，不合并成单一分数。
- [decision] 后续优化优先级：检索覆盖 → stop policy/预算 → 额外断言抑制 → A3 冲突语义 → 引用记账。
- [decision] 最终回归 r2 仍待用户确认。

### 66.4 纠正

- [correction] 用户怀疑 pi 因额外工具自行写脚本翻知识库。
  - 新证据：108 个 tool event 全为 query，无 bash/write/edit。
  - 新结论：当前实验没有工具溢出；该假设在本配置下不成立。
  - 影响范围：不能把覆盖提升或额外断言归因于额外工具。
- [correction] 旧结论：pi 覆盖提升说明 Harness 更强。
  - 新证据：人工核验发现阈值错误、无依据数字、A3 缺失与引用记账问题；JudgeV3 arbitration 7/12。
  - 新结论：pi 多 query 提高覆盖，但精度与动作语义仍需治理，不能单凭覆盖判断 Harness 优劣。

### 66.5 未决问题

- [open] pi strict 臂能否降低额外断言与 arbitration。——状态：captured；优先级：P1；下一次验证：最多 3 query、禁止未要求补充。
- [open] 显式增加 bash/write 工具后，pi 是否会出现工具溢出或脚本二次检索。——状态：captured；优先级：P2；下一次验证：单独工具溢出臂。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 66.6 下一步与依赖

- 向用户汇报人工评分与工具 trace 审计结论。
- 若继续实验，优先 pi strict 臂，不直接扩大样本。
- 最终回归 r2 继续等待用户确认。

### 66.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 工具 trace 审计 | `requests/` | 108 事件全为 query，无额外工具 |
| 2026-12-05 | 三组独立人工评分 | `manual-review.json` | 总体 8.00/10，10 pass/2 partial |
| 2026-12-05 | 人工核验报告 | `pi-manual-review-2026-12-05.md` | 固化逐题缺陷与结论边界 |

## 67. pi query 预算与 prompt 纪律变体实验（2026-12-05 更新）

> generated_at：2026-12-05T11:18:15Z  
> 触发：用户提出钳制 query 预算或加强 prompt 纪律，进行 3 题小实验。

### 67.1 当前状态

- 3 题 × Mode A/B 的 baseline、pi-current、pi-budget3、pi-strict 四臂均完成，0 error/length/空答案。
- JudgeV3 评分完成。
- 结论：预算主要降本，prompt 主要降冗长；两者都不能单独解决仲裁、检索覆盖与 A3 语义。

### 67.2 本轮新增事实

- [fact] pi-budget3 将 tokens 从 146,768 降到 30,270（约 -79%），fact coverage 76.04%→79.17%，但 arbitration 仍 4/6、judge correct 0/2、crosstalk 0→2。——来源：`variant-comparison.json`。
- [fact] pi-strict 将 tokens 降到 33,907、latency 降到 27.4s、arbitration 4/6→3/6、auto judge correct 2/3；但 fact coverage 降至 59.38%，冲突题两侧均 8/8→4/8。——来源：同上。
- [fact] strict 冲突题只引用旧 PR，漏掉 post-merge auto-enable/private opt-out 关键事实，说明一刀切“禁止补充”会破坏 A3 双面语义。——来源：strict 答案与 JudgeV3 summary。
- [fact] baseline 在该 3 题子集 fact 71.88%、judge 2/5、arbitration 1/6、tokens 11,193；pi-current fact 76.04%、judge 1/2、arbitration 4/6、tokens 146,768。——来源：`variant-comparison.json`。

### 67.3 决策

- [decision] query 预算上限 3 可作为成本护栏，但不能视为精度修复。
- [decision] prompt 纪律应禁止“无证据额外断言”，但不能禁止问题必需的冲突双面、artifacts/audit 或确认动作。
- [decision] 下一版 prompt 采用“预算 3 + 严格证据断言 + 显式 A3 双面/确认”组合，不继续简单加严或加预算。
- [decision] 本轮仍为小样本诊断，不进入生产或默认链路。

### 67.4 纠正

- [correction] 旧假设：压缩 query 预算或加严 prompt 可以直接解决 pi 的仲裁/正确率问题。
  - 新证据：budget3 仲裁不降；strict 降低冗长但冲突事实减半。
  - 新结论：预算、prompt、检索覆盖和动作语义是不同控制面，不能互相替代。
  - 影响范围：后续优化必须分轴测量，不能只看 fact coverage 或 token。

### 67.5 未决问题

- [open] “预算 3 + 严格证据断言 + 显式 A3 双面/确认”组合能否同时降低仲裁并保留冲突事实。——状态：captured；优先级：P1；下一次验证：同 3 题复跑组合臂。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 67.6 下一步与依赖

- 向用户汇报四臂结果与“预算/纪律不能互相替代”的结论。
- 若用户认可，再跑组合臂；不直接扩大样本。
- 最终回归 r2 继续等待用户确认。

### 67.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 四臂变体运行 | `pi-query-bench-variants/` | 24 行，0 失败 |
| 2026-12-05 | JudgeV3 四臂评分 | `variant-comparison.json`、`VARIANT-COMPARISON.md` | 预算降本但不降仲裁；strict 损失冲突事实 |
| 2026-12-05 | 变体总结 | `pi-query-budget-prompt-variants-2026-12-05.md` | 固化分轴结论 |

## 68. pi combo 策略：预算 3 + 严格证据 + A3 双面（2026-12-05 更新）

> generated_at：2026-12-05T11:34:53Z  
> 触发：用户要求运行组合策略，验证预算与纪律组合是否能同时降低仲裁并保留冲突事实。

### 68.1 当前状态

- combo 臂 6/6 完成，0 error/length/空答案。
- JudgeV3：fact 63.54%、judge 3/4、arbitration 2/6、crosstalk 0、tokens 75,269、latency 32.5s。
- 独立人工评分：Mode A 28/30，Mode B 20/30，总体 48/60。
- 结论：combo 是当前最均衡的 pi 策略，但冲突题 Mode B 仍因多域检索覆盖失败。

### 68.2 本轮新增事实

- [fact] combo 在五臂中自动可判正确率最高（3/4）、arbitration 最少（2/6）、crosstalk 为 0；fact coverage 63.54%，低于 current 76.04% 与 budget3 79.17%。——来源：`variant-comparison-v2.json`。
- [fact] combo Mode A 冲突题 8/8 facts、JudgeV3 correct=1，双方实质、source_ref、未消解状态与版本确认齐全，人工 10/10。——来源：combo Mode A 答案与评分。
- [fact] combo Mode B 冲突题仅 2/8 facts、人工 2/10；3 次 query 全部固定 `project_id=github`，google_drive 0 hit，第 4 次被预算拦截。——来源：combo Mode B request trace 与 evidence sidecar。
- [fact] combo `0379` 人工 Mode A 9/10、Mode B 8/10；操作安全与引用保真较好，但 artifacts 文件名与 audit 字段仍不完整。——来源：独立 critic。
- [fact] combo 简单题两行均 4/4 facts、JudgeV3 correct=1，未再出现“10 秒审计要求”。——来源：combo 评分。

### 68.3 决策

- [decision] combo 作为当前 pi 候选策略保留：预算 3、严格证据断言、显式 A3 双面/确认。
- [decision] 不再继续加严 prompt；下一优化点是冲突题多域检索覆盖。
- [decision] 冲突题需要每个允许域至少一次 query，或按域数放宽预算；不能把 3 次预算硬套到多域冲突场景。
- [decision] combo 仍是小样本诊断，不进入生产或默认链路。

### 68.4 纠正

- [correction] 旧假设：combo prompt 可以修复 strict 的冲突回归。
  - 新证据：Mode A 修复，Mode B 因 google_drive 未检索而失败。
  - 新结论：prompt 能规范已有证据的双面呈现，但不能创造缺失证据；多域检索覆盖是前置条件。
  - 影响范围：后续 A3 优化必须同时改检索策略与输出规则。
- [correction] 旧期待：combo 会全面优于 current/budget3。
  - 新证据：combo judge/arbitration/crosstalk 更好，但 fact coverage 更低、token 更高。
  - 新结论：combo 是精度/动作语义优先的权衡，不是覆盖优先的最优解。

### 68.5 未决问题

- [open] 冲突题多域检索策略（每域至少一次或按域数放宽预算）能否修复 Mode B 的 2/8 回归。——状态：captured；优先级：P1；下一次验证：同 3 题复跑多域 combo。
- [open] `0379` 的 artifacts/audit 完整性是否需要单独的 evidence pack 工具。——状态：captured；优先级：P2。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 68.6 下一步与依赖

- 向用户汇报 combo 五臂结果与人工评分。
- 若用户认可，下一步只改冲突题多域检索，不继续堆 prompt。
- 最终回归 r2 继续等待用户确认。

### 68.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | combo 运行 | `pi-combo-modeA/B.jsonl` | 6/6，0 失败 |
| 2026-12-05 | combo 评分 | `variant-comparison-v2.json`、`VARIANT-COMPARISON-V2.md` | judge 3/4、arbitration 2/6、crosstalk 0 |
| 2026-12-05 | combo 人工复核 | 独立 critic 48/60 | Mode A 冲突修复，Mode B 检索失败 |
| 2026-12-05 | combo 总结 | `pi-combo-strategy-2026-12-05.md` | 固化策略边界与下一步 |

## 69. pi 多域检索：冲突题修复与 artifacts 缺口（2026-12-05 更新）

> generated_at：2026-12-05T12:23:52Z  
> 触发：用户要求保存 combo 发现并增加多域检索，验证生成侧缺口是否来自检索覆盖。

### 69.1 当前状态

- 多域 fan-out 已实现：Mode B 的 query 留空时，对每个 allowed_project_id 各检索一次并合并去重。
- 修复单域 question 退化为全域检索的 bug 后，多域臂重跑并重评分。
- 冲突题 Mode B 从 2/10 修复到 10/10；复杂题 `0379` 的 artifacts/audit 缺口仍存在。
- 人工总体 53/60，6/6 pass。

### 69.2 本轮新增事实

- [fact] 多域臂 fact 73.96%、judge 3/4、arbitration 2/6、crosstalk 0、tokens 66,888、latency 37.7s；相比单域 combo fact 63.54%→73.96%，tokens 75.3k→66.9k。——来源：`variant-comparison-v3.json`。
- [fact] Mode B 冲突题每次 query 同时检索 github/google_drive，决定性 post-merge 文档进入 evidence；JudgeV3 8/8、correct=1、无 arbitration，人工 10/10。——来源：request trace、scoring-scope-fix、人工复核。
- [fact] 修复前 Mode B 冲突题 3 次 query 全锁 github、google_drive 0 hit，人工 2/10；多域检索是决定性修复。——来源：`pi-combo-strategy-2026-12-05.md` 与本轮 trace。
- [fact] `0379` 仍仅 Mode A 5/16、Mode B 4/16 facts；artifact 文件名与 upgrade trace 在两种模式 evidence 中均未出现，需定向检索而非继续加域。——来源：scoring-scope-fix 与人工复核。
- [fact] 单域 scope bug 已修复：basic_0031 在多域策略下显式过滤 confluence，不再出现外域 evidence_refs。——来源：修复后 request trace。
- [fact] Mode A 仍无 hit-side scope 过滤，evidence_refs 可含外域文档；crosstalk=0 只统计最终 citations，存在指标盲区。——来源：人工复核。

### 69.3 决策

- [decision] 多域 fan-out 作为冲突/A3 场景的推荐检索策略保留。
- [decision] 不再把冲突题失败归因于 prompt；决定性证据未检索是主因。
- [decision] `0379` 的下一步改为定向检索 Auditing/supportability section 或增加 evidence pack，不继续简单加域。
- [decision] Mode A 需要补 hit-side scope 过滤，避免上下文污染。
- [decision] 多域臂仍为小样本诊断，不进入生产或默认链路。

### 69.4 纠正

- [correction] 旧假设：combo 的 Mode B 冲突失败是 prompt 不够严格。
  - 新证据：同一 combo prompt 在多域检索下得到 8/8、correct=1、人工 10/10。
  - 新结论：主因是 google_drive 证据未进入上下文，不是 prompt 纪律。
  - 影响范围：A3 优化必须先保证多域证据覆盖，再谈输出规则。
- [correction] 旧期待：多域检索可以普遍提升复杂题质量。
  - 新证据：冲突题显著修复，但 `0379` 的 artifact/audit 精确名称仍未被检索。
  - 新结论：多域解决“域覆盖”，不解决“域内深度/章节覆盖”。
- [correction] 多域工具最初在单域 question 上退化为全域检索。
  - 新证据：basic_0031 evidence_refs 出现 gmail/slack/jira 等外域文档。
  - 新结论：已修复为单域显式过滤，并重跑多域臂；旧结果保留为 `variant-comparison-v3-prescopefix.json`。

### 69.5 未决问题

- [open] Mode A 的 hit-side scope 过滤与 crosstalk 指标如何实现。——状态：captured；优先级：P1；下一次验证：过滤外域 hits 并按 evidence/citation 双口径统计。
- [open] `0379` 的 Auditing/supportability section 定向检索或 evidence pack 能否补齐 artifacts/audit。——状态：captured；优先级：P1；下一次验证：同题定向 query。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 69.6 下一步与依赖

- 向用户汇报多域实验结果：冲突题已修复，复杂 artifacts 缺口仍需定向检索。
- 若用户认可，下一步做 Mode A scope 过滤 + `0379` 定向 evidence pack。
- 最终回归 r2 继续等待用户确认。

### 69.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 多域 fan-out 实现 | `query-tool.mjs`、`run-bench.mjs` | Mode B 可一次覆盖所有允许域 |
| 2026-12-05 | 多域臂首跑 | `pi-combo-multidomain-modeA/B.jsonl` | 冲突 B 修复，但发现单域 scope bug |
| 2026-12-05 | scope 修复并重跑 | `scoring-scope-fix/`、`variant-comparison-v3.json` | 单域过滤修复，冲突 B 保持 10/10 |
| 2026-12-05 | 人工复核 | 独立 critic 53/60 | 6/6 pass，冲突 B 决定性改善 |
| 2026-12-05 | 多域总结 | `pi-multidomain-retrieval-2026-12-05.md` | 固化域覆盖与域内深度边界 |

## 70. pi 多域阶段收口索引（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户要求写索引类 handoff，准备压缩上下文并读回状态。

### 70.1 当前状态

- 新增 canonical handoff：`HANDOFF-QAQ-pi多域检索收口-2026-12-05.md`。
- 旧 `HANDOFF-QAQ-有限抽样重跑-2026-12-05.md` 已标注归档并指向新入口。
- 当前无活跃 benchmark；qaqd 8096/8098 与模型服务仍在运行。
- 下一阶段为 Mode A hit-side scope 过滤与 `0379` 定向 evidence pack；最终回归 r2 仍待确认。

### 70.2 决策

- [decision] 新 handoff 作为压缩后第一入口，覆盖 pi 多域实验、结论边界、复现命令与下一步。
- [decision] 历史 handoff 不删除，只标记归档，保留审计链。

### 70.3 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 新 canonical handoff | `HANDOFF-QAQ-pi多域检索收口-2026-12-05.md` | 压缩后读回入口 |
| 2026-12-05 | 旧入口归档 | `HANDOFF-QAQ-有限抽样重跑-2026-12-05.md` | 避免读回旧阶段状态 |

## 71. pi Mode A hit-side scope 过滤（2026-12-05 更新）

> generated_at：2026-12-05T13:13:47Z  
> 触发：用户要求推进下一测试步；在 pi combo 多域臂上增加 hit-side scope 过滤与 evidence/citation 双口径统计。

### 71.1 当前状态

- `pi-combo-multidomain-scope` 同 3 题 × Mode A/B 已跑完，6/6 无运行错误、无空答案。
- JudgeV3 v4 已完成：fact 71.88%、judge 2/5、content 2/5、arbitration 1/6、citation crosstalk 0、evidence crosstalk 0、tokens 71,541、latency 36.4s。
- 独立 critic 复审仍在运行；最终人工评分待回函。

### 71.2 本轮新增事实

- [fact] scope 过滤在 `query-tool.mjs` 中发生在 compact/raw 返回模型前；global 通过 scope/project_id/source_ref 三种信号保留。——来源：`query-tool.mjs`、`query-tool.test.mjs`。
- [fact] 旧臂 Mode A evidence crosstalk=3（gmail 1、linear 2），citation crosstalk=0；新臂两者均为 0。Mode A 冲突题实际过滤 23 条外域 hit。——来源：`variant-comparison-v4.json`、新旧 request trace。
- [fact] 新臂 evidence refs 均值 16.0→31.5，tokens 66,888→71,541（+7.0%），latency 37.7s→36.4s（-3.3%）；fact 73.96%→71.88%，judge/content correct 3/4→2/5，arbitration 2/6→1/6。——来源：`VARIANT-COMPARISON-V4.md`。
- [fact] 冲突题 A/B 新臂均 7/8 facts；唯一失败项是 rubric 要求“旧 PR 必须标为 outdated”。新答案按 A3 契约保留“冲突未消解并请求确认”，未擅自判定 supersede。——来源：`scoring-scope-filter/*.judge.jsonl` 与新答案。
- [fact] `0379` 新臂 Mode A 4/16、Mode B 5/16；`plan.json`、`precheck-report.json`、`backup-report.json`、`upgrade-report.json`、`rollback-report.json` 等精确名称仍未出现，support bundle / upgrade trace / 完整 audit event-field 仍缺。——来源：新 request trace 与 JudgeV3。
- [fact] `query-tool.test.mjs` 3/3 通过；`node --check` 与 `python -m py_compile` 均通过。——来源：本轮命令输出。

### 71.3 决策

- [decision] hit-side scope 过滤保留为候选机制：它消除证据污染并降低 arbitration，但尚不能替代 v3 成为全面更优臂。
- [decision] 后续优化先做 `0379` 的 Auditing/supportability 定向检索/evidence pack，不继续加严 prompt。
- [decision] 本实验仍是 3 题诊断，不进入生产默认链路，也不替代最终回归 r2。

### 71.4 纠正

- [correction] 旧结论：citation crosstalk=0 足以说明 scope 卫生。
  - 新证据：旧臂 citation crosstalk=0，但 evidence crosstalk=3；Mode A 上下文实际含 gmail/linear 外域文档。
  - 新结论：必须同时统计 evidence 外域率与 citation crosstalk；前者检查上下文污染，后者检查最终引用泄漏。
  - 影响范围：后续 pi 与生产 benchmark 均采用双口径。
- [correction] 旧期待：scope 过滤会提升 answer fact/judge。
  - 新证据：污染与 arbitration 下降，但 fact/judge 小幅回退，证据规模与 token 上升。
  - 新结论：scope 过滤是卫生/风险护栏，不是精度增益；是否合并需结合人工评分与后续 evidence pack。

### 71.5 未决问题

- [open] 独立 critic 对新臂 6 行答案的人工评分与 P0/P1/P2 findings。——状态：exploring；优先级：P1；下一次验证：读取 critic 回函。
- [open] `0379` 定向 section/evidence pack 能否补齐精确 artifacts/audit 名称。——状态：captured；优先级：P1；下一次验证：同题定向 query 或 fetch_section 工具。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 71.6 下一步与依赖

- 汇总 critic 回函，更新本阶段总结与 canonical handoff。
- 若用户确认，再进入 `0379` evidence pack 实验。
- 最终回归 r2 继续等待用户单独确认。

### 71.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | scope 过滤实现与单测 | `query-tool.mjs`、`query-tool.test.mjs` | 外域 hits 不进入模型上下文 |
| 2026-12-05 | 双口径统计实现 | `run-bench.mjs`、`score_variants.py`、`score_combo.py` | evidence/citation crosstalk 分列 |
| 2026-12-05 | 新臂运行 | `pi-combo-multidomain-scope-modeA/B.jsonl` | 6/6，0 error |
| 2026-12-05 | JudgeV3 v4 | `variant-comparison-v4.json`、`VARIANT-COMPARISON-V4.md`、`scoring-scope-filter/` | 污染 3→0，arbitration 2→1，精度小幅回退 |
| 2026-12-05 | 阶段分析 | `pi-scope-filter-2026-12-05.md` | 固化卫生护栏与域内深度边界 |

### 71.8 独立 critic 复审与修复（2026-12-05 追加）

- [fact] critic 判定 scope 隔离路径无 P0：过滤先于 compact/raw 序列化，新臂 6/6 行零外域 evidence、零外域 citation。——来源：`agent-100` 回函。
- [fact] critic 人工评分：A/B `0379` 6.5/7.5，A/B `0031` 9.0/9.5，A/B `0429` 6.5/7.0，总体 **46/60**；主要扣分为 `0379` 缺 `pg_stat_activity`/`pg_terminate_backend`，以及冲突题未按 rubric 把旧 PR 标为 outdated。——来源：critic 回函。
- [fact] P1-1 空 allowlist fail-open 属实，已修复：`createQueryTool` 与 `callQuery` 在空 allowlist 时直接抛错，且后端调用前失败。——来源：`query-tool.mjs`、`query-tool.test.mjs`。
- [fact] P1-2 域内 gold 证据丢失属实。将 `scope_filter`、`raw_response_bytes`、`allowed_project_ids` 移出模型可见 payload 后，v2 Mode B `0379` 重新出现 `pg_stat_activity`/`pg_terminate_backend`；Mode A 仍未出现精确命令。——来源：`requests/pi-combo-multidomain-scope-v2/`。
- [correction] critic 的 P1-3“旧臂比新臂晚 10 分钟”不成立。
  - 新证据：新臂 manifest 为 `2026-12-05T13:06:13Z`，旧臂为 `2026-12-05T12:16:36Z`；旧臂早于新臂。两边 `db_entries_sha256` 均为 `1ba3ba0f…1011d27`，questions hash 相同。
  - 新结论：两臂时间顺序与语料快照一致；judge 小幅波动仍受 n=3 与同模型自评噪声影响，但不能归因于“旧臂更晚跑”。
  - 影响范围：保留 v4 对照，不因该条错误 finding 重跑旧臂。
- [fact] P2 统计问题已修：fan-out `returned_hits` 改为合并后模型可见数，global 按合并后唯一 hit 计数；raw fan-out 保留 folded/pool_size/correlation_ids；新增 `unretrieved_refs` 计数；真实后端验证单域空 project 过滤 28 条、raw 空 project 过滤 23 条。——来源：本轮单测 5/5、真实后端脚本。
- [decision] v2 作为修复后的候选臂保留；在 JudgeV3 v5 返回前不更新 canonical 指标。
- [decision] `0379` 的剩余缺口改为“Mode A 精确命令未进入上下文”，下一步做定向 evidence pack / raw 摘录策略，不继续改 scope 过滤。
- [open] global 保留仍只有合成单测，本库无 global 文档，需后续种子集成验证。——状态：captured；优先级：P2。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 71.9 scope v2 复跑与 JudgeV3 v5（2026-12-05 追加）

- [fact] 修复后 v2 臂 `pi-combo-multidomain-scope-v2` 同 3 题 × Mode A/B 完成，6/6 无运行错误；evidence/citation crosstalk 均为 0，`unretrieved_refs` 均为 0。——来源：v2 rows 与 request trace。
- [fact] v2 Mode B `0379` 恢复 `pg_stat_activity` / `pg_terminate_backend`；Mode A 仍缺，原因是 Jira 文档 7,482 字符只返回 `[0,1200)` 的单窗口摘录，精确命令位于后段。——来源：v2 A/B request trace。
- [fact] JudgeV3 v5：v2 fact 78.13%、judge/content correct 4/4、arbitration 2/6、citation/evidence crosstalk 0、tokens 52,944、latency 34.2s；相比 v3 fact 73.96%→78.13%，tokens -20.8%，evidence crosstalk 3→0。——来源：`variant-comparison-v5.json`、`VARIANT-COMPARISON-V5.md`。
- [fact] v2 冲突题 A/B 均 8/8、correct=1；简单题均 4/4、correct=1；`0379` A/B 为 5/16、6/16，仍各 1 条 arbitration。——来源：v5 逐题表。
- [decision] v2 成为当前最佳 pi 候选臂；是否合并进推荐策略等待 v2 critic 复审。
- [decision] 下一实验改为 `0379` 多窗口摘录或 Auditing/supportability evidence pack，不继续改 scope 过滤或加严 prompt。
- [open] v2 critic 复审进行中。——状态：exploring；优先级：P1；下一次验证：读取 `agent-100` 第二轮回函。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | critic 修复 | `query-tool.mjs`、`run-bench.mjs`、`score_combo.py` | fail-closed、payload 净化、统计修正 |
| 2026-12-05 | 真实后端集成验证 | 单域空 project / raw 空 project | 过滤 28/23 条外域 hit |
| 2026-12-05 | v2 运行 | `pi-combo-multidomain-scope-v2-modeA/B.jsonl` | 6/6，0 error |
| 2026-12-05 | JudgeV3 v5 | `variant-comparison-v5.json`、`VARIANT-COMPARISON-V5.md` | 当前最佳候选 pi 臂 |
| 2026-12-05 | v2 critic 复审 | `agent-100` 第二轮 | 有条件可合入 |

### 71.10 v2 critic 收口（2026-12-05 追加）

- [fact] v2 critic 判定“比 v1 更可合入”，无 P0；P1-1 fail-open 已彻底修复，P2-5/P2-6 已修复。——来源：`agent-100` 第二轮。
- [fact] v2 人工评分：A/B `0379` 6.5/8.0，A/B `0031` 9.0/9.5，A/B `0429` 8.0/8.5，总体 **49.5/60**。——来源：critic 回函。
- [fact] Mode A `0379` 出现 v1→v2 回归：丢失 `upgrade-plan.json` 与 5 个 audit event 名；payload 净化改变取数后，唯一承载 canonical 命名的域内文档未进入 evidence。Mode B 仍保留。——来源：v1/v2 A-0379 rows 与 source refs。
- [fact] Mode A `0379` 仍缺 `pg_stat_activity` / `pg_terminate_backend`；Mode B 已恢复。——来源：v2 request trace。
- [fact] judge/content 4/4 的分母是 4，两条 `0379` 仍在 arbitration；不能表述为“v2 正确率 100%”。——来源：`scoring-scope-v2/*.judge.md`。
- [correction] critic 撤回“旧臂更晚跑、对照不可比”的结论。
  - 新证据：三臂 `db_entries_sha256`、questions hash、judge pin 完全一致；旧臂是刻意用 pre-scope 代码重跑的基线。
  - 新结论：各臂可比；残留风险仅是在线检索服务内部状态未被 hash 覆盖。
- [decision] v2 作为当前最佳候选臂保留，但附条件：Mode A `0379` artifact 命名回归与 DB 命令缺口必须记录，并在下一实验修复。
- [decision] 下一实验做 `0379` 多窗口摘录或 Auditing/supportability evidence pack，不继续改 scope 过滤或加严 prompt。
- [open] 遗留 P2：`domain_queries[].raw_response_bytes` 仍模型可见；`answer_refs` 只认反引号；`unretrieved_refs` 仅 v2 有真值；空 `project_domain` 会中断整轮；global 仍缺真实集成种子。——状态：captured；优先级：P2。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

## 72. pi 0379 深度证据包：证据覆盖修复与生成侧边界（2026-12-05 更新）

> generated_at：2026-12-05T13:53:14Z  
> 触发：用户要求直接修复 v2 Mode A `0379` 的 DB 命令缺口与 artifact 命名回归。

### 72.1 当前状态

- 深度证据包 v3 已跑完同 3 题 × Mode A/B，6/6 无运行错误。
- JudgeV3 v6 已完成：fact 75.00%、自动可判 3/3、arbitration 3/6、citation/evidence crosstalk 0/0、tokens 57,043、latency 42.1s。
- 证据层缺口已修复，但两条 `0379` 仍未脱离 arbitration；critic 复审进行中。

### 72.2 本轮新增事实

- [fact] v2 Mode A `0379` 的 Jira 文档 7,482 字符只返回 `[0,1200)`，精确 DB 命令位于后段；broad query 中 artifact 文档排第 18，未进 top-6。——来源：v2 trace 与诊断查询。
- [fact] 新增 `deepEvidenceIntent` / `selectDeepHits` / 命令信号第二窗口：复杂操作+审计题保留 top-6，最多补 2 条 section hit 与 2 条命令 hit，并追加命令所在摘录窗口。——来源：`query-tool.mjs`。
- [fact] v3 Mode A/B `0379` 均覆盖 `pg_stat_activity`、`pg_terminate_backend`、`upgrade-plan.json`、5 个 audit event 与 plan/execution ID；Mode A artifact 命名回归已修复。——来源：v3 答案与 trace。
- [fact] v3 6/6 行外域 evidence/citation 均为 0，`unretrieved_refs` 均为 0；简单题与冲突题不会被深度策略扩量。——来源：v3 rows 与真实后端诊断。
- [fact] v6 中 Mode A `0379` 5/16→6/16 但仍 arbitration；Mode B `0379` 6/16→4/16 仍 arbitration；Mode A 冲突题 8/8 correct=1→7/8 arbitration。——来源：`VARIANT-COMPARISON-V6.md`。
- [fact] JudgeV3 剩余缺口主要是答案综合完整性：停止 data-plane 变更、support bundle 含 upgrade trace、scale down control-plane、精确 report 文件名/字段、restore 事件与恢复顺序；同时存在额外断言无法核验。——来源：`scoring-scope-v3-deep/*.judge.jsonl`。

### 72.3 决策

- [decision] v3 保留为“证据覆盖诊断臂”，不替代 v2 的聚合最佳地位。
- [decision] 检索/上下文构建的主要缺口已修复；下一步进入 prompt/答案综合纪律调优，不再继续扩大检索深度。
- [decision] 后续 prompt 调优只针对已进入上下文的证据，目标是完整覆盖、无额外断言、冲突/版本语义清楚。
- [decision] 本实验仍为 3 题诊断，不进入生产默认链路，不替代最终回归 r2。

### 72.4 纠正

- [correction] 旧假设：只要补齐 DB 命令与 artifact 命名，`0379` 就能自动判对。
  - 新证据：v3 证据覆盖修复，但 `0379` 仍 arbitration，且 Mode B fact 回退。
  - 新结论：检索深度是必要条件，不是充分条件；剩余瓶颈已转移到答案综合完整性与额外断言纪律。
  - 影响范围：下一阶段从召回优化切到 prompt/生成侧调优。
- [correction] 旧期待：v3 会全面优于 v2。
  - 新证据：v3 fact 78.13%→75.00%，arbitration 2/6→3/6，tokens +7.7%，latency +23.2%。
  - 新结论：v3 是复杂题证据覆盖的增强臂，不是聚合更优臂。

### 72.5 未决问题

- [open] critic 对 v3 的人工评分与 arbitration 归因。——状态：exploring；优先级：P1；下一次验证：读取 `agent-100` 第三轮回函。
- [open] prompt 调优能否在不增加检索的情况下提升 `0379` fact 并减少 arbitration。——状态：captured；优先级：P1；下一次验证：设计“完整覆盖 + 无额外断言”prompt 变体。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 72.6 下一步与依赖

- 汇总 v3 critic 回函，判定深度证据包是否作为复杂题可选模式保留。
- 设计 prompt 调优实验：保持 v3 检索与 scope 不变，只改答案组织纪律。
- 最终回归 r2 继续等待用户单独确认。

### 72.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 深度证据包实现 | `query-tool.mjs`、`query-tool.test.mjs` | section 提升 + 命令第二窗口 |
| 2026-12-05 | 真实后端验证 | broad query 8 hits | DB 命令与 artifact 命名同时进入上下文 |
| 2026-12-05 | v3 运行 | `pi-combo-multidomain-scope-v3-deep-modeA/B.jsonl` | 6/6，0 error |
| 2026-12-05 | JudgeV3 v6 | `variant-comparison-v6.json`、`VARIANT-COMPARISON-V6.md` | 证据修复但自动判定未稳定改善 |
| 2026-12-05 | 阶段分析 | `pi-deep-evidence-2026-12-05.md` | 固化召回/上下文与生成侧边界 |
| 2026-12-05 | v3 critic 复审 | `agent-100` 第三轮 | 判定 v3 不作为聚合更优臂 |

### 72.8 v3 critic 收口与深度机制泛化（2026-12-05 追加）

- [fact] v3 critic 判定“v3 不比 v2 更可合入”：深度信号过于贴合本基准答案键，Mode B `0379` tokens +136%，arbitration 2→3，4/4 分母缩为 3/3。——来源：`agent-100` 第三轮。
- [fact] critic 证明 A-0429 的 8/8→7/8 与 v3 代码无关：deep 未触发、工具路径等价、语料/题集/judge pin 相同，但查询串、证据集、答案与判定改变。——来源：critic 回函。
- [fact] 3 题微基准存在显著 run-to-run 方差，单次逐行 delta 不足以选臂；后续需至少 3 次重复并先人工仲裁 `0379`/A-0429。——来源：critic 方法论结论。
- [decision] v3 保留为 eval-only 诊断臂，不进入推荐策略。
- [decision] 深度信号泛化为结构推导：section 标题含 artifact/audit/precheck/rollback/restore/evidence 等通用词；命令窗口由 shell/CLI/code-block 模式与查询词覆盖评分选择，不再写死 gold 命令或 GT 标题。
- [decision] 深查询后端候选池扩到 k=50，但模型可见证据采用全局预算：最多 10 条、18,000 字符；fan-out 跨域交错后共享预算。
- [fact] `modelPayload` 进一步隐藏 `domain_queries[].raw_response_bytes`；`answer_refs` 支持反引号、方括号与带 `~block` 的裸 ref；manifest 升级 v2，记录 runner 文件 hash；row 记录 response IDs 与 retrieval correlation IDs。
- [fact] 单测 8/8 通过；真实多域验证返回 10 条、12,053 字符，仍含 DB 命令与 artifact 命名。
- [fact] v4 首轮泛化运行中 Mode A 未稳定拿到 artifact 文档；将深查询候选池扩到 k=50 后，v5 Mode A/B 均拿到 artifact 文档，Mode A 采用 `plan.json`、Mode B 采用 `upgrade-plan.json`。
- [open] JudgeV3 v7 评分进行中；v5 只作功能验证，不据单次结果选臂。
- [open] prompt 调优需在多次重复与人工仲裁后设计，避免把运行噪声当成 prompt 收益。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 72.9 泛化 v5 / JudgeV3 v7 收口（2026-12-05 追加）

- [fact] v5-k50 6/6 无运行错误；Mode A/B `0379` 均拿到 artifact 文档，Mode A 采用 `plan.json`、Mode B 采用 `upgrade-plan.json`；DB 命令均保留。——来源：v5 rows/requests。
- [fact] JudgeV3 v7：v5 fact 77.08%、judge/content 3/4、arbitration 2/6、citation/evidence crosstalk 0/0、unretrieved refs 均值 0.17、evidence refs 35.8、tokens 61,332、latency 38.6s。——来源：`variant-comparison-v7.json`。
- [fact] v5 Mode A `0379` 7/16，为当前最高；Mode B `0379` 5/16；两条仍 arbitration。Mode A 冲突题 7/8 correct=0，Mode B 冲突题 8/8 correct=1。——来源：v7 逐题表。
- [decision] v5 作为泛化深度模式的功能候选保留；v2 仍是聚合最佳候选，但不据单次结果做最终选臂。
- [decision] 下一步先做至少 3 次重复与人工仲裁，再进入 prompt 调优；不再继续调整检索深度。
- [open] 运行方差与人工仲裁协议需在 benchmark 阶段正式化。——状态：captured；优先级：P1。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 深度信号泛化 | `query-tool.mjs` | 去除答案键硬编码 |
| 2026-12-05 | 全局预算与 k=50 | `query-tool.mjs` | 控制多域成本，提升候选覆盖 |
| 2026-12-05 | 运行指纹 | `run-bench.mjs` | manifest v2 + response/correlation IDs |
| 2026-12-05 | v5 功能运行 | `pi-combo-multidomain-scope-v5-k50-modeA/B.jsonl` | 6/6，0 error |
| 2026-12-05 | JudgeV3 v7 | `variant-comparison-v7.json`、`VARIANT-COMPARISON-V7.md` | 泛化候选功能通过，单次不选臂 |

## 73. 阶段决策：服务端/客户端解耦与 pi Benchmark 迁移（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户明确两条独立方向，要求更新阶段文档；多次运行与人工仲裁不再作为当前阻塞。

### 73.1 当前状态

- 决策 A（架构）：QAQ 作为服务端，负责知识存储、索引、召回、治理与证据服务；harness 作为客户端和生成侧，负责人机交互、LLM 调用与答案生成；plugin 是两者之间的工具/契约适配层。
- 决策 B（评测）：后续 benchmark 全面使用 pi harness 作为运行时；自定义 harness 降级为历史基线/对照，不再作为主开发与主测试运行时。
- 两条决策独立：plugin 是产品架构方向，pi 是评测基础设施选择；benchmark 通过 pi 调用 plugin/QAQ 服务，但不反过来证明 plugin 架构本身。

### 73.2 本轮新增事实

- [fact] pi scope v2 在 3 题诊断中 fact 78.13%、自动可判 4/4、双 crosstalk 0；泛化 v5 fact 77.08%、Mode A `0379` 7/16。——来源：`variant-comparison-v5.json`、`variant-comparison-v7.json`。
- [fact] 现有 pi 运行时已能承载 QAQ `query` 工具、多域检索、scope 过滤、深度证据包与 JudgeV3 评分链路。——来源：`qaq-agent/bench-harness/pi-query-bench/`。
- [fact] 3 题微基准存在 run-to-run 方差，单次结果不足以冻结效应量；但不再阻塞架构与评测路线决策。——来源：critic 三轮复审。
- [fact] 自定义 harness 仍保留可运行的历史基线与产物，可作为后续回归对照。——来源：现有 `qaq-agent` bench 结果与 runner。

### 73.3 决策 A：服务端/客户端解耦（架构方向）

- [decision] QAQ 服务端只负责资料存储、索引建立、embedding、召回、治理、权限与证据返回；不承担 LLM 流量转发与中心化答案生成。
- [decision] harness 是客户端与生成侧，负责系统提示词、工具循环、LLM 调用、聊天上下文与最终答案。
- [decision] plugin 是 QAQ 服务端工具契约在 harness 中的适配层，封装 `query` 等工具、参数校验、scope/预算策略与结果 shaping。
- [decision] 该架构支持本地/远端知识库、权限视图、容灾与多 harness 移植；飞书等渠道作为 harness 客户端接入，不改变服务端职责。
- [decision] 停止把自定义 harness 的生成循环作为主产品路线继续重投入。

### 73.4 决策 B：Benchmark 全面迁移到 pi（评测方向）

- [decision] 后续 benchmark 默认运行时统一为 pi harness；现有 `pi-query-bench` 成为主 benchmark 入口。
- [decision] 自定义 harness 仅保留历史基线、对照与回归检查，不再作为主 benchmark 运行时。
- [decision] benchmark 测试对象是“QAQ 服务端 + plugin + pi harness”的组合；pi 负责生成侧，QAQ 负责召回/治理侧。
- [decision] 多次运行与人工仲裁降为后续质量加固项，不作为进入 pi 迁移的前置条件。
- [decision] 最终回归 r2 也应在 pi benchmark 体系中执行，但范围与启动仍需用户确认。

### 73.5 两条决策的关系与边界

- [fact] 决策 B 为决策 A 提供可复现的评测基础设施，但 benchmark 使用 pi 不等于产品只能支持 pi。
- [fact] plugin 架构允许同一 QAQ 服务端接入其他 harness；pi 是当前首选验证与交付运行时。
- [correction] 旧表述“plugin 接入现有 harness 是一次性技术选型”过于笼统。
  - 新结论：应拆成“服务端/客户端解耦 + plugin 契约”与“benchmark 使用 pi”两件事分别推进、分别验收。
- [correction] 旧计划“至少 3 次重复并人工仲裁后才能进入 prompt 调优”不再作为阻塞。
  - 新结论：先迁移 benchmark 与架构文档，重复/仲裁作为后续增强保留。

### 73.6 未决问题

- [open] plugin 的正式打包、安装与版本契约尚未完成。——状态：decided；优先级：P1；下一次验证：抽出可复用 plugin 包与安装说明。
- [open] pi benchmark 的 205 题全量入口、复现实验与评分报告模板尚未迁移完成。——状态：decided；优先级：P1；下一次验证：把现有题集/模式/JudgeV3 接入 pi 主入口。
- [open] 多次运行与人工仲裁协议。——状态：deferred；优先级：P2；不再阻塞当前阶段。
- [open] 最终回归 r2 仍未启动。——状态：deferred；优先级：P0。

### 73.7 下一步与依赖

- 先完成阶段总结与 canonical handoff，明确两条决策。
- 再实施 pi benchmark 主入口迁移与 plugin 打包；两者可并行但分别验收。
- prompt 调优在 pi benchmark 体系内进行。
- 最终回归 r2 继续等待用户单独确认。

### 73.8 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 架构决策 | 本文 §73.3 | QAQ 服务端化，harness 客户端化，plugin 契约化 |
| 2026-12-05 | 评测决策 | 本文 §73.4 | benchmark 全面转 pi，自定义 harness 降级 |
| 2026-12-05 | 路线澄清 | 用户补充“两件事要分清” | 防止把 plugin 架构与 benchmark runtime 混为一谈 |

## 74. 三线收口与交付门槛（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户确认主 session 进入最终回归、数据分析 session 进入 benchmark 最后补全、架构 session 进入最终架构补全；三线结束后进入交付物创作与整理。

### 74.1 当前状态

- 线 A（主 session）：最终回归 r2，runtime 为 pi benchmark，按 Gate → 全量执行。
- 线 B（数据分析 session）：多 Profile Benchmark 最后补全完善。
- 线 C（架构 session）：最终架构补全，包括 `KnowledgeProfileSnapshot`、parity 与 plugin 契约。
- 交付物创作与整理尚未开始，必须等待三线全部达到退出标准。

### 74.2 本轮新增事实

- [fact] 交付定位已由 `delivery/03-交付定位与多ProfileBenchmark收口-2026-12-05.md` 定为“Profile 驱动的文档治理问答 Harness + 可复用的多 Profile Benchmark”。——来源：该文档。
- [fact] `qaq-ops-bench` 已完成 35 题最小召回与 Profile 回放：GT recall@pool/qualified 100%，credit-top-k 100%，双 Profile GT top-k 100%。——来源：`qaq-ops-bench/EVALUATION-SUMMARY.md`。
- [fact] 数据分析 handoff `ho_26f9528f00eb` 明确主 session、数据侧、架构侧分工与红线。——来源：user-global handoff。
- [fact] 最终回归 r1 仍 invalid，r2 尚未执行；35 题 recall-only 与 pi 3 题诊断均不能替代端到端回归。——来源：ISS-03、v7 结果。

### 74.3 决策

- [decision] 三线并行收口，分别验收，不互相替代。
- [decision] 线 A 在 pi benchmark 中先跑包含 `erb_constrained_0403` 的 Gate，再跑 205 Mode A/B + gov action probe + B1/B2。
- [decision] 线 B 按 `delivery/03` §6 清单补齐 Profile 注册校验、扩展文档、模板、统一报告、边界与校准计划。
- [decision] 线 C 完成 `KnowledgeProfileSnapshot` / Loader / Provider、engineering_v1 golden parity、缓存/trace/audit/reload/rollback 与 plugin 正式打包。
- [decision] 三线全部达标后才进入交付物创作与整理；提前只允许更新叙事草案，不定稿 PPT/视频。
- [decision] 多次运行与人工仲裁保持 P2，不阻塞三线收口。

### 74.4 纠正

- [correction] 旧计划：最终回归 r2 继续等待用户单独确认。
  - 新证据：用户明确“准备进入最终回归阶段”。
  - 新结论：ISS-03 从 deferred 改为 implementing，按 pi Gate → 全量执行。
- [correction] 旧理解：35 题产运 benchmark 完成后即可进入交付创作。
  - 新证据：35 题是 recall-only/离线回放，不含 LLM/judge；架构 runtime 也尚未完成。
  - 新结论：必须等待最终回归、benchmark 收口、架构补全三线共同达标。

### 74.5 未决问题

- [open] REG-01 最终回归 r2。——状态：implementing；优先级：P0；下一次验证：pi Gate。
- [open] BENCH-01 多 Profile Benchmark 收口清单。——状态：implementing；优先级：P1；下一次验证：数据侧提交收口回执。
- [open] ARCH-01 最终架构补全与 parity。——状态：implementing；优先级：P1；下一次验证：架构侧提交 parity 与 plugin 包。
- [open] DELIV-01 交付物创作门槛。——状态：captured；优先级：P0；下一次验证：三线共同确认退出标准。

### 74.6 下一步与依赖

- 主 session：准备并执行 pi 最终回归 Gate。
- 数据分析 session：完成 benchmark 收口清单与报告模板。
- 架构 session：完成 Profile runtime、parity 与 plugin 契约。
- 三线负责人在 `delivery/04-三线收口与交付门槛-2026-12-05.md` 下分别提交退出证据。
- 全部达标后进入交付物创作与整理。

### 74.7 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 三线阶段计划 | `delivery/04-三线收口与交付门槛-2026-12-05.md` | 明确三条线退出标准与交付门槛 |
| 2026-12-05 | 三线未决问题台账 | `未决问题-三线收口-2026-12-05.md` | REG/BENCH/ARCH/DELIV 分状态跟踪 |
| 2026-12-05 | ISS-03 状态更新 | `未决问题-最终回归与网关-2026-12-04.md` | deferred → implementing |
| 2026-12-05 | 数据侧 handoff | `ho_26f9528f00eb` | 明确分工、红线与立即下一步 |

## 75. 最终回归阶段入口与压缩 handoff（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户要求写索引类 handoff，压缩后读回状态并进入最终回归阶段。

### 75.1 当前状态

- 新增 canonical handoff：`HANDOFF-QAQ-最终回归-2026-12-05.md`。
- 旧 `HANDOFF-QAQ-pi-scope-filter收口-2026-12-05.md` 已标记归档并指向新入口。
- 最终回归 r2 尚未执行；当前无活跃 benchmark，只有 qaqd 8096/8098 与模型服务。
- Gate 题集已核对：205 题中存在 `erb_constrained_0403`、`erb_project_related_0379`、`erb_basic_0031`、`erb_conflicting_info_0429`。

### 75.2 决策

- [decision] 压缩后先读 `HANDOFF-QAQ-最终回归-2026-12-05.md`，再执行最终回归 Gate。
- [decision] Gate 通过后才跑 205 Mode A/B；gov/B1/B2 的 pi 入口确认后补跑。
- [decision] 最终评分直接使用 `qaq-bench evidence-export` + `qaq-judge-v3`，不使用硬编码 3 题的 `score_combo.py`。
- [decision] 结果统一写 `<QAQ_RESULTS>/bench-results/final-r2/`。

### 75.3 未决问题

- [open] gov/B1/B2 的 pi benchmark 适配入口尚未确认。——状态：captured；优先级：P1；下一次验证：向数据/架构侧确认命令或适配器。
- [open] 205 题需先检查空 `project_domain`，避免 runner 中断。——状态：captured；优先级：P1；下一次验证：Gate 前扫描题集。
- [open] 最终回归 r2 尚未执行。——状态：implementing；优先级：P0；下一次验证：运行 Gate。

### 75.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | 最终回归 handoff | `HANDOFF-QAQ-最终回归-2026-12-05.md` | 压缩后第一入口 |
| 2026-12-05 | 旧 handoff 归档 | `HANDOFF-QAQ-pi-scope-filter收口-2026-12-05.md` | 避免读回旧阶段状态 |
| 2026-12-05 | Gate/全量命令核对 | `run-bench.mjs`、205 题文件 | 明确复现路径与评分入口 |

## 76. 最终回归 r2：Gate 通过与全量启动（2026-12-05 更新）

> generated_at：2026-12-05  
> 触发：用户确认开始最终回归，并要求保守并发。

### 76.1 当前状态

- [fact] Gate 4 题 × Mode A/B 共 8 行已完成：0 runtime error、0 空答案、0 `finish_reason=length`；evidence missing=0；judge generation error=0。——来源：`<QAQ_RESULTS>/bench-results/final-r2/final-r2-gate-summary.json`。
- [fact] Gate judge：Mode A 自动分母 2、自动正确 2、仲裁 2；Mode B 自动分母 1、自动正确 1、仲裁 3、unsupported extra 1；8 行均 `evidence_truncated=true`。——来源：`scoring/final-r2-gate-mode{A,B}.judge.md`。
- [fact] 205 题中 36 题 `project_domain=null`：high_level 10、info_not_found 20、behavior_attribution 6；直接运行会触发 pi scope filter 非空 allowlist 校验并中断。——来源：题集扫描与 `query-tool.mjs`。
- [fact] 空域适配 smoke 2 题 × A/B 可运行；`erb_info_not_found_0499` Mode A 首跑空答案，同配置单题重跑正常完成，归类为 run-to-run 方差。——来源：`final-r2-domain-smoke*`。
- [fact] 205 题 Mode A/B 全量当前 task `bash-ns51dku3`，qaqd 8096 与 benchmark 在同一 task 内联运行；此前三次运行因 qaqd 8096 被回收而主动停止。——来源：本 session 任务记录。

### 76.2 决策

- [decision] 并发保持保守：runner 顺序执行；后续 judge concurrency=2；不修改网关与模型参数。
- [decision] canonical 205 题保持不变；派生 `questions-full-runtime.jsonl`，仅把 36 个 null domain 展开为题集内 13 个显式域，canonical 题集继续用于评分。
- [decision] Gate 已通过，进入 205 全量；gov/B1/B2 仍需等待 pi 适配入口，不提前宣称完成。

### 76.3 纠正

- [correction] 旧状态：最终回归 r2 尚未执行。
  - 新证据：Gate 已完成并通过，205 全量已启动。
  - 新结论：REG-01 从“待 Gate”推进到“全量执行中”。
  - 影响范围：canonical handoff 与阶段文档状态更新。

### 76.4 未决问题

- [open] 205 全量运行与评分。——状态：implementing；优先级：P0；下一次验证：等待 task `bash-ns51dku3` 完成并统计 410 行。
- [open] gov/B1/B2 的 pi 适配入口。——状态：captured；优先级：P1；下一次验证：数据/架构侧提供命令或适配器。
- [open] 全量空答案/length 归因。——状态：captured；优先级：P0；下一次验证：全量产物扫描；已知 smoke 存在一次 turns 耗尽空答案波动。

### 76.5 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-05 | Gate 运行与评分 | `final-r2-gate-*`、`final-r2-gate-summary.json` | 获准进入全量 |
| 2026-12-05 | 空域题集审计与派生 | `questions-full-runtime.manifest.json` | 避免 36 题中断全量，保留 canonical 评分依据 |
| 2026-12-05 | 空域 smoke 与单题重跑 | `final-r2-domain-smoke*` | 确认适配可用并记录一次方差 |
| 2026-12-05 | 205 全量启动 | task `bash-5cne2b0i` | 最终回归进入执行阶段 |
| 2026-12-05 | qaqd 8096/8098 退出 | 两个后台任务失败，日志仅启动记录 | 停止全量，避免失败行污染 |
| 2026-12-05 | qaqd 8096 独立恢复 | Windows PID `60620`，`/healthz` 200 | 改用 `Start-Process` 脱离后台包装器 |
| 2026-12-05 | 205 全量重启 | task `bash-hkpzknam` | 全量重新顺序执行 |
| 2026-12-05 | 独立 qaqd 再次被回收 | PID `60620` 消失，`/healthz` 000 | 停止第三次全量，改为服务与 benchmark 同 task 内联 |
| 2026-12-05 | 205 全量内联重启 | task `bash-ns51dku3` | qaqd 8096 与 benchmark 同生命周期，当前执行中 |
| 2026-12-05 | t5 全量完成 | `final-r2-full-*`、`final-r2-full-turns5-health.json` | 410 行中 45 行预算型空答案 |
| 2026-12-05 | turns=8 诊断 | `final-r2-turns8-diagnostic-*` | 3 题 × A/B 共 6 行全部正常完成 |
| 2026-12-05 | turns=8 全量启动 | task `bash-yroxbd87` | 保留 t5 基线，正式臂改为 turns=8 |

### 76.6 t5 基线归因与 turns=8 修正

- [fact] t5 全量 410 行：Mode A 20 行、Mode B 25 行空答案；所有空答案均为 `tool_calls=3`、`turns=5`，5 个 assistant turn 全是 `toolUse`，没有最终回答 turn；0 length、0 out-of-domain refs。——来源：`final-r2-full-turns5-health.json`。
- [fact] 选取 3 个曾空答案/波动题做 turns=8 诊断，Mode A/B 共 6 行全部正常完成，query 预算仍为 3。——来源：`final-r2-turns8-diagnostic-*`。
- [decision] t5 结果保留为基线，不删除；当前正式全量臂改为 `final-r2-full-turns8`，仅调整 benchmark turn 预算，不改模型参数、prompt、检索或治理配置。
- [open] turns=8 全量结果与评分。——状态：implementing；优先级：P0；下一次验证：task `bash-yroxbd87` 完成后扫描 410 行。

### 76.7 turns=8 全量结果与唯一上游异常

- [fact] turns=8 全量 410 行：Mode A 205/205 有效；Mode B 204/205 有效；0 length、0 out-of-domain refs。——来源：`final-r2-full-turns8-health.json`。
- [fact] 唯一异常为 `erb_info_not_found_0490` Mode B：上游返回 `400: {"message":"you have no active step plan subscription","type":"request_params_invalid"}`；原配置单题重跑仍复现。——来源：`final-r2-full-turns8-retry-modeB.jsonl` 与请求轨迹。
- [decision] 按用户红线不改网关、模型参数或 prompt；该行显式归因为上游/provider 错误，不静默丢弃，其余 409 行进入评分。
- [open] 全量 evidence-export 与 judge。——状态：implementing；优先级：P0；下一次验证：task `bash-3klcllct` 完成后汇总自动分母、仲裁、unsupported/unverifiable 与分题型指标。
- 审计：turns=8 全量 task `bash-yroxbd87` 已完成；评分 task `bash-3klcllct` 执行中。

### 76.8 205 问答回归评分收口与动作指标边界

- [fact] Judge：Mode A 自动分母 150、正确 97、准确率 64.67%、仲裁 55；Mode B 自动分母 138、正确 98、准确率 71.01%、仲裁 66、generation error 1；合计 195/288 = 67.71%、仲裁 121。——来源：`<QAQ_RESULTS>/bench-results/final-r2/FINAL-REGRESSION-R2.json`。
- [fact] unsupported extra claims 合计 68，unverifiable extra claims 合计 579，evidence truncated 314 行，unretrieved refs 84；citation crosstalk 0、out-of-domain evidence refs 0。——来源：同报告。
- [fact] 当前 pi runner 的 `Result.action` 来自 `question.expect_action`，`query-tool.mjs` 不向模型暴露结构化 A0–A4，模型也没有回传动作；因此不能计算机读动作准确率。——来源：`run-bench.mjs`、`query-tool.mjs`。
- [decision] 205 问答回归状态定为 `completed_with_external_exception`；expected action 仅作描述性分层，不宣称路由质量。gov action probe 与 B1/B2 的 pi 适配确认前，REG-01 不关闭。
- [open] gov/B1/B2 pi 适配。——状态：captured；优先级：P1；下一次验证：架构/数据侧提供可捕获真实 action 的 pi 入口或明确适配命令。
- 产物：`FINAL-REGRESSION-R2.md`、`FINAL-REGRESSION-R2.json`、`build_final_r2_report.py`。

### 76.9 补跑修复与 gov/B1/B2 补充回归

- [fact] `erb_info_not_found_0490` Mode B 同配置第二次补跑正常完成并进入仲裁；最终 `final-r2-full-turns8-final` 410/410 行有效，0 runtime error、0 空答案、0 length、0 crosstalk。原始失败臂与修复臂均保留。——来源：`FINAL-REGRESSION-R2-FINAL.json`。
- [fact] 最终 Judge：Mode A 97/150 = 64.67%，Mode B 98/138 = 71.01%，合计 195/288 = 67.71%；仲裁 122 行；unsupported extra 68、unverifiable extra 584。
- [fact] gov action probe 使用主仓库当前 `qaq.exe` 与冻结模型参数、并发 2：18/18 无运行错误；exact action 7/18、A0 7/7、A3 0/5、A4 0/6。——来源：`gov-action-probe/action-probe-summary.json`。
- [fact] B1：current_claim_supported 2/3、stale_warning_present 10/15、false_current_claim 1/3、legacy_bilateral 2/3、action_routing_error 11/18。B2：Mode A fully/partial/unsupported/unjudgeable=74/52/24/55、B5=85/160；Mode B=87/43/20/55、B5=73/159。——来源：`answer-quality-final/summary.json`。
- [decision] gov/B1 使用 `qaq ask` 真实治理动作管道，B2 使用 pi 最终结果离线复算；这是混合 runtime 补充回归，不宣称 pi 动作准确率。
- [open] REG-01 口径确认。——状态：implementing；优先级：P0；下一次验证：用户接受混合 runtime 补充回归，或要求先实现严格 pi action 适配。
- 产物：`FINAL-REGRESSION-R2-FINAL.md`、`FINAL-REGRESSION-R2-FINAL.json`、`final-r2-full-turns8-final-manifest.json`、`gov-action-probe/`、`answer-quality-final/`。

### 76.10 pi 动作引导 A/B：小样本负结果

- [fact] 24 题三臂 A/B（18 gov + 6 QA；baseline / format / guided）全部 0 运行错误、0 空答案、0 length、0 crosstalk；Go 推荐由 `qaq ask` 生成，引导文件不含 `expect_action` 或 gold answer。——来源：`<QAQ_RESULTS>/bench-results/action-guidance-ab/ACTION-GUIDANCE-AB.json`。
- [fact] baseline / format / guided 自动准确率分别为 80.00% / 66.67% / 20.00%，自动分母仅 5/3/5；事实覆盖分别为 50.00% / 40.00% / 35.71%。——来源：同报告。
- [fact] format 真实动作准确率 5/24 = 20.83%，guided 4/24 = 16.67%；guided 对 Go 推荐遵循率 12/24 = 50.00%。——来源：同报告。
- [decision] 结论定为 `not_supported`：当前小样本不支持把动作引导加入默认 pi 流程；不宣称统计显著性，保留为负结果与未来展望。
- [open] benchmark v2 后续方向。——状态：captured；优先级：P1；下一次验证：authoritative `qaq_answer`/`qaq_finalize` 工具事务、Trae-like MCP-only mock、更大样本与人工仲裁。
- 产物：`qaq-agent/bench-results/analysis/动作引导A-B实验-2026-12-06.md`、`<QAQ_RESULTS>/bench-results/action-guidance-ab/`。

### 76.11 阶段收口：REG-01 关闭

- [decision] 用户确认接受当前最终回归证据、gov/B1 混合 runtime 口径与动作引导 A/B 负结果，REG-01 关闭。——决策人：用户，2026-12-06。
- [decision] 停止继续探索 pi 动作引导；authoritative `qaq_answer`/`qaq_finalize`、Trae-like MCP-only mock、更大样本与人工仲裁写入未来展望。
- [decision] 当前阶段完成；等待线 B 多 Profile Benchmark 与线 C 架构补全退出证据后，进入交付物创作与整理。
- 阶段总结：`delivery/05-最终回归与动作引导收口-2026-12-06.md`。

## 77. 交付集成阶段启动：BENCH-01 关闭与 submission 骨架（2026-12-06 更新）

> generated_at：2026-12-06  
> 触发：交付侧 handoff `ho_fde94cd20706` 与 `delivery/10-交付任务拆分-2026-12-06.md`。

### 77.1 当前状态

- [fact] 数据分析侧提交 BENCH-01 退出回执，多 Profile Benchmark 建设范围完成。——来源：`delivery/06-BENCH-01收口确认-2026-12-06.md`。
- [fact] 交付任务已拆分：数据/交付 session 准备语料、两个最小闭环、benchmark、验收与视频；用户提供飞书录屏；架构 session 提供 Plugin 视频、运维手册与 qaq-arch Compose；主 session 负责最终集成、100MB 打包、一致性、脱敏与提交。——来源：`delivery/10-交付任务拆分-2026-12-06.md`。
- [fact] 主 session 已建立 `submission/` 骨架、`README.md`、`MANIFEST.json` 模板与 `INTEGRATION-CHECKLIST.md`，尚未复制最终素材。

### 77.2 决策

- [decision] BENCH-01 关闭；DELIV-01 改为 implementing，但当前仅允许骨架与素材盘点，最终物料冻结仍等待 ARCH-01。
- [decision] 交付形态采用源码 + Dockerfile + Docker Compose，不提交 Windows exe；主 Demo 使用 qaq-agent + 飞书 Bot，qaq-arch 作为未来架构与内部演示门证据。
- [decision] 不自动 commit/push；最终提交前必须完成体积、脱敏、权限与数字一致性检查，并由用户明确批准。

### 77.3 未决问题

- [open] ARCH-01 架构侧退出证据。——状态：implementing；优先级：P1；下一次验证：架构 session 提交 Plugin 视频、运维手册、qaq-arch Compose 与 parity/plugin 验收回执。
- [open] DELIV-01 最终物料冻结。——状态：implementing；优先级：P0；下一次验证：线 C 达标后按 `submission/INTEGRATION-CHECKLIST.md` 集成并校验。

### 77.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-06 | BENCH-01 退出回执 | `delivery/06-BENCH-01收口确认-2026-12-06.md` | 线 B 关闭 |
| 2026-12-06 | 交付任务拆分 | `delivery/10-交付任务拆分-2026-12-06.md`、`ho_fde94cd20706` | 明确主 session 集成职责 |
| 2026-12-06 | submission 骨架 | `submission/README.md`、`submission/MANIFEST.json`、`submission/INTEGRATION-CHECKLIST.md` | 交付集成进入 implementing |
| 2026-12-06 | 实验总表与索引 | `delivery/12-实验总表-2026-12-06.md`、`delivery/EXPERIMENT-INDEX.json` | 64 项实验统一入表，负结果/invalid/superseded 保留 |

### 77.5 实验汇总任务完成

- [fact] 按 `delivery/11-实验汇总任务书-2026-12-06.md` 汇总召回、治理、生成、benchmark、架构五路实验，共 64 项；每项包含问题、状态、runtime、语料、配置、manifest、指标、结果、决策、产物、限制与 handoffs。——来源：`delivery/EXPERIMENT-INDEX.json`。
- [fact] 建立从 2026-11-28 到 2026-12-06 的建设 timeline，覆盖五路召回、治理 shadow、生成侧调优、pi 迁移、最终回归、多 Profile Benchmark 与架构内部演示门。——来源：`delivery/12-实验总表-2026-12-06.md`。
- [decision] 实验总表已接入 submission 文档清单与 canonical handoff；最终交付附录将直接引用，不另写一套数字。
- [open] ARCH-01 与最终素材冻结继续等待架构侧退出证据。

### 77.6 正式 DOCX 实验报告完成

- [fact] 生成 `delivery/QAQ实验报告-2026-12-06.docx`，包含 R1 封面、摘要、目录、实验方法、时间线、五类实验详情、最终回归与动作 A/B 深挖、负结果账本、限制与未来工作、完整实验索引附录。——来源：该 DOCX。
- [fact] 文档结构为 3 sections、40 headings、15 tables、4 images；TOC 占位与更新提示已注入；页脚已修补为 Roman/Arabic 格式。——来源：python-docx 结构与 OOXML 检查。
- [fact] `postcheck.py` 9/9 通过：无空白页、封面溢出、图片溢出、字体回退、标题层级、shading、TOC 或图片比例问题。——来源：DOCX skill postcheck。
- [decision] 正式报告已接入 `delivery/12`、submission README 与 canonical handoff；公开前仍需脱敏审查。

### 77.7 Benchmark 专用交付包

- [fact] 按用户要求建立 `delivery/benchmark-delivery/`，仅包含 benchmark 相关内容，不包含架构里程碑；包内有 benchmark-only DOCX、详细 README、19 项实验索引、pi/qaq-ops runner、选定结果与 MANIFEST。——来源：该交付包。
- [fact] Benchmark DOCX 为 3 sections、28 headings、12 tables、4 images；`postcheck.py` 9/9 通过；页脚已修补为 Roman/Arabic 格式。——来源：DOCX skill postcheck 与 python-docx 结构检查。
- [fact] 包级 MANIFEST 记录 121 个文件、总计 12,419,883 bytes；`MANIFEST.sha256` 校验通过。——来源：`delivery/benchmark-delivery/MANIFEST.json`。
- [decision] `submission/` 的 benchmark 目标目录直接引用 `delivery/benchmark-delivery/`，不再重复复制 qaq-ops-bench 资产。

### 77.8 补充产运语料不足与多 Profile 目的

- [fact] 当前缺乏产运侧真实语料资源，因此本次大部分调优仍使用开发侧文档语料；多 Profile 的目的是在获得产运或其他领域语料后，可快速切换不同领域配置进行测试，而无需重写 benchmark 基座。——来源：用户补充要求。
- [fact] 该说明已写入 benchmark README、`EVALUATION-SUMMARY.md`、`MULTI-PROFILE-GUIDE.md`、`delivery/12`、实验索引与 benchmark DOCX。——来源：上述文档。
- [fact] benchmark DOCX 已替换为更新版并通过 `postcheck.py` 9/9；包级 MANIFEST 已刷新，121 个文件校验通过。——来源：`delivery/benchmark-delivery/MANIFEST.json` 与 DOCX skill postcheck。

## 78. 交付集成等待阶段（2026-12-06 更新）

> generated_at：2026-12-06  
> 触发：用户要求建立索引类 handoff、更新阶段文档，并等待数据/交付 session 与架构 session 回信。

### 78.1 当前状态

- [fact] 线 A 最终回归与线 B BENCH-01 均已关闭；benchmark 专用交付包 `delivery/benchmark-delivery/` 已完成，包含 benchmark-only DOCX、详细 README、19 项实验索引、runner、选定结果与 MANIFEST，包体约 13MB。——来源：`delivery/benchmark-delivery/MANIFEST.json`、`delivery/06-BENCH-01收口确认-2026-12-06.md`。
- [fact] `submission/` 已建立 README、MANIFEST 与集成检查清单骨架，尚未复制最终 Demo、视频、运维手册与架构素材。——来源：`submission/INTEGRATION-CHECKLIST.md`。
- [fact] 当前无活跃 benchmark/critic 或后台任务；不做最终压包、不做 PPT/视频定稿、不自动 commit/push。——来源：本 session 任务状态与用户约束。
- [fact] 新 canonical handoff 为 `HANDOFF-QAQ-交付集成等待-2026-12-06.md`；旧 `HANDOFF-QAQ-交付准备-2026-12-06.md` 已标记归档并指向新入口。——来源：两份 handoff。

### 78.2 决策

- [decision] 当前阶段定义为“交付集成等待”：线 A/B 已收口，最终集成等待线 C 架构退出证据和数据/交付 session 素材。——决策人：用户，2026-12-06。
- [decision] benchmark 专用交付包保持独立，不重复复制 qaq-ops-bench 资产；`submission/` 仅保留骨架与选定素材指针。——决策人：用户，2026-12-06。
- [decision] 用户负责飞书 Bot 真实提问、回答卡片与反馈交互录屏；主 session 在素材到齐后按集成清单统一数字、路径、脱敏与哈希。——决策人：用户，2026-12-06。
- [decision] 不重跑 205 全量或动作引导 A/B，不把动作引导加入默认 pi 流程；最终提交仍需用户明确批准。——决策人：用户，2026-12-06。

### 78.3 纠正

- [correction] 旧入口：`HANDOFF-QAQ-交付准备-2026-12-06.md` 为压缩恢复主入口。
  - 新证据：benchmark 专用交付包已完成，`submission/` 骨架已建立，当前主要阻塞转为等待数据/交付与架构 session 素材。
  - 新结论：旧 handoff 归档，新 canonical 入口改为 `HANDOFF-QAQ-交付集成等待-2026-12-06.md`。
  - 影响范围：压缩恢复顺序、DELIV-01 下一次验证动作与 `delivery/04` §6 当前阶段说明。

### 78.4 未决问题

- [open] ARCH-01 架构侧退出证据。——状态：implementing；优先级：P1；下一次验证：等待 ARCH-01 回执、Plugin 真实 query 演示、安装/升级/备份恢复/回滚手册与 qaq-arch Compose。
- [open] DELIV-01 最终物料冻结。——状态：implementing；优先级：P0；下一次验证：等待数据/交付 session 的演示语料、配置与预期输出、qaq-agent 主 Demo、qaq-arch 实验 Demo/Compose、benchmark 验收证据、60–75 秒视频初剪与数据卡；素材到齐后按 `submission/INTEGRATION-CHECKLIST.md` 集成。
- [open] 飞书真实演示素材。——状态：captured；优先级：P1；下一次验证：用户提供真实提问、回答卡片与反馈交互录屏或截图。

### 78.5 下一步与依赖

- 读取数据/交付 session 与架构 session 回执，核对 ARCH-01 退出条件。——依赖：两方回信与产物索引。
- 按 `submission/INTEGRATION-CHECKLIST.md` 选择并复制选定素材。——依赖：Demo、视频、运维手册、Compose 与飞书录屏。
- 统一文档、Demo、视频、benchmark 数字与哈希，完成脱敏、权限、路径与 100MB 校验。——依赖：素材齐备。
- 用户明确批准后再 commit/push。——依赖：最终校验通过。

### 78.6 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-06 | 新 canonical handoff | `HANDOFF-QAQ-交付集成等待-2026-12-06.md` | 压缩后第一入口切换为交付集成等待 |
| 2026-12-06 | 旧 handoff 归档 | `HANDOFF-QAQ-交付准备-2026-12-06.md` | 保留历史，避免读回旧阶段状态 |
| 2026-12-06 | benchmark 专用交付包完成 | `delivery/benchmark-delivery/`、`MANIFEST.json` | 线 B 产物独立成包，121 文件校验通过 |
| 2026-12-06 | DELIV-01 状态同步 | `未决问题-三线收口-2026-12-05.md`、`delivery/04` §6 | 明确等待数据/交付与架构 session 素材 |
| 2026-12-06 | submission 骨架 | `submission/README.md`、`submission/MANIFEST.json`、`submission/INTEGRATION-CHECKLIST.md` | 最终集成已有入口与检查清单 |
| 2026-12-06 | Demo 移交数据分析 session | 用户确认；`HANDOFF-QAQ-交付集成等待-2026-12-06.md`、DELIV-01 | 当前等待数据分析 session 验收与视频素材，以及架构 session 回信 |

## 79. 交付包组装回执与最终复验启动（2026-12-06 更新）

> generated_at：2026-12-06  
> 触发：user-global handoff `ho_673c6be2d07c`；用户补充 Plugin 新旧版本与配套 skills 必须纳入交付。

### 79.1 当前状态

- [fact] 数据/交付 session 提交 `ho_673c6be2d07c`：`submission/` 已组装并验收，包含 Demo、Dockerfile/Compose、Plugin、benchmark、docs、architecture 与视频网盘链接。——来源：该 handoff。
- [fact] 回执声明 Demo 测试与 Docker 构建通过，Plugin 新旧版本均通过，8 题最小 benchmark 通过，两级 MANIFEST 自洽；这些是交付侧回执，主 session 仍需独立复验。——来源：该 handoff。
- [fact] 主 session 已补充旧版 `qaq-query 0.1.0` 与新版 `qaq-query-arch 0.2.0` 的版本关系、工具名、端点与共存边界。——来源：`submission/README.md`、`submission/plugin/README.md`。
- [fact] 主 session 已将 `doc-to-qaq`、`phase-doc-keeper`、`handoff-review-loop` 三个配套 skill 纳入 `submission/skills/`，并接入产品视角、文档索引与验收报告。——来源：`submission/skills/`、`submission/docs/00`、`submission/docs/14`。
- [fact] 历史 PRD v0.1 已补入 `submission/docs/`，并在文档索引中标注最终状态以最新交付文档为准。——来源：`submission/docs/README.md`。
- [fact] 总 MANIFEST 已重建，当前记录 815 个文件、20,344,043 bytes，约 19.40 MiB，低于 100MB。——来源：`submission/MANIFEST.json`。

### 79.2 决策

- [decision] 当前阶段从“交付集成等待”切换到“交付包最终复验与提交准备”。——决策人：用户，2026-12-06。
- [decision] 文档治理叙事前移到文档生成与转换阶段：`doc-to-qaq` 负责生成侧语料治理，`phase-doc-keeper` 负责阶段生命周期与审计，`handoff-review-loop` 负责跨 Session 评审闭环。——决策人：用户，2026-12-06。
- [decision] 新旧 Plugin 明确为两个不同闭环的版本，不表述为直接替换；当前包同时交付，工具名与端口必须区分。——决策人：用户，2026-12-06。
- [decision] 不把交付侧回执声明替代为主 session 实测；最终提交前必须完成解压复验、飞书 Adapter 与 Plugin 真实调用复核、网盘链接复核和压缩包校验。——决策人：用户，2026-12-06。

### 79.3 纠正

- [correction] 旧状态：主 session 等待数据/交付 session 与架构 session 素材。
  - 新证据：`ho_673c6be2d07c` 已提交完整 `submission/`，Demo、Plugin、architecture 与视频链接均已落位。
  - 新结论：等待阶段结束，进入主 session 最终复验；ARCH-01 内部演示门通过，但最终退出确认仍需逐项复核。
  - 影响范围：canonical handoff、DELIV-01、ARCH-01 与 `delivery/04` §6。

### 79.4 未决问题

- [open] ARCH-01 最终退出确认。——状态：implementing；优先级：P1；下一次验证：对照 parity、缓存/trace/audit/reload/rollback、benchmark 契约与 Plugin 安装文档逐项复核。
- [open] DELIV-01 最终复验与打包。——状态：implementing；优先级：P0；下一次验证：解压复验、真实调用复核、网盘与 MANIFEST 校验、脱敏/权限/路径检查、100MB 压缩包与 SHA-256。
- [open] 用户最终提交批准。——状态：captured；优先级：P0；下一次验证：复验通过后向用户报告，并等待明确批准 commit/push。

### 79.5 下一步与依赖

- 按 `submission/INTEGRATION-CHECKLIST.md` 执行最终复验。——依赖：本机 Docker、模型服务、qaqd/Plugin 端点与视频网络访问。
- 复核 ARCH-01 退出条件并更新未决问题状态。——依赖：`submission/architecture/` 与 `submission/plugin/` 证据。
- 生成最终压缩包并记录 SHA-256。——依赖：复验通过、脱敏与一致性检查通过。
- 用户明确批准后再 commit/push 与上传回执。——依赖：最终压缩包与校验值。

### 79.6 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-06 | 交付包组装回执 | `ho_673c6be2d07c` | 等待阶段结束，进入最终复验 |
| 2026-12-06 | Plugin 新旧版本说明 | `submission/README.md`、`submission/plugin/README.md` | 避免把 0.1.0 与 0.2.0 混为同一版本 |
| 2026-12-06 | 配套 skills 纳入 | `submission/skills/` | 文档治理叙事前移到生成与转换阶段 |
| 2026-12-06 | 产品叙事更新 | `delivery/00`、`submission/docs/00` | 新增“文档生产者 / 生成侧”用户旅程 |
| 2026-12-06 | 总 MANIFEST 重建 | `submission/MANIFEST.json`、`submission/MANIFEST.sha256` | 814 文件、约 19.39 MiB，待最终复验 |
| 2026-12-06 | 历史 PRD 补入 | `submission/docs/PRD-文档治理聚合问答Agent-最小闭环-v0.1-2026-12-02.md` | 产品侧文档补齐，总包体更新为 815 文件、约 19.40 MiB |
| 2026-12-06 | ima 竞品补充 | `delivery/00`、`submission/docs/00` [C9] | 竞品格局加入腾讯 ima，仅作公开能力定位，不做性能排名 |
| 2026-12-06 | 视觉 session 派工 | `ho_2076aabbc9d1` | 制作展示用 PPT/HTML，纳入 ima、生成侧治理与 Plugin 双版本 |
| 2026-12-06 | 用户取消重复复验 | 用户确认视频由本人亲自录制 | 不再重跑 Demo/飞书/Plugin；剩余工作转为视觉素材集成与最终打包 |

### 79.7 用户取消重复复验与视觉派工

- [correction] 旧下一步：主 session 解压复验、飞书 Adapter 与 Plugin 真实调用复核。
  - 新证据：用户确认视频由本人亲自录制，并明确“不用复核了”。
  - 新结论：不再重复运行 Demo、飞书或 Plugin 验证；剩余工作为等待视觉 session 的 PPT/HTML、集成选定素材、MANIFEST/脱敏/路径检查与最终打包。
  - 影响范围：canonical handoff §4–§5、DELIV-01 下一次验证与本节审计链。
- [fact] 产品竞品分析已加入腾讯 ima，来源为官方页面 [C9]；定位为 AI 知识库/智能工作台，强在知识库问答、原文溯源、多格式导入与内容创作。——来源：`delivery/00`、`submission/docs/00`。
- [fact] 视觉 session 派工 handoff 为 `ho_2076aabbc9d1`，要求产物写入 `qaq-visual/`，不修改源码、配置、题集或已发布 results。——来源：该 handoff。
- [open] 视觉素材返回。——状态：captured；优先级：P1；下一次验证：等待 PPT/HTML 产物路径、页数、数字来源与校验报告。

## 80. 最终装配：视觉包落位与非 RAG 链式召回探索（2026-12-06 更新）

> generated_at：2026-12-06  
> 触发：视觉回执 `ho_e837eb5e83cd`、探索材料 `ho_c612d456b11c`；用户要求 20 分钟内完成最终装配。

### 80.1 当前状态

- [fact] 视觉 session 已提交产品侧与开发侧两套 PPTX/HTML，主 session 已复制到 `submission/visual/`。——来源：`ho_e837eb5e83cd`。
- [fact] 非 RAG 链式召回探索文档已落位，[REAL]/[SIM] 分列，明确未移植进 QAQ 运行时。——来源：`submission/docs/15-探索-非RAG链式召回与QAQ多路召回-2026-12-06.md`。
- [fact] 用户要求不使用“仿生”表述，统一改为“非 RAG 链式召回探索”；文档名、产品索引、验收报告与 handoff 已同步。——来源：用户决策。
- [fact] 视觉包约 23MiB，接入后 submission 约 41.6MiB，低于 100MB；最终文件数与哈希以 MANIFEST 为准。——来源：`submission/MANIFEST.json`。

### 80.2 决策

- [decision] 最终装配包含视觉 PPTX/HTML、截图、内容源与独立探索文档；探索文档不计入运行时验收。——决策人：用户，2026-12-06。
- [decision] 不重复运行 Demo、飞书或 Plugin 验证；剩余工作为 MANIFEST、压缩包与用户批准后提交。——决策人：用户，2026-12-06。
- [decision] 探索材料统一命名为“非 RAG 链式召回探索”，保留内部机制名与数据标签，但不使用“仿生”作为对外表述。——决策人：用户，2026-12-06。

### 80.3 未决问题

- [fact] 最终压缩包与 SHA-256 已生成并通过 CRC、MANIFEST 与排除项校验。——状态：closed；优先级：P0；证据：`delivery/胡智文+为知识密集型、多项目并行团队构建知识问答 Agent Harness赛题.zip` 与 `.sha256`。
- [open] 探索文档快速复核。——状态：captured；优先级：P1；下一次验证：等待 `ho_4a365ffdece8` / `ho_072b51431b2d` 的 REAL/SIM 与术语复核回执。
- [open] 用户最终提交批准。——状态：captured；优先级：P0；下一次验证：最终装配报告后等待用户明确批准 commit/push。

### 80.4 产物与审计链

| 时间 | 事件 | 证据/产物 | 影响 |
|---|---|---|---|
| 2026-12-06 | 视觉包接收 | `ho_e837eb5e83cd`、`submission/visual/` | 产品侧/开发侧 PPTX 与 HTML 进入最终包 |
| 2026-12-06 | 探索材料接收 | `ho_c612d456b11c` | 建立独立探索文档，REAL/SIM 分列 |
| 2026-12-06 | 术语统一 | `ho_072b51431b2d`、`submission/docs/15-探索-非RAG链式召回与QAQ多路召回-2026-12-06.md` | 对外统一使用“非 RAG 链式召回探索” |
| 2026-12-06 | 最终 MANIFEST 重建 | `submission/MANIFEST.json`、`submission/MANIFEST.sha256` | 视觉与探索材料纳入哈希清单 |
| 2026-12-06 | 评审 Agent 指南 | `submission/AGENT-REVIEW-GUIDE.md` | 引导评审 Agent 校验、下载视频、部署与定位重要文件 |
| 2026-12-06 | 用户指定总架构图 | `submission/QAQ-总架构图.html` | 一页总架构图进入最终包与评审 Agent 索引 |
| 2026-12-06 | 最终压缩包 | `delivery/胡智文+为知识密集型、多项目并行团队构建知识问答 Agent Harness赛题.zip` | 26.44 MiB，CRC 与 SHA-256 校验通过 |

