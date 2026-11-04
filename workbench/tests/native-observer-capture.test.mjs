import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const implementation=process.env.H15_IMPL??new URL('./native-observer-capture.mjs',import.meta.url).href;
const {DeferredTraffic,DeferredFiles,LIMITS,CaptureIncomplete,installDeferred}=await import(implementation.startsWith('file:')?implementation:pathToFileURL(implementation));
const value={nonce:randomUUID(),payload:'independent UTF-8 汉字 bytes'};
const body=Buffer.from(JSON.stringify(value));
const header={'X-Task15-Observer-Body-Bytes':String(body.length)};
function response(){return new Response(body,{headers:header});}
function lifetimeResponse(signal){
  const original=response();let source;let cloneReads=0;
  original.clone=()=>{const stream=new ReadableStream({start(controller){source=controller;controller.enqueue(new Uint8Array(body));signal.addEventListener('abort',()=>controller.error(signal.reason),{once:true});},pull(controller){controller.close();}},{highWaterMark:0});
    const copy=new Response(stream,{headers:header}),get=copy.body.getReader.bind(copy.body);copy.body.getReader=(...args)=>{++cloneReads;return get(...args);};return copy;};
  return {original,reads:()=>cloneReads};
}
const settle=async collector=>{await Promise.all(collector.entries.map(entry=>entry.pumpPromise).filter(Boolean));};
test('delayed independent decode retains exact bytes after clone transport lifetime ends',async()=>{
  const controller=new AbortController(),reason=new DOMException('controlled clone transport ended','TimeoutError'),transport=lifetimeResponse(controller.signal),records=[],collector=new DeferredTraffic(records);
  const returned=collector.capture('/api/v1/runs/lifetime',{method:'GET'},transport.original);assert.equal(returned,transport.original);const product=await returned.json();assert.deepEqual(product,value);await settle(collector);controller.abort(reason);assert.equal(controller.signal.reason,reason);
  await collector.flush({terminalConfirmed:true});assert.deepEqual(records[0].response,value);assert.equal(records[0].responseBodySha256,createHash('sha256').update(body).digest('hex'));assert.equal(records[0].responseBodyBytes,body.length);assert.equal(collector.stats().drained,collector.stats().queuedResponses);
});
test('pump is concurrent and never added to the product Response/json await chain',async()=>{
  let reader;const held=new ReadableStream({start(controller){reader=controller;}}),original=response();original.clone=()=>new Response(held,{headers:header});const collector=new DeferredTraffic([]);
  const returned=collector.capture('/api/v1/runs/pending',{},original);assert.equal(returned,original);assert.deepEqual(await Promise.race([returned.json(),new Promise((_,reject)=>setTimeout(()=>reject(Error('product was blocked by observer')),50))]),value);assert.equal(collector.stats().activePumps,1);reader.enqueue(new Uint8Array(body));reader.close();await settle(collector);await collector.flush({terminalConfirmed:true});assert.equal(collector.stats().activePumps,0);
});
test('original fetch rejection and original Response parse/abort error objects are preserved',async()=>{
  const originalError=new TypeError('exact original fetch'),signal=new AbortController().signal,target={location:{origin:'http://fixture.invalid'}};let seen;installDeferred(target,{rawFetch:async(_input,init)=>{seen=init.signal;throw originalError;},records:[],assets:[],recordTiming:()=>{}});await assert.rejects(()=>target.fetch('/api/v1/runs/error',{signal}),error=>error===originalError);assert.equal(seen,signal);
  const parseError=new DOMException('original body aborted','AbortError'),r=response();r.json=()=>Promise.reject(parseError);const collector=new DeferredTraffic([]);assert.equal(collector.capture('/api/v1/runs/body',{},r),r);await assert.rejects(()=>r.json(),error=>error===parseError);await settle(collector);
});
test('abort before completion remains a product failure and capture is visibly incomplete',async()=>{
  const controller=new AbortController(),reason=new DOMException('early abort','AbortError');let raw;const original=response();original.json=()=>Promise.reject(reason);original.clone=()=>new Response(new ReadableStream({start(c){raw=c;}},{highWaterMark:0}),{headers:header});const collector=new DeferredTraffic([]);collector.capture('/api/v1/runs/early',{},original);controller.abort(reason);raw.error(controller.signal.reason);await assert.rejects(()=>original.json(),error=>error===reason);await settle(collector);assert.equal(collector.entries[0].pumpError,reason);assert.throws(()=>collector.assertComplete(),CaptureIncomplete);assert.ok(collector.stats().incomplete);
});
test('truncation and overrun fail without changing the independently consumed product body',async()=>{
  for(const delta of [-1,1]){const original=new Response(body,{headers:{'X-Task15-Observer-Body-Bytes':String(body.length+delta)}}),collector=new DeferredTraffic([]);collector.capture('/api/v1/runs/bound',{},original);assert.deepEqual(await original.json(),value);await settle(collector);await assert.rejects(()=>collector.flush({terminalConfirmed:true}),CaptureIncomplete);assert.ok(collector.stats().incomplete);}
});
test('lost, duplicated and mismatched capture references cannot become a clean pass',async()=>{
  for(const fault of ['lost','duplicate','id','route']){const records=[],collector=new DeferredTraffic(records),original=response();collector.capture('/api/v1/runs/reference',{},original);await original.json();await settle(collector);if(fault==='lost')records.pop();else if(fault==='duplicate')records.push(records[0]);else if(fault==='id')records[0].observerRecordId='wrong';else records[0].route='/wrong';await assert.rejects(()=>collector.flush({terminalConfirmed:true}),CaptureIncomplete);assert.ok(collector.stats().incomplete);}
});
test('empty capture and all pending raw bodies finish explicitly with zero pending work',async()=>{
  const empty=new DeferredTraffic([]);await empty.flush({terminalConfirmed:true});assert.equal(empty.stats().queuedResponses,0);assert.equal(empty.stats().drained,0);
  const records=[],collector=new DeferredTraffic(records);const payloads=Array.from({length:3},(_,i)=>Buffer.from(JSON.stringify({nonce:value.nonce,entry:i})));
  for(const bytes of payloads){const r=new Response(bytes,{headers:{'X-Task15-Observer-Body-Bytes':String(bytes.length)}});collector.capture('/api/v1/runs/'+records.length,{},r);await r.json();}
  await collector.flush({terminalConfirmed:true});assert.equal(collector.stats().queuedResponses,3);assert.equal(collector.stats().drained,3);assert.equal(collector.stats().activePumps,0);assert.equal(collector.stats().pendingPumps,0);for(let i=0;i<3;++i)assert.equal(records[i].responseBodySha256,createHash('sha256').update(payloads[i]).digest('hex'));
});
test('active pump, byte and record caps latch NONPASS while product remains authoritative',async()=>{
  let held;const first=response();first.clone=()=>new Response(new ReadableStream({start(c){held=c;}},{highWaterMark:0}),{headers:header});const collector=new DeferredTraffic([],{maxActivePumps:1});collector.capture('/api/v1/runs/one',{},first);const second=response();assert.equal(collector.capture('/api/v1/runs/two',{},second),second);assert.deepEqual(await second.json(),value);assert.throws(()=>collector.assertComplete(),CaptureIncomplete);held.enqueue(new Uint8Array(body));held.close();await settle(collector);
  for(const options of [{maxResponseBytes:1},{maxBytes:1},{maxCount:1}]){const c=new DeferredTraffic([],options),a=response();c.capture('/api/v1/runs/a',{},a);await a.json();if(options.maxCount){const b=response();c.capture('/api/v1/runs/b',{},b);await b.json();}await settle(c);assert.throws(()=>c.assertComplete(),CaptureIncomplete);}
});
test('deferred files hold accounted charge above 16 MiB, refuse past their bound and stay failed',{skip:!DeferredFiles},async()=>{
  const files=new DeferredFiles();
  files.enqueue('a.json',{big:'x'.repeat(4*1024*1024)});
  assert.ok(files.stats().chargeBytes>16*1024*1024);
  const written=[];await files.flush(async(file,text)=>written.push([file,text.length]),{terminalConfirmed:true});
  assert.deepEqual(written.map(([file])=>file),['a.json']);
  const small=new DeferredFiles({maxChargeBytes:1024});
  assert.throws(()=>small.enqueue('b.json',{big:'y'.repeat(200)}),CaptureIncomplete);
  assert.throws(()=>small.enqueue('c.json',{}),CaptureIncomplete);
  assert.throws(()=>new DeferredFiles({maxChargeBytes:LIMITS.fileChargeBytes+1}),CaptureIncomplete);
});
