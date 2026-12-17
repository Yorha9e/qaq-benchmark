#!/usr/bin/env python3
"""Run B1/B2 offline answer-quality evaluations and write auditable artifacts.

Example (from the repository root):
  python -B qaq-agent/bench-results/analysis/answer-quality/evaluate.py

No LLM, network, production-code, or raw-result mutation is performed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Sequence

from b1_current_stale import B1_METRICS, evaluate_b1, render_b1_markdown
from b2_support import (
    FACT_STATUSES,
    QUESTION_STATUSES,
    combine_b2_summaries,
    evaluate_b2_arm,
    render_b2_markdown,
)
from common import (
    EvaluationError,
    compact_json,
    ensure_safe_targets,
    input_provenance,
    load_family,
    load_questions,
    load_results,
    normalize_timestamp,
    percent,
    write_csv,
    write_json,
    write_jsonl,
    write_text,
)


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[3]
QAQ_ROOT = REPO_ROOT / "qaq-agent"

B1_QUESTION_FIELDS = [
    "qid",
    "status",
    "intent",
    "type",
    "action",
    "expected_action",
    "observed_action",
    "action_matches_expected",
    "routing_error",
    "routing_error_kind",
    "result_present",
    "current_doc_available",
    "current_doc_refs",
    "stale_doc_refs",
    "cited_current_refs",
    "cited_stale_refs",
    "cited_both_refs",
    "cited_unclassified_refs",
    "citations",
    "selected_evidence_refs_recorded",
    "selected_current_refs_auxiliary",
    "selected_stale_refs_auxiliary",
    "selected_current_not_cited_auxiliary",
    "selected_stale_not_cited_auxiliary",
    "warning_terms",
    "warning_excerpt",
    "stale_warning_applicability",
    "stale_warning_applicable",
    "stale_warning_exempt",
    "stale_warning_exemption_withheld",
    "current_conclusion_proxy",
    *B1_METRICS,
    "false_current_claim_reasons",
    "label_mismatches",
]
B1_UNLABELED_FIELDS = [
    "qid",
    "status",
    "reason",
    *B1_METRICS,
]
B2_QUESTION_FIELDS = [
    "arm",
    "qid",
    "status",
    "unjudgeable_reasons",
    "type",
    "judging",
    "split",
    "expect_action",
    "actual_action",
    "result_present",
    "result_error",
    "judge_present",
    "judge_usable",
    "judge_correct",
    "facts_total",
    "fact_counts",
    "has_gt_refs",
    "gt_refs",
    "citations_recorded",
    "citation_count",
    "citation_refs",
    "answer_text_ref_count",
    "answer_text_refs",
    "merged_citation_count",
    "merged_citation_refs",
    "non_gt_citation_refs",
    "gt_cited",
    "gt_cited_structured_only",
    "gt_citation_matches",
    "evidence_refs_recorded",
    "gt_present",
    "gt_evidence_matches",
    "gt_present_and_cited",
    "in_place_unused",
    "b5",
    "b5_legacy_bucket",
    "legacy_route_bucket",
    "legacy_path_gt_cited",
    "legacy_b5_archived_semantics",
    "archived_ref_applicable",
    "archived_ref_hit",
    "archived_ref_strict",
    "recomputed_ref_hit",
    "recomputed_ref_strict",
    "recomputed_ref_hit_merged",
    "recomputed_ref_strict_merged",
    "recomputed_machine_ok",
    "ref_hit_matches_archived",
    "ref_strict_matches_archived",
]
B2_FACT_FIELDS = [
    "arm",
    "qid",
    "fact_index",
    "fact",
    "verdict",
    "judge_reason",
    "status",
    "reason",
    "gt_cited",
    "gt_citation_matches",
    "support_scope",
]

ARTIFACT_NAMES = [
    "b1-per-question.json",
    "b1-per-question.csv",
    "b1-unlabeled-205.json",
    "b1-unlabeled-205.csv",
    "b1-summary.json",
    "b1-summary.md",
    "b2-ModeA-per-question.json",
    "b2-ModeA-per-question.csv",
    "b2-ModeA-facts.jsonl",
    "b2-ModeA-facts.csv",
    "b2-ModeA-summary.json",
    "b2-ModeB-per-question.json",
    "b2-ModeB-per-question.csv",
    "b2-ModeB-facts.jsonl",
    "b2-ModeB-facts.csv",
    "b2-ModeB-summary.json",
    "b2-summary.json",
    "b2-summary.md",
    "summary.json",
    "summary.md",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gov-questions",
        type=Path,
        default=REPO_ROOT / "gov-bench-v2/questions/gov-bench-v2.jsonl",
    )
    parser.add_argument(
        "--gov-results",
        type=Path,
        default=REPO_ROOT / "gov-bench-v2/results/action-probe.jsonl",
    )
    parser.add_argument(
        "--baseline-questions",
        type=Path,
        default=QAQ_ROOT / "bench-questions/bench-questions-v0.jsonl",
    )
    parser.add_argument(
        "--mode-a",
        type=Path,
        default=QAQ_ROOT / "bench-results/full-enhanced-modeA.jsonl",
    )
    parser.add_argument(
        "--mode-b",
        type=Path,
        default=QAQ_ROOT / "bench-results/full-enhanced-modeB.jsonl",
    )
    parser.add_argument("--family-db", type=Path, default=QAQ_ROOT / "bench.db")
    parser.add_argument("--output-dir", type=Path, default=SCRIPT_DIR / "artifacts")
    parser.add_argument("--generated-at", default=None, help="RFC3339 timestamp for reproducible reports")
    parser.add_argument("--expected-gov-questions", type=int, default=18)
    parser.add_argument("--expected-baseline-questions", type=int, default=205)
    return parser


def _require_same_qids(
    label: str, questions: dict[str, dict[str, Any]], results: dict[str, dict[str, Any]]
) -> None:
    missing = sorted(set(questions) - set(results))
    unknown = sorted(set(results) - set(questions))
    if missing or unknown:
        raise EvaluationError(
            f"{label} result/label qid mismatch: missing={missing[:5]}, unknown={unknown[:5]}"
        )


def render_root_markdown(summary: dict[str, Any]) -> str:
    b1 = summary["b1"]
    lines = [
        "# Answer-quality evaluation summary",
        "",
        f"- generated_at: `{summary['generated_at']}`",
        "- 范围: 只读离线分析；未改生产代码、未改原始结果、未调用 LLM。",
        "",
        "## B1 current/stale（gov-bench-v2 18 题）",
        "",
        f"- 205 题基线缺标签: **{b1['coverage']['baseline_unlabeled']} N/A**。",
        f"- stale warning 分母 = applicable **{b1['stale_warning_coverage']['applicable_denominator']}**；"
        f"A3/A4 豁免 **{b1['stale_warning_coverage']['not_applicable']}** 题记 N/A。",
        f"- 动作豁免只对契约一致（expected 同属 A3/A4）的题成立；豁免被扣留 "
        f"**{b1['stale_warning_coverage'].get('exemption_withheld_count', 0)}** 题；"
        f"expected vs observed 路由错误 **{b1['stale_warning_coverage'].get('routing_error_count', 0)}** 题。",
        "| 指标 | Num | Den | Rate |",
        "|---|---:|---:|---:|",
    ]
    for name in (*B1_METRICS, "action_routing_error"):
        item = b1["metrics"][name]
        lines.append(f"| {name} | {item['num']} | {item['den']} | {percent(item['rate'])} |")
    lines.extend(["", "## B2 答案支撑度（205 题 baseline；本次输入见 b2-summary.json provenance）", ""])
    for arm in ("ModeA", "ModeB"):
        item = summary["b2"]["arms"][arm]
        counts = item["question_status"]["counts"]
        flow = item["gt_flow"]
        compat = flow["b5_legacy_compat"]
        lines.append(
            f"- {arm}: fully **{counts['fully_supported']}**, partially **{counts['partially_supported']}**, "
            f"unsupported **{counts['unsupported']}**, unjudgeable **{counts['unjudgeable']}**；"
            f" B5 **{flow['b5']}/{flow['b5_denominator']} = {percent(flow['b5_rate'])}**。"
        )
        lines.append(
            f"  - B5 兼容口径：归档 `B5_cited_gt_but_wrong` = **{compat['archived_legacy_bucket']['count']}**"
            f"（按归档语义复算 = **{compat['recomputed_archived_semantics']['count']}**，一致="
            f"{compat['recomputed_archived_semantics']['matches_archived']}）；"
            f"家族口径 `b5_legacy_bucket` = **{compat['recomputed_family_aware_a0_bucket']['count']}**。"
            "两者口径不同，不可互换。"
        )
    lines.extend(
        [
            "",
            "## 必读口径",
            "",
            "- **引用支撑≠语义蕴含**；B2 fact-level 使用题级任一 GT citation 代理，没有 fact→citation 对齐。",
            "- B2 引用记账 = 结构化 citations + 答案文本中提取的已知 SourceRef（合并）；文本提及仍是字面引用，不是语义蕴含。",
            "- B1 warning 是词法信号（含裸“冲突”，并对否定表述做保护）；否定保护不吞掉“无法确认”类警示。",
            "- B1 否定保护采用半否定语义：不确定性词作谓语（无法确认有冲突）记正面警示；"
            "不确定性词作定语修饰被否定的风险名词（未发现无法确认的冲突）落在否定范围内，不产生假阳性。",
            "- B1 无索引锚点剥离在终止标点处截断（中文/ASCII 冒号 + 全角 ！ ？ … — 《 》 ｜ 等），"
            "终止标点后的正文与警示词不会被吞掉；引用账本不受影响。",
            "- B1 A3/A4 动作豁免陈旧警示只对契约一致（expected 同属 A3/A4）的题成立；"
            "契约要求直接作答而实际 A3/A4 的题不豁免，另计路由错误（expected/observed 分桶）。",
            "- B1 false current 的“当前结论”以 A0 实质答案为操作性代理；只有整段是失败占位才算占位。",
            "- 同一文档同时在 current/stale 列表时按 both 语义两侧都计入，不出现“两边都不计”。",
            "- B2 无 GT refs 的题记 unjudgeable；evidence_refs 缺失时 GT 在场为 unknown。",
            "- 详见 `b1-summary.md` 与 `b2-summary.md`；逐题与 fact 原始判定字段均留在同目录。",
            "",
        ]
    )
    return "\n".join(lines)


def run(args: argparse.Namespace) -> dict[str, Any]:
    generated_at = normalize_timestamp(args.generated_at)
    input_paths = [
        args.gov_questions,
        args.gov_results,
        args.baseline_questions,
        args.mode_a,
        args.mode_b,
        args.family_db,
    ]
    output_dir = ensure_safe_targets(args.output_dir, ARTIFACT_NAMES, input_paths)

    gov_questions = load_questions(args.gov_questions)
    gov_results = load_results(args.gov_results)
    baseline_questions = load_questions(args.baseline_questions)
    mode_a_results = load_results(args.mode_a)
    mode_b_results = load_results(args.mode_b)
    _require_same_qids("gov-bench-v2", gov_questions, gov_results)
    _require_same_qids("ModeA", baseline_questions, mode_a_results)
    _require_same_qids("ModeB", baseline_questions, mode_b_results)

    family = load_family(args.family_db)
    b1_provenance = {
        "gov_questions": input_provenance(args.gov_questions, len(gov_questions)),
        "gov_results": input_provenance(args.gov_results, len(gov_results)),
        "baseline_questions": input_provenance(args.baseline_questions, len(baseline_questions)),
    }
    b1_summary, b1_rows, b1_unlabeled = evaluate_b1(
        gov_questions,
        gov_results,
        baseline_questions,
        generated_at=generated_at,
        provenance=b1_provenance,
        expected_primary_questions=args.expected_gov_questions,
        expected_baseline_questions=args.expected_baseline_questions,
    )

    arm_summaries: dict[str, dict[str, Any]] = {}
    b2_rows: dict[str, list[dict[str, Any]]] = {}
    b2_facts: dict[str, list[dict[str, Any]]] = {}
    for arm, result_path, results in (
        ("ModeA", args.mode_a, mode_a_results),
        ("ModeB", args.mode_b, mode_b_results),
    ):
        provenance = {
            "questions": input_provenance(args.baseline_questions, len(baseline_questions)),
            "results": input_provenance(result_path, len(results)),
        }
        summary, question_rows, fact_rows = evaluate_b2_arm(
            arm,
            baseline_questions,
            results,
            family,
            generated_at=generated_at,
            provenance=provenance,
            expected_questions=args.expected_baseline_questions,
        )
        arm_summaries[arm] = summary
        b2_rows[arm] = question_rows
        b2_facts[arm] = fact_rows
    b2_summary = combine_b2_summaries(arm_summaries, generated_at)

    root_summary = {
        "schema_version": "answer-quality-summary-v1",
        "generated_at": generated_at,
        "scope": {
            "offline": True,
            "llm_calls": 0,
            "production_code_modified": False,
            "raw_results_modified": False,
            "b1_primary_questions": len(gov_questions),
            "b1_unlabeled_baseline_questions": len(b1_unlabeled),
            "b2_questions_per_arm": len(baseline_questions),
        },
        "b1": {
            "coverage": b1_summary["coverage"],
            "metrics": b1_summary["metrics"],
            "stale_warning_coverage": b1_summary["stale_warning_coverage"],
            "action_routing": b1_summary["action_routing"],
            "failures": b1_summary["failures"],
        },
        "b2": {
            "arms": {
                arm: {
                    "coverage": item["coverage"],
                    "question_status": item["question_status"],
                    "fact_status": item["fact_status"],
                    "gt_flow": item["gt_flow"],
                    "metrics_cross_check": item["metrics_cross_check"],
                }
                for arm, item in arm_summaries.items()
            },
            "paired_B_minus_A": b2_summary["paired_B_minus_A"],
        },
        "critical_limitations": [
            "引用支撑≠语义蕴含。",
            "B1 205 题无 current/stale 标签，明确 N/A。",
            "B2 fact-level 使用题级任一 GT citation 代理；无 GT refs 的题 unjudgeable。",
            "B2 引用记账合并答案文本 SourceRef，仍只是字面引用记账。",
            "b5_legacy_bucket（家族口径）≠ 归档 B5_cited_gt_but_wrong（43/41），口径差异逐项披露。",
            "B1 stale warning 分母为 applicable；A3/A4 动作豁免仅对 expected 同属 A3/A4 的题成立，其余记路由错误。",
            "B1 否定保护为半否定语义：谓语位置的不确定性词记正面警示，定语修饰被否定名词的不确定性词落在否定范围内。",
            "B1 无索引锚点剥离在终止标点（含全角 ！ ？ … — 《 》 ｜）处截断；引用账本仍记录完整锚点。",
            "B1 已知残余边界：未配对闭合括号可能造成锚点尾部残留假阳性；ASCII 逗号/句点/连字符/下划线紧接非空白正文时可能吞掉正文假阴性；当前 18 题未触发。",
        ],
        "artifacts": ARTIFACT_NAMES,
    }

    # B1 artifacts.
    write_json(output_dir / "b1-per-question.json", b1_rows)
    write_csv(output_dir / "b1-per-question.csv", b1_rows, B1_QUESTION_FIELDS)
    write_json(output_dir / "b1-unlabeled-205.json", b1_unlabeled)
    write_csv(output_dir / "b1-unlabeled-205.csv", b1_unlabeled, B1_UNLABELED_FIELDS)
    write_json(output_dir / "b1-summary.json", b1_summary)
    write_text(output_dir / "b1-summary.md", render_b1_markdown(b1_summary, b1_rows))

    # B2 artifacts.
    for arm in ("ModeA", "ModeB"):
        write_json(output_dir / f"b2-{arm}-per-question.json", b2_rows[arm])
        write_csv(output_dir / f"b2-{arm}-per-question.csv", b2_rows[arm], B2_QUESTION_FIELDS)
        write_jsonl(output_dir / f"b2-{arm}-facts.jsonl", b2_facts[arm])
        write_csv(output_dir / f"b2-{arm}-facts.csv", b2_facts[arm], B2_FACT_FIELDS)
        write_json(output_dir / f"b2-{arm}-summary.json", arm_summaries[arm])
    write_json(output_dir / "b2-summary.json", b2_summary)
    write_text(output_dir / "b2-summary.md", render_b2_markdown(b2_summary))
    write_json(output_dir / "summary.json", root_summary)
    write_text(output_dir / "summary.md", render_root_markdown(root_summary))

    return {
        "status": "ok",
        "generated_at": generated_at,
        "output_dir": str(output_dir.resolve()),
        "b1": b1_summary["metrics"],
        "b2": {
            arm: {
                "question_status": item["question_status"]["counts"],
                "fact_status": item["fact_status"]["counts"],
                "b5": item["gt_flow"]["b5"],
                "b5_denominator": item["gt_flow"]["b5_denominator"],
            }
            for arm, item in arm_summaries.items()
        },
        "artifact_count": len(ARTIFACT_NAMES),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except (EvaluationError, ValueError, OSError) as exc:
        print(compact_json({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    print(compact_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
