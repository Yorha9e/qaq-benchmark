# QAQ Benchmark

本仓库公开 QAQ Agent 的全量 Benchmark 结果、trace、评测脚本与实验报告，覆盖召回、治理、生成侧、pi Harness 迁移、多 Profile 与最终回归。

## 目录

```text
.
├── qaq-agent/
│   ├── bench-results/          # 全量实验结果、judge、trace 与后处理产物
│   ├── run-evidence/           # Demo、Docker、飞书卡片与运行证据
│   └── bench-supplement/       # 反馈场景题集
├── qaq-ops-bench/              # 多 Profile Benchmark runner 与 suite
├── gov-bench-v1/               # 治理机制实验
├── gov-bench-v2/               # 文档-only 治理、冲突、反馈与回归
└── delivery/
    ├── benchmark-delivery/     # Benchmark 报告、选定结果与复现说明
    ├── EXPERIMENT-INDEX.json
    ├── 12-实验总表-2026-12-06.md
    └── QAQ实验报告-2026-12-06.docx
```

## 主要评测

- 205 题 canonical 题集，Mode A/B 共 410 行最终回归；
- 15 题三基线分层抽样；
- 35 题多 Profile Benchmark；
- 8 题最小闭环 smoke；
- 24 题动作引导 A/B；
- gov action probe、B1/B2 补充回归；
- pi vs 自定义 Harness 配对、query/prompt 变体、多域检索与 scope filter 实验。

## 复现入口

多 Profile Benchmark：

```bash
cd qaq-ops-bench
python scripts/profile-bench.py list
python scripts/profile-bench.py validate product_ops_v1
python scripts/run-suite.py --suite ops-recall-35
```

pi 最终回归：

```bash
cd delivery/benchmark-delivery/runner/pi-query-bench
npm install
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

## 数据口径

- 结果、judge、evidence、trace 与 manifest 按实验分目录保存；
- 自动准确率、仲裁行、事实覆盖、串扰、外域证据、token 与延迟分列；
- 同模型自评、synthetic 数据、小样本与混合 runtime 限制在报告中明确标注；
- 负结果、invalid 与历史口径保留，不静默删除；
- 本仓库包含全量结果与 trace，但不包含运行数据库、镜像、Windows exe 或真实客户数据。

## 大文件

超过 GitHub 100MB 限制的结果文件使用 Git LFS 存储。克隆前请安装 Git LFS：

```bash
git lfs install
git clone https://github.com/Yorha9e/qaq-benchmark.git
cd qaq-benchmark
git lfs pull
```
