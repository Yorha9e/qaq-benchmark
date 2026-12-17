# Judge consistency

- generated_at: 2026-12-03T16:15:39Z
- results_sha256: d61eaf56ba2a23b3d63d8f4b450f70632ccad90c9abb3630457f2bda643b1ede
- questions_sha256: 65086c503aae86ad4d024f49c5c7ccfd0c6c4fca86526ac231f39b4bd3ef9768
- config_sha256: 6d1d3c867bd2e7e19af80618abe1caf7158171a431324591b0cbf1948444f1ab
- generation_model: step-5-preview
- generation_max_tokens: 131072
- generation_temperature: 0.0
- generation_prompt_versions: map[gen-v2:205]
- judge_model: step-5-preview
- judge_prompt_version: judge-v2
- judge_prompt_sha256: d660c045f3fdefe08bc1ec0f33dab0d6a54f12fee487353a7dc112bc6beed3ba
- judge_temperature: 0.0
- original_judge_versions: map[judge-v2:205]
- original_judge_models: map[step-5-preview:205]
- original_judge_prompt_hashes: map[d660c045f3fdefe08bc1ec0f33dab0d6a54f12fee487353a7dc112bc6beed3ba:205]
- original_judge_errors: map[]
- repeat_judge_errors: map[llm: HTTP 502: {"error":{"code":502,"message":"upstream request failed: Post \"https://api.stepfun.com/step_plan/v1/chat/completions\": dial tcp: lookup api.stepfun.com: no such host","status":"UNAVAILABLE"}}
:24 llm: HTTP 502: {"error":{"code":502,"message":"upstream request failed: Post \"https://api.stepfun.com/step_plan/v1/chat/completions\": net/http: TLS handshake timeout","status":"UNAVAILABLE"}}
:20 llm: HTTP 502: {"error":{"code":502,"message":"upstream request failed: Post \"https://api.stepfun.com/step_plan/v1/chat/completions\": read tcp 192.168.199.95:60220-\u003e180.184.137.7:443: wsarecv: A connection attempt failed because the connected party did not properly respond after a period of time, or establi…:3 llm: HTTP 502: {"error":{"code":502,"message":"upstream request failed: Post \"https://api.stepfun.com/step_plan/v1/chat/completions\": read tcp 192.168.199.95:63531-\u003e180.184.137.30:443: wsarecv: An existing connection was forcibly closed by the remote host.","status":"UNAVAILABLE"}}
:3]
- self_judge_risk: true
- rows: 205
- comparable_rows: 155
- uncomparable_rows: 50
- original_usable: 205
- repeat_usable: 155
- fully_consistent: 143 (92.26% of comparable)
- correct_agreement: 148 (95.48%)
- verdict_agreement: 152 (98.06%)
- fact_count_agreement: 155 (100.00%)
- fact_text_agreement: 140 (90.32%)
- fact_alignment_fallback_rows: 8
- zero_fact_extras_discarded_rows: 0
- verdict_correct_conflict_rows: 10
