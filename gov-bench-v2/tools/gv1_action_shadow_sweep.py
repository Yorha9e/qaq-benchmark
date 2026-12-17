#!/usr/bin/env python3
"""Run the approved GV1 action-policy shadow sweep without calling an LLM.

The sweep is deliberately offline and read-only with respect to benchmark
inputs.  It replays the recorded action probe through seven independent
policies, derives action/reason-only result rows, and evaluates each row set
with the existing B1 evaluator.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
ANSWER_QUALITY_DIR = ROOT.parent / "qaq-agent/bench-results/analysis/answer-quality"
if str(ANSWER_QUALITY_DIR) not in sys.path:
    sys.path.insert(0, str(ANSWER_QUALITY_DIR))

from b1_current_stale import (  # noqa: E402
    action_routing_kind,
    evaluate_b1,
    render_b1_markdown,
    routing_is_error,
)
from common import (  # noqa: E402
    EvaluationError,
    compact_json,
    doc_path,
    ensure_safe_targets,
    input_provenance,
    load_jsonl,
    load_questions,
    normalize_timestamp,
    ratio,
    sha256_file,
    write_csv,
    write_json,
    write_jsonl,
    write_text,
)
from evaluate import B1_QUESTION_FIELDS  # noqa: E402

EXPECTED_QIDS = tuple(f"Q{index}" for index in range(1, 19))
ACTIONS = ("A0", "A1", "A2", "A3", "A4")
PRIMARY_CRITERIA = (
    "exact_action",
    "A0_correct",
    "A3_correct",
    "A4_correct",
    "routing_error_total",
)
GUARDRAIL_METRIC_KEYS = (
    "gt_in_final6",
    "current_doc_recall",
    "noise_selected",
    "crosstalk",
    "out_of_domain_by_project_id",
    "selected_evidence_total",
    "questions",
)


@dataclass(frozen=True)
class Bands:
    answer: float = 0.75
    caveat: float = 0.50
    clarify: float = 0.30


@dataclass(frozen=True)
class StrategySpec:
    name: str
    bands: Bands
    conflict_source: str
    a4_liveness: bool
    definition: str


@dataclass(frozen=True)
class ProbeRow:
    qid: str
    expected_action: str
    recorded_action: str
    answer_credit: float
    conflict_flag: bool
    evidence_refs: tuple[str, ...]
    raw: Mapping[str, Any]


@dataclass(frozen=True)
class ReferenceQuestion:
    qid: str
    baseline_refs: tuple[str, ...]
    # ref -> (doc, conflict flag)
    candidates: Mapping[str, tuple[str, bool]]
    # Candidate signals used to recompute guardrails from derived evidence refs.
    project_ids: Mapping[str, str] | None = None
    gt_flags: Mapping[str, bool] | None = None
    noise_flags: Mapping[str, bool] | None = None
    out_of_domain_flags: Mapping[str, bool] | None = None


@dataclass(frozen=True)
class ManifestState:
    state: str
    human_label: str | None
    trust_conflict: bool


@dataclass(frozen=True)
class ConflictRelation:
    from_path: str
    to_path: str


BASELINE_BANDS = Bands()
STRATEGIES = (
    StrategySpec(
        "baseline",
        BASELINE_BANDS,
        "recorded",
        False,
        "recorded conflict_flag + baseline bands 0.75/0.50/0.30",
    ),
    StrategySpec(
        "answer_070",
        Bands(answer=0.70),
        "recorded",
        False,
        "only answer band changes: 0.70/0.50/0.30",
    ),
    StrategySpec(
        "answer_080",
        Bands(answer=0.80),
        "recorded",
        False,
        "only answer band changes: 0.80/0.50/0.30",
    ),
    StrategySpec(
        "clarify_025",
        Bands(clarify=0.25),
        "recorded",
        False,
        "only clarify band changes: 0.75/0.50/0.25",
    ),
    StrategySpec(
        "clarify_035",
        Bands(clarify=0.35),
        "recorded",
        False,
        "only clarify band changes: 0.75/0.50/0.35",
    ),
    StrategySpec(
        "conflict_relation",
        BASELINE_BANDS,
        "relation",
        False,
        (
            "isolated relation-conflict arm: only relation=='conflict'; cross-doc "
            "requires both docs selected, self-conflict requires >=2 flagged "
            "selected candidates in one doc; extends analyze_results (which has "
            "no self-conflict dual), with no current-corpus behavior difference"
        ),
    ),
    StrategySpec(
        "a4_liveness",
        BASELINE_BANDS,
        "recorded",
        True,
        (
            "isolated A4 overlay: base=human_label or state; A4 has priority over "
            "recorded conflict, then baseline fallback; not the full observable policy"
        ),
    ),
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise EvaluationError(message)


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvaluationError(f"read JSON {path}: {exc}") from exc
    _require(isinstance(value, dict), f"expected a JSON object in {path}")
    return value


def _validate_qids(rows: Iterable[Mapping[str, Any]], label: str) -> list[str]:
    qids = [str(row.get("id") or "").strip() for row in rows]
    _require(len(qids) == 18, f"{label} must contain 18 rows, got {len(qids)}")
    _require(len(set(qids)) == 18, f"{label} contains duplicate qids")
    _require(set(qids) == set(EXPECTED_QIDS), f"{label} qid set must be Q1..Q18")
    return qids


def load_probe_rows(path: Path) -> list[ProbeRow]:
    rows = load_jsonl(path)
    _validate_qids(rows, "action probe")
    by_qid = {str(row["id"]): row for row in rows}
    probes: list[ProbeRow] = []
    for qid in EXPECTED_QIDS:
        row = by_qid[qid]
        expected = row.get("expect_action")
        recorded = row.get("action")
        _require(expected in ACTIONS, f"action probe {qid}: invalid expect_action {expected!r}")
        _require(recorded in ACTIONS, f"action probe {qid}: invalid action {recorded!r}")
        credit = row.get("answer_credit")
        _require(
            isinstance(credit, (int, float))
            and not isinstance(credit, bool)
            and math.isfinite(float(credit)),
            f"action probe {qid}: answer_credit must be a finite number",
        )
        conflict = row.get("conflict_flag")
        _require(isinstance(conflict, bool), f"action probe {qid}: conflict_flag must be boolean")
        refs = row.get("evidence_refs")
        _require(
            isinstance(refs, list)
            and len(refs) == 6
            and all(isinstance(ref, str) and ref.strip() for ref in refs),
            f"action probe {qid}: evidence_refs must contain 6 non-empty strings",
        )
        _require(len(set(refs)) == 6, f"action probe {qid}: evidence_refs contains duplicates")
        _require(isinstance(row.get("answer"), str), f"action probe {qid}: answer must be a string")
        _require(isinstance(row.get("reason"), str), f"action probe {qid}: reason must be a string")
        if "citations" in row:
            _require(isinstance(row["citations"], list), f"action probe {qid}: citations must be a list")
        probes.append(
            ProbeRow(
                qid=qid,
                expected_action=expected,
                recorded_action=recorded,
                answer_credit=float(credit),
                conflict_flag=conflict,
                evidence_refs=tuple(refs),
                raw=row,
            )
        )
    return probes


def load_reference_export(path: Path) -> dict[str, ReferenceQuestion]:
    export = _load_json(path)
    _require(export.get("questions") == 18, "per-question export must declare 18 questions")
    runs = export.get("runs")
    _require(isinstance(runs, list), "per-question export runs must be a list")
    reference_runs = [run for run in runs if isinstance(run, dict) and run.get("manifest_kind") == "reference"]
    _require(len(reference_runs) == 1, "per-question export must contain exactly one reference run")
    rows = reference_runs[0].get("questions")
    _require(isinstance(rows, list), "reference run questions must be a list")
    _validate_qids(rows, "reference export")
    by_qid = {str(row["id"]): row for row in rows}
    questions: dict[str, ReferenceQuestion] = {}
    for qid in EXPECTED_QIDS:
        row = by_qid[qid]
        arms = row.get("arms")
        _require(isinstance(arms, dict), f"reference export {qid}: arms must be an object")
        baseline = arms.get("baseline")
        _require(isinstance(baseline, dict), f"reference export {qid}: baseline arm is missing")
        refs = baseline.get("refs")
        _require(
            isinstance(refs, list)
            and len(refs) == 6
            and all(isinstance(ref, str) and ref.strip() for ref in refs),
            f"reference export {qid}: baseline.refs must contain 6 non-empty strings",
        )
        _require(len(set(refs)) == 6, f"reference export {qid}: baseline.refs contains duplicates")
        candidates = row.get("candidates")
        _require(isinstance(candidates, list), f"reference export {qid}: candidates must be a list")
        candidate_index: dict[str, tuple[str, bool]] = {}
        candidate_project_ids: dict[str, str] = {}
        candidate_gt: dict[str, bool] = {}
        candidate_noise: dict[str, bool] = {}
        candidate_out_of_domain: dict[str, bool] = {}
        for candidate in candidates:
            _require(isinstance(candidate, dict), f"reference export {qid}: candidate must be an object")
            ref = candidate.get("ref")
            doc = candidate.get("doc")
            conflict = candidate.get("conflict")
            project_id = candidate.get("project_id")
            gt = candidate.get("gt")
            noise = candidate.get("noise")
            out_of_domain = candidate.get("out_of_domain_by_project_id")
            _require(
                isinstance(ref, str) and ref.strip(),
                f"reference export {qid}: candidate ref must be a non-empty string",
            )
            _require(
                isinstance(doc, str) and doc.strip(),
                f"reference export {qid}: candidate doc must be a non-empty string",
            )
            _require(
                isinstance(conflict, bool),
                f"reference export {qid}: candidate conflict must be boolean",
            )
            _require(
                isinstance(project_id, str) and project_id.strip(),
                f"reference export {qid}: candidate project_id must be a non-empty string",
            )
            _require(isinstance(gt, bool), f"reference export {qid}: candidate gt must be boolean")
            _require(
                isinstance(noise, bool),
                f"reference export {qid}: candidate noise must be boolean",
            )
            _require(
                isinstance(out_of_domain, bool),
                f"reference export {qid}: candidate out_of_domain_by_project_id must be boolean",
            )
            _require(ref not in candidate_index, f"reference export {qid}: duplicate candidate ref {ref!r}")
            _require(
                doc_path(ref) == doc,
                f"reference export {qid}: candidate doc does not match ref {ref!r}",
            )
            candidate_index[ref] = (doc, conflict)
            candidate_project_ids[ref] = project_id
            candidate_gt[ref] = gt
            candidate_noise[ref] = noise
            candidate_out_of_domain[ref] = out_of_domain
        missing = [ref for ref in refs if ref not in candidate_index]
        _require(not missing, f"reference export {qid}: selected refs missing from candidates: {missing[:3]}")
        questions[qid] = ReferenceQuestion(
            qid,
            tuple(refs),
            candidate_index,
            candidate_project_ids,
            candidate_gt,
            candidate_noise,
            candidate_out_of_domain,
        )
    return questions


def load_manifest_states(path: Path) -> dict[str, ManifestState]:
    rows = load_jsonl(path)
    states: dict[str, ManifestState] = {}
    for index, row in enumerate(rows, 1):
        doc = row.get("doc_path")
        _require(isinstance(doc, str) and doc.strip(), f"manifest row {index}: invalid doc_path")
        _require(doc not in states, f"manifest contains duplicate doc_path {doc!r}")
        liveness = row.get("liveness")
        _require(isinstance(liveness, dict), f"manifest {doc}: liveness must be an object")
        state = liveness.get("state")
        _require(isinstance(state, str) and state.strip(), f"manifest {doc}: invalid liveness.state")
        human_label = liveness.get("human_label")
        _require(
            human_label is None or isinstance(human_label, str),
            f"manifest {doc}: human_label must be a string or null",
        )
        trust = row.get("trust")
        _require(isinstance(trust, dict), f"manifest {doc}: trust must be an object")
        trust_conflict = trust.get("conflict")
        _require(isinstance(trust_conflict, bool), f"manifest {doc}: trust.conflict must be boolean")
        states[doc] = ManifestState(state, human_label, trust_conflict)
    return states


def load_conflict_relations(path: Path) -> tuple[ConflictRelation, ...]:
    try:
        corpus = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise EvaluationError(f"read corpus {path}: {exc}") from exc
    relations = corpus.get("relations", [])
    _require(isinstance(relations, list), "corpus relations must be a list")
    conflicts: list[ConflictRelation] = []
    for index, relation in enumerate(relations, 1):
        _require(isinstance(relation, dict), f"corpus relation {index} must be an object")
        kind = relation.get("relation")
        from_path = relation.get("from_path")
        to_path = relation.get("to_path")
        _require(isinstance(kind, str), f"corpus relation {index}: relation must be a string")
        _require(
            isinstance(from_path, str) and from_path.strip(),
            f"corpus relation {index}: from_path must be a non-empty string",
        )
        _require(
            isinstance(to_path, str) and to_path.strip(),
            f"corpus relation {index}: to_path must be a non-empty string",
        )
        if kind == "conflict":
            conflicts.append(ConflictRelation(from_path, to_path))
    return tuple(conflicts)


def trigger_action(
    *,
    gate: int,
    answer_credit: float,
    conflict_flag: bool,
    num_evidence: int,
    bands: Bands = BASELINE_BANDS,
) -> tuple[str, str]:
    """Mirror qaq-agent/internal/credit/credit.go Trigger ordering and bands."""
    if gate == 0:
        return "A2", "attribution_gate=0：归属未确认，先澄清项目"
    if conflict_flag:
        return "A3", "引用证据间存在未消解冲突：双面呈现求确认"
    if num_evidence == 0 or answer_credit < bands.clarify:
        return (
            "A4",
            f"零合格证据或 answer_credit={answer_credit:.3f}<{bands.clarify:.2f}：fail-closed",
        )
    if answer_credit >= bands.answer:
        return "A0", f"answer_credit={answer_credit:.3f}≥{bands.answer:.2f}：直接作答"
    if answer_credit >= bands.caveat:
        return (
            "A1",
            f"answer_credit={answer_credit:.3f}∈[{bands.caveat:.2f},{bands.answer:.2f})：带保留+补检索",
        )
    return (
        "A2",
        f"answer_credit={answer_credit:.3f}∈[{bands.clarify:.2f},{bands.caveat:.2f})：目标式澄清",
    )


def relation_conflict(
    evidence_refs: Sequence[str],
    candidates: Mapping[str, tuple[str, bool]],
    relations: Sequence[ConflictRelation],
) -> tuple[bool, str]:
    """Return whether an explicit conflict relation is observable in selected refs."""
    selected_refs = set(evidence_refs)
    selected_docs = {doc_path(ref) for ref in selected_refs}
    for relation in relations:
        left = relation.from_path
        right = relation.to_path
        if left == right:
            flagged = sum(
                1
                for ref in selected_refs
                for doc, conflict in (candidates[ref],)
                if doc == left and conflict
            )
            if flagged >= 2:
                return True, f"self_conflict_selected:{left}:flagged={flagged}"
        elif left in selected_docs and right in selected_docs:
            return True, f"conflict_pair_selected:{left}|{right}"
    return False, "no_explicit_conflict_relation_selected"


def liveness_a4(
    evidence_refs: Sequence[str],
    manifest_states: Mapping[str, ManifestState],
) -> tuple[bool, str]:
    """Apply the isolated A4 liveness predicate using manifest liveness only.

    The predicate matches the liveness portion of ``analyze_results.py``:
    ``base = human_label or state``; CURRENT/STABLE availability uses ``base``,
    while stale-ish means base STALE/SUSPECT or state CONFLICT.  It intentionally
    excludes trust.conflict and does not implement the full observable policy.
    Question-set truth is not an argument to this function.
    """
    selected_docs = sorted({doc_path(ref) for ref in evidence_refs})
    missing = [doc for doc in selected_docs if doc not in manifest_states]
    _require(not missing, f"selected docs missing from reference manifest: {missing[:3]}")

    def base(doc: str) -> str:
        return manifest_states[doc].human_label or manifest_states[doc].state

    available = sorted(
        doc for doc in selected_docs if base(doc) in {"CURRENT", "STABLE"}
    )
    staleish = sorted(
        doc
        for doc in selected_docs
        if base(doc) in {"STALE", "SUSPECT"}
        or manifest_states[doc].state == "CONFLICT"
    )
    if not available and staleish:
        return True, f"no_current_or_stable_and_staleish_present:{','.join(staleish)}"
    return False, "current_or_stable_present" if available else "no_staleish_document_present"


def evaluate_strategy_row(
    spec: StrategySpec,
    probe: ProbeRow,
    reference: ReferenceQuestion,
    manifest_states: Mapping[str, ManifestState],
    relations: Sequence[ConflictRelation],
) -> tuple[str, str, bool, str | None, bool]:
    if spec.conflict_source == "relation":
        policy_conflict, conflict_reason = relation_conflict(
            probe.evidence_refs, reference.candidates, relations
        )
        action, reason = trigger_action(
            gate=1,
            answer_credit=probe.answer_credit,
            conflict_flag=policy_conflict,
            num_evidence=len(probe.evidence_refs),
            bands=spec.bands,
        )
        return action, f"{conflict_reason}; {reason}", policy_conflict, None, False

    if spec.a4_liveness:
        should_abstain, liveness_reason = liveness_a4(probe.evidence_refs, manifest_states)
        if should_abstain:
            return (
                "A4",
                f"a4_liveness:{liveness_reason}",
                probe.conflict_flag,
                "a4_liveness",
                bool(probe.conflict_flag),
            )

    action, reason = trigger_action(
        gate=1,
        answer_credit=probe.answer_credit,
        conflict_flag=probe.conflict_flag,
        num_evidence=len(probe.evidence_refs),
        bands=spec.bands,
    )
    return action, reason, probe.conflict_flag, None, False


def build_strategy_rows(
    spec: StrategySpec,
    probes: Sequence[ProbeRow],
    references: Mapping[str, ReferenceQuestion],
    manifest_states: Mapping[str, ManifestState],
    relations: Sequence[ConflictRelation],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for probe in probes:
        action, reason, policy_conflict, override, conflict_bypassed = evaluate_strategy_row(
            spec, probe, references[probe.qid], manifest_states, relations
        )
        rows.append(
            {
                "id": probe.qid,
                "expected": probe.expected_action,
                "observed": action,
                "routing_kind": action_routing_kind(probe.expected_action, action),
                "reason": reason,
                "answer_credit": probe.answer_credit,
                "conflict_flag": probe.conflict_flag,
                "policy_conflict_flag": policy_conflict,
                "conflict_bypassed_by_a4": conflict_bypassed,
                "evidence_count": len(probe.evidence_refs),
                "changed_vs_baseline": action != probe.recorded_action,
                "policy_override": override,
            }
        )
    return rows


def derive_result_row(probe: ProbeRow, strategy_row: Mapping[str, Any]) -> dict[str, Any]:
    derived = dict(probe.raw)
    derived["action"] = strategy_row["observed"]
    derived["reason"] = strategy_row["reason"]
    return derived


def summarize_strategy(
    probes: Sequence[ProbeRow], rows: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    expected_counts = Counter(probe.expected_action for probe in probes)
    observed_counts = Counter(str(row["observed"]) for row in rows)
    exact = sum(row["expected"] == row["observed"] for row in rows)
    correct: dict[str, dict[str, Any]] = {}
    for action in ("A0", "A3", "A4"):
        numerator = sum(
            row["expected"] == action and row["observed"] == action for row in rows
        )
        denominator = expected_counts.get(action, 0)
        correct[f"{action}_correct"] = {
            "n": numerator,
            "N": denominator,
            "rate": ratio(numerator, denominator),
        }
    routing_rows = [row for row in rows if routing_is_error(str(row["routing_kind"]))]
    return {
        "exact_action": {"n": exact, "N": len(rows), "rate": ratio(exact, len(rows))},
        **correct,
        "routing_error_total": len(routing_rows),
        "routing_error_buckets": dict(
            sorted(Counter(str(row["routing_kind"]) for row in routing_rows).items())
        ),
        "routing_kind_counts": dict(
            sorted(Counter(str(row["routing_kind"]) for row in rows).items())
        ),
        "expected_action_counts": dict(sorted(expected_counts.items())),
        "observed_action_counts": dict(sorted(observed_counts.items())),
        "changed_qids": [str(row["id"]) for row in rows if row["changed_vs_baseline"]],
        "changed_count": sum(bool(row["changed_vs_baseline"]) for row in rows),
    }


def _compute_selected_guardrails(
    selected_refs_by_qid: Mapping[str, Sequence[str]],
    references: Mapping[str, ReferenceQuestion],
    project_domains: Mapping[str, str],
    gov_questions: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    _require(set(selected_refs_by_qid) == set(EXPECTED_QIDS), "guardrail qid set must be Q1..Q18")
    gt_questions = 0
    current_hit = 0
    current_expected = 0
    noise = 0
    out_of_domain = 0
    selected = 0
    crosstalk_questions = 0
    crosstalk_citations = 0
    crosstalk_citations_total = 0

    for qid in EXPECTED_QIDS:
        refs = selected_refs_by_qid[qid]
        _require(
            isinstance(refs, (list, tuple))
            and len(refs) == 6
            and all(isinstance(ref, str) and ref.strip() for ref in refs),
            f"guardrail {qid}: evidence_refs must contain 6 non-empty strings",
        )
        _require(len(set(refs)) == 6, f"guardrail {qid}: evidence_refs contains duplicates")
        reference = references[qid]
        for field_name in (
            "project_ids",
            "gt_flags",
            "noise_flags",
            "out_of_domain_flags",
        ):
            _require(
                isinstance(getattr(reference, field_name), Mapping),
                f"reference export {qid}: candidate {field_name} are missing",
            )
        domain = project_domains.get(qid)
        _require(
            isinstance(domain, str) and domain.strip(),
            f"gov question {qid}: project_domain must be a non-empty string",
        )
        gov = gov_questions[qid].get("gov")
        _require(isinstance(gov, dict), f"gov question {qid}: gov must be an object")
        current_refs = gov.get("current_doc_refs")
        _require(
            isinstance(current_refs, list)
            and all(isinstance(ref, str) and ref.strip() for ref in current_refs),
            f"gov question {qid}: current_doc_refs must be a list of strings",
        )

        selected_docs = {doc_path(ref) for ref in refs}
        current_expected += len(current_refs)
        current_hit += sum(1 for ref in current_refs if doc_path(ref) in selected_docs)
        question_gt = False
        question_crosstalk = 0
        for ref in refs:
            _require(
                ref in reference.candidates,
                f"reference export {qid}: selected ref missing from candidates: {ref!r}",
            )
            project_id = reference.project_ids.get(ref)
            gt = reference.gt_flags.get(ref)
            noise_flag = reference.noise_flags.get(ref)
            out_of_domain_flag = reference.out_of_domain_flags.get(ref)
            _require(
                isinstance(project_id, str) and project_id.strip(),
                f"reference export {qid}: selected candidate project_id is missing for {ref!r}",
            )
            _require(isinstance(gt, bool), f"reference export {qid}: candidate gt is missing")
            _require(
                isinstance(noise_flag, bool),
                f"reference export {qid}: candidate noise is missing",
            )
            _require(
                isinstance(out_of_domain_flag, bool),
                f"reference export {qid}: candidate out-of-domain flag is missing",
            )
            selected += 1
            question_gt = question_gt or gt
            noise += int(noise_flag)
            out_of_domain += int(out_of_domain_flag)
            crosstalk_citations_total += 1
            if project_id != domain:
                question_crosstalk += 1
        gt_questions += int(question_gt)
        crosstalk_citations += question_crosstalk
        crosstalk_questions += int(question_crosstalk > 0)

    _require(selected == 108, "guardrail selected-evidence denominator must be 108")
    _require(
        crosstalk_citations_total == 108,
        "guardrail crosstalk citation denominator must be 108",
    )
    return {
        "gt_in_final6": {
            "n": gt_questions,
            "N": len(EXPECTED_QIDS),
            "rate": ratio(gt_questions, len(EXPECTED_QIDS)),
        },
        "current_doc_recall": {
            "ref_hit": current_hit,
            "ref_expected": current_expected,
            "ref_rate": ratio(current_hit, current_expected),
        },
        "noise_selected": noise,
        "crosstalk": {
            "questions": crosstalk_questions,
            "questions_total": len(EXPECTED_QIDS),
            "citations": crosstalk_citations,
            "citations_total": crosstalk_citations_total,
            "question_rate": ratio(crosstalk_questions, len(EXPECTED_QIDS)),
            "citation_rate": ratio(crosstalk_citations, crosstalk_citations_total),
            "definition": "selected reference candidate project_id != question project_domain",
        },
        "out_of_domain_by_project_id": {
            "n": out_of_domain,
            "N": selected,
            "rate": ratio(out_of_domain, selected),
        },
        "selected_evidence_total": selected,
        "questions": len(EXPECTED_QIDS),
    }


def build_reference_guardrails(
    references: Mapping[str, ReferenceQuestion],
    reference_summary: Mapping[str, Any],
    project_domains: Mapping[str, str],
    gov_questions: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    baseline = reference_summary.get("baseline")
    _require(isinstance(baseline, dict), "reference export summary.baseline must be an object")
    summary_gt = baseline.get("gt_in_final_6")
    _require(isinstance(summary_gt, dict), "reference baseline gt_in_final_6 is missing")
    _require(
        summary_gt.get("n") == 18 and summary_gt.get("N") == 18,
        "reference baseline GT guardrail must be 18/18",
    )
    computed = _compute_selected_guardrails(
        {qid: references[qid].baseline_refs for qid in EXPECTED_QIDS},
        references,
        project_domains,
        gov_questions,
    )
    _require(computed["gt_in_final6"]["n"] == 18, "recomputed reference GT must be 18/18")
    _require(
        computed["current_doc_recall"]["ref_hit"] == 12
        and computed["current_doc_recall"]["ref_expected"] == 16,
        "recomputed reference current recall must be 12/16",
    )
    _require(computed["noise_selected"] == 2, "recomputed reference noise must be 2")
    _require(
        computed["crosstalk"]["questions"] == 0
        and computed["crosstalk"]["citations"] == 0,
        "recomputed reference crosstalk must be zero",
    )
    _require(
        computed["out_of_domain_by_project_id"]["n"] == 0,
        "recomputed reference out-of-domain must be zero",
    )

    # Cross-check the question-arm aggregates exported by the zero-LLM scan.
    arm_metrics = reference_summary.get("_question_arm_metrics")
    _require(isinstance(arm_metrics, dict), "reference question arm metrics are missing")
    _require(
        arm_metrics.get("current_hit") == computed["current_doc_recall"]["ref_hit"]
        and arm_metrics.get("current_expected")
        == computed["current_doc_recall"]["ref_expected"]
        and arm_metrics.get("noise") == computed["noise_selected"]
        and arm_metrics.get("out_of_domain_by_project_id")
        == computed["out_of_domain_by_project_id"]["n"]
        and arm_metrics.get("selected") == computed["selected_evidence_total"],
        "reference arm metrics do not match candidate-derived guardrails",
    )

    noise_metric = baseline.get("low_relevance_noise_entry_rate")
    raw_crosstalk = baseline.get("crosstalk_question_rate")
    raw_out_domain_rate = baseline.get("evidence_out_of_domain_rate")
    _require(isinstance(noise_metric, dict) and noise_metric.get("n") == 2, "noise summary must be 2")
    _require(isinstance(raw_crosstalk, dict), "raw crosstalk artifact is missing")
    _require(isinstance(raw_out_domain_rate, dict), "raw out-domain artifact is missing")
    raw_reason = (
        "not_applicable_artifact: gov-probe compares project_domain with the "
        "SourceRef first path segment (docs/README), not candidate project_id"
    )
    return {
        "source": (
            "per-question-export.json reference candidates and arms.baseline plus "
            "gov questions.project_domain/current_doc_refs"
        ),
        **computed,
        "low_relevance_noise_entry_rate": noise_metric,
        "raw_disclosure": {
            "crosstalk_question_rate": {
                **raw_crosstalk,
                "status": "not_applicable_artifact",
                "reason": raw_reason,
            },
            "evidence_out_of_domain_rate": {
                **raw_out_domain_rate,
                "status": "not_applicable_artifact",
                "reason": raw_reason,
            },
        },
    }


def evaluate_derived_guardrails(
    derived: Mapping[str, Mapping[str, Any]],
    references: Mapping[str, ReferenceQuestion],
    project_domains: Mapping[str, str],
    gov_questions: Mapping[str, Mapping[str, Any]],
    baseline_guardrails: Mapping[str, Any],
) -> tuple[dict[str, Any], bool]:
    selected_refs = {qid: derived[qid].get("evidence_refs") for qid in EXPECTED_QIDS}
    for qid, refs in selected_refs.items():
        _require(
            isinstance(refs, (list, tuple)),
            f"derived {qid}: evidence_refs must be a list",
        )
    refs_unchanged = all(
        tuple(selected_refs[qid]) == references[qid].baseline_refs
        for qid in EXPECTED_QIDS
    )
    _require(
        refs_unchanged,
        "derived evidence_refs differ from reference baseline refs; refusing to write report",
    )
    computed = _compute_selected_guardrails(
        selected_refs, references, project_domains, gov_questions
    )
    metrics_unchanged = all(
        computed[key] == baseline_guardrails[key] for key in GUARDRAIL_METRIC_KEYS
    )
    unchanged = refs_unchanged and metrics_unchanged
    _require(
        unchanged,
        "derived guardrail metrics drifted from reference baseline; refusing to write report",
    )
    guardrails = {
        "source": "recomputed from this strategy's derived evidence_refs",
        **computed,
        "low_relevance_noise_entry_rate": baseline_guardrails[
            "low_relevance_noise_entry_rate"
        ],
        "raw_disclosure": baseline_guardrails["raw_disclosure"],
        "unchanged_vs_reference_baseline": unchanged,
    }
    return guardrails, unchanged


def build_recommendation(strategy_summaries: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    baseline = strategy_summaries["baseline"]
    evaluations: list[dict[str, Any]] = []
    for name, summary in strategy_summaries.items():
        improved: list[str] = []
        regressed: list[str] = []
        for criterion in ("exact_action", "A0_correct", "A3_correct", "A4_correct"):
            if summary[criterion]["n"] > baseline[criterion]["n"]:
                improved.append(criterion)
            elif summary[criterion]["n"] < baseline[criterion]["n"]:
                regressed.append(criterion)
        if summary["routing_error_total"] < baseline["routing_error_total"]:
            improved.append("routing_error_total")
        elif summary["routing_error_total"] > baseline["routing_error_total"]:
            regressed.append("routing_error_total")
        guardrails_passed = bool(summary.get("guardrails_passed"))
        no_regression = not regressed
        candidate = (
            name != "baseline"
            and len(improved) >= 2
            and no_regression
            and guardrails_passed
        )
        evaluations.append(
            {
                "strategy": name,
                "improved_criteria": improved,
                "improved_criteria_count": len(improved),
                "regressed_criteria": regressed,
                "no_regression": no_regression,
                "guardrails_passed": guardrails_passed,
                "candidate": candidate,
            }
        )
    candidates = [item for item in evaluations if item["candidate"]]
    candidates.sort(
        key=lambda item: (
            -item["improved_criteria_count"],
            -strategy_summaries[item["strategy"]]["exact_action"]["n"],
            -strategy_summaries[item["strategy"]]["A0_correct"]["n"],
            -strategy_summaries[item["strategy"]]["A4_correct"]["n"],
            strategy_summaries[item["strategy"]]["routing_error_total"],
            item["strategy"],
        )
    )
    recommended = candidates[0]["strategy"] if candidates else None
    return {
        "rule": (
            "candidate iff at least 2 primary criteria improve, no primary "
            "criterion regresses (exact/A0/A3/A4 cannot decrease and "
            "routing_error_total cannot increase), and guardrails pass"
        ),
        "minimum_improvements": 2,
        "criteria": list(PRIMARY_CRITERIA),
        "recommended": recommended,
        "candidates": candidates,
        "evaluations": evaluations,
        "selection_rule": (
            "most improved criteria, then exact_action, A0_correct, A4_correct, "
            "routing_error_total, then name"
        ),
    }


def _strategy_manifest_item(spec: StrategySpec) -> dict[str, Any]:
    return {
        "name": spec.name,
        "bands": {
            "answer": spec.bands.answer,
            "caveat": spec.bands.caveat,
            "clarify": spec.bands.clarify,
        },
        "conflict_source": spec.conflict_source,
        "a4_liveness": spec.a4_liveness,
        "definition": spec.definition,
    }


def _b1_metric_view(summary: Mapping[str, Any]) -> dict[str, Any]:
    metrics = summary["metrics"]
    coverage = summary["stale_warning_coverage"]
    return {
        "metrics": metrics,
        "action_routing": summary["action_routing"],
        "stale_warning_coverage": coverage,
        "stale_warning_view": {
            "applicable_num": metrics["stale_warning_present"]["num"],
            "applicable_denominator": coverage["applicable_denominator"],
            "applicable_rate": metrics["stale_warning_present"]["rate"],
            "not_applicable": coverage["not_applicable"],
            "all_labeled_num": metrics["stale_warning_present_all_labeled"]["num"],
            "all_labeled_denominator": metrics["stale_warning_present_all_labeled"]["den"],
            "all_labeled_rate": metrics["stale_warning_present_all_labeled"]["rate"],
            "note": (
                "Derived results change action/reason only. A3/A4 exemptions change "
                "the applicable denominator, so compare applicable and all-labeled "
                "views together; a rate change alone is not coverage improvement."
            ),
        },
    }


def render_summary_markdown(summary: Mapping[str, Any]) -> str:
    validation = summary["validation"]
    guardrails = summary["guardrails"]
    recommendation = summary["recommendation"]

    def format_rate(value: float | None) -> str:
        return "N/A" if value is None else f"{value * 100:.2f}%"

    lines = [
        "# GV1 action policy shadow sweep",
        "",
        f"- generated_at: `{summary['generated_at']}`",
        "- 范围: 18 题离线 shadow sweep；0 LLM；未改生产 Go/config；未改原始结果。",
        f"- 校验: qids **{validation['qids']}**，refs 完全一致 **{validation['refs_equal']}**，"
        f"baseline bands 复现 recorded action **{validation['baseline_actions_reproduced']}/18**。",
        "",
        "## 核心指标",
        "",
        "| strategy | exact | A0 | A3 | A4 | routing errors | changed | B1 routing errors | candidate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    candidate_names = {item["strategy"] for item in recommendation["candidates"]}
    for name, item in summary["strategies"].items():
        exact = item["exact_action"]
        a0 = item["A0_correct"]
        a3 = item["A3_correct"]
        a4 = item["A4_correct"]
        lines.append(
            f"| {name} | {exact['n']}/{exact['N']} | {a0['n']}/{a0['N']} | "
            f"{a3['n']}/{a3['N']} | {a4['n']}/{a4['N']} | {item['routing_error_total']} | "
            f"{item['changed_count']} | {item['b1']['metrics']['action_routing_error']['num']} | "
            f"{'yes' if name in candidate_names else 'no'} |"
        )
    lines.extend(
        [
            "",
            "## 推荐判定",
            "",
            f"- 规则: {recommendation['rule']}。",
            f"- recommended: **{recommendation['recommended'] or 'none'}**。",
            "- 各策略改善/退化数量:",
        ]
    )
    for item in recommendation["evaluations"]:
        lines.append(
            f"  - {item['strategy']}: 改善 **{item['improved_criteria_count']}** "
            f"`{item['improved_criteria']}`；退化 `{item['regressed_criteria']}`；"
            f"no_regression={item['no_regression']}；guardrails={item['guardrails_passed']}。"
        )
    lines.extend(
        [
            "",
            "## 护栏（reference baseline 零 LLM，策略不改证据）",
            "",
            f"- GT: **{guardrails['gt_in_final6']['n']}/{guardrails['gt_in_final6']['N']}**；"
            f"current recall: **{guardrails['current_doc_recall']['ref_hit']}/"
            f"{guardrails['current_doc_recall']['ref_expected']}**；noise: **{guardrails['noise_selected']}**。",
            f"- 真实 crosstalk: **{guardrails['crosstalk']['questions']}/"
            f"{guardrails['crosstalk']['questions_total']} questions**，"
            f"**{guardrails['crosstalk']['citations']}/{guardrails['crosstalk']['citations_total']} citations**。",
            f"- out-of-domain: **{guardrails['out_of_domain_by_project_id']['n']}/"
            f"{guardrails['out_of_domain_by_project_id']['N']}**。",
            f"- 全部策略护栏通过: **{summary['guardrail_validation']['all_strategies_pass']}**；"
            f"依据: {summary['guardrail_validation']['reason']}。",
            f"- raw disclosure: crosstalk_question_rate="
            f"`{guardrails['raw_disclosure']['crosstalk_question_rate']['status']}`；"
            f"evidence_out_of_domain_rate="
            f"`{guardrails['raw_disclosure']['evidence_out_of_domain_rate']['status']}`，"
            "均不参与 candidate 判定。",
            "",
            "## B1 stale warning 分母提醒",
            "",
            summary["b1_interpretation"],
            "",
            "| strategy | applicable | N/A | applicable rate | all-labeled |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for name, item in summary["strategies"].items():
        view = item["b1"]["stale_warning_view"]
        lines.append(
            f"| {name} | {view['applicable_num']}/{view['applicable_denominator']} | "
            f"{view['not_applicable']} | {format_rate(view['applicable_rate'])} | "
            f"{view['all_labeled_num']}/{view['all_labeled_denominator']} "
            f"({format_rate(view['all_labeled_rate'])}) |"
        )
    lines.extend(["", "## Changed qids 与路由错误分桶", ""])
    for name, item in summary["strategies"].items():
        lines.append(
            f"- {name}: changed=`{item['changed_qids']}`；"
            f"routing_errors=`{item['routing_error_buckets']}`。"
        )
    lines.extend(
        [
            "",
            "## 口径",
            "",
            "- `conflict_relation` 只取 `relation=='conflict'`；跨文档要求双方选中，自冲突要求同文档至少 2 条 flagged selected candidates；"
            "它是相对 analyze_results 的扩展（后者无 self-conflict dual），当前语料行为无差异。",
            "- `a4_liveness` 是 isolated A4 overlay，不是完整 observable policy：base=human_label or state；"
            "staleish 只看 base STALE/SUSPECT 或 state CONFLICT；A4 优先于 recorded conflict。",
            "- 五个 bands/recorded-conflict 臂均为单变量阈值实验。",
            "- 派生 JSONL 只覆盖 `action`/`reason`，答案、引用、credit、conflict_flag 等字段原样保留。",
            "- B1 复用现有 `evaluate_b1`；205 题基线仅用于 unlabeled N/A。",
            "",
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--action-probe", type=Path, default=ROOT / "results/action-probe.jsonl"
    )
    parser.add_argument(
        "--per-question-export",
        type=Path,
        default=ROOT / "results/per-question-export.json",
    )
    parser.add_argument(
        "--manifest", type=Path, default=ROOT / "manifest/gov-manifest-reference.jsonl"
    )
    parser.add_argument("--corpus", type=Path, default=ROOT / "seed/corpus.toml")
    parser.add_argument(
        "--gov-questions", type=Path, default=ROOT / "questions/gov-bench-v2.jsonl"
    )
    parser.add_argument(
        "--baseline-questions",
        type=Path,
        default=ROOT.parent / "qaq-agent/bench-questions/bench-questions-v0.jsonl",
    )
    parser.add_argument(
        "--output-dir", type=Path, default=ROOT / "results/gv1-action-shadow-sweep"
    )
    parser.add_argument("--generated-at", default=None, help="RFC3339 timestamp for reproducible reports")
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite only known generated artifacts; never delete unknown files",
    )
    return parser


def _artifact_names() -> list[str]:
    names = ["run-manifest.json", "sweep-summary.json", "sweep-summary.md"]
    for spec in STRATEGIES:
        names.extend(
            [
                f"strategy-{spec.name}.jsonl",
                f"b1-{spec.name}.json",
                f"b1-{spec.name}.csv",
                f"b1-{spec.name}.md",
            ]
        )
    return names


def _validate_output_location(output_dir: Path, input_paths: Sequence[Path]) -> None:
    output = output_dir.resolve()
    for input_path in input_paths:
        source = input_path.resolve()
        _require(output != source, f"output_dir must not equal an input file: {source}")
        _require(
            output not in source.parents,
            f"output_dir must not be an ancestor of an input file: {source}",
        )


def _prepare_output_dir(output_dir: Path, input_paths: Sequence[Path], force: bool) -> Path:
    _validate_output_location(output_dir, input_paths)
    if output_dir.exists():
        _require(output_dir.is_dir(), f"output path is not a directory: {output_dir}")
        if any(output_dir.iterdir()) and not force:
            raise EvaluationError(
                f"output directory is not empty: {output_dir}; pass --force to overwrite known artifacts"
            )
    output = ensure_safe_targets(output_dir, _artifact_names(), input_paths)
    output.mkdir(parents=True, exist_ok=True)
    return output


def run(args: argparse.Namespace) -> dict[str, Any]:
    generated_at = normalize_timestamp(args.generated_at)
    input_paths = [
        args.action_probe,
        args.per_question_export,
        args.manifest,
        args.corpus,
        args.gov_questions,
        args.baseline_questions,
    ]
    # Reject unsafe locations and existing non-empty targets before expensive
    # work.  The safe-target check is repeated immediately before writes.
    _validate_output_location(args.output_dir, input_paths)
    if args.output_dir.exists():
        _require(args.output_dir.is_dir(), f"output path is not a directory: {args.output_dir}")
        if any(args.output_dir.iterdir()) and not args.force:
            raise EvaluationError(
                f"output directory is not empty: {args.output_dir}; pass --force to overwrite known artifacts"
            )

    probes = load_probe_rows(args.action_probe)
    references = load_reference_export(args.per_question_export)
    manifest_states = load_manifest_states(args.manifest)
    relations = load_conflict_relations(args.corpus)

    refs_equal = 0
    for probe in probes:
        _require(
            probe.evidence_refs == references[probe.qid].baseline_refs,
            f"action probe refs differ from reference baseline refs for {probe.qid}",
        )
        refs_equal += 1
        for ref in probe.evidence_refs:
            _require(
                doc_path(ref) in manifest_states,
                f"selected doc missing from reference manifest for {probe.qid}: {doc_path(ref)}",
            )

    gov_questions = load_questions(args.gov_questions)
    _require(set(gov_questions) == set(EXPECTED_QIDS), "gov questions qid set must be Q1..Q18")
    for probe in probes:
        _require(
            gov_questions[probe.qid].get("expect_action") == probe.expected_action,
            f"gov question expect_action differs from action probe for {probe.qid}",
        )
    baseline_questions = load_questions(args.baseline_questions)
    _require(len(baseline_questions) == 205, "B1 baseline questions must contain 205 rows")

    reproduced = 0
    for probe in probes:
        action, _ = trigger_action(
            gate=1,
            answer_credit=probe.answer_credit,
            conflict_flag=probe.conflict_flag,
            num_evidence=len(probe.evidence_refs),
            bands=BASELINE_BANDS,
        )
        _require(
            action == probe.recorded_action,
            f"baseline bands do not reproduce recorded action for {probe.qid}: "
            f"expected={probe.recorded_action}, reproduced={action}",
        )
        reproduced += 1

    export = _load_json(args.per_question_export)
    reference_run = next(
        run for run in export["runs"] if run.get("manifest_kind") == "reference"
    )
    reference_summary = dict(reference_run.get("summary") or {})
    reference_questions = reference_run["questions"]
    reference_summary["_question_arm_metrics"] = {
        "current_hit": sum(int(q["arms"]["baseline"]["current_hit"]) for q in reference_questions),
        "current_expected": sum(
            int(q["arms"]["baseline"]["current_expected"]) for q in reference_questions
        ),
        "noise": sum(int(q["arms"]["baseline"]["noise"]) for q in reference_questions),
        "out_of_domain_by_project_id": sum(
            int(q["arms"]["baseline"]["out_of_domain_by_project_id"])
            for q in reference_questions
        ),
        "selected": sum(int(q["arms"]["baseline"]["selected"]) for q in reference_questions),
    }
    project_domains = {
        qid: gov_questions[qid].get("project_domain") for qid in EXPECTED_QIDS
    }
    guardrails = build_reference_guardrails(
        references, reference_summary, project_domains, gov_questions
    )

    strategy_output_rows: dict[str, list[dict[str, Any]]] = {}
    strategy_summaries: dict[str, dict[str, Any]] = {}
    b1_artifacts: dict[str, tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]] = {}

    input_provenance_cache = {
        "action_probe": input_provenance(args.action_probe, len(probes)),
        "gov_questions": input_provenance(args.gov_questions, len(gov_questions)),
        "baseline_questions": input_provenance(args.baseline_questions, len(baseline_questions)),
    }
    for spec in STRATEGIES:
        rows = build_strategy_rows(spec, probes, references, manifest_states, relations)
        derived: dict[str, dict[str, Any]] = {}
        output_rows: list[dict[str, Any]] = []
        for probe, row in zip(probes, rows, strict=True):
            derived_row = derive_result_row(probe, row)
            derived[probe.qid] = derived_row
            # The published per-strategy JSONL is the derived action-probe row
            # plus audit columns.  Existing fields other than action/reason are
            # never overwritten, and B1 receives the pure derived row.
            output_row = dict(derived_row)
            for key, value in row.items():
                if key not in output_row:
                    output_row[key] = value
            output_rows.append(output_row)
        summary = summarize_strategy(probes, rows)
        strategy_guardrails, strategy_guardrails_passed = evaluate_derived_guardrails(
            derived, references, project_domains, gov_questions, guardrails
        )
        summary["guardrails_passed"] = strategy_guardrails_passed
        summary["guardrails"] = strategy_guardrails
        b1_summary, b1_rows, b1_unlabeled = evaluate_b1(
            gov_questions,
            derived,
            baseline_questions,
            generated_at=generated_at,
            provenance={
                "strategy": spec.name,
                **input_provenance_cache,
                "derived_results": {
                    "rows": len(derived),
                    "mutation": "action/reason only",
                    "source": "in-memory derivation from action-probe.jsonl",
                },
            },
            expected_primary_questions=18,
            expected_baseline_questions=205,
        )
        summary["b1"] = _b1_metric_view(b1_summary)
        strategy_output_rows[spec.name] = output_rows
        strategy_summaries[spec.name] = summary
        b1_artifacts[spec.name] = (b1_summary, b1_rows, b1_unlabeled)

    baseline_summary = strategy_summaries["baseline"]
    _require(
        reproduced == 18,
        "baseline strategy must reproduce all 18 recorded actions",
    )
    _require(
        baseline_summary["changed_count"] == 0,
        "baseline strategy must not change any recorded action",
    )

    recommendation = build_recommendation(strategy_summaries)
    summary_doc = {
        "schema_version": "gov-bench-v2-gv1-action-shadow-sweep-v1",
        "generated_at": generated_at,
        "scope": {
            "offline": True,
            "llm_calls": 0,
            "production_code_modified": False,
            "raw_results_modified": False,
            "primary_questions": 18,
            "baseline_questions": 205,
        },
        "validation": {
            "qids": len(probes),
            "refs_equal": refs_equal,
            "baseline_actions_reproduced": reproduced,
            "baseline_exact_action": baseline_summary["exact_action"],
            "evidence_count_per_question": 6,
        },
        "guardrails": guardrails,
        "guardrail_validation": {
            "expected": {
                "gt": "18/18",
                "current_recall": "12/16",
                "noise": 2,
                "crosstalk": "0/18 questions and 0/108 citations",
                "out_domain": "0/108",
            },
            "all_strategies_pass": all(
                item["guardrails_passed"] for item in strategy_summaries.values()
            ),
            "reason": (
                "each strategy's derived evidence_refs were compared with reference "
                "baseline refs, then crosstalk/out-domain/GT/current/noise were "
                "recomputed and required to equal 0/0, 0/108, 18/18, 12/16, 2"
            ),
        },
        "b1_interpretation": (
            "派生结果只改 action/reason。B1 stale warning 的 applicable 分母会随 "
            "A3/A4 豁免变化，必须同时查看 applicable_denominator、not_applicable、"
            "applicable rate 与 all_labeled；不能仅凭 applicable rate 上升解释为覆盖提升。"
        ),
        "strategies": strategy_summaries,
        "recommendation": recommendation,
        "definitions": {
            "exact_action": "strict expected == observed action",
            "A0_correct": "expected A0 and observed A0",
            "A3_correct": "expected A3 and observed A3",
            "A4_correct": "expected A4 and observed A4",
            "routing_error_total": "count of action_routing_kind values that are not routing_ok/unknown",
            "changed_vs_baseline": "observed action differs from recorded action-probe action",
            "conflict_flag": "original action-probe conflict_flag; policy_conflict_flag preserves the value used by the policy",
            "conflict_bypassed_by_a4": (
                "true only when the isolated A4 liveness overlay takes priority "
                "over an original probe.conflict_flag=true"
            ),
            "a4_liveness": (
                "isolated A4 overlay, not the full observable policy; "
                "base=human_label or state; staleish is base STALE/SUSPECT or "
                "state CONFLICT; A4 has priority over recorded conflict"
            ),
            "conflict_relation": (
                "only relation=='conflict'; cross-doc requires both selected docs; "
                "self-conflict requires >=2 flagged selected candidates in one doc; "
                "extends analyze_results, which has no self-conflict dual"
            ),
            "crosstalk": (
                "selected reference candidate project_id != gov question project_domain; "
                "raw gov-probe crosstalk/out-domain rates are not_applicable_artifact"
            ),
        },
        "artifacts": _artifact_names(),
    }

    output_dir = _prepare_output_dir(args.output_dir, input_paths, args.force)
    for spec in STRATEGIES:
        write_jsonl(output_dir / f"strategy-{spec.name}.jsonl", strategy_output_rows[spec.name])
    for spec in STRATEGIES:
        b1_summary, b1_rows, _ = b1_artifacts[spec.name]
        write_json(output_dir / f"b1-{spec.name}.json", b1_summary)
        write_csv(output_dir / f"b1-{spec.name}.csv", b1_rows, B1_QUESTION_FIELDS)
        write_text(
            output_dir / f"b1-{spec.name}.md",
            render_b1_markdown(b1_summary, b1_rows),
        )
    write_json(output_dir / "sweep-summary.json", summary_doc)
    write_text(output_dir / "sweep-summary.md", render_summary_markdown(summary_doc))

    result_hashes = {
        name: sha256_file(output_dir / name)
        for name in _artifact_names()
        if name != "run-manifest.json"
    }
    manifest = {
        "schema_version": "gov-bench-v2-gv1-action-shadow-sweep-manifest-v1",
        "generated_at": generated_at,
        "scope": summary_doc["scope"],
        "inputs": {
            "action_probe": input_provenance(args.action_probe, len(probes)),
            "per_question_export": input_provenance(args.per_question_export),
            "reference_manifest": input_provenance(args.manifest),
            "corpus": input_provenance(args.corpus),
            "gov_questions": input_provenance(args.gov_questions, len(gov_questions)),
            "baseline_questions": input_provenance(args.baseline_questions, len(baseline_questions)),
        },
        "scripts": {
            "gv1_action_shadow_sweep": input_provenance(Path(__file__).resolve()),
            "b1_current_stale": input_provenance(ANSWER_QUALITY_DIR / "b1_current_stale.py"),
            "answer_quality_evaluate": input_provenance(ANSWER_QUALITY_DIR / "evaluate.py"),
            "answer_quality_common": input_provenance(ANSWER_QUALITY_DIR / "common.py"),
            "credit_trigger_reference": input_provenance(
                ROOT.parent / "qaq-agent/internal/credit/credit.go"
            ),
        },
        "strategies": [_strategy_manifest_item(spec) for spec in STRATEGIES],
        "validation": summary_doc["validation"],
        "guardrails": guardrails,
        "result_hashes": result_hashes,
        "result_hash_scope": (
            "30 payload files written by this sweep before run-manifest.json; "
            "run-manifest self-hash is excluded to avoid recursion"
        ),
        "artifacts": _artifact_names(),
        "followup": {
            "path": "b1-b2/",
            "generator": "qaq-agent/bench-results/analysis/answer-quality/evaluate.py",
            "included_in_result_hashes": False,
            "note": (
                "evaluate.py is a separate follow-up run after this sweep; "
                "b1-b2 is excluded and this manifest does not endorse its contents"
            ),
        },
    }
    write_json(output_dir / "run-manifest.json", manifest)

    return {
        "status": "ok",
        "generated_at": generated_at,
        "output_dir": str(output_dir.resolve()),
        "recommended": recommendation["recommended"],
        "baseline_actions_reproduced": reproduced,
        "baseline_exact_action": baseline_summary["exact_action"],
        "strategies": {
            name: {
                "exact_action": item["exact_action"],
                "A0_correct": item["A0_correct"],
                "A3_correct": item["A3_correct"],
                "A4_correct": item["A4_correct"],
                "routing_error_total": item["routing_error_total"],
                "changed_count": item["changed_count"],
                "improved_criteria_count": next(
                    evaluation["improved_criteria_count"]
                    for evaluation in recommendation["evaluations"]
                    if evaluation["strategy"] == name
                ),
            }
            for name, item in strategy_summaries.items()
        },
        "artifact_count": len(_artifact_names()),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except (EvaluationError, ValueError, OSError, KeyError, StopIteration, TypeError) as exc:
        print(
            compact_json(
                {
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                }
            ),
            file=sys.stderr,
        )
        return 2
    print(compact_json(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
