# QAQ 产品运营 Benchmark 实验包

> **generated_at**：2026-12-05T14:34:30Z  
> **updated_at**：2026-12-05T15:14:01Z  
> **status**：`multi_profile_benchmark_ready_with_import_and_reports`  
> **定位**：可复用多 Profile benchmark 基座，当前首个 suite 为产品运营 35 题  
> **上游冻结来源**：`ho_eec3798962f2`、`HANDOFF-QAQ-pi-scope-filter收口-2026-12-05.md`

## 1. 目的

本目录用于产品运营文档的独立评测，不驱动或修改现有 205 题 benchmark。

当前先做最小召回闭环：

```text
产运语料
  → 五路召回 + RRF
  → raw candidate pool
  → engineering_v1 / product_ops_v1
  → GT pool / qualified / top-k 对比
```

后续需要时再接入 pi harness 做端到端问答。

## 2. 基座来源

已复制：

- `qaq-agent/bench-harness/pi-query-bench/` 的 runner、query tool、评分脚本和依赖清单；
- `qaq-agent/bench-supplement/` 的产运语料；
- 25 道 supplement 与 10 道 adversarial；
- `engineering_v1` / `product_ops_v1` Profile 模板。

未复制：

- `node_modules`；
- 历史运行结果；
- 3 题/6 题诊断样本；
- 自定义 harness 主循环；
- 现有 205 题结果。

## 3. 目录

```text
qaq-ops-bench/
  harness/       # pi benchmark 基础设施
  corpus/        # 星火/潮汐/灯塔/global 产运语料
  questions/     # 35 题产运与对抗题
  profiles/      # Profile 模板与注册表
  suites/        # benchmark suite 配置
  imports/       # 原始来源清单与样例素材
  config/        # recall / Timeline / relation 配置
  scripts/       # 导入、校验、运行、抽取、回放、报告脚本
  results/       # 独立运行产物与 HTML/CSV 报告
```

## 4. 当前状态

- [x] pi benchmark 基础设施复制；
- [x] 产运语料复制；
- [x] 35 题复制；
- [x] Profile 模板复制；
- [x] recall-only runner 接线；
- [x] raw candidate pool 导出；
- [x] 现有 credit-v1 离线重放；
- [x] 第一次 35 题产运召回对比；
- [x] engineering/product_ops 双 Profile 离线回放；
- [x] Profile 消融：Timeline / status mapping；
- [x] Timeline 事件自动抽取与评估；
- [x] duplicate / proposes / conflict / override / confirms 关系自动抽取；
- [x] 关系感知 Profile 回放；
- [x] Profile 注册表与校验器；
- [x] 语料元数据 Profile 推荐；
- [x] suite 级一键运行；
- [x] 多 Profile 使用与扩展指南；
- [x] 语料与素材 manifest 导入；
- [x] HTML / CSV 统一报告输出；
- [ ] 扩大语料与隐含关系评估；
- [ ] pi 端到端问答迁移。

## 5. 首轮结果

运行：`results/raw-recall-2026-12-05T14-38-10-059Z/`

- 35 题，17 题有 GT；
- GT recall@pool / qualified：100%；
- GT recall@RRF-top-k：76.5%；
- GT recall@credit-top-k：100%；
- conflict dual recall：100%；
- out-of-domain / stale admission：0%；
- errors：0。

详细分析见该目录 `ANALYSIS.md`。

### Profile 离线回放

运行：`results/profile-replay-2026-12-05/`

- 同一 raw pool，仅切换 Profile；
- engineering_v1 / product_ops_v1 的 GT top-k 均为 100%；
- GT displaced：0；
- conflict dual recall：100%；
- product_ops Timeline 覆盖：24.8%；
- 35 题中 4 题 top-k 集合发生变化；
- 详细分析见该目录 `ANALYSIS.md`。

### 消融与自动 Timeline

运行：`results/profile-auto-timeline-2026-12-05/`

- Timeline 消融改变 4 题 top-k 构成，但 GT 仍为 100%；
- status mapping 消融当前无差异；
- 自动抽取 38 条候选事件，覆盖 16/16 人工事件；
- 命中事件状态准确率 100%；
- 自动 Timeline 覆盖从 24.8% 提升到 41.0%；
- GT top-k 仍为 100%，GT displaced 为 0；
- 详细分析见该目录 `ANALYSIS.md` 与 `results/timeline-extraction-eval.md`。

### 关系抽取与关系感知回放

运行：`results/profile-relation-aware-2026-12-05/`

- 9 条人工关系全部抽到；
- duplicate / proposes / conflict / override 召回均为 100%；
- 自动关系改变 3 题 top-k 构成；
- GT top-k 仍为 100%，GT displaced 为 0；
- 详细分析见该目录 `ANALYSIS.md` 与 `results/relation-extraction-eval.md`；
- 全部评估汇总见 `EVALUATION-SUMMARY.md`。

### 多 Profile 一键运行

```bash
python scripts/profile-bench.py list
python scripts/profile-bench.py validate product_ops_v1
python scripts/profile-bench.py detect --corpus corpus
python scripts/run-suite.py --suite ops-recall-35
```

指定 Profile：

```bash
python scripts/run-suite.py --suite ops-recall-35 \
  --profiles engineering_v1 product_ops_v1
```

语料与素材导入：

```bash
python scripts/import_sources.py \
  --manifest imports/example-source-manifest.json
```

单独重渲染报告：

```bash
python scripts/render_report.py --run-dir results/<run>
```

使用与扩展说明见 `MULTI-PROFILE-GUIDE.md`。

## 6. 运行原则

- 不改 `qaq-agent/bench-corpus`、`bench-questions`、`bench-results`；
- 不改生产默认配置；
- 每次运行写独立 `results/run-*`；
- 记录 binary、corpus、questions、profile、retrieval config 的 hash；
- 第一轮不跑 LLM、不跑 judge，只评召回与 Profile 后排序；
- 多模态转换质量不在本 benchmark 范围，只保留后续集成冒烟。

## 7. 下一步

1. 保持当前 raw recall 基线不退化；
2. 当前 35 题冻结为合成机制验证集，不再继续扩大量化合成语料；
3. 等待复赛真实语料，再补充否定、隐含关系和多主题样例；
4. 将自动 Timeline 与关系接入持续回归；
5. 架构侧实现后，用同一 benchmark 做契约与 parity 验收；
6. 再决定是否进入 pi 端到端问答。
