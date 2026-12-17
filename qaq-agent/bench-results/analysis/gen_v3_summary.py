#!/usr/bin/env python3
"""汇总 gen-v2 vs gen-v3 Evidence Ledger 两个模式的配对分析，产出 summary.json。

输入：gen_v3_pairwise.py 产出的 analysis-modeA.json / analysis-modeB.json。
输出：bench-results/gen-v3/summary.json。

汇总只做「装配 + 结论」，不重算任何指标（口径全部来自各模式报告）。

复审 R1–R8 相关：
  R1 引用准确率护栏（逐行 ref_hit/ref_subset/ref_strict，全量 + 配对）随报告装配。
  R2 B5 主判据是配对逐题差分（candidate-only vs baseline-only）；单臂率标注为
     「被空答案稀释、不参与判定」。
  R3 官方 in_place_unused 判破时的成分拆解（空答案/截断 vs 真实非空未用）。
  R4 脚本侧与官方指标的对账结果随报告装配。
  R5 配对剔除 / 网关事故窄口径的 post-hoc 标注 + 宽口径有效性结论。
  R7 ledger 行数一致性（ledger 行数 == 证据包条数）。
  R8 必测护栏未测 → 禁止汇总判 pass（fail / inconclusive）。
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

REPORT_SCHEMA = "qaq-gen-v3-pairwise-report-v2"


def load_report(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"找不到模式报告：{path}")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != REPORT_SCHEMA:
        raise SystemExit(f"{path} 的 schema={doc.get('schema')!r}，期望 {REPORT_SCHEMA}")
    return doc


def mode_block(doc: dict) -> dict:
    paired = doc["paired"]
    dec = doc["decision"]
    cov = doc["coverage"]
    return {
        "mode": doc["mode"],
        "verdict": dec["verdict"],
        "run_valid": dec["run_valid"],
        "reasons": dec["reasons"],
        "valid_pairs": paired["valid_pairs"],
        "primary": {
            "judge": {
                "wins": paired["judge_wins"],
                "losses": paired["judge_losses"],
                "ties": paired["judge_ties"],
                "net": paired["judge_net"],
                "met": dec["primary"]["judge"]["met"],
            },
            "facts": {
                "wins": paired["facts_wins"],
                "losses": paired["facts_losses"],
                "ties": paired["facts_ties"],
                "net": paired["facts_net"],
                "met": dec["primary"]["facts"]["met"],
            },
        },
        "guardrails_failed": [g["name"] for g in dec["guardrails"] if g["status"] == "fail"],
        "guardrails_not_measured": [g["name"] for g in dec["not_measured"] if g["status"] == "not_measured"],
        "required_guards_not_measured": dec.get("required_guards_not_measured", []),
        "pass_blocked_by_unmeasured_guards": dec.get("pass_blocked_by_unmeasured_guards", False),
        "official_gate_metrics": {
            arm: {
                key: doc["official_gate_metrics"][arm][key]
                for key in ("gt", "machine_ok", "a0", "a3", "a4", "cross_talk", "out_domain", "noise", "in_place_unused")
            }
            for arm in ("baseline", "candidate")
        },
        "official_metric_reconciliation": doc.get("official_metric_reconciliation", {}),
        "coverage": {
            arm: {
                "rows_read": cov[arm]["rows_read"],
                "missing_rows": cov[arm]["missing_rows"],
                "result_error_rows": cov[arm]["result_error_rows"],
                "judge_error_rows": cov[arm]["judge_error_rows"],
                "judge_missing_rows": cov[arm]["judge_missing_rows"],
                "empty_answer_rows": cov[arm]["empty_answer_rows"],
                "truncated_rows_length_finish": cov[arm]["truncated_rows_length_finish"],
                "gateway_error_rate": cov[arm]["gateway_error_rate"],
                "no_answer_rate": cov[arm]["empty_answer_rate"],
            }
            for arm in ("baseline", "candidate")
        },
        "excluded_rows": paired["exclusions"]["excluded_row_counts"],
        "exclusion_rule_status": paired["exclusions"].get("rule_status"),
        # R2：B5 主判据 = 配对逐题差分。
        "b5_paired_diff": paired.get("b5_paired_diff", {}),
        # R3：官方口径在场未用的成分拆解。
        "ipu_breakdown": paired.get("ipu_breakdown", {}),
        # R1：引用准确率（全量 + 配对）。
        "citation_accuracy": {
            "full_scope": {
                arm: (paired.get("arm_level") or {}).get(arm, {}).get("citation_accuracy", {})
                for arm in ("baseline", "candidate")
            },
            "paired_scope": paired.get("citation_accuracy_paired", {}),
        },
        "paired_rates": {
            arm: {
                "b5_rate": paired[arm]["b5_rate"],
                "in_place_unused_rate": paired[arm]["in_place_unused_rate"],
                "total_tokens_median": paired[arm]["total_tokens_median"],
                "completion_tokens_median": paired[arm]["completion_tokens_median"],
                "prompt_tokens_median": paired[arm]["prompt_tokens_median"],
                "latency_p50": paired[arm]["latency_p50"],
                "latency_p95": paired[arm]["latency_p95"],
                "judge_correct_rate": paired[arm]["judge_correct_rate"],
                "citation_resolvable_rate": paired[arm].get("citation_resolvable_rate"),
            }
            for arm in ("baseline", "candidate")
        },
        "arm_level_rates": {
            arm: {
                "b5_rate": paired["arm_level"][arm]["b5_rate"],
                "in_place_unused_rate": paired["arm_level"][arm]["in_place_unused_rate"],
                "total_tokens_median": paired["arm_level"][arm]["total_tokens_median"],
                "role": paired["arm_level"][arm].get("role", "disclosure_only"),
                "note": paired["arm_level"][arm].get("note"),
                "warning": (
                    "单臂全量率被本臂自己的空答案/截断行稀释，两臂不可直接并列比较，"
                    "**不参与任何护栏判定**（R2）。"
                ),
            }
            for arm in ("baseline", "candidate")
        },
        "format_compliance": {
            arm: {
                "rows_with_answer": doc["format_compliance"][arm]["rows_with_answer"],
                "three_part_compliance_rate": doc["format_compliance"][arm]["three_part_compliance_rate"],
                "first_two_markers_rate": doc["format_compliance"][arm]["first_two_markers_rate"],
                # R7：ledger 行数 == 证据包条数
                "rows_with_ledger_section": doc["format_compliance"][arm].get("rows_with_ledger_section"),
                "rows_with_answer_but_no_ledger_section": doc["format_compliance"][arm].get(
                    "rows_with_answer_but_no_ledger_section"
                ),
                "ledger_entry_count_matches_evidence_rows": doc["format_compliance"][arm].get(
                    "ledger_entry_count_matches_evidence_rows"
                ),
                "ledger_entry_count_match_rate": doc["format_compliance"][arm].get(
                    "ledger_entry_count_match_rate"
                ),
                "ledger_entry_count_match_rate_over_ledger_rows": doc["format_compliance"][arm].get(
                    "ledger_entry_count_match_rate_over_ledger_rows"
                ),
                "ledger_index_coverage_complete": doc["format_compliance"][arm].get(
                    "ledger_index_coverage_complete"
                ),
                "ledger_index_coverage_rate_over_ledger_rows": doc["format_compliance"][arm].get(
                    "ledger_index_coverage_rate_over_ledger_rows"
                ),
            }
            for arm in ("baseline", "candidate")
        },
        "validity": doc["decision"]["validity"],
        "not_measured": [
            {
                "name": n["name"],
                "status": n["status"],
                "required": n.get("required", False),
                "blocking_for_pass": n.get("blocking_for_pass", False),
                "detail": n["detail"],
            }
            for n in doc["decision"]["not_measured"]
        ],
        "additional_findings": doc.get("additional_findings", []),
        "inputs": doc["inputs"],
        "provenance": {
            arm: {
                "results_path": doc["provenance"][arm]["results_path"],
                "metrics_run_id": doc["provenance"][arm]["metrics_run_id"],
                "results_run_ids": doc["provenance"][arm]["results_run_ids"],
                "prompt_version": doc["provenance"][arm]["prompt_version"],
                "prompt_version_rows": doc["provenance"][arm]["prompt_version_rows"],
                "config": doc["provenance"][arm]["config"],
            }
            for arm in ("baseline", "candidate")
        },
    }


def build_summary(reports: dict[str, dict]) -> dict:
    modes = {mode: mode_block(doc) for mode, doc in reports.items()}
    verdicts = [m["verdict"] for m in modes.values()]
    reasons: list[str] = []
    for mode, m in modes.items():
        for reason in m["reasons"]:
            reasons.append(f"{mode}:{reason}")

    # R8：必测护栏未测 → 汇总不得判 pass。
    required_unmeasured = [
        f"{mode}:{name}"
        for mode, m in modes.items()
        for name in m.get("required_guards_not_measured", [])
    ]
    if "invalid" in verdicts:
        overall = "invalid"
    elif "fail" in verdicts:
        overall = "fail"
    elif "inconclusive" in verdicts:
        overall = "inconclusive"
    elif required_unmeasured:
        overall = "inconclusive"
    elif all(v == "pass" for v in verdicts):
        overall = "pass"
    else:
        overall = "inconclusive"

    conclusions = {
        "fail": (
            "gen-v3 判负：不进入 critic/reviewer 评审，`[prompt] gen_version` 保持/恢复 gen-v2，"
            "候选 JSONL、配对报告与原因码留档（不覆盖 baseline/run3，不启用任何自动动作）。"
        ),
        "pass": "gen-v3 未判负，按合同进入 critic/reviewer 评审。",
        "inconclusive": (
            "结论无法判定（inconclusive）：有预注册必测护栏未测（如答案支撑度 / current-stale 表述），"
            "按 R8 不得判 pass；需补测后重判，或按合同回滚 gen-v2（默认仍 gen-v2）。"
        ),
        "invalid": (
            "运行无效：按合同 §4 应重跑不判（本次主判定采用窄口径的 post-hoc 定义，"
            "宽口径下运行无效 → 重跑不判）。"
        ),
    }

    not_measured: list[dict] = []
    seen: set[str] = set()
    for mode, m in modes.items():
        for item in m["not_measured"]:
            key = f"{mode}:{item['name']}"
            if key in seen:
                continue
            seen.add(key)
            not_measured.append({"mode": mode, **item})

    wide_crosscheck = []
    for mode, m in modes.items():
        wide = m["validity"]["wide_definition_crosscheck"]
        wide_crosscheck.append(
            {
                "mode": mode,
                "exceeded_arms": wide["exceeded_arms"],
                "run_valid_under_wide_definition": wide.get("run_valid_under_wide_definition"),
                "validity_conclusion": wide.get("validity_conclusion"),
                "verdict_under_wide_definition": wide.get("verdict_under_wide_definition"),
                "consequence": wide["consequence"],
            }
        )

    reconciliation = {
        mode: (m.get("official_metric_reconciliation") or {}) for mode, m in modes.items()
    }

    return {
        "schema": "qaq-gen-v3-summary-v2",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "experiment": "gen-v3 单轴 Evidence Ledger（gen-v2 baseline vs gen-v3 candidate）",
        "contract": "BUILD-CONTRACT-GEN-V3.md §4/§5",
        "review_round": "gen-v3 分析复审 R1–R8（仅分析脚本与报告修正；生产代码与原始结果未改动）",
        "decision": {
            "verdict": overall,
            "reasons": reasons,
            "required_guards_not_measured": required_unmeasured,
            "pass_blocked_by_unmeasured_guards": bool(required_unmeasured),
            "verdict_rule": (
                "overall = invalid（任一模式运行无效）→ fail（任一模式判负）→ "
                "inconclusive（无模式判负，但有预注册必测护栏未测，R8 禁止判 pass）→ pass。"
            ),
            "conclusion": conclusions[overall],
        },
        "modes": modes,
        "not_measured": not_measured,
        "validity_crosscheck": wide_crosscheck,
        "official_metric_reconciliation": reconciliation,
        "disclosures": [
            "F4/F5：gate 指标全部取自官方 export-gate-metrics v3 JSON（gt/machine_ok/a0/a3/a4/cross_talk/"
            "out_domain/noise/in_place_unused/class_report），分析脚本不再自算这些指标。",
            "F6：答案支撑度与 current/stale 表述在 205 题归档里没有数据，明确标注「未测」（不是 0%）。",
            "F7：candidate 每行 prompt_version 均为 gen-v3（严格）；baseline 为旧归档空值，按 disclose 口径接受并披露。",
            "F8：两臂网关/运行错误率均为 0%（<5%），窄口径下运行有效；空答案/截断属候选臂产出缺陷，"
            "单独披露并直接参与判负。",
            "F9：候选臂报告路径指向 gen-v3-modeA-r2 / gen-v3-modeB-r2 结果；基线臂指向既有归档运行"
            "（full-enhanced-modeA/B，仓库内无可用的基线 r2 结果文件）；invalid-old-binary 作废运行不参与。",
            "F10：两臂 config hash 都是导出时的当前配置哈希，历史运行当时的配置未被独立验证。",
            "F12：p50/p95 延迟与 completion token 已在各模式报告的 disclosure 中给出。",
            "F13：gen-v3 三段格式合规率（①②③）已计算，只作披露，不做硬门。",
            "R1：新增引用准确率护栏（citation_accuracy_ref_strict_not_down）：逐行读 metrics.ref_hit/ref_subset/"
            "ref_strict，全量与配对两个口径都报，候选下降即 fail；引用可回查率降级为补充披露（不能替代）。",
            "R2：B5 主判据改为配对逐题差分（candidate-only B5 vs baseline-only B5，两臂同题、分母相同）；"
            "单臂全量率标注为「被各臂空答案/截断稀释、不可并列、不参与判定」。",
            "R3：official_in_place_unused 判破时交叉标注该分子内空答案/截断行数量与真实非空未用数"
            "（Mode A 候选 17 行 = 空答案 16 + 真实非空未用 1；Mode B 候选 15 行 = 空答案 12 + 真实非空未用 3）。",
            "R4：脚本侧 family 映射（仅含参与 alias/duplicate 关系的 path）与引用匹配（锚点级严格匹配）"
            "已与官方逐条等价，脚本 GT / 在场未用与官方 export-gate-metrics v3 逐项对账一致；"
            "B5 在官方指标里无对应项（其 GT 基座已对账一致）。",
            "R5：配对剔除口径与「网关事故」窄口径明确标为 post-hoc / 事后探索性（合同只预注册了阈值），"
            "不称预注册；宽口径（空答案也算事故）下运行无效 → 按合同应重跑不判，该结论并列披露。",
            "R6：作废运行目录 invalid-old-binary/analysis-modeA.json 的 candidate_path 已修正为该作废运行自己的"
            "结果文件，并加显式作废说明（避免审计者把 r2 误读成作废运行）。",
            "R7：格式合规率增加「① 段 ledger 行数 == 证据包条数」一致性检查与序号覆盖检查"
            "（不只测 ①②③ 字符）。",
            "R8：答案支撑度 / current-stale 表述是 §5 预注册必测护栏，未测时禁止 verdict=pass"
            "（判 fail 或 inconclusive），不 fail-open。",
        ],
        "not_run": [
            "未重跑任何 LLM 实验（本轮只做离线分析与报告修正，原始结果与官方 metrics 未改动）。",
            "未运行 gov-bench-v2 18 题动作/slot shadow 复测与 43 题反馈场景。",
            "未做答案支撑度 / current-stale 的复测（归档无数据，需新增标注口径后另跑）——"
            "因此这两条必测护栏仍是「未测」，按 R8 不得判 pass。",
            "未重跑作废的 invalid-old-binary 运行（该运行只留作故障审计，不参与判定）。",
        ],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="汇总 gen-v3 两个模式的配对分析")
    ap.add_argument("--modeA", type=Path, required=True, help="analysis-modeA.json")
    ap.add_argument("--modeB", type=Path, required=True, help="analysis-modeB.json")
    ap.add_argument("--out", type=Path, required=True, help="summary.json 输出路径")
    args = ap.parse_args()
    reports = {"modeA": load_report(args.modeA), "modeB": load_report(args.modeB)}
    summary = build_summary(reports)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": summary["decision"]["verdict"], "reasons": summary["decision"]["reasons"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
