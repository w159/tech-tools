// background.ts: what the lead is still waiting on after its tool call returned. Pure.
//   - a background task (Bash run_in_background, Monitor, a background MCP task) outlives the call that started it, so no in-flight tool marks it. It starts on the call's
//     result text and ends on the lead's `<task-notification>`, a TaskStop / KillShell of its id, or the staleness cap (its own timeout, else 2 h) so a lost signal cannot pin it.
//   - an open Stop gate: the last Stop verdict blocked, so the run is not over until a Stop allows it.
// The lead lane and the band read leadWaitNote, so they never look idle while either holds.
export type BgTask = { id: string; label: string; until: number };
export type GateOpen = { letters: string[]; until: number };

const BG_MAX_MS = 2 * 60 * 60_000;
export const BG_DEFAULT_MS = BG_MAX_MS;
/** An open gate with no newer verdict stops counting after this long. */
export const GATE_OPEN_MS = 30 * 60_000;

// The three result texts the host prints for a task that keeps running after the call returns.
const STARTED = /(?:running in background with ID:\s*|Monitor started \(task\s+|moved to the background as task\s+)([A-Za-z0-9_-]+)/i;

const flat = (s: unknown): string => String(s ?? '').replace(/\s+/g, ' ').trim();
/** `scripts/gate.sh full` -> `gate.sh full`: directories carry no news in a one-line label. */
const target = (input: Record<string, unknown>): string => flat(input.command ?? input.description ?? input.name ?? '').replace(/[\w.~-]*\//g, '').slice(0, 28).trim();

const capOf = (input: Record<string, unknown>): number => {
  const ms = Number(input.timeout ?? input.timeout_ms);
  return Number.isFinite(ms) && ms > 0 ? Math.min(ms, BG_MAX_MS) : BG_DEFAULT_MS;
};

/** The tasks after a tool call returned `text`: a result that names a background task adds it (once per id). */
export function noteBackground(tasks: readonly BgTask[], tool: string, input: Record<string, unknown>, text: string, now: number): BgTask[] {
  const id = STARTED.exec(text)?.[1];
  if (id === undefined || tasks.some((t) => t.id === id)) return [...tasks];
  return [...tasks, { id, label: [tool, target(input)].filter(Boolean).join(' '), until: now + capOf(input) }].slice(-16);
}

/** Drop the tasks a completion signal names. */
export const endBackground = (tasks: readonly BgTask[], ids: readonly string[]): BgTask[] => tasks.filter((t) => !ids.includes(t.id));

/** The one-line state the lead lane and the band carry while the lead waits; '' when nothing holds. A background task outranks an open gate. */
export function leadWaitNote(tasks: readonly BgTask[], gate: GateOpen | null, now: number): string {
  const live = tasks.filter((t) => t.until > now);
  return live.length > 0 ? taskNote(live) : gateNote(gate, now);
}

const taskNote = (live: readonly BgTask[]): string => `waiting: ${live[0]?.label}${live.length > 1 ? ` +${live.length - 1}` : ''}`;

const gateNote = (gate: GateOpen | null, now: number): string =>
  gate !== null && gate.until > now && gate.letters.length > 0 ? `gate open: ${gate.letters.map((l) => `(${l})`).join('')}` : '';
