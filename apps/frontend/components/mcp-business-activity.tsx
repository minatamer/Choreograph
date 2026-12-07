'use client';

import {useEffect,useRef,useState} from 'react';
import {AnimatePresence} from 'motion/react';
import {api,ApiError,appointment,clockReader,money,type SessionState} from '@/lib/api';
import {utcOffset} from '@/lib/timezone';
import {cleanerName} from './calendar-event-dialog';
import {ConfirmationDialog} from './confirmation-dialog';
import {Badge,Button} from './ui';
import styles from './mcp-business-activity.module.css';

type Review=NonNullable<NonNullable<SessionState['mcp']>['business_review']>;
type Decision='confirm'|'dismiss';
type LinkedResult={key:string;review?:Review;unavailable?:boolean};
type Props={
 state:SessionState;
 linkedReview:string|null;
 pending:boolean;
 showResolved:boolean;
 onClearLink:()=>void;
 onDecision:(reference:string,decision:Decision)=>Promise<boolean>;
};

const actions:Record<Review['action'],{label:string;confirm:string;notice:string;saved:string}>={
 approve:{label:'Approve this request',confirm:'Approve and book',notice:'This confirms the booking for the proposed time.',saved:'Booking approved'},
 decline:{label:'Decline this request',confirm:'Decline request',notice:'This closes the request without reserving a time.',saved:'Request declined'},
 reschedule:{label:'Reschedule this booking',confirm:'Confirm new time',notice:'The existing slot stays reserved until the new time is confirmed.',saved:'Booking rescheduled'},
 cancel:{label:'Cancel this booking',confirm:'Confirm cancellation',notice:'This releases the reserved time.',saved:'Booking cancelled'},
 complete:{label:'Mark this clean completed',confirm:'Mark completed',notice:'This records the job as completed.',saved:'Job marked complete'},
};

const outcomes={
 dismissed:{title:'Review dismissed',message:'Your previous booking details still apply.'},
 stale:{title:'This review changed',message:'Ask your agent to check the request and prepare a fresh review.'},
 expired:{title:'This review expired',message:'Ask your agent to prepare a fresh review.'},
 failed:{title:'This review could not be saved',message:'Ask your agent to check the request and prepare a fresh review.'},
};

function BookingTime({slot,zone,label}:{slot:Review['current'];zone:string;label:string}){
 return <div className="management-current"><strong>{label}</strong>
  <span>{appointment(slot.start,zone)}{slot.end&&`–${clockReader(zone)(slot.end)}`}</span>
  <small>{utcOffset(zone,slot.start)} · {slot.staff_id?cleanerName(slot.staff_id):'No cleaner assigned'}</small>
 </div>;
}

export function McpBusinessActivity({state,linkedReview,pending,showResolved,onClearLink,onDecision}:Props){
 const latest=state.mcp?.business_review;
 const target=linkedReview&&latest?.ref!==linkedReview?linkedReview:null;
 const lookupKey=target?`${state.workspace_id}:${state.generation}:${target}`:null;
 const [lookup,setLookup]=useState<LinkedResult|null>(null);
 const [fetchAttempt,setFetchAttempt]=useState(0);
 const [opened,setOpened]=useState<string|null>(null);
 const [shown,setShown]=useState<string|null>(null);
 const opener=useRef<HTMLButtonElement>(null),panel=useRef<HTMLElement>(null);
 useEffect(()=>{
  if(!target||!lookupKey)return;
  const controller=new AbortController();
  const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(10_000)]);
  void api<Review>(`mcp/business-review/${target}`,{signal}).then(review=>{
   if(!controller.signal.aborted)setLookup({key:lookupKey,review:review.ref===target?review:undefined,unavailable:review.ref!==target});
  },error=>{
   if(!controller.signal.aborted)setLookup({key:lookupKey,unavailable:error instanceof ApiError&&[401,403,404,410].includes(error.status)});
  });
  return()=>controller.abort();
 },[target,lookupKey,state.revision,fetchAttempt]);

 const match=lookupKey===lookup?.key?lookup:null;
 const review=target?match?.review:latest;
 const canReview=review?.status==='pending_review';
 const reviewRef=review?.ref;
 const expiresAt=review?.expires_at;
 useEffect(()=>{if(linkedReview&&canReview&&reviewRef===linkedReview){setOpened(linkedReview);setShown(linkedReview);}},[linkedReview,canReview,reviewRef]);
 useEffect(()=>{
  if(!target||!canReview||!expiresAt)return;
  const delay=Date.parse(expiresAt)-Date.now();
  if(!Number.isFinite(delay)||delay<=0)return;
  const timer=setTimeout(()=>setFetchAttempt(attempt=>attempt+1),delay);
  return()=>clearTimeout(timer);
 },[target,canReview,expiresAt]);

 function close(){setOpened(null);}
 function closeNotice(){setShown(null);onClearLink();}

 if(target&&!review){
  return <section className={styles.panel} aria-label="Assistant booking review">
   <div><h2>{match?(match.unavailable?'Review unavailable in this demo':'Couldn’t load the booking review'):'Opening booking review'}</h2>
    <p role={match?'alert':'status'}>{match?(match.unavailable?'Open the review from the Juniper demo where you connected your agent.':'Try opening the review again.'):'Checking this demo for your agent’s review…'}</p></div>
   {match&&!match.unavailable&&<Button type="button" kind="secondary" onClick={()=>{setLookup(null);setFetchAttempt(attempt=>attempt+1);}}>Try again</Button>}
   {match&&<Button type="button" kind="quiet" onClick={closeNotice}>Close notice</Button>}
  </section>;
 }
 if(!review||(!canReview&&!linkedReview&&!showResolved&&shown!==review.ref))return null;
 const action=actions[review.action];
 const outcome=review.status==='pending_review'?{title:action.label,message:'Prepared by your Business agent.'}:
  review.status==='confirmed'?{title:action.saved,message:'The change was saved in this demo.'}:outcomes[review.status];

 return <>
  <section ref={panel} tabIndex={-1} className={styles.panel} aria-label="Assistant booking review">
   <div><h2>{outcome.title}</h2><p role="status">{review.failure_message??outcome.message}</p></div>
   {canReview?<button ref={opener} type="button" className="button secondary" disabled={pending} aria-haspopup="dialog"
    onClick={()=>{setOpened(review.ref);setShown(review.ref);}}>Review booking action</button>:
    <div className={styles.statusActions}><Badge tone={review.status==='confirmed'?'green':'neutral'}>{review.status==='confirmed'?'Saved':'Review closed'}</Badge>
     {linkedReview&&<Button type="button" kind="quiet" onClick={closeNotice}>Close notice</Button>}</div>}
  </section>
  <AnimatePresence>
   {canReview&&opened===review.ref&&<ConfirmationDialog key={review.ref} layoutId={`business-agent-review-${review.ref}`}
    title={action.label} eyebrow="Business agent review" confirmLabel={action.confirm} cancelLabel="Dismiss review"
    pending={pending} opener={opener.current} fallbackFocus={panel.current} onClose={close}
    onConfirm={()=>onDecision(review.ref,'confirm')} onDismiss={()=>onDecision(review.ref,'dismiss')}
    errorMessage="We couldn’t verify this update. Close the review and check the current request before trying again.">
    <p className={styles.summary}><strong>{review.quote.items.map(item=>item.name).join(' + ')}</strong> · {money(review.quote.cents)}</p>
    <div className={styles.comparison}>
     <BookingTime slot={review.current} zone={state.timezone} label={review.action==='approve'||review.action==='decline'?'Requested time':'Current appointment'}/>
     {review.proposed&&<BookingTime slot={review.proposed} zone={state.timezone} label="Proposed appointment"/>}
    </div>
    <p>{action.notice}</p>
   </ConfirmationDialog>}
  </AnimatePresence>
 </>;
}
