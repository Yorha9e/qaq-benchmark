# gov-bench-v2 · 冲突槽位保留与 Shadow 施工记录

> 时间：2026-12-02  
> 契约：`qaq-agent/BUILD-CONTRACT-SLOT-SHADOW.md`  
> 状态：实现、18 题 live 验收、205 题零 LLM evidence replay 均完成；复核与既有归档逐项一致。

## 1. 目标与边界

实现确定性的冲突条目级终排槽位保留，并以 shadow 方式观测：

- 不改变线上答案、action、evidence、credit 或 prompt；
- 不接生产动作层；
- 不启用 gov fuse；
- Trust 保持 λ=0；
- prompt=gen-v2、credit 公式、cap 20/40、路由轴冻结；
- 文档-only，代码/schema/config 不进候选；
- 不覆盖原 205 题、run3、gov-bench-v2 已发布 results。

## 2. 实现落点

### 生产代码

- `qaq-agent/internal/slots/slots.go`：纯函数槽位保留与 relation-level readiness。
- `qaq-agent/internal/slots/slots_test.go`：31 个用例，覆盖无冲突、单侧、自冲突、多关系竞争、required>topK、重复 ref、缺关系/标记、多 EntryIDs、无关侧排除、模板回声等。
- `qaq-agent/internal/config/config.go`：新增 `[shadow] enable=false`。
- `qaq-agent/internal/pipeline/pipeline.go`：完整排序候选上计算 shadow；只写 `TurnResult.Shadow` 与 `slot_shadow` trace；补检索轮同步更新 shadow。
- `qaq-agent/internal/pipeline/shadow_test.go`：shadow off/on 的 answer/action/evidence/credit/conflict/citations 与 LLM prompt body 逐字一致。
- `qaq-agent/config.toml`、`config-bench.toml`：增加注释掉的 shadow 配置说明。
- `qaq-agent/README.md`：§4.2 第 18 条记录计数、相关性、保留与诚实基线口径。

### 离线验收

- `gov-bench-v2/tools/gov_bench_v2_slots_test.go`：live overlay + offline replay + 硬指标断言。
- `gov-bench-v2/tools/overlay_check.py`：可重复的 overlay build/vet/short-test 校验。
- `gov-bench-v2/tools/gov-bench-overlay.json`：纳入新 overlay 测试。
- `gov-bench-v2/tools/final_validate.py`：加强 overlay 不得进入生产目录的断言。

## 3. 关键实现口径

1. **关系只来自 `ConflictWith`**：伙伴不在 admitted pool 时记 `partner_not_admitted`，不伪造关系。
2. **自冲突不伪造**：同文档内两条各自与别的文档冲突的条目，不能被配成自冲突。
3. **无关侧三处排除**：required、fill、baseline fallback 都不会把词面无关的冲突伙伴塞入保留集。
4. **计数统一 distinct ref**：`BaselineRefs` 为比较口径，`RawBaselineRefs` 仅记账。
5. **相关性纯运行时**：query 与 candidate ref/text 的强标识符、中文短语、主题词、前缀命中；模板措辞排除集由模板短语分词生成。
6. **A3 分四指标**：action、pair identity、dual ready、same-relation deliverable；runtime deliverable 不读 true pair。
7. **离线真值隔离**：`expect_refs`、`gov.conflict_doc_pair`、语料 conflict entry 对只在评分层读取。

## 4. 18 题 live 验收

产物：

- `gov-bench-v2/results/per-question-export-slots.json`
- `gov-bench-v2/results/slot-shadow.json`
- `gov-bench-v2/results/slot-shadow.md`

三个 run（machine:preserve / reference:preserve / reference_doc_scope:doc）结果一致：

| 指标 | baseline | slot |
|---|---:|---:|
| GT | 18/18 | 18/18 |
| current recall | 12/16 | 12/16 |
| stale admission | 24/34 | 27/34 |
| noise | 2 | 2 |
| selected total | 108 | 108 |
| conflict pair | 2/5 | 5/5 |
| conflict dual | 0/5 | 5/5 |
| added / displaced refs | 0 / 0 | 8 / 8 |
| reserved precision | — | 1.000 |
| irrelevant reserved | 0 | 0 |
| displaced GT doc / entry | 0 / 0 | 3 / 5 |

A3 四指标（每个 run）：

- action：**5/5**
- pair identity：**4/5**
- dual ready：**4/5**
- same-relation deliverable：**4/5**

### Q14 诚实边界

Q14 的真冲突伙伴（白皮书 §6.1 WAL 条目）未进入 admitted pool：

- `predicted_action=A3`
- `deliverable_action=A3_NOT_READY`
- `pair_identity=false`
- `dual_ready=false`
- `true_conflict_pair_admitted=false`

Python 原型对自冲突取“同文档任意两条 conflict 条目”，只能作为文档级近似，不能作为 relation 级 5/5 的可交付证据。本轮已删除为刷 Q14 而引入的文档级伪造关系。

## 5. 审查闭环

- long-coder 实现；
- code-critic 首轮：P0=0、P1=1、P2=9；
- code-reviewer 修复 F1–F10；
- code-critic 复审：F1–F10 闭环，剩余 P2；
- code-reviewer 修复 N1/N2/N3/N5；
- code-critic 终审：发现伪造同文档冲突关系 P1；
- code-reviewer 删除伪造关系，Q14 诚实回落 4/5；
- code-critic 再审：发现离线逐题守卫未执行 P1；
- 主 Session 补 `replay.Questions`，修复契约旧数字；
- code-critic 最终结论：**CLEAN，P0/P1/P2=0**。

## 6. 门禁

已通过：

- `go build ./...`
- `go test -count=1 ./...`
- `go vet ./...`
- `go test -race -count=1 ./internal/slots ./internal/pipeline`
- `overlay_check.py` build/vet/short-test
- 18 题 live overlay 与离线 replay 硬指标断言
- 205 题 Mode A / Mode B、legacy / beta 零 LLM evidence replay

205 题 replay 结果与既有资格门归档**逐项一致**，无新增回归：

| 归档 | gate | matched | mismatched | skipped |
|---|---|---:|---:|---:|
| Mode A | legacy | 193/205 | 12 | 0 |
| Mode A | beta | 77/205 | 128 | 0 |
| Mode B | legacy | 129/205 | 40 | 36 |
| Mode B | beta | 147/205 | 22 | 36 |

差异均来自既有的 runner=legacy / pipeline=beta 混合口径，不是 slot shadow 引入。输出：`qaq-agent/bench-results/slot-shadow-regression/`。

## 7. 下一步

1. 本施工记录已加入 `HANDOFF-QAQ-v2打磨与上线.md` 与全局交接索引；
2. Q14 口径修正已发数据分析 session：`ho_7efc4a9b658b`；
3. 动作层继续保持冻结；
4. 后续优先补 Q14 真伙伴召回、Q12 entity metadata、Q13/Q18 legacy 双侧证据；
5. 扩写非元冲突、自冲突单条目、A2、多项目噪声题后再评估动作层小流量。
