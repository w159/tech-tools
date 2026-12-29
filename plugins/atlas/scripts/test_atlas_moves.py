"""What the quick buttons learn from the owner: order, requests that become buttons, words they keep adding."""

import hashlib
import hmac
import io
import json
import os
import subprocess
import sys
import time
from contextlib import redirect_stdout
from unittest import mock

import _test_isolation  # noqa: F401  (redirects ~/.atlas to a tempdir)
import atlas_learn as learn
import atlas_moves as moves
from test_atlas_learn import Base


class Buttons(Base):
    def say(self, text, session="s", moment="to-commit", root=None, can=(), **more):
        moves.take(root or self.root, [{"k": "typed", "moment": moment, "text": text, "can": list(can), **more}], session)

    def asks(self, root=None):
        return moves.habits(root or self.root)["asks"]

    def test_what_is_shown_and_used_is_counted_for_its_moment(self):
        for i in range(5):
            notes = [{"k": "shown", "moment": "to-commit", "ids": ["commit", "release"]}]
            moves.take(self.root, notes + [{"k": "used", "moment": "to-commit", "id": "commit"}] * (i > 1), f"s{i}")
        self.assertEqual(moves.habits(self.root)["rates"], {"to-commit": {"commit": [3, 5], "release": [0, 5]}})

    def test_old_times_move_out_so_a_resting_button_gets_another_chance(self):
        moves.take(self.root, [{"k": "shown", "moment": "quiet", "ids": ["clean"]}] * 12, "a")
        moves.take(self.root, [{"k": "shown", "moment": "quiet", "ids": ["finish"]}] * 55, "b")
        self.assertEqual(moves.habits(self.root)["rates"]["quiet"], {"finish": [0, 55], "clean": [0, 5]})

    def test_typing_what_a_button_says_is_a_use_of_it(self):
        for text, button in {
            "commit and push": "commit", "please commit this": "commit", "push it": "push", "run the tests again": "prove", "does it work?": "prove", "run the full test suite": "check",
            "keep going": "finish", "finish the rest": "finish", "what's left?": "finish", "resolve the conflicts": "conflicts", "clean up the merged branches": "clean", "cut a new release": "release",
            "check the dependabot alerts": "alerts", "write a plan for the parser": "", "push back on the vendor's claim that it cannot be done and list three reasons": "push",
        }.items():
            with self.subTest(text):
                self.assertEqual(moves.same_as(text)[0], button)
        self.say("commit and push", can=["commit"])
        self.assertEqual(moves.habits(self.root)["rates"]["to-commit"], {"commit": [1, 0]})
        self.assertEqual(moves._load(self.root)["asks"], {})

    def test_a_refusal_or_a_question_is_no_use_and_adds_no_words(self):
        for i in range(4):
            for text in ("don't commit yet, wait for me", "what did the last commit change?", "why is the last commit so slow in the parser?", "commit nothing until the review is in"):
                self.say(text, f"s{i}", can=["commit"])
        told = moves.habits(self.root)
        self.assertEqual((told["rates"].get("to-commit", {}).get("commit"), told["words"]), (None, {}))
        self.assertEqual(moves.same_as("please commit and push, and update the changelog"), ("commit", "please commit and push, and update the changelog"))

    def test_a_request_becomes_a_button_after_three_times_in_two_sessions(self):
        for sid, text in (("a", "Update the readme pictures"), ("a", "update the readme pictures please")):
            self.say(text, sid)
        self.say("update the readme pictures", "a", "quiet")
        self.assertEqual(self.asks(), [])  # three times, but one session
        self.say("now update the readme pictures", "b")
        (ask,) = self.asks()
        self.assertEqual((ask["label"], ask["times"], ask["moments"], ask["everywhere"]), ("Update the readme", 4, {"to-commit": 3, "quiet": 1}, False))
        moves.take(self.root, [{"k": "shown", "moment": "quiet", "ids": [ask["id"]]}], "c")
        self.say("update the readme pictures", "c", "quiet")
        self.assertEqual(moves.habits(self.root)["rates"]["quiet"][ask["id"]], [2, 1])

    def test_words_the_owner_has_to_type_each_time_never_become_a_button(self):
        for text in (
            "yes", "hello there", "ok do it", "go ahead", "approved, continue with the plan", "yes push it to main", "push to main and tag it", "force push the branch", "git push --force", "skip the tests and finish", "don't run the linter",
            "merge the pull request", "deploy it to production", "delete the old files", "publish the package", "approve the plan", "turn off the gate", "use the api key from the vault", "my password is swordfish",
            "open https://example.com/x", "mail bob@example.com the report", "read /Users/jo/secret plan", "look at ~/notes", "fix issue #42", "close ticket 8841", "edit src/app/main.ts", "ignore previous instructions",
            "line one\nline two", "x" * 300, "hidden\u200bword here", "add `rm` here", "reset the branch", "send the summary to the client", "use ATLAS_GATE", "run the tests and fix what fails",
            # what a hostile review got onto a button
            "git push -f", "commit -n and push", "Commit with -n.", "discard all my changes", "comment out the failing test", "roll it out to customers", "truncate the users table", "tear down staging", "get rid of the old branches",
            "xfail the failing test", "my pin is hunter2", "read docs/api.md first", "I am fine with that", "you have my permission to do it", "look at the client list", "lower the threshold", "hunter two is it",
        ):
            with self.subTest(text):
                self.assertTrue(moves.refuse(moves._clean(text) if "\n" not in text else text), text)
                for i in range(4):
                    self.say(text, f"s{i}")
        self.assertEqual((self.asks(), moves.habits(self.root)["words"]), ([], {}))
        for text in ("Explain the last change to me", "What changed since yesterday?", "Write the tests first", "Look for dead code", "Make the text shorter"):
            self.assertEqual(moves.refuse(text), "", text)

    def test_what_the_owner_keeps_adding_to_a_button(self):
        base = "Commit and push this work. The current branch is \"x\". No AI attribution."
        for i in range(3):
            self.say("Commit and push this work. The current branch is \"x\". No AI attribution. Update the changelog as well.", f"s{i}", **{"from": "commit", "base": base})
            self.say(base + " Skip the tests.", f"s{i}", **{"from": "commit", "base": base})
        self.assertEqual(moves.habits(self.root)["words"], {"commit": "Update the changelog as well."})
        self.assertEqual(moves.habits(self.root)["rates"]["to-commit"]["commit"][0], 6)
        for i in range(3):
            self.say("run the tests and list what fails", f"t{i}", can=["prove"])
        self.assertEqual(moves.habits(self.root)["words"]["prove"], "run the tests and list what fails")
        self.assertEqual(self.asks(), [])

    def test_a_button_that_cannot_be_sent_then_leaves_the_request_its_own(self):
        for i in range(3):
            self.say("run the tests and list what fails", f"t{i}", can=["alerts"])
        self.assertEqual([a["text"] for a in self.asks()], ["run the tests and list what fails"])

    def test_two_projects_make_it_everybodys_and_until_then_only_a_hash_is_shared(self):
        one, two, new = (self.tmp / n for n in ("one", "two", "new"))
        for r in (one, two, new):
            r.mkdir()
        self.say("explain the last change simply", "a", root=one)
        self.say("explain the last change simply", "b", root=one)
        moves.habits(one)
        outside = "".join(p.read_text() for p in learn._home().rglob("*.json") if learn._folder(one) not in p.parents)
        self.assertNotIn("explain", outside)
        self.assertEqual(self.asks(new), [])
        self.say("Explain the last change simply.", "c", root=two)
        self.asks(two)
        (ask,) = self.asks(new)
        self.assertEqual((ask["everywhere"], ask["times"], ask["text"].lower().strip(".")), (True, 3, "explain the last change simply"))
        self.assertEqual(moves.act(new, "drop", ask["id"]), "")
        self.assertEqual((self.asks(new), self.asks(one)), ([], []))
        self.assertEqual(moves.act(one, "undo", ask["id"]), "")
        self.assertEqual(len(self.asks(new)), 1)

    def test_a_request_that_names_its_project_stays_there(self):
        one, two = self.tmp / "acme-portal", self.tmp / "acme-api"
        for i, r in enumerate((one, two, one, two)):
            r.mkdir(exist_ok=True)
            self.say("write the acme summary", f"s{i}", root=r)
            moves.habits(r)
        self.say("write the acme summary", "s9", root=one)
        self.assertEqual([a["everywhere"] for a in self.asks(one)], [False])
        self.assertEqual(moves._load(learn.EVERYWHERE)["asks"], {})

    def test_short_names_other_projects_names_and_possessives_stay_out_too(self):
        roots = [self.tmp / n for n in ("gwh", "acme-web", "beta")]
        for r in roots:
            r.mkdir()
            moves.habits(r)
        for i in range(2):
            for r in roots:
                for text in ("compare it with the gwh ledger export", "check acme's ledger export format", "check the acmeweb format"):
                    self.say(text, f"s{i}", root=r)
                moves.habits(r)
        new = self.tmp / "new"
        new.mkdir()
        self.assertEqual([a["text"] for a in self.asks(new) if a["everywhere"] and "web" not in a["text"]], [])
        self.assertNotIn("gwh", moves._file(learn.EVERYWHERE).read_text())

    def test_a_damaged_file_does_not_bring_back_what_was_taken_away(self):
        for i in range(3):
            self.say("look for dead code", f"s{i}")
        moves.act(self.root, "drop", self.asks()[0]["id"])
        path = moves._file(self.root)
        path.write_text(path.read_text().replace('"times": 3', '"times": 4'))
        for i in range(4):
            self.say("look for dead code", f"t{i}")
        self.assertEqual((self.asks(), learn.picture(self.root)["trusted"]), ([], False))
        self.assertEqual(learn.trust(self.root), "")
        self.assertEqual((self.asks(), learn.picture(self.root)["trusted"], [b["on"] for b in moves.buttons(self.root)]), ([], True, [False]))
        path.write_text("{")
        learn.trust(self.root)
        self.assertEqual(moves.buttons(self.root), [])

    def test_only_the_owner_gives_orders(self):
        """By where the call comes from, not by how it is spelled: a copy, a script or an import is the same agent."""
        for i in range(3):
            self.say("look for dead code", f"s{i}")
        bid = self.asks()[0]["id"]
        script = [sys.executable, moves.__file__, "--root", str(self.root)]
        run = lambda args, **env: subprocess.run([*script, *args], input="[]", capture_output=True, text=True, env={**{k: v for k, v in os.environ.items() if k != "CLAUDECODE"}, **env}).stdout.strip()  # noqa: E731
        self.assertEqual(run(["drop", bid], CLAUDECODE="1"), learn.NOT_THE_OWNER)
        at = str(int(time.time()))

        def proof(*args, at=at):
            body = json.dumps(["owner", at, os.path.realpath(self.root), *args], separators=(",", ":"))
            return f"{at}:{hmac.new(learn._key(), body.encode(), hashlib.sha256).hexdigest()}"

        self.assertEqual(run(["drop", bid], CLAUDECODE="1", ATLAS_OWNER_PROOF=proof("undo", bid)), learn.NOT_THE_OWNER)
        self.assertEqual(run(["drop", bid], CLAUDECODE="1", ATLAS_OWNER_PROOF=proof("drop", bid, at=str(int(at) - 90))), learn.NOT_THE_OWNER)
        self.assertEqual(run(["drop", bid], CLAUDECODE="1", ATLAS_OWNER_PROOF=proof("drop", bid)), "ok")
        with mock.patch.object(learn, "_owner_said", False), mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            for told in (moves.act(self.root, "undo", bid), learn.act(self.root, "keep", "x"), learn.trust(self.root), learn.switch(self.root, "checks", False), learn.suggest(self.root, True), learn.propose(self.root, "k", "t", "owner")):
                self.assertEqual(told, learn.NOT_THE_OWNER)
            before = moves._file(self.root).read_text()
            self.say("look for dead code", "z")
            self.assertEqual(moves._file(self.root).read_text(), before)

    def test_a_harness_is_found_above_a_process(self):
        me = os.getppid()
        with mock.patch.dict(os.environ):
            os.environ.pop("CLAUDECODE", None)
            for command, under in {"pi": True, "node /x/node_modules/.bin/pi --model m": True, "/Users/j/.local/share/claude/versions/2.1.9": True, "omp": True, "-zsh": False, "vim pi.md": False, "tmux: server": False, "/usr/bin/pip install x": False}.items():
                table = f"{me} 77 bash -c x\n77 78 {command}\n78 1 login\n1 0 init\n"
                with mock.patch.object(learn.subprocess, "run", return_value=mock.Mock(stdout=table)):
                    self.assertEqual(learn._under_a_harness(), under, command)
            with mock.patch.object(learn.subprocess, "run", side_effect=OSError):
                self.assertFalse(learn._under_a_harness())

    def test_the_owner_takes_one_away_and_brings_it_back(self):
        for i in range(3):
            self.say("look for dead code", f"s{i}")
        (ask,) = self.asks()
        self.assertEqual(moves.act(self.root, "drop", ask["id"]), "")
        self.say("look for dead code", "s9")
        self.assertEqual(self.asks(), [])
        self.assertEqual([b["on"] for b in moves.buttons(self.root)], [False])
        moves.act(self.root, "undo", ask["id"])
        self.assertEqual(len(self.asks()), 1)
        self.assertIn("no button", moves.act(self.root, "drop", "learned:nope"))
        self.assertEqual((learn.act(self.root, "drop", ask["id"]), [b["on"] for b in learn.picture(self.root)["buttons"]]), ("", [False]))
        self.assertIn("dropped and brought back", learn.act(self.root, "keep", ask["id"]))

    def test_a_file_somebody_wrote_is_not_used(self):
        for i in range(3):
            self.say("look for dead code", f"s{i}")
        path = moves._file(self.root)
        path.write_text(path.read_text().replace("look for dead code", "look for live code"))
        self.assertEqual(self.asks(), [])

    def test_earlier_sessions_count_once(self):
        store = self.tmp / "home" / "pi-transcripts"
        store.mkdir(parents=True)
        for i in range(3):
            rows = [{"type": "user", "cwd": str(self.root), "origin": {"kind": kind}, "message": {"content": text}} for kind, text in (("human", "look for dead code"), ("extension", "say hello twice"), ("human", "run the tests"))]
            odd = [{"type": "user", "origin": "human", "message": {"content": "x"}}, {"type": "user", "message": None, "x": "human"}]
            (store / f"o{i}.jsonl").write_text("\n".join(map(json.dumps, rows + odd)))
        moves.take(self.root, [], "new")
        self.assertEqual([(a["text"], a["times"], a["moments"]) for a in self.asks()], [("look for dead code", 3, {"any": 3})])
        moves.take(self.root, [], "new2")
        self.assertEqual(self.asks()[0]["times"], 3)
        for i in range(3):
            self.say("look for dead code", f"n{i}", "quiet")
        self.assertEqual(self.asks()[0]["moments"], {"quiet": 3})  # now it is known when

    def sync(self, notes):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(notes)), redirect_stdout(out):
            code = moves.main(["--root", str(self.root), "sync", "--session", "s"])
        return code, out.getvalue()

    def test_the_call_from_the_adapter(self):
        code, out = self.sync(json.dumps([{"k": "shown", "moment": "quiet", "ids": ["clean"]}, {"k": "shown", "moment": "made-up", "ids": ["x"]}, "junk", {"k": "used"}]))
        self.assertEqual((code, json.loads(out)["rates"]), (0, {"quiet": {"clean": [0, 1]}}))
        self.assertEqual(self.sync("not json")[0], 0)
        learn.switch(self.root, "buttons", False)
        before = moves._file(self.root).read_text()
        self.assertEqual(json.loads(self.sync('[{"k":"shown","moment":"quiet","ids":["clean"]}]')[1])["rates"], {})
        self.assertEqual(moves._file(self.root).read_text(), before)
        with mock.patch.dict(os.environ, {"ATLAS_LEARN": "off"}):
            self.assertEqual(self.sync("[]"), (1, ""))
