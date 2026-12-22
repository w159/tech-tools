#!/usr/bin/env python3
"""Local stand-in for the Anthropic Messages API, so Claude Code can run in a container that is not signed in.

Only for capturing the Atlas mods on screen: every answer is canned. A turn whose last user message is plain text
gets one Bash tool call (`ls`, so the session shows a working state); a turn that ends in a tool result gets a short
text answer. Side requests (titles, summaries) get a one-word answer.

usage: fake_api.py <port> [--delay SECONDS]
"""
import json
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DELAY = 1.5


def sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode()


def last_user_has_tool_result(body):
    msgs = body.get("messages") or []
    for m in reversed(msgs):
        if m.get("role") != "user":
            continue
        content = m.get("content")
        if isinstance(content, list):
            return any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content)
        return False
    return False


def is_main_turn(body):
    tools = body.get("tools") or []
    return any(t.get("name") == "Bash" for t in tools if isinstance(t, dict))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("fake_api: " + fmt % args + "\n")

    def _json(self, code, obj):
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.startswith("/v1/models"):
            return self._json(200, {"data": [{"id": "claude-sonnet-5-5", "type": "model", "display_name": "Sonnet"}],
                                    "has_more": False})
        self._json(200, {})

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("content-length", "0")
        self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("content-length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            body = {}
        if "count_tokens" in self.path:
            return self._json(200, {"input_tokens": 1200})
        if not self.path.startswith("/v1/messages"):
            return self._json(200, {})
        model = body.get("model") or "claude-sonnet-5-5"
        if is_main_turn(body) and not last_user_has_tool_result(body):
            blocks = [{"type": "text", "text": "Listing the files."},
                      {"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:20], "name": "Bash",
                       "input": {"command": "ls", "description": "List files"}}]
            stop = "tool_use"
        elif is_main_turn(body):
            blocks = [{"type": "text", "text": "The folder holds a README, a src folder and a tests folder."}]
            stop = "end_turn"
        else:
            blocks = [{"type": "text", "text": "Files"}]
            stop = "end_turn"
        if not body.get("stream"):
            return self._json(200, {"id": "msg_" + uuid.uuid4().hex[:20], "type": "message", "role": "assistant",
                                    "model": model, "content": blocks, "stop_reason": stop, "stop_sequence": None,
                                    "usage": {"input_tokens": 1200, "output_tokens": 40}})
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache")
        self.send_header("connection", "close")
        self.end_headers()
        out = self.wfile
        out.write(sse("message_start", {"type": "message_start", "message": {
            "id": "msg_" + uuid.uuid4().hex[:20], "type": "message", "role": "assistant", "model": model,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 1200, "output_tokens": 1}}}))
        out.flush()
        if is_main_turn(body):
            time.sleep(DELAY)
        for i, b in enumerate(blocks):
            if b["type"] == "text":
                out.write(sse("content_block_start", {"type": "content_block_start", "index": i,
                                                      "content_block": {"type": "text", "text": ""}}))
                out.write(sse("content_block_delta", {"type": "content_block_delta", "index": i,
                                                      "delta": {"type": "text_delta", "text": b["text"]}}))
            else:
                out.write(sse("content_block_start", {"type": "content_block_start", "index": i, "content_block": {
                    "type": "tool_use", "id": b["id"], "name": b["name"], "input": {}}}))
                out.write(sse("content_block_delta", {"type": "content_block_delta", "index": i, "delta": {
                    "type": "input_json_delta", "partial_json": json.dumps(b["input"])}}))
            out.write(sse("content_block_stop", {"type": "content_block_stop", "index": i}))
            out.flush()
        out.write(sse("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
                                        "usage": {"output_tokens": 40}}))
        out.write(sse("message_stop", {"type": "message_stop"}))
        out.flush()
        self.close_connection = True


def main():
    global DELAY
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    if "--delay" in sys.argv:
        DELAY = float(sys.argv[sys.argv.index("--delay") + 1])
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
