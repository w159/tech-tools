#!/usr/bin/env python3
"""Pictures of Atlas in Pi inside the real Ghostty, clicked with a real pointer.

Pi runs in a Ghostty window on a virtual X screen (Xvfb, Mesa's software OpenGL), so the picture holds what Ghostty itself
draws: its font, its box and Powerline glyphs, its images. Clicks and keys come from xdotool, as X events. The model is the
scripted one of capture.py; the hooks, the gates, the tools and the files are real.

  ghostty.py --out DIR [--repo PATH] [--scene NAME]... [--size 150x42]... [--theme light] [--env NAME=VALUE]...
             [--then STEP]... [--root DIR] [--font 20] [--tmux]

Scenes: fresh, rest, work (goes on to done), agents, ask, unproven, failed, long, held, loop, busy (a failure, the work, the answer). A STEP runs after a scene's last picture and
takes one more: `click:LABEL`, `hover:LABEL`, `drag:LABEL>LABEL`, `key:ctrl+alt+k`, `type:/moves`, `line:/moves` (with Enter), `size:100x40`.
--root is a folder with a Linux that has Ghostty, for a machine whose own release is too old for it (see README.md).
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid

import capture
from capture import EXPLORE, GOAL, MODEL, TEST, VERIFY, sh

PAD = 8
THEMES = {
    "dark": ["background = 11111b", "foreground = cdd6f4", "cursor-color = f5e0dc", "selection-background = 45475a",
             *(f"palette = {i}=#{c}" for i, c in enumerate("45475a f38ba8 a6e3a1 f9e2af 89b4fa f5c2e7 94e2d5 bac2de 585b70 f38ba8 a6e3a1 f9e2af 89b4fa f5c2e7 94e2d5 a6adc8".split()))],
    "light": ["background = fbfbfd", "foreground = 24283b", "cursor-color = 7527d9", "selection-background = d0d4e4",
              *(f"palette = {i}=#{c}" for i, c in enumerate("5c5f77 d20f39 40a02b b5760c 1e66f5 a03cc2 179299 acb0be 6c6f85 d20f39 40a02b b5760c 1e66f5 a03cc2 179299 bcc0cc".split()))],
}


class Ghostty(capture.Screen):
    """One Ghostty window on a screen of its own."""

    def __init__(self, a, out, size, argv, env, cwd):
        self.a, self.out, self.size = a, out, size
        self.cols, self.rows = map(int, size.split("x"))
        self.dir = os.path.join(os.path.dirname(cwd), "ghostty")
        os.makedirs(self.dir, mode=0o700)
        self.file = os.path.join(self.dir, "screen.json")
        self.procs = []
        self.display = f":{100 + int(uuid.uuid4().hex[:4], 16) % 800}"
        config = os.path.join(self.dir, "config")
        with open(config, "w", encoding="utf-8") as f:
            f.write("\n".join([f"font-size = {a.font}", "window-decoration = none", "gtk-titlebar = false", "confirm-close-surface = false", "app-notifications = false",
                               f"window-width = {self.cols}", f"window-height = {self.rows}", f"window-padding-x = {PAD}", f"window-padding-y = {PAD}", "cursor-style-blink = false", *THEMES[a.theme], *a.ghostty]))
        self.env = {"HOME": self.dir, "XDG_RUNTIME_DIR": self.dir, "PATH": "/opt/node22/bin:/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8", "DISPLAY": self.display,
                    "LIBGL_ALWAYS_SOFTWARE": "1", "GDK_BACKEND": "x11", "GSK_RENDERER": "cairo", "GTK_A11Y": "none"}
        self.start("Xvfb", self.display, "-screen", "0", "3840x2400x24", "-nolisten", "tcp")
        time.sleep(0.8)
        self.start("openbox")
        time.sleep(0.4)
        # Ghostty says what terminal it is; the rest of the environment is Pi's
        own = [f"{k}={v}" for k, v in {**env, "ATLAS_LAB_SCREEN": self.file}.items() if k not in ("TERM", "COLORTERM")]
        argv = [*argv, "-e", os.path.join(capture.HERE, "screen-text.ts")]
        self.status = int(a.tmux)
        if a.tmux:
            argv = ["tmux", "-f", "/dev/null", "-L", "lab", "new-session", *[x for e in own for x in ("-e", e)], *argv]
        self.start("dbus-run-session", "--", "ghostty", "--config-default-files=false", f"--config-file={config}", "--gtk-single-instance=false", f"--working-directory={cwd}", "-e", "env", *own, *argv)
        end = time.time() + 30
        while time.time() < end and not os.path.exists(self.file):
            time.sleep(0.2)
        self.find()

    def argv(self, *argv):
        root = ["chroot", self.a.root] if self.a.root else []
        return [*root, "/usr/bin/env", "-i", *[f"{k}={v}" for k, v in self.env.items()], *argv]

    def start(self, *argv):
        log = open(os.path.join(self.dir, f"{argv[0]}.log"), "w", encoding="utf-8")
        self.procs.append(subprocess.Popen(self.argv(*argv), stdout=log, stderr=log, start_new_session=True))

    def x(self, *argv):
        return sh(*self.argv(*argv)).stdout.strip()

    def find(self):
        self.window = ""
        for _ in range(40):
            self.window = (self.x("xdotool", "search", "--onlyvisible", "--class", "ghostty").split("\n") or [""])[-1]
            if self.window:
                break
            time.sleep(0.25)
        self.x("xdotool", "windowmove", self.window, "0", "0", "windowfocus", self.window)
        self.measure()

    def measure(self):
        time.sleep(0.4)
        shape = dict(line.split("=", 1) for line in self.x("xdotool", "getwindowgeometry", "--shell", self.window).splitlines() if "=" in line)
        self.w, self.h = int(shape["WIDTH"]), int(shape["HEIGHT"])
        doc = self.read()
        self.cols, self.rows = doc.get("columns", self.cols), doc.get("rows", self.rows)
        self.cw, self.ch = (self.w - 2 * PAD) // self.cols, (self.h - 2 * PAD) // (self.rows + self.status)  # tmux keeps a row for itself

    def read(self):
        try:
            with open(self.file, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def text(self):
        return "\n".join(self.read().get("lines", []))

    def tmux(self, *_):
        return ""

    def shot(self, name):
        path = os.path.join(self.out, f"{name}-{self.size}")
        time.sleep(0.5)
        sh(*self.argv("import", "-window", "root", "-crop", f"{self.w}x{self.h}+0+0", "+repage", path + ".png"))
        with open(path + ".txt", "w", encoding="utf-8") as f:
            f.write(self.text())
        return path

    def say(self, prompt):
        self.x("xdotool", "type", "--delay", "12", prompt)
        time.sleep(0.6)
        self.x("xdotool", "key", "Return")
        time.sleep(1)

    def at(self, label):
        """Where a label is, in pixels: the last one on screen, as the panels sit below the transcript."""
        for y, line in reversed(list(enumerate(self.read().get("lines", [])))):
            if label in line:
                x = line.rindex(label) + len(label) // 2
                return PAD + int((x + 0.5) * self.cw), PAD + int((y + 0.5) * self.ch)
        return None

    def click(self, label, press=True):
        spot = self.at(label)
        if not spot:
            return False
        self.x("xdotool", "mousemove", *map(str, spot))
        time.sleep(0.25)
        if press:
            self.x("xdotool", "click", "1")
        return True

    def step(self, step):
        kind, _, what = step.partition(":")
        if kind == "click" or kind == "hover":
            return self.click(what, kind == "click")
        if kind == "drag":
            a, b = (self.at(label) for label in what.split(">", 1))
            if not (a and b):
                return False
            self.x("xdotool", "mousemove", *map(str, a), "mousedown", "1", "mousemove", *map(str, b), "sleep", "0.2", "mouseup", "1")
            return True
        if kind == "key":
            self.x("xdotool", "key", what)
        elif kind == "line":
            self.say(what)
        elif kind == "type":
            self.x("xdotool", "type", "--delay", "12", what)
        elif kind == "wait":
            time.sleep(float(what))
        elif kind == "size":
            cols, rows = map(int, what.split("x"))
            self.x("xdotool", "windowsize", self.window, str(cols * self.cw + 2 * PAD), str(rows * self.ch + 2 * PAD))
            time.sleep(1)
            self.measure()
            self.size = what
        else:
            raise SystemExit(f"unknown step {step}")
        return True

    def close(self):
        for p in reversed(self.procs):
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except OSError:
                pass
        for p in self.procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)


# ---- a project somebody works in -------------------------------------------------------------------------------------

CART = '''"""Cart totals. Amounts are integer cents."""
from decimal import ROUND_HALF_UP, Decimal


def line_total(price, qty, voucher=0):
    """One line, voucher percent taken off."""
    gross = price * qty
    return int(Decimal(gross * (100 - voucher)) / 100)


def order_total(lines, voucher=0):
    return sum(line_total(p, q, voucher) for p, q in lines)
'''
PLAN = ["[research] read the cart code and its failing test", "[test] a voucher order that is off by a cent", "[implement] round once, on the order total", "[implement] use it for refunds too", "[verify] independent check of the fix", "[docs] changelog entry"]


def project(root, history):
    proj = capture.project(root, history)
    remote = os.path.join(root, "remote.git")
    sh("git", "init", "-q", "--bare", remote)
    files = {"shop/__init__.py": "", "shop/cart.py": CART, "shop/refund.py": "def refund(total, part):\n    return total * part // 100\n"}
    git = ["git", "-c", "user.name=lab", "-c", "user.email=lab@example.com", "-C", proj]
    for path, content in files.items():
        os.makedirs(os.path.dirname(os.path.join(proj, path)), exist_ok=True)
        with open(os.path.join(proj, path), "w", encoding="utf-8") as f:
            f.write(content)
    for argv in (["add", "-A"], ["commit", "-qm", "cart"], ["remote", "add", "origin", remote], ["push", "-q", "-u", "origin", "main"], ["checkout", "-qb", "voucher-rounding"], ["push", "-q", "-u", "origin", "voucher-rounding"]):
        sh(*git, *argv, check=True)
    if history:
        now = time.time()
        for ago, asked, said in ((9 * 60, "why is the voucher total off by a cent?", "Every line is rounded on its own."), (26 * 3600, "add a refund endpoint", "Refunds are in shop/refund.py."), (4 * 86400, "set up the test run on CI", "The workflow runs the tests on each push.")):
            session(root, proj, now - ago, asked, said)
        with open(os.path.join(proj, "shop/refund.py"), "a", encoding="utf-8") as f:
            f.write("\n\ndef refund_line(price, qty, part):\n    return price * qty * part // 100\n")
    return proj


def session(root, proj, at, asked, said):
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))
    folder = os.path.join(root, "agent", "sessions", f"--{os.path.realpath(proj).strip('/').replace('/', '-')}--")
    os.makedirs(folder, exist_ok=True)
    sid = str(uuid.uuid4())
    usage = {"input": 9000, "output": 40, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 9040, "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0}}
    rows = [
        {"type": "session", "version": 3, "id": sid, "timestamp": stamp, "cwd": os.path.realpath(proj)},
        {"type": "message", "id": "a1b2c3d4", "parentId": None, "timestamp": stamp, "message": {"role": "user", "content": asked, "timestamp": int(at * 1000)}},
        {"type": "message", "id": "b2c3d4e5", "parentId": "a1b2c3d4", "timestamp": stamp, "message": {"role": "assistant", "content": [{"type": "text", "text": said}], "api": "anthropic-messages", "provider": "lab", "model": MODEL, "usage": usage, "stopReason": "stop", "timestamp": int(at * 1000)}},
    ]
    path = os.path.join(folder, f"{stamp.replace(':', '-').replace('.', '-')}_{sid}.jsonl")
    with open(path, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(r) + "\n" for r in rows))
    os.utime(path, (at, at))


def todos(done, now=None, last=len(PLAN)):
    proof = ["shop/cart.py:8 rounds each line", TEST + ": 1 failed, as it should", TEST + ": OK", TEST + ": OK", "verifier: pass", "docs/CHANGELOG.md:3"]
    return {"calls": [("todo_write", {"todos": [{"content": r, "status": "completed" if i < done else "in_progress" if i == (done if now is None else now) else "pending", **({"evidence": proof[i]} if i < done else {})} for i, r in enumerate(PLAN[:last])]})]}


def scenes(t):
    base = capture.scenes(t)
    steps, agent = base["work"]
    phase = lambda *a: t.script("atlas_phase.py", *a)
    look, red = steps[:1], steps[2:12]
    fix = [t.fix(), {**t.bash(TEST), "sleep": 1}]
    log, tested = steps[15], t.bash(TEST)
    say = "**ATLAS** | \U0001f3c1 done | voucher totals round once\n\nA voucher order now adds up to the cent, and refunds use the same rounding.\n\n- `app.py` rounds once, on the order total\n- the failing test from the ticket passes\n- a second agent checked the fix on its own"
    sent = t.agent("explorer", "map-rounding", EXPLORE)
    slow = {**agent, "MAP-THE-CODE": [t.read("app.py"), {**t.bash("grep -rn round . | head"), "sleep": 1}, {**agent["MAP-THE-CODE"][2], "sleep": 40}]}
    head = lambda glyph, phase, state, *calls: {"text": f"**ATLAS** | {glyph} {phase} | {state}", "calls": [c for call in calls for c in call["calls"]]}
    both = lambda *calls: {"calls": [c for call in calls for c in call["calls"]]}
    search = lambda pattern, path=".": t.bash(f"grep -rnE '{pattern}' {path} --include='*.py'")  # Pi's models search in the shell
    quick = "python3 -c 'from shop.cart import order_total as o; print(o([(333, 1), (333, 1), (333, 1)], 10))'"
    wrong = t.call("edit", {"path": "shop/cart.py", "edits": [{"oldText": "return round(gross)", "newText": "return gross"}]})
    right = t.call("edit", {"path": "shop/cart.py", "edits": [
        {"oldText": "    return int(Decimal(gross * (100 - voucher)) / 100)", "newText": "    return Decimal(gross * (100 - voucher)) / 100"},
        {"oldText": "    return sum(line_total(p, q, voucher) for p, q in lines)", "newText": "    total = sum(line_total(p, q, voucher) for p, q in lines)\n    return int(total.quantize(Decimal(1), ROUND_HALF_UP))"}]})
    # as many calls, of as many kinds, as a real request makes
    busy = [
        head("\U0001f50d", "research", "reading the cart, the refunds and their tests", t.read("app.py"), t.read("shop/cart.py"), t.read("shop/refund.py"), t.read("tests/test_app.py")),
        both(search("round|Decimal"), search("order_total|refund", "shop"), t.bash("git log --oneline -8 -- shop/")), both(t.bash("ls -la shop tests docs"), t.read("docs/ROADMAP.md")), t.bash(quick), todos(0),
        *red[:-1], {**head("\U0001f528", "implement", "rounding once, on the order total", wrong)}, both(todos(2), t.read("shop/cart.py")), right, t.fix(), {**t.bash("ruff check shop tests"), "mark": "busy-failed"},
        {**both(t.bash(quick), t.read("shop/refund.py")), "sleep": 5}, {**t.bash(f"cd shop && sleep 14; cd .. && {TEST}"), "mark": "busy"},
        log, tested, t.bash("git diff --stat"), phase("advance"), head("\U0001f9ea", "verify", "a second agent checks the fix", t.agent("verifier", "verify-rounding", VERIFY)), phase("advance"), todos(6), {"text": say, "mark": "busy-done"},
    ]
    thought = "The totals are off by a cent, so somewhere a fraction is lost before the sum. line_total() turns every line into an int, which drops up to a cent on each. If I keep the Decimal per line and round once at the end, the order adds up. Refunds take the same path, so I should check whether they repeat the rounding."
    busy = [{**step, "think": thought} if n % 3 == 0 else step for n, step in enumerate(busy)]
    pages = "\n\n".join(f"Step {n}. The cart module reads the price list, applies the voucher and adds the lines. Refunds take the same path with a negative quantity." for n in range(1, 30))
    return {
        "fresh": ([], agent),
        "rest": ([], agent),
        "work": ([*look, todos(0), *red, todos(2), *fix, todos(3), {**t.read("shop/refund.py"), "mark": "work", "sleep": 12}, log, tested, phase("advance"), t.agent("verifier", "verify-add", VERIFY), phase("advance"), todos(6), {"text": say, "mark": "done"}], agent),
        "busy": (busy, agent),
        "agents": ([*look, todos(0), {**sent, "mark": "agents"}, {"text": "**ATLAS** | \U0001f50d research | one place rounds"}], slow),
        "ask": ([*look, todos(1), {"text": "**ATLAS** | ⛔ blocked | one choice is yours\n\nRefunds round per line today. Which do you want?\n\n1. One rounding for refunds too\n2. Refunds left as they are", "mark": "ask"}], agent),
        "unproven": ([*look, todos(0), *red, todos(2), t.fix(), {"text": "**ATLAS** | \U0001f528 implement | the fix is in, not checked yet\n\nThe order total is now rounded once.", "mark": "unproven"}], agent),
        "held": ([*look, t.fix(), {**t.read("tests/test_app.py"), "mark": "held", "sleep": 12}, {"text": "**ATLAS** | \U0001f50d research | the test comes first"}], agent),
        "loop": ([*look, {"text": "**ATLAS** | \U0001f50d research | the subtraction is the cause"}, *look, {**t.bash("grep -rn 'add(' ."), "mark": "loop", "sleep": 12}, {"text": "**ATLAS** | \U0001f50d research | one caller"}], agent),
        "failed": ([*look, todos(1), {"http": 400, "error": "The request is too large for this model", "mark": "failed"}], agent),
        "long": ([*look, todos(1), {"text": f"**ATLAS** | \U0001f50d research | how totals are made\n\n{pages}", "mark": "long"}], agent),
    }


def run(a, scene, size):
    made, root = [], ""
    base = os.path.join(os.path.expanduser("~"), ".cache")
    os.makedirs(base, exist_ok=True)
    import tempfile
    root = tempfile.mkdtemp(prefix="mods-", dir=base)  # not under /tmp: Atlas arms no gate in a scratch folder
    screen = None
    try:
        sid = str(uuid.uuid4())
        proj = project(root, history=scene != "fresh")
        steps, agent = scenes(capture.Tools("pi", os.path.join(a.repo, "plugins", "atlas"), sid))[scene]
        model = capture.Model(steps, agent)
        model.proj = proj
        if a.optimize_fails:
            model.optimized = {"http": 529, "error": "Overloaded", "sleep": 1}
        kept = os.path.join(root, "agent")
        os.path.isdir(kept) and os.rename(kept, kept + ".kept")
        argv, env = capture.launch(a, root, proj, model, sid)
        if os.path.isdir(kept + ".kept"):
            shutil.move(os.path.join(kept + ".kept", "sessions"), os.path.join(kept, "sessions"))
        spec = {"id": MODEL, "name": "Lab Large", "reasoning": True, "contextWindow": 200000, "maxTokens": 4096, "cost": {"input": 3, "output": 15, "cacheRead": 0.3, "cacheWrite": 3.75}}
        with open(os.path.join(kept, "models.json"), "w", encoding="utf-8") as f:  # this kind of API carries the 5h and 7d figures
            json.dump({"providers": {"lab": {"baseUrl": model.url, "api": "anthropic-messages", "apiKey": "lab-fake-key", "models": [spec]}}}, f)
        with open(os.path.join(kept, "settings.json"), encoding="utf-8") as f:
            settings = {k: v for k, v in json.load(f).items() if k != "theme"}  # Pi's default: the terminal's colours
        settings.update(s.split("=", 1) for s in a.setting)
        with open(os.path.join(kept, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(settings, f)
        # what a person's terminal hands to Pi, not what the shell that started this rig has
        env["PATH"] = os.pathsep.join([os.path.dirname(a.bin), "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
        env.update(dict(e.split("=", 1) for e in a.env))
        screen = Ghostty(a, a.out, size, argv, env, proj)
        time.sleep(3)
        screen.still()
        if steps:
            screen.say(f"/atlas-loop --until '{TEST}' fix add() in app.py" if scene == "loop" else "voucher totals are off by a cent, and refunds may be too: " + GOAL.split(":")[0])
            for name in {"work": ["work", "done"], "busy": ["busy-failed", "busy", "busy-done"]}.get(scene, [scene]):
                if not model.wait(name, 120):
                    print(f"{scene}: never reached {name}", file=sys.stderr)
                if name in ("work", "agents", "held", "loop", "busy", "busy-failed"):
                    time.sleep({"agents": 9, "busy-failed": 2}.get(name, 4))
                else:
                    screen.still(60)
                made.append(screen.shot(name))
        else:
            made.append(screen.shot(scene))
        for n, step in enumerate(a.then):
            if not screen.step(step):
                print(f"{scene}: nothing to do for {step!r}", file=sys.stderr)
                continue
            time.sleep(1.2)
            made.append(screen.shot(f"{scene}-{n + 1}-{re.sub(r'[^a-z0-9]+', '-', step.lower()).strip('-')}"))
        frames = sorted(screen.read().get("frames", []))
        if frames:
            print(f"{scene} {size}: {len(frames)} frames, median {frames[len(frames) // 2]:.1f} ms, p95 {frames[int(len(frames) * 0.95)]:.1f} ms, longest {frames[-1]:.1f} ms")
        return made
    finally:
        if screen:
            screen.close()
        if a.keep:
            print(root)
        else:
            shutil.rmtree(root, ignore_errors=True)


def main():
    ap = capture.parser(__doc__)
    for action in ap._actions:
        if action.dest == "harness":
            action.required, action.default = False, "pi"
    ap.add_argument("--then", action="append", default=[])
    ap.add_argument("--root", default="", help="chroot that holds Ghostty, Xvfb, openbox, xdotool and ImageMagick")
    ap.add_argument("--font", type=float, default=15)
    ap.add_argument("--ghostty", action="append", default=[], help="a line of Ghostty configuration")
    ap.add_argument("--setting", action="append", default=[], help="a setting of Pi, e.g. tuiMode=regular")
    ap.add_argument("--optimize-fails", action="store_true", help="the model answers a click on Optimize with an error")
    ap.add_argument("--tmux", action="store_true", help="run Pi in tmux inside Ghostty")
    a = capture.settle(ap.parse_args())
    from concurrent.futures import ThreadPoolExecutor
    jobs = [(scene, size) for size in a.size or ["150x42"] for scene in a.scene or ["fresh", "rest", "work", "agents", "ask", "unproven", "failed", "long"]]
    with ThreadPoolExecutor(min(a.jobs, 3)) as pool:
        for made in [f.result() for f in [pool.submit(run, a, *job) for job in jobs]]:
            print("\n".join(f"{p}.png" for p in made))


if __name__ == "__main__":
    main()
