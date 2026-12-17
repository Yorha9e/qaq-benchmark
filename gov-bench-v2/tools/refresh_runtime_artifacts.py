#!/usr/bin/env python3
"""Refresh gov-bench-v2 runtime artifacts that are not produced by the offline tools.

Two artifacts:
  seed-stats.json      —— 摄入后的库计数（entries/chunks/relations/paths/projects）。
  reopen-idempotency.json —— 重开 qaqd 后的可用性自检（health/retrieve/401/403）+ 重复 seed 幂等。

用法：
  python -B tools/refresh_runtime_artifacts.py stats
  python -B tools/refresh_runtime_artifacts.py reopen-check --counts <seed-stats.json>
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
DB = ROOT / "gov-bench.db"
SERVER = "http://127.0.0.1:8098"
TOKEN = "gov-bench-v2-token"


def db_counts() -> dict:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    try:
        entries = con.execute("select count(*) from entries").fetchone()[0]
        chunks = con.execute("select count(*) from chunks").fetchone()[0]
        relations = con.execute("select count(*) from relations").fetchone()[0]
        rel_counts = dict(con.execute("select relation,count(*) from relations group by relation"))
        paths = sorted({r[0] for r in con.execute("select distinct path from entries")})
        projects = sorted({r[0] for r in con.execute("select id from projects")})
        conflict_entries = con.execute(
            "select count(distinct from_id) from relations where relation='conflict'"
        ).fetchone()[0]
        conflict_relations = rel_counts.get("conflict", 0)
    finally:
        con.close()
    return {
        "files": len(paths),
        "entries": entries,
        "chunks": chunks,
        "relations": relations,
        "relation_counts": rel_counts,
        "distinct_paths": len(paths),
        "paths": paths,
        "projects": projects,
        "conflict_entries": conflict_entries,
        "explicit_conflict_relations": conflict_relations,
    }


def http_status(url: str, data: bytes | None = None, token: str | None = None) -> int:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers)
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code
        except (urllib.error.URLError, ConnectionError, OSError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(0.5)
    raise last_error


def retrieve_probe() -> tuple[int, int, object]:
    body = json.dumps({"query": "消息历史 路由 分页", "filter": {}, "k": 20}).encode()
    req = urllib.request.Request(
        SERVER + "/v1/retrieve", data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + TOKEN},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    hits = payload.get("hits") or payload.get("resp", {}).get("hits") or []
    return response.status, len(hits), payload.get("degraded", payload.get("resp", {}).get("degraded"))


def overlay_validation() -> dict:
    """reference overlay 专项计数（P2-6）。

    `qaq-bench gov-metrics` 的 summary.state_counts 用的是 **liveness.machine_state**
    （契约要求 reference overlay 逐字保留 machine_state），所以 machine 与 reference
    两份 CLI 输出的 state_counts 看起来一样——那是**设计**，不是 overlay 失效。
    overlay 是否生效要看这里的 liveness.state 分布与 trust.conflict 计数。
    """
    def rows(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    machine = rows(ROOT / "manifest" / "gov-manifest-machine.jsonl")
    reference = rows(ROOT / "manifest" / "gov-manifest-reference.jsonl")
    labels = rows(ROOT / "labels" / "reference-labels.jsonl")
    label_docs = {r["doc_path"] for r in labels}
    overlaid = [r for r in reference if r["doc_path"] in label_docs]
    return {
        "schema_version": "gov-bench-v2-overlay-validation-v1",
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "loader": {
            "machine_manifest": {"file": "manifest/gov-manifest-machine.jsonl", "documents": len(machine), "parsed": True},
            "reference_manifest": {"file": "manifest/gov-manifest-reference.jsonl", "documents": len(reference), "parsed": True},
            "note": "loader 校验只证明 manifest **可解析**（gov.LoadManifestJSONL 不报错、文档数一致），**不证明 overlay 生效**。",
        },
        "reference_overlay": {
            "labeled_documents": len(label_docs),
            "overlaid_documents": len(overlaid),
            "liveness_state_distribution": dict(sorted(Counter(r["liveness"]["state"] for r in reference).items())),
            "machine_state_distribution": dict(sorted(Counter(r["liveness"].get("machine_state") for r in reference).items())),
            "trust_conflict_true_count": sum(1 for r in reference if r["trust"].get("conflict")),
            "conflict_docs": sorted(r["doc_path"] for r in reference if r["trust"].get("conflict")),
        },
        "machine_manifest": {
            "liveness_state_distribution": dict(sorted(Counter(r["liveness"]["state"] for r in machine).items())),
        },
        "note": "gov-metrics 的 summary.state_counts 统计的是 machine_state（契约要求保留），"
                "所以两份 CLI 输出看起来相同——那是设计，不是 overlay 失效；"
                "overlay 是否生效看 reference_overlay.liveness_state_distribution 与 trust_conflict_true_count。",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["stats", "reopen-check", "overlay"])
    parser.add_argument("--counts", default=str(RESULTS / "seed-stats.json"))
    args = parser.parse_args()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    if args.mode == "stats":
        stats = db_counts()
        stats["generated_at"] = now
        (RESULTS / "seed-stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "entries": stats["entries"], "relations": stats["relations"]}))
        return

    if args.mode == "overlay":
        payload = overlay_validation()
        (RESULTS / "validate-overlay.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "overlay": payload["reference_overlay"]}, ensure_ascii=False))
        return

    counts = json.loads(Path(args.counts).read_text(encoding="utf-8"))
    expected = {
        "entries": counts["entries"],
        "chunks": counts["chunks"],
        "relations": counts["relations"],
        "conflict": counts["relation_counts"].get("conflict", 0),
        "alias": counts["relation_counts"].get("alias", 0),
    }
    health = http_status(SERVER + "/healthz")
    retrieve_status, retrieve_hits, degraded = retrieve_probe()
    unauthorized = http_status(SERVER + "/v1/retrieve", b'{"query":"x","filter":{},"k":1}')
    forbidden_body = json.dumps({
        "path": "forbidden.md", "format": "text", "content": "x",
        "scope": "project:other", "project_id": "other", "source_type": "project_doc",
    }).encode()
    forbidden = http_status(SERVER + "/v1/ingest", forbidden_body, TOKEN)
    actual = db_counts()
    actual_counts = {
        "entries": actual["entries"],
        "chunks": actual["chunks"],
        "relations": actual["relations"],
        "conflict": actual["relation_counts"].get("conflict", 0),
        "alias": actual["relation_counts"].get("alias", 0),
    }
    payload = {
        "generated_at": now,
        "counts": actual_counts,
        "expected_counts": expected,
        "health_status": health,
        "retrieve_status": retrieve_status,
        "retrieve_hits": retrieve_hits,
        "retrieve_degraded": degraded,
        "unauthorized_status": unauthorized,
        "non_authorized_project_status": forbidden,
        "idempotent": actual_counts == expected,
        "reopen_ok": health == 200 and retrieve_status == 200 and not degraded and unauthorized == 401 and forbidden == 403,
    }
    (RESULTS / "reopen-idempotency.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("idempotent", "reopen_ok", "health_status", "retrieve_status", "retrieve_hits", "unauthorized_status", "non_authorized_project_status")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
