// The one prompt box of Atlas on Pi: the project in the top border, a prompt mark, the Bratty workspace tint, a hint
// row while empty, '/' opening the command deck, and the submit it lends to the other screens (kit.ts submitLine).
import { basename } from "node:path";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";
import { keyLabel } from "./keys.ts";
import { lendSubmit, paint, type Row, row, submitLine, workspaceHex } from "./kit.ts";

type View = { on(event: string, handler: (event: any, ctx: ExtensionContext) => unknown): void };
type Items = { value: string; label: string; description?: string }[];
type Deck = { openDeck(ctx: ExtensionContext, pi: ExtensionAPI, source: { items(): Promise<Items> }, seed?: string): void | Promise<unknown>; noteUse(name: string): void };
export type Deps = { agent?: () => Promise<any>; tui?: () => Promise<any>; deck?: () => Promise<Deck> };

const MARK = "❯ ";

/** The border tint: the workspace color pulled 35% toward gray so it reads as a tint, not a highlight. */
const tintHex = (hex: string) =>
	`#${[1, 3, 5].map((i) => Math.round(Number.parseInt(hex.slice(i, i + 2), 16) * 0.65 + 110 * 0.35).toString(16).padStart(2, "0")).join("")}`;

export function registerPrompt(view: View, pi: ExtensionAPI, deps: Deps = {}) {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_PI_PROMPT")) return;
	const loadDeck = deps.deck ?? (() => import("./deck.ts" as string) as Promise<Deck>);

	view.on("session_start", async (_event, ctx) => {
		// Imported here: only Pi itself is sure to resolve these packages, and the adapter must load without them.
		const { CustomEditor } = await (deps.agent ?? (() => import("@earendil-works/pi-coding-agent")))();
		const tui = await (deps.tui ?? (() => import("@earendil-works/pi-tui")))();
		const { visibleWidth, truncateToWidth } = tui;
		const project = (basename(ctx.cwd) || ctx.cwd).replace(/[\x00-\x1f\x7f]+/g, " ");

		class PromptBox extends CustomEditor {
			private hiddenTop = 0;
			private hiddenBottom = 0;
			private hints: Row | undefined;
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

			private tint(text: string) {
				const self = this as any;
				// bash mode (a leading "!") keeps Pi's own border color
				const hex = self.getText().trimStart().startsWith("!") ? undefined : workspaceHex();
				return hex ? paint(text, { ink: tintHex(hex) }) : self.borderColor(text);
			}
			renderTopBorder(_width: number, hidden: number) {
				this.hiddenTop = hidden;
				return "";
			}
			renderBottomBorder(_width: number, hidden: number) {
				this.hiddenBottom = hidden;
				return "";
			}
			private top(width: number) {
				const hex = workspaceHex();
				const label = truncateToWidth(project, Math.max(0, width - 8), "…");
				const more = this.hiddenTop > 0 ? ` ↑ ${this.hiddenTop} more ` : "";
				const fill = width - 2 - visibleWidth(label) - 4 - visibleWidth(more);
				return this.tint("──") + ` ${paint("■", { ink: hex ?? "cyan" })} ${paint(label, { ink: "text", bold: true })} ` + this.tint("─".repeat(Math.max(0, fill))) + paint(more, { ink: "soft" });
			}
			private bottom(width: number) {
				this.hints = undefined;
				const more = this.hiddenBottom > 0 ? ` ↓ ${this.hiddenBottom} more ` : "";
				const rest = (cells: number) => this.tint("─".repeat(Math.max(0, cells)));
				if ((this as any).getText() || more) return rest(width - visibleWidth(more)) + paint(more, { ink: "soft" });
				const home = pi.getCommands?.().some((c) => c.name === "home");
				const segments = [
					{ text: "── ", ink: "line" },
					{ text: "/ commands", ink: "cyan", act: () => this.openCommands() },
					...(home ? [{ text: " ── ", ink: "line", drop: 1 }, { text: `${keyLabel("ctrl+alt+h")} home`, ink: "purple", act: () => void submitLine("/home"), drop: 1 }] : []),
					{ text: " " },
				];
				this.hints = row(segments, width, visibleWidth);
				return this.hints.line + rest(width - visibleWidth(this.hints.line));
			}
			render(width: number): string[] {
				const base = (w: number): string[] => super.render(w);
				if (width <= MARK.length + 2) return base(width);
				try {
					const lines = base(width - MARK.length);
					const count: number = (this as any).renderedVisibleLineCount ?? lines.length - 2;
					return lines.map((line, i) => {
						const out = i === 0 ? this.top(width) : i === count + 1 ? this.bottom(width) : i === 1 ? paint(MARK, { ink: "pink", bold: true }) + line : " ".repeat(MARK.length) + line;
						return visibleWidth(out) > width ? truncateToWidth(out, width, "") : out;
					});
				} catch {
					this.hints = undefined;
					return base(width);
				}
			}
			handleMouse(event: any) {
				const count = (this as any).renderedVisibleLineCount;
				if (event.y === count + 1 && event.type === "click" && event.button === "left" && this.hints?.click(event.x)) return { handled: true, focus: true };
				return super.handleMouse({ ...event, x: event.x - MARK.length, width: Math.max(1, event.width - MARK.length) });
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
