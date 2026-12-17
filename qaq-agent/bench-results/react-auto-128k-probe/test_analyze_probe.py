from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import analyze_probe
from common import FamilyIndex, write_jsonl


def make_family_db(path: Path, docs: list[str]) -> FamilyIndex:
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE entries (id TEXT PRIMARY KEY, path TEXT NOT NULL)")
        connection.execute(
            "CREATE TABLE relations (from_id TEXT, to_id TEXT, relation TEXT, "
            "PRIMARY KEY (from_id, relation, to_id))"
        )
        for index, doc in enumerate(docs):
            connection.execute("INSERT INTO entries(id, path) VALUES (?, ?)", (f"e{index}", doc))
        connection.commit()
    finally:
        connection.close()
    return FamilyIndex(
        {}, db_path=path, entries=len(docs), relations=0,
        alias_duplicate_edges=0, skipped_missing_endpoint=0,
    )


def question(qid: str, refs: list[str], *, qtype: str = "basic", domain: str = "alpha") -> dict:
    return {
        "id": qid,
        "type": qtype,
        "question": f"question {qid}",
        "project_domain": domain,
        "judging": "machine",
        "expect_action": "A0",
        "expect_refs": refs,
        "gold_answer": "never used by generation",
        "answer_facts": ["fact"],
    }


def result_row(
    qid: str,
    evidence: list[str],
    *,
    citations: list[str],
    verdicts: list[int],
    correct: int,
    react: bool = False,
    **overrides,
) -> dict:
    facts = [
        {"fact": f"fact {index}", "verdict": verdict, "reason": "test"}
        for index, verdict in enumerate(verdicts)
    ]
    row = {
        "qid": qid,
        "action": "A0",
        "answer": "answer " + " ".join(f"[{ref}]" for ref in citations),
        "evidence_refs": evidence,
        "citations": [
            {"source_ref": ref, "domain": ref.split("/", 1)[0], "resolve": "unverified"}
            for ref in citations
        ],
        "tokens": {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100},
        "latency_ms": 1000,
        "judge_v3": {
            "correct": correct,
            "error": "",
            "facts": facts,
            "facts_covered": sum(verdicts),
            "facts_total": len(verdicts),
        },
    }
    if react:
        row.update({
            "rounds": 2,
            "actual_retrieval_rounds": 2,
            "query_count": 2,
            "tool_calls": 2,
            "planner_calls": 3,
            "evidence_count": len(evidence),
            "early_exit": True,
            "budget_exhausted": False,
            "no_new_evidence_stop": False,
            "query_drift": False,
            "drift_guard_available": True,
            "exit_reason": "planner_finish",
            "remaining_gaps": ["covered"],
            "covered_aspects": ["rollback"],
            "planner_tokens": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
            "generator_tokens": {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100},
            "initial_retrieval_latency_ms": 50,
            "planner_latency_ms": 100,
            "generator_latency_ms": 1000,
            "loop_latency_ms": 200,
            "judge_latency_ms": 25,
        })
    row.update(overrides)
    return row


class ReactProbeAnalysisTests(unittest.TestCase):
    def test_unique_gt_docs_and_domains(self) -> None:
        q = question("q", ["gt/a.md#one~0", "gt/a.md#two~1", "gt\\b.md#~0", "gt/a.md"])
        self.assertEqual(analyze_probe.unique_gt_docs(q), ["gt/a.md", "gt/b.md"])
        self.assertEqual(analyze_probe.question_domains(q), ["alpha"])
        q["project_domain"] = ["alpha", "beta"]
        self.assertEqual(analyze_probe.question_domains(q), ["alpha", "beta"])

    def test_summary_quality_crosstalk_and_ipu(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md", "gt/b.md", "gt/c.md", "docs/n.md", "other/x.md"])
            questions = {
                "q1": question("q1", ["gt/a.md", "gt/b.md"]),
                "q2": question("q2", ["gt/c.md"], qtype="constrained", domain="beta"),
            }
            baseline = {
                "q1": result_row("q1", ["docs/n.md#~0", "gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1, 0], correct=0),
                "q2": result_row("q2", ["gt/c.md#~0"], citations=["gt/c.md#~0", "other/x.md#~0"], verdicts=[1], correct=1),
            }
            front = {
                "q1": result_row("q1", ["gt/a.md#~0", "gt/b.md#~0"], citations=["gt/a.md#~0"], verdicts=[1, 1], correct=1),
                "q2": result_row("q2", ["gt/c.md#~0"], citations=["gt/c.md#~0"], verdicts=[1], correct=1),
            }
            base_summary, base_per_qid = analyze_probe.summarize_arm(
                "A", "baseline", questions, baseline, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            front_summary, _ = analyze_probe.summarize_arm(
                "A", "react_fixed", questions, front, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertEqual(base_summary["gt"]["document_coverage"]["num"], 2)
            self.assertEqual(base_summary["gt"]["document_coverage"]["den"], 3)
            self.assertEqual(base_summary["judge_correct"]["rate"], 0.5)
            self.assertEqual(base_summary["fact_coverage"]["rate"], round(2 / 3, 6))
            self.assertEqual(base_summary["b5"]["num"], 1)
            self.assertEqual(base_summary["crosstalk"]["question"]["num"], 2)
            self.assertEqual(base_summary["crosstalk"]["citations"]["num"], 3)
            self.assertEqual(base_summary["crosstalk"]["citations"]["den"], 3)
            self.assertEqual(base_summary["ipu"]["num"], 0)
            self.assertEqual(front_summary["gt"]["document_coverage"]["rate"], 1.0)
            self.assertEqual(front_summary["judge_correct"]["rate"], 1.0)
            front_per_qid = {
                qid: analyze_probe.per_qid_metrics(front[qid], questions[qid], {
                    "b5": False,
                    "recomputed_ref_strict": qid == "q1",
                    "in_place_unused": False,
                }, "react_fixed")
                for qid in questions
            }
            paired = analyze_probe.paired_metrics(base_per_qid, front_per_qid)
            self.assertEqual(paired["metrics"]["judge_correct"]["delta"], 0.5)
            self.assertEqual(paired["metrics"]["gt_document_coverage"]["delta"], 0.25)

    def test_ipu_counts_gt_present_but_not_cited(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md", "docs/n.md"])
            questions = {"q": question("q", ["gt/a.md"])}
            rows = {"q": result_row("q", ["gt/a.md#~0"], citations=["docs/n.md#~0"], verdicts=[1], correct=1)}
            summary, _ = analyze_probe.summarize_arm(
                "A", "react_auto", questions, rows, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertEqual(summary["ipu"]["num"], 1)
            self.assertEqual(summary["ipu"]["den"], 1)

    def test_loop_and_cost_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md"])
            questions = {"q": question("q", ["gt/a.md"])}
            rows = {"q": result_row("q", ["gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1], correct=1, react=True)}
            summary, per_qid = analyze_probe.summarize_arm(
                "A", "react_auto", questions, rows, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertEqual(summary["loop"]["actual_retrieval_rounds"]["mean"], 2)
            self.assertEqual(summary["loop"]["planner_calls"]["mean"], 3)
            self.assertEqual(summary["loop"]["query_count"]["mean"], 2)
            self.assertEqual(summary["loop"]["early_exit_rate"]["rate"], 1)
            self.assertEqual(summary["loop"]["query_drift_rate"]["rate"], 0)
            self.assertEqual(summary["cost"]["tokens"]["p50"], 130)
            self.assertEqual(summary["cost"]["latency_ms"]["p50"], 1250)
            self.assertEqual(summary["latency_ms"]["judge"]["p50"], 25)
            self.assertEqual(per_qid["q"]["exit_reason"], "planner_finish")
            self.assertEqual(per_qid["q"]["remaining_gaps"], ["covered"])

    def test_verdict_requires_two_primary_improvements_and_guards(self) -> None:
        def per_row(**values):
            row = {name: None for name in analyze_probe.PAIRED_METRICS}
            row.update({
                "gt_document_coverage": 0,
                "fact_coverage": 0,
                "judge_correct": 0,
                "content_correct": 0,
                "b5": 1,
                "ref_strict": 1,
                "crosstalk_question": 0,
                "cost_tokens": 100,
                "cost_latency_ms": 1000,
            })
            row.update(values)
            return row

        baseline = {"q": per_row()}
        arm = {"q": per_row(gt_document_coverage=1, fact_coverage=1, judge_correct=1, content_correct=1, b5=0, cost_tokens=120, cost_latency_ms=1200)}
        paired = analyze_probe.paired_metrics(baseline, arm)
        baseline_summary = {
            "crosstalk": {"question": {"rate": 0}, "citations": {"rate": 0}},
            "ref_strict": {"rate": 1},
            "loop": {"query_drift_rate": {"rate": 0}},
            "cost": {"tokens": {"p50": 100, "max": 100}, "latency_ms": {"p50": 1000, "max": 1000}},
        }
        arm_summary = {
            "drift_guard_available": True,
            "contract": {"fixed_exactly_one_search": None},
            "crosstalk": {"question": {"rate": 0}, "citations": {"rate": 0}},
            "ref_strict": {"rate": 1},
            "loop": {"query_drift_rate": {"rate": 0}},
            "cost": {"tokens": {"p50": 120, "max": 120}, "latency_ms": {"p50": 1200, "max": 1200}},
        }
        verdict = analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)
        self.assertTrue(verdict["passed"])
        self.assertGreaterEqual(verdict["improved_primary_count"], 2)

        arm_summary["loop"]["query_drift_rate"]["rate"] = 0.5
        self.assertFalse(analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)["passed"])
        arm_summary["loop"]["query_drift_rate"]["rate"] = 0
        arm_summary["cost"]["tokens"]["p50"] = 151
        self.assertFalse(analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)["passed"])
        arm_summary["cost"]["tokens"]["p50"] = 120
        arm_summary["crosstalk"]["question"]["rate"] = 0.1
        self.assertFalse(analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)["passed"])
        arm_summary["crosstalk"]["question"]["rate"] = 0
        arm_summary["contract"]["fixed_exactly_one_search"] = {"passed": False, "violations": ["q"], "expected_tool_calls": 1}
        self.assertFalse(analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)["passed"])
        arm_summary["contract"]["fixed_exactly_one_search"] = None
        arm_summary["drift_guard_available"] = False
        verdict = analyze_probe.diagnose_scope(baseline_summary, arm_summary, paired)
        self.assertFalse(verdict["passed"])
        self.assertFalse(verdict["guardrails"]["query_drift_zero"]["available"])

    def test_arbitration_excludes_auto_correct_but_keeps_fact_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md"])
            questions = {"q": question("q", ["gt/a.md"])}
            row = result_row("q", ["gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1], correct=1, react=True)
            row["judge_v3"]["arbitration_needed"] = True
            summary, per_qid = analyze_probe.summarize_arm(
                "A", "react_auto", questions, {"q": row}, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertEqual(per_qid["q"]["fact_coverage"], 1)
            self.assertIsNone(per_qid["q"]["judge_correct"])
            self.assertIsNone(per_qid["q"]["content_correct"])
            self.assertEqual(summary["arbitration_rows"], 1)
            self.assertEqual(summary["judge_correct"]["den"], 0)
            self.assertEqual(summary["content_correct"]["den"], 0)
            self.assertEqual(summary["b5"]["den"], 0)

    def test_judge_v2_is_not_used_as_v3_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md"])
            questions = {"q": question("q", ["gt/a.md"])}
            row = result_row("q", ["gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1], correct=1)
            row["judge"] = row.pop("judge_v3")
            summary, per_qid = analyze_probe.summarize_arm(
                "A", "baseline", questions, {"q": row}, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertIsNone(per_qid["q"]["judge_correct"])
            self.assertIsNone(per_qid["q"]["fact_coverage"])
            self.assertEqual(summary["judge_correct"]["den"], 0)

    def test_loop_and_cost_include_error_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md"])
            questions = {"q": question("q", ["gt/a.md"]), "e": question("e", ["gt/a.md"])}
            valid = result_row("q", ["gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1], correct=1, react=True, tool_calls=1)
            error = result_row(
                "e", [], citations=[], verdicts=[0], correct=0, react=True,
                tool_calls=0, budget_exhausted=True, error="boom",
            )
            summary, _ = analyze_probe.summarize_arm(
                "A", "react_auto", questions, {"q": valid}, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
                skipped_errors=[{"qid": "e", "error": "boom"}], loop_results={"q": valid, "e": error},
            )
            self.assertEqual(summary["quality_rows"], 1)
            self.assertEqual(summary["result_rows"], 2)
            self.assertEqual(summary["loop"]["rows_total"], 2)
            self.assertEqual(summary["loop"]["budget_exhausted_rate"]["rate"], 0.5)
            self.assertEqual(summary["cost"]["tokens"]["n"], 2)

    def test_reassemble_from_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            rows_dir = root / "rows"
            rows_dir.mkdir()
            for mode in analyze_probe.MODES:
                for arm in analyze_probe.ARMS:
                    row = result_row("q", ["gt/a.md#~0"], citations=["gt/a.md#~0"], verdicts=[1], correct=1, react=arm != "baseline")
                    row.update({"mode": mode, "arm": arm, "qid": "q"})
                    (rows_dir / f"{mode}-q-{arm}.json").write_text(json.dumps(row), encoding="utf-8")
            written = analyze_probe.reassemble_results(root)
            self.assertEqual(len(written), 6)
            loaded = analyze_probe.load_probe_results(root)
            self.assertEqual(set(loaded), {(mode, arm) for mode in analyze_probe.MODES for arm in analyze_probe.ARMS})

    def test_analyze_groups_pairs_and_per_question(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results_dir = root / "results"
            results_dir.mkdir()
            db_path = root / "bench.db"
            family = make_family_db(db_path, ["gt/a.md", "gt/b.md", "docs/n.md"])
            questions = {
                "simple": question("simple", ["gt/a.md"], qtype="basic"),
                "complex": question("complex", ["gt/a.md", "gt/b.md"], qtype="project_related"),
            }
            questions_path = root / "questions.jsonl"
            write_jsonl(questions_path, questions.values())
            manifest_path = root / "sample-manifest.json"
            manifest_path.write_text(json.dumps({"simple_qids": ["simple"], "complex_qids": ["complex"]}), encoding="utf-8")
            for mode in analyze_probe.MODES:
                for arm in analyze_probe.ARMS:
                    rows = {}
                    for qid, q in questions.items():
                        if arm == "baseline":
                            rows[qid] = result_row(qid, ["docs/n.md#~0"], citations=["docs/n.md#~0"], verdicts=[0], correct=0)
                        else:
                            rows[qid] = result_row(
                                qid, q["expect_refs"], citations=q["expect_refs"],
                                verdicts=[1] * len(q["expect_refs"]), correct=1, react=True,
                            )
                    write_jsonl(analyze_probe.result_path(results_dir, arm, mode), rows.values())
            before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in results_dir.glob("*.jsonl")}
            summary = analyze_probe.analyze(results_dir, questions_path, db_path, manifest_path, generated_at="2026-12-05T00:00:00Z")
            after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in results_dir.glob("*.jsonl")}
            self.assertEqual(before, after)
            self.assertEqual(summary["groups"]["simple"], ["simple"])
            self.assertEqual(summary["groups"]["complex"], ["complex"])
            self.assertEqual(summary["arms"]["overall"]["react_auto"]["all"]["result_rows"], 4)
            self.assertEqual(summary["paired_baseline_to_arm"]["overall"]["react_auto"]["all"]["n"], 4)
            self.assertEqual(len(summary["per_question"]), 12)
            self.assertIn("react_auto", summary["verdicts"]["overall"])
            self.assertIn("simple", summary["verdicts"]["overall"]["react_auto"])


if __name__ == "__main__":
    unittest.main()
