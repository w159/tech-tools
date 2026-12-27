// Guard: no source of the panels hardcodes a check mark, a bullet or an ellipsis. The panels' marks come from the one table in
// mod/ui/marks.ts, so ASCII and NO_COLOR can swap them. (An omp test: it reads the source tree, which the mod test host
// cannot.) ALLOWED is a ratchet: lower a count, never raise it.
import { describe, expect, test } from 'bun:test';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative } from 'node:path';

const ROOT = join(import.meta.dir, '..');
const BAD = /[✓•…]/g; // check mark, bullet, ellipsis

const walk = (dir: string): string[] =>
  readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? (n === 'node_modules' || n === 'fx' ? [] : walk(p)) : [p];
  });
const isSource = (f: string): boolean =>
  /\.(ts|tsx)$/.test(f) && !/(?:\.(test|golden-cases|golden-fixture)\.|-golden\.|fixture|test-shim|test_helpers|\.d\.ts$)/.test(f);

/** Source with block and line comments removed: prose may say a check mark, code may not draw one. */
const code = (src: string): string => src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`\\])\/\/.*$/gm, '$1');
const hits = (f: string): number => (code(readFileSync(f, 'utf8')).match(BAD) ?? []).length;

/** Files that may hold such marks, with the count of them outside comments. */
const ALLOWED: Record<string, number> = {
  'mod/ui/marks.ts': 2, // the table itself, with the ASCII twins
  'omp/usage-statusline.ts': 2, // draws into omp's own footer
};

describe('glyph guard', () => {
  const files = [...walk(join(ROOT, 'mod')), ...walk(join(ROOT, 'omp'))].filter(isSource);
  test('the scan sees the source tree', () => {
    expect(files.length).toBeGreaterThan(50);
  });
  test('only the table of marks holds a mark', () => {
    const over = files.map((f) => [relative(ROOT, f), hits(f)] as const).filter(([rel, n]) => n > (ALLOWED[rel] ?? 0));
    expect(over).toEqual([]);
  });
  test('the allowance names only files that still need it', () => {
    for (const [rel, n] of Object.entries(ALLOWED)) expect([rel, hits(join(ROOT, rel)) >= n]).toEqual([rel, true]);
  });
});
