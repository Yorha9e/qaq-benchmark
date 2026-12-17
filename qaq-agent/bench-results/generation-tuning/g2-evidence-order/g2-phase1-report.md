# G2 Phase 1 结果：停止，不进入 Phase 2

> 状态：**`stopped_phase1`**  
> 决定：保持 `fuse_desc` / gen-v2 默认；G2 两个候选均不作为上线方案。

## 1. 运行有效性

- r1 因本地 LLM 上游 51142 拒绝连接作废，保留在 `g2-phase1-invalid.md`。
- r2 六组均 `error=0`、`length=0`、`judge missing=0`、`judge error=0`。
- 三臂证据 SourceRef 多重集、action、answer_credit 完全一致。
- 205 题使用 Mode A；gov 6 题顺序在三臂下均未变化。

## 2. 顺序效果分母

| 候选 | 205 实际重排 | gov 实际重排 | 判定 |
|---|---:|---:|---|
| status_grouped | 0/18 | 0/6 | no-effect，排除效果比较 |
| domain_grouped | 10/18 | 0/6 | 只比较 205 的 10 条重排序题 |

## 3. 确定性主判据（10 条实际重排序题）

| 指标 | fuse_desc | domain_grouped | 变化 |
|---|---:|---:|---|
| ref_strict | 4/10 | 4/10 | 无变化 |
| crosstalk questions | 6/10 | 5/10 | 改善 1 |
| crosstalk citations | 32 | 31 | 改善 1 |
| IPU | 0 | 0 | 无变化 |
| B5 | 4/10 | 4/10 | 无变化 |
| action_correct | 7/10 | 7/10 | 1 win / 1 loss |

只有一个主判据改善，未达到“至少两个主判据改善”的 Phase 2 门槛。

## 4. judge-v3 内容轴（同一批 10 条）

| 指标 | fuse_desc | domain_grouped | 变化 |
|---|---:|---:|---|
| supported_extra claims | 103 | 72 | **下降 31（-30.1%）** |
| unsupported_extra claims | 2 | 0 | 下降 2 |
| unverifiable_extra claims | 2 | 0 | 下降 2 |
| arbitration rows | 2 | 0 | 下降 2 |
| content_correct | 4/10 | 5/10 | 改善 1 |

domain_grouped 降低了 unsupported/arbitration，但**证据支持细节大量删除**，触发“正确证据支持细节被删除”停止条件。

## 5. 其他观察

- gov 样本三臂顺序均未变化，任何答案/评分差异都是模型噪声，不能作为顺序效果。
- gov crosstalk=100% 是 Mode A 全域检索与 gov 域标注口径问题，不作为 G2 串扰证据。
- 样本中 expect_action=A3 的 205 题实际路由为 A0，未形成 A3 模板动作对照；代码级不变量测试已覆盖 A3/A2/A4 模板不适用顺序。

## 6. 结论

- `status_grouped`：no-effect。
- `domain_grouped`：主判据改善不足 + supported detail retention 退化，判负。
- 不进入 Phase 2，不跑全量回归。
- 保留 r1 invalid、r2 结果、trace、sidecar 与 judge-v3 报告。
- 默认 `fuse_desc` / gen-v2 保持不变。
