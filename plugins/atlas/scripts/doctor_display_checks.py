"""Display and settings checks: statusline, todo capture, HUD, renderer, and their --fix.

Split out of atlas_doctor.py; behavior unchanged. Names owned by atlas_doctor.py (and any
name tests patch there) are read through `ad` at call time so patches keep working.
"""

import json
import os
import re
import shutil
import sys
import time

from doctor_entry import ad
from doctor_history import _project_dir
from doctor_plugin_checks import _matcher_covers, check_omp_bridge


# --- display checks: why Atlas's TODO tree, Subagents block, band and status line are missing ---
DISPLAY_TODO_ENV = "CLAUDE_CODE_ENABLE_TODO_TOOLS"


DISPLAY_TASKS_ENV = "CLAUDE_CODE_ENABLE_TASKS"


DISPLAY_SWITCHES = ("ATLAS_MOD", "ATLAS_HUD")


DISPLAY_MOD_MODULE = "../mod/register.ts"


DISPLAY_TODO_FALLBACK_TOOLS = ("TodoWrite", "TaskCreate", "TaskUpdate", "Agent", "Task", "Bash")




def _claude_settings_path():
    return os.path.join(
        os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"),
        "settings.json",
    )




def claude_settings_check():
    """Warn row: the global Claude settings carry what contracts/claude-global-settings.json wants. Fail-open."""
    row = {"check": "claude-settings", "ok": True, "detail": "", "severity": "warn"}
    try:
        import atlas_claude_settings as acs

        r = acs.check(_claude_settings_path())
        row["ok"] = r["status"] == "ok"
        if r["status"] == "invalid":
            row["detail"] = f"{r['error']} - fix the JSON by hand, then run atlas_doctor.py --fix"
        elif not row["ok"]:
            row["detail"] = f"{r['path']}: {acs.summary(r)} - run atlas_doctor.py --fix"
        else:
            row["detail"] = f"{r['path']} has every Atlas setting"
    except Exception as e:  # noqa: BLE001 -- a settings problem never breaks doctor
        row.update(ok=True, detail=f"claude-settings check skipped: {e}")
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
    return row




def fix_claude_settings():
    """`atlas_doctor.py --fix` half: merge the wanted settings (backup first, other keys kept). Returns FIX lines."""
    try:
        import atlas_claude_settings as acs

        r = acs.ensure(_claude_settings_path())
        if r["status"] == "invalid":
            return [f"claude-settings SKIP: {r['error']}"]
        lines = [f"claude-settings: {c}" for c in r["changes"]]
        if r["backup"]:
            lines.append(f"claude-settings: backup {r['backup']}")
        return lines
    except Exception as e:  # noqa: BLE001
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        return []




def _display_plugin_root(plugin_root=None):
    return plugin_root or os.path.dirname(os.path.dirname(os.path.abspath(ad.__file__)))




def _read_settings(path):
    """(data, err). A missing file is ({}, None); unreadable or non-object JSON is (None, why)."""
    if not os.path.exists(path):
        return {}, None
    try:
        data = ad._load_json(path)
    except Exception as e:
        return None, f"{path} is not valid JSON ({e})"
    if not isinstance(data, dict):
        return None, f"{path} is not a JSON object"
    return data, None




def _settings_env(data):
    env = data.get("env") if isinstance(data, dict) else None
    return {k: str(v) for k, v in env.items()} if isinstance(env, dict) else {}




def _display_value(name, settings_env, env):
    """Settings env wins over the process env, as Claude Code applies it to its own process."""
    return settings_env.get(name, env.get(name))




def _atlas_statusline_script(plugin_root):
    return os.path.join(plugin_root, "scripts", "atlas_statusline.py")




def _atlas_statusline_command(plugin_root):
    # Same form atlas_statusline.py install writes.
    return 'python3 "%s"' % _atlas_statusline_script(plugin_root)




def _atlas_home_dir(env, atlas_home=None):
    return atlas_home or env.get("ATLAS_HOME") or os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas")




def _launcher_path(atlas_home):
    return os.path.join(atlas_home, "bin", "atlas_statusline_launch.py")




def _launcher_command(atlas_home):
    return 'python3 "%s"' % _launcher_path(atlas_home)




def _is_launcher_cmd(cfg):
    cmd = cfg.get("command") if isinstance(cfg, dict) else None
    return isinstance(cmd, str) and "atlas_statusline_launch.py" in cmd




def _same_file(a, b):
    return os.path.realpath(a) == os.path.realpath(b)




def _statusline_script_path(cfg):
    cmd = cfg.get("command") if isinstance(cfg, dict) else None
    m = re.search(r'"?([^"\s]*atlas_statusline\.py)', cmd) if isinstance(cmd, str) else None
    return m.group(1) if m else None




def _todo_capture_tools(plugin_root):
    try:
        with open(os.path.join(plugin_root, "hooks", "event_dispatch.py"), encoding="utf-8") as f:
            m = re.search(r'\(\s*"todo_capture"\s*,\s*"([^"]+)"', f.read())
        if m:
            # the source spells regex escapes (collaboration\\.spawn_agent); check the literal tool name
            return tuple(t.replace("\\", "") for t in m.group(1).split("|"))
    except OSError:
        pass
    return DISPLAY_TODO_FALLBACK_TOOLS




# omp reads `todo.enabled` (default true) from config.yml in its agent dir (PI_CODING_AGENT_DIR, else
# ~/.omp/agent; pi-utils dirs.ts getAgentDir, MAIN_CONFIG_FILENAMES) and from project layers
# .omp/config.yml, .omp/settings.json, .claude/settings.json (pi-coding-agent config/settings.ts watch list).
# The project layer overrides the user layer. tools/index.ts drops the `todo` tool when it is false and
# tools/xdev.ts XDEV_KEEP_TOP_LEVEL pins `todo` top-level in every xdev mode, so only this setting hides it.
_YAML_TRUE = ("true", "yes", "on")


_YAML_FALSE = ("false", "no", "off")


_YAML_FLAT_RE = re.compile(r"""^(["']?)todo\.enabled\1\s*:\s*([A-Za-z]+)""")


_YAML_INLINE_RE = re.compile(r"^todo\s*:\s*\{[^}]*?\benabled\s*:\s*([A-Za-z]+)")


_YAML_BLOCK_RE = re.compile(r"^todo\s*:\s*(#.*)?$")


_YAML_LEAF_RE = re.compile(r"^[ \t]+enabled\s*:\s*([A-Za-z]+)")




def _omp_agent_dir(env, default_ok=True):
    d = env.get("PI_CODING_AGENT_DIR")
    if d:
        return os.path.abspath(os.path.expanduser(d))
    return os.path.expanduser("~/.omp/agent") if default_ok else None




def _omp_settings_files(agent_dir, project_dir):
    """Existing omp settings files in precedence order (later overrides earlier)."""
    out = []
    if agent_dir:
        for name in ("config.yml", "config.yaml"):  # omp reads the first one present
            fp = os.path.join(agent_dir, name)
            if os.path.isfile(fp):
                out.append(fp)
                break
    if project_dir:
        for rel in (".omp/config.yml", ".omp/settings.json", ".claude/settings.json"):
            fp = os.path.join(project_dir, *rel.split("/"))
            if os.path.isfile(fp):
                out.append(fp)
    return out




def _yaml_bool(tok):
    t = tok.lower()
    return True if t in _YAML_TRUE else False if t in _YAML_FALSE else None




def _yaml_todo_hits(text):
    """[(line_index, start, end, bool|None)] for every todo.enabled value token in a YAML file."""
    hits, in_block = [], False
    for i, line in enumerate(text.splitlines()):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] not in " \t":
            in_block = False
            m = _YAML_FLAT_RE.match(line)
            if m:
                hits.append((i, m.start(2), m.end(2), _yaml_bool(m.group(2))))
                continue
            m = _YAML_INLINE_RE.match(line)
            if m:
                hits.append((i, m.start(1), m.end(1), _yaml_bool(m.group(1))))
                continue
            in_block = bool(_YAML_BLOCK_RE.match(line))
        elif in_block:
            m = _YAML_LEAF_RE.match(line)
            if m:
                hits.append((i, m.start(1), m.end(1), _yaml_bool(m.group(1))))
    return hits




def _omp_todo_setting(path):
    """(value, err): True/False when the file sets todo.enabled, None when it does not."""
    try:
        if path.endswith(".json"):
            data = ad._load_json(path)
            if not isinstance(data, dict):
                return None, f"{path} is not a JSON object"
            if isinstance(data.get("todo"), dict) and isinstance(data["todo"].get("enabled"), bool):
                return data["todo"]["enabled"], None
            val = data.get("todo.enabled")
            return (val if isinstance(val, bool) else None), None
        with open(path, encoding="utf-8") as f:
            vals = [h[3] for h in _yaml_todo_hits(f.read()) if h[3] is not None]
        return (vals[-1] if vals else None), None
    except Exception as e:
        return None, f"cannot read {path}: {e}"




def _omp_set_todo_true(path):
    """Set todo.enabled true in place, keeping every other byte of a YAML file. Returns True if changed."""
    if path.endswith(".json"):
        data = ad._load_json(path)
        if isinstance(data.get("todo"), dict) and data["todo"].get("enabled") is False:
            data["todo"]["enabled"] = True
        elif data.get("todo.enabled") is False:
            data["todo.enabled"] = True
        else:
            return False
        _atomic_write_json(path, data)
        return True
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    lines = text.splitlines(keepends=True)
    changed = False
    for i, a, b, val in _yaml_todo_hits(text):
        if val is False:
            lines[i] = lines[i][:a] + "true" + lines[i][b:]
            changed = True
    if changed:
        tmp = f"{path}.atlas-tmp.{os.getpid()}"
        try:
            with open(tmp, "w", encoding="utf-8", newline="") as f:
                f.write("".join(lines))
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return changed




def _hud_off_files(settings_path, project_dir):
    """Claude Code settings files whose env sets ATLAS_HUD to exactly 'off': [(path, value)].
    mod/register.ts hides the HUD only on that exact string (case-sensitive, untrimmed)."""
    paths = [settings_path]
    if project_dir:
        paths += [os.path.join(project_dir, ".claude", n) for n in ("settings.json", "settings.local.json")]
    out = []
    for fp in dict.fromkeys(os.path.abspath(x) for x in paths):
        data, err = _read_settings(fp)
        val = _settings_env(data).get("ATLAS_HUD") if data else None
        if val == "off":
            out.append((fp, val))
    return out




HUD_MIN_ROWS = 30




def _terminal_rows(term_rows):
    if term_rows is not None:
        return term_rows
    try:
        return shutil.get_terminal_size().lines if sys.stdout.isatty() else None
    except OSError:
        return None




def _display_dirs(settings_path, env, project_dir, omp_agent_dir):
    """Real run (no injected settings path): real project dir and omp agent dir. Injected: only what is passed."""
    real = settings_path is None
    proj = project_dir if project_dir is not None else (_project_dir() if real else None)
    omp = omp_agent_dir if omp_agent_dir is not None else _omp_agent_dir(env, default_ok=real)
    return proj, omp




RENDERER_ENV = "CLAUDE_CODE_NO_FLICKER"


RENDERER_OFF_ENV = "CLAUDE_CODE_DISABLE_ALTERNATE_SCREEN"




def _renderer_state(settings_path, proj, env):
    """(mode, layer, why). mode is 'fullscreen' or 'inline'; layer is the settings file that decided it
    (None when the env decided or nothing is set); why names the env var when one decided."""
    paths = [settings_path]
    if proj:
        paths += [os.path.join(proj, ".claude", n) for n in ("settings.json", "settings.local.json")]
    val, layer = None, None
    for fp in dict.fromkeys(os.path.abspath(x) for x in paths):  # low to high precedence
        data, _ = _read_settings(fp)
        if data and isinstance(data.get("tui"), str):
            val, layer = data["tui"], fp
    senv = _settings_env(_read_settings(settings_path)[0] or {})
    off = _display_value(RENDERER_OFF_ENV, senv, env)
    flicker = _display_value(RENDERER_ENV, senv, env)
    if off or str(flicker).strip() == "0":
        return "inline", layer, RENDERER_OFF_ENV if off else f"{RENDERER_ENV}=0"
    if str(flicker).strip() == "1":
        return "fullscreen", None, f"{RENDERER_ENV}=1"
    return ("fullscreen" if val == "fullscreen" else "inline"), layer, None




def display_checks(settings_path=None, env=None, plugin_root=None, plugin_name="atlas", version=None,
                   project_dir=None, omp_agent_dir=None, term_rows=None, atlas_home=None):
    """Checks that explain a missing TODO tree, Subagents block, mission control band or
    status line. Every row is warn severity (these are user configuration, not plugin damage) except an unreadable
    settings.json, which is fail: every other display check is blind without it and --fix cannot repair it.
    Injectable paths/env keep tests off the real ~/.claude. Returns [{check, ok, detail, severity}]."""
    env = os.environ if env is None else env
    root = _display_plugin_root(plugin_root)
    path = settings_path or _claude_settings_path()
    proj, omp_dir = _display_dirs(settings_path, env, project_dir, omp_agent_dir)
    ahome = _atlas_home_dir(env, atlas_home)
    rows = []

    def add(cid, ok, detail, severity="warn"):
        rows.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    data, err = _read_settings(path)
    senv = _settings_env(data) if data is not None else {}

    # 1. legacy TodoWrite on every model: TODO_TOOLS=1 alone selects the Task tools, whose checklist
    # Claude Code draws and re-expands above the prompt, squeezing the Atlas TODO tree and band
    want = f'"env": {{"{DISPLAY_TODO_ENV}": "1", "{DISPLAY_TASKS_ENV}": "0"}}'
    if err:
        add("display-todo-tools", False, f"{err}; fix the JSON by hand (--fix will not touch it), then set {want}",
            severity="fail")
    else:
        todo = _display_value(DISPLAY_TODO_ENV, senv, env)
        tasks = _display_value(DISPLAY_TASKS_ENV, senv, env)
        missing = []
        if todo not in ("1", "true"):
            missing.append(f"{DISPLAY_TODO_ENV} is not 1 (the TodoWrite tool is absent on models Claude Code does not list)")
        if str(tasks).strip() != "0":
            missing.append(f"{DISPLAY_TASKS_ENV} is not 0 (the Task tools make Claude Code draw and re-expand its own "
                           "checklist above the prompt, squeezing the Atlas TODO tree and band to about 6 rows)")
        add("display-todo-tools", not missing, (
            "; ".join(missing) + f". `atlas_doctor.py --fix` writes {want} into {path}" if missing
            else f"{DISPLAY_TODO_ENV}=1 and {DISPLAY_TASKS_ENV}=0 (TodoWrite on every model, no Claude Code checklist; "
                 "needs Claude Code 2.1.233+)"))
    if not err and not rows[-1]["ok"]:
        rows[-1]["detail"] += (". Why it matters: without both, Claude Code draws its own checklist above the prompt, "
                               "which takes the rows Atlas needs for the Subagents block")

    # 2. the mod module that draws the band, plus its kill switches
    hooks_file = os.path.join(root, "hooks", "hooks.json")
    problems = []
    try:
        mods = ad._load_json(hooks_file).get("modules") or []
        if not any(isinstance(m, str) and m.endswith("mod/register.ts") for m in mods):
            problems.append(f"{hooks_file} does not list {DISPLAY_MOD_MODULE} in \"modules\" (reinstall/update the plugin)")
        elif not os.path.isfile(os.path.normpath(os.path.join(root, "hooks", DISPLAY_MOD_MODULE))):
            problems.append(f"{DISPLAY_MOD_MODULE} is listed but mod/register.ts is missing under {root}")
    except Exception as e:
        problems.append(f"cannot read {hooks_file}: {e}")
    for name in DISPLAY_SWITCHES:
        val = _display_value(name, senv, env)
        if val == "off":  # mod/register.ts hides on exactly 'off' (ATLAS_MOD :726, ATLAS_HUD :842)
            problems.append(f"{name}={val} switches the display off (your choice); to undo, remove it from "
                            f"{path} \"env\" and your shell profile")
    add("display-mod", not problems, "; ".join(problems) or f"{DISPLAY_MOD_MODULE} registered; ATLAS_MOD/ATLAS_HUD not off")

    # 3. board mirror wiring
    tools = _todo_capture_tools(root)
    try:
        post = ad._load_json(hooks_file).get("hooks", {}).get("PostToolUse", [])
        wired = [g.get("matcher") for g in post if any(
            "event_dispatch.py" in h.get("command", "") or "todo_capture.py" in h.get("command", "")
            for h in g.get("hooks", []))]
        missing = [t for t in tools if not any(_matcher_covers(m, t) for m in wired)]
        extra = [t for t in ("TaskCreate", "TaskUpdate") if not any(_matcher_covers(m, t) for m in wired)]
        if missing:
            add("display-todo-mirror", False, f"PostToolUse in {hooks_file} does not cover {missing}: the board "
                "will not mirror those calls (update the plugin)")
        else:
            add("display-todo-mirror", True, f"PostToolUse covers {list(tools)}" + (
                f"; {extra} are not mirrored (todo_capture handles TodoWrite)" if extra else ""))
    except Exception as e:
        add("display-todo-mirror", False, f"cannot read {hooks_file}: {e}")

    # 4. status line
    if err or data is None:
        add("display-statusline", False, f"{err}; cannot check statusLine")
    else:
        cfg = data.get("statusLine")
        script = _statusline_script_path(cfg)
        lpath, lcmd = _launcher_path(ahome), _launcher_command(ahome)
        if cfg in (None, {}, ""):
            add("display-statusline", False, f"statusLine unset in {path}; `atlas_doctor.py --fix` sets it to {lcmd}")
        elif _is_launcher_cmd(cfg):
            if os.path.isfile(lpath):
                add("display-statusline", True, f"statusLine runs the stable launcher {lpath}")
            else:
                add("display-statusline", False, f"statusLine runs {lpath} but it is missing; `atlas_doctor.py --fix` writes it")
        elif script:
            add("display-statusline", False, f"statusLine runs {script}, a versioned path that breaks when the plugin "
                f"updates; `atlas_doctor.py --fix` repoints it to {lcmd}")
        else:
            add("display-statusline", False, f"statusLine in {path} is another tool's command; left untouched. "
                f"To use Atlas's, set it to {lcmd}")

    # 5. omp todo tool: the omp TODO tree renders only from omp's native `todo` tool
    files = _omp_settings_files(omp_dir, proj)
    if not files:
        add("display-omp-todo", True, "omp: no settings file found; todo.enabled defaults to true (n/a)")
    else:
        vals, bad = [], []
        for fp in files:
            val, ferr = _omp_todo_setting(fp)
            if ferr:
                bad.append(ferr)
            elif val is not None:
                vals.append((fp, val))
        off = [fp for fp, v in vals if v is False]
        if vals and vals[-1][1] is False:  # the last layer that sets it wins (project over user)
            add("display-omp-todo", False, f"todo.enabled is false in {', '.join(off)}: omp has no todo tool, so its "
                "TODO tree cannot render. `atlas_doctor.py --fix` sets it to true")
        elif bad:
            add("display-omp-todo", False, "; ".join(bad) + "; fix by hand (--fix will not touch it)")
        else:
            add("display-omp-todo", True, "todo.enabled is not false in " + ", ".join(files)
                if vals else "todo.enabled unset (defaults to true)")

    # 6. Claude Code HUD kill switch, plus an INFO line when the terminal is too short for it
    hud = ad._hud_off_files(path, proj)
    short = _terminal_rows(term_rows)
    note = (f"; INFO: terminal is {short} rows (< {HUD_MIN_ROWS}); Claude Code caps the area above the prompt at "
            "half the terminal, so the HUD collapses. Enlarge the window") if short is not None and short < HUD_MIN_ROWS else ""
    if hud:
        add("display-hud", False, "; ".join(f"ATLAS_HUD={v} in {fp}" for fp, v in hud) + " hides the TODO tree and "
            "Subagents block together. `atlas_doctor.py --fix` removes the key" + note)
    else:
        add("display-hud", True, "ATLAS_HUD not off in Claude Code settings" + note)

    # 8. Claude Code fullscreen renderer: everything under the transcript shares half the screen
    mode, layer, why = _renderer_state(path, proj, env)
    if mode == "fullscreen":
        shared = ("Claude Code's fullscreen renderer gives the TODO tree, Subagents, prompt and status line together "
                  "at most half the screen, so Atlas's widgets get only the rows left (none on a 24-row terminal); "
                  "the default renderer draws them above the prompt like omp")
        if why:
            add("display-renderer", False, f"{shared}. {why} sets it: unset {RENDERER_ENV} in your shell profile "
                "(--fix does not edit the environment)")
        else:
            add("display-renderer", False, f"{shared}. \"tui\": \"fullscreen\" in {layer}; `atlas_doctor.py --fix` "
                "sets \"tui\": \"default\" there; undo with `/tui fullscreen`")
    else:
        add("display-renderer", True, "default (inline) renderer; " + (
            f"{why} turns fullscreen off" if why else f"\"tui\" is {'set in ' + layer if layer else 'unset'}"))

    # 7. harness
    if env.get("ATLAS_HARNESS") == "omp":
        ok, detail, _ = check_omp_bridge(plugin_name, version)
        add("display-harness", ok, "omp: mission control is drawn by the omp extension; " + detail)
    else:
        add("display-harness", True, "claude-code")
    return rows




def _atomic_write_json(path, data):
    text = json.dumps(data, indent=2) + "\n"
    json.loads(text)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.atlas-tmp.{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)




def _backup_settings(path):
    """Copy an existing settings file to <path>.atlas-bak-<timestamp> before --fix rewrites it; returns the backup
    path, or None when there was nothing to copy or the copy failed."""
    if not os.path.isfile(path):
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bak, n = f"{path}.atlas-bak-{stamp}", 1
    while os.path.exists(bak):
        n += 1
        bak = f"{path}.atlas-bak-{stamp}-{n}"
    try:
        shutil.copy2(path, bak)
    except OSError:
        return None
    return bak




def fix_display(settings_path=None, env=None, plugin_root=None, project_dir=None, omp_agent_dir=None,
                atlas_home=None):
    """--fix only: merge the TodoWrite env vars (TODO_TOOLS=1, TASKS=0) and, when unset or dead, the Atlas statusLine into
    the user settings.json with one atomic write. Never edits unreadable JSON, never overwrites a
    foreign statusLine, removes ATLAS_HUD=off from Claude Code settings env, sets omp todo.enabled true, never touches ATLAS_MOD. Returns a list of lines."""
    env = os.environ if env is None else env
    root = _display_plugin_root(plugin_root)
    path = settings_path or _claude_settings_path()
    proj, omp_dir = _display_dirs(settings_path, env, project_dir, omp_agent_dir)
    ahome = _atlas_home_dir(env, atlas_home)
    notes = []
    backed = set()

    def pre_write(fp):
        """Back every file up once, before the first --fix write to it. An existing file that
        cannot be backed up raises, so the caller skips the write instead of losing the original."""
        key = os.path.abspath(fp)
        if key in backed:
            return
        bak = ad._backup_settings(fp)
        if bak is None and os.path.isfile(fp):
            raise OSError(f"could not back up {fp}; left unchanged")
        backed.add(key)
        if bak:
            notes.append(f"backed up {fp} to {bak}")

    for fp in _omp_settings_files(omp_dir, proj):
        try:
            if _omp_todo_setting(fp)[0] is False and _omp_set_todo_true(fp):
                notes.append(f"set todo.enabled true in {fp}")
        except Exception as e:
            notes.append(f"SKIP {fp}: {e}")
    for fp, val in ad._hud_off_files(path, proj):
        try:
            hd = ad._load_json(fp)
            pre_write(fp)
            hd["env"].pop("ATLAS_HUD", None)
            if not hd["env"]:
                hd.pop("env")
            _atomic_write_json(fp, hd)
            notes.append(f"removed env.ATLAS_HUD={val} from {fp}")
        except Exception as e:
            notes.append(f"SKIP {fp}: {e}")
    mode, layer, why = _renderer_state(path, proj, env)
    if mode == "fullscreen" and layer and not why:
        try:
            ld = ad._load_json(layer)
            pre_write(layer)
            ld["tui"] = "default"
            _atomic_write_json(layer, ld)
            notes.append(f'set "tui": "default" in {layer}')
        except Exception as e:
            notes.append(f"SKIP {layer}: {e}")
    elif mode == "fullscreen" and why:
        notes.append(f"{why} forces the fullscreen renderer; unset it in your shell (left untouched)")
    data, err = _read_settings(path)
    if err or data is None:
        return ["display: " + n for n in notes] + [f"SKIP display fixes: {err}; fix the JSON by hand"]
    senv, changed = data.get("env"), False
    user_set = dict(senv) if isinstance(senv, dict) else {}
    if senv is not None and not isinstance(senv, dict):
        notes.append(f"SKIP {DISPLAY_TODO_ENV}: \"env\" in {path} is not an object")
    else:
        want = {DISPLAY_TODO_ENV: "1", DISPLAY_TASKS_ENV: "0"}
        cur = _settings_env(data)
        todo_ok = _display_value(DISPLAY_TODO_ENV, cur, env) in ("1", "true")
        tasks_ok = str(_display_value(DISPLAY_TASKS_ENV, cur, env)).strip() == "0"
        if not (todo_ok and tasks_ok):
            data["env"] = dict(senv or {}, **want)
            notes.append(f'set env.{DISPLAY_TODO_ENV}="1" and env.{DISPLAY_TASKS_ENV}="0" in {path}')
            notes += [f"overrode your env.{k}: {user_set[k]!r} -> {v!r}" for k, v in want.items()
                      if k in user_set and str(user_set[k]) != v]
            changed = True
    cfg = data.get("statusLine")
    script = _statusline_script_path(cfg)
    is_launcher = _is_launcher_cmd(cfg)
    want = _launcher_command(ahome)
    if os.path.isfile(_atlas_statusline_script(root)) and (cfg in (None, {}, "") or script or is_launcher):
        try:
            import atlas_statusline

            atlas_statusline.write_launcher(ahome)
            # An atlas launcher statusLine carries no refreshInterval: any value costs a python start per tick per
            # idle session. A statusLine that is not the atlas launcher is the user's and is left alone.
            new = dict(cfg if isinstance(cfg, dict) else {}, type="command", command=want)
            new.pop("refreshInterval", None)
            if new != cfg:
                data["statusLine"] = new
                notes.append(f"set statusLine to {want} (no refreshInterval) in {path}")
                changed = True
        except Exception as e:
            notes.append(f"SKIP statusLine launcher: {e}")
    elif cfg not in (None, {}, "") and not script:
        notes.append("statusLine is another tool's command; left untouched")
    if changed:
        try:
            pre_write(path)
            _atomic_write_json(path, data)
        except OSError as e:
            notes.append(f"SKIP {path}: {e}")
    return ["display: " + n for n in notes] or ["display settings already correct"]
