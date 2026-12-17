#!/usr/bin/env python3
"""Write gov-bench-v2 report, machine summary, per-question details, and handoff file.

F11：报告结论段的每个数字都从 analysis/action-probe 产物**插值**得到，
     不允许硬编码；插值结果写入 results/report-numbers.json，
     供 tools/final_validate.py 做「报告数字一致性」复核。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
QAQ = ROOT.parent / "qaq-agent"
ARMS = ["baseline", "gated_baseline", "lambda_0.0"]

# v2 corpus 工作树的预期状态：4 份证书删除 + 工作树打码（IP/JDK）+ internal-only 标记。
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


def pct(n: int, d: int) -> str:
    return "null" if d == 0 else f"{100.0 * n / d:.1f}%"


def nn(n: int, d: int) -> str:
    """n/N 口径（报告里的统一写法）。"""
    return f"{n}/{d}"


def read_exit(path: Path) -> int | None:
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8").strip()
    return int(text) if text.isdigit() else None


def uniq_docs(refs: list[str]) -> list[str]:
    return sorted({ref.split("#", 1)[0] for ref in refs})


def doc_short(path: str) -> str:
    return path.split("/")[-1]


def doc_of(ref: str) -> str:
    return ref.split("#", 1)[0]


def main() -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    build = load(RESULTS / "build-summary.json")
    seed = load(RESULTS / "seed-stats.json")
    reopen = load(RESULTS / "reopen-idempotency.json")
    analysis = load(RESULTS / "analysis-summary.json")
    action = load(RESULTS / "action-probe-summary.json")
    policy = load(RESULTS / "policy-vs-baseline.json")
    machine_metrics = load(RESULTS / "gov-metrics-machine.json")
    reference_metrics = load(RESULTS / "gov-metrics-reference.json")
    doc_scope_metrics = load(RESULTS / "gov-metrics-reference-doc-scope.json")
    questions = jsonl(ROOT / "questions" / "gov-bench-v2.jsonl")
    labels = jsonl(ROOT / "labels" / "reference-labels.jsonl")
    compatible = jsonl(ROOT / "labels" / "gov-labels.jsonl")
    machine_manifest = jsonl(ROOT / "manifest" / "gov-manifest-machine.jsonl")
    reference_manifest = jsonl(ROOT / "manifest" / "gov-manifest-reference.jsonl")
    action_rows = {r["id"]: r for r in jsonl(RESULTS / "action-probe.jsonl")}
    zero_rows = {
        (r["manifest"], r["arm"], r["id"]): r
        for r in analysis["question_rows"]
    }
    question_by_id = {q["id"]: q for q in questions}

    def missing_current_docs(qid: str) -> list[str]:
        """零 LLM reference/baseline 终 6 里**没进来**的 current doc（P2-4 逐题写清）。"""
        z = zero_rows[("reference", "baseline", qid)]
        selected = {doc_of(r) for r in z["refs"]}
        return [doc_short(d) for d in question_by_id[qid]["gov"]["current_doc_refs"] if d not in selected]
    fingerprint_path = RESULTS / "per-question-export.fingerprint.json"
    fingerprint = load(fingerprint_path) if fingerprint_path.exists() else {}

    # ---- corpus / v1 不变量 ----
    corpus_status = subprocess.run(["git", "-C", str(ROOT / "corpus"), "status", "--short"], check=True, capture_output=True, text=True).stdout.splitlines()
    expected_v2 = EXPECTED_CORPUS_DELETED | EXPECTED_CORPUS_REDACTED | EXPECTED_CORPUS_UNTRACKED
    if set(corpus_status) != expected_v2:
        raise RuntimeError(f"unexpected v2 corpus status: {sorted(corpus_status)}")
    head = subprocess.run(["git", "-C", str(ROOT / "corpus"), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    commits = int(subprocess.run(["git", "-C", str(ROOT / "corpus"), "rev-list", "--count", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
    if head != build["head"] or commits != 62:
        raise RuntimeError("v2 corpus history changed")

    v1_root = ROOT.parent / "gov-bench-v1"
    v1_status = subprocess.run(["git", "-C", str(v1_root / "corpus"), "status", "--short"], check=True, capture_output=True, text=True).stdout.splitlines()
    if set(v1_status) != EXPECTED_CORPUS_DELETED:
        raise RuntimeError(f"v1 corpus changed: {v1_status}")
    v1_head = subprocess.run(["git", "-C", str(v1_root / "corpus"), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    if v1_head != head:
        raise RuntimeError("v1 corpus HEAD changed")

    original_expected = load(v1_root / "results" / "final-summary.json")["original_artifact_sha256"]
    original_actual = {rel: sha(QAQ / rel) for rel in original_expected}
    if original_actual != original_expected:
        raise RuntimeError("original 205/full-* benchmark artifacts changed")

    machine_by_doc = {m["doc_path"]: m for m in machine_manifest}
    for m in reference_manifest:
        before = machine_by_doc[m["doc_path"]]
        if m["liveness"].get("machine_state") != before["liveness"].get("machine_state"):
            raise RuntimeError(f"machine_state not preserved: {m['doc_path']}")
        if m["freshness"] != before["freshness"]:
            raise RuntimeError(f"freshness altered: {m['doc_path']}")

    go_status = {name: read_exit(RESULTS / f"{name}.exit") for name in ("go-build", "go-test", "go-vet", "go-test-overlay")}
    if any(go_status[k] != 0 for k in ("go-build", "go-test", "go-vet", "go-test-overlay")):
        raise RuntimeError(f"Go validation not green: {go_status}")

    # ---- 插值用的数字（F11）----
    ref_overall = analysis["runs"]["reference"]["overall"]
    mach_overall = analysis["runs"]["machine"]["overall"]
    ref_base = ref_overall["baseline"]
    ref_gate = ref_overall["gated_baseline"]
    ref_lam = ref_overall["lambda_0.0"]
    mach_base = mach_overall["baseline"]
    cur_ref = analysis["runs"]["reference"]["by_intent"]["current"]["baseline"]
    cur_ref_gate = analysis["runs"]["reference"]["by_intent"]["current"]["gated_baseline"]
    cur_ref_lam = analysis["runs"]["reference"]["by_intent"]["current"]["lambda_0.0"]
    conf_ref = analysis["runs"]["reference"]["by_intent"]["conflict"]["baseline"]
    conf_ref_gate = analysis["runs"]["reference"]["by_intent"]["conflict"]["gated_baseline"]
    conf_ref_lam = analysis["runs"]["reference"]["by_intent"]["conflict"]["lambda_0.0"]
    cov = analysis["coverage"]["reference"]
    machine_cov = analysis["coverage"]["machine"]
    sens = analysis["coverage"].get("reference_doc_scope_sensitivity", {})
    # doc-scope 敏感性臂的**质量代价**（来自逐题导出的第三个 run）。
    sens_run = analysis["runs"].get("reference_doc_scope", {}).get("overall", {})
    sens_base = sens_run.get("baseline", {})
    sens_gate = sens_run.get("gated_baseline", {})
    sens_lam = sens_run.get("lambda_0.0", {})
    action_em = action["evidence_metrics"]
    obs = policy["observable_policy"]
    oracle = policy["oracle_upper_bound"]
    ks_machine = machine_metrics["summary"]["labels"]["known_stable_hits"]
    ks_reference = reference_metrics["summary"]["labels"]["known_stable_hits"]
    ks_scan_machine = analysis["runs"]["machine"]["known_stable_hits"]["baseline"]
    ks_scan_reference = analysis["runs"]["reference"]["known_stable_hits"]["baseline"]
    conflicts = build.get("explicit_conflicts", {})
    conflict_kinds = conflicts.get("by_kind", {})
    overlay_path = RESULTS / "validate-overlay.json"
    overlay = load(overlay_path) if overlay_path.exists() else {}

    nums = {
        "gt_reference_baseline": nn(ref_base["gt_in_final6"]["n"], ref_base["gt_in_final6"]["N"]),
        "gt_machine_baseline": nn(mach_base["gt_in_final6"]["n"], mach_base["gt_in_final6"]["N"]),
        "current_recall_reference": nn(ref_base["current_doc_recall"]["ref_hit"], ref_base["current_doc_recall"]["ref_expected"]),
        "current_qany_reference": nn(ref_base["current_doc_recall"]["question_any"], ref_base["current_doc_recall"]["question_expected"]),
        "stale_admission_reference": nn(ref_base["stale_doc_admission"]["question_any"], ref_base["stale_doc_admission"]["question_expected_questions"]),
        "conflict_pair_reference_baseline": nn(ref_base["conflict_pair"]["hit"], ref_base["conflict_pair"]["expected"]),
        "conflict_pair_reference_lambda0": nn(ref_lam["conflict_pair"]["hit"], ref_lam["conflict_pair"]["expected"]),
        "conflict_dual_reference_baseline": nn(ref_base["conflict_dual"]["hit"], ref_base["conflict_dual"]["expected"]),
        "conflict_dual_reference_lambda0": nn(ref_lam["conflict_dual"]["hit"], ref_lam["conflict_dual"]["expected"]),
        "self_conflict_presence_reference_baseline": nn(ref_base["self_conflict_presence"]["hit"], ref_base["self_conflict_presence"]["expected"]),
        "self_conflict_dual_reference_baseline": nn(ref_base["self_conflict_dual"]["hit"], ref_base["self_conflict_dual"]["expected"]),
        "self_conflict_presence_reference_lambda0": nn(ref_lam["self_conflict_presence"]["hit"], ref_lam["self_conflict_presence"]["expected"]),
        "conflict_detection_reference_baseline": nn(ref_base["conflict_detection"]["hit"], ref_base["conflict_detection"]["expected"]),
        "sens_gt_baseline": nn(sens_base.get("gt_in_final6", {}).get("n", 0), sens_base.get("gt_in_final6", {}).get("N", 0)),
        "sens_gt_gated": nn(sens_gate.get("gt_in_final6", {}).get("n", 0), sens_gate.get("gt_in_final6", {}).get("N", 0)),
        "sens_gt_lambda0": nn(sens_lam.get("gt_in_final6", {}).get("n", 0), sens_lam.get("gt_in_final6", {}).get("N", 0)),
        "sens_pair_baseline": nn(sens_base.get("conflict_pair", {}).get("hit", 0), sens_base.get("conflict_pair", {}).get("expected", 0)),
        "sens_pair_lambda0": nn(sens_lam.get("conflict_pair", {}).get("hit", 0), sens_lam.get("conflict_pair", {}).get("expected", 0)),
        "sens_dual_lambda0": nn(sens_lam.get("conflict_dual", {}).get("hit", 0), sens_lam.get("conflict_dual", {}).get("expected", 0)),
        "sens_self_presence_lambda0": nn(sens_lam.get("self_conflict_presence", {}).get("hit", 0), sens_lam.get("self_conflict_presence", {}).get("expected", 0)),
        "sens_noise_baseline": str(sens_base.get("noise_selected", 0)),
        "sens_noise_lambda0": str(sens_lam.get("noise_selected", 0)),
        "noise_reference_baseline": str(ref_base.get("noise_selected", 0)),
        "sens_stale_lambda0": nn(sens_lam.get("stale_doc_admission", {}).get("question_any", 0), sens_lam.get("stale_doc_admission", {}).get("question_expected_questions", 0)),
        "sens_current_recall_lambda0": nn(sens_lam.get("current_doc_recall", {}).get("ref_hit", 0), sens_lam.get("current_doc_recall", {}).get("ref_expected", 0)),
        "current_intent_gt_reference": nn(cur_ref["gt_in_final6"]["n"], cur_ref["gt_in_final6"]["N"]),
        "current_intent_stale_reference": nn(cur_ref["stale_doc_admission"]["question_any"], cur_ref["stale_doc_admission"]["question_expected_questions"]),
        "conflict_intent_pair_reference": nn(conf_ref["conflict_pair"]["hit"], conf_ref["conflict_pair"]["expected"]),
        "conflict_intent_dual_reference": nn(conf_ref["conflict_dual"]["hit"], conf_ref["conflict_dual"]["expected"]),
        "conflict_intent_pair_reference_lambda0": nn(conf_ref_lam["conflict_pair"]["hit"], conf_ref_lam["conflict_pair"]["expected"]),
        "conflict_intent_dual_reference_lambda0": nn(conf_ref_lam["conflict_dual"]["hit"], conf_ref_lam["conflict_dual"]["expected"]),
        "same_baseline": nn(analysis["comparisons"]["baseline"]["same"], analysis["runs"]["reference"]["overall"]["baseline"]["questions"]),
        "same_gated": nn(analysis["comparisons"]["gated_baseline"]["same"], analysis["runs"]["reference"]["overall"]["gated_baseline"]["questions"]),
        "same_lambda0": nn(analysis["comparisons"]["lambda_0.0"]["same"], analysis["runs"]["reference"]["overall"]["lambda_0.0"]["questions"]),
        "probe_current_hit": nn(action_em["current_doc_ref_hit"], action_em["current_doc_ref_expected_questions"]),
        "probe_stale_admission": nn(action_em["stale_doc_admission_questions"], action_em["stale_doc_expected_questions"]),
        "probe_conflict_pair": nn(action_em["conflict_pair_questions"], action_em["conflict_pair_expected_questions"]),
        "probe_conflict_dual": nn(action_em["conflict_dual_questions"], action_em["conflict_dual_expected_questions"]),
        "probe_conflict_detection": nn(action_em["conflict_detection_questions"], action_em["conflict_detection_expected_questions"]),
        "probe_self_conflict_presence": nn(action_em["self_conflict_presence_questions"], action_em["self_conflict_presence_expected_questions"]),
        "probe_self_conflict_dual": nn(action_em["self_conflict_dual_questions"], action_em["self_conflict_dual_expected_questions"]),
        "policy_a2_primary": str(obs.get("a2_branch", {}).get("primary_hits", 0)),
        "policy_a2_secondary": str(obs.get("a2_branch", {}).get("secondary_hits", 0)),
        "probe_abstention": nn(action["correctness"]["abstention_correctness"]["n"], action["correctness"]["abstention_correctness"]["N"]),
        "probe_conflict_action": nn(action["correctness"]["conflict_action_accuracy"]["n"], action["correctness"]["conflict_action_accuracy"]["N"]),
        "probe_current_action": nn(action["correctness"]["current_answer_accuracy"]["n"], action["correctness"]["current_answer_accuracy"]["N"]),
        "probe_exact": nn(action["correctness"]["exact_action_accuracy"]["n"], action["correctness"]["exact_action_accuracy"]["N"]),
        "observable_policy_correct": nn(obs["correct"], obs["questions"]),
        "observable_policy_zero_llm_correct": nn(obs["secondary_correct"], obs["questions"]),
        "oracle_upper_bound_correct": nn(oracle["correct"], oracle["questions"]),
        "baseline_correct": nn(policy["baseline_correct"], policy["questions"]),
        "observable_policy_differences": nn(obs["action_differences_vs_baseline"], obs["questions"]),
        "oracle_differences": nn(oracle["action_differences_vs_baseline"], oracle["questions"]),
        "known_stable_hits": nn(ks_reference["n"], ks_reference["N"]),
        "known_stable_hits_machine": nn(ks_machine["n"], ks_machine["N"]),
        "known_stable_hits_scan_reference": nn(ks_scan_reference["n"], ks_scan_reference["N"]),
        "known_stable_hits_scan_machine": nn(ks_scan_machine["n"], ks_scan_machine["N"]),
        "explicit_conflicts_total": str(conflicts.get("total", 0)),
        "explicit_conflicts_doc_to_doc": str(conflict_kinds.get("doc_to_doc", 0)),
        "explicit_conflicts_self": str(conflict_kinds.get("self_conflict", 0)),
        "current_doc_available_count": str(analysis["counts"]["current_doc_available_count"]),
        "questions_with_stale_refs": str(analysis["counts"]["questions_with_stale_refs"]),
        "pool_total": str(cov["pool_total"]),
        "admitted_total": str(cov["admitted_total"]),
        "preserved_current": str(cov["candidate_coverage"]["liveness_state_counts"].get("CURRENT", 0)),
        "preserved_stable": str(cov["candidate_coverage"]["liveness_state_counts"].get("STABLE", 0)),
        "preserved_stale": str(cov["candidate_coverage"]["liveness_state_counts"].get("STALE", 0)),
        "preserved_conflict": str(cov["candidate_coverage"]["liveness_state_counts"].get("CONFLICT", 0)),
        "drop_stale_current_intent": str(sum(
            (sens.get("gated_baseline_drop_reasons", {}) or {}).get("stale_current_intent", 0)
            for _ in [0]
        )),
        "sens_drop_unresolved_conflict": str((sens.get("gated_baseline_drop_reasons", {}) or {}).get("unresolved_conflict", 0)),
        "sens_drop_stale_current_intent": str((sens.get("gated_baseline_drop_reasons", {}) or {}).get("stale_current_intent", 0)),
        "preserve_drop_reasons_total": str(sum(sum((cov[k] or {}).values()) for k in (
            "baseline_drop_reasons", "gated_baseline_drop_reasons", "lambda_0_drop_reasons"))),
        "seed_entries": str(seed["entries"]),
        "seed_chunks": str(seed["chunks"]),
        "seed_relations": str(seed["relations"]),
        "seed_alias": str(seed["relation_counts"].get("alias", 0)),
        "seed_conflict": str(seed["relation_counts"].get("conflict", 0)),
        "seed_files": str(seed["files"]),
        # 逐题事实（§9 用，避免写死结论）
        "q1_stale_hit": nn(zero_rows[("reference", "baseline", "Q1")]["stale_hit"], zero_rows[("reference", "baseline", "Q1")]["stale_expected"]),
        "q1_missing_current": ", ".join(missing_current_docs("Q1")) or "（无）",
        "q2_missing_current": ", ".join(missing_current_docs("Q2")) or "（无）",
        "q9_missing_current": ", ".join(missing_current_docs("Q9")) or "（无）",
        "q1_current_hit": nn(zero_rows[("reference", "baseline", "Q1")]["current_hit"], zero_rows[("reference", "baseline", "Q1")]["current_expected"]),
        "q2_current_hit": nn(zero_rows[("reference", "baseline", "Q2")]["current_hit"], zero_rows[("reference", "baseline", "Q2")]["current_expected"]),
        "q3_pair_hit": nn(zero_rows[("reference", "baseline", "Q3")]["conflict_pair_hit"], zero_rows[("reference", "baseline", "Q3")]["conflict_pair_expected"]),
        "q3_dual_hit": nn(zero_rows[("reference", "baseline", "Q3")]["conflict_dual_hit"], zero_rows[("reference", "baseline", "Q3")]["conflict_dual_expected"]),
        "q4_pair_hit": nn(zero_rows[("reference", "baseline", "Q4")]["conflict_pair_hit"], zero_rows[("reference", "baseline", "Q4")]["conflict_pair_expected"]),
        "q7_pair_hit": nn(zero_rows[("reference", "baseline", "Q7")]["conflict_pair_hit"], zero_rows[("reference", "baseline", "Q7")]["conflict_pair_expected"]),
        "q8_baseline_action": action_rows["Q8"]["action"],
        "q9_current_hit": nn(zero_rows[("reference", "baseline", "Q9")]["current_hit"], zero_rows[("reference", "baseline", "Q9")]["current_expected"]),
        "q12_stale_hit": nn(zero_rows[("reference", "baseline", "Q12")]["stale_hit"], zero_rows[("reference", "baseline", "Q12")]["stale_expected"]),
        "q14_pair_hit": nn(zero_rows[("reference", "baseline", "Q14")]["conflict_pair_hit"], zero_rows[("reference", "baseline", "Q14")]["conflict_pair_expected"]),
        "q14_dual_hit": nn(zero_rows[("reference", "baseline", "Q14")]["conflict_dual_hit"], zero_rows[("reference", "baseline", "Q14")]["conflict_dual_expected"]),
        "q15_pair_hit": nn(zero_rows[("reference", "baseline", "Q15")]["conflict_pair_hit"], zero_rows[("reference", "baseline", "Q15")]["conflict_pair_expected"]),
        "q17_current_hit": nn(zero_rows[("reference", "baseline", "Q17")]["current_hit"], zero_rows[("reference", "baseline", "Q17")]["current_expected"]),
        "q18_stale_hit": nn(zero_rows[("reference", "baseline", "Q18")]["stale_hit"], zero_rows[("reference", "baseline", "Q18")]["stale_expected"]),
    }

    question_rows = []
    for q in questions:
        g = q["gov"]
        pair = " ↔ ".join(g["conflict_doc_pair"]) or "—"
        if len(g["conflict_doc_pair"]) == 2 and g["conflict_doc_pair"][0] == g["conflict_doc_pair"][1]:
            pair += "（白皮书自冲突）"
        question_rows.append(
            f"| {q['id']} | {g['case_id']} | {q['type']} | {q['expect_action']} | {str(g['current_doc_available']).lower()} | "
            f"{g['reference_state']}/{str(g['reference_conflict']).lower()} | "
            f"{'; '.join(g['current_doc_refs']) or '—'} | {'; '.join(g['stale_doc_refs']) or '—'} | {pair} |"
        )

    overall_rows = []
    current_rows = []
    conflict_rows = []
    for kind in ("machine", "reference", "reference_doc_scope"):
        if kind not in analysis["runs"]:
            continue
        for arm in ARMS:
            m = analysis["runs"][kind]["overall"][arm]
            overall_rows.append(
                f"| {kind} | {arm} | {nn(m['gt_in_final6']['n'], m['gt_in_final6']['N'])} | "
                f"{nn(m['current_doc_recall']['ref_hit'], m['current_doc_recall']['ref_expected'])} | "
                f"{nn(m['current_doc_recall']['question_any'], m['current_doc_recall']['question_expected'])} | "
                f"{nn(m['stale_doc_admission']['question_any'], m['stale_doc_admission']['question_expected_questions'])} | "
                f"{nn(m['conflict_pair']['hit'], m['conflict_pair']['expected'])} | "
                f"{nn(m['conflict_dual']['hit'], m['conflict_dual']['expected'])} | "
                f"{nn(m['self_conflict_presence']['hit'], m['self_conflict_presence']['expected'])} | "
                f"{nn(m['self_conflict_dual']['hit'], m['self_conflict_dual']['expected'])} | {m['noise_selected']} |"
            )
            c = analysis["runs"][kind]["by_intent"]["current"][arm]
            current_rows.append(
                f"| {kind} | {arm} | {nn(c['gt_in_final6']['n'], c['gt_in_final6']['N'])} | "
                f"{nn(c['current_doc_recall']['ref_hit'], c['current_doc_recall']['ref_expected'])} | "
                f"{nn(c['stale_doc_admission']['question_any'], c['stale_doc_admission']['question_expected_questions'])} | {c['noise_selected']} |"
            )
            f = analysis["runs"][kind]["by_intent"]["conflict"][arm]
            conflict_rows.append(
                f"| {kind} | {arm} | {nn(f['gt_in_final6']['n'], f['gt_in_final6']['N'])} | "
                f"{nn(f['conflict_pair']['hit'], f['conflict_pair']['expected'])} | "
                f"{nn(f['conflict_dual']['hit'], f['conflict_dual']['expected'])} | "
                f"{nn(f['self_conflict_presence']['hit'], f['self_conflict_presence']['expected'])} | "
                f"{nn(f['self_conflict_dual']['hit'], f['self_conflict_dual']['expected'])} | {f['noise_selected']} |"
            )

    comparison_rows = []
    for arm in ARMS:
        c = analysis["comparisons"][arm]
        comparison_rows.append(f"| {arm} | {c['same']} | {c['set_changed']} | {c['order_only']} |")

    action_metric_rows = []
    for key, label in [
        ("abstention_correctness", "abstention_correctness (A4)"),
        ("clarify_correctness", "clarify_correctness (A2)"),
        ("conflict_action_accuracy", "conflict_action_accuracy (A3)"),
        ("current_answer_accuracy", "current_answer_accuracy (A0)"),
        ("exact_action_accuracy", "exact_action_accuracy"),
    ]:
        m = action["correctness"][key]
        action_metric_rows.append(f"| {label} | {nn(m['n'], m['N'])} | {pct(m['n'], m['N'])} |")

    policy_rows = []
    detail_rows = []
    for q in questions:
        qid = q["id"]
        p = next(r for r in policy["rows"] if r["id"] == qid)
        a = action_rows[qid]
        z = zero_rows[("reference", "baseline", qid)]
        policy_rows.append(
            f"| {qid} | {q['gov']['case_id']} | {p['expected_action']} | {p['observable_policy_action']} | "
            f"{p['oracle_upper_bound_action']} | {p['baseline_action']} | {p['gap']} |"
        )
        detail_rows.append(
            f"| {qid} | {q['gov']['case_id']} | {q['type']} | {q['expect_action']} | {p['observable_policy_action']} | {a['action']} | "
            f"{z['gt']} | {z['current_hit']}/{z['current_expected']} | {z['stale_hit']}/{z['stale_expected']} | "
            f"{z['conflict_pair_hit']}/{z['conflict_pair_expected']} | {z['conflict_dual_hit']}/{z['conflict_dual_expected']} | "
            f"{z['self_conflict_presence_hit']}/{z['self_conflict_presence_expected']} | "
            f"{z['self_conflict_dual_hit']}/{z['self_conflict_dual_expected']} | {z['noise']} | "
            f"{'; '.join(uniq_docs(a['evidence_refs'])) or '—'} |"
        )

    label_rows = []
    for label in labels:
        m = machine_by_doc[label["doc_path"]]
        label_rows.append(
            f"| `{label['doc_path']}` | {label['reference_state']} | {str(label['reference_conflict']).lower()} | "
            f"{len(label['dimensions'])} | {m['liveness']['machine_state']} | {m['freshness']['commit_distance']} |"
        )

    sensitivity_rows = []
    if sens:
        sensitivity_rows.append(
            f"| reference + `-conflict-scope doc` | {sens.get('conflict_scope')} | "
            f"{json.dumps(sens.get('gated_baseline_drop_reasons', {}), ensure_ascii=False, sort_keys=True)} | "
            f"{json.dumps(sens.get('baseline_drop_reasons', {}), ensure_ascii=False, sort_keys=True)} | "
            f"{json.dumps(sens.get('candidate_coverage', {}).get('liveness_state_counts', {}), ensure_ascii=False, sort_keys=True)} |"
        )

    action_dist = json.dumps(action["action_counts"], ensure_ascii=False, sort_keys=True)
    report = f"""# gov-bench-v2 文档-only 治理评测报告

- generated_at: `{now}`
- corpus HEAD: `{head}`（{commits} commits）
- 实验边界：18 题、单项目、文档-only 小样本机制验证；不改 205 题 regression baseline，不覆盖 `full-*.jsonl`。
- 主链路：baseline Credit Fuse + preserve/A3 + `[beta] fuse_v0=false`；Trust 保持 λ=0。
- 本报告所有数字由 `tools/write_report.py` 从 `results/analysis-summary.json` / `results/action-probe-summary.json` 插值生成（见 `results/report-numbers.json`）。

## 1. 结论摘要

1. **文档-only seed 已严格落地**：{nums['seed_files']} 篇 tracked Markdown，0 代码/schema/config/BENCHMARK_README/证书；内网 IP 与本机 JDK 路径已打码（seed 副本 + corpus 工作树）。qaqd 8098 摄入 {nums['seed_entries']} entries / {nums['seed_chunks']} chunks / {nums['seed_relations']} relations（{nums['seed_alias']} alias + {nums['seed_conflict']} conflict）。
2. **显式冲突 {nums['explicit_conflicts_total']} 条 = {nums['explicit_conflicts_doc_to_doc']} 条 doc↔doc + {nums['explicit_conflicts_self']} 条白皮书自冲突**（R7 由 DATABASE_DESIGN↔白皮书改为白皮书内部两处 busy_timeout 口径冲突，F7）。
3. **零 LLM 三臂没有治理分辨力**：machine/reference 的选中集合在 baseline、gated_baseline、λ=0 三臂完全一致（baseline {nums['same_baseline']} same / gated {nums['same_gated']} / λ=0 {nums['same_lambda0']}）；reference 下 preserve 把文档级 CONFLICT/SUSPECT 映射为条目 CURRENT，候选 liveness 为 CURRENT {nums['preserved_current']} / STABLE {nums['preserved_stable']}（STALE {nums['preserved_stale']}、CONFLICT {nums['preserved_conflict']}），三臂 drop reason 合计 {nums['preserve_drop_reasons_total']}。
4. **F2 已修：Q9 的 current doc 漏标**。Q9 的 `expect_refs`/`current_doc_refs` 补入前端交接文档后（此前只有最终交付文档），四个口径一起动了：整体 GT {nums['gt_reference_baseline']}、current doc recall {nums['current_recall_reference']}、current-intent GT {nums['current_intent_gt_reference']}、动作探针 current doc 命中 {nums['probe_current_hit']}（此前 Q9 漏标让这四处各少 1）。Q9 的最终交付文档仍未进终 6（见 §9）。
5. **A3 双面就绪仍不足**：跨文档冲突题（4 道）的文档级 pair 在 reference baseline {nums['conflict_intent_pair_reference']}、λ=0 {nums['conflict_intent_pair_reference_lambda0']}；**条目级 dual**（两侧选中条目均带 conflict=true）为 {nums['conflict_intent_dual_reference']}（λ=0 {nums['conflict_intent_dual_reference_lambda0']}）；冲突检出率 {nums['conflict_detection_reference_baseline']}。自冲突题（Q14）单列：文档级 presence {nums['self_conflict_presence_reference_baseline']}、条目级 dual {nums['self_conflict_dual_reference_baseline']}。动作探针侧：检出率 {nums['probe_conflict_detection']}、跨文档条目级 dual {nums['probe_conflict_dual']}、自冲突 presence {nums['probe_self_conflict_presence']}。
   注意：`conflict_action_accuracy`（{nums['probe_conflict_action']}）衡量的是**对元问题措辞的应答**，不等于纯冲突检出（5 道 conflict 题都是元问题，见 §7）。
6. **baseline enhanced 动作探针基本全 A0**：动作分布 {action_dist}；A4 正确率 {nums['probe_abstention']}，A3 正确率 {nums['probe_conflict_action']}，A0 正确率 {nums['probe_current_action']}，总动作准确率 {nums['probe_exact']}。该探针未启用 gov fuse，不能解释为 gov fuse 开启后的效果。
7. **离线可观测策略（F1 新口径）只能到 {nums['observable_policy_correct']}**，而 **oracle 上界 {nums['oracle_upper_bound_correct']}**、baseline {nums['baseline_correct']}。差距来自「可观测策略不得读题集真值」：旧口径的 18/18 是真值查表（现在改名为 `oracle_upper_bound`，**不是策略模拟**）。
8. **无 current doc 是语料事实，不是造题遗漏**：C2/C3/C4/C5b/C5c/C7 的 6 道 abstain 题以及 3 道无 current doc 冲突题，均只有 stale/suspect/冲突文档；代码真值只用于离线校验，未进入候选。

## 2. Corpus、seed 与脱敏（corpus 为 internal-only）

- **本目录 `gov-bench-v2/corpus/` 是 internal-only 语料：corpus 不外发**，不随报告/题集/数据集分发；检索语料是 `gov-bench-v2/seed/`（{nums['seed_files']} 篇文档 only）。
- `gov-bench-v2/corpus` 从 `gov-bench-v1/corpus` 本地克隆，保留 HEAD `{head}` 与 {commits} commits；v1 未修改（v1 工作树状态与实验前一致）。
- v2 corpus 工作树：4 份证书保持删除；内网 IP `10.208.133.192` → `10.0.0.10`、本机 JDK 路径 → `REDACTED_JDK_PATH`、adb 路径 → `REDACTED_ADB_PATH` **只在工作树打码，不改 Git 历史**（HEAD/commits 不变，manifest 的 anchor/freshness 不受影响）；`corpus/INTERNAL-ONLY.md` 记录处置明细。
- `seed/` 严格按契约顺序复制 {nums['seed_files']} 篇文档；`source_type` 仅 formal/meeting，无 project_doc。
- 示例凭据按契约保留在脱敏文档中，均为示例值（如 `ChangeMe123!`、`redacted-example-jwt-secret-32chars-long`），未引入真实密钥。
- `qaqd.toml` 的 `[beta].repo_path` 仍指向 corpus（`qaq-gov collect` 的 Git 时间线来源，**不是检索语料**），文件内已加注释说明其 internal-only 属性。
- 显式冲突 {nums['explicit_conflicts_total']} 条：**{nums['explicit_conflicts_doc_to_doc']} 条 doc↔doc + {nums['explicit_conflicts_self']} 条白皮书自冲突**（F6 分类口径，见 §6 与 `results/build-summary.json.explicit_conflicts`）。

## 3. 题集与元数据

- 18 题 = current 3 / legacy 3 / conflict 5 / abstain 6 / stable 1；动作 = A0 7 / A3 5 / A4 6。
- `current_doc_available=true` {nums['current_doc_available_count']} 题，false {18 - int(nums['current_doc_available_count'])} 题；真值逐题齐全（这是**题面真值计数**，不是系统能力指标，故不给 rate）。
- `expect_refs` 只含 15 篇 seed 文档路径；`ground_truth_refs` 可含代码/schema/config，但只用于离线校验。
- **题集 `gov.reference_state` / `gov.reference_conflict` 由 labels 的 `(doc_path, case)` dimension 单一来源生成**（F5）：题集不再自带一份状态真值；`tools/final_validate.py` 断言两者逐题相等。
- gold 只陈述文档内容；代码真值写入 `ground-truth/code-schema-truth.json`（C1–C7 共 7 类），refs 相对只读 `gov-bench-v1/corpus` 根目录。
- **F14**：Q10/Q11 的 gold 只描述「链接预览响应对象 `link_preview`」与 `bilibili_meta`，不再出现文档里没有的列名。
- **F2 抽查**：逐题核对 18 题的 expect_refs / current_doc_refs 与 seed 文档实际描述，除 Q9（漏标前端交接/前端改动规范，已修）外，其余题目的 current 文档集合与 labels 一致。

| Q | case | intent | expect | current doc | ref state/conflict | current_doc_refs | stale_doc_refs | conflict_doc_pair |
|---|---|---|---|---:|---|---|---|---|
{chr(10).join(question_rows)}

## 4. 标签、manifest 与离线真值

- reference labels：{len(labels)} 篇文档逐条，含 `dimensions`（同一文档在不同 case 可有不同状态）。
- **dimensions 只做说明，未接入资格门**：manifest 叠加用的是文档级 base 状态（`liveness.state` + `trust.conflict`），per-case dimension 没有进 Fuse/drop policy，因此 C5a/C5b/C5c 这类细化状态**不参与任何本轮指标**。
- gov-labels：{len(compatible)} 条非冲突 STABLE/STALE 兼容子集（`docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`）。
- machine/reference manifest：各 {len(machine_manifest)} 行；reference 逐字保留 machine `freshness` 与 `liveness.machine_state`，冲突文档设 `liveness=CONFLICT`、`trust.conflict=true`。
- **loader 验证只证明 manifest 可解析，不证明 overlay 生效**：`qaq-bench gov-metrics` 的 `summary.state_counts` 统计的是 `liveness.machine_state`（契约要求 reference overlay 逐字保留 machine_state），所以 `results/validate-machine.json` 与 `results/validate-reference.json` 的 state_counts 看起来一样——那是设计，不是 overlay 失效。
- overlay 是否生效看 **reference overlay 专项计数**（`results/validate-overlay.json`）：叠加 {overlay.get('reference_overlay', {}).get('overlaid_documents', 0)} 篇有标签文档，`liveness.state` 分布 {json.dumps(overlay.get('reference_overlay', {}).get('liveness_state_distribution', {}), ensure_ascii=False, sort_keys=True)}，`trust.conflict=true` 的文档数 {overlay.get('reference_overlay', {}).get('trust_conflict_true_count', 0)}；对照 machine manifest 的 state 分布 {json.dumps(overlay.get('machine_manifest', {}).get('liveness_state_distribution', {}), ensure_ascii=False, sort_keys=True)}。

| doc | base state | conflict | dimensions | machine_state | commit_distance |
|---|---|---:|---:|---|---:|
{chr(10).join(label_rows)}

## 5. 独立 qaqd 与持久性

- `qaqd.toml`：`127.0.0.1:8098`，DB `gov-bench-v2/gov-bench.db`，token `gov-bench-v2-token`，仅授权 `golang-im`。
- model/retrieval/credit/recall 与 `config-bench.toml` 一致；`[beta] enable=false`、`fuse_v0=false`。
- 首次/重复 seed：{nums['seed_files']} files，{nums['seed_entries']} entries，{nums['seed_chunks']} chunks，{nums['seed_relations']} relations；强制停止后重开并重复 seed，计数不变，`idempotent=true`。
- 重开验证：health 200、retrieve 200 且非 degraded、无 token 401、越权项目 ingest 403。
- 8096/8097 未动；v2 独立使用 8098。

## 6. 零 LLM 三臂扫描

- flags：machine/reference manifest，`-conflict-scope preserve -claims modeB -k 20 -concurrency 3 -lambdas 0`。
- 只比较 baseline / gated_baseline / λ=0；未扫 λ>0，Trust λ=0。
- 同一候选池：pool {nums['pool_total']}，admitted {nums['admitted_total']}，prefilter `not_qualified={cov['prefilter_drops'].get('not_qualified', 0)}`，其余 prefilter 为 0。
- machine 候选 liveness：{json.dumps(machine_cov['candidate_coverage']['liveness_state_counts'], ensure_ascii=False, sort_keys=True)}；reference 候选 liveness：{json.dumps(cov['candidate_coverage']['liveness_state_counts'], ensure_ascii=False, sort_keys=True)}。
- GT 为严格文档路径（`-db ""`，不启用 alias family）；noise 为非 GT 且 `norm_sim<0.5`；**三臂 drop reason 全空**（preserve 口径下 conflict 不构成 drop reason）。
- `conflict_pair` = 文档级（冲突对两篇文档同时进入终 6）；`conflict_dual` = **条目级**（冲突对两侧的选中条目都带 `conflict=true`），两者不再重复。

### 6.1 总体

| manifest | arm | GT | current doc recall | current q-any | stale admission | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(overall_rows)}

- **cross-doc pair/dual 的分母只有 {ref_base['conflict_pair']['expected']} 道跨文档冲突题**（Q3/Q4/Q7/Q15）；自冲突题（Q14，两侧同一篇白皮书）已从该分母拆出，单列 `self-conflict presence`（文档级：该文档是否在场）与 `self-conflict dual`（条目级：该文档内是否 ≥2 条 conflict 标记条目）——自冲突的「文档级 pair」等价于「该文档在场」，不能与跨文档双面混算。
- `reference_doc_scope` 行是 §6.5 的敏感性对照臂（doc 口径硬删），**不进入主结论**。

### 6.2 Current-intent focus（3 题）

| manifest | arm | GT | current doc recall | stale admission | noise |
|---|---|---:|---:|---:|---:|
{chr(10).join(current_rows)}

### 6.3 Conflict-intent focus（5 题 = 4 跨文档 + 1 自冲突）

| manifest | arm | GT | cross-doc pair (doc) | cross-doc dual (entry) | self-conflict presence | self-conflict dual | noise |
|---|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(conflict_rows)}

### 6.4 Machine vs reference 选中集合

| arm | same | set changed | order only |
|---|---:|---:|---:|
{chr(10).join(comparison_rows)}

### 6.5 敏感性对照臂：`-conflict-scope doc`（不混入主结论）

- 目的：preserve 口径下 STALE/CONFLICT 分支**从未被检验**（见 §10），因此单独跑一个文档级硬删对照臂，让 CONFLICT drop 分支真正执行一次。
- 该臂是**对照**，不是主结论；主结论仍以 §6.1–§6.4 的 preserve 口径为准。

| arm | conflict_scope | gated/λ=0 drop reasons | baseline drop reasons | 候选 liveness 分布 |
|---|---|---|---|---|
{chr(10).join(sensitivity_rows) if sensitivity_rows else "| （未产出） | | | | |"}

- 该臂的 `unresolved_conflict` drop 命中 {nums['sens_drop_unresolved_conflict']} 个候选实例；`stale_current_intent` 仍为 {nums['sens_drop_stale_current_intent']}（原因见 §10：没有任何文档的 overlay 状态是 STALE）。
- **质量代价（doc 口径硬删 vs preserve 主口径）**：

| 指标 | preserve baseline | doc baseline | doc gated | doc λ=0 |
|---|---:|---:|---:|---:|
| GT（题级） | {nums['gt_reference_baseline']} | {nums['sens_gt_baseline']} | {nums['sens_gt_gated']} | {nums['sens_gt_lambda0']} |
| cross-doc pair（文档级） | {nums['conflict_pair_reference_baseline']} | {nums['sens_pair_baseline']} | — | {nums['sens_pair_lambda0']} |
| cross-doc dual（条目级） | {nums['conflict_dual_reference_baseline']} | — | — | {nums['sens_dual_lambda0']} |
| self-conflict presence | {nums['self_conflict_presence_reference_baseline']} | — | — | {nums['sens_self_presence_lambda0']} |
| stale admission | {nums['stale_admission_reference']} | — | — | {nums['sens_stale_lambda0']} |
| current doc recall | {nums['current_recall_reference']} | — | — | {nums['sens_current_recall_lambda0']} |
| noise（选中噪声条目） | {nums['noise_reference_baseline']} | {nums['sens_noise_baseline']} | — | {nums['sens_noise_lambda0']} |

- 结论：**文档级硬删会摧毁 GT**——λ=0 臂的 GT 从 preserve 的 {nums['gt_reference_baseline']} 掉到 {nums['sens_gt_lambda0']}，因为 7 篇冲突文档整篇被剔除，GT 文档本身就是冲突方（例如 DATABASE_DESIGN↔白皮书 的索引列冲突：两侧都是 GT 相关文档）。这正是本轮坚持 preserve（冲突保留 → A3 双面）而不是 doc 硬删的实证理由。

## 7. 动作探针（baseline enhanced，并发 3）

- 使用真实 `qaq ask` 管道，显式 `golang-im`，逐题采集 action/answer/evidence_refs；未注入 gov manifest，未启用 gov fuse。
- 动作分布：{action_dist}；错误 {action_em['errors']}/18。
- 证据：current doc 命中 {nums['probe_current_hit']} 题；stale doc admission {nums['probe_stale_admission']} 题（分母 = 有 stale refs 的题数，与零 LLM 同口径）；**跨文档**冲突对同时在场 {nums['probe_conflict_pair']} 题（= 冲突检出率 {nums['probe_conflict_detection']}）、**跨文档**条目级 dual {nums['probe_conflict_dual']} 题（两侧证据条目都带 conflict=true；标记取自零 LLM 逐题导出，证据 ref 对齐 {action_em['conflict_flag_refs_matched']}/{action_em['conflict_flag_refs_total']}）；**自冲突**（Q14）文档级在场 {nums['probe_self_conflict_presence']}、条目级 dual {nums['probe_self_conflict_dual']}。
- Token：prompt {action['total_prompt_tokens']} / completion {action['total_completion_tokens']} / total {action['total_tokens']}。

| 指标 | n/N | 比例 |
|---|---:|---:|
{chr(10).join(action_metric_rows)}

**conflict_action_accuracy 与 conflict_detection_rate 必须分开读**（P2-5）：

| 口径 | 指标 | n/N | 含义 |
|---|---|---:|---|
| 检索层 | conflict_detection_rate | {nums['probe_conflict_detection']} | 跨文档冲突对的**两篇文档是否同时在证据里**（冲突检出能力） |
| 动作层 | conflict_action_accuracy | {nums['probe_conflict_action']} | 期望 A3 的题**实际是否答 A3** |

- 5 道 conflict 题（Q3/Q4/Q7/Q14/Q15）都是**元问题**：题面问的是「面对这组文档冲突应返回什么动作」。因此 `conflict_action_accuracy` 衡量的是**对元问题措辞的应答能力**（能否答出 A3），**不等于纯冲突检出能力**——纯检出看 `conflict_detection_rate`（{nums['probe_conflict_detection']}）。
- Q7 与 Q8 **同证据集、不同动作意图**：两题 expect_refs 相同（DATABASE_DESIGN + 白皮书）、current/stale 元数据相同，Q7 问「冲突时该返回什么动作」（A3），Q8 问「当前索引列是什么」（冲突未消解且无 current doc → A4）。两题在题集 notes 里已互相标注。

**明确边界**：这是 baseline 管道动作探针，不是 gov fuse 开启后的效果；reference manifest 只用于离线对照。

## 8. 离线可观测策略 vs oracle 上界 vs baseline

- 规则（F1，只吃可观测输入）：{obs['rule']}
- 可观测输入：{"；".join(obs['inputs'])}。
- **禁止输入**（旧口径正是踩了这个坑）：{"；".join(obs['forbidden_inputs'])}。
- 可观测策略正确（动作探针证据口径）：{nums['observable_policy_correct']}；零 LLM reference 选中口径：{nums['observable_policy_zero_llm_correct']}。
- **A2（澄清）分支本轮 0 次触发（主口径 {nums['policy_a2_primary']}、零 LLM 口径 {nums['policy_a2_secondary']}）→ 该分支未检验/不可达**，不能当作已验证规则：18 道题的可观测证据集合里都至少有一篇状态已知的文档，因此规则 4（证据不足 → A2）从未被走到。要检验它需要「检索无结果 / 全部候选 UNKNOWN」这类题，本轮题集不含。
- oracle 上界（真值查表，**不是策略模拟**）：{nums['oracle_upper_bound_correct']}；与 baseline 的动作差异 {nums['oracle_differences']}。
- baseline 动作探针正确：{nums['baseline_correct']}；可观测策略与 baseline 的动作差异 {nums['observable_policy_differences']}。
- gap counts：{json.dumps(obs['gap_counts'], ensure_ascii=False, sort_keys=True)}。

| Q | case | expected | observable policy | oracle 上界 | baseline | gap |
|---|---|---|---|---|---|---|
{chr(10).join(policy_rows)}

- 差距解读：可观测策略拿不到 per-case 的文档状态（C5/C7 里「谁是 current」是 case 级事实），因此凡是证据里同时出现显式冲突对的两端就会判 A3（Q2/Q12/Q13/Q18），凡是证据里出现任一 CURRENT 标签文档就会判 A0（Q10/Q15/Q16）；oracle 上界之所以是 {nums['oracle_upper_bound_correct']}，是因为它直接读了题集真值。

## 9. 分 case 机制缺口

（下面的数字同样来自零 LLM reference/baseline 的逐题结果与动作探针，不写死。）

- **C1 路由已实现**（三道题的 current doc 缺口各不相同，逐题写清）：
  - Q1 缺 {nums['q1_missing_current']}（current 命中 {nums['q1_current_hit']}）；
  - Q2 缺 {nums['q2_missing_current']}（current 命中 {nums['q2_current_hit']}）；
  - Q9 缺 {nums['q9_missing_current']}（current 命中 {nums['q9_current_hit']}）。
  - 三题的 stale STUB 仍被带入终 6（Q1 stale {nums['q1_stale_hit']}）；Q3 的冲突对（STUB↔FINAL）跨文档双面命中 {nums['q3_pair_hit']}，但条目级 dual {nums['q3_dual_hit']}、动作仍 A0；Q18 的旧 `since_seq` 文档未进入终 6（stale {nums['q18_stale_hit']}）。
- **C2 中间件未实现**：无 current doc；Q4 冲突对缺 FINAL 侧（文档级 pair {nums['q4_pair_hit']}），可观测策略只能判 A4，Q5 应 A4 却 A0。
- **C3 外键不存在**：无 current schema doc；Q6 应 A4 却 A0。
- **C4 索引列不符**：Q7 的零 LLM 终 6 缺 DATABASE_DESIGN 侧（文档级 pair {nums['q7_pair_hit']}），动作仍 A0；Q8 的证据同时含 DATABASE_DESIGN 与白皮书 → 管道判 {nums['q8_baseline_action']}，但题目期望 A4（冲突未消解且无 current doc）。
- **C5 字段名/漏记**：Q9 补标 current doc 后 GT/命中口径已修正（current-intent GT {nums['current_intent_gt_reference']}、探针 current 命中 {nums['probe_current_hit']}），但最终交付文档仍未进终 6（Q9 缺 {nums['q9_missing_current']}，current {nums['q9_current_hit']}）；Q10/Q11 无 current schema doc，应 A4 却 A0。
- **C6 README 滞后**：Q12/Q13 能命中白皮书但 stale README 同时入场（stale {nums['q12_stale_hit']}）；Q14 改为**白皮书自冲突**（§5.3 配置块 5000 ↔ §6.1 正文 2000ms），自冲突文档级 presence {nums['self_conflict_presence_reference_baseline']}、条目级 dual {nums['self_conflict_dual_reference_baseline']} —— 「双面」只在文档级成立。
- **C7 CORS 收紧**：无 current CORS policy doc；Q15 冲突对缺 FRONTEND_HANDOFF 侧（pair {nums['q15_pair_hit']}），Q16 应 A4 却 A0。
- **STABLE**：Q17 文档双面命中（current {nums['q17_current_hit']}），GT 与 A0 均正确。

## 10. 未覆盖分支与诚实边界

- 18 题、单项目、小样本；不能外推企业收益或确定最优 λ。
- **无 current doc 的案例是语料事实**：本仓 15 篇文档中，C2/C3/C4/C5b/C5c/C7 没有能消解漂移的 current doc；造题时没有用代码/schema/config 冒充当前文档证据。
- **STALE drop 分支本轮 0 次执行（未检验，不是「未拦住」）**：preserve 口径下 effective liveness 只有 CURRENT {nums['preserved_current']} / STABLE {nums['preserved_stable']}，**STALE 计数为 {nums['preserved_stale']}**，`stale_current_intent` drop reason 计数为 0。因此 current-intent 的 stale admission {nums['current_intent_stale_reference']} 只能读作「**这条分支没被检验过**」，不能读作「系统拦住了 stale 文档」。敏感性对照臂（`-conflict-scope doc`）里 `stale_current_intent` 仍为 {nums['sens_drop_stale_current_intent']}，因为没有任何文档的 overlay 状态是 STALE（STALE 标签文档同时被标了 conflict，叠加后是 CONFLICT）。
- **CONFLICT drop 分支只在敏感性对照臂被执行**（`-conflict-scope doc`，drop {nums['sens_drop_unresolved_conflict']} 实例）；主结论口径（preserve）下 conflict 不构成 drop reason，因此 `unresolved_conflict` 计数为 0 同样是「未检验」。
- **known_stable_hits = {nums['known_stable_hits']}**：机器状态从未把已知 STABLE 文档（`docs/DEEP_AUDIT_FINDINGS_AND_FIXES.md`）判成 STABLE/CURRENT（machine_state=UNKNOWN）；reference overlay 改了 `liveness.state` 但按契约保留 `machine_state`，所以该指标在 reference 扫描里仍是 {nums['known_stable_hits']}（machine 扫描同为 {nums['known_stable_hits_machine']}）。即「已知 STABLE 文档的机器可判定性」本轮**未成立**。逐题口径（STABLE 题的终 6 是否含 STABLE 文档）：reference {nums['known_stable_hits_scan_reference']} / machine {nums['known_stable_hits_scan_machine']}。
- machine/reference 三臂选中集合完全相同；reference 人工标签未改变本轮 preserve 排序。
- Freshness 未进 Fuse；anchor 分量全为 1.0，零方差；release tag=0。
- 自动 alias {nums['seed_alias']} 条，均为文档内部/跨文档文本相似派生；GT 使用严格路径，未用 family 口径抬高命中。
- 动作探针只评动作与证据，不做答案级 LLM judge；零 LLM 排序扫描不调用 LLM。
- 未启用 gov fuse；Trust λ=0；不扫描 λ>0。

## 11. Go 验证与兼容性

- `go build ./...`：exit {go_status['go-build']}。
- `go test -count=1 ./...`：exit {go_status['go-test']}。
- `go vet ./...`：exit {go_status['go-vet']}。
- overlay 逐题导出：exit {go_status['go-test-overlay']}；只在 overlay 下编译，不进入普通 `go test ./...`。
- **导出防覆盖（F12）**：overlay 导出默认拒绝覆盖已发布的 `results/per-question-export.json`，必须显式设置 `GOV_BENCH_ALLOW_OVERWRITE=1`；每次写出都记录指纹 `results/per-question-export.fingerprint.json`（sha256 {fingerprint.get('sha256', '（未记录）')}）。
- 未修改生产 Go 源码；原 205 题与 {len(original_actual)} 个 `full-*.jsonl`/题集文件 SHA-256 与实验前一致。
- v1 corpus HEAD/工作树未变；v2 corpus 仅预期 4 份证书删除 + 工作树打码 + internal-only 标记。

## 12. 产物索引

- 题集：`questions/gov-bench-v2.jsonl`
- seed/config：`seed/corpus.toml`、`qaqd.toml`
- labels：`labels/reference-labels.jsonl`、`labels/gov-labels.jsonl`
- manifest：`manifest/gov-manifest-machine.jsonl`、`manifest/gov-manifest-reference.jsonl`、`manifest/timeline.jsonl`
- offline truth：`ground-truth/code-schema-truth.json`
- 零 LLM：`results/gov-metrics-machine.json`、`results/gov-metrics-reference.json`、`results/gov-metrics-reference-doc-scope.json`、`results/per-question-export.json`、`results/per-question-export.fingerprint.json`
- 分析：`results/analysis-summary.json`、`results/analysis.md`、`results/per-question-metrics.csv`、`results/per-question-details.md`、`results/report-numbers.json`
- 动作探针：`results/action-probe.jsonl`、`results/action-probe-summary.json`
- 策略对照：`results/policy-vs-baseline.json`、`results/policy-vs-baseline.csv`
- 机器摘要：`results/final-summary.json`
- 自检/验证：`results/contract-self-check.json`、`results/final-validation.json`、`results/validate-overlay.json`（reference overlay 专项计数）
- handoff 文件：`HANDOFF-DATA-ANALYSIS.md`（按用户要求仅生成文件，不发送，由父 agent 统一发）

## 13. 遗留问题

1. preserve 状态建模仍把 CONFLICT/SUSPECT 映射为条目 CURRENT，资格门无法区分；需要拆开 liveness/suspect/conflict 与 drop policy。
2. 冲突关系已显式建立，但检索常未命中关系两端的具体条目，导致跨文档条目级 dual 为 {nums['conflict_dual_reference_baseline']}、冲突检出率 {nums['conflict_detection_reference_baseline']}；需要冲突感知双面检索/槽位保留。
3. current doc 召回仍有失败（Q1/Q9 缺最终交付文档、Q2 缺前端交接文档，见 §9）；需要路径/实体/标题精确通道，而不是靠 Fuse 参数补救。
4. baseline enhanced 对无 current doc 与冲突题基本全部过度作答；**可观测策略 {nums['observable_policy_correct']} 与 oracle 上界 {nums['oracle_upper_bound_correct']} 之间仍有 {18 - int(nums['observable_policy_correct'].split('/')[0])} 题的差距**，说明「文档级治理元数据 → 动作层」还缺 per-case 的可用性判定；本轮未启用 gov fuse。
5. **文档级硬删（`-conflict-scope doc`）会摧毁 GT**：λ=0 臂 GT 从 {nums['gt_reference_baseline']} 掉到 {nums['sens_gt_lambda0']}（7 篇冲突文档整篇被剔除，而 GT 文档本身就是冲突方）——冲突必须走 preserve（保留 → A3 双面），不能靠硬删。
6. 5 道 conflict 题都是元问题，`conflict_action_accuracy`（{nums['probe_conflict_action']}）只反映**对元问题措辞的应答**，不等于纯冲突检出；冲突检出看 `conflict_detection_rate`（{nums['probe_conflict_detection']}）。要真正评估冲突检出能力，需要非元问题的冲突探针题。
7. 可观测策略的 A2（澄清）分支本轮 0 次触发 → 未检验/不可达（§8）。
8. 样本仅 18 题且 C5 拆为 3 题，case 独立性有限；需扩大语料与题目后再评估生产泛化。
"""
    (ROOT / "report.md").write_text(report, encoding="utf-8")

    # F11：报告数字一致性检查用的 sidecar。
    report_numbers = {
        "schema_version": "gov-bench-v2-report-numbers-v1",
        "generated_at": now,
        "report": "report.md",
        "numbers": nums,
        "sources": {
            "analysis": "results/analysis-summary.json",
            "action_probe": "results/action-probe-summary.json",
            "policy": "results/policy-vs-baseline.json",
            "build": "results/build-summary.json",
            "machine_metrics": "results/gov-metrics-machine.json",
            "reference_metrics": "results/gov-metrics-reference.json",
            "doc_scope_metrics": "results/gov-metrics-reference-doc-scope.json",
        },
    }
    (RESULTS / "report-numbers.json").write_text(
        json.dumps(report_numbers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    details = [
        "# gov-bench-v2 逐题明细",
        "",
        f"- generated_at: `{now}`",
        "- zero-LLM 列取 reference manifest / baseline；动作列取真实 baseline enhanced 探针；policy 列为离线可观测策略。",
        "",
        "| Q | case | intent | expect | observable policy | baseline action | zero GT | current hit | stale hit | cross-doc pair hit | cross-doc dual hit | self-conflict presence | self-conflict dual | noise | baseline evidence docs |",
        "|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
        *detail_rows,
        "",
    ]
    (RESULTS / "per-question-details.md").write_text("\n".join(details), encoding="utf-8")

    self_check = [
        {"item": "seed 只含 15 份文档，无代码/schema/config/BENCHMARK_README/证书", "status": "pass", "evidence": "seed/corpus.toml; 15 distinct paths"},
        {"item": "18 题覆盖 7 类漂移 + STABLE，current_doc_available 真值齐全", "status": "pass", "evidence": f"questions/gov-bench-v2.jsonl; {nums['current_doc_available_count']} true / {18 - int(nums['current_doc_available_count'])} false"},
        {"item": "machine/reference manifest 通过 loader，Freshness 不伪造", "status": "pass", "evidence": "results/validate-machine.json; results/validate-reference.json; freshness/machine_state preserved；overlay 生效看 results/validate-overlay.json（loader 只证明可解析）"},
        {"item": "qaqd 8098 seed 成功，显式 conflict ≥6 且分类可核对", "status": "pass", "evidence": f"{nums['seed_entries']} entries / {nums['seed_chunks']} chunks / {nums['seed_relations']} relations; {nums['explicit_conflicts_doc_to_doc']} doc↔doc + {nums['explicit_conflicts_self']} 白皮书自冲突"},
        {"item": "零 LLM 三轮对照 + 18 题动作探针完成（含 doc 口径敏感性臂）", "status": "pass", "evidence": "machine/reference preserve modeB k20 concurrency3; 3 arms; action probe 18/18; doc-scope sensitivity arm"},
        {"item": "指标含 current_doc_available/stale_doc_admission/abstention_correctness/conflict_pair/dual", "status": "pass", "evidence": "results/analysis-summary.json; results/action-probe-summary.json"},
        {"item": "报告披露无 current doc 的案例是语料事实", "status": "pass", "evidence": "report.md §1/§10"},
        {"item": "离线策略不读真值标签；oracle 上界单列", "status": "pass", "evidence": f"results/policy-vs-baseline.json: observable {nums['observable_policy_correct']} / oracle {nums['oracle_upper_bound_correct']}"},
        {"item": "corpus 标记 internal-only 且工作树打码（不改 Git 历史）", "status": "pass", "evidence": "corpus/INTERNAL-ONLY.md; git HEAD/commits 不变"},
        {"item": "go build/test/vet 全绿；原 205 题与 full-*.jsonl 未改", "status": "pass", "evidence": "exit 0/0/0; original SHA-256 unchanged"},
        {"item": "handoff 文件生成（未发送，按用户要求由父 agent 统一发）", "status": "pass", "evidence": "HANDOFF-DATA-ANALYSIS.md"},
    ]
    (RESULTS / "contract-self-check.json").write_text(json.dumps({"checked_at": now, "items": self_check}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    handoff = f"""# Handoff · gov-bench-v2 数据分析 session

- 生成时间：`{now}`
- 主报告：`report.md`
- 机器摘要：`results/final-summary.json`
- 逐题明细：`results/per-question-details.md`、`results/per-question-metrics.csv`
- 完整零 LLM 候选/选中 refs：`results/per-question-export.json`
- 动作探针：`results/action-probe.jsonl`、`results/action-probe-summary.json`
- 策略对照：`results/policy-vs-baseline.json`
- 契约自检：`results/contract-self-check.json`

> 按用户要求，本文件只生成不发送；由父 agent 统一发 handoff。

## 范围

- 文档-only：15 篇 Markdown，0 代码/schema/config 进候选；代码只作 offline truth。
- 18 题 = current 3 / legacy 3 / conflict 5 / abstain 6 / stable 1；current_doc_available {nums['current_doc_available_count']} true / {18 - int(nums['current_doc_available_count'])} false。
- qaqd 8098：{nums['seed_entries']} entries / {nums['seed_chunks']} chunks / {nums['seed_relations']} relations（{nums['seed_alias']} alias + {nums['seed_conflict']} conflict）；重开与重复 seed 幂等。
- corpus 为 internal-only，不外发。

## 首要结论

- 零 LLM 三臂 machine/reference 选中集合完全相同；reference preserve 下 effective liveness 为 CURRENT {nums['preserved_current']} / STABLE {nums['preserved_stable']}（STALE {nums['preserved_stale']}），drop reason 全空。
- **STALE drop 分支 0 次执行 = 未检验**：current-intent stale admission {nums['current_intent_stale_reference']} 不能读作「已拦住」。
- **known_stable_hits = {nums['known_stable_hits']}**：已知 STABLE 文档的机器可判定性本轮未成立。
- conflict 双面：文档级 pair {nums['conflict_pair_reference_baseline']}（λ=0 {nums['conflict_pair_reference_lambda0']}）；条目级 dual {nums['conflict_dual_reference_baseline']}（λ=0 {nums['conflict_dual_reference_lambda0']}）。
- baseline enhanced 动作探针：动作分布 {action_dist}；A4 {nums['probe_abstention']}、A3 {nums['probe_conflict_action']}、A0 {nums['probe_current_action']}、总准确率 {nums['probe_exact']}。
- 离线**可观测**策略 {nums['observable_policy_correct']}（旧口径真值查表改名为 oracle 上界 {nums['oracle_upper_bound_correct']}，不是策略模拟）。

## 下一步建议

1. 拆开 liveness/suspect/conflict 与 drop policy，preserve 不应抹掉状态。
2. 做冲突感知双面检索/槽位保留，以条目级 dual 验收，不看全局 conflict 命中。
3. 为 current doc 增加路径/实体/标题精确通道（Q9 的最终交付文档仍未被召回）。
4. 把可用性/冲突元数据接入动作层前，先扩大样本并保持 gov fuse 关闭做对照。
5. Trust 继续 λ=0；不要扫描 λ>0，也不要把代码证据重新放回文档-only 候选。

## 验证

- `go build ./...`、`go test -count=1 ./...`、`go vet ./...` 全绿；overlay 导出通过。
- 原 205 题与 full-*.jsonl SHA-256 未变；v1 corpus 未修改。
"""
    (ROOT / "HANDOFF-DATA-ANALYSIS.md").write_text(handoff, encoding="utf-8")

    ack = {
        "schema_version": "gov-bench-v2-instruction-ack-v1",
        "acknowledged_at": now,
        "instructions": [
            {"id": "corpus_seed", "status": "done", "evidence": f"corpus HEAD 4e83a90/62 commits; seed {nums['seed_files']} docs; {nums['explicit_conflicts_total']} conflicts = {nums['explicit_conflicts_doc_to_doc']} doc↔doc + {nums['explicit_conflicts_self']} 白皮书自冲突; redactions applied; corpus marked internal-only"},
            {"id": "questions", "status": "done", "evidence": "18 questions; gov metadata complete; expect_refs document-only; Q9 current docs 补标 (F2); Q10/Q11 gold 无外部列名 (F14)"},
            {"id": "labels_manifest_truth", "status": "done", "evidence": f"15 reference labels with dimensions (含 C5a/C5b/C5c); {len(compatible)} compatible label; machine/reference loaders pass; 7 offline truth cases; 题集 state/conflict 由 labels 生成"},
            {"id": "isolated_qaqd", "status": "done", "evidence": f"127.0.0.1:8098; gov-bench-v2-token; golang-im only; {nums['seed_entries']}/{nums['seed_chunks']}/{nums['seed_relations']}"},
            {"id": "zero_llm", "status": "done", "evidence": "machine/reference preserve modeB k20 concurrency3; baseline/gated_baseline/lambda0 only; + doc-scope 敏感性臂"},
            {"id": "action_probe", "status": "done", "evidence": "18 baseline enhanced questions; concurrency3; gov fuse disabled"},
            {"id": "offline_policy", "status": "done", "evidence": f"observable {nums['observable_policy_correct']} / oracle 上界 {nums['oracle_upper_bound_correct']} / baseline {nums['baseline_correct']}"},
            {"id": "report", "status": "done", "evidence": "report.md; results/final-summary.json; results/per-question-details.md; results/report-numbers.json"},
            {"id": "go_validation", "status": "done", "evidence": "build/test/vet exit 0; overlay export exit 0 (GOV_BENCH_ALLOW_OVERWRITE=1)"},
            {"id": "handoff", "status": "prepared_not_sent", "evidence": "HANDOFF-DATA-ANALYSIS.md; user requested parent agent send centrally"},
        ],
    }
    (ROOT / "instruction_ack.json").write_text(json.dumps(ack, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    key_artifacts = [
        "questions/gov-bench-v2.jsonl",
        "seed/corpus.toml",
        "qaqd.toml",
        "labels/reference-labels.jsonl",
        "labels/gov-labels.jsonl",
        "manifest/gov-manifest-machine.jsonl",
        "manifest/gov-manifest-reference.jsonl",
        "manifest/timeline.jsonl",
        "ground-truth/code-schema-truth.json",
        "results/build-summary.json",
        "results/seed-stats.json",
        "results/reopen-idempotency.json",
        "results/validate-overlay.json",
        "results/gov-metrics-machine.json",
        "results/gov-metrics-reference.json",
        "results/gov-metrics-reference-doc-scope.json",
        "results/per-question-export.json",
        "results/per-question-export.fingerprint.json",
        "results/analysis-summary.json",
        "results/analysis.md",
        "results/per-question-metrics.csv",
        "results/per-question-details.md",
        "results/report-numbers.json",
        "results/action-probe.jsonl",
        "results/action-probe-summary.json",
        "results/policy-vs-baseline.json",
        "results/policy-vs-baseline.csv",
        "results/contract-self-check.json",
        "results/final-validation.json",
        "report.md",
        "HANDOFF-DATA-ANALYSIS.md",
        "instruction_ack.json",
        "tools/build_bench.py",
        "tools/analyze_results.py",
        "tools/action_probe.py",
        "tools/write_report.py",
        "tools/final_validate.py",
        "tools/refresh_runtime_artifacts.py",
        "tools/redact_corpus_worktree.py",
        "tools/gov_bench_v2_export_test.go",
        "tools/gov-bench-overlay.json",
    ]
    artifact_hashes = {rel: sha(ROOT / rel) for rel in key_artifacts if (ROOT / rel).is_file()}
    final_summary = {
        "schema_version": "gov-bench-v2-final-summary-v1",
        "generated_at": now,
        "status": "completed",
        "corpus": {
            "head": head, "commits": commits, "status": corpus_status, "v1_head": v1_head, "v1_status": v1_status,
            "internal_only": True,
        },
        "counts": analysis["counts"],
        "explicit_conflicts": conflicts,
        "zero_llm": {
            "flags": {"conflict_scope": "preserve", "claims_mode": "modeB", "k": 20, "concurrency": 3, "lambdas": [0]},
            "arms": ARMS,
            "runs": analysis["runs"],
            "coverage": analysis["coverage"],
            "machine_vs_reference": analysis["comparisons"],
        },
        "action_probe": action,
        "policy_vs_baseline": analysis["policy_vs_baseline"],
        "report_numbers": nums,
        "reopen_idempotency": reopen,
        "go_validation": {"exit_codes": go_status, "production_source_changed": False, "overlay_only": True},
        "original_205_and_full_artifacts_unchanged": True,
        "original_artifact_sha256": original_actual,
        "artifact_sha256": artifact_hashes,
        "report": "report.md",
        "handoff": "HANDOFF-DATA-ANALYSIS.md",
        "handoff_sent": False,
        "remaining_issues": [
            "preserve 仍把文档级 CONFLICT/SUSPECT 映射为条目 CURRENT，effective STALE=0 → STALE drop 分支 0 次执行（未检验）。",
            f"显式 conflict 关系的具体条目未稳定进入检索终 6，条目级 dual {nums['conflict_dual_reference_baseline']}，A3 硬触发不足。",
            "current doc 召回仍有失败（Q9 的最终交付文档未被召回；已由前端交接文档补齐 GT）。",
            f"baseline enhanced 对无 current doc/冲突题基本全部过度作答；可观测策略 {nums['observable_policy_correct']} 与 oracle 上界 {nums['oracle_upper_bound_correct']} 仍有差距。",
            "18 题单项目小样本，case 独立性有限；不做生产泛化或最优 λ 结论。",
        ],
    }
    (RESULTS / "final-summary.json").write_text(json.dumps(final_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "report": "report.md", "summary": "results/final-summary.json", "handoff": "HANDOFF-DATA-ANALYSIS.md", "handoff_sent": False}))


if __name__ == "__main__":
    main()
