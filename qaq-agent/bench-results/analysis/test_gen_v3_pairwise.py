#!/usr/bin/env python3
"""gen_v3_pairwise.py / gen_v3_summary.py 的回归测试（仅用标准库）。

运行：python -B bench-results/analysis/test_gen_v3_pairwise.py

分两层：
  1. 单元测试：用最小构造数据锁住 F1–F13 的判定口径（校验/剔除/护栏/合规率）。
  2. 真实数据断言：对仓库里已归档的 gen-v3 r2 结果与官方 gate metrics 跑一遍，
     断言报告里的关键数字与归档一致（防止脚本口径漂移或被手改）。
"""
from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ANALYSIS_DIR = Path(__file__).resolve().parent
ROOT = ANALYSIS_DIR.parents[1]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


pairwise = _load("gen_v3_pairwise", ANALYSIS_DIR / "gen_v3_pairwise.py")
summary_mod = _load("gen_v3_summary", ANALYSIS_DIR / "gen_v3_summary.py")


# --------------------------------------------------------------------------- #
# 归档里真实存在的产物
# --------------------------------------------------------------------------- #
BASE_A = ROOT / "bench-results/full-enhanced-modeA.jsonl"
BASE_B = ROOT / "bench-results/full-enhanced-modeB.jsonl"
CAND_A = ROOT / "bench-results/gen-v3/gen-v3/full-enhanced-modeA.jsonl"
CAND_B = ROOT / "bench-results/gen-v3/gen-v3/full-enhanced-modeB.jsonl"
BASE_M_A = ROOT / "bench-results/gen-v3-entry/baseline-modeA.metrics.v3.json"
BASE_M_B = ROOT / "bench-results/gen-v3-entry/baseline-modeB.metrics.v3.json"
CAND_M_A = ROOT / "bench-results/gen-v3/gen-v3/metrics-modeA.json"
CAND_M_B = ROOT / "bench-results/gen-v3/gen-v3/metrics-modeB.json"
INVALID_A = ROOT / "bench-results/gen-v3/invalid-old-binary/full-enhanced-modeA.jsonl"


def run_cli(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", str(ANALYSIS_DIR / "gen_v3_pairwise.py"), *args],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )


def make_row(**overrides) -> dict:
    row = {
        "qid": "q1",
        "run_id": "test-run",
        "prompt_version": "gen-v3",
        "answer": "①证据核对：\n用 1：x\n\n②结论与依据：\n结论：y[ref]\n\n③credit_notes: 用 1",
        "finish_reason": "stop",
        "citations": [{"source_ref": "a/x.md#s~0", "domain": "a", "resolve": "resolved"}],
        "evidence_refs": ["a/x.md#s~0"],
        "judge": {"correct": 1, "facts_covered": 2, "facts_total": 2},
        "tokens": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        "latency_ms": 1000,
        "judging": "machine",
    }
    row.update(overrides)
    return row


def make_metrics_row(**overrides) -> dict:
    """带机判引用记账（ref_hit/ref_subset/ref_strict）的结果行（R1 用）。"""
    metrics = {
        "ref_applicable": True,
        "ref_hit": True,
        "ref_subset": True,
        "ref_strict": True,
    }
    metrics.update(overrides.pop("metrics", {}))
    return make_row(metrics=metrics, **overrides)


def paired_stub(**overrides) -> dict:
    """最小可用的 paired 结构（护栏构造用）。"""
    stub = {
        "valid_pairs": 100,
        "judge_wins": 10,
        "judge_losses": 1,
        "judge_ties": 89,
        "judge_net": 9,
        "facts_wins": 10,
        "facts_losses": 1,
        "facts_ties": 89,
        "facts_net": 9,
        "baseline": pairwise.aggregate([]),
        "candidate": pairwise.aggregate([]),
        "arm_level": {
            "baseline": pairwise.aggregate([]),
            "candidate": pairwise.aggregate([]),
        },
        "b5_paired_diff": {
            "pairs": 100,
            "candidate_only_b5": 1,
            "baseline_only_b5": 1,
            "both_b5": 10,
            "neither_b5": 88,
            "net_diff_rows": 0,
            "net_diff_rate_on_pairs": 0.0,
        },
        "ipu_breakdown": {
            "baseline": {"violations": 0, "violations_empty_answer": 0, "true_nonempty_unused": 0},
            "candidate": {"violations": 0, "violations_empty_answer": 0, "true_nonempty_unused": 0},
        },
        "citation_accuracy_paired": {
            "baseline": {"applicable_rows": 10, "ref_strict": 9, "ref_strict_rate": 0.9},
            "candidate": {"applicable_rows": 10, "ref_strict": 9, "ref_strict_rate": 0.9},
        },
        "exclusions": {"excluded_row_counts": {"baseline": {}, "candidate": {}}},
    }
    stub.update(overrides)
    return stub


# --------------------------------------------------------------------------- #
# 1. 单元测试
# --------------------------------------------------------------------------- #
class PromptVersionCheckTests(unittest.TestCase):
    """F7"""

    def test_candidate_missing_version_is_rejected(self):
        rows = [make_row(prompt_version=""), make_row(qid="q2")]
        with self.assertRaises(pairwise.AnalysisError) as ctx:
            pairwise.check_prompt_versions(rows, "candidate", {"gen-v3"}, allow_legacy=False)
        self.assertIn("缺少 prompt_version", str(ctx.exception))

    def test_candidate_wrong_version_is_rejected(self):
        rows = [make_row(prompt_version="gen-v2")]
        with self.assertRaises(pairwise.AnalysisError) as ctx:
            pairwise.check_prompt_versions(rows, "candidate", {"gen-v3"}, allow_legacy=False)
        self.assertIn("不被允许", str(ctx.exception))

    def test_candidate_ok(self):
        rows = [make_row(), make_row(qid="q2")]
        out = pairwise.check_prompt_versions(rows, "candidate", {"gen-v3"}, allow_legacy=False)
        self.assertEqual(out["rows_legacy"], 0)
        self.assertIsNone(out["disclosure"])

    def test_baseline_legacy_is_accepted_and_disclosed(self):
        rows = [make_row(prompt_version=""), make_row(qid="q2", prompt_version="gen-v2")]
        out = pairwise.check_prompt_versions(rows, "baseline", {"gen-v2"}, allow_legacy=True)
        self.assertEqual(out["rows_legacy"], 1)
        self.assertIsNotNone(out["disclosure"])
        self.assertIn("1/2", out["disclosure"])

    def test_baseline_wrong_version_is_rejected(self):
        rows = [make_row(prompt_version="gen-v3")]
        with self.assertRaises(pairwise.AnalysisError):
            pairwise.check_prompt_versions(rows, "baseline", {"gen-v2"}, allow_legacy=True)


class InvalidRunTests(unittest.TestCase):
    """F9"""

    def test_invalid_old_binary_path_is_rejected(self):
        doc = {"run_meta": {}}
        with self.assertRaises(pairwise.AnalysisError) as ctx:
            pairwise.check_not_invalid_run("candidate", INVALID_A, doc)
        self.assertIn("作废", str(ctx.exception))

    def test_valid_path_is_accepted(self):
        doc = {"run_meta": {"source_path": "bench-results/gen-v3/gen-v3/full-enhanced-modeA.jsonl"}}
        pairwise.check_not_invalid_run("candidate", CAND_A, doc)


class MetricsMatchTests(unittest.TestCase):
    """F4/F9：报告必须指向本次实际运行的结果。"""

    def test_run_id_mismatch_is_rejected(self):
        doc = {"run_meta": {"run_id": "other", "source_path": "bench-results/full-enhanced-modeA.jsonl"}}
        with self.assertRaises(pairwise.AnalysisError) as ctx:
            pairwise.check_results_match_metrics("baseline", BASE_A, [make_row(run_id="real")], doc)
        self.assertIn("run_id", str(ctx.exception))

    def test_source_path_mismatch_is_rejected(self):
        doc = {"run_meta": {"run_id": "test-run", "source_path": "bench-results/gen-v3/gen-v3/full-enhanced-modeA.jsonl"}}
        with self.assertRaises(pairwise.AnalysisError) as ctx:
            pairwise.check_results_match_metrics("baseline", BASE_A, [make_row()], doc)
        self.assertIn("不是同一份", str(ctx.exception))


class GateMetricsLoadTests(unittest.TestCase):
    """F4：只接受官方 export-gate-metrics v3。"""

    def test_non_v3_schema_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.json"
            path.write_text(json.dumps({"schema_version": "qaq-gate-metrics-v2"}), encoding="utf-8")
            with self.assertRaises(pairwise.AnalysisError):
                pairwise.load_gate_metrics(path)

    def test_missing_metric_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.json"
            doc = {"schema_version": "qaq-gate-metrics-v3", "class_report": {}}
            for key in pairwise.GATE_METRIC_KEYS:
                doc[key] = {"num": 0, "den": 0}
            doc.pop("machine_ok")
            path.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaises(pairwise.AnalysisError):
                pairwise.load_gate_metrics(path)


class RowStateTests(unittest.TestCase):
    """F2/F3"""

    def test_missing_judge_is_not_usable(self):
        row = make_row()
        row.pop("judge")
        state = pairwise.row_state(row)
        self.assertFalse(state["judge_present"])
        self.assertFalse(pairwise.usable_judge(state))

    def test_judge_without_verdict_is_not_usable(self):
        state = pairwise.row_state(make_row(judge={"facts_total": 1}))
        self.assertTrue(state["judge_present"])
        self.assertFalse(pairwise.usable_judge(state))

    def test_empty_answer_and_truncated_flags(self):
        state = pairwise.row_state(make_row(answer="   ", finish_reason="length"))
        self.assertTrue(state["answer_empty"])
        self.assertTrue(state["truncated"])

    def test_total_tokens_falls_back_to_prompt_plus_completion(self):
        state = pairwise.row_state(make_row(tokens={"prompt_tokens": 10, "completion_tokens": 5}))
        self.assertEqual(state["total_tokens"], 15)


class AggregateTests(unittest.TestCase):
    """F1/F2：token 用 total；在场未用排除空答案/截断行。"""

    def _metrics(self, **overrides):
        base = {
            "gt": True,
            "cited_gt": False,
            "b5": False,
            "in_place_unused": True,
            "judge_correct": True,
            "facts_covered": 1,
            "facts_total": 1,
            "answer_empty": False,
            "truncated": False,
            "citations": 1,
            "resolvable_citations": 1,
            "prompt_tokens": 10,
            "completion_tokens": 10,
            "total_tokens": 20,
            "latency_ms": 100,
            "judging": "machine",
        }
        base.update(overrides)
        return base

    def test_in_place_unused_excludes_empty_and_truncated(self):
        rows = [
            self._metrics(),
            self._metrics(answer_empty=True),
            self._metrics(truncated=True),
        ]
        agg = pairwise.aggregate(rows)
        # 空答案与截断行都不进在场未用的分子/分母
        self.assertEqual(agg["in_place_unused"], 1)
        self.assertEqual(agg["in_place_unused_denominator_rows"], 1)
        self.assertEqual(agg["excluded_empty_answer_rows"], 1)
        self.assertEqual(agg["excluded_truncated_rows"], 1)

    def test_token_median_uses_total_tokens(self):
        rows = [self._metrics(prompt_tokens=1000, completion_tokens=1, total_tokens=1001)]
        agg = pairwise.aggregate(rows)
        self.assertEqual(agg["total_tokens_median"], 1001)
        self.assertEqual(agg["completion_tokens_median"], 1)


class FormatComplianceTests(unittest.TestCase):
    """F13"""

    def test_three_part_rate(self):
        rows = [
            make_row(qid="q1"),
            make_row(qid="q2", answer="①证据核对：\n\n②结论与依据：\n"),
            make_row(qid="q3", answer="没有段标记"),
            make_row(qid="q4", answer=""),
        ]
        out = pairwise.format_compliance(rows)
        self.assertEqual(out["rows_with_answer"], 3)
        self.assertEqual(out["rows_with_all_three_markers"], 1)
        self.assertAlmostEqual(out["three_part_compliance_rate"], 1 / 3)
        self.assertEqual(out["rows_with_first_two_markers"], 2)


class ValidityTests(unittest.TestCase):
    """F8：网关事故率 > 5% → 运行无效。"""

    def _coverage(self, gw_rows: int, label: int = 205):
        return {
            "baseline": {
                "gateway_error_rows": gw_rows,
                "gateway_error_rate": gw_rows / label,
                "empty_answer_rows": 0,
                "label_questions": label,
            },
            "candidate": {
                "gateway_error_rows": 0,
                "gateway_error_rate": 0.0,
                "empty_answer_rows": 0,
                "label_questions": label,
            },
        }

    def test_over_5pct_invalidates_run(self):
        cov = self._coverage(11)  # 11/205 = 5.4%
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        self.assertFalse(block["run_valid"])
        self.assertIn("baseline_gateway_error_rate_gt_5pct", block["validity_reasons"])

    def test_under_5pct_keeps_run_valid(self):
        cov = self._coverage(5)  # 5/205 = 2.4%
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        self.assertTrue(block["run_valid"])

    def test_valid_pairs_below_150_invalidates_run(self):
        cov = self._coverage(0)
        block = pairwise.validity_block({"valid_pairs": 149}, cov)
        self.assertFalse(block["run_valid"])
        self.assertIn("valid_pairs_lt_150", block["validity_reasons"])

    def test_wide_definition_is_crosschecked(self):
        cov = self._coverage(0)
        cov["candidate"]["empty_answer_rows"] = 19
        cov["candidate"]["label_questions"] = 205
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        wide = block["wide_definition_crosscheck"]
        self.assertIn("candidate_no_answer_rate_gt_5pct", wide["exceeded_arms"])


class PairingTests(unittest.TestCase):
    """F3/F8：不可判行不参与配对，但必须被披露。"""

    def test_empty_answer_rows_are_excluded_and_counted(self):
        questions = {"q1": {"id": "q1", "expect_refs": [], "project_domain": "a"}}
        baseline = [make_row(qid="q1"), make_row(qid="q2", answer="")]
        candidate = [make_row(qid="q1"), make_row(qid="q2", answer="", prompt_version="gen-v3")]
        pairs, excl = pairwise.pair_rows(baseline, candidate, questions, {})
        self.assertEqual(len(pairs), 1)
        self.assertEqual(excl["excluded_row_counts"]["candidate"]["empty_answer"], 1)
        self.assertEqual(excl["excluded_row_counts"]["baseline"]["empty_answer"], 1)

    def test_truncated_but_judged_rows_are_kept(self):
        questions = {"q1": {"id": "q1", "expect_refs": [], "project_domain": "a"}}
        baseline = [make_row(qid="q1")]
        candidate = [make_row(qid="q1", finish_reason="length")]
        pairs, excl = pairwise.pair_rows(baseline, candidate, questions, {})
        self.assertEqual(len(pairs), 1)
        self.assertEqual(excl["excluded_row_totals"]["candidate"], 0)


SUMMARY_FIXTURE = {
    "schema": pairwise.REPORT_SCHEMA if hasattr(pairwise, "REPORT_SCHEMA") else "qaq-gen-v3-pairwise-report-v2",
    "mode": "modeA",
    "paired": {
        "valid_pairs": 186,
        "judge_wins": 1,
        "judge_losses": 13,
        "judge_ties": 172,
        "judge_net": -12,
        "facts_wins": 6,
        "facts_losses": 28,
        "facts_ties": 152,
        "facts_net": -22,
        "baseline": pairwise.aggregate([]),
        "candidate": pairwise.aggregate([]),
        "arm_level": {"baseline": pairwise.aggregate([]), "candidate": pairwise.aggregate([])},
        "exclusions": {"excluded_row_counts": {"baseline": {}, "candidate": {}}},
    },
    "decision": {
        "verdict": "fail",
        "reasons": ["judge_primary_not_met"],
        "run_valid": True,
        "primary": {
            "judge": {"met": False},
            "facts": {"met": False},
        },
        "guardrails": [{"name": "official_machine_ok", "status": "fail", "detail": "x"}],
        "not_measured": [
            {
                "name": "answer_support_not_down",
                "status": "not_measured",
                "required": True,
                "blocking_for_pass": True,
                "detail": "y",
            }
        ],
        "validity": {
            "arms": {},
            "wide_definition_crosscheck": {"exceeded_arms": [], "consequence": "z"},
        },
    },
    "coverage": {
        arm: {
            "rows_read": 205,
            "missing_rows": 0,
            "result_error_rows": 0,
            "judge_error_rows": 0,
            "judge_missing_rows": 0,
            "empty_answer_rows": 0,
            "truncated_rows_length_finish": 0,
            "gateway_error_rate": 0.0,
            "empty_answer_rate": 0.0,
        }
        for arm in ("baseline", "candidate")
    },
    "official_gate_metrics": {
        arm: {key: {"num": 0, "den": 0} for key in pairwise.GATE_METRIC_KEYS}
        for arm in ("baseline", "candidate")
    },
    "format_compliance": {
        arm: {
            "rows_with_answer": 205,
            "three_part_compliance_rate": 0.8,
            "first_two_markers_rate": 0.9,
        }
        for arm in ("baseline", "candidate")
    },
    "additional_findings": [],
    "inputs": {},
    "provenance": {
        arm: {
            "results_path": "x",
            "metrics_run_id": "y",
            "results_run_ids": ["y"],
            "prompt_version": "gen-v3",
            "prompt_version_rows": {},
            "config": {},
        }
        for arm in ("baseline", "candidate")
    },
}


class SummaryTests(unittest.TestCase):
    def test_overall_verdict_is_fail_when_a_mode_fails(self):
        doc = copy.deepcopy(SUMMARY_FIXTURE)
        summary = summary_mod.build_summary({"modeA": doc, "modeB": copy.deepcopy(doc)})
        self.assertEqual(summary["decision"]["verdict"], "fail")
        self.assertIn("modeA:judge_primary_not_met", summary["decision"]["reasons"])
        self.assertIn("modeB:judge_primary_not_met", summary["decision"]["reasons"])


# --------------------------------------------------------------------------- #
# 1b. 复审 R1–R8 的单元测试
# --------------------------------------------------------------------------- #
def official_doc(**overrides) -> dict:
    """最小官方 metrics 文档（护栏构造用）。"""
    doc = {
        "schema_version": "qaq-gate-metrics-v3",
        "run_meta": {},
        "class_report": {
            "classes": [
                {
                    "class": cls,
                    "precision": 1.0,
                    "recall": 1.0,
                    "support": 10,
                }
                for cls in pairwise.GATE_CLASS_KEYS
            ]
        },
        "current_recall": {"num": 0, "den": 0},
    }
    for key in pairwise.GATE_METRIC_KEYS:
        doc[key] = {"num": 0, "den": 10}
    doc.update(overrides)
    return doc


class CitationAccuracyGuardTests(unittest.TestCase):
    """R1：引用准确率护栏（逐行 ref_hit/ref_subset/ref_strict，全量 + 配对）。"""

    def _paired(self, base_strict, cand_strict, base_full=None, cand_full=None):
        def acc(hit, strict, rows=10):
            return {
                "applicable_rows": rows,
                "ref_hit": hit,
                "ref_hit_rate": hit / rows,
                "ref_subset": hit,
                "ref_subset_rate": hit / rows,
                "ref_strict": strict,
                "ref_strict_rate": strict / rows,
            }

        base_full = base_full if base_full is not None else acc(base_strict, base_strict)
        cand_full = cand_full if cand_full is not None else acc(cand_strict, cand_strict)
        return paired_stub(
            arm_level={
                "baseline": {"citation_accuracy": base_full},
                "candidate": {"citation_accuracy": cand_full},
            },
            citation_accuracy_paired={
                "baseline": acc(base_strict, base_strict),
                "candidate": acc(cand_strict, cand_strict),
            },
        )

    def test_guardrail_exists(self):
        guard = pairwise.citation_accuracy_guardrail(self._paired(9, 9))
        self.assertEqual(guard["name"], "citation_accuracy_ref_strict_not_down")
        self.assertEqual(guard["status"], "pass")

    def test_candidate_drop_fails(self):
        guard = pairwise.citation_accuracy_guardrail(self._paired(9, 7))
        self.assertEqual(guard["status"], "fail")

    def test_candidate_rise_passes(self):
        guard = pairwise.citation_accuracy_guardrail(self._paired(7, 9))
        self.assertEqual(guard["status"], "pass")

    def test_paired_scope_drop_also_fails(self):
        paired = self._paired(9, 9)
        paired["citation_accuracy_paired"]["candidate"]["ref_strict_rate"] = 0.5
        guard = pairwise.citation_accuracy_guardrail(paired)
        self.assertEqual(guard["status"], "fail")
        self.assertTrue(guard["paired_scope"]["dropped"])

    def test_full_and_paired_scopes_are_both_reported(self):
        guard = pairwise.citation_accuracy_guardrail(self._paired(9, 7))
        self.assertIn("full_scope", guard)
        self.assertIn("paired_scope", guard)
        self.assertIn("ref_hit", guard["full_scope"]["baseline"])
        self.assertIn("ref_subset", guard["full_scope"]["baseline"])
        self.assertIn("ref_strict", guard["full_scope"]["candidate"])

    def test_row_state_reads_per_row_ref_metrics(self):
        state = pairwise.row_state(make_metrics_row())
        self.assertTrue(state["ref_applicable"])
        self.assertTrue(state["ref_hit"])
        self.assertTrue(state["ref_subset"])
        self.assertTrue(state["ref_strict"])

    def test_row_state_handles_missing_metrics(self):
        state = pairwise.row_state(make_row())
        self.assertFalse(state["ref_applicable"])
        self.assertFalse(state["ref_hit"])

    def test_resolvable_rate_is_only_supplementary(self):
        guard = pairwise.citation_accuracy_guardrail(self._paired(9, 9))
        self.assertNotEqual(guard["name"], "citation_resolvable_rate_not_down")
        # 可回查率护栏本身必须被标成 supplementary，且写明不能替代准确率护栏
        guards = pairwise.build_guardrails(
            self._paired(9, 9), official_doc(), official_doc()
        )
        resolvable = next(g for g in guards if g["name"] == "citation_resolvable_rate_not_down")
        self.assertEqual(resolvable.get("role"), "supplementary")
        self.assertIn("不能替代", resolvable["note"])

    def test_citation_accuracy_aggregate_uses_applicable_rows_only(self):
        rows = [
            {"ref_applicable": True, "ref_hit": True, "ref_subset": False, "ref_strict": True},
            {"ref_applicable": True, "ref_hit": False, "ref_subset": False, "ref_strict": False},
            {"ref_applicable": False, "ref_hit": False, "ref_subset": False, "ref_strict": False},
        ]
        acc = pairwise.citation_accuracy(rows)
        self.assertEqual(acc["applicable_rows"], 2)
        self.assertEqual(acc["ref_hit"], 1)
        self.assertEqual(acc["ref_strict"], 1)
        self.assertAlmostEqual(acc["ref_strict_rate"], 0.5)


class B5PairedDiffTests(unittest.TestCase):
    """R2：B5 主判据 = 配对逐题差分。"""

    def _pair(self, qid, b5_base, b5_cand):
        return (qid, {"b5": b5_base}, {"b5": b5_cand})

    def test_diff_counts_candidate_only_and_baseline_only(self):
        pairs = [
            self._pair("q1", False, True),
            self._pair("q2", True, False),
            self._pair("q3", True, True),
            self._pair("q4", False, False),
        ]
        diff = pairwise.b5_paired_diff(pairs)
        self.assertEqual(diff["candidate_only_b5"], 1)
        self.assertEqual(diff["baseline_only_b5"], 1)
        self.assertEqual(diff["both_b5"], 1)
        self.assertEqual(diff["neither_b5"], 1)
        self.assertEqual(diff["net_diff_rows"], 0)

    def test_net_diff_is_candidate_minus_baseline(self):
        pairs = [self._pair(f"q{i}", False, True) for i in range(3)]
        diff = pairwise.b5_paired_diff(pairs)
        self.assertEqual(diff["net_diff_rows"], 3)
        self.assertAlmostEqual(diff["net_diff_rate_on_pairs"], 1.0)

    def test_guardrail_uses_paired_diff_criterion(self):
        paired = paired_stub()
        paired["b5_paired_diff"] = {
            "pairs": 100,
            "candidate_only_b5": 12,
            "baseline_only_b5": 1,
            "both_b5": 10,
            "neither_b5": 77,
            "net_diff_rows": 11,
            "net_diff_rate_on_pairs": 0.11,
        }
        guards = pairwise.build_guardrails(paired, official_doc(), official_doc())
        guard = next(g for g in guards if g["name"] == "b5_rate_not_up")
        self.assertEqual(guard["criterion"], "paired_per_question_diff")
        self.assertEqual(guard["status"], "fail")
        self.assertIn("candidate-only", guard["detail"])
        self.assertIn("baseline-only", guard["detail"])

    def test_guardrail_passes_when_paired_diff_within_tolerance(self):
        paired = paired_stub()
        paired["b5_paired_diff"] = {
            "pairs": 100,
            "candidate_only_b5": 2,
            "baseline_only_b5": 1,
            "both_b5": 10,
            "neither_b5": 87,
            "net_diff_rows": 1,
            "net_diff_rate_on_pairs": 0.01,
        }
        guards = pairwise.build_guardrails(paired, official_doc(), official_doc())
        guard = next(g for g in guards if g["name"] == "b5_rate_not_up")
        self.assertEqual(guard["status"], "pass")

    def test_arm_level_rates_are_marked_diluted_and_not_judged(self):
        stats = pairwise.arm_full_stats(
            [make_row()],
            {"q1": {"id": "q1", "expect_refs": []}},
            {},
        )
        self.assertEqual(stats["role"], "disclosure_only")
        self.assertIn("稀释", stats["note"])
        self.assertIn("空答案", stats["dilution"]["note"])


class OfficialIpuCrossAnnotationTests(unittest.TestCase):
    """R3：官方 in_place_unused 判破时的成分交叉标注。"""

    def _questions(self):
        return {"q1": {"id": "q1", "expect_refs": ["a/x.md#s~0"]}}

    def test_breakdown_separates_empty_truncated_and_true_unused(self):
        rows = [
            make_row(qid="q1", answer="", finish_reason="length", citations=[]),
            make_row(qid="q2", answer="", finish_reason="length", citations=[]),
            make_row(qid="q3", answer="有答案但没引用", citations=[]),
            make_row(qid="q4", answer="有答案且引用了", citations=[{"source_ref": "a/x.md#s~0"}]),
        ]
        questions = {
            "q1": {"id": "q1", "expect_refs": ["a/x.md#s~0"]},
            "q2": {"id": "q2", "expect_refs": ["a/x.md#s~0"]},
            "q3": {"id": "q3", "expect_refs": ["a/x.md#s~0"]},
            "q4": {"id": "q4", "expect_refs": ["a/x.md#s~0"]},
        }
        out = pairwise.ipu_breakdown(rows, questions, {})
        self.assertEqual(out["violations"], 3)
        self.assertEqual(out["violations_empty_answer"], 2)
        self.assertEqual(out["violations_truncated"], 2)
        self.assertEqual(out["violations_empty_and_truncated"], 2)
        self.assertEqual(out["true_nonempty_unused"], 1)

    def test_official_guardrail_carries_cross_annotation(self):
        breakdown = {
            "baseline": {"violations": 0, "violations_empty_answer": 0, "true_nonempty_unused": 0},
            "candidate": {
                "violations": 17,
                "violations_empty_answer": 16,
                "violations_truncated": 16,
                "violations_empty_and_truncated": 16,
                "true_nonempty_unused": 1,
            },
        }
        base = official_doc(in_place_unused={"num": 0, "den": 164})
        cand = official_doc(in_place_unused={"num": 17, "den": 164})
        guards = pairwise.official_rate_guardrails(base, cand, breakdown)
        guard = next(g for g in guards if g["name"] == "official_in_place_unused")
        self.assertEqual(guard["status"], "fail")
        self.assertIn("cross_annotation", guard)
        self.assertEqual(guard["cross_annotation"]["official_numerator"], 17)
        self.assertEqual(guard["cross_annotation"]["candidate"]["true_nonempty_unused"], 1)
        self.assertTrue(guard["cross_annotation"]["reconciles_with_official"])
        # 判破时 detail 必须交叉标注构成
        self.assertIn("真实非空未用", guard["detail"])

    def test_cross_annotation_present_even_when_passing(self):
        base = official_doc(in_place_unused={"num": 0, "den": 164})
        cand = official_doc(in_place_unused={"num": 0, "den": 164})
        guards = pairwise.official_rate_guardrails(base, cand, {})
        guard = next(g for g in guards if g["name"] == "official_in_place_unused")
        self.assertEqual(guard["status"], "pass")
        self.assertIn("cross_annotation", guard)


class OfficialReconciliationTests(unittest.TestCase):
    """R4：脚本侧 family/GT/在场未用与官方口径对齐 + 对账。"""

    def test_ref_matched_is_anchor_level(self):
        self.assertTrue(pairwise.ref_matched("a/x.md#s~0", "a/x.md#s~0"))
        self.assertFalse(pairwise.ref_matched("a/x.md#s~0", "a/x.md#other~0"))
        self.assertTrue(pairwise.ref_matched("a/x.md", "a/x.md#anything~9"))
        self.assertFalse(pairwise.ref_matched("a/x.md#s~0", "b/x.md#s~0"))

    def test_same_doc_different_anchor_is_not_a_family_hit(self):
        # 家族映射只收录参与 alias/duplicate 关系的 path；未收录的 path 不构成家族命中
        family = {"other/doc.md": "other/doc.md"}
        self.assertFalse(pairwise.ref_matched_with_family("a/x.md#s~0", "a/x.md#t~1", family))
        self.assertTrue(
            pairwise.ref_matched_with_family("a/x.md#s~0", "a/x.md#s~0", family)
        )

    def test_family_map_only_contains_involved_paths(self):
        family = pairwise.load_family(ROOT / "bench.db")
        self.assertGreater(len(family), 0)
        # proj-beacon/* 没有参与任何 alias/duplicate 关系 → 不应出现在映射里
        self.assertNotIn("proj-beacon/beacon-plan.md", family)
        self.assertNotIn("proj-beacon/INDEX.md", family)

    def test_family_members_share_a_root(self):
        family = pairwise.load_family(ROOT / "bench.db")
        roots = {p: family[p] for p in list(family)[:50]}
        for path, root in roots.items():
            self.assertIn(path, family)
            self.assertTrue(root in family)

    def test_reconciliation_block_shape(self):
        paired = paired_stub()
        paired["arm_level"] = {
            "baseline": {"gt": 135, "citation_accuracy": {}},
            "candidate": {"gt": 136, "citation_accuracy": {}},
        }
        paired["ipu_breakdown"] = {
            "baseline": {"violations": 0, "denominator_rows": 164},
            "candidate": {"violations": 17, "denominator_rows": 164},
        }
        base = official_doc(gt={"num": 135, "den": 164}, in_place_unused={"num": 0, "den": 164})
        cand = official_doc(gt={"num": 136, "den": 164}, in_place_unused={"num": 17, "den": 164})
        out = pairwise.reconcile_with_official(paired, base, cand, {})
        self.assertTrue(out["all_metrics_reconcile"])
        self.assertTrue(out["arms"]["baseline"]["gt"]["matches"])
        self.assertTrue(out["arms"]["candidate"]["in_place_unused"]["matches"])
        self.assertIsNone(out["b5"]["official_counterpart"])
        self.assertIn("没有 B5 指标", out["b5"]["note"])

    def test_reconciliation_flags_mismatch(self):
        paired = paired_stub()
        paired["arm_level"] = {
            "baseline": {"gt": 999, "citation_accuracy": {}},
            "candidate": {"gt": 136, "citation_accuracy": {}},
        }
        paired["ipu_breakdown"] = {
            "baseline": {"violations": 0, "denominator_rows": 164},
            "candidate": {"violations": 17, "denominator_rows": 164},
        }
        base = official_doc(gt={"num": 135, "den": 164}, in_place_unused={"num": 0, "den": 164})
        cand = official_doc(gt={"num": 136, "den": 164}, in_place_unused={"num": 17, "den": 164})
        out = pairwise.reconcile_with_official(paired, base, cand, {})
        self.assertFalse(out["all_metrics_reconcile"])


class PostHocLabelTests(unittest.TestCase):
    """R5：配对剔除与网关事故窄口径必须标为 post-hoc，宽口径要给有效性结论。"""

    def test_exclusion_rule_is_marked_post_hoc(self):
        questions = {"q1": {"id": "q1", "expect_refs": [], "project_domain": "a"}}
        baseline = [make_row(qid="q1")]
        candidate = [make_row(qid="q1", answer="")]
        _, excl = pairwise.pair_rows(baseline, candidate, questions, {})
        self.assertEqual(excl["rule_status"], "post_hoc_exploratory")
        self.assertIn("post-hoc", excl["rule"])
        self.assertNotIn("（预先登记）", excl["rule"])
        self.assertIn("post-hoc", excl["preregistered_status"])
        self.assertIn("探索性", excl["preregistered_status"])

    def test_validity_definition_is_marked_post_hoc(self):
        cov = {
            "baseline": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 0, "label_questions": 205},
            "candidate": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 19, "label_questions": 205},
        }
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        self.assertEqual(block["definition_status"], "post_hoc_exploratory")
        self.assertIn("post-hoc", block["canonical_definition"])
        self.assertIn("不称预注册", block["post_hoc_note"])
        self.assertIn("preregistered_rule", block)

    def test_wide_definition_gives_validity_conclusion(self):
        cov = {
            "baseline": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 0, "label_questions": 205},
            "candidate": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 19, "label_questions": 205},
        }
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        wide = block["wide_definition_crosscheck"]
        self.assertFalse(wide["run_valid_under_wide_definition"])
        self.assertEqual(wide["verdict_under_wide_definition"], "invalid")
        self.assertIn("无效", wide["validity_conclusion"])
        self.assertIn("重跑不判", wide["validity_conclusion"])

    def test_wide_definition_does_not_claim_both_scopes_agree(self):
        cov = {
            "baseline": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 0, "label_questions": 205},
            "candidate": {"gateway_error_rows": 0, "gateway_error_rate": 0.0, "empty_answer_rows": 19, "label_questions": 205},
        }
        block = pairwise.validity_block({"valid_pairs": 200}, cov)
        wide = block["wide_definition_crosscheck"]
        self.assertNotIn("效应方向（判负）在两种口径下一致", wide["consequence"])


class VoidArtifactTests(unittest.TestCase):
    """R6：作废运行的 analysis-modeA.json 必须有显式作废说明且路径不陈旧。"""

    def setUp(self):
        self.path = ROOT / "bench-results/gen-v3/invalid-old-binary/analysis-modeA.json"
        self.doc = json.loads(self.path.read_text(encoding="utf-8"))

    def test_void_block_present(self):
        void = self.doc.get("_void")
        self.assertIsNotNone(void)
        self.assertTrue(void["void"])
        self.assertTrue(void["do_not_use_as_evidence"])
        self.assertEqual(void["status"], "VOID")

    def test_candidate_path_is_not_the_r2_run(self):
        self.assertNotIn(
            "gen-v3\\gen-v3\\full-enhanced-modeA.jsonl",
            self.doc["candidate_path"],
        )
        self.assertIn("invalid-old-binary", self.doc["candidate_path"])

    def test_void_block_records_the_old_and_new_path(self):
        issue = self.doc["_void"]["stale_path_issue"]
        self.assertIn("gen-v3\\gen-v3\\full-enhanced-modeA.jsonl", issue["old_value"])
        self.assertIn("invalid-old-binary", issue["new_value"])
        self.assertIn("superseded_by", self.doc["_void"])

    def test_readme_documents_the_void(self):
        readme = (ROOT / "bench-results/gen-v3/invalid-old-binary/README.md").read_text(encoding="utf-8")
        self.assertIn("作废说明", readme)
        self.assertIn("candidate_path", readme)


class LedgerComplianceTests(unittest.TestCase):
    """R7：格式合规率必须检查 ledger 行数 == 证据包条数。"""

    def test_ledger_section_parsing(self):
        section, indices = pairwise.ledger_section("①证据核对：\n用 1：a\n不用 2：b\n\n②结论")
        self.assertIsNotNone(section)
        self.assertEqual(indices, [1, 2])

    def test_ledger_section_absent(self):
        section, indices = pairwise.ledger_section("没有段标记")
        self.assertIsNone(section)
        self.assertEqual(indices, [])

    def test_ledger_entries_on_the_header_line_are_counted(self):
        section, indices = pairwise.ledger_section("①证据核对：用 1：a\n用 2：b\n②结论")
        self.assertEqual(indices, [1, 2])

    def test_count_match_is_detected(self):
        rows = [
            make_row(
                qid="q1",
                answer="①证据核对：\n用 1：a\n不用 2：b\n\n②结论与依据：\nx\n\n③credit_notes: y",
                evidence_refs=["a/x.md#s~0", "a/y.md#t~0"],
            ),
        ]
        out = pairwise.format_compliance(rows)
        self.assertEqual(out["rows_with_ledger_section"], 1)
        self.assertEqual(out["ledger_entry_count_matches_evidence_rows"], 1)
        self.assertEqual(out["ledger_index_coverage_complete"], 1)

    def test_count_mismatch_is_detected(self):
        rows = [
            make_row(
                qid="q1",
                answer="①证据核对：\n用 1：a\n\n②结论与依据：\nx\n\n③credit_notes: y",
                evidence_refs=["a/x.md#s~0", "a/y.md#t~0", "a/z.md#u~0"],
            ),
        ]
        out = pairwise.format_compliance(rows)
        self.assertEqual(out["ledger_entry_count_matches_evidence_rows"], 0)
        self.assertEqual(out["rows_with_ledger_section"], 1)
        self.assertTrue(out["ledger_mismatch_samples"])

    def test_rows_with_answer_but_no_ledger_section_are_counted(self):
        rows = [make_row(qid="q1", answer="没有段标记"), make_row(qid="q2", answer="")]
        out = pairwise.format_compliance(rows)
        self.assertEqual(out["rows_with_answer"], 1)
        self.assertEqual(out["rows_with_ledger_section"], 0)
        self.assertEqual(out["rows_with_answer_but_no_ledger_section"], 1)

    def test_marker_only_compliance_is_not_enough(self):
        """只有 ①②③ 字符、没有 ledger 行数检查 → 视为未做 R7 检查。"""
        rows = [
            make_row(
                qid="q1",
                answer="①证据核对：\n不用 1：a\n\n②结论与依据：\nx\n\n③credit_notes: y",
                evidence_refs=["a/x.md#s~0", "a/y.md#t~0"],
            ),
        ]
        out = pairwise.format_compliance(rows)
        # 三段字符齐全 ≠ 合规：ledger 行数（1）≠ 证据包条数（2）
        self.assertEqual(out["rows_with_all_three_markers"], 1)
        self.assertEqual(out["ledger_entry_count_matches_evidence_rows"], 0)


class NotMeasuredBlocksPassTests(unittest.TestCase):
    """R8：必测护栏未测时禁止 verdict=pass。"""

    def _decision(self, not_measured):
        paired = {
            "judge_wins": 100,
            "judge_losses": 1,
            "judge_ties": 0,
            "judge_net": 99,
            "facts_wins": 100,
            "facts_losses": 1,
            "facts_ties": 0,
            "facts_net": 99,
        }
        guards = [pairwise.guardrail("g1", "pass", "ok")]
        validity = {"validity_reasons": []}
        return pairwise.decision(paired, guards, not_measured, validity)

    def test_required_unmeasured_blocks_pass(self):
        out = self._decision(
            [
                {
                    "name": "answer_support_not_down",
                    "status": "not_measured",
                    "required": True,
                    "blocking_for_pass": True,
                    "detail": "未测",
                }
            ]
        )
        self.assertNotEqual(out["verdict"], "pass")
        self.assertEqual(out["verdict"], "inconclusive")
        self.assertTrue(out["pass_blocked_by_unmeasured_guards"])

    def test_failure_still_wins_over_inconclusive(self):
        paired = {
            "judge_wins": 1,
            "judge_losses": 10,
            "judge_ties": 0,
            "judge_net": -9,
            "facts_wins": 1,
            "facts_losses": 10,
            "facts_ties": 0,
            "facts_net": -9,
        }
        guards = [pairwise.guardrail("g1", "pass", "ok")]
        out = pairwise.decision(
            paired,
            guards,
            [
                {
                    "name": "answer_support_not_down",
                    "status": "not_measured",
                    "required": True,
                    "blocking_for_pass": True,
                    "detail": "未测",
                }
            ],
            {"validity_reasons": []},
        )
        self.assertEqual(out["verdict"], "fail")
        self.assertIn("required_guard_not_measured:answer_support_not_down", out["reasons"])

    def test_non_required_unmeasured_does_not_block(self):
        out = self._decision(
            [
                {
                    "name": "some_optional_metric",
                    "status": "not_measured",
                    "required": False,
                    "detail": "未测",
                }
            ]
        )
        self.assertEqual(out["verdict"], "pass")

    def test_not_measured_items_are_marked_required(self):
        items = pairwise.not_measured_items(official_doc(), official_doc())
        names = {i["name"] for i in items}
        self.assertIn("answer_support_not_down", names)
        self.assertIn("current_stale_not_down", names)
        for item in items:
            self.assertTrue(item["required"])
            self.assertTrue(item["blocking_for_pass"])

    def test_summary_never_passes_when_required_guard_unmeasured(self):
        doc = json.loads(json.dumps(SUMMARY_FIXTURE))
        doc["decision"]["verdict"] = "pass"
        doc["decision"]["reasons"] = []
        doc["decision"]["required_guards_not_measured"] = ["answer_support_not_down"]
        doc["decision"]["pass_blocked_by_unmeasured_guards"] = True
        summary = summary_mod.build_summary({"modeA": doc, "modeB": copy.deepcopy(doc)})
        self.assertNotEqual(summary["decision"]["verdict"], "pass")
        self.assertEqual(summary["decision"]["verdict"], "inconclusive")
        self.assertTrue(summary["decision"]["pass_blocked_by_unmeasured_guards"])

    def test_summary_inconclusive_mode_is_not_reported_as_fail(self):
        doc = json.loads(json.dumps(SUMMARY_FIXTURE))
        doc["decision"]["verdict"] = "inconclusive"
        doc["decision"]["reasons"] = ["required_guard_not_measured:answer_support_not_down"]
        doc["decision"]["required_guards_not_measured"] = ["answer_support_not_down"]
        summary = summary_mod.build_summary({"modeA": doc, "modeB": copy.deepcopy(doc)})
        self.assertEqual(summary["decision"]["verdict"], "inconclusive")
        self.assertIn("无法判定", summary["decision"]["conclusion"])


# --------------------------------------------------------------------------- #
# 2. 真实数据断言
# --------------------------------------------------------------------------- #
class RealDataTests(unittest.TestCase):
    """对已归档的真实产物跑一遍，锁住关键口径。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        cls.out_a = tmp / "analysis-modeA.json"
        cls.out_b = tmp / "analysis-modeB.json"
        cls.res_a = run_cli([
            "--mode", "modeA",
            "--baseline", str(BASE_A),
            "--candidate", str(CAND_A),
            "--baseline-metrics", str(BASE_M_A),
            "--candidate-metrics", str(CAND_M_A),
            "--out", str(cls.out_a),
        ])
        cls.res_b = run_cli([
            "--mode", "modeB",
            "--baseline", str(BASE_B),
            "--candidate", str(CAND_B),
            "--baseline-metrics", str(BASE_M_B),
            "--candidate-metrics", str(CAND_M_B),
            "--out", str(cls.out_b),
        ])
        cls.report_a = json.loads(cls.out_a.read_text(encoding="utf-8"))
        cls.report_b = json.loads(cls.out_b.read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_cli_succeeds(self):
        self.assertEqual(self.res_a.returncode, 0, self.res_a.stderr)
        self.assertEqual(self.res_b.returncode, 0, self.res_b.stderr)

    def test_verdict_is_fail_and_run_is_valid(self):
        for report in (self.report_a, self.report_b):
            self.assertEqual(report["decision"]["verdict"], "fail")
            self.assertTrue(report["decision"]["run_valid"])
            self.assertIn("judge_primary_not_met", report["decision"]["reasons"])
            self.assertIn("facts_primary_not_met", report["decision"]["reasons"])

    def test_gate_metrics_come_from_official_files(self):
        for report, base_m, cand_m in (
            (self.report_a, BASE_M_A, CAND_M_A),
            (self.report_b, BASE_M_B, CAND_M_B),
        ):
            base_doc = json.loads(base_m.read_text(encoding="utf-8"))
            cand_doc = json.loads(cand_m.read_text(encoding="utf-8"))
            for key in pairwise.GATE_METRIC_KEYS:
                self.assertEqual(report["official_gate_metrics"]["baseline"][key], base_doc[key])
                self.assertEqual(report["official_gate_metrics"]["candidate"][key], cand_doc[key])

    def test_token_guardrail_uses_total_tokens(self):
        report = self.report_a
        paired = report["paired"]
        for arm in ("baseline", "candidate"):
            stats = paired[arm]
            # total token 中位数 ≠ prompt 中位数（说明用的是 total 而不是 prompt）
            self.assertNotEqual(stats["total_tokens_median"], stats["prompt_tokens_median"])
            self.assertGreater(stats["total_tokens_median"], stats["prompt_tokens_median"])
        guard = next(g for g in report["decision"]["guardrails"] if g["name"] == "total_tokens_median_up_le_15pct")
        self.assertIn("total token 中位数", guard["detail"])
        # completion 中位数单列披露，不参与护栏判定
        self.assertIn("completion_tokens_median", guard)
        self.assertIn("completion_median", report["disclosure"]["tokens"]["candidate"])
        self.assertIn("total_median", report["disclosure"]["tokens"]["candidate"])
        # 候选臂 total token 增幅超过 15% → 该护栏必须破
        self.assertEqual(guard["status"], "fail")
        self.assertIn("total_tokens_median_up_le_15pct", report["decision"]["reasons"])

    def test_empty_and_truncated_rows_are_disclosed_with_baseline_comparison(self):
        cov_a = self.report_a["coverage"]
        self.assertEqual(cov_a["candidate"]["empty_answer_rows"], 19)
        self.assertEqual(cov_a["candidate"]["truncated_rows_length_finish"], 27)
        self.assertEqual(cov_a["baseline"]["empty_answer_rows"], 1)
        self.assertEqual(cov_a["baseline"]["truncated_rows_length_finish"], 2)
        self.assertEqual(cov_a["candidate"]["gateway_error_rows"], 0)
        self.assertEqual(cov_a["baseline"]["gateway_error_rows"], 0)

    def test_in_place_unused_excludes_empty_rows(self):
        # 官方口径（未排除空答案）= 17；在场未用护栏用排除后的口径，两者都必须在报告里。
        report = self.report_a
        official = report["official_gate_metrics"]["candidate"]["in_place_unused"]
        self.assertEqual(official, {"num": 17, "den": 164})
        guard = next(g for g in report["decision"]["guardrails"] if g["name"] == "in_place_unused_rate_not_up")
        self.assertIn("排除空答案/截断行", guard["detail"])

    def test_prompt_version_check(self):
        base_pv = self.report_a["provenance"]["baseline"]["prompt_version_rows"]
        cand_pv = self.report_a["provenance"]["candidate"]["prompt_version_rows"]
        self.assertEqual(base_pv["rows_legacy"], 205)  # 旧归档空值 → disclose
        self.assertIsNotNone(base_pv["disclosure"])
        self.assertEqual(cand_pv["rows_legacy"], 0)
        self.assertEqual(cand_pv["version_counts"], {"gen-v3": 205})

    def test_config_hash_is_disclosed_as_current_basis(self):
        for arm in ("baseline", "candidate"):
            cfg = self.report_a["provenance"][arm]["config"]
            self.assertEqual(cfg["config_hash_basis"], "current")
            self.assertIn("未被独立验证", cfg["disclosure"])

    def test_latency_and_completion_tokens_disclosed(self):
        disc = self.report_a["disclosure"]
        for arm in ("baseline", "candidate"):
            self.assertIn("p50", disc["latency"][arm])
            self.assertIn("p95", disc["latency"][arm])
            self.assertIn("completion_median", disc["tokens"][arm])

    def test_format_compliance_is_disclosed_not_gated(self):
        comp = self.report_a["format_compliance"]["candidate"]
        self.assertGreater(comp["three_part_compliance_rate"], 0.0)
        self.assertLess(comp["three_part_compliance_rate"], 1.0)
        names = {g["name"] for g in self.report_a["decision"]["guardrails"]}
        self.assertNotIn("three_part_format_compliance", names)

    def test_not_measured_items_are_explicit(self):
        names = {n["name"] for n in self.report_a["decision"]["not_measured"]}
        self.assertIn("answer_support_not_down", names)
        self.assertIn("current_stale_not_down", names)
        for item in self.report_a["decision"]["not_measured"]:
            self.assertEqual(item["status"], "not_measured")

    def test_machine_ok_and_per_class_recall_guardrails_exist(self):
        names = {g["name"] for g in self.report_a["decision"]["guardrails"]}
        self.assertIn("official_machine_ok", names)
        for cls in pairwise.GATE_CLASS_KEYS:
            self.assertIn(f"per_class_recall_{cls}", names)
        self.assertIn("citation_resolvable_rate_not_down", names)

    def test_rejects_invalid_old_binary_run(self):
        res = run_cli([
            "--mode", "modeA",
            "--baseline", str(BASE_A),
            "--candidate", str(INVALID_A),
            "--baseline-metrics", str(BASE_M_A),
            "--candidate-metrics", str(CAND_M_A),
            "--out", str(Path(self._tmp.name) / "nope.json"),
        ])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("作废", res.stderr + res.stdout)

    def test_rejects_candidate_with_wrong_prompt_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [json.loads(line) for line in CAND_A.read_text(encoding="utf-8").splitlines() if line.strip()]
            rows[0]["prompt_version"] = "gen-v2"
            bad = Path(tmp) / "bad.jsonl"
            bad.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
            res = run_cli([
                "--mode", "modeA",
                "--baseline", str(BASE_A),
                "--candidate", str(bad),
                "--baseline-metrics", str(BASE_M_A),
                "--candidate-metrics", str(CAND_M_A),
                "--out", str(Path(tmp) / "nope.json"),
            ])
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("prompt_version", res.stderr + res.stdout)

    def test_summary_merges_both_modes(self):
        out = Path(self._tmp.name) / "summary.json"
        res = subprocess.run(
            [
                sys.executable, "-B", str(ANALYSIS_DIR / "gen_v3_summary.py"),
                "--modeA", str(self.out_a),
                "--modeB", str(self.out_b),
                "--out", str(out),
            ],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        summary = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(summary["decision"]["verdict"], "fail")
        self.assertEqual(set(summary["modes"]), {"modeA", "modeB"})
        self.assertTrue(summary["modes"]["modeA"]["verdict"] == "fail")
        self.assertTrue(summary["modes"]["modeB"]["verdict"] == "fail")

    # --- R1–R8 的真实数据断言 ------------------------------------------------ #
    def test_r1_citation_accuracy_guardrail_exists_and_fails(self):
        for report in (self.report_a, self.report_b):
            guard = next(
                g for g in report["decision"]["guardrails"]
                if g["name"] == "citation_accuracy_ref_strict_not_down"
            )
            self.assertEqual(guard["status"], "fail")
            self.assertIn("full_scope", guard)
            self.assertIn("paired_scope", guard)
            self.assertLess(guard["candidate"], guard["baseline"])
            self.assertIn("citation_accuracy_ref_strict_not_down", report["decision"]["reasons"])

    def test_r1_resolvable_rate_is_supplementary_only(self):
        for report in (self.report_a, self.report_b):
            guard = next(
                g for g in report["decision"]["guardrails"]
                if g["name"] == "citation_resolvable_rate_not_down"
            )
            self.assertEqual(guard.get("role"), "supplementary")
            self.assertIn("不能替代", guard["note"])

    def test_r2_b5_primary_criterion_is_paired_diff(self):
        for report in (self.report_a, self.report_b):
            guard = next(
                g for g in report["decision"]["guardrails"] if g["name"] == "b5_rate_not_up"
            )
            self.assertEqual(guard["criterion"], "paired_per_question_diff")
            diff = report["paired"]["b5_paired_diff"]
            self.assertEqual(diff["candidate_only_b5"], guard["candidate"])
            self.assertEqual(diff["baseline_only_b5"], guard["baseline"])
            self.assertGreater(diff["net_diff_rows"], 0)
            self.assertEqual(guard["status"], "fail")
            # 单臂全量率必须被标注为不可并列、不参与判定
            self.assertIn("不参与本护栏判定", guard["arm_level_reference"]["note"])
            for arm in ("baseline", "candidate"):
                self.assertEqual(report["paired"]["arm_level"][arm]["role"], "disclosure_only")
                self.assertIn("稀释", report["paired"]["arm_level"][arm]["note"])

    def test_r3_official_in_place_unused_has_cross_annotation(self):
        guard = next(
            g for g in self.report_a["decision"]["guardrails"]
            if g["name"] == "official_in_place_unused"
        )
        self.assertEqual(guard["status"], "fail")
        ann = guard["cross_annotation"]
        self.assertEqual(ann["official_numerator"], 17)
        self.assertEqual(ann["script_violations"], 17)
        self.assertTrue(ann["reconciles_with_official"])
        self.assertEqual(ann["candidate"]["violations_empty_answer"], 16)
        self.assertEqual(ann["candidate"]["true_nonempty_unused"], 1)
        self.assertIn("真实非空未用", guard["detail"])

    def test_r4_script_metrics_reconcile_with_official(self):
        for report in (self.report_a, self.report_b):
            recon = report["official_metric_reconciliation"]
            self.assertTrue(recon["all_metrics_reconcile"])
            for arm in ("baseline", "candidate"):
                self.assertTrue(recon["arms"][arm]["gt"]["matches"])
                self.assertTrue(recon["arms"][arm]["in_place_unused"]["matches"])
            self.assertIsNone(recon["b5"]["official_counterpart"])
            self.assertNotIn("script_official_metric_mismatch", report["decision"]["reasons"])

    def test_r5_post_hoc_labels_and_wide_conclusion(self):
        for report in (self.report_a, self.report_b):
            self.assertEqual(report["paired"]["exclusions"]["rule_status"], "post_hoc_exploratory")
            validity = report["decision"]["validity"]
            self.assertEqual(validity["definition_status"], "post_hoc_exploratory")
            wide = validity["wide_definition_crosscheck"]
            self.assertFalse(wide["run_valid_under_wide_definition"])
            self.assertEqual(wide["verdict_under_wide_definition"], "invalid")
            self.assertIn("重跑不判", wide["validity_conclusion"])

    def test_r7_ledger_line_count_compliance_is_reported(self):
        comp_a = self.report_a["format_compliance"]["candidate"]
        self.assertGreater(comp_a["rows_with_ledger_section"], 0)
        self.assertGreater(comp_a["ledger_entry_count_matches_evidence_rows"], 0)
        self.assertLessEqual(
            comp_a["ledger_entry_count_matches_evidence_rows"],
            comp_a["rows_with_ledger_section"],
        )
        # 基线是 gen-v2：没有 ① 段 → ledger 检查不适用
        comp_base = self.report_a["format_compliance"]["baseline"]
        self.assertEqual(comp_base["rows_with_ledger_section"], 0)

    def test_r8_required_guards_not_measured_block_pass(self):
        for report in (self.report_a, self.report_b):
            decision = report["decision"]
            self.assertTrue(decision["pass_blocked_by_unmeasured_guards"])
            self.assertIn("answer_support_not_down", decision["required_guards_not_measured"])
            self.assertIn("current_stale_not_down", decision["required_guards_not_measured"])
            self.assertNotEqual(decision["verdict"], "pass")
            for item in decision["not_measured"]:
                self.assertTrue(item["required"])

    def test_summary_carries_r1_to_r8_blocks(self):
        out = Path(self._tmp.name) / "summary-r.json"
        res = subprocess.run(
            [
                sys.executable, "-B", str(ANALYSIS_DIR / "gen_v3_summary.py"),
                "--modeA", str(self.out_a),
                "--modeB", str(self.out_b),
                "--out", str(out),
            ],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        summary = json.loads(out.read_text(encoding="utf-8"))
        for mode in ("modeA", "modeB"):
            block = summary["modes"][mode]
            self.assertIn("b5_paired_diff", block)
            self.assertIn("ipu_breakdown", block)
            self.assertIn("citation_accuracy", block)
            self.assertIn("official_metric_reconciliation", block)
            self.assertEqual(block["exclusion_rule_status"], "post_hoc_exploratory")
            self.assertIn(
                "ledger_entry_count_matches_evidence_rows",
                block["format_compliance"]["candidate"],
            )
        self.assertTrue(summary["decision"]["pass_blocked_by_unmeasured_guards"])
        self.assertNotEqual(summary["decision"]["verdict"], "pass")
        joined = " ".join(summary["disclosures"])
        for tag in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"):
            self.assertIn(tag, joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
