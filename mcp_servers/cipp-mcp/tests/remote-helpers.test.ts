import { httpHref, matchStored, openerCommand, parseCallback } from '../src/remote/auth.js';
import { authLine, describeNotConfigured, errMessage, signInResult, text } from '../src/remote/format.js';

describe('parseCallback', () => {
  it('ignores other paths', () => {
    expect(parseCallback('/favicon.ico')).toEqual({ kind: 'ignore' });
    expect(parseCallback(undefined)).toEqual({ kind: 'ignore' });
  });

  it('returns the code from a clean callback', () => {
    expect(parseCallback('/callback?code=abc&state=x')).toEqual({ kind: 'code', code: 'abc' });
  });

  it('reports the OAuth error and its description', () => {
    expect(parseCallback('/callback?error=access_denied&error_description=nope')).toEqual({
      kind: 'error',
      message: 'OAuth error: access_denied nope',
    });
  });

  it('prefers the error when a code is also present, and flags a missing code', () => {
    expect(parseCallback('/callback?error=x&code=abc')).toEqual({ kind: 'error', message: 'OAuth error: x ' });
    expect(parseCallback('/callback')).toEqual({ kind: 'error', message: 'OAuth callback missing code' });
    expect(parseCallback('/callback?code=')).toEqual({ kind: 'error', message: 'OAuth callback missing code' });
  });
});

describe('browser opener', () => {
  it('accepts only http(s) URLs', () => {
    expect(httpHref('https://login.example.com/a?b=1')).toBe('https://login.example.com/a?b=1');
    expect(() => httpHref('file:///etc/passwd')).toThrow('non-http(s)');
    expect(() => httpHref('not a url')).toThrow();
  });

  it('picks the opener per platform', () => {
    expect(openerCommand('darwin', 'https://a/')).toEqual(['open', ['https://a/']]);
    expect(openerCommand('win32', 'https://a/')).toEqual(['rundll32', ['url.dll,FileProtocolHandler', 'https://a/']]);
    expect(openerCommand('linux', 'https://a/')).toEqual(['xdg-open', ['https://a/']]);
  });
});

describe('matchStored', () => {
  const stored = { url: 'https://c/x', clientId: 'id', tokens: { access_token: 't', token_type: 'Bearer' } };

  it('returns tokens only for the same URL and client id', () => {
    expect(matchStored(stored, 'https://c/x', 'id')).toBe(stored.tokens);
    expect(matchStored(stored, 'https://other/x', 'id')).toBeUndefined();
    expect(matchStored(stored, 'https://c/x', 'other')).toBeUndefined();
  });
});

describe('status text', () => {
  it('maps connection and sign-in state to the auth line', () => {
    expect(authLine(true, true, '')).toMatch(/^OK/);
    expect(authLine(false, true, 'boom')).toBe('FAILED: boom (call cipp_sign_in if the token expired)');
    expect(authLine(false, true, '')).toContain('remote unreachable');
    expect(authLine(false, false, 'boom')).toBe('NOT SIGNED IN - call cipp_sign_in');
  });

  it('flags a sign-in the remote refused as an error', () => {
    expect(signInResult(true, '', '/t.json').isError).toBe(false);
    expect(signInResult(true, '', '/t.json').content).toEqual([expect.objectContaining({ text: expect.stringContaining('/t.json') })]);
    expect(signInResult(false, 'denied', '/t.json')).toMatchObject({ isError: true });
  });

  it('describes unset and invalid URLs', () => {
    expect(describeNotConfigured({ state: 'unset' })).toContain('NOT CONFIGURED');
    expect(describeNotConfigured({ state: 'invalid', reason: 'must be https' })).toContain('INVALID - must be https');
  });

  it('formats errors and text results', () => {
    expect(errMessage(new Error('x'))).toBe('x');
    expect(errMessage('plain')).toBe('plain');
    expect(text('hi', true)).toEqual({ content: [{ type: 'text', text: 'hi' }], isError: true });
  });
});
