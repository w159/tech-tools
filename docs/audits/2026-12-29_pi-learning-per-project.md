# Learning that changes what Atlas does in each project (Atlas 19.4.4)

2026-12-29. Base: Atlas 19.3.0 (`624ee48`). Pi 1.12.0. Design: [learning-loop.md](../architecture/learning-loop.md).

The request: learning must change how Atlas behaves depending on the project, must know when a fix belongs to every
project, and must change the quick buttons.

## Result

Five projects with nothing in common on one throwaway machine, real Pi, the same scripted model before and after. The model
is deaf: it types the same first command in every session whatever it was told. So what changes is what Atlas does.

| Project | What is special about it | 19.3.0 | 19.4.4 |
|---|---|---|---|
| ledger | Python; the machine has no `pytest` command, `python3 -m pytest` works | First command failed in 10 of 10 sessions | 1 of 10: the first session. After that Atlas starts it the way that works |
| newcomer | Python, opened for the first time after the others | 10 of 10 | 0 of 10. It never met the failure, because it is about the machine |
| shopfront | `bun test` takes a second, `npm run gate` 80 seconds | Told nothing | Starts with "`bun test`: after each edit; `npm run gate` (81 s): once before the commit, in the background" |
| widgetkit | A version that stands in three files | Told nothing | 3 of 3 commits that left two of them out were told which ones |
| halcyon | Only pages, no checks, calls a script of its own that does not exist | Failed 5 of 5 | Failed 5 of 5, on purpose: no other command is known to do the same, so nothing is started in its place. It is told of no check. No other project heard its name |

The quick buttons, in the same state of the project (changes to commit), after the owner clicked or typed in five sessions:

| Project | First session | After five sessions |
|---|---|---|
| ledger, where the owner typed "Explain the last change in two sentences" each time | Finish the rest | Explain the last change, Finish the rest |
| widgetkit, where the owner clicked "Commit and push" each time | Prove it, Update 2 more files, Finish the rest, Commit and push | Prove it, Commit and push, Update 2 more files, Finish the rest |

| | First session | After five sessions |
|---|---|---|
| ledger | ![](img/2026-12-29-learning/buttons-ledger-first.png) | ![](img/2026-12-29-learning/buttons-ledger-later.png) |
| widgetkit | ![](img/2026-12-29-learning/buttons-widgetkit-first.png) | ![](img/2026-12-29-learning/buttons-widgetkit-later.png) |

What was real and what was not: Pi, every hook, file, command, test run, commit and mouse click were real. The model was
scripted. No real model was used for this part, so nothing here says how much better a real model works with it.

`/atlas-learn` opens with what is different in this project, and a switch for each:

![](img/2026-12-29-learning/this-project.png)

## How a project's lesson is told from everybody's

| What came up | Where it goes |
|---|---|
| A program this machine lacks that its Python has as a module, or an option its `sed` or `grep` does not know | All projects, at once |
| The same failure with the same fix in two projects | All projects |
| Everything else | Its own project. Others can see a hash of it, not its words |

## Attempts to break it

A separate agent was told to break the promises of the design and found twelve faults, each with a program that showed it.
All are fixed and have a test.

| Found | Now |
|---|---|
| A program that prints "python: command not found" and exits 0 made a rule for all projects | Only the shell's own exit code or its own words in a longer line count, and the program has to be missing |
| A failed check counted as green behind `| tail`, in the background, or with `--exit-zero`, `--no-run`, `--lf` | Each of these is no check, or another one |
| The agent could give the owner's orders through a copy, a loop, a wildcard or a script | Orders come from a click that Pi signs, or from a terminal with no agent above it |
| The option of one project's own tool was told to all projects as "`node` has no such option" | Programs that run others are left out of that |
| `make ci-deploy` and `npm run lint:fix` were learned as checks | A name that says it changes something is no check |
| A learned button could say `git push -f`, "discard all my changes" or "comment out the failing test" | Its words have to begin with a verb of a short list; options and such words are refused |
| A correction broke `case ... in`, arrays and quoted text | Commands with such syntax are left alone |
| A relative path was used from another folder, and an activated environment was overridden | The path is made absolute; commands that activate an environment or set `PATH` are left alone |
| "Don't commit yet" counted as a use of the Commit button | A refusal or a question is no use |
| Short project names and "acme's" got into buttons for all projects | Names of all projects Atlas has seen are known by hash and kept out |
| A file name written to speak to the model was repeated as advice | Long names, and names that say what no rule may say, are not repeated |
| A damaged file brought a dropped button back | The file is not used until the owner trusts it or starts over |

What still holds only as far as the machine is trusted: a program running as the same user can read the signing key.

## Cost

| | 19.3.0 | 19.4.4 |
|---|---|---|
| Prompt of a project with nothing learned | the same text | the same text |
| Prompt of a project with checks | | one line, 620 characters at most |
| Hooks before a shell command, median | 63 ms | 78 ms where the command is a test, lint or language program or a commit; others do not load it |
| Session start, median | 116 ms | 131 ms |

One run each, on a machine that ran other work too.

## Found on the way

- A finished tmux team was never closed when tmux did not record its panes' time of death. On a busy machine that happened in
  8 of 48 runs or more; now in none of 48.

## Limits

- `correct` works on Pi only. In Claude Code and omp a changed command would also answer the permission prompt, so there it
  stays a rule.
- File pairs need 6 commits or more that hold, and a repository with fewer says nothing.
- Not tested: a Mac, a real model, weeks of use.

## Run it again

```bash
python3 tools/atlas-lab/scripts/atlas_projects_rig.py --pi "$(command -v pi)" --shots /tmp/shots   # --repo <checkout> for an older version
```
