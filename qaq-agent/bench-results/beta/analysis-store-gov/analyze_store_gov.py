#!/usr/bin/env python3
"""Read-only analysis of Store Gov per-question export.

Input:  store-gov-per-question.json (produced by the overlay test)
Output: store-gov-analysis-summary.json / store-gov-analysis-report.md
No source, benchmark, or archived result is modified.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT = HERE / "store-gov-per-question.json"
OUT_JSON = HERE / "store-gov-analysis-summary.json"
OUT_MD = HERE / "store-gov-analysis-report.md"


def load():
    return json.loads(INPUT.read_text(encoding="utf-8"))


def qdomains(q):
    return q.get("domains") or []


def aggregate(scope, arm, domain_only=False):
    gt_n = gt_N = ct_n = ct_N = od_n = od_N = noise_n = noise_N = selected = 0
    for q in scope["questions"]:
        if domain_only and not qdomains(q):
            continue
        a = q["arms"][arm]
        if q.get("expect_refs"):
            gt_N += 1
            gt_n += int(bool(a["gt"]))
        if qdomains(q):
            ct_N += 1
            ct_n += int(bool(a["crosstalk"]))
            od_N += a["selected"]
            od_n += a["out_of_domain"]
        selected += a["selected"]
        for c in q["candidates"]:
            if c["noise"]:
                noise_N += 1
                noise_n += int(c["ref"] in a["refs"])
    return {
        "gt": [gt_n, gt_N],
        "crosstalk": [ct_n, ct_N],
        "out_of_domain": [od_n, od_N],
        "noise": [noise_n, noise_N],
        "selected": selected,
    }


def question_delta(q, arm_a, arm_b):
    a, b = q["arms"][arm_a], q["arms"][arm_b]
    return {
        "gt": int(bool(a["gt"])) - int(bool(b["gt"])),
        "crosstalk": int(bool(a["crosstalk"])) - int(bool(b["crosstalk"])),
        "out_of_domain": a["out_of_domain"] - b["out_of_domain"],
        "noise": a["noise"] - b["noise"],
    }


def nonzero_diffs(scope, arm_a, arm_b):
    rows = []
    for q in scope["questions"]:
        d = question_delta(q, arm_a, arm_b)
        if any(d.values()):
            rows.append({
                "id": q["id"],
                "domains": qdomains(q),
                "delta": d,
                "a_noise": q["arms"][arm_a]["noise"],
                "b_noise": q["arms"][arm_b]["noise"],
                "a_refs": q["arms"][arm_a]["refs"],
                "b_refs": q["arms"][arm_b]["refs"],
            })
    return rows


def gated_credit_selected(q):
    eligible = [c for c in q["candidates"] if c["fuses"]["0.0"].get("eligible", True)]
    eligible.sort(key=lambda c: (-c["baseline_fuse"], c["ref"]))
    return eligible[:6]


def conflict_cost(scope):
    total_drop = gt_drop = nonconf_drop = 0
    affected = []
    lost = []
    saved = []
    for q in scope["questions"]:
        drops = [c for c in q["candidates"] if c["fuses"]["0.0"].get("drop_reason")]
        if not drops:
            continue
        total_drop += len(drops)
        gt_drop += sum(bool(c["gt"]) for c in drops)
        nonconf_drop += sum(not c["conflict"] for c in drops)
        baseline_gt = bool(q["arms"]["baseline"]["gt"])
        gated = gated_credit_selected(q)
        gated_gt = any(c["gt"] for c in gated)
        row = {
            "id": q["id"],
            "dropped": len(drops),
            "gt_dropped": sum(bool(c["gt"]) for c in drops),
            "baseline_gt": baseline_gt,
            "gated_gt": gated_gt,
            "dropped_gt_refs": [c["ref"] for c in drops if c["gt"]],
        }
        affected.append(row)
        if baseline_gt and not gated_gt:
            lost.append(row)
        if any(c["gt"] for c in drops) and gated_gt:
            saved.append(row)
    return {
        "candidate_instances": total_drop,
        "gt_instances_dropped": gt_drop,
        "non_conflict_instances_dropped": nonconf_drop,
        "affected_questions": len(affected),
        "lost_gt_questions": len(lost),
        "saved_by_family_questions": len(saved),
        "lost": lost,
        "saved": saved,
        "affected": affected,
    }


def candidate_group_stats(scope, arm, keyfunc):
    counts = Counter()
    quality = Counter()
    trust_sum = sim_sum = 0.0
    for q in scope["questions"]:
        by_ref = {c["ref"]: c for c in q["candidates"]}
        for ref in q["arms"][arm]["refs"]:
            c = by_ref[ref]
            k = keyfunc(c)
            counts[k] += 1
            quality[(k, "gt")] += int(bool(c["gt"]))
            quality[(k, "noise")] += int(bool(c["noise"]))
            quality[(k, "crosstalk")] += int(bool(c["crosstalk"]))
            trust_sum += c["trust"]["trust_score"]
            sim_sum += c["norm_sim"]
    n = sum(counts.values())
    return {
        "counts": dict(counts),
        "quality": {f"{k[0]}|{k[1]}": v for k, v in quality.items()},
        "mean_trust": trust_sum / n if n else None,
        "mean_sim": sim_sum / n if n else None,
    }


def question_group_stats(scope, arm, keyfunc):
    groups = defaultdict(lambda: {
        "questions": 0, "gt_n": 0, "gt_N": 0, "ct_n": 0, "ct_N": 0,
        "od_n": 0, "od_N": 0, "noise_n": 0,
    })
    for q in scope["questions"]:
        g = groups[keyfunc(q)]
        g["questions"] += 1
        a = q["arms"][arm]
        if q.get("expect_refs"):
            g["gt_N"] += 1
            g["gt_n"] += int(bool(a["gt"]))
        if qdomains(q):
            g["ct_N"] += 1
            g["ct_n"] += int(bool(a["crosstalk"]))
            g["od_N"] += a["selected"]
            g["od_n"] += a["out_of_domain"]
        g["noise_n"] += a["noise"]
    return dict(groups)


def main():
    data = load()
    preserve = next(s for s in data["scopes"] if s["conflict_scope"] == "preserve")
    entry = next(s for s in data["scopes"] if s["conflict_scope"] == "entry")
    doc = next(s for s in data["scopes"] if s["conflict_scope"] == "doc")

    arms = ["baseline", "lambda_0.0", "lambda_0.1", "lambda_0.2", "lambda_0.4", "lambda_0.8"]
    agg = {arm: aggregate(preserve, arm, domain_only=True) for arm in arms}
    agg_all = {arm: aggregate(preserve, arm, domain_only=False) for arm in arms}
    # Archived metrics use domain-only denominators for GT/crosstalk/out-domain,
    # but the low-relevance noise denominator covers all 205 questions.
    agg_archive = {
        arm: {**agg[arm], "noise": agg_all[arm]["noise"]}
        for arm in arms
    }

    d0 = nonzero_diffs(preserve, "lambda_0.0", "baseline")
    d08 = nonzero_diffs(preserve, "lambda_0.8", "baseline")

    group_defs = {
        "source_type": lambda c: c["source_type"],
        "alias": lambda c: "alias" if c["alias"] else "non_alias",
        "scope_fit": lambda c: f"{c['trust']['scope_fit']:.1f}",
        "trust": lambda c: "<0.7" if c["trust"]["trust_score"] < 0.7 else ">=0.7",
    }
    candidate_groups = {
        name: {
            "baseline": candidate_group_stats(preserve, "baseline", fn),
            "lambda_0.8": candidate_group_stats(preserve, "lambda_0.8", fn),
        }
        for name, fn in group_defs.items()
    }

    qgroup_defs = {
        "primary_domain": lambda q: q.get("primary_domain") or "(none)",
        "multi_domain": lambda q: "multi" if len(qdomains(q)) > 1 else "single",
        "gt_source": lambda q: "|".join(sorted({c["source_type"] for c in q["candidates"] if c["gt"]})) or "(no_gt)",
        "gt_alias": lambda q: "alias" if any(c["gt"] and c["alias"] for c in q["candidates"]) else "non_alias",
    }
    question_groups = {
        name: {
            "baseline": question_group_stats(preserve, "baseline", fn),
            "lambda_0.8": question_group_stats(preserve, "lambda_0.8", fn),
        }
        for name, fn in qgroup_defs.items()
    }

    multi = [q for q in preserve["questions"] if len(qdomains(q)) > 1]
    multi_changed = []
    trust_changed = 0
    prior_delta = []
    for q in preserve["questions"]:
        a = q["arms"]["lambda_0.8"]
        b = q["arms"]["lambda_0.8_single_domain"]
        if set(a["refs"]) != set(b["refs"]) or a["noise"] != b["noise"] or a["out_of_domain"] != b["out_of_domain"] or a["gt"] != b["gt"]:
            multi_changed.append(q["id"])
        for c in q["candidates"]:
            if abs(c["trust"]["trust_score"] - c["single_domain_trust"]["trust_score"]) > 1e-12:
                trust_changed += 1
                prior_delta.append(abs(c["fuses"]["0.8"]["trust_prior"] - c["single_domain_fuse_lambda_0_8"]["trust_prior"]))

    multi_summary = {}
    for arm in ["lambda_0.8", "lambda_0.8_single_domain"]:
        multi_summary[arm] = {
            "questions": len(multi),
            "gt": sum(bool(q["arms"][arm]["gt"]) for q in multi),
            "noise": sum(q["arms"][arm]["noise"] for q in multi),
            "crosstalk": sum(bool(q["arms"][arm]["crosstalk"]) for q in multi),
            "out_of_domain": sum(q["arms"][arm]["out_of_domain"] for q in multi),
        }

    coverage = preserve["summary"]["coverage"]
    result = {
        "schema_version": "store-gov-analysis-summary-v1",
        "generated_at": data["generated_at"],
        "input": INPUT.name,
        "aggregate_domain_only": agg,
        "aggregate_all_questions": agg_all,
        "aggregate_archive": agg_archive,
        "lambda_0_noise_diffs": d0,
        "lambda_0_8_diffs": d08,
        "candidate_groups": candidate_groups,
        "question_groups": question_groups,
        "conflict_cost": {"entry": conflict_cost(entry), "doc": conflict_cost(doc)},
        "multi_domain": {
            "summary": multi_summary,
            "changed_questions": len(multi_changed),
            "changed_question_ids": multi_changed,
            "trust_changed_candidate_instances": trust_changed,
            "candidate_instances": sum(len(q["candidates"]) for q in preserve["questions"]),
            "mean_abs_prior_delta": sum(prior_delta) / len(prior_delta) if prior_delta else None,
            "max_abs_prior_delta": max(prior_delta) if prior_delta else None,
        },
        "coverage": coverage,
        "conclusions": {
            "broad_answer_retest": "skip",
            "reason": "No stable question-level GT gain; lambda=0.8 only improves one synthetic project crosstalk case while increasing noise elsewhere and reducing selected GT instances.",
            "keep_baseline": True,
            "keep_preserve_conflict": True,
            "gov_role": "audit/observation until stale/suspect/anchor-drift/freshness samples exist",
        },
        "corrections": [
            "The experiment report attributes lambda=0.8 noise +3 to sup_011; per-question replay shows sup_011 noise is unchanged (2->2). The +3 comes from sup_004, sup_013, and sup_010 (+1 each).",
            "The report says entry family mapping saves 9 questions. More precisely: 10 questions are affected, 1 loses GT, 7 lose GT instances but retain GT via family alternates, and 2 never lose GT.",
        ],
    }
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = []
    lines.append("# Store Gov 三轮对照：独立只读复核")
    lines.append("")
    lines.append(f"> generated_at: {data['generated_at']} | input: `{INPUT.name}` | scope: 本机 205 题 / Mode B / 零 LLM")
    lines.append("")
    lines.append("## 1. 总结论")
    lines.append("")
    lines.append("- **保留 baseline Credit Fuse**；`[beta] fuse_v0=false`。")
    lines.append("- **冲突继续 preserve/A3**；entry/doc 硬删都判负。")
    lines.append("- **Trust 先验没有稳健增量**：全量 GT 题命中不变，但选中 GT 实例 319→308，低相关噪声 58→61。")
    lines.append("- **不做广泛答案级复测**；当前样本不足以支持 λ>0 的收益假设。")
    lines.append("- Gov 层继续作为审计/观测层，等待 STALE/SUSPECT/UNKNOWN、anchor drift 和 Freshness 样本。")
    lines.append("")
    lines.append("## 2. 总表复现")
    lines.append("")
    lines.append("| arm | GT | 串扰 | 外域 | 噪声 |")
    lines.append("|---|---:|---:|---:|---:|")
    for arm in arms:
        a = agg_archive[arm]
        lines.append(f"| {arm} | {a['gt'][0]}/{a['gt'][1]} | {a['crosstalk'][0]}/{a['crosstalk'][1]} | {a['out_of_domain'][0]}/{a['out_of_domain'][1]} | {a['noise'][0]}/{a['noise'][1]} |")
    lines.append("")
    lines.append("注：GT/串扰/外域使用有 domain 的 169 题口径；低相关噪声使用全部 205 题口径，与归档指标一致。全 205 题选中证据总数为 1,226，domain 口径为 1,010。")
    lines.append("")
    lines.append("## 3. λ=0 与 λ=0.8 的题级归因")
    lines.append("")
    lines.append("### 3.1 λ=0 的噪声 −2")
    lines.append("")
    for row in d0:
        lines.append(f"- `{row['id']}`：噪声 {row['b_noise']}→{row['a_noise']}。")
    lines.append("")
    lines.append("结论：λ=0 的收益来自去掉 Credit、只按相似度排序，不是 Trust 先验。")
    lines.append("")
    lines.append("### 3.2 λ=0.8 的变化")
    lines.append("")
    for row in d08:
        lines.append(f"- `{row['id']}`：ΔGT={row['delta']['gt']}，Δ串扰={row['delta']['crosstalk']}，Δ外域={row['delta']['out_of_domain']}，Δ噪声={row['delta']['noise']}。")
    lines.append("")
    lines.append("- 串扰/外域各 −1 全部来自 `sup_011`，即 22-entry 合成项目中的单题效应。")
    lines.append("- **纠正原报告**：`sup_011` 噪声保持 2→2；λ=0.8 的噪声 +3 来自 `sup_004`、`sup_013`、`sup_010`，各 +1。")
    lines.append("- `proj-ember` 9 题内部：串扰 6→5，但噪声 10→12，收益与代价同时出现。")
    lines.append("")
    lines.append("## 4. Trust 子集")
    lines.append("")
    lines.append("### 4.1 选中证据构成")
    lines.append("")
    for group in ["source_type", "alias", "scope_fit", "trust"]:
        lines.append(f"#### {group}")
        lines.append("")
        lines.append("| group | baseline selected | λ=0.8 selected | baseline GT | λ=0.8 GT | baseline noise | λ=0.8 noise |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
        b = candidate_groups[group]["baseline"]
        l = candidate_groups[group]["lambda_0.8"]
        for k in sorted(set(b["counts"]) | set(l["counts"])):
            lines.append(f"| {k} | {b['counts'].get(k,0)} | {l['counts'].get(k,0)} | {b['quality'].get(k+'|gt',0)} | {l['quality'].get(k+'|gt',0)} | {b['quality'].get(k+'|noise',0)} | {l['quality'].get(k+'|noise',0)} |")
        lines.append("")
    lines.append("要点：")
    lines.append("")
    lines.append("- λ=0.8 提升 formal 选中量（423→458），但 project_doc/meeting/chat 的 GT 实例分别下降 117→108、52→47、14→10。")
    lines.append("- alias GT 实例 52→46；没有 alias 子集收益。")
    lines.append("- scope_fit=1.0 的 GT 实例 318→307，噪声 36→39；scope_fit=0.7 只减少 1 条串扰，噪声不变。")
    lines.append("- Trust<0.7 的选中证据 40→19，全部是噪声；但高相关低 Trust GT 分母为 0，无法检验恢复能力。")
    lines.append("- 没有任何题级子集出现 GT 提升；唯一可见收益是 `proj-ember` 串扰单题。")
    lines.append("")
    lines.append("### 4.2 题级子集")
    lines.append("")
    for group in ["primary_domain", "multi_domain", "gt_source", "gt_alias"]:
        lines.append(f"#### {group}")
        lines.append("")
        b = question_groups[group]["baseline"]
        l = question_groups[group]["lambda_0.8"]
        lines.append("| group | N | GT baseline→λ0.8 | 串扰 baseline→λ0.8 | 噪声 baseline→λ0.8 |")
        lines.append("|---|---:|---:|---:|---:|")
        for k in sorted(b):
            label = k.replace("|", "\\|")
            lines.append(f"| {label} | {b[k]['questions']} | {b[k]['gt_n']}→{l[k]['gt_n']} | {b[k]['ct_n']}→{l[k]['ct_n']} | {b[k]['noise_n']}→{l[k]['noise_n']} |")
        lines.append("")
    lines.append("## 5. 冲突硬删成本")
    lines.append("")
    lines.append("| scope | drop 实例 | GT 实例 | 非冲突连坐 | 受影响题 | 最终失 GT 题 | 家族替代保住 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for name, scope in [("entry", entry), ("doc", doc)]:
        c = result["conflict_cost"][name]
        lines.append(f"| {name} | {c['candidate_instances']} | {c['gt_instances_dropped']} | {c['non_conflict_instances_dropped']} | {c['affected_questions']} | {c['lost_gt_questions']} | {c['saved_by_family_questions']} |")
    lines.append("")
    lines.append("- entry 最终只掉 `sup_020` 一题；7 题丢掉 GT 实例但由家族替代保住，另 2 题未丢 GT。")
    lines.append("- doc 最终掉 5 题：`sup_010`、`sup_011`、`sup_013`、`sup_014`、`sup_020`；38 条非冲突 chunk 连坐是额外成本。")
    lines.append("- 硬删还会让冲突伙伴不在剪枝集，`conflictFlag=false`，A3 双面卡片被吞掉，因此 preserve 是唯一生产语义。")
    lines.append("")
    lines.append("## 6. 多域口径差")
    lines.append("")
    m = result["multi_domain"]
    lines.append(f"- 多域题 41/205；多域 Trust 与单项目 Trust 改动了 {m['changed_questions']} 题的选中集合。")
    lines.append(f"- Trust 值变化候选实例 {m['trust_changed_candidate_instances']}/{m['candidate_instances']}；先验平均绝对差 {m['mean_abs_prior_delta']:.4f}。")
    lines.append(f"- 多域 λ=0.8：GT {m['summary']['lambda_0.8']['gt']}，噪声 {m['summary']['lambda_0.8']['noise']}。")
    lines.append(f"- 单项目 λ=0.8：GT {m['summary']['lambda_0.8_single_domain']['gt']}，噪声 {m['summary']['lambda_0.8_single_domain']['noise']}。")
    lines.append("")
    lines.append("结论：多域口径不是小差异。若生产 pipeline 只使用单个路由项目，Trust 先参会明显恶化多域题；在路由口径统一前，不应启用 λ>0。")
    lines.append("")
    lines.append("## 7. 零方差与未检验分支")
    lines.append("")
    lines.append(f"- candidate_total: {coverage['candidate_total']}")
    lines.append(f"- anchor_state_counts: {coverage['anchor_state_counts']}")
    lines.append(f"- trust_anchor_counts: {coverage['trust_anchor_counts']}")
    lines.append(f"- liveness_state_counts: {coverage['liveness_state_counts']}")
    lines.append(f"- freshness_coverage_counts: {coverage['freshness_coverage_counts']}")
    lines.append(f"- conflict_candidate_count: {coverage['conflict_candidate_count']}，conflict_candidate_docs: {coverage['conflict_candidate_docs']}")
    lines.append("")
    lines.append("因此本轮不能外推：STALE/SUSPECT/UNKNOWN、Freshness、anchor drift、大规模冲突、企业真实项目。")
    lines.append("")
    lines.append("## 8. 是否值得答案级复测")
    lines.append("")
    lines.append("**建议：跳过广泛答案级复测。**")
    lines.append("")
    lines.append("理由：")
    lines.append("")
    lines.append("1. 没有题级 GT 提升；")
    lines.append("2. 唯一串扰收益来自 22-entry 合成项目单题；")
    lines.append("3. 噪声与选中 GT 实例同时恶化；")
    lines.append("4. 多域口径差可能主导结果；")
    lines.append("5. 关键治理分支零样本/零方差。")
    lines.append("")
    lines.append("若一定要做，只建议预注册一个 `proj-ember` 机制探针，明确它是单项目合成样本，不把它当普遍收益；预期收益上限是串扰 −1，代价是噪声 +2，不值得 LLM 成本。")
    lines.append("")
    lines.append("## 9. 建议下一步")
    lines.append("")
    lines.append("1. 保持 baseline Credit Fuse 与 preserve/A3；")
    lines.append("2. Gov 继续做审计和观测；")
    lines.append("3. 补 STALE/SUSPECT/UNKNOWN、anchor drift、Freshness 样本；")
    lines.append("4. 扩大 conflict 样本；")
    lines.append("5. 统一多域题的生产路由口径；")
    lines.append("6. 在有明确零 LLM 收益后再考虑答案级子集评测。")
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT_JSON} and {OUT_MD}")


if __name__ == "__main__":
    main()
