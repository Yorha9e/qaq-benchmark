import concurrent.futures
import json
import subprocess
import time
from pathlib import Path

ROOT = Path('<QAQ_RESULTS>/bench-results/action-guidance-ab')
QUESTIONS = ROOT / 'questions-24.jsonl'
QAQ = Path('<QAQ_ROOT>/qaq-agent/bin/qaq.exe')
GOV_CONFIG = Path('<QAQ_RESULTS>/bench-results/final-r2/gov-qaqd.toml')
QA_CONFIG = Path('<QAQ_ROOT>/qaq-agent/config-step-128k-sse.toml')
THREADS = ROOT / 'go-reco-threads'
TRACES = ROOT / 'go-reco-traces'
RAW_OUT = ROOT / 'go-recommendations.raw.jsonl'
GUIDANCE_OUT = ROOT / 'go-recommendations.guidance.json'
CONCURRENCY = 3


def run_one(question):
    qid = question['id']
    is_gov = question.get('origin') == 'gov-bench-v2'
    config = GOV_CONFIG if is_gov else QA_CONFIG
    server = 'http://127.0.0.1:8098' if is_gov else 'http://127.0.0.1:8096'
    token = 'gov-bench-v2-token' if is_gov else 'bench-token'
    domain = question.get('project_domain')
    project = domain if isinstance(domain, str) and domain and domain != 'global' else ''
    if is_gov:
        project = 'golang-im'
    cmd = [
        str(QAQ), 'ask',
        '-config', str(config),
        '-server', server,
        '-token', token,
        '-q', question['question'],
        '-threads', str(THREADS / f'{qid}.db'),
        '-snapshots', '',
        '-trace-dir', str(TRACES),
    ]
    if project:
        cmd.extend(['-project', project])
    last_error = ''
    for attempt in range(2):
        started = time.monotonic()
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        payload = None
        for line in reversed(proc.stdout.splitlines()):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
                break
            except json.JSONDecodeError:
                continue
        if proc.returncode == 0 and isinstance(payload, dict) and payload.get('action') in {'A0', 'A1', 'A2', 'A3', 'A4'}:
            refs = [e.get('source_ref') for e in payload.get('evidence', []) if e.get('source_ref')]
            return {
                'qid': qid,
                'origin': question.get('origin'),
                'expected_action': question.get('expect_action'),
                'question': question['question'],
                'recommended_action': payload.get('action'),
                'answer_credit': payload.get('answer_credit'),
                'conflict_flag': payload.get('conflict_flag'),
                'reason': payload.get('reason', ''),
                'evidence_refs': refs,
                'trace_id': payload.get('trace_id', ''),
                'token_usage': payload.get('token_usage'),
                'elapsed_ms': elapsed_ms,
                'returncode': proc.returncode,
                'error': '',
                'raw_payload': payload,
            }
        last_error = proc.stderr.strip() or proc.stdout.strip() or f'returncode={proc.returncode}'
    return {
        'qid': qid,
        'origin': question.get('origin'),
        'expected_action': question.get('expect_action'),
        'question': question['question'],
        'recommended_action': '',
        'error': last_error,
        'returncode': proc.returncode,
        'elapsed_ms': elapsed_ms,
    }


def main():
    THREADS.mkdir(parents=True, exist_ok=True)
    TRACES.mkdir(parents=True, exist_ok=True)
    questions = [json.loads(line) for line in QUESTIONS.read_text(encoding='utf-8').splitlines() if line.strip()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        rows = list(pool.map(run_one, questions))
    errors = [r for r in rows if r.get('error')]
    RAW_OUT.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n', encoding='utf-8')
    guidance = {}
    for row in rows:
        if row.get('error'):
            continue
        guidance[row['qid']] = {
            'recommended_action': row['recommended_action'],
            'answer_credit': row['answer_credit'],
            'conflict_flag': row['conflict_flag'],
            'reason': row['reason'],
            'evidence_refs': row['evidence_refs'],
            'trace_id': row['trace_id'],
        }
    GUIDANCE_OUT.write_text(json.dumps(guidance, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'rows': len(rows), 'errors': len(errors), 'guidance': len(guidance)}, ensure_ascii=False))
    if errors:
        for row in errors:
            print(row['qid'], row['error'][:300])
        raise SystemExit(1)


if __name__ == '__main__':
    main()
