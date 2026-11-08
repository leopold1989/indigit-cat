import {assertCommandOutcome, confirmsReset, isTransportFailure, NativeError, sameIdentity} from '../native-client.ts';
import type {Lifecycle, NativeClient, NativeCommand, NativeRun, NativeTiming} from '../native-client.ts';
import {element} from './telemetry.ts';

export const RESET_UNAVAILABLE = '重置仅限持有原生会话的就绪 / 暂停状态；匹配持久 ACK 后切换代，历史完整保留。', HISTORICAL_UNAVAILABLE = '历史代只读；切回当前代后再执行运行、暂停、单步、重置或取消。';
export type ControlAction = NativeCommand | 'reset';
export type ControlAvailability = {readonly enabled:boolean; readonly reason:string};
const ACTIONS = [
  {command:'start',label:'运行'}, {command:'pause',label:'暂停'}, {command:'resume',label:'继续'},
  {command:'singleStep',label:'单步'}, {command:'reset',label:'重置'}, {command:'cancel',label:'取消'},
] as const;
export function commandAvailability(state: Lifecycle | null, action: ControlAction, pending=false, uncertain=false, historical=false): ControlAvailability {
  if(pending)return {enabled:false,reason:'命令确认中；禁止重复发送或并发命令。'};
  if(uncertain)return {enabled:false,reason:'命令结果未知；请只读刷新原运行以核对持久边界。'};if(historical)return {enabled:false,reason:HISTORICAL_UNAVAILABLE};
  const allowed: Readonly<Record<NativeCommand, readonly Lifecycle[]>> = {
    start:['ready'],pause:['running'],resume:['paused'],singleStep:['ready','paused'],cancel:['queued','ready','running','paused'],reset:['ready','paused'],
  };
  const enabled=state!==null && allowed[action].includes(state);
  return {enabled,reason:enabled?'':'原生生命周期 '+(state??'未选择')+' 不支持此命令。'};
}

/** Serialize commands at a confirmed boundary. A failed POST is never retried. */
export class NativeRunControls {
  private run: NativeRun | null = null;
  private epoch=0;
  private request=0;
  private pending: NativeCommand | null=null;
  private uncertain=false;private historical=false;
  private diagnostic='';
  private disposed=false;
  private readonly buttons = new Map<ControlAction, HTMLButtonElement>();
  private readonly status: HTMLOutputElement;
  private readonly reason: HTMLParagraphElement;
  private readonly refreshButton: HTMLButtonElement;
  private readonly root: HTMLElement;
  private readonly client:Pick<NativeClient,'command'|'read'>;
  private readonly onRun:(run:NativeRun)=>void;
  private readonly timing:NativeTiming|undefined;
  constructor(host:HTMLElement, client:Pick<NativeClient,'command'|'read'>,
    onRun:(run:NativeRun)=>void=()=>{},timing?:NativeTiming) {
    this.client=client;this.onRun=onRun;this.timing=timing;
    this.root=element('section');this.root.setAttribute('aria-label','原生运行控制');
    const actions=element('div','','actions');
    for(const action of ACTIONS){const button=element('button',action.label);button.type='button';button.dataset.command=action.command;
      button.addEventListener('click',()=>{void this.execute(action.command).catch(error=>{if(!(error instanceof NativeError)&&!isTransportFailure(error))throw error;});});
      this.buttons.set(action.command,button);actions.append(button);}
    this.refreshButton=element('button','只读刷新');this.refreshButton.type='button';this.refreshButton.dataset.action='refresh';
    this.refreshButton.addEventListener('click',()=>{void this.refresh().catch(error=>{if(!(error instanceof NativeError)&&!isTransportFailure(error))throw error;});});
    actions.append(this.refreshButton);this.status=element('output');this.status.setAttribute('role','status');this.status.setAttribute('aria-live','polite');
    this.reason=element('p','','tiny');this.root.append(actions,this.status,this.reason);host.replaceChildren(this.root);this.paint();
  }
  get current():NativeRun|null{return this.run;}
  get commandPending():NativeCommand|null{return this.pending;}
  get error():string{return this.diagnostic;}
  get outcomeUncertain():boolean{return this.uncertain;}
  select(run:NativeRun):void {
    if(this.disposed)throw new NativeError('InvalidTransition','Controls disposed');
    this.onRun(run);++this.epoch;++this.request;this.pending=null;this.uncertain=false;this.diagnostic='';this.run=run;this.paint();
  }
  clearSelection():void {++this.epoch;++this.request;this.run=null;this.pending=null;this.uncertain=false;this.historical=false;this.diagnostic='';this.paint();}
  private accept(next:NativeRun,previous:NativeRun):void {
    if(next.job.runId!==previous.job.runId)throw new NativeError('HashMismatch','Response run differs');
    const old=previous.job.status,now=next.job.status;
    const reset=old&&confirmsReset(next.resetConfirmation,{runId:previous.job.runId,generation:old.generation,committedStep:old.committedStep,
      acceptedStep:old.acceptedStep,lastCommandSequence:old.lastCommandSequence},next.job);
    if(old && (!now || (old.generation!==now.generation&&!reset)))throw new NativeError('StaleGeneration','Native generation differs; confirmed history retained');
    if(old && now && (!sameIdentity(old.identity,now.identity)||(!reset&&(now.acceptedStep<old.acceptedStep||now.committedStep<old.committedStep))||now.lastCommandSequence<old.lastCommandSequence))throw new NativeError('StaleSequence','Native response boundary regressed');
    this.onRun(next);this.run=next;
  }
  async refresh():Promise<boolean> {
    const previous=this.run;if(!previous||this.disposed)return false;
    // While POST is unsettled, one owner performs command readback.
    if(this.pending!==null)return false;
    const epoch=this.epoch,request=++this.request;
    try {
      const next=await this.client.read(previous.job.runId,previous);
      if(this.disposed||epoch!==this.epoch||request!==this.request)return false;
      this.accept(next,this.run??previous);this.uncertain=false;this.diagnostic='';this.paint();return true;
    } catch(error){
      if(this.disposed||epoch!==this.epoch||request!==this.request)return false;
      this.fail(error);throw error;
    }
  }
  async execute(action:ControlAction):Promise<boolean> {
    const availability=commandAvailability(this.run?.job.state??null,action,this.pending!==null,this.uncertain,this.historical);
    if(!availability.enabled){this.diagnostic=availability.reason;this.paint();return false;}
    const previous=this.run;if(!previous)return false;
    const started=this.timing?.now()??0;
    let timingScope=this.timing?.scope('command-readback',action,previous.job.runId,previous.job.status?.generation);
    let outcome:'ok'|'error'='error';
    const epoch=this.epoch;const request=++this.request;this.pending=action;this.diagnostic='';this.paint();
    try {
      const receipt=await this.client.command(previous.job,action);
      timingScope=this.timing?.scope('command-readback',receipt.intent.idempotencyKey,previous.job.runId,
        receipt.intent.expectedGeneration,receipt.intent.commandSequence);
      const next=await this.client.read(previous.job.runId,previous,receipt);
      if(this.disposed||epoch!==this.epoch||request!==this.request)return false;
      assertCommandOutcome(previous.job,receipt,next.job);
      this.accept(next,previous);this.pending=null;this.uncertain=false;this.paint();outcome='ok';return true;
    }catch(error){
      if(this.disposed||epoch!==this.epoch||request!==this.request)return false;
      this.pending=null;this.fail(error);throw error;
    }finally{
      if(timingScope)this.timing?.record('control.execute-until-aria-idle',started,timingScope,0,0,outcome);
    }
  }
  private fail(error:unknown):void {
    this.uncertain=true;
    this.diagnostic=error instanceof Error?error.name+': '+error.message:String(error);this.paint();
  }
  private paint():void {
    const started=this.timing?.now()??0;
    for(const [action,button]of this.buttons){const state=commandAvailability(this.run?.job.state??null,action,this.pending!==null,this.uncertain,this.historical);
      button.disabled=!state.enabled;button.title=state.reason;}
    this.refreshButton.disabled=this.run===null||this.pending!==null;
    this.status.textContent=(this.run?.job.runId??'未选择原生运行')+' · '+(this.run?.job.state??'unavailable')+
      (this.pending?' · 确认中 '+this.pending:this.uncertain?' · 结果未知 / 保留已确认边界':'')+' · 科学 unvalidated';
    this.root.setAttribute('aria-busy',String(this.pending!==null));
    this.reason.textContent=(this.diagnostic?this.diagnostic+' · ':'')+(this.historical?HISTORICAL_UNAVAILABLE:RESET_UNAVAILABLE);
    this.root.dispatchEvent(new CustomEvent('native-control-state',{bubbles:true}));
    if(this.timing)this.timing.record(this.pending?'control.paint.busy':'control.paint.idle',started,
      this.timing.scope('command-readback',this.pending??'paint',this.run?.job.runId,this.run?.job.status?.generation,this.run?.job.status?.lastCommandSequence));
  }
  setHistorical(historical:boolean):void {
    if(this.historical===historical)return;
    this.historical=historical;this.paint();
  }
  dispose():void {this.disposed=true;++this.epoch;++this.request;this.root.remove();}
}
