import { afterEach, beforeEach, expect, test } from "bun:test";
import { resetBoard, submitLine } from "./kit.ts";
import { registerPrompt } from "./prompt.ts";
import * as helpers from "./tui-stub.ts";

const { visibleWidth } = helpers;

// The parts of Pi's editor that PromptBox builds on: text, submit, the two borders and mouse.
class FakeEditor {
	text = "";
	renderedVisibleLineCount = 1;
	onSubmit?: (text: string) => unknown;
	mouse: any[] = [];
	borderColor = (text: string) => text;
	getText() {
		return this.text;
	}
	getExpandedText() {
		return this.text;
	}
	setText(text: string) {
		this.text = text;
	}
	handleInput(data: string) {
		if (data === "\r") this.submitValue();
		else this.text += data;
	}
	submitValue() {
		const text = this.text;
		this.text = "";
		this.onSubmit?.(text);
	}
	renderTopBorder(_width: number, _hidden: number) {
		return "";
	}
	renderBottomBorder(_width: number, _hidden: number) {
		return "";
	}
	render(width: number) {
		return [this.renderTopBorder(width, 0), this.text.slice(0, width), this.renderBottomBorder(width, 0)];
	}
	handleMouse(event: any) {
		this.mouse.push(event);
		return undefined;
	}
}

beforeEach(() => {
	delete process.env.ATLAS_PI_WORKER;
	resetBoard();
});
afterEach(() => {
	delete process.env.ATLAS_PI_PROMPT;
	delete process.env.ATLAS_PI_DECK;
});

async function mount(options: { commands?: string[]; load?: "missing"; open?: () => void } = {}) {
	const handlers: Record<string, any> = {};
	const opened: any[] = [];
	const used: string[] = [];
	const sent: string[] = [];
	const set: any[] = [];
	const deck = {
		openDeck: async (_ctx: unknown, _pi: unknown, source: any) => {
			options.open?.();
			opened.push(source);
		},
		noteUse: (name: string) => void used.push(name),
	};
	const pi: any = { getCommands: () => (options.commands ?? ["home"]).map((name) => ({ name })) };
	registerPrompt({ on: (name, fn) => void (handlers[name] = fn) }, pi, {
		agent: async () => ({ CustomEditor: FakeEditor }),
		tui: async () => ({ ...helpers, decodeKittyPrintable: (data: string) => (data === "\x1b[47u" ? "/" : undefined) }),
		deck: async () => {
			if (options.load === "missing") throw new Error("no deck");
			return deck;
		},
	});
	const ctx: any = { cwd: "/x/app", ui: { setEditorComponent: (factory: unknown) => set.push(factory) } };
	await handlers.session_start({}, ctx);
	const editor = set[0]({}, {}, {});
	editor.onSubmit = (line: string) => void sent.push(line);
	const lines = (width: number) => editor.render(width).map((line: string) => Bun.stripANSI(line)) as string[];
	return { handlers, ctx, set, editor, opened, used, sent, lines };
}
const settle = () => Bun.sleep(0);

test.each([24, 60, 100, 160])("at %i columns: one raised field, its mark, and what it is for only while empty", async (width) => {
	const { editor, lines } = await mount();
	const empty = lines(width);
	expect(empty).toHaveLength(3);
	expect(empty[1]).toContain("❯ ");
	expect(empty[1]).toContain(width < 60 ? "Ask" : "Ask for a change, a fix or an answer");
	expect(empty.join("\n")).not.toMatch(/ctrl|⌃|commands|app/i); // no keys to learn, no project name: the panel has it
	for (const line of empty) expect(visibleWidth(line)).toBe(width);
	editor.setText("hi");
	expect(lines(width)[1]).toMatch(/❯ hi/);
	expect(lines(width).join("")).not.toContain("Ask");
});

test("very narrow stays inside the width; a shell line has its own mark", async () => {
	const { editor, lines } = await mount();
	for (const width of [2, 8, 20]) for (const line of lines(width)) expect(visibleWidth(line)).toBeLessThanOrEqual(width);
	editor.setText("!ls");
	expect(lines(80)[1]).toContain("$ !ls");
});

test("text scrolled out of the field is counted on its edges", async () => {
	const { editor, lines } = await mount();
	editor.setText("x");
	const pi = FakeEditor.prototype.render;
	FakeEditor.prototype.render = function (width: number) {
		return [this.renderTopBorder(width, 4), "x", this.renderBottomBorder(width, 2)];
	};
	try {
		const [top, , bottom] = lines(60);
		expect(top).toContain("4 more above");
		expect(bottom).toContain("2 more below");
	} finally {
		FakeEditor.prototype.render = pi;
	}
});

test("a click reaches the editor shifted past the mark", async () => {
	const { editor } = await mount();
	editor.handleMouse({ type: "click", button: "left", x: 7, y: 1, width: 100 });
	expect(editor.mouse.at(-1)).toMatchObject({ x: 3, width: 94 });
});

test.each(["/", "\x1b[47u"])("%j on an empty prompt opens the deck with the editor's commands", async (key) => {
	const { editor, opened } = await mount();
	editor.autocompleteProvider = { getSuggestions: async (lines: string[]) => ({ items: [{ value: "model", label: lines[0] }] }) };
	editor.handleInput(key);
	await settle();
	expect(editor.getText()).toBe("");
	expect(await opened[0].items()).toEqual([{ value: "model", label: "/" }]);
});

test("'/' is just typed after other text, with the deck off, missing or failing", async () => {
	const after = await mount();
	after.editor.setText("a");
	after.editor.handleInput("/");
	expect(after.editor.getText()).toBe("a/");

	const broken = () => { throw new Error("broken"); };
	for (const options of [{ load: "missing" as const }, { open: broken }]) {
		const footer = await mount(options);
		footer.editor.handleInput("/");
		await settle();
		expect(footer.editor.getText()).toBe("/");
	}

	process.env.ATLAS_PI_DECK = "off";
	const off = await mount();
	off.editor.handleInput("/");
	expect(off.editor.getText()).toBe("/");
	await settle();
	expect(off.opened).toHaveLength(0);
});

test("a pasted or fast typed command is typed, not turned into the deck", async () => {
	const pasted = await mount();
	pasted.editor.handleInput("/model");
	expect(pasted.editor.getText()).toBe("/model");
	const fast = await mount();
	for (const key of "/mod") fast.editor.handleInput(key);
	await settle();
	expect(fast.editor.getText()).toBe("/mod");
	expect(fast.opened).toHaveLength(0);
});

test("submitted commands are noted for the deck", async () => {
	const { editor, used, sent } = await mount();
	for (const line of ["/model x", "hello", "/usr/bin is a path", "/atlas-panel"]) {
		editor.setText(line);
		editor.handleInput("\r");
	}
	await settle();
	expect(used).toEqual(["model", "atlas-panel"]);
	expect(sent).toHaveLength(4);
});

test("a lent submit runs the line and keeps the draft, even when Pi clears the editor later", async () => {
	const { editor, sent } = await mount();
	editor.setText("half a thought");
	editor.onSubmit = async (line: string) => {
		sent.push(line);
		editor.setText("");
		await Bun.sleep(1);
		editor.setText("");
	};
	expect(submitLine("/session")).toBe(true);
	expect(editor.getText()).toBe("half a thought");
	await Bun.sleep(5);
	expect(editor.getText()).toBe("half a thought");
	expect(sent).toEqual(["/session"]);
});

test("shutdown takes the lent submit and the editor back; the knob and a worker register nothing", async () => {
	const { handlers, ctx, set } = await mount();
	handlers.session_shutdown({}, ctx);
	expect(submitLine("/model")).toBe(false);
	expect(set.at(-1)).toBeUndefined();
	const names: string[] = [];
	const view = { on: (name: string) => void names.push(name) };
	process.env.ATLAS_PI_PROMPT = "off";
	registerPrompt(view, {} as any);
	delete process.env.ATLAS_PI_PROMPT;
	process.env.ATLAS_PI_WORKER = "1";
	registerPrompt(view, {} as any);
	delete process.env.ATLAS_PI_WORKER;
	expect(names).toEqual([]);
});
