import { afterAll, expect, test } from "bun:test";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { newer, VERSION } from "./version.ts";

const dir = mkdtempSync(join(tmpdir(), "atlas-version-"));
afterAll(() => rmSync(dir, { recursive: true }));

test("an update under a running Pi is seen, and only then", () => {
	const file = join(dir, "plugin.json");
	expect(VERSION).toMatch(/^\d+\.\d+\.\d+$/);
	expect(newer()).toBeUndefined();
	expect(newer(file)).toBeUndefined(); // no file: nothing to say
	writeFileSync(file, JSON.stringify({ version: "99.0.0" }));
	expect(newer(file)).toBe("99.0.0");
	expect(newer(file, "99.0.0")).toBeUndefined();
	writeFileSync(file, '{"version": "99.'); // half written
	expect(newer(file)).toBeUndefined();
});
