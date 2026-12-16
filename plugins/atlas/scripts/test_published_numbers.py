"""Pins for published verifier catch rates (R021): the seeded-eval audit's results table must stay
arithmetically true (count / 15 = the printed percent, and the printed 95% Wilson interval is the
one those counts give), so a hand edit of a rate or a count without the other fails here.

Crew benchmarks and hook latency are not pinned: they are machine and model dependent. The
deterministic hook byte counts are pinned by test_bench_hooks.py; the router score by
hooks/test_prompt_optimizer.py."""

import _test_isolation  # noqa: F401  (must be first)

import math
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DOC = Path(__file__).resolve().parents[3] / "docs" / "audits" / "2026-11-15_atlas-verifier-seeded-eval.md"
CELL = re.compile(r"(\d+)/(\d+) = ([\d.]+)%\s*\|\s*([\d.]+)% to ([\d.]+)%")


def wilson(k, n, z=1.96):
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return 100 * max(0.0, centre - half), 100 * min(1.0, centre + half)


def published_cells(text=None):
    """(k, n, pct, lo, hi) for every `k/n = p% | lo% to hi%` cell in the results table."""
    text = DOC.read_text(encoding="utf-8") if text is None else text
    return [(int(k), int(n), float(p), float(lo), float(hi)) for k, n, p, lo, hi in CELL.findall(text)]


class VerifierCatchRatePins(unittest.TestCase):
    def test_doc_has_at_least_the_six_headline_cells(self):
        self.assertGreaterEqual(len(published_cells()), 6)

    def test_every_published_rate_and_interval_matches_its_counts(self):
        for k, n, pct, lo, hi in published_cells():
            with self.subTest(cell=f"{k}/{n}"):
                self.assertAlmostEqual(pct, 100 * k / n, delta=0.05)
                got_lo, got_hi = wilson(k, n)
                self.assertAlmostEqual(lo, got_lo, delta=0.05)
                self.assertAlmostEqual(hi, got_hi, delta=0.05)

    def test_a_hand_edited_rate_is_caught(self):
        text = DOC.read_text(encoding="utf-8").replace("14/15 = 93.3%", "14/15 = 99.9%", 1)
        k, n, pct, _, _ = published_cells(text)[0]
        self.assertGreater(abs(pct - 100 * k / n), 0.05)


if __name__ == "__main__":
    unittest.main()
