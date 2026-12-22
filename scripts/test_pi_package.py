"""The repo root is a Pi package (package.json `pi` key): check what Pi refuses or silently drops."""

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PKG = json.loads((ROOT / "package.json").read_text("utf-8"))
SKILLS = sorted(d for base in PKG["pi"]["skills"] for d in (ROOT / base).iterdir() if d.is_dir())
REFERENCED = [*PKG["pi"]["extensions"], *PKG["pi"]["skills"], *PKG["files"]]


def test_manifest_paths_exist():
    assert PKG["pi"]["extensions"] and PKG["pi"]["skills"]
    assert [p for p in REFERENCED if not (ROOT / p).exists()] == []


def test_peer_dependencies():
    for name in ("@earendil-works/pi-coding-agent", "typebox"):
        assert PKG["peerDependencies"].get(name) == "*"


def test_referenced_files_are_not_ignored():
    # check-ignore exits 1 when nothing matches; tracked files never match
    res = subprocess.run(["git", "check-ignore", *REFERENCED], cwd=ROOT, capture_output=True, text=True)
    assert (res.returncode, res.stdout) == (1, ""), res.stdout + res.stderr


def test_package_metadata():
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text("utf-8"))
    assert PKG["version"] == market["version"]
    assert PKG["description"].strip()


def _frontmatter(text: str) -> dict:
    """Top-level keys of a `---` block; indented lines continue the value (folded `>-` scalars)."""
    block = re.match(r"---\n(.*?)\n---", text, re.S)
    fields: dict = {}
    key = None
    for line in (block.group(1).splitlines() if block else []):
        m = re.match(r"([\w-]+):\s*(.*)$", line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            fields[key] = "" if re.fullmatch(r"[>|][+-]?", value) else value.strip("\"'")
        elif key and line[:1] in (" ", "\t"):
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


@pytest.mark.parametrize("skill", SKILLS, ids=lambda d: str(d.relative_to(ROOT)))
def test_skill_loads_in_pi(skill):
    fields = _frontmatter((skill / "SKILL.md").read_text("utf-8"))
    name = fields.get("name", "")
    assert name == skill.name
    assert re.fullmatch(r"[a-z0-9-]{1,64}", name)
    assert 0 < len(fields.get("description", "")) <= 1024
