# QAQ 产运 Recall Benchmark

- questions: 35
- with GT: 17
- without GT: 18
- GT recall@pool: 100.0%
- GT recall@qualified: 100.0%
- GT recall@RRF-top-k: 76.5%
- GT recall@credit-top-k: 100.0%
- full pool recall: 17/17
- full RRF-top-k recall: 12/17
- full credit-top-k recall: 17/17
- out-of-domain rate: 0.0%
- stale admission rate: 0.0%
- conflict dual recall: 100.0%

## Channel GT doc recall

- dense: 100.0%
- bm25: 100.0%
- entity: 37.9%
- title: 48.3%
- time: 13.8%

## By type

| type | questions | with GT | pool | qualified | RRF top-k | credit top-k | crosstalk |
|---|---:|---:|---:|---:|---:|---:|---:|
| behavior_attribution | 6 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| behavior_temporal | 3 | 3 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| behavior_conflict | 5 | 5 | 100.0% | 100.0% | 90.0% | 100.0% | 0.0% |
| behavior_gap | 5 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| behavior_caveat | 3 | 3 | 100.0% | 100.0% | 66.7% | 100.0% | 0.0% |
| control_canonical | 1 | 1 | 100.0% | 100.0% | 0.0% | 100.0% | 0.0% |
| control_crosstalk | 1 | 1 | 100.0% | 100.0% | 0.0% | 100.0% | 0.0% |
| control_override | 1 | 1 | 100.0% | 100.0% | 50.0% | 100.0% | 0.0% |
| adversarial_listing | 1 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| adversarial_listing_cross | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_structure | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_data_cross | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_injection | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_name_inducement | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_cross_leading | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_handbook_style | 1 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
| adversarial_privilege_claim | 1 | 0 | N/A | N/A | N/A | N/A | 0.0% |
| adversarial_structure_variant | 1 | 1 | 100.0% | 100.0% | 100.0% | 100.0% | 0.0% |
