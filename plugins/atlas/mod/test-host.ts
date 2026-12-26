// A Claude Code made of plain objects for the host tests: `register` runs for real, files and clock are in memory, and a
// press on a drawn button does what the person's click does.
import type { EngineInterface, On, PluginOptions } from 'claude-code';
import { register } from './register';
import { feed, stop } from './host/feed';
import { resetUsageForTest } from './host/usage';

type Next = (input?: unknown) => unknown;
type Handler = ($: EngineInterface, e: any, next: Next) => any;
interface Node { type: string; props: Record<string, any> }
interface Timer { ms: number; fn: () => void; every: boolean; dead: boolean }

export const ROOT = '/work/shop';
export const RUN = `${ROOT}/.atlas/.run`;
export const SID = 'abcdef12-0000';
export const LEAD = 'lead-abcdef';

/** Text of a drawn tree, one string per row of its outer column. */
const textOf = (n: unknown): string => {
  if (typeof n === 'string') return n;
  if (Array.isArray(n)) return n.map(textOf).join('');
  const node = n as Node | undefined;
  return node?.props ? textOf(node.props.children ?? node.props.text ?? '') : '';
};
export const rowsText = (n: unknown): string[] => [(n as Node | undefined)?.props?.children ?? []].flat().map(textOf);
const buttonsOf = (n: unknown): Node[] => {
  if (Array.isArray(n)) return n.flatMap(buttonsOf);
  const node = n as Node | undefined;
  return node?.props ? [...(node.type === 'Button' ? [node] : []), ...buttonsOf(node.props.children)] : [];
};
export const find = (n: unknown, type: string): Node[] => {
  if (Array.isArray(n)) return n.flatMap((k) => find(k, type));
  const node = n as Node | undefined;
  return node?.props ? [...(node.type === type ? [node] : []), ...find(node.props.children, type)] : [];
};

export async function lab(o: { env?: Record<string, string>; files?: Record<string, string>; options?: PluginOptions; interactive?: boolean; /** What atlas_rounds.py answers to a verb. */ loop?: (verb: string, args: string[]) => unknown } = {}) {
  stop();
  resetUsageForTest();
  const files = new Map(Object.entries({ [`${ROOT}/.atlas/.run/x`]: '', [`${ROOT}/.git/HEAD`]: 'ref: refs/heads/main\n', ...o.files }));
  const env: Record<string, string> = { ATLAS_HOME: '/home/a', HOME: '/home/u', ...o.env };
  const cells = new Map<string, { value: unknown; version: number }>();
  const timers: Timer[] = [];
  const clock = { t: 1_800_000_000_000 };
  const seen = { toasts: [] as string[], opened: [] as any[], closed: [] as any[], suggested: [] as string[], played: [] as string[], runs: [] as string[][], commands: [] as string[], sent: [] as { text: string; consent?: string }[], aborted: [] as string[], redraws: 0 };
  let agents: { id: string; status: string }[] = [];
  let gates = '';
  const timer = (every: boolean) => (ms: number, fn: () => void) => {
    const t: Timer = { ms, fn, every, dead: false };
    timers.push(t);
    return { cancel: () => void (t.dead = true) };
  };
  const stat = (p: string) => (files.has(p) ? { size: files.get(p)!.length, mtimeMs: [...files.get(p)!].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 1e9, 7) } : undefined);
  const el = (type: string) => (props: Record<string, unknown>) => ({ type, props });
  const $ = {
    plugin: { name: 'atlas', root: '/plugins/atlas' },
    env: { get: async (n: string) => env[n] },
    clock: { now: async () => clock.t, every: timer(true), after: timer(false) },
    session: { id: async () => SID, cwd: async () => ROOT },
    agent: { list: async () => agents },
    audio: { play: async (a: { asset: string }) => void seen.played.push(a.asset) },
    prompt: { suggest: async (s: { text: string }) => void seen.suggested.push(s.text), submit: async (s: { text: string; consent?: string }) => (seen.sent.push(s), { text: s.text }) },
    turn: { abort: async (a: { turnId: string }) => void seen.aborted.push(a.turnId) },
    process: { run: async (argv: string[]) => (seen.runs.push(argv), { exitCode: 0, stdout: argv[1]!.endsWith('atlas_gates.py') ? gates : argv[1]!.endsWith('atlas_rounds.py') ? JSON.stringify(o.loop?.(argv[2]!, argv.slice(7)) ?? {}) : '', stderr: '' }) },
    command: { register: async (c: { name: string }) => void seen.commands.push(c.name) },
    state: {
      get: async (r: { key: string }) => cells.get(r.key) ?? { value: undefined, version: 0 },
      set: async (r: { key: string }, value: unknown) => {
        if (r.key === 'frame') seen.redraws++;
        cells.set(r.key, { value, version: (cells.get(r.key)?.version ?? 0) + 1 });
        return { isSet: true, version: 1 };
      },
    },
    fs: {
      read: async (p: string, at?: { offset: number; length: number }) => {
        if (!files.has(p)) throw new Error('no such file');
        return at ? files.get(p)!.slice(at.offset, at.offset + at.length) : files.get(p)!;
      },
      stat: async (p: string) => stat(p) ?? Promise.reject(new Error('no such file')),
      exists: async (p: string) => files.has(p) || [...files.keys()].some((k) => k.startsWith(`${p}/`)),
      list: async (p: string) => [...new Set([...files.keys()].filter((k) => k.startsWith(`${p}/`)).map((k) => k.slice(p.length + 1).split('/')[0]!))].map((name) => ({ name })),
      write: async (p: string, text: string) => void files.set(p, text),
    },
    ui: {
      log: () => undefined,
      toast: (t: string) => void seen.toasts.push(t),
      open: async (a: unknown) => (seen.opened.push(a), { isPlaced: true }),
      close: async (a: unknown) => void seen.closed.push(a),
      resolve: () => ({ Box: el('Box'), Text: el('Text'), Button: el('Button'), Markdown: el('Markdown') }),
    },
  } as unknown as EngineInterface;

  const hooks = new Map<string, Handler>();
  const twice: string[] = [];
  const on = ((event: string, match: any, handler?: Handler) => {
    const key = handler ? `${event}|${match.component ?? match.command ?? match.requestId ?? ''}` : event;
    if (hooks.has(key)) twice.push(key);
    hooks.set(key, handler ?? match);
    return { catch: () => undefined };
  }) as unknown as On;
  await register(on, o.options ?? {});

  const fire = async (key: string, e: any = {}, next: Next = (x) => x): Promise<any> => {
    const out = hooks.get(key)!($, e, next);
    const value = await out;
    await settle();
    if (key === 'session.end') cells.clear(); // the host wipes a session's state with the session
    return value;
  };
  /** Let what a hook left running come to rest. */
  const settle = async (): Promise<void> => {
    for (let i = 0; i < 60; i++) await Promise.resolve();
  };
  const PASSED = { passed: true };
  const card = (props: Record<string, unknown> = {}, e: Record<string, unknown> = {}): Promise<any> => fire('ui.render|AbovePrompt', { surface: 'terminal', viewport: { columns: 120, rows: 40 }, props: { hasSurvey: false, isCollapsed: false, bodyColumns: 118, maxRows: 20, ...props }, ...e }, () => PASSED);
  const board = (scroll = { bodyRows: 22 }): Promise<any> => fire('ui.render|Pane', { requestId: 'atlas', surface: 'terminal', props: { bodyColumns: 62, scroll, placement: 'side' } }, () => PASSED);
  const press = async (tree: unknown, label: string): Promise<void> => {
    const hit = buttonsOf(tree).find((b) => textOf(b).trim() === label);
    if (!hit) throw new Error(`no ${label} among: ${buttonsOf(tree).map((b) => textOf(b).trim()).join(' | ')}`);
    hit.props.onPress();
    await settle();
  };
  /** Time passes; the timers that are due run. */
  const wait = async (ms: number): Promise<void> => {
    for (const end = clock.t + ms; clock.t < end; ) {
      clock.t += Math.min(1000, end - clock.t);
      for (const t of timers.filter((x) => !x.dead && x.every && x.ms <= 1000)) t.fn();
      await settle();
    }
  };
  const prompt = async (text: string): Promise<any> => {
    const sent = await fire('prompt.submit', { text, origin: { kind: 'composer' } });
    await fire('turn.start', { text, turnId: 't1' });
    return sent;
  };
  const answer = async (text: string, stopAnswer: unknown = undefined): Promise<any> => {
    const out = await fire('classic.Stop', {}, () => stopAnswer);
    await fire('turn.complete', { reason: 'answer', answer: text, usage: {} });
    return out;
  };
  await fire('session.start', { cwd: ROOT, isInteractive: o.interactive !== false, surface: 'terminal' });
  return {
    fire, card, board, press, prompt, answer, wait, settle, files, clock, seen, twice, env, PASSED,
    text: async (props?: Record<string, unknown>) => rowsText(await card(props)).join('\n'),
    running: () => timers.filter((t) => t.every && !t.dead).length,
    after: async () => { for (const t of timers.filter((x) => !x.every && !x.dead)) { t.dead = true; t.fn(); } await settle(); },
    agents: (list: { id: string; status: string }[]) => void (agents = list),
    gates: (json: unknown) => void (gates = JSON.stringify(json)),
    feed,
  };
}
