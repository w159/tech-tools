// Where the installed Pi is, for the tests: at run time Pi hands these packages to extensions, under bun they are read
// from the install. ATLAS_PI_PACKAGE names one; else the `pi` on PATH, the newest release Pi installed itself, npm -g.
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { join, resolve } from "node:path";

const NAME = "@earendil-works/pi-coding-agent";
const quiet = <T>(read: () => T, none: T): T => {
	try {
		return read();
	} catch {
		return none;
	}
};

function candidates(): (() => string | undefined)[] {
	const releases = join(homedir(), ".pi/agent/install/releases");
	return [
		() => process.env.ATLAS_PI_PACKAGE,
		() => {
			const bin = Bun.which("pi");
			return bin ? realpathSync(bin).split("/dist/")[0] : undefined;
		},
		() => {
			const newest = readdirSync(releases).sort((a, b) => a.localeCompare(b, undefined, { numeric: true })).at(-1);
			return newest && join(releases, newest, "node_modules", NAME);
		},
		() => join(execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim(), NAME),
	];
}

/** The folder of Pi's own package. */
export function piPackage(): string {
	for (const find of candidates()) {
		const path = quiet(find, undefined);
		if (path && existsSync(join(path, "dist/index.js"))) return path;
	}
	throw new Error("no installed Pi found: npm i -g @earendil-works/pi-coding-agent, or set ATLAS_PI_PACKAGE to its folder");
}
/** pi-tui's module: nested in Pi's package or beside it. */
export function piTui(): string {
	const pkg = piPackage();
	return [join(pkg, "node_modules/@earendil-works/pi-tui"), resolve(pkg, "../pi-tui")].map((p) => join(p, "dist/index.js")).find((p) => existsSync(p))!;
}
/** Gives truncate.ts the real truncate functions. Every test file that reaches it calls this: bun remembers a failed import. */
export async function usePi(mock: { module(name: string, make: () => unknown): void }) {
	const real = await import(join(piPackage(), "dist/core/tools/truncate.js"));
	mock.module("@earendil-works/pi-coding-agent", () => ({ ...real }));
}
