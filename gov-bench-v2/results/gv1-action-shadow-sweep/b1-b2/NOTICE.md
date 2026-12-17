# B1/B2 follow-up artifacts

此目录由以下独立命令生成：

```bash
python -B qaq-agent/bench-results/analysis/answer-quality/evaluate.py \
  --output-dir gov-bench-v2/results/gv1-action-shadow-sweep/b1-b2
```

- 它是 GV1 sweep 的**后续离线复算**，不属于 `gv1_action_shadow_sweep.py` 的本轮产物。
- `../run-manifest.json` 的 `result_hashes` **不包含**本目录，也不为本目录内容背书。
- 本目录只复算现有 B1/B2 指标，不调用 LLM、不修改原始结果或生产配置。
- GV1 策略结论以 `../sweep-summary.json` 与 `../sweep-summary.md` 为准。
