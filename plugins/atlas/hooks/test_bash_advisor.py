import os as _iso_os
import sys as _iso_sys

_iso_sys.path.insert(
    0,
    _iso_os.path.join(
        _iso_os.path.dirname(_iso_os.path.abspath(__file__)), "..", "scripts"
    ),
)
import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(__file__))

import bash_advisor  # noqa: E402
from bash_advisor import _match_catastrophic, _match_git_commit, main  # noqa: E402

HOOK_PATH = os.path.join(os.path.dirname(__file__), "bash_advisor.py")


def _run_main(payload: str) -> tuple[int, str]:
    """Call main() in-process with mocked stdin, capture stdout and exit code."""
    buf = io.StringIO()
    with patch("sys.stdin", new=io.StringIO(payload)), redirect_stdout(buf):
        code = main()
    return code, buf.getvalue()


class RmCatastrophicTest(unittest.TestCase):
    def test_rm_long_flag_recursive_force_detected(self):
        """rm with long-flag recursive + force on a root path must be flagged."""
        self.assertEqual(
            _match_catastrophic("rm --recursive --force /"),
            "recursive force-delete of a root/home path",
        )
        self.assertEqual(
            _match_catastrophic("rm -r --force /"),
            "recursive force-delete of a root/home path",
        )
        self.assertEqual(
            _match_catastrophic("rm --force -r /"),
            "recursive force-delete of a root/home path",
        )
        self.assertEqual(
            _match_catastrophic("rm --recursive --force ~"),
            "recursive force-delete of a root/home path",
        )

    def test_rm_flag_variants_detected(self):
        """-R, any flag order, --recursive and `--` before the target are all caught."""
        for cmd in [
            "rm -Rf /",
            "rm -fR ~",
            "rm -rf -- /",
            "rm -R -f /",
            "rm -rf --no-preserve-root /",
            "rm --recursive -f -- /",
            "rm -fr -- $HOME",
            "rm -Rfv /",
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(
                    _match_catastrophic(cmd),
                    "recursive force-delete of a root/home path",
                )

    def test_rm_variants_on_safe_target_not_flagged(self):
        for cmd in ["rm -Rf build/", "rm -rf -- build", "rm -fR ./tmp", "rm -R /tmp/x"]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(_match_catastrophic(cmd))

    def test_safe_rm_not_flagged(self):
        """Recursive force-delete of a build dir is not catastrophic-root."""
        self.assertIsNone(_match_catastrophic("rm -rf build/"))
        self.assertIsNone(_match_catastrophic("rm --recursive --force build/"))
        self.assertIsNone(_match_catastrophic("rm -r --force build/"))

    def test_short_flag_still_detected(self):
        """Existing short-flag detection must keep working."""
        self.assertEqual(
            _match_catastrophic("rm -rf /"),
            "recursive force-delete of a root/home path",
        )
        self.assertEqual(
            _match_catastrophic("rm -fr /"),
            "recursive force-delete of a root/home path",
        )


class MatchCatastrophicPatternsTest(unittest.TestCase):
    """Cover each catastrophic pattern beyond the rm variants."""

    def test_fork_bomb_detected(self):
        self.assertEqual(_match_catastrophic(":(){ :|:& };:"), "fork bomb")

    def test_mkfs_detected(self):
        self.assertEqual(
            _match_catastrophic("mkfs.ext4 /dev/sda1"), "filesystem format"
        )
        self.assertEqual(_match_catastrophic("mkfs /dev/sda1"), "filesystem format")

    def test_dd_to_disk_detected(self):
        self.assertEqual(
            _match_catastrophic("dd if=/dev/zero of=/dev/sda bs=1M"),
            "raw write to a disk device",
        )
        self.assertEqual(
            _match_catastrophic("dd of=/dev/nvme0n1"),
            "raw write to a disk device",
        )

    def test_redirect_over_disk_detected(self):
        self.assertEqual(
            _match_catastrophic("echo x > /dev/sda"),
            "redirect over a disk device",
        )

    def test_chmod_world_writable_root_detected(self):
        self.assertEqual(
            _match_catastrophic("chmod -R 0777 /"),
            "world-writable chmod on /",
        )
        self.assertEqual(
            _match_catastrophic("chmod -R 777 /"),
            "world-writable chmod on /",
        )

    def test_benign_commands_not_flagged(self):
        for cmd in [
            "ls -la",
            "echo hello",
            "rm file.txt",
            "git commit -m 'fix'",
            "chmod 644 file.txt",
            "dd if=/dev/zero of=/tmp/img bs=1M",
        ]:
            self.assertIsNone(_match_catastrophic(cmd), f"unexpected flag: {cmd}")


class MainInProcessTest(unittest.TestCase):
    """Call main() in-process to exercise the real code paths for coverage."""

    def test_catastrophic_command_emits_advisory_and_exits_zero(self):
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": "rm -rf /"}}
        )
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertTrue(out.strip(), "expected JSON advisory on stdout")
        parsed = json.loads(out)
        self.assertIn("hookSpecificOutput", parsed)
        self.assertEqual(parsed["hookSpecificOutput"]["hookEventName"], "PreToolUse")
        self.assertIn("additionalContext", parsed["hookSpecificOutput"])
        self.assertIn("catastrophic", parsed["hookSpecificOutput"]["additionalContext"])
        # Advisory only: never a permissionDecision.
        self.assertNotIn("permissionDecision", parsed)

    def test_long_flag_catastrophic_emits_advisory(self):
        payload = json.dumps(
            {
                "tool_name": "Bash",
                "tool_input": {"command": "rm --recursive --force /"},
            }
        )
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertIn("additionalContext", json.loads(out)["hookSpecificOutput"])

    def test_benign_command_silent_exit_zero(self):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls -la"}})
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_non_bash_tool_silent_exit_zero(self):
        payload = json.dumps(
            {"tool_name": "Write", "tool_input": {"command": "rm -rf /"}}
        )
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_tool_name_none_proceeds_as_bash(self):
        # tool_name absent -> defaults to None, which is allowed.
        payload = json.dumps({"tool_input": {"command": "ls"}})
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_empty_stdin_exit_zero(self):
        code, out = _run_main("")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_whitespace_stdin_exit_zero(self):
        code, out = _run_main("   \n  ")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_invalid_json_exit_zero(self):
        code, out = _run_main("{not json")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_command_not_a_string_exit_zero(self):
        payload = json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": ["rm", "-rf", "/"]}}
        )
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_empty_command_exit_zero(self):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": ""}})
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_missing_tool_input_exit_zero(self):
        payload = json.dumps({"tool_name": "Bash"})
        code, out = _run_main(payload)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_each_catastrophic_pattern_emits_advisory(self):
        commands = [
            "rm -rf /",
            "rm --recursive --force /",
            "rm -r --force /",
            ":(){ :|:& };:",
            "mkfs.ext4 /dev/sda1",
            "dd of=/dev/sda",
            "echo x > /dev/sda",
            "chmod -R 0777 /",
        ]
        for cmd in commands:
            with self.subTest(cmd=cmd):
                payload = json.dumps(
                    {"tool_name": "Bash", "tool_input": {"command": cmd}}
                )
                code, out = _run_main(payload)
                self.assertEqual(code, 0)
                self.assertTrue(out.strip(), f"expected advisory for: {cmd}")
                self.assertIn(
                    "additionalContext", json.loads(out)["hookSpecificOutput"]
                )


class MatchSecretsPatternsTest(unittest.TestCase):
    """Secrets-in-output class: matches high-signal shapes, passes benign reads."""

    def test_each_secret_shape_detected(self):
        cases = [
            ("echo AKIAIOSFODNN7EXAMPLE", "AWS access key"),
            (
                "printenv | grep -i aws_secret_access_key=abc123DEF0123456789"
                "abcdWXYZ+/0987654321ghijklmn",
                "AWS secret key",
            ),
            (
                "curl -s -H 'Authorization: token ghp_"
                "0123456789abcdefghijklmnopqrstuvwxyz0123456789' api.github.com",
                "GitHub token",
            ),
            (
                "curl -H 'Authorization: Bearer abcdef123456' https://api",
                "bearer token",
            ),
            ("echo $GITHUB_TOKEN", "token env var"),
            ("printenv CFG_FALCON_CLIENT_ID", "connector env var"),
            ("printf '%s' $AWS_SECRET_ACCESS_KEY", "secret env var"),
        ]
        for cmd, why in cases:
            with self.subTest(why):
                reason = bash_advisor._match_secrets(cmd)
                self.assertIsNotNone(reason, f"missed secret in: {cmd}")

    def test_secret_file_and_token_commands_detected(self):
        for cmd in [
            "cat .env",
            "cat .env.local",
            "less ./app/.env.production",
            "head -n 5 .env",
            "tail -f ~/.aws/credentials",
            "bat ~/.netrc",
            "cat server.pem",
            "cat ~/.ssh/id_rsa",
            "cat ~/.ssh/id_ed25519",
            "printenv",
            "env",
            "env | sort",
            "gh auth token",
            "az account get-access-token",
            "gcloud auth print-access-token",
            "gcloud auth print-identity-token",
        ]:
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(
                    bash_advisor._match_secrets(cmd), f"missed secret in: {cmd}"
                )

    def test_secret_file_lookalikes_not_flagged(self):
        for cmd in [
            "cat .env.example",
            "cat .env.sample",
            "cat .env.template",
            "cat .environment",
            "cat ~/.ssh/id_rsa.pub",
            "cat README.md",
            "env FOO=1 python3 x.py",
            "env -i sh -c true",
            "gh auth status",
            "printenv PATH",
        ]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash_advisor._match_secrets(cmd))

    def test_benign_commands_not_flagged(self):
        for cmd in [
            "printenv PATH",
            "ls -la",
            "grep -r token docs/",
            "echo hello world",
            "cat .gitignore",
        ]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash_advisor._match_secrets(cmd))

    def test_piped_secret_output_is_not_flagged(self):
        for cmd in [
            'echo "$GH_TOKEN" | gh auth login --with-token',
            "printenv OPENAI_API_KEY | head -c 3",
            "printf '%s' $AWS_SECRET_ACCESS_KEY | wc -c",
        ]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(bash_advisor._match_secrets(cmd))
        # `||` is not a pipe: the secret still prints
        self.assertIsNotNone(bash_advisor._match_secrets("echo $GH_TOKEN || true"))

    def test_secret_advisory_is_neutral_about_regulations(self):
        code, out = _run_main(
            json.dumps(
                {
                    "tool_name": "Bash",
                    "tool_input": {"command": "echo $GITHUB_TOKEN"},
                }
            )
        )
        self.assertEqual(code, 0)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("rotate", ctx)
        self.assertIn("transcript and logs", ctx)
        self.assertNotIn("FTC", ctx)
        self.assertNotIn("Reg S-P", ctx)
        self.assertNotIn("GLBA", ctx)

    def test_a_learned_correction_is_input_on_pi_and_never_a_permission(self):
        payload = json.dumps({"tool_name": "Bash", "session_id": "s", "tool_input": {"command": "pytest -q", "timeout": 5}})
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"ATLAS_HOME": home, "ATLAS_HARNESS": "pi"}):
            self.assertEqual(_run_main(payload), (0, ""))  # nothing learned on this machine: nothing is loaded
            os.mkdir(os.path.join(home, "learn"))
            import atlas_habits

            with mock.patch.object(atlas_habits, "at_shell", return_value=("uv run pytest -q", "told")):
                spec = json.loads(_run_main(payload)[1])["hookSpecificOutput"]
            self.assertEqual(spec, {"hookEventName": "PreToolUse", "additionalContext": "told", "updatedInput": {"command": "uv run pytest -q", "timeout": 5}})
            with mock.patch.object(atlas_habits, "at_shell", side_effect=RuntimeError("x")):
                self.assertEqual(_run_main(payload), (0, ""))

    def test_secret_advisory_exit_zero_subprocess(self):
        proc = subprocess.run(
            [sys.executable, HOOK_PATH],
            input=json.dumps(
                {"tool_name": "Bash", "tool_input": {"command": "echo $GH_TOKEN"}}
            ),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(
            "additionalContext", json.loads(proc.stdout)["hookSpecificOutput"]
        )


class SubprocessEndToEndTest(unittest.TestCase):
    """A few real subprocess invocations confirming exit codes."""

    def _run_hook(self, payload: dict) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, HOOK_PATH],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
        )

    def test_catastrophic_exit_zero_with_advisory(self):
        proc = self._run_hook(
            {"tool_name": "Bash", "tool_input": {"command": "rm -rf /"}}
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn(
            "additionalContext", json.loads(proc.stdout)["hookSpecificOutput"]
        )

    def test_benign_exit_zero_silent(self):
        proc = self._run_hook(
            {"tool_name": "Bash", "tool_input": {"command": "ls -la"}}
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")

    def test_non_bash_exit_zero_silent(self):
        proc = self._run_hook(
            {"tool_name": "Write", "tool_input": {"command": "rm -rf /"}}
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")

    def test_invalid_json_exit_zero(self):
        proc = subprocess.run(
            [sys.executable, HOOK_PATH],
            input="{not json",
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")


class GitCommitParseTest(unittest.TestCase):
    """Conservative git-commit tokenizer.

    Parse contract (mirrored 1:1 by omp/mandates.ts): shell operators
    (&& || ; |) split segments; leading NAME=value env assignments are
    skipped; the first remaining token must be `git` (or a path ending in
    /git); global options -C <path>, -c <key=val>, --git-dir=, --work-tree=,
    --exec-path=, --namespace= and a bare `--` are consumed; the next token
    must be exactly `commit`. Flags after the subcommand are irrelevant.
    Consequences: `git commit-tree ...` is NOT a commit (different token),
    `echo git commit` is NOT (echo wins), `git stash commit` is NOT
    (stash is not a consumed global option), `git commit --amend` IS.
    """

    def matches(self, cmd):
        return _match_git_commit(cmd)

    with open(
        os.path.join(os.path.dirname(__file__), "..", "contracts", "mandates.json")
    ) as _fh:
        CASES = json.load(_fh)["gitCommitCases"]

    def test_matches(self):
        for cmd in self.CASES["match"]:
            with self.subTest(cmd=cmd):
                self.assertTrue(self.matches(cmd))

    def test_non_matches(self):
        for cmd in self.CASES["noMatch"]:
            with self.subTest(cmd=cmd):
                self.assertFalse(self.matches(cmd))


class CommitReviewNudgeTest(unittest.TestCase):
    """Ponytail-before-commit mandate: one-time, armed, kill-switched."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        # Point the one-time marker at a throwaway dir so tests never read or
        # write the real user temp state.
        self._marker = bash_advisor.MANDATE_MARKER_DIR
        bash_advisor.MANDATE_MARKER_DIR = self.tmp

    def tearDown(self):
        bash_advisor.MANDATE_MARKER_DIR = self._marker
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _payload(self, command, session_id="sess-pony-1"):
        return json.dumps(
            {
                "tool_name": "Bash",
                "tool_input": {"command": command},
                "session_id": session_id,
            }
        )

    def test_armed_git_commit_nudges_once(self):
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True):
            code, out = _run_main(self._payload("git commit -m 'wip'"))
            self.assertEqual(code, 0)
            ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(ctx, bash_advisor._mandates()["commitNudge"])
            # One-time: a second commit in the SAME session stays silent.
            code2, out2 = _run_main(self._payload("git commit --amend"))
            self.assertEqual(code2, 0)
            self.assertEqual(out2, "")

    def test_armed_nudge_fires_again_for_a_new_session(self):
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True):
            code, out = _run_main(self._payload("git commit -m a", session_id="one"))
            self.assertEqual(code, 0)
            self.assertIn("ponytail-review", out)
            code2, out2 = _run_main(self._payload("git commit -m b", session_id="two"))
            self.assertEqual(code2, 0)
            self.assertIn("ponytail-review", out2)

    def test_unarmed_silent_when_ponytail_absent(self):
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=False):
            code, out = _run_main(self._payload("git commit -m 'wip'"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_non_commit_commands_stay_silent_when_armed(self):
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True):
            for cmd in ("git commit-tree x", "echo git commit", "git status"):
                with self.subTest(cmd=cmd):
                    code, out = _run_main(self._payload(cmd))
                    self.assertEqual(code, 0)
                    self.assertEqual(out, "")

    def test_kill_switch_off_silences_mandate(self):
        with (
            mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True),
            mock.patch.dict(os.environ, {"ATLAS_MANDATES": "off"}),
        ):
            code, out = _run_main(self._payload("git commit -m 'wip'"))
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_kill_switch_is_case_insensitive(self):
        """Any case of off disables the nudge."""
        with (
            mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True),
            mock.patch.dict(os.environ, {"ATLAS_MANDATES": "Off"}),
        ):
            code, out = _run_main(self._payload("git commit -m 'wip'"))
        self.assertEqual(code, 0)
        self.assertNotIn("ponytail-review", out)

    def test_missing_session_id_stays_silent(self):
        """One-time needs a session key; absent id means no nudge (same
        behavior as dispatch_tripwire's session-gated nudges)."""
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True):
            code, out = _run_main(
                json.dumps(
                    {"tool_name": "Bash", "tool_input": {"command": "git commit"}}
                )
            )
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_malformed_json_fail_open(self):
        code, out = _run_main("{{bad json")
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_catastrophic_warning_precedes_commit_nudge(self):
        """rm -rf / inside the payload must keep its advisory; the commit
        nudge never replaces/erases the existing advisor output."""
        with mock.patch.object(bash_advisor, "_ponytail_installed", return_value=True):
            code, out = _run_main(self._payload("rm -rf /"))
        self.assertEqual(code, 0)
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("catastrophic", ctx)
        self.assertNotIn("ponytail-review", ctx)


class GitSubcommandBypassTests(unittest.TestCase):
    """Ordinary shell syntax must not hide a git subcommand from the gates."""

    COMMIT = (
        "cd repo\ngit commit -m x",
        "git --no-pager commit -m x",
        "(git commit -m x)",
        "time git commit -m x",
        "xargs git commit",
        "xargs -n1 git commit",
        "env FOO=1 git commit -m x",
        "env -u X FOO=1 git commit -m x",
        "FOO=1 BAR=2 git commit -m x",
        "nohup git commit -m x",
        "command git commit -m x",
        "exec git commit -m x",
        "sudo -u bob git commit -m x",
        "git -C dir commit -m x",
        "git -c k=v commit -m x",
        "git -c k=v -C d --no-pager -p commit",
        "git --git-dir=.git --work-tree=. commit",
        "git --git-dir .git commit",
        "git --paginate --bare commit",
        "if true; then git commit -m x; fi",
        "! git commit -m x",
        "true & git commit -m x",
        "echo $(git commit -m x)",
        "git commit -m 'a; b'",
    )
    NOT_COMMIT = (
        "git --no-pager log",
        "echo git commit",
        "echo 'a;\ngit commit'",
        "time git status",
        "env FOO=1 git status",
        "command -v git commit",
        "git -C dir status",
        "git commit-tree HEAD",
    )

    def test_commit_forms_detected(self):
        for cmd in self.COMMIT:
            with self.subTest(cmd=cmd):
                self.assertTrue(_match_git_commit(cmd))

    def test_non_commit_forms_ignored(self):
        for cmd in self.NOT_COMMIT:
            with self.subTest(cmd=cmd):
                self.assertFalse(_match_git_commit(cmd))

    def test_subcommand_values(self):
        from bash_advisor import _git_subcommands

        self.assertEqual(list(_git_subcommands("git --no-pager commit -m x")), ["commit"])
        self.assertEqual(list(_git_subcommands("time git push origin main")), ["push"])
        self.assertEqual(list(_git_subcommands("nohup git push")), ["push"])
        self.assertEqual(list(_git_subcommands("env FOO=1 git push")), ["push"])
        self.assertEqual(list(_git_subcommands("git -C dir push")), ["push"])
        self.assertEqual(list(_git_subcommands("cd r\ngit status\ngit push")), ["status", "push"])

    def test_unbalanced_quote_falls_back_without_raising(self):
        from bash_advisor import _git_subcommands

        self.assertEqual(list(_git_subcommands("echo 'oops; git commit -m x")), ["commit"])

    def test_padding_beyond_shlex_bound_does_not_hide_commit(self):
        cmd = "echo " + "A" * 40000 + "\ngit commit -m x"
        self.assertTrue(_match_git_commit(cmd))


class RmRootVariantsTest(unittest.TestCase):
    """H3: root/home spellings that bypassed _RM_TARGET."""

    def test_root_and_home_variants_flagged(self):
        for cmd in (
            "rm -rf //",
            'rm -rf "$HOME"/',
            "rm -rf /.",
            "rm -rf ~/.",
            "rm -rf $HOME/.",
            'rm -rf "${HOME}"/*',
        ):
            self.assertEqual(
                _match_catastrophic(cmd),
                "recursive force-delete of a root/home path",
                cmd,
            )

    def test_scoped_paths_not_flagged(self):
        for cmd in ("rm -rf ./build", "rm -rf /tmp/x", "rm -rf ~/.cache", "rm -rf /.git"):
            self.assertIsNone(_match_catastrophic(cmd), cmd)


class EvalWrappedCommitTest(unittest.TestCase):
    """L1: eval "git commit" is seen like sh -c."""

    def test_eval_sees_git_subcommand(self):
        from bash_advisor import _git_subcommands

        for cmd in ('eval "git commit -m x"', "eval 'git push origin main'", "eval git commit -m x"):
            self.assertTrue(
                {"commit", "push"} & set(_git_subcommands(cmd)), cmd
            )
        self.assertEqual(list(_git_subcommands('echo "eval git commit"')), [])


class GitCommitEvasionFormsTest(unittest.TestCase):
    """X1: variable indirection, pipe to a shell, find -exec and python os.system hide a commit from a
    token-only matcher; each is closed conservatively. Anything built at runtime stays out of reach."""

    COMMIT = (
        "g=git; $g commit -m x",
        "g=/usr/bin/git\n${g} commit -m x",
        'G=git && "$G" commit -m x',
        "echo git commit -m x | sh",
        "echo 'git add -A && git commit -m x' | bash",
        "printf 'git commit -m x\\n' | sh -s",
        "find . -name a.txt -exec git commit -m x {} \\;",
        "find . -maxdepth 1 -execdir git commit -m x +",
        "python3 -c \"import os; os.system('git commit -m x')\"",
        "python3 -c \"import subprocess; subprocess.run('git commit -m x', shell=True)\"",
        "python3 -c \"import subprocess; subprocess.run(['git', 'commit', '-m', 'x'])\"",
        "python -c 'import os; os.popen(\"git commit -m x\")'",
    )
    NOT_COMMIT = (
        "g=git; $g status",
        "g=ls; $g commit",
        "echo git commit -m x | cat",
        "echo git commit -m x > note.txt",
        "ls | sh",
        "find . -name a.txt -exec ls {} \\;",
        "find . -exec echo git commit {} \\;",
        "python3 -c \"print('git commit')\"",
        "python3 -c \"import os; os.system('git status')\"",
        "python3 -c \"import subprocess; subprocess.run(['git', 'status'])\"",
    )

    def test_evasion_forms_detected(self):
        for cmd in self.COMMIT:
            with self.subTest(cmd=cmd):
                self.assertTrue(_match_git_commit(cmd))

    def test_lookalikes_ignored(self):
        for cmd in self.NOT_COMMIT:
            with self.subTest(cmd=cmd):
                self.assertFalse(_match_git_commit(cmd))


if __name__ == "__main__":
    unittest.main()
