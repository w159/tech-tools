// chomp-demo.ts: preview of the Chomp-bot SUBAGENTS lanes (chomp-lanes.ts) without a Claude Code session.
//   bun mod/view/hud/chomp-demo.ts --play [--cols 100] [--secs 20]   animate the sample block (3 agents, a lead lane, todos as food) in this terminal (Ctrl-C quits)
//   bun mod/view/hud/chomp-demo.ts --out <dir> [--cols 100] [--frames 60] [--color truecolor|256]   write frame-NN.ans and sheet-NN.svg (6 frames each)
// Deterministic: a frame is a pure function of (cols, color, now); only the CLI at the bottom reads a clock or touches the terminal or disk,
// through dynamic imports the mod's tsconfig (no node types) never resolves.
import { colorMode, elapsedClock, PALETTES, paintAnsi, type Run, type Ui } from '../../design/atlas-ui';
import { uiFrom } from '../../design/look';
import type { Run as SpriteRun } from '../../sprites/api';
import { runsToSvg } from '../../sprites/review';
import { FRAME_MS } from '../band/band-motion';
import { nodeIo, type DemoIo } from '../../motion/motion-demo';
import { when } from './chomp-art';
import { blockRows, type BlockIn } from './chomp-block';
import type { AgentRow, TodoRow } from './hud-model';

const TOOL_MS = 2400; // the implementer's current call changes this often
const FRAMES_PER_SHEET = 6;
/** Lanes shown: lead + 3 agents, one text row each. */
const MAX_ROWS = 5;
const EXPLORER_DONE_MS = 2200; // the explorer finishes, shows its smile for LEAVE_MS and leaves
const VERIFIER_FAIL_MS = 2800; // the verifier fails, shows its red X for LEAVE_MS and leaves
const CALLS = ['Read hud.ts', 'Bash bun test mod', 'Edit slot.ts', 'Grep agentRow', 'Read chomp-art.ts'] as const;

const uiOf = (color: Ui['color']): Ui => ({ ...uiFrom({}), color });
const clock = (ms: number): string => elapsedClock(Math.max(0, ms) / 1000);

/** The three sample agents at `now` ms: the implementer works throughout, the explorer finishes and the verifier fails mid-demo. */
export function sampleAgents(now: number): AgentRow[] {
  const call = CALLS[Math.floor(now / TOOL_MS) % CALLS.length]!;
  const base = { model: 'opus', tasks: [] as number[], ctx: null, focus: false };
  const explored: Stage = now >= EXPLORER_DONE_MS ? { state: 'done', tool: 'mapped 4 slot paths', calls: 12 } : { state: 'running', tool: 'read' };
  const verified: Stage = now >= VERIFIER_FAIL_MS ? { state: 'failed', tool: 'exit 1: 3 tests failed', calls: 7 } : { state: 'running', tool: 'bash' };
  return [
    { ...base, name: 'atlas:implementer', persona: 'implementer', seq: 1, state: 'running', tool: call.split(' ')[0]!.toLowerCase(), action: call, task: 'implement the lanes', elapsed: clock(now) },
    { ...base, name: 'atlas:explorer', persona: 'explorer', seq: 2, ...explored, action: 'Read slot.ts', task: 'map the slot budget', elapsed: clock(Math.min(now, EXPLORER_DONE_MS)) },
    { ...base, name: 'atlas:verifier', persona: 'verifier', seq: 3, ...verified, action: 'Bash bun test mod', task: 'run the gate', elapsed: clock(Math.min(now, VERIFIER_FAIL_MS)) },
  ];
}

/** How far a sample agent is: its state, tool text and (once over) call count. */
type Stage = Pick<AgentRow, 'state' | 'tool'> & { calls?: number };

const todo = (label: string, now: number, owner?: string, doneAtMs?: number): TodoRow => {
  const doneAt = doneAtMs !== undefined && now >= doneAtMs ? doneAtMs : undefined;
  return { label, id: label, state: doneAt === undefined ? 'running' : 'done', detail: '', focus: false, ...when(owner, { owner: owner! }), ...when(doneAt !== undefined, { doneAt: doneAt! }) };
};

/** The plan at `now`: owned todos, one unowned (the lead's), and two that complete mid-demo and are swallowed. */
function sampleTodos(now: number): TodoRow[] {
  return [
    todo('map slot paths', now, 'atlas:explorer', 100),
    todo('wire the gate', now, 'atlas:implementer', 3000),
    todo('add lane tests', now, 'atlas:implementer'),
    todo('check the ratchet', now, 'atlas:verifier'),
    todo('update docs', now),
  ];
}

/** The lane block at `now`. */
function sampleBlock(now: number): BlockIn {
  const agents = sampleAgents(now);
  const ends = new Map<string, number>();
  for (const [name, at] of [['atlas:explorer', EXPLORER_DONE_MS], ['atlas:verifier', VERIFIER_FAIL_MS]] as const) if (now >= at) ends.set(name, at);
  return { agents, todos: sampleTodos(now), ends, now, working: true, leadSince: 0 };
}

/** The lanes of one frame as surface runs (one array per text row). */
function chompDemoRows(cols: number, now: number, color: Ui['color'] = 'truecolor'): Run[][] {
  return blockRows(sampleBlock(now), { cols, maxRows: MAX_ROWS, ui: uiOf(color) });
}

/** The painted ANSI lines of one frame. */
export function chompDemoFrame(cols: number, now: number, color: Ui['color'] = 'truecolor'): string[] {
  const ui = uiOf(color);
  return chompDemoRows(cols, now, color).map((r) => r.map((x) => paintAnsi(x, ui)).join(''));
}

/** A surface run as the sprite SVG renderer wants it: tone resolved to the theme's hex. */
const toSprite = (r: Run): SpriteRun => ({ text: r.t, fg: r.fg ?? PALETTES.mocha[r.tone === 'dim' ? 'line' : r.tone], bg: bgOf(r), ...when(r.bold, { bold: true }) });
const bgOf = (r: Run): string => r.bgHex ?? (r.bg ? PALETTES.mocha[r.bg] : PALETTES.mocha.panel);

/** File name -> text: `frames` ANSI frames at FRAME_MS steps and one SVG contact sheet per FRAMES_PER_SHEET frames. */
export function demoFiles(cols = 100, frames = 60, color: Ui['color'] = 'truecolor'): Record<string, string> {
  const files: Record<string, string> = {};
  const pad = (i: number): string => String(i).padStart(2, '0');
  let sheet: SpriteRun[][] = [];
  for (let i = 0; i < frames; i++) {
    const now = i * FRAME_MS;
    files[`frame-${pad(i)}.ans`] = `${chompDemoFrame(cols, now, color).join('\n')}\n`;
    sheet.push(...chompDemoRows(cols, now, color).map((r) => r.map(toSprite)), [{ text: ' '.repeat(cols), bg: PALETTES.mocha.panel }]);
    if ((i + 1) % FRAMES_PER_SHEET === 0 || i === frames - 1) {
      files[`sheet-${pad(Math.floor(i / FRAMES_PER_SHEET))}.svg`] = runsToSvg(sheet);
      sheet = [];
    }
  }
  return files;
}

type Host = {
  argv: string[];
  env?: Record<string, string | undefined>;
  stdout: { write(s: string): void; columns?: number };
  stderr: { write(s: string): void };
  exit(code: number): void;
  on?(ev: string, fn: () => void): void;
};

// the mod's tsconfig has no node types: reach the timer through globalThis, typed here
const timers = globalThis as unknown as { setTimeout(fn: () => void, ms: number): unknown };
const sleep = (ms: number): Promise<void> => new Promise((done) => timers.setTimeout(() => done(), ms));
const HIDE = '\x1b[?25l';
const SHOW = '\x1b[?25h';
const HOME_CLEAR = '\x1b[H\x1b[J';

/** --play: redraw from the cursor home every FRAME_MS until `secs` pass or Ctrl-C; the cursor is always restored. */
async function play(host: Host, cols: number, secs: number, color: Ui['color']): Promise<void> {
  const start = Date.now();
  const restore = (): void => {
    host.stdout.write(SHOW);
  };
  host.on?.('SIGINT', () => {
    restore();
    host.exit(0);
  });
  host.stdout.write(HIDE + HOME_CLEAR);
  try {
    while (Date.now() - start < secs * 1000) {
      host.stdout.write(`\x1b[H${chompDemoFrame(cols, Date.now() - start, color).map((l) => `${l}\x1b[K`).join('\n')}\n`);
      await sleep(FRAME_MS);
    }
  } finally {
    restore();
  }
}

const argOf = (host: Host, k: string): string | undefined => {
  const i = host.argv.indexOf(k);
  return i >= 0 ? host.argv[i + 1] : undefined;
};
const isColor = (f: string | undefined): f is Ui['color'] => f === '256' || f === 'truecolor';
/** `--color` wins; else the terminal's own depth. */
const colorOf = (host: Host): Ui['color'] => {
  const flag = argOf(host, '--color');
  return isColor(flag) ? flag : colorMode(host.env ?? {}) === '256' ? '256' : 'truecolor';
};
const colsOf = (host: Host, wantPlay: boolean): number => Number(argOf(host, '--cols') ?? (wantPlay ? host.stdout.columns ?? 100 : 100));

/** Write every frame and sheet into `out`. */
async function writeFiles(host: Host, out: string, io: DemoIo | undefined, color: Ui['color']): Promise<void> {
  const disk = io ?? (await nodeIo());
  const files = demoFiles(colsOf(host, false), Number(argOf(host, '--frames') ?? 60), color);
  disk.mkdir(out);
  for (const [name, text] of Object.entries(files)) disk.write(out, name, text);
  host.stdout.write(`${Object.keys(files).length} files in ${out}\n`);
}

export async function chompDemoMain(host: Host, io?: DemoIo): Promise<void> {
  const out = argOf(host, '--out');
  if (host.argv.includes('--play')) return play(host, colsOf(host, true), Number(argOf(host, '--secs') ?? 20), colorOf(host));
  if (out) return writeFiles(host, out, io, colorOf(host));
  host.stderr.write('usage: bun mod/view/hud/chomp-demo.ts --play [--cols N] [--secs S] | --out <dir> [--cols 100] [--frames 60] [--color truecolor|256]\n');
  host.exit(2);
}

const host = (globalThis as unknown as { process?: Host }).process;
if (host?.argv[1]?.endsWith('chomp-demo.ts')) void chompDemoMain(host); // run as a script, not when a test imports it
