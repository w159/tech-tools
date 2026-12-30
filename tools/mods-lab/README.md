# mods-lab

Pictures of the Atlas panels taken in the real programs, and a blind comparison of two sets of them.

| File | What it does |
|---|---|
| `capture.py` | Runs Pi, omp or Claude Code in tmux with a throwaway home and project, plays the model's part from a script and saves each scene as `.ansi`, `.txt` and `.png` |
| `ghostty.py` | The same scenes in a real Ghostty on a virtual screen, with a real pointer: clicks, hover, dragging, typing, a new window size, tmux; prints how long each frame took to draw |
| `screen-text.ts` | Loaded into Pi by `ghostty.py`: writes the rows on screen, so that a click can be given as a word, and the frame times |
| `loops.py` | Drives `/atlas-loop` in the real programs through 12 cases (met, capped, stuck, held at a gate, stopped, Esc, crash and resume, timed, question, no check given, refused check, failed turn) and judges each by the state file and by what the model was asked |
| `loop_compare.py` | Gives one scripted worker the same task with and without a loop and prints whether the check passes, the model requests, the data sent and the time |
| `ansi2png.py` | Renders a `tmux capture-pane -e` dump to PNG with Pillow |
| `preview.ts` | Prints the card and the board for the sample states without any program: `bun tools/mods-lab/preview.ts` |
| `critic-prompt.md` | What a critic model gets: two unnamed sets of pictures of the same scenes |

```bash
python3 tools/mods-lab/capture.py --harness pi --out /tmp/pi --size 120x40 --scene rest --scene work
python3 tools/mods-lab/capture.py --harness claude --out /tmp/cc --scene work --click Details --click Checks
python3 tools/mods-lab/capture.py --harness omp --repo /tmp/older-checkout --out /tmp/omp-before
python3 tools/mods-lab/ghostty.py --out /tmp/ghostty --scene work --then click:Changes --then click:Close
python3 tools/mods-lab/loops.py --harness pi --out /tmp/loops --case met --case crash
```

`ghostty.py` needs Ghostty, Xvfb, openbox, xdotool and ImageMagick. Where the machine's own release has no Ghostty, put them
in a folder with one that does (Ubuntu 26.04 has it as a package) and name that folder with `--root`; this needs root.

The scene `busy` is a request with 30 calls of every kind, a failure that is fixed, a program that is missing and thinking
between the steps: the one to judge noise by. `--optimize-fails` lets the model answer `Optimize` with an error.

`--help` lists the scenes and switches (light theme, environment, resize, another plugin beside Atlas, no mouse). The
programs, the hooks, the tools and the files are real; only the model is a script on 127.0.0.1, so no key is needed and
every run shows the same work.
