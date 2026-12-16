"""Ratchet for fallow-baselines/ (ROADMAP R145): the baselines may only shrink.

Lower a ceiling here in the same change that re-saves the baseline.
"""
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent / "fallow-baselines"
CEILINGS = {("dupes", "clone_groups"): 121, ("dead-code", "unused_exports"): 0}


def test_baselines_only_shrink():
    for (name, key), cap in CEILINGS.items():
        n = len(json.loads((BASE / f"{name}.json").read_text())[key])
        assert n <= cap, f"{name}.{key} grew: {n} > {cap}"
