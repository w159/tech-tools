#!/usr/bin/env bash
# Capture btop and htop at 150 and 110 columns as the critics' yardstick frames.
# usage: calibrate.sh OUT_DIR
set -euo pipefail
out=${1:?out dir}; here=$(cd "$(dirname "$0")" && pwd); mkdir -p "$out"
for app in btop htop; do
  for cols in 150 110; do
    s="cal-$app-$cols"
    tmux kill-session -t "$s" 2>/dev/null || true
    tmux new-session -d -s "$s" -x "$cols" -y 45 "env LANG=C.UTF-8 LC_ALL=C.UTF-8 TERM=xterm-256color COLORTERM=truecolor $app"
    sleep 6
    for i in 0 1 2; do
      tmux capture-pane -t "$s" -e -p > "$out/$app-$cols-$i.ansi"
      tmux capture-pane -t "$s" -p > "$out/$app-$cols-$i.txt"
      sleep 1
    done
    tmux kill-session -t "$s"
    python3 "$here/ansi2png.py" "$out/$app-$cols-0.ansi" "$out/$app-$cols-0.png" --cols "$cols"
  done
done
echo "calibration frames in $out"
