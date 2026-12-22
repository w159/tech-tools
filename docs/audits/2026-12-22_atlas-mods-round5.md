# Atlas mods round 5 (2026-12-22)

Branch `mods-round5`, built on main 3891bd0 (Atlas 18.5.1). The November rounds (ad17f583 and the round AC patch)
were never pushed and were lost when their cloud environment was replaced; this round was rebuilt from current main.

## Method

- Captures: `tools/mods-lab/capture.py` runs Claude Code 2.1.355 in tmux at 150 and 110 columns with the plugin
  loaded, against a local stand-in API (`fake_api.py`), so it works in a container that is not signed in. Each set has
  idle frames, working frames for one prompt, the finished frame, and frames after real mouse clicks on `health` and
  `gates`. The with-history set is a second session in a project whose first session ran three prompts.
- Yardstick: btop and htop captured at the same widths (`calibrate.sh`).
- Critics: four models (opus, sonnet, fable, haiku), each scoring btop, htop and Atlas on 10 dimensions in one table
  (`critic-prompt.md`). This harness differs from the November one (subagents instead of `claude -p`, a Pillow
  renderer, a stand-in API), so its numbers are not comparable with the November scores.

## Scores (mean of 10 dimensions)

| View | Build | opus | sonnet | fable | haiku | Atlas mean | btop mean | htop mean |
|---|---|---|---|---|---|---|---|---|
| fresh | main 3891bd0 | 4.0 | 4.5 | 4.5 | 4.2 | 4.30 | 8.05 | 6.53 |
| fresh | mods-round5 | 5.8 | 5.4 | 5.8 | 5.3 | 5.58 | 7.90 | 6.28 |
| with history | main 3891bd0 | 4.4 | 4.2 | 4.6 | 4.4 | 4.40 | 7.88 | 6.70 |
| with history | mods-round5 | 5.6 | 5.6 | 5.7 | 5.4 | 5.58 | 7.95 | 6.70 |

Every critic scored the branch higher than main in both views. The lowest branch score (5.3) is above the highest
main score (4.6), so the gain is larger than the critics' spread. btop still leads by about 2.3 points.

## What the critics still name on the branch

- The band's control set changes with width and state, and repeats the pane tabs.
- At 150 the idle band shows no live health, while the 110 strip does.
- Time windows and sparkline widths differ between views (4m, 7m, 15 s, 7.5 s buckets); `tools 1/m` shows with no tool
  calls.
- The gates header can read ok while a row reads not read or failed; one gate appears under two names.
- RECENT rows and the spark peak shift every second after a run with no new events.
- The health and gates tabs leave many blank rows; the runs chart draws equal bars with loose labels.
- Internal words leak: `this run err`, `bad group`, a gate named `Gates`, `classic.Stop`.
