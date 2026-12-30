import "./tui-stub.ts";
import { afterEach, expect, test } from "bun:test";
import { foldMessages } from "./screen.ts";

afterEach(() => void delete process.env.ATLAS_PI_THINKING);

/** Pi's message component as far as the patch touches it. */
function components() {
	class AssistantMessageComponent {
		lastMessage: any;
		shown: any;
		updateContent(message: any) {
			this.lastMessage = this.shown = message;
		}
		setHideThinkingBlock(_hide: boolean) {
			this.updateContent(this.lastMessage);
		}
		render() {
			return this.shown.content.map((c: any) => c.text ?? c.thinking);
		}
	}
	return { AssistantMessageComponent };
}
const reply = { role: "assistant", content: [{ type: "thinking", thinking: "hmm" }, { type: "text", text: "The answer." }] };

test("thinking stays out until it is asked for, and the message itself is not changed", () => {
	const pi = components();
	foldMessages(pi as any);
	const shown: any = new pi.AssistantMessageComponent();
	shown.updateContent(reply);
	expect(shown.render(80)).toEqual(["The answer."]);
	expect(shown.lastMessage).toBe(reply);
	shown.setHideThinkingBlock(false); // ctrl+t
	expect(shown.render(80)).toEqual(["hmm", "The answer."]);
	const always = components();
	foldMessages(always as any);
	process.env.ATLAS_PI_THINKING = "on";
	const kept: any = new always.AssistantMessageComponent();
	kept.updateContent(reply);
	expect(kept.render(80)).toEqual(["hmm", "The answer."]);
});

test("after a reload the patch asks the newest load, not the one that is gone", () => {
	const pi = components();
	foldMessages(pi as any);
	const shown: any = new pi.AssistantMessageComponent();
	shown.updateContent(reply);
	// what the same file does when Pi loads it again: Pi's component is patched already, the folding starts over
	(globalThis as any)[Symbol.for("atlas.pi.folded")] = { foldedAway: (m: any) => m === reply, refusalGone: () => false };
	expect(shown.render(80)).toEqual([]);
	foldMessages(pi as any);
	expect(shown.render(80)).toEqual(["The answer."]);
});
