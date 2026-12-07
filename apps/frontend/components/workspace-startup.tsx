'use client';

import {useId,useRef} from 'react';
import {Button,Mark} from './ui';
import styles from './workspace-startup.module.css';

type Props={
  error:{code:string;message:string}|null;
  needsZone:boolean;
  pending:boolean;
  zone:string;
  onZoneChange:(value:string)=>void;
  onZoneSubmit:()=>void;
  onRetry:()=>void;
  onRestart:()=>void;
};

export function WorkspaceStartup({error,needsZone,pending,zone,onZoneChange,onZoneSubmit,onRetry,onRestart}:Props){
  const title=useId(),feedback=useId();
  const main=useRef<HTMLElement>(null);
  const expired=error?.code==='SESSION_EXPIRED'||error?.code==='SESSION_REQUIRED';
  const canceled=error?.code==='VERIFICATION_CANCELLED';
  const phase=needsZone?'timezone':error?canceled?'canceled':'error':'loading';
  const heading=needsZone?'Choose your timezone':phase==='loading'?'Opening Juniper’s demo':
    expired?'Open a new demo':canceled?'Verification canceled':'Couldn’t open the demo';
  const invalidZone=error?.code==='TIMEZONE_REQUIRED';
  const message=canceled?'Try again to finish verification and open the demo.':
    needsZone&&invalidZone?'Enter a valid timezone, such as UTC.':error?.message;

  function recover(action:()=>void){
    main.current?.focus({preventScroll:true});
    action();
  }

  return <main id="main" ref={main} tabIndex={-1} aria-labelledby={title} className={styles.startup} data-startup={phase}>
    <div className={styles.surface}>
      <div className={styles.content}>
        <span className={styles.mark} aria-hidden="true"><Mark/></span>
        <div role={phase==='loading'?'status':undefined}><h1 id={title}>{heading}</h1></div>
        {needsZone?<form className={styles.form} onSubmit={event=>{event.preventDefault();if(!pending)onZoneSubmit();}}>
          <p role="status">{pending?'Saving your timezone…':'We’ll use this to show appointment times.'}</p>
          <label>Timezone<input value={zone} onChange={event=>onZoneChange(event.target.value)} placeholder="UTC"
            aria-invalid={invalidZone||undefined} aria-describedby={message?feedback:undefined}
            disabled={pending} required/></label>
          {message&&<p id={feedback} role={canceled?'status':'alert'} className={canceled?undefined:styles.error}>{message}</p>}
          <Button disabled={pending}>Continue</Button>
        </form>:error&&<div className={styles.recovery}>
          <p role={canceled?'status':'alert'}>{message}</p>
          <Button type="button" onClick={()=>recover(expired?onRestart:onRetry)}>{expired?'Start a new demo':'Try again'}</Button>
        </div>}
      </div>
    </div>
  </main>;
}
