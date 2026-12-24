import { expect, test } from "bun:test";
import { opensWindow, registerWindowGuard } from "./window-guard.ts";

delete process.env.ATLAS_PI_WORKER;
delete process.env.ATLAS_PI_WINDOW_GUARD;

const bash = (command: string) => opensWindow("bash", { command });

test("commands that open a window are caught in command position", () => {
	for (const command of [
		"open -a Safari",
		"cd app && open build/My.app",
		"swift build; open https://example.com",
		"FOO=1 env BAR=2 open index.html",
		"true || open x",
		"ls | xargs open",
		`osascript -e 'tell application "Finder" to activate'`,
		"osascript <<'EOF'\ntell app \"Notes\"\nactivate\nend tell\nEOF",
		"screencapture -x shot.png",
		"xcrun simctl boot X && open -a Simulator",
		".build/debug/Clippy --screenshot",
		"cd x && ./.build/arm64-apple-macosx/debug/Clippy",
		"npx electron .",
		"npx playwright test --headed",
		"bunx playwright codegen example.com",
		"PWDEBUG=1 npx playwright test",
		`node -e "require('puppeteer').launch({headless: false})"`,
		`bash -lc "open -a Terminal"`,
		'echo "$(open -a Mail)"',
	])
		expect([command, Boolean(bash(command))]).toEqual([command, true]);
	expect(opensWindow("mcp__context_mode__ctx_execute", { language: "shell", code: "open ." })).toBeDefined();
	expect(opensWindow("ctx_execute", { language: "python", code: "p.chromium.launch(headless=False)" })).toBeDefined();
	expect(opensWindow("bg_run", { command: "open ." })).toBeDefined();
});

test("a heredoc inside $() does not hide what follows it", () => {
	const commit = `git commit -m "$(cat <<'EOF'\nfix: don't open -a Safari (yet\nEOF\n)"`;
	expect(bash(commit)).toBeUndefined();
	expect(bash(`${commit} && open .`)).toBeDefined();
});

test("headless commands, quoted text, file names and git pass", () => {
	for (const command of [
		"bun test ./pi",
		"cat open.ts && ls open",
		`echo "run open -a Safari to see it"`,
		`git commit -m "open the app; open -a Safari"`,
		"gh pr create --title 'open issues' --body x",
		"grep -rn -- --headed tests",
		"cat > notes.sh <<'EOF'\nopen -a Safari\nEOF",
		"xcrun simctl boot 'iPhone 16'",
		"npx playwright test",
		"swift build # then open the app",
		"open --help",
		"osascript -e 'return 1 + 1'",
	])
		expect([command, bash(command)]).toEqual([command, undefined]);
	expect(opensWindow("read", { path: "open" })).toBeUndefined();
});

function guard(choice?: string) {
	const events: Record<string, any> = {};
	const asked: string[] = [];
	registerWindowGuard({ on: (name: string, handler: any) => (events[name] = handler) } as any);
	const ctx = { hasUI: true, ui: { select: async (title: string) => (asked.push(title), choice) } };
	const call = (command: string, context: any = ctx) => events.tool_call?.({ toolName: "bash", input: { command } }, context);
	return { events, asked, call };
}

test("the owner is asked once; a session yes is remembered", async () => {
	const once = guard("Allow once");
	expect(await once.call("open .")).toBeUndefined();
	expect(await once.call("open .")).toBeUndefined();
	expect(once.asked.length).toBe(2);

	const session = guard("Allow for this session");
	await Promise.all([session.call("open ."), session.call("open a")]);
	expect(session.asked.length).toBe(1);
	session.events.session_start();
	await session.call("open b");
	expect(session.asked.length).toBe(2);
});

test("a refusal, a closed dialog, no UI and a worker all block with the headless way", async () => {
	for (const choice of ["Block", undefined]) expect((await guard(choice).call("open .")).block).toBe(true);
	const quiet = await guard().call("open .", { hasUI: false });
	expect(quiet.reason).toContain("headless");
	process.env.ATLAS_PI_WORKER = "1";
	try {
		const worker = guard("Allow once");
		expect((await worker.call("open .")).block).toBe(true);
		expect(worker.asked.length).toBe(0);
	} finally {
		delete process.env.ATLAS_PI_WORKER;
	}
});

test("the knob turns it off", () => {
	process.env.ATLAS_PI_WINDOW_GUARD = "off";
	try {
		expect(guard().events.tool_call).toBeUndefined();
	} finally {
		delete process.env.ATLAS_PI_WINDOW_GUARD;
	}
});
