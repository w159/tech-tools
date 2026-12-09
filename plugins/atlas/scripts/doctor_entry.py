"""Late-bound handle to the atlas_doctor entry module.

The doctor_* check modules were split out of atlas_doctor.py. Tests and callers patch names on
atlas_doctor (PLUGINS_DIR, _git, check_*, ...), so the split code reads those names through
`ad` at call time instead of importing them. atlas_doctor.py calls bind(globals()) at start.
"""

_ns = {}


def bind(namespace):
    # First caller wins: a later exec of atlas_doctor.py (tests run it as the main script) must not
    # steal the handle from the module that tests and importers patch.
    _ns.setdefault("g", namespace)


class _Entry:
    def __getattr__(self, name):
        try:
            return _ns["g"][name]
        except KeyError:
            raise AttributeError(name) from None


ad = _Entry()
