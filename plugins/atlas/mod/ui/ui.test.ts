// The shared panels: every state at every size keeps its width and its height, says the truth, and hides nothing by accident.
import { describe, expect, test } from 'claude-code/testing';
import { textWidth } from './width';
import { CONDITIONS } from './conditions';
import { actionAt, paint, to256 } from './ansi';
import { board, TABS } from './board';
import { card, FOLD, OPEN } from './card';
import { LATTE, type Line, MOCHA, type Ui } from './line';
import { allowed } from './marks';
import { planRows, type Raw, viewOf } from './model';
import { NOW, SAMPLES } from './samples';
import { denialOf, errorOf, goalOf, headerPhase, isCheck, isCode, ledgerOf, phaseFrom, proofOf, questionOf, runsOf, sentBackOf } from './sources';
import { ago, amount, clock, plain, sentence } from './words';

const ui = (o: Partial<Ui> = {}): Ui => ({ p: MOCHA, color: true, motion: true, mouse: true, tick: 1200, ...o });
const words = (lines: readonly Line[]): string => lines.map((l) => l.map((r) => r.t).join('')).join('\n');
const width = (l: Line): number => l.reduce((n, r) => n + textWidth(r.t), 0);
const acts = (lines: readonly Line[]): string[] => [...new Set(lines.flatMap((l) => l.flatMap((r) => (r.act ? [r.act] : []))))];
const at = (raw: Partial<Raw>): Raw => ({ ...SAMPLES.fresh!, ...raw });
const draw = (raw: Raw, cols = 120, rows = 12, o: Partial<Ui> = {}): string => words(card(viewOf(raw), { cols, rows }, ui(o)));

const WIDTHS = [16, 24, 32, 40, 58, 72, 80, 99, 100, 120, 160, 220];
const looks: Partial<Ui>[] = [{}, { p: LATTE }, { color: false, motion: false }, { mouse: false }];

describe('every state fits every screen', () => {
  for (const [name, raw] of Object.entries(SAMPLES)) {
    test(name, () => {
      for (const look of looks) for (const cols of WIDTHS) {
        for (const rows of [1, 2, 3, 4, 6, 9, 12]) {
          const lines = card(viewOf(raw), { cols, rows }, ui(look));
          expect(lines.length).toBeGreaterThan(0);
          expect(lines.length).toBeLessThanOrEqual(rows);
          for (const l of lines) expect(width(l)).toBe(cols);
        }
        for (const tab of TABS) {
          const b = board(viewOf(raw), { cols, rows: 20, tab, scroll: 0, close: true, fill: true }, ui(look));
          expect(b.lines).toHaveLength(20);
          for (const l of b.lines) expect(width(l)).toBe(cols);
        }
      }
    });
  }
});

describe('what the card says', () => {
  test('at rest it shows the last run, the quality trend and the limits, never an empty box', () => {
    const text = draw(SAMPLES.idle!);
    for (const part of ['Ready', 'shop-api', 'accepted in 4:12, 12m ago', '100 of 100', '5h 42%', 'all clear']) expect(text).toContain(part);
    expect(draw(SAMPLES.fresh!)).toContain('Say what you want built or fixed');
  });
  test('while it works the person reads their own request, the step, the tool and the clock', () => {
    const text = draw(SAMPLES.working!);
    for (const part of ['Order totals are off by a cent', 'working 1:42', 'Round once, on the order total', 'Editing cart.py', '14 tool calls', '2 files changed', 'failing, fix under way']) expect(text).toContain(part);
    expect(text).not.toContain('[implement]');
  });
  test('a failing check before the fix is not called a failure', () => {
    expect(draw(at({ working: true, startedAt: NOW - 9000, phase: 'test', phaseHeld: true, proof: { state: 'red' } }))).toContain('fails first, as it should');
  });
  test('a passing run from before the last code change is not called passing', () => {
    const text = draw(at({ startedAt: NOW - 9000, endedAt: NOW, toolCount: 3, files: 1, proof: { state: 'stale' } }));
    expect(text).toContain('code changed since');
    expect(text).not.toContain('passing');
  });
  test('a phase without a ledger is never ticked off', () => {
    const raw = { ...SAMPLES.working!, phaseHeld: false };
    expect(words(card(viewOf(raw), { cols: 120, rows: 12 }, ui()).slice(2, 3))).not.toContain('✓');
    expect(words(card(viewOf(SAMPLES.working!), { cols: 120, rows: 12 }, ui()).slice(2, 3))).toContain('✓ research');
  });
  test('a refused Stop names each open check and its fix', () => {
    const text = draw(SAMPLES.blocked!);
    for (const part of ['Not finished: 2 checks still open', 'The docs do not mention this change', "Add this run's change to", 'Plan steps are still open']) expect(text).toContain(part);
  });
  test('a turn that ends with open steps is paused, not done', () => {
    expect(viewOf({ ...SAMPLES.working!, working: false, endedAt: NOW }).status).toBe('stopped');
    expect(viewOf({ ...SAMPLES.working!, working: false, endedAt: NOW }).headline).toBe('Paused with 4 steps left');
    expect(viewOf(SAMPLES.done!).headline).toBe('Finished all 6 steps');
  });
  test('an error or a question that the title cuts is written out below it', () => {
    expect(draw(SAMPLES.failed!, 60).replace(/\s+/g, ' ')).toContain('529 overloaded. Send the message again to go on');
    expect(draw(SAMPLES.waiting!, 60)).toContain('Should refunds round the same way as orders?');
  });
  test('one agent working alone leaves no empty team area, and a team shows who does what', () => {
    expect(draw(SAMPLES.working!)).not.toMatch(/agent|team/i);
    const text = draw(SAMPLES.team!);
    for (const part of ['implementer-1', 'Editing cart.py', '12 calls']) expect(text).toContain(part);
  });
  test('the card and the board agree', () => {
    for (const raw of Object.values(SAMPLES)) {
      const v = viewOf(raw);
      const b = words(board(v, { cols: 120, rows: 40, tab: 'overview', scroll: 0 }, ui()).lines);
      expect(b).toContain(v.headline.slice(0, 40));
      if (v.plan.length) expect(b).toContain(`${v.planDone} of ${v.plan.length}`);
    }
  });
});

describe('clicks', () => {
  test('every chip leads somewhere, and nothing looks like a button where the pointer does not work', () => {
    const lines = card(viewOf(SAMPLES.team!), { cols: 120, rows: 12 }, ui());
    expect(acts(lines)).toEqual(expect.arrayContaining([FOLD, OPEN, 'open:plan', 'open:agents', 'open:checks']));
    for (const act of acts(lines)) expect(act === FOLD || TABS.some((t) => act === `open:${t}`)).toBe(true);
    const still = card(viewOf(SAMPLES.team!), { cols: 120, rows: 12 }, ui({ mouse: false }));
    expect(acts(still)).toEqual([]);
    expect(words(still)).not.toMatch(/Details|Less/);
  });
  test('the cell under the pointer names its action, and the one under it lights up', () => {
    const lines = card(viewOf(SAMPLES.idle!), { cols: 120, rows: 12 }, ui());
    const x = words([lines[1]!]).indexOf('Details') + 1;
    expect(actionAt(lines[1], x, textWidth)).toBe(OPEN);
    expect(actionAt(lines[1], 0, textWidth)).toBe(null);
    const hot = card(viewOf(SAMPLES.idle!), { cols: 120, rows: 12 }, ui({ hover: OPEN }));
    expect(hot[1]!.find((r) => r.act === OPEN)!.bg).toBe('hover');
  });
  test('folded it is one title line with the way back', () => {
    const lines = card(viewOf(SAMPLES.working!), { cols: 120, rows: 12, folded: true }, ui());
    expect(lines).toHaveLength(2);
    expect(words(lines)).toContain('More');
    expect(words(lines)).toContain('2/6');
  });
  test('a long tab scrolls and says how much is left', () => {
    const v = viewOf(SAMPLES.long!);
    const first = board(v, { cols: 80, rows: 14, tab: 'plan', scroll: 0 }, ui());
    expect(words(first.lines)).toMatch(/\d+ more lines below/);
    const last = board(v, { cols: 80, rows: 14, tab: 'plan', scroll: 999 }, ui());
    expect(last.below).toBe(0);
    expect(words(last.lines)).toContain('audit log');
  });
});

describe('colour', () => {
  test('NO_COLOR paints no colour, and a still screen does not move', () => {
    const view = viewOf(SAMPLES.team!);
    const plainUi = ui({ color: false, motion: false });
    const row = (tick: number, u: Ui) => card(view, { cols: 120, rows: 12 }, { ...u, tick }).map((l) => paint(l, u)).join('\n');
    expect(row(0, plainUi)).not.toMatch(/\x1b\[[\d;]*[34]8;/);
    expect(row(0, plainUi)).toBe(row(5000, plainUi));
    expect(row(0, ui({ motion: false }))).toBe(row(5000, ui({ motion: false })));
    expect(row(0, ui())).not.toBe(row(5000, ui()));
  });
  test('text keeps a readable contrast on its background in both palettes', () => {
    const lum = (h: string) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)).reduce((n, c, i) => n + c * [0.2126, 0.7152, 0.0722][i]!, 0);
    const ratio = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x! + 0.05) / (y! + 0.05); };
    for (const [p, back] of [[MOCHA, '#1e1e2e'], [LATTE, '#ffffff']] as const) {
      for (const tone of ['text', 'sub', 'accent', 'ok', 'warn', 'bad', 'info'] as const) expect(ratio(p[tone], back)).toBeGreaterThan(3.9);
      expect(ratio(p.faint, back)).toBeGreaterThan(3.4);
      expect(ratio(p.accent, p.chip)).toBeGreaterThan(3.9);
      expect(ratio(p.ink, p.accent)).toBeGreaterThan(4.5);
    }
  });
  test('ATLAS_ASCII draws every state with keys on a keyboard, in the same cells', () => {
    for (const raw of Object.values(SAMPLES)) for (const l of card(viewOf(raw), { cols: 100, rows: 12 }, ui())) {
      const row = paint(l, ui({ ascii: true, color: false })).replace(/\x1b\[[\d;]*m/g, '');
      expect(row).toMatch(/^[\x20-\x7e]*$/);
      expect(row).toHaveLength(100);
    }
    expect(allowed({ ATLAS_ASCII: '1' }).ascii).toBe(true);
    expect(allowed({ LANG: 'en_US.UTF-8' })).toEqual({ color: true, motion: true, ascii: false });
    expect(allowed({ NO_COLOR: '1' })).toMatchObject({ color: false, motion: false });
    expect(allowed({ ATLAS_REDUCED_MOTION: '1' })).toMatchObject({ color: true, motion: false });
  });
  test('256 colours take the nearest cell', () => {
    expect([to256('#af87ff'), to256('#ffffff'), to256('#808080')]).toEqual([141, 231, 244]);
  });
});

describe('reading what Atlas wrote', () => {
  test('quality runs: finished ones only, newest last', () => {
    const text = JSON.stringify({ runs: [{ ended: 100, wall_s: 61, score: 85, accepted: true, code: ['a'], final_red: false }, { started: 5 }] });
    expect(runsOf(text)).toEqual([{ at: 100_000, secs: 61, score: 85, ok: true, files: 1, tests: 'green' }]);
    for (const bad of [undefined, '', '{', '[]', '{"runs":3}']) expect(runsOf(bad)).toEqual([]);
  });
  test('a Stop verdict counts for its own session and turn', () => {
    const text = JSON.stringify({ sessions: { a: { blocked: true, letters: ['f'], why: ['(f) docs drift; write it down'], at: 50 }, b: { blocked: false, letters: [], at: 50 } } });
    expect(sentBackOf(text, 'a')).toEqual(['(f) docs drift; write it down']);
    expect(sentBackOf(text, 'a', 60_000)).toBeUndefined();
    expect(sentBackOf(text, 'b')).toEqual([]);
    expect(sentBackOf(text, 'c')).toBeUndefined();
  });
  test('what a condition says and what to do about it stay readable beside the figures', () => {
    for (const c of Object.values(CONDITIONS)) expect(textWidth(`${c.title}  ${c.fix ?? ''}`)).toBeLessThanOrEqual(74);
  });
  test('a turn that ended with something left says how to go on', () => {
    const todos = SAMPLES.working!.todos;
    for (const [raw, said] of [
      [{ sentBack: ['header ahead of ledger'] }, 'Say "go on"'], [{ aborted: true }, 'Say "go on"'], [{ error: '400: The request is too large' }, 'Compact the session'],
      [{ error: '401: bad key' }, 'Sign in'], [{ error: '529: Overloaded' }, 'Wait a little'], [{ error: 'fetch failed' }, 'Nothing runs now'],
    ] as [Partial<Raw>, string][]) for (const t of [todos, []]) expect(draw(at({ todos: t, startedAt: 100, endedAt: 600, ...raw }))).toContain(said);
    expect(viewOf(at({ todos, startedAt: 100, endedAt: 600, question: 'Which one?' })).next).toBeUndefined();
  });
  test('tests matter once code changed, not for a page of docs', () => {
    const over = { startedAt: 100, endedAt: 600, files: 1, todos: SAMPLES.done!.todos };
    expect(draw(at({ ...over, code: true }))).toContain('not run');
    expect(draw(at(over))).toContain('no code changed');
    expect(draw(at({ ...over, todos: [] }))).not.toContain('Tests');
  });
  test('a score from before this work is called the last run, and what the gate let pass is not called open', () => {
    const runs = [{ at: 500, secs: 9, ok: true, files: 1, score: 100 }];
    const shown = (o: Partial<Raw>): string => draw(at({ runs, ...o }));
    expect(shown({ startedAt: 1000 })).toContain('Last run');
    expect(shown({ startedAt: 100, endedAt: 600, sentBack: [] })).toContain('Quality');
    expect(shown({ startedAt: 100, endedAt: 600, error: 'no' })).not.toContain('of 100');
    const gate = { id: 'g', title: 'Completion gate', lines: [{ id: 'a', label: 'a', ok: false }] };
    const done = viewOf(at({ startedAt: 100, endedAt: 600, sentBack: [], gates: [gate] } as Partial<Raw>));
    expect(words(card(done, { cols: 120, rows: 12 }, ui()))).toContain('accepted');
    expect(words(board(done, { cols: 80, rows: 30, tab: 'checks', scroll: 0 }, ui()).lines)).toContain('not needed this time');
  });
  test('a Stop the gate gave up on is still open, not accepted', () => {
    const text = JSON.stringify({ sessions: { a: { blocked: false, letters: [], open: ['header ahead of ledger'], at: 50 } } });
    expect(sentBackOf(text, 'a')).toEqual(['header ahead of ledger']);
    expect(viewOf(at({ startedAt: 1, endedAt: 2, sentBack: ['header ahead of ledger'] })).status).toBe('blocked');
    expect(viewOf(at({ startedAt: 1, endedAt: 2, sentBack: [] })).gates.accepted).toBe(true);
  });
  test('an error without its JSON', () => {
    expect(errorOf('401: {"type":"authentication_error","message":"The API key is not valid any more"}')).toBe('401: The API key is not valid any more');
    expect(errorOf('400 The request is too large (type=invalid_request) \nraw-http-request=/home/me/.omp/logs/1.json')).toBe('400: The request is too large');
    expect(errorOf('fetch failed')).toBe('fetch failed');
  });
  test('a refusal of Atlas in plain words, and no other failure', () => {
    expect(denialOf('DENY (phase gate) - editing product code (/x/app.py) needs ledger phase `implement`; at `theory`. Supply it')).toBe('Edits wait for a failing test');
    expect(denialOf('[atlas] git push --force is refused. Ask first.')).toBe('git push --force is refused.');
    expect(denialOf('Traceback: boom')).toBeUndefined();
  });
  test('the ledger: its phase, and the check that proves the work', () => {
    expect(ledgerOf('{"phase":"docs"}')).toEqual({ phase: 'verify' });
    expect(ledgerOf('{"phase":"test","check":{"cmd":"pytest -q","red":{"at":7},"green":null}}')).toEqual({ phase: 'test', proof: { state: 'red', label: 'pytest -q', at: 7000 } });
    expect(ledgerOf('nope')).toEqual({});
  });
  test('one phase: the ledger, then the reply header, then the plan', () => {
    expect(phaseFrom('test', 'done', 'implement')).toEqual({ phase: 'test', phaseHeld: true, stuck: false });
    expect(phaseFrom(undefined, 'blocked', 'implement')).toEqual({ phase: 'implement', phaseHeld: false, stuck: true });
    expect(phaseFrom(undefined, 'done', 'verify').phase).toBe('verify');
    expect(headerPhase('**ATLAS** | 🔧 implement 2/5 | two left')).toBe('implement');
    expect(headerPhase('ATLAS is done')).toBeUndefined();
  });
  test('the goal is the request in its own words; a go-ahead keeps the goal before it', () => {
    expect(goalOf('fix the login page. It fails on Safari.')).toBe('fix the login page.');
    expect(goalOf('/skill:atlas-plan  add dark mode')).toBe('add dark mode');
    expect(goalOf('yes, go on', 'add dark mode')).toBe('add dark mode');
    expect(goalOf('go through the invoices and total them', 'add dark mode')).toBe('go through the invoices and total them');
  });
  test('a question is one only when the reply waits for the person', () => {
    expect(questionOf('Done. All tests pass.')).toBeUndefined();
    expect(questionOf('Two ways to do it.\n\nWhich do you want, A or B?')).toBe('Which do you want, A or B?');
    expect(questionOf('One choice is yours.\n\nWhich version is this for, 2.1 or 3.0?')).toBe('Which version is this for, 2.1 or 3.0?');
  });
  test('checks and code', () => {
    for (const c of ['pytest -q', 'cd x && bun test ./a.ts', 'npm run test:unit', 'python3 -m unittest -q', 'cargo test', 'tsc --noEmit']) expect(isCheck(c)).toBe(true);
    for (const c of ['ls tests', 'git status', 'cat latest.txt', "python3 scripts/atlas_finding.py --reproduction 'pytest -q'", 'make install']) expect(isCheck(c)).toBe(false);
    expect([isCode('src/a.ts'), isCode('docs/CHANGELOG.md'), isCode('README.md')]).toEqual([true, false, false]);
  });
  test('a run proves only what its exit code or its counts say', () => {
    const state = (...a: [string, boolean, string]) => proofOf(...a, 1)?.state;
    expect(state('pytest -q', false, '')).toBe('green');
    expect(state('pytest -q', true, '')).toBe('red');
    expect(state('pytest -q | tail -3', false, '2 failed, 5 passed in 0.1s')).toBe('red');
    expect(state('pytest -q | tail -3', false, '7 passed in 0.1s')).toBe('green');
    expect(state('pytest -q | tail -3', false, 'see log')).toBeUndefined();
    expect(state('bun test; echo done', false, 'done')).toBeUndefined();
    expect(state('cd app && TZ=UTC npm run test:unit', false, '')).toBe('green');
    expect(state('ls', false, '3 passed')).toBeUndefined();
  });
  test('plan rows leave out bookkeeping, and a step nobody works on is not running', () => {
    const rows = [{ content: '[implement] do **it**.', status: 'in_progress' }, { content: 'x', origin: 'dispatch' }, { content: ' ' }];
    expect(planRows(rows, true, NOW)).toEqual([{ text: 'Do it', state: 'now' }]);
    expect(planRows(rows, false, NOW)[0]!.state).toBe('held');
  });
  test('words', () => {
    expect([clock(42), clock(3840), ago(1000), ago(90_000), amount(1_200_000), amount(850)]).toEqual(['0:42', '1:04:00', 'just now', '1m ago', '1.2M', '850']);
    expect([plain('[atlas] a\n **b**\x1b[31m'), sentence('fix it.'), sentence('app.py is wrong')]).toEqual(['a b', 'Fix it', 'app.py is wrong']);
  });
});
