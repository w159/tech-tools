// Claude Code's mod loader scans update/read calls statically: the atom must be a const declared in the same file
// (made by atom/memberOf/derive from "claude-code"). An imported atom fails the load ("hooks module did not load").
import { expect, test } from 'claude-code/testing';
import { readdirSync, readFileSync } from 'node:fs';

const files = readdirSync(import.meta.dir).filter((f) => f.endsWith('.ts') && !f.endsWith('.test.ts'));

const localName = (n: string): string => n.trim().replace(/^type\s.*/, '').replace(/.*\sas\s/, '');
/** The value names a file imports (type-only imports skipped, `as` aliases resolved to the local name). */
const importedNames = (src: string): Set<string> => {
  const specs = [...src.matchAll(/^import\s+(?!type\b)\{([^}]*)\}\s+from\s+'[^']+'/gm)].flatMap((m) => m[1]!.split(','));
  return new Set(specs.map(localName).filter(Boolean));
};
/** Every imported name a file passes as the source of update( or read(. */
const importedAtomSources = (src: string): string[] => {
  const imported = importedNames(src);
  const sources = [...src.matchAll(/\b(?:update|read)\(\s*\$\s*,\s*(\w+)/g)].map((m) => m[1]!);
  return sources.filter((n) => n !== 'atom' && imported.has(n));
};

test('no host module passes an imported name as the source of update( or read(', () => {
  const offenders = files.flatMap((f) => importedAtomSources(readFileSync(`${import.meta.dir}/${f}`, 'utf8')).map((n) => `${f}: ${n} is imported, declare it in the file`));
  expect(offenders).toEqual([]);
});

test('atoms.ts holds no atom declarations', () => {
  expect(readFileSync(`${import.meta.dir}/atoms.ts`, 'utf8')).not.toMatch(/\batom\(/);
});
