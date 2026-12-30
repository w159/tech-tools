// What the hooks tell the person in a line of the conversation, without the lines a screen of Atlas already shows.
import { problemOf } from "../plugins/atlas/mod/ui/model.ts";
import { knobOff } from "../plugins/atlas/omp/knobs.ts";

let unfinished = false;
/** True once a hook has said that Atlas's setup is not complete; the home screen offers to finish it. */
export const setupOpen = (): boolean => unfinished;

const SHOWN = [
	/^Atlas ready$/,
	// the home screen draws how the last requests went
	/^atlas quality: (recent run scores|this run) /,
	// for the model
	/^atlas contract: reminding the model /,
	// the side panel lists what changed and whether a check passed since
	/^Atlas: code changed; capture any reusable lesson and keep docs\/ in sync\.$/,
];

/** What is left of a hook's message to show; undefined when nothing is. */
export function noticeOf(message: string): string | undefined {
	if (process.env.ATLAS_PI_WORKER || knobOff("ATLAS_QUIET")) return message;
	const setup = /^Atlas ready \(run \S*atlas-setup to complete setup\)/;
	const lines = message.split(/\n| \| (?=atlas \w+: )/).map((line) => {
		const open = /^\[atlas\] completion-gate gave up: it blocked (\d+) times .*?still open: (?:conditions: \S+ )?\(?(.+?)\)?\.?$/.exec(line);
		if (open) return `Atlas sent this back ${open[1]} times and let it go. Still open: ${open[2]!.split(/,\s*/).map((name) => problemOf(name).title.replace(/^./, (c) => c.toLowerCase())).join(", ")}.`;
		if (!setup.test(line) || knobOff("ATLAS_PI_HOME")) return line;
		unfinished = true;
		return line.replace(setup, "Atlas ready");
	});
	return lines.filter((line) => !SHOWN.some((s) => s.test(line.trim()))).join("\n").trim() || undefined;
}
