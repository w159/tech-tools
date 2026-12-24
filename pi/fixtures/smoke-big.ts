// fallow-ignore-file unused-file -- loaded by path from scripts/pi_tui_smoke.sh, which fallow cannot trace
// Test only (scripts/pi_tui_smoke.sh): a tool that does not cut its own output, so pi/truncate.ts has to.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
	pi.registerTool({
		name: "smoke_big",
		label: "Smoke big",
		description: "Returns more than 50KB of text.",
		parameters: { type: "object", properties: {} } as any,
		async execute() {
			const text = Array.from({ length: 1500 }, (_, i) => `line ${i} ${"x".repeat(60)}`).join("\n");
			return { content: [{ type: "text" as const, text }], details: {} };
		},
	});
}
