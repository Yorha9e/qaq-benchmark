from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


def question(qid: str, refs: list[str], *, qtype: str = "basic") -> dict:
    return {
        "id": qid,
        "type": qtype,
        "question": f"question {qid}",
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
) -> dict:
    facts = [
        {"fact": f"fact {index}", "verdict": verdict, "reason": "test"}
        for index, verdict in enumerate(verdicts)
    ]
    return {
        "qid": qid,
        "action": "A0",
        "answer": "answer " + " ".join(f"[{ref}]" for ref in citations),
        "evidence_refs": evidence,
        "citations": [
            {"source_ref": ref, "domain": ref.split("/", 1)[0], "resolve": "unverified"}
            for ref in citations
        ],
        "tokens": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        "latency_ms": 1000,
        "raw_pool_size": 40,
        "qualified_pool_size": 6,
        "gt_in_candidate_pool": 0,
        "gt_not_in_pool": False,
        "gt_dropped_due_budget": False,
        "oracle_selections": [],
        "judge_v3": {
            "correct": correct,
            "error": "",
            "facts": facts,
            "facts_covered": sum(verdicts),
            "facts_total": len(verdicts),
        },
    }


class ProbeAnalysisTests(unittest.TestCase):
    def test_unique_gt_docs_dedupes_document_paths(self) -> None:
        q = question("q", ["gt/a.md#one~0", "gt/a.md#two~1", "gt\\b.md#~0", "gt/a.md"])
        self.assertEqual(analyze_probe.unique_gt_docs(q), ["gt/a.md", "gt/b.md"])

    def test_summary_and_paired_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md", "gt/b.md", "gt/c.md", "docs/n.md"])
            questions = {
                "q1": question("q1", ["gt/a.md", "gt/b.md"]),
                "q2": question("q2", ["gt/c.md"], qtype="constrained"),
            }
            baseline = {
                "q1": result_row(
                    "q1", ["docs/n.md#~0", "gt/a.md#~0"],
                    citations=["gt/a.md#~0"], verdicts=[1, 0], correct=0,
                ),
                "q2": result_row(
                    "q2", ["gt/c.md#~0"], citations=["gt/c.md#~0"], verdicts=[1], correct=1,
                ),
            }
            front = {
                "q1": result_row(
                    "q1", ["gt/a.md#~0", "docs/n.md#~0"],
                    citations=["gt/a.md#~0"], verdicts=[1, 1], correct=1,
                ),
                "q2": result_row(
                    "q2", ["gt/c.md#~0"], citations=["gt/c.md#~0"], verdicts=[1], correct=1,
                ),
            }
            base_summary, base_per_qid = analyze_probe.summarize_arm(
                "A", "baseline", questions, baseline, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            front_summary, front_per_qid = analyze_probe.summarize_arm(
                "A", "gt_front", questions, front, family,
                generated_at="2026-12-05T00:00:00Z", provenance={},
            )
            self.assertEqual(base_summary["gt"]["document_coverage"]["num"], 2)
            self.assertEqual(base_summary["gt"]["document_coverage"]["den"], 3)
            self.assertEqual(base_summary["gt"]["avg_position"]["mean"], 1.5)
            self.assertEqual(base_summary["judge_correct"]["rate"], 0.5)
            self.assertEqual(base_summary["fact_coverage"]["rate"], round(2 / 3, 6))
            self.assertEqual(base_summary["b5"]["num"], 1)
            self.assertEqual(base_summary["ref_strict"]["rate"], 1.0)
            self.assertEqual(front_summary["gt"]["avg_position"]["mean"], 1.0)
            self.assertEqual(front_summary["judge_correct"]["rate"], 1.0)

            paired = analyze_probe.paired_metrics(base_per_qid, front_per_qid)
            self.assertEqual(paired["metrics"]["judge_correct"]["delta"], 0.5)
            self.assertEqual(paired["metrics"]["gt_avg_position"]["delta"], -0.5)
            self.assertEqual(paired["n"], 2)

    def test_bottleneck_diagnosis_coverage_and_oracle(self) -> None:
        def metrics(judge_delta: float, fact_delta: float) -> dict:
            return {
                "judge_correct": {"delta": judge_delta},
                "content_correct": {"delta": judge_delta},
                "fact_coverage": {"delta": fact_delta},
            }

        paired = {
            "gt_front": {"metrics": metrics(0.0, 0.0)},
            "gt_inject": {"metrics": metrics(0.5, 0.5)},
        }
        summaries = {
            "gt_inject": {
                "judge_correct": {"rate": 0.5},
                "content_correct": {"rate": 0.5},
                "gt": {"not_in_pool": {"questions": 1}},
            },
            "gt_oracle": {
                "judge_correct": {"rate": 1.0},
                "content_correct": {"rate": 1.0},
                "gt": {"not_in_pool": {"questions": 1}},
            },
        }
        diagnosis = analyze_probe.diagnose_scope(summaries, paired)
        self.assertTrue(diagnosis["flags"]["coverage_recall_bottleneck"])
        self.assertFalse(diagnosis["flags"]["supplemental_recall_bottleneck"])
        self.assertFalse(diagnosis["flags"]["generation_utilization_bottleneck"])
        self.assertEqual(len(diagnosis["conclusions"]), 1)
        self.assertEqual(
            sum(bool(value) for value in diagnosis["flags"].values()), 1
        )

    def test_generation_bottleneck_requires_baseline_headroom(self) -> None:
        def metrics(baseline: float) -> dict:
            return {
                "judge_correct": {"baseline": baseline, "delta": 0.0},
                "content_correct": {"baseline": baseline, "delta": 0.0},
                "fact_coverage": {"baseline": baseline, "delta": 0.0},
            }

        paired = {
            "gt_front": {"metrics": metrics(0.5)},
            "gt_inject": {"metrics": metrics(0.5)},
        }
        summaries = {
            "gt_inject": {
                "judge_correct": {"rate": 0.5},
                "content_correct": {"rate": 0.5},
                "gt": {"not_in_pool": {"questions": 0}},
            },
            "gt_oracle": {
                "judge_correct": {"rate": 0.5},
                "content_correct": {"rate": 0.5},
                "gt": {"not_in_pool": {"questions": 0}},
            },
        }
        self.assertTrue(
            analyze_probe.diagnose_scope(summaries, paired)["flags"]["generation_utilization_bottleneck"]
        )
        paired["gt_front"]["metrics"] = metrics(1.0)
        paired["gt_inject"]["metrics"] = metrics(1.0)
        self.assertFalse(
            analyze_probe.diagnose_scope(summaries, paired)["flags"]["generation_utilization_bottleneck"]
        )

    def test_supplemental_has_priority_over_generation(self) -> None:
        def metrics() -> dict:
            return {
                "judge_correct": {"baseline": 0.5, "delta": 0.0},
                "content_correct": {"baseline": 0.5, "delta": 0.0},
                "fact_coverage": {"baseline": 0.5, "delta": 0.0},
            }

        paired = {
            "gt_front": {"metrics": metrics()},
            "gt_inject": {"metrics": metrics()},
        }
        summaries = {
            "gt_inject": {
                "judge_correct": {"rate": 0.5},
                "content_correct": {"rate": 0.5},
                "gt": {"not_in_pool": {"questions": 1}},
            },
            "gt_oracle": {
                "judge_correct": {"rate": 1.0},
                "content_correct": {"rate": 1.0},
                "gt": {"not_in_pool": {"questions": 1}},
            },
        }
        diagnosis = analyze_probe.diagnose_scope(summaries, paired)
        self.assertTrue(diagnosis["flags"]["supplemental_recall_bottleneck"])
        self.assertFalse(diagnosis["flags"]["generation_utilization_bottleneck"])
        self.assertEqual(len(diagnosis["conclusions"]), 1)

    def test_null_inject_delta_does_not_claim_causality(self) -> None:
        def metrics() -> dict:
            return {
                "judge_correct": {"baseline": None, "delta": None},
                "content_correct": {"baseline": None, "delta": None},
                "fact_coverage": {"baseline": None, "delta": None},
            }

        paired = {
            "gt_front": {"metrics": metrics()},
            "gt_inject": {"metrics": metrics()},
        }
        summaries = {
            "gt_inject": {
                "judge_correct": {"rate": None},
                "content_correct": {"rate": None},
                "gt": {"not_in_pool": {"questions": 0}},
            },
            "gt_oracle": {
                "judge_correct": {"rate": None},
                "content_correct": {"rate": None},
                "gt": {"not_in_pool": {"questions": 0}},
            },
        }
        diagnosis = analyze_probe.diagnose_scope(summaries, paired)
        self.assertFalse(any(diagnosis["flags"].values()))
        self.assertIn("不下因果结论", diagnosis["conclusions"][0])

    def test_b2_uses_archived_mode_key(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            family = make_family_db(db_path, ["gt/a.md"])
            questions = {"q1": question("q1", ["gt/a.md"])}
            results = {
                "q1": result_row(
                    "q1", ["gt/a.md#~0"], citations=["gt/a.md#~0"],
                    verdicts=[1], correct=1,
                )
            }
            with mock.patch.object(
                analyze_probe, "evaluate_b2_arm", wraps=analyze_probe.evaluate_b2_arm
            ) as wrapped:
                analyze_probe.summarize_arm(
                    "A", "baseline", questions, results, family,
                    generated_at="2026-12-05T00:00:00Z", provenance={},
                )
            self.assertEqual(wrapped.call_args.args[0], "ModeA")

    def test_analyze_end_to_end_machine_readable_summary(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            results_dir = root / "results"
            results_dir.mkdir()
            questions_path = root / "questions.jsonl"
            db_path = root / "bench.db"
            docs = ["gt/a.md", "gt/b.md", "docs/n.md"]
            make_family_db(db_path, docs)
            questions = [
                question("q1", ["gt/a.md", "gt/b.md"]),
                question("q2", ["docs/n.md"]),
            ]
            write_jsonl(questions_path, questions)
            for mode in analyze_probe.MODES:
                for arm in analyze_probe.ARMS:
                    rows = [
                        result_row(
                            "q1", ["docs/n.md#~0", "gt/a.md#~0"],
                            citations=["gt/a.md#~0"], verdicts=[1, 0], correct=0,
                        ),
                        result_row(
                            "q2", ["docs/n.md#~0"], citations=["docs/n.md#~0"],
                            verdicts=[1], correct=1,
                        ),
                    ]
                    if mode == "A" and arm == "gt_front":
                        rows[1]["error"] = "injected row failure"
                    write_jsonl(analyze_probe.result_path(results_dir, arm, mode), rows)
            summary = analyze_probe.analyze(
                results_dir, questions_path, db_path, generated_at="2026-12-05T00:00:00Z"
            )
            self.assertEqual(summary["schema_version"], "gt-injection-probe-summary-v2")
            self.assertEqual(set(summary["arms"]), {"A", "B"})
            self.assertEqual(set(summary["paired_baseline_to_arm"]), {"A", "B", "overall"})
            self.assertEqual(summary["paired_baseline_to_arm"]["overall"]["gt_front"]["n"], 3)
            self.assertEqual(summary["errors"]["total_skipped_rows"], 1)
            self.assertEqual(summary["arms"]["A"]["gt_front"]["missing_results"], ["q2"])
            self.assertIn("bottleneck_diagnosis", summary)
            json.dumps(summary, ensure_ascii=False)


if __name__ == "__main__":
    unittest.main()
