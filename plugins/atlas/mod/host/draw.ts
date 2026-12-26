// The panels' lines (mod/ui) as Claude Code elements: a row of Texts, and one Button for each stretch of cells that shares
// an action. The desktop app draws them on its monospaced cell. Pure.
import type { ClientElements, RenderElement } from 'claude-code';
import type { Line, Run, Ui } from '../ui/line';
import { toAscii } from '../ui/marks';

type Props = Record<string, unknown>;

/** What the pointer does to a run: a chip's fill lights up, other text gets a line under it. The host draws it, no redraw. */
const hoverOf = (r: Run, ui: Ui, scope: string): Props => (r.bg ? { bold: true, ...(ui.color ? { backgroundColor: ui.p.hover } : { underline: true }), scope } : { underline: true, scope });

function text(els: ClientElements, r: Run, ui: Ui, scope?: string): RenderElement {
  const t = ui.ascii ? toAscii(r.t) : r.t;
  const fg = r.hex ?? (r.fg ? ui.p[r.fg] : undefined);
  const paint: Props = ui.color
    ? { ...(fg ? { color: fg } : {}), ...(r.bg ? { backgroundColor: ui.p[r.bg] } : {}) }
    : { ...(r.bg ? { inverse: true } : {}), ...(r.fg === 'faint' || r.fg === 'line' ? { dimColor: true } : {}) };
  return els.Text({ ...paint, ...(r.b ? { bold: true } : {}), ...(r.u ? { underline: true } : {}), ...(scope && t.trim() ? { hover: hoverOf(r, ui, scope) } : {}), wrap: 'truncate-end', children: t });
}

export interface DrawOptions {
  ui: Ui;
  /** Awaited by the host: what it submits counts as the person's act only until this is done. */
  press(action: string): unknown;
  /** The desktop app: a native button sits around a block, so the text of one stands in a Box. */
  desktop?: boolean;
}

function row(els: ClientElements, line: Line, at: number, o: DrawOptions): RenderElement {
  const kids: RenderElement[] = [];
  for (let i = 0; i < line.length; ) {
    const act = line[i]!.act;
    let j = i + 1;
    while (j < line.length && line[j]!.act === act) j++;
    const runs = line.slice(i, j);
    if (act === undefined) kids.push(...runs.map((r) => text(els, r, o.ui)));
    else {
      const key = `${at}.${kids.length}.${act}`.slice(0, 64);
      const texts = runs.map((r) => text(els, r, o.ui, key));
      kids.push(els.Button({ key, plain: true, onPress: async () => void (await o.press(act)), children: o.desktop ? [els.Box({ flexDirection: 'row', children: texts })] : texts }));
    }
    i = j;
  }
  return els.Box({ flexDirection: 'row', flexShrink: 0, height: 1, children: kids.length ? kids : [els.Text({ children: ' ' })] });
}

export const drawLines = (els: ClientElements, lines: readonly Line[], o: DrawOptions): RenderElement =>
  els.Box({ flexDirection: 'column', flexShrink: 0, ...(o.desktop ? { mono: true } : {}), children: lines.map((l, i) => row(els, l, i, o)) });

/** About how many rows a tree another plugin draws takes. */
export function rowsOf(node: unknown): number {
  if (typeof node === 'string') return node.split('\n').length;
  const { type, props = {}, children } = (node ?? {}) as { type?: string; props?: Record<string, any>; children?: unknown };
  const kids = [children ?? props.children ?? []].flat().map(rowsOf);
  if (type !== 'Box') return Math.max(1, ...kids);
  const inside = props.flexDirection === 'column' ? kids.reduce((n, k) => n + k, 0) + Math.max(0, kids.length - 1) * (Number(props.gap) || 0) : Math.max(0, ...kids);
  const own = typeof props.height === 'number' ? props.height : inside + (props.borderStyle ? 2 : 0) + 2 * (Number(props.paddingY ?? props.padding) || 0);
  return own + (Number(props.marginTop ?? props.marginY) || 0) + (Number(props.marginBottom ?? props.marginY) || 0);
}
