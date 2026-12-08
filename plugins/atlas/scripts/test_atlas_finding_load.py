"""A-071: load() quarantines only unparseable content; an OSError on read propagates."""
from __future__ import annotations

import _test_isolation  # noqa: F401,E402
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import atlas_finding


class LoadOsErrorTest(unittest.TestCase):
    def test_unreadable_ledger_raises_and_is_not_quarantined(self):
        d = Path(tempfile.mkdtemp())
        path = d / "findings.json"
        path.write_text("[]", encoding="utf-8")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("denied")):
            with self.assertRaises(OSError):
                atlas_finding.load(path)
        self.assertTrue(path.exists())
        self.assertEqual(list(d.glob("*.corrupt-*")), [])

    def test_unparseable_ledger_is_still_quarantined(self):
        d = Path(tempfile.mkdtemp())
        path = d / "findings.json"
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(atlas_finding.load(path), [])
        self.assertEqual(len(list(d.glob("*.corrupt-*"))), 1)


if __name__ == "__main__":
    unittest.main()
