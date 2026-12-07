import assert from 'node:assert/strict';
import test from 'node:test';
import {createMcpRelay} from '../apps/frontend/lib/mcp-relay.ts';

const issuer = 'http://localhost:45860';
const transport = '/mcp';
const discovery = '/.well-known/oauth-protected-resource/mcp';

function fixture(t) {
  const values = {
    CHOREOGRAPH_ORIGIN:issuer,
    CHOREOGRAPH_API_URL:'http://127.0.0.1:45861',
    CHOREOGRAPH_API_AUTH:'none',
    CHOREOGRAPH_BRIDGE_SECRET:'fixture-bridge',
    CHOREOGRAPH_MCP_RESOURCE:'http://localhost:45863/mcp',
    CHOREOGRAPH_MCP_RELAY_ENDPOINT:issuer+transport,
  };
  const saved = Object.fromEntries(Object.keys(values).map(key => [key, process.env[key]]));
  Object.assign(process.env, values);
  t.after(() => {
    for (const [key, value] of Object.entries(saved)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
  });
}

function incoming(path, options = {}) {
  return new Request(issuer+path, {...options, headers:{host:'localhost:45860', ...options.headers}});
}

test('relay preserves the discovery challenge and exchanges only the expected protocol headers', async t => {
  fixture(t);
  const challenge = `Bearer resource_metadata="${issuer}${discovery}"`;
  const bearer = `Bearer ${'a'.repeat(64)}`;
  const fetcher = t.mock.method(globalThis, 'fetch', (url, options) => {
    assert.equal(url.origin, 'http://127.0.0.1:45861');
    assert.equal(options.cache, 'no-store');
    assert.equal(options.redirect, 'error');
    for (const name of ['cookie', 'x-serverless-authorization', 'x-forwarded-host']) {
      assert.equal(options.headers.get(name), null);
    }
    assert.equal(options.headers.get('x-choreograph-bridge'), 'fixture-bridge');
    assert.equal(options.headers.get('origin'), issuer);
    if (url.pathname === discovery) {
      assert.equal(options.headers.get('authorization'), null);
      return Response.json({resource: issuer+transport});
    }
    assert.equal(url.pathname, transport);
    assert.equal(options.headers.get('authorization'), bearer);
    assert.equal(options.headers.get('mcp-protocol-version'), '2025-11-25');
    assert.equal(new TextDecoder().decode(options.body), '{}');
    return Response.json({error:'invalid_token'}, {
      status:401, headers:{'www-authenticate':challenge, 'set-cookie':'private=fixture'},
    });
  });
  const response = await createMcpRelay(transport)(incoming(transport, {method:'POST', body:'{}', headers:{
    authorization:bearer, 'content-type':'application/json', 'mcp-protocol-version':'2025-11-25',
    cookie:'private=fixture', 'x-serverless-authorization':'ignore', 'x-choreograph-bridge':'ignore', 'x-forwarded-host':'ignore',
  }}));
  assert.equal(response.status, 401);
  assert.equal(response.headers.get('www-authenticate'), challenge);
  assert.equal(response.headers.get('set-cookie'), null);
  assert.equal(response.headers.get('cache-control'), 'no-store');
  assert.deepEqual(await response.json(), {error:'invalid_token'});
  const metadata = await createMcpRelay(discovery)(incoming(discovery, {headers:{authorization:bearer}}));
  assert.deepEqual(await metadata.json(), {resource:issuer+transport});
  assert.equal(fetcher.mock.callCount(), 2);
});

test('relay rejects foreign hosts, origins and oversized bodies before the upstream hop', async t => {
  fixture(t);
  t.mock.method(globalThis, 'fetch', () => assert.fail('A rejected request reached the upstream.'));
  const forward = createMcpRelay(transport);
  for (const [options, status] of [
    [{headers:{host:'unexpected.localhost:45860'}},421],
    [{headers:{origin:'https://foreign.example'}},403],
    [{method:'POST',body:'a'.repeat(16_385)},413],
    [{method:'POST',body:'x',headers:{'content-length':'16385'}},413],
    [{method:'PUT'},405],
  ]) assert.equal((await forward(incoming(transport, options))).status, status);
});

test('Business relay uses its own metadata and forwards the agent credential only to the tool route', async t => {
  fixture(t);
  const businessPath = `${transport}/business`;
  const businessDiscovery = `${discovery}/business`;
  const bearer = `Bearer ${'b'.repeat(64)}`;
  const challenge = `Bearer resource_metadata="${issuer}${businessDiscovery}", scope="juniper.business"`;
  const fetcher = t.mock.method(globalThis, 'fetch', (url, options) => {
    assert.equal(url.origin, 'http://127.0.0.1:45861');
    if (url.pathname === businessDiscovery) {
      assert.equal(options.headers.get('authorization'), null);
      return Response.json({resource: issuer+businessPath, scopes_supported:['juniper.business']});
    }
    assert.equal(url.pathname, businessPath);
    assert.equal(options.headers.get('authorization'), bearer);
    return Response.json({error:'invalid_token'}, {status:401, headers:{'www-authenticate':challenge}});
  });
  const headers = {authorization:bearer};
  const metadata = await createMcpRelay(businessDiscovery)(incoming(businessDiscovery, {headers}));
  assert.deepEqual(await metadata.json(), {resource:issuer+businessPath, scopes_supported:['juniper.business']});
  const response = await createMcpRelay(businessPath)(incoming(businessPath, {headers}));
  assert.equal(response.status, 401);
  assert.equal(response.headers.get('www-authenticate'), challenge);
  assert.equal(fetcher.mock.callCount(), 2);
});

test('relay handles accepted notifications and excludes upstream HTML from the website origin', async t => {
  fixture(t);
  const forward = createMcpRelay(transport);
  const fetcher = t.mock.method(globalThis, 'fetch', () => new Response('', {status:202}));
  const accepted = await forward(incoming(transport, {method:'POST', body:'{}'}));
  assert.equal(accepted.status, 202);
  assert.equal(accepted.body, null);
  fetcher.mock.mockImplementation(() => new Response('<html>fixture</html>', {
    status:403, headers:{'content-type':'text/html'},
  }));
  const unavailable = await forward(incoming(transport));
  assert.equal(unavailable.status, 503);
  assert.deepEqual(await unavailable.json(), {code:'MCP_UNAVAILABLE'});
});
