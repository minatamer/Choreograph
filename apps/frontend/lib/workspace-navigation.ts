export const businessPages=[
 {id:'overview',label:'Overview',description:'Your day, at a glance.'},
 {id:'requests',label:'Requests',description:'Review, assign and arrange.'},
 {id:'calendar',label:'Calendar',description:'A little room for the whole week.'},
 {id:'guides',label:'Documents',description:'The knowledge behind the conversation.'},
 {id:'connections',label:'Connections',description:'Your tools, working together.'},
] as const;
export type BusinessPage=typeof businessPages[number]['id'];
export function workspaceLocation(search:string){
 const params=new URLSearchParams(search),candidate=params.get('section');
 return {business:params.get('view')==='business',page:businessPages.some(item=>item.id===candidate)?candidate as BusinessPage:'overview' as BusinessPage};
}
export function workspaceSearch(search:string,business:boolean,page:BusinessPage){
 const params=new URLSearchParams(search);params.set('view',business?'business':'customer');
 if(page==='overview')params.delete('section');else params.set('section',page);
 return '?'+params.toString();
}

const opaqueReference=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
function referenceParam(params:URLSearchParams,name:string){
 const value=params.get(name);
 return params.getAll(name).length===1&&value&&opaqueReference.test(value)?value.toLowerCase():null;
}
export function workspaceCustomerBookingLink(search:string){
 const params=new URLSearchParams(search);
 return params.get('view')==='customer'?referenceParam(params,'booking'):null;
}
export function workspaceBusinessLink(search:string){
 const params=new URLSearchParams(search);
 const read=(name:string)=>params.getAll(name).length===1?params.get(name):null;
 const date=read('week'),monday=date&&/^\d{4}-\d{2}-\d{2}$/.test(date)?new Date(date+'T00:00:00Z'):null;
 return {
  week:monday?.getUTCDay()===1&&monday.toISOString().slice(0,10)===date?date:null,
  review:referenceParam(params,'mcp_business_review'),
  request:referenceParam(params,'request'),
  appointment:referenceParam(params,'appointment'),
 };
}
