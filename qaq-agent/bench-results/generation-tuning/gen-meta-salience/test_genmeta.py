from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import analyze_probe
import run_probe


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def synthetic_metrics(*, baseline_error: bool = False) -> dict:
    metrics = {
        "fact_coverage_rate": 0.5,
        "b5_rate": 0.2,
        "ref_strict_rate": 0.5,
        "supported_extra_per_row": 1.0,
        "crosstalk_questions": 1,
        "crosstalk_citations": 1,
        "in_place_unused_rate": 0.2,
        "supported_extra": 24,
        "a3_global": {"supported_extra": 4, "content_correct": 0.5},
        "arbitration_or_no_evidence_rows": 3,
        "token_total": {"p50": 100, "max": 200},
        "latency_ms": {"p50": 1000, "max": 2000},
    }
    for key in analyze_probe.ZERO_COLUMNS:
        metrics[key] = 0
    if baseline_error:
        metrics["error_rows"] = 1
    return metrics


class RunProbeTests(unittest.TestCase):
    def test_repo_path_and_build_commands(self) -> None:
        expected = Path(run_probe.__file__).resolve().parents[3]
        self.assertEqual(run_probe.QAQ, expected)
        commands = run_probe.binary_build_commands()
        self.assertEqual(len(commands), 2)
        self.assertEqual(commands[0][1], ["go", "build", "-o", "bin/qaq-bench.exe", "./cmd/qaq-bench"])
        self.assertEqual(commands[1][1], ["go", "build", "-o", "bin/qaq-judge-v3.exe", "./cmd/qaq-judge-v3"])
        for binary, _, _ in commands:
            self.assertEqual(binary.parent, expected / "bin")

    def test_sample_manifest_hash_roster_and_exclusion(self) -> None:
        sample = run_probe.validate_sample_manifest(run_probe.SAMPLE_MANIFEST, run_probe.QUESTIONS)
        self.assertEqual(sample["expected_rows_per_arm"], 24)
        rows = run_probe.load_jsonl(run_probe.QUESTIONS)
        qids = [row["id"] for row in rows]
        self.assertNotIn("erb_constrained_0403", qids)
        self.assertEqual(qids, [qid for stratum in sample["strata"].values() for qid in stratum])

    def test_sample_manifest_rejects_hash_and_roster_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample_path = Path(tmp) / "sample.json"
            sample = json.loads(run_probe.SAMPLE_MANIFEST.read_text(encoding="utf-8"))
            sample["questions_sha256"] = "0" * 64
            sample_path.write_text(json.dumps(sample), encoding="utf-8")
            with self.assertRaises(SystemExit):
                run_probe.validate_sample_manifest(sample_path, run_probe.QUESTIONS)

            sample = json.loads(run_probe.SAMPLE_MANIFEST.read_text(encoding="utf-8"))
            sample["strata"]["project_related"][0] = "erb_constrained_0403"
            sample_path.write_text(json.dumps(sample), encoding="utf-8")
            with self.assertRaises(SystemExit):
                run_probe.validate_sample_manifest(sample_path, run_probe.QUESTIONS)

    def test_validate_judge_allows_expected_no_evidence_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "judge.jsonl"
            write_jsonl(path, [
                {"qid": "q0", "judge_v3": {"judged": True, "error": ""}},
                {"qid": "q1", "judge_v3": {"judged": False, "error": "no_evidence"}},
            ])
            self.assertEqual(run_probe.validate_judge(path, ["q0", "q1"]), 1)

            write_jsonl(path, [
                {"qid": "q0", "judge_v3": {"judged": False, "error": "network"}},
            ])
            with self.assertRaises(SystemExit):
                run_probe.validate_judge(path, ["q0"])

    def test_manifest_is_replaced_atomically_only_on_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "run-manifest.json"
            path.write_text("old", encoding="utf-8")
            run_probe.atomic_write_text(path, "new")
            self.assertEqual(path.read_text(encoding="utf-8"), "new")
            self.assertFalse(list(Path(tmp).glob(".*.tmp")))


class AnalyzeProbeTests(unittest.TestCase):
    def test_primary_metric_keys_no_evidence_and_ref_denominator(self) -> None:
        questions = {
            f"q{i}": {"id": f"q{i}", "project_domain": "github", "expect_refs": ["github/doc.md"]}
            for i in range(24)
        }
        rows = {}
        for i in range(24):
            applicable = i < 16
            rows[f"q{i}"] = {
                "qid": f"q{i}",
                "action": "A0",
                "answer": "ok",
                "answer_credit": 0.9,
                "evidence_refs": ["github/doc.md#~0"],
                "citations": [{"source_ref": "github/doc.md#~0", "domain": "github"}],
                "metrics": {
                    "ref_applicable": applicable,
                    "ref_strict": applicable and i < 8,
                    "has_crosstalk": False,
                    "escalation_ok": True,
                },
                "tokens": {"total_tokens": 100},
                "latency_ms": 1000,
            }
        judges = {}
        for i in range(24):
            if i >= 21:
                judges[f"q{i}"] = {"judged": False, "error": "no_evidence"}
            else:
                judges[f"q{i}"] = {
                    "judged": True,
                    "error": "",
                    "correct": 1,
                    "facts": [{"verdict": 1}, {"verdict": 0}],
                    "facts_covered": 1,
                    "supported_extra": [{"claim": "extra"}],
                }
        b2 = {"gt_flow": {"b5": 1, "b5_denominator": 10, "in_place_unused": 2}}
        question_rows = [{"in_place_unused": None if i >= 20 else False} for i in range(24)]
        with mock.patch.object(analyze_probe, "evaluate_b2_arm", return_value=(b2, question_rows, [])):
            metrics = analyze_probe.arm_metrics("baseline", rows, judges, questions, object(), "now")

        for key in analyze_probe.PRIMARY_METRICS:
            self.assertIn(key, metrics)
        self.assertEqual(metrics["ref_strict"]["denominator"], 16)
        self.assertEqual(metrics["ref_strict"]["hit"], 8)
        self.assertEqual(metrics["ref_strict_rate"], 0.5)
        self.assertEqual(metrics["expected_no_evidence_rows"], 3)
        self.assertEqual(metrics["judge_missing_rows"], 0)
        self.assertEqual(metrics["judge_error_rows"], 0)
        self.assertEqual(metrics["b5"]["count"], 1)
        self.assertEqual(metrics["b5"]["denominator"], 10)
        self.assertEqual(metrics["b5_rate"], 0.1)
        self.assertEqual(metrics["in_place_unused"]["denominator"], 20)
        self.assertEqual(metrics["in_place_unused_rate"], 0.1)
        self.assertTrue(analyze_probe.zero_error_guardrail(metrics))

    def test_crosstalk_prefers_citation_domain_and_falls_back_to_domain_of(self) -> None:
        questions = {"q0": {"project_domain": ["github"]}}
        rows = {
            "q0": {
                "metrics": {"has_crosstalk": True},
                "citations": [
                    {"source_ref": "ignored/ref.md#~0", "domain": "jira"},
                    {"source_ref": "no-slash.md#~0"},
                    {"source_ref": "github/doc.md#~0", "domain": "github"},
                ],
            }
        }
        self.assertEqual(analyze_probe.crosstalk_counts(rows, questions), (1, 2))

    def test_source_ref_format_drift_is_diagnostic_only(self) -> None:
        rows = {
            "q0": {
                "answer": "first\nSourceRef: github/doc.md#~0",
                "citations": [{"source_ref": "SourceRef: github/doc.md#~0", "domain": "github"}],
            }
        }
        self.assertEqual(
            analyze_probe.source_ref_format_drift(rows),
            {"answer_lines": 1, "citation_entries": 1, "total": 2},
        )

    def test_baseline_zero_guardrail_forces_candidates_to_stop(self) -> None:
        questions = {"q0": {"project_domain": "github"}}
        baseline_rows = {"q0": {"evidence_refs": ["github/doc.md#~0"], "action": "A0", "answer_credit": 0.9}}
        candidate_rows = {"q0": {"evidence_refs": ["github/doc.md#~0"], "action": "A0", "answer_credit": 0.9}}
        baseline = synthetic_metrics()
        candidate = synthetic_metrics()
        candidate["fact_coverage_rate"] = 0.6
        candidate["ref_strict_rate"] = 0.6

        result = analyze_probe.compare_arms(baseline, candidate, baseline_rows, candidate_rows, questions)
        self.assertEqual(result["decision"], "advance_to_full_regression")

        broken_baseline = synthetic_metrics(baseline_error=True)
        result = analyze_probe.compare_arms(broken_baseline, candidate, baseline_rows, candidate_rows, questions)
        self.assertEqual(result["decision"], "stop")
        self.assertFalse(result["guardrails"]["baseline_zero_error_length_empty_judge_evidence_truncated"])


if __name__ == "__main__":
    unittest.main()
