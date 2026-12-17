# QAQ 多 Profile Benchmark 使用与扩展指南

> **generated_at**：2026-12-05T15:10:25Z  
> **status**：`multi_profile_benchmark_ready`  
> **范围**：Profile 注册、校验、推荐、suite 运行、结果解释与新 Profile 扩展

## 1. 多 Profile Benchmark 是什么

一套 benchmark 基座支持多个治理 Profile：

- 同一语料与题目；
- 同一 raw candidate pool；
- 不同 Profile 的字段投影、Timeline、Liveness 与 credit 信号；
- 分别输出召回、排序、隔离和治理指标；
- 所有结果带 Profile 版本与 config hash。

当前已注册：

- `engineering_v1`
- `product_ops_v1`
- `product_ops_no_timeline`
- `product_ops_no_status_mapping`

## 2. 常用命令

### 列出并校验 Profile

```bash
python scripts/profile-bench.py list
```

### 校验单个 Profile

```bash
python scripts/profile-bench.py validate product_ops_v1
```

### 根据语料元数据推荐 Profile

```bash
python scripts/profile-bench.py detect --corpus corpus
```

推荐结果只是启发式建议，最终仍应显式指定 Profile。

### 一键运行 suite

```bash
python scripts/run-suite.py --suite ops-recall-35
```

默认运行：

- 35 题召回；
- Timeline 自动抽取；
- 关系自动抽取；
- `engineering_v1` 与 `product_ops_v1` 回放；
- 输出 run manifest、summary 和逐题结果。

### 指定 Profile

```bash
python scripts/run-suite.py --suite ops-recall-35 \
  --profiles product_ops_v1 product_ops_no_timeline
```

### 复用已有 raw pool

```bash
python scripts/run-suite.py --suite ops-recall-35 \
  --reuse-raw results/<run>/raw.jsonl
```

## 3. Suite 配置

Suite 位于 `suites/`。当前 `ops-recall-35.json` 定义：

- corpus；
- questions；
- default profiles；
- ablation profiles；
- Timeline；
- relations；
- top-k；
- retrieval k；
- metrics。

新增业务场景时，新增一个 suite JSON，不需要改 runner。

### 3.1 语料与素材导入

```bash
python scripts/import_sources.py \
  --manifest imports/example-source-manifest.json
```

支持：

- `md/txt/structured/jsonl` 文本知识；
- `pdf/docx/pptx/xlsx/png/jpg/webp/mp3/mp4` 素材资产；
- 内容哈希、幂等导入、路径校验；
- 自动生成导入清单与 TOML 登记片段。

素材只做导入与引用，不在本 benchmark 内评测 OCR/ASR 质量。

### 3.2 结果输出

每次 suite 运行自动生成：

- `report.html`：自包含可视化报告；
- `profile-metrics.csv`：Profile 级指标；
- `question-metrics.csv`：逐题指标；
- `suite-manifest.json`：运行指纹；
- `summary.json/.md`：原始召回汇总；
- `profile-replay/`：Profile 逐题回放结果。

也可单独重渲染：

```bash
python scripts/render_report.py --run-dir results/<run>
```

## 4. 如何新增 Profile

1. 复制 `profiles/product_ops_v1.toml` 或通用模板；
2. 修改 `profile_id / profile_version / description`；
3. 配置 `visibility.hide / protect`；
4. 配置 `mapping / status_mapping`；
5. 配置 `timeline / liveness / credit / defaults`；
6. 在 `profiles/registry.json` 注册；
7. 运行 `profile-bench.py validate <id>`；
8. 将 Profile 加入目标 suite；
9. 运行 suite 并检查 GT、隔离、冲突与覆盖指标。

## 5. Profile 识别边界

当前 `detect` 只根据元数据和文件形态推荐：

- meeting / plan / structured rules → 产品运营倾向；
- Git / API / CLI / deployment → 工程倾向；
- 信号不足 → 不推荐。

MVP 不做语义自动识别，因为：

- 容易把混合语料误判；
- 识别错误会改变治理语义；
- 显式选择更可审计。

后续可以增加项目级绑定和租户级默认 Profile。

## 6. 指标解释

- `gt_doc_recall_pool`：GT 是否进入候选池；
- `gt_doc_recall_qualified`：GT 是否通过资格门；
- `gt_doc_recall_topk`：GT 是否进入最终证据集；
- `gt_displaced`：GT 在池中但被 top-k 挤出；
- `out_of_domain_rate`：跨项目证据比例；
- `stale_admission_rate`：历史/失效证据准入；
- `conflict_dual_recall`：冲突双方是否同时召回；
- `timeline_coverage`：Timeline 信号覆盖；
- `relation_flags`：conflict / duplicate / override 是否实际参与排序。

## 7. 当前结论

- 两个主 Profile 的 GT top-k 均为 100%；
- Profile 切换不伤害召回；
- 自动 Timeline 覆盖 41.0%；
- 关系抽取 9/9；
- 关系感知回放改变 3 题 top-k，但 GT 仍为 100%。

## 8. 边界

- 当前为小规模合成产运语料；由于缺乏产运侧真实语料资源，本次大部分调优仍使用开发侧文档语料；
- 多 Profile 的设计目的是在获得产运或其他领域语料后，可快速切换不同领域配置进行测试，而无需重写 benchmark 基座；
- benchmark 参考实现不等于 qaq-arch 运行时；
- 不包含 LLM/judge；
- 不包含 OCR/ASR 质量评测；
- 跨 Profile 分数不直接横比，只比较同套题上的护栏与治理正确性。
