---
name: atlas-worktree
description: "Creates, reuses and tears down git worktrees with dirty-state protection. Use when a worktree is needed, to isolate a branch or parallel implementer wave, a spike or bakeoff needs its own checkout, or worktrees need cleanup at wave end."
user-invocable: false
when_to_use: "worktree isolation, own checkout, parallel waves, spike branch, clean up worktrees"
allowed-tools: Read, Glob, Grep, Bash, Write, Edit, AskUserQuestion
---

# atlas-worktree - atlas's portable worktree primitive

**This skill is atlas's own self-contained, host-portable worktree-isolation mechanism.** Atlas
cannot assume any external or harness-specific worktree skill is available on every host it runs
on, so every worktree mechanic atlas needs lives here. It is referenced by name from the
implementation-units reference of `atlas-orchestrate` (parallel implementer waves) and from the
other skills that need an isolated tree this session (`atlas-refactor`'s diff mode, `atlas-review`'s
`apply:local` path, `atlas-prototype`, `atlas-bakeoff` spikes). Callers invoke this skill by name;
they do not reimplement worktree commands, naming, or cleanup inline.

Mechanics and safety rules: isolation detection, one-branch-one-worktree, naming discipline,
non-fatal fetch, and refuse-on-failure. Worktrees are tracked in the
`.atlas/.run/worktrees.json` ledger, which lets sibling skills discover and reuse a tree
instead of creating duplicates the harness cannot see.

**One naming scheme (git policy).** Branch `worker/<name>`, worktree `.atlas/wt/<name>` - the
convention of `${CLAUDE_PLUGIN_ROOT}/scripts/atlas_wt.py`, the only one `atlas_git.py clean` and `atlas_wt.py prune`
understand (spawn-team members are `worker/<team>-<member>`). Worktrees are the exception, not the
default (crew leases on disjoint files come first) and are capped by `max_worktrees`. Full rules:
`${CLAUDE_PLUGIN_ROOT}/references/git-policy.md`.

Apply the Operating Contract to this entire task. It is injected below.

```!
cat "${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md"
```

If the contract did not load above, read `${CLAUDE_PLUGIN_ROOT}/references/operating-contract.md` and apply it before proceeding.

## Contents

- [Ledger: `.atlas/.run/worktrees.json`](#ledger-atlasrunworktreesjson)
- [CREATE - isolate work in a new linked worktree](#create---isolate-work-in-a-new-linked-worktree)
- [TEARDOWN - close worktrees out at wave end](#teardown---close-worktrees-out-at-wave-end)

## Ledger: `.atlas/.run/worktrees.json`

Every worktree this skill creates is recorded in `.atlas/.run/worktrees.json` (ephemeral run state
per the docs SSOT; `.atlas/.run/` is gitignored). The ledger is the discovery surface for
atlas-orchestrate and every sibling skill - read it before creating anything.

```json
{
  "worktrees": [
    {
      "id": "S2-U1",
      "path": ".atlas/wt/s2-u1-auth-retry",
      "branch": "worker/s2-u1-auth-retry",
      "head_sha": "abc1234",
      "base_branch": "main",
      "base_sha": "def5678",
      "created": "2026-09-23",
      "purpose": "implementer wave unit S2-U1",
      "status": "active"
    }
  ]
}
```

- `branch` is `null` for a detached (spike) worktree; `head_sha` records where it points.
- Only the orchestrator (or the single skill instance that owns the wave) writes the ledger;
  dispatched workers do not write it. Concurrent waves on one tree serialize through their owner.
- Status: `active` → `merged` or `removed` on teardown. On teardown the entry is dropped or the
  status updated in the same step - the ledger never lists a tree that no longer exists.

## CREATE - isolate work in a new linked worktree

**Done when:** a linked worktree exists at a reported path with a reported branch (or detached
SHA) and base commit, its ledger entry is written, and the caller knows where to work - or a
blocker has been reported instead.

1. **Detect existing isolation first.** Compare the resolved absolute git dir against the
   resolved absolute common git dir (git mixes absolute and relative forms, so a raw string
   compare yields a false "already isolated"):

   ```bash
   git rev-parse --absolute-git-dir
   (cd "$(git rev-parse --git-common-dir)" && pwd -P)
   ```

   Equal → normal checkout; continue. Different → a linked worktree or a submodule; distinguish
   with `git rev-parse --show-superproject-working-tree`. Non-empty → submodule, treat as a normal
   checkout. Empty → **already isolated**: report the current path (`git rev-parse --show-toplevel`)
   and branch and work in place - a worktree-from-worktree lands in the wrong tree and is invisible
   to whatever made the current one. Register that existing (e.g. harness-made) worktree in the
   ledger below with its observed path, branch, and HEAD so sibling skills discover and reuse it
   instead of creating a duplicate. In isolate-an-existing-ref mode, check that ref out in place
   rather than nesting.

2. **Discover before creating.** Read `.atlas/.run/worktrees.json`, then reconcile it against
   `git worktree list --porcelain`: prune entries whose path no longer exists or that git no longer
   reports (this is the stale-worktree detection; run `git worktree prune` afterward only if
   metadata is left over). If an `active` entry already matches the requested ref or purpose  -
   same base SHA and a compatible purpose - **reuse it**: report its path and branch and stop. Two
   worktrees for one job is a defect this step exists to prevent.

3. **One branch, one worktree.** A branch can be checked out in only one worktree at a time. If
   the named ref is already checked out anywhere (most commonly the primary checkout's current
   branch), do **not** create a second worktree: report that it is checked out at `<path>` and let
   the caller act (work there in place; or, only if a clean separate tree is essential and the
   caller confirms, create a *detached* worktree at the same commit).

4. **Run from the repo root:** `cd "$(git rev-parse --show-toplevel)"`. Without this, `.atlas/wt/<name>`
   lands in a subdirectory.

5. **Name it meaningfully.** Branch `worker/<name>`, path `.atlas/wt/<name>`, where `<name>` comes
   from the work description or unit id (`s2-u1-auth-retry`, `spike-cache-layout`) using the
   filesystem-safe slug rules from the docs SSOT. Never an opaque auto-generated name - the slug
   is what a human reading `git worktree list` uses to recognize the tree.

6. **Respect the cap, and ensure `.atlas/wt/` is gitignored before creating anything.** At
   `max_worktrees` (`atlas_git.py status`) do not create another: reuse one, or run
   `atlas_git.py clean` / `atlas_wt.py prune` to free a slot, and ask the user before removing
   anything dirty or unmerged. `git check-ignore -q .atlas/wt/` - **with the trailing slash**;
   not ignored → add a `.atlas/wt/` line to `.gitignore`.

7. **Resolve and track the base.** Base branch: the caller's named base, else origin's default
   branch, else `main`. `git fetch origin <base>` is **non-fatal** - no `origin` remote, a
   differently-named remote, or a local-only base is not an abort; continue with the local ref.
   Record the resolved base commit (`git rev-parse <base>`) as `base_sha`.

8. **Create, per mode:**
   - **New work (implementer unit, wave worker):** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_wt.py" add <name> --base <base>`
     (branch `worker/<name>`, path `.atlas/wt/<name>`).
     Branch mode because its commits are merged back (implementation-units §3 commit ownership).
   - **Existing branch or tag:** `git worktree add .atlas/wt/<name> <target-ref>` - subject to the
     one-branch rule in step 3.
   - **Pull request:** check out on a **local branch** - `git fetch origin pull/<n>/head:pr-<n>` then
     `git worktree add .atlas/wt/<name> pr-<n>` (plain git, no `gh` required). Never a detached
     `FETCH_HEAD`: it orphans the commits instead of updating the PR. The fork-safe variant - detach,
     then `gh pr checkout <n>` inside the tree - is optional, only when the `gh` CLI is already
     available and push-tracking back to the PR is needed. Subject to the one-branch rule in step 3.
   - **Detached spike / bakeoff experiment:** `git worktree add --detach .atlas/wt/<name> <ref>`.
     Detached because its commits are disposable output to be diffed and reported, not merged. If
     the caller later wants to keep a spike's work, create a branch at its HEAD
     (`git branch worker/<name> HEAD` from inside the tree) before teardown.

9. **Write the ledger entry** (step-9 fields above), then report path, branch or detached SHA,
   and `base_sha`. A wave worker's dispatch prompt carries the intended `base_sha`, and the worker
   verifies its checkout's HEAD matches it before editing (implementation-units §3) - a
   harness-managed copy may have been cut from a different base.

**If `git worktree add` fails with a sandbox or permission error**, the requested isolation does
not exist. Do **not** proceed in the current checkout - the caller chose isolation specifically to
avoid it. Report the failure and ask, offering options such as "work in the current checkout" vs
"stop and resolve the permission issue" (`AskUserQuestion` where available, numbered options in
chat otherwise, under `DECISION NEEDED:` at the top of the reply, then end the turn). Wait for the answer, and do not retry alternative paths automatically.

## TEARDOWN - close worktrees out at wave end

Team workers (`atlas_mux.py`): workers commit their own work in their worktree before exit. `atlas_mux.py reap` auto-commits any leftovers, then merges the branch back (clean lead tree) or applies the worker diff on top of the lead tree with --3way (dirty lead tree, snapshot base), and deletes the worktree and branch. A real conflict keeps the worktree and branch and is reported with the files; unmerged work is never force-removed. Session boot also starts a detached `atlas_mux.py reap-stale --root <repo>` (kill switches `ATLAS_GIT_GUARD=off`, `ATLAS_GIT_AUTOCLEAN=off`) that reaps teams whose lead session died, or whose session is held open only by dead panes with no `wait` running: 5 minutes after the last exit when every seat succeeded, 30 minutes otherwise. The sweep also runs from the Stop hook and after `spawn-team` while team records exist, one per repo at a time. `wait` itself reaps a team whose seats all succeeded, so an explicit `reap` afterwards is a no-op; a best-of-N team loses its panes but keeps its record and worktrees for `pick-attempt`. A team with a seat that never reported, or a cut-off Pi seat that can resume, is kept. Swept teams get the same automatic merge as `reap`, with no question; a conflict leaves the branch and worktree in place.

Closing worktrees is part of done, not cleanup garnish (completion-gate condition (j)); at done the lead runs `atlas_git.py finish`, which does steps 3 to 5 below for every branch and worktree atlas made (merge locally, remove, delete; no question). A branch of the user's opened under `.atlas/wt/` loses only its worktree. For each
tree, in dependency order:

1. **Inspect the actual tree, not the report:** `git -C <path> status --porcelain` and
   `git -C <path> log --oneline <base_sha>..HEAD`.
2. **Dirty-state protection:** **refuse to remove a worktree with uncommitted changes without
   explicit confirmation.** Present what is dirty and offer: commit it inside the worktree
   (unit-scoped staging only - never `git add .`), stash it, or explicitly discard with the
   caller's confirmation. Do not discard silently or use `git worktree remove
   --force` to bypass this step, because it deletes uncommitted work for good -
   `--force` on a dirty tree requires the caller's explicit yes at the point of risk, per change.
3. **Land the work.** Branched tree: merge its branch into the local branch
   (`atlas_wt.py merge <name>`, `--no-ff`, one branch at a time), revalidating remaining wave results against the advancing
   tree (implementation-units §3 integration steps). Detached spike: diff against `base_sha` and
   report findings; removal discards any commits, which requires the confirmation in step 2 if
   commits exist.
4. **Remove:** `atlas_wt.py prune` (or `git worktree remove <path>`; no `--force` unless step 2's explicit confirmation
   was given for a dirty tree). Update the ledger: mark the entry `removed` or drop it.
5. **Branch disposition.** A branch this skill created (`worker/` prefix) whose work merged in
   step 3: `atlas_git.py clean` (or `git branch -d worker/<name>`) - safe delete, which refuses unmerged branches. If it
   refuses, leave the branch in place and report that its committed work is still reachable
   there. Never `git branch -D` from this skill, because it deletes unmerged commits. Ask the user before deleting unmerged or dirty work. Detached spikes have no branch to delete.
6. **Do not push from this skill**, because offering the push is the completion gate's and the
   user's decision.

A run that opened worktrees is not finished until every one is merged (or reported as a spike
diff) and removed, and the ledger agrees with `git worktree list --porcelain`.
