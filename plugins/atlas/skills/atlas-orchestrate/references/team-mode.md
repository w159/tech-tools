# Team mode (ATLAS_MODE=team)

Load this only when `ATLAS_MODE=team` is set. It is how Atlas worked by default before 19.0.0: the lead delegates, and
working roles run as subagents or tmux teams. Use it when a run is mostly independent slices, or when the lead's
context must stay almost empty. For the measured cost of that choice on small and medium tasks, see
`docs/audits/2026-12-25_atlas-19.0.0-single-loop/README.md` in the marketplace repository.

What changes against the main loop:

- The dispatch hook denies an inline edit of target code, the 7th inline op and the 13th read since the last dispatch.
- Working roles (implementer, test-engineer, runner, ui-runtime-tester) sent to the Agent tool are routed to
  `atlas_mux.py spawn-team`; no `WHY:` line is needed.
- With tmux on PATH, work of 2 or more slices or any code change gets the full team without `--role`:
  `atlas_mux.py spawn-team --class C --effort E --task-file F`, a `## member:` heading per slice.
- Every check at Stop is the same in both modes.

## The two laws that differ

1. **Lead inline is limited: at most one target-code file and a handful of reads for a lookup**, so the lead context stays free for decisions and integration. Reading across files, log or data analysis, a second target file or any multi-step change goes to a worker: discovery, code edits, bulk testing and durable docs/ writes. **Simple task** (`_simple_task`: one working seat or effort `low`, no team or crew launched in this run, edits touch at most one target-code file, `ATLAS_INLINE_SIMPLE` not `off`): the lead does it inline with no deny and no STOP nudge. `ATLAS_MODE=solo` is the explicit opt-in for small direct changes. The Stop gate still wants a code change delegated or tested. The implementer runs its slice's tests; the lead runs the final gate once.
2. **One message, many agents.** Independent stages dispatch in a *single* message so they run concurrently (~4-6 in flight) - this is the default, not an optimization. Sequential, one-per-message dispatch is reserved for a *real* data/ordering dependency (a stage genuinely needs an earlier stage's output); manufacturing that dependency to avoid fan-out is a violation. **Writers share one tree as a team:** when a wave holds more than one writer, run it as a crew (`atlas_crew.py run`): each writer leases disjoint files, peers talk on the run's IRC channel, and a file moves between them live with `irc give` / `irc claim`, never by branch or merge. Worktrees and branches are not the default and not required for parallel writers. Read-only agents fan out freely without isolation. As each returns, verify before spawning its dependents (see law 5 and the per-stage gate in step 3).

## The decision gate in team mode (mechanical - run this FIRST, every task)

Answer three yes/no questions before any other action:
1. More than one stage?
2. More than one surface (frontend/backend/db/config)?
3. Whole-repo or audit-scale?

If ANY is yes: your first move is to author a Workflow (see
`references/workflow-template.md`) OR dispatch a parallel wave in ONE message.
Unless the task is simple (see law 1) you may not proceed inline. This is a checklist, not a judgment call - the
`dispatch_tripwire.py` hook advises at 4 inline ops (`ATLAS_TRIPWIRE_THRESHOLD`) and, in orchestration
sessions, DENIES the 7th unsanctioned inline op since the last dispatch (reads of `.atlas/.run/board` and `.atlas/.run/briefs` with read-only commands, edits under `docs/` and `.atlas/`, and bookkeeping do not count; a shell call running `atlas_mux.py spawn-team` or `atlas_crew.py run` resets that count; lead integration commands neither count nor reset it: `git add`, `commit`, `merge`, `push`, `switch`, `branch`, `fetch`, `pull`, `tag`, `git worktree list|prune|remove`, `atlas_git.py`, `gh run list|view|watch`, `gh release list|view`; `git checkout`, apply, restore, reset, rm, mv, clean, stash, rebase, cherry-pick, revert, redirects and heredocs still count), or any `Edit`/`Write`/
`NotebookEdit` to non-docs paths (escape: `ATLAS_TRIPWIRE_HARD=off`), regardless. `docs/` and `.atlas/`
writes and URI writes (`agent://`, `xd://`) are not counted. A simple task (law 1) is exempt from all three, and so is a run under `ATLAS_MODE=solo`.

An unflagged session is armed from its footprint: once the main thread has edited 3 distinct code
files in a run (`ATLAS_FOOTPRINT_FILES`, 0 disables; docs, `.atlas/`, URI and temp writes exempt)
the tripwires arm and the lead is told once.

If ALL are no (a single trivial single-surface change): inline is allowed within law 1's
limit; anything more goes to `atlas:explorer` or `atlas:implementer`.
