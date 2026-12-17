#!/usr/bin/env python3
"""Aggregate final-quality artifacts into an auditable JSON/Markdown summary."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
QAQ = REPO / "qaq-agent"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def require_schema(doc: dict, expected: str, label: str) -> None:
    actual = doc.get("schema_version")
    if actual != expected:
        raise SystemExit(f"schema mismatch for {label}: expected {expected}, got {actual}")


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def percentile(values: list[int], p: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    k = (len(ordered) - 1) * p
    lo = math.floor(k)
    hi = math.ceil(k)
    if lo == hi:
        return ordered[lo]
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo))


def runtime_stats(path: Path) -> dict:
    rows = load_jsonl(path)
    latencies = [int(r.get("latency_ms") or 0) for r in rows]
    tokens = [int((r.get("tokens") or {}).get("total_tokens") or 0) for r in rows]
    prompt_tokens = [int((r.get("tokens") or {}).get("prompt_tokens") or 0) for r in rows]
    completion_tokens = [int((r.get("tokens") or {}).get("completion_tokens") or 0) for r in rows]
    error_rows = [r for r in rows if r.get("action") == "ERR" or bool(r.get("error"))]
    upstream_error_rows = sum(str(r.get("error") or "").startswith("llm:") for r in error_rows)
    harness_error_rows = len(error_rows) - upstream_error_rows
    return {
        "rows": len(rows),
        "error_rows": len(error_rows),
        "upstream_error_rows": upstream_error_rows,
        "harness_error_rows": harness_error_rows,
        "infra_error_rows": len(error_rows),
        "length_finish_rows": sum(r.get("finish_reason") == "length" for r in rows),
        "judge_missing_rows": sum(not isinstance((r.get("judge") or {}).get("correct"), int) for r in rows),
        "total_tokens": sum(tokens),
        "prompt_tokens": sum(prompt_tokens),
        "completion_tokens": sum(completion_tokens),
        "tokens_mean": round(sum(tokens) / len(tokens), 2) if tokens else None,
        "latency_ms_mean": round(sum(latencies) / len(latencies), 2) if latencies else None,
        "latency_ms_p50": percentile(latencies, 0.50),
        "latency_ms_p95": percentile(latencies, 0.95),
        "latency_ms_max": max(latencies) if latencies else None,
    }


def metric(view: dict, name: str) -> dict:
    item = view.get(name) or {}
    return {"num": item.get("num"), "den": item.get("den")}


def b2_view(summary: dict, arm: str) -> dict:
    item = summary["b2"]["arms"][arm]
    flow = item["gt_flow"]
    cross = item["metrics_cross_check"]
    return {
        "question_status": item["question_status"]["counts"],
        "fact_status": item["fact_status"]["counts"],
        "b5": {"num": flow["b5"], "den": flow["b5_denominator"], "rate": flow["b5_rate"]},
        "b5_legacy_bucket": flow["b5_legacy_bucket"],
        "b5_legacy_compat": flow["b5_legacy_compat"]["recomputed_archived_semantics"]["count"],
        "gt_cited": flow["gt_cited"],
        "gt_present": flow["gt_present"],
        "in_place_unused": flow["in_place_unused"],
        "ref_strict": {"num": cross["recomputed_ref_strict_true"], "den": cross["machine_gt_rows"]},
        "ref_hit": {"num": cross["recomputed_ref_hit_true"], "den": cross["machine_gt_rows"]},
    }


def fmt(item: dict) -> str:
    if "den" in item:
        den, num = item.get("den"), item.get("num")
    else:
        den, num = item.get("N"), item.get("n")
    if den in (None, 0):
        return "N/A"
    return f"{num}/{den}"


def build_markdown(report: dict) -> str:
    lines = [
        "# 最终质量 Bench 汇总",
        "",
        f"- generated_at: `{report['generated_at']}`",
        f"- status: `{report['status']}`",
        f"- 范围: gen-v2 默认配置；{report['scope']['baseline_questions_per_arm']} 题 Mode A/Mode B + gov-bench-v2 {report['scope']['gov_questions']} 题 + {report['scope']['feedback_scenarios']} 反馈场景；B1/B2 为零 LLM 离线复算。",
        "- 说明: 本报告是描述性回归与口径披露，不构成显著性检验，也不自动宣称上线门禁通过。",
        "",
        "## 1. 205 题核心指标",
        "",
        "| 指标 | Mode A | Mode B |",
        "|---|---:|---:|",
    ]
    for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused"):
        lines.append(f"| {name} | {fmt(report['baseline_205']['ModeA']['gate_metrics'][name])} | {fmt(report['baseline_205']['ModeB']['gate_metrics'][name])} |")
    lines.extend([
        "",
        f"> 205 题没有 current/stale 标签，因此 current_recall 为 N/A；current recall 以 gov-bench-v2 零 LLM ref recall {report['gov_bench_v2']['zero_llm']['current_doc_recall']['ref_hit']}/{report['gov_bench_v2']['zero_llm']['current_doc_recall']['ref_expected']} 为准。",
        "",
        "## 2. 205 题答案质量与资源",
        "",
        "| 指标 | Mode A | Mode B |",
        "|---|---:|---:|",
    ])
    a = report["baseline_205"]["ModeA"]
    b = report["baseline_205"]["ModeB"]
    ha = report["historical_run3"]["ModeA"]
    hb = report["historical_run3"]["ModeB"]
    lines.extend([
        f"| B5 | {fmt(a['answer_quality']['b5'])} | {fmt(b['answer_quality']['b5'])} |",
        f"| ref_strict | {fmt(a['answer_quality']['ref_strict'])} | {fmt(b['answer_quality']['ref_strict'])} |",
        f"| fully/partial/unsupported/unjudgeable | {'/'.join(str(a['answer_quality']['question_status'][k]) for k in ('fully_supported','partially_supported','unsupported','unjudgeable'))} | {'/'.join(str(b['answer_quality']['question_status'][k]) for k in ('fully_supported','partially_supported','unsupported','unjudgeable'))} |",
        f"| total tokens | {a['runtime']['total_tokens']} | {b['runtime']['total_tokens']} |",
        f"| latency p50/p95 ms | {a['runtime']['latency_ms_p50']}/{a['runtime']['latency_ms_p95']} | {b['runtime']['latency_ms_p50']}/{b['runtime']['latency_ms_p95']} |",
        f"| error rows (upstream/harness) | {a['runtime']['error_rows']} ({a['runtime']['upstream_error_rows']}/{a['runtime']['harness_error_rows']}) | {b['runtime']['error_rows']} ({b['runtime']['upstream_error_rows']}/{b['runtime']['harness_error_rows']}) |",
        "",
        "## 2.1 与历史 run3 对照（final vs run3）",
        "",
        "| 指标 | Mode A | Mode B |",
        "|---|---:|---:|",
        f"| GT | {fmt(a['gate_metrics']['gt'])} ({fmt(ha['gate_metrics']['gt'])}) | {fmt(b['gate_metrics']['gt'])} ({fmt(hb['gate_metrics']['gt'])}) |",
        f"| machine_ok | {fmt(a['gate_metrics']['machine_ok'])} ({fmt(ha['gate_metrics']['machine_ok'])}) | {fmt(b['gate_metrics']['machine_ok'])} ({fmt(hb['gate_metrics']['machine_ok'])}) |",
        f"| cross_talk | {fmt(a['gate_metrics']['cross_talk'])} ({fmt(ha['gate_metrics']['cross_talk'])}) | {fmt(b['gate_metrics']['cross_talk'])} ({fmt(hb['gate_metrics']['cross_talk'])}) |",
        f"| noise | {fmt(a['gate_metrics']['noise'])} ({fmt(ha['gate_metrics']['noise'])}) | {fmt(b['gate_metrics']['noise'])} ({fmt(hb['gate_metrics']['noise'])}) |",
        f"| in_place_unused | {fmt(a['gate_metrics']['in_place_unused'])} ({fmt(ha['gate_metrics']['in_place_unused'])}) | {fmt(b['gate_metrics']['in_place_unused'])} ({fmt(hb['gate_metrics']['in_place_unused'])}) |",
        f"| B5 | {fmt(a['answer_quality']['b5'])} ({fmt(ha['answer_quality']['b5'])}) | {fmt(b['answer_quality']['b5'])} ({fmt(hb['answer_quality']['b5'])}) |",
        f"| ref_strict | {fmt(a['answer_quality']['ref_strict'])} ({fmt(ha['answer_quality']['ref_strict'])}) | {fmt(b['answer_quality']['ref_strict'])} ({fmt(hb['answer_quality']['ref_strict'])}) |",
        f"| total tokens | {a['runtime']['total_tokens']} ({ha['runtime']['total_tokens']}) | {b['runtime']['total_tokens']} ({hb['runtime']['total_tokens']}) |",
        f"| latency p95 ms | {a['runtime']['latency_ms_p95']} ({ha['runtime']['latency_ms_p95']}) | {b['runtime']['latency_ms_p95']} ({hb['runtime']['latency_ms_p95']}) |",
        "",
        "## 3. gov-bench-v2",
        "",
        f"- action counts: `{json.dumps(report['gov_bench_v2']['action_counts'], ensure_ascii=False)}`",
        f"- exact action: {fmt(report['gov_bench_v2']['correctness']['exact_action_accuracy'])}",
        f"- gate metrics: GT {fmt(report['gov_bench_v2']['gate_metrics']['gt'])}，A0 {fmt(report['gov_bench_v2']['gate_metrics']['a0'])}，A3 {fmt(report['gov_bench_v2']['gate_metrics']['a3'])}，A4 {fmt(report['gov_bench_v2']['gate_metrics']['a4'])}",
        f"- zero-LLM current ref recall: {report['gov_bench_v2']['zero_llm']['current_doc_recall']['ref_hit']}/{report['gov_bench_v2']['zero_llm']['current_doc_recall']['ref_expected']}",
        f"- action-probe current doc any: {report['gov_bench_v2']['evidence_metrics']['current_doc_ref_hit']}/{report['gov_bench_v2']['evidence_metrics']['current_doc_ref_expected_questions']}",
        f"- errors: {report['gov_bench_v2']['evidence_metrics']['errors']}",
        "",
        "## 4. B1/B2 复算",
        "",
        f"- B1 current/stale: `{json.dumps(report['answer_quality']['b1_metrics'], ensure_ascii=False)}`",
        f"- B2 Mode A: `{json.dumps(report['answer_quality']['ModeA'], ensure_ascii=False)}`",
        f"- B2 Mode B: `{json.dumps(report['answer_quality']['ModeB'], ensure_ascii=False)}`",
        "- 必读: **引用支撑≠语义蕴含**；fact-level 使用题级任一 GT citation 代理。",
        "",
        "## 5. 反馈场景",
        "",
        f"- scenarios: {report['feedback']['scenario_count']}",
        f"- passed/failed: {report['feedback']['passed']}/{report['feedback']['failed']}",
        f"- applied_to_runtime: {report['feedback']['applied_to_runtime']}",
        "",
        "## 6. 运行稳定性与回归",
        "",
        "### 6.1 当前运行卫生",
        "",
        "| 臂 | errors | length | judge missing | total tokens |",
        "|---|---:|---:|---:|---:|",
    ])
    for arm in ("ModeA", "ModeB"):
        rt = report["baseline_205"][arm]["runtime"]
        lines.append(f"| {arm} | {rt['error_rows']} | {rt['length_finish_rows']} | {rt['judge_missing_rows']} | {rt['total_tokens']} |")
    unstable = any(
        report["baseline_205"][arm]["runtime"]["length_finish_rows"] > report["historical_run3"][arm]["runtime"]["length_finish_rows"]
        or report["baseline_205"][arm]["runtime"]["judge_missing_rows"] > report["historical_run3"][arm]["runtime"]["judge_missing_rows"]
        for arm in ("ModeA", "ModeB")
    )
    if unstable:
        lines.append("- 当前 length/judge missing 高于 run3，生成侧质量比较受上游不稳定性污染；GT、串扰、外域、noise 等检索指标仍可描述。")
    else:
        lines.append("- 当前 length/judge missing 均为 0，未出现截断；judge 解析失败与复评一致性见 §6.5。")
    lines.extend(["", "### 6.2 先前尝试", ""])
    if report["prior_attempts"]:
        lines.extend([
            "| 臂 | run | errors | length | judge missing | total tokens |",
            "|---|---|---:|---:|---:|---:|",
        ])
        for arm, item in report["prior_attempts"].items():
            rt = item["runtime"]
            lines.append(f"| {arm} | {item['stem']} | {rt['error_rows']} | {rt['length_finish_rows']} | {rt['judge_missing_rows']} | {rt['total_tokens']} |")
    else:
        lines.append("- 无先前尝试。")
    lines.extend(["", "### 6.3 配置对照", ""])
    for arm, item in report["config_comparison"].items():
        lines.append(f"- {arm}: final `{item['final']}` vs run3 `{item['run3']}`；match={item['match']}")
    lines.extend(["", "### 6.4 质量回归", ""])
    if report["quality_regressions"]:
        lines.extend([
            "| 臂 | 指标 | final | run3 | delta rate |",
            "|---|---|---:|---:|---:|",
        ])
        for item in report["quality_regressions"]:
            lines.append(f"| {item['arm']} | {item['metric']} | {fmt(item['final'])} | {fmt(item['run3'])} | {item['delta_rate']:+.6f} |")
    else:
        lines.append("- 未发现按固定方向比较的核心指标回归。")
    lines.extend([
        "",
        "### 6.5 Judge 同答案复评",
        "",
        "| 臂 | judge model | version | comparable | consistency | correct | verdict | fact count | fallback | zero extras | conflicts |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for arm in ("ModeA", "ModeB"):
        s = report["judge_consistency"][arm]
        lines.append(
            f"| {arm} | {s['judge_model']} | {s['judge_prompt_version']} | {s['comparable_rows']}/{s['rows']} | "
            f"{s['consistency_rate']*100:.2f}% | {s['correct_agreement_rate']*100:.2f}% | {s['verdict_agreement_rate']*100:.2f}% | "
            f"{s['fact_count_match_rate']*100:.2f}% | {s['fact_alignment_fallback_rows']} | {s['zero_fact_extras_discarded_rows']} | {s['verdict_correct_conflict_rows']} |"
        )
    if report["baseline_rejudge"] or report["candidate_rejudge"]:
        lines.extend([
            "",
            "### 6.6 同口径复评（judge-v2）：step 基线 vs mimo 候选",
            "",
            "| 臂 | step judge accuracy | mimo judge accuracy | Δ judge | step machine_ok | mimo machine_ok | Δ machine |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ])
        for arm in ("ModeA", "ModeB"):
            b = report["baseline_rejudge"].get(arm)
            c = report["candidate_rejudge"].get(arm)
            if not b or not c:
                continue
            lines.append(
                f"| {arm} | {b['judge_accuracy']*100:.2f}% ({b['judge_correct']}/{b['judge_usable']}) | "
                f"{c['judge_accuracy']*100:.2f}% ({c['judge_correct']}/{c['judge_usable']}) | "
                f"{(c['judge_accuracy']-b['judge_accuracy'])*100:+.2f}pp | {fmt(b['machine_ok'])} | {fmt(c['machine_ok'])} | "
                f"{(c['machine_ok']['rate']-b['machine_ok']['rate'])*100:+.2f}pp |"
            )
    lines.extend([
        "",
        "## 7. 产物与哈希",
        "",
        "| 产物 | SHA-256 |",
        "|---|---|",
    ])
    for path, digest in report["artifact_sha256"].items():
        lines.append(f"| `{path}` | `{digest}` |")
    lines.extend([
        "",
        "## 8. 边界",
        "",
        "- 默认 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴冻结。",
        "- 反馈场景为 synthetic，且 applied_to_runtime=false。",
        "- B1/B2 为离线复算，零新增 LLM；未做逐句 NLI 或新的人工语义标注。",
        "- 205 题最终结果与历史 run3 的差分是描述性观察，不能替代统计显著性检验。",
        "- gov-bench-v2 的 per-question arms 与 gov-metrics 为 fresh；build-summary/seed-stats 为静态发布计数，已在 JSON 的 counts_provenance 披露。",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--generated-at", default=None)
    parser.add_argument("--mode-a-stem", default="full-enhanced-modeA-r1")
    parser.add_argument("--mode-b-stem", default="full-enhanced-modeB-r1")
    args = parser.parse_args()
    generated_at = args.generated_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    mode_a_stem = args.mode_a_stem
    mode_b_stem = args.mode_b_stem

    required = {
        "modeA_metrics": HERE / f"{mode_a_stem}.metrics.json",
        "modeB_metrics": HERE / f"{mode_b_stem}.metrics.json",
        "modeA_results": HERE / f"{mode_a_stem}.jsonl",
        "modeB_results": HERE / f"{mode_b_stem}.jsonl",
        "answer_quality": HERE / "answer-quality/artifacts/summary.json",
        "answer_quality_inputs": HERE / "answer-quality/artifacts/b2-summary.json",
        "gov": HERE / "gov-bench-v2/action-probe-summary.json",
        "gov_probe_export": HERE / "gov-bench-v2/action-probe-export.json",
        "gov_metrics": HERE / "gov-action-probe.metrics.json",
        "gov_zero_llm": HERE / "gov-bench-v2/analysis-summary.json",
        "gov_export": HERE / "gov-bench-v2/per-question-export.json",
        "feedback": HERE / "feedback-bench.json",
        "judge_A": HERE / "judge-consistency-modeA.json",
        "judge_B": HERE / "judge-consistency-modeB.json",
    }
    missing = [str(p) for p in required.values() if not p.is_file()]
    if missing:
        raise SystemExit("missing required artifacts: " + ", ".join(missing))

    ma = load_json(required["modeA_metrics"])
    mb = load_json(required["modeB_metrics"])
    aq = load_json(required["answer_quality"])
    aq_inputs = load_json(required["answer_quality_inputs"])
    require_schema(ma, "qaq-gate-metrics-v3", "ModeA gate metrics")
    require_schema(mb, "qaq-gate-metrics-v3", "ModeB gate metrics")
    require_schema(aq, "answer-quality-summary-v1", "answer-quality summary")
    require_schema(aq_inputs, "answer-quality-b2-v1", "answer-quality inputs")
    for arm, path in (("ModeA", required["modeA_results"]), ("ModeB", required["modeB_results"])):
        expected = aq_inputs["arms"][arm]["inputs"]["results"]["sha256"]
        actual = sha256(path)
        if expected != actual:
            raise SystemExit(f"answer-quality provenance mismatch for {arm}: {expected} != {actual}")
    gov = load_json(required["gov"])
    gov_metrics = load_json(required["gov_metrics"])
    require_schema(gov, "gov-bench-v2-action-probe-v1", "gov action probe")
    require_schema(gov_metrics, "qaq-gate-metrics-v3", "gov gate metrics")
    gov_source = Path(gov_metrics["run_meta"]["source_path"])
    if not gov_source.is_absolute():
        gov_source = QAQ / gov_source
    if gov_source.resolve() != (required["gov"].parent / "action-probe.jsonl").resolve():
        raise SystemExit("gov gate metrics source_path does not match the fresh action probe")
    gov_zero = load_json(required["gov_zero_llm"])
    gov_probe_export = load_json(required["gov_probe_export"])
    feedback = load_json(required["feedback"])
    require_schema(gov_zero, "gov-bench-v2-analysis-v2", "gov zero-LLM analysis")
    require_schema(gov_probe_export, "gov-action-probe-export-v1", "gov probe export sidecar")
    require_schema(feedback, "fb-bench-report-v1", "feedback benchmark")
    judge_a = load_json(required["judge_A"])
    judge_b = load_json(required["judge_B"])
    require_schema(judge_a["summary"], "qaq-judge-consistency-v3", "ModeA judge consistency")
    require_schema(judge_b["summary"], "qaq-judge-consistency-v3", "ModeB judge consistency")
    for label, doc, result_path in (("ModeA", judge_a, required["modeA_results"]), ("ModeB", judge_b, required["modeB_results"])):
        if doc["summary"].get("results_sha256") != sha256(result_path):
            raise SystemExit(f"{label} judge consistency results_sha256 does not match the current run")
    baseline_rejudge = {}
    candidate_rejudge = {}
    for arm in ("ModeA", "ModeB"):
        path = HERE / f"baseline-rejudge-{arm}.json"
        if path.is_file():
            doc = load_json(path)
            require_schema(doc, "qaq-same-rubric-rejudge-v1", f"{arm} baseline rejudge")
            baseline_rejudge[arm] = doc
        path = HERE / f"candidate-rejudge-{arm}.json"
        if path.is_file():
            doc = load_json(path)
            require_schema(doc, "qaq-same-rubric-rejudge-v1", f"{arm} candidate rejudge")
            candidate_rejudge[arm] = doc
    export_path = required["gov_export"]
    if gov_probe_export.get("export_sha256") != sha256(export_path):
        raise SystemExit("action probe export sidecar does not match the final zero-LLM export")
    evidence_metrics = gov.get("evidence_metrics") or {}
    matched = evidence_metrics.get("conflict_flag_refs_matched")
    total = evidence_metrics.get("conflict_flag_refs_total")
    if matched is None or total is None or matched != total:
        raise SystemExit("action probe conflict flags did not match the export candidate table")
    if gov_zero.get("action_probe") != gov:
        raise SystemExit("analysis-summary embedded action probe differs from the standalone probe")
    gov_zero_baseline = gov_zero["runs"]["machine"]["overall"]["baseline"]
    runtime_a = runtime_stats(required["modeA_results"])
    runtime_b = runtime_stats(required["modeB_results"])

    baseline = {
        "ModeA": {
            "run_meta": ma["run_meta"],
            "gate_metrics": {name: metric(ma, name) for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")},
            "answer_quality": b2_view(aq, "ModeA"),
            "runtime": runtime_a,
        },
        "ModeB": {
            "run_meta": mb["run_meta"],
            "gate_metrics": {name: metric(mb, name) for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")},
            "answer_quality": b2_view(aq, "ModeB"),
            "runtime": runtime_b,
        },
    }

    hist_ma = load_json(QAQ / "bench-results/gen-v3-entry/baseline-modeA.metrics.v3.json")
    hist_mb = load_json(QAQ / "bench-results/gen-v3-entry/baseline-modeB.metrics.v3.json")
    hist_aq = load_json(QAQ / "bench-results/analysis/answer-quality/artifacts/summary.json")
    hist_inputs = load_json(QAQ / "bench-results/analysis/answer-quality/artifacts/b2-summary.json")
    for arm, name in (("ModeA", "full-enhanced-modeA.jsonl"), ("ModeB", "full-enhanced-modeB.jsonl")):
        expected = hist_inputs["arms"][arm]["inputs"]["results"]["sha256"]
        actual = sha256(QAQ / "bench-results" / name)
        if expected != actual:
            raise SystemExit(f"historical run3 hash mismatch for {arm}: {expected} != {actual}")
    historical = {
        "ModeA": {
            "run_meta": hist_ma["run_meta"],
            "gate_metrics": {name: metric(hist_ma, name) for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")},
            "answer_quality": b2_view(hist_aq, "ModeA"),
            "runtime": runtime_stats(QAQ / "bench-results/full-enhanced-modeA.jsonl"),
        },
        "ModeB": {
            "run_meta": hist_mb["run_meta"],
            "gate_metrics": {name: metric(hist_mb, name) for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")},
            "answer_quality": b2_view(hist_aq, "ModeB"),
            "runtime": runtime_stats(QAQ / "bench-results/full-enhanced-modeB.jsonl"),
        },
    }

    prior_attempts = {}
    for label, stem in (("ModeA", "full-enhanced-modeA-r1"), ("ModeB", "full-enhanced-modeB-r1")):
        path = HERE / f"{stem}.jsonl"
        if path.is_file() and stem not in (mode_a_stem, mode_b_stem):
            prior_attempts[label] = {"stem": stem, "runtime": runtime_stats(path)}

    def ratio(item: dict) -> float | None:
        den = item.get("den")
        return None if not den else item.get("num", 0) / den

    quality_regressions = []
    config_comparison = {}
    for arm in ("ModeA", "ModeB"):
        final_hash = baseline[arm]["run_meta"].get("config_hash")
        hist_hash = historical[arm]["run_meta"].get("config_hash")
        config_comparison[arm] = {"final": final_hash, "run3": hist_hash, "match": final_hash == hist_hash}
        comparisons = []
        for name in ("gt", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused"):
            comparisons.append((name, baseline[arm]["gate_metrics"][name], historical[arm]["gate_metrics"][name], name in {"gt", "a0", "a3", "a4"}))
        comparisons.append(("ref_strict", baseline[arm]["answer_quality"]["ref_strict"], historical[arm]["answer_quality"]["ref_strict"], True))
        for name, final_item, hist_item, higher_better in comparisons:
            final_rate, hist_rate = ratio(final_item), ratio(hist_item)
            if final_rate is None or hist_rate is None:
                continue
            if (higher_better and final_rate < hist_rate) or (not higher_better and final_rate > hist_rate):
                quality_regressions.append({
                    "arm": arm,
                    "metric": name,
                    "final": final_item,
                    "run3": hist_item,
                    "delta_rate": round(final_rate - hist_rate, 6),
                })

    artifact_paths = list(required.values()) + [
        HERE / f"{mode_a_stem}.jsonl.meta.json",
        HERE / f"{mode_b_stem}.jsonl.meta.json",
        HERE / "feedback-bench.md",
    ]
    hygiene_ok = (
        runtime_a["rows"] == runtime_b["rows"] == 205
        and runtime_a["error_rows"] == runtime_b["error_rows"] == 0
        and runtime_a["length_finish_rows"] <= historical["ModeA"]["runtime"]["length_finish_rows"]
        and runtime_b["length_finish_rows"] <= historical["ModeB"]["runtime"]["length_finish_rows"]
        and runtime_a["judge_missing_rows"] <= historical["ModeA"]["runtime"]["judge_missing_rows"]
        and runtime_b["judge_missing_rows"] <= historical["ModeB"]["runtime"]["judge_missing_rows"]
        and ma["run_meta"].get("prompt_version") == mb["run_meta"].get("prompt_version") == "gen-v2"
        and gov.get("questions") == 18
        and gov.get("evidence_metrics", {}).get("errors") == 0
        and feedback.get("scenario_count") == 43
        and feedback.get("failed") == 0
    )
    config_match = all(v["match"] for v in config_comparison.values())
    if not hygiene_ok:
        status = "completed_with_issues"
    elif quality_regressions:
        status = "completed_with_regressions"
    elif not config_match:
        status = "completed_with_config_delta"
    else:
        status = "completed"
    report = {
        "schema_version": "qaq-final-quality-summary-v2",
        "generated_at": generated_at,
        "status": status,
        "scope": {
            "default_prompt": "gen-v2",
            "baseline_questions_per_arm": runtime_a["rows"],
            "gov_questions": gov.get("questions"),
            "feedback_scenarios": feedback.get("scenario_count"),
            "generation_model": judge_a["summary"].get("generation_model"),
            "generation_max_tokens": judge_a["summary"].get("generation_max_tokens"),
            "generation_temperature": judge_a["summary"].get("generation_temperature"),
            "judge_prompt_version": judge_a["summary"].get("judge_prompt_version"),
            "judge_prompt_sha256": judge_a["summary"].get("judge_prompt_sha256"),
            "llm_calls_for_b1_b2": 0,
        },
        "baseline_205": baseline,
        "historical_run3": historical,
        "prior_attempts": prior_attempts,
        "config_comparison": config_comparison,
        "quality_regressions": quality_regressions,
        "judge_consistency": {
            "ModeA": judge_a["summary"],
            "ModeB": judge_b["summary"],
        },
        "baseline_rejudge": baseline_rejudge,
        "candidate_rejudge": candidate_rejudge,
        "gov_bench_v2": {
            "generated_at": gov.get("generated_at"),
            "action_counts": gov.get("action_counts"),
            "correctness": gov.get("correctness"),
            "gate_metrics": {name: metric(gov_metrics, name) for name in ("gt", "current_recall", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")},
            "evidence_metrics": gov.get("evidence_metrics"),
            "total_tokens": gov.get("total_tokens"),
            "elapsed_ms_sum": gov.get("elapsed_ms_sum"),
            "zero_llm": {
                "generated_at": gov_zero.get("generated_at"),
                "gt": gov_zero_baseline.get("gt_in_final6"),
                "current_doc_recall": gov_zero_baseline.get("current_doc_recall"),
                "stale_doc_admission": gov_zero_baseline.get("stale_doc_admission"),
                "conflict_pair": gov_zero_baseline.get("conflict_pair"),
                "conflict_dual": gov_zero_baseline.get("conflict_dual"),
                "noise_selected": gov_zero_baseline.get("noise_selected"),
                "counts_provenance": "fresh per-question export + fresh gov-metrics; gov-metrics performs its own live retrieval, so coverage counters are a separate snapshot; build-summary/seed-stats are static published counts",
            },
        },
        "answer_quality": {
            "generated_at": aq.get("generated_at"),
            "b1_metrics": aq["b1"]["metrics"],
            "ModeA": b2_view(aq, "ModeA"),
            "ModeB": b2_view(aq, "ModeB"),
            "critical_disclosure": "引用支撑≠语义蕴含；fact-level 使用题级任一 GT citation 代理。",
        },
        "feedback": {
            "generated_at": feedback.get("generated_at"),
            "scenario_count": feedback.get("scenario_count"),
            "passed": feedback.get("passed"),
            "failed": feedback.get("failed"),
            "synthetic": feedback.get("synthetic"),
            "applied_to_runtime": feedback.get("applied_to_runtime"),
        },
        "artifact_sha256": {str(p.relative_to(REPO)).replace("\\", "/"): sha256(p) for p in artifact_paths if p.is_file()},
        "boundaries": [
            "默认 gen-v2；自动动作层、gov fuse、Trust λ、credit、cap、路由轴冻结。",
            "反馈场景为 synthetic，applied_to_runtime=false。",
            "B1/B2 为离线复算，零新增 LLM；引用支撑不等于语义蕴含。",
        ],
    }
    out_json = HERE / "final-quality-summary.json"
    out_md = HERE / "final-quality-summary.md"
    if out_json.exists() or out_md.exists():
        archive = HERE / "summary-history" / generated_at.replace(":", "-")
        archive.mkdir(parents=True, exist_ok=True)
        if out_json.exists():
            shutil.copy2(out_json, archive / out_json.name)
        if out_md.exists():
            shutil.copy2(out_md, archive / out_md.name)
    out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_md.write_text(build_markdown(report), encoding="utf-8")
    print(json.dumps({"ok": True, "status": report["status"], "out": str(out_json), "out_md": str(out_md)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
