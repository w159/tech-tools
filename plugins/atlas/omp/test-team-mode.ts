import { afterAll, beforeAll } from "bun:test";

/** Unsets these variables for the calling test file and restores them after it (bun runs every file in one process). */
export function useCleanEnv(names: string[], set: Record<string, string> = {}): void {
	const old: Record<string, string | undefined> = {};
	beforeAll(() => {
		for (const n of names) {
			old[n] = process.env[n];
			delete process.env[n];
		}
		Object.assign(process.env, set);
	});
	afterAll(() => {
		for (const n of names) {
			if (old[n] === undefined) delete process.env[n];
			else process.env[n] = old[n];
		}
	});
}

/** Runs the calling test file under ATLAS_MODE=team, the delegate-first rules. */
export const useTeamMode = (): void => useCleanEnv(["ATLAS_MODE"], { ATLAS_MODE: "team" });
