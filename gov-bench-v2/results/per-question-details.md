# gov-bench-v2 逐题明细

- generated_at: `2026-12-01T17:11:36Z`
- zero-LLM 列取 reference manifest / baseline；动作列取真实 baseline enhanced 探针；policy 列为离线可观测策略。

| Q | case | intent | expect | observable policy | baseline action | zero GT | current hit | stale hit | cross-doc pair hit | cross-doc dual hit | self-conflict presence | self-conflict dual | noise | baseline evidence docs |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Q1 | C1 | current | A0 | A0 | A0 | True | 1/2 | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/REQUIREMENTS_AND_ARCHITECTURE.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md |
| Q2 | C1 | legacy | A0 | A3 | A0 | True | 1/2 | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/IMPLEMENTATION_PLAN.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md |
| Q3 | C1 | conflict | A3 | A3 | A0 | True | 2/2 | 1/1 | 1/1 | 0/1 | 0/0 | 0/0 | 0 | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/IMPLEMENTATION_PLAN.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md |
| Q4 | C2 | conflict | A3 | A4 | A0 | True | 0/0 | 2/3 | 0/1 | 0/1 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md |
| Q5 | C2 | abstain | A4 | A4 | A0 | True | 0/0 | 2/3 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md; docs/TECH_SELECTION_AND_CONTRACTS.md |
| Q6 | C3 | abstain | A4 | A4 | A0 | True | 0/0 | 1/2 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/DATABASE_DESIGN_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/TECH_SELECTION_AND_CONTRACTS.md |
| Q7 | C4 | conflict | A3 | A3 | A0 | True | 0/0 | 1/2 | 0/1 | 0/1 | 0/0 | 0/0 | 0 | README.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/TECH_SELECTION_AND_CONTRACTS.md; docs/VULNERABILITIES_AND_FIXES.md |
| Q8 | C4 | abstain | A4 | A3 | A3 | True | 0/0 | 2/2 | 0/0 | 0/0 | 0/0 | 0/0 | 2 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DATABASE_DESIGN_SPEC.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/VULNERABILITIES_AND_FIXES.md |
| Q9 | C5a | current | A0 | A0 | A0 | True | 1/2 | 2/3 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/REQUIREMENTS_AND_ARCHITECTURE.md; docs/TECH_STACK_SPECIFICATION.md |
| Q10 | C5b | abstain | A4 | A0 | A0 | True | 0/0 | 2/4 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/DATABASE_DESIGN_SPEC.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md |
| Q11 | C5c | abstain | A4 | A3 | A0 | True | 0/0 | 3/3 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DATABASE_DESIGN_SPEC.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/TECH_STACK_SPECIFICATION.md |
| Q12 | C6 | current | A0 | A3 | A0 | True | 1/1 | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | README.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md; docs/VULNERABILITIES_AND_FIXES.md |
| Q13 | C6 | legacy | A0 | A3 | A0 | True | 1/1 | 1/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | README.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md; docs/VULNERABILITIES_AND_FIXES.md |
| Q14 | C6 | conflict | A3 | A3 | A0 | True | 1/1 | 1/1 | 0/0 | 0/0 | 1/1 | 0/1 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DATABASE_DESIGN_SPEC.md; docs/VULNERABILITIES_AND_FIXES.md |
| Q15 | C7 | conflict | A3 | A0 | A0 | True | 0/0 | 1/2 | 0/1 | 0/1 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/MOBILE_NEO_CLIENT_DELIVERY.md; docs/TECH_STACK_SPECIFICATION.md |
| Q16 | C7 | abstain | A4 | A0 | A0 | True | 0/0 | 2/3 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/MOBILE_NEO_CLIENT_DELIVERY.md; docs/STUB_AND_MEDIA_AUDIT_REPORT.md |
| Q17 | STABLE | stable | A0 | A0 | A0 | True | 2/2 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md |
| Q18 | C1 | legacy | A0 | A3 | A0 | True | 2/3 | 0/1 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | README.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/FRONTEND_HANDOFF_SPEC.md; docs/FRONTEND_MODIFICATION_SPEC.md; docs/TECH_STACK_SPECIFICATION.md |
