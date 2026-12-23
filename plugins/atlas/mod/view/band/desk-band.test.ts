// D5 (round 6): the desktop band's pure parts: the columns per view, the Svg and its alt, the row's controls.
import { describe, expect, test } from 'claude-code/testing';
import type { ClientElements } from 'claude-code';
import { uiFromEnv } from '../../design/atlas-ui';
import type { Health } from '../../data/idle-health';
import { columnsOf } from '../hud/columns-frame';
import { bandLook } from './band-frame';
import { columnsSvg, deskAlt, deskColumns, deskTree, type DeskModel } from './desk-band';

type Node = { kind: string; props: Record<string, any> };
const mk = (kind: string) => (props: Record<string, any>): Node => ({ kind, props });
const els = { Box: mk('Box'), Text: mk('Text'), Button: mk('Button'), Input: mk('Input'), Svg: mk('Svg') } as unknown as ClientElements;
const kids = (n: Node): Node[] => [n.props.children].flat().filter((x): x is Node => typeof x === 'object' && x !== null);
const all = (n: Node): Node[] => [n, ...kids(n).flatMap(all)];
const ui = { ...uiFromEnv({}), color: 'truecolor' as const };
const NOW = 4_000_000_000_000;
const h: Health = {
  gates: { total: 2, green: 1, checks: [{ id: 'header', ok: false, title: 'header', note: 'header contract', lines: 1, pass: 0 }, { id: 'routing', ok: true, title: 'routing', lines: 2, pass: 2 }], denied: 1 },
  ctxPct: 6, tokens: 62_000, window: 1_000_000, upSecs: 42,
  hooks: { total: 6, byLabel: [{ label: 'prompt.submit', n: 1 }], recent: [], latency: { n: 8, p50: 10, p95: 33 } },
  pulse: { events: [], ctx: [], runs: [], stamps: [NOW - 20_000, NOW - 3_000], at: NOW },
  last: { secs: 4, done: 1, total: 1, agents: 1, failed: 0 },
} as Health;
const model = (over: Partial<DeskModel> = {}): DeskModel => ({ health: h, run: { kind: 'done', of: 6, entered: 1, ended: 'research', secs: 4 }, ui, open: true, view: 'health', clockMs: NOW, plan: { done: 1, total: 3 }, agents: { running: 0, done: 1, failed: 0 }, ...over });

describe('D5: the desktop band', () => {
  test('the health view is the terminal\'s own columns, in its order (context included)', () => {
    expect(deskColumns(model()).map((c) => c.label)).toEqual(columnsOf(h, model().run, { cols: 1_000, clockMs: NOW }).map((c) => c.label));
    expect(deskColumns(model()).map((c) => c.label)).toEqual(['run', 'gates', 'events', 'hooks', 'context']); // H8 (round 9): the terminal's card, which says what the band row does not
  });
  test('the gates view is one column per gate, the status view the run', () => {
    expect(deskColumns(model({ view: 'gates' })).map((c) => [c.label, c.value[0]!.t])).toEqual([['header', '✗ failing'], ['routing', '✓ ok']]);
    expect(deskColumns(model({ view: 'status' })).map((c) => c.label)).toEqual(['run', 'plan', 'agents', 'last run']);
  });
  test('the Svg: one document under the host\'s bound, the rule on top, the terminal\'s colours, text escaped', () => {
    const src = columnsSvg(deskColumns(model()), ui, { events: [0, 1, 3, 0, 2, 1] });
    expect(src.length).toBeLessThan(131_072);
    expect(src).toMatch(/^<svg xmlns="http:\/\/www.w3.org\/2000\/svg" width="\d+" height="\d+" viewBox="0 0 \d+ \d+"/);
    expect(src).toMatch(/<line x1="0" y1="0.5" x2="\d+" y2="0.5"/);
    const k = bandLook(ui);
    expect(src).toContain(`fill="${k.dim}">run</text>`);
    expect(src).toContain(`>1 of 6 steps</text>`); // G1 (round 8), H8 (round 9): how far it got, in words (the short form where the whole one would be cut); the outcome is the collapsed row's
    expect(src).toContain(`fill="${k.text}">✗ header</text>`); // G2 (round 8), H8 (round 9): the card names the gate that denied, in neutral text (red is the band cell's and the gates row's); J1 (round 10): with the fail mark
    expect((src.match(/<rect /g) ?? []).length).toBe(6); // the events spark as bars, never block glyphs
    expect(src).not.toMatch(/[▁-█]/);
    const tricky = columnsSvg([{ key: 'x', label: 'a<b & "c"', value: [{ t: '<v>', tone: 'text' }], detail: 'd>e' }], ui);
    expect(tricky).toContain('a&lt;b &amp; &quot;c&quot;');
    expect(tricky).not.toContain('<v>');
  });
  test('the alt says every column in words', () => {
    expect(deskAlt(deskColumns(model()))).toMatch(/^run ran 0:04 \(ended at research · 1 of 6 steps\), gates ✗ header \((\d+ checks? · )?1 denied\), events \(last 60s( · peak \d+ \/ 5s)?\), hooks p95 33 ms \(\d+ calls · this session\), context 6% \(62k of 1M\)$/);
  });
  test('expanded: the toggles (active one primary, the rest plain), no Board, `Less` on the right; collapsed: words and `More`', () => {
    const presses: string[] = [];
    const open = deskTree(els as never, model(), { toggle: () => presses.push('toggle'), view: (v) => presses.push(v) }) as unknown as Node;
    const buttons = all(open).filter((n) => n.kind === 'Button');
    expect(buttons.map((b) => b.props.label)).toEqual(['status', 'health', 'gates', 'Less']);
    expect(buttons.filter((b) => b.props.variant === 'primary').map((b) => b.props.label)).toEqual(['health']);
    for (const b of buttons) b.props.onPress();
    expect(presses).toEqual(['status', 'health', 'gates', 'toggle']);
    expect(all(open).filter((n) => n.kind === 'Svg')).toHaveLength(1);
    const closed = deskTree(els as never, model({ open: false }), { toggle() {}, view() {} }) as unknown as Node;
    expect(all(closed).filter((n) => n.kind === 'Button').map((b) => b.props.label)).toEqual(['More']);
    const words = all(closed).filter((n) => n.kind === 'Text').map((n) => String(n.props.children)).join('');
    expect(words).toBe(' ◆ ATLAS △ done 1 of 6 · research · 1 denied · events 2/min · hook p95 33 ms · context 6%');
  });
});
