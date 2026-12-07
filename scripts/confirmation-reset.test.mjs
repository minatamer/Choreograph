import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import ts from 'typescript';
import * as mcpOauth from '../apps/frontend/lib/mcp-oauth.ts';
import * as navigation from '../apps/frontend/lib/workspace-navigation.ts';
import {tourVisit} from '../apps/frontend/lib/tour-preference.ts';

const require=createRequire(import.meta.url),jsx=require('react/jsx-runtime'),noop=()=>null;
const compile=file=>ts.transpileModule(readFileSync(new URL('../apps/frontend/'+file,import.meta.url),'utf8'),{
 compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.ReactJSX},
}).outputText;
function component(file,name,deps,globals={}){
 return new Function('require','exports',...Object.keys(globals),compile(file)+'\nreturn '+name+';')(
  name=>{assert.ok(name in deps,'Unexpected dependency '+name);return deps[name];},{},...Object.values(globals));
}
function find(node,predicate){
 if(!node||typeof node!=='object')return;
 if(predicate(node))return node;
 for(const child of [node.props?.children].flat(Infinity)){const match=find(child,predicate);if(match)return match;}
}
function hooks({layout=false}={}){
 let index=0;const slots=[],effects=[];
 function useEffect(callback,deps){const n=index++;if(!slots[n]||!deps||deps.some((value,j)=>!Object.is(value,slots[n].deps[j]))){const previous=slots[n];slots[n]={deps};effects.push(()=>{previous?.cleanup?.();slots[n].cleanup=callback();});}}
 return {react:{useId:()=> 'confirmation-fixture',useTransition:()=>[false,fn=>fn()],useLayoutEffect:layout?useEffect:noop,
  useState:initial=>{const n=index++;slots[n]??={value:typeof initial==='function'?initial():initial};return [slots[n].value,value=>{slots[n].value=typeof value==='function'?value(slots[n].value):value;}];},
  useRef:initial=>{const n=index++;slots[n]??={current:initial};return slots[n];},
  useCallback:(callback,deps)=>{const n=index++;if(!slots[n]||deps.some((value,j)=>!Object.is(value,slots[n].deps[j])))slots[n]={callback,deps};return slots[n].callback;},
  useEffect},
  begin:()=>{index=0;},flush:()=>{for(const effect of effects.splice(0))effect();},cleanup:()=>slots.forEach(slot=>slot?.cleanup?.())};
}
function resetControl({pending=false,mobile=false}={}){
 const h=hooks();let tree,modal,resolve,reject,calls=0,menuClosed=0;
 const response=new Promise((yes,no)=>{resolve=yes;reject=no;});
 const button={isConnected:true},menu={isConnected:true};
 const deps={react:h.react,'react/jsx-runtime':jsx,'motion/react':{AnimatePresence:noop},
  './ui':{Mark:noop,Button:noop},'./view-switch':{ViewSwitch:noop},'./expanding-dialog':{ExpandingDialog:noop}};
 const Confirmation=component('components/confirmation-dialog.tsx','ConfirmationDialog',deps);
 deps['./confirmation-dialog']={ConfirmationDialog:Confirmation};
 const Reset=component('components/workspace-controls.tsx','ResetDemo',deps,{window:{confirm:()=>assert.fail('Native confirmation is forbidden')}});
 function render(){h.begin();tree=Reset({disabled:pending,onReset:()=>{calls++;return response;},
  onDialogOpen:mobile?()=>{menuClosed++;return menu;}:undefined});
  const wrapper=find(tree,node=>node.type===Confirmation);modal=wrapper?Confirmation(wrapper.props):undefined;h.flush();}
 render();
 const open=()=>{find(tree,node=>node.props?.['aria-label']==='Reset demo').props.onClick({currentTarget:button});render();};
 return {open,render,modal:()=>modal,button:label=>find(modal,node=>node.props?.children===label),calls:()=>calls,
  menuClosed:()=>menuClosed,menu,opener:button,cleanup:h.cleanup,
  settle:async(ok=true)=>{resolve(ok);for(let n=0;n<6;n++)await Promise.resolve();render();},
  reject:async()=>{reject(Error('Unknown response'));for(let n=0;n<6;n++)await Promise.resolve();render();}};
}

test('Reset opens the shared app dialog; keep, close and backdrop/Escape dismissal never reset',()=>{
 for(const close of ['Keep this demo','Close','surface']){
  const h=resetControl();h.open();assert.equal(h.calls(),0);assert.equal(h.modal().props.label,'Start a fresh demo?');
  assert.equal(h.modal().props.opener,h.opener);
  if(close==='surface')h.modal().props.onClose();else h.button(close).props.onClick();
  h.render();assert.equal(h.modal(),undefined);assert.equal(h.calls(),0);h.cleanup();
 }
});

test('Reset waits for confirmation, blocks duplicate activation/dismissal and closes only after success',async()=>{
 const h=resetControl();h.open();h.button('Reset demo').props.onClick();h.button('Reset demo').props.onClick();
 assert.equal(h.calls(),1);h.render();assert.equal(h.button('Reset demo').props.busy,true);
 h.modal().props.onClose();h.render();assert.ok(h.modal());
 await h.settle();assert.equal(h.modal(),undefined);assert.equal(h.calls(),1);h.cleanup();
});

test('failed or unknown Reset stays in the app dialog without replaying the uncertain command',async()=>{
 for(const mode of ['null','throw']){
  const h=resetControl();h.open();h.button('Reset demo').props.onClick();h.render();
  if(mode==='null')await h.settle(false);else await h.reject();
  assert.ok(find(h.modal(),node=>node.props?.role==='alert'));assert.equal(h.button('Reset demo').props.disabled,true);
  h.button('Reset demo').props.onClick();assert.equal(h.calls(),1);
  h.button('Keep this demo').props.onClick();h.render();assert.equal(h.modal(),undefined);h.cleanup();
 }
});

test('Reset respects external pending state and can restore focus to the mobile menu opener',()=>{
 const pending=resetControl({pending:true});pending.open();pending.button('Reset demo').props.onClick();
 assert.equal(pending.calls(),0);pending.cleanup();
 const h=resetControl({mobile:true});h.open();assert.equal(h.menuClosed(),1);
 assert.equal(h.modal().props.opener,h.menu);assert.equal(h.calls(),0);h.cleanup();
});

function workspace({business=false,section='calendar',tourSeen=true,requestTour=false,pending=false,mcp=null,loaded=true,linkedReview=false,businessReview=null,linkedBooking=null}={}){
 const h=hooks(),routes=[],completed=[],mutations=[];let tree,resetCalls=0,resolve;
 const response=new Promise(yes=>{resolve=yes;});
 const saved={workspace_id:'old-workspace',generation:1,scenario:{week_start:'2026-10-26'},requests:[],mcp},initializations=[];
 const guest={state:loaded?saved:null,pending,error:null,needsZone:false,
  initialize:async(...args)=>{initializations.push(args);return null;},retry:async()=>null,reset:()=>{resetCalls++;return response;},checkMcp:async()=>true,
  mutate:async(path,fields)=>{mutations.push({path,fields});return {state:guest.state};}};
 function Footer(){}function Sidebar(){}function CRMControls(){}function Tour(){}function Chat(){}function AssistantDialog(){}function Startup(){}function AgentReview(){}
 const router={replace:path=>routes.push(path)};
 const deps={react:h.react,'react/jsx-runtime':jsx,'motion/react':{AnimatePresence:noop,motion:{div:'div',button:'button'}},'next/navigation':{useRouter:()=>router},
  './demo-guest':{useDemoGuest:()=>guest},'@/lib/tour-preference':{tourVisit,tourWasSeen:()=>tourSeen,markTourSeen:(_store,visit)=>completed.push(visit)},'@/lib/workspace-navigation':navigation,
  './workspace-controls':{CustomerFooter:Footer},'./business-sidebar':{BusinessSidebar:Sidebar},'./ui':{Button:noop},'./workspace-startup':{WorkspaceStartup:Startup}};
 for(const [file,name] of [['business-review','BusinessReview'],['business-overview','BusinessOverview'],['staff-calendar','StaffCalendar'],
  ['hero-collage','HeroCollage'],['documents','Documents']])deps['./'+file]={[name]:noop};
 deps['./chat-workspace']={ChatWorkspace:Chat};deps['./workspace-tour']={WorkspaceTour:Tour};
 deps['./crm-controls']={CRMControls};
 deps['./mcp-connection-dialog']={McpConnectionDialog:AssistantDialog,MCP_CONNECTION_LAYOUT:'fixture-mcp-layout'};
 deps['./mcp-business-activity']={McpBusinessActivity:AgentReview};
 const params=new URLSearchParams(business?'view=business&section='+section:'');if(requestTour)params.set('tour','start');
 if(linkedReview)params.set('mcp_review','test-review');
 if(businessReview)params.set('mcp_business_review',businessReview);
 if(linkedBooking){params.set('view','customer');params.set('booking',linkedBooking);}
 const search=params.size?'?'+params:'';
 const window={location:{search,href:'http://frontend.example.invalid/demo/workspace'+search},addEventListener:noop,removeEventListener:noop,scrollTo:noop,
  history:{replaceState:(_data,_title,url)=>{window.location={href:String(url),search:new URL(url).search};},pushState:(_data,_title,url)=>{window.location={href:String(url),search:new URL(url).search};}}};
 const document={querySelector:()=>null,activeElement:{matches:selector=>selector==='input,textarea'}};
 const Component=component('components/workspace-client.tsx','WorkspaceClient',deps,{window,document});
 function render(){h.begin();tree=Component();h.flush();}
 render();render();
 return {guest,routes,render,window,completed,document,mutations,tour:()=>find(tree,node=>node.type===Tour),chat:()=>find(tree,node=>node.type===Chat),resetCalls:()=>resetCalls,control:()=>find(tree,node=>node.type===(business?Sidebar:Footer)),crm:()=>find(tree,node=>node.type===CRMControls),
  initializations,restore:()=>{guest.state=saved;render();},startup:()=>find(tree,node=>node.type===Startup),
  assistant:()=>find(tree,node=>node.type===AssistantDialog),
  businessAgentButton:()=>find(tree,node=>node.type==='button'&&node.props['aria-haspopup']==='dialog'),
  businessActivity:()=>find(tree,node=>node.type===AgentReview),
  finishAssistantExit:()=>find(tree,node=>node.type===noop&&typeof node.props?.onExitComplete==='function').props.onExitComplete(),
  settle:async(ok=true)=>{if(ok)guest.state={...guest.state,workspace_id:'fresh-workspace'};resolve(ok?guest.state:null);for(let n=0;n<5;n++)await Promise.resolve();render();},cleanup:h.cleanup};
}

test('workspace startup replaces the whole shell until either perspective has session data',()=>{
 for(const business of [false,true]){
  const h=workspace({business,loaded:false});
  assert.ok(h.startup());assert.equal(h.control(),undefined);assert.equal(h.chat(),undefined);assert.equal(h.tour(),undefined);
  h.guest.pending=true;h.render();assert.equal(h.startup().props.pending,true);assert.equal(h.control(),undefined);
  h.guest.pending=false;h.restore();assert.equal(h.startup(),undefined);assert.ok(h.control());
  h.guest.pending=true;h.render();assert.equal(h.startup(),undefined);assert.equal(h.control().props.ready,false);
  h.cleanup();
 }
});

test('startup retry preserves a linked review and restart explicitly opens a new demo',()=>{
 const h=workspace({loaded:false,linkedReview:true});
 h.guest.error={code:'NETWORK_UNAVAILABLE',message:'Try again.'};h.render();
 assert.equal(h.startup().props.error.code,'NETWORK_UNAVAILABLE');assert.equal(h.control(),undefined);
 h.startup().props.onRetry();assert.deepEqual(h.initializations,[ [undefined,false,true], [undefined,false,true] ]);
 h.startup().props.onRestart();assert.deepEqual(h.initializations.at(-1),[undefined,true]);
 h.guest.needsZone=true;h.startup().props.onZoneChange('UTC');h.render();h.startup().props.onZoneSubmit();
 assert.deepEqual(h.initializations.at(-1),['UTC']);h.cleanup();
});

test('a customer booking link only restores the existing guest and opens the exact booking without the tour',()=>{
 const linkedBooking='550e8400-e29b-41d4-a716-446655440000';
 const h=workspace({loaded:false,linkedBooking,tourSeen:false});
 assert.deepEqual(h.initializations,[[undefined,false,true]]);
 h.guest.error={code:'NETWORK_UNAVAILABLE',message:'Try again.'};h.render();h.startup().props.onRetry();
 assert.deepEqual(h.initializations.at(-1),[undefined,false,true]);
 h.guest.error=null;h.restore();h.render();
 assert.equal(h.tour(),undefined);assert.equal(h.chat().props.linkedBooking,linkedBooking);
 assert.deepEqual(h.mutations,[]);h.cleanup();
});

test('timezone setup keeps the entered value and a visible status while saving',()=>{
 const h=hooks();
 const Startup=component('components/workspace-startup.tsx','WorkspaceStartup',{
  react:h.react,'react/jsx-runtime':jsx,'./ui':{Button:noop,Mark:noop},'./workspace-startup.module.css':{default:{}},
 });
 h.begin();const tree=Startup({error:null,needsZone:true,pending:true,zone:'UTC'});
 assert.equal(find(tree,node=>node.type==='input').props.value,'UTC');
 assert.equal(find(tree,node=>node.props?.role==='status').props.children,'Saving your timezone…');
 assert.equal(find(tree,node=>node.type===noop&&node.props.children==='Continue').props.disabled,true);
});

test('Business Connections enables the explicit uninstall control on the shared CRM panel',()=>{
 const h=workspace({business:true,section:'connections'});assert.equal(h.crm().props.manageConnection,true);assert.equal(h.crm().props.mutate,h.guest.mutate);h.cleanup();
});

test('Customer and Business Reset navigate to the choice step only after a confirmed fresh workspace',async()=>{
 for(const business of [false,true]){
  const h=workspace({business});const result=h.control().props.onReset();
  assert.equal(h.resetCalls(),1);assert.deepEqual(h.routes,[]);h.render();assert.deepEqual(h.routes,[]);
  await h.settle();assert.equal(await result,true);assert.deepEqual(h.routes,['/demo?step=connect']);
  h.render();assert.equal(h.routes.length,1);h.cleanup();
 }
});

test('failed reset stays in the workspace; verified recovery of an uncertain reset returns to choices',async()=>{
 const h=workspace();const result=h.control().props.onReset();await h.settle(false);
 assert.equal(await result,false);assert.deepEqual(h.routes,[]);
 h.guest.state={...h.guest.state,revision:2};h.render();assert.deepEqual(h.routes,[]);
 h.guest.state={...h.guest.state,workspace_id:'verified-after-retry'};h.render();
 assert.deepEqual(h.routes,['/demo?step=connect']);h.render();assert.equal(h.routes.length,1);h.cleanup();
 const ordinary=workspace();ordinary.guest.state={...ordinary.guest.state,workspace_id:'other-workspace'};ordinary.render();
 assert.deepEqual(ordinary.routes,[]);ordinary.cleanup();
});

test('workspace Reset controls are unavailable during another in-flight command',()=>{
 for(const business of [false,true]){
  const h=workspace({business});h.guest.pending=true;h.render();assert.equal(h.control().props.ready,false);
  assert.equal(h.resetCalls(),0);h.cleanup();
 }
});

test('the Reset destination mounts the existing animated connection setup, retaining ordinary welcome and OAuth entry',async()=>{
 function EntryClient(){}
 const Page=component('app/demo/page.tsx','Entry',{'react/jsx-runtime':jsx,'./welcome.css':{},'@/components/entry-client':{EntryClient}});
 const reset=await Page({searchParams:Promise.resolve({step:'connect'})});assert.equal(reset.props.resumeSetup,true);
 assert.equal((await Page({searchParams:Promise.resolve({})})).props.resumeSetup,false);
 assert.equal((await Page({searchParams:Promise.resolve({step:['connect']})})).props.resumeSetup,false);
 for(const crm of ['connected','unavailable','cancelled'])assert.equal((await Page({searchParams:Promise.resolve({crm})})).props.resumeSetup,true);
 const h=hooks();const deps={react:{...h.react,useCallback:value=>value},'react/jsx-runtime':jsx,'next/navigation':{useRouter:()=>({})},
  'motion/react':{AnimatePresence:noop,motion:{div:'div',main:'main'}},'./demo-guest':{useDemoGuest:()=>({state:{workspace_id:'fresh'},initialize:noop})},
  './ui':{ActionArrow:noop,AppHeader:noop,Badge:noop,Button:noop},'./crm-controls':{CRMControls:noop},'./guide-papers':{SampleGuideIntro:noop}};
 const Entry=component('components/entry-client.tsx','EntryClient',deps);h.begin();const tree=Entry(reset.props);
 assert.equal(find(tree,node=>node.key==='welcome'),undefined);
 const setup=find(tree,node=>node.key==='setup');assert.ok(setup);assert.equal(setup.type,'div');
 assert.deepEqual(setup.props.initial,{opacity:0,y:12});assert.deepEqual(setup.props.animate,{opacity:1,y:0});
 assert.equal(typeof setup.props.children.type,'function');h.cleanup();
});

test('mobile Business navigation closes before the app confirmation opens',()=>{
 const h=hooks();let tree,resets=0,opened=0,closed=0;
 function Reset(){}const menu={focus:noop};
 const dialog={open:false,showModal(){this.open=true;opened++;},close(){this.open=false;closed++;}};
 const deps={react:h.react,'react/jsx-runtime':jsx,'@/lib/workspace-navigation':navigation,
  './workspace-controls':{ResetDemo:Reset,PoweredBy:noop},'./view-switch':{ViewSwitch:noop}};
 const Component=component('components/business-sidebar.tsx','BusinessSidebar',deps,{window:{matchMedia:()=>({matches:true,addEventListener:noop,removeEventListener:noop})},requestAnimationFrame:noop,cancelAnimationFrame:noop});
 function render(){h.begin();tree=Component({businessName:'Juniper',page:'overview',collapsed:false,ready:true,onReset:async()=>{resets++;return true;},onNavigate:noop,onCollapse:noop,onPerspective:noop});
  const node=find(tree,value=>value.type==='dialog');if(node)node.props.ref.current=dialog;
  const button=find(tree,value=>value.props?.['aria-label']==='Open business navigation');if(button)button.props.ref.current=menu;h.flush();}
 render();render();find(tree,node=>node.props?.['aria-label']==='Open business navigation').props.onClick();render();
 assert.equal(opened,1);assert.equal(dialog.open,true);
 const reset=find(tree,node=>node.type===Reset);assert.equal(reset.props.onDialogOpen(),menu);render();
 assert.equal(dialog.open,false);assert.equal(closed,1);assert.equal(resets,0);h.cleanup();
});

function entrySetup({consented=false,status='ready',provider='hubspot',mode='connected',pending=false,routeThrows=false,reloadThrows=false}={}){
 const h=hooks(),routes=[],calls=[],reloads=[],timers=new Map();let tree,resolve,replacements=0,historyChanges=0,now=0,timerId=0;
 const response=new Promise(yes=>{resolve=yes;});
 const guest={state:{workspace_id:'workspace',crm_provider:provider,crm_mode:mode,connection:{id:'connection',provider,state:status,consented}},pending,error:null,
  mutate:(path,fields)=>{calls.push({path,fields});return response;}};
 function CRMControls(){}
 const router={push:path=>routes.push(path),replace:path=>{replacements++;if(routeThrows)throw Error('Router unavailable');routes.push(path);},prefetch:noop};
 const deps={react:{...h.react,useCallback:value=>value},'react/jsx-runtime':jsx,'next/navigation':{useRouter:()=>router},
  './demo-guest':{useDemoGuest:()=>guest},'./crm-controls':{CRMControls},'./ui':{ActionArrow:noop,AppHeader:noop,Badge:noop,Button:noop},
  'motion/react':{AnimatePresence:noop,motion:{div:'div',main:'main'}},'./guide-papers':{SampleGuideIntro:noop}};
 const Component=component('components/entry-client.tsx','EntrySetup',deps,{window:{location:{href:'http://localhost:45860/demo',replace:path=>{if(reloadThrows)throw Error('Navigation unavailable');reloads.push(path);}},history:{replaceState:()=>{historyChanges++;}},scrollTo:noop},
  setTimeout:(callback,delay)=>{const id=++timerId;timers.set(id,{callback,at:now+delay});return id;},clearTimeout:id=>timers.delete(id)});
 function render(){for(let n=0;n<2;n++){h.begin();tree=Component();h.flush();}}
 render();render();
 return {guest,routes,calls,reloads,render,replacements:()=>replacements,historyChanges:()=>historyChanges,timerCount:()=>timers.size,
  advance:ms=>{now+=ms;for(const [id,timer] of [...timers])if(timer.at<=now){timers.delete(id);timer.callback();}render();},crm:()=>find(tree,node=>node.type===CRMControls),
  skip:()=>find(tree,node=>node.props?.children==='Continue without HubSpot'&&typeof node.props.onClick==='function').props.onClick(),
  settle:async(ok=true)=>{resolve(ok?{state:{...guest.state,crm_mode:'skipped'}}:null);for(let n=0;n<8;n++)await Promise.resolve();render();},cleanup:h.cleanup};
}

test('HubSpot onboarding advances once only after the server confirms sharing for a ready real connection',()=>{
 const h=entrySetup();assert.deepEqual(h.routes,[]);assert.equal(h.crm().props.manageConnection,undefined);assert.equal(h.crm().props.onContinue,undefined);
 h.guest.pending=true;h.guest.state={...h.guest.state,connection:{...h.guest.state.connection,consented:true}};h.render();assert.deepEqual(h.routes,[]);
 h.guest.pending=false;h.render();assert.deepEqual(h.routes,['/demo/workspace?tour=start']);assert.equal(h.replacements(),1);h.render();assert.equal(h.routes.length,1);
 h.guest.state={...h.guest.state,revision:2};h.render();assert.equal(h.routes.length,1);assert.equal(h.calls.length,0);h.cleanup();
});

test('a restored sharing-approved connection resumes chat; incomplete, fake or skipped connections do not advance',()=>{
 const restored=entrySetup({consented:true});assert.deepEqual(restored.routes,['/demo/workspace?tour=start']);assert.equal(restored.calls.length,0);restored.cleanup();
 for(const options of [{status:'setup',consented:true},{consented:false},{provider:'fake',consented:true},{mode:'skipped',consented:true},{pending:true,consented:true}]){
  const h=entrySetup(options);assert.deepEqual(h.routes,[]);assert.equal(h.calls.length,0);h.cleanup();
 }
});

test('Continue without HubSpot still waits for its own successful skip and is independent of sharing',async()=>{
 for(const ok of [true,false]){
  const h=entrySetup();h.skip();h.render();assert.deepEqual(h.calls,[{path:'crm/skip',fields:{}}]);assert.deepEqual(h.routes,[]);
  await h.settle(ok);assert.deepEqual(h.routes,ok?['/demo/workspace?tour=start']:[]);assert.equal(h.replacements(),0);h.cleanup();
 }
});

test('approved entry shows real navigation progress without a competing history restore',()=>{
 const h=entrySetup({consented:true});assert.deepEqual(h.routes,['/demo/workspace?tour=start']);assert.equal(h.historyChanges(),0);
 assert.equal(h.crm().props.continuing,true);assert.equal(h.crm().props.navigationStalled,false);
 assert.equal(h.timerCount(),1);h.cleanup();assert.equal(h.timerCount(),0);h.advance(16_000);assert.deepEqual(h.reloads,[]);
});

test('a stale OAuth opening flag cannot block a server-confirmed sharing-approved workspace',()=>{
 const h=entrySetup();h.crm().props.onOpeningChange(true);h.render();assert.equal(h.crm().props.pending,true);assert.deepEqual(h.routes,[]);
 h.guest.state={...h.guest.state,connection:{...h.guest.state.connection,consented:true}};h.render();
 assert.deepEqual(h.routes,['/demo/workspace?tour=start']);assert.equal(h.crm().props.continuing,true);h.cleanup();
});

test('a stalled client route gets one same-workspace document-navigation fallback, then a finite retry state',()=>{
 const h=entrySetup({consented:true});h.advance(7_999);assert.deepEqual(h.reloads,[]);assert.equal(h.crm().props.continuing,true);
 h.advance(1);assert.deepEqual(h.reloads,['/demo/workspace?tour=start']);assert.equal(h.crm().props.continuing,true);assert.equal(h.calls.length,0);
 h.advance(8_000);assert.equal(h.crm().props.continuing,false);assert.equal(h.crm().props.navigationStalled,true);assert.equal(h.timerCount(),0);
 h.advance(60_000);assert.equal(h.reloads.length,1);assert.equal(h.routes.length,1);assert.equal(h.calls.length,0);h.cleanup();
});

test('route and document-navigation failures stop progress and retain recovery without repeating sharing',()=>{
 const route=entrySetup({consented:true,routeThrows:true});assert.equal(route.crm().props.navigationStalled,true);assert.equal(route.crm().props.continuing,false);
 assert.equal(route.timerCount(),0);assert.equal(route.calls.length,0);route.cleanup();
 const reload=entrySetup({consented:true,reloadThrows:true});reload.advance(8_000);
 assert.equal(reload.crm().props.navigationStalled,true);assert.equal(reload.crm().props.continuing,false);assert.equal(reload.timerCount(),0);assert.equal(reload.calls.length,0);reload.cleanup();
 for(const options of [{consented:false},{consented:true,pending:true},{consented:true,mode:'skipped'}]){
  const idle=entrySetup(options);idle.advance(16_000);assert.equal(idle.crm().props.continuing,false);assert.deepEqual(idle.routes,[]);assert.deepEqual(idle.reloads,[]);idle.cleanup();
 }
});


test('every explicit entry starts a tour despite completion, with welcome hidden until exit',()=>{
 const h=workspace({tourSeen:true,requestTour:true});
 assert.ok(h.tour());assert.equal(h.chat().props.welcome,false);
 assert.equal(new URL(h.window.location.href).searchParams.has('tour'),false);
 h.tour().props.onPerspective(false,'overview');h.tour().props.onClose();h.render();
 assert.equal(h.tour(),undefined);assert.equal(h.chat().props.welcome,true);
 assert.deepEqual(h.completed,['old-workspace:1']);h.cleanup();
});

test('focused composer cannot silently disable the default tour, and later workspaces start again',()=>{
 const h=workspace({tourSeen:false});assert.ok(h.tour());
 h.tour().props.onClose();h.render();assert.equal(h.tour(),undefined);
 h.guest.state={...h.guest.state,workspace_id:'new-workspace'};h.render();h.render();
 assert.ok(h.tour());assert.equal(h.chat().props.welcome,false);h.cleanup();
});

test('pending initialization, typed drafts and source readers defer rather than consume the default tour',()=>{
 const h=workspace({tourSeen:false,pending:true});assert.equal(h.tour(),undefined);
 h.chat().props.setText('Keep my draft');h.guest.pending=false;h.render();h.render();assert.equal(h.tour(),undefined);
 h.chat().props.setText('');h.document.querySelector=()=>({});h.render();h.render();assert.equal(h.tour(),undefined);
 h.document.querySelector=()=>null;h.guest.state={...h.guest.state,revision:2};h.render();h.render();assert.ok(h.tour());h.cleanup();
});

test('completed-visit refresh stays quiet, while an explicit tour exit animates the existing welcome',()=>{
 const h=workspace();assert.equal(h.tour(),undefined);assert.equal(h.chat().props.welcome,true);assert.equal(h.chat().props.animateWelcome,false);
 h.chat().props.onTour();h.render();assert.ok(h.tour());assert.equal(h.chat().props.welcome,false);
 h.tour().props.onClose();h.render();assert.equal(h.chat().props.welcome,true);assert.equal(h.chat().props.animateWelcome,true);h.chat().props.onWelcomeShown();h.render();assert.equal(h.chat().props.animateWelcome,false);h.cleanup();
});

const mcp={endpoint:'http://127.0.0.1:45863/mcp',grants:[],result:null,review:null};

test('Business opens its own connection settings and routes review decisions to the shared session',async()=>{
 const reference='550e8400-e29b-41d4-a716-446655440000';
 const businessGrant={id:'business-grant',client:'Codex'};
 const business_mcp={...mcp,grants:[{id:'customer-grant',client:'Codex'}],business_endpoint:mcp.endpoint+'/business',business_grants:[businessGrant]};
 const h=workspace({business:true,section:'requests',mcp:business_mcp,businessReview:reference,tourSeen:false});
 assert.equal(h.tour(),undefined);
 assert.equal(h.businessActivity().props.linkedReview,reference);
 assert.equal(await h.businessActivity().props.onDecision(reference,'confirm'),true);
 h.businessAgentButton().props.onClick();h.render();
 const settings=h.assistant().props;
 assert.equal(settings.role,'business');
 assert.deepEqual(settings.connection,{endpoint:business_mcp.business_endpoint,grants:[businessGrant]});
 assert.equal(await settings.onDisconnect(businessGrant.id),true);
 assert.deepEqual(h.mutations,[{path:'mcp/business-review',fields:{review_ref:reference,decision:'confirm'}},
  {path:'mcp/disconnect',fields:{grant_id:businessGrant.id}}]);
 h.cleanup();
});

test('a Business review link never starts a new workspace during initial lookup or retry',()=>{
 const h=workspace({business:true,loaded:false,businessReview:'550e8400-e29b-41d4-a716-446655440000'});
 h.guest.error={code:'NETWORK_UNAVAILABLE',message:'Try again.'};h.render();
 h.startup().props.onRetry();
 assert.deepEqual(h.initializations,[[undefined,false,true],[undefined,false,true]]);
 h.cleanup();
});

test('a linked Business review uses the shared confirmation and displays a failed booking outcome accurately',async()=>{
 const h=hooks(),decisions=[];
 function Confirmation(){}function Button(){}function Badge(){}
 const Activity=component('components/mcp-business-activity.tsx','McpBusinessActivity',{
  react:h.react,'react/jsx-runtime':jsx,'motion/react':{AnimatePresence:noop},
  '@/lib/api':{api:()=>assert.fail('The latest review should not require a separate lookup'),ApiError:Error,
   appointment:value=>value,clockReader:()=>value=>value,money:value=>value},
  '@/lib/timezone':{utcOffset:()=>'+02:00'},'./calendar-event-dialog':{cleanerName:value=>value},
  './confirmation-dialog':{ConfirmationDialog:Confirmation},'./ui':{Badge,Button},'./mcp-business-activity.module.css':{default:{}},
 });
 const reference='550e8400-e29b-41d4-a716-446655440000',current={start:'2026-12-07T09:00:00+02:00',end:'2026-12-07T11:00:00+02:00',staff_id:'ada'};
 const pending={ref:reference,status:'pending_review',action:'reschedule',current,proposed:{...current,start:'2026-12-07T13:00:00+02:00'},quote:{cents:8000,items:[{name:'Regular clean'}]}};
 const options={linkedReview:reference,pending:false,showResolved:true,onClearLink:noop,
  onDecision:async(ref,decision)=>{decisions.push({ref,decision});return true;}};
 function render(review){h.begin();const tree=Activity({...options,state:{workspace_id:'fixture',generation:1,revision:8,timezone:'Africa/Cairo',mcp:{business_review:review}}});h.flush();return tree;}
 render(pending);
 const dialog=find(render(pending),node=>node.type===Confirmation).props;
 assert.equal(dialog.confirmLabel,'Confirm new time');assert.equal(dialog.cancelLabel,'Dismiss review');
 assert.deepEqual(decisions,[]);
 await dialog.onConfirm();
 await dialog.onDismiss();
 assert.deepEqual(decisions,[{ref:reference,decision:'confirm'},{ref:reference,decision:'dismiss'}]);
 const failed=render({...pending,status:'failed',failure_message:'The selected time is no longer available.'});
 assert.equal(find(failed,node=>node.type===Confirmation),undefined);
 assert.equal(find(failed,node=>node.props?.role==='status').props.children,'The selected time is no longer available.');
 assert.equal(find(failed,node=>node.type===Badge).props.children,'Review closed');
 h.cleanup();
});

test('the Customer connection control requires MCP configuration and reflects the server-confirmed link',async()=>{
 const disabled=workspace({requestTour:true});
 assert.equal(disabled.control().props.mcp,undefined);
 assert.equal(disabled.tour().props.onAssistant,undefined);
 assert.equal(disabled.assistant(),undefined);
 disabled.cleanup();

 const h=workspace({mcp});const opener={isConnected:true};
 const control=h.control().props.mcp;assert.equal(control.connected,false);
 control.buttonRef.current=opener;control.onOpen();h.render();
 const dialog=h.assistant();assert.equal(dialog.props.connection,mcp);
 assert.equal(dialog.props.opener,opener);assert.equal(dialog.props.fallbackFocus,opener);
 assert.deepEqual(h.mutations,[]);
 const linked={...mcp,grants:[{id:'fixture-grant',client:'Codex'}]};
 h.guest.state={...h.guest.state,mcp:linked};h.render();
 assert.equal(h.control().props.mcp.connected,true);
 assert.equal(h.assistant().props.connection,linked);
 assert.equal(await h.assistant().props.onDisconnect('fixture-grant'),true);
 assert.deepEqual(h.mutations,[{path:'mcp/disconnect',fields:{grant_id:'fixture-grant'}}]);
 h.assistant().props.onClose();h.render();assert.equal(h.assistant(),undefined);h.finishAssistantExit();h.render();
 assert.equal(h.tour(),undefined);assert.equal(h.chat().props.welcome,true);assert.deepEqual(h.completed,[]);h.cleanup();
});

test('Customer consent sends direct booking permission only with the explicit opt-in',async()=>{
 for(const [role,selected] of [['customer',false],['customer',true],['business',false]]){
  const h=hooks(),approvals=[],redirects=[],origin='https://trychoreograph.com';
  const authorization={redirect_uri:'https://assistant.example.invalid/callback',state:'fixture-state'};
  const callback=new URL(authorization.redirect_uri);
  callback.search=new URLSearchParams({state:authorization.state,iss:origin,code:'test-code'});
  const dependencies={react:h.react,'react/jsx-runtime':jsx,'next/link':{default:noop},
   '@/components/ui':{ActionArrow:noop,AppHeader:noop,Button:noop},
   '@/components/verification-provider':{useVerification:()=>async()=> 'test-proof'},
   '@/lib/api':{api:async(path,options)=>{
    if(path==='mcp/consent')return {assistant:'Test assistant',scope:mcpOauth.mcpScopes[role]};
    if(path==='session')return {csrf:'test-csrf',generation:1,expires_at:new Date(Date.now()+60_000).toISOString()};
    assert.equal(path,'mcp/authorize');approvals.push(options.body);
    return {redirect_url:callback.href};
   }},'@/lib/mcp-oauth':mcpOauth,'./mcp-consent.module.css':{default:{}}};
  const Consent=component('app/demo/mcp/authorize/mcp-consent.tsx','McpConsent',dependencies,{
   window:{location:{origin,replace:url=>redirects.push(url)}},BroadcastChannel:undefined,
  });
  function render(){h.begin();const tree=Consent({authorization,role});h.flush();return tree;}
  render();await new Promise(setImmediate);
  let tree=render();const option=find(tree,node=>node.props?.type==='checkbox');
  assert.equal(Boolean(option),role==='customer');
  if(option)assert.equal(option.props.checked,false);
  if(selected){option.props.onChange({currentTarget:{checked:true}});tree=render();}
  assert.deepEqual(approvals,[]);
  find(tree,node=>node.props?.children?.[0]==='Connect this demo').props.onClick();
  await new Promise(setImmediate);
  assert.deepEqual(approvals,[{generation:1,request:authorization,...(selected?{allow_direct_booking:true}:{})}]);
  assert.deepEqual(redirects,[callback.href]);h.cleanup();
 }
});

test('the Customer dialog shows booking permission per grant',()=>{
 for(const role of ['customer','business']){
  const h=hooks();
  const Dialog=component('components/mcp-connection-dialog.tsx','McpConnectionDialog',{
   react:h.react,'react/jsx-runtime':jsx,'next/image':{default:noop},'@/lib/mcp-oauth':mcpOauth,
   './expanding-dialog':{ExpandingDialog:noop},'./mcp-copy':{McpEndpoint:noop},'./ui':{Button:noop},
   './mcp-connection.module.css':{default:{}},
  });
  h.begin();const tree=Dialog({role,connection:{endpoint:'http://localhost:45860/mcp'+(role==='business'?'/business':''),grants:[
   {id:'approved',client:'First agent',allow_direct_booking:true},{id:'review',client:'Second agent'},
  ]}});
  for(const [client,label] of [['First agent','Can book from chat'],['Second agent','Confirm in Choreograph']]){
   const grant=find(tree,node=>node.type==='span'&&node.props?.children?.[0]===client);
   assert.equal(grant.props.children[1]?.props?.children,role==='customer'?label:undefined);
  }
  h.cleanup();
 }
});

test('MCP setup suspends the tour until its dialog finishes closing, then resumes without completing the visit',()=>{
 const h=workspace({requestTour:true,mcp});const tour=h.tour();
 assert.ok(tour);assert.equal(h.assistant(),undefined);assert.equal(h.chat().props.welcome,false);
 tour.props.onAssistant();h.render();
 assert.equal(h.tour(),undefined);assert.equal(h.chat().props.welcome,false);
 assert.equal(h.assistant().props.connection,mcp);
 assert.deepEqual(h.completed,[]);
 h.assistant().props.onClose();h.render();
 assert.equal(h.assistant(),undefined);assert.equal(h.tour(),undefined);
 assert.equal(h.chat().props.welcome,false);assert.deepEqual(h.completed,[]);
 h.finishAssistantExit();h.render();
 assert.ok(h.tour().props.resumeAtMcp);assert.equal(h.assistant(),undefined);
 assert.equal(h.chat().props.welcome,false);assert.deepEqual(h.completed,[]);
 h.tour().props.onClose();h.render();
 assert.equal(h.tour(),undefined);assert.equal(h.chat().props.welcome,true);
 assert.deepEqual(h.completed,['old-workspace:1']);assert.deepEqual(h.mutations,[]);h.cleanup();
});

test('the resumed tour focuses setup on the MCP step and Next moves to Business',()=>{
 const h=hooks({layout:true}),timers=new Map();let timerId=0,business=false,tree,focused;
 const button=label=>({focus:()=>{focused=label;}});
 const close=button('Close tour'),setup=button('Set up MCP');
 const card={offsetHeight:280,querySelector:selector=>selector==='[data-mcp-setup]'&&find(tree,node=>node.props?.['data-mcp-setup'])?setup:close};
 const root={inert:false},window={addEventListener:noop,removeEventListener:noop};
 const document={body:{},documentElement:{scrollHeight:844},activeElement:null,
  querySelector:selector=>selector==='[data-demo-workspace-root]'?root:null,addEventListener:noop,removeEventListener:noop};
 const deps={react:h.react,'react/jsx-runtime':jsx,'react-dom':{createPortal:node=>node},motion:{animate:noop},
  '@/lib/tour-layout':{TOUR_FADE_MS:180,tourPanels:()=>[],tourPlacement:()=>({left:16,top:16,width:348,height:280}),tourSpotlight:noop,sameTourBox:()=>true},
  './ui':{ActionArrow:noop,Button:noop,Mark:noop}};
 const Tour=component('components/workspace-tour.tsx','WorkspaceTour',deps,{document,window,innerWidth:390,innerHeight:844,scrollY:0,
  ResizeObserver:class{observe(){}disconnect(){}},requestAnimationFrame:fn=>fn(),cancelAnimationFrame:noop,
  setTimeout:fn=>{timers.set(++timerId,fn);return timerId;},clearTimeout:id=>timers.delete(id)});
 function render(){
  h.begin();tree=Tour({business,page:'overview',resumeAtMcp:true,onPerspective:value=>{business=value;},onClose:()=>assert.fail('Next closed the tour'),onAssistant:noop});
  find(tree,node=>node.props?.className?.split(' ').includes('workspace-tour-card')).props.ref.current=card;h.flush();
 }
 function title(){return find(tree,node=>node.props?.id==='tour-title').props.children;}
 render();assert.equal(title(),'Connect your agent.');assert.equal(focused,'Set up MCP');assert.equal(root.inert,true);
 const next=find(tree,node=>Array.isArray(node.props?.children)&&node.props.children[0]==='Next');
 next.props.onClick();assert.equal(timers.size,1);
 const [[id,advance]]=timers;timers.delete(id);advance();render();
 assert.equal(business,true);assert.equal(title(),'Now, the business side.');h.cleanup();assert.equal(root.inert,false);
});

test('tour exits from every step wait for the fade and return to Customer chat, including from Business',()=>{
 for(const enabled of [true,false])for(let step=-1;step<(enabled?9:8);step++)for(const action of ['close','skip','escape','skip-during-next',...(enabled&&step===3?['assistant']:[])]){
  const h=hooks(),timers=new Map(),perspectives=[],keys=new Map();let closed=0,assistantOpened=0,id=0;
  const root={inert:false};const document={body:{},activeElement:null,querySelector:selector=>selector==='[data-demo-workspace-root]'?root:null,
   addEventListener:(type,handler)=>keys.set(type,handler),removeEventListener:(type)=>keys.delete(type)};
  const deps={react:{...h.react,useState:initial=>h.react.useState(()=>{const value=typeof initial==='function'?initial():initial;return value===-1?step:value;})},'react/jsx-runtime':jsx,'react-dom':{createPortal:node=>node},motion:{animate:noop},
   '@/lib/tour-layout':{TOUR_FADE_MS:180,tourPanels:()=>[],tourPlacement:noop,tourSpotlight:noop,sameTourBox:noop},'./ui':{ActionArrow:noop,Button:noop,Mark:noop}};
  const Tour=component('components/workspace-tour.tsx','WorkspaceTour',deps,{document,
   setTimeout:(fn,ms)=>{assert.equal(ms,180);timers.set(++id,fn);return id;},clearTimeout:key=>timers.delete(key),requestAnimationFrame:noop});
  h.begin();const tree=Tour({business:true,page:'connections',onPerspective:(...args)=>perspectives.push(args),onClose:()=>closed++,onAssistant:enabled?()=>assistantOpened++:undefined});h.flush();
  assert.equal(root.inert,true);
  const close=find(tree,node=>node.props?.['aria-label']==='Close tour').props.onClick;
  const assistant=find(tree,node=>node.props?.children==='Set up MCP');
  const title=find(tree,node=>node.props?.id==='tour-title').props.children;
  assert.equal(Boolean(assistant),enabled&&step===3);
  assert.equal(title==='Connect your agent.',enabled&&step===3);
  if(!enabled&&step===3)assert.equal(title,'Now, the business side.');
  if(step>=0)assert.ok(find(tree,node=>node.props?.children===`${step+1} of ${enabled?9:8}`));
  if(action==='skip-during-next'&&step<(enabled?8:7))find(tree,node=>Array.isArray(node.props?.children)&&['Next','Show me around'].includes(node.props.children[0])).props.onClick();
  if(action==='escape')keys.get('keydown')({key:'Escape',preventDefault:noop});
  else if(action.startsWith('skip'))find(tree,node=>node.props?.children==='Skip tour').props.onClick();
  else if(action==='assistant')assistant.props.onClick();else close();
  close();assert.equal(timers.size,1);assert.equal(closed,0);assert.equal(assistantOpened,0);assert.deepEqual(perspectives,[]);
  [...timers.values()][0]();assert.equal(closed,action==='assistant'?0:1);assert.equal(assistantOpened,action==='assistant'?1:0);
  assert.deepEqual(perspectives,[[false,'overview']]);
  h.cleanup();assert.equal(root.inert,false);
 }
});
