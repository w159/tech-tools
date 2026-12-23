// Agent files name a Claude tier (haiku, sonnet, opus). Pi matches a bare `--model haiku` against every provider that
// has credentials, so a lead on one provider could send its workers to another. Resolve each tier on the lead's own
// provider, else use the lead's own model. The answer is published as ATLAS_PI_MODEL_<TIER>, which atlas_mux.py
// already reads for tmux seats, so both kinds of worker follow the same rule and a value the owner set always wins.
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

const TIERS = ["haiku", "sonnet", "opus"];
const variable = (tier: string) => `ATLAS_PI_MODEL_${tier.toUpperCase()}`;

interface Model {
	provider: string;
	id: string;
	name?: string;
}

/** The `--model` value for a tier: a pattern on the lead's provider when it has that tier, else the lead's model. */
export function tierModel(tier: string, lead: Model | undefined, available: readonly Model[]): string {
	if (!lead) return tier;
	const has = available.some((m) => m.provider === lead.provider && `${m.id} ${m.name ?? ""}`.toLowerCase().includes(tier));
	return has ? `${lead.provider}/${tier}` : `${lead.provider}/${lead.id}`;
}

/** The model an agent file's `model:` means in this session; a full id passes through. */
export const agentModel = (model: string) => (TIERS.includes(model) ? process.env[variable(model)] || model : model);

export function registerModels(pi: ExtensionAPI) {
	if (process.env.ATLAS_PI_WORKER) return; // inherited from the lead
	const mine = new Set(TIERS.filter((tier) => !process.env[variable(tier)]));
	const publish = (_event: unknown, ctx: ExtensionContext) => {
		for (const tier of mine) process.env[variable(tier)] = tierModel(tier, ctx.model, ctx.modelRegistry.getAvailable());
	};
	pi.on("session_start", publish);
	pi.on("model_select", publish);
}
