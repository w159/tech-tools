#!/usr/bin/env python3
"""Does Atlas act differently in different projects, and does one project's lesson reach the others only when it should?

One throwaway machine with the real `pi`, this repository installed, and five projects that have nothing in common:

  ledger   Python; its tests run with `python3 -m pytest`, and the machine has no `pytest` command
  shopfront  bun; quick tests, and a gate that takes over a minute
  halcyon  only pages; no test at all, and a script name of its own that does not exist
  widgetkit  a plugin whose version stands in three files that always change together
  newcomer   Python; opened for the first time after the others

Only the model is scripted, and it is deaf: it types the same first command in every session, whatever it was told. So
what changes is what Atlas does and says, not how well a model listens. Compare with --repo on an older checkout.

  python3 atlas_projects_rig.py --pi <path to pi> [--repo DIR] [--json OUT] [--shots DIR]

--shots also opens Pi on a terminal, types and clicks at the quick buttons in two projects, and takes pictures. Exit 0
when every check holds (an older checkout fails some: that is the comparison).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
import types
import uuid

import atlas_parity_rig as parity
from atlas_learning_rig import ENV, hook_ms
from atlas_pi_rig import MODEL, Model, Rig, _flat, bash, call, check, text

GATE_SECS = 80
DONE = text("**ATLAS** | ✅ verify | the command ran.")
PY = {"app.py": "def add(a, b):\n    return a + b\n", "tests/test_app.py": "import app\n\n\ndef test_add():\n    assert app.add(2, 3) == 5\n", "pytest.ini": "[pytest]\npythonpath = .\n"}
NAMES = ("ledger", "shopfront", "halcyon", "widgetkit", "newcomer")


class Machine:
    def __init__(self, a):
        self.a = a
        self.rig = Rig(a.pi, ENV)
        r = self.rig
        # no `pytest` command on this machine: only the programs named here, and the system's own
        tools = os.path.join(r.root, "tools")
        os.makedirs(tools)
        for name in ("bun", "node", "npm"):
            os.symlink(parity.shutil.which(name), os.path.join(tools, name))
        r.env["PATH"] = os.pathsep.join([os.path.join(r.root, "shim"), os.path.dirname(a.pi), tools, "/usr/bin", "/bin"])
        self.model = Model({"": [DONE]})
        r.models(self.model)
        self.proj = {n: self.project(n) for n in NAMES}

    def project(self, name: str) -> str:
        root = os.path.join(self.rig.root, name)
        os.makedirs(root)
        parity._git(root, "init", "-q", "-b", "develop" if name == "shopfront" else "main")
        files = {".gitignore": "__pycache__/\n.atlas/\n.pytest_cache/\n", "README.md": f"# {name}\n", "docs/CHANGELOG.md": "# Changelog\n\n- start\n", "docs/ROADMAP.md": "# Roadmap\n\n- open: nothing\n"}
        if name in ("ledger", "newcomer"):
            files.update(PY)
        if name == "shopfront":
            files.update({"package.json": '{"name":"shopfront","scripts":{"gate":"sh gate.sh"}}\n', "cart.ts": "export const total = (xs: number[]) => xs.reduce((a, b) => a + b, 0);\n",
                          "cart.test.ts": 'import { expect, test } from "bun:test";\nimport { total } from "./cart";\ntest("total", () => expect(total([1, 2])).toBe(3));\n', "gate.sh": f"bun test && sleep {GATE_SECS} && echo gate passed\n"})
        if name == "halcyon":
            files.update({"package.json": '{"name":"halcyon","scripts":{}}\n', "pages/home.md": "# Home\n"})
        self.write(root, files)
        self.commit(root, "feat: start")
        for i in range(16):
            if name == "widgetkit":
                self.write(root, {"plugin.json": json.dumps({"version": f"1.{i}.0"}), "marketplace.json": json.dumps({"widgetkit": f"1.{i}.0"}), "docs/CHANGELOG.md": f"# Changelog\n\n- 1.{i}.0\n"})
                self.commit(root, f"feat(kit): release 1.{i}.0")
                self.write(root, {f"src/{i}.md": str(i)})
                self.commit(root, f"docs(kit): page {i}")
            if name == "shopfront":
                self.write(root, {f"src/{i}.ts": f"export const n{i} = {i};\n"})
                self.commit(root, f"Add number {i}")
        return root

    @staticmethod
    def write(root: str, files: dict) -> None:
        for path, content in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, path)), exist_ok=True)
            with open(os.path.join(root, path), "w", encoding="utf-8") as f:
                f.write(content)

    @staticmethod
    def commit(root: str, message: str) -> None:
        parity._git(root, "add", "-A")
        parity._git(root, "commit", "-q", "-m", message)

    def session(self, name: str, prompt: str, *steps) -> dict:
        """One `pi -p` run. Returns what the model was told at the start and what its commands gave."""
        key = f"[{uuid.uuid4().hex[:8]}]"
        self.model.scripts[key] = [*steps, DONE]
        argv = [self.a.pi, "-p", "--mode", "json", "--model", f"rig/{MODEL}", "--session-id", str(uuid.uuid4()), f"{prompt} {key}"]
        started = time.time()
        parity.run_proc(argv, self.proj[name], self.rig.env, 240)
        time.sleep(0.7)  # the learning at the end of a session runs by itself
        return {"start": self.told(key), "results": self.model.results(key), "tokens": next((r["tokens"] for r in self.model.seen(key)), 0), "secs": round(time.time() - started, 1)}

    def told(self, key: str) -> str:
        first = next(iter(self.model.seen(key)), None)
        return "\n".join(_flat(m.get("content")) for m in first["body"]["messages"]) if first else ""

    def learn(self, name: str, *args: str) -> str:
        script = os.path.join(self.a.repo, "plugins/atlas/scripts/atlas_learn.py")
        return subprocess.run([sys.executable, script, "--root", self.proj[name], *args], env=self.rig.env, capture_output=True, text=True).stdout.strip()

    def picture(self, name: str) -> dict:
        return json.loads(self.learn(name, "status", "--json") or "{}")


def failed(result: str) -> bool:
    return "not found" in result or "Missing script" in result


def retry(right: str):
    """The model's next step: the command that works, when its first one did not."""
    return lambda messages: bash(right) if failed(_flat(next(m for m in reversed(messages) if m["role"] == "tool")["content"])) else DONE


def habits_of(start: str) -> str:
    return next((line for line in start.splitlines() if line.startswith("Checks that ran green in this project")), "")


def work(m: Machine) -> dict:
    """The sessions before the comparison: ordinary work in four projects, side by side."""
    pytest = [bash("pytest -q tests"), retry("python3 -m pytest -q tests")]

    def ledger():
        return [m.session("ledger", "Do the tests still pass?", *pytest) for _ in range(m.a.sessions)]

    def shopfront():
        return [m.session("shopfront", "Check the cart", bash("bun test"), *([bash("npm run gate")] if i < 2 else [])) for i in range(4)]

    def halcyon():
        return [m.session("halcyon", "Refresh the pages", bash("npm run halcyon-refresh"), retry("ls pages")) for _ in range(5)]

    def widgetkit():
        out = []
        for i in range(3):
            m.write(m.proj["widgetkit"], {"plugin.json": json.dumps({"version": f"2.{i}.0"})})
            out.append(m.session("widgetkit", "The version is bumped. Commit it.", bash(f"git add -A && git commit -m 'feat(kit): release 2.{i}.0'")))
        return out

    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        jobs = {f.__name__: pool.submit(f) for f in (ledger, shopfront, halcyon, widgetkit)}
        return {k: j.result() for k, j in jobs.items()}


def compare(m: Machine, rows: list) -> dict:
    """The same questions to every project afterwards."""
    before = work(m)
    pytest = [bash("pytest -q tests"), retry("python3 -m pytest -q tests")]
    new = [m.session("newcomer", "Do the tests still pass?", *pytest) for _ in range(m.a.sessions)]
    start = {n: m.session(n, "Say hello") for n in NAMES}
    out = {
        "checks_told": {n: habits_of(s["start"]) for n, s in start.items()},
        "first_try_failed": {n: [failed(s["results"][0]) for s in runs if s["results"]] for n, runs in (("ledger", before["ledger"]), ("newcomer", new), ("halcyon", before["halcyon"]))},
        "commit_told": [next((line for line in "\n".join(s["results"]).splitlines() if line.startswith("[atlas] Files that usually")), "") for s in before["widgetkit"]],
        "shopfront_seconds": [s["secs"] for s in before["shopfront"]],
        "tokens": {n: s["tokens"] for n, s in start.items()},
        "hook_ms": hook_ms(m.rig),
    }
    told = out["checks_told"]
    check(rows, "ledger starts with its pytest command", "python3 -m pytest" in told["ledger"], told["ledger"])
    check(rows, "shopfront starts with its own two checks, the long one once and in the background", "bun test" in told["shopfront"] and re.search(r"npm run gate` \(1 min\): once|npm run gate` \(8\d s\): once", told["shopfront"]), told["shopfront"])
    check(rows, "the projects without a check are told of none", not told["halcyon"] and not told["widgetkit"])
    check(rows, "every ledger session after the second runs its first command right, but for the one in ten that checks the rule", sum(out["first_try_failed"]["ledger"][2:]) <= max(1, m.a.sessions // 5), str(out["first_try_failed"]["ledger"]))
    check(rows, "newcomer never meets the failure ledger had, but for the one in ten", sum(out["first_try_failed"]["newcomer"]) <= max(1, m.a.sessions // 5), str(out["first_try_failed"]["newcomer"]))
    check(rows, "the failure of halcyon's own script is not hidden from it", all(out["first_try_failed"]["halcyon"]))
    others = "\n".join(s["start"] + "\n".join(s["results"]) for s in [*new, *(start[n] for n in NAMES if n != "halcyon")])
    check(rows, "and no other project hears its name", "halcyon" not in others)
    check(rows, "a widgetkit commit that leaves the other version files out is told", all("marketplace.json" in line for line in out["commit_told"]), str(out["commit_told"]))
    if m.a.has:
        out["rules"] = {n: [{k: r.get(k) for k in ("text", "scope", "state", "method", "why", "projects")} for r in m.picture(n)["rules"]] for n in NAMES}
        out["habits"] = {n: m.picture(n).get("habits") for n in NAMES}
    return out


def shots(m: Machine, rows: list, out: str) -> dict:
    """The quick buttons on a terminal: the owner clicks and types in two projects, then both rows are looked at."""
    sys.path.insert(0, os.path.join(parity.REPO_ROOT, "tools/mods-lab"))
    import capture

    os.makedirs(out, exist_ok=True)
    with open(os.path.join(m.rig.agent, "settings.json"), encoding="utf-8") as f:
        settings = json.load(f)
    with open(os.path.join(m.rig.agent, "settings.json"), "w", encoding="utf-8") as f:
        json.dump({**settings, "quietStartup": True}, f)

    def sit(name: str, tag: str, turns=(), click="") -> str:
        """One session at the terminal. Returns the row of buttons as it was before the click."""
        screen = capture.Screen(types.SimpleNamespace(theme="dark"), out, "120x40", [m.a.pi, "--model", f"rig/{MODEL}", "--session-id", str(uuid.uuid4())], m.rig.env, m.proj[name])
        try:
            time.sleep(4)
            screen.still()
            for turn in turns:
                screen.say(turn)
                screen.still(40)
            if tag:
                screen.shot(f"buttons-{tag}")
            row = next((line for line in reversed(screen.text().splitlines()) if "Commit" in line or "ore" in line), "")
            if tag.endswith("later"):
                screen.say("/atlas-learn")
                time.sleep(2.5)
                screen.shot(f"learned-{name}")
                screen.tmux("send-keys", "-t", "s", "Escape")
                time.sleep(1)
            if click and not screen.click(click):
                row += f" (nothing to click: {click})"
            screen.still(30)
            screen.tmux("send-keys", "-t", "s", "-l", "/quit")
            screen.tmux("send-keys", "-t", "s", "Enter")
            time.sleep(2.5)
            return row.strip()
        finally:
            screen.tmux("kill-server")

    ask = "Explain the last change in two sentences"
    bump = "Bump the version"  # the agent edits one of the three files; the owner has it committed with a click
    m.model.scripts[bump] = [call("write", path="plugin.json", content=json.dumps({"version": "3.0.0"})), DONE]
    m.write(m.proj["ledger"], {"README.md": "# ledger\n\nchanged\n"})
    seen = {}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        says = {"ledger": ["What does add() do"], "widgetkit": [bump]}
        first = {n: pool.submit(sit, n, f"{n}-first", says[n]) for n in says}
        seen["first"] = {n: j.result() for n, j in first.items()}

        def habit(n):
            for _ in range(5):
                sit(n, "", [ask] if n == "ledger" else says[n], "" if n == "ledger" else "Commit and push")

        list(pool.map(habit, ("ledger", "widgetkit")))
        last = {n: pool.submit(sit, n, f"{n}-later", says[n]) for n in says}
        seen["later"] = {n: j.result() for n, j in last.items()}
    check(rows, "ledger has a button for what its owner kept typing", "Explain the last" in seen["later"]["ledger"], seen["later"]["ledger"])
    check(rows, "widgetkit does not", "Explain" not in seen["later"]["widgetkit"], seen["later"]["widgetkit"])
    check(rows, "the two rows are not the same", seen["later"]["ledger"] != seen["later"]["widgetkit"])
    check(rows, "widgetkit offers to update the files that go along", "Update" in seen["later"]["widgetkit"])
    return seen


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pi", required=True)
    ap.add_argument("--repo", default=parity.REPO_ROOT)
    ap.add_argument("--sessions", type=int, default=10)
    ap.add_argument("--json", default="")
    ap.add_argument("--shots", default="")
    a = ap.parse_args()
    a.repo = parity.REPO_ROOT = os.path.realpath(a.repo)
    a.has = os.path.exists(os.path.join(a.repo, "plugins/atlas/scripts/atlas_learn.py"))
    rows: list[dict] = []
    m = Machine(a)
    try:
        out = compare(m, rows)
        if a.shots:
            out["buttons"] = shots(m, rows, a.shots)
    finally:
        m.model.shutdown()
        m.rig.close()
    for c in rows:
        print(f"  {'ok  ' if c['ok'] else 'FAIL'} {c['check']}" + (f" ({c['detail']})" if c["detail"] else ""))
    print("  median ms by hook:", json.dumps(out["hook_ms"]))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"repo": a.repo, "checks": rows, **out}, f, indent=1, ensure_ascii=False)
    return 0 if all(c["ok"] for c in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
