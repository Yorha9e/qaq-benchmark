# Feedback Shadow Regression Gate

- scope: `project:proj-alpha`
- actor: `demo-negative-control`
- verdict: **fail**
- state_version: `2`
- state_hash: `06fdf377a4053393daece6d0be308ba4771d8b1fe568b3fbf6a8ebc285686ce9`
- shadow_validated: `false`
- applied_to_runtime: `false`
- boundary: shadow only: applied_to_runtime=false; baseline vector/recall indexes have no invalidation target; automatic actions remain frozen
- reasons: `metric_regressed:GT, metric_regressed:A0, metric_increased:InPlaceUnused`

| metric | rule | baseline | candidate | pass | reason |
|---|---|---|---|---|---|
| GT | not_decrease | 18/18 | 17/18 | false | regressed |
| CurrentRecall | not_decrease | 12/16 | 12/16 | true |  |
| MachineOK | not_decrease | 10/18 | 10/18 | true |  |
| A0 | not_decrease | 7/7 | 6/7 | false | regressed |
| A3 | not_decrease | 5/5 | 5/5 | true |  |
| A4 | not_decrease | 6/6 | 6/6 | true |  |
| CrossTalk | not_increase | 0/18 | 0/18 | true |  |
| OutDomain | not_increase | 0/18 | 0/18 | true |  |
| Noise | not_increase | 2/108 | 2/108 | true |  |
| InPlaceUnused | not_increase | 0/18 | 1/18 | false | increased |
