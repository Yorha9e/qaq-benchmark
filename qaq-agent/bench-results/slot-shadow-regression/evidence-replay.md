## §8 证据集级重放（当前检索 + 当前资格门 vs 归档）

### bench-results/full-enhanced-modeA.jsonl · gate=legacy
- rows=205，证据集逐行一致=193，不一致=12，跳过=0
- 差异形态：swap=10, missing_only=2
- 缺失 source_ref 的在库校验：共 12 条，仍在库 12 条，已不在库 0 条
- 按题面域数量分组的一致率：none=33/36, single=120/128, multi=40/41（none=无域，依赖 LLM 路由，已跳过；single=Mode B 单域，生产走 pipeline）

### bench-results/full-enhanced-modeA.jsonl · gate=beta
- rows=205，证据集逐行一致=77，不一致=128，跳过=0
- 差异形态：swap=80, extra_only=24, mixed=24
- 缺失 source_ref 的在库校验：共 130 条，仍在库 130 条，已不在库 0 条
- 按题面域数量分组的一致率：none=15/36, single=48/128, multi=14/41（none=无域，依赖 LLM 路由，已跳过；single=Mode B 单域，生产走 pipeline）

### bench-results/full-enhanced-modeB.jsonl · gate=legacy
- rows=205，证据集逐行一致=129，不一致=40，跳过=36
- 差异形态：swap=10, missing_only=29, mixed=1
- 缺失 source_ref 的在库校验：共 129 条，仍在库 129 条，已不在库 0 条
- 按题面域数量分组的一致率：single=88/128, multi=41/41（none=无域，依赖 LLM 路由，已跳过；single=Mode B 单域，生产走 pipeline）

### bench-results/full-enhanced-modeB.jsonl · gate=beta
- rows=205，证据集逐行一致=147，不一致=22，跳过=36
- 差异形态：swap=16, extra_only=4, mixed=2
- 缺失 source_ref 的在库校验：共 20 条，仍在库 20 条，已不在库 0 条
- 按题面域数量分组的一致率：single=117/128, multi=30/41（none=无域，依赖 LLM 路由，已跳过；single=Mode B 单域，生产走 pipeline）

- 结论：归档是**混合口径**产物——Mode A 与 Mode B 多域题走 bench runner（旧口径 legacy），
  Mode B 单域题走 internal/pipeline（服务端逐路资格 beta）。因此「哪种门复现归档」必须按组看；
  现行实现正是如此：runner=legacy（复现 runner 归档行）、pipeline=beta（复现 pipeline 归档行）。
