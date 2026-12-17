# 飞书 Adapter · 清理后自检清单（对抗审核修复后重出）

> 对应 `BUILD-CONTRACT-FEISHU.md`（含 2026-11-28 契约修订）与 `FEISHU-RUNBOOK.md` §9。
> 执行时间：2026-11-28（修复 F1–F10 后）。所有结论均为**真实执行**所得；失败/边界如实标注。

## A. 静态检查

| # | 项 | 命令 | 结果 |
|---|---|---|---|
| A1 | 格式 | `gofmt -l .` | ✅ 无输出 |
| A2 | 编译 | `go build ./...` | ✅ exit 0 |
| A3 | 静态检查 | `go vet ./...` | ✅ exit 0 |
| A4 | 单测 | `go test -count=1 ./...` | ✅ 全 ok（`internal/feishu` **39 项 PASS**） |

## B. 凭证与泄漏

| # | 项 | 方法 | 结果 |
|---|---|---|---|
| B1 | 仓库无 AppSecret 明文 | 对 AppSecret 特征片段全仓检索（排除 `bin/` 与二进制库） | ✅ 0 命中（`config.toml` 已改 env 占位） |
| B2 | 仓库无 webhook URL 片段 | 对 URL 特征片段全仓检索 | ✅ 0 命中（`config.toml` 已清空 URL；契约文档与证据已掩码） |
| B3 | 证据目录无 sign 明文 | 对 sign 特征片段检索 `run-evidence/feishu/` | ✅ 0 命中（`MaskSign` 掩码 + 历史证据人工掩码） |
| B4 | `Settings.Redacted()` 不回显 URL | 单测 `TestSettingsRedactedMasksWebhookURL` | ✅ 只输出 `webhook_url_set` 布尔 |
| B5 | 落证 sign 掩码 | 单测 `TestMaskSignMasksSignField` | ✅ `sign` → `***`，其余字段不变 |
| B6 | config 防入仓 | `.gitignore` | ✅ 含 `/config.toml`、`/config-bench.toml` |
| B7 | AppSecret 改 env 占位 | `config.toml` + loader | ✅ 文件值留空 + 注释「从 env 读」；loader env 覆盖/回落（单测 `TestSettingsEnvFallbackWhenFileValueEmpty`） |

## C. 契约修订落实（webhook 已注销 → app bot 发群）

| # | 项 | 方法 | 结果 |
|---|---|---|---|
| C1 | app bot 通道真实调用 | `qaq-feishu notify -via bot` | ✅ 到达飞书（鉴权 code=0、请求组装正确）；**目标 chat 为占位值** → 飞书回 `230001 invalid receive_id`（留证 `appbot-notify-result.json`） |
| C2 | webhook 默认关闭 | `qaq-feishu notify -via webhook` | ✅ 被拒：`webhook 通道未启用（需 webhook_enabled=true 且 webhook_url 非空）` |
| C3 | 开关语义 | 单测 `TestHasWebhookRequiresEnabledSwitch` | ✅ 开关 ∧ URL 非空 |
| C4 | `notify` 为真实总开关 | 代码路径 + 手工验证（C2 在 notify=false 时同样被拒） | ✅ 发送前检查 |
| C5 | 通知目标群取自 chat_bindings | 单测 `TestNotifyTargetsFromChatBindings` | ✅ 字典序确定性 |

## D. 交互面与稳健性

| # | 项 | 方法 | 结果 |
|---|---|---|---|
| D1 | A2 按钮上限 | 单测 `TestA2ClarifyCardCapsButtons`（13 个项目） | ✅ 按钮 = 4 项目 + 「其他项目」= 5（≤5），并提示候选总数 |
| D2 | noop 落 correction feedback | 单测 `TestNoopButtonCarriesQuestion` / `TestNoopFeedbackContent` | ✅ 按钮带 trace_id/原问题；内容 `换问法:<原问题>` |
| D3 | A3 反馈可读标签 | 单测 `TestSideLabel` | ✅ 甲/乙/都不对 |
| D4 | dedup 异步落盘幂等 | 单测 `TestDedupAsyncPersistenceIdempotent` / `TestDedupAsyncBatchWritesAllIDs` | ✅ 内存判定同步、落盘后台批量（空闲 200ms 刷盘）、重启回填一致、不丢 id |
| D5 | 退出 flush | `Service.Run` 退出路径调用 `dedup.Close()` | ✅ |
| D6 | **app bot 通知路径超时布防（N1）** | 单测 `TestNotifyBotTimeoutReturnsOnTime`（假传输黑洞）/ `TestLarkClientReqTimeoutApplied`（本地黑洞端点 + 生产 client 构造）/ `TestBotTimeoutsBounded` | ✅ ctx 层 300ms 按时返回错误；SDK 层 `WithReqTimeout` 生效（`Client.Timeout exceeded`）；两层超时均 ≤30s |

## E. 接线与文档

| # | 项 | 状态 |
|---|---|---|
| E1 | `cmd/qaq` 三处触发点（regress / ingest-supersede / feedback-gap）经 app bot 发通知 | ✅ 仅 cmd 层；开关关闭或无绑定群时静默跳过、失败只写 stderr |
| E2 | README §7 + RUNBOOK §9 增偏离第 5 条（修订落实方式） | ✅ |
| E3 | RUNBOOK §1/§5/§6/§7 通知面描述改为 app bot | ✅ |
| E4 | EVIDENCE.md / FINAL-REPORT.json 的 secret_leak 表述改事实 | ✅（AppSecret 未出现在日志证据但曾明文落盘；webhook URL 曾回显、已修并掩码；webhook 已注销） |
| E5 | FINAL-REPORT.json 单测数与实况一致 | ✅ 39 |

## F. 仍待用户配合（诚实边界）

> 说明：N1 超时修复后的**线上真实调用**无法在本轮复测——AppSecret 已按 F3 改为环境变量注入、
> 仓内不再有明文（临时副本已删）。N1 只增加超时（不改变请求组装/鉴权/通道），
> 其行为由假传输 + 本地黑洞端点单测覆盖（见 D6）。线上复测需用户 `export QAQ_FEISHU_APP_SECRET=...`。

1. **真实入群发送**：bot 尚未在任何群；应用未开通 `im:chat:readonly`（无法列出 bot 所在群 → 取不到真实 chat_id）。
   需：① 发版并开通 `im:message:send_as_bot`；② 把 bot 拉进目标群；③ 把该群 chat_id 写入 `[feishu].chat_bindings`。
2. **端到端问答联调**（@bot 消息 → 答案卡 → 按钮反馈）：同上，需用户在群里发一条 @bot 消息。
3. **AppSecret 轮换**：曾明文落盘于 `config.toml`，建议后台轮换一次。
