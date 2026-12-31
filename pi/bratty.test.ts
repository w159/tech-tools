import { afterAll, describe, expect, test } from "bun:test";
import { chmodSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { backupOf, edited, readBratty, reloadBratty, restoreBratty, said, saveBratty, SETTINGS, stepped, wrong } from "./bratty.ts";

const OWN = `# my theme
theme = light:/x/plus,dark:Vesper

# start over, then mine
font-family = ""
font-family = JetBrains Mono
font-size = 12
cursor-color = #8139ee
# font-size = 99
`;
const made: string[] = [];
afterAll(() => made.forEach((dir) => rmSync(dir, { recursive: true, force: true })));
/** A home with these config files; nothing of the real one is read. */
function home(files: Record<string, string>) {
	const dir = mkdtempSync(join(tmpdir(), "atlas-term-"));
	made.push(dir);
	for (const [name, text] of Object.entries(files)) {
		mkdirSync(join(dir, name, ".."), { recursive: true });
		writeFileSync(join(dir, name), text);
	}
	return { dir, file: join(dir, "bratty/config"), env: { HOME: dir, XDG_CONFIG_HOME: dir } };
}
const setting = (key: string) => SETTINGS.find((s) => s.key === key)!;

describe("a change to the text", () => {
	test("touches the line of that key and nothing else", () => {
		expect(edited(OWN, "font-size", "14")).toBe(OWN.replace("font-size = 12", "font-size = 14"));
		expect(edited(OWN, "font-family", "Menlo")).toBe(OWN.replace("= JetBrains Mono", "= Menlo"));
		expect(edited(OWN, "font-size", undefined)).toBe(OWN.replace("font-size = 12\n", ""));
		expect(edited(OWN, "scrollbar", undefined)).toBe(OWN);
	});
	test("a new key goes to the end under one note, with the line ends of the file", () => {
		const once = edited(OWN, "copy-on-select", "clipboard");
		expect(once).toBe(`${OWN}\n# Changed in Atlas settings\ncopy-on-select = clipboard\n`);
		expect(edited(once, "scrollbar", "never").match(/# Changed/g)).toHaveLength(1);
		expect(edited("a = 1\r\n", "b", "2")).toBe("a = 1\r\n\r\n# Changed in Atlas settings\r\nb = 2\r\n");
		expect(edited("", "b", "2")).toBe("# Changed in Atlas settings\nb = 2\n");
	});
	test("fallback fonts stay behind the new one, and the old name of a key is replaced", () => {
		expect(edited("font-family = A\nfont-family = B\n", "font-family", "C")).toBe('font-family = ""\nfont-family = C\nfont-family = B\n');
		expect(edited("scrollback-limit = 5\n", "scrollback-limit-bytes", "9")).toBe("scrollback-limit-bytes = 9\n");
	});
	test("a value cannot smuggle in a second line", () => {
		expect(() => edited(OWN, "font-family", "A\ncommand = evil")).toThrow("more than one line");
	});
});

describe("the file", () => {
	test("is copied aside once, before the first write, and can be put back", () => {
		const h = home({ "bratty/config": OWN });
		chmodSync(h.file, 0o640);
		expect(saveBratty({ "font-size": "12" }, h.file)).toEqual({ changed: false });
		expect(existsSync(backupOf(h.file))).toBe(false);
		expect(saveBratty({ "font-size": "14" }, h.file)).toEqual({ changed: true, backup: backupOf(h.file) });
		expect(saveBratty({ "font-size": "16" }, h.file)).toEqual({ changed: true, backup: undefined });
		expect(readFileSync(backupOf(h.file), "utf8")).toBe(OWN);
		expect(statSync(h.file).mode & 0o777).toBe(0o640);
		restoreBratty(h.file);
		expect(readFileSync(h.file, "utf8")).toBe(OWN);
	});
	test("a link stays a link, and an edit made meanwhile is kept", () => {
		const h = home({ "dots/config": OWN, "bratty/x": "" });
		symlinkSync(join(h.dir, "dots/config"), h.file);
		writeFileSync(join(h.dir, "dots/config"), `${OWN}link-url = false\n`);
		saveBratty({ "font-size": "14" }, h.file);
		expect(readFileSync(join(h.dir, "dots/config"), "utf8")).toBe(`${OWN.replace("= 12", "= 14")}link-url = false\n`);
	});
	test("none yet: it is made, and there is nothing to back up", () => {
		const h = home({});
		expect(saveBratty({ "font-size": "14" }, h.file)).toEqual({ changed: true, backup: undefined });
		expect(readBratty(h.env).get("font-size")).toEqual({ value: "14", own: true });
	});
});

describe("what is in force", () => {
	test("Ghostty's files, then Bratty's, then what they include", () => {
		const h = home({ "ghostty/config": "font-size = 10\nfont-thicken = true\nconfig-file = ?gone\nconfig-file = more/late\n", "ghostty/more/late": "scrollbar = never\n", "bratty/config": `${OWN}scrollbar = system\n` });
		const now = readBratty(h.env);
		expect(now.get("font-size")).toEqual({ value: "12", own: true });
		expect(now.get("font-thicken")).toMatchObject({ value: "true", own: false });
		expect(now.get("scrollbar")).toEqual({ value: "never", own: false, by: "late" });
		expect(now.get("font-family")).toMatchObject({ value: "JetBrains Mono" });
		expect(now.warnings).toEqual(["cursor-color in your config wins over the theme."]);
	});
	test("files that include each other end", () => {
		const h = home({ "bratty/config": "config-file = b\n", "bratty/b": "config-file = config\nfont-size = 9\n" });
		expect(readBratty(h.env).get("font-size")).toEqual({ value: "9", own: false, by: "b" });
	});
});

describe("settings", () => {
	test("each one can be stepped both ways and says its value", () => {
		for (const s of SETTINGS.filter((s) => !s.font)) {
			const next = stepped(s, undefined, 1)!;
			expect([s.key, wrong(s, next), said(s, next).length > 0]).toEqual([s.key, undefined, true]);
			expect(stepped(s, undefined, -1)).toBeDefined();
		}
	});
	test("ranges stop at their ends, aliases read as their option, odd values are left alone", () => {
		expect(stepped(setting("font-size"), "40", 1)).toBe("40");
		expect(wrong(setting("font-size"), "400")).toBe("A number from 6 to 40.");
		expect(said(setting("copy-on-select"), "true")).toBe("On");
		expect(stepped(setting("mouse-scroll-multiplier"), "precision:1,discrete:3", 1)).toBeUndefined();
	});
	test("outside Bratty nothing is run", async () => {
		expect(await reloadBratty({})).toBe("outside");
	});
	test("a Bratty without the command is told apart from one that fails", async () => {
		const h = home({ "old/bratty": "#!/bin/sh\nexit 2\n", "bad/bratty": "#!/bin/sh\nexit 1\n", "new/bratty": '#!/bin/sh\n[ "$1" = reload-config ]\n' });
		for (const [name, answer] of [["old", "old"], ["bad", "failed"], ["new", "done"], ["none", "old"]] as const) {
			if (name !== "none") chmodSync(join(h.dir, name, "bratty"), 0o755);
			expect(await reloadBratty({ BRATTY_PANE_ID: "1", PATH: join(h.dir, name) })).toBe(answer);
		}
	});
});

describe("odd files", () => {
	test("made here first: the second write does not keep our own first one as the owner's", () => {
		const { file } = home({ "bratty/x": "" });
		saveBratty({ "font-size": "13" }, file);
		saveBratty({ "font-size": "14" }, file);
		restoreBratty(file);
		expect(readFileSync(file, "utf8")).toBe("");
	});
	test("a link to a file that is not there yet stays a link", () => {
		const { dir, file } = home({ "bratty/x": "" });
		symlinkSync("../dots/config", file);
		saveBratty({ "font-size": "13" }, file);
		expect(lstatSync(file).isSymbolicLink()).toBe(true);
		expect(readFileSync(join(dir, "dots/config"), "utf8")).toContain("font-size = 13");
	});
	test("bytes that are not UTF-8 are kept as they are", () => {
		const { file } = home({ "bratty/config": "" });
		const old = Buffer.concat([Buffer.from("# caf"), Buffer.from([0xe9]), Buffer.from("\nfont-size = 12\n")]);
		writeFileSync(file, old);
		saveBratty({ "font-size": "13", "font-family": "Fonté" }, file);
		const now = readFileSync(file);
		expect(now.indexOf(Buffer.from([0x66, 0xe9, 0x0a]))).toBeGreaterThan(0);
		expect(now.includes(Buffer.from("font-family = Fonté"))).toBe(true);
		restoreBratty(file);
		expect(readFileSync(file).equals(old)).toBe(true);
	});
});

test("a file with mixed line endings keeps every line it does not change", () => {
	expect(edited("a = 1\r\nfont-size = 12\nb = 2\r\nc = 3\n", "font-size", "14")).toBe("a = 1\r\nfont-size = 14\nb = 2\r\nc = 3\n");
	expect(edited("a = 1\r\nb = 2", "font-size", "14")).toBe("a = 1\r\nb = 2\r\n\r\n# Changed in Atlas settings\r\nfont-size = 14\r\n");
	expect(edited("a = 1\r\nfont-size = 12", "font-size", "14")).toBe("a = 1\r\nfont-size = 14");
});
