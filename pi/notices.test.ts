import "./tui-stub.ts";
import { afterEach, expect, test } from "bun:test";
import { noticeOf, setupOpen } from "./notices.ts";

afterEach(() => {
	delete process.env.ATLAS_QUIET;
	delete process.env.ATLAS_PI_HOME;
});

test("lines a screen already shows are dropped, all others stay word for word", () => {
	for (const line of ["Atlas ready", "atlas quality: recent run scores 75 85 100; feeding 2 facts from them into this prompt", "atlas quality: this run 90/100 (-10 vs last run)", "Atlas: code changed; capture any reusable lesson and keep docs/ in sync."]) expect(noticeOf(line)).toBeUndefined();
	const fault = "[atlas] completion-gate FAIL-OPEN: the hook could not load x";
	expect(noticeOf(`Atlas ready\n${fault}`)).toBe(fault);
	expect(noticeOf("Atlas ready | outputStyle='x' (docs)")).toBe("Atlas ready | outputStyle='x' (docs)");
	process.env.ATLAS_QUIET = "off";
	expect(noticeOf("Atlas ready")).toBe("Atlas ready");
});

test("a gate that let go says so in words", () => {
	expect(noticeOf("[atlas] completion-gate gave up: it blocked 3 times in a row on the same open conditions and allowed this Stop with them still open: conditions: f,i (docs drift, open todos).")).toBe("Atlas sent this back 3 times and let it go. Still open: the docs do not mention this change, plan steps are still open.");
});

test("an unfinished setup becomes a button of the home screen, or stays a line without one", () => {
	const line = "Atlas ready (run /skill:atlas-setup to complete setup)";
	process.env.ATLAS_PI_HOME = "off";
	expect(noticeOf(line)).toBe(line);
	expect(setupOpen()).toBe(false);
	delete process.env.ATLAS_PI_HOME;
	expect(noticeOf(line)).toBeUndefined();
	expect(setupOpen()).toBe(true);
});
