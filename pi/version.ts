// Which Atlas this Pi runs. `pi update` changes the files under a running Pi, which goes on with the code it has.
import { join } from "node:path";
import { PLUGINS, readJson } from "./claude-shape.ts";

const MANIFEST = join(PLUGINS, "atlas", ".claude-plugin", "plugin.json");
const read = (path: string) => String(readJson(path).version ?? "");

export const VERSION = read(MANIFEST);
/** The version that lies ready since this one was loaded; undefined when they are the same. */
export function newer(path = MANIFEST, loaded = VERSION): string | undefined {
	const found = read(path);
	return found && found !== loaded ? found : undefined;
}
