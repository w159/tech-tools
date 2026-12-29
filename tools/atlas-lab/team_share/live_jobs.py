"""Two team jobs in plain words for real models (live.py)."""
CLI = '''"""kit: small text tools. Every command is registered in COMMANDS and has one line in USAGE."""
import sys

COMMANDS = {}

USAGE = """kit <command> <text>
"""


def main(argv):
    if len(argv) < 2 or argv[0] not in COMMANDS:
        return USAGE
    return COMMANDS[argv[0]](" ".join(argv[1:]))


if __name__ == "__main__":
    print(main(sys.argv[1:]))
'''
T1 = '''import unittest
from kit import cli


class Cli(unittest.TestCase):
    def go(self, *a): return cli.main(list(a))
    def test_slug(self):
        self.assertEqual(self.go("slug", "Hello,  World!"), "hello-world")
        self.assertEqual(self.go("slug", "--A_b--"), "a-b")
    def test_count(self): self.assertEqual(self.go("count", "one two  three"), "3 words, 14 characters")
    def test_roman(self):
        self.assertEqual([self.go("roman", str(n)) for n in (4, 9, 1994)], ["IV", "IX", "MCMXCIV"])
        self.assertEqual(self.go("roman", "0"), "error: 1 to 3999 only")
    def test_mask(self): self.assertEqual(self.go("mask", "card 4111111111111111 ok"), "card ************1111 ok")
    def test_usage(self):
        lines = cli.USAGE.strip().splitlines()[1:]
        self.assertEqual([l.split()[0] for l in lines], ["count", "mask", "roman", "slug"])
        self.assertEqual(sorted(cli.COMMANDS), ["count", "mask", "roman", "slug"])
'''
T2 = '''import unittest
from kit.parse import parse_line
from kit.report import summary

LOG = ["2026-01-02 ERROR db: timeout after 30s", "2026-01-02 INFO web: started", "junk", "2026-01-03 ERROR db: refused",
       "2026-01-03 WARN web: slow: 2s"]


class Parse(unittest.TestCase):
    def test_fields(self):
        r = parse_line(LOG[0])
        self.assertEqual((r.day, r.level, r.source, r.text), ("2026-01-02", "ERROR", "db", "timeout after 30s"))
    def test_colon_in_text(self): self.assertEqual(parse_line(LOG[4]).text, "slow: 2s")
    def test_junk(self): self.assertIsNone(parse_line("junk"))


class Report(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(summary(LOG), "4 lines, 1 skipped\\n2026-01-02: 1 ERROR, 1 INFO\\n2026-01-03: 1 ERROR, 1 WARN\\nworst source: db (2 errors)")
    def test_empty(self): self.assertEqual(summary([]), "0 lines, 0 skipped")
'''
LIVE = {
 "registry": dict(files={"kit/__init__.py": "", "kit/cli.py": CLI, "tests/test_cli.py": T1},
  task="""Add four commands to the kit command line (kit/cli.py). The tests in tests/test_cli.py say what each one does. Each command is a function in its own module under kit/ (for example kit/slug.py), registered in COMMANDS, with one line in USAGE; USAGE lists the commands in alphabetical order.
## member: implementer
Your commands: slug and count.
## member: implementer-2
Your commands: roman and mask.
## member: verifier
Run the tests.
"""),
 "dependency": dict(files={"kit/__init__.py": "", "tests/test_log.py": T2},
  task="""Build a small log reader. The tests in tests/test_log.py say what it does.
## member: implementer
Write kit/parse.py: parse_line(line) returns a record, or None for a line it cannot read.
## member: implementer-2
Write kit/report.py: summary(lines) builds the text report on top of parse_line from kit/parse.py, which your peer is writing now. Do not write a second parser.
## member: verifier
Run the tests.
"""),
}
