#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""内容裁判全机判化 · beta 可行性原型 v1（方案 ho_101a09f7e27b §6，零 LLM 只读）。

v0→v1 修正（依据 v0 分歧样例归因）：
  1. 标识符只留判别性 token（含数字/连字符/下划线/全大写缩写/驼峰），普通英文词归入
     en_words 0.5 召回门槛——v0 的 [a-z]{2,} 吞词导致 0.8 门槛误杀双语括号答案；
  2. CJK 二元组按原始连续片段取（v0 先删停用字符会造跨界假二元组）；
  3. fail-closed 否决：答案含"无法/不确定/not stated"类拒答标记且 fact 为肯定式
     （本身无否定词）→ 判未覆盖（防"拒答但提及关键词"假阳性）；
  4. 行级输出 strict（全要点覆盖）与 soft（≥80% 覆盖）双口径。

校准：与归档 judge.facts[].verdict 按 index 对齐，长度不符行剔除。
用法：python bench-results/analysis/machine_judge_beta.py   （qaq-agent/ 下）
输出：bench-results/analysis/machine_judge_beta.json + stdout
"""
import datetime
import json
import os
import re
import unicodedata
from collections import Counter, defaultdict

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
QF = os.path.join(ROOT, "bench-questions", "bench-questions-v0.jsonl")
CONFIGS = {
    "enhanced-modeA": "bench-results/full-enhanced-modeA.jsonl",
    "enhanced-modeB": "bench-results/full-enhanced-modeB.jsonl",
    "naive-rag": "bench-results/full-naive-rag.jsonl",
    "bare-llm": "bench-results/full-bare-llm.jsonl",
}
THETA_CJK = 0.45
THETA_EN = 0.50
SOFT_ROW = 0.8

NEG_MARK = re.compile(r"(不|未|无|没有|禁止|不再|无法|not|no\b|never|without|cannot|can't|isn't|aren't|doesn't|don't)", re.I)
FAIL_CLOSED = re.compile(
    r"(无法(?:从|据此|确定|确认|作答|判断)|不能(?:确定|确认)|不确定|未(?:明确|提及|提供|说明)|没有[^。]{0,8}(?:说明|提供|提及|记录)"
    r"|not\s+(?:explicitly\s+)?(?:stated|specified|mentioned|determined|available|provided)"
    r"|unclear|cannot\s+(?:determine|confirm|verify|be)\b|unable\s+to\s+(?:determine|confirm)|"
    r"insufficient\s+(?:evidence|information))", re.I)
STOP_EN = set("""the a an and or of to in on for with that this these those is are was were be been being
must state indicate note mention answer query provided provide information why does do did not no yes
can could should would will may might if then than from by as at it its their his her our your my
point some any all both each other more most such only also very just about into over under
also including includes included include example examples for instance et al etc
requested request plan plans planned suggest suggested earlier later prior previous
""".split())
STOP_CJK = set("的了和与是在有对把被从到而不也都很就还只则其中及其所述该此这些那些可以需要应当如果那么并且或者及等对于进行相关具体")

RE_NUM = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}:\d{2}|\d+(?:\.\d+)+|\d+")
# 判别性标识符：含数字/连字符/下划线，或全大写缩写(≥2)，或驼峰
RE_ID_DISCRIM = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[-_][A-Za-z0-9]+)+|[A-Za-z]*\d[A-Za-z0-9.\-]*|[A-Z]{2,}|[a-z]+[A-Z][A-Za-z0-9]*")
RE_CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
RE_EN_WORD = re.compile(r"[a-zA-Z][a-zA-Z0-9\-_']{2,}")


def norm_text(s):
    return unicodedata.normalize("NFKC", s or "").lower()


def num_tokens(s):
    out = set()
    for m in RE_NUM.finditer(norm_text(s)):
        t = m.group(0)
        if re.match(r"\d{4}-\d{1,2}-\d{1,2}$", t):
            y, mo, d = t.split("-")
            out.update({y, str(int(mo)), str(int(d))})
        elif re.match(r"\d{1,2}:\d{2}$", t):
            out.add(str(int(t.split(":")[0])))
        else:
            out.add(t.lstrip("0") or "0")
    return out


def disc_ids(s):
    """判别性标识符（保留大小写信号；归一为小写比对）。"""
    return {m.group(0).lower() for m in RE_ID_DISCRIM.finditer(s or "")}


def cjk_bigrams(s):
    grams = set()
    for run in RE_CJK_RUN.findall(norm_text(s)):
        if len(run) == 1:
            grams.add(run)
        for i in range(len(run) - 1):
            grams.add(run[i] + run[i + 1])
    return grams


def en_words(s):
    return {m.group(0).lower().strip("-_'") for m in RE_EN_WORD.finditer(norm_text(s))
            if m.group(0).lower().strip("-_'") not in STOP_EN}


def fact_covered(fact, answer):
    nf, na = norm_text(fact), norm_text(answer)
    # Must·数字（fact 数字必须全部出现在答案）
    fnums, anums = num_tokens(nf), num_tokens(na)
    if not fnums <= anums:
        return False
    # Must·判别性标识符（≤2 个必须全中，多则 0.8 容差）
    fids, aids = disc_ids(fact), disc_ids(answer)
    if fids:
        hit = len(fids & aids)
        need = 1.0 if len(fids) <= 2 else 0.8
        if hit < need * len(fids):
            return False
    # Any·CJK 二元组召回
    fg, ag = cjk_bigrams(nf), cjk_bigrams(na)
    cjk_ok = True
    if fg:
        cjk_ok = len(fg & ag) / len(fg) >= THETA_CJK
    # Any·英文实词召回
    fw, aw = en_words(nf), en_words(na)
    en_ok = True
    if fw:
        en_ok = len(fw & aw) / len(fw) >= THETA_EN
    if not (cjk_ok or en_ok):
        return False
    if not fg and not fw and not fnums and not fids:
        return False
    # Neg 守卫：fact 含否定而答案不含任何否定 → 未覆盖
    if NEG_MARK.search(nf) and not NEG_MARK.search(na):
        return False
    # fail-closed 否决：答案是拒答语态且 fact 为肯定式 → 未覆盖
    if not NEG_MARK.search(nf) and FAIL_CLOSED.search(na):
        return False
    return True


def judge_row_machine(facts, answer):
    return [fact_covered(f, answer) for f in facts]


def confusion(pairs):
    c = Counter((p, g) for p, g in pairs)
    tp, fp = c[(1, 1)], c[(1, 0)]
    tn, fn = c[(0, 0)], c[(0, 1)]
    n = tp + fp + tn + fn
    acc = (tp + tn) / n if n else None
    all1 = (tp + fn) / n if n else None
    return {
        "tp": tp, "fp": fp, "tn": tn, "fn": fn, "n": n,
        "agreement": round(acc, 4) if acc is not None else None,
        "all1_baseline": round(all1, 4) if all1 is not None else None,
        "recall_verdict1": round(tp / (tp + fn), 4) if (tp + fn) else None,
        "recall_verdict0": round(tn / (tn + fp), 4) if (tn + fp) else None,
        "precision_verdict1": round(tp / (tp + fp), 4) if (tp + fp) else None,
    }


def fmt(v):
    return "-" if v is None else "%.3f" % v


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    qs = {q["id"]: q for q in load_jsonl(QF)}
    out = {"version": "beta-v1",
           "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
           "theta_cjk": THETA_CJK, "theta_en": THETA_EN,
           "soft_row": SOFT_ROW, "configs": {}}
    for name, rel in CONFIGS.items():
        rows = load_jsonl(os.path.join(ROOT, rel))
        fact_pairs = []
        row_pairs_strict, row_pairs_soft = [], []
        by_type_fact = defaultdict(list)
        skipped_align = skipped_nofacts = 0
        fn_samples, fp_samples = [], []
        for r in rows:
            q = qs.get(r["qid"])
            j = r.get("judge") or {}
            if q is None or not isinstance(j.get("correct"), int):
                continue
            af = q.get("answer_facts") or []
            jf = j.get("facts") or []
            if not af:
                skipped_nofacts += 1
                continue
            if len(af) != len(jf):
                skipped_align += 1
                continue
            mflags = judge_row_machine(af, r.get("answer") or "")
            for i, f in enumerate(af):
                gold = 1 if jf[i].get("verdict") == 1 else 0
                pred = 1 if mflags[i] else 0
                fact_pairs.append((pred, gold))
                by_type_fact[r.get("type", "?")].append((pred, gold))
                if not pred and gold == 1 and len(fn_samples) < 10:
                    fn_samples.append({"qid": r["qid"], "fact": f[:140], "answer_head": (r.get("answer") or "")[:110]})
                if pred and gold == 0 and len(fp_samples) < 10:
                    fp_samples.append({"qid": r["qid"], "fact": f[:140], "answer_head": (r.get("answer") or "")[:110]})
            ratio = sum(1 for x in mflags if x) / len(mflags)
            row_pairs_strict.append((1 if all(mflags) else 0, j["correct"]))
            row_pairs_soft.append((1 if ratio >= SOFT_ROW else 0, j["correct"]))
        rc_s, rc_w = confusion(row_pairs_strict), confusion(row_pairs_soft)
        out["configs"][name] = {
            "rows_with_facts": len(row_pairs_strict),
            "skipped_align": skipped_align,
            "skipped_nofacts": skipped_nofacts,
            "fact_level": confusion(fact_pairs),
            "row_strict": rc_s,
            "row_soft": rc_w,
            "beta_acc_strict": round(sum(p for p, _ in row_pairs_strict) / max(1, len(row_pairs_strict)), 4),
            "beta_acc_soft": round(sum(p for p, _ in row_pairs_soft) / max(1, len(row_pairs_soft)), 4),
            "llm_acc_same_rows": round(sum(g for _, g in row_pairs_strict) / max(1, len(row_pairs_strict)), 4),
            "by_type_fact": {t: confusion(v) for t, v in sorted(by_type_fact.items())},
            "fn_samples": fn_samples,
            "fp_samples": fp_samples,
        }

    op = os.path.join(ROOT, "bench-results", "analysis", "machine_judge_beta.json")
    os.makedirs(os.path.dirname(op), exist_ok=True)
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    for name, r in out["configs"].items():
        fl, rs, rw = r["fact_level"], r["row_strict"], r["row_soft"]
        print("=" * 72)
        print(name, "| rows_with_facts:", r["rows_with_facts"],
              "| align_skip:", r["skipped_align"], "| nofacts_skip:", r["skipped_nofacts"])
        print("  fact 级: n=%d agree=%s (全1基线 %s) | v1召回升 %s | v0召回 %s | 判1精度 %s" % (
            fl["n"], fmt(fl["agreement"]), fmt(fl["all1_baseline"]),
            fmt(fl["recall_verdict1"]), fmt(fl["recall_verdict0"]), fmt(fl["precision_verdict1"])))
        print("  fact 混淆: TP=%d FP=%d TN=%d FN=%d" % (fl["tp"], fl["fp"], fl["tn"], fl["fn"]))
        print("  row strict: agree=%s beta_acc=%s | row soft(≥%.0f%%): agree=%s beta_acc=%s | LLM_acc(同行)=%s" % (
            fmt(rs["agreement"]), fmt(r["beta_acc_strict"]), SOFT_ROW * 100,
            fmt(rw["agreement"]), fmt(r["beta_acc_soft"]), fmt(r["llm_acc_same_rows"])))
        print("  row strict 混淆: TP=%d FP=%d TN=%d FN=%d" % (rs["tp"], rs["fp"], rs["tn"], rs["fn"]))
        print("  分题型 fact 一致率:")
        for t, c in r["by_type_fact"].items():
            print("    %-28s n=%-4d agree=%s  v0召回=%s  v1召回=%s" % (
                t, c["n"], fmt(c["agreement"]), fmt(c["recall_verdict0"]), fmt(c["recall_verdict1"])))
    print("=" * 72)
    print("written:", op)


if __name__ == "__main__":
    main()
