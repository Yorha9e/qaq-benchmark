# Feedback Shadow Regression Gate

- scope: `project:proj-alpha`
- actor: `demo-runner`
- verdict: **pass**
- state_version: `3`
- state_hash: `a79f232e85d4f626f515ca183e6d5fbcec4d26dc0e23b59b685c371c180b590f`
- shadow_validated: `true`
- applied_to_runtime: `false`
- boundary: shadow only: applied_to_runtime=false; baseline vector/recall indexes have no invalidation target; automatic actions remain frozen

| metric | rule | baseline | candidate | pass | reason |
|---|---|---|---|---|---|
| GT | not_decrease | 18/18 | 18/18 | true |  |
| CurrentRecall | not_decrease | 12/16 | 12/16 | true |  |
| MachineOK | not_decrease | 10/18 | 10/18 | true |  |
| A0 | not_decrease | 7/7 | 7/7 | true |  |
| A3 | not_decrease | 5/5 | 5/5 | true |  |
| A4 | not_decrease | 6/6 | 6/6 | true |  |
| CrossTalk | not_increase | 0/18 | 0/18 | true |  |
| OutDomain | not_increase | 0/18 | 0/18 | true |  |
| Noise | not_increase | 2/108 | 2/108 | true |  |
| InPlaceUnused | not_increase | 0/18 | 0/18 | true |  |
