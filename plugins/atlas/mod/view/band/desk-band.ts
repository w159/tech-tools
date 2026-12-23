// desk-band.ts: D5 (round 6), the band above the prompt in the desktop app. The desktop draws Buttons as native buttons and sets text in a proportional
// font, where the terminal's block glyphs and fixed columns break; so the row is Buttons and plain Text, and the columns are one Svg:
//   collapsed: [◆ ATLAS] ✓ done · 1 denied · events 6/min · hook p50 10 ms · context 6%                                  [More]
//   expanded:  [◆ ATLAS]  status  (health)  gates                                                                     [Less]
//              ─────────────────────────────────────────────────────────────────────────────────────────────────────────
//              phase        │ gates        │ events           │ hook p50   │ context
//              done         │ ✗ 1 denied   │ 6/min    ▂▅█▃▁   │ 10 ms      │ 6%
//              research     │ Header…      │ peak 6/min · 2m  │ p95 33 ms  │ 62k of 1M
// The health view is the terminal's own columns (hud/columns-frame columnsOf): the same columns, order and colours. The active view is the one
// `primary` Button. No navigation to the pane: the desktop draws no Atlas pane. Pure: the host hands it the elements, the model and the handlers.
import type { RenderElement } from 'claude-code';
import type { Health } from '../../data/idle-health';
import { gatesSummary, promptedOf } from '../../data/idle-health';
import { elapsedClock, stateGlyph, xtermHex, type Ui } from '../../design/atlas-ui';
import { columnsOf, type Column, type ColumnsRun } from '../hud/columns-frame';
import { bandLook, deniedOf, runVerdict } from './band-frame';
import { eventSeries, hookCallsText, hookStatText, metricsOf, perMinText, SPARK_CELLS } from '../../data/metrics';
import { WIRED_HOOKS } from '../../host/hook-log';
import { fitText } from '../../design/theme';

/** The desktop's views: the health columns, the run, the gates. */
export type DeskView = 'status' | 'health' | 'gates';
export const DESK_VIEWS: readonly DeskView[] = ['status', 'health', 'gates'];

export type DeskModel = { health: Health; run: ColumnsRun; ui: Ui; open: boolean; view: DeskView; clockMs: number; /** The plan's done and total rows, and the agents the run holds, for the status view. */ plan?: { done: number; total: number }; agents?: { running: number; done: number; failed: number } };
export type DeskHandlers = { toggle(): void; view(v: DeskView): void };
type Els = { Box(p: object): RenderElement; Text(p: object): RenderElement; Button(p: object): RenderElement; Svg?(p: object): RenderElement };

/** SVG geometry (CSS pixels): the drawing's width, its height, and the text sizes. */
export const SVG_W = 720;
const SVG_H = 66;
const LABEL_PX = 12;
const VALUE_PX = 16;
const DETAIL_PX = 12;

const esc = (s: string): string => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
/** Cut `s` to about `px` pixels of a proportional face at `size` (a mean glyph of 0.55 em, 0.6 bold), ending in `…`. */
const fit = (s: string, px: number, size: number, bold = false): string => {
  const n = Math.max(1, Math.floor(px / (size * (bold ? 0.6 : 0.55))));
  return fitText(s, n);
};

/** The columns a view shows. Health: the terminal's own (five, context included). Status: the run. Gates: one per gate. */
export function deskColumns(m: DeskModel): Column[] {
  if (m.view === 'health') return columnsOf(m.health, m.run, { cols: 1_000, clockMs: m.clockMs });
  if (m.view === 'gates') {
    const checks = m.health.gates.checks;
    if (checks.length === 0) return [{ key: 'gates', label: 'gates', value: [{ t: 'none read', tone: 'text' }], detail: 'no gate source yet' }];
    return checks.slice(0, 5).map((c) => ({
      key: `gate:${c.id}`, label: c.title ?? c.id,
      value: [c.unread ? { t: 'not read', tone: 'text' as const } : c.ok ? { t: `${stateGlyph('done', { ascii: false })} ok`, tone: 'ok' as const } : c.pending ? { t: 'pending', tone: 'text' as const } : { t: `${stateGlyph('failed', { ascii: false })} failing`, tone: 'bad' as const }],
      detail: c.note ?? (c.lines !== undefined ? `${c.pass ?? 0} of ${c.lines} lines pass` : ''),
    }));
  }
  const [phase] = columnsOf(m.health, m.run, { cols: 1_000, clockMs: m.clockMs });
  const plan: Column = m.plan && m.plan.total > 0 ? { key: 'plan', label: 'plan', value: [{ t: `${m.plan.done} of ${m.plan.total}`, tone: m.plan.done >= m.plan.total ? 'ok' : 'text' }], detail: m.plan.done >= m.plan.total ? 'every row done' : `${m.plan.total - m.plan.done} open` } : { key: 'plan', label: 'plan', value: [{ t: '—', tone: 'text' }], detail: 'no plan rows' };
  const ag = m.agents ?? { running: 0, done: 0, failed: 0 };
  const agents: Column = { key: 'agents', label: 'agents', value: [{ t: `${ag.running} running`, tone: ag.running ? 'work' : 'text' }], detail: [`${ag.done} done`, ag.failed ? `${ag.failed} failed` : ''].filter(Boolean).join(' · ') };
  const last = m.health.last;
  const run: Column = last && last.secs !== undefined ? { key: 'last', label: 'last run', value: [{ t: elapsedClock(last.secs), tone: 'text' }], detail: `${last.agents} ${last.agents === 1 ? 'agent' : 'agents'}${last.failed ? ` · ${last.failed} failed` : ''}` } : { key: 'last', label: 'last run', value: [{ t: '—', tone: 'text' }], detail: 'none this session' };
  return [phase!, plan, agents, run];
}

/** What the columns say, for a reader that cannot see the drawing: `label value detail` per column. */
export const deskAlt = (cols: readonly Column[]): string => cols.map((c) => `${c.label}${c.key === 'events' && c.value[0]?.tone === 'work' ? '' : ` ${c.value.map((v) => v.t.trim()).join(' ')}`}${c.detail ? ` (${c.detail})` : ''}`).join(', '); // the events spark is a picture: the alt says its window and peak

/** The columns as one SVG document: the rule along its top, then per column the label, the value (a small bar spark for the tools column) and the detail, a divider between columns. The terminal's colours. */
export function columnsSvg(cols: readonly Column[], ui: Ui, o: { events?: readonly number[]; scale?: number } = {}): string {
  const k = bandLook(ui);
  const tone = { text: k.text, ok: k.ok, warn: k.warn, bad: k.bad, work: k.work, dim: k.dim } as const;
  const colW = SVG_W / Math.max(1, cols.length);
  let body = `<line x1="0" y1="0.5" x2="${SVG_W}" y2="0.5" stroke="${k.rule}"/>`;
  cols.forEach((c, i) => {
    const x0 = i * colW;
    const x = x0 + (i === 0 ? 0 : 14);
    const room = colW - (i === 0 ? 14 : 28);
    if (i > 0) body += `<line x1="${x0}" y1="14" x2="${x0}" y2="${SVG_H - 4}" stroke="${k.rule}"/>`;
    body += `<text x="${x}" y="24" font-size="${LABEL_PX}" fill="${k.dim}">${esc(fit(c.label, room, LABEL_PX))}</text>`;
    const words = c.key === 'events' ? c.value.filter((v) => v.tone !== 'work') : c.value; // the events spark is drawn as bars, not glyphs
    const value = words.map((v) => v.t).join('');
    body += `<text x="${x}" y="45" font-size="${VALUE_PX}" font-weight="600" fill="${tone[words[0]?.tone ?? 'text']}">${esc(fit(value, c.key === 'events' ? room - 60 : room, VALUE_PX, true))}</text>`;
    if (c.key === 'events' && o.events?.length) {
      const ev = o.events.slice(-SPARK_CELLS); // H1 (round 9): the band's own window and scale (data/metrics eventSeries)
      const max = Math.max(1, o.scale ?? 1, ...ev);
      const bx = x0 + colW - 14 - ev.length * 7;
      ev.forEach((v, j) => {
        const h = v > 0 ? Math.max(2, Math.round((v / max) * 16)) : 1;
        body += `<rect x="${bx + j * 7}" y="${45 - h}" width="4" height="${h}" rx="1" fill="${v > 0 ? k.work : k.rule}"/>`;
      });
    }
    const detail = c.short && fit(c.detail, room, DETAIL_PX) !== c.detail ? c.short : c.detail; // H7 (round 9): the short form before a cut
    if (detail) body += `<text x="${x}" y="${SVG_H - 6}" font-size="${DETAIL_PX}" fill="${k.dim}">${esc(fit(detail, room, DETAIL_PX))}</text>`;
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${SVG_W}" height="${SVG_H}" viewBox="0 0 ${SVG_W} ${SVG_H}" font-family="system-ui, -apple-system, 'Segoe UI', sans-serif">${body}</svg>`;
}

/** The collapsed row's words: the state, then the live figures in plain text (no block glyphs: the desktop's font breaks them). */
function figures(m: DeskModel): { t: string; tone: keyof ReturnType<typeof inks> }[] {
  const h = m.health;
  const mm = metricsOf(h);
  const denied = deniedOf(h);
  const sum = gatesSummary(h);
  const out: { t: string; tone: keyof ReturnType<typeof inks> }[] = [];
  const r = m.run;
  out.push(r.kind === 'done' ? ((v) => ({ t: `${v.glyph} done${r.entered !== undefined && r.of ? ` ${r.entered} of ${r.of}` : ''}${r.ended ? ` · ${r.ended}` : ''}`, tone: v.tone }))(runVerdict(h, { ascii: false })) : r.kind === 'working' ? { t: r.word || 'working', tone: 'work' } : r.kind === 'blocked' ? { t: 'blocked', tone: 'bad' } : { t: 'idle', tone: 'dim' });
  const unread = h.gates.checks.filter((c) => c.unread).length;
  out.push(denied > 0 ? { t: `${denied} denied`, tone: 'bad' } : unread > 0 ? { t: `${unread} not read`, tone: 'warn' } : sum.fired === 0 || !promptedOf(r.kind === 'blocked' ? 'working' : r.kind, h) ? { t: `${h.gates.checks.length || h.gates.total} gates armed`, tone: 'dim' } : { t: 'gates ok', tone: 'ok' });
  out.push({ t: `events ${perMinText(eventSeries(h, m.clockMs).perMin)}`, tone: 'text' });
  out.push({ t: `hook ${hookStatText(mm.hooks) || (mm.hooks.calls > 0 ? hookCallsText(mm.hooks) : `${WIRED_HOOKS.length} armed`)}`, tone: 'text' }); // J1 (round 10): the terminal band's own figure, statistic named
  if (mm.ctx) out.push({ t: `context ${mm.ctx.pct}%`, tone: 'text' });
  return out;
}
const inks = (ui: Ui) => { const k = bandLook(ui); return { text: k.text, dim: k.dim, ok: k.ok, warn: k.warn, bad: k.bad, work: k.work }; };

/** The band's desktop tree: collapsed, one row of the pill, the state and figures, and `More`; expanded, the pill, the view toggles (the active one `primary`), `Less`, then the columns as an Svg. */
export function deskTree(els: Els, m: DeskModel, on: DeskHandlers): RenderElement {
  const ink = inks(m.ui);
  const k = bandLook(m.ui);
  const pill = els.Text({ key: 'pill', bold: true, color: xtermHex(255), backgroundColor: k.ramp[0], children: ' ◆ ATLAS ' }); // the terminal's wordmark pill: white on xterm 97
  if (!m.open) {
    const words = figures(m).flatMap((f, i) => [...(i ? [els.Text({ key: `sep${i}`, color: ink.dim, children: ' · ' })] : []), els.Text({ key: `fig${i}`, color: ink[f.tone], ...(i === 0 ? { bold: true } : {}), children: f.t })]);
    return els.Box({ flexDirection: 'row', alignItems: 'center', gap: 1, children: [pill, els.Box({ flexDirection: 'row', flexShrink: 1, children: words }), els.Box({ flexGrow: 1 }), els.Button({ key: 'desk:more', label: 'More', plain: true, onPress: on.toggle })] });
  }
  const toggles = DESK_VIEWS.map((v) => els.Button({ key: `desk:view:${v}`, label: v, ...(v === m.view ? { variant: 'primary' } : { plain: true, dimColor: true }), onPress: () => on.view(v) }));
  const cols = deskColumns(m);
  const svg = els.Svg
    ? ((s) => els.Svg!({ source: columnsSvg(cols, m.ui, { events: s.cells, scale: s.scale }), alt: deskAlt(cols) }))(eventSeries(m.health, m.clockMs))
    : els.Text({ children: deskAlt(cols) });
  return els.Box({ flexDirection: 'column', gap: 1, children: [
    els.Box({ flexDirection: 'row', alignItems: 'center', gap: 1, children: [pill, ...toggles, els.Box({ flexGrow: 1 }), els.Button({ key: 'desk:less', label: 'Less', plain: true, onPress: on.toggle })] }),
    svg,
  ] });
}
