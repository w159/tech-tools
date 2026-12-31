import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks"))

import atlas_doctor
import atlas_db

HERE_ATLAS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_real_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_MODULE_ENV = None
_MODULE_CWD = None


def setUpModule():
    # Any test that reaches --fix/--hook resolves its project root from
    # CLAUDE_PROJECT_DIR or cwd, and its home from HOME. Point all three at a
    # temp dir for the whole module so no class can reach a real checkout.
    # Restore in tearDownModule, not unittest.addModuleCleanup: pytest does not
    # run module cleanups, so HOME and cwd leaked into every later test module.
    global _MODULE_ENV, _MODULE_CWD
    base = tempfile.mkdtemp()
    os.makedirs(os.path.join(base, "project"))
    _MODULE_ENV = mock.patch.dict(
        os.environ,
        {
            "CLAUDE_PROJECT_DIR": os.path.join(base, "project"),
            "HOME": os.path.join(base, "home"),
        },
    )
    _MODULE_ENV.start()
    _MODULE_CWD = (os.getcwd(), base)
    os.chdir(os.path.join(base, "project"))


def tearDownModule():
    os.chdir(_MODULE_CWD[0])
    _MODULE_ENV.stop()
    shutil.rmtree(_MODULE_CWD[1], True)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f)


class _SandboxTest(unittest.TestCase):
    """Hermetic sandbox: marketplace clone, installed plugin cache and state paths."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.plugins = os.path.join(self.tmp, "plugins")
        self.state = os.path.join(self.tmp, "state.json")
        self.clone = os.path.join(self.plugins, "marketplaces", "tech-tools")

        # the plugin the doctor ships inside of (defines the canonical repo)
        self.self_root = os.path.join(self.plugins, "cache", "selfplugin")  # an installed copy, not a --plugin-dir load
        write_json(
            os.path.join(self.self_root, ".claude-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "2.3.0",
                "repository": "https://github.com/w159/tech-tools",
            },
        )

        # marketplace clone offers 2.3.0; installed entry is the 1.0.1 rollback
        write_json(
            os.path.join(
                self.clone, "plugins", "atlas", ".claude-plugin", "plugin.json"
            ),
            {"name": "atlas", "version": "2.3.0"},
        )
        self.install_101 = os.path.join(
            self.plugins, "cache", "tech-tools", "atlas", "1.0.1"
        )
        write_json(
            os.path.join(self.install_101, ".claude-plugin", "plugin.json"),
            {"name": "atlas", "version": "1.0.1"},
        )
        write_json(
            os.path.join(self.install_101, ".codex-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "1.0.1",
                "skills": "./skills/",
                "hooks": "./hooks/hooks.json",
            },
        )
        write_json(
            os.path.join(self.plugins, "installed_plugins.json"),
            {
                "version": 2,
                "plugins": {
                    "atlas@tech-tools": [
                        {
                            "scope": "user",
                            "installPath": self.install_101,
                            "version": "1.0.1",
                        }
                    ]
                },
            },
        )
        write_json(
            os.path.join(self.plugins, "known_marketplaces.json"),
            {
                "tech-tools": {
                    "source": {
                        "source": "git",
                        "url": "https://github.com/henssler-financial/tech-tools.git",
                    },
                    "installLocation": self.clone,
                    "autoUpdate": True,
                }
            },
        )

        self._saved = (
            atlas_doctor.PLUGINS_DIR,
            atlas_doctor.STATE_PATH,
            os.environ.get("CLAUDE_PLUGIN_ROOT"),
            os.environ.get("ATLAS_DB"),
        )
        atlas_doctor.PLUGINS_DIR = self.plugins
        atlas_doctor.STATE_PATH = self.state
        omp_patch = mock.patch.dict(
            os.environ,
            {
                "ATLAS_OMP_PLUGINS_DIR": os.path.join(self.tmp, ".omp", "plugins"),
                # --fix/--hook repair layout and docs names under the project dir;
                # never let a test point that at the real checkout.
                "CLAUDE_PROJECT_DIR": os.path.join(self.tmp, "project"),
                "HOME": os.path.join(self.tmp, "home"),
            },
        )
        omp_patch.start()
        self.addCleanup(omp_patch.stop)
        # cwd is where project roots resolve from when CLAUDE_PROJECT_DIR is unset
        os.makedirs(os.path.join(self.tmp, "project"), exist_ok=True)
        prev_cwd = os.getcwd()
        os.chdir(os.path.join(self.tmp, "project"))
        self.addCleanup(os.chdir, prev_cwd)
        # Set after the patch.dict snapshot: its cleanup runs after tearDown and would
        # otherwise restore this value, leaking it into later test files.
        os.environ["CLAUDE_PLUGIN_ROOT"] = self.self_root
        cmux_patch = mock.patch.object(atlas_doctor, "_cmux_bin", return_value=None)
        cmux_patch.start()
        self.addCleanup(cmux_patch.stop)

    def tearDown(self):
        (
            atlas_doctor.PLUGINS_DIR,
            atlas_doctor.STATE_PATH,
            root_prev,
            db_prev,
        ) = self._saved
        if root_prev is None:
            os.environ.pop("CLAUDE_PLUGIN_ROOT", None)
        else:
            os.environ["CLAUDE_PLUGIN_ROOT"] = root_prev
        if db_prev is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = db_prev
        shutil.rmtree(self.tmp)


class AtlasDoctorTest(_SandboxTest):
    """Recreates the 2026-07-01 incident in a sandbox: marketplace pointed at
    a stale fork, installed atlas rolled back to 1.0.1 while the canonical
    repo ships 2.3.0."""

    def by_check(self, results):
        return {r["check"]: r for r in results}

    def test_count_assets_ignores_junk_entries(self):
        ip = self.install_101
        os.makedirs(os.path.join(ip, "commands"), exist_ok=True)
        os.makedirs(os.path.join(ip, "agents"), exist_ok=True)
        for d, f in (("commands", "a.md"), ("agents", "b.md")):
            open(os.path.join(ip, d, f), "w").close()
        open(os.path.join(ip, "commands", ".DS_Store"), "w").close()
        sk = os.path.join(ip, "skills", "real-skill")
        os.makedirs(sk, exist_ok=True)
        open(os.path.join(sk, "SKILL.md"), "w").close()
        # junk: a .DS_Store and a dir without SKILL.md must not count
        open(os.path.join(ip, "skills", ".DS_Store"), "w").close()
        os.makedirs(os.path.join(ip, "skills", "empty-dir"), exist_ok=True)
        counts = atlas_doctor.count_assets(ip)
        self.assertEqual(counts, {"commands": 1, "agents": 1, "skills": 1})

    def test_codex_wiring_requires_supported_manifest(self):
        ip = self.install_101
        os.remove(os.path.join(ip, ".codex-plugin", "plugin.json"))
        ok, detail = atlas_doctor.check_codex_wiring(ip)
        self.assertFalse(ok)
        self.assertIn(".codex-plugin/plugin.json absent", detail)
        write_json(
            os.path.join(ip, ".codex-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "1.0.1",
                "skills": "../skills",
                "hooks": "./hooks/missing.json",
            },
        )
        ok, detail = atlas_doctor.check_codex_wiring(ip)
        self.assertFalse(ok)
        self.assertIn("skills must be ./skills/", detail)
        self.assertIn(
            "hooks must be ./hooks/hooks.codex.json or ./hooks/hooks.json", detail
        )

    def test_codex_wiring_accepts_codex_hooks_manifest(self):
        ip = self.install_101
        write_json(
            os.path.join(ip, ".codex-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "1.0.1",
                "skills": "./skills/",
                "hooks": "./hooks/hooks.codex.json",
            },
        )
        ok, detail = atlas_doctor.check_codex_wiring(ip)
        self.assertTrue(ok, detail)

    def test_codex_wiring_passes_on_real_dev_tree(self):
        ok, detail = atlas_doctor.check_codex_wiring(HERE_ATLAS)
        self.assertTrue(ok, detail)
        self.assertIn("skills and hooks", detail)

    def test_stale_assets_detected_in_plugin_and_user_dirs(self):
        ip = self.install_101
        os.makedirs(os.path.join(ip, "skills", "atlas-uxt-swarm"), exist_ok=True)
        user_skills = os.path.join(self.tmp, "userskills")
        user_agents = os.path.join(self.tmp, "useragents")
        os.makedirs(os.path.join(user_skills, "uxt-swarm"), exist_ok=True)
        os.makedirs(os.path.join(user_skills, "orchestrate.backup-123"), exist_ok=True)
        os.makedirs(user_agents, exist_ok=True)
        open(os.path.join(user_agents, "orc-explorer.agent.md"), "w").close()
        open(os.path.join(user_agents, "orc-explorer.toml"), "w").close()
        # a live, non-deprecated asset must NOT be flagged
        os.makedirs(os.path.join(user_skills, "webapp-testing"), exist_ok=True)
        open(os.path.join(user_agents, "code-reviewer.agent.md"), "w").close()
        stale = atlas_doctor.find_stale_assets(
            ip, self.clone, "atlas", user_skills=user_skills, user_agents=user_agents
        )
        names = sorted(os.path.basename(p) for p in stale)
        self.assertEqual(
            names,
            [
                "atlas-uxt-swarm",
                "orc-explorer.agent.md",
                "orc-explorer.toml",
                "orchestrate.backup-123",
                "uxt-swarm",
            ],
        )

    def test_fix_quarantines_stale_assets(self):
        ip = self.install_101
        ghost = os.path.join(ip, "skills", "atlas-uxt-swarm")
        os.makedirs(ghost, exist_ok=True)
        results, ctx = atlas_doctor.run_checks("atlas")
        self.assertFalse(self.by_check(results)["stale-assets"]["ok"])
        actions = atlas_doctor.apply_fixes(ctx, "atlas")
        self.assertTrue(any("quarantined" in a for a in actions))
        self.assertFalse(os.path.exists(ghost))
        # quarantine is a move, not a delete: the ghost lives in the trash dir
        trash = [
            d for d in os.listdir(self.plugins) if d.startswith(".trash-atlas-setup-")
        ]
        self.assertTrue(trash)
        self.assertTrue(
            os.path.isdir(os.path.join(self.plugins, trash[0], "atlas-uxt-swarm"))
        )

    def test_orchestration_wiring_flags_missing_skill_matcher(self):
        ip = self.install_101
        write_json(
            os.path.join(ip, "hooks", "hooks.json"),
            {
                "hooks": {
                    "PostToolUse": [
                        {
                            "matcher": "Read|Agent|Task",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python3 x/dispatch_tripwire.py",
                                }
                            ],
                        }
                    ]
                }
            },
        )
        with open(os.path.join(ip, "hooks", "dispatch_tripwire.py"), "w") as f:
            f.write("# stub without auto-marking\n")
        problems = atlas_doctor.check_orchestration_wiring(ip)
        self.assertIn("PostToolUse matcher missing Skill", problems)
        self.assertTrue(any("ORCH_SKILLS" in p for p in problems))

    def test_orchestration_wiring_passes_on_current_layout(self):
        ip = self.install_101
        write_json(
            os.path.join(ip, "hooks", "hooks.json"),
            {
                "hooks": {
                    "PostToolUse": [
                        {
                            "matcher": "Read|Agent|Task|Skill",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python3 x/dispatch_tripwire.py",
                                }
                            ],
                        }
                    ]
                }
            },
        )
        with open(os.path.join(ip, "hooks", "dispatch_tripwire.py"), "w") as f:
            f.write("ORCH_SKILLS = {'atlas-orchestrate'}\nmark_orchestrating = None\n")
        self.assertEqual(atlas_doctor.check_orchestration_wiring(ip), [])

    def test_orchestration_wiring_reads_core_behind_shim(self):
        ip = self.install_101
        write_json(
            os.path.join(ip, "hooks", "hooks.json"),
            {
                "hooks": {
                    "PostToolUse": [
                        {
                            "matcher": "Read|Agent|Task|Skill",
                            "hooks": [
                                {
                                    "type": "command",
                                    "command": "python3 x/dispatch_tripwire.py",
                                }
                            ],
                        }
                    ]
                }
            },
        )
        shim = os.path.join(ip, "hooks", "dispatch_tripwire.py")
        core = os.path.join(ip, "hooks", "dispatch_tripwire_core.py")
        with open(shim, "w") as f:
            f.write("# cached-bytecode shim, no markers\n")
        with open(core, "w") as f:
            f.write("ORCH_SKILLS = {'atlas-orchestrate'}\nmark_orchestrating = None\n")
        self.assertEqual(atlas_doctor.check_orchestration_wiring(ip), [])
        with open(core, "w") as f:
            f.write("# no markers either\n")
        problems = atlas_doctor.check_orchestration_wiring(ip)
        self.assertTrue(any("ORCH_SKILLS" in p for p in problems))
        self.assertTrue(any("mark_orchestrating" in p for p in problems))
        # The message must name the core file the check actually scanned.
        self.assertTrue(any("dispatch_tripwire_core.py" in p for p in problems))

    def _dispatcher_ip(self, outer_matcher=None, drop_tripwire=False):
        """Copy the real dispatcher layout into the sandbox install."""
        src = os.path.join(HERE_ATLAS, "hooks")
        ip = self.install_101
        os.makedirs(os.path.join(ip, "hooks"), exist_ok=True)
        hooks = _load_real_json(os.path.join(src, "hooks.json"))
        if outer_matcher is not None:
            for grp in hooks["hooks"]["PostToolUse"]:
                if "event_dispatch.py" in json.dumps(grp):
                    grp["matcher"] = outer_matcher
        write_json(os.path.join(ip, "hooks", "hooks.json"), hooks)
        with open(os.path.join(src, "event_dispatch.py"), encoding="utf-8") as f:
            text = f.read()
        if drop_tripwire:
            text = text.replace('"dispatch_tripwire"', '"dispatch_tripwire_off"')
        with open(os.path.join(ip, "hooks", "event_dispatch.py"), "w") as f:
            f.write(text)
        with open(os.path.join(ip, "hooks", "dispatch_tripwire.py"), "w") as f:
            f.write("ORCH_SKILLS = {'x'}\nmark_orchestrating = None\n")
        return ip

    def test_orchestration_wiring_passes_on_real_dev_tree(self):
        self.assertEqual(atlas_doctor.check_orchestration_wiring(HERE_ATLAS), [])

    def test_orchestration_wiring_accepts_event_dispatcher_layout(self):
        ip = self._dispatcher_ip()
        self.assertEqual(atlas_doctor.check_orchestration_wiring(ip), [])

    def test_orchestration_wiring_flags_dispatcher_without_tripwire_binding(self):
        ip = self._dispatcher_ip(drop_tripwire=True)
        problems = atlas_doctor.check_orchestration_wiring(ip)
        for tool in ("Agent", "Task", "Skill"):
            self.assertIn(f"PostToolUse matcher missing {tool}", problems)

    def test_orchestration_wiring_flags_dispatcher_outer_matcher_missing_agent(self):
        ip = self._dispatcher_ip(outer_matcher="Read|Task|Skill")
        problems = atlas_doctor.check_orchestration_wiring(ip)
        self.assertIn("PostToolUse matcher missing Agent", problems)
        self.assertNotIn("PostToolUse matcher missing Task", problems)

    def test_norm_repo_treats_url_variants_as_equal(self):
        for u in (
            "https://github.com/w159/tech-tools.git",
            "https://github.com/W159/tech-tools",
            "git@github.com:w159/tech-tools.git",
        ):
            self.assertEqual(atlas_doctor.norm_repo(u), "w159/tech-tools")
        self.assertNotEqual(
            atlas_doctor.norm_repo(
                "https://github.com/henssler-financial/tech-tools.git"
            ),
            "w159/tech-tools",
        )

    def test_ver_tuple_orders_semver(self):
        self.assertLess(
            atlas_doctor.ver_tuple("1.0.1"), atlas_doctor.ver_tuple("2.3.0")
        )
        self.assertLess(
            atlas_doctor.ver_tuple("2.3.0"), atlas_doctor.ver_tuple("2.10.0")
        )

    def test_detects_fork_source_and_version_rollback(self):
        write_json(self.state, {"atlas@tech-tools": "2.3.0"})  # high-water mark
        checks = self.by_check(atlas_doctor.run_checks("atlas")[0])
        self.assertFalse(checks["marketplace-source"]["ok"])
        self.assertFalse(checks["version-sync"]["ok"])
        self.assertFalse(checks["rollback"]["ok"])
        self.assertIn("BELOW", checks["rollback"]["detail"])

    def test_legacy_pre_rename_repo_url_accepted_as_marketplace_source(self):
        # w159/atlas was renamed to w159/tech-tools; GitHub redirects the old
        # URL, so an unmigrated install must not get a false-alarm FAIL.
        write_json(
            os.path.join(self.plugins, "known_marketplaces.json"),
            {
                "tech-tools": {
                    "source": {
                        "source": "git",
                        "url": "https://github.com/w159/atlas.git",
                    },
                    "installLocation": self.clone,
                    "autoUpdate": True,
                }
            },
        )
        checks = self.by_check(atlas_doctor.run_checks("atlas")[0])
        self.assertTrue(checks["marketplace-source"]["ok"])

    def test_orphan_marker_fails_install_path(self):
        open(os.path.join(self.install_101, ".orphaned_at"), "w").close()
        checks = self.by_check(atlas_doctor.run_checks("atlas")[0])
        self.assertFalse(checks["install-path"]["ok"])

    def test_fix_repoints_source_and_leaves_claude_cache_alone(self):
        # R136: the Claude plugin cache and installed_plugins.json are the
        # installer's; a version mismatch is reported (reinstall), never copied.
        inst_path = os.path.join(self.plugins, "installed_plugins.json")
        with open(inst_path) as f:
            before = f.read()
        cache_before = sorted(os.listdir(os.path.join(self.plugins, "cache", "tech-tools", "atlas")))
        _, ctx = atlas_doctor.run_checks("atlas")
        actions = atlas_doctor.apply_fixes(ctx, "atlas")
        self.assertTrue(any("repointed" in a for a in actions))
        self.assertFalse(any("re-registered" in a or "staged" in a for a in actions))
        self.assertTrue(any("reinstall" in a for a in actions))

        with open(os.path.join(self.plugins, "known_marketplaces.json")) as f:
            markets = json.load(f)
        self.assertIn("w159/tech-tools", markets["tech-tools"]["source"]["url"])

        with open(inst_path) as f:
            self.assertEqual(f.read(), before)
        cache_after = sorted(os.listdir(os.path.join(self.plugins, "cache", "tech-tools", "atlas")))
        self.assertEqual(cache_after, cache_before)

    def _ctx(self):
        return {
            "expected_repo": "w159/tech-tools",
            "mkt_name": "tech-tools",
            "key": "atlas@tech-tools",
            "reg": {"version": "1.0.1"},
            "clone": self.clone,
        }

    def test_fix_repairs_drifted_omp_registry(self):
        omp = os.environ["ATLAS_OMP_PLUGINS_DIR"]
        old = os.path.join(omp, "cache", "plugins", "tech-tools___atlas___11.0.0")
        write_json(
            os.path.join(omp, "installed_plugins.json"),
            {
                "plugins": {
                    "atlas@tech-tools": [{"version": "11.0.0", "installPath": old}]
                }
            },
        )
        atlas_doctor.apply_fixes(self._ctx(), "atlas")
        with open(os.path.join(omp, "installed_plugins.json")) as f:
            e = json.load(f)["plugins"]["atlas@tech-tools"][0]
        self.assertEqual(e["version"], "2.3.0")
        self.assertTrue(
            os.path.isfile(
                os.path.join(e["installPath"], ".claude-plugin", "plugin.json")
            )
        )

    def _omp_orphan_setup(self):
        omp = os.environ["ATLAS_OMP_PLUGINS_DIR"]
        cache = os.path.join(omp, "cache", "plugins")
        live = os.path.join(cache, "tech-tools___atlas___2.3.0")
        write_json(
            os.path.join(omp, "installed_plugins.json"),
            {"plugins": {"atlas@tech-tools": [{"version": "2.3.0", "installPath": live}]}},
        )
        names = [
            "tech-tools___atlas___2.3.0",
            "tech-tools___atlas___17.34.0",
            "tech-tools___atlas___8.0.1",
            "tech-tools___atlas-extra___1.0.0",
            "other-mkt___atlas___1.0.0",
        ]
        for n in names:
            os.makedirs(os.path.join(cache, n))
        return omp, cache

    def test_omp_orphan_check_reports_and_fix_quarantines(self):
        omp, cache = self._omp_orphan_setup()
        c = self.by_check(atlas_doctor.run_checks("atlas")[0])["omp-orphan-cache"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["severity"], "warn")
        self.assertIn("17.34.0", c["detail"])
        self.assertNotIn("atlas-extra", c["detail"])
        actions = atlas_doctor.apply_fixes(self._ctx(), "atlas", trash_stamp=123)
        self.assertTrue(any("orphaned omp cache" in a for a in actions))
        self.assertEqual(
            sorted(os.listdir(cache)),
            ["other-mkt___atlas___1.0.0", "tech-tools___atlas-extra___1.0.0", "tech-tools___atlas___2.3.0"],
        )
        trash = os.path.join(omp, f"{atlas_doctor.TRASH_PREFIX}123")
        self.assertEqual(
            sorted(os.listdir(trash)),
            ["tech-tools___atlas___17.34.0", "tech-tools___atlas___8.0.1"],
        )

    def test_fix_without_omp_registry_adds_no_omp_action(self):
        actions = atlas_doctor.apply_fixes(self._ctx(), "atlas")
        self.assertFalse(any("omp" in a for a in actions))

    def test_fix_quarantines_non_registered_cache_versions(self):
        cache = os.path.join(self.plugins, "cache", "tech-tools", "atlas")
        write_json(os.path.join(cache, "0.9.0", ".claude-plugin", "plugin.json"), {})
        ctx = self._ctx()
        ctx["reg"]["installPath"] = os.path.join(cache, "1.0.1")
        atlas_doctor.apply_fixes(ctx, "atlas")
        # the registry is left alone (still 1.0.1); only 0.9.0 is stale
        self.assertEqual(os.listdir(cache), ["1.0.1"])

    def test_missing_registration_reports_and_does_not_crash(self):
        write_json(
            os.path.join(self.plugins, "installed_plugins.json"),
            {"version": 2, "plugins": {}},
        )
        checks = self.by_check(atlas_doctor.run_checks("atlas")[0])
        self.assertFalse(checks["registered"]["ok"])

    def test_hook_mode_always_exits_zero(self):
        self.assertEqual(atlas_doctor.main(["--hook"]), 0)

    def test_hook_reuses_a_healthy_verdict_but_never_an_unhealthy_one(self):
        healthy = ([{"check": "x", "ok": True, "detail": ""}], {})
        sick = ([{"check": "x", "ok": False, "detail": "boom"}], {})
        with mock.patch.dict(os.environ, {"ATLAS_DOCTOR_HOOK_TTL_MIN": "30"}):
            with mock.patch.object(
                atlas_doctor, "run_checks", return_value=healthy
            ) as rc:
                atlas_doctor.main(["--hook"])
                atlas_doctor.main(["--hook"])  # inside the TTL: skipped
                self.assertEqual(rc.call_count, 1)
                atlas_doctor.main(["--hook", "--fix"])  # --fix is never skipped
                self.assertEqual(rc.call_count, 2)
            with mock.patch.dict(os.environ, {"ATLAS_DOCTOR_HOOK_TTL_MIN": "0"}):
                with mock.patch.object(
                    atlas_doctor, "run_checks", return_value=healthy
                ) as rc:
                    atlas_doctor.main(["--hook"])  # TTL 0 disables the stamp
                    self.assertEqual(rc.call_count, 1)
            with mock.patch.object(atlas_doctor, "run_checks", return_value=sick) as rc:
                os.remove(atlas_doctor._hook_stamp_path())
                outs = []
                for _ in range(2):  # unhealthy: re-checked every session, warned once
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        atlas_doctor.main(["--hook"])
                    outs.append(out.getvalue())
                self.assertIn("ATLAS-DOCTOR WARNING", outs[0])
                self.assertEqual(outs[1], "")
                self.assertEqual(rc.call_count, 2)

    def _hook_run(self, results):
        out = io.StringIO()
        with mock.patch.object(
            atlas_doctor, "run_checks", return_value=(results, {})
        ), contextlib.redirect_stdout(out):
            atlas_doctor.main(["--hook"])
        return out.getvalue()

    def test_hook_warning_prints_a_runnable_quoted_command(self):
        sick = [{"check": "x", "ok": False, "detail": "boom"}]
        if os.path.exists(atlas_doctor._hook_stamp_path()):
            os.remove(atlas_doctor._hook_stamp_path())
        out = self._hook_run(sick)
        self.assertNotIn("<plugin>", out)
        script = os.path.abspath(atlas_doctor.__file__)
        self.assertIn("Run: " + shlex.join(["python3", script, "--fix"]), out)

    def test_hook_warns_once_per_distinct_failure_per_day(self):
        a = [{"check": "x", "ok": False, "detail": "boom"}]
        b = [{"check": "y", "ok": False, "detail": "bang"}]
        if os.path.exists(atlas_doctor._hook_stamp_path()):
            os.remove(atlas_doctor._hook_stamp_path())
        self.assertIn("boom", self._hook_run(a))
        self.assertEqual(self._hook_run(a), "")  # same failure, same day
        self.assertIn("bang", self._hook_run(b))  # a different failure warns
        self.assertIn("boom", self._hook_run(a))  # and a changed one comes back
        later = time.time() + 25 * 3600
        with mock.patch.object(atlas_doctor.time, "time", return_value=later):
            self.assertIn("boom", self._hook_run(a))  # a day later

    def test_context_tooling_missing_marker_fails(self):
        root = tempfile.mkdtemp()
        with open(os.path.join(root, "AGENTS.md"), "w") as f:
            f.write("# AGENTS.md\n\nNo tooling block here.\n")
        ok, detail = atlas_doctor.check_context_tooling(root_path=root)
        self.assertFalse(ok)
        self.assertIn("scaffold_docs.py", detail)

    def test_context_tooling_missing_file_fails(self):
        root = tempfile.mkdtemp()
        ok, detail = atlas_doctor.check_context_tooling(root_path=root)
        self.assertFalse(ok)
        self.assertIn("does not exist", detail)

    def test_context_tooling_marker_present_passes(self):
        root = tempfile.mkdtemp()
        with open(os.path.join(root, "AGENTS.md"), "w") as f:
            f.write(f"# AGENTS.md\n\n{atlas_doctor.ATLAS_TOOLING_MARKER}\nroutes\n")
        ok, detail = atlas_doctor.check_context_tooling(root_path=root)
        self.assertTrue(ok)

    def _omp_cfg(self, body):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "config.yml")
        with open(p, "w") as f:
            f.write(body)
        return p

    def test_omp_model_roles_missing_is_flagged_with_fix(self):
        p = self._omp_cfg("modelRoles:\n  smol: a/b:off\n  plan: a/c\nother: 1\n")
        ok, detail = atlas_doctor.check_omp_model_roles(config_path=p)
        self.assertFalse(ok)
        self.assertIn("atlas-mechanic", detail)

    def test_omp_model_roles_ignores_keys_outside_block(self):
        p = self._omp_cfg(
            "modelRoles:\n  smol: a/b\natlas-mechanic: x\natlas-worker: y\n"
        )
        ok, _ = atlas_doctor.check_omp_model_roles(config_path=p)
        self.assertFalse(ok)

    def test_omp_model_roles_detail_names_the_real_smol_value(self):
        p = self._omp_cfg("modelRoles:\n  smol: anthropic/claude-haiku-4-5:off\n")
        ok, detail = atlas_doctor.check_omp_model_roles(config_path=p)
        self.assertFalse(ok)
        self.assertIn("@smol (anthropic/claude-haiku-4-5:off)", detail)
        q = self._omp_cfg("modelRoles:\n  plan: a/b\n")
        self.assertIn(
            "@smol (unset)", atlas_doctor.check_omp_model_roles(config_path=q)[1]
        )

    def test_omp_model_roles_set_passes_and_absent_config_skips(self):
        p = self._omp_cfg(
            "modelRoles:\n  atlas-mechanic: anthropic/claude-haiku-4-5:off\n"
            "  atlas-worker: anthropic/claude-haiku-4-5:off\n"
        )
        self.assertTrue(atlas_doctor.check_omp_model_roles(config_path=p)[0])
        self.assertTrue(atlas_doctor.check_omp_model_roles(config_path=p + ".none")[0])

    def test_context_tooling_is_warn_severity_not_hook_blocking(self):
        # An unscaffolded repo (the common case for any project a user
        # opens that predates atlas-tooling) must not turn every
        # SessionStart into an "ATLAS-DOCTOR WARNING: plugin is unhealthy"
        # message - that is a plugin-health signal, and this check is a
        # project-scaffolding signal. Isolated from this class's own
        # (deliberately unhealthy) fixture by stubbing run_checks entirely.
        healthy_plus_warn = [
            {"check": "registered", "ok": True, "detail": "ok", "severity": "fail"},
            {
                "check": "context-tooling",
                "ok": False,
                "detail": "no marker",
                "severity": "warn",
            },
        ]
        with mock.patch.object(
            atlas_doctor, "run_checks", return_value=(healthy_plus_warn, {})
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = atlas_doctor.main(["--hook"])
        self.assertEqual(rc, 0)
        self.assertNotIn("ATLAS-DOCTOR WARNING", buf.getvalue())

    def test_context_tooling_warn_shown_but_not_counted_in_check_mode(self):
        healthy_plus_warn = [
            {"check": "registered", "ok": True, "detail": "ok", "severity": "fail"},
            {
                "check": "context-tooling",
                "ok": False,
                "detail": "no marker",
                "severity": "warn",
            },
        ]
        with mock.patch.object(
            atlas_doctor, "run_checks", return_value=(healthy_plus_warn, {})
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = atlas_doctor.main([])
        out = buf.getvalue()
        self.assertIn("WARN  context-tooling", out)
        # a warn-severity check alone must not flip the exit code, and the headline names the warning (D7)
        self.assertRegex(out, r"\d+ warning\(s\) to review  ·")
        self.assertNotIn("Healthy", out)
        self.assertEqual(rc, 0)

    def test_trash_dirs_capped(self):
        # M20: per-run trash dirs must not grow unbounded across runs.
        # Seed 8 trash dirs with distinct numeric stamps; cap must keep the
        # 5 newest and remove the rest.
        for i in range(100, 108):
            os.makedirs(
                os.path.join(self.plugins, f".trash-atlas-setup-{i}"),
                exist_ok=True,
            )
        removed = atlas_doctor.cap_trash_dirs(self.plugins, keep=5)
        self.assertEqual(removed, 3)
        remaining = sorted(
            d for d in os.listdir(self.plugins) if d.startswith(".trash-atlas-setup-")
        )
        self.assertEqual(len(remaining), 5)
        # the 5 highest stamps survive, the 3 oldest are gone
        self.assertEqual(remaining[-1], ".trash-atlas-setup-107")
        self.assertNotIn(".trash-atlas-setup-100", remaining)

        # apply_fixes must also cap: pre-seed 6 old trash dirs, run a fix that
        # quarantines a stale asset (creating one more), then assert the total
        # never exceeds the keep cap.
        ip = self.install_101
        ghost = os.path.join(ip, "skills", "atlas-uxt-swarm")
        os.makedirs(ghost, exist_ok=True)
        for i in range(200, 206):
            os.makedirs(
                os.path.join(self.plugins, f".trash-atlas-setup-{i}"),
                exist_ok=True,
            )
        results, ctx = atlas_doctor.run_checks("atlas")
        atlas_doctor.apply_fixes(ctx, "atlas", trash_stamp=999)
        remaining = [
            d for d in os.listdir(self.plugins) if d.startswith(".trash-atlas-setup-")
        ]
        self.assertLessEqual(len(remaining), atlas_doctor.TRASH_KEEP)

    def test_telemetry_purge_cap(self):
        # M21: telemetry tables must trim to a row cap, oldest first.
        db = os.path.join(self.tmp, "atlas.db")
        os.environ["ATLAS_DB"] = db
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        for i in range(20):
            conn.execute(
                "INSERT INTO signals (session_id, message_uuid, ts, signal_type) "
                "VALUES (?, ?, ?, ?)",
                ("s1", f"m{i}", float(i), "noise"),
            )
        conn.commit()
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 20)
        conn.close()

        summary = atlas_doctor.purge_telemetry(db, row_cap=5)
        self.assertIn("signals", summary)
        self.assertEqual(summary["signals"]["before"], 20)
        self.assertEqual(summary["signals"]["after"], 5)
        self.assertEqual(summary["signals"]["dropped"], 15)

        conn = atlas_db.connect(db)
        kept = conn.execute("SELECT id FROM signals ORDER BY id").fetchall()
        conn.close()
        # oldest-first purge: the 5 newest ids survive (SQLite ids start at 1)
        self.assertEqual([r[0] for r in kept], list(range(16, 21)))

    def test_maintenance_log_recorded(self):
        # M22: a purge/fix run must append a maintenance log entry to
        # doctor-state.json with timestamp, action, and before/after sizes.
        db = os.path.join(self.tmp, "atlas.db")
        os.environ["ATLAS_DB"] = db
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        for i in range(20):
            conn.execute(
                "INSERT INTO signals (session_id, message_uuid, ts, signal_type) "
                "VALUES (?, ?, ?, ?)",
                ("s1", f"m{i}", float(i), "noise"),
            )
        conn.commit()
        conn.close()

        self.assertEqual(atlas_doctor.main(["--purge", "--purge-cap", "5"]), 0)
        with open(self.state) as f:
            state = json.load(f)
        log = state.get("maintenance_log")
        self.assertTrue(log, "maintenance_log missing from doctor-state.json")
        entry = log[-1]
        self.assertIn("timestamp", entry)
        self.assertEqual(entry["action"], "purge")
        sizes = entry["tables"].get("signals", {})
        self.assertEqual(sizes.get("before"), 20)
        self.assertEqual(sizes.get("after"), 5)

    # --- gap-fillers: exercise the remaining uncovered source paths ---

    def test_norm_repo_empty_returns_empty(self):
        # line 71: empty/None url short-circuits to ""
        self.assertEqual(atlas_doctor.norm_repo(""), "")
        self.assertEqual(atlas_doctor.norm_repo(None), "")

    def test_self_manifest_unreadable_reports_and_returns(self):
        # lines 231-233: self_manifest() raises -> early return, empty ctx
        with mock.patch.object(atlas_doctor, "_load_json", side_effect=OSError("boom")):
            results, ctx = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertFalse(by["self-manifest"]["ok"])
        self.assertIn("cannot read own plugin.json", by["self-manifest"]["detail"])
        self.assertEqual(ctx, {})

    def test_config_unreadable_reports_and_returns(self):
        # lines 242-244: installed_plugins.json is not valid JSON
        with open(os.path.join(self.plugins, "installed_plugins.json"), "w") as f:
            f.write("not json{")
        results, ctx = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertFalse(by["config-readable"]["ok"])
        self.assertIn("cannot read plugin config", by["config-readable"]["detail"])

    def test_directory_sourced_marketplace_passes_source_check(self):
        # line 262: directory-sourced marketplace has no repo URL
        write_json(
            os.path.join(self.plugins, "known_marketplaces.json"),
            {
                "tech-tools": {
                    "source": {"source": "directory", "path": "/local/market"},
                    "installLocation": self.clone,
                }
            },
        )
        results, _ = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertTrue(by["marketplace-source"]["ok"])
        self.assertIn("directory:", by["marketplace-source"]["detail"])

    def test_clone_remote_with_git_dir_checked(self):
        # lines 275-277: clone has a .git dir -> _git remote get-url is consulted
        os.makedirs(os.path.join(self.clone, ".git"), exist_ok=True)

        def fake_git(args, cwd):
            if args[:2] == ["remote", "get-url"]:
                return subprocess.CompletedProcess(
                    ["git"] + args, 0, "https://github.com/w159/tech-tools.git", ""
                )
            return subprocess.CompletedProcess(["git"] + args, 0, "", "")

        with mock.patch.object(atlas_doctor, "_git", side_effect=fake_git):
            results, _ = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertTrue(by["clone-remote"]["ok"])

    def test_marketplace_clone_without_manifest_fails_version_sync(self):
        # line 295: clone set but plugin.json absent -> mkt_ver None
        mf = os.path.join(
            self.clone, "plugins", "atlas", ".claude-plugin", "plugin.json"
        )
        os.remove(mf)
        results, _ = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertFalse(by["version-sync"]["ok"])
        self.assertIn("no readable plugin.json", by["version-sync"]["detail"])

    def test_install_path_missing_manifest_fails(self):
        # line 316: installPath points at a dir with no plugin.json
        empty_install = os.path.join(self.tmp, "emptyinstall")
        os.makedirs(empty_install, exist_ok=True)
        write_json(
            os.path.join(self.plugins, "installed_plugins.json"),
            {
                "version": 2,
                "plugins": {
                    "atlas@tech-tools": [
                        {
                            "scope": "user",
                            "installPath": empty_install,
                            "version": "1.0.1",
                        }
                    ]
                },
            },
        )
        results, _ = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertFalse(by["install-path"]["ok"])
        self.assertIn("missing manifest", by["install-path"]["detail"])

    def test_hooks_wired_detects_missing_hook_files(self):
        # lines 330-335: hooks.json exists and references a missing hook file
        ip = self.install_101
        os.makedirs(os.path.join(ip, "hooks"), exist_ok=True)
        open(os.path.join(ip, "hooks", "dispatch_tripwire.py"), "w").close()
        write_json(
            os.path.join(ip, "hooks", "hooks.json"),
            {
                "hooks": {
                    "PostToolUse": [
                        {"command": "${CLAUDE_PLUGIN_ROOT}/hooks/dispatch_tripwire.py"},
                        {"command": "${CLAUDE_PLUGIN_ROOT}/hooks/missing.py"},
                    ]
                }
            },
        )
        results, _ = atlas_doctor.run_checks("atlas")
        by = self.by_check(results)
        self.assertFalse(by["hooks-wired"]["ok"])
        self.assertIn("hooks/missing.py", by["hooks-wired"]["detail"])

    def test_cap_trash_dirs_nonexistent_returns_zero(self):
        # line 384: plugins_dir does not exist
        self.assertEqual(atlas_doctor.cap_trash_dirs("/no/such/dir/here"), 0)

    def test_cap_trash_dirs_non_numeric_stamp(self):
        # lines 390-391: non-numeric stamps hit the ValueError fallback path
        for name in (
            ".trash-atlas-setup-99",
            ".trash-atlas-setup-abc",
            ".trash-atlas-setup-zzz",
        ):
            os.makedirs(os.path.join(self.plugins, name), exist_ok=True)
        removed = atlas_doctor.cap_trash_dirs(self.plugins, keep=1)
        # numeric (0,99,"") sorts before non-numeric (1,0,*); keep=1 drops two
        self.assertEqual(removed, 2)
        remaining = [
            d for d in os.listdir(self.plugins) if d.startswith(".trash-atlas-setup-")
        ]
        self.assertEqual(remaining, [".trash-atlas-setup-zzz"])

    def test_purge_telemetry_missing_db_returns_empty(self):
        # line 416: db path does not exist -> empty summary
        self.assertEqual(atlas_doctor.purge_telemetry("/no/such/db.sqlite"), {})

    def test_purge_telemetry_handles_absent_tables_and_missing_columns(self):
        # lines 425-426 (table absent) and 434-435 (column absent / schema mismatch)
        import sqlite3

        db = os.path.join(self.tmp, "partial.db")
        conn = sqlite3.connect(db)
        # runs has the expected `id` column -> trims successfully
        conn.execute("CREATE TABLE runs (id INTEGER PRIMARY KEY)")
        for _ in range(10):
            conn.execute("INSERT INTO runs DEFAULT VALUES")
        # signals exists but has no `id` column -> DELETE raises OperationalError
        conn.execute("CREATE TABLE signals (data TEXT)")
        conn.execute("INSERT INTO signals VALUES ('x')")
        conn.commit()
        conn.close()

        summary = atlas_doctor.purge_telemetry(db, row_cap=5)
        self.assertEqual(summary["runs"]["before"], 10)
        self.assertEqual(summary["runs"]["after"], 5)
        # events absent -> skipped via the table-absent branch
        self.assertNotIn("events", summary)
        # signals present but lacks id -> skipped via the column-absent branch
        self.assertNotIn("signals", summary)

    def test_apply_fixes_context_incomplete(self):
        # line 468: no expected_repo/key in ctx -> bail out
        actions = atlas_doctor.apply_fixes({}, "atlas")
        self.assertEqual(actions, ["cannot fix: context incomplete"])

    def test_apply_fixes_resets_clone_when_git_dir_present(self):
        # lines 487-494: clone has .git -> git remote/fetch/symbolic-ref/reset run
        os.makedirs(os.path.join(self.clone, ".git"), exist_ok=True)

        def fake_git(args, cwd):
            if args[:2] == ["remote", "get-url"]:
                return subprocess.CompletedProcess(
                    ["git"] + args, 0, "https://github.com/w159/tech-tools.git", ""
                )
            if args[:1] == ["symbolic-ref"]:
                return subprocess.CompletedProcess(
                    ["git"] + args, 0, "refs/remotes/origin/main", ""
                )
            if args[:1] == ["rev-parse"]:
                return subprocess.CompletedProcess(["git"] + args, 0, "abc123", "")
            return subprocess.CompletedProcess(["git"] + args, 0, "", "")

        with mock.patch.object(atlas_doctor, "_git", side_effect=fake_git):
            results, ctx = atlas_doctor.run_checks("atlas")
            actions = atlas_doctor.apply_fixes(ctx, "atlas")
        self.assertTrue(self.by_check(results)["clone-remote"]["ok"])
        self.assertTrue(any("reset marketplace clone" in a for a in actions))

    def _real_clone_with_origin(self):
        """Real git clone of a local bare origin; returns the clone path."""
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        origin, clone = os.path.join(base, "origin.git"), os.path.join(base, "clone")
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}

        def run(*args, cwd=base):
            subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True)

        run("init", "--bare", "-b", "main", origin)
        run("clone", origin, clone)
        with open(os.path.join(clone, "f.txt"), "w") as f:
            f.write("one\n")
        run("add", "f.txt", cwd=clone)
        run("commit", "-m", "one", cwd=clone)
        run("push", "origin", "HEAD:main", cwd=clone)
        run("fetch", "origin", cwd=clone)
        run("remote", "set-head", "origin", "main", cwd=clone)
        self._git_env, self._run_git = env, run
        return clone

    def _fix_clone(self, clone):
        real_git = atlas_doctor._git

        def fake_git(args, cwd):
            # no network: set-url would point at github, fetch would hit it
            if args[:2] == ["remote", "set-url"] or args[:1] == ["fetch"]:
                return subprocess.CompletedProcess(["git"] + args, 0, "", "")
            return real_git(args, cwd)

        ctx = {**self._ctx(), "clone": clone}
        with mock.patch.object(atlas_doctor, "_git", side_effect=fake_git):
            return atlas_doctor.apply_fixes(ctx, "atlas")

    def _head(self, clone):
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=clone, capture_output=True, text=True
        ).stdout.strip()

    def test_apply_fixes_does_not_reset_clone_with_unpushed_commits(self):
        clone = self._real_clone_with_origin()
        with open(os.path.join(clone, "f.txt"), "a") as f:
            f.write("local\n")
        self._run_git("commit", "-am", "local work", cwd=clone)
        head = self._head(clone)
        actions = self._fix_clone(clone)
        self.assertEqual(self._head(clone), head)
        self.assertTrue(any("skipped reset" in a for a in actions), actions)
        self.assertFalse(any(a.startswith("reset marketplace clone") for a in actions))

    def test_apply_fixes_does_not_reset_dirty_clone(self):
        clone = self._real_clone_with_origin()
        path = os.path.join(clone, "f.txt")
        with open(path, "a") as f:
            f.write("uncommitted\n")
        actions = self._fix_clone(clone)
        with open(path) as f:
            self.assertIn("uncommitted", f.read())
        self.assertTrue(any("skipped reset" in a for a in actions), actions)

    def test_apply_fixes_resets_clean_clone_to_origin(self):
        clone = self._real_clone_with_origin()
        actions = self._fix_clone(clone)
        self.assertTrue(any(a.startswith("reset marketplace clone") for a in actions), actions)

    def test_apply_fixes_quarantine_failure_recorded(self):
        # lines 529-530: shutil.move fails on a vanished stale path
        ip = self.install_101
        ghost = os.path.join(ip, "skills", "atlas-uxt-swarm")
        os.makedirs(ghost, exist_ok=True)
        _, ctx = atlas_doctor.run_checks("atlas")
        # delete the detected asset so the move during fix fails
        shutil.rmtree(ghost)
        actions = atlas_doctor.apply_fixes(ctx, "atlas")
        self.assertTrue(any("could not quarantine" in a for a in actions))

    def test_apply_fixes_clears_orphan_markers(self):
        # lines 550-551: .orphaned_at markers are removed during a fix run
        ip = self.install_101
        orphan = os.path.join(ip, ".orphaned_at")
        open(orphan, "w").close()
        _, ctx = atlas_doctor.run_checks("atlas")
        actions = atlas_doctor.apply_fixes(ctx, "atlas")
        # the orphaned 1.0.1 dir is no longer the registered version, so it is
        # quarantined whole (marker included) rather than cleared in place
        self.assertTrue(any("quarantined" in a or "cleared" in a for a in actions))
        self.assertFalse(os.path.exists(orphan))

    def test_main_fix_runs_fix_and_rechecks(self):
        # lines 593-596: --fix branch applies fixes then re-checks
        buf = io.StringIO()
        # tmp root: --fix may append to AGENTS.md, never the real one
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(atlas_doctor, "_repo_root", return_value=tmp),
            contextlib.redirect_stdout(buf),
        ):
            rc = atlas_doctor.main(["--fix"])
        self.assertIn("FIX:", buf.getvalue())
        self.assertIn(rc, (0, 1))

    def test_main_default_prints_results_and_returns_nonzero(self):
        # lines 607-612: non-hook mode prints per-check lines and the summary
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = atlas_doctor.main([])
        out = buf.getvalue()
        self.assertIn("checks pass:", out)
        self.assertIn("FAIL", out)
        self.assertIn("problem(s) need attention", out)
        self.assertEqual(rc, 1)

    def test_dunder_main_runs_and_exits(self):
        # lines 616-617: __main__ guard calls sys.exit(main())
        src = atlas_doctor.__file__
        with open(src) as f:
            code = f.read()
        env = {
            "ATLAS_PLUGINS_DIR": self.plugins,
            "ATLAS_DOCTOR_STATE": self.state,
            "CLAUDE_PLUGIN_ROOT": self.self_root,
        }
        with mock.patch.dict(os.environ, env, clear=False):
            buf = io.StringIO()
            with (
                contextlib.redirect_stdout(buf),
                mock.patch.object(sys, "argv", ["atlas_doctor.py"]),
            ):
                with self.assertRaises(SystemExit) as cm:
                    exec(
                        compile(code, src, "exec"),
                        {"__name__": "__main__", "__file__": src},
                    )
            self.assertIn(cm.exception.code, (0, 1))

    def test_dunder_main_catches_internal_error(self):
        # lines 618-620: an Exception from main() is caught and reported as exit 2
        src = atlas_doctor.__file__
        with open(src) as f:
            code = f.read()
        # ATLAS_DB points at a directory -> sqlite3.connect raises OperationalError
        # inside purge_telemetry (outside its try), which propagates out of main().
        bad_db = os.path.join(self.tmp, "notadb")
        os.makedirs(bad_db)
        env = {
            "ATLAS_PLUGINS_DIR": self.plugins,
            "ATLAS_DOCTOR_STATE": self.state,
            "CLAUDE_PLUGIN_ROOT": self.self_root,
            "ATLAS_DB": bad_db,
        }
        with mock.patch.dict(os.environ, env, clear=False):
            buf = io.StringIO()
            with (
                contextlib.redirect_stdout(buf),
                mock.patch.object(sys, "argv", ["atlas_doctor.py", "--purge"]),
            ):
                with self.assertRaises(SystemExit) as cm:
                    exec(
                        compile(code, src, "exec"),
                        {"__name__": "__main__", "__file__": src},
                    )
            self.assertEqual(cm.exception.code, 2)
            self.assertIn("internal error", buf.getvalue())

    # --- behavioural checks / hook safety / isolation -------------------------

    def test_plain_check_never_writes_state_but_hook_does(self):
        with contextlib.redirect_stdout(io.StringIO()):
            atlas_doctor.main([])
        self.assertFalse(os.path.exists(self.state))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(atlas_doctor.main(["--hook"]), 0)
        self.assertEqual(json.load(open(self.state)), {"atlas@tech-tools": "1.0.1"})

    def test_hook_with_corrupt_state_exits_zero_and_leaves_a_fault(self):
        import atlas_faults

        with open(self.state, "w") as f:
            f.write("{not json")
        t0 = time.time() - 1
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(atlas_doctor.main(["--hook"]), 0)
        self.assertTrue(
            [f for f in atlas_faults.load(t0) if f["hook"] == "atlas_doctor"]
        )

    def test_hook_swallows_internal_error_but_cli_does_not(self):
        import atlas_faults

        t0 = time.time() - 1
        with mock.patch.object(atlas_doctor, "run_checks", side_effect=OSError("disk")):
            self.assertEqual(atlas_doctor.main(["--hook"]), 0)
            with self.assertRaises(OSError):
                atlas_doctor.main([])
        self.assertTrue([f for f in atlas_faults.load(t0) if "disk" in f["error"]])

    def test_atlas_home_alone_isolates_state_and_db(self):
        home = os.path.join(self.tmp, "fakehome")
        ah = os.path.join(self.tmp, "ah")
        os.makedirs(home)
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("ATLAS_DB", "ATLAS_DOCTOR_STATE", "ATLAS_HOME", "HOME")
        }
        env.update(
            HOME=home,
            ATLAS_HOME=ah,
            ATLAS_PLUGINS_DIR=self.plugins,
            CLAUDE_PLUGIN_ROOT=self.self_root,
        )
        script = os.path.join(os.path.dirname(atlas_doctor.__file__), "atlas_doctor.py")
        r = subprocess.run(
            [sys.executable, script, "--hook"], env=env, capture_output=True, text=True
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(ah, "doctor-state.json")))
        self.assertFalse(os.path.exists(os.path.join(home, ".atlas")))

    def _checks(self):
        return self.by_check(atlas_doctor.run_checks("atlas")[0])

    def _omp_registry(self, version, with_files=True):
        omp = os.path.join(self.tmp, ".omp", "plugins")
        ip = os.path.join(omp, "cache", "atlas")
        write_json(
            os.path.join(omp, "installed_plugins.json"),
            {
                "plugins": {
                    "atlas@tech-tools": [{"installPath": ip, "version": version}]
                }
            },
        )
        if with_files:
            for rel in ("omp/index.ts", "omp/hook-bridge.ts", "hooks/hooks.json"):
                p = os.path.join(ip, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "w").close()

    def test_pi_install_version_is_compared(self):
        agent = os.path.join(self.tmp, "pi-agent")
        with mock.patch.dict(os.environ, {"PI_CODING_AGENT_DIR": agent}):
            self.assertTrue(self._checks()["pi-install"]["ok"])  # no Pi: n/a
            manifest = os.path.join(
                agent, "git", "github.com", "w159", "tech-tools", "plugins", "atlas", ".claude-plugin", "plugin.json"
            )
            write_json(manifest, {"name": "atlas", "version": "1.0.0"})
            c = self._checks()["pi-install"]
            self.assertFalse(c["ok"])
            self.assertEqual(c["severity"], "warn")
            self.assertIn("Pi runs 1.0.0 but this plugin is 2.3.0", c["detail"])
            self.assertIn("pi update git:github.com/w159/tech-tools", c["detail"])
            write_json(manifest, {"name": "atlas", "version": "2.3.0"})
            self.assertTrue(self._checks()["pi-install"]["ok"])
            with open(manifest, "w") as fh:
                fh.write("{")
            self.assertIn("cannot read", self._checks()["pi-install"]["detail"])

    def test_omp_bridge_na_without_omp(self):
        self.assertTrue(self._checks()["omp-bridge"]["ok"])

    def test_omp_bridge_fails_on_version_skew_and_missing_files(self):
        self._omp_registry("2.3.0", with_files=False)
        c = self._checks()["omp-bridge"]
        self.assertIn("unreachable", c["detail"])
        self.assertEqual(c["severity"], "fail")
        shutil.rmtree(os.path.join(self.tmp, ".omp"))
        self._omp_registry("1.0.0")
        c = self._checks()["omp-bridge"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["severity"], "warn")
        self.assertIn("omp plugin upgrade atlas@tech-tools", c["detail"])
        failed = [r for r in atlas_doctor.run_checks("atlas")[0] if not r["ok"] and r.get("severity") != "warn"]
        self.assertNotIn("omp-bridge", [r["check"] for r in failed])
        shutil.rmtree(os.path.join(self.tmp, ".omp"))
        self._omp_registry("2.3.0")
        self.assertTrue(self._checks()["omp-bridge"]["ok"])

    def _fake_cmux(self, exit_code):
        """A cmux path answered in-process: a real script could overrun the probe's 3 s timeout on a loaded host."""
        p = os.path.join(self.tmp, f"cmux{exit_code}")
        real_run = subprocess.run

        def run(cmd, *args, **kwargs):
            if cmd[0] != p:
                return real_run(cmd, *args, **kwargs)
            return subprocess.CompletedProcess(cmd, exit_code if cmd[1:] == ["capabilities"] else 9, "", "")

        patcher = mock.patch.object(subprocess, "run", run)
        patcher.start()
        self.addCleanup(patcher.stop)
        return p

    def test_cmux_absent_is_na_never_a_failure(self):
        c = self._checks()
        self.assertTrue(c["cmux-socket"]["ok"])
        self.assertTrue(c["cmux-browser"]["ok"])
        self.assertIn("n/a", c["cmux-browser"]["detail"])

    def test_cmux_installed_but_inactive_is_info_not_warn(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CMUX_")}
        env["TERM_PROGRAM"] = "xterm"
        with (
            mock.patch.object(
                atlas_doctor, "_cmux_bin", return_value=self._fake_cmux(1)
            ),
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(atlas_doctor.sys, "platform", "darwin"),
        ):
            c = self._checks()
        self.assertTrue(c["cmux-socket"]["ok"])
        self.assertIn("info", c["cmux-socket"]["detail"])
        self.assertTrue(c["cmux-browser"]["ok"])
        self.assertIn("info", c["cmux-browser"]["detail"])

    def test_cmux_socket_and_unregistered_mcp_warn_with_install_steps(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        with (
            mock.patch.object(
                atlas_doctor, "_cmux_bin", return_value=self._fake_cmux(0)
            ),
            mock.patch.dict(os.environ, {"HOME": home, "CMUX_SOCKET_PATH": "/x"}),
            mock.patch.object(atlas_doctor.sys, "platform", "darwin"),
        ):
            c = self._checks()
        self.assertTrue(c["cmux-socket"]["ok"], c["cmux-socket"]["detail"])
        self.assertEqual(c["cmux-socket"]["severity"], "warn")
        b = c["cmux-browser"]
        self.assertFalse(b["ok"])
        self.assertEqual(b["severity"], "warn")
        self.assertIn("cmux-browser MCP not registered", b["detail"])
        self.assertIn("cmux-browser-mcp", b["detail"])
        self.assertIn("install.sh", b["detail"])

    def test_cmux_socket_down_and_mcp_registered_redacted(self):
        home = os.path.join(self.tmp, "home")
        write_json(
            os.path.join(home, ".omp", "agent", "mcp.json"),
            {"mcpServers": {"cmux-browser": {"env": {"TOKEN": "s3cret"}}}},
        )
        with (
            mock.patch.object(
                atlas_doctor, "_cmux_bin", return_value=self._fake_cmux(1)
            ),
            mock.patch.dict(os.environ, {"HOME": home, "CMUX_SOCKET_PATH": "/x"}),
            mock.patch.object(atlas_doctor.sys, "platform", "darwin"),
        ):
            c = self._checks()
        self.assertFalse(c["cmux-socket"]["ok"])
        self.assertTrue(c["cmux-browser"]["ok"])
        self.assertIn("mcp.json", c["cmux-browser"]["detail"])
        self.assertNotIn("s3cret", c["cmux-browser"]["detail"])
        write_json(
            os.path.join(home, ".claude.json"),
            {"projects": {"/x": {"mcpServers": {"cmux-browser": {}}}}},
        )
        os.remove(os.path.join(home, ".omp", "agent", "mcp.json"))
        with (
            mock.patch.object(
                atlas_doctor, "_cmux_bin", return_value=self._fake_cmux(0)
            ),
            mock.patch.dict(os.environ, {"HOME": home, "CMUX_SOCKET_PATH": "/x"}),
            mock.patch.object(atlas_doctor.sys, "platform", "darwin"),
        ):
            self.assertIn(".claude.json", self._checks()["cmux-browser"]["detail"])

    def test_hook_faults_gate_the_verdict(self):
        import atlas_faults

        # fresh fault log: other test modules in the same process write to the shared one
        env = mock.patch.dict(os.environ, {"ATLAS_HOME": os.path.join(self.tmp, "ah")})
        env.start()
        self.addCleanup(env.stop)
        self.assertTrue(self._checks()["hook-faults"]["ok"])
        for i in range(atlas_doctor.FAULT_FAIL_24H):
            atlas_faults.record("recall_gate", RuntimeError(f"x{i}"))
        c = self._checks()["hook-faults"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["severity"], "fail")
        self.assertIn("recall_gate", c["detail"])

    def test_hook_faults_ignore_quiet_skips_and_other_versions(self):
        # Live false FAIL: 57 "formatter skipped: missing" rows from pre-QUIET_REASONS
        # installs plus omp rows naming a stale tech-tools___atlas___11.1.6 cache.
        import atlas_faults

        ah = os.path.join(self.tmp, "ah")
        env = mock.patch.dict(os.environ, {"ATLAS_HOME": ah})
        env.start()
        self.addCleanup(env.stop)
        os.makedirs(ah, exist_ok=True)
        now = time.time()
        stale = "/x/.omp/plugins/cache/plugins/tech-tools___atlas___0.0.1/scripts/a.py"
        rows = [
            {
                "hook": "format_after_edit",
                "error": "formatter skipped: missing for /a.py",
            }
        ] * 6
        rows += [
            {"hook": "format_after_edit", "error": "formatter skipped: parse for /b.ts"}
        ] * 3
        rows += [
            {"hook": "channels", "error": f"channel-open failed: can't open '{stale}'"}
        ] * 6
        rows += [
            {"hook": "recall_gate", "error": "boom", "plugin_version": "0.0.1"}
        ] * 6
        with open(os.path.join(ah, "hook-faults.jsonl"), "w") as f:
            for r in rows:
                f.write(json.dumps({"ts": now, "type": "X", "cwd": "/", **r}) + "\n")
        c = self._checks()["hook-faults"]
        self.assertTrue(c["ok"], c["detail"])
        self.assertIn("ignored", c["detail"])
        # a real crash from this version, or an untagged one, still counts
        atlas_faults.record("recall_gate", RuntimeError("live"))
        self.assertFalse(self._checks()["hook-faults"]["ok"])

    def test_foreign_plugin_root_env_does_not_hijack_self_manifest(self):
        # Live false FAIL: CLAUDE_PLUGIN_ROOT leaked from context-mode's hook made the
        # doctor expect mksglu/context-mode and compare omp against 1.0.169.
        foreign = os.path.join(self.tmp, "context-mode")
        write_json(
            os.path.join(foreign, ".claude-plugin", "plugin.json"),
            {
                "name": "context-mode",
                "version": "1.0.169",
                "repository": "https://github.com/mksglu/context-mode",
            },
        )
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": foreign}):
            root, manifest = atlas_doctor.self_manifest()
            self.assertEqual(manifest["name"], "atlas")
            self.assertNotEqual(root, foreign)
            self._omp_registry(manifest["version"])
            c = self._checks()
        self.assertNotIn("context-mode", c["marketplace-source"]["detail"])
        self.assertTrue(c["omp-bridge"]["ok"], c["omp-bridge"]["detail"])

    def test_stale_plugin_root_env_falls_back_to_own_manifest(self):
        # Live: a long-lived process kept CLAUDE_PLUGIN_ROOT of a removed version dir ->
        # ENOENT recorded as a miner:recurring_friction hook fault.
        gone = os.path.join(self.tmp, "atlas-removed-version")
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": gone}):
            root, manifest = atlas_doctor.self_manifest()
        self.assertEqual(manifest["name"], "atlas")
        self.assertNotEqual(root, gone)

    def test_stale_marketplace_url_field_is_a_warn_when_repo_is_right(self):
        write_json(
            os.path.join(self.plugins, "known_marketplaces.json"),
            {
                "tech-tools": {
                    "source": {
                        "source": "github",
                        "repo": "w159/tech-tools",
                        "url": "https://github.com/mksglu/context-mode.git",
                    },
                    "installLocation": self.clone,
                }
            },
        )
        c = self._checks()["marketplace-source"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["severity"], "warn")
        self.assertIn("w159/tech-tools", c["detail"])
        self.assertIn("--fix", c["detail"])

    def test_env_kill_switch_makes_gates_inert_and_unhealthy(self):
        with mock.patch.dict(os.environ, {"ATLAS_GATES": "off"}):
            c = self._checks()["gates-armed"]
        self.assertFalse(c["ok"])
        self.assertEqual(c["severity"], "fail")

    def test_omp_bridge_mandates_off_is_not_a_disarm(self):
        # omp/hook-bridge.ts sets ATLAS_MANDATES=off (with ATLAS_HARNESS=omp) on every hook.
        with mock.patch.dict(
            os.environ, {"ATLAS_HARNESS": "omp", "ATLAS_MANDATES": "off"}
        ):
            c = self._checks()["gates-armed"]
        self.assertNotIn("disabled by env", c["detail"])
        # ATLAS_GATES=off is still a disarm under omp
        with mock.patch.dict(
            os.environ,
            {"ATLAS_HARNESS": "omp", "ATLAS_MANDATES": "off", "ATLAS_GATES": "off"},
        ):
            c = self._checks()["gates-armed"]
        self.assertFalse(c["ok"])
        self.assertIn("ATLAS_GATES=off", c["detail"])
        self.assertNotIn("ATLAS_MANDATES", c["detail"])

    def test_claude_user_mandates_off_is_still_a_disarm(self):
        with mock.patch.dict(
            os.environ, {"ATLAS_HARNESS": "claude", "ATLAS_MANDATES": "off"}
        ):
            c = self._checks()["gates-armed"]
        self.assertFalse(c["ok"])
        self.assertIn("ATLAS_MANDATES=off", c["detail"])

    def _grep_traffic(self, proj, denied=0):
        db = os.path.join(self.tmp, "beh.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        now = time.time()
        atlas_db.upsert_session_log(conn, "s1", cwd=proj, last_ingest_at=now)
        for i in range(atlas_doctor.INERT_MIN_NATIVE):
            atlas_db.insert_tool_call(
                conn,
                "s1",
                {"tool_use_id": f"g{i}", "ts": now, "tool_name": "Grep", "kind": "builtin", "target": "Grep"},
            )
        conn.execute("UPDATE tool_calls SET denied=?", (denied,))
        conn.commit()
        conn.close()
        return db

    def _which_lean_ctx(self, present):
        real = shutil.which
        return mock.patch(
            "shutil.which",
            side_effect=lambda n, *a, **k: ("/bin/lean-ctx" if present else None) if n == "lean-ctx" else real(n, *a, **k),
        )

    def test_native_calls_where_the_deny_cannot_fire_are_not_counted_as_inert(self):
        # critique 6: 0 of 62 native Grep/Glob calls denied was reported as INERT gates, but the
        # deny needs a docs/ dir, the lean-ctx binary and a configured lean-ctx MCP server.
        # A project without them only ever gets the nudge, so its calls say nothing about the gate.
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(proj, ".git"))
        db = self._grep_traffic(proj)
        env = {"ATLAS_DB": db, "ATLAS_GATES": "always"}
        for name, docs, mcp, binary in (
            ("no docs/", False, True, True),
            ("no lean-ctx server configured", True, False, True),
            ("no lean-ctx binary", True, True, False),
        ):
            shutil.rmtree(os.path.join(proj, "docs"), ignore_errors=True)
            if os.path.exists(os.path.join(proj, ".mcp.json")):
                os.remove(os.path.join(proj, ".mcp.json"))
            if docs:
                os.makedirs(os.path.join(proj, "docs"))
            if mcp:
                with open(os.path.join(proj, ".mcp.json"), "w") as f:
                    json.dump({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}, f)
            with mock.patch.dict(os.environ, env), self._which_lean_ctx(binary):
                c = self._checks()["enforcement-rates"]
            self.assertTrue(c["ok"], (name, c["detail"]))
            self.assertNotIn("INERT", c["detail"], name)
            self.assertIn("0 ran", c["detail"], name)

    def test_calls_the_hook_itself_allowed_are_not_counted_as_inert(self):
        # 2026-12-23: 64 calls made while lean-ctx was not configured read as INERT gates once it was.
        # The hook leaves a native_nudges marker when it allows such a call: that call had no deny to escape.
        import hashlib

        proj = os.path.join(self.tmp, "proj-nudged")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(os.path.join(proj, "docs"))
        with open(os.path.join(proj, ".mcp.json"), "w") as f:
            json.dump({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}, f)
        db = self._grep_traffic(proj)
        nudges = os.path.join(proj, ".atlas", ".run", "native_nudges")
        os.makedirs(nudges)
        for sid, ok in (("other-session", False), ("s1", True)):  # another session's marker excuses nothing
            open(os.path.join(nudges, hashlib.sha256(sid.encode()).hexdigest() + "-Grep"), "w").close()
            with mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_GATES": "always"}), self._which_lean_ctx(True):
                c = self._checks()["enforcement-rates"]
            self.assertEqual(c["ok"], ok, (sid, c["detail"]))

    def test_deny_capable_error_does_not_count_the_cwd(self):
        # a doctor-side error while probing the deny preconditions must not inflate the INERT verdict
        proj = os.path.join(self.tmp, "proj-err")
        os.makedirs(os.path.join(proj, "docs"))
        with mock.patch("os.path.isdir", side_effect=RuntimeError("boom")):
            self.assertFalse(atlas_doctor._deny_capable(proj))

    def test_inert_enforcement_is_reported_from_the_db(self):
        proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(proj, ".git"))
        os.makedirs(os.path.join(proj, "docs"))
        with open(os.path.join(proj, ".mcp.json"), "w") as f:
            json.dump({"mcpServers": {"lean-ctx": {"command": "lean-ctx"}}}, f)
        db = os.path.join(self.tmp, "beh.db")
        conn = atlas_db.connect(db)
        atlas_db.init(conn)
        now = time.time()
        atlas_db.upsert_session_log(conn, "s1", cwd=proj, last_ingest_at=now)
        for i in range(atlas_doctor.INERT_MIN_NATIVE):
            atlas_db.insert_tool_call(
                conn,
                "s1",
                {
                    "tool_use_id": f"g{i}",
                    "ts": now,
                    "tool_name": "Grep",
                    "kind": "builtin",
                    "target": "Grep",
                },
            )
        conn.commit()
        conn.close()
        with mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_GATES": "always"}), self._which_lean_ctx(True):
            c = self._checks()
        self.assertFalse(c["enforcement-rates"]["ok"])
        self.assertIn("INERT", c["enforcement-rates"]["detail"])
        self.assertTrue(c["db-recent-writes"]["ok"])
        conn = atlas_db.connect(db)  # same traffic, but every grep was denied
        conn.execute("UPDATE tool_calls SET denied=1")
        conn.commit()
        conn.close()
        with mock.patch.dict(os.environ, {"ATLAS_DB": db, "ATLAS_GATES": "always"}), self._which_lean_ctx(True):
            self.assertTrue(self._checks()["enforcement-rates"]["ok"])

    def test_unwritable_db_fails_the_doctor(self):
        db = os.path.join(self.tmp, "ro.db")
        atlas_db.connect(db).close()
        os.chmod(db, 0o400)
        with mock.patch.dict(os.environ, {"ATLAS_DB": db}):
            c = self._checks()["db-writable"]
        os.chmod(db, 0o600)
        if os.geteuid() != 0:
            self.assertFalse(c["ok"])


    def test_mod_surface_is_one_warn_line_naming_the_reason(self):
        with mock.patch.dict(
            os.environ, {"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_ENTRYPOINT": "cli"}
        ):
            ok, detail = atlas_doctor.check_mod_surface()
            row = self.by_check(atlas_doctor.run_checks("atlas")[0])["mod-surface"]
        self.assertFalse(ok)
        self.assertIn("cloud", detail)
        self.assertNotIn("\n", detail)
        self.assertEqual(row.get("severity"), "warn")
        self.assertFalse(row["ok"])


class CloneFreshTest(_SandboxTest):
    """clone-fresh: a marketplace clone behind GitHub makes `claude plugin update` say "already latest".
    git and the network are mocked; nothing here may reach the real network."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ)  # hermetic: the host may disable auto-update
        env.start()
        self.addCleanup(env.stop)
        for var in (
            "DISABLE_UPDATES",
            "DISABLE_AUTOUPDATER",
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
            "FORCE_AUTOUPDATE_PLUGINS",
        ):
            os.environ.pop(var, None)

    LOCAL = "a" * 40
    REMOTE = "b" * 40

    def mkt(self, **extra):
        os.makedirs(os.path.join(self.clone, ".git"), exist_ok=True)
        mkt = {
            "source": {"source": "github", "repo": "w159/tech-tools"},
            "installLocation": self.clone,
        }
        mkt.update(extra)
        return mkt

    def fake_git(self, args, cwd):
        out = {"rev-parse": self.LOCAL, "remote": "https://github.com/w159/tech-tools.git"}[args[0]]
        return mock.Mock(stdout=out + "\n", stderr="", returncode=0)

    def probe(self, mkt, remote, published=None, installed="16.11.3"):
        with (
            mock.patch.object(atlas_doctor, "_git", side_effect=self.fake_git),
            mock.patch.object(atlas_doctor, "_ls_remote_head", return_value=remote),
            mock.patch.object(
                atlas_doctor, "_published_plugin_version", return_value=published
            ),
        ):
            return atlas_doctor.check_clone_fresh(
                self.clone, "tech-tools", mkt, "atlas", installed
            )

    def test_stale_clone_warns_with_commands_and_versions(self):
        ok, detail, sev = self.probe(self.mkt(), self.REMOTE, published="16.11.4")
        self.assertFalse(ok)
        self.assertEqual(sev, "warn")
        self.assertIn("installed 16.11.3", detail)
        self.assertIn("published 16.11.4", detail)
        self.assertIn("claude plugin marketplace update tech-tools", detail)
        self.assertIn("claude plugin update atlas@tech-tools", detail)
        self.assertIn("restart", detail)

    def test_stale_clone_unknown_published_version_still_warns(self):
        ok, detail, _ = self.probe(self.mkt(), self.REMOTE, published=None)
        self.assertFalse(ok)
        self.assertIn("published version unknown", detail)

    def test_fresh_clone_passes(self):
        ok, detail, sev = self.probe(self.mkt(), self.LOCAL)
        self.assertTrue(ok)
        self.assertIn("matches origin", detail)

    def test_offline_is_skipped_not_failed(self):
        ok, detail, sev = self.probe(self.mkt(), None)
        self.assertTrue(ok)
        self.assertEqual(detail, "skipped: offline")

    def test_directory_source_is_skipped(self):
        mkt = self.mkt()
        mkt["source"] = {"source": "directory", "path": "/some/where"}
        with mock.patch.object(atlas_doctor, "_ls_remote_head") as net:
            ok, detail, _ = self.probe(mkt, self.REMOTE)
        self.assertTrue(ok)
        self.assertIn("directory", detail)
        net.assert_not_called()

    def test_clone_without_git_dir_is_skipped(self):
        mkt = {"source": {"source": "github", "repo": "w159/tech-tools"}, "installLocation": self.clone}
        with mock.patch.object(atlas_doctor, "_ls_remote_head") as net:
            ok, detail, _ = atlas_doctor.check_clone_fresh(
                self.clone, "tech-tools", mkt, "atlas", "16.11.3"
            )
        net.assert_not_called()
        self.assertTrue(ok)
        self.assertIn("not a git checkout", detail)

    def test_hook_mode_never_touches_the_network(self):
        with (
            mock.patch.object(atlas_doctor, "HOOK_MODE", True),
            mock.patch.object(atlas_doctor, "_ls_remote_head") as net,
        ):
            ok, detail, _ = atlas_doctor.check_clone_fresh(
                self.clone, "tech-tools", self.mkt(), "atlas", "16.11.3"
            )
        net.assert_not_called()
        self.assertTrue(ok)
        self.assertIn("skipped", detail)

    def test_auto_update_off_suggests_the_toggle(self):
        _, detail, _ = self.probe(self.mkt(autoUpdate=False), self.REMOTE, "16.11.4")
        self.assertIn("auto-update off", detail)
        self.assertIn("/plugin > Marketplaces > tech-tools > Enable auto-update", detail)

    def test_auto_update_on_does_not_suggest_the_toggle(self):
        _, detail, _ = self.probe(self.mkt(autoUpdate=True), self.REMOTE, "16.11.4")
        self.assertIn("auto-update on", detail)
        self.assertNotIn("Enable auto-update", detail)

    def test_settings_extra_known_marketplaces_wins_over_known_marketplaces(self):
        write_json(
            os.path.join(os.path.dirname(self.plugins), "settings.json"),
            {"extraKnownMarketplaces": {"tech-tools": {"autoUpdate": True}}},
        )
        self.assertTrue(atlas_doctor.auto_update_enabled("tech-tools", {"autoUpdate": False}))
        write_json(
            os.path.join(os.path.dirname(self.plugins), "settings.json"),
            {"extraKnownMarketplaces": {"tech-tools": {"autoUpdate": False}}},
        )
        self.assertFalse(atlas_doctor.auto_update_enabled("tech-tools", {"autoUpdate": True}))

    def _settings(self, path, value):
        write_json(path, {"extraKnownMarketplaces": {"tech-tools": {"autoUpdate": value}}})

    def test_env_disable_reports_disabled_by_environment(self):
        for var in ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"):
            with mock.patch.dict(os.environ, {var: "1"}):
                os.environ.pop("FORCE_AUTOUPDATE_PLUGINS", None)
                _, detail, _ = self.probe(self.mkt(autoUpdate=True), self.REMOTE, "16.11.4")
            self.assertIn("auto-update disabled by environment", detail, var)
            self.assertNotIn("Enable auto-update", detail)

    def test_force_autoupdate_plugins_overrides_env_disable(self):
        with mock.patch.dict(os.environ, {"DISABLE_AUTOUPDATER": "1", "FORCE_AUTOUPDATE_PLUGINS": "1"}):
            _, detail, _ = self.probe(self.mkt(autoUpdate=True), self.REMOTE, "16.11.4")
        self.assertIn("auto-update on", detail)

    def test_project_and_local_settings_precedence(self):
        proj = os.path.join(self.tmp, "project", ".claude")
        user = os.path.join(os.path.dirname(self.plugins), "settings.json")
        self._settings(user, False)
        self.assertFalse(atlas_doctor.auto_update_enabled("tech-tools", {}))
        self._settings(os.path.join(proj, "settings.json"), True)
        self.assertTrue(atlas_doctor.auto_update_enabled("tech-tools", {}))
        self._settings(os.path.join(proj, "settings.local.json"), False)
        self.assertFalse(atlas_doctor.auto_update_enabled("tech-tools", {"autoUpdate": True}))
        os.remove(os.path.join(proj, "settings.local.json"))
        self._settings(user, True)
        self._settings(os.path.join(proj, "settings.json"), False)
        self.assertFalse(atlas_doctor.auto_update_enabled("tech-tools", {}))

    def test_check_never_writes_user_config(self):
        paths = [
            os.path.join(self.plugins, "known_marketplaces.json"),
            os.path.join(self.plugins, "installed_plugins.json"),
        ]
        before = [open(p).read() for p in paths]
        self.probe(self.mkt(), self.REMOTE, "16.11.4")
        self.assertEqual(before, [open(p).read() for p in paths])

    def test_run_checks_reports_clone_fresh_after_version_sync(self):
        with mock.patch.object(atlas_doctor, "_ls_remote_head") as net:
            results = atlas_doctor.run_checks("atlas")[0]
        net.assert_not_called()  # fixture clone has no .git
        ids = [r["check"] for r in results]
        self.assertEqual(ids.index("clone-fresh"), ids.index("version-sync") + 1)

    def test_update_check_writes_result_for_later_boot(self):
        home = os.path.join(self.tmp, "ahome")
        mkt = self.mkt()
        write_json(os.path.join(self.plugins, "known_marketplaces.json"), {"tech-tools": mkt})
        with (
            mock.patch.dict(os.environ, {"ATLAS_HOME": home, "ATLAS_UPDATE_CHECK": "on"}),
            mock.patch.object(atlas_doctor, "_git", side_effect=self.fake_git),
            mock.patch.object(atlas_doctor, "_ls_remote_head", return_value=self.REMOTE),
            mock.patch.object(atlas_doctor, "_published_plugin_version", return_value="16.11.4"),
        ):
            self.assertEqual(atlas_doctor.run_update_check("atlas"), 0)
        with open(os.path.join(home, "update-check.json")) as f:
            res = json.load(f)
        self.assertEqual(
            (res["published"], res["marketplace"], res["installed"]),
            ("16.11.4", "tech-tools", "1.0.1"),
        )

    def test_update_check_offline_leaves_previous_result(self):
        home = os.path.join(self.tmp, "ahome")
        write_json(os.path.join(self.plugins, "known_marketplaces.json"), {"tech-tools": self.mkt()})
        write_json(os.path.join(home, "update-check.json"), {"published": "9.9.9"})
        with (
            mock.patch.dict(os.environ, {"ATLAS_HOME": home, "ATLAS_UPDATE_CHECK": "on"}),
            mock.patch.object(atlas_doctor, "_git", side_effect=self.fake_git),
            mock.patch.object(atlas_doctor, "_ls_remote_head", return_value=None),
        ):
            atlas_doctor.run_update_check("atlas")
        with open(os.path.join(home, "update-check.json")) as f:
            self.assertEqual(json.load(f), {"published": "9.9.9"})

    def test_update_check_without_a_registry_records_no_fault(self):
        """A fresh machine (no installed_plugins.json) or a corrupt one is nothing to check, not a hook fault."""
        home = os.path.join(self.tmp, "ahome")
        reg = os.path.join(self.plugins, "installed_plugins.json")
        for label, setup in (
            ("missing", lambda: os.remove(reg)),
            ("malformed", lambda: open(reg, "w").write("{not json")),
        ):
            with self.subTest(label):
                setup()
                with (
                    mock.patch.dict(os.environ, {"ATLAS_HOME": home, "ATLAS_UPDATE_CHECK": "on"}),
                    mock.patch("atlas_faults.record") as rec,
                ):
                    self.assertEqual(atlas_doctor.run_update_check("atlas"), 0)
                rec.assert_not_called()
                self.assertFalse(os.path.exists(os.path.join(home, "update-check.json")))


class AtlasDoctorMiningTest(unittest.TestCase):
    """Self-improvement loop: miners -> findings -> baseline -> remeasure."""

    NO_DROP_HANDLING = (
        'result = atlas_memory.add("memory", fact)\n'
        '            if result.get("success"):\n'
        '                captured["memory"] += 1\n'
    )
    WITH_DROP_HANDLING = (
        'result = atlas_memory.add("memory", fact)\n'
        '            if result.get("success"):\n'
        '                captured["memory"] += 1\n'
        "            else:\n"
        '                atlas_db.record_friction(conn, session_id, "memory_capture_dropped")\n'
    )

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self._orig_db = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = self.db
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/proj")
        # fake plugin root with just enough of hooks/ for the static miner
        self.root = os.path.join(self.tmp, "fakeplugin")
        os.makedirs(os.path.join(self.root, "hooks"), exist_ok=True)

    def tearDown(self):
        self.conn.close()
        if self._orig_db is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = self._orig_db
        shutil.rmtree(self.tmp)

    def _write_memory_capture(self, body):
        with open(os.path.join(self.root, "hooks", "memory_capture.py"), "w") as f:
            f.write(body)

    # --- individual miners -----------------------------------------------

    def test_enrich_facet_writes_llm_columns(self):
        """Phase 1 enrichment is a deterministic command, not a prose step.

        The judgment stays the model's; the write is a validated CLI call that
        can be tested and replayed instead of being described in a skill.
        """
        atlas_db.upsert_facet(self.conn, "sess-enrich")
        rc = atlas_doctor.main(
            [
                "--enrich-facet",
                "sess-enrich",
                json.dumps(
                    {"primary_success": "closed the gate gap", "brief_summary": "gaps"}
                ),
            ]
        )
        self.assertEqual(rc, 0)
        row = self.conn.execute(
            "SELECT primary_success, brief_summary FROM facets WHERE session_id=?",
            ("sess-enrich",),
        ).fetchone()
        self.assertEqual(row, ("closed the gate gap", "gaps"))

    def _enrich_outcome(self, sid, value):
        rc = atlas_doctor.main(
            ["--enrich-facet", sid, json.dumps({"outcome": value})]
        )
        row = self.conn.execute(
            "SELECT outcome FROM facets WHERE session_id=?", (sid,)
        ).fetchone()
        return rc, row and row[0]

    def test_enrich_facet_stores_one_spelling_per_outcome(self):
        cases = {
            "achieved": "success",
            "fully_achieved": "success",
            "Success ": "success",
            "mostly_achieved": "partial",
            "partially_achieved": "partial",
            "not_achieved": "failed",
            "unknown": "unclear",
            "blocked": "blocked",
            "uningested": "uningested",
        }
        for i, (given, stored) in enumerate(cases.items()):
            with self.subTest(given=given):
                self.assertEqual(self._enrich_outcome(f"o{i}", given), (0, stored))

    def test_enrich_facet_rejects_an_unknown_outcome(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(self._enrich_outcome("o-bad", "great"), (2, None))
        self.assertIn("allowed: success, partial, failed", err.getvalue())

    def test_enrich_facet_sets_enriched_at_so_the_row_leaves_pending(self):
        """Without enriched_at the row stayed in --pending-facets forever."""
        atlas_db.upsert_facet(self.conn, "sess-pend")
        self.assertEqual(
            [r["session_id"] for r in atlas_db.pending_facets(self.conn)],
            ["sess-pend"],
        )
        before = time.time()
        rc = atlas_doctor.main(
            ["--enrich-facet", "sess-pend", json.dumps({"brief_summary": "done"})]
        )
        self.assertEqual(rc, 0)
        stamped = self.conn.execute(
            "SELECT enriched_at FROM facets WHERE session_id=?", ("sess-pend",)
        ).fetchone()[0]
        self.assertGreaterEqual(stamped, before)
        self.assertEqual(atlas_db.pending_facets(self.conn), [])

    def test_enrich_facet_keeps_a_caller_supplied_enriched_at(self):
        atlas_db.upsert_facet(self.conn, "sess-own")
        atlas_doctor.main(
            [
                "--enrich-facet",
                "sess-own",
                json.dumps({"brief_summary": "x", "enriched_at": 123.5}),
            ]
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT enriched_at FROM facets WHERE session_id=?", ("sess-own",)
            ).fetchone()[0],
            123.5,
        )

    def test_enrich_facet_help_documents_the_automatic_stamp(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), self.assertRaises(SystemExit):
            atlas_doctor.main(["--help"])
        self.assertIn("enriched_at", " ".join(buf.getvalue().split()))

    def test_enrich_facet_rejects_unknown_columns_and_bad_json(self):
        """A typo must fail loudly, not write a column nobody reads."""
        self.assertEqual(
            atlas_doctor.main(["--enrich-facet", "s", '{"nope": 1}']),
            2,
        )
        self.assertEqual(atlas_doctor.main(["--enrich-facet", "s", "{"]), 2)
        self.assertEqual(atlas_doctor.main(["--enrich-facet", "s", "[]"]), 2)

    def test_memory_capture_miner_flags_missing_else(self):
        self._write_memory_capture(self.NO_DROP_HANDLING)
        found = atlas_doctor.mine_memory_capture_silent_drop(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["key"], "silent_drop")
        self.assertEqual(found[0]["metric_value"], 1)

    def test_memory_capture_miner_silent_when_else_present(self):
        self._write_memory_capture(self.WITH_DROP_HANDLING)
        found = atlas_doctor.mine_memory_capture_silent_drop(self.conn, self.root)
        self.assertEqual(found, [])

    def test_memory_capture_miner_missing_file_is_silent(self):
        found = atlas_doctor.mine_memory_capture_silent_drop(self.conn, self.root)
        self.assertEqual(found, [])

    def test_doctor_hook_stale_verdicts_miner(self):
        # no asset_verdicts rows at all -> stale
        found = atlas_doctor.mine_doctor_hook_stale_verdicts(self.conn, self.root)
        self.assertEqual(len(found), 1)
        atlas_db.record_asset_verdicts(
            self.conn,
            self.pid,
            [{"kind": "plugin_health", "key": "atlas", "verdict": "healthy"}],
        )
        found = atlas_doctor.mine_doctor_hook_stale_verdicts(self.conn, self.root)
        self.assertEqual(found, [])

    def test_gate_block_silences_capture_miner(self):
        # Recent session missing a facet row: counted.
        atlas_db.upsert_session_log(
            self.conn, "s1", project_id=self.pid, started_at=time.time()
        )
        self.conn.execute("UPDATE session_logs SET user_prompt_count=1")
        self.conn.commit()
        found = atlas_doctor.mine_gate_block_silences_capture(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["metric_value"], 1)
        atlas_db.upsert_facet(self.conn, "s1", project_id=self.pid)
        found = atlas_doctor.mine_gate_block_silences_capture(self.conn, self.root)
        self.assertEqual(found, [])

        # Pre-window session missing a facet row: the all-time backlog can
        # never clear, so it must not count -- only recent capture holes do.
        atlas_db.upsert_session_log(
            self.conn,
            "old",
            project_id=self.pid,
            started_at=time.time() - (atlas_doctor.RECENT_WINDOW_DAYS + 1) * 86400,
        )
        found = atlas_doctor.mine_gate_block_silences_capture(self.conn, self.root)
        self.assertEqual(found, [])

    def test_facet_uningested_hardcoded_zero_miner(self):
        # legacy row: never ingested (message_count NULL) but a fabricated 0
        atlas_db.upsert_facet(self.conn, "legacy", edit_count=0, read_count=0)
        found = atlas_doctor.mine_facet_uningested_hardcoded_zero(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["metric_value"], 1)
        # a properly-NULL'd row must not be flagged
        atlas_db.upsert_facet(self.conn, "clean")
        found = atlas_doctor.mine_facet_uningested_hardcoded_zero(self.conn, self.root)
        self.assertEqual(len(found), 1)  # only the legacy row, still

    def test_facet_uningested_zero_dispatch_count_is_real(self):
        # a run with no dispatches writes 0 on purpose, ingested or not
        atlas_db.upsert_facet(self.conn, "fresh", dispatch_count=0)
        found = atlas_doctor.mine_facet_uningested_hardcoded_zero(self.conn, self.root)
        self.assertEqual(found, [])
        atlas_db.upsert_facet(self.conn, "legacy", edit_count=0)
        found = atlas_doctor.mine_facet_uningested_hardcoded_zero(self.conn, self.root)
        self.assertEqual(found[0]["metric_value"], 1)

    @mock.patch.dict(os.environ, {"ATLAS_MODE": "team"})  # the main loop has no such ratio
    def test_inline_dispatch_ratio_miner(self):
        rid = atlas_db.start_run(self.conn, self.pid, "s1")
        atlas_db.finalize_run(self.conn, rid)
        self.conn.execute(
            "UPDATE metrics SET inline_ops=?, dispatches=? WHERE run_id=?",
            (30, 1, rid),
        )
        self.conn.commit()
        found = atlas_doctor.mine_inline_dispatch_ratio(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]["metric_value"], 30.0)

    def test_verifier_coverage_miner(self):
        rid = atlas_db.start_run(self.conn, self.pid, "s1")
        atlas_db.finalize_run(self.conn, rid)
        # coverage is computed from dispatches: 1 implementer, 0 verifiers = 0.0
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        atlas_db.log_dispatch(self.conn, rid, "general-purpose")  # not in the denominator
        self.conn.commit()
        found = atlas_doctor.mine_low_verifier_coverage(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["severity"], "HIGH")

    def test_verifier_coverage_finding_closes_when_no_run_dispatches_implementers(self):
        rid = atlas_db.start_run(self.conn, self.pid, "s1")
        atlas_db.finalize_run(self.conn, rid)
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        self.conn.commit()

        def status():
            atlas_doctor.mine(self.conn, self.root)
            return self.conn.execute(
                "SELECT status FROM findings WHERE fingerprint LIKE '%:verifier_coverage_low'"
            ).fetchone()[0]

        self.assertEqual(status(), "open")
        for i in range(50):  # the window moves on to main-loop runs
            atlas_db.finalize_run(self.conn, atlas_db.start_run(self.conn, self.pid, f"m{i}"))
        self.conn.commit()
        self.assertEqual(status(), "resolved")

    def test_verifier_coverage_without_runs_judges_nothing(self):
        found = atlas_doctor.mine_low_verifier_coverage(self.conn, self.root)
        self.assertFalse(getattr(found, "evaluated", None))

    def test_tool_error_rate_miner(self):
        for i in range(10):
            atlas_db.insert_tool_call(
                self.conn,
                "s1",
                {
                    "message_uuid": f"m{i}",
                    "ts": time.time() - 100 + i,
                    "tool_name": "Bash",
                    "kind": "builtin",
                    "target": "Bash",
                    "is_error": 1 if i < 5 else 0,
                },
            )
        found = atlas_doctor.mine_tool_error_rate(
            self.conn, self.root, min_calls=5, min_error_sessions=1
        )
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]["metric_value"], 0.5)

    def _tool_call(self, tuid, target, is_error, text=None, kind="builtin"):
        atlas_db.insert_tool_call(
            self.conn,
            "s1",
            {
                "tool_use_id": tuid,
                "tool_name": target,
                "kind": kind,
                "target": target,
                "ts": time.time() - 60,
            },
        )
        atlas_db.update_tool_result(self.conn, tuid, is_error, 10, text)

    def test_tool_error_rate_ignores_gate_denials(self):
        """127/128 Grep 'errors' were atlas's own lean-ctx redirect. A tool
        that was only ever blocked executed nothing, so it is not a finding."""
        for i in range(20):
            self._tool_call(
                f"g{i}", "Grep", 1, "Atlas enforcement: use lean-ctx ctx_search"
            )
        self.assertEqual(
            atlas_doctor.mine_tool_error_rate(
                self.conn, self.root, min_calls=5, min_error_sessions=1
            ),
            [],
        )

    def test_tool_error_rate_excludes_denials_from_the_population_too(self):
        """Denials leave both numerator and denominator: 2 real errors in 10
        executed calls is 20%, whether or not 90 blocked calls surrounded it --
        they must neither dilute a failing tool nor inflate a healthy one."""
        for i in range(90):
            self._tool_call(
                f"d{i}", "Glob", 1, "Atlas enforcement: use lean-ctx ctx_glob"
            )
        for i in range(10):
            self._tool_call(f"r{i}", "Glob", 1 if i < 6 else 0, "ENOENT: no such dir")
        found = atlas_doctor.mine_tool_error_rate(
            self.conn, self.root, min_calls=5, min_error_sessions=1
        )
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]["metric_value"], 0.6)
        ev = found[0]["evidence"]
        self.assertEqual((ev["calls"], ev["errors"], ev["denied"]), (10, 6, 90))

    def test_tool_error_rate_surfaces_top_error_snippets(self):
        for i in range(6):
            self._tool_call(f"a{i}", "Bash", 1, "Exit code 127\ncommand not found: foo")
        for i in range(2):
            self._tool_call(f"b{i}", "Bash", 1, "Exit code 2: usage")
        for i in range(2):
            self._tool_call(f"c{i}", "Bash", 0, "ok")
        found = atlas_doctor.mine_tool_error_rate(
            self.conn, self.root, min_calls=5, min_error_sessions=1
        )
        self.assertEqual(len(found), 1)
        top = found[0]["evidence"]["top_errors"]
        self.assertEqual(
            top[0], {"snippet": "Exit code 127 command not found: foo", "count": 6}
        )
        self.assertEqual(top[1]["count"], 2)
        self.assertIn("6x Exit code 127 command not found: foo", found[0]["detail"])

    def test_tool_error_rate_without_snippets_still_fires(self):
        """Rows ingested before error_snippet existed carry no text: the finding
        still fires, with empty top_errors rather than a crash."""
        for i in range(10):
            atlas_db.insert_tool_call(
                self.conn,
                "s1",
                {
                    "tool_use_id": f"o{i}",
                    "ts": time.time() - 60,
                    "tool_name": "Bash",
                    "kind": "builtin",
                    "target": "Bash",
                    "is_error": 1,
                },
            )
        found = atlas_doctor.mine_tool_error_rate(
            self.conn, self.root, min_calls=5, min_error_sessions=1
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["evidence"]["top_errors"], [])

    def test_low_cache_hit_miner(self):
        # Thin DB (below the token floor) must stay quiet.
        self.assertEqual(atlas_doctor.mine_low_cache_hit(self.conn, self.root), [])
        # Large fresh-input base with almost no cache reads -> fires.
        atlas_db.upsert_session_log(self.conn, "s1", project_id=self.pid)
        atlas_db.insert_message(
            self.conn,
            "s1",
            {"uuid": "m1", "role": "assistant", "input_tokens": 400_000},
        )
        atlas_db.refresh_session_aggregates(self.conn, "s1")
        found = atlas_doctor.mine_low_cache_hit(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["key"], "cache_hit_ratio_low")
        self.assertAlmostEqual(found[0]["metric_value"], 0.0)
        # Healthy cache share -> silent.
        atlas_db.upsert_session_log(self.conn, "s2", project_id=self.pid)
        atlas_db.insert_message(
            self.conn,
            "s2",
            {
                "uuid": "m2",
                "role": "assistant",
                "input_tokens": 100_000,
                "cache_read_tokens": 900_000,
            },
        )
        atlas_db.refresh_session_aggregates(self.conn, "s2")
        self.assertEqual(atlas_doctor.mine_low_cache_hit(self.conn, self.root), [])

    def _real_sessions(self, n=100, prefix="rs"):
        """n recent user-driven non-tmp sessions: the friction metric's denominator."""
        for i in range(n):
            atlas_db.upsert_session_log(
                self.conn,
                f"{prefix}{i}",
                started_at=time.time() - 3600,
                transcript_path="/home/u/.claude/projects/p/x.jsonl",
            )
            self.conn.execute(
                "UPDATE session_logs SET user_prompt_count=1 WHERE session_id=?",
                (f"{prefix}{i}",),
            )
        self.conn.commit()

    def test_friction_skips_a_session_run_in_a_temp_folder(self):
        """Lab runs keep their transcript under ~/.claude; only their cwd shows they are fixtures."""
        self._real_sessions()
        atlas_db.upsert_session_log(self.conn, "lab", cwd="/private/tmp/spd/a",
                                    transcript_path="/home/u/.claude/projects/-private-tmp-spd-a/x.jsonl")
        for _ in range(4):
            atlas_db.record_friction(self.conn, "lab", "user_correction")
        self.assertEqual([], atlas_doctor.mine_recurring_friction(self.conn, self.root, min_count=3))

    def test_recurring_friction_miner(self):
        self._real_sessions()
        for _ in range(4):
            atlas_db.record_friction(self.conn, "s1", "user_correction")
        found = atlas_doctor.mine_recurring_friction(self.conn, self.root, min_count=3)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["key"], "user_correction")
        self.assertEqual(found[0]["metric_value"], 4)  # 4 events / 100 sessions

    def test_recurring_friction_is_per_session_not_raw(self):
        """Same behaviour (4 events per 100 sessions) at 2x the activity must
        read the same, or a session burst reads as a regression (55 -> 97)."""
        self._real_sessions(100)
        for _ in range(4):
            atlas_db.record_friction(self.conn, "rs0", "gate_block")
        before = atlas_doctor.mine_recurring_friction(self.conn, self.root)
        self._real_sessions(100, prefix="burst")
        for _ in range(4):
            atlas_db.record_friction(self.conn, "burst0", "gate_block")
        after = atlas_doctor.mine_recurring_friction(self.conn, self.root)
        self.assertEqual(before[0]["metric_value"], after[0]["metric_value"])

    def test_recurring_friction_ignores_tmp_fixture_sessions(self):
        self._real_sessions(100)
        for i in range(5):
            atlas_db.upsert_session_log(
                self.conn,
                f"tmp{i}",
                started_at=time.time() - 60,
                transcript_path=os.path.join(
                    tempfile.gettempdir(), f"atlas-ingest-{i}/a.jsonl"
                ),
            )
            atlas_db.record_friction(self.conn, f"tmp{i}", "gate_block")
            atlas_db.record_friction(self.conn, f"tmp{i}", "gate_block")
            atlas_db.record_friction(self.conn, f"tmp{i}", "gate_block")
        self.assertEqual(
            atlas_doctor.mine_recurring_friction(self.conn, self.root, min_count=3), []
        )

    def test_gate_silences_capture_ignores_tmp_fixture_sessions(self):
        def session(sid, path, prompts):
            atlas_db.upsert_session_log(
                self.conn, sid, started_at=time.time() - 60, transcript_path=path
            )
            self.conn.execute(
                "UPDATE session_logs SET user_prompt_count=? WHERE session_id=?",
                (prompts, sid),
            )
            self.conn.commit()

        session(
            "fixture",
            os.path.join(tempfile.gettempdir(), "atlas-ingest-x/a.jsonl"),
            2,
        )
        # omp bridge / subagent copy: a real path but no human turn
        session("bridge", "/home/u/.omp/agent/sessions/bridge.jsonl", 0)
        self.assertEqual(
            atlas_doctor.mine_gate_block_silences_capture(self.conn, self.root), []
        )
        session("real", "/home/u/.omp/agent/sessions/x.jsonl", 3)
        found = atlas_doctor.mine_gate_block_silences_capture(self.conn, self.root)
        self.assertEqual(found[0]["metric_value"], 1)

    def _calls(self, target, snippet, n, is_error=1, sid="real-s", kind="builtin"):
        for i in range(n):
            self.conn.execute(
                "INSERT INTO tool_calls(session_id, tool_use_id, tool_name, kind, "
                "target, ts, is_error, denied, error_snippet) VALUES(?,?,?,?,?,?,?,0,?)",
                (
                    sid,
                    f"{target}-{snippet}-{i}-{is_error}",
                    target,
                    kind,
                    target,
                    time.time() - 60,
                    is_error,
                    snippet,
                ),
            )
        self.conn.commit()

    def test_tool_error_rate_ignores_user_code_and_env_outages(self):
        self._calls(
            "eval", 'Traceback (most recent call last): File "<cell>", line 1', 6
        )
        self._calls("eval", None, 4, is_error=0)
        self.assertEqual(
            atlas_doctor.mine_tool_error_rate(
                self.conn, self.root, min_calls=5, min_error_sessions=1
            ),
            [],
        )
        mem = "claude-mem.search"
        self._calls(mem, "Error calling Worker API: fetch failed", 6, kind="mcp")
        self._calls(mem, "claude-mem fell back to SQLite search", 3, kind="mcp")
        self._calls(mem, None, 4, is_error=0, kind="mcp")
        self.assertEqual(
            atlas_doctor.mine_tool_error_rate(
                self.conn, self.root, min_calls=5, min_error_sessions=1
            ),
            [],
        )
        self._calls(mem, "Error: search blew up", 6, kind="mcp")
        found = atlas_doctor.mine_tool_error_rate(
            self.conn, self.root, min_calls=5, min_error_sessions=1
        )
        self.assertEqual([f["key"] for f in found], ["mcp:claude-mem.search"])

    def test_tool_error_rate_ignores_mcp_model_misuse(self):
        """lean-ctx path-escape rejections (finding 9651) are the caller's
        argument, not a fault of the tool."""
        t = "lean-ctx-ctx-search"
        self._calls(
            t,
            "Error: ERROR: path escapes project root: /Users/u/worktrees/w/src (root: /Users/u/p)",
            22,
            kind="mcp",
        )
        self.assertEqual(
            atlas_doctor.mine_tool_error_rate(
                self.conn, self.root, min_calls=5, min_error_sessions=1
            ),
            [],
        )

    def test_tool_error_rate_needs_a_real_sample(self):
        """3/7 from one session (the doctor:802 shape) is noise; >=20 executed
        calls with errors from >=2 sessions still fires."""
        self._calls("explorer", "boom", 3, sid="one-s")
        self._calls("explorer", "ok-a", 4, is_error=0, sid="one-s")
        self.assertEqual(atlas_doctor.mine_tool_error_rate(self.conn, self.root), [])
        # 20 calls, errors from one session only: below the session floor
        self._calls("explorer", "ok-b", 13, is_error=0, sid="one-s")
        self.assertEqual(atlas_doctor.mine_tool_error_rate(self.conn, self.root), [])
        # a second session contributes errors: fires
        self._calls("explorer", "boom2", 2, sid="two-s")
        found = atlas_doctor.mine_tool_error_rate(self.conn, self.root)
        self.assertEqual([f["key"] for f in found], ["builtin:explorer"])

    def test_recurring_friction_miner_window(self):
        """Old friction must not count: a lifetime count can only grow, so a
        baseline taken from it can never be met however well behavior
        improves."""
        import time as _time

        self._real_sessions()
        stale = _time.time() - (atlas_doctor.RECENT_WINDOW_DAYS + 1) * 86400
        for _ in range(5):
            atlas_db.record_friction(self.conn, "s1", "gate_block", ts=stale)
        found = atlas_doctor.mine_recurring_friction(self.conn, self.root, min_count=3)
        self.assertEqual(found, [])  # five events, all outside the window
        for _ in range(3):
            atlas_db.record_friction(self.conn, "s1", "gate_block")
        found = atlas_doctor.mine_recurring_friction(self.conn, self.root, min_count=3)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["metric_value"], 3)  # recent only

    # --- mine() dedupe / registry ------------------------------------------

    def test_mine_registers_every_miner(self):
        for name, fn in atlas_doctor.MINERS.items():
            self.assertTrue(callable(fn), name)

    def test_mine_dedupes_on_rerun(self):
        for _ in range(4):
            atlas_db.record_friction(self.conn, "s1", "user_correction")
        atlas_doctor.mine(self.conn, self.root)
        atlas_doctor.mine(self.conn, self.root)  # re-run: must update, not duplicate
        rows = self.conn.execute(
            "SELECT COUNT(*) FROM findings WHERE fingerprint=?",
            ("recurring_friction:user_correction",),
        ).fetchone()[0]
        self.assertEqual(rows, 1)

    def test_mine_reopens_only_stale_applied_findings(self):
        import time as _time

        for _ in range(4):
            atlas_db.record_friction(self.conn, "s1", "user_correction")
        atlas_doctor.mine(self.conn, self.root)
        fp = "recurring_friction:user_correction"
        day = 86400
        for status, age_days, want in (
            ("applied", 20, "open"),
            ("applied", 2, "applied"),
            ("rejected", 20, "rejected"),
            ("wontfix", 20, "wontfix"),
            ("verified", 20, "open"),
            ("verified", 2, "verified"),
        ):
            self.conn.execute(
                "UPDATE findings SET status=?, applied_at=?, decided_at=NULL WHERE fingerprint=?",
                (status, _time.time() - age_days * day, fp),
            )
            self.conn.commit()
            atlas_doctor.mine(self.conn, self.root)
            got = self.conn.execute(
                "SELECT status FROM findings WHERE fingerprint=?", (fp,)
            ).fetchone()[0]
            self.assertEqual(got, want, (status, age_days))
        # fixed long ago but verified today: the verdict is fresh, so it stands
        old = _time.time() - 20 * day
        self.conn.execute("UPDATE findings SET status='verified', applied_at=?, decided_at=? WHERE fingerprint=?", (old, _time.time(), fp))
        self.conn.commit()
        atlas_doctor.mine(self.conn, self.root)
        self.assertEqual("verified", self.conn.execute("SELECT status FROM findings WHERE fingerprint=?", (fp,)).fetchone()[0])
        # a verified row with no date at all (the 2026-12-23 gate spike) is not protected forever
        self.conn.execute("UPDATE findings SET status='verified', applied_at=NULL, decided_at=NULL WHERE fingerprint=?", (fp,))
        self.conn.commit()
        atlas_doctor.mine(self.conn, self.root)
        self.assertEqual("open", self.conn.execute("SELECT status FROM findings WHERE fingerprint=?", (fp,)).fetchone()[0])

    # --- status transitions -------------------------------------------------

    def test_finding_status_transitions(self):
        fid = atlas_db.upsert_finding(
            self.conn,
            "test:fp",
            dimension="d",
            severity="LOW",
            title="t",
            detail="d",
            proposed_action="p",
            target_path="x",
        )
        atlas_db.set_finding_status(self.conn, fid, "accepted", decided_at=1.0)
        row = atlas_db.get_finding(self.conn, fid)
        assert row is not None
        self.assertEqual(row["status"], "accepted")
        self.assertEqual(row["decided_at"], 1.0)
        atlas_db.set_finding_status(self.conn, fid, "applied", applied_at=2.0)
        row = atlas_db.get_finding(self.conn, fid)
        assert row is not None
        self.assertEqual(row["status"], "applied")
        self.assertEqual(row["applied_at"], 2.0)
        # decided_at is untouched by a later transition that doesn't pass it
        self.assertEqual(row["decided_at"], 1.0)

    # --- baseline + remeasure ------------------------------------------------

    def _seed_friction_finding(self, count):
        self._real_sessions()
        for _ in range(count):
            atlas_db.record_friction(self.conn, "s1", "user_correction")
        atlas_doctor.mine(self.conn, self.root)
        finding = atlas_db.get_finding(
            self.conn,
            self.conn.execute(
                "SELECT id FROM findings WHERE fingerprint='recurring_friction:user_correction'"
            ).fetchone()[0],
        )
        assert finding is not None
        return finding

    def test_baseline_records_current_metric_value(self):
        finding = self._seed_friction_finding(5)
        value = atlas_doctor.measure_finding_metric(self.conn, finding, self.root)
        self.assertEqual(value, 5)
        imp_id = atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            str(value),
            "0",
            None,
            finding_id=finding["id"],
            metric="friction_count",
            baseline_value=value,
            target_value=0.0,
            measure_after_runs=1,
        )
        imp = atlas_db.pending_remeasures(self.conn)[0]
        self.assertEqual(imp["id"], imp_id)
        self.assertEqual(imp["baseline_value"], 5.0)

    def _due_improvement(self, finding, baseline_value):
        imp_id = atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            str(baseline_value),
            "0",
            atlas_doctor.with_unit(
                None, atlas_doctor.metric_unit(finding["fingerprint"])
            ),
            finding_id=finding["id"],
            metric="friction_count",
            baseline_value=baseline_value,
            target_value=0.0,
            measure_after_runs=1,
        )
        # one run elapsed since baseline -> due
        rid = atlas_db.start_run(self.conn, self.pid, "later-run")
        atlas_db.finalize_run(self.conn, rid)
        return imp_id

    def test_remeasure_improved_verdict(self):
        finding = self._seed_friction_finding(5)
        self._due_improvement(finding, baseline_value=5.0)
        # clear the friction so the miner reproduces a lower count
        self.conn.execute("DELETE FROM friction_events")
        self.conn.commit()
        atlas_db.record_friction(self.conn, "s1", "user_correction")  # count now 1
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["verdict"], "improved")
        # min_count=3: a count of 1 no longer fires, but the miner still reports
        # the real current count (1), never a fabricated 0.0.
        self.assertEqual(updated[0]["remeasured_value"], 1)

    def test_remeasure_no_change_verdict(self):
        finding = self._seed_friction_finding(5)
        self._due_improvement(finding, baseline_value=5.0)
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["verdict"], "no_change")

    def test_remeasure_supersedes_legacy_raw_baseline_never_compares(self):
        """A unitless (raw 14-day count) baseline on a per-100 metric must get
        'superseded' plus a fresh per-100 baseline, not improved/regressed."""
        finding = self._seed_friction_finding(5)  # now 5.0 per 100 sessions
        legacy = atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            "43",
            "0",
            None,  # no unit marker: legacy raw
            finding_id=finding["id"],
            metric="recurring_friction",
            baseline_value=43.0,  # raw count; 5.0 vs 43 would read "improved"
            target_value=0.0,
            measure_after_runs=1,
        )
        rid = atlas_db.start_run(self.conn, self.pid, "later-run")
        atlas_db.finalize_run(self.conn, rid)
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual([u["id"] for u in updated], [legacy])
        old = self.conn.execute(
            "SELECT verdict, remeasured_value FROM improvements WHERE id=?", (legacy,)
        ).fetchone()
        self.assertEqual(old, ("superseded", None))
        new = self.conn.execute(
            "SELECT baseline_value, note, verdict, measure_after_runs FROM improvements "
            "WHERE finding_id=? AND id!=?",
            (finding["id"], legacy),
        ).fetchall()
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0][0], 5.0)
        self.assertIn("unit=per100_sessions", new[0][1])
        self.assertIsNone(new[0][2])  # fresh baseline, no verdict yet
        self.assertEqual(new[0][3], 1)
        # idempotent: units now agree, nothing further to do
        self.assertEqual(atlas_doctor._supersede_stale_units(self.conn, self.root), [])

    def test_supersede_gives_unscheduled_baseline_the_default_after(self):
        finding = self._seed_friction_finding(5)
        legacy = atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            "43",
            "0",
            None,
            finding_id=finding["id"],
            metric="recurring_friction",
            baseline_value=43.0,
        )  # measure_after_runs NULL
        (imp,) = atlas_db._rows(
            self.conn.execute("SELECT * FROM improvements WHERE id=?", (legacy,))
        )
        new = atlas_doctor.supersede_unit_mismatch(self.conn, imp, finding, 5.0)
        got = self.conn.execute(
            "SELECT measure_after_runs FROM improvements WHERE id=?", (new,)
        ).fetchone()[0]
        self.assertEqual(got, atlas_doctor.DEFAULT_MEASURE_AFTER)

    def test_remeasured_legacy_row_keeps_its_verdict_and_gets_a_new_baseline(self):
        finding = self._seed_friction_finding(5)
        imp = atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            "5",
            "",
            "recorded by dashboard remeasure",
            finding_id=finding["id"],
            metric="recurring_friction",
            baseline_value=5.0,
        )
        atlas_db.set_improvement_remeasure(self.conn, imp, 5.0, "no_change")
        (u,) = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(
            (u["id"], u["verdict"], u["old_unit"]), (imp, "no_change", "raw")
        )
        self.assertEqual(u["new_unit"], "per100_sessions")
        self.assertEqual(
            self.conn.execute(
                "SELECT verdict FROM improvements WHERE id=?", (imp,)
            ).fetchone()[0],
            "no_change",  # valid in its own unit: history is not rewritten
        )
        latest = self.conn.execute(
            "SELECT note, verdict FROM improvements WHERE finding_id=? ORDER BY id DESC",
            (finding["id"],),
        ).fetchone()
        self.assertIn("unit=per100_sessions", latest[0])
        self.assertIsNone(latest[1])

    def test_remeasure_regressed_verdict(self):
        finding = self._seed_friction_finding(5)
        self._due_improvement(finding, baseline_value=5.0)
        for _ in range(3):
            atlas_db.record_friction(self.conn, "s1", "user_correction")  # now 8
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(len(updated), 1)
        self.assertEqual(updated[0]["verdict"], "regressed")
        self.assertEqual(updated[0]["remeasured_value"], 8)

    def test_remeasure_not_due_yet_is_skipped(self):
        finding = self._seed_friction_finding(5)
        atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            "5",
            "0",
            atlas_doctor.with_unit(
                None, atlas_doctor.metric_unit(finding["fingerprint"])
            ),
            finding_id=finding["id"],
            metric="friction_count",
            baseline_value=5.0,
            target_value=0.0,
            measure_after_runs=5,  # needs 5 runs; none have elapsed
        )
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(updated, [])

    # --- --hook now persists an asset_verdicts row --------------------------

    def test_hook_records_asset_verdict(self):
        before = self.conn.execute("SELECT COUNT(*) FROM asset_verdicts").fetchone()[0]
        self.assertEqual(before, 0)
        atlas_doctor.record_hook_verdict("atlas", failed=[], root_path="/repo/proj")
        after = self.conn.execute(
            "SELECT kind, key, verdict FROM asset_verdicts"
        ).fetchall()
        self.assertEqual(len(after), 1)
        self.assertEqual(after[0], ("plugin_health", "atlas", "healthy"))

    def test_hook_records_unhealthy_verdict(self):
        atlas_doctor.record_hook_verdict(
            "atlas", failed=[{"check": "x", "detail": "y"}], root_path="/repo/proj"
        )
        row = self.conn.execute("SELECT verdict FROM asset_verdicts").fetchone()
        self.assertEqual(row[0], "unhealthy")

    # --- TELEMETRY_TABLES leaves facets/findings uncapped -------------------

    def test_telemetry_tables_excludes_facets_and_findings(self):
        self.assertNotIn("facets", atlas_doctor.TELEMETRY_TABLES)
        self.assertNotIn("findings", atlas_doctor.TELEMETRY_TABLES)
        self.assertIn("friction_events", atlas_doctor.TELEMETRY_TABLES)

    def test_purge_telemetry_does_not_touch_facets_or_findings(self):
        atlas_db.upsert_facet(self.conn, "keep-me")
        atlas_db.upsert_finding(
            self.conn,
            "keep:me",
            dimension="d",
            severity="LOW",
            title="t",
            detail="d",
            proposed_action="p",
            target_path="x",
        )
        atlas_doctor.purge_telemetry(self.db, row_cap=0)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM facets").fetchone()[0], 1
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], 1
        )


class RemeasureVerdictTest(unittest.TestCase):
    """Verdicts must reflect a real measurement, never an artifact."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self._orig_db = os.environ.get("ATLAS_DB")
        os.environ["ATLAS_DB"] = self.db
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)
        self.pid = atlas_db.register_project(self.conn, "/repo/proj")
        self.root = self.tmp

    def tearDown(self):
        self.conn.close()
        if self._orig_db is None:
            os.environ.pop("ATLAS_DB", None)
        else:
            os.environ["ATLAS_DB"] = self._orig_db
        shutil.rmtree(self.tmp)

    def test_verdict_table(self):
        v = atlas_doctor.remeasure_verdict
        rows = [
            # baseline, value, higher, expected
            (0.5, 0.2, False, "improved"),
            (0.2, 0.5, False, "regressed"),
            (0.5, 0.5, False, "no_change"),
            (0.5, 0.505, False, "no_change"),  # inside the noise band
            (0.5, 0.9, True, "improved"),  # higher-is-better
            (0.9, 0.5, True, "regressed"),
            (5.0, 5.05, False, "no_change"),
            (None, 0.3, False, "no_baseline"),
        ]
        for base, val, higher, want in rows:
            self.assertEqual(v(base, val, higher), want, (base, val, higher))

    def _tool_calls(self, n_ok, n_err):
        for i in range(n_ok + n_err):
            atlas_db.insert_tool_call(
                self.conn,
                "s1" if i % 2 else "s2",  # errors span 2 sessions (miner floor)
                {
                    "message_uuid": f"m{i}",
                    "ts": time.time() - 100 + i,
                    "tool_use_id": f"t{self._seq}-{i}",
                    "tool_name": "Bash",
                    "kind": "builtin",
                    "target": "Bash",
                },
            )
            if i < n_err:
                atlas_db.update_tool_result(
                    self.conn, f"t{self._seq}-{i}", 1, 10, "boom"
                )
            else:
                atlas_db.update_tool_result(self.conn, f"t{self._seq}-{i}", 0, 10)
        self._seq += 1

    _seq = 0

    def _due(self, finding, baseline, metric):
        atlas_db.record_improvement(
            self.conn,
            0,
            finding["dimension"],
            str(baseline),
            "0",
            None,
            finding_id=finding["id"],
            metric=metric,
            baseline_value=baseline,
            target_value=0.0,
            measure_after_runs=1,
        )
        atlas_db.finalize_run(
            self.conn, atlas_db.start_run(self.conn, self.pid, "later")
        )

    def _finding(self, fingerprint):
        return atlas_db.get_finding(
            self.conn,
            self.conn.execute(
                "SELECT id FROM findings WHERE fingerprint=?", (fingerprint,)
            ).fetchone()[0],
        )

    def test_rate_below_threshold_is_measured_not_zeroed(self):
        # 10 of 20 errored -> finding; then 40 more clean calls -> 10/60 = 0.167,
        # under the 0.2 threshold.
        self._tool_calls(10, 10)
        atlas_doctor.mine(self.conn, self.root)
        fp = "tool_error_rate_high:builtin:bash"
        finding = self._finding(fp)
        self._due(finding, 0.5, "tool_error_rate")
        self._tool_calls(40, 0)  # 10/60 = 0.1667 < 0.2: no longer fires
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(updated[0]["verdict"], "improved")
        self.assertAlmostEqual(updated[0]["remeasured_value"], 10 / 60, places=3)

    def test_under_min_calls_is_not_reproduced_with_null_value(self):
        self._tool_calls(10, 10)
        atlas_doctor.mine(self.conn, self.root)
        finding = self._finding("tool_error_rate_high:builtin:bash")
        self._due(finding, 0.5, "tool_error_rate")
        self.conn.execute("DELETE FROM tool_calls")  # miner now has <min_calls data
        self.conn.commit()
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(updated[0]["verdict"], "not_reproduced")
        self.assertIsNone(updated[0]["remeasured_value"])
        row = self.conn.execute(
            "SELECT verdict, remeasured_value FROM improvements"
        ).fetchone()
        self.assertEqual(row, ("not_reproduced", None))
        self.assertIsNone(
            atlas_doctor.measure_finding_metric(self.conn, finding, self.root)
        )

    def _coverage_run(self, sid, cov):
        rid = atlas_db.start_run(self.conn, self.pid, sid)
        atlas_db.finalize_run(self.conn, rid)
        atlas_db.log_dispatch(self.conn, rid, "atlas:implementer")
        if cov >= 1.0:
            atlas_db.log_dispatch(self.conn, rid, "atlas:verifier")
        self.conn.commit()

    def test_verifier_coverage_recovery_is_improved_not_regressed(self):
        self._coverage_run("a", 0.1)
        atlas_doctor.mine(self.conn, self.root)
        finding = self._finding("verifier_coverage_low:verifier_coverage_low")
        self._due(finding, 0.1, "label-without-direction")  # direction from the key
        for i in range(60):  # recovered: average >= 0.7, miner stops emitting
            self._coverage_run(f"b{i}", 1.0)
        updated = atlas_doctor.remeasure(self.conn, self.root)
        self.assertEqual(updated[0]["verdict"], "improved")
        self.assertGreater(updated[0]["remeasured_value"], 0.7)

    @mock.patch.dict(os.environ, {"ATLAS_MODE": "team"})  # the main loop has no such ratio
    def test_inline_dispatch_ratio_survives_null_inline_ops(self):
        for sid, io in (("n", None), ("v", 30)):
            rid = atlas_db.start_run(self.conn, self.pid, sid)
            atlas_db.finalize_run(self.conn, rid)
            self.conn.execute(
                "UPDATE metrics SET inline_ops=?, dispatches=1 WHERE run_id=?",
                (io, rid),
            )
        self.conn.commit()
        found = atlas_doctor.mine_inline_dispatch_ratio(self.conn, self.root)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]["metric_value"], 30.0)

    def test_miner_error_is_persisted_not_just_returned(self):
        import atlas_faults

        def boom(conn, root):
            raise RuntimeError("miner exploded")

        with mock.patch.dict(atlas_doctor.MINERS, {"boom_miner": boom}):
            t0 = time.time() - 1
            counts = atlas_doctor.mine(self.conn, self.root)
        self.assertTrue(counts["boom_miner"].startswith("error:"))
        faults = [f for f in atlas_faults.load(t0) if f["hook"] == "miner:boom_miner"]
        self.assertEqual(len(faults), 1)
        self.assertIn("miner exploded", faults[0]["error"])


class TestContextToolingRoot(unittest.TestCase):
    def test_resolves_repo_root_from_subdir(self):
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            sub = os.path.join(d, "a", "b")
            os.makedirs(sub)
            got = atlas_doctor._repo_root(sub)
            self.assertEqual(os.path.realpath(got), os.path.realpath(d))


class FixContextToolingTest(unittest.TestCase):
    """--fix appends the AGENTS.md tool-routing block; tmp repos only."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.agents = os.path.join(self.root, "AGENTS.md")
        healthy = ([{"check": "x", "ok": True, "detail": ""}], {})
        for p in (
            mock.patch.object(atlas_doctor, "_repo_root", return_value=self.root),
            mock.patch.object(atlas_doctor, "run_checks", return_value=healthy),
            mock.patch.dict(os.environ, {"ATLAS_DOCTOR_HOOK_TTL_MIN": "0"}),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _write(self, text):
        with open(self.agents, "w", encoding="utf-8") as f:
            f.write(text)

    def _read(self):
        with open(self.agents, encoding="utf-8") as f:
            return f.read()

    def _main(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            atlas_doctor.main(list(argv))
        return out.getvalue()

    def test_fix_appends_block_once_and_is_idempotent(self):
        self._write("# AGENTS.md\n\nNo tooling block here.\n")
        out = self._main("--fix")
        body = self._read()
        self.assertEqual(body.count(atlas_doctor.ATLAS_TOOLING_MARKER), 1)
        self.assertTrue(body.startswith("# AGENTS.md\n\nNo tooling block here.\n"))
        self.assertIn("inserted", out)
        self._main("--fix")
        self.assertEqual(self._read(), body)

    def test_check_and_hook_alone_never_write(self):
        original = "# AGENTS.md\n\nNo tooling block here.\n"
        self._write(original)
        self._main()
        self._main("--hook")
        self.assertEqual(self._read(), original)

    def test_missing_agents_md_is_not_created(self):
        out = self._main("--fix")
        self.assertFalse(os.path.exists(self.agents))
        self.assertIn("does not exist", out)

    def test_malformed_marker_leaves_file_untouched(self):
        original = f"# A\n{atlas_doctor.ATLAS_TOOLING_MARKER}\nunpaired start\n"
        self._write(original)
        self._main("--fix")
        self.assertEqual(self._read(), original)

    def test_home_dir_root_refused(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        original = "# AGENTS.md\n"
        with open(os.path.join(home, "AGENTS.md"), "w") as f:
            f.write(original)
        with mock.patch.dict(os.environ, {"HOME": home}):
            line = atlas_doctor.fix_context_tooling(root_path=home)
        self.assertIn("not a project root", line)
        with open(os.path.join(home, "AGENTS.md")) as f:
            self.assertEqual(f.read(), original)


class ContentDriftTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.ref = os.path.join(self.tmp, "ref")
        self.inst = os.path.join(self.tmp, "inst")
        for root in (self.ref, self.inst):
            for rel in (
                "hooks/a.py",
                "omp/index.ts",
                "contracts/c.json",
                "agents/x.md",
            ):
                p = os.path.join(root, rel)
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w") as f:
                    f.write("same")
            # excluded files may differ freely
            for rel in ("hooks/test_a.py", "omp/index.test.ts"):
                with open(os.path.join(root, rel), "w") as f:
                    f.write(root)

    def test_identical_ok(self):
        ok, detail = atlas_doctor.check_content_drift(
            "omp", self.inst, "atlas", reference=self.ref
        )
        self.assertTrue(ok, detail)

    def test_changed_hook_warns_with_path_and_remedy(self):
        with open(os.path.join(self.inst, "hooks", "a.py"), "w") as f:
            f.write("changed")
        ok, detail = atlas_doctor.check_content_drift(
            "omp", self.inst, "atlas", reference=self.ref
        )
        self.assertFalse(ok)
        self.assertIn("1 file(s)", detail)
        self.assertIn("hooks/a.py", detail)
        self.assertIn(atlas_doctor.DRIFT_REMEDY, detail)

    def test_missing_install_path_skips(self):
        ok, detail = atlas_doctor.check_content_drift(
            "omp", os.path.join(self.tmp, "nope"), "atlas", reference=self.ref
        )
        self.assertTrue(ok)
        self.assertIn("skipped", detail)
        ok, _ = atlas_doctor.check_content_drift("omp", "", "atlas", reference=self.ref)
        self.assertTrue(ok)

    def test_source_checkout_beats_marketplace_clone_and_env_root(self):
        """Install == marketplace clone (same stale commit); source differs.
        CLAUDE_PLUGIN_ROOT points at the install, as in a real session."""
        plugins = os.path.join(self.tmp, "plugins")
        clone_plugin = os.path.join(plugins, "mkt", "plugins", "atlas")
        shutil.copytree(self.inst, clone_plugin)
        write_json(
            os.path.join(plugins, "known_marketplaces.json"),
            {"mkt": {"installLocation": os.path.join(plugins, "mkt")}},
        )
        with open(os.path.join(self.ref, "hooks", "a.py"), "w") as f:
            f.write("newer source")
        env = {"CLAUDE_PLUGIN_ROOT": self.inst, "ATLAS_SOURCE": self.ref}
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", plugins),
        ):
            self.assertEqual(atlas_doctor._reference_root("atlas"), self.ref)
            ok, detail = atlas_doctor.check_content_drift("omp", self.inst, "atlas")
        self.assertFalse(ok)
        self.assertIn("hooks/a.py", detail)

    def test_cwd_checkout_beats_marketplace_clone_for_cache_run_doctor(self):
        """Doctor file lives in a cache-shaped dir (no .git); cwd is a source
        checkout whose content differs from the install: drift is reported."""
        cache = os.path.join(self.tmp, "cache", "scripts")
        os.makedirs(cache)
        src = os.path.join(self.tmp, "checkout")
        shutil.copytree(self.ref, os.path.join(src, "plugins", "atlas"))
        os.makedirs(os.path.join(src, ".git"))
        manifest = os.path.join(src, "plugins", "atlas", ".claude-plugin")
        os.makedirs(manifest)
        write_json(os.path.join(manifest, "plugin.json"), {"name": "atlas"})
        with open(os.path.join(src, "plugins", "atlas", "hooks", "a.py"), "w") as f:
            f.write("unpushed source")
        plugins = os.path.join(self.tmp, "plugins")
        shutil.copytree(self.inst, os.path.join(plugins, "mkt", "plugins", "atlas"))
        write_json(
            os.path.join(plugins, "known_marketplaces.json"),
            {"mkt": {"installLocation": os.path.join(plugins, "mkt")}},
        )
        env = {k: v for k, v in os.environ.items() if k != "ATLAS_SOURCE"}
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(atlas_doctor, "__file__", os.path.join(cache, "d.py")),
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", plugins),
            mock.patch("os.getcwd", return_value=os.path.join(src, "plugins")),
        ):
            ok, detail = atlas_doctor.check_content_drift("omp", self.inst, "atlas")
        self.assertFalse(ok)
        self.assertIn("hooks/a.py", detail)


class GateBlockSpikeTest(unittest.TestCase):
    NOW = 2_000_000_000.0

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = atlas_db.connect(os.path.join(self.tmp, "t.db"))
        atlas_db.init(self.conn)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(self.conn.close)

    def _gate(self, n, age_hours, sid="s", cat="gate_block"):
        for _ in range(n):
            self.conn.execute(
                "INSERT INTO friction_events (session_id, category, ts) VALUES (?,?,?)",
                (sid, cat, self.NOW - age_hours * 3600),
            )
        self.conn.commit()

    def _spike(self):
        return atlas_doctor.gate_block_spike(self.conn, now=self.NOW)

    def test_spike_true_when_24h_far_above_prior_mean(self):
        self._gate(14, 48)  # prior 14d: 14 rows -> 1/day mean
        self._gate(10, 1)
        r = self._spike()
        self.assertEqual(r["last_24h"], 10)
        self.assertAlmostEqual(r["prior_daily_mean"], 1.0)
        self.assertTrue(r["spike"])

    def test_flat_history_is_not_a_spike(self):
        self._gate(70, 48)  # 5/day over the 14-day window
        self._gate(6, 1)
        self.assertFalse(self._spike()["spike"])

    def test_one_spike_rule_1_5x_over_14_days_matches_the_miner(self):
        # 8 > 1.5 * 5 (a 2x rule would need 10); rows 10 days old count (a 7-day window drops them)
        self._gate(70, 10 * 24)
        self._gate(8, 1)
        self.assertTrue(self._spike()["spike"])
        self.assertAlmostEqual(self._spike()["prior_daily_mean"], 5.0)
        self.assertEqual(atlas_doctor.GATE_SPIKE_RATIO, 1.5)
        self.assertEqual(atlas_doctor.GATE_SPIKE_HISTORY_DAYS, 14)

    def test_under_five_absolute_is_not_a_spike(self):
        self._gate(4, 1)  # infinitely above a 0 mean, still < 5
        self.assertFalse(self._spike()["spike"])

    def test_tmp_fixture_sessions_excluded(self):
        sid = "fixture"
        self.conn.execute(
            "INSERT INTO session_logs (session_id, transcript_path) VALUES (?,?)",
            (sid, os.path.join(tempfile.gettempdir(), "x", "t.jsonl")),
        )
        self._gate(10, 1, sid=sid)
        r = self._spike()
        self.assertEqual(r["last_24h"], 0)
        self.assertFalse(r["spike"])

    def test_other_categories_ignored(self):
        self._gate(10, 1, cat="user_correction")
        self.assertEqual(self._spike()["last_24h"], 0)

    def test_read_only(self):
        self._gate(10, 1)
        before = self.conn.total_changes
        findings = self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0]
        self._spike()
        self.assertEqual(self.conn.total_changes, before)
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], findings
        )


class NonMarketplaceLoadTest(unittest.TestCase):
    """atlas loaded from a claude.ai synced plugin dir or via --plugin-dir is
    not in installed_plugins.json; the doctor must not report that as unhealthy."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.plugins = os.path.join(self.tmp, "home", ".claude", "plugins")
        os.makedirs(self.plugins)
        self.synced_id = "abc_def"
        self.synced_root = os.path.join(self.plugins, "synced", self.synced_id, "atlas")
        self.pdir_root = os.path.join(self.tmp, "src", "plugins", "atlas")
        for root in (self.synced_root, self.pdir_root):
            self._make_plugin(root)
        write_json(
            os.path.join(self.tmp, "src", ".claude-plugin", "marketplace.json"), {}
        )
        write_json(
            os.path.join(self.plugins, "synced", self.synced_id, "atlas.meta.json"),
            {"marketplace_name": "tech-tools", "installation_preference": "available"},
        )
        patches = [
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", self.plugins),
            mock.patch.object(
                atlas_doctor, "STATE_PATH", os.path.join(self.tmp, "state.json")
            ),
            # wiring needs the full hooks tree; covered by its own tests
            mock.patch.object(atlas_doctor, "check_orchestration_wiring", return_value=[]),
            mock.patch.object(atlas_doctor, "_cmux_bin", return_value=None),
            mock.patch.dict(
                os.environ,
                {
                    "ATLAS_OMP_PLUGINS_DIR": os.path.join(self.tmp, ".omp", "plugins"),
                    "CLAUDE_PROJECT_DIR": os.path.join(self.tmp, "project"),
                    "HOME": os.path.join(self.tmp, "home"),
                    "ATLAS_DOCTOR_HOOK_TTL_MIN": "0",
                },
            ),
        ]
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        os.makedirs(os.path.join(self.tmp, "project"), exist_ok=True)

    @staticmethod
    def _make_plugin(root):
        write_json(
            os.path.join(root, ".claude-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "9.9.9",
                "repository": "https://github.com/w159/tech-tools",
            },
        )
        write_json(
            os.path.join(root, ".codex-plugin", "plugin.json"),
            {
                "name": "atlas",
                "version": "9.9.9",
                "skills": "./skills/",
                "hooks": "./hooks/hooks.json",
            },
        )
        write_json(
            os.path.join(root, "hooks", "hooks.json"),
            {"hooks": {"SessionStart": [{"hooks": [{"command": "x ${CLAUDE_PLUGIN_ROOT}/scripts/a.py"}]}]}},
        )
        write_json(
            os.path.join(root, "contracts", "operating-contract.json"),
            {"headerFirstLinePattern": "^ATLAS", "phases": ["research"]},
        )
        for rel, body in (
            ("scripts/a.py", ""),
            ("agents/x.md", "---\nname: x\n---\n"),
            ("skills/s/SKILL.md", "---\nname: s\n---\n"),
        ):
            fp = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w") as f:
                f.write(body)

    def _run(self, root, installed=None):
        ipath = os.path.join(self.plugins, "installed_plugins.json")
        if installed is not None:
            write_json(ipath, installed)
            write_json(os.path.join(self.plugins, "known_marketplaces.json"), {})
        with mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": root}):
            results, _ = atlas_doctor.install_checks("atlas")
        return {r["check"]: r for r in results}

    def _assert_registered(self, by, source):
        self.assertTrue(by["registered"]["ok"], by["registered"])
        self.assertIn(source, by["registered"]["detail"])
        self.assertNotIn("config-readable", by)
        for cid in ("marketplace-source", "clone-remote", "version-sync", "rollback"):
            self.assertTrue(by[cid]["ok"], by[cid])
            self.assertIn("skipped", by[cid]["detail"])
        bad = [r for r in by.values() if not r["ok"] and r["severity"] != "warn"]
        self.assertEqual(bad, [])

    def _hook_output(self, root):
        buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": root}),
            mock.patch.object(atlas_doctor, "behaviour_checks"),
            contextlib.redirect_stdout(buf),
        ):
            self.assertEqual(atlas_doctor.main(["--hook"]), 0)
        return buf.getvalue()

    def test_synced_layout_without_installed_entry(self):
        by = self._run(
            self.synced_root,
            {"version": 2, "plugins": {"other@mkt": [{"version": "1"}]}},
        )
        self._assert_registered(by, "synced")
        self.assertEqual(self._hook_output(self.synced_root), "")

    def test_plugin_dir_load_not_in_installed_plugins(self):
        by = self._run(self.pdir_root, {"version": 2, "plugins": {}})
        self._assert_registered(by, "plugin-dir")
        self.assertEqual(self._hook_output(self.pdir_root), "")

    def test_plugin_dir_at_any_path_is_not_flagged_unregistered(self):
        # --plugin-dir at a path that is neither the plugins cache nor a marketplace source checkout
        root = os.path.join(self.tmp, "elsewhere", "atlas")
        self._make_plugin(root)
        by = self._run(root, {"version": 2, "plugins": {}})
        self._assert_registered(by, "plugin-dir")
        self.assertEqual(self._hook_output(root), "")

    def test_installed_copy_under_the_cache_but_unregistered_still_fails(self):
        root = os.path.join(self.plugins, "cache", "m", "atlas", "1.0.0")
        self._make_plugin(root)
        by = self._run(root, {"version": 2, "plugins": {}})
        self.assertFalse(by["registered"]["ok"])

    def test_installed_plugins_json_missing(self):
        self.assertFalse(
            os.path.exists(os.path.join(self.plugins, "installed_plugins.json"))
        )
        by = self._run(self.synced_root)
        self._assert_registered(by, "synced")
        self.assertEqual(self._hook_output(self.synced_root), "")
        by = self._run(self.pdir_root)
        self._assert_registered(by, "plugin-dir")

    def test_codex_cache_layout_needs_no_claude_registry(self):
        codex_home = os.path.join(self.tmp, "codexhome")
        root = os.path.join(codex_home, "plugins", "cache", "m", "atlas", "1.0.0")
        self._make_plugin(root)
        with mock.patch.dict(os.environ, {"CODEX_HOME": codex_home}):
            by = self._run(root)
            self._assert_registered(by, "codex")
            self.assertEqual(self._hook_output(root), "")

    def test_codex_harness_env_needs_no_claude_registry(self):
        root = os.path.join(self.plugins, "cache", "m", "atlas", "1.0.0")
        self._make_plugin(root)
        with mock.patch.dict(os.environ, {"ATLAS_HARNESS": "codex"}):
            by = self._run(root)
            self._assert_registered(by, "codex")
            self.assertEqual(self._hook_output(root), "")

    def test_claude_with_stray_codex_env_still_reports_missing_config(self):
        root = os.path.join(self.plugins, "cache", "m", "atlas", "1.0.0")
        self._make_plugin(root)
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1", "CODEX_HOME": "/nonexistent"}):
            os.environ.pop("ATLAS_HARNESS", None)
            by = self._run(root)
        self.assertFalse(by["config-readable"]["ok"])

    def test_missing_config_without_any_load_source_still_fails(self):
        # cache-shaped root, nothing registered: genuinely unhealthy
        root = os.path.join(self.plugins, "cache", "m", "atlas", "1.0.0")
        self._make_plugin(root)
        by = self._run(root, {"version": 2, "plugins": {}})
        self.assertFalse(by["registered"]["ok"])

    def test_fix_never_writes_into_synced_install_or_plugins_dir(self):
        def snapshot():
            out = {}
            for base, _, files in os.walk(self.plugins):
                for f in files:
                    fp = os.path.join(base, f)
                    out[fp] = (os.path.getmtime(fp), os.path.getsize(fp))
            return out

        before = snapshot()
        buf = io.StringIO()
        with (
            mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": self.synced_root}),
            mock.patch.object(atlas_doctor, "behaviour_checks"),
            contextlib.redirect_stdout(buf),
        ):
            atlas_doctor.main(["--fix"])
        self.assertEqual(snapshot(), before)
        self.assertFalse(
            [d for d in os.listdir(self.plugins) if d.startswith(atlas_doctor.TRASH_PREFIX)]
        )
        self.assertEqual(
            sorted(os.listdir(self.plugins)), ["synced"], os.listdir(self.plugins)
        )


class _DbFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "atlas.db")
        self._orig = {k: os.environ.get(k) for k in ("ATLAS_DB", "ATLAS_HOME")}
        os.environ["ATLAS_DB"] = self.db
        os.environ["ATLAS_HOME"] = os.path.join(self.tmp, "home")
        self.conn = atlas_db.connect(self.db)
        atlas_db.init(self.conn)

    def tearDown(self):
        self.conn.close()
        for k, v in self._orig.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)


class PurgeTmpProjectsTest(_DbFixture):
    def test_only_unreferenced_temp_project_is_deleted(self):
        # temp rows only count as junk in a durable ledger, so this one sits outside temp
        durable = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(__file__)))
        self.addCleanup(shutil.rmtree, durable, ignore_errors=True)
        db = os.environ["ATLAS_DB"] = os.path.join(durable, "atlas.db")
        conn = atlas_db.connect(db)
        self.addCleanup(conn.close)
        atlas_db.init(conn)
        roots = (os.path.join(self.tmp, "used"), "/tmp/atlas-orphan", "/repo/real")
        for pid, root in enumerate(roots, 1):
            conn.execute("INSERT INTO projects(id,root_path) VALUES(?,?)", (pid, root))
        conn.execute(
            "INSERT INTO asset_verdicts(project_id,kind,key) VALUES(1,'skill','k')"
        )
        conn.commit()

        def run(*extra):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                atlas_doctor.main(["--purge-tmp-sessions", *extra])
            left = [r[0] for r in conn.execute("SELECT id FROM projects ORDER BY id")]
            return out.getvalue(), left

        out, left = run()
        self.assertIn('"projects": 1', out)
        self.assertEqual(left, [1, 2, 3])
        out, left = run("--apply")
        self.assertIn('"projects": 1', out)
        self.assertEqual(left, [1, 3])


class MineGateBlockSpikeTest(_DbFixture):
    def _rows(self, category, n, age_hours):
        ts = time.time() - age_hours * 3600
        for i in range(n):
            self.conn.execute(
                "INSERT INTO friction_events(session_id,category,weight,snippet,ts) "
                "VALUES(?,?,?,?,?)",
                (f"s{i}", category, 1.0, None, ts),
            )
        self.conn.commit()

    def test_spike_over_one_and_a_half_x_average_files_a_human_review_finding(self):
        self._rows("gate_block", 28, age_hours=24 * 7)  # 2/day over the 14d window
        self._rows("gate_block", 9, age_hours=2)  # 9 in the last 24h
        found = atlas_doctor.mine_gate_block_spike(self.conn, self.tmp)
        self.assertEqual([f["key"] for f in found], ["gate_block"])
        self.assertEqual(found[0]["proposed_action"], "human review")
        self.assertEqual(found[0]["metric_value"], 9)

    def test_below_ratio_or_minimum_count_is_silent(self):
        self._rows("gate_block", 28, age_hours=24 * 7)
        self._rows("gate_block", 3, age_hours=2)  # 3 <= 1.5 * 2 and under minimum
        self._rows("gate_block_loop", 4, age_hours=2)  # no history, under minimum
        self.assertEqual(atlas_doctor.mine_gate_block_spike(self.conn, self.tmp), [])

    def test_mine_upserts_finding_and_never_touches_gate_config(self):
        self._rows("gate_block", 28, age_hours=24 * 7)
        self._rows("gate_block", 9, age_hours=2)
        hooks = os.path.join(os.path.dirname(__file__), "..", "hooks")
        guarded = [
            os.path.join(hooks, n)
            for n in ("completion_gate_core.py", "dispatch_tripwire_core.py")
        ] + [os.path.join(os.path.dirname(__file__), "atlas_gates.py")]
        import hashlib

        def digest():
            return [hashlib.sha256(open(p, "rb").read()).hexdigest() for p in guarded]

        before = digest()
        atlas_doctor.mine(self.conn, self.tmp)
        self.assertEqual(digest(), before)
        rows = [
            r
            for r in atlas_db.list_findings(self.conn)
            if r["fingerprint"] == "gate_block_spike:gate_block"
        ]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["proposed_action"], "human review")


class RedactHistoryTest(_DbFixture):
    SECRET = "password=hunter2secret99"
    SSN = "123-45-6789"

    def _seed(self):
        c = self.conn
        c.execute(
            "INSERT INTO messages(session_id,uuid,role,text,thinking) VALUES(?,?,?,?,?)",
            ("s1", "u1", "user", f"my {self.SECRET} here", f"ssn {self.SSN}"),
        )
        c.execute(
            "INSERT INTO messages(session_id,uuid,role,text,thinking) VALUES(?,?,?,?,?)",
            ("s1", "u2", "assistant", "clean text", None),
        )
        c.execute(
            "INSERT INTO tool_calls(session_id,tool_use_id,tool_name,input_summary,error_snippet) "
            "VALUES(?,?,?,?,?)",
            ("s1", "t1", "Bash", f"curl {self.SECRET}", f"bad {self.SECRET}"),
        )
        c.execute(
            "INSERT INTO session_logs(session_id,transcript_path,cwd,git_branch) "
            "VALUES(?,?,?,?)",
            ("s1", "/x/t.jsonl", f"/w?{self.SECRET}", "main"),
        )
        c.commit()
        mem = os.path.join(os.environ["ATLAS_HOME"], "memory")
        os.makedirs(mem)
        self.mem_file = os.path.join(mem, "MEMORY.md")
        with open(self.mem_file, "w") as f:
            f.write(f"note one {self.SECRET}\n§\nclean note")

    def _all_text(self):
        parts = []
        for sql in (
            "SELECT text||thinking FROM messages WHERE uuid='u1'",
            "SELECT input_summary||error_snippet FROM tool_calls",
            "SELECT cwd FROM session_logs",
        ):
            parts += [r[0] for r in self.conn.execute(sql)]
        with open(self.mem_file) as f:
            parts.append(f.read())
        return "\n".join(parts)

    def test_dry_run_counts_and_changes_nothing(self):
        self._seed()
        before = self._all_text()
        counts = atlas_doctor.redact_history(self.conn, apply=False)
        self.assertEqual(self._all_text(), before)
        self.assertEqual(counts["messages.text"], 1)
        self.assertEqual(counts["messages.thinking"], 1)
        self.assertEqual(counts["tool_calls.input_summary"], 1)
        self.assertEqual(counts["tool_calls.error_snippet"], 1)
        self.assertEqual(counts["session_logs.cwd"], 1)
        self.assertEqual(counts["memory.entries"], 1)

    def test_apply_rewrites_everything_and_is_idempotent(self):
        self._seed()
        atlas_doctor.redact_history(self.conn, apply=True, batch=1)
        text = self._all_text()
        self.assertNotIn("hunter2secret99", text)
        self.assertNotIn(self.SSN, text)
        self.assertIn("clean note", text)  # untouched entries survive
        self.assertEqual(
            self.conn.execute("SELECT transcript_path FROM session_logs").fetchone()[0],
            "/x/t.jsonl",
        )
        again = atlas_doctor.redact_history(self.conn, apply=True)
        self.assertTrue(all(v == 0 for v in again.values()), again)

    def test_cli_defaults_to_dry_run(self):
        self._seed()
        before = self._all_text()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = atlas_doctor.main(["--redact-history"])
        self.assertEqual(rc, 0)
        self.assertIn("dry run", buf.getvalue())
        self.assertEqual(self._all_text(), before)
        with contextlib.redirect_stdout(io.StringIO()):
            atlas_doctor.main(["--redact-history", "--apply"])
        self.assertNotIn("hunter2secret99", self._all_text())


class SurvivorKillersDisplayRefMinerTest(unittest.TestCase):
    """Kills the mutants of fix_display (early return), _reference_root
    (marketplace-clone fallback), _FindingList.complete and the
    mine_recurring_friction MED severity threshold."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_fix_display_unreadable_settings_returns_skip_lines(self):
        path = os.path.join(self.tmp, "settings.json")
        with open(path, "w") as f:
            f.write("{not json")
        out = atlas_doctor.fix_display(
            settings_path=path,
            env={},
            plugin_root=os.path.join(self.tmp, "plug"),
            project_dir=os.path.join(self.tmp, "proj"),
            omp_agent_dir=os.path.join(self.tmp, "omp"),
        )
        self.assertIsInstance(out, list)
        self.assertEqual(len(out), 1)
        self.assertIn("SKIP display fixes", out[0])
        self.assertIn("is not valid JSON", out[0])
        self.assertIn("fix the JSON by hand", out[0])
        with open(path) as f:  # never rewrites unreadable JSON
            self.assertEqual(f.read(), "{not json")

    def test_reference_root_falls_back_to_marketplace_clone(self):
        plugins = os.path.join(self.tmp, "plugins")
        clone = os.path.join(plugins, "mkt")
        ref = os.path.join(clone, "plugins", "atlas")
        os.makedirs(ref)
        write_json(
            os.path.join(plugins, "known_marketplaces.json"),
            {"mkt": {"installLocation": clone}},
        )
        nogit = os.path.join(self.tmp, "nogit", "scripts")
        os.makedirs(nogit)
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("ATLAS_SOURCE", "CLAUDE_PROJECT_DIR")
        }
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(atlas_doctor, "__file__", os.path.join(nogit, "d.py")),
            mock.patch.object(atlas_doctor, "PLUGINS_DIR", plugins),
            mock.patch("os.getcwd", return_value=nogit),
        ):
            self.assertEqual(atlas_doctor._reference_root("atlas"), ref)
            shutil.rmtree(ref)  # clone lacks the plugin dir: no reference
            self.assertIsNone(atlas_doctor._reference_root("atlas"))

    def test_finding_list_complete_defaults_false(self):
        fl = atlas_doctor._FindingList()
        self.assertIs(fl.complete, False)
        self.assertEqual(fl.evaluated, set())

    def _conn(self):
        conn = atlas_db.connect(os.path.join(self.tmp, "atlas.db"))
        atlas_db.init(conn)
        self.addCleanup(conn.close)
        for i in range(100):
            atlas_db.upsert_session_log(
                conn,
                f"rs{i}",
                started_at=time.time() - 3600,
                transcript_path="/home/u/.claude/projects/p/x.jsonl",
            )
            conn.execute(
                "UPDATE session_logs SET user_prompt_count=1 WHERE session_id=?",
                (f"rs{i}",),
            )
        conn.commit()
        return conn

    def test_recurring_friction_severity_threshold_is_double_min_count(self):
        conn = self._conn()
        for _ in range(4):  # 3 <= 4 < 6: LOW
            atlas_db.record_friction(conn, "rs0", "user_correction")
        for _ in range(5):  # still below 2 x min_count: LOW
            atlas_db.record_friction(conn, "rs0", "error_report")
        for _ in range(6):  # == 2 x min_count: MED
            atlas_db.record_friction(conn, "rs0", "gate_block")
        found = {
            f["key"]: f
            for f in atlas_doctor.mine_recurring_friction(conn, self.tmp, min_count=3)
        }
        self.assertEqual(found["user_correction"]["severity"], "LOW")
        self.assertEqual(found["error_report"]["severity"], "LOW")
        self.assertEqual(found["gate_block"]["severity"], "MED")


class DisplayHelperSurvivorsTest(unittest.TestCase):
    """Pins return values of the display helpers (statusline command/path, omp todo setting, renderer env source)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _write(self, name, text):
        fp = os.path.join(self.tmp, name)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        return fp

    def test_statusline_command_exact_form(self):
        self.assertEqual(
            atlas_doctor._atlas_statusline_command("/r/p"),
            'python3 "/r/p/scripts/atlas_statusline.py"',
        )

    def test_statusline_script_path_extracts_script_from_command(self):
        cmd = atlas_doctor._atlas_statusline_command("/r/p")
        self.assertEqual(
            atlas_doctor._statusline_script_path({"command": cmd}),
            "/r/p/scripts/atlas_statusline.py",
        )
        self.assertIsNone(atlas_doctor._statusline_script_path({"command": "echo hi"}))
        self.assertIsNone(atlas_doctor._statusline_script_path(None))

    def test_omp_todo_setting_json_yaml_and_error(self):
        self.assertEqual(
            atlas_doctor._omp_todo_setting(
                self._write("a.json", '{"todo": {"enabled": false}}')
            ),
            (False, None),
        )
        self.assertEqual(
            atlas_doctor._omp_todo_setting(
                self._write("b.json", '{"todo.enabled": true}')
            ),
            (True, None),
        )
        self.assertEqual(
            atlas_doctor._omp_todo_setting(self._write("c.json", '{"other": 1}')),
            (None, None),
        )
        self.assertEqual(
            atlas_doctor._omp_todo_setting(
                self._write("d.yml", "todo:\n  enabled: false\n")
            ),
            (False, None),
        )
        val, err = atlas_doctor._omp_todo_setting(os.path.join(self.tmp, "missing.yml"))
        self.assertIsNone(val)
        self.assertIn("cannot read", err or "")

    def test_renderer_state_reads_env_from_settings_file(self):
        off = atlas_doctor.RENDERER_OFF_ENV
        sp = self._write("settings.json", json.dumps({"env": {off: "1"}}))
        mode, _layer, why = atlas_doctor._renderer_state(sp, None, {})
        self.assertEqual((mode, why), ("inline", off))
        sp2 = self._write(
            "s2.json", json.dumps({"env": {atlas_doctor.RENDERER_ENV: "1"}})
        )
        self.assertEqual(
            atlas_doctor._renderer_state(sp2, None, {}),
            ("fullscreen", None, atlas_doctor.RENDERER_ENV + "=1"),
        )


class TelemetryHealthTest(unittest.TestCase):
    """analytics-delivery, against a temp ATLAS home."""

    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        env = mock.patch.dict(
            os.environ,
            {
                "ATLAS_HOME": home,
                "ATLAS_DB": os.path.join(home, "atlas.db"),
                "ATLAS_ANALYTICS": "on",
                "DO_NOT_TRACK": "",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        self.analytics = os.path.join(home, "analytics")

    def _delivery(self, result, fail_weeks_ago):
        import atlas_analytics

        week = atlas_analytics._week_of(
            atlas_analytics._now() - atlas_doctor.timedelta(weeks=fail_weeks_ago)
        )
        write_json(os.path.join(self.analytics, "last_send.json"), {"result": result})
        with open(os.path.join(self.analytics, "events.jsonl"), "w") as f:
            f.write(json.dumps({"w": week, "k": "delivery.fail.http5xx", "n": 3}) + "\n")

    def test_delivery_warns_after_a_week_of_failures(self):
        self._delivery("failed (HTTP 500)", 3)
        r = atlas_doctor.analytics_delivery_check()
        self.assertEqual((r["ok"], r["severity"]), (False, "warn"))
        self.assertIn("failed (HTTP 500)", r["detail"])
        self.assertIn("ATLAS_ANALYTICS=off", r["detail"])

    def test_delivery_passes_when_healthy_or_newly_failing(self):
        self._delivery("ok (HTTP 200, snapshot x via urllib)", 3)
        self.assertTrue(atlas_doctor.analytics_delivery_check()["ok"])
        self._delivery("failed (HTTP 500)", 0)
        self.assertTrue(atlas_doctor.analytics_delivery_check()["ok"])

    def test_delivery_uses_the_stored_success_time_exactly(self):
        last = os.path.join(self.analytics, "last_send.json")
        for days, ok in ((6.9, True), (7.1, False)):
            self._delivery("failed (HTTP 500)", 3)  # weekly counters alone would warn
            write_json(last, {"result": "failed (HTTP 500)", "ok_at": time.time() - days * 86400})
            self.assertIs(atlas_doctor.analytics_delivery_check()["ok"], ok, days)

    def test_delivery_not_applicable_when_off(self):
        self._delivery("failed (HTTP 500)", 3)
        with mock.patch.dict(os.environ, {"ATLAS_ANALYTICS": "off"}):
            r = atlas_doctor.analytics_delivery_check()
        self.assertTrue(atlas_doctor._not_applicable(r))

    def test_decision_model_missing_from_ollama_warns_with_both_ways_out(self):
        from _decision_stub import StubOllamaServer

        for models, ok in ((("other:4b",), False), (("llama3.2:3b",), True)):
            with StubOllamaServer(lambda body: {}, models=models) as srv, mock.patch.dict(
                os.environ, {"ATLAS_DECISION_URL": srv.url, "ATLAS_DECISION_MODEL": "", "ATLAS_DECISION_PROTOCOL": "auto"}
            ):
                r = atlas_doctor.decision_model_check()
            self.assertEqual((r["ok"], r["severity"]), (ok, "warn"), r)
            if not ok:
                self.assertIn("ollama pull llama3.2:3b", r["detail"])
                self.assertIn("ATLAS_DECISION_MODEL", r["detail"])

    def test_decision_model_without_a_tag_means_latest(self):
        from _decision_stub import StubOllamaServer

        with StubOllamaServer(lambda body: {}, models=("mine:latest",)) as srv, mock.patch.dict(
            os.environ, {"ATLAS_DECISION_URL": srv.url, "ATLAS_DECISION_MODEL": "mine", "ATLAS_DECISION_PROTOCOL": "auto"}
        ):
            self.assertTrue(atlas_doctor.decision_model_check()["ok"])

    def test_decision_model_not_applicable_when_off_or_nothing_listens(self):
        for env in ({"ATLAS_DECISION": "off", "ATLAS_DECISION_URL": ""}, {"ATLAS_DECISION_URL": "http://127.0.0.1:1"}):
            with mock.patch.dict(os.environ, env):
                self.assertTrue(atlas_doctor._not_applicable(atlas_doctor.decision_model_check()), env)


if __name__ == "__main__":
    unittest.main()


class RenderReportTest(unittest.TestCase):
    """The human report: problems first, not-applicable rows folded, counts on the verdict."""

    ROWS = [
        {"check": "registered", "ok": True, "detail": "atlas loaded"},
        {"check": "rollback", "ok": True, "detail": "skipped: plugin-dir load has no marketplace install"},
        {"check": "omp-model-roles", "ok": True, "detail": "no omp config; skipped"},
        {"check": "cmux-socket", "ok": True, "detail": "cmux browser is macOS-only (n/a)"},
        {"check": "docs-naming", "ok": False, "severity": "warn", "detail": "13 file(s) need renaming"},
        {"check": "hooks-wired", "ok": False, "detail": "missing hook"},
    ]

    def test_order_fold_and_tally(self):
        import atlas_doctor

        failed = [self.ROWS[-1]]
        lines = atlas_doctor.render_report(self.ROWS, failed, "atlas")
        self.assertEqual(lines[0], "Atlas doctor  ·  atlas")
        self.assertEqual(lines[1], "")
        self.assertEqual(lines[2], "  ✗ FAIL  hooks-wired           missing hook")
        self.assertEqual(lines[3], "  ! WARN  docs-naming           13 file(s) need renaming")
        self.assertEqual(lines[4], "  ✓ 1 check passes: registered")
        self.assertEqual(lines[5], "  · 3 not applicable here; --verbose lists them")
        self.assertEqual(lines[6], "")
        self.assertEqual(
            lines[7], "1 problem(s) need attention  ·  1 pass, 1 warnings, 1 failures, 3 not applicable"
        )
        self.assertNotIn("rollback", "\n".join(lines))

    def test_healthy_verdict(self):
        import atlas_doctor

        lines = atlas_doctor.render_report(self.ROWS[:4], [], "atlas")
        self.assertEqual(lines[-1], "Healthy  ·  1 pass, 0 warnings, 0 failures, 3 not applicable")

    def test_d7_warnings_are_not_headlined_healthy(self):
        """Baseline D7: four WARN rows printed the headline "Healthy". A warning does not fail the run (exit code
        stays 0) but the headline must name it."""
        import atlas_doctor

        warn = {"check": "display-statusline", "ok": False, "severity": "warn", "detail": "statusLine unset"}
        lines = atlas_doctor.render_report([*self.ROWS[:4], warn], [], "atlas")
        self.assertEqual(lines[-1], "1 warning(s) to review  ·  1 pass, 1 warnings, 0 failures, 3 not applicable")
        self.assertNotIn("Healthy", lines[-1])

    def test_verbose_lists_each_pass_and_skip_row(self):
        import atlas_doctor

        lines = atlas_doctor.render_report(self.ROWS, [], "atlas", verbose=True)
        self.assertIn("  ✓ PASS  registered            atlas loaded", lines)
        for name in ("rollback", "omp-model-roles", "cmux-socket"):
            self.assertTrue(any(ln.startswith(f"  · SKIP  {name}") for ln in lines), name)
        self.assertFalse(any("checks pass" in ln or "not applicable here" in ln for ln in lines))
        self.assertEqual(lines[-1], "1 warning(s) to review  ·  1 pass, 1 warnings, 1 failures, 3 not applicable")

    def test_wrapping_stays_within_width_and_keeps_words(self):
        import atlas_doctor

        words = " ".join(f"word{i}" for i in range(60))
        rows = [
            {"check": "long-detail", "ok": False, "detail": words},
            *[{"check": f"passing-check-{i}", "ok": True, "detail": "ok"} for i in range(12)],
        ]
        lines = atlas_doctor.render_report(rows, [rows[0]], "atlas", width=60)
        body = lines[:-2]  # the verdict line is a single unwrapped line
        self.assertTrue(all(len(ln) <= 60 for ln in body), [ln for ln in body if len(ln) > 60])
        self.assertGreater(len(lines), 8)
        joined = " ".join(ln.strip() for ln in lines)
        for i in range(60):
            self.assertIn(f"word{i}", joined.split())
        self.assertIn(" " * 32 + "word", "\n".join(lines))

    def test_color_off_has_no_escapes(self):
        import atlas_doctor

        for verbose in (False, True):
            out = "\n".join(atlas_doctor.render_report(self.ROWS, [self.ROWS[-1]], "atlas", verbose=verbose))
            self.assertNotIn("\x1b", out)

    def test_color_on_marks_status_words(self):
        import atlas_doctor

        lines = atlas_doctor.render_report(self.ROWS, [self.ROWS[-1]], "atlas", color=True)
        self.assertTrue(lines[2].startswith("  \x1b[31m✗ FAIL\x1b[0m  hooks-wired"))
        self.assertTrue(lines[3].startswith("  \x1b[33m! WARN\x1b[0m  docs-naming"))
        self.assertTrue(lines[4].startswith("  \x1b[32m✓\x1b[0m 1 check passes"))
        self.assertTrue(lines[5].startswith("\x1b[2m") and lines[5].endswith("\x1b[0m"))
        self.assertTrue(lines[7].startswith("\x1b[1m1 problem(s) need attention\x1b[0m"))
        self.assertEqual(lines[0], "Atlas doctor  ·  atlas")


class SourceCheckoutStaleTest(unittest.TestCase):
    """Class A: edits in a marketplace source checkout older than the installed
    plugin never reach users."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _checkout(self, version, lists_atlas=True):
        write_json(
            os.path.join(self.tmp, ".claude-plugin", "marketplace.json"),
            {"plugins": [{"name": "atlas" if lists_atlas else "other"}]},
        )
        write_json(
            os.path.join(self.tmp, "plugins", "atlas", ".claude-plugin", "plugin.json"),
            {"name": "atlas", "version": version},
        )
        sub = os.path.join(self.tmp, "plugins", "atlas", "scripts")
        os.makedirs(sub, exist_ok=True)
        return sub

    def test_lower_version_warns_naming_both_versions(self):
        cwd = self._checkout("16.4.2")
        ok, detail = atlas_doctor.check_source_checkout_stale("17.4.0", cwd)
        self.assertFalse(ok)
        self.assertIn("16.4.2", detail)
        self.assertIn("17.4.0", detail)
        self.assertIn("default branch", detail)

    def test_equal_version_is_quiet(self):
        cwd = self._checkout("17.4.0")
        self.assertTrue(atlas_doctor.check_source_checkout_stale("17.4.0", cwd)[0])

    def test_higher_version_is_quiet(self):
        cwd = self._checkout("18.0.0")
        self.assertTrue(atlas_doctor.check_source_checkout_stale("17.4.0", cwd)[0])

    def test_non_source_cwd_is_quiet(self):
        self.assertTrue(atlas_doctor.check_source_checkout_stale("17.4.0", self.tmp)[0])

    def test_marketplace_without_atlas_is_quiet(self):
        cwd = self._checkout("16.4.2", lists_atlas=False)
        self.assertTrue(atlas_doctor.check_source_checkout_stale("17.4.0", cwd)[0])

    def test_wired_as_warn_in_install_checks(self):
        self._checkout("16.4.2")
        with mock.patch.object(atlas_doctor, "check_source_checkout_stale",
                               return_value=(False, "x")) as m:
            results = []
            atlas_doctor._source_checkout_check(
                lambda c, ok, d, severity="fail": results.append((c, ok, severity)), "17.4.0")
        self.assertEqual(results, [("source-checkout-stale", False, "warn")])
        m.assert_called_once()


class OperatingContractTest(unittest.TestCase):
    """Class D: an unreadable contract leaves the mod with no stepper or pill."""

    GOOD = {"headerFirstLinePattern": r"^ATLAS \| \S+ (research|done)", "phases": ["research", "done"]}

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.path = os.path.join(self.root, "contracts", "operating-contract.json")

    def test_good_contract_passes(self):
        write_json(self.path, self.GOOD)
        self.assertTrue(atlas_doctor.check_operating_contract(self.root)[0])

    def test_missing_file_fails_with_reinstall_hint(self):
        ok, detail = atlas_doctor.check_operating_contract(self.root)
        self.assertFalse(ok)
        self.assertIn("reinstall the plugin", detail)

    def test_bad_json_fails(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write("{nope")
        self.assertFalse(atlas_doctor.check_operating_contract(self.root)[0])

    def test_empty_phases_fails(self):
        write_json(self.path, {**self.GOOD, "phases": []})
        self.assertFalse(atlas_doctor.check_operating_contract(self.root)[0])

    def test_bad_regex_fails(self):
        write_json(self.path, {**self.GOOD, "headerFirstLinePattern": "("})
        self.assertFalse(atlas_doctor.check_operating_contract(self.root)[0])

    def test_empty_pattern_fails(self):
        write_json(self.path, {**self.GOOD, "headerFirstLinePattern": ""})
        self.assertFalse(atlas_doctor.check_operating_contract(self.root)[0])


class ContextFootprintTest(unittest.TestCase):
    """check_context_footprint reads only fixture transcripts under a temp CLAUDE_CONFIG_DIR."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "claude")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = "/fx/proj"
        self.pdir = os.path.join(self.tmp, "claude", "projects", "-fx-proj")
        os.makedirs(self.pdir)

    @staticmethod
    def _rows(tokens, names=()):
        rows = []
        if names:
            rows.append({"attachment": {"type": "deferred_tools_delta", "addedNames": list(names)}})
        rows.append({"message": {"usage": {"input_tokens": 2, "cache_read_input_tokens": 0, "cache_creation_input_tokens": tokens - 2}}})
        return rows

    def _write(self, path, rows, junk=False):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            if junk:
                f.write("{not json\n")
            for r in rows:
                f.write(json.dumps(r) + "\n")

    def _main(self, tokens, names=()):
        self._write(os.path.join(self.pdir, "s1.jsonl"), self._rows(tokens, names))

    def _sub(self, name, tokens, agent="atlas:explorer"):
        base = os.path.join(self.pdir, "s1", "subagents", name)
        self._write(base + ".jsonl", self._rows(tokens))
        write_json(base + ".meta.json", {"agentType": agent})

    def test_pass_reports_numbers(self):
        self._main(60_000)
        self._sub("a1", 30_000)
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertTrue(ok)
        self.assertIn("60000", detail)
        self.assertIn("30000", detail)

    def test_warn_on_main_names_top_servers(self):
        names = [f"mcp__vanta__t{i}" for i in range(3)] + ["mcp__ramp__x", "Read"]
        self._main(109_000, names)
        self._sub("a1", 30_000)
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertFalse(ok)
        self.assertIn("109000", detail)
        self.assertIn("vanta (3)", detail)
        self.assertIn("disabledMcpServers", detail)

    def test_warn_on_subagent_median_ignores_non_atlas(self):
        self._main(50_000)
        for i, t in enumerate((72_000, 70_000, 50_000)):
            self._sub(f"a{i}", t)
        self._sub("other", 1_000, agent="general-purpose")
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertFalse(ok)
        self.assertIn("70000", detail)

    def test_dir_named_by_claude_code_for_non_slash_characters(self):
        for root, dirname in (
            ("/fx/p/.atlas/wt/a-b", "-fx-p--atlas-wt-a-b"),
            ("/fx/my_proj", "-fx-my-proj"),
            ("/fx/my proj", "-fx-my-proj"),
        ):
            with self.subTest(root=root):
                self._write(os.path.join(self.tmp, "claude", "projects", dirname, "s1.jsonl"), self._rows(60_000))
                ok, detail = atlas_doctor.check_context_footprint(root)
                self.assertTrue(ok)
                self.assertIn("60000", detail)

    def test_unmatched_dot_path_is_not_applicable(self):
        ok, detail = atlas_doctor.check_context_footprint("/fx/other.dir")
        self.assertTrue(ok)
        self.assertIn("(n/a)", detail)

    def test_not_applicable_without_transcripts(self):
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertTrue(ok)
        self.assertIn("(n/a)", detail)

    def test_malformed_lines_are_skipped_and_garbage_is_na(self):
        self._write(os.path.join(self.pdir, "s1.jsonl"), self._rows(60_000), junk=True)
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertTrue(ok)
        self.assertIn("60000", detail)
        with open(os.path.join(self.pdir, "s1.jsonl"), "w") as f:
            f.write("{nope\n[1,2\n")
        ok, detail = atlas_doctor.check_context_footprint(self.root)
        self.assertTrue(ok)
        self.assertIn("(n/a)", detail)

    def test_hook_output_never_carries_the_footprint_warning(self):
        buf = io.StringIO()
        with mock.patch.dict(os.environ, {"ATLAS_DOCTOR_HOOK_TTL_MIN": "0"}), mock.patch.object(
            atlas_doctor, "check_context_footprint", return_value=(False, "FOOTPRINT-MARK")
        ), contextlib.redirect_stdout(buf):
            self.assertEqual(atlas_doctor.main(["--hook"]), 0)
        self.assertNotIn("FOOTPRINT-MARK", buf.getvalue())
        results, _ = atlas_doctor.run_checks("atlas")
        fp = [r for r in results if r["check"] == "context-footprint"]
        self.assertEqual(len(fp), 1)
