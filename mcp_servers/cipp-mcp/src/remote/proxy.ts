// Stdio MCP server that bridges to the remote CIPP MCP server (streamable HTTP).
// It always starts: with no URL or no sign-in it lists only the local tools
// (cipp_status, cipp_sign_in, cipp_sign_out) and reports the state in cipp_status.

import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { auth } from '@modelcontextprotocol/sdk/client/auth.js';
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js';
import { CallToolRequestSchema, ListToolsRequestSchema, type CallToolResult, type Tool } from '@modelcontextprotocol/sdk/types.js';
import { CippAuthProvider, TOKEN_FILE, clearTokens, listenForCode, scopeFor } from './auth.js';
import type { RemoteConfig } from './config.js';
import { authLine, describeNotConfigured, errMessage, signInResult, text } from './format.js';

const LOCAL_TOOLS: Tool[] = [
  {
    name: 'cipp_status',
    description:
      'Show CIPP connector status: configured MCP URL state, sign-in state and whether the remote CIPP MCP server is reachable. Runs without credentials; use first when CIPP tools are missing.',
    inputSchema: { type: 'object', properties: {} },
    annotations: { title: 'CIPP status', readOnlyHint: true },
  },
  {
    name: 'cipp_sign_in',
    description:
      'Sign in to CIPP: opens the browser for the Microsoft sign-in (authorization_code + PKCE, loopback redirect on port 53683), stores the token in ~/.atlas/cipp-tokens.json, then lists the remote CIPP tools. Blocks up to 5 minutes. Every CIPP call then runs with your own CIPP role.',
    inputSchema: { type: 'object', properties: {} },
    annotations: { title: 'CIPP sign in', readOnlyHint: false, destructiveHint: false, openWorldHint: true },
  },
  {
    name: 'cipp_sign_out',
    description:
      'DESTRUCTIVE: Forget the stored CIPP token (deletes ~/.atlas/cipp-tokens.json). After sign-out, call cipp_sign_in and finish the browser flow again before any CIPP tool works.',
    inputSchema: { type: 'object', properties: {} },
    annotations: { title: 'CIPP sign out', readOnlyHint: false, destructiveHint: true },
  },
];
const LOCAL_NAMES = new Set(LOCAL_TOOLS.map((t) => t.name));

export async function runRemoteProxy(cfg: Extract<RemoteConfig, { state: 'ok' }>, version: string): Promise<void> {
  const provider = new CippAuthProvider(cfg.url, cfg.clientId);
  let client: Client | undefined;
  let lastError = '';

  const server = new Server(
    { name: 'cipp-mcp', version },
    { capabilities: { tools: { listChanged: true } } },
  );

  async function connect(): Promise<Client | undefined> {
    if (client) return client;
    const c = new Client({ name: 'armada-cipp-proxy', version });
    try {
      await c.connect(new StreamableHTTPClientTransport(new URL(cfg.url), { authProvider: provider }));
      client = c;
      lastError = '';
      return c;
    } catch (err) {
      lastError = errMessage(err);
      await c.close().catch(() => undefined);
      return undefined;
    }
  }

  async function resetClient(): Promise<void> {
    await client?.close().catch(() => undefined);
    client = undefined;
  }

  /** Runs the browser flow; a second auth() call exchanges the code the loopback listener received. */
  async function authorize(): Promise<void> {
    const scope = scopeFor(cfg.url);
    const codePromise = listenForCode();
    codePromise.catch(() => undefined); // surfaced below; avoid an unhandled rejection if auth() throws first
    if ((await auth(provider, { serverUrl: cfg.url, scope })) !== 'REDIRECT') return;
    const { code } = await codePromise;
    await auth(provider, { serverUrl: cfg.url, scope, authorizationCode: code });
  }

  async function signIn(): Promise<CallToolResult> {
    provider.interactive = true;
    try {
      await authorize();
      await resetClient();
      const c = await connect();
      await server.sendToolListChanged();
      return signInResult(!!c, lastError, TOKEN_FILE);
    } catch (err) {
      return text(`CIPP sign-in failed: ${errMessage(err)}`, true);
    } finally {
      provider.interactive = false;
    }
  }

  async function signOut(): Promise<CallToolResult> {
    await resetClient();
    await clearTokens();
    await server.sendToolListChanged();
    return text('Signed out of CIPP. Stored token deleted; call cipp_sign_in to sign in again.');
  }

  async function status(): Promise<CallToolResult> {
    const signedIn = !!(await provider.tokens());
    const c = await connect();
    return text(
      [
        'CIPP MCP Server Status',
        '',
        `Remote CIPP MCP URL: ${new URL(cfg.url).origin}${new URL(cfg.url).pathname} (configured)`,
        `OAuth client id: ${cfg.clientId}`,
        `Token file: ${signedIn ? 'present' : 'absent'} (${TOKEN_FILE})`,
        `Auth check: ${authLine(!!c, signedIn, lastError)}`,
      ].join('\n'),
      !c && signedIn,
    );
  }

  server.setRequestHandler(ListToolsRequestSchema, async () => {
    const c = await connect();
    let remote: Tool[] = [];
    if (c) {
      try {
        remote = (await c.listTools()).tools.filter((t) => !LOCAL_NAMES.has(t.name));
      } catch (err) {
        lastError = errMessage(err);
      }
    }
    return { tools: [...LOCAL_TOOLS, ...remote] };
  });

  async function forwardToRemote(name: string, args: Record<string, unknown> | undefined): Promise<CallToolResult> {
    const c = await connect();
    if (!c) return text(`CIPP remote unavailable (${lastError || 'not signed in'}). Call cipp_status, then cipp_sign_in.`, true);
    try {
      return (await c.callTool({ name, arguments: args })) as CallToolResult;
    } catch (err) {
      return text(`CIPP call failed: ${errMessage(err)}`, true);
    }
  }

  const localHandlers = new Map<string, () => Promise<CallToolResult>>([
    ['cipp_status', status],
    ['cipp_sign_in', signIn],
    ['cipp_sign_out', signOut],
  ]);

  server.setRequestHandler(CallToolRequestSchema, async (req) => {
    const { name, arguments: args } = req.params;
    const local = localHandlers.get(name);
    return local ? local() : forwardToRemote(name, args);
  });

  await server.connect(new StdioServerTransport());
}

/** A configured but unusable URL (not https / unparsable): start anyway and explain it in cipp_status. */
export async function runInvalidUrlStub(cfg: RemoteConfig, version: string): Promise<void> {
  const server = new Server({ name: 'cipp-mcp', version }, { capabilities: { tools: {} } });
  server.setRequestHandler(ListToolsRequestSchema, async () => ({ tools: [LOCAL_TOOLS[0]] }));
  server.setRequestHandler(CallToolRequestSchema, async () => text(describeNotConfigured(cfg)));
  await server.connect(new StdioServerTransport());
}
