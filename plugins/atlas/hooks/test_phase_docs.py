"""S7: the docs name the phase-gate contract (spec docs/plans/2026-12-21-phase-gates.md S7)."""

import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "scripts"))
import _test_isolation  # noqa: F401,E402

import re  # noqa: E402
import unittest  # noqa: E402
from pathlib import Path  # noqa: E402

PLUGIN = Path(__file__).resolve().parent.parent
REPO = PLUGIN.parent.parent
DOC = REPO / "docs" / "architecture" / "phase-gates.md"
REFS = PLUGIN / "skills" / "atlas-orchestrate" / "references"

CLI_VERBS = ["status", "record-plan", "advance", "record-theory", "record-stages", "name-check", "record-validate", "reclass"]
HOOK_ONLY = ["hook_init", "hook_note_read", "hook_capture_red", "hook_capture_green", "hook_grant", "hook_waive"]
PHASES = ["research", "theory", "test", "validate", "implement", "verify", "docs", "done"]
PATH_NAMES = ["full", "read", "verify", "docs"]


def _text(p):
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def _word(text, w):
    return re.search(r"(?<![\w-])" + re.escape(w) + r"(?![\w-])", text) is not None


def _transition(text, a, b):
    return re.search(a + r"\s*(?:->|=>|>|to)\s*" + b + r"\b", text, re.I) is not None


def test_doc_names_every_cli_verb_hook_only_verb_and_rule_x():
    assert DOC.is_file(), f"missing {DOC}"
    text = _text(DOC)
    missing = [v for v in CLI_VERBS if not _word(text, v)]
    missing += [h for h in HOOK_ONLY if h not in text]
    missing += [m for m in ("validate: approve", "atlas waive", "ATLAS_PHASE_GATE", "phasePaths") if m not in text]
    if not re.search(r"\brule x\b", text, re.I):
        missing.append("rule x")
    missing += [f"path name `{n}`" for n in PATH_NAMES if f"`{n}`" not in text]
    assert not missing, missing


def test_doc_code_refs_are_file_plus_symbol_and_resolve():
    """Line numbers drift; a `file` `symbol` pair is checkable. Every pair must resolve, and no file:line ref may remain."""
    text = _text(DOC)
    assert text, f"missing {DOC}"
    stale = re.findall(r"`[\w./-]+\.(?:py|json|ts):\d+|`:\d+`", text)
    assert not stale, f"line refs drift; name the symbol instead: {stale}"
    pairs = re.findall(r"`([\w./-]+\.(?:py|json|ts))` `([A-Za-z_][\w]*)`", text)
    assert len(pairs) >= 15, f"expected the doc to name its code as `file` `symbol` pairs, found {len(pairs)}"
    bad = []
    for rel, sym in pairs:
        f = next((b / rel for b in (PLUGIN, PLUGIN / "scripts", PLUGIN / "hooks") if (b / rel).is_file()), None)
        if f is None or not re.search(r"(?<!\w)" + re.escape(sym) + r"(?!\w)", f.read_text(encoding="utf-8")):
            bad.append((rel, sym))
    assert not bad, f"unresolved file/symbol pairs: {bad}"


class ExitCriteriaInLoopDocs(unittest.TestCase):
    def _check(self, name):
        text = _text(REFS / name)
        self.assertTrue(text, f"missing {REFS / name}")
        lost = [f"{a}->{b}" for a, b in zip(PHASES, PHASES[1:]) if not _transition(text, a, b)]
        self.assertEqual(lost, [], f"{name} lacks an exit criterion for: {lost}")

    def test_the_loop_defines_all_seven_transitions(self):
        self._check("the-loop.md")

    def test_laws_and_gates_defines_all_seven_transitions(self):
        self._check("laws-and-gates.md")

    def test_doc_also_lists_all_seven_transitions(self):
        text = _text(DOC)
        self.assertTrue(text, f"missing {DOC}")
        lost = [f"{a}->{b}" for a, b in zip(PHASES, PHASES[1:]) if not _transition(text, a, b)]
        self.assertEqual(lost, [])


if __name__ == "__main__":
    unittest.main()
