import {boundedBody} from './bridge.ts';

export const MAX_PDF_BYTES=5*1024*1024;
export const MAX_TEXT_FILE_BYTES=2*1024*1024;

export function readPdfSource(response:Response){
  return boundedBody(response.body,MAX_PDF_BYTES,25_000);
}

export function encodeDocumentFile(file:File,signal:AbortSignal){
  return new Promise<string>((resolve,reject)=>{
    signal.throwIfAborted();
    const reader=new FileReader();
    const stop=()=>reader.abort();
    signal.addEventListener('abort',stop,{once:true});
    reader.onloadend=()=>{
      signal.removeEventListener('abort',stop);
      if(signal.aborted){reject(signal.reason);return;}
      const result=reader.result;
      const separator=typeof result==='string'?result.indexOf(','):-1;
      if(typeof result!=='string'||separator<0){reject(reader.error??new Error('DOCUMENT_FILE_READ'));return;}
      resolve(result.slice(separator+1));
    };
    reader.readAsDataURL(file);
  });
}
