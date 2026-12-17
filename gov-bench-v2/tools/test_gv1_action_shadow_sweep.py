from __future__ import annotations

import argparse
import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

import gv1_action_shadow_sweep as sweep

GOV_ROOT = Path(__file__).resolve().parents[1]
ANSWER_QUALITY_DIR = sweep.ANSWER_QUALITY_DIR


def actual_args(
    output_dir: Path,
    *,
    action_probe: Path | None = None,
    force: bool = False,
    generated_at: str = "2026-12-05T00:00:00Z",
) -> argparse.Namespace:
    return argparse.Namespace(
        action_probe=action_probe or GOV_ROOT / "results/action-probe.jsonl",
        per_question_export=GOV_ROOT / "results/per-question-export.json",
        manifest=GOV_ROOT / "manifest/gov-manifest-reference.jsonl",
        corpus=GOV_ROOT / "seed/corpus.toml",
        gov_questions=GOV_ROOT / "questions/gov-bench-v2.jsonl",
        baseline_questions=GOV_ROOT.parent / "qaq-agent/bench-questions/bench-questions-v0.jsonl",
        output_dir=output_dir,
        generated_at=generated_at,
        force=force,
    )


def raw_probe_rows() -> list[dict]:
    return sweep.load_jsonl(GOV_ROOT / "results/action-probe.jsonl")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )


def make_probe(
    *,
    qid: str = "Q1",
    expected: str = "A0",
    recorded: str = "A0",
    credit: float = 0.9,
    conflict: bool = False,
    refs: tuple[str, ...] = ("docs/a.md#1",),
    raw: dict | None = None,
) -> sweep.ProbeRow:
    return sweep.ProbeRow(
        qid=qid,
        expected_action=expected,
        recorded_action=recorded,
        answer_credit=credit,
        conflict_flag=conflict,
        evidence_refs=refs,
        raw=raw or {},
    )


def make_reference(
    refs: tuple[str, ...],
    candidates: dict[str, tuple[str, bool]],
) -> sweep.ReferenceQuestion:
    return sweep.ReferenceQuestion("Q1", refs, candidates)


class TriggerTests(unittest.TestCase):
    def test_baseline_threshold_boundaries(self) -> None:
        cases = (
            (0.750, "A0"),
            (0.749, "A1"),
            (0.500, "A1"),
            (0.499, "A2"),
            (0.300, "A2"),
            (0.299, "A4"),
        )
        for credit, expected in cases:
            with self.subTest(credit=credit):
                action, _ = sweep.trigger_action(
                    gate=1,
                    answer_credit=credit,
                    conflict_flag=False,
                    num_evidence=6,
                )
                self.assertEqual(action, expected)

    def test_trigger_hard_priority(self) -> None:
        action, _ = sweep.trigger_action(
            gate=0, answer_credit=1.0, conflict_flag=True, num_evidence=6
        )
        self.assertEqual(action, "A2")
        action, _ = sweep.trigger_action(
            gate=1, answer_credit=1.0, conflict_flag=True, num_evidence=6
        )
        self.assertEqual(action, "A3")
        action, _ = sweep.trigger_action(
            gate=1, answer_credit=1.0, conflict_flag=False, num_evidence=0
        )
        self.assertEqual(action, "A4")

    def test_single_variable_band_arms(self) -> None:
        specs = {spec.name: spec for spec in sweep.STRATEGIES}
        cases = (
            ("answer_070", 0.72, "A0"),
            ("answer_080", 0.78, "A1"),
            ("clarify_025", 0.27, "A2"),
            ("clarify_035", 0.32, "A4"),
        )
        for name, credit, expected in cases:
            with self.subTest(strategy=name, credit=credit):
                action, _ = sweep.trigger_action(
                    gate=1,
                    answer_credit=credit,
                    conflict_flag=False,
                    num_evidence=6,
                    bands=specs[name].bands,
                )
                self.assertEqual(action, expected)

    def test_strategy_definitions_disclose_isolated_extensions(self) -> None:
        specs = {spec.name: spec for spec in sweep.STRATEGIES}
        relation = specs["conflict_relation"].definition
        self.assertIn("relation=='conflict'", relation)
        self.assertIn(">=2 flagged", relation)
        self.assertIn("no self-conflict dual", relation)
        a4 = specs["a4_liveness"].definition
        self.assertIn("isolated A4 overlay", a4)
        self.assertIn("priority over recorded conflict", a4)
        self.assertIn("not the full observable policy", a4)


class ConflictRelationTests(unittest.TestCase):
    def test_cross_document_relation_requires_both_selected_docs(self) -> None:
        refs = ("docs/a.md#1", "docs/b.md#1")
        candidates = {
            "docs/a.md#1": ("docs/a.md", False),
            "docs/b.md#1": ("docs/b.md", False),
        }
        relations = (sweep.ConflictRelation("docs/a.md", "docs/b.md"),)
        hit, reason = sweep.relation_conflict(refs, candidates, relations)
        self.assertTrue(hit)
        self.assertIn("conflict_pair_selected", reason)
        hit, _ = sweep.relation_conflict(refs[:1], candidates, relations)
        self.assertFalse(hit)

    def test_self_conflict_requires_two_flagged_selected_candidates(self) -> None:
        refs = ("docs/a.md#1", "docs/a.md#2", "docs/b.md#1")
        candidates = {
            "docs/a.md#1": ("docs/a.md", True),
            "docs/a.md#2": ("docs/a.md", True),
            "docs/b.md#1": ("docs/b.md", False),
        }
        relations = (sweep.ConflictRelation("docs/a.md", "docs/a.md"),)
        hit, reason = sweep.relation_conflict(refs, candidates, relations)
        self.assertTrue(hit)
        self.assertIn("flagged=2", reason)

        candidates["docs/a.md#2"] = ("docs/a.md", False)
        hit, _ = sweep.relation_conflict(refs, candidates, relations)
        self.assertFalse(hit)


class LivenessTests(unittest.TestCase):
    def test_a4_requires_no_current_or_stable_and_some_staleish(self) -> None:
        stale_only = {
            "docs/a.md": sweep.ManifestState("CONFLICT", "STALE", False),
            "docs/b.md": sweep.ManifestState("SUSPECT", None, False),
        }
        hit, _ = sweep.liveness_a4(("docs/a.md#1", "docs/b.md#1"), stale_only)
        self.assertTrue(hit)

        with_current = dict(stale_only)
        with_current["docs/c.md"] = sweep.ManifestState("CURRENT", None, False)
        hit, _ = sweep.liveness_a4(("docs/a.md#1", "docs/c.md#1"), with_current)
        self.assertFalse(hit)

        with_stable = dict(stale_only)
        with_stable["docs/c.md"] = sweep.ManifestState("STABLE", None, False)
        hit, _ = sweep.liveness_a4(("docs/a.md#1", "docs/c.md#1"), with_stable)
        self.assertFalse(hit)

    def test_human_label_overrides_state_for_availability(self) -> None:
        hit, _ = sweep.liveness_a4(
            ("docs/a.md#1",),
            {"docs/a.md": sweep.ManifestState("CONFLICT", "STALE", False)},
        )
        self.assertTrue(hit)
        hit, _ = sweep.liveness_a4(
            ("docs/a.md#1",),
            {"docs/a.md": sweep.ManifestState("CURRENT", "STALE", False)},
        )
        self.assertTrue(hit)
        hit, _ = sweep.liveness_a4(
            ("docs/a.md#1",),
            {"docs/a.md": sweep.ManifestState("CONFLICT", "CURRENT", False)},
        )
        self.assertFalse(hit)

    def test_trust_conflict_alone_is_not_staleish(self) -> None:
        hit, _ = sweep.liveness_a4(
            ("docs/a.md#1",),
            {"docs/a.md": sweep.ManifestState("UNKNOWN", None, True)},
        )
        self.assertFalse(hit)
        hit, _ = sweep.liveness_a4(
            ("docs/a.md#1",),
            {"docs/a.md": sweep.ManifestState("CONFLICT", None, False)},
        )
        self.assertTrue(hit)

    def test_missing_selected_doc_in_manifest_fails_closed(self) -> None:
        with self.assertRaises(sweep.EvaluationError):
            sweep.liveness_a4(("docs/missing.md#1",), {})

    def test_a4_liveness_does_not_read_question_truth(self) -> None:
        probe = make_probe(
            expected="A0",
            recorded="A0",
            credit=0.99,
            refs=("docs/stale.md#1",),
            raw={
                "gov": {
                    "current_doc_available": True,
                    "current_doc_refs": ["docs/current.md"],
                    "conflict_doc_pair": [],
                    "reference_state": "CURRENT",
                }
            },
        )
        reference = make_reference(
            probe.evidence_refs,
            {"docs/stale.md#1": ("docs/stale.md", False)},
        )
        states = {"docs/stale.md": sweep.ManifestState("STALE", None, False)}
        spec = next(item for item in sweep.STRATEGIES if item.name == "a4_liveness")
        action, reason, _, override, _ = sweep.evaluate_strategy_row(
            spec, probe, reference, states, ()
        )
        self.assertEqual(action, "A4")
        self.assertEqual(override, "a4_liveness")
        self.assertIn("no_current_or_stable", reason)


class StrategyIsolationTests(unittest.TestCase):
    def test_conflict_relation_does_not_add_a4_liveness_overlay(self) -> None:
        probe = make_probe(refs=("docs/stale.md#1",), credit=0.99)
        reference = make_reference(
            probe.evidence_refs,
            {"docs/stale.md#1": ("docs/stale.md", False)},
        )
        states = {"docs/stale.md": sweep.ManifestState("STALE", None, False)}
        spec = next(item for item in sweep.STRATEGIES if item.name == "conflict_relation")
        action, _, _, override, _ = sweep.evaluate_strategy_row(
            spec, probe, reference, states, ()
        )
        self.assertEqual(action, "A0")
        self.assertIsNone(override)

    def test_a4_liveness_does_not_add_conflict_relation_overlay(self) -> None:
        refs = ("docs/current.md#1", "docs/stale.md#1")
        probe = make_probe(refs=refs, credit=0.99)
        reference = make_reference(
            refs,
            {
                "docs/current.md#1": ("docs/current.md", False),
                "docs/stale.md#1": ("docs/stale.md", False),
            },
        )
        states = {
            "docs/current.md": sweep.ManifestState("CURRENT", None, False),
            "docs/stale.md": sweep.ManifestState("STALE", None, False),
        }
        relations = (sweep.ConflictRelation("docs/current.md", "docs/stale.md"),)
        spec = next(item for item in sweep.STRATEGIES if item.name == "a4_liveness")
        action, _, _, override, _ = sweep.evaluate_strategy_row(
            spec, probe, reference, states, relations
        )
        self.assertEqual(action, "A0")
        self.assertIsNone(override)

    def test_a4_liveness_precedes_recorded_conflict_when_rule_fires(self) -> None:
        probe = make_probe(
            refs=("docs/stale.md#1",), credit=0.99, conflict=True, recorded="A3"
        )
        reference = make_reference(
            probe.evidence_refs,
            {"docs/stale.md#1": ("docs/stale.md", False)},
        )
        states = {"docs/stale.md": sweep.ManifestState("STALE", None, False)}
        spec = next(item for item in sweep.STRATEGIES if item.name == "a4_liveness")
        action, _, policy_conflict, override, conflict_bypassed = sweep.evaluate_strategy_row(
            spec, probe, reference, states, ()
        )
        self.assertEqual(action, "A4")
        self.assertTrue(policy_conflict)
        self.assertTrue(conflict_bypassed)
        self.assertEqual(override, "a4_liveness")
        rows = sweep.build_strategy_rows(
            spec, [probe], {"Q1": reference}, states, ()
        )
        self.assertTrue(rows[0]["policy_conflict_flag"])
        self.assertTrue(rows[0]["conflict_bypassed_by_a4"])


class DerivationTests(unittest.TestCase):
    def test_derived_row_changes_only_action_and_reason(self) -> None:
        raw = {
            "id": "Q1",
            "action": "A0",
            "reason": "old",
            "answer": "answer",
            "answer_credit": 0.9,
            "conflict_flag": False,
            "evidence_refs": ["docs/a.md#1"],
            "citations": [{"source_ref": "docs/a.md"}],
            "token_usage": {"prompt_tokens": 1},
        }
        probe = make_probe(raw=raw)
        row = {"observed": "A4", "reason": "new"}
        derived = sweep.derive_result_row(probe, row)
        expected = copy.deepcopy(raw)
        expected["action"] = "A4"
        expected["reason"] = "new"
        self.assertEqual(derived, expected)
        self.assertEqual(raw["action"], "A0")
        self.assertEqual(raw["reason"], "old")


class ValidationTests(unittest.TestCase):
    def test_probe_schema_rejects_missing_field_and_duplicate_qid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "probe.jsonl"
            rows = raw_probe_rows()
            del rows[0]["answer_credit"]
            write_jsonl(path, rows)
            with self.assertRaises(sweep.EvaluationError):
                sweep.load_probe_rows(path)

            rows = raw_probe_rows()
            rows[1]["id"] = "Q1"
            write_jsonl(path, rows)
            with self.assertRaises(sweep.EvaluationError):
                sweep.load_probe_rows(path)

    def test_refs_mismatch_fails_closed_without_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            probe_path = tmp_path / "probe.jsonl"
            output = tmp_path / "out"
            rows = raw_probe_rows()
            rows[0]["evidence_refs"][0], rows[0]["evidence_refs"][1] = (
                rows[0]["evidence_refs"][1],
                rows[0]["evidence_refs"][0],
            )
            write_jsonl(probe_path, rows)
            with self.assertRaises(sweep.EvaluationError):
                sweep.run(actual_args(output, action_probe=probe_path))
            self.assertFalse(output.exists())

    def test_baseline_reproduction_failure_fails_closed_without_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            probe_path = tmp_path / "probe.jsonl"
            output = tmp_path / "out"
            rows = raw_probe_rows()
            rows[0]["action"] = "A1"
            write_jsonl(probe_path, rows)
            with self.assertRaises(sweep.EvaluationError):
                sweep.run(actual_args(output, action_probe=probe_path))
            self.assertFalse(output.exists())

    def test_existing_output_requires_force_and_force_preserves_unknown_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            output.mkdir()
            sentinel = output / "keep.txt"
            sentinel.write_text("keep", encoding="utf-8")
            with self.assertRaises(sweep.EvaluationError):
                sweep.run(actual_args(output))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

            sweep._prepare_output_dir(output, [], force=True)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")

    def test_output_dir_rejects_input_file_and_ancestor(self) -> None:
        input_file = GOV_ROOT / "results/action-probe.jsonl"
        with self.assertRaises(sweep.EvaluationError):
            sweep.run(actual_args(input_file, force=True))
        with self.assertRaises(sweep.EvaluationError):
            sweep.run(actual_args(GOV_ROOT, force=True))

        input_paths = [
            GOV_ROOT / "results/action-probe.jsonl",
            GOV_ROOT / "results/per-question-export.json",
            GOV_ROOT / "manifest/gov-manifest-reference.jsonl",
            GOV_ROOT / "seed/corpus.toml",
            GOV_ROOT / "questions/gov-bench-v2.jsonl",
            GOV_ROOT.parent / "qaq-agent/bench-questions/bench-questions-v0.jsonl",
        ]
        sweep._validate_output_location(
            GOV_ROOT / "results/gv1-action-shadow-sweep", input_paths
        )


class MainTests(unittest.TestCase):
    def test_main_converts_keyerror_and_stopiteration_to_exit_2(self) -> None:
        for error in (KeyError("missing"), StopIteration("missing")):
            with self.subTest(error_type=type(error).__name__):
                stderr = io.StringIO()
                with mock.patch.object(sweep, "run", side_effect=error):
                    with redirect_stderr(stderr):
                        code = sweep.main([])
                self.assertEqual(code, 2)
                payload = json.loads(stderr.getvalue())
                self.assertEqual(payload["status"], "error")
                self.assertEqual(payload["error_type"], type(error).__name__)


class IntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.probes = sweep.load_probe_rows(GOV_ROOT / "results/action-probe.jsonl")
        self.references = sweep.load_reference_export(
            GOV_ROOT / "results/per-question-export.json"
        )
        self.manifest = sweep.load_manifest_states(
            GOV_ROOT / "manifest/gov-manifest-reference.jsonl"
        )
        self.relations = sweep.load_conflict_relations(GOV_ROOT / "seed/corpus.toml")

    def _reference_guardrail_fixture(self):
        export = sweep._load_json(GOV_ROOT / "results/per-question-export.json")
        reference_run = next(
            run for run in export["runs"] if run["manifest_kind"] == "reference"
        )
        reference_summary = dict(reference_run["summary"])
        reference_questions = reference_run["questions"]
        reference_summary["_question_arm_metrics"] = {
            "current_hit": sum(q["arms"]["baseline"]["current_hit"] for q in reference_questions),
            "current_expected": sum(
                q["arms"]["baseline"]["current_expected"] for q in reference_questions
            ),
            "noise": sum(q["arms"]["baseline"]["noise"] for q in reference_questions),
            "out_of_domain_by_project_id": sum(
                q["arms"]["baseline"]["out_of_domain_by_project_id"]
                for q in reference_questions
            ),
            "selected": sum(q["arms"]["baseline"]["selected"] for q in reference_questions),
        }
        gov_questions = sweep.load_questions(GOV_ROOT / "questions/gov-bench-v2.jsonl")
        domains = {qid: gov_questions[qid]["project_domain"] for qid in sweep.EXPECTED_QIDS}
        guardrails = sweep.build_reference_guardrails(
            self.references, reference_summary, domains, gov_questions
        )
        return reference_summary, domains, gov_questions, guardrails

    def _baseline_derived(self):
        spec = next(item for item in sweep.STRATEGIES if item.name == "baseline")
        rows = sweep.build_strategy_rows(
            spec, self.probes, self.references, self.manifest, self.relations
        )
        return {
            probe.qid: sweep.derive_result_row(probe, row)
            for probe, row in zip(self.probes, rows, strict=True)
        }

    def test_real_crosstalk_guardrail_uses_candidate_project_ids(self) -> None:
        reference_summary, domains, gov_questions, guardrails = self._reference_guardrail_fixture()
        self.assertEqual(guardrails["crosstalk"]["questions"], 0)
        self.assertEqual(guardrails["crosstalk"]["citations"], 0)
        self.assertEqual(guardrails["out_of_domain_by_project_id"]["n"], 0)
        self.assertEqual(
            guardrails["raw_disclosure"]["crosstalk_question_rate"]["status"],
            "not_applicable_artifact",
        )

        domains["Q1"] = "other-project"
        with self.assertRaises(sweep.EvaluationError):
            sweep.build_reference_guardrails(
                self.references, reference_summary, domains, gov_questions
            )

    def test_derived_guardrails_recompute_and_fail_closed_on_drift(self) -> None:
        _, domains, gov_questions, guardrails = self._reference_guardrail_fixture()
        derived = self._baseline_derived()
        recomputed, passed = sweep.evaluate_derived_guardrails(
            derived, self.references, domains, gov_questions, guardrails
        )
        self.assertTrue(passed)
        self.assertTrue(recomputed["unchanged_vs_reference_baseline"])

        changed_refs = copy.deepcopy(derived)
        changed_refs["Q1"]["evidence_refs"][0], changed_refs["Q1"]["evidence_refs"][1] = (
            changed_refs["Q1"]["evidence_refs"][1],
            changed_refs["Q1"]["evidence_refs"][0],
        )
        with self.assertRaises(sweep.EvaluationError):
            sweep.evaluate_derived_guardrails(
                changed_refs, self.references, domains, gov_questions, guardrails
            )

        reference = self.references["Q1"]
        gt_flags = dict(reference.gt_flags)
        for ref in reference.baseline_refs:
            gt_flags[ref] = False
        drifted_references = dict(self.references)
        drifted_references["Q1"] = sweep.ReferenceQuestion(
            reference.qid,
            reference.baseline_refs,
            reference.candidates,
            reference.project_ids,
            gt_flags,
            reference.noise_flags,
            reference.out_of_domain_flags,
        )
        with self.assertRaises(sweep.EvaluationError):
            sweep.evaluate_derived_guardrails(
                derived, drifted_references, domains, gov_questions, guardrails
            )

        drifted_gov = copy.deepcopy(gov_questions)
        drifted_gov["Q1"]["gov"]["current_doc_refs"] = []
        with self.assertRaises(sweep.EvaluationError):
            sweep.evaluate_derived_guardrails(
                derived, self.references, domains, drifted_gov, guardrails
            )

    def test_baseline_bands_reproduce_recorded_actions_18_of_18(self) -> None:
        reproduced = 0
        for probe in self.probes:
            action, _ = sweep.trigger_action(
                gate=1,
                answer_credit=probe.answer_credit,
                conflict_flag=probe.conflict_flag,
                num_evidence=len(probe.evidence_refs),
            )
            reproduced += int(action == probe.recorded_action)
        self.assertEqual(reproduced, 18)

        spec = next(item for item in sweep.STRATEGIES if item.name == "baseline")
        rows = sweep.build_strategy_rows(
            spec, self.probes, self.references, self.manifest, self.relations
        )
        summary = sweep.summarize_strategy(self.probes, rows)
        self.assertEqual(summary["changed_count"], 0)
        self.assertEqual(summary["exact_action"]["n"], 7)

    def test_real_policy_metrics_and_recommendation(self) -> None:
        summaries: dict[str, dict] = {}
        for spec in sweep.STRATEGIES:
            rows = sweep.build_strategy_rows(
                spec, self.probes, self.references, self.manifest, self.relations
            )
            summary = sweep.summarize_strategy(self.probes, rows)
            summary["guardrails_passed"] = True
            summaries[spec.name] = summary

        self.assertEqual(summaries["a4_liveness"]["exact_action"]["n"], 7)
        self.assertEqual(summaries["a4_liveness"]["A0_correct"]["n"], 5)
        self.assertEqual(summaries["a4_liveness"]["A4_correct"]["n"], 2)
        self.assertEqual(summaries["a4_liveness"]["routing_error_total"], 11)
        self.assertEqual(summaries["a4_liveness"]["changed_count"], 6)
        self.assertEqual(summaries["conflict_relation"]["A3_correct"]["n"], 3)
        recommendation = sweep.build_recommendation(summaries)
        self.assertIsNone(recommendation["recommended"])
        a4_evaluation = next(
            item
            for item in recommendation["evaluations"]
            if item["strategy"] == "a4_liveness"
        )
        self.assertEqual(a4_evaluation["improved_criteria"], ["A4_correct"])
        self.assertEqual(a4_evaluation["regressed_criteria"], ["A0_correct"])
        self.assertFalse(a4_evaluation["candidate"])

    def test_recommendation_requires_two_improvements_and_guardrails(self) -> None:
        baseline = {
            "exact_action": {"n": 5},
            "A0_correct": {"n": 5},
            "A3_correct": {"n": 0},
            "A4_correct": {"n": 0},
            "routing_error_total": 10,
            "guardrails_passed": True,
        }
        one_improvement = copy.deepcopy(baseline)
        one_improvement["exact_action"] = {"n": 6}
        recommendation = sweep.build_recommendation(
            {"baseline": baseline, "one": one_improvement}
        )
        self.assertIsNone(recommendation["recommended"])

        two_improvements_with_regression = copy.deepcopy(one_improvement)
        two_improvements_with_regression["A4_correct"] = {"n": 2}
        two_improvements_with_regression["A0_correct"] = {"n": 4}
        recommendation = sweep.build_recommendation(
            {"baseline": baseline, "two": two_improvements_with_regression}
        )
        self.assertIsNone(recommendation["recommended"])
        evaluation = recommendation["evaluations"][1]
        self.assertEqual(evaluation["improved_criteria_count"], 2)
        self.assertEqual(evaluation["regressed_criteria"], ["A0_correct"])
        self.assertFalse(evaluation["no_regression"])

        two_improvements = copy.deepcopy(one_improvement)
        two_improvements["A4_correct"] = {"n": 2}
        recommendation = sweep.build_recommendation(
            {"baseline": baseline, "two": two_improvements}
        )
        self.assertEqual(recommendation["recommended"], "two")

        routing_regression = copy.deepcopy(two_improvements)
        routing_regression["routing_error_total"] = 11
        recommendation = sweep.build_recommendation(
            {"baseline": baseline, "two": routing_regression}
        )
        self.assertIsNone(recommendation["recommended"])
        self.assertEqual(
            recommendation["evaluations"][1]["regressed_criteria"],
            ["routing_error_total"],
        )

        two_improvements["guardrails_passed"] = False
        recommendation = sweep.build_recommendation(
            {"baseline": baseline, "two": two_improvements}
        )
        self.assertIsNone(recommendation["recommended"])

    def test_run_writes_complete_artifact_set_and_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "out"
            followup = output / "b1-b2"
            followup.mkdir(parents=True)
            followup_sentinel = followup / "sentinel.json"
            followup_sentinel.write_text('{"external":true}', encoding="utf-8")
            result = sweep.run(actual_args(output, force=True))
            self.assertEqual(result["status"], "ok")
            self.assertIsNone(result["recommended"])
            self.assertEqual(result["artifact_count"], 31)
            for name in sweep._artifact_names():
                self.assertTrue((output / name).is_file(), name)

            manifest = json.loads((output / "run-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["artifacts"]), 31)
            self.assertEqual(len(manifest["result_hashes"]), 30)
            self.assertFalse(any(name.startswith("b1-b2/") for name in manifest["result_hashes"]))
            self.assertFalse(manifest["followup"]["included_in_result_hashes"])
            self.assertIn("separate follow-up", manifest["followup"]["note"])
            self.assertEqual(
                followup_sentinel.read_text(encoding="utf-8"), '{"external":true}'
            )
            for name, digest in manifest["result_hashes"].items():
                self.assertEqual(sweep.sha256_file(output / name), digest)

            summary = json.loads((output / "sweep-summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["validation"]["baseline_actions_reproduced"], 18)
            self.assertEqual(summary["validation"]["refs_equal"], 18)
            self.assertEqual(summary["guardrails"]["gt_in_final6"]["n"], 18)
            self.assertEqual(summary["guardrails"]["current_doc_recall"]["ref_hit"], 12)
            self.assertEqual(summary["guardrails"]["current_doc_recall"]["ref_expected"], 16)
            self.assertEqual(summary["guardrails"]["noise_selected"], 2)
            self.assertEqual(summary["guardrails"]["crosstalk"]["questions"], 0)
            self.assertEqual(summary["guardrails"]["crosstalk"]["questions_total"], 18)
            self.assertEqual(summary["guardrails"]["crosstalk"]["citations"], 0)
            self.assertEqual(summary["guardrails"]["crosstalk"]["citations_total"], 108)
            self.assertEqual(summary["guardrails"]["out_of_domain_by_project_id"]["n"], 0)
            self.assertEqual(summary["guardrails"]["out_of_domain_by_project_id"]["N"], 108)
            self.assertEqual(
                summary["guardrails"]["raw_disclosure"]["crosstalk_question_rate"]["status"],
                "not_applicable_artifact",
            )
            self.assertEqual(
                summary["guardrails"]["raw_disclosure"]["evidence_out_of_domain_rate"]["status"],
                "not_applicable_artifact",
            )
            self.assertIsNone(summary["recommendation"]["recommended"])
            self.assertIn("recomputed", summary["guardrail_validation"]["reason"])
            self.assertIn("applicable_denominator", summary["b1_interpretation"])
            stale_view = summary["strategies"]["baseline"]["b1"]["stale_warning_view"]
            for key in (
                "applicable_num",
                "applicable_denominator",
                "applicable_rate",
                "not_applicable",
                "all_labeled_num",
                "all_labeled_denominator",
                "all_labeled_rate",
            ):
                self.assertIn(key, stale_view)

            core_summary = {
                key: value for key, value in summary.items() if key != "generated_at"
            }
            strategy_bytes = (output / "strategy-a4_liveness.jsonl").read_bytes()
            sweep.run(
                actual_args(
                    output,
                    force=True,
                    generated_at="2026-12-05T00:01:00Z",
                )
            )
            rerun_summary = json.loads(
                (output / "sweep-summary.json").read_text(encoding="utf-8")
            )
            rerun_core = {
                key: value
                for key, value in rerun_summary.items()
                if key != "generated_at"
            }
            self.assertEqual(rerun_core, core_summary)
            self.assertEqual(
                (output / "strategy-a4_liveness.jsonl").read_bytes(), strategy_bytes
            )
            rerun_manifest = json.loads(
                (output / "run-manifest.json").read_text(encoding="utf-8")
            )
            self.assertFalse(
                any(name.startswith("b1-b2/") for name in rerun_manifest["result_hashes"])
            )

            original = {row["id"]: row for row in raw_probe_rows()}
            derived = sweep.load_jsonl(output / "strategy-a4_liveness.jsonl")
            self.assertEqual(len(derived), 18)
            for row in derived:
                for key, value in original[row["id"]].items():
                    if key not in {"action", "reason"}:
                        self.assertEqual(row[key], value)
                for key in (
                    "expected",
                    "observed",
                    "routing_kind",
                    "policy_conflict_flag",
                    "conflict_bypassed_by_a4",
                    "evidence_count",
                    "changed_vs_baseline",
                ):
                    self.assertIn(key, row)


if __name__ == "__main__":
    unittest.main()
