# QAQ Benchmark 交付包

> 版本：2026-12-06  
> 状态：`completed`  
> 范围：pi harness 迁移、205 题最终回归、动作引导 A/B、gov/B1/B2 补充回归与多 Profile Benchmark。  
> 本包不包含 qaq-arch 架构里程碑、Windows exe、bench.db、node_modules 或镜像 tar。

## 1. 包内容

```text
benchmark-delivery/
├── README.md
├── QAQ-Benchmark-Report-2026-12-06.docx
├── EXPERIMENT-INDEX-BENCHMARK.json
├── MANIFEST.json
├── docs/
│   ├── FINAL-REGRESSION-R2-FINAL.md
│   ├── FINAL-REGRESSION-R2-FINAL.json
│   ├── ACTION-GUIDANCE-AB.md
│   ├── ACTION-GUIDANCE-AB.json
│   ├── EVALUATION-SUMMARY.md
│   ├── MULTI-PROFILE-GUIDE.md
│   └── pi-experiments/
├── runner/
│   ├── pi-query-bench/
│   └── qaq-ops-bench/
├── data/
├── results/
│   ├── final-r2/
│   ├── action-guidance-ab/
│   └── ops-recall-35/
└── experiments/
    └── action-guidance-ab/
```

## 2. 环境要求

- Python 3.14（qaq-ops-bench 与离线评分脚本）
- Node.js 24（pi-query-bench）
- 可用的 QAQ 服务端与模型端点
- 如需重新评分：从 `qaq-agent` 源码构建 `qaq-bench` 与 `qaq-judge-v3`
- 如需复现 205 题：准备 `bench.db`、演示语料与 qaqd 服务

本包不附带以下大体积或平台绑定资产：

- `qaq-agent/bin/*.exe`
- `qaq-agent/bench.db`
- `node_modules/`
- Docker 镜像 tar
- 全量 benchmark corpus 与原始请求 trace

## 3. 快速开始

### 3.1 多 Profile Benchmark

```bash
cd runner/qaq-ops-bench

# Profile 列表与校验
python scripts/profile-bench.py list
python scripts/profile-bench.py validate product_ops_v1
python scripts/profile-bench.py detect --corpus corpus

# 一键 suite
python scripts/run-suite.py --suite ops-recall-35

# 指定 Profile
python scripts/run-suite.py --suite ops-recall-35 \
  --profiles engineering_v1 product_ops_v1

# 复用已有 raw pool
python scripts/run-suite.py --suite ops-recall-35 \
  --reuse-raw results/<run>/raw.jsonl

# 重渲染报告
python scripts/render_report.py --run-dir results/<run>
```

默认 suite 为 `ops-recall-35`：35 题合成机制验证集，17 题有 GT，`top_k=6`、`retrieval_k=20`。默认 Profile 为 `engineering_v1` 与 `product_ops_v1`，另含 `product_ops_no_timeline` 与 `product_ops_no_status_mapping` 消融 Profile。

### 3.2 pi 最终回归

进入 pi runner 目录并安装依赖：

```bash
cd runner/pi-query-bench
npm install
```

复现 turns=8 最终臂：

```bash
node run-bench.final-r2.mjs \
  --questions ../data/questions-full-runtime.jsonl \
  --out ../results/final-r2 \
  --mode A,B \
  --arm-name final-r2-full-turns8 \
  --prompt-profile combo \
  --retrieval-policy multi-domain \
  --max-tool-calls 3 \
  --max-turns 8 \
  --force
```

说明：

- `run-bench.final-r2.mjs` 是最终回归使用的 pre-action 版本，对应 manifest 哈希 `3cf5f3f4…`。
- 当前 `run-bench.mjs` 额外支持 `--action-mode none|emit|guided` 与 `--guidance-file`，用于动作引导 A/B。
- 默认 prompt profile 是 `coverage`，默认 retrieval policy 是 `single`；复现最终回归必须显式传 `combo` 与 `multi-domain`。
- qaqd 默认地址为 `http://127.0.0.1:8096`，token 为 `bench-token`；模型端点默认 `http://127.0.0.1:51142/compat/v1`。

### 3.3 动作引导 A/B

`experiments/action-guidance-ab/` 保留实验脚本与 24 题输入：

```bash
cd experiments/action-guidance-ab

# 生成 Go 推荐动作（需要 qaq ask 与 8096/8098 服务）
python generate_go_recommendations.py

# 三臂并发运行（需要 pi runner 依赖与 qaqd 8096）
bash run_pi_arms.sh

# evidence-export + judge
python score_ab.py

# 汇总分析
python analyze_ab.py
```

这些脚本保留原始实验路径，迁移到新环境后需要按本包目录调整 `ROOT`、`QAQ`、`RESULTS` 等路径。引导文件 `go-recommendations.guidance.json` 不包含 `expect_action`、gold answer 或 answer facts。

## 4. 评分流程

最终回归使用 `qaq-bench evidence-export` 与 `qaq-judge-v3`，不使用硬编码 3 题的 `score_combo.py` 作为全量评分入口。

```bash
Q=../results/final-r2
QUESTIONS=../data/bench-questions-v0.jsonl
QAQ_REPO=/path/to/qaq-agent

for MODE in A B; do
  "$QAQ_REPO/bin/qaq-bench.exe" evidence-export \
    -results "$Q/final-r2-full-turns8-final-mode${MODE}.jsonl" \
    -questions "$QUESTIONS" \
    -db "$QAQ_REPO/bench.db" \
    -out "$Q/scoring/final-r2-full-turns8-final-mode${MODE}"

  "$QAQ_REPO/bin/qaq-judge-v3.exe" \
    -config "$QAQ_REPO/config-step-128k-sse.toml" \
    -results "$Q/final-r2-full-turns8-final-mode${MODE}.jsonl" \
    -questions "$QUESTIONS" \
    -evidence "$Q/scoring/final-r2-full-turns8-final-mode${MODE}.evidence.jsonl" \
    -out "$Q/scoring/final-r2-full-turns8-final-mode${MODE}.judge.jsonl" \
    -out-md "$Q/scoring/final-r2-full-turns8-final-mode${MODE}.judge.md" \
    -concurrency 2
done
```

并发建议：

- pi runner 顺序执行；
- judge concurrency=2；
- API 总并发不超过 5；
- 不要同时启动多个全量 runner。

## 5. 已冻结结果

### 5.1 最终回归 r2

| 指标 | Mode A | Mode B | 合计 |
|---|---:|---:|---:|
| 有效行 | 205 | 205 | 410 |
| 自动分母 / 正确 | 150 / 97 | 138 / 98 | 288 / 195 |
| 自动准确率 | 64.67% | 71.01% | 67.71% |
| 事实覆盖 | 65.05% | 71.03% | 68.04% |
| 仲裁行 | 55 | 67 | 122 |
| citation crosstalk | 0 | 0 | 0 |
| out-of-domain evidence refs | 0 | 0 | 0 |

唯一上游 400 题 `erb_info_not_found_0490` Mode B 已同配置补跑成功；原始失败臂与修复臂均保留。

### 5.2 动作引导 A/B

| 指标 | baseline | format | guided |
|---|---:|---:|---:|
| 自动准确率 | 80.00% | 66.67% | 20.00% |
| 事实覆盖 | 50.00% | 40.00% | 35.71% |
| 真实动作准确率 | N/A | 20.83% | 16.67% |
| Go 引导遵循率 | N/A | N/A | 50.00% |

结论：`not_supported`。不把动作引导加入默认 pi 流程。

### 5.3 多 Profile Benchmark

- 35 题，17 题有 GT；
- GT recall@pool / qualified / credit-top-k 均为 100%；
- GT recall@RRF-top-k 为 76.5%；
- engineering_v1 与 product_ops_v1 的 GT top-k 均为 100%，GT displaced 为 0；
- 自动 Timeline coverage 约 40.48%–41.0%（不同 run 分开记录）；
- Relation 人工关系召回 9/9。

## 6. 指标解释

- **自动准确率**：judge-v3 自动分母中的正确行占比；仲裁、no-evidence 与 generation error 不进入自动分母。
- **事实覆盖**：judge facts covered / facts total 的微平均。
- **仲裁率**：需要人工或进一步裁决的行占比。
- **citation crosstalk**：答案引用越过 allowed project domain 的数量。
- **out-of-domain evidence refs**：模型可见证据越域数量。
- **B5**：GT 在场、GT 被引用但 judge 判错的题；不同历史口径不可混用。
- **真实动作准确率**：observed action 与 expect_action 的一致率；pi runner 默认不输出真实 action。
- **Go 引导遵循率**：observed action 与 Go recommended action 的一致率；不等于真实动作准确率。

## 7. 已知限制

1. 205 题、gov-bench-v2 与产运 35 题均为本地合成或治理题集，不代表真实企业效果。
2. 当前缺乏产运侧真实语料资源，因此本次大部分调优仍使用开发侧文档语料；多 Profile 的目的是在获得产运语料后，可快速切换不同领域配置进行测试，而无需重写 benchmark 基座。
3. judge-v3 与被测模型同族，自动准确率只作相对信号。
4. pi runner 当前不输出真实 action，不宣称 pi 动作准确率。
5. gov/B1 使用 qaq ask，B2 使用 pi 离线结果，属于混合 runtime 补充回归。
6. 多 Profile Benchmark 为 recall-only 离线参考实现，不等于生产运行时。
7. 交付包不包含数据库、二进制、镜像与 node_modules。
8. 公开提交前需完成脱敏、权限与路径审查。

## 8. 故障排查

- `scope filter requires at least one allowed project domain`：使用 `data/questions-full-runtime.jsonl`，不要直接对含 null domain 的 canonical 题集运行 pi runner。
- `no active step plan subscription`：模型上游错误；保持模型参数不变，单题重跑并保留原始失败臂。
- `finish_reason=length`：检查 max output tokens 与 turns；最终回归使用 128K 输出、turns=8。
- judge missing：先检查 evidence-export 的 qid 对齐与 DB entries 哈希。
- 结果目录写满：将 `--out` 指向 E 盘或其他非系统盘。

## 9. 源文件映射

| 包内路径 | 原始来源 |
|---|---|
| `runner/pi-query-bench/` | `qaq-agent/bench-harness/pi-query-bench/` |
| `runner/qaq-ops-bench/` | `qaq-ops-bench/` |
| `data/bench-questions-v0.jsonl` | `qaq-agent/bench-questions/bench-questions-v0.jsonl` |
| `data/questions-full-runtime.jsonl` | `<QAQ_RESULTS>/bench-results/final-r2/questions-full-runtime.jsonl` |
| `results/final-r2/` | `<QAQ_RESULTS>/bench-results/final-r2/` |
| `results/action-guidance-ab/` | `<QAQ_RESULTS>/bench-results/action-guidance-ab/` |
| `results/ops-recall-35/` | `qaq-ops-bench/results/ops-recall-35-2026-12-05T15-15-49Z/` |
| `docs/pi-experiments/` | `qaq-agent/bench-results/analysis/pi-*.md` |

## 10. 更新与校验

新增结果后，重新生成包级 `MANIFEST.json`，确保每个文件都有 SHA-256。推荐检查：

```bash
python -m json.tool EXPERIMENT-INDEX-BENCHMARK.json >/dev/null
python -m json.tool MANIFEST.json >/dev/null
sha256sum -c MANIFEST.sha256
```

DOCX 报告通过 `postcheck.py` 9/9 检查；打开 Word/WPS 后右键目录“更新域”刷新页码。
