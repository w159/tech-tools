#!/usr/bin/env python3
"""_probe_launches checks tmux only for open launched items. Finished or archived rows
used to be probed on every carry/sweep, about 14 ms of tmux each, forever."""

import _test_isolation  # noqa: F401,E402  (redirects ~/.atlas to a tempdir)
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import atlas_launch
import atlas_todo


def _row(item_id: str, **fields) -> dict:
    return {"id": item_id, "content": item_id, "launch": {"target": f"s:{item_id}"}, **fields}


class ProbeLaunchesTest(unittest.TestCase):
    def test_only_open_launched_items_reach_tmux(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = str(Path(tmp))
            (Path(tmp) / ".atlas" / ".run").mkdir(parents=True)
            atlas_todo.save(root, {"items": [
                _row("open", status="in_progress"),
                _row("done", status="completed"),
                _row("dropped", status="dropped"),
                _row("archived", status="in_progress", archived=True),
            ]})
            with mock.patch.object(atlas_launch, "is_live", return_value=True) as probe:
                got = atlas_todo._probe_launches(root)
        self.assertEqual([c.args[0] for c in probe.call_args_list], ["s:open"])
        self.assertEqual(got, {"open": True, "done": False, "dropped": False, "archived": False})


if __name__ == "__main__":
    unittest.main()
