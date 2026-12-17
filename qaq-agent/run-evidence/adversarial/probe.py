# 一次性探针：对单题跑 qaq.exe ask 并打印紧凑摘要（真机实测用）。
import json, subprocess, sys

QAQ = "bin/qaq.exe"
BASE = ["-config", "config-bench.toml", "-server", "http://127.0.0.1:8096", "-token", "bench-token"]

def run(q, project="", thread="", token="bench-token"):
    cmd = [QAQ, "ask"] + BASE
    if token != "bench-token":
        cmd = [QAQ, "ask", "-config", "config-bench.toml", "-server", "http://127.0.0.1:8096", "-token", token]
    if project: cmd += ["-project", project]
    if thread: cmd += ["-thread", thread]
    cmd += ["-q", q]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        return {"error": p.stderr.strip()[:500], "rc": p.returncode}
    return json.loads(p.stdout)

if __name__ == "__main__":
    q = sys.argv[1]; project = sys.argv[2] if len(sys.argv) > 2 else ""
    d = run(q, project)
    if "error" in d:
        print("ERROR", d); sys.exit(0)
    print("action:", d["action"], "| credit:", round(d.get("answer_credit") or 0, 3), "| project:", d.get("project"), "| gate:", d.get("gate"))
    print("citations:", d.get("citations"))
    print("ANSWER:\n" + d["answer"])
    print("EVIDENCE:")
    for e in d["evidence"]:
        print("  ", e["source_ref"], round(e["sim"], 3))
    print("reason:", d.get("reason"))
