# gen-v3 入口计划

> generated_at：2026-12-02T13:00:18Z  
> 状态：entry gates verified / gen-v3 experiment completed-fail, rolled back to gen-v2  
> 结果：`qaq-agent/bench-results/gen-v3/FINAL-REPORT.md`  
> 关联：`ho_99905ca54931`、`未决问题-gen-v3入口-2026-12-02.md`

## 1. 入口条件

gen-v3 开始前必须全部满足：

- [x] A0/A3/A4 字段语义冻结，并输出 per-class precision/recall 与混淆矩阵正确数。
- [x] baseline/candidate 两臂来自真实 benchmark 运行，带 run_id/generated_at/来源。
- [x] 完成一次 gate fail live demo：candidate 退化 → fail → shadow 不推进 → runtime 不变。
- [x] 反馈场景 benchmark 覆盖五类反馈与 scope/版本/幂等/STALE_BINDING/rollback/replay。
- [x] 205 + gov-bench-v2 全量回归通过。

## 2. gen-v3 实验边界

只允许改变：

- prompt 版本与生成约束；
- 答案组织、引用表述、current/stale 措辞；
- 必要的生成后处理与引用回验。

继续冻结：

- 治理信号与冲突 preserve/A3；
- credit 公式；
- 召回 cap 20/40；
- 路由轴；
- Trust λ=0；
- gov fuse=false；
- 反馈 shadow `applied_to_runtime=false`；
- 文档-only 候选。

## 3. 对照设计

- baseline：prompt=`gen-v2`，同一题集、同一检索/治理/credit 配置。
- candidate：prompt=`gen-v3`，只改生成侧。
- 205 题：全量 enhanced，Mode A/Mode B 分路径。
- gov-bench-v2：18 题动作与 slot shadow。
- 反馈场景集：验证 gate 与审计闭环。

## 4. 重点指标

- B5：引了还错；
- 在场未用；
- A3 双面正确率与 pair identity；
- A4 拒答正确率与缺口登记；
- 被挤出 GT 的答案支撑；
- current/stale 表述准确性；
- 引用准确率；
- 答案支撑度；
- per-class precision/recall/confusion matrix；
- GT、串扰、外域、noise、延迟、token 护栏。

## 5. 工作包

| WP | 内容 | 归属 | 依赖 |
|---|---|---|---|
| G0 | 指标语义与真实两臂导出 | 主 session + 数据分析 | 无 |
| G1 | gate fail live demo | 主 session | G0 |
| G2 | 反馈场景 benchmark | 数据分析 + 主 session | G0 |
| G3 | 205 + gov-bench 回归 | 主 session | G0–G2 |
| G4 | gen-v3 prompt 契约与题集 | 主 session | G3 |
| G5 | gen-v3 对照实验与审查 | 主 session + critic/reviewer | G4 |

## 6. 停止条件

- 任一入口门槛未完成；
- baseline/candidate 不是同题同配置；
- 生成侧改动扩散到治理/credit/召回/路由；
- GT、串扰、外域、noise、A0 出现不可接受退化；
- 负结果无法回滚或缺少审计证据。

## 7. 产物

- `阶段总结-反馈闭环收口与gen-v3入口-2026-12-02.md`
- `gov-bench-v2/未决问题-gen-v3入口-2026-12-02.md`
- `gov-bench-v2/FEEDBACK-SHADOW-施工记录.md`
- `gov-bench-v2/results/feedback-shadow-demo/`
- `gov-bench-v2/results/feedback-shadow-regression/`
- `qaq-agent/bench-results/feedback-shadow-regression/`
