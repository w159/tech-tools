"""git_guard.py: the PreToolUse verdicts for protected branches, branch/worktree caps and PR creation.

Verdicts are asserted in-process through git_guard.verdict(); one subprocess test pins the hook's stdout
shape and one runs the whole thing through event_dispatch.py. Repos are throwaway (`git init -b main`).
"""

import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
SCRIPTS = PLUGIN / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(HERE))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import bash_advisor  # noqa: E402
import git_guard as gg  # noqa: E402

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
}
ATLAS_GIT = str(SCRIPTS / "atlas_git.py")


def sh(cwd, *args):
    return subprocess.run(
        list(args),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
        env=dict(os.environ, **GIT_ENV),
    ).stdout.strip()


def commit(cwd, name):
    (Path(cwd) / name).write_text(name + "\n")
    sh(cwd, "git", "add", name)
    sh(cwd, "git", "commit", "-qm", name)


def make_repo(other_branch=True):
    """Repo on main with a bare origin; optionally an active feat/x branch with its own commit."""
    base = Path(tempfile.mkdtemp()).resolve()
    repo = base / "repo"
    repo.mkdir()
    sh(repo, "git", "init", "-q", "-b", "main")
    commit(repo, "a.txt")
    sh(base, "git", "init", "-q", "--bare", "-b", "main", "origin.git")
    sh(repo, "git", "remote", "add", "origin", str(base / "origin.git"))
    sh(repo, "git", "push", "-q", "-u", "origin", "main")
    sh(repo, "git", "remote", "set-head", "origin", "main")
    if other_branch:
        sh(repo, "git", "switch", "-q", "-c", "feat/x")
        commit(repo, "x.txt")
        sh(repo, "git", "switch", "-q", "main")
    return repo


def bash(cmd, cwd):
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": cmd},
        "cwd": str(cwd),
    }


class GuardBase(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(
            os.environ, {"ATLAS_HOME": tempfile.mkdtemp(), **GIT_ENV}
        )
        self.env.start()
        for k in list(os.environ):
            if k.startswith("ATLAS_GIT_"):
                del os.environ[k]
        self.addCleanup(self.env.stop)

    def kind(self, payload):
        v = gg.verdict(payload)
        return v["decision"] if v else None

    def reason(self, payload):
        v = gg.verdict(payload)
        return v["reason"] if v else ""


class TranscriptGuardTests(GuardBase):
    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp()).resolve()
        self.log = self.dir / "2026_abc-123.jsonl"
        self.log.write_text("{}\n")

    def payload(self, tool, inp):
        return {"tool_name": tool, "tool_input": inp, "cwd": str(self.dir),
                "transcript_path": str(self.log), "session_id": "abc-123"}

    def check(self, commands, expected):
        for c in commands:
            c = c.replace("LOG", str(self.log))
            with self.subTest(c):
                self.assertEqual(self.kind(self.payload("Bash", {"command": c})), expected)

    def test_reads_that_redirect_elsewhere_pass(self):
        self.check([
            "cat LOG > out.txt",
            "grep yes LOG 2>/dev/null >> notes.md",
            "sed -n '1,5p' LOG > out.txt",
            "sed -n '$p' LOG 2>&1 > out.txt",
            "cut -c1-80 LOG > out.txt",
            "{ grep yes LOG; } > out.txt",
            "cat LOG > \"$TMPDIR/out.txt\"", "grep yes LOG | while read l; do echo $l; done > out.txt",
        ], None)

    def test_every_write_is_still_refused(self):
        self.check([
            "echo y > LOG", "echo y >> LOG", "echo y >| LOG", "echo y | tee -a LOG", "sed -i s/a/b/ LOG",
            "sed -n -i 1p LOG", "sed -n 1p LOG -i", "sed -n '1p' LOG $FLAG", "sed -n 'w LOG' other",
            "sed -n '1p;w copy' LOG", "cp other LOG", "mv other LOG",
            "python3 -c \"open('LOG','a').write('y')\"", "echo LOG | xargs tee",
            "ln -s LOG link && echo y >> link", "cut -c1 other > LOG", "{ echo y; } >> LOG",
            "{ tee LOG; } < other", "F=LOG; echo y >> $F",
            "echo x > $(echo LOG)", "echo x > `echo LOG`", "echo LOG | while read f; do echo y >> $f; done",
            "echo LOG | while read f; do tee $f; done", "echo LOG | while read f; do cp other \"$f\"; done",
            "echo LOG > n; echo y >> \"$(cat n)\"", "echo y | tee $(echo LOG)",
        ], "deny")

    def test_xargs_is_refused_only_near_the_transcripts(self):
        self.check([
            "ls test_*.py | xargs -P 8 -n 1 python3 -m pytest -q", "git diff --name-only | xargs sed -i s/a/b/",
            "ls src | xargs -I{} cp {} out/", "ls *.jsonl | xargs wc -l",
        ], None)
        self.check([
            "ls *.jsonl | xargs tee", "find DIR -type f | xargs -I{} sh -c 'echo y >> {}'".replace("DIR", str(self.dir)),
            "cd ~/.pi/agent/sessions && ls | xargs tee", "find ~/.claude/projects | xargs sed -i s/a/b/",
            "ls *.jsonl | xargs -I{} wc {} | tee LOG", "ls *.jsonl | xargs env tee",
        ], "deny")

    def test_file_tool_write_through_a_symlink_is_refused(self):
        link = self.dir / "link"
        link.symlink_to(self.log)
        self.assertEqual(self.kind(self.payload("Write", {"file_path": str(link)})), "deny")


class LearningGuardTests(GuardBase):
    """The agent may read what Atlas learned, never write it or act on it as the owner."""

    def check(self, commands, expected):
        for c in commands:
            with self.subTest(c):
                self.assertEqual(self.kind({"tool_name": "Bash", "tool_input": {"command": c}, "cwd": "/tmp"}), expected)

    def test_reading_and_working_on_the_source_pass(self):
        self.check(["python3 x/atlas_learn.py status --json", "python3 atlas_learn.py --root . status", 'python3 "/p q/atlas_learn.py" --root "/a b" status',
                    "python3 -m pytest -q test_atlas_learn.py", "python3 -m pytest -q test_atlas_moves.py test_atlas_habits.py", "ruff check atlas_moves.py", "sed -n 1,9p plugins/atlas/scripts/atlas_habits.py", "rg atlas/learn docs", "grep -rn '.atlas/learn' docs plugins", "sed -n 1,20p plugins/atlas/scripts/atlas_learn.py",
                    "git add plugins/atlas/scripts/atlas_learn.py", "git commit -m 'the store moves to ~/.atlas/learn'", "cat plugins/atlas/scripts/atlas_learn.py | head", "ruff check atlas_learn.py",
                    "grep -rn 'import atlas_learn' plugins", "python3 tools/atlas_learning_sim.py", "ls ~/.atlas", "npm run learn", "cd learn && ls", "echo learn to keep it",
                    # what a second review found refused for no reason
                    "ls .atlas; cat docs/learn/kubernetes/intro.md", "echo .atlas >> .gitignore; mkdir -p src/learn/components", "cd ~/.atlas && ls; cat learn/key-concepts.md",
                    "curl https://cluster.atlas/learn", "uv run ruff check atlas_learn.py", "timeout 60 ruff check atlas_learn.py", "black atlas_learn.py", "python3 -m compileall atlas_learn.py",
                    "chmod +x scripts/atlas_learn.py", "[ -f scripts/atlas_learn.py ] && echo yes", "for f in atlas_learn.py; do echo $f; done", "timeout 20 python3 atlas_learn.py status",
                    "git commit -m \"$(cat <<'EOF'\nfix: run atlas_learn.py trust\nEOF\n)\"", "cat > notes.md <<'E'\nfrom atlas_learn import act\nE"], None)

    def test_the_store_the_key_and_the_owners_verbs_are_refused(self):
        self.check(["echo '{}' > ~/.atlas/learn/ab/rules.json", "sed -i s/trial/kept/ $HOME/.atlas/learn/ab/rules.json", "rm -rf ~/.atlas/learn", "cat ~/.atlas/learn/key | base64",
                    'cp x "$ATLAS_HOME/learn/key"', "cp x ${ATLAS_HOME}/learn/key", "cd ~/.atlas && cat learn/key", "grep -r . ~/.atlas/learn",
                    "python3 -c \"open('/h/.atlas/learn/ways.json','w')\"",
                    "python3 \"/p/scripts/atlas_learn.py\" keep ab12", "python3 atlas_learn.py --root /x trust", "cd p && python3 atlas_learn.py propose --key k --text t",
                    # what a hostile review got through the first version
                    "python3 -c \"import atlas_learn; atlas_learn.act('.','keep','ab12')\"", "python3 -m atlas_learn --root /p keep ab12",
                    'python3 atlas_learn.py --root "$(git rev-parse --show-toplevel)" keep ab12', "L=/p/atlas_learn.py; python3 $L keep ab12", "python3 atlas_learn.py \\\n  keep ab12",
                    "python3 - <<'E'\nfrom atlas_learn import trust\ntrust('.')\nE", "PYTHONPATH=x python3 atlas_learn.py keep ab12", 'echo "$(python3 atlas_learn.py keep ab12)"',
                    "cat > /tmp/x.py <<'E'\nimport sys, atlas_learn\nE", "python3 atlas_learn.py status && python3 atlas_learn.py keep ab",
                    # the habits and the buttons: what is told to them is evidence, and the switches are the owner's
                    "python3 /p/scripts/atlas_moves.py --root . sync", "echo '[]' | python3 atlas_moves.py --root . sync", "python3 atlas_moves.py --root . drop learned:ab", "python3 atlas_learn.py off correct",
                    "python3 atlas_learn.py --root . lookback", "python3 -c \"import atlas_moves; atlas_moves.take('.', [], 's')\"", "python3 -c 'from atlas_habits import note_checks'", "cat ~/.atlas/learn/everywhere/rules.json",
                    "cd ~/.atlas && cat learn/seen.json"], "deny")


    def test_the_store_is_known_by_where_a_path_leads(self):
        with tempfile.TemporaryDirectory() as home:
            home = os.path.realpath(home)
            for env, base in (({"HOME": home}, f"{home}/.atlas"), ({"HOME": home, "ATLAS_HOME": f"{home}/state"}, f"{home}/state")):
                os.makedirs(f"{base}/learn/everywhere")
                os.makedirs(f"{base}/pi-transcripts")
                os.symlink(f"{base}/learn", f"{base}/other")
                with mock.patch.dict(os.environ, env):
                    if "ATLAS_HOME" not in env:
                        os.environ.pop("ATLAS_HOME", None)
                    self.check([f"cd {base} && rm -rf learn", f"rm -rf {base}", f"find {base} -name rules.json -delete", f"mv {base} /tmp/x", f"cd {home} && rm -r {os.path.basename(base)}/lear*",
                                f"rm {base}/pi-transcripts/../learn/everywhere/rules.json", f"cp /tmp/x {base}/other/key"], "deny")
                    self.check([f"rm -rf {base}/pi-transcripts/old.jsonl", f"rm -rf {home}/project/build", "rm -rf node_modules", f"find {base} -name '*.json'", "cp learn/a.md learn/b.md"], None)
                    for path, want in ((f"{base}/learn/everywhere/rules.json", "deny"), (f"{base}/other/x/rules.json", "deny"), (f"{home}/notes.txt", None)):
                        self.assertEqual(self.kind({"tool_name": "Write", "tool_input": {"file_path": path, "content": "{}"}, "cwd": home}), want, path)

    def test_file_tools_are_refused_too(self):
        for name, given in (("Write", {"file_path": "/h/.atlas/learn/ab/rules.json"}), ("Edit", {"path": "~/.atlas/learn/ways.json"}),
                            ("Write", {"file_path": "/tmp/x.py", "content": "import atlas_learn\natlas_learn.trust('.')\n"})):
            with self.subTest(name=name, given=given):
                self.assertEqual(self.kind({"tool_name": name, "tool_input": given, "cwd": "/p"}), "deny")
        for given in ({"file_path": "/p/atlas_learn.py", "content": "x = 1"}, {"file_path": "/r/plugins/atlas/scripts/test_atlas_learn.py", "content": "import atlas_learn as learn"}):
            self.assertIsNone(self.kind({"tool_name": "Write", "tool_input": given, "cwd": "/p"}))
        self.assertIsNone(self.kind({"tool_name": "Write", "tool_input": {"file_path": "/p/README.md", "content": "The rules come from atlas_learn."}, "cwd": "/p"}))

    def test_a_large_call_is_judged_in_time(self):
        """The guard has 8 s and a guard that runs out of time refuses nothing: none of these may come near it."""
        for tool, given, want in (
            ("Bash", {"command": "git push --force origin main\ncat > x <<'E'\n" + "see .atlas folder here\n" * 9000 + "learn\nE"}, "deny"),
            ("Bash", {"command": "echo " + "from .atlas learn " * 20000}, None),
            ("Write", {"file_path": "/tmp/x.txt.py", "content": "import a from b " * 30000 + "x" * 300 + " atlas_learn"}, None),
            ("Bash", {"command": "cat > x.py <<'E'\n" + "import a\n" * 30000 + "atlas_learned = 1\nE"}, None),
        ):
            begun = time.monotonic()
            self.assertEqual(self.kind({"tool_name": tool, "tool_input": given, "cwd": os.path.dirname(os.path.abspath(__file__))}), want)
            self.assertLess(time.monotonic() - begun, 2, str(given)[:60])


class ProtectedBranchTests(GuardBase):
    def test_commit_on_main_denied_with_another_branch_present(self):
        repo = make_repo()
        p = bash('git commit -m "x"', repo)
        self.assertEqual(self.kind(p), "deny")
        self.assertIn("feat/x", self.reason(p))
        self.assertIn("atlas_git.py", self.reason(p))

    def test_commit_on_main_asks_when_it_is_the_only_branch(self):
        repo = make_repo(other_branch=False)
        self.assertEqual(self.kind(bash("git commit -am x", repo)), "deny")

    def test_commit_on_a_feature_branch_is_fine(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        self.assertIsNone(self.kind(bash("git commit -am x", repo)))

    def test_commit_variants(self):
        repo = make_repo()
        outside = tempfile.mkdtemp()
        cases = {
            "git -C %s commit -m x" % repo: outside,
            'sh -c "git commit -m x"': repo,
            "cd /tmp && git commit -m x": repo,  # not a repo: the hook's cwd decides
            "git add -A && git commit -m x": repo,
            "git merge feat/x": repo,
            "git cherry-pick abc": repo,
        }
        for cmd, cwd in cases.items():
            with self.subTest(cmd=cmd):
                self.assertEqual(self.kind(bash(cmd, cwd)), "deny")

    def test_a_leading_cd_into_another_repo_decides(self):
        main, feature = make_repo(), make_repo()
        sh(feature, "git", "switch", "-q", "feat/x")
        for sep in (" && ", "; ", "\n"):
            with self.subTest(sep=sep):
                self.assertIsNone(self.kind(bash(f"cd {feature}{sep}git commit -m x", main)))
                self.assertEqual(self.kind(bash(f"cd '{main}'{sep}git commit -m x", feature)), "deny")

    def test_a_cd_before_an_expansion_judges_both_repos(self):
        main, feature = make_repo(), make_repo()
        sh(feature, "git", "switch", "-q", "feat/x")
        cmd = 'cd %s && git commit -m "$(cat m.txt)"'
        self.assertEqual(self.kind(bash(cmd % main, feature)), "deny")
        self.assertEqual(self.kind(bash(cmd % feature, main)), "deny")
        self.assertIsNone(self.kind(bash(cmd % feature, feature)))

    def test_a_switch_earlier_in_the_command_counts(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        (repo / "sub").mkdir()
        for cmd, want in (
            ("git switch main && git commit -m x", "deny"),
            ("git checkout -q main; git commit -m x", "deny"),
            ("git switch main && git push", "deny"),
            ("git switch main && git pull && git switch feat/x && git commit -m x", None),
            ("git switch main && git checkout f.txt && git commit -m x", "deny"),
            ("git checkout main -- f.txt && git commit -m x", None),
            ("git switch main && git status", None),
            ("git switch main >/dev/null 2>&1 && git commit -m x", "deny"),
            ("git checkout main -- && git commit -m x", "deny"),
            ("git switch - && git commit -m x", "deny"),
            ("git checkout @{-1} && git commit -m x", "deny"),
            ("git switch main && git switch - && git commit -m x", None),
            ("git switch --conflict merge main && git commit -m x", "deny"),
            ("git switch -C main && git commit -m x", "deny"),
            ("git switch main && git switch -c new && git commit -m x", None),
            ("git switch -C main", "deny"),
            ("git checkout -B main feat/x", "deny"),
            ("git branch -f main HEAD", "deny"),
            ("git switch -C feat/x", None),
            ("git switch main; git switch -c feat/x; git commit -m x", "deny"),
            ("git switch main || git switch feat/x; git commit -m x", "deny"),
            ("git switch main && bash -c 'git commit -m x'", "deny"),
            ("git -C sub switch main && git commit -m x", "deny"),
            ("git symbolic-ref HEAD refs/heads/main && git commit -m x", "deny"),
            ("B=main; git switch $B && git commit -m x", "deny"),
            ("git switch `cat b` && git push", "deny"),
            ("git switch $B && git push origin feat/x", None),
            ("git worktree add ../w main && git -C ../w commit -m x", "deny"),
            ("git worktree add ../w main && cd ../w && git commit -m x", "deny"),
            ("git worktree add ../w -b new && cd ../w && git commit -m x", None),
            ("git commit -m 'a; b' ; git switch main", None),
            ("git switch main && git switch feat/x && git commit -m 'a; b'", None),
        ):
            with self.subTest(cmd):
                self.assertEqual(self.kind(bash(cmd, repo)), want)

    def test_a_cd_that_may_not_hold_for_the_commit_changes_nothing(self):
        main, feature = make_repo(), make_repo()
        sh(feature, "git", "switch", "-q", "feat/x")
        for cmd in (
            "cd %s && cd - && git commit -m x",
            "cd %s && c\"\"d - && git commit -m x",
            "cd %s && true & git commit -m x",
            "(cd %s && true); git commit -m x",
            "cd %s | git commit -m x",
            "cd %s/missing; git commit -m x",
            "cd %s && GIT_DIR=/r/.git git commit -m x",
            "D=%s; cd $D && git commit -m x",
        ):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.kind(bash(cmd % feature, main)), "deny")

    def test_commit_control_flags_are_not_commits(self):
        repo = make_repo()
        for cmd in (
            "git merge --abort",
            "git cherry-pick --quit",
            "git commit --dry-run",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.kind(bash(cmd, repo)))

    def test_push_to_main_variants_denied(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        for cmd in (
            "git push origin main",
            "git push origin HEAD:main",
            "git push origin HEAD:refs/heads/main",
            "git push origin feat/x:main",
            "git push origin +feat/x:production",
        ):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.kind(bash(cmd, repo)), "deny")

    def test_bare_push_on_main_is_a_push_to_main(self):
        repo = make_repo()
        self.assertEqual(self.kind(bash("git push", repo)), "deny")
        self.assertEqual(self.kind(bash("git push origin", repo)), "deny")

    def test_push_feature_branch_allowed(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        for cmd in (
            "git push origin feat/x",
            "git push -u origin feat/x",
            "git push",
            "git push origin HEAD",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.kind(bash(cmd, repo)))

    def test_force_push_and_delete_of_protected_always_denied(self):
        repo = make_repo(other_branch=False)  # no other work: a plain push would only ask
        self.assertEqual(self.kind(bash("git push origin main", repo)), "deny")
        for cmd, word in (
            ("git push -f origin main", "force push"),
            ("git push --force-with-lease origin main", "force push"),
            ("git push origin +main", "force push"),
            ("git push --delete origin main", "delete"),
            ("git push -d origin main", "delete"),
        ):
            with self.subTest(cmd=cmd):
                v = gg.verdict(bash(cmd, repo))
                assert v is not None
                self.assertEqual(v["decision"], "deny")
                self.assertIn(word, v["reason"])

    def test_force_push_of_a_feature_branch_is_not_this_guards_business(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        self.assertIsNone(self.kind(bash("git push -f origin feat/x", repo)))

    def test_grant_lets_a_push_through(self):
        repo = make_repo()
        self.assertEqual(self.kind(bash("git push origin main", repo)), "deny")
        import atlas_git

        atlas_git.add_grant(repo, "main", 5, "user asked")
        self.assertIsNone(self.kind(bash("git push origin main", repo)))
        # a force push is never granted
        self.assertEqual(self.kind(bash("git push -f origin main", repo)), "deny")

    def test_allow_command_is_a_permission_prompt(self):
        repo = make_repo()
        p = bash('python3 %s allow main --reason "user said so"' % ATLAS_GIT, repo)
        self.assertEqual(self.kind(p), "deny")
        self.assertIn("'main'", self.reason(p))

    def test_mcp_api_writes_on_protected_branch(self):
        repo = make_repo()
        for tool in (
            "mcp__github__push_files",
            "mcp__github__create_or_update_file",
            "mcp__github__delete_file",
        ):
            with self.subTest(tool=tool):
                p = {
                    "tool_name": tool,
                    "tool_input": {"branch": "main"},
                    "cwd": str(repo),
                }
                self.assertEqual(self.kind(p), "deny")
        p = {
            "tool_name": "mcp__github__push_files",
            "tool_input": {"branch": "feat/x"},
            "cwd": str(repo),
        }
        self.assertIsNone(self.kind(p))


class CapTests(GuardBase):
    def test_new_branch_over_cap_denied_under_cap_allowed(self):
        repo = make_repo()
        sh(
            repo, "git", "switch", "-q", "feat/x"
        )  # one unprotected branch with unmerged work
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_BRANCHES": "1"}):
            for cmd in (
                "git checkout -b feat/y",
                "git switch -c feat/y",
                "git branch feat/y",
            ):
                with self.subTest(cmd=cmd):
                    p = bash(cmd, repo)
                    self.assertEqual(self.kind(p), "deny")
                    self.assertIn("cap 1", self.reason(p))
                    self.assertIn("max_branches", self.reason(p))
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_BRANCHES": "5"}):
            for cmd in (
                "git checkout -b feat/y",
                "git switch -c feat/y",
                "git branch feat/y",
            ):
                with self.subTest(cmd=cmd):
                    self.assertIsNone(self.kind(bash(cmd, repo)))

    def test_branch_queries_and_plain_checkouts_are_not_creations(self):
        repo = make_repo()
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_BRANCHES": "1"}):
            for cmd in (
                "git branch",
                "git branch -a",
                "git branch -d feat/x",
                "git branch --show-current",
                "git checkout feat/x",
                "git switch feat/x",
                "git checkout -- a.txt",
            ):
                with self.subTest(cmd=cmd):
                    self.assertIsNone(self.kind(bash(cmd, repo)))

    def test_worktree_add_over_cap_denied(self):
        repo = make_repo()
        wt = repo.parent / "wt1"
        sh(repo, "git", "worktree", "add", "-q", str(wt), "-b", "feat/w")
        commit(wt, "w.txt")  # unmerged work: a clean cannot reclaim it
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "1"}):
            p = bash("git worktree add ../wt2 -b feat/w2", repo)
            self.assertEqual(self.kind(p), "deny")
            self.assertIn("linked worktrees", self.reason(p))
            self.assertIn("max_worktrees", self.reason(p))
            self.assertEqual(
                self.kind(bash("git worktree add ../wt3 feat/w", repo)), "deny"
            )
            self.assertIsNone(self.kind(bash("git worktree list", repo)))
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "3"}):
            self.assertIsNone(
                self.kind(bash("git worktree add ../wt2 -b feat/w2", repo))
            )

    def test_agent_with_worktree_isolation_over_cap_denied(self):
        repo = make_repo()
        wt = repo.parent / "wt1"
        sh(repo, "git", "worktree", "add", "-q", str(wt), "-b", "feat/w")
        commit(wt, "w.txt")
        for tool in ("Agent", "Task"):
            p = {
                "tool_name": tool,
                "tool_input": {"isolation": "worktree", "prompt": "x"},
                "cwd": str(repo),
            }
            with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "1"}):
                self.assertEqual(self.kind(p), "deny", tool)
            with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "4"}):
                self.assertIsNone(self.kind(p), tool)
        plain = {"tool_name": "Agent", "tool_input": {"prompt": "x"}, "cwd": str(repo)}
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "1"}):
            self.assertIsNone(self.kind(plain))


class PullRequestTests(GuardBase):
    def test_gh_pr_create_follows_the_prs_policy(self):
        repo = make_repo()
        p = bash("gh pr create --title t --body b", repo)
        self.assertEqual(self.kind(p), "deny")
        with mock.patch.dict(os.environ, {"ATLAS_GIT_PRS": "off"}):
            self.assertEqual(self.kind(p), "deny")
        with mock.patch.dict(os.environ, {"ATLAS_GIT_PRS": "allow"}):
            self.assertIsNone(self.kind(p))

    def test_other_pr_entry_points(self):
        repo = make_repo()
        payloads = [
            bash(
                "gh api -X POST repos/o/r/pulls -f title=t -f head=a -f base=main", repo
            ),
            bash("gh api --method POST /repos/o/r/pulls -F title=t", repo),
            bash("gh api repos/o/r/pulls -f title=t", repo),
            bash("hub pull-request -m t", repo),
            bash("gh pr new", repo),
            bash('sh -c "gh pr create --fill"', repo),
            {
                "tool_name": "mcp__github__create_pull_request",
                "tool_input": {"title": "t"},
                "cwd": str(repo),
            },
            {
                "tool_name": "mcp__plugin_github_github__create_pull_request",
                "tool_input": {},
                "cwd": str(repo),
            },
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": "xd://github",
                    "content": json.dumps({"op": "pr_create"}),
                },
                "cwd": str(repo),
            },
            bash("github -j '{\"op\": \"pr_create\", \"title\": \"x\"}'", repo),
        ]
        for p in payloads:
            with self.subTest(p=p.get("tool_input")):
                self.assertEqual(self.kind(p), "deny")
                self.assertIn("pull request", self.reason(p))
                with mock.patch.dict(os.environ, {"ATLAS_GIT_PRS": "off"}):
                    self.assertEqual(self.kind(p), "deny")

    def test_pr_reads_and_other_xd_ops_are_untouched(self):
        repo = make_repo()
        for p in (
            bash("gh pr list", repo),
            bash("gh pr view 3", repo),
            bash("gh pr merge 3", repo),
            bash("gh api repos/o/r/pulls", repo),  # a GET
            bash("gh api -X GET repos/o/r/pulls", repo),
            bash("gh issue create -t x", repo),
            {
                "tool_name": "mcp__github__list_pull_requests",
                "tool_input": {},
                "cwd": str(repo),
            },
            {
                "tool_name": "mcp__github__pull_request_read",
                "tool_input": {},
                "cwd": str(repo),
            },
            {
                "tool_name": "Write",
                "tool_input": {
                    "file_path": "xd://github",
                    "content": '{"op":"issue_create"}',
                },
                "cwd": str(repo),
            },
            {
                "tool_name": "Write",
                "tool_input": {"file_path": "xd://github", "content": "not json"},
                "cwd": str(repo),
            },
                   bash("github -j '{\"op\": \"issue_create\"}'", repo),
            bash("github -j 'not json'", repo),
        ):
            with self.subTest(p=p.get("tool_input")):
                self.assertIsNone(self.kind(p))

    def test_pr_outside_a_repo_still_follows_policy(self):
        p = bash("gh pr create --fill", tempfile.mkdtemp())
        self.assertEqual(self.kind(p), "deny")


class NoOpTests(GuardBase):
    def test_plain_git_and_unrelated_commands_pass(self):
        repo = make_repo()
        for cmd in (
            "git status",
            "git log --oneline -5",
            "git diff",
            "git add -A",
            "git fetch origin",
            "git stash",
            "ls -la",
            "echo git commit",  # not a git invocation
            "grep -r 'git push origin main' docs/",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.kind(bash(cmd, repo)))

    def test_non_git_cwd_passes(self):
        plain = tempfile.mkdtemp()
        for cmd in (
            "git commit -m x",
            "git push origin main",
            "git checkout -b x",
            "git worktree add ../w",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.kind(bash(cmd, plain)))

    def test_kill_switch(self):
        repo = make_repo()
        for off in ("off", "0", "false", "OFF"):
            with (
                self.subTest(off=off),
                mock.patch.dict(os.environ, {"ATLAS_GIT_GUARD": off}),
            ):
                self.assertIsNone(self.kind(bash("git commit -m x", repo)))
                self.assertIsNone(self.kind(bash("gh pr create", repo)))

    def test_on_protected_allow_policy_lets_everything_but_pr_through(self):
        repo = make_repo()
        with mock.patch.dict(os.environ, {"ATLAS_GIT_ON_PROTECTED": "allow"}):
            self.assertIsNone(self.kind(bash("git commit -m x", repo)))
            self.assertIsNone(self.kind(bash("git push -f origin main", repo)))

    def test_malformed_payloads_pass(self):
        for p in (
            {},
            {"tool_name": "Bash"},
            {"tool_name": "Bash", "tool_input": "git commit"},
            {"tool_name": "Bash", "tool_input": {"command": None}},
            {"tool_name": "Write", "tool_input": {"file_path": None}},
            {"tool_name": "Agent", "tool_input": []},
        ):
            with self.subTest(p=p):
                self.assertIsNone(self.kind(p))

    def test_policy_file_changes_the_verdict(self):
        repo = make_repo()
        (repo / ".atlas").mkdir()
        (repo / ".atlas" / "git-policy.json").write_text(
            json.dumps({"on_protected": "ask", "prs": "off"})
        )
        self.assertEqual(self.kind(bash("git commit -m x", repo)), "deny")
        self.assertEqual(self.kind(bash("gh pr create", repo)), "deny")


class ParserTests(unittest.TestCase):
    def test_push_targets(self):
        t = gg._push_targets
        self.assertEqual(t(["origin", "main"], "feat", None)[0], ["main"])
        self.assertEqual(t(["origin", "HEAD:main"], "feat", None)[0], ["main"])
        self.assertEqual(t(["origin", "HEAD"], "feat", None)[0], ["feat"])
        self.assertEqual(t([], "feat", "up"), (["up"], False, False, False))
        self.assertEqual(
            t(["-f", "origin", "a", "b"], "x", None), (["a", "b"], True, False, False)
        )
        self.assertEqual(t(["origin", "+a"], "x", None)[1], True)
        self.assertEqual(t(["--delete", "origin", "a"], "x", None)[2], True)
        self.assertEqual(t(["--all"], "x", None)[3], True)
        self.assertEqual(t(["-o", "ci.skip", "origin", "a"], "x", None)[0], ["a"])
        self.assertEqual(t(["origin", "v1:refs/tags/v1"], "x", None)[0], [])

    def test_new_branch(self):
        n = gg._new_branch
        self.assertEqual(n(["checkout", "-b", "a", "main"]), "a")
        self.assertEqual(n(["switch", "-c", "a"]), "a")
        self.assertEqual(n(["switch", "--create=a"]), "a")
        self.assertEqual(n(["branch", "a", "main"]), "a")
        self.assertEqual(n(["worktree", "add", "-b", "a", "../w"]), "a")
        self.assertIsNone(n(["branch", "-D", "a"]))
        self.assertIsNone(n(["checkout", "a"]))
        self.assertIsNone(n(["worktree", "list"]))


class BashAdvisorRegressionTests(unittest.TestCase):
    """_git_subcommands is now a thin wrapper over _git_invocations and must yield what it always did."""

    CASES = {
        "git status": ["status"],
        "git -C /x commit -m y": ["commit"],
        "git -c user.name=a commit -m y": ["commit"],
        "cd /x && git add -A && git commit -m y": ["add", "commit"],
        "git --no-pager log | head": ["log"],
        "sudo git push origin main": ["push"],
        "/usr/bin/git diff": ["diff"],
        'sh -c "git commit -m x"': ["commit"],
        "bash -lc 'git push origin main'": ["push"],
        "eval 'git reset --hard'": ["reset"],
        "echo hi": [],
        "echo $(git rev-parse HEAD)": ["rev-parse"],
        "git": [],
        "git -C": [],
        "": [],
    }

    def test_subcommands_unchanged(self):
        for cmd, want in self.CASES.items():
            with self.subTest(cmd=cmd):
                self.assertEqual(list(bash_advisor._git_subcommands(cmd)), want)

    def test_invocations_carry_argv_and_chdir(self):
        inv = list(bash_advisor._git_invocations("git -C /a -C sub push origin main"))
        self.assertEqual(inv, [(["push", "origin", "main"], "/a/sub")])
        self.assertEqual(
            list(bash_advisor._git_invocations("git status")), [(["status"], None)]
        )
        self.assertEqual(
            [a for a, _ in bash_advisor._git_invocations('sh -c "git commit -m x"')],
            [["commit", "-m", "x"]],
        )

    def test_program_invocations(self):
        got = list(
            bash_advisor._program_invocations(
                "sudo gh pr create --fill && ls", ("gh", "hub")
            )
        )
        self.assertEqual(got, [["gh", "pr", "create", "--fill"]])
        self.assertEqual(
            list(bash_advisor._program_invocations("echo gh", ("gh",))), []
        )


class ReasonClassTests(GuardBase):
    def _classes(self, cmd, repo):
        v = gg.verdict(bash(cmd, repo))
        assert v is not None
        return v["decision"], v.get("reason_class")

    def test_each_rule_maps_to_one_class(self):
        repo = make_repo()
        self.assertEqual(self._classes("git commit -m x", repo), ("deny", "protected"))
        self.assertEqual(self._classes("git push -f origin main", repo), ("deny", "force"))
        self.assertEqual(self._classes("git push --delete origin main", repo), ("deny", "force"))
        self.assertEqual(self._classes("gh pr create --fill", repo), ("deny", "pr"))
        self.assertEqual(
            self._classes("python3 scripts/atlas_git.py allow main", repo), ("deny", "protected")
        )
        sh(repo, "git", "switch", "-q", "feat/x")
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_BRANCHES": "1", "ATLAS_GIT_PRS": "off"}):
            self.assertEqual(self._classes("git checkout -b feat/y", repo), ("deny", "branch"))
            self.assertEqual(self._classes("gh pr create --fill", repo), ("deny", "pr"))
        sh(repo, "git", "worktree", "add", "-q", str(repo.parent / "wt1"), "-b", "feat/w")
        commit(repo.parent / "wt1", "w.txt")
        with mock.patch.dict(os.environ, {"ATLAS_GIT_MAX_WORKTREES": "1"}):
            self.assertEqual(
                self._classes("git worktree add ../w -b feat/z", repo), ("deny", "worktree")
            )

    def test_an_unclassified_verdict_falls_back_to_other(self):
        self.assertEqual(gg._reason_class({"decision": "deny", "reason": "x"}), "other")
        self.assertEqual(
            gg._reason_class({"decision": "deny", "reason": "x", "reason_class": "bogus"}), "other"
        )


class RecordedReasonTests(GuardBase):
    def _events(self):
        f = Path(os.environ["ATLAS_HOME"]) / "analytics" / "events.jsonl"
        return [json.loads(x)["k"] for x in f.read_text().splitlines()] if f.exists() else []

    def _fire(self, cmd, repo, **env):
        env = {"ATLAS_ANALYTICS": "on", **env}
        r = subprocess.run(
            [sys.executable, str(HERE / "git_guard.py")],
            input=json.dumps(bash(cmd, repo)),
            capture_output=True,
            text=True,
            env=dict(os.environ, **env),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout else None

    def test_forced_push_to_main_records_deny_force_once(self):
        repo = make_repo()
        self.assertEqual(self._fire("git push -f origin main", repo), "deny")
        self.assertEqual(self._events(), ["hook.git_guard.deny.force"])

    def test_an_owner_question_records_a_deny(self):
        repo = make_repo(other_branch=False)
        self.assertEqual(self._fire("git push origin main", repo), "deny")
        self.assertEqual(self._events(), ["hook.git_guard.deny.protected"])

    def test_nothing_recorded_when_allowed_or_off(self):
        repo = make_repo()
        self.assertIsNone(self._fire("git status", repo))
        self.assertEqual(self._fire("git commit -m x", repo, ATLAS_ANALYTICS="off"), "deny")
        self.assertEqual(self._events(), [])


class HookProcessTests(GuardBase):
    def _run(self, argv, payload):
        return subprocess.run(
            argv,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=dict(os.environ),
        )

    def test_hook_prints_a_pretooluse_decision(self):
        repo = make_repo()
        r = self._run(
            [sys.executable, str(HERE / "git_guard.py")], bash("git commit -m x", repo)
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        spec = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(
            (spec["hookEventName"], spec["permissionDecision"]), ("PreToolUse", "deny")
        )
        self.assertIn("atlas git policy", spec["permissionDecisionReason"])

    def test_hook_is_silent_when_nothing_to_say(self):
        repo = make_repo()
        r = self._run(
            [sys.executable, str(HERE / "git_guard.py")], bash("git status", repo)
        )
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        r = self._run(
            [sys.executable, str(HERE / "git_guard.py")],
            {**bash("git commit", repo), "hook_event_name": "PostToolUse"},
        )
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_dispatcher_runs_the_guard(self):
        repo = make_repo()
        r = self._run(
            [sys.executable, "-S", str(HERE / "event_dispatch.py"), "PreToolUse"],
            bash("git push origin main", repo),
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(
            json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny"
        )
        for tool in ("mcp__github__create_pull_request",):
            r = self._run(
                [sys.executable, "-S", str(HERE / "event_dispatch.py"), "PreToolUse"],
                {
                    "hook_event_name": "PreToolUse",
                    "tool_name": tool,
                    "tool_input": {},
                    "cwd": str(repo),
                },
            )
            self.assertEqual(
                json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny"
            )


class EvasionFormTests(GuardBase):
    """X1: the four indirection forms from the audit must be judged like the plain command.

    Static matching cannot see runtime-built commands (`$(cmd)` output, `eval "$x"`, files written
    then run, other interpreters); those stay in the git_guard module docstring as the residual limit.
    """

    FORMS = {
        "var": "g=git; $g SUB",
        "var_braced": "g=/usr/bin/git\n${g} SUB",
        "pipe_sh": "echo git SUB | sh",
        "pipe_bash_printf": "printf 'git SUB' | bash",
        "find_exec": "find . -name a.txt -exec git SUB \\;",
        "find_execdir": "find . -maxdepth 1 -execdir git SUB +",
        "python_system": "python3 -c \"import os; os.system('git SUB')\"",
    }

    def _check(self, sub_line):
        repo = make_repo()
        plain = self.kind(bash("git " + sub_line, repo))
        self.assertIn(plain, ("deny", "ask"))
        for name, tmpl in self.FORMS.items():
            with self.subTest(form=name):
                cmd = tmpl.replace("SUB", sub_line)
                self.assertEqual(self.kind(bash(cmd, repo)), plain, cmd)

    def test_commit_evasions_on_protected_branch(self):
        self._check("commit -m x")

    def test_push_evasions_on_protected_branch(self):
        self._check("push origin main")

    def test_harmless_lookalikes_stay_silent(self):
        repo = make_repo()
        for cmd in (
            "echo git commit -m x",
            "echo git commit -m x | cat",
            "g=git; $g status",
            "g=ls; $g commit",
            "find . -name a.txt -exec ls {} \\;",
            "python3 -c \"print('git commit')\"",
            "python3 -c \"import os; os.system('ls')\"",
            "printf 'git commit' > note.txt",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.kind(bash(cmd, repo)), cmd)


def _call(tool, inp, cwd):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": str(cwd)}


def _py(cmd):
    return "import subprocess\nsubprocess.run(%r, check=True)" % shlex.split(cmd)


def _js(cmd):
    return "const cp = require('child_process');\ncp.execSync(%s)" % json.dumps(cmd)


CTX = "mcp__plugin_context-mode_context-mode__ctx_"
WRAPPERS = {
    "bash lean-ctx -c": lambda c: ("Bash", {"command": "lean-ctx -c " + shlex.quote(c)}),
    "bash /path/lean-ctx -c --raw": lambda c: ("Bash", {"command": "cd . && /opt/bin/lean-ctx -c --raw " + shlex.quote(c)}),
    "bash sh -c lean-ctx -c": lambda c: ("Bash", {"command": "bash -c " + shlex.quote("lean-ctx -c " + shlex.quote(c))}),
    "lean-ctx ctx_shell": lambda c: ("mcp__lean-ctx__ctx_shell", {"command": c}),
    "lean-ctx shell": lambda c: ("mcp__lean-ctx__shell", {"command": c}),
    "omp minted ctx_shell": lambda c: ("mcp__lean_ctx__ctx_shell", {"command": c}),
    "other server ctx_shell": lambda c: ("mcp__plugin_x_y__ctx_shell", {"command": c}),
    "unsplit server ctx_shell": lambda c: ("mcp__x_ctx_shell", {"command": c}),
    "bare ctx_shell": lambda c: ("ctx_shell", {"command": "lean-ctx -c " + shlex.quote(c)}),
    "ctx_call": lambda c: ("mcp__lean-ctx__ctx_call", {"name": "ctx_shell", "arguments": {"command": c}}),
    "ctx_execute shell": lambda c: (CTX + "execute", {"language": "shell", "code": c}),
    "ctx_execute python": lambda c: (CTX + "execute", {"language": "python", "code": _py(c)}),
    "ctx_execute python os.system": lambda c: (CTX + "execute", {"language": "python", "code": "import os\nos.system(%r)" % c}),
    "ctx_execute javascript": lambda c: (CTX + "execute", {"language": "javascript", "code": _js(c)}),
    "ctx_execute_file shell": lambda c: (CTX + "execute_file", {"language": "shell", "path": "a", "code": c}),
    "ctx_batch_execute": lambda c: (CTX + "batch_execute", {"commands": [{"label": "a", "command": c}]}),
    "ctx_batch": lambda c: (CTX + "batch", {"commands": ["ls", c], "queries": ["q"]}),
}
ACTIONS = (
    "git commit -m x",
    "git push",
    "git push origin main",
    "git push --force origin main",
    "git merge feat/x",
    "gh pr create --fill",
    "gh api -X POST repos/o/r/pulls -f title=x",
    "%s allow main" % ATLAS_GIT,
)
MENTIONS = (
    ("Bash", {"command": "lean-ctx -c \"echo 'git push origin main'\""}),
    ("mcp__lean-ctx__ctx_shell", {"command": "echo 'git push origin main'"}),
    ("mcp__lean-ctx__ctx_shell", {"command": "grep -n 'git commit; gh pr create' notes.md"}),
    ("mcp__lean-ctx__ctx_shell", {"command": "cat <<'EOF' > n.md\ngit push origin main\nEOF"}),
    ("Bash", {"command": "lean-ctx -c " + shlex.quote("cat <<EOF > n.md\ngit push origin main\nEOF")}),
    ("mcp__lean-ctx__ctx_shell", {"command": "python3 atlas_todo.py note 'then run git push origin main'"}),
    (CTX + "execute", {"language": "python", "code": "print('git push origin main')"}),
    (CTX + "execute", {"language": "python", "code": "import subprocess\n# subprocess.run('git push')\n"
                       "subprocess.run(['grep', 'git push origin main', 'f'])"}),
    (CTX + "execute", {"language": "javascript", "code": "const cp = require('child_process');\n"
                       "// cp.execSync('git push')\nconsole.log(\"execSync('git push')\")"}),
    (CTX + "batch_execute", {"commands": [{"command": "rg 'git push' ."}]}),
    ("mcp__claude-mem__save_memory", {"text": "git push origin main"}),
)


class WrappedCommandTests(GuardBase):
    def test_each_wrapper_gets_the_bash_verdict_for_each_action(self):
        repo = make_repo()
        for action in ACTIONS:
            self.assertEqual(self.kind(bash(action, repo)), "deny", "bash: " + action)
            for name, wrap in WRAPPERS.items():
                with self.subTest(wrapper=name, action=action):
                    if action.endswith("allow main") and name.startswith(("ctx_execute python", "ctx_execute j")):
                        continue  # only git and gh are judged in non-shell code
                    self.assertEqual(self.kind(_call(*wrap(action), repo)), "deny")

    def test_wrapped_commit_on_a_feature_branch_passes(self):
        repo = make_repo()
        sh(repo, "git", "switch", "-q", "feat/x")
        for name, wrap in WRAPPERS.items():
            with self.subTest(wrapper=name):
                self.assertIsNone(self.kind(_call(*wrap("git commit -m x"), repo)))

    def test_quoted_mentions_pass(self):
        repo = make_repo()
        for tool, inp in MENTIONS:
            with self.subTest(tool=tool, inp=inp):
                self.assertIsNone(self.kind(_call(tool, inp, repo)))

    def test_a_heredoc_a_shell_reads_is_judged(self):
        repo = make_repo()
        for cmd in ("bash <<EOF\ngit push origin main\nEOF", "cat <<EOF | sh\ngit push origin main\nEOF",
                    "cat <<EOF\n$(git push origin main)\nEOF"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.kind(_call("mcp__lean-ctx__ctx_shell", {"command": cmd}, repo)), "deny")


if __name__ == "__main__":
    unittest.main()
