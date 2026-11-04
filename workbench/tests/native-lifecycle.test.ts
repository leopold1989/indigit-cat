import test from 'node:test';
import assert from 'node:assert/strict';
import {API, NativeClient, NativeError, NativeTiming, digest, isTransportFailure, parseJob} from '../src/native-client.ts';
import type {Identity, NativeJob, NativeSample, NativeRun, ResetAck, CommandReceipt, NativeCommand} from '../src/native-client.ts';
import {SessionStore} from '../src/session-store.ts';

const identity: Identity = {model:'legacy',modelVersion:'test',integrator:'test',configId:'config',
  configSha256:'a'.repeat(64),geometrySha256:'b'.repeat(64),backendVersion:'test',binarySha256:'c'.repeat(64)};
const sample = (generation: number, acceptedStep: number): NativeSample => ({generation,acceptedStep,status:'paused',
  model:'legacy',modelVersion:'test',integrator:'test',units:'SI',coordinates:'RH_X_FORWARD_Y_LEFT_Z_UP',
  scientificStatus:'unvalidated',durable:false,sides:[{id:'A',powertrain:'electric',extended:null,quantities:[],
    motion:{timeS:acceptedStep,positionM:0,speedMps:0,accelerationMps2:0,aeroForceN:0,roadGrade:0}}]});
const job = (generation: number, step: number, sequence: number): NativeJob => ({runId:'run_test',state:'ready',
  status:{generation,acceptedStep:step,committedStep:step,lastCommandSequence:sequence,identity,durable:true,
    recordingStatus:'recording',engineeringValidation:'pending',scientificStatus:'unvalidated'},artifacts:[],error:null,process:null});
const wireJob = (value: NativeJob) => ({...value,status:{...value.status,apiVersion:API,kind:'status',units:'SI',coordinates:'RH_X_FORWARD_Y_LEFT_Z_UP'},
  ...(value.reset?{reset:{...value.reset,apiVersion:API,kind:'resetAck'}}:{})});
class MemoryStorage {
  private value: string | null = null;
  getItem(): string | null { return this.value; }
  setItem(_key: string, value: string): void { this.value = value; }
}
async function fixture(fault='', timing?:NativeTiming) {
  const bytes = [new TextEncoder().encode(JSON.stringify([sample(1,0),sample(1,1)])),new TextEncoder().encode(JSON.stringify([sample(2,0)]))];
  const artifacts = await Promise.all(bytes.map(async (raw,index) => ({artifactId:'batch_'+index,sha256:await digest(raw),bytes:raw,
    samples:index===0?[sample(1,0),sample(1,1)]:[sample(2,0)]})));
  const previous: NativeRun = {job:{...job(1,1,3),artifacts:artifacts.slice(0,1)},samples:[sample(1,0),sample(1,1)],artifacts:artifacts.slice(0,1)};
  const posts: unknown[] = [];
  let current: NativeJob = previous.job;
  const transport: typeof fetch = async (input, init) => {
    const route = String(input);
    if (init?.method === 'POST') {
      const request: unknown = JSON.parse(String(init.body)); posts.push(request);
      assert.ok(typeof request==='object' && request!==null && 'idempotencyKey' in request && 'commandSequence' in request);
      const ack: ResetAck = {runId:'run_test',idempotencyKey:String(request.idempotencyKey),commandSequence:Number(request.commandSequence),
        parentGeneration:1,parentAcceptedStep:1,parentJournalSha256:'d'.repeat(64),generation:2,acceptedStep:0,committedStep:0,
        journalSha256:'e'.repeat(64),durable:true,nativeAcknowledged:true};
      current = {...job(2,0,4),artifacts,reset:ack};
      const wire=wireJob(current);
      const altered = fault==='missing'?{...wire,reset:undefined}:fault==='pending'?{...wire,reset:{...wire.reset,durable:false}}:
        fault==='old-key'?{...wire,reset:{...wire.reset,idempotencyKey:'cached_old'}}:
        fault==='old-sequence'?{...wire,status:{...wire.status,lastCommandSequence:3}}:
        fault==='wrong-parent'?{...wire,reset:{...wire.reset,parentAcceptedStep:0}}:wire;
      return Response.json(altered);
    }
    const artifact = artifacts.find(a => route.includes('/artifacts/'+a.artifactId+'?'));
    if (artifact) return Response.json({...artifact,totalBytes:artifact.bytes.length,offset:0,nextOffset:null,data:btoa(String.fromCharCode(...artifact.bytes))});
    return Response.json(wireJob(current));
  };
  return {client:new NativeClient('',transport,timing),previous,posts};
}

test('timing keeps reset validation, original bytes and command correlation intact',async()=>{
  const timing=new NativeTiming(),{client,previous,posts}=await fixture('',timing);
  const receipt=await client.command(previous.job,'reset');
  const next=await client.read(previous.job.runId,previous,receipt);
  assert.equal(posts.length,1);assert.deepEqual(next.samples,[sample(2,0)]);
  assert.deepEqual(next.artifacts[0]?.bytes,previous.artifacts[0]?.bytes);
  const records=timing.snapshot().records;
  assert.ok(records.some(r=>r.owner==='product-command'&&r.correlationId===receipt.intent.idempotencyKey));
  assert.ok(records.some(r=>r.owner==='command-readback'&&r.stage==='artifact.hash'&&r.bytes>0));
  assert.ok(records.filter(r=>r.stage==='artifact.hash').every(r=>r.generation===2));
  assert.ok(records.some(r=>r.stage==='artifact.parse'&&r.outcome==='ok'));
  assert.ok(records.every(r=>r.durationMs>=0&&Number.isFinite(r.durationMs)));
  assert.equal(new Set(records.filter(r=>r.stage==='request.fetch').map(r=>r.requestId)).size,3);
});
test('timing records errors without changing rejection identity or retrying',async()=>{
  const timing=new NativeTiming(),failure=new TypeError('controlled transport failure');let calls=0;
  const client=new NativeClient('',async()=>{++calls;throw failure;},timing);
  await assert.rejects(()=>client.read('run_test'),e=>e===failure);
  assert.equal(calls,1);assert.equal(isTransportFailure(failure),true);assert.equal(isTransportFailure(new TypeError('not from transport')),false);
  assert.ok(timing.snapshot().records.some(r=>r.stage==='request.fetch'&&r.outcome==='error'));
  for(const fault of ['old-key','pending']){
    const f=await fixture(fault,timing);await assert.rejects(()=>f.client.command(f.previous.job,'reset'),NativeError);
    assert.equal(f.posts.length,1);assert.equal(f.previous.job.status?.generation,1);
  }
});
test('timing buffer has a fixed bound and reports loss using only its local clock',()=>{
  let clock=10;const timing=new NativeTiming(()=>clock),scope=timing.scope('test-observer','bounded','run_test',2,4);
  const started=timing.now();clock=14;
  for(let i=0;i<8195;++i)timing.record('artifact.hash',started,scope,12);
  const snapshot=timing.snapshot();assert.equal(snapshot.records.length,8192);assert.equal(snapshot.dropped,3);
  assert.equal(snapshot.records[0]?.durationMs,4);assert.equal(snapshot.records[0]?.startedMs,10);
  snapshot.records.pop();assert.equal(timing.snapshot().records.length,8192);
  assert.notEqual(timing.scope('test-observer','after-reload').requestId,new NativeTiming().scope('test-observer','after-reload').requestId);
});
test('timing distinguishes independent observer reads without adding headers when disabled',async()=>{
  for(const enabled of [false,true]){
    const timing=enabled?new NativeTiming():undefined,headers:Headers[]=[];
    const client=new NativeClient('',async(_input,init)=>{headers.push(new Headers(init?.headers));return Response.json(queued);},timing,'test-observer');
    const read=await client.read(queued.runId);assert.deepEqual(read.samples,[]);
    assert.equal(headers[0]?.has('X-Task15-Request-Id'),enabled);
    if(timing)assert.ok(timing.snapshot().records.every(r=>r.owner==='test-observer'));
  }
});
test('timing counts paged bytes while preserving hash and strict numeric rejection',async()=>{
  for(const fault of ['none','hash','numeric-type'])for(const enabled of [false,true]){
    const original=sample(1,0),side=original.sides[0];assert.ok(side);
    const payload=[fault==='numeric-type'?{...original,sides:[{...side,motion:{...side.motion,speedMps:true}}]}:original];
    const bytes=new TextEncoder().encode(JSON.stringify(payload)),ref={artifactId:'paged_0',sha256:await digest(bytes)};
    const current={...job(1,0,0),artifacts:[ref]},timing=enabled?new NativeTiming():undefined;
    let requests=0;
    const client=new NativeClient('',async input=>{
      ++requests;const route=String(input);
      if(!route.includes('/artifacts/'))return Response.json(wireJob(current));
      const offset=Number(new URL(route,'http://fixture.invalid').searchParams.get('offset'));
      const end=offset===0?Math.floor(bytes.length/2):bytes.length,chunk=bytes.slice(offset,end);
      if(fault==='hash'&&offset===0)chunk[0]=0;
      return Response.json({...ref,offset,totalBytes:bytes.length,nextOffset:end===bytes.length?null:end,
        data:btoa(String.fromCharCode(...chunk))});
    },timing,'test-observer');
    if(fault==='none')assert.deepEqual((await client.read(current.runId)).artifacts[0]?.bytes,bytes);
    else await assert.rejects(()=>client.read(current.runId),{code:fault==='hash'?'HashMismatch':'NonFinite'});
    assert.equal(requests,3,'one status GET and exactly two pages, with no retries');
    if(timing){const pages=timing.snapshot().records.filter(r=>r.stage==='artifact.decode');
      assert.equal(pages.reduce((sum,r)=>sum+r.bytes,0),bytes.length);assert.equal(pages.reduce((sum,r)=>sum+r.pages,0),2);
      if(fault!=='none')assert.ok(timing.snapshot().records.some(r=>r.stage==='read.total'&&r.outcome==='error'));
    }
  }
});

test('an explicit confirmed reset retains old artifacts and persists both generation boundaries', async () => {
  // Given a committed generation and a real HTTP-boundary projection fixture.
  const {client,previous,posts}=await fixture(), memory=new MemoryStorage(), store=new SessionStore(memory);
  store.accept(previous);
  // When the reset response is matched to its intent and its new committed payload is read.
  const receipt=await client.command(previous.job,'reset'), next=await client.read(previous.job.runId,previous,receipt);
  store.accept(next);
  // Then samples partition by generation and reload keeps both confirmed boundaries.
  assert.equal(posts.length,1); assert.deepEqual(next.samples,[sample(2,0)]);
  assert.deepEqual(next.history?.map(h=>[h.generation,h.samples.length]),[[1,2],[2,1]]);
  assert.deepEqual(next.artifacts[0]?.bytes,previous.artifacts[0]?.bytes);
  assert.deepEqual(new SessionStore(memory).records.map(r=>[r.generation,r.committedStep,r.lastCommandSequence]),[[1,1,3],[2,0,4]]);
});

for (const fault of ['missing','pending','old-key','old-sequence','wrong-parent']) test('reset '+fault+' response retains the saved boundary',async()=>{
  // Given a saved committed parent and a faulty wire response.
  const {client,previous,posts}=await fixture(fault), memory=new MemoryStorage(), store=new SessionStore(memory);
  store.accept(previous);const saved=memory.getItem();
  // When the explicit reset is sent once.
  await assert.rejects(()=>client.command(previous.job,'reset'),NativeError);
  // Then there is no retry, no accepted generation switch and no deletion.
  assert.equal(posts.length,1);assert.equal(memory.getItem(),saved);assert.equal(store.records[0]?.generation,1);
});

test('refresh cannot authorize a reset using a historical GET acknowledgement',async()=>{
  // Given a successfully published reset whose explicit receipt was not accepted by the view.
  const {client,previous}=await fixture();await client.command(previous.job,'reset');
  // When a read sees the next generation without the pending intent receipt.
  await assert.rejects(()=>client.read(previous.job.runId,previous),error=>error instanceof NativeError&&error.code==='StaleGeneration');
  // Then the caller still owns the original immutable sample prefix.
  assert.equal(previous.samples.length,2);assert.equal(previous.job.status?.generation,1);
});

test('the store refuses an unconfirmed transition and a delayed old generation after reset',async()=>{
  // Given an old persisted generation and a matched new generation.
  const {client,previous}=await fixture(), memory=new MemoryStorage(), store=new SessionStore(memory);store.accept(previous);
  const receipt: CommandReceipt=await client.command(previous.job,'reset');const next=await client.read(previous.job.runId,previous,receipt);
  // When an unconfirmed transition or old cached observation is offered.
  assert.throws(()=>store.accept({...next,resetConfirmation:undefined}),NativeError);store.accept(next);
  const saved=memory.getItem();assert.throws(()=>store.accept(previous),NativeError);
  // Then neither can replace the saved confirmed generations.
  assert.equal(memory.getItem(),saved);assert.equal(store.records.length,2);
});

test('a pending or nondurable parent cannot dispatch an exact reset',async()=>{
  // Given an accepted boundary whose recording confirmation is incomplete.
  const {client,previous,posts}=await fixture();assert.ok(previous.job.status);
  const pending={...previous.job,status:{...previous.job.status,durable:false}};
  // When the user requests an exact reset.
  await assert.rejects(()=>client.command(pending,'reset'),error=>error instanceof NativeError&&error.code==='UnknownOutcome');
  // Then no POST is sent and the original committed history stays available.
  assert.equal(posts.length,0);assert.equal(previous.samples.length,2);
});

const queued:NativeJob={runId:'run_queue',state:'queued',status:null,artifacts:[],error:null,process:null};
test('queued cancellation sends the existing public command envelope without inventing a native boundary',async()=>{
  // Given a queued service job with no native samples or identity.
  const posts:unknown[]=[];
  const client=new NativeClient('',async(_input,init)=>{posts.push(JSON.parse(String(init?.body)));return Response.json({...queued,state:'cancelled'});});
  // When cancellation succeeds at the service boundary.
  const receipt=await client.command(queued,'cancel');
  // Then the receipt explicitly distinguishes queue authority from native ACK authority.
  assert.equal(receipt.kind,'queuedCancel');assert.equal(receipt.job.status,null);assert.equal(posts.length,1);
  assert.deepEqual(posts[0],{apiVersion:API,kind:'command',...receipt.intent});
  assert.equal(receipt.intent.expectedGeneration,0);assert.equal(receipt.intent.expectedAcceptedStep,0);
});
for(const fault of ['unchanged','native-status','wrong-run'])test('queued cancel rejects '+fault+' response without retry',async()=>{
  // Given a queued job and a contradictory wire response.
  let posts=0;const client=new NativeClient('',async()=>{++posts;return Response.json(fault==='native-status'?{...wireJob(job(1,0,1)),runId:queued.runId,state:'cancelled'}:
    {...queued,state:fault==='unchanged'?'queued':'cancelled',runId:fault==='wrong-run'?'other':queued.runId});});
  // When the service reply does not establish this queued cancellation.
  await assert.rejects(()=>client.command(queued,'cancel'),NativeError);
  // Then no blind retry is made.
  assert.equal(posts,1);
});

for(const phase of ['POST','GET'])test('queued cancel rejects valid resetAck on '+phase+' without replacing saved history',async()=>{
  // Given saved native history, a queued job and a syntactically valid reset acknowledgement.
  const {previous}=await fixture(),memory=new MemoryStorage(),store=new SessionStore(memory);
  const pending:NativeRun={job:queued,samples:[],artifacts:[]};store.accept(previous);store.accept(pending);
  const saved=memory.getItem(),retained=JSON.stringify(previous);
  const ack:ResetAck={runId:queued.runId,idempotencyKey:'queued_reset_authority',commandSequence:1,
    parentGeneration:0,parentAcceptedStep:0,parentJournalSha256:'d'.repeat(64),generation:1,
    acceptedStep:0,committedStep:0,journalSha256:'e'.repeat(64),durable:true,nativeAcknowledged:true};
  const cancelled={...queued,state:'cancelled'},injected={...cancelled,reset:{apiVersion:API,kind:'resetAck',...ack}};
  assert.deepEqual(parseJob(injected).reset,ack,'the injected resetAck passes wire parsing');
  let posts=0,gets=0;const client=new NativeClient('',async(_input,init)=>{
    if(init?.method==='POST'){++posts;return Response.json(phase==='POST'?injected:cancelled);}
    ++gets;return Response.json(injected);
  });
  // When either the POST response or matching GET claims native reset authority for the queue.
  try {
    if(phase==='POST')await assert.rejects(()=>client.command(queued,'cancel'),{code:'UnknownOutcome'});
    else {const receipt=await client.command(queued,'cancel');await assert.rejects(()=>client.read(queued.runId,pending,receipt),{code:'UnknownOutcome'});}
  } finally {
    // Then exactly one POST leaves every saved boundary and the retained native parent intact.
    assert.equal(posts,1);assert.equal(gets,phase==='GET'?1:0);
    assert.equal(memory.getItem(),saved);assert.equal(JSON.stringify(previous),retained);
    assert.deepEqual(new SessionStore(memory).records,store.records);
  }
});

const commandCases:readonly {readonly command:Exclude<NativeCommand,'reset'>;readonly before:NativeJob['state'];readonly after:NativeJob['state'];readonly delta:number}[]=[
  {command:'start',before:'ready',after:'running',delta:1},{command:'start',before:'ready',after:'completed',delta:1},
  {command:'resume',before:'paused',after:'running',delta:1},{command:'resume',before:'paused',after:'completed',delta:1},
  {command:'pause',before:'running',after:'paused',delta:2},{command:'singleStep',before:'ready',after:'paused',delta:1},
  {command:'singleStep',before:'paused',after:'completed',delta:1},{command:'cancel',before:'running',after:'cancelled',delta:2},
];
for(const scenario of commandCases)test(scenario.command+' accepts service '+scenario.after+' outcome from '+scenario.before,async()=>{
  // Given a confirmed boundary and a service-supported outcome, including immediate completion.
  const previous={...job(1,2,3),state:scenario.before};const next={...job(1,2+scenario.delta,4),state:scenario.after};
  const client=new NativeClient('',async()=>Response.json(wireJob(next)));
  // When the command response crosses the typed boundary.
  const receipt=await client.command(previous,scenario.command);
  // Then its exact lifecycle and accepted step are retained.
  assert.equal(receipt.job.state,scenario.after);assert.equal(receipt.job.status?.acceptedStep,2+scenario.delta);
});
for(const scenario of commandCases.filter(c=>c.after!=='completed'))for(const fault of ['noop','bad-state','generation','sequence','ack',...(['start','resume','singleStep'].includes(scenario.command)?['step']:[])])
  test(scenario.command+' rejects '+fault+' and retains saved ACK history',async()=>{
    // Given a saved confirmed prefix and a wire-level contradiction.
    const previous={...job(1,2,3),state:scenario.before};assert.ok(previous.status);
    const memory=new MemoryStorage(),store=new SessionStore(memory);store.accept({job:previous,samples:[],artifacts:[]});const saved=memory.getItem();
    const target=job(fault==='generation'?2:1,fault==='step'?2:2+scenario.delta,fault==='sequence'?3:4);assert.ok(target.status);
    const next:NativeJob={...target,state:fault==='noop'?scenario.before:fault==='bad-state'?'failed':scenario.after,
      status:{...target.status,durable:fault!=='ack'}};
    let posts=0;const client=new NativeClient('',async()=>{++posts;return Response.json(wireJob(next));});
    // When this response claims success without the command's required effect or ACK.
    await assert.rejects(()=>client.command(previous,scenario.command),NativeError);
    // Then a single POST cannot overwrite browser history or authorize retry.
    assert.equal(posts,1);assert.equal(memory.getItem(),saved);
  });

for(const scenario of commandCases.filter(c=>c.after!=='completed'))test(scenario.command+' rejects a contradictory GET after a valid POST receipt',async()=>{
  // Given a valid command receipt followed by an unchanged lifecycle on readback.
  const prefix=[sample(1,0),sample(1,1),sample(1,2)],tail=Array.from({length:scenario.delta},(_,i)=>sample(1,3+i));
  const artifacts=await Promise.all([prefix,tail].map(async(samples,i)=>{const bytes=new TextEncoder().encode(JSON.stringify(samples));return {artifactId:'readback_'+i,sha256:await digest(bytes),samples,bytes};}));
  const previous={...job(1,2,3),state:scenario.before,artifacts:artifacts.slice(0,1)};
  const next={...job(1,2+scenario.delta,4),state:scenario.after,artifacts};let posts=0;
  const client=new NativeClient('',async(input,init)=>{
    if(init?.method==='POST'){++posts;return Response.json(wireJob(next));}
    const artifact=artifacts.find(a=>String(input).includes('/artifacts/'+a.artifactId+'?'));
    if(artifact)return Response.json({artifactId:artifact.artifactId,sha256:artifact.sha256,totalBytes:artifact.bytes.length,offset:0,nextOffset:null,data:btoa(String.fromCharCode(...artifact.bytes))});
    return Response.json(wireJob({...next,state:scenario.before}));
  });
  const receipt=await client.command(previous,scenario.command);
  const retained:NativeRun={job:previous,samples:prefix,artifacts:artifacts.slice(0,1)};const memory=new MemoryStorage(),store=new SessionStore(memory);store.accept(retained);const saved=memory.getItem();
  assert.equal((await client.read(previous.runId,retained)).samples.length,3+scenario.delta,'wire fixture has a complete, valid committed prefix');
  // When readback contradicts the requested command.
  await assert.rejects(()=>client.read(previous.runId,retained,receipt),{code:'UnknownOutcome'});
  // Then the ACK reference is retained without another command.
  assert.equal(posts,1);assert.equal(memory.getItem(),saved);
});
test('singleStep rejects an acknowledged multi-step jump',async()=>{
  // Given a ready native boundary and a response that advanced two accepted steps.
  const previous=job(1,2,3);const client=new NativeClient('',async()=>Response.json(wireJob({...job(1,4,4),state:'paused'})));
  // When exactly one step was requested.
  await assert.rejects(()=>client.command(previous,'singleStep'),{code:'UnknownOutcome'});
  // Then the original boundary still denotes step two.
  assert.equal(previous.status?.acceptedStep,2);
});

async function readSpatialArtifact(spatial:unknown,display?:unknown):Promise<NativeRun> {
  const original=sample(1,0),side=original.sides[0];assert.ok(side);
  const payload=[{...original,sides:[{...side,...(spatial===undefined?{}:{spatial}),...(display===undefined?{}:{display})}]}];
  const bytes=new TextEncoder().encode(JSON.stringify(payload));
  const ref={artifactId:'spatial_0',sha256:await digest(bytes)};
  const current={...job(1,0,0),artifacts:[ref]};
  const client=new NativeClient('',async(input,init)=>{
    assert.equal(init?.method,'GET');
    return String(input).includes('/artifacts/')?Response.json({...ref,totalBytes:bytes.length,offset:0,nextOffset:null,data:btoa(String.fromCharCode(...bytes))}):Response.json(wireJob(current));
  });
  return client.read(current.runId);
}
test('old native artifacts stay readable without invented spatial authority',async()=>{
  const run=await readSpatialArtifact(undefined);
  assert.equal(run.samples[0]?.sides[0]?.spatial,undefined);assert.equal(run.samples[0]?.sides[0]?.display,undefined);
});
test('native spatial point, vector and WXYZ survive exact artifact parsing',async()=>{
  const spatial={positionM:[19,-2,3],quaternionWxyz:[1,0,0,0],forces:[{name:'gravityWorldZForceN',pointM:[19,-2,3],vectorN:[0,0,-15]}]};
  const run=await readSpatialArtifact(spatial);
  assert.deepEqual(run.samples[0]?.sides[0]?.spatial,spatial);
});
for(const [name,spatial]of [
  ['short point',{positionM:[1,2],quaternionWxyz:[1,0,0,0],forces:[]}],
  ['nonunit WXYZ',{positionM:[1,2,3],quaternionWxyz:[2,0,0,0],forces:[]}],
  ['nonfinite coordinate',{positionM:[1,Infinity,3],quaternionWxyz:[1,0,0,0],forces:[]}],
  ['invalid force point',{positionM:[1,2,3],quaternionWxyz:[1,0,0,0],forces:[{name:'gravityWorldZForceN',pointM:[1,2],vectorN:[0,0,-15]}]}],
  ['duplicate force',{positionM:[1,2,3],quaternionWxyz:[1,0,0,0],forces:[{name:'x',pointM:[1,2,3],vectorN:[1,2,3]},{name:'x',pointM:[1,2,3],vectorN:[1,2,3]}]}],
] as const)test('malformed native spatial '+name+' rejects before history acceptance',async()=>{
  await assert.rejects(()=>readSpatialArtifact(spatial),NativeError);
});

test('native display readings retain artifact values without rewriting canonical SI motion',async()=>{
  const run=await readSpatialArtifact(undefined,{speedKmh:36,shaftSpeedRpm:1200});
  assert.deepEqual(run.samples[0]?.sides[0]?.display,{speedKmh:36,shaftSpeedRpm:1200});
  assert.equal(run.samples[0]?.sides[0]?.motion.speedMps,0);
});
for(const display of [{speedKmh:'36',shaftSpeedRpm:1200},{speedKmh:36},{speedKmh:36,shaftSpeedRpm:Infinity}])
  test('malformed native display readings cannot become plausible zero measurements '+JSON.stringify(display),async()=>{
    await assert.rejects(()=>readSpatialArtifact(undefined,display),NativeError);
  });
