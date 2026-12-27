// The core model from a run folder: which rows, teams, workers and reports of it belong to this session.
import { expect, test } from 'claude-code/testing';
import { coreOf } from './core-source';
import type { RunFiles } from './workers';

const RUN = '/r/.atlas/.run';
const filesOf = (all: Record<string, string>): RunFiles => ({
  text: (p) => all[p] ?? '',
  tail: (p) => all[p] ?? '',
  names: (d) => Object.keys(all).filter((p) => p.startsWith(`${d}/`)).map((p) => p.slice(d.length + 1)),
});
const read = (all: Record<string, string>, opts = {}) => coreOf(filesOf(all), '/r', '/p', opts);
const row = (id: string, extra: object = {}) => ({ id, content: id, status: 'completed', ...extra });
const board = (items: object[]) => ({ [`${RUN}/todos.json`]: JSON.stringify({ items }) });

test('reports: only the report notes of the board count, stamped in ms; malformed lines are skipped', () => {
  const lines = ['{"kind":"report","owner":"implementer-0001","text":"STATUS: DONE"}', '{"kind":"report","owner":"implementer-0003","text":"STATUS: DONE","ts":2}', '{"kind":"note","owner":"implementer-0004","text":"STATUS: DONE","ts":9}', '{"kind":"report","owner":4,"text":"STATUS: DONE"}', 'not json "report"'];
  expect(Object.fromEntries(read({ [`${RUN}/board/a.jsonl`]: lines.join('\n') }).claims.map((c) => [c.owner, c.at]))).toEqual({ 'implementer-0001': 0, 'implementer-0003': 2000 });
});

test('plan rows: archived, advisor and other sessions stay out; without a session every live row counts; a bad file is no rows', () => {
  const all = board([row('a', { session_id: 'S1' }), row('b', { session_id: 'S1', origin: 'manual' }), row('c', { session_id: 'S1', archived: true }), row('d', { session_id: 'S1', origin: 'advisor' }), row('e', { session_id: 'S2' }), { ...row('f', { session_id: 'S1' }), status: 'pending' }]);
  const total = (opts: object) => read(all, opts).contract.evidence.total;
  expect([total({ session: 'S1' }), total({ session: 'S2' }), total({ session: 'none' }), total({})]).toEqual([2, 1, 0, 3]);
  for (const text of ['{}', '][']) expect(read({ [`${RUN}/todos.json`]: text }).contract.evidence.total).toBe(0);
});

test('a lead sees its own teams and their workers; without one every recorded worker shows', () => {
  const team = (id: string, channel: string, name: string) => JSON.stringify({ team_id: id, class: 'implement', effort: 'low', channel, members: [{ name, role: 'runner' }] });
  const all = { [`${RUN}/teams/a.json`]: team('a', 'shop@main/lead-1', 'runner-1'), [`${RUN}/teams/b.json`]: team('b', 'shop@main/lead-2', 'runner-2'), [`${RUN}/logs/runner-1.log`]: '{"type":"agent_end"}\n', [`${RUN}/logs/runner-2.log`]: '', [`${RUN}/logs/atlas_mux.log`]: 'x' };
  const mine = read(all, { lead: 'lead-1' });
  expect([mine.routes.map((r) => r.teamId), mine.offload.workers.map((w) => w.name)]).toEqual([['a'], ['runner-1']]);
  const every = read(all);
  expect([every.routes.length, every.offload.workers.map((w) => w.name)]).toEqual([2, ['runner-1', 'runner-2']]);
});

test('workers the harness ran itself are a route of their own', () => {
  const [route] = read({}, { dispatches: [{ name: 'cart', type: 'runner', scope: 'implement/low', model: 'haiku' }] }).routes;
  expect([route?.cls, route?.effort, route?.transport]).toEqual(['implement', 'low', 'in-process']);
});
