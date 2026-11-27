'use client';
import {useEffect,useId,useRef,useState} from 'react';
import type {DocumentUpload,KnowledgeDocument,Mutation,SessionState} from '@/lib/api';
import {encodeDocumentFile,MAX_PDF_BYTES,MAX_TEXT_FILE_BYTES} from '@/lib/document-files';
import {Button,Badge,Spinner} from './ui';
import type {SourceSelection} from './source-reader';
import {GuideReaderDialog} from './guide-reader-dialog';
import {cardSpring} from './expanding-dialog';
import {SourceThumbnail} from './source-thumbnail';
import {AnimatePresence,LayoutGroup,motion,useReducedMotion} from 'motion/react';
type Props={state:SessionState;pending:boolean;onUpload:(fields:DocumentUpload)=>Promise<Mutation|SessionState|null>};
type Notice={phase:'processing'|'ready'|'error';message:string};
export function Documents({state,pending,onUpload}:Props){
  const group=useId();const opener=useRef<HTMLElement|null>(null);
  const [selection,setSelection]=useState<SourceSelection|null>(null);
  const [notice,setNotice]=useState<Notice|null>(null);
  const picker=useRef<HTMLInputElement|null>(null);
  const uploadButton=useRef<HTMLButtonElement|null>(null);
  const status=useRef<HTMLParagraphElement|null>(null);
  const activeUpload=useRef<AbortController|null>(null);
  const returnFocus=useRef(false);
  const processing=notice?.phase==='processing';
  const atCapacity=!state.uploads_left;
  const attemptsUsed=!state.upload_attempts_left;
  const uploadDisabled=pending||processing||atCapacity||attemptsUsed;
  const originals=state.documents.filter(doc=>!doc.private);
  const uploads=state.documents.filter(doc=>doc.private);
  useEffect(()=>{
    setNotice(null);
    return()=>{activeUpload.current?.abort();activeUpload.current=null;returnFocus.current=false;};
  },[state.workspace_id,state.generation]);
  useEffect(()=>{
    if(pending||processing||!returnFocus.current)return;
    returnFocus.current=false;
    if(document.activeElement!==document.body&&document.activeElement!==uploadButton.current)return;
    (uploadDisabled?status.current:uploadButton.current)?.focus({preventScroll:true});
  },[pending,processing,uploadDisabled]);
  const selected=selection&&state.documents.some(doc=>doc.id===selection.version_id)?selection:null;
  useEffect(()=>{if(selection&&!selected)setSelection(null);},[selection,selected]);
  async function uploadFile(file:File){
    if(uploadDisabled||activeUpload.current)return;
    const controller=new AbortController();activeUpload.current=controller;
    const {signal}=controller;
    returnFocus.current=document.activeElement===uploadButton.current||document.activeElement===document.body;
    setNotice({phase:'processing',message:'Preparing your document…'});
    const unconfirmed='Couldn’t confirm the upload. Refresh to check your documents.';
    let failure='The file couldn’t be read. Choose it again to retry.';
    try{
      const extension=file.name.split('.').at(-1)?.toLowerCase();
      if(!file.name.includes('.')||(extension!=='pdf'&&extension!=='txt'&&extension!=='md')){
        setNotice({phase:'error',message:'Choose a PDF, TXT or Markdown file.'});return;
      }
      const isPdf=extension==='pdf';
      if(!file.size){setNotice({phase:'error',message:'This file is empty. Choose a document with text.'});return;}
      if(file.size>(isPdf?MAX_PDF_BYTES:MAX_TEXT_FILE_BYTES)){
        setNotice({phase:'error',message:isPdf?'Choose a PDF up to 5 MiB.':'Choose a TXT or Markdown file up to 2 MiB.'});return;
      }
      const data=await encodeDocumentFile(file,signal);signal.throwIfAborted();
      failure=unconfirmed;
      setNotice({phase:'processing',message:'Adding your document…'});
      const result=await onUpload({kind:isPdf?'pdf':'text',filename:file.name,data});
      if(signal.aborted)return;
      if(!result){setNotice(null);return;} // The workspace presents the server error or cancelled verification.
      const feedback='document_notice' in result?result.document_notice:null;
      setNotice(feedback?{phase:feedback.ready?'ready':'error',message:feedback.message}:{phase:'error',message:unconfirmed});
    }catch{if(!signal.aborted)setNotice({phase:'error',message:failure});}
    finally{if(activeUpload.current===controller)activeUpload.current=null;}
  }
  function openDocument(origin:HTMLElement,id:string){
    opener.current=origin;setSelection({version_id:id});
  }
  const limit=atCapacity?'The document library is full.':attemptsUsed?'This demo has used its upload attempts.':null;
  return <LayoutGroup id={group}><section className="documents-area" data-tour="documents">
    <div className="section-heading"><div><span className="eyebrow blue-text">The knowledge behind the conversation</span><h2>Juniper’s documents.</h2><p>The front desk can answer from these guides and any documents you upload.</p></div>
      <div className="document-upload-controls"><Badge tone="blue">{state.documents.length} of 10 documents</Badge>
        <Button type="button" className="document-upload-button" busy={processing} disabled={uploadDisabled} aria-describedby={`${group}-upload-help`} onClick={event=>{
          uploadButton.current=event.currentTarget;
          if(!activeUpload.current)picker.current?.click();
        }}>Upload document</Button>
        <input ref={picker} type="file" hidden accept=".pdf,.txt,.md" disabled={uploadDisabled} onChange={event=>{
          const control=event.currentTarget;const file=control.files?.[0];
          control.value='';if(file)void uploadFile(file);
        }}/>
      </div>
    </div>
    <p className="document-upload-help" id={`${group}-upload-help`}><strong>{limit??`${state.uploads_left} ${state.uploads_left===1?'upload':'uploads'} left.`}</strong> PDF up to 5 MiB and 10 pages. TXT or Markdown up to 2 MiB.</p>
    <p ref={status} tabIndex={-1} role="status" className="document-notice" data-phase={notice?.phase}>{processing&&<Spinner/>}{notice?.message}</p>
    <DocumentGrid documents={originals} onOpen={openDocument}/>
    <section className="document-uploads" aria-labelledby={`${group}-uploads`}><h3 id={`${group}-uploads`}>Your uploads</h3>
      {uploads.length?<DocumentGrid documents={uploads} onOpen={openDocument}/>:<p>No documents uploaded yet.</p>}
    </section>
    <AnimatePresence>{selected&&<GuideReaderDialog key={selected.version_id} selection={selected} opener={opener.current} onClose={()=>setSelection(null)}/>}</AnimatePresence>
  </section></LayoutGroup>;
}

function DocumentGrid({documents,onOpen}:{documents:KnowledgeDocument[];onOpen:(origin:HTMLElement,id:string)=>void}){
  const reducedMotion=useReducedMotion();
  return <div className="document-grid paper-document-grid">{documents.map((doc,index)=><motion.article className="document-card paper-document-card" data-document-slot={doc.slot} key={doc.id} initial={reducedMotion?false:{opacity:0,y:26,rotate:-4}} whileInView={{opacity:1,y:0,rotate:0}} viewport={{once:true,amount:.1}} transition={reducedMotion?{duration:0}:{duration:.6,delay:index*.065,ease:[.2,.8,.2,1]}}>
      <motion.button layoutId={doc.id} style={{borderRadius:3}} transition={cardSpring} className="document-preview-button" type="button" onClick={event=>onOpen(event.currentTarget,doc.id)} aria-label={'Read '+doc.title}><SourceThumbnail version={doc.id} page={1} mediaType={doc.media_type} title={doc.title}/></motion.button>
      <div><h3>{doc.title}</h3><small>{doc.private?'':`Version ${doc.version} · `}{doc.media_type==='application/pdf'?`${doc.pages} ${doc.pages===1?'page':'pages'}`:'Text'}</small></div>
      <div className="document-actions"><Button kind="secondary" onClick={event=>onOpen(event.currentTarget,doc.id)} aria-label={'Open '+doc.title}>Read</Button></div>
    </motion.article>)}</div>;
}
