#!/usr/bin/env python3
"""Tests for scripts/check_prompt_lessons.py: each rule fires on a seeded fault and stays quiet on clean text."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_prompt_lessons as cpl  # noqa: E402

CLEAN_DESC = "Checks a thing and reports it. Use when the user asks for a check."


class CheckPromptLessonsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cpl-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def skill(self, body, name="good-skill", desc=CLEAN_DESC):
        d = self.tmp / name
        d.mkdir(parents=True, exist_ok=True)
        p = d / "SKILL.md"
        p.write_text(f"---\nname: {name}\ndescription: {desc}\n---\n\n{body}\n")
        return p

    def rules(self, path):
        found, _ = cpl.lint(path)
        return sorted({f["rule"] for f in found})

    def test_clean_skill_has_no_findings(self):
        body = "Run the tests. Never force-push, because it rewrites history other people pulled."
        self.assertEqual(self.rules(self.skill(body)), [])

    def test_caps_emphasis_fires_in_prose_only(self):
        self.assertEqual(self.rules(self.skill("You MUST run the tests.")), ["caps-emphasis"])
        fenced = "```\nSTATUS: MUST\n```\nUse `NEVER` as the enum value. Quote: \"NEVER do X\"."
        self.assertEqual(self.rules(self.skill(fenced)), [])

    def test_description_rules(self):
        self.assertEqual(self.rules(self.skill("ok", desc="Checks a thing.")), ["desc-no-when"])
        self.assertIn("desc-xml", self.rules(self.skill("ok", desc="Use when <tag> is set.")))
        self.assertIn("desc-too-long", self.rules(self.skill("ok", desc="Use when x. " + "a" * 1100)))
        self.assertEqual(self.rules(self.skill("ok", desc="")), ["desc-missing"])

    def test_name_rules(self):
        self.assertEqual(self.rules(self.skill("ok", name="Bad_Name")), ["name-invalid"])
        self.assertEqual(self.rules(self.skill("ok", name="claude-helper")), ["name-invalid"])

    def test_prose_rules(self):
        cases = {
            "Think step by step before you answer.": "reasoning-ask",
            "Answer directly without thinking.": "think-less",
            "Always double-check with a subagent.": "verify-standing",
            "If in doubt, use the search tool.": "in-doubt-use",
        }
        for text, rule in cases.items():
            with self.subTest(rule=rule):
                self.assertEqual(self.rules(self.skill(text)), [rule])

    def test_reference_file_gets_prose_rules_but_no_description_rules(self):
        p = self.tmp / "references" / "notes.md"
        p.parent.mkdir(parents=True)
        p.write_text("# Notes\n\nPlain text with no frontmatter.\n")
        self.assertEqual(self.rules(p), [])
        p.write_text("# Notes\n\nThis is CRITICAL.\n")
        self.assertEqual(self.rules(p), ["caps-emphasis"])

    def test_agent_file_needs_a_when_clause(self):
        d = self.tmp / "agents"
        d.mkdir()
        p = d / "worker.md"
        p.write_text("---\nname: worker\ndescription: Does work.\n---\n\nBody.\n")
        self.assertEqual(self.rules(p), ["desc-no-when"])

    def test_main_exit_code(self):
        clean = self.skill("Run it.")
        bad = self.skill("You MUST run it.", name="bad-skill")
        self.assertEqual(cpl.main([str(clean)]), 0)
        self.assertEqual(cpl.main([str(bad)]), 1)

    def test_repo_plugins_are_clean(self):
        """The shipped skills, agents and templates stay at zero findings."""
        self.assertEqual(cpl.main([]), 0)


if __name__ == "__main__":
    unittest.main()
