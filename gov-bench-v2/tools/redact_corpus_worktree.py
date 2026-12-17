#!/usr/bin/env python3
"""Redact internal paths/IP in the gov-bench-v2 corpus work tree (F13 / P2-8).

Only the **working tree** is touched; Git history is never modified.
Re-running is idempotent. The corpus stays a faithful clone of gov-bench-v1
(same HEAD / same commits) — only local machine paths and the internal IP are masked.
"""
from __future__ import annotations

import re
from pathlib import Path

CORPUS = Path(__file__).resolve().parents[1] / "corpus"

# (pattern, replacement) —— 按长度降序替换，避免短模式先吃掉长模式。
SUBS: list[tuple[str, str]] = [
    (r"D:[/\\]vscode[/\\]hwtest[/\\]tools[/\\]jdk-21\.0\.12\.1\+1", "REDACTED_JDK_PATH"),
    (r"D:[/\\]vscode[/\\]hwtest[/\\]tools[/\\]jdk-17\.0\.20\.1\+1", "REDACTED_JDK_PATH"),
    (r"D:[/\\]vscode[/\\]hwtest[/\\]tools[/\\]platform-tools[/\\]adb\.exe", "REDACTED_ADB_PATH"),
    (r"hwtest[/\\]tools", "REDACTED_TOOLS_PATH"),
    (r"D:[/\\]vscode[/\\]hwtest[/\\]tools", "REDACTED_TOOLS_PATH"),
    (r"D:[/\\]vscode[/\\]hwtest", "REDACTED_LOCAL_PATH"),
    (r"10\.208\.133\.192", "10.0.0.10"),
]
# 这些文件本身就是「打码说明」，不能被自己的规则改写。
SKIP = {"INTERNAL-ONLY.md"}


def main() -> None:
    changed = []
    for path in sorted(CORPUS.rglob("*")):
        if not path.is_file() or ".git" in path.parts or path.name in SKIP:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        original = text
        for pattern, replacement in SUBS:
            text = re.sub(pattern, replacement, text)
        if text != original:
            path.write_text(text, encoding="utf-8", newline="")
            changed.append(str(path.relative_to(CORPUS)))
    print(f"redacted files: {len(changed)}")
    for rel in changed:
        print(" ", rel)


if __name__ == "__main__":
    main()
