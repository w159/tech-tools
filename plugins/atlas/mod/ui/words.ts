// Small text helpers of the Atlas panels: plain words, short figures, ages. Pure.

/** One line without Atlas tags, markdown marks or control bytes. */
export const plain = (s: string): string =>
  s
    .replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '')
    .replace(/[\x00-\x1f\x7f-\x9f]+/g, ' ')
    .replace(/\[atlas\]\s*/gi, '')
    .replace(/\*\*|__|`/g, '')
    .replace(/\s+/g, ' ')
    .trim();

/** First letter raised, no closing period: a row is a label, not a paragraph. A path or an identifier keeps its case. */
export const sentence = (s: string): string => {
  const t = s.replace(/[.;:,\s]+$/, '');
  return /^[a-z]+(?:\s|$)/.test(t) ? t[0]!.toUpperCase() + t.slice(1) : t;
};

/** `0:42`, `12:05`, `1:04:00`. */
export function clock(secs: number): string {
  const s = Math.max(0, Math.floor(secs));
  const mm = Math.floor(s / 60) % 60;
  const ss = String(s % 60).padStart(2, '0');
  const h = Math.floor(s / 3600);
  return h ? `${h}:${String(mm).padStart(2, '0')}:${ss}` : `${mm}:${ss}`;
}
/** `just now`, `40s ago`, `3m ago`, `2h ago`, `4d ago`. */
export function ago(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  if (s < 5) return 'just now';
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  return s < 86_400 ? `${Math.floor(s / 3600)}h ago` : `${Math.floor(s / 86_400)}d ago`;
}
/** `850`, `42k`, `1.2M`. */
export const amount = (n: number): string => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : `${Math.round(n)}`);
