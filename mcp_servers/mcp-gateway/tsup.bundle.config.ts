// Builds armada's local Code Mode server (plugins/armada/mcp/codemode/server.mjs)
// from src/local.ts: the gateway's search/execute tools over stdio for plugin
// users without the hosted gateway. Everything is inlined (noExternal), the
// QuickJS WebAssembly included, so the plugin runs with no node_modules.
//   node scripts/rebuild_armada_bundles.mjs --only codemode   (from the repo root)
// No `import { defineConfig } from 'tsup'`: the gateway does not depend on tsup;
// the pinned toolchain in mcp_servers/_toolchain runs this plain config.
import { resolve, dirname } from 'path';
import { fileURLToPath } from 'url';

const here = dirname(fileURLToPath(import.meta.url));

export default {
  entry: { server: 'src/local.ts' },
  format: ['esm'],
  platform: 'node',
  // node:module's stripTypeScriptTypes (saved scripts and execute's TS input) needs Node 22.
  target: 'node22',
  minify: true,
  dts: false,
  sourcemap: false,
  splitting: false,
  clean: false,
  banner: {
    js: "import { createRequire as __atlasCreateRequire } from 'module'; const require = __atlasCreateRequire(import.meta.url);",
  },
  noExternal: [/.*/],
  outDir: resolve(here, '../../plugins/armada/mcp/codemode'),
  outExtension: () => ({ js: '.mjs' }),
};
