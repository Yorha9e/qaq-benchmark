# gen-v3 单轴 Evidence Ledger 实验收官报告

> generated_at：2026-12-02T21:30:21Z  
> 契约：`qaq-agent/BUILD-CONTRACT-GEN-V3.md`  
> 判定：**FAIL，回滚/保持 gen-v2**  
> 审查：分析脚本经 code-critic 多轮复审，最终 93/93 测试通过、0 findings。

## 1. 实验假设

只替换 P2 `genL1` 的最后一行输出格式，加入三段式 Evidence Ledger：

1. 对每条证据输出“用/不用 <证据序号>”；
2. 结论与依据仍按 gen-v2 引用规则；
3. 保留 credit_notes。

不改前 4 条硬约束、L2–L6、检索、credit、cap、路由、治理或反馈 shadow。目标是改善 B5、在场未用和答案支撑，同时避免旧 gen-v3 beta 的四约束堆叠。

## 2. 运行与有效性

- baseline：已定格 run3 `gen-v2`，Mode A/Mode B 各 205 题；
- candidate：新二进制 `gen-v3`，Mode A/Mode B 各 205 题，逐行 `prompt_version=gen-v3`；
- 并发 3，温度 0，同题集、同检索/credit/cap/路由配置；
- 首次候选运行误用旧二进制，已移入 `invalid-old-binary/`，不参与判定；
- 有效配对：Mode A 186、Mode B 192；
- canonical 运行错误/judge 错误为 0；若把空答案也计入网关事故，两臂均超过 5%，按宽口径应判运行无效。报告同时披露，结论不依赖窄口径。

## 3. 主判据

| 模式 | judge 赢/输 | facts 赢/输 | 判定 |
|---|---:|---:|---|
| Mode A | **1 / 13** | **6 / 28** | 未达 2:1 且净赢 ≥15 |
| Mode B | **7 / 17** | **11 / 31** | 未达 2:1 且净赢 ≥15 |

两模式主判据均失败。

## 4. 关键护栏

| 指标 | Mode A baseline → candidate | Mode B baseline → candidate |
|---|---:|---:|
| GT | 135/164 → 136/164 | 147/164 → 149/164 |
| machine_ok | **61/137 → 49/137** | **73/137 → 61/137** |
| A0 | 130/133 → 130/133 | 133/133 → 133/133 |
| A3 | 5/25 → 5/25 | 5/25 → 5/25 |
| A4 | 1/25 → 1/25 | **2/25 → 1/25** |
| cross_talk | **34/169 → 36/169** | 5/169 → 4/169 |
| out_domain | 118/169 → 117/169 | 12/169 → 11/169 |
| noise | 190/205 → 190/205 | 162/205 → 161/205 |
| in_place_unused | **0/164 → 17/164** | **4/164 → 15/164** |
| ref_strict | **110/137 → 93/137** | **117/137 → 104/137** |
| total token 中位数 | **+20.15%** | **+21.30%** |
| completion token 中位数 | 约 +80% | 约 +94% |
| latency p95 | 未破 15% 护栏 | **+58.65%** |

B5 配对逐题差分：

- Mode A：候选独有 B5 12，基线独有 1，净增 11/186（+5.91pp）；
- Mode B：候选独有 18，基线独有 7，净增 11/192（+5.73pp）。

## 5. 根因

1. **ledger 诱发更长生成**：completion token 中位数接近翻倍，total token 两臂均突破 +15%。
2. **截断与空答案显著增加**：候选 Mode A 27 条 `finish_reason=length`、19 条空答案；Mode B 11 条截断、13 条空答案。基线仅 2/1 条截断。
3. **引用准确率下降**：ref_strict 全量分别下降 17/137 和 13/137；ledger 中的“用/不用”没有转化为答案段的有效引用。
4. **在场未用上升**：官方 IPU 0→17、4→15；其中大部分与被截断的空答案重叠，真实非空未用分别为 1 和 3，但仍比基线差。
5. **B5 净增**：同题配对下，候选比基线多出 11 个“引了 GT 仍答错”的题。
6. **格式合规不是收益**：ledger 行数一致率 Mode A 171/175、Mode B 149/150，但高合规率没有带来答案质量提升。

### 5.1 归因确认（数据分析回执 `ho_acee2fc9d0aa`）

- [fact] 时间顺序是槽位保留 + shadow → 反馈闭环 shadow → gen-v3 入口门槛 → gen-v3 实验；不是 prompt 先于治理字段更新。
- [fact] `config-gen-v3.toml` 只有 `[prompt].gen_version` 与 bench 配置不同；`[beta] enable=false`、`fuse_v0=false`、`[shadow] enable=false`、`feedback_shadow` 默认 false、Trust λ=0。治理字段没有进入 gen-v3 runtime 答案路径。
- [judgment] 失败点不是“证据治理”思路，而是**把每条证据的用/不用审计塞进最终答案**的位置与粒度：证据审计与答案生成共用输出预算，负向说明挤占结论，引用变多也未改善 B5。
- [judgment] 证据使用显式、可审计的理念仍成立，且已由 SourceRef、credit_notes、slot shadow、feedback shadow、regression gate、audit replay 承担；不需要在最终答案里重复完整 ledger。
- [open] baseline 是历史 run3，结果行缺 `prompt_version`，历史配置未独立验证；严格单变量因果证明有限。但候选配置 diff 仅 prompt，且失败形态与 ledger 开销高度一致，不影响“保持 gen-v2、否决完整 ledger”的决策。
- [fact] judge 主判据存在次要噪声：`sup_013`/`sup_014` 两臂答案逐字相同，但 judge 动态要点数分别为 3 vs 5、判定不同；全量同答案判定不一致各 1 条。具体胜负比例不宜当精确效应量，硬护栏仍独立足以判负。

## 6. 结论与处置

- **gen-v3 判负，不进入上线评审。**
- `[prompt] gen_version` 保持默认 **gen-v2**；`config-gen-v3.toml` 仅作候选实验配置。
- 候选 JSONL、配对分析、官方 metrics、作废运行与原因码全部留档。
- 不覆盖 baseline/run3，不启用自动动作层，不调整治理、credit、cap、路由、Trust λ 或 gov fuse。
- 后续若重试，只允许更小的单轴改动（例如只记录“使用证据”，不记录“不用证据”），重新预注册阈值并复测；不再叠加多条硬约束。

## 7. 产物

- `bench-results/gen-v3/gen-v3/full-enhanced-mode{A,B}.jsonl`
- `bench-results/gen-v3/gen-v3/metrics-mode{A,B}.json`
- `bench-results/gen-v3/analysis-mode{A,B}.json`
- `bench-results/gen-v3/summary.json`
- `bench-results/gen-v3/invalid-old-binary/`
- `bench-results/analysis/gen_v3_pairwise.py`
- `bench-results/analysis/gen_v3_summary.py`
- `bench-results/analysis/test_gen_v3_pairwise.py`
