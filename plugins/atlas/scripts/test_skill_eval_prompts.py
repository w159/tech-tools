"""Every skill ships at least three realistic eval prompts (roadmap: skill description regressions)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _test_isolation  # noqa: F401,E402

SKILLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills")


class SkillEvalPromptsTest(unittest.TestCase):
    def test_three_prompts_per_skill(self):
        with open(os.path.join(SKILLS, "EVAL_PROMPTS.json"), encoding="utf-8") as f:
            prompts = json.load(f)["prompts"]
        names = sorted(
            d for d in os.listdir(SKILLS) if os.path.isfile(os.path.join(SKILLS, d, "SKILL.md"))
        )
        for n in names:
            got = prompts.get(n, [])
            self.assertGreaterEqual(len(set(got)), 3, n)
            self.assertTrue(all(isinstance(p, str) and p.strip() for p in got), n)
        self.assertEqual(sorted(set(prompts) - set(names)), [])


if __name__ == "__main__":
    unittest.main()
