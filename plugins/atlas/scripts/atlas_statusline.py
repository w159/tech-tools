#!/usr/bin/env python3
"""Claude Code statusLine renderer that mirrors the omp usage statusline look.

Reads the statusLine JSON on stdin, prints the grid. Layout, colors, bars and
config keys follow ~/.omp/agent/extensions/usage-statusline.ts so one config
file (~/.omp/agent/usage-statusline.json) restyles both harnesses.

  atlas_statusline.py                render from stdin
  atlas_statusline.py install        point settings.json statusLine at this script
  atlas_statusline.py uninstall      restore the previous statusLine (or remove)
Flags: --width N, --settings PATH, --home PATH.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import atlas_paths  # noqa: E402

R = "\x1b[0m"
CYAN = "\x1b[1;36m"
MAGENTA = "\x1b[1;35m"
GREEN = "\x1b[1;32m"
YELLOW = "\x1b[1;33m"
RED = "\x1b[1;31m"
DIM = "\x1b[1;90m"
BOLD = "\x1b[1m"
BLUE = "\x1b[1;34m"
WHITE = "\x1b[1;37m"
SOFT = "\x1b[37m"
MONEY = "\x1b[35m"
TRACK = "\x1b[38;5;238m"
HEAT = [(80, 250, 123), (241, 250, 140), (255, 184, 108), (255, 85, 85)]
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
ANSI_SPLIT = re.compile(r"(\x1b\[[0-9;]*m)")

DEFAULTS = dict(
    glyphGap=2,
    lineGap=4,
    colGap=2,
    blankLine=True,
    spacerPipe=False,
    line1Mode="cwd-activity-model",
    showEffort=True,
    line1Pipe=False,
    cwdWidth=24,
    modelWidth=28,
    mCtx=True,
    m5h=True,
    m7d=True,
    barCells=14,
    barStyle="lower",
    heat=True,
    detailW=16,
    showRight=True,
    provRows=3,
    showCache=True,
    nameW=10,
    extraW=15,
    iconStyle="emoji",
)
BAR_STYLES = {
    "lower": ("▅", "▁"),
    "full": ("█", "░"),
    "seg": ("▰", "▱"),
    "line": ("━", "─"),
}
TEXT_ICONS = dict(
    dir="d", model="m", ctx="c", h5="5", d7="7", cost="$", prov="p", ready="~", time="t"
)
EMOJI_ICONS = dict(
    dir="📁",
    model="👾",
    ctx="📚",
    h5="⏳",
    d7="📅",
    cost="💰",
    prov="🔌",
    ready="🌱",
    time="⏱",
)
LINE1_MODES = ("cwd-activity-model", "cwd-activity", "activity-model", "cwd-model")

# ---------- width helpers ----------


def cw(ch):
    if unicodedata.category(ch) in ("Cf", "Mn") or ch == "​":
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def vw(s):
    return sum(cw(c) for c in ANSI_RE.sub("", s))


def pad_end(s, w):
    return s + " " * max(0, w - vw(s))


def pad_start(s, w):
    return " " * max(0, w - vw(s)) + s


def clip(s, w):
    """Truncate to w cells with an ellipsis; ANSI sequences cost nothing."""
    if vw(s) <= w:
        return s
    out, used = "", 0
    for part in ANSI_SPLIT.split(s):
        if ANSI_RE.fullmatch(part):
            out += part
            continue
        for ch in part:
            if used + cw(ch) > w - 1:
                return out + "…" + (R if "\x1b" in out else "")
            out += ch
            used += cw(ch)
    return out


# ---------- formatters ----------


def fmt_tokens(t):
    t = int(t)
    if t >= 1_000_000:
        return "%.1fM" % (t // 100_000 / 10)
    if t >= 1_000:
        return "%.1fk" % (t // 100 / 10)
    return str(t)


def fmt_size(s):
    s = int(s)
    if s >= 1_000_000:
        return "%dM" % (s // 1_000_000)
    if s >= 1_000:
        return "%dk" % (s // 1_000)
    return str(s)


def fmt_cost(c):
    if c >= 100:
        return "$%d" % int(c)
    if c >= 0.01:
        return "$%.2f" % c
    return "$0.00" if c == 0 else "<$0.01"


def fmt_duration(ms):
    s = int(ms // 1000)
    if s >= 86400:
        return "%dd%dh" % (s // 86400, s % 86400 // 3600)
    if s >= 3600:
        return "%dh%dm" % (s // 3600, s % 3600 // 60)
    return "%dm%02ds" % (s // 60, s % 60)


def time_left(resets_ms, allow_days):
    if not resets_ms:
        return ""
    s = max(0, int((resets_ms - time.time() * 1000) // 1000))
    if s == 0:
        return ""
    if s >= 86400 and allow_days:
        return "%dd%dh" % (s // 86400, s % 86400 // 3600)
    m = s // 60
    return "%dh%dm" % (m // 60, m % 60) if m >= 60 else "%dm" % m


def short_model(mid):
    return re.sub(r"-\d{8}$", "", mid.split("/")[-1])


def pct_color(p):
    return GREEN if p <= 50 else YELLOW if p <= 75 else RED


def ctx_color(p):
    return GREEN if p <= 60 else YELLOW if p <= 85 else RED


def heat_color(f):
    x = min(0.9999, max(0.0, f)) * (len(HEAT) - 1)
    i = int(x)
    t = x - i
    r, g, b = (round(a + (HEAT[i + 1][k] - a) * t) for k, a in enumerate(HEAT[i]))
    return "\x1b[38;2;%d;%d;%dm" % (r, g, b)


# ---------- config ----------


def load_cfg() -> dict[str, Any]:
    path = os.environ.get("ATLAS_STATUSLINE_CONFIG") or os.path.expanduser(
        "~/.omp/agent/usage-statusline.json"
    )
    raw = {}
    try:
        with open(path, encoding="utf-8") as f:
            parsed = json.load(f)
        raw = parsed.get("widget", parsed) if isinstance(parsed, dict) else {}
        if not isinstance(raw, dict):
            raw = {}
    except Exception:
        raw = {}
    d = DEFAULTS

    def num(k, lo, hi):
        v = raw.get(k)
        if (
            not isinstance(v, (int, float))
            or isinstance(v, bool)
            or v != v
            or abs(v) == float("inf")
        ):
            return d[k]
        return min(hi, max(lo, int(v + 0.5)))

    def b(k):
        return raw[k] if isinstance(raw.get(k), bool) else d[k]

    def one(k, opts):
        return raw[k] if raw.get(k) in opts else d[k]

    return dict(
        glyphGap=num("glyphGap", 1, 4),
        lineGap=num("lineGap", 1, 8),
        colGap=num("colGap", 1, 4),
        blankLine=b("blankLine"),
        spacerPipe=b("spacerPipe"),
        line1Mode=one("line1Mode", LINE1_MODES),
        showEffort=b("showEffort"),
        line1Pipe=b("line1Pipe"),
        cwdWidth=num("cwdWidth", 8, 40),
        modelWidth=num("modelWidth", 10, 40),
        mCtx=b("mCtx"),
        m5h=b("m5h"),
        m7d=b("m7d"),
        barCells=num("barCells", 4, 24),
        barStyle=one("barStyle", tuple(BAR_STYLES)),
        heat=b("heat"),
        detailW=num("detailW", 8, 24),
        showRight=b("showRight"),
        provRows=num("provRows", 0, 4),
        showCache=b("showCache"),
        nameW=num("nameW", 6, 18),
        extraW=num("extraW", 8, 24),
        iconStyle=one("iconStyle", ("emoji", "text")),
    )


# ---------- fallow ----------


FALLOW_CACHE_S = 300
FALLOW_LOCK_S = 15  # no second refresh is spawned while one may still be running


def _fallow_cache(home, cwd):
    key = hashlib.sha256(cwd.encode("utf-8", "replace")).hexdigest()[:12]
    return os.path.join(home, ".atlas", "statusline-fallow-%s.cache" % key)


def fallow_line(cwd, home):
    """Cached `fallow impact statusline` first line for cwd; never raises, never blocks.

    The render path only reads the per-cwd cache file. When it is missing or
    stale a detached `--refresh-fallow` child rewrites it; the segment shows up
    on a later tick (a stale line keeps showing until the refresh lands).
    """
    try:
        if not cwd or not shutil.which("fallow"):
            return ""
        cache = _fallow_cache(home, cwd)
        line, fresh = "", False
        try:
            with open(cache, encoding="utf-8") as f:
                c = json.load(f)
            line = str(c.get("line", ""))
            fresh = time.time() - float(c.get("at", 0)) < FALLOW_CACHE_S
        except Exception:
            pass
        if not fresh:
            _spawn_fallow_refresh(cwd, home, cache)
        return line
    except Exception:
        return ""


def _spawn_fallow_refresh(cwd, home, cache):
    try:
        lock = cache + ".lock"
        try:
            if time.time() - os.path.getmtime(lock) < FALLOW_LOCK_S:
                return
        except OSError:
            pass
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(lock, "w", encoding="utf-8"):
            pass
        subprocess.Popen(
            [
                sys.executable,
                os.path.abspath(__file__),
                "--refresh-fallow",
                cwd,
                "--home",
                home,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        pass


def refresh_fallow(cwd, home):
    """Background half of fallow_line: run fallow (<= 5 s) and write the per-cwd cache."""
    line = ""
    try:
        out = subprocess.run(
            ["fallow", "--root", cwd, "impact", "statusline"],
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout
        first = (out.splitlines() or [""])[0].strip()
        line = first if first.startswith("fallow impact") else ""
    except Exception:
        line = ""
    cache = _fallow_cache(home, cwd)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, "w", encoding="utf-8") as f:
        json.dump({"cwd": cwd, "at": time.time(), "line": line}, f)


# ---------- HUD row budget ----------

HUD_STATE_FILE = os.path.join(".atlas", ".run", "hud-state.json")
ROWS_FILE = os.path.join(".atlas", ".run", "statusline-rows.json")
HUD_FRESH_S = 15
# No refreshInterval: a timed refresh costs a python start per open session per tick even at rest. The numbers
# change on assistant messages, which Claude Code refreshes on; a compact switch lands on the next one.


def _hud_root(cwd):
    """Project root the hooks and the mod write .atlas under (atlas_paths.project_root:
    nearest .git first, else nearest .atlas), not the nearest ancestor holding a stray .atlas."""
    return atlas_paths.project_root(str(cwd))


def write_rows(cwd, rows, full_rows, now=None, billing=None):
    """Publishes {ts, rows, fullRows} to .atlas/.run/statusline-rows.json so the mod can size
    its starved decision against the rows the FULL grid would take from the same slot. Atomic,
    fail soft, silent."""
    try:
        if not cwd:
            return
        root = _hud_root(cwd)
        if not os.path.isdir(os.path.join(root, ".atlas", ".run")):
            return
        path = os.path.join(root, ROWS_FILE)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        ts = int((time.time() if now is None else now) * 1000)
        with open(tmp, "w", encoding="utf-8") as f:
            doc: dict[str, Any] = {
                "ts": ts,
                "rows": int(rows),
                "fullRows": int(full_rows),
            }
            # billing: the mod shows the host's dollar estimate only for "api" (a
            # per-token bill); a plan login is not charged per token.
            if billing in ("plan", "api"):
                doc["billing"] = billing
            json.dump(doc, f)
        os.replace(tmp, path)
    except Exception:
        pass


def hud_starved(cwd, now=None):
    """True when the mod's hud-state.json (fresher than 15 s) says the HUD above the
    prompt could not get its wanted rows even with this line at full height, so this line
    must shrink to one row. Uses the published `starved` flag (older mods: shown < wanted).
    False when missing, stale, malformed or not starved."""
    try:
        if not cwd:
            return False
        root = _hud_root(cwd)
        with open(os.path.join(root, HUD_STATE_FILE), encoding="utf-8") as f:
            doc = json.load(f)
        ts, wanted, shown = doc.get("ts"), doc.get("wanted"), doc.get("shown")
        for v in (ts, wanted, shown):
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                return False
        now_ms = (time.time() if now is None else now) * 1000
        if not (0 <= now_ms - ts < HUD_FRESH_S * 1000):
            return False
        flag = doc.get("starved")
        if isinstance(flag, bool):
            return flag
        return shown < wanted
    except Exception:
        return False


# ---------- render ----------


def fullscreen_active(cwd, home, env=None):
    """True when Claude Code runs the fullscreen renderer (settings "tui" or CLAUDE_CODE_NO_FLICKER;
    mirrors doctor_display_checks._renderer_state). There the status line shares half the screen
    with the TODO tree and prompt, so a tall grid is cut after its first rows."""
    env = os.environ if env is None else env
    if env.get("CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN") or str(env.get("CLAUDE_CODE_NO_FLICKER", "")).strip() == "0":
        return False
    if str(env.get("CLAUDE_CODE_NO_FLICKER", "")).strip() == "1":
        return True
    paths = [os.path.join(home, ".claude", "settings.json")]
    try:
        root = _hud_root(cwd)
        paths += [os.path.join(root, ".claude", n) for n in ("settings.json", "settings.local.json")]
    except Exception:
        pass
    val = None
    for fp in paths:  # low to high precedence
        try:
            with open(fp, encoding="utf-8") as f:
                v = json.load(f).get("tui")
            val = v if isinstance(v, str) else val
        except Exception:
            pass
    return val == "fullscreen"


def num_of(v, d=0):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else d


def render(data, width, home):
    cfg = load_cfg()
    text = cfg["iconStyle"] == "text"
    ic = TEXT_ICONS if text else EMOJI_ICONS
    icon_w = 1 if text else 2
    gap = " " * cfg["glyphGap"]
    cells = cfg["barCells"]
    fill, trk = BAR_STYLES[cfg["barStyle"]]
    detail_w = cfg["detailW"]
    meter_w = icon_w + len(gap) + 3 + 1 + 4 + 1 + cells + 2 + detail_w
    pad = " " * cfg["colGap"]
    col_gap = "%s%s│%s%s" % (pad, DIM, R, pad)
    hsep = "  %s·%s  " % (DIM, R)
    hsep_tight = " %s·%s " % (DIM, R)

    def bar(p):
        if p is None:
            return "%s%s%s" % (TRACK, trk * cells, R)
        p = max(0, min(100, p))
        n = max(1, round(p / 100 * cells)) if p > 0 else 0
        s = "".join(
            (heat_color(i / (cells - 1)) if cfg["heat"] else pct_color(p)) + fill
            for i in range(n)
        )
        return "%s%s%s%s" % (s, TRACK, trk * (cells - n), R)

    def meter(icon, label, pct, detail, color_for=pct_color):
        if pct is None:
            head = "%s%s%s%s%s%s " % (
                BOLD,
                CYAN,
                icon,
                R,
                gap,
                DIM + label.ljust(3) + R,
            )
            return pad_end(
                "%s%s%s%s %s  %s%s%s"
                % (head, DIM, "--%".rjust(4), R, bar(None), DIM, detail, R),
                meter_w,
            )
        p = max(0, min(100, round(pct)))
        col = color_for(p)
        head = "%s%s%s%s%s%s%s%s " % (BOLD, col, icon, R, gap, DIM, label.ljust(3), R)
        return pad_end(
            "%s%s%s%s%s %s  %s%s%s"
            % (
                head,
                BOLD,
                col,
                ("%d%%" % p).rjust(4),
                R,
                bar(p),
                DIM,
                clip(detail, detail_w),
                R,
            ),
            meter_w,
        )

    model_d = data.get("model") if isinstance(data.get("model"), dict) else {}
    ws = data.get("workspace") if isinstance(data.get("workspace"), dict) else {}
    cost_d = data.get("cost") if isinstance(data.get("cost"), dict) else {}
    cwd_d = (
        data.get("context_window")
        if isinstance(data.get("context_window"), dict)
        else {}
    )
    rl = data.get("rate_limits") if isinstance(data.get("rate_limits"), dict) else None
    eff = data.get("effort") if isinstance(data.get("effort"), dict) else {}

    cwd = ws.get("current_dir") or data.get("cwd") or os.getcwd()
    project = [p for p in str(cwd).split("/") if p][-1:] or [str(cwd)]
    project = project[0]
    model = model_d.get("display_name") or model_d.get("id") or "unknown"
    effort = eff.get("level") if cfg["showEffort"] else None

    # real width logic, mirrors the TS
    real = width
    term_cols = max(60, real - 2)
    row_cols = min(term_cols, real - 1)

    dur = num_of(cost_d.get("total_duration_ms"))
    if dur > 0:
        segs = ["%s%s%s %s%s" % (BOLD, GREEN, ic["time"], fmt_duration(dur), R)]
        a, r = (
            int(num_of(cost_d.get("total_lines_added"))),
            int(num_of(cost_d.get("total_lines_removed"))),
        )
        if a or r:
            segs.append("%s+%d/-%d lines%s" % (DIM, a, r, R))
    else:
        segs = ["%s%s%sready%s" % (ic["ready"], gap, DIM, R)]

    first_left_w = meter_w + vw(col_gap)
    cwd_part = "%s%s%s%s%s   " % (
        CYAN,
        ic["dir"],
        gap,
        clip(project, cfg["cwdWidth"]),
        R,
    )
    model_part = "%s%s%s%s%s" % (
        BLUE,
        ic["model"],
        gap,
        clip(model, cfg["modelWidth"]),
        R,
    )
    if effort:
        model_part += "%s%s%s%s" % (hsep, SOFT, effort, R)
    line_gap = " " * cfg["lineGap"]
    budget = (
        max(0, first_left_w - vw(cwd_part))
        if cfg["line1Pipe"]
        else max(0, row_cols - vw(cwd_part) - len(line_gap) - vw(model_part))
    )
    while len(segs) > 1 and vw(hsep_tight.join(segs)) > budget:
        segs.pop()
    work = hsep_tight.join(segs)
    mode = cfg["line1Mode"]
    if mode == "cwd-activity":
        first = cwd_part + work
    elif mode == "activity-model":
        first = work + line_gap + model_part
    elif mode == "cwd-model":
        first = cwd_part.rstrip() + line_gap + model_part
    elif cfg["line1Pipe"]:
        first = pad_end(cwd_part + work, meter_w) + col_gap + model_part
    else:
        first = cwd_part + work + line_gap + model_part
    if vw(first) > row_cols and first.endswith(model_part):
        first = first[: len(first) - len(model_part)].rstrip()

    # ctx
    size = int(num_of(cwd_d.get("context_window_size")))
    cu = (
        cwd_d.get("current_usage")
        if isinstance(cwd_d.get("current_usage"), dict)
        else None
    )
    ctx_m = None
    ctx_pct = 0
    if cu is not None and size > 0:
        toks = sum(
            num_of(cu.get(k))
            for k in (
                "input_tokens",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
            )
        )
        ctx_pct = int(round(toks / size * 100))
        ctx_m = meter(
            ic["ctx"],
            "ctx",
            toks / size * 100,
            "%s / %s" % (fmt_tokens(toks), fmt_size(size)),
            ctx_color,
        )
    elif isinstance(cwd_d.get("used_percentage"), (int, float)):
        up = cwd_d["used_percentage"]
        ctx_pct = int(round(up))
        det = (
            "%s / %s" % (fmt_tokens(up / 100 * size), fmt_size(size))
            if size > 0
            else ""
        )
        ctx_m = meter(ic["ctx"], "ctx", up, det, ctx_color)
    else:
        ctx_m = meter(
            ic["ctx"], "ctx", None, "0 / %s" % fmt_size(size) if size > 0 else ""
        )

    def win(key, icon, label, days):
        w = rl.get(key) if rl and isinstance(rl.get(key), dict) else None
        if not w or not isinstance(w.get("used_percentage"), (int, float)):
            return meter(icon, label, None, "")
        left = time_left(num_of(w.get("resets_at")) * 1000, days)
        return meter(
            icon,
            label,
            w["used_percentage"],
            " ".join(x for x in (left, "anthropic") if x),
        )

    left = []
    if cfg["mCtx"]:
        left.append(ctx_m)
    if cfg["m5h"]:
        left.append(win("five_hour", ic["h5"], "5h", False))
    if cfg["m7d"]:
        left.append(win("seven_day", ic["d7"], "7d", True))

    # right table
    tot_tok = num_of(cwd_d.get("total_input_tokens")) + num_of(
        cwd_d.get("total_output_tokens")
    )
    if cu is not None:
        i_, cc, cr = (
            num_of(cu.get(k))
            for k in (
                "input_tokens",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
            )
        )
        cache_pct = round(cr / (i_ + cc + cr) * 100) if (i_ + cc + cr) > 0 else 0
    else:
        cache_pct = 0
    plan = rl is not None
    cost = "plan" if plan else fmt_cost(num_of(cost_d.get("total_cost_usd")))
    table = [
        dict(
            icon=ic["cost"],
            name="session",
            cost=cost,
            tok=fmt_tokens(tot_tok),
            extra="cache %d%%" % cache_pct if cfg["showCache"] else "",
            total=True,
            plan=plan,
        )
    ]
    if cfg["provRows"] > 0:
        table.append(
            dict(
                icon=ic["prov"],
                name="anthropic",
                cost=cost,
                tok=fmt_tokens(tot_tok),
                extra=short_model(str(model_d.get("id") or "")),
                total=False,
                plan=plan,
            )
        )
    name_w = min(cfg["nameW"] + 4, max([cfg["nameW"]] + [vw(r["name"]) for r in table]))
    cost_w = max([7] + [vw(r["cost"]) for r in table])
    tok_w = max([7] + [vw(r["tok"]) for r in table])
    right_budget = term_cols - meter_w - vw(col_gap)
    widest = 0
    right = []
    if cfg["showRight"]:
        for r in table:
            nm = "%s%s%s" % (
                WHITE if r["total"] else CYAN,
                pad_end(clip(r["name"], name_w), name_w),
                R,
            )
            cc_ = GREEN if r["plan"] else (BOLD + MAGENTA if r["total"] else MONEY)
            co = "%s%s%s" % (cc_, pad_start(r["cost"], cost_w), R)
            tk = (
                WHITE + pad_start(r["tok"], tok_w) + R
                if r["total"]
                else pad_start(r["tok"], tok_w)
            )
            head = "%s%s%s %s  %s %stok%s" % (r["icon"], gap, nm, co, tk, DIM, R)
            widest = max(widest, vw(head))
            ew = min(cfg["extraW"], right_budget - vw(head) - 2)
            right.append(
                "%s  %s%s%s" % (head, DIM, clip(r["extra"], ew), R)
                if ew >= 3 and r["extra"]
                else head
            )
    two_col_min = meter_w + vw(col_gap) + widest
    rrows = right if right and real - 1 >= two_col_min else []

    rows = [first]
    if cfg["blankLine"]:
        rows.append((" " * meter_w + col_gap).rstrip() if cfg["spacerPipe"] else "")
    for i in range(max(len(left), len(rrows))):
        if rrows:
            rows.append(
                (
                    pad_end(clip(left[i] if i < len(left) else "", meter_w), meter_w)
                    + col_gap
                    + (rrows[i] if i < len(rrows) else "")
                ).rstrip()
            )
        else:
            rows.append(left[i].rstrip())
    rows = [clip(r, row_cols) if vw(r) > row_cols else r for r in rows]
    fl = fallow_line(str(cwd), home)
    full = rows + ([clip(fl, row_cols)] if fl else [])
    if hud_starved(str(cwd)):
        out = [clip("%s%s \u00b7 ctx %d%%%s" % (first, DIM, ctx_pct, R), row_cols)]
    elif fullscreen_active(cwd, home):
        # two colored rows: the usual first row, then atlas phase, gates and counts folded into one
        out = [clip(first, row_cols)]
        try:
            import atlas_status_segment

            seg = atlas_status_segment.line_for(str(cwd), data.get("session_id"), home, True)
        except Exception:
            seg = ""
        if seg:
            out.append(clip(seg, row_cols))
    else:
        out = full
    # rate_limits arrive only for a plan login: anything else is billed per token
    write_rows(str(cwd), len(out), len(full), billing="plan" if rl is not None else "api")
    return out


# ---------- install / uninstall ----------


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except FileNotFoundError:
        return {}


def _save(path, obj):
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Atomic: a crash mid-write must not truncate the user's settings.json.
    tmp = "%s.%d.atlas-tmp" % (path, os.getpid())
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = 0o600
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
            f.write("\n")
        os.chmod(tmp, mode)  # umask may have narrowed the create mode
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


LAUNCHER_NAME = "atlas_statusline_launch.py"
LAUNCHER_SOURCE = r'''#!/usr/bin/env python3
# Stable atlas statusLine launcher: finds the current atlas install at run time so a plugin
# update never leaves settings.json pointing at a removed version folder. Fails open.
import glob
import json
import os
import re
import runpy
import sys


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4])


def _find():
    cfg = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    plugins = os.path.join(cfg, "plugins")
    best = None
    try:
        with open(os.path.join(plugins, "installed_plugins.json"), encoding="utf-8") as f:
            data = json.load(f)
        for key, entries in (data.get("plugins") or {}).items():
            if not key.startswith("atlas@"):
                continue
            for e in entries or []:
                s = os.path.join(str(e.get("installPath") or ""), "scripts", "atlas_statusline.py")
                if os.path.isfile(s):
                    c = (_ver(e.get("version", "")), s)
                    best = c if best is None or c > best else best
    except Exception:
        pass
    if best is None:
        for s in glob.glob(os.path.join(plugins, "cache", "*", "atlas", "*", "scripts", "atlas_statusline.py")):
            c = (_ver(os.path.basename(os.path.dirname(os.path.dirname(s)))), s)
            best = c if best is None or c > best else best
    return best[1] if best else None


def main():
    try:
        script = _find()
        if not script:
            return
        sys.argv = [script] + sys.argv[1:]
        runpy.run_path(script, run_name="__main__")
    except SystemExit:
        pass
    except BaseException:
        pass


main()
'''


def write_launcher(home):
    """Write the stable launcher to <home>/bin (home = the atlas home dir) only when its
    content differs; mode 0644. Returns the launcher path."""
    path = os.path.join(home, "bin", LAUNCHER_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == LAUNCHER_SOURCE:
                return path
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(LAUNCHER_SOURCE)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    return path


def install(settings, home):
    prev = os.path.join(home, ".atlas", "statusline.previous.json")
    cfg = _load(settings)
    if not os.path.exists(prev):
        _save(prev, {"statusLine": cfg.get("statusLine")})
    launcher = write_launcher(os.environ.get("ATLAS_HOME") or os.path.join(home, ".atlas"))
    entry = cfg.get("statusLine")
    entry = dict(entry) if isinstance(entry, dict) else {}  # keep user keys such as padding
    entry.update(
        type="command",
        command='python3 "%s"' % launcher,
    )
    entry.pop("refreshInterval", None)  # atlas wrote one in older installs; at rest it must not poll
    cfg["statusLine"] = entry
    _save(settings, cfg)
    return "installed statusLine in %s (previous saved to %s)" % (settings, prev)


def uninstall(settings, home):
    prev = os.path.join(home, ".atlas", "statusline.previous.json")
    cfg = _load(settings)
    old = _load(prev).get("statusLine") if os.path.exists(prev) else None
    if old is None:
        cfg.pop("statusLine", None)
    else:
        cfg["statusLine"] = old
    _save(settings, cfg)
    if os.path.exists(prev):
        os.remove(prev)
    return "uninstalled: %s in %s" % (
        "restored previous statusLine" if old is not None else "removed statusLine",
        settings,
    )


def term_width(arg):
    """--width, then COLUMNS (Claude Code sets it for the command), then the tty.

    Claude Code pipes our stdout, so shutil.get_terminal_size (which asks fd 1)
    never sees the terminal; ask stderr, then /dev/tty, then default to 120.
    """
    if arg:
        return arg
    try:
        n = int(os.environ["COLUMNS"])
        if n > 0:
            return n
    except (KeyError, ValueError):
        pass
    try:
        n = os.get_terminal_size(2).columns
        if n > 0:
            return n
    except (OSError, ValueError):
        pass
    try:
        fd = os.open("/dev/tty", os.O_RDONLY)
        try:
            n = os.get_terminal_size(fd).columns
        finally:
            os.close(fd)
        if n > 0:
            return n
    except (OSError, ValueError):
        pass
    return 120


def main(argv=None, stdin=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("cmd", nargs="?", choices=("install", "uninstall"))
    ap.add_argument("--width", type=int)
    ap.add_argument("--refresh-fallow", metavar="CWD")
    ap.add_argument("--settings", default=os.path.expanduser("~/.claude/settings.json"))
    ap.add_argument("--home", default=os.path.expanduser("~"))
    a = ap.parse_args(argv)
    if a.refresh_fallow:
        try:
            refresh_fallow(a.refresh_fallow, a.home)
        except Exception:
            return 1
    elif a.cmd == "install":
        print(install(a.settings, a.home))
    elif a.cmd == "uninstall":
        print(uninstall(a.settings, a.home))
    else:
        try:
            data = json.loads(
                (stdin if stdin is not None else sys.stdin).read() or "{}"
            )
            data = data if isinstance(data, dict) else {}
        except Exception:
            data = {}
        try:
            rows = render(data, term_width(a.width), a.home)
        except Exception:
            rows = []  # a statusline must never traceback into the UI
        sys.stdout.write("\n".join(rows) + ("\n" if rows else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
