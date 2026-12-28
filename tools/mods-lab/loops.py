#!/usr/bin/env python3
"""Atlas loops in the real programs: Pi, omp and Claude Code each go through every way a loop can end, with a scripted
model and real hooks, gates, files and checks. Each case is judged by the loop's own state file and by the requests that
reached the model, never by the screen; the pictures are for people.

  loops.py --harness pi|omp|claude --out DIR [--case NAME]... [the options of capture.py]

Exit code 1 when a case went wrong.
"""
import concurrent.futures
import json
import os
import re
import shutil
import signal
import sys
import tempfile
import time
import uuid

import capture
from capture import Model, Screen, Tools, launch, project

NOTES = "docs/NOTES.md"
UNTIL = f"test $(grep -c ^- {NOTES}) -ge 3"
TASK = "write the release notes, three entries"
HEAD = "**ATLAS** | \U0001f4dd docs | "


def last_text(body):
    """What the model was last told in words, and how many replies came since."""
    since, said = 0, ""
    for m in reversed([m for m in body.get("messages") or [] if m.get("role") in ("user", "system", "assistant")]):
        if m["role"] == "assistant":
            if said:
                break
            since += 1
            continue
        c = m.get("content")
        text = c if isinstance(c, str) else "\n".join(p.get("text") or "" for p in c or [] if isinstance(p, dict) and p.get("type") == "text")
        if "Atlas loop" in text:
            said = text + "\n" + said  # a host may split the line and the brief behind it
    return said, since


class Rounds(Model):
    """Plays `rounds(n, k)`: the k-th reply of round n (0: the turn that sets a loop up)."""

    def __init__(self, rounds, session):
        super().__init__([], {})
        self.rounds, self.session, self.log = rounds, session, []

    def step(self, body):
        text, k = last_text(body)
        said = re.findall(r"Atlas loop, round (\d+) of", text)
        n = int(said[-1]) if said else 0
        self.log.append((time.time(), n, k, text))
        return self.rounds(n, k)

    def prompts(self, n):
        return [text for _, m, k, text in self.log if m == n and k == 0]


class Case:
    """One program with one loop."""

    def __init__(self, a, name, size, rounds):
        self.a, self.name, self.size = a, name, size
        base = os.path.join(os.path.expanduser("~"), ".cache")
        os.makedirs(base, exist_ok=True)
        self.root = tempfile.mkdtemp(prefix="mods-", dir=base)
        self.session = str(uuid.uuid4())
        self.proj = project(self.root, history=True)
        with open(os.path.join(self.proj, NOTES), "w", encoding="utf-8") as f:
            f.write("# Notes\n")
        self.t = Tools(a.harness, os.path.join(a.repo, "plugins", "atlas"), self.session)
        self.model = Rounds(lambda n, k: rounds(self, n, k), self.session)
        self.argv, self.env = launch(a, self.root, self.proj, self.model, self.session)
        if a.harness == "omp":
            self.argv += ["--session-id", self.session]
        self.env.update(dict(e.split("=", 1) for e in a.env))
        self.screen, self.wrong, self.made = None, [], []
        self.open()

    def open(self, again=False):
        argv = [("--resume" if again and x == "--session-id" and self.a.harness == "claude" else x) for x in self.argv]
        self.screen = Screen(self.a, self.a.out, self.size, argv, self.env, self.proj)
        time.sleep(4)
        self.screen.still()
        if "did not load" in self.screen.text():
            raise RuntimeError("the mod did not load: " + " ".join(self.screen.text().split("did not load")[1].split())[:300])

    def entry(self, n):
        """The turn that writes entry `n` of the notes."""
        return self.t.write(NOTES, "# Notes\n" + "".join(f"- change {i + 1}\n" for i in range(n)))

    @property
    def loop(self):
        try:
            with open(os.path.join(self.proj, ".atlas", ".run", "loops", f"{self.session}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def until(self, what, test, timeout=60):
        end = time.time() + timeout
        while time.time() < end:
            if test(self.loop):
                return True
            time.sleep(0.2)
        self.wrong.append(f"never {what}: {json.dumps({k: self.loop.get(k) for k in ('status', 'why', 'round')})}")
        return False

    def ends(self, status, timeout=45):
        return self.until(status, lambda d: d.get("status") == status, timeout)

    def right(self, what, ok):
        if not ok:
            self.wrong.append(f"not {what}")

    def shot(self, name, now=False):
        if not now:
            self.screen.still(6)
        self.made.append(self.screen.shot(f"loop-{name}"))

    def quiet(self, secs=5):
        """Nothing reaches the model any more."""
        time.sleep(1)
        before = len(self.model.log)
        time.sleep(secs)
        self.right("quiet afterwards", len(self.model.log) == before)

    def once(self, upto):
        for n in range(1, upto + 1):
            self.right(f"round {n} sent once ({len(self.model.prompts(n))})", len(self.model.prompts(n)) == 1)

    def close(self):
        if self.screen:
            self.screen.tmux("kill-server")
        if not self.a.keep:
            shutil.rmtree(self.root, ignore_errors=True)


def writes(slow=0, at=0):
    """Every round adds an entry; a reply of round `at` takes `slow` seconds."""
    def rounds(c, n, k):
        if n == 0:
            return {"text": HEAD + "ready"}
        step = c.entry(n) if k == 0 else {"text": HEAD + f"entry {n} is in"}
        return {**step, "sleep": slow} if n == at and k == 1 else step
    return rounds


def met(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    if c.until("in round 2", lambda d: d.get("round") == 2 and d.get("status") == "running"):
        time.sleep(1.5)
        c.shot("round", now=True)
    c.ends("met")
    c.shot("met")
    c.once(3)
    c.right("3 rounds", c.loop.get("round") == 3)
    c.quiet()


def cap(c):
    c.screen.say(f"/atlas-loop --max 2 --until '{UNTIL}' {TASK}")
    c.ends("capped")
    c.shot("capped")
    c.once(2)
    c.quiet()


def stuck(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    c.ends("stuck")
    c.shot("stuck")
    c.right("told to take another way", any("changed nothing" in p for p in c.model.prompts(2)))
    c.quiet()


def gate(c):
    c.screen.say("/atlas-loop --max 2 --until 'test -f docs/PLAN.md' write the plan")
    c.ends("capped")
    c.shot("gate")
    c.right("stopped by the gate although the check passes", (c.loop.get("last") or {}).get("exit") == 0 and "gate" in json.dumps(c.loop.get("rounds")))
    c.quiet()


def stop(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    c.until("in round 2", lambda d: d.get("round") == 2)
    time.sleep(3)
    if not c.a.typed and c.screen.click("Stop loop"):
        pass
    else:
        c.screen.say("/atlas-loop stop")
    c.ends("stopped", 20)
    c.shot("stopped")
    c.quiet(20)


def escape(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    c.until("in round 2", lambda d: d.get("round") == 2)
    time.sleep(3)
    c.screen.tmux("send-keys", "-t", "s", "Escape")
    if c.ends("paused", 20):
        c.right("paused by the person", "You stopped round 2" in str(c.loop.get("why")))
        c.shot("paused")
        c.quiet(3)
    if c.a.typed or not c.screen.click("Resume"):
        c.screen.say("/atlas-loop resume")
    c.ends("met")
    c.right("told that the round was cut", any("was cut off" in p for p in c.model.prompts(3)))
    c.once(3)


def crash(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    c.until("in round 2", lambda d: d.get("round") == 2)
    time.sleep(3)
    pid = int(c.screen.tmux("display-message", "-p", "-t", "s", "#{pane_pid}").strip())
    os.killpg(os.getpgid(pid), signal.SIGKILL)
    time.sleep(1)
    c.right("still written down as running", c.loop.get("status") == "running")
    c.open(again=True)
    if c.ends("paused", 30):
        c.shot("reopened")
        c.quiet(3)
    c.screen.say("/atlas-loop resume")
    c.ends("met")
    c.once(3)


def every(c):
    c.screen.say("/atlas-loop every 12s --max 3 look at the build and write down what changed")
    if c.until("waiting", lambda d: d.get("status") == "waiting" and d.get("round", 0) > 0):
        c.made.append(c.screen.shot("loop-waiting"))
    c.ends("capped", 90)
    c.once(3)
    starts = [r["start"] for r in c.loop.get("rounds") or []]
    gaps = [round(b - a, 1) for a, b in zip(starts, starts[1:])]
    c.right(f"12 s apart ({gaps})", len(gaps) == 2 and all(11.9 <= g < 15 for g in gaps))
    c.quiet(14)


def asks(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    if c.ends("paused"):
        c.right("paused for a question", "question" in str(c.loop.get("why")))
        c.shot("question")
        c.quiet()


def setup(c):
    c.screen.say(f"/atlas-loop {TASK}")
    c.ends("met")
    c.once(3)
    c.right("worked out by the model", c.loop.get("until") == UNTIL)


def failed(c):
    c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}")
    c.ends("paused")
    c.right("paused for the error", "failed" in str(c.loop.get("why")))
    c.shot("failed")
    c.quiet()


def refused(c):
    c.screen.say("/atlas-loop --until 'git push origin main' ship it")
    end = time.time() + 15
    while "only look" not in re.sub(r"\s+", " ", c.screen.text()) and time.time() < end:
        time.sleep(0.3)
    c.right("refused", not c.loop and time.time() < end)
    c.shot("refused")
    c.quiet(2)


def _gate(c, n, k):
    return c.t.write("docs/PLAN.md", f"# Plan {n}\n") if k == 0 else {"text": "**ATLAS** | \U0001f3c1 done | written"}


def _asks(c, n, k):
    return c.entry(n) if k == 0 else {"text": HEAD + "one choice is yours\n\nWhich version is this for, 2.1 or 3.0?"}


def _setup(c, n, k):
    if n:
        return writes()(c, n, k)
    return c.t.bash(f"python3 {c.t.atlas}/scripts/atlas_rounds.py start --root {c.proj} --session {c.session} --until '{UNTIL}' '{TASK}'") if k == 0 else {"text": HEAD + "the loop has its check"}


CASES = {
    "met": (met, writes(4, 2)), "cap": (cap, writes()), "stuck": (stuck, lambda c, n, k: {"text": HEAD + "looked at it"}), "gate": (gate, _gate),
    "stop": (stop, writes(25, 2)), "escape": (escape, writes(25, 2)), "crash": (crash, writes(25, 2)), "every": (every, lambda c, n, k: {"text": HEAD + "nothing new"}),
    "asks": (asks, _asks), "setup": (setup, _setup), "refused": (refused, writes()),
    "failed": (failed, lambda c, n, k: {"http": 400, "error": "The request is too large for this model"}),
}


def one(a, name, size):
    drive, rounds = CASES[name]
    c = None
    try:
        c = Case(a, name, size, rounds)
        drive(c)
        if c.wrong:
            c.shot(f"{name}-wrong")
        return name, c.wrong, c.made
    except Exception as exc:  # noqa: BLE001 -- one case that breaks is a failed case, not the end of the others
        return name, [f"{type(exc).__name__}: {exc}"], c.made if c else []
    finally:
        if c:
            c.close()


def main():
    ap = capture.parser(__doc__)
    ap.add_argument("--case", action="append", default=[], choices=sorted(CASES))
    ap.add_argument("--typed", action="store_true", help="stop and resume with the command, not with a click")
    a = capture.settle(ap.parse_args())
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for f in [pool.submit(one, a, name, size) for size in a.size or ["120x40"] for name in a.case or CASES]:
            name, wrong, made = f.result()
            bad += bool(wrong)
            print(f"{'FAIL' if wrong else 'ok  '} {name}" + "".join(f"\n       {w}" for w in wrong), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
