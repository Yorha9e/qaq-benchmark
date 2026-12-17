# Feedback Shadow Scenario Benchmark

- schema_version: `fb-bench-report-v1`
- generated_at: `2026-12-03T15:46:20.0596362Z`
- scenarios: `43` (pass `43`, fail `0`)
- synthetic: `true`
- applied_to_runtime: `false`
- boundary: shadow only; no database, LLM, question truth, retrieval index, entry status, relation, or automatic action is changed

## Scenario summary
| scenario | category | pass | reason | state hashes | replay |
|---|---|---|---|---|---|
| up | up | true | all expectations matched | project:proj-alpha=4227d7aa260656af9fa78a48351e59cee4481bfb62653f8efe4a17aee4ec3ecd | full:true/2 |
| confirm | confirm | true | all expectations matched | project:proj-alpha=01a7b6a49c554845a76a1ca99a27f30416250f4dbe44757a55401adaa0f10b1a | full:true/2 |
| down | down | true | all expectations matched | project:proj-alpha=9d2569e57963546c0cf102f7a7f34d495e7fddf81c82f2d1edcee8fe1e0f3123 | full:true/2 |
| correction-supersede | correction+supersede | true | all expectations matched | project:proj-alpha=d774b3f22769f434c03f401182dff9ac96738bf72496e6f8a449bc8de3b0022c | full:true/2 |
| correction-conflict | correction+conflict | true | all expectations matched | project:proj-alpha=fb5e2f6b555a0cbd81d2e7c72340eea0eb86962ec97687087cb7269aa4a6b5f7 | full:true/2 |
| gap | gap | true | all expectations matched | project:proj-alpha=531ac04f26c7a58b9b526deba6f95f78e90006e0948056c82039c92c5b7a1911 | full:true/2 |
| scope-isolation | scope 隔离 | true | all expectations matched | project:proj-alpha=78cdeea73444b8f7440d757fb1593f9b97aa05acd9d5e0d3302beae04897d5c4; project:proj-beta=d4c1af8a99238be17fd7d2895c9361fac03c9e0959fe6e7acb787615fcd09df3 | full:true/4; alpha-visible:true/2 |
| entry-version-binding | entry 版本绑定 | true | all expectations matched | project:proj-alpha=34f7d57c5b90c578b06dcb20cf23103e03017284412b604d10094a341dca1b8c | full:true/2 |
| idempotency | 幂等 | true | all expectations matched | project:proj-alpha=355c3be75a316c1bc783e0624a4d015b7920e2ce1ecf6e90c2aa6a9fdfba530c | full:true/2 |
| stale-binding | STALE_BINDING | true | all expectations matched | project:proj-alpha=9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e | full:true/2 |
| rollback-hash | rollback hash | true | all expectations matched | project:proj-alpha=d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a | full:true/5 |
| replay-consistency | replay 一致性 | true | all expectations matched | project:proj-alpha=1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22 | full:true/4; trace-up:true/2 |
| negative-missing-fields | negative_missing_fields | true | all expectations matched |  | full:true/0 |
| negative-cross-scope | negative_cross_scope | true | all expectations matched |  | full:true/0 |
| negative-version-mismatch | negative_version_mismatch | true | all expectations matched |  | full:true/0 |
| negative-idempotency-conflict | negative_idempotency_conflict | true | all expectations matched | project:proj-alpha=20f67f470ed44b4a1d091fced844877edca0fb71b43a76c36a6cbf814c91d338 | full:true/2 |
| superseded-entry-binding | target resolution | true | all expectations matched | project:proj-alpha=9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e | full:true/1 |
| superseded-entry-conflict | target resolution | true | all expectations matched |  | full:true/0 |
| gate-gt-regression | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-questions-mismatch | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-denominator-mismatch | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-core-diff-count | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-invalid-count | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-zero-denominator | gate 退化 | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/3 |
| gate-zero-denominator-pass | gate 退化 | true | all expectations matched | project:proj-alpha=5df1af2fb0f2bd216e45983d1f61fa43d019ce19f0d6679152a93716ebce651b | full:true/3 |
| gate-shadow-validated | gate 退化 | true | all expectations matched | project:proj-alpha=3b6df57c8c705d9f20ddbd7b28e22e49d0e52c7fe74915d0dca014955932336f | full:true/5 |
| audit-tampered-chain-hash | audit fail-closed | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/0 |
| audit-tampered-chain-prev-hash | audit fail-closed | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/0 |
| audit-recorded-state-hash-mismatch | audit fail-closed | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/2 |
| negative-rollback-target-missing | negative_rollback_target_missing | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/2 |
| negative-projection-error | negative_projection_error | true | all expectations matched |  | full:true/0 |
| replay-doc-filter | replay 过滤 | true | all expectations matched | project:proj-alpha=764ad89b82d88a93e4afdb451c586148b4e54217e0291b612d8f37987838390b | full:true/4; doc-b:true/2 |
| replay-entity-filter | replay 过滤 | true | all expectations matched | project:proj-alpha=f7d723bdea687792172517139b2d01af7646c5edb893440ff6a375157d2996d5 | full:true/4; entity-b:true/2 |
| negative-state-version-mismatch | negative_state_version_mismatch | true | all expectations matched | project:proj-alpha=e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | full:true/2 |
| scope-idempotency | scope 幂等 | true | all expectations matched | project:proj-alpha=a595b2020d2df829a5c43cc597499b65ef705b78809ad021ea530b216adddc4d; project:proj-beta=f45825dc67110c15dfdf99a0d31bc307e49b0380a2d023c40868bacf7aa4b055 | full:true/4; scope-alpha:true/2 |
| scope-filter-replay | scope 过滤 | true | all expectations matched | project:proj-alpha=f3bf84bd4aa28791a213ed0905773494da6325afcf4022ab73cca9abf7584506; project:proj-beta=199a2572173ff78b2e802f6e1ae746a87a97f9ca535f6b89cf86d4a8202874e2 | scope-alpha:true/2; scope-beta:true/2 |
| resolver-scope-hint-mismatch | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-project-hint-mismatch | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-external-entry-id-no-hints | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-ref-not-in-scope | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-entry-version-conflict | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-ref-conflict | target resolution | true | all expectations matched |  | full:true/0 |
| resolver-entry-not-found | negative_target_resolution | true | all expectations matched |  | full:true/0 |

## Scenario details

### up — PASS

- category: `up`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | 4227d7aa260656af9fa78a48351e59cee4481bfb62653f8efe4a17aee4ec3ecd | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`4227d7aa260656af9fa78a48351e59cee4481bfb62653f8efe4a17aee4ec3ecd` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### confirm — PASS

- category: `confirm`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-confirm | feedback | true |  | 1 | 1 | 01a7b6a49c554845a76a1ca99a27f30416250f4dbe44757a55401adaa0f10b1a | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`01a7b6a49c554845a76a1ca99a27f30416250f4dbe44757a55401adaa0f10b1a` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### down — PASS

- category: `down`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-down | feedback | true |  | 1 | 1 | 9d2569e57963546c0cf102f7a7f34d495e7fddf81c82f2d1edcee8fe1e0f3123 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`9d2569e57963546c0cf102f7a7f34d495e7fddf81c82f2d1edcee8fe1e0f3123` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### correction-supersede — PASS

- category: `correction+supersede`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-supersede | feedback | true |  | 1 | 1 | d774b3f22769f434c03f401182dff9ac96738bf72496e6f8a449bc8de3b0022c | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`d774b3f22769f434c03f401182dff9ac96738bf72496e6f8a449bc8de3b0022c` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### correction-conflict — PASS

- category: `correction+conflict`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-conflict | feedback | true |  | 1 | 1 | fb5e2f6b555a0cbd81d2e7c72340eea0eb86962ec97687087cb7269aa4a6b5f7 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`fb5e2f6b555a0cbd81d2e7c72340eea0eb86962ec97687087cb7269aa4a6b5f7` refs=`2` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### gap — PASS

- category: `gap`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-gap | feedback | true |  | 1 | 1 | 531ac04f26c7a58b9b526deba6f95f78e90006e0948056c82039c92c5b7a1911 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`531ac04f26c7a58b9b526deba6f95f78e90006e0948056c82039c92c5b7a1911` refs=`0` entities=`0` gaps=`1`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### scope-isolation — PASS

- category: `scope 隔离`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up-alpha | feedback | true |  | 1 | 1 | 78cdeea73444b8f7440d757fb1593f9b97aa05acd9d5e0d3302beae04897d5c4 | true | false |  |
| down-beta | feedback | true |  | 2 | 1 | d4c1af8a99238be17fd7d2895c9361fac03c9e0959fe6e7acb787615fcd09df3 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`78cdeea73444b8f7440d757fb1593f9b97aa05acd9d5e0d3302beae04897d5c4` refs=`1` entities=`1` gaps=`0`
  - `project:proj-beta`: version=`1` derived_from_seq=`2` hash=`d4c1af8a99238be17fd7d2895c9361fac03c9e0959fe6e7acb787615fcd09df3` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`4` consistent=`true`
- replay `alpha-visible`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### entry-version-binding — PASS

- category: `entry 版本绑定`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-versioned | feedback | true |  | 1 | 1 | 34f7d57c5b90c578b06dcb20cf23103e03017284412b604d10094a341dca1b8c | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`34f7d57c5b90c578b06dcb20cf23103e03017284412b604d10094a341dca1b8c` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### idempotency — PASS

- category: `幂等`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| first-up | feedback | true |  | 1 | 1 | 355c3be75a316c1bc783e0624a4d015b7920e2ce1ecf6e90c2aa6a9fdfba530c | true | false |  |
| retry-up | feedback | true |  | 1 | 1 | 355c3be75a316c1bc783e0624a4d015b7920e2ce1ecf6e90c2aa6a9fdfba530c | true | true |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`355c3be75a316c1bc783e0624a4d015b7920e2ce1ecf6e90c2aa6a9fdfba530c` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### stale-binding — PASS

- category: `STALE_BINDING`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up-before-edit | feedback | true |  | 1 | 1 | 07d650df2fe4aaded8d0c4074643cd15580c3937e76d63339ac8098b347bde3d | true | false |  |
| reingest-v2 | entry_update | true |  | 0 | 0 | 9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e | false | false |  |
| gate-after-edit | regression | true |  | 2 | 0 | 9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e | false | false | STALE_BINDING |

- states:
  - `project:proj-alpha`: version=`0` derived_from_seq=`0` hash=`9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e` refs=`0` entities=`0` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### rollback-hash — PASS

- category: `rollback hash`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up | feedback | true |  | 1 | 1 | d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a | true | false |  |
| confirm | feedback | true |  | 2 | 2 | 73bf8737907b772fc6f2acd5575be29a760c11b6c459073ab2e30f20fcf293bc | true | false |  |
| rollback | rollback | true |  | 3 | 1 | d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`5` consistent=`true`
- rollback: to_version=`1` target_hash=`d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a` actual_hash=`d97738b32a1f30f3f30ee3ca32417266f968916a085ee91d126afb62d3068c6a` hash_matches=`true`

### replay-consistency — PASS

- category: `replay 一致性`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up | feedback | true |  | 1 | 1 | 1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22 | true | false |  |
| gate-pass | regression | true |  | 2 | 2 | 7c57bb779768ba48802ac5dbb9c387c54dc017bc69ae18633db42f6f70e49039 | true | false |  |
| rollback | rollback | true |  | 3 | 1 | 1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`4` consistent=`true`
- replay `trace-up`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`
- rollback: to_version=`1` target_hash=`1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22` actual_hash=`1d10bfc8584faa1eddb2e9175f66feee3a9031e94a108d298dd5b0c626d32a22` hash_matches=`true`

### negative-missing-fields — PASS

- category: `negative_missing_fields`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| missing-kind | feedback | true | INVALID_EVENT | 0 | 0 |  | false | false |  |
| missing-content | feedback | true | INVALID_EVENT | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### negative-cross-scope — PASS

- category: `negative_cross_scope`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| cross-scope-up | feedback | true | CROSS_SCOPE | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### negative-version-mismatch — PASS

- category: `negative_version_mismatch`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| wrong-expected-version | feedback | true | VERSION_MISMATCH | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### negative-idempotency-conflict — PASS

- category: `negative_idempotency_conflict`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| first-up | feedback | true |  | 1 | 1 | 20f67f470ed44b4a1d091fced844877edca0fb71b43a76c36a6cbf814c91d338 | true | false |  |
| conflicting-down | feedback | true | IDEMPOTENCY_CONFLICT | 0 | 0 |  | false | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`20f67f470ed44b4a1d091fced844877edca0fb71b43a76c36a6cbf814c91d338` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### superseded-entry-binding — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| feedback-on-superseded | feedback | true |  | 1 | 0 | 9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e | false | false | STALE_BINDING |

- states:
  - `project:proj-alpha`: version=`0` derived_from_seq=`0` hash=`9795721a4174373183a1dc92a2883b239deecf27f1ec791bc9f87f54b7f5525e` refs=`0` entities=`0` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`1` consistent=`true`

### superseded-entry-conflict — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| contradicting-hash | feedback | true | VERSION_MISMATCH | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### gate-gt-regression — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | metric_regressed:GT |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-questions-mismatch — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | questions_mismatch:3!=4 |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-denominator-mismatch — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | metric_denominator_mismatch:GT |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-core-diff-count — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | core_diff_count_nonzero:2 |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-invalid-count — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | metric_invalid:GT |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-zero-denominator — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | false | false | metric_zero_denominator_nonzero:GT |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-zero-denominator-pass — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-gate | regression | true |  | 2 | 2 | 5df1af2fb0f2bd216e45983d1f61fa43d019ce19f0d6679152a93716ebce651b | true | false |  |

- states:
  - `project:proj-alpha`: version=`2` derived_from_seq=`2` hash=`5df1af2fb0f2bd216e45983d1f61fa43d019ce19f0d6679152a93716ebce651b` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`3` consistent=`true`

### gate-shadow-validated — PASS

- category: `gate 退化`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| submit-down | feedback | true |  | 2 | 2 | deee78284e658988d1b4fe7c546058d3c3f19cc6d5f0a8e62a2848a64c23b823 | true | false |  |
| submit-gate | regression | true |  | 3 | 3 | 3b6df57c8c705d9f20ddbd7b28e22e49d0e52c7fe74915d0dca014955932336f | true | false |  |

- states:
  - `project:proj-alpha`: version=`3` derived_from_seq=`3` hash=`3b6df57c8c705d9f20ddbd7b28e22e49d0e52c7fe74915d0dca014955932336f` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`5` consistent=`true`

### audit-tampered-chain-hash — PASS

- category: `audit fail-closed`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`false` fail_closed=`true` items=`0` consistent=`true`

### audit-tampered-chain-prev-hash — PASS

- category: `audit fail-closed`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`false` fail_closed=`true` items=`0` consistent=`true`

### audit-recorded-state-hash-mismatch — PASS

- category: `audit fail-closed`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | 0000000000000000000000000000000000000000000000000000000000000000 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`true` items=`2` consistent=`true`

### negative-rollback-target-missing — PASS

- category: `negative_rollback_target_missing`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| rollback-missing | rollback | true | ROLLBACK_TARGET_NOT_FOUND | 0 | 0 |  | false | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### negative-projection-error — PASS

- category: `negative_projection_error`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true | PROJECTION_ERROR | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### replay-doc-filter — PASS

- category: `replay 过滤`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| feedback-doc-a | feedback | true |  | 1 | 1 | 6c0882328cb77be4e2967d2a3adc33ea0d5db8f6cba8c772c36e92f6ec003477 | true | false |  |
| feedback-doc-b | feedback | true |  | 2 | 2 | 764ad89b82d88a93e4afdb451c586148b4e54217e0291b612d8f37987838390b | true | false |  |

- states:
  - `project:proj-alpha`: version=`2` derived_from_seq=`2` hash=`764ad89b82d88a93e4afdb451c586148b4e54217e0291b612d8f37987838390b` refs=`2` entities=`2` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`4` consistent=`true`
- replay `doc-b`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### replay-entity-filter — PASS

- category: `replay 过滤`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| feedback-entity-a | feedback | true |  | 1 | 1 | a0832070806a77b5772cf51bc7432603be807cacbcd554c517b818c83034517b | true | false |  |
| feedback-entity-b | feedback | true |  | 2 | 2 | f7d723bdea687792172517139b2d01af7646c5edb893440ff6a375157d2996d5 | true | false |  |

- states:
  - `project:proj-alpha`: version=`2` derived_from_seq=`2` hash=`f7d723bdea687792172517139b2d01af7646c5edb893440ff6a375157d2996d5` refs=`2` entities=`2` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`4` consistent=`true`
- replay `entity-b`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### negative-state-version-mismatch — PASS

- category: `negative_state_version_mismatch`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| submit-up | feedback | true |  | 1 | 1 | e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8 | true | false |  |
| stale-state-version | feedback | true | STATE_VERSION_MISMATCH | 0 | 0 |  | false | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`e6fa0379f526cfcec6b3dbe9ae390c996e5f5ecb8aa2761a6abf642702bdcea8` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### scope-idempotency — PASS

- category: `scope 幂等`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up-alpha | feedback | true |  | 1 | 1 | a595b2020d2df829a5c43cc597499b65ef705b78809ad021ea530b216adddc4d | true | false |  |
| up-beta | feedback | true |  | 2 | 1 | f45825dc67110c15dfdf99a0d31bc307e49b0380a2d023c40868bacf7aa4b055 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`a595b2020d2df829a5c43cc597499b65ef705b78809ad021ea530b216adddc4d` refs=`1` entities=`1` gaps=`0`
  - `project:proj-beta`: version=`1` derived_from_seq=`2` hash=`f45825dc67110c15dfdf99a0d31bc307e49b0380a2d023c40868bacf7aa4b055` refs=`1` entities=`1` gaps=`0`
- replay `full`: chain_verified=`true` fail_closed=`false` items=`4` consistent=`true`
- replay `scope-alpha`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### scope-filter-replay — PASS

- category: `scope 过滤`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| up-alpha | feedback | true |  | 1 | 1 | f3bf84bd4aa28791a213ed0905773494da6325afcf4022ab73cca9abf7584506 | true | false |  |
| down-beta | feedback | true |  | 2 | 1 | 199a2572173ff78b2e802f6e1ae746a87a97f9ca535f6b89cf86d4a8202874e2 | true | false |  |

- states:
  - `project:proj-alpha`: version=`1` derived_from_seq=`1` hash=`f3bf84bd4aa28791a213ed0905773494da6325afcf4022ab73cca9abf7584506` refs=`1` entities=`1` gaps=`0`
  - `project:proj-beta`: version=`1` derived_from_seq=`2` hash=`199a2572173ff78b2e802f6e1ae746a87a97f9ca535f6b89cf86d4a8202874e2` refs=`1` entities=`1` gaps=`0`
- replay `scope-alpha`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`
- replay `scope-beta`: chain_verified=`true` fail_closed=`false` items=`2` consistent=`true`

### resolver-scope-hint-mismatch — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| scope-hint-mismatch | feedback | true | CROSS_SCOPE | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-project-hint-mismatch — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| project-hint-mismatch | feedback | true | CROSS_SCOPE | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-external-entry-id-no-hints — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| external-entry-id | feedback | true | CROSS_SCOPE | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-ref-not-in-scope — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| ref-not-in-scope | feedback | true | CROSS_SCOPE | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-entry-version-conflict — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| entry-version-conflict | feedback | true | VERSION_MISMATCH | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-ref-conflict — PASS

- category: `target resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| ref-conflict | feedback | true | VERSION_MISMATCH | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`

### resolver-entry-not-found — PASS

- category: `negative_target_resolution`
- reason: all expectations matched
- applied_to_runtime: `false`

| step | action | pass | error | seq | state_version | state_hash | applied | idempotent | reasons |
|---|---|---|---|---|---|---|---|---|---|
| entry-not-found | feedback | true | TARGET_NOT_FOUND | 0 | 0 |  | false | false |  |
- replay `full`: chain_verified=`true` fail_closed=`false` items=`0` consistent=`true`
