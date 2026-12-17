# Feedback Shadow Replay

- chain_verified: `true`
- items: `6`
- fail_closed: `false`
- boundary: shadow only: applied_to_runtime=false; baseline vector/recall indexes have no invalidation target; automatic actions remain frozen

## States
- `project:proj-alpha`: version=2 derived_from_seq=3 hash=`06fdf377a4053393daece6d0be308ba4771d8b1fe568b3fbf6a8ebc285686ce9`

## Timeline
- seq=2 kind=feedback scope=project:proj-alpha trace=trace-feedback-demo state_version=1 verdict= rollback_to=0 reasons=
- seq=2 kind=state_transition scope=project:proj-alpha trace=trace-feedback-demo state_version=1 verdict= rollback_to=0 reasons=
- seq=3 kind=feedback scope=project:proj-alpha trace=trace-feedback-demo state_version=2 verdict= rollback_to=0 reasons=
- seq=3 kind=state_transition scope=project:proj-alpha trace=trace-feedback-demo state_version=2 verdict= rollback_to=0 reasons=
- seq=4 kind=feedback_regression scope=project:proj-alpha trace= state_version=3 verdict=pass rollback_to=0 reasons=
- seq=5 kind=feedback_rollback scope=project:proj-alpha trace= state_version=2 verdict= rollback_to=2 reasons=
