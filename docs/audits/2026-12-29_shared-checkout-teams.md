# Atlas 19.5.0: a tmux team works in one checkout

Date: 2026-12-29. Before: main at 19.4.4 (`bc5f9e19`). The idea is from the branch `claude/project-thread-lszmlr`
(`e2066d60`, 17.56.0, Dec 15), which was never landed. The owner's rule for it: keep it if it improves functionality
and output quality.

## What main did

`spawn-team` gave every editing member its own git worktree and `worker/` branch when two members' declared paths
overlapped or a member declared none. Leads are never told to write `PATHS:` lines (no skill text mentions them), so
that was nearly every team of two editors. The skill text already promised the opposite ("parallel slices ... share
ONE tree: disjoint file leases ... no worktrees, no branches").

## Each part of the old branch

| Part | Verdict | Why |
|---|---|---|
| File leases in one checkout | Keep, rewritten | As written it lost work or blocked in 4 of the first 10 scripted jobs (below). The rewrite does not. |
| tmux found outside `PATH` | Keep | With tmux only in `~/.local/bin`, main chose the no-tmux transport; now tmux. |
| Sweep of stray worker branches | Drop | `atlas_git.py clean`, `reap-stale` and auto-reap on main (17.56 to 18.12) already do this. |
| Two test fixes | Drop | main has both. |

### What the old leases got wrong

| Job | Old branch | Now |
|---|---|---|
| Each member needs the other's file | both blocked until they gave up, 2 of 4 tests | a file left alone for 10 s moves over, 4 of 4 |
| A member runs `git stash` | peer's work gone, 1 of 2 | refused, 2 of 2 |
| A member runs `git checkout -- .` | peer's work gone, 1 of 2 | refused, 2 of 2 |
| A member overwrites every file from a shell loop | peer's work gone, 1 of 2 | the same, see Limits |

The rewrite also drops `lease give`, contested paths, a special rule for declared files, and the sweep.

## Scripted jobs (tools/atlas-lab/team_share/run.py)

Real: `spawn-team`, tmux panes, `run-worker`, the board, `wait`, `reap`, git, and Atlas's own PreToolUse chain asked
before every edit and shell command. Scripted: the members, which run a fixed list of edits and retry a refused edit
for up to 40 s. 13 small jobs, two editors and a verifier, twice each, 5 at a time on 4 cores. "Finished" means every
test passes in the lead's checkout after `reap`, with no help from the lead.

| | main 19.4.4 | 19.5.0 |
|---|---|---|
| Runs finished | 24 of 26 | 24 of 26 |
| Verifier saw the finished work pass | 4 of 26 | 24 of 26 |
| Worktrees made / left behind | 48 / 2 | 0 / 0 |
| Worker branches left behind | 2 | 0 |
| Seconds from spawn to reaped, median | 5.2 | 4.6 |
| Bytes the lead reads from spawn, wait and reap, mean | 3186 | 2290 |

The two versions fail on different jobs:

| Job | main | 19.5.0 |
|---|---|---|
| Both add a line to one registry | 1 of 3 tests, one branch left to merge by hand | 3 of 3 |
| A member overwrites every file from a shell loop | 2 of 2 | 1 of 2 |
| The second member needs the first's new function | finished, 16 s (it never sees the function and gives up waiting) | finished, 4 s |
| Each member needs the other's file | finished, 5 s | finished, 13 s (10 s wait) |

The other nine finish on both: separate files, one file far apart, unsaved work in the lead's checkout, a member that
dies holding a file, a member whose window is killed, `git stash`, `git checkout -- .`, two whole-file writes, and
declared halves where one needs the other's file (4 s on main, 13 s now).

main's verifier starts before the branches are merged. Its brief names each branch, so it can check each half, but the
combination exists nowhere yet.

Four members adding to one registry (`--role implementer --count 4`, no verifier, twice): main ended at 1 of 5 tests
with three branches left to merge by hand, both times; 19.5.0 at 5 of 5 with none left.

## Real model (live.py)

Same path, but each editing seat was a real model (one Claude session per seat, same model everywhere) that got its
real brief and could touch files only through Atlas's PreToolUse chain. The verifier was scripted (it runs the tests).
Two jobs, two runs each, 8 teams, 16 seats.

| Job | main | 19.5.0 |
|---|---|---|
| Four commands registered in one file: tests passing in the lead's checkout | 2 of 5, 2 of 5 | 5 of 5, 5 of 5 |
| ... branch left to merge by hand | 1, 1 | 0, 0 |
| ... slower seat, seconds | 51, 52 | 62, 39 |
| Parser and the report built on it: tests passing | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 |
| ... slower seat, seconds | 82, 37 | 26, 25 |
| Tokens, all 8 seats | 1,299,204 | 1,286,382 |

Tokens are the same within 1%; most of each seat's count is the session's own fixed context. On main every member
reported DONE on the job that ended at 2 of 5, rightly for its own half, and said the merge was still to do. Five of
the eight seats on main reached into a peer's worktree to test the halves together. The first 62 s run had a 20 s wait for a held file; it is 10 s
since.

## Real Pi

`tools/atlas-lab/scripts/atlas_pi_rig.py --only team-share,team` (pi 1.12.0, the repo installed with `pi install`, tmux
seats, a scripted model): 15 of 15 checks. Two editing seats share `app.py`: the second is refused with the holder's
name, its `git stash` is refused, `lease --wait` gets it the file, both edits end up in the checkout, and there is no
worktree or worker branch.

## Limits

- A write whose path is built at run time (a loop, a script, a formatter) is not seen. Worktrees do protect against
  that. The verifier now runs on the combined tree and did report it.
- Two members that need each other's files wait up to 10 s per hand-over.
- A member's test run can fail because a peer's half is unfinished. The brief says that is not theirs to fix.
- What a failed team wrote stays in the checkout, next to any unsaved work of the lead, as with edits made in the main
  session.
- `ATLAS_ISOLATION=worktree` still gives the old behavior.

## Not tested

The owner's Mac, Pi or Claude Code seats signed in to a provider (the command line has no sign-in here, so the real
model ran as described above), and a real model in teams of more than two editors.

## Tests

`test_atlas_lease.py` (22: table, guard, the real dispatcher, spawn and reap, tmux lookup). They caught one bug the
jobs had missed: a team with a `PATHS:` line did not start.
