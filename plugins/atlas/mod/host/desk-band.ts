// host/desk-band.ts: D5 (round 6), the AbovePrompt band on the desktop app (view/band/desk-band.ts draws it). The same model the terminal band reads:
// the snapshot, the live workers, the gate groups and the idle health, built here without the terminal's slot, HUD or motion bookkeeping.
import { atom, type EngineInterface, read, type RenderElement, update } from 'claude-code';
import { bandHealth, bandRun, type BandModel } from '../view/band/band';
import { deskTree, type DeskView } from '../view/band/desk-band';
import { liveWorkers, queuedMembers } from '../data/live';
import { agentTally, hudAgents, isAlive } from '../view/hud/hud';
import { ownTodos, todoCounts } from '../data/todos';
import { lookOf } from '../design/look';
import type { LiveSnapshot } from '../orchestra-types';
import { S } from './atoms';
import { gateGroups } from './core-tick';
import { bandHandlers, healthInOf } from './handlers';
import { runBandModel } from './frame';

// Declared here, not imported: Claude Code's mod loader only accepts atoms declared in the file that uses them.
// fallow-ignore-next-line code-duplication -- the loader rejects imported atoms, so each host file must declare its own copy
const snapshotState = atom({ plugin: 'atlas', key: 'snapshot' } as const, null);
const coreState = atom({ plugin: 'atlas', key: 'core' } as const, null);
const spinnerTickState = atom({ plugin: 'atlas', key: 'spinnerTick' } as const, 0); // the health toggle bumps it: the band redraws open or closed
const deskViewState = atom({ plugin: 'atlas', key: 'deskView' } as const, 'health'); // the view the desktop band shows: its toggles write it

/** The desktop band for this render, or null with no snapshot yet (the caller then passes). */
export async function deskBand($: EngineInterface, isWorking: boolean | undefined, els: Parameters<typeof deskTree>[0]): Promise<RenderElement | null> {
	const snapshot = (await read($, snapshotState)) as LiveSnapshot | null;
	if (snapshot === null) return null;
	await read($, spinnerTickState);
	const view: DeskView = await read($, deskViewState);
	const clockNow = await $.clock.now();
	const live = liveWorkers(snapshot, snapshot.now);
	const agents = hudAgents(live, snapshot.squad, queuedMembers(snapshot));
	const look = await lookOf($);
	const core = await read($, coreState);
	const model: BandModel = { ...runBandModel({ snapshot, live, gates: await gateGroups($), core: core as never, agentsAlive: agents.some(isAlive), isWorking, clockNow, look, health: await healthInOf($, clockNow) }), columns: 200, tick: 0, maxRows: 12 };
	const health = bandHealth(model);
	if (!health) return null;
	const tally = agentTally(agents, ownTodos(snapshot.todos ?? [], snapshot.sessionId));
	const band = bandHandlers($);
	return deskTree(els, {
		health, run: bandRun(model), ui: look.ui, open: S.healthOpenNow, view, clockMs: clockNow,
		plan: todoCounts(snapshot), agents: { running: tally.running, done: tally.done, failed: tally.failed },
	}, {
		toggle: () => band.toggleHealth?.(),
		view: (v) => { void update($, deskViewState, () => v).catch(() => undefined); },
	});
}
