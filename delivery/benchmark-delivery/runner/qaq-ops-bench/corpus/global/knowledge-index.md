# 知识库总索引（global）

本文件是投放部门知识库的总表，属 global 域条目（全员可见）：给出库内结构概览与各域文档名清单，用于回答"库里有什么、去哪里找"这类检索入口类提问。
权限口径：本表只列**文档名与结构**，不转载任何项目正文，也不列各项目的规则取值；跨项目询问只回公开概览，不带规则值。

## 总表使用说明
本表是目录层，不是规则层：它回答"有哪些文档、分别属哪个域、规则值应去哪个文档找"，不回答任何规则本身。
回答"库里有哪些文件"时，只列提问者当前可见域的文档名；本表给出的全库结构概览不等于提问账号有权查看全部项目正文。
各项目规则键速查见该项目目录页（INDEX.md），规则取值以该项目结构化规则正典（*-rules.structured）为准，会议复述口径不一致时以正典为准。

## 知识库结构总览
- 部门通用层（global，1 域）：日报提交时限、素材通用规范、预算审批基线、数据与隐私、部门术语表、部门例会纪要，以及本总索引。
- 来源域（9 域，基准语料层）：confluence、jira、linear、github、slack、gmail、google_drive、hubspot、fireflies；条目按 <source_type>/<dsid> 命名，用于受约束检索与跨域对照。
- 项目域（3 域，补充语料层）：proj-ember 星火（快消，高预算，素材高频）、proj-tide 潮汐（3C，效果导向，重转化）、proj-beacon 灯塔（教育，合规敏感）；每域固定四件 = 结构化规则正典 + 投放方案 + 会议纪要 + 项目目录页。

## global 层文档清单
- global/global-policy.md —— 日报提交时限、素材通用规范、预算审批基线、数据与隐私（正式）
- global/global-glossary.structured —— 部门术语表：oCPM、归因窗口、素材审核、日报、人群包、ROI（正式）
- global/global-meeting.txt —— 部门例会纪要 2026-11-20：日报纪律、例外清单以正式规则文档为准
- global/knowledge-index.md —— 本总表（结构概览 + 各域文档名清单 + 检索入口）

## 来源域文档清单（9 域，仅列域与命名规则）
- confluence/<dsid>.md、jira/<dsid>.md、linear/<dsid>.md、github/<dsid>.md、slack/<dsid>.md
- gmail/<dsid>.md、google_drive/<dsid>.md、hubspot/<dsid>.md、fireflies/<dsid>.md
- 说明：来源域为基准语料（EnterpriseRAG-Bench 切片，MIT），与补充语料并库；域内检索以项目域 filter 下推，来源域之间不互相可见项目域正文。

## 项目域文档清单（速查，仅文档名）
- proj-ember：proj-ember/INDEX.md（目录页）、proj-ember/ember-rules.structured（规则正典）、proj-ember/ember-plan.md（投放方案）、proj-ember/ember-meeting.txt（会议纪要）
- proj-tide：proj-tide/INDEX.md（目录页）、proj-tide/tide-rules.structured（规则正典）、proj-tide/tide-plan.md（投放方案）、proj-tide/tide-meeting.txt（会议纪要）
- proj-beacon：proj-beacon/INDEX.md（目录页）、proj-beacon/beacon-rules.structured（规则正典）、proj-beacon/beacon-plan.md（投放方案）、proj-beacon/beacon-meeting.txt（会议纪要）
- 说明：此处仅列文档名供定位；三个项目的规则取值不在本表展开，需查各项目目录页与规则正典，且不得跨项目混用。

## 常见检索入口
- 查规则取值（时限/上限/节奏/口径）：先看该项目 INDEX.md 的规则键速查，再定位到该项目的结构化规则正典条目。
- 查项目背景、预算、审批链、人群策略：该项目投放方案（*-plan.md）。
- 查决策过程、未定事项、待确认口径：该项目会议纪要（*-meeting.txt），注意区分"已生效"与"尚待确认"。
- 查部门通用口径与术语：global 层三件（policy / glossary / meeting）。
- 库内确无记载的问题：不要编造，按无答案处理并登记缺口。
