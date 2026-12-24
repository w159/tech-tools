// An agent that another Pi package runs (pi-subagents, pi-extensible-workflows) loads this extension again, often inside
// the lead's own process. It is not the owner's conversation: it keeps the gates and gets nothing else of Atlas's.
const LEAD = Symbol.for("atlas.pi.lead");
const shared = globalThis as { [LEAD]?: string };

/** Ask while the extension loads: Pi shuts the old session down before it loads the next, so a live lead means a child. */
export const isPackageChild = () => Boolean(shared[LEAD]) || (process.env.PI_SUBAGENT_CHILD === "1" && !process.env.ATLAS_PI_WORKER);

export const leadStarted = (session: string) => void (shared[LEAD] = session);
export const leadEnded = () => void delete shared[LEAD];
