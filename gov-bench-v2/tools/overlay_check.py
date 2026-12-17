#!/usr/bin/env python3
"""可重复的 overlay 编译/静态检查脚本（契约 §7 / 审查 finding F8）。

背景：gov-bench-v2 的 overlay 测试文件（`gov_bench_v2_export_test.go`、
`gov_bench_v2_slots_test.go`）**不在** qaq-agent 模块里，普通 `go test ./...`
不会编译它们 → overlay 代码的编译错误只有在手工加 `-overlay` 时才会暴露。

本脚本用 Go 原生的 `-overlay` 机制（**不复制文件**）跑：
  1. `go build -overlay=... ./...`   —— 生产包仍能编译（overlay 不影响非测试包）；
  2. `go vet  -overlay=... ./...`   —— overlay 测试文件必须通过 vet（含编译检查）；
  3. `go test -overlay=... -short ./internal/bench/` —— overlay 的**离线**用例必须通过
     （`-short` 会跳过需要 8098 服务端的 live overlay，用例本身带 testing.Short 守卫）。

脚本**不会**把 overlay 文件写进 qaq-agent/internal/bench：跑前跑后都断言
「overlay 目标文件不存在」，这正是 final_validate.py 的 `overlay_not_in_production`
断言所依赖的不变量。

用法：
    python gov-bench-v2/tools/overlay_check.py [--log-dir DIR] [--qaq-agent DIR]

默认日志目录：`gov-bench-v2/results/slot-shadow/`（**新建**目录；不覆盖任何已发布产物）。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_QAQ_AGENT = ROOT.parent / "qaq-agent"
OVERLAY_JSON = ROOT / "tools" / "gov-bench-overlay.json"
# overlay 目标（相对 qaq-agent）：这些文件**不允许**出现在生产模块里。
OVERLAY_TARGETS = (
    "internal/bench/gov_bench_v2_export_test.go",
    "internal/bench/gov_bench_v2_slots_test.go",
)


def overlay_targets(overlay_json: Path) -> list[str]:
    data = json.loads(overlay_json.read_text(encoding="utf-8"))
    targets = []
    for dest in data.get("Replace", {}):
        rel = Path(dest)
        for base in (DEFAULT_QAQ_AGENT, ROOT.parent):
            try:
                targets.append(str(rel.relative_to(base)))
                break
            except ValueError:
                continue
    return sorted(set(targets))


def run(cmd: list[str], cwd: Path, log_path: Path) -> tuple[int, str]:
    started = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = time.time() - started
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        "$ " + " ".join(cmd) + f"\n\n[exit={proc.returncode} elapsed={elapsed:.1f}s]\n\n"
        + (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else ""),
        encoding="utf-8",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main() -> None:
    parser = argparse.ArgumentParser(description="gov-bench-v2 overlay 编译/vet/离线测试校验")
    parser.add_argument("--qaq-agent", default=str(DEFAULT_QAQ_AGENT), help="qaq-agent 模块目录")
    parser.add_argument("--log-dir", default=str(ROOT / "results" / "slot-shadow"), help="日志输出目录（新建，不覆盖已发布产物）")
    args = parser.parse_args()

    qaq_agent = Path(args.qaq_agent).resolve()
    log_dir = Path(args.log_dir).resolve()
    if not (qaq_agent / "go.mod").is_file():
        print(json.dumps({"ok": False, "error": f"not a go module: {qaq_agent}"}))
        raise SystemExit(2)
    if not OVERLAY_JSON.is_file():
        print(json.dumps({"ok": False, "error": f"missing overlay json: {OVERLAY_JSON}"}))
        raise SystemExit(2)

    targets = overlay_targets(OVERLAY_JSON)
    if not targets:
        print(json.dumps({"ok": False, "error": "overlay json has no Replace entries"}))
        raise SystemExit(2)

    # 跑前不变量：overlay 文件不得存在于生产模块（final_validate.py 依赖它）。
    leaked_before = [rel for rel in targets if (qaq_agent / rel).exists()]
    if leaked_before:
        print(json.dumps({
            "ok": False,
            "error": "overlay files leaked into the production module",
            "files": leaked_before,
            "hint": "删除这些文件后再跑；它们必须只通过 go -overlay 参与编译",
        }, ensure_ascii=False))
        raise SystemExit(2)

    overlay_flag = f"-overlay={OVERLAY_JSON}"
    steps = [
        ("build", ["go", "build", overlay_flag, "./..."]),
        ("vet", ["go", "vet", overlay_flag, "./..."]),
        ("test", ["go", "test", overlay_flag, "-count=1", "-short", "./internal/bench/"]),
    ]
    results = []
    failed = False
    for name, cmd in steps:
        code, out = run(cmd, qaq_agent, log_dir / f"overlay-check-{name}.log")
        results.append({"step": name, "cmd": " ".join(cmd), "exit": code})
        print(f"[overlay-check] {name}: exit={code}")
        if code != 0:
            failed = True
            print(out[-4000:], file=sys.stderr)
            break

    # 跑后不变量：Go 原生 -overlay 机制不落盘，internal/bench 必须保持干净。
    leaked_after = [rel for rel in targets if (qaq_agent / rel).exists()]
    if leaked_after:
        failed = True
        print(json.dumps({
            "ok": False,
            "error": "overlay run leaked files into the production module",
            "files": leaked_after,
        }, ensure_ascii=False))

    summary = {
        "schema_version": "gov-bench-v2-overlay-check-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "overlay": str(OVERLAY_JSON),
        "qaq_agent": str(qaq_agent),
        "overlay_targets": targets,
        "steps": results,
        "ok": not failed,
    }
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / "overlay-check-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    if failed:
        raise SystemExit(1)
    if shutil.which("go") is None:  # pragma: no cover - 防御
        raise SystemExit(2)


if __name__ == "__main__":
    main()
