# judge-v3 vs judge-v2 全量对比（2026-12-03）

> 范围：G0 Mode A/B 各 205 题。  
> judge-v2：G0 历史口径，保持不变。  
> judge-v3：证据感知独立复评，配置 `config-step-128k-sse-judge-v3.toml`，证据上限 120000，0 truncated。

## 1. 总体

| 指标 | Mode A v2 | Mode A v3 | Mode B v2 | Mode B v3 |
|---|---:|---:|---:|---:|
| total | 205 | 205 | 205 | 205 |
| judged / usable | 205 | 199 | 205 | 171 |
| automatic denominator | 205 | 157 | 205 | 142 |
| correct | 92 | 97 | 78 | 81 |
| automatic accuracy | 44.88% | 61.78% | 38.05% | 57.04% |
| no evidence | 0 | 6 | 0 | 34 |
| arbitration | 0 | 42 | 0 | 29 |
| rows with supported extra | — | 191 | — | 160 |
| rows with unsupported extra | — | 8 | — | 12 |
| supported / unsupported / unverifiable claims | — | 1503 / 12 / 66 | — | 1186 / 17 / 50 |

v3 自动正确率不能直接与 v2 全量正确率比较：v3 排除了 no-evidence、arbitration 与 error，分母更小。

## 2. 同题可比子集

仅比较 `v2 可判 && v3 judged && 无 arbitration && 无 error` 的行：

| 指标 | Mode A | Mode B |
|---|---:|---:|
| common rows | 157 | 142 |
| v2 correct | 89 | 69 |
| v3 correct | 97 | 81 |
| both correct | 83 | 64 |
| both wrong | 54 | 56 |
| v2 wrong → v3 correct | 14 | 17 |
| v2 correct → v3 wrong | 6 | 5 |

- v3 在共同子集上净增正确 8/12 题。
- v2→v3 修复主要集中在原 `verdict_correct_conflict` 与证据支持但被 judge-v2 忽略的额外细节。
- v3 新增判错中，Mode A 5/6、Mode B 3/5 是 A3 动作语义：答案事实要点覆盖，但未按期望动作双面呈现冲突并求确认。这是 v3 契约明确加入的动作门禁，不属于证据 false positive。
- 其余翻转主要为要点覆盖更严格或日期/来源归属问题，需要人工复核。

## 3. 仲裁与 no-evidence

- Mode A：42 arbitration（v2 correct 2、wrong 40）；6 no-evidence（v2 correct 1、wrong 5）。
- Mode B：29 arbitration（v2 correct 3、wrong 26）；34 no-evidence（v2 correct 6、wrong 28）。
- 仲裁与 no-evidence 大多数落在 v2 判错题，fail-closed 没有大规模放过正确答案；但 v3 覆盖率因此明显下降。

## 4. Unsupported 检出

- Mode A 8 行 / 12 claims；Mode B 12 行 / 17 claims。
- 部分是真实来源归属/日期/范围问题，例如 `erb_basic_0037` 的 SIGABRT 来源、`sup_013` 的日期标注。
- 也有 meta/negative claim（如“证据仅包含…”“证据未给出…”）被模型标为 unsupported，需人工区分“可核验事实”与“证据边界陈述”。
- 因此 unsupported 计数不能直接等同于答案编造数，需结合 claim 类型复核。

## 5. 结论与建议

1. judge-v3 成功修复 judge-v2 的结构性证据盲区，金标准切片 18/18 原争议细节全部平反。
2. v3 同时引入更严格的 A3 动作门禁与额外断言核验，带来一定语义翻转；不能静默替换 v2。
3. 建议保留 v2/v3 双轴报告：
   - 确定性指标（GT、ref_strict、crosstalk、B5 引用流）作为主判据；
   - v3 作为答案支撑度与 unsupported 检出的第二轴；
   - arbitration/no-evidence 单列，不强行计入正确率。
4. G1“断言—证据边界”优先用确定性引用指标 + 人工 unsupported slice 评估；judge-v3 accuracy 作为护栏，不宣称单轴提升。
5. 下一步由数据分析 session 复核 arbitration 与 unsupported 样本，再冻结 G1 契约。
