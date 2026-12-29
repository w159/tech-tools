#!/usr/bin/env bash
# Local test gate.
#   scripts/gate.sh commit  the fast set the staged files can affect (hook, under 30 s)
#   scripts/gate.sh push    the whole fast set (hook, under 30 s); a push that only deletes refs runs nothing
#   scripts/gate.sh full    everything: the slow list (scripts/gate-slow.txt) and the live mod gate included;
#                           run it by hand before a release, no hook calls it
# Every mode runs independent steps concurrently: one line per step with its seconds, a failing step's output,
# then `total <n>s`. A step's output prints only when it fails or did not run, and one failure does not stop the others.
# A step that could not do its work on this machine returns $NOT_RUN: it is reported as NOT RUN with the reason and
# the way to run it, never as a pass. It also fails the gate, except for the steps named in WARN_ONLY.
# Enable with: git config core.hooksPath .githooks
set -u

mode="${1:-}"
case "$mode" in commit | push | full) ;; *)
  echo "usage: scripts/gate.sh commit|push|full" >&2
  exit 2
  ;;
esac

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)" || exit 2
cd "$root" || exit 2

# pre-push hands ref lines on stdin; read them before anything else can consume it.
# Only push mode reads stdin: a hand-run `full` has no ref lines and would block on an open stdin.
ranges=()
if [ "$mode" = push ]; then
  deleted=0
  zero=0000000000000000000000000000000000000000
  while read -r _lref lsha _rref rsha; do
    [ -n "${lsha:-}" ] || continue
    case "$lsha" in "$zero"*) # a deleted branch or tag
      deleted=$((deleted + 1))
      continue
      ;;
    esac
    case "${rsha:-$zero}" in
      "$zero"*) ranges+=("origin/main..$lsha") ;;
      *) ranges+=("$rsha..$lsha") ;;
    esac
  done
  # Nothing but deletions: no code leaves this machine. No ref line at all (a hand run) still checks everything.
  if [ "$deleted" -gt 0 ] && [ "${#ranges[@]}" -eq 0 ]; then
    echo "gate: only deletes $deleted remote ref(s), no code to check"
    exit 0
  fi
fi
# Hooks export git's repo vars; tests that build fixture repos must not inherit them (commit mode unsets after reading the index).
[ "$mode" = commit ] || unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE GIT_PREFIX GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
# An agent session (Pi, omp, Claude Code, Codex, billion-context) exports session and harness-detection vars; tests must see a neutral host.
for v in $(compgen -e); do
  case "$v" in
    ATLAS_TEST_* | CLAUDE_CODE_OAUTH_TOKEN | CLAUDE_CODE_USE_*) ;; # test knobs and claude auth, which the live mod gate needs
    ATLAS_* | PI_* | OMP_* | OMPCODE | CODEX_* | BILLION_* | BILI_* | ACP_* | PLUGIN_ROOT | AI_AGENT | CLAUDECODE | CLAUDE_CODE_* | CLAUDE_SESSION_ID | CLAUDE_PLUGIN_ROOT | CLAUDE_PROJECT_DIR | CLAUDE_ENV_FILE) unset "$v" ;;
  esac
done

# A linked worktree has no .venv (gitignored); fall back to the main checkout's.
mainvenv="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)")/.venv/bin/python"
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; PYABS="$root/$PY"
elif [ -x "$mainvenv" ]; then PY="$mainvenv"; PYABS="$mainvenv"
else PY=python3; PYABS="$(command -v python3 || echo python3)"; fi
ATLAS=plugins/atlas
JOBS=8
START=$SECONDS
NOT_RUN=77          # step exit code: nothing found wrong, but the check did not run (in full) here
WARN_ONLY=" mcp-tsc tsc-pi pi-smoke " # steps whose NOT RUN is only a warning
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

# the slow list: comments and blank lines dropped
grep -v '^[[:space:]]*\(#\|$\)' scripts/gate-slow.txt > "$OUT/slow" 2> /dev/null || : > "$OUT/slow"

need() { # need <tool>: fail the step with one line naming a missing tool
  command -v "$1" > /dev/null 2>&1 || {
    echo "missing tool on PATH: $1"
    return 1
  }
}

in_dir() { # in_dir <dir> <cmd...>
  local d="$1"
  shift
  (cd "$d" && "$@")
}

# ---- concurrent runner ----
order=()
bg() { # bg <name> <function-or-command...>: start a step in the background
  local name="$1"
  shift
  order+=("$name")
  (
    t0=$SECONDS
    "$@" > "$OUT/$name.log" 2>&1
    echo "$? $((SECONDS - t0))" > "$OUT/$name.rc"
  ) &
}

finish() { # wait for every bg step, print results in start order, exit non-zero if any failed
  local name rc secs bad=0 skipped=""
  wait
  for name in ${order[@]+"${order[@]}"}; do
    read -r rc secs < "$OUT/$name.rc" 2> /dev/null || {
      rc=1
      secs=0
    }
    if [ "$rc" -eq "$NOT_RUN" ]; then
      printf '%-28s %4ss  NOT RUN\n' "$name" "$secs"
      sed 's/^/  /' "$OUT/$name.log"
      skipped="$skipped $name"
      case "$WARN_ONLY" in *" $name "*) continue ;; esac
      bad=1
      echo "gate: step '$name' did not run here" >&2
      continue
    fi
    printf '%-28s %4ss\n' "$name" "$secs"
    if [ "$rc" -ne 0 ]; then
      bad=1
      cat "$OUT/$name.log"
      echo "gate: step '$name' failed (exit $rc)" >&2
    fi
  done
  echo "total $((SECONDS - START))s"
  [ -z "$skipped" ] || echo "NOT RUN, so not checked:$skipped"
  exit "$bad"
}

versions() { "$PY" scripts/check_versions.py; }
prompt_lessons() { "$PY" scripts/check_prompt_lessons.py; }
root_pytest() { "$PY" -m pytest -q -p no:cacheprovider scripts plugins/armada/tests plugins/programmer/tests; }
atlas_run() { python3 "$ATLAS/scripts/atlas_test.py" run "$@"; }
leftover_pytest() {
  "$PY" -m pytest -q -p no:cacheprovider --ignore="$ATLAS/hooks" --ignore="$ATLAS/scripts" --ignore=scripts \
    --ignore=plugins/armada/tests --ignore=plugins/programmer/tests --ignore=tools/atlas-lab
}
bun_test() { need bun && in_dir "$ATLAS" bun test --timeout 20000 "$@"; }
# the Pi adapter lives at the repo root, outside the atlas bun runner
# One process per file, four at a time: 45 s in one process, about 15 s this way. ./ because a bare filter matches any
# path containing "pi".
bun_pi() {
  need bun || return 1
  local d
  d=$(mktemp -d "$OUT/bunpi.XXXXXX") || return 1
  printf '%s\n' ./pi/*.test.ts | D="$d" xargs -P 4 -n 1 bash -c '
    log="$D/$(basename "$1").log"
    bun test --timeout 20000 "$1" > "$log" 2>&1 || mv "$log" "$log.failed"
  ' _
  if compgen -G "$d/*.failed" > /dev/null; then
    tail -n 60 "$d"/*.failed
    return 1
  fi
  echo "PASS $(cat "$d"/*.log | awk '/^ *[0-9]+ pass$/ { n += $1 } END { print n + 0 }') Pi tests"
}
node_test() { need node && in_dir telemetry/server node --test ${NODE_JOBS:+--test-concurrency="$NODE_JOBS"}; }

# Fast Python files (repo-relative, one per line) from stdin -> one pytest process per file, $JOBS at a time,
# run in the file's own directory like atlas_test.py does. Prints the failures' output.
py_fast() {
  local f files
  files=$(grep -vxFf "${SLOW:-$OUT/slow}")
  [ -n "$files" ] || {
    echo "no Python test files to run"
    return 0
  }
  f=$(mktemp -d "$OUT/pyfast.XXXXXX") || return 1 # concurrent callers must not share a failure list
  printf '%s\n' "$files" | PYABS="$PYABS" F="$f" xargs -P "$JOBS" -n 1 bash -c '
    d=$(dirname "$1"); n=$(basename "$1")
    (cd "$d" && "$PYABS" -m pytest -q -p no:cacheprovider "$n") > "$F/$n.log" 2>&1 || echo "$1" >> "$F/failed"
  ' _
  if [ -s "$f/failed" ]; then
    local t
    while IFS= read -r t; do
      echo "--- $t (last 30 lines) ---"
      tail -n 30 "$f/$(basename "$t").log"
    done < "$f/failed"
    return 1
  fi
  echo "PASS $(printf '%s\n' "$files" | wc -l | tr -d ' ') Python files"
}

py_all_fast() { # every fast Python test file under the two atlas dirs
  find "$ATLAS/hooks" "$ATLAS/scripts" -maxdepth 1 -name 'test_*.py' | sort | py_fast
}

# Maintainer tooling that left the shipped plugin (tools/atlas-lab): its tests run from their own directory like the plugin's.
lab_files() { find tools/atlas-lab -name 'test_*.py' -not -path '*/node_modules/*' | sort; }
lab_fast() { lab_files | py_fast; }
# full runs the slow list too; 4 jobs, not 8, because every other step runs beside it
lab_full() { lab_files | SLOW=/dev/null JOBS=4 py_fast; }

# bun_fast <dir>...: every bun test file under the dirs (relative to plugins/atlas) that is not on the slow list.
bun_fast() {
  need bun || return 1
  local files
  files=$(cd "$ATLAS" && find "$@" -type f \( -name '*.test.*' -o -name '*_test.*' -o -name '*.spec.*' \) \
    -not -path '*/node_modules/*' 2> /dev/null | sort |
    sed "s|^|$ATLAS/|" | grep -vxFf "$OUT/slow" | sed "s|^$ATLAS/|./|")
  [ -n "$files" ] || {
    echo "no bun test files to run"
    return 0
  }
  # shellcheck disable=SC2086
  in_dir "$ATLAS" bun test --timeout 20000 $files
}

# scripts/typecheck/tsconfig.json holds its own compiler options and a stand-in for the host's 'claude-code' types, so
# the result does not depend on plugins/atlas/.claude-plugin/types, which only an interactive Claude Code session writes.
tsc_imports() {
  need bun || return 1
  local rc=0 out
  out=$(bunx --package typescript@5 tsc --noEmit -p scripts/typecheck/tsconfig.json) || rc=$?
  printf '%s\n' "$out" | python3 scripts/tsc_baseline.py || {
    printf '%s\n' "$out"
    return 1
  }
  # tsc exits 0 only when it found nothing; bunx also exits non-zero when it could not fetch or start tsc
  [ "$rc" -eq 0 ] || {
    printf '%s\n' "$out"
    echo "tsc did not run (exit $rc)"
    return 1
  }
}

# The node_modules dirs holding the installed Pi's types, found from the pi on PATH: the managed installer's launcher
# names its release in install/current-version; an npm install links pi into the package itself.
pi_modules() {
  local bin agent v d
  bin=$(command -v pi) || return 1
  bin=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$bin") || return 1
  case "$bin" in /*) ;; *) return 1 ;; esac # a relative or empty path would never walk up to /
  agent=$(dirname "$(dirname "$bin")")
  if [ -f "$agent/install/current-version" ]; then
    IFS= read -r v < "$agent/install/current-version"
    printf '%s\n' "$agent/install/releases/$v/node_modules"
    return
  fi
  d=$(dirname "$bin")
  while [ "$d" != / ]; do
    case "$d" in */node_modules/@earendil-works/pi-coding-agent)
      printf '%s\n' "$d/node_modules" "${d%/@earendil-works/pi-coding-agent}"
      return
      ;;
    esac
    d=$(dirname "$d")
  done
  return 1
}

# pi/ against the installed Pi's types. Accepted errors: scripts/typecheck/pi-baseline.txt; to rewrite it, run the
# gate with TSC_PI_SAVE=1. Errors in plugins/ files that pi/ imports are not this step's.
tsc_pi() {
  need bun || return 1
  local mods m pkg agent="" tui="" box="" types="" rc=0 out cfg="$OUT/tsconfig.pi.json"
  mods=$(pi_modules) || mods=""
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    pkg="$m/@earendil-works"
    [ ! -d "$pkg/pi-coding-agent" ] || agent=1
    [ ! -d "$pkg/pi-tui" ] || tui=1
    [ ! -d "$m/typebox" ] || box=1
    [ ! -d "$m/@types/node" ] || types=1
  done <<< "$mods"
  if [ -z "$agent" ] || [ -z "$tui" ] || [ -z "$box" ] || [ -z "$types" ]; then
    echo "no installed Pi types (pi-coding-agent, pi-tui, typebox, @types/node) behind the pi on PATH"
    echo "to check it: install Pi, then run scripts/gate.sh full"
    return "$NOT_RUN"
  fi
  # "paths" replaces the base config's, so the claude-code stand-in that imported mod files need is repeated here
  printf '%s\n' "$mods" | python3 -c '
import json, sys
root, mods = sys.argv[1], sys.stdin.read().split("\n")[:-1]
each = lambda tail: [f"{m}/{tail}" for m in mods]
paths = {"@earendil-works/*": each("@earendil-works/*"), "typebox": each("typebox"),
         "claude-code": [f"{root}/scripts/typecheck/host/claude-code.d.ts"]}
opts = {"typeRoots": each("@types"), "paths": paths, "jsx": "react"}
print(json.dumps({"extends": f"{root}/scripts/typecheck/tsconfig.pi.json", "compilerOptions": opts}))
' "$root" > "$cfg" || return 1
  out=$(bunx --package typescript@5 tsc --noEmit --pretty false -p "$cfg") || rc=$?
  # exit 0 is clean, 1 and 2 are diagnostics; anything else, or no diagnostic, means tsc did not run
  if [ "$rc" -ne 0 ] && ! printf '%s\n' "$out" | grep -q 'error TS'; then
    printf '%s\n' "$out"
    echo "tsc did not run (exit $rc)"
    return 1
  fi
  printf '%s\n' "$out" | grep -v '^plugins/' |
    python3 scripts/tsc_baseline.py --known scripts/typecheck/pi-baseline.txt ${TSC_PI_SAVE:+--save}
}

# Every mcp_servers/*-mcp must typecheck clean (plain tsc, so a deleted lib .d.ts fails).
# A server without node_modules cannot be checked: the step then reads NOT RUN instead of passing on what it skipped.
mcp_tsc() {
  local rc=0 out
  out=$(scripts/mcp_typecheck.sh 2>&1) || rc=$?
  if [ "$rc" -eq 0 ] && printf '%s\n' "$out" | grep -q ': skipped (no node_modules)'; then
    printf '%s\n' "$out" | tail -n 1
    echo "to check them: run 'npm ci --ignore-scripts' in each mcp_servers/*-mcp, then scripts/mcp_typecheck.sh --build-libs"
    return "$NOT_RUN"
  fi
  printf '%s\n' "$out"
  return "$rc"
}

# When the only failure is that this machine has mods turned off, the live load was not tried: NOT RUN, not a defect.
mod_gate() {
  need bun && need claude || return 1
  local rc=0 out
  out=$(python3 "$ATLAS/scripts/atlas_mod_gate.py" --live --require-live 2>&1) || rc=$?
  printf '%s\n' "$out"
  if [ "$rc" -ne 0 ] && [ "$(printf '%s\n' "$out" | grep -c '^FAIL ')" -eq 1 ] &&
    printf '%s\n' "$out" | grep -q '^FAIL live .*hooks modules are turned off here'; then
    echo "to check it: python3 $ATLAS/scripts/atlas_mod_gate.py --live --require-live, where Claude Code has mods turned on"
    return "$NOT_RUN"
  fi
  return "$rc"
}

# the Pi adapter in a real terminal; exit 2 means it could not run (no pi, no tmux)
pi_smoke() {
  local rc=0
  scripts/pi_tui_smoke.sh || rc=$?
  [ "$rc" -ne 2 ] || return "$NOT_RUN"
  return "$rc"
}

attribution() {
  local r
  if [ "${#ranges[@]}" -eq 0 ]; then
    echo "no refs to push"
    return 0
  fi
  for r in "${ranges[@]}"; do
    echo "checking $r"
    python3 scripts/check_attribution.py "$r" || return 1
  done
}

# Python test files (repo-relative) the given staged paths select, via atlas_test.select.
selected_py() {
  python3 -c '
import sys
sys.path.insert(0, "plugins/atlas/scripts")
import atlas_test as a
for suite, names in a.select(sys.argv[1:]).files.items():
    for n in names:
        print(f"{a.SUITES[suite]}/{n}")
' "$@"
}

if [ "$mode" = commit ]; then
  bg versions versions
  staged=()
  while IFS= read -r f; do [ -n "$f" ] && staged+=("$f"); done < <(git diff --cached --name-only --diff-filter=ACMR)
  # git exports GIT_INDEX_FILE (a temp index on partial commits) to hooks; the staged list is read above, so drop it
  # before the tests run fixture repos.
  unset GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE GIT_PREFIX GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
  [ "${#staged[@]}" -gt 0 ] || finish

  atlas_paths=() lab=0 root_hit=0 pi=0 omp=0 pits=0 mod=0 bscripts=0 telemetry=0 prompts=0
  for f in "${staged[@]}"; do
    case "$f" in
      plugins/*.md | scripts/check_prompt_lessons.py) prompts=1 ;;
    esac
    case "$f" in
      "$ATLAS"/*) atlas_paths+=("$f") ;;
      tools/atlas-lab/*) lab=1 ;;
    esac
    case "$f" in
      scripts/* | plugins/armada/* | plugins/programmer/* | pi/* | package.json) root_hit=1 ;;
    esac
    case "$f" in
      pi/* | package.json) pi=1 ;;
    esac
    case "$f" in
      pi/*) pits=1 ;;
    esac
    case "$f" in
      "$ATLAS"/omp/*) omp=1 ;;
      "$ATLAS"/mod/*) mod=1 ;;
      "$ATLAS"/scripts/*) bscripts=1 ;;
      telemetry/server/*) telemetry=1 ;;
    esac
  done
  if [ "${#atlas_paths[@]}" -gt 0 ]; then
    selected_py "${atlas_paths[@]}" > "$OUT/sel" 2> /dev/null || : > "$OUT/sel"
    bg atlas-py py_fast < "$OUT/sel"
  fi
  [ "$lab" -eq 0 ] || bg lab-py lab_fast
  [ "$root_hit" -eq 0 ] || bg root-pytest root_pytest
  [ "$prompts" -eq 0 ] || bg prompt-lessons prompt_lessons
  [ "$pi" -eq 0 ] || bg bun-pi bun_pi
  [ "$pits" -eq 0 ] || bg tsc-pi tsc_pi
  [ "$omp" -eq 0 ] || bg bun-omp bun_fast omp
  [ "$mod" -eq 0 ] || bg bun-mod bun_fast mod
  [ "$bscripts" -eq 0 ] || bg bun-scripts bun_fast scripts
  [ "$telemetry" -eq 0 ] || bg telemetry-node node_test
  finish
fi

if [ "$mode" = push ]; then
  # longest first so they overlap with everything else
  bg tsc-relative-imports tsc_imports
  bg mcp-tsc mcp_tsc
  bg tsc-pi tsc_pi
  bg atlas-py-fast py_all_fast
  bg lab-py-fast lab_fast
  bg bun-pi bun_pi
  bg bun-omp bun_fast omp
  bg bun-mod bun_fast mod
  bg bun-scripts bun_fast scripts
  bg root-pytest root_pytest
  bg leftover-pytest leftover_pytest
  bg versions versions
  bg prompt-lessons prompt_lessons
  bg attribution attribution
  bg telemetry-node node_test
  wait # the host's own 5 s test limit cannot be raised, so this one runs alone
  bg mod-gate-live mod_gate
  finish
fi

# full: every file, nothing skipped. Test workers: atlas 8, lab 4, node 1, one each for the other five runners (18).
NODE_JOBS=1
bg versions versions
bg prompt-lessons prompt_lessons
bg attribution attribution
bg root-pytest root_pytest
bg telemetry-node node_test
bg bun-omp-mod bun_test omp mod
bg bun-pi bun_pi
bg tsc-relative-imports tsc_imports
bg mcp-tsc mcp_tsc
bg tsc-pi tsc_pi
bg bun-scripts bun_test ./scripts
bg leftover-pytest leftover_pytest
bg atlas-py atlas_run
bg lab-py lab_full
bg mod-gate-live mod_gate
wait # it times what it sees on screen, so it runs alone
bg pi-smoke pi_smoke
finish
