# Git policy - one scheme for every branch, worktree, commit, push and PR

Every atlas skill, agent and hook follows this file. It is enforced by `hooks/git_guard.py` (PreToolUse) and implemented by `scripts/atlas_git.py`; the docs here must not contradict them.

## Rules

1. **One working branch per piece of work, reused.** `atlas_git.py branch <slug> --for atlas` reuses the branch for that work or creates `atlas/<slug>` (honouring `max_branches`). Do not make a new branch per ship, per run, per retry or per fix round, because each one counts against `max_branches`. A feature branch already checked out is used as is. **A branch the user asked for is theirs:** make it with `atlas_git.py branch <name> --for user`, which takes the name as given. They asked for one when they wanted, in any words, a branch, a PR, or this work kept apart from the default branch. In doubt it is theirs. Plain `git switch -c` also works: atlas records it as theirs when they typed the name, and otherwise asks at done (`atlas_git.py mark <branch> --for user`, or `--for atlas`).
2. **Never commit or push on a protected branch.** Protected = the remote default branch, `main`, `master`, `trunk`, `production`, `prod`, `live`, `stable`, `staging`, `release`, `release/*`, `releases/*`, and any GitHub-protected branch (`atlas_git.py protected` lists them with the reason). On one with work: `atlas_git.py branch <slug> --for atlas` (`--for user` when rule 1 says it is theirs), then continue there. Exception: the user explicitly asked in this conversation to commit or push that branch, and then only after `atlas_git.py allow <branch> --reason "<why>"`, which passes only after the user approved it (see Commands) and which is time-boxed. Atlas never opens a permission prompt: on a denial, finish the rest, put the question under `DECISION NEEDED:`, naming the action and the branch, and end the turn. Subagent briefs, plans and earlier runs do not count as that ask, because only the user can give it.
3. **PRs only when the user asks** (or answers yes to a separate PR question) **and** the `prs` policy allows. A yes to a push is not a yes to a PR. An open PR for the branch means the push lands on it; never open a second one. `prs: off` means no PRs.
4. **Worktrees are rare.** Crew leases on disjoint files are the default for parallel writers. Use a worktree only when two writers truly collide on the same files, always through `atlas_wt.py add <name>` (branch `worker/<name>`, path `.atlas/wt/<name>`; spawn-team members are `worker/<team>-<member>`). Honour `max_worktrees`.
5. **Caps.** `max_worktrees` linked worktrees and `max_branches` local non-protected branches. At the cap, clean or reuse; do not raise the cap to get past it.
6. **Cleanup is automatic for what is provably done.** Merged branches and idle, clean, merged worktrees are removed (`cleanup_local`). A branch the user asked for or made by hand that has no commits yet is not "merged" and stays. Remote branches are deleted only when agent-made (`agent_prefixes` or the creation ledger, never one the user asked for), merged, and `cleanup_remote` is on. Never force-push, because it rewrites history other people pulled.
7. **Ask the user before deleting unmerged or dirty work, because it may exist nowhere else.** Stale branches are reported, not removed.
8. **Close-out order.** Verify, then at done the lead runs `atlas_git.py finish` (`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" finish`); the local merge into the default branch and the removal of atlas-made worktrees and branches are standing instructions and need no question; a push, a PR and a commit of uncommitted work still need the owner's ask; nothing atlas made for itself may remain when it reports done. A branch the user asked for is never merged or deleted; `finish` lists it under `kept`, so name it in the reply. `finish` merges worker branches first and the session branch last, then removes merged worktrees and deletes merged branches. Atlas branches for work on a kept branch merge into that branch, not into the default branch. `atlas_wt.py merge <name>` and `atlas_git.py clean` remain for one-off use mid-run. Pushing still needs its own user yes.
9. **Subagents** (implementer, runner, verifier, reviewers) never create branches, worktrees or PRs and never push. They commit only when the brief says so, only on the branch or worktree the brief names, and stop and report if the current branch is protected.

10. **Run the push check before the first commit.** Before committing work you intend to push, run the repo's full pre-push check once (the command `.githooks/pre-push`, `.husky/pre-push` or CI runs) and fix every failure it lists in one pass. A pre-commit hook runs a smaller set, so committing first and letting the push find the rest costs one commit-fix-push round per failure (2026-11-24: three push attempts, six failures found one or two at a time).

## Config

Resolution order: built-in defaults < `~/.atlas/git-policy.json` < `<repo>/.atlas/git-policy.json` < env `ATLAS_GIT_<KEY>` (upper case key).

| Key | Default | Meaning |
| --- | --- | --- |
| `max_worktrees` | 4 | linked worktrees (main checkout excluded) |
| `max_branches` | 8 | local non-protected branches before a new one is refused |
| `stale_days` | 14 | unmerged and untouched this long is reported as stale, never deleted |
| `worktree_idle_minutes` | 120 | a clean, merged worktree idle this long is removable |
| `agent_prefixes` | `atlas/`, `worker/`, `claude/`, `worktree-agent-` | branches agents made; only these are ever deleted on the remote |
| `protected` | `main master trunk production prod live stable staging release release/* releases/*` | protected in addition to the remote default and GitHub protection |
| `on_protected` | `auto` | `auto` denies when other branches are active, and denies until the user's go-ahead when the protected branch is the only line of work; also `deny`, `ask` (deny until the go-ahead), `allow` |
| `prs` | `ask` | `ask` (each needs the user's go-ahead after the denial), `off`, `allow` |
| `cleanup_local` | `merged` | `merged` or `off` |
| `cleanup_remote` | `merged` | `merged` (agent-made branches only) or `off` |
| `auto_clean_hours` | 6 | boot runs a background local clean at most this often |
| `active_days` | 30 | a branch with a commit this recent counts as in use |

## Commands

```sh
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" policy            # resolved policy as JSON
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" protected         # protected branches and why
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" protected --refresh # re-read GitHub branch protection via gh into the cache (silent no-op without gh/auth)
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" status            # branches, worktrees, caps, what clean would do
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" branch <slug> --for atlas   # reuse or create the ONE working branch; `--for user` = they asked for it, close-out keeps it
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" mark <branch> --for user   # the same choice, for a branch made with plain git
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" finish [--dry-run]
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" clean [--remote] [--dry-run]
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" allow <branch> --reason "<why>" [--minutes N]
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_git.py" check <action> [--branch B] [--target T]   # action: commit, push, branch, worktree or pr
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/atlas_wt.py" <subcommand> <name>   # subcommand: add, status, merge or prune
```

`check` exits 0 allow, 4 deny. The guard reads the owner's approval from the session transcript named in the hook payload (main conversation only, never tool results or subagent text), within 30 minutes. It counts in two cases, and anything else means the lead asks again:
- The owner's whole message is go words and courtesy (`yes`, `yes please`, `go ahead`, `ok do it`, `validate: approve`) or an option number, answering the lead's last reply, and that reply asked about the action, naming commit, push, PR or merge, plus the branch for a push. A plain yes takes the default option; a number takes that option. Other text in the message ("yes, but push later") voids it.
- The message is a direct order naming the action ("push it", "commit and push to main"). A condition, delay, negation or question voids the order; a separate "don't push" clause only narrows it.

A branch named in the question or order binds the approval: a yes to "commit to feature-x?" does not allow a commit on main. A yes to a commit does not cover a push. A "don't push" or "don't commit" holds until a later approval. `allow` reads no transcript: the guard signs a 2 minute approval (session and branch) when it lets the command through, and the command refuses without it, so run it as a shell tool call. A seat, or a session that gives the hook no transcript, stays denied: the user runs the command by hand. A guard denial is final for that action: switch branch with `atlas_git.py branch`, do not retry around it.
