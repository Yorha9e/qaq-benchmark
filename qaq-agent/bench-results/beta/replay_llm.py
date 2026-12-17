#!/usr/bin/env python3
"""Deterministic OpenAI-compatible test double for shadow behavior proof.

It is not a quality benchmark model. It returns a fixed answer containing the
first evidence SourceRef and a fixed parseable judge verdict, so two identical
pipeline runs can be compared byte-for-byte after excluding run metadata.
"""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        size = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(size) or b"{}")
        messages = req.get("messages") or []
        system = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "system")
        user = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
        if "严格的问答评测裁判" in system:
            content = json.dumps({
                "facts": [], "correct": 1, "double_sided": False,
                "abstained": False, "confidence": 1.0, "summary": "deterministic replay",
            }, ensure_ascii=False, separators=(",", ":"))
        else:
            refs = re.findall(r"(?m)^\s*\d+\.\s*([^|]+?)\s*\|\s*(?:active|pending|historical|deprecated)\s*\|", user)
            answer = "Deterministic shadow replay answer."
            if refs:
                answer += " [" + refs[0].strip() + "]"
            content = answer
        body = json.dumps({
            "id": "chatcmpl-shadow-replay", "object": "chat.completion", "created": 0,
            "model": req.get("model", "shadow-replay"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 51143), Handler).serve_forever()
