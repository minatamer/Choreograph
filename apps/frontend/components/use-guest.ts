'use client';
import {useCallback,useEffect,useRef,useState} from 'react';
import {api,ApiError,type SessionState,type Mutation} from '@/lib/api';
import type {components} from '@/lib/generated/api';
import type {Verify} from './verification-provider';
import type {VerificationAction} from '@/lib/turnstile';
type Operation={path:string;method:string;body:unknown;key:string;csrf:string;chatText?:string};
type ChangeHint=components['schemas']['McpSyncView'];
type RefreshResult='current'|'failed'|'aborted'|'lost';
type RefreshTask={controller:AbortController;promise:Promise<RefreshResult>};
const MCP_CHANNEL='choreograph-mcp';
function mcpChannel(){
  try{return typeof BroadcastChannel!=='undefined'?new BroadcastChannel(MCP_CHANNEL):null;}
  catch{return null;}
}
const hasSameVisit=(a:Pick<SessionState,'workspace_id'|'generation'>,b:Pick<SessionState,'workspace_id'|'generation'>)=>a.workspace_id===b.workspace_id&&a.generation===b.generation;
const problemDetails=(problem:unknown)=>problem instanceof ApiError?problem:{code:'NETWORK_UNAVAILABLE',message:'Couldn’t reach the front desk. Try again.'};
export function useGuest(autoInitialize=true,verify?:Verify){
  const [state,setState]=useState<SessionState|null>(null);
  const [pending,setPending]=useState(false);
  const [error,setError]=useState<{code:string;message:string}|null>(null);
  const [crmError,setCrmError]=useState<{code:string;message:string}|null>(null);
  const [mcpSyncError,setMcpSyncError]=useState('');
  const [checkingMcp,setCheckingMcp]=useState(false);
  const [needsZone,setNeedsZone]=useState(false);
  const serial=useRef(0);const active=useRef<AbortController|null>(null);const last=useRef<Operation|null>(null);
  const snapshot=useRef<SessionState|null>(null);
  const refreshTask=useRef<RefreshTask|null>(null);
  const discoveryUntil=useRef(0);
  const polls=useRef({key:'',count:0});
  const accept=useCallback((next:SessionState|null)=>{
    if(!next||!snapshot.current||!hasSameVisit(next,snapshot.current)){
      discoveryUntil.current=0;setCrmError(null);setMcpSyncError('');
    }
    snapshot.current=next;setState(next);
  },[]);
  const stopRefreshing=useCallback(()=>{
    refreshTask.current?.controller.abort();refreshTask.current=null;
  },[]);
  const showFailure=useCallback((problem:unknown)=>{
    const failure=problemDetails(problem);
    if(['SESSION_CHANGED','SESSION_EXPIRED','SESSION_REQUIRED'].includes(failure.code)){last.current=null;accept(null);}
    // A confirmed provider failure cannot replay an uncertain paid attempt.
    // Refresh preserves the composer's text; another Send is a new action.
    if(/^(AI_|ASSISTANT_|ANSWER_|EMBEDDING_)/.test(failure.code))last.current=null;
    setError(failure);
    return failure;
  },[accept]);
  const refresh=useCallback((kind:'mcp'|'crm'):Promise<RefreshResult>=>{
    const current=snapshot.current;
    if(!current||active.current)return Promise.resolve('aborted');
    if(refreshTask.current)return refreshTask.current.promise;
    const controller=new AbortController();const tag=serial.current;
    const interrupted=()=>controller.signal.aborted||tag!==serial.current;
    const load=async():Promise<RefreshResult>=>{
      try{
        if(kind==='mcp'){
          const hint=await api<ChangeHint>('mcp/status',{signal:controller.signal});
          if(interrupted())return 'aborted';
          if(!hasSameVisit(hint,current))throw new ApiError('SESSION_CHANGED','This demo changed. Refresh before continuing.',409);
          const reviews=[current.mcp?.review,current.mcp?.business_review];
          // Expiry can change the browser projection without committing a revision.
          const expiryDue=reviews.some(review=>review?.status==='pending_review'&&Date.parse(review.expires_at)<=Date.now())||
            [...(current.mcp?.grants??[]),...(current.mcp?.business_grants??[])].some(grant=>Date.parse(grant.expires_at)<=Date.now());
          if(!expiryDue&&hint.revision<=current.revision&&hint.connected===!!current.mcp?.grants.length&&
            Boolean(hint.business_connected)===Boolean(current.mcp?.business_grants?.length)){setMcpSyncError('');return 'current';}
        }
        const next=await api<SessionState>('session',{signal:controller.signal});
        if(interrupted())return 'aborted';
        if(!hasSameVisit(next,current))throw new ApiError('SESSION_CHANGED','This demo changed. Refresh before continuing.',409);
        if(next.revision<current.revision)return 'aborted';
        accept(next);setMcpSyncError('');setCrmError(null);
        return 'current';
      }catch(problem){
        if(interrupted())return 'aborted';
        const failure=problemDetails(problem);
        if(['SESSION_CHANGED','SESSION_EXPIRED','SESSION_REQUIRED'].includes(failure.code)){showFailure(problem);return 'lost';}
        if(kind==='mcp')setMcpSyncError('Couldn’t check for assistant updates. Your last saved details are still shown.');
        else{last.current=null;setCrmError(failure);}
        return 'failed';
      }finally{
        if(refreshTask.current?.controller===controller)refreshTask.current=null;
      }
    };
    const promise=load();refreshTask.current={controller,promise};return promise;
  },[accept,showFailure]);
  const checkMcp=useCallback(async()=>{
    if(!snapshot.current?.mcp||active.current)return false;
    setCheckingMcp(true);
    try{return await refresh('mcp')==='current';}
    finally{setCheckingMcp(false);}
  },[refresh]);
  const visit=state?`${state.workspace_id}:${state.generation}`:'';
  const mcpAvailable=Boolean(state?.mcp),paired=Boolean(state?.mcp?.grants.length||state?.mcp?.business_grants?.length);
  const crmWaiting=Boolean(state&&(state.requests.some(row=>['pending','retrying','reconciling','processing'].includes(row.crm_state))||state.connection?.state==='finishing'));
  const crmKey=state?visit+':'+state.requests.map(row=>row.id+':'+row.revision).join(',')+':'+state.connection?.state:'';
  useEffect(()=>{
    if(!visit||(!mcpAvailable&&!crmWaiting))return;
    if(polls.current.key!==crmKey)polls.current={key:crmKey,count:0};
    let timer:ReturnType<typeof setTimeout>|undefined;
    let stopped=false,checking=false,failures=0;
    const visible=()=>document.visibilityState==='visible';
    const due=()=>crmWaiting&&polls.current.count<60?'crm':mcpAvailable&&(paired||Date.now()<discoveryUntil.current)?'mcp':null;
    function schedule(){
      clearTimeout(timer);
      if(stopped||pending||!visible())return;
      const kind=due();if(!kind)return;
      const interval=kind==='crm'?2000:paired?5000:1000;
      timer=setTimeout(()=>void check(),Math.min(30_000,interval*2**Math.min(failures,4)));
    }
    async function check(focus=false){
      if(stopped||pending||checking||!visible())return;
      clearTimeout(timer);
      const kind=due()??(focus&&mcpAvailable?'mcp':null);
      if(!kind)return;
      checking=true;const result=await refresh(kind);checking=false;
      if(stopped||result==='lost')return;
      failures=result==='failed'?failures+1:0;
      if(kind==='crm'&&result!=='aborted'&&++polls.current.count===60)
        setCrmError({code:'SYNC_PENDING',message:'Sync is still pending. Refresh to check again.'});
      schedule();
    }
    const focus=()=>void check(true);
    const onVisibility=()=>{if(visible())focus();else{clearTimeout(timer);stopRefreshing();}};
    const channel=mcpAvailable?mcpChannel():null;
    if(channel)channel.onmessage=event=>{
      if(event.data!=='check')return;
      // The approval tab can return its code before the assistant exchanges it.
      discoveryUntil.current=Date.now()+10_000;focus();
    };
    window.addEventListener('focus',focus);document.addEventListener('visibilitychange',onVisibility);schedule();
    return()=>{stopped=true;clearTimeout(timer);stopRefreshing();channel?.close();window.removeEventListener('focus',focus);document.removeEventListener('visibilitychange',onVisibility);};
  },[visit,pending,mcpAvailable,paired,crmWaiting,crmKey,refresh,stopRefreshing]);
  const initialize=useCallback(async(zone?:string,restart=false,restoreOnly=false)=>{
    stopRefreshing();
    active.current?.abort();const controller=new AbortController();active.current=controller;const tag=++serial.current;
    polls.current={key:'',count:0};last.current=null;
    setPending(true);setError(null);setCrmError(null);
    try{
      let detected=zone;
      try{detected??=Intl.DateTimeFormat().resolvedOptions().timeZone;}catch{}
      let value:SessionState;
      if(restoreOnly)value=await api<SessionState>('session',{signal:controller.signal});
      else if(detected){
        let restored:SessionState|undefined;
        if(!restart){try{restored=await api<SessionState>('session',{signal:controller.signal});}
          catch(problem){if(!(problem instanceof ApiError)||problem.status!==401)throw problem;}}
        if(restored)value=restored;
        else{const key=crypto.randomUUID();let proof=await verify?.('workspace',key,controller.signal);
          const options={method:'POST',body:{timezone:detected,restart},key,signal:controller.signal};
          try{value=await api<SessionState>('session',{...options,proof});}
          catch(problem){
            if(!(problem instanceof ApiError)||problem.code!=='VERIFICATION_REQUIRED'||!verify)throw problem;
            proof=await verify('workspace',key,controller.signal,true);
            value=await api<SessionState>('session',{...options,proof});
          }}
      }else{
        try{value=await api<SessionState>('session',{signal:controller.signal});}
        catch(error){if(error instanceof ApiError&&error.status===401){accept(null);last.current=null;setNeedsZone(true);return;}throw error;}
      }
      if(tag===serial.current){accept(value);setNeedsZone(false);}
    }catch(error){
      if(tag===serial.current&&!controller.signal.aborted){
        const failure=showFailure(error);
        if(!restoreOnly&&!snapshot.current&&failure.code==='TIMEZONE_REQUIRED')setNeedsZone(true);
      }
    }
    finally{if(tag===serial.current){active.current=null;setPending(false);}}
  },[accept,showFailure,stopRefreshing,verify]);
  useEffect(()=>{if(autoInitialize)void initialize();return()=>{stopRefreshing();active.current?.abort();active.current=null;serial.current++;};},[autoInitialize,initialize,stopRefreshing]);
  const perform=useCallback(async(operation:Operation)=>{
    stopRefreshing();
    active.current?.abort();const controller=new AbortController();active.current=controller;const tag=++serial.current;
    last.current=operation;setPending(true);setError(null);
    try{
      const action:VerificationAction|undefined=operation.path==='chat'?'assistant':operation.path==='reset'?'workspace':operation.path==='documents'&&operation.method==='POST'?'documents':undefined;
      // Chat first lets the server validate its recent, session-bound human
      // receipt. Missing/expired receipts fail before any AI work and ask once.
      let proof=action&&action!=='assistant'?await verify?.(action,operation.key,controller.signal):undefined;
      let value:Mutation|SessionState;
      try{value=await api<Mutation|SessionState>(operation.path,{...operation,proof,signal:controller.signal});}
      catch(problem){
        if(!(problem instanceof ApiError)||problem.code!=='VERIFICATION_REQUIRED'||!action||!verify)throw problem;
        // Missing proof is the ordinary first check, not a failed human check.
        // An actually rejected proof keeps the existing explicit recovery UI.
        proof=await verify(action,operation.key,controller.signal,proof!==undefined);
        value=await api<Mutation|SessionState>(operation.path,{...operation,proof,signal:controller.signal});
      }
      const next='state'in value?value.state:value;
      if(tag!==serial.current||controller.signal.aborted)return null;
      accept(next);
      if(operation.path.startsWith('mcp/')){
        const channel=mcpChannel();channel?.postMessage('check');channel?.close();
      }
      return value;
    }catch(error){if(tag===serial.current&&!controller.signal.aborted)showFailure(error);return null;}
    finally{if(tag===serial.current){active.current=null;setPending(false);}}
  },[accept,showFailure,stopRefreshing,verify]);
  const mutate=useCallback((path:string,fields:Record<string,unknown>,method='POST')=>{
    if(!state)return Promise.resolve(null);
    return perform({path,method,body:{generation:state.generation,revision:state.revision,...fields},key:crypto.randomUUID(),csrf:state.csrf,
      ...(path==='chat'&&typeof fields.text==='string'?{chatText:fields.text.trim()}:{})});
  },[state,perform]);
  const reset=useCallback(()=>{
    if(!state)return Promise.resolve(null);
    return perform({path:'reset',method:'POST',body:{generation:state.generation,timezone:state.timezone},key:crypto.randomUUID(),csrf:state.csrf});
  },[state,perform]);
  const retry=useCallback(async()=>{
    if(crmError&&!error){await initialize(undefined,false,true);return null;}
    const operation=last.current;const value=operation?await perform(operation):await initialize();return value?operation?.chatText??null:null;
  },[crmError,error,perform,initialize]);
  return {state,pending,error:error??crmError,needsZone,initialize,mutate,reset,retry,checkMcp,checkingMcp,mcpSyncError};
}
