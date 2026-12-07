'use client';
import {useEffect,useLayoutEffect,useRef,useState,useTransition} from 'react';
import {useRouter} from 'next/navigation';
import {AnimatePresence,motion} from 'motion/react';
import {useDemoGuest} from './demo-guest';
import {Button} from './ui';
import {BusinessReview} from './business-review';
import {BusinessOverview} from './business-overview';
import {StaffCalendar} from './staff-calendar';
import {BusinessSidebar} from './business-sidebar';
import {HeroCollage} from './hero-collage';
import {CustomerFooter} from './workspace-controls';
import {Documents} from './documents';
import {ChatWorkspace} from './chat-workspace';
import {CRMControls} from './crm-controls';
import {WorkspaceTour} from './workspace-tour';
import {WorkspaceStartup} from './workspace-startup';
import {McpConnectionDialog,MCP_CONNECTION_LAYOUT} from './mcp-connection-dialog';
import {McpBusinessActivity} from './mcp-business-activity';
import {markTourSeen,tourVisit,tourWasSeen} from '@/lib/tour-preference';
import {businessPages,workspaceBusinessLink,workspaceCustomerBookingLink,workspaceLocation,workspaceSearch,type BusinessPage} from '@/lib/workspace-navigation';
import type {CalendarStatus} from '@/lib/appointment-status';

type TourStage = 'intro' | 'mcp-paused' | 'mcp-resumed';
const businessLinkFields=['week','request','appointment','mcp_business_review'] as const;

export function WorkspaceClient(){
 const router=useRouter();const [resetNavigating,startResetNavigation]=useTransition();const resetFrom=useRef<string|null>(null);
 const guest=useDemoGuest();const [business,setBusiness]=useState(false),[page,setPage]=useState<BusinessPage>('overview'),[collapsed,setCollapsed]=useState(false),[zone,setZone]=useState('');
 const [composerText,setComposerText]=useState(''),[calendarWeek,setCalendarWeek]=useState('');
 const [linkedReview,setLinkedReview]=useState<string|null>(null);
 const [linkedBooking,setLinkedBooking]=useState<string|null>(null);
 const [businessLink,setBusinessLink]=useState(()=>workspaceBusinessLink(''));
 const [visible,setVisible]=useState<Set<CalendarStatus>>(()=>new Set(['confirmed','completed','cancelled']));
 const [tour,setTour]=useState<TourStage|null>(null),[welcomeVisit,setWelcomeVisit]=useState<string|null>(null);
 const [mcpOpen,setMcpOpen]=useState<'customer'|'business'|null>(null);
 const mcpControl=useRef<HTMLButtonElement>(null),businessMcpControl=useRef<HTMLButtonElement>(null);
 const tourOpen=tour!==null,tourPaused=tour==='mcp-paused';
 const checkedTour=useRef<string|null>(null),shownWelcome=useRef(new Set<string>()),workspace=useRef<HTMLDivElement>(null),heading=useRef<HTMLHeadingElement>(null);
 const {state,pending,error,initialize}=guest;
 const ready=Boolean(state),restoreFocus=useRef(false),main=useRef<HTMLElement>(null);
 useEffect(()=>{
  if(!resetFrom.current||!state||state.workspace_id===resetFrom.current)return;
  checkedTour.current=tourVisit(state);resetFrom.current=null;setTour(null);startResetNavigation(()=>router.replace('/demo?step=connect'));
 },[state,router]);
 useEffect(()=>{if(!state&&!error&&!guest.needsZone){const search=window.location.search,params=new URLSearchParams(search);void initialize(undefined,false,params.has('mcp_review')||params.has('mcp_business_review')||workspaceCustomerBookingLink(search)!==null);}},[initialize]);
 useEffect(()=>{setComposerText('');setCalendarWeek('');setVisible(new Set(['confirmed','completed','cancelled']));setMcpOpen(null);},[state?.workspace_id]);
 useEffect(()=>{const restore=()=>{
  const search=window.location.search,value=workspaceLocation(search);
  setBusiness(value.business);setPage(value.page);setCalendarWeek('');setMcpOpen(null);
  setLinkedReview(new URLSearchParams(search).get('mcp_review')?.slice(0,128)??null);
  setLinkedBooking(workspaceCustomerBookingLink(search));
  setBusinessLink(workspaceBusinessLink(search));
 };restore();window.addEventListener('popstate',restore);return()=>window.removeEventListener('popstate',restore);},[]);
 useLayoutEffect(()=>{
  if(business||!ready)return;const node=workspace.current;if(!node)return;
  const htmlOverflow=document.documentElement.style.overflow,bodyOverflow=document.body.style.overflow;
  document.documentElement.style.overflow='hidden';document.body.style.overflow='hidden';window.scrollTo({top:0,behavior:'instant'});
  let frame=0;const update=()=>{node.style.setProperty('--workspace-height',`${window.visualViewport?.height??innerHeight}px`);node.style.setProperty('--workspace-top',`${window.visualViewport?.offsetTop??0}px`);};
  const schedule=()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(update);};update();
  window.addEventListener('resize',schedule);window.visualViewport?.addEventListener('resize',schedule);window.visualViewport?.addEventListener('scroll',schedule);
  return()=>{cancelAnimationFrame(frame);document.documentElement.style.overflow=htmlOverflow;document.body.style.overflow=bodyOverflow;window.removeEventListener('resize',schedule);window.visualViewport?.removeEventListener('resize',schedule);window.visualViewport?.removeEventListener('scroll',schedule);};
 },[business,ready]);
 useEffect(()=>{if(ready&&restoreFocus.current){restoreFocus.current=false;main.current?.focus({preventScroll:true});}},[ready]);
 useEffect(()=>{if(business&&!tourOpen&&!businessLink.request&&!businessLink.appointment&&!businessLink.review)heading.current?.focus({preventScroll:true});},[business,page,tourOpen,businessLink,state?.workspace_id]);
 useEffect(()=>{
  if(!state||pending||resetNavigating||resetFrom.current)return;
  const visit=tourVisit(state);if(checkedTour.current===visit||composerText||document.querySelector('.source-reader'))return;
  const url=new URL(window.location.href),requested=url.searchParams.get('tour')==='start';
  if(requested){url.searchParams.delete('tour');window.history.replaceState(null,'',url);}
  checkedTour.current=visit;
  const linked=workspaceBusinessLink(url.search);
  const linkedBusiness=workspaceLocation(url.search).business&&(linked.review||linked.request||linked.appointment);
  const completed=Boolean(linkedBusiness||workspaceCustomerBookingLink(url.search))||(!requested&&tourWasSeen(()=>sessionStorage,visit));
  if(completed)shownWelcome.current.add(visit);
  setWelcomeVisit(completed?visit:null);setTour(completed?null:'intro');
 },[state,pending,composerText,resetNavigating]);
 function finishTour(){
  if(!state)return;const visit=tourVisit(state);
  shownWelcome.current.delete(visit);
  markTourSeen(()=>sessionStorage,visit);setWelcomeVisit(visit);setTour(null);
 }
 function openAssistantFromTour(){
  setTour('mcp-paused');setMcpOpen('customer');
 }
 function navigate(value:boolean,nextPage:BusinessPage=page,replace=false){
  const changed=value!==business||nextPage!==page;setBusiness(value);setPage(nextPage);
  const url=new URL(window.location.href);url.search=workspaceSearch(url.search,value,nextPage);
  if(changed){for(const field of businessLinkFields)url.searchParams.delete(field);if(value){url.searchParams.delete('booking');setLinkedBooking(null);}setBusinessLink(workspaceBusinessLink(url.search));setMcpOpen(null);}
  if(url.href!==window.location.href)window.history[replace?'replaceState':'pushState'](null,'',url);
  if(changed)window.scrollTo({top:0,behavior:'instant'});
 }
 function clearBusinessLink(field:typeof businessLinkFields[number]){
  const url=new URL(window.location.href);
  if(!url.searchParams.has(field))return;
  url.searchParams.delete(field);window.history.replaceState(null,'',url);setBusinessLink(workspaceBusinessLink(url.search));
 }
 async function retry(){
  if(!state&&(linkedReview!==null||linkedBooking!==null||new URLSearchParams(window.location.search).has('mcp_business_review'))){await initialize(undefined,false,true);return;}
  const accepted=await guest.retry();if(accepted!==null)setComposerText(current=>current.trim()===accepted?'':current);
 }
 const destination=businessPages.find(item=>item.id===page)!;
 const defaultWeek=state?.calendar_week_start||state?.scenario.week_start||'';
 const first=state?.calendar_first_week_start??defaultWeek,last=state?.calendar_last_week_start??first;
 const week=calendarWeek||(businessLink.week&&businessLink.week>=first&&businessLink.week<=last?businessLink.week:defaultWeek);
 const perspective=(value:boolean)=>navigate(value,page,true);
 const matchingReviewLink=state&&!tourOpen&&checkedTour.current===tourVisit(state)?linkedReview:null;
 async function reset(){
  if(!state)return false;resetFrom.current=state.workspace_id;
  return Boolean(await guest.reset());
 }
 if(!state)return <WorkspaceStartup error={error} needsZone={guest.needsZone} pending={pending} zone={zone} onZoneChange={setZone}
  onZoneSubmit={()=>{restoreFocus.current=true;void initialize(zone);}}
  onRetry={()=>{restoreFocus.current=true;void retry();}}
  onRestart={()=>{restoreFocus.current=true;void initialize(undefined,true);}}/>;
 const businessConnection=state.mcp?.business_endpoint?{endpoint:state.mcp.business_endpoint,grants:state.mcp.business_grants??[]}:null;
 const showBusinessReview=businessConnection&&!tourOpen;
 const restoreOnly=linkedReview!==null||businessLink.review!==null||linkedBooking!==null;
 return <><div ref={workspace} className={business?'business-workspace':'customer-workspace'} data-collapsed={collapsed} data-demo-workspace-root>
  {!business&&state&&<HeroCollage faded/>}
  {business&&<BusinessSidebar ready={!!state&&!pending&&!resetNavigating} businessName="Juniper Cleaning" page={page} collapsed={collapsed} onCollapse={()=>setCollapsed(value=>!value)} onNavigate={value=>navigate(true,value)} onReset={reset} onPerspective={perspective}/>}
  <main id="main" ref={main} tabIndex={-1} className={`workspace-page ${business?'business-page':'customer-page'}`}>
   {error&&<div className="error-banner glass-scrollbar" role="alert"><p>{error.message}</p>{['SESSION_EXPIRED','SESSION_REQUIRED'].includes(error.code)?<Button kind="secondary" onClick={()=>void guest.initialize(undefined,true)}>Start a new demo</Button>:<div><Button kind="secondary" onClick={()=>void retry()}>Try again</Button><Button kind="quiet" onClick={()=>void initialize(undefined,false,restoreOnly)}>Refresh</Button></div>}</div>}
   {state&&<>{business?<><header className="business-page-heading business-page-heading-row"><div><h1 ref={heading} tabIndex={-1}>{destination.label}</h1><p>{destination.description}</p></div>
    {businessConnection&&<motion.button type="button" className="button secondary business-mcp-button" ref={businessMcpControl} layoutId={`${MCP_CONNECTION_LAYOUT}-business`} aria-haspopup="dialog" disabled={pending||resetNavigating} onClick={()=>setMcpOpen('business')}>
     {businessConnection.grants.length?'Business agent connected':'Connect business agent'}
    </motion.button>}</header><motion.div key={page} className="business-content" initial={{opacity:0}} animate={{opacity:1}} transition={{duration:.2}}>
    {showBusinessReview&&<McpBusinessActivity state={state} pending={pending} linkedReview={page==='requests'?businessLink.review:null} showResolved={page==='requests'} onClearLink={()=>clearBusinessLink('mcp_business_review')}
     onDecision={async(review_ref,decision)=>Boolean(await guest.mutate('mcp/business-review',{review_ref,decision}))}/>}
    {page==='overview'&&<BusinessOverview state={state} week={week} onWeek={setCalendarWeek} onNavigate={(nextPage,targetWeek)=>{if(targetWeek)setCalendarWeek(targetWeek<first?first:targetWeek>last?last:targetWeek);navigate(true,nextPage);}} pending={pending} onClear={async id=>Boolean(await guest.mutate(`calendar/${id}/clear`,{}))}/>}
    {page==='requests'&&<BusinessReview state={state} pending={pending} linkedRequest={!tourOpen?businessLink.request:null} onAction={(record,action,fields)=>guest.mutate(`requests/${record.id}/${action}`,{request_revision:record.revision,confirm:true,...fields})}/>}
    {page==='calendar'&&<StaffCalendar state={state} week={week} onWeek={setCalendarWeek} visible={visible} onVisibilityChange={setVisible} linkedAppointment={!tourOpen?businessLink.appointment:null} onCloseLink={()=>clearBusinessLink('appointment')} pending={pending} onClear={async id=>Boolean(await guest.mutate(`calendar/${id}/clear`,{}))}/>}
    {page==='guides'&&<Documents key={state.workspace_id} state={state} pending={pending} onUpload={fields=>guest.mutate('documents',fields)}/>}
    {page==='connections'&&<CRMControls state={state} pending={pending} mutate={guest.mutate} manageConnection/>}
   </motion.div></>:<ChatWorkspace key={state.workspace_id} state={state} pending={pending} text={composerText} setText={setComposerText} welcome={!tourOpen&&welcomeVisit===tourVisit(state)} animateWelcome={!shownWelcome.current.has(tourVisit(state))} onWelcomeShown={()=>shownWelcome.current.add(tourVisit(state))} onSend={text=>guest.mutate('chat',{text})} onEdit={fields=>guest.mutate('draft',fields,'PUT')} onSubmit={request=>void (request?guest.mutate(`requests/${request.id}/approve`,{request_revision:request.revision,confirm:true}):guest.mutate('bookings',{accept_quote:true}))} onBookingAction={(record,action,fields)=>guest.mutate(`requests/${record.id}/${action}`,{request_revision:record.revision,confirm:true,...fields})} onBusiness={()=>navigate(true,'requests')} onTour={()=>setTour('intro')} linkedBooking={tourOpen?null:linkedBooking} mcpActions={{linkedReview:matchingReviewLink,onDecision:async(review_ref,decision)=>Boolean(await guest.mutate('mcp/review',{review_ref,decision})),onRefresh:guest.checkMcp}}/>}</>}
  </main>{!business&&<CustomerFooter ready={!!state&&!pending&&!resetNavigating} onReset={reset} onPerspective={perspective}
    mcp={state?.mcp?{connected:state.mcp.grants.length>0,buttonRef:mcpControl,onOpen:()=>setMcpOpen('customer')}:undefined}/>}
 </div>{state&&tourOpen&&!tourPaused&&<WorkspaceTour key={state.workspace_id} business={business} page={page} onPerspective={(value,nextPage)=>navigate(value,nextPage??page,true)} onClose={finishTour} onAssistant={state.mcp?openAssistantFromTour:undefined} resumeAtMcp={tour==='mcp-resumed'}/>}
 <AnimatePresence onExitComplete={()=>setTour(current=>current==='mcp-paused'?'mcp-resumed':current)}>
 {mcpOpen==='customer'&&(!tourOpen||tourPaused)&&!business&&state?.mcp&&<McpConnectionDialog key="mcp-connection" connection={state.mcp}
  opener={mcpControl.current} fallbackFocus={mcpControl.current} onClose={()=>setMcpOpen(null)}
  onCheck={guest.checkMcp} checking={guest.checkingMcp} syncError={guest.mcpSyncError??undefined}
  onDisconnect={async grant_id=>Boolean(await guest.mutate('mcp/disconnect',{grant_id}))}/>}
 {mcpOpen==='business'&&!tourOpen&&business&&businessConnection&&<McpConnectionDialog key="mcp-connection-business" role="business" connection={businessConnection}
  opener={businessMcpControl.current} fallbackFocus={heading.current} onClose={()=>setMcpOpen(null)}
  onCheck={guest.checkMcp} checking={guest.checkingMcp} syncError={guest.mcpSyncError??undefined}
  onDisconnect={async grant_id=>Boolean(await guest.mutate('mcp/disconnect',{grant_id}))}/>}
 </AnimatePresence></>;
}
