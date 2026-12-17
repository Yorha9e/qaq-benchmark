# Handoff · gov-bench-v1 数据分析 session

- 生成时间：`2026-12-01T15:38:48Z`
- 主报告：`report.md`
- 机器摘要：`results/final-summary.json`
- 逐题数据：`results/per-question-metrics.csv`（238 行 = 2 manifest × 17 题 × 7 arm）
- 完整候选/选中 refs：`results/per-question-export.json`
- 分组指标：`results/analysis-summary.json`
- 契约自检：`results/contract-self-check.json`

## 范围纠正（`ho_689fd66ddab7`）

实际知识库不含代码。v1 为验证文档漂移，把代码/schema/config 作为当前事实源放进候选；因此 C1/C2 代码召回失败、λ>0 挤压 NOT_COVERED 代码证据，只能解释为 v1 实验设置下的 coverage cohort 现象，**不能直接视为产品缺陷或外推文档-only 场景**。v2 应改为文档-only，代码仅作离线 ground truth。

## 首要结论

- **三个 score_mode 分开**：baseline（credit fuse，无门）/ gated_baseline（credit fuse + 门）/ λ（门 + V0 公式）。reference current-intent stale admission 5/7 →（资格门）4/7 →（公式切换）3/7；current-intent current ref recall 持平 7/13，总体 17/33→18/33。
- machine λ 各点无差异（门在 machine 口径下无事可做）。
- reference λ=0.2 current ref recall 6/13、noise 4；λ=0.8 current GT 0/7、current ref recall 0/13。**在 v1 代码候选设置下**高 λ 挤压代码证据；不能直接外推文档-only 产品。
- **A3 就绪度只看 pair/dual**：machine pair 0/5→0/5→2/5→2/5→2/5→2/5→2/5；reference pair 0/5→0/5→2/5→1/5→1/5→0/5→0/5；reference dual 在 λ≥0.4 掉到 0/2。全局冲突命中率**不能**当冲突暴露用。
- 门控边界：7 道 current-intent 只有 C1/C6 可门控；stale admission 可达区间 [3/7, 5/7]。
- entry/doc 硬删分别丢 13/31 个 GT 证据实例；doc 硬删 λ=0.8 GT 9/17。
- built-in 串扰/外域 100% 是路径域伪影；按 project_id 为 0/102。
- alias：53 条（跨文件 24），候选 alias=true 32/419；family 口径题级 GT 不变但 ref 级被抬高 → 正文用严格路径 GT。

## 建议下一步

1. **先做 gov-bench-v2 文档-only**：代码只作离线 ground truth，不进入候选；当前证据来自最新文档、发布说明、ADR、迁移文档、API 文档。
2. 将 conflict pair/dual-sided 作为 A3 就绪度指标，而非全局冲突命中率。
3. 指标改为 `current_doc_available`、`stale_doc_admission`、`abstention_correctness`、`conflict_doc_pair/dual`；Trust 保持 λ=0。
4. 若要检验 CONFLICT/SUSPECT 分支，需要能让 preserve 下 effective liveness 不被条目 status 覆盖的实验设计。
5. 保持 17 题小样本边界（pool_cap=40 只覆盖全库 ~11%）；不要与 205 题 regression baseline 混算。

## 验证说明

- `go build ./...`、`go test -count=1 ./...`、`go vet ./...` 均通过；并发锁测试额外重复 50 次通过，权限重试分支有定向单测。
- 逐题导出只在 overlay 下编译（`tools/gov-bench-overlay.json`），普通 go test 不收录。
- 验证期间修复 `internal/gov/lock.go` 的 Windows 瞬时 Access denied 重试；未改变锁语义。
