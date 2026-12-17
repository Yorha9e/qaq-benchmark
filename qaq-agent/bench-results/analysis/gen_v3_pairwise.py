#!/usr/bin/env python3
"""Pre-registered pairwise analysis for gen-v2 vs gen-v3 Evidence Ledger.

口径修订（code-critic F1–F13 修复后）：

  F1  token 护栏改用 **total token 中位数**（prompt+completion），completion 中位数单列披露。
  F2  in_place_unused（在场未用）排除空答案行与截断行；截断行与空答案行单独计数披露。
  F3  披露 finish_reason=length / 空答案 / 缺 judge 的数量，并与基线对照。
  F4  gate 指标不再由脚本自算：新增 --baseline-metrics/--candidate-metrics，
      直接读取官方 export-gate-metrics v3 JSON 的
      gt/machine_ok/a0/a3/a4/cross_talk/out_domain/noise/in_place_unused/class_report。
  F5  A0/A3/A4 等正确计数同样取自官方 metrics，脚本不再重复计算动作类指标。
  F6  新增 machine_ok、per-class recall、引用可回查率护栏；
      答案支撑（answer support）与 current/stale 在归档无数据时明确标注「未测」。
  F7  校验 candidate 行 prompt_version=gen-v3（缺版本/错误版本 → 拒绝）；
      baseline 允许 gen-v2 或旧归档空值，但空值必须披露。
  F8  报告 excluded rows 与 gateway/error 率；>5% 判定运行无效。
  F9  报告路径指向最新 r2 结果；invalid-old-binary 等作废运行不参与判定。
  F10 披露 baseline config hash 为「导出时当前配置」的推断值，历史运行配置未被独立验证。
  F12 披露 p50/p95 延迟与 completion token。
  F13 计算 gen-v3 三段格式合规率（①②③ 标记），作为披露项而非硬门。

复审 R1–R8 修复后（2026-12-03）：

  R1  新增**引用准确率**护栏（citation_accuracy_ref_strict_not_down）：逐行读
      metrics.ref_hit / ref_subset / ref_strict，全量与配对两个口径都给；
      候选下降即 fail。引用可回查率（resolved|drifted）降级为**补充**披露，
      不能替代准确率护栏。
  R2  B5 判据从「两臂率并列」改为**配对逐题差分**（candidate-only B5 vs
      baseline-only B5）——两臂分母相同，不再被空答案稀释后的单臂率误导；
      单臂全量率保留但明确标注「被空答案/截断稀释、不参与判定」。
  R3  official_in_place_unused 判破时**交叉标注**该指标内部空答案/截断行的
      数量与**真实非空未用数**，避免把「没出答案」与「有答案但弃用 GT」混为一谈。
  R4  脚本侧 family / GT / 在场未用改为**与官方逐条等价**（锚点级严格匹配 +
      仅含参与 alias/duplicate 关系的 path 的家族映射），并加**与官方指标的
      对账块**（脚本自算 vs 官方 export-gate-metrics v3）；IPU 以官方口径为准。
  R5  配对剔除规则与「网关事故」窄口径**明确标为 post-hoc / 事后探索性**，
      不再称「预先登记」；宽口径（空答案也算事故）给出**有效性结论**。
  R6  作废运行（invalid-old-binary）的 analysis-modeA.json 修正陈旧
      candidate_path 并加显式作废说明（见该目录 README + 文件内 void 块）。
  R7  格式合规率增加**ledger 行数 == 证据包条数**的一致性检查（不只测 ①②③ 字符），
      另报 ledger 序号覆盖完整率。
  R8  not_measured 的答案支撑 / current-stale 是**预注册必测护栏**，未测时
      **禁止 verdict=pass**（判 fail 或 inconclusive），不得 fail-open。

脚本只负责：judge/facts 配对、B5 配对差分与在场未用（口径对齐官方）、引用准确率、
格式合规率，以及把官方 gate metrics 装配成护栏结论。生产代码（internal/、cmd/）不改动。
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

GATE_SCHEMA = "qaq-gate-metrics-v3"
GATE_METRIC_KEYS = (
    "gt",
    "machine_ok",
    "a0",
    "a3",
    "a4",
    "cross_talk",
    "out_domain",
    "noise",
    "in_place_unused",
)
GATE_CLASS_KEYS = ("A0", "A1", "A2", "A3", "A4")

TOKEN_GUARDRAIL = 0.15
LATENCY_GUARDRAIL = 0.15
RATE_TOLERANCE = 0.02
MIN_VALID_PAIRS = 150
GATEWAY_ERROR_LIMIT = 0.05
INVALID_RUN_MARKERS = ("invalid-old-binary", "invalid_old_binary")
LEDGER_MARKERS = ("①", "②", "③")
EPS = 1e-9

# R7：ledger 条目行（「用 N：…」/「不用 N：…」）——用于「ledger 行数 == 证据包条数」检查。
LEDGER_ENTRY_RE = re.compile(r"(不用|用)\s*(\d+)\s*[:：]")


class AnalysisError(Exception):
    """分析前置校验失败（拒绝出报告）。"""


# --------------------------------------------------------------------------- #
# 基础 IO
# --------------------------------------------------------------------------- #
def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise AnalysisError(f"结果文件不存在：{path}")
    rows: list[dict] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise AnalysisError(f"{path}:{line_no} 不是合法 JSON：{exc}") from exc
    return rows


def load_json(path: Path) -> dict:
    if not path.exists():
        raise AnalysisError(f"文件不存在：{path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AnalysisError(f"{path} 不是合法 JSON：{exc}") from exc


def resolve_repo_path(raw: str) -> Path:
    """把归档里记录的相对路径解析成仓库内的绝对路径。"""
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    return (ROOT / p).resolve()


def rel_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path.resolve()).replace("\\", "/")


# --------------------------------------------------------------------------- #
# 题目 / 家族匹配（R4：与官方 bench.RefMatchedWithFamily / bench.LoadFamily 逐条等价）
# --------------------------------------------------------------------------- #
def normalize_doc_path(path: str) -> str:
    """gov.NormalizeDocPath 的等价实现：去首尾空白 + 反斜杠转正斜杠。"""
    return path.strip().replace("\\", "/")


def split_ref(ref: str) -> tuple[str, str]:
    """拆 source_ref 为 (doc, anchor)："a/b.md#x~0" → ("a/b.md", "x~0")。"""
    i = ref.find("#")
    if i < 0:
        return ref, ""
    return ref[:i], ref[i + 1:]


def split_anchor(anchor: str) -> tuple[str, str]:
    """拆锚点为 (基名, chunk 序号)："项目概况~0" → ("项目概况", "0")。"""
    i = anchor.rfind("~")
    if i < 0:
        return anchor, ""
    return anchor[:i], anchor[i + 1:]


def ref_matched(expect: str, cite: str) -> bool:
    """严格引用命中（与 bench.RefMatched 等价，锚点级）。

    - 完全相同 → 命中
    - 期望是 doc 级（无锚点）→ 同 doc 的任意 chunk 命中
    - 期望是 chunk/锚点级 → 须同 doc 且同锚点；同名锚点的不同 chunk 视为同一方
    """
    if expect == cite:
        return True
    ed, ea = split_ref(expect)
    cd, ca = split_ref(cite)
    if ed != cd:
        return False
    if ea == "":
        return True
    if ea == ca:
        return True
    eb, _ = split_anchor(ea)
    cb, _ = split_anchor(ca)
    return eb != "" and eb == cb


def ref_matched_with_family(expect: str, cite: str, family: dict[str, str]) -> bool:
    """家族级引用命中（与 bench.RefMatchedWithFamily 等价）。

    家族映射只收录**参与 alias/duplicate 关系**的 path（与官方 LoadFamily 一致）；
    早期脚本版本把全部 path 塞进映射，导致「同 doc 不同锚点」被误判成家族命中，
    脚本侧 GT / 在场未用因此与官方口径不一致（R4）。
    """
    if ref_matched(expect, cite):
        return True
    if not family:
        return False
    er = family.get(normalize_doc_path(split_ref(expect)[0]))
    cr = family.get(normalize_doc_path(split_ref(cite)[0]))
    return er is not None and cr is not None and er == cr


def question_domains(q: dict) -> list[str]:
    raw = q.get("project_domain")
    if isinstance(raw, str):
        return [raw] if raw else []
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, str) and x]
    return []


def load_family(db_path: Path) -> dict[str, str]:
    """家族映射（与 bench.LoadFamily 等价）：只有参与 alias/duplicate 关系的 path 进表。"""
    if not db_path.exists():
        return {}
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        id2path = {
            eid: normalize_doc_path(path)
            for eid, path in con.execute("SELECT id,path FROM entries")
        }
        parent: dict[str, str] = {}

        def find(x: str) -> str:
            if x not in parent:
                parent[x] = x
            root = x
            while parent[root] != root:
                root = parent[root]
            while parent[x] != root:
                nxt = parent[x]
                parent[x] = root
                x = nxt
            return root

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra == rb:
                return
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

        involved: set[str] = set()
        for a, b in con.execute(
            "SELECT from_id,to_id FROM relations WHERE relation IN ('alias','duplicate')"
        ):
            if a in id2path and b in id2path:
                union(id2path[a], id2path[b])
                involved.add(id2path[a])
                involved.add(id2path[b])
    finally:
        con.close()
    return {p: find(p) for p in involved}


def matched(expect: str, ref: str, family: dict[str, str]) -> bool:
    """引用命中（官方口径：锚点级严格匹配 ∨ 同家族）。"""
    return ref_matched_with_family(expect, ref, family)


def evidence_gt(q: dict, r: dict, family: dict[str, str]) -> bool:
    return any(matched(e, ref, family) for e in q.get("expect_refs", []) for ref in r.get("evidence_refs", []))


def citation_gt(q: dict, r: dict, family: dict[str, str]) -> bool:
    return any(matched(e, c.get("source_ref", ""), family) for e in q.get("expect_refs", []) for c in r.get("citations", []))


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    idx = max(0, min(len(values) - 1, math.ceil(p * len(values)) - 1))
    return values[idx]


def median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def rate(num: float, den: float) -> float:
    return (num / den) if den else 0.0


# --------------------------------------------------------------------------- #
# 行级状态（F2/F3/F7 的判定基础）
# --------------------------------------------------------------------------- #
def row_state(r: dict) -> dict:
    """行级状态：空答案 / 截断 / judge 可用性 / token / 引用。"""
    answer = r.get("answer")
    answer_text = answer if isinstance(answer, str) else ""
    judge = r.get("judge") or {}
    tokens = r.get("tokens") or {}
    prompt_tokens = tokens.get("prompt_tokens", 0) or 0
    completion_tokens = tokens.get("completion_tokens", 0) or 0
    total_tokens = tokens.get("total_tokens")
    if not isinstance(total_tokens, (int, float)) or total_tokens <= 0:
        total_tokens = prompt_tokens + completion_tokens
    citations = r.get("citations") or []
    metrics = r.get("metrics") or {}
    evidence_refs = r.get("evidence_refs")
    return {
        "qid": r.get("qid"),
        "run_id": r.get("run_id"),
        "prompt_version": (r.get("prompt_version") or "").strip(),
        "error": (r.get("error") or "").strip(),
        "answer_empty": not answer_text.strip(),
        "truncated": r.get("finish_reason") == "length",
        "finish_reason": r.get("finish_reason"),
        "judge_present": bool(r.get("judge")),
        "judge_error": bool((r.get("judge") or {}).get("error")),
        "judge_has_verdict": judge.get("correct") is not None,
        "judge_correct": judge.get("correct") == 1,
        "facts_covered": judge.get("facts_covered", 0) or 0,
        "facts_total": judge.get("facts_total", 0) or 0,
        "judging": r.get("judging"),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "latency_ms": r.get("latency_ms", 0) or 0,
        "citations": len(citations),
        "resolvable_citations": sum(1 for c in citations if c.get("resolve") in {"resolved", "drifted"}),
        # R1：逐行机判引用命中记账（官方 bench.ScoreResultWithFamily 写进结果行）。
        "ref_applicable": bool(metrics.get("ref_applicable")),
        "ref_hit": bool(metrics.get("ref_hit")),
        "ref_subset": bool(metrics.get("ref_subset")),
        "ref_strict": bool(metrics.get("ref_strict")),
        # R7：证据包条数（= ① 段 ledger 行数应当等于的条数）。
        "evidence_count": len(evidence_refs) if isinstance(evidence_refs, list) else None,
        "answer_text": answer_text,
    }


def usable_judge(state: dict) -> bool:
    """judge 可用：有 judge、无 judge 错误、且带 correct 判定。"""
    if state["judge_error"] or not state["judge_present"]:
        return False
    return bool(state["judge_has_verdict"])


def arm_coverage(rows: list[dict], label_qids: set[str]) -> dict:
    """单臂覆盖度统计：缺失行 / 错误行 / 截断 / 空答案 / 缺 judge（F3/F8）。"""
    by_qid = {r.get("qid"): r for r in rows}
    states = [row_state(r) for r in rows]
    missing = sorted(label_qids - set(by_qid))
    result_error = [s for s in states if s["error"]]
    judge_error = [s for s in states if s["judge_error"]]
    judge_missing = [s for s in states if not s["judge_present"] and not s["judge_error"]]
    empty_answer = [s for s in states if s["answer_empty"]]
    truncated = [s for s in states if s["truncated"]]
    no_usable_judge = [s for s in states if not usable_judge(s)]
    gateway_error_rows = sorted({s["qid"] for s in result_error} | {s["qid"] for s in judge_error})
    den = len(label_qids) or 1
    return {
        "rows_read": len(rows),
        "rows_attributed": len(by_qid),
        "label_questions": len(label_qids),
        "missing_rows": len(missing),
        "missing_qids": missing[:20],
        "result_error_rows": len(result_error),
        "judge_error_rows": len(judge_error),
        "judge_missing_rows": len(judge_missing),
        "rows_without_usable_judge": len(no_usable_judge),
        "empty_answer_rows": len(empty_answer),
        "truncated_rows_length_finish": len(truncated),
        "truncated_rows": len(truncated),
        "finish_reason_counts": {str(k): v for k, v in sorted(Counter(str(s["finish_reason"]) for s in states).items())},
        "gateway_error_rows": len(gateway_error_rows),
        "gateway_error_rate": rate(len(gateway_error_rows), den),
        "empty_answer_rate": rate(len(empty_answer), den),
        "truncated_rate": rate(len(truncated), den),
        "rows_without_usable_judge_rate": rate(len(no_usable_judge), den),
        "note": (
            "gateway/error 率只统计结果行 error 与 judge 错误（基础设施事故）；"
            "空答案/截断（finish_reason=length）是候选臂自身的产出缺陷（写入上限截断），"
            "属于被检验对象的失败而非基础设施事故，不计入运行有效性，但单独披露。"
        ),
    }


# --------------------------------------------------------------------------- #
# F7：prompt_version 校验
# --------------------------------------------------------------------------- #
def check_prompt_versions(rows: list[dict], arm: str, allowed: set[str], allow_legacy: bool) -> dict:
    versions = Counter()
    legacy: list[str] = []
    bad: list[tuple[str, str]] = []
    for r in rows:
        version = (r.get("prompt_version") or "").strip()
        versions[version or "<empty>"] += 1
        if version == "":
            legacy.append(str(r.get("qid")))
            continue
        if version not in allowed:
            bad.append((str(r.get("qid")), version))
    if bad:
        sample = ", ".join(f"{qid}={ver!r}" for qid, ver in bad[:5])
        raise AnalysisError(
            f"{arm} 臂有 {len(bad)} 行 prompt_version 不被允许（允许：{sorted(allowed)}）：{sample}"
            "；缺版本/错误版本一律拒绝出报告"
        )
    if legacy and not allow_legacy:
        raise AnalysisError(
            f"{arm} 臂有 {len(legacy)} 行缺少 prompt_version（要求每行显式记录）：{legacy[:5]}"
        )
    disclosure = None
    if legacy:
        disclosure = (
            f"{len(legacy)}/{len(rows)} 行没有 prompt_version（旧归档字段缺失）：按 disclose 口径接受并披露，"
            "这些行的实际 prompt 版本无法从结果行自证，只能由 run_meta 声明承担"
        )
    return {
        "rows_checked": len(rows),
        "version_counts": dict(sorted(versions.items())),
        "rows_legacy": len(legacy),
        "legacy_qids_sample": legacy[:10],
        "allowed_versions": sorted(allowed),
        "legacy_allowed": allow_legacy,
        "disclosure": disclosure,
    }


# --------------------------------------------------------------------------- #
# F4：官方 gate metrics 读取与校验
# --------------------------------------------------------------------------- #
def load_gate_metrics(path: Path) -> dict:
    doc = load_json(path)
    schema = doc.get("schema_version")
    if schema != GATE_SCHEMA:
        raise AnalysisError(
            f"{path} 的 schema_version={schema!r}，本分析只接受官方 export-gate-metrics 的 {GATE_SCHEMA}"
        )
    for key in GATE_METRIC_KEYS:
        metric = doc.get(key)
        if not isinstance(metric, dict) or "num" not in metric or "den" not in metric:
            raise AnalysisError(f"{path} 缺少 gate 指标 {key}（num/den），拒绝自算")
    if not isinstance(doc.get("class_report"), dict):
        raise AnalysisError(f"{path} 缺少 class_report，拒绝自算")
    return doc


def gate_metric_view(doc: dict) -> dict:
    """官方 gate 指标视图：只暴露合同点名的指标 + class_report 摘要。"""
    view = {key: dict(doc[key]) for key in GATE_METRIC_KEYS}
    view["current_recall"] = dict(doc.get("current_recall") or {"num": 0, "den": 0})
    cr = doc.get("class_report") or {}
    classes = {}
    for entry in cr.get("classes") or []:
        classes[entry.get("class")] = {
            "precision": entry.get("precision"),
            "recall": entry.get("recall"),
            "support": entry.get("support"),
            "predicted": entry.get("predicted"),
            "gate_metric_num": entry.get("gate_metric_num"),
            "gate_metric_den": entry.get("gate_metric_den"),
            "has_gate_metric": entry.get("has_gate_metric"),
        }
    view["class_report"] = {
        "classes": classes,
        "label_metric_denominators": cr.get("label_metric_denominators") or {},
        "rows_read": cr.get("rows_read"),
        "rows_used": cr.get("rows_used"),
        "rows_dropped": cr.get("rows_dropped"),
        "runtime_error_rows": cr.get("runtime_error_rows"),
        "machine_judge_recorded": cr.get("machine_judge_recorded"),
        "machine_judge_rows": cr.get("machine_judge_rows"),
        "machine_ok_rows_without_judge": cr.get("machine_ok_rows_without_judge"),
        "citations_recorded": cr.get("citations_recorded"),
        "citation_metrics_na": cr.get("citation_metrics_na"),
        "rows_without_citations": cr.get("rows_without_citations"),
        "in_place_unused_rows_without_citations": cr.get("in_place_unused_rows_without_citations"),
        "current_recall_source": cr.get("current_recall_source"),
        "double_sided": cr.get("double_sided"),
        "prompt_version_check": cr.get("prompt_version_check"),
        "prompt_version_rows_checked": cr.get("prompt_version_rows_checked"),
        "prompt_version_rows_versioned": cr.get("prompt_version_rows_versioned"),
        "prompt_version_rows_legacy": cr.get("prompt_version_rows_legacy"),
    }
    return view


def metrics_run_meta(doc: dict) -> dict:
    return doc.get("run_meta") or {}


def config_disclosure(meta: dict, arm: str) -> dict:
    """F10：config hash 的口径披露。"""
    basis = meta.get("config_hash_basis")
    disclosure = (
        "config_hash 是**导出时当前配置**的哈希（config_hash_basis=current），"
        "历史运行当时的配置未被独立验证；不能据此断言该次运行用的就是这份配置。"
        if basis == "current"
        else (
            "config_hash 由调用方显式给出（config_hash_basis=explicit），未与配置文件核对；"
            "历史运行当时的配置未被独立验证。"
            if basis == "explicit"
            else "config_hash 口径未知（未声明 config_hash_basis），历史运行配置未被独立验证。"
        )
    )
    return {
        "arm": arm,
        "config_path": meta.get("config_path"),
        "config_hash": meta.get("config_hash"),
        "config_hash_basis": basis,
        "disclosure": disclosure,
    }


def sha256_of(path: Path) -> str:
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def provenance_block(doc: dict, results_path: Path, rows: list[dict], arm: str, pv_check: dict) -> dict:
    meta = metrics_run_meta(doc)
    run_ids = sorted({str(r.get("run_id")) for r in rows if r.get("run_id")})
    return {
        "arm": arm,
        "results_path": rel_path(results_path),
        "results_path_abs": str(results_path.resolve()),
        "results_sha256": sha256_of(results_path) if results_path.exists() else None,
        "metrics_source_path": meta.get("source_path"),
        "results_run_ids": run_ids,
        "metrics_run_id": meta.get("run_id"),
        "run_id": run_ids[0] if len(run_ids) == 1 else None,
        "generated_at": meta.get("generated_at"),
        "arm_label": meta.get("arm"),
        "prompt_version": meta.get("prompt_version"),
        "prompt_version_check_mode": meta.get("prompt_version_check"),
        "prompt_version_rows": pv_check,
        "config": config_disclosure(meta, arm),
        "questions_path": meta.get("questions_path"),
        "questions_hash": meta.get("questions_hash"),
        "family_db_path": meta.get("family_db_path"),
        "family_db_hash": meta.get("family_db_hash"),
    }


def cross_arm_provenance(base: dict, cand: dict) -> dict:
    """两臂的采集批次/配置对照（可比性披露）。"""
    same_session = base.get("generated_at") == cand.get("generated_at")
    return {
        "baseline": {
            "run_id": base.get("run_id"),
            "generated_at": base.get("generated_at"),
            "prompt_version": base.get("prompt_version"),
            "config_path": (base.get("config") or {}).get("config_path"),
            "config_hash": (base.get("config") or {}).get("config_hash"),
            "config_hash_basis": (base.get("config") or {}).get("config_hash_basis"),
        },
        "candidate": {
            "run_id": cand.get("run_id"),
            "generated_at": cand.get("generated_at"),
            "prompt_version": cand.get("prompt_version"),
            "config_path": (cand.get("config") or {}).get("config_path"),
            "config_hash": (cand.get("config") or {}).get("config_hash"),
            "config_hash_basis": (cand.get("config") or {}).get("config_hash_basis"),
        },
        "same_collection_session": same_session,
        "disclosure": (
            "两臂不是同一次采集：基线是既有归档运行（full-enhanced-modeA/B，2026-11-30），"
            "候选是本次 r2 运行（gen-v3-modeA-r2 / gen-v3-modeB-r2，2026-12-03）；"
            "仓库内没有可用的基线 r2 结果文件（gen-v2-modeA-r2 只留下 traces、无结果 JSONL，不参与判定）。"
            "题集与 family DB 哈希一致（同题集、同检索/credit/cap/路由/治理配置的前提），"
            "但运行时环境（模型服务端负载、并发）不同，延迟/token 绝对值不可直接跨臂比较，"
            "只比较相对增幅。基线 config hash 为导出时当前配置的推断值（config_hash_basis=current），"
            "历史运行当时的配置未被独立验证。"
        ),
    }


def check_results_match_metrics(arm: str, results_path: Path, rows: list[dict], doc: dict) -> None:
    """F9：结果文件必须是该 metrics 文件导出的那一份（同一 run）。"""
    meta = metrics_run_meta(doc)
    run_ids = sorted({str(r.get("run_id")) for r in rows if r.get("run_id")})
    if len(run_ids) > 1:
        raise AnalysisError(f"{arm} 结果文件包含多个 run_id：{run_ids}，拒绝配对")
    metrics_run_id = meta.get("run_id")
    if run_ids and metrics_run_id and run_ids[0] != metrics_run_id:
        raise AnalysisError(
            f"{arm} 结果文件的 run_id={run_ids[0]!r} 与 metrics 的 run_meta.run_id={metrics_run_id!r} 不一致，"
            "拒绝用陈旧/异源 metrics 出报告"
        )
    source_path = meta.get("source_path")
    if source_path:
        if resolve_repo_path(source_path) != results_path.resolve():
            raise AnalysisError(
                f"{arm} metrics 的 source_path={source_path!r} 与结果文件 {rel_path(results_path)!r} 不是同一份，"
                "拒绝出报告（报告必须指向本次实际运行的结果）"
            )


def check_not_invalid_run(arm: str, results_path: Path, doc: dict) -> None:
    """F9：作废运行（invalid-old-binary 等）不得参与判定。"""
    for path in (results_path,):
        parts = {p.lower() for p in path.parts}
        for marker in INVALID_RUN_MARKERS:
            if marker.lower() in parts:
                raise AnalysisError(
                    f"{arm} 结果文件位于作废目录 {marker!r}（{rel_path(results_path)}），作废运行不参与判定"
                )
    source_path = metrics_run_meta(doc).get("source_path")
    if source_path:
        parts = {p.lower() for p in Path(source_path).parts}
        for marker in INVALID_RUN_MARKERS:
            if marker.lower() in parts:
                raise AnalysisError(
                    f"{arm} metrics 指向作废目录 {marker!r}（{source_path}），作废运行不参与判定"
                )


# --------------------------------------------------------------------------- #
# 配对分析
# --------------------------------------------------------------------------- #
def row_metrics(q: dict, r: dict, family: dict[str, str]) -> dict:
    gt = evidence_gt(q, r, family)
    cited_gt = citation_gt(q, r, family)
    state = row_state(r)
    return {
        "gt": gt,
        "cited_gt": cited_gt,
        # B5：GT 证据在场、答案确实引用了 GT，但机判/评判仍判错。
        "b5": bool(gt and cited_gt and not state["judge_correct"]),
        # 在场未用：GT 证据在场，但答案没有引用任何 GT（官方口径：citations 字段存在即参与）。
        "in_place_unused": bool(gt and not cited_gt),
        "judge_correct": state["judge_correct"],
        "facts_covered": state["facts_covered"],
        "facts_total": state["facts_total"],
        "answer_empty": state["answer_empty"],
        "truncated": state["truncated"],
        "citations": state["citations"],
        "resolvable_citations": state["resolvable_citations"],
        # R1：引用准确率（逐行机判记账）。
        "ref_applicable": state["ref_applicable"],
        "ref_hit": state["ref_hit"],
        "ref_subset": state["ref_subset"],
        "ref_strict": state["ref_strict"],
        "evidence_count": state["evidence_count"],
        "prompt_tokens": state["prompt_tokens"],
        "completion_tokens": state["completion_tokens"],
        "total_tokens": state["total_tokens"],
        "latency_ms": state["latency_ms"],
        "judging": state["judging"],
    }


def pair_rows(
    baseline: list[dict],
    candidate: list[dict],
    questions: dict[str, dict],
    family: dict[str, str],
) -> tuple[list[tuple[str, dict, dict]], dict]:
    """按 qid 配对；剔除无法比较的行（错误 / 缺 judge），并记录剔除原因。"""
    bmap = {r.get("qid"): r for r in baseline}
    cmap = {r.get("qid"): r for r in candidate}
    pairs: list[tuple[str, dict, dict]] = []
    excluded: dict[str, Counter] = {"baseline": Counter(), "candidate": Counter()}
    excluded_qids: dict[str, list[str]] = {"baseline": [], "candidate": []}

    for qid in sorted(set(bmap) | set(cmap)):
        b, c = bmap.get(qid), cmap.get(qid)
        dropped = False
        for arm, row in (("baseline", b), ("candidate", c)):
            if row is None:
                excluded[arm]["missing_result_row"] += 1
                excluded_qids[arm].append(str(qid))
                dropped = True
                continue
            state = row_state(row)
            if state["error"]:
                excluded[arm]["result_error"] += 1
                excluded_qids[arm].append(str(qid))
                dropped = True
                continue
            if state["judge_error"]:
                excluded[arm]["judge_error"] += 1
                excluded_qids[arm].append(str(qid))
                dropped = True
                continue
            if state["answer_empty"]:
                excluded[arm]["empty_answer"] += 1
                excluded_qids[arm].append(str(qid))
                dropped = True
                continue
            if not usable_judge(state):
                excluded[arm]["judge_missing"] += 1
                excluded_qids[arm].append(str(qid))
                dropped = True
        if dropped:
            continue
        q = questions.get(qid)
        if q is None:
            excluded["baseline"]["unknown_question"] += 1
            excluded["candidate"]["unknown_question"] += 1
            continue
        pairs.append((qid, row_metrics(q, b, family), row_metrics(q, c, family)))
    exclusion_report = {
        "excluded_row_counts": {arm: dict(counter) for arm, counter in excluded.items()},
        "excluded_row_totals": {arm: sum(counter.values()) for arm, counter in excluded.items()},
        "excluded_qids_sample": {arm: sorted(set(v))[:10] for arm, v in excluded_qids.items()},
        "rule_status": "post_hoc_exploratory",
        "rule": (
            "配对剔除规则（**post-hoc / 事后探索性口径，不是预注册**）：结果行 error、judge 错误、"
            "空答案、缺 judge 的行不参与 judge/facts 配对；两臂同 qid 只要有一侧不可判就整对剔除。"
            "截断（finish_reason=length）但仍有 judge 的行**保留**在配对里"
            "（这是候选臂的真实产出失败，不能因为结果难看就剔除）。"
        ),
        "preregistered_status": (
            "BUILD-CONTRACT-GEN-V3 §4 只预注册了「有效配对 < 150 或网关事故 > 5% → 运行无效」这条**阈值**，"
            "**没有**预注册「哪些行算不可判、要不要整对剔除」这条**剔除口径**；本剔除口径是在看到候选臂"
            "空答案/缺 judge 的分布之后才固定的（post-hoc），因此由它派生的一切配对统计都只能当"
            "**探索性**结果读，不能当作预注册检验。"
        ),
        "sensitivity_note": (
            "剔除口径对候选臂不利（候选臂空答案行被整对剔除 → 配对子集偏向「候选答得出来」的题），"
            "因此配对结果被乐观偏置；官方 gate 指标（标签固定分母、不做剔除）是对该偏置的独立对照。"
        ),
    }
    return pairs, exclusion_report


def citation_accuracy(rows: list[dict]) -> dict:
    """R1：引用准确率（逐行 metrics.ref_hit / ref_subset / ref_strict）。

    - 分母 = `ref_applicable` 的行（官方只在「机判题 + 有 expect_refs」时记账）。
    - `ref_strict` 是官方判定口径（constrained 题用 ref_subset，其余用 ref_hit），
      与 `machine_ok` 的引用口径一致 → 作为护栏主判据。
    - `ref_hit` / `ref_subset` 单列披露，便于定位是哪一档掉了。
    """
    applicable = [r for r in rows if r.get("ref_applicable")]
    den = len(applicable)
    hit = sum(1 for r in applicable if r["ref_hit"])
    subset = sum(1 for r in applicable if r["ref_subset"])
    strict = sum(1 for r in applicable if r["ref_strict"])
    return {
        "applicable_rows": den,
        "rows_total": len(rows),
        "rows_without_ref_applicable": len(rows) - den,
        "ref_hit": hit,
        "ref_hit_rate": rate(hit, den),
        "ref_subset": subset,
        "ref_subset_rate": rate(subset, den),
        "ref_strict": strict,
        "ref_strict_rate": rate(strict, den),
        "note": (
            "引用准确率来自每行 metrics.ref_hit/ref_subset/ref_strict（官方 bench.ScoreResultWithFamily "
            "写进结果行的机判记账），分母只含 ref_applicable 的行；ref_strict 是官方判定口径。"
        ),
    }


def aggregate(rows: list[dict]) -> dict:
    """配对子集上的脚本侧统计（F1/F2/F4/F12/F13/R1 依赖）。"""
    n = len(rows)
    gt_rows = [r for r in rows if r["gt"]]
    eligible = [r for r in rows if not r["answer_empty"] and not r["truncated"]]
    eligible_gt = [r for r in eligible if r["gt"]]
    total_citations = sum(r["citations"] for r in rows)
    resolvable = sum(r["resolvable_citations"] for r in rows)
    return {
        "questions": n,
        "eligible_rows": len(eligible),
        "excluded_empty_answer_rows": sum(1 for r in rows if r["answer_empty"]),
        "excluded_truncated_rows": sum(1 for r in rows if r["truncated"]),
        "gt": len(gt_rows),
        "gt_rate": rate(len(gt_rows), n),
        "b5": sum(1 for r in rows if r["b5"]),
        "b5_rate": rate(sum(1 for r in rows if r["b5"]), len(gt_rows)),
        "in_place_unused": sum(1 for r in eligible if r["in_place_unused"]),
        "in_place_unused_rate": rate(sum(1 for r in eligible if r["in_place_unused"]), len(eligible_gt)),
        "in_place_unused_denominator_rows": len(eligible_gt),
        "b5_denominator_rows": len(gt_rows),
        "judge_correct": sum(1 for r in rows if r["judge_correct"]),
        "judge_correct_rate": rate(sum(1 for r in rows if r["judge_correct"]), n),
        "citation_resolved": resolvable,
        "citation_total": total_citations,
        "citation_resolvable_rate": rate(resolvable, total_citations),
        "citation_accuracy": citation_accuracy(rows),
        "prompt_tokens_median": median([r["prompt_tokens"] for r in rows]),
        "completion_tokens_median": median([r["completion_tokens"] for r in rows]),
        "total_tokens_median": median([r["total_tokens"] for r in rows]),
        "latency_p50": percentile([r["latency_ms"] for r in rows], 0.50),
        "latency_p95": percentile([r["latency_ms"] for r in rows], 0.95),
    }


def arm_full_stats(rows: list[dict], questions: dict[str, dict], family: dict[str, str]) -> dict:
    """单臂全量口径（披露用）：该臂自己的全部行，不受配对子集选择影响。

    R2：单臂率会被该臂自己的**空答案/截断行稀释**（分母含这些行、分子不含），
    两臂空答案数不同 → 两臂单臂率不可直接并列比较。护栏判定**不**用这里的率。
    """
    metrics = []
    for r in rows:
        q = questions.get(r.get("qid"))
        if q is None:
            continue
        metrics.append(row_metrics(q, r, family))
    stats = aggregate(metrics)
    stats["role"] = "disclosure_only"
    stats["note"] = (
        "单臂全量口径：该臂所有可归属行的自身统计。**该率被本臂的空答案/截断行稀释**"
        "（这些行留在分母、却几乎不可能成为 B5/引用命中），两臂空答案数不同，"
        "因此两臂单臂率不可直接并列比较，也不能作为护栏判据；"
        "B5 判据用配对逐题差分（paired.b5_paired_diff），引用准确率判据用逐行 ref_* 记账。"
    )
    stats["dilution"] = {
        "empty_answer_rows": stats["excluded_empty_answer_rows"],
        "truncated_rows": stats["excluded_truncated_rows"],
        "note": (
            "空答案/截断行留在单臂率分母里但几乎不贡献分子 → 单臂率被稀释（各臂稀释程度不同，"
            "因此两臂单臂率不可直接并列比较）。"
        ),
    }
    return stats


def ledger_section(answer: str) -> tuple[str | None, list[int]]:
    """R7：取答案的 ① 段并解析 ledger 条目序号。

    返回 (section, indices)：section 为 None 表示答案里没有 ① 段标记；
    indices 是 ① 段内「用 N / 不用 N」出现的序号（按出现顺序，可重复）。
    """
    if not isinstance(answer, str) or not answer:
        return None, []
    i = answer.find(LEDGER_MARKERS[0])
    if i < 0:
        return None, []
    j = answer.find(LEDGER_MARKERS[1])
    section = answer[i:j] if j > i else answer[i:]
    indices = [int(m.group(2)) for m in LEDGER_ENTRY_RE.finditer(section)]
    return section, indices


def format_compliance(rows: list[dict]) -> dict:
    """F13 + R7：gen-v3 三段格式合规率 + ledger 行数一致性检查（披露项，非硬门）。

    输入是原始结果行（不是 row_metrics），分母是**有答案**的行。

    R7：光看 ①②③ 三个字符不够——prompt 要求「① 段的行数必须与证据包条数一致」。
    这里逐行数 ① 段的 ledger 条目（「用 N：」「不用 N：」）并与该行 `evidence_refs`
    的条数比对，同时检查序号是否完整覆盖 1..N。
    """
    states = [(r, row_state(r)) for r in rows]
    considered = [(r, s) for r, s in states if not s["answer_empty"]]

    def has(marker: str, r: dict) -> bool:
        answer = r.get("answer")
        return isinstance(answer, str) and marker in answer

    marker_hits = {m: sum(1 for r, _ in considered if has(m, r)) for m in LEDGER_MARKERS}
    both = sum(1 for r, _ in considered if has(LEDGER_MARKERS[0], r) and has(LEDGER_MARKERS[1], r))
    all_three = sum(1 for r, _ in considered if all(has(m, r) for m in LEDGER_MARKERS))

    ledger_rows = 0
    ledger_count_match = 0
    ledger_index_complete = 0
    ledger_not_checkable = 0
    ledger_mismatch_samples: list[dict] = []
    for r, s in considered:
        section, indices = ledger_section(r.get("answer") or "")
        if section is None:
            continue
        ledger_rows += 1
        ev = s["evidence_count"]
        if ev is None:
            ledger_not_checkable += 1
            continue
        if len(indices) == ev:
            ledger_count_match += 1
        elif len(ledger_mismatch_samples) < 10:
            ledger_mismatch_samples.append(
                {"qid": r.get("qid"), "ledger_entries": len(indices), "evidence_package_rows": ev}
            )
        if sorted(set(indices)) == list(range(1, ev + 1)):
            ledger_index_complete += 1

    den = len(considered)
    return {
        "rows_total": len(rows),
        "rows_with_answer": den,
        "rows_empty_answer_excluded": len(rows) - den,
        "marker_counts": marker_hits,
        "marker_rates": {m: rate(marker_hits[m], den) for m in LEDGER_MARKERS},
        "rows_with_first_two_markers": both,
        "rows_with_all_three_markers": all_three,
        "three_part_compliance_rate": rate(all_three, den),
        "first_two_markers_rate": rate(both, den),
        # R7：ledger 行数 vs 证据包条数
        "rows_with_ledger_section": ledger_rows,
        "rows_with_ledger_section_rate": rate(ledger_rows, den),
        "rows_with_answer_but_no_ledger_section": den - ledger_rows,
        "ledger_rows_not_checkable": ledger_not_checkable,
        "ledger_entry_count_matches_evidence_rows": ledger_count_match,
        "ledger_entry_count_match_rate": rate(ledger_count_match, den),
        "ledger_entry_count_match_rate_over_ledger_rows": rate(ledger_count_match, ledger_rows),
        "ledger_index_coverage_complete": ledger_index_complete,
        "ledger_index_coverage_rate_over_ledger_rows": rate(ledger_index_complete, ledger_rows),
        "ledger_mismatch_samples": ledger_mismatch_samples,
        "note": (
            "三段格式合规率（答案含 ①②③ 三段标记）与「① 段 ledger 行数 == 证据包条数」都是**披露项**，"
            "不是预注册硬门；分母只含非空答案行，空答案/截断行单列。"
            "gen-v2（基线）答案没有 ① 段 → ledger 检查对其不适用（rows_with_ledger_section=0）。"
        ),
    }


def b5_paired_diff(pairs: list[tuple[str, dict, dict]]) -> dict:
    """R2：配对逐题 B5 差分（candidate-only vs baseline-only）。

    两臂分母完全相同（同一批题），因此逐题差分是唯一不会被「空答案稀释」影响的
    B5 比较口径；单臂率不再作为并列判据。
    """
    candidate_only = 0
    baseline_only = 0
    both = 0
    neither = 0
    both_qids: list[str] = []
    candidate_only_qids: list[str] = []
    baseline_only_qids: list[str] = []
    for qid, bm, cm in pairs:
        bb5, cb5 = bool(bm["b5"]), bool(cm["b5"])
        if cb5 and not bb5:
            candidate_only += 1
            candidate_only_qids.append(qid)
        elif bb5 and not cb5:
            baseline_only += 1
            baseline_only_qids.append(qid)
        elif bb5 and cb5:
            both += 1
            both_qids.append(qid)
        else:
            neither += 1
    n = len(pairs)
    net = candidate_only - baseline_only
    return {
        "pairs": n,
        "candidate_only_b5": candidate_only,
        "baseline_only_b5": baseline_only,
        "both_b5": both,
        "neither_b5": neither,
        "net_diff_rows": net,
        "net_diff_rate_on_pairs": rate(net, n),
        "candidate_only_qids_sample": sorted(candidate_only_qids)[:20],
        "baseline_only_qids_sample": sorted(baseline_only_qids)[:20],
        "both_qids_sample": sorted(both_qids)[:20],
        "note": (
            "配对逐题差分：两臂跑的是同一批题（分母相同），candidate-only B5 = 候选判 B5 而基线不判 B5 的题数，"
            "baseline-only B5 反之；net_diff_rows = 前者 − 后者（正数 = 候选更差）。"
            "这是 B5 的**主判据**；单臂全量率（paired.arm_level）被各臂自己的空答案/截断行稀释，"
            "只作披露、不参与判定。"
        ),
    }


def ipu_breakdown(rows: list[dict], questions: dict[str, dict], family: dict[str, str]) -> dict:
    """R3：官方口径「在场未用」的成分拆解（空答案/截断行 vs 真实非空未用）。

    官方 export-gate-metrics v3 的 in_place_unused 把「有 GT 证据在场、但 citations
    没命中任何 GT」的行一律计入分子（fail-closed），**没有 citations 的空答案行也在内**。
    这里把同一分子按「空答案 / 截断 / 有答案但弃用 GT」拆开，避免把「没出答案」
    与「出答案了却没用 GT」混为一谈。
    """
    den = 0
    violations = 0
    empty = 0
    truncated = 0
    both = 0
    true_nonempty_unused = 0
    gt_present = 0
    qids: list[str] = []
    for r in rows:
        q = questions.get(r.get("qid"))
        if q is None or not q.get("expect_refs"):
            continue
        den += 1
        if not evidence_gt(q, r, family):
            continue
        gt_present += 1
        if citation_gt(q, r, family):
            continue
        violations += 1
        state = row_state(r)
        is_empty = state["answer_empty"]
        is_trunc = state["truncated"]
        empty += is_empty
        truncated += is_trunc
        both += is_empty and is_trunc
        if not is_empty:
            true_nonempty_unused += 1
            qids.append(str(r.get("qid")))
    return {
        "denominator_rows": den,
        "gt_present_rows": gt_present,
        "violations": violations,
        "violation_rate": rate(violations, den),
        "violations_empty_answer": empty,
        "violations_truncated": truncated,
        "violations_empty_and_truncated": both,
        "true_nonempty_unused": true_nonempty_unused,
        "true_nonempty_unused_rate_over_violations": rate(true_nonempty_unused, violations),
        "true_nonempty_unused_qids_sample": sorted(qids)[:20],
        "note": (
            "与官方 in_place_unused 同一口径的分子拆解：violations = 官方分子；"
            "violations_empty_answer / violations_truncated = 其中空答案 / 截断行（候选臂没出答案，"
            "属产出缺陷，不等于「有答案却弃用 GT」）；true_nonempty_unused = **真实非空未用数**"
            "（有答案、GT 在场、却没引用任何 GT）。"
        ),
    }


def compare(
    baseline: list[dict],
    candidate: list[dict],
    questions: dict[str, dict],
    family: dict[str, str],
) -> tuple[dict, dict]:
    pairs, exclusion_report = pair_rows(baseline, candidate, questions, family)
    judge_wins = judge_losses = judge_ties = 0
    facts_wins = facts_losses = facts_ties = 0
    by_judging: dict[str, Counter] = {}
    for qid, bm, cm in pairs:
        if cm["judge_correct"] != bm["judge_correct"]:
            if cm["judge_correct"]:
                judge_wins += 1
            else:
                judge_losses += 1
        else:
            judge_ties += 1
        br = bm["facts_covered"] / bm["facts_total"] if bm["facts_total"] else 0
        cr = cm["facts_covered"] / cm["facts_total"] if cm["facts_total"] else 0
        if cr != br:
            if cr > br:
                facts_wins += 1
            else:
                facts_losses += 1
        else:
            facts_ties += 1
        key = f"{bm['judging'] or 'unknown'}"
        bucket = by_judging.setdefault(key, Counter())
        if cm["judge_correct"] != bm["judge_correct"]:
            bucket["wins" if cm["judge_correct"] else "losses"] += 1
        else:
            bucket["ties"] += 1
    b_rows = [b for _, b, _ in pairs]
    c_rows = [c for _, _, c in pairs]
    paired = {
        "valid_pairs": len(pairs),
        "judge_wins": judge_wins,
        "judge_losses": judge_losses,
        "judge_ties": judge_ties,
        "judge_net": judge_wins - judge_losses,
        "facts_wins": facts_wins,
        "facts_losses": facts_losses,
        "facts_ties": facts_ties,
        "facts_net": facts_wins - facts_losses,
        "judge_split_by_judging_mode": {k: dict(v) for k, v in sorted(by_judging.items())},
        "baseline": aggregate(b_rows),
        "candidate": aggregate(c_rows),
        # R2：B5 主判据 = 配对逐题差分。
        "b5_paired_diff": b5_paired_diff(pairs),
        # R3：官方口径在场未用的成分拆解（单臂全量）。
        "ipu_breakdown": {
            "baseline": ipu_breakdown(baseline, questions, family),
            "candidate": ipu_breakdown(candidate, questions, family),
        },
        # R1：引用准确率（配对口径）。
        "citation_accuracy_paired": {
            "baseline": citation_accuracy(b_rows),
            "candidate": citation_accuracy(c_rows),
        },
        "arm_level": {
            "baseline": arm_full_stats(baseline, questions, family),
            "candidate": arm_full_stats(candidate, questions, family),
        },
        "exclusions": exclusion_report,
    }
    return paired, exclusion_report


# --------------------------------------------------------------------------- #
# 护栏
# --------------------------------------------------------------------------- #
def guardrail(name: str, status: str, detail: str, **extra) -> dict:
    item = {"name": name, "status": status, "detail": detail}
    item.update(extra)
    return item


def official_rate_guardrails(
    base_doc: dict,
    cand_doc: dict,
    ipu_breakdown: dict | None = None,
) -> list[dict]:
    """F4/F5/F6：官方 gate 指标护栏（gt/machine_ok/a0/a3/a4/cross_talk/out_domain/noise/in_place_unused）。

    R3：`official_in_place_unused` 判破时**交叉标注**该分子内部空答案/截断行的数量与
    真实非空未用数——官方分子是 fail-closed 的「没引用任何 GT」，其中很大一部分是
    候选臂压根没出答案（空答案/截断），不是「出答案了却弃用 GT」。
    """
    out: list[dict] = []
    lower_better = {"cross_talk", "out_domain", "noise", "in_place_unused"}
    higher_better = {"gt", "machine_ok", "a0", "a3", "a4"}
    breakdown = ipu_breakdown or {}
    for key in GATE_METRIC_KEYS:
        b = base_doc.get(key) or {}
        c = cand_doc.get(key) or {}
        b_rate = rate(b.get("num", 0), b.get("den", 0))
        c_rate = rate(c.get("num", 0), c.get("den", 0))
        same_den = b.get("den") == c.get("den")
        if key in lower_better:
            status = "pass" if (c_rate <= b_rate + EPS) else "fail"
            detail = f"{key}: 候选 {c.get('num')}/{c.get('den')} vs 基线 {b.get('num')}/{b.get('den')}（越低越好）"
        else:
            status = "pass" if (c_rate >= b_rate - EPS) else "fail"
            detail = f"{key}: 候选 {c.get('num')}/{c.get('den')} vs 基线 {b.get('num')}/{b.get('den')}（越高越好）"
        if not same_den:
            status = "fail"
            detail += "；分母不一致（fail-closed）"
        item = guardrail(
            f"official_{key}",
            status,
            detail,
            metric=key,
            source="official export-gate-metrics v3",
            baseline={"num": b.get("num"), "den": b.get("den"), "rate": b_rate},
            candidate={"num": c.get("num"), "den": c.get("den"), "rate": c_rate},
            denominators_equal=same_den,
        )
        if key == "in_place_unused":
            b_ipu = breakdown.get("baseline") or {}
            c_ipu = breakdown.get("candidate") or {}
            item["role"] = "primary"
            item["cross_annotation"] = {
                "baseline": b_ipu,
                "candidate": c_ipu,
                "official_numerator": c.get("num"),
                "script_violations": c_ipu.get("violations"),
                "reconciles_with_official": c_ipu.get("violations") == c.get("num"),
                "note": (
                    "R3 交叉标注：官方分子 = 「GT 在场但 citations 没命中任何 GT」的行，**fail-closed**——"
                    "候选臂的空答案/截断行也在内。其中 violations_empty_answer / violations_truncated 行属"
                    "「没出答案」（产出缺陷），true_nonempty_unused 行才是**真实非空未用**"
                    "（有答案、GT 在场却没引用）。本护栏仍按官方口径判负，交叉标注只用于解释构成，"
                    "不让候选臂用「不出答案」豁免护栏，也不把「不出答案」当成「弃用 GT」。"
                ),
            }
            if status == "fail":
                item["detail"] += (
                    f"；构成：候选 {c_ipu.get('violations')} 行 = 空答案 {c_ipu.get('violations_empty_answer')}"
                    f" + 截断 {c_ipu.get('violations_truncated')}（两者重叠 {c_ipu.get('violations_empty_and_truncated')}）"
                    f" + **真实非空未用 {c_ipu.get('true_nonempty_unused')}**；"
                    f"基线 {b_ipu.get('violations')} 行（真实非空未用 {b_ipu.get('true_nonempty_unused')}）"
                )
        out.append(item)
    return out


def per_class_recall_guardrails(base_doc: dict, cand_doc: dict) -> list[dict]:
    """F6：per-class recall 护栏（取官方 class_report）。"""
    b_classes = (base_doc.get("class_report") or {}).get("classes") or []
    c_classes = (cand_doc.get("class_report") or {}).get("classes") or []
    b_map = {e.get("class"): e for e in b_classes}
    c_map = {e.get("class"): e for e in c_classes}
    out: list[dict] = []
    for cls in GATE_CLASS_KEYS:
        b_entry, c_entry = b_map.get(cls), c_map.get(cls)
        if not b_entry or not c_entry:
            out.append(
                guardrail(
                    f"per_class_recall_{cls}",
                    "not_measured",
                    f"官方 class_report 缺少类别 {cls}，未测",
                    metric="per_class_recall",
                    class_name=cls,
                )
            )
            continue
        b_recall, c_recall = b_entry.get("recall"), c_entry.get("recall")
        if b_recall is None or c_recall is None:
            out.append(
                guardrail(
                    f"per_class_recall_{cls}",
                    "not_measured",
                    f"类别 {cls} 的 recall 缺失，未测",
                    metric="per_class_recall",
                    class_name=cls,
                )
            )
            continue
        status = "pass" if (c_recall >= b_recall - EPS) else "fail"
        out.append(
            guardrail(
                f"per_class_recall_{cls}",
                status,
                f"{cls} recall: 候选 {c_recall:.4f} vs 基线 {b_recall:.4f}（不得下降）",
                metric="per_class_recall",
                class_name=cls,
                baseline={"recall": b_recall, "support": b_entry.get("support")},
                candidate={"recall": c_recall, "support": c_entry.get("support")},
            )
        )
    return out


def citation_accuracy_guardrail(paired: dict) -> dict:
    """R1：引用准确率护栏（逐行 metrics.ref_hit / ref_subset / ref_strict）。

    - **全量口径**：该臂全部可归属行（不受 post-hoc 配对剔除影响）。
    - **配对口径**：两臂同题的可比子集。
    - 主判据是 `ref_strict`（官方判定口径：constrained 题用 ref_subset，其余用 ref_hit），
      候选**下降即 fail**（无容差）；ref_hit / ref_subset 单列披露。
    - 引用可回查率（resolved|drifted）只是**补充**，不参与本护栏，也不能替代它。
    """
    arm_level = paired.get("arm_level") or {}
    full = {
        "baseline": (arm_level.get("baseline") or {}).get("citation_accuracy") or {},
        "candidate": (arm_level.get("candidate") or {}).get("citation_accuracy") or {},
    }
    pair = paired.get("citation_accuracy_paired") or {
        "baseline": {},
        "candidate": {},
    }
    full_base = full["baseline"]
    full_cand = full["candidate"]
    pair_base = pair.get("baseline") or {}
    pair_cand = pair.get("candidate") or {}

    full_strict = (full_base.get("ref_strict_rate", 0.0), full_cand.get("ref_strict_rate", 0.0))
    pair_strict = (pair_base.get("ref_strict_rate", 0.0), pair_cand.get("ref_strict_rate", 0.0))
    full_drop = full_cand.get("ref_strict_rate", 0.0) < full_base.get("ref_strict_rate", 0.0) - EPS
    pair_drop = pair_cand.get("ref_strict_rate", 0.0) < pair_base.get("ref_strict_rate", 0.0) - EPS
    status = "fail" if (full_drop or pair_drop) else "pass"
    return guardrail(
        "citation_accuracy_ref_strict_not_down",
        status,
        (
            f"引用准确率 ref_strict：全量口径 候选 {full_strict[1]:.4f} vs 基线 {full_strict[0]:.4f}"
            f"（{full_cand.get('ref_strict', 0)}/{full_cand.get('applicable_rows', 0)} vs "
            f"{full_base.get('ref_strict', 0)}/{full_base.get('applicable_rows', 0)}）；"
            f"配对口径 候选 {pair_strict[1]:.4f} vs 基线 {pair_strict[0]:.4f}"
            f"（{pair_cand.get('ref_strict', 0)}/{pair_cand.get('applicable_rows', 0)} vs "
            f"{pair_base.get('ref_strict', 0)}/{pair_base.get('applicable_rows', 0)}）——候选下降即 fail"
        ),
        source="per-row metrics.ref_hit / ref_subset / ref_strict (official bench.ScoreResultWithFamily)",
        criterion="ref_strict rate must not drop (full and paired scopes)",
        baseline=full_strict[0],
        candidate=full_strict[1],
        full_scope={
            "baseline": full_base,
            "candidate": full_cand,
            "dropped": full_drop,
        },
        paired_scope={
            "baseline": pair_base,
            "candidate": pair_cand,
            "dropped": pair_drop,
        },
        note=(
            "引用准确率 = 答案里的引用是否**命中期望证据**（ref_hit / ref_subset / ref_strict，"
            "逐行机判记账）。引用可回查率（citation_resolvable_rate_not_down）只是补充披露，"
            "不能替代本护栏。"
        ),
    )


def build_guardrails(
    paired: dict,
    base_doc: dict,
    cand_doc: dict,
) -> list[dict]:
    guards: list[dict] = []
    b, c = paired["baseline"], paired["candidate"]

    # --- R2：B5 主判据 = 配对逐题差分（两臂同题、分母相同，不被空答案稀释） ---
    diff = paired["b5_paired_diff"]
    net_rows = diff["net_diff_rows"]
    net_rate = diff["net_diff_rate_on_pairs"]
    guards.append(
        guardrail(
            "b5_rate_not_up",
            "pass" if (net_rate <= RATE_TOLERANCE + EPS) else "fail",
            (
                f"B5 配对逐题差分: candidate-only B5 {diff['candidate_only_b5']} 行 vs "
                f"baseline-only B5 {diff['baseline_only_b5']} 行（净 {net_rows:+d} 行 / "
                f"{diff['pairs']} 对 = {net_rate * 100:+.2f}pp，容差 +2pp）"
            ),
            source="paired rows (script, per-question diff)",
            criterion="paired_per_question_diff",
            baseline=diff["baseline_only_b5"],
            candidate=diff["candidate_only_b5"],
            unit="rows (baseline-only B5 / candidate-only B5)",
            net_diff_rows=net_rows,
            net_diff_rate_on_pairs=net_rate,
            tolerance=RATE_TOLERANCE,
            paired_diff=diff,
            arm_level_reference={
                "baseline_b5_rate": (paired.get("arm_level") or {}).get("baseline", {}).get("b5_rate"),
                "candidate_b5_rate": (paired.get("arm_level") or {}).get("candidate", {}).get("b5_rate"),
                "note": (
                    "单臂全量率**只作披露**：各臂自己的空答案/截断行稀释分母，两臂不可直接并列，"
                    "不参与本护栏判定（R2）。"
                ),
            },
            denominators={
                "paired_pairs": diff["pairs"],
                "baseline_gt_rows": b["b5_denominator_rows"],
                "candidate_gt_rows": c["b5_denominator_rows"],
            },
        )
    )

    # --- 脚本侧：在场未用率（排除空答案/截断行；口径已对齐官方，R4） ---
    b_unused, c_unused = b["in_place_unused_rate"], c["in_place_unused_rate"]
    ipu = paired.get("ipu_breakdown") or {}
    b_ipu = ipu.get("baseline") or {}
    c_ipu = ipu.get("candidate") or {}
    guards.append(
        guardrail(
            "in_place_unused_rate_not_up",
            "pass" if (c_unused <= b_unused + RATE_TOLERANCE + EPS) else "fail",
            (
                f"在场未用率（配对口径，排除空答案/截断行）: 候选 {c_unused:.4f} vs 基线 {b_unused:.4f}"
                f"（容差 +2pp）；官方口径分子对照：候选 {c_ipu.get('violations')} 行"
                f"（其中空答案 {c_ipu.get('violations_empty_answer')} 行、"
                f"真实非空未用 {c_ipu.get('true_nonempty_unused')} 行）vs 基线 {b_ipu.get('violations')} 行"
            ),
            source="paired rows (script, official-compatible matching, truncated/empty excluded)",
            criterion="paired_rate_nonempty_only",
            baseline=b_unused,
            candidate=c_unused,
            tolerance=RATE_TOLERANCE,
            official_breakdown={
                "baseline": b_ipu,
                "candidate": c_ipu,
                "note": "官方 export-gate-metrics v3 的 in_place_unused 为**主判据**（见 official_in_place_unused）。",
            },
            denominators={
                "baseline_gt_rows": b["in_place_unused_denominator_rows"],
                "candidate_gt_rows": c["in_place_unused_denominator_rows"],
            },
        )
    )

    # --- F1：token 护栏改用 total token 中位数 ---
    b_tok, c_tok = b["total_tokens_median"], c["total_tokens_median"]
    tok_limit = b_tok * (1 + TOKEN_GUARDRAIL)
    guards.append(
        guardrail(
            "total_tokens_median_up_le_15pct",
            "pass" if (c_tok <= tok_limit + EPS) else "fail",
            (
                f"total token 中位数: 候选 {c_tok:.0f} vs 基线 {b_tok:.0f}"
                f"（增幅 {rate(c_tok - b_tok, b_tok):.2%}，护栏 ≤15%）"
            ),
            source="paired rows (script)",
            baseline=b_tok,
            candidate=c_tok,
            limit=tok_limit,
            threshold=TOKEN_GUARDRAIL,
            completion_tokens_median={
                "baseline": b["completion_tokens_median"],
                "candidate": c["completion_tokens_median"],
                "note": "completion 中位数单列披露，不参与该护栏判定",
            },
        )
    )

    # --- 延迟护栏 ---
    b_p95, c_p95 = b["latency_p95"], c["latency_p95"]
    lat_limit = b_p95 * (1 + LATENCY_GUARDRAIL)
    guards.append(
        guardrail(
            "latency_p95_up_le_15pct",
            "pass" if (c_p95 <= lat_limit + EPS) else "fail",
            (
                f"p95 延迟: 候选 {c_p95:.0f}ms vs 基线 {b_p95:.0f}ms"
                f"（增幅 {rate(c_p95 - b_p95, b_p95):.2%}，护栏 ≤15%）"
            ),
            source="paired rows (script)",
            baseline=b_p95,
            candidate=c_p95,
            limit=lat_limit,
            threshold=LATENCY_GUARDRAIL,
        )
    )

    # --- R1：引用准确率护栏（逐行 metrics.ref_hit / ref_subset / ref_strict） ---
    guards.append(citation_accuracy_guardrail(paired))

    # --- F6：引用可回查率（**补充**披露，不能替代引用准确率护栏） ---
    b_res, c_res = b["citation_resolvable_rate"], c["citation_resolvable_rate"]
    guards.append(
        guardrail(
            "citation_resolvable_rate_not_down",
            "pass" if (c_res >= b_res - EPS) else "fail",
            f"引用可回查率（resolved|drifted / 引用总数）: 候选 {c_res:.4f} vs 基线 {b_res:.4f}（不得下降）",
            source="paired rows (script)",
            role="supplementary",
            baseline=b_res,
            candidate=c_res,
            note=(
                "**补充指标**：可回查率只说明引用串能解析回原文，不说明引用**打中了 GT**；"
                "引用准确率护栏（citation_accuracy_ref_strict_not_down）才是预注册硬门，"
                "本项不能替代它。"
            ),
        )
    )

    guards.extend(official_rate_guardrails(base_doc, cand_doc, paired.get("ipu_breakdown")))
    guards.extend(per_class_recall_guardrails(base_doc, cand_doc))
    return guards


def reconcile_with_official(
    paired: dict,
    base_doc: dict,
    cand_doc: dict,
    family: dict[str, str],
) -> dict:
    """R4：脚本侧口径 vs 官方 export-gate-metrics v3 的**对账**。

    脚本侧的 GT / 在场未用现在用与官方逐条等价的匹配口径（锚点级严格匹配 +
    仅含参与 alias/duplicate 关系的 path 的家族映射），因此两者应当**逐项相等**；
    不等就说明脚本侧口径漂了，必须暴露而不是并排展示两个数。

    B5 在官方指标里没有对应项 → 明确标注「无官方对应指标」，只说明它的 GT 基座
    已与官方 GT 对齐。
    """
    arms = {}
    all_match = True
    for arm, doc in (("baseline", base_doc), ("candidate", cand_doc)):
        official_gt = doc.get("gt") or {}
        official_ipu = doc.get("in_place_unused") or {}
        script_ipu = (paired.get("ipu_breakdown") or {}).get(arm) or {}
        arm_level = (paired.get("arm_level") or {}).get(arm) or {}
        script_gt = {
            "num": arm_level.get("gt"),
            "den": official_gt.get("den"),
        }
        # 官方 GT 分母 = 有 expect_refs 的标签题数（标签固定）。
        gt_matches = script_gt["num"] == official_gt.get("num")
        ipu_matches = script_ipu.get("violations") == official_ipu.get("num")
        if not (gt_matches and ipu_matches):
            all_match = False
        arms[arm] = {
            "gt": {
                "script": script_gt,
                "official": {"num": official_gt.get("num"), "den": official_gt.get("den")},
                "matches": gt_matches,
                "note": "脚本 GT = 有 expect_refs 的题里 evidence_refs 命中期望引用的题数（官方口径）。",
            },
            "in_place_unused": {
                "script_violations": script_ipu.get("violations"),
                "script_denominator": script_ipu.get("denominator_rows"),
                "official": {"num": official_ipu.get("num"), "den": official_ipu.get("den")},
                "matches": ipu_matches,
                "composition": {
                    "empty_answer": script_ipu.get("violations_empty_answer"),
                    "truncated": script_ipu.get("violations_truncated"),
                    "true_nonempty_unused": script_ipu.get("true_nonempty_unused"),
                },
                "note": (
                    "脚本在场未用分子 = 官方 in_place_unused 分子（同一 fail-closed 口径："
                    "GT 在场但 citations 没命中任何 GT，含空答案/截断行）。"
                ),
            },
        }
    return {
        "family_map": {
            "paths_in_family_map": len(family),
            "source": "bench.db relations(alias|duplicate) → 按 path 的连通分量（根=字典序最小 path）",
            "semantics": (
                "与官方 bench.LoadFamily 等价：**只有参与 alias/duplicate 关系的 path 进表**；"
                "家族命中 = 严格锚点级匹配失败后，两端 path 同族。早期脚本版本把全部 path 进表，"
                "导致「同 doc 不同锚点」被误判成家族命中，脚本侧 GT / 在场未用因此与官方不一致（R4 已修）。"
            ),
        },
        "arms": arms,
        "all_metrics_reconcile": all_match,
        "b5": {
            "official_counterpart": None,
            "note": (
                "官方 export-gate-metrics v3 **没有 B5 指标** → B5 只能在脚本侧算。"
                "其 GT 基座（哪些题 GT 在场）已与官方 GT 对账一致，因此 B5 的分母与官方 GT 同源；"
                "但 B5 本身是脚本自定义指标（GT 在场 + 引用了 GT + 仍被判错），不是官方口径。"
            ),
        },
        "disclosure": (
            "R4：脚本侧 family / GT / 在场未用的口径已与官方逐条等价，并对账结果逐项列出；"
            "若出现不一致（all_metrics_reconcile=false），说明脚本口径漂移，报告不得据此下结论。"
        ),
    }


def additional_findings(coverage: dict, paired: dict, compliance: dict) -> list[dict]:
    """契约未列为硬门、但必须披露的发现（空答案/截断、格式合规率、口径差异等）。"""
    findings: list[dict] = []
    for arm in ("baseline", "candidate"):
        cov = coverage[arm]
        findings.append(
            {
                "name": f"{arm}_output_integrity",
                "severity": "info",
                "detail": (
                    f"{arm} 臂：finish_reason=length {cov['truncated_rows_length_finish']} 行、"
                    f"空答案 {cov['empty_answer_rows']} 行、缺 judge {cov['judge_missing_rows']} 行、"
                    f"网关/运行错误 {cov['gateway_error_rows']} 行（题集 {cov['label_questions']} 题）"
                ),
                "baseline_reference": {
                    "truncated": coverage["baseline"]["truncated_rows_length_finish"],
                    "empty_answer": coverage["baseline"]["empty_answer_rows"],
                    "judge_missing": coverage["baseline"]["judge_missing_rows"],
                },
            }
        )
    cand_comp = compliance["candidate"]
    findings.append(
        {
            "name": "candidate_three_part_format_compliance",
            "severity": "info",
            "detail": (
                f"gen-v3 三段格式合规率 {cand_comp['three_part_compliance_rate']:.4f}"
                f"（{cand_comp['rows_with_all_three_markers']}/{cand_comp['rows_with_answer']} 非空答案行含 ①②③）；"
                f"仅 ①② 齐全 {cand_comp['first_two_markers_rate']:.4f}。披露项，不是预注册硬门。"
            ),
        }
    )
    findings.append(
        {
            "name": "candidate_ledger_line_count_compliance",
            "severity": "info",
            "detail": (
                f"gen-v3 ledger 行数一致性（R7）：{cand_comp['rows_with_ledger_section']} 行有 ① 段，"
                f"其中 {cand_comp['ledger_entry_count_matches_evidence_rows']} 行的 ledger 条目数 == 证据包条数"
                f"（一致率 {cand_comp['ledger_entry_count_match_rate_over_ledger_rows']:.4f}）；"
                f"序号完整覆盖 1..N 的 {cand_comp['ledger_index_coverage_complete']} 行"
                f"（{cand_comp['ledger_index_coverage_rate_over_ledger_rows']:.4f}）。"
                f"另有 {cand_comp['rows_with_answer_but_no_ledger_section']} 行有答案但完全没有 ① 段。"
                "披露项，不是预注册硬门。"
            ),
        }
    )
    findings.append(
        {
            "name": "paired_subset_selection_effect",
            "severity": "info",
            "detail": (
                f"配对可比子集 {paired['valid_pairs']} 题（候选臂空答案/缺 judge 的行不可判，整对剔除，"
                "口径是 **post-hoc / 事后探索性**，非预注册）。"
                "为避免子集选择效应被误读，B5 主判据改用**配对逐题差分**（paired.b5_paired_diff）；"
                "单臂全量率（paired.arm_level）保留但标注为「被各臂空答案/截断稀释、不可并列、"
                "不参与判定」。"
            ),
        }
    )
    diff = paired.get("b5_paired_diff") or {}
    findings.append(
        {
            "name": "b5_paired_per_question_diff",
            "severity": "info",
            "detail": (
                f"B5 配对逐题差分（R2）：candidate-only {diff.get('candidate_only_b5')} 行 vs "
                f"baseline-only {diff.get('baseline_only_b5')} 行（净 {diff.get('net_diff_rows')} 行 / "
                f"{diff.get('pairs')} 对 = {diff.get('net_diff_rate_on_pairs', 0) * 100:+.2f}pp）"
                f"；两臂同时判 B5 {diff.get('both_b5')} 行、都不判 {diff.get('neither_b5')} 行。"
                "这是 B5 的主判据（两臂同题、分母相同）。"
            ),
        }
    )
    ipu = (paired.get("ipu_breakdown") or {}).get("candidate") or {}
    findings.append(
        {
            "name": "official_in_place_unused_composition",
            "severity": "info",
            "detail": (
                f"官方 in_place_unused 分子构成（R3）：候选 {ipu.get('violations')} 行 = "
                f"空答案 {ipu.get('violations_empty_answer')} 行 + 截断 {ipu.get('violations_truncated')} 行"
                f"（重叠 {ipu.get('violations_empty_and_truncated')} 行）+ "
                f"**真实非空未用 {ipu.get('true_nonempty_unused')} 行**；"
                f"基线 {((paired.get('ipu_breakdown') or {}).get('baseline') or {}).get('violations')} 行。"
                "官方口径（fail-closed，含空答案）是判负依据，成分拆解只用于解释，不让候选臂"
                "用「不出答案」豁免护栏。"
            ),
        }
    )
    return findings


def not_measured_items(base_doc: dict, cand_doc: dict) -> list[dict]:
    """F6 + R8：归档无数据的护栏项明确标注「未测」，不静默当成 0%。

    R8：这两项是 BUILD-CONTRACT-GEN-V3 §5 **预注册的必测护栏**（答案支撑度、
    current/stale 表述不得下降），因此标注为 `required=True`：**未测时禁止
    verdict=pass**（判 fail 或 inconclusive），不得 fail-open。
    """
    items: list[dict] = []
    b_cur = base_doc.get("current_recall") or {}
    c_cur = cand_doc.get("current_recall") or {}
    b_na = not b_cur.get("den")
    c_na = not c_cur.get("den")
    if b_na or c_na:
        items.append(
            {
                "name": "current_stale_not_down",
                "status": "not_measured",
                "required": True,
                "blocking_for_pass": True,
                "detail": (
                    "current/stale 表述护栏未测：官方 current_recall 无真值"
                    f"（基线 {b_cur.get('num')}/{b_cur.get('den')}，候选 {c_cur.get('num')}/{c_cur.get('den')}，"
                    "题集缺 gov.current_doc_refs），不是 0%。"
                    "该项是 §5 预注册必测护栏 → 未测即**禁止判 pass**（R8）。"
                ),
                "source": "official export-gate-metrics v3 (current_recall)",
                "baseline": {"num": b_cur.get("num"), "den": b_cur.get("den")},
                "candidate": {"num": c_cur.get("num"), "den": c_cur.get("den")},
            }
        )
    items.append(
        {
            "name": "answer_support_not_down",
            "status": "not_measured",
            "required": True,
            "blocking_for_pass": True,
            "detail": (
                "答案支撑度护栏未测：205 题归档里没有答案支撑标注（官方 export-gate-metrics v3 不产出该指标，"
                "gov-bench-v2/反馈场景才有），本轮无法判定，未按 0% 计入。"
                "该项是 §5 预注册必测护栏 → 未测即**禁止判 pass**（R8）。"
            ),
            "source": "not present in the 205-question archive",
        }
    )
    return items


# --------------------------------------------------------------------------- #
# 判定
# --------------------------------------------------------------------------- #
def validity_block(paired: dict, coverage: dict) -> dict:
    """F8 + R5：运行有效性。

    canonical 定义：**基础设施事故 = LLM 网关事故**（结果行 error 字段：连接中断 / HTTP 5xx）
    加上 judge 调用失败。这与《失败归因-2026-11-29》的口径一致（「32 行网关事故 =
    LLM 网关连接中断」，重跑后「事故行 38→0」）。

    空答案/截断（finish_reason=length、completion 打到上限）**不算**网关事故：
    它是候选臂自身的产出缺陷，把它算成基础设施事故等于让候选臂用「不出答案」豁免护栏。
    该口径下空答案率单独披露，并给出「宽口径」（把空答案也算网关事故）的对照结论。

    R5：合同 §4 只预注册了**阈值**（「有效配对 < 150 或网关事故 > 5% → 运行无效」），
    没有预注册「网关事故」这个词的**操作化定义**；本报告采用的窄口径是看到候选臂
    空答案分布之后才定的 → 明确标为 **post-hoc / 事后探索性**，不称预注册。
    宽口径（空答案也算事故）的**有效性结论**一并给出：宽口径下运行无效 → 按合同
    应「重跑不判」，不得据此宣称本报告的判负结论在宽口径下同样成立。
    """
    arms = {}
    for arm in ("baseline", "candidate"):
        cov = coverage[arm]
        narrow = cov["gateway_error_rate"]
        wide = rate(cov["gateway_error_rows"] + cov["empty_answer_rows"], cov["label_questions"])
        arms[arm] = {
            "gateway_error_rows": cov["gateway_error_rows"],
            "gateway_error_rate": narrow,
            "gateway_error_rate_exceeded": narrow > GATEWAY_ERROR_LIMIT + EPS,
            "no_answer_rows": cov["empty_answer_rows"],
            "no_answer_rate": wide,
            "no_answer_rate_exceeded": wide > GATEWAY_ERROR_LIMIT + EPS,
        }
    reasons: list[str] = []
    if paired["valid_pairs"] < MIN_VALID_PAIRS:
        reasons.append(f"valid_pairs_lt_{MIN_VALID_PAIRS}")
    for arm, data in arms.items():
        if data["gateway_error_rate_exceeded"]:
            reasons.append(f"{arm}_gateway_error_rate_gt_{int(GATEWAY_ERROR_LIMIT * 100)}pct")
    wide_reasons = [
        f"{arm}_no_answer_rate_gt_{int(GATEWAY_ERROR_LIMIT * 100)}pct"
        for arm, data in arms.items()
        if data["no_answer_rate_exceeded"]
    ]
    wide_valid = not wide_reasons and paired["valid_pairs"] >= MIN_VALID_PAIRS
    return {
        "rule": (
            f"BUILD-CONTRACT-GEN-V3 §4：有效配对 < {MIN_VALID_PAIRS} 或网关事故 > "
            f"{int(GATEWAY_ERROR_LIMIT * 100)}% → 运行无效（重跑不判）。"
        ),
        "preregistered_rule": (
            f"§4 预注册的**阈值**：有效配对 < {MIN_VALID_PAIRS} 或网关事故 > "
            f"{int(GATEWAY_ERROR_LIMIT * 100)}% → 运行无效（重跑不判）。"
        ),
        "definition_status": "post_hoc_exploratory",
        "canonical_definition": (
            "**post-hoc / 事后探索性口径（非预注册）**：网关事故 = 结果行 error（LLM 网关连接中断 / HTTP 5xx）"
            "或 judge 调用失败。空答案与截断（finish_reason=length，completion 打到上限）属候选臂产出缺陷，"
            "不计入网关事故，但单独披露并直接参与判负。"
        ),
        "post_hoc_note": (
            "R5：合同 §4 只预注册了阈值，没有预注册「网关事故」的操作化定义；本窄口径是在看到候选臂"
            "空答案/截断分布（Mode A 19/27、Mode B 13/11）之后才固定的，因此**不称预注册**，"
            "其判定结果只能作探索性解读；宽口径结论见 wide_definition_crosscheck。"
        ),
        "valid_pairs": paired["valid_pairs"],
        "min_valid_pairs": MIN_VALID_PAIRS,
        "threshold": GATEWAY_ERROR_LIMIT,
        "arms": arms,
        "run_valid": not reasons,
        "validity_reasons": reasons,
        "wide_definition_crosscheck": {
            "definition": "若把空答案（含截断）也算作网关事故（仓库 2025-11-30 gen-v3 beta 报告的宽口径）",
            "exceeded_arms": wide_reasons,
            "run_valid_under_wide_definition": wide_valid,
            "validity_conclusion": (
                "该宽口径下本次运行**无效**（候选臂空答案率 > 5%），按合同 §4 应「重跑不判」——"
                "本报告的判负结论**不**在该宽口径下成立（宽口径下没有可判的运行）。"
                if not wide_valid
                else "该宽口径下本次运行仍有效。"
            ),
            "verdict_under_wide_definition": "invalid" if not wide_valid else "same_as_primary",
            "consequence": (
                "主判定按窄口径（post-hoc）给出；宽口径的**有效性结论**为"
                + ("「无效 → 重跑不判」" if not wide_valid else "「有效」")
                + "。两种口径的差异是口径敏感性的披露，不用于把主判定洗成「两种口径都判负」。"
            ),
        },
    }


def decision(paired: dict, guards: list[dict], not_measured: list[dict], validity: dict) -> dict:
    reasons: list[str] = []
    validity_reasons = list(validity.get("validity_reasons") or [])

    if not (
        paired["judge_wins"] >= 2 * paired["judge_losses"] and paired["judge_net"] >= 15
    ):
        reasons.append("judge_primary_not_met")
    if not (
        paired["facts_wins"] >= 2 * paired["facts_losses"] and paired["facts_net"] >= 15
    ):
        reasons.append("facts_primary_not_met")
    for g in guards:
        if g["status"] == "fail":
            reasons.append(g["name"])
    for item in not_measured:
        if item["status"] == "fail":
            reasons.append(item["name"])

    # R8：预注册必测护栏未测 → 禁止 fail-open（不得判 pass）。
    # 注意：未测**不是**失败项，因此不并入 reasons 的失败判定，只单独记账；
    # 若同时存在失败项 → 判 fail；若没有失败项 → 判 inconclusive（不能判 pass）。
    required_unmeasured = [
        i["name"]
        for i in not_measured
        if i.get("required") and i.get("status") != "measured"
    ]
    failure_reasons = list(reasons)

    if validity_reasons:
        verdict = "invalid"
    elif failure_reasons:
        verdict = "fail"
    elif required_unmeasured:
        # 没有失败项，但必测护栏未测 → 不能说「通过」，只能说「无法判定」。
        verdict = "inconclusive"
    else:
        verdict = "pass"
    for name in required_unmeasured:
        reason = f"required_guard_not_measured:{name}"
        if reason not in reasons:
            reasons.append(reason)
    return {
        "verdict": verdict,
        "reasons": reasons,
        "failure_reasons": failure_reasons,
        "run_valid": not validity_reasons,
        "validity_reasons": validity_reasons,
        "validity": validity,
        "required_guards_not_measured": required_unmeasured,
        "pass_blocked_by_unmeasured_guards": bool(required_unmeasured),
        "verdict_rule": (
            "verdict = invalid（运行无效：有效配对 < 150 或网关事故 > 5%）"
            " → fail（任一主判据未达标或任一护栏破）"
            " → inconclusive（无失败项，但有**预注册必测护栏未测**，R8 禁止判 pass）"
            " → pass。"
        ),
        "primary": {
            "judge": {
                "wins": paired["judge_wins"],
                "losses": paired["judge_losses"],
                "ties": paired["judge_ties"],
                "net": paired["judge_net"],
                "requirement": "赢:输 ≥ 2:1 且净赢 ≥ +15",
                "met": "judge_primary_not_met" not in failure_reasons,
            },
            "facts": {
                "wins": paired["facts_wins"],
                "losses": paired["facts_losses"],
                "ties": paired["facts_ties"],
                "net": paired["facts_net"],
                "requirement": "赢:输 ≥ 2:1 且净赢 ≥ +15",
                "met": "facts_primary_not_met" not in failure_reasons,
            },
        },
        "guardrails": list(guards),
        "not_measured": [
            {
                "name": i["name"],
                "status": i["status"],
                "required": bool(i.get("required")),
                "blocking_for_pass": bool(i.get("blocking_for_pass")),
                "detail": i["detail"],
            }
            for i in not_measured
        ],
    }


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="gen-v2 vs gen-v3 预注册配对分析")
    ap.add_argument("--mode", choices=["modeA", "modeB"], required=True)
    ap.add_argument("--baseline", type=Path, required=True, help="基线（gen-v2）结果 JSONL")
    ap.add_argument("--candidate", type=Path, required=True, help="候选（gen-v3）结果 JSONL")
    ap.add_argument(
        "--baseline-metrics",
        type=Path,
        required=True,
        help="基线官方 export-gate-metrics v3 JSON",
    )
    ap.add_argument(
        "--candidate-metrics",
        type=Path,
        required=True,
        help="候选官方 export-gate-metrics v3 JSON",
    )
    ap.add_argument("--questions", type=Path, default=ROOT / "bench-questions/bench-questions-v0.jsonl")
    ap.add_argument("--family-db", type=Path, default=ROOT / "bench.db")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--baseline-prompt-version", default="gen-v2")
    ap.add_argument("--candidate-prompt-version", default="gen-v3")
    return ap.parse_args(argv)


def run(argv: list[str] | None = None) -> dict:
    args = parse_args(argv)
    questions = {q["id"]: q for q in load_jsonl(args.questions)}
    family = load_family(args.family_db)

    baseline_rows = load_jsonl(args.baseline)
    candidate_rows = load_jsonl(args.candidate)

    base_doc = load_gate_metrics(args.baseline_metrics)
    cand_doc = load_gate_metrics(args.candidate_metrics)

    # F9：作废运行不参与判定。
    check_not_invalid_run("baseline", args.baseline, base_doc)
    check_not_invalid_run("candidate", args.candidate, cand_doc)

    # F7：prompt_version 校验（先于同源核对，版本溯源是更基础的拒绝理由）。
    base_pv = check_prompt_versions(
        baseline_rows, "baseline", {args.baseline_prompt_version}, allow_legacy=True
    )
    cand_pv = check_prompt_versions(
        candidate_rows, "candidate", {args.candidate_prompt_version}, allow_legacy=False
    )

    # F4 / F9：结果文件与 metrics 必须同源。
    check_results_match_metrics("baseline", args.baseline, baseline_rows, base_doc)
    check_results_match_metrics("candidate", args.candidate, candidate_rows, cand_doc)

    base_meta = metrics_run_meta(base_doc)
    cand_meta = metrics_run_meta(cand_doc)
    if base_meta.get("prompt_version") != args.baseline_prompt_version:
        raise AnalysisError(
            f"基线 metrics 声明 prompt_version={base_meta.get('prompt_version')!r}，"
            f"与期望 {args.baseline_prompt_version!r} 不一致"
        )
    if cand_meta.get("prompt_version") != args.candidate_prompt_version:
        raise AnalysisError(
            f"候选 metrics 声明 prompt_version={cand_meta.get('prompt_version')!r}，"
            f"与期望 {args.candidate_prompt_version!r} 不一致"
        )

    label_qids = set(questions)
    coverage = {
        "label_questions": len(label_qids),
        "baseline": arm_coverage(baseline_rows, label_qids),
        "candidate": arm_coverage(candidate_rows, label_qids),
    }

    paired, _ = compare(baseline_rows, candidate_rows, questions, family)

    base_gate = gate_metric_view(base_doc)
    cand_gate = gate_metric_view(cand_doc)

    guards = build_guardrails(paired, base_doc, cand_doc)
    not_measured = not_measured_items(base_doc, cand_doc)
    validity = validity_block(paired, coverage)

    b_rows = {r.get("qid"): r for r in baseline_rows}
    c_rows = {r.get("qid"): r for r in candidate_rows}
    compliance = {
        "baseline": format_compliance(list(b_rows.values())),
        "candidate": format_compliance(list(c_rows.values())),
    }

    decision_block = decision(paired, guards, not_measured, validity)

    # R4：脚本侧与官方的口径对账（脚本自算 GT / 在场未用 vs 官方 export-gate-metrics v3）。
    reconciliation = reconcile_with_official(paired, base_doc, cand_doc, family)
    if not reconciliation.get("all_metrics_reconcile", True):
        # 口径漂移 → fail-closed：报告不得据此下结论。
        decision_block["reasons"].append("script_official_metric_mismatch")
        decision_block["verdict"] = (
            "invalid" if decision_block["verdict"] == "pass" else decision_block["verdict"]
        )
        decision_block["script_official_metric_mismatch"] = True

    # 分母一致性（label-fixed）：两臂分母不一致 → fail-closed。
    denom_mismatch = []
    b_den = (base_doc.get("class_report") or {}).get("label_metric_denominators") or {}
    c_den = (cand_doc.get("class_report") or {}).get("label_metric_denominators") or {}
    for key in sorted(set(b_den) | set(c_den)):
        if b_den.get(key) != c_den.get(key):
            denom_mismatch.append(f"{key}: {b_den.get(key)} vs {c_den.get(key)}")
    if denom_mismatch:
        decision_block["reasons"].append("gate_label_denominator_mismatch")
        decision_block["verdict"] = "invalid" if decision_block["verdict"] == "pass" else decision_block["verdict"]

    report = {
        "schema": "qaq-gen-v3-pairwise-report-v2",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": args.mode,
        "contract": "BUILD-CONTRACT-GEN-V3.md §4/§5",
        "review_fixes": {
            "round": "gen-v3 分析复审 R1–R8",
            "R1": "新增引用准确率护栏（逐行 metrics.ref_hit/ref_subset/ref_strict，全量 + 配对两个口径；候选下降即 fail）；引用可回查率降级为补充披露。",
            "R2": "B5 主判据改为配对逐题差分（candidate-only vs baseline-only）；单臂全量率标注为被空答案/截断稀释、不参与判定、不并列误导。",
            "R3": "official_in_place_unused 判破时交叉标注空答案/截断行数量与真实非空未用数。",
            "R4": "脚本侧 family/GT/在场未用改为与官方逐条等价（锚点级严格匹配 + 仅含参与 alias/duplicate 关系的 path 的家族映射），并给出与官方指标的对账块；IPU 以官方口径为准。",
            "R5": "配对剔除口径与「网关事故」窄口径明确标为 post-hoc / 事后探索性（不称预注册），并给出宽口径（空答案也算事故）的有效性结论。",
            "R6": "作废运行目录 invalid-old-binary/analysis-modeA.json 修正陈旧 candidate_path 并加显式作废说明（本次改动落在该分析产物与同目录 README，非生产代码/非原始结果）。",
            "R7": "格式合规率增加 ledger 行数 == 证据包条数的一致性检查与序号覆盖检查（不只测 ①②③ 字符）。",
            "R8": "not_measured 的答案支撑 / current-stale 标为预注册必测护栏；未测时禁止 verdict=pass（判 fail 或 inconclusive），不 fail-open。",
        },
        "inputs": {
            "baseline_results": rel_path(args.baseline),
            "candidate_results": rel_path(args.candidate),
            "baseline_metrics": rel_path(args.baseline_metrics),
            "candidate_metrics": rel_path(args.candidate_metrics),
            "questions": rel_path(args.questions),
            "family_db": rel_path(args.family_db),
            "sha256": {
                "baseline_results": sha256_of(args.baseline) if args.baseline.exists() else None,
                "candidate_results": sha256_of(args.candidate) if args.candidate.exists() else None,
                "baseline_metrics": sha256_of(args.baseline_metrics) if args.baseline_metrics.exists() else None,
                "candidate_metrics": sha256_of(args.candidate_metrics) if args.candidate_metrics.exists() else None,
                "questions": sha256_of(args.questions) if args.questions.exists() else None,
            },
        },
        "provenance": {
            "baseline": provenance_block(base_doc, args.baseline, baseline_rows, "baseline", base_pv),
            "candidate": provenance_block(cand_doc, args.candidate, candidate_rows, "candidate", cand_pv),
            "cross_arm": cross_arm_provenance(
                provenance_block(base_doc, args.baseline, baseline_rows, "baseline", base_pv),
                provenance_block(cand_doc, args.candidate, candidate_rows, "candidate", cand_pv),
            ),
            "invalid_runs_excluded": list(INVALID_RUN_MARKERS),
            "notes": [
                "F9：报告路径指向本次实际运行的结果文件，并与官方 metrics 的 source_path/run_id 交叉核对；"
                "invalid-old-binary 等作废运行不参与判定（读取时直接拒绝）。",
                "F10：config hash 是导出时的当前配置哈希，历史运行当时的配置未被独立验证（见 provenance.*.config）。",
                "F7：candidate 每行 prompt_version 必须为 gen-v3；baseline 允许 gen-v2 或旧归档空值，空值已披露。",
                "R4：脚本侧 family 映射与官方同源（同一 bench.db，同一 alias/duplicate 连通分量口径），"
                "详见 official_metric_reconciliation。",
            ],
        },
        "coverage": coverage,
        "paired": paired,
        "official_metric_reconciliation": reconciliation,
        "official_gate_metrics": {
            "baseline": base_gate,
            "candidate": cand_gate,
            "label_denominator_mismatch": denom_mismatch,
            "note": (
                "gate 指标全部取自官方 export-gate-metrics v3 JSON（脚本不自算）；"
                "脚本只负责 judge/facts 配对、B5 配对逐题差分、引用准确率、"
                "在场未用的官方口径成分拆解与三段/ledger 格式合规率。"
            ),
        },
        "format_compliance": compliance,
        "additional_findings": additional_findings(coverage, paired, compliance),
        "disclosure": {
            "baseline": {
                "truncated_rows_length_finish": coverage["baseline"]["truncated_rows_length_finish"],
                "empty_answer_rows": coverage["baseline"]["empty_answer_rows"],
                "rows_without_usable_judge": coverage["baseline"]["rows_without_usable_judge"],
                "judge_missing_rows": coverage["baseline"]["judge_missing_rows"],
            },
            "candidate": {
                "truncated_rows_length_finish": coverage["candidate"]["truncated_rows_length_finish"],
                "empty_answer_rows": coverage["candidate"]["empty_answer_rows"],
                "rows_without_usable_judge": coverage["candidate"]["rows_without_usable_judge"],
                "judge_missing_rows": coverage["candidate"]["judge_missing_rows"],
            },
            "baseline_comparison_note": (
                "截断/空答案/缺 judge 的数量与基线逐项对照见 coverage.*；候选臂的空答案与截断是自身产出缺陷，"
                "已从「在场未用（排除空答案/截断）」口径中剔除（无法证明引用缺失），但不从 judge/facts 配对中剔除"
                "（有 judge 的截断行仍是真实失败）。官方 in_place_unused 是 fail-closed 口径（含空答案），"
                "它是该护栏的主判据，成分拆解见 paired.ipu_breakdown。"
            ),
            "latency": {
                "baseline": {
                    "p50": paired["baseline"]["latency_p50"],
                    "p95": paired["baseline"]["latency_p95"],
                },
                "candidate": {
                    "p50": paired["candidate"]["latency_p50"],
                    "p95": paired["candidate"]["latency_p95"],
                },
            },
            "tokens": {
                "baseline": {
                    "prompt_median": paired["baseline"]["prompt_tokens_median"],
                    "completion_median": paired["baseline"]["completion_tokens_median"],
                    "total_median": paired["baseline"]["total_tokens_median"],
                },
                "candidate": {
                    "prompt_median": paired["candidate"]["prompt_tokens_median"],
                    "completion_median": paired["candidate"]["completion_tokens_median"],
                    "total_median": paired["candidate"]["total_tokens_median"],
                },
            },
        },
        "decision": decision_block,
    }
    return report


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    try:
        report = run(argv)
    except AnalysisError as exc:
        raise SystemExit(f"分析拒绝出报告：{exc}") from exc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["decision"], ensure_ascii=False))


if __name__ == "__main__":
    main()
