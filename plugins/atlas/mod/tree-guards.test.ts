// Guards over every source file of the mod, found by walking the tree. Each is paired with a floor on what it saw: a guard
// that scans an empty tree must fail, not pass.
import { expect, test } from 'claude-code/testing';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';

const ROOT = import.meta.dir;
const walk = (dir: string): string[] => readdirSync(dir).flatMap((n) => (statSync(join(dir, n)).isDirectory() ? walk(join(dir, n)) : [join(dir, n)]));
const sources = walk(ROOT).filter((f) => /\.ts$/.test(f) && !/\.(?:test|d)\.ts$/.test(f) && !/test-(?:shim|preload|host)\.ts$/.test(f));
const name = (f: string): string => relative(ROOT, f);
const textOf = (f: string): string => readFileSync(f, 'utf8');

/** What a file imports at run time: `import type` and lists of only `type` names are erased. */
function edges(f: string): string[] {
  return [...textOf(f).matchAll(/^(?:import|export)\s+(?!type\b)(?:([^;]*?)\s+from\s+)?'(\.[^']*)'/gm)]
    .filter((m) => (m[1] ?? 'all').replace(/[{}]/g, '').split(',').some((s) => s.trim() && !s.trim().startsWith('type ')))
    .map((m) => `${resolve(dirname(f), m[2]!)}.ts`);
}

test('the walk sees the mod', () => {
  expect(sources.length).toBeGreaterThan(20);
  expect(sources.flatMap(edges).length).toBeGreaterThan(40);
});

test('no import cycle, and the shared core (ui/) imports nothing of a host', () => {
  const state = new Map<string, 'open' | 'done'>();
  const cycles: string[] = [];
  const visit = (f: string, trail: string[]): void => {
    if (state.get(f) === 'open') return void cycles.push([...trail, f].map(name).join(' > '));
    if (state.has(f)) return;
    state.set(f, 'open');
    for (const next of edges(f)) visit(next, [...trail, f]);
    state.set(f, 'done');
  };
  for (const f of sources) visit(f, []);
  expect(cycles).toEqual([]);
  const core = sources.filter((f) => name(f).startsWith('ui/'));
  expect(core.length).toBeGreaterThan(15);
  expect(core.filter((f) => /from\s+['"](?:claude-code|node:|bun|@|\.\.\/host)/.test(textOf(f))).map(name)).toEqual([]);
});

test('one palette (line.ts, and the header hues) and one set of marks (marks.ts)', () => {
  const code = (f: string): string => textOf(f).split('\n').filter((l) => !/^\s*(?:\/\/|\*|\/\*)/.test(l)).join('\n');
  expect(sources.filter((f) => !/ui\/(?:line|header)\.ts$/.test(f) && /['"`]#[0-9a-fA-F]{6}\b/.test(code(f))).map(name)).toEqual([]);
  expect(sources.filter((f) => !/ui\/marks\.ts$|contract-pattern\.ts$/.test(f) && /['"`][◆✓●○◐✗▲◇■━▌]['"`]/.test(code(f))).map(name)).toEqual([]);
});

test('no value import of a name its file exports only as a type: the host loader does not erase it', () => {
  const stray: string[] = [];
  for (const f of sources) for (const m of textOf(f).matchAll(/^import\s+(?!type\b)\{([^}]*)\}\s+from\s+'(\.[^']*)'/gm)) {
    const from = textOf(`${resolve(dirname(f), m[2]!)}.ts`);
    for (const word of m[1]!.split(',').map((s) => s.trim()).filter((s) => s && !s.startsWith('type ')).map((s) => s.split(/\s+as\s+/)[0]!))
      if (new RegExp(`export\\s+(?:type|interface)\\s+${word}\\b`).test(from) && !new RegExp(`export\\s+(?:const|let|function|async function|class)\\s+${word}\\b`).test(from)) stray.push(`${name(f)}: ${word}`);
  }
  expect(stray).toEqual([]);
});
