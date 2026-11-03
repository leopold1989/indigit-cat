import {NativeError,EXPORT_LIMITS,exportIntent,sameIdentity} from '../native-client.ts';
import type {NativeClient,NativeRun,ExportContext,ExportReceipt,ExportFile} from '../native-client.ts';
import {element} from './telemetry.ts';

export type ExportSelection={readonly run:NativeRun|null;readonly side:'A'|'B';readonly historical:boolean;readonly pending:boolean;readonly uncertain:boolean};
export type ExportBundle={readonly epoch:number;readonly receipt:ExportReceipt;readonly files:readonly ExportFile[]};
type ExportState=
  |{readonly kind:'idle'}|{readonly kind:'loading'}|{readonly kind:'ready';readonly context:ExportContext}
  |{readonly kind:'exporting';readonly context:ExportContext;readonly idempotencyKey:string}
  |{readonly kind:'complete';readonly bundle:ExportBundle}|{readonly kind:'error';readonly error:NativeError};
type ExportClient=Pick<NativeClient,'discoverExport'|'exportContext'|'createExport'|'exportBytes'>;
function stamp(selection:ExportSelection):string {const run=selection.run,s=run?.job.status;return JSON.stringify([run?.job.runId,s?.generation,s?.acceptedStep,s?.committedStep,s?.lastCommandSequence,s?.identity,run?.job.state,run?.job.error,selection.side,selection.historical,selection.pending,selection.uncertain]);}
export function exportAvailability(selection:ExportSelection):string|null {
  const run=selection.run,s=run?.job.status;
  if(!run||!s)return '尚无已确认 native 身份 / 边界';
  if(selection.pending||selection.uncertain)return '命令 / 重置确认中或结果未知；保留已确认记录';
  if(selection.historical)return '历史代只读；不能标为当前代导出';
  if(run.job.error||!['ready','paused','completed'].includes(run.job.state)||!s.durable||s.acceptedStep!==s.committedStep)return '需要无错误的 Ready / Paused / Completed 持久边界';
  if(!run.samples.at(-1)?.sides.some(side=>side.id===selection.side))return '所选侧没有已确认 native 样本';
  if(s.identity.model==='dynamic'&&(run.job.state!=='completed'||selection.side!=='A'))return '动态模型仅 Completed / side A 完整日志可导出';
  return null;
}
export function assertExportContext(context:ExportContext,selection:ExportSelection):void {
  const reason=exportAvailability(selection);if(reason)throw new NativeError('InvalidTransition',reason);
  const run=selection.run,s=run?.job.status;
  if(!run||!s||context.runId!==run.job.runId||context.generation!==s.generation||context.expectedAcceptedStep!==s.acceptedStep||context.expectedCommandSequence!==s.lastCommandSequence||!sameIdentity(context.identity,s.identity))throw new NativeError('HashMismatch','Export context differs from accepted native identity/CAS boundary');
  if(!context.eligible||!context.sideIds.includes(selection.side))throw new NativeError('InvalidTransition',context.reason??'Native export context refused this side');
}

/** One explicit intent; local boundary drift cancels presentation, never retries a POST. */
export class NativeExportController {
  private selection:ExportSelection={run:null,side:'A',historical:false,pending:false,uncertain:false};
  private signature=stamp(this.selection);private epoch=0;private request=0;private abort:AbortController|null=null;
  private inFlight:Promise<ExportBundle|null>|null=null;private readonly archives:ExportBundle[]=[];
  private currentState:ExportState={kind:'idle'};
  private readonly client:ExportClient;private readonly changed:()=>void;private readonly makeKey:()=>string;
  constructor(client:ExportClient,changed:()=>void=()=>{},makeKey:()=>string=()=>crypto.randomUUID()){this.client=client;this.changed=changed;this.makeKey=makeKey;}
  get state():ExportState{return this.currentState;}
  get completed():readonly ExportBundle[]{return this.archives;}
  get unavailableReason():string|null{return exportAvailability(this.selection);}
  isCurrent(bundle:ExportBundle):boolean{return bundle.epoch===this.epoch&&this.unavailableReason===null;}
  setSelection(next:ExportSelection):void {
    const signature=stamp(next);this.selection=next;if(signature===this.signature)return;
    this.signature=signature;++this.epoch;++this.request;this.abort?.abort();this.abort=null;this.inFlight=null;this.currentState={kind:'idle'};this.changed();
  }
  private active(epoch:number,request:number):boolean{return this.epoch===epoch&&this.request===request&&this.unavailableReason===null;}
  async refreshContext():Promise<void> {
    if(this.currentState.kind==='exporting'||this.currentState.kind==='loading')return;
    const reason=this.unavailableReason;if(reason){this.currentState={kind:'error',error:new NativeError('InvalidTransition',reason)};this.changed();return;}
    const runId=this.selection.run?.job.runId;if(!runId)return;
    const epoch=this.epoch,request=++this.request,abort=new AbortController();this.abort=abort;this.currentState={kind:'loading'};this.changed();
    try{
      await this.client.discoverExport(abort.signal);if(!this.active(epoch,request))return;
      const context=await this.client.exportContext(runId,abort.signal);if(!this.active(epoch,request))return;
      assertExportContext(context,this.selection);this.currentState={kind:'ready',context};
    }catch(error){if(!this.active(epoch,request))return;if(error instanceof NativeError)this.currentState={kind:'error',error};else if(error instanceof Error)this.currentState={kind:'error',error:new NativeError('UnknownOutcome',error.name+': '+error.message)};else throw error;}
    finally{if(this.epoch===epoch&&this.request===request){this.abort=null;this.changed();}}
  }
  export():Promise<ExportBundle|null> {
    if(this.inFlight)return this.inFlight;
    if(this.currentState.kind!=='ready')return Promise.reject(new NativeError('InvalidTransition','请先显式读取新的原生导出上下文；失败不会自动重发'));
    const context=this.currentState.context;
    try{assertExportContext(context,this.selection);}catch(error){if(!(error instanceof NativeError))throw error;this.currentState={kind:'error',error};this.changed();return Promise.resolve(null);}
    const epoch=this.epoch,request=++this.request,abort=new AbortController(),intent=exportIntent(context,this.selection.side,this.makeKey());
    this.abort=abort;this.currentState={kind:'exporting',context,idempotencyKey:intent.idempotencyKey};
    const work=async():Promise<ExportBundle|null>=>{
      try{
        const receipt=await this.client.createExport(intent,abort.signal);if(!this.active(epoch,request))return null;
        if(context.identity.model==='dynamic'&&receipt.completeness!=='complete')throw new NativeError('InvalidTransition','Dynamic export must be complete');
        const bytes=this.archives.reduce((n,b)=>n+b.files.reduce((m,f)=>m+f.bytes.length,0),0)+receipt.artifacts.reduce((n,a)=>n+a.bytes,0);
        if(bytes>EXPORT_LIMITS.bundleBytes||this.archives.length>=12)throw new NativeError('ResourceExceeded','浏览器导出缓存已满；已有导出保留。请先保存需要的文件，再重新加载页面以释放缓存。');
        const files:ExportFile[]=[];
        for(const descriptor of receipt.artifacts){const bytes=await this.client.exportBytes(receipt,descriptor,abort.signal);if(!this.active(epoch,request))return null;files.push({descriptor,bytes});}
        const bundle={epoch,receipt,files};this.archives.push(bundle);this.currentState={kind:'complete',bundle};return bundle;
      }catch(error){if(!this.active(epoch,request))return null;if(error instanceof NativeError)this.currentState={kind:'error',error};else if(error instanceof Error)this.currentState={kind:'error',error:new NativeError('UnknownOutcome',error.name+': '+error.message)};else throw error;return null;}
      finally{if(this.epoch===epoch&&this.request===request){this.abort=null;this.inFlight=null;this.changed();}}
    };
    this.inFlight=work();this.changed();return this.inFlight;
  }
  dispose():void{++this.epoch;++this.request;this.abort?.abort();this.inFlight=null;}
}

export function exportDownload(file:ExportFile,receipt:ExportReceipt):{readonly blob:Blob;readonly filename:string} {
  const suffix=file.descriptor.artifactId.endsWith('_csv')?'.csv':file.descriptor.artifactId.endsWith('_manifest')?'.native-manifest.json':'.provenance.json';
  return {blob:new Blob([new Uint8Array(file.bytes)],{type:file.descriptor.mediaType}),filename:receipt.runId+'-g'+receipt.generation+'-'+receipt.sideId+'-'+receipt.exportId+suffix};
}
export class NativeExportPanel {
  readonly controller:NativeExportController;
  private readonly side=element('select');private readonly refresh=element('button','读取原生导出上下文');private readonly create=element('button','生成 CSV / 清单 / 来源');
  private readonly status=element('output');private readonly downloads=element('div');private readonly links=new Map<ExportBundle,HTMLElement>();private readonly urls:string[]=[];
  private selection:ExportSelection={run:null,side:'A',historical:false,pending:false,uncertain:false};
  constructor(host:HTMLElement,client:ExportClient){
    this.controller=new NativeExportController(client,()=>this.paint());
    host.className='native-export-panel';host.setAttribute('aria-label','原生数值导出');
    const label=element('label','导出侧 ');this.side.setAttribute('aria-label','原生导出侧');label.append(this.side);
    this.refresh.type='button';this.create.type='button';this.refresh.dataset.exportAction='context';this.create.dataset.exportAction='create';
    this.status.setAttribute('role','status');this.status.setAttribute('aria-live','polite');
    host.append(element('h3','原生数值导出'),element('p','CSV、原始 native 清单与 provenance 精确字节；partial 不代表完整运行。科学状态 unvalidated。浏览器每文件上限64MiB。'),label,this.refresh,this.create,this.status,this.downloads);
    this.side.onchange=()=>{this.selection={...this.selection,side:this.side.value==='B'?'B':'A'};this.controller.setSelection(this.selection);this.paint();};
    this.refresh.onclick=()=>{void this.controller.refreshContext();};this.create.onclick=()=>{void this.controller.export().catch(error=>{if(!(error instanceof NativeError))throw error;});};this.paint();
  }
  update(selection:Omit<ExportSelection,'side'>):void {
    const side=this.side.value==='B'?'B':'A',ids=selection.run?.samples.at(-1)?.sides.map(s=>s.id)??[];
    if(JSON.stringify(Array.from(this.side.options).map(o=>o.value))!==JSON.stringify(ids)){
      this.side.replaceChildren();for(const id of ids){const option=element('option',id);option.value=id;this.side.append(option);}this.side.value=ids.includes(side)?side:(ids[0]??'A');
    }
    this.selection={...selection,side:this.side.value==='B'?'B':'A'};this.controller.setSelection(this.selection);this.paint();
  }
  private paint():void {
    const state=this.controller.state,reason=this.controller.unavailableReason,busy=state.kind==='loading'||state.kind==='exporting';
    const allowed=state.kind==='ready'||state.kind==='exporting'?state.context.sideIds:null;
    for(const option of Array.from(this.side.options))option.disabled=allowed!==null&&!allowed.includes(option.value==='B'?'B':'A');
    this.side.disabled=busy||reason!==null;this.refresh.disabled=busy||reason!==null;this.create.disabled=state.kind!=='ready'||reason!==null;
    this.status.dataset.exportState=state.kind;
    switch(state.kind){
      case 'idle':this.status.textContent=reason??'请读取服务实际导出资格与 journal CAS。';break;
      case 'loading':this.status.textContent='读取 schema / 原生上下文；未提交导出意图。';break;
      case 'ready':this.status.textContent='原生允许：'+state.context.runId+' / 代 '+state.context.generation+' / step '+state.context.expectedAcceptedStep+'；科学 unvalidated。';break;
      case 'exporting':this.status.textContent='意图 '+state.idempotencyKey+' · 校验并读取精确字节；不自动重试。';break;
      case 'complete':this.status.textContent=state.bundle.receipt.completeness+' · 三份原始文件均已校验；科学 unvalidated。';break;
      case 'error':this.status.textContent=state.error.code+' · '+state.error.message+'；保留历史，需显式读取新上下文。';break;
      default:{const unreachable:never=state;throw new NativeError('InvalidType',String(unreachable));}
    }
    for(const bundle of this.controller.completed){
      let section=this.links.get(bundle);
      if(!section){section=element('section');const title=element('p');section.append(title);
        for(const file of bundle.files){const download=exportDownload(file,bundle.receipt),url=URL.createObjectURL(download.blob),link=element('a',download.filename);this.urls.push(url);link.href=url;link.download=download.filename;link.dataset.exportArtifact=file.descriptor.artifactId;link.dataset.sha256=file.descriptor.sha256;section.append(link);}
        this.links.set(bundle,section);this.downloads.append(section);
      }
      const title=section.querySelector('p');if(title)title.textContent=(this.controller.isCurrent(bundle)?'当前已校验导出':'历史不可变导出（不代表当前代）')+' · '+bundle.receipt.runId+' / generation '+bundle.receipt.generation+' / '+bundle.receipt.sideId+' · '+bundle.receipt.completeness+' · unvalidated';
    }
  }
  dispose():void{this.controller.dispose();for(const url of this.urls)URL.revokeObjectURL(url);}
}
