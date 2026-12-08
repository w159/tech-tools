// Pure text helpers for the remote CIPP proxy: no SDK or network access, so they unit-test directly.

import type { CallToolResult } from '@modelcontextprotocol/sdk/types.js';
import type { RemoteConfig } from './config.js';

export const text = (t: string, isError = false): CallToolResult => ({ content: [{ type: 'text', text: t }], isError });

export const errMessage = (err: unknown): string => (err instanceof Error ? err.message : String(err));

export function describeNotConfigured(cfg: RemoteConfig): string {
  return [
    'CIPP MCP Server Status',
    '',
    cfg.state === 'invalid' ? `Remote CIPP MCP URL: INVALID - ${cfg.reason}` : 'Remote CIPP MCP URL: NOT CONFIGURED',
    '  Claude Code: set the "CIPP MCP URL" plugin setting (cipp_mcp_url), the /api/ExecMcp endpoint shown on CIPP > Integrations > CIPP-API > MCP.',
    '  omp (does not resolve plugin settings): set CIPP_MCP_URL (and optionally CIPP_CLIENT_ID) in the environment and restart.',
    '  Docs: docs/reference/connectors.md (CIPP).',
    'Auth check: SKIPPED (no URL)',
    '',
    'Only cipp_status is listed until the URL is set and the session is restarted.',
  ].join('\n');
}

/** The "Auth check" value shown by cipp_status. */
export function authLine(connected: boolean, signedIn: boolean, lastError: string): string {
  if (connected) return 'OK (connected to the remote CIPP MCP server)';
  if (signedIn) return `FAILED: ${lastError || 'remote unreachable'} (call cipp_sign_in if the token expired)`;
  return 'NOT SIGNED IN - call cipp_sign_in';
}

/** Result of cipp_sign_in once the OAuth flow finished: success only if the remote accepted the connection. */
export function signInResult(connected: boolean, lastError: string, tokenFile: string): CallToolResult {
  return connected
    ? text(`Signed in to CIPP. Token stored at ${tokenFile}. Remote CIPP tools are available.`)
    : text(`Signed in, but the remote CIPP MCP server did not accept the connection: ${lastError}`, true);
}
