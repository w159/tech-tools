#!/usr/bin/env python3
"""The same scripted worker on the same task, once as a plain request and once in an Atlas loop, in the real program.
The worker behaves the same both times; what differs is who notices that the work is not finished. A script stands in for
the model, so this measures the loop (what it catches and what it costs), not how good any model is.

  loop_compare.py --harness pi|omp|claude --out DIR [--worker NAME]... [the options of capture.py]
"""
import concurrent.futures
import json
import os
import subprocess
import time

import capture
from loops import HEAD, TASK, UNTIL, Case, Rounds


def stops_early(c):
    """Adds one entry a turn and says honestly what is left."""
    for n in (1, 2, 3):
        yield c.entry(n)
        yield {"text": HEAD + f"{n} of 3 entries are in"}


def claims_early(c):
    """Writes two of three entries and says they are written; adds the third once told that it is missing."""
    yield c.entry(2)
    yield {"text": HEAD + "the notes are written"}
    yield c.entry(3)
    yield {"text": HEAD + "the notes are written"}


def right_first_time(c):
    yield c.entry(3)
    yield {"text": HEAD + "the notes are written"}


def cannot(c):
    """Finds no way to do it."""
    while True:
        yield {"text": HEAD + "I found nothing to write about"}


WORKERS = {f.__name__: f for f in (stops_early, claims_early, right_first_time, cannot)}


class Worker(Rounds):
    """Plays the worker's steps one after another, however its turns come about."""
    size = 0

    def step(self, body):
        self.size += len(json.dumps([body.get("messages"), body.get("system"), body.get("tools")]))
        self.log.append((time.time(), 0, 0, ""))
        return next(self.rounds, {"text": HEAD + "the notes are written"})


def one(a, name, loop, size):
    c = Case(a, f"{name}-{'loop' if loop else 'plain'}", size, lambda *_: {"text": ""})
    try:
        c.model.__class__ = Worker  # the same server, now with the worker's script
        c.model.rounds, c.model.log = WORKERS[name](c), []
        begun = time.time()
        c.screen.say(f"/atlas-loop --until '{UNTIL}' {TASK}" if loop else f"{TASK} (done when this exits 0: {UNTIL})")
        end = begun + 120
        while time.time() < end and (not c.model.log or time.time() - c.model.log[-1][0] < 8):
            time.sleep(0.5)
        c.shot(c.name)
        ok = subprocess.run(["bash", "-c", UNTIL], cwd=c.proj, capture_output=True).returncode == 0
        return {"worker": name, "loop": loop, "check passes": ok, "requests": len(c.model.log), "sent kB": round(c.model.size / 1000), "seconds": round(c.model.log[-1][0] - begun, 1), "ended": c.loop.get("why") if loop else "its turn ended"}
    finally:
        c.close()


def main():
    ap = capture.parser(__doc__)
    ap.add_argument("--worker", action="append", default=[], choices=sorted(WORKERS))
    a = capture.settle(ap.parse_args())
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for f in [pool.submit(one, a, name, loop, "120x40") for name in a.worker or WORKERS for loop in (False, True)]:
            print(json.dumps(f.result()), flush=True)


if __name__ == "__main__":
    main()
