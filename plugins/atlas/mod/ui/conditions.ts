// The conditions of the completion gate as a person reads them when one is open. Keys are the gate's letters
// (hooks/completion_gate_core.py _CONDITION_NAMES); `name` is its own short name, which its records carry.
export interface Condition { name: string; title: string; fix?: string }
export const CONDITIONS: Readonly<Record<string, Condition>> = {
  a: { name: 'no .atlas/evidence', title: 'No proof is saved yet', fix: 'Save the output that shows it works under .atlas/evidence' },
  b: { name: 'no verified finding', title: 'No independent check is recorded', fix: 'Have the verifier confirm the change' },
  c: { name: 'CHANGELOG empty', title: 'The changelog is empty', fix: 'Say what changed in docs/CHANGELOG.md' },
  d: { name: 'ROADMAP empty', title: 'The roadmap is empty', fix: 'Write the next steps in docs/ROADMAP.md' },
  e: { name: 'README empty', title: 'The README is empty', fix: 'Write what the project is in README.md' },
  f: { name: 'docs drift', title: 'The docs do not mention this change', fix: 'Add it to docs/CHANGELOG.md' },
  g: { name: 'unverified implementer', title: "An agent's change is not verified", fix: 'Run its tests and record the result' },
  h: { name: 'ROADMAP not reconciled', title: 'The roadmap is behind this change', fix: 'Update docs/ROADMAP.md' },
  i: { name: 'open todos', title: 'Plan steps are still open', fix: 'Finish them or drop them' },
  j: { name: 'worktrees left', title: 'Worktrees are left over', fix: 'Merge or remove them' },
  k: { name: 'no plan', title: 'There is no plan', fix: 'Write the steps down before the change' },
  l: { name: 'docs names not date-first', title: 'New docs need the date first in their name', fix: 'Rename them to start with the date' },
  m: { name: 'delegation mandate', title: 'Code changed with no test run or agent behind it', fix: 'Run the tests that cover it' },
  n: { name: 'status header missing', title: 'The reply has no status line', fix: 'Open the reply with the ATLAS line' },
  o: { name: 'required phases missing', title: 'The plan has no implement or verify step', fix: 'Add both to the plan' },
  p: { name: 'colony channel unused', title: 'The team never used its channel', fix: 'Have the workers report there' },
  q: { name: 'unmerged worker branches', title: "A worker's branch is not merged", fix: 'Merge it or drop it' },
  r: { name: 'done claimed with running agents or open todos', title: 'The reply says done with work still open', fix: 'Finish it, or say what is left' },
  s: { name: 'in-process workers without a tmux team', title: 'Agents ran outside a team', fix: 'Send parallel work to a team' },
  t: { name: 'test ratchet', title: 'Fewer tests pass than before', fix: 'Repair the tests that broke' },
  w: { name: 'running team unwatched', title: 'Nobody watches the running team', fix: 'Wait for the team, then read its result' },
  x: { name: 'header ahead of ledger', title: 'The reply says done before the proof is in', fix: 'Run the check first, then say done' },
  y: { name: 'branches left open', title: 'Branches are left open', fix: 'Merge or delete them' },
};
const BY_NAME = new Map(Object.values(CONDITIONS).map((c) => [c.name.toLowerCase(), c]));
export const conditionNamed = (name: string): Condition | undefined => BY_NAME.get(name.trim().toLowerCase());
