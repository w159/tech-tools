# How Optimize on Pi writes a prompt

`Optimize` turns a rough draft in Pi's prompt box into a finished prompt for the coding agent. Read this before you change
`pi/optimize-rules.ts`.

## How it works

1. `pi/optimize-files.ts` lists the git project's files and picks up to 25 whose names share words with the draft. This
   happens on the user's machine. No file is opened, and files git ignores are not listed.
2. `pi/optimize.ts` asks the model in use once, at `low` effort, without tools. It sends the rules, the draft, those file
   names, the last four messages and the names of the changed files.
3. The answer takes the draft's place. If it names a path that the project does not have, Pi says so. Only paths with a
   folder and an extension the project uses are checked, not bare file names, folders or functions.

The match is by name alone, so a draft in another language than the file names often finds none. "The login thing" finds `login.ts` but not `SignIn.tsx`; then the prompt keeps the user's
words and has the agent find the place. Outside a git project, or when listing its files takes git over 2 seconds or 8 MB,
there are no names and no path check.

## Where the rules come from

The owner's prompt optimizer (2026-12-30), a set of rules for any chat or agent, fitted to this place:

| In the optimizer | Here | Why |
|---|---|---|
| Any model, chat or agent | One target: the coding agent in this project | That is who reads the prompt box |
| One code block, nothing else | The prompt alone, without a fence | It lands in the prompt box. A fence is taken off if the model adds one |
| No placeholders | The same | |
| "I will paste it in my next message" | The agent looks in the project, or asks for what is essential | It has the files |
| Long examples for email, job offers, a haiku | Four short ones about code | Every click pays for the rules |
| Notes per target model | Only what helps an agent: one named check, a finish for visual work, no transcript of the reasoning | |
| Permissions and a plan before starting, in each coding prompt | Only where the task calls for it | The agent has standing instructions |

These rules agree with Anthropic's guides, read on 2026-12-30:
[best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices),
[Opus 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6),
[Sonnet 5.6](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-sonnet-5-6).
The guides say to start at `medium` effort and to try `low`; `low` gave good prompts here.

## Measured

2026-12-30, Opus 5.6, seven drafts in two real projects:

| | Time | Cost |
|---|---|---|
| `bump lodash to 4.17.21 pls` | 1.2 s | $0.011 |
| A question, a review | 2.0 to 2.6 s | $0.014 to $0.015 |
| Vague requests about code (4) | 3.8 to 4.7 s | $0.018 to $0.022 |

A version that let the model search and read the project first took 10 to 22 seconds and $0.09 to $0.19 for a vague
request. It could name functions too, but the owner judged that too much for a click, so it was never released.

To change the rules: run a handful of real drafts before and after, and read the results. The tests in
`pi/optimize.test.ts` cover the file names and the safety of the user's words, not how good a prompt is.
