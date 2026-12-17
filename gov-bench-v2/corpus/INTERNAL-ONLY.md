# INTERNAL-ONLY · gov-bench-v2 corpus

**本目录是内部评测语料，不得随报告、题集或数据集外发。**

- 内容：脱敏后的 Golang IM 仓库克隆（Git 历史完整保留，HEAD `4e83a90`，62 commits），
  仅用于 `qaq-gov collect` 产出 machine manifest 的 Git 时间线（anchor_commit / freshness）。
- **检索语料不是本目录**：检索只吃 `gov-bench-v2/seed/`（15 篇文档 only，见 `seed/corpus.toml`）。
- 处置记录（本文件按设计**不写出原始路径/IP 字面量**，避免它自己成为泄漏点）：
  - 内网 IP → `10.0.0.10`；
  - 本机 JDK 路径 → `REDACTED_JDK_PATH`；
  - 本机 adb 路径 → `REDACTED_ADB_PATH`；
  - 本机工具目录 → `REDACTED_TOOLS_PATH` / `REDACTED_LOCAL_PATH`；
  - 4 份证书（`server.crt` 等）保持删除状态，不恢复。
- 打码只改**工作树**，不改 Git 历史：`git rev-parse HEAD` 仍是 `4e83a9003d2af9f33e1826897527f657a2cb6dcb`，
  `git rev-list --count HEAD` 仍是 62，manifest 的 anchor/freshness 不受影响
  （已用「打码前后 collect 结果逐字段比对」验证：除 `repo` 字段外零差异）。
- 打码脚本：`tools/redact_corpus_worktree.py`（幂等，可重复执行）；
  复核断言：`tools/final_validate.py` 的 `corpus_redacted:*` 检查覆盖全部 4 个被改动文件。
- **禁止在本目录执行会覆盖打码的 git 操作**：
  - `git reset --hard` / `git checkout -- .` / `git checkout <path>` / `git restore .`
    → 会把工作树恢复成未打码的原始内容（内网 IP / 本机 JDK 路径会回来）。
  - `git clean -fd` → 会删掉未跟踪的 `INTERNAL-ONLY.md` 标记文件。
  - 若必须恢复工作树：先确认打码需求，再重新执行 `tools/redact_corpus_worktree.py`，
    并用 `tools/final_validate.py` 的 `corpus_redacted:*` 断言复核。
- 上游同源语料在 `gov-bench-v1/corpus`（只读，未打码，未修改）；两边 HEAD 一致。

> 报告口径：`gov-bench-v2/report.md` §2 必须显式声明 corpus 不外发。
