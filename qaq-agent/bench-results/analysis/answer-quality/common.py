"""Shared, standard-library-only helpers for the offline answer-quality evaluation.

The functions in this module are deliberately read-only with respect to benchmark
inputs.  All report writes are atomic replacements inside the requested output
directory.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


class EvaluationError(RuntimeError):
    """A fail-closed input, provenance, or output error."""


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    path = Path(path)
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line_no, line in enumerate(handle, 1):
                text = line.strip()
                if not text:
                    continue
                try:
                    value = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise EvaluationError(
                        f"invalid JSON in {path} line {line_no}: {exc.msg}"
                    ) from exc
                if not isinstance(value, dict):
                    raise EvaluationError(
                        f"expected a JSON object in {path} line {line_no}"
                    )
                rows.append(value)
    except OSError as exc:
        raise EvaluationError(f"read {path}: {exc}") from exc
    return rows


def load_questions(path: str | Path) -> dict[str, dict[str, Any]]:
    rows = load_jsonl(path)
    questions: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows, 1):
        qid = str(row.get("id") or "").strip()
        if not qid:
            raise EvaluationError(f"question row {index} in {path} has no id")
        if qid in questions:
            raise EvaluationError(f"duplicate question id {qid!r} in {path}")
        questions[qid] = row
    return questions


def load_results(path: str | Path) -> dict[str, dict[str, Any]]:
    rows = load_jsonl(path)
    results: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows, 1):
        qid = str(row.get("qid") or row.get("id") or "").strip()
        if not qid:
            raise EvaluationError(f"result row {index} in {path} has no qid/id")
        if qid in results:
            raise EvaluationError(f"duplicate result qid {qid!r} in {path}")
        results[qid] = row
    return results


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    try:
        with Path(path).open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
    except OSError as exc:
        raise EvaluationError(f"hash {path}: {exc}") from exc
    return digest.hexdigest()


def normalize_timestamp(value: str | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvaluationError(f"invalid --generated-at {value!r}; use RFC3339") from exc
    if parsed.tzinfo is None:
        raise EvaluationError("--generated-at must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def input_provenance(path: str | Path, rows: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {
        "path": str(Path(path).resolve()),
        "sha256": sha256_file(path),
    }
    if rows is not None:
        item["rows"] = rows
    return item


def doc_path(ref: str) -> str:
    """Go bench.docPrefix equivalent: strip #anchor, trim, backslash -> slash."""
    return ref.split("#", 1)[0].strip().replace("\\", "/")


def split_ref(ref: str) -> tuple[str, str]:
    """Exact Go bench.splitRef behavior (no path normalization in strict mode)."""
    if "#" not in ref:
        return ref, ""
    return tuple(ref.split("#", 1))  # type: ignore[return-value]


def split_anchor(anchor: str) -> tuple[str, str]:
    """Exact Go bench.splitAnchor behavior: split at the last tilde."""
    if "~" in anchor:
        base, idx = anchor.rsplit("~", 1)
        return base, idx
    return anchor, ""


def strict_ref_match(expect_ref: str, cite_ref: str) -> tuple[bool, str]:
    """Return (matched, mode) using bench.RefMatched's exact semantics."""
    if expect_ref == cite_ref:
        return True, "exact"
    expect_doc, expect_anchor = split_ref(expect_ref)
    cite_doc, cite_anchor = split_ref(cite_ref)
    if expect_doc != cite_doc:
        return False, "none"
    if expect_anchor == "":
        return True, "strict_doc"
    if expect_anchor == cite_anchor:
        return True, "strict_anchor"
    expect_base, _ = split_anchor(expect_anchor)
    cite_base, _ = split_anchor(cite_anchor)
    if expect_base and expect_base == cite_base:
        return True, "strict_anchor_base"
    return False, "none"


@dataclass(frozen=True)
class RefMatch:
    matched: bool
    mode: str
    expect_ref: str
    cite_ref: str


class FamilyIndex:
    """Read-only alias/duplicate connected components, matching bench.LoadFamily.

    Only paths participating in an alias/duplicate edge are in ``roots``.  This
    detail matters: family fallback requires both paths to be present, just as
    in Go.  conflict/supersede edges are counted for provenance but never unioned.
    """

    def __init__(
        self,
        roots: dict[str, str],
        *,
        db_path: str | Path,
        entries: int,
        relations: int,
        alias_duplicate_edges: int,
        skipped_missing_endpoint: int,
    ) -> None:
        self.roots = dict(roots)
        self.db_path = str(Path(db_path).resolve())
        self.entries = entries
        self.relations = relations
        self.alias_duplicate_edges = alias_duplicate_edges
        self.skipped_missing_endpoint = skipped_missing_endpoint
        self._provenance_cache: dict[str, Any] | None = None

    @property
    def component_count(self) -> int:
        return len(set(self.roots.values()))

    def match(self, expect_ref: str, cite_ref: str) -> RefMatch:
        matched, mode = strict_ref_match(expect_ref, cite_ref)
        if matched:
            return RefMatch(True, mode, expect_ref, cite_ref)
        expect_doc = doc_path(expect_ref)
        cite_doc = doc_path(cite_ref)
        expect_root = self.roots.get(expect_doc)
        cite_root = self.roots.get(cite_doc)
        if expect_root is not None and cite_root is not None and expect_root == cite_root:
            return RefMatch(True, "family", expect_ref, cite_ref)
        return RefMatch(False, "none", expect_ref, cite_ref)

    def provenance(self) -> dict[str, Any]:
        if self._provenance_cache is None:
            wal_path = Path(self.db_path + "-wal")
            self._provenance_cache = {
                "path": self.db_path,
                "sha256": sha256_file(self.db_path),
                "matching": "bench.RefMatchedWithFamily",
                "family_relations": ["alias", "duplicate"],
                "excluded_relations": ["conflict", "supersede"],
                "entries": self.entries,
                "relations": self.relations,
                "alias_duplicate_edges": self.alias_duplicate_edges,
                "skipped_missing_endpoint_edges": self.skipped_missing_endpoint,
                "paths_in_family": len(self.roots),
                "components": self.component_count,
                "wal": (
                    {"path": str(wal_path.resolve()), "sha256": sha256_file(wal_path)}
                    if wal_path.is_file()
                    else None
                ),
                "anchor_semantics": (
                    "same-doc matching is strict first (doc-level GT accepts a chunk; "
                    "chunk GT requires the same anchor base, unnamed chunks by index); "
                    "only a strict miss may use same-family doc fallback"
                ),
            }
        return dict(self._provenance_cache)


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        if item not in self.parent:
            self.parent[item] = item
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:
            next_item = self.parent[item]
            self.parent[item] = root
            item = next_item
        return root

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root == right_root:
            return
        if left_root < right_root:
            self.parent[right_root] = left_root
        else:
            self.parent[left_root] = right_root


def load_family(db_path: str | Path) -> FamilyIndex:
    """Load bench.db family relations through a read-only SQLite connection."""
    if not str(db_path).strip():
        raise EvaluationError("family db path is required")
    path = Path(db_path)
    if not path.is_file():
        raise EvaluationError(f"family db does not exist: {path}")
    union_find = _UnionFind()
    id_to_path: dict[str, str] = {}
    involved: set[str] = set()
    relation_count = 0
    edge_count = 0
    skipped = 0
    uri = path.resolve().as_uri() + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=10.0)
    except sqlite3.Error as exc:
        raise EvaluationError(f"open family db {path}: {exc}") from exc
    try:
        connection.execute("PRAGMA query_only = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            cursor = connection.execute("SELECT id, path FROM entries")
            for entry_id, entry_path in cursor:
                if not isinstance(entry_id, str) or not isinstance(entry_path, str):
                    raise EvaluationError("family db entries.id/path must be non-NULL text")
                normalized = doc_path(entry_path)
                if normalized:
                    id_to_path[entry_id] = normalized
        except sqlite3.Error as exc:
            raise EvaluationError(f"query family db entries: {exc}") from exc
        try:
            cursor = connection.execute(
                "SELECT from_id, to_id, relation FROM relations"
            )
            for from_id, to_id, relation in cursor:
                relation_count += 1
                if relation not in ("alias", "duplicate"):
                    continue
                edge_count += 1
                from_path = id_to_path.get(from_id)
                to_path = id_to_path.get(to_id)
                if from_path is None or to_path is None:
                    skipped += 1
                    continue
                union_find.union(from_path, to_path)
                involved.add(from_path)
                involved.add(to_path)
        except sqlite3.Error as exc:
            raise EvaluationError(f"query family db relations: {exc}") from exc
    except sqlite3.Error as exc:
        raise EvaluationError(f"read family db {path}: {exc}") from exc
    finally:
        connection.close()
    roots = {item: union_find.find(item) for item in involved}
    return FamilyIndex(
        roots,
        db_path=path,
        entries=len(id_to_path),
        relations=relation_count,
        alias_duplicate_edges=edge_count,
        skipped_missing_endpoint=skipped,
    )


def matching_citations(
    expect_refs: Sequence[str], citations: Sequence[Mapping[str, Any]], family: FamilyIndex
) -> list[dict[str, Any]]:
    """Auditable one-row-per-citation GT matches (all matching GT refs retained)."""
    matches: list[dict[str, Any]] = []
    for citation in citations:
        cite_ref = str(citation.get("source_ref") or "")
        if not cite_ref:
            continue
        matched_expect: list[str] = []
        modes: list[str] = []
        for expect_ref in expect_refs:
            result = family.match(expect_ref, cite_ref)
            if result.matched:
                matched_expect.append(expect_ref)
                modes.append(result.mode)
        if matched_expect:
            matches.append(
                {
                    "source_ref": cite_ref,
                    "matched_expect_refs": matched_expect,
                    "match_modes": modes,
                }
            )
    return matches


def gt_present_evidence(
    expect_refs: Sequence[str],
    evidence_refs: Sequence[str],
    family: FamilyIndex,
) -> list[dict[str, Any]]:
    matches: list[dict[str, Any]] = []
    for evidence_ref in evidence_refs:
        matched_expect: list[str] = []
        modes: list[str] = []
        for expect_ref in expect_refs:
            result = family.match(expect_ref, evidence_ref)
            if result.matched:
                matched_expect.append(expect_ref)
                modes.append(result.mode)
        if matched_expect:
            matches.append(
                {
                    "evidence_ref": evidence_ref,
                    "matched_expect_refs": matched_expect,
                    "match_modes": modes,
                }
            )
    return matches


def ratio(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 6)


def metric(numerator: int, denominator: int, definition: str) -> dict[str, Any]:
    return {
        "num": numerator,
        "den": denominator,
        "rate": ratio(numerator, denominator),
        "status": "measured" if denominator else "N/A",
        "definition": definition,
    }


def _atomic_text(path: Path, write_fn: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_name = handle.name
            write_fn(handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
        temporary_name = None
    except OSError as exc:
        raise EvaluationError(f"write {path}: {exc}") from exc
    finally:
        if temporary_name is not None:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass


def write_json(path: str | Path, value: Any) -> None:
    def write(handle: Any) -> None:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")

    _atomic_text(Path(path), write)


def write_jsonl(path: str | Path, rows: Iterable[Mapping[str, Any]]) -> None:
    def write(handle: Any) -> None:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            handle.write("\n")

    _atomic_text(Path(path), write)


def _csv_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return value


def write_csv(path: str | Path, rows: Sequence[Mapping[str, Any]], fieldnames: Sequence[str]) -> None:
    def write(handle: Any) -> None:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_value(row.get(key)) for key in fieldnames})

    _atomic_text(Path(path), write)


def write_text(path: str | Path, text: str) -> None:
    _atomic_text(Path(path), lambda handle: handle.write(text))


def ensure_safe_targets(
    output_dir: str | Path, filenames: Iterable[str], input_paths: Iterable[str | Path]
) -> Path:
    output = Path(output_dir)
    protected = {Path(path).resolve() for path in input_paths}
    for filename in filenames:
        target = (output / filename).resolve()
        if target in protected:
            raise EvaluationError(f"refusing to overwrite input file: {target}")
    return output


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def markdown_escape(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.2f}%"


WARNING_TERMS: tuple[str, ...] = (
    "历史版本",
    "历史文档",
    "历史结论",
    "历史状态",
    "历史审计",
    "历史口径",
    "旧版",
    "旧文档",
    "旧审计",
    "旧状态",
    "过时",
    "已过期",
    "不再适用",
    "曾经",
    "修复前",
    "待确认",
    "待核实",
    "需确认",
    "需核实",
    "无法确认",
    "不能确认",
    "不足以确认",
    "未能确认",
    "不可确认",
    "无法确定",
    "不能确定",
    "不足以确定",
    "证据缺口",
    "时效",
    "非当前",
    "非现行",
    "不应作为当前",
    "不能作为当前",
    "不可作为当前",
    "核实前",
    "确认前",
    "未消解",
    "口径不一致",
    "存在冲突",
    "文档冲突",
    # Bare 冲突: answers that surface a rule/document conflict say so in the
    # short form (e.g. "检测到规则冲突，请确认以哪条为准").  Without it the
    # warning scan produced false negatives.  The negation guard below keeps
    # denials such as "不构成冲突" from turning into positive warnings.
    "冲突",
)

# "Cannot be confirmed" wording.  These terms are themselves positive
# uncertainty warnings: "无法确认有冲突" / "无法确认两者的冲突" report an
# unconfirmed conflict, they do not deny one.  A negation guard must never
# swallow them (review R1).
UNCERTAINTY_WARNING_TERMS: tuple[str, ...] = (
    "无法确认",
    "不能确认",
    "不足以确认",
    "未能确认",
    "不可确认",
    "无法确定",
    "不能确定",
    "不足以确定",
)

# Negated risk statements must not be read as positive warnings.  The conflict
# guard is kept in sync with the bare 冲突 term above.
#
# Three guards keep the denial scope honest (review R1 + review S2):
#   * ``无(?!法)`` — the bare "无" alternative must not match the "无" of
#     "无法确认…"; "无法确认有冲突" is an unconfirmed conflict, not a denial.
#   * ``_negation_replacement`` — a matched denial span keeps only the
#     uncertainty terms that are *outside* the denial scope; an uncertainty
#     term that modifies the denied noun phrase is dropped with it.
#   * the denial window is wide enough to reach an attributive uncertainty
#     modifier ("未发现无法确认的冲突"), so the nested denial is recognised as
#     one denied phrase instead of leaking a false warning.
NEGATION_PATTERNS: tuple[str, ...] = (
    r"无(?!法)[^。；;\n]{0,12}历史结论证据",
    r"无时效风险",
    r"不存在时效问题",
    r"未见时效风险",
    r"无过期风险",
    # 不构成冲突 / 不存在冲突 / 未发现冲突 / 没有冲突 / 无冲突 / 无文档冲突 …
    #
    # The window (12 characters) is wide enough to reach an attributive
    # uncertainty modifier ("未发现无法确认的冲突", review S2) but still stops
    # at a clause boundary, so only the denied risk phrase is swallowed.
    r"(?:不构成|不存在|未发现|未见|没有|无(?!法))[^。；;\n，、]{0,12}冲突",
)

# Half-negation ("半否定") semantics of the negation guard (review S2).
#
# A denial ("不构成/不存在/未发现/未见/没有/无…") protects the risk noun phrase
# that follows it.  Two readings have to be told apart:
#
#   * the uncertainty term is the predicate of the statement
#     ("无法确认有冲突", "无法确认是否存在冲突", "无法确认两者的冲突"): the answer
#     reports an *unconfirmed* conflict -> positive uncertainty warning.
#   * the uncertainty term modifies the denied noun phrase
#     ("未发现无法确认的冲突" = "no conflict that cannot be confirmed was
#     found"): the modifier sits inside the denial scope, so the statement
#     denies the unconfirmable conflict -> no warning at all.
#
# Review R1 kept the modifier unconditionally and therefore produced a false
# "无法确认" warning for the second reading; review S2 narrows the rule to the
# attributive reading.
NEGATION_SCOPE_RULE = (
    "否定保护范围=否定词后的风险名词短语；不确定性词作谓语（无法确认有冲突/无法确认是否存在冲突）"
    "记为正面不确定性警示；不确定性词作定语修饰被否定的风险名词（未发现无法确认的冲突）属于半否定，"
    "落在否定范围内，整段被保护，不产生“无法确认”假阳性。"
)

# Characters that mark an uncertainty term as an attributive modifier of the
# noun phrase that follows it ("无法确认的冲突").
_ATTRIBUTIVE_MARKERS = "的之"


def uncertainty_terms_outside_denial(span: str) -> list[str]:
    """Uncertainty terms in ``span`` that are *not* covered by the denial.

    A denial protects the risk noun phrase that follows it.  When the noun
    phrase is modified by an uncertainty term ("无法确认的冲突" — a conflict
    that cannot be confirmed), the modifier sits *inside* the denied phrase
    (half negation): the statement denies that such a conflict exists, so the
    modifier must not survive as an uncertainty warning.

    Only an uncertainty term that acts as the predicate of the statement
    ("无法确认有冲突", "无法确认是否存在冲突") survives the guard.
    """
    kept: list[str] = []
    for term in UNCERTAINTY_WARNING_TERMS:
        for match in re.finditer(re.escape(term), span):
            tail = span[match.end() :]
            if tail and tail[0] in _ATTRIBUTIVE_MARKERS:
                continue
            if term not in kept:
                kept.append(term)
    return kept


def _negation_replacement(match: "re.Match[str]") -> str:
    """Drop a negated span, keeping only the uncertainty terms outside its scope.

    "无法确认有冲突" is an unconfirmed conflict: the denial guard does not
    match it at all, so the warning survives.

    "未发现无法确认的冲突" is a nested (half) denial: the uncertainty term
    modifies the denied noun phrase and therefore belongs to the denied
    scope.  Deleting the whole span is correct here — keeping "无法确认"
    produced a false positive (review S2).
    """
    kept = uncertainty_terms_outside_denial(match.group(0))
    if kept:
        return " " + " ".join(kept) + " "
    return " "


def warning_patterns() -> list[tuple[str, re.Pattern[str]]]:
    """Conservative lexical warning signals; citation text is removed before use."""
    return [(term, re.compile(re.escape(term))) for term in WARNING_TERMS]


def matched_warning_terms(text: str, rules: Sequence[tuple[str, re.Pattern[str]]]) -> list[str]:
    """Warning terms present in ``text``; a term nested in a longer match is dropped.

    ``冲突`` is a substring of ``存在冲突``/``文档冲突``; keeping only the
    longest match at a position keeps the per-question evidence readable
    without changing the boolean warning signal.
    """
    spans: list[tuple[int, int, str]] = []
    for term, pattern in rules:
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end(), term))
    spans.sort(key=lambda item: (item[0], -(item[1] - item[0]), item[2]))
    kept: list[tuple[int, int, str]] = []
    for span in spans:
        if any(
            span[0] >= other[0] and span[1] <= other[1] and (span[2] != other[2])
            for other in spans
            if other is not span
        ):
            continue
        kept.append(span)
    ordered = sorted(kept, key=lambda item: item[0])
    unique: list[str] = []
    for _, _, term in ordered:
        if term not in unique:
            unique.append(term)
    return unique


# ---------------------------------------------------------------------------
# Reference / anchor handling
# ---------------------------------------------------------------------------

# Anchors are ``#<text>`` optionally terminated by ``~<index>``.  The indexed
# form is the corpus convention; the plain form is accepted as a fallback so
# that anchors without an index cannot leave residue behind.
_ANCHOR_WITH_INDEX = re.compile(r"#[^\n\r#]{0,160}?~\d+")
_ANCHOR_PLAIN = re.compile(r"#[^\s，。；;、）)】」』\"'`]{1,80}")

# Characters that terminate an index-less anchor in the warning-scan path.
#
# An index-less anchor has no ``~index`` terminator, so without an explicit
# boundary it runs on until the next blank/closing bracket and swallows the
# body text that follows it — including the very warning terms the scan is
# looking for.  Review R2 added the Chinese/ASCII colon; review S1 completes
# the set with the full-width sentence and structural punctuation, so
# "见 docs/x.md#附录！以下内容来自旧版" keeps "旧版" instead of hiding it
# behind the anchor.
#
# The ledger path (KnownRefExtractor.occurrences) keeps the untruncated
# anchor: it must record the reference exactly as written so that anchor
# matching against the ground truth is not weakened.
ANCHOR_TERMINATOR_CHARS = "，。；;、：:）)】」』\"'`！？!?…‥—―－–《》〈〉｜|"

# Maximum length of an index-less anchor (marker included), mirroring the
# ``{1,80}`` bound of the ledger regex.
_ANCHOR_PLAIN_MAX_LEN = 81

# Opening brackets that may wrap an anchor ("#《附录》").  A wrapped anchor is
# consumed as one unit so that the anchor text cannot leak into the warning
# scan; an opening bracket without a closing partner is kept as anchor text.
_ANCHOR_OPENING_BRACKETS: dict[str, str] = {
    "《": "》",
    "〈": "〉",
    "（": "）",
    "(": ")",
    "【": "】",
    "[": "]",
    "「": "」",
    "『": "』",
    "“": "”",
    "\"": "\"",
}

# Generic document path (used for refs that are not part of the known set).
_GENERIC_DOC_REF = re.compile(
    r"(?<![A-Za-z0-9_./-])"
    r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*"
    r"\.(?:md|markdown|mdown|txt|text|pdf|doc|docx|rst|adoc|html|htm)"
    r"(?![A-Za-z0-9_./-])"
)


def _scan_plain_anchor(window: str) -> tuple[str, int] | None:
    """Scan an index-less anchor that starts at ``window[0]`` (the ``#``).

    The anchor ends at the first terminator character (see
    ``ANCHOR_TERMINATOR_CHARS``) or at the first blank, so the body text that
    follows the anchor survives the warning scan instead of being swallowed
    with it.

    A bracket-wrapped anchor ("#《附录》") is consumed as one unit and ends
    with its closing bracket, so that neither the anchor text nor the body
    text behind it is misread.  An opening bracket without a closing partner
    is kept as anchor text and the scan continues.  When only the marker
    follows the "#", the marker alone is the anchor (there is no anchor text
    to keep, and the reference must not leave residue behind).
    """
    index = 1
    if index < len(window) and window[index] in _ANCHOR_OPENING_BRACKETS:
        closer = _ANCHOR_OPENING_BRACKETS[window[index]]
        closing = window.find(closer, index + 1, _ANCHOR_PLAIN_MAX_LEN)
        if closing != -1:
            return window[: closing + 1], closing + 1
        # Unclosed opening bracket: keep it as anchor text and keep scanning.
        index += 1
    body_start = index
    limit = min(len(window), _ANCHOR_PLAIN_MAX_LEN)
    while (
        index < limit
        and window[index] not in ANCHOR_TERMINATOR_CHARS
        and not window[index].isspace()
    ):
        index += 1
    if index == body_start:
        return window[:1], 1
    return window[:index], index


def _match_anchor(
    text: str,
    start: int,
    limit: int,
    *,
    stop_at_colon: bool = False,
    warning_scan: bool | None = None,
) -> tuple[str, int] | None:
    """Return ``(anchor, end)`` for an anchor that begins at ``start``.

    ``warning_scan`` selects the warning-scan anchor rule: an index-less
    anchor stops at the terminator set (``ANCHOR_TERMINATOR_CHARS``) so that
    the body text after the anchor is not swallowed (reviews R2 and S1).
    ``stop_at_colon`` is the historical name of the same switch and is still
    accepted.
    """
    if start >= limit or text[start] != "#":
        return None
    scan = stop_at_colon if warning_scan is None else bool(warning_scan)
    window = text[start:limit]
    match = _ANCHOR_WITH_INDEX.match(window)
    if match:
        return match.group(0), start + match.end()
    if scan:
        anchor = _scan_plain_anchor(window)
        if anchor:
            return anchor[0], start + anchor[1]
        return None
    match = _ANCHOR_PLAIN.match(window)
    if match:
        return match.group(0), start + match.end()
    return None


def _doc_reference_spans(
    text: str,
    pattern: re.Pattern[str] | None,
    *,
    stop_at_colon: bool = False,
    warning_scan: bool | None = None,
) -> list[tuple[int, int, int, str, str]]:
    """Return ``(start, doc_end, ref_end, doc, anchor)`` spans for document references.

    The anchor is captured between the document path and the next reference so
    that a ``~index`` belonging to a later reference is never swallowed.
    """
    if pattern is None:
        return []
    matches = list(pattern.finditer(text))
    spans: list[tuple[int, int, int, str, str]] = []
    for index, match in enumerate(matches):
        start, end = match.span()
        limit = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        anchor = _match_anchor(
            text, end, limit, stop_at_colon=stop_at_colon, warning_scan=warning_scan
        )
        spans.append(
            (
                start,
                end,
                anchor[1] if anchor else end,
                match.group(0),
                anchor[0] if anchor else "",
            )
        )
    return spans


class KnownRefExtractor:
    """Extract literal known document references (with optional anchors) from text.

    Longest path wins and matches never overlap.  The extractor is used both by
    the B1 citation accounting and by the B2 answer-text reference accounting.
    """

    def __init__(self, known_docs: Iterable[str]) -> None:
        docs = sorted(
            {str(doc).strip() for doc in known_docs if str(doc).strip()},
            key=lambda doc: (-len(doc), doc),
        )
        self.known_docs = docs
        if docs:
            alternation = "|".join(re.escape(doc) for doc in docs)
            self._pattern: re.Pattern[str] | None = re.compile(
                r"(?<![A-Za-z0-9_./-])(?:" + alternation + r")(?![A-Za-z0-9_./-])"
            )
        else:
            self._pattern = None

    def occurrences(self, text: str) -> list[dict[str, Any]]:
        """Known document references found in ``text`` (offsets are on the
        backslash-normalized text; the replacement keeps the string length)."""
        if self._pattern is None or not text:
            return []
        normalized = text.replace("\\", "/")
        found: list[dict[str, Any]] = []
        for start, doc_end, ref_end, doc, anchor in _doc_reference_spans(
            normalized, self._pattern
        ):
            found.append(
                {
                    "source_ref": doc,
                    "observed_ref": normalized[start:ref_end],
                    "anchor": anchor,
                    "start": start,
                    "end": doc_end,
                    "ref_end": ref_end,
                }
            )
        return found

    def spans(
        self,
        text: str,
        *,
        stop_at_colon: bool = False,
        warning_scan: bool | None = None,
    ) -> list[tuple[int, int, int, str, str]]:
        """Reference spans; ``warning_scan`` truncates index-less anchors.

        The default keeps the anchor exactly as written (ledger fidelity);
        the warning scan asks for ``warning_scan=True`` (historical name:
        ``stop_at_colon``) so that the body text after an anchor is not
        swallowed (reviews R2 and S1).
        """
        return _doc_reference_spans(
            text.replace("\\", "/"),
            self._pattern,
            stop_at_colon=stop_at_colon,
            warning_scan=warning_scan,
        )


def extract_source_refs_from_text(
    text: str, known_docs: Sequence[str]
) -> list[dict[str, Any]]:
    """Known source_refs mentioned in free text (document path + optional anchor)."""
    return KnownRefExtractor(known_docs).occurrences(text)


def _remove_spans(text: str, spans: Sequence[tuple[int, int, int, Any, Any]]) -> str:
    for start, _, end, _, _ in sorted(spans, key=lambda item: (-item[0], -item[2])):
        text = text[:start] + " " + text[end:]
    return text


def strip_reference_noise(answer: str, known_docs: Sequence[str]) -> str:
    """Remove bracketed/inline-code refs and known source_ref anchors before warning scan.

    Supported reference formats: ``[doc#anchor]``, ```doc#anchor```,
    ``(doc#anchor)``, ``（doc#anchor）`` and bare ``doc#anchor``.  Anchors are
    removed together with the document path (indexed and plain anchors alike)
    so that anchor text cannot raise a false stale-warning.

    An index-less anchor stops at the terminator set
    (``ANCHOR_TERMINATOR_CHARS``: the Chinese/ASCII colon added by review R2
    plus the full-width sentence and structural punctuation added by review
    S1).  The text after a terminator is body text, not anchor text, and may
    carry the warning terms the scan is looking for.  Indexed anchors
    (``#text~N``) follow the corpus convention and are stripped as a whole.
    """
    text = (answer or "").replace("\\", "/")
    text = re.sub(r"\[[^\[\]\n]*\]", " ", text)
    extractor = KnownRefExtractor(known_docs)
    text = _remove_spans(text, extractor.spans(text, warning_scan=True))
    text = _remove_spans(
        text, _doc_reference_spans(text, _GENERIC_DOC_REF, warning_scan=True)
    )
    text = re.sub(
        r"`[^`\n]*`",
        lambda match: (
            match.group(0)
            if "#" not in match.group(0)
            and not any(doc in match.group(0) for doc in extractor.known_docs)
            else " "
        ),
        text,
    )
    text = text.replace("``", " ")
    # Do not turn explicitly negated risk statements into positive warnings.
    # The replacement keeps only the "无法确认"-family wording that is *not*
    # covered by the denial (review S2: a nested, attributive uncertainty
    # modifier belongs to the denied phrase and is dropped with it).
    for pattern in NEGATION_PATTERNS:
        text = re.sub(pattern, _negation_replacement, text)
    return text
