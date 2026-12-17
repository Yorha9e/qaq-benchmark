# omkc Plugin Query 真实 Harness 实验（2026-12-05）

> generated_at：2026-12-05  
> 状态：**completed**  
> 插件：`qaq-query`，工具名 `query`  
> 结论：真实 omkc 可以直连 QAQ 后端并基于证据回答；当前主要矛盾是工具返回 shaping，而不是模型不会调用工具。

## 1. 实验边界

- 不是在 `qaq-agent` 内自建 ReAct，而是把 `query` 作为 stdio MCP 插件安装到 omkc。
- 插件源：`qaq-agent/omkc-plugins/qaq-query/`。
- 安装目录：`<HOME>/.omkc/plugins/managed/qaq-query/`。
- 后端：`http://127.0.0.1:8096/v1/retrieve`。
- 默认返回紧凑证据；`raw=true` 返回完整后端响应。
- 当前会话需 `/reload` 后才能直接看到新工具；两个新 omkc 进程已完成真实调用冒烟。

## 2. 原始返回的关键发现

以简单题 `erb_basic_0031`、`project_id=confluence`、`k=1` 为例：

- HTTP 200；
- 后端实际返回 **38 个 hit**，不是 1 个；
- 原始响应 **212,911 bytes**；
- 说明 `/v1/retrieve` 的 `k` 是召回预算/通道参数，不是最终进入 prompt 的证据条数；
- 若把原始响应直接交给 Harness，会造成上下文膨胀，并稀释真正相关证据。

来源：`<QAQ_RESULTS>/bench-results/omkc-plugin-query/simple-raw.json`、`simple-compact.json`、`experiment-summary.json`。

## 3. 工具返回 shaping 实验

### 3.1 头部截断失败

最初插件默认返回前 800 字。真实 omkc 调用后诚实回答“证据不足”，因为 Top1 文档的操作步骤位于第 4041 字附近，被截掉了。

这证明：**不是模型看不到证据，而是插件把证据切没了。**

### 3.2 查询词窗口摘录成功

插件改为：

- 默认返回前 6 个 hit；
- 每个 hit 按查询词密度选择 1200 字窗口；
- 保留 `source_ref`、`qualified`、`sim`、`rrf`、`matched_by`、`excerpt_start/end`；
- `raw=true` 仍可拿全量响应。

复测结果：

- 紧凑响应约 **10,621 bytes**；
- Top1 摘录窗口为 `[3548, 4748]`；
- 同时包含 `redwoodctl tenant update --telemetry-mode local-only` 与 `telemetry/status` 验证命令；
- 真实 omkc 直接给出完整、正确的四步操作，与 CLI baseline 基本一致。

## 4. 简单题对照

题：`erb_basic_0031`。

真实 omkc 答案覆盖：

1. 检查 consent manifest；
2. 控制面切换到 `no-external-telemetry`；
3. CLI fallback：`redwoodctl tenant update --id <TENANT> --telemetry-mode local-only`；
4. `curl .../telemetry/status` 验证返回 `local-only`。

CLI baseline 同样覆盖 4/4 facts，JudgeV3 `correct=1`。

**结论：简单题上没有明显质量差异，两边都正确；插件价值主要体现在真实工具调用与上下文 shaping。**

## 5. 复杂题对照

题：`erb_project_related_0379`。

真实 omkc 行为：

- 先跨 `confluence/jira/linear` 分域查询；
- 再针对 migration lock、rollback、PoNR、audit artifacts 做 follow-up query；
- 最终答案覆盖：停止升级推进、scale down control plane、`pg_stat_activity`/`pg_terminate_backend`、重跑迁移、rollback eligibility、PoNR、restore fallback、升级 artifacts 与 audit events。

CLI baseline 的 JudgeV3 为 `correct=0`、`3/16 facts`，主要缺少停止 DP 推进、scale down CP、回滚安全门槛、restore-from-backup 与多数变更管理 artifacts。

**结论：真实 omkc 的复杂题答案在完整性上明显更好。** 但本轮是单题定性观察，尚未跑同证据集、同 JudgeV3 的配对复评，因此不宣称统计性质量提升。

## 6. 当前判断

1. 真实 Harness + Plugin 路线可行，omkc 能正确发现、调用并引用 `query`。
2. 后端返回的是候选池，不是最终 top-k；插件必须做权限过滤、查询词摘录和数量控制。
3. 之前 custom Harness 的负结果不能直接归因于 ReAct 方法；调用链与工具返回格式都是关键变量。
4. 简单题插件与 CLI 打平；复杂题插件答案更完整，值得进入正式配对 benchmark。

## 7. 下一步

- 在当前会话执行 `/reload`，直接使用 `query` 工具。
- 保存真实 omkc 的 tool call / raw return / final answer trace。
- 选择 4–6 道复杂题，做 CLI baseline vs omkc plugin 的同题、同 JudgeV3 配对评测。
- 正式评测前固定插件的 compact/raw 策略，避免把返回格式变化混入模型质量比较。
