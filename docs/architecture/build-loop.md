# Build loop: a new product from one prompt

How Atlas makes an app, page, game, tool or report, and why it works that way. The instructions the agent follows are in
`plugins/atlas/skills/atlas-orchestrate/references/build-loop.md`. The comparison with Claude Duet is in
[the audit of 2026-12-29](../audits/2026-12-29_atlas-build-loop/README.md).

## What Claude Duet does

Anthropic does not publish Duet's prompt or its internals. This is what its own pages say and what was seen on
2026-12-29 while it built three products in a signed-in account.

| Part | Behavior | Source |
|---|---|---|
| Lead and workers | One lead thread answers in a sentence and gives each job its own worker thread. Three prompts ran side by side. | seen |
| Plan | 4 to 6 steps, named by result. Design comes first. Testing, looking and delivering are steps of their own: `Play it through and tune the difficulty`, `Check the totals against a separate calculation`, `Fix what the tests and screenshots show`, `Package the zip and check it from a clean folder`. | seen |
| Depth | It decides what daily use needs before it writes: leftover tasks next morning, a timer on clock time, damaged data, two tabs. | seen in the step notes and the results |
| Progress | A finished step leaves a short result or decision. The chat itself only says `Working on it, 2 min`. No picture of the work until the end. | seen |
| Hand-over | What it is, the choices made, what was tested with numbers, what was not, and how to check that. The task waits as `Ready for review`. | seen |
| Model | Opus 5.6 at the default effort, the same model omp uses. | its settings page |
| Outside actions | Asks first for messages, payments and deletions. | [help center](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) |

So the better results do not come from a better model or from more testing: in these runs Duet had no browser that could
open its own files. They come from deciding more before building, and from going back over the result.

Anthropic's article on [long-running app harnesses](https://www.anthropic.com/engineering/harness-design-long-running-apps)
points the same way: without a planning step the agent builds too little, an agent praises its own work, and a separate
judge that uses the running app finds what is missing.

## What held Atlas back

1. The phase gate asked a product that did not exist for a failing test. It refused the first complete version of the
   planner and the game, and the agent then spent turns on a stand-in test.
2. The plan never reached the card or the board in a project without a `docs/` folder, which every new project is.
3. Nothing told the agent to decide what the product should be, to use it, or to look at it.

## What Atlas does now

- **Gate:** a project without source code takes the `build` path, see [phase-gates.md](phase-gates.md). The session start
  text and the prompt hint name the build loop there instead of the failing test.
- **Loop:** decide, plan as results, build whole, use, look, fix, one independent check, deliver from a clean folder.
- **Progress:** the plan shows on the card from the first step, one line of result goes to the chat per step, and the
  screenshots go to `.atlas/.run/looks/`, which the card counts and names.

## What was left out

Duet's morning brief, its watch over mail and calendar, its connectors, phone app and voice are not part of how it
builds, and omp has no counterpart for them.
