#!/usr/bin/env bash
# Typecheck every mcp_servers/*-mcp with `tsc --noEmit`; exit 1 if any has errors.
#   scripts/mcp_typecheck.sh               plain tsc: a missing mcp_node/<lib>/dist/index.d.ts fails (the gate uses this)
#   scripts/mcp_typecheck.sh --build-libs  first builds each file: lib the server depends on (npm ci if needed,
#                                          then `npm run build`, which emits the .d.ts), so a fresh clone works
# Done here, not as a package.json script: each bundle embeds its server's package.json, so editing it changes
# the shipped bytes. A server with no node_modules is reported and skipped.
set -u
cd "$(dirname "$0")/.."
build=0
[ "${1:-}" = --build-libs ] && build=1
bad=0
checked=0
skipped=0
for d in mcp_servers/*-mcp; do
  name=$(basename "$d")
  if [ ! -x "$d/node_modules/.bin/tsc" ]; then
    echo "$name: skipped (no node_modules)"
    skipped=$((skipped + 1))
    continue
  fi
  checked=$((checked + 1))
  if [ "$build" -eq 1 ]; then
    for lib in $(grep -o '"file:[^"]*"' "$d/package.json" | tr -d '"' | sed 's/^file://'); do
      ld="$d/$lib"
      [ -d "$ld/node_modules" ] || (cd "$ld" && npm ci --ignore-scripts --no-audit --no-fund > /dev/null) || { echo "$name: npm ci failed in $lib"; bad=1; }
      (cd "$ld" && npm run build > /dev/null 2>&1) || { echo "$name: lib build failed in $lib"; bad=1; }
    done
  fi
  out=$(cd "$d" && node_modules/.bin/tsc --noEmit 2>&1) || {
    echo "$name: tsc errors"
    printf '%s\n' "$out" | head -20
    bad=1
  }
done
echo "mcp typecheck: checked $checked, skipped $skipped of $((checked + skipped)) servers"
exit "$bad"
