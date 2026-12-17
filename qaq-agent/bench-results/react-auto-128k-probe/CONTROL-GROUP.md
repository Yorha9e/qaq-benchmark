# 对照组冻结：自定义 Harness 直接模型调用的 Gate A

> generated_at：2026-12-05  
> status：**frozen_control**  
> 用途：作为后续“真实 Harness + Plugin”实验的对照组，区分调用链/编排差异与检索、生成方案差异。

## 定位

- [hypothesis] 用户怀疑当前自定义 Harness 的模型调用实现可能存在问题；尚未验证。
- 本对照组是当前 Go Harness 通过 `llm.NewFromConfig` 直接调用模型的真实运行记录，不是“已知正确”的黄金基线。
- Gate A 的负结果继续保留，但在真实 Harness + Plugin 对照完成前，不把负结果单独归因于 ReAct 方法本身。

## 冻结范围

- 题目：`erb_project_related_0365`、`erb_project_related_0379`、`erb_basic_0031`。
- Mode A/B × baseline/react_fixed/react_auto，共 18 行。
- 模型：`step-5-preview`；`reasoning_effort=max`、`context_window=1000000`、`max_output_tokens=131072`。
- `temperature=0`、SSE、`gen-v2` + baseline L4、`fuse_desc`、初始 k=6。
- baseline 使用统一 128K 配置重新生成，未复用历史 512 结果。

## 产物与完整性

- 运行清单：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/run-manifest.json`。
- 对照组冻结清单：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/control-group-manifest.json`。
- 完整指标：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/summary.json`。
- 门禁判定：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/gate-a-verdict.json`。
- 逐行结果：`<QAQ_RESULTS>/bench-results/react-auto-128k-probe/rows/`。
- 冻结清单记录 baseline、probe、18 个 row、summary、verdict、run manifest 与源脚本哈希。
- **不得覆盖或回填本对照组**；后续实验写入新目录。

## 后续真实 Harness + Plugin 实验契约

必须对齐：

- 同 qid、Mode A/B、模型、base_url、effort/context/max output、temperature、SSE。
- 同 prompt 版本、L4 格式、证据顺序、初始 k 与 JudgeV3 口径。
- 逐题配对比较，不把不同样本或不同 judge 口径的结果直接相减。

必须额外记录：

- raw request JSON 哈希、prompt 哈希；
- 实际发送的 model/max_tokens/reasoning_effort/context_window/temperature/stream；
- `finish_reason`、`saw_done`、`close_reason`、token usage；
- Planner tool call、exit reason、answer 哈希与结构化 citations。

分歧时先按以下顺序定位：

1. 请求形状与参数映射；
2. prompt 组装与证据序列化；
3. SSE 生命周期、重试与超时；
4. tool-loop 与 stop policy；
5. 最后才比较答案质量指标。

## 当前结论边界

- Gate A 已判定 `completed_negative`，不扩展 Gate B。
- 该结果现同时承担“自定义 Harness 对照组”职责。
- 真实 Harness + Plugin 对照完成前，模型调用实现差异是未决变量，不能从当前数据中排除。
