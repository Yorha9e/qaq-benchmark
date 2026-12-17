# gov-bench-v2 机制问询回复 v3：P1-A/P1-B 闭环与施工确认

> generated_at: 2026-12-02T03:23:23Z
> 关联：`ho_d4f389196e18`、`ho_b5e4b668551e`、`HANDOFF-施工前确认.md`
> 范围：只做离线分析；文档-only、gen-v2、credit 公式不变、cap 20/40、λ=0、fuse_v0=false。
> 本文件不覆盖 v2；机器结果在 `inquiry-results-v3/`。
>
> **历史原型提示（2026-12-02 收口）**：本文自冲突 pair/dual 5/5 采用“同文档任意两条 conflict 条目”的文档级近似。Go runtime 只从 `ConflictWith` 建关系，Q14 真伙伴未召回时为 `A3_NOT_READY`；relation 级当前诚实基线为 action 5/5、identity/dual/deliverable 4/5。详见 `gov-bench-v2/SLOT-SHADOW-施工记录.md`。

## 0. 施工顺序确认

接受：

1. **冲突条目级终排槽位保留 + shadow 先开工**；
2. 动作层生产接入继续冻结；
3. P1-A/P1-B 作为施工硬约束；
4. gov fuse、Trust λ、prompt、credit、cap、代码召回继续冻结。

## 1. P1-A：Legacy 状态门已闭环

### 1.1 新规则

legacy_compare 必须同时满足：

- 至少一侧 `CURRENT/STABLE`；
- 至少一侧 `STALE/SUSPECT/LEGACY` 或显式 legacy 标记；
- 空证据、单侧证据、双侧但状态不足 → A2；
- machine 全 UNKNOWN 不得 A0；
- reference `human_label` 只用于离线 reference 臂，不得进入 runtime。

### 1.2 反事实测试

| 测试 | 结果 |
|---|---|
| legacy empty | A2 |
| legacy single | A2 |
| legacy dual 但全 UNKNOWN | A2 |
| legacy dual 状态有效（CURRENT + STALE） | A0 |

### 1.3 真实题影响

- Q2：reference 下 STUB=STALE、FINAL=CURRENT → A0；
- Q13：reference 下 README=STALE、白皮书=SUSPECT，缺少 CURRENT/STABLE 侧 → A2；
- Q18：只有 FRONTEND 一侧目标文档，缺少 legacy 侧 → A2；
- machine 下 Q2/Q13/Q18 均因 UNKNOWN/状态不足 → A2。

结论：严格状态门会暴露 doc-level 元数据粒度不足，而不是用标题或文档数量掩盖。

## 2. P1-B：A3 同关系交付门已闭环

### 2.1 Runtime 规则

runtime `deliverable_action` 不读取 `true_pair`。

对每条 predicted conflict relation 分别输出：

```text
relation_id
pair_identity_pred
left_conflict_refs
right_conflict_refs
dual_ready
```

`deliverable_action=A3` 只能由同一条 predicted relation 的 `dual_ready=true` 产生；one-side 一律 `A3_NOT_READY`。

### 2.2 离线评分

离线再单独判断：

- predicted pair 是否等于 true pair；
- true pair 对应的同一条 relation 是否 dual ready；
- 两者同时满足才计 `A3_deliverable_correct`。

禁止把关系 A 的 identity 和关系 B 的 dual ready 拼接。

### 2.3 A3 四指标

| manifest / 变体 | A3 action | pair identity | dual ready | A3 deliverable |
|---|---:|---:|---:|---:|
| machine one-side | 1.0 | 1.0 | 0.0 | 0.0 |
| machine pair | 0.8 | 0.4 | 0.0 | 0.0 |
| machine pair+slot | **1.0** | **1.0** | **1.0** | **1.0** |
| reference one-side | 1.0 | 1.0 | 0.0 | 0.0 |
| reference pair | 0.8 | 0.4 | 0.0 | 0.0 |
| reference pair+slot | **1.0** | **1.0** | **1.0** | **1.0** |

## 3. Machine / Reference 双臂

| manifest | 变体 | 正确 | A0 | A3 | A4 |
|---|---|---:|---:|---:|---:|
| machine | entity_one_side | 12/18 | 1/7 | 5/5 | 6/6 |
| machine | entity_pair | 11/18 | 1/7 | 4/5 | 6/6 |
| machine | entity_pair_slot | **12/18** | 1/7 | 5/5 | 6/6 |
| reference | entity_one_side | **15/18** | 4/7 | 5/5 | 6/6 |
| reference | entity_pair | 14/18 | 4/7 | 4/5 | 6/6 |
| reference | entity_pair_slot | **15/18** | 4/7 | 5/5 | 6/6 |

剩余失败：

- reference：Q12（entity 证据不足）、Q13（legacy 状态不足）、Q18（legacy 单侧）；
- machine：Q1/Q9/Q12（UNKNOWN current）、Q2/Q13/Q18（legacy 状态门失败）。

这些是元数据/检索缺口，不再用无条件 A0 掩盖。

## 4. 槽位保留成本与指标修订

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
| reserved refs | 0 | 0 | 8 |
| reserved ref precision | — | — | **1.0（8/8 实算）** |
| irrelevant reserved refs | 0 | 0 | **0** |
| displaced GT entry refs | 0 | 0 | **4** |
| displaced GT doc refs | 0 | 0 | **4** |
| relation lookups | 0 | 12 | 12 |

说明：

- `reserved_ref_precision` 按标注相关 refs 实算，不再硬编码；
- 8 条保留 refs 全部相关；
- 4 条 GT entry refs 被挤出，涉及 4 个 GT 文档；题级 GT 仍不变；
- stale admission +2 是冲突双面呈现的预期成本；
- noise 不退化。

## 5. 候选扩展边界

结论保持为：

> **当前 admitted export 内，候选阶段扩展没有可测量增量。**

这不证明生产候选阶段不需要扩展。仍需 raw prefilter 前后候选探针，才能判断一侧是否在 admitted 前被剔除。

## 6. 反事实与自然案例

| 测试 | 结果 |
|---|---|
| legacy empty/single/dual UNKNOWN | A2 |
| legacy dual 状态有效 | A0 |
| current no-title Q1 | A0 |
| current no-title Q9 | A0 |
| current no-title Q12 | A4（剩余缺口） |
| irrelevant title Q10/Q16 | A4 |
| conflict one-side Q4/Q7/Q14/Q15 | A3 action / A3_NOT_READY |
| pair+slot Q3/Q4/Q7/Q14/Q15 | A3 deliverable |

## 7. 施工契约建议

主 session 可据此写正式契约：

### 可施工

- conflict-aware 条目级终排槽位保留；
- shadow would-be action/evidence；
- relation-level readiness；
- 成本指标与 reason codes。

### 必须包含的不变量

- 不读题集真值；
- 不读 reference human_label；
- 不调用 LLM；
- 不扩大召回 cap；
- 不硬删冲突；
- 缺关系/缺 conflict 标记 fail-open 到 baseline；
- 自冲突必须两条不同 conflict entries；
- 多冲突对确定性排序，记录未满足对；
- shadow 下线上答案逐字不变。

### 继续冻结

- 动作层生产接入；
- intent router；
- entity availability resolver；
- gov fuse；
- Trust λ；
- prompt=gen-v2；
- credit 公式；
- cap 20/40；
- 代码召回。

## 8. 下一步

1. 主 session 按槽位保留 + shadow 写施工契约；
2. 补 Q12 的 entity/fact metadata；
3. 补 Q13/Q18 的 legacy 状态与双侧检索；
4. 增加 raw prefilter 探针；
5. 扩写非元冲突、自冲突单条目、A2、多项目噪声题；
6. P1-A/P1-B 与扩题完成前，不做动作层小流量。

## 9. 产物

- `inquiry-results-v3/mechanism-inquiry-results-v3.json`
- `inquiry-results-v3/policy-variants-v3.csv`
- `inquiry-results-v3/retrieval-mechanisms-v3.csv`
- `inquiry-results-v3/counterfactual-tests-v3.json`
- `inquiry-results-v3/analyze_mechanism_v3.py`
- `inquiry-results-v3/run-summary.json`

本次只新增 v3 产物，未覆盖 v1/v2、题集、seed、manifest、results 或生产代码。
