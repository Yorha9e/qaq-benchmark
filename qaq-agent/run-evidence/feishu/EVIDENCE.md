# 飞书 Adapter · 实测证据（run-evidence/feishu/）

> 生成时间：2026-11-28（对抗审核修复后刷新）· 对应 `BUILD-CONTRACT-FEISHU.md` DoD。
>
> **凭证披露（事实陈述，已按 F2 更正）**：
> - **AppSecret**：未出现在任何日志、证据或代码中（代码只打印 `app_secret_set:true` 布尔值）；
>   但它**曾明文落盘**在 `config.toml`（已改为环境变量占位 + 注释「从 env 读」）——**建议后台轮换一次**（用户动作）。
> - **webhook URL**：**曾回显**在本目录 3 处证据（`ws-handshake.log` ×2、`webhook-notify-result.json`、
>   `webhook-notify-signed-result.json`）——原因是 `Settings.Redacted()` 整串回显 URL。
>   **已修**（Redacted 只输出 `webhook_url_set` 布尔）+ **已掩码**（三处证据中的 URL 与 sign 一律替换为 `***`）。
>   该 webhook **已被用户注销**，泄漏的是死凭证，但上述「零泄漏」表述此前不成立，已按事实更正。
> - 仓库当前无 git；`config.toml` / `config-bench.toml` 已加入 `.gitignore`（F3）。

## 1. gofmt / build / vet / test（全绿）

```
gofmt -l internal/feishu/ cmd/qaq-feishu/   # 无输出（已格式化）
go vet ./...                                 # exit 0
go test ./...                                # 全 ok（含 internal/feishu 新增用例）
go build ./...                               # exit 0
```

`internal/feishu` 单测覆盖：卡片六态渲染（`card_test.go`）、webhook 签名参考向量（`sign_test.go`）、
msg_id 幂等 + 落盘回填（`dedup_test.go`）、chat_bindings 解析 + 动态覆盖 + 待绑定（`bindings_test.go`）、
config 加载 + env 覆盖 + Redacted 不泄密（`config_test.go`）、文本提及剥离 + 线程键（`service_test.go`）。

## 2. 卡片样张（六态 + 思考中 + 通知）

`00-thinking.json` ~ `08-notify-gap.json`：由 `qaq-feishu card` 经**真实渲染路径**产出（构造 TurnResult → RenderTurnCard），
与线上同形。A0/A1 含引用锚点 + 信用面板 + ⚠️历史结论标注 + 👍/👎；A2 含项目选项按钮；A3 含甲/乙 + 三按钮；A4 含 GAP 编号。

## 2b. 卡片 JSON 2.0 迁移（2026-11-28）· 真发过审

**动因**：1.0 的 `lark_md` 文本面板在飞书客户端**永远显示为裸 md**（用户实证）→ 信用面板必须改**原生表格**；
故六态 + 思考中 + 通知 + 错误卡**全部**由 JSON 1.0 迁到 **2.0**（`internal/feishu/card.go`）。

**参考件**：`card-2.0-schema.json`（2.0 schema 最小参考 + 铁律 + QAQ 映射 + 两张实发样张全文）。

**真发结果（app bot，chat_id `oc_aa7965f0821ea33b3e2c581c23453eb6`）**：

| # | 操作 | 命令 | 响应 | 留证 |
|---|---|---|---|---|
| 1 | 发答案卡（原生表格面板） | `qaq-feishu send-card -sample 01-A0-answer -chat-id oc_…` | `code=0 success`（`om_x100b7f9f784140a0b36dea214ab410d`） | `card-2.0-send-response.json` |
| 2 | patch 思考中卡 | `qaq-feishu send-card -sample 00-thinking -patch om_…` | `code=0 success` | `card-2.0-patch-thinking.json` |
| 3 | patch 最终卡（**同一张消息二次 patch**） | `qaq-feishu send-card -sample 01-A0-answer -patch om_…` | `code=0 success` | `card-2.0-patch-answer.json` |
| 4 | patch 三按钮卡（A3） | `qaq-feishu send-card -sample 04-A3-conflict -patch om_…` | `code=0 success` | `card-2.0-patch-a3.json` |
| 5 | patch 通知卡（回归） | `qaq-feishu send-card -sample 06-notify-regress -patch om_…` | `code=0 success` | `card-2.0-patch-notify.json` |

> 5 种卡面（答案卡+原生表格 / 思考中 / 三按钮 / 通知 / patch 二次更新）**全部 code:0 过审**；
> 第 2–5 步针对**同一条消息**连续 patch 四次均成功 → 2.0 下 `config.update_multi=true` 语义有效
> （A2 重答路径依赖「同一张消息多次 patch」）。
>
> 读回消息接口（`im.v1.messages/{message_id}`）对 2.0 卡返回**兼容占位**
> 「请升级至最新版本客户端以查看内容」→ 服务端确实按 **2.0 卡**存储（1.0 卡会原样返回 JSON）。

> 第 2–4 步针对**同一条消息**连续 patch 三次均成功 → 2.0 下 `config.update_multi=true` 语义有效
> （A2 重答路径依赖「同一张消息多次 patch」）。
>
> 读回消息接口（`im.v1.messages/{message_id}`）对 2.0 卡返回**兼容占位**
> 「请升级至最新版本客户端以查看内容」→ 服务端确实按 **2.0 卡**存储（1.0 卡会原样返回 JSON）。

**2.0 结构性变更（服务端回调解析未改）**：

| 1.0 | 2.0 | 说明 |
|---|---|---|
| 顶层 `elements` | `body.elements` | 2.0 无顶层 elements |
| `{"tag":"div","text":{"tag":"lark_md",…}}` | `{"tag":"markdown","content":"…"}` | 正文 |
| `{"tag":"note","elements":[…]}` | `{"tag":"markdown","content":"<note>…</note>"}` | 2.0 无 note 元素 |
| `{"tag":"action","actions":[…]}` | 按钮**直接**进 `body.elements` | 2.0 无 action 元素 |
| `button.value` | `button.behaviors[{"type":"callback","value":{…}}]` | **回调载荷键不变**（act/trace_id/corr/chat_id/thread_key/mid/q/project/side）→ `service.go` 未改 |
| `config.wide_screen_mode` | 删除 | 2.0 默认宽屏 |
| `config.update_multi` | 保留 `true` | 同一张消息需多次 patch |
| 信用面板 = lark_md 文本面板 | `{"tag":"table",…}` 原生表格 | 列=引用/状态/credit/sim/回验；**行对象按列名做键**；引用列保留 `#` 净化 |

**未闭环项**：按钮回调的**真人点击**端到端确认（`card.action.trigger` → `event.action.value`）
仍需在服务运行时点一次按钮验证（SDK 解析路径 `CallBackAction.Value map[string]any` 与键名均未变，风险低）。

## 3. 真实 pipeline 驱动的卡片（强证据）

`demo-A0-github.json` + `traces/t_b683c5eab34438b0.jsonl`：由 `qaq-feishu demo` 连**真实 LLM（127.0.0.1:51142）+ 真实服务端（127.0.0.1:8096, bench-token）**
跑完整一轮管道（turn_start→attribution→retrieve→trigger→citation_recheck→generate→turn_end），
结果 action=A0、answer_credit=0.976、citations 命中期望 doc，再经飞书卡片渲染器出图。证明卡片 glue 消费真实管道输出无误。

## 4. webhook 真发通知卡（真实请求，留响应证据）

- `webhook-notify-result.json`：**未签名** interactive 卡 POST 到配置的 webhook URL。
- `webhook-notify-signed-result.json`：**带签名**（`timestamp`+`sign`）interactive 卡 POST（签名密钥用演示值占位，非真实密钥）。

两次均到达飞书端点（HTTP 200），飞书返回：

```json
{"code":19007,"msg":"Bot Not Enabled"}
```

签名正确性独立验证：请求中的 `sign` 与 openssl 独立重算 `base64(HMAC_SHA256(key="{ts}\n{secret}", msg=""))` **逐字一致**（见下）。

```
recomputed: ***（sign 已掩码）
in-request: ***（sign 已掩码）   MATCH ✓（掩码前逐字一致）
```

**结论**：webhook 通知面代码路径（组包→签名→POST→解析响应）已打通并触达飞书；当前卡在**飞书侧自定义机器人被停用**
（code 19007，与签名无关——未签名/带签名/错签名均返回同一 19007）。需运营方在群里重新启用该自定义机器人（见 runbook §6 待联调）。

## 4b. app bot 通知通道（契约修订后的通知面主通道）

契约修订：自定义机器人 webhook **已注销** → 回归结果 / 知识更新 / GAP 登记统一走
**app bot 发群**（`im:message:send_as_bot`，`Im.Message.Create` + `ReceiveIdType=chat_id`），
目标群取自 `[feishu].chat_bindings`。

- `appbot-notify-result.json`：**真实**调用飞书发消息接口（`qaq-feishu notify -via bot`）的留证。
  结果：`code=230001 invalid receive_id` —— 鉴权通过（tenant_access_token `code=0`）、请求组装正确，
  **仅目标 chat_id 无效**（探针用的是占位 `oc_probe_placeholder`：bot 尚未被拉进任何群，
  且应用未开通 `im:chat:readonly`，无法列出 bot 所在群 → 真实 chat_id 属**用户动作**）。
- 已验证的边界：`[feishu].webhook_enabled=false`（默认）时 `-via webhook` 直接被拒
  （`webhook 通道未启用`），通知面**不会**误走已注销的 webhook。
- **超时布防（N1）**：通知路径两层设限——SDK/HTTP 层 `lark.WithReqTimeout(10s)`（`http.Client.Timeout`）、
  ctx 层 `context.WithTimeout(10s)`（覆盖取 token + 发消息全过程）。
  网络黑洞时通知**按时返回错误**（不阻塞到 OS TCP 超时），主流程不受拖累；
  单测见 `TestNotifyBotTimeoutReturnsOnTime` / `TestLarkClientReqTimeoutApplied`。
- 真实入群发送待用户配合：① 应用发版并开通 `im:message:send_as_bot`；② bot 拉进目标群；
  ③ 把该群 chat_id 写进 `[feishu].chat_bindings`（见 RUNBOOK §6/§7）。

## 5. 长连接握手（ws 连上飞书并保持）

`ws-handshake.log`：`qaq-feishu run` 启动后，SDK ws 客户端打印 `[client ready]`，服务回调打印 `feishu: 长连接就绪`，
连接保持约 20s（`timeout` 主动kill，exit 124）无 error / 无重连循环 / 无 panic；app_id 已遮蔽（`cli_ab****b4`），
AppSecret 明文**未出现**在日志或任何输出中（代码只打印 `app_secret_set:true` 布尔值）。

> 本日志中的 `webhook_url` 字段原为**完整 URL 回显**（F2 泄漏点），现已按事实掩码为 `***`；
> 代码侧已改为只输出 `webhook_url_set` 布尔值（`Settings.Redacted()`）。

**未收到事件属预期**：本轮未发布事件订阅版本、也无用户 @bot，故握手成功但无 `im.message.receive_v1` 事件流入
（见 runbook §5 发布版本 + §6 联调步骤）。

## 6. 端到端问答联调

状态：**待用户配合**（需把 bot 拉进群 + 用户发一条 @bot 消息）。本地已用 `demo` 子命令以真实管道产出等价卡片（见 §3），
联调步骤见 `FEISHU-RUNBOOK.md` §6。

## 7. 清理后自检清单（对抗审核修复后重出）

| # | 检查项 | 方法 | 结果 |
|---|---|---|---|
| 1 | 单测全绿 | `go test -count=1 ./...` | ✅（`internal/feishu` 39 项 PASS） |
| 2 | gofmt / build / vet | `gofmt -l .` / `go build ./...` / `go vet ./...` | ✅ 无输出 / exit 0 / exit 0 |
| 3 | 证据目录无 webhook URL / sign | 对 URL 与 sign 的特征片段做全目录检索 | ✅ 0 命中（已掩码） |
| 4 | 仓库无 AppSecret 明文 | 对 AppSecret 特征片段做全仓检索（排除 bin/） | ✅ 0 命中（config.toml 已改 env 占位） |
| 5 | 全仓无 webhook URL 片段 | 对 URL 特征片段做全仓检索（排除 bin/） | ✅ 0 命中（契约文档与证据均已掩码） |
| 6 | webhook 通道默认关闭 | `qaq-feishu notify -via webhook` | ✅ 被拒：`webhook 通道未启用` |
| 7 | app bot 通道可达 | `qaq-feishu notify -via bot` | ✅ 到达飞书（code=230001 仅占位 chat 无效） |
| 8 | config 防入仓 | `.gitignore` 含 `/config.toml` `/config-bench.toml` | ✅ |
| 9 | A2 按钮上限 | 单测 `TestA2ClarifyCardCapsButtons`（13 项目 → ≤5） | ✅ |
| 10 | noop 落 correction feedback | 单测 `TestNoopButtonCarriesQuestion` / `TestNoopFeedbackContent` | ✅ |
| 11 | dedup 异步落盘幂等 | 单测 `TestDedupAsyncPersistenceIdempotent` / `…BatchWritesAllIDs` | ✅ |
| 12 | Redacted 掩码 | 单测 `TestSettingsRedactedMasksWebhookURL` | ✅ |
| 13 | 偏离声明与事实一致 | README §7 + RUNBOOK §9（第 5 条：契约修订落实方式） | ✅ 已同步 |
| 14 | 卡片全量 2.0 | 单测 `TestCardsUseSchema20` / `TestCardsHaveNoLegacyTags` | ✅ 样张全部 schema=2.0、无 1.0 标签 |
| 15 | 信用面板为原生表格 | 单测 `TestCreditPanelIsNativeTable` + 真发 `code=0` | ✅ table/列名做键/# 净化 |
| 16 | 按钮走 behaviors[callback] | 单测 `TestButtonsUseCallbackBehaviors` | ✅ 回调载荷键与 1.0 一致（service.go 未改） |
| 17 | 2.0 卡真发 + patch 过审 | `qaq-feishu send-card`（send ×1 / patch ×4，5 种卡面） | ✅ 全部 `code=0 success`（见 §2b） |
