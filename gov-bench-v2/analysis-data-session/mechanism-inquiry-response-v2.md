# gov-bench-v2 机制问询回复 v2：评审修订

> generated_at: 2026-12-02T03:10:00Z
> 关联：`ho_86034bbc6149`、`ho_249e0fd0bb79`、`review-and-revision-request.md`
> 范围：只做离线分析；文档-only、gen-v2、credit 公式不变、cap 20/40、λ=0、fuse_v0=false。
> 本文件不覆盖 v1；机器结果在 `inquiry-results-v2/`。
>
> **历史中间版本提示（2026-12-02 收口）**：本文 relation 级 5/5 与 stale 26/34 是 Python 原型口径。Go runtime live 已修正为 relation 级 4/5、stale 27/34；Q14 真伙伴未召回时为 `A3_NOT_READY`。当前口径见 `gov-bench-v2/results/slot-shadow.md`。

## 0. 修订结论

接受评审意见，撤回“非泄漏 18/18 可作为策略证据”的表述。

修订后：

- **冲突条目级终排槽位保留**：结果可复现，进入施工建议不变。
- **动作策略**：保守版 reference 16/18、machine 14/18，不再声称 18/18。
- **A3 交付**：one-side 只能识别动作；pair+slot 才达到 pair identity 5/5、dual ready 5/5、A3 deliverable 5/5。
- **候选扩展**：只证明当前 admitted export 内无可测量增量，不证明生产候选阶段不需要扩展。
- **legacy**：空证据/单侧证据不再无条件 A0。
- **current**：标题命中不再替代 entity/fact 当前性证明。
- **machine/reference**：两臂分列，reference 明确为人工标签辅助的离线上界。

---

## R1. Legacy 三态证据约束

修订后 legacy 分支：

| 证据状态 | 动作 |
|---|---|
| empty | A2 |
| single | A2 |
| dual | A0 |

反事实测试：

- `legacy_empty` → A2；
- `legacy_single` → A2；
- `legacy_dual` → A0。

Q18 在 baseline evidence 下只有 `FRONTEND_HANDOFF` 一侧目标文档在场，`TECH_SELECTION` 与 `FINAL_SYSTEM_DELIVERY` 未进终 6，因此保守策略判 A2。这是检索缺口，不再用无条件 A0 掩盖。

---

## R2. Current 标题依赖与 entity/fact 相关性

### 2.1 标题与实体拆开

- `title_only` 仅作消融，不再作为 current 证明；
- `entity_match` 只使用 query 与选中 ref 标题/实体特征；
- current fact 必须存在 CURRENT/STABLE 且 entity-match 的选中证据，才判 A0。

### 2.2 反事实测试

| 测试 | 结果 |
|---|---|
| Q1 去掉文档标题点名 | A0，entity-match 命中消息历史 ref |
| Q9 去掉文档标题点名 | A0，entity-match 命中 profile ref |
| Q12 去掉文档标题点名 | A4，选中 refs 缺少 config 实体证据 |
| Q10 点名无关前端文档 | A4，标题不能补救 DB 字段证据不足 |
| Q16 点名无关移动端文档 | A4，标题不能补救 Origin 策略证据不足 |

结论：

- Q1/Q9 证明不点名文档也能做 entity 级当前性判断；
- Q12 仍失败，说明当前 export 的 ref 标题不足以覆盖 config 事实，需要 entity/fact metadata 或更细的 section/text 特征；
- Q10/Q16 证明无关标题负例被正确压回 A4。

### 2.3 保守策略的剩余失败

reference 保守策略剩余两题：

- Q12：current entity 证据不足 → A4（期望 A0）；
- Q18：legacy 单侧证据 → A2（期望 A0）。

这两题是真实的元数据/检索缺口，不再用标题规则补洞。

---

## R3. Machine / Reference 双臂

### 3.1 动作策略总表

| manifest | 变体 | 正确 | A0 | A3 | A4 |
|---|---|---:|---:|---:|---:|
| machine | title_only | 13/18 | 7/7 | 0/5 | 6/6 |
| machine | entity_one_side | 14/18 | 3/7 | 5/5 | 6/6 |
| machine | entity_pair | 13/18 | 3/7 | 4/5 | 6/6 |
| machine | entity_pair_slot | **14/18** | 3/7 | 5/5 | 6/6 |
| reference | title_only | 13/18 | 7/7 | 0/5 | 6/6 |
| reference | entity_one_side | **16/18** | 5/7 | 5/5 | 6/6 |
| reference | entity_pair | 15/18 | 5/7 | 4/5 | 6/6 |
| reference | entity_pair_slot | **16/18** | 5/7 | 5/5 | 6/6 |

### 3.2 Machine UNKNOWN 的影响

machine 臂失败题：

- Q1/Q9/Q12：机器状态 UNKNOWN，无法证明 current → A4；
- Q18：legacy 单侧证据 → A2。

reference 臂失败题：

- Q12：entity 证据不足 → A4；
- Q18：legacy 单侧证据 → A2。

结论：

- reference 包含 `liveness.human_label`，是人工治理标签辅助的离线上界；
- machine 是 runtime-only 臂，不能用 reference 成绩证明生产可观测性；
- 机器 UNKNOWN 会系统性压低 current A0，这是当前元数据缺口，不是策略应掩盖的问题。

---

## R4. A3 动作、pair identity、dual readiness、deliverable 分列

### 4.1 四指标

| manifest / 变体 | A3 action | pair identity | dual ready | A3 deliverable |
|---|---:|---:|---:|---:|
| reference one-side | 1.0 | 1.0 | 0.0 | 0.0 |
| reference pair | 0.8 | 0.4 | 0.0 | 0.0 |
| reference pair+slot | **1.0** | **1.0** | **1.0** | **1.0** |
| machine one-side | 1.0 | 1.0 | 0.0 | 0.0 |
| machine pair | 0.8 | 0.4 | 0.0 | 0.0 |
| machine pair+slot | **1.0** | **1.0** | **1.0** | **1.0** |

### 4.2 字段语义

每条冲突题现在输出：

```text
predicted_action
conflict_pair_identity
conflict_dual_ready
deliverable_action
```

当 `predicted_action=A3` 但 `conflict_dual_ready=false` 时：

```text
deliverable_action = A3_NOT_READY
```

不计入 A3 deliverable accuracy。

### 4.3 逐题结果

- Q3/Q4/Q7/Q14/Q15：one-side 均能识别相关冲突，pair identity 5/5；
- one-side：dual ready 0/5，deliverable 0/5；
- pair+slot：dual ready 5/5，deliverable 5/5；
- Q7：pair+slot 使用正确的 `DATABASE_DESIGN↔白皮书`，不再依赖错误的 `README↔白皮书`。

---

## R5. 候选扩展 no-op 降级

修订结论：

> **当前 admitted export 内，候选阶段扩展没有可测量增量。**

原因：相关 conflict 条目已经在 `q["candidates"]` 中，候选扩展函数没有新增候选。

这**不证明**生产候选阶段不需要扩展。要判断一侧是否在 prefilter/retrieval 阶段被剔除，需要 raw prefilter 前后候选集探针。

在探针就绪前：

- 不宣称候选扩展无用；
- 只保留终排槽位保留作为当前已验证机制；
- 将候选扩展列为生产防漏 guard。

---

## E2. 槽位保留成本与无关保留率

| 指标 | baseline | candidate expansion（admitted-only） | slot reservation |
|---|---:|---:|---:|
| GT | 18/18 | 18/18 | 18/18 |
| current recall | 12/16 | 12/16 | 12/16 |
| stale admission | 24/34 | 24/34 | 26/34 |
| noise | 2 | 2 | 2 |
| selected total | 108 | 108 | 108 |
| conflict pair | 2/5 | 2/5 | 5/5 |
| conflict dual | 0/5 | 0/5 | 5/5 |
| added refs | 0 | 0 | 8 |
| displaced refs | 0 | 0 | 8 |
| displaced GT refs | 0 | 0 | **4** |
| reserved refs | 0 | 0 | 8 |
| reserved ref precision | — | — | **1.0** |
| irrelevant reserved refs | 0 | 0 | **0** |
| relation lookups | 0 | 12 | 12 |

说明：

- 8 条保留 refs 全部来自查询相关 conflict 关系；
- 4 条被挤出的 refs 本身是 GT ref，但对应题目仍有其他 GT ref 在场，因此题级 GT 不变；
- stale admission 增加 2 是冲突双面呈现的预期成本；
- noise 不退化。

---

## E1. 反事实测试清单

| 测试 | 结果 |
|---|---|
| legacy empty | A2 |
| legacy single | A2 |
| legacy dual | A0 |
| current no-title Q1 | A0 |
| current no-title Q9 | A0 |
| current no-title Q12 | A4（剩余缺口） |
| irrelevant title Q10 | A4 |
| irrelevant title Q16 | A4 |
| conflict one-side Q4 | A3 action / A3_NOT_READY |
| relevant+irrelevant conflict Q7 | 正确 pair identity |
| self-conflict single entry Q14 | A3 action / A3_NOT_READY |
| self-conflict slot Q14 | A3 deliverable |

---

## 1. 策略优先级（修订版）

1. conflict_meta + 相关冲突 → A3 action；
2. A3 是否可交付，再看 pair identity + dual ready；
3. current_fact + 无 entity current 证据 → A4；
4. current_fact + 有 entity current 证据 → A0；
5. legacy_compare + 双侧目标文档 → A0；单侧/空 → A2；
6. stable_compare + 双侧文档 → A0；
7. 全 UNKNOWN/意图不明 → A2。

---

## 2. 接受的施工建议

主 session 可纳入 v2 施工契约：

1. conflict-aware 条目级终排槽位保留；
2. A3 action / pair identity / dual readiness / deliverable 分列；
3. shadow 记录 would-be action / would-be evidence；
4. 保持 gov fuse=false、Trust λ=0、cap 20/40；
5. 记录 reserved precision、irrelevant reserved refs、displaced GT refs。

## 3. 暂不纳入

- 不再宣称非泄漏 18/18；
- 不把 title-only 当 current 证明；
- 不把 reference human_label 当 runtime state；
- 不把 one-side A3 当可交付 A3；
- 不宣称候选扩展无用；
- 不扩大 λ、不启用 gov fuse。

## 4. 下一步

1. 补 entity/fact metadata，优先解决 Q12；
2. 补 legacy 双侧检索，解决 Q18；
3. 实现槽位保留 shadow；
4. 增加 raw prefilter 探针；
5. 扩写非元冲突、自冲突单条目、A2、多项目噪声题；
6. 小样本复测通过后再讨论动作层小流量。

## 5. 产物

- `inquiry-results-v2/mechanism-inquiry-results-v2.json`
- `inquiry-results-v2/policy-variants-v2.csv`
- `inquiry-results-v2/retrieval-mechanisms-v2.csv`
- `inquiry-results-v2/counterfactual-tests-v2.json`
- `inquiry-results-v2/analyze_mechanism_v2.py`
- `inquiry-results-v2/run-summary.json`

本次只新增修订产物，未覆盖 v1 或任何题集、seed、manifest、results、生产代码。
