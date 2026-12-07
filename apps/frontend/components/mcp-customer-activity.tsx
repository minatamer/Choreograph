'use client';
import {useRef,useState,type RefObject} from 'react';
import {AnimatePresence} from 'motion/react';
import {appointment,clockReader,duration,money,type SessionState} from '@/lib/api';
import {utcOffset} from '@/lib/timezone';
import {GuideReaderDialog} from './guide-reader-dialog';
import {Badge,Button} from './ui';

type McpSession=NonNullable<SessionState['mcp']>;
type Result=NonNullable<McpSession['result']>;
type Review=NonNullable<McpSession['review']>;
type Decision='confirm'|'dismiss';
export type McpCustomerActions={
  linkedReview:string|null;
  onDecision:(reference:string,decision:Decision)=>Promise<boolean>;
  onRefresh:()=>Promise<boolean>;
};
const dayDate=new Intl.DateTimeFormat(undefined,{weekday:'short',month:'short',day:'numeric',timeZone:'UTC'});
const dayStatus={busy:'No fitting times',closed:'Closed',past:'Past',outside:'Outside booking window'};

function GuideResult({result}:{result:Extract<Result,{kind:'guides'}>}){
  const [selected,setSelected]=useState<{version_id:string;page:number}|null>(null);
  const opener=useRef<HTMLElement|null>(null);
  return <><div className="mcp-guide-results">{result.passages.map((passage,index)=><div key={passage.version_id+':'+passage.page+':'+index}>
    <blockquote>{passage.excerpt}</blockquote>
    <button className="button quiet mcp-source-open" type="button" aria-haspopup="dialog" onClick={event=>{
      opener.current=event.currentTarget;setSelected({version_id:passage.version_id,page:passage.page});
    }}>{passage.title} <small>{passage.section||`Page ${passage.page}`}</small></button>
  </div>)}</div><AnimatePresence>{selected&&<GuideReaderDialog key={selected.version_id+':'+selected.page} selection={selected} opener={opener.current} onClose={()=>setSelected(null)}/>}</AnimatePresence></>;
}

function ActivityResult({result,zone}:{result:Result;zone:string}){
  const title={guides:'Juniper’s guides',quote:'Your cleaning quote',appointments:'Appointment options'}[result.kind];
  const quote=result.kind==='quote'?result.quote:result.kind==='appointments'?result.window.quote:null;
  const time=clockReader(zone);
  return <section className="chat-review mcp-activity" aria-label={title}>
    <div className="card-heading"><h3>{title}</h3><Badge>From your assistant</Badge></div>
    {result.kind==='guides'&&<GuideResult result={result}/>}
    {quote&&<div className="chat-review-facts"><div><strong>{quote.items.map(item=>item.name).join(' + ')}</strong><small>{duration(quote.minutes)}</small></div><strong className="chat-review-price">{money(quote.cents)}</strong></div>}
    {result.kind==='appointments'&&<>
      {!quote&&<p>Possible openings. Choose a cleaning and home size for exact times.</p>}
      <ul className="mcp-appointment-days">{result.window.days.map(day=><li key={day.date}>
        <strong>{dayDate.format(new Date(day.date+'T12:00:00Z'))}</strong>
        {day.slots.length?<ul>{day.slots.map(slot=><li key={slot.start}>{time(slot.start)}–{time(slot.end)} · {utcOffset(zone,slot.start)}</li>)}</ul>:
          <span>{day.status==='available'?'Possible openings':dayStatus[day.status]}</span>}
      </li>)}</ul>
    </>}
  </section>;
}

function ReviewCard({review,session,pending,anchor,actions}:{review:Review;session:SessionState;pending:boolean;anchor:RefObject<HTMLElement|null>;actions:McpCustomerActions}){
  const [working,setWorking]=useState<Decision|'check'|null>(null);
  const [checkNeeded,setCheckNeeded]=useState(false);
  const actionActive=useRef(false);
  const stale=review.status==='stale'||(review.status==='pending_review'&&review.revision!==session.revision);
  const expired=review.status==='expired';
  const reviewable=review.status==='pending_review'&&!stale;
  const dismissible=reviewable||stale||expired;
  const sharing=session.crm_mode==='connected'&&session.connection?.state==='ready'&&session.connection.consented;
  const heading=stale?'This review changed':expired?'This review expired':review.status==='dismissed'?'Review dismissed':review.status==='confirmed'?'Booking confirmed':'Review your assistant’s booking';

  async function execute(decision:Decision|'check'){
    if(actionActive.current||pending)return;
    if(decision==='confirm'&&(!reviewable||checkNeeded))return;
    if(decision==='dismiss'&&(!dismissible||checkNeeded))return;
    actionActive.current=true;setWorking(decision);
    try{
      if(decision!=='check'&&await actions.onDecision(review.ref,decision)){setCheckNeeded(false);return;}
      setCheckNeeded(!await actions.onRefresh());
    }catch{setCheckNeeded(true);}
    finally{actionActive.current=false;setWorking(null);}
  }

  return <section ref={anchor} tabIndex={-1} className="chat-review mcp-activity" aria-label={heading} aria-busy={Boolean(working)||undefined}>
    <div className="card-heading"><h3>{heading}</h3><Badge tone={review.status==='confirmed'?'green':reviewable?'blue':'neutral'}>{reviewable?'Awaiting your review':'Sample appointment'}</Badge></div>
    <div className="chat-review-facts"><div><strong>{review.quote.items.map(item=>item.name).join(' + ')}</strong>
      <span>{appointment(review.start,session.timezone)}–{clockReader(session.timezone)(review.end)}</span>
      <small>{utcOffset(session.timezone,review.start)} · {duration(review.quote.minutes)}</small></div><strong className="chat-review-price">{money(review.quote.cents)}</strong></div>
    {(stale||expired)&&<p>Ask your assistant to check the current quote and available times again.</p>}
    {review.status==='dismissed'&&<p>No appointment was reserved.</p>}
    {dismissible&&(checkNeeded?<div className="review-selection-status" role="status"><p>We couldn’t verify the outcome. Check the current booking status before trying again.</p>
      <Button kind="secondary" type="button" busy={working==='check'} disabled={pending} onClick={()=>void execute('check')}>Check booking status</Button></div>:<>
      {reviewable&&sharing&&<p>This sample booking will be shared with {session.connection?.destination_label??'your connected CRM'}.</p>}
      <div className="chat-review-send mcp-review-actions">{reviewable&&<Button type="button" busy={working==='confirm'} disabled={pending||!!working} onClick={()=>void execute('confirm')}>Book this clean</Button>}
        <Button type="button" kind="quiet" busy={working==='dismiss'} disabled={pending||!!working} onClick={()=>void execute('dismiss')}>Dismiss review</Button></div>
    </>)}
  </section>;
}

export function McpCustomerActivity({session,pending,reviewAnchor,actions}:{session:SessionState;pending:boolean;reviewAnchor:RefObject<HTMLElement|null>;actions:McpCustomerActions}){
  const result=session.mcp?.result,review=session.mcp?.review;
  const mismatched=actions.linkedReview!==null&&actions.linkedReview!==review?.ref;
  const hasReceipt=review?.status==='confirmed'&&review.request_id&&session.messages.some(message=>message.request_id===review.request_id&&message.cards.includes('booking'));
  if(!result&&!review&&!mismatched)return null;
  const resultNotices={guides:'Your assistant found passages in Juniper’s guides.',quote:'Your assistant prepared a cleaning quote.',appointments:'Your assistant checked the appointment options.'};
  const notice=review?.status==='pending_review'?'A sample booking is ready for your review.':result?resultNotices[result.kind]:'';
  return <div className="mcp-customer-results"><span className="sr-only" role="status">{notice}</span>
    {mismatched&&<p role="status" className="mcp-review-notice">This booking review is unavailable in the open demo.</p>}
    {result&&<ActivityResult result={result} zone={session.timezone}/>}
    {review&&!hasReceipt&&<ReviewCard key={review.ref} session={session} review={review} pending={pending} anchor={reviewAnchor} actions={actions}/>}
  </div>;
}
