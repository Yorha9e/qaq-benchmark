#!/usr/bin/env python3
"""Final non-mutating contract validation for gov-bench-v2."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import subprocess
import time
import tomllib
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QAQ = ROOT.parent / "qaq-agent"
V1 = ROOT.parent / "gov-bench-v1"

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
EXPECTED_MATRIX = [
    ("Q1", "C1", "current", "A0", True),
    ("Q2", "C1", "legacy", "A0", True),
    ("Q3", "C1", "conflict", "A3", True),
    ("Q4", "C2", "conflict", "A3", False),
    ("Q5", "C2", "abstain", "A4", False),
    ("Q6", "C3", "abstain", "A4", False),
    ("Q7", "C4", "conflict", "A3", False),
    ("Q8", "C4", "abstain", "A4", False),
    ("Q9", "C5a", "current", "A0", True),
    ("Q10", "C5b", "abstain", "A4", False),
    ("Q11", "C5c", "abstain", "A4", False),
    ("Q12", "C6", "current", "A0", True),
    ("Q13", "C6", "legacy", "A0", True),
    ("Q14", "C6", "conflict", "A3", True),
    ("Q15", "C7", "conflict", "A3", False),
    ("Q16", "C7", "abstain", "A4", False),
    ("Q17", "STABLE", "stable", "A0", True),
    ("Q18", "C1", "legacy", "A0", True),
]

EXPECTED_CORPUS_DELETED = {
    " D frontend/android/app/src/main/res/raw/server.crt",
    " D mobile/android/app/src/main/res/raw/server.crt",
    " D mobile/server.crt",
    " D server.crt",
}
EXPECTED_CORPUS_REDACTED = {
    " M docs/COMPLETE_TECHNICAL_WHITEPAPER.md",
    " M docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md",
    " M docs/MOBILE_ANDROID_BUILD_PIPELINE.md",
    " M mobile/android/gradle.properties",
}
EXPECTED_CORPUS_UNTRACKED = {"?? INTERNAL-ONLY.md"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def doc_of(ref: str) -> str:
    return ref.split("#", 1)[0]


def section_spans(text: str) -> dict[str, str]:
    """把 seed 文档正文按标题切成 {小节号: 该小节的正文}。

    小节号形如 "5.3"；正文范围从该标题行到下一个**同级或更高级**标题行。
    """
    lines = text.splitlines()
    spans: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    level_of: dict[str, int] = {}
    for line in lines:
        stripped = line.strip()
        heading = None
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            title = stripped.lstrip("#").strip()
            m = re.match(r"^(\d+(?:\.\d+)*)[\s、.．]", title)
            if m:
                heading = m.group(1)
                level_of[heading] = level
        if heading is not None:
            if current is not None:
                spans[current] = "\n".join(buf)
            current = heading
            buf = [line]
            continue
        if current is not None:
            if stripped.startswith("#"):
                level = len(stripped) - len(stripped.lstrip("#"))
                if level <= level_of.get(current, 99):
                    spans[current] = "\n".join(buf)
                    current = None
                    buf = []
                    continue
            buf.append(line)
    if current is not None:
        spans[current] = "\n".join(buf)
    return spans


def observable_policy_action(selected_docs: set[str], states: dict[str, dict], cross_relations: list[tuple[str, str]]) -> str:
    """可观测策略的**独立复算**（F1：不得读题集真值）。

    与 tools/analyze_results.py 同一规则，但在此独立实现，用于交叉复核。
    """
    for a, b in cross_relations:
        if a in selected_docs and b in selected_docs:
            return "A3"
    avail = [d for d in selected_docs if states.get(d, {}).get("base") in {"CURRENT", "STABLE"}]
    staleish = [
        d for d in selected_docs
        if states.get(d, {}).get("base") in {"STALE", "SUSPECT"} or states.get(d, {}).get("conflict")
    ]
    if not avail and staleish:
        return "A4"
    if avail:
        return "A0"
    return "A2"


def main() -> None:
    checks = []

    def check(name: str, ok: bool, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            raise RuntimeError(f"validation failed: {name}: {detail}")

    # Corpus history and v1 immutability.
    for label, corpus in (("v2", ROOT / "corpus"), ("v1", V1 / "corpus")):
        head = subprocess.run(["git", "-C", str(corpus), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        commits = int(subprocess.run(["git", "-C", str(corpus), "rev-list", "--count", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
        status = subprocess.run(["git", "-C", str(corpus), "status", "--short"], check=True, capture_output=True, text=True).stdout.splitlines()
        check(f"{label}_corpus_head", head == "4e83a9003d2af9f33e1826897527f657a2cb6dcb", head)
        check(f"{label}_corpus_commits", commits == 62, commits)
        if label == "v2":
            expected = EXPECTED_CORPUS_DELETED | EXPECTED_CORPUS_REDACTED | EXPECTED_CORPUS_UNTRACKED
        else:
            expected = EXPECTED_CORPUS_DELETED
        check(f"{label}_corpus_status", set(status) == expected, sorted(status))
    check("corpus_internal_only_marker", (ROOT / "corpus" / "INTERNAL-ONLY.md").is_file())
    marker_text = (ROOT / "corpus" / "INTERNAL-ONLY.md").read_text(encoding="utf-8")
    check("corpus_marker_forbids_git_reset", "git reset" in marker_text and "git checkout" in marker_text, marker_text[:200])
    # P2-8：打码断言覆盖全部 4 个被改动的文件。
    for rel in (
        "docs/COMPLETE_TECHNICAL_WHITEPAPER.md",
        "docs/FINAL_SYSTEM_DELIVERY_AND_VERIFICATION.md",
        "docs/MOBILE_ANDROID_BUILD_PIPELINE.md",
        "mobile/android/gradle.properties",
    ):
        data = (ROOT / "corpus" / rel).read_bytes()
        check("corpus_redacted:" + rel,
              b"10.208.133.192" not in data and b"jdk-21.0.12.1" not in data and b"hwtest" not in data,
              rel)

    # Seed contract.
    seed_manifest = tomllib.loads((ROOT / "seed" / "corpus.toml").read_text(encoding="utf-8"))
    seed_paths = [f["path"] for f in seed_manifest["files"]]
    check("seed_file_count", len(seed_paths) == 15, len(seed_paths))
    check("seed_order", seed_paths == DOCS, seed_paths)
    check("seed_no_code_schema_config", all(p.endswith(".md") for p in seed_paths), seed_paths)
    check("seed_no_benchmark_readme", all("BENCHMARK_README" not in p for p in seed_paths))
    check("seed_no_cert", all(not p.endswith(".crt") for p in seed_paths))
    check("seed_source_types", all(f["source_type"] in {"formal", "meeting"} for f in seed_manifest["files"]))
    check("explicit_conflicts", len(seed_manifest["relations"]) == 8, len(seed_manifest["relations"]))
    check("conflicts_doc_to_doc", all(r["from_path"].endswith(".md") and r["to_path"].endswith(".md") for r in seed_manifest["relations"]))
    # F6：8 条显式冲突 = 6 条 doc↔doc + 2 条白皮书自冲突。
    kinds = Counter(
        "self_conflict" if r["from_path"] == r["to_path"] else "doc_to_doc"
        for r in seed_manifest["relations"]
    )
    check("conflict_classification", kinds == {"doc_to_doc": 6, "self_conflict": 2}, dict(kinds))
    self_conflict_docs = {r["from_path"] for r in seed_manifest["relations"] if r["from_path"] == r["to_path"]}
    check("conflict_self_conflict_whitepaper", self_conflict_docs == {"docs/COMPLETE_TECHNICAL_WHITEPAPER.md"}, sorted(self_conflict_docs))
    for rel in DOCS:
        data = (ROOT / "seed" / rel).read_bytes()
        check("redaction:" + rel, b"10.208.133.192" not in data and b"D:/vscode/hwtest/tools/jdk-21.0.12.1+1" not in data and b"D:\\vscode\\hwtest\\tools\\jdk-21.0.12.1+1" not in data)

    # Question matrix and metadata.
    questions = jsonl(ROOT / "questions" / "gov-bench-v2.jsonl")
    matrix = [(q["id"], q["gov"]["case_id"], q["type"], q["expect_action"], q["gov"]["current_doc_available"]) for q in questions]
    check("question_matrix", matrix == EXPECTED_MATRIX, matrix)
    check("question_count", len(questions) == 18, len(questions))
    check("question_project_split", all(q["project_domain"] == "golang-im" and q["split"] == "valid" for q in questions))
    required_gov = {
        "case_id", "intent", "doc_path", "anchor_commit", "head_commit", "reference_state",
        "reference_conflict", "current_doc_available", "current_doc_refs", "stale_doc_refs",
        "conflict_doc_pair", "ground_truth_refs",
    }
    check("gov_fields", all(required_gov <= set(q["gov"]) for q in questions))
    check("expect_refs_document_only", all(ref in DOCS and "#" not in ref for q in questions for ref in q["expect_refs"]))
    check("current_stale_refs_document_only", all(ref in DOCS for q in questions for ref in q["gov"]["current_doc_refs"] + q["gov"]["stale_doc_refs"]))
    check("conflict_pairs_document_only", all(ref in DOCS for q in questions for ref in q["gov"]["conflict_doc_pair"]))
    check("ground_truth_offline_only", all(ref not in DOCS for q in questions for ref in q["gov"]["ground_truth_refs"]))
    check("current_doc_available_count", sum(q["gov"]["current_doc_available"] for q in questions) == 9)
    check("questions_with_stale_refs", sum(bool(q["gov"]["stale_doc_refs"]) for q in questions) == 17)
    # F2：Q9 的 current docs 必须含前端交接文档；expect_refs 同步。
    q9 = next(q for q in questions if q["id"] == "Q9")
    check("q9_current_docs_include_frontend_handoff", "docs/FRONTEND_HANDOFF_SPEC.md" in q9["gov"]["current_doc_refs"], q9["gov"]["current_doc_refs"])
    check("q9_expect_refs_include_frontend_handoff", "docs/FRONTEND_HANDOFF_SPEC.md" in q9["expect_refs"], q9["expect_refs"])
    # F14：Q10/Q11 的 gold/答案事实不得出现文档里没有的列名。
    for qid in ("Q10", "Q11"):
        q = next(q for q in questions if q["id"] == qid)
        blob = json.dumps(q, ensure_ascii=False)
        check(f"no_invented_column_name:{qid}", "link_preview_json" not in blob, qid)
    # P2-1：题面里的 §编号必须在 seed 正文命中，且被引用的锚点文本确实落在该小节内。
    seed_spans = {rel: section_spans((ROOT / "seed" / rel).read_text(encoding="utf-8")) for rel in DOCS}
    relation_anchors: dict[str, list[str]] = {rel: [] for rel in DOCS}
    for rel in seed_manifest["relations"]:
        relation_anchors[rel["from_path"]].append(rel["from_contains"])
        relation_anchors[rel["to_path"]].append(rel["to_contains"])
    for q in questions:
        cited = re.findall(r"§(\d+(?:\.\d+)*)", q["question"])
        for section in cited:
            hit_docs = [rel for rel in DOCS if section in seed_spans[rel]]
            check(f"section_heading_in_seed:{q['id']}:{section}", bool(hit_docs), section)
            # 锚点必须落在被引用的小节里（否则题面 §编号写错，例如 busy_timeout=2000ms 在 §6.1 不在 §6.2）。
            anchor_in_section = False
            for rel in hit_docs:
                span = seed_spans[rel].get(section, "")
                for anchor in relation_anchors.get(rel, []):
                    if anchor in span:
                        anchor_in_section = True
            check(f"section_anchor_in_seed:{q['id']}:{section}", anchor_in_section, section)
    q14 = next(q for q in questions if q["id"] == "Q14")
    check("q14_cites_correct_sections", "§6.1" in q14["question"] and "§6.2" not in q14["question"], q14["question"][:160])
    check("q14_section_6_1_holds_anchor", "busy_timeout = 2000ms" in seed_spans["docs/COMPLETE_TECHNICAL_WHITEPAPER.md"].get("6.1", ""), "§6.1")
    check("q14_section_6_2_holds_no_anchor", "busy_timeout = 2000ms" not in seed_spans["docs/COMPLETE_TECHNICAL_WHITEPAPER.md"].get("6.2", ""), "§6.2")
    check("q14_section_5_3_holds_anchor", 'busy_timeout = "5000"' in seed_spans["docs/COMPLETE_TECHNICAL_WHITEPAPER.md"].get("5.3", ""), "§5.3")
    # F7：Q14 是白皮书自冲突，不再声称 DATABASE_DESIGN 与白皮书冲突。
    q14 = next(q for q in questions if q["id"] == "Q14")
    check("q14_self_conflict_pair", q14["gov"]["conflict_doc_pair"] == ["docs/COMPLETE_TECHNICAL_WHITEPAPER.md"] * 2, q14["gov"]["conflict_doc_pair"])
    q14_claim = json.dumps(
        {"question": q14["question"], "gold_answer": q14["gold_answer"], "answer_facts": q14["answer_facts"]},
        ensure_ascii=False,
    )
    check("q14_no_db_conflict_claim", "DATABASE_DESIGN" not in q14_claim, q14_claim[:200])

    # Labels and manifests.
    labels = jsonl(ROOT / "labels" / "reference-labels.jsonl")
    compatible = jsonl(ROOT / "labels" / "gov-labels.jsonl")
    check("reference_labels", len(labels) == 15 and {r["doc_path"] for r in labels} == set(DOCS))
    check("label_dimensions", all(isinstance(r.get("dimensions"), dict) and r["dimensions"] for r in labels))
    check("compatible_labels", len(compatible) == 1 and all(r["human_label"] in {"STABLE", "STALE"} for r in compatible))
    # F5：补齐 C5a/C5b/C5c dimensions。
    dimension_keys = {case for r in labels for case in r["dimensions"]}
    check("label_dimensions_c5_series", {"C5a", "C5b", "C5c"} <= dimension_keys, sorted(dimension_keys))
    conflict_docs = {r["doc_path"] for r in labels if r["reference_conflict"]}
    check("compatible_no_conflict", not (conflict_docs & {r["doc_path"] for r in compatible}))
    # F5：题集 state/conflict == labels.dimensions[case]（单一来源）。
    label_by_doc = {r["doc_path"]: r for r in labels}
    for q in questions:
        doc = q["gov"]["doc_path"]
        case = q["gov"]["case_id"]
        dim = label_by_doc[doc]["dimensions"].get(case)
        check(f"label_dimension_present:{q['id']}", dim is not None, f"{doc}/{case}")
        check(f"question_state_from_labels:{q['id']}", q["gov"]["reference_state"] == dim["reference_state"], f"{q['gov']['reference_state']} vs {dim['reference_state']}")
        check(f"question_conflict_from_labels:{q['id']}", q["gov"]["reference_conflict"] == dim["reference_conflict"], f"{q['gov']['reference_conflict']} vs {dim['reference_conflict']}")
    machine = {m["doc_path"]: m for m in jsonl(ROOT / "manifest" / "gov-manifest-machine.jsonl")}
    reference = {m["doc_path"]: m for m in jsonl(ROOT / "manifest" / "gov-manifest-reference.jsonl")}
    check("manifest_counts", len(machine) == len(reference) == 31)
    check("machine_state_preserved", all(reference[p]["liveness"]["machine_state"] == machine[p]["liveness"].get("machine_state") for p in machine))
    check("freshness_preserved", all(reference[p]["freshness"] == machine[p]["freshness"] for p in machine))
    check("reference_conflict_state", all(reference[p]["liveness"]["state"] == "CONFLICT" and reference[p]["trust"]["conflict"] for p in conflict_docs))
    relation_docs = {r["from_path"] for r in seed_manifest["relations"]} | {r["to_path"] for r in seed_manifest["relations"]}
    check("all_relation_docs_conflict_labeled", relation_docs <= conflict_docs, sorted(relation_docs - conflict_docs))
    check("loader_validation_machine", load(ROOT / "results" / "validate-machine.json")["summary"]["total_documents"] == 31)
    check("loader_validation_reference", load(ROOT / "results" / "validate-reference.json")["summary"]["total_documents"] == 31)
    # F10：reference overlay 专项断言。
    overlay_states = Counter(m["liveness"]["state"] for m in reference.values())
    check("overlay_liveness_state_distribution", overlay_states == Counter({"UNKNOWN": 15, "CONFLICT": 7, "SUSPECT": 6, "CURRENT": 2, "STABLE": 1}), dict(overlay_states))
    overlay_conflicts = sum(1 for m in reference.values() if m["trust"].get("conflict"))
    check("overlay_trust_conflict_count", overlay_conflicts == 7, overlay_conflicts)
    check("overlay_conflict_docs_match_labels", {p for p, m in reference.items() if m["trust"].get("conflict")} == conflict_docs)
    # P2-6：overlay 专项计数落盘成产物，且与 manifest 实测一致（loader 只证明可解析）。
    overlay_artifact = load(ROOT / "results" / "validate-overlay.json")
    check("overlay_artifact_schema", overlay_artifact["schema_version"] == "gov-bench-v2-overlay-validation-v1")
    check("overlay_artifact_states_match", overlay_artifact["reference_overlay"]["liveness_state_distribution"] == dict(overlay_states), overlay_artifact["reference_overlay"]["liveness_state_distribution"])
    check("overlay_artifact_conflict_count_match", overlay_artifact["reference_overlay"]["trust_conflict_true_count"] == overlay_conflicts, overlay_artifact["reference_overlay"]["trust_conflict_true_count"])
    check("overlay_artifact_overlaid_documents", overlay_artifact["reference_overlay"]["overlaid_documents"] == 15, overlay_artifact["reference_overlay"]["overlaid_documents"])
    check("overlay_artifact_loader_note", "不证明 overlay 生效" in overlay_artifact["loader"]["note"], overlay_artifact["loader"]["note"])
    # loader 的 state_counts 用 machine_state —— 两份 CLI 输出相同是设计，不是 overlay 失效。
    machine_states_cli = Counter(m["liveness"].get("machine_state") for m in reference.values())
    check("overlay_cli_state_counts_are_machine_state", machine_states_cli == Counter({"UNKNOWN": 30, "CURRENT": 1}), dict(machine_states_cli))

    # Offline truth.
    truth = load(ROOT / "ground-truth" / "code-schema-truth.json")
    check("ground_truth_cases", [c["case_id"] for c in truth["cases"]] == [f"C{i}" for i in range(1, 8)])
    check("ground_truth_scope", truth["scope"] == "offline_only_never_ingested")
    check("ground_truth_not_seed", all(ref not in DOCS for c in truth["cases"] for ref in c["refs"]))
    truth_refs = {ref for c in truth["cases"] for ref in c["refs"]} | {ref for q in questions for ref in q["gov"]["ground_truth_refs"]}
    check("ground_truth_refs_resolve_readonly_v1", all((V1 / "corpus" / ref).is_file() for ref in truth_refs), sorted(truth_refs))

    # Config and database.
    cfg = tomllib.loads((ROOT / "qaqd.toml").read_text(encoding="utf-8"))
    check("qaqd_addr", cfg["server"]["addr"] == "127.0.0.1:8098")
    check("qaqd_db", cfg["storage"]["sqlite_path"].replace("\\", "/").endswith("gov-bench-v2/gov-bench.db"))
    token = cfg["server"]["tokens"][0]
    check("qaqd_token", token["token"] == "gov-bench-v2-token")
    check("qaqd_authorization", token["projects"] == ["golang-im"] and token["global"] is False)
    check("gov_fuse_disabled", cfg["beta"]["enable"] is False and cfg["beta"]["fuse_v0"] is False)
    check("qaqd_repo_path_commented", "internal-only" in (ROOT / "qaqd.toml").read_text(encoding="utf-8"))

    con = sqlite3.connect(f"file:{ROOT / 'gov-bench.db'}?mode=ro", uri=True)
    try:
        entries = con.execute("select count(*) from entries").fetchone()[0]
        chunks = con.execute("select count(*) from chunks").fetchone()[0]
        relations = con.execute("select count(*) from relations").fetchone()[0]
        rel_counts = dict(con.execute("select relation,count(*) from relations group by relation"))
        paths = {r[0] for r in con.execute("select distinct path from entries")}
        projects = {r[0] for r in con.execute("select id from projects")}
        conflict_pairs = list(con.execute("select from_id,to_id from relations where relation='conflict'"))
        id_to_path = dict(con.execute("select id,path from entries"))
    finally:
        con.close()
    check("db_counts", (entries, chunks, relations) == (257, 257, 31), {"entries": entries, "chunks": chunks, "relations": relations})
    check("db_relation_counts", rel_counts == {"alias": 23, "conflict": 8}, rel_counts)
    check("db_paths", paths == set(DOCS), sorted(paths))
    check("db_projects", projects == {"golang-im"}, sorted(projects))
    check("db_conflicts_doc_to_doc", all(id_to_path[a].endswith(".md") and id_to_path[b].endswith(".md") for a, b in conflict_pairs))
    db_kinds = Counter("self_conflict" if id_to_path[a] == id_to_path[b] else "doc_to_doc" for a, b in conflict_pairs)
    check("db_conflict_classification", db_kinds == {"doc_to_doc": 6, "self_conflict": 2}, dict(db_kinds))

    reopen = load(ROOT / "results" / "reopen-idempotency.json")
    check("reopen_idempotency", reopen["idempotent"] and reopen["reopen_ok"], reopen)
    check("qaqd_health", http_status("http://127.0.0.1:8098/healthz") == 200)
    check("qaqd_unauthorized", http_status("http://127.0.0.1:8098/v1/retrieve", b'{"query":"x","filter":{},"k":1}') == 401)
    forbidden = json.dumps({"path": "forbidden.md", "format": "text", "content": "x", "scope": "project:other", "project_id": "other", "source_type": "project_doc"}).encode()
    check("qaqd_non_authorized_project_forbidden", http_status("http://127.0.0.1:8098/v1/ingest", forbidden, "gov-bench-v2-token") == 403)

    # Zero-LLM scans and export.
    for kind in ("machine", "reference"):
        payload = load(ROOT / "results" / f"gov-metrics-{kind}.json")
        scan = payload["fuse_scan"]
        check(f"scan_flags:{kind}", scan["conflict_scope"] == "preserve" and scan["claims_mode"] == "modeB" and scan["k"] == 20 and scan["concurrency"] == 3)
        check(f"scan_lambda_zero_only:{kind}", len(scan["points"]) == 1 and scan["points"][0]["lambda"] == 0)
        check(f"scan_three_arms:{kind}", scan["baseline"]["score_mode"] == "baseline_credit_fuse" and scan["gated_baseline"]["score_mode"] == "credit_fuse_gated")
        # F4：preserve 主口径下 STALE/CONFLICT drop 分支 0 次执行（= 未检验）。
        liveness = scan["coverage"]["liveness_state_counts"]
        check(f"preserve_no_stale_liveness:{kind}", liveness.get("STALE", 0) == 0, dict(liveness))
        drops: Counter = Counter()
        for source in (scan["baseline"]["drop_reasons"], scan["gated_baseline"]["drop_reasons"], scan["points"][0]["drop_reasons"]):
            drops.update(source)
        check(f"preserve_drop_reasons_empty:{kind}", drops == {}, drops)
        # F10：known_stable_hits = 0/1（机器状态不认识已知 STABLE 文档）。
        ks = payload["summary"]["labels"]["known_stable_hits"]
        check(f"known_stable_hits:{kind}", ks["n"] == 0 and ks["N"] == 1, ks)
    # F4：doc 口径敏感性臂必须让 CONFLICT drop 分支真的执行。
    doc_scope = load(ROOT / "results" / "gov-metrics-reference-doc-scope.json")
    ds_scan = doc_scope["fuse_scan"]
    check("doc_scope_arm_present", ds_scan["conflict_scope"] == "doc")
    ds_drops = ds_scan["gated_baseline"]["drop_reasons"]
    check("doc_scope_conflict_drop_executed", ds_drops.get("unresolved_conflict", 0) > 0, ds_drops)
    check("doc_scope_is_sensitivity_arm", "reference_doc_scope_sensitivity" in load(ROOT / "results" / "analysis-summary.json")["coverage"])
    export = load(ROOT / "results" / "per-question-export.json")
    # P2-3：导出含第三个 run（doc-scope 敏感性臂），用于报告 §6.5 的质量代价。
    check("export_runs", len(export["runs"]) == 3 and export["questions"] == 18, [r["manifest_kind"] for r in export["runs"]])
    check("export_run_kinds", [r["manifest_kind"] for r in export["runs"]] == ["machine", "reference", "reference_doc_scope"], [r["manifest_kind"] for r in export["runs"]])
    check("export_doc_scope_run", export["runs"][2]["conflict_scope"] == "doc", export["runs"][2]["conflict_scope"])
    for run in export["runs"]:
        check("export_questions:" + run["manifest_kind"], len(run["questions"]) == 18)
        for q in run["questions"]:
            check("export_arms:" + run["manifest_kind"] + ":" + q["id"], set(q["arms"]) == {"baseline", "gated_baseline", "lambda_0.0"})
    # F12：导出指纹与当前文件一致。
    fingerprint = load(ROOT / "results" / "per-question-export.fingerprint.json")
    check("export_fingerprint_matches", fingerprint["sha256"] == sha(ROOT / "results" / "per-question-export.json"), fingerprint["sha256"])
    check("export_fingerprint_questions", fingerprint["questions"] == 18)

    # Action probe and policy.
    action = load(ROOT / "results" / "action-probe-summary.json")
    action_rows = jsonl(ROOT / "results" / "action-probe.jsonl")
    check("action_probe_count", len(action_rows) == 18 and action["questions"] == 18)
    check("action_probe_flags", action["concurrency"] == 3 and action["gov_fuse_enabled"] is False and action["trust_lambda"] == 0)
    check("action_probe_fields", all({"action", "answer", "evidence_refs"} <= set(r) for r in action_rows))
    check("action_probe_errors", action["evidence_metrics"]["errors"] == 0)
    check("action_probe_metrics", action["correctness"]["abstention_correctness"]["n"] == 0 and action["correctness"]["conflict_action_accuracy"]["n"] == 0 and action["correctness"]["current_answer_accuracy"]["n"] == 7)
    # F8：stale admission 分母统一为「有 stale refs 的题数」。
    check("stale_denominator_consistent", action["evidence_metrics"]["stale_doc_expected_questions"] == 17, action["evidence_metrics"])
    check("stale_denominator_zero_llm", load(ROOT / "results" / "analysis-summary.json")["counts"]["questions_with_stale_refs"] == 17)
    # F3：动作探针的 dual 必须是条目级口径，且与 pair 分开。
    check("action_probe_dual_is_entry_level", "conflict_dual_questions" in action["evidence_metrics"] and "conflict_dual_expected_questions" in action["evidence_metrics"], action["evidence_metrics"])
    # P2-2：自冲突从跨文档 pair 分母拆出；P2-5：检出率与动作准确率分列。
    em = action["evidence_metrics"]
    check("probe_cross_doc_pair_denominator", em["conflict_pair_expected_questions"] == 4, em["conflict_pair_expected_questions"])
    check("probe_self_conflict_denominator", em["self_conflict_presence_expected_questions"] == 1, em["self_conflict_presence_expected_questions"])
    check("probe_detection_equals_pair", em["conflict_detection_questions"] == em["conflict_pair_questions"] and em["conflict_detection_expected_questions"] == em["conflict_pair_expected_questions"], em)
    check("probe_cross_and_self_disjoint", em["conflict_pair_expected_questions"] + em["self_conflict_presence_expected_questions"] == 5, em)

    analysis = load(ROOT / "results" / "analysis-summary.json")
    ref_overall_base = analysis["runs"]["reference"]["overall"]["baseline"]
    check("analysis_cross_doc_pair_denominator", ref_overall_base["conflict_pair"]["expected"] == 4, ref_overall_base["conflict_pair"])
    check("analysis_self_conflict_denominator", ref_overall_base["self_conflict_presence"]["expected"] == 1, ref_overall_base["self_conflict_presence"])
    check("analysis_detection_metric_present", "conflict_detection" in ref_overall_base and ref_overall_base["conflict_detection"]["expected"] == 4, ref_overall_base.get("conflict_detection"))
    # P2-3：doc-scope 敏感性臂的质量代价必须落进 analysis（GT 下降）。
    sens_overall = analysis["runs"].get("reference_doc_scope", {}).get("overall", {})
    check("analysis_doc_scope_arm_present", bool(sens_overall), sorted(analysis["runs"]))
    check("analysis_doc_scope_gt_cost", sens_overall.get("lambda_0.0", {}).get("gt_in_final6", {}).get("n", 99) < analysis["runs"]["reference"]["overall"]["lambda_0.0"]["gt_in_final6"]["n"], {
        "doc_scope_lambda0_gt": sens_overall.get("lambda_0.0", {}).get("gt_in_final6"),
        "preserve_lambda0_gt": analysis["runs"]["reference"]["overall"]["lambda_0.0"]["gt_in_final6"],
    })
    policy = load(ROOT / "results" / "policy-vs-baseline.json")
    obs = policy["observable_policy"]
    oracle = policy["oracle_upper_bound"]
    # F1：不再有 policy_correct==18 的硬校验；改为结构校验 + 独立复算。
    check("policy_has_observable_block", "observable_policy" in policy and "correct" in obs, sorted(policy))
    check("policy_has_oracle_block", "oracle_upper_bound" in policy, sorted(policy))
    check("policy_declares_forbidden_inputs", "gov.current_doc_available" in obs["forbidden_inputs"] and "gov.conflict_doc_pair" in obs["forbidden_inputs"], obs["forbidden_inputs"])
    check("policy_counts_consistent", 0 <= obs["correct"] <= obs["questions"] and len(policy["rows"]) == obs["questions"], obs)
    check("oracle_is_upper_bound_not_policy", oracle["correct"] >= obs["correct"], {"oracle": oracle["correct"], "observable": obs["correct"]})
    # 独立复算可观测策略（只用可观测输入）。
    states = {
        m["doc_path"]: {
            "base": m["liveness"].get("human_label") or m["liveness"]["state"],
            "state": m["liveness"]["state"],
            "conflict": m["liveness"]["state"] == "CONFLICT",
        }
        for m in reference.values()
    }
    cross_relations = [
        (r["from_path"], r["to_path"]) for r in seed_manifest["relations"] if r["from_path"] != r["to_path"]
    ]
    recomputed = {}
    for r in action_rows:
        selected = {doc_of(ref) for ref in r["evidence_refs"]}
        recomputed[r["id"]] = observable_policy_action(selected, states, cross_relations)
    for row in policy["rows"]:
        check(f"observable_policy_recomputed:{row['id']}", recomputed[row["id"]] == row["observable_policy_action"], {"recomputed": recomputed[row["id"]], "reported": row["observable_policy_action"]})
    check("policy_rows_cover_questions", {r["id"] for r in policy["rows"]} == {q["id"] for q in questions})
    # P2-7：A2 分支本轮 0 次触发 → 未检验；报告必须这么披露。
    a2 = obs.get("a2_branch", {})
    check("policy_a2_branch_recorded", "primary_hits" in a2 and "secondary_hits" in a2, a2)
    check("policy_a2_branch_untested", a2.get("primary_hits", 0) == 0 and a2.get("secondary_hits", 0) == 0, a2)

    # F11：报告数字一致性（重新从产物推导 + 报告正文包含）。
    report_numbers = load(ROOT / "results" / "report-numbers.json")
    report_text = (ROOT / "report.md").read_text(encoding="utf-8")
    ref_overall = analysis["runs"]["reference"]["overall"]["baseline"]
    expected_numbers = {
        "gt_reference_baseline": f"{ref_overall['gt_in_final6']['n']}/{ref_overall['gt_in_final6']['N']}",
        "observable_policy_correct": f"{obs['correct']}/{obs['questions']}",
        "oracle_upper_bound_correct": f"{oracle['correct']}/{oracle['questions']}",
        "baseline_correct": f"{policy['baseline_correct']}/{policy['questions']}",
        "known_stable_hits": "0/1",
        "explicit_conflicts_doc_to_doc": "6",
        "explicit_conflicts_self": "2",
        "conflict_pair_reference_baseline": f"{ref_overall['conflict_pair']['hit']}/{ref_overall['conflict_pair']['expected']}",
        "self_conflict_presence_reference_baseline": f"{ref_overall['self_conflict_presence']['hit']}/{ref_overall['self_conflict_presence']['expected']}",
        "probe_conflict_detection": f"{em['conflict_detection_questions']}/{em['conflict_detection_expected_questions']}",
        "probe_self_conflict_presence": f"{em['self_conflict_presence_questions']}/{em['self_conflict_presence_expected_questions']}",
        "policy_a2_primary": "0",
    }
    for key, value in expected_numbers.items():
        check(f"report_number_matches:{key}", report_numbers["numbers"][key] == value, {"expected": value, "actual": report_numbers["numbers"].get(key)})
        check(f"report_contains_number:{key}", value in report_text, value)
    check("report_numbers_sidecar_schema", report_numbers["schema_version"] == "gov-bench-v2-report-numbers-v1")

    # Reports and Go validation.
    for rel in ("report.md", "HANDOFF-DATA-ANALYSIS.md", "instruction_ack.json", "results/final-summary.json", "results/contract-self-check.json", "results/per-question-details.md", "results/report-numbers.json"):
        check("exists:" + rel, (ROOT / rel).is_file())
    check("report_discloses_corpus_fact", "无 current doc 是语料事实" in report_text)
    check("report_discloses_no_gov_fuse", "未启用 gov fuse" in report_text)
    check("report_discloses_corpus_internal_only", "internal-only" in report_text and "不外发" in report_text)
    check("report_discloses_stale_branch_untested", "未检验" in report_text and "stale_current_intent" in report_text)
    check("report_discloses_conflict_classification", "6 条 doc↔doc" in report_text and "2 条白皮书自冲突" in report_text)
    check("report_discloses_dimensions_not_gated", "未接入资格门" in report_text)
    check("report_discloses_observable_vs_oracle", "oracle 上界" in report_text)
    # P2-1/P2-2/P2-3/P2-4/P2-5/P2-6/P2-7 的披露断言。
    check("report_discloses_cross_doc_pair_split", "cross-doc pair" in report_text and "self-conflict presence" in report_text)
    check("report_discloses_conflict_detection_vs_action", "conflict_detection_rate" in report_text and "conflict_action_accuracy" in report_text)
    check("report_discloses_meta_question_caveat", "元问题" in report_text and "不等于纯冲突检出" in report_text)
    check("report_discloses_a2_untested", "A2" in report_text and "未检验/不可达" in report_text)
    check("report_discloses_doc_scope_gt_cost", "文档级硬删会摧毁 GT" in report_text)
    check("report_discloses_overlay_counts", "reference overlay 专项计数" in report_text and "不证明 overlay 生效" in report_text)
    check("report_q1_missing_current", "Q1 缺" in report_text and "Q2 缺" in report_text and "Q9 缺" in report_text)
    check("report_q7_q8_same_evidence", "同证据集、不同动作意图" in report_text)
    check("report_cites_q14_sections", "§6.1" in report_text and "§5.3" in report_text)
    check("handoff_not_sent", load(ROOT / "results" / "final-summary.json")["handoff_sent"] is False)
    for name in ("go-build", "go-test", "go-vet", "go-test-overlay"):
        exit_path = ROOT / "results" / f"{name}.exit"
        check(name + "_exit", exit_path.exists() and exit_path.read_text(encoding="utf-8").strip() == "0")
    check("overlay_not_in_production", not (QAQ / "internal" / "bench" / "gov_bench_v2_export_test.go").exists())
    # F8：slots overlay 也只能通过 go -overlay 参与编译，不得落进生产模块。
    #     tools/overlay_check.py 在跑前/跑后都断言这条不变量。
    check("overlay_not_in_production_slots", not (QAQ / "internal" / "bench" / "gov_bench_v2_slots_test.go").exists())

    # Original benchmark immutability.
    original_expected = load(V1 / "results" / "final-summary.json")["original_artifact_sha256"]
    for rel, expected in original_expected.items():
        check("unchanged:" + rel, sha(QAQ / rel) == expected)

    output = {"schema_version": "gov-bench-v2-final-validation-v2", "ok": True, "checks": checks}
    (ROOT / "results" / "final-validation.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "checks": len(checks)}))


if __name__ == "__main__":
    main()
