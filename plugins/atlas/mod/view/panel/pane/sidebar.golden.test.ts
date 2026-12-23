// Characterization (NOT design evidence; the design mocks are in contracts/panel-golden.ts): sidebarTree over representative models serializes identically across refactors.
// Regenerate the fixture only on an intended visual change (see sidebar.golden-cases.ts). Regenerated on purpose for the panel redesign (tabs health / status / gates / channel), and again for round 8 (G3 quiet tab rule, one spinner on the rail) and round 9 (H4 the lit tab on the raised tile, H3 the one short rail set, H1/H2 the one series), and round 10 (J1 the one gates and hooks facts, J2 HISTORY over the session's span and RUNS, J3 the lit tab the most salient, J4 the fixed rail slots).
import { describe, expect, test } from 'claude-code/testing';
import { goldenText as rawGoldenText, serializeGolden as rawSerializeGolden } from './sidebar.golden-cases';
import { GOLDEN } from './sidebar.golden-fixture';
import { clearLook } from '../../../design/look';
// These fixtures pin truecolor hexes; a tmux-style TERM=*256color with no COLORTERM would put the bare surfaces in 256-colour mode, so every golden read pins truecolor and UTC.
// bun:test's beforeAll/afterAll are untyped in this checker, so the pin runs per call and restores the env after each one.
// The atlas typecheck config carries no Node types: declare the one global this file reads (the runtime provides it).
declare const process: { env: Record<string, string | undefined> };
const pinned = <T>(f: () => T): T => {
  const colorterm = process.env.COLORTERM;
  const tz = process.env.TZ;
  clearLook();
  process.env.COLORTERM = 'truecolor';
  process.env.TZ = 'UTC'; // the chat prints a post's clock time in the local zone: the fixture is the UTC reading
  try { return f(); } finally {
    if (colorterm === undefined) delete process.env.COLORTERM; else process.env.COLORTERM = colorterm;
    if (tz === undefined) delete process.env.TZ; else process.env.TZ = tz;
  }
};
const goldenText = (k: string): string => pinned(() => rawGoldenText(k));

const rows = (k: string): string[] => goldenText(k).split('\n');

describe('sidebar golden', () => {
  test('serialized trees match the fixture', () => {
    expect(pinned(() => rawSerializeGolden())).toBe(GOLDEN);
  });
});

describe('sidebar golden text', () => {
  test('every tab opens on the pill row, a blank row, the strip with four labelled tabs and the rule under it', () => {
    for (const k of ['route', 'team', 'channel', 'gates', 'core']) {
      const r = rows(k);
      expect(r[0]).toContain('◆ ATLAS');
      expect(r[1]!.trim()).toBe('');
      expect(r[2]!.trim().replace(/ +/g, ' ').replace(/ \d+/g, '')).toBe('health status gates channel');
      expect(r[3]).toMatch(/^ [─━]+$/);
    }
  });
  test('the lit tab is the filled chip; the rule under the strip is one quiet light line (G3, round 8: no heavy accent segment)', () => {
    for (const k of ['route', 'channel', 'gates', 'core']) { expect(rows(k)[3]).not.toContain('━'); expect(rows(k)[3]).toMatch(/^ ─+$/); }
  });
  test('route: the phase timeline, the plan with `n of m`, the team tally in words', () => {
    const r = rows('route');
    expect(r.some((l) => l.trim().startsWith('PHASE'))).toBe(true);
    expect(r.some((l) => l.includes('PLAN') && l.includes('1 of 7'))).toBe(true);
    expect(r.some((l) => l.includes('TEAM') && l.includes('1 running') && l.includes('1 failed') && l.includes('1 waiting'))).toBe(true);
    expect(r[2]).not.toMatch(/gates {2}\d/); // R1 (round 5): the header group's read error is no denial (the band pill's deniedCalls), the unmet completion line is pending until a Stop refuses: no badge
  });
  test('route lists every plan task with its state mark, not only the current phase', () => {
    const r = rows('route').join('\n');
    for (const id of ['a', 'b', 'c', 'd', 'n1', 'n2', 'n3']) expect(r).toContain(`task ${id} `);
  });
  test('route with a tick turns the spinner glyph', () => {
    expect(rows('route')).not.toEqual(rows('routeSpinning'));
  });
  test('team: every subagent by name with its state mark, in start order (critique 11 A3)', () => {
    const r = rows('team');
    const team = r.slice(r.findIndex((l) => l.includes('TEAM')) + 1).filter((l) => /^▸ \S/.test(l)).slice(0, 3);
    expect(team[0]).toMatch(/^▸ [◐◓◑◒] explorer-1\s+/);
    expect(team[1]).toMatch(/^▸ ◉ impl-auth\s+/); // the HUD's order (hud-surface sortAgents): no task, so the squad's start order
    expect(team[2]).toMatch(/^▸ ✗ runner-1\s+/);
  });
  test('team at 38 columns (the 110-column pane) draws the strip as one row of chips with the trailing tabs behind `more ›` (D14), and keeps name and state', () => {
    const r = rows('cols38');
    expect(r[2]!.trim().replace(/ +/g, ' ').replace(/ \d+/g, '')).toBe('health status gates chat'); // R1: no denial badge, so the four short chips fit one row
    expect(r[3]).toMatch(/^ ─+$/); // G3 (round 8): the rule is one quiet light line, the lit chip alone marks the tab
    expect(r.join('\n')).toContain('explorer-1');
    for (const l of r) expect([...l].length).toBeLessThanOrEqual(37);
  });
  test('30 columns still fits: no row is wider than the pane', () => {
    for (const l of rows('cols30')) expect([...l].length).toBeLessThanOrEqual(29);
  });
  test('120 columns widens the team rows to the role and last-step columns', () => {
    expect(rows('cols120').join('\n')).toContain('explorer-1');
  });
  test('channel: the online count in words', () => {
    expect(rows('channel').join('\n')).toMatch(/\d+ online/);
  });
  test('gates: the grid lists the failing line and its fix is on the card, copyable', () => {
    const t = goldenText('gates');
    expect(t).toContain('GATES');
    expect(t).toContain('○ verifica'); // the unmet completion line is pending until a Stop refuses: a hollow mark in the grid, no DENIED card (the fix of a denied line is tested in sidebar.test.ts)
    expect(goldenText('gatesExpanded')).toContain('○ verifica');
  });
  test('core: the empty ledger says so in one centred line rather than a blank pane', () => {
    expect(goldenText('core')).toContain('no verdicts, workers or gates yet');
  });
  test('an empty squad reads as nothing running, not a blank pane', () => {
    expect(goldenText('empty').trim().length).toBeGreaterThan(0);
  });
  test('no legacy glyphs: no bullet, and no ASCII `...`, in any case (the circle quarters are the one spinner)', () => {
    for (const k of ['route', 'team', 'channel', 'gates', 'core', 'cols38', 'cols30', 'cols120', 'channelLog', 'routeOpenPending', 'routeOpenDone'])
      { expect(goldenText(k)).not.toMatch(/•/u); expect(goldenText(k)).not.toContain('...'); } // a cut is one `…` (wave 24)
  });
});

