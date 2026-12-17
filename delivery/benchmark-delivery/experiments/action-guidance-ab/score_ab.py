import concurrent.futures
import subprocess
from pathlib import Path

ROOT = Path('<QAQ_RESULTS>/bench-results/action-guidance-ab')
QAQ_ROOT = Path('<QAQ_ROOT>/qaq-agent')
BIN = QAQ_ROOT / 'bin'
CONFIG = QAQ_ROOT / 'config-step-128k-sse.toml'
DB = QAQ_ROOT / 'bench.db'
QUESTIONS = ROOT / 'questions-24.jsonl'
ARMS = ('baseline', 'format', 'guided')


def evidence_export(arm):
    out = ROOT / 'scoring' / f'ab-{arm}-modeB'
    cmd = [
        str(BIN / 'qaq-bench.exe'), 'evidence-export',
        '-results', str(ROOT / f'ab-{arm}-modeB.jsonl'),
        '-questions', str(QUESTIONS),
        '-db', str(DB),
        '-out', str(out),
    ]
    subprocess.run(cmd, check=True)


def judge(arm):
    out = ROOT / 'scoring' / f'ab-{arm}-modeB'
    cmd = [
        str(BIN / 'qaq-judge-v3.exe'),
        '-config', str(CONFIG),
        '-results', str(ROOT / f'ab-{arm}-modeB.jsonl'),
        '-questions', str(QUESTIONS),
        '-evidence', str(out) + '.evidence.jsonl',
        '-out', str(out) + '.judge.jsonl',
        '-out-md', str(out) + '.judge.md',
        '-concurrency', '1',
    ]
    subprocess.run(cmd, check=True)


def main():
    (ROOT / 'scoring').mkdir(parents=True, exist_ok=True)
    for arm in ARMS:
        evidence_export(arm)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(judge, ARMS))
    print('scoring=ok')


if __name__ == '__main__':
    main()
