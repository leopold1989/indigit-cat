import {test, before, after} from 'node:test';
import assert from 'node:assert/strict';
import {mkdir, mkdtemp, readdir, realpath, rm, writeFile} from 'node:fs/promises';
import {spawn, spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {tmpdir} from 'node:os';
import process from 'node:process';
import {setTimeout as delay} from 'node:timers/promises';
import {NativeClient, NativeError, MissingRunError, digest, object} from '../src/native-client.ts';
import type {NativeRun} from '../src/native-client.ts';
import {SessionStore} from '../src/session-store.ts';

const root=fileURLToPath(new URL('../../',import.meta.url));
const python=process.env.WORKBENCH_PYTHON ?? (process.platform==='win32'?'python':'python3');
const runtimeSite=process.env.WORKBENCH_RUNTIME_SITE;
const workerBinary=process.env.VEHICLE_WORKER_BINARY;
const mingw=process.env.WORKBENCH_MINGW_BIN;
const nativeSkip=process.platform!=='win32'
  ? 'Windows native fixture requires pywin32 and MinGW DLLs'
  : [runtimeSite,workerBinary,mingw].every(value=>value===undefined)
    ? 'Native runtime is unconfigured; set WORKBENCH_RUNTIME_SITE and VEHICLE_WORKER_BINARY' : false;
const output=process.env.TASK13_EVIDENCE ?? await mkdtemp(path.join(tmpdir(),'native-client-test-'));
const env:NodeJS.ProcessEnv={...process.env,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',PYTHONOPTIMIZE:'0',
  WORKBENCH_SERVICE_SESSION:undefined,WORKBENCH_PROXY_SESSION:undefined,
  WORKBENCH_GEOMETRY_ADMISSION:undefined,WORKBENCH_GEOMETRY_ADMISSION_SHA256:undefined,
  WORKBENCH_DISPLAY_ADMISSION:undefined,WORKBENCH_DISPLAY_ADMISSION_SHA256:undefined,WORKBENCH_STUDIO_EXPORT:undefined};
const fixtureModule='tests.workbench_service.native_client_qa_fixture';
const assertions: {scenario:string;passed:boolean;actual:unknown;expected:unknown}[]=[];
function check(actual:unknown,expected:unknown,scenario:string):void {assertions.push({scenario,actual,expected,passed:JSON.stringify(actual)===JSON.stringify(expected)});assert.deepEqual(actual,expected,scenario);}
const children: {close:()=>Promise<void>}[]=[];
type ProcessBinding={pid:number;creationFileTime:string;executable:string;executableHash:string;ownership:string};
let serviceRoot:ProcessBinding;
let client:NativeClient, url:string, complete:NativeRun;
async function launch(label:string,executable:string,args:readonly string[],environment=env) {
  const child=spawn(executable,args,{cwd:root,env:environment,windowsHide:true,stdio:['pipe','pipe','pipe']});
  let spawnError:Error|undefined;
  let stdinError:NodeJS.ErrnoException|undefined;
  child.on('error',error=>{spawnError=error;});
  child.stdin.on('error',error=>{stdinError=error;});
  const closed=new Promise<{exitCode:number|null;signal:NodeJS.Signals|null}>(resolve=>{
    child.once('close',(exitCode,signal)=>resolve({exitCode,signal}));
  });
  let stdout='',stderr=''; child.stdout.on('data',b=>stdout+=b); child.stderr.on('data',b=>stderr+=b);
  let ready:{url:string;sessionFile:string|null}|undefined;
  children.unshift({async close(){
    if(!child.stdin.destroyed)child.stdin.end('shutdown\n');
    let result=await Promise.race([closed,delay(12000,null,{ref:false})]);
    const forced=result===null;
    if(forced){
      child.kill();
      result=await Promise.race([closed,delay(5000,null,{ref:false})]);
    }
    await writeFile(path.join(output,label+'.stdout.txt'),stdout);await writeFile(path.join(output,label+'.stderr.txt'),stderr);
    await writeFile(path.join(output,label+'.cleanup.json'),JSON.stringify({pid:child.pid,forced,closed:result!==null,
      stdinError:stdinError&&{code:stdinError.code,message:stdinError.message},...result}));
    if(!result){child.stdout.destroy();child.stderr.destroy();child.unref();}
    check(result?.exitCode??null,0,label+' orderly shutdown');
    if(stdinError&&stdinError.code!=='EPIPE')throw stdinError;
  }});
  const reader=createInterface({input:child.stdout});
  try {
    const [line]=await Promise.race([
      once(reader,'line',{signal:AbortSignal.timeout(10000)}),
      closed.then(result=>{throw spawnError??new Error(`${label} closed before readiness (${result.exitCode}): ${stderr}`);}),
    ]);
    const parsed=JSON.parse(line);
    const origin=new URL(parsed.url);
    assert.equal(origin.origin,parsed.url);
    assert.equal(origin.protocol,'http:');assert.equal(origin.hostname,'127.0.0.1');assert.ok(origin.port);
    ready={url:parsed.url,sessionFile:parsed.sessionFile};
    assert.ok(child.pid);
    return {...ready,pid:child.pid};
  } finally {
    reader.close();
    child.stdout.resume();
    await writeFile(path.join(output,label+'.command.json'),JSON.stringify({cwd:root,argv:[executable,...args],pid:child.pid,ready},null,2));
  }
}
async function runPython(label:string,args:readonly string[]):Promise<string>{
  const argv=['-X','utf8','-B','-m',...args];
  const result=spawnSync(python,argv,{cwd:root,env,windowsHide:true,encoding:'utf8',timeout:10000});
  await writeFile(path.join(output,label+'.json'),JSON.stringify({argv:[python,...argv],cwd:root,exitCode:result.status,
    stdout:result.stdout,stderr:result.stderr,error:result.error?.message},null,2));
  assert.ifError(result.error);assert.equal(result.status,0,result.stderr);
  return result.stdout;
}
let outputClaimed=false;
let privateStore:string|undefined;
before(async()=>{
  await mkdir(output,{recursive:true});
  const relative=path.relative(await realpath(root),await realpath(output));
  assert.ok(relative==='..'||relative.startsWith('..'+path.sep)||path.isAbsolute(relative),'TASK13_EVIDENCE must be outside the repository');
  assert.equal((await readdir(output)).length,0,'TASK13_EVIDENCE must be empty');
  await writeFile(path.join(output,'.native-client-claim'),'',{flag:'wx'});
  outputClaimed=true;
  if(nativeSkip)return;
  assert.ok(runtimeSite?.trim()&&workerBinary?.trim(),'Set both WORKBENCH_RUNTIME_SITE and VEHICLE_WORKER_BINARY');
  assert.ok(mingw===undefined||mingw.trim(),'WORKBENCH_MINGW_BIN must name a runtime directory');
  const paths=JSON.parse(await runPython('fixture',['tests.workbench_service.test_http_api','--fixture',output]));
  const store=path.join(output,'store');
  await mkdir(store);
  privateStore=store;
  const service=await launch('python',python,['-X','utf8','-B','-m','tools.workbench_service','--registry',paths.registry,'--store',store]);
  assert.equal(service.sessionFile,path.join(await realpath(store),'session.json'));
  const inventory:ProcessBinding[]=JSON.parse(await runPython('service-identity',[fixtureModule,'--inventory',String(service.pid)]));
  const owner=inventory.find(row=>row.pid===service.pid&&row.ownership==='root');
  assert.ok(owner&&/^\d+$/.test(owner.creationFileTime),'Fixture service process generation is available');
  serviceRoot=owner;
  const proxy=await launch('node',process.execPath,[path.join(root,'workbench/server.mjs')],{...env,PORT:'0',WORKBENCH_PYTHON:python,
    WORKBENCH_SERVICE_SESSION:service.sessionFile,WORKBENCH_CONTROL_STDIN:'1'});
  url=proxy.url;client=new NativeClient(url);await client.connect();
});
after(async()=>{
  if(!outputClaimed)return;
  const errors:unknown[]=[];
  for(const child of children){try{await child.close();}catch(error){errors.push(error);}}
  if(privateStore){try{await rm(path.join(privateStore,'session.json'),{force:true});}catch(error){errors.push(error);}}
  await writeFile(path.join(output,'assertions.json'),JSON.stringify(assertions,null,2));
  if(errors.length)throw new AggregateError(errors,'Fixture process cleanup failed');
});
async function wait(id:string,states:readonly string[],previous:NativeRun|null=null):Promise<NativeRun>{
  const deadline=Date.now()+15000;let current=previous;
  while(Date.now()<deadline){current=await client.read(id,current);if(states.includes(current.job.state))return current;await delay(20);}
  throw new NativeError('ExecutionFailed','Native lifecycle deadline');
}
class MemoryStorage {
  values=new Map<string,string>();
  getItem(key:string):string|null{return this.values.get(key)??null;}
  setItem(key:string,value:string):void{this.values.set(key,value);}
}

test('same native run and exact committed prefix survive refresh and reconnect',{skip:nativeSkip},async()=>{
  // Given a template read through the real Node/Python route, with no client physics defaults.
  const identities=await client.connect();assert.ok(identities[0]);
  const template=await client.template(identities[0].configId), job=await client.submit(template,crypto.randomUUID());
  const ready=await wait(job.runId,['ready','unknown']);check(ready.job.state,'ready','actual native prepare');
  const memory=new MemoryStorage(),store=new SessionStore(memory);store.select(job.runId);store.accept(ready);
  await client.command(ready.job,'start');complete=await wait(job.runId,['completed','unknown'],ready);
  check(complete.job.state,'completed','native execution completed');check(complete.job.status?.scientificStatus,'unvalidated','completion coexists with science unvalidated');
  store.accept(complete);
  // When a fresh store and HTTP client re-read the persisted identifier.
  const reloaded=new SessionStore(memory),fresh=new NativeClient(url);await fresh.connect();
  check(reloaded.activeRunId,job.runId,'reload preserves runId');
  const restored=await fresh.read(job.runId);reloaded.accept(restored);
  // Then native sample bytes, identity and durable sequence remain identical.
  check(restored.job.status,complete.job.status,'refresh same durable journal boundary');check(restored.samples,complete.samples,'refresh same native samples');
  check(restored.samples.length,(restored.job.status?.committedStep??-1)+1,'gapless committed prefix');
  for(const artifact of restored.artifacts){check(await digest(artifact.bytes),artifact.sha256,'exact native payload P');await writeFile(path.join(output,artifact.artifactId+'.payload.json'),artifact.bytes);}
  await writeFile(path.join(output,'complete.json'),JSON.stringify({job:restored.job,samples:restored.samples},null,2));
  const nullable=restored.samples.flatMap(s=>s.sides).flatMap(s=>s.quantities).filter(q=>q.point===null);
  check(nullable.length>0,true,'real native nullable points preserved');check(nullable.every(q=>q.pointUnavailableReason.length>0),true,'native missing point reasons retained');
});

test('malformed schema, late generations and changed payload hashes cannot overwrite an accepted prefix',{skip:nativeSkip},async()=>{
  // Given an actual completed native prefix and a serialized browser boundary.
  assert.ok(complete);const memory=new MemoryStorage(),store=new SessionStore(memory);store.select(complete.job.runId);store.accept(complete);
  const before=JSON.stringify(store.records);
  // When protocol faults are injected only at the HTTP response boundary, using real recorded payloads.
  for(const kind of ['schema','generation','identity','sequence','hash','offline']){
    const altered:typeof fetch=async(input,init)=>{
      if(kind==='offline')throw new TypeError('Controlled offline transport');
      const response=await fetch(input,init);
      if(String(input).endsWith('/api/v1/runs/'+complete.job.runId)){
        const value=object(await response.json()),s=object(value.status),ref=object(Array.isArray(value.artifacts)?value.artifacts[0]:null);
        const changed=kind==='hash'?{...value,artifacts:[{...ref,sha256:'0'.repeat(64)}]}:{...value,status:{...s,
          ...(kind==='schema'?{apiVersion:'workbench-api-v0'}:{}),...(kind==='generation'?{generation:0}:{}),
          ...(kind==='sequence'?{committedStep:0,acceptedStep:0}:{}),...(kind==='identity'?{identity:{...object(s.identity),configId:'different'}}:{})}};
        return new Response(JSON.stringify(changed),{status:200});
      }
      return response;
    };
    const failed=new NativeClient(url,altered);if(kind!=='offline')await failed.connect();
    await assert.rejects(()=>failed.read(complete.job.runId,complete));check(JSON.stringify(store.records),before,kind+' leaves accepted boundary unchanged');
  }
});

test('actual native process failure remains unknown with its original committed prefix',{skip:nativeSkip},async()=>{
  // Given a new registered native worker held at Ready.
  const identities=await client.connect();assert.ok(identities[0]);const job=await client.submit(await client.template(identities[0].configId),crypto.randomUUID());
  const ready=await wait(job.runId,['ready','unknown']);assert.equal(ready.job.state,'ready');
  const receipt=ready.job.process,pid=receipt?.pid;
  assert.ok(typeof pid==='number'&&Number.isSafeInteger(pid)&&pid>0);
  // Bind the service-owned descendant's exact Windows FILETIME before requesting handle-based termination.
  const inventory:ProcessBinding[]=JSON.parse(await runPython('worker-identity',
    [fixtureModule,'--inventory',String(serviceRoot.pid),serviceRoot.creationFileTime]));
  const worker=inventory.find(row=>row.pid===pid&&row.ownership==='verified_descendant');
  assert.ok(worker&&/^\d+$/.test(worker.creationFileTime),'Run PID is a verified fixture service descendant');
  assert.equal(Number(worker.creationFileTime),receipt?.creationFileTime);
  assert.equal(worker.executableHash,receipt?.executableHash);
  const binding=path.join(output,'worker-before-kill.json');
  await writeFile(binding,JSON.stringify(worker));
  const killed=JSON.parse(await runPython('worker-kill',[fixtureModule,'--kill',binding]));
  check(killed.ownedHandleExited,true,'exact approved live native worker exited');
  await assert.rejects(()=>client.command(ready.job,'singleStep'));
  const unknown=await wait(job.runId,['unknown'],ready);
  // Then there is no fake completion or replacement sample, and the PID stays bound to this run.
  check(unknown.job.state,'unknown','worker failure is explicitly unknown');check(unknown.samples,ready.samples,'worker failure retains exact committed prefix');
  check(unknown.job.process?.pid,pid,'worker failure never auto-restarts');
  await writeFile(path.join(output,'worker-failure.json'),JSON.stringify(unknown,null,2));
});

test('actual ready and paused resets retain native generations and strictly increasing command sequences',{skip:nativeSkip},async()=>{
  // Given a real native session at its initial committed boundary.
  const identities=await client.connect();assert.ok(identities[0]);
  const job=await client.submit(await client.template(identities[0].configId),crypto.randomUUID());
  let current=await wait(job.runId,['ready','unknown']);assert.equal(current.job.state,'ready');
  const memory=new MemoryStorage(),store=new SessionStore(memory);store.accept(current);
  const initialPid=current.job.process?.pid, generations:NativeRun[]=[current];
  // When explicit ready reset, step and paused reset each receive their matched durable confirmation.
  for(const action of ['reset','singleStep','reset'] as const){
    const receipt=await client.command(current.job,action);
    const next=await client.read(job.runId,current,receipt);store.accept(next);generations.push(next);current=next;
  }
  // Then old native bytes survive while the same worker and sequence continue across generations.
  check(current.job.status?.generation,3,'actual second reset generation');
  check(current.job.status?.lastCommandSequence,3,'actual reset does not restart sequence');
  check(current.job.process?.pid,initialPid,'actual reset retains owned native worker');
  check(current.history?.map(h=>[h.generation,h.samples.length]),[[1,1],[2,2],[3,1]],'actual history partitions remain contiguous');
  check(new SessionStore(memory).records.map(r=>r.generation),[1,2,3],'browser reload retains every generation');
  await writeFile(path.join(output,'reset-generations.json'),JSON.stringify(generations,null,2));
  await client.command(current.job,'cancel');
});

test('old browser index schema is refused without replacing the stored reference',()=>{
  // Given an old browser record that cannot establish native authority.
  const memory=new MemoryStorage();memory.setItem('vector-native-sessions-v1',JSON.stringify({version:0,activeRunId:'old',records:[]}));const original=memory.getItem('vector-native-sessions-v1');
  // When the index is read.
  assert.throws(()=>new SessionStore(memory),NativeError);
  // Then it remains untouched for explicit diagnosis.
  check(memory.getItem('vector-native-sessions-v1'),original,'unsupported browser schema never erased or migrated silently');
});

test('missing run recovery explicitly clears selection while preserving all saved boundaries',{skip:nativeSkip},async()=>{
  const memory=new MemoryStorage(),store=new SessionStore(memory);
  store.accept(complete);store.select('run_task13_missing');
  const before=JSON.stringify(store.records),saved=memory.getItem('vector-native-sessions-v1');
  await assert.rejects(()=>client.read('run_task13_missing'),error=>error instanceof MissingRunError && error.runId==='run_task13_missing');
  check(memory.getItem('vector-native-sessions-v1'),saved,'real HTTP missing run never clears selection automatically');
  store.clearSelection();
  check(store.activeRunId,null,'explicit return to new experiment clears active selection');
  check(JSON.stringify(store.records),before,'explicit recovery preserves every saved boundary');
  const reloaded=new SessionStore(memory);check(reloaded.activeRunId,null,'new-experiment selection survives reload');
  reloaded.select(complete.job.runId);const restored=await client.read(complete.job.runId);reloaded.accept(restored);
  check(restored.job.status,complete.job.status,'reselection after missing run preserves native journal and command sequence');
});

test('missing artifact is not a missing run recovery contract',{skip:nativeSkip},async()=>{
  const transport:typeof fetch=async(input,init)=>String(input).includes('/artifacts/')
    ? new Response(JSON.stringify({error:{code:'MissingValue',reason:'Controlled missing artifact'}}),{status:404})
    : fetch(input,init);
  const altered=new NativeClient(url,transport);await altered.connect();
  await assert.rejects(()=>altered.read(complete.job.runId),error=>error instanceof NativeError && error.code==='MissingValue' && !(error instanceof MissingRunError));
  check((await client.read(complete.job.runId)).job.status,complete.job.status,'artifact failure leaves original native journal untouched');
});

test('real HTTP queued cancellation leaves the native slot owner and exact committed prefix unchanged',{skip:nativeSkip},async()=>{
  // Given an owned native Ready session holding the single worker slot.
  const identities=await client.connect();assert.ok(identities[0]);const template=await client.template(identities[0].configId);
  const owner=await client.submit(template,crypto.randomUUID());const before=await wait(owner.runId,['ready','unknown']);
  assert.equal(before.job.state,'ready');
  const queued=await client.submit(template,crypto.randomUUID());const pending=await client.read(queued.runId);
  assert.equal(pending.job.state,'queued');assert.equal(pending.job.status,null);
  const memory=new MemoryStorage(),store=new SessionStore(memory);store.accept(before);store.accept(pending);
  // When the client dispatches queued cancellation and reads back the real service outcome.
  const receipt=await client.command(pending.job,'cancel');const cancelled=await client.read(queued.runId,pending,receipt);store.accept(cancelled);
  // Then cancellation creates no native authority and cannot alter the active slot's ACK history.
  check(receipt.kind,'queuedCancel','queue receipt distinguishes service cancellation');
  check(cancelled.job.state,'cancelled','real queued service job cancelled');check(cancelled.job.status,null,'queue never receives native status');
  check(cancelled.samples,[],'queue never receives native samples');
  const after=await client.read(owner.runId,before);check(after.job,before.job,'queue cancel preserves slot owner and native boundary');
  check(after.samples,before.samples,'queue cancel preserves exact native prefix');
  check(new SessionStore(memory).records.find(r=>r.runId===queued.runId)?.identity,null,'queued browser record never invents identity');
  await writeFile(path.join(output,'real-queued-cancel.json'),JSON.stringify({before,pending,receipt,cancelled,after,records:store.records},null,2));
  await client.command(after.job,'cancel');
});
