# Handoff · gov-bench-v2 数据分析 session

- 生成时间：`2026-12-01T17:11:36Z`
- 主报告：`report.md`
- 机器摘要：`results/final-summary.json`
- 逐题明细：`results/per-question-details.md`、`results/per-question-metrics.csv`
- 完整零 LLM 候选/选中 refs：`results/per-question-export.json`
- 动作探针：`results/action-probe.jsonl`、`results/action-probe-summary.json`
- 策略对照：`results/policy-vs-baseline.json`
- 契约自检：`results/contract-self-check.json`
- 最终审查：code-critic 三轮闭环，**P0/P1/P2=0**；`results/final-validation.json` **345 项全绿**。

> 按用户要求，本文件只生成不发送；由父 agent 统一发 handoff。

## 范围

- 文档-only：15 篇 Markdown，0 代码/schema/config 进候选；代码只作 offline truth。
- 18 题 = current 3 / legacy 3 / conflict 5 / abstain 6 / stable 1；current_doc_available 9 true / 9 false。
- qaqd 8098：257 entries / 257 chunks / 31 relations（23 alias + 8 conflict）；重开与重复 seed 幂等。
- corpus 为 internal-only，不外发。

## 首要结论

- 零 LLM 三臂 machine/reference 选中集合完全相同；reference preserve 下 effective liveness 为 CURRENT 419 / STABLE 8（STALE 0），drop reason 全空。
- **STALE drop 分支 0 次执行 = 未检验**：current-intent stale admission 3/3 不能读作「已拦住」。
- **known_stable_hits = 0/1**：已知 STABLE 文档的机器可判定性本轮未成立。
- conflict 双面：文档级 pair 1/4（λ=0 3/4）；条目级 dual 0/4（λ=0 2/4）。
- baseline enhanced 动作探针：动作分布 {"A0": 17, "A3": 1}；A4 0/6、A3 0/5、A0 7/7、总准确率 7/18。
- 离线**可观测**策略 8/18（旧口径真值查表改名为 oracle 上界 18/18，不是策略模拟）。

## 下一步建议

1. 拆开 liveness/suspect/conflict 与 drop policy，preserve 不应抹掉状态。
2. 做冲突感知双面检索/槽位保留，以条目级 dual 验收，不看全局 conflict 命中。
3. 为 current doc 增加路径/实体/标题精确通道（Q9 的最终交付文档仍未被召回）。
4. 把可用性/冲突元数据接入动作层前，先扩大样本并保持 gov fuse 关闭做对照。
5. Trust 继续 λ=0；不要扫描 λ>0，也不要把代码证据重新放回文档-only 候选。

## 验证

- `go build ./...`、`go test -count=1 ./...`、`go vet ./...` 全绿；overlay 导出通过。
- 原 205 题与 full-*.jsonl SHA-256 未变；v1 corpus 未修改。
