import type {VehicleScene} from '../renderer.ts';
import {NativeError, object, text} from '../native-client.ts';
import {GeometryError} from '../geometry-loader.ts';
import type {GeometryTrust} from '../geometry-loader.ts';
import type {DisplayGroup, DisplayRequest, DisplayGroupId} from '../display-loader.ts';
import {DISPLAY_FURNITURE_MEASUREMENT} from '../scene-tools.ts';
import type {NativeWheelMotion, SurfaceAnchor} from '../scene-tools.ts';
import {NO_SOURCE_POWER, NO_WHEEL_MOTION} from './telemetry.ts';
import type {SourcePower} from './telemetry.ts';

const sides = ['A','B'] as const;
export const NATIVE_SURFACE_MISS = '未命中可见原生表面；保留已有选择。';
/** Null means the hit may become a measurement anchor. Miss and display furniture stay distinct. */
export function measurementPickMessage(anchor: SurfaceAnchor | null, admission: 'engineering' | 'display-furniture'): string | null {
  if(!anchor)return NATIVE_SURFACE_MISS;
  if(admission==='display-furniture')return DISPLAY_FURNITURE_MEASUREMENT;
  return null;
}
const labels:Readonly<Record<DisplayGroupId,string>>={body:'车身',cabin:'座舱',wheels:'车轮',engine:'发动机',drivetrain:'传动',suspension:'悬架',aeroTrim:'气动饰件',interior:'内饰'};
const internal = new Set<DisplayGroupId>(['engine','drivetrain','suspension']);
export function independentInternalGroup(group:Pick<DisplayGroup,'id'|'status'> & Readonly<{enabled:boolean}>):boolean {
  return group.enabled&&group.status==='separable'&&internal.has(group.id);
}
function sha(value:unknown):string {const result=text(value);if(!/^[0-9a-f]{64}$/.test(result))throw new NativeError('InvalidType','显示 SHA256');return result;}
/** Same-origin delivery is independently pinned by the shipping server; bind it to the body already admitted by the renderer. */
export function parseNativeDisplayBootstrap(raw:unknown,body:GeometryTrust,origin:string):Readonly<Record<'A'|'B',DisplayRequest>> {
  const value=object(raw),bound=object(value.body);
  if(value.schema!=='workbench-native-display-1')throw new NativeError('UnknownSchema','原生显示准入 schema');
  for(const key of ['packageHash','scientificGeometryHash','sourceInputSha256'] as const)
    if(sha(bound[key])!==body[key])throw new NativeError('InvalidType','显示与工程车身身份不一致：'+key);
  const request=(id:'A'|'B'):DisplayRequest=>{const side=object(value[id]),trust=object(side.trust);
    if(side.baseUrl!=='/assets/native-display/'+id+'/')throw new NativeError('InvalidType','显示只接受固定同源路径');
    return {baseUrl:new URL(side.baseUrl,origin).href,trust:{manifestSha256:sha(trust.manifestSha256),displayAssetHash:sha(trust.displayAssetHash),sourceInputSha256:sha(trust.sourceInputSha256)}};};
  return {A:request('A'),B:request('B')};
}

/** Pure display controls. This component has no configuration, solver, run, or persistence transport. */
export class NativeScenePanel {
  private readonly lifetime=new AbortController();
  private loading:AbortController|null=null;
  private body:GeometryTrust|null=null;
  private ready=false;
  private sectionOffset=0;
  private retainPositive=true;
  private disposed=false;
  private readonly status=document.createElement('output');
  private readonly tools=document.createElement('fieldset');
  private readonly groups=document.createElement('div');
  private readonly metadata=document.createElement('pre');
  private readonly selection=document.createElement('output');
  private readonly power=document.createElement('input');
  private readonly powerStatus=document.createElement('output');
  private readonly wheelStatus=document.createElement('output');
  private readonly explode:HTMLInputElement;
  private readonly side=document.createElement('select');
  private readonly anchors:Record<'A'|'B',SurfaceAnchor[]>={A:[],B:[]};
  private powers:Readonly<Record<'A'|'B',SourcePower>>={A:NO_SOURCE_POWER,B:NO_SOURCE_POWER};
  private wheels:Readonly<Record<'A'|'B',NativeWheelMotion>>={A:NO_WHEEL_MOTION,B:NO_WHEEL_MOTION};
  private readonly urls=new Set<string>();
  private readonly exportLinks=document.createElement('div');
  private readonly shell=document.createElement('details');
  private readonly scene:VehicleScene;
  constructor(host:HTMLElement,scene:VehicleScene,viewport:HTMLElement) {
    this.scene=scene;
    this.shell.id='native-scene-panel';this.shell.className='native-scene-panel';this.shell.open=true;
    const summary=document.createElement('summary');summary.textContent='原生显示 / 检查';
    this.status.id='native-display-status';this.status.setAttribute('role','status');this.status.textContent='原生显示 unavailable · 等待工程几何准入';
    const boundary=document.createElement('p');boundary.textContent='仅显示操作，不写配置或科学边界。包装 / 碰撞 UNKNOWN；内部机构显示可能穿出外壳。只有已提交 native 数值参考点允许高亮；轮胎空间接触点未解析，不从网格推断。';
    this.wheelStatus.id='native-wheel-motion-status';this.wheelStatus.setAttribute('role','status');
    const classic=this.action('配置参数','classic',()=>this.shell.dispatchEvent(new CustomEvent('native-show-configuration',{bubbles:true})));
    const reload=this.action('重新载入显示','reload',()=>{if(this.body)void this.loadDisplay(this.body);});
    const legend=document.createElement('legend');legend.textContent='A/B 共用几何、朝向与相机；显示车道 Y ±2.2 m，仅涂装不同';this.tools.append(legend);this.tools.disabled=true;
    const presentation=document.createElement('details'),presentationTitle=document.createElement('summary');presentationTitle.textContent='风洞与烟雾 · 示意 / 非CFD';presentation.id='native-presentation';presentation.open=true;
    const illustrationLegend=document.createElement('p');illustrationLegend.id='native-illustration-legend';illustrationLegend.textContent='示意 / 非CFD：静态流线、烟雾与暖色符号，不是速度、压力或温度场；不驱动原生时间、姿态、转速或力。真实数据模式不绘制这些图层。';
    const mode=document.createElement('select');mode.id='native-presentation-mode';mode.setAttribute('aria-label','显示图层模式');mode.setAttribute('aria-describedby',illustrationLegend.id);
    for(const [value,label]of [['illustrative','示意 / 非CFD'],['real','真实数据（关闭示意）']]){const option=document.createElement('option');option.value=value??'';option.textContent=label??'';mode.append(option);}
    const flags=document.createElement('fieldset'),flagsLegend=document.createElement('legend');flagsLegend.textContent='独立显示开关 · 仅使用已准入几何 / 姿态 / 边界';flags.append(flagsLegend);
    mode.addEventListener('change',()=>this.perform(()=>{if(mode.value!=='illustrative'&&mode.value!=='real')throw new NativeError('InvalidType','显示模式');this.scene.setIllustrationMode(mode.value);flags.disabled=mode.value==='real';for(const input of Array.from(flags.querySelectorAll('input')))input.checked=false;}),{signal:this.lifetime.signal});
    for(const [flag,label]of [['tunnel','风洞模式'],['airflow','显示气流'],['smokeOnly','仅显示烟雾'],['thermal','显示热图（暖色示意，无温度）']] as const){const input=document.createElement('input');input.type='checkbox';input.id='native-'+flag;input.setAttribute('aria-describedby',illustrationLegend.id);const wrap=document.createElement('label');wrap.append(input,document.createTextNode(' '+label));flags.append(wrap);input.addEventListener('change',()=>this.perform(()=>this.scene.setIllustration(flag,input.checked)),{signal:this.lifetime.signal});}
    presentation.append(presentationTitle,illustrationLegend,mode,flags);this.tools.append(presentation);
    this.groups.className='native-display-groups';this.groups.id='native-display-groups';this.tools.append(this.groups);
    this.check('结构线框','wireframe',false,enabled=>this.each(t=>t.setStructure(enabled)));
    this.check('热点','hotspots',false,enabled=>{this.each(t=>t.setHotspots(enabled));this.renderAnchors();});
    const axis=document.createElement('select');axis.id='native-section-axis';axis.setAttribute('aria-label','剖切轴');
    const explode=this.explode=this.number('爆炸进度 [0,1]','explode',0,0,1,.05,value=>{
      if(value>0){
        if(sides.some(id=>this.scene.inspection(id).state().explosion===0))this.clearSelection();
        this.each(t=>t.setSection(null));axis.value='none';
      }
      this.each(t=>t.setExplode(value));this.renderAnchors();
    });
    for(const [value,label] of [['none','不剖切'],['0','X'],['1','Y'],['2','Z']]){const option=document.createElement('option');option.value=value??'';option.textContent=label??'';axis.append(option);}
    const section=()=>{const value=axis.value;const coordinate=value==='0'?0:value==='1'?1:2;
      const enabling=value!=='none'&&this.scene.inspection('A').state().section===null;
      if(value!=='none'){this.each(t=>t.setExplode(0));explode.value='0';}
      if(enabling){this.each(t=>{for(const group of t.state().nativeDisplay?.groups??[])if(independentInternalGroup(group))t.setVisibility(group.id,true);});this.renderGroups();}
      this.each(t=>t.setSection(value==='none'?null:{axis:coordinate,offsetM:this.sectionOffset,retainPositive:this.retainPositive}));this.renderAnchors();};
    const sectionLabel=document.createElement('label');sectionLabel.textContent='剖切轴 ';sectionLabel.append(axis);this.tools.append(sectionLabel);axis.addEventListener('change',()=>this.perform(section),{signal:this.lifetime.signal});
    this.number('剖切位置 / m','section-offset',0,-10,10,.05,value=>{this.sectionOffset=value;section();});
    this.check('保留正方向','section-positive',true,value=>{this.retainPositive=value;section();});
    const modeNote=document.createElement('p');modeNote.id='native-section-explode-note';modeNote.textContent='剖切与爆炸互斥；启用剖切时显示可分离的内部组件，合并组件跟随归属组。开启爆炸清除两侧测距并关闭功率示意；重新选点恢复组装视图。仅影响显示。';
    explode.setAttribute('aria-describedby',modeNote.id);axis.setAttribute('aria-describedby',modeNote.id);this.tools.append(modeNote);
    for(const id of sides){const option=document.createElement('option');option.value=id;option.textContent='选择车辆 '+id;this.side.append(option);}
    this.side.id='native-pick-side';this.side.setAttribute('aria-label','拾取车辆');this.tools.append(this.side);
    this.side.addEventListener('change',()=>this.perform(()=>this.renderAnchors()),{signal:this.lifetime.signal});
    for(const id of sides){const input=document.createElement('input');input.type='color';input.id='native-paint-'+id;input.value=id==='A'?'#51d4d0':'#ffa95d';
      const label=document.createElement('label');label.textContent=id+' 涂装 ';label.append(input);this.tools.append(label);
      input.addEventListener('input',()=>this.perform(()=>this.scene.inspection(id).setColor(Number.parseInt(input.value.slice(1),16))),{signal:this.lifetime.signal});}
    const presets=document.createElement('div');presets.className='native-display-actions';
    for(const [mode,label]of [[0,'外形检查'],[1,'结构检查'],[2,'动力 / 热示意']] as const)presets.append(this.action(label,'inspection-'+mode,()=>{
      if(mode===2&&this.scene.inspectionState().illustration.mode==='real')throw new NativeError('InvalidTransition','真实数据模式不支持动力 / 热示意预设。');
      if(this.scene.inspectionState().illustration.mode==='illustrative'){this.scene.setIllustration('smokeOnly',false);this.scene.setIllustration('thermal',mode===2);}
      this.each(t=>{t.setExplode(0);t.setSection(null);t.clearMeasurement();t.setStructure(mode!==0);t.setHotspots(mode!==0);for(const group of t.state().nativeDisplay?.groups??[])if(group.enabled&&(!internal.has(group.id)||independentInternalGroup(group)))t.setVisibility(group.id,!internal.has(group.id)||mode!==0);});
      this.anchors.A=[];this.anchors.B=[];this.sectionOffset=0;
      for(const [id,checked]of [['wireframe',mode!==0],['hotspots',mode!==0],['smokeOnly',false],['thermal',mode===2]] as const){const input=this.tools.querySelector<HTMLInputElement>('#native-'+id);if(input)input.checked=checked;}
      const explode=this.tools.querySelector<HTMLInputElement>('#native-explode');if(explode)explode.value='0';const axis=this.tools.querySelector<HTMLSelectElement>('#native-section-axis');if(axis)axis.value='none';
      const offset=this.tools.querySelector<HTMLInputElement>('#native-section-offset');if(offset)offset.value='0';
      this.power.checked=false;this.renderGroups();this.renderAnchors();this.status.textContent=label+' · 仅显示；轮端驱动功率需要可用的 sourcePowerW 和明确选点，不由预设推算。';
    }));this.tools.append(presets);
    const pickNote=document.createElement('p');pickNote.textContent='在画面点击真实表面拾取两点；也可用下方原生热点按钮键盘选择。原始几何距离采用 binary64 批次→车体坐标，不含轮组动画或爆炸位移；标尺端点跟随当前显示。开启爆炸将清除测距，需重新选点。';this.tools.append(pickNote,this.selection);
    this.selection.id='native-measurement';this.selection.setAttribute('role','status');
    const anchors=document.createElement('div');anchors.id='native-anchor-buttons';anchors.className='native-display-actions';this.tools.append(anchors);
    this.tools.append(this.action('清除测距','clear-measurement',()=>{this.clearSelection();this.renderAnchors();}));
    viewport.addEventListener('click',event=>{if(!this.ready||!(event.target instanceof HTMLCanvasElement))return;
      this.perform(()=>{
        const id=this.selectedSide(),anchor=this.scene.pickBody(id,[event.clientX,event.clientY]);
        const message=measurementPickMessage(anchor,anchor?this.scene.inspection(id).measurementAdmission(anchor):'engineering');
        if(message){this.selection.textContent=message;return;}
        if(anchor)this.selectAnchor(anchor);
      });},{signal:this.lifetime.signal});
    this.power.type='checkbox';this.power.id='native-power';this.power.disabled=true;this.power.setAttribute('aria-describedby','native-power-status');
    this.powerStatus.id='native-power-status';this.powerStatus.setAttribute('role','status');
    const powerLabel=document.createElement('label');powerLabel.append(this.power,document.createTextNode(' 原生轮端驱动功率流示意（所选两点，非传动拓扑或燃油/电池输入）'));this.tools.append(powerLabel,this.powerStatus);
    this.power.addEventListener('change',()=>this.perform(()=>this.applyPower()),{signal:this.lifetime.signal});
    const cameras=document.createElement('div');cameras.className='native-display-actions';
    for(const [view,label] of [['front','前'],['rear','后'],['left','左'],['right','右'],['top','顶'],['perspective','透视']] as const)
      cameras.append(this.action(label+'视图','camera-'+view,()=>{this.scene.setInspectionView(view);viewport.tabIndex=0;viewport.focus({preventScroll:true});}));
    cameras.append(this.action('同步 A/B 视角','camera-sync',()=>{this.scene.setCameraState(this.scene.cameraState());this.status.textContent='A/B 使用同一共享相机；视角已同步。包装 UNKNOWN。';}));this.tools.append(cameras);
    this.exportLinks.className='native-display-actions';this.exportLinks.id='native-export-links';
    this.tools.append(this.action('准备 PNG + JSON','export',()=>{void this.capture();}),this.exportLinks);
    const details=document.createElement('details'),title=document.createElement('summary');title.textContent='检查元数据（原始身份 / 姿态 / 测距）';this.metadata.id='native-display-metadata';this.metadata.className='native-raw';details.append(title,this.metadata);
    this.shell.append(summary,this.status,boundary,this.wheelStatus,classic,reload,this.tools,details);host.append(this.shell);
    this.updateWheelStatus();
  }
  private selectedSide():'A'|'B' {return this.side.value==='B'?'B':'A';}
  private action(label:string,id:string,run:()=>void):HTMLButtonElement {const button=document.createElement('button');button.type='button';button.textContent=label;button.dataset.displayAction=id;button.addEventListener('click',()=>this.perform(run),{signal:this.lifetime.signal});return button;}
  private check(label:string,id:string,checked:boolean,run:(value:boolean)=>void):void {const input=document.createElement('input');input.type='checkbox';input.checked=checked;input.id='native-'+id;const wrap=document.createElement('label');wrap.append(input,document.createTextNode(' '+label));this.tools.append(wrap);input.addEventListener('change',()=>this.perform(()=>run(input.checked)),{signal:this.lifetime.signal});}
  private number(label:string,id:string,value:number,min:number,max:number,step:number,run:(value:number)=>void):HTMLInputElement {const input=document.createElement('input');input.type='number';input.id='native-'+id;input.value=String(value);input.min=String(min);input.max=String(max);input.step=String(step);const wrap=document.createElement('label');wrap.textContent=label+' ';wrap.append(input);this.tools.append(wrap);input.addEventListener('change',()=>this.perform(()=>{if(!input.checkValidity()||!Number.isFinite(input.valueAsNumber))throw new NativeError('InvalidType',label);run(input.valueAsNumber);}),{signal:this.lifetime.signal});return input;}
  private each(run:(tools:ReturnType<VehicleScene['inspection']>)=>void):void {for(const id of sides)run(this.scene.inspection(id));}
  private perform(run:()=>void):void {try{run();if(this.ready)this.readback();}catch(error){this.status.textContent='显示操作失败 · '+(error instanceof Error?error.message:String(error));}}
  async loadDisplay(body:GeometryTrust):Promise<void> {
    this.body=body;this.loading?.abort();const loading=new AbortController();this.loading=loading;
    this.status.textContent='正在核验原生 A/B 显示；当前有效场景保留。';
    try{
      const signal=AbortSignal.any([this.lifetime.signal,loading.signal,AbortSignal.timeout(15000)]);
      const response=await fetch('/assets/native-display/bootstrap.json',{cache:'no-store',signal});
      if(!response.ok)throw new NativeError('MissingValue','原生显示 HTTP '+response.status);
      const requests=parseNativeDisplayBootstrap(await response.json(),body,location.origin);
      await this.scene.loadNativeDisplay({A:{...requests.A,signal},B:{...requests.B,signal}});
      if(this.disposed||this.loading!==loading)return;
      this.ready=true;this.tools.disabled=false;this.anchors.A=[];this.anchors.B=[];
      this.sectionOffset=0;this.retainPositive=true;
      for(const input of Array.from(this.tools.querySelectorAll<HTMLInputElement>('input'))){if(input.type==='checkbox')input.checked=input.id==='native-section-positive';if(input.type==='number')input.value='0';}
      const axis=this.tools.querySelector<HTMLSelectElement>('#native-section-axis');if(axis)axis.value='none';
      for(const id of sides){const tools=this.scene.inspection(id);for(const group of tools.state().nativeDisplay?.groups??[])if(independentInternalGroup(group))tools.setVisibility(group.id,false);}
      this.applyWheelSamples();
      for(const id of sides){const color=this.tools.querySelector<HTMLInputElement>('#native-paint-'+id);const actual=this.scene.inspection(id).state().nativeDisplay?.paintColorsSrgb[0];if(color&&actual)color.value=actual;}
      this.renderGroups();this.renderAnchors();this.readback();
      this.shell.dataset.displayReady='true';document.body.dataset.nativeDisplay=this.scene.inspection('A').state().nativeDisplay?.identity.displayAssetHash??'';
      this.status.textContent='原生 Qt A/B 显示已核验 · 默认外观隐藏内部机构；包装 / 碰撞 UNKNOWN。';
      this.shell.dispatchEvent(new CustomEvent('native-display-ready',{bubbles:true}));this.readback();
    }catch(error){if(this.disposed||this.loading!==loading)return;this.status.textContent='原生显示 unavailable · '+(error instanceof Error?error.message:String(error))+(this.ready?'；保留上一有效原生场景。':'；未载入原生显示。');}
  }
  private renderGroups():void {this.groups.replaceChildren();for(const group of this.scene.inspection('A').state().nativeDisplay?.groups??[]){
    const input=document.createElement('input');input.type='checkbox';input.dataset.displayGroup=group.id;input.checked=group.ownerVisible;input.disabled=!group.enabled;
    const label=document.createElement('label');label.append(input,document.createTextNode(' '+labels[group.id]));
    const reason=document.createElement('small');reason.textContent=group.status+' · owner '+(group.owner||'unavailable')+' · '+group.reason;label.append(reason);this.groups.append(label);
    input.addEventListener('change',()=>this.perform(()=>{this.each(t=>t.setVisibility(group.id,input.checked));this.renderGroups();this.renderAnchors();this.status.textContent='显示分组已更新；内部机构可能穿出外壳，包装 / 碰撞 UNKNOWN。';}),{signal:this.lifetime.signal});}}
  private clearSelection():void {for(const id of sides){this.anchors[id]=[];this.scene.inspection(id).clearMeasurement();this.scene.inspection(id).setPowerFlow([]);}this.power.checked=false;}
  private selectAnchor(anchor:SurfaceAnchor):void {
    if(sides.some(id=>this.scene.inspection(id).state().explosion>0)){this.each(t=>t.setExplode(0));this.explode.value='0';}
    const id=this.selectedSide(),tools=this.scene.inspection(id);
    if(tools.measurementAdmission(anchor)==='display-furniture'){this.selection.textContent=DISPLAY_FURNITURE_MEASUREMENT;return;}
    if(this.anchors[id].length===2){this.anchors[id]=[];tools.clearMeasurement();}this.anchors[id].push(anchor);const [a,b]=this.anchors[id];
    if(a&&b)try{tools.measure(a,b);}catch(error){
      this.anchors[id]=[];tools.clearMeasurement();
      if(error instanceof GeometryError&&error.field===DISPLAY_FURNITURE_MEASUREMENT){this.selection.textContent=DISPLAY_FURNITURE_MEASUREMENT;return;}
      throw error;
    }
    this.renderAnchors();}
  private renderAnchors():void {if(!this.ready)return;const id=this.selectedSide(),tools=this.scene.inspection(id),host=this.tools.querySelector('#native-anchor-buttons');host?.replaceChildren();
    for(const h of tools.hotspots())if(h.visible)host?.append(this.action('选点 '+h.id,'anchor-'+h.id,()=>this.selectAnchor(h.anchor)));
    const measurement=tools.state().measurement;this.selection.textContent=measurement?id+' · 原始几何距离 '+measurement.distanceM.toPrecision(16)+' m · '+measurement.authority:id+' · 已选 '+this.anchors[id].length+'/2 点';
    this.applyPower();}
  setPowerSample(sample:Readonly<Record<'A'|'B',SourcePower>>):void {this.powers=sample;if(this.ready)this.perform(()=>this.applyPower());}
  setWheelSamples(sample:Readonly<Record<'A'|'B',NativeWheelMotion>>):void {
    this.wheels=sample;this.updateWheelStatus();if(this.ready)this.perform(()=>this.applyWheelSamples());
  }
  private updateWheelStatus():void {
    this.wheelStatus.textContent=sides.map(id=>{const motion=this.wheels[id];return motion.kind==='available'
      ? id+' 轮角来自 '+motion.sourceIdentity+(motion.model==='legacy'?'；legacy 无转向模型':'')
      : id+' 轮角 unavailable：'+motion.reason+'；静态姿态不表示零转速';}).join(' · ');
  }
  private applyWheelSamples():void {for(const id of sides)this.scene.inspection(id).setWheelMotion(this.wheels[id]);}
  private applyPower():void {const id=this.selectedSide(),observation=this.powers[id],sample=observation.kind==='available'?observation:null,[from,to]=this.anchors[id];this.power.disabled=!sample||!from||!to;
    this.powerStatus.textContent=observation.kind==='unavailable'?'功率 unavailable：'+observation.reason+'；不从其他 W 值或速度推算。':!from||!to?'轮端驱动功率 '+observation.watts+' W；先选两点定义示意端点。':'原生轮端驱动功率 '+observation.watts+' W · '+observation.sourceIdentity+'；箭头仅为示意，非物理作用点或燃油/电池输入。';
    for(const side of sides)this.scene.inspection(side).setPowerFlow(side===id&&this.power.checked&&sample&&from&&to?[{from,to,watts:sample.watts,sourceIdentity:sample.sourceIdentity}]:[]);}
  refreshNativeState():void {if(this.ready)this.readback();}
  private readback():void {this.metadata.textContent=JSON.stringify({packaging:'UNKNOWN',scientificStatus:'UNKNOWN',...this.scene.inspectionState()},null,2);}
  private async capture():Promise<void> {try{const capture=await this.scene.capturePng();if(this.disposed)return;for(const url of this.urls)URL.revokeObjectURL(url);this.urls.clear();this.exportLinks.replaceChildren();const save=(blob:Blob,name:string,label:string)=>{const url=URL.createObjectURL(blob);this.urls.add(url);const link=document.createElement('a');link.href=url;link.download=name;link.textContent=label;this.exportLinks.append(link);};save(capture.png,'native-inspection.png','下载 PNG');save(new Blob([JSON.stringify({packaging:'UNKNOWN',scientificStatus:'UNKNOWN',...capture.metadata},null,2)],{type:'application/json'}),'native-inspection.json','下载 JSON 元数据');this.status.textContent='同一帧 PNG 与 JSON 已准备，请分别下载；包装 / 碰撞 UNKNOWN。';}catch(error){this.status.textContent='导出失败 · '+(error instanceof Error?error.message:String(error));}}
  dispose():void {this.disposed=true;this.loading?.abort();this.lifetime.abort();for(const url of this.urls)URL.revokeObjectURL(url);this.urls.clear();this.shell.remove();}
}
