#!/usr/bin/env python3
"""Capture the Atlas mods from a real Claude Code session, idle, working and done, plus clicks.

Claude Code runs in tmux with an emptied environment, a throwaway HOME and the local stand-in API (fake_api.py), so
it works in a container that is not signed in. Frames are `tmux capture-pane -e` dumps (.ansi) plus plain text (.txt).

usage:
  capture.py --plugin-dir DIR --out OUT --cols N [--rows 45] [--project DIR] [--prompt TEXT]...
             [--idle-secs 12] [--work-secs 20] [--click LABEL]... [--keep-home DIR]

--project reuses a folder as the session's working folder (a second run there sees the first run's history).
--click LABEL clicks the first cell whose text matches LABEL after the last prompt finishes, then captures a frame
c-<n>-<label>; a label may be `row:col` to click a fixed cell.
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "sk-ant-api03-" + "fake" * 8 + "0" * 10


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def tmux(*a, check=True):
    return subprocess.run(["tmux", *a], check=check, capture_output=True, text=True)


def grab(sess, out, name):
    ansi = tmux("capture-pane", "-t", sess, "-e", "-p").stdout
    txt = tmux("capture-pane", "-t", sess, "-p").stdout
    open(os.path.join(out, name + ".ansi"), "w").write(ansi)
    open(os.path.join(out, name + ".txt"), "w").write(txt)
    return txt


def find_cell(txt, label):
    m = re.fullmatch(r"(\d+):(\d+)", label)
    if m:
        return int(m.group(1)), int(m.group(2))
    for r, line in enumerate(txt.splitlines()):
        c = line.find(label)
        if c >= 0:
            return r, c + len(label) // 2
    return None


def click(sess, row, col):
    # SGR mouse press and release, 1-based coordinates, typed into the pane as the terminal would send them.
    for seq in (f"\x1b[<0;{col + 1};{row + 1}M", f"\x1b[<0;{col + 1};{row + 1}m"):
        tmux("send-keys", "-t", sess, "-l", seq)
        time.sleep(0.05)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plugin-dir", action="append", required=True, help="repeat to load several plugins")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cols", type=int, required=True)
    ap.add_argument("--rows", type=int, default=45)
    ap.add_argument("--project")
    ap.add_argument("--prompt", action="append", default=[])
    ap.add_argument("--idle-secs", type=float, default=12)
    ap.add_argument("--work-secs", type=float, default=20)
    ap.add_argument("--click", action="append", default=[])
    ap.add_argument("--home")
    a = ap.parse_args()

    os.makedirs(a.out, exist_ok=True)
    proj = a.project or tempfile.mkdtemp(prefix="modsproj-")
    if not os.path.exists(os.path.join(proj, ".git")):
        os.makedirs(os.path.join(proj, "src"), exist_ok=True)
        os.makedirs(os.path.join(proj, "tests"), exist_ok=True)
        open(os.path.join(proj, "README.md"), "w").write("# Demo\n")
        subprocess.run(["git", "init", "-q", proj], check=True)
    home = a.home or tempfile.mkdtemp(prefix="modshome-")
    cfg = os.path.join(home, ".claude.json")
    state = json.load(open(cfg)) if os.path.exists(cfg) else {}
    state.update({"hasCompletedOnboarding": True, "theme": "dark", "autoUpdates": False,
                  "customApiKeyResponses": {"approved": [KEY[-20:]], "rejected": []}})
    state.setdefault("projects", {})[os.path.realpath(proj)] = {
        "hasTrustDialogAccepted": True, "hasCompletedProjectOnboarding": True}
    json.dump(state, open(cfg, "w"))

    port = free_port()
    api = subprocess.Popen([sys.executable, os.path.join(HERE, "fake_api.py"), str(port)],
                           stdout=subprocess.DEVNULL, stderr=open(os.path.join(a.out, "api.log"), "w"))
    sess = f"mods{port}"
    env = (f"env -i PATH={os.environ['PATH']} HOME={home} TERM=xterm-256color COLORTERM=truecolor "
           f"ANTHROPIC_API_KEY={KEY} ANTHROPIC_BASE_URL=http://127.0.0.1:{port} DISABLE_AUTOUPDATER=1 "
           f"ATLAS_ANALYTICS=off DO_NOT_TRACK=1")
    plugins = " ".join(f"--plugin-dir {d}" for d in a.plugin_dir)
    cmd = f"cd {proj} && {env} claude {plugins} --allowedTools 'Bash(ls:*)'"
    try:
        time.sleep(0.5)
        tmux("new-session", "-d", "-s", sess, "-x", str(a.cols), "-y", str(a.rows), cmd)
        time.sleep(a.idle_secs)
        for i in range(3):
            grab(sess, a.out, f"idle-{i}")
            time.sleep(1)
        n = 0
        for prompt in a.prompt:
            tmux("send-keys", "-t", sess, "-l", prompt)
            time.sleep(0.3)
            tmux("send-keys", "-t", sess, "Enter")
            t0 = time.time()
            while time.time() - t0 < a.work_secs:
                time.sleep(0.5)
                grab(sess, a.out, f"work-{n:02d}")
                n += 1
        if a.prompt:
            grab(sess, a.out, "done")
        for i, label in enumerate(a.click):
            txt = tmux("capture-pane", "-t", sess, "-p").stdout
            cell = find_cell(txt, label)
            slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-") or "cell"
            if cell is None:
                open(os.path.join(a.out, f"c-{i}-{slug}.missing"), "w").write(label + "\n")
                continue
            click(sess, *cell)
            time.sleep(1.5)
            grab(sess, a.out, f"c-{i}-{slug}")
    finally:
        tmux("kill-session", "-t", sess, check=False)
        api.terminate()
        if not a.home:
            shutil.rmtree(home, ignore_errors=True)
    print(f"frames in {a.out} (project {proj})")


if __name__ == "__main__":
    main()
