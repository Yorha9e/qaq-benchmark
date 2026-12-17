# G0 失败样例分析（2026-12-03）

> 范围：`full-enhanced-mode{A,B}-r1-final.jsonl`、B2 离线复算与 judge-v3 金标准切片。

## 1. 路由与串扰

| 指标 | Mode A | Mode B |
|---|---:|---:|
| action accuracy | 136/205 | 144/205 |
| A0 / A1 / A2 / A3 / A4 | 193 / 1 / 0 / 5 / 6 | 165 / 0 / 32 / 6 / 2 |
| crosstalk questions | 32/165 | 3/168 |
| B5 | 77/133 | 84/148 |
| B5 ∩ crosstalk | 7 | 0 |

- Mode A 串扰远高于 Mode B，但只有 7 道串扰题同时落入 B5；**引用纪律可能显著降串扰，对 B5 的收益上限有限**。
- Mode B 的 3 道串扰均为补充题，且多数引用 `global` 通用规则/术语，可能是合理背景被当前指标标红，不能一律视为错误。

## 2. Mode A 串扰样例

- `erb_semantic_0292`：答案明确“现有证据不足”，仍引用五条不相关的容量采购、decode、吞吐、量化证据。
- `erb_metadata_0014`：无法确定 PR，仍引用 API surface、Slack 缓存讨论等间接材料。
- `erb_conflicting_info_0414`：声明无 INC-9821 记录，却引用其他 incident 的 OOM/driver 证据。
- `erb_completeness_0448`：回答日志保留例外时混入数据驻留例外文档，存在外域证据堆叠。

共同模式：**否定/弃答时仍做“证据巡览”，把不直接支撑当前断言的背景材料写入引用**。

## 3. judge-v3 金标准切片发现

- 18 条 `verdict_correct_conflict` 的原争议细节均能在证据原文中找到；judge-v2 存在系统性证据盲区 false negative。
- judge-v3 在修复 false negative 的同时，额外检出 1 条真实来源归属错误：`erb_basic_0037` 把 SIGABRT 写成 runtime log，证据实际写在 kernel/messages。
- 因此失败切片必须同时包含：真正 unsupported/over-answer，以及 judge false negative；不能再用 judge-v2 的 B5 作为唯一调优基线。

## 4. G1 候选假设：断言—证据边界

- 唯一变量：只保留证据直接支持的断言与引用；删除、降级或标记无依据补充。
- 重点：over-answer/unsupported specifics；否定、弃答、背景引用的直接性作为同一约束的一部分。
- 允许：解释项目例外/覆盖关系时引用 global 规则；直接支持否定结论的证据引用。
- 主判据：unsupported/over-answer slice、crosstalk questions/citations。
- 护栏：B5、ref_strict、judge-v3 accuracy、machine_ok、A0/A3/A4、current/stale、token、latency。
- 预期边界：该改动主要改善事故成本与可审计性，不应宣称能解决大部分 B5。
- 待定：G1 升 `gen-v4` 还是作为 gen-v2 的实验 assembler；在 judge-v3 全量复评完成后冻结候选契约。
