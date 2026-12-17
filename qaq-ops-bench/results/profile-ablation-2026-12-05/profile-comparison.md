# QAQ 产运 Profile 离线回放对比

| metric | engineering_v1 | product_ops_v1 | product_ops_no_timeline | product_ops_no_status_mapping |
|---|---:|
| questions | 35 | 35 | 35 | 35 |
| with GT | 17 | 17 | 17 | 17 |
| GT recall@pool | 100.0% | 100.0% | 100.0% | 100.0% |
| GT recall@qualified | 100.0% | 100.0% | 100.0% | 100.0% |
| GT recall@top-k | 100.0% | 100.0% | 100.0% | 100.0% |
| full top-k recall | 17 | 17 | 17 | 17 |
| GT displaced | 0 | 0 | 0 | 0 |
| out-of-domain | 0.0% | 0.0% | 0.0% | 0.0% |
| stale admission | 0.0% | 0.0% | 0.0% | 0.0% |
| conflict dual recall | 100.0% | 100.0% | 100.0% | 100.0% |
| timeline coverage | N/A | 24.8% | N/A | 24.8% |
| avg fresh | 100.0% | 96.7% | 100.0% | 96.7% |

## 说明

- 同一 raw candidate pool，仅 Profile 不同。
- 这是 benchmark 参考实现，不是 qaq-arch 运行时。
- product_ops 的 Timeline 来自 `config/timeline-events.jsonl` 的策展事件。
- 无 Timeline 覆盖时回退 entry status，并显式记 `NOT_COVERED`。
