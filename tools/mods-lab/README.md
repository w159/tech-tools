# mods-lab

Tools for capturing the Atlas mods from a real Claude Code session and scoring them beside btop and htop.
They work in a container that is not signed in to Claude: `fake_api.py` stands in for the Messages API.

| File | What it does |
|---|---|
| `fake_api.py` | Local stand-in for the Anthropic Messages API: canned answers, one `ls` tool call per prompt |
| `capture.py` | Runs Claude Code with the plugin in tmux at a given width; saves idle, working, done and post-click frames |
| `ansi2png.py` | Renders a `tmux capture-pane -e` dump to PNG with Pillow |
| `calibrate.sh` | Captures btop and htop at 150 and 110 columns as the critics' yardstick |
| `critic-prompt.md` | The prompt each critic model gets; placeholders in braces are filled per run |

## Run

```bash
python3 tools/mods-lab/capture.py --plugin-dir "$PWD/plugins/atlas" --out /tmp/mods/x-150 --cols 150 \
  --prompt "list the files in the current directory" --click health --click gates
python3 tools/mods-lab/ansi2png.py /tmp/mods/x-150/idle-0.ansi /tmp/mods/x-150-idle.png --cols 150
bash tools/mods-lab/calibrate.sh /tmp/mods/cal
```

With-history view: run `capture.py` twice with the same `--project` folder; the second run sees the first run's history.

Scoring: give `critic-prompt.md`, with its placeholders filled, to four critic models (opus, sonnet, fable, haiku)
and read the `PAIR:` line each one writes. A change counts as a gain only when the mean moves by more than the
critics' spread.
