import {boundedBody} from '@/lib/bridge';
import {configuredMcpIssuer, configuredMcpResources, mcpRoleForResource, mcpScopes, parseMcpTokenForm} from '@/lib/mcp-oauth';
import {authorizeAPI, configuredAPI} from '@/lib/private-api';

const responseHeaders = {
  'cache-control': 'no-store',
  'pragma': 'no-cache',
  'referrer-policy': 'no-referrer',
};
const tokenErrors = {
  invalid_request: 'Send the authorization code and matching PKCE fields.',
  invalid_grant: 'Start a new connection in your assistant.',
  invalid_target: 'Use the MCP resource for this authorization.',
  unsupported_grant_type: 'Only the authorization code grant is supported.',
  temporarily_unavailable: 'Wait briefly before trying again.',
  server_error: 'The token exchange could not be completed.',
} as const;
const exchangeErrors = new Set(['invalid_request', 'invalid_grant', 'invalid_target', 'unsupported_grant_type']);
const grantRecovery = new Set(['Start a new demo and connect again.', 'Disconnect an assistant in this demo before connecting another.']);
const maxFormBytes = 4096;
const maxConcurrentExchanges = 8;
const exchangeTimeout = 10_000;
let activeExchanges = 0;

function oauthError(error: keyof typeof tokenErrors, status = 400, description: string = tokenErrors[error]) {
  const headers = error === 'temporarily_unavailable' ? {...responseHeaders, 'retry-after': '2'} : responseHeaders;
  return Response.json({error, error_description: description}, {status, headers});
}

function mediaType(value: string | null, expected: string) {
  return Boolean(value && !value.includes(',') && value.split(';', 1)[0].trim().toLowerCase() === expected);
}

export async function POST(request: Request) {
  const resources = configuredMcpResources(
    process.env.CHOREOGRAPH_MCP_RESOURCE, process.env.CHOREOGRAPH_ORIGIN, process.env.CHOREOGRAPH_MCP_RELAY_ENDPOINT,
  );
  if (!resources.customer) return oauthError('invalid_target', 404);
  const secret = process.env.CHOREOGRAPH_BRIDGE_SECRET;
  if (!secret) return oauthError('server_error', 503);

  let issuer: string;
  try {
    issuer = configuredMcpIssuer(process.env.CHOREOGRAPH_ORIGIN ?? 'http://127.0.0.1:45860');
  } catch {
    return oauthError('server_error', 503);
  }

  const requestUrl = new URL(request.url);
  const length = request.headers.get('content-length');
  if (requestUrl.origin !== issuer || requestUrl.search || requestUrl.hash ||
    !mediaType(request.headers.get('content-type'), 'application/x-www-form-urlencoded') ||
    (length !== null && (!/^\d{1,10}$/.test(length) || Number(length) > maxFormBytes))) {
    return oauthError('invalid_request');
  }
  if (activeExchanges >= maxConcurrentExchanges) return oauthError('temporarily_unavailable', 503);

  activeExchanges++;
  try {
    const deadline = performance.now() + exchangeTimeout;
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(exchangeTimeout)]);
    const remainingBodyTime = () => Math.min(5_000, Math.max(0, deadline - performance.now()));
    const checkDeadline = () => {
      signal.throwIfAborted();
      if (performance.now() >= deadline) throw new Error('MCP_TOKEN_DEADLINE');
    };
    let form: ReturnType<typeof parseMcpTokenForm>;
    try {
      if (signal.aborted) return oauthError('invalid_request');
      const input = await boundedBody(request.body, maxFormBytes, remainingBodyTime());
      form = parseMcpTokenForm(new TextDecoder('utf-8', {fatal: true}).decode(input));
    } catch {
      return oauthError('invalid_request');
    }
    if (form.error) return oauthError(form.error);
    const {payload} = form;
    const role = mcpRoleForResource(resources, payload.resource);
    if (!role) return oauthError('invalid_target');
    checkDeadline();

    const api = configuredAPI();
    // The private hop only carries application credentials and selected OAuth fields.
    const headers = new Headers({'content-type': 'application/json', origin: issuer, 'x-choreograph-bridge': secret});
    await authorizeAPI(headers, api);
    checkDeadline();
    const upstream = await fetch(new URL('/v1/mcp/token', api), {
      method: 'POST', headers, body: JSON.stringify(payload), cache: 'no-store', redirect: 'error',
      signal,
    });
    if (upstream.status === 429 || upstream.status === 503) {
      void upstream.body?.cancel().catch(() => {});
      return oauthError('temporarily_unavailable', 503);
    }
    if (![200,400].includes(upstream.status) || !mediaType(upstream.headers.get('content-type'), 'application/json')) {
      void upstream.body?.cancel().catch(() => {});
      return oauthError('server_error', 503);
    }
    const bytes = await boundedBody(upstream.body, 8192, remainingBodyTime());
    checkDeadline();
    const value: unknown = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
    if (!value || typeof value !== 'object' || Array.isArray(value)) return oauthError('server_error', 503);
    const result = value as Record<string, unknown>;
    if (upstream.status === 400 && typeof result.error === 'string' && exchangeErrors.has(result.error)) {
      const description = result.error === 'invalid_grant' && typeof result.error_description === 'string' &&
        grantRecovery.has(result.error_description) ? result.error_description : undefined;
      return oauthError(result.error as keyof typeof tokenErrors, 400, description);
    }
    if (upstream.status !== 200 || typeof result?.access_token !== 'string' || !/^[A-Za-z0-9_-]{64}$/.test(result.access_token) ||
      result.token_type !== 'Bearer' || result.scope !== mcpScopes[role] || typeof result.expires_in !== 'number' ||
      !Number.isSafeInteger(result.expires_in) || result.expires_in < 1) {
      return oauthError('server_error', 503);
    }
    return Response.json({access_token:result.access_token, token_type:result.token_type, expires_in:result.expires_in, scope:result.scope}, {headers:responseHeaders});
  } catch {
    return oauthError('server_error', 503);
  } finally {
    activeExchanges--;
  }
}
