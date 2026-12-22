#!/usr/bin/env python3
"""Fill critic-prompt.md for one capture set and one critic model.

usage: fill_prompt.py LABEL MODEL CAL F150 F110 OUTDIR [--seeded] PNG...
Writes OUTDIR/prompt-LABEL-MODEL.md; the critic writes OUTDIR/LABEL-MODEL.md.
"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
seeded = "--seeded" in args
args = [a for a in args if a != "--seeded"]
label, model, cal, f150, f110, outdir, *pngs = args
text = open(os.path.join(here, "critic-prompt.md")).read()
seed = ("These captures are from a SECOND session in a project where an earlier session already ran three prompts, "
        "so any history Atlas keeps should show. " if seeded else "")
out = os.path.join(outdir, f"{label}-{model}.md")
for k, v in {"{CAL}": cal, "{F150}": f150, "{F110}": f110, "{PNGS}": " ".join(pngs), "{SEEDED}": seed,
             "{OUT}": out}.items():
    text = text.replace(k, v)
path = os.path.join(outdir, f"prompt-{label}-{model}.md")
open(path, "w").write(text)
print(path)
