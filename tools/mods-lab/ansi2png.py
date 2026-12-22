#!/usr/bin/env python3
"""Render a `tmux capture-pane -e` dump to a PNG with Pillow (no browser needed).

usage: ansi2png.py <in.ansi> <out.png> [--cols N]
Handles SGR colour (16, 256 and truecolor), bold, dim, reverse and wide glyphs well enough for review screenshots.
"""
import argparse
import re
import unicodedata

from PIL import Image, ImageDraw, ImageFont

FG, BG = (205, 214, 244), (17, 17, 27)
BASE16 = [(30, 30, 46), (243, 139, 168), (166, 227, 161), (249, 226, 175), (137, 180, 250), (245, 194, 231),
          (148, 226, 213), (186, 194, 222), (88, 91, 112), (243, 139, 168), (166, 227, 161), (249, 226, 175),
          (137, 180, 250), (245, 194, 231), (148, 226, 213), (205, 214, 244)]
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
SGR = re.compile(r"\x1b\[([0-9;:]*)m")
OTHER = re.compile(r"\x1b\[[0-9;?]*[A-Za-ln-z]|\x1b\][^\x07]*\x07")


def c256(n):
    if n < 16:
        return BASE16[n]
    if n < 232:
        n -= 16
        f = lambda v: 0 if v == 0 else 55 + v * 40
        return f(n // 36), f((n // 6) % 6), f(n % 6)
    v = 8 + (n - 232) * 10
    return v, v, v


def apply(st, codes):
    p = [int(x) if x else 0 for x in re.split("[;:]", codes)] if codes else [0]
    i = 0
    while i < len(p):
        c = p[i]
        if c == 0:
            st.clear()
        elif c == 1:
            st["bold"] = True
        elif c == 2:
            st["dim"] = True
        elif c == 7:
            st["rev"] = True
        elif c in (22,):
            st.pop("bold", None), st.pop("dim", None)
        elif c == 27:
            st.pop("rev", None)
        elif 30 <= c <= 37 or 90 <= c <= 97:
            st["fg"] = BASE16[c - 30 if c < 90 else c - 82]
        elif 40 <= c <= 47 or 100 <= c <= 107:
            st["bg"] = BASE16[c - 40 if c < 100 else c - 92]
        elif c == 39:
            st.pop("fg", None)
        elif c == 49:
            st.pop("bg", None)
        elif c in (38, 48) and i + 1 < len(p):
            key = "fg" if c == 38 else "bg"
            if p[i + 1] == 5 and i + 2 < len(p):
                st[key] = c256(p[i + 2])
                i += 2
            elif p[i + 1] == 2 and i + 4 < len(p):
                st[key] = tuple(p[i + 2:i + 5])
                i += 4
        i += 1


def width(ch):
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--cols", type=int, default=150)
    a = ap.parse_args()
    lines = open(a.src, encoding="utf-8", errors="replace").read().rstrip("\n").split("\n")
    size = 15
    font, bold = (ImageFont.truetype(f, size) for f in FONTS)
    cw = int(font.getlength("M"))
    ch = int(size * 1.25)
    img = Image.new("RGB", (cw * a.cols + 16, ch * len(lines) + 16), BG)
    d = ImageDraw.Draw(img)
    st = {}
    for r, line in enumerate(lines):
        line = OTHER.sub("", line)
        col, pos = 0, 0
        parts = []
        for m in SGR.finditer(line):
            parts.append((line[pos:m.start()], None))
            parts.append((None, m.group(1)))
            pos = m.end()
        parts.append((line[pos:], None))
        for text, code in parts:
            if code is not None:
                apply(st, code)
                continue
            for c in text:
                w = width(c)
                fg, bg = st.get("fg", FG), st.get("bg")
                if st.get("rev"):
                    fg, bg = bg or BG, fg
                if st.get("dim"):
                    fg = tuple(int(v * 0.6 + b * 0.4) for v, b in zip(fg, BG))
                x, y = 8 + col * cw, 8 + r * ch
                if bg:
                    d.rectangle([x, y, x + cw * w - 1, y + ch - 1], fill=bg)
                if c != " ":
                    d.text((x, y + 1), c, font=bold if st.get("bold") else font, fill=fg)
                col += w
    img.save(a.dst)


if __name__ == "__main__":
    main()
