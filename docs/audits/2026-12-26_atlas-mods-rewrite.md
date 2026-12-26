# The terminal panels rewritten, and loops (Atlas 18.13.0)

2026-12-26. Base: Atlas 18.12.0 (`dad0a61`). Branch: `feature/mods-rewrite-vi408n`.

The request: rewrite the mods so that they work in Claude Code, omp and Pi, look good on Pi first, and include loops.

## How it was tested

`tools/mods-lab/` runs the real Pi 1.12.0, omp 19.8.14 and Claude Code 2.1.358 in tmux with a throwaway home and project.
The model is a script on 127.0.0.1; everything else (hooks, gates, tools, files, tests) is real. The same script plays the
old and the new version, so a pair of pictures shows the same moment. The mouse clicks are real terminal mouse events.

What this does not show: how a real model behaves, a signed-in session, macOS, and the Code tab of the desktop app.

## Before and after on Pi

| | Before | After |
|---|---|---|
| At rest | ![](img/2026-12-26-mods/pi-before-rest.png) | ![](img/2026-12-26-mods/pi-after-rest.png) |
| Working | ![](img/2026-12-26-mods/pi-before-work.png) | ![](img/2026-12-26-mods/pi-after-work.png) |
| Done | ![](img/2026-12-26-mods/pi-before-done.png) | ![](img/2026-12-26-mods/pi-after-done.png) |
| Sent back | ![](img/2026-12-26-mods/pi-before-blocked.png) | ![](img/2026-12-26-mods/pi-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/pi-before-ask.png) | ![](img/2026-12-26-mods/pi-after-ask.png) |
| An agent runs | ![](img/2026-12-26-mods/pi-before-agent.png) | ![](img/2026-12-26-mods/pi-after-agent.png) |

## Before and after on omp

| | Before | After |
|---|---|---|
| Working | ![](img/2026-12-26-mods/omp-before-work.png) | ![](img/2026-12-26-mods/omp-after-work.png) |
| Sent back | ![](img/2026-12-26-mods/omp-before-blocked.png) | ![](img/2026-12-26-mods/omp-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/omp-before-ask.png) | ![](img/2026-12-26-mods/omp-after-ask.png) |

## Before and after in Claude Code

| | Before | After |
|---|---|---|
| Working | ![](img/2026-12-26-mods/claude-before-work.png) | ![](img/2026-12-26-mods/claude-after-work.png) |
| Sent back | ![](img/2026-12-26-mods/claude-before-blocked.png) | ![](img/2026-12-26-mods/claude-after-blocked.png) |
| A question | ![](img/2026-12-26-mods/claude-before-ask.png) | ![](img/2026-12-26-mods/claude-after-ask.png) |

## What the old panels got wrong

| Where | Moment | It said | True was |
|---|---|---|---|
| Pi | working, 14 tools in | `atlas idle`, `0 live` | the lead was fixing the code |
| Pi | at rest | an empty screen above the prompt | five runs on record, all gates met |
| Pi | a question to the person | a todo row `running` | nothing ran; the person had to answer |
| Claude Code | sent back by the Stop gate twice | `done`, `4 gates ok` | two conditions were open |
| Claude Code | a question to the person | `done` | the person had to answer |
| Claude Code | done | `done, 0 of 6 steps` | four of four steps were done |
| omp | done and accepted | `blocked, stop refused` | the run was accepted |
| omp | working, 14 tools in | `atlas idle`, `0 live`; the box broke its right edge at 120 columns | the lead was fixing the code |
| omp | after a run that was let go | the next run was never held | the gate's count was not reset |

