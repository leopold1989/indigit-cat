import test from 'node:test';
import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {NativeClient,NativeError,API,EXPORT_API,EXPORT_LIMITS,digest,exportIntent,parseExportReceipt,object} from '../src/native-client.ts';
import type {NativeRun,ExportReceipt} from '../src/native-client.ts';
import {NativeExportController,NativeExportPanel,assertExportContext,exportAvailability,exportDownload} from '../src/ui/native-export.ts';

const identity={model:'legacy',modelVersion:'unit',integrator:'unit',configId:'config',configSha256:'a'.repeat(64),geometrySha256:'b'.repeat(64),backendVersion:'unit',binarySha256:'c'.repeat(64)};
function run(model='legacy',state:NativeRun['job']['state']='paused'):NativeRun {return {job:{runId:'export_run',state,error:null,process:null,artifacts:[],status:{generation:3,acceptedStep:7,committedStep:7,lastCommandSequence:4,identity:{...identity,model},durable:true,recordingStatus:'recording',engineeringValidation:'pending',scientificStatus:'unvalidated'}},samples:[{generation:3,acceptedStep:7,status:state,model,modelVersion:'unit',integrator:'unit',units:'SI',coordinates:'RH',scientificStatus:'unvalidated',durable:false,sides:[{id:'A',powertrain:'electric',motion:{timeS:1,speedMps:3},extended:null,quantities:[]}]}],artifacts:[]};}
const selection=(value=run())=>({run:value,side:'A' as const,historical:false,pending:false,uncertain:false});
async function fixture(options:{page?:(v:Record<string,unknown>)=>Record<string,unknown>;postGate?:Promise<void>;contextGate?:Promise<void>;contextEntered?:()=>void;pageGate?:Promise<void>;pageEntered?:()=>void;bytes?:Uint8Array;eligible?:boolean;reason?:string;model?:string;sideIds?:readonly ('A'|'B')[];conflict?:boolean}={}) {
  const bytes=options.bytes??new Uint8Array([239,187,191,65,13,10,0,255,13,10]),exportId='e'.repeat(32),posted:unknown[]=[],routes:string[]=[];
  const context={apiVersion:EXPORT_API,kind:'nativeExportContext',runId:'export_run',generation:3,expectedAcceptedStep:7,expectedCommandSequence:4,expectedJournalSha256:'d'.repeat(64),identity:{...identity,model:options.model??'legacy'},sideIds:options.sideIds??['A'],eligible:options.eligible??true,reason:options.eligible===false?(options.reason??'native recording not eligible'):null,scientificStatus:'unvalidated'};
  const artifacts=await Promise.all([['csv','text/csv'],['manifest','application/json'],['receipt','application/json']].map(async([suffix,mediaType])=>({artifactId:'export_'+exportId+'_'+suffix,sha256:await digest(bytes),bytes:bytes.length,mediaType})));
  const receipt={apiVersion:EXPORT_API,kind:'nativeExportReceipt',runId:'export_run',generation:3,sideId:'A',exportId,acceptedStep:7,commandSequence:4,journalSha256:'d'.repeat(64),boundarySha256:'f'.repeat(64),completeness:options.model==='dynamic'?'complete':'partial',scientificStatus:'unvalidated',artifacts};
  const transport:typeof fetch=async(input,init)=>{
    const route=String(input);routes.push(route);
    if(route==='/api/v1/session')return Response.json({token:'unit_token'});
    if(route==='/api/v1/capabilities')return Response.json({apiVersion:API,kind:'capabilities',nativeModels:[identity]});
    if(route==='/api/v1/schema')return Response.json({$defs:{run:{properties:{apiVersion:{const:API}}}},'x-nativeExport':{version:EXPORT_API,route:'/api/v1/runs/{runId}/exports',scientificStatus:'unvalidated'}});
    assert.equal(new Headers(init?.headers).get('Authorization'),'Bearer unit_token');
    if(route==='/api/v1/runs/export_run/exports'){
      if(init?.method==='POST'){const intent=object(JSON.parse(String(init.body)));posted.push(intent);await options.postGate;if(options.conflict)return Response.json({apiVersion:API,kind:'error',error:{code:'IdempotencyConflict',reason:'controlled conflict',retryable:false}},{status:409});return Response.json({...receipt,sideId:intent.sideId});}
      options.contextEntered?.();await options.contextGate;return Response.json(context);
    }
    if(route==='/api/v1/runs/export_run/exports/'+exportId)return Response.json(receipt);
    const url=new URL(route,'http://unit.invalid'),ref=artifacts.find(a=>url.pathname.endsWith('/'+a.artifactId));assert.ok(ref,'only known artifact refs');
    const offset=Number(url.searchParams.get('offset')),limit=Number(url.searchParams.get('limit')),chunk=bytes.slice(offset,offset+limit),next=offset+chunk.length;
    const page={apiVersion:EXPORT_API,kind:'nativeExportPage',runId:'export_run',generation:3,exportId,artifactId:ref.artifactId,sha256:ref.sha256,mediaType:ref.mediaType,offset,totalBytes:bytes.length,nextOffset:next===bytes.length?null:next,data:Buffer.from(chunk).toString('base64')};
    options.pageEntered?.();await options.pageGate;
    return Response.json(options.page?options.page(page):page);
  };
  const client=new NativeClient('',transport);await client.connect();return {client,bytes,context,receipt,posted,routes};
}
test('E01 context discovery and one closed CAS intent download exact CSV/manifest/provenance bytes',async()=>{
  // Given a real client with an explicitly synthetic HTTP boundary and non-normalizable bytes.
  const f=await fixture(),controller=new NativeExportController(f.client,()=>{},()=> 'one.intent');controller.setSelection(selection());
  // When one user context read and one export are performed.
  await controller.refreshContext();const bundle=await controller.export();assert.ok(bundle);
  // Then closed CAS fields, all three files and exact Blob bytes survive.
  assert.equal(f.posted.length,1);assert.deepEqual(f.posted[0],exportIntent(f.context,'A','one.intent'));
  assert.equal(bundle.receipt.completeness,'partial');assert.equal(bundle.files.length,3);
  for(const file of bundle.files){assert.deepEqual(file.bytes,f.bytes);const download=exportDownload(file,bundle.receipt);assert.deepEqual(new Uint8Array(await download.blob.arrayBuffer()),f.bytes);}
  if(process.env.EXPORT_UI_EVIDENCE){writeFileSync(process.env.EXPORT_UI_EVIDENCE+'/E01-exact-download.unit.bin',new Uint8Array(await exportDownload(bundle.files[0],bundle.receipt).blob.arrayBuffer()));writeFileSync(process.env.EXPORT_UI_EVIDENCE+'/E01-closed-intent.unit.json',JSON.stringify(f.posted,null,2));}
});
test('E02 duplicate user clicks share one stable idempotency intent and one in-flight POST',async()=>{
  // Given a held export response.
  let release:(()=>void)|undefined;const gate=new Promise<void>(resolve=>{release=resolve;}),f=await fixture({postGate:gate}),c=new NativeExportController(f.client,()=>{},()=> 'duplicate.intent');c.setSelection(selection());await c.refreshContext();
  // When export is requested twice before its original response settles.
  const a=c.export(),b=c.export();assert.equal(a,b);assert.ok(release);release();await a;
  // Then only one native export intent exists.
  assert.equal(f.posted.length,1);assert.equal(c.completed.length,1);
});
for(const drift of ['pending','generation','side','historical','sequence']as const)test('E03 late receipt discarded after '+drift,async()=>{
  // Given a real controller and held response, with original context accepted.
  let release:(()=>void)|undefined;const gate=new Promise<void>(r=>{release=r;}),f=await fixture({postGate:gate}),c=new NativeExportController(f.client);const before=run();c.setSelection(selection(before));await c.refreshContext();const pending=c.export();
  // When a selection/command/reset boundary drifts before the response arrives.
  const s=before.job.status;assert.ok(s);const changed=drift==='generation'?{...before,job:{...before.job,status:{...s,generation:4}}}:drift==='sequence'?{...before,job:{...before.job,status:{...s,lastCommandSequence:5}}}:before;
  c.setSelection({...selection(changed),pending:drift==='pending',historical:drift==='historical',side:drift==='side'?'B':'A'});assert.ok(release);release();
  // Then old immutable results never become current downloads.
  assert.equal(await pending,null);assert.equal(c.completed.length,0);assert.equal(c.state.kind,'idle');
});
test('E04 late context is discarded even when pending reset returns to the original tuple',async()=>{
  // Given a context GET held in transport.
  let release:(()=>void)|undefined,entered:(()=>void)|undefined;const gate=new Promise<void>(r=>{release=r;}),contextEntered=new Promise<void>(r=>{entered=r;}),f=await fixture({contextGate:gate,contextEntered:()=>entered?.()}),c=new NativeExportController(f.client);c.setSelection(selection());const pending=c.refreshContext();await contextEntered;
  // When reset becomes pending and then clears without a replacement accepted view.
  c.setSelection({...selection(),pending:true});c.setSelection(selection());assert.ok(release);release();await pending;
  // Then epoch isolation rejects the old GET rather than restoring stale eligibility.
  assert.equal(c.state.kind,'idle');assert.equal(f.posted.length,0);
});
test('E05 dynamic is Completed/A only and native ineligible context remains a typed refusal',async()=>{
  // Given a dynamic paused run and an authoritative refused context.
  assert.ok(exportAvailability(selection(run('dynamic','paused'))));assert.equal(exportAvailability(selection(run('dynamic','completed'))),null);
  const f=await fixture({eligible:false}),c=new NativeExportController(f.client);c.setSelection(selection());
  // When context is read.
  await c.refreshContext();
  // Then no browser completeness/stability flag manufactures eligibility.
  assert.equal(c.state.kind,'error');assert.equal(f.posted.length,0);assert.throws(()=>assertExportContext({...f.context,generation:4},selection()),NativeError);
});
test('E06 typed conflict is retained without automatic or repeated user-intent POST',async()=>{
  // Given a server idempotency conflict.
  const f=await fixture({conflict:true}),c=new NativeExportController(f.client);c.setSelection(selection());await c.refreshContext();
  // When export fails and a second click is attempted without a new context.
  await c.export();await assert.rejects(()=>c.export(),NativeError);
  // Then the original typed refusal is visible and no retry was sent.
  assert.equal(c.state.kind,'error');if(c.state.kind==='error')assert.equal(c.state.error.code,'IdempotencyConflict');assert.equal(f.posted.length,1);
});
const badPages={
  generation:{generation:4},run:{runId:'other'},export:{exportId:'1'.repeat(32)},artifact:{artifactId:'other'},hash:{sha256:'1'.repeat(64)},type:{mediaType:'application/xml'},offset:{offset:1},total:{totalBytes:999},
  base64:{data:'AA=\r\n'},padBits:{data:'/x=='},empty:{data:''},truncated:{data:'QQ==',nextOffset:null},noProgress:{nextOffset:0},oversized:{data:Buffer.alloc(65537).toString('base64')},wrongBytes:{data:Buffer.from('different!').toString('base64')},
}as const;
for(const [name,override]of Object.entries(badPages))test('E07 byte page rejects '+name+' without retry',async()=>{
  // Given a known receipt and one malformed/unscoped generic byte page.
  const f=await fixture({page:p=>({...p,...override})}),receipt=parseExportReceipt(f.receipt),descriptor=receipt.artifacts[0];assert.ok(descriptor);
  // When strict generic byte paging reads it.
  await assert.rejects(()=>f.client.exportBytes(receipt,descriptor),NativeError);
  // Then no sample-array parser or history retry is used.
  assert.equal(f.routes.filter(r=>r.includes('/artifacts/')).length,1);
});
test('E08 genuine multiple byte pages make exact bounded progress and final hash',async()=>{
  // Given an original file just larger than one page.
  const bytes=Uint8Array.from({length:65539},(_,i)=>i%256),f=await fixture({bytes}),receipt=parseExportReceipt(f.receipt),descriptor=receipt.artifacts[0];assert.ok(descriptor);
  // When both generic pages are read.
  const actual=await f.client.exportBytes(receipt,descriptor);
  // Then the exact bytes and page boundary survive.
  assert.deepEqual(actual,bytes);assert.equal(f.routes.filter(r=>r.includes('/artifacts/')).length,2);
});
test('E09 oversized descriptor and missing receipt file are refused before any page allocation/request',async()=>{
  // Given a server receipt beyond the explicit browser ceiling, or with an absent file.
  const f=await fixture();
  // When metadata crosses the receipt boundary.
  assert.throws(()=>parseExportReceipt({...f.receipt,artifacts:f.receipt.artifacts.map(a=>({...a,bytes:EXPORT_LIMITS.fileBytes+1}))}),NativeError);
  assert.throws(()=>parseExportReceipt({...f.receipt,artifacts:f.receipt.artifacts.slice(0,2)}),NativeError);
  // Then no page read occurs.
  assert.equal(f.routes.filter(r=>r.includes('/artifacts/')).length,0);
});
test('E10 late byte page cannot publish downloads after reset or selection drift',async()=>{
  // Given one held original byte page after an accepted export receipt.
  let release:(()=>void)|undefined,entered:(()=>void)|undefined;const gate=new Promise<void>(r=>{release=r;}),pageEntered=new Promise<void>(r=>{entered=r;});
  const f=await fixture({pageGate:gate,pageEntered:()=>entered?.()}),c=new NativeExportController(f.client);c.setSelection(selection());await c.refreshContext();const pending=c.export();await pageEntered;
  // When reset becomes pending while bytes are still being read.
  c.setSelection({...selection(),pending:true});assert.ok(release);release();
  // Then partial files are discarded atomically and no later file or native retry is requested.
  assert.equal(await pending,null);assert.equal(c.completed.length,0);assert.equal(f.posted.length,1);assert.equal(f.routes.filter(r=>r.includes('/artifacts/')).length,1);
});
test('E11 verified old exports stay historical with identical bytes after generation selection changes',async()=>{
  // Given a successfully verified immutable export bundle.
  const f=await fixture(),c=new NativeExportController(f.client);c.setSelection(selection());await c.refreshContext();const bundle=await c.export();assert.ok(bundle);assert.equal(c.isCurrent(bundle),true);
  // When the accepted selected generation changes.
  const value=run(),s=value.job.status;assert.ok(s);c.setSelection(selection({...value,job:{...value.job,status:{...s,generation:4}}}));
  // Then original files persist but never label the current generation as exported.
  assert.equal(c.isCurrent(bundle),false);assert.equal(c.completed[0],bundle);for(const file of bundle.files)assert.deepEqual(file.bytes,f.bytes);
});
test('E12 immutable receipt GET uses the published route and retains original boundary fields',async()=>{
  // Given a registered successful immutable receipt.
  const f=await fixture();
  // When the real client reads its exact export identity.
  const receipt=await f.client.readExport('export_run','e'.repeat(32));
  // Then historical receipt retrieval remains separate from current context authority.
  assert.equal(receipt.generation,3);assert.equal(receipt.acceptedStep,7);assert.equal(receipt.commandSequence,4);assert.equal(receipt.completeness,'partial');assert.equal(f.posted.length,0);
});

// Event-level unit seam for the real NativeExportPanel; no layout/browser/native proof.
class ExportPanelNode extends EventTarget {
  readonly children:ExportPanelNode[]=[];readonly dataset:Record<string,string>={};readonly attributes=new Map<string,string>();
  className='';disabled=false;type='';href='';download='';onclick:((event:Event)=>void)|null=null;onchange:((event:Event)=>void)|null=null;
  private ownText='';private ownValue:string|undefined;
  readonly tag:string;private readonly activate:(node:ExportPanelNode)=>void;
  constructor(tag:string,activate:(node:ExportPanelNode)=>void){super();this.tag=tag;this.activate=activate;}
  get textContent():string{return this.ownText+this.children.map(n=>n.textContent).join('');}
  set textContent(value:string){this.ownText=value;this.children.length=0;super.dispatchEvent(new Event('unit-text-change'));}
  get options():ExportPanelNode[]{return this.children.filter(n=>n.tag==='option');}
  get value():string{return this.ownValue??this.options[0]?.value??'';}
  set value(value:string){this.ownValue=value;}
  append(...nodes:ExportPanelNode[]):void{this.children.push(...nodes);}
  replaceChildren(...nodes:ExportPanelNode[]):void{this.children.length=0;this.append(...nodes);}
  setAttribute(name:string,value:string):void{this.attributes.set(name,value);}
  getAttribute(name:string):string|null {if(name.startsWith('data-'))return this.dataset[name.slice(5).replace(/-([a-z])/g,(_,c:string)=>c.toUpperCase())]??null;return this.attributes.get(name)??null;}
  override dispatchEvent(event:Event):boolean {const result=super.dispatchEvent(event);if(event.type==='change')this.onchange?.(event);if(event.type==='click'){this.onclick?.(event);if(this.tag==='a'&&!event.defaultPrevented)this.activate(this);}return result;}
  click():void{if(!this.disabled)this.dispatchEvent(new Event('click',{cancelable:true}));}
  querySelectorAll(selector:string):ExportPanelNode[]{
    const match=selector.match(/^([\w-]+)?(?:\[([^=\]]+)(?:="([^"]*)")?\])?$/);assert.ok(match,'supported focused unit selector');
    return this.children.flatMap(child=>{
      const tagMatches=!match[1]||child.tag===match[1],value=match[2]?child.getAttribute(match[2]):null;
      const attributeMatches=!match[2]||(value!==null&&(match[3]===undefined||value===match[3]));
      return [...(tagMatches&&attributeMatches?[child]:[]),...child.querySelectorAll(selector)];
    });
  }
  querySelector(selector:string):ExportPanelNode|null{return this.querySelectorAll(selector)[0]??null;}
}
function panelNode(value:unknown):ExportPanelNode {assert.ok(value instanceof ExportPanelNode);return value;}
function panelHarness(t:test.TestContext,client:NativeClient){
  const prior=Reflect.get(globalThis,'document'),create=URL.createObjectURL,revoke=URL.revokeObjectURL,blobs=new Map<string,Blob>(),activated:{url:string;filename:string}[]=[];
  const activate=(node:ExportPanelNode)=>activated.push({url:node.href,filename:node.download});
  Reflect.set(globalThis,'document',{createElement:(tag:string)=>new ExportPanelNode(tag,activate)});
  URL.createObjectURL=blob=>{const url=create(blob);blobs.set(url,blob);return url;};
  const host=document.createElement('section'),panel=new NativeExportPanel(host,client),root=panelNode(host);
  t.after(()=>{panel.dispose();for(const url of blobs.keys())revoke(url);URL.createObjectURL=create;if(prior===undefined)Reflect.deleteProperty(globalThis,'document');else Reflect.set(globalThis,'document',prior);});
  const get=(selector:string)=>{const node=root.querySelector(selector);assert.ok(node);return node;};
  const wait=(kind:string):Promise<void>=>{
    if(panel.controller.state.kind===kind)return Promise.resolve();
    return new Promise((resolve,reject)=>{const status=get('output'),onChange=()=>{if(panel.controller.state.kind===kind){clearTimeout(timer);status.removeEventListener('unit-text-change',onChange);resolve();}};
      const timer=setTimeout(()=>{status.removeEventListener('unit-text-change',onChange);reject(new Error('Panel event did not reach '+kind));},3000);status.addEventListener('unit-text-change',onChange);onChange();});
  };
  return {panel,root,get,wait,blobs,activated};
}
function panelArtifact(name:string,value:unknown):void {if(process.env.EXPORT_UI_EVIDENCE)writeFileSync(process.env.EXPORT_UI_EVIDENCE+'/'+name+'.panel-event-unit.json',JSON.stringify({scope:'Actual NativeExportPanel handlers in a synthetic event/DOM seam; NOT browser/native/visual evidence',observed:value},null,2));}

test('P01 actual panel context click performs discovery and GET without creating an export',async t=>{
  // Given the real panel, real NativeClient and a synthetic HTTP/event boundary.
  const f=await fixture(),h=panelHarness(t,f.client);h.panel.update(selection());const context=h.get('button[data-export-action="context"]'),create=h.get('button[data-export-action="create"]');assert.equal(create.disabled,true);
  // When its actual context button is clicked.
  context.click();await h.wait('ready');
  // Then discovery/context ran, no POST occurred, and the actual create button becomes usable.
  assert.equal(f.routes.filter(r=>r==='/api/v1/schema').length,2);assert.equal(f.routes.filter(r=>r==='/api/v1/runs/export_run/exports').length,1);assert.equal(f.posted.length,0);assert.equal(create.disabled,false);assert.equal(h.get('output').dataset.exportState,'ready');
  panelArtifact('P01-context-click',{routes:f.routes,posts:f.posted,createDisabled:create.disabled,state:h.get('output').dataset.exportState});
});
test('P02 actual side change invalidates context and create click posts the selected native side',async t=>{
  // Given a real panel with accepted A/B sides and both sides allowed by context.
  const f=await fixture({sideIds:['A','B']}),h=panelHarness(t,f.client),value=run(),sample=value.samples[0];assert.ok(sample);const a=sample.sides[0];assert.ok(a);
  h.panel.update(selection({...value,samples:[{...sample,sides:[a,{...a,id:'B'}]}]}));h.get('button[data-export-action="context"]').click();await h.wait('ready');
  // When the actual select change handler selects B, followed by explicit context/create clicks.
  const side=h.get('select[aria-label="原生导出侧"]');side.value='B';side.dispatchEvent(new Event('change'));assert.equal(h.get('button[data-export-action="create"]').disabled,true);
  h.get('button[data-export-action="context"]').click();await h.wait('ready');h.get('button[data-export-action="create"]').click();await h.wait('complete');
  // Then one intent names B and all three real panel links were produced for that receipt.
  assert.equal(f.posted.length,1);assert.equal(object(f.posted[0]).sideId,'B');assert.equal(h.root.querySelectorAll('a[data-export-artifact]').length,3);assert.equal(h.panel.controller.completed[0]?.receipt.sideId,'B');
  panelArtifact('P02-side-create',{selected:side.value,intents:f.posted,links:h.root.querySelectorAll('a[data-export-artifact]').map(link=>({artifactId:link.dataset.exportArtifact,filename:link.download}))});
});
test('P03 actual panel anchor activations expose all three exact Blob payloads and filenames',async t=>{
  // Given the production panel after a verified export.
  const f=await fixture(),h=panelHarness(t,f.client);h.panel.update(selection());h.get('button[data-export-action="context"]').click();await h.wait('ready');h.get('button[data-export-action="create"]').click();await h.wait('complete');
  // When each actual created anchor is activated in the event seam.
  const anchors=h.root.querySelectorAll('a[data-export-artifact]');for(const anchor of anchors)anchor.click();
  // Then href/download attributes reference exact Blob bytes, not normalized text or a controller-only result.
  assert.equal(h.activated.length,3);assert.equal(h.blobs.size,3);const observed=[];
  for(const anchor of anchors){const blob=h.blobs.get(anchor.href);assert.ok(blob);const bytes=new Uint8Array(await blob.arrayBuffer());assert.deepEqual(bytes,f.bytes);assert.equal(await digest(bytes),anchor.dataset.sha256);assert.ok(anchor.download.startsWith('export_run-g3-A-'));
    observed.push({artifactId:anchor.dataset.exportArtifact,filename:anchor.download,type:blob.type,bytes:bytes.length,sha256:await digest(bytes)});
    if(process.env.EXPORT_UI_EVIDENCE)writeFileSync(process.env.EXPORT_UI_EVIDENCE+'/P03-'+anchor.dataset.exportArtifact+'.anchor-unit.bin',bytes);
  }
  assert.equal(observed.filter(file=>file.filename.endsWith('.csv')).length,1);assert.equal(observed.filter(file=>file.filename.endsWith('.native-manifest.json')).length,1);assert.equal(observed.filter(file=>file.filename.endsWith('.provenance.json')).length,1);
  panelArtifact('P03-anchor-activation',observed);
});
test('P04 mapped unavailable context reason reaches the actual panel and blocks create clicks',async t=>{
  // Given an extended identity with authoritative eligible=false and a mapped-domain refusal reason.
  const reason='UnsupportedCombination at /domain/mappedAero: no approved native mapped/domain admission route',f=await fixture({model:'extended',eligible:false,reason}),h=panelHarness(t,f.client);h.panel.update(selection(run('extended')));
  // When context is read through the real panel event, then its disabled create button is clicked.
  h.get('button[data-export-action="context"]').click();await h.wait('error');const create=h.get('button[data-export-action="create"]');create.click();
  // Then the native reason is displayed, with no POST or download link; no broad extended-model inference.
  assert.equal(create.disabled,true);assert.ok(h.get('output').textContent.includes(f.context.reason??''));assert.equal(f.posted.length,0);assert.equal(h.root.querySelectorAll('a[data-export-artifact]').length,0);
  panelArtifact('P04-mapped-unavailable',{inputReason:f.context.reason,status:h.get('output').textContent,disabled:create.disabled,posts:f.posted,links:h.root.querySelectorAll('a').length});
});
