// S5 (docs/plans/2026-12-21-phase-gates.md section 7): the status surfaces read the phase ledger.
//   readLedger(fs, root, sessionId) reads .atlas/.run/phase/<sid>.json with the same fs as readTodos;
//   the snapshot phase comes from the ledger (phaseSource 'ledger') even with zero todos;
//   a `pending` line of the `phases` gates group is marked pending and is not a denial.
import { describe, expect, test } from 'claude-code/testing';
import { FIXTURE_CONTRACT, FIXTURE_EPOCH_MS, memFs } from '../test_helpers';
import { SnapshotBuilder } from './snapshot';
import { readLedger } from './ledger';
import { withPending } from './runstate';
import { deniedCalls } from '../design/vocab';
import type { GateGroup } from '../view/panel/pane/sidebar-types';

const ROOT = '/r';
const PLUGIN = '/plugin';
const SESSION = 'abc12345';
const LEDGER = `${ROOT}/.atlas/.run/phase/${SESSION}.json`;

// `docs` is a ledger phase with no header id: display differs from phase (spec section 1).
const ledgerDoc = (over: Record<string, unknown> = {}): string =>
  JSON.stringify({ v: 1, session: SESSION, class: 'implement', effort: 'high', phase: 'test', display: 'test', seq: 7, sig: 'x', ...over });

const IMPL_MD = '---\nname: implementer\nmodel: sonnet\neffort: medium\ncolor: green\ndescription: Implements one bounded change.\n---\nbody';

describe('readLedger', () => {
  test('returns the display phase from the ledger file', async () => {
    const fs = memFs({ [LEDGER]: ledgerDoc({ phase: 'validate', display: 'validate' }) });
    const led = await readLedger(fs, ROOT, SESSION);
    expect(led?.display).toBe('validate');
  });
  // advance() writes display `docs` (not a header id); the reader maps it itself, the test writes no `display: verify`.
  test('docs phase shows as verify, whatever display holds', async () => {
    expect((await readLedger(memFs({ [LEDGER]: ledgerDoc({ phase: 'docs', display: 'docs' }) }), ROOT, SESSION))?.display).toBe('verify');
    expect((await readLedger(memFs({ [LEDGER]: ledgerDoc({ phase: 'docs', display: undefined }) }), ROOT, SESSION))?.display).toBe('verify');
  });
  test('a missing ledger yields no display', async () => {
    const led = await readLedger(memFs({}), ROOT, SESSION);
    expect(led?.display).toBeUndefined();
  });
  test('an unreadable ledger yields no display and does not throw', async () => {
    const led = await readLedger(memFs({ [LEDGER]: '{not json' }), ROOT, SESSION);
    expect(led?.display).toBeUndefined();
  });
  test('another session ledger is not read', async () => {
    const fs = memFs({ [`${ROOT}/.atlas/.run/phase/other.json`]: ledgerDoc({ display: 'validate' }) });
    expect((await readLedger(fs, ROOT, SESSION))?.display).toBeUndefined();
  });
});

describe('snapshot phase from the ledger', () => {
  const files = (extra: Record<string, string>) =>
    memFs({
      [`${PLUGIN}/contracts/operating-contract.json`]: JSON.stringify(FIXTURE_CONTRACT),
      [`${PLUGIN}/agents/implementer.md`]: IMPL_MD,
      [`${ROOT}/.atlas`]: '',
      ...extra,
    });
  const live = (headerPhase: string | null = null) => ({ headerPhase, taskAgents: [], usage: { contextPct: 1 } as { contextPct: number | null }, now: FIXTURE_EPOCH_MS });
  const build = async (extra: Record<string, string>, header: string | null = null) => {
    const b = new SnapshotBuilder(files(extra), PLUGIN);
    await b.init(ROOT, {}, SESSION, 'tech-tools', 'main');
    return b.build(live(header) as never);
  };

  test('zero todos: phase is the ledger display and phaseSource is ledger', async () => {
    const snap = await build({ [LEDGER]: ledgerDoc({ display: 'validate', phase: 'validate' }) });
    expect(snap.todos).toEqual([]);
    expect(snap.phase).toBe('validate');
    expect(snap.phaseSource).toBe('ledger');
  });
  test('the ledger beats a header that claims a later phase', async () => {
    const snap = await build({ [LEDGER]: ledgerDoc({ display: 'test' }) }, 'implement');
    expect(snap.phase).toBe('test');
    expect(snap.phaseSource).toBe('ledger');
  });
  test('no ledger: the old sources still decide (header)', async () => {
    const snap = await build({}, 'verify');
    expect(snap.phase).toBe('verify');
    expect(snap.phaseSource).toBe('header');
  });
});

describe('pending phase lines are not denials', () => {
  const phases = (): GateGroup =>
    ({
      id: 'phases',
      title: 'Phase ledger',
      lines: [
        { id: 'research', label: 'research', ok: true, state: 'met' },
        { id: 'test', label: 'test', ok: false, state: 'pending', detail: 'red run of x', fix: 'run x' },
      ],
    }) as unknown as GateGroup;
  type L = { id: string; ok: boolean; pending?: boolean };
  const lineOf = (gs: readonly GateGroup[], id: string) => (gs[0]!.lines as unknown as L[]).find((l) => l.id === id)!;

  test('withPending marks the pending line and leaves the met line alone', () => {
    const gs = withPending([phases()]);
    expect(lineOf(gs, 'test').pending).toBe(true);
    expect(lineOf(gs, 'research').pending).toBeUndefined();
  });
  test('a pending phase line is not counted as denied', () => {
    expect(deniedCalls(withPending([phases()]) as never)).toBe(0);
  });
  test('a non-pending failing line in the phases group stays a denial', () => {
    const g = { id: 'phases', title: 'Phase ledger', lines: [{ id: 'ledger', label: 'ledger', ok: false, state: 'tamper' }] } as unknown as GateGroup;
    expect(deniedCalls(withPending([g]) as never)).toBe(1);
  });
});


describe('readLedger file name', () => {
  test('truncates the session id to 128 characters as atlas_phase.py does', async () => {
    const sid = 'a'.repeat(200);
    const fs = memFs({ [`${ROOT}/.atlas/.run/phase/${'a'.repeat(128)}.json`]: ledgerDoc() });
    expect((await readLedger(fs, ROOT, sid))?.display).toBe('test');
  });
});
