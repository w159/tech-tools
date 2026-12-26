/** The fallow impact line that Pi and omp show. Node APIs only. */
import { execFile } from "node:child_process";

const stdoutOf = (bin: string, args: string[]): Promise<string> =>
	new Promise((resolve) => {
		try {
			execFile(bin, args, { timeout: 5_000 }, (err, stdout) => resolve(err ? "" : String(stdout ?? "").trim()));
		} catch {
			resolve("");
		}
	});

/** `fallow impact statusline` for `cwd`; undefined when fallow is missing, fails or prints something else. */
export async function fetchFallowSegment(bin: string, cwd: string): Promise<string | undefined> {
	const line = (await stdoutOf(bin, ["--root", cwd, "impact", "statusline"])).split("\n")[0] ?? "";
	return line.startsWith("fallow impact") ? line : undefined;
}
