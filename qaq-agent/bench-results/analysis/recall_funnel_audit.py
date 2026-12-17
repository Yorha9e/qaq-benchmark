#!/usr/bin/env python3
"""Read-only recall funnel audit for four hard project_related questions.

Replays the G0 retrieval plans against the live /v1/retrieve endpoint, computes
legacy/beta qualification and credit-fuse top-k, and locates every GT document
in the funnel. No LLM calls and no production files are modified.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
QAQ = ROOT / "qaq-agent"
BASE = QAQ / "bench-results/generation-tuning/step-128k-baseline"
QUESTIONS = QAQ / "bench-questions/bench-questions-v0.jsonl"
CONFIG = QAQ / "config-bench.toml"
SERVER = "http://127.0.0.1:8096"
TOKEN = "bench-token"
TARGETS = [
    "erb_project_related_0365",
    "erb_project_related_0367",
    "erb_project_related_0379",
    "erb_project_related_0353",
]
OUT_JSON = QAQ / "bench-results/analysis/recall-funnel-audit-2026-12-04-v2.json"
OUT_MD = QAQ / "bench-results/analysis/recall-funnel-audit-2026-12-04-v2.md"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def retrieve(query: str, project: str | None = None, k: int = 20) -> dict[str, Any]:
    payload: dict[str, Any] = {"query": query, "k": k}
    if project:
        payload["filter"] = {"project_id": project}
    req = urllib.request.Request(
        SERVER + "/v1/retrieve",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def doc_of(ref: str) -> str:
    return ref.split("#", 1)[0]


def fresh_for(status: str) -> float:
    return {"active": 1.0, "pending": 0.6, "historical": 0.25, "deprecated": 0.0}.get(status, 0.6)


def anchor_for(state: str) -> float:
    return {"resolved": 1.0, "drifted": 0.6, "unknown": 0.6, "unresolved": 0.0}.get(state, 0.0)


def scope_fit(scope: str, projects: list[str]) -> float:
    if scope == "global":
        return 0.7
    for p in projects:
        if scope == f"project:{p}":
            return 1.0
    return 0.4


def clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def normalize_sims(sims: list[float]) -> list[float]:
    if not sims:
        return []
    lo, hi = min(sims), max(sims)
    if hi - lo < 1e-12:
        return [0.5] * len(sims)
    return [(x - lo) / (hi - lo) for x in sims]


def compute_fuse_topk(
    hits: list[dict[str, Any]],
    projects: list[str],
    cfg: dict[str, Any],
    gate: str,
    budget: int,
) -> dict[str, Any]:
    min_sim = float(cfg["retrieval"]["min_sim"])
    w = cfg["credit"]["weights"]
    penalty = float(cfg["credit"]["penalty"]["conflict"])
    alpha = float(cfg["credit"]["fusion"]["alpha_sim"])
    beta = float(cfg["credit"]["fusion"]["beta_credit"])
    admitted: list[dict[str, Any]] = []
    dropped_status = 0
    dropped_gate = 0
    for h in hits:
        meta = h["meta"]
        if meta.get("status") == "deprecated" or meta.get("anchor_state") == "unresolved":
            dropped_status += 1
            continue
        qualified = bool(meta.get("qualified")) if gate == "beta" else float(h.get("sim", 0.0)) >= min_sim
        if not qualified:
            dropped_gate += 1
            continue
        ev_credit = clip(
            float(w["fresh"]) * fresh_for(meta.get("status", ""))
            + float(w["auth"]) * float(meta.get("auth", 0.5))
            + float(w["scope"]) * scope_fit(meta.get("scope", ""), projects)
            + float(w["anchor"]) * anchor_for(meta.get("anchor_state", ""))
            - penalty * (1.0 if meta.get("conflict") else 0.0)
        )
        admitted.append({"hit": h, "credit": ev_credit})
    norms = normalize_sims([float(x["hit"].get("sim", 0.0)) for x in admitted])
    for x, norm in zip(admitted, norms):
        x["norm_sim"] = norm
        x["fuse"] = alpha * norm + beta * x["credit"]
    admitted.sort(key=lambda x: (-x["fuse"], x["hit"]["meta"]["source_ref"]))
    top = admitted[:budget]
    return {
        "gate": gate,
        "budget": budget,
        "dropped_status": dropped_status,
        "dropped_gate": dropped_gate,
        "admitted": len(admitted),
        "topk": [
            {
                "rank": i + 1,
                "source_ref": x["hit"]["meta"]["source_ref"],
                "doc": doc_of(x["hit"]["meta"]["source_ref"]),
                "sim": x["hit"].get("sim"),
                "norm_sim": x["norm_sim"],
                "credit": x["credit"],
                "fuse": x["fuse"],
                "matched_by": x["hit"]["meta"].get("matched_by", []),
                "qualified": x["hit"]["meta"].get("qualified"),
            }
            for i, x in enumerate(top)
        ],
    }


def merge_hits(responses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for resp in responses:
        for h in resp.get("hits", []):
            ref = h["meta"]["source_ref"]
            if ref in seen:
                continue
            seen.add(ref)
            merged.append(h)
    return merged


def main() -> None:
    if OUT_JSON.exists() or OUT_MD.exists():
        raise SystemExit(f"refusing to overwrite existing audit outputs: {OUT_JSON} / {OUT_MD}")
    cfg = tomllib.loads(CONFIG.read_text(encoding="utf-8"))
    questions = {q["id"]: q for q in load_jsonl(QUESTIONS)}
    results = {
        mode: {r["qid"]: r for r in load_jsonl(BASE / f"full-enhanced-mode{mode}-r1-final.jsonl")}
        for mode in ["A", "B"]
    }
    con = sqlite3.connect(f"file:{QAQ / 'bench.db'}?mode=ro", uri=True)
    corpus_chunks = con.execute("select count(*) from chunks").fetchone()[0]
    con.close()

    audit: dict[str, Any] = {
        "schema_version": "qaq-recall-funnel-audit-v1",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "inputs": {
            "questions": str(QUESTIONS.relative_to(ROOT)),
            "questions_sha256": sha256(QUESTIONS),
            "config": str(CONFIG.relative_to(ROOT)),
            "config_sha256": sha256(CONFIG),
            "baseline_mode_a": str((BASE / "full-enhanced-modeA-r1-final.jsonl").relative_to(ROOT)),
            "baseline_mode_a_sha256": sha256(BASE / "full-enhanced-modeA-r1-final.jsonl"),
            "baseline_mode_b": str((BASE / "full-enhanced-modeB-r1-final.jsonl").relative_to(ROOT)),
            "baseline_mode_b_sha256": sha256(BASE / "full-enhanced-modeB-r1-final.jsonl"),
            "corpus_db": "qaq-agent/bench.db",
            "corpus_chunks": corpus_chunks,
            "server": SERVER,
            "token_identity": "bench-runner",
            "llm_calls": 0,
        },
        "config": {
            "top_k": cfg["retrieval"]["top_k"],
            "context_budget": cfg["retrieval"]["context_budget"],
            "min_sim": cfg["retrieval"]["min_sim"],
            "per_channel_k": cfg["recall"]["per_channel_k"],
            "pool_cap": cfg["recall"]["pool_cap"],
            "rrf_k": cfg["recall"]["rrf_k"],
            "bm25_qualified_rank": cfg["recall"]["bm25_qualified_rank"],
            "bm25_theta": cfg["recall"]["bm25_theta"],
        },
        "rows": [],
    }

    for mode in ["A", "B"]:
        for qid in TARGETS:
            q = questions[qid]
            domains = q.get("project_domain") or []
            if isinstance(domains, str):
                domains = [domains]
            if mode == "A":
                plan = "global"
                responses = [retrieve(q["question"], None, int(cfg["retrieval"]["top_k"]))]
                projects = [domains[0]] if domains else []
                runtime_gate = "legacy"
            else:
                plan = "scoped:" + ",".join(domains)
                responses = [retrieve(q["question"], d, int(cfg["retrieval"]["top_k"])) for d in domains]
                projects = domains
                runtime_gate = "beta" if len(domains) == 1 else "legacy"
            hits = merge_hits(responses)
            pool_size = sum(len(r.get("hits", [])) for r in responses)
            top_legacy = compute_fuse_topk(hits, projects, cfg, "legacy", int(cfg["retrieval"]["context_budget"]))
            top_beta = compute_fuse_topk(hits, projects, cfg, "beta", int(cfg["retrieval"]["context_budget"]))
            top_runtime = top_beta if runtime_gate == "beta" else top_legacy
            archived = results[mode][qid].get("evidence_refs") or []
            computed = [x["source_ref"] for x in top_runtime["topk"]]
            gt_docs = q.get("expect_refs") or []
            cited_docs = {doc_of(c.get("source_ref", "")) for c in results[mode][qid].get("citations") or []}
            budget_coverage = []
            for budget in [6, 10, 12, 16, 20]:
                top = compute_fuse_topk(hits, projects, cfg, runtime_gate, budget)["topk"]
                covered = {doc_of(x["source_ref"]) for x in top} & set(gt_docs)
                budget_coverage.append({"budget": budget, "gt_docs_covered": len(covered), "gt_docs_total": len(gt_docs)})
            gt_rows = []
            for gt in gt_docs:
                matches = [(i + 1, h) for i, h in enumerate(hits) if doc_of(h["meta"]["source_ref"]) == gt]
                best = None
                if matches:
                    # Prefer a qualified match, then the earliest server/RRF position.
                    matches.sort(key=lambda x: (not bool(x[1]["meta"].get("qualified")), x[0]))
                    best = matches[0]
                gt_rows.append(
                    {
                        "gt_doc": gt,
                        "in_fused_pool": bool(matches),
                        "server_positions": [i for i, _ in matches],
                        "matched_by": sorted({ch for _, h in matches for ch in h["meta"].get("matched_by", [])}),
                        "qualified_beta": any(bool(h["meta"].get("qualified")) for _, h in matches),
                        "qualified_legacy": any(float(h.get("sim", 0.0)) >= float(cfg["retrieval"]["min_sim"]) for _, h in matches),
                        "in_runtime_topk": any(doc_of(x["source_ref"]) == gt for x in top_runtime["topk"]),
                        "in_archived_evidence": any(doc_of(x) == gt for x in archived),
                        "cited": gt in cited_docs,
                        "best_sim": max((float(h.get("sim", 0.0)) for _, h in matches), default=None),
                    }
                )
            audit["rows"].append(
                {
                    "mode": mode,
                    "qid": qid,
                    "type": q.get("type"),
                    "question": q["question"],
                    "domains": domains,
                    "retrieval_plan": plan,
                    "runtime_gate": runtime_gate,
                    "pool_size": pool_size,
                    "returned_hits": len(hits),
                    "top6_matches_archived": computed == archived,
                    "computed_top6": computed,
                    "archived_evidence": archived,
                    "top_legacy": top_legacy,
                    "top_beta": top_beta,
                    "budget_coverage": budget_coverage,
                    "gt_documents": gt_rows,
                    "raw_hits": [
                        {
                            "server_rank": i + 1,
                            "source_ref": h["meta"]["source_ref"],
                            "doc": doc_of(h["meta"]["source_ref"]),
                            "sim": h.get("sim"),
                            "qualified": h["meta"].get("qualified"),
                            "matched_by": h["meta"].get("matched_by", []),
                            "rrf": h["meta"].get("rrf"),
                            "bm25": h["meta"].get("bm25"),
                            "status": h["meta"].get("status"),
                            "scope": h["meta"].get("scope"),
                            "project_id": h["meta"].get("project_id"),
                        }
                        for i, h in enumerate(hits)
                    ],
                }
            )

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Recall Funnel Audit",
        "",
        f"- generated_at: `{audit['generated_at']}`",
        f"- llm_calls: `{audit['inputs']['llm_calls']}`",
        f"- corpus_chunks: `{corpus_chunks}`",
        "",
        "## GT document funnel",
        "",
        "| mode | qid | GT docs | in fused pool | beta qualified | legacy qualified | in top-6 | archived | cited | top6 match |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in audit["rows"]:
        gt = row["gt_documents"]
        lines.append(
            "| {mode} | {qid} | {total} | {pool} | {beta} | {legacy} | {top} | {arch} | {cited} | {match} |".format(
                mode=row["mode"],
                qid=row["qid"],
                total=len(gt),
                pool=sum(x["in_fused_pool"] for x in gt),
                beta=sum(x["qualified_beta"] for x in gt),
                legacy=sum(x["qualified_legacy"] for x in gt),
                top=sum(x["in_runtime_topk"] for x in gt),
                arch=sum(x["in_archived_evidence"] for x in gt),
                cited=sum(x["cited"] for x in gt),
                match=row["top6_matches_archived"],
            )
        )
    lines += [
        "",
        "## GT document coverage by context budget",
        "",
        "| mode | qid | k=6 | k=10 | k=12 | k=16 | k=20 | GT total |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in audit["rows"]:
        cov = {x["budget"]: x["gt_docs_covered"] for x in row["budget_coverage"]}
        lines.append(
            f"| {row['mode']} | {row['qid']} | {cov[6]} | {cov[10]} | {cov[12]} | {cov[16]} | {cov[20]} | {len(row['gt_documents'])} |"
        )
    lines += ["", "## Per-GT detail", ""]
    for row in audit["rows"]:
        lines += [f"### {row['mode']} {row['qid']}", ""]
        for x in row["gt_documents"]:
            lines.append(
                f"- `{x['gt_doc']}`: pool={x['in_fused_pool']} beta={x['qualified_beta']} "
                f"legacy={x['qualified_legacy']} top6={x['in_runtime_topk']} archived={x['in_archived_evidence']} "
                f"cited={x['cited']} server_pos={x['server_positions']} matched_by={x['matched_by']}"
            )
        lines.append("")
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"ok": True, "json": str(OUT_JSON), "md": str(OUT_MD), "rows": len(audit["rows"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
