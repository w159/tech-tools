// The JSON of scripts/atlas_gates.py as gate groups. Pure.
import type { GateGroup, GateLine } from './model';

const GROUP_IDS: readonly string[] = ['completion', 'tripwire', 'routing'];
const words = (key: string, value: unknown): Record<string, string> => (typeof value === 'string' ? { [key]: value } : {});

function lineOf(l: any): GateLine {
  if (typeof l?.id !== 'string' || typeof l.label !== 'string' || typeof l.ok !== 'boolean') throw new Error('bad line');
  return { id: l.id, label: l.label, ok: l.ok, ...words('detail', l.detail), ...words('fix', l.fix) };
}

/** Groups with something in them; throws on anything that is not the documented shape. A group the panels do not know (the `phases` ledger) is left out. */
export function readGates(stdout: string): GateGroup[] {
  const { groups } = JSON.parse(stdout) as { groups?: unknown };
  if (!Array.isArray(groups)) throw new Error('no groups array');
  return groups
    .map((g: any): GateGroup => {
      if (typeof g?.id !== 'string' || typeof g.title !== 'string' || !Array.isArray(g.lines)) throw new Error('bad group');
      return { id: g.id, title: g.title, lines: g.lines.map(lineOf) };
    })
    .filter((g) => GROUP_IDS.includes(g.id) && g.lines.length > 0);
}

export const openGateCount = (groups: readonly GateGroup[]): number => groups.reduce((n, g) => n + g.lines.filter((l) => !l.ok).length, 0);
