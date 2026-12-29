#!/usr/bin/env python3
"""live.py up ARM PLUGIN JOB N  -> starts a team whose seats wait for a real model; prints each seat's box.
live.py down BOX -> waits for the seats' reports, runs wait and reap, scores.
Give each seat's box to a real model with SEAT.md; its report ends the seat."""
import json, sys, tempfile, time
from pathlib import Path
import run
from live_jobs import LIVE
if sys.argv[1] == "up":
    arm, plugin, job, n = sys.argv[2:6]; plugin = Path(plugin); box = Path(tempfile.gettempdir(), "atlas-team-share", f"{job}-{arm}-{n}"); box.mkdir(parents=True)
    base, root, env = run.setup(LIVE[job], plugin, live=box)
    rec, by = run.spawn(base, root, env, plugin); t0 = time.time()
    while sum(1 for _ in box.glob("*/ready")) < 2 and time.time() - t0 < 30: time.sleep(.3)
    (box / "meta.json").write_text(json.dumps(dict(arm=arm, plugin=str(plugin), job=job, base=str(base), root=str(root), env=env, team=rec["team_id"], iso=rec["isolation"], by=by, t0=time.time())))
    print(box, rec["isolation"], [p.parent.name for p in box.glob("*/ready")])
else:
    for b in sys.argv[2:]:
        box = Path(b); m = json.loads((box / "meta.json").read_text())
        r = run.finish(Path(m["base"]), Path(m["root"]), m["env"], Path(m["plugin"]), m["team"], time.monotonic(), 60, m["arm"], m["job"])
        r["isolation"] = m["iso"]; r["lead_bytes"] += m["by"]
        L = r["log"]; r["edit_span_s"] = round(max((l["t"] for l in L if l["who"] != "verifier"), default=0) - m["t0"], 1)
        r["diff"] = run.sh(["git", "log", "--oneline"], m["root"], m["env"]).stdout
        r["files"] = {str(p.relative_to(m["root"])): p.read_text() for p in Path(m["root"]).glob("kit/*.py")}
        (box / "result.json").write_text(json.dumps(r, indent=1))
        print(b.split("/")[-1], {k: r[k] for k in ("tests", "verifier", "outcome", "branches", "left_wt", "left_br", "denies", "edit_span_s", "isolation", "lead_bytes")}, m["root"])
        run.sh(["tmux", "kill-server"], m["root"], m["env"])
