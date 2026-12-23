// Two omp enforcement modules on Pi's events: the output-token cap of workers and the lean-ctx shell route.
// Pi differs in two ways: its context has no `agent.kind`, and a tool call is rewritten by changing `event.input`.
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { defaultLeanCtxBin, registerShellRoute } from "../plugins/atlas/omp/shell-route.ts";
import { registerWorkerBudget } from "../plugins/atlas/omp/workers.ts";

export function registerRouting(pi: ExtensionAPI) {
	const kind = process.env.ATLAS_PI_WORKER ? "sub" : "main";
	const host = {
		on(name: string, handler: (event: any, ctx: any) => any) {
			(pi.on as any)(name, async (event: any) => {
				const result = await handler(event, { agent: { kind } });
				if (name !== "tool_call") return result;
				if (result?.input) Object.assign(event.input, result.input);
			});
		},
	} as any;
	registerWorkerBudget(host);
	registerShellRoute(host, { leanCtxBin: () => defaultLeanCtxBin(), activeTools: () => pi.getActiveTools() });
}
