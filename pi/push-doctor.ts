// Why a `git push` failed and what fixes it, appended to the tool result. Reads the output and the local
// repo only: it never pushes or fetches.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { execFile } from "node:child_process";
import { accessSync, constants } from "node:fs";
import { resolve } from "node:path";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { setBoard } from "./kit.ts";
import { type Command, commandsOf, programOf, shellCalls } from "./window-guard.ts";

export interface Diagnosis {
	cause: string;
	fix: string;
}
export interface Repo {
	branch: string;
	upstream: string;
	/** Commits the upstream has that HEAD lacks, as of the last fetch. */
	behind: number;
	remote: string;
	hook: boolean;
}

/** The `git push` in a command line, with the directory it runs in. */
export function pushIn(command: string, cwd: string): { dir: string; dryRun: boolean; alone: boolean } | undefined {
	let dir = cwd;
	let others = 0;
	let found: { dir: string; dryRun: boolean } | undefined;
	for (const c of commandsOf(command) as Command[]) {
		const [, ...args] = c.argv;
		if (programOf(c) === "cd" && args[0]) dir = resolve(dir, args[0]);
		else if (programOf(c) === "git") {
			let at = dir;
			let i = 0;
			for (; args[i]?.startsWith("-"); i++) {
				if (args[i] === "-C") at = resolve(at, args[++i] ?? ".");
				else if (args[i] === "-c") i++;
			}
			if (args[i] === "push") found = { dir: at, dryRun: args.includes("--dry-run") || args.includes("-n") };
			else others++;
		} else others++;
	}
	return found && { ...found, alone: others === 0 };
}

const PUSH_OUTPUT = /failed to push|\[(remote )?rejected\]|^fatal: |^remote: |has no upstream branch/m;
const FAILED = /error: failed to push|\[(remote )?rejected\]|^fatal: |has no upstream branch/m;

/** The hook's own line that says what broke: the last failing-looking one before git gives up. */
function failingStep(output: string): string {
	const lines = output
		.slice(0, output.search(/error: failed to push|$/))
		.split("\n")
		.map((l) => l.trim())
		.filter((l) => l && !/--no-verify|--force|^Command exited|^To /.test(l));
	const step = lines.findLast((l) => /\b(fail(ed|ure)?|error)\b|FAIL|✗|✘/i.test(l)) ?? lines.at(-1) ?? "";
	return step.slice(0, 160);
}

export function diagnose(output: string, repo: Repo): Diagnosis {
	const { branch, remote } = repo;
	const rejected = /\[(remote )?rejected\]/.test(output);
	if (/exceeds GitHub's file size limit|GH001|Large files detected|pack exceeds maximum/i.test(output)) {
		const file = /File (\S+) is [\d.]+ [KMG]B/.exec(output)?.[1];
		return { cause: `a file is too large for the remote${file ? `: ${file}` : ""}`, fix: "take it out of the unpushed commits (git rm --cached, then amend or rebase) or track it with git lfs, then push again" };
	}
	if (/protected branch|GH006|GH013|repository rule violations/i.test(output))
		return { cause: `${branch || "the target branch"} is protected on the remote`, fix: `push a new branch (git switch -c <name> && git push -u ${remote} <name>) and open a pull request` };
	if (/pre-receive hook declined|update hook declined/i.test(output)) return { cause: "a hook on the server declined the push", fix: "read the remote: lines above and fix what they name" };
	if (/pre-push/i.test(output) || (repo.hook && !rejected && /error: failed to push/.test(output) && !/^fatal: /m.test(output))) {
		const step = failingStep(output);
		return { cause: `the pre-push hook failed${step ? ` at: ${step}` : ""}`, fix: "fix that step, run it until it passes, then push again" };
	}
	if (/Permission denied \(publickey|Authentication failed|could not read (Username|Password)|terminal prompts disabled|Invalid username or password|returned error: 40[13]|Permission to \S+ denied/i.test(output))
		return { cause: "authentication failed", fix: "check the login for this remote: ssh -T git@<host> for SSH, gh auth status for HTTPS on GitHub" };
	if (/Host key verification failed/i.test(output)) return { cause: "the SSH host key is not trusted", fix: "the owner should verify the host's fingerprint and add it to ~/.ssh/known_hosts" };
	if (/Could not resolve host|Connection (timed out|refused|reset|closed)|Operation timed out|Failed to connect|Network is unreachable|Couldn't connect/i.test(output))
		return { cause: "the network or the host could not be reached", fix: "check the connection and the remote URL (git remote -v), then push again" };
	if (/Repository not found|Could not read from remote repository|does not appear to be a git repository/i.test(output))
		return { cause: "the remote repository was not found or this account has no access", fix: "check git remote -v and which account is signed in" };
	if (/has no upstream branch|No configured push destination/i.test(output))
		return { cause: `${branch || "this branch"} has no upstream`, fix: `git push -u ${remote} ${branch || "<branch>"}` };
	if (/non-fast-forward|fetch first|tip of your current branch is behind/i.test(output)) {
		const behind = repo.behind > 0 ? `behind ${repo.upstream} by ${repo.behind} commit${repo.behind === 1 ? "" : "s"} as of the last fetch` : "missing commits the remote has and you have not fetched";
		return { cause: `non-fast-forward: ${branch || "your branch"} is ${behind}`, fix: "git pull --rebase, then push again" };
	}
	return { cause: "unknown: the output matches no known push failure", fix: "read git's message above; git remote -v and git status show the local side" };
}

const git = (dir: string, ...args: string[]) =>
	new Promise<string>((done) => {
		try {
			execFile("git", ["-C", dir, ...args], { timeout: 2000 }, (error, stdout) => done(error ? "" : stdout.trim()));
		} catch {
			done("");
		}
	});

async function repoOf(dir: string): Promise<Repo> {
	const [branch, upstream, behind, remotes, hook] = await Promise.all([
		git(dir, "symbolic-ref", "--short", "HEAD"),
		git(dir, "rev-parse", "--abbrev-ref", "@{upstream}"),
		git(dir, "rev-list", "--count", "HEAD..@{upstream}"),
		git(dir, "remote"),
		git(dir, "rev-parse", "--git-path", "hooks/pre-push"),
	]);
	let runs = false;
	try {
		if (hook) accessSync(resolve(dir, hook), constants.X_OK), (runs = true);
	} catch {}
	const names = remotes.split("\n").filter(Boolean);
	return { branch, upstream, behind: Number(behind) || 0, remote: names.includes("origin") ? "origin" : (names[0] ?? "origin"), hook: runs };
}

export function registerPushDoctor(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_PUSH_DOCTOR")) return;
	pi.on("session_start", () => setBoard({ push: undefined }));
	pi.on("tool_result", async (event, ctx) => {
		try {
			const call = shellCalls(event.toolName, event.input)[0];
			// bg_run returns a launch receipt, not the push's output
			if (!call || call.language !== "shell" || event.toolName === "bg_run") return;
			const push = pushIn(call.command, ctx.cwd);
			if (!push || push.dryRun) return;
			const output = event.content.map((c) => (c.type === "text" ? c.text : "")).join("\n");
			// a pipe can hide git's exit code, so its own words count too
			if (!FAILED.test(output)) {
				if (!event.isError) setBoard({ push: undefined });
				return;
			}
			if (!push.alone && !PUSH_OUTPUT.test(output)) return;
			const found = diagnose(output, await repoOf(push.dir));
			setBoard({ push: found });
			const note = `\n[push doctor] Cause: ${found.cause}.\n[push doctor] Fix: ${found.fix}.`;
			const structured = (event as { structuredContent?: any }).structuredContent;
			// content without structuredContent would drop it (docs/extensions.md, tool_result)
			return { content: [...event.content, { type: "text" as const, text: note }], ...(structured === undefined ? {} : { structuredContent: structured }), isError: event.isError };
		} catch {
			return; // a diagnosis is a bonus; the result stays as it was
		}
	});
}
