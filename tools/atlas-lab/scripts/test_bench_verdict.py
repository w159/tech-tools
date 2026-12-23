"""Synthetic rows only: every verdict path of bench_verdict."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_verdict as bv  # noqa: E402


def rows(arm, resolved, tasks=12, reps=3, usd=0.5, **extra):
    """resolved(task index, trial) -> bool. Tasks cycle areas, kinds and two invented repos: full coverage."""
    areas = ("frontend", "database", "backend")
    return [
        {"task": f"t{t:02d}", "area": areas[t % 3], "kind": "feature" if t % 2 else "bugfix",
         "repo": "self" if t % 4 < 2 else "/invented/shop", "arm": arm, "trial": n, "resolved": bool(resolved(t, n)), "usd": usd,
         "wall_s": 10.0, "tokens": {"output": 100}, "gate_blocks": 0, **extra}
        for t in range(tasks)
        for n in range(1, reps + 1)
    ]


def yes(t, n):
    return True


def half(t, n):
    return n == 1


def run(a, b, **kw):
    return bv.compare(a + b, draws=2000, **kw)


def compare_dir(d):
    """What a caller does with a work directory: its rows, and the cap its manifest recorded."""
    data = [json.loads(x) for x in Path(d, "results.jsonl").read_text().splitlines()]
    return bv.exit_code(bv.compare(data, "control", "candidate", 0, per_run_cap_usd=bv.manifest_cap(Path(d))))


class VerdictTests(unittest.TestCase):
    def test_adopt_on_resolved_gain_is_reproducible(self):
        a, b = rows("control", half), rows("candidate", lambda t, n: n < 3 or t % 2)
        first, again = run(a, b, seed=7), run(a, b, seed=7)
        self.assertEqual(first, again)
        self.assertEqual((first["verdict"], bv.exit_code(first)), ("adopt", 0))
        m = first["metrics"]["resolved"]
        self.assertTrue(0 < m["lo"] <= m["delta"] <= m["hi"])
        self.assertEqual((m["control_n"], m["candidate_n"], m["tasks"]), (36, 36, 12))

    def test_adopt_on_cost_when_resolved_ties(self):
        r = run(rows("control", yes, usd=1.0), rows("candidate", yes, usd=0.4))
        self.assertEqual(r["verdict"], "adopt")
        self.assertIn("cheaper", r["reasons"][0])

    def test_all_tied_is_inconclusive(self):
        r = run(rows("control", half), rows("candidate", half))
        self.assertEqual((r["verdict"], bv.exit_code(r), r["half_width"]), ("inconclusive", 3, 0.0))

    def test_reject_by_interval(self):
        r = run(rows("control", lambda t, n: n < 3), rows("candidate", half))
        self.assertEqual((r["verdict"], bv.exit_code(r), r["hard_regressions"]), ("reject", 1, []))
        self.assertLess(r["metrics"]["resolved"]["hi"], 0)

    def test_reject_by_hard_regression_despite_overall_gain(self):
        r = run(rows("control", lambda t, n: t == 0), rows("candidate", lambda t, n: t != 0))
        self.assertEqual((r["verdict"], r["hard_regressions"]), ("reject", ["t00"]))

    def test_too_few_tasks_even_with_one_task(self):
        for tasks in (1, 9):
            r = run(rows("control", half, tasks=tasks), rows("candidate", yes, tasks=tasks))
            self.assertEqual(r["verdict"], "inconclusive")
            self.assertIn(f"only {tasks} paired tasks", r["reasons"][0])

    def test_too_few_repetitions(self):
        r = run(rows("control", half, reps=2), rows("candidate", yes, reps=2))
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertIn("only 2 repetitions", r["reasons"][0])

    def test_excluded_rows_are_not_zeros_and_too_many_is_inconclusive(self):
        a, b = rows("control", yes), rows("candidate", yes)
        for row in b[::3]:
            row.update(resolved=False, error="boom")
        r = run(a, b)
        self.assertEqual(r["metrics"]["resolved"]["candidate"], 1.0)
        self.assertEqual(r["metrics"]["resolved"]["candidate_n"], 24)
        self.assertEqual(r["verdict"], "inconclusive")
        self.assertIn("33% of candidate rows excluded", r["reasons"][0])

    def test_one_arm_with_no_valid_rows(self):
        r = run(rows("control", yes), rows("candidate", yes, init_problem="x"))
        self.assertEqual((r["verdict"], r["paired_tasks"], r["half_width"]), ("inconclusive", 0, None))
        self.assertIn("-", bv.render(r))

    def test_timeout_counts_but_its_unknown_cost_does_not(self):
        a, b = rows("control", yes), rows("candidate", yes)
        b[0].update(resolved=False, is_error=True, timeout=True, usd=0.0, tokens={"output": 0})
        m = run(a, b)["metrics"]
        self.assertEqual((m["resolved"]["candidate_n"], m["usd"]["candidate_n"], m["output_tokens"]["candidate_n"]),
                         (36, 35, 35))
        self.assertEqual(m["usd"]["candidate"], 0.5)

    def unknown_cost_arms(self):
        a, b = rows("control", half, usd=1.0), rows("candidate", half, usd=1.0)
        for row in a:
            if not row["resolved"]:
                row["usd"] = 5.0
        for row in b:
            if not row["resolved"]:
                row.update(usd=None, tokens=None, timeout=True, is_error=True)
        return a, b

    def test_unknown_candidate_cost_cannot_make_it_cheaper(self):
        for unknown in (None, 0.0):
            a, b = self.unknown_cost_arms()
            for row in b:
                row["usd"] = row["usd"] or unknown
            for cap in (5.0, None):  # None: no manifest, so the worst case has no bound
                r = run(a, b, per_run_cap_usd=cap)
                self.assertEqual(r["verdict"], "inconclusive", (unknown, cap, r["reasons"]))
                self.assertIn("unrecorded", r["reasons"][0])
        self.assertIn("(12, 24 with no recorded cost)", bv.render(r))

    def test_a_cost_gain_that_holds_in_the_worst_case_still_adopts(self):
        a, b = rows("control", yes, usd=4.0), rows("candidate", yes, usd=1.0)
        b[0]["usd"] = None
        self.assertEqual(run(a, b, per_run_cap_usd=2.0)["verdict"], "adopt")

    def test_compare_takes_the_cap_from_the_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = rows("control", yes, usd=4.0), rows("candidate", yes, usd=1.0)
            b[0]["usd"] = None
            Path(d, "results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in a + b))
            self.assertEqual(compare_dir(d), 3)
            Path(d, "manifest.json").write_text('{"per_run_cap_usd": 2.0}')
            self.assertEqual(compare_dir(d), 0)

    def test_missing_scores_are_left_out(self):
        a = rows("control", yes, scores={"efficiency": 0.8})
        b = rows("candidate", yes, scores={"efficiency": {"status": "scored", "score": 1.0}})
        b[0]["scores"] = {"efficiency": {"status": "scoring_error", "score": 0}}
        b[1]["scores"] = {"efficiency": None}
        del b[2]["scores"]
        m = run(a, b)["metrics"]["score:efficiency"]
        self.assertEqual((m["candidate"], m["candidate_n"], m["control_n"]), (1.0, 33, 33))  # t00 has no candidate score, so it is unpaired

    def test_all_atlas_gains_are_narrow_coverage(self):
        atlas = {"area": "atlas_core", "kind": "bugfix", "repo": "self"}
        r = run(rows("control", half, **atlas), rows("candidate", yes, **atlas))
        self.assertEqual((r["verdict"], bv.exit_code(r)), ("inconclusive", 3))
        self.assertIn("narrow_coverage", r["reasons"][0])
        self.assertEqual(set(r["missing_coverage"]), {"frontend", "database", "feature", "repos"})
        self.assertEqual((r["in_scope_result"]["verdict"], r["in_scope_result"]["areas"]), ("adopt", ["atlas_core"]))
        self.assertIn("| atlas_core |", bv.render(r))

    def test_frontend_loss_under_a_larger_atlas_gain_is_rejected(self):
        def arm(name, atlas_ok, front_ok):
            out = rows(name, atlas_ok, tasks=20, area="atlas_core", repo="self")
            front = rows(name, front_ok, tasks=3, area="frontend", repo="/invented/shop")
            return out + [{**r, "task": "f" + r["task"]} for r in front]

        r = run(arm("control", half, yes), arm("candidate", yes, half))
        self.assertEqual(r["verdict"], "reject")
        self.assertIn("frontend", r["reasons"][0])

    def test_areas_weigh_the_same_whatever_their_task_count(self):
        def arm(name, atlas_ok, db_ok):
            out = rows(name, atlas_ok, tasks=9, area="atlas_core")
            db = rows(name, db_ok, tasks=1, area="database")
            return out + [{**r, "task": "d" + r["task"]} for r in db]

        m = run(arm("control", lambda t, n: False, yes), arm("candidate", yes, lambda t, n: n == 1))["metrics"]
        # atlas_core +1 over 9 tasks, database -2/3 over 1: (1 - 2/3) / 2, not (9 - 2/3) / 10
        self.assertAlmostEqual(m["resolved"]["delta"], 1 / 6)
        self.assertAlmostEqual(m["resolved"]["control"], 0.5)

    def test_compare_reads_work_dir_rows(self):
        with tempfile.TemporaryDirectory() as d:
            data = rows("control", half) + rows("candidate", yes)
            Path(d, "results.jsonl").write_text("".join(json.dumps(x) + "\n" for x in data))
            self.assertEqual(compare_dir(d), 0)


if __name__ == "__main__":
    unittest.main()
