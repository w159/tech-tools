import { afterAll, expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { chmodSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { board } from "./kit.ts";
import { diagnose, pushIn, registerPushDoctor, type Repo } from "./push-doctor.ts";

delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_PUSH_DOCTOR;

const home = mkdtempSync(join(tmpdir(), "atlas-pi-push-"));
afterAll(() => rmSync(home, { recursive: true, force: true }));

const repo: Repo = { branch: "feat", upstream: "origin/feat", behind: 3, remote: "origin", hook: false };
const TAIL = "error: failed to push some refs to 'github.com:a/b.git'";

test("each known failure gets its cause and a fix that never forces or skips hooks", () => {
	const cases: [string, RegExp][] = [
		[`To x\n ! [rejected] feat -> feat (non-fast-forward)\n${TAIL}`, /behind origin\/feat by 3 commits as of the last fetch/],
		["remote: error: GH006: Protected branch update failed", /protected/],
		["remote: error: File big.bin is 120.00 MB; this exceeds GitHub's file size limit of 100.00 MB\nremote: error: GH001", /too large.*big\.bin/],
		["git@github.com: Permission denied (publickey).\nfatal: Could not read from remote repository.", /authentication/],
		["ssh: Could not resolve hostname github.com\nfatal: Could not read from remote repository.", /network/],
		["fatal: The current branch feat has no upstream branch.", /no upstream/],
		["error: something odd\nfatal: weird", /^unknown/],
	];
	for (const [output, cause] of cases) {
		const found = diagnose(output, repo);
		expect(found.cause).toMatch(cause);
		expect(found.fix).not.toMatch(/--force|--no-verify| -f\b/);
	}
	const hook = diagnose(`running tests\n3 tests failed\nhint: use --no-verify to skip\n${TAIL}`, { ...repo, hook: true });
	expect(hook.cause).toBe("the pre-push hook failed at: 3 tests failed");
});

test("only a real git push counts, with the directory it runs in", () => {
	expect(pushIn("cd sub && git -C deeper push origin main", "/r")).toEqual({ dir: "/r/sub/deeper", dryRun: false, alone: true });
	expect(pushIn("bun test && git push", "/r")?.alone).toBe(false);
	expect(pushIn('git commit -m "git push"', "/r")).toBeUndefined();
});

function doctor() {
	const events: Record<string, any> = {};
	registerPushDoctor({ on: (name: string, handler: any) => (events[name] = handler) } as any);
	return (command: string, text: string, extra: any = {}) =>
		events.tool_result({ toolName: "bash", input: { command }, content: [{ type: "text", text }], isError: true, ...extra }, { cwd: home });
}

test("a failed push is annotated by appending, and a good one clears the board", async () => {
	execFileSync("git", ["init", "-q", "-b", "main", home]);
	const hook = join(home, ".git/hooks/pre-push");
	writeFileSync(hook, "#!/bin/sh\nexit 1\n");
	chmodSync(hook, 0o755);
	const result = doctor();
	const structured = { output: "x", exit_code: 1 };
	const patch = await result("git push", `lint: FAILED\n${TAIL}`, { structuredContent: structured });
	expect(patch.content[0].text).toBe(`lint: FAILED\n${TAIL}`);
	expect(patch.content[1].text).toContain("pre-push hook failed at: lint: FAILED");
	expect(patch.isError).toBe(true);
	expect(patch.structuredContent).toBe(structured);
	expect(board().push?.cause).toContain("pre-push");

	// a pipe hides the exit code; git's words still show it failed
	expect(await result("git push 2>&1 | tail", `fatal: The current branch main has no upstream branch.`, { isError: false })).toBeDefined();
	expect(board().push?.fix).toBe("git push -u origin main");

	await result("git push --dry-run", "Everything up-to-date", { isError: false });
	expect(board().push).toBeDefined();
	// the tests failed, so the push never ran
	expect(await result("bun test && git push", "1 test failed")).toBeUndefined();
	await result("git push", "To x\n  1..2 main -> main", { isError: false });
	expect(board().push).toBeUndefined();
});
