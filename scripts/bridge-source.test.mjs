import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {approvedRoute,boundedBody} from '../apps/frontend/lib/bridge.ts';
import {readPdfSource} from '../apps/frontend/lib/document-files.ts';

// Execute the actual route body with injected server configuration and transport.
// No Next server, provider, host environment values or network access is needed.
const require=createRequire(import.meta.url);
const app=fileURLToPath(new URL('../apps/frontend/',import.meta.url));
const ts=require(require.resolve('typescript',{paths:[app]}));
const source=readFileSync(new URL('../apps/frontend/app/api/demo/[...path]/route.ts',import.meta.url),'utf8');
const compiled=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText
  .replace(/^import .*;\r?\n/gm,'').replace(/^export \{[^}]+\};?\s*$/m,'');
const factory=new Function('approvedRoute','boundedBody','configuredAPI','authorizeAPI','fetch','process','performance','AbortSignal',`${compiled}\nreturn bridge;`);
const origin='https://frontend.example.invalid';
const id='12345678-1234-1234-1234-123456789abc';
const cookie='f'.repeat(64);
const policy="sandbox; default-src 'none'";
function route(fetcher,{now=()=>performance.now(),read=boundedBody,timeout=ms=>AbortSignal.timeout(ms)}={}){
  return factory(approvedRoute,read,()=>new URL('http://api:8080'),
    async headers=>headers.set('authorization','Bearer server-identity-fixture'),fetcher,
    {env:{CHOREOGRAPH_ORIGIN:origin,CHOREOGRAPH_BRIDGE_SECRET:'bridge-fixture-not-a-real-secret'}},{now},{timeout});
}
function request(method='GET',path=['documents',id,'source'],headers={},body){
  return [{method,headers:new Headers({authorization:'Bearer browser-value-must-not-pass',...headers}),
    cookies:{get:name=>name==='choreograph_guest'?{value:cookie}:undefined},
    body,
    nextUrl:new URL(`${origin}/api/demo/${path.join('/')}?page=2&version=fixture&unexpected=discard`)},
    {params:Promise.resolve({path})}];
}

for(const [label,type,body,filename] of [
  ['PDF','application/pdf','%PDF-1.7\nSynthetic source fixture.','juniper-guide.pdf'],
  ['text','text/plain; charset=utf-8','Fictional source with ordinary <b>markup</b>.','juniper-guide.txt'],
])test(`authorized ${label} source retains isolation headers without exposing upstream secrets`,async()=>{
  let calls=0;
  const bridge=route(async(url,options)=>{
    calls++;
    assert.equal(url.origin,'http://api:8080');assert.equal(url.pathname,`/v1/documents/${id}/source`);
    assert.equal(url.searchParams.get('page'),'2');assert.equal(url.searchParams.get('version'),'fixture');assert.equal(url.searchParams.has('unexpected'),false);
    assert.equal(options.headers.get('cookie'),`choreograph_guest=${cookie}`);
    assert.equal(options.headers.get('authorization'),'Bearer server-identity-fixture');
    assert.equal(options.headers.get('origin'),origin);assert.equal(options.redirect,'error');assert.equal(options.cache,'no-store');
    return new Response(body,{headers:{'content-type':type,'content-disposition':`inline; filename="${filename}"`,
      'content-security-policy':policy,'x-content-type-options':'nosniff','x-source-page':'2','cache-control':'public, max-age=3600',
      authorization:'Bearer upstream-fixture-must-not-pass','x-private-debug':'synthetic-private-fixture',
      'x-choreograph-bridge':'synthetic-upstream-fixture','access-control-allow-origin':'*'}});
  });
  const response=await bridge(...request());
  assert.equal(calls,1);assert.equal(response.status,200);assert.equal(await response.text(),body);
  assert.equal(response.headers.get('content-type'),type);assert.equal(response.headers.get('cache-control'),'no-store');
  assert.equal(response.headers.get('content-security-policy'),policy);assert.equal(response.headers.get('x-content-type-options'),'nosniff');
  assert.equal(response.headers.get('content-disposition'),`inline; filename="${filename}"`);assert.equal(response.headers.get('x-source-page'),'2');
  for(const name of ['authorization','x-private-debug','x-choreograph-bridge','access-control-allow-origin'])assert.equal(response.headers.has(name),false);
});

test('source-header forwarding does not permit internal routes or cross-origin writes',async()=>{
  let calls=0;const bridge=route(async()=>{calls++;throw Error('unavailable fixture');});
  const internal=await bridge(...request('GET',['internal','maintenance']));
  assert.equal(internal.status,404);assert.equal((await internal.json()).code,'ROUTE_UNAVAILABLE');
  const crossOrigin=await bridge(...request('POST',['session'],{origin:'https://other.example.invalid'}));
  assert.equal(crossOrigin.status,403);assert.equal((await crossOrigin.json()).code,'ORIGIN_REQUIRED');
  assert.equal(calls,0);
});

test('the bridge accepts the encoded 5 MiB upload only on the document collection route',async()=>{
  const data=Buffer.alloc(5*1024*1024,42).toString('base64');
  const upload=new Blob([JSON.stringify({generation:1,revision:1,kind:'pdf',filename:'test-guide.pdf',data})]);
  const headers={origin,'content-type':'application/json'};
  let calls=0;
  const bridge=route(async(url,options)=>{
    calls++;
    assert.equal(url.pathname,'/v1/documents');
    assert.equal(options.body.byteLength,upload.size);
    return Response.json({ready:true});
  });
  const documents=['documents'];
  assert.equal((await bridge(...request('POST',documents,headers,upload.stream()))).status,200);
  const removed=await bridge(...request('POST',['documents','preparation','replace'],headers));
  assert.equal(removed.status,404);
  assert.equal((await removed.json()).code,'ROUTE_UNAVAILABLE');
  for(const [method,path,size] of [
    ['POST',documents,7_050_001],
    ['POST',['chat'],16_385],
    ['PUT',['documents',id],16_385],
  ]){
    const response=await bridge(...request(method,path,headers,new Blob([new Uint8Array(size)]).stream()));
    assert.equal(response.status,413);
    assert.equal((await response.json()).code,'BODY_TOO_LARGE');
  }
  assert.equal(calls,1);
});

test('the document transport allows a slower browser upload within the total deadline',async()=>{
  const documents=['documents'];
  const headers={origin,'content-type':'application/json'};
  for(const [path,readTime,expectedRead,expectedUpstream] of [
    [documents,1,25_000,70_000],
    [documents,25_000,25_000,60_000],
    [documents,85_000,25_000,null],
    [['chat'],1,10_000,70_000],
    [['bookings'],1,10_000,25_000],
  ]){
    let now=100,upstream=null;
    const bridge=route(async()=>Response.json({ready:true}),{
      now:()=>now,
      read:async(_body,_max,timeout)=>{
        assert.equal(timeout,expectedRead);
        now+=readTime;
        return new Uint8Array();
      },
      timeout:ms=>{upstream=ms;return new AbortController().signal;},
    });
    const response=await bridge(...request('POST',path,headers));
    assert.equal(response.status,expectedUpstream===null?503:200);
    assert.equal(upstream,expectedUpstream);
  }
});

test('PDF previews retain the 5 MiB byte bound while reading the response',async()=>{
  const max=5*1024*1024;
  const response=new Response(new Uint8Array(max).fill(42));
  const data=await readPdfSource(response);
  assert.equal(data.byteLength,max);
  assert.equal(data[max-1],42);
  let cancelled=false;
  const oversized=new ReadableStream({
    start(controller){controller.enqueue(new Uint8Array(max));controller.enqueue(new Uint8Array(1));},
    cancel(){cancelled=true;},
  });
  await assert.rejects(readPdfSource(new Response(oversized)),/BODY_TOO_LARGE/);
  assert.equal(cancelled,true);
});
