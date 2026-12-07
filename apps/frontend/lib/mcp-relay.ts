import {boundedBody} from './bridge.ts';
import {configuredMcpIssuer, configuredMcpResources} from './mcp-oauth.ts';
import {authorizeAPI, configuredAPI} from './private-api.ts';

const resourcePath = '/mcp';
const metadataPath = '/.well-known/oauth-protected-resource/mcp';
const maxBody = 16_384;
const requestHeaders = ['accept', 'authorization', 'content-type', 'last-event-id', 'mcp-protocol-version', 'mcp-session-id'];
const responseHeaders = ['allow', 'content-type', 'retry-after', 'www-authenticate', 'mcp-protocol-version', 'mcp-session-id'];

function problem(status: number, code: string, headers?: Record<string, string>) {
  return Response.json({code}, {status, headers: {'cache-control': 'no-store', ...headers}});
}

function configuredRelay(values: NodeJS.ProcessEnv) {
  if (!values.CHOREOGRAPH_MCP_RESOURCE || !values.CHOREOGRAPH_ORIGIN) return null;
  const issuer = configuredMcpIssuer(values.CHOREOGRAPH_ORIGIN);
  const resources = configuredMcpResources(values.CHOREOGRAPH_MCP_RESOURCE, issuer, values.CHOREOGRAPH_MCP_RELAY_ENDPOINT);
  const hosted = issuer.startsWith('https://');
  if (hosted ? resources.customer !== issuer + resourcePath : !resources.relay) return null;
  const upstream = configuredAPI(values);
  const secret = values.CHOREOGRAPH_BRIDGE_SECRET;
  if (!secret || (hosted && (upstream.protocol !== 'https:' || !upstream.hostname.endsWith('.run.app') ||
    values.CHOREOGRAPH_API_AUTH !== 'google')) || (!hosted && upstream.protocol !== 'http:')) {
    throw Error('MCP_RELAY_CONFIGURATION_INVALID');
  }
  return {issuer, upstream, secret};
}

type RelayPath = typeof resourcePath | typeof metadataPath | `${typeof resourcePath | typeof metadataPath}/business`;

export function createMcpRelay(path: RelayPath) {
  const metadata = path === metadataPath || path === `${metadataPath}/business`;
  const methods = metadata ? ['GET', 'HEAD'] : ['GET', 'POST', 'DELETE'];
  return async (request: Request) => {
    if (!methods.includes(request.method)) return problem(405, 'MCP_METHOD_INVALID', {allow: methods.join(', ')});
    try {
      const config = configuredRelay(process.env);
      if (!config) return problem(404, 'MCP_UNAVAILABLE');
      const {issuer, upstream, secret} = config;
      const url = new URL(request.url);
      if (url.origin !== issuer || request.headers.get('host') !== url.host) return problem(421, 'MCP_HOST_INVALID');
      if (url.pathname !== path || url.search) return problem(400, 'MCP_REQUEST_INVALID');
      const origin = request.headers.get('origin');
      if (origin !== null && origin !== issuer) return problem(403, 'MCP_ORIGIN_INVALID');

      const length = request.headers.get('content-length');
      if (length !== null && !/^\d{1,9}$/.test(length)) return problem(400, 'MCP_HEADER_INVALID');
      if (length !== null && Number(length) > maxBody) return problem(413, 'MCP_BODY_LIMIT');
      if (request.method !== 'POST' && (request.body || Number(length))) return problem(400, 'MCP_BODY_INVALID');

      const signal = AbortSignal.any([request.signal, AbortSignal.timeout(15_000)]);
      signal.throwIfAborted();
      let body: Uint8Array<ArrayBuffer> | undefined;
      if (request.method === 'POST') body = await boundedBody(request.body, maxBody, 5_000);
      const headers = new Headers({origin: issuer, 'x-choreograph-bridge': secret});
      for (const name of requestHeaders) {
        const value = request.headers.get(name);
        if (value !== null && !(metadata && name === 'authorization')) headers.set(name, value);
      }
      await authorizeAPI(headers, upstream, process.env, 'x-serverless-authorization');
      signal.throwIfAborted();
      const target = new URL(path, upstream);
      const result = await fetch(target, {method: request.method, body, headers, redirect: 'error', cache: 'no-store', signal});
      const bodyless = request.method === 'HEAD' || result.status === 202 || result.status === 204;
      if (bodyless) void result.body?.cancel().catch(() => {});
      const mediaType = result.headers.get('content-type')?.split(';', 1)[0].trim().toLowerCase();
      if (!bodyless && result.body && mediaType !== 'application/json' && mediaType !== 'text/event-stream') {
        void result.body.cancel().catch(() => {});
        return problem(503, 'MCP_UNAVAILABLE');
      }
      const outgoing = new Headers({'cache-control': 'no-store'});
      for (const name of responseHeaders) {
        const value = result.headers.get(name);
        if (value !== null) outgoing.set(name, value);
      }
      return new Response(bodyless ? null : result.body, {status: result.status, headers: outgoing});
    } catch (error) {
      if (error instanceof Error && error.message === 'BODY_TOO_LARGE') return problem(413, 'MCP_BODY_LIMIT');
      if (error instanceof Error && error.message === 'BODY_TIMEOUT') return problem(408, 'MCP_BODY_TIMEOUT');
      return problem(503, 'MCP_UNAVAILABLE');
    }
  };
}
