# atlas-lab

Maintainer-only tooling moved out of the shipped plugin: done-claim eval (`hooks/done_claim_eval.py`, rubric),
verifier and decision evals, parity rig, the small-fix request count (`scripts/small_fix_bench.py`, real model), history and isolation benches, the scorecard and its probes (`scripts/`),
and the atlas-prompt evals (`skills/atlas-prompt/evals/`). Nothing here ships with `plugins/atlas`.

Run from the repo root; tests resolve plugin modules from `plugins/atlas` via `conftest.py`:
- one file: `cd tools/atlas-lab/scripts && ../../../.venv/bin/python -m pytest -q -p no:cacheprovider test_probe_misc.py`
- gate: `scripts/gate.sh push` runs the fast files, `scripts/gate.sh full` the slow list too (`scripts/gate-slow.txt`)
- eval CLI: `python3 plugins/atlas/hooks/done_claim.py --eval --split test`
