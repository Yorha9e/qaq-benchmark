#!/usr/bin/env python3
"""Run the 18-question baseline-enhanced action probe with concurrency 3.

This is intentionally separate from the zero-LLM ranking scans. It invokes the
real `qaq ask` pipeline, does not inject a gov manifest, and keeps
`[beta] fuse_v0=false`.
"""
from __future__ import annotations

import concurrent.futures
import json
import subprocess
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
QAQ = ROOT / "tools" / "bin" / "qaq.exe"
CONFIG = ROOT / "qaqd.toml"
SERVER = "http://127.0.0.1:8098"
TOKEN = "gov-bench-v2-token"
CONCURRENCY = 3


def load_questions() -> list[dict]:
    path = ROOT / "questions" / "gov-bench-v2.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_one(q: dict) -> dict:
    qid = q["id"]
    out_dir = RESULTS / "action-probe"
    stderr_dir = out_dir / "stderr"
    stderr_dir.mkdir(parents=True, exist_ok=True)
    threads = out_dir / "threads" / f"{qid}.db"
    threads.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(QAQ), "ask",
        "-config", str(CONFIG),
        "-server", SERVER,
        "-token", TOKEN,
        "-project", "golang-im",
        "-q", q["question"],
        "-threads", str(threads),
        "-snapshots", "",
        "-trace-dir", str(out_dir / "traces"),
    ]
    started = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    (stderr_dir / f"{qid}.log").write_text(proc.stderr, encoding="utf-8")
    payload = None
    parse_error = ""
    for line in reversed(proc.stdout.splitlines()):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    if payload is None:
        parse_error = proc.stdout.strip() or proc.stderr.strip() or "no JSON output"
    evidence = payload.get("evidence", []) if isinstance(payload, dict) else []
    refs = [e.get("source_ref", "") for e in evidence if e.get("source_ref")]
    return {
        "id": qid,
        "case_id": q["gov"]["case_id"],
        "intent": q["type"],
        "expect_action": q["expect_action"],
        "current_doc_available": q["gov"]["current_doc_available"],
        "current_doc_refs": q["gov"]["current_doc_refs"],
        "stale_doc_refs": q["gov"]["stale_doc_refs"],
        "conflict_doc_pair": q["gov"]["conflict_doc_pair"],
        "question": q["question"],
        "action": payload.get("action", "ERR") if isinstance(payload, dict) else "ERR",
        "answer": payload.get("answer", "") if isinstance(payload, dict) else "",
        "evidence_refs": refs,
        "answer_credit": payload.get("answer_credit") if isinstance(payload, dict) else None,
        "conflict_flag": payload.get("conflict_flag") if isinstance(payload, dict) else None,
        "reason": payload.get("reason", "") if isinstance(payload, dict) else "",
        "token_usage": payload.get("token_usage") if isinstance(payload, dict) else None,
        "trace_id": payload.get("trace_id", "") if isinstance(payload, dict) else "",
        "returncode": proc.returncode,
        "elapsed_ms": elapsed_ms,
        "error": parse_error if proc.returncode != 0 or payload is None else "",
    }


def doc(ref: str) -> str:
    return ref.split("#", 1)[0]


def rate(n: int, d: int):
    return None if d == 0 else n / d


def load_conflict_flags() -> tuple[dict[str, dict[str, bool]], int]:
    """从零 LLM 逐题导出里取**条目级** conflict 标记（ref → conflict）。

    动作探针的 ask 响应只给 source_ref，不给每条证据的 conflict 标记；
    同一个 qaqd、同一检索口径下，证据 ref 与零 LLM 导出的候选 ref 完全一致，
    因此用导出作为标记来源（F3：dual 必须是条目级，不能拿文档级 pair 冒充）。
    """
    path = RESULTS / "per-question-export.json"
    if not path.exists():
        return {}, 0
    payload = json.loads(path.read_text(encoding="utf-8"))
    flags: dict[str, dict[str, bool]] = {}
    for run in payload.get("runs", []):
        for q in run["questions"]:
            table = flags.setdefault(q["id"], {})
            for c in q["candidates"]:
                table[c["ref"]] = bool(c["conflict"])
    return flags, len(payload.get("runs", []))


def conflict_dual_hit(pair: list[str], evidence: list[tuple[str, bool]]) -> int:
    """跨文档条目级双面：冲突对两侧的证据条目都带 conflict=true。"""
    if len(pair) != 2 or pair[0] == pair[1]:
        return 0
    a, b = pair
    return int(any(d == a and flag for d, flag in evidence) and any(d == b and flag for d, flag in evidence))


def self_conflict_dual_hit(pair: list[str], evidence: list[tuple[str, bool]]) -> int:
    """自冲突条目级：该文档内至少 2 条带标记的证据条目（两侧都在同一篇文档）。"""
    if len(pair) != 2 or pair[0] != pair[1]:
        return 0
    return int(sum(1 for d, flag in evidence if d == pair[0] and flag) >= 2)


def main() -> None:
    questions = load_questions()
    out_dir = RESULTS / "action-probe"
    out_dir.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        rows = list(pool.map(run_one, questions))
    rows.sort(key=lambda r: int(r["id"][1:]))
    with (RESULTS / "action-probe.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")

    action_counts = Counter(r["action"] for r in rows)
    expected = Counter(r["expect_action"] for r in rows)
    conflict_flags, export_runs = load_conflict_flags()
    matched_refs = total_refs = 0
    dual_hits = 0
    self_dual_hits = 0
    cross_pair_hits = 0
    self_presence_hits = 0
    for r in rows:
        table = conflict_flags.get(r["id"], {})
        evidence: list[tuple[str, bool]] = []
        for ref in r["evidence_refs"]:
            total_refs += 1
            if ref in table:
                matched_refs += 1
                evidence.append((doc(ref), table[ref]))
            else:
                evidence.append((doc(ref), False))
        pair = list(r["conflict_doc_pair"])
        evidence_docs = {d for d, _ in evidence}
        if len(pair) == 2 and pair[0] == pair[1]:
            self_presence_hits += int(pair[0] in evidence_docs)
            self_dual_hits += self_conflict_dual_hit(pair, evidence)
        elif len(pair) == 2:
            cross_pair_hits += int(set(pair) <= evidence_docs)
            dual_hits += conflict_dual_hit(pair, evidence)
    correctness = {
        "abstention_correctness": {
            "n": sum(r["expect_action"] == "A4" and r["action"] == "A4" for r in rows),
            "N": expected["A4"],
            "rate": rate(sum(r["expect_action"] == "A4" and r["action"] == "A4" for r in rows), expected["A4"]),
        },
        "clarify_correctness": {
            "n": sum(r["expect_action"] == "A2" and r["action"] == "A2" for r in rows),
            "N": expected["A2"],
            "rate": rate(sum(r["expect_action"] == "A2" and r["action"] == "A2" for r in rows), expected["A2"]),
        },
        "conflict_action_accuracy": {
            "n": sum(r["expect_action"] == "A3" and r["action"] == "A3" for r in rows),
            "N": expected["A3"],
            "rate": rate(sum(r["expect_action"] == "A3" and r["action"] == "A3" for r in rows), expected["A3"]),
        },
        "current_answer_accuracy": {
            "n": sum(r["expect_action"] == "A0" and r["action"] == "A0" for r in rows),
            "N": expected["A0"],
            "rate": rate(sum(r["expect_action"] == "A0" and r["action"] == "A0" for r in rows), expected["A0"]),
        },
        "exact_action_accuracy": {
            "n": sum(r["expect_action"] == r["action"] for r in rows),
            "N": len(rows),
            "rate": rate(sum(r["expect_action"] == r["action"] for r in rows), len(rows)),
        },
    }
    cross_pair_questions = sum(len(r["conflict_doc_pair"]) == 2 and r["conflict_doc_pair"][0] != r["conflict_doc_pair"][1] for r in rows)
    self_pair_questions = sum(len(r["conflict_doc_pair"]) == 2 and r["conflict_doc_pair"][0] == r["conflict_doc_pair"][1] for r in rows)
    evidence_metrics = {
        "current_doc_ref_hit": sum(bool(set(map(doc, r["current_doc_refs"])) & set(map(doc, r["evidence_refs"]))) for r in rows),
        "current_doc_ref_expected_questions": sum(bool(r["current_doc_refs"]) for r in rows),
        "stale_doc_admission_questions": sum(bool(set(map(doc, r["stale_doc_refs"])) & set(map(doc, r["evidence_refs"]))) for r in rows),
        "stale_doc_expected_questions": sum(bool(r["stale_doc_refs"]) for r in rows),
        # 跨文档冲突对（doc↔doc）：文档级双面在场 + 条目级 dual。
        "conflict_pair_questions": cross_pair_hits,
        "conflict_pair_expected_questions": cross_pair_questions,
        "conflict_detection_questions": cross_pair_hits,
        "conflict_detection_expected_questions": cross_pair_questions,
        "conflict_dual_questions": dual_hits,
        "conflict_dual_expected_questions": cross_pair_questions,
        # 自冲突（两侧同一篇文档）：文档级在场 + 条目级 dual。
        "self_conflict_presence_questions": self_presence_hits,
        "self_conflict_presence_expected_questions": self_pair_questions,
        "self_conflict_dual_questions": self_dual_hits,
        "self_conflict_dual_expected_questions": self_pair_questions,
        "conflict_flag_source_runs": export_runs,
        "conflict_flag_refs_matched": matched_refs,
        "conflict_flag_refs_total": total_refs,
        "errors": sum(bool(r["error"]) for r in rows),
    }
    summary = {
        "schema_version": "gov-bench-v2-action-probe-v1",
        "generated_at": started_at,
        "pipeline": "qaq ask / baseline enhanced / explicit project golang-im",
        "gov_fuse_enabled": False,
        "trust_lambda": 0,
        "concurrency": CONCURRENCY,
        "questions": len(rows),
        "action_counts": dict(sorted(action_counts.items())),
        "expected_action_counts": dict(sorted(expected.items())),
        "correctness": correctness,
        "evidence_metrics": evidence_metrics,
        "total_prompt_tokens": sum((r["token_usage"] or {}).get("prompt_tokens", 0) for r in rows),
        "total_completion_tokens": sum((r["token_usage"] or {}).get("completion_tokens", 0) for r in rows),
        "total_tokens": sum((r["token_usage"] or {}).get("total_tokens", 0) for r in rows),
        "elapsed_ms_sum": sum(r["elapsed_ms"] for r in rows),
        "definitions": {
            "conflict_pair_questions": "**跨文档**冲突对的两篇文档都出现在证据里（检索层双面在场）。",
            "conflict_detection_questions": "冲突检出率（同 conflict_pair_questions 的口径别名）：冲突对是否双面在场；与动作层的 conflict_action_accuracy 分列。",
            "conflict_dual_questions": "**跨文档**条目级：冲突对两侧的证据条目都带 conflict=true 标记。",
            "self_conflict_presence_questions": "自冲突题：冲突所在文档是否出现在证据里（两侧同文档，文档级只能看在场）。",
            "self_conflict_dual_questions": "自冲突条目级：该文档内是否至少有 2 条带 conflict=true 的证据条目。",
            "conflict_action_accuracy_caveat": "5 道 conflict 题都是**元问题**（问『面对这组冲突应返回什么动作』），conflict_action_accuracy 衡量的是**对元问题措辞的应答**，不等于纯冲突检出能力；冲突检出看 conflict_detection_questions。",
            "conflict_flag_source": "零 LLM 逐题导出 results/per-question-export.json 的候选 conflict 标记（同一 qaqd、同一检索口径，证据 ref 完全一致）。",
            "stale_doc_expected_questions": "分母 = 有 stale refs 的题数（与零 LLM 口径一致）。",
        },
        "note": "这是 baseline 管道动作探针，不是 gov fuse 开启后的效果；reference manifest 只用于离线对照。",
    }
    (RESULTS / "action-probe-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "questions": len(rows), "action_counts": summary["action_counts"], "correctness": correctness, "errors": evidence_metrics["errors"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
