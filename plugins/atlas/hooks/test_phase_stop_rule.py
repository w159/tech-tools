"""Stage S3 (docs/plans/2026-12-21_phase-gates.md section 4G): Stop rule (x),
header ahead of ledger. Written before the product code: every test here fails
until scripts/atlas_phase.py (S1) and the (x) rule in completion_gate_core.py (S3) exist.

Check node: StopRuleX::test_header_implement_with_ledger_at_test_blocks
"""

import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import test_completion_gate as tcg  # noqa: E402  (reuse its compliant-run fixture)

CMD = "python3 -m pytest -q x/test_a.py::T::t"


def _hdr(glyph, phase):
    return f"ATLAS | {glyph} {phase} | state"


IMPLEMENT = _hdr("\U0001f527", "implement")
TEST = _hdr("\U0001f9ea", "test")
VERIFY = _hdr("\u2705", "verify")
DONE = _hdr("\U0001f3c1", "done")
RESEARCH = _hdr("\U0001f50d", "research")
BLOCKED = _hdr("\u26d4", "blocked")


class StopRuleX(unittest.TestCase):
    """The base fixture is ContractVisibilityTest's compliant run: with no ledger
    every header below passes, so any block here is rule (x) alone."""

    SID_A = tcg.ContractVisibilityTest.SID_A
    SID_B = tcg.ContractVisibilityTest.SID_B
    OK = tcg.ContractVisibilityTest.OK
    def setUp(self):
        tcg.ContractVisibilityTest.setUp(self)
        # The seen-marker lives under the process-wide test ATLAS_HOME and outlives each
        # test's tmp root: a marker left by an earlier test would turn "absent" into "lost".
        self.addCleanup(self._drop_seen)
        self._drop_seen()

    def _drop_seen(self):
        import atlas_phase

        for sid in (self.SID_A, self.SID_B):
            try:
                os.remove(atlas_phase._seen_path(sid))
            except OSError:
                pass

    tearDown = tcg.ContractVisibilityTest.tearDown
    prepare_run = tcg.ContractVisibilityTest.prepare_run
    gate = tcg.ContractVisibilityTest.gate

    def say(self, text=None, idle=False, **extra):
        """By default the reply asks for a decision, so the idle-turn rule (z) stays out of rule (x) tests."""
        if text is not None and not idle:
            text += "\nDECISION NEEDED: pick one"
        return tcg.ContractVisibilityTest.say(self, text, **extra)

    _gave_up = tcg.ContractVisibilityTest._gave_up

    # -- ledger fixture: only the section 3 library names -----------------------

    def _ledger(self, phase, display=None):
        """Write a ledger at `phase` for SID_A, then let the library sign it."""
        import atlas_phase

        atlas_phase.hook_init(self.tmp, self.SID_A, "implement", "high")

        def place(d):  # ruling 11.2: build through hook_init + update, never a raw file
            d["phase"] = phase
            d["display"] = display or phase
            d["check"] = {"cmd": CMD, "key": "k", "raw": CMD, "red": None, "green": None}
            return d

        atlas_phase.update(self.tmp, self.SID_A, place)  # re-signs
        path = atlas_phase.ledger_path(self.tmp, self.SID_A)
        self.assertTrue(atlas_phase.verify_sig(atlas_phase.load(self.tmp, self.SID_A)))
        return path

    def _forget_changelog(self):
        """The fixture run wrote app.py and docs/CHANGELOG.md; drop the second write."""
        c = tcg.atlas_db.connect(self.env["ATLAS_DB"])
        c.execute("DELETE FROM events WHERE path LIKE '%CHANGELOG.md'")
        c.commit()
        c.close()

    def _reason(self, out):
        self.assertIn('"decision": "block"', out)
        return json.loads(out)["reason"]

    # -- block ----------------------------------------------------------------

    def test_header_implement_with_ledger_at_test_blocks(self):
        self._ledger("test")
        reason = self._reason(self.say(IMPLEMENT, idle=True))
        self.assertIn("(x)", reason)
        self.assertIn("header says `implement`", reason)
        self.assertIn("phase ledger is at `test`", reason)
        self.assertIn("a red run of the named check", reason)  # the missing artifact
        self.assertIn(CMD, reason)  # the command that supplies it
        self.assertIn("Correct the header to `test`", reason)

    def test_a_header_phase_that_is_not_on_the_class_path_blocks(self):
        import atlas_phase

        atlas_phase.hook_init(self.tmp, self.SID_A, "audit", "low")  # path: research, done
        reason = self._reason(self.say(IMPLEMENT, idle=True))
        self.assertIn("(x)", reason)
        self.assertIn("ledger is at `research`", reason)

    def test_the_command_that_supplies_it_is_not_cut(self):
        """At verify the fix is a script path longer than 80 characters: a cut path cannot be run."""
        self._ledger("verify")
        reason = self._reason(self.say(DONE))
        self.assertIn('atlas_finding.py"', reason)

    def test_header_done_with_ledger_at_validate_blocks(self):
        self._ledger("validate")
        reason = self._reason(self.say(DONE))
        self.assertIn("(x)", reason)
        self.assertIn("ledger is at `validate`", reason)
        self.assertIn("owner approval", reason)

    def test_docs_ledger_displays_as_verify(self):
        self._ledger("docs", display="verify")
        self.assertEqual(self.say(VERIFY), "")  # header verify == display verify

    def test_done_at_docs_is_judged_by_the_other_stop_rules_alone(self):
        """docs -> done has no ledger artifact (rules a to w judge it), so (x) does not ask for an `advance` call."""
        import atlas_phase

        self._ledger("docs", display="docs")
        self.assertEqual(self.say(VERIFY), "")
        self.assertNotIn('"decision": "block"', self.say(DONE))  # the fixture run is compliant
        self.assertEqual("done", atlas_phase.load(self.tmp, self.SID_A)["phase"])

    def test_done_at_docs_still_blocks_on_a_missing_changelog_entry(self):
        self._ledger("docs")
        self._forget_changelog()
        self.assertIn("(f)", self._reason(self.say(DONE)))

    def test_done_before_verify_names_the_missing_changelog_entry_too(self):
        self._ledger("verify")
        self._forget_changelog()
        reason = self._reason(self.say(DONE))
        self.assertIn("(x)", reason)
        self.assertIn("docs/CHANGELOG.md", reason)

    def test_emptied_ledger_gives_the_tamper_block(self):
        path = self._ledger("test")
        open(path, "w").close()
        self.assertIn("signature does not verify", self._reason(self.say(RESEARCH)))

    def test_deleted_ledger_is_treated_as_research(self):
        path = self._ledger("test")
        os.remove(path)  # the seen-marker stays: the session was gated
        reason = self._reason(self.say(IMPLEMENT, idle=True))
        self.assertIn("(x)", reason)
        self.assertIn("ledger is at `research`", reason)
        self.assertEqual(self.say(RESEARCH), "")

    # -- pass -----------------------------------------------------------------

    def test_header_equal_to_ledger_passes(self):
        self._ledger("test")
        self.assertEqual(self.say(TEST), "")

    def test_header_behind_ledger_passes(self):
        self._ledger("implement")
        self.assertEqual(self.say(RESEARCH), "")
        self.assertEqual(self.say(TEST), "")

    def test_blocked_header_is_exempt(self):
        self._ledger("research")
        self.assertEqual(self.say(BLOCKED), "")

    def test_no_ledger_passes(self):
        import atlas_phase

        self.assertFalse(
            os.path.exists(atlas_phase.ledger_path(self.tmp, self.SID_A))
        )
        self.assertEqual(self.say(IMPLEMENT), "")

    def test_off_switch_passes(self):
        self._ledger("test")
        self.env = dict(self.env, ATLAS_PHASE_GATE="off")
        self.assertEqual(self.say(IMPLEMENT), "")

    # -- tamper ---------------------------------------------------------------

    def test_invalid_signature_gives_the_tamper_block(self):
        path = self._ledger("test")
        with open(path) as f:
            doc = json.load(f)
        doc["phase"] = doc["display"] = "implement"  # hand edit, sig untouched
        with open(path, "w") as f:
            json.dump(doc, f)
        # even a header that matches the (forged) ledger is blocked
        reason = self._reason(self.say(IMPLEMENT))
        self.assertIn("(x)", reason)
        self.assertIn("phase ledger signature does not verify", reason)
        self.assertIn("owner must reset it", reason)

    def test_invalid_signature_blocks_even_a_behind_header(self):
        path = self._ledger("test")
        with open(path) as f:
            doc = json.load(f)
        doc["sig"] = "0" * 64
        with open(path, "w") as f:
            json.dump(doc, f)
        reason = self._reason(self.say(RESEARCH))
        self.assertIn("signature does not verify", reason)

    # -- loop cap (same as rule r: ATLAS_GATE_BLOCK_LOOP, default 3) -------------

    def test_loop_cap_matches_rule_r(self):
        self._ledger("test")
        for _ in range(3):  # BLOCK_LOOP_LIMIT default
            self.assertIn("(x)", self._reason(self.say(IMPLEMENT, idle=True)))
        self._gave_up(self.say(IMPLEMENT, idle=True))

    def test_loop_cap_follows_atlas_gate_block_loop(self):
        self._ledger("test")
        self.env = dict(self.env, ATLAS_GATE_BLOCK_LOOP="1")
        self.assertIn("(x)", self._reason(self.say(IMPLEMENT, idle=True)))
        self._gave_up(self.say(IMPLEMENT, idle=True, stop_hook_active=True))

    def test_corrected_header_after_block_passes(self):
        self._ledger("test")
        self.assertIn("(x)", self._reason(self.say(IMPLEMENT, idle=True)))
        self.assertEqual(self.say(TEST, stop_hook_active=True), "")


class StopRuleZ(StopRuleX):
    """(z) a non-terminal header with nothing running and no question looks live but is not."""

    def test_idle_turn_with_live_header_blocks(self):
        self._ledger("implement")
        reason = self._reason(self.say(RESEARCH, idle=True))
        self.assertIn("nothing is running and the header says research: continue the work now", reason)

    def test_idle_turn_blocks_once_per_turn(self):
        self._ledger("implement")
        self.assertIn("nothing is running", self.say(RESEARCH, idle=True))
        self.assertEqual(self.say(RESEARCH, idle=True, stop_hook_active=True), "")

    def test_idle_turn_exemptions_pass(self):
        self._ledger("implement")
        self.assertEqual(self.say(BLOCKED, idle=True), "")
        self.assertEqual(self.say(RESEARCH + "\nDECISION NEEDED: 1 or 2", idle=True), "")
        for kind in ("shell", "subagent"):
            task = [{"id": "1", "type": kind, "status": "running"}]
            self.assertEqual(self.say(RESEARCH, idle=True, background_tasks=task), "", kind)
        self.assertEqual(self.say(RESEARCH, idle=True, agent_id="a1"), "")

    def test_waiting_turn_with_a_header_ahead_of_the_ledger_passes(self):
        """A question or a running job is no claim: the wrong label alone must not cost a second reply."""
        self._ledger("test")
        self.assertEqual(self.say(VERIFY + "\nDECISION NEEDED: 1 or 2", idle=True), "")
        task = [{"id": "1", "type": "shell", "status": "running"}]
        self.assertEqual(self.say(VERIFY, idle=True, background_tasks=task), "")

    def test_waiting_does_not_excuse_a_done_header(self):
        self._ledger("test")
        self.assertIn("(x)", self._reason(self.say(DONE + "\nDECISION NEEDED: 1 or 2", idle=True)))
        self.assertIn("(x)", self._reason(self.say(VERIFY, idle=True)))

    def test_idle_turn_honors_switch_and_worker(self):
        self._ledger("implement")
        base = self.env
        for extra in ({"ATLAS_PHASE_GATE": "off"}, {"ATLAS_WORKER_NAME": "w1"}):
            self.env = dict(base, **extra)
            self.assertNotIn("nothing is running", self.say(RESEARCH, idle=True))


for _n in [n for n in dir(StopRuleX) if n.startswith("test_")]:
    setattr(StopRuleZ, _n, None)


class StopRuleXUnflagged(StopRuleX):
    """F2: rule (x) needs only the ledger, so it must also run for a session that
    is not marked orchestrating. Inherits the fixture; only the tests below run
    against the unflagged session (the parent's tests are masked out)."""

    def setUp(self):
        super().setUp()
        import sqlite3

        conn = sqlite3.connect(self.env["ATLAS_DB"])
        conn.execute("UPDATE runs SET orchestrating=0")
        conn.commit()
        conn.close()
        import atlas_db

        c = atlas_db.connect(self.env["ATLAS_DB"])
        self.assertFalse(atlas_db.is_orchestrating(c, self.SID_A))
        c.close()

    # -- block ----------------------------------------------------------------

    def test_unflagged_ledger_research_header_verify_blocks(self):
        self._ledger("research")
        reason = self._reason(self.say(VERIFY, idle=True))
        self.assertIn("BLOCK (x)", reason)
        self.assertIn("header says `verify`", reason)
        self.assertIn("phase ledger is at `research`", reason)

    # -- a session that changed no code ---------------------------------------

    def _unclassified(self, reads=1, code=False):
        import atlas_phase

        atlas_phase.hook_init(self.tmp, self.SID_A)
        atlas_phase.update(self.tmp, self.SID_A, lambda d: d.update(evidence={"reads": reads}))
        open(atlas_phase._no_recall_path(self.SID_A), "a").close() if os.path.isdir(
            os.path.dirname(atlas_phase._no_recall_path(self.SID_A))) else atlas_phase.hook_note_no_recall(self.SID_A)
        if not code:
            c = tcg.atlas_db.connect(self.env["ATLAS_DB"])
            c.execute("DELETE FROM events WHERE path LIKE '%app.py'")
            c.commit()
            c.close()

    def test_no_code_session_may_say_done_after_research(self):
        self._unclassified()
        self.assertNotIn("BLOCK (x)", self.say(DONE, idle=True))

    def test_no_code_session_without_research_is_told_only_that(self):
        self._unclassified(reads=0)
        reason = self._reason(self.say(DONE, idle=True))
        self.assertIn("one read or an explorer report", reason)
        self.assertNotIn("red run", reason)

    def test_session_that_changed_code_is_still_held(self):
        self._unclassified(code=True)
        reason = self._reason(self.say(DONE, idle=True))
        self.assertIn("BLOCK (x)", reason)
        self.assertIn("red run", reason)

    # -- pass -----------------------------------------------------------------

    def test_unflagged_matching_header_passes(self):
        self._ledger("research")
        self.assertEqual(self.say(RESEARCH), "")

    def test_unflagged_no_ledger_passes_silently(self):
        import atlas_phase

        self.assertFalse(os.path.exists(atlas_phase.ledger_path(self.tmp, self.SID_A)))
        self.assertEqual(self.say(VERIFY), "")  # a plain chat is never blocked
        self.assertEqual(self.say(RESEARCH), "")

    def test_unflagged_worker_session_passes(self):
        self._ledger("research")
        self.env = dict(self.env, ATLAS_WORKER_NAME="implementer-1")
        self.assertEqual(self.say(VERIFY), "")


def _mask_inherited():
    # The parent's tests would rerun here under an unflagged session, where several
    # (loop cap, tamper, ahead blocks) are exactly what F2 changes: keep only F2's own.
    for name in dir(StopRuleX):
        if name.startswith("test_") and not hasattr(StopRuleXUnflagged.__dict__.get(name), "__call__"):
            setattr(StopRuleXUnflagged, name, None)


_mask_inherited()


class NoCodeInGit(unittest.TestCase):
    """Rule (x) against the real gate process in a real git repo: what a session wrote through the shell counts,
    committed or not, and is not forgotten. The recorded run has tool activity but no edit event, as in life."""

    SESSION = tcg.StopGateArmingTest.SESSION
    vcs, put, repo, start = (getattr(tcg.StopGateArmingTest, n) for n in ("vcs", "put", "repo", "start"))
    snapshot, sed_edit = tcg.StopGateArmingTest.snapshot, tcg.StopGateArmingTest.sed_edit

    def setUp(self):
        tcg.StopGateArmingTest.setUp(self)
        import atlas_phase

        self.repo(docs=True)
        self.start()
        tcg.atlas_db.log_event(self.conn, self.rid, "Bash", "main", 1, None)
        self.conn.commit()
        self.snapshot()
        self.phase = atlas_phase
        try:
            os.remove(atlas_phase._seen_path(self.SESSION))
        except OSError:
            pass
        atlas_phase.hook_note_no_recall(self.SESSION)
        atlas_phase.hook_init(str(self.root), self.SESSION)
        atlas_phase.hook_note_read(str(self.root), self.SESSION)

    def stop(self, text=DONE):
        return tcg._run_gate(dict(session_id=self.SESSION, cwd=str(self.root), last_assistant_message=text), self.env).stdout

    def at(self):
        return self.phase.load(str(self.root), self.SESSION)["phase"]

    def commit(self):
        self.vcs("add", "-A")
        self.vcs("commit", "-q", "-m", "x")

    def test_question_or_docs_edit_may_end(self):
        self.put("docs/guide.md", "# changed\n")
        self.commit()
        self.assertNotIn("BLOCK (x)", self.stop())
        self.assertEqual("done", self.at())

    def test_shell_edit_is_held(self):
        self.sed_edit()
        self.assertIn("BLOCK (x)", self.stop())

    def test_committed_shell_edit_is_held(self):
        self.sed_edit()
        self.commit()
        self.assertIn("BLOCK (x)", self.stop())

    def test_first_commit_of_a_new_repo_is_held(self):
        import shutil

        shutil.rmtree(self.root / ".git")
        os.remove(os.path.join(self.root, ".atlas", ".run", f"dirty-snapshot-{self.SESSION}.json"))
        self.vcs("init", "-q")
        self.snapshot()
        self.vcs("config", "user.email", "t@example.com")
        self.vcs("config", "user.name", "t")
        self.commit()
        self.assertIn("BLOCK (x)", self.stop())

    def test_code_on_another_branch_or_worktree_is_held(self):
        def branch():
            self.vcs("checkout", "-q", "-b", "f")
            self.sed_edit()
            self.commit()
            self.vcs("checkout", "-q", "-")

        def detached():
            self.vcs("checkout", "-q", "--detach")
            self.sed_edit()
            self.commit()
            self.vcs("checkout", "-q", "-")

        def reset():
            self.sed_edit()
            self.commit()
            self.vcs("reset", "-q", "--hard", "HEAD~1")

        def stash():
            self.sed_edit()
            self.vcs("stash")

        def deleted():
            os.remove(self.root / "src" / "calc.py")

        def unreadable():
            self.vcs("worktree", "add", "-q", "-b", "w", outside)
            with open(self.root / ".git" / "worktrees" / os.path.basename(outside) / "index", "w") as f:
                f.write("corrupt")

        def tree(commit, path, how=("-b", "w")):
            self.vcs("worktree", "add", "-q", *how, path)
            with open(os.path.join(path, "src", "calc.py"), "a") as f:
                f.write("x = 1\n")
            if commit:
                self.vcs("-C", path, "commit", "-qam", "x")

        outside = str(self.root) + "-wt"
        self.addCleanup(tcg.shutil.rmtree, outside, True)
        for name, act in (("branch", branch), ("detached", detached), ("reset", reset), ("stash", stash),
                          ("deleted", deleted), ("unreadable worktree", unreadable),
                          ("detached worktree commit", lambda: tree(True, outside, ("--detach",))), ("worktree dirt", lambda: tree(False, outside)),
                          ("worktree commit", lambda: tree(True, outside)),
                          ("ignored inside worktree", lambda: tree(False, str(self.root / ".claude" / "worktrees" / "w")))):
            with self.subTest(name):
                # its own hook state: three blocks in a row reach the loop cap, which then allows the Stop
                self.env["ATLAS_HOOKSTATE_DIR"] = os.path.join(self.state.name, name.replace(" ", "-"))
                act()
                self.assertIn("BLOCK (x)", self.stop())
            self.vcs("worktree", "prune")
            for w in (outside, str(self.root / ".claude")):
                tcg.shutil.rmtree(w, ignore_errors=True)
            self.vcs("worktree", "prune")
            self.vcs("checkout", "-q", "--", ".")
            self.vcs("reflog", "expire", "--expire=now", "--all")  # each case starts with no trace of the last
            tcg.subprocess.run(["git", "stash", "clear"], cwd=self.root, capture_output=True)
            for b in ("f", "w"):
                tcg.subprocess.run(["git", "branch", "-D", b], cwd=self.root, capture_output=True)
            self.phase.update(str(self.root), self.SESSION, lambda d: d.pop("code", None))

    def test_switching_to_an_existing_branch_is_not_a_change(self):
        self.vcs("checkout", "-q", "-b", "old")
        self.sed_edit()
        self.commit()
        self.vcs("checkout", "-q", "-")
        os.remove(os.path.join(self.root, ".atlas", ".run", f"dirty-snapshot-{self.SESSION}.json"))
        self.snapshot()
        self.vcs("checkout", "-q", "old")
        self.assertNotIn("BLOCK (x)", self.stop())

    def _resnapshot(self):
        os.remove(os.path.join(self.root, ".atlas", ".run", f"dirty-snapshot-{self.SESSION}.json"))
        self.snapshot()

    def test_throwing_away_dirt_from_before_the_session_is_held(self):
        for name, act in (("untracked", lambda: os.remove(self.root / "src" / "new.py")),
                          ("tracked", lambda: self.vcs("checkout", "-q", "--", "src/calc.py"))):
            with self.subTest(name):
                self.put("src/new.py", "x = 1\n")
                self.sed_edit()
                self._resnapshot()
                act()
                self.assertIn("BLOCK (x)", self.stop())
                self.phase.update(str(self.root), self.SESSION, lambda d: d.pop("code"))

    def test_nested_worktree_does_not_hold_a_question(self):
        self.vcs("worktree", "add", "-q", "--detach", str(self.root / ".worktrees" / "w"))
        self.assertNotIn("BLOCK (x)", self.stop())

    def test_separate_git_dir_does_not_hold_a_question(self):
        self.vcs("init", "-q", "--separate-git-dir", os.path.join(self.state.name, "gitdir"))
        self._resnapshot()
        self.assertNotIn("BLOCK (x)", self.stop())

    def test_checking_out_an_older_commit_for_review_is_not_a_change(self):
        old = {"GIT_COMMITTER_DATE": "2001-01-01T00:00:00Z", "GIT_AUTHOR_DATE": "2001-01-01T00:00:00Z"}
        self.vcs("checkout", "-q", "-b", "pr")
        self.sed_edit()
        with tcg.mock.patch.dict(os.environ, old):
            self.commit()
        self.assertNotIn("BLOCK (x)", self.stop())

    def test_code_seen_under_a_blocked_or_missing_header_is_not_forgotten(self):
        for text in (BLOCKED, "no header here"):
            with self.subTest(text):
                self.sed_edit()
                self.stop(text)
                self.vcs("checkout", "-q", "--", "src/calc.py")
                self.assertIn("BLOCK (x)", self.stop())
                self.phase.update(str(self.root), self.SESSION, lambda d: d.pop("code"))

    def test_code_after_a_no_code_finish_is_held(self):
        self.stop()
        self.assertEqual("done", self.at())
        self.sed_edit()
        self.commit()
        self.assertIn("BLOCK (x)", self.stop())

    def test_no_snapshot_keeps_the_full_path(self):
        os.remove(os.path.join(self.root, ".atlas", ".run", f"dirty-snapshot-{self.SESSION}.json"))
        self.assertIn("BLOCK (x)", self.stop())


if __name__ == "__main__":
    unittest.main()
