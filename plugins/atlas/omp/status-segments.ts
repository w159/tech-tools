/**
 * The status segments every host shares: the Atlas run state and fallow impact. Node APIs only, so Pi loads it too.
 * The Atlas text comes from scripts/atlas_status_segment.py so omp, Pi and Claude Code print identical wording.
 */
import { execFile } from "node:child_process";
import { pluginScript } from "./plugin-path";

const stdoutOf = (bin: string, args: string[]): Promise<string> =>
	new Promise((resolve) => {
		try {
			execFile(bin, args, { timeout: 5_000 }, (err, stdout) => resolve(err ? "" : String(stdout ?? "").trim()));
		} catch {
			resolve("");
		}
	});

/** The segment line for `cwd` ("" when the project has no .atlas or the script fails). */
export function fetchAtlasSegment(cwd: string, home?: string, now?: number): Promise<string> {
	const args = [pluginScript("atlas_status_segment.py"), "--text", cwd];
	if (home) args.push("--home", home);
	if (now !== undefined) args.push("--now", String(now));
	return stdoutOf("python3", args);
}

/** `fallow impact statusline` for `cwd`; undefined when fallow is missing, fails or prints something else. */
export async function fetchFallowSegment(bin: string, cwd: string): Promise<string | undefined> {
	const line = (await stdoutOf(bin, ["--root", cwd, "impact", "statusline"])).split("\n")[0] ?? "";
	return line.startsWith("fallow impact") ? line : undefined;
}
