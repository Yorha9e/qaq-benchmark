# gen-v3 收尾清单

> generated_at：2026-12-03T02:22:08Z  
> 状态：**已收尾，候选判负，默认保持 gen-v2**

## 1. 默认版本与冻结面

- [x] `config.toml` 默认 `[prompt] gen_version = "gen-v2"`。
- [x] `config-bench.toml` 默认 `[prompt] gen_version = "gen-v2"`。
- [x] `config-gen-v3.toml` 仅作候选实验配置，不进入默认路径。
- [x] `[beta] enable=false`、`fuse_v0=false`、Trust λ=0。
- [x] shadow/feedback shadow 未接入 runtime 答案路径。
- [x] credit、cap 20/40、路由轴、文档-only 范围未改。

## 2. 产物完整性

- [x] `FINAL-REPORT.md`、`summary.json`、`analysis-modeA.json`、`analysis-modeB.json` 存在且非空。
- [x] Mode A/Mode B 各 205 行，全部 `prompt_version=gen-v3`。
- [x] run_id 分别为 `gen-v3-modeA-r2`、`gen-v3-modeB-r2`。
- [x] 官方 metrics 与配对分析同源对齐。
- [x] 首次旧二进制误运行已移入 `invalid-old-binary/`，明确作废，不参与判定。
- [x] 原始 baseline/run3 与候选结果哈希已记录，未覆盖。

结果文件 SHA-256：

```text
gen-v3/full-enhanced-modeA.jsonl  9682efb79e60b0bee06323d67498cbe2bdf7fca95fa25fb973a48bd19c539ad8
gen-v3/full-enhanced-modeB.jsonl  bf956da35bb0e1f0ae747a40aaf0dc069431e27552349182c5633bba5f897f95
```

## 3. 最终门禁

- [x] `go build ./...`
- [x] `go test -count=1 ./...`
- [x] `go vet ./...`
- [x] `go test -race -count=1 ./...`
- [x] `python -B bench-results/analysis/test_gen_v3_pairwise.py`：93/93 通过
- [x] code-critic 最终 clean，0 findings

## 4. 结论与归因

- [x] 两模式主判据均失败。
- [x] machine_ok、ref_strict、B5、在场未用、total token、Mode B latency p95 等护栏退化。
- [x] 归因确认：不是治理字段进入 runtime，而是完整 Evidence Ledger 的位置与粒度失败。
- [x] 证据可审计性由 SourceRef、credit_notes、slot shadow、feedback shadow、regression gate、audit replay 承担。
- [x] 不再重试完整逐条 ledger；默认保持 gen-v2。

## 5. 文档同步

- [x] `BUILD-CONTRACT-GEN-V3.md` 状态改为已判负回滚。
- [x] `FINAL-REPORT.md` 增加归因确认与 judge 噪声边界。
- [x] `交付叙事-文档治理聚合问答Agent.md` 写入负结果。
- [x] `失败案例-文档治理聚合问答Agent-2026-12-01.md` 新增案例三。
- [x] 阶段总结、全局交接、v2 聚焦索引、数据分析索引、过程文档 §33 已同步。

## 6. 后续

- 当前转入交付收尾：视频、主交付文档、公开仓库脱敏、提交前一致性检查。
- 自动动作层、gov fuse、Trust λ、credit、cap、路由继续冻结。
- 若仍有余量，只允许更小单轴 prompt 改动，并先补 current/stale 与答案支撑度评测。
