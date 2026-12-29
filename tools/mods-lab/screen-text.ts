// Lab only: writes what Pi has on screen, and what each frame cost, to $ATLAS_LAB_SCREEN, for a terminal that cannot be
// asked for its text. Loaded beside Atlas with `-e`; never part of the package.
import { writeFileSync } from "node:fs";

const plain = (line: string) => line.replace(/\x1b_[^\x1b]*\x1b\\|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]/g, "");

export default function (pi: any) {
	const file = process.env.ATLAS_LAB_SCREEN;
	if (!file) return;
	let timer: ReturnType<typeof setInterval> | undefined;
	pi.on("session_start", (_event: any, ctx: any) => {
		if (ctx.mode !== "tui") return;
		clearInterval(timer);
		ctx.ui.setWidget("lab", (tui: any) => {
			const frames: number[] = (tui.labFrames ??= []); // kept when another session is opened
			if (!tui.labTimed && typeof tui.doRender === "function") {
				const draw = tui.doRender.bind(tui);
				tui.labTimed = true;
				tui.doRender = () => {
					const from = performance.now();
					draw();
					frames.push(performance.now() - from);
					if (frames.length > 500) frames.shift();
				};
			}
			let last = "";
			timer = setInterval(() => {
				const lines = (tui.getScreenLines?.() ?? []).map(plain);
				const text = JSON.stringify({ lines, columns: tui.terminal.columns, rows: tui.terminal.rows, frames });
				if (text !== last) writeFileSync(file, (last = text));
			}, 200);
			return { render: () => [], invalidate() {} };
		});
		ctx.ui.setWidget("lab", undefined);
	});
	pi.on("session_shutdown", () => clearInterval(timer));
}
