#!/usr/bin/env python3
"""Render a `tmux capture-pane -e` dump to a PNG with Pillow (no browser needed).

usage: ansi2png.py <in.ansi> <out.png> [--cols N] [--light] [--scale 2]
Handles SGR colour (16, 256 and truecolor), bold, dim, underline, reverse and wide glyphs well enough for review
screenshots. Box, block and braille cells are drawn as shapes, edge to edge, as terminals draw them.
"""
import argparse
import os
import re
import unicodedata

from PIL import Image, ImageDraw, ImageFont

DARK = ((205, 214, 244), (17, 17, 27))
LIGHT = ((51, 54, 74), (250, 250, 252))
FG, BG = DARK
BASE16 = [(30, 30, 46), (243, 139, 168), (166, 227, 161), (249, 226, 175), (137, 180, 250), (245, 194, 231),
          (148, 226, 213), (186, 194, 222), (88, 91, 112), (243, 139, 168), (166, 227, 161), (249, 226, 175),
          (137, 180, 250), (245, 194, 231), (148, 226, 213), (205, 214, 244)]
LIGHT16 = [(92, 95, 119), (210, 15, 57), (64, 160, 43), (223, 142, 29), (30, 102, 245), (234, 118, 203),
           (23, 146, 153), (110, 114, 135), (108, 111, 133), (210, 15, 57), (64, 160, 43), (223, 142, 29),
           (30, 102, 245), (234, 118, 203), (23, 146, 153), (76, 79, 105)]
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
EMOJI = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"  # bitmaps of one size, 109
SGR = re.compile(r"\x1b\[([0-9;:]*)m")
OTHER = re.compile(r"\x1b\[[0-9;?]*[A-Za-ln-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|[\ufe00-\ufe0f]")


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
        elif c == 4:
            st["under"] = True
        elif c == 24:
            st.pop("under", None)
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


# Which of (left, right, up, down) a box-drawing cell joins; the heavy ones are drawn thicker.
BOX = {"─": "lr", "━": "LR", "│": "ud", "┃": "UD", "╭": "rd", "╮": "ld", "╰": "ru", "╯": "lu", "┌": "rd", "┐": "ld",
       "└": "ru", "┘": "lu", "├": "udr", "┤": "udl", "┬": "lrd", "┴": "lru", "┼": "lrud", "╌": "lr", "╴": "l", "╶": "r"}
DOTS = [(0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (0, 3), (1, 3)]


def shape(d, ch, x, y, w, h, fill, s):
    """Draw a box, block or braille cell; False when `ch` is an ordinary glyph."""
    if ch in BOX:
        mx, my = x + w / 2, y + h / 2
        t = s * (1.0 if BOX[ch].isupper() else 0.5)
        for side in BOX[ch].lower():
            box = {"l": (x, my - t, mx + t, my + t), "r": (mx - t, my - t, x + w, my + t),
                   "u": (mx - t, y, mx + t, my + t), "d": (mx - t, my - t, mx + t, y + h)}[side]
            d.rectangle(box, fill=fill)
        return True
    o = ord(ch)
    if 0x2581 <= o <= 0x2588:
        d.rectangle((x, y + h * (1 - (o - 0x2580) / 8), x + w, y + h), fill=fill)
        return True
    if ch in "▌▐▀":
        d.rectangle({"▌": (x, y, x + w / 2, y + h), "▐": (x + w / 2, y, x + w, y + h), "▀": (x, y, x + w, y + h / 2)}[ch], fill=fill)
        return True
    if 0x2800 <= o <= 0x28FF:
        r = w * 0.13
        for i, (cx, cy) in enumerate(DOTS):
            if (o - 0x2800) >> i & 1:
                px, py = x + w * (0.3 + 0.4 * cx), y + h * (0.2 + 0.2 * cy)
                d.ellipse((px - r, py - r, px + r, py + r), fill=fill)
        return True
    return False


def main():
    global FG, BG
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--cols", type=int, default=150)
    ap.add_argument("--light", action="store_true")
    ap.add_argument("--scale", type=float, default=1)
    a = ap.parse_args()
    FG, BG = LIGHT if a.light else DARK
    if a.light:
        BASE16[:] = LIGHT16
    lines = open(a.src, encoding="utf-8", errors="replace").read().rstrip("\n").split("\n")
    size = round(15 * a.scale)
    font, bold = (ImageFont.truetype(f, size) for f in FONTS)
    emoji = ImageFont.truetype(EMOJI, 109) if os.path.exists(EMOJI) else None
    cw = round(font.getlength("M"))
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
                if w == 2 and emoji and emoji.getmask(c, mode="RGBA").getbbox():
                    pic = Image.new("RGBA", (136, 128))
                    ImageDraw.Draw(pic).text((0, 0), c, font=emoji, embedded_color=True)
                    pic = pic.resize((cw * 2, round(cw * 2 * 128 / 136)))
                    img.paste(pic, (x, y + (ch - pic.height) // 2), pic)
                elif not (c == " " or "\ue000" <= c <= "\uf8ff" or c >= "\U000f0000") and not shape(d, c, x, y, cw, ch, fg, a.scale):
                    d.text((x, y + 1), c, font=bold if st.get("bold") else font, fill=fg)
                if st.get("under"):
                    d.line((x, y + ch - 2, x + cw * w, y + ch - 2), fill=fg)
                col += w
    img.save(a.dst)


if __name__ == "__main__":
    main()
