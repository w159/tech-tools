// bun test preload (bunfig.toml, first in the list): colour support is read from the ambient environment, so a caller's
// NO_COLOR or FORCE_COLOR would change what the suite draws. Clear both before any module loads; tests that want them
// pass their own env. (The mod tsconfig has no node types, hence the structural view of the global.)
const env = (globalThis as unknown as { process: { env: Record<string, string | undefined> } }).process.env;
delete env.NO_COLOR;
delete env.FORCE_COLOR;
env.COLORTERM = 'truecolor';
