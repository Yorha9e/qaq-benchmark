# QAQ 产品运营 Benchmark 施工契约

> **generated_at**：2026-12-05T14:34:30Z  
> **status**：`base_contract`  
> **适用范围**：`qaq-ops-bench/`

## 1. 目标

建立产品运营文档的独立、可复现 benchmark 基座，先验证召回与 Profile 后排序，再决定是否扩展端到端问答。

## 2. 不变边界

- 不修改 `qaq-agent/` 生产代码、默认配置、205 题、历史 results；
- 不修改 `qaq-arch/` 契约和实现，除非架构侧另行批准；
- 不把历史诊断样本当作产运 benchmark 正式题集；
- 不复制 `node_modules` 和运行产物到版本库；
- 不宣称 OCR/ASR benchmark 覆盖；
- 不宣称 Profile 已实现，直到架构侧提供可运行 Snapshot。

## 3. 基座要求

- 运行时主入口沿用 pi harness；
- 自定义 harness 仅作历史对照；
- 语料、题目、Profile、配置、结果全部位于本目录；
- 复用 QAQ 服务端与 Plugin 契约，不在 benchmark 内重写召回；
- 支持 recall-only 与后续 end-to-end 两种模式。

## 4. Run Manifest

每次运行必须记录：

```text
generated_at
binary_version
code_commit
harness_files_hash
corpus_hash
questions_hash
profile_id
profile_version
profile_config_hash
retrieval_config_hash
model_config_hash
command
exit_code
```

## 5. 第一轮指标

- GT doc recall@pool；
- GT doc recall@qualified；
- GT doc recall@top-k；
- 五路各自 recall；
- RRF 融合覆盖；
- conflict pair 双面召回；
- 跨项目串扰；
- 外域证据；
- stale 当前意图准入；
- Profile 后 GT 挤出数量；
- `NOT_COVERED` 占比。

## 6. 验收

- 35 题可复现；
- 结果不覆盖历史运行；
- Profile 版本可追溯；
- 默认工程 Profile 行为可对拍；
- 产运 Profile 不降低 GT top-k 为明确观察项；
- 所有缺失覆盖诚实标注。

## 7. 后续回流

稳定后只回流：

- Profile 契约；
- 产运标签 schema；
- recall 对比脚本；
- 必要 runner 参数。

语料与结果继续保留在本目录。
