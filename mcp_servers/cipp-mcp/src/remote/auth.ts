// OAuth for the remote CIPP MCP server: authorization_code + PKCE through the
// SDK's auth(), a file-backed OAuthClientProvider, and a loopback listener.
//
// CIPP quirks (verified live, docs/CHANGELOG.md 2026-10-28): request scope
// "openid profile offline_access https://<host>/user_impersonation", send NO
// `resource` parameter (Entra answers AADSTS9010010), and use the redirect
// http://localhost:<port>/callback (127.0.0.1 gives AADSTS50011).
//
// Tokens live in ~/.atlas/cipp-tokens.json at 0600, not encrypted at rest
// (same trade-off as ninjaone-tokens.json).

import { promises as fs } from 'node:fs';
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import { homedir, platform } from 'node:os';
import { dirname, join } from 'node:path';
import { spawn } from 'node:child_process';
import type { OAuthClientProvider } from '@modelcontextprotocol/sdk/client/auth.js';
import type { OAuthClientInformationMixed, OAuthClientMetadata, OAuthTokens } from '@modelcontextprotocol/sdk/shared/auth.js';

const CALLBACK_PORT = 53683;
const REDIRECT_URI =`http://localhost:${CALLBACK_PORT}/callback`;
const FLOW_TIMEOUT_MS = 5 * 60 * 1000;
export const TOKEN_FILE = join(homedir(), '.atlas', 'cipp-tokens.json');

interface Stored { url: string; clientId: string; tokens: OAuthTokens }

export const scopeFor = (url: string): string =>
  `openid profile offline_access https://${new URL(url).host}/user_impersonation`;

/** Returns the stored tokens only when they were issued for this URL and client id. */
export const matchStored = (s: Stored, url: string, clientId: string): OAuthTokens | undefined =>
  s.url === url && s.clientId === clientId ? s.tokens : undefined;

const isNotFound = (err: unknown): boolean => (err as NodeJS.ErrnoException).code === 'ENOENT';

// The members below are called by the MCP SDK through OAuthClientProvider, which fallow cannot see.
export class CippAuthProvider implements OAuthClientProvider {
  /** Only a sign-in may open a browser; background connects must stay silent. */
  interactive = false;
  authorizationUrl?: URL;
  private verifier = '';

  constructor(private url: string, private clientId: string) {}

  // fallow-ignore-next-line unused-class-member
  get redirectUrl(): string { return REDIRECT_URI; }
  // fallow-ignore-next-line unused-class-member
  get clientMetadata(): OAuthClientMetadata {
    return {
      client_name: 'armada CIPP',
      redirect_uris: [REDIRECT_URI],
      grant_types: ['authorization_code', 'refresh_token'],
      response_types: ['code'],
      token_endpoint_auth_method: 'none',
      scope: scopeFor(this.url),
    };
  }
  // fallow-ignore-next-line unused-class-member
  clientInformation(): OAuthClientInformationMixed { return { client_id: this.clientId }; }
  // fallow-ignore-next-line unused-class-member
  async validateResourceURL(): Promise<undefined> { return undefined; }
  // fallow-ignore-next-line unused-class-member
  saveCodeVerifier(v: string): void { this.verifier = v; }
  // fallow-ignore-next-line unused-class-member
  codeVerifier(): string { return this.verifier; }

  async tokens(): Promise<OAuthTokens | undefined> {
    try {
      return matchStored(JSON.parse(await fs.readFile(TOKEN_FILE, 'utf8')) as Stored, this.url, this.clientId);
    } catch (err) {
      if (isNotFound(err)) return undefined;
      throw err;
    }
  }
  // fallow-ignore-next-line unused-class-member
  async saveTokens(tokens: OAuthTokens): Promise<void> {
    await fs.mkdir(dirname(TOKEN_FILE), { recursive: true, mode: 0o700 });
    const tmp = `${TOKEN_FILE}.tmp`;
    await fs.writeFile(tmp, JSON.stringify({ url: this.url, clientId: this.clientId, tokens }, null, 2), { mode: 0o600 });
    await fs.rename(tmp, TOKEN_FILE);
  }
  // fallow-ignore-next-line unused-class-member
  async redirectToAuthorization(authorizationUrl: URL): Promise<void> {
    if (!this.interactive) return;
    this.authorizationUrl = authorizationUrl;
    openInBrowser(authorizationUrl.toString());
  }
}

export async function clearTokens(): Promise<void> {
  await fs.rm(TOKEN_FILE, { force: true });
}

/** Only http(s) URLs ever reach the OS opener. */
export function httpHref(url: string): string {
  const { protocol, href } = new URL(url);
  if (protocol !== 'https:' && protocol !== 'http:') throw new Error(`Refusing to open non-http(s) URL: ${protocol}`);
  return href;
}

type Opener = [command: string, args: string[]];
const OPENERS = new Map<string, (href: string) => Opener>([
  ['darwin', (href) => ['open', [href]]],
  ['win32', (href) => ['rundll32', ['url.dll,FileProtocolHandler', href]]],
]);

/** OS command that opens href in the default browser; xdg-open for every other platform. */
export const openerCommand = (os: string, href: string): Opener => (OPENERS.get(os) ?? ((h) => ['xdg-open', [h]]))(href);

function openInBrowser(url: string): void {
  const [cmd, args] = openerCommand(platform(), httpHref(url));
  const child = spawn(cmd, args, { detached: true, stdio: 'ignore' });
  child.on('error', () => undefined); // no opener installed: the caller still gets the URL
  child.unref();
}

export type CallbackResult = { kind: 'ignore' } | { kind: 'code'; code: string } | { kind: 'error'; message: string };

const failureMessage = (params: URLSearchParams): string => {
  const err = params.get('error');
  return err ? `OAuth error: ${err} ${params.get('error_description') ?? ''}` : 'OAuth callback missing code';
};

const codeOf = (params: URLSearchParams): string | undefined => {
  const code = params.get('code');
  return !params.get('error') && code ? code : undefined;
};

/** Classifies a request to the loopback listener: not our path, a usable code, or a failure. */
export function parseCallback(reqUrl: string | undefined): CallbackResult {
  const u = new URL(reqUrl ?? '/', `http://localhost:${CALLBACK_PORT}`);
  if (u.pathname !== '/callback') return { kind: 'ignore' };
  const code = codeOf(u.searchParams);
  return code ? { kind: 'code', code } : { kind: 'error', message: failureMessage(u.searchParams) };
}

function respond(res: ServerResponse, ok: boolean): void {
  res.writeHead(ok ? 200 : 400, { 'Content-Type': 'text/plain; charset=utf-8' });
  res.end(ok ? 'Signed in to CIPP. You can close this tab.' : 'CIPP sign-in failed. You can close this tab.');
}

/** Resolves with the authorization code from the loopback redirect (listens on 127.0.0.1 and ::1: "localhost" may resolve to either). */
export function listenForCode(): Promise<{ code: string }> {
  return new Promise((resolve, reject) => {
    const servers: Server[] = [];
    const finish = (): void => { clearTimeout(timer); setTimeout(() => servers.forEach((s) => s.close()), 100); };
    const timer = setTimeout(() => {
      servers.forEach((s) => s.close());
      reject(new Error(`Sign-in timed out after ${FLOW_TIMEOUT_MS / 1000}s with no callback`));
    }, FLOW_TIMEOUT_MS);
    const handler = (req: IncomingMessage, res: ServerResponse): void => {
      const result = parseCallback(req.url);
      if (result.kind === 'ignore') { res.writeHead(404).end(); return; }
      respond(res, result.kind === 'code');
      finish();
      if (result.kind === 'code') resolve({ code: result.code });
      else reject(new Error(result.message));
    };
    for (const host of ['127.0.0.1', '::1']) {
      const server = createServer(handler);
      servers.push(server);
      server.on('error', (e) => {
        // IPv6 loopback may be absent; only fail when the IPv4 listener cannot bind.
        if (host !== '127.0.0.1') return;
        clearTimeout(timer);
        reject(new Error(`Could not bind ${REDIRECT_URI}: ${e.message}. Free port ${CALLBACK_PORT} (lsof -i :${CALLBACK_PORT}) and retry.`));
      });
      server.listen(CALLBACK_PORT, host);
    }
  });
}
