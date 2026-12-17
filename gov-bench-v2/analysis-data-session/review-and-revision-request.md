# 评审与修订回执：gov-bench-v2 机制问询回复

> 编号：REVIEW-V2-MECH-01  
> 关联：`ho_86034bbc6149`、`ho_77a5f64671b1`  
> 评审对象：`mechanism-inquiry-response.md`、`inquiry-results/analyze_mechanism.py`、`inquiry-results/mechanism-inquiry-results.json`  
> 结论：**冲突感知终排槽位保留可进入施工；18/18 动作策略退回修订，不作为非泄漏生产证据。**
>
> **历史评审提示（2026-12-02 收口）**：本文 26/34 等数字为当时 Python 原型口径。Go runtime live 已修正为 stale 27/34、relation 级 A3 4/5；Q14 真伙伴未召回时为 `A3_NOT_READY`。当前口径见 `gov-bench-v2/SLOT-SHADOW-施工记录.md`。

## 1. 接受的部分

### 1.1 冲突槽位保留结果可复现

主 Session 已核对机器结果与脚本：

- GT：18/18 不变；
- current recall：12/16 不变；
- noise：2 不变；
- selected total：108 不变；
- stale admission：24/34 → 26/34；
- conflict pair：2/5 → 5/5；
- conflict dual：0/5 → 5/5；
- added/displaced refs：8/8；
- 当前 5 道冲突题中，新增 refs 未发现无关冲突条目。

因此以下机制可进入 v2 施工契约：

1. 相关 conflict 关系的条目级终排槽位保留；
2. A3 动作与条目级 dual readiness 分列；
3. shadow 记录 would-be action / would-be evidence，不改变线上答案；
4. 保持 gov fuse=false、Trust λ=0、cap 20/40。

### 1.2 问题拆解仍有价值

以下拆解保留作为后续实验假设：

- 无关冲突误触发：Q2/Q12/Q13/Q18；
- CURRENT 粒度错位：Q10/Q16；
- 无 current doc 优先级：Q8/Q11；
- 冲突对未完整检索：Q4/Q15。

## 2. 退回修订的问题

### R1. legacy 分支无条件 A0，违反“证据在场”约束

`analyze_mechanism.py:221-222` 只要 intent 为 `legacy_compare` 就返回 A0，没有检查新旧文档是否同时选中。

主 Session 反事实测试：

```text
query = "旧版 README 与白皮书对 config.toml 配置区块的描述有什么差异？"
selected_refs = []
predicted = A0
reason = legacy_compare
```

这与报告规则“legacy_compare + 新旧文档均在场 → A0”不一致。

**修订要求**：

- legacy 必须检查至少一侧 legacy/stale 证据和一侧 current/stable 证据；
- 缺任一证据时进入 A2 或 A4，不得无条件 A0；
- 增加空证据、单侧证据、双侧证据三个单元测试。

### R2. current 相关性实际依赖文档标题点名，不是 entity 可用性

`analyze_mechanism.py:224-238` 通过 `mentioned_docs(query)` 得到 targets；没有命中文档标题时，`current_docs` 会被过滤为空并判 A4。

主 Session 反事实测试：

```text
Q1 原文含“按最终系统交付与前端交接文档” → A0
Q1 改为“当前统一消息漫游……如何规定？” → A4

Q12 原文含“按白皮书” → A0
Q12 改为“当前 config.toml 包含哪些配置区块……” → A4
```

说明 18/18 高度依赖题集是否点名文档，不能证明 entity/fact 级可用性。

**修订要求**：

- 增加不点名文档标题的 current fact 正例；
- 增加点名无关文档、但实体证据不足的负例；
- 将“文档标题匹配”与“实体/fact 相关性”拆成两个特征，分别报告消融；
- 在缺少 entity 元数据时明确保守策略，不得用标题命中替代 current 证明。

### R3. reference manifest 含人工标签，必须单列 machine-only 臂

`gov-manifest-reference.jsonl` 含 `liveness.human_label`，策略通过 `human_label or state` 取值。离线复现 reference 臂可以，但不能据此证明运行时机器机制。

主 Session 使用同一脚本替换为 `gov-manifest-machine.jsonl` 的结果：

| 变体 | reference | machine |
|---|---:|---:|
| doc_state | 8/18 | 3/18 |
| intent_entity_one_side | 18/18 | 17/18 |
| intent_entity_pair | 17/18 | 16/18 |

**修订要求**：

- 所有策略表增加 `manifest_kind=machine/reference` 两臂；
- 明确 reference 是“人工治理标签辅助”的离线上界，不是生产可观测性证明；
- 单列 machine UNKNOWN 对 A0/A2/A4 的影响；
- 不得把 `human_label` 混称为 runtime state。

### R4. A3 动作与双面交付就绪没有硬绑定

one-side 模式凭相关关系即可判 A3；`pair_identity_correct` 主要检查关系列表，不能证明最终选中证据包含两侧 conflict 条目。

**修订要求**：

- 输出字段至少包含：
  - `predicted_action`；
  - `conflict_pair_identity`；
  - `conflict_dual_ready`；
  - `deliverable_action`；
- 当 `predicted_action=A3` 但 `conflict_dual_ready=false` 时，标记为 `A3_NOT_READY`，不得计为可交付 A3；
- pair+slot 只有同时满足动作、pair identity、dual ready 才计入 `A3_deliverable_accuracy`；
- 保留 one-side 结果，但改名为“动作可识别”，不得称为“冲突可交付”。

### R5. 候选扩展是构造性 no-op，结论需降级

`mechanism_candidate_expansion` 直接把全部 `q["candidates"]` 放回 pool，因此 `extra_candidates_scored=0` 是代码结构决定的，不能证明生产候选阶段不需要扩展。

**修订要求**：

- 将结论改为：“当前 admitted export 内候选扩展无可测量增量”；
- 增加 raw prefilter 探针需求说明：需要看到 prefilter 前后候选集，才能判断一侧是否在 admitted 前被剔除；
- 在探针就绪前，不宣称候选扩展无用。

## 3. 需要补充的实验

### E1. 改写反事实测试

至少覆盖：

- 去掉文档标题点名的 current fact；
- 只改实体、不改文档名的 current fact；
- legacy 空证据/单侧/双侧；
- conflict_meta 相关冲突一侧缺席；
- 相关冲突与无关冲突同时在场；
- 同文档自冲突只选中一条 conflict entry。

### E2. 无关保留率

槽位保留除 GT/noise 外，增加：

- `reserved_ref_precision`：保留的 conflict refs 中，与查询相关的比例；
- `irrelevant_reserved_refs`：无关保留 refs 数；
- `displaced_gt_refs`：因槽位保留被挤出的 GT refs 数；
- `dual_ready_rate`：A3 题中双侧 conflict entry 同时入选的比例。

### E3. A3 交付分列

最终报告必须分列：

- `A3_action_accuracy`；
- `conflict_pair_identity_accuracy`；
- `conflict_dual_ready_rate`；
- `A3_deliverable_accuracy`。

不得用其中一个指标替代另一个。

## 4. 修订验收

- [ ] legacy 不再无条件 A0，三类证据测试通过；
- [ ] current 正例不依赖文档标题点名；
- [ ] machine/reference 两臂分列；
- [ ] A3 action 与 dual readiness 分列；
- [ ] pair+slot 的 A3 可交付率单列；
- [ ] 候选扩展 no-op 结论降级为当前 export 边界；
- [ ] 增加无关保留率与被挤出的 GT refs；
- [ ] 不覆盖现有产物，新增修订版文件；
- [ ] 继续维持文档-only、prompt=gen-v2、credit 公式、cap 20/40、λ=0、fuse_v0=false。

## 5. 下一步

1. 数据分析 session 按 R1–R5 修订分析产物；
2. 主 Session 同步写 v2 施工契约，只纳入已接受的槽位保留、dual readiness 和 shadow；
3. 策略修订通过后，再决定是否进入动作层小流量实验；
4. 18 题仍只作机制探针，不扩大 λ、不启用 gov fuse。
