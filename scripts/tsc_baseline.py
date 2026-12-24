#!/usr/bin/env python3
"""Error-count ceiling for the atlas typecheck (ROADMAP R022).

Reads `tsc --noEmit` output on stdin; fails when the `error TS` count is above the
ceiling stored in scripts/tsc-baseline.txt. Lower the ceiling with --save once errors drop.

With --known FILE (the pi/ typecheck) the file lists the accepted errors instead, so a fixed error cannot make room for a new one.
"""
import re
import sys
from collections import Counter
from pathlib import Path

BASELINE = Path(__file__).with_name("tsc-baseline.txt")


def count_errors(text: str) -> int:
    return len(re.findall(r"error TS\d+", text))


def check(text: str, ceiling: int) -> tuple[bool, str]:
    n = count_errors(text)
    if n > ceiling:
        return False, f"tsc errors rose: {n} > baseline {ceiling}"
    return True, f"tsc errors {n} <= baseline {ceiling}"


def normalize(line: str) -> str:
    # positions move with unrelated edits, and the installed types live somewhere else on each machine
    return re.sub(r'"[^"]*/node_modules/', '"', re.sub(r"\(\d+,\d+\)", "", line))


def check_known(text: str, known: str) -> tuple[bool, str]:
    left = Counter(known.splitlines())
    new, n = [], 0
    for line in text.splitlines():
        if not count_errors(line):
            continue
        n += 1
        key = normalize(line)
        if left[key]:
            left[key] -= 1
        else:
            new.append(line)
    if new:
        return False, "\n".join([f"new tsc errors: {len(new)}", *new])
    return True, f"tsc errors {n}, none new"


def main(argv: list[str]) -> int:
    text = sys.stdin.read()
    if "--known" in argv:
        path = Path(argv[argv.index("--known") + 1])
        if "--save" in argv:
            path.write_text("".join(f"{normalize(x)}\n" for x in text.splitlines() if count_errors(x)))
            return 0
        ok, msg = check_known(text, path.read_text() if path.exists() else "")
        print(msg)
        return 0 if ok else 1
    if "--save" in argv:
        BASELINE.write_text(f"{count_errors(text)}\n")
        return 0
    ok, msg = check(text, int(BASELINE.read_text().strip()))
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
