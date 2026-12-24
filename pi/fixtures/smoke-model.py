#!/usr/bin/env python3
"""A scripted OpenAI-completions server for scripts/pi_tui_smoke.sh: fixed replies, no model, no cost.

    smoke-model.py <port file> <request log>

The last `smoke-<name>` a user message carries picks the script; the number of tool results after it picks the step.
A request without tools (compaction's summary) gets plain text.
"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HEADER = "**ATLAS** | \U0001f9ea test | smoke\n\n"

SCRIPTS = {
    "tool": [("bash", {"command": "sleep 5"}), "tool turn over"],
    "deny": [("bash", {"command": "git push --force origin HEAD"}), "deny turn over"],
    "big": [("smoke_big", {}), "big turn over"],
    # The empty docs/CHANGELOG.md makes the Stop gate refuse the first reply; the continued run fills it.
    "stop": ["first reply", ("bash", {"command": "echo smoke > docs/CHANGELOG.md"}), "stop turn over"],
}


def text_of(message):
    content = message.get("content") or ""
    return content if isinstance(content, str) else " ".join(p.get("text", "") for p in content if isinstance(p, dict))


def reply(body):
    if not body.get("tools"):
        return "## Goal\nsmoke summary"
    messages = body["messages"]
    start, name = next(
        ((i, m.group(1)) for i in range(len(messages) - 1, -1, -1) if messages[i]["role"] == "user"
         for m in [re.search(r"\bsmoke-(tool|deny|big|stop)\b", text_of(messages[i]))] if m),
        (0, None),
    )
    if not name:
        return HEADER + "ok"
    after = messages[start + 1:]
    steps = SCRIPTS[name]
    # A text step ends a reply; when the gate sends it back, the next one follows.
    step = sum(1 for m in after if m["role"] == "assistant")
    step = steps[min(step, len(steps) - 1)]
    return step if isinstance(step, tuple) else HEADER + step


class Handler(BaseHTTPRequestHandler):
    log = ""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        with open(self.log, "a") as f:
            f.write(json.dumps(body) + "\n")
        out = reply(body)
        if isinstance(out, tuple):
            call = {"index": 0, "id": f"call_{len(body['messages'])}", "type": "function",
                    "function": {"name": out[0], "arguments": json.dumps(out[1])}}
            delta, finish = {"role": "assistant", "tool_calls": [call]}, "tool_calls"
        else:
            delta, finish = {"role": "assistant", "content": out}, "stop"
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for choice in ({"index": 0, "delta": delta, "finish_reason": None}, {"index": 0, "delta": {}, "finish_reason": finish}):
            chunk = {"id": "smoke", "object": "chat.completion.chunk", "model": "smoke-model", "choices": [choice]}
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, format, *args):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
Handler.log = sys.argv[2]
with open(sys.argv[1], "w") as f:
    f.write(str(server.server_address[1]))
server.serve_forever()
