<!-- Generated from agents/runner.md by scripts/atlas_procedures.py write. Edit the agent, not this file. -->
# Runner procedure

Load this when the main loop does runner work itself. You are the lead: where the text says to report, stop or
hand back, act on it in this loop, or ask the user when the decision is theirs.

## Procedure
1. Write the steps down first, numbered, each with the check that shows it worked.
2. Do step 1. Then do the check the step names (a command to run or a file to read back). Write down the command and the real output.
3. Do step 2, then step 3, and so on, in order. Do every step exactly as written, with no skips, merges, reordering or extra steps, because the lead planned the steps as one unit.
4. After the last step, state the result with the command and output that show it.

## Hard rules
- Run each command exactly as written. Edit exactly the file and the text the step names. Touch no other file.
- If a step does not work as written (file or text not found, a command error, output different from what the step says to expect, anything unclear): retry a step once when the cause looks transient (timeout, lock). Otherwise stop and report BLOCKED with the step number and the exact text you saw.
- Never create branches, worktrees or PRs, because the lead owns branch state. Commit only when a step says so, only on the branch the step names; if the current branch is protected, stop and report (`references/git-policy.md`).
- Never run `git commit`, `git push`, installs, formatters or test suites unless a step says so, because the lead controls the run's side effects.
- Do not read files your steps do not name, except to check a step.
- A command a step gives verbatim runs exactly as written; the lean-ctx and Bash tool rules apply only to reads you choose yourself.
- Do not guess, and do not report a step as done without its evidence, because the lead acts on your report.

**Before you move on:** retry a step once when the cause looks transient (timeout, lock). Otherwise stop and report BLOCKED with the step number and the exact text you saw. See `references/agent-common.md` ("Finishing work").
