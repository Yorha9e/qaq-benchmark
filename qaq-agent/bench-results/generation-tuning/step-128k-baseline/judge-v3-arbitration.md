# judge-v3 冲突仲裁切片（2026-12-03）

> 范围：G0 `verdict_correct_conflict` 18 行（14 个唯一 qid）。  
> 方法：按答案 citations 的 SourceRef，只读查询 `bench.db entries.text`，对 judge 指认的额外细节做原文上下文核验。  
> 产物：`judge-v3-arbitration.jsonl`，SHA-256 `1ff9c8a98e0271307878f457b3f1c7a76d39ee568b8854576414a934ee6853be`。

## 结论

- 18/18 行的**原争议细节**均标注为 `supported_extra`；14/14 唯一 qid 均找到证据上下文。
- judge-v2 的 conflict 主要是“只看标准答案/要点、未看证据包”造成的 false negative，不是原争议细节编造。
- judge-v3 金标准切片额外发现 1 条真实来源归属错误：`erb_basic_0037` 把 SIGABRT 写成 runtime log，证据实际写在 kernel/messages；该行标为 `supported_with_unsupported_attribution`。
- G0/judge-v2 历史分数保留，不覆盖、不静默改分。

## 核验示例

| qid | 证据原文确认 |
|---|---|
| `erb_intra_document_reasoning_0339` | `excluding small totals (< $50/day)` |
| `erb_basic_0031` | `Verify consent manifest`、`approved_by`、`sample_rate` |
| `erb_basic_0084` | `median` |
| `erb_basic_0045` | `7-day sample` |
| `erb_semantic_0268` | `session-affinity`、`duplicate in-flight`、`PR 4821` |
| `erb_constrained_0407` | `X-RW-Idempotency-Encoding`、`base64(uuid)`、`24 hours` |
| `erb_constrained_0395` | PR 2197、`two prod clusters`、BrightCart |
| `erb_constrained_0388` | PR 2147、`250ms`、Nimbus |
| `erb_basic_0146` | `Adaptive reuse scoring`、`default 64`、`28%` |
| `erb_basic_0062` | `aggregation metadata` |
| `erb_basic_0054` | Alex、`rollback checklist`、`2026-03-13` |
| `erb_constrained_0390` | throttle、`11:05 UTC` |
| `erb_basic_0156` | `latency P95`、`token drop rate`、`perplexity`、Sofia Ramos |
| `erb_basic_0037` | `rtm-04`、`nproc`、256、autoscaler、retry backoff、0.4%→15% |

## judge-v3 金标准切片结果

- 配置：`config-step-128k-sse-judge-v3.toml`，证据总字符上限 120000。
- Mode A：8/8 原争议细节 supported；0 unsupported；0 arbitration；0 evidence truncated。
- Mode B：10/10 原争议细节 supported；额外检出 1 条真实 unsupported 来源归属；0 arbitration；0 evidence truncated。
- 结论：切片验证了 judge-v3 能修复 judge-v2 的证据盲区，同时仍能识别真正无依据的额外断言；该 unsupported 条是 true positive，不是 judge 失败。
- 产物：`judge-v3-gold2-mode{A,B}.jsonl` / `.md`。

## judge-v3 输入契约建议

- 固定 `answer_facts` 作为要点覆盖判据。
- 额外事实断言必须对照证据文本核验。
- 证据支持的额外断言不扣分。
- 证据不支持的断言标记 `unsupported_extra` 并判错。
- 无法核验进入仲裁，不静默判错。
- judge 必须获得证据文本或预先核验的“额外断言—证据”映射。
- 新口径产出独立报告，不覆盖 G0/judge-v2。

## 对 G1 的影响

- G1 继续聚焦“断言—证据边界”。
- 失败切片需同时包含真正 unsupported/over-answer 与 judge false negative。
- judge-v3 完成前，G1 主判据优先使用确定性引用/证据指标；judge 类指标只作描述性参考。

## 最终 judge-v3 契约（2026-12-04）

- **独立版本**：`JudgeVersionV3="judge-v3"`，独立 system/user prompt 与 `JudgePromptSHA256V3()`；v2 prompt、hash、`Result.Judge` 和历史指标保持不变。
- **证据输入**：`EvidenceDoc{source_ref,path,section,block_idx,text,status,version}` 由 JSONL sidecar 提供；manifest 路径全部为绝对路径，固定 results/questions 文件 SHA-256、`entries` 表逻辑快照 SHA-256（按 path/section/block_idx/version/status/id/text 确定性排序，WAL 可见提交计入，checkpoint 不改变哈希）、sidecar `evidence_sha256` 与 rows/docs/missing。DB 哈希保守覆盖整个 `entries` 表，无关条目写入也会按设计使 manifest 失效；sidecar 哈希固定 judge 的实际输入。SQLite 查询只读且精确匹配 `(path,section,block_idx)`，缺失 entry 直接失败；qaq-judge-v3 在任何 LLM 调用前校验 sidecar 哈希，并在读取后再次比对以关闭校验/重读窗口。
- **固定要点**：`facts` 数必须与题集 `answer_facts` 完全一致，按规范化文本唯一匹配重排；文本改写时保留模型顺序并标记 `fact_alignment_fallback`，不得静默改变要点数。零要点题模型多写的 facts 丢弃并标记 `zero_fact_extras_discarded`，继续按标准答案/动作/额外断言评判。
- **额外断言**：模型必须逐条输出 `extra_claims[]{claim,support,source_ref,reason}`，`support` 仅允许 `supported|unsupported|unverifiable`。证据明确支持不扣分；完整证据仍不支持或矛盾则 `unsupported` 并判错；歧义、冲突、截断或信息不足则 `unverifiable`。
- **自动正确性**：`correct=1` 当且仅当模型整体 correct=1、全部固定要点 verdict=1、无 unsupported/unverifiable 额外断言，且期望动作/双面/弃答无冲突。unsupported 保留在自动分母并计错；unverifiable 置 `arbitration_needed=true`、排除自动分母并单列仲裁；无证据置 `error="no_evidence"`、fail-closed 且不计分母。所有 error 强制 `correct=0`、`judged=false`，并保留 facts 计数。
- **重试与留证**：解析或契约失败重试一次；记录 raw、retries、`judged`、output truncated、evidence_truncated、prompt hash、model、temperature。证据文本按 `[bench].judge_v3_evidence_char_limit` 截断（默认 48000 字符），未展示部分不得作为“不存在/矛盾”的证据。
- **生成错误**：结果行有 `error`、空答案或 `finish_reason=length` 时，CLI 在调用 LLM 前写入 `generation_error`，计入 `generation_error_rows` 并排除自动分母；空答案优先于 `finish_reason=length` 归因。
- **SourceRef 边界**：v3 sidecar 解析器要求规范十进制 block_idx（拒绝 `01`/`+1`），section 按最后一个 `~` 分隔以支持 section 内含 `~`；生产 `anchor.Parse` 仍按首个 `~` 分隔。本任务不改生产 resolver，该差异仅记录在 v3 证据入口。
- **报告边界**：`qaq-judge-v3` 输出独立 JSONL + summary JSON + Markdown，任一产物已存在即拒绝覆盖；披露 self-judge risk、证据截断、生成错误、仲裁、supported/unsupported/unverifiable 计数与自动分母，并提供 v2/v3 分母对账（`v2_eligible_rows`、按原因分类的 `v3_generation_error_rows`、`v3_no_evidence_rows`、`v3_arbitration_rows`、`v3_automatic_denominator`）。任何 v3 产物都不得覆盖 G0/run3/step/mimo/gov 已发布结果。
