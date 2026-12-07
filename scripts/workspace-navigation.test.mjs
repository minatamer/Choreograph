import {test} from 'node:test';
import assert from 'node:assert/strict';
import {workspaceBusinessLink,workspaceCustomerBookingLink,workspaceLocation,workspaceSearch} from '../apps/frontend/lib/workspace-navigation.ts';
test('untrusted or missing destinations fall back without inventing a dashboard page',()=>{
 for(const search of ['', '?view=admin&section=../../admin','?view=business&section=settings'])assert.deepEqual(workspaceLocation(search),{business:search.includes('view=business'),page:'overview'});
});
test('business links accept one canonical week and one value for each opaque reference',()=>{
 const id='550e8400-e29b-41d4-a716-446655440000';
 assert.deepEqual(workspaceBusinessLink(`?week=2026-12-07&request=${id}&appointment=${id}&mcp_business_review=${id}`),
  {week:'2026-12-07',request:id,appointment:id,review:id});
 assert.deepEqual(workspaceBusinessLink(`?week=2026-12-08&request=${id}&request=${id}&appointment=../other&mcp_business_review=`),
  {week:null,request:null,appointment:null,review:null});
 assert.equal(workspaceBusinessLink('?week=2026-02-30').week,null);
});
test('each real destination round trips across role changes and preserves unrelated state',()=>{
 for(const page of ['overview','requests','calendar','guides','connections'])for(const business of [true,false]){
  const search=workspaceSearch('?keep=value&section=unknown',business,page);
  assert.deepEqual(workspaceLocation(search),{business,page});assert.equal(new URLSearchParams(search).get('keep'),'value');
 }
});
test('customer booking links accept a single opaque request reference in Customer view',()=>{
 const id='550e8400-e29b-41d4-a716-446655440000';
 assert.equal(workspaceCustomerBookingLink(`?view=customer&booking=${id.toUpperCase()}`),id);
 for(const search of [`?view=business&booking=${id}`,`?view=customer&booking=${id}&booking=${id}`,'?view=customer&booking=../other']){
  assert.equal(workspaceCustomerBookingLink(search),null);
 }
});
