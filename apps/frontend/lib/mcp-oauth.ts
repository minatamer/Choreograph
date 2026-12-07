export const mcpScopes = {customer: 'juniper.customer', business: 'juniper.business'} as const;
export type McpRole = keyof typeof mcpScopes;
const hostedIssuer = 'https://trychoreograph.com';
const hostedResource = `${hostedIssuer}/mcp`;

const loopback = new Set(['127.0.0.1', 'localhost', '[::1]']);

export function isMcpLoopbackUrl(value: string) {
  if (!URL.canParse(value)) return false;
  const url = new URL(value);
  return url.protocol === 'http:' && loopback.has(url.hostname);
}

export function configuredMcpIssuer(origin: string) {
  const issuer = new URL(origin);
  if (
    origin !== issuer.origin ||
    (issuer.protocol !== 'https:' && !(issuer.protocol === 'http:' && loopback.has(issuer.hostname)))
  ) {
    throw new Error('MCP_ISSUER_INVALID');
  }
  return issuer.origin;
}

export function configuredMcpResource(value: string | null | undefined, issuer?: string, role: McpRole = 'customer') {
  if (!value || !URL.canParse(value)) return null;
  const resource = new URL(value);
  const isLoopback = resource.protocol === 'http:' && loopback.has(resource.hostname);
  const path = role === 'customer' ? '/mcp' : '/mcp/business';
  if (
    value !== resource.origin + path ||
    (issuer === hostedIssuer && value !== hostedIssuer + path) ||
    (issuer?.startsWith('https://') && resource.protocol !== 'https:') ||
    (resource.protocol !== 'https:' && !isLoopback) ||
    (role === 'business' && !isLoopback &&
      (value !== hostedResource + '/business' || (issuer !== undefined && issuer !== hostedIssuer)))
  ) {
    return null;
  }
  return value;
}

export function configuredMcpResources(value: string | undefined, issuer: string | undefined, relayEndpoint?: string) {
  const customer = configuredMcpResource(value, issuer);
  const business = customer && configuredMcpResource(customer + '/business', issuer, 'business');
  const relay = customer && business && relayEndpoint && relayEndpoint === `${issuer}/mcp` &&
    relayEndpoint !== customer && configuredMcpResource(relayEndpoint, issuer);
  return {customer, business, ...(relay ? {relay, relayBusiness: relay + '/business'} : {})};
}

export function mcpRoleForResource(resources: ReturnType<typeof configuredMcpResources>, resource: string | undefined): McpRole | null {
  if (!resource) return null;
  if (resource === resources.customer || resource === resources.relay) return 'customer';
  return resource === resources.business || resource === resources.relayBusiness ? 'business' : null;
}

export function mcpAuthorizationMetadata(issuer: string, businessEnabled = false) {
  return {
    issuer,
    authorization_endpoint: new URL('/demo/mcp/authorize', issuer).href,
    token_endpoint: new URL('/api/mcp/oauth/token', issuer).href,
    response_types_supported: ['code'],
    grant_types_supported: ['authorization_code'],
    code_challenge_methods_supported: ['S256'],
    token_endpoint_auth_methods_supported: ['none'],
    scopes_supported: businessEnabled ? [mcpScopes.customer, mcpScopes.business] : [mcpScopes.customer],
    authorization_response_iss_parameter_supported: true,
    client_id_metadata_document_supported: true,
  };
}

const authorizationFields = {
  client_id: 256,
  redirect_uri: 512,
  response_type: 32,
  code_challenge: 128,
  code_challenge_method: 16,
  state: 512,
  resource: 512,
  scope: 128,
} as const;

export type McpAuthorizationRequest = Partial<Record<keyof typeof authorizationFields, string>> & {
  redirect_uri: string;
  state: string;
};

export function parseMcpAuthorization(query: Record<string, string | string[] | undefined>) {
  const payload: Partial<Record<keyof typeof authorizationFields, string>> = {};
  for (const key of Object.keys(authorizationFields) as (keyof typeof authorizationFields)[]) {
    const value = query[key];
    if (value === undefined) continue;
    if (typeof value !== 'string' || value.length > authorizationFields[key]) return null;
    payload[key] = value;
  }
  if (
    !payload.client_id || !payload.redirect_uri || !payload.state || !payload.resource ||
    payload.response_type !== 'code' || payload.code_challenge_method !== 'S256' ||
    !payload.code_challenge || !/^[A-Za-z0-9_-]{43}$/.test(payload.code_challenge)
  ) {
    return null;
  }
  return {...payload, redirect_uri: payload.redirect_uri, state: payload.state} satisfies McpAuthorizationRequest;
}

const tokenFields = {
  code: 43,
  code_verifier: 128,
  client_id: 256,
  redirect_uri: 512,
  resource: 512,
} as const;

type TokenFormFields = Record<keyof typeof tokenFields, string>;

export function parseMcpTokenForm(form: string) {
  if (form.startsWith('?') || /[^\x20-\x7e]|%(?![0-9a-f]{2})/i.test(form)) return {error: 'invalid_request'} as const;
  const pairs = new URLSearchParams(form);
  const grant = pairs.getAll('grant_type');
  if (grant.length !== 1 || !/^[A-Za-z0-9:_./-]{1,64}$/.test(grant[0])) return {error: 'invalid_request'} as const;
  if (grant[0] !== 'authorization_code') return {error: 'unsupported_grant_type'} as const;
  const payload = {} as TokenFormFields;
  for (const key of Object.keys(tokenFields) as (keyof typeof tokenFields)[]) {
    const values = pairs.getAll(key);
    if (values.length !== 1 || !values[0] || /[^\x21-\x7e]/.test(values[0])) return {error: 'invalid_request'} as const;
    if (values[0].length > tokenFields[key]) {
      return {error: key === 'code' || key === 'code_verifier' ? 'invalid_grant' : 'invalid_request'} as const;
    }
    payload[key] = values[0];
  }
  if (!/^[A-Za-z0-9_-]{43}$/.test(payload.code) || !/^[A-Za-z0-9._~-]{43,128}$/.test(payload.code_verifier)) {
    return {error: 'invalid_grant'} as const;
  }
  return {payload: {...payload, grant_type: 'authorization_code'}} as const;
}

export function verifiedMcpRedirect(
  request: McpAuthorizationRequest, issuer: string, value: string, outcome: 'code' | 'access_denied',
) {
  try {
    const callback = new URL(request.redirect_uri);
    const result = new URL(value);
    if (
      (result.protocol !== 'https:' && !(result.protocol === 'http:' && loopback.has(result.hostname))) ||
      callback.origin !== result.origin || callback.pathname !== result.pathname ||
      callback.username || callback.password || callback.hash ||
      result.username || result.password || result.hash ||
      result.searchParams.getAll('iss').length !== 1 || result.searchParams.get('iss') !== issuer
    ) {
      return null;
    }
    const states = result.searchParams.getAll('state');
    if (states.length !== 1 || states[0] !== request.state) {
      return null;
    }
    const code = result.searchParams.getAll('code');
    const error = result.searchParams.getAll('error');
    if (outcome === 'code' ? code.length !== 1 || !code[0] || error.length
      : code.length || error.length !== 1 || error[0] !== 'access_denied') {
      return null;
    }
    for (const key of ['iss', 'state', 'code', 'error', 'error_description']) {
      if (callback.searchParams.has(key)) return null;
      result.searchParams.delete(key);
    }
    if (result.searchParams.toString() !== callback.searchParams.toString()) return null;
    return value;
  } catch {
    return null;
  }
}
