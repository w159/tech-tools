import * as fs from "node:fs";
import * as os from "node:os";
import * as nodePath from "node:path";

/**
 * Knob values saved by the Command Center: `<ATLAS_HOME or ~/.atlas>/settings.json` `env` (scripts/atlas_control.py
 * owns the file; Claude Code gets the same values through its own settings.json env). Only ATLAS_* string values;
 * an unreadable or malformed file exports nothing. The store wins over the real environment: that value is the stale
 * copy from session start (or from applyAtlasStoreEnv at load), so a knob saved mid-session applies on the next run.
 */
const storeCache = new Map<string, { mtimeMs: number; env: Record<string, string> }>();

/** Parsed ATLAS_* store, re-read only when the file's mtime changes (one stat per call instead of a read and parse). */
function readStoredEnv(file: string): Record<string, string> {
	try {
		const mtimeMs = fs.statSync(file).mtimeMs;
		const hit = storeCache.get(file);
		if (hit?.mtimeMs === mtimeMs) return hit.env;
		const stored = JSON.parse(fs.readFileSync(file, "utf8"))?.env;
		const env: Record<string, string> = {};
		if (stored && typeof stored === "object") {
			for (const [k, v] of Object.entries(stored)) {
				if (/^ATLAS_[A-Z0-9_]+$/.test(k) && typeof v === "string" && v !== "") env[k] = v;
			}
		}
		storeCache.set(file, { mtimeMs, env });
		return env;
	} catch {
		storeCache.delete(file);
		return {};
	}
}

export function atlasStoreEnv(env: Record<string, string | undefined> = process.env): Record<string, string> {
	const file = nodePath.join(env.ATLAS_HOME || process.env.ATLAS_HOME || nodePath.join(os.homedir(), ".atlas"), "settings.json");
	return { ...readStoredEnv(file) };
}

/** One behavior knob, read per call: the saved store value, else the process env value. */
export function atlasKnob(name: string, env: Record<string, string | undefined> = process.env): string | undefined {
	return atlasStoreEnv(env)[name] ?? env[name];
}

/** Every off switch parses the same way: trim, lowercase, one of these. Twin: scripts/atlas_env.py knob_off. */
const OFF_VALUES: ReadonlySet<string> = new Set(["off", "0", "false", "no", "disabled"]);

/** True when the switch is set to an off value (saved store value first, as atlasKnob); unset or anything else is on. */
export function knobOff(name: string, env: Record<string, string | undefined> = process.env): boolean {
	return OFF_VALUES.has((atlasKnob(name, env) ?? "").trim().toLowerCase());
}

/** ATLAS_MODE=team sends work to subagents and teams (the default before Atlas 19); anything else is one main loop. Twin: scripts/atlas_loop.py team_mode. */
export function teamMode(env: Record<string, string | undefined> = process.env): boolean {
	return (atlasKnob("ATLAS_MODE", env) ?? "").trim().toLowerCase() === "team";
}
