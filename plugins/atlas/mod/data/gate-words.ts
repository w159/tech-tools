// gate-words.ts: F4 (round 7), how a gate group reads on the mod's surfaces. Pure, no imports: the band, the columns and the side panel's tabs share it.

/** F4 (round 7): how a group reads on the mod's surfaces. A source that could not be read is named for what it is (`Gate list`, never a `Gates` row inside GATES)
 * and says what failed in words; the raw message (`bad group`, `exit 2`) stays in the data. */
export const GATES_UNREAD_TITLE = 'Gate list';
export const gateTitle = (g: { title?: string; id: string; error?: string; lines: readonly unknown[] }): string => (g.error && !g.lines.length && (!g.title || g.title === 'Gates') ? GATES_UNREAD_TITLE : g.title || g.id);
/** The words an unread gate source says: what could not be read, never a parser's own message (`bad group`, `SyntaxError: JSON Parse error`); a reason already in words is kept. */
export function unreadWords(reason: string): string {
  const t = reason.replace(/\s+/g, ' ').trim();
  if (/ENOENT|No such file|can ?not open file/i.test(t)) return 'the gate script was not found';
  if (/JSON Parse|Unexpected token|SyntaxError|bad (group|line)|no groups array/.test(t)) return 'the gate script answered in a shape the mod does not read';
  if (/^(gates )?exit \d+$/.test(t)) return `the gate script stopped (${t.replace(/^gates /, '')})`;
  return t || 'the gate script could not be read';
}
