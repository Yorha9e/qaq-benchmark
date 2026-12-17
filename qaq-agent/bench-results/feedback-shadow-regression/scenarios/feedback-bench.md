# Feedback Shadow Scenario Benchmark

- schema_version: `fb-bench-report-v1`
- generated_at: `2026-12-02T13:36:13.6033649Z`
- scenarios: `16` (pass `16`, fail `0`)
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
