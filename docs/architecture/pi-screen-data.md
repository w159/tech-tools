# What the Pi screens draw from

The part of the Pi adapter that knows things and the part that draws are separate files, so that a screen can be redrawn
without touching what is learned. A screen reads the data below and passes clicks back. It never works out an order, a
state or a sentence of its own.

## Quick buttons

`pi/move-data.ts`. `startMoves(view, pi)` returns:

| Call | Gives |
|---|---|
| `bar()` | The buttons for the row, at most five, first to last. Empty while the agent works. At rest there is at least one in any repository with a commit. |
| `list()` | Every button, first to last, the ones with nothing to send at the end. |
| `use(move, edit?)` | Sends the text, or puts it in the editor. The use is counted here. |
| `onChange(listener)` | Calls back when `bar()` or `list()` may have changed. Returns the function that stops it. |

Call `startMoves` once. It listens to the session's events itself.

A button (`Move`):

| Field | Meaning |
|---|---|
| `id` | The same in every session and under any label: `commit`, `own:Ship it`, `learned:3fa9c1`. Key drawing on this, not on the label. |
| `label` | At most 24 characters for learned and own buttons. It can change with the moment: `Push 2 commits`, `Full check (7m)`. |
| `about` | Why it is there now, in a few words. |
| `text` | What it sends. Always show it before or on request; it can be several lines. |
| `state` | `urgent`: something is wrong. `ready`: something to do. `standing`: possible, but nothing asks for it; it fills the room the others leave. `resting`: works, but left out of the row. `off`: nothing to send, the reason is in `off`. |
| `priority` | Higher comes first. The lists are already sorted. |
| `source` | `atlas`, `yours` (atlas-moves.json), `learned` (from this project) or `everywhere` (from several). |
| `learned` | One sentence on what Atlas learned about this button here. Missing when there is nothing to say. |
| `ink` | A name from the palette in `kit.ts`, or a hex color from the owner's own file. |

`momentOf` names what the session is waiting for: `push-failed`, `conflict`, `check-failed`, `unproven`, `to-commit`,
`to-push`, `open-work` or `quiet`. Use is learned for each moment on its own.

Two things a screen must keep: a button never sends itself, and `urgent` and `prove` are never hidden while others show.

## What was learned

`scripts/atlas_learn.py --root <project> status --json`, read by `pi/learn.ts` into `Picture`. It holds `rules`,
`failures`, `methods` and `solved` as before, and also:

| Field | Meaning |
|---|---|
| `rules[].scope` | `project`, or `everywhere` for a rule that holds in every project |
| `rules[].projects`, `rules[].spread` | In how many projects its failure was seen, and why the rule is there for all of them |
| `rules[].here` | `false` when a rule for all projects is off in this one, where it did not help |
| `rules[].method` | `do` is new: Atlas corrects the command itself instead of telling the agent |
| `habits[]` | What Atlas does differently in this project: `{id, title, why, on}`. `off <id>` and `on <id>` switch one. |
| `buttons[]` | Quick buttons made of requests the owner keeps typing: `{id, label, text, moments, times, everywhere, on}`. `drop <id>` and `undo <id>`. |

Buttons on a rule stay the verbs `keep`, `drop`, `pause`, `resume` and `undo`, for both scopes.
