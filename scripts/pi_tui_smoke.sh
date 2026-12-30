#!/usr/bin/env bash
# Smoke test of the Pi adapter in a real terminal: the installed `pi`, this checkout's extension only, in a detached
# tmux session on a private socket, with a throwaway HOME, agent dir, session dir and project. No window opens and no
# real model is called: the model entry points at a local server that replays fixed replies (pi/fixtures/smoke-model.py).
#
#   scripts/pi_tui_smoke.sh            all three window widths side by side: exit 0 when every check holds, 1 when one
#                                      fails, 2 when it cannot run
#   scripts/pi_tui_smoke.sh 80         one width (80, 200, or 120, which also plays the scripted turns)
set -u

REPO=$(cd "$(dirname "$0")/.." && pwd -P)
PI_BIN=${PI_BIN:-$(command -v pi)} && [ -n "$PI_BIN" ] || { echo "NOT RUN: pi is not on PATH" >&2; exit 2; }
command -v tmux >/dev/null && command -v python3 >/dev/null || { echo "NOT RUN: tmux and python3 are needed" >&2; exit 2; }

if [ $# = 0 ]; then
	worst=0
	logs=$(mktemp -d "${TMPDIR:-/tmp}/pi-smoke-all.XXXXXX") || exit 2
	jobs=()
	for cols in 80 200 120; do
		"$0" "$cols" >"$logs/$cols" 2>&1 &
		jobs+=($!)
	done
	trap 'kill "${jobs[@]}" 2>/dev/null; wait; rm -rf "$logs"; exit 2' INT TERM HUP
	i=0
	for cols in 80 200 120; do
		wait "${jobs[$i]}"
		rc=$?
		[ "$rc" -gt "$worst" ] && worst=$rc
		i=$((i + 1))
		cat "$logs/$cols"
	done
	rm -rf "$logs"
	exit "$worst"
fi

TMP=$(mktemp -d "${TMPDIR:-/tmp}/pi-smoke.XXXXXX") && TMP=$(cd "$TMP" && pwd -P) || exit 2
SOCK="pi-smoke-$$"
export LC_ALL=${LC_ALL:-C.UTF-8} # tmux prints π as _ without it
tm() { tmux -u -L "$SOCK" -f /dev/null "$@"; }
SERVER=""
cleanup() {
	tm kill-server 2>/dev/null
	rm -f "${TMUX_TMPDIR:-/tmp}/tmux-$(id -u)/$SOCK"  # kill-server leaves the socket file
	[ -n "$SERVER" ] && kill "$SERVER" 2>/dev/null
	rm -rf "$TMP"
}
trap cleanup EXIT
trap 'exit 2' INT TERM HUP

# Under the throwaway HOME, so the footer shortens it to ~/smoke-project as it would a real project.
PROJECT="$TMP/home/smoke-project"
mkdir -p "$TMP/home" "$TMP/agent" "$TMP/sessions" "$PROJECT/.atlas/.run/phase"
PORT=""
python3 "$REPO/pi/fixtures/smoke-model.py" "$TMP/port" "$TMP/requests.jsonl" 2>"$TMP/server.log" &
SERVER=$!
for ((i = 0; i < 50; i++)); do
	[ -s "$TMP/port" ] && PORT=$(cat "$TMP/port") && break
	sleep 0.1
done
[ -n "$PORT" ] || { echo "NOT RUN: the scripted model server did not start: $(cat "$TMP/server.log")" >&2; exit 2; }
cat >"$TMP/agent/models.json" <<EOF
{"providers":{"smoke":{"baseUrl":"http://127.0.0.1:$PORT/v1","api":"openai-completions","apiKey":"none","models":[{"id":"smoke-model"}]}}}
EOF
# /compact has something to summarize only when little of the history is kept
echo '{"compaction":{"keepRecentTokens":100}}' >"$TMP/agent/settings.json"
git -C "$PROJECT" init -q 2>/dev/null
# One cut-off agent run, where pi/runs.ts looks for this project's runs.
python3 - "$TMP/home/.atlas/pi-runs" "$PROJECT" <<'PY'
import hashlib, json, pathlib, sys, time
base, cwd = sys.argv[1:]
run = pathlib.Path(base, "smoke-project-" + hashlib.sha256(cwd.encode()).hexdigest()[:8], "cut-off-run")
run.mkdir(parents=True)
(run / "prompt.md").write_text("GOAL: smoke brief text\n")
(run / "agent.md").write_text("explorer\n")
(run / "run.json").write_text(json.dumps({"id": "cut-off-run", "agent": "explorer", "goal": "smoke brief text", "started": int(time.time() * 1000), "done": False}))
PY

FAILED=0
ok() { echo "PASS  $1"; }
bad() {
	echo "FAIL  $1"
	FAILED=1
}

screen() { tm capture-pane -p -J -t s 2>/dev/null | sed 's/[[:space:]]*$//'; }
# wait_for <extended regex> [seconds]; wait_gone is its opposite.
wait_for() {
	local i
	for ((i = 0; i < ${2:-20} * 5; i++)); do
		screen | grep -Eq -- "$1" && return 0
		sleep 0.2
	done
	return 1
}
wait_gone() {
	local i
	for ((i = 0; i < ${2:-10} * 5; i++)); do
		screen | grep -Eq -- "$1" || return 0
		sleep 0.2
	done
	return 1
}
type_line() {
	tm send-keys -t s -l -- "$1"
	sleep 0.5 # let the command completion settle
	tm send-keys -t s Enter
}
# Every descendant of a pid, itself included.
tree() {
	local child
	echo "$1"
	for child in $(pgrep -P "$1" 2>/dev/null); do tree "$child"; done
}
widest() {
	python3 -c 'import sys, unicodedata as u
print(max((sum(0 if u.combining(c) or u.category(c) in ("Mn", "Cf") else 2 if u.east_asian_width(c) in "WF" else 1 for c in l.rstrip("\n")) for l in sys.stdin), default=0))'
}
# check_screen <cols> <label>: print the pane and hold it to its width.
check_screen() {
	local shot w
	shot=$(screen)
	printf -- '----- %s, %s columns -----\n%s\n----- end -----\n' "$2" "$1" "$shot"
	w=$(printf '%s\n' "$shot" | widest)
	[ "$w" -le "$1" ] && ok "$2 at $1: widest line $w" || bad "$2 at $1: a line is $w wide, the pane is $1"
}

# Screen plus scrollback, for what has scrolled away.
history() { tm capture-pane -p -J -S - -t s 2>/dev/null; }
wait_history() {
	local i
	for ((i = 0; i < ${2:-30} * 5; i++)); do
		history | grep -Eq -- "$1" && return 0
		sleep 0.2
	done
	return 1
}

# The scripted turns: what only shows while a model is working.
model_turns() {
	local session=$1 i path mode remote="$TMP/remote.git"
	git init -q --bare "$remote"
	git -C "$PROJECT" remote add origin "$remote"
	git -C "$PROJECT" -c user.name=smoke -c user.email=smoke@example.invalid commit -q --allow-empty -m smoke

	type_line "smoke-tool"
	wait_for 'Running sleep 5.*[0-9]:[0-9][0-9].*Stop' 15 && ok "working row shows the command and a Stop button" ||
		{ bad "working row does not show the command (pi/working.ts)"; screen; }
	wait_history 'tool turn over' && ok "tool turn finished" || { bad "tool turn did not finish"; screen; }
	sleep 1
	screen | grep -Eq 'Running sleep' && bad "working row still shows the tool after the turn (pi/working.ts)" ||
		ok "working row is gone after the turn"
	local title
	title=$(tm display-message -p -t s '#{pane_title}')
	[ "$title" = "π - smoke-project" ] && ok "default title is back: $title" || bad "title after the turn is '$title' (pi/working.ts)"

	type_line "smoke-deny"
	wait_history 'deny turn over' || bad "deny turn did not finish"
	history | grep -Eiq 'force.push|push.*--force.*(den|block|refus)|(den|block|refus).*force' && ok "git push --force shows the deny reason" ||
		{ bad "no deny reason on screen (pi/hooks.ts)"; history | tail -30; }
	[ -z "$(git -C "$remote" for-each-ref)" ] && ok "the denied push did not run" || bad "git push --force RAN"

	type_line "smoke-big"
	wait_history 'big turn over' || bad "big turn did not finish"
	path=$(grep -o 'Full output: [^]"\\]*' "$TMP/requests.jsonl" | head -1 | sed 's/^Full output: //')
	if [ -n "$path" ] && [ -f "$path" ]; then
		mode=$(python3 -c 'import os,stat,sys; print(oct(stat.S_IMODE(os.stat(sys.argv[1]).st_mode)), os.path.getsize(sys.argv[1]))' "$path")
		case "$mode" in
		"0o600 "*) ok "big result is cut and saved: $path ($mode bytes)" ;;
		*) bad "saved output has mode/size $mode, wanted 0600 (pi/truncate.ts)" ;;
		esac
		python3 - "$TMP/requests.jsonl" <<'PY' && ok "the model got less than 60KB of it" || bad "the model got the whole big result (pi/truncate.ts)"
import json, sys
sizes = [len(json.dumps(m)) for l in open(sys.argv[1]) for m in json.loads(l)["messages"] if m["role"] == "tool"]
sys.exit(0 if sizes and max(sizes) < 60000 else 1)
PY
	else
		bad "no saved file named in the cut result (pi/truncate.ts)"
	fi

	mkdir -p "$PROJECT/docs"
	: >"$PROJECT/docs/CHANGELOG.md"
	type_line "smoke-stop"
	# the card of a refused reply folds away with it once a newer reply is there; what stays is the notice
	wait_history 'Atlas sent this back' && ok "the Stop block is told, with what is still open" ||
		{ bad "the Stop block is told nowhere (pi/notices.ts, pi/hooks.ts)"; history | tail -30; }
	wait_history 'stop turn over' && ok "Stop block continues the run" || { bad "the run did not continue after the Stop block"; history | tail -30; }
	rm -rf "$PROJECT/docs"

	tm send-keys -t s C-M-a
	if wait_for 'Recent runs' 15; then
		ok "ctrl+alt+a opens the board"
		tm send-keys -t s Escape
		wait_gone 'Recent runs' || bad "esc does not close the board (pi/board.ts)"
	else
		bad "ctrl+alt+a did not open the board (pi/board.ts)"
	fi

	local before after
	before=$(wc -l <"$TMP/requests.jsonl")
	type_line "/compact"
	for ((i = 0; i < 100; i++)); do
		cat "$TMP/sessions/"*"$session"*.jsonl 2>/dev/null | grep -q '"type":"compaction"' && break
		sleep 0.2
	done
	sleep 3 # SessionStart hooks run after the compaction entry is written
	type_line "after compaction"
	for ((i = 0; i < 100; i++)); do
		[ "$(wc -l <"$TMP/requests.jsonl")" -ge $((before + 2)) ] && break
		sleep 0.2
	done
	python3 - "$TMP/requests.jsonl" <<'PY' && ok "after /compact the request keeps the contract sections" || bad "contract sections missing after /compact (pi/contract.ts)"
import json, sys
last = [json.loads(l) for l in open(sys.argv[1])][-1]
text = json.dumps([m for m in last["messages"] if m["role"] in ("system", "developer")])
missing = [n for n in ("atlas_style", "atlas_hooks", "tech_tools") if "<" + n + ">" not in text]
print("      missing:", missing) if missing else None
sys.exit(1 if missing else 0)
PY
	cat "$TMP/sessions/"*"$session"*.jsonl 2>/dev/null |
		python3 -c 'import json, sys
seen = False
for line in sys.stdin:
    e = json.loads(line)
    seen = seen or e.get("type") == "compaction"
    if seen and e.get("customType") == "atlas-hooks": sys.exit(0)
sys.exit(1)' && ok "SessionStart ran with source compact (its context is in the session after the compaction)" ||
		bad "no SessionStart context after the compaction (pi/hooks.ts)"
}

run() {
	local cols=$1 turns=${2:-} session="smoke-$1" cmd pids pid left status
	echo "== $cols columns"
	echo '{"phase":"theory"}' >"$PROJECT/.atlas/.run/phase/$session.json"
	printf -v cmd '%q ' env -i "HOME=$TMP/home" "PATH=$PATH" "TERM=xterm-256color" "LANG=en_US.UTF-8" "TMPDIR=$TMP" \
		"PI_CODING_AGENT_DIR=$TMP/agent" "PI_CODING_AGENT_SESSION_DIR=$TMP/sessions" PI_OFFLINE=1 PI_SKIP_VERSION_CHECK=1 PI_TELEMETRY=0 \
		"$PI_BIN" --offline --approve --no-extensions -e "$REPO/pi/index.ts" -e "$REPO/pi/fixtures/smoke-big.ts" --no-skills --no-prompt-templates --no-context-files \
		--session-dir "$TMP/sessions" --session-id "$session" --model smoke/smoke-model
	tm new-session -d -s s -x "$cols" -y 45 -c "$PROJECT" "$cmd 2>$(printf %q "$TMP/err-$cols.log")" \; set-option -w remain-on-exit on ||
		{ bad "tmux could not start the session"; return; }

	if wait_for 'Commands +Home' 40; then ok "Pi started"; else
		bad "Pi did not draw its footer within 40 s"
		screen
		cat "$TMP/err-$cols.log"
		tm kill-session -t s
		return
	fi
	check_screen "$cols" "startup"
	screen | grep -q 'smoke-project' && ok "the project is named" || bad "the project is not named (pi/header.ts, pi/side.ts)"
	screen | grep -Eq 'Commands +Home' && ok "footer shows its buttons" || bad "footer does not show its buttons (pi/footer.ts)"
	screen | grep -q 'smoke-model' && ok "footer shows the model" || bad "footer does not show the model (pi/footer.ts)"

	tm send-keys -t s -l /
	if wait_for 'Commands +.*Close' 15; then
		ok "/ opens the command deck"
		tm send-keys -t s -l -- 'atlas-age'
		wait_for '▌ atlas-agents' 5 && ok "the deck finds a command" || { bad "the deck does not find atlas-agents (pi/deck.ts)"; screen; }
		check_screen "$cols" "command deck"
		tm send-keys -t s Escape
		sleep 0.5 # the first esc clears the search; two at once read as alt+esc
		tm send-keys -t s Escape
		wait_gone 'Commands +.*Close' && ok "esc closes the deck" || bad "esc does not close the deck (pi/deck.ts)"
	else
		bad "/ did not open the command deck (pi/prompt.ts, pi/deck.ts)"
		screen
	fi

	type_line "/atlas"
	if wait_for 'Recent runs' 15; then
		ok "/atlas opens the board"
		wait_for '● theory' 10 && ok "the board shows the phase" || { bad "the board does not show the phase (pi/board.ts)"; screen; }
		check_screen "$cols" "board"
		tm send-keys -t s Tab
		sleep 0.5
		check_screen "$cols" "board, next tab"
		tm send-keys -t s Escape
		wait_gone 'Overview +Plan +Agents' && ok "esc closes the board" || bad "esc does not close the board (pi/board.ts)"
	else
		bad "/atlas did not open the board (pi/board.ts)"
		check_screen "$cols" "after /atlas"
	fi

	type_line "/atlas-agents"
	if wait_for 'Agents +.*Close' 15; then
		ok "/atlas-agents opens the agents screen"
		check_screen "$cols" "agents screen"
		screen | grep -Eq 'cut off|unfinished' && ok "the unfinished run is listed" || bad "the unfinished run is not listed (pi/agents-screen.ts)"
		tm send-keys -t s Enter
		wait_for 'smoke brief text' 10 && ok "enter opens the run's brief" || { bad "enter does not open the brief (pi/agents-screen.ts)"; screen; }
		tm send-keys -t s Escape
		sleep 0.5
		tm send-keys -t s r
		wait_for 'cut-off-run' 10 && wait_gone 'Close' && screen | grep -q 'cut-off-run' && ok "r puts a resume request in the editor" ||
			{ bad "r does not prepare a resume (pi/agents-screen.ts)"; screen; }
		tm send-keys -t s C-u
	else
		bad "/atlas-agents did not open (pi/agents-screen.ts)"
		screen
	fi
	sleep 0.5
	tm send-keys -t s -l -- '%expl'
	wait_for 'explorer' 10 && ok "% completes an agent name" || { bad "% completes nothing (pi/autocomplete.ts)"; screen; }
	tm send-keys -t s Escape
	sleep 0.3
	tm send-keys -t s C-u
	sleep 0.3

	[ -z "$turns" ] || model_turns "$session"

	# Errors: stderr, the screen, and Pi's crash log (written when a rendered line is wider than the terminal).
	local errors
	errors=$({
		cat "$TMP/err-$cols.log"
		screen
		cat "$TMP/agent/"*crash*.log 2>/dev/null
	} | grep -Ei 'atlas: .* is off|extension[^│]*error|failed to load|exceeds terminal width|TypeError|ReferenceError|SyntaxError')
	[ -z "$errors" ] && ok "no extension error" || bad "extension error: $errors"
	[ -s "$TMP/err-$cols.log" ] && sed 's/^/stderr: /' "$TMP/err-$cols.log" | head -20

	pid=$(tm display-message -p -t s '#{pane_pid}')
	pids=$(tree "$pid")
	type_line "/quit"
	local i
	for ((i = 0; i < 75; i++)); do
		[ "$(tm display-message -p -t s '#{pane_dead}')" = 1 ] && break
		sleep 0.2
	done
	status=$(tm display-message -p -t s '#{pane_dead}:#{pane_dead_status}')
	# A busy tmux can miss that its pane's shell ended and then holds it as a zombie with no exit code: have it look
	for ((i = 0; i < 25; i++)); do
		[ "$status" = "1:" ] || break
		kill -CHLD "$(tm display-message -p '#{pid}')"
		sleep 0.2
		status=$(tm display-message -p -t s '#{pane_dead}:#{pane_dead_status}')
	done
	[ "$status" = "1:0" ] && ok "/quit exits 0" || bad "/quit did not exit cleanly (dead:status = $status)"
	sleep 1
	left=""
	for pid in $pids; do kill -0 "$pid" 2>/dev/null && left="$left $(ps -o pid=,command= -p "$pid")"; done
	left="$left$(pgrep -fl "$TMP" 2>/dev/null | grep -v -e "tmux -u -L $SOCK" -e "tmux: server" -e "^$SERVER ")" # anything detached that still names this run; not our own servers
	[ -z "$left" ] && ok "no process left behind" || {
		bad "processes left behind: $left"
		for pid in $pids; do kill "$pid" 2>/dev/null; done
		for pid in $(pgrep -f "$TMP" | grep -vx "$SERVER"); do kill "$pid" 2>/dev/null; done
	}
	tm kill-session -t s 2>/dev/null
}

"$PI_BIN" --version 2>&1 | sed 's/^/pi /'
case "$1" in
120) run 120 turns ;;
*) run "$1" ;;
esac
[ "$FAILED" = 0 ] && echo "RESULT PASS" || echo "RESULT FAIL"
exit "$FAILED"
