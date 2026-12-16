"""R157: ninjaone tool descriptions carry an explicit "Returns ..." clause (static scan, no node_modules needed)."""
import _test_isolation  # noqa: F401  (must be first)
import re
import unittest
from pathlib import Path

DOMAINS = Path(__file__).resolve().parents[3] / "mcp_servers" / "ninjaone-mcp" / "src" / "domains"
# First slice of the polish pass: tools whose description was a bare verb phrase.
POLISHED = {
    "ninjaone_alerts_summary", "ninjaone_devices_get", "ninjaone_devices_services",
    "ninjaone_devices_alerts", "ninjaone_policies_get", "ninjaone_organizations_create",
    "ninjaone_tickets_add_comment", "ninjaone_tickets_comments", "ninjaone_directory_list",
    "ninjaone_alerts_reset", "ninjaone_groups_device_ids",
}
TOOL = re.compile(r'\bname:\s*"(ninjaone_[a-z0-9_]+)",\s*description:\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)', re.S)


class NinjaOneDescriptions(unittest.TestCase):
    def test_polished_tools_state_what_they_return(self):
        found = {}
        for path in DOMAINS.glob("*.ts"):
            for name, desc in TOOL.findall(path.read_text(encoding="utf-8")):
                found[name] = desc
        self.assertTrue(POLISHED <= set(found), sorted(POLISHED - set(found)))
        missing = sorted(n for n in POLISHED if not re.search(r"\bReturns\b", found[n]))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
