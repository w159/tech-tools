import { resolveRemoteConfig, DEFAULT_CLIENT_ID } from '../src/remote/config.js';

describe('resolveRemoteConfig', () => {
  it('is unset for empty and literal ${...} values', () => {
    expect(resolveRemoteConfig({}).state).toBe('unset');
    expect(resolveRemoteConfig({ ARMADA_CIPP_URL_CONFIG: '' }).state).toBe('unset');
    expect(resolveRemoteConfig({ ARMADA_CIPP_URL_CONFIG: '${user_config.cipp_mcp_url}' }).state).toBe('unset');
  });

  it('falls back to ambient CIPP_MCP_URL / CIPP_CLIENT_ID when the config value is a literal', () => {
    const r = resolveRemoteConfig({
      ARMADA_CIPP_URL_CONFIG: '${user_config.cipp_mcp_url}',
      ARMADA_CIPP_CLIENT_ID_CONFIG: '${user_config.cipp_client_id}',
      CIPP_MCP_URL: 'https://cipp.example.com/api/ExecMcp',
      CIPP_CLIENT_ID: 'abc',
    });
    expect(r).toEqual({ state: 'ok', url: 'https://cipp.example.com/api/ExecMcp', clientId: 'abc' });
  });

  it('prefers the plugin config value and defaults the client id', () => {
    const r = resolveRemoteConfig({ ARMADA_CIPP_URL_CONFIG: 'https://a.example.com/x', CIPP_MCP_URL: 'https://b.example.com/x' });
    expect(r).toEqual({ state: 'ok', url: 'https://a.example.com/x', clientId: DEFAULT_CLIENT_ID });
  });

  it('rejects non-https and unparsable URLs without throwing', () => {
    expect(resolveRemoteConfig({ CIPP_MCP_URL: 'http://cipp.example.com/x' }).state).toBe('invalid');
    expect(resolveRemoteConfig({ CIPP_MCP_URL: 'not a url' }).state).toBe('invalid');
  });
});
