// Actual default index/main, Node proxy, Python service, C++ worker and durable store.
import test from 'node:test';
import assert from 'node:assert/strict';
import {isDeepStrictEqual} from 'node:util';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFileSync,writeFileSync,appendFileSync} from 'node:fs';
import {readFile,writeFile,mkdir,cp,rm,readdir,mkdtemp,access,lstat,realpath,open} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {tmpdir,freemem,totalmem} from 'node:os';
import path from 'node:path';
import net from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';

const sourceUnit=process.env.TASK15_ADAPTER_SOURCE_UNIT==='1';
const root=process.env.TASK14_15_ROOT??fileURLToPath(new URL('../../',import.meta.url));
const evidence=process.env.TASK14_15_EVIDENCE??(sourceUnit?'':await mkdtemp(path.join(tmpdir(),'native-main-qa-')));
const buildRoot=process.env.TASK14_15_BUILD??path.join(evidence,'build');
const selected=process.env.THREE_QA_CASE??'happy', task=Number(process.env.THREE_QA_TASK??15);
const shipping=!sourceUnit&&task===15&&process.env.TASK15_RUN_MODE==='current-shipping';
if(task===15&&!shipping&&!sourceUnit)throw Error('Task15 requires current-shipping selection; old A/B/H15 routes are closed');
const timingEnabled=!shipping&&task===15&&process.env.TASK15_TIMING==='1';
const diagnosticVariant=shipping?'current-shipping':process.env.TASK15_DIAGNOSTIC_VARIANT??'A',deferredMode=shipping||diagnosticVariant==='B';
if(!sourceUnit&&!shipping&&(!['A','B'].includes(diagnosticVariant)||(deferredMode&&(!timingEnabled||task!==15||selected!=='happy'))))throw Error('Unregistered diagnostic variant');
const deferredModule=process.env.TASK15_DEFERRED_OBSERVER_MODULE;
if(!sourceUnit&&deferredMode&&(!deferredModule||!process.env.TASK15_DEFERRED_OBSERVER_SHA256))throw Error('Shipping/deferred capture requires its exact bound observer module');
if(!sourceUnit&&(task===14||task===15))for(const name of ['VEHICLE_WORKER_BINARY','TASK14_15_NATIVE_BINDING','TASK14_15_BUILD','TASK14_15_EVIDENCE']){if(!process.env[name])throw Error('Task'+task+' requires explicit current '+name+'; historical/default candidate fallback prohibited');}
const currentContext=shipping?parseTask15Context(await readFile(process.env.THREE_QA_CONTEXT,'utf8')):null;
const shippingConfig=shipping?currentContext.task14_15.shipping:null;
const legacyPython='C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe';
const loader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
const task15DomainScope='.omo/evidence/three-qt-full/core-20261102T065702Z/task-15/original-row-scope.json';
const task15InventoryScope='.omo/ulw-execute/three-qt-complete-physics-platform-20261031/assignments/tasks14-15-source-scope.json';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
export const artifactBinding=(file,raw)=>({path:path.resolve(file),sha256:sha(raw),bytes:raw.length});
const writeJson=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');
// Context wait exceeds the client EXPORT_REQUEST_TIMEOUT_MS (310 s) so the UI's own outcome is observed;
// the create wait also covers the paged reads after a create of up to 310 s (EXEC-REV-003).
const EXPORT_SETTLE_MS=330000,EXPORT_COMPLETE_MS=900000,CDP_COMMAND_MS=300000,UNTIL_DEFAULT_MS=120000,CDP_TRANSFER_CHARS=4*1024*1024,SHIPPING_EXPORT_BATCH=64,DIAGNOSTIC_PROBE_MS=10000,EXPORT_STAGE_CDP_MS=1800000,STALL_SAMPLE_MS=60000,STALL_SAMPLE_MAX=40,CHROME_LOG_TAIL_BYTES=4*1024*1024,MEMORY_SAMPLE_MS=10000;
// EXEC-REV-007: bounded recovery of browser-level GET transport faults through the product's own read-only refresh.
const TRANSPORT_RECOVERY_MAX=3;
async function until(read,predicate,label,ms=UNTIL_DEFAULT_MS){const end=Date.now()+ms;let value;while(Date.now()<end){value=await read();if(predicate(value))return value;await delay(30);}throw Error(label+': '+JSON.stringify(value));}
async function portClosed(port){return new Promise(resolve=>{const socket=net.connect({host:'127.0.0.1',port});socket.setTimeout(1000,()=>{socket.destroy();resolve(false);});socket.on('connect',()=>{socket.destroy();resolve(false);});socket.on('error',()=>resolve(true));});}

export class ShippingInputError extends Error {constructor(message){super(message);this.name='ShippingInputError';}}
export function captureTask15Matrices(domainBytes,inventoryBytes){
  if(!Buffer.isBuffer(domainBytes)||!Buffer.isBuffer(inventoryBytes))throw new ShippingInputError('Task15 matrix bytes required');
  const scopeBytes=Buffer.from(domainBytes),assignedBytes=Buffer.from(inventoryBytes);let scope,inventory;
  try{scope=JSON.parse(scopeBytes.toString('utf8'));inventory=JSON.parse(assignedBytes.toString('utf8'));}
  catch(error){if(error instanceof SyntaxError)throw new ShippingInputError('Task15 matrix JSON invalid');throw error;}
  for(const document of [scope,inventory]){
    if(!document||typeof document!=='object'||Array.isArray(document))throw new ShippingInputError('Task15 matrix object required');
    if(document.status==='derived_review_only'||document.acceptanceAuthority===false||document.runtimeEvidence===false)throw new ShippingInputError('Review-only matrix cannot replace an original');
  }
  if(!Array.isArray(scope.rows)||scope.rows.length!==157||!Array.isArray(inventory.rows15)||inventory.rows15.length!==157)throw new ShippingInputError('Task15 requires both complete 157-row matrices');
  const domains=new Map();let rejectionCount=0;
  for(const row of scope.rows){
    if(!row||typeof row!=='object'||typeof row.id!=='string'||!/^QTP-\d{4}$/.test(row.id)||domains.has(row.id)||
      typeof row.feature!=='string'||!row.feature||typeof row.domain!=='string'||!row.domain||
      !row.source||typeof row.source!=='object'||Array.isArray(row.source))throw new ShippingInputError('Task15 domain row identity invalid');
    for(const field of ['models','rejectionDomains']){
      const values=row[field];if(!Array.isArray(values)||values.length===0||values.some(value=>typeof value!=='string'||!value)||new Set(values).size!==values.length)throw new ShippingInputError('Task15 domain row '+field+' invalid');
    }
    domains.set(row.id,row);rejectionCount+=row.rejectionDomains.length;
  }
  if(rejectionCount!==376)throw new ShippingInputError('Task15 requires 376 rejection-domain obligations');
  const seen=new Set(),rows=inventory.rows15.map(row=>{
    const domain=row&&domains.get(row.id);
    if(!domain||seen.has(row.id)||!isDeepStrictEqual(row.feature,domain.feature)||!isDeepStrictEqual(row.domain,domain.domain)||!isDeepStrictEqual(row.source,domain.source))throw new ShippingInputError('Task15 inventory/domain row mismatch');
    seen.add(row.id);return {...row,models:domain.models,rejectionDomains:domain.rejectionDomains};
  });
  return {scopeBytes,inventoryBytes:assignedBytes,scope,inventory,rows,inputs:[
    {path:task15DomainScope,bytes:scopeBytes.length,sha256:sha(scopeBytes)},
    {path:task15InventoryScope,bytes:assignedBytes.length,sha256:sha(assignedBytes)}]};
}
export function requireTask15MatrixSnapshot(snapshot,inputs,requireBytes=false){
  if(!Array.isArray(inputs))throw new ShippingInputError('Task15 matrix input bindings required');
  for(const expected of snapshot.inputs){
    const matches=inputs.filter(row=>row?.path===expected.path);
    if(matches.length!==1||matches[0].sha256!==expected.sha256||
      ((requireBytes||matches[0].bytes!==undefined)&&matches[0].bytes!==expected.bytes))throw new ShippingInputError('Task15 matrix input bytes changed: '+expected.path);
  }
}
export function validateSourceGate(context,gate){
  const names=['tools/three_qa.py','tools/three_qa_native_ui.py','workbench/tests/native-ui-integration.browser.test.mjs'];
  const accepted=gate?.acceptedSources,expected=context.candidate?.sources;
  if(gate?.verdict!=='SOURCE_APPROVE'||!accepted||Object.keys(accepted).sort().join('|')!==names.sort().join('|')||!expected)throw new ShippingInputError('Current source gate verdict/hash set required');
  for(const name of names)if(!/^[a-f0-9]{64}$/.test(accepted[name])||accepted[name]!==expected[name])throw new ShippingInputError('Source gate candidate mismatch: '+name);
  return accepted;
}
export function sourceLeaseClock({task,shipping,context,env}){
  if(shipping){
    if(!context?.firstClock||!context?.deadline||(env.TASK15_OPENED_AT&&env.TASK15_OPENED_AT!==context.firstClock)||(env.TASK15_DEADLINE&&env.TASK15_DEADLINE!==context.deadline))throw new ShippingInputError('Task15 clock differs from validated context');
    return {original14Start:'2026-11-01T05:35:07.782Z',original15Start:context.firstClock,deadline:context.deadline};
  }
  return {original14Start:task===14?env.TASK14_OPENED_AT:'2026-11-01T05:35:07.782Z',original15Start:env.TASK15_OPENED_AT??'2026-11-02T08:21:37.711Z',deadline:task===14?env.TASK14_DEADLINE:(env.TASK15_DEADLINE??'2026-11-02T12:21:37.711Z')};
}
export function verifyToolBinding(binding,actualPath,bytes){
  if(!binding||!path.isAbsolute(binding.path)||!binding.path.toLowerCase().endsWith('.exe')||path.resolve(binding.path).toLowerCase()!==path.resolve(actualPath).toLowerCase()||bytes.length!==binding.bytes||sha(bytes)!==binding.sha256)throw new ShippingInputError('Registered executable path/hash mismatch');
  return binding.path;
}
export function resolveRegisteredTool(context,name){
  const binding=context?.tools?.[name];
  if(!binding||typeof binding.path!=='string')throw new ShippingInputError('Registered executable missing: '+name);
  if(!path.isAbsolute(binding.path)||!binding.path.toLowerCase().endsWith('.exe'))throw new ShippingInputError('Registered executable path/hash mismatch');
  return verifyToolBinding(binding,binding.path,readFileSync(binding.path));
}
export function resolvePythonExecutable(shipping,context){
  return shipping?resolveRegisteredTool(context,'python'):legacyPython;
}
export function sourceCardGitArgv(shipping,context,...args){
  return [shipping?resolveRegisteredTool(context,'git'):'git',...args];
}
export function parseTask15Context(text){
  return JSON.parse(text.startsWith('\uFEFF')?text.slice(1):text);
}
export function task15EntryInvocation(raw){
  if(typeof raw!=='string')throw new ShippingInputError('Task15 original Python argv required');
  let argv;try{argv=JSON.parse(raw);}catch(error){if(error instanceof SyntaxError)throw new ShippingInputError('Task15 original Python argv invalid');throw error;}
  if(!Array.isArray(argv)||argv.length===0||argv.some(value=>typeof value!=='string'||!value))throw new ShippingInputError('Task15 original Python argv invalid');
  return 'Python process argv: '+JSON.stringify(argv);
}
export const TASK15_FROZEN_RUNTIME=Object.freeze({nativeWorkers:16,applicationWorkers:7,admissionWorkers:9,services:1,proxies:1,chromiumRoots:1,frontendCompiles:1,outerCaseSeconds:10800,solverWallSeconds:3600,admissionWallSeconds:10,jobMemoryBytes:2147483648,harnessJobMemoryBytes:34359738368,cleanupReserveSeconds:30,cancelGraceSeconds:5,maxCases:1,stopFirstUnexpectedFailure:true,followupFailureCaseRequiresSeparatePacket:true});
const task15HistoricalClocks=new Set(['2026-11-02T08:21:37.711Z','2026-11-03T09:14:37.158Z']);
const task15ClockPattern=/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/;
export const TASK15_GRANT_REQUEST_ID='task15-windows-b747c83a-84aa-47ea-87f3-64145b11c735';
const canonicalJson=value=>JSON.stringify(value,(key,item)=>item&&typeof item==='object'&&!Array.isArray(item)?Object.fromEntries(Object.keys(item).sort().map(name=>[name,item[name]])):item);
export function task15Phase(firstClock){
  if(typeof firstClock!=='string'||!task15ClockPattern.test(firstClock))throw new ShippingInputError('Current phase clock required; no old grant/clock reuse');
  return 'current-candidate-task15-acceptance-'+firstClock.replace(/[-:]|\.\d{3}/g,'');
}
const task15HistoricalPhases=new Set([...task15HistoricalClocks].map(task15Phase));
function task15Instant(clock){
  const instant=Date.parse(clock);
  if(!Number.isFinite(instant)||new Date(instant).toISOString()!==clock)throw new ShippingInputError('Current phase clock required; invalid calendar instant');
  return instant;
}
export function task15PacketSha256(context){
  const packet=Object.fromEntries(Object.entries(context).filter(([key])=>key!=='checkpoint'&&key!=='authorization'));
  return sha(Buffer.from(canonicalJson(packet),'utf8'));
}
function task15Document(binding,label){
  if(!binding||typeof binding.path!=='string'||!path.isAbsolute(binding.path))throw new ShippingInputError('Task15 checkpoint '+label+' binding required');
  let raw;
  try{raw=readFileSync(binding.path);}catch(error){throw new ShippingInputError('Task15 checkpoint '+label+' unreadable: '+error.message);}
  const digest=sha(raw);
  if(raw.length!==binding.bytes||digest!==binding.sha256)throw new ShippingInputError('Task15 checkpoint '+label+' bytes changed');
  let document;
  try{const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:false}).decode(raw);document=JSON.parse(text);}
  catch{throw new ShippingInputError('Task15 checkpoint '+label+' is not UTF-8 JSON');}
  if(!document||typeof document!=='object'||Array.isArray(document))throw new ShippingInputError('Task15 checkpoint '+label+' must be an object');
  return {document,digest};
}
export function requireTask15LiveWindow(context,now=Date.now(),invocation=task15Invocation()){
  const checkpoint=context?.checkpoint,firstClock=context?.firstClock,deadline=context?.deadline,phase=task15Phase(firstClock);
  if(!checkpoint||checkpoint.schema!=='task15-checkpoint-1'||checkpoint.firstClock!==firstClock||checkpoint.deadline!==deadline||typeof deadline!=='string'||!task15ClockPattern.test(deadline)||task15HistoricalClocks.has(firstClock)||task15HistoricalPhases.has(phase)||checkpoint.phase!==phase)throw new ShippingInputError('Current phase clock required; no old grant/clock reuse');
  const start=task15Instant(firstClock),end=task15Instant(deadline);
  if(!(end>start&&end-start<=4*3600*1000))throw new ShippingInputError('Current phase clock required; checkpoint window is inverted or unbounded');
  if(!Number.isFinite(now)||now<start||now>=end)throw new ShippingInputError('Task15 checkpoint is not live; a fresh reviewed checkpoint and grant are required');
  const {document:grant,digest:grantSha}=task15Document(checkpoint.grant,'grant'),{document:lease,digest:leaseSha}=task15Document(checkpoint.lease,'lease');
  if(context.authorization?.parentGrant!==grantSha||context.authorization?.parentLease!==leaseSha)throw new ShippingInputError('Task15 checkpoint grant/lease differ from context authorization');
  const owner=grant.owner,caseName=context?.task14_15?.shipping?.case;
  if(!['happy','failure'].includes(caseName))throw new ShippingInputError('Task15 packet requires an explicit happy or failure case');
  if(grant.schema!=='copilot-runtime-grant-1'||grant.decision!=='issued'||grant.task!==15||grant.case!==caseName||grant.runtimeAuthorized!==true||grant.oldGrantsReusable!==false||grant.automaticRetry!==false||grant.firstClock!==firstClock||grant.deadline!==deadline||typeof owner!=='string'||!owner||canonicalJson(grant.runtime)!==canonicalJson(TASK15_FROZEN_RUNTIME))throw new ShippingInputError('Task15 checkpoint grant is not an issued case-bound grant with the frozen budget');
  const samePath=(left,right)=>typeof left==='string'&&typeof right==='string'&&path.isAbsolute(left)&&path.resolve(left).toLowerCase()===path.resolve(right).toLowerCase();
  if(grant.requestId!==TASK15_GRANT_REQUEST_ID||!Array.isArray(invocation?.argv)||canonicalJson(grant.argv)!==canonicalJson(invocation.argv)||!samePath(grant.cwd,invocation.cwd)||!samePath(grant.outputRoot,context.evidenceRoot)||grant.packet?.sha256!==task15PacketSha256(context))throw new ShippingInputError('Task15 checkpoint grant does not name this request, argv, cwd, output root and packet');
  const casePositions=invocation.argv.flatMap((value,index)=>value==='--case'?[index]:[]);
  if(casePositions.length!==1||invocation.argv[casePositions[0]+1]!==caseName||invocation.argv.some(value=>typeof value==='string'&&value.startsWith('--case='))||invocation.case!==caseName)throw new ShippingInputError('Task15 argv/browser case does not match the packet and grant');
  if(lease.schema!=='copilot-runtime-lease-1'||lease.status!=='ACQUIRED'||lease.owner!==owner||lease.consumed!==false||lease.runtimeAuthorized!==true||lease.firstClock!==firstClock||lease.deadlineUtc!==deadline||lease.grant?.sha256!==grantSha||lease.grant?.bytes!==checkpoint.grant.bytes)throw new ShippingInputError('Task15 checkpoint lease is not an acquired, unconsumed lease of this grant');
}
// Python consumes the lease just before launching Node; Node admits once per consumed lease.
export function claimTask15NodeAdmission(context,marker=process.env.TASK15_LEASE_MARKER,runDirectory=process.env.TASK14_15_EVIDENCE){
  const lease=context?.checkpoint?.lease?.sha256,grant=context?.checkpoint?.grant?.sha256;
  const expected=typeof context?.evidenceRoot==='string'&&typeof lease==='string'?path.join(context.evidenceRoot,'task15-consumed-leases',lease+'.json'):null;
  const same=(left,right)=>typeof left==='string'&&typeof right==='string'&&path.isAbsolute(left)&&path.resolve(left).toLowerCase()===path.resolve(right).toLowerCase();
  if(!expected||!same(marker,expected))throw new ShippingInputError('Task15 Node admission requires the consumed-lease marker of this checkpoint');
  let record;
  try{record=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(readFileSync(marker)));}catch{throw new ShippingInputError('Task15 Node admission requires the consumed-lease marker of this checkpoint');}
  if(record?.lease!==lease||record?.grant!==grant||!same(record?.runDirectory,runDirectory??''))throw new ShippingInputError('Task15 consumed-lease marker does not name this lease and run');
  try{writeFileSync(path.join(path.dirname(marker),lease+'.node.json'),JSON.stringify({lease,runDirectory:record.runDirectory,admittedUtc:new Date().toISOString()}),{flag:'wx'});}
  catch(error){if(error?.code==='EEXIST')throw new ShippingInputError('Task15 Node admission already used for this lease');throw error;}
}
// The Node child runs from the Python entry's cwd; THREE_QA_ENTRY_ARGV carries that entry's original argv.
function task15Invocation(){
  let argv;
  try{argv=JSON.parse(process.env.THREE_QA_ENTRY_ARGV??'null');}catch{argv=null;}
  return {argv,cwd:process.cwd(),case:selected};
}
export const CURRENT_WORKER_SHA='98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a';
export function validateShippingSelection(context,workerHash,registry,invocation=task15Invocation()){
  requireTask15LiveWindow(context,Date.now(),invocation);
  const cfg=context.task14_15?.shipping;
  assert.equal(cfg?.mode,'current-shipping');assert.equal(cfg.phase,task15Phase(context.firstClock));
  assert.equal(workerHash,CURRENT_WORKER_SHA);assert.equal(context.task14_15.reuseReferenceRelease,false);
  assert.equal(cfg.applicationMax,7);assert.equal(cfg.admissionMax,9);
  assert.equal(cfg.solverWallS,3600);assert.equal(cfg.sourceApproval,'SOURCE_APPROVE');
  assert.equal(cfg.outerCaseS,10800);assert.equal(cfg.jobMemoryBytes,2147483648);assert.equal(cfg.cadenceObservations,611);
  assert.equal(cfg.cadenceIntervalMs,250);assert.equal(cfg.corpusApplications,6);
  assert.equal(registry.binarySha256,workerHash);assert.equal(path.resolve(registry.binary).toLowerCase(),path.resolve(root,'.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe').toLowerCase());
  assert.ok(Array.isArray(registry.entries)&&registry.entries.length>0);
  for(const entry of registry.entries){
    const run=entry.run,r=run?.resources;
    const required=['solverConcurrency','queueLimit','maxCasesPerBatch','batchWallS','solverWallS','jobMemoryBytes','packageBytes','cancelGraceS'];
    if(!r||required.some(key=>!Object.hasOwn(r,key)))throw new ShippingInputError('Registered resource declaration missing');
    assert.equal(run.profile,'interactive-1');assert.equal(run.identity.binarySha256,workerHash);
    assert.ok(Object.values(r).every(Number.isSafeInteger),'resource bounds are integer declarations');
    assert.ok(run.timing.durationS.value>0&&run.timing.durationS.value<=600);assert.equal(r.jobMemoryBytes,2147483648);
    assert.equal(r.solverConcurrency,1);assert.ok(r.queueLimit>=1&&r.queueLimit<=128);assert.equal(r.maxCasesPerBatch,1);
    assert.ok(r.batchWallS<=3600&&r.batchWallS>=r.solverWallS);assert.equal(r.solverWallS,cfg.solverWallS);
    assert.ok(r.jobMemoryBytes>0&&r.jobMemoryBytes<=2147483648);assert.ok(r.packageBytes>0&&r.packageBytes<=2147483648);assert.ok(r.cancelGraceS>=1&&r.cancelGraceS<=5);
  }
  return cfg;
}
export function verifyDomainLedger(rows,ledger,assertions,artifacts){
  const expected=rows.flatMap(row=>[{id:row.id,domain:'happy'},...row.rejectionDomains.map(domain=>({id:row.id,domain}))]);
  assert.equal(rows.length,157);assert.equal(expected.length,533);assert.equal(ledger.length,533);
  const keys=ledger.map(row=>row.id+'/'+row.domain);assert.equal(new Set(keys).size,533);
  assert.deepEqual([...keys].sort(),expected.map(row=>row.id+'/'+row.domain).sort());
  const documents=new Map();
  for(const proof of ledger){
    const raw=artifacts.get(proof.artifact?.path);assert.ok(raw,'actual row/domain artifact bytes required');
    assert.equal(raw.length,proof.artifact.bytes);assert.equal(sha(raw),proof.artifact.sha256);
    if(!documents.has(proof.artifact.path))documents.set(proof.artifact.path,JSON.parse(Buffer.from(raw).toString('utf8')));
    const document=documents.get(proof.artifact.path),id=proof.id;
    assert.equal(proof.passed,true);assert.ok(proof.scenario&&proof.invocation);
    let content;
    if(proof.domain==='happy'){
      const row=rows.find(row=>row.id===id);assert.equal(document.id,id);assert.equal(document.domain,'happy');assert.equal(document.feature,row.feature);assert.deepEqual(document.source,row.source);content={...document,binaryObservable:document.scenarios};
      assert.deepEqual(document.scenarios.map(s=>s.label).sort(),['dynamic-bsfc','dynamic-rate','extended-ev','extended-ice','legacy-ev','legacy-ice']);
      for(const scenario of document.scenarios){
        assert.equal(scenario.observed.id,id);assert.equal(scenario.observed.cells.length,2);assert.ok(scenario.runId);
        assert.equal(scenario.model,scenario.label.split('-')[0]);assert.equal(scenario.modelApplicable,row.models.includes('presentation')||row.models.includes(scenario.model));
        for(const cell of scenario.observed.cells)assert.ok(['true','false'].includes(cell.available)&&typeof cell.text==='string'&&cell.text.length>0&&Array.isArray(cell.outputs));
        assert.ok(Number.isInteger(scenario.generation)&&scenario.generation>=1&&Number.isInteger(scenario.acceptedStep)&&scenario.acceptedStep>=0);
        assert.ok(document.assertionNames.some(name=>name.startsWith(id+': '+scenario.label+' ')),'each actual model scenario needs named row assertions');
      }
    }else if(proof.domain==='model-availability'){
      assert.equal(document.id,id);content=document.domains?.find(row=>row.id===id&&row.domain===proof.domain);assert.ok(content);
      const boundary=content.binaryObservable;assert.equal(boundary.rowId,id);assert.equal(content.assertionNames.length,1);assert.equal(boundary.cell.available,'false');
      assert.ok(boundary.cell.text.includes('unavailable')||(boundary.cell.outputs.length>0&&boundary.cell.outputs.every(o=>o.value==='null'&&o.unavailableReason?.length>0)));
      assert.ok(document.scenarios.some(s=>s.runId===boundary.runId&&s.generation===boundary.generation&&s.acceptedStep===boundary.acceptedStep&&s.observed.id===id&&s.observed.cells.some(c=>isDeepStrictEqual(c,boundary.cell))));
    }else{
      assert.equal(document.domain,proof.domain);content=document.rows?.find(row=>row.id===id&&row.domain===proof.domain);assert.ok(content);assert.equal(document.scenario,content.scenario);
      const observed=content.binaryObservable;assert.equal(observed.before.id,id);assert.equal(observed.after.id,id);
      assert.deepEqual(observed.before,document.before.rows.find(row=>row.id===id));assert.deepEqual(observed.after,document.after.rows.find(row=>row.id===id));
      assert.equal(observed.runId,document.after.runId);assert.deepEqual(observed.boundary,document.after.job);assert.deepEqual(document.before.job,document.after.job);
      assert.ok(observed.runId&&Number.isInteger(observed.boundary.generation)&&Number.isInteger(observed.boundary.acceptedStep));
      const required=['retained actual numeric/null outputs','frozen/read-only output cannot edit solver inputs','invalid/display event retains native identity/time/sequence','no mutation request'].map(label=>id+': '+proof.domain+' '+label);
      assert.deepEqual([...content.assertionNames].sort(),[...required].sort());
      const measured=[[observed.after.cells.map(c=>c.outputs),observed.before.cells.map(c=>c.outputs)],[observed.after.editable,0],[document.after.job,document.before.job],[document.after.posts,document.before.posts]];
      for(const [index,name]of required.entries()){const check=assertions.find(c=>c.name===name);assert.ok(check);assert.deepEqual([check.observed,check.expected],measured[index]);}
    }
    if(proof.domain!=='happy')assert.equal(content.passed,true);
    assert.deepEqual([content.id,content.domain,content.scenario,content.invocation],[id,proof.domain,proof.scenario,proof.invocation]);
    assert.deepEqual(content.binaryObservable,proof.binaryObservable);assert.deepEqual(content.assertionNames,proof.assertionNames);
    assert.ok(proof.assertionNames.length>0);assert.equal(new Set(proof.assertionNames).size,proof.assertionNames.length);
    for(const name of proof.assertionNames){const check=assertions.find(row=>row.name===name);assert.ok(name.startsWith(id+':')&&check?.passed===true&&Object.hasOwn(check,'observed')&&Object.hasOwn(check,'expected'));assert.deepEqual(check.observed,check.expected);
      const observed=proof.domain==='happy'?document.scenarios.find(s=>name.startsWith(id+': '+s.label+' ')):proof.binaryObservable;assert.ok(observed);
      assert.deepEqual(check.boundary,proof.domain==='happy'?{rowId:id,runId:observed.runId,generation:observed.generation,acceptedStep:observed.acceptedStep,scenario:observed.label}:{rowId:id,runId:observed.runId,generation:observed.boundary?.generation??observed.generation,acceptedStep:observed.boundary?.acceptedStep??observed.acceptedStep,domain:proof.domain});}
  }
  return {rows:157,rejectionDomains:376,totalSlots:533};
}
export function verifyDownloadMetric(exports,starts,progress){
  assert.equal(exports.length,3);assert.equal(starts.length,9);assert.equal(new Set(starts.map(e=>e.guid)).size,9);
  const perIntent=[],guids=[];
  for(const exported of exports){
    assert.equal(exported.files.length,3);assert.equal(exported.receipt.artifacts.length,3);
    const types=exported.files.map(file=>file.descriptor.artifactId.split('_').at(-1));assert.deepEqual([...types].sort(),['csv','manifest','receipt']);
    for(const file of exported.files){const descriptor=exported.receipt.artifacts.find(d=>d.artifactId===file.descriptor.artifactId);assert.deepEqual(file.descriptor,descriptor);
      assert.equal(file.savedSha256,descriptor.sha256);assert.equal(file.savedBytes,descriptor.bytes);
      const event=starts.find(e=>e.guid===file.browserEvent.guid);assert.deepEqual(event,file.browserEvent);assert.equal(event.suggestedFilename,file.suggestedFilename);
      assert.deepEqual(progress.get(event.guid),file.progress);assert.equal(file.progress.state,'completed');assert.equal(file.progress.guid,event.guid);guids.push(event.guid);
    }
    perIntent.push({exportId:exported.receipt.exportId,runId:exported.receipt.runId,generation:exported.receipt.generation,sideId:exported.receipt.sideId,acceptedStep:exported.receipt.acceptedStep,fileTypes:types,files:3});
  }
  assert.equal(new Set(guids).size,9);assert.equal(new Set(perIntent.map(e=>e.exportId)).size,3);
  return {exportIntents:3,fileTypesPerExport:3,browserDownloadEvents:9,savedFiles:9,perIntent};
}
export function verifyOriginalResponses(records,index,faults=[]){
  assert.ok(records.length>0);assert.equal(records.length,index.length);assert.equal(new Set(index.map(r=>r.id)).size,index.length);
  assert.equal(new Set(records.map(r=>r.shippingId)).size,records.length);assert.equal(new Set(faults.map(f=>f.id)).size,faults.length);
  for(const record of records){const original=index.find(r=>r.id===record.shippingId);assert.ok(original,'independent original response exists');
    assert.equal(record.previewOnly,undefined,'preview cannot be final evidence');assert.equal(record.bodyDeferred,false);
    assert.deepEqual([record.route,record.method,record.status],[original.route,original.method,original.status]);
    const fault=faults.find(f=>f.id===original.id);assert.equal(record.responseBodySha256,fault?.sha256??original.sha256);assert.equal(record.responseBodyBytes,fault?.bytes??original.bytes);
    assert.deepEqual(record.response,JSON.parse(fault?.raw??original.raw));
    assert.deepEqual(record.body,original.requestBytes?JSON.parse(original.requestRaw):null);
  }
  for(const fault of faults)assert.ok(records.some(r=>r.shippingId===fault.id),'declared fault must have an observed delivery');
  return {verified:records.length,negativeDeliveries:faults.length};
}
export function verifyGenuineZoom(base,actual,ratio){
  assert.ok([1,2].includes(ratio));assert.ok(Math.abs(actual.dpr/base.dpr-ratio)<0.02,'genuine zoom must change devicePixelRatio');
  assert.ok(Math.abs(base.width/actual.width-ratio)<0.03,'genuine zoom must change CSS viewport at fixed physical window');
  assert.ok(Math.abs(base.height/actual.height-ratio)<0.03,'genuine zoom must change CSS height');
  assert.ok(Math.abs(actual.scale-1)<0.01,'pinch/page scale is not browser zoom');
  assert.ok(Math.abs(actual.width*actual.dpr-base.width*base.dpr)<3,'physical viewport must remain fixed');
  assert.ok(Math.abs(actual.height*actual.dpr-base.height*base.dpr)<3,'physical viewport height must remain fixed');
}
export function browserZoomAcceleratorEvents(accelerator){
  const keys={'Control+0':{key:'0',code:'Digit0',windowsVirtualKeyCode:48},'Control+=':{key:'=',code:'Equal',windowsVirtualKeyCode:187}};
  const key=keys[accelerator];assert.ok(key,'registered browser zoom accelerator');
  return ['rawKeyDown','keyUp'].map(type=>({type,modifiers:2,...key,nativeVirtualKeyCode:key.windowsVirtualKeyCode}));
}
export function recordShippingObservation(state,entry,channels){
  const identity=JSON.stringify({entry,channels},(_key,value)=>Object.is(value,-0)?'\u0000negative-zero':value);
  if(identity===state.lastIdentity)return false;
  const identityBytes=new TextEncoder().encode(identity).length,bytes=new TextEncoder().encode(JSON.stringify(entry)).length;
  const charged=state.bytes-(state.identityBytes??0)+bytes+identityBytes;
  if(state.entries.length===state.maxCount||charged>state.maxBytes){state.incomplete='compact accepted ledger exceeded';return false;}
  state.bytes=charged;state.identityBytes=identityBytes;state.lastIdentity=identity;state.entries.push(entry);return true;
}
export function installShippingLedger(retain){
  const entries=[],state={entries,incomplete:null,bytes:0,identityBytes:0,lastIdentity:null,maxCount:2048,maxBytes:8*1024*1024};
  const observe=()=>{const view=window.nativeQaGetAcceptedView?.();if(!view)return;const s=view.job.status,sample=view.samples.at(-1);if(!s||!sample)return;
    if(s.generation!==sample.generation||s.committedStep!==sample.acceptedStep){state.incomplete='accepted boundary mismatch';return;}
    const entry={runId:view.job.runId,generation:s.generation,step:sample.acceptedStep,sequence:s.lastCommandSequence,model:sample.model,state:view.job.state,
      deliveryEvidence:{held:(window.nativeQaShippingEvidence??[]).map(value=>({...value})),negative:(window.nativeQaShippingFaults??[]).map(({id,kind})=>({id,kind}))},
      sides:sample.sides.map(side=>({id:side.id,powertrain:side.powertrain,motion:{...side.motion},heat:side.extended===null?null:{frontK:side.extended.axles?.[0]?.tireTemperatureK,rearK:side.extended.axles?.[1]?.tireTemperatureK,engineK:side.extended.engineTemperatureK,engineAvailable:sample.model!=='legacy'&&side.powertrain==='combustion'&&side.extended.engineThermalAndBoostSupported===true}}))};
    retain(state,entry,sample);
  };
  const observer=new MutationObserver(observe);observer.observe(document,{attributes:true,childList:true,subtree:true});state.stop=()=>observer.disconnect();state.scan=observe;window.nativeQaShippingLedger=state;
}
export function expectedGuiHistory(entries,key){
  let card=[],speeds=[],heat=[],lastTime,lastSpeed;
  for(const entry of entries){if(entry.runId!==key.runId||entry.generation!==key.generation)continue;const side=entry.sides.find(s=>s.id===key.side);if(!side)continue;const time=side.motion.timeS,speed=side.motion.speedMps*3.6;
    if(time<lastTime)card=[];if(time!==lastTime||speed!==lastSpeed)card=[...card,speed].slice(-120);lastTime=time;lastSpeed=speed;
    if(time===speeds.at(-1)?.timeS)continue;if(time<(speeds.at(-1)?.timeS??-Infinity)){speeds=[];heat=[];}
    speeds=[...speeds,{timeS:time,speedKmh:speed}].slice(-600);
    if(side.heat)heat=[...heat,{timeS:time,frontC:side.heat.frontK-273.15,rearC:side.heat.rearK-273.15,engineC:side.heat.engineAvailable?side.heat.engineK-273.15:null}].slice(-600);
  }
  return {card,speeds,heat};
}
/** Expected chart-row projection from the separately rendered GUI history panels of the accepted run/generation/side. */
export function expectedChartRow(number,runId,generation,side,panels){
  if(!side)return {available:'false',text:null,reason:null};
  const find=kind=>panels.find(p=>p.kind===kind&&p.side===side.id&&p.runId===runId&&p.generation===generation),card=find('card120'),plot=find('speedplot600');
  if(!card||!plot)return {available:'true',text:null,reason:'accepted side has no actual GUI history panel'};
  const legacyHeat=side.extended===null;
  if(!(Number.isInteger(card.retained)&&card.retained>=1&&card.retained<=120&&Number.isInteger(plot.retained)&&plot.retained>=1&&plot.retained<=600&&Number.isInteger(plot.thermalRetained)&&plot.thermalRetained>=0&&plot.thermalRetained<=600&&(!legacyHeat||plot.thermalRetained===0)))
    return {available:'true',text:null,reason:'GUI history panel counts out of bounds'};
  return {available:'true',reason:null,text:number===770?'Card '+card.retained+' / 120 GUI 观察 · km/h · 等间距趋势':'SpeedPlot '+plot.retained+' / 600 速度观察 · '+plot.thermalRetained+' / 600 温度观察 · km/h / °C · 5/10/20 s 显示窗'};
}
export function instrumentShippingProxy(source,traceRoot){
  const anchor="res.writeHead(response.statusCode,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close'});res.end(Buffer.concat(chunks));";
  assert.equal(source.split(anchor).length,2,'exact existing proxy response boundary');
  const prefix=`import {writeFileSync as shippingWrite,appendFileSync as shippingAppend} from 'node:fs';
import {createHash as shippingHash} from 'node:crypto';
const shippingTraceRoot=${JSON.stringify(traceRoot)};let shippingCount=0,shippingBytes=0;
function shippingOriginal(req,status,body,payload){
  const id=req.headers['x-task15-shipping-id'];if(typeof id!=='string'||!/^[bn][a-f0-9]{32}_[0-9]+$/.test(id))throw Error('Shipping correlation missing');
  if(++shippingCount>4096||(shippingBytes+=payload.length)>268435456||payload.length>1048576)throw Error('Shipping raw-response budget exceeded');
  const digest=b=>shippingHash('sha256').update(b).digest('hex');
  shippingWrite(shippingTraceRoot+'/'+id+'.response.bin',payload,{flag:'wx'});
  shippingWrite(shippingTraceRoot+'/'+id+'.request.bin',body,{flag:'wx'});
  shippingAppend(shippingTraceRoot+'/index.ndjson',JSON.stringify({id,route:req.url,method:req.method,status,requestBytes:body.length,requestSha256:digest(body),bytes:payload.length,sha256:digest(payload)})+'\\n');return id;
}
`;
  return prefix+source.replace(anchor,"const payload=Buffer.concat(chunks),shippingId=shippingOriginal(req,response.statusCode,body,payload);res.writeHead(response.statusCode,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close','X-Task15-Observer-Body-Bytes':String(payload.length),'X-Task15-Shipping-Id':shippingId});res.end(payload);");
}
export function installShippingTransport(){
  const raw=window.nativeQaOriginalFetch,realm=crypto.randomUUID().replaceAll('-','');let serial=0;
  window.nativeQaShippingFaults=[];window.nativeQaShippingRequests=[];window.nativeQaShippingEvidence=[];window.nativeQaTransportFaults=[];window.nativeQaTransportFaultOverflow=false;
  window.nativeQaShippingFetch=async(input,init)=>{
    const route=String(input),headers=new Headers(init?.headers),id='b'+realm+'_'+(++serial);headers.set('X-Task15-Shipping-Id',id);
    if(window.nativeQaShippingRequests.length>=4096)throw Error('Shipping request metadata bound');window.nativeQaShippingRequests.push({id,route,method:init?.method??'GET',body:init?.body?JSON.parse(init.body):null});
    let response;try{response=await raw(input,{...init,headers});}catch(error){
      if(error instanceof TypeError){if(window.nativeQaTransportFaults.length<64)window.nativeQaTransportFaults.push({id,route,method:init?.method??'GET',name:error.name,message:error.message,atMs:performance.now()});else window.nativeQaTransportFaultOverflow=true;}
      throw error;}
    if(window.nativeQaHoldRead&&(init?.method??'GET')==='GET'&&route.split('/').at(-2)==='runs'){
      window.nativeQaHoldRead=false;window.nativeQaReadHeld=true;await new Promise(resolve=>{window.nativeQaReleaseRead=resolve;});window.nativeQaShippingEvidence.push({id,kind:'held-read-delivered'});}
    if(window.nativeQaHoldStep&&route.endsWith('/command')&&init?.body&&JSON.parse(init.body).command==='singleStep'){
      window.nativeQaHoldStep=false;window.nativeQaStepHeld=true;await new Promise(resolve=>{window.nativeQaReleaseStep=resolve;});}
    if(window.nativeQaResetFault&&route.endsWith('/command')&&init?.body&&JSON.parse(init.body).command==='reset'){
      const value=await response.json();window.nativeQaResetHeld=true;await new Promise(resolve=>{window.nativeQaReleaseReset=resolve;});
      value.reset.idempotencyKey='stale_cached_intent';const bytes=new TextEncoder().encode(JSON.stringify(value)),h=new Headers(response.headers);h.set('X-Task15-Observer-Body-Bytes',String(bytes.length));
      let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);window.nativeQaShippingFaults.push({id,kind:'negative-reset-ack',data:btoa(binary)});return new Response(bytes,{status:response.status,headers:h});
    }
    if(window.nativeQaIdentityFault&&(init?.method??'GET')==='GET'&&/\/runs\/[^/]+$/.test(route)){
      window.nativeQaIdentityFault=false;const value=await response.json();value.status.identity.configSha256='f'.repeat(64);
      const bytes=new TextEncoder().encode(JSON.stringify(value)),h=new Headers(response.headers);h.set('X-Task15-Observer-Body-Bytes',String(bytes.length));
      let binary='';for(const byte of bytes)binary+=String.fromCharCode(byte);window.nativeQaShippingFaults.push({id,kind:'negative-dynamic-identity',data:btoa(binary)});return new Response(bytes,{status:response.status,headers:h});
    }
    return response;
  };
  const ready=import('/dist/native-qa-observer.js').then(module=>{
    window.nativeQaDeferredModule=module;const state=module.installDeferred(window,{rawFetch:window.nativeQaShippingFetch,records:window.nativeQaTraffic,assets:window.nativeQaAssets,recordTiming:window.nativeQaRecordTiming});
    const capture=state.traffic.capture.bind(state.traffic);state.traffic.capture=(route,init,response)=>{
      const originalJson=response.json.bind(response),result=capture(route,init,response),entry=state.traffic.entries.at(-1);
      if(entry)entry.record.shippingId=response.headers.get('X-Task15-Shipping-Id');
      // Raw response bytes remain independently pumped; growing run previews are unnecessary.
      if(/\/runs\//.test(route)&&!route.includes('/exports'))response.json=originalJson;
      return result;};
    window.nativeQaDeferred=state;return state;
  });
  window.fetch=async function(){await ready;return window.nativeQaDeferredFetch.apply(this,arguments);};
}

if(!sourceUnit)test(`task${task} ${selected} actual default native main`,{timeout:task===15?10770000:600000},async()=>{
  let registeredRegistry=null,task15Matrices=null;
  if(shipping){
    requireTask15LiveWindow(currentContext);claimTask15NodeAdmission(currentContext);
    for(const ref of [shippingConfig.registry,shippingConfig.assets,shippingConfig.sourceGate,shippingConfig.observer]){const bytes=await readFile(ref.path);assert.equal(bytes.length,ref.bytes);assert.equal(sha(bytes),ref.sha256);}
    const accepted=validateSourceGate(currentContext,JSON.parse(await readFile(shippingConfig.sourceGate.path,'utf8')));
    for(const [name,expected]of Object.entries(accepted))assert.equal(sha(await readFile(path.join(root,name))),expected,'source-gate actual candidate '+name);
    registeredRegistry=JSON.parse(await readFile(shippingConfig.registry.path,'utf8'));validateShippingSelection(currentContext,sha(await readFile(process.env.VEHICLE_WORKER_BINARY)),registeredRegistry);
    task15Matrices=captureTask15Matrices(await readFile(path.join(root,task15DomainScope)),await readFile(path.join(root,task15InventoryScope)));
    let matrixBindings;try{matrixBindings=JSON.parse(process.env.TASK15_MATRIX_BINDINGS??'');}
    catch(error){if(error instanceof SyntaxError)throw new ShippingInputError('Task15 preflight matrix bindings required');throw error;}
    if(!Array.isArray(matrixBindings)||matrixBindings.length!==2)throw new ShippingInputError('Task15 preflight matrix bindings required');
    requireTask15MatrixSnapshot(task15Matrices,matrixBindings,true);
  }
  const python=resolvePythonExecutable(shipping,currentContext);
  const id=randomUUID().slice(0,8),out=path.resolve(evidence,'browser-'+id),build=path.resolve(buildRoot,'b-'+id);
  await mkdir(out,{recursive:true});await mkdir(build,{recursive:true});
  const checks=[],images=[],actions=[],commands=[],resources=[],owned=[],views=[],nativePids=new Set(),rowProofs=new Map();
  const shippingDownloads=[],domainEvidence=new Map(),originalRecords=[],shippingTraffic=new Map(),matrixScenarios=[];let transportRecoveries=[];let applications=0,admissions=0,cadenceDistinct=0,shippingRawVerified=false,domainSummary=null,shippingFaults=[];
  const invocation=shipping?task15EntryInvocation(process.env.THREE_QA_ENTRY_ARGV):
    'rtk powershell.exe -NoProfile -File tools/three-qa.ps1 -Task '+task+' -Case '+selected+' -Context '+(process.env.THREE_QA_CONTEXT??'<bound context>');
  const rawProxy=path.join(out,'raw-proxy');if(shipping)await mkdir(rawProxy);
  let deferredHelper=null;
  if(deferredMode){assert.equal(sha(await readFile(deferredModule)),process.env.TASK15_DEFERRED_OBSERVER_SHA256,'B observer bytes verified before import');deferredHelper=await import(pathToFileURL(deferredModule));}
  const deferredFiles=deferredHelper?new deferredHelper.DeferredFiles():null;
  let nativeLive=false,viewCount=0,viewChargeBytes=0,deferredExportFailed=false,deferredDrainCalls=0,exportDiagnostics=[],deferredFailure=null,flushDeferred,fullTrafficForB;
  const deferredHandles=new Map(),deferredReports=new Map(),deferredCaptureErrors=[];
  const deferredSampleChecks=deferredHelper?new deferredHelper.DeferredSampleChecks():null;
  const json=async(file,value)=>{if(deferredMode&&nativeLive&&path.resolve(file).startsWith(path.resolve(out)+path.sep))deferredFiles.enqueue(file,value);else await writeJson(file,value);};
  const timingRecords=[],browserTimings=new Map();let timingDropped=0,timingSegmentsDropped=0;
  const retainBrowserTiming=value=>{const key=value.client?.clockId??'uninitialized';
    if(browserTimings.size===8&&!browserTimings.has(key)){++timingSegmentsDropped;return;}browserTimings.set(key,value);};
  const recordTiming=(stage,startedMs,label,outcome='ok')=>{if(!timingEnabled)return;if(timingRecords.length===8192){++timingDropped;return;}
    timingRecords.push({stage,startedMs,durationMs:performance.now()-startedMs,label:String(label).slice(0,512),outcome});};
  const timed=async(stage,label,work)=>{if(!timingEnabled)return work();const started=performance.now();let outcome='error';
    try{const result=await work();outcome='ok';return result;}finally{recordTiming(stage,started,label,outcome);}};
  const check=(actual,expected,name,kind='behavior')=>{const passed=isDeepStrictEqual(actual,expected);checks.push({name,kind,observed:actual,expected,passed});assert.deepEqual(actual,expected,name);};
  const env={...process.env,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8',
    WORKBENCH_RUNTIME_SITE:process.env.WORKBENCH_RUNTIME_SITE??'D:/数字汽车/experiments/mcp-lab-runtime/.venv/Lib/site-packages',
    VEHICLE_WORKER_BINARY:process.env.VEHICLE_WORKER_BINARY??root+'/.omo/build/final-F3/native/vehicle_workbench_worker.exe'};
  const registeredTool=name=>resolveRegisteredTool(currentContext,name);
  function sync(label,argv){const launcher=shipping?registeredTool('rtk'):'rtk',started=performance.now(),r=spawnSync(launcher,argv,{cwd:root,env,windowsHide:true,encoding:'utf8',timeout:45000,maxBuffer:16*1024*1024});
    recordTiming('testIO.sync',started,label,r.status===0?'ok':'error');
    commands.push({label,invocation:[launcher,...argv],cwd:root,exitCode:r.status,stdout:r.stdout,stderr:r.stderr,error:r.error?.message});assert.equal(r.status,0,label+': '+r.stderr+r.stdout);return r.stdout;}
  const py=(label,args)=>JSON.parse(sync(label,[python,'-X','utf8','-B','-m','tests.workbench_service.native_client_qa_fixture',...args]));
  async function register(pid,label,anchorLabel=label){const prior=owned.find(group=>group.label===anchorLabel);
    const anchor=prior?.identities.find(identity=>identity.pid===pid&&identity.ownership==='root');
    owned.push({label,identities:py(label,['--inventory',String(pid),...(anchor?[String(anchor.creationFileTime)]:[])])});await writeJson(out+'/owned-processes.json',owned);}
  async function launch(label,argv,extra={}){
    const launcher=shipping?registeredTool('rtk'):'rtk',child=spawn(launcher,argv,{cwd:root,env:{...env,...extra},windowsHide:true,stdio:['pipe','pipe','pipe']});let stdout='',stderr='',exited=false,exitCode;
    child.stdout.on('data',b=>stdout+=b);child.stderr.on('data',b=>stderr+=b);child.once('exit',code=>{exitCode=code;exited=true;});
    const resource={label,child,ready:null,closed:false,async close(){if(this.closed)return;this.closed=true;if(!exited)child.stdin.end('shutdown\n');await until(async()=>exited,Boolean,label+' shutdown',15000);
      await writeFile(out+'/'+label+'.stdout',stdout);await writeFile(out+'/'+label+'.stderr',stderr);
      const receipt={label,pid:child.pid,exitCode,portClosed:this.ready?await portClosed(Number(new URL(this.ready.url).port)):true,
        tokenRemoved:this.ready?await access(this.ready.sessionFile).then(()=>false,e=>{if(e.code==='ENOENT')return true;throw e;}):true};
      await json(out+'/'+label+'.cleanup.json',receipt);check(receipt.exitCode,0,label+' orderly exit','cleanup');check(receipt.portClosed,true,label+' port closed','cleanup');check(receipt.tokenRemoved,true,label+' credentials removed','cleanup');return receipt;}};
    resources.unshift(resource);const lines=createInterface({input:child.stdout});
    resource.ready=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),once(child,'exit').then(([code])=>{throw Error(label+' early exit '+code+stderr);}),delay(12000).then(()=>{throw Error(label+' readiness timeout '+stderr);})]);
    lines.close();commands.push({label,invocation:[launcher,...argv],pid:child.pid,ready:resource.ready});await register(child.pid,label);return resource;
  }
  const inputFiles=['workbench/src/main.ts','workbench/src/native-client.ts','workbench/src/session-store.ts','workbench/src/ui/run-controls.ts',
    'workbench/src/renderer.ts','workbench/src/geometry-loader.ts','workbench/src/scene-tools.ts','workbench/src/model.ts','workbench/src/records.ts',
    'workbench/src/ui/config-panel.ts','workbench/src/ui/scenario-panel.ts','workbench/src/ui/telemetry.ts','workbench/src/ui/presentation-history.ts','workbench/src/ui/native-export.ts','workbench/src/ui/physics-panel.ts',
    'workbench/server.mjs','workbench/geometry-assets.mjs','workbench/native-display-assets.mjs','workbench/src/ui/native-scene-panel.ts','workbench/src/native-display.ts','workbench/src/display-loader.ts','workbench/index.html','workbench/style.css','workbench/contracts/physics-catalog-v1.json','workbench/contracts/workbench-api-v1.schema.json',
    'workbench/package-lock.json','workbench/tests/native-ui-integration.browser.test.mjs',...(task===15?[task15DomainScope,task15InventoryScope]:[]),
    'tools/three_qa_native_ui.py','tests/workbench_service/native_client_qa_fixture.py','tools/mcp_lab/process_identity.py','tools/mcp_lab/native_process.py','tools/mcp_lab/native_rpc.py',...(await readdir(root+'/tools/workbench_service')).filter(n=>n.endsWith('.py')).map(n=>'tools/workbench_service/'+n),...(deferredMode?[deferredModule]:[])];
  if(shipping)inputFiles.push(...Object.keys(currentContext.candidate.sources),shippingConfig.registry.path,shippingConfig.assets.path,shippingConfig.sourceGate.path);
  const inputs=()=>Promise.all([...new Set(inputFiles)].map(async name=>({path:name,sha256:sha(await readFile(path.isAbsolute(name)?name:path.join(root,name)))})));
  // EXEC-REV-009: synchronous appends survive a V8 abort, so the last lines bound when and where memory grew.
  const memorySample=tag=>{try{const m=process.memoryUsage();appendFileSync(out+'/memory-samples.ndjson',JSON.stringify({at:new Date().toISOString(),tag,rss:m.rss,heapUsed:m.heapUsed,heapTotal:m.heapTotal,external:m.external,arrayBuffers:m.arrayBuffers,freemem:freemem(),totalmem:totalmem()})+'\n');}catch{}};
  memorySample('start');const memoryTimer=setInterval(()=>memorySample('interval'),MEMORY_SAMPLE_MS);memoryTimer.unref();
  const before=await inputs();if(shipping)requireTask15MatrixSnapshot(task15Matrices,before);await json(out+'/inputs-before.json',before);
  let browser,page,profile,service,proxy,failure,browserClosed=false,profileRemoved=false,ownedCleanupConfirmed=false,nativeSources=[];const cleanup=[];
  try{
    const binding=JSON.parse(await readFile(process.env.TASK14_15_NATIVE_BINDING??root+'/.omo/evidence/three-qt-full/exec-20261031T075655Z/final/F3/native-build-binding.json','utf8'));
    if(shipping){check(binding.buildType,'Debug','registered corrected native build is honestly Debug','binding');check(path.resolve(binding.buildRoot),path.resolve(root,'.omo/build/native-signed-zero-20261103'),'corrected native build root','binding');}
    nativeSources=Array.isArray(binding.sources)?binding.sources:Object.entries(binding.sources).map(([name,sha256])=>({path:path.resolve(binding.sourceRoot??root,name),sha256}));
    const products=binding.binaries??binding.binary;
    const nativeProducts=binding.identities?.filter(i=>/vehicle_workbench_worker|CMakeCache|compile_commands/.test(i.path))??Object.entries(products).map(([name,value])=>typeof value==='string'?{path:name,sha256:value}:value);
    const bound=[];for(const item of [...nativeSources,...nativeProducts,...(binding.runtimeDlls??[])]){
      const actual=sha(await readFile(item.path));check(actual,item.sha256,'native source/binary closure '+item.path,'binding');bound.push({...item,actualSha256:actual});}await json(out+'/native-binding.json',bound);
    const receiptBindings=[];
    async function verifyReceipt(value){if(!value||typeof value!=='object')return;
      if(typeof value.path==='string'&&typeof value.sha256==='string'){const raw=await readFile(value.path);check(sha(raw),value.sha256,'native recipe artifact '+value.path,'binding');
        if(value.bytes!==undefined)check(raw.length,value.bytes,'native recipe artifact size '+value.path,'binding');receiptBindings.push(value);return;}
      for(const child of Object.values(value))await verifyReceipt(child);}
    await verifyReceipt(binding);await json(out+'/native-recipe-artifacts.json',receiptBindings);await json(out+'/native-receipt.snapshot.json',binding);
    if(binding.headerSourceBinding){const headers=JSON.parse(await readFile(binding.headerSourceBinding,'utf8')),headerChecks=[];
      for(const [file,expected]of Object.entries(headers)){const actual=sha(await readFile(file));check(actual,expected,'actual native header/source dependency '+file,'binding');headerChecks.push({path:file,sha256:actual});}
      await json(out+'/native-header-binding.json',headerChecks);}
    if(binding.compilerProgram)check(sha(await readFile(binding.compilerProgram.path)),binding.compilerProgram.sha256,'actual native compiler bytes','binding');
    if(typeof binding.build==='string'){check(sha(await readFile(binding.build+'/CMakeCache.txt')),binding.cmakeCacheSha256,'actual native CMake cache','binding');
      check(sha(await readFile(binding.build+'/compile_commands.json')),binding.compileCommandsSha256,'actual native compile commands','binding');}
    await json(out+'/source-lease-bound-card.json',{task:'14-15-ui-integration',root,head:sync('head',sourceCardGitArgv(shipping,currentContext,'rev-parse','HEAD')).trim(),
      branch:sync('branch',sourceCardGitArgv(shipping,currentContext,'branch','--show-current')).trim(),...sourceLeaseClock({task,shipping,context:currentContext,env:process.env}),clockReset:false,inputs:before,nativeBinding:out+'/native-binding.json'});
    sync('compile-main',[process.execPath,root+'/workbench/node_modules/typescript/bin/tsc','-p',root+'/workbench/tsconfig.json','--outDir',build+'/dist']);
    if(deferredMode){const bytes=await readFile(deferredModule);check(sha(bytes),process.env.TASK15_DEFERRED_OBSERVER_SHA256,'B observer module matches its separately registered source binding','binding');
      await cp(deferredModule,build+'/dist/native-qa-observer.js');await json(out+'/deferred-observer-module.json',{source:deferredModule,sha256:sha(bytes),copy:build+'/dist/native-qa-observer.js'});}
    for(const name of ['server.mjs','geometry-assets.mjs','native-display-assets.mjs','index.html','style.css','reference.py'])await cp(root+'/workbench/'+name,build+'/'+name);
    if(shipping){
      const file=build+'/server.mjs',original=await readFile(file,'utf8'),instrumented=instrumentShippingProxy(original,rawProxy);await writeFile(file,instrumented);
      await json(out+'/shipping-proxy-binding.json',{source:'workbench/server.mjs',copy:file,beforeSha256:sha(Buffer.from(original)),afterSha256:sha(Buffer.from(instrumented)),scope:'Bounded original response trace and exact byte reservation/correlation headers only; original auth/origin/body/status/framing unchanged'});
    }else if(timingEnabled){
      // The owned diagnostic copy forwards metadata only; production proxy source is untouched.
      const file=build+'/server.mjs',before=await readFile(file,'utf8');
      const anchor="const headers={Authorization:'Bearer '+service.token,Origin:service.url,'Content-Type':'application/json'};";
      assert.equal(before.split(anchor).length,2,'one exact diagnostic proxy header boundary');
      let after=before.replace(anchor,anchor+"\n    for(const name of ['x-task15-request-id','x-task15-owner','x-task15-correlation-id'])if(typeof req.headers[name]==='string')headers[name]=req.headers[name].slice(0,512);");
      if(deferredMode){const responseAnchor="res.writeHead(response.statusCode,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close'});res.end(Buffer.concat(chunks));";
        assert.equal(after.split(responseAnchor).length,2,'one exact B observer-byte-reservation instrumentation boundary');
        after=after.replace(responseAnchor,"const payload=Buffer.concat(chunks);res.writeHead(response.statusCode,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close','X-Task15-Observer-Body-Bytes':String(payload.length)});res.end(payload);");}
      await writeFile(file,after);await json(out+'/timing-proxy-binding.json',{source:'workbench/server.mjs',copy:file,beforeSha256:sha(Buffer.from(before)),afterSha256:sha(Buffer.from(after)),variant:diagnosticVariant,change:deferredMode?'three bounded request diagnostic headers plus observer-only body-byte reservation; original auth/origin/body/status/framing unchanged':'three bounded diagnostic headers only; original auth/origin/body/response unchanged'});
    }
    await cp(root+'/workbench/contracts',build+'/contracts',{recursive:true});await cp(root+'/workbench/node_modules/three',build+'/node_modules/three',{recursive:true});await json(build+'/package.json',{type:'module'});
    const fixture=shipping?{registry:shippingConfig.registry.path,configId:registeredRegistry.entries[0].run.identity.configId}:py('fixture',['--fixture',build]);
    const registered=JSON.parse(await readFile(fixture.registry,'utf8'));for(const dll of registered.runtimeDlls)check(sha(await readFile(dll.path)),dll.sha256,'actual registered runtime bytes '+dll.path,'binding');
    await json(out+'/native-registry.json',registered);
    service=await launch('service',[python,'-X','utf8','-B','-m',...(timingEnabled?['tests.workbench_service.native_client_qa_fixture','--serve-timed',out+'/timing-service.json']:['tools.workbench_service']),'--registry',fixture.registry,'--store',build+'/store']);
    const displayLaunch=shipping?null:JSON.parse(await readFile(root+'/.omo/evidence/three-qt-full/resume-20261101T051725Z/task-16-server-bridge/configured-launch.json','utf8'));
    const assetLaunch=JSON.parse(await readFile(shipping?shippingConfig.assets.path:displayLaunch.launchConfig,'utf8'));
    check(sha(await readFile(assetLaunch.WORKBENCH_DISPLAY_ADMISSION)),assetLaunch.WORKBENCH_DISPLAY_ADMISSION_SHA256,'separately pinned native display admission','binding');
    const admissionBytes=await readFile(assetLaunch.WORKBENCH_GEOMETRY_ADMISSION);check(sha(admissionBytes),assetLaunch.WORKBENCH_GEOMETRY_ADMISSION_SHA256,'independently pinned local geometry admission','binding');
    await json(out+'/asset-launch-binding.json',{descriptor:assetLaunch.WORKBENCH_GEOMETRY_ADMISSION,sha256:sha(admissionBytes),scope:'separately admitted NATIVE geometry product; not a ROOT build or native run geometry binding'});
    proxy=await launch('proxy',[process.execPath,build+'/server.mjs'],{...assetLaunch,PORT:'0',WORKBENCH_PYTHON:python,WORKBENCH_CONTROL_STDIN:'1',WORKBENCH_SERVICE_SESSION:service.ready.sessionFile,WORKBENCH_PROXY_SESSION:build+'/proxy-session.json'});
    const {loadOmowright}=await import(pathToFileURL(loader));const {omowright}=await loadOmowright();
    profile=build+'/profile';await mkdir(profile);browser=await omowright.connectPipe({browserPath:shipping?registeredTool('browser'):'C:/Program Files/Google/Chrome/Application/chrome.exe',
      browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--enable-logging','--v=0','--user-data-dir='+profile],storageRoot:build,commandTimeoutMs:CDP_COMMAND_MS});
    await register(browser.browserProcess.pid,'browser');page=await browser.newTab('about:blank');
    await page.cdp.send('Page.addScriptToEvaluateOnNewDocument',{source:`window.nativeQaTimingEnabled=${timingEnabled};window.nativeQaDeferredObserverEnabled=${deferredMode};window.nativeQaStageTiming={records:[],dropped:0};
      window.nativeQaRecordTiming=(stage,start,metadata)=>{if(!window.nativeQaTimingEnabled)return;const buffer=window.nativeQaStageTiming;
        if(buffer.records.length===8192){++buffer.dropped;return;}buffer.records.push({stage,startedMs:start,durationMs:performance.now()-start,...metadata});};
      window.nativeQaTraffic=[];window.nativeQaAssets=[];window.nativeQaErrors=[];
      const originalFetch=window.fetch;window.nativeQaOriginalFetch=originalFetch;window.fetch=async function(input,init){
        if(window.nativeQaDeferredObserverEnabled&&window.nativeQaDeferredFetch)return window.nativeQaDeferredFetch.apply(this,arguments);
        const route=String(input);const record={route,method:init?.method??'GET',body:init?.body?JSON.parse(init.body):null};
        const start=performance.now(),headers=new Headers(init?.headers),metadata={requestId:headers.get('X-Task15-Request-Id'),owner:headers.get('X-Task15-Owner'),correlationId:headers.get('X-Task15-Correlation-Id'),route};
        const response=await originalFetch.apply(this,arguments);window.nativeQaRecordTiming('fetch.response',start,metadata);
        if(route.startsWith('/api/v1/')&&!route.endsWith('/session')){record.status=response.status;const cloneStart=performance.now();record.response=await response.clone().json();
          window.nativeQaRecordTiming('observer.traffic-clone-json',cloneStart,metadata);window.nativeQaTraffic.push(record);}
        const pathname=new URL(route,location.origin).pathname;if(pathname.startsWith('/assets/native-geometry/')||pathname==='/contracts/physics-catalog-v1.json'){
          const bytes=await response.clone().arrayBuffer();record.pathname=pathname;record.status=response.status;record.bytes=bytes.byteLength;
          record.sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(n=>n.toString(16).padStart(2,'0')).join('');window.nativeQaAssets.push(record);}
        if(window.nativeQaHoldRead&&record.method==='GET'&&route.split('/').at(-2)==='runs'){
          window.nativeQaHoldRead=false;window.nativeQaReadHeld=true;await new Promise(resolve=>{window.nativeQaReleaseRead=resolve;});}
        if(window.nativeQaHoldStep&&route.endsWith('/command')&&init?.body&&JSON.parse(init.body).command==='singleStep'){
          window.nativeQaHoldStep=false;window.nativeQaStepHeld=true;await new Promise(resolve=>{window.nativeQaReleaseStep=resolve;});}
        if(window.nativeQaResetFault&&route.endsWith('/command')&&init?.body&&JSON.parse(init.body).command==='reset'){
          const value=await response.json();window.nativeQaResetHeld=true;await new Promise(resolve=>{window.nativeQaReleaseReset=resolve;});
          value.reset.idempotencyKey='stale_cached_intent';return new Response(JSON.stringify(value),{status:response.status,headers:response.headers});}return response;};
      addEventListener('error',e=>nativeQaErrors.push(String(e.error??e.message)));addEventListener('unhandledrejection',e=>nativeQaErrors.push(String(e.reason)));`},await page.resolveSessionId());
    if(shipping)await page.cdp.send('Page.addScriptToEvaluateOnNewDocument',{source:'('+installShippingLedger.toString()+')(('+recordShippingObservation.toString()+'));('+installShippingTransport.toString()+')();'},await page.resolveSessionId());
    await omowright.emulate(page,'desktop-1440');if(shipping)await page.cdp.send('Emulation.setDeviceMetricsOverride',{width:1366,height:900,deviceScaleFactor:1,mobile:false},await page.resolveSessionId());await page.goto(proxy.ready.url);
    const state=()=>page.evaluate(()=>({connection:document.body.dataset.connection,lifecycle:document.body.dataset.lifecycle,runId:document.body.dataset.runId,generation:Number(document.body.dataset.generation),step:Number(document.body.dataset.committedStep),
      config:!!document.querySelector('.configuration-panel'),runDisabled:document.querySelector('#run')?.disabled,notice:document.querySelector('#notice')?.textContent,
      error:document.querySelector('.configuration-panel [role=alert]')?.textContent,configState:document.querySelector('.configuration-panel output')?.dataset.state,
      focused:document.activeElement?.getAttribute('data-field'),posts:nativeQaTraffic.filter(t=>t.method==='POST').length,errors:nativeQaErrors}));
    await until(state,s=>s.connection==='connected'&&s.config,'actual main ready');
    await until(()=>page.evaluate(()=>document.body.dataset.nativeGeometry),v=>typeof v==='string'&&v.length===64,'actual main loads admitted canonical geometry');
    if(deferredMode&&!shipping)await page.evaluate(async()=>{const module=await import('/dist/native-qa-observer.js');window.nativeQaDeferredModule=module;
      window.nativeQaDeferred=module.installDeferred(window,{rawFetch:window.nativeQaOriginalFetch,records:window.nativeQaTraffic,assets:window.nativeQaAssets,recordTiming:window.nativeQaRecordTiming});});
    const observe=async label=>{const tree=omowright.compactSnapshot(await page.snapshot());await writeFile(out+'/'+label+'.snapshot.txt',tree);actions.push({action:'observe',label,tree});};
    const act=async(kind,selector,value)=>{
      if(shipping&&kind==='click'&&selector==='#run'){check(++applications<=shippingConfig.applicationMax,true,'registered application launch budget');}
      if(deferredMode&&kind==='click'&&selector==='#run')nativeLive=true;
      const observation=await timed('act.observe',selector,()=>page.evaluate(selector=>{const target=document.querySelector(selector);if(!target)return null;const rect=target.getBoundingClientRect();return {selector,tag:target.tagName,id:target.id,label:target.getAttribute('aria-label')??target.closest('label')?.textContent??target.textContent,disabled:target.matches(':disabled'),value:'value' in target?target.value:null,checked:'checked' in target?target.checked:null,busy:document.querySelector('#native-run-controls section')?.getAttribute('aria-busy'),runId:document.body.dataset.runId,generation:document.body.dataset.generation,committedStep:document.body.dataset.committedStep,box:{x:rect.x,y:rect.y,width:rect.width,height:rect.height}};},selector));
      assert.ok(observation,'observed actual target '+selector);actions.push({action:'observe-target',observation});
      await timed(deferredMode&&nativeLive?'testIO.target-enqueue':'testIO.target-write',selector,()=>json(out+'/observe-target-'+actions.length+'.json',observation));
      const box=await timed('act.bounding-box',selector,()=>page.locator(selector).boundingBox());assert.ok(box,'observed target '+selector);actions.push({action:kind,selector,value,box});
      await timed('act.action',selector,async()=>{if(kind==='fill')await page.locator(selector).fill(value);else if(kind==='select')await page.locator(selector).selectOption(value);else if(kind==='file')await page.locator(selector).setInputFiles(value);else if(kind==='press')await page.locator(selector).press(value);else await page.locator(selector).click();});};
    const field=name=>'[data-field="'+name+'"]';
    const capture=async name=>{await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const raw=await page.screenshot({type:'png'});assert.equal(raw.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
      const file=out+'/'+name+'.png';await writeFile(file,raw);const viewport=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio,overflow:document.documentElement.scrollWidth>innerWidth,sidebarOverflow:document.querySelector('.sidebar').scrollWidth>document.querySelector('.sidebar').clientWidth}));
      images.push({name,path:file,sha256:sha(raw),bytes:raw.length,width:raw.readUInt32BE(16),height:raw.readUInt32BE(20),viewport});check(viewport.overflow,false,name+' primary content reflows','visual');check(viewport.sidebarOverflow,false,name+' configuration diagnostics stay inside sidebar','visual');};
    // omowright's pipe reader re-concatenates and rescans its whole buffer per chunk, so one huge
    // returnByValue response costs O(n^2) in Node. Large results are serialized once in the page and pulled in bounded slices.
    // EXEC-REV-008: export stages and their transfer slices get their own per-command CDP bound; the global bound and
    // every other command keep CDP_COMMAND_MS. Run 8 stalled >600 s inside one export command with low heap.
    const stageEvaluate=async(fn,arg)=>{const sid=await page.resolveSessionId();
      const {result,exceptionDetails}=await page.cdp.send('Runtime.evaluate',{expression:'(function(){var __name=(t)=>t;return ('+fn.toString()+')('+JSON.stringify(arg??null)+');})()',returnByValue:true,awaitPromise:true,userGesture:false},sid,{timeoutMs:EXPORT_STAGE_CDP_MS});
      if(exceptionDetails)throw Error('B export stage evaluation failed: '+(exceptionDetails.exception?.description??exceptionDetails.text));return result.value;};
    const pullTransfer=async(label,length)=>{if(!Number.isSafeInteger(length)||length<0)throw Error('B chunked CDP transfer length invalid: '+label);const parts=[];let received=0;
      try{while(received<length){const part=await stageEvaluate(({offset,max})=>{const text=window.nativeQaTransfer;if(typeof text!=='string')throw Error('B chunked CDP transfer missing');
          let end=Math.min(text.length,offset+max);if(end<text.length){const code=text.charCodeAt(end-1);if(code>=0xd800&&code<=0xdbff)--end;}return text.slice(offset,end);},{offset:received,max:CDP_TRANSFER_CHARS});
        if(typeof part!=='string'||part.length===0)throw Error('B chunked CDP transfer stalled: '+label);parts.push(part);received+=part.length;}}
      catch(error){await Promise.race([page.evaluate(()=>{delete window.nativeQaTransfer;}),new Promise(r=>setTimeout(r,10000))]).catch(()=>{});throw error;}
      await stageEvaluate(()=>{delete window.nativeQaTransfer;});
      if(received!==length)throw Error('B chunked CDP transfer length mismatch: '+label);return JSON.parse(parts.join(''));};
    const traffic=()=>deferredMode?page.evaluate(()=>{window.nativeQaDeferred.traffic.assertComplete();return window.nativeQaDeferred.traffic.preview();}):page.evaluate(()=>nativeQaTraffic);
    const fullTraffic=()=>deferredMode?page.evaluate(()=>{const store=window.nativeQaDeferred.traffic;store.assertComplete();const stats=store.stats();if(stats.drained!==stats.queuedResponses||stats.pumped!==stats.queuedResponses||stats.activePumps!==0||stats.pendingPumps!==0)throw Error('Observer traffic remains undrained or pumping');window.nativeQaTransfer=window.nativeQaDeferredModule.stringifyEvidence(nativeQaTraffic);return window.nativeQaTransfer.length;}).then(length=>pullTransfer('full-traffic',length)):traffic();
    fullTrafficForB=fullTraffic;
    const admit=async label=>{if(shipping)check(++admissions<=shippingConfig.admissionMax,true,'registered admission attempt budget');const count=(await traffic()).filter(t=>t.method==='POST'&&t.route==='/api/v1/configurations').length;await act('click','[data-action=admit]');
      await until(state,s=>s.configState==='accepted'||!!s.error,label+' admission settles');const s=await state();check(s.error,'',label+' no admission error');
      const records=await traffic(),posts=records.filter(t=>t.method==='POST'&&t.route==='/api/v1/configurations');check(posts.length,count+1,label+' exactly one admission POST');
      const posted=posts.at(-1);check(posted.status,200,label+' actual native admission');check(posted.response.validation.simulationJobCreated,false,label+' admission creates no job');
      const readback=records.findLast(t=>t.route==='/api/v1/configurations/'+posted.response.configId);check(readback?.response,posted.response,label+' immutable GET equals POST');
      await json(out+'/'+label+'.admission.json',posted);return posted.response;};
    const readViewA=async label=>{const view=await timed('observer.readView-cdp',label,()=>page.evaluate(async()=>{
      const {NativeClient,parseJob}=await import('/dist/native-client.js');
      if(!window.nativeQaObserver){const client=new NativeClient('',fetch,window.nativeQaTiming,'test-observer');await client.connect();window.nativeQaObserver={client,runs:new Map()};}
      const observer=window.nativeQaObserver,id=document.body.dataset.runId,previous=observer.runs.get(id);let receipt;
      if(previous){
        const reset=nativeQaTraffic.findLast(t=>t.method==='POST'&&t.body?.command==='reset'&&t.body.runId===id&&t.status===200&&t.body.expectedGeneration===previous.job.status?.generation);
        if(reset)receipt={kind:'native',intent:reset.body,job:parseJob(reset.response)};
      }
      const current=await observer.client.read(id,previous??null,receipt);observer.runs.set(id,current);
      // Exact P bytes remain in native journals/SQLite and are SHA-checked by the SDK.
      // Avoid turning each Uint8Array into a huge CDP object of decimal byte keys.
      const references=artifacts=>artifacts.map(a=>({artifactId:a.artifactId,sha256:a.sha256,byteLength:a.bytes.length}));
      return {job:current.job,samples:current.samples,artifacts:references(current.artifacts),history:current.history?.map(h=>({generation:h.generation,samples:h.samples,artifacts:references(h.artifacts)}))};
    }));
      const pid=view.job.process?.pid,key=view.job.runId;if(typeof pid==='number'&&!nativePids.has(key)&&['ready','running','paused'].includes(view.job.state)){await register(pid,'native-'+key);nativePids.add(key);}
      views.push({label,view});await timed('testIO.readView-json-write',label,()=>json(out+'/'+label+'.view.json',view));
      if(timingEnabled&&['completed','cancelled','failed','unknown'].includes(view.job.state))retainBrowserTiming(await timed('observer.timing-transfer-after-terminal',label,
        ()=>page.evaluate(()=>({client:window.nativeQaTiming?.snapshot(),harness:window.nativeQaStageTiming}))));return view;};
    const bounded=(promise,label)=>Promise.race([promise.then(value=>({value}),error=>({error:error.message})),new Promise(r=>setTimeout(()=>r({error:label+' probe-timeout'}),DIAGNOSTIC_PROBE_MS))]);
    const heapSample=async()=>{const sample=await bounded(page.resolveSessionId().then(sid=>page.cdp.send('Runtime.getHeapUsage',{},sid)),'heap');return sample.error?{error:sample.error}:{usedBytes:sample.value.usedSize,totalBytes:sample.value.totalSize};};
    // Browser-level CDP still answers while a renderer is blocked or crashed, which separates a hang from a lost target.
    const browserDiagnostics=async()=>{const targets=await bounded(browser.cdp.send('Target.getTargets'),'targets'),processes=await bounded(browser.cdp.send('SystemInfo.getProcessInfo'),'processes');
      const pages=targets.value?.targetInfos?.filter(t=>t.type==='page').map(t=>({url:t.url,attached:t.attached}))??null,renderers=processes.value?.processInfo?.filter(p=>p.type==='renderer').map(p=>({id:p.id,cpuTime:p.cpuTime}))??null,
        all=processes.value?.processInfo?.map(p=>({type:p.type,id:p.id,cpuTime:p.cpuTime}))??null;
      return {summary:{pageTargets:pages?.length??targets.error,renderers:renderers?.length??processes.error,gpu:all?.filter(p=>String(p.type).toLowerCase()==='gpu').length??processes.error},pages,renderers,processes:all,targetsError:targets.error??null,processesError:processes.error??null};};
    // Browser-level samples while one export command is pending distinguish slow progress from a blocked page; they never touch the page.
    const stallWatch=(stage,runId)=>{let samples=0,stopped=false;const timer=setInterval(()=>{if(stopped||samples>=STALL_SAMPLE_MAX)return;++samples;
        browserDiagnostics().then(browserState=>{if(!stopped)exportDiagnostics.push({stage:'stall-sample',of:stage,runId,at:new Date().toISOString(),browser:browserState});}).catch(()=>{});},STALL_SAMPLE_MS);
      return ()=>{stopped=true;clearInterval(timer);};};
    flushDeferred=async(independentReadback,runId)=>{
      if(!deferredMode)return;
      if(deferredExportFailed)throw Error('B capture already failed; no capture retry');
      if(++deferredDrainCalls>12){deferredExportFailed=true;throw Error('B finite terminal drain count exceeded');}
      let dump;
      // EXEC-REV-006: each export stage is a separate CDP command and each part is serialized, pulled and released
      // separately, so no single renderer task builds the whole export string (run 6 hung after the independent read).
      const exportStage=async(stage,fn,arg)=>{memorySample('export-'+stage);exportDiagnostics.push({stage,runId:runId??'shutdown',at:new Date().toISOString(),heap:await heapSample()});
        const stop=stallWatch(stage,runId??'shutdown');try{
        const length=await timed('observer.deferred-export-'+stage,runId??'shutdown',()=>stageEvaluate(fn,arg));return length===null?null:await pullTransfer('deferred-export-'+stage,length);}finally{stop();memorySample('export-'+stage+'-end');}};
      try{
        await exportStage('independent-read',async({independentReadback,runId})=>{
          const module=window.nativeQaDeferredModule;window.nativeQaExportStage='independent-read';const ex=window.nativeQaExport={terminal:null,independentError:null,trafficError:null};
          if(independentReadback){try{
            const {NativeClient}=await import('/dist/native-client.js');
            if(!window.nativeQaObserver){const client=new NativeClient('',fetch,window.nativeQaTiming,'test-observer');await client.connect();window.nativeQaObserver={client,runs:new Map()};}
            const observer=window.nativeQaObserver,current=await observer.client.read(runId,observer.runs.get(runId)??null);observer.runs.set(runId,current);
            ex.terminal=module.cloneAccounted(module.projectView(current),module.LIMITS.viewPerChargeBytes).value;
          }catch(error){ex.independentError={name:error.name,message:error.message};}}
          return null;},{independentReadback,runId});
        await exportStage('traffic-flush',async()=>{window.nativeQaExportStage='traffic-flush';try{await window.nativeQaDeferred.traffic.flush({terminalConfirmed:true});}catch(error){window.nativeQaExport.trafficError={name:error.name,message:error.message};}return null;});
        const meta=await exportStage('serialize-meta',()=>{const state=window.nativeQaDeferred,ex=window.nativeQaExport;window.nativeQaExportStage='serialize-meta';
          ex.shipping=window.nativeQaShippingFetch?window.nativeQaTraffic.slice(window.nativeQaShippingExportCursor??0):[];if(window.nativeQaShippingFetch)window.nativeQaShippingExportCursor=window.nativeQaTraffic.length;
          ex.captures=state.views.entries();
          window.nativeQaTransfer=JSON.stringify({captureCount:ex.captures.length,shippingCount:ex.shipping.length,hasTerminal:ex.terminal!==null,independentError:ex.independentError,trafficError:ex.trafficError,realmId:state.realmId,views:state.views.stats(),traffic:state.traffic.stats(),timing:{client:window.nativeQaTiming?.snapshot(),harness:window.nativeQaStageTiming}});
          window.nativeQaExportStage='transfer-meta';return window.nativeQaTransfer.length;});
        const terminal=meta.hasTerminal?await exportStage('terminal',()=>{const ex=window.nativeQaExport;window.nativeQaExportStage='serialize-terminal';window.nativeQaTransfer=window.nativeQaDeferredModule.stringifyEvidence(ex.terminal);ex.terminal=null;window.nativeQaExportStage='transfer-terminal';return window.nativeQaTransfer.length;}):null;
        const captures=[];for(let index=0;index<meta.captureCount;++index)captures.push(await exportStage('capture',index=>{const ex=window.nativeQaExport;window.nativeQaExportStage='serialize-capture-'+index;
          window.nativeQaTransfer=window.nativeQaDeferredModule.stringifyEvidence(ex.captures[index]);ex.captures[index]=null;window.nativeQaExportStage='transfer-capture-'+index;return window.nativeQaTransfer.length;},index));
        const shippingEntries=[];for(let offset=0;offset<meta.shippingCount;offset+=SHIPPING_EXPORT_BATCH)shippingEntries.push(...await exportStage('shipping',({offset,count})=>{const ex=window.nativeQaExport;window.nativeQaExportStage='serialize-shipping-'+offset;
          window.nativeQaTransfer=window.nativeQaDeferredModule.stringifyEvidence(ex.shipping.slice(offset,offset+count));window.nativeQaExportStage='transfer-shipping-'+offset;return window.nativeQaTransfer.length;},{offset,count:SHIPPING_EXPORT_BATCH}));
        await exportStage('release',()=>{delete window.nativeQaExport;window.nativeQaExportStage='exported';return null;});
        if(captures.length!==meta.captureCount||shippingEntries.length!==meta.shippingCount)throw Error('B staged export part count mismatch');
        dump={shippingEntries,captures,terminal,independentError:meta.independentError,trafficError:meta.trafficError,realmId:meta.realmId,views:meta.views,traffic:meta.traffic,timing:meta.timing};
        await writeJson(out+'/export-diagnostics.json',exportDiagnostics);}catch(error){deferredExportFailed=true;
        // Bounded probe only labels the failure; it never retries the export.
        const stage=await Promise.race([page.evaluate(()=>window.nativeQaExportStage??'not-started').catch(e=>'probe-failed:'+e.message),new Promise(r=>setTimeout(()=>r('probe-timeout'),10000))]);
        const browserState=await browserDiagnostics(),gpuInfo=await bounded(browser.cdp.send('SystemInfo.getInfo'),'gpu-info');
        exportDiagnostics.push({stage:'failure',at:new Date().toISOString(),probe:stage,error:error.message,browser:browserState,gpu:gpuInfo.error?{error:gpuInfo.error}:{featureStatus:gpuInfo.value?.gpu?.featureStatus??null,driverBugWorkarounds:gpuInfo.value?.gpu?.driverBugWorkarounds?.length??null,devices:gpuInfo.value?.gpu?.devices??null}});
        await writeJson(out+'/export-diagnostics.json',exportDiagnostics).catch(()=>{});
        error.message=`deferred export failed at stage ${stage}: ${error.message}; browser ${JSON.stringify(browserState.summary)}`;throw error;}
      if(!deferredReports.has(dump.realmId)&&deferredReports.size===2){deferredExportFailed=true;throw Error('B document count exceeded');}
      deferredReports.set(dump.realmId,{views:dump.views,traffic:dump.traffic,independentError:dump.independentError,trafficError:dump.trafficError});
      try{if(shipping)for(const record of dump.shippingEntries){assert.ok(record.shippingId);assert.equal(shippingTraffic.has(record.shippingId),false);shippingTraffic.set(record.shippingId,record);}
        retainBrowserTiming(dump.timing);}catch(error){deferredExportFailed=true;throw error;}
      try{
        for(const captured of dump.captures){const handle=deferredHandles.get(captured.id);assert.ok(handle,'B observed reference exists before export');
          assert.equal(handle.label,captured.label,'B original observation label');
          Object.assign(handle.view,captured.view);deferredHelper.freezeData(handle.view);handle.exported=true;
          await timed('testIO.deferred-view-write',captured.label,()=>writeJson(out+'/'+captured.label+'.view.json',handle.view));
          if(dump.terminal){for(const history of captured.view.history??[{generation:captured.view.job.status.generation,samples:captured.view.samples}]){
            const authority=dump.terminal.history.find(entry=>entry.generation===history.generation);assert.ok(authority,'B independent terminal generation exists');
            check(history.samples,authority.samples.slice(0,history.samples.length),'B captured live prefix matches independent terminal native read '+captured.label+'/g'+history.generation,'binding');}}
        }
        if(dump.independentError||dump.trafficError||dump.views.incomplete||dump.traffic.incomplete||dump.traffic.drained!==dump.traffic.queuedResponses||dump.traffic.pumped!==dump.traffic.queuedResponses||dump.traffic.activePumps!==0||dump.traffic.pendingPumps!==0)throw Error('B observer evidence incomplete: '+JSON.stringify({independent:dump.independentError,traffic:dump.trafficError,views:dump.views.incomplete}));
        const acknowledged=await page.evaluate(ids=>{const state=window.nativeQaDeferred;state.views.acknowledge(ids);return {views:state.views.stats(),traffic:state.traffic.stats()};},dump.captures.map(entry=>entry.id));
        deferredReports.set(dump.realmId,{...acknowledged,independentError:null,trafficError:null});
        deferredSampleChecks.flush(check,{terminalConfirmed:true});
        await timed('testIO.deferred-files-write','terminal',()=>deferredFiles.flush(writeFile,{terminalConfirmed:true}));
      }catch(error){deferredExportFailed=true;throw error;}
    };
    const readViewB=async label=>{
      const boundary=await page.evaluate(()=>{const view=window.nativeQaGetAcceptedView?.();if(!view)throw Error('B actual accepted view unavailable');return {runId:view.job.runId,pid:view.job.process?.pid,state:view.job.state};});
      if(typeof boundary.pid==='number'&&!nativePids.has(boundary.runId)&&['ready','running','paused'].includes(boundary.state)){await register(boundary.pid,'native-'+boundary.runId);nativePids.add(boundary.runId);}
      if(viewCount>=24){deferredCaptureErrors.push({stage:'live-view-cap',message:'B live view count exceeded'});throw Error('B live view count exceeded');}
      const observed=await timed('observer.live-view-receipt',label,()=>page.evaluate(({label,remainingCount,remainingBytes})=>{
        const view=window.nativeQaGetAcceptedView?.();if(!view)throw Error('B actual accepted view unavailable');
        const start=performance.now(),receipt=window.nativeQaDeferred.views.capture(label,view,{remainingCount,remainingBytes});
        window.nativeQaRecordTiming('observer.live-immutable-copy',start,{runId:view.job.runId,generation:view.job.status?.generation,chargeBytes:receipt.chargeBytes});return receipt;
      },{label,remainingCount:24-viewCount,remainingBytes:deferredHelper.LIMITS.viewChargeBytes-viewChargeBytes}));
      assert.equal(observed.job.runId,boundary.runId,'B early owned PID belongs to the captured accepted view');++viewCount;viewChargeBytes+=observed.chargeBytes;
      const view={job:observed.job,artifacts:observed.artifacts,history:observed.history};
      const entry={label,view,observation:{id:observed.id,capturedAtMs:observed.capturedAtMs,realmId:observed.realmId,chargeBytes:observed.chargeBytes,source:'actual accepted GUI view copied at observation; not reconstructed later'}};
      deferredHandles.set(observed.id,entry);views.push(entry);
      if(['completed','cancelled','failed','unknown'].includes(view.job.state)){nativeLive=false;await flushDeferred(true,view.job.runId);}
      return view;
    };
    const readView=deferredMode?readViewB:readViewA;
    const compareSamples=(after,before,name)=>{if(deferredMode)deferredSampleChecks.enqueue(after,before,name);else check(after.samples,before.samples,name);};
    const cmd=async(command,expected)=>{
      const before=(await traffic()).filter(t=>t.method==='POST'&&t.route.endsWith('/command')).length;
      await act('click','[data-command="'+command+'"]');
      const completed=await timed('command.POST-wait',command,()=>until(async()=>{const posts=(await traffic()).filter(t=>t.method==='POST'&&t.route.endsWith('/command'));return posts.length>before?posts.at(-1):null;},Boolean,command+' actual POST completes'));
      check(completed.body.command,command,command+' actual command intent');check(completed.status,200,command+' actual native/service acceptance');
      await timed('command.lifecycle-wait',completed.body.idempotencyKey,()=>until(state,s=>Array.isArray(expected)?expected.includes(s.lifecycle):s.lifecycle===expected,command+' acknowledged lifecycle'));
      await timed('command.aria-idle-wait',completed.body.idempotencyKey,()=>until(()=>page.evaluate(()=>document.querySelector('#native-run-controls section').getAttribute('aria-busy')),v=>v==='false','control confirmation settled'));
      check(await page.evaluate(()=>document.querySelector('#native-run-controls output').textContent.includes('结果未知')),false,command+' matched readback is confirmed');};
    let downloadOff=[],downloadStarts=[],downloadProgress=new Map(),independentClient,independentSerial=0;
    const downloadRoot=path.join(out,'downloads'),originalRoot=path.join(out,'independent-originals');
    if(shipping){
      await mkdir(downloadRoot);await mkdir(originalRoot);
      await page.cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloadRoot,eventsEnabled:true});
      downloadOff=[page.cdp.on('Browser.downloadWillBegin',event=>{if(downloadStarts.length>=64)throw Error('download event bound');downloadStarts.push(event);}),page.cdp.on('Browser.downloadProgress',event=>downloadProgress.set(event.guid,event))];
      const {NativeClient}=await import(pathToFileURL(build+'/dist/native-client.js'));
      const independentRealm=randomUUID().replaceAll('-','');
      independentClient=new NativeClient(proxy.ready.url,async(input,init)=>{
        const headers=new Headers(init?.headers),id='n'+independentRealm+'_'+(++independentSerial);headers.set('X-Task15-Shipping-Id',id);
        const response=await fetch(input,{...init,headers}),url=new URL(String(input),proxy.ready.url);
        if(url.pathname.startsWith('/api/v1/')&&url.pathname!=='/api/v1/session'){
          const raw=Buffer.from(await response.clone().arrayBuffer());assert.ok(raw.length<=1048576);assert.ok(originalRecords.length<4096);
          const originalPath=path.join(originalRoot,id+'.response.bin');await writeFile(originalPath,raw,{flag:'wx'});
          originalRecords.push({shippingId:id,route:url.pathname+url.search,method:init?.method??'GET',status:response.status,body:init?.body?JSON.parse(init.body):null,
            response:JSON.parse(raw),responseBodyBytes:raw.length,responseBodySha256:sha(raw),bodyDeferred:false,originalPath});
        }return response;
      });await independentClient.connect();
    }
    const metrics=()=>page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio,scale:visualViewport?.scale??1,outerWidth,outerHeight}));
    const shippingMatrix=async label=>{
      if(!shipping){await capture(label);return;}
      const sid=await page.resolveSessionId();await page.cdp.send('Emulation.clearDeviceMetricsOverride',{},sid);
      const {windowId}=await page.cdp.send('Browser.getWindowForTarget',{},sid);
      const accelerator=async name=>{for(const event of browserZoomAcceleratorEvents(name))await page.cdp.send('Input.dispatchKeyEvent',event,sid);};
      for(const [width,height]of [[1366,900],[1920,1080]]){
        await accelerator('Control+0');const frame=await metrics();
        await page.cdp.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'normal',width:width+frame.outerWidth-frame.width,height:height+frame.outerHeight-frame.height}});
        for(const theme of ['light','dark'])for(const zoom of [1,2]){
          await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},sid);
          await accelerator('Control+0');await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const base=await metrics();check(base.dpr,1,'Ctrl+0 restores 100% browser zoom '+width+'/'+theme,'visual');
          check([Math.round(base.width*base.dpr),Math.round(base.height*base.dpr)],[width,height],'actual viewport at 100% '+width+'/'+height,'visual');
          if(zoom===2)for(let i=0;i<5;i++)await accelerator('Control+=');
          await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const actual=await metrics();verifyGenuineZoom(base,actual,zoom);
          matrixScenarios.push({label,width,height,theme,zoom,base,actual});
          for(const position of ['scene','physics','telemetry','end']){await page.evaluate(position=>position==='end'?scrollTo(0,document.documentElement.scrollHeight):document.querySelector(position==='scene'?'#scene':position==='physics'?'#native-physics':'#native-telemetry').scrollIntoView({block:'start'}),position);
            await capture(label+'-'+width+'-'+theme+'-zoom'+zoom+'-'+position);const image=images.at(-1);check([image.width,image.height],[width,height],'actual physical viewport PNG '+image.name,'visual');image.zoom={requested:zoom,base,actual,mechanism:'Browser window bounds + Chrome browser zoom accelerators Ctrl+0/Ctrl+= as raw Windows key events (VK 48/187) via CDP Input.dispatchKeyEvent; no DPR/page-scale substitute'};}
        }
      }
      await accelerator('Control+0');await page.cdp.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'normal',width:1366,height:900}});
    };
    const downloadExport=async(label,sideId='A')=>{
      const current=await page.evaluate(()=>({runId:document.body.dataset.runId,generation:Number(document.body.dataset.generation),step:Number(document.body.dataset.committedStep)}));
      await act('select','select[aria-label="原生导出侧"]',sideId);await act('click','[data-export-action="context"]');
      await until(()=>page.evaluate(()=>document.querySelector('#native-export output').dataset.exportState),state=>state==='ready'||state==='error','actual export context',EXPORT_SETTLE_MS);
      check(await page.evaluate(()=>document.querySelector('#native-export output').dataset.exportState),'ready','eligible actual export context '+label);
      const before=(await traffic()).filter(record=>record.method==='POST'&&record.route.endsWith('/exports')).length;
      await act('click','[data-export-action="create"]');await until(()=>page.evaluate(()=>document.querySelector('#native-export output').dataset.exportState),s=>s==='complete'||s==='error','actual native export settles',EXPORT_COMPLETE_MS);
      check(await page.evaluate(()=>document.querySelector('#native-export output').dataset.exportState),'complete','actual native export complete/partial '+label);
      const records=(await traffic()).filter(record=>record.method==='POST'&&record.route.endsWith('/exports'));check(records.length,before+1,'one explicit native export intent '+label);
      const receipt=records.at(-1).response;check([receipt.runId,receipt.generation,receipt.sideId,receipt.acceptedStep],[current.runId,current.generation,sideId,current.step],'actual export source tuple '+label);
      const reread=await independentClient.readExport(receipt.runId,receipt.exportId);check({...reread,apiVersion:'workbench-export-v1',kind:'nativeExportReceipt',scientificStatus:'unvalidated'},receipt,'immutable original receipt via independent client '+label);
      check(receipt.artifacts.length,3,'three actual native export artifacts '+label);
      const files=[];
      for(const descriptor of receipt.artifacts){
        const selector='#native-export a[data-export-artifact="'+descriptor.artifactId+'"]',anchor=await page.evaluate(selector=>{const e=document.querySelector(selector);return e?{href:e.href,filename:e.download,hash:e.dataset.sha256}:null;},selector);assert.ok(anchor);check(anchor.hash,descriptor.sha256,'actual download link hash '+descriptor.artifactId);
        const first=downloadStarts.length;await act('click',selector);const began=await until(()=>downloadStarts.slice(first).find(e=>e.suggestedFilename===anchor.filename),Boolean,'actual browser download event');
        await until(()=>downloadProgress.get(began.guid),e=>e?.state==='completed'||e?.state==='canceled','actual browser saved download');check(downloadProgress.get(began.guid).state,'completed','browser download completed '+descriptor.artifactId);
        assert.match(began.guid,/^[A-Za-z0-9-]+$/);const savedPath=path.join(downloadRoot,began.guid),saved=await readFile(savedPath);
        const original=await independentClient.exportBytes(reread,reread.artifacts.find(a=>a.artifactId===descriptor.artifactId));
        check(saved,Buffer.from(original),'actual saved file equals independent original bytes '+descriptor.artifactId,'binding');check(saved.length,descriptor.bytes,'actual download size '+descriptor.artifactId);check(sha(saved),descriptor.sha256,'actual download SHA256 '+descriptor.artifactId);
        const independentPath=path.join(originalRoot,descriptor.artifactId+'.bin');await writeFile(independentPath,original);files.push({descriptor,savedPath,independentPath,savedSha256:sha(saved),savedBytes:saved.length,browserEvent:began,progress:downloadProgress.get(began.guid),suggestedFilename:anchor.filename});
      }
      shippingDownloads.push({label,receipt,files});await json(out+'/downloads.json',shippingDownloads);return receipt;
    };
    const checkGuiHistory=async label=>{
      const observed=await page.evaluate(()=>{window.nativeQaShippingLedger.scan();const view=window.nativeQaGetAcceptedView(),key={runId:view.job.runId,generation:Number(document.querySelector('#native-generation').value)||view.job.status.generation};return {key,entries:window.nativeQaShippingLedger.entries,incomplete:window.nativeQaShippingLedger.incomplete,panels:Array.from(document.querySelectorAll('[data-history-kind]')).map(p=>({kind:p.dataset.historyKind,side:p.dataset.side,runId:p.dataset.runId,generation:Number(p.dataset.generation),retained:Number(p.dataset.retained),thermalRetained:Number(p.dataset.thermalRetained),series:Array.from(p.querySelectorAll('g[data-channel]')).map(g=>({channel:g.dataset.channel,points:JSON.parse(g.dataset.points),clip:g.getAttribute('clip-path')}))}))};});
      check(observed.incomplete,null,'compact actual accepted ledger complete '+label);const lengths=[];
      for(const side of ['A','B']){
        const expected=expectedGuiHistory(observed.entries,{...observed.key,side}),card=observed.panels.find(p=>p.kind==='card120'&&p.side===side),plot=observed.panels.find(p=>p.kind==='speedplot600'&&p.side===side);
        if(!card&&!plot){check(expected.card.length,0,'no fabricated side '+side);continue;}
        check([card.runId,card.generation,plot.runId,plot.generation],[observed.key.runId,observed.key.generation,observed.key.runId,observed.key.generation],'actual history scope '+side);
        check(card.retained,expected.card.length,'Card FIFO120 retention '+label+'/'+side);check(plot.retained,expected.speeds.length,'SpeedPlot FIFO600 retention '+label+'/'+side);check(plot.thermalRetained,expected.heat.length,'independent thermal FIFO600 '+label+'/'+side);
        check(card.series.find(s=>s.channel==='speedKmh')?.points.map(p=>p.value)??[],expected.card,'Card vector values from actual observation ledger '+label+'/'+side);
        const left=Math.max(0,(expected.speeds.at(-1)?.timeS??0)-20),speeds=expected.speeds.filter(p=>p.timeS>=left).map(p=>({xFraction:(p.timeS-left)/20,value:p.speedKmh}));
        check(plot.series.find(s=>s.channel==='speedKmh').points,speeds,'SpeedPlot exact time-spacing and km/h '+label+'/'+side);
        for(const channel of ['frontC','rearC','engineC']){
          const series=plot.series.find(s=>s.channel===channel);assert.ok(series);check(series.points,expected.heat.filter(p=>p.timeS>=left).map(p=>({xFraction:(p.timeS-left)/20,value:p[channel]})),'native thermal C values '+label+'/'+side+'/'+channel);
          check(series.clip,'url(#speedplot-clip-'+side+')','actual thermal SVG clip '+label+'/'+side+'/'+channel);
        }
        lengths.push(expected.speeds.length);
      }
      await json(out+'/'+label+'.accepted-history.json',observed);return {observed,lengths};
    };
    const collectCadence=async()=>{
      const began=performance.now();
      for(let i=0;i<611;i++){
        const before=await page.evaluate(()=>{window.nativeQaShippingLedger.scan();const e=document.querySelector('[data-command=singleStep]'),v=window.nativeQaGetAcceptedView();return {disabled:e.disabled,runId:v.job.runId,generation:v.job.status.generation,step:v.job.status.acceptedStep};});assert.equal(before.disabled,false);
        const due=began+i*shippingConfig.cadenceIntervalMs;if(performance.now()<due)await delay(due-performance.now());
        const faultsBefore=await page.evaluate(()=>window.nativeQaTransportFaults.length);
        const controlState=()=>page.evaluate(()=>({busy:document.querySelector('#native-run-controls section').getAttribute('aria-busy'),step:Number(document.body.dataset.committedStep),
          faults:window.nativeQaTransportFaults.length,overflow:window.nativeQaTransportFaultOverflow,status:document.querySelector('#native-run-controls section output').textContent}));
        await page.locator('[data-command=singleStep]').click();
        let settled=await until(controlState,s=>s.busy==='false'&&(s.step===before.step+1||s.faults>faultsBefore),'actual serial GUI step '+i);
        let seen=faultsBefore;
        while(settled.step!==before.step+1){
          check(settled.overflow,false,'transport fault record bound');
          const faults=await page.evaluate(([from,to])=>window.nativeQaTransportFaults.slice(from,to),[seen,settled.faults]);seen=settled.faults;
          check(faults.every(f=>f.method==='GET'),true,'only read transport faults are recoverable (a failed POST is never retried)');
          check(settled.status.includes('结果未知'),true,'product exposes unknown outcome after transport fault');
          check(transportRecoveries.length<TRANSPORT_RECOVERY_MAX,true,'bounded transport recovery count');
          transportRecoveries.push({index:i,beforeStep:before.step,faults,status:settled.status,atMs:performance.now()});actions.push({action:'transport-fault-readonly-refresh',index:i,faults:faults.map(f=>f.id),atMs:performance.now()});
          await page.locator('#native-run-controls [data-action=refresh]').click();
          settled=await until(controlState,s=>s.busy==='false'&&((s.step===before.step+1&&!s.status.includes('结果未知'))||s.faults>seen),'read-only refresh after transport fault '+i);
        }
        await page.evaluate(()=>window.nativeQaShippingLedger.scan());actions.push({action:'actual-cadence-step',index:i,atMs:performance.now(),...before});
        if(i===130)await checkGuiHistory('cadence131');
      }
      const history=await checkGuiHistory('cadence611');
      for(const side of ['A','B']){
        const times=history.observed.entries.filter(e=>e.runId===history.observed.key.runId&&e.generation===history.observed.key.generation).map(e=>e.sides.find(s=>s.id===side)?.motion.timeS).filter(t=>typeof t==='number');
        const count=new Set(times).size;cadenceDistinct=side==='A'?count:Math.min(cadenceDistinct,count);check(count>=611,true,'611 actual distinct accepted refreshes in one tuple/'+side);
      }
      check(history.lengths,[600,600],'both actual SpeedPlot tails600 reached');return history;
    };
    check((await state()).posts,0,'default main initialization has zero POSTs');check((await state()).runDisabled,true,'unadmitted draft cannot create a run');await capture('main-initial');
    await until(()=>page.evaluate(()=>document.querySelector('#native-display-status')?.textContent),v=>v?.includes('显示已核验')||v?.includes('unavailable'),'display admission settles');
    await json(out+'/display-controls.json',await page.evaluate(()=>({status:document.querySelector('#native-display-status')?.textContent,groups:Array.from(document.querySelectorAll('[data-display-group]')).map(c=>({group:c.dataset.displayGroup,disabled:c.disabled,checked:c.checked,label:c.parentElement?.textContent,title:c.title})),metadata:document.querySelector('#native-display-metadata')?.textContent})));
    await page.evaluate(()=>document.querySelector('#native-scene-panel').scrollIntoView());await capture('task14-native-display-controls');
    await json(out+'/presentation-dependency.json',await page.evaluate(()=>({
      nativeDisplayStatus:document.querySelector('#native-display-status')?.textContent,
      nativeGroups:Array.from(document.querySelectorAll('[data-display-group]')).map(e=>e.dataset.displayGroup),
      airflowControlPresent:Array.from(document.querySelectorAll('#native-scene-panel input,#native-scene-panel button,#native-scene-panel select')).some(e=>/airflow|smoke|tunnel/i.test(e.id+' '+e.getAttribute('data-field')+' '+e.getAttribute('data-display-action'))),
      visibleText:document.querySelector('#native-scene-panel')?.innerText.slice(0,5000),
      affectedRows:['QTP-0504','QTP-0749','QTP-0755'],
      scope:'Native admission and separately labeled illustrative display controls; no CFD or scientific claim.'
    })));

    if(task===14&&selected!=='corpus'){
      const noNavPosts=(await state()).posts;
      for(const [id,pageName,target]of [['QTP-0016','overview','.identity-strip'],['QTP-0025','configuration','.configuration-panel'],['QTP-0026','view','#native-scene-panel'],['QTP-0027','results','#native-telemetry'],['QTP-0028','evidence','#check-list']]){
        await page.evaluate(()=>scrollTo(0,0));await act('click','[data-workspace-page="'+pageName+'"]');
        check(await page.evaluate(()=>document.body.dataset.workspacePage),pageName,id+': actual selected workspace page');
        check(await page.evaluate(selector=>document.activeElement===document.querySelector(selector),target),true,id+': focus restored to actual content');
        await json(out+'/'+id+'.navigation.json',await page.evaluate(()=>({page:document.body.dataset.workspacePage,focus:document.activeElement?.id||document.activeElement?.className,text:document.activeElement?.textContent.slice(0,1000)})));await capture(id+'-navigation');
      }
      await page.evaluate(()=>scrollTo(0,0));await act('click','#native-workspace-toggle');
      check(await page.evaluate(()=>document.querySelector('.sidebar').hidden),true,'QTP-0017: workspace sidebar actually hides');await capture('QTP-0017-hidden');await act('click','#native-workspace-toggle');
      check(await page.evaluate(()=>document.querySelector('.sidebar').hidden),false,'QTP-0017: workspace sidebar restores');
      await act('press','[data-field=massKg]','Control+f');check((await state()).focused,'search','QTP-0176: global shortcut focuses enabled search');
      await act('fill','[data-field=search]','pressure');const filtered=await page.evaluate(()=>Array.from(document.querySelectorAll('.configuration-panel .field-group input[type=number]')).filter(c=>c.getClientRects().length>0).map(c=>c.dataset.field));
      check(filtered,['tirePressurePa'],'QTP-0039: search actually filters parameter rows');await capture('QTP-0039-filter');await act('fill','[data-field=search]','');
      for(const [key,pageName]of [['1','configuration'],['2','view'],['3','results'],['4','evidence']]){await act('press','#native-workspace-toggle','Control+'+key);check(await page.evaluate(()=>document.body.dataset.workspacePage),pageName,'QTP-0175: Ctrl+'+key+' selects '+pageName);}
      await act('press','#native-workspace-toggle','F1');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),true,'QTP-0177: F1 opens real help dialog');await capture('QTP-0177-help');
      await act('press','#native-keyboard-help button','Escape');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),false,'QTP-0177: Escape dismisses help');
      for(const id of ['QTP-0016','QTP-0017','QTP-0025','QTP-0026','QTP-0027','QTP-0028','QTP-0039','QTP-0175','QTP-0176','QTP-0177'])check((await state()).posts,noNavPosts,id+': navigation and keyboard have zero POSTs');
      await page.evaluate(()=>scrollTo(0,0));await act('click','[data-workspace-page=configuration]');
    }

    if(task===14&&selected==='happy'){
      await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');
      for(const preset of ['acceleration','coast','brake','turn','crosswind']){await act('select',field('scenario'),preset);await admit('preset-'+preset);}
      await act('select',field('scenario'),'acceleration');
      for(const road of ['dry','wet','snow','ice']){await act('select',field('road'),road);const a=await admit('road-'+road);check(a.nativeReadback.sides[0].options['--road'],road,'native consumed road '+road);}
      for(const [model,power]of [['extended','electric'],['legacy','electric'],['legacy','combustion']]){await act('select',field('model'),model);await act('select',field('powertrain'),power);const a=await admit(model+'-'+power);check(a.nativeReadback.model,model,'native model '+model);}
      await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');
      const edits={durationS:'2',stepS:'0.01',massKg:'1650',throttle:'0.45',brake:'0.05',initialSpeedMps:'7',windMps:'3',roadGrade:'5',dragAreaM2:'0.72',
        payloadKg:'50',ambientTemperatureK:'25',altitudeM:'100',accessoryPowerW:'100',initialEngineTemperatureK:'60',initialTireTemperatureK:'25',tirePressurePa:'280'};
      for(const [name,value] of Object.entries(edits))await act('fill',field(name),value);
      const explicit=await admit('explicit-units');
      for(const [name,value] of Object.entries({durationS:2,stepS:.01,massKg:1650,throttle:.45,brake:.05,initialSpeedMps:7,windMps:3,roadGrade:.05,dragAreaM2:.72,payloadKg:50,
        ambientTemperatureK:298.15,roadTemperatureK:298.15,altitudeM:100,accessoryPowerW:100,initialEngineTemperatureK:333.15,initialTireTemperatureK:298.15,tirePressurePa:280000}))
        check(explicit.inputs.parameters[name].value,value,'actual SI input '+name);
      check(explicit.nativeReadback.sides[0].options['--tire-pressure-pa'],'280000','QTP-0070: actual native pressure consumes independent 280 kPa input');
      check(explicit.inputs.parameters.massKg.selection,'explicit','explicit default intent survives native admission');
      await act('fill',field('roadGrade'),'0');await act('fill',field('steerAngleRad'),'3');await act('fill',field('crossWindMps'),'4');
      const planar=await admit('explicit-planar');check(planar.inputs.parameters.crossWindMps.value,4,'independent native sidewind');
      check(planar.inputs.parameters.steerAngleRad.value,3*Math.PI/180,'steering degrees convert exactly once');
      await act('fill',field('steerAngleRad'),'0');await act('fill',field('crossWindMps'),'0');
      for(const mode of ['same','experiment']){await act('select',field('pair'),mode);if(mode==='experiment'){await act('fill',field('pairA'),'0.4');await act('fill',field('pairB'),'0.9');}
        const a=await admit('pair-'+mode);check(a.nativeReadback.sides.map(s=>Number(s.options['--drag-area-m2'])),mode==='same'?[.72,.72]:[.4,.9],'actual A/B native consumption '+mode);}
      await act('select',field('pair'),'single');
      const original=await readFile(root+'/tests/data/dynamic-d1.json');
      for(const version of [1,2,'optionals']){let bytes=original;
        if(version===2){const c=JSON.parse(original.toString('utf8').replaceAll('des004-synthetic-only','generic-rwd-epa-honda-l15b7-tier2-rate-v1'));c.schema='vehicle-dynamic-fuel-config-2';
          const rate=c.fuelModel.bsfc;delete c.fuelModel.bsfc;delete rate.bsfcKgJ;rate.fuelRateKgS=[.001,.002,.003,.005];rate.source.originalUnits='rad/s;N*m;K;kg/s';rate.source.siUnits=rate.source.originalUnits;c.fuelModel.directRate=rate;bytes=Buffer.from(JSON.stringify(c)+'\n');}
        if(version==='optionals'){const c=JSON.parse(original.toString('utf8')),back=JSON.parse(await readFile(root+'/tests/data/dynamic-d2.json','utf8'));
          c.fuelModel.dfco=back.fuelModel.dfco;c.dfcoControl=back.dfcoControl;
          const source={...c.fuelModel.bsfc.source,siUnits:'rad/s;W;K;kg/s',originalUnits:'rad/s;W;K;kg/s'};
          c.fuelModel.idle={idleSpeedRadS:61,accessoryAxisW:[0,500],fuelRateKgS:[.0002,.0003],temperatureK:[330,365],source};bytes=Buffer.from(JSON.stringify(c)+'\n');}
        const file=build+'/dynamic-'+version+'.json';await writeFile(file,bytes);await act('select',field('model'),'dynamic');await act('file',field('dynamic'),file);
        await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),value=>value.includes(sha(bytes)),'dynamic raw hash visible');
        const a=await admit('dynamic-'+version);check(a.nativeReadback.dynamic.rawSha256,sha(bytes),'actual dynamic raw bytes '+version);
        const leaves=[];const visit=(input,observed,pointer='')=>{if(input!==null&&typeof input==='object'){for(const [key,value]of Object.entries(input))visit(value,observed[key],pointer+'/'+key);}
          else{check(observed,input,'actual native dynamic leaf '+version+pointer);leaves.push({pointer,input,observed,passed:observed===input});}};
        visit(JSON.parse(bytes.toString('utf8')),a.nativeReadback.dynamic.configuration);await json(out+'/dynamic-'+version+'.leaves.json',leaves);
      }
    }
    if(task===14&&process.env.TASK14_CORPUS_MODULE){const corpus=await import(pathToFileURL(process.env.TASK14_CORPUS_MODULE));await corpus.run({page,act,field,admit,state,until,check,capture,json,build,out});}
    await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');await act('fill',field('durationS'),'20');await act('fill',field('stepS'),'0.001');
    if(task===15){for(const [name,value]of Object.entries({initialSpeedMps:'7',windMps:'-2',roadGrade:'5',steerAngleRad:'0',crossWindMps:'0'}))await act('fill',field(name),value);}
    const admission=await admit('lifecycle-base');check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,0,'all configuration activity creates no run');
    if(task===15&&selected==='failure'){
      const beforeMissing=(await state()).posts;
      await act('fill',field('massKg'),'');await act('click','[data-action=admit]');
      check((await state()).posts,beforeMissing,'QTP-0739: missing mass is rejected before any native command');
      check((await state()).runDisabled,true,'QTP-0744: missing parameter cannot create a run');
      check((await state()).focused,'massKg','QTP-0729: missing parameter focuses its actual diagnostic');
      await capture('task15-missing-mass-retains-admission');await act('click','[data-action=restore]');
    }
    if(task===14&&selected==='failure'){
      await act('fill',field('roadGrade'),'5');await act('select',field('model'),'dynamic');
      const dynamicGradeFile=build+'/dynamic-grade.json';await writeFile(dynamicGradeFile,await readFile(root+'/tests/data/dynamic-d1.json'));
      await act('file',field('dynamic'),dynamicGradeFile);await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),v=>v.includes('已导入'),'dynamic grade source imported');
      await act('click','[data-action=admit]');await until(state,s=>s.configState==='accepted'||!!s.error,'dynamic grade decision');
      await capture('dynamic-grade-decision');await json(out+'/dynamic-grade-state.json',await state());
      check((await state()).configState,'rejected','QTP-0063: nonzero grade cannot silently enter the dynamic model');
      check((await state()).runDisabled,true,'QTP-0063: rejected dynamic grade cannot create a job');
      await act('select',field('model'),'extended');await act('fill',field('roadGrade'),'0');await act('click','[data-action=restore]');
      const beforePosts=(await state()).posts;
      await act('fill',field('massKg'),'');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'invalid numeric draft sends no POST');check((await state()).focused,'massKg','invalid numeric focuses labelled field');
      check((await state()).runDisabled,true,'changed invalid draft cannot use retained admission');await capture('invalid-mass-keyboard-focus');
      await act('click','[data-action=restore]');check((await state()).runDisabled,false,'explicit restore recovers admitted draft without POST');
      await act('fill',field('roadGrade'),'5');await act('fill',field('steerAngleRad'),'2');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'grade plus steering rejects before transport');check((await state()).focused,'roadGrade','grade plus steering focuses slope error');await capture('invalid-grade-steering');
      await act('click','[data-action=restore]');
      await act('fill',field('roadGrade'),'5');await act('fill',field('crossWindMps'),'4');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'grade plus sidewind rejected without POST');check(Boolean((await state()).error),true,'invalid combination has a visible diagnosis');
      await act('click','[data-action=restore]');
      const rejected=await page.evaluate(async inputs=>{const {NativeClient}=await import('/dist/native-client.js');const c=new NativeClient();await c.connect();const results=[];
        for(const kind of ['missing-unit','mapped-aero']){const draft=structuredClone(inputs);draft.requestId=crypto.randomUUID();draft.idempotencyKey=crypto.randomUUID();
          if(kind==='missing-unit')delete draft.parameters.massKg.unit;else {draft.mappedAero=true;draft.parameters.roadGrade.value=.05;}
          try{await c.configure(draft,AbortSignal.timeout(15000));results.push({kind,accepted:true});}catch(error){results.push({kind,code:error.code});}}
        return results;},admission.inputs);
      check(rejected.every(row=>typeof row.code==='string'&&row.code.length>0),true,'actual service rejects malformed unit and unsupported mapped input');
      check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,0,'invalid configuration cases create zero jobs');await json(out+'/configuration-rejections.json',rejected);
      await act('select',field('model'),'dynamic');
      const nanRaw=(await readFile(root+'/tests/data/dynamic-d1.json','utf8')).replace(/("massKg"\s*:\s*)[0-9.]+/,'$1NaN');assert.ok(nanRaw.includes(':NaN')||nanRaw.includes(': NaN'));
      const nanFile=build+'/nonfinite-dynamic.json';await writeFile(nanFile,nanRaw);await act('file',field('dynamic'),nanFile);
      await until(state,s=>s.error.includes('InvalidJson'),'NaN file visible rejection');check((await state()).focused,'dynamic','nonfinite JSON focuses imported file');await capture('invalid-dynamic-nan');
      const noUnits=JSON.parse(await readFile(root+'/tests/data/dynamic-d1.json','utf8'));delete noUnits.chassis.source.siUnits;
      const noUnitsFile=build+'/missing-units-dynamic.json';await writeFile(noUnitsFile,JSON.stringify(noUnits));await act('file',field('dynamic'),noUnitsFile);
      await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),v=>v.includes('missing-units-dynamic.json'),'missing-unit source imported');
      await act('click','[data-action=admit]');await until(state,s=>!!s.error,'native missing-unit rejection visible');
      check((await state()).configState,'rejected','actual native missing-unit error marks draft rejected');
      check(await page.evaluate(()=>document.activeElement?.id),'configuration-error','actual native rejection focuses visible alert');
      check((await state()).runDisabled,true,'missing-unit source cannot create a native job');check((await state()).error.includes('InvalidInput: prepareDynamic: dynamic JSON: missing field: siUnits'),true,'QTP-0728: actual native unit diagnostic reaches visible UI');await capture('invalid-dynamic-missing-units');
      await act('click','[data-action=restore]');

    }
    const countsScript="import json,sqlite3,sys;from pathlib import Path;db=sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True);print(json.dumps({'integrity':db.execute('PRAGMA integrity_check').fetchone()[0],'counts':{table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('application_jobs','runs','batches')}}));db.close()";
    const zeroJobs=JSON.parse(sync('zero-job-audit',[python,'-X','utf8','-B','-c',countsScript,build+'/store/workbench-records-v1.sqlite3']));
    check(zeroJobs,{integrity:'ok',counts:{application_jobs:0,runs:0,batches:0}},'actual SQLite has zero jobs/runs/batches after admission and invalid drafts');await json(out+'/zero-jobs.audit.json',zeroJobs);
    await act('click','#run');await until(state,s=>s.lifecycle==='ready','actual native run ready');const ready=await readView('ready');check(ready.job.configuration,admission.nativeReadback,'created run consumes admitted immutable configuration');
    check(ready.job.status.identity.binarySha256,sha(await readFile(env.VEHICLE_WORKER_BINARY)),'run identity matches actual selected native worker bytes');
    check(ready.job.process.executableHash,ready.job.status.identity.binarySha256,'actual native process executable matches frozen run');
    check(await page.evaluate(()=>document.querySelector('[data-field=massKg]').disabled),true,'live run locks configuration');
    if(task===14){
      const frozenPosts=(await state()).posts;
      const locked=await page.evaluate(()=>Array.from(document.querySelectorAll('.configuration-panel input,.configuration-panel select,.configuration-panel button')).filter(c=>!c.disabled).map(c=>c.getAttribute('data-field')??c.getAttribute('data-action')));
      check(locked,[],'Task14 frozen run disables every configuration editor and admission action');
      await act('press','[data-action=refresh]','Tab');
      check((await state()).posts,frozenPosts,'Task14 frozen keyboard attempt creates no new job or configuration');
      await capture('task14-frozen-configuration');

      if(selected!=='corpus'){
      const activeDisplayBefore=await readView('active-presentation-before');
      await page.evaluate(()=>document.querySelector('#native-airflow').scrollIntoView({block:'center'}));await act('click','#native-airflow');await act('click','#native-airflow');
      const activeDisplayAfter=await readView('active-presentation-after');check(activeDisplayAfter.job.status,activeDisplayBefore.job.status,'QTP-0504: live-ready display toggle preserves native status');
      await cmd('cancel','cancelled');
      // Long display matrix uses the sealed journal so the frozen wall budget is not consumed by screenshots.
      const displayBefore=await readView('presentation-before');
      const protocolFile=build+'/store/'+displayBefore.job.runId+'/native/stdout.ndjson';
      const protocolBefore=sha(await readFile(protocolFile));
      const metadata=()=>page.evaluate(()=>JSON.parse(document.querySelector('#native-display-metadata').textContent));
      await page.evaluate(()=>document.querySelector('[data-display-action=camera-sync]').scrollIntoView({block:'center'}));await act('click','[data-display-action=camera-sync]');
      const displayMetadataBefore=await metadata();await json(out+'/presentation-before.metadata.json',displayMetadataBefore);
      const protectedState=s=>({geometryHash:s.geometryHash,identity:s.identity,A:s.A,B:s.B,poses:s.poses,forceMode:s.forceMode,mechanismAssembly:s.mechanismAssembly});
      for(const [flag,ids]of [['tunnel',['QTP-0749','QTP-0755']],['airflow',['QTP-0504','QTP-0755']],['smokeOnly',['QTP-0755']],['thermal',['QTP-0755']]]){
        await page.evaluate(selector=>document.querySelector(selector).scrollIntoView({block:'center'}),'#native-'+flag);
        await act('click','#native-'+flag);const displayed=await metadata();
        for(const id of ids){check(displayed.illustration.flags[flag],true,id+': '+flag+' actual checked display state');const geometryState=s=>flag==='smokeOnly'?JSON.parse(JSON.stringify(protectedState(s),(key,value)=>key==='visible'||key==='visibleBatchCount'?undefined:value)):protectedState(s);check(geometryState(displayed),geometryState(displayMetadataBefore),id+': '+flag+' preserves native geometry/pose/inspection apart from requested visibility');}
        await json(out+'/presentation-'+flag+'.metadata.json',displayed);await capture('presentation-'+flag+'-controls');
        await page.evaluate(()=>document.querySelector('#scene').scrollIntoView({block:'center'}));await capture('presentation-'+flag+'-scene');
        await page.evaluate(selector=>document.querySelector(selector).scrollIntoView({block:'center'}),'#native-'+flag);await act('click','#native-'+flag);
        check((await metadata()).illustration.flags[flag],false,'QTP-0755: '+flag+' clears independently');
      }
      for(const group of ['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior']){
        const id='QTP-'+String(490+['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior'].indexOf(group)).padStart(4,'0');
        const selector='[data-display-group="'+group+'"]';await page.evaluate(s=>document.querySelector(s).scrollIntoView({block:'center'}),selector);
        const original=await page.evaluate(s=>document.querySelector(s).checked,selector);await act('click',selector);
        check((await metadata()).A.nativeDisplay.groups.find(g=>g.id===group).ownerVisible,!original,id+': exact native owner visibility toggles');
        await json(out+'/'+id+'.visible.metadata.json',await metadata());await capture(id+'-visibility');await act('click',selector);
        check((await metadata()).A.nativeDisplay.groups.find(g=>g.id===group).ownerVisible,original,id+': visibility restores without changing identity');
      }
      await page.evaluate(()=>document.querySelector('#native-presentation-mode').scrollIntoView({block:'center'}));await act('select','#native-presentation-mode','real');
      for(const flag of ['tunnel','airflow','smokeOnly','thermal'])check(await page.evaluate(s=>document.querySelector(s).matches(':disabled'),'#native-'+flag),true,'QTP-0755: real data mode disables '+flag);
      check((await metadata()).illustration.visible,false,'QTP-0755: real data mode has zero synthetic replacement layer');
      await json(out+'/presentation-real.metadata.json',await metadata());await capture('presentation-real-rejection');
      const noDisplayPosts=(await state()).posts;await act('press','#native-presentation-mode','Tab');check((await state()).posts,noDisplayPosts,'QTP-0755: disabled display keyboard creates no POST');
      await act('select','#native-presentation-mode','illustrative');
      if(process.env.TASK14_EXTRA_MODULE){const extra=await import(pathToFileURL(process.env.TASK14_EXTRA_MODULE));await extra.run({page,act,state,check,capture,json,out,metadata});}
      const displayAfter=await readView('presentation-after');
      check(displayAfter.job.status,displayBefore.job.status,'QTP-0755: idle display actions preserve native step/time/journal identity');
      check(displayAfter.job.configuration,displayBefore.job.configuration,'QTP-0755: display actions preserve exact native configuration');
      check(sha(await readFile(protocolFile)),protocolBefore,'QTP-0755: display actions preserve exact native protocol bytes');
      check(protectedState(await metadata()),protectedState(displayMetadataBefore),'QTP-0755: all display actions restore protected scene state');
      await json(out+'/presentation-invariants.json',{protocolFile,protocolSha256Before:protocolBefore,protocolSha256After:sha(await readFile(protocolFile)),before:displayBefore.job.status,after:displayAfter.job.status});

      }
      if(selected==='corpus')await cmd('cancel','cancelled');await readView('task14-cancelled');
      check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,1,'Task14 explicit create and cancel owns exactly one real native job');
    }else if(selected==='failure'){
      if(task===15){
        const original=await readView('before-delayed-snapshot');
        await page.evaluate(()=>{window.nativeQaHoldRead=true;});await act('click','[data-action=refresh]');
        await until(()=>page.evaluate(()=>window.nativeQaReadHeld),Boolean,'old real GET response held');
        await cmd('singleStep','paused');const advanced=await readView('after-step-before-old-read');
        check(advanced.job.status.acceptedStep,original.job.status.acceptedStep+1,'QTP-0334: actual step advances once while old read is held');
        await page.evaluate(()=>nativeQaReleaseRead());
        await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
        check((await state()).step,advanced.job.status.committedStep,'QTP-0282: delayed old real snapshot cannot overwrite newer accepted boundary');
        await capture('task15-delayed-old-snapshot-rejected');
        const beforeStep=shipping?await page.evaluate(()=>window.nativeQaShippingRequests.filter(t=>t.method==='POST'&&t.body?.command==='singleStep').length):(await traffic()).filter(t=>t.method==='POST'&&t.body?.command==='singleStep').length;
        await page.evaluate(()=>{window.nativeQaHoldStep=true;});await act('click','[data-command=singleStep]');
        await until(()=>page.evaluate(()=>window.nativeQaStepHeld),Boolean,'actual single-step POST response held');
        check(await page.evaluate(()=>document.querySelector('[data-command=singleStep]').disabled),true,'QTP-0741: pending single step disables duplicate submission');
        await act('press','[data-command=singleStep]','Enter');
        check(shipping?await page.evaluate(()=>window.nativeQaShippingRequests.filter(t=>t.method==='POST'&&t.body?.command==='singleStep').length):(await traffic()).filter(t=>t.method==='POST'&&t.body?.command==='singleStep').length,beforeStep+1,'QTP-0741: repeated keyboard step sends exactly one native POST');
        check((await state()).step,advanced.job.status.committedStep,'QTP-0283: held step confirmation retains exact displayed prefix');
        await capture('task15-repeated-step-blocked');await page.evaluate(()=>nativeQaReleaseStep());
        await until(()=>page.evaluate(()=>document.querySelector('#native-run-controls section').getAttribute('aria-busy')),v=>v==='false','step ACK readback settles');
        const single=await readView('after-repeated-step');check(single.job.status.acceptedStep,advanced.job.status.acceptedStep+1,'QTP-0283: repeated input commits exactly one native step');
      }
      const prefix=await readView('failure-parent'),oldSequence=prefix.job.status.lastCommandSequence;
      await page.evaluate(()=>{window.nativeQaResetFault='old-key-held';});
      await act('click','[data-command=reset]');await until(()=>page.evaluate(()=>window.nativeQaResetHeld),Boolean,'actual reset response held at HTTP boundary');
      check((await state()).generation,prefix.job.status.generation,'held reset ACK cannot switch generation early');
      check(await page.evaluate(()=>document.querySelector('[data-command=singleStep]').disabled),true,'held response blocks duplicate commands');await capture('held-reset-retains-prefix');
      await page.evaluate(()=>nativeQaReleaseReset());await until(state,s=>s.notice.includes('Reset response does not match'),'mismatched reset remains uncertain');
      check((await state()).generation,prefix.job.status.generation,'unmatched ACK never switches visible generation');check((await state()).step,prefix.job.status.committedStep,'unmatched ACK never clears visible prefix');
      check(await page.evaluate(()=>document.querySelector('[data-command=singleStep]').disabled),true,'uncertain reset blocks further mutations');
      if(shipping)check(await page.evaluate(()=>Array.from(document.querySelectorAll('#native-export button')).every(b=>b.disabled)),true,'uncertain reset blocks context/create export');await capture('unmatched-reset-retains-prefix');
      const authoritative=shipping?deferredHelper.projectView(await independentClient.read(prefix.job.runId)):await readView('published-reset-not-accepted');
      if(shipping){views.push({label:'independent-published-reset',view:authoritative});await json(out+'/independent-published-reset.view.json',authoritative);}check(authoritative.job.status.generation,prefix.job.status.generation+1,'real backend reset occurred once');check(authoritative.job.status.lastCommandSequence,oldSequence+1,'real backend sequence advanced once');
      await act('click','[data-action=refresh]');await until(state,s=>s.notice.includes('generation changed'),'readback cannot invent a reset confirmation');
      check((await state()).generation,prefix.job.status.generation,'GET with cached ACK retains old view');
      await page.evaluate(async()=>{window.nativeQaResetFault=null;const {NativeClient}=await import('/dist/native-client.js');const c=new NativeClient();await c.connect();const r=await c.read(document.body.dataset.runId);await c.command(r.job,'cancel');});
      if(shipping){const cancelled=deferredHelper.projectView(await independentClient.read(prefix.job.runId));check(cancelled.job.state,'cancelled','independent original confirms failure-run cleanup cancellation');views.push({label:'failure-independent-cancelled',view:cancelled});nativeLive=false;await flushDeferred(true,prefix.job.runId);await json(out+'/failure-confirmed-state.json',{prefix:prefix.job.status,authoritative:authoritative.job.status,visible:await state(),scenario:'held stale GET, duplicate step, mismatched reset ACK; confirmed GUI prefix retained'});}
    }else{
      await cmd('reset','ready');const resetReady=await readView('ready-reset');check(resetReady.job.status.generation,ready.job.status.generation+1,'ready reset changes generation only after ACK');
      check(resetReady.job.process.pid,ready.job.process.pid,'ready reset retains the original owned native process');
      check(resetReady.history.map(h=>h.generation),[1,2],'ready reset retains old generation');
      await cmd('start','running');await cmd('pause','paused');const paused=await readView('paused');
      await cmd('singleStep','paused');const stepped=await readView('stepped');check(stepped.job.status.acceptedStep,paused.job.status.acceptedStep+1,'single step advances exactly one accepted boundary');
      await cmd('reset','ready');const resetPaused=await readView('paused-reset');check(resetPaused.history.map(h=>h.generation),[1,2,3],'paused reset retains all history');
      check(resetPaused.job.process.pid,ready.job.process.pid,'paused reset retains the original owned native process');
      await cmd('start','running');await cmd('pause','paused');await cmd('resume','running');await cmd('cancel','cancelled');const cancelled=await readView('cancelled');
      check(cancelled.job.status.scientificStatus,'unvalidated','cancelled native execution does not promote science');
      await page.evaluate(()=>document.querySelector('#native-telemetry').scrollIntoView());await capture('native-telemetry');
      const reading=await page.evaluate(()=>{const e=document.querySelector('#native-telemetry output[data-quantity="speedMps"]');return e?{value:e.dataset.value,step:Number(e.dataset.acceptedStep),generation:Number(e.dataset.generation)}:null;});
      check(Number(reading.value),cancelled.samples.find(s=>s.acceptedStep===reading.step).sides[0].motion.speedMps,'HUD speed is the selected exact native value');
      const trace=await page.evaluate(()=>JSON.parse(document.querySelector('#native-telemetry g[data-side="A"]').getAttribute('data-points')));
      check(trace.every(point=>{const sample=cancelled.samples.find(s=>s.acceptedStep===point.acceptedStep);return sample&&point.timeS===sample.sides[0].motion.timeS&&point.value===sample.sides[0].motion.speedMps;}),true,'every displayed chart point matches an exact native sample');
      check(trace.at(-1).acceptedStep,cancelled.samples.at(-1).acceptedStep,'chart endpoint is the current committed native step');
      const forceChoice=await page.evaluate(()=>Array.from(document.querySelector('#native-physics select').options).find(option=>option.value.startsWith('A:'))?.value);
      assert.ok(forceChoice,'actual native force is offered');const displayPosts=(await state()).posts;
      await act('select','#native-physics select',forceChoice);const selectedForce=await page.evaluate(()=>({...document.querySelector('#native-physics > section > div output').dataset}));
      const nativeForce=cancelled.samples.find(sample=>sample.acceptedStep===Number(selectedForce.acceptedStep)).sides[0].quantities.find(q=>q.name===forceChoice.slice(2));
      check(selectedForce.value,nativeForce.value===null?'null':String(nativeForce.value),'selected force retains exact native scalar or null');
      check(selectedForce.frame,nativeForce.frame,'selected force retains native frame');check(selectedForce.point,nativeForce.point??'null','selected force retains semantic point without inferred coordinates');
      check(selectedForce.pointUnavailableReason,nativeForce.pointUnavailableReason,'selected force retains native missing-point reason');
      check(await page.evaluate(()=>document.querySelector('#native-point-status').dataset.sceneHighlight),'native-world-point','selected known CG load highlights its actual native point');
      const forceSpatial=cancelled.samples.find(sample=>sample.acceptedStep===Number(selectedForce.acceptedStep)).sides[0].spatial.forces.find(f=>f.name===nativeForce.name);
      check(await page.evaluate(()=>JSON.parse(document.querySelector('#native-point-status').dataset.pointM)),forceSpatial.pointM,'selected scene point equals original native spatial coordinates');
      const pointMetadata=await page.evaluate(()=>JSON.parse(document.querySelector('#native-display-metadata').textContent));
      check(pointMetadata.pointHighlight.worldPointM,forceSpatial.pointM,'renderer world-point metadata matches native P');
      check(await page.evaluate(()=>document.querySelector('#native-physics > section > div').textContent.includes('原生公式源')),true,'selected force displays its actual native formula source');
      await page.evaluate(()=>document.querySelector('#scene').scrollIntoView({block:'center'}));await capture('native-force-point-scene');
      await act('select','#native-physics select','A:frontContactForceN');
      check(await page.evaluate(()=>document.querySelector('#native-point-status').dataset.sceneHighlight),'unavailable','unresolved axle contact does not acquire a fabricated spatial point');
      check((await state()).posts,displayPosts,'chart and force selection never send a native command');
      await page.evaluate(()=>document.querySelector('#native-physics').scrollIntoView());await capture('native-force-interpretation');
      await act('select','#native-generation','1');check(await page.evaluate(()=>document.querySelector('#native-telemetry output').dataset.generation),'1','old generation remains selectable and read only');
      await act('select','#native-generation','3');
      check((await traffic()).filter(row=>row.method==='POST'&&row.route==='/api/v1/runs').length,1,'the entire lifecycle including resets creates exactly one native job');
       await json(out+'/traffic-before-reload.json',await fullTraffic());
        if(shipping)check(await page.evaluate(()=>({faults:window.nativeQaTransportFaults,overflow:window.nativeQaTransportFaultOverflow})),{faults:[],overflow:false},'no transport fault before reload (recovery is limited to cadence reads)');
        await page.goto(proxy.ready.url);await until(state,s=>s.connection==='connected'&&s.lifecycle==='cancelled','reload restores cancelled native run');
       if(deferredMode&&!shipping)await page.evaluate(async()=>{const module=await import('/dist/native-qa-observer.js');window.nativeQaDeferredModule=module;
         window.nativeQaDeferred=module.installDeferred(window,{rawFetch:window.nativeQaOriginalFetch,records:window.nativeQaTraffic,assets:window.nativeQaAssets,recordTiming:window.nativeQaRecordTiming});});
      check((await state()).posts,0,'reload/reconnect never POSTs');check((await state()).runId,cancelled.job.runId,'reload preserves native run ID');
      check(await page.evaluate(()=>JSON.parse(localStorage.getItem('vector-native-sessions-v1')).records.map(r=>r.generation)),[1,2,3],'reload preserves every confirmed generation reference');
      const restored=await readView('restored');check(restored.samples,cancelled.samples,'reload preserves exact committed native samples');
    }

    if(task===15){
      const frozenDomainBytes=task15Matrices.scopeBytes,frozenDomains=task15Matrices.scope.rows;
      const originalRows=task15Matrices.inventory.rows15.map(row=>{
        const domain=frozenDomains.find(r=>r.id===row.id);
        assert.ok(domain&&Array.isArray(domain.models),'original assigned model domain exists '+row.id);
        check({id:row.id,feature:row.feature,domain:row.domain},{id:domain.id,feature:domain.feature,domain:domain.domain},row.id+': original inventory and assigned model-domain identity match');
        return {...row,models:domain.models,rejectionDomains:domain.rejectionDomains};
      });
      await json(out+'/task15-model-domains.json',{path:root+'/'+task15DomainScope,sha256:sha(frozenDomainBytes),bytes:frozenDomainBytes.length,rows:originalRows.map(({id,models})=>({id,models}))});
      const domainSnapshot=()=>page.evaluate(()=>{
        const view=window.nativeQaGetAcceptedView();return {job:view?.job.status,configuration:view?.job.configuration,runId:view?.job.runId,
          posts:window.nativeQaTraffic.filter(t=>t.method==='POST').length,
          rows:Array.from(document.querySelectorAll('#native-physics [data-qt-row]')).map(row=>({id:row.dataset.qtRow,editable:row.querySelectorAll('input,select,button').length,
            cells:Array.from(row.querySelectorAll('td')).slice(2).map(cell=>({available:cell.dataset.available,text:cell.textContent,outputs:Array.from(cell.querySelectorAll('output')).map(o=>({...o.dataset}))}))}))};
      });
      const retainDomain=async(domain,before,after,scenario)=>{
        check(after.runId,before.runId,domain+' retains accepted run');check(after.job,before.job,domain+' retains confirmed boundary and identity');
        check(after.configuration,before.configuration,domain+' retains frozen native configuration');check(after.posts,before.posts,domain+' rejects solver/configuration POST');
        const proofRows=[];
        for(const original of originalRows.filter(r=>r.rejectionDomains.includes(domain))){
          const old=before.rows.find(r=>r.id===original.id),now=after.rows.find(r=>r.id===original.id),names=[];assert.ok(old&&now);
          const rowCheck=(actual,expected,label)=>{const name=original.id+': '+domain+' '+label;check(actual,expected,name);checks.at(-1).boundary={rowId:original.id,runId:after.runId,generation:after.job.generation,acceptedStep:after.job.acceptedStep,domain};names.push(name);};
          rowCheck(now.cells.map(c=>c.outputs),old.cells.map(c=>c.outputs),'retained actual numeric/null outputs');
          rowCheck(now.editable,0,'frozen/read-only output cannot edit solver inputs');rowCheck(after.job,before.job,'invalid/display event retains native identity/time/sequence');
          rowCheck(after.posts,before.posts,'no mutation request');
          const proof={id:original.id,domain,scenario,invocation,binaryObservable:{before:old,after:now,runId:after.runId,boundary:after.job},assertionNames:names,passed:true};
          proofRows.push(proof);domainEvidence.set(original.id+'/'+domain,proof);
        }
        const file=out+'/domain-'+domain+'.json';await json(file,{domain,scenario,before,after,rows:proofRows});
        for(const proof of proofRows)proof.artifactPath=file; // Bound after the finite terminal flush, never from a live preview.
      };
      const ledgerOptions=['--mass-kg','--wheel-radius-m','--drag-area-m2','--rolling-coefficient','--friction-coefficient','--initial-speed','--duration','--step-s','--throttle','--brake','--wind','--road-grade','--payload','totalMassKg','--ambient-k','--road-temperature-k','--altitude','--tire-pressure-pa','--accessory','--roof-drag-area-m2','--initial-engine-temperature-k','--initial-tire-temperature-k','--tire-heat-capacity-j-k','--engine-heat-capacity-j-k','--wheel-inertia-kg-m2','--tire-stiffness-n','--wheelbase-m','--cg-height-m','--front-static-load-fraction','--front-track-m','--rear-track-m','--front-roll-stiffness-fraction','--front-drive-torque-fraction','--steer-rad','--crosswind','--crosswind-drag-area-m2','--yaw-inertia-kg-m2','--front-cornering-stiffness-n-rad','--rear-cornering-stiffness-n-rad','evTorqueLimitNm','evPowerLimitW','iceTorqueTableMaxNm'];
      const pathValue=(value,path)=>path.split('.').reduce((v,k)=>v?.[k],value);
      const sourcePath=(row)=>{
        const n=Number(row.id.slice(4));
        if([112,289,720,767].includes(n))return 'display.speedKmh';
        if([113,290,721,768].includes(n))return 'motion.timeS';
        if([114,291,722,769].includes(n))return 'motion.positionM';
        if(n===257)return 'extended.slipPowerW';
        if(n===284)return 'extended.axles.0.tireTemperatureK';if(n===285)return 'extended.axles.1.tireTemperatureK';
        if(n===279)return 'extended.fuel.shaftPowerW';if(n===280)return 'extended.fuel.rearPowerW';
        if(row.feature.startsWith('state.'))return row.feature.replace('state.','motion.');
        if(row.feature.startsWith('e.'))return row.feature.replace('e.','extended.').replaceAll('[0]','.0').replaceAll('[1]','.1');
        if(row.feature.startsWith('v.')&&![281,334].includes(n))return row.feature.replace('v.','extended.fuel.');
        if(n===281)return 'extended.fuel.generation';
        return null;
      };
      const collectRows=async(label,view)=>{
        const observed=await page.evaluate(()=>Array.from(document.querySelectorAll('#native-physics [data-qt-row]')).map(tr=>({id:tr.dataset.qtRow,cells:Array.from(tr.querySelectorAll('td')).slice(2).map(cell=>({available:cell.dataset.available,text:cell.textContent,outputs:Array.from(cell.querySelectorAll('output')).map(o=>({...o.dataset}))}))})));
        check(observed.map(r=>r.id),originalRows.map(r=>r.id),label+' exact original 157 rows');
        const host=await page.evaluate(()=>({status:document.querySelector('#status').textContent,scene:document.querySelector('#scene-note').textContent,legend:document.querySelector('[data-qt-thermal-legend]').textContent,controls:Array.from(document.querySelectorAll('.configuration-panel input[type=number]')).map(i=>({field:i.dataset.field,disabled:i.disabled,min:i.min,max:i.max,step:i.step})),resetDisabled:document.querySelector('[data-command=reset]').disabled,draft:document.querySelector('.configuration-panel output').dataset.state,chartWindow:document.querySelector('[aria-label="时间窗口"]').value,flags:Array.from(document.querySelectorAll('[data-chart-visible]')).map(i=>({name:i.dataset.chartVisible,checked:i.checked})),historyPanels:Array.from(document.querySelectorAll('[data-history-kind]')).map(p=>({kind:p.dataset.historyKind,side:p.dataset.side,runId:p.dataset.runId,generation:Number(p.dataset.generation),retained:Number(p.dataset.retained),thermalRetained:Number(p.dataset.thermalRetained)}))}));
        const current=view.samples.at(-1);assert.ok(current);
        for(const original of originalRows){
          const tr=observed.find(r=>r.id===original.id);assert.ok(tr);const number=Number(original.id.slice(4)),names=[];
          const rowCheck=(actual,expected,description)=>{const name=original.id+': '+label+' '+description;check(actual,expected,name);checks.at(-1).boundary={rowId:original.id,runId:view.job.runId,generation:current.generation,acceptedStep:current.acceptedStep,scenario:label};names.push(name);};
          const modelApplicable=original.models.includes('presentation')||original.models.includes(current.model);
          for(const [index,sideId]of ['A','B'].entries()){
            const cell=tr.cells[index],side=current.sides.find(s=>s.id===sideId),output=cell.outputs[0];
            rowCheck(cell.text.includes('对应 Qt 内部数据尚未'),false,sideId+' no generic missing-implementation placeholder');
            if(!modelApplicable){rowCheck(cell.available,'false',sideId+' original model domain rejects');rowCheck(cell.text.includes('unavailable'),true,sideId+' explicit inapplicable model reason');continue;}
            const boundPath=sourcePath(original);
            if((number>=192&&number<=233)||boundPath){
              let expected;
              if(number>=192&&number<=233){const option=ledgerOptions[number-192],native=view.job.configuration?.sides?.find(s=>s.id===sideId);expected=option.startsWith('--')?native?.options?.[option]:native?.parameters?.[option];if(expected!==undefined&&expected!==null)expected=Number(expected);}
              else expected=pathValue(side,boundPath);
              if(expected===undefined||expected===null){rowCheck(cell.available,'false',sideId+' unsupported variant/side stays unavailable');rowCheck(output?output.value==='null'&&output.unavailableReason.length>0:cell.text.includes('unavailable'),true,sideId+' no fabricated numeric zero');}
              else{assert.ok(output,original.id+' actual output');rowCheck(output.value,String(expected),sideId+' exact original native '+(boundPath??ledgerOptions[number-192]));rowCheck(cell.available,'true',sideId+' actual native value available');
                const quantity=side?.quantities.find(q=>q.name===output.quantity);if(quantity){rowCheck(output.unit,quantity.unit,sideId+' actual native SI unit');rowCheck(output.frame,quantity.frame,sideId+' actual native frame');rowCheck(output.point,quantity.point??'null',sideId+' actual native point semantics');}
                if(number>=192&&number<=233)rowCheck(output.source.includes(ledgerOptions[number-192].startsWith('--')?'native consumed frozenOptions':'native configuration metadata'),true,sideId+' exact consumed-option versus native-metadata provenance without draft substitution');
              }continue;
            }
            if([287,718].includes(number))rowCheck(cell.text,host.status,sideId+' actual status host');
            else if([288,719].includes(number))rowCheck(cell.text,view.job.state,sideId+' actual state kind');
            else if([33].includes(number))rowCheck(cell.text,host.scene,sideId+' actual display details');
            else if(number===34)rowCheck(cell.text,host.legend,sideId+' native Qt teaching palette descriptor');
            else if([292,741,744,760].includes(number))rowCheck(JSON.parse(cell.text),host.controls.map(({field,disabled})=>({field,enabled:!disabled})),sideId+' actual editor availability');
            else if(number===739)rowCheck(JSON.parse(cell.text),host.controls.map(({field,min,max,step})=>({field,min,max,step})),sideId+' actual model ranges');
            else if(number===745)rowCheck(cell.available,String(!host.resetDisabled),sideId+' actual safe reset availability');
            else if(number===283)rowCheck(cell.text,String(view.samples.length)+' committed samples',sideId+' actual persisted sample count');
            else if(number===282)rowCheck(cell.text.includes('acceptedStep '+current.acceptedStep),true,sideId+' last recorded accepted prefix');
            else if(number===286)rowCheck(cell.text.includes(view.job.status.recordingStatus),true,sideId+' actual recording diagnostic');
            else if(number===334)rowCheck(cell.text.includes('stable '+String(view.job.status.durable&&view.job.status.acceptedStep===view.job.status.committedStep)),true,sideId+' stable native/durable boundary');
            else if(number===111)rowCheck(JSON.parse(cell.text),view.job.status.identity,sideId+' actual solver and model identity');
            else if([23,88].includes(number))rowCheck(JSON.parse(cell.text),view.job.configuration,sideId+' exact frozen configuration/source ledger');
            else if([37,293,294,731,732,746].includes(number))rowCheck(cell.text.includes('草稿'),true,sideId+' explicit new-draft / recorded-run separation');
            else if([24,158].includes(number)){rowCheck(cell.available,'false',sideId+' actual missing external reference remains unavailable');rowCheck(/缺失|unavailable/.test(cell.text),true,sideId+' missing external source is explicit');}
            else if([32,81].includes(number)){rowCheck(cell.text.includes(view.job.status.identity.model),true,sideId+' actual model capability domain');rowCheck(cell.text.includes('unvalidated'),true,sideId+' no scientific promotion');}
            else if([159,160].includes(number))rowCheck(cell.text.includes('空间接触点未解析'),true,sideId+' force-frame/reference boundary');
            else if([161,165,166,770].includes(number)){
              const expected=expectedChartRow(number,view.job.runId,current.generation,side,host.historyPanels);
              rowCheck(expected.reason,null,sideId+' accepted side has bounded actual GUI history panels');
              rowCheck(cell.available,expected.available,sideId+' GUI history availability follows accepted side');
              if(expected.available==='true')rowCheck(cell.text,expected.text,sideId+' exact GUI observation-history counts');
              else rowCheck(cell.text.includes('不从 journal 补造'),true,sideId+' missing GUI history is not fabricated from journal');
            }
            else if(number===168)rowCheck(cell.text.includes('package '+(view.job.artifacts.some(a=>a.artifactId==='package')?'available':'not sealed')),true,sideId+' actual export/seal outcome');
            else if([766].includes(number))rowCheck(cell.text.includes(view.job.runId),true,sideId+' real native telemetry card');
            else if([295,729].includes(number))rowCheck(cell.text.includes(view.job.status.recordingStatus),true,sideId+' native diagnostic reaches host');
            else if(number===135)rowCheck(cell.text.includes(view.job.state),true,sideId+' actual lifecycle diagnostic');
            else if(number===19){rowCheck(cell.text.includes('road ')&&cell.text.includes('shaft ')&&cell.text.includes('air ')&&cell.text.includes('wind '),true,sideId+' separate native road/shaft/air/environment readings');}
            else if(number===40)rowCheck(cell.text.includes('只筛选显示'),true,sideId+' search is view-only');
            else if(number===115)rowCheck(cell.text.includes(current.model),true,sideId+' actual instrument model title');
            else if(number===756)rowCheck(Array.isArray(JSON.parse(cell.text)),true,sideId+' actual flag availability map');
            else throw Error('No direct original-row scenario: '+original.id);
          }
          const proof=rowProofs.get(original.id)??{id:original.id,domain:'happy',scenario:'actual six model/powertrain/fuel cases',invocation,feature:original.feature,source:original.source,scenarios:[],domains:[],assertionNames:[]};
          proof.scenarios.push({label,runId:view.job.runId,generation:current.generation,acceptedStep:current.acceptedStep,model:current.model,modelApplicable,observed:tr,host});proof.assertionNames.push(...names);rowProofs.set(original.id,proof);
          if(shipping&&original.rejectionDomains.includes('model-availability')&&!domainEvidence.has(original.id+'/model-availability')){
            const unavailable=tr.cells.find(c=>c.available==='false');
            if(unavailable){const name=original.id+': model-availability '+label+' unavailable model/side has explicit reason and no fabricated number';
              check(unavailable.text.includes('unavailable')||(unavailable.outputs.length>0&&unavailable.outputs.every(o=>o.value==='null'&&o.unavailableReason?.length>0)),true,name);checks.at(-1).boundary={rowId:original.id,runId:view.job.runId,generation:current.generation,acceptedStep:current.acceptedStep,domain:'model-availability'};
              const domainProof={id:original.id,domain:'model-availability',scenario:label+' actual unsupported model/side',invocation,
                binaryObservable:{rowId:original.id,runId:view.job.runId,generation:current.generation,acceptedStep:current.acceptedStep,cell:unavailable},assertionNames:[name],artifactPath:out+'/'+original.id+'.proof.json',passed:true};
              proof.domains.push(domainProof);domainEvidence.set(original.id+'/model-availability',domainProof);
            }
          }
        }
        await json(out+'/task15-'+label+'.rows.json',{view,host,observed});
      };
      const specimens=shipping?['extended-ice','extended-ev','legacy-ice','legacy-ev','dynamic-bsfc','dynamic-rate']:['extended-ice','extended-ev','legacy','dynamic'];
      for(const specimen of specimens){
        await page.evaluate(()=>document.querySelector('#native-new-experiment').scrollIntoView({block:'center'}));await act('click','#native-new-experiment');
        const isDynamic=specimen.startsWith('dynamic');
        if(isDynamic){
          await act('select',field('model'),'extended');
          await act('fill',field('roadGrade'),'0');await act('select',field('pair'),'single');await act('select',field('model'),'dynamic');
          await act('select',field('powertrain'),'combustion');
          let bytes=await readFile(root+'/tests/data/dynamic-d1.json');
          if(specimen==='dynamic-rate'){
            const config=JSON.parse(bytes.toString('utf8').replaceAll('des004-synthetic-only','generic-rwd-epa-honda-l15b7-tier2-rate-v1'));config.schema='vehicle-dynamic-fuel-config-2';
            const rate=config.fuelModel.bsfc;delete config.fuelModel.bsfc;delete rate.bsfcKgJ;rate.fuelRateKgS=[.001,.002,.003,.005];rate.source.originalUnits='rad/s;N*m;K;kg/s';rate.source.siUnits=rate.source.originalUnits;config.fuelModel.directRate=rate;bytes=Buffer.from(JSON.stringify(config)+'\n');
          }
          const file=build+'/task15-'+specimen+'.json';await writeFile(file,bytes);await act('file',field('dynamic'),file);
          await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),v=>v.includes('已导入'),'Task15 dynamic input parsed');
        }else{
          await act('select',field('model'),specimen.startsWith('legacy')?'legacy':'extended');await act('select',field('powertrain'),specimen.endsWith('-ev')?'electric':'combustion');
          await act('fill',field('roadGrade'),'0');await act('select',field('pair'),specimen.startsWith('extended')?'same':'single');
        }
        const specimenAdmission=await admit('task15-'+specimen);await json(out+'/corpus-'+specimen+'.json',{specimen,admission:specimenAdmission});await act('click','#run');await until(state,s=>s.lifecycle==='ready','Task15 '+specimen+' ready');
        await cmd('singleStep','paused');const paused=await readView('task15-'+specimen+'-paused');
        const noCommandPosts=(await state()).posts,displayBefore=shipping&&specimen==='extended-ice'?await domainSnapshot():null;
        for(const seconds of ['5','10','20'])await act('select','[aria-label="时间窗口"]',seconds);
        for(const [flag,id]of [['speed','QTP-0165'],['temperature','QTP-0166']]){
          const selector='[data-chart-visible="'+flag+'"]';await act('click',selector);
          check(await page.evaluate(s=>document.querySelector(s).checked,selector),false,id+': '+specimen+' independent chart layer disables');await act('click',selector);
          check(await page.evaluate(s=>document.querySelector(s).checked,selector),true,id+': '+specimen+' chart layer restores');
        }
        actions.push({action:'CDP Page.setWebLifecycleState',state:'frozen',specimen});
        await page.cdp.send('Page.setWebLifecycleState',{state:'frozen'},await page.resolveSessionId());
        await delay(200);
        await page.cdp.send('Page.setWebLifecycleState',{state:'active'},await page.resolveSessionId());
        actions.push({action:'CDP Page.setWebLifecycleState',state:'active',specimen});
         const after=shipping?{job:{status:await page.evaluate(()=>window.nativeQaGetAcceptedView().job.status)}}:await readView('task15-'+specimen+'-after-charts');if(!shipping)compareSamples(after,paused,'QTP-0161: '+specimen+' window/render changes preserve every native sample');
        check(after.job.status,paused.job.status,'QTP-0770: '+specimen+' chart changes and actual render suspension preserve native command/time boundary');check((await state()).posts,noCommandPosts,'QTP-0161: '+specimen+' chart controls send no commands');
        if(displayBefore)await retainDomain('display-only',displayBefore,await domainSnapshot(),'actual chart windows/layers and render suspension preserve per-row native outputs');
        if(shipping&&specimen==='extended-ice'){
          await collectCadence();await downloadExport(specimen+'-paused');
          await cmd('reset','ready');await checkGuiHistory('cadence-reset-new-generation');
          await act('select','#native-generation','1');await checkGuiHistory('cadence-reset-retained-generation');
          check(await page.evaluate(()=>document.querySelector('[data-export-action=context]').disabled),true,'historical generation export stays disabled');
          await act('select','#native-generation','2');
          check(await page.evaluate(()=>document.querySelector('#native-export').textContent.includes('历史不可变导出')),true,'reset never relabels archived export as current');
        }
        if(shipping&&isDynamic){
          if(specimen==='dynamic-bsfc'){
            const before=await domainSnapshot();await page.evaluate(()=>{window.nativeQaIdentityFault=true;});await act('click','[data-action=refresh]');
            await until(state,s=>s.notice.includes('Native identity')||s.notice.includes('HashMismatch')||s.notice.includes('StaleSequence'),'mismatched dynamic identity rejected');
            check(await page.evaluate(()=>document.querySelector('[data-export-action=context]').disabled),true,'identity uncertainty blocks export');
            await retainDomain('dynamic-identity-domain',before,await domainSnapshot(),'actual GET original retained; explicitly faulted identity rejected by shipping SDK, confirmed row values retained');
            await act('click','[data-action=refresh]');await until(()=>page.evaluate(()=>document.querySelector('[data-command=resume]').disabled),v=>v===false,'explicit clean read confirms retained identity');
          }
          await cmd('resume',['running','completed']);await until(state,s=>s.lifecycle==='completed','actual dynamic Completed');await downloadExport(specimen+'-completed');
        }else await cmd('cancel','cancelled');
        const sealed=await readView('task15-'+specimen+'-recorded');await collectRows(specimen,sealed);
        if(shipping&&specimen==='extended-ice'){
          const before=await domainSnapshot();await act('fill',field('massKg'),'-1');await act('click','[data-action=admit]');await until(state,s=>!!s.error,'out-of-range draft visible');
          check((await state()).runDisabled,true,'out-of-range draft cannot create a job');check((await state()).focused,'massKg','invalid numeric focuses labelled field');
          await retainDomain('input-range',before,await domainSnapshot(),'actual out-of-range mass admission rejected before POST; every original row retains its accepted value');
          await act('click','[data-action=restore]');
          const gradeBefore=await domainSnapshot();await act('fill',field('roadGrade'),'5');await act('fill',field('steerAngleRad'),'2');await act('click','[data-action=admit]');await until(state,s=>!!s.error,'unsupported grade/steering diagnosis');
          await retainDomain('grade',gradeBefore,await domainSnapshot(),'nonzero grade plus planar steering rejected before POST; original grade and identity rows retained');await act('click','[data-action=restore]');
          const force=sealed.samples.at(-1).sides[0].spatial.forces.find(f=>f.pointM!==null);assert.ok(force,'native resolved force point exists');
          await act('select','#native-physics select','A:'+force.name);
          check(await page.evaluate(()=>JSON.parse(document.querySelector('#native-point-status').dataset.pointM)),force.pointM,'matrix actual native force-point coordinates');
          check(await page.evaluate(()=>document.querySelector('#native-physics > section > div').textContent.includes('原生公式源')),true,'matrix force includes native formula source');
          const posts=(await state()).posts;await act('press','#native-help','F1');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),true,'actual F1 opens CJK keyboard help');await capture('task15-keyboard-CJK-help');
          await act('press','#native-keyboard-help button','Escape');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),false,'Escape closes keyboard help');
          await act('press','#native-help','Tab');await json(out+'/keyboard-focus.json',await page.evaluate(()=>({tag:document.activeElement?.tagName,id:document.activeElement?.id,visible:!!document.activeElement?.getClientRects().length,focusVisible:document.activeElement?.matches(':focus-visible'),text:document.activeElement?.textContent})));
          check((await state()).posts,posts,'keyboard/help/focus sends no native POST');await shippingMatrix('native-hud-formula-history');
        }
        await page.evaluate(()=>{for(const details of document.querySelectorAll('#native-physics details'))details.open=true;});
        await page.evaluate(()=>document.querySelector('#native-telemetry').scrollIntoView());await capture('task15-'+specimen+'-telemetry');
        if(specimen==='extended-ice')for(const original of originalRows){await page.evaluate(id=>document.querySelector('[data-qt-row="'+id+'"]').scrollIntoView({block:'center'}),original.id);await capture(original.id+'-actual-native-row');}
      }
      if(shipping){
        for(const kind of ['missing-unit','wrong-unit']){
          const before=await domainSnapshot(),configuration=JSON.parse(await readFile(root+'/tests/data/dynamic-d1.json','utf8'));
          if(kind==='missing-unit')delete configuration.chassis.source.siUnits;else configuration.chassis.source.siUnits='invalid_task15_units';
          const file=build+'/task15-'+kind+'.json';await writeFile(file,JSON.stringify(configuration)+'\n');await act('file',field('dynamic'),file);
          await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),s=>s.includes('task15-'+kind+'.json'),'actual invalid dynamic file loaded');
          check(++admissions<=shippingConfig.admissionMax,true,'registered rejected admission budget');await act('click','[data-action=admit]');await until(state,s=>s.configState==='rejected'&&!!s.error,'actual native source unit rejection');
          check((await state()).runDisabled,true,'native source rejection cannot create application '+kind);check((await domainSnapshot()).job,before.job,'source rejection retains confirmed native boundary '+kind);
          await json(out+'/native-rejection-'+kind+'.json',{before,after:await domainSnapshot(),state:await state()});
        }
        shippingFaults.push(...await page.evaluate(()=>window.nativeQaShippingFaults));await flushDeferred(false);
      }
      for(const proof of rowProofs.values())await json(out+'/'+proof.id+'.proof.json',proof);
      if(shipping){
        const slots=[];
        for(const row of originalRows){const proof=rowProofs.get(row.id),file=out+'/'+row.id+'.proof.json',raw=await readFile(file);
          slots.push({id:row.id,domain:'happy',scenario:'actual six model/powertrain/fuel cases',invocation,binaryObservable:proof.scenarios,
            artifact:artifactBinding(file,raw),assertionNames:proof.assertionNames,passed:proof.scenarios.length===6});
          for(const domain of row.rejectionDomains){const entry=domainEvidence.get(row.id+'/'+domain);assert.ok(entry,'missing direct domain '+row.id+'/'+domain);const bytes=await readFile(entry.artifactPath);
            slots.push({...entry,artifact:artifactBinding(entry.artifactPath,bytes)});}
        }
        const artifacts=new Map(await Promise.all([...new Set(slots.map(slot=>slot.artifact.path))].map(async file=>[file,await readFile(file)])));
        domainSummary=verifyDomainLedger(originalRows,slots,checks,artifacts);await json(out+'/domain-coverage.json',{...domainSummary,slots});
      }
    }
    if(!shipping){for(const viewport of ['desktop-1440','iphone-14'])for(const theme of ['dark','light']){
      await omowright.emulate(page,viewport);await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},await page.resolveSessionId());
      await page.evaluate(()=>scrollTo(0,0));await capture(viewport+'-'+theme+'-top');await page.evaluate(()=>document.querySelector('#native-telemetry').scrollIntoView());await capture(viewport+'-'+theme+'-telemetry');
      await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight));await capture(viewport+'-'+theme+'-end');}
    await omowright.emulate(page,'desktop-1440');await page.cdp.send('Emulation.setDeviceMetricsOverride',{width:720,height:450,deviceScaleFactor:2,mobile:false},await page.resolveSessionId());await page.evaluate(()=>scrollTo(0,0));await capture('desktop-200-percent-reflow');}
    check((await state()).errors,[],'actual main has no uncaught browser errors');await json(out+'/traffic-final.json',await fullTraffic());await json(out+'/final-state.json',await state());
    if(shipping){
      await flushDeferred(false);const index=await Promise.all((await readFile(rawProxy+'/index.ndjson','utf8')).trim().split('\n').map(async line=>{
        const entry=JSON.parse(line),raw=await readFile(rawProxy+'/'+entry.id+'.response.bin'),request=await readFile(rawProxy+'/'+entry.id+'.request.bin');
        check([raw.length,sha(raw),request.length,sha(request)],[entry.bytes,entry.sha256,entry.requestBytes,entry.requestSha256],'independent original trace '+entry.id,'binding');
        return {...entry,raw:raw.toString('utf8'),requestRaw:request.toString('utf8')};
      }));
      const faults=[];for(const fault of shippingFaults){const raw=Buffer.from(fault.data,'base64');assert.ok(['negative-reset-ack','negative-dynamic-identity'].includes(fault.kind));
        const file=rawProxy+'/'+fault.id+'.delivered-negative.bin';await writeFile(file,raw);faults.push({id:fault.id,kind:fault.kind,...artifactBinding(file,raw),raw:raw.toString('utf8')});}
      const transportFaults=await page.evaluate(()=>({faults:window.nativeQaTransportFaults,overflow:window.nativeQaTransportFaultOverflow}));
      check(transportFaults.overflow,false,'transport fault record bound');
      check(transportFaults.faults.map(f=>f.id),transportRecoveries.flatMap(r=>r.faults.map(f=>f.id)),'every transport fault was a recovered cadence read');
      await json(out+'/transport-recoveries.json',{max:TRANSPORT_RECOVERY_MAX,incomplete:false,recoveries:transportRecoveries});
      const undelivered=new Set(transportFaults.faults.map(f=>f.id)),records=[...shippingTraffic.values(),...originalRecords];
      check(records.some(r=>undelivered.has(r.shippingId)),false,'transport-faulted request has no delivered record');
      const deliveredIndex=index.filter(entry=>!undelivered.has(entry.id)),rawProof={...verifyOriginalResponses(records,deliveredIndex,faults),transportFaultedProxyEntries:index.length-deliveredIndex.length};shippingRawVerified=true;
      await json(out+'/original-response-verification.json',{...rawProof,index:index.map(({raw,requestRaw,...entry})=>entry),faults:faults.map(({raw,...entry})=>entry),records});
      check(applications,7,'exact registered shipping application count');check(admissions,9,'exact registered shipping admission attempt count');
      check(records.filter(r=>r.method==='POST'&&r.route==='/api/v1/runs').length,7,'original HTTP application count');
      check(records.filter(r=>r.method==='POST'&&r.route==='/api/v1/configurations').length,9,'original HTTP native admission count');
      check(matrixScenarios.length,8,'exact viewport/theme/genuine zoom matrix');check(shippingDownloads.length,3,'Paused and two dynamic Completed export intents');
      const downloadMetric=verifyDownloadMetric(shippingDownloads,downloadStarts,downloadProgress);await json(out+'/download-metric.json',downloadMetric);
      await json(out+'/shipping-summary.json',{mode:'current-shipping',phase:shippingConfig.phase,incomplete:false,applications,admissions,cadenceDistinct,transportRecoveries:transportRecoveries.length,downloadFiles:shippingDownloads.reduce((n,e)=>n+e.files.length,0),
        downloadMetric,rawResponses:rawProof,domainSummary,matrixScenarios,visualReview:'pending independent review of fresh captures',profile:shippingConfig.registry,limits:{solverWallS:shippingConfig.solverWallS,outerCaseS:shippingConfig.outerCaseS,jobMemoryBytes:2147483648,harnessJobMemoryBytes:TASK15_FROZEN_RUNTIME.harnessJobMemoryBytes},scientificStatus:'unvalidated'});
    }
    const catalog=await page.evaluate(()=>({formulas:document.querySelectorAll('[data-formula]').length,text:document.querySelector('#native-physics').textContent,pointStatus:document.querySelector('#native-point-status').textContent,
      nativeGeometry:document.body.dataset.nativeGeometry}));
    check(catalog.formulas>0,true,'actual default main mounts published formula catalog');check(catalog.nativeGeometry.length,64,'actual default main retains admitted native geometry identity');await json(out+'/catalog-state.json',catalog);
    const assets=await page.evaluate(()=>nativeQaAssets),descriptor=JSON.parse(admissionBytes.toString('utf8'));
    for(const file of descriptor.files){const observed=assets.findLast(row=>row.pathname==='/assets/native-geometry/'+file.name);
      check(observed?.status,200,'actual main fetched admitted asset '+file.name);check(observed?.sha256,file.sha256,'actual main asset bytes '+file.name);check(observed?.bytes,file.bytes,'actual main asset byte count '+file.name);}
    const observedCatalog=assets.findLast(row=>row.pathname==='/contracts/physics-catalog-v1.json');check(observedCatalog?.sha256,sha(await readFile(root+'/workbench/contracts/physics-catalog-v1.json')),'actual main catalog bytes match accepted source');
    await json(out+'/asset-http.json',assets);
    const inventoryFile=root+'/'+task15InventoryScope;
    const inventoryBytes=task===15?task15Matrices.inventoryBytes:await readFile(inventoryFile),inventory=task===15?task15Matrices.inventory:JSON.parse(inventoryBytes.toString('utf8'));
    const observedRows=await page.evaluate(()=>Array.from(document.querySelectorAll('#native-physics [data-qt-row]')).map(row=>({id:row.dataset.qtRow,
      cells:Array.from(row.querySelectorAll('td')).slice(2).map(cell=>({available:cell.dataset.available,text:cell.textContent,
        outputs:Array.from(cell.querySelectorAll('output')).map(output=>({...output.dataset}))}))})));
    await json(out+'/qt-dom-observations.json',observedRows);
    const required=task===14?inventory.rows14:inventory.rows15;
    const criteria=await Promise.all(required.map(async row=>{
      const proof=task===15?rowProofs.get(row.id):null;
      const names=checks.filter(c=>c.name.startsWith(row.id+':')).map(c=>c.name);
      if(task===15&&proof){const file=out+'/'+row.id+'.proof.json',bytes=await readFile(file);
        return {id:row.id,feature:row.feature,source:row.source,scenario:'Task15 '+selected+' actual shipping UI / native model and fuel corpus',
          invocation,
          binaryObservable:{modelScenarios:proof.scenarios.map(s=>({label:s.label,runId:s.runId,generation:s.generation,acceptedStep:s.acceptedStep,applicable:s.modelApplicable})),rowArtifact:file},
          artifact:artifactBinding(file,bytes),assertionNames:names,passed:proof.scenarios.length===(shipping?6:4)&&names.length>0&&names.every(name=>checks.some(c=>c.name===name&&c.passed===true))};}
      const observation=observedRows.find(o=>o.id===row.id);
      return {id:row.id,feature:row.feature,source:row.source,scenario:'task'+task+' '+selected+' actual default main',
        binaryObservable:observation??{configurationPanelMounted:true},artifact:out+'/qt-dom-observations.json',passed:false,
        reason:'Original row requires its exact host capability/evidence; missing behavior cannot be inferred from mounted text.'};
    }));
    await json(out+'/coverage.json',{task,case:selected,inventory:{path:inventoryFile,sha256:sha(inventoryBytes)},criteria,
      scopedBehaviorAssertions:checks.filter(c=>c.kind==='behavior'&&c.passed).length,fullTaskClosed:task===15&&criteria.every(c=>c.passed)&&(!shipping||domainSummary?.totalSlots===533)});
    if(task===14&&process.env.TASK14_DISPOSE_MODULE){const disposeScenario=await import(pathToFileURL(process.env.TASK14_DISPOSE_MODULE));await disposeScenario.run({page,state,check,json,out});}
  }catch(error){failure=error;
    if(shipping){try{const pageFaults=page?await Promise.race([page.evaluate(()=>({faults:window.nativeQaTransportFaults??null,overflow:window.nativeQaTransportFaultOverflow??null})),delay(DIAGNOSTIC_PROBE_MS).then(()=>null)]).catch(()=>null):null;
        await writeJson(out+'/transport-recoveries.json',{max:TRANSPORT_RECOVERY_MAX,incomplete:true,failure:error.message,recoveryAttempts:transportRecoveries,pageFaults});}
      catch(writeError){cleanup.push({label:'transport-recoveries-on-failure',error:writeError.message});}}
    if(deferredMode){deferredFailure={error:{message:error.message,stack:error.stack},snapshot:null,png:null,trafficEnd:null};
      if(page){try{deferredFailure.trafficEnd=await page.evaluate(()=>window.nativeQaTraffic?.length??0);
        const snapshot=omowrightSafe(await page.snapshot());if(Buffer.byteLength(snapshot)>2*1024*1024)throw Error('B failure snapshot byte cap exceeded');deferredFailure.snapshot=snapshot;
        const png=await page.screenshot({type:'png'});if(png.length>16*1024*1024)throw Error('B failure PNG byte cap exceeded');deferredFailure.png=png;
      }catch(captureError){deferredCaptureErrors.push({stage:'live-failure-proof',message:captureError.message});}}
    }else{await json(out+'/error.json',{message:error.message,stack:error.stack});if(page){await writeFile(out+'/failure.snapshot.txt',omowrightSafe(await page.snapshot()));await json(out+'/traffic-at-failure.json',await page.evaluate(()=>window.nativeQaTraffic??[]));await writeFile(out+'/failure.png',await page.screenshot({type:'png'}));}}
  }
  finally{
    clearInterval(memoryTimer);memorySample('cleanup');
    const cleanupStarted=performance.now();
    let timingTerminalConfirmed=!service;
    if((timingEnabled||shipping)&&service){try{const receipt=await timed('cleanup.service','shutdown-before-timing-flush',()=>service.close());cleanup.push(receipt);
        timingTerminalConfirmed=receipt.exitCode===0&&receipt.portClosed&&receipt.tokenRemoved;}
      catch(error){failure??=error;cleanup.push({label:'service-before-timing-flush',error:error.message});}}
    if(deferredMode){nativeLive=false;
      if(page&&timingTerminalConfirmed&&flushDeferred&&!deferredExportFailed){try{await flushDeferred(false);}
        catch(error){failure??=error;deferredCaptureErrors.push({stage:'post-terminal-export',message:error.message});}}
      if(deferredFailure){try{await writeJson(out+'/error.json',deferredFailure.error);
        if(deferredFailure.snapshot!==null)await writeFile(out+'/failure.snapshot.txt',deferredFailure.snapshot);
        if(deferredFailure.png!==null)await writeFile(out+'/failure.png',deferredFailure.png);
        if(page&&timingTerminalConfirmed&&fullTrafficForB&&!deferredExportFailed){try{const all=await fullTrafficForB();await writeJson(out+'/traffic-at-failure.json',all.slice(0,deferredFailure.trafficEnd??0));await writeJson(out+'/traffic-after-failure-terminal.json',all);}
          catch(error){failure??=error;deferredCaptureErrors.push({stage:'full-failure-traffic',message:error.message});}}
      }catch(error){failure??=error;deferredCaptureErrors.push({stage:'failure-proof-write',message:error.message});}}
    }
    if(timingEnabled&&page&&timingTerminalConfirmed){try{retainBrowserTiming(await page.evaluate(()=>({client:window.nativeQaTiming?.snapshot(),harness:window.nativeQaStageTiming})));}
      catch(error){failure??=error;cleanup.push({label:'timing-capture',error:error.message});}}
    if(browser){try{const child=browser.browserProcess;await register(child.pid,'browser-before-close','browser');if(page)await page.goto('about:blank',{waitUntil:'commit'});await browser.close();await until(async()=>child.exitCode!==null||child.signalCode!==null,Boolean,'browser exit',15000);browserClosed=true;}catch(error){failure??=error;cleanup.push({label:'browser',error:error.message});}}
    for(const resource of resources){if(resource.closed)continue;try{cleanup.push(await resource.close());}catch(error){failure??=error;cleanup.push({label:resource.label,error:error.message});}}
    if(owned.length){try{sync('wait-owned-exit',[python,'-X','utf8','-B','-m','tools.three_qa_native_ui','--wait-owned',out+'/owned-processes.json']);}catch(error){failure??=error;cleanup.push({label:'owned-wait',error:error.message});}
      try{sync('owned-cleanup-audit',[python,'-X','utf8','-B','-m','tools.three_qa_native_ui','--cleanup',out+'/owned-processes.json',out+'/owned-cleanup.json']);
        ownedCleanupConfirmed=JSON.parse(await readFile(out+'/owned-cleanup.json','utf8')).confirmed===true;}catch(error){failure??=error;cleanup.push({label:'owned-audit',error:error.message});}}
    else ownedCleanupConfirmed=true;
    // Staged before profile removal so a later escaping error still leaves the tail; removed again on a final PASS.
    const chromeLogErrors=[];let chromeLogStaged=false;
    if(profile){let handle=null;try{handle=await open(profile+'/chrome_debug.log','r');const size=(await handle.stat()).size;const length=Math.min(size,CHROME_LOG_TAIL_BYTES);
        const tail=Buffer.alloc(length);const {bytesRead}=await handle.read(tail,0,length,size-length);await writeFile(out+'/chrome-debug-tail.log',tail.subarray(0,bytesRead));chromeLogStaged=true;}
      catch(error){chromeLogErrors.push({stage:'tail',error:error.message});}
      finally{if(handle)await handle.close().catch(error=>chromeLogErrors.push({stage:'close',error:error.message}));}}
    if(profile&&browserClosed&&ownedCleanupConfirmed){try{const target=path.resolve(profile);assert.equal(target,path.join(path.resolve(build),'profile'));
      for(const directory of [build,target]){const info=await lstat(directory);assert.ok(info.isDirectory()&&!info.isSymbolicLink(),'profile owner must be a plain directory');assert.equal((await realpath(directory)).toLowerCase(),path.resolve(directory).toLowerCase(),'profile owner cannot traverse a reparse path');}
      await rm(target,{recursive:true});profileRemoved=true;}catch(error){failure??=error;cleanup.push({label:'profile',error:error.message});}}
    const after=await inputs();await json(out+'/inputs-after.json',after);checks.push({name:'declared source bytes stable through actual scenario',kind:'binding',observed:after,expected:before,passed:JSON.stringify(after)===JSON.stringify(before)});
    if(JSON.stringify(after)!==JSON.stringify(before))failure??=Error('Candidate source bytes changed during scenario; fresh final binding required');
    const nativeAfter=[];for(const source of nativeSources){const actual=sha(await readFile(source.path));nativeAfter.push({...source,actualSha256:actual});
      const passed=actual===source.sha256;checks.push({name:'native source stable after actual scenario '+source.path,kind:'binding',observed:actual,expected:source.sha256,passed});if(!passed)failure??=Error('Native source closure changed during scenario; fresh integrated build required');}
    await json(out+'/native-binding-after.json',nativeAfter);
    await json(out+'/commands.json',commands);await json(out+'/actions.json',actions);await json(out+'/assertions.json',checks);await json(out+'/images.json',images);await json(out+'/views.json',views);
    await json(out+'/cleanup.json',{confirmed:(!browser||browserClosed)&&ownedCleanupConfirmed&&(!profile||profileRemoved)&&cleanup.every(r=>r.exitCode===0&&r.portClosed&&r.tokenRemoved),browserClosed,
      profileRemoved:!profile||profileRemoved,ownedCleanupConfirmed,resources:cleanup});
    if(deferredMode){const unexported=[...deferredHandles.values()].filter(entry=>!entry.exported).map(entry=>entry.observation.id);
      const incomplete=[...deferredReports.values()].some(report=>report.traffic.incomplete||report.traffic.drained!==report.traffic.queuedResponses||report.traffic.pumped!==report.traffic.queuedResponses||report.traffic.activePumps!==0||report.traffic.pendingPumps!==0)||deferredExportFailed||deferredCaptureErrors.length>0||unexported.length>0||deferredFiles.stats().pending>0||deferredSampleChecks.stats().pending>0;
      if(incomplete)failure??=Error('B observer capture/assertion evidence incomplete');
      await writeJson(out+'/deferred-observer-summary.json',{variant:diagnosticVariant,module:deferredModule,moduleSha256:process.env.TASK15_DEFERRED_OBSERVER_SHA256,limits:{...deferredHelper.LIMITS,maxDocuments:2,maxExplicitTerminalDrains:12,maxDeferredSampleChecks:16,maxFailureSnapshotBytes:2*1024*1024,maxFailurePngBytes:16*1024*1024},viewCount,viewChargeBytes,terminalDrains:deferredDrainCalls,documents:[...deferredReports],files:deferredFiles.stats(),sampleChecks:deferredSampleChecks.stats(),unexported,errors:deferredCaptureErrors,incomplete});}
    if(timingEnabled){recordTiming('cleanup',cleanupStarted,'owned shutdown',failure?'error':'ok');
      await json(out+'/timing-browser.json',{terminalConfirmed:timingTerminalConfirmed,segmentLimit:8,segmentsDropped:timingSegmentsDropped,segments:[...browserTimings.values()]});await json(out+'/timing-node.json',{clock:'performance.now (Node process only)',limit:8192,dropped:timingDropped,terminalConfirmed:timingTerminalConfirmed,records:timingRecords});}
    if(!failure&&chromeLogStaged){try{await rm(out+'/chrome-debug-tail.log');}catch(error){chromeLogErrors.push({stage:'remove-on-pass',error:error.message});}}
    if(failure&&chromeLogErrors.length){try{await writeJson(out+'/chrome-debug-log-errors.json',chromeLogErrors);}catch(error){console.error('chrome-debug-log-errors write failed: '+error.message);}}
    await json(out+'/result.json',{task,case:selected,status:failure?'FAIL':'PASS',diagnosticVariant,totalAssertions:checks.length,behaviorAssertions:checks.filter(c=>c.kind==='behavior').length,screenshotChecks:images.length,runIds:[...new Set(views.map(v=>v.view.job.runId))],store:build+'/store',out,build,
      fullTask14:false,fullTask15:task===15&&rowProofs.size===157&&!failure&&(!shipping? !deferredMode:shippingRawVerified&&domainSummary?.totalSlots===533&&cadenceDistinct>=611&&shippingDownloads.length===3&&matrixScenarios.length===8),scientificStatus:'unvalidated'});await json(path.resolve(evidence,'browser-latest.json'),{out,build,status:failure?'FAIL':'PASS'});
  }
  if(failure)throw failure;
});
function omowrightSafe(value){return JSON.stringify(value,null,2);}
