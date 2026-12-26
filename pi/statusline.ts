// What Pi's own footer says about Atlas when the card is switched off (ATLAS_CARD=off), and the subscription limits
// Pi's provider answers carry. The footer already shows the folder, branch, tokens, cost, context and model.
import type { View } from "../plugins/atlas/mod/ui/model.ts";
import { clock } from "../plugins/atlas/mod/ui/words.ts";

/** Anthropic answers a subscription request with the used share of each window; other providers and API keys send nothing. */
export const limitsOf = (headers: Record<string, string>): { label: string; percent: number }[] =>
	["5h", "7d"].flatMap((label) => {
		const used = Number.parseFloat(headers[`anthropic-ratelimit-unified-${label}-utilization`] ?? "");
		return Number.isFinite(used) ? [{ label, percent: Math.round(used * 100) }] : [];
	});

export const statusOf = (v: View): string =>
	[
		v.word && `Atlas ${v.word}`,
		v.word && v.phase,
		v.plan.length ? `${v.planDone}/${v.plan.length} steps` : "",
		v.secs !== undefined ? clock(v.secs) : "",
		v.problems.length ? `${v.problems.length} open` : "",
		v.limits.map((l) => `${l.label} ${l.percent}%`).join(" "),
	]
		.filter(Boolean)
		.join(" | ");
