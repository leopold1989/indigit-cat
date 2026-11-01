import {NativeError} from '../native-client.ts';
import type {NativeRun, NativeSample, NativeSide, Quantity} from '../native-client.ts';

export type Reading = Quantity & {
  readonly runId: string; readonly generation: number | null; readonly acceptedStep: number | null;
  readonly side: 'A' | 'B'; readonly source: string;
};
export type Channel = {readonly path: string; readonly label: string; readonly unit: string};
export const CHANNELS: readonly Channel[] = [
  {path:'motion.speedMps',label:'车速',unit:'m/s'},
  {path:'quantity.shaftSpeedRadS',label:'实际轴角速度',unit:'rad/s'},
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

/** Paths name public native fields only; this is projection, never a solver. */
export function nativeValue(side: NativeSide, path: string): number | null {
  const [root, ...keys] = path.split('.');
  switch (root) {
    case 'quantity': return side.quantities.find(q => q.name === keys.join('.'))?.value ?? null;
    case 'motion': return side.motion[keys.join('.')] ?? null;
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
  const q = path.startsWith('quantity.') ? side?.quantities.find(q => q.name === name) : undefined;
  const value = side ? nativeValue(side, path) : null;
  return {...(q ?? {name, value, unit, frame:path.startsWith('quantity.')?'unavailable':'scalar', point:path.startsWith('quantity.')?null:'not applicable', pointUnavailableReason:path.startsWith('quantity.')?'Native quantity not exported at this sample':'',
    meaning:path, unavailableReason:value === null ? 'Native field not exported/applicable at this committed sample' : ''}),
    value, runId:run.job.runId, generation:sample?.generation ?? run.job.status?.generation ?? null,
    acceptedStep:sample?.acceptedStep ?? null, side:sideId,
    source:'native sample: ' + path + '; parameter provenance is not exported by this contract'};
}
export function displayValue(q: Pick<Quantity, 'value' | 'unit' | 'unavailableReason'>): string {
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

/** Re-rendering and chart controls never send native commands or move sample time. */
export function renderTelemetry(host: HTMLElement, run: NativeRun, step?: number): void {
  const previousChannel=host.querySelector<HTMLSelectElement>('select[aria-label="图表通道"]')?.value;
  const previousWindow=host.querySelector<HTMLSelectElement>('select[aria-label="时间窗口"]')?.value;
  const root = element('section', '', 'telemetry'); root.setAttribute('aria-label', '原生遥测');
  root.append(element('h3','原生遥测 · SI'));
  root.append(element('p',run.job.runId + ' · 代 ' + run.job.status?.generation + ' · 已提交步 ' + run.job.status?.committedStep,'tiny'));
  root.append(element('p','科学状态 unvalidated · 数值只读自已提交 native 样本；图表抽样不替代完整记录。','tiny'));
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
    const q = reading(run,s.id,'quantity.shaftSpeedRadS','rad/s',step);
    return s.id + ' 实际 RPM: ' + (q.value === null ? displayValue(q) : String(q.value*60/(2*Math.PI)) + ' rpm (rad/s × 60 / 2π)');
  }).join(' · ') ?? 'unavailable';
  root.append(metrics,element('p',shaft,'tiny'),element('p','环境风速 unavailable：冻结配置读回尚未由服务提供；相对空气速度不是环境风速。','tiny'));
  const chart = element('section','','chart-card'), label = element('label','图表通道 '), select = element('select');
  select.setAttribute('aria-label','图表通道');
  for (const channel of CHANNELS) { const option=element('option',channel.label+' / '+channel.unit); option.value=channel.path; select.append(option); }
  if(previousChannel && CHANNELS.some(c=>c.path===previousChannel))select.value=previousChannel;
  label.append(select); const windowLabel=element('label',' 时间窗口 '), windowSelect=element('select'); windowSelect.setAttribute('aria-label','时间窗口');
  for(const seconds of [5,10,20]) {const option=element('option',seconds+' s');option.value=String(seconds);windowSelect.append(option);}
  if(previousWindow && ['5','10','20'].includes(previousWindow))windowSelect.value=previousWindow;
  windowLabel.append(windowSelect); const graph=element('section'); chart.append(label,windowLabel,graph);
  const draw = () => {
    const channel=CHANNELS.find(c=>c.path===select.value); if(!channel)return;
    const windowS=windowSelect.value==='5'?5:windowSelect.value==='10'?10:20;
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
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
    const description=element('p',finite.length?channel.label+' / '+channel.unit+' · 原生范围 '+min+'–'+max+' · '+left+'–'+end+' s（窗口 '+windowS+' s）· A 实线 / B 虚线 · 最多 600 个 native 点':'unavailable · 当前已提交样本没有此通道','tiny');
    graph.replaceChildren(svg,description);
  };
  select.addEventListener('change',draw);windowSelect.addEventListener('change',draw);draw();root.append(chart);
  const details=element('details','','method');details.append(element('summary','全部原生量 · frame / 作用点 / 来源'));
  for(const side of selectedSample(run,step)?.sides ?? [])for(const q of side.quantities){
    const p=element('p'); p.append(element('strong',side.id+' '+q.name+' '),readingNode(reading(run,side.id,'quantity.'+q.name,q.unit,step)),element('span',' · '+q.frame+' · '+(q.point??q.pointUnavailableReason)+' · '+q.meaning));details.append(p);
  }
  root.append(details);host.replaceChildren(root);
}
