#!/usr/bin/env python3
"""Mock frames for round 6: the Atlas band area in a calmer, column-based layout.

Writes terminal mocks (.ansi and .txt, rendered to PNG with ansi2png.py) and a desktop mock PNG drawn with Pillow in a
proportional font, since this container cannot run the desktop app.
usage: mock_r6.py OUT_DIR
"""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
HERE = os.path.dirname(os.path.abspath(__file__))

E = "\x1b["
R = E + "0m"
DIM = E + "38;5;245m"
TXT = E + "38;5;253m"
BOLD = E + "1m" + E + "38;5;255m"
OK = E + "38;5;114m"
BAD = E + "38;5;203m"
PILL = E + "48;5;98m" + E + "1m" + E + "38;5;231m"
CHIP = E + "48;5;238m" + E + "38;5;183m"
CHIP_ON = E + "48;5;183m" + E + "38;5;234m"
RULE = E + "38;5;239m"


def vis(s):
    import re
    return len(re.sub(r"\x1b\[[0-9;]*m", "", s))


def pad(s, n):
    return s + " " * max(0, n - vis(s))


def chip(label, on=False):
    return (CHIP_ON if on else CHIP) + f" {label} " + R


def band(cols, state, chips, right):
    left = f"{PILL} ◆ ATLAS {R} {state}"
    mid = " ".join(chips)
    gap = cols - 5 - vis(left) - vis(mid) - vis(right) - 4
    return " " + left + "  " + mid + " " * max(1, gap) + right + "  " + DIM + "[-]" + R


def columns(cols, items):
    w = (cols - 2) // len(items)
    lab = " " + "".join(pad(DIM + a + R, w) for a, _, _ in items)
    val = " " + "".join(pad(b, w) for _, b, _ in items)
    sub = " " + "".join(pad(DIM + c + R, w) for _, _, c in items)
    return [lab, val, sub]


def frame(name, cols, rows_above, lines):
    body = [""] * rows_above + lines + [RULE + "─" * cols + R, "❯ ", RULE + "─" * cols + R]
    ansi = "\n".join(body) + "\n"
    open(os.path.join(OUT, name + ".ansi"), "w").write(ansi)
    import re
    open(os.path.join(OUT, name + ".txt"), "w").write(re.sub(r"\x1b\[[0-9;]*m", "", ansi))
    subprocess.run([sys.executable, os.path.join(HERE, "ansi2png.py"), os.path.join(OUT, name + ".ansi"),
                    os.path.join(OUT, name + ".png"), "--cols", str(cols)], check=True)


def idle(cols, open_):
    chips = [chip("health ▾" if open_ else "health ▸", open_), chip("gates ›"), chip("status ›")]
    top = band(cols, f"{DIM}◌{R} {TXT}idle{R} {DIM}· up 0:42{R}", chips, "")
    if not open_:
        return [top]
    rule = " " + RULE + "─" * (cols - 7) + R
    cells = columns(cols - 5, [
        ("phase", f"{BOLD}idle{R}", "last run ✓ 0:04"),
        ("gates", f"{OK}✓{R} {BOLD}2 armed{R}", "0 denied"),
        ("tools / min", f"{BOLD}1{R}  {TXT}▁▁▁▅▁▁{R}", "peak 1 · last 60 s"),
        ("hooks p50", f"{BOLD}10 ms{R}", "p95 33 ms · 6 armed"),
        ("context", f"{BOLD}0%{R}", "1k of 1M"),
    ])
    return [top, rule] + cells


def done(cols, open_):
    chips = [chip("health ▾" if open_ else "health ▸", open_), chip("gates ›"), chip("status ›")]
    top = band(cols, f"{OK}✓{R} {TXT}done{R} {DIM}1 of 6 · 0:04{R}", chips, f"{BAD}■ 1 denied{R}")
    if not open_:
        return [top]
    rule = " " + RULE + "─" * (cols - 7) + R
    cells = columns(cols - 5, [
        ("phase", f"{BOLD}done{R}", "research · 0:04"),
        ("gates", f"{BAD}✗{R} {BOLD}1 denied{R}", "header contract"),
        ("tools / min", f"{BOLD}6{R}  {TXT}▁▂▅█▃▁{R}", "peak 6 · last 60 s"),
        ("hooks p50", f"{BOLD}10 ms{R}", "p95 33 ms · 6 armed"),
        ("context", f"{BOLD}6%{R}", "62k of 1M"),
    ])
    return [top, rule] + cells


for cols in (150, 110):
    frame(f"mock-idle-{cols}", cols, 3, idle(cols, False))
    frame(f"mock-idle-open-{cols}", cols, 3, idle(cols, True))
    frame(f"mock-done-open-{cols}", cols, 3, done(cols, True))


# Desktop mock: proportional font, rounded panel, the same facts.
W, H = 1860, 300
img = Image.new("RGB", (W, H), (24, 24, 24))
d = ImageDraw.Draw(img)
f = lambda s, b=False: ImageFont.truetype(
    "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if b else "") + ".ttf", s)
d.rounded_rectangle([70, 20, W - 70, H - 20], radius=18, fill=(38, 38, 38))
x = 100
pill = (168, 140, 245)
d.rounded_rectangle([x, 40, x + d.textlength("◆ ATLAS", font=f(22, True)) + 28, 80], radius=10, fill=pill)
d.text((x + 14, 47), "◆ ATLAS", font=f(22, True), fill=(20, 20, 20))
x += int(d.textlength("◆ ATLAS", font=f(22, True))) + 60
for i, t in enumerate(["status", "health", "gates", "channel"]):
    tw = d.textlength(t, font=f(24))
    if i == 1:
        d.rounded_rectangle([x - 14, 40, x + tw + 14, 80], radius=10, fill=(235, 235, 235))
        d.text((x, 46), t, font=f(24), fill=(20, 20, 20))
    else:
        d.text((x, 46), t, font=f(24), fill=(150, 150, 150))
    x += tw + 48
rx = W - 100
for t in reversed(["Board", "Pane", "Less"]):
    tw = d.textlength(t, font=f(24))
    rx -= tw
    d.text((rx, 46), t, font=f(24), fill=(225, 225, 225))
    rx -= 52
d.line([100, 100, W - 100, 100], fill=(70, 70, 70), width=2)
cols = [("phase", "done", "1 of 6 steps · 0:04", None), ("gates", "1 denied", "header contract", (240, 110, 110)),
        ("tools / min", "6", "peak 6 · last 60 s", None), ("hooks p50", "10 ms", "p95 33 ms · 6 armed", None)]
cw = (W - 200) // len(cols)
for i, (lab, val, sub, tone) in enumerate(cols):
    cx = 100 + i * cw
    if i:
        d.line([cx - 24, 125, cx - 24, 235], fill=(70, 70, 70), width=2)
    d.text((cx, 120), lab, font=f(24), fill=(150, 150, 150))
    d.text((cx, 158), val, font=f(34, True), fill=tone or (240, 240, 240))
    d.text((cx, 205), sub, font=f(24), fill=(150, 150, 150))
    if lab == "tools / min":
        for j, h in enumerate([4, 9, 20, 30, 14, 6]):
            bx = cx + cw - 120 + j * 12
            d.rectangle([bx, 190 - h, bx + 7, 190], fill=(168, 140, 245))
img.save(os.path.join(OUT, "mock-desktop.png"))
print("mocks in", OUT)
