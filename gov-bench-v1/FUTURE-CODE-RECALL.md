# 未来差异化方向 · 代码召回（v1 副产物）

> 记录时间：2026-12-01。性质：后续方向，不进入当前 gov-bench-v2 文档-only 交付。

## 1. 这个点从何而来

gov-bench-v1 为验证“文档是否落后于实现”，把代码/schema/config 作为当前事实源放进候选集，意外形成了一套**代码证据召回与文档漂移评测**：

- 7 类真实漂移（路由、中间件、外键、索引、字段、README、CORS）；
- 文档候选 + 代码/schema 当前事实候选；
- GT、串扰、外域、noise、drop reason、pair/dual 等完整评测链；
- 可复现的 Git timeline、manifest、seed、scan 与动作探针。

v1 同时证明：在文档-only 产品里，代码召回失败不能算缺陷；但把代码作为一类新知识源时，这套评测体系可以直接复用。

## 2. 后续可做的差异化

**代码感知的知识问答 / Repo-grounded RAG**：

- 知识库从“文档-only”扩展到“文档 + 代码 + schema + 配置”；
- 检索时同时回答“文档怎么说”和“代码实际怎么做”；
- 自动识别文档与实现的漂移，给出双面证据；
- 适用于研发助手、API 契约核对、数据库 schema 治理、发布说明一致性检查。

## 3. 可复用资产

- `gov-bench-v1/questions/gov-bench-v1.jsonl`
- `gov-bench-v1/results/per-question-export.json`
- `gov-bench-v1/results/gov-metrics-*.json`
- `gov-bench-v1/tools/` 下的构建、overlay 导出、分析与报告脚本
- `qaq-agent/internal/gov` 的 Git timeline / manifest 机制

## 4. 前置条件

1. 明确代码语料范围、权限与敏感信息边界；
2. 语言感知切块（函数/类/符号/SQL DDL）；
3. 代码级 SourceRef（文件 + 符号 + 行号）；
4. 文档-代码冲突的双面检索与槽位保留；
5. 独立 benchmark，不与文档-only v2 混算；
6. 先做零 LLM 召回/排序，再做答案级评测。

## 5. 当前决策

- **当前不做代码召回**：实际知识库以文档/会议/Issue/PR 等文本知识为主；
- **保留 v1 作为差异化储备**：后续若做代码感知问答，可直接从 v1 的评测体系起步；
- **v2 继续文档-only**：代码只作离线 ground truth，不进入候选。
