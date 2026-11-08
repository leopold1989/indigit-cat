import {NativeError} from '../native-client.ts';
import type {NativeRun, NativeSample, NativeSide, Quantity} from '../native-client.ts';
import type {SessionStore} from '../session-store.ts';
import type {NativeWheelMotion} from '../scene-tools.ts';
import {appendSpeedPlot600, cardPanelView, createCardPanel120, createSpeedPlot600, DEFAULT_PLOT_CONTROLS, pushCardPanel120, speedPlotView} from './presentation-history.ts';
import type {CardPanel120, HistoryKey, PlotControls, SpeedPlot600} from './presentation-history.ts';

export type ObservedHistory = {
  readonly key: HistoryKey; readonly card: CardPanel120; readonly plot: SpeedPlot600;
  readonly acceptedStep: number; readonly engineUnavailableReason: string;
};
function historyId(key: HistoryKey): string { return JSON.stringify([key.runId,key.generation,key.side]); }

/** SessionStore is the authority; buffers receive one latest observation, never a journal/replay prefix. */
export class TelemetryHistories {
  private readonly histories = new Map<string, ObservedHistory>();
  find(key: HistoryKey): ObservedHistory | undefined { return this.histories.get(historyId(key)); }
  forGeneration(runId: string, generation: number): readonly ObservedHistory[] {
    return [...this.histories.values()].filter(h=>h.key.runId===runId&&h.key.generation===generation);
  }
  accept(store: SessionStore, run: NativeRun): void {
    store.accept(run);
    const status=run.job.status, sample=run.samples.at(-1);
    if(!status||!sample)return;
    if(sample.generation!==status.generation||sample.acceptedStep!==status.committedStep)
      throw new NativeError('StaleStep','GUI observation is not the accepted committed boundary');
    const staged=sample.sides.map((side):ObservedHistory=>{
      const key:HistoryKey={runId:run.job.runId,generation:status.generation,side:side.id}, previous=this.find(key);
      const motion=side.motion;
      const card=pushCardPanel120(previous?.card??createCardPanel120(key),key,{
        ...(Object.hasOwn(motion,'speedMps')?{speedKmh:typeof motion.speedMps==='number'?motion.speedMps*3.6:motion.speedMps}:{}),
        ...(Object.hasOwn(motion,'timeS')?{timeS:motion.timeS}:{}),
        ...(Object.hasOwn(motion,'positionM')?{distanceM:motion.positionM}:{}),
      });
      const engineAvailable=sample.model!=='legacy'&&side.powertrain==='combustion'&&side.extended?.engineThermalAndBoostSupported===true;
      const engineUnavailableReason=engineAvailable?'':side.quantities.find(q=>q.name==='engineTemperatureK')?.unavailableReason||'当前 native 模型 / 动力类型不支持引擎热通道';
      const oldPlot=previous?.plot??createSpeedPlot600(key);
      const plot=Object.hasOwn(motion,'timeS')&&Object.hasOwn(motion,'speedMps')?appendSpeedPlot600(oldPlot,key,{
        timeS:motion.timeS,speedMps:motion.speedMps,engineAvailable,
        ...(side.extended===null?{}:{temperaturesK:{
          frontTireTemperatureK:nested(side.extended,'axles.0.tireTemperatureK'),
          rearTireTemperatureK:nested(side.extended,'axles.1.tireTemperatureK'),
          engineTemperatureK:side.extended.engineTemperatureK,
        }}),
      }):oldPlot;
      return {key,card,plot,acceptedStep:sample.acceptedStep,engineUnavailableReason};
    });
    // Publish all sides and both reducers together, only after every numeric field parsed.
    for(const history of staged)this.histories.set(historyId(history.key),history);
  }
}

export type Reading = Quantity & {
  readonly runId: string; readonly generation: number | null; readonly acceptedStep: number | null;
  readonly side: 'A' | 'B'; readonly source: string;
};
export type Channel = {readonly path: string; readonly label: string; readonly unit: string};
export const CHANNELS: readonly Channel[] = [
  {path:'motion.speedMps',label:'车速',unit:'m/s'},
  {path:'quantity.shaftSpeedRadS',label:'实际轴角速度',unit:'rad/s'},
  {path:'display.shaftSpeedRpm',label:'实际轴转速',unit:'rpm'},
  {path:'extended.relativeAirSpeedMps',label:'相对空气速度',unit:'m/s'},
  {path:'quantity.frontTireTemperatureK',label:'前轴轮胎温度',unit:'K'},
  {path:'quantity.rearTireTemperatureK',label:'后轴轮胎温度',unit:'K'},
  {path:'quantity.engineTemperatureK',label:'引擎温度',unit:'K'},
  {path:'quantity.aeroLongitudinalForceN',label:'纵向气动力',unit:'N'},
  {path:'quantity.frontContactForceN',label:'前轴接触力',unit:'N'},
  {path:'quantity.rearContactForceN',label:'后轴接触力',unit:'N'},
  {path:'quantity.sourcePowerW',label:'机械源功率',unit:'W'},
  {path:'quantity.kineticEnergyJ',label:'平动动能',unit:'J'},
  {path:'quantity.potentialEnergyJ',label:'势能',unit:'J'},
  {path:'quantity.mechanicalEnergyResidualJ',label:'机械能残差',unit:'J'},
  {path:'quantity.thermalEnergyResidualJ',label:'热能残差',unit:'J'},
  {path:'quantity.fuelConsumedKg',label:'已消耗燃油',unit:'kg'},
] as const;

type FrozenField = {readonly option:string;readonly dynamic:string;readonly unit:string};
export const FROZEN_FIELDS:Readonly<Record<string,FrozenField>>={
  evTorqueLimitNm:{option:'',dynamic:'',unit:'N*m'},
  evPowerLimitW:{option:'',dynamic:'',unit:'W'},
  iceTorqueTableMaxNm:{option:'',dynamic:'',unit:'N*m'},
  massKg:{option:'--mass-kg',dynamic:'chassis.base.massKg',unit:'kg'},
  wheelRadiusM:{option:'--wheel-radius-m',dynamic:'chassis.base.wheelRadiusM',unit:'m'},
  dragAreaM2:{option:'--drag-area-m2',dynamic:'chassis.base.dragAreaM2',unit:'m^2'},
  rollingCoefficient:{option:'--rolling-coefficient',dynamic:'chassis.base.rollingCoefficient',unit:'1'},
  frictionCoefficient:{option:'--friction-coefficient',dynamic:'chassis.base.frictionCoefficient',unit:'1'},
  initialSpeedMps:{option:'--initial-speed',dynamic:'initial.speedMps',unit:'m/s'},
  durationS:{option:'--duration',dynamic:'chassis.base.durationS',unit:'s'},
  stepS:{option:'--step-s',dynamic:'chassis.base.stepS',unit:'s'},
  throttle:{option:'--throttle',dynamic:'chassis.base.throttle',unit:'1'},
  brake:{option:'--brake',dynamic:'chassis.base.brake',unit:'1'},
  windMps:{option:'--wind',dynamic:'chassis.base.windMps',unit:'m/s'},
  roadGrade:{option:'--road-grade',dynamic:'',unit:'1'},
  payloadKg:{option:'--payload',dynamic:'',unit:'kg'},
  totalMassKg:{option:'',dynamic:'chassis.base.massKg',unit:'kg'},
  ambientTemperatureK:{option:'--ambient-k',dynamic:'chassis.ambientTemperatureK',unit:'K'},
  roadTemperatureK:{option:'--road-temperature-k',dynamic:'chassis.roadTemperatureK',unit:'K'},
  altitudeM:{option:'--altitude',dynamic:'chassis.altitudeM',unit:'m'},
  tirePressurePa:{option:'--tire-pressure-pa',dynamic:'chassis.tirePressurePa',unit:'Pa'},
  accessoryPowerW:{option:'--accessory',dynamic:'accessory.powerW',unit:'W'},
  roofDragAreaM2:{option:'--roof-drag-area-m2',dynamic:'',unit:'m^2'},
  initialEngineTemperatureK:{option:'--initial-engine-temperature-k',dynamic:'',unit:'K'},
  initialTireTemperatureK:{option:'--initial-tire-temperature-k',dynamic:'initial.frontTemperatureK',unit:'K'},
  tireHeatCapacityJPerK:{option:'--tire-heat-capacity-j-k',dynamic:'chassis.tireHeatCapacityJPerK',unit:'J/K'},
  engineHeatCapacityJPerK:{option:'--engine-heat-capacity-j-k',dynamic:'',unit:'J/K'},
  wheelInertiaKgM2:{option:'--wheel-inertia-kg-m2',dynamic:'chassis.wheelInertiaKgM2',unit:'kg*m^2'},
  tireStiffnessN:{option:'--tire-stiffness-n',dynamic:'chassis.tireStiffnessN',unit:'N'},
  wheelbaseM:{option:'--wheelbase-m',dynamic:'chassis.wheelbaseM',unit:'m'},
  cgHeightM:{option:'--cg-height-m',dynamic:'chassis.cgHeightM',unit:'m'},
  frontStaticLoadFraction:{option:'--front-static-load-fraction',dynamic:'chassis.frontStaticLoadFraction',unit:'1'},
  frontTrackM:{option:'--front-track-m',dynamic:'chassis.frontTrackM',unit:'m'},
  rearTrackM:{option:'--rear-track-m',dynamic:'chassis.rearTrackM',unit:'m'},
  frontRollStiffnessFraction:{option:'--front-roll-stiffness-fraction',dynamic:'chassis.frontRollStiffnessFraction',unit:'1'},
  frontDriveTorqueFraction:{option:'--front-drive-torque-fraction',dynamic:'',unit:'1'},
  steerAngleRad:{option:'--steer-rad',dynamic:'chassis.steerAngleRad',unit:'rad'},
  crossWindMps:{option:'--crosswind',dynamic:'chassis.crossWindMps',unit:'m/s'},
  crossWindDragAreaM2:{option:'--crosswind-drag-area-m2',dynamic:'chassis.crossWindDragAreaM2',unit:'m^2'},
  yawInertiaKgM2:{option:'--yaw-inertia-kg-m2',dynamic:'chassis.lateralAssumed.yawInertiaKgM2',unit:'kg*m^2'},
  frontCorneringStiffnessNPerRad:{option:'--front-cornering-stiffness-n-rad',dynamic:'chassis.lateralAssumed.frontCorneringStiffnessNPerRad',unit:'N/rad'},
  rearCorneringStiffnessNPerRad:{option:'--rear-cornering-stiffness-n-rad',dynamic:'chassis.lateralAssumed.rearCorneringStiffnessNPerRad',unit:'N/rad'},
};
function nested(value:unknown,path:string):unknown {
  for(const key of path.split('.')){if(typeof value!=='object'||value===null||!(key in value))return undefined;value=Reflect.get(value,key);}
  return value;
}
export function frozenReading(run:NativeRun,side:'A'|'B',name:string):Quantity {
  const field=FROZEN_FIELDS[name];if(!field)throw new NativeError('UnknownField','Unknown frozen field '+name);
  const config=run.job.configuration, dynamic=nested(config,'dynamic.configuration');
  const sides=config?.sides;const configured=Array.isArray(sides)?sides.find(s=>nested(s,'id')===side):undefined;
  const raw=dynamic!==undefined&&dynamic!==null?(side==='A'&&field.dynamic?nested(dynamic,field.dynamic):undefined):
    field.option===''?nested(configured,'parameters.'+name):nested(configured,'options.'+field.option);
  const number=typeof raw==='string'&&raw.trim()!==''?Number(raw):raw;
  const value=typeof number==='number'&&Number.isFinite(number)?number:null;
  const source=dynamic!==undefined&&dynamic!==null?'native canonical dynamic configuration; per-source provenance in canonical source ledger':field.option?'native consumed frozenOptions; assumed demo parameters':'native configuration metadata: '+name+'; native derived total mass or internal assumed envelope, not an editable Config field or measurement';
  return {name,value,unit:field.unit,frame:'scalar',point:'not applicable',pointUnavailableReason:'',meaning:source,
    unavailableReason:value===null?'unavailable · native frozen field '+name+' not consumed/exported for side '+side+' and this model':''};
}

/** Paths name public native fields only; this is projection, never a solver. */
export function nativeValue(side: NativeSide, path: string): number | null {
  const [root, ...keys] = path.split('.');
  switch (root) {
    case 'quantity': return side.quantities.find(q => q.name === keys.join('.'))?.value ?? null;
    case 'motion': return side.motion[keys.join('.')] ?? null;
    case 'display':return keys[0]==='speedKmh'?side.display?.speedKmh??null:keys[0]==='shaftSpeedRpm'?side.display?.shaftSpeedRpm??null:null;
    case 'extended': {
      let value: unknown = side.extended;
      for (const key of keys) {
        if (Array.isArray(value)) value = value[Number(key)];
        else if (typeof value === 'object' && value !== null && key in value) value = Reflect.get(value, key);
        else return null;
      }
      return typeof value === 'number' && Number.isFinite(value) ? value : null;
    }
    default: throw new NativeError('UnknownField', 'Not a public native field: ' + path);
  }
}
export function selectedSample(run: NativeRun, step?: number): NativeSample | null {
  return step === undefined ? run.samples.at(-1) ?? null : run.samples.find(s => s.acceptedStep === step) ?? null;
}
export function reading(run: NativeRun, sideId: 'A' | 'B', path: string, unit: string, step?: number): Reading {
  const sample = selectedSample(run, step), side = sample?.sides.find(s => s.id === sideId);
  const name = path.slice(path.indexOf('.') + 1);
  const q = path.startsWith('configuration.') ? frozenReading(run,sideId,name) : path.startsWith('quantity.') ? side?.quantities.find(q => q.name === name) : undefined;
  const value = q?.value ?? (path.startsWith('configuration.') ? null : side ? nativeValue(side,path) : null);
  return {...(q ?? {name, value, unit, frame:path.startsWith('quantity.')?'unavailable':'scalar', point:path.startsWith('quantity.')?null:'not applicable', pointUnavailableReason:path.startsWith('quantity.')?'Native quantity not exported at this sample':'',
    meaning:path, unavailableReason:value === null ? 'Native field not exported/applicable at this committed sample' : ''}),
    value, runId:run.job.runId, generation:sample?.generation ?? run.job.status?.generation ?? null,
    acceptedStep:sample?.acceptedStep ?? null, side:sideId,
    source:(path.startsWith('configuration.')?q?.meaning:'native sample: '+path) + '; configId '+run.job.status?.identity.configId};
}
export type SourcePower = Readonly<{kind:'available'; watts:number; sourceIdentity:string}> |
  Readonly<{kind:'unavailable'; reason:string}>;
export const NO_SOURCE_POWER:SourcePower = {kind:'unavailable',reason:'尚无已提交原生样本'};
export const NO_WHEEL_MOTION:NativeWheelMotion = {kind:'unavailable',reason:'尚无已提交原生样本'};
/** Project the selected committed wheel angles, never infer them from distance or speed. */
export function wheelMotionSample(run:NativeRun, sideId:'A'|'B', step:number):NativeWheelMotion {
  const sample=selectedSample(run,step),side=sample?.sides.find(value=>value.id===sideId);
  if(!sample)return {kind:'unavailable',reason:'无对应的已提交原生样本'};
  if(!side)return {kind:'unavailable',reason:sideId+' 侧在此样本中不可用'};
  const finite=(value:unknown):value is number=>typeof value==='number'&&Number.isFinite(value);
  const motion=side.motion;
  const {timeS,wheelAngleRad}=motion;
  if(!finite(timeS)||timeS<0||!finite(wheelAngleRad)||
    !['positionM','speedMps','roadAngleRad','roadGrade'].every(key=>finite(motion[key])))
    return {kind:'unavailable',reason:'原生运动快照缺少有限的轮角或姿态字段'};
  const sourceIdentity=run.job.runId+'/g'+sample.generation+'/step'+sample.acceptedStep+'/'+sideId+'/wheel-motion';
  if(sample.model==='legacy'){
    if(side.extended!==null)return {kind:'unavailable',reason:'legacy 样本包含不一致的 extended 轮组'};
    return {kind:'available',model:'legacy',frontAngleRad:wheelAngleRad,rearAngleRad:wheelAngleRad,steerAngleRad:0,sourceIdentity};
  }
  if(sample.model!=='extended'&&sample.model!=='dynamic')
    return {kind:'unavailable',reason:'未知原生轮组模型：'+sample.model};
  const axles=side.extended?.axles,steer=side.extended?.steerAngleRad;
  if(!Array.isArray(axles)||axles.length!==2||!finite(steer))
    return {kind:'unavailable',reason:'原生样本缺少前后轴或转向角'};
  const front=nested(axles[0],'wheelAngleRad'),rear=nested(axles[1],'wheelAngleRad');
  if(!finite(front)||!finite(rear))return {kind:'unavailable',reason:'原生前后轴轮角缺失或不是有限值'};
  return {kind:'available',model:sample.model,frontAngleRad:front,rearAngleRad:rear,steerAngleRad:steer,sourceIdentity};
}
/** Project only the named wheel-drive quantity from the chosen accepted sample and side. */
export function sourcePowerSample(run:NativeRun, sideId:'A'|'B', step:number):SourcePower {
  const sample=selectedSample(run,step),side=sample?.sides.find(value=>value.id===sideId);
  if(!sample)return {kind:'unavailable',reason:'无对应的已提交原生样本'};
  if(!side)return {kind:'unavailable',reason:sideId+' 侧在此样本中不可用'};
  const matches=side.quantities.filter(q=>q.name==='sourcePowerW');
  if(matches.length===0)return {kind:'unavailable',reason:'原生样本未导出 sourcePowerW'};
  if(matches.length!==1)return {kind:'unavailable',reason:'原生样本的 sourcePowerW 不唯一'};
  const q=reading(run,sideId,'quantity.sourcePowerW','W',step);
  if(q.unit!=='W')return {kind:'unavailable',reason:'sourcePowerW 单位必须为 W，收到 '+q.unit};
  if(q.unavailableReason)return {kind:'unavailable',reason:'sourcePowerW：'+q.unavailableReason};
  if(q.value===null||!Number.isFinite(q.value))return {kind:'unavailable',reason:'sourcePowerW 缺失或不是有限值'};
  return {kind:'available',watts:q.value,sourceIdentity:run.job.runId+'/g'+sample.generation+'/step'+sample.acceptedStep+'/'+sideId+'/sourcePowerW'};
}
export function displayValue(q: Pick<Quantity, 'value' | 'unit' | 'unavailableReason'> & {readonly name?:string}): string {
  if(q.name==='pathRadiusM'&&q.value===0)return '直线 / 半径无穷（native 0 是直线标记，非零米半径测量）';
  return q.value === null ? 'unavailable · ' + q.unavailableReason : String(q.value) + ' ' + q.unit;
}
export function element<K extends keyof HTMLElementTagNameMap>(tag: K, text = '', className = ''): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag); node.textContent = text; node.className = className; return node;
}
export function readingNode(q: Reading): HTMLOutputElement {
  const node = element('output', displayValue(q));
  Object.assign(node.dataset, {runId:q.runId, generation:String(q.generation), acceptedStep:String(q.acceptedStep),
    side:q.side, quantity:q.name, value:q.value === null ? 'null' : String(q.value), unit:q.unit, frame:q.frame,
    point:q.point ?? 'null', pointUnavailableReason:q.pointUnavailableReason, source:q.source,
    unavailableReason:q.unavailableReason});
  node.title = q.meaning + ' · ' + q.frame + ' · ' + (q.point ?? q.pointUnavailableReason) + ' · ' + q.source;
  return node;
}
export type ChartPoint = {readonly acceptedStep:number; readonly timeS:number; readonly value:number | null};
export function chartPoints(run: NativeRun, sideId: 'A'|'B', path: string, windowS: 5|10|20): readonly ChartPoint[] {
  const end = run.samples.at(-1)?.sides.find(s => s.id === sideId)?.motion.timeS;
  if (end === undefined) return [];
  const points = run.samples.flatMap(sample => {
    const side = sample.sides.find(s => s.id === sideId), timeS = side?.motion.timeS;
    return side && timeS !== undefined && timeS >= end-windowS ? [{acceptedStep:sample.acceptedStep,timeS,value:nativeValue(side,path)}] : [];
  });
  if (points.length <= 600) return points;
  return Array.from({length:600}, (_, i) => points[Math.round(i*(points.length-1)/599)]).filter((p):p is ChartPoint => p !== undefined);
}

/** Static native Qt teaching palette; never a measured temperature field. */
function thermalLegend(run:NativeRun):HTMLElement {
  const details=element('details');details.dataset.qtThermalLegend='true';details.append(element('summary','显示详情 / 原生教学温度色标'));
  const legend=nested(run.job.configuration,'explanation.thermalLegend');
  const colors=nested(legend,'rgb'),tires=nested(legend,'tireRangeK'),engine=nested(legend,'engineRangeK');
  if(!Array.isArray(colors)||!Array.isArray(tires)||!Array.isArray(engine)){details.append(element('p','unavailable · 此记录未提供 native 教学色标；实际温度仍以样本为准。'));return details;}
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 210 8');svg.setAttribute('width','210');svg.setAttribute('height','8');svg.setAttribute('role','img');svg.setAttribute('aria-label','native Qt 教学温度色标；非安全阈值');
  const defs=document.createElementNS(svg.namespaceURI,'defs'),gradient=document.createElementNS(svg.namespaceURI,'linearGradient');gradient.id='native-teaching-temperature';
  for(const [i,rgb]of colors.entries()){
    if(!Array.isArray(rgb)||rgb.length!==3||!rgb.every(c=>typeof c==='number'&&Number.isFinite(c)&&c>=0&&c<=1))throw new NativeError('InvalidType','Native teaching palette invalid');
    const stop=document.createElementNS(svg.namespaceURI,'stop');stop.setAttribute('offset',String(i/(colors.length-1)));stop.setAttribute('stop-color','rgb('+rgb.map(c=>String(c*100)+'%').join(' ')+')');gradient.append(stop);
  }
  defs.append(gradient);const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('width','210');rect.setAttribute('height','8');rect.setAttribute('fill','url(#native-teaching-temperature)');svg.append(defs,rect);
  details.append(svg,element('p','胎温色标 '+JSON.stringify(tires)+' K · 引擎色标 '+JSON.stringify(engine)+' K；教学色标不代表发光、烟气、热损伤或安全阈值。'),element('p',String(nested(legend,'source'))));return details;
}

function svgNode<K extends keyof SVGElementTagNameMap>(tag:K, attributes:Readonly<Record<string,string>>={}):SVGElementTagNameMap[K] {
  const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
  for(const [key,value]of Object.entries(attributes))node.setAttribute(key,value);
  return node;
}
function historySvg(label:string, id:string):SVGSVGElement {
  const svg=svgNode('svg',{viewBox:'0 0 600 260',width:'100%',role:'img','aria-label':label});
  const title=svgNode('title');title.textContent=label;svg.append(title);
  const defs=svgNode('defs'),clip=svgNode('clipPath',{id});
  clip.append(svgNode('rect',{x:'56',y:'28',width:'488',height:'180'}));defs.append(clip);svg.append(defs);
  return svg;
}
function axisText(svg:SVGSVGElement, text:string, x:number, y:number, anchor='start'):void {
  const label=svgNode('text',{x:String(x),y:String(y),'text-anchor':anchor,fill:'var(--muted)'});label.textContent=text;svg.append(label);
}
type HistorySeries = {
  readonly channel:string; readonly unit:string; readonly color:string; readonly dash:string;
  readonly minimum:number; readonly maximum:number; readonly clipId:string;
  readonly points:readonly {readonly xFraction:number; readonly value:number|null}[];
};
function historySeries(svg:SVGSVGElement, spec:HistorySeries):void {
  const group=svgNode('g',{'data-channel':spec.channel,'data-unit':spec.unit,'data-points':JSON.stringify(spec.points),'clip-path':'url(#'+spec.clipId+')'});
  let segment:string[]=[];
  const flush=()=>{
    if(!segment.length)return;
    group.append(svgNode('polyline',{points:segment.join(' '),fill:'none',stroke:spec.color,'stroke-width':'2','stroke-dasharray':spec.dash}));
    if(segment.length===1){const [x,y]=segment[0]?.split(',')??[];if(x&&y)group.append(svgNode('circle',{cx:x,cy:y,r:'3',fill:spec.color}));}
    segment=[];
  };
  for(const point of spec.points){if(point.value===null){flush();continue;}
    segment.push(String(56+point.xFraction*488)+','+String(208-(point.value-spec.minimum)/(spec.maximum-spec.minimum)*180));}
  flush();svg.append(group);
}
function renderCardHistory(history:ObservedHistory):HTMLElement {
  const view=cardPanelView(history.card),card=element('section','','chart-card history-side'),side=history.key.side;
  card.id='native-card-history-'+side;card.dataset.historyKind='card120';card.dataset.side=side;
  Object.assign(card.dataset,{runId:history.key.runId,generation:String(history.key.generation),acceptedStep:String(history.acceptedStep),retained:String(history.card.speedKmh.length)});
  card.append(element('h4',side+' · 最近界面速度趋势 / km/h'));
  const current=element('p');
  for(const [field,label,unit]of [['speedKmh','当前速度','km/h'],['timeS','仿真时间','s'],['distanceM','行驶距离','m']]as const){
    const value=view.current[field],output=element('output',value===undefined?'缺失':String(value)+' '+unit);
    Object.assign(output.dataset,{field,value:value===undefined?'null':String(value),unit,side,runId:history.key.runId,generation:String(history.key.generation),acceptedStep:String(history.acceptedStep)});
    current.append(label+' ',output,' · ');
  }
  card.append(current);
  if(view.lowerBound===null||view.upperBound===null)card.append(element('p','暂无速度历史；缺失','history-empty'));
  else{
    const clipId='card120-clip-'+side,svg=historySvg(side+' 速度趋势，仅界面历史，非科学记录',clipId);svg.dataset.historyPlot='card120';
    svg.append(svgNode('path',{d:'M56 28 V208 H544',fill:'none',stroke:'var(--line)'}));
    historySeries(svg,{channel:'speedKmh',unit:'km/h',color:'var(--cyan)',dash:'',minimum:view.lowerBound,maximum:view.upperBound,clipId,points:view.points.map(p=>({xFraction:p.xFraction,value:p.speedKmh}))});
    axisText(svg,String(view.upperBound),48,36,'end');axisText(svg,String(view.lowerBound),48,208,'end');axisText(svg,'界面观察顺序（等间距）',56,244);
    card.append(svg,element('p','最新趋势 '+view.latestSpeedKmh+' km/h · 纵轴 '+view.lowerBound+' – '+view.upperBound+' km/h','tiny'));
  }
  card.append(element('p',history.card.speedKmh.length+' / 120 界面观察 · '+history.key.runId+' / 代 '+history.key.generation+' / step '+history.acceptedStep,'tiny'));
  return card;
}
function renderSpeedHistory(history:ObservedHistory, controls:PlotControls):HTMLElement {
  const view=speedPlotView(history.plot,controls),side=history.key.side,card=element('section','','chart-card history-side');
  card.id='native-speed-plot-'+side;Object.assign(card.dataset,{historyKind:'speedplot600',side,runId:history.key.runId,generation:String(history.key.generation),acceptedStep:String(history.acceptedStep),retained:String(history.plot.speeds.length),thermalRetained:String(history.plot.temperatures.length)});
  card.append(element('h4',side+' · 状态曲线 · GUI 观察'));
  const clipId='speedplot-clip-'+side,svg=historySvg(side+' 状态曲线 · 左 km/h · 右 °C · 时间 s',clipId);svg.dataset.historyPlot='speedplot600';
  Object.assign(svg.dataset,{leftS:String(view.leftS),rightS:String(view.rightS),speedMaximumKmh:String(view.speedMaximumKmh),temperatureMinimumC:String(view.temperatureMinimumC),temperatureMaximumC:String(view.temperatureMaximumC)});
  for(let i=0;i<=4;i++){const y=208-i*45;svg.append(svgNode('path',{d:'M56 '+y+' H544',stroke:'var(--line)',fill:'none'}));
    axisText(svg,(view.speedMaximumKmh*i/4).toFixed(0),48,y+4,'end');
    if(controls.showTemperature)axisText(svg,String(-40+220*i/4),552,y+4);
  }
  axisText(svg,'km/h',56,20);if(controls.showTemperature)axisText(svg,'°C',544,20,'end');
  axisText(svg,view.leftS.toFixed(1)+' s',56,244);axisText(svg,view.rightS.toFixed(1)+' s',544,244,'end');
  historySeries(svg,{channel:'speedKmh',unit:'km/h',color:'var(--cyan)',dash:'',minimum:0,maximum:view.speedMaximumKmh,clipId,points:view.speeds.map(p=>({xFraction:p.xFraction,value:p.speedKmh}))});
  for(const [channel,color,dash]of [['frontC','var(--orange)','8 4'],['rearC','var(--text)','2 4'],['engineC','var(--red)','8 4 2 4']]as const){
    historySeries(svg,{channel,unit:'°C',color,dash,minimum:-40,maximum:180,clipId,points:view.temperatures.map(p=>({xFraction:p.xFraction,value:p[channel]}))});
  }
  card.append(svg);
  if(!controls.showSpeed&&!controls.showTemperature)card.append(element('p','请选择显示通道；原生时间和记录不变。','history-empty'));
  else if(!view.speeds.length&&!view.temperatures.length)card.append(element('p','暂无窗口内界面观察；缺失','history-empty'));
  if(controls.showTemperature&&!view.temperatures.length)card.append(element('p','温度 unavailable · 当前窗口无热模型观察','tiny'));
  if(!history.plot.engineAvailable)card.append(element('p','引擎温度 unavailable · '+history.engineUnavailableReason,'tiny'));
  card.append(element('p','车速：实线；前胎：虚线；后胎：点线；引擎：点划线（仅支持时）。温度 −40…180°C，超出部分裁剪；精确 SI 值见原生读数 / journal。','tiny'),
    element('p',history.plot.speeds.length+' / 600 速度观察 · '+history.plot.temperatures.length+' / 600 温度观察 · '+view.leftS+' – '+view.rightS+' s','tiny'));
  return card;
}

/** Read-only view of retained GUI observations; controls never acquire observations. */
export function renderPresentationHistories(host:HTMLElement, histories:readonly ObservedHistory[]):void {
  const existing=host.querySelector<HTMLElement>('[data-history-root]'),root=existing??element('section','','presentation-histories');
  root.dataset.historyRoot='true';root.setAttribute('aria-label','Qt 界面观察历史');
  const cards=root.querySelector<HTMLElement>('[data-history-cards]')??element('div','','history-grid');cards.dataset.historyCards='true';
  const plots=root.querySelector<HTMLElement>('[data-history-plots]')??element('div','','history-grid');plots.dataset.historyPlots='true';
  const window=root.querySelector<HTMLSelectElement>('select[aria-label="时间窗口"]')??element('select');
  const speed=root.querySelector<HTMLInputElement>('[data-chart-visible="speed"]')??element('input');
  const heat=root.querySelector<HTMLInputElement>('[data-chart-visible="temperature"]')??element('input');
  const missing=root.querySelector<HTMLElement>('[data-history-missing]')??element('p','暂无此运行 / 代的界面观察历史；不会用科学日志补造。','history-empty');missing.dataset.historyMissing='true';
  if(!existing){
    root.append(element('h3','界面观察历史 · Card 120 / SpeedPlot 600'),element('p','仅记录本页成功接受的当前观察，不补采 journal。回放游标只改变原生读数，不改写此历史；待确认重置保留原代。','tiny'));
    const controls=element('fieldset','','history-controls');controls.append(element('legend','状态曲线显示'));
    const label=element('label','时间窗口 ');window.setAttribute('aria-label','时间窗口');window.dataset.historyControl='window';
    for(const seconds of [5,10,20]){const option=element('option',seconds+' s');option.value=String(seconds);window.append(option);}
    window.value=String(DEFAULT_PLOT_CONTROLS.windowS);label.append(window);controls.append(label);
    speed.type='checkbox';heat.type='checkbox';speed.checked=DEFAULT_PLOT_CONTROLS.showSpeed;heat.checked=DEFAULT_PLOT_CONTROLS.showTemperature;
    speed.dataset.chartVisible='speed';heat.dataset.chartVisible='temperature';
    const speedLabel=element('label'),heatLabel=element('label');speedLabel.append(speed,' 显示车速');heatLabel.append(heat,' 显示温度（前 / 后胎 / 引擎）');controls.append(speedLabel,heatLabel);
    root.append(cards,controls,plots,missing);host.append(root);
  }
  cards.replaceChildren(...histories.map(h=>renderCardHistory(h)));missing.hidden=histories.length!==0;
  const draw=()=>{const settings:PlotControls={windowS:window.value==='5'?5:window.value==='10'?10:20,showSpeed:speed.checked,showTemperature:heat.checked};
    plots.replaceChildren(...histories.map(h=>renderSpeedHistory(h,settings)));};
  for(const input of [window,speed,heat])input.onchange=draw;
  draw();
}

/** Re-rendering and chart controls never send native commands or move sample time. */
export function renderTelemetry(host: HTMLElement, run: NativeRun, step?: number, histories:readonly ObservedHistory[]=[]): void {
  const historyHost=host.querySelector<HTMLElement>('[data-presentation-histories]')??element('div');
  historyHost.dataset.presentationHistories='true';renderPresentationHistories(historyHost,histories);
  const previousChannel=host.querySelector<HTMLSelectElement>('select[aria-label="图表通道"]')?.value;
  const previousWindow=host.querySelector<HTMLSelectElement>('select[aria-label="日志时间窗口"]')?.value;
  const existing=host.querySelector<HTMLElement>('[data-telemetry-root]');
  const root = existing??element('section', '', 'telemetry');root.dataset.telemetryRoot='true';root.setAttribute('aria-label', '原生遥测');
  const readings=element('section');readings.dataset.telemetryReadings='true';
  readings.append(element('h3','原生遥测 · SI / 原生单位换算'));
  readings.append(element('p',run.job.runId + ' · 代 ' + run.job.status?.generation + ' · 已提交步 ' + run.job.status?.committedStep,'tiny'));
  readings.append(element('p','科学状态 unvalidated · 数值只读自已提交 native 样本；图表抽样不替代完整记录。','tiny'));
  const metrics = element('div');
  for (const channel of CHANNELS.slice(0,6)) {
    const row = element('div','','metric'); row.append(element('div',channel.label,'metric-label'));
    const values = element('div');
    for (const side of selectedSample(run,step)?.sides ?? []) {
      const output = readingNode(reading(run,side.id,channel.path,channel.unit,step));
      output.className = side.id === 'A' ? 'a-color' : 'b-color';
      output.prepend(side.id + ' '); const sideRow=element('div','','metric-values');sideRow.append(output);values.append(sideRow);
    }
    row.append(values); metrics.append(row);
  }
  const shaft = selectedSample(run,step)?.sides.map(s => {
    const q = reading(run,s.id,'display.shaftSpeedRpm','rpm',step);
    return s.id + ' 实际 RPM: ' + (q.value === null ? displayValue(q) : String(q.value) + ' rpm（native 实际轴速单位换算）');
  }).join(' · ') ?? 'unavailable';
  const wind=element('p','环境风速（native 冻结消费值，沿道路 +t；不是相对空气速度） ','tiny');wind.dataset.environmentWind='true';
  for(const side of selectedSample(run,step)?.sides??[]){wind.append(side.id+' ',readingNode(reading(run,side.id,'configuration.windMps','m/s',step)),' ');}
  metrics.className='native-reading-grid';readings.append(metrics,element('p',shaft,'tiny'),wind,thermalLegend(run));
  const chart = element('section','','chart-card'), label = element('label','图表通道 '), select = element('select');
  select.setAttribute('aria-label','图表通道');
  for (const channel of CHANNELS) { const option=element('option',channel.label+' / '+channel.unit); option.value=channel.path; select.append(option); }
  if(previousChannel && CHANNELS.some(c=>c.path===previousChannel))select.value=previousChannel;
  chart.append(element('h3','科学日志通道 · 只读显示'));
  label.append(select); const windowLabel=element('label',' 日志时间窗口 '), windowSelect=element('select'); windowSelect.setAttribute('aria-label','日志时间窗口');
  for(const seconds of [5,10,20]) {const option=element('option',seconds+' s');option.value=String(seconds);windowSelect.append(option);}
  windowSelect.value=previousWindow&&['5','10','20'].includes(previousWindow)?previousWindow:'20';
  windowLabel.append(windowSelect); const graph=element('section');
  chart.append(label,windowLabel,graph);
  const draw = () => {
    const chosen=CHANNELS.find(c=>c.path===select.value);if(!chosen)return;
    graph.replaceChildren();
    const channels=[chosen];
    if(!channels.length)graph.append(element('p','请选择显示通道；原生时间和记录不变。'));
    for(const channel of channels){
    const windowS=windowSelect.value==='5'?5:windowSelect.value==='10'?10:20;
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.dataset.channel=channel.path;
    svg.setAttribute('viewBox','0 0 600 190');svg.setAttribute('width','100%');svg.setAttribute('height','190');svg.setAttribute('role','img');svg.setAttribute('aria-label',channel.label+' / '+channel.unit+' · 时间 s');
    const title=document.createElementNS(svg.namespaceURI,'title'); title.textContent=channel.label+' / '+channel.unit+' · 时间 s · A 实线 / B 虚线'; svg.append(title);
    const sides=selectedSample(run,step)?.sides ?? [];
    // Clip the display prefix at the selected step; no extrapolation/interpolation.
    const prefix=step===undefined?run:{...run,samples:run.samples.filter(s=>s.acceptedStep<=step)};
    const series=sides.map(s=>({id:s.id,points:chartPoints(prefix,s.id,channel.path,windowS)}));
    const finite=series.flatMap(s=>s.points.flatMap(p=>p.value===null?[]:[p.value]));
    const min=Math.min(...finite),max=Math.max(...finite),end=series.flatMap(s=>s.points).at(-1)?.timeS ?? 0;
    const left=Math.max(0,end-windowS), span=Math.max(max-min,1);
    const axis=document.createElementNS(svg.namespaceURI,'path');axis.setAttribute('d','M20 20 V165 H580');axis.setAttribute('fill','none');axis.setAttribute('stroke','var(--line)');svg.append(axis);
    for(const side of series){
      const group=document.createElementNS(svg.namespaceURI,'g'); group.setAttribute('data-side',side.id);group.setAttribute('data-points',JSON.stringify(side.points));
      let segment:string[]=[];
      const flush=()=>{if(!segment.length)return;const line=document.createElementNS(svg.namespaceURI,'polyline');line.setAttribute('points',segment.join(' '));line.setAttribute('fill','none');line.setAttribute('stroke',side.id==='A'?'var(--cyan)':'var(--orange)');line.setAttribute('stroke-width','2');if(side.id==='B')line.setAttribute('stroke-dasharray','6 4');group.append(line);segment=[];};
      for(const p of side.points){if(p.value===null){flush();continue;}const x=20+(p.timeS-left)/windowS*560,y=165-(p.value-min)/span*140;segment.push(x+','+y);
        const point=document.createElementNS(svg.namespaceURI,'circle');point.setAttribute('cx',String(x));point.setAttribute('cy',String(y));point.setAttribute('r','2');point.setAttribute('fill',side.id==='A'?'var(--cyan)':'var(--orange)');group.append(point);}flush();svg.append(group);
    }
    const description=element('p',finite.length?channel.label+' / '+channel.unit+' · 原生范围 '+min+'–'+max+' · '+left+'–'+end+' s（窗口 '+windowS+' s）· A 实线 / B 虚线 · journal 显示抽样，最多 600 点；独立于 GUI 历史':'unavailable · 当前已提交样本没有此通道','tiny');
    graph.append(svg,description);
    }
  };
  select.addEventListener('change',draw);windowSelect.addEventListener('change',draw);draw();chart.dataset.telemetryJournal='true';
  const details=element('details','','method');details.append(element('summary','全部原生量 · frame / 作用点 / 来源'));
  for(const side of selectedSample(run,step)?.sides ?? [])for(const q of side.quantities){
    const p=element('p'); p.append(element('strong',side.id+' '+q.name+' '),readingNode(reading(run,side.id,'quantity.'+q.name,q.unit,step)),element('span',' · '+q.frame+' · '+(q.point??q.pointUnavailableReason)+' · '+q.meaning));details.append(p);
  }
  details.dataset.telemetryDetails='true';
  if(!existing){root.append(readings,historyHost,chart,details);host.replaceChildren(root);}
  else{
    root.querySelector('[data-telemetry-readings]')?.replaceWith(readings);
    root.querySelector('[data-telemetry-journal]')?.replaceWith(chart);
    root.querySelector('[data-telemetry-details]')?.replaceWith(details);
  }
}
