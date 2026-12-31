# The Atlas interface on Pi

How the screens of Atlas on Pi are put together, and the rules a new one follows. What a person sees and clicks is in
[pi/README.md](../../pi/README.md#the-screen); why the earlier widgets went is in the
[audit](../audits/2026-12-29_pi-tui-redesign.md).

## Rules

1. **One home per fact.** The side panel has the state, the plan, the background jobs, the agents and the changes. The working row
   has what happens this second. The conversation has what was done and the answer. The bar at the bottom has ways to go somewhere. The statusline under the bar (`line.ts`) has the usage, with or without the panel; only where it is not drawn (`statuslineNow`) the panel has it. No figure is in two of them; the project and the branch are, so that the statusline reads on its own.
2. **Nothing without content.** No heading over an empty list, no `--%`, no `0 agents`. A new session says where the
   project stands and what to do first.
3. **What can be clicked looks it**: a filled button, or a row that ends in `›`, and both light up under the pointer.
   What is folded ends in `▸` and a click opens it to the last word: wrapped, never cut (`wrap`, `foldable` in `tools.ts`).
   Keys work, but no key is printed in place of a button.
4. **A role, never a color.** Screens name `text`, `sub`, `faint`, `accent`, `ok`, `warn`, `bad`; `look.ts` works them out
   from the theme in use so that text keeps a contrast of 4.4 on every surface, light or dark.
5. **State has one color.** The badges of the conversation add cool hues for the kind of thing a line is about, mixed from `info`, `accent`, `ok` and `sub` in one table (`badge.ts`); green, amber and red stay for how it went. A phase is a full fill, a step a tint, and no two phases and no two kinds of step share a hue. All badges are equally wide. `accent` for what runs, `warn` for what waits on the person, `bad` for what broke, `ok` for
   what is proven. A finished turn without a passing check is `warn`, not `ok`.
6. **Motion means work.** One spinner and one passing light while Atlas works; nothing moves at rest, under `NO_COLOR` or
   with `ATLAS_REDUCED_MOTION`. An animation the owner picks for a statusline item is the one exception; those two switches stop it too.

## Layers

| Layer | Files | Job |
|---|---|---|
| Data | `plugins/atlas/omp/live.ts`, `repo.ts`, `proof.ts`, `todos.ts`, `footer.ts`, `spend.ts`, `line-facts.ts`, `move-data.ts`, `optimize.ts` with `optimize-files.ts` and `optimize-rules.ts` ([how it writes](pi-optimize-prompting.md)) | Read files, git and Pi's session. No drawing |
| Look | `look.ts` | Theme to roles, and what the terminal can draw |
| Building blocks | `kit.ts` (rows, buttons, click targets), `frame.ts` (the one dialog), `pointer.ts` (hover) | Every screen is made of these |
| Pi's own screen | `screen.ts`, `side.ts` (`dockSide`), `backdrop.ts`, `tools.ts` | The few places where Pi is asked for more than its extension API gives |
| Screens | `side.ts`, `board.ts`, `settings.ts` with `settings-pages.ts`, `ask.ts`, `working.ts`, `moves.ts`, `prompt.ts`, `home.ts`, `deck.ts`, `agents-screen.ts`, `proof.ts`, `learn.ts` | What to say |

A segment of a row may carry `act`; `kit.ts` turns its cells into the click target and `pointer.ts` lights them. A segment
with `drop` leaves first when the row gets too narrow, highest number first.

## Statusline and settings

| File | Job |
|---|---|
| `line-config.ts` | The saved layout: rows, items, own buttons, presets. A file it cannot read is kept, and the start layout is drawn |
| `line-facts.ts` | What the items show, gathered once for each draw |
| `line.ts` | The items, and `layout`: facts and width in, rows out, never wider than asked |
| `spend.ts` | Whether each request was billed by use, belongs to a plan, or is unknown. Written into the session for each request, so a later change of login does not rewrite the past |
| `bratty.ts` | Reads and edits Bratty's config line by line, keeps the first version, reloads |
| `themes.ts` | Ghostty themes as Pi themes; writes both sides of a light and dark pair |

Pi's `ctx.ui.setTheme(name)` would save one name over a light and dark pair. So the pair is written to Pi's settings under
its lock, and the theme is applied in the open Pi as an instance.

## Where Pi is asked for more

Checked on Pi 1.12.0. Each one is guarded: where the part is missing, the screen falls back to what the last column says.

| Need | How | Without it |
|---|---|---|
| A panel beside the conversation | `tui.layoutRoot` is wrapped in a row layout; the panel is painted first and the conversation over its left part, so pictures keep their rows | One row above the prompt |
| Hover | `tui.handleMouseEvent` is watched to see that the pointer left | No light |
| The dimmed screen behind a dialog | `tui.compositeOverlays` | The screen stays bright |
| Atlas's tones in Pi's default theme | The color maps of the theme named `system` are edited in place; any other theme is left alone | Pi's own tones |
| Remarks as headings, thinking out of the way, a refusal that is over | `AssistantMessageComponent` and `CustomMessageComponent` draw nothing for a message that `steps.ts` shows in its line; the messages are untouched. The patch asks the newest load, as Pi loads extensions again for `/reload` and `/new` while its own classes stay | Pi's own messages |
| A provider's error without its JSON | `AssistantMessageComponent.updateContent` gets a copy of the message; the stored one is untouched | The JSON |
| A click outside closes | `tui.dispatchMouseToOverlay` | `Close` and Esc |

## What the terminal adds

`look.ts` decides from the environment, never by asking the terminal, so a wrong guess costs a plainer look and no stray
characters. Icons and round button ends are Nerd Font glyphs, which Ghostty, kitty and WezTerm ship with. The hand over a
button (OSC 22) is sent only in Ghostty and kitty, and never through tmux. The same goes for the terminal's own progress
bar (OSC 9;4), which is off unless `ATLAS_PI_PROGRESS=on`: the plan already has a bar, and blind readers took a second
one at the window's edge for a drawing fault.

## Checking a change

```bash
bun test --parallel ./pi/            # every screen at many widths, clicks included
scripts/pi_tui_smoke.sh              # the real Pi in tmux at 80, 120 and 200 columns
python3 tools/mods-lab/ghostty.py --help   # pictures, clicks and frame times in a real Ghostty
```
