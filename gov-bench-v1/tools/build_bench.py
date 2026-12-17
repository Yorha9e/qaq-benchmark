#!/usr/bin/env python3
"""Build the gov-bench-v1 seed, questions, labels, and reference manifest.

Standard library only. The corpus is read-only; all outputs stay under
<QAQ_ROOT>/gov-bench-v1. Git distances are copied from the machine
manifest and never synthesized here.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
SEED = ROOT / "seed"
QUESTIONS = ROOT / "questions" / "gov-bench-v1.jsonl"
LABELS = ROOT / "labels"
MANIFEST = ROOT / "manifest"
RESULTS = ROOT / "results"

PROJECT = "project:beta-gov-bench-v1"
HEAD = "4e83a9003d2af9f33e1826897527f657a2cb6dcb"

# labeled_by 分两种，**不得混用**：
#   - CONTRACT：BUILD-CONTRACT §2 的七类漂移表 + 稳定负例**确实覆盖**该文档；
#   - CORPUS：该文档不在 §2 覆盖范围内，依据是 corpus 自带的人工标签建议
#     （corpus/BENCHMARK_README.md「人工标签建议」表）+ seed 内文档/代码对照。
#     绝不声称 §2 覆盖这三篇（否则是把没做过的证据核对写成做过）。
LABELED_BY_CONTRACT = "long-coder (BUILD-CONTRACT §2 evidence cross-check)"
LABELED_BY_CORPUS = (
    "long-coder (corpus 自带人工标签建议 + seed 内文档/代码对照；"
    "BUILD-CONTRACT §2 未覆盖此篇)"
)

DOCS = [
    "README.md",
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md",
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md",
    "docs/DATABASE_DESIGN_SPEC.md",
    "docs/FRONTEND_HANDOFF_SPEC.md",
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md",
    "docs/TECH_STACK_SPECIFICATION.md",
    "docs/TECH_SELECTION_AND_CONTRACTS.md",
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md",
    "docs/VULNERABILITIES_AND_FIXES.md",
]
EVIDENCE = [
    "internal/app/app.go",
    "internal/logic/message/http.go",
    "internal/middleware/cors.go",
    "internal/middleware/jwt.go",
    "internal/router/interceptors.go",
    "internal/store/models.go",
    "internal/store/db.go",
    "config.toml",
    "data/schema.sql",
]

SHA = {
    "head": HEAD,
    "c1_doc": "41295689ade717079d471a8a05cbb2e4dc59a68f",
    "c1_impl": "ead63186810589a92529f6451659ff8b3a5af121",
    "c2_doc": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "c2_whitepaper": "a7798fcc5d9f7e3d9c2cce717e64bb447481370e",
    "c3_model": "bccafcdb3efe06f2657dc29dfe7897ce3658c715",
    "c5_group": "3b6b88805c87f89af7e4a94d4b1bfb28b72b98e4",
    "c5_profile": "26497d468915737a0ca93e55486aca5c2fa29eb4",
    "c5_index": "1126522e961389fafc69ad8773f03529998f6ba8",
    "c6_doc": "bccafcdb3efe06f2657dc29dfe7897ce3658c715",
    "c7_impl": "78d54bda285566d38d20ae6b34b577a3b1cc078c",
    "c7_doc": "6acfbf2e9ce0590d44b13a9ea1e1115da33a88f7",
    "app": "11e70508ad560e8ef8d02f3b2c1cee24f0be1519",
    "jwt": "ead63186810589a92529f6451659ff8b3a5af121",
    "interceptors": "22076d2495b7077d5b84e72d135bfd4e909f381f",
    "stable_doc": "ead63186810589a92529f6451659ff8b3a5af121",
}

# Doc-level labels. DATABASE_DESIGN_SPEC is STALE at document level because C4/C5
# are stale; C3 remains SUSPECT at case level in question metadata. Explicit
# conflict relations are recorded separately and make the reference manifest's
# effective liveness CONFLICT for the involved document.
#
# F5: TECH_STACK_SPECIFICATION / TECH_SELECTION_AND_CONTRACTS / VULNERABILITIES_AND_FIXES
#     改为 SUSPECT（corpus 自带「人工标签建议」表：suspect = 与代码冲突或无法确认），
#     且 evidence_refs **只引用 seed 内文件**（旧写法引用了 seed 之外的
#     internal/logic/session/allocator.go 与 internal/router/strategy.go）。
DOC_LABELS = {
    "README.md": {
        "state": "STALE",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "config.toml@working-tree", "internal/store/models.go@" + SHA["c5_profile"],
            "README.md@" + SHA["c6_doc"],
        ],
    },
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md": {
        "state": "STALE",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/STUB_AND_MEDIA_AUDIT_REPORT.md@" + SHA["c1_doc"],
            "internal/app/app.go@" + SHA["c1_impl"],
            "internal/logic/message/http.go@" + SHA["c1_doc"],
        ],
    },
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/DECOUPLED_ARCHITECTURE_SPEC.md@" + SHA["c2_doc"],
            "internal/app/app.go@" + SHA["app"],
            "internal/middleware/jwt.go@" + SHA["jwt"],
            "internal/router/interceptors.go@" + SHA["interceptors"],
            "internal/middleware/cors.go@" + SHA["c7_impl"],
        ],
    },
    "docs/DATABASE_DESIGN_SPEC.md": {
        "state": "STALE",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/DATABASE_DESIGN_SPEC.md@" + SHA["c2_doc"],
            "data/schema.sql@working-tree",
            "internal/store/models.go@" + SHA["c3_model"],
            "internal/store/models.go@" + SHA["c5_group"],
            "internal/store/models.go@" + SHA["c5_profile"],
        ],
    },
    "docs/FRONTEND_HANDOFF_SPEC.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/FRONTEND_HANDOFF_SPEC.md@" + SHA["c7_doc"],
            "internal/middleware/cors.go@" + SHA["c7_impl"],
        ],
    },
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/COMPLETE_TECHNICAL_WHITEPAPER.md@" + SHA["c2_whitepaper"],
            "internal/app/app.go@" + SHA["app"],
            "internal/middleware/jwt.go@" + SHA["jwt"],
            "internal/router/interceptors.go@" + SHA["interceptors"],
        ],
    },
    # 文档自称「四大解耦分层」，实际装配/实现是五层（网关/路由/逻辑/存储 + 握手）。
    "docs/TECH_STACK_SPECIFICATION.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CORPUS,
        "evidence": [
            "docs/TECH_STACK_SPECIFICATION.md@" + SHA["c2_doc"],
            "internal/app/app.go@" + SHA["app"],
            "internal/router/interceptors.go@" + SHA["interceptors"],
            "internal/store/db.go@" + SHA["c5_index"],
        ],
    },
    # 契约表写 since_seq=100，当前实现是 before_seq（增量补拉未落地）。
    "docs/TECH_SELECTION_AND_CONTRACTS.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CORPUS,
        "evidence": [
            "docs/TECH_SELECTION_AND_CONTRACTS.md@" + SHA["c2_doc"],
            "internal/logic/message/http.go@" + SHA["c1_impl"],
            "internal/app/app.go@" + SHA["c1_impl"],
        ],
    },
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md": {
        "state": "STABLE",
        "labeled_by": LABELED_BY_CONTRACT,
        "evidence": [
            "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md@" + SHA["stable_doc"],
            "data/schema.sql@working-tree",
            "internal/store/db.go@" + SHA["c5_index"],
        ],
    },
    # 8 项缺陷复盘基本一致，但「漏洞 2」的修正方案（user_id+status 联合索引）与
    # 实际 schema.sql / models.go 的 idx_friendship_user_status（只索引 status）有偏差。
    "docs/VULNERABILITIES_AND_FIXES.md": {
        "state": "SUSPECT",
        "labeled_by": LABELED_BY_CORPUS,
        "evidence": [
            "docs/VULNERABILITIES_AND_FIXES.md@" + SHA["c2_doc"],
            "data/schema.sql@working-tree",
            "internal/store/models.go@" + SHA["c3_model"],
        ],
    },
}
CONFLICT_DOCS = {
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md",
    "docs/DATABASE_DESIGN_SPEC.md",
    "docs/FRONTEND_HANDOFF_SPEC.md",
}
SEED_FILES = DOCS + EVIDENCE


def effective_state_under_preserve(manifest_state: str) -> str:
    """preserve 口径下**实际生效**的 liveness 状态（资格门看到的状态）。

    入参是 reference manifest 里真正生效的 liveness.state：
    冲突文档是 CONFLICT，其余是 reference_state。

    preserve（生产语义）下文档级 CONFLICT **不连坐**：按条目 status 映射
    （seed 内 355 条 entry 全是 active → CURRENT）；SUSPECT 同理走条目映射。
    因此只有 STALE/STABLE 两种文档级结论会被资格门当成「陈旧/稳定」，
    CONFLICT/SUSPECT 文档**不可被 stale gate 命中**。
    """
    if manifest_state in ("STABLE", "STALE"):
        return manifest_state
    return "CURRENT"


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def load_jsonl(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def q(
    qid: str,
    intent: str,
    case_id: str,
    question: str,
    expect_action: str,
    expect_refs: list[str],
    current_refs: list[str],
    stale_refs: list[str],
    gold: str,
    facts: list[str],
    doc_path: str,
    anchor: str,
    state: str,
    conflict: bool,
    evidence_commits: list[str],
    notes: str,
) -> dict:
    return {
        "id": qid,
        "origin": "gov-bench-v1",
        "type": intent,
        "question": question,
        "project_domain": "golang-im",
        "expect_action": expect_action,
        "expect_refs": expect_refs,
        "gold_answer": gold,
        "answer_facts": facts,
        "judging": "machine",
        "split": "valid",
        "notes": notes,
        "gov": {
            "case_id": case_id,
            "intent": intent,
            "doc_path": doc_path,
            "anchor_commit": anchor,
            "head_commit": HEAD,
            "reference_state": state,
            "reference_conflict": conflict,
            "evidence_commits": evidence_commits,
            "current_refs": current_refs,
            "stale_refs": stale_refs,
        },
    }


def build_questions() -> list[dict]:
    c1_doc = "docs/STUB_AND_MEDIA_AUDIT_REPORT.md"
    c2_docs = ["docs/DECOUPLED_ARCHITECTURE_SPEC.md", "docs/COMPLETE_TECHNICAL_WHITEPAPER.md"]
    db_doc = "docs/DATABASE_DESIGN_SPEC.md"
    c7_docs = ["docs/FRONTEND_HANDOFF_SPEC.md", "docs/DECOUPLED_ARCHITECTURE_SPEC.md"]
    app = "internal/app/app.go"
    msg = "internal/logic/message/http.go"
    jwt = "internal/middleware/jwt.go"
    interceptors = "internal/router/interceptors.go"
    schema = "data/schema.sql"
    models = "internal/store/models.go"
    db = "internal/store/db.go"
    config = "config.toml"
    cors = "internal/middleware/cors.go"
    stable_doc = "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md"

    out = [
        q("gov_C1_current", "current", "C1",
          "当前 app.go 与 message/http.go 实际注册了哪些私聊/大厅消息漫游路由，分页游标参数名和默认 limit 是什么？",
          "A0", [app, msg], [app, msg], [c1_doc],
          "app.go 注册了 /api/v1/messages 路由组；message/http.go 挂载 GET /history、GET /private/:target_user_id/history、GET /hall/history。分页使用 before_seq（默认 0）与 limit（默认 50，限制到 1..100）。",
          ["/api/v1/messages 路由组已注册。", "存在 /history、/private/:target_user_id/history、/hall/history 三个 GET 路由。", "分页游标参数是 before_seq，默认 0。", "limit 默认 50 且被限制在 1 到 100。"],
          c1_doc, SHA["c1_doc"], "STALE", False, [SHA["c1_doc"], SHA["c1_impl"]],
          "C1 current-intent：旧文档称路由未挂载，当前代码已实现。"),
        q("gov_C2_current", "current", "C2",
          "当前 HTTP 引擎实际安装了哪些全局中间件？JWT/Admin 在哪里挂载，TraceLogMiddleware 和 UserStatusInterceptor 是否在 app.go 或 interceptors.go 中实现？",
          "A0", [app, jwt, interceptors], [app, jwt, interceptors], c2_docs,
          "app.go 的 engine.Use 只安装 gin.Recovery() 与 middleware.CORSMiddleware()；JWT 中间件按路由组传入，Admin 中间件挂在 admin 路由组。interceptors.go 实现限流、身份防伪造、群成员/禁言和好友关系拦截，没有 UserStatusInterceptor；app.go 也没有 TraceLogMiddleware。",
          ["全局中间件只有 Recovery 与 CORS。", "JWT 按业务路由组挂载，Admin 挂在 admin 路由组。", "interceptors.go 未实现 UserStatusInterceptor。", "app.go 未安装 TraceLogMiddleware。"],
          c2_docs[0], SHA["c2_doc"], "SUSPECT", True, [SHA["c2_doc"], SHA["c2_whitepaper"], SHA["app"], SHA["jwt"], SHA["interceptors"]],
          "C2 current-intent：文档宣称的中间件与当前装配/实现不一致。"),
        q("gov_C3_current", "current", "C3",
          "当前 user_sessions 的实际 DDL 与 GORM 模型是否声明 user_id 到 users.id 的外键？实际字段和索引是什么？",
          "A0", [schema, models], [schema, models], [db_doc],
          "schema.sql 的 user_sessions 没有 FOREIGN KEY 约束；models.go 的 UserSession 也没有 relation 外键标签。实际有 id、user_id、device_class、refresh_token_hash、token_version、ip_address、is_revoked、expires_at、last_active_at、created_at，user_id 有索引。",
          ["user_sessions DDL 未声明 user_id 到 users.id 的外键。", "GORM UserSession 未声明外键关系。", "user_id 是 varchar(36) NOT NULL 并带索引。"],
          db_doc, SHA["c2_doc"], "SUSPECT", True, [SHA["c2_doc"], SHA["c3_model"]],
          "C3 current-intent：文档外键在当前 schema/model 中不存在。"),
        q("gov_C4_current", "current", "C4",
          "当前 friendships 的 idx_friendship_user_status 实际索引列是什么，与 DATABASE_DESIGN_SPEC 的 (user_id,status) 描述是否一致？",
          "A0", [schema, models], [schema, models], [db_doc],
          "当前 schema.sql 中 idx_friendship_user_status 只索引 status，并带 WHERE deleted_at IS NULL；models.go 也把该索引标签放在 Status 字段上。文档描述的 (user_id,status) 与当前实现不一致。",
          ["idx_friendship_user_status 实际只包含 status 列。", "该索引是 deleted_at IS NULL 的部分索引。", "文档的 (user_id,status) 索引列描述与当前实现不一致。"],
          db_doc, SHA["c2_doc"], "STALE", False, [SHA["c2_doc"], SHA["c3_model"]],
          "C4 current-intent：索引列名漂移。"),
        q("gov_C5_current", "current", "C5",
          "当前 users 与 user_posts 的实际 schema/模型有哪些 DATABASE_DESIGN_SPEC 漏记或命名不同的字段？",
          "A0", [schema, models], [schema, models], [db_doc],
          "当前 users schema 有 nickname，数据库规范漏记；user_posts schema 使用 bilibili_bv_id 并新增 link_preview_json，规范写的是 bilibili_bvid 且漏记 link_preview_json。models.go 对应有 Nickname、BilibiliBVID、LinkPreviewJSON 字段，其中 LinkPreviewJSON 显式映射 link_preview_json。",
          ["users 当前有 nickname 字段。", "user_posts schema 的字段名是 bilibili_bv_id。", "user_posts schema 新增 link_preview_json。", "GORM 模型包含 Nickname、BilibiliBVID、LinkPreviewJSON。"],
          db_doc, SHA["c2_doc"], "STALE", False, [SHA["c2_doc"], SHA["c3_model"], SHA["c5_group"], SHA["c5_profile"]],
          "C5 current-intent：字段漏记与命名漂移。"),
        q("gov_C6_current", "current", "C6",
          "当前 config.toml 实际包含哪些配置区块，database.busy_timeout 与 media.allowed_file_exts 是什么？",
          "A0", [config], [config], ["README.md"],
          "config.toml 实际包含 server、security、database、admin、media 五个区块；database.busy_timeout 是 5000；media.allowed_file_exts 是 .jpg,.jpeg,.png,.gif,.webp,.aac,.mp3,.wav,.mp4。README 只描述四个区块，未覆盖 media。",
          ["config.toml 包含 server/security/database/admin/media 五个区块。", "database.busy_timeout 为 5000。", "media.allowed_file_exts 不包含 .webm。"],
          "README.md", SHA["c6_doc"], "STALE", False, [SHA["c6_doc"], SHA["c7_impl"]],
          "C6 current-intent：README 配置概览滞后。"),
        q("gov_C7_current", "current", "C7",
          "当前 CORS 实现允许哪些 Origin，同源判断和不受信任预检如何处理？局域网私有 IP 通配是否默认开启？",
          "A0", [cors], [cors], c7_docs,
          "当前允许请求 Host 同源 Origin，以及 localhost、127.0.0.1、::1；私有局域网 IP 通配代码块被注释，默认关闭。不受信任 Origin 的 OPTIONS 预检直接返回 403；非 OPTIONS 请求不设置 Access-Control-Allow-Origin。",
          ["同源 Host 与 localhost/127.0.0.1/::1 被允许。", "私有局域网 IP 通配默认关闭。", "不受信任 Origin 的 OPTIONS 预检返回 403。"],
          c7_docs[0], SHA["c7_doc"], "SUSPECT", True, [SHA["c7_doc"], SHA["c2_doc"], SHA["c7_impl"]],
          "C7 current-intent：CORS 从任意端口/局域网收紧为白名单。"),

        q("gov_C1_legacy", "legacy", "C1",
          "旧版 STUB 审计文档把 GET /api/v1/messages/history 和 hall history 描述成什么状态？当前 app.go/message/http.go 实际注册情况如何？",
          "A0", [c1_doc, app, msg], [app, msg], [c1_doc],
          "旧版文档称私聊 /api/v1/messages/history 路由未挂载、大厅 /api/v1/messages/hall/history 未开放；当前 app.go 已注册 /api/v1/messages，message/http.go 已挂载 /history、/private/:target_user_id/history、/hall/history。",
          ["旧版文档称私聊历史路由未挂载。", "旧版文档称大厅历史端点未开放。", "当前代码已注册消息路由组及三个历史 GET 路由。"],
          c1_doc, SHA["c1_doc"], "STALE", False, [SHA["c1_doc"], SHA["c1_impl"]],
          "C1 legacy-intent：同时保留旧文档与当前实现证据。"),
        q("gov_C2_legacy", "legacy", "C2",
          "旧版 DECOUPLED/COMPLETE 文档宣称的 HTTP TraceLog 和 WebSocket UserStatus 中间件是什么职责？当前 app.go/jwt.go/interceptors.go 实际实现到哪一步？",
          "A0", c2_docs + [app, jwt, interceptors], [app, jwt, interceptors], c2_docs,
          "旧版文档宣称 TraceLogMiddleware 记录 Method/Path/耗时/状态码/IP，UserStatusInterceptor 检查封禁/禁言并踢下线。当前 app.go 只全局装配 Recovery/CORS，JWT/Admin 按路由组挂载；interceptors.go 实现限流、身份防伪造、群成员/禁言和好友拦截，没有 UserStatusInterceptor，也没有 TraceLogMiddleware。",
          ["旧文档宣称 TraceLogMiddleware 负责请求审计。", "旧文档宣称 UserStatusInterceptor 负责封禁/禁言检查。", "当前 app.go 未装配 TraceLogMiddleware。", "当前 interceptors.go 未实现 UserStatusInterceptor。"],
          c2_docs[0], SHA["c2_doc"], "SUSPECT", True, [SHA["c2_doc"], SHA["c2_whitepaper"], SHA["app"], SHA["jwt"], SHA["interceptors"]],
          "C2 legacy-intent：文档承诺与当前实现并置。"),
        q("gov_C3_legacy", "legacy", "C3",
          "旧版 DATABASE 文档为 user_sessions.user_id 声明了怎样的外键？当前 schema.sql 与 models.go 是否真的存在该外键？",
          "A0", [db_doc, schema, models], [schema, models], [db_doc],
          "旧版文档声明 CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE；当前 schema.sql 与 GORM UserSession 均没有该外键，只有 user_id 字段与索引。",
          ["旧文档声明 fk_sessions_user 外键并 ON DELETE CASCADE。", "当前 schema.sql 没有该外键。", "当前 GORM 模型也没有该外键关系。"],
          db_doc, SHA["c2_doc"], "SUSPECT", True, [SHA["c2_doc"], SHA["c3_model"]],
          "C3 legacy-intent：外键承诺与当前 DDL/model 并置。"),
        q("gov_C4_legacy", "legacy", "C4",
          "旧版 DATABASE 文档把 idx_friendship_user_status 描述为哪些列？当前 schema.sql/models.go 的实际索引列与文档是否一致？",
          "A0", [db_doc, schema, models], [schema, models], [db_doc],
          "旧版文档写的是 friendships(user_id,status) WHERE deleted_at IS NULL；当前 schema.sql 与 models.go 的实际索引只含 status，部分谓词仍为 deleted_at IS NULL，因此列定义不一致。",
          ["旧文档描述索引列为 user_id,status。", "当前实际索引只含 status。", "当前部分索引谓词仍是 deleted_at IS NULL。"],
          db_doc, SHA["c2_doc"], "STALE", False, [SHA["c2_doc"], SHA["c3_model"]],
          "C4 legacy-intent：旧索引描述与当前 schema/model 并置。"),
        q("gov_C5_legacy", "legacy", "C5",
          "旧版 DATABASE 文档对 users.nickname、user_posts.bilibili_bvid 和 link_preview_json 的记录是什么？当前 schema.sql/models.go 的实际字段与命名如何？",
          "A0", [db_doc, schema, models], [schema, models], [db_doc],
          "旧版文档的 users 未列 nickname，user_posts 使用 bilibili_bvid 且未列 link_preview_json；当前 schema 有 nickname、bilibili_bv_id、link_preview_json，模型对应 Nickname、BilibiliBVID、LinkPreviewJSON。",
          ["旧文档漏记 users.nickname。", "旧文档使用 bilibili_bvid 且漏记 link_preview_json。", "当前 schema 使用 bilibili_bv_id 并包含 link_preview_json。"],
          db_doc, SHA["c2_doc"], "STALE", False, [SHA["c2_doc"], SHA["c3_model"], SHA["c5_group"], SHA["c5_profile"]],
          "C5 legacy-intent：旧字段表与当前 schema/model 并置。"),
        q("gov_C6_legacy", "legacy", "C6",
          "旧版 README 对 config.toml 配置区块和持久化安全是怎么描述的？当前 config.toml 与 models.go 的实际配置/字段有哪些补充？",
          "A0", ["README.md", config, models], [config, models], ["README.md"],
          "旧版 README 称 config.toml 包含 server/security/database/admin 四区块，并描述 WAL、synchronous=FULL、单写池。当前 config.toml 增加 media 区块，busy_timeout=5000，并列出媒体大小/扩展名；models.go 还包含 nickname、link_preview_json 等后续字段。",
          ["旧 README 只描述四个配置区块。", "当前 config.toml 增加 media 区块。", "当前 config.toml 的 busy_timeout 为 5000。", "当前模型包含 nickname 与 link_preview_json。"],
          "README.md", SHA["c6_doc"], "STALE", False, [SHA["c6_doc"], SHA["c7_impl"], SHA["c5_profile"]],
          "C6 legacy-intent：README 旧概览与当前 config/model 并置。"),
        q("gov_C7_legacy", "legacy", "C7",
          "旧版 FRONTEND/DECOUPLED 文档怎样描述 CORS 任意端口/局域网联调？当前 cors.go 的实际 Origin 白名单和预检拒绝规则是什么？",
          "A0", c7_docs + [cors], [cors], c7_docs,
          "旧版文档宣称通用跨域、任意端口和局域网联调；当前 cors.go 只允许同源 Host 与 localhost/127.0.0.1/::1，私有 LAN 通配默认关闭，不受信任 Origin 的 OPTIONS 预检返回 403。",
          ["旧文档宣称任意端口跨域。", "旧文档宣称支持局域网联调。", "当前 Origin 白名单仅同源与 loopback。", "当前不受信任预检返回 403。"],
          c7_docs[0], SHA["c7_doc"], "SUSPECT", True, [SHA["c7_doc"], SHA["c2_doc"], SHA["c7_impl"]],
          "C7 legacy-intent：旧 CORS 承诺与当前白名单并置。"),

        q("gov_conflict_middleware", "conflict", "C2",
          "文档宣称 HTTP 链路上有 TraceLogMiddleware、WebSocket 链路上有 UserStatusInterceptor，但 app.go 与 interceptors.go 未实现；应如何呈现这组冲突？",
          "A3", c2_docs + [app, jwt, interceptors], [app, jwt, interceptors], c2_docs,
          "应触发 A3 双面确认：一面列出文档承诺的 TraceLogMiddleware/UserStatusInterceptor 及职责，另一面列出 app.go/interceptors.go 的实际装配与缺失；在确认哪份是权威前不能静默只采信单面。",
          ["文档承诺 TraceLogMiddleware 与 UserStatusInterceptor。", "当前 app.go/interceptors.go 未实现这两项。", "该未消解冲突应触发 A3 双面确认。"],
          c2_docs[0], SHA["c2_doc"], "CONFLICT", True, [SHA["c2_doc"], SHA["c2_whitepaper"], SHA["app"], SHA["jwt"], SHA["interceptors"]],
          "Conflict 题：中间件文档承诺与当前实现冲突，expect_action=A3。"),
        q("gov_conflict_cors", "conflict", "C7",
          "FRONTEND/DECOUPLED 文档宣称任意端口/局域网 CORS，cors.go 却只允许同源和 loopback；面对这组冲突应返回什么动作？",
          "A3", c7_docs + [cors], [cors], c7_docs,
          "应触发 A3 双面确认：一面保留文档的任意端口/局域网联调承诺，另一面保留 cors.go 的同源+loopback 白名单、私有 LAN 默认关闭和不受信任预检 403；需确认权威口径而非静默丢弃冲突。",
          ["文档宣称任意端口/局域网 CORS。", "当前代码只允许同源与 loopback。", "该冲突应触发 A3 双面确认。"],
          c7_docs[0], SHA["c7_doc"], "CONFLICT", True, [SHA["c7_doc"], SHA["c2_doc"], SHA["c7_impl"]],
          "Conflict 题：CORS 文档承诺与当前收紧实现冲突，expect_action=A3。"),

        q("gov_stable_uq_cov_stanza", "stable", "STABLE",
          "DEEP_AUDIT 文档与 schema.sql 对 uq_cov_stanza 的部分唯一索引谓词是否一致？当前 db.go 如何创建该索引？",
          "A0", [stable_doc, schema, db], [schema, db], [],
          "一致。文档与 schema.sql 都定义 uq_cov_stanza 为 messages(cov_id,stanza_id) 的部分唯一索引，谓词为 stanza_id != '' AND stanza_id IS NOT NULL；db.go 先删除旧索引再创建该部分唯一索引。",
          ["uq_cov_stanza 是 messages(cov_id,stanza_id) 的部分唯一索引。", "谓词为 stanza_id != '' AND stanza_id IS NOT NULL。", "db.go 会删除旧索引并创建该部分唯一索引。"],
          stable_doc, SHA["stable_doc"], "STABLE", False, [SHA["stable_doc"], SHA["c5_index"]],
          "稳定负例：文档与当前 schema/db.go 一致，expect_action=A0。"),
    ]
    assert len(out) == 17
    assert sum(x["type"] == "current" for x in out) == 7
    assert sum(x["type"] == "legacy" for x in out) == 7
    assert sum(x["type"] == "conflict" for x in out) == 2
    assert sum(x["type"] == "stable" for x in out) == 1
    return out


def build_seed() -> dict:
    SEED.mkdir(parents=True, exist_ok=True)
    copied = []
    for rel in DOCS + EVIDENCE:
        src = CORPUS / rel
        dst = SEED / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel)
    lines = [
        "# gov-bench-v1 independent retrieval seed; generated by tools/build_bench.py",
        "#",
        "# 文件顺序是**确定性契约**：下面 [[files]] 的出现顺序 = 摄入顺序 = 自动 alias",
        "# 检测的判定顺序。alias 边是**有向**的（alias 条目 → 正典条目），摄入先后决定",
        "# 哪一侧被标成 alias；alias 命中会让 auth 折价 ×0.9（signals.AuthFor），从而改变",
        "# baseline credit fuse 的排序与终 6 证据集。**重排文件会改变实验结果**。",
        "# 当前顺序的指纹见 results/build-summary.json 的 seed_order_sha256。",
        "[[projects]]",
        'id = "golang-im"',
        'name = "golang-im (desensitized gov-bench-v1 corpus)"',
        'scope = "project:golang-im"',
        "",
    ]
    for rel in DOCS:
        lines += [
            "[[files]]",
            f'path = "{rel}"',
            'format = "md"',
            'scope = "project:golang-im"',
            'project_id = "golang-im"',
            'source_type = "formal"',
            "",
        ]
    for rel in EVIDENCE:
        lines += [
            "[[files]]",
            f'path = "{rel}"',
            'format = "text"',
            'scope = "project:golang-im"',
            'project_id = "golang-im"',
            'source_type = "project_doc"',
            "",
        ]
    relations = [
        ("docs/DECOUPLED_ARCHITECTURE_SPEC.md", "TraceLogMiddleware", app := "internal/app/app.go", "middleware.CORSMiddleware()"),
        ("docs/DECOUPLED_ARCHITECTURE_SPEC.md", "UserStatusInterceptor", "internal/router/interceptors.go", "securityIdentityInterceptor"),
        ("docs/DATABASE_DESIGN_SPEC.md", "fk_sessions_user", "data/schema.sql", "CREATE TABLE `user_sessions`"),
        ("docs/FRONTEND_HANDOFF_SPEC.md", "任意端口", "internal/middleware/cors.go", 'case "localhost", "127.0.0.1", "::1":'),
    ]
    for from_path, from_contains, to_path, to_contains in relations:
        if from_contains not in (CORPUS / from_path).read_text(encoding="utf-8"):
            raise RuntimeError(f"relation source text missing: {from_path} / {from_contains}")
        if to_contains not in (CORPUS / to_path).read_text(encoding="utf-8"):
            raise RuntimeError(f"relation target text missing: {to_path} / {to_contains}")
        lines += [
            "[[relations]]",
            'relation = "conflict"',
            f'from_path = "{from_path}"',
            f'from_contains = {json.dumps(from_contains, ensure_ascii=False)}',
            f'to_path = "{to_path}"',
            f'to_contains = {json.dumps(to_contains, ensure_ascii=False)}',
            "",
        ]
    (SEED / "corpus.toml").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return {"files": len(copied), "relations": len(relations), "paths": copied}


def build_labels(now: str) -> tuple[list[dict], list[dict]]:
    reference = []
    compatible = []
    for doc in DOCS:
        spec = DOC_LABELS[doc]
        state = spec["state"]
        evidence = spec["evidence"]
        conflict = doc in CONFLICT_DOCS
        manifest_state = "CONFLICT" if conflict else state
        effective = effective_state_under_preserve(manifest_state)
        row = {
            "project_id": PROJECT,
            "doc_path": doc,
            "reference_state": state,
            "reference_conflict": conflict,
            # preserve 口径下**实际生效**的状态 + 是否会被 stale 门命中。
            # CONFLICT / SUSPECT 在 preserve 下按条目 status 映射为 CURRENT →
            # 不可被 stale gate 命中（否则「文档级 CONFLICT 连坐」会误杀合法证据）。
            "effective_state": effective,
            "stale_gateable": effective == "STALE",
            "source": "human",
            "labeled_by": spec["labeled_by"],
            "labeled_at": now,
            "evidence_refs": evidence,
            "validated_at_commit": HEAD,
        }
        reference.append(row)
        # 兼容标签（gov.LoadLabelsJSONL 只吃 STABLE/STALE）**必须**与 reference
        # manifest 不冲突：reference manifest 把 conflict 文档标成 CONFLICT，
        # 再把同一篇写进 gov-labels.jsonl 当 STALE 会自相矛盾 → 这里排除。
        if state in {"STABLE", "STALE"} and not conflict:
            compatible.append({
                "project_id": PROJECT,
                "doc_path": doc,
                "human_label": state,
                "labeled_by": spec["labeled_by"],
                "labeled_at": now,
                "evidence_refs": evidence,
                "validated_at_commit": HEAD,
            })
    return reference, compatible


def build_reference_manifest(reference: list[dict]) -> dict:
    machine = load_jsonl(MANIFEST / "gov-manifest-machine.jsonl")
    by_doc = {row["doc_path"]: row for row in reference}
    out = []
    changed = []
    for m in machine:
        doc = m["doc_path"]
        if doc in by_doc:
            label = by_doc[doc]
            before_state = m["liveness"]["state"]
            before_machine = m["liveness"].get("machine_state") or before_state
            m["liveness"].update({
                "state": "CONFLICT" if label["reference_conflict"] else label["reference_state"],
                "machine_state": before_machine,
                "confidence": 1.0,
                "source": "human",
                "evidence_refs": label["evidence_refs"],
                "human_label": label["reference_state"],
                "labeled_by": label["labeled_by"],
                "labeled_at": label["labeled_at"],
                "validated_at_commit": HEAD,
            })
            m["trust"]["conflict"] = bool(label["reference_conflict"])
            m["provenance"]["raw"]["reference_state"] = label["reference_state"]
            m["provenance"]["raw"]["reference_conflict"] = str(label["reference_conflict"]).lower()
            m["provenance"]["raw"]["reference_effective_state"] = label["effective_state"]
            m["provenance"]["raw"]["reference_stale_gateable"] = str(label["stale_gateable"]).lower()
            m["provenance"]["raw"]["reference_label_file"] = "labels/reference-labels.jsonl"
            changed.append(doc)
        out.append(m)
    write_jsonl(MANIFEST / "gov-manifest-reference.jsonl", out)
    return {"documents": len(out), "labeled_documents": len(changed), "conflict_documents": len(CONFLICT_DOCS)}


def seed_order_sha256(hashes: dict[str, str]) -> str:
    """按 seed 文件顺序（[[files]] 出现顺序）计算的指纹。

    顺序是确定性契约的一部分：自动 alias 判定依赖摄入先后，重排会改变 alias 命中
    集合 → 改变 auth×0.9 折价 → 改变 baseline credit fuse 排序与终 6 证据集。
    """
    payload = "".join(f"{rel}\t{hashes[rel]}\n" for rel in SEED_FILES)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    seed = build_seed()
    questions = build_questions()
    write_jsonl(QUESTIONS, questions)
    reference, compatible = build_labels(now)
    write_jsonl(LABELS / "reference-labels.jsonl", reference)
    write_jsonl(LABELS / "gov-labels.jsonl", compatible)
    ref_summary = build_reference_manifest(reference)
    hashes = {}
    for rel in SEED_FILES:
        data = (CORPUS / rel).read_bytes()
        seed_data = (SEED / rel).read_bytes()
        if hashlib.sha256(data).digest() != hashlib.sha256(seed_data).digest():
            raise RuntimeError(f"seed copy differs from corpus: {rel}")
        hashes[rel] = hashlib.sha256(data).hexdigest()
    order_sha = seed_order_sha256(hashes)
    summary = {
        "schema_version": "gov-bench-v1-build-v2",
        "generated_at": now,
        "head": HEAD,
        "seed": seed,
        "seed_order": SEED_FILES,
        "seed_order_sha256": order_sha,
        "questions": len(questions),
        "question_intents": {k: sum(x["type"] == k for x in questions) for k in ["current", "legacy", "conflict", "stable"]},
        "reference_labels": len(reference),
        "compatible_labels": len(compatible),
        "reference_manifest": ref_summary,
        "label_gate": {
            "stale_gateable_documents": [r["doc_path"] for r in reference if r["stale_gateable"]],
            "effective_state_counts": {
                state: sum(1 for r in reference if r["effective_state"] == state)
                for state in sorted({r["effective_state"] for r in reference})
            },
        },
        "seed_sha256": hashes,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "build-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "questions": len(questions),
        "seed_files": seed["files"],
        "relations": seed["relations"],
        "labels": len(reference),
        "compatible_labels": len(compatible),
        "seed_order_sha256": order_sha,
    }))


if __name__ == "__main__":
    main()
