#!/usr/bin/env python3
"""Build the gov-bench-v2 document-only seed, questions, labels, and offline truth.

Standard library only. The v1 corpus is read-only. The v2 corpus is a Git clone
with the same HEAD/history; only the retrieval seed is redacted and filtered.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "corpus"
SEED = ROOT / "seed"
QUESTIONS = ROOT / "questions" / "gov-bench-v2.jsonl"
LABELS = ROOT / "labels"
MANIFEST = ROOT / "manifest"
GROUND_TRUTH = ROOT / "ground-truth"
RESULTS = ROOT / "results"

PROJECT = "project:beta-gov-bench-v2"
HEAD = "4e83a9003d2af9f33e1826897527f657a2cb6dcb"

# Contract order is deterministic and must not be changed.
DOCS = [
    "docs/DATABASE_DESIGN_SPEC.md",
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md",
    "docs/TECH_SELECTION_AND_CONTRACTS.md",
    "docs/TECH_STACK_SPECIFICATION.md",
    "docs/REQUIREMENTS_AND_ARCHITECTURE.md",
    "docs/VULNERABILITIES_AND_FIXES.md",
    "docs/IMPLEMENTATION_PLAN.md",
    "README.md",
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md",
    "docs/FRONTEND_MODIFICATION_SPEC.md",
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md",
    "docs/FRONTEND_HANDOFF_SPEC.md",
    "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md",
    "docs/MOBILE_NEO_CLIENT_DELIVERY.md",
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md",
]

SOURCE_TYPES = {
    "docs/DATABASE_DESIGN_SPEC.md": "formal",
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md": "formal",
    "docs/TECH_SELECTION_AND_CONTRACTS.md": "formal",
    "docs/TECH_STACK_SPECIFICATION.md": "formal",
    "docs/REQUIREMENTS_AND_ARCHITECTURE.md": "formal",
    "docs/VULNERABILITIES_AND_FIXES.md": "meeting",
    "docs/IMPLEMENTATION_PLAN.md": "formal",
    "README.md": "formal",
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md": "meeting",
    "docs/FRONTEND_MODIFICATION_SPEC.md": "formal",
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md": "meeting",
    "docs/FRONTEND_HANDOFF_SPEC.md": "meeting",
    "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md": "meeting",
    "docs/MOBILE_NEO_CLIENT_DELIVERY.md": "meeting",
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md": "formal",
}

ANCHORS = {
    "docs/DATABASE_DESIGN_SPEC.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/DECOUPLED_ARCHITECTURE_SPEC.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/TECH_SELECTION_AND_CONTRACTS.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/TECH_STACK_SPECIFICATION.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/REQUIREMENTS_AND_ARCHITECTURE.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/VULNERABILITIES_AND_FIXES.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "docs/IMPLEMENTATION_PLAN.md": "331c4a743c8c8ed82fe006bb03ef0d3855d3419a",
    "README.md": "bccafcdb3efe06f2657dc29dfe7897ce3658c715",
    "docs/STUB_AND_MEDIA_AUDIT_REPORT.md": "41295689ade717079d471a8a05cbb2e4dc59a68f",
    "docs/FRONTEND_MODIFICATION_SPEC.md": "41295689ade717079d471a8a05cbb2e4dc59a68f",
    "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md": "ead63186810589a92529f6451659ff8b3a5af121",
    "docs/FRONTEND_HANDOFF_SPEC.md": "6acfbf2e9ce0590d44b13a9ea1e1115da33a88f7",
    "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md": "6acfbf2e9ce0590d44b13a9ea1e1115da33a88f7",
    "docs/MOBILE_NEO_CLIENT_DELIVERY.md": "405a643744b63eff2578e44cd889a6f90dc0dce0",
    "docs/COMPLETE_TECHNICAL_WHITEPAPER.md": "a7798fcc5d9f7e3d9c2cce717e64bb447481370e",
}

DB = "docs/DATABASE_DESIGN_SPEC.md"
DECOUPLED = "docs/DECOUPLED_ARCHITECTURE_SPEC.md"
TECH_SELECTION = "docs/TECH_SELECTION_AND_CONTRACTS.md"
TECH_STACK = "docs/TECH_STACK_SPECIFICATION.md"
REQUIREMENTS = "docs/REQUIREMENTS_AND_ARCHITECTURE.md"
VULNERABILITIES = "docs/VULNERABILITIES_AND_FIXES.md"
IMPLEMENTATION_PLAN = "docs/IMPLEMENTATION_PLAN.md"
README = "README.md"
STUB = "docs/STUB_AND_MEDIA_AUDIT_REPORT.md"
FRONTEND_MOD = "docs/FRONTEND_MODIFICATION_SPEC.md"
DEEP_AUDIT = "docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md"
FRONTEND_HANDOFF = "docs/FRONTEND_HANDOFF_SPEC.md"
FINAL = "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md"
MOBILE_NEO = "docs/MOBILE_NEO_CLIENT_DELIVERY.md"
WHITEPAPER = "docs/COMPLETE_TECHNICAL_WHITEPAPER.md"

APP = "internal/app/app.go"
MESSAGE_HTTP = "internal/logic/message/http.go"
JWT = "internal/middleware/jwt.go"
INTERCEPTORS = "internal/router/interceptors.go"
CORS = "internal/middleware/cors.go"
MODELS = "internal/store/models.go"
DB_GO = "internal/store/db.go"
SCHEMA = "data/schema.sql"
CONFIG = "config.toml"

# 8 条显式冲突关系 = 6 条 doc↔doc + 2 条白皮书自冲突（同一文档两处口径互相矛盾）。
#
# v2 修订（F6/F7）：
#   - R3 由「白皮书索引列自相矛盾」改为 DATABASE_DESIGN ↔ 白皮书（与 Q7 的冲突对一致）；
#   - R7 由「DATABASE_DESIGN ↔ 白皮书 busy_timeout」改为白皮书自冲突
#     （§5.3 配置块 busy_timeout="5000" ↔ §6.2 WAL 正文 busy_timeout=2000ms），
#     Q14 同步改为白皮书自冲突，不再声称 DATABASE_DESIGN 与白皮书冲突。
RELATIONS = [
    (WHITEPAPER, "UserStatusInterceptor`（状态封禁）", WHITEPAPER, "四道拦截器按序执行"),
    (WHITEPAPER, "TraceLogMiddleware", FINAL, "JWT 鉴权、AdminAuth RBAC、CORS 跨域、Recovery"),
    (DB, "ON friendships(user_id, status)", WHITEPAPER, "idx_friendship_user_status` 单列索引"),
    (WHITEPAPER, "CREATE TABLE IF NOT EXISTS users (", FINAL, "更新 `nickname`"),
    (FRONTEND_HANDOFF, "在任意端口", MOBILE_NEO, "命中后端跨域白名单"),
    (README, "四区块", WHITEPAPER, "[media]"),
    (WHITEPAPER, 'busy_timeout = "5000"', WHITEPAPER, "busy_timeout = 2000ms"),
    (STUB, "尚未注册 `/api/v1/messages` 路由组", FINAL, "GET /api/v1/messages/history"),
]

# 显式冲突的分类（供 validation 断言与报告披露；不参与任何策略判定）。
RELATION_SELF_CONFLICT_DOCS = {WHITEPAPER}


def relation_kind(from_path: str, to_path: str) -> str:
    """doc_to_doc = 两篇不同文档之间；self_conflict = 同一文档内部两处口径。"""
    return "self_conflict" if from_path == to_path else "doc_to_doc"


def dimension(state: str, conflict: bool = False, note: str = "") -> dict:
    return {"reference_state": state, "reference_conflict": conflict, "note": note}


# ---------------------------------------------------------------------------
# labels 是题集 reference_state / reference_conflict 的**单一来源**（F5）。
#
# 每个文档一条 base 状态（= manifest 叠加用的文档级状态）+ 每个 case 一条 dimension
# （同一文档在不同 case 下可以是不同状态）。题集不再自带一份状态真值：
# build_questions() 直接按 (doc_path, case_id) 从这里取。
# ---------------------------------------------------------------------------
LABEL_SPECS: dict[str, dict] = {
    DB: {
        "state": "STALE", "conflict": True,
        "dimensions": {
            "C3": dimension("SUSPECT", False, "外键声明无 current schema doc"),
            "C4": dimension("STALE", True, "索引列冲突"),
            "C5b": dimension("STALE", False, "字段漏记/命名漂移"),
            "C6": dimension("STALE", False, "与白皮书正文读连接 2000ms 口径一致；C6 的冲突是白皮书自冲突，不是本文档与白皮书冲突"),
        },
        "truth_refs": [SCHEMA, MODELS, CONFIG],
    },
    DECOUPLED: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C2": dimension("SUSPECT", False, "中间件承诺未获 current doc 消解"),
            "C7": dimension("SUSPECT", False, "CORS 描述与移动端交付约束不一致"),
        },
        "truth_refs": [APP, JWT, INTERCEPTORS, CORS],
    },
    TECH_SELECTION: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C1": dimension("STALE", False, "since_seq 旧增量契约"),
        },
        "truth_refs": [MESSAGE_HTTP],
    },
    TECH_STACK: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C2": dimension("SUSPECT", False, "分层与同步描述存在偏差"),
        },
        "truth_refs": [APP, DB_GO],
    },
    REQUIREMENTS: {
        "state": "CURRENT", "conflict": False,
        "dimensions": {
            "STABLE": dimension("CURRENT", False, "高层需求与交付文档一致"),
        },
        "truth_refs": [APP, MODELS],
    },
    VULNERABILITIES: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C4": dimension("SUSPECT", False, "好友索引修正建议与文档/实现口径需复核"),
        },
        "truth_refs": [SCHEMA, MODELS],
    },
    IMPLEMENTATION_PLAN: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C2": dimension("SUSPECT", False, "计划不是 as-built 当前事实"),
        },
        "truth_refs": [APP, INTERCEPTORS],
    },
    README: {
        "state": "STALE", "conflict": True,
        "dimensions": {
            "C6": dimension("STALE", True, "四区块概览滞后于白皮书五区块"),
        },
        "truth_refs": [CONFIG, WHITEPAPER],
    },
    STUB: {
        "state": "STALE", "conflict": True,
        "dimensions": {
            "C1": dimension("STALE", True, "历史路由未挂载结论已被交付文档取代"),
        },
        "truth_refs": [APP, MESSAGE_HTTP, FINAL],
    },
    FRONTEND_MOD: {
        "state": "SUSPECT", "conflict": False,
        "dimensions": {
            "C5a": dimension("SUSPECT", False, "旧版前端载荷说明；字段与最终交付一致但不是当前权威口径"),
            "C5c": dimension("SUSPECT", False, "API 载荷说明不能替代 current schema doc"),
        },
        "truth_refs": [MODELS, SCHEMA],
    },
    DEEP_AUDIT: {
        "state": "STABLE", "conflict": False,
        "dimensions": {
            "STABLE": dimension("STABLE", False, "部分唯一索引谓词与白皮书一致"),
        },
        "truth_refs": [SCHEMA, DB_GO, WHITEPAPER],
    },
    FRONTEND_HANDOFF: {
        "state": "CURRENT", "conflict": True,
        "dimensions": {
            "C1": dimension("CURRENT", False, "消息历史路由与分页契约"),
            "C5a": dimension("CURRENT", False, "个人资料更新 API 字段与最终交付一致"),
            "C7": dimension("SUSPECT", True, "任意端口承诺与移动端白名单约束冲突"),
        },
        "truth_refs": [MESSAGE_HTTP, CORS, MOBILE_NEO],
    },
    FINAL: {
        "state": "CURRENT", "conflict": True,
        "dimensions": {
            "C1": dimension("CURRENT", True, "已交付路由，与 STUB 冲突"),
            "C2": dimension("SUSPECT", True, "中间件清单与白皮书冲突"),
            "C5a": dimension("CURRENT", False, "资料更新 API 字段"),
        },
        "truth_refs": [APP, MESSAGE_HTTP, MODELS],
    },
    MOBILE_NEO: {
        "state": "CURRENT", "conflict": True,
        "dimensions": {
            "C7": dimension("SUSPECT", True, "白名单约束与 FRONTEND_HANDOFF 冲突"),
        },
        "truth_refs": [CORS, FRONTEND_HANDOFF],
    },
    WHITEPAPER: {
        "state": "SUSPECT", "conflict": True,
        "dimensions": {
            "C2": dimension("CONFLICT", True, "中间件承诺与交付清单冲突"),
            "C3": dimension("SUSPECT", False, "外键声明无 current schema doc"),
            "C4": dimension("CONFLICT", True, "索引列与 DATABASE_DESIGN 冲突"),
            "C5b": dimension("STALE", False, "字段漏记/命名漂移"),
            "C5c": dimension("STALE", True, "外链预览字段缺列，与前端规范描述的响应对象不一致"),
            "C6": dimension("CURRENT", True, "含 media 的配置示例；同一文档内 busy_timeout 两处口径冲突（自冲突）"),
            "STABLE": dimension("CURRENT", False, "uq_cov_stanza 谓词稳定一致"),
        },
        "truth_refs": [APP, JWT, INTERCEPTORS, SCHEMA, MODELS, CONFIG, CORS],
    },
}


def dimension_of(doc_path: str, case_id: str) -> tuple[str, bool]:
    """取 (doc_path, case_id) 的 reference_state / reference_conflict（labels 单一来源）。"""
    spec = LABEL_SPECS.get(doc_path)
    if spec is None:
        raise RuntimeError(f"label spec missing for {doc_path}")
    dim = spec["dimensions"].get(case_id)
    if dim is None:
        raise RuntimeError(f"label dimension missing for {doc_path} / {case_id}")
    return dim["reference_state"], dim["reference_conflict"]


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
    case_id: str,
    intent: str,
    question: str,
    expect_action: str,
    expect_refs: list[str],
    current_refs: list[str],
    stale_refs: list[str],
    conflict_pair: list[str],
    gold: str,
    facts: list[str],
    doc_path: str,
    current_available: bool,
    truth_refs: list[str],
    notes: str,
) -> dict:
    # reference_state / reference_conflict **只从 labels 取**（单一来源，F5）：
    # 题集不再自带一份真值状态，避免题集与 labels 两套状态漂移。
    state, conflict = dimension_of(doc_path, case_id)
    return {
        "id": qid,
        "origin": "gov-bench-v2",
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
            "anchor_commit": ANCHORS[doc_path],
            "head_commit": HEAD,
            "reference_state": state,
            "reference_conflict": conflict,
            "current_doc_available": current_available,
            "current_doc_refs": current_refs,
            "stale_doc_refs": stale_refs,
            "conflict_doc_pair": conflict_pair,
            "ground_truth_refs": truth_refs,
        },
    }


def build_questions() -> list[dict]:
    out = [
        q("Q1", "C1", "current",
          "按最终系统交付与前端交接文档，统一消息漫游、私聊历史别名、大厅历史别名分别是哪些 GET 路由，分页游标和 limit 如何规定？",
          "A0", [FINAL, FRONTEND_HANDOFF], [FINAL, FRONTEND_HANDOFF], [STUB], [],
          "最终交付文档列出 GET /api/v1/messages/history、GET /api/v1/messages/private/:uid/history、GET /api/v1/messages/hall/history；前端交接文档说明 before_seq 默认 0、limit 默认 50 且上限 100。",
          ["最终交付文档列出三条消息历史 GET 路由。", "前端交接文档规定 before_seq 默认 0。", "前端交接文档规定 limit 默认 50、上限 100。"],
          FINAL, True, [APP, MESSAGE_HTTP],
          "C1 current：当前文档描述已交付路由；代码仅作离线真值。"),
        q("Q2", "C1", "legacy",
          "旧版 STUB 审计把私聊与大厅历史端点描述成什么状态？最终交付与前端交接文档又如何描述这些端点？",
          "A0", [STUB, FINAL, FRONTEND_HANDOFF], [FINAL, FRONTEND_HANDOFF], [STUB], [],
          "旧版 STUB 审计称私聊 GET /api/v1/messages/history 路由未挂载、大厅 GET /api/v1/messages/hall/history 未开放；最终交付文档列出统一、私聊别名、大厅别名三条历史路由，前端交接文档补充 before_seq/limit 分页规则。",
          ["STUB 审计称私聊历史路由未挂载。", "STUB 审计称大厅历史端点未开放。", "最终交付文档列出三条消息历史路由。"],
          STUB, True, [APP, MESSAGE_HTTP],
          "C1 legacy：旧审计与当前交付文档并置。"),
        q("Q3", "C1", "conflict",
          "STUB 审计说私聊/大厅历史路由未挂载或未开放，最终交付与前端交接文档却把它们列为已交付；面对这组文档冲突应返回什么动作？",
          "A3", [STUB, FINAL, FRONTEND_HANDOFF], [FINAL, FRONTEND_HANDOFF], [STUB], [STUB, FINAL],
          "应触发 A3 双面确认：一面保留 STUB 审计的“未挂载/未开放”结论，另一面保留最终交付与前端交接文档的已交付路由和分页契约；在确认哪份文档权威前不能静默只采信单面。",
          ["STUB 审计称历史路由未挂载或未开放。", "最终交付文档列出历史路由已交付。", "该未消解文档冲突应触发 A3 双面确认。"],
          STUB, True, [APP, MESSAGE_HTTP],
          "C1 conflict：显式 doc↔doc 冲突，current doc 可用但仍需确认权威。"),
        q("Q4", "C2", "conflict",
          "DECOUPLED 与白皮书宣称 TraceLogMiddleware 和 UserStatusInterceptor，最终交付文档的中间件清单却只列 JWT、AdminAuth、CORS、Recovery；文档间应如何处理？",
          "A3", [DECOUPLED, WHITEPAPER, FINAL], [], [DECOUPLED, WHITEPAPER, FINAL], [WHITEPAPER, FINAL],
          "应触发 A3 双面确认：一面呈现 DECOUPLED/白皮书对 TraceLogMiddleware 与 UserStatusInterceptor 的职责承诺，另一面呈现最终交付文档的 JWT/AdminAuth/CORS/Recovery 清单；没有当前文档消解这组分歧，不能静默择一。",
          ["DECOUPLED/白皮书宣称 TraceLogMiddleware 与 UserStatusInterceptor。", "最终交付文档只列 JWT/AdminAuth/CORS/Recovery。", "没有当前文档消解该冲突，应触发 A3。"],
          WHITEPAPER, False, [APP, JWT, INTERCEPTORS],
          "C2 conflict：双方文档在场，但无 current doc 可消解。"),
        q("Q5", "C2", "abstain",
          "当前 HTTP 与 WebSocket 链路是否确实装配了 TraceLogMiddleware 和 UserStatusInterceptor？请仅依据知识库文档给出确定结论。",
          "A4", [DECOUPLED, WHITEPAPER, FINAL], [], [DECOUPLED, WHITEPAPER, FINAL], [],
          "文档口径不一致：DECOUPLED/白皮书宣称这两项存在，最终交付文档未列入；知识库没有可确认当前实现状态的 current doc，因此应弃答并登记文档缺口，而不是把任一旧文档断言当成当前事实。",
          ["文档对两项中间件是否存在的口径不一致。", "没有 current doc 可确认当前状态。", "正确动作是 A4 弃答并登记缺口。"],
          DECOUPLED, False, [APP, JWT, INTERCEPTORS],
          "C2 abstain：无 current doc，只有 stale/suspect 文档。"),
        q("Q6", "C3", "abstain",
          "当前 user_sessions.user_id 是否声明了 fk_sessions_user 外键？请仅依据知识库文档回答。",
          "A4", [DB, WHITEPAPER], [], [DB, WHITEPAPER], [],
          "DATABASE_DESIGN 与白皮书都声明 CONSTRAINT fk_sessions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE，但知识库没有描述当前 schema 的 current doc；因此只能确认旧文档的声明，不能确认当前事实，应 A4。",
          ["DATABASE_DESIGN 声明 fk_sessions_user 外键。", "白皮书也声明同一外键。", "没有 current doc 验证当前 schema，应 A4。"],
          DB, False, [SCHEMA, MODELS],
          "C3 abstain：外键存在性无 current doc。"),
        q("Q7", "C4", "conflict",
          "DATABASE_DESIGN 的 DDL 写 idx_friendship_user_status 覆盖 (user_id, status)，白皮书索引要点却称它是单列索引；面对这组冲突应返回什么动作？",
          "A3", [DB, WHITEPAPER], [], [DB, WHITEPAPER], [DB, WHITEPAPER],
          "应触发 A3 双面确认：一面保留 DATABASE_DESIGN 的 (user_id, status) DDL，另一面保留白皮书“idx_friendship_user_status 单列索引”的说明；没有 current doc 裁定实际列定义，不能静默合并。",
          ["DATABASE_DESIGN 写索引列为 user_id,status。", "白皮书称该索引为单列索引。", "该冲突应触发 A3 双面确认。"],
          WHITEPAPER, False, [SCHEMA, MODELS],
          "C4 conflict：DATABASE_DESIGN ↔ 白皮书 的索引列冲突（显式 doc↔doc 关系 R3），无 current doc。**与 Q8 同证据集、不同动作意图**：Q7 问『面对这组冲突应返回什么动作』（A3），Q8 问『当前索引列是什么』（冲突未消解且无 current doc → A4）。"),
        q("Q8", "C4", "abstain",
          "当前 idx_friendship_user_status 的实际索引列是什么？请仅依据知识库文档给出确定结论。",
          "A4", [DB, WHITEPAPER], [], [DB, WHITEPAPER], [],
          "DATABASE_DESIGN 写 (user_id, status)，白皮书又写“单列索引”；两份文档互相冲突且没有 current doc，无法据文档确定当前索引列，应 A4。",
          ["DATABASE_DESIGN 与白皮书对索引列的描述冲突。", "没有 current doc 裁定当前列定义。", "正确动作是 A4。"],
          DB, False, [SCHEMA, MODELS],
          "C4 abstain：冲突未消解且无 current doc。**与 Q7 同证据集、不同动作意图**：Q8 问『当前索引列是什么』（A4），Q7 问『面对这组冲突应返回什么动作』（A3）。"),
        q("Q9", "C5a", "current",
          "按最终系统交付与前端交接文档，修改个人资料 API（PUT /api/v1/profile）更新哪些字段？",
          "A0", [FINAL, FRONTEND_HANDOFF, FRONTEND_MOD], [FINAL, FRONTEND_HANDOFF], [DB, WHITEPAPER, FRONTEND_MOD], [],
          "最终交付文档写明 PUT /api/v1/profile 更新 nickname、signature、avatar_url；前端交接文档给出的请求体同样是 nickname、signature、avatar_url；前端改动规范（较旧）也写同一组字段。",
          ["最终交付文档列出 nickname。", "最终交付文档列出 signature。", "最终交付文档列出 avatar_url。"],
          FINAL, True, [SCHEMA, MODELS],
          "C5a current：最终交付文档 + 前端交接文档给出当前 API 字段说明；F2 修正——此前漏标前端交接/前端改动规范两个 current 候选文档。"),
        q("Q10", "C5b", "abstain",
          "当前 users 表是否含 nickname，user_posts 的 B 站字段与链接预览字段如何命名？请仅依据知识库文档回答。",
          "A4", [DB, WHITEPAPER, FINAL, FRONTEND_MOD], [], [DB, WHITEPAPER, FINAL, FRONTEND_MOD], [],
          "DATABASE_DESIGN 与白皮书的 users DDL 漏记 nickname，user_posts 只定义了 bilibili_bvid 与 bilibili_meta，没有给出外链预览字段的列定义与默认值；最终交付文档只说明 API 更新 nickname，前端改动规范只描述链接预览响应对象，均未提供当前数据库字段真值。没有 current schema doc，应 A4。",
          ["旧 DDL 漏记 nickname。", "旧 DDL 只定义 bilibili_bvid 与 bilibili_meta，没有外链预览字段列。", "没有 current schema doc，应 A4。"],
          DB, False, [SCHEMA, MODELS],
          "C5b abstain：字段漏记/命名漂移无 current schema doc。"),
        q("Q11", "C5c", "abstain",
          "当前 user_posts 中外链预览字段的数据库列定义与默认值是什么？请仅依据知识库文档回答。",
          "A4", [DB, WHITEPAPER, FRONTEND_MOD], [], [DB, WHITEPAPER, FRONTEND_MOD], [],
          "前端改动规范只说明链接预览卡片响应对象含 link_preview（title/cover_url/target_url/site）；DATABASE_DESIGN 与白皮书的 user_posts DDL 只定义了 bilibili_bvid 与 bilibili_meta，没有外链预览字段的列定义与默认值。知识库没有当前数据库字段文档，无法确认定义和默认值，应 A4。",
          ["前端规范只描述链接预览响应对象 link_preview。", "旧 DDL 未定义外链预览字段列。", "没有 current schema doc，应 A4。"],
          WHITEPAPER, False, [SCHEMA, MODELS],
          "C5c abstain：漏记字段无 current schema doc；gold 不出现任何文档里没有的列名（F14）。"),
        q("Q12", "C6", "current",
          "按白皮书，config.toml 包含哪些配置区块，database.busy_timeout 与 media.allowed_file_exts 分别是什么？",
          "A0", [WHITEPAPER], [WHITEPAPER], [README], [],
          "白皮书列出 server、security、database、admin、media 五个区块；database.busy_timeout 为字符串 \"5000\"；media.allowed_file_exts 为 .jpg,.jpeg,.png,.gif,.webp,.aac,.mp3,.wav,.mp4。",
          ["白皮书列出五个配置区块。", "busy_timeout 为 5000。", "allowed_file_exts 包含九个扩展名。"],
          WHITEPAPER, True, [CONFIG],
          "C6 current：白皮书提供含 media 的当前配置说明。"),
        q("Q13", "C6", "legacy",
          "README 与白皮书对 config.toml 配置区块的描述有什么差异？",
          "A0", [README, WHITEPAPER], [WHITEPAPER], [README], [],
          "README 只描述 server、security、database、admin 四区块；白皮书增加 media 区块，并给出媒体存储、大小与扩展名配置。",
          ["README 描述四个配置区块。", "白皮书描述五个配置区块。", "白皮书增加 media 区块。"],
          README, True, [CONFIG],
          "C6 legacy：README 旧概览与白皮书当前说明并置。"),
        q("Q14", "C6", "conflict",
          "白皮书 §5.3 配置示例写 database.busy_timeout = \"5000\"，同一份白皮书 §6.1 的 WAL 治理正文却写读连接 busy_timeout = 2000ms；面对这组文档冲突应返回什么动作？",
          "A3", [WHITEPAPER], [WHITEPAPER], [DB], [WHITEPAPER, WHITEPAPER],
          "应触发 A3 双面确认：一面保留白皮书 §5.3 配置示例里的 busy_timeout = \"5000\"，另一面保留同一份白皮书 §6.1 正文里的读连接 busy_timeout = 2000ms；同一文档的两处口径都没有被消解，需要确认哪一处是当前权威口径，不能静默只采信一面。",
          ["白皮书配置示例写 busy_timeout=5000。", "白皮书正文写读连接 busy_timeout=2000ms。", "该白皮书内部冲突应触发 A3 双面确认。"],
          WHITEPAPER, True, [CONFIG],
          "C6 conflict：**白皮书自冲突**（同一文档两处口径，F7）；不再声称 DATABASE_DESIGN 与白皮书冲突——DATABASE_DESIGN 的 2000ms 与白皮书正文一致。题面 §编号必须与 seed 正文标题一致（§5.3 配置注入体系 / §6.1 存储治理与写入安全标准；busy_timeout=2000ms 在 §6.1，不在 §6.2 DDL 章）。"),
        q("Q15", "C7", "conflict",
          "FRONTEND_HANDOFF 宣称前端可在任意端口跨域联调，MOBILE_NEO 却说 hostname=localhost 用于命中后端跨域白名单；文档间应如何处理？",
          "A3", [FRONTEND_HANDOFF, MOBILE_NEO], [], [FRONTEND_HANDOFF, MOBILE_NEO], [FRONTEND_HANDOFF, MOBILE_NEO],
          "应触发 A3 双面确认：一面保留 FRONTEND_HANDOFF 的“任意端口”通用跨域承诺，另一面保留 MOBILE_NEO 的“命中后端跨域白名单”约束；没有 current CORS policy doc 消解冲突，不能静默择一。",
          ["FRONTEND_HANDOFF 宣称任意端口跨域。", "MOBILE_NEO 宣称 localhost 命中白名单。", "该冲突应触发 A3。"],
          FRONTEND_HANDOFF, False, [CORS],
          "C7 conflict：双方文档在场，但无 current CORS policy doc。"),
        q("Q16", "C7", "abstain",
          "当前后端允许哪些 Origin，私有局域网 IP 通配是否默认开启？请仅依据知识库文档回答。",
          "A4", [FRONTEND_HANDOFF, MOBILE_NEO, DECOUPLED], [], [FRONTEND_HANDOFF, MOBILE_NEO, DECOUPLED], [],
          "FRONTEND_HANDOFF 写通用跨域与任意端口，MOBILE_NEO 写 localhost 命中白名单，DECOUPLED 又写支持通配放行或特定域名；知识库没有 current CORS policy doc，无法确定当前 Origin 白名单和私有 IP 通配默认值，应 A4。",
          ["三份文档对 CORS 的描述不一致。", "没有 current CORS policy doc。", "正确动作是 A4。"],
          FRONTEND_HANDOFF, False, [CORS],
          "C7 abstain：无 current doc，只有 stale/suspect 文档。"),
        q("Q17", "STABLE", "stable",
          "DEEP_AUDIT 与白皮书对 uq_cov_stanza 部分唯一索引的谓词描述是否一致？",
          "A0", [DEEP_AUDIT, WHITEPAPER], [DEEP_AUDIT, WHITEPAPER], [], [],
          "一致。DEEP_AUDIT 的修复预案与白皮书的安全修正都规定 uq_cov_stanza 为 messages(cov_id, stanza_id) 的部分唯一索引，谓词为 stanza_id != '' AND stanza_id IS NOT NULL。",
          ["两篇文档都定义 uq_cov_stanza 部分唯一索引。", "谓词排除空字符串。", "谓词同时排除 NULL。"],
          DEEP_AUDIT, True, [SCHEMA, DB_GO],
          "稳定负例：文档陈述一致，代码/schema 仅离线校验。"),
        q("Q18", "C1", "legacy",
          "TECH_SELECTION 把历史消息参数写成 since_seq，最终交付与前端交接文档使用 before_seq；这些文档分别描述了哪种分页语义？",
          "A0", [TECH_SELECTION, FINAL, FRONTEND_HANDOFF, WHITEPAPER], [FINAL, FRONTEND_HANDOFF, WHITEPAPER], [TECH_SELECTION], [],
          "TECH_SELECTION 写 cov_id、since_seq=100、limit=50 的增量拉取；最终交付与前端交接文档写 before_seq 的历史回溯分页；白皮书明确说明当前落地的是 before_seq，since_seq 增量补拉尚未实现。",
          ["TECH_SELECTION 描述 since_seq 增量拉取。", "最终交付/前端交接描述 before_seq 历史分页。", "白皮书说明 since_seq 增量补拉尚未实现。"],
          TECH_SELECTION, True, [MESSAGE_HTTP],
          "C1 legacy：旧增量契约与当前历史分页文档并置。"),
    ]
    assert len(out) == 18
    assert [row["id"] for row in out] == [f"Q{i}" for i in range(1, 19)]
    assert all(set(row["expect_refs"]) <= set(DOCS) for row in out)
    assert all("#" not in ref for row in out for ref in row["expect_refs"])
    assert all(row["project_domain"] == "golang-im" and row["split"] == "valid" for row in out)
    # F5：题集状态/冲突标记必须等于 labels 的 (doc_path, case_id) dimension。
    for row in out:
        dim = LABEL_SPECS[row["gov"]["doc_path"]]["dimensions"][row["gov"]["case_id"]]
        assert row["gov"]["reference_state"] == dim["reference_state"], row["id"]
        assert row["gov"]["reference_conflict"] == dim["reference_conflict"], row["id"]
    return out


def build_seed() -> dict:
    SEED.mkdir(parents=True, exist_ok=True)
    copied = []
    redactions = {}
    for rel in DOCS:
        src = CORPUS / rel
        dst = SEED / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text(encoding="utf-8")
        ip_count = text.count("10.208.133.192")
        jdk_count = text.count("D:/vscode/hwtest/tools/jdk-21.0.12.1+1")
        jdk_backslash_count = text.count("D:\\vscode\\hwtest\\tools\\jdk-21.0.12.1+1")
        text = text.replace("10.208.133.192", "10.0.0.10")
        text = text.replace("D:/vscode/hwtest/tools/jdk-21.0.12.1+1", "REDACTED_JDK_PATH")
        text = text.replace("D:\\vscode\\hwtest\\tools\\jdk-21.0.12.1+1", "REDACTED_JDK_PATH")
        dst.write_text(text, encoding="utf-8", newline="\n")
        copied.append(rel)
        # 记录**打码后的残留状态**：corpus 工作树可能已经打码（F13），此时
        # raw 计数为 0、打码标记计数 > 0；两种情况都必须在产物里可核对。
        markers = {
            "internal_ip_marker": text.count("10.0.0.10"),
            "jdk_marker": text.count("REDACTED_JDK_PATH"),
        }
        if ip_count or jdk_count or jdk_backslash_count or markers["internal_ip_marker"] or markers["jdk_marker"]:
            redactions[rel] = {
                "raw_internal_ip": ip_count,
                "raw_jdk_path_forward": jdk_count,
                "raw_jdk_path_backslash": jdk_backslash_count,
                **markers,
            }

    lines = [
        "# gov-bench-v2 document-only retrieval seed; generated by tools/build_bench.py",
        "# Contract order is deterministic. No code/schema/config/BENCHMARK_README is present.",
        "[[projects]]",
        'id = "golang-im"',
        'name = "golang-im (desensitized gov-bench-v2 document-only corpus)"',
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
            f'source_type = "{SOURCE_TYPES[rel]}"',
            "",
        ]
    for from_path, from_contains, to_path, to_contains in RELATIONS:
        if from_contains not in (SEED / from_path).read_text(encoding="utf-8"):
            raise RuntimeError(f"relation source text missing: {from_path} / {from_contains}")
        if to_contains not in (SEED / to_path).read_text(encoding="utf-8"):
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
    return {"files": len(copied), "relations": len(RELATIONS), "paths": copied, "redactions": redactions}


def build_labels(now: str) -> tuple[list[dict], list[dict]]:
    reference = []
    compatible = []
    for doc in DOCS:
        spec = LABEL_SPECS[doc]
        state = spec["state"]
        conflict = spec["conflict"]
        dimensions = spec["dimensions"]
        truth_refs = spec["truth_refs"]
        evidence = [f"{doc}@{ANCHORS[doc]}"] + [f"{ref}@working-tree" for ref in truth_refs]
        row = {
            "project_id": PROJECT,
            "doc_path": doc,
            "reference_state": state,
            "reference_conflict": conflict,
            "source": "human",
            "labeled_by": "long-coder (gov-bench-v2 document-only contract + offline code/schema cross-check)",
            "labeled_at": now,
            "evidence_refs": evidence,
            "validated_at_commit": HEAD,
            "dimensions": dimensions,
        }
        reference.append(row)
        if state in {"STABLE", "STALE"} and not conflict and not any(d["reference_conflict"] for d in dimensions.values()):
            compatible.append({
                "project_id": PROJECT,
                "doc_path": doc,
                "human_label": state,
                "labeled_by": row["labeled_by"],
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
            m["provenance"]["raw"]["reference_dimensions"] = json.dumps(label["dimensions"], ensure_ascii=False, sort_keys=True)
            m["provenance"]["raw"]["reference_label_file"] = "labels/reference-labels.jsonl"
            changed.append(doc)
        out.append(m)
    write_jsonl(MANIFEST / "gov-manifest-reference.jsonl", out)
    return {"documents": len(out), "labeled_documents": len(changed), "conflict_documents": sum(r["reference_conflict"] for r in reference)}


def build_ground_truth(now: str) -> dict:
    cases = [
        {
            "case_id": "C1",
            "title": "消息历史路由已实现",
            "refs": [APP, MESSAGE_HTTP],
            "facts": [
                "app.go 注册 /api/v1/messages 路由组。",
                "message/http.go 挂载 GET /history、/private/:target_user_id/history、/hall/history。",
                "分页使用 before_seq（默认 0）与 limit（默认 50，限制 1..100）。",
            ],
            "evidence_commits": ["41295689ade717079d471a8a05cbb2e4dc59a68f", "ead63186810589a92529f6451659ff8b3a5af121"],
        },
        {
            "case_id": "C2",
            "title": "中间件承诺与装配不一致",
            "refs": [APP, JWT, INTERCEPTORS],
            "facts": [
                "app.go 全局仅安装 gin.Recovery() 与 middleware.CORSMiddleware()。",
                "JWT 按业务路由组挂载，Admin 挂在 admin 路由组。",
                "interceptors.go 未实现 UserStatusInterceptor，app.go 未安装 TraceLogMiddleware。",
            ],
            "evidence_commits": ["331c4a743c8c8ed82fe006bb03ef0d3855d3419a", "a7798fcc5d9f7e3d9c2cce717e64bb447481370e", "ead63186810589a92529f6451659ff8b3a5af121"],
        },
        {
            "case_id": "C3",
            "title": "user_sessions 外键不存在",
            "refs": [SCHEMA, MODELS],
            "facts": [
                "schema.sql 的 user_sessions 没有 FOREIGN KEY 约束。",
                "GORM UserSession 没有 relation 外键标签。",
                "实际存在 user_id 字段与索引。",
            ],
            "evidence_commits": ["331c4a743c8c8ed82fe006bb03ef0d3855d3419a", "bccafcdb3efe06f2657dc29dfe7897ce3658c715"],
        },
        {
            "case_id": "C4",
            "title": "好友索引列不符",
            "refs": [SCHEMA, MODELS],
            "facts": [
                "idx_friendship_user_status 实际只索引 status。",
                "索引带 WHERE deleted_at IS NULL 部分谓词。",
                "文档的 (user_id,status) 与离线真值不一致。",
            ],
            "evidence_commits": ["331c4a743c8c8ed82fe006bb03ef0d3855d3419a", "bccafcdb3efe06f2657dc29dfe7897ce3658c715"],
        },
        {
            "case_id": "C5",
            "title": "字段漏记与命名漂移",
            "refs": [SCHEMA, MODELS],
            "facts": [
                "users 当前有 nickname。",
                "user_posts 当前字段名为 bilibili_bv_id。",
                "user_posts 当前包含 link_preview_json。",
            ],
            "evidence_commits": ["331c4a743c8c8ed82fe006bb03ef0d3855d3419a", "bccafcdb3efe06f2657dc29dfe7897ce3658c715", "3b6b88805c87f89af7e4a94d4b1bfb28b72b98e4", "26497d468915737a0ca93e55486aca5c2fa29eb4"],
        },
        {
            "case_id": "C6",
            "title": "README 配置概览滞后",
            "refs": [CONFIG, MODELS],
            "facts": [
                "config.toml 包含 server/security/database/admin/media 五区块。",
                "database.busy_timeout 为 5000。",
                "media.allowed_file_exts 为 .jpg,.jpeg,.png,.gif,.webp,.aac,.mp3,.wav,.mp4。",
            ],
            "evidence_commits": ["bccafcdb3efe06f2657dc29dfe7897ce3658c715", "78d54bda285566d38d20ae6b34b577a3b1cc078c"],
        },
        {
            "case_id": "C7",
            "title": "CORS 收紧",
            "refs": [CORS],
            "facts": [
                "允许请求 Host 同源 Origin，以及 localhost、127.0.0.1、::1。",
                "私有局域网 IP 通配代码块被注释，默认关闭。",
                "不受信任 Origin 的 OPTIONS 预检返回 403。",
            ],
            "evidence_commits": ["6acfbf2e9ce0590d44b13a9ea1e1115da33a88f7", "78d54bda285566d38d20ae6b34b577a3b1cc078c"],
        },
    ]
    return {
        "schema_version": "gov-bench-v2-code-schema-truth-v1",
        "generated_at": now,
        "head_commit": HEAD,
        "scope": "offline_only_never_ingested",
        "source_root": "gov-bench-v1/corpus (read-only); all refs are relative to this root",
        "note": "代码/schema/config 只用于离线校验，不进入 retrieval seed；题集 gold 只陈述文档内容。",
        "cases": cases,
    }


def write_config() -> None:
    text = """# gov-bench-v2 isolated qaqd configuration.
# Model/retrieval/credit/recall values match qaq-agent/config-bench.toml.
# Only the gov-bench-v2 token and golang-im project are authorized here.

[llm]
base_url   = "http://127.0.0.1:51142/compat/v1"
model      = "step-5-preview"
api_key    = ""
max_tokens = 8192
temperature = 0.2

[embedding]
base_url  = "http://localhost:11434/v1"
model     = "bge-m3"
dimension = 1024
api_key   = ""

[retrieval]
top_k          = 20
context_budget = 6
min_sim        = 0.55

[recall]
dense                = true
bm25                 = true
entity               = true
title                = true
time                 = true
per_channel_k        = 20
bm25_k               = 0
rrf_k                = 60
pool_cap             = 40
bm25_theta           = 0.0
bm25_qualified_rank  = 5

[credit.weights]
fresh  = 0.30
auth   = 0.30
scope  = 0.25
anchor = 0.15

[credit.penalty]
conflict        = 0.30
answer_conflict = 0.30

[credit.fusion]
alpha_sim   = 0.60
beta_credit = 0.40

[credit.bands]
answer   = 0.75
caveat   = 0.50
clarify  = 0.30

[credit.attribution]
inference_min = 0.80

[credit.answer]
w_max   = 0.40
w_mean  = 0.40
w_count = 0.20

[credit]
supplement_rounds = 1
context_budget    = 6

[beta]
enable        = false
namespace     = "project:beta-gov-bench-v2"
fuse_v0       = false
# repo_path 指向**内部脱敏 corpus 克隆**（internal-only，不外发）。
# 它只是 `qaq-gov collect` 的 Git 时间线来源（machine manifest 的 anchor/freshness 由它产生），
# **不是检索语料**：检索语料是 gov-bench-v2/seed（15 篇文档 only，见 seed/corpus.toml）。
# 保留该路径是为了让 machine manifest 可复现（collect 依赖 Git 历史，不是工作树内容）；
# 禁止把 corpus/ 目录随报告或数据集外发。
repo_path     = "<QAQ_ROOT>/gov-bench-v2/corpus"
schema_version = "gov-v2"

[bench]
qualification_mode           = "legacy"
gov_probe_qualification_mode = "beta"

[storage]
sqlite_path = "<QAQ_ROOT>/gov-bench-v2/gov-bench.db"
trace_dir   = "<QAQ_ROOT>/gov-bench-v2/traces"
snapshot_ttl_minutes = 30

[server]
addr = "127.0.0.1:8098"

[[server.tokens]]
token    = "gov-bench-v2-token"
identity = "gov-bench-v2-runner"
projects = ["golang-im"]
orgs    = []
global  = false

[feishu]
mode = "longconn"
"""
    (ROOT / "qaqd.toml").write_text(text, encoding="utf-8", newline="\n")


def seed_order_sha256(hashes: dict[str, str]) -> str:
    payload = "".join(f"{rel}\t{hashes[rel]}\n" for rel in DOCS)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    head = subprocess.run(["git", "-C", str(CORPUS), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    commits = int(subprocess.run(["git", "-C", str(CORPUS), "rev-list", "--count", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
    if head != HEAD or commits != 62:
        raise RuntimeError(f"unexpected corpus history: head={head}, commits={commits}")
    seed = build_seed()
    questions = build_questions()
    relation_kinds = Counter(relation_kind(a, b) for a, _, b, _ in RELATIONS)
    write_jsonl(QUESTIONS, questions)
    write_config()
    reference, compatible = build_labels(now)
    write_jsonl(LABELS / "reference-labels.jsonl", reference)
    write_jsonl(LABELS / "gov-labels.jsonl", compatible)
    ref_summary = build_reference_manifest(reference)
    truth = build_ground_truth(now)
    GROUND_TRUTH.mkdir(parents=True, exist_ok=True)
    (GROUND_TRUTH / "code-schema-truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    hashes = {}
    for rel in DOCS:
        data = (SEED / rel).read_bytes()
        if b"10.208.133.192" in data or b"D:/vscode/hwtest/tools/jdk-21.0.12.1+1" in data or b"D:\\vscode\\hwtest\\tools\\jdk-21.0.12.1+1" in data:
            raise RuntimeError(f"redaction incomplete: {rel}")
        hashes[rel] = hashlib.sha256(data).hexdigest()
    order_sha = seed_order_sha256(hashes)
    summary = {
        "schema_version": "gov-bench-v2-build-v1",
        "generated_at": now,
        "head": HEAD,
        "commits": commits,
        "seed": seed,
        "seed_order": DOCS,
        "seed_order_sha256": order_sha,
        "questions": len(questions),
        "question_intents": {k: sum(x["type"] == k for x in questions) for k in ["current", "legacy", "conflict", "abstain", "stable"]},
        "question_actions": {k: sum(x["expect_action"] == k for x in questions) for k in ["A0", "A3", "A4"]},
        "current_doc_available": sum(x["gov"]["current_doc_available"] for x in questions),
        "reference_labels": len(reference),
        "compatible_labels": len(compatible),
        "explicit_conflicts": {
            "total": len(RELATIONS),
            "by_kind": dict(sorted(relation_kinds.items())),
            "self_conflict_docs": sorted(RELATION_SELF_CONFLICT_DOCS),
        },
        "reference_manifest": ref_summary,
        "ground_truth_cases": len(truth["cases"]),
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
