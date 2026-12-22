# Pi support

```bash
pi install git:github.com/w159/tech-tools      # or a local checkout path
```

The root `package.json` loads the atlas, armada and programmer skills plus `pi/index.ts`.

| Part | What Pi gets |
|---|---|
| `connectors.ts` | Armada MCP connectors that have credentials (env, `~/.config/atlas/atlas.env`, or saved Claude Code options). `ATLAS_PI_CONNECTORS=all\|none\|a,b` overrides. |
| `hooks.ts` | Per-tool hooks: git guard, bash advisor, fallow gate, format, docs drift, standards and read nudges, credential watch, programmer scan. |
| `agents.ts` | `atlas_agent` tool: runs an atlas, armada or programmer agent in a child `pi -p` on the lead's model. |

Not on Pi: session boot, doctor, prompt optimizer, delegation and completion gates, telemetry ingest, output style, status line.
