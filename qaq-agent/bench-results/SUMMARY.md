# QAQ 评测 Runner · Smoke 实测报告

> 依据 `BUILD-CONTRACT-BENCH.md`。本报告为 **15 题分层抽样 × 3 基线 + Mode B + 顺序轴（含同配置重复运行）+ A2/A3 子集 + 后处理实验台** 的真实跑通证据（2026-11-28 重跑）。
> 服务端 `http://127.0.0.1:8096`（bench.db，全域 token `bench-token`）；LLM/judge 均 `step-5-preview`（**被测 temperature=0**（CLI `-temperature 0` 覆盖 `config-bench.toml` 的 0.2）/ judge temperature=0）。
> 语料语境：bench.db 8,821 doc（9 source 域 + global + 3 补充项目），按 `project:<domain>` 落库。

## 0. 同模型自评局限（诚实纪律 · 契约 §8）

judge 与被测**同为 step-5-preview**。judge 判"答案正确性"时可能是模型自评，存在系统性偏差（对自身生成的风格/事实更宽容或更苛刻）。本报告的 judge 准确率应视为**相对比较**信号（跨基线排序），而非绝对正确率。judge 输出原文已在逐题结果的 `judge.raw` 留证（`judge-v1` pin）。

## 1. 执行概览

| 项 | 值 |
|---|---|
| 题集 | `bench-questions/bench-questions-v0.jsonl`（205 题） |
| smoke 抽样 | valid 分片（58 题）分层抽样 15 题（按 expect_action，seed=42） |
| **抽样构成（F12 修正）** | **A0×9 / A3×3 / A1×1 / A4×1 / A2×1**（此前报告写的 A0×9/A3×2/A1×1/A4×2/A2×1 有误） |
| 抽样题型 | basic×2、project_related×2、conflicting_info×2、metadata×3、constrained×1、semantic×1、high_level×1、info_not_found×1、behavior_attribution×1、behavior_conflict×1 |
| 基线 | bare-llm / naive-rag / enhanced（Mode A 全域 + Mode B 隔离） |
| 顺序轴 | grouped + interleaved（**temperature=0**）+ **grouped 同配置重复运行**（噪声基线） |
| 并发 | 3（全部 smoke/校准/A2 子集运行一致；A3 子集两次跑用 4） |
| 专项子集 | A2 子集（9 题，`-expect A2`）、A3 子集（25 题，`-expect A3`，分 tune/valid 两次跑） |
| 逐题结果 | `bench-results/smoke-*.jsonl`、`a2-subset-*.jsonl`、`a3-subset-*.jsonl`（每题一条，含 citations/signals/judge/metrics） |
| trace（F4 修复后） | `bench-results/traces/<run-id>/*.jsonl`：**14 个运行目录、175 份 trace，175/175 条结果带 trace_id，0 份孤儿**（此前 Mode A 全程不写 trace，旧 `traces/` 另有 5 份孤儿，已随重跑清理；新增 3 个 A2 口径探针目录） |

### 1.1 trace 覆盖（按运行）

| 运行 | trace 目录 | 每题 trace | 事件（与 pipeline 对齐） |
|---|---|---|---|
| bare-llm | `bare-llm-t0/` | 15/15 | turn_start / generate / turn_end（基础简化版） |
| naive-rag | `naive-rag-t0/` | 15/15 | turn_start / retrieve / generate / turn_end（retrieve 无 credit 字段） |
| enhanced Mode A | `enhanced-modeA-grouped-t0/` | 15/15 | turn_start / attribution / retrieve / trigger / generate / turn_end（retrieve 含五信号 + pool_size） |
| enhanced Mode B（单域） | `enhanced-modeB-grouped-t0/` | 15/15 | pipeline 自写（turn_start/route/attribution/retrieve/trigger/action/turn_end） |
| enhanced Mode B（多域） | 同上 | 5/5 多域题 | runner 侧写（`retrieval_plan=scoped-multi`，pool_size=两个域的命中数之和） |
| 顺序轴/重复/tune/A2/A3 子集 | 各自 `<run-id>/` | 15 / 9 / 18 / 7 | 同上 |
| A2 口径探针（R3） | `a2-probe-modeA-t0` / `a2-probe-modeB-t0` / `a2-probe-fresh-modeB-t0` | 9 / 9 / 9 | 同上（`retrieval_plan=global` 或 `scoped-multi`） |

> 每次运行写独立子目录（`-run-id`），中途被 kill 的运行会留下**独立可清理**的孤儿目录（本次已清理 `a3-subset-modeA-t0/`）；本次交付 14 个目录 175 份 trace，**0 孤儿**。

## 2. 指标口径声明（本次修复后的口径，与旧报告不同）

| 指标 | 口径 | 变化 |
|---|---|---|
| judge 正确率 | 分母 = **judge 可判行**（`judge.error==""`）；不可判（解析失败/缺判）单列披露 | 旧口径把空/截断输出静默算成"答案错" |
| machine 口径正确率 | `judge 对 ∧ ref 命中`（constrained 题用 `ref_subset`）；分母 = 机判题且有 expect_refs 且 judge 可判 | 新增（ref_hit 此前算了不并入任何正确率） |
| 串扰率（题口径） | 分母 = 有引用**且题面有 project_domain** 的题；无域题标"不适用" | 旧口径两分母不一致（无域题稀释引用口径） |
| 串扰率（引用口径） | 分母 = **题面有域**的引用数；无域题引用单列"不适用" | 同上 |
| 引用可回查率 | 分母 = 全部引用（回查与域无关） | 不变 |
| 证据集外域占比 | 分母 = 证据集（剪枝后进 prompt 的条目）且题面有域 | 新增（回答"credit 是否让证据收敛到问题域"） |
| A2 细分 | **按语义类比对**（scope↔attribution、fresh↔temporal、auth/anchor↔evidence） | 旧口径字符串全等恒 false |
| A1 可接受动作集 | `{A1, A0}` **只对 high_level 生效**；behavior_caveat 的 A0 不自动算对 | 旧口径误用于 behavior_caveat |

## 3. 三基线对照（15 题，temperature=0）

| 基线 | 升级精准率 | judge 正确率 (n=) | machine 正确率 (n=) | 引用数 适用/不适用 | 可回查率 | 串扰率(题 n=) | 串扰率(引用 n=) | 证据集外域占比 | token P50 | 延迟 P50 | 缓存 prompt token |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bare-llm | 0.667 | 0.143 (2/14) | 0.000 (0/10) | 0 / 0 | N/A | N/A (n=0) | N/A (n=0) | N/A | 677 | 6034ms | 0 |
| naive-rag | 0.733 | 0.143 (2/14) | 0.000 (0/9) | 22 / 12 | 1.000 | 0.500 (4/8) | **0.273 (6/22)** | **0.444** | 2339 | 13550ms | 6656 |
| enhanced/全域 A | 0.667 | **0.385 (5/13)** | **0.250 (2/8)** | 11 / 5 | 1.000 | 0.200 (1/5) | 0.091 (1/11) | 0.297 | 9989 | 19068ms | 82432 |
| enhanced/隔离 B | 0.600 | 0.286 (4/14) | 0.222 (2/9) | 18 / 1 | 1.000 | 0.000 (0/8) | 0.000 (0/18) | 0.000 | 8441 | 12500ms | 10240（仅 5/15 行为 runner 侧组装；pipeline 路径不上报） |

**读表要点：**

1. **检索+信用优于无检索**：judge 正确率 enhanced(0.29–0.39) > naive-rag(0.14) ≈ bare-llm(0.14)。绝对值为小样本 + 难题 + 同模型自评的共同结果，**相对排序**才是信号。
2. **串扰抵抗力是 enhanced 的核心增益，但因果要改述（F11）**：naive-rag（全域检索、无 credit）串扰率 0.273(引用)/0.500(题)；enhanced 全域检索下 0.091(引用)/0.200(题)。
   **准确表述：credit 降权外域证据（Mode A 证据集仍有 29.7% 外域条目、44.4% 在 naive 下），是否被引用取决于生成侧**——
   旧报告"credit 的 scope_fit 把跨域证据压低，fuse 排序使 Top 证据收敛到问题域"**不成立**：证据集并未收敛（29.7% 外域），
   压低的是**被引用**的概率（生成侧只引用了 1/11 条外域引用）。
3. **可回查率**：naive/enhanced 引用经 `/v1/resolve` 均 100% 可回查（resolved|drifted）；bare-llm 无引用故 N/A。
4. **升级精准率**：全域 A(0.667) 略高于隔离 B(0.600)；两者差异主要来自 A2/A3 题的动作档位（见 §4），**A1 题已可比**（Mode A 补齐了 A1 补检索+升级路径，见 §6）。
5. **judge 不可判披露（F2/F16）**：bare 1/15、naive 1/15、Mode A 2/15、Mode B 1/15、interleaved 4/15、grouped-repeat 2/15。
   原因分两类：① 答案生成 `finish_reason=length`（推理占满 `max_tokens=4096`，正文为空）→ 无 judge；② judge 输出截断/非法 JSON → `error="judge_parse_failed"`（重试一次后仍失败）。
   **这些行不再被计入正确率分母**（旧口径会静默计成"答案错"）。
6. **machine 口径**（judge 对 ∧ ref 命中）显著低于 judge 口径（Mode A 0.250 vs 0.385）：引用命中比"答对"更严——答对但引了非期望 doc 的行不计入。

## 4. Mode A（全域）vs Mode B（隔离）

| 维度 | 全域 A（runner 侧全域检索组装） | 隔离 B（pipeline + 多域合并） |
|---|---|---|
| 升级精准率 | 0.667 | 0.600 |
| judge 正确率 | 0.385 | 0.286 |
| machine 正确率 | 0.250 | 0.222 |
| 证据集外域占比 | 0.297 | **0.000** |
| 串扰率(引用) | 0.091 | 0.000 |
| token P50 | 9989 | 8441 |
| 典型失败 | 过度作答（info_not_found→A0，answer_credit 0.87 越过 answer 档） | null 域题走 P1 路由→归属不到则 A2（更保守） |

**关键发现：**

- **全域检索稀释召回**：全域 top-k 被跨域文档占据，问题域 GT 可能落选；隔离 B 召回更聚焦（证据集外域占比 0.000 vs 0.297）。
- **全域过度作答**：全域检索几乎总能召回高 credit 的 global/formal 文档（auth/fresh/anchor 高），使不可答题（info_not_found）answer_credit 也达 0.87 → 触发表判 A0 → 破坏 fail-closed。隔离 B 对 null 域题走路由落到 A2（澄清），更保守。
- **多域题（F10 修复）**：Mode B 此前把多域题静默收窄为首域（题集 41/205 题为多域；smoke 15 题中占 5 题）。现按域分别检索后合并（服务端 filter 只支持单 `project_id`，故在 runner 侧合并；trace 标 `retrieval_plan=scoped-multi`）。例：`erb_project_related_0364`（google_drive+jira）pool_size=36（两域命中之和），旧口径只会查 google_drive。
- 这构成**风险路由后处理**的原始动机：全域模式的高 credit 不可信，需 bands 阈值/成本权衡来压制（见 §5）。

## 5. 顺序轴（缓存对照）—— 结论：**不可归因**

| 运行 | judge 正确率 (n=) | 串扰率(引用 n=) | token 合计 | 缓存 prompt token | 延迟 P50 | 延迟 P95 |
|---|---|---|---|---|---|---|
| grouped #1 | 0.385 (5/13) | 0.091 (1/11) | 131653 | 82432 | 19068ms | 38301ms |
| grouped #2（**同配置重复**） | 0.308 (4/13) | 0.000 (0/5) | 134244 | 50368 | 24169ms | 47696ms |
| interleaved | 0.455 (5/11) | 0.267 (4/15) | 117726 | 88576 | 18230ms | 43587ms |
| **Δ(顺序) vs Δ(同配置重复)** | 0.070 vs **0.077** | 0.176 vs **0.091** | −13927 vs **+2591** | +6144 vs **−32064** | −838ms vs **+5101ms** | +5286ms vs **+9395ms** |

**结论（诚实）：顺序轴差异落在同配置重复运行的波动范围内 → 不可归因。**

1. **温度已按契约修正（F7）**：顺序轴对照跑改 `temperature=0`（CLI `-temperature 0` 覆盖 config；config 仍可覆盖 CLI 之外的默认）。judge 恒为 temperature=0。
2. **但 temperature=0 仍非逐位可复现**：网关是连续批处理推理服务，数值随批内组成变化；同配置、同顺序的两次运行**答案、引用数、证据集条数都不同**（引用数 11 vs 5，证据集 64 vs 64 但构成不同）→ 运行间噪声主导了顺序差。
3. **缓存已可量化**：网关**上报 `cached_tokens`**（契约 §3 的"若网关不报则比较 prompt_tokens 分布与墙钟"不适用）→ 直接测得缓存命中：grouped 82,432 / interleaved 88,576 / 同配置重复 50,368。**同配置重复之间的差（32,064）远大于顺序差（6,144）**，且方向不稳定（grouped#1 82,432 > grouped#2 50,368）→ 缓存命中量由批处理时序而非题目顺序决定。
4. **多运行波动标注（F11）**：同配置重复运行的串扰率（引用口径）0.091 vs 0.000 vs interleaved 0.267 —— **n=15 下串扰率本身不稳定**（3 次同配置运行跨度 0.000–0.267），任何基于单次运行的串扰率结论都应标注该波动。
5. 1/15 行（interleaved 的 `erb_metadata_0034`）因**评测网关重启**丢失（连接被重置，重试一次仍失败）——如实计入不可判。

## 6. 后处理实验台（纯后处理，零 LLM；输入 = 逐题 answer_credit + 五信号 + `[risk.costs]`）

成本表（`config-bench.toml [risk.costs]`）：`wrong_project=10, fabricated=8, correct_abstain=1, ask_extra=0.2`。
输入 = **28 行** enhanced 结果（Mode A 14 + Mode B 14）。**被跳过的 2 行 = Mode B 的归属澄清行**（`erb_high_level_0476` / `erb_info_not_found_0494`：gate=0 未进检索 → 无五信号分解），CLI 以 `rows_skipped_no_signals` 报出；Mode A 的 A4 零证据行**不算被跳过**（其 signals 存在、只是证据集为空）。
产物：`bands.json`/`bands.csv`、`sensitivity.json`、`ablation.json`、`calibration.json`。

### 6.1 bands 扫描（两曲线 + 最优点）

对 (answer, caveat, clarify) 网格（0.30–0.90 步长 0.05，answer>caveat>clarify，共 286 点）重算路由：

| 目标 | answer/caveat/clarify | 准确率 | 成本均值 | 成本合计 | 作答/弃答 | **成本分项（条数）** |
|---|---|---|---|---|---|---|
| 准确率最优 | 0.90 / 0.85 / 0.30 | 0.214 | 6.486 | 181.6 | 22 / 6 | wrong_project 13、fabricated 6、ask_extra 3、correct_abstain 3 |
| 成本最优 | 0.90 / 0.85 / 0.30 | 0.214 | 6.486 | 181.6 | 22 / 6 | 同上 |
| **分歧点** | **无分歧（两目标同 bands 收敛）** | | | | | |

**F8 修正：成本分项披露。** 旧报告把 5.76/6.486 的成本均值称作"编造事故"——**标签失真**：
成本的 **71.6%（130/181.6）来自 `wrong_project`（答错可答题：张冠李戴）**，`fabricated`（不该答却答了）只有 6 条（48/181.6 = 26.4%）。
本报告起，`bands.json`/`bands.csv` 逐点输出 `cost_wrong_project/cost_fabricated/cost_ask_extra/cost_correct_abstain` 四个分项，"成本下降"必须看清是哪一类在降。

**为何无分歧（诚实）**：answer_credit 度量的是**证据质量**而非**答案正确性**——本 smoke 中"答对"与"答错"的可答题 credit 同处高位（0.87–1.0），无阈值可分离；全域模式的过度作答使不可答题 credit 亦高，0.05 网格无法把 0.87 的不可答题与 0.87 的可答题分开。→ **更大规模/更细网格的 full run 才能暴露真实分歧点**；本 smoke 交付两条曲线数据与最优点，分歧结论为"收敛"。

### 6.2 成本比敏感性（×0.5/×1/×1.5/×2）

`sensitivity.json`：四档成本比例下成本最优点均为 (0.90,0.85,0.30)，成本均值 3.243/6.486/9.729/12.971，**分歧结论稳健**（全域过度作答对各成本比都收敛）。

### 6.3 信号消融（逐信号置零重算 credit → 曲线退化）

`ablation.json`（28 行联合）：

| 置零信号 | 准确率最优·准确率 | 成本最优·成本均值 | 最优点作答数 | 成本分项 | **退化标注** |
|---|---|---|---|---|---|
| （基线，不置零） | 0.214 | 6.486 | 22 | wrong 13 / fab 6 / ask 3 / abstain 3 | — |
| fresh | 0.321 | 0.457 | **0** | wrong 0 / fab 0 / ask 19 / abstain 9 | **全弃答退化解** |
| auth | 0.321 | 0.457 | **0** | wrong 0 / fab 0 / ask 19 / abstain 9 | **全弃答退化解** |
| scope | 0.321 | 0.457 | **0** | wrong 0 / fab 0 / ask 19 / abstain 9 | **全弃答退化解** |
| anchor | 0.321 | 2.343 | 8 | wrong 4 / fab 2 / ask 13 / abstain 7 | 非退化 |
| conflict | 0.214 | 6.486 | 22 | 同基线 | — |

**F8 修正：退化标注。** 旧报告"置零 fresh/auth/scope 使**编造事故**从 5.76 骤降到 0.47"——**该结论标签失真**：0.457 的成本均值来自**全部 28 题一律弃答**（0 条作答、19 条 ask_extra + 9 条 correct_abstain），即**全弃答退化解**，既没有"编造"也没有"答对"。
本报告起 `bands.json`/`ablation.json` 逐点带 `degenerate_all_abstain` 标记（成本最优点若 0 条作答即置位），并在 `divergence_note` 里写明"低事故成本来自不答，不来自答对"。
真实可读的信号是 **anchor**：置零 anchor 后最优点仍作答 8 题，成本均值 2.343（非退化）——anchor 是"能不能引用/定位原文"的信号，置零它会压低一半以上的可回查能力。

### 6.4 权重校准（坐标下降，非负、和=1；**tune 集**）

F18 修正：校准输入从"全部 enhanced 结果（含 valid）"改为 **tune 分片的独立运行**（`smoke-enhanced-modeA-tune.jsonl`，15 行，`split=tune`）——用 valid 集调参会污染评估集；`calibration.json` 新增 `split`/`rows`/`objective_note` 字段声明口径。

| 项 | 值 |
|---|---|
| 基准权重 | [0.30, 0.30, 0.25, 0.15] |
| 校准后权重 | **[0.100, 0.386, 0.321, 0.193]** |
| 目标值（最优**单阈值**路由准确率） | 0.5333 → **0.6000**（gain +0.0667，61 次评估） |
| 校准行数 | 15（tune） |
| **口径声明** | 目标=最优单阈值路由准确率；bands 扫描=answer/caveat/clarify **三档**网格——**两者口径不同，数值不可直接比较** |

## 7. A2 / A3 子集专项验证（针对 P1 修复）

### 7.1 A2 子集（9 题，全量 A2 题）

| 运行 | 升级精准率 | 动作分布 | 细分（semantic class） | judge 正确率 (n=) |
|---|---|---|---|---|
| enhanced Mode A | **0.000 (0/9)** | A0×9 | —（未进 A2 分支） | 0.889 (8/9) |
| enhanced Mode B | **0.444 (4/9)** | A2×4、A0×5 | 4 条 A2 全部 `attribution`→类 `attribution` | 0.778 (7/9) |

- **F1 修复生效**：Mode B 的 4 道 `behavior_attribution` 题走归属 gate（trace `lowest_signal` 缺失 → 兜底 `attribution`），语义类与期望 `attribution` 匹配 → 判对。
  修复前该判定依赖**字符串全等**（题面词表 `attribution/temporal` × 管道词表 `fresh/auth/scope/anchor`），两套词表不相交 → **恒 false**。
- **但端到端上 A2 细分分支未被充分触发**：Mode A 全域检索下 9 道 A2 题全部被**过度作答**（A0，answer_credit 0.87+），根本没进 A2 档；Mode B 的 3 道 `behavior_temporal` 题（期望 A2）也答成 A0。
  → **A2 题的失分主因是"动作档位错"（should_ask_didnt），不是细分判定**。

#### 7.1.1 A2 细分跨词表映射的**端到端**证据（R3 定向探针）

为让 `scope↔attribution` / `fresh↔temporal` 两个**跨词表分支**在真实链路上各命中至少一次，
本节用**口径探针 config**（人为抬高 `[credit.bands]` 使典型 credit 落入 A2 档）跑定向 run，
结果与 trace 归档在 `bench-results/a2-probe/` 与 `bench-results/traces/a2-probe-*/`。
**探针只用于打通分支，阈值被人为抬高，路由结果不可用于质量结论**（下表仅看 `a2_subtype` / 语义类 / 升级判定）。

| 探针 | config | 模式 | A2 档命中 | `a2_subtype`（trace `action.lowest_signal`） | 语义类 | 升级判定 |
|---|---|---|---|---|---|---|
| 探针 1 | `config-a2-probe.toml`（answer 0.99 / caveat 0.98 / clarify 0.30） | Mode A 全域 | 8/9 | **scope ×7**、auth ×1 | attribution ×7、evidence ×1 | **6/9 判对**（6 道 `behavior_attribution`：期望 attribution ↔ 实际 scope → **匹配判对**） |
| 探针 2 | 同上 | Mode B 隔离 | 7/9 | attribution ×5、scope ×1、auth ×1 | attribution ×6、evidence ×1 | 6/9 判对（归属 gate 路径 `attribution` + `sup_006` 的 `scope`） |
| 探针 3 | `config-a2-probe-fresh.toml`（再加 `context_budget=1`） | Mode B 隔离 | 9/9 | **fresh ×1**（`sup_008`）、auth ×2、attribution ×5、scope ×1 | **temporal ×1**、evidence ×2、attribution ×6 | **7/9 判对**（`sup_008`：期望 temporal ↔ 实际 **fresh** → **匹配判对**） |

**结论**：跨词表映射的**两个分支都已在真实链路上命中并落 trace**——
`scope`（管道词表）↔ `attribution`（题面词表）判定 6 道题由错变对；
`fresh`（管道词表）↔ `temporal`（题面词表）判定 `sup_008` 由错变对。
（`sup_007` 在探针 1 中实际细分是 `scope` 而期望是 `temporal` → 判负**正确**；`sup_009`/`sup_007` 在探针 3 中实际细分是 `auth`（证据类）→ 判负**正确**。）

### 7.2 A3 子集（25 题，分 tune/valid 两次跑）

| 运行 | 升级精准率 | judge 正确率 (n=) | 动作分布 | 双面确认（rubric / machine） |
|---|---|---|---|---|
| Mode A tune（18 题） | 0.389 (7/18) | 0.556 (10/18) | A0×14、A3×4 | rubric 3/14（judge 判定）、machine **3/4**（机判，口径见下） |
| Mode A valid（7 题） | 0.286 (2/7) | 0.714 (5/7) | A0×6、A3×1 | rubric 1/6（judge 判定）、machine **1/1**（机判） |

- **F3 修复生效**：双面确认现在**机判与 rubric 双通道**——rubric 题由 judge 的 `double_sided` 判定；machine 题（`behavior_conflict`）走**机判分支**：expect_refs 双命中（锚点级）+ 双方关键事实同现。
  修复前注释声称"machine 由机判"但**代码里没有机判分支**——注释与实现不符已改正。
- **R2 修正：机判的口径指纹改取「题集侧」事实来源**（此前只取被引证据摘录）：
  1. 题面 `answer_facts`（每条评分要点一组）→ 2. 题面 `gold_answer` 按期望引用出现位置**切段**（每段=一方）→ 3. fallback：被引证据摘录（旧口径）。
  「该方被呈现」= 答案含该组任一指纹 **或** 答案指名该方的 `source_ref`。
  后者是关键：**A3 卡片每侧只印 40 字摘录**（"50 万" 被截断），但会印出双方的 `source_ref`——
  只按摘录字面比对会让**卡片式答案天然判负**（修复前 5/5 machine A3 题恒 false，与 judge 的 `double_sided=true` 相悖）。
- **重算结果（`qaq-bench rescore`，纯函数、零 LLM 成本）**：归档 JSONL 用修复后的口径重算后，
  machine A3 题由 0/4、0/1 变为 **3/4、1/1** 为 `double_sided=true`，与 judge 的判定一致（judge 4/4、1/1）。
  唯一仍为 false 的是 `sup_014`：它只命中 **1 个**期望引用（卡片的另一方是 `ember-plan.md#项目概况~0`，
  而期望方是 `ember-meeting.txt#~5`）→ 双命中不成立，判负**正确**。
  重算 diff 校验：**除 `double_sided` / `metrics.double_sided` 外无任何字段变化**（9 行变化），故本报告其余数字不受影响。
- 本次 4 道 machine A3 题（sup_010~014）**冲突检出正确、全部路由到 A3** → 不需要"A0 双面可接受"入账；
  机判双面分支的价值在 **A0 作答**时才兑现（此时它决定"双面作答"是否算对），由单测
  （`TestMachineDoubleSided` / `TestMachineDoubleSidedCardStyle` / `TestMachineDoubleSidedFingerprintSource`）覆盖。

## 8. 交付物清单

- `cmd/qaq-bench`（runner CLI：`run` + `postprocess`；新增 `-temperature`/`-run-id`/`-expect`/`-calib-results`/`-calib-split`）
- `internal/bench/`（question/judge/scorer/runner/postprocess）
- `config-bench.toml`：增 `[risk.costs]` 段 + `[server]` 增 `bench-token`（全域授权）
- `bench-results/smoke-*.jsonl`（逐题结果，含 judge 留证）+ `a2-subset-*.jsonl` + `a3-subset-*.jsonl`
- `bench-results/a2-probe/`（R3 的 A2 口径探针：2 份探针 config + 3 份探针结果 JSONL）
- `bench-results/traces/<run-id>/*.jsonl`（**14 个运行目录、175 份 trace、0 孤儿**）
- `bench-results/bands.{json,csv}`、`sensitivity.json`、`ablation.json`、`calibration.json`
- 本报告

## 9. 复现命令

```bash
# 单测
go test ./internal/bench/
# smoke（三基线 + Mode B + 顺序轴 + 同配置重复；全部 temperature=0）
./bin/qaq-bench run -baseline bare-llm     -mode regress -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-bare-llm.jsonl
./bin/qaq-bench run -baseline naive-rag    -mode regress -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-naive-rag.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -order grouped     -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-enhanced-modeA.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeB -mode regress -order grouped     -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-enhanced-modeB.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -order interleaved -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-enhanced-modeA-interleaved.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -order grouped     -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-enhanced-modeA-grouped-repeat.jsonl
# 校准用的 tune 分片运行（校准集必须与评估集分离）
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -split tune -sample 15 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/smoke-enhanced-modeA-tune.jsonl
# 专项子集（A2 细分 / A3 双面）
./bin/qaq-bench run -baseline enhanced -claims modeA -mode full -expect A2 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a2-subset-modeA.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeB -mode full -expect A2 -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a2-subset-modeB.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -split tune  -expect A3 -concurrency 4 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a3-subset-modeA-tune.jsonl
./bin/qaq-bench run -baseline enhanced -claims modeA -mode regress -split valid -expect A3 -concurrency 4 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a3-subset-modeA-valid.jsonl
# A2 口径探针（R3：三档抬高 → 让 scope/fresh 分支各命中一次并落 trace）
./bin/qaq-bench run -baseline enhanced -claims modeA -mode full -expect A2 -config bench-results/a2-probe/config-a2-probe.toml       -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a2-probe/a2-probe-modeA.jsonl        -trace-dir bench-results/traces -run-id a2-probe-modeA
./bin/qaq-bench run -baseline enhanced -claims modeB -mode full -expect A2 -config bench-results/a2-probe/config-a2-probe.toml       -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a2-probe/a2-probe-modeB.jsonl        -trace-dir bench-results/traces -run-id a2-probe-modeB
./bin/qaq-bench run -baseline enhanced -claims modeB -mode full -expect A2 -config bench-results/a2-probe/config-a2-probe-fresh.toml -concurrency 3 -temperature 0 -server http://127.0.0.1:8096 -token bench-token -out bench-results/a2-probe/a2-probe-fresh-modeB.jsonl -trace-dir bench-results/traces -run-id a2-probe-fresh-modeB
# 机判口径变更后，用当前判定口径离线重算归档结果（纯函数、零 LLM 成本）
./bin/qaq-bench rescore -set bench-questions/bench-questions-v0.jsonl -results bench-results/smoke-bare-llm.jsonl,bench-results/smoke-naive-rag.jsonl,bench-results/smoke-enhanced-modeA.jsonl,bench-results/smoke-enhanced-modeB.jsonl,bench-results/smoke-enhanced-modeA-interleaved.jsonl,bench-results/smoke-enhanced-modeA-grouped-repeat.jsonl,bench-results/smoke-enhanced-modeA-tune.jsonl,bench-results/a2-subset-modeA.jsonl,bench-results/a2-subset-modeB.jsonl,bench-results/a3-subset-modeA-tune.jsonl,bench-results/a3-subset-modeA-valid.jsonl
# 后处理（bands/消融用 valid 评估行；校准用 tune 行）
./bin/qaq-bench postprocess -config config-bench.toml \
  -results bench-results/smoke-enhanced-modeA.jsonl,bench-results/smoke-enhanced-modeB.jsonl \
  -calib-results bench-results/smoke-enhanced-modeA-tune.jsonl -calib-split tune -out bench-results
```

## 10. 已知局限（诚实清单）

1. **同模型自评**（§0）：judge 与被测同为 step-5-preview，正确率为相对信号。
2. **n=15 小样本**：单题变化即改变比例（1 题 ≈ 6.7 个百分点）；分层抽样按 expect_action 配额，非按题型/域配额。
3. **网关非逐位可复现**（§5）：temperature=0 下同配置重复运行仍产出不同答案/引用/证据集 → 顺序轴与串扰率的单次测量都不可靠。
4. **评测网关不稳定**：interleaved 运行中 1/15 行因网关重启丢失（重试一次仍失败）；bench 侧已加"网络层错误重试一次"（不改 internal/llm 行为）。
5. **空答案 = `finish_reason=length`**：推理占满 `max_tokens=4096` 导致正文为空（各运行 1–2 题）。属模型/网关行为，非 runner bug；已随 `finish_reason` 落盘可复核。
6. **Mode B 双码路**：单域题走 `internal/pipeline`（trace 由 pipeline 写），多域题走 runner 侧组装（服务端 filter 只支持单 `project_id`）。两者共用同一 `credit.Calculator`/`prompt`/`signals`，credit 公式同源，但**不是同一条代码路径**（README §6.1 已声明）。
7. **A2 细分的端到端覆盖不足**：见 §7.1——A2 题的失分主因是动作档位，细分映射由单测保证。
8. **后处理只吃 enhanced 行**：bare/naive 无五信号分解，参与 bands 扫描会把路由全压到 A4（污染曲线），故 CLI 默认跳过并报告跳过条数。
9. **校准目标口径与 bands 不同**（单阈值 vs 三档网格），见 §6.4；校准样本仅 15 行，权重结论（fresh 权重降到 0.10）**样本量不足以下结论**，仅作方向性参考。
10. **A2 口径探针不是质量评测**（R3）：探针 config 人为抬高 `[credit.bands]`（answer 0.99/caveat 0.98）与压到 `context_budget=1`，
    只为让 `scope`/`fresh` 两个跨词表分支在真实链路上各命中一次并落 trace；其路由结果（升级精准率等）**不可**与 §3/§7.1 的正常配置混用。
11. **归档结果的机判字段是「重算」而非「重跑」**：R2 改判后用 `qaq-bench rescore`（纯函数、零 LLM 成本）离线重算，
    diff 校验确认**除 `double_sided`/`metrics.double_sided` 外无任何字段变化**（9 行）；答案/引用/延迟/token 等仍来自原那次真实运行。
