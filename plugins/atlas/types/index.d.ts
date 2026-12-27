// The Atlas mod's slots in Claude Code's `$.state`: they survive a hot reload of the mod's code. The picture of the session
// itself is kept in mod/host/feed.ts and built again from the run folder.
declare module 'claude-code' {
	interface PluginState {
		atlas: {
			/** Counts redraws: the card and the board read it, so a write draws them again. */
			frame: number;
			/** Somebody looks at this session (not `-p`, not the SDK). */
			interactive: boolean;
		};
	}
}
export {};
