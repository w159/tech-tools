// y1-live: the pulse, the 5 Hz idle breath, the one spinner, the close chips and the per-run tool count reach the live hooks module (register.ts).
// The real register() boots on a recording engine stub with a controllable clock and timers; the band and the pane are drawn through the
// registered ui.render hooks and the chips are pressed through their real Buttons.
import { describe, expect, test } from 'claude-code/testing';
import type { EngineInterface, On } from 'claude-code';
import { register, resetCore } from '../register';
import { memState } from '../test_helpers';
import { treeRows } from '../view/band/share';

type AnyNext = (input: unknown) => Promise<unknown>;
type AnyHandler = ($: EngineInterface, e: unknown, next: AnyNext) => Promise<unknown>;
const noopNext: AnyNext = async (input) => input;

function captureOn() {
  const handlers: { event: string; matcher: Record<string, unknown> | undefined; hook: AnyHandler }[] = [];
  const on = ((event: string, hookOrMatcher: unknown, maybeHook?: unknown) => {
    const matcher = maybeHook === undefined ? undefined : (hookOrMatcher as Record<string, unknown>);
    handlers.push({ event, matcher, hook: (maybeHook ?? hookOrMatcher) as AnyHandler });
    return { catch() {} };
  }) as unknown as On;
  const one = (event: string, key?: [string, unknown]): AnyHandler => {
    const found = handlers.find((h) => h.event === event && (key === undefined || h.matcher?.[key[0]] === key[1]));
    if (!found) throw new Error(`no ${event} handler`);
    return found.hook;
  };
  const all = (event: string): AnyHandler[] => handlers.filter((h) => h.event === event).map((h) => h.hook);
  return { on, one, all };
}

type Node = { kind: string; props: Record<string, any> };
const mk = (kind: string) => (props: Record<string, any>): Node => ({ kind, props });
const fakeEls = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input'), Svg: mk('Svg') };
const kidsOf = (n: Node): Node[] => {
  const c = n.props.children;
  return (Array.isArray(c) ? c : c == null ? [] : [c]).filter((x: unknown): x is Node => typeof x === 'object' && x !== null);
};
const walk = (n: Node): Node[] => [n, ...kidsOf(n).flatMap(walk)];
const textOf = (n: Node): string => (n.kind === 'Text' ? String(n.props.children ?? '') : kidsOf(n).map(textOf).join(''));
const settle = async (): Promise<void> => { for (let i = 0; i < 2000; i++) await Promise.resolve(); };

const ROOT = '/tmp/y1-live';
const RUN = `${ROOT}/.atlas/.run`;
const START = 1_910_000_000_000;

let bootNo = 0;
type Timer = { ms: number; fn: () => void; next: number; live: boolean };

function stubEngine() {
  const files: Record<string, string> = { [`${ROOT}/.git`]: '', [`${RUN}/todos.json`]: '{"items":[]}' };
  const clock = { now: START + bootNo++ * 7_200_000 }; // each boot a new session two hours on: the run clock lives in the module
  const timers: Timer[] = [];
  const panes: { id: string; isPlaced: boolean; isShown: boolean }[] = [];
  const rec = { closes: [] as { id: string }[], opens: [] as unknown[], tickWrites: 0, toasts: [] as string[] };
  const state = memState();
  const rawSet = state.set.bind(state);
  (state as { set: unknown }).set = async (ref: { key: string }, ...rest: unknown[]) => {
    if (ref.key === 'spinnerTick') rec.tickWrites++;
    return (rawSet as (...a: unknown[]) => Promise<unknown>)(ref, ...rest);
  };
  const $ = {
    plugin: { name: 'atlas', root: '/plugins/atlas' },
    env: { get: async () => undefined },
    clock: {
      now: async () => clock.now,
      every: (ms: number, fn: () => void) => { const t: Timer = { ms, fn, next: clock.now + ms, live: true }; timers.push(t); return { cancel() { t.live = false; } }; },
      after: () => ({ cancel() {} }),
      sleep: async () => {},
    },
    session: { id: async () => 'sess-y1' },
    process: { run: async (argv: string[]) => {
      if (argv[0] === 'mv') { files[argv[3]!] = files[argv[2]!]!; delete files[argv[2]!]; }
      return { exitCode: 0, stdout: 'main', stderr: '' };
    } },
    fs: {
      read: async (p: string) => { if (p in files) return files[p]; throw new Error('missing'); },
      stat: async (p: string) => { if (!(p in files)) throw new Error('missing'); return { size: files[p]!.length, mtimeMs: 1 }; },
      exists: async (p: string) => p in files || Object.keys(files).some((f) => f.startsWith(`${p}/`)),
      write: async (p: string, t: string) => { files[p] = t; },
      list: async (dir: string) => [...new Set(Object.keys(files).filter((p) => p.startsWith(`${dir}/`)).map((p) => p.slice(dir.length + 1).split('/')[0]!))].map((name) => ({ name })),
    },
    agent: { list: async () => [] },
    state,
    audio: { play: async () => {} },
    ui: {
      panes: () => panes,
      log: () => {}, invalidate: () => {}, status: () => {}, resolve: () => fakeEls,
      open: async (o: unknown) => { rec.opens.push(o); return { isPlaced: true as const }; },
      close: async (a: { id: string }) => { rec.closes.push(a); },
      toast: (t: string) => { rec.toasts.push(t); },
    },
    command: { register: async (spec: { name: string }) => ({ command: spec.name }) },
  };
  /** Advance the clock 50 ms at a time, firing every due `every` timer (settled) in order; `after` runs behind each step (the host's redraw). */
  const advance = async (ms: number, after?: () => Promise<void>): Promise<void> => {
    for (let t = 0; t < ms; t += 50) {
      clock.now += 50;
      for (const timer of timers) {
        if (!timer.live || timer.next > clock.now) continue;
        timer.next += timer.ms;
        timer.fn();
        await settle();
      }
      if (after) await after();
    }
  };
  return { $: $ as unknown as EngineInterface, clock, rec, advance, files, panes };
}

async function boot(files?: Record<string, string>) {
  const s = stubEngine();
  if (files) Object.assign(s.files, files);
  const cap = captureOn();
  resetCore();
  await register(cap.on, {});
  // The run clock, its hold and the armed prompt live in register.ts module scope and only session.end resets them: an earlier file
  // (wire-expert) leaves a run open at a later clock, so end that session first, as the host does before a new one.
  await cap.one('session.end')(s.$, { reason: 'other' }, noopNext);
  await cap.one('session.start')(s.$, { cwd: ROOT, surface: 'terminal', isInteractive: true }, noopNext);
  await settle();
  const props = { working: false };
  const band = async (columns = 150, fullscreen = false, maxRows = 14, rows?: number): Promise<Node> =>
    (await cap.one('ui.render', ['component', 'AbovePrompt'])(s.$, { surface: 'terminal', viewport: { isFullscreen: fullscreen, columns, ...(rows !== undefined ? { rows } : {}) }, props: { hasSurvey: false, bodyColumns: columns, maxRows, isWorking: props.working } }, async () => fakeEls.Box({ children: [] }))) as Node;
  /** D5: the band as the desktop app asks it. */
  const desk = async (): Promise<Node> =>
    (await cap.one('ui.render', ['component', 'AbovePrompt'])(s.$, { surface: 'desktop', props: { hasSurvey: false, bodyColumns: 120, maxRows: 14, isWorking: props.working } }, async () => fakeEls.Box({ children: [] }))) as Node;
  /** The band's settled rows, as the host hands them to AbovePromptList (C1). */
  const list = (rows: { plugin: string; tree: unknown }[]) => cap.one('ui.render', ['component', 'AbovePromptList'])(s.$, { surface: 'terminal', props: { rows, hasSurvey: false, isCollapsed: false, isWorking: props.working, maxRows: 24 } }, noopNext);
  const pane = async (columns = 56): Promise<Node> =>
    (await cap.one('ui.render', ['component', 'Pane'])(s.$, { surface: 'terminal', requestId: 'atlas', props: { bodyColumns: columns, scroll: { bodyRows: 40 } } }, noopNext)) as Node;
  const measure = (e: unknown) => cap.one('session.measure')(s.$, e, noopNext);
  const tool = async (n = 1) => { for (let i = 0; i < n; i++) for (const h of cap.all('tool.call')) await h(s.$, { tool: 'Bash' }, noopNext); };
  /** Let the boot run finish and rest until the band reads idle. */
  const rest = async (): Promise<void> => { await s.advance(20_000, async () => { await band(); }); };
  return { ...s, cap, props, band, desk, list, pane, measure, tool, rest };
}
const press = async (n: Node): Promise<void> => { n.props.onPress(); await settle(); };
const button = (tree: Node, key: string, text?: string): Node => {
  const found = walk(tree).find((n) => n.kind === 'Button' && n.props.key === key && (text === undefined || textOf(n).includes(text)));
  if (!found) throw new Error(`no Button ${key}${text ? ` with ${text}` : ''}`);
  return found;
};

const HIST = `${RUN}/history.json`;

describe('D1/D2 (round 6): the band row carries the live cells; the expand chip opens the health columns under it', () => {
  const hasColumns = (t: string): boolean => /run › +│ +gates › +│ +events › +│ +hooks ›/.test(t); // H4 (round 9): each label is the chip that opens its view
  test('at 110 columns, idle, the band row itself says gates, the tool spark and rate, hook and ctx, then the one expand chip; no strip above it', async () => {
    const b = await boot();
    await b.rest();
    const t = textOf(await b.band(110));
    expect(t).not.toContain('▸ details'); // the narrow strip is gone
    expect(t).toMatch(/◆ ATLAS +◌ idle .*(gates armed|\d not read) › .*│ (events )? *\d+\/min [▁-█]{1,12} +│ hook( +\d+ calls?| +\d+ armed| p(50|95) +\d+ ms) +▾ health/); // J1 (round 10): the calls before the first timed one, never `none yet` once a hook ran // F5/F7 (round 7): ctx is shed first at 110, hook says none yet before its first sample; G6 (round 8): value then spark
  });

  test('the expand chip opens the columns under the band (F7, round 7: the row keeps its cells, only the chip turns `▴`); `▴ health` collapses them', async () => {
    const b = await boot();
    await b.rest();
    await press(button(await b.band(110), 'band:health', 'health'));
    const open = textOf(await b.band(110));
    expect(hasColumns(open)).toBe(true);
    expect(open.indexOf('ATLAS')).toBeLessThan(open.indexOf('run ›')); // the columns sit under the band row
    expect(open).toMatch(/▴ health/);
    expect(open).not.toMatch(/status ›|channel ›/); // no navigation chips come and go
    const before = textOf(await b.band(110));
    expect(before.slice(0, before.indexOf('▴'))).toMatch(/events +\d+\/min [▁-█]{1,12}/); // the row keeps its figures
    await press(button(await b.band(110), 'band:health', 'health'));
    const closed = textOf(await b.band(110));
    expect(hasColumns(closed)).toBe(false);
    expect(closed).toContain('▾ health');
  });

  test('the columns open beside a placed pane too, and the gates chip opens the pane on its view', async () => {
    const b = await boot();
    await b.rest();
    b.panes.push({ id: 'atlas', isPlaced: true, isShown: true });
    await b.advance(3000, async () => { await b.band(150); });
    await press(button(await b.band(150), 'band:health', 'health'));
    const open = await b.band(150);
    expect(hasColumns(textOf(open))).toBe(true);
    await press(button(open, 'band:gates#0'));
    expect(b.rec.opens.length).toBeGreaterThan(0);
    b.panes.length = 0;
  });

  test('H5 (round 9): while the lead works alone there is no lane row under the band: the open columns stay and the band row keeps its figures', async () => {
    const b = await boot();
    await b.rest();
    await press(button(await b.band(110), 'band:health', 'health'));
    b.props.working = true;
    await b.cap.one('prompt.submit')(b.$, { text: 'go', origin: { kind: 'user' } }, noopNext);
    await b.advance(400, async () => { await b.band(110); });
    const t = textOf(await b.band(110));
    expect(hasColumns(t)).toBe(true);
    expect(t).not.toMatch(/lead +[◐◓◑◒]/);
    expect(t).toMatch(/\d+\/min [▁-█]{1,12}/);
    b.props.working = false;
  });
});

describe('D5 (round 6): the desktop app draws the band', () => {
  const svgOf = (t: Node): Node | undefined => walk(t).find((n) => n.kind === 'Svg');
  test('collapsed: the pill, the state and the live figures as plain text (no block glyphs), and a `More` button', async () => {
    const b = await boot();
    await b.rest();
    const t = await b.desk();
    const text = textOf(t);
    expect(text).toMatch(/◆ ATLAS/);
    expect(text).toMatch(/idle · (\d+ gates armed|\d+ not read) · events \d+\/min · hook (\d+ calls?|\d+ armed|p(50|95) \d+ ms)/); // the harness has no gate script: an unread source is said (F4, round 7)
    expect(text).not.toMatch(/[▁-█━▰▱]/); // the desktop's proportional font breaks these
    expect(button(t, 'desk:more')).toBeDefined();
    expect(svgOf(t)).toBeUndefined();
    expect(walk(t).some((n) => n.kind === 'Button' && /board/i.test(String(n.props.label ?? '')))).toBe(false); // no Board
  });
  test('expanded: view toggles (the active one primary) and `Less`, then the health columns as an Svg with an alt; the toggles switch the view', async () => {
    const b = await boot();
    await b.rest();
    await press(button(await b.desk(), 'desk:more'));
    const t = await b.desk();
    const toggles = walk(t).filter((n) => n.kind === 'Button' && String(n.props.key).startsWith('desk:view:'));
    expect(toggles.map((n) => n.props.label)).toEqual(['status', 'health', 'gates']);
    expect(toggles.filter((n) => n.props.variant === 'primary').map((n) => n.props.label)).toEqual(['health']);
    expect(button(t, 'desk:less')).toBeDefined();
    const svg = svgOf(t)!;
    expect(svg.props.source).toMatch(/^<svg [^>]*viewBox="0 0 \d+ \d+"/);
    for (const label of ['run', 'gates', 'events', 'hooks']) expect(svg.props.source).toContain(`>${label}</text>`); // the terminal's columns, in its order
    expect(svg.props.source).not.toContain('>context</text>'); // G4 (round 8): no context column before the host reports a reading
    expect(svg.props.alt).toMatch(/^run no run yet .*gates .*events .*hooks /);
    await press(button(t, 'desk:view:gates'));
    const g = await b.desk();
    expect(walk(g).filter((n) => n.kind === 'Button' && n.props.variant === 'primary').map((n) => n.props.label)).toEqual(['gates']);
    await press(button(g, 'desk:less'));
    expect(svgOf(await b.desk())).toBeUndefined();
  });
  test('the terminal band is unchanged by a desktop render', async () => {
    const b = await boot();
    await b.rest();
    const before = textOf(await b.band(110));
    await b.desk();
    expect(textOf(await b.band(110))).toBe(before);
  });
});

describe('C1 (round 6): another plugin shares the band', () => {
  // Ponytail's details row as the host settles it: a column of its button row, a rule and three-row metric columns (5 rows).
  const other = fakeEls.Box({ flexDirection: 'column', children: [
    fakeEls.Box({ flexDirection: 'row', children: [fakeEls.Button({ key: 'full', label: 'full' }), fakeEls.Button({ key: 'details', label: 'Compact' })] }),
    fakeEls.Box({ flexDirection: 'column', children: [fakeEls.Text({ children: '─'.repeat(100) }), fakeEls.Box({ flexDirection: 'row', children: [0, 1, 2].map((i) => fakeEls.Box({ key: `c${i}`, flexDirection: 'column', children: [fakeEls.Text({ children: 'cost' }), fakeEls.Text({ children: '$0.00' }), fakeEls.Text({ children: '' })] })) })] }),
  ] });
  // A 24-row terminal: the band's window is half the rows less the prompt's five, 7 rows for every plugin's rows together.
  const WINDOW_24 = 7;

  test('the measure: a five-row details row reads 5, a one-row bar 1, Atlas\'s own row is left out', () => {
    expect(treeRows(other)).toBe(5);
    expect(treeRows(fakeEls.Box({ flexDirection: 'row', children: [fakeEls.Button({ key: 'a', label: 'a' }), fakeEls.Text({ children: '$0.00' })] }))).toBe(1);
    // the settled form the host hands AbovePromptList keeps `children` beside `props`
    const settledTree = { type: 'Box', props: { flexDirection: 'column' }, children: [{ type: 'Box', props: { flexDirection: 'row' }, children: [{ type: 'Button', props: { key: 'x', label: 'x' } }] }, { type: 'Box', props: { flexDirection: 'column' }, children: [{ type: 'Text', props: {}, children: ['─'] }, { type: 'Box', props: { flexDirection: 'row' }, children: [{ type: 'Box', props: { flexDirection: 'column' }, children: [{ type: 'Text', props: {}, children: ['cost'] }, { type: 'Text', props: {}, children: ['$0'] }, { type: 'Text', props: {}, children: [''] }] }] }] }] };
    expect(treeRows(settledTree)).toBe(5);
  });

  test('at 110 columns in 24 rows the open health columns yield: Atlas keeps its band row and the other row shows whole', async () => {
    const b = await boot();
    await b.rest();
    await press(button(await b.band(110, false, 24, 24), 'band:health', 'health'));
    const alone = await b.band(110, false, 24, 24);
    expect(textOf(alone)).toMatch(/run › +│ +gates ›/); // alone, Atlas draws its health columns under the band
    expect(treeRows(alone) + treeRows(other)).toBeGreaterThan(WINDOW_24); // and the stack is cut: Ponytail's figures fall under `n more`
    await b.list([{ plugin: 'atlas', tree: alone }, { plugin: 'ponytail', tree: other }]);
    await b.advance(100); // the one repaint the list asks for
    const shared = await b.band(110, false, 24, 24);
    const t = textOf(shared);
    expect(t).toContain('ATLAS'); // the band row stays
    expect(t).not.toMatch(/run › +│ +gates ›/);
    expect(t).toMatch(/\d+\/min [▁-█]{1,12} +│ hook/); // with no columns under it the row keeps its own figures
    expect(treeRows(shared)).toBeGreaterThanOrEqual(1);
    expect(treeRows(shared) + treeRows(other)).toBeLessThanOrEqual(WINDOW_24);
    await b.list([{ plugin: 'atlas', tree: shared }]); // the other plugin went: the columns come back
    await b.advance(100);
    expect(textOf(await b.band(110, false, 24, 24))).toMatch(/run › +│ +gates ›/);
  });
});

describe('y1-live: the history file (Y1a)', () => {
  test('a run end writes history.json under .atlas/.run (temp then mv) and a second boot shows it as prev', async () => {
    const b = await boot();
    await b.rest();
    b.props.working = true;
    await b.cap.one('prompt.submit')(b.$, { text: 'go', origin: { kind: 'user' } }, noopNext);
    await b.advance(400, async () => { await b.band(); });
    await b.tool(2);
    await b.cap.one('classic.Stop')(b.$, { stop_hook_active: false }, async (e) => e);
    b.props.working = false;
    await b.advance(4000, async () => { await b.band(); });
    const text = b.files[HIST];
    expect(text).toBeDefined();
    expect(Object.keys(b.files)).not.toContain(`${HIST}.tmp`);
    const doc = JSON.parse(text!) as { v: number; runs: { secs: number; ok: boolean }[] };
    expect(doc.v).toBe(1);
    expect(doc.runs.length).toBeGreaterThanOrEqual(1);
    // the next session starts from that file
    const c = await boot({ [HIST]: text! });
    await c.rest();
    await press(button(await c.band(110), 'band:health', 'health'));
    const cols = textOf(await c.band(110));
    expect(cols).toMatch(/[✓✗] \d+:\d\d .*last run, earlier session/); // D2 (round 6), H8 (round 9): the run column says the earlier session's last run
  });

  test('a corrupt history file reads as an empty history: the band says idle, not a placeholder', async () => {
    const corrupt = await boot({ [HIST]: '{"runs": [' });
    await corrupt.rest();
    const t = textOf(await corrupt.band(110));
    expect(t).toContain('◌ idle');
    expect(t).not.toContain('no runs yet');
  });
});
