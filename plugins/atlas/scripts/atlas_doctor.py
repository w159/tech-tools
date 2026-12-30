#!/usr/bin/env python3
"""atlas-setup: detect and repair the plugin-rollback failure mode.

Root cause this guards against (2026-07-01 incident): the tech-tools
marketplace entry in known_marketplaces.json pointed at a stale fork with
autoUpdate on, so every marketplace update silently rolled atlas back to
1.0.1 and the whole subagent/hook engine vanished.

Checks (CHECK), optionally repairs (--fix = SET), then re-checks (VERIFY).
Exit 0: healthy or remediated. Exit 1: problems remain. Exit 2: internal error.
--hook mode always exits 0 and prints a loud warning only when broken, so it
is safe to wire into SessionStart.
"""

import json
import os
import sys
import time
import atlas_env

# The hook entry (--hook) overlays saved knobs onto the environment; importers must not.
if __name__ == "__main__":
    atlas_env.apply_store_env()

# --- environment (overridable so tests never touch the real install) ---
# Claude Code keeps every ~/.claude path under CLAUDE_CONFIG_DIR when it is set
# (https://code.claude.com/docs/en/claude-directory.md), installed_plugins.json included.
PLUGINS_DIR = os.environ.get("ATLAS_PLUGINS_DIR") or os.path.join(
    os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), "plugins"
)
# Same resolution as atlas_db.atlas_home(), inlined so the SessionStart stamp
# fast path below can run before atlas_db (sqlite3, ~45 ms) is imported.
STATE_PATH = os.environ.get("ATLAS_DOCTOR_STATE") or os.path.join(
    os.environ.get("ATLAS_HOME") or os.path.join(os.path.expanduser("~"), ".atlas"),
    "doctor-state.json",
)

# --hook runs on every SessionStart. A healthy verdict is reused for this many
# minutes per (plugin install, project) so back-to-back sessions skip the full
# check; an unhealthy verdict is never reused, so its warning repeats. 0 disables.
HOOK_TTL_MIN_DEFAULT = 30
# True only inside the --hook run: WARN-only checks are invisible there (hook
# output lists failing non-warn checks only), so run_checks skips them. The
# explicit CLI keeps them.
HOOK_MODE = False


def _hook_stamp_path():
    # Derived per call: tests (and ATLAS_DOCTOR_STATE) re-point STATE_PATH at runtime.
    return os.path.join(os.path.dirname(STATE_PATH), "doctor-hook-stamp.json")


def _hook_stamp_key(plugin):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    project = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    return "|".join((plugin, root, project))


def _hook_stamp_fresh(plugin):
    """True when the last --hook run for this key was healthy and recent."""
    try:
        ttl = float(os.environ.get("ATLAS_DOCTOR_HOOK_TTL_MIN", HOOK_TTL_MIN_DEFAULT))
        if ttl <= 0:
            return False
        with open(_hook_stamp_path()) as f:
            entry = json.load(f).get(_hook_stamp_key(plugin)) or {}
        age = time.time() - float(entry.get("t", 0))
        return entry.get("ok") is True and 0 <= age < ttl * 60
    except (OSError, ValueError, TypeError, AttributeError):
        return False


# The SessionStart binding is exactly `atlas_doctor.py --hook`; a fresh healthy
# stamp means main() would return 0 right away, so skip the heavy imports too.
# Any other argv takes the normal path through main().
if __name__ == "__main__" and sys.argv[1:] == ["--hook"] and _hook_stamp_fresh("atlas"):
    sys.exit(0)

import argparse  # noqa: E402 -- after the stamp fast path on purpose
import hashlib  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
from datetime import timedelta  # noqa: E402

import atlas_db  # noqa: E402
import atlas_harness  # noqa: E402
import atlas_paths  # noqa: E402, F401
import doctor_layout  # noqa: E402, F401
import doctor_entry  # noqa: E402

doctor_entry.bind(globals())

# Moved check families; re-exported so `atlas_doctor.<name>` keeps working.
from doctor_plugin_checks import (  # noqa: F401, E402
    ATLAS_OUTPUT_STYLE,
    ATLAS_TOOLING_MARKER,
    DEPRECATED_AGENTS,
    DEPRECATED_SKILLS,
    FOOTPRINT_MAIN_MAX,
    FOOTPRINT_SUBAGENT_MAX,
    OMP_MECHANIC_ROLES,
    UPDATE_NET_TIMEOUT,
    _FOOTPRINT_LINE_CAP,
    _NEEDS_CLONE,
    _NOT_FIXABLE,
    _dispatcher_tripwire_matcher,
    _first_turn_tokens,
    _ls_remote_head,
    _matcher_covers,
    _omp_plugins_dir,
    _published_plugin_version,
    _repo_root,
    _transcript_dir,
    auto_update_disabled_by_env,
    auto_update_enabled,
    check_clone_fresh,
    check_codex_wiring,
    check_context_footprint,
    check_context_tooling,
    check_mcp_servers,
    check_mod_surface,
    check_omp_bridge,
    check_omp_model_roles,
    check_orchestration_wiring,
    check_output_style,
    check_pi_install,
    count_assets,
    find_stale_assets,
    fix_command,
    fix_context_tooling,
    omp_orphan_dirs,
    quarantine_omp_orphans,
    recommended_remedy,
    run_update_check,
    update_commands,
    update_probe,
    update_result_path,
)
from doctor_display_checks import (  # noqa: F401, E402
    DISPLAY_MOD_MODULE,
    DISPLAY_SWITCHES,
    DISPLAY_TASKS_ENV,
    DISPLAY_TODO_ENV,
    DISPLAY_TODO_FALLBACK_TOOLS,
    CARD_MIN_ROWS,
    RENDERER_ENV,
    RENDERER_OFF_ENV,
    _YAML_BLOCK_RE,
    _YAML_FALSE,
    _YAML_FLAT_RE,
    _YAML_INLINE_RE,
    _YAML_LEAF_RE,
    _YAML_TRUE,
    _atlas_home_dir,
    _atlas_statusline_command,
    _atlas_statusline_script,
    _atomic_write_json,
    _backup_settings,
    _claude_settings_path,
    _display_dirs,
    _display_plugin_root,
    _display_value,
    _card_off_files,
    _is_launcher_cmd,
    _launcher_command,
    _launcher_path,
    _omp_agent_dir,
    _omp_set_todo_true,
    _omp_settings_files,
    _omp_todo_setting,
    _read_settings,
    _renderer_state,
    _same_file,
    _settings_env,
    _statusline_script_path,
    _terminal_rows,
    _todo_capture_tools,
    _yaml_bool,
    _yaml_todo_hits,
    claude_settings_check,
    display_checks,
    fix_claude_settings,
    fix_display,
)
from doctor_behaviour_checks import (  # noqa: F401, E402
    CMUX_DEFAULT_BIN,
    CMUX_INSTALL,
    DRIFT_GLOBS,
    DRIFT_REMEDY,
    FAULT_FAIL_24H,
    INERT_MIN_NATIVE,
    INGEST_STALE_DAYS,
    RATE_WINDOW_DAYS,
    _DISPATCH_TOOLS,
    _GREP_GLOB,
    _armed_cwd,
    _cmux_active,
    _cmux_bin,
    _deny_capable,
    _dir_creatable,
    _drift_files,
    _live_faults,
    _reference_root,
    _ro_conn,
    _source_checkout,
    _source_checkout_check,
    behaviour_checks,
    check_cmux_browser_mcp,
    check_cmux_socket,
    check_content_drift,
    check_operating_contract,
    check_source_checkout_stale,
)
from doctor_maintenance import (  # noqa: F401, E402
    TELEMETRY_ROW_CAP,
    TELEMETRY_TABLES,
    TRASH_KEEP,
    TRASH_PREFIX,
    _record_fault,
    _state_lock,
    cap_trash_dirs,
    purge_telemetry,
    record_hook_verdict,
    record_maintenance,
)
from doctor_miners import (  # noqa: F401, E402
    CACHE_HIT_MIN,
    CACHE_HIT_MIN_TOKENS,
    COLONY_DELEGATION_MIN,
    COLONY_INPUT_SUMMARY_CAP,
    COLONY_MIN_SESSIONS,
    COLONY_NATIVE_SHARE_MAX,
    GATE_SPIKE_HISTORY_DAYS,
    GATE_SPIKE_MIN_COUNT,
    GATE_SPIKE_RATIO,
    MinerResult,
    RECENT_WINDOW_DAYS,
    TOOL_ERROR_MIN_CALLS,
    TOOL_ERROR_MIN_ERROR_SESSIONS,
    WINDOWED_MINERS,
    _COLONY_DISPATCH_TOOLS,
    _COLONY_EDIT_TOOLS,
    _COLONY_LEAN_WRAP_RE,
    _COLONY_NAMES_RE,
    _COLONY_NAME_RE,
    _COLONY_NATIVE_READERS,
    _COLONY_REDIRECT_RE,
    _COLONY_SED_INPLACE_RE,
    _COLONY_TEE_RE,
    _COLONY_URI_SCHEME_RE,
    _FAR_FUTURE,
    _FindingList,
    _MEASURE_WINDOW,
    _UUIDV7_RE,
    _UUID_RE,
    _colony_classify_harness,
    _colony_command,
    _colony_is_ctx_call,
    _colony_is_doc_path,
    _colony_is_repo_edit,
    _colony_is_shell_edit,
    _colony_named_dispatch_stats,
    _colony_recover_path,
    _colony_write_target_is_repo,
    _finding,
    _norm_tool_target,
    _window_bounds,
    gate_block_spike,
    mine_colony_adherence,
    mine_doctor_hook_stale_verdicts,
    mine_facet_uningested_hardcoded_zero,
    mine_gate_block_silences_capture,
    mine_gate_block_spike,
    mine_inline_dispatch_ratio,
    mine_low_cache_hit,
    mine_low_verifier_coverage,
    mine_memory_capture_silent_drop,
    mine_recurring_friction,
    mine_tool_error_rate,
)
from doctor_measure import (  # noqa: F401, E402
    APPLIED_REOPEN_DAYS,
    DEFAULT_MEASURE_AFTER,
    HIGHER_IS_BETTER_KEYS,
    HIGHER_IS_BETTER_METRICS,
    METRIC_UNITS,
    MINERS,
    NOT_MEASURED,
    NOT_REPRODUCED,
    RAW_UNIT,
    SUPERSEDED,
    _MINER_RUNS,
    _UNIT_RE,
    _day,
    _finding_miner,
    _measure,
    _remeasure_pending,
    _supersede_stale_units,
    backfill_unmeasurable_reasons,
    baseline_unit,
    format_ledger,
    has_miner,
    ledger_counts,
    measure_finding_metric,
    metric_unit,
    mine,
    record_baseline,
    remeasure,
    remeasure_verdict,
    supersede_unit_mismatch,
    with_unit,
)
from doctor_history import (  # noqa: F401, E402
    REDACT_COLUMNS,
    REDACT_MEMORY_TARGETS,
    _fix_project_layout,
    _project_dir,
    fix_layout_all,
    hook_layout_notes,
    layout_checks,
    redact_history,
)


def _hook_stamp_write(plugin, ok, warned_sig=None, warned_t=None):
    try:
        try:
            with open(_hook_stamp_path()) as f:
                stamps = json.load(f)
            if not isinstance(stamps, dict):
                stamps = {}
        except (OSError, ValueError):
            stamps = {}
        entry = {"t": time.time(), "ok": bool(ok)}
        if warned_sig:
            entry.update(warned_sig=warned_sig, warned_t=warned_t or entry["t"])
        stamps[_hook_stamp_key(plugin)] = entry
        # keep the file bounded: newest 50 keys
        keep = sorted(stamps, key=lambda k: stamps[k].get("t", 0))[-50:]
        _save_json(_hook_stamp_path(), {k: stamps[k] for k in keep})
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # the stamp is an optimization; losing it only costs one full check


def _hook_warn_due(plugin, sig):
    """(due, previous warned_t). A failure already warned about within a day is not repeated;
    a different failure, or the same one a day later, warns again."""
    try:
        with open(_hook_stamp_path()) as f:
            entry = json.load(f).get(_hook_stamp_key(plugin)) or {}
        warned_t = float(entry.get("warned_t", 0))
        if entry.get("warned_sig") == sig and 0 <= time.time() - warned_t < 86400:
            return False, warned_t
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return True, None


def _load_json(path):
    with open(path) as f:
        return json.load(f)


def _save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def _git(args, cwd):
    return subprocess.run(
        ["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=60
    )


# The repo was renamed w159/atlas -> w159/tech-tools (2026-07-29). GitHub
# redirects the old URL, so a marketplace/clone still pointing at it is not
# broken - accept it too rather than raising a false alarm on unmigrated installs.
LEGACY_REPO_ALIAS = "w159/atlas"


def norm_repo(url):
    """Compare repo URLs by owner/name only (scheme and .git suffix vary)."""
    if not url:
        return ""
    url = url.strip().rstrip("/")
    url = re.sub(r"\.git$", "", url)
    m = re.search(r"(?:github\.com[:/])([^/]+/[^/]+)$", url)
    return (m.group(1) if m else url).lower()


def ver_tuple(v):
    parts = re.findall(r"\d+", str(v))
    return tuple(int(p) for p in parts[:3]) or (0,)


def self_manifest():
    """Manifest of the plugin this script ships inside of."""
    own = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if env:
        try:
            manifest = _load_json(os.path.join(env, ".claude-plugin", "plugin.json"))
        except (
            OSError,
            ValueError,
        ):  # stale root from a long-lived process (removed version dir)
            manifest = {}
        # CLAUDE_PLUGIN_ROOT leaks into shells spawned by whichever plugin's hook ran
        # (context-mode's, seen live): trust it only when it names this plugin.
        if manifest.get("name") == "atlas":
            return env, manifest
    return own, _load_json(os.path.join(own, ".claude-plugin", "plugin.json"))


def _harness():
    """Harness running this doctor. Inside Claude Code a stray CODEX_*/OMP_* env var
    must not reclassify it, so CLAUDECODE wins unless ATLAS_HARNESS names one."""
    if os.environ.get("ATLAS_HARNESS") in atlas_harness.HARNESSES:
        return os.environ["ATLAS_HARNESS"]
    if "CLAUDECODE" in os.environ:
        return "claude"
    return atlas_harness.detect_harness()


def _on_codex(root):
    codex_home = os.environ.get("CODEX_HOME") or os.path.join(
        os.path.expanduser("~"), ".codex"
    )
    cache = os.path.realpath(os.path.join(codex_home, "plugins", "cache")) + os.sep
    if root.startswith(cache):
        return True
    return _harness() == "codex"


def detect_load_source(plugin_name="atlas"):
    """How this plugin was loaded when it has no installed_plugins.json entry.

    Returns ("codex", root) on Codex, which has no Claude plugin registry
    (root under <CODEX_HOME>/plugins/cache, or the harness detected as codex
    while not inside Claude Code), ("synced", root) for a claude.ai synced plugin
    (<plugins>/synced/<id>/<name> with a sibling <name>.meta.json), or
    ("plugin-dir", root) for a --plugin-dir load of a marketplace source
    checkout (<repo>/plugins/<name>); else
    (None, root). Root comes from self_manifest(), never guessed paths."""
    root = os.path.realpath(self_manifest()[0])
    parent = os.path.dirname(root)
    if _on_codex(root):
        return "codex", root
    if os.path.basename(os.path.dirname(parent)) == "synced" and os.path.exists(
        os.path.join(parent, f"{plugin_name}.meta.json")
    ):
        return "synced", root
    # --plugin-dir at a marketplace source checkout: <repo>/plugins/<name>
    # with <repo>/.claude-plugin/marketplace.json. Never the consumer cache.
    repo = os.path.dirname(parent)
    if os.path.basename(parent) == "plugins" and os.path.exists(
        os.path.join(repo, ".claude-plugin", "marketplace.json")
    ):
        return "plugin-dir", root
    # --plugin-dir at any other path: Claude Code exports CLAUDE_PLUGIN_ROOT, and a root outside the
    # plugins cache/marketplace dirs is not an installed copy, so it has no installed_plugins.json entry.
    if os.environ.get("CLAUDE_PLUGIN_ROOT") and not any(
        _path_under(root, os.path.join(PLUGINS_DIR, sub)) for sub in ("cache", "marketplaces")
    ):
        return "plugin-dir", root
    return None, root


def _path_under(path, base):
    base = os.path.realpath(base)
    path = os.path.realpath(path)
    return path == base or path.startswith(base.rstrip(os.sep) + os.sep)


def find_registration(installed, plugin_name):
    for key, entries in installed.get("plugins", {}).items():
        if key.split("@")[0] == plugin_name and entries:
            return key, entries[0]
    return None, None


def marketplace_plugin_version(clone_dir, plugin_name):
    mf = os.path.join(
        clone_dir, "plugins", plugin_name, ".claude-plugin", "plugin.json"
    )
    return _load_json(mf)["version"] if os.path.exists(mf) else None


ANALYTICS_FAIL_DAYS = 7


def analytics_delivery_check() -> dict:
    """WARN when analytics is on and delivery has been failing for a week or more."""
    import atlas_analytics as an

    def row(ok, detail):
        return {"check": "analytics-delivery", "ok": ok, "detail": detail, "severity": "warn"}

    on, why = an.state()
    if not on:
        return row(True, f"skipped: analytics is off ({why})")
    last = an._read_json(an.adir() / "last_send.json")
    result = str(last.get("result") or "")
    if not result.startswith(("failed", "refused")):
        return row(True, f"last send: {result or 'none recorded'}")
    ok_at = last.get("ok_at")
    if isinstance(ok_at, (int, float)):
        stale = time.time() - ok_at >= ANALYTICS_FAIL_DAYS * 86400
    else:
        # no success time on record: week-granular, from the weekly delivery counters
        events = an.read_events()
        last_ok = max((e["w"] for e in events if e["k"].startswith("delivery.ok.")), default="")
        cutoff = an._week_of(an._now() - timedelta(days=ANALYTICS_FAIL_DAYS + 6))
        stale = any(
            e["k"].startswith("delivery.fail.") and last_ok < e["w"] <= cutoff for e in events
        )
    if not stale:
        return row(True, f"last send {result}; failing for under {ANALYTICS_FAIL_DAYS} days")
    return row(
        False,
        f"last send {result}; no successful send for {ANALYTICS_FAIL_DAYS}+ days "
        "(set ATLAS_ANALYTICS=off to stop sending)",
    )


def decision_model_check() -> dict:
    """WARN when Ollama runs but lacks the model prompt_decision asks: every prompt then silently falls back to code rules."""
    hooks = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")
    if hooks not in sys.path:
        sys.path.append(hooks)
    import prompt_decision as pd

    def row(ok, detail):
        return {"check": "decision-model", "ok": ok, "detail": detail, "severity": "warn"}

    base = pd.decision_url()
    if base is None:
        return row(True, "skipped: ATLAS_DECISION is off or its URL is refused")
    if os.environ.get("ATLAS_DECISION_PROTOCOL", "auto").strip().lower() == "systemone":
        return row(True, "skipped: not an Ollama endpoint")
    try:
        with pd._urlopen(pd.urllib.request.Request(base + "/api/tags"), 1.0) as resp:
            have = {m.get("name") for m in json.loads(resp.read().decode("utf-8"))["models"]}
    except Exception:  # nothing listens, or it is not Ollama: the code rules decide by design
        return row(True, "skipped: no Ollama answers; prompts are classified by code rules")
    model = os.environ.get("ATLAS_DECISION_MODEL", "").strip() or pd.OLLAMA_DEFAULT_MODEL
    if (model if ":" in model else model + ":latest") in have:
        return row(True, f"Ollama has {model}")
    return row(
        False,
        f"Ollama has no {model}, so prompts are classified by code rules only: `ollama pull {model}`, "
        "name an installed local model in ATLAS_DECISION_MODEL, or set ATLAS_DECISION=off",
    )


def run_checks(plugin_name="atlas"):
    """Install checks plus behavioural (runtime) checks."""
    results, ctx = install_checks(plugin_name)
    try:
        version = self_manifest()[1].get("version")
    except Exception:  # self-manifest failure is already an install-check FAIL
        version = None
    behaviour_checks(
        lambda c, ok, d, severity="fail": results.append(
            {"check": c, "ok": ok, "detail": d, "severity": severity}
        ),
        plugin_name,
        version,
    )
    results.extend(display_checks(plugin_name=plugin_name, version=version))
    results.append(claude_settings_check())
    results.append(analytics_delivery_check())
    results.append(decision_model_check())
    return results, ctx


def binding_problems(ip):
    """Hook modules event_dispatch.BINDINGS runs that are missing, unparseable or without main().

    hooks.json only names event_dispatch.py, so a deleted hook module (git_guard.py ...) would
    otherwise fail silently inside the dispatcher. Read statically (ast), never imported."""
    import ast

    path = os.path.join(ip, "hooks", "event_dispatch.py")
    if not os.path.exists(path):
        return []  # the hooks.json file check already reports event_dispatch.py itself
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        names, remap = set(), {}
        for node in tree.body:
            target = getattr(node, "targets", [None])[0] if isinstance(node, ast.Assign) else None
            if isinstance(node, ast.Assign) and isinstance(target, ast.Name) and target.id == "BINDINGS":
                for sub in ast.walk(node.value):
                    if isinstance(sub, ast.Tuple) and sub.elts and isinstance(sub.elts[0], ast.Constant) and isinstance(sub.elts[0].value, str) and len(sub.elts) == 3:
                        names.add(sub.elts[0].value)
            if isinstance(node, ast.Assign) and isinstance(target, ast.Name) and target.id == "_MODULES":
                remap = ast.literal_eval(node.value)
    except Exception as e:  # unreadable bindings must not read as healthy
        return [f"cannot read event_dispatch.py ({e})"]
    problems = []
    for name in sorted(names):
        module = remap.get(name, name)
        mod_path = os.path.join(ip, "hooks", module + ".py")
        try:
            with open(mod_path, encoding="utf-8") as fh:
                mod = ast.parse(fh.read())
        except OSError:
            problems.append(f"{module}.py missing")
            continue
        except SyntaxError as e:
            problems.append(f"{module}.py does not parse ({e.msg})")
            continue
        if not any(isinstance(n, ast.FunctionDef) and n.name == "main" for n in mod.body):
            problems.append(f"{module}.py defines no main()")
    return problems


def entry_parse_problems(ip, rels=None):
    """Python hook scripts hooks.json names, plus each one's `<name>_core.py`
    sibling, that do not parse. A thin entry (completion_gate.py ...) imports
    its core unguarded at run time, so a core with a syntax error disarms
    that hook while every file still exists. Read statically (ast), never
    imported. `rels` are plugin-relative paths; None reads hooks.json."""
    import ast

    if rels is None:
        blob = json.dumps(_load_json(os.path.join(ip, "hooks", "hooks.json")))
        rels = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\\ ]+)", blob)
    problems, seen = [], set()
    for rel in rels:
        if not rel.endswith(".py"):
            continue
        for cand in (rel, rel[: -len(".py")] + "_core.py"):
            if cand in seen:
                continue
            seen.add(cand)
            try:
                with open(os.path.join(ip, cand), encoding="utf-8") as fh:
                    ast.parse(fh.read())
            except OSError:
                continue  # a missing named file is the `missing:` part's report
            except (SyntaxError, ValueError) as e:
                problems.append(f"{cand} does not parse ({getattr(e, 'msg', e)})")
    return problems


def _content_checks(add, ctx, ip, clone, plugin_name):
    """C6-C13: checks on the plugin tree at `ip` that need no marketplace."""
    # C5b: the mod reads this file; unusable => thin band, no stepper/pill
    c_ok, c_detail = check_operating_contract(ip)
    add("operating-contract", c_ok, c_detail)

    # C6: every hook the plugin declares must exist in the installed copy
    hooks_file = os.path.join(ip, "hooks", "hooks.json")
    if os.path.exists(hooks_file):
        missing = []
        blob = json.dumps(_load_json(hooks_file))
        rels = re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\"\\ ]+)", blob)
        for rel in rels:
            if not os.path.exists(os.path.join(ip, rel)):
                missing.append(rel)
        broken = binding_problems(ip)
        unparsed = entry_parse_problems(ip, rels)
        add(
            "hooks-wired",
            not missing and not broken and not unparsed,
            "; ".join(
                part
                for part in (
                    f"missing: {missing}" if missing else "",
                    f"event_dispatch bindings: {broken}" if broken else "",
                    f"hook scripts: {unparsed}" if unparsed else "",
                )
                if part
            )
            or "all hook files present",
        )
    else:
        add("hooks-wired", False, "hooks/hooks.json absent from installed copy")

    # C7: the engine's moving parts are actually there. The plugin ships no
    # commands/ since 5.0.0 (skills replaced the launchers), so only agents
    # and skills are required.
    counts = count_assets(ip)
    add(
        "assets",
        counts["agents"] > 0 and counts["skills"] > 0,
        json.dumps(counts),
    )

    # C7b: Codex must discover the same skills and lifecycle hooks from this plugin.
    codex_ok, codex_detail = check_codex_wiring(ip)
    add("codex-wiring", codex_ok, codex_detail)

    # C8: no deprecated/renamed asset may shadow the live set anywhere
    stale = find_stale_assets(ip, clone, plugin_name)
    ctx["stale_assets"] = stale
    add(
        "stale-assets",
        not stale,
        f"{len(stale)} deprecated asset(s): {stale[:4]}" if stale else "none found",
    )

    # C9: the subagent-discipline wiring must be able to engage
    wiring = check_orchestration_wiring(ip)
    add(
        "orchestration-wiring",
        not wiring,
        "; ".join(wiring)
        if wiring
        else "tripwire sees Skill/Agent/Task and auto-marks",
    )

    # C10: explicit user outputStyle must not hide Atlas Orchestrator headers
    style_ok, style_detail = check_output_style()
    add("output-style", style_ok, style_detail)

    # Everything below is WARN-only and --hook prints failing non-warn checks only, so
    # the hook computes none of it (cmux subprocess, transcript glob, config reads).
    if HOOK_MODE:
        return

    # H5: WARN-only; a surface property, not an install fault.
    mod_ok, mod_detail = check_mod_surface()
    add("mod-surface", mod_ok, mod_detail, severity="warn")

    # C11: the project this doctor runs in should carry the atlas-tooling
    # routing block. WARN-severity: it does not count toward `failed`/exit
    # code or --hook's SessionStart warning, because it is a property of the
    # *consuming project*, not the plugin install, and would otherwise fire
    # on every unscaffolded repo a user opens.
    tooling_ok, tooling_detail = check_context_tooling()
    add("context-tooling", tooling_ok, tooling_detail, severity="warn")

    # C11b: the context tools are registered with Claude Code (config, not $PATH); WARN only.
    mcp_ok, mcp_detail = check_mcp_servers()
    add("context-mcp", mcp_ok, mcp_detail, severity="warn")

    # C11a: fixed per-turn prefix of a session and of atlas subagents; WARN
    # only, and never in --hook output (the hook prints failed non-warn checks).
    fp_ok, fp_detail = check_context_footprint()
    add("context-footprint", fp_ok, fp_detail, severity="warn")

    # C11b: omp cheap-tier roles; WARN-severity (omp-only, user config).
    mr_ok, mr_detail = check_omp_model_roles()
    add("omp-model-roles", mr_ok, mr_detail, severity="warn")

    # C13: cmux browser toolkit is optional (macOS + cmux); WARN-severity.
    cs_ok, cs_detail = check_cmux_socket()
    add("cmux-socket", cs_ok, cs_detail, severity="warn")
    cb_ok, cb_detail = check_cmux_browser_mcp()
    add("cmux-browser", cb_ok, cb_detail, severity="warn")


def install_checks(plugin_name="atlas"):
    results = []
    ctx = {}

    def add(cid, ok, detail, severity="fail"):
        results.append({"check": cid, "ok": ok, "detail": detail, "severity": severity})

    try:
        _, manifest = self_manifest()
    except Exception as e:  # manifest unreadable = cannot even self-describe
        add("self-manifest", False, f"cannot read own plugin.json: {e}")
        return results, ctx
    expected_repo = norm_repo(manifest.get("repository", ""))
    ctx["expected_repo"] = expected_repo

    installed_path = os.path.join(PLUGINS_DIR, "installed_plugins.json")
    markets_path = os.path.join(PLUGINS_DIR, "known_marketplaces.json")
    # Missing config is not an error by itself: synced / --plugin-dir loads have none.
    installed, markets, config_err = {}, {}, None
    try:
        installed = _load_json(installed_path)
        markets = _load_json(markets_path)
    except Exception as e:
        config_err = e
    key, reg = find_registration(installed, plugin_name)
    if not reg or not key:
        source, root = detect_load_source(plugin_name)
        if source:
            ctx["load_source"] = source
            add("registered", True, f"{plugin_name} loaded from {source} ({root})")
            for cid in (
                "marketplace-source",
                "clone-remote",
                "version-sync",
                "clone-fresh",
                "rollback",
                "install-path",
            ):
                add(cid, True, f"skipped: {source} load has no marketplace install")
            _content_checks(add, ctx, root, "", plugin_name)
            return results, ctx
        if config_err:
            add("config-readable", False, f"cannot read plugin config: {config_err}")
        else:
            add("registered", False, f"{plugin_name} not found in installed_plugins.json")
        return results, ctx
    if config_err:
        add("config-readable", False, f"cannot read plugin config: {config_err}")
        return results, ctx
    add("registered", True, f"{key} at {reg['version']}")
    _source_checkout_check(add, reg["version"])
    mkt_name = key.split("@", 1)[1]
    mkt = markets.get(mkt_name, {})
    ctx.update(key=key, reg=reg, mkt_name=mkt_name, mkt=mkt)

    # C1: marketplace source must be the canonical repo, not a fork
    # known_marketplaces.json stores the source as {"source": "github", "repo": "owner/name"}
    # or {"source": "directory", "path": "/local/path"} for local marketplaces
    src = mkt.get("source", {})
    accepted = (expected_repo, LEGACY_REPO_ALIAS)
    repo, url = src.get("repo", ""), src.get("url", "")
    # Claude Code resolves a github source by `repo`; a leftover `url` is unused.
    src_url = repo or url
    # Directory-sourced marketplaces have no repo URL; check the clone remote instead
    if not src_url and src.get("source") == "directory":
        add("marketplace-source", True, f"directory: {src.get('path', '?')}")
    elif norm_repo(repo) in accepted and url and norm_repo(url) not in accepted:
        add(
            "marketplace-source",
            False,
            f"{repo} (stale unused url field {url}; `atlas_doctor.py --fix` rewrites it)",
            severity="warn",
        )
    else:
        ok = norm_repo(src_url) in (expected_repo, LEGACY_REPO_ALIAS)
        add(
            "marketplace-source",
            ok,
            f"{src_url or 'MISSING'} (expected {expected_repo})",
        )

    # C2: the marketplace git clone's origin must match too
    clone = mkt.get("installLocation", "")
    ctx["clone"] = clone
    if clone and os.path.isdir(os.path.join(clone, ".git")):
        r = _git(["remote", "get-url", "origin"], clone)
        remote = r.stdout.strip()
        add(
            "clone-remote",
            norm_repo(remote) == expected_repo,
            f"{remote or r.stderr.strip()}",
        )
    else:
        add("clone-remote", False, f"marketplace clone missing at {clone or '?'}")

    # C3: installed version matches what the marketplace currently offers
    mkt_ver = marketplace_plugin_version(clone, plugin_name) if clone else None
    ctx["mkt_ver"] = mkt_ver
    if mkt_ver:
        add(
            "version-sync",
            reg["version"] == mkt_ver,
            f"installed {reg['version']}, marketplace {mkt_ver}",
        )
    else:
        add("version-sync", False, "marketplace copy has no readable plugin.json")

    # C3b: the clone itself may be behind GitHub (stale catalog => "already latest")
    fresh_ok, fresh_detail, fresh_sev = check_clone_fresh(
        clone, mkt_name, mkt, plugin_name, reg["version"]
    )
    add("clone-fresh", fresh_ok, fresh_detail, severity=fresh_sev)

    # C4: rollback tripwire - never accept a version below the high-water mark.
    # Read-only: the new floor is handed to main() via ctx and persisted only
    # by --fix / --hook, so a plain check never mutates state.
    try:
        state = _load_json(STATE_PATH) if os.path.exists(STATE_PATH) else {}
        if not isinstance(state, dict):
            raise ValueError("doctor state is not a JSON object")
    except Exception as e:  # corrupt state must not crash the check or the hook
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        state = {}
    floor = state.get(key, "0")
    if ver_tuple(reg["version"]) < ver_tuple(floor):
        add(
            "rollback",
            False,
            f"installed {reg['version']} is BELOW previously seen {floor} - "
            "a marketplace update downgraded this plugin",
        )
    else:
        add("rollback", True, f"{reg['version']} >= floor {floor}")
        state[key] = max(reg["version"], floor, key=ver_tuple)
        ctx["new_state"] = state

    # C5: install path is intact and not marked for garbage collection
    ip = reg.get("installPath", "")
    ip_mf = os.path.join(ip, ".claude-plugin", "plugin.json")
    if not os.path.exists(ip_mf):
        add("install-path", False, f"missing manifest under {ip}")
    elif os.path.exists(os.path.join(ip, ".orphaned_at")):
        add("install-path", False, f"{ip} is marked .orphaned_at (GC will delete it)")
    else:
        v = _load_json(ip_mf)["version"]
        add(
            "install-path",
            v == reg["version"],
            f"cache manifest {v} vs entry {reg['version']}",
        )
    ok, detail = check_content_drift("claude-code", ip, plugin_name)
    add("install-content", ok, detail, severity="warn")

    _content_checks(add, ctx, ip, clone, plugin_name)

    return results, ctx


def apply_fixes(ctx, plugin_name="atlas", trash_stamp=None):
    actions = []
    if ctx.get("load_source"):  # synced / --plugin-dir: nothing of ours to repair
        return [f"no-op: atlas loaded from {ctx['load_source']}, not a marketplace install"]
    expected = ctx.get("expected_repo")
    mkt_name, key, reg = ctx.get("mkt_name"), ctx.get("key"), ctx.get("reg")
    if not (expected and key):
        return ["cannot fix: context incomplete"]
    url = f"https://github.com/{expected}.git"

    markets_path = os.path.join(PLUGINS_DIR, "known_marketplaces.json")
    markets = _load_json(markets_path)
    # Also handle the "repo" format used by Claude Code's known_marketplaces.json
    # Claude Code resolves a marketplace by its "repo" field, so compare and write that field
    # first; "url" is only used for a source that has no repo field.
    src = markets[mkt_name]["source"]
    field = "repo" if (src.get("repo") or not src.get("url")) else "url"
    if norm_repo(src.get(field, "")) != expected:
        src[field] = expected if field == "repo" else url
        _save_json(markets_path, markets)
        actions.append(f"repointed marketplace source {field} to {src[field]}")

    clone = ctx.get("clone")
    if clone and os.path.isdir(os.path.join(clone, ".git")):
        def git_step(args):
            r = _git(args, clone)
            if r.returncode != 0:
                actions.append(
                    f"git {' '.join(args[:2])} failed in {clone}: "
                    f"{(r.stderr or r.stdout or '').strip()[:200]}; marketplace repair stopped"
                )
            return r.returncode == 0

        if not (
            git_step(["remote", "set-url", "origin", url]) and git_step(["fetch", "origin"])
        ):
            return actions
        branch = "main"
        r = _git(["symbolic-ref", "refs/remotes/origin/HEAD"], clone)
        if r.returncode == 0:
            branch = r.stdout.strip().rsplit("/", 1)[-1]
        # Never discard local work: a dirty tree or unpushed commits skip the reset.
        dirty = _git(["status", "--porcelain"], clone).stdout.strip()
        ahead = _git(["rev-list", "--count", f"origin/{branch}..HEAD"], clone).stdout.strip()
        if dirty or ahead not in ("", "0"):
            actions.append(
                f"skipped reset of marketplace clone {clone}: it has "
                f"{'uncommitted changes' if dirty else f'{ahead} commit(s) not on origin/{branch}'}; "
                f"review them, then run: git -C {clone} reset --hard origin/{branch}"
            )
        elif not git_step(["reset", "--hard", f"origin/{branch}"]):
            return actions
        else:
            actions.append(f"reset marketplace clone to origin/{branch}")

    mkt_ver = marketplace_plugin_version(clone, plugin_name)
    cur_ver_dir = (
        os.path.basename(reg.get("installPath", "").rstrip("/")) if reg else None
    )
    if mkt_ver and reg and reg["version"] != mkt_ver:
        # The Claude plugin cache and installed_plugins.json belong to the
        # installer: report the drift, never copy into or rewrite them.
        actions.append(
            f"{key} is registered at {reg['version']} but the marketplace has {mkt_ver}: "
            f"update or reinstall the plugin from the marketplace"
        )

    # omp keeps its own registry and cache; repair drift the same way.
    omp_reg_path = os.path.join(_omp_plugins_dir(), "installed_plugins.json")
    if mkt_ver and os.path.exists(omp_reg_path):
        omp_installed = _load_json(omp_reg_path)
        _, oreg = find_registration(omp_installed, plugin_name)
        if oreg and oreg.get("version") != mkt_ver:
            omp_dir = os.path.join(
                _omp_plugins_dir(),
                "cache",
                "plugins",
                f"{mkt_name}___{plugin_name}___{mkt_ver}",
            )
            if not os.path.exists(
                os.path.join(omp_dir, ".claude-plugin", "plugin.json")
            ):
                shutil.copytree(
                    os.path.join(clone, "plugins", plugin_name),
                    omp_dir,
                    dirs_exist_ok=True,
                )
            oreg.update(installPath=omp_dir, version=mkt_ver)
            _save_json(omp_reg_path, omp_installed)
            actions.append(f"re-registered omp {plugin_name} at {mkt_ver}")
    actions += quarantine_omp_orphans(plugin_name, trash_stamp)

    # Quarantine every cached version dir the registry no longer points at.
    plugin_cache = os.path.join(PLUGINS_DIR, "cache", mkt_name, plugin_name)
    stale = list(ctx.get("stale_assets") or [])
    if cur_ver_dir and os.path.isdir(plugin_cache):
        stale += [
            os.path.join(plugin_cache, v)
            for v in os.listdir(plugin_cache)
            if v != cur_ver_dir and os.path.isdir(os.path.join(plugin_cache, v))
        ]
    if stale:
        stamp = trash_stamp if trash_stamp is not None else int(time.time())
        trash = os.path.join(PLUGINS_DIR, f"{TRASH_PREFIX}{stamp}")
        os.makedirs(trash, exist_ok=True)
        for p in stale:
            dest = os.path.join(trash, os.path.basename(p.rstrip("/")))
            try:
                shutil.move(p, dest)
                actions.append(f"quarantined stale asset {p} -> {dest}")
            except Exception as e:
                actions.append(f"could not quarantine {p}: {e}")
        # M20: cap per-run trash dirs so they do not accumulate unbounded.
        pruned = cap_trash_dirs(PLUGINS_DIR)
        if pruned:
            actions.append(f"capped trash dirs: removed {pruned} old")

    if reg:
        orphan = os.path.join(reg.get("installPath", ""), ".orphaned_at")
        for path in {
            orphan,
            os.path.join(
                PLUGINS_DIR,
                "cache",
                mkt_name,
                plugin_name,
                mkt_ver or "",
                ".orphaned_at",
            ),
        }:
            if path and os.path.exists(path):
                os.remove(path)
                actions.append(f"cleared {path}")
    # M22: record what this fix run did so there is an audit trail.
    record_maintenance("fix", {"actions": actions})
    return actions


def _status(r: dict) -> str:
    return "PASS" if r["ok"] else ("WARN" if r.get("severity") == "warn" else "FAIL")


def _not_applicable(r: dict) -> bool:
    """A passing check that did not run here: `skipped: ...`, `...; skipped`, `(n/a)`."""
    d = str(r.get("detail") or "")
    return bool(r["ok"]) and (d.startswith("skipped") or d.endswith("skipped") or "(n/a)" in d)


def render_report(
    results: list,
    failed: list,
    plugin: str,
    verbose: bool = False,
    width: int = 100,
    color: bool = False,
) -> list:
    """The human report: a title, FAIL rows, WARN rows, one folded line for the
    passing checks, one for the not-applicable ones (--verbose lists every row),
    then the verdict with the counts. Details wrap to `width` at the detail
    column; `color` wraps the mark and status word in ANSI, nothing else."""
    import textwrap

    reset = "\x1b[0m"

    def paint(code: str, text: str) -> str:
        return f"{code}{text}{reset}" if color else text

    red, yellow, green, dim, bold = "\x1b[31m", "\x1b[33m", "\x1b[32m", "\x1b[2m", "\x1b[1m"
    na = [r for r in results if _not_applicable(r)]
    passed = [r for r in results if _status(r) == "PASS" and not _not_applicable(r)]
    warns = [r for r in results if _status(r) == "WARN"]
    fails = [r for r in results if _status(r) == "FAIL"]
    check_w = 20
    lead = len("  ✗ FAIL  ") + check_w + 2
    detail_w = max(20, width - lead)

    def row(mark: str, word: str, code: str, r: dict) -> list:
        wrapped = textwrap.wrap(
            str(r.get("detail") or ""), width=detail_w, break_long_words=False, break_on_hyphens=False
        ) or [""]
        head = f"  {paint(code, f'{mark} {word}')}  {r['check']:{check_w}}  "
        out = [(head + wrapped[0]).rstrip()]
        out += [" " * lead + w for w in wrapped[1:]]
        return out

    def fold(text: str) -> list:
        return textwrap.wrap(
            text, width=width, initial_indent="  ", subsequent_indent="    ",
            break_long_words=False, break_on_hyphens=False,
        )

    lines = [f"Atlas doctor  ·  {plugin}", ""]
    for r in fails:
        lines += row("✗", "FAIL", red, r)
    for r in warns:
        lines += row("!", "WARN", yellow, r)
    if verbose:
        for r in results:
            if _status(r) == "PASS" and not _not_applicable(r):
                lines += row("✓", "PASS", green, r)
        for r in na:
            lines += row("·", "SKIP", dim, r)
    else:
        if passed:
            noun = "check passes" if len(passed) == 1 else "checks pass"
            summary = fold(f"✓ {len(passed)} {noun}: " + ", ".join(r["check"] for r in passed))
            summary[0] = summary[0].replace("✓", paint(green, "✓"), 1)
            lines += summary
        if na:
            lines.append(paint(dim, f"  · {len(na)} not applicable here; --verbose lists them"))
    tally = f"{len(passed)} pass, {len(warns)} warnings, {len(fails)} failures, {len(na)} not applicable"
    # A warning never fails the run, but "Healthy" above a WARN row misreports it (baseline D7): name the warnings.
    verdict = (
        f"{len(failed)} problem(s) need attention"
        if failed
        else f"{len(warns)} warning(s) to review"
        if warns
        else "Healthy"
    )
    lines += ["", f"{paint(bold, verdict)}  ·  {tally}"]
    return lines


def purge_tmp_projects(conn, apply=False):
    """Remove `projects` rows that register_project would refuse as temp dirs and that nothing
    references. References held only by temp sessions are ignored, so the dry run (before the
    session purge has deleted them) matches --apply. Returns the row count."""
    tmp_sql, tmp_args = atlas_db.tmp_sessions_sql()
    purged = {*atlas_db._SESSION_CHILD_TABLES, "runs", "session_logs"}
    used = set()
    for table in ("runs", "session_logs", "facets", "asset_verdicts"):
        sql = f"SELECT project_id FROM {table}"  # noqa: S608  # literal table names
        if table in purged:
            sql += f" WHERE session_id IS NULL OR session_id NOT IN ({tmp_sql})"
        used.update(r[0] for r in conn.execute(sql, tmp_args if table in purged else []))
    # not_a_project_root also rejects exactly $HOME and ~/Downloads, which are not temp dirs
    home = os.path.realpath(os.path.expanduser("~"))
    keep = (home, os.path.join(home, "Downloads"))
    ids = [
        (pid,)
        for pid, root in conn.execute("SELECT id, root_path FROM projects").fetchall()
        if pid not in used
        and root
        and os.path.realpath(root) not in keep
        and atlas_db.not_a_project_root(root, conn)
    ]
    if apply:
        conn.executemany("DELETE FROM projects WHERE id=?", ids)
        conn.commit()
    return len(ids)


def _run_eval_gap(conn):
    """(coverage rows, lines) when the run-eval miner has no open finding, so that its silence
    is not read as a good result. None when it has one."""
    if any((r["fingerprint"] or "").startswith("run_eval_root_cause:")
           for r in atlas_db.list_findings(conn, status="open")):
        return None
    try:
        import atlas_run_eval  # lazy: it needs the judge's rubrics

        return atlas_run_eval.coverage(conn), atlas_run_eval.coverage_lines(conn)
    except Exception as exc:  # noqa: BLE001
        return [], [f"run evals: coverage unavailable, not a clean result: {exc}"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="atlas plugin health check")
    ap.add_argument("--fix", action="store_true", help="repair what CHECK finds")
    ap.add_argument(
        "--verbose", action="store_true", help="list every check, including the not-applicable ones"
    )
    ap.add_argument(
        "--hook",
        action="store_true",
        help="SessionStart mode: warn only, always exit 0",
    )
    ap.add_argument(
        "--update-check",
        action="store_true",
        help="background probe: record the published plugin version for the boot notice",
    )
    ap.add_argument(
        "--purge",
        action="store_true",
        help="purge atlas.db telemetry tables to the row cap and exit",
    )
    ap.add_argument(
        "--purge-cap",
        type=int,
        default=None,
        help=f"row cap for --purge (default: {TELEMETRY_ROW_CAP})",
    )
    ap.add_argument(
        "--purge-tmp-sessions",
        action="store_true",
        help="remove test/benchmark sessions whose transcript is under the OS "
        "temp dir, then unreferenced temp-dir project rows (dry run unless --apply)",
    )
    ap.add_argument(
        "--apply",
        action="store_true",
        help="make --purge-tmp-sessions delete / --redact-history rewrite",
    )
    ap.add_argument(
        "--redact-history",
        action="store_true",
        help="run the secret/NPI redactor over messages, prompts, tool_calls, "
        "session_logs and memory files (dry run with counts unless --apply)",
    )
    ap.add_argument("--plugin", default="atlas")

    # --- self-improvement loop (the /atlas-doctor skill drives these) ---
    ap.add_argument(
        "--mine", action="store_true", help="run all finding miners and upsert results"
    )
    ap.add_argument(
        "--list-findings",
        action="store_true",
        help="print findings (optionally filtered by --status)",
    )
    ap.add_argument("--status", default=None, help="filter for --list-findings")
    ap.add_argument(
        "--set-status",
        nargs=2,
        metavar=("FINDING_ID", "STATUS"),
        help="transition a finding: " + "|".join(atlas_db.FINDING_STATUSES),
    )
    ap.add_argument(
        "--baseline",
        metavar="FINDING_ID",
        type=int,
        help="record an improvement baseline for an applied finding",
    )
    ap.add_argument("--metric", default=None, help="metric label for --baseline")
    ap.add_argument(
        "--target", type=float, default=None, help="target value for --baseline"
    )
    ap.add_argument(
        "--after",
        type=int,
        default=DEFAULT_MEASURE_AFTER,
        help="runs to wait before --remeasure is due (default: 5)",
    )
    ap.add_argument("--note", default=None, help="free-text note for --baseline")
    ap.add_argument(
        "--run-id", type=int, default=0, help="run id to attach --baseline to"
    )
    ap.add_argument(
        "--remeasure",
        action="store_true",
        help="remeasure every improvement due (measure_after_runs elapsed)",
    )
    ap.add_argument(
        "--ledger",
        action="store_true",
        help="print the improvement ledger counts and each regressed row's windows",
    )
    ap.add_argument(
        "--pending-facets",
        type=int,
        nargs="?",
        const=50,
        default=None,
        metavar="LIMIT",
        help="print facets rows pending LLM enrichment (default limit 50)",
    )
    ap.add_argument(
        "--enrich-facet",
        nargs=2,
        default=None,
        metavar=("SESSION_ID", "JSON"),
        help="write LLM-judged facet columns for one session and mark it enriched "
        "(enriched_at is set automatically unless the JSON supplies it), e.g. "
        '--enrich-facet abc123 \'{"primary_success":"...","brief_summary":"..."}\'',
    )
    ap.add_argument(
        "--json", action="store_true", help="machine-readable output for the above"
    )
    args = ap.parse_args(argv)

    if args.enrich_facet:
        session_id, payload = args.enrich_facet
        try:
            fields = json.loads(payload)
        except (json.JSONDecodeError, ValueError) as exc:
            print("--enrich-facet: JSON is not parseable: %s" % exc, file=sys.stderr)
            return 2
        if not isinstance(fields, dict) or not fields:
            print("--enrich-facet: expected a non-empty JSON object", file=sys.stderr)
            return 2
        unknown = sorted(set(fields) - set(atlas_db.FACET_COLUMNS))
        if unknown:
            print(
                "--enrich-facet: unknown facet column(s): %s" % unknown, file=sys.stderr
            )
            return 2
        if fields.get("outcome") is not None:
            outcome = atlas_db.canonical_outcome(fields["outcome"])
            if outcome is None:
                print(
                    "--enrich-facet: unknown outcome %r; allowed: %s"
                    % (fields["outcome"], ", ".join(atlas_db.OUTCOMES)),
                    file=sys.stderr,
                )
                return 2
            fields["outcome"] = outcome
        conn = atlas_db.connect()
        atlas_db.init(conn)
        # enriched_at is what retires a row from --pending-facets; stamp it here
        # so a caller that only supplies the judged columns does not leave the
        # row pending forever. A caller-supplied value still wins.
        fields.setdefault("enriched_at", time.time())
        atlas_db.upsert_facet(conn, session_id, **fields)
        conn.close()
        print(json.dumps({"session_id": session_id, "written": sorted(fields)}))
        return 0

    if args.redact_history:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = redact_history(conn, apply=args.apply)
        conn.close()
        verb = "REDACTED" if args.apply else "WOULD REDACT (dry run; pass --apply)"
        print(f"{verb}: {json.dumps(counts)}")
        return 0

    if args.mine:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = mine(conn, self_manifest()[0])
        spike = gate_block_spike(conn)
        gap = _run_eval_gap(conn)
        conn.close()
        if args.json:
            print(json.dumps({**counts, "run_eval_coverage": gap[0]} if gap else counts, indent=2))
        else:
            print(counts)
            if gap:
                print("\n".join(gap[1]))
        # stderr under --json keeps stdout a single parseable document
        print(
            "gate_block spike: " + json.dumps(spike),
            file=sys.stderr if args.json else sys.stdout,
        )
        return 0

    if args.list_findings:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        rows = atlas_db.list_findings(conn, status=args.status)
        gap = _run_eval_gap(conn)
        conn.close()
        if args.json:
            print(json.dumps(rows, indent=2))
            if gap:  # stdout stays the findings list
                print(json.dumps({"run_eval_coverage": gap[0], "summary": gap[1]}), file=sys.stderr)
        else:
            for r in rows:
                print(
                    f"[{r['id']}] {r['status']:10} {r['severity']:4} "
                    f"{r['dimension']:24} {r['title']}"
                )
            if gap:
                print("\n".join(gap[1]))
        return 0

    if args.set_status:
        try:
            finding_id, status = int(args.set_status[0]), args.set_status[1]
        except ValueError:
            print(f"--set-status: finding id must be an integer, got {args.set_status[0]!r}")
            return 2
        if status not in atlas_db.FINDING_STATUSES:
            print(
                f"--set-status: unknown status {status!r}; expected one of "
                + ", ".join(atlas_db.FINDING_STATUSES)
            )
            return 2
        conn = atlas_db.connect()
        atlas_db.init(conn)
        now = time.time()
        updated = atlas_db.set_finding_status(
            conn,
            finding_id,
            status,
            decided_at=now if status in ("accepted", "rejected", "verified") else None,
            applied_at=now if status == "applied" else None,
        )
        conn.close()
        if not updated:
            print(f"--set-status: no finding with id {finding_id}")
            return 1
        print(f"finding {finding_id} -> {status}")
        return 0

    if args.baseline is not None:
        if not args.metric or args.target is None:
            print("--baseline requires --metric and --target")
            return 2
        conn = atlas_db.connect()
        atlas_db.init(conn)
        finding = atlas_db.get_finding(conn, args.baseline)
        if finding is None:
            print(f"no finding with id {args.baseline}")
            conn.close()
            return 2
        imp_id, state = record_baseline(
            conn, args.baseline, args.metric, args.target, run_id=args.run_id,
            after=args.after, note=args.note, root=self_manifest()[0],
        )
        if state == "not_reproducible":
            print(
                f"finding {args.baseline}: metric not reproducible now; no baseline recorded"
            )
            conn.close()
            return 2
        row = atlas_db._rows(
            conn.execute("SELECT * FROM improvements WHERE id=?", (imp_id,))
        )[0]
        conn.close()
        if state == NOT_MEASURED:
            print(
                f"improvement {imp_id}: finding {args.baseline} not-measured "
                f"({row['verdict_reason']})"
            )
            return 0
        when = (
            f", measurable {_day(row['measurable_at'])} (before-window "
            f"{_day(row['baseline_window_start'])}..{_day(row['baseline_window_end'])})"
            if row.get("measurable_at") is not None
            else ""
        )
        print(
            f"improvement {imp_id}: finding {args.baseline} "
            f"baseline={row['baseline_value']} target={args.target} "
            f"(remeasure after {args.after} runs{when})"
        )
        return 0

    if args.ledger:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        backfill_unmeasurable_reasons(conn)
        print(format_ledger(conn))
        conn.close()
        return 0

    if args.remeasure:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        backfill_unmeasurable_reasons(conn)
        updated = remeasure(conn, self_manifest()[0])
        ledger_text = format_ledger(conn)
        conn.close()
        if args.json:
            print(json.dumps(updated, indent=2))
        else:
            for u in updated:
                if u.get("rebaselined_as"):
                    print(
                        f"improvement {u['id']} (finding {u['finding_id']}): baseline "
                        f"unit {u['old_unit']} -> {u['new_unit']}: "
                        f"re-baselined as #{u['rebaselined_as']} = "
                        f"{u['rebaselined_value']} (verdict {u['verdict'] or 'kept'})"
                    )
                    continue
                print(
                    f"improvement {u['id']} (finding {u['finding_id']}): "
                    f"{u['baseline_value']} -> {u['remeasured_value']} "
                    f"({u['verdict']})"
                )
            if not updated:
                print("no improvements due for remeasurement")
            print(ledger_text)
        return 0

    if args.pending_facets is not None:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        rows = atlas_db.pending_facets(conn, limit=args.pending_facets)
        conn.close()
        print(json.dumps(rows, indent=2))
        return 0

    if args.purge_tmp_sessions:
        conn = atlas_db.connect()
        atlas_db.init(conn)
        counts = atlas_db.purge_tmp_sessions(conn, apply=args.apply)
        counts["projects"] = purge_tmp_projects(conn, apply=args.apply)
        conn.close()
        verb = "DELETED" if args.apply else "WOULD DELETE (dry run; pass --apply)"
        print(f"{verb}: {json.dumps(counts)}")
        return 0

    if args.update_check:
        return run_update_check(args.plugin)

    if args.purge:
        # M21/M22: trim telemetry oldest-first to the cap and record the run.
        summary = purge_telemetry(row_cap=args.purge_cap or TELEMETRY_ROW_CAP)
        record_maintenance("purge", {"tables": summary})
        for table, s in summary.items():
            print(
                f"PURGE {table}: {s['before']} -> {s['after']} (dropped {s['dropped']})"
            )
        return 0

    global HOOK_MODE
    if args.hook and not args.fix:
        if _hook_stamp_fresh(args.plugin):
            return 0
        HOOK_MODE = True
    try:
        results, ctx = run_checks(args.plugin)
    except Exception as e:
        if not args.hook:
            raise
        import atlas_faults

        atlas_faults.record("atlas_doctor", e)
        record_hook_verdict(args.plugin, [{"check": "run_checks"}])
        return 0
    finally:
        HOOK_MODE = False  # the light mode covers only the first run_checks
    failed = [r for r in results if not r["ok"] and r.get("severity") != "warn"]

    if args.fix and failed:
        for a in apply_fixes(ctx, args.plugin):
            print(f"FIX: {a}")
        results, ctx = run_checks(args.plugin)  # VERIFY
        failed = [r for r in results if not r["ok"] and r.get("severity") != "warn"]

    if args.fix:
        # own branch: the check is severity "warn", so `failed` never holds it
        for a in quarantine_omp_orphans(args.plugin):  # warn-only drift: apply_fixes may not have run
            print(f"FIX: {a}")
        print(f"FIX: {fix_context_tooling()}")
        for line in fix_display():
            print(f"FIX: {line}")
        results = [r for r in results if not r["check"].startswith("display-")]
        results += display_checks(plugin_name=args.plugin)  # VERIFY the display fixes
        for line in fix_claude_settings():
            print(f"FIX: {line}")
        results = [r for r in results if r["check"] != "claude-settings"]
        results.append(claude_settings_check())  # VERIFY the settings merge
        fix_layout_all(_project_dir())

    if not args.hook:
        results = results + layout_checks(_project_dir())

    if (args.hook or args.fix) and ctx.get("new_state"):
        try:
            _save_json(STATE_PATH, ctx["new_state"])
        except OSError as e:
            import atlas_faults

            atlas_faults.record("atlas_doctor", e)

    if args.hook:
        for line in hook_layout_notes(_project_dir()):
            print(line)
        record_hook_verdict(args.plugin, failed)
        detail = "; ".join(f"{r['check']}: {r['detail']}" for r in failed)
        sig = hashlib.sha256(detail.encode()).hexdigest()[:16] if failed else None
        due, prev_t = _hook_warn_due(args.plugin, sig) if failed else (False, None)
        _hook_stamp_write(args.plugin, not failed, sig, prev_t)
        if failed and due:
            print(
                f"ATLAS-DOCTOR WARNING: {args.plugin} plugin is unhealthy - "
                + detail
                + f". {recommended_remedy(failed, ctx, args.plugin)}"
                + (", then /reload-plugins." if _harness() == "claude" else ".")
            )
        return 0

    width = min(shutil.get_terminal_size((100, 24)).columns, 120)
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    for line in render_report(
        results, failed, args.plugin, verbose=args.verbose, width=width, color=color
    ):
        print(line)
    return 0 if not failed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        if "--hook" in sys.argv:  # never crash a hook chain; leave a trace
            import atlas_faults

            atlas_faults.record("atlas_doctor", e)
            sys.exit(0)
        print(f"atlas_doctor internal error: {e}")
        sys.exit(2)
