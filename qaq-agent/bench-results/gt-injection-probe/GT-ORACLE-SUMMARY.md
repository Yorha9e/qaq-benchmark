# GT-front / GT-inject / GT-oracle 诊断摘要（2026-12-05）

> 状态：**completed**  
> 运行任务：`bash-5ec3vcit`  
> 范围：4 题 × Mode A/B × 4 臂 = 32 次生成 + 32 次 judge-v3；0 失败行、0 judge error。  
> 性质：离线 oracle diagnostic，不是生产候选，不进入 runtime 或默认配置。

## 1. 实验边界

- GT 只使用 `expect_refs` 的文档路径；不注入 gold answer、answer facts、notes 或 judge 标签。
- baseline：当前 top-6，fuse_desc。
- gt_front：SourceRef 多重集不变，GT 文档稳定前置。
- gt_inject：从资格过滤后的候选池补缺失 GT，挤掉最低 fuse 非 GT，GT 前置，top-k=6。
- gt_oracle：只补候选池外 GT；从文档全部块中用 embedding cosine 选择最相关块。
- 模型、gen-v2 prompt、temperature=0、SSE、judge-v3 与 GEN-META 冻结面一致。

## 2. 数据卫生

- 32/32 行完成，0 error、0 judge error。
- baseline 输入文件在运行前后字节一致，SHA-256 已锁定在 `run-manifest.json`。
- 逐行产物保存在 `rows/`，聚合结果为 `probe-{arm}-mode{A|B}.jsonl`。
- 所有实际生成行均正常结束；候选池资格门与 oracle 选块方法均记录在逐行结果中。

## 3. 核心结果

### GT 文档覆盖与 fact coverage

| Mode | Arm | GT 文档覆盖 | fact coverage | judge correct | content correct | B5 | ref_strict |
|---|---|---:|---:|---:|---:|---:|---:|
| A | baseline | 8/28 = 28.57% | 6/66 = 9.09% | 0/4 | 0/4 | 4/4 | 4/4 |
| A | gt_front | 8/28 = 28.57% | 6/66 = 9.09% | 0/4 | 0/4 | 4/4 | 4/4 |
| A | gt_inject | 16/28 = 57.14% | 18/66 = 27.27% | 0/4 | 0/4 | 4/4 | 4/4 |
| A | gt_oracle | 17/28 = 60.71% | 20/66 = 30.30% | 0/4 | 0/4 | 4/4 | 4/4 |
| B | baseline | 8/28 = 28.57% | 6/66 = 9.09% | 0/4 | 0/4 | 4/4 | 4/4 |
| B | gt_front | 8/28 = 28.57% | 6/66 = 9.09% | 0/4 | 0/4 | 4/4 | 4/4 |
| B | gt_inject | 17/28 = 60.71% | 17/66 = 25.76% | 0/4 | 0/4 | 4/4 | 4/4 |
| B | gt_oracle | 17/28 = 60.71% | 16/66 = 24.24% | 0/4 | 0/4 | 4/4 | 4/4 |

### 位置与成本

| Mode | Arm | GT 平均位置 | GT 首位题数 | 平均 total tokens | 平均 latency |
|---|---|---:|---:|---:|---:|
| A | baseline | 3.375 | 1/4 | 14,569 | 51.2s |
| A | gt_front | 1.875 | 4/4 | 14,366 | 48.1s |
| A | gt_inject | 3.188 | 4/4 | 18,381 | 56.6s |
| A | gt_oracle | 3.118 | 4/4 | 19,268 | 62.0s |
| B | baseline | 2.750 | 1/4 | 13,942 | 48.3s |
| B | gt_front | 1.875 | 4/4 | 14,355 | 51.8s |
| B | gt_inject | 3.118 | 4/4 | 14,282 | 42.1s |
| B | gt_oracle | 3.118 | 4/4 | 16,982 | 55.2s |

## 4. 判定

### 位置不是主瓶颈

`gt_front` 把 GT 平均位置从约 3.06 降到 1.71，GT 首位率从 25% 升到 100%，但 fact coverage 与 judge/content correct 均无变化。

### 证据覆盖有收益，但不足以带来正确答案

`gt_inject` 将整体 GT 文档覆盖从 16/56 提到 33/56，fact coverage 从 12/132 提到 35/132；但 32 行 judge correct/content correct 仍全部为 0，B5 仍为 100%。

### 候选池外补召回也不是主瓶颈

`gt_oracle` 只比 `gt_inject` 多补 1 个 GT 文档，fact coverage 仅小幅变化，答案质量仍无改善。Mode B 候选池 GT 覆盖已达 96.4%，但同样全部答错。

### 当前最明确的瓶颈：生成利用/推理

即使把 GT 文档覆盖提高到约 61%，模型仍只能覆盖约 27% 的固定要点，无法形成完整、可判正确的答案。逐题 judge 理由显示遗漏集中在安全回滚门槛、状态/trace 采集、恢复流程与审计 artifacts，而不是引用格式或证据不存在。

**结论：后续应优先投入生成侧综合、答案完整性与推理链路，而不是继续堆召回或排序。** 但样本仅 4 题且 judge 全零，该结论是诊断信号，不是统计显著性结论。

## 5. 产物

- `summary.json`：完整指标、paired diff、逐题诊断与 errors。
- `run-manifest.json`：baseline 输入、配置、脚本、结果与 DB 哈希。
- `probe-{arm}-mode{A|B}.jsonl`：四臂聚合结果。
- `rows/`：32 个逐行持久化结果。
- `baseline-inputs-backup/`：baseline 输入备份。
