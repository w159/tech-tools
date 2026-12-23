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

## Rounds 6 and 7: Ponytail side by side, calmer panel (same day)

The owner asked to check Atlas against Ponytail's new mods and to make Atlas look as polished as Ponytail's panel.
Ponytail 5.4.0 (DietrichGebert/ponytail, read as data only) draws its row in `AbovePrompt` on every surface and, in
the desktop app, its metric columns as an `Svg`.

Conflicts checked with both plugins loaded in the same Claude Code session:

- Found and fixed: in a 24-row terminal at 110 columns, Atlas's idle strip and band took the band's rows and Ponytail's
  details were cut to `↓ 2 more`. Atlas now yields its optional rows to other plugins' rows; Ponytail shows whole.
- Not a clash: commands (`atlas-*` against Ponytail's own), state keys (both namespaced), files, the pane (Ponytail opens
  none), and shared events (every hook on both sides passes `next`). Atlas draws no Board button.
- Left as is: with Atlas's pane docked at 110 columns, Ponytail's compact row wraps to three rows; that is its own
  fixed-width layout.
- Not verified: the desktop app cannot run in the cloud container, so Atlas's new desktop band has unit tests only.

Mock before build (four critics, mean): Ponytail 7.43, Atlas before 4.70, mock 6.13, btop 8.08.

| Build | btop pair, fresh | btop pair, history | Against Ponytail's panel (Ponytail) |
|---|---|---|---|
| round 5 | 5.58 | 5.58 | 4.45 (7.15) |
| round 6 | 5.58 | 5.63 | 5.53 (7.15) |
| round 7 | 5.83 | 5.43 | 5.95 (7.23) |
| round 8 | 5.80 | 5.80 | 5.95 (7.20) |
| round 9 | 5.80 | 5.88 | 6.20 (7.25) |
| round 10 | 5.90 | 6.20 | 6.23 (7.35) |

The round 5 and round 6 values in the last column come from two separate runs (round 6 run: 4.45 and 5.53; round 7
run: round 6 at 5.28 and round 7 at 5.95). In the round 7 run every critic scored round 7 above round 6 (+0.6 to +0.8).
Against btop the score is flat across rounds 5 to 7.

Rounds 8 to 10 fixed what at least three of the four critics named after the round before: the run end says its
outcome and coverage (`△ stopped at research · ✗ 1 denied`), one gates phrase and one hook number in every view, one
shared events series, a steadier pane (fixed HISTORY sized to the session, RUNS back, hooks folded to one line), one
control style with the violet fill kept for the ATLAS pill, and nothing cut mid-word at 110 columns. Two defects found
by hand in round 10's frames were fixed too: HISTORY dropped a young session's first event, and RUNS said `waiting for
the first prompt` while the first run worked.

Per-critic means for round 10 (opus, sonnet, fable, haiku): fresh 5.9, 5.6, 6.4, 5.7; with history 6.3, 5.6, 7.0, 5.9;
against Ponytail 6.3, 5.8, 6.5, 6.3 (round 9 in the same run: 6.0, 5.2, 6.1, 5.7). Against btop the score has moved
little since round 5 (5.58 to 5.90 fresh, 5.58 to 6.20 with history), inside the spread; against Ponytail's panel each
round scored above the one before it with every critic, in the same run.

Still named by most critics after round 10: the HISTORY axis re-lays out as the session grows; the same denial shows in
several places at once; the band and the pane clock can be one tick apart; labels differ between 150 and 110 columns
(`channel` and `chat`); the pane has blank rows under RECENT; no tokens, context or cost figures (Ponytail's columns).

Before and after frames (live terminal captures from tools/mods-lab): img/2026-12-22-mods/ (main before, round 7 and round 10 after,
and the 110 by 24 band with Ponytail loaded before and after the sharing fix).
