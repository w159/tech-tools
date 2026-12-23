# Atlas Colony

The colony was a set of worker agents that atlas spawned as live terminal panes through a vendored terminal multiplexer and its web UI, with a tailnet front for browser or phone access. That whole stack was removed from the plugin on 2026-12-07: the vendored multiplexer and web UI, the remote front, the pane transport in `atlas_mux`, the session-boot autostart, the related environment knobs, the mod `steer` intent, the dashboard fleet strip, the inspector and Launch agent.

## What replaces it

- **Teams run on tmux.** `atlas_mux.py spawn-team` starts a tmux team (fallback: `claude-bg`); use `wait --team T` and `reap --team T` to collect results. The default is the full matrix team (no `--role`); read-only and closing roles run in-process; `wait` prints `progress: k/m seats reported, running: <names>` for the lead's one-line tally.
- **Worktree work reaches the lead tree before a held verifier starts.** A team's verifier is held until the other members exit. For a snapshot-base team (`rec["base"]`, a dirty lead tree) `wait` first commits the worktrees and applies them back to the lead tree (`_hand_back_before_launch`, called from `_release_held_members`), then launches the verifier. On a conflict or a skipped member the verifier stays held, the team stays waitable, and the `wait` JSON carries `blocked: "verifier held, worker changes not applied to the lead tree: <member>: conflicts in <files>"`. A member handed back this way is recorded as `handed_back` in the team file, and `reap` skips it. Merge-back teams (clean lead tree) are unchanged.
- **Team ids do not repeat after a reap.** `spawn-team` passes `int(time.time())` as a nonce to `build_team`, so the same task, class and paths no longer reissue the id, archive, branches and worktrees of a reaped team. `--team-id` still sets the id. A `--dry-run` id can therefore differ from the id of the real spawn.
- **Brief output.** `spawn-team` prints `next: atlas_mux.py wait --team T` only when at least one member started (`_brief_spawn_team`). Every seat profile may run `python3 <scripts>/atlas_finding.py *` (`worker_allow`), so a verifier seat can file its finding. The user-level `lean-ctx hook rewrite` hook turns `python3 X ...` into `<lean-ctx> -c 'python3 X ...'` before the permission check, so when `lean-ctx` is on PATH `worker_allow` also adds the wrapped form of each pinned `python3` rule (note, notes, report, finding); both forms are allowed and no wider rule is added. Exec and edit seats' `pytest` and `git` rules are not wrapped and can still be refused for approval.
- **Colony dashboard view.** The dashboard keeps a Colony view with the board, the channels and team rows. Send records a message on the board.
- **Rig seats.** `atlas_seats` still provides the seat roster, for the dashboard only.
- **Mod squad logic.** It moved to `mod/data/squad.ts`.

See `docs/architecture/atlas-channels.md`, `docs/architecture/atlas-workboard.md` and `docs/architecture/command-center-redesign.md` for the current surfaces.

## Close-out

At done the lead runs `python3 plugins/atlas/scripts/atlas_git.py finish [--root R] [--dry-run] [--json]`. It brings every atlas-made branch and worktree home, locally. Nothing atlas made for itself may remain when the lead reports done, and a branch the owner asked for is never merged or deleted. The merge into the default branch and the removal of atlas-made worktrees and branches are standing instructions and need no question; a push, a PR and a commit of uncommitted work still need the owner's ask.

`leftovers(root)` lists what is still open: one row per branch, worktree or session branch (the branch the lead tree is on when it is agent-made and not the default), with `kind`, `name`, `path`, `state` (merged, unmerged, dirty) and a one-sentence `reason`. For close-out a branch counts as atlas-made only when the creation ledger (`.atlas/.run/git-ledger.json`, `note_created`) says atlas made it for its own work, so a name prefix alone proves nothing; any linked worktree under `<root>/.atlas/wt/` also counts, and when its branch is not atlas's only the worktree is listed (`keeps` names the branch, state `open`).

Whose a branch is (`for` in the ledger):

| `for` | Set by | Close-out |
| --- | --- | --- |
| `atlas` | `atlas_wt.py add`, `atlas_mux.py`, `atlas_git.py branch <slug> --for atlas`, a plain-git `worker/` branch, `mark --for atlas` | merged home and deleted |
| `user` | `atlas_git.py branch <name> --for user`, `mark --for user`, or plain git when the owner typed the name in the session | left as it is, listed under `kept` |
| `?` | plain git, or `branch` without `--for`, when nothing above settles it | left as it is; the session that made it is asked at done, another session only gets a `note` |

Code cannot tell from the owner's wording whether they asked for a branch, so it never guesses: the lead, which read the request, says it once, and until then nothing is merged or deleted. Entries written up to 18.8.0 hold only a time; of those, only `atlas/` and `worker/` names count as atlas's.

`home` is where a row's work is merged. It is the default branch, unless the branch was started from one that close-out keeps (`into` in the ledger) or carries commits of one that the default branch lacks; then it is that branch, so the kept branch's work never reaches the default branch through a worker. Branch names reach git as full `refs/heads/` names, so a name starting with a dash is safe. The default branch and worktrees atlas did not make never appear.

What `finish` does, in order:

1. Refuses up front (`_refusals`), changing nothing, when the repo has no commits or no default branch, the lead tree has uncommitted changes to tracked files, HEAD is detached, or a merge or rebase is in progress. The result is `ok: false` with a `blocked` list of `{name, reason, fix}`.
2. Merges each agent-made branch that is not yet in its home: fast-forward when possible, else a merge commit. Worker branches go first, the session branch last. It never rebases, pushes or fetches. When the lead tree is on the session branch, it switches that tree to the home branch for the merge and stays there. When the home branch is checked out in another worktree, the merge runs in that worktree if it is clean, else that item is blocked.
3. Removes the worktree of each branch now proven merged (`git worktree remove` without force: a worktree holding uncommitted or untracked work blocks that item), then deletes the branch with `git branch -D`, which is safe because `is_merged()` just proved it. A detached agent-made worktree is removed when merged and blocked otherwise. `worktree prune` runs before the merges and again at the end.
4. Prints `{ok, default, merged, removed, kept, blocked, note}` and exits 0 only when `leftovers()` is empty afterwards and no branch of this session is still `?`, else 1. A `note` says when the default branch is behind its remote-tracking ref; the merge still happens locally, so pull before pushing.

Refusals and what they leave:

- A merge conflict: that merge is aborted, the branch and its worktree stay exactly as they were, the conflicting file names go in `blocked`, and the other items proceed.
- A dirty or untracked worktree: the branch may still be merged, but the worktree and the branch stay and the item is blocked; commit or discard that work yourself, then rerun.
- The home branch is not checked out anywhere and the lead tree is not on the session branch that goes there: nothing is merged into it; the item is blocked with the fix `git checkout <home>`.
- The home branch is protected and is not the default branch: nothing is merged into it; the fix is to ask the owner.
- The branch is checked out in the lead tree while the default branch is checked out elsewhere: everything is merged (listed in `merged`), but the session branch stays; the blocked row names the other worktree and says to switch it off the default branch or remove it, then rerun `finish`.
- An untracked file in the tree that will receive the merge (or the switch to the default branch) is tracked by the default branch or a branch to merge: nothing is merged; the item is blocked and names the file.
- The default branch is checked out in another worktree with uncommitted tracked changes: nothing is merged; the item is blocked.
- Any up-front refusal: nothing changes.

`--dry-run` prints the same plan and changes nothing (it does not prune and does not merge, so a conflict only shows on a real run). `--json` is accepted, and the output is always JSON. A second run on a clean repo prints `ok: true` with empty lists.

Stop rule (y, `hooks/gate_delegation.py`, wired in `hooks/completion_gate_core.py`): a non-worker orchestrating session that ends its turn with a `done` header while `leftovers()` is not empty, or while a branch it made is still `?` (`unsaid()`), is blocked. For the second it puts the question with both `mark` commands. The message lists up to five leftovers and names `atlas_git.py finish`. When finish would itself be blocked by something only the owner can decide (uncommitted changes, a conflict), the message says to ask under `DECISION NEEDED:` and use a header other than `done`. It does not block a header other than `done`, a worker seat, a sidechain (subagent) payload, a directory that is not a git repo, or a clean repo. It uses the same loop cap as the other Stop rules (`_block_loop_state`) and fails open on any error. Off switch: `ATLAS_WT_GATE=off`.

`atlas_mux.py reap` prints `next: atlas_git.py finish` when leftovers remain after the reap and no team file of this root is still running. The line is human output only; `reap --json` stays one object.
