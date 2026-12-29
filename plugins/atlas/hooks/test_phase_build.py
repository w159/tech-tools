#!/usr/bin/env python3
"""A folder with no source code yet: the phase gate opens the first write without a failing test, because there is
nothing that could fail, and still asks for the owner (high effort) and for an independent verifier."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import test_phase_settle as settle_tests  # noqa: E402

import atlas_phase  # noqa: E402
import atlas_todo  # noqa: E402
import phase_gate  # noqa: E402

SID = settle_tests.SID


class NewProduct(settle_tests.Session):
    def setUp(self):
        super().setUp()
        for name in ("calc.py", os.path.join("tests", "test_calc.py")):
            os.remove(os.path.join(self.root, name))
        self.data = {"session_id": SID, "cwd": self.root}
        self.start()

    def start(self):
        """A new session in the folder as it is now."""
        for path in (atlas_phase.ledger_path(self.root, SID), atlas_phase._seen_path(SID)):
            if os.path.exists(path):
                os.remove(path)
        phase_gate.on_user_prompt(self.data, "build me a daily planner")

    def write(self, name):
        return self.pre("Write", {"file_path": os.path.join(self.root, name), "content": "x"})

    def put(self, name, text="x"):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def ledger(self):
        return atlas_phase.load(self.root, SID) or {}

    def test_the_first_write_of_a_new_product_is_allowed(self):
        self.assertEqual("", self.write("planner.html"))
        self.assertEqual(("build", "implement"), (self.ledger()["class"], self.ledger()["phase"]))
        self.put("planner.html")
        self.assertEqual("", self.write("app.js"))
        self.assertEqual("", self.write("tests/test_app.py"))

    def test_a_test_file_may_come_first_too(self):
        self.assertEqual("", self.write("tests/test_app.py"))

    def test_data_docs_and_installed_packages_are_not_source_code(self):
        for name in ("README.md", "LICENSE", "brief.docx", "logo.PNG", "data.json", "sample/bank.csv", "node_modules/x/index.js", ".atlas/run.py"):
            self.put(name)
        self.start()
        self.assertEqual("", self.write("tool.py"))

    def test_files_a_scaffolder_made_in_this_session_change_nothing(self):
        self.put("src/main.tsx")
        self.assertEqual("", self.write("src/main.tsx"))

    def test_a_project_with_source_code_still_needs_the_failing_test(self):
        self.put("src/deep/calc.py")
        self.start()
        self.assertIn("needs ledger phase `implement`", self.write("new.html"))
        self.assertEqual("implement", self.ledger()["class"])

    def test_code_in_any_language_is_source_code(self):
        for name in ("Module1.vb", "contracts/Token.sol", "src/Main.elm", "Makefile", "bin/deploy", "install.bat", "a.less", "x.yaml", "page.mdx"):
            with self.subTest(name):
                self.put(name)
                self.start()
                self.assertIn("needs ledger phase `implement`", self.write("new.html"))
                os.remove(os.path.join(self.root, name))

    def test_an_empty_folder_inside_a_project_with_code_is_not_a_new_product(self):
        self.put("src/calc.py")
        top, self.root = self.root, os.path.join(self.root, "empty")
        os.makedirs(self.root)
        self.data["cwd"] = self.root
        self.start()
        self.assertIn("needs ledger phase `implement`", self.write("new.py"))
        self.root = top

    def test_only_a_verifier_closes_a_build(self):
        self.write("planner.html")
        self.put("planner.html")
        atlas_todo.mirror(self.root, [{"content": "[verify] Play it", "status": "in_progress"}], SID)
        self.assertEqual("", self.verifier())
        self.assertEqual("verify", self.ledger()["phase"])
        doc = atlas_phase.settle(self.root, SID, "done") or {}
        self.assertEqual("verify", doc["phase"])
        self.assertIn("a verified finding", atlas_phase.outstanding(self.root, doc, "docs")[0][0])

    def test_a_product_written_without_an_edit_call_reaches_the_verifier(self):
        self.put("game.html")  # by a script: no edit opened the build path
        atlas_todo.mirror(self.root, [{"content": "[verify] Play it", "status": "in_progress"}], SID)
        self.assertEqual("", self.verifier())
        self.assertEqual("build", self.ledger()["class"])

    def test_a_verifier_with_nothing_built_does_not_open_a_build(self):
        atlas_todo.mirror(self.root, [{"content": "[verify] Look", "status": "in_progress"}], SID)
        self.assertIn("needs ledger phase `verify`", self.verifier())

    def test_high_effort_waits_for_the_owner_and_for_nothing_else(self):
        phase_gate.plan_hint(self.data, "Route implement/high")
        reason = self.write("planner.html")
        self.assertIn("owner approval", reason)
        self.assertNotIn("record-plan", reason)
        phase_gate.on_user_prompt({**self.data, "prompt": "go ahead"}, "go ahead")
        self.assertEqual("", self.write("planner.html"))

    def test_the_lead_can_not_choose_the_short_path_itself(self):
        self.put("calc.py")
        self.start()
        rc, out, _ = self.cli("reclass", "--class", "build")
        self.assertEqual(1, rc)
        self.assertIn("unknown class", out)

    def test_the_next_task_in_the_finished_product_is_an_ordinary_change(self):
        self.write("planner.html")
        self.put("planner.html")
        atlas_phase.update(self.root, SID, lambda d: d.update(phase="done", display="done"))
        phase_gate.on_user_prompt({**self.data, "prompt": "fix the timer"}, "fix the timer")
        self.assertIn("needs ledger phase `implement`", self.write("planner.html"))

    def test_the_prompt_hint_names_the_build_loop_instead_of_a_failing_test(self):
        hint = phase_gate.plan_hint(self.data, "Route implement/medium -> implementer x1.")
        self.assertIn("build-loop.md", hint)
        self.assertNotIn("record-plan", hint)
        self.put("calc.py")
        self.start()
        self.assertIn("record-plan", phase_gate.plan_hint(self.data, "Route implement/medium -> implementer x1."))


if __name__ == "__main__":
    import unittest

    unittest.main()
