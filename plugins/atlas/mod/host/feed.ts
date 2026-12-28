// The one Session (mod/ui/session.ts) of a Claude Code session: its files read through `$.fs`, its gates through
// atlas_gates.py, and the timers that keep it current while something moves. At rest nothing runs.
import { atom, type EngineInterface, update } from 'claude-code';
import { readGates } from '../ui/gates';
import { LATTE, MOCHA, SPIN_MS, type Ui } from '../ui/line';
import { allowed } from '../ui/marks';
import type { AgentIn } from '../ui/model';
import { Session } from '../ui/session';
import { leadName, type RunFiles, TAIL_BYTES } from '../ui/workers';
import { boardRoot } from './root';

// Each atom is declared in every file that uses it: the host's loader refuses an imported one.
const frameState = atom({ plugin: 'atlas', key: 'frame' } as const, 0);

const POLL_MS = 1000;
const GATES_MS = 3000;
/** A lead that waited for workers which are gone is at rest after this long without a wake-up. */
const WAKE_MS = 15_000;

/** The run folder as last read. A path a panel asks for is read (or checked) by the next pull; until then it is empty. */
export class Mirror implements RunFiles {
  readonly wanted = new Set<string>();
  readonly #texts = new Map<string, { key: string; text: string }>();
  readonly #dirs = new Map<string, string[]>();
  #ask<T>(id: string, held: T | undefined, none: T): T {
    this.wanted.add(id);
    return held ?? none;
  }
  text(path: string): string {
    return this.#ask(`t${path}`, this.#texts.get(`t${path}`)?.text, '');
  }
  tail(path: string): string {
    return this.#ask(`e${path}`, this.#texts.get(`e${path}`)?.text, '');
  }
  names(dir: string): string[] {
    return this.#ask(`d${dir}`, this.#dirs.get(dir), []);
  }
  /** Something was asked for that no pull has seen yet. */
  get missing(): boolean {
    for (const id of this.wanted) if (!(id[0] === 'd' ? this.#dirs.has(id.slice(1)) : this.#texts.has(id))) return true;
    return false;
  }
  key(id: string): string | undefined {
    return this.#texts.get(id)?.key;
  }
  put(id: string, key: string, text: string): void {
    this.#texts.set(id, { key, text });
  }
  list(dir: string, names: string[]): void {
    this.#dirs.set(dir, names.sort());
  }
}

async function pullOne($: EngineInterface, files: Mirror, id: string): Promise<void> {
  const path = id.slice(1);
  if (id[0] === 'd') return files.list(path, (await $.fs.list(path).catch(() => [])).map((e) => e.name));
  const st = await $.fs.stat(path).catch(() => undefined);
  const key = st ? `${st.size}:${st.mtimeMs}` : '-';
  if (files.key(id) === key) return;
  const from = id[0] === 'e' && st ? Math.max(0, st.size - TAIL_BYTES) : 0;
  const text = !st ? '' : await (from ? $.fs.read(path, { offset: from, length: TAIL_BYTES }) : $.fs.read(path)).catch(() => undefined);
  if (text !== undefined) files.put(id, key, text);
  else if (files.key(id) === undefined) files.put(id, '!', ''); // unreadable: the last good text stays, else it is empty
}
/** Read what was asked for since the last pull. */
async function pull($: EngineInterface, files: Mirror): Promise<void> {
  const ids = [...files.wanted];
  files.wanted.clear();
  await Promise.all(ids.map((id) => pullOne($, files, id)));
}

type Timer = { cancel(): void };
/** The feed of the session on screen; module state, gone after a hot reload until the next prompt boots it again. */
export const feed: {
  session: Session | null;
  files: Mirror;
  id: string;
  interactive: boolean;
  /** The environment as the panels read it. */
  look: Omit<Ui, 'tick'>;
  tick: number;
  context?: { percent?: number; tokens?: number; window?: number };
  /** The board is open: the core figures it shows are read too. */
  boardOpen: boolean;
  poll: Timer | null;
  motion: Timer | null;
  gatesAt: number;
  gatesBusy: boolean;
  gatesDue: boolean;
  /** When the last worker that a resting lead waits for was seen running. */
  busyAt: number;
  names: Map<string, string>;
  now: number;
} = {
  session: null, files: new Mirror(), id: '', interactive: false, look: { p: MOCHA, color: true, motion: true, mouse: true }, tick: 0,
  boardOpen: false, poll: null, motion: null, gatesAt: 0, gatesBusy: false, gatesDue: false, busyAt: 0, names: new Map(), now: 0,
};

/** Light or dark, colour, plain-ASCII marks and motion, from the environment. */
async function lookOf($: EngineInterface): Promise<Omit<Ui, 'tick'>> {
  // `$.env.get` takes a literal name: the host lists the variables a module reads.
  const [ATLAS_THEME, COLORFGBG, ATLAS_ASCII, NO_COLOR, ATLAS_REDUCED_MOTION, TERM, LC_ALL, LC_CTYPE, LANG] = await Promise.all([
    $.env.get('ATLAS_THEME'), $.env.get('COLORFGBG'), $.env.get('ATLAS_ASCII'), $.env.get('NO_COLOR'), $.env.get('ATLAS_REDUCED_MOTION'),
    $.env.get('TERM'), $.env.get('LC_ALL'), $.env.get('LC_CTYPE'), $.env.get('LANG'),
  ]);
  return { ...allowed({ ATLAS_ASCII, NO_COLOR, ATLAS_REDUCED_MOTION, TERM, LC_ALL, LC_CTYPE, LANG }), p: lightOf(ATLAS_THEME, COLORFGBG) ? LATTE : MOCHA, mouse: true };
}
const lightOf = (theme = '', fgbg = ''): boolean => (/^(latte|light|mocha|dark)$/i.test(theme) ? /^(latte|light)$/i.test(theme) : /;(7|15)$/.test(fgbg));

/** Start the picture of this session; the old one, if any, is dropped. `session` where the host still answers with the last one's id. */
export async function boot($: EngineInterface, cwd: string, interactive: boolean, session?: string): Promise<void> {
  stop();
  const [id, root, lead, worker, look, now] = await Promise.all([session ?? $.session.id(), rootOf($, cwd), $.env.get('ATLAS_LEAD_NAME'), $.env.get('ATLAS_WORKER_NAME'), lookOf($), $.clock.now()]);
  Object.assign(feed, { id, interactive, look, files: new Mirror(), names: new Map(), context: undefined, gatesAt: 0, gatesDue: false, now });
  feed.session = new Session({ root, session: id, lead: leadName(id, { ATLAS_LEAD_NAME: lead, ATLAS_WORKER_NAME: worker }), files: feed.files, plugin: $.plugin.root.replace(/\/+$/, ''), now: () => feed.now, context: () => feed.context });
  await refresh($);
}
async function rootOf($: EngineInterface, cwd: string): Promise<string> {
  const fs = { read: (p: string) => $.fs.read(p).catch(() => undefined), exists: (p: string) => $.fs.exists(p).catch(() => false) };
  return ((await boardRoot(fs, cwd, { ATLAS_PROJECT_ROOT: await $.env.get('ATLAS_PROJECT_ROOT') })) ?? cwd).replace(/(.)\/+$/, '$1');
}

/** The session, booted if a hot reload dropped it. Null where Atlas's panels are off or nobody looks. */
export async function here($: EngineInterface): Promise<Session | null> {
  feed.now = await $.clock.now();
  return feed.session;
}

export function stop(): void {
  feed.poll?.cancel();
  feed.motion?.cancel();
  feed.poll = feed.motion = null;
  feed.session = null;
}

/** Draw the card and the board again. */
export async function redraw($: EngineInterface): Promise<void> {
  await update($, frameState, (n) => (n + 1) % 1_000_000).catch(() => undefined);
}

/** The disk is read until the picture has every file it asks for: what one file names, the next round reads. */
async function readAll($: EngineInterface, session: Session): Promise<void> {
  for (let round = 0; round < 5; round++) {
    session.read();
    session.raw(feed.boardOpen);
    if (round > 0 && !feed.files.missing) return;
    await pull($, feed.files);
  }
}

const ENDED: Record<string, AgentIn['state']> = { completed: 'done', failed: 'failed', killed: 'failed' };
/** The host's own list says which in-process agents still run. */
async function readAgents($: EngineInterface, session: Session): Promise<void> {
  const listed = await $.agent.list().catch(() => undefined);
  if (!listed) return;
  const by = new Map(listed.map((a) => [a.id, a]));
  for (const id of feed.names.keys()) {
    const status = by.get(id)?.status;
    if (status !== undefined && ENDED[status] === undefined) continue;
    session.agent(id, { state: ENDED[status ?? 'completed']!, endedAt: feed.now });
    feed.names.delete(id);
  }
}

/** Read everything now, then keep reading for as long as something moves. */
export async function refresh($: EngineInterface): Promise<void> {
  const session = await here($);
  if (!session) return;
  if (feed.names.size) await readAgents($, session);
  await readAll($, session);
  if (session.agentsRunning) feed.busyAt = feed.now;
  else if (session.waiting && feed.now - feed.busyAt > WAKE_MS) session.end();
  if (feed.gatesDue || feed.gatesAt === 0) void gates($, session);
  keep($, session);
  await redraw($);
}
/** The timers run only while something moves, and in a session that somebody looks at. */
export function keep($: EngineInterface, session: Session): void {
  const moving = session.moving && feed.interactive && feed.session === session;
  if (moving && !feed.poll) feed.poll = $.clock.every(POLL_MS, () => void refresh($).catch(() => undefined));
  if (moving && !feed.motion && feed.look.motion) feed.motion = $.clock.every(SPIN_MS, () => {
    feed.tick += SPIN_MS;
    void redraw($);
  });
  if (moving) return;
  feed.poll?.cancel();
  feed.motion?.cancel();
  feed.poll = feed.motion = null;
}

async function gates($: EngineInterface, session: Session): Promise<void> {
  if (feed.gatesBusy || (feed.gatesAt > 0 && feed.now - feed.gatesAt < GATES_MS) || !(await $.fs.exists(`${session.root}/.atlas`).catch(() => false))) return;
  feed.gatesBusy = true;
  feed.gatesDue = false;
  feed.gatesAt = feed.now;
  try {
    const out = await $.process.run(['python3', `${$.plugin.root}/scripts/atlas_gates.py`, '--session', feed.id || '-', '--root', session.root, '--json']);
    if (out.exitCode === 0) session.gates(readGates(out.stdout));
  } catch {
    // the last reading stays; with none the card says no gate has run
  } finally {
    feed.gatesBusy = false;
  }
  await redraw($);
}
/** The turn is over: the gates are read again at once. */
export const gatesNow = (): void => {
  feed.gatesDue = true;
  feed.gatesAt = 0;
};
