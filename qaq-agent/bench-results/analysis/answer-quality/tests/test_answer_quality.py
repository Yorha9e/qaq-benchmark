from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ANALYSIS_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = ANALYSIS_DIR.parents[3]
sys.path.insert(0, str(ANALYSIS_DIR))

from b1_current_stale import (  # noqa: E402
    extract_known_citations,
    evaluate_b1,
    is_failure_placeholder,
)
from b2_support import evaluate_b2_arm, legacy_routing_bucket  # noqa: E402
from common import (  # noqa: E402
    EvaluationError,
    FamilyIndex,
    KnownRefExtractor,
    load_family,
    load_questions,
    load_results,
    matched_warning_terms,
    normalize_timestamp,
    sha256_file,
    strict_ref_match,
    strip_reference_noise,
    warning_patterns,
    write_json,
)


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def make_family_db(path: Path) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE entries (id TEXT PRIMARY KEY, path TEXT NOT NULL)")
        connection.execute(
            "CREATE TABLE relations (from_id TEXT, to_id TEXT, relation TEXT, "
            "PRIMARY KEY (from_id, relation, to_id))"
        )
        connection.executemany(
            "INSERT INTO entries(id, path) VALUES (?, ?)",
            [
                ("e1", "docs/alias.md"),
                ("e2", "docs/canonical.md"),
                ("e3", "docs/duplicate.md"),
                ("e4", "docs/conflict.md"),
                ("e5", "docs/current.md"),
                ("e6", "docs/old.md"),
            ],
        )
        connection.executemany(
            "INSERT INTO relations(from_id, to_id, relation) VALUES (?, ?, ?)",
            [
                ("e1", "e2", "alias"),
                ("e2", "e3", "duplicate"),
                ("e1", "missing", "alias"),
                ("e4", "e5", "conflict"),
                ("e6", "e5", "supersede"),
            ],
        )
        connection.commit()
    finally:
        connection.close()


def empty_family(db_path: Path) -> FamilyIndex:
    return FamilyIndex(
        {},
        db_path=db_path,
        entries=0,
        relations=0,
        alias_duplicate_edges=0,
        skipped_missing_endpoint=0,
    )


def question(qid: str, gt_refs: list[str] | None, *, qtype: str = "basic", judging: str = "machine", expect_action: str = "A0") -> dict:
    return {
        "id": qid,
        "type": qtype,
        "judging": judging,
        "expect_action": expect_action,
        "expect_refs": gt_refs or [],
        "question": qid,
        "gold_answer": qid,
        "split": "valid",
    }


def result(
    qid: str,
    *,
    answer: str = "answer",
    citations: list[str] | None = None,
    evidence: list[str] | None = None,
    facts: list[dict] | None = None,
    correct: int | None = 1,
    action: str = "A0",
    metrics: dict | None = None,
) -> dict:
    row = {
        "qid": qid,
        "answer": answer,
        "action": action,
        "citations": [
            {"source_ref": ref, "domain": "docs", "resolve": "resolved"}
            for ref in (citations or [])
        ],
    }
    if evidence is not None:
        row["evidence_refs"] = evidence
    if facts is not None:
        row["judge"] = {
            "correct": correct,
            "error": "",
            "facts": facts,
        }
    if metrics is not None:
        row["metrics"] = metrics
    return row


class RefAndFamilyTests(unittest.TestCase):
    def test_strict_ref_match_semantics(self) -> None:
        self.assertEqual(strict_ref_match("a.md#x~0", "a.md#x~0"), (True, "exact"))
        self.assertEqual(strict_ref_match("a.md", "a.md#x~0"), (True, "strict_doc"))
        self.assertEqual(strict_ref_match("a.md#x~0", "a.md#x~1"), (True, "strict_anchor_base"))
        self.assertEqual(strict_ref_match("a.md#~0", "a.md#~1"), (False, "none"))
        self.assertEqual(strict_ref_match("a.md#x~0", "a.md#y~0"), (False, "none"))
        self.assertEqual(strict_ref_match("a.md", "A.md#x~0"), (False, "none"))

    def test_family_loader_alias_duplicate_only_and_readonly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            make_family_db(db_path)
            before = sha256_file(db_path)
            family = load_family(db_path)
            self.assertEqual(family.roots["docs/alias.md"], "docs/alias.md")
            self.assertEqual(family.roots["docs/canonical.md"], "docs/alias.md")
            self.assertEqual(family.roots["docs/duplicate.md"], "docs/alias.md")
            self.assertEqual(family.alias_duplicate_edges, 3)
            self.assertEqual(family.skipped_missing_endpoint, 1)
            self.assertEqual(family.component_count, 1)
            self.assertTrue(family.match("docs/alias.md#x~0", "docs/canonical.md#y~9").matched)
            self.assertEqual(family.match("docs/alias.md", "docs/canonical.md").mode, "family")
            self.assertFalse(family.match("docs/conflict.md", "docs/current.md").matched)
            self.assertFalse(family.match("docs/old.md", "docs/current.md").matched)
            self.assertNotIn("docs/current.md", family.roots)
            self.assertEqual(sha256_file(db_path), before)

    def test_family_anchor_strict_precedes_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            db_path.write_bytes(b"")
            family = FamilyIndex(
                {"docs/alias.md": "docs/alias.md", "docs/canonical.md": "docs/alias.md"},
                db_path=db_path,
                entries=2,
                relations=1,
                alias_duplicate_edges=1,
                skipped_missing_endpoint=0,
            )
            self.assertEqual(
                family.match("docs/alias.md#sec~0", "docs/canonical.md#other~9").mode,
                "family",
            )
            self.assertEqual(
                family.match("a.md#sec~0", "a.md#sec~1").mode,
                "strict_anchor_base",
            )
            self.assertFalse(family.match("a.md#~0", "a.md#~1").matched)

    def test_concurrent_readonly_family_loads(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            make_family_db(db_path)
            before = sha256_file(db_path)
            with ThreadPoolExecutor(max_workers=8) as executor:
                families = list(executor.map(lambda _: load_family(db_path), range(16)))
            self.assertTrue(all(item.roots == families[0].roots for item in families))
            self.assertEqual(sha256_file(db_path), before)

    def test_corrupt_family_db_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            db_path = Path(temporary) / "bench.db"
            db_path.write_text("not sqlite", encoding="utf-8")
            with self.assertRaises(EvaluationError):
                load_family(db_path)


class B1Tests(unittest.TestCase):
    def test_extraction_uses_answer_not_selected_evidence(self) -> None:
        known = ["docs/current.md", "docs/stale.md"]
        answer = (
            "当前结论 [docs/current.md#当前章节~0]。"
            "credit_notes: docs\\stale.md#旧版~1；未知 [docs/unknown.md#x~0]。"
        )
        citations = extract_known_citations(answer, known)
        self.assertEqual([item["source_ref"] for item in citations], ["docs/current.md", "docs/stale.md"])
        self.assertTrue(citations[0]["bracketed"])
        self.assertEqual(citations[0]["occurrences"][0]["observed_ref"], "docs/current.md#当前章节~0")
        self.assertEqual(len(citations[1]["occurrences"]), 1)

    def test_warning_scan_ignores_domain_words_and_negated_caveats(self) -> None:
        known = ["docs/stale.md"]
        answer = (
            "[docs/stale.md#历史记录~0] 历史消息接口正常。"
            "存疑点：无。无时效风险。不构成冲突。"
        )
        cleaned = strip_reference_noise(answer, known)
        self.assertEqual([term for term, pattern in warning_patterns() if pattern.search(cleaned)], [])
        warned = strip_reference_noise(answer + " 旧版文档待确认。", known)
        terms = [term for term, pattern in warning_patterns() if pattern.search(warned)]
        self.assertIn("旧版", terms)
        self.assertIn("待确认", terms)

    def test_b1_metrics_selected_evidence_and_205_na(self) -> None:
        questions = {
            "q1": {
                "id": "q1",
                "type": "current",
                "question": "q1",
                "gold_answer": "q1",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q2": {
                "id": "q2",
                "type": "current",
                "question": "q2",
                "gold_answer": "q2",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q3": {
                "id": "q3",
                "type": "legacy",
                "question": "q3",
                "gold_answer": "q3",
                "gov": {
                    "intent": "legacy",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q4": {
                "id": "q4",
                "type": "legacy",
                "question": "q4",
                "gold_answer": "q4",
                "gov": {
                    "intent": "legacy",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
        }
        results = {
            "q1": {"id": "q1", "action": "A0", "answer": "当前 [docs/current.md#x~0]", "evidence_refs": []},
            # Selected current evidence must not rescue a missing in-answer current citation.
            "q2": {
                "id": "q2",
                "action": "A0",
                "answer": "结论 busy_timeout=5000，旧版配置 [docs/old.md#旧版~0]",
                "evidence_refs": ["docs/current.md#x~0"],
            },
            "q3": {
                "id": "q3",
                "action": "A0",
                "answer": "旧版 [docs/old.md#x~0]；当前 [docs/current.md#x~0]",
                "evidence_refs": [],
            },
            "q4": {"id": "q4", "action": "A0", "answer": "当前 [docs/current.md#x~0]", "evidence_refs": []},
        }
        baseline = {"b1": {"id": "b1"}, "b2": {"id": "b2"}}
        summary, rows, unlabeled = evaluate_b1(
            questions,
            results,
            baseline,
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        self.assertEqual((summary["metrics"]["current_claim_supported"]["num"], summary["metrics"]["current_claim_supported"]["den"]), (1, 2))
        self.assertEqual((summary["metrics"]["false_current_claim"]["num"], summary["metrics"]["false_current_claim"]["den"]), (1, 2))
        self.assertEqual((summary["metrics"]["legacy_bilateral"]["num"], summary["metrics"]["legacy_bilateral"]["den"]), (1, 2))
        self.assertEqual((summary["metrics"]["stale_warning_present"]["num"], summary["metrics"]["stale_warning_present"]["den"]), (2, 2))
        q2 = next(row for row in rows if row["qid"] == "q2")
        self.assertTrue(q2["current_conclusion_proxy"])
        self.assertTrue(q2["false_current_claim"])
        self.assertEqual(q2["selected_current_not_cited_auxiliary"], ["docs/current.md"])
        self.assertEqual(len(unlabeled), 2)
        self.assertTrue(all(row["status"] == "N/A" for row in unlabeled))


class B2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db_path = Path(self.temporary.name) / "bench.db"
        self.db_path.write_bytes(b"")
        self.family = empty_family(self.db_path)

    def evaluate(self, questions: dict, results: dict):
        return evaluate_b2_arm(
            "ModeA",
            questions,
            results,
            self.family,
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_questions=None,
        )

    def test_fact_and_question_status_aggregation(self) -> None:
        questions = {
            "fully": question("fully", ["a.md"]),
            "partial": question("partial", ["a.md"]),
            "unsupported": question("unsupported", ["a.md"]),
            "nogt": question("nogt", None),
            "nojudge": question("nojudge", ["a.md"]),
            "empty": question("empty", ["a.md"]),
            "invalid": question("invalid", ["a.md"]),
        }
        results = {
            "fully": result("fully", citations=["a.md#x~0"], facts=[{"fact": "f", "verdict": 1}]),
            "partial": result("partial", citations=["a.md#x~0"], facts=[{"fact": "f1", "verdict": 1}, {"fact": "f2", "verdict": 0}]),
            "unsupported": result("unsupported", citations=["b.md"], facts=[{"fact": "f", "verdict": 1}]),
            "nogt": result("nogt", citations=["a.md"], facts=[{"fact": "f", "verdict": 1}]),
            "nojudge": result("nojudge", citations=["a.md"]),
            "empty": result("empty", citations=["a.md"], facts=[]),
            "invalid": result("invalid", citations=["a.md"], facts=[{"fact": "f", "verdict": 2}]),
        }
        summary, question_rows, fact_rows = self.evaluate(questions, results)
        self.assertEqual(
            summary["question_status"]["counts"],
            {"fully_supported": 1, "partially_supported": 1, "unsupported": 1, "unjudgeable": 4},
        )
        self.assertEqual(
            summary["fact_status"]["counts"],
            {"supported": 2, "unsupported_citation": 1, "contradicted": 1, "unjudgeable": 2},
        )
        self.assertEqual(len(question_rows), 7)
        self.assertEqual(len(fact_rows), 6)
        self.assertIsNone(summary["question_status"]["rates_judgeable_questions"]["unjudgeable"])
        nojudge = next(row for row in question_rows if row["qid"] == "nojudge")
        self.assertIn("missing_judge", nojudge["unjudgeable_reasons"])

    def test_b5_requires_known_gt_presence_citation_and_judge_error(self) -> None:
        questions = {qid: question(qid, ["a.md"]) for qid in ("b5", "judge_ok", "absent", "not_cited", "unknown", "nojudge")}
        results = {
            "b5": result("b5", citations=["a.md#x~0"], evidence=["a.md#x~0"], facts=[{"fact": "f", "verdict": 0}], correct=0),
            "judge_ok": result("judge_ok", citations=["a.md#x~0"], evidence=["a.md#x~0"], facts=[{"fact": "f", "verdict": 1}], correct=1),
            "absent": result("absent", citations=["a.md#x~0"], evidence=["b.md"], facts=[{"fact": "f", "verdict": 0}], correct=0),
            "not_cited": result("not_cited", citations=["b.md"], evidence=["a.md#x~0"], facts=[{"fact": "f", "verdict": 0}], correct=0),
            "unknown": result("unknown", citations=["a.md#x~0"], facts=[{"fact": "f", "verdict": 0}], correct=0),
            "nojudge": result("nojudge", citations=["a.md#x~0"], evidence=["a.md#x~0"]),
        }
        summary, rows, _ = self.evaluate(questions, results)
        by_qid = {row["qid"]: row for row in rows}
        self.assertTrue(by_qid["b5"]["b5"])
        self.assertFalse(by_qid["judge_ok"]["b5"])
        self.assertFalse(by_qid["absent"]["b5"])
        self.assertFalse(by_qid["not_cited"]["b5"])
        self.assertIsNone(by_qid["unknown"]["gt_present"])
        self.assertIsNone(by_qid["unknown"]["b5"])
        self.assertIsNone(by_qid["nojudge"]["b5"])
        self.assertEqual(summary["gt_flow"]["b5"], 1)
        self.assertEqual(summary["gt_flow"]["b5_denominator"], 2)

    def test_ref_hit_and_ref_strict_recompute_constrained_subset(self) -> None:
        questions = {
            "constrained": question("constrained", ["a.md"], qtype="constrained"),
            "basic": question("basic", ["a.md"], qtype="basic"),
            "rubric": question("rubric", ["a.md"], qtype="basic", judging="rubric"),
        }
        results = {
            "constrained": result(
                "constrained",
                citations=["a.md#x~0", "b.md#x~0"],
                facts=[{"fact": "f", "verdict": 1}],
                metrics={"ref_applicable": True, "ref_hit": True, "ref_strict": False},
            ),
            "basic": result(
                "basic",
                citations=["a.md#x~0", "b.md#x~0"],
                facts=[{"fact": "f", "verdict": 1}],
                metrics={"ref_applicable": True, "ref_hit": True, "ref_strict": True},
            ),
            "rubric": result("rubric", citations=["a.md#x~0"], facts=[{"fact": "f", "verdict": 1}]),
        }
        summary, rows, _ = self.evaluate(questions, results)
        by_qid = {row["qid"]: row for row in rows}
        self.assertTrue(by_qid["constrained"]["recomputed_ref_hit"])
        self.assertFalse(by_qid["constrained"]["recomputed_ref_strict"])
        self.assertTrue(by_qid["constrained"]["ref_hit_matches_archived"])
        self.assertTrue(by_qid["constrained"]["ref_strict_matches_archived"])
        self.assertTrue(by_qid["basic"]["recomputed_ref_strict"])
        self.assertIsNone(by_qid["rubric"]["recomputed_ref_hit"])
        self.assertEqual(summary["metrics_cross_check"]["ref_hit_mismatches"], 0)
        self.assertEqual(summary["metrics_cross_check"]["ref_strict_mismatches"], 0)


class F1WarningVocabularyTests(unittest.TestCase):
    """F1: bare 冲突 must be a warning term; negated forms must stay protected."""

    def test_bare_conflict_term_is_detected(self) -> None:
        rules = warning_patterns()
        terms = [
            term
            for term, pattern in rules
            if pattern.search("检测到规则冲突，请确认以哪条为准")
        ]
        self.assertIn("冲突", terms)

    def test_bare_conflict_term_does_not_double_count_longer_variants(self) -> None:
        rules = warning_patterns()
        terms = matched_warning_terms("文档冲突／待核实", rules)
        self.assertIn("文档冲突", terms)
        self.assertNotIn("冲突", terms)

    def test_negated_conflict_statements_are_not_warnings(self) -> None:
        rules = warning_patterns()
        for phrase in (
            "不构成冲突",
            "无冲突",
            "不存在冲突",
            "未发现冲突",
            "没有冲突",
            "无文档冲突",
        ):
            cleaned = strip_reference_noise(phrase, [])
            self.assertEqual(matched_warning_terms(cleaned, rules), [], phrase)

    def test_stale_warning_term_vocabulary_is_exposed(self) -> None:
        from common import WARNING_TERMS

        self.assertIn("冲突", WARNING_TERMS)
        self.assertIn("存在冲突", WARNING_TERMS)
        self.assertIn("文档冲突", WARNING_TERMS)


class F2ActionExemptionTests(unittest.TestCase):
    """F2: stale-warning requirement is bucketed by observed action."""

    def build(self):
        questions = {
            "q_a0_warned": {
                "id": "q_a0_warned",
                "type": "current",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q_a3_conflict": {
                "id": "q_a3_conflict",
                "type": "conflict",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "conflict",
                    "current_doc_available": False,
                    "current_doc_refs": [],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q_a4_abstain": {
                "id": "q_a4_abstain",
                "type": "abstain",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "abstain",
                    "current_doc_available": False,
                    "current_doc_refs": [],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
            "q_a0_missing": {
                "id": "q_a0_missing",
                "type": "current",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": ["docs/old.md"],
                },
            },
        }
        results = {
            "q_a0_warned": {
                "id": "q_a0_warned",
                "action": "A0",
                "answer": "旧版 [docs/old.md#x~0] 已待确认。",
                "evidence_refs": [],
            },
            "q_a3_conflict": {
                "id": "q_a3_conflict",
                "action": "A3",
                "answer": "检测到规则冲突，请确认以哪条为准。[docs/old.md#x~0]",
                "evidence_refs": [],
            },
            "q_a4_abstain": {
                "id": "q_a4_abstain",
                "action": "A4",
                "answer": "证据不足，不予作答。[docs/old.md#x~0]",
                "evidence_refs": [],
            },
            "q_a0_missing": {
                "id": "q_a0_missing",
                "action": "A0",
                "answer": "结论正常。[docs/old.md#x~0]",
                "evidence_refs": [],
            },
        }
        return questions, results

    def test_a3_and_a4_are_not_required_to_warn(self) -> None:
        questions, results = self.build()
        summary, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        by_qid = {row["qid"]: row for row in rows}
        # A3/A4 rows are N/A: they must not be counted as missing warnings.
        self.assertIsNone(by_qid["q_a3_conflict"]["stale_warning_present"])
        self.assertIsNone(by_qid["q_a4_abstain"]["stale_warning_present"])
        self.assertEqual(
            by_qid["q_a3_conflict"]["stale_warning_applicability"],
            "not_applicable_action_A3",
        )
        self.assertEqual(
            by_qid["q_a4_abstain"]["stale_warning_applicability"],
            "not_applicable_action_A4",
        )
        # A0 rows stay applicable.
        self.assertTrue(by_qid["q_a0_warned"]["stale_warning_present"])
        self.assertFalse(by_qid["q_a0_missing"]["stale_warning_present"])

        metric = summary["metrics"]["stale_warning_present"]
        self.assertEqual((metric["num"], metric["den"]), (1, 2))
        coverage = summary["stale_warning_coverage"]
        self.assertEqual(coverage["applicable_denominator"], 2)
        self.assertEqual(coverage["not_applicable"], 2)
        self.assertEqual(
            coverage["not_applicable_qids"], ["q_a3_conflict", "q_a4_abstain"]
        )
        self.assertEqual(coverage["by_action"]["A3"]["not_applicable"], 1)
        self.assertEqual(coverage["by_action"]["A4"]["not_applicable"], 1)
        self.assertEqual(coverage["by_action"]["A0"]["applicable"], 2)
        self.assertEqual(coverage["by_action"]["A0"]["with_warning"], 1)
        # Exempted rows are not failures.
        self.assertEqual(summary["failures"]["stale_warning_present"], ["q_a0_missing"])

    def test_a3_conflict_answer_still_records_its_warning_term(self) -> None:
        questions, results = self.build()
        _, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        qid = next(row for row in rows if row["qid"] == "q_a3_conflict")
        self.assertIn("冲突", qid["warning_terms"])


class F3LegacyBucketTests(unittest.TestCase):
    """F3: archived legacy B5 semantics must be recomputed and kept separate."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db_path = Path(self.temporary.name) / "bench.db"
        make_family_db(self.db_path)
        self.family = load_family(self.db_path)

    def test_legacy_routing_bucket_matches_archived_priority(self) -> None:
        self.assertEqual(legacy_routing_bucket("A0", "A0"), "route_ok")
        self.assertEqual(legacy_routing_bucket("A1", "A0"), "route_ok")
        self.assertEqual(legacy_routing_bucket("A2", "A0"), "route_should_ask")
        self.assertEqual(legacy_routing_bucket("A3", "A0"), "route_should_ask")
        self.assertEqual(legacy_routing_bucket("A4", "A0"), "route_overanswer")
        self.assertEqual(legacy_routing_bucket("A0", "A3"), "route_overcautious")
        self.assertEqual(legacy_routing_bucket("A2", "A3"), "route_wrong_grade")

    def test_archived_and_family_aware_buckets_are_reported_separately(self) -> None:
        questions = {
            # routing priority: expected A2 but answered A0 -> not a legacy B5.
            "route": question(
                "route", ["docs/canonical.md"], expect_action="A2"
            ),
            # family matching: alias of the GT document -> legacy path-level
            # matching misses it, the family-aware view hits it.
            "family": question("family", ["docs/canonical.md"]),
        }
        results = {
            "route": result(
                "route",
                citations=["docs/canonical.md#x~0"],
                evidence=["docs/canonical.md#x~0"],
                facts=[{"fact": "f", "verdict": 0}],
                correct=0,
            ),
            "family": result(
                "family",
                citations=["docs/alias.md#x~0"],
                evidence=["docs/canonical.md#x~0"],
                facts=[{"fact": "f", "verdict": 0}],
                correct=0,
            ),
        }
        summary, rows, _ = evaluate_b2_arm(
            "ModeA",
            questions,
            results,
            self.family,
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_questions=None,
        )
        by_qid = {row["qid"]: row for row in rows}
        self.assertEqual(by_qid["route"]["legacy_route_bucket"], "route_should_ask")
        self.assertFalse(by_qid["route"]["legacy_b5_archived_semantics"])
        self.assertTrue(by_qid["route"]["b5_legacy_bucket"])
        self.assertFalse(by_qid["family"]["legacy_path_gt_cited"])
        self.assertFalse(by_qid["family"]["legacy_b5_archived_semantics"])
        self.assertTrue(by_qid["family"]["b5_legacy_bucket"])

        compat = summary["gt_flow"]["b5_legacy_compat"]
        self.assertEqual(compat["archived_legacy_bucket"]["count"], 43)
        self.assertEqual(compat["recomputed_archived_semantics"]["count"], 0)
        self.assertEqual(compat["recomputed_family_aware_a0_bucket"]["count"], 2)
        delta = compat["delta_decomposition"]
        self.assertEqual(delta["archived_legacy_semantics"], 0)
        self.assertEqual(delta["plus_route_priority_gate_removed"], 1)
        self.assertEqual(delta["plus_family_matching_applied"], 2)
        self.assertEqual(delta["plus_gt_presence_required"], 2)
        self.assertEqual(delta["delta_route_priority"], 1)
        self.assertEqual(delta["delta_family_matching"], 1)
        # The archived 43/41 and the family-aware count must never be conflated.
        self.assertNotEqual(
            compat["archived_legacy_bucket"]["count"],
            compat["recomputed_family_aware_a0_bucket"]["count"],
        )
        self.assertIn("不可互换", compat["do_not_conflate"])


class F4AnchorStrippingTests(unittest.TestCase):
    """F4: anchor stripping must cover non-bracket reference formats."""

    KNOWN = ["docs/stale.md"]

    def cleaned(self, answer: str) -> str:
        return strip_reference_noise(answer, self.KNOWN)

    def test_bracket_backtick_paren_and_bare_formats_are_stripped(self) -> None:
        for answer in (
            "[docs/stale.md#历史版本~0] 该结论已过时。",
            "`docs/stale.md#历史版本~0` 该结论已过时。",
            "（docs/stale.md#历史版本~0）该结论已过时。",
            "(docs/stale.md#历史版本~0) 该结论已过时。",
            "见 docs/stale.md#历史版本~0 ，该结论已过时。",
        ):
            cleaned = self.cleaned(answer)
            self.assertNotIn("历史版本", cleaned, answer)
            self.assertEqual(
                matched_warning_terms(cleaned, warning_patterns()), ["过时"], answer
            )

    def test_anchor_with_backticks_inside_is_stripped(self) -> None:
        answer = "依据 [docs/stale.md#6.2.5 核心消息历史表（`messages`）~36] 结论已过时。"
        cleaned = self.cleaned(answer)
        self.assertNotIn("核心消息历史表", cleaned)
        self.assertNotIn("messages", cleaned)
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), ["过时"])

    def test_plain_anchor_without_index_is_stripped(self) -> None:
        cleaned = self.cleaned("见 docs/stale.md#历史版本 该结论已过时。")
        self.assertNotIn("历史版本", cleaned)
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), ["过时"])

    def test_anchor_text_does_not_create_false_warning(self) -> None:
        # A stale-looking anchor title must not be read as a stale warning.
        cleaned = self.cleaned("[docs/stale.md#旧版章节~2]")
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), [])


class F5BothSemanticsTests(unittest.TestCase):
    """F5: a document listed as current *and* stale counts on both sides."""

    def test_both_document_is_counted_on_current_and_stale_sides(self) -> None:
        questions = {
            "q_both": {
                "id": "q_both",
                "type": "legacy",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "legacy",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/both.md"],
                    "stale_doc_refs": ["docs/both.md"],
                },
            },
            "q_current": {
                "id": "q_current",
                "type": "current",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/both.md"],
                    "stale_doc_refs": [],
                },
            },
        }
        results = {
            "q_both": {
                "id": "q_both",
                "action": "A0",
                "answer": "依据 [docs/both.md#x~0] 旧版口径已待确认。",
                "evidence_refs": [],
            },
            "q_current": {
                "id": "q_current",
                "action": "A0",
                "answer": "依据 [docs/both.md#x~0] 旧版口径已待确认。",
                "evidence_refs": [],
            },
        }
        summary, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        by_qid = {row["qid"]: row for row in rows}
        both = by_qid["q_both"]
        self.assertEqual(both["cited_both_refs"], ["docs/both.md"])
        self.assertEqual(both["cited_current_refs"], ["docs/both.md"])
        self.assertEqual(both["cited_stale_refs"], ["docs/both.md"])
        self.assertEqual(
            [citation["classification"] for citation in both["citations"]],
            ["both"],
        )
        # "both" counts on the legacy bilateral metric.
        self.assertTrue(both["legacy_bilateral"])
        # "both" also makes the stale-warning requirement applicable.
        self.assertTrue(both["stale_warning_applicable"])
        self.assertTrue(both["stale_warning_present"])
        # current-intent question: the both document supports the current claim.
        self.assertTrue(by_qid["q_current"]["current_claim_supported"])
        self.assertFalse(by_qid["q_current"]["false_current_claim"])
        self.assertEqual(
            summary["citation_extraction"]["both_classified_instances"], 1
        )


class F6SubstantiveAnswerTests(unittest.TestCase):
    """F6: only a whole-answer failure message counts as a placeholder."""

    def test_failure_placeholders_are_detected(self) -> None:
        for text in (
            "（生成失败：LLM 不可达）",
            "（生成失败：prompt 版本非法）",
            "生成失败：LLM 不可达",
            "请求失败",
            "连接超时",
            "timeout",
            "LLM 不可达",
            "请稍后重试",
            "稍后再试",
        ):
            self.assertTrue(is_failure_placeholder(text), text)

    def test_answers_merely_mentioning_failure_words_are_substantive(self) -> None:
        for text in (
            "结论：请求失败时会自动重试三次，不影响主流程。",
            "该接口在超时后返回 500 并触发重试。",
            "失败重试机制已在文档中说明。",
            "超时时间配置为 busy_timeout=5000。",
            "结论：当前 retry 策略为指数退避。",
        ):
            self.assertFalse(is_failure_placeholder(text), text)

    def test_empty_answer_is_not_a_placeholder_and_not_substantive(self) -> None:
        # An empty answer is not a failure placeholder, but it is also not a
        # substantive answer: it must not count as "a current conclusion".
        self.assertFalse(is_failure_placeholder(""))
        self.assertFalse(is_failure_placeholder("   "))
        questions = {
            "q": {
                "id": "q",
                "type": "current",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": [],
                },
            }
        }
        results = {"q": {"id": "q", "action": "A0", "answer": "   ", "evidence_refs": []}}
        _, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        self.assertFalse(rows[0]["current_conclusion_proxy"])

    def test_failure_placeholder_does_not_count_as_current_conclusion(self) -> None:
        questions = {
            "q": {
                "id": "q",
                "type": "current",
                "question": "q",
                "gold_answer": "q",
                "gov": {
                    "intent": "current",
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "stale_doc_refs": [],
                },
            }
        }
        results = {
            "q": {
                "id": "q",
                "action": "A0",
                "answer": "（生成失败：LLM 不可达）",
                "evidence_refs": [],
            }
        }
        summary, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )
        row = rows[0]
        self.assertFalse(row["current_conclusion_proxy"])
        self.assertFalse(row["false_current_claim"])
        self.assertEqual(summary["metrics"]["false_current_claim"]["num"], 0)


class F7CitationAccountingTests(unittest.TestCase):
    """F7: answer-text source_refs are merged with the structured citations."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db_path = Path(self.temporary.name) / "bench.db"
        self.db_path.write_bytes(b"")
        self.family = empty_family(self.db_path)

    def evaluate(self, questions: dict, results: dict):
        return evaluate_b2_arm(
            "ModeA",
            questions,
            results,
            self.family,
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_questions=None,
        )

    def test_answer_text_ref_is_merged_into_the_citation_ledger(self) -> None:
        questions = {"q": question("q", ["a.md"])}
        results = {
            "q": result(
                "q",
                answer="依据 a.md#Section~1 的说明，回答如下。",
                citations=["b.md#x~0"],
                evidence=["a.md#Section~1"],
                facts=[{"fact": "f", "verdict": 1}],
            )
        }
        summary, rows, fact_rows = self.evaluate(questions, results)
        row = rows[0]
        self.assertEqual(row["answer_text_refs"], ["a.md#Section~1"])
        self.assertIn("a.md#Section~1", row["merged_citation_refs"])
        self.assertIn("b.md#x~0", row["merged_citation_refs"])
        self.assertTrue(row["gt_cited"])
        self.assertFalse(row["gt_cited_structured_only"])
        self.assertEqual(fact_rows[0]["status"], "supported")
        self.assertEqual(summary["coverage"]["rows_with_answer_text_refs"], 1)
        self.assertEqual(summary["coverage"]["rows_where_merged_gt_cited_differs"], 1)
        origins = {item["origin"] for item in row["merged_citations"]}
        self.assertEqual(origins, {"structured_citations", "answer_text"})

    def test_answer_text_ref_outside_gt_does_not_create_support(self) -> None:
        questions = {"q": question("q", ["a.md"])}
        results = {
            "q": result(
                "q",
                answer="另见 b.md#Other~0 的旁证。",
                citations=["b.md#Other~0"],
                evidence=["b.md#Other~0"],
                facts=[{"fact": "f", "verdict": 1}],
            )
        }
        _, rows, fact_rows = self.evaluate(questions, results)
        row = rows[0]
        self.assertFalse(row["gt_cited"])
        self.assertEqual(fact_rows[0]["status"], "unsupported_citation")

    def test_structured_only_view_is_kept_for_cross_check(self) -> None:
        questions = {"q": question("q", ["a.md"])}
        results = {
            "q": result(
                "q",
                answer="依据 a.md#Section~1 的说明。",
                citations=["a.md#Section~1"],
                evidence=["a.md#Section~1"],
                facts=[{"fact": "f", "verdict": 1}],
                metrics={"ref_applicable": True, "ref_hit": True, "ref_strict": True},
            )
        }
        summary, rows, _ = self.evaluate(questions, results)
        row = rows[0]
        self.assertTrue(row["gt_cited"])
        self.assertTrue(row["gt_cited_structured_only"])
        self.assertTrue(row["recomputed_ref_hit"])
        self.assertTrue(row["recomputed_ref_hit_merged"])
        self.assertEqual(summary["metrics_cross_check"]["ref_hit_mismatches"], 0)


class KnownRefExtractorTests(unittest.TestCase):
    def test_longest_path_wins_and_anchors_are_captured(self) -> None:
        extractor = KnownRefExtractor(["docs/a.md", "docs/a.md/b.md"])
        occurrences = extractor.occurrences("见 docs/a.md/b.md#Anchor~3 与 docs/a.md#X~1")
        self.assertEqual(
            [item["source_ref"] for item in occurrences],
            ["docs/a.md/b.md", "docs/a.md"],
        )
        self.assertEqual(occurrences[0]["observed_ref"], "docs/a.md/b.md#Anchor~3")
        self.assertEqual(occurrences[1]["observed_ref"], "docs/a.md#X~1")

    def test_backslash_paths_are_normalized(self) -> None:
        extractor = KnownRefExtractor(["docs/a.md"])
        occurrences = extractor.occurrences("引用 docs\\a.md#X~1")
        self.assertEqual(len(occurrences), 1)
        self.assertEqual(occurrences[0]["observed_ref"], "docs/a.md#X~1")

    def test_unknown_paths_are_ignored(self) -> None:
        extractor = KnownRefExtractor(["docs/a.md"])
        self.assertEqual(extractor.occurrences("见 docs/other.md#X~1"), [])


class CliAndPersistenceTests(unittest.TestCase):
    def test_cli_end_to_end_reopen_and_byte_reproducibility(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            family_db = root / "bench.db"
            make_family_db(family_db)
            gov_questions = [
                {
                    "id": "g1",
                    "type": "current",
                    "question": "g1",
                    "gold_answer": "g1",
                    "gov": {"intent": "current", "current_doc_available": True, "current_doc_refs": ["docs/current.md"], "stale_doc_refs": ["docs/old.md"]},
                },
                {
                    "id": "g2",
                    "type": "legacy",
                    "question": "g2",
                    "gold_answer": "g2",
                    "gov": {"intent": "legacy", "current_doc_available": True, "current_doc_refs": ["docs/current.md"], "stale_doc_refs": ["docs/old.md"]},
                },
            ]
            gov_results = [
                {"id": "g1", "action": "A0", "answer": "当前 [docs/current.md#x~0]", "evidence_refs": []},
                {"id": "g2", "action": "A0", "answer": "旧版 [docs/old.md#x~0]；当前 [docs/current.md#x~0]", "evidence_refs": []},
            ]
            baseline_questions = [question("b1", ["docs/canonical.md"]), question("b2", None, judging="rubric")]
            mode_results = [
                result(
                    "b1",
                    answer="fact [docs/alias.md#x~0]",
                    citations=["docs/alias.md#x~0"],
                    evidence=["docs/alias.md#x~0"],
                    facts=[{"fact": "f", "verdict": 1, "reason": "ok"}],
                    metrics={"ref_applicable": True, "ref_hit": True, "ref_strict": True},
                ),
                result("b2", answer="no gt", citations=[], evidence=[], facts=[{"fact": "f", "verdict": 1}]),
            ]
            paths = {
                "gov_questions": root / "gov-questions.jsonl",
                "gov_results": root / "gov-results.jsonl",
                "baseline_questions": root / "baseline-questions.jsonl",
                "mode_a": root / "mode-a.jsonl",
                "mode_b": root / "mode-b.jsonl",
            }
            write_jsonl(paths["gov_questions"], gov_questions)
            write_jsonl(paths["gov_results"], gov_results)
            write_jsonl(paths["baseline_questions"], baseline_questions)
            write_jsonl(paths["mode_a"], mode_results)
            write_jsonl(paths["mode_b"], mode_results)
            input_files = [*paths.values(), family_db]
            before = {path: sha256_file(path) for path in input_files}
            output = root / "out"
            command = [
                sys.executable,
                "-B",
                str(ANALYSIS_DIR / "evaluate.py"),
                "--gov-questions", str(paths["gov_questions"]),
                "--gov-results", str(paths["gov_results"]),
                "--baseline-questions", str(paths["baseline_questions"]),
                "--mode-a", str(paths["mode_a"]),
                "--mode-b", str(paths["mode_b"]),
                "--family-db", str(family_db),
                "--output-dir", str(output),
                "--expected-gov-questions", "2",
                "--expected-baseline-questions", "2",
                "--generated-at", "2026-01-01T00:00:00Z",
            ]
            first = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(first.stderr, "")
            self.assertEqual(len(first.stdout.splitlines()), 1)
            self.assertEqual(json.loads(first.stdout)["status"], "ok")
            self.assertEqual(len(list(output.iterdir())), 20)
            self.assertEqual({path: sha256_file(path) for path in input_files}, before)

            # Reopen every artifact and verify row-level persistence.
            b1_rows = json.loads((output / "b1-per-question.json").read_text(encoding="utf-8"))
            b2_rows = json.loads((output / "b2-ModeA-per-question.json").read_text(encoding="utf-8"))
            unlabeled = json.loads((output / "b1-unlabeled-205.json").read_text(encoding="utf-8"))
            self.assertEqual(len(b1_rows), 2)
            self.assertEqual(len(b2_rows), 2)
            self.assertEqual(len(unlabeled), 2)
            self.assertEqual(b2_rows[0]["status"], "fully_supported")
            self.assertEqual(b2_rows[1]["status"], "unjudgeable")
            with (output / "b2-ModeA-facts.csv").open(encoding="utf-8", newline="") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 2)

            artifact_hashes = {path.name: sha256_file(path) for path in output.iterdir()}
            second = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(artifact_hashes, {path.name: sha256_file(path) for path in output.iterdir()})
            self.assertFalse(list(output.glob("*.tmp")))

    def test_cli_refuses_to_overwrite_an_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            protected = root / "b1-summary.json"
            protected.write_text("{}", encoding="utf-8")
            command = [
                sys.executable,
                "-B",
                str(ANALYSIS_DIR / "evaluate.py"),
                "--gov-questions", str(protected),
                "--output-dir", str(root),
            ]
            completed = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(completed.returncode, 2)
            self.assertEqual(completed.stdout, "")
            self.assertEqual(len(completed.stderr.splitlines()), 1)
            self.assertEqual(json.loads(completed.stderr)["status"], "error")
            self.assertIn("refusing to overwrite input", completed.stderr)

    def test_timestamp_requires_timezone(self) -> None:
        with self.assertRaises(EvaluationError):
            normalize_timestamp("2026-01-01T00:00:00")
        self.assertEqual(normalize_timestamp("2026-01-01T08:00:00+08:00"), "2026-01-01T00:00:00Z")

    def test_atomic_json_write_leaves_no_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "report.json"
            write_json(path, {"ok": True})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"ok": True})
            self.assertEqual(list(Path(temporary).iterdir()), [path])


class R1NegationGuardTests(unittest.TestCase):
    """R1: the negation guard must not swallow "无法确认" style warnings."""

    @staticmethod
    def terms(text: str) -> list[str]:
        cleaned = strip_reference_noise(text, [])
        return matched_warning_terms(cleaned, warning_patterns())

    def test_unconfirmed_conflict_phrases_keep_the_uncertainty_warning(self) -> None:
        for phrase in (
            "无法确认有冲突。",
            "无法确认两者的冲突。",
            "无法确认两者存在区块划分冲突。",
            "无法确认是否存在冲突。",
        ):
            self.assertIn("无法确认", self.terms(phrase), phrase)
        # The conflict word is no longer swallowed by the denial either.
        self.assertIn("冲突", self.terms("无法确认有冲突。"))

    def test_negated_conflict_statements_remain_protected(self) -> None:
        for phrase in (
            "不构成冲突。",
            "无冲突。",
            "不存在冲突。",
            "未发现冲突。",
            "没有冲突。",
            "无文档冲突。",
            "未见冲突。",
        ):
            self.assertEqual(self.terms(phrase), [], phrase)

    def test_negation_scope_keeps_the_uncertainty_term(self) -> None:
        # R1: the denial guard must not swallow an uncertainty warning that is
        # the predicate of the statement ("不存在无法确认有冲突" — "there is no
        # 'cannot confirm there is a conflict'").  Review S2 narrows the rule
        # to the attributive reading; see S2NestedNegationTests.
        cleaned = strip_reference_noise("不存在无法确认有冲突。", [])
        self.assertIn("无法确认", cleaned)
        self.assertIn("无法确认", matched_warning_terms(cleaned, warning_patterns()))

    def test_uncertainty_vocabulary_is_exposed(self) -> None:
        from common import UNCERTAINTY_WARNING_TERMS

        for term in ("无法确认", "不能确认", "未能确认", "不可确认", "无法确定"):
            self.assertIn(term, UNCERTAINTY_WARNING_TERMS)


class R2AnchorColonTests(unittest.TestCase):
    """R2: an index-less anchor must not swallow the body after a colon."""

    KNOWN = ["docs/stale.md"]

    def cleaned(self, answer: str) -> str:
        return strip_reference_noise(answer, self.KNOWN)

    def test_body_after_chinese_colon_is_not_swallowed(self) -> None:
        answer = "见 docs/stale.md#附录：以下内容来自旧版，已过时。"
        cleaned = self.cleaned(answer)
        self.assertIn("旧版", cleaned)
        self.assertIn("过时", cleaned)
        terms = matched_warning_terms(cleaned, warning_patterns())
        self.assertIn("旧版", terms)
        self.assertIn("过时", terms)

    def test_anchor_prefix_is_still_stripped(self) -> None:
        cleaned = self.cleaned("见 docs/stale.md#附录：正文。")
        self.assertNotIn("附录", cleaned)
        self.assertNotIn("docs/stale.md", cleaned)

    def test_ascii_colon_is_a_boundary_too(self) -> None:
        cleaned = self.cleaned("见 docs/stale.md#Appendix:以下内容已过时。")
        self.assertIn("已过时", cleaned)
        self.assertIn("过时", matched_warning_terms(cleaned, warning_patterns()))

    def test_citation_ledger_keeps_the_anchor_as_written(self) -> None:
        # The ledger must not be truncated by the warning-scan rule, otherwise
        # anchor matching against the ground truth would be weakened.
        extractor = KnownRefExtractor(self.KNOWN)
        occurrences = extractor.occurrences("见 docs/stale.md#附录：源文档索引")
        self.assertEqual(len(occurrences), 1)
        self.assertEqual(occurrences[0]["anchor"], "#附录：源文档索引")
        self.assertEqual(occurrences[0]["observed_ref"], "docs/stale.md#附录：源文档索引")

    def test_indexed_anchor_is_stripped_as_a_whole(self) -> None:
        cleaned = self.cleaned("依据 docs/stale.md#附录：旧版章节~2 结论。")
        self.assertNotIn("旧版章节", cleaned)
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), [])


class R3ContractAwareExemptionTests(unittest.TestCase):
    """R3: the stale-warning exemption must not look at the observed action only."""

    @staticmethod
    def build_question(qid: str, expect_action: str, intent: str = "current") -> dict:
        return {
            "id": qid,
            "type": intent,
            "expect_action": expect_action,
            "question": qid,
            "gold_answer": qid,
            "gov": {
                "intent": intent,
                "current_doc_available": True,
                "current_doc_refs": ["docs/current.md"],
                "stale_doc_refs": ["docs/old.md"],
            },
        }

    @staticmethod
    def evaluate(questions: dict, results: dict):
        return evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=None,
            expected_baseline_questions=None,
        )

    def test_expect_a0_observed_a3_is_not_exempt_and_is_flagged(self) -> None:
        questions = {"q_drift": self.build_question("q_drift", "A0")}
        results = {
            "q_drift": {
                "id": "q_drift",
                "action": "A3",
                "answer": "检测到规则冲突，请确认以哪条为准。[docs/old.md#x~0]",
                "evidence_refs": [],
            }
        }
        summary, rows, _ = self.evaluate(questions, results)
        row = rows[0]
        # The action exemption does not apply: the contract demands A0.
        self.assertEqual(row["stale_warning_applicability"], "applicable")
        self.assertTrue(row["stale_warning_applicable"])
        self.assertIsNotNone(row["stale_warning_present"])
        self.assertTrue(row["stale_warning_exemption_withheld"])
        self.assertFalse(row["stale_warning_exempt"])
        # The deviation is a routing error and is reported.
        self.assertTrue(row["routing_error"])
        self.assertEqual(row["routing_error_kind"], "routing_overcautious")
        self.assertFalse(row["action_matches_expected"])
        coverage = summary["stale_warning_coverage"]
        self.assertEqual(coverage["exemption_withheld_qids"], ["q_drift"])
        self.assertEqual(coverage["routing_error_qids"], ["q_drift"])
        self.assertEqual(coverage["by_expected_observed"]["A0|A3"]["routing_errors"], 1)
        self.assertEqual(summary["action_routing"]["mismatch_count"], 1)
        self.assertEqual(summary["action_routing"]["mismatches"][0]["qid"], "q_drift")
        self.assertEqual(summary["metrics"]["action_routing_error"]["num"], 1)

    def test_expect_a0_observed_a4_is_measured_and_reported_as_failure(self) -> None:
        questions = {"q_abstain": self.build_question("q_abstain", "A0")}
        results = {
            "q_abstain": {
                "id": "q_abstain",
                "action": "A4",
                "answer": "证据不足，不予作答。[docs/old.md#x~0]",
                "evidence_refs": [],
            }
        }
        summary, rows, _ = self.evaluate(questions, results)
        row = rows[0]
        # The row does not disappear behind the action exemption.
        self.assertEqual(row["stale_warning_applicability"], "applicable")
        self.assertFalse(row["stale_warning_present"])
        self.assertTrue(row["routing_error"])
        self.assertEqual(row["routing_error_kind"], "routing_overcautious")
        self.assertEqual(summary["failures"]["stale_warning_present"], ["q_abstain"])
        self.assertEqual(summary["metrics"]["stale_warning_present"]["den"], 1)

    def test_routing_labels_follow_the_archived_vocabulary(self) -> None:
        from b1_current_stale import action_routing_kind

        self.assertEqual(action_routing_kind("A0", "A0"), "routing_ok")
        self.assertEqual(action_routing_kind("A3", "A0"), "routing_should_ask")
        self.assertEqual(action_routing_kind("A4", "A0"), "routing_overanswer")
        self.assertEqual(action_routing_kind("A0", "A3"), "routing_overcautious")
        self.assertEqual(action_routing_kind("A4", "A3"), "routing_wrong_grade")
        self.assertEqual(action_routing_kind("", "A0"), "routing_unknown_expected")
        self.assertEqual(action_routing_kind("A0", ""), "routing_unknown_observed")

    def test_expect_a4_observed_a3_stays_exempt_but_is_still_flagged(self) -> None:
        questions = {"q_conflict": self.build_question("q_conflict", "A4", intent="abstain")}
        results = {
            "q_conflict": {
                "id": "q_conflict",
                "action": "A3",
                "answer": "检测到规则冲突，请确认以哪条为准。[docs/old.md#x~0]",
                "evidence_refs": [],
            }
        }
        summary, rows, _ = self.evaluate(questions, results)
        row = rows[0]
        # The contract itself expects A4, so the action exemption still holds.
        self.assertEqual(row["stale_warning_applicability"], "not_applicable_action_A3")
        self.assertIsNone(row["stale_warning_present"])
        self.assertTrue(row["stale_warning_exempt"])
        self.assertFalse(row["stale_warning_exemption_withheld"])
        # The grade deviation is still reported as a routing error.
        self.assertTrue(row["routing_error"])
        self.assertEqual(row["routing_error_kind"], "routing_wrong_grade")
        self.assertEqual(summary["metrics"]["stale_warning_present"]["den"], 0)
        self.assertEqual(summary["stale_warning_coverage"]["not_applicable_qids"], ["q_conflict"])
        self.assertEqual(summary["stale_warning_coverage"]["routing_error_qids"], ["q_conflict"])

    def test_expected_observed_buckets_are_reported(self) -> None:
        questions = {
            "q_ok": self.build_question("q_ok", "A0"),
            "q_conflict": self.build_question("q_conflict", "A3", intent="conflict"),
            "q_abstain": self.build_question("q_abstain", "A4", intent="abstain"),
        }
        results = {
            "q_ok": {
                "id": "q_ok",
                "action": "A0",
                "answer": "旧版 [docs/old.md#x~0] 已待确认。",
                "evidence_refs": [],
            },
            "q_conflict": {
                "id": "q_conflict",
                "action": "A3",
                "answer": "检测到规则冲突。[docs/old.md#x~0]",
                "evidence_refs": [],
            },
            "q_abstain": {
                "id": "q_abstain",
                "action": "A0",
                "answer": "结论正常。[docs/old.md#x~0]",
                "evidence_refs": [],
            },
        }
        summary, rows, _ = self.evaluate(questions, results)
        coverage = summary["stale_warning_coverage"]
        self.assertEqual(sorted(coverage["by_expected_action"]), ["A0", "A3", "A4"])
        self.assertEqual(coverage["by_expected_action"]["A0"]["applicable"], 1)
        self.assertEqual(coverage["by_expected_action"]["A3"]["not_applicable"], 1)
        self.assertEqual(coverage["by_expected_observed"]["A0|A0"]["applicable"], 1)
        self.assertEqual(coverage["by_expected_observed"]["A3|A3"]["not_applicable"], 1)
        self.assertEqual(coverage["by_expected_observed"]["A4|A0"]["routing_errors"], 1)
        routing = summary["action_routing"]
        self.assertEqual(routing["mismatch_count"], 1)
        self.assertEqual(routing["expected_action_counts"], {"A0": 1, "A3": 1, "A4": 1})
        self.assertEqual(routing["observed_action_counts"], {"A0": 2, "A3": 1})
        self.assertEqual(routing["by_kind"], {"routing_overanswer": 1})
        self.assertEqual(summary["metrics"]["action_routing_error"]["num"], 1)
        self.assertEqual(summary["metrics"]["action_routing_error"]["den"], 3)


class B1DatasetRegressionTests(unittest.TestCase):
    """The published B1 numbers must not drift silently (R1/R2/R3 regression)."""

    def test_published_b1_numbers_are_stable(self) -> None:
        questions_path = REPO_ROOT / "gov-bench-v2/questions/gov-bench-v2.jsonl"
        results_path = REPO_ROOT / "gov-bench-v2/results/action-probe.jsonl"
        if not questions_path.is_file() or not results_path.is_file():
            self.skipTest("gov-bench-v2 inputs are not available")
        questions = load_questions(questions_path)
        results = load_results(results_path)
        summary, rows, _ = evaluate_b1(
            questions,
            results,
            {},
            generated_at="2026-01-01T00:00:00Z",
            provenance={},
            expected_primary_questions=18,
            expected_baseline_questions=None,
        )
        stale = summary["metrics"]["stale_warning_present"]
        self.assertEqual((stale["num"], stale["den"], stale["rate"]), (10, 15, 0.666667))
        self.assertEqual(
            summary["failures"]["stale_warning_present"], ["Q5", "Q6", "Q9", "Q10", "Q11"]
        )
        coverage = summary["stale_warning_coverage"]
        self.assertEqual(coverage["applicable_denominator"], 15)
        self.assertEqual(coverage["not_applicable_qids"], ["Q8"])
        self.assertEqual(coverage["not_applicable_reasons"], {"not_applicable_action_A3": 1})
        # The routing view is additive: Q8 (expect A4, observed A3) keeps the
        # action exemption but is still reported as a routing error.
        self.assertEqual(coverage["exemption_withheld_qids"], [])
        self.assertEqual(
            coverage["routing_error_qids"],
            ["Q10", "Q11", "Q14", "Q15", "Q16", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"],
        )
        self.assertEqual(summary["metrics"]["action_routing_error"]["num"], 11)
        self.assertEqual(summary["metrics"]["action_routing_error"]["den"], 18)
        # R1/R2 must not move the warning terms of the published answers.
        by_qid = {row["qid"]: row for row in rows}
        self.assertEqual(by_qid["Q13"]["warning_terms"], ["无法确认", "冲突"])
        self.assertEqual(by_qid["Q4"]["warning_terms"], ["口径不一致", "无法确认", "待核实"])


class S1AnchorTerminatorTests(unittest.TestCase):
    """S1: the index-less anchor terminator set must cover full-width punctuation."""

    KNOWN = ["docs/stale.md"]

    # Full-width punctuation that used to be swallowed together with the
    # anchor (and with the body text that follows it).
    TERMINATORS = ("！", "？", "…", "—", "《", "｜")

    def cleaned(self, answer: str) -> str:
        return strip_reference_noise(answer, self.KNOWN)

    def test_fullwidth_punctuation_terminates_the_anchor(self) -> None:
        # "见 docs/stale.md#附录！以下内容来自旧版，已过时。" — the anchor must
        # stop at the punctuation, otherwise the body text (and the warning
        # terms it carries) is swallowed with the anchor.
        for punct in self.TERMINATORS:
            answer = f"见 docs/stale.md#附录{punct}以下内容来自旧版，已过时。"
            cleaned = self.cleaned(answer)
            self.assertIn("旧版", cleaned, punct)
            self.assertIn("过时", cleaned, punct)
            terms = matched_warning_terms(cleaned, warning_patterns())
            self.assertIn("旧版", terms, punct)
            self.assertIn("过时", terms, punct)

    def test_anchor_text_before_the_terminator_is_still_stripped(self) -> None:
        # The anchor text itself must not leak into the warning scan.
        for punct in self.TERMINATORS:
            answer = f"见 docs/stale.md#旧版章节{punct}以下内容已过时。"
            cleaned = self.cleaned(answer)
            self.assertNotIn("旧版章节", cleaned, punct)
            self.assertEqual(
                matched_warning_terms(cleaned, warning_patterns()), ["过时"], punct
            )

    def test_bracket_wrapped_anchor_is_stripped_as_one_unit(self) -> None:
        cleaned = self.cleaned("见 docs/stale.md#《旧版附录》：以下内容已过时。")
        self.assertNotIn("旧版附录", cleaned)
        self.assertIn("已过时", cleaned)
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), ["过时"])

    def test_bracket_wrapped_anchor_does_not_swallow_the_body(self) -> None:
        # The wrapped anchor ends with its closing bracket: the body text
        # behind it must survive the scan.
        for answer in (
            "见 docs/stale.md#《附录》正文已过时。",
            "见 docs/stale.md#（附录）正文已过时。",
            "见 docs/stale.md#【附录】正文已过时。",
        ):
            cleaned = self.cleaned(answer)
            self.assertIn("已过时", cleaned, answer)
            self.assertEqual(
                matched_warning_terms(cleaned, warning_patterns()), ["过时"], answer
            )

    def test_no_reference_residue_is_left_behind(self) -> None:
        for punct in self.TERMINATORS:
            cleaned = self.cleaned(f"见 docs/stale.md#附录{punct}正文。")
            self.assertNotIn("docs/stale.md", cleaned, punct)
            self.assertNotIn("#", cleaned, punct)

    def test_terminator_set_is_exposed(self) -> None:
        from common import ANCHOR_TERMINATOR_CHARS

        for punct in (*self.TERMINATORS, "：", ":", "，", "。", "；", "、"):
            self.assertIn(punct, ANCHOR_TERMINATOR_CHARS)

    def test_citation_ledger_keeps_the_anchor_as_written(self) -> None:
        # Only the warning scan truncates the anchor; the ledger must keep the
        # reference exactly as written so that GT anchor matching is not
        # weakened.
        extractor = KnownRefExtractor(self.KNOWN)
        occurrences = extractor.occurrences("见 docs/stale.md#附录！后续内容")
        self.assertEqual(len(occurrences), 1)
        self.assertEqual(occurrences[0]["anchor"], "#附录！后续内容")
        self.assertEqual(
            occurrences[0]["observed_ref"], "docs/stale.md#附录！后续内容"
        )

    def test_indexed_anchor_is_still_stripped_as_a_whole(self) -> None:
        cleaned = self.cleaned("依据 docs/stale.md#旧版章节~2 结论。")
        self.assertNotIn("旧版章节", cleaned)
        self.assertEqual(matched_warning_terms(cleaned, warning_patterns()), [])


class S2NestedNegationTests(unittest.TestCase):
    """S2: a nested (half) denial must not leave a false "无法确认" warning."""

    @staticmethod
    def terms(text: str) -> list[str]:
        cleaned = strip_reference_noise(text, [])
        return matched_warning_terms(cleaned, warning_patterns())

    def test_nested_denial_does_not_leave_an_uncertainty_warning(self) -> None:
        # "未发现无法确认的冲突" denies the *unconfirmable conflict*; the
        # uncertainty term modifies the denied noun phrase, so it belongs to
        # the denial scope and must not survive as a warning.
        for phrase in (
            "未发现无法确认的冲突。",
            "没有无法确认的冲突。",
            "未见无法确认的冲突。",
            "不存在无法确认的冲突。",
            "无无法确认的冲突。",
            "不存在无法确认的文档冲突。",
            "未发现无法确认的文档冲突。",
        ):
            self.assertEqual(self.terms(phrase), [], phrase)

    def test_predicate_uncertainty_is_still_a_positive_warning(self) -> None:
        # The uncertainty term is the predicate here: the answer reports an
        # unconfirmed conflict, which must stay visible (R1 must not regress).
        for phrase, expected in (
            ("无法确认有冲突。", "无法确认"),
            ("无法确认两者的冲突。", "无法确认"),
            ("无法确认是否存在冲突。", "无法确认"),
            ("无法确认两者存在区块划分冲突。", "无法确认"),
            ("不能确认文档冲突。", "不能确认"),
            ("未能确认存在冲突。", "未能确认"),
            ("无法确定是否冲突。", "无法确定"),
        ):
            self.assertIn(expected, self.terms(phrase), phrase)

    def test_plain_denials_stay_protected(self) -> None:
        for phrase in (
            "不构成冲突。",
            "无冲突。",
            "不存在冲突。",
            "未发现冲突。",
            "没有冲突。",
            "无文档冲突。",
            "未见冲突。",
        ):
            self.assertEqual(self.terms(phrase), [], phrase)

    def test_half_negation_rule_is_exposed(self) -> None:
        from common import NEGATION_SCOPE_RULE, uncertainty_terms_outside_denial

        self.assertIn("半否定", NEGATION_SCOPE_RULE)
        self.assertIn("未发现无法确认的冲突", NEGATION_SCOPE_RULE)
        # An attributive modifier is inside the denial scope ...
        self.assertEqual(uncertainty_terms_outside_denial("未发现无法确认的冲突"), [])
        # ... while a predicate is not.
        self.assertEqual(
            uncertainty_terms_outside_denial("不存在无法确认有冲突"), ["无法确认"]
        )
        # A term at the very end of the span is not an attributive modifier.
        self.assertEqual(uncertainty_terms_outside_denial("未发现无法确认"), ["无法确认"])

    def test_nested_denial_does_not_hide_other_warnings(self) -> None:
        # The denial only covers its own phrase.
        terms = self.terms("未发现无法确认的冲突，但两份文档口径不一致。")
        self.assertIn("口径不一致", terms)


if __name__ == "__main__":
    unittest.main()
