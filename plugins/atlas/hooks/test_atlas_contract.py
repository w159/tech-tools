"""Atlas behavioral contract -- the deterministic replacement for a verifier subagent.

Every assertion here is something an adversarial atlas:verifier used to be
dispatched to check by hand: did the change actually land, does the hook really
behave that way, do the docs still match the code. A test run answers all of it
in under a second and cannot hallucinate, get captured by a hook, or return a
narrative instead of a verdict.

Run this as the verification step. Dispatch a verifier subagent only for a claim
no test can express.

Stdlib only, no network, no fixtures.
"""

from __future__ import annotations

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = HOOKS_DIR.parent
REPO_ROOT = PLUGIN_ROOT.parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
HOOKS_JSON = HOOKS_DIR / "hooks.json"
OUTPUT_STYLE = PLUGIN_ROOT / "output-styles" / "atlas-orchestrator.md"

GIT_ENV = dict(
    os.environ,
    GIT_AUTHOR_NAME="t",
    GIT_AUTHOR_EMAIL="t@t",
    GIT_COMMITTER_NAME="t",
    GIT_COMMITTER_EMAIL="t@t",
)


SOURCE_TREE_SKIP = "needs the marketplace source tree"


def _has_source_tree() -> bool:
    """True when this file sits in the marketplace checkout, not in an installed copy of plugins/atlas."""
    return (REPO_ROOT / ".claude-plugin" / "marketplace.json").is_file()


def _needs_source_tree(fn):
    """Skip a test that reads a repo-level file (marketplace.json, root README, scripts/, docs/, a sibling plugin)
    when only the plugin is present. The check runs per call, so a test can patch `_has_source_tree`."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if not _has_source_tree():
            raise unittest.SkipTest(SOURCE_TREE_SKIP)
        return fn(*args, **kwargs)

    wrapper._needs_source_tree = True
    return wrapper


def _needs_source_tree_class(cls):
    """Same for a whole class whose setUp reads a repo-level file."""
    cls.setUp = _needs_source_tree(cls.setUp)
    cls._needs_source_tree = True
    return cls


def _hooks_config() -> dict:
    return json.loads(HOOKS_JSON.read_text(encoding="utf-8"))["hooks"]


def _commands_for(event: str) -> list:
    """Every command string bound to one lifecycle event."""
    out = []
    for matcher in _hooks_config().get(event, []):
        for hook in matcher.get("hooks", []):
            out.append(hook.get("command", ""))
    return out


def _dispatched() -> list:
    """(event, hook name, matcher) for every hook event_dispatch.py runs in-process."""
    sys.path.insert(0, str(HOOKS_DIR))
    import event_dispatch

    return [
        (event, name, matcher)
        for event, bindings in event_dispatch.BINDINGS.items()
        for name, matcher, _ in bindings
    ]


def _script_paths() -> list:
    """Resolve every ${CLAUDE_PLUGIN_ROOT}-relative script hooks.json references, plus the hook
    programs event_dispatch.py runs in-process (wired through it, not by hooks.json itself)."""
    paths = []
    for event in _hooks_config():
        for cmd in _commands_for(event):
            for token in cmd.split():
                token = token.strip('"')
                if token.endswith((".py", ".sh")):
                    paths.append(
                        Path(token.replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN_ROOT)))
                    )
    paths.extend(HOOKS_DIR / (name + ".py") for _, name, _ in _dispatched())
    return paths


def _run_hook(script: str, payload, cwd=None, db=None, hookstate=None):
    """Invoke a hook exactly as Claude Code does: JSON on stdin, read stdout.

    `db` points ATLAS_DB at a throwaway sqlite file so a test never reads or
    writes the developer's real ~/.atlas/atlas.db. `ATLAS_HOOKSTATE_DIR` is
    always isolated to a fresh tmpdir too (override with `hookstate` for a
    caller that wants to inspect/reuse the same state across calls) -- fixed
    literal session ids repeat across test methods and across repeated test
    runs, and atlas_hook_guard's circuit breaker persists to disk keyed by
    session id: without this, enough repeated runs permanently silence
    completion_gate.py for that session id in the developer's real
    ~/.atlas/hookstate/, not just in this process.
    """
    env = dict(os.environ, ATLAS_DASHBOARD="off")
    if db is not None:
        env["ATLAS_DB"] = str(db)
    state_ctx = (
        contextlib.nullcontext(hookstate)
        if hookstate is not None
        else tempfile.TemporaryDirectory()
    )
    with state_ctx as state_dir:
        env["ATLAS_HOOKSTATE_DIR"] = state_dir
        return subprocess.run(
            [sys.executable, str(HOOKS_DIR / script)],
            input=payload if isinstance(payload, str) else json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=cwd,
            env=env,
        )


def _mkrepo(with_docs=True):
    """A throwaway git repo with one committed code file and a docs/ tree."""
    tmp = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
    if with_docs:
        os.makedirs(os.path.join(tmp, "docs"), exist_ok=True)
        for name in ("CHANGELOG.md", "ROADMAP.md"):
            Path(tmp, "docs", name).write_text("# %s\n" % name, encoding="utf-8")
    Path(tmp, "README.md").write_text("# readme\n", encoding="utf-8")
    Path(tmp, "app.py").write_text("0\n", encoding="utf-8")
    subprocess.run(["git", "-C", tmp, "add", "-A"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", tmp, "commit", "-qm", "init"],
        check=True,
        capture_output=True,
        env=GIT_ENV,
    )
    return tmp


def _mkorchestrating_repo(session_id, with_telemetry):
    """A throwaway repo plus its own atlas.db, with this session flagged
    orchestrating -- the only state in which the gate evaluates anything.

    with_telemetry=True logs one non-write tool call, so the run's "wrote no
    files" is real data. False leaves the run with nothing logged at all, which
    is the telemetry-never-landed case the git fallback exists for.
    """
    repo = _mkrepo()
    db = os.path.join(repo, "atlas.db")
    sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))
    import atlas_db

    conn = atlas_db.connect(db)
    atlas_db.init(conn)
    rid = atlas_db.mark_orchestrating(conn, session_id, cwd=repo)
    if with_telemetry:
        atlas_db.log_event(conn, rid, "Read", "main", 0, path="app.py")
    conn.close()
    return repo, db


class WiringContract(unittest.TestCase):
    def test_no_core_prints_the_unset_plugin_root_placeholder(self):
        """Deny text runs in a shell where ${CLAUDE_PLUGIN_ROOT} is unset, so a string literal that
        spells `${CLAUDE_PLUGIN_ROOT}/scripts` prints a command that cannot run. Comments and
        docstrings are exempt (they are not printed)."""
        import ast

        bad = []
        for path in sorted(HOOKS_DIR.glob("*_core.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            docs = {
                id(n.value)
                for n in ast.walk(tree)
                if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
            }
            for n in ast.walk(tree):
                if (
                    isinstance(n, ast.Constant)
                    and isinstance(n.value, str)
                    and id(n) not in docs
                    and "${CLAUDE_PLUGIN_ROOT}/scripts" in n.value
                ):
                    bad.append(f"{path.name}:{n.lineno}")
        self.assertEqual(bad, [])

    """hooks.json is internally consistent and points at real files."""

    def test_hooks_json_parses(self):
        self.assertIsInstance(_hooks_config(), dict)

    def test_every_referenced_script_exists(self):
        missing = [str(p) for p in _script_paths() if not p.is_file()]
        self.assertEqual(missing, [], "hooks.json references missing scripts")

    def test_every_hook_entry_applies_store_knobs_before_local_imports(self):
        """Saved dashboard knobs must reach already-running sessions: each entry applies
        the Atlas store before it imports any atlas module (core modules read knobs)."""
        entries = sorted({p for p in _script_paths() if p.suffix == ".py"})
        self.assertEqual(len(entries), 21, [p.name for p in entries])
        call = "atlas_env.apply_store_env()"
        bad = []
        for path in entries:
            lines = path.read_text("utf-8").splitlines()
            at = next((i for i, ln in enumerate(lines) if ln.strip() == call), None)
            first_local = next(
                (
                    i
                    for i, ln in enumerate(lines)
                    for m in [re.match(r"(?:import|from)\s+(\w+)", ln)]
                    if m
                    and m.group(1) not in sys.stdlib_module_names
                    and m.group(1) not in ("atlas_env", "__future__")
                ),
                None,
            )
            if at is None or (first_local is not None and at > first_local):
                bad.append(path.name)
        self.assertEqual(bad, [], "entries must call atlas_env.apply_store_env() first")

    def test_no_hook_creates_skills_or_commands(self):
        """Auto-generated skills were removed; nothing may recreate them.

        Guards the user's absolute rule: no hook writes a SKILL.md.
        """
        for path in HOOKS_DIR.glob("*.py"):
            if path.name.startswith("test_"):
                continue
            body = path.read_text(encoding="utf-8")
            self.assertNotIn("SKILL.md", body, "%s writes a skill file" % path.name)
            self.assertNotIn(
                "skill_factory", body, "%s calls the skill factory" % path.name
            )
        self.assertNotIn("auto_skill", json.dumps(_hooks_config()))

    def test_no_script_writes_a_skill_either(self):
        """The rule covers scripts, not just hooks.

        auto_skill.py was unwired in 5.5.0 but scripts/skill_factory.py -- the
        thing that actually wrote the SKILL.md files -- survived, callable by
        anything. Deleted in 5.6.0; this keeps it deleted.
        """
        self.assertFalse(
            (PLUGIN_ROOT / "scripts" / "skill_factory.py").exists(),
            "the skill factory is back",
        )
        # Reading SKILL.md is fine (the asset auditor inventories them). Writing
        # one is the banned act, so look for a write on a SKILL.md line.
        for path in (PLUGIN_ROOT / "scripts").glob("*.py"):
            if path.name.startswith("test_"):
                continue
            for lineno, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), 1
            ):
                if "SKILL.md" not in line:
                    continue
                self.assertNotRegex(
                    line,
                    r"write_text|writelines|\.write\(|open\([^)]*['\"][wa]",
                    "%s:%d writes a skill file" % (path.name, lineno),
                )

    def test_subagent_stop_injects_no_instructions(self):
        """A hook that speaks on SubagentStop hijacks the agent's final reply.

        Measured: four of six dispatches answered the nudge instead of their
        task. Only silent capture hooks may bind here, with one exception:
        worker_report_gate.py is the sole exception. It speaks only when an
        atlas worker's final message is not the fixed report container, at
        most once per agent, and its reason is a one-line format correction
        asking for that same report (it injects no new instruction). The
        guarantees are pinned in test_worker_report_gate.py.
        """
        allowed = {"ingest_session.py", "memory_capture.py", "worker_report_gate.py"}
        bound = {
            Path(c.split()[-1].strip('"')).name for c in _commands_for("SubagentStop")
        }
        self.assertTrue(
            bound <= allowed,
            "instruction-injecting hook bound to SubagentStop: %s" % (bound - allowed),
        )


class CompletionGateContract(unittest.TestCase):
    """The Stop gate speaks only when it blocks."""

    def test_silent_when_run_shipped_no_code(self):
        """A research-only run must pass with EMPTY output.

        Narrating on a pass forces another assistant turn, which is what
        buried the user's decision points.
        """
        repo = _mkrepo()
        res = _run_hook(
            "completion_gate.py", {"cwd": repo, "session_id": "s1"}, cwd=repo
        )
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout.strip(), "", "gate narrated on a passing run")

    def test_gate_falls_back_to_git_when_the_db_has_no_run_row(self):
        """Closed gap: a session whose telemetry never landed is still gated.

        Conditions (a), (b), (f) and (g) key off _run_written_paths(). With no
        run row there is no data to trust, so the gate reads the git working
        tree instead. Without this fallback such a session got a gate that
        enforced only "the docs files exist" -- the skipped-reads-as-passed
        failure mode -- and unverified code shipped through the hole.
        """
        repo, db = _mkorchestrating_repo(session_id="no-such-run", with_telemetry=False)
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        res = _run_hook(
            "completion_gate.py",
            {"cwd": repo, "session_id": "no-such-run"},
            cwd=repo,
            db=db,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("Definition-of-done gate", res.stdout)

    def test_gate_trusts_a_run_row_that_reports_no_writes(self):
        """The fallback must not resurrect the dirty-tree false block.

        A run row saying "this run wrote nothing" is real data. An unrelated
        dirty tree from an earlier session is not this run's problem.
        """
        repo, db = _mkorchestrating_repo(session_id="s-quiet", with_telemetry=True)
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        res = _run_hook(
            "completion_gate.py",
            {"cwd": repo, "session_id": "s-quiet"},
            cwd=repo,
            db=db,
        )
        self.assertEqual(res.stdout.strip(), "", "dirty tree blocked a quiet run")

    def test_a_block_is_recorded_as_a_friction_event(self):
        """A gate block must be measurable, not just printed and forgotten.

        facets.gate_block_count is derived from these rows; before this it was
        permanently NULL because nothing ever wrote one.
        """
        import sqlite3

        repo, db = _mkorchestrating_repo(session_id="s-block", with_telemetry=False)
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        _run_hook(
            "completion_gate.py",
            {"cwd": repo, "session_id": "s-block"},
            cwd=repo,
            db=db,
        )
        conn = sqlite3.connect(db)
        rows = conn.execute(
            "SELECT category, snippet FROM friction_events WHERE session_id=?",
            ("s-block",),
        ).fetchall()
        conn.close()
        self.assertEqual([r[0] for r in rows], ["gate_block"])
        self.assertIn("conditions:", rows[0][1])

    def test_a_block_row_carries_the_failed_condition_letters(self):
        import sqlite3

        repo, db = _mkorchestrating_repo(session_id="s-letter", with_telemetry=False)
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        _run_hook(
            "completion_gate.py",
            {"cwd": repo, "session_id": "s-letter"},
            cwd=repo,
            db=db,
        )
        conn = sqlite3.connect(db)
        row = conn.execute(
            "SELECT snippet, gate_letter, tool_name, role FROM friction_events "
            "WHERE session_id=? AND category='gate_block'",
            ("s-letter",),
        ).fetchone()
        conn.close()
        letters = row[0].split()[1]  # "conditions: <letters> (<names>)"
        self.assertTrue(letters)
        self.assertEqual(row[1], letters)
        self.assertEqual((row[2], row[3]), (None, None))

    def test_no_docs_tree_is_a_noop(self):
        repo = _mkrepo(with_docs=False)
        res = _run_hook(
            "completion_gate.py", {"cwd": repo, "session_id": "s3"}, cwd=repo
        )
        self.assertEqual(res.stdout.strip(), "")

    def test_run_hook_isolates_the_circuit_breaker_across_calls(self):
        """_run_hook must isolate ATLAS_HOOKSTATE_DIR per call, not share the
        developer's real ~/.atlas/hookstate/, even when the *calling*
        process's own environment already carries a stale ATLAS_HOOKSTATE_DIR
        (a parent shell, a CI job, or a previous test in the same process).

        atlas_hook_guard's `should_run` returns False immediately whenever
        the session's state file has `breaker_tripped: true` -- no need to
        replay the 5-events-in-120s burst that sets it. Pre-seeding that
        exact state under an explicit `hookstate=` dir is a direct,
        deterministic test of the read path.

        The default call (no `hookstate` argument) is then made with
        `ATLAS_HOOKSTATE_DIR` already set to that same tripped dir in
        `os.environ` -- `_run_hook` copies `os.environ` first, so a version
        that only sets the key when `hookstate` is explicitly passed (rather
        than always overriding with a fresh `tempfile.mkdtemp()`) would
        silently inherit the tripped state here. Asserting against the real
        machine's actual (usually untripped) ~/.atlas/hookstate instead
        would pass either way and prove nothing.
        """
        from unittest import mock

        repo, db = _mkorchestrating_repo(
            session_id="breaker-repro", with_telemetry=False
        )
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")

        with tempfile.TemporaryDirectory() as shared_dir:
            Path(shared_dir, "breaker-repro.json").write_text(
                json.dumps({"breaker_tripped": True}), encoding="utf-8"
            )
            tripped = _run_hook(
                "completion_gate.py",
                {"cwd": repo, "session_id": "breaker-repro"},
                cwd=repo,
                db=db,
                hookstate=shared_dir,
            )
            self.assertNotIn(
                "block",
                tripped.stdout,
                "sanity check: a pre-tripped breaker should silence the "
                "gate -- if this fires, atlas_hook_guard's breaker_tripped "
                "read changed and this test needs updating, not deleting",
            )

            with mock.patch.dict(os.environ, {"ATLAS_HOOKSTATE_DIR": shared_dir}):
                isolated = _run_hook(
                    "completion_gate.py",
                    {"cwd": repo, "session_id": "breaker-repro"},
                    cwd=repo,
                    db=db,
                )
        self.assertIn(
            "block",
            isolated.stdout,
            "default _run_hook call inherited a stale ATLAS_HOOKSTATE_DIR "
            "from the calling environment instead of overriding it with a "
            "fresh dir -- isolation regressed",
        )


class GateRulesContract(unittest.TestCase):
    """The contract's `rules` table is the gate's ontology: every letter the Stop
    gate can emit is declared once there, with the fields the gate, the gates tab
    and the contract lesson loop read."""

    def _emittable_letters(self):
        src = (PLUGIN_ROOT / "hooks" / "completion_gate_core.py").read_text(encoding="utf-8")
        letters = set(re.findall(r'_STOP\["letters"\] = \["([a-z])"\]', src))
        block = src[src.index("    failed = [\n        letter\n        for letter, failing in ("):]
        block = block[: block.index("        if failing")]
        letters |= set(re.findall(r'\("([a-z])", ', block))
        return letters

    def test_every_emittable_letter_is_declared_with_all_fields(self):
        rules = json.loads(
            (PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(encoding="utf-8")
        )["rules"]
        letters = self._emittable_letters()
        self.assertGreaterEqual(len(letters), 19, sorted(letters))
        for letter in sorted(letters):
            rule = rules.get(letter)
            self.assertIsInstance(rule, dict, f"({letter}) has no rule in operating-contract.json")
            for field in ("name", "label", "fix", "lesson"):
                self.assertTrue(
                    isinstance(rule.get(field), str) and rule[field].strip(),
                    f"({letter}) rule lacks {field}",
                )
            self.assertLessEqual(len(rule["lesson"]), 160, f"({letter}) lesson too long to inject")

    def test_gate_and_gates_tab_read_the_contract_not_a_copy(self):
        for rel in ("hooks/completion_gate_core.py", "scripts/atlas_gates.py"):
            src = (PLUGIN_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn('"m": "unchecked change"', src, rel)
            self.assertNotIn('"m": "Code change checked"', src, rel)


class HeaderFirstLinePatternContract(unittest.TestCase):
    """The run-header first-line regex pins phase, optional progress, and the trailing bar."""

    def test_header_pattern_accepts_phase_with_and_without_progress(self):
        contract = json.loads(
            (PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(
                encoding="utf-8"
            )
        )
        pattern = re.compile(contract["headerFirstLinePattern"])
        self.assertTrue(pattern.match("ATLAS | 🔧 implement 3/5 | x"))
        self.assertTrue(pattern.match("ATLAS | 🔧 implement | x"))
        self.assertFalse(pattern.match("ATLAS | implement 3/5 x"))

    def test_header_pattern_accepts_both_glyph_orders_with_phase_in_group_one(self):
        contract = json.loads(
            (PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(
                encoding="utf-8"
            )
        )
        pattern = re.compile(contract["headerFirstLinePattern"])
        for line, phase in (
            ("ATLAS | 🏁 done | x", "done"),
            ("ATLAS | done 🏁 | x", "done"),
            ("ATLAS | implement 3/5 🔧 | x", "implement"),
            ("ATLAS | implement 🔧 3/5 | x", "implement"),
        ):
            with self.subTest(line=line):
                m = pattern.match(line)
                self.assertTrue(m)
                assert m is not None
                self.assertEqual(m.group(1), phase)
        self.assertFalse(pattern.match("ATLAS | done | x"))
        self.assertFalse(pattern.match("ATLAS | done 🏁 |"))


class DocsDriftWatchContract(unittest.TestCase):
    """Drift is surfaced at edit time, not only at Stop."""

    def test_warns_on_first_drifting_code_edit(self):
        repo = _mkrepo()
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        res = _run_hook(
            "docs_drift_watch.py",
            {
                "cwd": repo,
                "session_id": "s1",
                "tool_input": {"file_path": os.path.join(repo, "app.py")},
            },
            cwd=repo,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("docs drift", res.stdout)

    def test_silent_on_docs_edit(self):
        repo = _mkrepo()
        target = os.path.join(repo, "docs", "CHANGELOG.md")
        Path(target).write_text("# CHANGELOG\nx\n", encoding="utf-8")
        res = _run_hook(
            "docs_drift_watch.py",
            {
                "cwd": repo,
                "session_id": "s1",
                "tool_input": {"file_path": target},
            },
            cwd=repo,
        )
        self.assertEqual(res.stdout.strip(), "")

    def test_new_session_warns_despite_inherited_streak(self):
        """Debounce is session-scoped: a stale counter cannot silence a new run."""
        repo = _mkrepo()
        state = Path(repo, ".atlas", ".run")
        state.mkdir(parents=True, exist_ok=True)
        (state / "docs_drift_watch.json").write_text(
            json.dumps({"session_id": "old", "streak": 3}), encoding="utf-8"
        )
        Path(repo, "app.py").write_text("1\n", encoding="utf-8")
        res = _run_hook(
            "docs_drift_watch.py",
            {
                "cwd": repo,
                "session_id": "brand-new",
                "tool_input": {"file_path": os.path.join(repo, "app.py")},
            },
            cwd=repo,
        )
        self.assertIn("docs drift", res.stdout, "stale streak silenced a new session")


class FailOpenContract(unittest.TestCase):
    """No hook may ever wedge a session or emit a traceback."""

    BAD_INPUTS = ("", "not json{{{", "[1,2,3]", "null")

    def test_every_hook_survives_garbage_stdin(self):
        for path in sorted(HOOKS_DIR.glob("*.py")):
            if path.name.startswith("test_"):
                continue
            for payload in self.BAD_INPUTS:
                with self.subTest(hook=path.name, payload=payload[:12]):
                    res = _run_hook(path.name, payload)
                    self.assertEqual(res.returncode, 0, "%s exited nonzero" % path.name)
                    self.assertNotIn("Traceback", res.stderr)


class OutputStyleContract(unittest.TestCase):
    """The reporting rules the user asked for are actually present."""

    def test_done_is_terminal_rule_present(self):
        body = OUTPUT_STYLE.read_text(encoding="utf-8")
        self.assertIn("Done is terminal", body)
        self.assertIn("forbidden", body)

    def test_length_budget_and_decision_rules_present(self):
        body = OUTPUT_STYLE.read_text(encoding="utf-8")
        self.assertIn("Evidence is exempt from brevity", body)
        self.assertIn("DECISION NEEDED", body)

    def test_team_rule_text_matches_the_team_gate(self):
        """With tmux a working role never stays in-process (dispatch_denied:team):
        the style and the skill must say so and point at spawn-team."""
        for path in (OUTPUT_STYLE, PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "SKILL.md"):
            body = path.read_text(encoding="utf-8")
            self.assertNotIn("One bounded worker", body, path.name)
            self.assertIn("spawn-team", body, path.name)
            self.assertIn("Without tmux", body, path.name)

    def test_boot_text_and_style_name_parallel_seats(self):
        """Independent slices run as one team: the lead must be told about --count."""
        for path in (PLUGIN_ROOT / "hooks" / "session_boot_core.py", OUTPUT_STYLE):
            self.assertIn("--count", path.read_text(encoding="utf-8"), path.name)

    def test_lead_surfaces_state_one_loop_the_reasons_and_wait_progress(self):
        """Owner decision 2026-12-24 (one main agent loop) replaced the full-team default of 2026-12-21: the lead does
        the work, a subagent needs a stated reason, one verifier checks the change, and a team still reports progress."""
        import atlas_loop

        boot = (HOOKS_DIR / "session_boot_core.py").read_text(encoding="utf-8")
        skill = PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "SKILL.md"
        claude = REPO_ROOT / "CLAUDE.md"
        surfaces = [
            ("style", OUTPUT_STYLE.read_text(encoding="utf-8")),
            ("SKILL.md", skill.read_text(encoding="utf-8")),
            ("boot", boot.replace('"\n            "', "")),
            ("contract", (PLUGIN_ROOT / "references" / "operating-contract.md").read_text(encoding="utf-8")),
        ]
        if claude.is_file():
            surfaces.append(("CLAUDE.md", claude.read_text(encoding="utf-8")))
        for name, body in surfaces:
            flat = " ".join(body.split())
            self.assertIn("Do the work yourself in this conversation", flat, name)
            self.assertIn("atlas:verifier", flat, name)
            self.assertIn("WHY:", flat, name)
            for reason in atlas_loop.spec()["reasons"]:
                self.assertIn(reason, flat, f"{name} does not name the reason {reason!r}")
            if name == "contract":
                continue  # shared with workers: no team commands
            self.assertIn("seats reported", flat, name)
            self.assertRegex(flat, r"each time `(atlas_mux\.py )?wait` returns", name)

    def test_style_file_is_plain_ascii(self):
        """The file must obey the ASCII rule it declares (phase glyphs excepted)."""
        banned = "–—‘’“”…"
        body = OUTPUT_STYLE.read_text(encoding="utf-8")
        hits = sorted({c for c in body if c in banned})
        self.assertEqual(hits, [], "banned punctuation in output style: %r" % hits)


class DocsMatchCodeContract(unittest.TestCase):
    """docs/ is the SSOT: the hook tables must match hooks.json exactly."""

    def _distinct_scripts(self):
        return {p.name for p in _script_paths()}

    def test_readme_lists_every_wired_hook(self):
        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        missing = [s for s in self._distinct_scripts() if s not in readme]
        self.assertEqual(missing, [], "hooks wired but undocumented in README")

    def test_readme_lists_no_removed_hook(self):
        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("auto_skill.py", readme, "README documents a deleted hook")

    def _inventory(self):
        """What is actually on disk, the only source of truth for a count."""
        return {
            "skills": len(
                [p for p in (PLUGIN_ROOT / "skills").iterdir() if p.is_dir()]
            ),
            "agents": len(_agent_files()),
            "programs": len(self._distinct_scripts()),
            # A binding is one hook program on one event+matcher. The two event_dispatch.py
            # commands are transport: the hooks they run are counted instead, one each.
            "bindings": sum(
                1
                for entries in _hooks_config().values()
                for entry in entries
                for hook in entry.get("hooks", [])
                if hook.get("command") and "event_dispatch.py" not in hook["command"]
            )
            + len(_dispatched()),
        }

    def test_plugin_manifest_description_is_short_and_countless(self):
        """Counts live in the README (checked against disk below); the manifest
        description stays a short sentence so it cannot go stale."""
        manifest = json.loads(
            (PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        self.assertLess(len(manifest["description"]), 250)
        self.assertNotRegex(manifest["description"], r"\b\d+ (skills|agents|hook)")

    def test_readme_counts_match_disk(self):
        inv = self._inventory()
        readme = (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("%d skills" % inv["skills"], readme)
        self.assertIn(
            "%d hook programs / %d bindings" % (inv["programs"], inv["bindings"]),
            readme,
        )

    @_needs_source_tree
    def test_marketplace_entry_matches_manifest(self):
        """The marketplace atlas entry reuses the manifest description and keywords."""
        manifest = json.loads(
            (PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        market = json.loads(
            (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(
                encoding="utf-8"
            )
        )
        entry = next(p for p in market["plugins"] if p["name"] == "atlas")
        self.assertEqual(entry["description"], manifest["description"])
        self.assertEqual(entry["keywords"], manifest["keywords"])


class NoRuntimeStateInSourceContract(unittest.TestCase):
    """No test run may leave a .atlas runtime directory inside plugins/."""

    def test_no_dot_atlas_dir_under_plugins(self):
        plugins = REPO_ROOT / "plugins"
        if not plugins.is_dir():
            self.skipTest("no plugins/ tree (installed copy)")
        strays = sorted(
            str(p.relative_to(REPO_ROOT))
            for p in plugins.rglob(".atlas")
            if p.is_dir()
        )
        self.assertEqual(
            strays,
            [],
            "plugins/**/.atlas/ must never exist (project rule: runtime state is not "
            "product source). A test ran a hook against the source tree instead of a "
            "tmp root: pass a tmp cwd in the payload or chdir to a tmp dir. Strays: "
            + ", ".join(strays),
        )


@_needs_source_tree_class
class GitignoreSecretContract(unittest.TestCase):
    """Secret shapes stay ignored inside allowlisted folders.

    The allowlist (`!docs/**`, `!.atlas/**`, `!plugins/**`) re-admits anything
    matched only by an earlier rule, so every secret pattern has to sit in the
    terminal block at the bottom of .gitignore. Probing with git check-ignore is
    the only honest check: reading the file cannot tell which rule wins.
    """

    PROBES = (
        "docs/decisions/secret.key",
        "docs/decisions/foo.pem",
        "docs/decisions/id_rsa",
        "docs/decisions/id_ecdsa",
        "docs/decisions/credentials.json",
        "docs/decisions/.git-credentials",
        "docs/audits/secret.key",
        "docs/audits/secrets.yml",
        "docs/specs/id_rsa",
        "docs/specs/app.jks",
        "docs/specs/key.p8",
        "docs/decisions/vault.jceks",
        "docs/decisions/auth.keytab",
        "docs/decisions/x.p7b",
        "docs/decisions/db.pgdump",
        "docs/decisions/db.dmp",
        "docs/decisions/dump.rdb",
        "docs/audits/db.bacpac",
        "docs/specs/db.sqlite",
        ".atlas/findings/db.sqlite3",
        ".atlas/findings/id_rsa",
        "plugins/atlas/private.pem",
        "plugins/atlas/x.db",
        "plugins/atlas/.env",
    )

    def setUp(self):
        # Probe a scratch repo that holds a copy of the real .gitignore, so the
        # verdict depends on the file's rules alone and not on how the checkout
        # around it is laid out (a symlinked mirror, a worktree, a sparse tree).
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.scratch = Path(tmp.name)
        (self.scratch / ".gitignore").write_bytes(
            (REPO_ROOT / ".gitignore").resolve().read_bytes()
        )
        subprocess.run(
            ["git", "init", "-q", str(self.scratch)], check=True, env=GIT_ENV
        )

    def _ignored(self, path):
        return subprocess.run(
            ["git", "-C", str(self.scratch), "check-ignore", "-q", path],
            env=GIT_ENV,
        ).returncode == 0

    def test_secret_shapes_are_ignored_under_every_allowlisted_tree(self):
        leaked = [p for p in self.PROBES if not self._ignored(p)]
        self.assertEqual(leaked, [], "these secret shapes are trackable: %s" % leaked)

    def test_real_docs_are_still_trackable(self):
        """The blanket patterns must not swallow the docs they sit next to."""
        for path in ("docs/CHANGELOG.md", "README.md", ".atlas/findings/INDEX.md"):
            self.assertFalse(
                self._ignored(path),
                "%s is ignored: an over-broad secret pattern" % path,
            )


@unittest.skipUnless(
    os.environ.get("ATLAS_CHECK_INSTALL_PARITY") == "1",
    "opt-in: set ATLAS_CHECK_INSTALL_PARITY=1 to compare the repo against the host's plugin install cache",
)
class InstalledParityContract(unittest.TestCase):
    """The repo is not what runs. The installed plugin cache is.

    A whole session was spent verifying hook fixes against the working tree
    while the live system executed an older cached copy: auto_skill.py still
    wired, nudge.py still bound to SubagentStop, docs_drift_watch.py absent.
    Every test above passed the entire time. This asserts the two trees agree
    so that gap is visible instead of silent.

    Skips when no install is present (CI, fresh clone) rather than failing.
    """

    def _installed_root(self):
        version = json.loads(
            (PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
        )["version"]
        cache = Path.home() / ".claude/plugins/cache/tech-tools/atlas" / version
        return cache if (cache / "hooks" / "hooks.json").is_file() else None

    def test_installed_version_matches_manifest(self):
        root = self._installed_root()
        if root is None:
            self.skipTest("atlas not installed at the manifest version")
        self.assertTrue(root.is_dir())

    @unittest.skipUnless(
        os.environ.get("ATLAS_CHECK_INSTALL_PARITY") == "1",
        "opt-in: set ATLAS_CHECK_INSTALL_PARITY=1 to compare hooks.json against the install cache "
        "(a source change to the wiring is expected to differ until the plugin is reinstalled)",
    )
    def test_installed_hook_bindings_match_repo(self):
        root = self._installed_root()
        if root is None:
            self.skipTest("atlas not installed at the manifest version")
        installed = json.loads(
            (root / "hooks" / "hooks.json").read_text(encoding="utf-8")
        )["hooks"]
        self.assertEqual(
            installed,
            _hooks_config(),
            "installed hook wiring differs from the repo: reinstall the plugin",
        )

    @unittest.skipUnless(
        os.environ.get("ATLAS_CHECK_INSTALL_PARITY") == "1",
        "opt-in: set ATLAS_CHECK_INSTALL_PARITY=1 to byte-compare the repo against the install cache",
    )
    def test_installed_hook_files_match_repo(self):
        root = self._installed_root()
        if root is None:
            self.skipTest("atlas not installed at the manifest version")
        drift = []
        for path in sorted(HOOKS_DIR.glob("*.py")):
            if path.name.startswith("test_"):
                continue
            mirror = root / "hooks" / path.name
            if not mirror.is_file():
                drift.append("%s missing from install" % path.name)
            elif mirror.read_bytes() != path.read_bytes():
                drift.append("%s differs from install" % path.name)
        self.assertEqual(drift, [], "reinstall the plugin: %s" % drift)


AGENTS_DIR = PLUGIN_ROOT / "agents"

# The reasoning-depth lever for a plugin agent. Confirmed against the CLI's own
# validator strings ("has invalid effort '...'. Valid options: ... or an integer");
# there is no `thinking` frontmatter key, so effort is the only knob.
VALID_EFFORT = {"low", "medium", "high", "xhigh"}

# Subagents execute a spec the orchestrator already wrote. Opus is the orchestrator's
# tier; a subagent that needs it is a symptom of an underspecified prompt.
MAX_MODEL = {
    "haiku",
    "sonnet",
}  # frontmatter defaults; opus only via tier_allow + a matrix cell (tripwire, stage C3)

# Every worker runs sonnet at low effort. Claude Code has no per-subagent thinking
# switch and Sonnet 5.5 cannot turn thinking off, so effort is the only lever.
MEDIUM_EFFORT_ROLES = {
    "implementer",
    "test-engineer",
    "verifier",
    "completeness-critic",
    "db-prober",
}
HIGH_EFFORT_ROLES = {"planner"}  # TierTableContract pins the full table

# Claude Code's agent palette, confirmed against the shipped CLI binary: the
# frontmatter value is a KEY into
#   {red:"red",blue:"blue",green:"green",yellow:"yellow",
#    purple:"magenta",orange:"colour208",pink:"colour205",cyan:"cyan"}[e]
# so these eight keys are the whole set. "magenta" appears only as a VALUE
# (what `purple` maps to); passing it as the frontmatter color misses the map
# and the dispatch renders uncolored - which is the whole point of the field.
VALID_COLORS = {"red", "blue", "green", "yellow", "purple", "orange", "pink", "cyan"}


def _agent_files() -> list:
    return sorted(AGENTS_DIR.glob("*.md"))


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}
    head = text.split("\n---\n", 1)[0][4:]
    out = {}
    for line in head.split("\n"):
        if ":" in line and not line.startswith((" ", "\t", "#")):
            k, _, v = line.partition(":")
            out[k.strip()] = v.strip().strip("\"'")
    return out


class AgentTierContract(unittest.TestCase):
    """Model, effort, and tool-routing guarantees for every shipped atlas agent."""

    def test_agents_exist(self):
        self.assertGreaterEqual(len(_agent_files()), 11)

    def test_every_agent_declares_a_valid_effort(self):
        bad = [
            "%s: %r" % (p.name, _frontmatter(p).get("effort"))
            for p in _agent_files()
            if _frontmatter(p).get("effort") not in VALID_EFFORT
        ]
        self.assertEqual(bad, [], "agents missing/invalid effort: %s" % bad)

    def test_no_agent_exceeds_sonnet(self):
        bad = [
            "%s: %s" % (p.name, _frontmatter(p).get("model"))
            for p in _agent_files()
            if _frontmatter(p).get("model") not in MAX_MODEL
        ]
        self.assertEqual(
            bad, [], "opus is the orchestrator's tier, not a subagent's: %s" % bad
        )

    def test_every_worker_defaults_to_low_effort(self):
        bad = []
        for path in _agent_files():
            fm = _frontmatter(path)
            expected = (
                "high"
                if fm.get("name") in HIGH_EFFORT_ROLES
                else "medium"
                if fm.get("name") in MEDIUM_EFFORT_ROLES
                else "low"
            )
            if fm.get("effort") != expected:
                bad.append("%s: %s (want %s)" % (path.name, fm.get("effort"), expected))
        self.assertEqual(bad, [], "effort tier drift: %s" % bad)

    def test_every_agent_declares_a_valid_color(self):
        """A dispatch the user cannot tell apart in the terminal is unlabelled work."""
        bad = [
            "%s: %r" % (p.name, _frontmatter(p).get("color"))
            for p in _agent_files()
            if _frontmatter(p).get("color") not in VALID_COLORS
        ]
        self.assertEqual(bad, [], "agents missing/invalid color: %s" % bad)

    def test_no_agent_restricts_tools_and_locks_out_mcp(self):
        """A `tools:` allowlist silently excludes every mcp__* tool. Use disallowedTools."""
        bad = [p.name for p in _agent_files() if "tools" in _frontmatter(p)]
        self.assertEqual(
            bad, [], "`tools:` allowlist locks these agents out of MCP: %s" % bad
        )

    def test_every_agent_routes_to_concrete_mcp_tools(self):
        """Prose like "use lean-ctx" is why no agent ever called it. Names must be callable."""
        bad = []
        for path in _agent_files():
            body = path.read_text(encoding="utf-8")
            if "ToolSearch" not in body:
                bad.append("%s: no ToolSearch instruction" % path.name)
            if not any(
                t in body for t in ("ctx_batch_execute", "ctx_execute", "ctx_compose")
            ):
                bad.append("%s: names no context-mode/lean-ctx tool" % path.name)
        self.assertEqual(bad, [], "agents with no concrete tool routing: %s" % bad)

    def test_code_agents_name_code_navigation_tools(self):
        needs_symbols = {
            "explorer",
            "implementer",
            "verifier",
            "planner",
            "docs-auditor",
        }
        bad = []
        for path in _agent_files():
            fm = _frontmatter(path)
            if fm.get("name") not in needs_symbols:
                continue
            body = path.read_text(encoding="utf-8")
            if not any(t in body for t in ("ctx_search", "ctx_read")):
                bad.append(path.name)
        self.assertEqual(bad, [], "code agents with no lean-ctx code navigation: %s" % bad)

    def test_agents_load_symbol_toolset_up_front(self):
        """Per-tool ToolSearch mid-task loses to Grep: by then the agent has fallen back.

        One batched `select:` covering lean-ctx and context-mode, loaded before the
        first Read/Grep/Bash, so the code-navigation tools are in reach from turn one.
        """
        bad = []
        for path in _agent_files():
            body = path.read_text(encoding="utf-8")
            starts = [
                i
                for i, _ in enumerate(body)
                if body.startswith('ToolSearch("select:', i)
            ]
            if not starts:
                bad.append("%s: no up-front batched toolset load" % path.name)
                continue
            select = body[starts[0] : body.index('")', starts[0])]
            if "mcp__lean-ctx__" not in select:
                bad.append("%s: select loads no lean-ctx tool" % path.name)
            if "context-mode" not in select:
                bad.append("%s: select loads no context-mode tool" % path.name)
        self.assertEqual(
            bad, [], "agents not loading the full toolset up front: %s" % bad
        )

    def test_agents_rule_out_bash_as_the_code_reader(self):
        """The measured defect: agents drop to Bash grep/cat/sed to read code.

        Recorded subagent runs made 378 Bash calls -- 61 grep, 25 cat, 15 sed --
        against 8 MCP calls total, with zero lean-ctx calls because lean-ctx was
        never loaded. The agent spec must name Bash-as-reader as the defect.
        """
        bad = []
        for path in _agent_files():
            body = path.read_text(encoding="utf-8")
            if "`Bash grep`" not in body:
                bad.append("%s: does not rule out Bash grep/cat/sed" % path.name)
        self.assertEqual(bad, [], "agents with an unusable fallback ladder: %s" % bad)

    def test_dispatch_template_names_lean_ctx_in_its_tools_block(self):
        """The orchestrator copies this template into every dispatch. If the template
        omits lean-ctx, so does the dispatch, and the subagent never loads it."""
        kit = (
            PLUGIN_ROOT
            / "skills"
            / "atlas-orchestrate"
            / "references"
            / "subagent-kit.md"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "mcp__lean-ctx__", kit, "dispatch template names no lean-ctx tool"
        )
        self.assertIn(
            "ToolSearch first",
            kit,
            "dispatch template does not order the up-front ToolSearch",
        )

    def test_dispatch_brief_is_non_interactive(self):
        """A subagent cannot ask the user questions; one that stops to ask stalls the
        run. The dispatch brief must carry the counter-instruction."""
        kit = (
            PLUGIN_ROOT
            / "skills"
            / "atlas-orchestrate"
            / "references"
            / "subagent-kit.md"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "NON-INTERACTIVE", kit, "dispatch brief has no non-interactive clause"
        )
        self.assertIn(
            "proceed without asking questions",
            kit,
            "brief does not tell the subagent to proceed without asking",
        )



def _fm_list(path: Path, key: str) -> list:
    """A flow-style frontmatter list (`[a, b]`) as a python list; [] when absent."""
    raw = _frontmatter(path).get(key, "")
    return [x.strip() for x in raw.strip("[]").split(",") if x.strip()]


# docs/plans/2026-10-20_atlas-tiering-design.md tier table: role -> (model, effort).
# "none" effort is thinking-off; Claude Code has no such value so frontmatter says low.
TIER_TABLE = {
    "runner": ("haiku", "low"),
    "docs-auditor": ("haiku", "low"),
    "explorer": ("haiku", "low"),
    "db-prober": ("sonnet", "medium"),
    "ui-runtime-tester": ("sonnet", "low"),
    "docs-curator": ("sonnet", "low"),
    "implementer": ("sonnet", "medium"),
    "test-engineer": ("sonnet", "medium"),
    "verifier": ("sonnet", "medium"),
    "completeness-critic": ("sonnet", "medium"),
    "planner": ("sonnet", "high"),
}


class TierTableContract(unittest.TestCase):
    """Frontmatter, scope matrix, resolver and squad doc all carry one tier table."""

    def test_every_agent_declares_allow_lists_consistent_with_its_default(self):
        bad = []
        for p in _agent_files():
            fm = _frontmatter(p)
            tiers, efforts = _fm_list(p, "tier_allow"), _fm_list(p, "effort_allow")
            if not tiers or not efforts:
                bad.append("%s: missing tier_allow/effort_allow" % p.name)
                continue
            if fm.get("model") not in tiers:
                bad.append("%s: model %s not in %s" % (p.name, fm.get("model"), tiers))
            if fm.get("effort") not in efforts:
                bad.append(
                    "%s: effort %s not in %s" % (p.name, fm.get("effort"), efforts)
                )
        self.assertEqual(bad, [])

    def test_frontmatter_matches_the_design_tier_table(self):
        got = {
            p.stem: (_frontmatter(p).get("model"), _frontmatter(p).get("effort"))
            for p in _agent_files()
        }
        self.assertEqual(got, TIER_TABLE)

    def test_matrix_seats_stay_inside_their_role_allow_lists(self):
        matrix = json.loads(
            (PLUGIN_ROOT / "contracts" / "scope-matrix.json").read_text(
                encoding="utf-8"
            )
        )
        bad = []
        for cls, levels in matrix["classes"].items():
            for eff, cell in levels.items():
                for seat in cell["team"]:
                    p = AGENTS_DIR / ("%s.md" % seat["role"])
                    where = "%s/%s %s" % (cls, eff, seat["role"])
                    model = seat.get("model", _frontmatter(p).get("model"))
                    if model not in _fm_list(p, "tier_allow"):
                        bad.append("%s: model %s not allowed" % (where, model))
                    if seat["effort"] != _frontmatter(p).get("effort"):
                        bad.append(
                            "%s: effort %s != frontmatter" % (where, seat["effort"])
                        )
        self.assertEqual(bad, [])

    def _resolve(self, *args):
        out = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "atlas_resolve.py"), *args],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return json.loads(out)

    def test_resolver_emits_a_model_per_seat(self):
        for cls in ("audit", "implement", "db-audit"):
            for seat in self._resolve(cls, "high")["team"]:
                self.assertIn(
                    seat["model"],
                    _fm_list(AGENTS_DIR / ("%s.md" % seat["role"]), "tier_allow"),
                )
        audit = {s["role"]: s["model"] for s in self._resolve("audit", "high")["team"]}
        self.assertEqual(audit["explorer"], "sonnet")
        self.assertEqual(
            {s["role"]: s["model"] for s in self._resolve("audit", "low")["team"]},
            {"explorer": "sonnet"},  # audit explorers must deliver full reads
        )

    def test_db_prober_lives_in_db_audit_not_plain_audit(self):
        roles = [s["role"] for s in self._resolve("audit", "high")["team"]]
        self.assertNotIn("db-prober", roles)
        db = [s["role"] for s in self._resolve("db-audit", "high")["team"]]
        self.assertEqual(
            sorted(db), ["completeness-critic", "db-prober", "db-prober", "explorer"]
        )
        self.assertEqual(self._resolve("database", "high")["task_class"], "db-audit")

    def test_db_audit_keeps_a_haiku_inventory_seat_beside_the_sonnet_privilege_seat(self):
        """Two seats of one role, told apart by their `seat` label: the cheap catalog dump stays on haiku."""
        for eff in ("low", "medium", "high"):
            seats = {
                s.get("seat"): s["model"]
                for s in self._resolve("db-audit", eff)["team"]
                if s["role"] == "db-prober"
            }
            self.assertEqual("haiku", seats["inventory"], eff)
            if eff != "low":
                self.assertEqual("sonnet", seats["privileges"], eff)

    def test_squad_doc_matches_the_tier_table(self):
        doc = (
            PLUGIN_ROOT
            / "skills"
            / "atlas-orchestrate"
            / "references"
            / "squad-and-tiers.md"
        ).read_text(encoding="utf-8")
        self.assertNotIn('Agent(model:"haiku")', doc)
        self.assertIn("copy the model the resolver emits", doc)
        haiku_row = next(l for l in doc.splitlines() if l.startswith("| **haiku**"))
        for role, (model, _) in TIER_TABLE.items():
            self.assertEqual(role in haiku_row, model == "haiku", role)


class NoiseContract(unittest.TestCase):
    """Advisory hooks emit nothing on the happy path.

    Terminal noise is not free: a stream of routine advisories trains the user to
    skim past the one line that mattered. Each check below pins a hook that used to
    speak on every occurrence and now speaks only when something is actionable.
    """

    def test_format_after_edit_is_silent_on_success(self):
        body = (HOOKS_DIR / "format_after_edit.py").read_text(encoding="utf-8")
        self.assertNotIn("auto-formatted", body, "formatter announces every success")

    def test_prompt_optimizer_banner_is_opt_in(self):
        body = (HOOKS_DIR / "prompt_optimizer_core.py").read_text(encoding="utf-8")
        self.assertIn("ATLAS_OPTIMIZE_VERBOSE", body)
        self.assertNotIn(
            "ATLAS_OPTIMIZE_QUIET", body, "banner is still opt-out, not opt-in"
        )

    def test_session_boot_reports_only_missing_dependencies(self):
        body = (HOOKS_DIR / "session_boot_core.py").read_text(encoding="utf-8")
        self.assertIn("Setup gap:", body)
        for chatter in (
            "Memory (claude-mem): ",
            "Context protection (context-mode): ",
            "Less-code mode (ponytail): ",
        ):
            self.assertNotIn(chatter, body, "boot still narrates present deps")

    def test_boot_context_is_capped(self):
        """An uncapped boot dump is the largest single block of session noise."""
        body = (HOOKS_DIR / "session_boot_core.py").read_text(encoding="utf-8")
        self.assertIn("BOOT_CONTEXT_LIMIT = 3500", body)  # cap moved into fit_boot_context (whole-line cut)
        self.assertIn("fit_boot_context(lines, tail)", body)


class OrchestrationContract(unittest.TestCase):
    """Run-management rules the user relies on, pinned in the skill itself.

    As of 5.16.0 the heavy doctrine lives in references/ and SKILL.md is the
    progressive-disclosure control surface. Assertions search the skill body
    plus every references/*.md file so thinning the skill cannot drop a rule.
    """

    SKILL = PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "SKILL.md"
    REFS = PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "references"

    def _body(self):
        parts = [self.SKILL.read_text(encoding="utf-8")]
        if self.REFS.is_dir():
            for path in sorted(self.REFS.glob("*.md")):
                parts.append(path.read_text(encoding="utf-8"))
        return "\n".join(parts)

    def test_skill_mandates_a_todo_list(self):
        body = self._body()
        self.assertIn("TodoWrite", body)
        self.assertIn("The visible plan", body)

    def test_todo_write_is_an_allowed_tool(self):
        """Mandating a tool the frontmatter forbids is a dead rule."""
        head = self.SKILL.read_text(encoding="utf-8").split("\n---\n", 1)[0]
        self.assertIn("TodoWrite", head)

    def test_done_gate_rereads_the_todo_list(self):
        self.assertIn("Re-read the todo list", self._body())

    def test_done_gate_closes_worktrees_and_never_pushes(self):
        body = self._body()
        self.assertIn("git worktree remove", body)
        self.assertIn("Never push on your own initiative", body)

    def test_skill_classifies_mid_run_user_messages(self):
        body = self._body()
        self.assertIn("Steering mid-run", body)
        for kind in ("A correction", "New scope", "A process change"):
            self.assertIn(kind, body)

    def test_output_style_carries_the_same_three_rules(self):
        body = OUTPUT_STYLE.read_text(encoding="utf-8")
        self.assertIn("The todo list is the progress display", body)
        self.assertIn("Steering arrives mid-run", body)
        self.assertIn("Worktrees close before done", body)

    def test_phase_change_header_line_rule_in_style_and_boot(self):
        """The lead sends one header-only line per phase change; the quiet-lead
        wording ("no progress replies") hid the phases and must not return."""
        style = OUTPUT_STYLE.read_text(encoding="utf-8")
        boot = (HOOKS_DIR / "session_boot_core.py").read_text(encoding="utf-8")
        for body in (style, boot):
            self.assertIn("at each phase change", body.lower())
            self.assertIn("only the header" if body is boot else "only that header", body)
            self.assertNotIn("no progress replies", body)
            self.assertNotIn("read each report", body.lower())

    def test_todo_contract_degrades_when_todowrite_is_absent(self):
        """A run can be under this contract with no TodoWrite tool. Measured
        2026-08-20 (`--permission-mode auto` -> absent, `default` -> present);
        the docs verdict of 2026-09-09 (findings S-todowrite-auto-mode-verdict)
        attributes the absence to gated model families, not the permission
        mode, with `CLAUDE_CODE_ENABLE_TODO_TOOLS=1` as the documented opt-in
        on every model and provider. A contract that only names TodoWrite is
        unfollowable for every run without it, which is how 14 consecutive
        sessions produced zero todo state. The style must name a fallback the
        model can actually execute."""
        body = OUTPUT_STYLE.read_text(encoding="utf-8")
        self.assertIn("may be absent", body)
        self.assertIn("LEDGER |", body)
        self.assertRegex(body, r"gated models")
        self.assertIn("CLAUDE_CODE_ENABLE_TODO_TOOLS", body)
        self.assertIn("CLAUDE_CODE_ENABLE_TASKS=0", body)
        # The fallback is worthless if it relaxes the verification rule.
        self.assertIn("only on verified work", body)


class ContextBudget(unittest.TestCase):
    """Per-turn and per-invocation context stays bounded; one shared TOOLS rule."""

    TOOLS_PHRASE = "name the code-navigation tools the harness provides"

    def test_style_under_budget(self):
        n = len(OUTPUT_STYLE.read_text(encoding="utf-8"))
        self.assertLess(n, 7000, "output style is %d chars" % n)

    def test_skill_unconditional_load_under_budget(self):
        skill = PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "SKILL.md"
        body = skill.read_text(encoding="utf-8")
        total = len(body)
        for line in body.splitlines():
            if re.search(r"\b(when|if|on)\b", line, re.I):
                continue
            for ref in re.findall(r"load `(references/[\w.-]+\.md)`", line, re.I):
                total += len((skill.parent / ref).read_text(encoding="utf-8"))
        self.assertLess(total, 20000, "unconditional skill load is %d chars" % total)

    def test_skills_share_one_contract_fallback_line(self):
        # R097: one canonical fallback sentence, not per-skill variants.
        canonical = (
            "If the contract did not load above, read "
            "`${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md` "
            "and apply it before proceeding."
        )
        for skill in sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md")):
            flat = " ".join(skill.read_text(encoding="utf-8").split())
            if "If the contract did not load above" not in flat:
                continue
            self.assertIn(canonical, flat, skill.parent.name)

    def test_one_tools_rule_everywhere(self):
        for rel in (
            "output-styles/atlas-orchestrator.md",
            "omp/lead-addendum.md",
            "skills/atlas-orchestrate/references/subagent-kit.md",
        ):
            body = (PLUGIN_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(self.TOOLS_PHRASE, body, rel)


_CMD_SKIP_NAMES = {"CHANGELOG.md", "README.md"}


def _plugin_markdown() -> list:
    out = []
    for p in sorted(PLUGIN_ROOT.rglob("*.md")):
        rel = p.relative_to(PLUGIN_ROOT).parts
        if p.name in _CMD_SKIP_NAMES or any(
            x in ("node_modules", ".atlas", "design") for x in rel
        ):
            continue
        out.append(p)
    return out


def _atlas_commands(text: str) -> list:
    """Logical `python3 ...atlas_*.py ...` command lines in a markdown file.

    Collects fenced and 4-space-indented code lines (joining backslash continuations) and inline code spans.
    Returns (lineno, command) pairs.
    """
    found = []
    lines = text.split("\n")
    in_fence = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.lstrip().startswith("```"):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            if re.search(r"atlas_\w+\.py", ln):
                start, cmd = i + 1, ln.strip()
                while cmd.endswith("\\") and i + 1 < len(lines):
                    i += 1
                    cmd = cmd[:-1] + " " + lines[i].strip()
                found.append((start, cmd))
        elif re.match(r"^( {4,}|\t)python3 .*atlas_\w+\.py", ln):
            start, cmd = i + 1, ln.strip()
            while cmd.endswith("\\") and i + 1 < len(lines):
                i += 1
                cmd = cmd[:-1] + " " + lines[i].strip()
            found.append((start, cmd))
        else:
            for m in re.finditer(r"`([^`\n]*atlas_\w+\.py[^`\n]*)`", ln):
                found.append((i + 1, m.group(1)))
        i += 1
    return found


def _unquoted_value_pipes(cmd: str) -> list:
    """Unquoted `|` glued to a word (a template choice list), not a spaced shell pipe."""
    bad, quote = [], None
    for k, ch in enumerate(cmd):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "|":
            before = cmd[k - 1] if k else " "
            after = cmd[k + 1] if k + 1 < len(cmd) else " "
            if before != " " or after != " ":
                bad.append(k)
    return bad


class MarkdownCommandContract(unittest.TestCase):
    """Commands the plugin's model-read markdown prints must run as written."""

    def test_atlas_finding_commands_carry_required_title(self):
        bad = []
        for p in _plugin_markdown():
            for lineno, cmd in _atlas_commands(p.read_text(encoding="utf-8")):
                if "atlas_finding.py" not in cmd:
                    continue
                args = cmd.split("atlas_finding.py", 1)[1]
                if "--id" in args and "--title" not in args:
                    bad.append(f"{p.relative_to(PLUGIN_ROOT)}:{lineno}")
        self.assertEqual(bad, [], "atlas_finding.py needs --title (rc=2 otherwise)")

    def test_no_unquoted_pipe_in_atlas_command_arguments(self):
        bad = []
        for p in _plugin_markdown():
            for lineno, cmd in _atlas_commands(p.read_text(encoding="utf-8")):
                m = re.search(r"atlas_\w+\.py", cmd)
                if m and _unquoted_value_pipes(cmd[m.end() :].lstrip("\"'")):
                    bad.append(f"{p.relative_to(PLUGIN_ROOT)}:{lineno}")
        self.assertEqual(bad, [], "unquoted | in a command argument breaks in a shell")


if __name__ == "__main__":
    unittest.main()


class InsightRemediationContract(unittest.TestCase):
    """Invariants for the defects named in the 2026-08-18 usage-insight report.

    Each assertion is a specific regression the report measured, encoded so it
    cannot silently come back: verdicts that never reach findings.json, a
    closeout gate that orders fresh dispatches at session end, a handoff skill
    with no preflight, and a connector that gets swept endpoint by endpoint
    while holding a stale credential.
    """

    def test_verifier_has_a_write_path_for_its_verdict(self):
        """atlas:verifier has Write disallowed. Without an explicit Bash write
        path its verdict can only be prose, which gate condition (b) cannot
        see -- the measured cause of repeated re-dispatch."""
        text = (PLUGIN_ROOT / "agents" / "verifier.md").read_text(encoding="utf-8")
        self.assertIn("disallowedTools", text)
        self.assertIn("atlas_finding.py", text)
        self.assertIn("findings.json", text)
        self.assertIn("Record the verdict on disk before you return", text)

    def test_finding_cli_exists_and_is_executable_by_python(self):
        cli = PLUGIN_ROOT / "scripts" / "atlas_finding.py"
        self.assertTrue(cli.is_file())
        r = subprocess.run(
            [sys.executable, str(cli), "--help"], capture_output=True, text=True
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--status", r.stdout)

    def test_handoff_skill_runs_the_gate_preflight_before_the_summary(self):
        """The report's single most repeated failure: a handoff request that
        the Stop gate turns into a fresh remediation wave. The preflight has to
        come before the summary body, not after it."""
        text = (PLUGIN_ROOT / "skills" / "atlas-handoff" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("preflight", text.lower())
        preflight_at = text.lower().index("preflight")
        summary_at = text.index("Produce a session handoff")
        self.assertLess(
            preflight_at,
            summary_at,
            "gate preflight must precede the handoff body, or it is not front-loaded",
        )
        self.assertIn("findings.json", text)
        self.assertIn("atlas_finding.py", text)

    def test_gate_block_orders_the_inline_fix_before_any_dispatch(self):
        """A block reason that leads with 'dispatch' is what dies at session
        end. Records that are merely unwritten get written inline."""
        text = (HOOKS_DIR / "completion_gate_core.py").read_text(encoding="utf-8")
        self.assertIn("atlas_finding.py", text)
        # Each letter now names one runnable step; none leads with a dispatch.
        self.assertNotIn("Dispatch atlas:docs-curator", text)
        self.assertNotIn("Dispatch a specialist ONLY when", text)

    def test_connector_credential_watch_is_wired_on_mcp_responses(self):
        # Wired through event_dispatch.py (see DispatcherWiringContract for the hooks.json side).
        matchers = [
            m
            for ev, name, m in _dispatched()
            if ev == "PostToolUse" and name == "connector_credential_watch"
        ]
        self.assertEqual(len(matchers), 1)
        self.assertTrue(matchers[0].startswith("mcp__"))
        matcher = matchers[0]
        # Any mcp__* call: the dispatcher short-circuits on a success payload, and
        # connector_credential_watch itself skips content servers (lean-ctx,
        # context-mode, context7, ...) whose results are file content.
        self.assertEqual(matcher, "mcp__.*")
        for content_server in ("lean-ctx", "context-mode", "context7"):
            self.assertNotIn(content_server, matcher)

    def test_tripwire_brackets_verifier_dispatches(self):
        text = (HOOKS_DIR / "dispatch_tripwire_core.py").read_text(encoding="utf-8")
        self.assertIn("_is_verifier", text)
        self.assertIn("_stash_findings_count", text)
        self.assertIn("_verdict_missing", text)

    def test_nudge_is_silent_when_memory_was_already_captured(self):
        """additionalContext on Stop costs a whole extra model turn. A hook that
        only announces success must not emit."""
        text = (HOOKS_DIR / "nudge.py").read_text(encoding="utf-8")
        self.assertNotIn("Self-improvement complete", text)


class NoNestedSubagentsContract(unittest.TestCase):
    """Subagents launching subagents forks work out of the orchestrator's view.
    Two independent layers must hold, so a change to either alone cannot
    reopen the hole."""

    def test_every_agent_disallows_agent_and_task(self):
        # Nested dispatch must stay blocked. Keep legacy "Task" for older runtimes
        # and the Task* family used by current Claude Code tool lists.
        required = (
            "Agent",
            "Task",
            "TaskCreate",
            "TaskGet",
            "TaskList",
            "TaskUpdate",
        )
        missing = []
        for path in sorted((PLUGIN_ROOT / "agents").glob("*.md")):
            fm = _frontmatter(path)
            declared = {
                t.strip().strip("\"'")
                for t in fm.get("disallowedTools", "").strip("[]").split(",")
                if t.strip()
            }
            for tool in required:
                if tool not in declared:
                    missing.append("%s -> %s" % (path.name, tool))
        self.assertEqual(missing, [], "agents that can still dispatch: %s" % missing)

    def _disallowed(self, path):
        raw = _frontmatter(path).get("disallowedTools", "")
        return {t.strip().strip("\"'") for t in raw.strip("[]").split(",") if t.strip()}

    def test_every_agent_withholds_artifact_tool(self):
        # Artifact's schema is ~37 KB of every subagent's starting context; no atlas role calls it.
        missing = [p.name for p in _agent_files() if "Artifact" not in self._disallowed(p)]
        self.assertEqual(missing, [])

    @_needs_source_tree
    def test_every_agent_withholds_exactly_the_armada_servers(self):
        # A server-level entry withholds the whole server (~8 KB of schemas per agent turn). A new
        # armada connector fails here until every agent lists it.
        servers = json.loads((PLUGIN_ROOT.parent / "armada" / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        want = {"mcp__plugin_armada_" + k for k in servers}
        bad = {}
        for p in _agent_files():
            got = {t for t in self._disallowed(p) if t.startswith("mcp__plugin_armada_")}
            if got != want:
                bad[p.name] = sorted(got ^ want)
        self.assertEqual(bad, {})

    def test_only_explorer_omits_claude_md(self):
        # The other roles need the project's CLAUDE.md rules (commit attribution, cache ban).
        has = {p.name for p in _agent_files() if "omitClaudeMd" in _frontmatter(p)}
        self.assertEqual(has, {"explorer.md"})
        self.assertEqual(_frontmatter(PLUGIN_ROOT / "agents" / "explorer.md")["omitClaudeMd"], "true")

    def test_agent_frontmatter_has_no_duplicate_keys_or_disallowed_entries(self):
        # _frontmatter() builds a dict, which hides a repeated key; read the raw lines instead.
        bad = []
        for p in _agent_files():
            head = p.read_text(encoding="utf-8").split("\n---\n", 1)[0].split("\n")[1:]
            keys = [l.partition(":")[0] for l in head if ":" in l and not l.startswith((" ", "\t", "#"))]
            bad += ["%s key %s" % (p.name, k) for k in sorted(set(keys)) if keys.count(k) > 1]
            raw = [l for l in head if l.startswith("disallowedTools:")]
            items = [t.strip().strip("\"'") for t in raw[0].partition(":")[2].strip().strip("[]").split(",")] if raw else []
            bad += ["%s tool %s" % (p.name, t) for t in sorted(set(items)) if items.count(t) > 1]
        self.assertEqual(bad, [])

    def test_omp_workers_and_brief_template_exclude_dispatch(self):
        """omp twin of the disallowedTools check: generated omp agents carry
        `spawns: "none"`, and the brief template tells generic `task` workers
        (which no atlas definition covers) not to dispatch."""
        missing = [
            p.name
            for p in sorted((PLUGIN_ROOT / "omp" / "agents").glob("*.md"))
            if 'spawns: "none"' not in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(missing, [], "omp agents that can still spawn: %s" % missing)
        kit = PLUGIN_ROOT / "skills/atlas-orchestrate/references/subagent-kit.md"
        self.assertIn("You do not dispatch subagents", kit.read_text(encoding="utf-8"))

    def test_every_agent_spec_says_it_does_not_dispatch(self):
        """Frontmatter is the belt; the prose stops the agent burning turns
        fighting a deny it did not expect."""
        missing = [
            p.name
            for p in sorted((PLUGIN_ROOT / "agents").glob("*.md"))
            if "You do not dispatch" not in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(missing, [])

    def test_verifier_and_explorer_refuse_forking(self):
        """The fresh-dispatch doctrine must live at the agent-definition source,
        not only in subagent-kit.md (which loads only with that output style)."""
        needle = "must always be dispatched fresh, never forked"
        missing = []
        for name in ("verifier.md", "explorer.md"):
            path = PLUGIN_ROOT / "agents" / name
            if needle not in path.read_text(encoding="utf-8"):
                missing.append(name)
        self.assertEqual(
            missing,
            [],
            "agents lacking the fresh-dispatch (never forked) instruction: %s"
            % missing,
        )

    def test_hook_denies_a_dispatch_from_a_subagent_transcript(self):
        payload = {
            "session_id": "agent-deadbeef",
            "hook_event_name": "PreToolUse",
            "tool_name": "Agent",
            "transcript_path": "/x/projects/p/sess/subagents/agent-deadbeef.jsonl",
            "tool_input": {"subagent_type": "atlas:explorer", "prompt": "ToolSearch()"},
        }
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        r = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "dispatch_tripwire.py")],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            cwd=scratch.name,
            env=dict(os.environ, ATLAS_PROJECT_ROOT=scratch.name),
        )
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def test_the_deny_precedes_the_drift_kill_switch_and_the_db(self):
        """Placement is the whole trick: a subagent's session has no run row, so
        anything after current_run_id() would return early and never deny."""
        src = (HOOKS_DIR / "dispatch_tripwire_core.py").read_text(encoding="utf-8")
        body = src[src.index("def main():") :]
        deny_at = body.index("_deny_nested_dispatch")
        self.assertLess(deny_at, body.index('knob_off("ATLAS_TRIPWIRE")'))
        self.assertLess(deny_at, body.index("import atlas_db"))


class ReadOnlyAgentsDoNotWriteContract(unittest.TestCase):
    """An agent whose frontmatter disallows Write must not instruct itself,
    in prose, to write a report file anyway - that contradiction sends the
    agent to fight its own tool deny instead of returning the report."""

    def test_write_disallowed_agents_do_not_instruct_writing_a_file(self):
        import re

        narrow_write_instruction = re.compile(
            r"(?<!not )(?<!never )(?<!don't )"
            r"\bwrite (your|the|this|a) (full )?"
            r"(report|audit|inventory|findings|output|plan)s?\b.{0,40}?\bto\b",
            re.IGNORECASE | re.DOTALL,
        )
        bad = []
        for path in _agent_files():
            fm = _frontmatter(path)
            if "Write" not in fm.get("disallowedTools", ""):
                continue
            body = path.read_text(encoding="utf-8")
            match = narrow_write_instruction.search(body)
            if match:
                bad.append("%s: %r" % (path.name, match.group(0)))
        self.assertEqual(
            bad,
            [],
            "read-only agents instructed to write a file despite no Write access: %s"
            % bad,
        )


class RightSizedDelegationContract(unittest.TestCase):
    """The loop does the work; a subagent is one call with a reason, never a squad for a one-file change."""

    def test_a_test_run_can_pair_an_implementer(self):
        """Condition (g) must accept a deterministic test, not only a verifier
        dispatch -- otherwise every task costs two subagents by construction."""
        src = (HOOKS_DIR / "completion_gate_core.py").read_text(encoding="utf-8")
        self.assertIn("_test_verified_this_run", src)
        self.assertIn("_unpaired_implementer_dispatches(session)", src)
        self.assertRegex(src, r"-\s*_test_verified_this_run\(\s*root,\s*session,")

    def test_orchestrate_skill_documents_the_wave_ladder(self):
        text = OrchestrationContract()._body()
        self.assertIn("Right-size the wave", text)
        self.assertIn("Subagents never dispatch subagents", text)
        # The old absolute rule forced a verifier dispatch onto every task.
        self.assertNotIn(
            "every `atlas:implementer` dispatch MUST be followed by an "
            "`atlas:verifier` dispatch",
            text,
        )

    def test_doing_it_yourself_never_means_grading_it_yourself(self):
        """One main loop must not be read as 'skip the independent check'."""
        text = OrchestrationContract()._body()
        self.assertIn("Doing the work yourself never means grading it yourself", text)
        self.assertIn("Call `atlas:verifier` once over the finished change", text)

    def test_deny_tier_excludes_the_orchestrator_sanctioned_writes(self):
        """The gate orders docs//.atlas/ writes at closeout. Counting them
        against the inline budget would deny the remediation it just demanded."""
        src = (HOOKS_DIR / "dispatch_tripwire_core.py").read_text(encoding="utf-8")
        self.assertIn("unsanctioned_inline_ops_since_last_dispatch", src)
        self.assertNotIn(
            "atlas_db.inline_ops_since_last_dispatch(conn, run_id)\n    except",
            src,
        )


class QuietTerminalContract(unittest.TestCase):
    """Measured before the fix: SessionStart emitted 9,820 bytes, 10,874 of them
    the memory block -- ~40 lines of tool-error telemetry and the same lesson
    repeated once per subagent scope. It scrolls past unread and buries anything
    that matters."""

    MAX_BOOT_BYTES = 5000

    def test_session_boot_emission_stays_small(self):
        # Boot a throwaway project, never the developer's checkout: the boot
        # carry-over re-stamps open board rows to this session id, so booting
        # REPO_ROOT emptied the live plan in <repo>/.atlas/.run/todos.json.
        # The scratch board holds open rows of another session so the
        # carry-over path still runs and its output is still measured.
        repo = _mkrepo()
        self.addCleanup(shutil.rmtree, repo, True)
        run_dir = Path(repo, ".atlas", ".run")
        run_dir.mkdir(parents=True)
        now = time.time()
        items = [
            {
                "id": "t%d" % i,
                "title": "open plan row %d" % i,
                "status": "pending",
                "session_id": "other-session",
                "origin": "todowrite",
                "created_at": now,
                "updated_at": now,
            }
            for i in range(12)
        ]
        (run_dir / "todos.json").write_text(
            json.dumps(
                {"version": 1, "root": repo, "updated_at": now, "items": items}
            ),
            encoding="utf-8",
        )
        r = subprocess.run(
            [sys.executable, str(HOOKS_DIR / "session_boot.py")],
            input=json.dumps(
                {
                    "hook_event_name": "SessionStart",
                    "session_id": "contract",
                    "cwd": repo,
                    "source": "startup",
                }
            ),
            capture_output=True,
            text=True,
            cwd=repo,
            env=dict(
                os.environ,
                ATLAS_DASHBOARD="off",
                ATLAS_PROJECT_ROOT=repo,
            ),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(
            len(r.stdout),
            self.MAX_BOOT_BYTES,
            "SessionStart emitted %d bytes; the boot banner is the single "
            "largest source of terminal noise" % len(r.stdout),
        )

    def test_recall_is_capped_and_filtered(self):
        sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))
        import atlas_memory

        self.assertLessEqual(atlas_memory.RECALL_MAX_ENTRIES, 10)
        self.assertLessEqual(atlas_memory.RECALL_MAX_CHARS, 2000)
        noisy = [
            "Tool 'Write' errored 4x in tech-tools - check usage pattern",
            "User correction (agent-a870d7a4169e4bb8b): scoped to a subagent",
            "User correction (tech-tools): the only real lesson here",
        ]
        self.assertEqual(
            atlas_memory.filter_for_recall(noisy),
            ["User correction (tech-tools): the only real lesson here"],
        )

    def test_stop_hooks_do_not_announce_their_own_success(self):
        """additionalContext on Stop costs a whole model turn. A hook that only
        reports bookkeeping must stay silent."""
        for name in ("nudge.py", "memory_capture.py"):
            src = (HOOKS_DIR / name).read_text(encoding="utf-8")
            with self.subTest(hook=name):
                self.assertNotIn("Self-improvement complete", src)
                self.assertNotIn("captured {captured", src)

    def test_memory_capture_is_not_bound_to_subagent_stop(self):
        """Per-dispatch capture filed the same lesson once per subagent scope.
        The parent Stop already resolves subagent sessions."""
        cmds = _commands_for("SubagentStop")
        self.assertFalse(any("memory_capture.py" in c for c in cmds))

    def test_capture_refuses_subagent_scopes(self):
        src = (HOOKS_DIR / "memory_capture.py").read_text(encoding="utf-8")
        self.assertIn("_JUNK_SCOPE", src)
        self.assertNotIn("clean[:200]", src)  # mid-word truncation


class DecisionsAreBlockingContract(unittest.TestCase):
    """A decision written as prose scrolls past and is lost. If it gates the
    work, it has to be a blocking prompt."""

    def test_output_style_blocks_gating_decisions_with_decision_needed(self):
        text = OUTPUT_STYLE.read_text(encoding="utf-8")
        self.assertIn("Decisions block only the dependent work", text)
        self.assertIn("DECISION NEEDED:", text)
        self.assertIn("depends on the answer", text)

    def test_orchestrate_routes_a_blocked_subagent_to_a_blocking_ask(self):
        text = OrchestrationContract()._body()
        decision_at = text.index("A subagent's `DECISION NEEDED:` is a hard stop")
        self.assertIn("end the turn", text[decision_at : decision_at + 800])

    def test_no_prompt_surface_instructs_the_denied_question_tool(self):
        surfaces = [OUTPUT_STYLE, PLUGIN_ROOT / "references" / "operating-contract.md"]
        surfaces += sorted((PLUGIN_ROOT / "skills" / "atlas-orchestrate").rglob("*.md"))
        hits = [p.name for p in surfaces if "AskUserQuestion" in p.read_text(encoding="utf-8")]
        self.assertEqual(hits, [])


class SimpleTaskAndApprovalText(unittest.TestCase):
    """One simple-task rule, one approval rule, one test-ownership sentence."""

    ORCH = PLUGIN_ROOT / "skills" / "atlas-orchestrate"

    def _read(self, path):
        return " ".join(path.read_text(encoding="utf-8").split())

    def test_simple_task_is_defined_once_and_matches_the_hook(self):
        laws = self._read(self.ORCH / "references" / "team-mode.md")
        self.assertIn("edits touch at most one target-code file", laws)
        self.assertEqual(laws.count("one working seat or effort `low`"), 1)
        surfaces = sorted(self.ORCH.rglob("*.md")) + [REPO_ROOT / "CLAUDE.md"]
        for path in surfaces:
            text = self._read(path)
            for gone in ("never licenses", "does not widen", "not widen that limit"):
                self.assertNotIn(gone, text, path.name)
            if path.name != "team-mode.md":
                self.assertNotIn("one working seat or effort `low`", text, path.name)

    def test_approval_is_not_asked_per_wave(self):
        skill = self._read(self.ORCH / "SKILL.md")
        self.assertNotIn("names the first wave", skill)
        self.assertIn("Wait only before a push, commit, PR, migration", skill)
        self.assertIn("High effort asks once", skill)

    def test_who_runs_tests(self):
        laws = self._read(self.ORCH / "references" / "team-mode.md")
        self.assertIn("The implementer runs its slice's tests; the lead runs the final gate once.", laws)

    def test_stale_warnings_are_checked_not_obeyed(self):
        self.assertIn("is something to check, not a rule", self._read(OUTPUT_STYLE))


class BootDoesNotRepeatTheStyle(unittest.TestCase):
    """Hosts with the output style (Claude Code, omp) get it once; Codex and Pi keep it in boot."""

    def _boot(self, **extra):
        with tempfile.TemporaryDirectory() as home:
            env = {
                "PATH": os.environ.get("PATH", ""), "HOME": home, "ATLAS_HOME": os.path.join(home, "a"),
                "CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT), "ATLAS_DASHBOARD": "off",
                "ATLAS_UPDATE_CHECK": "off", "ATLAS_ANALYTICS": "off", **extra,
            }
            out = subprocess.run(
                [sys.executable, str(HOOKS_DIR / "session_boot.py")],
                input=json.dumps({"cwd": home, "session_id": "s", "source": "startup"}),
                capture_output=True, text=True, env=env, cwd=home, timeout=60,
            ).stdout
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def test_claude_boot_leaves_routing_and_progress_to_the_style(self):
        text = self._boot(CLAUDECODE="1", CLAUDE_CODE_ENTRYPOINT="cli")
        self.assertNotIn("Routing:", text)
        self.assertNotIn("Before the first tool call", text)
        self.assertIn("Every user-visible reply opens", text)  # the glyph table is only here
        self.assertIn("Team flow", text)

    def test_codex_boot_keeps_both(self):
        text = self._boot(PLUGIN_ROOT=str(PLUGIN_ROOT))
        self.assertIn("Routing:", text)
        self.assertIn("Before the first tool call", text)

    def test_omp_with_the_style_off_keeps_routing(self):
        self.assertNotIn("Routing:", self._boot(ATLAS_HARNESS="omp"))
        self.assertIn("Routing:", self._boot(ATLAS_HARNESS="omp", ATLAS_STYLE="off"))


class DeniedToolFallbackContract(unittest.TestCase):
    """A user may deny AskUserQuestion, ScheduleWakeup/CronCreate, Workflow or
    SendMessage in their Claude settings; a bare deny removes the tool from the
    model's context. Every instruction that leans on one names a fallback."""

    @staticmethod
    def _body(path):
        text = path.read_text(encoding="utf-8")
        if text.startswith("---"):
            end = text.find("\n---", 3)
            if end != -1:
                text = text[end + 4 :]
        return text

    def _read(self, rel):
        return self._body(PLUGIN_ROOT / rel)

    def test_askuserquestion_mentions_carry_a_decision_needed_fallback(self):
        missing = []
        for sub in ("skills", "references", "output-styles", "agents"):
            for path in sorted((PLUGIN_ROOT / sub).rglob("*.md")):
                body = self._body(path)
                if "AskUserQuestion" in body and "DECISION NEEDED" not in body:
                    missing.append(str(path.relative_to(PLUGIN_ROOT)))
        self.assertEqual(missing, [])

    def test_loop_library_names_an_in_turn_fallback(self):
        text = self._read("skills/atlas-orchestrate/references/loop-library.md")
        self.assertTrue("ScheduleWakeup" in text or "cannot schedule" in text)
        self.assertIn("in the current turn", text)
        self.assertIn("Never claim a timer", text)

    def test_workflow_paths_name_the_tmux_fallback(self):
        text = self._read("skills/atlas-orchestrate/references/workflow-template.md")
        self.assertIn("spawn-team", text)
        self.assertIn("disableWorkflows", text)
        self.assertIn("spawn-team", self._read("skills/atlas-orchestrate/references/the-loop.md"))

    def test_sendmessage_mentions_name_the_board_note(self):
        for rel in (
            "references/agent-common.md",
            "agents/runner.md",
            "skills/atlas-orchestrate/references/subagent-kit.md",
        ):
            text = self._read(rel)
            at = text.index("SendMessage")
            self.assertIn("atlas_todo.py note", text[max(0, at - 700) : at + 900], rel)


class TodoBoardContract(unittest.TestCase):
    """The durable todo board: one JSON file per project, three writers
    (TodoWrite mirror, orchestrator CLI, subagent claims), and the dashboard
    surfaces that make remaining work visible."""

    def test_todo_capture_is_wired_to_todowrite(self):
        matchers = [
            m
            for ev, name, m in _dispatched()
            if ev == "PostToolUse" and name == "todo_capture"
        ]
        self.assertEqual(matchers, [
                "TodoWrite|TaskCreate|TaskUpdate|Agent|Task|collaboration\\.spawn_agent|Bash"
                "|mcp__mcp_search__work_state_write|mcp__plugin_claude-mem_mcp-search__work_state_write"
            ])

    def test_codex_hooks_list_the_same_events_and_groups_as_claude_hooks(self):
        claude = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        codex = json.loads((HOOKS_DIR / "hooks.codex.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(set(claude), set(codex))
        for event, groups in claude.items():
            cmds = lambda gs: [h["command"] for g in gs for h in g["hooks"]]
            self.assertEqual(cmds(groups), cmds(codex[event]), event)
        blob = json.dumps(claude)
        self.assertNotIn("mcp__mcp_search_work_state_write", blob)  # dead single-underscore name

    def test_gate_falls_back_to_board_and_ledger(self):
        src = "".join(
            (HOOKS_DIR / name).read_text(encoding="utf-8")
            for name in ("completion_gate_core.py", "gate_docs_todos.py")
        )
        self.assertIn("_board_open_todos", src)
        self.assertIn("_ledger_open_todos", src)
        self.assertIn("todos.json", src)
        # Manual notes and other sessions' items never block this session.
        self.assertIn('item.get("origin") != "manual"', src)
        self.assertIn('item.get("session_id") == session_id', src)

    def test_session_boot_carries_over_the_board(self):
        src = (HOOKS_DIR / "session_boot_core.py").read_text(encoding="utf-8")
        self.assertIn("carry_over", src)
        self.assertIn("atlas_todo", src)

    def test_orchestrate_names_the_todo_store(self):
        """The skill must tell the orchestrator where work is recorded when
        TodoWrite is unavailable."""
        body = OrchestrationContract()._body()
        self.assertIn("todos.json", body)
        self.assertIn("atlas_todo.py", body)

    def test_subagent_kit_carries_the_claim_protocol(self):
        text = (
            PLUGIN_ROOT
            / "skills"
            / "atlas-orchestrate"
            / "references"
            / "subagent-kit.md"
        ).read_text(encoding="utf-8")
        self.assertIn("claim", text.lower())
        self.assertIn("atlas_todo.py", text)

    def test_dashboard_serves_board_and_agents(self):
        server = (SCRIPTS_DIR / "atlas_dashboard.py").read_text(encoding="utf-8")
        for marker in (
            "/api/todo",
            "/api/agents",
            "/api/memory",
            "dashboard_ui",
            "/ui/",
            "/api/v2/stream",
            "atlas_dash_work",
            "atlas_dash_irc",
            "X-Atlas-Token",
            "compare_digest",
        ):
            self.assertIn(marker, server, marker)
        # The page itself is static now: no embedded UI string in the server.
        self.assertNotIn("UI_HTML", server)
        ui_dir = SCRIPTS_DIR / "dashboard_ui"
        self.assertTrue((ui_dir / "index.html").is_file())
        self.assertTrue((ui_dir / "js" / "pages" / "work.js").is_file())
        for module, routes in (
            ("atlas_dash_work.py", ("/api/v2/todos",)),
            ("atlas_dash_irc.py", ("/api/v2/irc",)),
            ("atlas_dash_colony.py", ("/api/v2/colony",)),
        ):
            src = (SCRIPTS_DIR / module).read_text(encoding="utf-8")
            for route in routes:
                self.assertIn(route, src, route)


class SkillPathsContract(unittest.TestCase):
    """Auto-trigger scoping via the `paths:` frontmatter field.

    Two skills whose paths lists share identical literal globs both
    auto-activate together on every matching edit, so literal entries must
    stay unique across the fleet.
    """

    def _skill_paths(self) -> dict:
        import ast

        out = {}
        for skill_md in sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md")):
            raw = _frontmatter(skill_md).get("paths", "")
            if not raw:
                continue
            out[skill_md.parent.name] = ast.literal_eval(raw)
        return out

    def test_no_two_skills_share_identical_paths_globs(self):
        owners = {}
        for skill, globs in self._skill_paths().items():
            for glob in globs:
                owners.setdefault(glob, []).append(skill)
        self.assertEqual(
            [],
            [
                "%s: %s" % (glob, skills)
                for glob, skills in owners.items()
                if len(skills) > 1
            ],
            "skills share identical literal paths globs (co-activate together)",
        )


class GateScopeContract(unittest.TestCase):
    """Python and omp gate-scope helpers must share one rule (same markers/roots)."""

    def _ts_list(self, name: str) -> list:
        import re

        text = (PLUGIN_ROOT / "omp" / "scope.ts").read_text(encoding="utf-8")
        m = re.search(r"export const %s = \[(.*?)\];" % name, text, re.S)
        self.assertIsNotNone(m, name)
        assert m is not None
        return re.findall(r'"([^"]+)"', m.group(1))

    def test_scope_markers_match_between_python_and_omp(self):
        sys.path.insert(0, str(SCRIPTS_DIR))
        import atlas_scope

        self.assertEqual(
            list(atlas_scope.PROJECT_MARKERS), self._ts_list("PROJECT_MARKERS")
        )
        self.assertEqual(
            list(atlas_scope.SCRATCH_ROOTS), self._ts_list("SCRATCH_ROOTS")
        )


class TestIsolationContract(unittest.TestCase):
    """No atlas test may write to the real ~/.atlas."""

    def test_every_test_module_imports_isolation_helper(self):
        missing = [
            str(p.relative_to(PLUGIN_ROOT))
            for d in (HOOKS_DIR, SCRIPTS_DIR)
            for p in sorted(d.glob("test_*.py"))
            if "import _test_isolation" not in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(missing, [], "test modules missing `import _test_isolation`")

    def test_helper_redirects_state_away_from_real_home(self):

        real = os.path.join(_test_isolation.REAL_HOME, ".atlas")
        for var, value in _test_isolation.ISOLATED_ENV.items():
            self.assertFalse(value.startswith(real), var)
            # TMUX_TMPDIR is deliberately a short /tmp path (unix socket paths cap ~104 chars,
            # see _test_isolation); it is a private dir, never the user's home or ~/.atlas.
            if var != "TMUX_TMPDIR":
                self.assertTrue(value.startswith(_test_isolation.ROOT), var)

    def test_fault_record_honours_atlas_home(self):
        sys.path.insert(0, str(SCRIPTS_DIR))
        import atlas_faults

        with tempfile.TemporaryDirectory() as home:
            old = os.environ.get("ATLAS_HOME")
            os.environ["ATLAS_HOME"] = home
            try:
                atlas_faults.record("contract-test", RuntimeError("boom"))
            finally:
                if old is None:
                    os.environ.pop("ATLAS_HOME", None)
                else:
                    os.environ["ATLAS_HOME"] = old
            lines = Path(home, "hook-faults.jsonl").read_text().splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["hook"], "contract-test")


class HeaderSsotTests(unittest.TestCase):
    """B5: the status-header template lives only in operating-contract.json."""

    ROOT = Path(__file__).resolve().parent.parent
    # Files allowed to carry the literal template (loaders' fail-open fallback,
    # or a docstring naming it). Anything else must read the contract.
    ALLOWED = {
        "hooks/session_boot_core.py",
        "hooks/completion_gate_core.py",
        "hooks/gate_contract_team.py",  # the header loader and its fail-open fallback live here
        "omp/style.ts",
        # Prose only (toast text, doc comment); neither builds or checks the header.
        "mod/host/discipline.ts",
        "mod/register.ts",
    }

    def _doc(self):
        return json.loads(
            (self.ROOT / "contracts" / "operating-contract.json").read_text(
                encoding="utf-8"
            )
        )

    def test_contract_has_header_fields(self):
        doc = self._doc()
        self.assertEqual(doc["headerTemplate"], "**ATLAS** | <glyph> <phase> | <state>")
        self.assertEqual(len(doc["phases"]), 8)
        rx = re.compile(doc["headerFirstLinePattern"])
        self.assertTrue(rx.match("ATLAS | \U0001f50d research 2/5 | hello"))
        self.assertIsNone(rx.match("ATLAS | research | x"))

    def test_no_stray_literal_template(self):
        stray = []
        for p in list(self.ROOT.rglob("*.py")) + list(self.ROOT.rglob("*.ts")):
            rel = p.relative_to(self.ROOT).as_posix()
            if "node_modules" in rel or "test_" in p.name or ".test." in p.name:
                continue
            if (
                "ATLAS | <" in p.read_text(encoding="utf-8", errors="ignore")
                and rel not in self.ALLOWED
            ):
                stray.append(rel)
        self.assertEqual(stray, [])

    def test_boot_and_gate_use_contract_template(self):
        import completion_gate_core as cg
        import session_boot_core as sb

        doc = self._doc()
        self.assertEqual(sb.header_template(), doc["headerTemplate"])
        self.assertIn(
            "`" + doc["headerTemplate"].replace("<state>", "<one-line state>") + "`",
            cg._header_reason_part(doc),
        )


class ReleaseVersionContractTests(unittest.TestCase):
    """A bump must land in plugin.json, marketplace.json and CHANGELOG together
    (.github/workflows/release.yml publishes from them)."""

    @staticmethod
    def _vt(v):
        return tuple(int(x) for x in v.split("."))

    def _plugin_version(self):
        return json.loads(
            (PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text("utf-8")
        )["version"]

    @_needs_source_tree
    def test_marketplace_matches_plugin_json(self):
        mk = json.loads(
            (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8")
        )
        got = [p["version"] for p in mk["plugins"] if p["name"] == "atlas"]
        self.assertEqual(got, [self._plugin_version()])

    def test_changelog_top_version_not_behind_plugin_json(self):
        text = (PLUGIN_ROOT / "CHANGELOG.md").read_text("utf-8")
        m = re.search(r"^##\s+(\d+\.\d+\.\d+)", text, re.M)
        assert m is not None
        top = m.group(1)
        self.assertGreaterEqual(self._vt(top), self._vt(self._plugin_version()))

    @_needs_source_tree
    def test_all_plugin_versions_agree(self):
        """scripts/check_versions.py: plugin.json, marketplace, CHANGELOG, README."""
        spec = importlib.util.spec_from_file_location(
            "check_versions", REPO_ROOT / "scripts" / "check_versions.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        errors, _warnings = mod.check(REPO_ROOT)
        self.assertEqual(errors, [])


class DisplayChecksContract(unittest.TestCase):
    """Every display- doctor check is documented, and the mod stays declared."""

    def test_display_check_ids_documented_in_skill(self):
        src = (PLUGIN_ROOT / "scripts" / "doctor_display_checks.py").read_text("utf-8")
        ids = set(re.findall(r'"(display-[a-z-]+)"', src))
        self.assertTrue(ids, "no display- check ids found in doctor_display_checks.py")
        skill = (PLUGIN_ROOT / "skills" / "atlas-doctor" / "SKILL.md").read_text("utf-8")
        self.assertEqual(sorted(i for i in ids if f"`{i}`" not in skill), [])

    def test_hooks_json_still_declares_mod_module(self):
        hooks = json.loads((PLUGIN_ROOT / "hooks" / "hooks.json").read_text("utf-8"))
        self.assertIn("../mod/register.ts", hooks.get("modules", []))

    def test_mod_never_stores_the_host_context(self):
        """The host drops the whole mod when `$` is assigned, bound, returned or spread (09a0dd86: `engine = $`); mod/host-load-rules.test.ts is the full check."""
        bad = re.compile(r"(?:[^=!<>]=\s*|return\s+|\.\.\.)\$\s*(?:[;\n}\])]|$)")
        hits = []
        for f in sorted((PLUGIN_ROOT / "mod").rglob("*.ts*")):
            if re.search(r"\.(test|mut\.test)\.tsx?$|\.d\.ts$", f.name) or "fixtures" in f.parts or "node_modules" in f.parts:
                continue
            for n, line in enumerate(f.read_text("utf-8").splitlines(), 1):
                code = line.split("//")[0]
                if bad.search(code):
                    hits.append(f"{f.relative_to(PLUGIN_ROOT)}:{n}: {line.strip()}")
        self.assertEqual(hits, [])


class ModTypesContractSync(unittest.TestCase):
    """types/index.d.ts must stay self-contained, so it carries a copy of the snapshot types in mod/contract.ts."""

    BEGIN = "// ---- BEGIN shared snapshot types"
    END = "// ---- END shared snapshot types ----"

    def _block(self, rel: str) -> str:
        text = (PLUGIN_ROOT / rel).read_text("utf-8")
        self.assertEqual(text.count(self.BEGIN), 1, f"{rel}: expected one BEGIN marker")
        self.assertEqual(text.count(self.END), 1, f"{rel}: expected one END marker")
        start = text.index("\n", text.index(self.BEGIN)) + 1
        return text[start : text.index(self.END)].strip()

    def test_shared_snapshot_block_identical(self):
        a, b = self._block("mod/contract.ts"), self._block("types/index.d.ts")
        self.assertTrue(a, "shared block is empty")
        self.assertEqual(a, b, "mod/contract.ts and types/index.d.ts shared snapshot blocks drifted; edit both")


class SkillTriggerPhrasing(unittest.TestCase):
    """The plain ways people ask for a skill's job must appear in its trigger text. Live probes (17.18.0, Sonnet,
    two runs each) loaded no skill for "Write unit tests for the parser module", "Commit my work" and "There's a
    bug: parse returns wrong output, find the root cause": the model did the job ad hoc without the skill's
    evidence gates. Claude Code matches on description + when_to_use, so the phrases live there."""

    PHRASES = {
        "atlas-testing": ("write tests", "unit test"),
        "atlas-ship": ("commit my work", "commit my changes"),
        "atlas-debug": ("bug", "wrong output", "crash"),
    }

    def test_plain_phrasings_are_in_the_trigger_text(self):
        missing = []
        for skill, phrases in self.PHRASES.items():
            fm = _frontmatter(PLUGIN_ROOT / "skills" / skill / "SKILL.md")
            when = fm.get("when_to_use", "").lower()
            missing += [f"{skill}: {p!r}" for p in phrases if p not in when]
        self.assertEqual(missing, [])

    def test_trigger_text_stays_under_the_listing_cap(self):
        for skill in self.PHRASES:
            fm = _frontmatter(PLUGIN_ROOT / "skills" / skill / "SKILL.md")
            self.assertLessEqual(len(fm.get("description", "")) + len(fm.get("when_to_use", "")), 1536, skill)


class DocsTellTheTruthContract(unittest.TestCase):
    """What a skill, agent prompt or reference doc tells the model or the user must exist in the code.

    Each test here pins one class of false statement found in the 17.20.0 truth review: a skill command that
    errors because its script path is relative to the user's project, a documented env knob no code reads, a
    doc link that leads nowhere, and a reference whose counts and tables drifted from disk."""

    REFERENCE = REPO_ROOT / "docs" / "reference" / "atlas-reference.md"
    # Placeholders that look like a knob but name none.
    ENV_PLACEHOLDERS = {"ATLAS_KEY"}
    CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".mjs", ".json", ".sh", ".yml", ".yaml", ".toml"}

    def _prompt_docs(self):
        out = []
        for sub in ("skills", "agents", "references", "output-styles"):
            out += sorted((PLUGIN_ROOT / sub).rglob("*.md"))
        return out

    def _code_text(self) -> str:
        chunks = []
        for base in (PLUGIN_ROOT, REPO_ROOT / "telemetry", REPO_ROOT / "scripts", REPO_ROOT / "pi"):
            if not base.is_dir():
                continue
            for dirpath, dirnames, filenames in os.walk(base):
                dirnames[:] = [d for d in dirnames if d not in ("node_modules", "__pycache__", ".git")]
                for name in filenames:
                    if os.path.splitext(name)[1] in self.CODE_SUFFIXES:
                        with contextlib.suppress(OSError):
                            chunks.append(Path(dirpath, name).read_text(encoding="utf-8", errors="ignore"))
        return "\n".join(chunks)

    def test_skill_commands_anchor_their_bundled_scripts(self):
        """`python3 scripts/x.py` in a skill runs in the user's project, where no such file exists (exit 2). A
        bundled script is named through ${CLAUDE_SKILL_DIR} or ${CLAUDE_PLUGIN_ROOT}."""
        bad = []
        pat = re.compile(r"(?:python3?|bash|sh)\s+[\"']?(scripts/[\w.-]+\.(?:py|sh))")
        for md in sorted((PLUGIN_ROOT / "skills").rglob("*.md")):
            skill_dir = PLUGIN_ROOT / "skills" / md.relative_to(PLUGIN_ROOT / "skills").parts[0]
            for n, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
                for m in pat.finditer(line):
                    rel = m.group(1)
                    if (skill_dir / rel).is_file() or (PLUGIN_ROOT / rel).is_file():
                        bad.append("%s:%d: %s" % (md.relative_to(PLUGIN_ROOT), n, m.group(0)))
        self.assertEqual(bad, [], "bundled script run by a project-relative path")

    def test_skill_frontmatter_hooks_do_not_use_skill_dir(self):
        """Claude Code does not substitute ${CLAUDE_SKILL_DIR} in skill-frontmatter hook commands (only
        ${CLAUDE_PLUGIN_ROOT}), so the command runs a "/scripts/x.py" path, exits 2 and a Stop hook then blocks every stop."""
        bad = []
        for md in sorted((PLUGIN_ROOT / "skills").glob("*/SKILL.md")):
            parts = md.read_text(encoding="utf-8").split("---", 2)
            if len(parts) == 3 and "CLAUDE_SKILL_DIR" in parts[1]:
                bad.append(str(md.relative_to(PLUGIN_ROOT)))
        self.assertEqual(bad, [], "frontmatter hook uses ${CLAUDE_SKILL_DIR}; use ${CLAUDE_PLUGIN_ROOT}/skills/<name>/...")

    @_needs_source_tree
    def test_every_documented_env_knob_is_read_by_code(self):
        code = self._code_text()
        docs = self._prompt_docs() + [PLUGIN_ROOT / "README.md", REPO_ROOT / "README.md", self.REFERENCE]
        dead = set()
        for md in docs:
            for knob in set(re.findall(r"\bATLAS_[A-Z0-9_]{2,}\b", md.read_text(encoding="utf-8"))):
                if knob not in self.ENV_PLACEHOLDERS and knob.rstrip("_") not in code:
                    dead.add("%s: %s" % (md.relative_to(REPO_ROOT), knob))
        self.assertEqual(sorted(dead), [], "documented env knob that no code reads")

    @_needs_source_tree
    def test_relative_doc_links_resolve(self):
        dead = []
        docs = [PLUGIN_ROOT / "README.md", REPO_ROOT / "README.md", self.REFERENCE]
        docs += sorted((PLUGIN_ROOT / "agents").glob("*.md")) + sorted((PLUGIN_ROOT / "references").glob("*.md"))
        for md in docs:
            for n, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
                for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", line):
                    if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith(("<", "$")):
                        continue
                    if not (md.parent / target).exists():
                        dead.append("%s:%d: %s" % (md.relative_to(REPO_ROOT), n, target))
        self.assertEqual(dead, [], "relative link to a file that does not exist")

    @_needs_source_tree
    def test_reference_counts_and_tables_match_disk(self):
        ref = self.REFERENCE.read_text(encoding="utf-8")
        inv = DocsMatchCodeContract()._inventory()
        self.assertIn("%d hook programs / %d bindings" % (inv["programs"], inv["bindings"]), ref)
        self.assertIn("%d skills" % inv["skills"], ref)
        self.assertIn("%d agents" % inv["agents"], ref)
        for stale in re.findall(r"\b(\d+) (?:hook )?programs\b", ref):
            self.assertEqual(int(stale), inv["programs"], "stale hook program count in atlas-reference.md")
        missing_hooks = sorted({p.name for p in _script_paths() if p.name not in ref})
        self.assertEqual(missing_hooks, [], "wired hook missing from atlas-reference.md")
        skills = sorted(p.name for p in (PLUGIN_ROOT / "skills").iterdir() if p.is_dir())
        self.assertEqual([s for s in skills if "`%s`" % s not in ref], [], "skill missing from atlas-reference.md")
        scripts = [p for p in SCRIPTS_DIR.glob("*.py") if not p.name.startswith(("test_", "_test_"))]
        self.assertIn("%d non-test Python scripts" % len(scripts), ref)

    def test_skill_flags_exist_in_the_script_they_are_passed_to(self):
        """A flag written after an atlas script in a skill, agent or reference must be one that script parses."""
        bad = []
        pat = re.compile(r"\b(atlas_\w+\.py)[\"'`]?((?:[ \t]+[^`\n|;&)]*)?)")
        for md in self._prompt_docs():
            text = md.read_text(encoding="utf-8").replace("\\\n", " ")
            for n, line in enumerate(text.splitlines(), 1):
                for m in pat.finditer(line):
                    script = next((d / m.group(1) for d in (SCRIPTS_DIR, HOOKS_DIR) if (d / m.group(1)).is_file()), None)
                    if script is None:
                        continue
                    src = script.read_text(encoding="utf-8")
                    own = re.split(r'\s--\s|"/atlas', m.group(2))[0]  # flags after `--` or inside a slash command are not this script's
                    for flag in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]+)", own):
                        if flag != "--help" and flag not in src:
                            bad.append("%s:%d: %s %s" % (md.relative_to(PLUGIN_ROOT), n, m.group(1), flag))
        self.assertEqual(bad, [], "flag the script does not define")

    def test_health_check_phrasings_route_to_the_doctor_skill(self):
        """atlas-setup (repair) is manual, so the only skill a model can load for 'is atlas healthy' is atlas-doctor."""
        when = _frontmatter(PLUGIN_ROOT / "skills" / "atlas-doctor" / "SKILL.md").get("when_to_use", "").lower()
        for phrase in ("atlas doctor", "atlas health check"):
            self.assertIn(phrase, when)



class HeaderCorpusContract(unittest.TestCase):
    """contracts/header-corpus.json is read by the gate's parser here and by the mod's parser in mod/contract-pattern.test.ts."""

    def _corpus(self) -> list:
        return json.loads((PLUGIN_ROOT / "contracts" / "header-corpus.json").read_text(encoding="utf-8"))["cases"]

    def test_gate_parser_agrees_with_every_corpus_case(self) -> None:
        sys.path.insert(0, str(HOOKS_DIR))
        import completion_gate_core as cg

        for case in self._corpus():
            with self.subTest(case=case["name"]):
                m = cg.parse_status_header(case["text"])
                self.assertEqual(m is not None, case["match"])
                self.assertEqual(m.group(1) if m else None, case["phase"])

    def test_corpus_covers_the_audited_cases(self) -> None:
        names = " | ".join(c["name"] for c in self._corpus())
        for want in ("leading blank line", "leading spaces", "bold brand", "missing glyph", "n/m counter", "wrong case", "not on the first non-empty line", "crlf", "vertical tab", "form feed", "line separator", "byte order mark"):
            self.assertIn(want, names)

    def test_phase_table_has_fixed_case_label_and_distinct_known_tone(self) -> None:
        phases = json.loads((PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(encoding="utf-8"))["phases"]
        ui = (PLUGIN_ROOT / "mod" / "design" / "atlas-ui.ts").read_text(encoding="utf-8")
        token_def = re.search(r"export type Token = ([^;]+);", ui)
        assert token_def is not None
        tokens = set(re.findall(r"'(\w+)'", token_def.group(1)))
        for p in phases:
            with self.subTest(phase=p["id"]):
                self.assertEqual(p["label"], p["label"].lower())
                self.assertIn(p["tone"], tokens)
        self.assertEqual(len({p["tone"] for p in phases}), len(phases))

    def test_phase_table_has_one_single_cell_glyph_per_phase(self) -> None:
        phases = json.loads((PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(encoding="utf-8"))["phases"]
        for p in phases:
            with self.subTest(phase=p["id"]):
                self.assertEqual(len(p["cell"]), 1)
        self.assertEqual(len({p["cell"] for p in phases}), len(phases))

    def test_header_template_is_the_bold_brand_and_the_plain_form_still_matches(self) -> None:
        doc = json.loads((PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(encoding="utf-8"))
        self.assertTrue(doc["headerTemplate"].startswith("**ATLAS** | "))
        pattern = re.compile(doc["headerFirstLinePattern"])
        self.assertTrue(pattern.match("ATLAS | \U0001f527 implement | x"))
        self.assertTrue(pattern.match("**ATLAS** | \U0001f527 implement | x"))

    def test_output_style_asks_for_bold_brand_and_gate_accepts_both_brands(self) -> None:
        style = (PLUGIN_ROOT / "output-styles" / "atlas-orchestrator.md").read_text(encoding="utf-8")
        self.assertIn("`**ATLAS** | <glyph> <phase> | <state>`", style)
        pattern = re.compile(json.loads((PLUGIN_ROOT / "contracts" / "operating-contract.json").read_text(encoding="utf-8"))["headerFirstLinePattern"])
        self.assertTrue(pattern.match("**ATLAS** | 🔧 implement | x"))
        self.assertTrue(pattern.match("ATLAS | 🔧 implement | x"))
        self.assertFalse(pattern.match("**ATLAS** | implement | x"))


class ChangelogTypographyContract(unittest.TestCase):
    """Changelogs use U.S. keyboard punctuation only (writing-style rule): no en/em dash, curly quotes, ellipsis."""

    BANNED = re.compile("[–—‘’“”…]")
    INLINE_CODE = re.compile(r"`[^`]*`")

    @_needs_source_tree
    def test_tracked_changelogs_have_no_banned_typography(self) -> None:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", "-z"], check=True, capture_output=True, text=True
        ).stdout
        paths = [
            p for p in out.split("\0")
            if p.lower().endswith(".md") and "changelog" in Path(p).name.lower()
        ]
        self.assertTrue(paths, "git ls-files found no changelogs")
        hits = []
        for rel in paths:
            fenced = False
            for n, line in enumerate((REPO_ROOT / rel).read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith("```"):
                    fenced = not fenced
                    continue
                # Fenced blocks and inline code spans quote literals from code or output, so they are exempt.
                if not fenced and self.BANNED.search(self.INLINE_CODE.sub("", line)):
                    hits.append("%s:%d" % (rel, n))
        self.assertEqual(hits, [], "banned typography in changelog (use - , ' \" ...): %s" % ", ".join(hits[:20]))


class EnvDocContract(unittest.TestCase):
    """Every ATLAS_* name quoted by non-test Python under hooks/ and scripts/ has a row in references/env.md.

    Python only: the omp and mod TypeScript names are listed in env.md by hand.
    """

    LITERAL = re.compile(r"""["'](ATLAS_[A-Z0-9_]*[A-Z0-9])["']""")

    def test_every_atlas_env_name_in_code_is_documented(self) -> None:
        doc = (PLUGIN_ROOT / "references" / "env.md").read_text(encoding="utf-8")
        documented = set(re.findall(r"^\| `(ATLAS_[A-Z0-9_]+)` \|", doc, re.M))
        used: dict[str, str] = {}
        for base in (HOOKS_DIR, SCRIPTS_DIR):
            for p in sorted(base.rglob("*.py")):
                n = p.name
                if n.startswith(("test_", "_test")) or n.endswith("_test.py") or "test-" in n:
                    continue
                for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    if line.lstrip().startswith("#"):
                        continue
                    for name in self.LITERAL.findall(line):
                        used.setdefault(name, p.name)
        self.assertTrue(used, "found no ATLAS_* names; the scan is broken")
        missing = sorted("%s (%s)" % (k, v) for k, v in used.items() if k not in documented)
        self.assertEqual(missing, [], "ATLAS_* names read in code but missing from references/env.md: %s" % ", ".join(missing))


class SourceTreeSkipContract(unittest.TestCase):
    """Tests that read repo-level files skip, not fail, when the suite runs from an installed copy."""

    def test_a_broken_source_tree_is_not_mistaken_for_an_install(self):
        """Under <repo>/plugins/ with a .claude-plugin/ dir beside it, a missing marketplace.json is a defect."""
        if PLUGIN_ROOT.parent.name == "plugins" and (REPO_ROOT / ".claude-plugin").is_dir():
            self.assertTrue(
                (REPO_ROOT / ".claude-plugin" / "marketplace.json").is_file(),
                "source tree has .claude-plugin/ but no marketplace.json: repo-level tests would skip silently",
            )

    def _repo_level_ids(self):
        ids = []
        for cname, cls in sorted(globals().items()):
            if not (isinstance(cls, type) and issubclass(cls, unittest.TestCase)) or cls is type(self):
                continue
            for name in sorted(dir(cls)):
                if not name.startswith("test"):
                    continue
                if getattr(cls, "_needs_source_tree", False) or getattr(getattr(cls, name), "_needs_source_tree", False):
                    ids.append("%s.%s.%s" % (__name__, cname, name))
        return ids

    def test_repo_level_tests_skip_without_the_source_tree(self):
        import io

        ids = self._repo_level_ids()
        self.assertGreaterEqual(len(ids), 9, "expected the repo-level tests to be marked: %s" % ids)
        suite = unittest.defaultTestLoader.loadTestsFromNames(ids)
        with mock.patch.object(sys.modules[__name__], "_has_source_tree", return_value=False):
            result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        self.assertEqual(result.testsRun, len(ids))
        self.assertEqual(len(result.skipped), len(ids), "every repo-level test must skip")
        self.assertEqual({reason for _t, reason in result.skipped}, {SOURCE_TREE_SKIP})
        self.assertEqual((result.failures, result.errors), ([], []))

class LessonTrialsWriteContract(unittest.TestCase):
    """atlas_trials writes only .atlas/memory/trials.json and .atlas/.run/trials/, never skills, commands or agents."""

    SRC = SCRIPTS_DIR / "atlas_trials.py"

    def test_source_has_one_write_path_and_names_no_asset_dir(self) -> None:
        body = self.SRC.read_text(encoding="utf-8")
        for token in (r"write_text\(", r"write_bytes\(", "shutil", r"rename\(", r"copy\("):
            self.assertNotRegex(body, token, "atlas_trials must write only through _write_atomic: %s" % token)
        self.assertEqual(body.count("_write_atomic("), 5, "def plus the ledger save, the session file, set_shown and gate_on (R016)")
        self.assertEqual(len(re.findall(r"\bopen\(", body)), 1, "only the flock file beside the ledger")
        self.assertIn('Path(root) / ".atlas" / "memory" / "trials.json"', body)
        self.assertIn('Path(root) / ".atlas" / ".run" / "trials"', body)
        for asset in ("skills", "commands", "agents"):
            self.assertNotRegex(body, r"[/\"']%s[/\"']" % asset)

    def test_a_full_trial_cycle_touches_only_the_two_allowed_places(self) -> None:
        import atlas_trials

        root = Path(tempfile.mkdtemp()).resolve()
        lessons = [
            {"text": "User correction (p): a. [noted 2026-12-15]", "kind": "correction"},
            {"text": "Assumption to avoid (p): b. [noted 2026-12-15]", "kind": "assumption"},
        ]
        with mock.patch.dict(os.environ, {"ATLAS_TRIALS": "on"}):
            atlas_trials.select(root, "s1", lessons)
            atlas_trials.credit(root, "s1", True)
        files = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
        self.assertIn(".atlas/memory/trials.json", files)
        for f in files:
            self.assertTrue(f in (".atlas/memory/trials.json", ".atlas/memory/trials.lock") or f.startswith(".atlas/.run/trials/"), f)

    def test_wiring_hooks_do_not_write_under_asset_dirs(self) -> None:
        for name in ("session_boot_core.py", "ingest_session.py"):
            body = (HOOKS_DIR / name).read_text(encoding="utf-8")
            start = body.index("_trial_filter" if name.startswith("session") else "def trial_outcome")
            seg = body[start:start + 3500]
            self.assertNotRegex(seg, r"(skills|commands|agents)[/\\\"']")


class CloseoutFinishNamedContract(unittest.TestCase):
    """Close-out contract C3: at done the lead runs `atlas_git.py finish`, so every surface that
    tells the lead how to close a run names it."""

    SURFACES = {
        "output style": OUTPUT_STYLE,
        "git-policy.md": PLUGIN_ROOT / "references" / "git-policy.md",
        "laws-and-gates.md": PLUGIN_ROOT / "skills" / "atlas-orchestrate" / "references" / "laws-and-gates.md",
        "boot text": HOOKS_DIR / "session_boot_core.py",
    }

    def test_each_plugin_surface_names_atlas_git_finish(self) -> None:
        for label, path in self.SURFACES.items():
            with self.subTest(surface=label):
                self.assertIn("atlas_git.py finish", path.read_text(encoding="utf-8"))

    @_needs_source_tree
    def test_claude_md_names_atlas_git_finish(self) -> None:
        self.assertIn("atlas_git.py finish", (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
