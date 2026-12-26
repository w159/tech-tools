// The subscription limits that Pi's provider answers carry.

/** Anthropic answers a subscription request with the used share of each window; other providers and API keys send nothing. */
export const limitsOf = (headers: Record<string, string>): { label: string; percent: number }[] =>
	["5h", "7d"].flatMap((label) => {
		const used = Number.parseFloat(headers[`anthropic-ratelimit-unified-${label}-utilization`] ?? "");
		return Number.isFinite(used) ? [{ label, percent: Math.round(used * 100) }] : [];
	});
