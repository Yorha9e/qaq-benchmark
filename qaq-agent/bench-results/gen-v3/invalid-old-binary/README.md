# Invalid gen-v3 run (old binary)

> 状态：作废，不参与判定

首次 gen-v3 Mode A 使用了入口回归阶段构建的旧 `qaq-bench.exe`。该二进制早于 `[prompt] gen_version` 实现，忽略 gen-v3 配置并继续运行 gen-v2；结果行没有 `prompt_version`，官方 gate 导出以 strict 模式拒绝。

处置：
- 停止后续 Mode B；
- 将旧 Mode A 结果与分析移入本目录；
- 用最新二进制先跑 1 题 smoke，确认 `prompt_version=gen-v3`；
- 重新运行 Mode A/Mode B，run-id 使用 `gen-v3-modeA-r2` / `gen-v3-modeB-r2`。

本目录仅保留故障审计，不得作为 gen-v3 效果证据。

## 作废说明（2026-12-03，gen-v3 分析复审 R6）

`analysis-modeA.json` 的 `candidate_path` 原本写的是
`bench-results\gen-v3\gen-v3\full-enhanced-modeA.jsonl` —— 那是**后来重跑的合规 r2 结果**，
不是本目录这次作废运行的结果文件。审计者若照着该路径取数，会把 r2 误读成作废运行的证据
（或反过来把作废运行的数字当成 r2 的数字）。

处置：
- `candidate_path` 已改为本次作废运行自己的结果文件
  `bench-results\gen-v3\invalid-old-binary\full-enhanced-modeA.jsonl`；
- 同文件新增 `_void` 块（status=VOID / void=true / do_not_use_as_evidence=true），
  写明作废原因、旧值新值、被取代的报告位置与阅读指引；
- `decision` 块补一句「该 verdict 来自作废运行，不构成 gen-v3 的判定」。

合规 r2 运行的现行分析在 `bench-results/gen-v3/`：`analysis-modeA.json`、
`analysis-modeB.json`、`summary.json`，与本目录无关。
分析脚本 `bench-results/analysis/gen_v3_pairwise.py` 读到本目录会直接拒绝出报告。
