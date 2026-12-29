# Working habits against model, effort and time (2026-12-29)

The owner gets better results from Claude Duet than from Claude Code or Pi with the same prompt. This audit asks which
part of that comes from how the agent works, puts that part into Atlas, and measures it again. It is about changes to
code that exists. New products from one prompt are in [the build loop audit](../2026-12-29_atlas-build-loop/README.md).

## Result

On four jobs that were new to the rules, blind reviewers gave a draft of the new Atlas 8.3 of 10, the Atlas before it 7.1,
no Atlas 6.9 and a page of Duet-like working rules 8.8. That is the only clean round. The released wording was tuned on what
two rounds with those jobs showed, and got 7.8 against 6.7 for 19.4.4, better in all 8 reviews. It is still behind the
page of rules (8.7), and it is slow: about seven times as long as no Atlas in the two rounds where both ran.

## How it was compared

- **Jobs:** ten small projects with one short message each, the way the owner writes them ("The weekly report totals are
  wrong again"). D1 to D6 were used while building, H1 to H4 only afterwards. They are in `tools/atlas-lab/habits_tasks/`.
- **Arms:** `plain` (no rules), `rules` (one page, `tools/atlas-lab/habits_tasks/working_rules.md`, written from what a
  user of Duet can see: how its tasks went and what it delivered), and Atlas before and after.
- **Same for all:** one real model at one effort, the same single tool, no network, nobody to ask. So the differences
  below cannot come from model or effort. Time was not held equal; it is in the tables.
- **Scoring:** 19 or 20 checks per job that the agent never saw, then two fresh reviewers per job who got the results under
  letters, ran them side by side and counted only faults they reproduced. "Serious" means the owner will meet it.
- **Not Claude Code or Pi themselves:** they are not signed in to a model here. The agents worked through a stand-in that
  ran Atlas's real hooks, style, skills and verifier. The last section has the command for the real programs.

## Which habits matter (D1 to D6)

| Arm | Overall | Work | Message | Serious faults per run | Hidden checks | Minutes |
|---|---|---|---|---|---|---|
| plain | 7.5 | 7.3 | 7.9 | 1.25 | 119/120 | 3.8 |
| rules | 8.8 | 9.0 | 8.5 | 0.0 | 118/120 | 22.3 |
| atlas 19.2.0 | 6.2 | 6.3 | 6.25 | 1.33 | 104/120 | 16.5 |

One run per job, 12 reviews. `rules` came first in all 12. The hidden checks hardly tell the arms apart; what the
reviewers found does. Then one habit was left out at a time (D3, D5 and D6, 6 reviews):

| Left out | Overall | Serious faults | Minutes |
|---|---|---|---|
| nothing | 8.5 | 0.0 | 26 |
| looking before deciding | 8.7 | 0.0 | 21 |
| the list of what must exist | 8.5 | 0.0 | 21 |
| the way to report | 8.3 | 0.17 | 25 |
| the attack by a second agent | 8.0 | 0.67 | 5 |
| everything but the attack | 7.2 | 1.0 | 22 |
| everything (`plain`) | 6.5 | 1.0 | 3 |

- Taking the outcome as the job (what the words imply, the project's own rules, sibling places, stored data, docs) gives
  most of the gain, about 1.5 points in about 5 minutes.
- A second agent that attacks the finished work adds about half a point and most of the time. Without the rest it adds little.
- The list and the look overlap: either one can go without a loss that six reviews can show.

## Where Atlas got in the way

| What happened with the real model | Now |
|---|---|
| D4: the test gate judged the reason for the change against an old failure, showed no text, and could not be satisfied again. The run gave up with 5 of 20 checks | A newer failing run replaces the old one, a reason that does not fit is said right after the run, with the failure's own text in the refusal |
| D3: the summary of Node's built-in test runner was not read, so finished work could not be closed | Both of its formats are read |
| Three endings in a row refused because a project's own docs were not named Atlas's way | Only names this run created are judged |
| In every run the first verifier report was sent back for its form, one of them because it showed the failure it had found | The form is in the verifier's instructions, and a verifier may report a failure |
| "Build only the items named" left sibling faults in place; closing messages were about Atlas | The rules below |

## What changed in Atlas

The rules are in the output style, which Claude Code, Pi and omp share: the outcome is yours, settle small things, use the
result as its owner would, have it attacked, and keep Atlas out of the closing message. The verifier now attacks a
finished change against the owner's own words, and calls work `rejected` only for faults the owner would meet. At most three
verifiers per job. The style got a little shorter (6,929 bytes, 6,985 before).

What the gates now let through that they refused before: a newer failing run in place of the old one, a rejecting verifier
whose last run failed, and older docs names of the project. Nothing changed in what needs the owner's yes for a push, a
pull request, a commit or a merge. Atlas does ask less often about small design choices: it settles those and says which.

## Again, on H1 to H4

Each row is four runs and eight reviews.

| Round | Arm | Overall | Work | Message | Serious faults | Hidden checks | Minutes | Endings refused |
|---|---|---|---|---|---|---|---|---|
| 1 | plain | 6.9 | 6.8 | 7.4 | 1.75 | 79/79 | 7 | |
| 1 | rules | 8.8 | 8.9 | 8.7 | 0.0 | 79/79 | 49 | |
| 1 | Atlas before | 7.1 | 7.3 | 6.9 | 1.38 | 79/79 | 24 | 7 |
| 1 | new Atlas, draft | 8.3 | 8.4 | 8.2 | 0.13 | 79/79 | 52 | 0 |
| 2 | plain | 7.3 | 7.3 | 7.7 | 1.25 | 79/79 | 8 | |
| 2 | rules | 8.5 | 8.4 | 8.4 | 0.38 | 78/79 | 47 | |
| 2 | Atlas 19.4.4 | 6.4 | 6.8 | 6.2 | 1.75 | 79/79 | 35 | 6 |
| 2 | new Atlas, draft | 7.6 | 8.0 | 7.2 | 0.5 | 79/79 | 57 | 2 |
| 3 | plain, reviewed again | 7.1 | 7.1 | 7.5 | 1.88 | | | |
| 3 | rules, reviewed again | 8.7 | 8.8 | 8.5 | 0.13 | | | |
| 3 | Atlas 19.4.4, reviewed again | 6.7 | 7.1 | 6.5 | 1.75 | | | |
| 3 | new Atlas, as released | 7.8 | 8.1 | 7.9 | 0.75 | 79/79 | 28 | 0 |

After round 1 the limit of three verifiers was added. In round 2 two runs ended on a question nobody needed ("Commit this?"),
and one verifier waited for a go-ahead because it was started at high effort; both were reworded, and round 3 ran that
wording. So only round 1 was a clean test on unseen jobs. New Atlas against the older one: better in 23 of 24 reviews.
Against `plain`: better in 17, level in 5, worse in 2. The page of rules came first in 21 of 24.

Before round 1 a first draft ran on D3 to D6, to find what still got in its way: 79 of 80 checks, and 4 refused endings.
It was not reviewed; it is batch c1 in the results.

## After the runs

An independent review of the change found faults that were fixed afterwards, each with a test: a test's own printed lines
could be read as Node's result, an accepted reason covered a later and different failure, a renamed check could borrow the
old failure, and a verifier could end on a failing run without rejecting. In the texts, the paragraph on small open details
in the rules page and a few words on when to ask in the style were reworded. The scores above are from before these edits.

## Limits

- Small samples: one run per job and arm in each round. Half a point is within the noise between rounds.
- The reviewers are the same model family as the workers. The owner's own eye was not part of this.
- Rounds 1 and 2 ran 26 agents on four processors and round 3 eight, so minutes compare within a round only. The released
  wording ran only in round 3 (28 minutes), where no run without Atlas was timed.
- In the D1 to D6 comparison the stand-in handled two hook answers wrongly, which cost Atlas extra refusals at the end. It was
  fixed before H1 to H4. The lost D4 run was not caused by it.
- Two workers in round 1 stopped processes by name on the shared machine. No run shows damage, but it cannot be ruled out.
- The helpers and verifiers ran on the same model as the lead. Atlas starts its verifier on a smaller model by default, so
  its attack may find less on the owner's machine.
- Not measured: tokens per run, omp, Codex, long sessions, large codebases.

## What Pi and Claude Code cannot match

- **Talking while it works.** Duet answers in one conversation and works in others that run on. A terminal session is both.
  Atlas's teams run beside it, but the lead waits for them.
- **Working while the computer is off,** the phone app, notices, and mail or calendar as sources. A plugin cannot add them.
- **Model and effort.** Atlas cannot change what the session runs on. If yours is a smaller model or a lower effort than
  Duet's, that part of the gap stays. The build loop audit found the same model in Duet's settings as on omp.
- **Its built-in instructions.** Pi and Claude Code bring their own, and Atlas adds to them.

## Run it with the real programs

Signed in on your own machine, from this repo; it uses your plan, prints the number of sessions first and ends with a
table. Stop it with Ctrl-C at any time; finished runs are kept. It needs Python 3.11 or newer with pytest, and Node 20:

```bash
python3 tools/atlas-lab/scripts/habits_bench.py --arms plain,rules,atlas-v19.5.0,HEAD
python3 tools/atlas-lab/scripts/habits_bench.py --host pi --arms plain,rules,atlas-v19.5.0,HEAD
```

Add `--model` and `--effort` to see what those change. On Pi, no arm reads the project's own AGENTS.md or CLAUDE.md files
by itself, so that yours do not get in. Checked here with stand-ins: a scripted program for both hosts, and the
real Pi with a scripted model, where each arm got its own instructions.

All runs, checks and reviews: [results.json](results.json).
