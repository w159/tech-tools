// The Atlas mod's entry: hooks/hooks.json lists this file under "modules" and the host calls `register(on, options)`.
// ATLAS_MOD=off turns every hook into a pass-through (read at the start of a session, host/hooks.ts).
import type { On, PluginOptions } from 'claude-code';
import { register as registerHost } from './host/hooks';

export function register(on: On, options: PluginOptions): Promise<void> {
	return registerHost(on, options);
}
