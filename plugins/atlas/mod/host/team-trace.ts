// Opt-in field trace for the sidebar TEAM section (ATLAS_TEAM_DEBUG=1). Each call records one step of the
// path that fills TEAM into <root>/.atlas/.run/team-debug.jsonl, so a live "idle" report can be read back.
import type { EngineInterface } from 'claude-code';

const MAX_LINES = 500;

// Module-level state, not `$.state`: teamTrace runs inside the Pane ui.render hook, where the engine denies
// state writes. The flag is read once, the first non-empty root sticks, `last` dedupes per event.
let enabled: boolean | null = null;
let root = '';
const lines: string[] = [];
const last = new Map<string, string>();

/** Clears the session state (tests use it so each case starts a fresh session). */
export function resetTeamTrace(): void {
  enabled = null;
  root = '';
  lines.length = 0;
  last.clear();
}

// The flag is read once per session.
async function traceEnabled($: EngineInterface): Promise<boolean> {
  if (enabled === null) enabled = (await $.env.get('ATLAS_TEAM_DEBUG').catch(() => undefined)) === '1';
  return enabled;
}

// True when tracing is on, a root is known, and this event's fields changed since its last line.
async function shouldTrace($: EngineInterface, at: string, event: string, body: string): Promise<boolean> {
  if (!(await traceEnabled($))) return false;
  if (!root) root = at.replace(/\/+$/, '');
  return root !== '' && last.get(event) !== body;
}

function recordLine(event: string, fields: Record<string, unknown>, body: string, now: unknown): void {
  lines.push(JSON.stringify({ t: now, event, ...fields }));
  lines.splice(0, Math.max(0, lines.length - MAX_LINES));
  last.set(event, body);
}

// The engine fs has no append, so the whole ring is rewritten on every new line. Never throws: a trace must not break the mod.
export async function teamTrace($: EngineInterface, at: string, event: string, fields: Record<string, unknown>): Promise<void> {
  try {
    const body = JSON.stringify(fields);
    if (!(await shouldTrace($, at, event, body))) return;
    recordLine(event, fields, body, await $.clock.now());
    await $.fs.write(`${root}/.atlas/.run/team-debug.jsonl`, lines.join('\n') + '\n');
  } catch {
    // tracing is best effort
  }
}
