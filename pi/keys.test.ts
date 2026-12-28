import { expect, test } from "bun:test";
import { keyLabel } from "./keys.ts";

test("a Mac has an option key, everything else has alt", () => {
	expect(keyLabel("ctrl+alt+h", "darwin")).toBe("ctrl+option+h");
	expect(keyLabel("ctrl+alt+h", "win32")).toBe("ctrl+alt+h");
	expect(keyLabel("ctrl+alt+h", "linux")).toBe("ctrl+alt+h");
	expect(keyLabel("esc", "darwin")).toBe("esc");
});
