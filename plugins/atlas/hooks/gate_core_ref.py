"""Late-bound handle on the completion gate core module.

The gate modules split out of completion_gate_core.py read every name they do not
own through `core`. Resolving at call time (not import time) keeps two things working:
no import cycle with the core, and tests that patch an attribute on
completion_gate_core still reach moved callers. Stdlib only.
"""

from __future__ import annotations

import sys


class _Core:
    def __getattr__(self, name: str):
        mod = sys.modules.get("completion_gate_core") or sys.modules["__main__"]
        return getattr(mod, name)


core = _Core()
