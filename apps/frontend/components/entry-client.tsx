'use client';
import {useDemoGuest} from './demo-guest';
import {ActionArrow,AppHeader,Badge,Button} from './ui';
import {CRMControls} from './crm-controls';
import {useCallback,useEffect,useRef,useState,useTransition} from 'react';
import {useRouter} from 'next/navigation';
import {AnimatePresence,motion} from 'motion/react';
import {SampleGuideIntro} from './guide-papers';

const previewSteps=[
 {label:'Ask a question',path:'M8 17H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-6l-5 4v-4Zm3-9a2 2 0 1 1 3 1.7c-1 .6-2 .8-2 2.3M12 14h.01'},
 {label:'Get a quote',path:'M8 3h8l4 4v14H4V3h4Zm8 0v5h4M8 11h6M8 15h8M8 18h5'},
 {label:'Book a clean',path:'M7 3v4M17 3v4M3 10h18M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm3 10 3 3 5-5'},
];
const frontDeskPath='/demo/workspace?tour=start';

export function EntryClient({resumeSetup=false}:{resumeSetup?:boolean}){
 const guest=useDemoGuest();const {state,pending,error,needsZone,initialize}=guest;
 const [requested,setRequested]=useState(resumeSetup);const [zone,setZone]=useState('');
 // The welcome starts at the top, including a refresh of an old scroll offset.
 useEffect(()=>{window.scrollTo({top:0,behavior:'instant'});},[]);
 useEffect(()=>{if(resumeSetup&&!state)void initialize();},[resumeSetup,initialize]);
 function start(){if(pending)return;setRequested(true);if(!state)void initialize(needsZone?zone:undefined);}
 const started=requested&&!!state;
 return <div className="entry-shell"><AppHeader/><AnimatePresence mode="wait">{started?
  <motion.div key="setup" initial={{opacity:0,y:12}} animate={{opacity:1,y:0}} transition={{duration:.3}}><EntrySetup/></motion.div>:
  <motion.main key="welcome" id="main" className="entry-page entry-welcome" exit={{opacity:0,y:-12}} transition={{duration:.2}} aria-labelledby="demo-welcome-title">
   <motion.div className="entry-welcome-copy" initial={{opacity:0,y:14}} animate={{opacity:1,y:0}} transition={{duration:.55,ease:[.16,1,.3,1]}}><h1 id="demo-welcome-title">Meet Juniper Cleaning.</h1><p className="entry-intro">A fictional home-cleaning company. You’ll try its front desk, with a ready-made schedule and business documents.</p></motion.div>
   <div className="entry-choices">
    <motion.article className="intro-guides" initial={{opacity:0,y:24,scale:.985}} animate={{opacity:1,y:0,scale:1}} transition={{duration:.65,delay:.08,ease:[.16,1,.3,1]}}><SampleGuideIntro/></motion.article>
    <motion.article className="subtle intro-next" initial={{opacity:0,y:24,scale:.985}} animate={{opacity:1,y:0,scale:1}} transition={{duration:.65,delay:.16,ease:[.16,1,.3,1]}}><h2>Try the front desk.</h2>
     <ol className="entry-preview-steps" aria-label="Try the AI front desk">
      {previewSteps.map(({label,path},index)=><motion.li key={label} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{duration:.4,delay:.24+index*.08,ease:[.16,1,.3,1]}}><span className={`entry-step-icon step-${index}`}><svg aria-hidden="true" viewBox="0 0 24 24" fill="none"><path d={path} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg></span><span>{label}</span></motion.li>)}
     </ol>
     <form className="entry-continue" onSubmit={event=>{event.preventDefault();start();}}>
     {error&&<EntryFeedback title="Couldn’t start the demo" message={error.message}/>}
     {needsZone&&<label className="demo-timezone">Choose your timezone<input value={zone} onChange={event=>setZone(event.target.value)} placeholder="UTC" disabled={pending} required/></label>}
     <Button busy={pending}>Continue<ActionArrow/></Button><small>No signup needed.</small>
     </form>
    </motion.article>
   </div>
  </motion.main>
 }</AnimatePresence></div>;
}

function EntrySetup(){
 const guest=useDemoGuest();const {state,pending,error}=guest;const router=useRouter();
 const [navigating,startNavigation]=useTransition();const [destination,setDestination]=useState<'skip'|'connected'|null>(null);
 const [entryNavigation,setEntryNavigation]=useState<'idle'|'opening'|'reloading'|'stalled'>('idle');
 const [openingHubSpot,setOpeningHubSpot]=useState(false);const openingFrontDesk=entryNavigation==='opening'||entryNavigation==='reloading';const busy=pending||navigating||openingHubSpot||openingFrontDesk;
 const hubSpotOpening=useCallback((opening:boolean)=>{setOpeningHubSpot(opening);if(opening)setDestination('connected');},[]);
 const [notice,setNotice]=useState('');
 const heading=useRef<HTMLHeadingElement>(null);const continued=useRef<string|null>(null);
 useEffect(()=>{const value=new URL(window.location.href).searchParams.get('crm');if(value==='unavailable')setNotice('The HubSpot connection could not be completed. You can continue without HubSpot.');if(value==='cancelled')setNotice('Connection cancelled. No HubSpot records were sent.');window.scrollTo(0,0);heading.current?.focus({preventScroll:true});router.prefetch('/demo/workspace');},[router]);
 useEffect(()=>{
  const connection=state?.connection;
  if(!state||pending||openingFrontDesk||destination==='skip'||state.crm_provider!=='hubspot'||state.crm_mode!=='connected'||connection?.provider!=='hubspot'||connection.state!=='ready'||!connection.consented)return;
  const key=state.workspace_id+':'+connection.id;if(continued.current===key)return;
  continued.current=key;setOpeningHubSpot(false);setDestination('connected');setEntryNavigation('opening');
  startNavigation(()=>{try{router.replace(frontDeskPath);}catch{setEntryNavigation('stalled');}});
 },[state,pending,openingFrontDesk,destination,router]);
 useEffect(()=>{
  if(!openingFrontDesk)return;
  const timer=setTimeout(()=>{
   if(entryNavigation==='opening'){
    setEntryNavigation('reloading');
    try{window.location.replace(frontDeskPath);}catch{setEntryNavigation('stalled');}
   }else setEntryNavigation('stalled');
  },8_000);
  return()=>clearTimeout(timer);
 },[entryNavigation,openingFrontDesk]);
 function skip(){if(busy)return;setDestination('skip');startNavigation(async()=>{const result=await guest.mutate('crm/skip',{});if(result)startNavigation(()=>router.push(frontDeskPath));});}
 return <main id="main" className="entry-page entry-setup"><h1 ref={heading} tabIndex={-1}>Juniper Cleaning</h1><p className="entry-intro">Both paths use Juniper’s documents, assistant and schedule. Connect your HubSpot to follow approved bookings in your own account.</p>
  <div className="entry-choices"><article>{state&&<CRMControls state={state} pending={busy} mutate={guest.mutate} continuing={openingFrontDesk} navigationStalled={entryNavigation==='stalled'} onOpeningChange={hubSpotOpening} feedback={error&&destination!=='skip'?<EntryFeedback title="Couldn’t connect to HubSpot" message={error.message}/>:notice?<EntryFeedback kind="notice" title="HubSpot connection" message={notice}/>:undefined}/>}</article><article className="subtle"><Badge tone="neutral">No connection needed</Badge><h2>Continue without HubSpot</h2><p>The complete Juniper experience: questions with sources, a quote, a time and a reviewed booking. Nothing is sent to HubSpot.</p>{error&&destination==='skip'&&<EntryFeedback title="Couldn’t continue yet" message={error.message}/>}<Button kind="secondary" disabled={!state||busy} busy={navigating&&destination==='skip'} onClick={skip}>Continue without HubSpot</Button></article></div></main>;
}

function EntryFeedback({title,message,kind='error'}:{title:string;message:string;kind?:'error'|'notice'}){
 return <motion.div className={`entry-feedback ${kind}`} role={kind==='error'?'alert':'status'} initial={{opacity:0,y:4}} animate={{opacity:1,y:0}} transition={{duration:.18}}>
  <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"><circle cx="12" cy="12" r="9"/><path d="M12 7v6m0 3h.01"/></svg><div><strong>{title}</strong><p>{message}</p></div>
 </motion.div>;
}
