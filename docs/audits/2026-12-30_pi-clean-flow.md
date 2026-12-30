# Atlas on Pi: a clean conversation, and Optimize always at hand

2026-12-30. Before: Atlas 19.6.0 (`c0543678`). After: 19.8.0, built on `feature/pi-tool-pills` (`ebaa512`, 19.7.0).
Pi 1.12.0, Ghostty 1.3 on Linux, tmux. What a person sees: [pi/README.md](../../pi/README.md#the-screen).

The request: an Optimize button, a flow like Claude Duet (a short start, quiet work, one clear answer), and a terminal
whose tool calls are short and colored, because the noise in one style was impossible to follow.

**Every model reply in these pictures comes from a script.** Pi, Ghostty, tmux, the tools, the hooks, the gates and the
files are real. No commercial model and no Mac took part.

## Result

The same request with 30 tool calls, 110 columns by 36 rows:

![While it works: 19.6.0 shows diffs, thinking and commands in full, 19.8.0 two colored lines](img/2026-12-30-pi-clean/before-after-busy.png)

![When it is done: in 19.6.0 the answer is at the end of the log, in 19.8.0 one line stands above it](img/2026-12-30-pi-clean/before-after-busy-done.png)

Optimize, from a rough request to the new prompt after one click, with nothing sent:

![Before the click and after it, with Undo optimize in the place of the button](img/2026-12-30-pi-clean/optimize.png)

Time to draw a frame in that session, median of two runs each: 19.6.0 3.1 and 5.3 ms, 19.8.0 3.8 and 6.4 ms.

## What was wrong in the version this started from

Looked at in real Pi at 100 and 150 columns before anything was changed (`ae31f62`):

1. A failure in an earlier part stayed red with six lines of output after it was fixed, and after `Done`.
2. Long commands pushed `Edited` and `Read` off the line, so what changed could not be seen at 100 columns.
3. The running command was shown twice, and one of the two named the wrong part (`Running sleep 14`).
4. A program that is not installed counted as a failed check.
5. Remarks between steps, the plan and all of the model's thinking stayed in the conversation.
6. `Optimize` appeared only from 50 characters on, without a fill, at the edge of the bar.
7. Options under `DECISION NEEDED` without a question mark got no buttons.
8. The reason of a failure included rulers and markers.

## Does `pi update` bring it?

Tried in a clean home with the real `pi install git:github.com/w159/tech-tools` (19.6.0). The update came from a local copy
of the repository in place of GitHub, whose `main` pointed at this work, as this work was not on `main` yet. The packages
that `package.json` names were not installed, only the files.

| Case | What `pi update git:github.com/w159/tech-tools` did |
|---|---|
| Installed as the README says | Printed `c054367 -> 9a18c33`. A new Pi shows the new screen |
| A Pi that was open meanwhile | Kept the old screen, `/reload` brought the new one, also for what was said before. No restart needed |
| Installed as `...tech-tools@<tag>` | "Already up to date" at the old version: it stays at the tag |
| The clone in Pi's folder is on another branch | "Already up to date" at that branch's version |
| A second copy from a folder in Pi's settings | Pi does not start and names both copies |

So "already up to date" can hide an old copy in two cases. Since 19.8.0 Home shows the version, and an update that came
while Pi was open is a button, `Load Atlas <version>`; clicked in real Ghostty, it loaded the new files. The commands to
check are in [pi/README.md](../../pi/README.md#which-version-runs).

Loading Atlas again in one Pi (`/reload`, `/new`) had left three patches of Pi's screen asking the code that was gone;
they now ask the newest one.

## What a fresh reviewer found

An agent that had not seen the work got the code, the rig and the request, and was told to break it. All 15 findings were
reproduced by it, and most were about results told better than they were. Each is fixed and has a test, except where noted.

| Finding | Now |
|---|---|
| A module the project itself cannot import showed as "isn't installed", with the failed tests gone | Red, with the count |
| A loop over test files cut by `tail` showed the last file's pass | `Tests: result unclear` |
| A pass from before the last edit stayed green | Grey, `5 tests passed before the last edit` |
| Failing `tsc`, `eslint`, `mocha`, `go test` behind a pipe looked like any command | Red where the output says so, else amber |
| A reply that reported a failure was hidden by a later reply | Only a reply that a gate sent back goes, and only when the last one repeats it |
| The same reply was printed up to four times in a request without tool calls | Once |
| Warnings and questions between two calls folded away | They stay |
| A refused call to a service vanished when another call to it worked | Counted. For file edits the later edit still settles it, as a retry has other words |
| "Tests passed" when none ran | `No tests ran` |
| At 60 columns one of two answers had no button | All have one, shortened if needed |
| Lists that are no choice got answer buttons | No longer |
| The first words were lost after a second Optimize or more typing | `My first words`, and `Undo optimize` survives a second round |
| Commands that write counted as looking | They count as run |
| Narrow windows dropped the pass and kept a side note | The other way round |
| Smaller texts (README, two notices on one line, `Finish the rest` after `/reload`) | Fixed. Stopping with Esc is still told twice: once by Pi, once by Atlas |

## Not tested

- A commercial model: how it phrases its remarks decides how much folds, and how well it rewrites a prompt.
- macOS, and Ghostty there.
- Pictures pasted into the prompt before Optimize, and a real compaction in the middle of a request.
- The question whether a remark is a warning goes by English words; one in another language folds with its calls, a
  question in any language stays.

## Do it again

```bash
python3 tools/mods-lab/ghostty.py --root <folder with Ghostty> --out /tmp/after --scene busy --size 110x36
python3 tools/mods-lab/ghostty.py --root <folder> --repo <checkout of atlas-v19.6.0> --out /tmp/before --scene busy --size 110x36
python3 tools/mods-lab/ghostty.py --root <folder> --out /tmp/opt --scene rest --then "type:make refunds round too pls" --then click:Optimize --then wait:4 --then "click:Undo optimize"
```

`--optimize-fails` lets the model answer Optimize with an error.
