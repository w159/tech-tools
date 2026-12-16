#!/usr/bin/env python3
"""Error-count ceiling for the atlas typecheck (ROADMAP R022).

Reads `tsc --noEmit` output on stdin; fails when the `error TS` count is above the
ceiling stored in scripts/tsc-baseline.txt. Lower the ceiling with --save once errors drop.
"""
import re
import sys
from pathlib import Path

BASELINE = Path(__file__).with_name("tsc-baseline.txt")


def count_errors(text: str) -> int:
    return len(re.findall(r"error TS\d+", text))


def check(text: str, ceiling: int) -> tuple[bool, str]:
    n = count_errors(text)
    if n > ceiling:
        return False, f"tsc errors rose: {n} > baseline {ceiling}"
    return True, f"tsc errors {n} <= baseline {ceiling}"


def main(argv: list[str]) -> int:
    text = sys.stdin.read()
    if "--save" in argv:
        BASELINE.write_text(f"{count_errors(text)}\n")
        return 0
    ok, msg = check(text, int(BASELINE.read_text().strip()))
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
