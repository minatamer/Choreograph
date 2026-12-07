'use client';

import {useEffect, useId, useRef, useState} from 'react';
import Link from 'next/link';

export function LandingJuniperInfo(){
  const noteId=useId();
  const trigger=useRef<HTMLAnchorElement>(null);
  const [showNote,setShowNote]=useState(false);

  useEffect(()=>{
    if(!showNote)return;
    function dismissOnEscape(event:KeyboardEvent){
      if(event.key==='Escape')setShowNote(false);
    }
    document.addEventListener('keydown',dismissOnEscape);
    return()=>document.removeEventListener('keydown',dismissOnEscape);
  },[showNote]);

  return <span className="landing-juniper-info"
    onPointerEnter={event=>{if(event.pointerType==='mouse')setShowNote(true);}}
    onPointerLeave={()=>{if(!trigger.current?.matches(':focus-visible'))setShowNote(false);}}>
    <Link href="/demo" className="landing-juniper-name" ref={trigger} aria-describedby={noteId}
      onFocus={event=>{if(event.currentTarget.matches(':focus-visible'))setShowNote(true);}}
      onBlur={()=>setShowNote(false)}>Juniper Cleaning</Link>
    <span className="landing-juniper-note" id={noteId} role="tooltip" hidden={!showNote}>
      <span>The fictional home-cleaning company in this demo.</span>
    </span>
  </span>;
}
