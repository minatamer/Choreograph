import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import ts from 'typescript';
import {boundedBody} from '../apps/frontend/lib/bridge.ts';
import * as oauth from '../apps/frontend/lib/mcp-oauth.ts';
import {
  configuredMcpIssuer, configuredMcpResource, configuredMcpResources, mcpAuthorizationMetadata, mcpRoleForResource,
  parseMcpAuthorization, parseMcpTokenForm, verifiedMcpRedirect,
} from '../apps/frontend/lib/mcp-oauth.ts';

const issuer = 'http://localhost:45860';
const callback = 'http://127.0.0.1:51941/callback';
const request = {
  client_id: 'https://fixture.example/client.json',
  redirect_uri: callback,
  response_type: 'code',
  code_challenge: 'a'.repeat(43),
  code_challenge_method: 'S256',
  state: 'request-state+value',
  resource: 'http://127.0.0.1:45863/mcp',
  scope: 'juniper.customer',
};

function redirect(base, parameters) {
  const result = new URL(base);
  for (const [key, value] of Object.entries(parameters)) result.searchParams.append(key, value);
  return result.href;
}

test('MCP issuer metadata uses the configured origin, S256 and the public token exchange', () => {
  assert.equal(configuredMcpIssuer(issuer), issuer);
  assert.equal(configuredMcpIssuer('https://trychoreograph.com'), 'https://trychoreograph.com');
  for (const invalid of ['http://example.com', 'https://trychoreograph.com/path', 'https://user@trychoreograph.com']) {
    assert.throws(() => configuredMcpIssuer(invalid));
  }
  const discovery = mcpAuthorizationMetadata(issuer);
  assert.deepEqual(discovery.code_challenge_methods_supported, ['S256']);
  assert.deepEqual(discovery.token_endpoint_auth_methods_supported, ['none']);
  assert.deepEqual(discovery.scopes_supported, ['juniper.customer']);
  assert.equal(discovery.authorization_response_iss_parameter_supported, true);
  assert.equal(discovery.authorization_endpoint, issuer + '/demo/mcp/authorize');
  assert.equal(discovery.token_endpoint, issuer + '/api/mcp/oauth/token');
});

test('disabled or invalid MCP resources do not enable browser OAuth', () => {
  assert.equal(configuredMcpResource(request.resource), request.resource);
  const hosted = 'https://trychoreograph.com';
  const publicEndpoint = 'https://trychoreograph.com/mcp';
  assert.equal(configuredMcpResource(publicEndpoint, hosted), publicEndpoint);
  for (const wrong of [request.resource, 'https://temporary-mcp.run.app/mcp', 'https://mcp.trychoreograph.com/mcp']) {
    assert.equal(configuredMcpResource(wrong, hosted), null);
  }
  for (const invalid of [undefined, issuer, 'http://example.com/mcp', request.resource + '?x=1', request.resource + '#fragment']) {
    assert.equal(configuredMcpResource(invalid), null);
  }
});

test('the Business OAuth audience is distinct on loopback and the canonical hosted origin', () => {
  const local = configuredMcpResources('http://localhost:45863/mcp', issuer);
  assert.deepEqual(local, {customer: 'http://localhost:45863/mcp', business: 'http://localhost:45863/mcp/business'});
  assert.equal(mcpRoleForResource(local, local.customer), 'customer');
  assert.equal(mcpRoleForResource(local, local.business), 'business');
  for (const resource of [local.business+'/', local.business+'?view=business','http://127.0.0.1:45863/mcp/business']) {
    assert.equal(mcpRoleForResource(local, resource), null);
  }
  assert.deepEqual(mcpAuthorizationMetadata(issuer, true).scopes_supported, ['juniper.customer','juniper.business']);
  const hosted = configuredMcpResources('https://trychoreograph.com/mcp', 'https://trychoreograph.com');
  assert.equal(hosted.customer, 'https://trychoreograph.com/mcp');
  assert.equal(hosted.business, 'https://trychoreograph.com/mcp/business');
  assert.equal(configuredMcpResource(hosted.business, undefined, 'business'), hosted.business);
  assert.equal(mcpRoleForResource(hosted, hosted.business), 'business');
  for (const wrong of ['https://temporary-mcp.run.app/mcp/business', 'https://mcp.trychoreograph.com/mcp/business']) {
    assert.equal(configuredMcpResource(wrong, undefined, 'business'), null);
  }
});

test('each role has an exact additional OAuth resource on the opted-in local website', () => {
  const relay = issuer+'/mcp';
  const local = configuredMcpResources(request.resource, issuer, relay);
  assert.equal(mcpRoleForResource(local, relay), 'customer');
  assert.equal(mcpRoleForResource(local, local.customer), 'customer');
  assert.equal(local.relayBusiness, relay+'/business');
  assert.equal(mcpRoleForResource(local, relay+'/business'), 'business');
  assert.equal(mcpRoleForResource(local, relay+'/business/'), null);
  for (const candidate of [undefined, relay+'/business', relay+'?x=1', 'http://127.0.0.1:45860/mcp']) {
    const invalid = configuredMcpResources(request.resource, issuer, candidate);
    assert.equal(mcpRoleForResource(invalid, relay), null);
    assert.equal(mcpRoleForResource(invalid, relay+'/business'), null);
  }
});

test('consent parses only a bounded, unambiguous S256 request', () => {
  assert.deepEqual(parseMcpAuthorization({...request, session_hash: 'ignore-me'}), request);
  for (const changed of [
    {client_id: [request.client_id, 'https://other.example/client.json']},
    {resource: undefined},
    {state: ''},
    {response_type: 'token'},
    {redirect_uri: 'a'.repeat(513)},
    {code_challenge_method: 'plain'},
    {code_challenge: '%'.repeat(43)},
  ]) {
    assert.equal(parseMcpAuthorization({...request, ...changed}), null);
  }
});

test('callback navigation is bound to scheme, host, port, path, state and issuer', () => {
  const response = {code: 'local-test-code', state: request.state, iss: issuer};
  const success = redirect(callback, response);
  const cancel = redirect(callback, {error: 'access_denied', state: request.state, iss: issuer});
  assert.equal(verifiedMcpRedirect(request, issuer, success, 'code'), success);
  assert.equal(verifiedMcpRedirect(request, issuer, cancel, 'access_denied'), cancel);
  assert.equal(verifiedMcpRedirect(request, issuer, cancel, 'code'), null);
  assert.equal(verifiedMcpRedirect(request, issuer, success, 'access_denied'), null);
  for (const invalid of [
    redirect('https://127.0.0.1:51941/callback', response),
    redirect('http://localhost:51941/callback', response),
    redirect('http://127.0.0.1:51942/callback', response),
    redirect('http://127.0.0.1:51941/another', response),
    redirect(callback, {...response, state: 'other-state'}),
    redirect(callback, {...response, iss: 'https://elsewhere.example'}),
    redirect(callback, {...response, next: 'https://elsewhere.example'}),
    success + '&state=another-state',
    success + '#fragment',
  ]) {
    assert.equal(verifiedMcpRedirect(request, issuer, invalid, 'code'), null);
  }
});

const tokenPayload = {
  grant_type: 'authorization_code', code: 'c'.repeat(43), code_verifier: 'a'.repeat(39)+'.~_-',
  client_id: request.client_id, redirect_uri: request.redirect_uri, resource: request.resource,
};

test('token proxy parses exactly one authorization-code exchange with bounded PKCE syntax', () => {
  const form = new URLSearchParams(tokenPayload);
  assert.deepEqual(parseMcpTokenForm(form + '&session_id=ignore'), {payload: tokenPayload});
  for (const invalid of [form + '&code=duplicate', form + '&extra=%invalid', '?'+form]) {
    assert.deepEqual(parseMcpTokenForm(invalid), {error: 'invalid_request'});
  }
  for (const payload of [{code:'short'}, {code:'c'.repeat(43)+'='}, {code_verifier:'v'.repeat(42)}, {code_verifier:'*'.repeat(43)}]) {
    assert.deepEqual(parseMcpTokenForm(new URLSearchParams({...tokenPayload,...payload}).toString()), {error: 'invalid_grant'});
  }
  assert.deepEqual(parseMcpTokenForm('grant_type=refresh_token'), {error: 'unsupported_grant_type'});
  form.delete('resource');
  assert.deepEqual(parseMcpTokenForm(form.toString()), {error: 'invalid_request'});
  form.set('resource', 'a'.repeat(513));
  assert.deepEqual(parseMcpTokenForm(form.toString()), {error: 'invalid_request'});
});

const routeSource = ts.transpileModule(readFileSync(new URL('../apps/frontend/app/api/mcp/oauth/token/route.ts', import.meta.url), 'utf8'), {
  compilerOptions: {module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},
}).outputText;
const compileRoute = new Function('require','exports','process','fetch','performance',routeSource+'\nreturn POST;');
const tokenUrl = issuer+'/api/mcp/oauth/token';
const syntheticCredential = 'a'.repeat(64);

function tokenRoute(fetcher,{readBody=boundedBody,authorized=()=>{},clock=performance}={}) {
  const dependencies = {
    '@/lib/bridge': {boundedBody:readBody},
    '@/lib/mcp-oauth': oauth,
    '@/lib/private-api': {configuredAPI:()=>new URL('http://127.0.0.1:45861'),authorizeAPI:authorized},
  };
  return compileRoute(name=>dependencies[name],{}, {env:{CHOREOGRAPH_MCP_RESOURCE:request.resource,
    CHOREOGRAPH_ORIGIN:issuer,CHOREOGRAPH_BRIDGE_SECRET:'fixture-bridge'}},fetcher,clock);
}

function exchangeRequest(payload=tokenPayload, overrides={}) {
  return new Request(tokenUrl, {method:'POST',body:typeof payload==='string'?payload:new URLSearchParams(payload),...overrides});
}

function tokenResponse(scope='juniper.customer', extras={}) {
  return Response.json({access_token:syntheticCredential,token_type:'Bearer',expires_in:300,scope,...extras});
}

function assertNoStore(response) {
  assert.equal(response.headers.get('cache-control'),'no-store');
  assert.equal(response.headers.get('pragma'),'no-cache');
  assert.equal(response.headers.get('referrer-policy'),'no-referrer');
}

test('token route rejects malformed inputs before the private call and keeps the response uncacheable', async () => {
  const post = tokenRoute(()=>assert.fail('The invalid exchange reached the private API.'));
  const failures = [
    [exchangeRequest({...tokenPayload,code:'short'}),'invalid_grant'],
    [exchangeRequest('grant_type=client_credentials',{headers:{'content-type':'application/x-www-form-urlencoded'}}),'unsupported_grant_type'],
    [exchangeRequest({...tokenPayload,resource:request.resource+'?extra=true'}),'invalid_target'],
    [exchangeRequest(tokenPayload,{headers:{'content-type':'application/x-www-form-urlencoded; charset=UTF-8, application/json'}}),'invalid_request'],
    [exchangeRequest(tokenPayload,{headers:{'content-type':'application/x-www-form-urlencoded','content-length':'4097'}}),'invalid_request'],
    [exchangeRequest('x'.repeat(4097),{headers:{'content-type':'application/x-www-form-urlencoded'}}),'invalid_request'],
  ];
  for (const [input,error] of failures) {
    const response=await post(input);
    assert.equal(response.status,400);assertNoStore(response);
    assert.equal((await response.json()).error,error);
  }
});

test('native OAuth exchange forwards selected fields and releases only the expected role credential fields', async () => {
  const nativeClients = ['https://chatgpt.com/oauth/codex/client.json','https://claude.ai/oauth/mcp-oauth-client-metadata'];
  for (const [index,scope] of ['juniper.customer','juniper.business'].entries()) {
    const resource = index?request.resource+'/business':request.resource;
    const form = {...tokenPayload,resource,client_id:nativeClients[index],
      redirect_uri:index?'https://claude.ai/api/mcp/auth_callback':callback};
    const post = tokenRoute((url,options)=>{
      assert.equal(url.href,'http://127.0.0.1:45861/v1/mcp/token');
      assert.deepEqual(JSON.parse(options.body),form);
      assert.equal(options.headers.get('cookie'),null);
      assert.equal(options.headers.get('authorization'),null);
      return tokenResponse(scope,{fixture_extra:'must stay private'});
    });
    const response = await post(exchangeRequest({...form,extra:'ignore'}));
    assert.equal(response.status,200);assertNoStore(response);
    assert.deepEqual(await response.json(),{access_token:syntheticCredential,token_type:'Bearer',expires_in:300,scope});
  }
  const wrong = await tokenRoute(()=>tokenResponse('juniper.business'))(exchangeRequest());
  assert.equal(wrong.status,503);assertNoStore(wrong);
  assert.deepEqual(Object.keys(await wrong.json()).sort(),['error','error_description']);
});

test('token proxy exposes only bounded OAuth errors and preserves known user recovery', async () => {
  const recover='Disconnect an assistant in this demo before connecting another.';
  const outputs=[
    [Response.json({error:'invalid_grant',error_description:recover,private:'fixture'}, {status:400}),recover],
    [Response.json({error:'invalid_grant',error_description:'fixture diagnostic'}, {status:400}),'Start a new connection in your assistant.'],
    [Response.json({error:'database_error',error_description:'fixture diagnostic'}, {status:400}),'The token exchange could not be completed.'],
  ];
  for (const [output,description] of outputs) {
    const response=await tokenRoute(()=>output)(exchangeRequest());assertNoStore(response);
    const result=await response.json();
    assert.deepEqual(Object.keys(result).sort(),['error','error_description']);
    assert.equal(result.error_description,description);
  }
});

test('token exchange limits simultaneous private work and frees capacity once requests settle', async () => {
  let started=0,notify,release;
  const allReserved=new Promise(resolve=>{notify=resolve;}), hold=new Promise(resolve=>{release=resolve;});
  const post=tokenRoute(async()=>{if(++started===8)notify();await hold;return tokenResponse();});
  const waiting=Array.from({length:8},()=>post(exchangeRequest()));
  await allReserved;
  const overflow=await post(exchangeRequest());
  assert.equal(overflow.status,503);assertNoStore(overflow);
  assert.equal(overflow.headers.get('retry-after'),'2');
  assert.equal((await overflow.json()).error,'temporarily_unavailable');
  assert.equal(started,8);
  release();assert.deepEqual((await Promise.all(waiting)).map(item=>item.status),Array(8).fill(200));
  assert.equal((await post(exchangeRequest())).status,200);
  assert.equal(started,9);
});

test('body and private exchange share a deadline, and cancellation prevents the upstream call', async () => {
  let now=100;
  const bodyWindows=[];
  const response=await tokenRoute(()=>tokenResponse(),{
    readBody:async(stream,bytes,window)=>{bodyWindows.push(window);if(bytes===4096)now+=5_000;return boundedBody(stream,bytes,window);},
    authorized:()=>{now+=4_000;},clock:{now:()=>now},
  })(exchangeRequest());
  assert.equal(response.status,200);
  assert.deepEqual(bodyWindows,[5_000,1_000]);
  const controller=new AbortController();
  const post=tokenRoute(()=>assert.fail('An aborted exchange reached the private API.'),{authorized:()=>controller.abort()});
  const aborted=await post(exchangeRequest(tokenPayload,{signal:controller.signal}));
  assert.equal(aborted.status,503);assertNoStore(aborted);
  const timedOut=await tokenRoute(()=>assert.fail('An expired exchange reached the private API.'),{
    authorized:()=>{now+=10_001;},clock:{now:()=>now},
  })(exchangeRequest());
  assert.equal(timedOut.status,503);assertNoStore(timedOut);
});
