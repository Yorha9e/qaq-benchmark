import collections
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path('<QAQ_RESULTS>/bench-results/action-guidance-ab')
QUESTIONS = ROOT / 'questions-24.jsonl'
GUIDANCE = ROOT / 'go-recommendations.guidance.json'
ARMS = ('baseline', 'format', 'guided')


def load_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def pct(n, d):
    return None if d == 0 else n / d


def aggregate(rows, judges, questions):
    auto = []
    arbitration = 0
    unsupported = 0
    unverifiable = 0
    supported = 0
    truncated = 0
    facts_covered = 0
    facts_total = 0
    judged_count = 0
    gen_error = 0
    for row in rows:
        judge = (judges.get(row['qid']) or {}).get('judge_v3') or {}
        if row.get('error'):
            gen_error += 1
        if judge.get('judged'):
            judged_count += 1
        if judge.get('arbitration_needed'):
            arbitration += 1
        elif judge.get('judged'):
            auto.append(judge.get('correct') == 1)
        unsupported += len(judge.get('unsupported_extra') or [])
        unverifiable += len(judge.get('unverifiable_extra') or [])
        supported += len(judge.get('supported_extra') or [])
        truncated += bool(judge.get('evidence_truncated'))
        facts_covered += int(judge.get('facts_covered') or 0)
        facts_total += int(judge.get('facts_total') or 0)
    observed = [r for r in rows if r.get('observed_action')]
    expected_pairs = [(r, questions[r['qid']].get('expect_action')) for r in observed]
    action_correct = sum(r.get('observed_action') == expected for r, expected in expected_pairs)
    compliance_pairs = [(r, r.get('recommended_action')) for r in observed if r.get('recommended_action')]
    compliance = sum(r.get('observed_action') == recommended for r, recommended in compliance_pairs)
    return {
        'rows': len(rows),
        'errors': gen_error,
        'empty_answers': sum(not str(r.get('answer') or '').strip() for r in rows),
        'length_finishes': sum(r.get('finish_reason') == 'length' for r in rows),
        'judged_rows': judged_count,
        'automatic_denominator': len(auto),
        'automatic_correct': sum(auto),
        'automatic_accuracy': pct(sum(auto), len(auto)),
        'arbitration_rows': arbitration,
        'arbitration_rate': pct(arbitration, judged_count),
        'unsupported_extra_claims': unsupported,
        'unverifiable_extra_claims': unverifiable,
        'supported_extra_claims': supported,
        'evidence_truncated_rows': truncated,
        'facts_covered': facts_covered,
        'facts_total': facts_total,
        'fact_coverage_micro': pct(facts_covered, facts_total),
        'citation_crosstalk': sum(int((r.get('evidence_scope') or {}).get('out_of_domain_refs') or 0) for r in rows),
        'observed_action_rows': len(observed),
        'missing_action_rows': len(rows) - len(observed),
        'action_accuracy': pct(action_correct, len(expected_pairs)),
        'action_correct': action_correct,
        'action_denominator': len(expected_pairs),
        'guidance_compliance': pct(compliance, len(compliance_pairs)),
        'guidance_compliance_correct': compliance,
        'guidance_compliance_denominator': len(compliance_pairs),
        'latency_ms_sum': sum(int(r.get('latency_ms') or 0) for r in rows),
        'tool_calls_sum': sum(int(r.get('tool_calls') or 0) for r in rows),
    }


def main():
    questions = {r['id']: r for r in load_jsonl(QUESTIONS)}
    guidance = json.loads(GUIDANCE.read_text(encoding='utf-8'))
    summary = {
        'schema_version': 'qaq-action-guidance-ab-v1',
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'questions': len(questions),
        'guidance': len(guidance),
        'arms': {},
        'strata': {},
    }
    all_rows = {}
    for arm in ARMS:
        rows = load_jsonl(ROOT / f'ab-{arm}-modeB.jsonl')
        judges = {r['qid']: r for r in load_jsonl(ROOT / 'scoring' / f'ab-{arm}-modeB.judge.jsonl')}
        all_rows[arm] = rows
        summary['arms'][arm] = aggregate(rows, judges, questions)
        summary['strata'][arm] = {}
        for group in ('gov-bench-v2', 'qaq-agent'):
            subset = [r for r in rows if questions[r['qid']].get('origin') == group or (group == 'qaq-agent' and questions[r['qid']].get('origin') != 'gov-bench-v2')]
            summary['strata'][arm][group] = aggregate(subset, judges, questions)
        summary['strata'][arm]['by_expected_action'] = {}
        for action in ('A0', 'A1', 'A2', 'A3', 'A4'):
            subset = [r for r in rows if questions[r['qid']].get('expect_action') == action]
            if subset:
                summary['strata'][arm]['by_expected_action'][action] = aggregate(subset, judges, questions)
        summary['arms'][arm]['results_sha256'] = hashlib.sha256((ROOT / f'ab-{arm}-modeB.jsonl').read_bytes()).hexdigest()
        summary['arms'][arm]['judge_sha256'] = hashlib.sha256((ROOT / 'scoring' / f'ab-{arm}-modeB.judge.jsonl').read_bytes()).hexdigest()

    base = summary['arms']['baseline']
    fmt = summary['arms']['format']
    guided = summary['arms']['guided']
    summary['comparison'] = {
        'format_vs_baseline': {
            'auto_accuracy_delta': None if base['automatic_accuracy'] is None or fmt['automatic_accuracy'] is None else fmt['automatic_accuracy'] - base['automatic_accuracy'],
            'fact_coverage_delta': None if base['fact_coverage_micro'] is None or fmt['fact_coverage_micro'] is None else fmt['fact_coverage_micro'] - base['fact_coverage_micro'],
            'arbitration_delta': fmt['arbitration_rows'] - base['arbitration_rows'],
        },
        'guided_vs_format': {
            'auto_accuracy_delta': None if fmt['automatic_accuracy'] is None or guided['automatic_accuracy'] is None else guided['automatic_accuracy'] - fmt['automatic_accuracy'],
            'fact_coverage_delta': None if fmt['fact_coverage_micro'] is None or guided['fact_coverage_micro'] is None else guided['fact_coverage_micro'] - fmt['fact_coverage_micro'],
            'action_accuracy_delta': None if fmt['action_accuracy'] is None or guided['action_accuracy'] is None else guided['action_accuracy'] - fmt['action_accuracy'],
            'arbitration_delta': guided['arbitration_rows'] - fmt['arbitration_rows'],
            'crosstalk_delta': guided['citation_crosstalk'] - fmt['citation_crosstalk'],
        },
    }
    answer_ok = guided['automatic_accuracy'] is not None and fmt['automatic_accuracy'] is not None and guided['automatic_accuracy'] >= fmt['automatic_accuracy']
    action_ok = guided['action_accuracy'] is not None and fmt['action_accuracy'] is not None and guided['action_accuracy'] > fmt['action_accuracy']
    if answer_ok and action_ok and guided['citation_crosstalk'] <= fmt['citation_crosstalk']:
        verdict = 'promising'
    elif (guided['automatic_accuracy'] is not None and fmt['automatic_accuracy'] is not None and guided['automatic_accuracy'] < fmt['automatic_accuracy']) or (guided['action_accuracy'] is not None and fmt['action_accuracy'] is not None and guided['action_accuracy'] <= fmt['action_accuracy']):
        verdict = 'not_supported'
    else:
        verdict = 'inconclusive'
    summary['verdict'] = verdict

    out_json = ROOT / 'ACTION-GUIDANCE-AB.json'
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def fp(value):
        return 'N/A' if value is None else f'{value * 100:.2f}%'

    lines = [
        '# Action Guidance A/B 实验报告',
        '',
        f"> generated_at: {summary['generated_at']}  ",
        f"> verdict: `{verdict}`",
        '',
        '## 1. 实验设计',
        '',
        '- 24 题：18 道 gov action 题 + 6 道代表问答。',
        '- 三臂：baseline（无动作输出）、format（只要求输出 ACTION）、guided（Go 推荐动作 + 要求输出 ACTION）。',
        '- Go 推荐来自 `qaq ask` 真实治理管道；引导文件不含 `expect_action`、gold answer 或 answer facts。',
        '- pi 使用 combo + multi-domain + query≤3 + turns=8；三臂并发总计 3。',
        '',
        '## 2. 总体结果',
        '',
        '| 指标 | baseline | format | guided |',
        '|---|---:|---:|---:|',
    ]
    for label, key, formatter in [
        ('行数', 'rows', str),
        ('运行错误', 'errors', str),
        ('空答案', 'empty_answers', str),
        ('自动分母', 'automatic_denominator', str),
        ('自动正确', 'automatic_correct', str),
        ('自动准确率', 'automatic_accuracy', fp),
        ('事实覆盖', 'fact_coverage_micro', fp),
        ('仲裁行', 'arbitration_rows', str),
        ('unsupported extra', 'unsupported_extra_claims', str),
        ('unverifiable extra', 'unverifiable_extra_claims', str),
        ('crosstalk', 'citation_crosstalk', str),
        ('动作输出行', 'observed_action_rows', str),
        ('真实动作准确率', 'action_accuracy', fp),
        ('Go 引导遵循率', 'guidance_compliance', fp),
    ]:
        lines.append(f"| {label} | {formatter(summary['arms']['baseline'][key])} | {formatter(summary['arms']['format'][key])} | {formatter(summary['arms']['guided'][key])} |")
    lines.extend(['', '## 3. 分组结果', ''])
    for group in ('gov-bench-v2', 'qaq-agent'):
        lines.append(f'### {group}')
        lines.append('')
        lines.append('| 指标 | baseline | format | guided |')
        lines.append('|---|---:|---:|---:|')
        for label, key, formatter in [
            ('行数', 'rows', str),
            ('自动准确率', 'automatic_accuracy', fp),
            ('事实覆盖', 'fact_coverage_micro', fp),
            ('真实动作准确率', 'action_accuracy', fp),
            ('Go 引导遵循率', 'guidance_compliance', fp),
            ('仲裁行', 'arbitration_rows', str),
        ]:
            lines.append(f"| {label} | {formatter(summary['strata']['baseline'][group][key])} | {formatter(summary['strata']['format'][group][key])} | {formatter(summary['strata']['guided'][group][key])} |")
        lines.append('')
    lines.extend(['## 4. 判读', ''])
    if verdict == 'promising':
        lines.append('- Guided 臂在真实动作准确率上提升，且答案自动准确率不下降、crosstalk 不升，值得进入 benchmark v2。')
    elif verdict == 'not_supported':
        lines.append('- Guided 臂未显示收益：答案事实覆盖/自动准确率或真实动作准确率下降。当前小样本不支持把动作引导加入默认 pi 流程。')
    else:
        lines.append('- 结果混合或样本不足，不能得出有效/无效结论；如实归档，留作未来展望。')
    lines.extend([
        '',
        '## 5. 限制',
        '',
        '- 24 题小样本，只用于方向性判断，不宣称统计显著性。',
        '- 三臂自动分母分别只有 5/3/5 行，仲裁占比很高；自动准确率波动可能被少量样本放大。',
        '- Go 推荐动作本身可能错误，因此同时报告真实动作准确率与引导遵循率。',
        '- judge-v3 与被测模型同族，自动准确率只作相对信号。',
        '- 本实验不包含低权限 Trae-like harness，只验证 pi 内动作引导。',
        '',
    ])
    out_md = ROOT / 'ACTION-GUIDANCE-AB.md'
    out_md.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(out_json)
    print(out_md)
    print(json.dumps({'verdict': verdict, 'arms': summary['arms'], 'comparison': summary['comparison']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
