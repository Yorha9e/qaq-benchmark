# 最终质量 Bench 运行说明（gen-v2）

> updated_at：2026-12-03T05:30:00Z  
> 配置：`config-bench.toml`，prompt=`gen-v2`，temperature=0，concurrency=3，205 题全量。

## r1：保留，但不作为最终基线

| 臂 | errors | finish_reason=length | judge missing | GT | machine_ok | B5 | ref_strict | 在场未用 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Mode A r1 | 1 | 19 | 15 | 136/164 | 48/137 | 58/122 | 97/137 | 14 |
| Mode B r1 | 0 | 9 | 13 | 149/164 | 47/137 | 74/135 | 110/137 | 12 |

- Mode A 的 1 个 error 为上游 HTTP 451 content blocked，不是并发网关错误。
- 两臂均出现明显高于历史 run3 的截断与 judge 缺失；r1 的 machine_ok、B5、在场未用不能解释为机制退化，先按“运行不稳定”处理。
- r1 结果、trace 与 meta 全部保留，不覆盖、不删除。

## r2：同配置确认跑

- 使用新 run-id：`gen-v2-final-modeA-r2`、`gen-v2-final-modeB-r2`。
- 仍为串行双臂、并发 3、temperature 0、gen-v2。
- 若 r2 仍出现同类截断/缺失，则最终报告必须披露上游不稳定，不能挑选更漂亮的一臂。
- Mode A r2 已完成：errors 0、length 22、judge missing 14；GT 136/164、machine_ok 44/137、cross_talk 29/169、in_place_unused 15/164。截断仍显著高于 run3，确认不是单次偶发。
- Mode B r2 已完成：errors 0、length 10、judge missing 10；GT 149/164、machine_ok 48/137、cross_talk 2/169、in_place_unused 13/164。
- 最终状态 `completed_with_issues`；检索指标稳定，生成侧比较受上游截断/judge 缺失污染。

## 历史 run3 对照

- Mode A：errors 0、length 2、judge missing 1；GT 135/164、machine_ok 61/137、B5 56/135、ref_strict 110/137、在场未用 0。
- Mode B：errors 0、length 1、judge missing 0；GT 147/164、machine_ok 73/137、B5 54/143、ref_strict 117/137、在场未用 4。

## gov-bench-v2 复现顺序（必须按 phase）

```bash
python -B qaq-agent/bench-results/final-quality/gen-v2/run_gov_zero_llm.py --phase export
python -B qaq-agent/bench-results/final-quality/gen-v2/run_gov_action_probe.py
python -B qaq-agent/bench-results/final-quality/gen-v2/run_gov_zero_llm.py --phase analyze
```

- probe 会写 `action-probe-export.json`，记录其消费的 export SHA-256；analyze 与 summary 都会校验它。
- 最终 B1/B2 复算必须显式指定新输出目录，禁止覆盖历史 run3：

```bash
python -B qaq-agent/bench-results/analysis/answer-quality/evaluate.py \
  --gov-results qaq-agent/bench-results/final-quality/gen-v2/gov-bench-v2/action-probe.jsonl \
  --mode-a qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeA-r2.jsonl \
  --mode-b qaq-agent/bench-results/final-quality/gen-v2/full-enhanced-modeB-r2.jsonl \
  --output-dir qaq-agent/bench-results/final-quality/gen-v2/answer-quality/artifacts \
  --generated-at <RFC3339>
```
