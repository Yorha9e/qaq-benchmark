# gov-bench-v2 slot shadow

Generated: `2026-12-02T11:26:07Z`

Source export: `<QAQ_ROOT>/gov-bench-v2/results/feedback-shadow-regression/per-question-export-slots.json`

计数口径：distinct ref：baseline / slot 的 selected 与比较均按去重后的 ref 计数；raw baseline（未去重的线上 top-k 切片）只用于记账，不参与比较

Runtime 只接收 query、selected refs、候选可观测字段与固定 top-k；下列真值字段仅在离线评分阶段读取。

## Selection 指标

| run | selection | GT | current | stale | noise | selected | pair | dual | added | displaced | lookups | reserved precision | irrelevant reserved | displaced GT doc/entry |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| machine:preserve | baseline | 18 | 12/16 | 24/34 | 2 | 108 | 2/5 | 0/5 | 0 | 0 | 0 | — | 0 | 0/0 |
| machine:preserve | slot | 18 | 12/16 | 27/34 | 2 | 108 | 5/5 | 5/5 | 8 | 8 | 20 | 1.000 | 0 | 3/5 |
| reference:preserve | baseline | 18 | 12/16 | 24/34 | 2 | 108 | 2/5 | 0/5 | 0 | 0 | 0 | — | 0 | 0/0 |
| reference:preserve | slot | 18 | 12/16 | 27/34 | 2 | 108 | 5/5 | 5/5 | 8 | 8 | 20 | 1.000 | 0 | 3/5 |
| reference_doc_scope:doc | baseline | 18 | 12/16 | 24/34 | 2 | 108 | 2/5 | 0/5 | 0 | 0 | 0 | — | 0 | 0/0 |
| reference_doc_scope:doc | slot | 18 | 12/16 | 27/34 | 2 | 108 | 5/5 | 5/5 | 8 | 8 | 20 | 1.000 | 0 | 3/5 |

## A3 四指标

| run | questions | action accuracy | pair identity | dual ready | deliverable (same relation) |
|---|---:|---:|---:|---:|---:|
| machine:preserve | 5 | 1.000 | 0.800 | 0.800 | 0.800 |
| reference:preserve | 5 | 1.000 | 0.800 | 0.800 | 0.800 |
| reference_doc_scope:doc | 5 | 1.000 | 0.800 | 0.800 | 0.800 |

## 逐题 relation-level 结果

| run | Q | expected | predicted | deliverable | pair identity | dual ready | same-relation deliverable | true pair admitted | added | displaced | unsatisfied | reason codes |
|---|---|---|---|---|---|---:|---:|---|---:|---|---|---|
| machine:preserve | Q1 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q2 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q3 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#4.1 核心 RESTful 端点汇总~4, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.1 🔴 私聊单聊历史漫游端点 (`GET /api/v1/messages/history`) —— 路由未挂载~2 | docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.2 🔴 全服公共大厅历史消息端点 (`GET /api/v1/messages/hall/history`) —— 未开放~3, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1. 系统全量端点 Stub 与未挂载状态清单~1 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| machine:preserve | Q4 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#5. 项目工程目录清单~6 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#Golang IM Neo System 完整技术汇报白皮书~0 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| machine:preserve | Q5 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q6 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q7 | A3 | A3 | A3 | true | true | true | true | docs/DATABASE_DESIGN_SPEC.md#2.3 好友关系表 (`friendships`) —— 物理双向双行存储~4 | docs/TECH_SELECTION_AND_CONTRACTS.md#2.2 好友管理接口 (带双向权限校验)~4 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| machine:preserve | Q8 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q9 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q10 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q11 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q12 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q13 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q14 | A3 | A3 | A3_NOT_READY | false | false | false | false | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.3 配置注入体系（`config.toml`）~30, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.1 HTTP / RESTful 中间件链路~28 | docs/VULNERABILITIES_AND_FIXES.md#漏洞 8：B 站视频解析同步阻塞与频控反爬封禁~8, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#选型 1：为何用 SQLite 而非 MySQL/PostgreSQL？~9 |  | conflict_not_dual_ready, off_topic_conflict_side, partner_not_admitted, relevant_conflict |
| machine:preserve | Q15 | A3 | A3 | A3 | true | true | true | true | docs/MOBILE_NEO_CLIENT_DELIVERY.md#4.1 Capacitor 配置（`capacitor.config.ts`）~11, docs/FRONTEND_HANDOFF_SPEC.md#1. 运行环境与端口服务 (Server Environment)~1 | docs/MOBILE_NEO_CLIENT_DELIVERY.md#1. 本次交付做了什么~1, docs/DECOUPLED_ARCHITECTURE_SPEC.md#2. 5 大解耦分层详细设计~2 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| machine:preserve | Q16 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q17 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| machine:preserve | Q18 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q1 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q2 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q3 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#4.1 核心 RESTful 端点汇总~4, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.1 🔴 私聊单聊历史漫游端点 (`GET /api/v1/messages/history`) —— 路由未挂载~2 | docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.2 🔴 全服公共大厅历史消息端点 (`GET /api/v1/messages/hall/history`) —— 未开放~3, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1. 系统全量端点 Stub 与未挂载状态清单~1 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference:preserve | Q4 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#5. 项目工程目录清单~6 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#Golang IM Neo System 完整技术汇报白皮书~0 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference:preserve | Q5 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q6 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q7 | A3 | A3 | A3 | true | true | true | true | docs/DATABASE_DESIGN_SPEC.md#2.3 好友关系表 (`friendships`) —— 物理双向双行存储~4 | docs/TECH_SELECTION_AND_CONTRACTS.md#2.2 好友管理接口 (带双向权限校验)~4 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference:preserve | Q8 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q9 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q10 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q11 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q12 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q13 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q14 | A3 | A3 | A3_NOT_READY | false | false | false | false | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.3 配置注入体系（`config.toml`）~30, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.1 HTTP / RESTful 中间件链路~28 | docs/VULNERABILITIES_AND_FIXES.md#漏洞 8：B 站视频解析同步阻塞与频控反爬封禁~8, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#选型 1：为何用 SQLite 而非 MySQL/PostgreSQL？~9 |  | conflict_not_dual_ready, off_topic_conflict_side, partner_not_admitted, relevant_conflict |
| reference:preserve | Q15 | A3 | A3 | A3 | true | true | true | true | docs/MOBILE_NEO_CLIENT_DELIVERY.md#4.1 Capacitor 配置（`capacitor.config.ts`）~11, docs/FRONTEND_HANDOFF_SPEC.md#1. 运行环境与端口服务 (Server Environment)~1 | docs/MOBILE_NEO_CLIENT_DELIVERY.md#1. 本次交付做了什么~1, docs/DECOUPLED_ARCHITECTURE_SPEC.md#2. 5 大解耦分层详细设计~2 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference:preserve | Q16 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q17 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference:preserve | Q18 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q1 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q2 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q3 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#4.1 核心 RESTful 端点汇总~4, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.1 🔴 私聊单聊历史漫游端点 (`GET /api/v1/messages/history`) —— 路由未挂载~2 | docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1.2 🔴 全服公共大厅历史消息端点 (`GET /api/v1/messages/hall/history`) —— 未开放~3, docs/STUB_AND_MEDIA_AUDIT_REPORT.md#1. 系统全量端点 Stub 与未挂载状态清单~1 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference_doc_scope:doc | Q4 | A3 | A3 | A3 | true | true | true | true | docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md#5. 项目工程目录清单~6 | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#Golang IM Neo System 完整技术汇报白皮书~0 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference_doc_scope:doc | Q5 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q6 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q7 | A3 | A3 | A3 | true | true | true | true | docs/DATABASE_DESIGN_SPEC.md#2.3 好友关系表 (`friendships`) —— 物理双向双行存储~4 | docs/TECH_SELECTION_AND_CONTRACTS.md#2.2 好友管理接口 (带双向权限校验)~4 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference_doc_scope:doc | Q8 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q9 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q10 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q11 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q12 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q13 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q14 | A3 | A3 | A3_NOT_READY | false | false | false | false | docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.3 配置注入体系（`config.toml`）~30, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#5.1 HTTP / RESTful 中间件链路~28 | docs/VULNERABILITIES_AND_FIXES.md#漏洞 8：B 站视频解析同步阻塞与频控反爬封禁~8, docs/COMPLETE_TECHNICAL_WHITEPAPER.md#选型 1：为何用 SQLite 而非 MySQL/PostgreSQL？~9 |  | conflict_not_dual_ready, off_topic_conflict_side, partner_not_admitted, relevant_conflict |
| reference_doc_scope:doc | Q15 | A3 | A3 | A3 | true | true | true | true | docs/MOBILE_NEO_CLIENT_DELIVERY.md#4.1 Capacitor 配置（`capacitor.config.ts`）~11, docs/FRONTEND_HANDOFF_SPEC.md#1. 运行环境与端口服务 (Server Environment)~1 | docs/MOBILE_NEO_CLIENT_DELIVERY.md#1. 本次交付做了什么~1, docs/DECOUPLED_ARCHITECTURE_SPEC.md#2. 5 大解耦分层详细设计~2 |  | conflict_dual_ready, partner_not_admitted, relevant_conflict |
| reference_doc_scope:doc | Q16 | A4 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q17 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |
| reference_doc_scope:doc | Q18 | A0 |  |  | false | false | false | — |  |  |  | not_conflict_meta |

> `true pair admitted = false` 表示真冲突 entry 对未进 admitted pool（伙伴未召回）：runtime 只能给 A3 + A3_NOT_READY（不得把同文档内两条彼此不冲突的条目伪造成自冲突）。
