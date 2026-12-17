#!/usr/bin/env python3
"""Final non-mutating contract validation for gov-bench-v1."""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QAQ = ROOT.parent / "qaq-agent"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_exit_code(path: Path) -> int | None:
    """读取 go 校验退出码文件；容忍 "0" 与 "build=0" 两种写法。"""
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return None
    digits = "".join(ch if ch.isdigit() else " " for ch in text).split()
    return int(digits[-1]) if digits else None


def http_status(url: str, data: bytes | None = None, token: str | None = None) -> int:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def main() -> None:
    checks = []

    def check(name: str, ok: bool, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            raise RuntimeError(f"validation failed: {name}: {detail}")

    questions = jsonl(ROOT / "questions/gov-bench-v1.jsonl")
    intents = {kind: sum(q["type"] == kind for q in questions) for kind in ("current", "legacy", "conflict", "stable")}
    check("question_count", len(questions) == 17, len(questions))
    check("question_intents", intents == {"current": 7, "legacy": 7, "conflict": 2, "stable": 1}, intents)
    check("current_cases", {q["gov"]["case_id"] for q in questions if q["type"] == "current"} == {f"C{i}" for i in range(1, 8)})
    check("legacy_cases", {q["gov"]["case_id"] for q in questions if q["type"] == "legacy"} == {f"C{i}" for i in range(1, 8)})
    check("conflict_actions", all(q["expect_action"] == "A3" for q in questions if q["type"] == "conflict"))
    check("stable_action", all(q["expect_action"] == "A0" for q in questions if q["type"] == "stable"))
    check("project_domain", all(q["project_domain"] == "golang-im" for q in questions))
    check("doc_level_refs", all("#" not in ref for q in questions for ref in q["expect_refs"]))
    check("no_benchmark_readme", all("BENCHMARK_README" not in ref for q in questions for ref in q["expect_refs"]))
    current_refs = {q["gov"]["case_id"]: set(q["gov"]["current_refs"]) for q in questions if q["type"] == "current"}
    check("current_refs_are_current_evidence", all(refs == set(q["expect_refs"]) for q in questions if q["type"] == "current" for refs in [current_refs[q["gov"]["case_id"]]]))

    seed_manifest = tomllib.loads((ROOT / "seed/corpus.toml").read_text(encoding="utf-8"))
    check("seed_files", len(seed_manifest["files"]) == 19, len(seed_manifest["files"]))
    check("explicit_conflicts", len(seed_manifest["relations"]) == 4, len(seed_manifest["relations"]))
    check("seed_source_types", all(f["source_type"] == "formal" for f in seed_manifest["files"] if f["path"].endswith(".md")))
    check("seed_code_source_types", all(f["source_type"] == "project_doc" for f in seed_manifest["files"] if not f["path"].endswith(".md")))
    check("seed_no_benchmark_readme", all("BENCHMARK_README" not in f["path"] for f in seed_manifest["files"]))
    check("seed_no_db_rows", all(not f["path"].endswith(".db") for f in seed_manifest["files"]))

    reference_labels = jsonl(ROOT / "labels/reference-labels.jsonl")
    compatible_labels = jsonl(ROOT / "labels/gov-labels.jsonl")
    check("reference_labels", len(reference_labels) == 10, len(reference_labels))
    check("compatible_labels", len(compatible_labels) == 3 and all(x["human_label"] in {"STALE", "STABLE"} for x in compatible_labels))
    # F2：兼容标签不得与 reference manifest 冲突（CONFLICT 文档不能同时被标 STALE）。
    conflict_docs = {x["doc_path"] for x in reference_labels if x["reference_conflict"]}
    check("compatible_labels_no_conflict_doc", not (conflict_docs & {x["doc_path"] for x in compatible_labels}), sorted(conflict_docs))
    # F2：effective_state / stale_gateable 自洽。
    check("reference_labels_effective_state", all(x.get("effective_state") in {"STALE", "STABLE", "CURRENT"} for x in reference_labels))
    check("reference_labels_stale_gateable", all(x["stale_gateable"] == (x["effective_state"] == "STALE") for x in reference_labels))
    check("effective_conflict_zero", sum(1 for x in reference_labels if x["effective_state"] == "CONFLICT") == 0)
    check("effective_suspect_zero", sum(1 for x in reference_labels if x["effective_state"] == "SUSPECT") == 0)
    # F5：三篇文档必须是 SUSPECT，且 labeled_by 不得声称 BUILD-CONTRACT §2 覆盖。
    for doc in ("docs/TECH_STACK_SPECIFICATION.md", "docs/TECH_SELECTION_AND_CONTRACTS.md", "docs/VULNERABILITIES_AND_FIXES.md"):
        row = next(x for x in reference_labels if x["doc_path"] == doc)
        check("suspect_label:" + doc, row["reference_state"] == "SUSPECT", row["reference_state"])
        check("labeled_by_scope:" + doc, "§2 evidence cross-check" not in row["labeled_by"] and "未覆盖此篇" in row["labeled_by"], row["labeled_by"])
    # F5：evidence_refs 只能引用 seed 内文件。
    seed_paths = {f["path"] for f in seed_manifest["files"]}
    for row in reference_labels:
        for ref in row["evidence_refs"]:
            path = ref.split("@", 1)[0]
            check("evidence_ref_in_seed:" + row["doc_path"] + ":" + path, path in seed_paths, path)

    machine = {m["doc_path"]: m for m in jsonl(ROOT / "manifest/gov-manifest-machine.jsonl")}
    reference = {m["doc_path"]: m for m in jsonl(ROOT / "manifest/gov-manifest-reference.jsonl")}
    check("manifest_counts", len(machine) == len(reference) == 31)
    check("machine_state_preserved", all(reference[p]["liveness"]["machine_state"] == machine[p]["liveness"]["machine_state"] for p in machine))
    check("freshness_preserved", all(reference[p]["freshness"] == machine[p]["freshness"] for p in machine))
    check("reference_conflict_docs", all(reference[p]["trust"]["conflict"] and reference[p]["liveness"]["state"] == "CONFLICT" for p in conflict_docs), sorted(conflict_docs))
    # F2：reference manifest 的 liveness 必须与 reference-labels 一致。
    label_by_doc = {x["doc_path"]: x for x in reference_labels}
    for doc, row in label_by_doc.items():
        expected = "CONFLICT" if row["reference_conflict"] else row["reference_state"]
        check("manifest_state_matches_label:" + doc, reference[doc]["liveness"]["state"] == expected, reference[doc]["liveness"]["state"])

    # F1：逐题导出必须有 7 个 arm，且 gated_baseline 的 score_mode 是 credit_fuse_gated。
    export = load(ROOT / "results/per-question-export.json")
    expected_arms = {"baseline", "gated_baseline", "lambda_0.0", "lambda_0.1", "lambda_0.2", "lambda_0.4", "lambda_0.8"}
    for run in export["runs"]:
        for q in run["questions"]:
            check("export_arms:" + run["manifest_kind"] + ":" + q["id"], set(q["arms"]) == expected_arms, sorted(q["arms"]))
            check("export_score_mode:" + run["manifest_kind"] + ":" + q["id"],
                  q["arms"]["gated_baseline"]["score_mode"] == "credit_fuse_gated"
                  and q["arms"]["baseline"]["score_mode"] == "baseline_credit_fuse",
                  q["arms"]["gated_baseline"]["score_mode"])

    # F4：build summary 必须带 seed_order_sha256，且与 seed 文件顺序一致。
    build = load(ROOT / "results/build-summary.json")
    check("seed_order_sha256", isinstance(build.get("seed_order_sha256"), str) and len(build["seed_order_sha256"]) == 64, build.get("seed_order_sha256"))
    check("seed_order_matches_files", build.get("seed_order") == [f["path"] for f in seed_manifest["files"]])

    final = load(ROOT / "results/final-summary.json")
    check("final_counts", final["counts"] == {
        "questions": 17,
        "question_intents": {"current": 7, "legacy": 7, "conflict": 2, "stable": 1},
        "seed_files": 19,
        "explicit_conflict_relations": 4,
        "entries": 355,
        "chunks": 355,
        "relations_total": 57,
        "relations_alias": 53,
        "relations_conflict": 4,
        "machine_manifest_documents": 31,
        "reference_manifest_documents": 31,
        "timeline_events": 62,
        "reference_labels": 10,
        "compatible_labels": 3,
    }, final["counts"])
    with (ROOT / "results/per-question-metrics.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    check("csv_rows", len(rows) == 238, len(rows))

    check("qaqd_health", http_status("http://127.0.0.1:8097/healthz") == 200)
    check("qaqd_unauthorized", http_status("http://127.0.0.1:8097/v1/retrieve", b'{"query":"x","filter":{},"k":1}') == 401)
    forbidden = json.dumps({"path": "forbidden.md", "format": "text", "content": "x", "scope": "project:other", "project_id": "other", "source_type": "project_doc"}).encode()
    check("qaqd_non_authorized_project_forbidden", http_status("http://127.0.0.1:8097/v1/ingest", forbidden, "gov-bench-token") == 403)

    for rel, expected in final["original_artifact_sha256"].items():
        check("unchanged:" + rel, sha(QAQ / rel) == expected)
    status = subprocess.run(["git", "-C", str(ROOT / "corpus"), "status", "--short"], check=True, capture_output=True, text=True).stdout.splitlines()
    check("corpus_status", set(status) == {
        " D frontend/android/app/src/main/res/raw/server.crt",
        " D mobile/android/app/src/main/res/raw/server.crt",
        " D mobile/server.crt",
        " D server.crt",
    }, status)
    check("schema_ignored_not_tracked", subprocess.run(["git", "-C", str(ROOT / "corpus"), "check-ignore", "-q", "data/schema.sql"]).returncode == 0)
    check("overlay_test_not_in_production", not (QAQ / "internal/bench/gov_bench_v1_export_test.go").exists())

    for rel in ("report.md", "HANDOFF-DATA-ANALYSIS.md", "instruction_ack.json", "results/final-summary.json", "results/contract-self-check.json"):
        check("exists:" + rel, (ROOT / rel).is_file())
    check("go_build_exit", read_exit_code(ROOT / "results/go-build.exit") == 0)
    check("go_test_exit", read_exit_code(ROOT / "results/go-test.exit") == 0)
    check("go_vet_exit", read_exit_code(ROOT / "results/go-vet.exit") == 0)
    check("go_test_overlay_exit", read_exit_code(ROOT / "results/go-test-overlay.exit") == 0)
    check("go_vet_overlay_exit", read_exit_code(ROOT / "results/go-vet-overlay.exit") == 0)
    check("overlay_snippet_renamed", (QAQ / "bench-results/beta/analysis-store-gov/store_gov_analysis_test.go.overlay").is_file())
    check("overlay_snippet_not_go_test", not (QAQ / "bench-results/beta/analysis-store-gov/store_gov_analysis_test.go").exists())

    output = {"schema_version": "gov-bench-v1-final-validation-v1", "ok": True, "checks": checks}
    (ROOT / "results/final-validation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "checks": len(checks)}))


if __name__ == "__main__":
    main()
