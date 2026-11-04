// Shipping-QA observer capture. Product responses/signals remain authoritative. Historical B helper stays immutable.
export const LIMITS=Object.freeze({viewCount:24,viewChargeBytes:512*1024*1024,viewPerChargeBytes:256*1024*1024,depth:64,nodes:2000000,trafficCount:4096,trafficBytes:256*1024*1024,responseBytes:1024*1024,previewChargeBytes:64*1024*1024,bodyChunks:4096,drainMs:10000,fileCount:256,fileChargeBytes:1024*1024*1024,fileOutputBytes:64*1024*1024,activePumps:16});
export class CaptureIncomplete extends Error {
  constructor(reason){super('B observer NONPASS: '+String(reason).slice(0,1024));this.name='CaptureIncomplete';this.code='B_OBSERVER_NONPASS';}
}
function charge(value,limit){
  let bytes=0,nodes=0;
  const visit=(item,depth)=>{
    if(++nodes>LIMITS.nodes||depth>LIMITS.depth)throw new CaptureIncomplete('JSON node/depth bound exceeded');
    bytes+=64+depth*4;
    if(item===null)bytes+=4;
    else if(typeof item==='string')bytes+=6*item.length+2;
    else if(typeof item==='number'){if(!Number.isFinite(item))throw new CaptureIncomplete('nonfinite observation');bytes+=32;}
    else if(typeof item==='boolean')bytes+=5;
    else if(Array.isArray(item)){for(const child of item)visit(child,depth+1);}
    else if(typeof item==='object'&&Object.getPrototypeOf(item)===Object.prototype){for(const [key,child]of Object.entries(item)){bytes+=6*key.length+3;visit(child,depth+1);}}
    else throw new CaptureIncomplete('observation is not plain finite JSON data');
    if(bytes>limit)throw new CaptureIncomplete('accounted JSON byte bound exceeded');
  };
  visit(value,0);return bytes;
}
export function freezeData(value){
  if(value!==null&&typeof value==='object'){for(const child of Object.values(value))freezeData(child);Object.freeze(value);}
  return value;
}
export function cloneAccounted(value,limit){
  const bytes=charge(value,limit);return {value:freezeData(structuredClone(value)),chargeBytes:bytes};
}
export function stringifyEvidence(value){
  // Ordinary JSON.stringify erases native signed zero before the exact-response check.
  return JSON.stringify(value,(_key,item)=>Object.is(item,-0)?JSON.rawJSON('-0'):item);
}
export function projectView(run){
  const references=items=>items.map(item=>({artifactId:item.artifactId,sha256:item.sha256,byteLength:item.bytes.length}));
  return {job:run.job,samples:run.samples,artifacts:references(run.artifacts),...(run.history===undefined?{}:{history:run.history.map(h=>({generation:h.generation,samples:h.samples,artifacts:references(h.artifacts)}))})};
}
export class ViewCapture {
  constructor({maxCount=LIMITS.viewCount,maxChargeBytes=LIMITS.viewChargeBytes,maxPerChargeBytes=LIMITS.viewPerChargeBytes,clock=()=>performance.now(),realmId=crypto.randomUUID()}={}){
    if(maxCount<1||maxCount>LIMITS.viewCount||maxChargeBytes<1||maxChargeBytes>LIMITS.viewChargeBytes||maxPerChargeBytes<1||maxPerChargeBytes>LIMITS.viewPerChargeBytes)throw new CaptureIncomplete('unregistered view limits');
    this.maxCount=maxCount;this.maxChargeBytes=maxChargeBytes;this.maxPerChargeBytes=maxPerChargeBytes;this.clock=clock;this.realmId=realmId;this.count=0;this.bytes=0;this.pending=[];this.failure=null;
  }
  capture(label,run,{remainingCount=LIMITS.viewCount,remainingBytes=LIMITS.viewChargeBytes}={}){
    if(this.failure)throw this.failure;
    try{
      if(this.count>=this.maxCount||remainingCount<1)throw new CaptureIncomplete('live view reference count exceeded');
      const capturedAtMs=this.clock();
      const snapshot=cloneAccounted({label,view:projectView(run)},Math.min(this.maxPerChargeBytes,this.maxChargeBytes-this.bytes,remainingBytes));
      const id=this.realmId+':v'+(this.count+1);
      const entry=freezeData({id,label,capturedAtMs,realmId:this.realmId,chargeBytes:snapshot.chargeBytes,view:snapshot.value.view});
      this.pending.push(entry);++this.count;this.bytes+=snapshot.chargeBytes;
      return {id,label,capturedAtMs,realmId:this.realmId,chargeBytes:snapshot.chargeBytes,job:entry.view.job,artifacts:entry.view.artifacts,history:entry.view.history?.map(h=>({generation:h.generation,sampleCount:h.samples.length,artifacts:h.artifacts}))};
    }catch(error){this.failure=error;throw error;}
  }
  entries(){return this.pending.slice();}
  acknowledge(ids){const accepted=new Set(ids);this.pending=this.pending.filter(entry=>!accepted.has(entry.id));}
  stats(){return {count:this.count,chargeBytes:this.bytes,pending:this.pending.length,maxCount:this.maxCount,maxChargeBytes:this.maxChargeBytes,maxPerChargeBytes:this.maxPerChargeBytes,incomplete:this.failure?.message??null};}
}
export class DeferredTraffic {
  constructor(records,{maxCount=LIMITS.trafficCount,maxBytes=LIMITS.trafficBytes,maxResponseBytes=LIMITS.responseBytes,maxPreviewBytes=LIMITS.previewChargeBytes,drainMs=LIMITS.drainMs,maxActivePumps=LIMITS.activePumps}={}){
    if(maxCount<1||maxCount>LIMITS.trafficCount||maxBytes<1||maxBytes>LIMITS.trafficBytes||maxResponseBytes<1||maxResponseBytes>LIMITS.responseBytes||maxPreviewBytes<1||maxPreviewBytes>LIMITS.previewChargeBytes||drainMs<1||drainMs>LIMITS.drainMs||maxActivePumps<1||maxActivePumps>LIMITS.activePumps)throw new CaptureIncomplete('unregistered traffic limits');
    this.records=records;this.maxCount=maxCount;this.maxBytes=maxBytes;this.maxResponseBytes=maxResponseBytes;this.maxPreviewBytes=maxPreviewBytes;this.drainMs=drainMs;this.entries=[];this.bytes=0;this.previewBytes=0;this.cursor=0;this.failure=null;this.refused=0;this.firstRefusal=null;this.draining=false;this.seedSnapshots=new Map();this.seedBytes=0;this.activePumps=0;this.pumped=0;this.maxActivePumps=maxActivePumps;this.captureSerial=crypto.randomUUID();
  }
  syncSeeds(){
    if(this.records.length>this.maxCount)throw new CaptureIncomplete('traffic count exceeded');
    const managed=new Set(this.entries.map(entry=>entry.record));
    for(const record of this.records)if(!managed.has(record)&&!this.seedSnapshots.has(record)){
      const fullCharge=charge(record,this.maxBytes-this.bytes-this.seedBytes);
      const compact=record.route?.includes('/artifacts/')&&record.response!==null&&typeof record.response==='object'?{...record,response:Object.fromEntries(Object.entries(record.response).filter(([key])=>key!=='data')),previewOnly:true}:record;
      const copy=cloneAccounted(compact,this.maxPreviewBytes-this.previewBytes);this.previewBytes+=copy.chargeBytes;this.seedBytes+=fullCharge;freezeData(record);this.seedSnapshots.set(record,copy.value);
    }
  }
  fail(error,metadata){if(!this.failure)this.failure=error instanceof CaptureIncomplete?error:new CaptureIncomplete(String(error));++this.refused;if(!this.firstRefusal)this.firstRefusal=Object.fromEntries(Object.entries(metadata).map(([key,value])=>[key,typeof value==='string'?value.slice(0,512):value]));}
  assertComplete(){if(this.failure)throw this.failure;}
  capture(route,init,response){
    try{
      this.assertComplete();
      this.syncSeeds();
      if(this.activePumps>=this.maxActivePumps)throw new CaptureIncomplete('active byte pump bound exceeded');
      if(this.records.length>=this.maxCount)throw new CaptureIncomplete('traffic count exceeded');
      const length=response.headers.get('X-Task15-Observer-Body-Bytes');
      if(length===null||!/^\d+$/.test(length))throw new CaptureIncomplete('missing exact observer response-byte reservation');
      const size=Number(length);
      if(!Number.isSafeInteger(size)||size>this.maxResponseBytes||this.bytes+this.seedBytes+size>this.maxBytes)throw new CaptureIncomplete('traffic response/total byte bound exceeded');
      const body=typeof init?.body==='string'?JSON.parse(init.body):null;
      const headers=new Headers(init?.headers);
      const base={route,method:init?.method??'GET',body,status:response.status};
      const metadata=cloneAccounted(base,this.maxPreviewBytes-this.previewBytes);
      const record={...metadata.value,bodyDeferred:true,observerRecordId:this.captureSerial+':r'+(this.entries.length+1)};
      const entry={record,copy:response.clone(),size,preview:undefined,recordIndex:this.records.length,recordId:record.observerRecordId,route,method:record.method,status:record.status,rawBytes:null,pumpError:null};
      this.entries.push(entry);this.records.push(record);this.bytes+=size;this.previewBytes+=metadata.chargeBytes;
      ++this.activePumps;
      entry.pumpPromise=this.readBody(entry,performance.now()+this.drainMs).then(bytes=>{entry.rawBytes=bytes;entry.copy=null;++this.pumped;},error=>{entry.pumpError=error;this.fail(error,{phase:'concurrent-byte-pump',route});}).finally(()=>{--this.activePumps;});
      const originalJson=response.json.bind(response);
      response.json=async()=>{
        const value=await originalJson();
        try{
          const preview=route.includes('/artifacts/')&&value!==null&&typeof value==='object'?Object.fromEntries(Object.entries(value).filter(([key])=>key!=='data')):value;
          const copy=cloneAccounted(preview,this.maxPreviewBytes-this.previewBytes);
          this.previewBytes+=copy.chargeBytes;entry.preview=copy.value;
        }catch(error){this.fail(error,{route,method:base.method,status:response.status,phase:'product-parsed-preview'});}
        return value;
      };
    }catch(error){this.fail(error,{route,method:init?.method??'GET',status:response.status,phase:'response-capture'});}
    return response;
  }
  preview(){
    this.assertComplete();
    try{this.syncSeeds();}catch(error){this.fail(error,{phase:'initial-record-accounting'});throw this.failure;}
    const managed=new Map(this.entries.map(entry=>[entry.record,entry]));
    return this.records.map(record=>{const entry=managed.get(record);return entry?{...record,response:entry.preview,bodyDeferred:true,previewOnly:true}:(this.seedSnapshots.get(record)??record);});
  }
  async readBody(entry,deadline){
    if(!entry.copy.body)throw new CaptureIncomplete('response body unavailable');
    const reader=entry.copy.body.getReader(),bytes=new Uint8Array(entry.size);let offset=0,done=false;
    try{
      for(let chunk=0;chunk<LIMITS.bodyChunks;++chunk){
        const remaining=deadline-performance.now();if(remaining<=0)throw new CaptureIncomplete('finite traffic drain deadline exceeded');
        let timer;let result;
        try{result=await Promise.race([reader.read(),new Promise((_,reject)=>{timer=setTimeout(()=>reject(new CaptureIncomplete('finite traffic drain deadline exceeded')),remaining);})]);}
        finally{clearTimeout(timer);}
        if(result.done){if(offset!==entry.size)throw new CaptureIncomplete('response length differs from captured header');done=true;return bytes;}
        if(offset+result.value.byteLength>entry.size)throw new CaptureIncomplete('response exceeded declared byte reservation');
        bytes.set(result.value,offset);offset+=result.value.byteLength;
      }
      throw new CaptureIncomplete('finite body chunk bound exceeded');
    }finally{
      if(!done)reader.cancel('B observer NONPASS').catch(error=>this.fail(error,{phase:'body-reader-cancel'}));
      reader.releaseLock();
    }
  }
  checkReference(entry){
    if(this.records[entry.recordIndex]!==entry.record||this.records.filter(record=>record===entry.record).length!==1||entry.record.observerRecordId!==entry.recordId||entry.record.route!==entry.route||entry.record.method!==entry.method||entry.record.status!==entry.status)throw new CaptureIncomplete('lost or drifted observer response reference');
  }
  async flush({terminalConfirmed=false}={}){
    if(!terminalConfirmed)throw new CaptureIncomplete('traffic drain before terminal confirmation');
    this.assertComplete();
    try{this.syncSeeds();}catch(error){this.fail(error,{phase:'initial-record-accounting'});throw this.failure;}
    if(this.draining)throw new CaptureIncomplete('concurrent traffic drain');this.draining=true;
    const deadline=performance.now()+this.drainMs;
    try{
      for(;this.cursor<this.entries.length;++this.cursor){
        const entry=this.entries[this.cursor];this.checkReference(entry);
        const remaining=deadline-performance.now();if(remaining<=0)throw new CaptureIncomplete('finite terminal pump wait exceeded');
        let timer;try{await Promise.race([entry.pumpPromise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new CaptureIncomplete('finite terminal pump wait exceeded')),remaining);})]);}finally{clearTimeout(timer);}
        this.assertComplete();this.checkReference(entry);
        const bytes=entry.rawBytes;if(!(bytes instanceof Uint8Array))throw new CaptureIncomplete('complete independently captured bytes missing');
        const value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
        entry.record.response=freezeData(value);entry.record.bodyDeferred=false;entry.record.responseBodyBytes=bytes.length;
        entry.record.responseBodySha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(n=>n.toString(16).padStart(2,'0')).join('');entry.rawBytes=null;
      }
      return this.records;
    }catch(error){this.fail(error,{phase:'post-terminal-drain',index:this.cursor});throw this.failure;}
    finally{this.draining=false;}
  }
  stats(){return {records:this.records.length,queuedResponses:this.entries.length,pumped:this.pumped,activePumps:this.activePumps,pendingPumps:this.entries.length-this.pumped,maxActivePumps:this.maxActivePumps,initialParsedRecords:this.seedSnapshots.size,declaredBytes:this.bytes,initialParsedChargeBytes:this.seedBytes,totalReservedBytes:this.bytes+this.seedBytes,previewChargeBytes:this.previewBytes,drained:this.cursor,maxCount:this.maxCount,maxBytes:this.maxBytes,maxResponseBytes:this.maxResponseBytes,maxPreviewBytes:this.maxPreviewBytes,drainMs:this.drainMs,refused:this.refused,firstRefusal:this.firstRefusal,incomplete:this.failure?.message??null};}
}
export class DeferredFiles {
  constructor({maxCount=LIMITS.fileCount,maxChargeBytes=LIMITS.fileChargeBytes}={}){
    if(maxCount<1||maxCount>LIMITS.fileCount||maxChargeBytes<1||maxChargeBytes>LIMITS.fileChargeBytes)throw new CaptureIncomplete('unregistered file limits');
    this.maxCount=maxCount;this.maxChargeBytes=maxChargeBytes;this.count=0;this.bytes=0;this.files=[];this.failure=null;
  }
  enqueue(file,value){
    if(this.failure)throw this.failure;
    try{
      if(this.count>=this.maxCount)throw new CaptureIncomplete('deferred file count exceeded');
      const copy=cloneAccounted(value,this.maxChargeBytes-this.bytes);
      this.files.push({file,value:copy.value});++this.count;this.bytes+=copy.chargeBytes;
    }catch(error){this.failure=error;throw error;}
  }
  async flush(write,{terminalConfirmed=false}={}){
    if(!terminalConfirmed)throw new CaptureIncomplete('file writes before terminal confirmation');
    if(this.failure)throw this.failure;
    const end=this.files.length;
    try{for(let i=0;i<end;++i){const entry=this.files[i],text=JSON.stringify(entry.value,null,2)+'\n';if(new TextEncoder().encode(text).length>LIMITS.fileOutputBytes)throw new CaptureIncomplete('serialized file byte bound exceeded');await write(entry.file,text);}this.files=[];}
    catch(error){this.failure=error;throw error;}
  }
  stats(){return {count:this.count,chargeBytes:this.bytes,pending:this.files.length,maxCount:this.maxCount,maxChargeBytes:this.maxChargeBytes,incomplete:this.failure?.message??null};}
}

export function installDeferred(target,{rawFetch,records,assets,recordTiming}){
  const realmId=target.nativeQaTiming?.snapshot().clockId??crypto.randomUUID();
  const traffic=new DeferredTraffic(records),views=new ViewCapture({realmId});
  traffic.preview();traffic.assertComplete();
  const fetch=async function(input,init){
    const route=String(input),start=performance.now(),headers=new Headers(init?.headers);
    const metadata={route,requestId:headers.get('X-Task15-Request-Id'),owner:headers.get('X-Task15-Owner'),correlationId:headers.get('X-Task15-Correlation-Id')};
    const response=await rawFetch.apply(this,arguments);recordTiming('fetch.response',start,metadata);
    if(route.startsWith('/api/v1/')&&!route.endsWith('/session'))traffic.capture(route,init,response);
    const pathname=new URL(route,target.location.origin).pathname;
    if(pathname.startsWith('/assets/native-geometry/')||pathname==='/contracts/physics-catalog-v1.json'){
      const bytes=await response.clone().arrayBuffer();assets.push({...metadata,method:init?.method??'GET',body:typeof init?.body==='string'?JSON.parse(init.body):null,pathname,status:response.status,bytes:bytes.byteLength,sha256:Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(n=>n.toString(16).padStart(2,'0')).join('')});
    }
    return response;
  };
  target.nativeQaDeferredFetch=fetch;target.fetch=fetch;return {traffic,views,realmId,limits:LIMITS};
}

export class DeferredSampleChecks {
  constructor(){this.count=0;this.pending=[];this.failure=null;}
  enqueue(after,before,name){if(this.failure)throw this.failure;if(this.count>=16){this.failure=new CaptureIncomplete('deferred sample assertion count exceeded');throw this.failure;}this.pending.push({after,before,name});++this.count;}
  flush(check,{terminalConfirmed=false}={}){
    if(!terminalConfirmed)throw new CaptureIncomplete('sample assertion transport before terminal confirmation');
    if(this.failure)throw this.failure;
    try{for(const entry of this.pending){if(!Array.isArray(entry.after.samples)||!Array.isArray(entry.before.samples))throw new CaptureIncomplete('required observed sample payload missing');check(entry.after.samples,entry.before.samples,entry.name);}this.pending=[];}
    catch(error){this.failure=error;throw error;}
  }
  stats(){return {count:this.count,pending:this.pending.length,maxCount:16,incomplete:this.failure?.message??null};}
}
