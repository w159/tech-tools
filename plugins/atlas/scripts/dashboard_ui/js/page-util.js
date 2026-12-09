// Helpers the dashboard pages share (one copy; pages pass their own state `st` where a helper needs it).
import { h } from './dom.js';

export function normStatus(s) {
  return s === 'ok' || s === 'warn' || s === 'fail' ? s : 'info';
}

// [upper bound in seconds, seconds per unit, suffix]
const AGO_UNITS = [[60, 1, 's'], [3600, 60, 'm'], [86400, 3600, 'h'], [Infinity, 86400, 'd']];

// `empty` is what an absent timestamp reads as: pages differ ('\u2014' vs 'never').
export function fmtWhen(iso, empty = '\u2014') {
  if (!iso) return empty;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return String(iso);
  const sec = Math.max(0, Math.round((Date.now() - t) / 1000));
  const [, per, suffix] = AGO_UNITS.find(([limit]) => sec < limit);
  return `${Math.floor(sec / per)}${suffix} ago`;
}

export function whenNode(iso, empty) {
  return h('time', { datetime: iso || '', title: iso || '' }, fmtWhen(iso, empty));
}

export function projName(root) {
  if (!root) return '\u2014';
  const parts = String(root).split('/').filter(Boolean);
  return parts.length ? parts[parts.length - 1] : String(root);
}

export function prefsOf(st) {
  return (st.ctx.prefs && typeof st.ctx.prefs === 'object') ? st.ctx.prefs : {};
}

export function notify(st, msg, kind) {
  if (st && st.ctx && typeof st.ctx.toast === 'function') st.ctx.toast(msg, { kind });
}
