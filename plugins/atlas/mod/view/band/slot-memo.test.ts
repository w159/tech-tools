// A-085: one render builds the HUD model once per (input, view), not once per helper. A-029: the host repaints once when the earliest finished row goes stale.
import { describe, expect, test } from 'claude-code/testing';
import { LINGER_MS, type Ui } from '../../design/atlas-ui';
import type { TodoItem } from '../../contract';
import { hudBuildCount, hudLingerEnd, type HudInput } from '../hud/hud';
import type { BandModel } from './band';
import { composeSlot, type SlotInput } from './slot';
import { busySnap, NOW } from '../../live_fixture';

const ui: Ui = { theme: 'mocha', ascii: false, color: 'truecolor' };
const todos = [
	{ id: 't1', content: 'T1 step', status: 'completed', completed_at: (NOW - 2_000) / 1000 },
	{ id: 't2', content: 'T2 step', status: 'in_progress' },
	{ id: 't3', content: 'T3 step', status: 'pending' },
] as unknown as TodoItem[];
const hudIn = (): HudInput => ({ todos, agents: [] });
const slotInput = (hud: HudInput): SlotInput => ({
	budget: 14, hasSlot: false, hudOn: true, runOn: false, columns: 120, hudIn: hud, hudView: { cols: 120, ui, now: NOW, clock: NOW, merge: false },
	running: false, agentsListed: false, orchestrated: true, now: NOW, held: 0,
	bandIn: (_rows, maxRows) => ({ snapshot: busySnap({ sessionId: 's', squad: [], comms: [], todos: [], counts: { done: 0, total: 0, byPhase: {} }, todoGroups: [] }), live: [], gates: [], working: false, workSecs: 0, columns: 120, tick: 3, ui, rich: false, maxRows, lastPhase: null, core: null }) as unknown as BandModel,
});

describe('one render builds the HUD model once per view', () => {
	test('composeSlot builds 3 models for one input (5 before memoizing: the compact, the floor and want, and the draw views)', () => {
		const before = hudBuildCount();
		composeSlot(slotInput(hudIn()));
		expect(hudBuildCount() - before).toBeLessThanOrEqual(3);
	});
	test('the same input and views again are cache hits: only the compact form, which takes no clock by design, builds again', () => {
		const hud = hudIn();
		composeSlot(slotInput(hud));
		const after = hudBuildCount();
		composeSlot(slotInput(hud));
		expect(hudBuildCount() - after).toBe(1);
	});
});

describe('the linger end the host repaints at', () => {
	test('is doneAt + LINGER_MS + 1 for the earliest finished row, and undefined once nothing lingers', () => {
		expect(hudLingerEnd(hudIn(), { now: NOW })).toBe(NOW - 2_000 + LINGER_MS + 1);
		expect(hudLingerEnd(hudIn(), { now: NOW + LINGER_MS + 5_000 })).toBeUndefined();
	});
	test('a done row with no completed_at ends LINGER_MS after the first render that saw it', () => {
		const input: HudInput = { todos: [{ id: 'nodone', content: 'N step', status: 'completed' }, { id: 'o', content: 'O step', status: 'in_progress' }] as unknown as TodoItem[], agents: [] };
		const first = hudLingerEnd(input, { now: NOW + 7_000 });
		expect(first).toBe(NOW + 7_000 + LINGER_MS + 1);
	});
});
