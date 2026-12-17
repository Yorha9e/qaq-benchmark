# mimo-v2.6-flash 最终质量实验说明

> generated_at：2026-12-03T09:05:00Z  
> 配置：`qaq-agent/config-mimo-v2.6-flash.toml`  
> 实验性质：**模型 + 输出预算 + judge rubric 联合切换**，不是单纯 128k 消融。

## 1. 冻结项

- 默认 `gen-v2`；
- 检索、credit、cap 20/40、路由轴、gov fuse、Trust λ、自动动作层不变；
- 反馈 `applied_to_runtime=false`；
- 文档-only 范围不变。

## 2. 变量

| 项 | step-5-preview 基线 | mimo 候选 |
|---|---|---|
| model | step-5-preview | mimo-v2.6-flash |
| max_tokens | 8192 | 131072 |
| generation temperature | 0（bench CLI override） | 0 |
| judge prompt | judge-v1 | judge-v2 |
| judge model | 与被测同模型 | 与被测同模型 |
| judge temperature | 0 | 0 |

## 3. judge-v2 冻结内容

- 要点数必须与题集 `answer_facts` 完全一致；
- 无要点时强制 `facts=[]`，模型多写的要点丢弃，`correct` 仍按标准答案/动作判定；
- `fact` 字段按文本唯一匹配后重排；文本改写时保留模型顺序并标记 `fact_alignment_fallback`，不静默钉死；
- 要点数不一致置 `judge_fact_count_mismatch`，不计入 judge 分母；文本不匹配不再整行丢弃；
- 有要点时 `correct = 模型整体 correct AND 全部 verdict=1`，并记录 `verdict_correct_conflict`；
- 解析或契约失败重试一次；记录 `judge_model`、`judge_prompt_version`、`judge_prompt_sha256`、`judge_temperature`；
- 同答案复评只对 original/repeat 均可判的 comparable 行计算一致率，并分开记录 content/format/citation。

## 4. Smoke

- 端点接受 `mimo-v2.6-flash` 与 `max_tokens=131072`；smoke 返回 `finish_reason=stop`。
- 2 题 pipeline smoke：`prompt_version=gen-v2`，judge model/version 正确记录，无截断。
- judge-v2 同答案复评（smoke-v5）：2/2 一致。
- judge-v1 原始结果 × judge-v2 复评（20 题交叉验证）：comparable 20/20，fully consistent 16/20=80%，correct agreement 19/20=95%，verdict agreement 18/20=90%。
- 早期 precheck 运行因 judge 契约审查被中止，trace 已移入 `invalid-precheck/`，不参与结果。

## 5. 全量运行

- 205 题 Mode A/Mode B，串行、并发 3、temperature 0；
- run-id：`mimo-v2.6-flash-modeA-r2`、`mimo-v2.6-flash-modeB-r2`；
- 输出目录：`qaq-agent/bench-results/final-quality/mimo-v2.6-flash/`；
- 不覆盖 run3、step final r2 或 gov-bench-v2 已发布 results。
- Mode A r2 已完成：length 0、judge missing 0、judge_parse_failed 3；GT 136/164、machine_ok 61/137、cross_talk 65/169、in_place_unused 2/164。相对 step r2，machine_ok 持平，但 cross_talk 29→65；平均引用数 1.93→3.36，新增串扰主要来自模型多引外域证据，需在最终报告解释为模型引用行为变化。
- Mode B r2 已完成：length 0、judge missing 0、judge error 0；GT 149/164、machine_ok 70/137、cross_talk 7/169、in_place_unused 2/164。相对 step r2，machine_ok 48→70，但 cross_talk 2→7。
- gov-bench-v2 fresh：GT 18/18、current recall 12/16、A0 17/A3 1、exact action 7/18、errors 0；conflict flag coverage 108/108。
- 43 反馈场景：43/43，applied_to_runtime=false。
- B1/B2 已复算；最终数字见 `answer-quality/artifacts/summary.md`。

## 6. 结果边界

- 结果提升可能来自模型能力、推理风格、输出预算、judge-v2 与运行稳定性，不得单独归因于 128k。
- judge 与被测同模型，存在 self-judge 风险；一致性检查结果必须随最终报告披露。
- judge-v2 的 AND 语义与零要点处理比 judge-v1 更严；最终报告需并列 step 基线原口径与 judge-v2 同口径复评，不能把 rubric 变化混入模型增益。
- 候选同答案复评：Mode A 87.56%、Mode B 83.33%；correct agreement 96.52%/98.53%，verdict agreement 93.53%/92.65%。
- judge-v2 同口径复评：Mode A step 57.07% vs mimo 58.33%（+1.26pp），machine_ok 63/137 vs 60/137（-2.19pp）；Mode B step 51.47% vs mimo 52.94%（+1.47pp），machine_ok 74/137 vs 68/137（-4.38pp）。
- [decision] 默认配置暂不切换：mimo 消除了截断并略升 judge accuracy，但 Mode A 串扰显著上升、同口径 machine_ok 两臂均下降；保留为候选实验，不覆盖 step 默认值。
- 若仍需纯预算消融，后续在同模型上做 8k/32k/128k 小样本对照。

## 7. 128k 输出能力验证与下一步

- 验证文档：`128k输出能力验证-2026-12-03.md`；最小 smoke 记录：`128k-smoke.json`。
- 结论：端点接受 `max_tokens=131072`，205 双臂 `finish_reason=length` 均为 0，judge missing 均为 0；当前实测最大 completion 为 7,261/9,347，未触顶。
- 已进入生成侧调优阶段：G0 基线定义为 `step-5-preview + 131072 + gen-v2 + judge-v2`，配置 `qaq-agent/config-step-128k.toml` 与阶段计划 `qaq-agent/bench-results/analysis/生成侧调优阶段启动-2026-12-03.md` 已建立。
- [open] G0 基线待用户确认后运行；候选 prompt 尚未修改。run-id、输出目录与验收口径已在阶段计划中登记，正式运行前仍需向用户回报。
