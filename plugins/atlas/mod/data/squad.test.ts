// Tests for the squad data plane (plugins/atlas/mod/data/squad.ts): one case per AgentState mapping
// (running/stuck/finished/failed/dead/parked + task passthrough).
// Shapes mirror scripts/atlas_dash_colony.py (_state, STUCK_S).
import { expect, test } from 'claude-code/testing';
import { mergeSquad, STUCK_MS } from './squad';
import { FIXTURE_EPOCH_MS } from '../test_helpers';
import type { ChannelMember, ChannelNote, SquadAgent } from '../contract';

const NOW = FIXTURE_EPOCH_MS; // mod convention: every fixture timestamp derives from the fixed clock
const member = (o: Partial<ChannelMember> & { name: string }): ChannelMember => o as ChannelMember;
const note = (o: Partial<ChannelNote> & { owner: string; ts: string }): ChannelNote =>
  ({ seq: 1, text: 'status update', channel: 'tech-tools@main/lead-01a122', kind: 'note', ...o }) as ChannelNote;
const squad = (o: Partial<SquadAgent> & { name: string }): SquadAgent =>
  ({ persona: 'unknown', state: 'running', source: 'task', ...o }) as SquadAgent;

const seconds = (ageMs: number) => String(Math.round((NOW - ageMs) / 1000)); // registry ts = epoch seconds

test('live members with fresh notes run', () => {
  const squad1 = mergeSquad(
    [member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: seconds(60_000) })], [], NOW);
  expect(squad1[0]?.state).toBe('running');
  // NoteReader (channels.ts) feeds ISO timestamps: same verdict as epoch-seconds ts.
  const iso = mergeSquad(
    [member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: new Date(NOW - 60_000).toISOString() })],
    [], NOW);
  expect(iso[0]?.state).toBe('running');
  expect(iso[0]?.lastNoteTs).toBe(new Date(NOW - 60_000).toISOString());
});

test('15 min without a note -> stuck', () => {
  const stale = seconds(STUCK_MS + 1000);
  const bare = mergeSquad([member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: stale })], [], NOW);
  expect(bare[0]?.state).toBe('stuck');
  // at exactly STUCK_MS the member is not yet stuck
  const edge = mergeSquad(
    [member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: seconds(STUCK_MS) })], [], NOW);
  expect(edge[0]?.state).toBe('running');
});

test('exit note -> finished (exit 0) / failed (nonzero)', () => {
  const fine = mergeSquad(
    [member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: seconds(5_000), text: 'exit 0', kind: 'exit' })],
    [], NOW);
  expect(fine[0]?.state).toBe('finished');
  const boom = mergeSquad(
    [member({ name: 'impl-auth' })], [note({ owner: 'impl-auth', ts: seconds(5_000), text: 'exit 3 [failed: tests]', kind: 'exit' })],
    [], NOW);
  expect(boom[0]?.state).toBe('failed');
});

test('registry exit_code settles the state even without a note', () => {
  const fine = mergeSquad([member({ name: 'impl-auth', ended_at: '1800000005', exit_code: 0 })], [], [], NOW);
  expect(fine[0]?.state).toBe('finished');
  const boom = mergeSquad([member({ name: 'impl-auth', ended_at: '1800000005', exit_code: 1 })], [], [], NOW);
  expect(boom[0]?.state).toBe('failed');
});

test('ended_at without any exit record -> dead', () => {
  const out = mergeSquad([member({ name: 'impl-auth', ended_at: '1800000005' })], [], [], NOW);
  expect(out[0]?.state).toBe('dead');
});

test('persona derives from name or role prefix, else unknown', () => {
  const members = [
    member({ name: 'impl-auth' }),
    member({ name: 'verifier-mod-plan' }),
    member({ name: 'explorer-advisor-b1' }),
    member({ name: 'docs-cur' }),
    member({ name: 'runner-changelog-cleanup' }),
    member({ name: 'armada-devops' }),
    member({ name: 'tri-old1' }),
    member({ name: 'tri-old2', role: 'atlas:docs-curator' }),
    member({ name: 'DataSquad' }),
  ];
  const byPersona = Object.fromEntries(mergeSquad(members, [], [], NOW).map((a) => [a.name, a.persona]));
  expect(byPersona['impl-auth']).toBe('implementer');
  expect(byPersona['verifier-mod-plan']).toBe('verifier');
  expect(byPersona['explorer-advisor-b1']).toBe('explorer');
  expect(byPersona['docs-cur']).toBe('docs-curator');
  expect(byPersona['runner-changelog-cleanup']).toBe('runner');
  expect(byPersona['armada-devops']).toBe('armada-devops');
  expect(byPersona['tri-old1']).toBe('unknown');
  expect(byPersona['tri-old2']).toBe('docs-curator'); // role beats name
  expect(byPersona['DataSquad']).toBe('unknown');
});

test('the lead is not a squad sprite', () => {
  const out = mergeSquad([member({ name: 'lead' }), member({ name: 'lead-01a122' }), member({ name: 'impl-auth' })], [], [], NOW);
  expect(out.length).toBe(1);
  expect(out[0]?.name).toBe('impl-auth');
});

test('a member whose role is lead is not a squad sprite, whatever its name', () => {
  const out = mergeSquad([member({ name: 'selffix', role: 'lead' }), member({ name: 'impl-auth' })], [], [], NOW);
  expect(out.map((a) => a.name)).toEqual(['impl-auth']);
});

test('a member with no note is parked, never running', () => {
  const out = mergeSquad([member({ name: 'impl-auth' })], [], [], NOW);
  expect(out[0]?.state).toBe('parked');
});

test('task agents win same-name clashes and borrow colony pane ids and notes', () => {
  const task = squad({ name: 'impl-auth', persona: 'implementer', state: 'parked', model: 'sonnet', effort: 'low' });
  const other = squad({ name: 'tri-old1', persona: 'unknown', state: 'finished' });
  const out = mergeSquad(
    [member({ name: 'impl-auth', pane_id: 'p1' }), member({ name: 'tri-old9' })],
    [note({ owner: 'impl-auth', ts: seconds(60_000) }), note({ owner: 'tri-old9', ts: seconds(60_000) })],
    [task, other],
    NOW);
  expect(out.length).toBe(3); // tri-old9 colony-only, the rest deduped by name
  const implAuth = out.find((a) => a.name === 'impl-auth');
  expect(implAuth).toEqual({
    name: 'impl-auth', persona: 'implementer', state: 'parked', source: 'task',
    model: 'sonnet', effort: 'low', paneId: 'p1', lastNoteTs: seconds(60_000),
  });
  const tri = out.find((a) => a.name === 'tri-old9');
  expect(tri?.source).toBe('colony');
  expect(tri?.persona).toBe('unknown');
});

test('unknown personas on task agents get derived, and task states pass through untouched', () => {
  const out = mergeSquad([], [], [squad({ name: 'verifier-mod-plan', persona: 'unknown', state: 'spawning' })], NOW);
  expect(out[0]?.persona).toBe('verifier');
  expect(out[0]?.state).toBe('spawning');
  expect(out[0]?.source).toBe('task');
});
test('a host row and the channel member of one in-process subagent share an agent id: one row, the host state', () => {
  const ids = ['a39eefd5f905ad926', 'adccb4c8a60ab2b9a', 'a4550a28d721522e5'];
  const names = ['explorer-a035', 'explorer-5cff', 'explorer-fc14'];
  const members = names.map((name, i) => member({ name, role: 'subagent', agent_id: ids[i] }));
  const host = (name: string, id: string): SquadAgent => ({ name, id, persona: 'explorer', state: 'finished', source: 'task' });
  const out = mergeSquad(members, [], [host('list-functions-in', ids[0]!), host('list-functions-in #2', ids[1]!), host('list-functions-in #3', ids[2]!)], NOW);
  expect(out.map((a) => a.name)).toEqual(['list-functions-in', 'list-functions-in #2', 'list-functions-in #3']);
  expect(out.every((a) => a.state === 'finished')).toBe(true);
  // with no agent id on the member the two stay apart (nothing to join on)
  expect(mergeSquad([member({ name: 'explorer-a035', role: 'subagent' })], [], [host('list-functions-in', ids[0]!)], NOW)).toHaveLength(2);
});
