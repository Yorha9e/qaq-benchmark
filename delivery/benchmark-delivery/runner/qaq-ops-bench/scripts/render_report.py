#!/usr/bin/env python3
"""Render self-contained HTML and CSV reports for a suite run."""

from __future__ import annotations

import argparse
import csv
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def pct(value: Any) -> str:
    return "N/A" if value is None else f"{value * 100:.1f}%"


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def find_raw_summary(run_dir: Path) -> tuple[Path, dict[str, Any]]:
    candidates = sorted(run_dir.glob("*/summary.json"), key=lambda path: path.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"no raw summary found under {run_dir}")
    path = candidates[-1]
    return path, load_json(path)


def write_csv(run_dir: Path, comparison: dict[str, Any]) -> None:
    profile_path = run_dir / "profile-metrics.csv"
    fields = [
        "profile_id", "profile_version", "questions", "questions_with_gt",
        "gt_doc_recall_pool_mean", "gt_doc_recall_qualified_mean", "gt_doc_recall_topk_mean",
        "full_topk_recall_questions", "gt_displaced_total", "out_of_domain_rate_mean",
        "stale_admission_rate_mean", "conflict_dual_recall_mean", "timeline_coverage_mean", "avg_fresh_mean",
    ]
    with profile_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for profile in comparison["profiles"]:
            writer.writerow(profile)

    question_path = run_dir / "question-metrics.csv"
    qfields = [
        "profile_id", "qid", "type", "gt_doc_recall_pool", "gt_doc_recall_qualified",
        "gt_doc_recall_topk", "gt_docs_displaced", "out_of_domain_rate",
        "stale_admission_rate", "conflict_dual_recall", "timeline_coverage", "avg_fresh",
    ]
    with question_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=qfields, extrasaction="ignore")
        writer.writeheader()
        for profile in comparison["profiles"]:
            profile_id = profile["profile_id"]
            rows = load_jsonl(run_dir / "profile-replay" / f"{profile_id}.jsonl")
            for row in rows:
                writer.writerow({
                    "profile_id": profile_id,
                    "qid": row.get("qid"),
                    "type": row.get("type"),
                    "gt_doc_recall_pool": row.get("gt_doc_recall_pool"),
                    "gt_doc_recall_qualified": row.get("gt_doc_recall_qualified"),
                    "gt_doc_recall_topk": row.get("gt_doc_recall_topk"),
                    "gt_docs_displaced": len(row.get("gt_docs_displaced") or []),
                    "out_of_domain_rate": row.get("out_of_domain_rate"),
                    "stale_admission_rate": row.get("stale_admission_rate"),
                    "conflict_dual_recall": row.get("conflict_dual_recall"),
                    "timeline_coverage": row.get("timeline_coverage"),
                    "avg_fresh": row.get("avg_fresh"),
                })


def render_html(run_dir: Path, manifest: dict[str, Any], raw: dict[str, Any], comparison: dict[str, Any]) -> str:
    profile_cards = []
    for profile in comparison["profiles"]:
        profile_cards.append(f"""
        <section class="card">
          <h2>{esc(profile['profile_id'])}</h2>
          <div class="grid">
            <div><span>GT top-k</span><strong>{pct(profile['gt_doc_recall_topk_mean'])}</strong></div>
            <div><span>GT displaced</span><strong>{esc(profile['gt_displaced_total'])}</strong></div>
            <div><span>Timeline coverage</span><strong>{pct(profile['timeline_coverage_mean'])}</strong></div>
            <div><span>Conflict dual recall</span><strong>{pct(profile['conflict_dual_recall_mean'])}</strong></div>
          </div>
        </section>
        """)

    comparison_rows = []
    for profile in comparison["profiles"]:
        comparison_rows.append(f"""
        <tr>
          <td>{esc(profile['profile_id'])}</td>
          <td>{pct(profile['gt_doc_recall_pool_mean'])}</td>
          <td>{pct(profile['gt_doc_recall_qualified_mean'])}</td>
          <td>{pct(profile['gt_doc_recall_topk_mean'])}</td>
          <td>{esc(profile['gt_displaced_total'])}</td>
          <td>{pct(profile['out_of_domain_rate_mean'])}</td>
          <td>{pct(profile['stale_admission_rate_mean'])}</td>
          <td>{pct(profile['conflict_dual_recall_mean'])}</td>
          <td>{pct(profile['timeline_coverage_mean'])}</td>
          <td>{pct(profile['avg_fresh_mean'])}</td>
        </tr>
        """)

    channel_rows = [
        f"<tr><td>{esc(channel)}</td><td>{pct(value)}</td></tr>"
        for channel, value in raw.get("channel_gt_doc_recall", {}).items()
    ]
    type_rows = [
        f"<tr><td>{esc(name)}</td><td>{esc(value.get('questions'))}</td><td>{esc(value.get('with_gt'))}</td><td>{pct(value.get('pool_recall_mean'))}</td><td>{pct(value.get('topk_recall_mean'))}</td><td>{pct(value.get('credit_topk_recall_mean'))}</td></tr>"
        for name, value in raw.get("by_type", {}).items()
    ]

    timeline_eval = load_json(ROOT / "results" / "timeline-extraction-eval.json")
    relation_eval = load_json(ROOT / "results" / "relation-extraction-eval.json")
    relation_rows = [
        f"<tr><td>{esc(name)}</td><td>{esc(value.get('ground_truth'))}</td><td>{esc(value.get('auto'))}</td><td>{esc(value.get('matched'))}</td><td>{pct(value.get('recall'))}</td></tr>"
        for name, value in relation_eval.get("by_type", {}).items()
    ]

    generated = datetime.now(timezone.utc).isoformat()
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>QAQ Multi-Profile Benchmark Report</title>
<style>
  :root {{ --bg:#0f172a; --panel:#111c33; --text:#e5edf8; --muted:#93a4bd; --accent:#5eead4; --border:#24344f; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:14px/1.6 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  main {{ max-width:1200px; margin:0 auto; padding:32px 20px 64px; }}
  h1 {{ margin:0 0 8px; font-size:30px; }}
  h2 {{ margin:0 0 16px; font-size:18px; }}
  p {{ color:var(--muted); }}
  .meta {{ display:flex; gap:18px; flex-wrap:wrap; margin:16px 0 28px; color:var(--muted); }}
  .card {{ background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:18px; }}
  .grid {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; }}
  .grid div {{ background:#0c1527; border:1px solid var(--border); border-radius:10px; padding:12px; }}
  .grid span {{ display:block; color:var(--muted); font-size:12px; }}
  .grid strong {{ display:block; margin-top:4px; font-size:22px; color:var(--accent); }}
  table {{ width:100%; border-collapse:collapse; }}
  th,td {{ padding:10px 8px; border-bottom:1px solid var(--border); text-align:left; }}
  th {{ color:var(--muted); font-weight:600; }}
  .scroll {{ overflow:auto; }}
  .note {{ border-left:3px solid var(--accent); padding-left:14px; color:var(--muted); }}
  @media (max-width:800px) {{ .grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} }}
</style>
</head>
<body>
<main>
  <h1>QAQ Multi-Profile Benchmark</h1>
  <p>Profile-driven recall, governance and relation evaluation report.</p>
  <div class="meta">
    <span>suite: {esc(manifest.get('suite_id'))}</span>
    <span>run: {esc(Path(manifest.get('run_dir','')).name)}</span>
    <span>generated: {esc(generated)}</span>
    <span>profiles: {esc(', '.join(manifest.get('profiles', [])))}</span>
  </div>

  {''.join(profile_cards)}

  <section class="card">
    <h2>Profile Comparison</h2>
    <div class="scroll"><table>
      <thead><tr><th>Profile</th><th>Pool</th><th>Qualified</th><th>Top-k</th><th>Displaced</th><th>Out-domain</th><th>Stale</th><th>Conflict dual</th><th>Timeline</th><th>Avg fresh</th></tr></thead>
      <tbody>{''.join(comparison_rows)}</tbody>
    </table></div>
  </section>

  <section class="card">
    <h2>Raw Recall</h2>
    <div class="grid">
      <div><span>Questions</span><strong>{esc(raw.get('questions'))}</strong></div>
      <div><span>With GT</span><strong>{esc(raw.get('questions_with_gt'))}</strong></div>
      <div><span>RRF top-k</span><strong>{pct(raw.get('gt_doc_recall_topk_mean'))}</strong></div>
      <div><span>Credit top-k</span><strong>{pct(raw.get('gt_doc_recall_credit_topk_mean'))}</strong></div>
    </div>
  </section>

  <section class="card">
    <h2>Channel Recall</h2>
    <table><thead><tr><th>Channel</th><th>GT doc recall</th></tr></thead><tbody>{''.join(channel_rows)}</tbody></table>
  </section>

  <section class="card">
    <h2>By Question Type</h2>
    <div class="scroll"><table><thead><tr><th>Type</th><th>Questions</th><th>With GT</th><th>Pool</th><th>RRF top-k</th><th>Credit top-k</th></tr></thead><tbody>{''.join(type_rows)}</tbody></table></div>
  </section>

  <section class="card">
    <h2>Timeline Extraction</h2>
    <div class="grid">
      <div><span>Curated events</span><strong>{esc(timeline_eval.get('curated_events'))}</strong></div>
      <div><span>Auto events</span><strong>{esc(timeline_eval.get('auto_events'))}</strong></div>
      <div><span>Curated recall</span><strong>{pct(timeline_eval.get('curated_event_recall'))}</strong></div>
      <div><span>Status accuracy</span><strong>{pct(timeline_eval.get('matched_status_accuracy'))}</strong></div>
    </div>
  </section>

  <section class="card">
    <h2>Relation Extraction</h2>
    <div class="scroll"><table><thead><tr><th>Type</th><th>Ground truth</th><th>Auto</th><th>Matched</th><th>Recall</th></tr></thead><tbody>{''.join(relation_rows)}</tbody></table></div>
  </section>

  <section class="card note">
    <h2>Boundary</h2>
    <p>This report is based on a small synthetic product-ops corpus and an offline benchmark reference implementation. It does not include LLM answering, judge scoring, OCR/ASR quality evaluation or real enterprise validation. Cross-profile credit scores are not directly comparable.</p>
  </section>
</main>
</body>
</html>"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, type=Path)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    manifest = load_json(run_dir / "suite-manifest.json")
    _, raw = find_raw_summary(run_dir)
    comparison = load_json(run_dir / "profile-replay" / "profile-comparison.json")
    write_csv(run_dir, comparison)
    (run_dir / "report.html").write_text(render_html(run_dir, manifest, raw, comparison), encoding="utf-8")
    print(json.dumps({
        "run_dir": str(run_dir.relative_to(ROOT)),
        "outputs": ["report.html", "profile-metrics.csv", "question-metrics.csv"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
