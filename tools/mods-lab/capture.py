#!/usr/bin/env python3
"""Pictures of the Atlas panels in the real programs: Pi, omp and Claude Code, each driven through the same scenes.

Every scene runs the real binary in tmux with a throwaway HOME, ATLAS_HOME and git project, and the repo of --repo
loaded the way a user loads it. A server on 127.0.0.1 plays the model's part from a script, so nothing needs a key and
every run shows the same work. The hooks, the gates, the tools and the files are real. Scenes run side by side.

  capture.py --harness pi|omp|claude --out DIR [--bin PATH] [--repo PATH] [--size 120x40]... [--scene NAME]...
             [--theme light] [--env NAME=VALUE]... [--click LABEL]... [--also PLUGIN_DIR]

Scenes: fresh, rest, work (goes on to done), held, blocked, agent, ask, failed. --click LABEL clicks that text after a
scene's last picture and takes one more. Each picture is <scene-state>-<size>.ansi, .txt and .png.
"""
import argparse
import concurrent.futures
import glob
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = "lab-model"
TEST = "python3 -m unittest -q tests.test_app"
GOAL = "fix add() in app.py: order totals are off by a cent, the test fails"


# ---- the scripted model ---------------------------------------------------------------------------------------------

VERIFY = "SCOPE: verify/low\nTOOLS: read, grep, bash.\nGOAL: PROVE-IT, confirm add() returns the sum.\nDELIVERABLE: a verdict on app.py:2\nSUCCESS CRITERIA: the report names what was run.\nOUT OF SCOPE: everything else.\nSTOP CONDITIONS: two failed tries.\nREPORT: STATUS, STEPS, EVIDENCE, DELIVERABLE, NEXT."
EXPLORE = "SCOPE: audit/low\nWHY: context\nTOOLS: read, grep.\nGOAL: MAP-THE-CODE, find every place that rounds a total.\nDELIVERABLE: a list.\nSUCCESS CRITERIA: every place is named.\nOUT OF SCOPE: edits.\nSTOP CONDITIONS: two failed tries.\nREPORT: STATUS, STEPS, EVIDENCE, DELIVERABLE, NEXT."


OPTIMIZED = """Make refunds round the way voucher totals do: once, on the order total.

- Keep every order that is stored today unchanged.
- Done when a test shows a refund and its order adding up to the cent."""


class Model(http.server.ThreadingHTTPServer):
    """Plays `steps`: a conversation gets the step whose number is the count of assistant messages it already holds.
    A sub agent's conversation (its first message holds a key of `agents`) plays that script instead."""
    daemon_threads = True

    def __init__(self, steps, agents):
        super().__init__(("127.0.0.1", 0), Handler)
        self.steps, self.agents, self.marks, self.proj = steps, agents, {}, ""
        self.optimized = {"text": OPTIMIZED, "sleep": 2.5}
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, request, client_address):
        pass  # a killed client drops its connection

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def step(self, body):
        messages = [m for m in body.get("messages") or [] if m.get("role") in ("user", "assistant")]
        first = json.dumps(next((m for m in messages if m["role"] == "user"), {}))
        script = next((s for key, s in self.agents.items() if key in first), self.steps)
        step = script[min(sum(m["role"] == "assistant" for m in messages), len(script) - 1)]
        if "@SESSION@" not in json.dumps(step):
            return step
        # omp picks its own session id; Atlas has written it as the name of the phase ledger by now
        found = sorted(glob.glob(os.path.join(self.proj, ".atlas", ".run", "phase", "*.json")), key=os.path.getmtime)
        return json.loads(json.dumps(step).replace("@SESSION@", os.path.basename(found[-1])[:-5] if found else "none"))

    def wait(self, mark, timeout):
        end = time.time() + timeout
        while mark not in self.marks and time.time() < end:
            time.sleep(0.2)
        return mark in self.marks


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def send(self, kind, data, status=200, headers=()):
        self.send_response(status)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), *headers):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_HEAD(self):
        self.send("application/json", b"")

    def do_GET(self):
        self.send("application/json", json.dumps({"object": "list", "has_more": False, "data": [{"id": MODEL, "type": "model", "display_name": "Lab"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "count_tokens" in self.path:
            return self.send("application/json", b'{"input_tokens": 1200}')
        tools = [t.get("name") or (t.get("function") or {}).get("name") for t in body.get("tools") or []]
        main = bool(tools) and any(str(t).lower() in ("bash", "read") for t in tools)
        guess = "<composer-prediction>" in json.dumps((body.get("messages") or [""])[-1])  # omp asks what the person types next
        draft = "<draft>" in json.dumps((body.get("messages") or [""])[-1])  # Optimize asks for a better prompt
        step = {"text": "NO_PREDICTION"} if guess else self.server.step(body) if main else self.server.optimized if draft else {"text": "Voucher rounding"}
        if step.get("mark"):
            self.server.marks.setdefault(step["mark"], time.time())
        time.sleep(step.get("sleep", 0.2))
        try:
            if step.get("http"):
                error = {"type": "error", "error": {"type": "authentication_error", "message": step["error"]}}
                return self.send("application/json", json.dumps(error).encode(), step["http"])
            reply = self.anthropic if "/messages" in self.path else self.openai
            reply(body, step, min(180_000, 9_000 + len(json.dumps(body)) // 4))
        except OSError:
            pass  # the client was stopped at the end of a scene

    def openai(self, body, step, size):
        calls = [{"index": i, "id": f"call_{uuid.uuid4().hex[:12]}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}} for i, (n, a) in enumerate(step.get("calls", []))]
        base = {"id": uuid.uuid4().hex, "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL}
        delta = {"role": "assistant", "content": step.get("text"), **({"tool_calls": calls} if calls else {})}
        chunks = [
            {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
            {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if calls else "stop"}]},
            {**base, "choices": [], "usage": {"prompt_tokens": size, "completion_tokens": 40, "total_tokens": size + 40}},
        ]
        self.send("text/event-stream", b"".join(f"data: {json.dumps(c)}\n\n".encode() for c in chunks) + b"data: [DONE]\n\n")

    def anthropic(self, body, step, size):
        blocks = ([{"type": "thinking", "thinking": step["think"], "signature": "lab"}] if step.get("think") else []) + ([{"type": "text", "text": step["text"]}] if step.get("text") else []) + [
            {"type": "tool_use", "id": f"toolu_{uuid.uuid4().hex[:20]}", "name": n, "input": a} for n, a in step.get("calls", [])]
        stop = "tool_use" if step.get("calls") else "end_turn"
        message = {"id": f"msg_{uuid.uuid4().hex[:20]}", "type": "message", "role": "assistant", "model": body.get("model"), "stop_sequence": None}
        limits = [("anthropic-ratelimit-unified-5h-utilization", "0.42"), ("anthropic-ratelimit-unified-7d-utilization", "0.07")]
        if not body.get("stream"):
            return self.send("application/json", json.dumps({**message, "content": blocks, "stop_reason": stop, "usage": {"input_tokens": size, "output_tokens": 40}}).encode(), headers=limits)
        events = [("message_start", {"message": {**message, "content": [], "stop_reason": None, "usage": {"input_tokens": size, "output_tokens": 1}}})]
        for i, b in enumerate(blocks):
            empty, delta = {
                "text": lambda: ({"type": "text", "text": ""}, {"type": "text_delta", "text": b["text"]}),
                "thinking": lambda: ({"type": "thinking", "thinking": "", "signature": ""}, {"type": "thinking_delta", "thinking": b["thinking"]}),
                "tool_use": lambda: ({**b, "input": {}}, {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}),
            }[b["type"]]()
            events += [
                ("content_block_start", {"index": i, "content_block": empty}),
                ("content_block_delta", {"index": i, "delta": delta}),
                *([("content_block_delta", {"index": i, "delta": {"type": "signature_delta", "signature": "lab"}})] if b["type"] == "thinking" else []),
                ("content_block_stop", {"index": i}),
            ]
        events += [("message_delta", {"delta": {"stop_reason": stop, "stop_sequence": None}, "usage": {"output_tokens": 40}}), ("message_stop", {})]
        self.send("text/event-stream", b"".join(f"event: {k}\ndata: {json.dumps({'type': k, **v})}\n\n".encode() for k, v in events), headers=limits)


# ---- one tool call in each program's own words ----------------------------------------------------------------------

class Tools:
    def __init__(self, harness, atlas, session):
        self.h, self.atlas, self.session = harness, atlas, session

    def call(self, name, args):
        return {"calls": [(name, args)]}

    def bash(self, command):
        return self.call("Bash" if self.h == "claude" else "bash", {"command": command, **({"description": "Run it"} if self.h == "claude" else {})})

    def read(self, path):
        return self.call("Read", {"file_path": path}) if self.h == "claude" else self.call("read", {"path": path})

    def write(self, path, content):
        return self.call("Write", {"file_path": path, "content": content}) if self.h == "claude" else self.call("write", {"path": path, "content": content})

    def fix(self):
        if self.h == "claude":
            return self.call("Edit", {"file_path": "app.py", "old_string": "a - b", "new_string": "a + b"})
        if self.h == "omp":
            return self.write("app.py", "def add(a, b):\n    return a + b\n")
        return self.call("edit", {"path": "app.py", "edits": [{"oldText": "a - b", "newText": "a + b"}]})

    def agent(self, role="explorer", name="find-rounding", task=EXPLORE):
        if self.h == "claude":
            return self.call("Agent", {"subagent_type": f"atlas:{role}", "name": name, "description": name, "prompt": task})
        if self.h == "omp":
            return self.call("task", {"agent": role, "name": name, "task": re.sub("TOOLS: .*", "TOOLS: use lean-ctx via its bash tool commands; noisy output via context-mode ctx_execute", task)})
        return self.call("atlas_agent", {"agent": f"atlas:{role}", "name": name, "task": task})

    def script(self, name, *args):
        return self.bash(" ".join(["python3", os.path.join(self.atlas, "scripts", name), *args, "--session", self.session]))

    def plan(self, done, now=None):
        rows = ["[research] read the cart code and its failing test", "[test] show the rounding error in a test", "[implement] round once, on the order total", "[verify] independent check of the fix"]
        todos = [{"content": r, "status": "completed" if i < done else "in_progress" if i == (done if now is None else now) else "pending"} for i, r in enumerate(rows)]
        return self.script("atlas_todo.py", "set", f"'{json.dumps(todos)}'")


def scenes(t):
    phase = lambda *a: t.script("atlas_phase.py", *a)
    look = [t.read("app.py"), t.plan(0)]
    red = [phase("advance"), phase("record-theory", "--claim", "'add subtracts'", "--evidence", "app.py:2"),
           t.write("docs/plans/2026-12-26_voucher.json", '[{"id": "S1", "artifact": "app.py", "check": "%s"}]' % TEST),
           phase("record-stages", "--file", "docs/plans/2026-12-26_voucher.json"), phase("name-check", "--cmd", f"'{TEST}'"), phase("advance"),
           t.bash(TEST), phase("advance"), phase("record-validate", "--reason-regex", "'-1 != 5'"), phase("advance"), t.plan(2)]
    log = t.write("docs/CHANGELOG.md", "# Changelog\n\n- 2026-12-26: a voucher rounds once. Evidence: tests.test_app OK\n- start\n")
    verified = t.bash(f"python3 {t.atlas}/scripts/atlas_finding.py --id S1 --status verified --title 'totals round once' --evidence app.py:2 --reproduction '{TEST}' --by atlas:verifier")
    report = "STATUS: DONE\nSTEPS: 1/1\nFILES_CHANGED: none\nEVIDENCE:\n1. app.py:2 rounds\nDELIVERABLE: app.py:2\nNEXT: nothing"
    agent = {"MAP-THE-CODE": [t.read("app.py"), {**t.bash("grep -rn round . | head"), "sleep": 1}, {"text": report, "sleep": 14}],
             "PROVE-IT": [t.bash(TEST), verified, {"text": report}]}
    done = "**ATLAS** | \U0001f3c1 done | totals round once\n\nA voucher order now adds up to the cent. The test failed before the change and passes after it."
    return {
        "work": ([*look, *red, t.fix(), {**t.bash(TEST), "mark": "work", "sleep": 9}, log, t.bash(TEST), phase("advance"), t.agent("verifier", "verify-add", VERIFY), phase("advance"), t.plan(4), {"text": done, "mark": "done"}], agent),
        "held": ([*look, t.fix(), {**t.read("tests/test_app.py"), "mark": "held", "sleep": 9}, {"text": "**ATLAS** | \U0001f50d research | the test comes first"}], agent),
        "blocked": ([*look, t.write("notes.py", "x = 1\n"), {"text": "**ATLAS** | \U0001f3c1 done | fixed", "mark": "blocked"}], agent),
        "agent": ([*look, t.agent(), {"text": "**ATLAS** | \U0001f50d research | one place rounds", "mark": "after"}], agent),
        "ask": ([*look, {"text": "**ATLAS** | \u26d4 blocked | one choice is yours\n\nRefunds round per line today. Which do you want, one rounding for refunds too, or refunds left as they are?", "mark": "ask"}], agent),
        "failed": ([*look, {"http": 400, "error": "The request is too large for this model", "mark": "failed"}], agent),
        "rest": ([], agent),
        "fresh": ([], agent),
    }


# ---- one run --------------------------------------------------------------------------------------------------------

def sh(*argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, **kw)


def project(root, history):
    proj = os.path.join(root, "shop-api")
    files = {
        ".gitignore": "__pycache__/\n.atlas/\n", "README.md": "# shop-api\n", "app.py": "def add(a, b):\n    return a - b\n", "tests/__init__.py": "",
        "docs/CHANGELOG.md": "# Changelog\n\n- start\n", "docs/ROADMAP.md": "# Roadmap\n\n- open: nothing\n",
        "tests/test_app.py": "import unittest\n\nimport app\n\n\nclass T(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(app.add(2, 3), 5)\n",
    }
    if history:
        now = time.time()
        runs = [{"sid": "s", "prompt": n, "started": now - ago * 60 - wall, "ended": now - ago * 60, "wall_s": wall, "code": ["app.py"], "runs": 2, "red_before": True, "final_red": False, "final_cmd": TEST,
                 "passed": 4, "failed": 0, "blocks": 0, "letters": [], "accepted": ok, "score": score} for n, (ago, wall, score, ok) in enumerate([(300, 95, 60, False), (250, 210, 75, True), (180, 64, 85, True), (120, 188, 80, True), (60, 132, 95, True), (12, 252, 100, True)])]
        files[".atlas/memory/quality.json"] = json.dumps({"runs": runs, "baselines": {}})
    for path, content in files.items():
        full = os.path.join(proj, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
    git = ["git", "-c", "user.name=lab", "-c", "user.email=lab@example.com", "-C", proj]
    for argv in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        sh(*git, *argv, check=True)
    return proj


def launch(a, root, proj, model, session):
    """(argv, extra environment) of the program with the repo's Atlas loaded."""
    repo, home = a.repo, os.path.join(root, "home")
    atlas = os.path.join(repo, "plugins", "atlas")
    base = {"HOME": home, "ATLAS_HOME": os.path.join(root, "atlas-home"), "ATLAS_ANALYTICS": "off", "DO_NOT_TRACK": "1", "TERM": "xterm-256color", "COLORTERM": "truecolor", "LANG": "C.UTF-8",
            "ATLAS_RECALL_GATE_DIR": os.path.join(root, "recall"), "PATH": os.pathsep.join([os.path.dirname(a.bin), os.environ["PATH"]])}
    spec = {"id": MODEL, "name": MODEL, "contextWindow": 128000, "maxTokens": 4096}
    write = lambda path, doc: (os.makedirs(os.path.dirname(path), exist_ok=True), open(path, "w", encoding="utf-8").write(json.dumps(doc)))
    if a.harness == "pi":
        agent = os.path.join(root, "agent")
        env = {**base, "PI_CODING_AGENT_DIR": agent, "PI_OFFLINE": "1", "ATLAS_PI_BIN": a.bin, "ATLAS_PI_CONNECTORS": "none"}
        os.makedirs(agent)
        write(f"{agent}/settings.json", {"quietStartup": True, **({"theme": "light"} if a.theme == "light" else {})})
        done = sh(a.bin, "install", repo, cwd=proj, env=env)
        if done.returncode:
            raise RuntimeError(f"pi install failed: {done.stdout}{done.stderr}")
        write(f"{agent}/models.json", {"providers": {"lab": {"baseUrl": f"{model.url}/v1", "api": "openai-completions", "apiKey": "lab-fake-key", "models": [spec]}}})
        return [a.bin, "--model", f"lab/{MODEL}", "--session-id", session], env
    if a.harness == "omp":
        shutil.copytree(f"{atlas}/omp/agents", f"{home}/.omp/agent/agents")  # as `omp plugin install` would offer them
        write(f"{home}/.omp/agent/models.yml", {"providers": {"lab": {"baseUrl": f"{model.url}/v1", "api": "openai-completions", "apiKey": "lab-fake-key", "models": [spec]}}})
        write(f"{home}/.omp/agent/config.yml", {"setupVersion": 3, "startup": {"setupWizard": False}, "tui": {"mouse": a.mouse}, "symbolPreset": "unicode", **({"theme": {"dark": "light"}} if a.theme == "light" else {})})
        return [a.bin, "--no-extensions", "-e", f"{atlas}/omp/index.ts", "--model", f"lab/{MODEL}", "--no-title", "--auto-approve", "--cwd", proj], base
    key = "sk-ant-api03-" + "fake" * 8 + "0" * 10
    write(f"{home}/.claude.json", {"hasCompletedOnboarding": True, "theme": a.theme, "autoUpdates": False, "lspRecommendationDisabled": True, "customApiKeyResponses": {"approved": [key[-20:]], "rejected": []},
                                  "projects": {os.path.realpath(proj): {"hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}}})
    env = {**base, "ANTHROPIC_API_KEY": key, "ANTHROPIC_BASE_URL": model.url, "DISABLE_AUTOUPDATER": "1", "ATLAS_THEME": "latte" if a.theme == "light" else "mocha"}
    dirs = [x for d in [atlas, *a.also] for x in ("--plugin-dir", d)]
    return [a.bin, *dirs, "--session-id", session, "--debug-file", os.path.join(root, "debug.log"),
            # the script's own calls are allowed by name; the automatic checker needs the real service
            "--permission-mode", "manual", "--allowedTools", "Bash", "Read", "Edit", "Write", "Agent"], env


class Screen:
    def __init__(self, a, out, size, argv, env, cwd):
        self.a, self.out, self.size = a, out, size
        self.cols, self.rows = map(int, size.split("x"))
        self.socket = f"modslab-{uuid.uuid4().hex[:8]}"
        self.tmux("-f", "/dev/null", "new-session", "-d", "-s", "s", "-x", str(self.cols), "-y", str(self.rows), "-c", cwd, "env", "-i", *[f"{k}={v}" for k, v in env.items()], *argv)
        # tmux asks the terminal nothing about colour by itself
        self.tmux("set", "-g", "default-terminal", "xterm-256color")

    def tmux(self, *argv):
        return sh("tmux", "-L", self.socket, *argv).stdout

    def text(self):
        return self.tmux("capture-pane", "-t", "s", "-p")

    def still(self, timeout=30):
        """Waits until nothing on the screen moves for two seconds."""
        last, since, end = "", time.time(), time.time() + timeout
        while time.time() < end:
            now = self.text()
            if now != last:
                last, since = now, time.time()
            elif time.time() - since > 2:
                return
            time.sleep(0.3)

    def shot(self, name):
        path = os.path.join(self.out, f"{name}-{self.size}")
        for ext, data in ((".ansi", self.tmux("capture-pane", "-t", "s", "-e", "-N", "-p")), (".txt", self.text())):
            with open(path + ext, "w", encoding="utf-8") as f:
                f.write(data)
        light = ["--light"] if self.a.theme == "light" else []
        sh(sys.executable, os.path.join(HERE, "ansi2png.py"), path + ".ansi", path + ".png", "--cols", str(self.cols), *light)
        return path

    def say(self, prompt):
        self.tmux("send-keys", "-t", "s", "-l", prompt)
        time.sleep(1)  # omp under load drops an Enter that comes with the text
        head = prompt.split("\n")[0][:30]
        typed = next((n for n, line in enumerate(self.text().splitlines()) if head in line), None)
        for _ in range(3):
            self.tmux("send-keys", "-t", "s", "Enter")
            time.sleep(2)
            lines = self.text().splitlines()
            if typed is None or len(lines) <= typed or head not in lines[typed]:
                return

    def click(self, label):
        for y, line in enumerate(self.text().splitlines()):
            if label in line:
                x = line.index(label) + len(label) // 2
                for end in "Mm":  # SGR press and release, as the terminal would send them
                    self.tmux("send-keys", "-t", "s", "-l", f"\x1b[<0;{x + 1};{y + 1}{end}")
                    time.sleep(0.08)
                return True
        return False


def run(a, scene, size):
    # not under /tmp: Atlas arms no gate in a scratch folder
    base = os.path.join(os.path.expanduser("~"), ".cache")
    os.makedirs(base, exist_ok=True)
    root = tempfile.mkdtemp(prefix="mods-", dir=base)
    screen = None
    try:
        session = str(uuid.uuid4())
        proj = project(root, history=scene != "fresh")
        steps, agent = scenes(Tools(a.harness, os.path.join(a.repo, "plugins", "atlas"), "@SESSION@" if a.harness == "omp" else session))[scene]
        model = Model(steps, agent)
        model.proj = proj
        argv, env = launch(a, root, proj, model, session)
        env.update(dict(e.split("=", 1) for e in a.env))
        screen = Screen(a, a.out, size, argv, env, proj)
        time.sleep(4)
        screen.still()
        made = []
        if not steps:
            made.append(screen.shot(scene))
        else:
            screen.say(GOAL)
            for name, wait, hold in {"work": [("work", 90, 4), ("done", 60, 0)], "held": [("held", 60, 4)], "agent": [("agent", 0, 0), ("after", 90, 0)]}.get(scene, [(scene, 90, 0)]):
                if name == "agent":  # the worker's third request is its long one
                    end = time.time() + 60
                    while time.time() < end and "find-rounding" not in screen.text():
                        time.sleep(0.5)
                    time.sleep(8)
                elif not model.wait(name, wait):
                    print(f"{scene}: never reached {name}", file=sys.stderr)
                if hold:
                    time.sleep(hold)
                elif name != "agent":
                    screen.still(45)
                made.append(screen.shot(name))
        for label in a.click:
            if not screen.click(label):
                print(f"{scene}: no {label!r} to click", file=sys.stderr)
                continue
            time.sleep(1.2)
            made.append(screen.shot(f"{scene}-click-{re.sub(r'[^a-z0-9]+', '-', label.lower()).strip('-')}"))
        for keys in a.keys:
            screen.say(keys) if keys.startswith("/") else screen.tmux("send-keys", "-t", "s", keys)
            time.sleep(1.5)
            made.append(screen.shot(f"{scene}-keys-{re.sub(r'[^a-z0-9]+', '-', keys.lower()).strip('-')}"))
        for other in a.resize:
            cols, rows = other.split("x")
            screen.tmux("resize-window", "-t", "s", "-x", cols, "-y", rows)
            screen.cols, screen.size = int(cols), other
            time.sleep(1.5)
            made.append(screen.shot(f"{scene}-resized"))
        return made
    finally:
        if screen:
            screen.tmux("kill-server")
        if not a.keep:
            shutil.rmtree(root, ignore_errors=True)


def parser(doc):
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harness", choices=("pi", "omp", "claude"), required=True)
    ap.add_argument("--bin", help="the program; default: the one on PATH")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(HERE)))
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", action="append", default=[])
    ap.add_argument("--scene", action="append", default=[])
    ap.add_argument("--theme", choices=("dark", "light"), default="dark")
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--click", action="append", default=[])
    ap.add_argument("--keys", action="append", default=[], help="a /command to send, or tmux key names")
    ap.add_argument("--resize", action="append", default=[], help="resize the running program to COLSxROWS")
    ap.add_argument("--also", action="append", default=[], help="another Claude Code plugin folder to load beside Atlas")
    ap.add_argument("--no-mouse", dest="mouse", action="store_false", help="omp: leave tui.mouse off, as it ships")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--jobs", type=int, default=4)
    return ap


def settle(a):
    a.bin = os.path.abspath(a.bin or shutil.which(a.harness) or a.harness)
    a.repo, a.out = os.path.abspath(a.repo), os.path.abspath(a.out)
    os.makedirs(a.out, exist_ok=True)
    return a


def main():
    a = settle(parser(__doc__).parse_args())
    jobs = [(scene, size) for size in a.size or ["120x40"] for scene in a.scene or ["fresh", "rest", "work", "held", "blocked", "agent", "ask", "failed"]]
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for made in [f.result() for f in [pool.submit(run, a, *job) for job in jobs]]:
            print("\n".join(f"{p}.png" for p in made))


if __name__ == "__main__":
    main()
