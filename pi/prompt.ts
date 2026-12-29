// The prompt of Atlas on Pi: a soft raised field with one mark, in the Bratty workspace's color where there is one, and
// words that say what it is for while it is empty. '/' opens the command deck, and other screens run commands through
// the submit it lends them (kit.ts submitLine).
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { pictureNow } from "./board.ts";
import { edges, walled } from "./frame.ts";
import { lendSubmit, paint, workspaceHex } from "./kit.ts";
import { can, mix, tokens } from "./look.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Items = { value: string; label: string; description?: string }[];
type Deck = { openDeck(ctx: ExtensionContext, pi: ExtensionAPI, source: { items(): Promise<Items> }, seed?: string): void | Promise<unknown>; noteUse(name: string): void };
export type Deps = { agent?: () => Promise<any>; tui?: () => Promise<any>; deck?: () => Promise<Deck> };

const EMPTY = "Ask for a change, a fix or an answer";
const ASKED = "Answer, or say it another way";
/** Cells left of the text: the edge, a blank one, the mark, a blank one. */
const LEFT = 4;
/** And right of it: a blank one and the edge. */
const RIGHT = 2;

export function registerPrompt(view: View, pi: ExtensionAPI, deps: Deps = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_PROMPT")) return;
	const loadDeck = deps.deck ?? (() => import("./deck.ts" as string) as Promise<Deck>);

	view.on("session_start", async (_event, ctx) => {
		// Imported here: only Pi itself is sure to resolve these packages, and the adapter must load without them.
		const { CustomEditor } = await (deps.agent ?? (() => import("@earendil-works/pi-coding-agent")))();
		const tui = await (deps.tui ?? (() => import("@earendil-works/pi-tui")))();
		const { visibleWidth, truncateToWidth } = tui;

		class PromptBox extends CustomEditor {
			private hiddenTop = 0;
			private hiddenBottom = 0;
			/** A '/' waiting for the deck; more input before it opens means the owner is typing a command. */
			private slash: object | undefined;
			private keys = 0;

			constructor(...args: any[]) {
				super(...args);
				const self = this as any;
				const submit = self.submitValue.bind(this);
				self.submitValue = () => {
					const name = /^\/([^\s/]+)(\s|$)/.exec(String(self.getExpandedText()).trim())?.[1];
					submit();
					if (name && !knobOff("ATLAS_PI_DECK")) void loadDeck().then((deck) => deck.noteUse(name)).catch(() => {});
				};
			}

			renderTopBorder(_width: number, hidden: number) {
				this.hiddenTop = hidden;
				return "";
			}
			renderBottomBorder(_width: number, hidden: number) {
				this.hiddenBottom = hidden;
				return "";
			}
			render(width: number): string[] {
				if (width <= LEFT + RIGHT + 4) return super.render(width);
				try {
					const inner = width - LEFT - RIGHT;
					const lines: string[] = super.render(inner);
					const count: number = (this as any).renderedVisibleLineCount ?? lines.length - 2;
					const typed = String((this as any).getText());
					const bash = typed.trimStart().startsWith("!");
					const t = tokens();
					const fill = mix(t.bg, t.text, t.dark ? 0.085 : 0.055);
					const mark = paint(bash ? "$" : "❯", { ink: bash ? "ok" : (workspaceHex() ?? "accent"), bold: true });
					const { color, ascii } = can();
					const [top, bottom] = color ? edges(width, fill) : ["─", "─"].map((c) => (ascii ? "-" : c).repeat(width));
					const more = (text: string, edge: string) => (text ? `${truncateToWidth(edge, Math.max(0, width - visibleWidth(text) - 3), "")}${paint(text, { ink: "faint" })}` : edge);
					const body = lines.slice(1, count + 1).map((line, i) => {
						const words = !typed && i === 0 ? this.hint(line, inner) : line;
						const full = ` ${i === 0 && !this.hiddenTop ? mark : " "} ${words}`;
						return color ? walled(full, width, fill, visibleWidth) : ` ${full}`;
					});
					return [
						more(this.hiddenTop > 0 ? ` ${this.hiddenTop} more above ` : "", top!),
						...body,
						more(this.hiddenBottom > 0 ? ` ${this.hiddenBottom} more below ` : "", bottom!),
						...lines.slice(count + 2).map((line) => `${" ".repeat(LEFT)}${line}`),
					].map((line) => (visibleWidth(line) > width ? truncateToWidth(line, width, "") : line));
				} catch {
					return super.render(width);
				}
			}
			/** The empty line with its cursor, and what the field is for behind it. */
			private hint(line: string, width: number): string {
				const cursor = line.trimEnd();
				const room = width - visibleWidth(cursor) - 1;
				return room < 8 ? line : `${cursor} ${paint(truncateToWidth(pictureNow()?.status === "waiting" ? ASKED : EMPTY, room, "…"), { ink: "faint" })}`;
			}
			handleMouse(event: any) {
				return super.handleMouse({ ...event, x: Math.max(0, event.x - LEFT), width: Math.max(1, event.width - LEFT - RIGHT) });
			}

			private typeSlash() {
				this.slash = undefined;
				super.handleInput("/");
			}
			private openCommands() {
				const fail = () => {
					if ((this as any).getText()) return;
					this.typeSlash();
					(this as any).tui?.requestRender();
				};
				if (knobOff("ATLAS_PI_DECK")) return fail();
				const waiting = (this.slash = {});
				const items = async (): Promise<Items> => {
					const found = await (this as any).autocompleteProvider?.getSuggestions(["/"], 0, 1, { signal: new AbortController().signal });
					return found?.items ?? [];
				};
				void loadDeck()
					.then(async (deck) => {
						if (this.slash !== waiting) return; // typed on: the characters are already in the editor
						this.slash = undefined;
						await deck.openDeck(ctx, pi, { items });
					})
					.catch(() => {
						if (this.slash === waiting || this.slash === undefined) fail();
					});
			}
			handleInput(data: string) {
				this.keys++;
				if (this.slash) this.typeSlash(); // fast typed or pasted
				const slash = data === "/" || tui.decodeKittyPrintable?.(data) === "/";
				if (slash && !(this as any).getText() && !knobOff("ATLAS_PI_DECK")) return void this.openCommands();
				super.handleInput(data);
			}

			/** Runs a line the way Enter does and keeps what is being typed. */
			lend(line: string) {
				const self = this as any;
				const draft: string = self.getExpandedText();
				const at = this.keys;
				const restore = () => {
					if (draft && this.keys === at && !self.getText()) self.setText(draft);
				};
				// Pi's handler clears the editor for most commands, some of them only when they finish.
				const done = self.onSubmit?.(line);
				if (draft) self.setText(draft);
				void Promise.resolve(done).then(restore, restore);
			}
		}

		ctx.ui.setEditorComponent((terminal, theme, keybindings) => {
			const editor = new PromptBox(terminal, theme, keybindings);
			lendSubmit((line) => editor.lend(line));
			return editor as any;
		});
	});
	view.on("session_shutdown", (_event, ctx) => {
		lendSubmit(undefined);
		ctx.ui.setEditorComponent(undefined);
	});
}
