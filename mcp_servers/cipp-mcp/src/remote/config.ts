// Remote CIPP MCP configuration (proxy mode).
//
// Claude Code substitutes ${user_config.*} before launch; omp never does, so
// plugins/armada/.mcp.json passes them under ARMADA_CIPP_*_CONFIG and an omp
// user sets the ambient CIPP_MCP_URL / CIPP_CLIENT_ID instead. An empty value
// or one still starting with "${" counts as unset.

/** Public client id of the CIPP Entra app registration (not a secret). */
export const DEFAULT_CLIENT_ID = 'a0b18b3a-2064-457f-ab94-1fdb5c11ca80';

export type RemoteConfig =
  | { state: 'unset' }
  | { state: 'invalid'; reason: string }
  | { state: 'ok'; url: string; clientId: string };

const usable = (v: string | undefined): string | undefined => {
  const t = v?.trim();
  return t && !t.startsWith('${') ? t : undefined;
};

export function resolveRemoteConfig(env: NodeJS.ProcessEnv = process.env): RemoteConfig {
  const raw = usable(env.ARMADA_CIPP_URL_CONFIG) ?? usable(env.CIPP_MCP_URL);
  if (!raw) return { state: 'unset' };
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    return { state: 'invalid', reason: 'the CIPP MCP URL is not a valid URL' };
  }
  if (url.protocol !== 'https:') {
    return { state: 'invalid', reason: 'the CIPP MCP URL must use https' };
  }
  const clientId = usable(env.ARMADA_CIPP_CLIENT_ID_CONFIG) ?? usable(env.CIPP_CLIENT_ID) ?? DEFAULT_CLIENT_ID;
  return { state: 'ok', url: url.toString(), clientId };
}
