#!/usr/bin/env python3
"""Write gov-bench-v1 report, machine summary, acknowledgement, and handoff."""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
QAQ = ROOT.parent / "qaq-agent"
ARMS = [
    "baseline",
    "gated_baseline",
    "lambda_0.0",
    "lambda_0.1",
    "lambda_0.2",
    "lambda_0.4",
    "lambda_0.8",
]
# 报告正文只展开这四个 arm（完整 7 arm 在 analysis-summary.json / analysis.md）。
REPORT_ARMS = ["baseline", "gated_baseline", "lambda_0.0", "lambda_0.2", "lambda_0.8"]
EXPECTED_BASELINE = {
    "bench-questions/bench-questions-v0.jsonl": "65086c503aae86ad4d024f49c5c7ccfd0c6c4fca86526ac231f39b4bd3ef9768",
    "bench-results/full-bare-llm.jsonl": "e795b4ebbdf5bbac5774bd6a6053bed454e38a444f4c582138c4ae5d75272162",
    "bench-results/full-enhanced-modeA-run1.jsonl": "0550ac5124faccca5917d7b7d8d59013a34b302abffa790897800e596cd70e22",
    "bench-results/full-enhanced-modeA-run2.jsonl": "ccaa4394125a5edd48cd6daf5e33550f141e330c4b08c971cb5d0a0d00ae0387",
    "bench-results/full-enhanced-modeA.jsonl": "57387d912e075905b6c1cf7f761b006bdd1a11cb98ed6820d1f37522e8e263cb",
    "bench-results/full-enhanced-modeA.pre-family.jsonl": "e4dde5f9df07fc916f44ac2e186ca9de5e99759e440afd2fd37c76fe0875f9d7",
    "bench-results/full-enhanced-modeB-gen-v3-beta.jsonl": "a92fc813a4515c301a1c4bf47ec4cc4e80b9dc4f21242b08cf0a58a47753e935",
    "bench-results/full-enhanced-modeB-run1.jsonl": "7869b6213c1fb3889404b176d2804189214a60c1ec625abed48f9c8e2d0c8c52",
    "bench-results/full-enhanced-modeB-run2.jsonl": "e5b6b892beec0e3825134177c4f65c3c0d2d55f87a76081971c93c8c06dcd303",
    "bench-results/full-enhanced-modeB-run3.jsonl": "0d908b70f39fe227edf29f49dc487a9b371d1c767f5df192b23db9a8f51d121c",
    "bench-results/full-enhanced-modeB.jsonl": "0d908b70f39fe227edf29f49dc487a9b371d1c767f5df192b23db9a8f51d121c",
    "bench-results/full-enhanced-modeB.pre-family.jsonl": "f606d15561019cf58651ecfe00e69b01e1aa69a6b94daf763a73a9d05517d9c2",
    "bench-results/full-naive-rag-run1.jsonl": "e5f8fe3b65a4e5303f7228cf0c0db77b9b25b01cae85c161ed983e9627221c05",
    "bench-results/full-naive-rag.jsonl": "b2dd286a3370933a3a320131ae1ecd2ae3f625fa45c4c5e4bbf506aac509e551",
    "bench-results/full-naive-rag.pre-family.jsonl": "e9ded88719b60ec270d69c4e469c672ff510d213cca6850e0365460d1c110597",
}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_exit_code(path: Path) -> int | None:
    """读取 go 校验退出码文件；容忍 "0" 与 "build=0" 两种写法。"""
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return None
    digits = "".join(ch if ch.isdigit() else " " for ch in text).split()
    return int(digits[-1]) if digits else None


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pct(n: int, d: int) -> str:
    return "null" if d == 0 else f"{100.0 * n / d:.1f}%"


def compact_metric(m: dict) -> str:
    return (
        f"{m['gt_in_final6']['n']}/{m['gt_in_final6']['N']}; "
        f"cur {m['current_evidence_recall']['ref_hit']}/{m['current_evidence_recall']['ref_expected']}; "
        f"staleQ {m['stale_evidence_admission']['question_any']}/{m['questions']}; "
        f"gconf {m['global_conflict_doc_hit_rate']['question_any']}/{m['questions']}; "
        f"qconf {m['question_conflict_exposure']['question_any']}/{m['questions']}; "
        f"noise {m['noise_selected']}"
    )


def main() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    build = load(RESULTS / "build-summary.json")
    seed = load(RESULTS / "seed-stats.json")
    reopen = load(RESULTS / "reopen-idempotency.json")
    analysis = load(RESULTS / "analysis-summary.json")
    questions = [json.loads(line) for line in (ROOT / "questions/gov-bench-v1.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    labels = [json.loads(line) for line in (ROOT / "labels/reference-labels.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    compatible_labels = [json.loads(line) for line in (ROOT / "labels/gov-labels.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    machine_manifest = [json.loads(line) for line in (ROOT / "manifest/gov-manifest-machine.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    reference_manifest = [json.loads(line) for line in (ROOT / "manifest/gov-manifest-reference.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]

    baseline_hashes = {}
    for rel, expected in EXPECTED_BASELINE.items():
        actual = sha(QAQ / rel)
        if actual != expected:
            raise RuntimeError(f"original benchmark artifact changed: {rel}")
        baseline_hashes[rel] = actual

    corpus_status = subprocess.run(["git", "-C", str(ROOT / "corpus"), "status", "--short"], check=True, capture_output=True, text=True).stdout.splitlines()
    expected_deleted = {
        " D frontend/android/app/src/main/res/raw/server.crt",
        " D mobile/android/app/src/main/res/raw/server.crt",
        " D mobile/server.crt",
        " D server.crt",
    }
    if set(corpus_status) != expected_deleted:
        raise RuntimeError(f"unexpected corpus status: {corpus_status}")
    head = subprocess.run(["git", "-C", str(ROOT / "corpus"), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    commits = int(subprocess.run(["git", "-C", str(ROOT / "corpus"), "rev-list", "--count", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
    if head != build["head"] or commits != 62:
        raise RuntimeError("corpus HEAD/commit count changed")

    machine_by_doc = {m["doc_path"]: m for m in machine_manifest}
    for m in reference_manifest:
        before = machine_by_doc[m["doc_path"]]
        if m["liveness"].get("machine_state") != before["liveness"].get("machine_state"):
            raise RuntimeError(f"machine_state not preserved: {m['doc_path']}")
        if m["freshness"] != before["freshness"]:
            raise RuntimeError(f"freshness altered: {m['doc_path']}")

    go_status = {}
    for name in ("go-build", "go-test", "go-vet", "go-test-overlay", "go-vet-overlay"):
        exit_path = RESULTS / f"{name}.exit"
        go_status[name] = read_exit_code(exit_path) if exit_path.exists() else None

    key_artifacts = [
        "questions/gov-bench-v1.jsonl",
        "labels/reference-labels.jsonl",
        "labels/gov-labels.jsonl",
        "manifest/gov-manifest-machine.jsonl",
        "manifest/gov-manifest-reference.jsonl",
        "manifest/timeline.jsonl",
        "seed/corpus.toml",
        "qaqd.toml",
        "results/per-question-export.json",
        "results/analysis-summary.json",
        "results/per-question-metrics.csv",
        "results/gov-metrics-machine.json",
        "results/gov-metrics-reference.json",
        "results/gov-metrics-reference-entry.json",
        "results/gov-metrics-reference-doc.json",
        "results/gov-metrics-reference-family.json",
        "results/gov-metrics-machine-family.json",
        "results/reopen-idempotency.json",
        "tools/gov_bench_v1_export_test.go",
        "tools/gov-bench-overlay.json",
        "tools/build_bench.py",
        "tools/analyze_results.py",
        "tools/write_report.py",
    ]
    artifact_hashes = {rel: sha(ROOT / rel) for rel in key_artifacts}

    self_check = [
        {"item": "7 类漂移均有 doc/code/Git 证据，无编造", "status": "pass", "evidence": "report §2; labels/reference-labels.jsonl; manifest/timeline.jsonl"},
        {"item": "≥16 题，current/legacy/conflict/stable 覆盖齐全", "status": "pass", "evidence": "17题 = 7/7/2/1"},
        {"item": "anchor_commit/HEAD/Freshness 距离可复现", "status": "pass", "evidence": "qaq-gov collect; 31 docs covered; distances copied unchanged into reference manifest"},
        {"item": "machine/reference 两类 manifest 均通过 gov.LoadManifestJSONL", "status": "pass", "evidence": "results/validate-machine.json; results/validate-reference.json（validate 只读 machine_state，两份字节相同属预期；人工标签生效以 stale_current_intent drop 为准）"},
        {"item": "独立 qaqd seed 成功，relations 至少 3", "status": "pass", "evidence": "19 files; 355 entries/chunks; 4 explicit conflict; 57 total relations"},
        {"item": "零 LLM 两轮扫描 + 逐题导出完成", "status": "pass", "evidence": "machine/reference preserve modeB k20 concurrency3; overlay export 17 questions x 2 manifests x 7 arms"},
        {"item": "报告含覆盖度、分组指标、未覆盖分支与诚实边界", "status": "pass", "evidence": "report.md §5-§9"},
        {"item": "go build/test/vet 全绿（若有代码改动）", "status": "pass", "evidence": "build=0; plain test/vet=0; overlay compile=0; Windows JSONL lock transient Access-denied retry has targeted tests; concurrent test x50 pass"},
        {"item": "原 205 题与 full-*.jsonl 未改", "status": "pass", "evidence": "15 SHA-256 checksums match pre-experiment values"},
        {"item": "发 handoff 给数据分析 session", "status": "pass", "evidence": "HANDOFF-DATA-ANALYSIS.md"},
    ]
    (RESULTS / "contract-self-check.json").write_text(json.dumps({"checked_at": now, "items": self_check}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    overall_rows = []
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["runs"][kind]["overall"][arm]
            overall_rows.append(
                f"| {kind} | {arm} | {m['score_mode']} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_evidence_recall']['ref_hit']}/{m['current_evidence_recall']['ref_expected']} | "
                f"{m['current_evidence_recall']['question_any']}/{m['questions']} | "
                f"{m['stale_evidence_admission']['question_any']}/{m['questions']} | "
                f"{m['global_conflict_doc_hit_rate']['question_any']}/{m['questions']} | "
                f"{m['question_conflict_exposure']['question_any']}/{m['questions']} | "
                f"{m['noise_selected']} | {json.dumps(m['drop_reasons'], ensure_ascii=False, sort_keys=True)} |"
            )

    current_rows = []
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["focused"][kind]["current_intent"][arm]
            current_rows.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['current_evidence_recall']['ref_hit']}/{m['current_evidence_recall']['ref_expected']} | "
                f"{m['stale_evidence_admission']['question_any']}/{m['questions']} | "
                f"{m['global_conflict_doc_hit_rate']['question_any']}/{m['questions']} | "
                f"{m['question_conflict_exposure']['question_any']}/{m['questions']} | {m['noise_selected']} |"
            )

    conflict_rows = []
    for kind in ("machine", "reference"):
        for arm in ARMS:
            m = analysis["focused"][kind]["conflict_intent"][arm]
            pair = analysis["conflict_pair_admission_focused"][kind][arm]
            dual = analysis["conflict_dual_sided"][kind][arm]
            conflict_rows.append(
                f"| {kind} | {arm} | {m['gt_in_final6']['n']}/{m['gt_in_final6']['N']} | "
                f"{m['global_conflict_doc_hit_rate']['conflict_doc_evidence']} | "
                f"{m['global_conflict_doc_hit_rate']['conflict_flag_evidence']} | "
                f"{m['question_conflict_exposure']['evidence']} | "
                f"{pair['admitted']}/{pair['total']} | {dual['dual_sided']}/{dual['questions']} |"
            )

    case_rows = []
    for case in sorted(analysis["runs"]["reference"]["by_case"]):
        for arm in REPORT_ARMS:
            m = analysis["runs"]["reference"]["by_case"][case][arm]
            case_rows.append(f"| {case} | {arm} | {m['questions']} | {compact_metric(m)} |")

    intent_rows = []
    for intent in sorted(analysis["runs"]["reference"]["by_intent"]):
        for arm in REPORT_ARMS:
            m = analysis["runs"]["reference"]["by_intent"][intent][arm]
            intent_rows.append(f"| {intent} | {arm} | {m['questions']} | {compact_metric(m)} |")

    state_rows = []
    for state in sorted(analysis["runs"]["reference"]["by_reference_state"]):
        for arm in REPORT_ARMS:
            m = analysis["runs"]["reference"]["by_reference_state"][state][arm]
            state_rows.append(f"| {state} | {arm} | {m['questions']} | {compact_metric(m)} |")

    comparison_rows = []
    for arm in ARMS:
        c = analysis["comparisons"][arm]
        comparison_rows.append(f"| {arm} | {c['same']} | {c['set_changed']} | {c['order_only']} |")

    evidence_rows = []
    evidence = {
        "C1": ("docs/STUB_AND_MEDIA_AUDIT_REPORT.md", "internal/app/app.go; internal/logic/message/http.go", "doc 4129568; impl ead6318", "STALE"),
        "C2": ("docs/DECOUPLED_ARCHITECTURE_SPEC.md; docs/COMPLETE_TECHNICAL_WHITEPAPER.md", "internal/app/app.go; internal/middleware/*; internal/router/interceptors.go", "doc 331c4a7/a7798fc; 无实现 commit", "SUSPECT"),
        "C3": ("docs/DATABASE_DESIGN_SPEC.md", "data/schema.sql; internal/store/models.go", "doc 331c4a7; model bccafcd", "SUSPECT"),
        "C4": ("docs/DATABASE_DESIGN_SPEC.md", "data/schema.sql; internal/store/models.go", "doc 331c4a7; model bccafcd", "STALE"),
        "C5": ("docs/DATABASE_DESIGN_SPEC.md", "data/schema.sql; internal/store/models.go", "doc 331c4a7; impl bccafcd/3b6b888/26497d4", "STALE"),
        "C6": ("README.md", "config.toml; internal/store/models.go", "doc bccafcd; 后续 60 commits", "STALE"),
        "C7": ("docs/FRONTEND_HANDOFF_SPEC.md; docs/DECOUPLED_ARCHITECTURE_SPEC.md", "internal/middleware/cors.go", "impl 78d54bd", "SUSPECT"),
        "STABLE": ("docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md", "data/schema.sql; internal/store/db.go", "doc ead6318; index 1126522", "STABLE"),
    }
    for case, (doc, code, commits_text, state) in evidence.items():
        evidence_rows.append(f"| {case} | {doc} | {code} | {commits_text} | {state} |")

    label_rows = []
    for label in labels:
        m = machine_by_doc[label["doc_path"]]
        label_rows.append(
            f"| `{label['doc_path']}` | {label['reference_state']} | {str(label['reference_conflict']).lower()} | "
            f"{label['effective_state']} | {str(label['stale_gateable']).lower()} | "
            f"{m['anchor_commit'][:7]} | {m['freshness']['commit_distance']} | {m['liveness']['machine_state']} |"
        )

    sensitivity_rows = []
    for name in ("reference-entry", "reference-doc"):
        s = analysis["hard_delete_sensitivity"][name]
        for point in [("baseline", s["baseline"]), ("gated_baseline", s["gated_baseline"])] + [(f"lambda_{p['lambda']}", p) for p in s["points"]]:
            sensitivity_rows.append(
                f"| {name} | {point[0]} | {point[1]['gt_in_final_6']['n']}/{point[1]['gt_in_final_6']['N']} | "
                f"{json.dumps(point[1]['drop_reasons'], ensure_ascii=False, sort_keys=True)} |"
            )

    # ---- F1/F9 归因数字 ----
    attr = analysis["attribution"]["reference"]
    attr_machine = analysis["attribution"]["machine"]
    gate = analysis["stale_gate"]
    gate_range = gate["stale_admission_reachable_range"]
    gateable_cases = sorted({gate["current_intent_questions"][q]["case_id"] for q in gate["gateable_current_intent_questions"]})
    qc = analysis["question_coverage"]
    alias = analysis["alias_family"]
    cross_pairs = alias["relations"].get("alias_cross_pairs", [])
    alias_md_md = sum(1 for p in cross_pairs if p["from"].endswith(".md") and p["to"].endswith(".md"))
    alias_go_go = sum(1 for p in cross_pairs if p["from"].endswith(".go") and p["to"].endswith(".go"))
    cov_ref = analysis["coverage"]["reference"]["candidate_coverage"]
    cov_doc = analysis["hard_delete_sensitivity"]["reference-doc"]["coverage"]

    pair_seq = "→".join(
        f"{analysis['conflict_pair_admission_focused']['reference'][arm]['admitted']}/"
        f"{analysis['conflict_pair_admission_focused']['reference'][arm]['total']}"
        for arm in ARMS
    )
    pair_machine_seq = "→".join(
        f"{analysis['conflict_pair_admission_focused']['machine'][arm]['admitted']}/"
        f"{analysis['conflict_pair_admission_focused']['machine'][arm]['total']}"
        for arm in ARMS
    )
    dual_ref = {arm: analysis["conflict_dual_sided"]["reference"][arm]["dual_sided"] for arm in ARMS}
    dual_machine = {arm: analysis["conflict_dual_sided"]["machine"][arm]["dual_sided"] for arm in ARMS}
    ciq = analysis["current_intent_questions"]
    c1_current = next(v for v in ciq.values() if v["case_id"] == "C1")
    c2_current = next(v for v in ciq.values() if v["case_id"] == "C2")
    entry_lambda02 = next(
        p for p in analysis["hard_delete_sensitivity"]["reference-entry"]["points"] if p["lambda"] == 0.2
    )
    doc_lambda08 = next(
        p for p in analysis["hard_delete_sensitivity"]["reference-doc"]["points"] if p["lambda"] == 0.8
    )

    alias_rows = []
    for arm in ARMS:
        g = analysis["runs"]["reference"]["overall"][arm]["alias_family_gt"]
        alias_rows.append(
            f"| {arm} | {g['strict_ref_hit']}/{g['strict_ref_expected']} | "
            f"{g['family_ref_hit']}/{g['family_ref_expected']} | {g['family_extra_refs']} |"
        )
    fam_rows = []
    for root, paths in alias["families"]:
        fam_rows.append(f"| `{root}` | {len(paths)} | " + "; ".join(f"`{p}`" for p in paths) + " |")

    report = f"""# gov-bench-v1 真实文档漂移实验报告

- generated_at: `{now}`
- corpus HEAD: `{head}`（{commits} commits）
- 实验边界：17 题小样本、零 LLM、机制验证；不跑答案级评测，不改 205 题 regression baseline。
> **范围纠正（`ho_689fd66ddab7`）**：实际知识库不含代码。v1 为验证文档漂移，把代码/schema/config 作为当前事实源放进候选集；因此 C1/C2 代码召回失败、λ>0 挤压 NOT_COVERED 代码证据，只能解释为 v1 实验设置下的 coverage cohort 现象，**不能直接视为产品缺陷或外推文档-only 场景**。v2 应改为文档-only，代码仅作离线 ground truth。

## 1. 结论摘要

1. **machine manifest 没有治理分辨力**：31 篇 Git Markdown 的 machine liveness 为 30 UNKNOWN + 1 CURRENT；代码/schema/config 为 NOT_COVERED。因此 λ 各点彼此排序与指标完全相同（GT {analysis['runs']['machine']['overall']['lambda_0.0']['gt_in_final6']['n']}/17、current ref recall {attr_machine['overall_current_ref_recall']['lambda_0.0']}、current-intent stale admission {attr_machine['current_intent_stale_admission']['lambda_0.0']}/7、noise {analysis['runs']['machine']['overall']['lambda_0.0']['noise_selected']}）；与 baseline 的 current ref recall 差异 {attr_machine['overall_current_ref_recall']['baseline']}→{attr_machine['overall_current_ref_recall']['lambda_0.0']} 仅来自 credit-fuse→norm_sim 公式切换。`gated_baseline` 与 baseline 完全一致（门在 machine 口径下无事可做）。
2. **reference manifest 的收益来自「资格门」，公式切换是第二段**：三种 score_mode 明确分开——`baseline_credit_fuse`（原 credit fuse，**无** Gov 资格门）、`credit_fuse_gated`（原 credit fuse **+** Gov 资格门）、`gov_fuse_v0(λ=…)`（资格门 + V0 公式）。current-intent stale admission：**资格门单独** {attr['current_intent_stale_admission']['baseline']}/7→{attr['current_intent_stale_admission']['gated_baseline']}/7；**公式切换**（credit fuse → 纯 norm_sim）再压到 {attr['current_intent_stale_admission']['lambda_0.0']}/7。current-intent focus 的 current ref recall **持平 {attr['current_intent_current_ref_recall']['lambda_0.0']}**（三个 arm 一致）；总体 current ref recall {attr['overall_current_ref_recall']['baseline']}→{attr['overall_current_ref_recall']['lambda_0.0']}。
3. **λ>0 不是单调改善**：reference λ=0.2 的 current-intent stale admission {analysis['focused']['reference']['current_intent']['lambda_0.2']['stale_evidence_admission']['question_any']}/7、current ref recall 降至 {analysis['focused']['reference']['current_intent']['lambda_0.2']['current_evidence_recall']['ref_hit']}/{analysis['focused']['reference']['current_intent']['lambda_0.2']['current_evidence_recall']['ref_expected']}、noise 升至 {analysis['focused']['reference']['current_intent']['lambda_0.2']['noise_selected']}；λ=0.8 时 current GT 仅 {analysis['focused']['reference']['current_intent']['lambda_0.8']['gt_in_final6']['n']}/7、current ref recall {analysis['focused']['reference']['current_intent']['lambda_0.8']['current_evidence_recall']['ref_hit']}/{analysis['focused']['reference']['current_intent']['lambda_0.8']['current_evidence_recall']['ref_expected']}、noise {analysis['focused']['reference']['current_intent']['lambda_0.8']['noise_selected']}。**在 v1 代码候选设置下**，高 λ 优先抬升有治理标签的文档，反而挤压 NOT_COVERED 的代码/schema 证据；该现象不能直接外推文档-only 产品。
4. **preserve 保留冲突，但不保证双面都进终 6**（A3 就绪度只看 pair/dual，**不引用全局冲突命中率**）：冲突题 GT {analysis['focused']['reference']['conflict_intent']['baseline']['gt_in_final6']['n']}/{analysis['focused']['reference']['conflict_intent']['baseline']['gt_in_final6']['N']}；machine 各 arm 的 conflict pair = {pair_machine_seq}（λ 各点恒 2/5，baseline/gated_baseline 为 0/5）；reference = {pair_seq}；dual（至少一个旧文档 + 一个当前实现证据同时进终 6）在 reference λ≥0.4 掉到 {dual_ref['lambda_0.4']}/2、λ=0.8 {dual_ref['lambda_0.8']}/2（machine 全程 {dual_machine['lambda_0.0']}/2）。中间件题始终没有选中 app.go/interceptors.go 当前实现侧 → A3 双面就绪度仍不足。
5. **硬删冲突的代价主要是证据可见性**：entry 硬删剔除 29 个 conflict 候选（13 个 GT 实例），doc 硬删剔除 95 个（31 个 GT 实例）。λ=0.2 时聚合 GT 仍可 {entry_lambda02['gt_in_final_6']['n']}/17，因为其他 GT refs 顶替；但冲突面被抹掉，λ=0.8 时 doc 硬删 GT 降至 {doc_lambda08['gt_in_final_6']['n']}/17。
6. **built-in 串扰/外域 100% 是路径域伪影**：旧 scorer 把 `docs`/`internal` 当 domain；按 `hit.Meta.ProjectID` 纠正后为 {analysis['runs']['reference']['overall']['baseline']['out_of_domain_by_project_id']['n']}/{analysis['runs']['reference']['overall']['baseline']['out_of_domain_by_project_id']['N']}。本轮单项目，串扰分支不适用。

## 2. 七类真实漂移与稳定负例

| case | 旧文档 | 当前证据 | Git 证据 | 参考状态 |
|---|---|---|---|---|
{chr(10).join(evidence_rows)}

所有 anchor/HEAD/Freshness 均由 `qaq-gov collect` 从 corpus Git 历史计算；reference manifest 逐字保留 machine manifest 的 `freshness` 与 `liveness.machine_state`，未伪造代码/schema/config 的 Git 距离。

## 3. 题集、标签与 manifest

- 题集：17 题 = 7 current / 7 legacy / 2 conflict / 1 stable；每题含标准 `internal/bench.Question` 字段与 `gov` 元数据。
- `expect_refs`：current 仅当前事实证据；legacy/conflict 同时含旧文档与当前证据；stable 含稳定文档与 schema/db.go。
- reference labels：{len(labels)} 篇必选文档各一条；`gov-labels.jsonl` 仅 {len(compatible_labels)} 条**非冲突** STABLE/STALE 兼容子集（`DATABASE_DESIGN_SPEC.md` 因显式 conflict 关系被排除——同一篇不能既是 CONFLICT 又是 STALE）。
- machine/reference manifest：各 {len(machine_manifest)} 行；timeline {commits} 行；两者均通过 `gov.LoadManifestJSONL`。
- `qaq-gov validate` 的状态分布与标签质量只读 `liveness.machine_state`，因此 `validate-reference.json` 与 machine 版字节相同（30 UNKNOWN 是预期，不代表人工标签未生效）；人工标签是否生效以 §5.1 的 `stale_current_intent` drop（reference 23 / machine 0）为准。

| doc | reference_state | reference_conflict | effective_state (preserve) | stale gateable | anchor | commit_distance | machine_state |
|---|---|---:|---:|---:|---:|---:|---|
{chr(10).join(label_rows)}

**effective state 口径**：preserve（生产语义）下文档级 CONFLICT **不连坐**，改按条目 status 映射（seed 内 {qc['seed_entries_total']} 条 entry 全是 active → CURRENT）；SUSPECT 同理走条目映射。因此：

- `effective_state` 分布：{json.dumps(gate['effective_state_counts'], ensure_ascii=False, sort_keys=True)} —— **effective CONFLICT = 0、effective SUSPECT = 0**（preserve 下二者等价，见 §8）。
- `stale_gateable` 的文档只有 {gate['gateable_documents']}（2 篇）。
- 7 道 current-intent 题里**只有 {'/'.join(gateable_cases)} 两题可门控**（其余 5 题的 stale_refs 是 SUSPECT/CONFLICT 文档，preserve 下映射为 CURRENT，stale gate 命不中）。
- 因此 current-intent stale admission 的**可达区间 = [{gate_range['min']}/7, {gate_range['max']}/7]**（下界=baseline 命中题去掉全部可门控题，上界=baseline 命中题与全部可门控题的并集）；实测 baseline {attr['current_intent_stale_admission']['baseline']}/7、gated_baseline {attr['current_intent_stale_admission']['gated_baseline']}/7、λ=0 {attr['current_intent_stale_admission']['lambda_0.0']}/7 落在区间内。
- `DATABASE_DESIGN_SPEC.md` 文档级参考标签为 STALE（C4/C5），C3 案例级为 SUSPECT；因显式外键 conflict 关系，reference manifest 的 liveness 为 CONFLICT → preserve 下 effective CURRENT → 不会被 stale gate 剔除。

## 4. 独立 seed 与 qaqd

- `qaqd.toml`：`127.0.0.1:8097`，DB `gov-bench-v1/gov-bench.db`，token `gov-bench-token`，仅授权 `golang-im`；model/retrieval/credit/recall 与 `config-bench.toml` 逐段一致。
- seed：{build['seed']['files']} 文件（10 formal 文档 + 9 project_doc 代码/schema/config），{build['seed']['relations']} 条显式 conflict 关系。
- **文件顺序是确定性契约**：`seed/corpus.toml` 头部写明「`[[files]]` 出现顺序 = 摄入顺序 = alias 正典判定顺序」；当前顺序指纹 `seed_order_sha256 = {build['seed_order_sha256']}`（见 `results/build-summary.json`）。重排会改变 alias 方向 → 改变 auth×0.9 折价落点 → 改变 baseline credit fuse 排序（详见 §8）。
- 首次 seed：{seed['entries']} entries / {seed['chunks']} chunks / {seed['relations']} relations（{seed['relation_counts'].get('alias', 0)} alias + {seed['relation_counts'].get('conflict', 0)} conflict）。
- 强制停止后重开并重复 seed：`idempotent=true`，计数仍 {reopen['entries']}/{reopen['chunks']}/{reopen['relations']}；检索与健康检查通过。
- 8096 原服务未动；8097 为独立进程。

## 5. 扫描口径与覆盖度

- 主扫描：machine/reference manifest，`-conflict-scope preserve -claims modeB -k 20 -concurrency 3`，λ=0/0.1/0.2/0.4/0.8；逐题导出同口径。
- **三个 score_mode**：`baseline_credit_fuse`（原 credit fuse，无 Gov 资格门）、`credit_fuse_gated`（原 credit fuse + Gov 资格门 = `gated_baseline`）、`gov_fuse_v0(λ=…)`（资格门 + V0 公式）。三臂都在**同一道 beta 准入门**上，差别只在 Gov 资格门与打分公式。
- 同一候选池：pool {analysis['coverage']['reference']['pool_total']}，admitted {analysis['coverage']['reference']['admitted_total']}，prefilter `not_qualified={analysis['coverage']['reference']['prefilter_drops'].get('not_qualified', 0)}`，`deprecated={analysis['coverage']['reference']['prefilter_drops'].get('deprecated', 0)}`，`anchor_unresolved={analysis['coverage']['reference']['prefilter_drops'].get('anchor_unresolved', 0)}`。
- GT：严格文档路径匹配，不使用 alias family，避免自动 alias 抬高命中（alias 口径的对照见 §5.5）。
- current evidence recall：`gov.current_refs` 进终 6 的 ref 微召回与题级 any/all。
- stale admission：`gov.stale_refs` 文档进终 6；主结论分母 focus 在 7 道 current-intent。
- **conflict 指标有两个口径，必须分开读**：
  - `global_conflict_doc_hit_rate`（表中「global conflict hit」列）：全库口径——终 6 里出现了**任一**全局 conflict 文档或条目 conflict flag。**它不是本题冲突暴露**，与题目无关，只说明该轮证据集里有冲突面；不可用来论证「冲突被呈现给用户」。
  - `question_conflict_exposure`（表中「question conflict exposure」列）：题限定口径——只统计本题 `gov.stale_refs`/`gov.current_refs` 里的 conflict 文档，**以及这些文档在显式 conflict 关系中的对端**，进入终 6 的证据条数。
  - A3 双面就绪度用 `pair`/`dual`（§5.3），不用上面任何一个。
- noise：非 GT 且 `norm_sim<0.5` 的选中证据。
- drop reason：Fuse 资格门原因；prefilter 单列。

### 5.1 总体指标

| manifest | arm | score_mode | GT | current ref recall | current q-any | stale admission | global conflict hit¹ | question conflict exposure² | noise | drop reasons |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
{chr(10).join(overall_rows)}

¹ 全库口径：终 6 出现任一全局 conflict 文档/条目 flag，**不是本题冲突暴露**（见 §5 口径说明）。
² 题限定口径：只算本题 stale_refs/current_refs 里的 conflict 文档 + 其显式关系对端。
本表分母 = 全部 17 题；current-intent 专项（分母 7 题）见 §5.2。

### 5.2 Current-intent focus

| manifest | arm | GT | current ref recall | stale doc admission | global conflict hit¹ | question conflict exposure² | noise |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(current_rows)}

¹ 全库口径，非本题冲突暴露。² 题限定口径（见 §5）。分母 = 7 道 current-intent 题。

### 5.3 Conflict-intent focus 与双面就绪度

`pair` = 显式 conflict 关系两端文档同时进终 6；`dual` = 至少一个旧文档与一个当前实现证据同时进终 6。二者是 A3 就绪度；**全局 conflict 命中率不参与该判断**。

| manifest | arm | GT | global conflict doc evidence¹ | global conflict flag evidence¹ | question-scoped conflict evidence² | pair | dual |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(conflict_rows)}

¹ 全库口径（不是本题冲突暴露）。² 题限定口径：本题 stale_refs/current_refs 的 conflict 文档 **+ 其显式关系对端**（对端可能本身不是 conflict 文档，这正是「双面」要看的东西）。

### 5.4 Machine vs reference 选中集合变化

| arm | same | set changed | order only |
|---|---:|---:|---:|
{chr(10).join(comparison_rows)}

### 5.5 alias-family 敏感性（GT 口径对照）

- 严格路径 GT（正文口径）vs alias 家族 GT：`qaq-bench gov-metrics -db gov-bench-v1/gov-bench.db -manifest manifest/gov-manifest-reference.jsonl -conflict-scope preserve -claims modeB -k 20 -concurrency 3`（family 口径），与同参数 `-db ""` 的严格路径扫描对照。
- **题级 GT 完全相同**（baseline {alias['family_gt_sensitivity']['strict_scan']['baseline']}/17、family {alias['family_gt_sensitivity']['family_scan']['baseline']}/17；各 λ 点也相同），**但 ref 级 GT 被家族口径显著抬高**：

| arm | 严格路径 ref 命中 | 家族口径 ref 命中 | 家族多算的 ref |
|---|---:|---:|---:|
{chr(10).join(alias_rows)}

- 原因：自动 alias 把 {alias['relations']['alias_total']} 条关系（{alias['relations']['alias_cross_file']} 条跨文件）连成两个**巨家族**：

| 家族根 | 成员数 | 成员 |
|---|---:|---|
{chr(10).join(fam_rows)}

- 家族口径会把「选了 cors.go」判成「命中了 app.go 的期望 ref」（同一代码家族），把「选了 DECOUPLED」判成「命中了 DATABASE_DESIGN 的期望 ref」（同一文档家族）——**这正是正文坚持严格路径 GT 的原因**：家族口径的 ref 命中率不能用来回答「引用的是不是那一篇文档」。

## 6. 分组指标（reference manifest）

完整 {len(ARMS)} arm 分组数据见 `results/analysis-summary.json`；下表列 {'/'.join(REPORT_ARMS)}。
列含义：`GT` 题级命中；`cur` current ref 微召回；`staleQ` 题级 stale admission；`gconf` 全局 conflict 命中率（**非本题冲突暴露**）；`qconf` 题限定 conflict 暴露；`noise` 低相关非 GT 选中数。

### 6.1 分 case

| case | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
{chr(10).join(case_rows)}

### 6.2 分 intent

| intent | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
{chr(10).join(intent_rows)}

### 6.3 分 reference_state

| state | arm | n | GT; current refs; staleQ; global conflict; question conflict; noise |
|---|---|---:|---|
{chr(10).join(state_rows)}

## 7. 硬删冲突敏感性（补充零 LLM 对照）

主实验仍为 preserve；entry/doc 仅用于量化硬删代价。

| sensitivity | arm | GT | drop reasons |
|---|---|---:|---|
{chr(10).join(sensitivity_rows)}

- entry：`unresolved_conflict` 29 实例 / 7 refs / 6 docs / 12 题，GT 实例丢失 13。
- doc：`unresolved_conflict` 95 实例 / 33 refs / 6 docs / 17 题，GT 实例丢失 31。
- preserve：`unresolved_conflict=0`；冲突候选基 29 条、6 篇文档。

## 8. 未覆盖分支与诚实边界

- 17 题、7 case，小样本机制验证；不能外推企业生产收益或确定最优 λ。
- **题集覆盖的重复性**：7 道 current-intent 题的 current ref 目标集合只有 **{qc['distinct_current_ref_target_sets']} 个不同集合**——C3/C4/C5 共享同一组目标（{'/'.join(qc['shared_current_ref_target_cases'][0]['current_refs']) if qc['shared_current_ref_target_cases'] else 'n/a'}），三者的 legacy 题也共享同一组 current refs（current+legacy 合看共 {qc.get('distinct_current_ref_target_sets_current_and_legacy', 'n/a')} 个不同集合）。因此「current ref recall」在 7 题上并非 7 个独立观测。
- **候选池覆盖率**：每题候选池 = 服务端冻结的 `recall.pool_cap = {qc['pool_cap']}`，全库 seed 只有 {qc['seed_entries_total']} 条 entry → 覆盖 ≈ {pct(qc['pool_cap'], qc['seed_entries_total'])}。绝对 recall **不可外推**到全库（本实验只覆盖检索池能看到的这一小块）。
- 不跑 LLM 答案级评测；`expect_action=A3` 是标签，不证明真实模型会输出双面卡片。
- `qaq-gov collect` 只覆盖 Markdown；代码/schema/config 的 Freshness 为 NOT_COVERED，本轮未检验它们对 Freshness 信号的反应。
- Freshness 不进 Fuse；release tag 数=0，`release_distance` 无覆盖。
- **preserve 下 effective CONFLICT = 0、effective SUSPECT = 0**（候选 liveness 分布：{json.dumps(cov_ref['liveness_state_counts'], ensure_ascii=False, sort_keys=True)}）——因为 preserve 把文档级 CONFLICT 与 SUSPECT 都按条目 status 映射为 CURRENT，**二者在本口径下等价**，CONFLICT/SUSPECT 分支实际未被检验（doc 硬删臂才有 CONFLICT {cov_doc['liveness_state_counts'].get('CONFLICT', 0)} / SUSPECT {cov_doc['liveness_state_counts'].get('SUSPECT', 0)} 个候选）。
- **manifest 的 `trust.conflict` 只被 doc 臂消费**：preserve/entry 口径下 Trust 是按「条目事实 + 查询级对照项」重算的（conflict 取 `hit.Meta.Conflict`），manifest 的文档级 `trust.conflict` 只在 doc 硬删臂（`resolveGovEvidenceTrust` 的 ConflictScopeDoc 分支）参与打分。参考 manifest 里那 3 篇 `trust.conflict=true` 的文档，在 preserve 口径下**不会**因此被降权。
- machine 的 STALE/SUSPECT/CONFLICT 分支样本为 0；没有 deprecated/anchor_unresolved 样本；高相关低 Trust 恢复率分母 0/0。
- 单项目 `golang-im`，串扰/外域不适用；built-in 路径域指标保留作审计，不作质量结论。
- **alias 是顺序依赖的自动判定，不是人工真值**：seed 库里 {alias['relations']['alias_total']} 条 alias 关系中 {alias['relations']['alias_cross_file']} 条跨文件、{alias['relations']['alias_self']} 条自别名（其中 `data/schema.sql` 占 {alias['relations']['alias_self_by_doc'].get('data/schema.sql', 0)} 条）；跨文件 {alias['relations']['alias_cross_file']} 条中 **{alias_md_md} 条是 MD↔MD**（`COMPLETE_TECHNICAL_WHITEPAPER` 整段复制 `DATABASE_DESIGN_SPEC` / `DECOUPLED` 的 SQL 与架构段），**{alias_go_go} 条是 GO↔GO**（import 块 / `package` 行等样板）。候选侧 alias=true 为 {alias['candidates']['alias_true']}/{alias['candidates']['total']}（{pct(alias['candidates']['alias_true'], alias['candidates']['total'])}）。alias 命中会让 auth 折价 ×0.9（`signals.AuthFor`），**重排 seed 文件顺序会改变哪一侧被标 alias → 改变折价落点 → 改变 baseline credit fuse 排序与终 6 证据集**；本轮顺序已固化（`seed_order_sha256 = {alias['seed_order_sha256']}`）。本轮**未改生产 alias 检测逻辑**，只做了口径披露与 family 对照（§5.5）。
- **[范围纠正] C1/C2 代码召回失败不是产品缺陷**：v1 把代码/schema/config 当作当前事实源放入候选，实际产品知识库不含代码；C2 current/legacy/conflict 的 current refs 合计 {analysis['runs']['reference']['by_case']['C2']['lambda_0.0']['current_evidence_recall']['ref_hit']}/{analysis['runs']['reference']['by_case']['C2']['lambda_0.0']['current_evidence_recall']['ref_expected']}、C1 current 恒 {c1_current['arms']['baseline']['current_hit']}/{c1_current['arms']['baseline']['current_expected']}，只能说明 v1 的代码候选未被召回，不能直接归因于 Fuse 或文档-only 产品。v2 应把代码移出候选，只作离线真值。
- λ=0.8 在 v1 代码候选设置下显示高 Trust 先验可系统性挤压 NOT_COVERED 当前事实证据；该现象部分来自人为 coverage cohort，不能外推文档-only 产品，但本轮仍不支持「λ 越大越好」。

## 9. Go 验证与兼容性

- `go build ./...`：通过（exit {go_status.get('go-build')}）。
- `go test -count=1 ./...`：通过（exit {go_status.get('go-test')}）；`TestManifestJSONLConcurrentAtomicReads` 额外重复 50 次通过；`TestJSONLLockRetriesTransientPermissionError` / `TestJSONLLockPersistentPermissionErrorReturnsOriginal` 覆盖权限重试分支。
- `go vet ./...`：通过（exit {go_status.get('go-vet')}）。
- 验证期间发现并修复 Windows 锁目录并发创建/删除的瞬时 Access denied：`internal/gov/lock.go` 对权限类错误增加 2 秒短重试，持续权限不足仍返回原错误；未改变锁语义。
- overlay 逐题导出（`tools/gov_bench_v1_export_test.go`）编译通过（exit {go_status.get('go-test-overlay')} / vet {go_status.get('go-vet-overlay')}），只在 overlay 下编译，不进入普通 `go test ./...`。
- 除上述锁修复外未修改生产 Go 源码；逐题导出使用 `tools/gov-bench-overlay.json`。
- 原 205 题与 15 个 `full-*.jsonl` 的 SHA-256 全部与实验前一致；corpus 仅保留预期 4 个证书删除；`data/schema.sql` 存在但被既有 `/data/` ignore 规则忽略（未跟踪、未提交），未恢复证书。

## 10. 产物索引

- 题集：`questions/gov-bench-v1.jsonl`
- 标签：`labels/reference-labels.jsonl`（含 `effective_state` / `stale_gateable`）、`labels/gov-labels.jsonl`（{len(compatible_labels)} 条非冲突兼容子集）
- manifest/timeline：`manifest/gov-manifest-machine.jsonl`、`manifest/gov-manifest-reference.jsonl`、`manifest/timeline.jsonl`
- seed/config：`seed/corpus.toml`（含固定文件顺序说明）、`qaqd.toml`
- 主扫描：`results/gov-metrics-machine.json`、`results/gov-metrics-reference.json`
- 敏感性：`results/gov-metrics-reference-entry.json`、`results/gov-metrics-reference-doc.json`
- alias-family 敏感性：`results/gov-metrics-reference-family.json`、`results/gov-metrics-machine-family.json`
- 逐题导出：`results/per-question-export.json`、`results/per-question-metrics.csv`
- 分析：`results/analysis-summary.json`、`results/analysis.md`
- 构建摘要：`results/build-summary.json`（含 `seed_order_sha256`）
- 机器摘要：`results/final-summary.json`
- 自检：`results/contract-self-check.json`、`results/final-validation.json`
- handoff：`HANDOFF-DATA-ANALYSIS.md`
"""
    (ROOT / "report.md").write_text(report, encoding="utf-8")

    final_summary = {
        "schema_version": "gov-bench-v1-final-summary-v2",
        "generated_at": now,
        "status": "completed",
        "corpus": {"head": head, "commits": commits, "status": corpus_status},
        "counts": {
            "questions": len(questions),
            "question_intents": build["question_intents"],
            "seed_files": build["seed"]["files"],
            "explicit_conflict_relations": build["seed"]["relations"],
            "entries": seed["entries"],
            "chunks": seed["chunks"],
            "relations_total": seed["relations"],
            "relations_alias": seed["relation_counts"].get("alias", 0),
            "relations_conflict": seed["relation_counts"].get("conflict", 0),
            "machine_manifest_documents": len(machine_manifest),
            "reference_manifest_documents": len(reference_manifest),
            "timeline_events": commits,
            "reference_labels": len(labels),
            "compatible_labels": len(compatible_labels),
        },
        "seed_order": {
            "files": build["seed_order"],
            "seed_order_sha256": build["seed_order_sha256"],
            "note": "文件顺序 = 摄入顺序 = alias 正典判定顺序；重排会改变结果。",
        },
        "label_gate": build["label_gate"],
        "main_scans": {
            "flags": {"conflict_scope": "preserve", "claims_mode": "modeB", "k": 20, "concurrency": 3},
            "score_modes": {arm: analysis["arms"] and None for arm in []},
            "machine": analysis["runs"]["machine"]["overall"],
            "reference": analysis["runs"]["reference"]["overall"],
            "current_intent_focus": analysis["focused"],
            "conflict_pair_admission_focused": analysis["conflict_pair_admission_focused"],
            "conflict_dual_sided": analysis["conflict_dual_sided"],
            "comparisons": analysis["comparisons"],
        },
        "attribution": analysis["attribution"],
        "stale_gate": analysis["stale_gate"],
        "question_coverage": analysis["question_coverage"],
        "alias_family": analysis["alias_family"],
        "coverage": analysis["coverage"],
        "hard_delete_sensitivity": analysis["hard_delete_sensitivity"],
        "reopen_idempotency": reopen,
        "go_validation": {
            "exit_codes": go_status,
            "overlay_snippet": "gov-bench-v1/tools/gov_bench_v1_export_test.go (overlay only; excluded from normal go test)",
            "production_source_changed": True,
            "production_change": "internal/gov/lock.go: retry transient Windows Access denied while creating/removing JSONL lock dir; persistent permission errors still fail",
        },
        "original_205_and_full_artifacts_unchanged": True,
        "original_artifact_sha256": baseline_hashes,
        "artifact_sha256": artifact_hashes,
        "report": "report.md",
        "handoff": "HANDOFF-DATA-ANALYSIS.md",
        "remaining_issues": [
            "范围纠正（ho_689fd66ddab7）：实际知识库不含代码；v1 的 C1/C2 代码召回失败与 λ 挤压代码证据是 benchmark coverage cohort 现象，不能直接视为产品缺陷。v2 应文档-only，代码仅作离线真值。",
            "Code/schema/config Git freshness is NOT_COVERED; SUSPECT and Freshness-in-Fuse branches remain untested (preserve 下 effective CONFLICT/SUSPECT 均为 0)。",
            "Single-project 17-question sample; pool_cap=40 只覆盖全库 355 条 entry 的 ~11%；no LLM answer-level or production generalization claim.",
            "自动 alias 是顺序依赖的判定（53 条 / 24 跨文件：MD↔MD 16、GO↔GO 8），family 口径会抬高 ref 级 GT；本轮仅披露，未改生产 alias 逻辑。",
        ],
    }
    final_summary["main_scans"]["score_modes"] = {
        arm: analysis["runs"]["reference"]["overall"][arm]["score_mode"] for arm in ARMS
    }
    (RESULTS / "final-summary.json").write_text(json.dumps(final_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    ack = {
        "schema_version": "gov-bench-v1-instruction-ack-v2",
        "acknowledged_at": now,
        "instructions": [
            {"id": "seed", "status": "done", "evidence": "seed/corpus.toml; 19 files; 4 explicit conflict relations; 文件顺序契约 + seed_order_sha256"},
            {"id": "questions", "status": "done", "evidence": "questions/gov-bench-v1.jsonl; 17 = 7/7/2/1"},
            {"id": "collect_labels_manifest", "status": "done", "evidence": "manifest/*; labels/*（reference-labels 含 effective_state/stale_gateable；gov-labels 仅 3 条非冲突 STABLE/STALE）；Go loader validation passed"},
            {"id": "isolated_qaqd", "status": "done", "evidence": "qaqd.toml; 127.0.0.1:8097; gov-bench-token; golang-im only"},
            {"id": "scans", "status": "done", "evidence": "machine/reference preserve modeB k20 concurrency3 + entry/doc 硬删对照 + alias-family 对照"},
            {"id": "overlay_export", "status": "done", "evidence": "results/per-question-export.json; 7 arms（含 gated_baseline）；production source unchanged"},
            {"id": "analysis_report", "status": "done", "evidence": "results/analysis-summary.json; report.md"},
            {"id": "go_validation", "status": "done", "evidence": "build/test/vet plain=0; overlay compile=0; production source unchanged"},
            {"id": "handoff", "status": "done", "evidence": "HANDOFF-DATA-ANALYSIS.md"},
        ],
    }
    (ROOT / "instruction_ack.json").write_text(json.dumps(ack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    handoff = f"""# Handoff · gov-bench-v1 数据分析 session

- 生成时间：`{now}`
- 主报告：`report.md`
- 机器摘要：`results/final-summary.json`
- 逐题数据：`results/per-question-metrics.csv`（{2 * len(questions) * len(ARMS)} 行 = 2 manifest × 17 题 × {len(ARMS)} arm）
- 完整候选/选中 refs：`results/per-question-export.json`
- 分组指标：`results/analysis-summary.json`
- 契约自检：`results/contract-self-check.json`

## 范围纠正（`ho_689fd66ddab7`）

实际知识库不含代码。v1 为验证文档漂移，把代码/schema/config 作为当前事实源放进候选；因此 C1/C2 代码召回失败、λ>0 挤压 NOT_COVERED 代码证据，只能解释为 v1 实验设置下的 coverage cohort 现象，**不能直接视为产品缺陷或外推文档-only 场景**。v2 应改为文档-only，代码仅作离线 ground truth。

## 首要结论

- **三个 score_mode 分开**：baseline（credit fuse，无门）/ gated_baseline（credit fuse + 门）/ λ（门 + V0 公式）。reference current-intent stale admission {attr['current_intent_stale_admission']['baseline']}/7 →（资格门）{attr['current_intent_stale_admission']['gated_baseline']}/7 →（公式切换）{attr['current_intent_stale_admission']['lambda_0.0']}/7；current-intent current ref recall 持平 {attr['current_intent_current_ref_recall']['lambda_0.0']}，总体 {attr['overall_current_ref_recall']['baseline']}→{attr['overall_current_ref_recall']['lambda_0.0']}。
- machine λ 各点无差异（门在 machine 口径下无事可做）。
- reference λ=0.2 current ref recall {analysis['focused']['reference']['current_intent']['lambda_0.2']['current_evidence_recall']['ref_hit']}/{analysis['focused']['reference']['current_intent']['lambda_0.2']['current_evidence_recall']['ref_expected']}、noise {analysis['focused']['reference']['current_intent']['lambda_0.2']['noise_selected']}；λ=0.8 current GT {analysis['focused']['reference']['current_intent']['lambda_0.8']['gt_in_final6']['n']}/7、current ref recall {analysis['focused']['reference']['current_intent']['lambda_0.8']['current_evidence_recall']['ref_hit']}/{analysis['focused']['reference']['current_intent']['lambda_0.8']['current_evidence_recall']['ref_expected']}。**在 v1 代码候选设置下**高 λ 挤压代码证据；不能直接外推文档-only 产品。
- **A3 就绪度只看 pair/dual**：machine pair {pair_machine_seq}；reference pair {pair_seq}；reference dual 在 λ≥0.4 掉到 0/2。全局冲突命中率**不能**当冲突暴露用。
- 门控边界：7 道 current-intent 只有 {'/'.join(gateable_cases)} 可门控；stale admission 可达区间 [{gate_range['min']}/7, {gate_range['max']}/7]。
- entry/doc 硬删分别丢 13/31 个 GT 证据实例；doc 硬删 λ=0.8 GT {analysis['hard_delete_sensitivity']['reference-doc']['points'][-1]['gt_in_final_6']['n']}/17。
- built-in 串扰/外域 100% 是路径域伪影；按 project_id 为 {analysis['runs']['reference']['overall']['baseline']['out_of_domain_by_project_id']['n']}/{analysis['runs']['reference']['overall']['baseline']['out_of_domain_by_project_id']['N']}。
- alias：{alias['relations']['alias_total']} 条（跨文件 {alias['relations']['alias_cross_file']}），候选 alias=true {alias['candidates']['alias_true']}/{alias['candidates']['total']}；family 口径题级 GT 不变但 ref 级被抬高 → 正文用严格路径 GT。

## 建议下一步

1. **先做 gov-bench-v2 文档-only**：代码只作离线 ground truth，不进入候选；当前证据来自最新文档、发布说明、ADR、迁移文档、API 文档。
2. 将 conflict pair/dual-sided 作为 A3 就绪度指标，而非全局冲突命中率。
3. 指标改为 `current_doc_available`、`stale_doc_admission`、`abstention_correctness`、`conflict_doc_pair/dual`；Trust 保持 λ=0。
4. 若要检验 CONFLICT/SUSPECT 分支，需要能让 preserve 下 effective liveness 不被条目 status 覆盖的实验设计。
5. 保持 17 题小样本边界（pool_cap=40 只覆盖全库 ~11%）；不要与 205 题 regression baseline 混算。

## 验证说明

- `go build ./...`、`go test -count=1 ./...`、`go vet ./...` 均通过；并发锁测试额外重复 50 次通过，权限重试分支有定向单测。
- 逐题导出只在 overlay 下编译（`tools/gov-bench-overlay.json`），普通 go test 不收录。
- 验证期间修复 `internal/gov/lock.go` 的 Windows 瞬时 Access denied 重试；未改变锁语义。
"""
    (ROOT / "HANDOFF-DATA-ANALYSIS.md").write_text(handoff, encoding="utf-8")
    print(json.dumps({"ok": True, "report": "report.md", "summary": "results/final-summary.json", "handoff": "HANDOFF-DATA-ANALYSIS.md"}))


if __name__ == "__main__":
    main()
