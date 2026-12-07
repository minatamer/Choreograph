import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from 'typescript';
import {approvedRoute,boundedBody} from '../apps/frontend/lib/bridge.ts';

function compile(file){
 return ts.transpileModule(readFileSync(new URL(file,import.meta.url),'utf8'),{
  compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022},
 }).outputText;
}
class ApiError extends Error{
 constructor(code,status=403){super(code);this.code=code;this.status=status;}
}
const state={workspace_id:'fixture',generation:1,revision:3,csrf:'synthetic-csrf',requests:[]};
function guest(fetcher,verifier=async()=> 'fresh-proof'){
 let index=0,refIndex=0;const states=[state,false,null],refs=[],calls=[],checks=[];
 const dependencies={react:{useState:initial=>{const slot=index++;return [states[slot]??initial,value=>{states[slot]=value;}];},
  useRef:initial=>{const slot=refIndex++;return refs[slot]??={current:initial};},useCallback:value=>value,useEffect:()=>{}},
  '@/lib/api':{ApiError,api:async(path,options)=>{calls.push({path,options});return fetcher(path,options,calls.length);}}};
 const useGuest=new Function('require','exports',compile('../apps/frontend/components/use-guest.ts')+'\nreturn useGuest;')(
  name=>{assert.ok(name in dependencies);return dependencies[name];},{});
 const render=()=>{index=0;refIndex=0;return useGuest(false,async(...args)=>{checks.push(args);return verifier(...args);});};
 return {hook:render(),render,calls,checks,states};
}

test('chat with a server-accepted receipt never opens a fresh widget',async()=>{
 const h=guest(async()=>({state}));
 assert.deepEqual(await h.hook.mutate('chat',{text:'Hello'}),{state});
 assert.equal(h.calls.length,1);assert.equal(h.calls[0].options.proof,undefined);assert.equal(h.checks.length,0);
 assert.equal(h.calls[0].options.csrf,state.csrf);
});

test('missing receipt asks once in background and retries the unchanged command',async()=>{
 const h=guest(async(path,options,n)=>{if(n===1)throw new ApiError('VERIFICATION_REQUIRED');return {state};});
 await h.hook.mutate('chat',{text:'My question'});
 assert.equal(h.calls.length,2);assert.equal(h.checks.length,1);
 const [first,second]=h.calls.map(value=>value.options);
 assert.equal(second.key,first.key);assert.deepEqual(second.body,first.body);
 assert.equal(second.proof,'fresh-proof');assert.equal(h.checks[0][0],'assistant');
 assert.equal(h.checks[0][1],first.key);assert.equal(h.checks[0][3],false);
});

test('cancelling verification sends no second command and preserves the submitted text',async()=>{
 const h=guest(async()=>{throw new ApiError('VERIFICATION_REQUIRED');},async()=>{throw new ApiError('VERIFICATION_CANCELLED');});
 assert.equal(await h.hook.mutate('chat',{text:'Keep my question'}),null);
 assert.equal(h.calls.length,1);assert.equal(h.calls[0].options.body.text,'Keep my question');
 assert.equal(h.states[2].code,'VERIFICATION_CANCELLED');
});

test('fresh proof rejection has no automatic retry loop and ordinary failures do not invoke verification',async()=>{
 const h=guest(async()=>{throw new ApiError('VERIFICATION_REQUIRED');});
 assert.equal(await h.hook.mutate('chat',{text:'Hello'}),null);
 assert.equal(h.calls.length,2);assert.equal(h.checks.length,1);assert.equal(h.states[2].code,'VERIFICATION_REQUIRED');
 for(const code of ['CSRF_REQUIRED','AI_PROVIDER_FAILED']){
  const denied=guest(async()=>{throw new ApiError(code);});
  await denied.hook.mutate('chat',{text:'Hello'});
  assert.equal(denied.calls.length,1);assert.equal(denied.checks.length,0);
 }
});

test('uploading a document retains a fresh check and explicit rejected-proof recovery',async()=>{
 const h=guest(async(path,options,n)=>{if(n===1)throw new ApiError('VERIFICATION_REQUIRED');return {state};});
 await h.hook.mutate('documents',{kind:'text',filename:'test-guide.txt',data:'synthetic'});
 assert.equal(h.calls[0].options.proof,'fresh-proof');assert.equal(h.checks.length,2);
 assert.equal(h.checks[0][0],'documents');assert.equal(h.checks[1][3],true);
 assert.equal(h.calls[1].options.key,h.calls[0].options.key);
 assert.equal(h.calls[1].options.body.filename,'test-guide.txt');
});

const connected={...state,mcp:{endpoint:'http://localhost:45863/mcp',grants:[{id:'fixture-grant',expires_at:'9999-01-01T00:00:00Z'}]}};
const hint={workspace_id:state.workspace_id,generation:state.generation,revision:state.revision,connected:true};

test('a rejected startup timezone opens manual entry and accepts the corrected value',async()=>{
 const h=guest(async(_path,options)=>{
  if(options.method!=='POST')throw new ApiError('SESSION_REQUIRED',401);
  if(options.body.timezone!=='UTC')throw new ApiError('TIMEZONE_REQUIRED',422);
  return state;
 });
 h.states[0]=null;
 await h.render().initialize('Unsupported/Zone');
 assert.equal(h.render().needsZone,true);
 assert.equal(h.render().error.code,'TIMEZONE_REQUIRED');
 await h.render().initialize('UTC');
 const ready=h.render();
 assert.equal(ready.state,state);
 assert.equal(ready.needsZone,false);
 assert.equal(ready.error,null);
});

test('MCP change checks share one request and load a full snapshot only for a newer revision',async()=>{
 const updated={...connected,revision:4};
 let nextHint=hint;
 const h=guest(async(path,_,n)=>path==='mcp/status'?nextHint:n===1?connected:updated);
 await h.hook.initialize(undefined,false,true);
 assert.deepEqual(await Promise.all([h.hook.checkMcp(),h.hook.checkMcp()]),[true,true]);
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status']);
 nextHint={...hint,revision:4};
 assert.equal(await h.hook.checkMcp(),true);
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status','mcp/status','session']);
 assert.equal(h.states[0],updated);
});

test('a foreground edit cancels an MCP refresh before an older snapshot can overwrite the edit',async()=>{
 const edited={...connected,revision:5};
 let finishHint;
 const waiting=new Promise(resolve=>{finishHint=resolve;});
 const h=guest(async(path)=>path==='mcp/status'?waiting:path==='draft'?{state:edited}:connected);
 await h.hook.initialize(undefined,false,true);
 const refresh=h.hook.checkMcp();
 await h.render().mutate('draft',{bedrooms:3},'PUT');
 assert.equal(h.calls[1].options.signal.aborted,true);
 finishHint({...hint,revision:4});
 assert.equal(await refresh,false);
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status','draft']);
 assert.equal(h.states[0],edited);
});

test('MCP rejects a different guest generation and viewing a review never creates a guest',async()=>{
 const h=guest(async(path)=>path==='mcp/status'?{...hint,generation:2}:connected);
 await h.hook.initialize(undefined,false,true);
 assert.equal(await h.hook.checkMcp(),false);
 assert.equal(h.states[0],null);
 assert.equal(h.states[2].code,'SESSION_CHANGED');
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status']);
 const missing=guest(async()=>{throw new ApiError('SESSION_REQUIRED',401);});
 await missing.hook.initialize(undefined,false,true);
 assert.equal(missing.calls.length,1);
 assert.equal(missing.calls[0].path,'session');
 assert.equal(missing.calls[0].options.method,undefined);
 assert.deepEqual(missing.checks,[]);
});

test('an elapsed review expiry refreshes server status even when its persisted revision is unchanged',async()=>{
 const pastReview={...connected,mcp:{...connected.mcp,review:{status:'pending_review',expires_at:'2000-01-01T00:00:00Z'}}};
 const expired={...pastReview,mcp:{...pastReview.mcp,review:{...pastReview.mcp.review,status:'expired'}}};
 const h=guest(async(path,_,n)=>path==='mcp/status'?hint:n===1?pastReview:expired);
 await h.hook.initialize(undefined,false,true);
 assert.equal(await h.hook.checkMcp(),true);
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status','session']);
 assert.equal(h.states[0],expired);
});

test('Business-only pairing and review expiry update the shared snapshot without a Customer grant',async()=>{
 const before={...connected,mcp:{...connected.mcp,grants:[],business_grants:[]}};
 const business={...before,mcp:{...before.mcp,business_grants:connected.mcp.grants,
  business_review:{status:'pending_review',expires_at:'2000-01-01T00:00:00Z'}}};
 const refreshed={...business,mcp:{...business.mcp,business_review:{...business.mcp.business_review,status:'expired'}}};
 const h=guest(async(path,_,n)=>path==='mcp/status'?{...hint,connected:false,business_connected:true}:
  n===1?before:n===3?business:refreshed);
 await h.hook.initialize(undefined,false,true);
 assert.equal(await h.hook.checkMcp(),true);assert.equal(h.states[0],business);
 assert.equal(await h.hook.checkMcp(),true);assert.equal(h.states[0],refreshed);
 assert.deepEqual(h.calls.map(call=>call.path),['session','mcp/status','session','mcp/status','session']);
});

test('the bridge allows only the exact authenticated Business review routes and methods',()=>{
 const reference='550e8400-e29b-41d4-a716-446655440000';
 assert.ok(approvedRoute('POST',['mcp','business-review']));
 assert.ok(approvedRoute('GET',['mcp','business-review',reference]));
 for(const [method,segments] of [['GET',['mcp','business-review']],['POST',['mcp','business-review',reference]],['PATCH',['mcp','business-review']],['GET',['mcp','business-review','wrong']],['GET',['internal','mcp']]]){
  assert.equal(approvedRoute(method,segments),false);
 }
});

const bridgeDependencies={'@/lib/bridge':{approvedRoute,boundedBody},'@/lib/private-api':{
 configuredAPI:()=>new URL('http://api:8080'),authorizeAPI:async()=>{}}};
const bridgeFactory=new Function('require','exports','fetch','process',
 compile('../apps/frontend/app/api/demo/[...path]/route.ts')+'\nreturn bridge;');
const stamp='v1.1792920000.1792921800.'+'a'.repeat(64),origin='http://localhost:45860';
test('bridge forwards only the scoped guest and well-formed human cookies and preserves the receipt response',async()=>{
 for(const value of [stamp,'invalid; unrelated=1','a'.repeat(2048)]){
  const bridge=bridgeFactory(name=>bridgeDependencies[name],{},async(url,options)=>{
   assert.equal(options.headers.get('cookie'),'choreograph_guest='+'s'.repeat(48)+(value===stamp?'; choreograph_human='+stamp:''));
   return Response.json({state},{headers:{'set-cookie':`choreograph_human=${stamp}; HttpOnly; SameSite=Lax; Path=/`}});
  },{env:{CHOREOGRAPH_ORIGIN:origin,CHOREOGRAPH_BRIDGE_SECRET:'synthetic'}});
  const response=await bridge({method:'POST',nextUrl:new URL(origin+'/api/demo/chat'),
   headers:new Headers({origin,'content-type':'application/json'}),
   cookies:{get:name=>({value:name==='choreograph_guest'?'s'.repeat(48):name==='choreograph_human'?value:'unrelated'})},
   body:new ReadableStream({start(controller){controller.close();}})},
  {params:Promise.resolve({path:['chat']})});
  assert.equal(response.status,200);assert.match(response.headers.get('set-cookie'),/HttpOnly/);
 }
});
