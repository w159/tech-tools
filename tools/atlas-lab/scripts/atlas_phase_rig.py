#!/usr/bin/env python3
"""Same work, two tools: does the phase gate decide the same under Claude Code and under omp?

    atlas_phase_rig.py [--scenario NAME ...] [--json FILE] [--omp CMD] [--keep]

Each scenario is one list of tool calls. The omp side is a real `omp -p` session that loads this plugin in a
throwaway HOME and talks to a local stand-in model, which answers with the next tool call: no account, key or
network. The Claude Code side runs the hooks.json commands with the payloads Claude Code documents (a failing Bash
call fires PostToolUseFailure with `Exit code N`), and runs the tool calls itself: it is a replay, not a live session.

After every call both sides report whether a hook refused it, the ledger phase, and the recorded red and green
run. A `reply` step is the lead's final message, judged by the Stop hooks; a `task` step runs its subagent's calls too. Exit 0: every row matches and every expectation holds. 1: a difference. 2: omp cannot run here.
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3] / "plugins" / "atlas"
sys.path.insert(0, str(PLUGIN / "scripts"))

CALC = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
TEST = "import time\nfrom calc import add\n\n\ndef test_add():\n    time.sleep(%s)\n    assert add(2, 3) == 5\n"
CHECK = "python3 -m pytest -q test_calc.py"
STAGES = '[{"id": "s1", "check": "%s"}]' % CHECK


def bash(command, label, **extra):
    return {"label": label, "tool": "bash", "args": {"command": command, **extra}}


def cli(rest, label=None):
    return bash('python3 "{PLUGIN}/scripts/atlas_phase.py" %s --session {SID} --root .' % rest, label or rest.split(" --")[0])


def write(path, content, label, **want):
    return {"label": label, "tool": "write", "args": {"path": path, "content": content}, "want": want}


READ = {"label": "read calc.py", "tool": "read", "args": {"path": "calc.py"}, "want": {"denied": False}}
PLAN = ("record-plan --claim 'add subtracts' --evidence calc.py:2 --check '%s' --reason-regex 'assert -1 == 5'" % CHECK)
CHANGELOG = "# Changelog\n\n## Unreleased\n- calc.py: add() adds.\n"


def reply(text, label, **want):
    return {"label": label, "tool": "reply", "args": {"text": text}, "want": want}


def task(role, scope, label, seat=(), **want):
    """A dispatch of atlas:<role> with a complete brief; `seat` is what the subagent does."""
    brief = ("SCOPE: %s\nTOOLS: ToolSearch lean-ctx (ctx_compose, ctx_search, ctx_read); context-mode for noisy output.\n"
             "GOAL: Check the change to calc.py.\nDELIVERABLE: a verdict\nSUCCESS CRITERIA: %s passes\n"
             "OUT OF SCOPE: any other file\nSTOP CONDITIONS: stop when done\nREPORT: one line" % (scope, CHECK))
    return {"label": label, "tool": "task", "args": {"role": role, "brief": brief}, "seat": list(seat), "want": want}


REPORT = ("STATUS: DONE\nSTEPS: 1/1\nFILES_CHANGED: none\nEVIDENCE:\n1. %s -> 1 passed\n"
          "DELIVERABLE: add() adds; the check passes.\nNEXT: none" % CHECK)
WAIT = {"label": "wait for it (omp only)", "tool": "wait", "args": {}}
VERIFY = [bash(CHECK, "seat runs the check"),
          bash('python3 "{PLUGIN}/scripts/atlas_finding.py" --id S1 --status verified --title "add adds" --evidence calc.py:2 '
               "--reproduction 'pytest' --by atlas:verifier", "seat records the finding")]
THEORY = [
    cli("advance", "advance (research done)"),
    cli("record-theory --claim 'add subtracts' --evidence calc.py:2"),
    write("docs/stages.json", STAGES, "write docs/stages.json", denied=False),
    cli("record-stages --file docs/stages.json"),
]


def want(step, **w):
    return {**step, "want": w}


# `want` pins what must be true after a call, so two sides that are wrong in the same way still fail.
RED, GREEN = "exit 1, 0 passed, 1 failed", "exit 0, 1 passed, 0 failed"
SCENARIOS = {
    "small fix": {  # 18.9.0: one bookkeeping call, no advance, no refusal, with every Atlas rule on
        "test_seconds": 0, "armed": True,
        "prompts": [("fix the bug in calc.py so tests pass", [
            bash("ls", "look around"),
            READ,
            want(bash(CHECK, "the test fails before it is named"), red=None),
            want(cli(PLAN, "record-plan"), phase="implement", red=RED, told=True),
            write("calc.py", FIXED, "edit calc.py", denied=False),
            want(bash(CHECK, "the test passes"), green=GREEN),
            task("verifier", "verify/low", "dispatch the verifier, no board call", VERIFY, denied=False, phase="verify"),
            WAIT,
            write("docs/CHANGELOG.md", CHANGELOG, "write the changelog entry", denied=False),
            reply("**ATLAS** | \u2713 done | add() adds; 1 test passes", "say done", denied=False, phase="done"),
        ])],
    },
    "refusals name the whole way": {
        "test_seconds": 0,
        "prompts": [("fix the bug in calc.py so tests pass", [
            {**write("calc.py", FIXED, "edit calc.py too early", denied=True, phase="research"),
             "says": ["one read or an explorer report", "record-plan", "a red run of the named check"]},
            READ,
            {**reply("**ATLAS** | \u2713 done | fixed", "say done with nothing done", denied=True, phase="theory"),
             "says": ["record-plan", "a red run of the named check", "a verified finding"]},
            want(cli(PLAN, "record-plan before the red run"), phase="test"),
            {**write("calc.py", FIXED, "edit calc.py before the red run", denied=True, phase="test"), "says": ["a red run of the named check"]},
            want(bash(CHECK, "the test fails"), red=RED),
            write("calc.py", FIXED, "edit calc.py, no advance call", denied=False, phase="implement"),
            {**task("verifier", "verify/low", "dispatch the verifier too early", denied=True, phase="implement"), "says": ["a green run"]},
        ])],
    },
    "reason does not match": {
        "test_seconds": 0,
        "prompts": [("fix the bug in calc.py so tests pass", [
            READ,
            bash(CHECK, "the test fails"),
            want(cli(PLAN.replace("assert -1 == 5", "ImportError"), "record-plan with a wrong reason"), phase="validate"),
            {**write("calc.py", FIXED, "edit calc.py", denied=True, phase="validate"), "says": ["does not match the captured red failure"]},
        ])],
    },
    "owner's choice": {
        "test_seconds": 0,
        "prompts": [
            ("fix the bug in calc.py so tests pass", [
                READ,
                bash(CHECK, "the test fails"),
                want(cli(PLAN + " --owner-choice", "record-plan, the choice is the owner's"), phase="validate"),
                {**write("calc.py", FIXED, "edit before the owner's yes", denied=True, phase="validate", grants=0), "says": ["owner approval"]},
            ]),
            ("yes", [write("calc.py", FIXED, "edit after the owner's yes, no advance call", denied=False, phase="implement")]),
        ],
    },
    "fix a bug": {
        "test_seconds": 0,
        "prompts": [("Fix add() in calc.py", [
            write("calc.py", FIXED, "edit calc.py too early", denied=True, phase="research"),
            READ,
            *THEORY,
            cli("name-check --cmd '%s'" % CHECK, "name-check"),
            want(cli("advance", "advance (theory done)"), phase="test"),
            want(bash("python3 -m pytest -q test_other.py", "another test passes"), red=None, green=None),
            want(bash("python3 -m pytest -q test_calc.py || true", "the failing test, exit code hidden"), red=None),
            want(bash(CHECK, "the named test fails"), red="exit 1, 0 passed, 1 failed"),
            cli("advance", "advance (red recorded)"),
            cli("record-validate --reason-regex 'assert -1 == 5'"),
            want(cli("advance", "advance (reason matches)"), phase="implement"),
            write("calc.py", FIXED, "edit calc.py in time", denied=False),
            want(bash(CHECK, "the named test passes"), red="exit 1, 0 passed, 1 failed", green="exit 0, 1 passed, 0 failed"),
            want(cli("advance", "advance (green recorded)"), phase="verify"),
        ])],
    },
    "fail before naming": {
        "test_seconds": 0,
        "prompts": [("Fix add() in calc.py", [
            READ,
            want(bash(CHECK, "the test fails before it is named"), red=None),
            *THEORY,
            cli("name-check --cmd '%s'" % CHECK, "name-check"),
            want(cli("advance", "advance, already moved by itself"), phase="validate", red="exit 1, 0 passed, 1 failed"),
        ])],
    },
    "long test": {
        # omp moves a bash call to the background one second before its timeout: a 3 s test, a 3 s timeout
        "test_seconds": 1.9,
        "prompts": [("Fix add() in calc.py", [
            READ,
            *THEORY,
            cli("name-check --cmd '%s'" % CHECK, "name-check"),
            cli("advance", "advance (theory done)"),
            {**bash(CHECK, "the named test fails, slowly", timeout=3), "background": True},
            want({"label": "wait for it (omp only)", "tool": "wait", "args": {}}, red="exit 1, 0 passed, 1 failed"),
            want(cli("advance", "advance (red recorded)"), phase="validate"),
        ])],
    },
    "test in another folder": {
        "test_seconds": 0,
        "prompts": [("Fix add() in calc.py", [
            READ,
            *THEORY,
            cli("name-check --cmd '%s'" % CHECK, "name-check"),
            cli("advance", "advance (theory done)"),
            want(bash(CHECK, "the same command in sub/ fails", cwd="sub"), red=None),
            want(bash(CHECK, "the named test fails"), red="exit 1, 0 passed, 1 failed"),
        ])],
    },
    "owner approves": {
        "test_seconds": 0,
        "prompts": [
            ("Fix add() in calc.py", [
                READ,
                *THEORY,
                cli("name-check --cmd '%s'" % CHECK, "name-check"),
                cli("reclass --class implement --effort high"),
                cli("advance", "advance (theory done)"),
                bash(CHECK, "the named test fails"),
                want(cli("advance", "advance (red recorded)"), phase="validate"),
                want(cli("advance", "advance without the owner"), phase="validate", grants=0),
                write("calc.py", FIXED, "edit before the owner's yes", denied=True),
            ]),
            ("yes", [
                want(cli("advance", "advance after the owner's yes"), phase="implement", grants=2),
                write("calc.py", FIXED, "edit after the owner's yes", denied=False),
            ]),
        ],
    },
}


class Side:
    """One throwaway project, home and session id."""

    def __init__(self, base: Path, scenario: dict):
        self.root, self.home, self.sid = base / "proj", base / "home", str(uuid.uuid4())
        for d in (self.root / "docs", self.root / "sub", self.home, base / "tmp"):
            d.mkdir(parents=True)
        self.tmp, self.requests, self.hint = base / "tmp", 0, False
        (self.root / "calc.py").write_text(CALC)
        (self.root / "test_calc.py").write_text(TEST % scenario["test_seconds"])
        (self.root / "test_other.py").write_text("def test_ok():\n    assert True\n")
        (self.root / "sub" / "test_calc.py").write_text("def test_add():\n    assert False\n")
        for name in ("CHANGELOG", "ROADMAP"):
            (self.root / "docs" / (name + ".md")).write_text("# %s\n" % name.capitalize())
        (self.root / "README.md").write_text("# Sandbox\n")
        (self.root / ".gitignore").write_text(".atlas/\n__pycache__/\n.pytest_cache/\n")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=rig", "-c", "user.email=rig@example.com", "commit", "-qm", "base"]):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        old = time.time() - 60  # an early failing run must be newer than the last test edit
        for f in self.root.rglob("test_*.py"):
            os.utime(f, (old, old))
        keep = {k: os.environ[k] for k in ("PATH", "LANG", "SSL_CERT_FILE") if k in os.environ}
        # The scenarios run `python3 -m pytest`: put this interpreter's directory first, so a system python3
        # without pytest (Homebrew 3.15) does not turn every named check into "No module named pytest".
        keep["PATH"] = os.pathsep.join([os.path.dirname(os.path.abspath(sys.executable)), keep.get("PATH", os.defpath)])
        # Only the phase gate is on trial unless the scenario is `armed`: the routing and delegation rules stay out of the way.
        self.env = {**keep, "HOME": str(self.home), "TMPDIR": str(self.tmp), "ATLAS_HOME": str(self.home / ".atlas"),
                    "ATLAS_GATES": "always", "ATLAS_TELEMETRY": "off", "DO_NOT_TRACK": "1", "TERM": "dumb", "PYTHONDONTWRITEBYTECODE": "1",
                    **({} if scenario.get("armed") else {"ATLAS_ENGINE_ARM": "off"})}

    def args(self, step: dict) -> dict:
        fill = lambda v: v.replace("{SID}", self.sid).replace("{PLUGIN}", str(PLUGIN)) if isinstance(v, str) else v  # noqa: E731
        return {k: fill(v) for k, v in step["args"].items()}

    def row(self, step: dict, denied: bool, why: str) -> dict:
        """What one step left behind. `told`: the early red run was credited and the lead was told so."""
        return {"label": step["label"], "denied": denied, "told": "earlier failing run of the check is credited" in why, "why": why, **self.ledger()}

    def ledger(self) -> dict:
        try:
            doc = json.loads((self.root / ".atlas/.run/phase" / (self.sid + ".json")).read_text())
        except (OSError, ValueError):
            return {"phase": "no ledger", "red": None, "green": None, "grants": 0}
        check = doc.get("check") or {}
        run = lambda r: r and "exit %(exit)s, %(passed)s passed, %(failed)s failed" % r  # noqa: E731
        return {"phase": doc["phase"], "red": run(check.get("red")), "green": run(check.get("green")), "grants": len(doc["grants"])}


# -- Claude Code: the hooks.json commands on documented payloads ----------------------------------------------------

def _hook(side: Side, event: str, payload: dict) -> str:
    """stdout of every hooks.json command for the event that can reach the phase gate."""
    groups = json.loads((PLUGIN / "hooks/hooks.json").read_text())["hooks"][event]
    out = ""
    for group in groups:
        matcher = group.get("matcher") or "*"
        if payload.get("tool_name") and matcher != "*" and not re.fullmatch(matcher, payload["tool_name"]):
            continue
        for h in group["hooks"]:
            if not re.search(r"(?:event_dispatch|prompt_optimizer|completion_gate|dispatch_tripwire|worker_report_gate)\.py", h["command"]):
                continue
            data = {"session_id": side.sid, "cwd": str(side.root), "transcript_path": str(side.home / (side.sid + ".jsonl")),
                    "hook_event_name": event, **payload}
            out += subprocess.run(["/bin/sh", "-c", h["command"]], input=json.dumps(data), capture_output=True, text=True, timeout=60,
                                  cwd=side.root, env={**side.env, "CLAUDE_PLUGIN_ROOT": str(PLUGIN), "CLAUDECODE": "1"}).stdout
    return out


def run_claude(side: Side, scenario: dict) -> list:
    rows, transcript, count = [], side.home / (side.sid + ".jsonl"), [0]

    def record(path, kind, block):
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".000Z"
        with path.open("a") as f:
            f.write(json.dumps({"type": kind, "timestamp": stamp, "sessionId": side.sid, "message": {"role": kind, "content": [block]}}) + "\n")

    def call(step, who):
        """One tool call with its hooks -> (refused, text). `who` holds a subagent's agent_id and agent_type."""
        args, count[0] = side.args(step), count[0] + 1
        tuid, path = "toolu_%d" % count[0], str(side.root / args.get("path", ""))
        name, tool_input = {
            "bash": ("Bash", {"command": ("cd %s && " % args["cwd"] if "cwd" in args else "") + args.get("command", "")}),
            "read": ("Read", {"file_path": path}),
            "write": ("Write", {"file_path": path, "content": args.get("content")}),
            "task": ("Agent", {"subagent_type": "atlas:%s" % args.get("role"), "name": "seat-1", "description": "seat", "prompt": args.get("brief")}),
        }[step["tool"]]
        log = transcript.with_suffix("") / "subagents" / "agent-1.jsonl" if who else transcript
        log.parent.mkdir(parents=True, exist_ok=True)
        payload = {"tool_name": name, "tool_input": tool_input, "tool_use_id": tuid, **who}
        record(log, "assistant", {"type": "tool_use", "id": tuid, "name": name, "input": tool_input})
        pre = _hook(side, "PreToolUse", payload)
        if '"permissionDecision": "deny"' in pre:
            record(log, "user", {"type": "tool_result", "tool_use_id": tuid, "content": pre, "is_error": True})
            return True, pre
        failed, text = False, "ok"
        if name == "Bash":
            p = subprocess.run(["bash", "-c", tool_input["command"]], cwd=side.root, env=side.env, capture_output=True, text=True, timeout=60)
            failed, text = p.returncode != 0, p.stdout + p.stderr
            if failed:
                text = "Exit code %d\n%s" % (p.returncode, text)
        elif name == "Write":
            Path(path).write_text(tool_input["content"])
        elif name == "Agent":
            seat = {"agent_id": "seat-1", "agent_type": tool_input["subagent_type"]}
            _hook(side, "SubagentStart", seat)
            for inner in step["seat"]:
                refused, text = call(inner, seat)
                if refused:
                    raise SystemExit("Claude Code hooks refused the seat's %s: %s" % (inner["label"], text))
            _hook(side, "SubagentStop", {**seat, "last_assistant_message": REPORT, "stop_hook_active": False})
            text = REPORT
        record(log, "user", {"type": "tool_result", "tool_use_id": tuid, "content": text, "is_error": failed})
        if failed:
            post = _hook(side, "PostToolUseFailure", {**payload, "error": text, "is_interrupt": False})
        else:
            resp = {"stdout": text, "stderr": "", "interrupted": False} if name == "Bash" else {"type": "text"}
            post = _hook(side, "PostToolUse", {**payload, "tool_response": resp})
        return False, text + post

    for prompt, steps in scenario["prompts"]:
        record(transcript, "user", {"type": "text", "text": prompt})
        side.hint = HINT in _hook(side, "UserPromptSubmit", {"prompt": prompt}) or side.hint
        for step in steps:
            if step["tool"] == "wait":
                rows.append({**rows[-1], "label": step["label"]})
                continue
            if step["tool"] == "reply":
                text = step["args"]["text"]
                record(transcript, "assistant", {"type": "text", "text": text})
                why = _hook(side, "Stop", {"last_assistant_message": text, "stop_hook_active": False})
                refused = '"block"' in why
            else:
                refused, why = call(step, {})
            rows.append(side.row(step, refused, why))
    return rows


# -- omp: a real session against a scripted model -------------------------------------------------------------------

class Model:
    """OpenAI chat-completions stand-in: request n gets tool call n, and first reads what call n-1 did."""

    def __init__(self, side: Side, prompt: str, steps: list):
        self.side, self.prompt, self.steps, self.rows, self.next, self.lock = side, prompt, steps, [], 0, threading.Lock()
        self.seat, self.requests = iter(()), 0
        model = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])))
                delta = model.answer(body)
                chunks = [{"choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                          {"choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if "tool_calls" in delta else "stop"}]},
                          {"choices": [], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}]
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for c in chunks:
                    self.wfile.write(("data: %s\n\n" % json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "rig", **c})).encode())
                self.wfile.write(b"data: [DONE]\n\n")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def settle(self, last: str):
        """Row for the step answered last: `last` is what omp sent back for it, "" when the session just ended."""
        if self.next > len(self.rows):
            self.rows.append(self.side.row(self.steps[len(self.rows)], bool(re.search(r"DENY|BLOCK \(", last)), last))

    def call(self, step: dict) -> dict:
        args = self.side.args(step)
        if step["tool"] == "task":
            args = {"context": "calc.py", "tasks": [{"name": "Seat%d" % self.next, "agent": args["role"], "task": args["brief"], "solutionSpace": "calc.py"}]}
        call = {"index": 0, "id": "call_%s" % uuid.uuid4().hex[:8], "type": "function",
                "function": {"name": step["tool"], "arguments": json.dumps(args)}}
        return {"role": "assistant", "tool_calls": [call]}

    def answer(self, body: dict) -> dict:
        with self.lock:
            if not body.get("tools"):
                return {"role": "assistant", "content": "ok"}
            self.requests += 1
            self.side.hint = self.side.hint or HINT in json.dumps(body["messages"])
            if self.prompt not in json.dumps(body["messages"]):  # a subagent: its own calls, then its report
                step = next(self.seat, None)
                return self.call(step) if step else {"role": "assistant", "content": REPORT}
            self.settle(json.dumps(body["messages"][-1]["content"]) if self.next else "")
            if self.next >= len(self.steps):
                return {"role": "assistant", "content": "**ATLAS** | \u26d4 blocked | the rig ends here"}
            step = self.steps[self.next]
            self.next += 1
            if step.get("seat"):
                self.seat = iter(step["seat"])
            return {"role": "assistant", "content": step["args"]["text"]} if step["tool"] == "reply" else self.call(step)


def run_omp(side: Side, scenario: dict, omp: list) -> list:
    rows = []
    agent = side.home / ".omp/agent"
    agent.mkdir(parents=True)
    for i, (prompt, steps) in enumerate(scenario["prompts"]):
        model = Model(side, scenario["prompts"][0][0], steps)
        (agent / "models.yml").write_text(
            "providers:\n  rig:\n    baseUrl: http://127.0.0.1:%d/v1\n    apiKey: none\n    api: openai-completions\n"
            "    models:\n      - {id: rig, name: rig, contextWindow: 200000, maxTokens: 8000}\n" % model.server.server_address[1])
        argv = [*omp, "-p", "--model", "rig/rig", "--no-title", "--offline", "--no-lsp", "--auto-approve", "--no-extensions",
                "--extension", str(PLUGIN / "omp"), "--session" if i else "--session-id", side.sid, prompt]
        log = side.home / ("omp-%d.log" % i)
        with log.open("w") as f:
            p = subprocess.run(argv, cwd=side.root, env=side.env, stdin=subprocess.DEVNULL, stdout=f, stderr=f, timeout=180)
        model.server.shutdown()
        model.settle("")  # a final reply that was let through
        side.requests += model.requests
        if p.returncode or len(model.rows) != len(steps):
            sys.stderr.write(log.read_text()[-3000:])
            raise SystemExit("omp stopped after %d of %d calls (exit %d)" % (len(model.rows), len(steps), p.returncode))
        rows += model.rows
    return rows


# -- report ---------------------------------------------------------------------------------------------------------

HINT = "then record the plan in one call"  # what an armed prompt tells the lead up front
SEEN = ("denied", "phase", "red", "green", "grants", "told")


def judge(steps: list, claude: list, omp: list) -> list:
    problems = []
    for step, c, o in zip(steps, claude, omp):
        for key in SEEN:
            if step.get("background") and key == "red":
                continue  # the run has not ended on omp yet; the next row compares it
            if c[key] != o[key]:
                problems.append("%s: %s is %s in Claude Code and %s in omp" % (step["label"], key, c[key], o[key]))
        for key, value in (step.get("want") or {}).items():
            for name, row in (("Claude Code", c), ("omp", o)):
                if row[key] != value:
                    problems.append("%s: %s should be %s, %s has %s" % (step["label"], key, value, name, row[key]))
        for words in step.get("says", ()):
            for name, row in (("Claude Code", c), ("omp", o)):
                if words not in row["why"]:
                    problems.append("%s: %s's refusal does not say %r" % (step["label"], name, words))
    return problems


def cell(row: dict) -> str:
    bits = ["REFUSED" if row["denied"] else "ok", row["phase"]]
    bits += ["%s: %s" % (k, row[k]) for k in ("red", "green") if row[k]]
    return ", ".join(bits)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--scenario", action="append", choices=sorted(SCENARIOS))
    ap.add_argument("--omp", default="omp", help="the command that starts omp")
    ap.add_argument("--json", help="also write every row to this file")
    ap.add_argument("--keep", action="store_true", help="keep the throwaway folders and print where they are")
    a = ap.parse_args(argv)
    omp = shlex.split(a.omp)
    if not shutil.which(omp[0]):
        print("omp is not on PATH: install omp, or pass --omp '<command>'", file=sys.stderr)
        return 2
    base = Path(tempfile.mkdtemp(prefix="atlas-phase-rig-", dir=os.path.realpath(tempfile.gettempdir())))
    bad, doc = 0, {}
    try:
        for n, name in enumerate(a.scenario or SCENARIOS):
            scenario = SCENARIOS[name]
            steps = [s for _, ss in scenario["prompts"] for s in ss]
            mine = Side(base / ("c%d" % n), scenario)
            claude = run_claude(mine, scenario)
            side = Side(base / ("o%d" % n), scenario)
            theirs = run_omp(side, scenario, omp)
            problems = judge(steps, claude, theirs)
            problems += ["the prompt %s the plan call in %s" % ("names" if s.hint else "does not name", who)
                         for who, s in (("Claude Code", mine), ("omp", side)) if s.hint != bool(scenario.get("armed"))]
            bad += len(problems)
            doc[name] = {"claude": claude, "omp": theirs, "problems": problems}
            print("\n%s: %s (%d model requests in omp)" % (name, "same" if not problems else "%d PROBLEMS" % len(problems), side.requests))
            print("| call | Claude Code hooks | omp session |\n|---|---|---|")
            for s, c, o in zip(steps, claude, theirs):
                print("| %s | %s | %s |" % (s["label"], cell(c), cell(o)))
            for p in problems:
                print("  PROBLEM " + p)
        if a.json:
            Path(a.json).write_text(json.dumps(doc, indent=1))
    finally:
        if a.keep:
            print("kept: %s" % base)
        else:
            shutil.rmtree(base, ignore_errors=True)
    print("\n%s" % ("all rows match" if not bad else "%d problems" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
