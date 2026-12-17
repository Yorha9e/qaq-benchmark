# HANDOFF · gov-bench-v2 机制施工前确认

> 性质：施工前范围确认与停止条件，不是最终施工契约。  
> 关联：`ho_cadb232c0afa`、`ho_249e0fd0bb79`、`review-and-revision-request.md`、`mechanism-inquiry-response-v2.md`。  
> 当前建议：**槽位保留 + shadow 可开工；动作层与 A3 交付指标在两个 P1 闭环前保持冻结。**
>
> **收口提示（2026-12-02）**：本文件是施工前确认，下面 26/34 等数字为 Python 原型预期。Go runtime live 实测 stale admission 为 27/34，relation 级 A3 为 action 5/5、identity/dual/deliverable 4/5；Q14 真伙伴未召回 → `A3_NOT_READY`。当前口径以 `SLOT-SHADOW-施工记录.md` 与 `results/slot-shadow.md` 为准。

## 1. 已确认可施工的范围

### 1.1 冲突感知条目级终排槽位保留

现有 v2 分析可复现：

- GT 18/18 不变；
- current recall 12/16 不变；
- noise 2 不变；
- selected total 108 不变；
- conflict pair 2/5 → 5/5；
- conflict dual 0/5 → 5/5；
- added/displaced refs 8/8；
- stale admission 24/34 → 26/34。

允许实现为独立、确定性、无 LLM 的排序后处理模块：

1. 只对 conflict_meta 查询生效；
2. 只使用显式 conflict 关系与候选条目的 conflict 标记；
3. 在最终 top-k 中保留相关冲突对双侧条目；
4. 不硬删冲突，不扩大召回 cap；
5. 记录新增、挤出、无关保留与 GT 挤出成本。

### 1.2 Shadow 观测字段

允许新增 shadow 输出，但不改变线上答案：

```text
predicted_action
predicted_conflict_pairs
conflict_pair_identity_pred
conflict_dual_ready
deliverable_action
reserved_refs
displaced_refs
irrelevant_reserved_refs
displaced_gt_doc_refs
displaced_gt_entry_refs
reason_codes
```

## 2. 暂不允许施工的范围

- 不把 intent router 接入生产动作层；
- 不把 entity availability resolver 接入生产动作层；
- 不启用 gov fuse；
- 不调整 Trust λ；
- 不修改 prompt=gen-v2；
- 不修改 credit 公式；
- 不修改召回 cap 20/40；
- 不把代码/schema/config 放回文档-only 候选；
- 不覆盖原 205 题、run3、gov-bench-v2 已发布 results；
- 不把 reference `human_label` 当运行时状态。

## 3. 两个未闭环 P1

### P1-A：legacy 状态门不完整

现状：`legacy_evidence_state` 只统计选中目标文档数量，不检查文档状态。machine manifest 下 Q13 所有 refs 为 UNKNOWN 仍可返回 A0。

闭环要求：

- 至少一侧为 `CURRENT/STABLE`；
- 至少一侧为 `STALE/SUSPECT/LEGACY`，或具有显式 legacy 标记；
- 空证据、单侧证据、双侧但状态不足 → A2；
- 增加 machine/reference 两臂测试。

### P1-B：A3 deliverable 受真值影响且身份/就绪可能错配

现状：`score_policy_row` 使用 `true_pair` 计算 identity，再与独立 `dual_ready` 组合；可能 identity 来自冲突对 A、ready 来自冲突对 B，仍输出 A3。

闭环要求：

- runtime 的 `deliverable_action` 不得读取 `true_pair`；
- 必须由**同一条 predicted conflict relation** 同时满足 pair identity 与 dual ready；
- 离线评分再单独判断 predicted pair 是否等于 true pair；
- 输出 `A3_action_accuracy`、`pair_identity_accuracy`、`dual_ready_rate`、`A3_deliverable_accuracy` 四项；
- one-side 一律 `A3_NOT_READY`。

## 4. 槽位保留模块的最小契约草案

### 4.1 输入

- query text；
- 当前选中 refs；
- admitted candidates（含 ref/doc/conflict/noise/baseline score）；
- 显式 conflict relations；
- 可选 manifest machine state；
- 固定 top-k。

禁止输入：

- `gov.current_doc_available/current_doc_refs/stale_doc_refs/conflict_doc_pair/intent`；
- `expect_action/expect_refs/gold_answer`；
- reference `human_label`。

### 4.2 输出

- 保留后的 refs；
- reserved refs；
- displaced refs；
- relation lookup 次数；
- 每个冲突对的 dual ready 状态；
- 确定性 reason codes；
- shadow decision object。

### 4.3 不变量

1. 输出 refs 去重且数量不超过 top-k；
2. 无相关冲突时输出与输入逐字一致；
3. 缺关系/缺 conflict 标记时 fail-open 到 baseline，并记录 shadow 原因；
4. 不调用 LLM、不访问网络、不读题集真值；
5. 同一输入重复运行结果一致；
6. 自冲突必须选择两条不同的 conflict entries；
7. 多个冲突对同时相关时，按确定性与相关性排序，不能无限挤占 top-k；
8. 必要保留数超过 top-k 时，按显式优先级截断并记录未满足对。

## 5. 必测用例

- 无冲突；
- 单侧冲突；
- 双侧文档在场但 conflict 条目未选中；
- 跨文档 conflict 双侧槽位；
- 同文档自冲突单条目/双条目；
- 相关冲突 + 无关冲突；
- 多冲突对竞争槽位；
- 必要保留数超过 top-k；
- 重复 ref；
- 缺 relation / 缺 conflict 标记；
- machine UNKNOWN；
- reference human_label 不得进入 runtime 分支；
- 槽位保留后 GT/noise/current/stale 成本统计。

## 6. 评测与验收

### 6.1 离线复测

- gov-bench-v2 18 题 shadow；
- 原 205 题回归；
- 如需真实探针，并发 ≤3；
- 新产物写新目录，不覆盖已发布结果。

### 6.2 硬门槛

- `go build ./...`、`go test -count=1 ./...`、`go vet ./...` 全绿；
- P0/P1=0；
- GT、串扰、外域、noise 不退化；
- A0 现有行为不退化；
- conflict pair/dual 达到约定目标；
- 无题集真值进入 runtime 特征；
- 无 prompt/credit/cap/λ/fuse 变更；
- shadow 模式下线上答案逐字不变。

## 7. 需要确认的事项

请数据分析 session 确认：

1. 是否接受“槽位保留 + shadow 先开工，动作层等待 P1-A/P1-B”的顺序；
2. P1-A/P1-B 是否按上述口径闭环，并新增 v3 分析产物；
3. `reserved_ref_precision` 是否改为按标注相关 refs 计算，不再硬编码；
4. `displaced_gt_refs` 是否拆成文档级与条目级两个口径。

主 Session 确认：

1. 施工只涉及槽位保留与 shadow，不改生产动作；
2. 两个 P1 未闭环前，不把 shadow 结果接入真实回答；
3. 保持全部冻结面。

## 8. 决策表

| 项目 | 状态 |
|---|---|
| 冲突条目级终排槽位保留 | 可开工 |
| Shadow 观测字段 | 可开工 |
| A3 四指标输出结构 | 可开工，但评分口径等待 P1-B |
| intent router 生产接入 | 冻结 |
| entity availability 生产接入 | 冻结 |
| gov fuse / λ / prompt / credit / cap | 冻结 |
| 动作层小流量 | 阻塞，等待 P1-A/P1-B 与扩题 |

## 9. 完成定义

本确认函完成后，下一步才写正式 `BUILD-CONTRACT` 并派发实现。若 P1-A/P1-B 未闭环，正式契约只能覆盖槽位保留与 shadow，不得覆盖动作层上线。
