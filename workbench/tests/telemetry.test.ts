import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {writeFileSync} from 'node:fs';
import {chartPoints, displayValue, nativeValue, reading, renderPresentationHistories, renderTelemetry, sourcePowerSample, wheelMotionSample, TelemetryHistories} from '../src/ui/telemetry.ts';
import {SessionStore} from '../src/session-store.ts';
import {HistoryInputError} from '../src/ui/presentation-history.ts';
import {QT_ROWS, observeQtRow, parsePhysicsCatalog, qtReadingPath} from '../src/ui/physics-panel.ts';
import {NativeError} from '../src/native-client.ts';
import type {NativeRun, NativeSample, Quantity} from '../src/native-client.ts';

function fixtureRun():NativeRun {
  const q:Quantity={name:'shaftSpeedRadS',value:7,unit:'rad/s',frame:'scalar',point:'not applicable',pointUnavailableReason:'',meaning:'actual native shaft speed',unavailableReason:''};
  const samples:NativeSample[]=Array.from({length:1001},(_,acceptedStep)=>({generation:9,acceptedStep,status:'paused',model:'legacy',modelVersion:'unit-test',integrator:'unit-test',units:'SI',coordinates:'RH',scientificStatus:'unvalidated',durable:false,
    sides:[{id:'A',powertrain:'electric',motion:{timeS:acceptedStep/100,positionM:acceptedStep,speedMps:3,accelerationMps2:0,aeroForceN:0,roadGrade:0},extended:null,quantities:[{...q,value:acceptedStep===500?null:7,unavailableReason:acceptedStep===500?'controlled missing sample':''}]}]}));
  return {job:{runId:'unit-run',state:'paused',status:{generation:9,acceptedStep:1000,committedStep:1000,lastCommandSequence:3,identity:{model:'legacy',modelVersion:'unit-test',integrator:'unit-test',configId:'unit-config',configSha256:'a'.repeat(64),geometrySha256:'b'.repeat(64),backendVersion:'test',binarySha256:'c'.repeat(64)},durable:true,recordingStatus:'recording',engineeringValidation:'pending',scientificStatus:'unvalidated'},artifacts:[],error:null,process:null},samples,artifacts:[]};
}

test('readings preserve native values, missing reasons and unresolved points',()=>{
  // Given a typed unit fixture with an explicitly missing native quantity.
  const run=fixtureRun(),before=JSON.stringify(run);
  // When the unavailable public sample is projected.
  const q=reading(run,'A','quantity.shaftSpeedRadS','rad/s',500);
  // Then null and its native reason survive, and the source is unchanged.
  assert.equal(q.value,null);assert.equal(q.unavailableReason,'controlled missing sample');assert.match(displayValue(q),/unavailable/);assert.equal(q.generation,9);assert.equal(q.acceptedStep,500);assert.equal(JSON.stringify(run),before);
});
test('missing side or field stays unavailable rather than zero',()=>{
  // Given a single-side native sample.
  const run=fixtureRun();
  // When requesting unavailable B or environment wind.
  const absent=reading(run,'B','quantity.shaftSpeedRadS','rad/s'),wind=reading(run,'A','extended.windMps','m/s');
  // Then there is no plausible fallback value or fabricated force metadata.
  assert.equal(absent.value,null);assert.equal(absent.point,null);assert.equal(absent.frame,'unavailable');assert.equal(wind.value,null);assert.ok(wind.unavailableReason);
});
test('shaft speed is independent from road and air speed',()=>{
  // Given deliberately different shaft and road values, with no air field.
  const run=fixtureRun();
  // When each channel is read.
  const actual=[reading(run,'A','quantity.shaftSpeedRadS','rad/s').value,reading(run,'A','motion.speedMps','m/s').value,reading(run,'A','extended.relativeAirSpeedMps','m/s').value];
  // Then no speed is synthesized from another.
  assert.deepEqual(actual,[7,3,null]);
});
function powerFixture():NativeRun {
  const run=fixtureRun(),initial=run.samples[0],current=run.samples[1];
  assert.ok(run.job.status&&initial&&current);
  const initialSide=initial.sides[0],currentSide=current.sides[0];assert.ok(initialSide&&currentSide);
  const quantity=(name:string,value:number|null,unit='W',unavailableReason=''):Quantity=>({
    name,value,unit,frame:'scalar',point:'not applicable',pointUnavailableReason:'',meaning:'synthetic test quantity',unavailableReason,
  });
  return {...run,job:{...run.job,status:{...run.job.status,acceptedStep:1,committedStep:1}},
    samples:[
      {...initial,sides:[{...initialSide,quantities:[quantity('accessoryPowerW',125),quantity('sourcePowerW',0)]}]},
      {...current,sides:[
        {...currentSide,quantities:[quantity('accessoryPowerW',125),quantity('sourcePowerW',540)]},
        {...currentSide,id:'B',quantities:[quantity('thermalPowerW',23),quantity('sourcePowerW',-300)]},
      ]},
    ]};
}
test('power projection uses sourcePowerW for the selected side and accepted step',()=>{
  const run=powerFixture(),before=JSON.stringify(run);
  assert.deepEqual(sourcePowerSample(run,'A',0),{kind:'available',watts:0,sourceIdentity:'unit-run/g9/step0/A/sourcePowerW'});
  assert.deepEqual(sourcePowerSample(run,'A',1),{kind:'available',watts:540,sourceIdentity:'unit-run/g9/step1/A/sourcePowerW'});
  assert.deepEqual(sourcePowerSample(run,'B',1),{kind:'available',watts:-300,sourceIdentity:'unit-run/g9/step1/B/sourcePowerW'});
  assert.deepEqual(sourcePowerSample(run,'B',0),{kind:'unavailable',reason:'B 侧在此样本中不可用'});
  assert.deepEqual(sourcePowerSample(run,'A',2),{kind:'unavailable',reason:'无对应的已提交原生样本'});
  assert.equal(JSON.stringify(run),before);
});
test('missing, ambiguous or invalid source power never falls back to another W value',()=>{
  const run=powerFixture(),sample=run.samples[1],side=sample?.sides[0];assert.ok(sample&&side);
  const accessory=side.quantities[0],source=side.quantities[1];assert.ok(accessory&&source);
  const project=(quantities:readonly Quantity[])=>sourcePowerSample({...run,samples:[{...sample,sides:[{...side,quantities}]}]},'A',1);
  assert.deepEqual(project([accessory]),{kind:'unavailable',reason:'原生样本未导出 sourcePowerW'});
  assert.deepEqual(project([accessory,source,{...source,value:999}]),{kind:'unavailable',reason:'原生样本的 sourcePowerW 不唯一'});
  assert.deepEqual(project([accessory,{...source,unit:'kW'}]),{kind:'unavailable',reason:'sourcePowerW 单位必须为 W，收到 kW'});
  assert.deepEqual(project([accessory,{...source,value:null,unavailableReason:'native missing'}]),{kind:'unavailable',reason:'sourcePowerW：native missing'});
  assert.deepEqual(project([accessory,{...source,value:null}]),{kind:'unavailable',reason:'sourcePowerW 缺失或不是有限值'});
  assert.deepEqual(project([accessory,{...source,value:NaN}]),{kind:'unavailable',reason:'sourcePowerW 缺失或不是有限值'});
});
function wheelFixture(model:'legacy'|'extended'|'dynamic'):NativeRun {
  const run=powerFixture(),initial=run.samples[0],current=run.samples[1];
  assert.ok(initial&&current);
  const initialSide=initial.sides[0],a=current.sides[0],b=current.sides[1];assert.ok(initialSide&&a&&b);
  const motion=(side:typeof a,angle:number)=>({...side.motion,roadAngleRad:0,wheelAngleRad:angle});
  const ext=(front:number,rear:number,steer:number)=>model==='legacy'?null:{
    steerAngleRad:steer,axles:[{wheelAngleRad:front},{wheelAngleRad:rear}],
  };
  return {...run,samples:[
    {...initial,model,sides:[{...initialSide,motion:motion(initialSide,.25),extended:ext(.31,-.42,.15)}]},
    {...current,model,sides:[
      {...a,motion:motion(a,.6),extended:ext(.7,-.8,.2)},
      {...b,motion:motion(b,-.4),extended:ext(-.9,1.1,-.3)},
    ]},
  ]};
}
test('wheel projection uses the selected accepted legacy sample and labels both sides',()=>{
  const run=wheelFixture('legacy'),before=JSON.stringify(run);
  assert.deepEqual(wheelMotionSample(run,'A',0),{kind:'available',model:'legacy',frontAngleRad:.25,rearAngleRad:.25,steerAngleRad:0,sourceIdentity:'unit-run/g9/step0/A/wheel-motion'});
  assert.deepEqual(wheelMotionSample(run,'A',1),{kind:'available',model:'legacy',frontAngleRad:.6,rearAngleRad:.6,steerAngleRad:0,sourceIdentity:'unit-run/g9/step1/A/wheel-motion'});
  assert.deepEqual(wheelMotionSample(run,'B',1),{kind:'available',model:'legacy',frontAngleRad:-.4,rearAngleRad:-.4,steerAngleRad:0,sourceIdentity:'unit-run/g9/step1/B/wheel-motion'});
  assert.deepEqual(wheelMotionSample(run,'B',0),{kind:'unavailable',reason:'B 侧在此样本中不可用'});
  assert.deepEqual(wheelMotionSample(run,'A',2),{kind:'unavailable',reason:'无对应的已提交原生样本'});
  assert.equal(JSON.stringify(run),before);
});
for(const model of ['extended','dynamic'] as const)test(model+' wheel projection keeps axle and steering channels separate',()=>{
  const run=wheelFixture(model),before=JSON.stringify(run);
  assert.deepEqual(wheelMotionSample(run,'A',1),{kind:'available',model,frontAngleRad:.7,rearAngleRad:-.8,steerAngleRad:.2,sourceIdentity:'unit-run/g9/step1/A/wheel-motion'});
  assert.deepEqual(wheelMotionSample(run,'B',1),{kind:'available',model,frontAngleRad:-.9,rearAngleRad:1.1,steerAngleRad:-.3,sourceIdentity:'unit-run/g9/step1/B/wheel-motion'});
  assert.deepEqual(wheelMotionSample(run,'A',0),{kind:'available',model,frontAngleRad:.31,rearAngleRad:-.42,steerAngleRad:.15,sourceIdentity:'unit-run/g9/step0/A/wheel-motion'});
  assert.equal(JSON.stringify(run),before);
});
test('wheel projection rejects missing or invalid fields without inferring angles',()=>{
  const run=wheelFixture('extended'),sample=run.samples[1],side=sample?.sides[0];assert.ok(sample&&side);
  const project=(motion:typeof side.motion,extended:typeof side.extended,model='extended')=>
    wheelMotionSample({...run,samples:[{...sample,model,sides:[{...side,motion,extended}]}]},'A',1);
  const {wheelAngleRad:_unused,roadAngleRad:_road,...missing}=side.motion;
  for(const motion of [missing,{...side.motion,wheelAngleRad:NaN},{...side.motion,timeS:-1},{...side.motion,positionM:Infinity}]){
    const result=project(motion,side.extended);assert.equal(result.kind,'unavailable');
  }
  for(const extended of [null,{steerAngleRad:0,axles:[{wheelAngleRad:1}]},
    {steerAngleRad:0,axles:[{wheelAngleRad:1},{}]},
    {steerAngleRad:0,axles:[{wheelAngleRad:1},{wheelAngleRad:NaN}]},
    {steerAngleRad:NaN,axles:[{wheelAngleRad:1},{wheelAngleRad:2}]}]){
    const result=project(side.motion,extended);assert.equal(result.kind,'unavailable');
  }
  assert.equal(project(side.motion,side.extended,'legacy').kind,'unavailable');
  assert.equal(project(side.motion,side.extended,'unknown').kind,'unavailable');
  const other={...run,job:{...run.job,runId:'other-run'},samples:[{...sample,generation:10}]};
  assert.equal(wheelMotionSample(other,'A',1).kind,'available');
  assert.match(JSON.stringify(wheelMotionSample(other,'A',1)),/other-run\/g10\/step1\/A/);
});
test('chart sampling preserves endpoints and cannot advance native time',()=>{
  // Given a long frozen committed prefix.
  const run=fixtureRun(),before=JSON.stringify(run);
  // When charts are rendered at different UI frequencies/windows.
  const short=chartPoints(run,'A','motion.speedMps',5),full=chartPoints(run,'A','motion.speedMps',20);
  for(let i=0;i<100;i++)chartPoints(run,'A','quantity.shaftSpeedRadS',10);
  // Then the display is bounded, endpoints exact and every original byte unchanged.
  assert.equal(short[0]?.timeS,5);assert.equal(full.length,600);assert.equal(full[0]?.acceptedStep,0);assert.equal(full.at(-1)?.acceptedStep,1000);assert.equal(JSON.stringify(run),before);
});
test('chart gaps retain native nulls instead of connecting fabricated zeros',()=>{
  // Given an available channel with one missing native sample.
  const run=fixtureRun();
  // When the last five seconds of that channel are selected.
  const points=chartPoints(run,'A','quantity.shaftSpeedRadS',5);
  // Then the missing first point is still a gap.
  assert.equal(points[0]?.value,null);assert.equal(points[1]?.value,7);
});
test('Qt row mapping covers all 157 actual explanation rows exactly once',async()=>{
  // Given the repository parity contract, not a producer evidence dependency.
  const parity=JSON.parse(await readFile(new URL('../contracts/qt-parity-v1.json',import.meta.url),'utf8'));
  // When the module mapping is compared to its full explanation inventory.
  const explanations=parity.rows.filter((r:{domain:string})=>r.domain==='explanation');
  const expected=explanations.map((r:{id:string})=>r.id).sort();
  // Then no row is missing or duplicated, and displayed source locations match the live contract.
  assert.equal(expected.length,157);assert.deepEqual(QT_ROWS.map(r=>r.id).sort(),expected);assert.equal(new Set(QT_ROWS.map(r=>r.id)).size,157);
  for(const {id,source} of explanations){
    assert.equal(QT_ROWS.find(row=>row.id===id)?.qtSource,`${source.file}:${source.line}`,id);
  }
  for(const row of QT_ROWS.filter(r=>r.kind==='frozen'))assert.equal(observeQtRow(row,fixtureRun(),'A').available,false);
});
test('extended equivalents keep their native torque-over-radius identity',()=>{
  // Given an extended run identity, where motion drive is not contact force.
  const run=fixtureRun();assert.ok(run.job.status);const extended={...run,job:{...run.job,status:{...run.job.status,identity:{...run.job.status.identity,model:'extended'}}}};
  // When the Qt force row is bound.
  const row=QT_ROWS.find(r=>r.id==='QTP-0238');assert.ok(row);
  // Then the equivalent quantity is named explicitly.
  assert.equal(qtReadingPath(row,extended),'quantity.driveTorqueOverRadiusN');
});
test('catalog uses actual formulas and rejects an unsupported schema',async()=>{
  // Given the frozen repository catalog.
  const raw=JSON.parse(await readFile(new URL('../contracts/physics-catalog-v1.json',import.meta.url),'utf8'));
  // When metadata is parsed for explanation.
  const catalog=parsePhysicsCatalog(raw);
  // Then formulas and source references retain the published definition; no evaluation occurs.
  assert.equal(catalog.formulas.length,Object.keys(raw.checks).length);for(const f of catalog.formulas)assert.equal(f.formula,raw.checks[f.id].formula);
  assert.throws(()=>parsePhysicsCatalog({...raw,schemaVersion:'old'}),NativeError);assert.throws(()=>nativeValue(fixtureRun().samples[0]?.sides[0]??{id:'A',powertrain:'electric',motion:{},extended:null,quantities:[]},'animation.wheelRpm'),NativeError);
});

function historyFixture(step=0,runId='history-unit',generation=9):NativeRun {
  const run=fixtureRun();assert.ok(run.job.status);
  return {...run,job:{...run.job,runId,status:{...run.job.status,generation,acceptedStep:step,committedStep:step}},
    samples:run.samples.slice(0,step+1).map(s=>({...s,generation,sides:s.sides.map(side=>({...side,motion:{...side.motion,timeS:s.acceptedStep,speedMps:s.acceptedStep+1}}))}))};
}
function historyStore():SessionStore {return new SessionStore({getItem:()=>null,setItem:()=>{}});}
test('I01 sparse accepted refreshes acquire only latest GUI observations and preserve journal bytes',()=>{
  // Given a complete 1001-sample scientific prefix and independent artifact bytes.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(1000);
  const bytes=new TextEncoder().encode(JSON.stringify(run.samples)),before=bytes.slice();
  // When only the initial and final boundary are presented to the actual integration binding.
  histories.accept(store,historyFixture(0));histories.accept(store,run);
  // Then neither buffer is a decimated/backfilled journal or a fabricated B side.
  const observed=histories.forGeneration(run.job.runId,9);assert.equal(observed.length,1);
  assert.deepEqual(observed[0]?.plot.speeds.map(p=>p.timeS),[0,1000]);
  assert.deepEqual(observed[0]?.card.speedKmh,[3.6,1001*3.6]);assert.equal(run.samples.length,1001);assert.deepEqual(bytes,before);
});
test('I02 accepted GUI cadence retains separate tail120 and tail600 capacities without truncating the journal',()=>{
  // Given 611 accepted host refreshes against a shared immutable scientific prefix.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(610);assert.ok(run.job.status);
  // When the actual binding receives each successful current boundary once.
  for(let step=0;step<=610;step++)histories.accept(store,{...run,job:{...run.job,status:{...run.job.status,acceptedStep:step,committedStep:step}},samples:run.samples.slice(0,step+1)});
  // Then FIFO tails differ and the full scientific prefix remains available.
  const observed=histories.forGeneration(run.job.runId,9)[0];assert.ok(observed);
  assert.equal(observed.card.speedKmh.length,120);assert.equal(observed.card.speedKmh[0],492*3.6);
  assert.equal(observed.plot.speeds.length,600);assert.equal(observed.plot.speeds[0]?.timeS,11);assert.equal(run.samples.length,611);
});
test('I03 unconfirmed generation and stale committed prefix cannot bind, clear or relabel GUI history',()=>{
  // Given one accepted generation.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(10);histories.accept(store,run);
  const before=histories.forGeneration(run.job.runId,9)[0];
  // When a forged confirmation flag and then a regressed prefix reach the existing authority.
  assert.throws(()=>histories.accept(store,{...historyFixture(0,run.job.runId,10),confirmed:true}),NativeError);
  assert.throws(()=>histories.accept(store,historyFixture(9)),NativeError);
  // Then there is no new-generation state and the accepted object is identical.
  assert.equal(histories.forGeneration(run.job.runId,10).length,0);assert.equal(histories.forGeneration(run.job.runId,9)[0],before);
});
test('I04 malformed second-side heat rejects both staged side updates atomically',()=>{
  // Given valid A-only history and a second-side thermal observation with a malformed native field.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(1);histories.accept(store,run);
  const latest=run.samples.at(-1);assert.ok(latest);const side=latest.sides[0];assert.ok(side);
  const before=histories.forGeneration(run.job.runId,9)[0];
  const malformed={...run,samples:[{...latest,sides:[{...side,motion:{...side.motion,speedMps:99}},
    {...side,id:'B' as const,extended:{engineThermalAndBoostSupported:false,engineTemperatureK:null,axles:[{tireTemperatureK:300},{tireTemperatureK:NaN}]}}]}]};
  // When the actual binding parses the complete observation before publication.
  assert.throws(()=>histories.accept(store,malformed),HistoryInputError);
  // Then even the valid A update was not published.
  assert.equal(histories.forGeneration(run.job.runId,9)[0],before);assert.equal(histories.forGeneration(run.job.runId,9).length,1);
});
test('I05 native unsupported engine null preserves tires, and distinct runs/sides never mix',()=>{
  // Given two runs and a genuine A/B thermal observation, with distinct native values.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(2),sample=run.samples.at(-1);assert.ok(sample);
  const side=sample.sides[0];assert.ok(side);
  const thermal={...sample,model:'extended',sides:[{...side,extended:{engineThermalAndBoostSupported:false,engineTemperatureK:null,axles:[{tireTemperatureK:300},{tireTemperatureK:310}]}},
    {...side,id:'B' as const,powertrain:'combustion',motion:{...side.motion,speedMps:20},extended:{engineThermalAndBoostSupported:true,engineTemperatureK:500,axles:[{tireTemperatureK:320},{tireTemperatureK:330}]}}]};
  // When accepted data is projected and another run becomes active.
  histories.accept(store,{...run,samples:[thermal]});histories.accept(store,historyFixture(0,'other-run'));
  // Then unsupported engine stays null while tire/engine channels keep their own side and raw range.
  const [a,b]=histories.forGeneration(run.job.runId,9);assert.ok(a&&b);
  assert.equal(a.plot.temperatures[0]?.engineC,null);assert.equal(a.plot.temperatures[0]?.frontC,300-273.15);
  assert.equal(b.plot.temperatures[0]?.engineC,500-273.15);assert.equal(b.plot.speeds[0]?.speedKmh,72);
  assert.equal(histories.forGeneration('other-run',9)[0]?.plot.speeds[0]?.timeS,0);
});
test('I06 omitted current speed/time remain missing while retained GUI histories survive',()=>{
  // Given a valid observation and then a host reading that omits speed/time.
  const histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(2);histories.accept(store,run);
  const latest=run.samples.at(-1);assert.ok(latest);const side=latest.sides[0];assert.ok(side);
  // When the same accepted boundary supplies only distance.
  histories.accept(store,{...run,samples:[{...latest,sides:[{...side,motion:{positionM:42}}]}]});
  // Then neither field becomes zero and SpeedPlot acquires no made-up time/speed.
  const current=histories.forGeneration(run.job.runId,9)[0];assert.ok(current);
  assert.equal(current.card.current.speedKmh,undefined);assert.equal(current.card.current.timeS,undefined);
  assert.deepEqual(current.card.speedKmh,[10.8]);assert.equal(current.plot.speeds.length,1);
});

// Deterministic DOM unit seam only: no browser, layout, native process or visual acceptance.
class HistoryDomNode {
  readonly tagName:string;readonly dataset:Record<string,string>={};readonly attributes=new Map<string,string>();
  readonly children:(HistoryDomNode|string)[]=[];readonly listeners=new Map<string,(()=>void)[]>();
  className='';id='';checked=false;hidden=false;type='';title='';onchange:(()=>void)|null=null;private parent:HistoryDomNode|null=null;private ownValue:string|undefined;private ownText='';
  constructor(tag:string){this.tagName=tag;}
  get value():string{return this.ownValue??this.children.find((c):c is HistoryDomNode=>c instanceof HistoryDomNode&&c.tagName==='option')?.value??'';}
  set value(v:string){this.ownValue=v;}
  get textContent():string{return this.ownText+this.children.map(c=>typeof c==='string'?c:c.textContent).join('');}
  set textContent(v:string){this.ownText=v;this.children.length=0;}
  setAttribute(name:string,value:string):void{this.attributes.set(name,value);if(name==='id')this.id=value;if(name.startsWith('data-'))this.dataset[name.slice(5).replace(/-([a-z])/g,(_,c:string)=>c.toUpperCase())]=value;}
  getAttribute(name:string):string|null{if(name==='id')return this.id;if(name.startsWith('data-'))return this.dataset[name.slice(5).replace(/-([a-z])/g,(_,c:string)=>c.toUpperCase())]??this.attributes.get(name)??null;return this.attributes.get(name)??null;}
  append(...nodes:(HistoryDomNode|string)[]):void{for(const node of nodes){if(node instanceof HistoryDomNode){node.remove();node.parent=this;}this.children.push(node);}}
  prepend(...nodes:(HistoryDomNode|string)[]):void{this.children.unshift(...nodes);}
  replaceChildren(...nodes:(HistoryDomNode|string)[]):void{for(const child of this.children)if(child instanceof HistoryDomNode)child.parent=null;this.children.length=0;this.ownText='';this.append(...nodes);}
  remove():void{if(this.parent){const i=this.parent.children.indexOf(this);if(i>=0)this.parent.children.splice(i,1);this.parent=null;}}
  replaceWith(node:HistoryDomNode):void{if(this.parent){const p=this.parent,i=p.children.indexOf(this);node.remove();p.children.splice(i,1,node);node.parent=p;this.parent=null;}}
  addEventListener(name:string,callback:()=>void):void{this.listeners.set(name,[...(this.listeners.get(name)??[]),callback]);}
  emit(name:string):void{for(const callback of this.listeners.get(name)??[])callback();if(name==='change')this.onchange?.();}
  querySelectorAll(selector:string):HistoryDomNode[]{
    const matched:HistoryDomNode[]=[];
    const match=selector.match(/^([\w-]+)?(?:\[([^=\]]+)(?:="([^"]*)")?\])?$/);
    if(!match)throw new Error('Unsupported unit DOM selector '+selector);
    for(const child of this.children)if(child instanceof HistoryDomNode){
      if((!match[1]||child.tagName===match[1])&&(!match[2]||(child.getAttribute(match[2])!==null&&(match[3]===undefined||child.getAttribute(match[2])===match[3]))))matched.push(child);
      matched.push(...child.querySelectorAll(selector));
    }return matched;
  }
  querySelector(selector:string):HistoryDomNode|null{return this.querySelectorAll(selector)[0]??null;}
}
function historyDom(t:test.TestContext):HTMLElement {
  const old=Reflect.get(globalThis,'document');
  Reflect.set(globalThis,'document',{createElement:(tag:string)=>new HistoryDomNode(tag),createElementNS:(_ns:string,tag:string)=>new HistoryDomNode(tag)});
  t.after(()=>{if(old===undefined)Reflect.deleteProperty(globalThis,'document');else Reflect.set(globalThis,'document',old);});
  return document.createElement('div');
}
function unitNode(value:unknown):HistoryDomNode {assert.ok(value instanceof HistoryDomNode);return value;}
function captureHistoryDom(name:string,host:HTMLElement):void {
  const directory=process.env.HISTORY_UI_EVIDENCE;
  if(!directory)return;
  const serialize=(node:HistoryDomNode):unknown=>({tag:node.tagName,id:node.id,attributes:Object.fromEntries(node.attributes),dataset:node.dataset,
    value:node.value,checked:node.checked,text:node.textContent,children:node.children.map(c=>typeof c==='string'?c:serialize(c))});
  writeFileSync(directory+'/'+name+'.dom-unit.json',JSON.stringify({surface:'synthetic DOM unit, not browser/visual acceptance',tree:serialize(unitNode(host))},null,2));
}
test('first accepted telemetry replaces the unavailable placeholder',t=>{
  const host=historyDom(t);host.textContent='尚无已提交原生样本；物理量 unavailable。';
  renderTelemetry(host,fixtureRun(),1);
  assert.ok(host.querySelector('[data-telemetry-root]'));
  assert.ok(!host.textContent?.includes('尚无已提交原生样本'));
});
test('I07 actual Card SVG centers a singleton and SpeedPlot defaults to the full twenty-second axis',t=>{
  // Given the real reducers/binding and a deterministic DOM unit seam.
  const host=historyDom(t),histories=new TelemetryHistories(),run=historyFixture(2);histories.accept(historyStore(),run);
  // When the production history renderer creates the actual vector views.
  renderPresentationHistories(host,histories.forGeneration(run.job.runId,9));
  // Then Card is index-spaced and SpeedPlot uses time=2/20, with real vector geometry.
  const root=unitNode(host),card=root.querySelector('[data-history-kind="card120"]'),plot=root.querySelector('[data-history-kind="speedplot600"]');assert.ok(card&&plot);
  assert.equal(card.querySelector('circle')?.getAttribute('cx'),'300');
  assert.equal(root.querySelector('select[aria-label="时间窗口"]')?.value,'20');
  assert.equal(plot.querySelector('svg')?.dataset.rightS,'20');
  assert.equal(JSON.parse(plot.querySelector('[data-channel="speedKmh"]')?.dataset.points??'[]')[0].xFraction,0.1);
  captureHistoryDom('I07-singleton-default20',host);
});
test('I08 real window and channel events filter SVG display and persist without acquiring observations',t=>{
  // Given two sparse observations and rendered controls.
  const host=historyDom(t),histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(25);
  histories.accept(store,historyFixture(10));histories.accept(store,run);
  const states=histories.forGeneration(run.job.runId,9),before=JSON.stringify(states);renderPresentationHistories(host,states);
  const root=unitNode(host),window=root.querySelector('select[aria-label="时间窗口"]'),speed=root.querySelector('[data-chart-visible="speed"]'),temperature=root.querySelector('[data-chart-visible="temperature"]');assert.ok(window&&speed&&temperature);
  // When real change handlers select 5s and hide both channel groups, followed by a repaint.
  window.value='5';window.emit('change');speed.checked=false;speed.emit('change');temperature.checked=false;temperature.emit('change');renderPresentationHistories(host,states);
  // Then display state survives and no acquisition or scientific mutation occurred.
  assert.equal(root.querySelector('select[aria-label="时间窗口"]')?.value,'5');assert.equal(root.querySelector('[data-chart-visible="speed"]')?.checked,false);
  assert.equal(root.querySelector('[data-chart-visible="temperature"]')?.checked,false);
  const plot=root.querySelector('[data-history-kind="speedplot600"]');assert.ok(plot);assert.equal(plot.querySelector('svg')?.dataset.leftS,'20');
  for(const series of plot.querySelectorAll('g'))assert.deepEqual(JSON.parse(series.dataset.points??'[]'),[]);
  assert.equal(JSON.stringify(histories.forGeneration(run.job.runId,9)),before);
  captureHistoryDom('I08-window-controls',host);
});
test('I09 replay rendering changes readings without feeding the live buffers',t=>{
  // Given two live GUI observations, and a user selecting the initial scientific sample.
  const host=historyDom(t),histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(25);
  histories.accept(store,historyFixture(10));histories.accept(store,run);const states=histories.forGeneration(run.job.runId,9),before=JSON.stringify(states);
  // When the full production telemetry renderer repaints replay and then latest.
  renderTelemetry(host,run,0,states);renderTelemetry(host,run,25,states);
  // Then the same observation state survives both paints and the Card still names the accepted boundary.
  assert.equal(JSON.stringify(histories.forGeneration(run.job.runId,9)),before);
  assert.equal(unitNode(host).querySelector('[data-history-kind="card120"]')?.dataset.acceptedStep,'25');
  captureHistoryDom('I09-replay-isolation',host);
});
test('I10 empty/missing history remains explicit and unsupported engine SVG has tire curves without an engine line',t=>{
  // Given a native EV thermal observation and the real DOM renderer.
  const host=historyDom(t),histories=new TelemetryHistories(),run=historyFixture(2),sample=run.samples.at(-1);assert.ok(sample);const side=sample.sides[0];assert.ok(side);
  histories.accept(historyStore(),{...run,samples:[{...sample,model:'extended',sides:[{...side,extended:{engineThermalAndBoostSupported:false,engineTemperatureK:null,axles:[{tireTemperatureK:300},{tireTemperatureK:310}]}}]}]});
  // When rendered.
  renderPresentationHistories(host,histories.forGeneration(run.job.runId,9));
  // Then both tire series have vector geometry and engine has no fabricated numeric geometry.
  const plot=unitNode(host).querySelector('[data-history-kind="speedplot600"]');assert.ok(plot);
  assert.ok(plot.querySelector('[data-channel="frontC"]')?.querySelector('polyline'));
  assert.ok(plot.querySelector('[data-channel="rearC"]')?.querySelector('polyline'));
  assert.equal(plot.querySelector('[data-channel="engineC"]')?.querySelector('polyline'),null);
  assert.match(plot.textContent,/unavailable/);
  captureHistoryDom('I10-unsupported-engine-tires',host);
});
test('I11 empty Card renders missing current values and no invented trend or scale',t=>{
  // Given an accepted boundary with omitted numeric motion fields.
  const host=historyDom(t),histories=new TelemetryHistories(),run=historyFixture(0),sample=run.samples[0];assert.ok(sample);const side=sample.sides[0];assert.ok(side);
  histories.accept(historyStore(),{...run,samples:[{...sample,sides:[{...side,motion:{}}]}]});
  // When the actual history view renders.
  renderPresentationHistories(host,histories.forGeneration(run.job.runId,9));
  // Then all numeric current outputs are explicitly missing and there is no fake Card geometry.
  const card=unitNode(host).querySelector('[data-history-kind="card120"]');assert.ok(card);
  assert.equal(card.querySelector('svg'),null);assert.equal(card.querySelectorAll('output').length,3);
  for(const output of card.querySelectorAll('output')){assert.equal(output.dataset.value,'null');assert.equal(output.textContent,'缺失');}
  captureHistoryDom('I11-empty-missing',host);
});
test('I12 accepted refresh preserves the actual history controls and binds their events to latest observations',t=>{
  // Given production telemetry with a user-selected window and existing focusable control nodes.
  const host=historyDom(t),histories=new TelemetryHistories(),store=historyStore(),run=historyFixture(2);
  histories.accept(store,run);renderTelemetry(host,run,2,histories.forGeneration(run.job.runId,9));
  const root=unitNode(host),window=root.querySelector('select[aria-label="时间窗口"]'),speed=root.querySelector('[data-chart-visible="speed"]'),heat=root.querySelector('[data-chart-visible="temperature"]');assert.ok(window&&speed&&heat);
  window.value='5';window.emit('change');
  // When a later accepted update repaints the production telemetry tree and that same select handles a key-like change.
  const next=historyFixture(25);histories.accept(store,next);renderTelemetry(host,next,25,histories.forGeneration(run.job.runId,9));
  assert.equal(root.querySelector('select[aria-label="时间窗口"]'),window);assert.equal(root.querySelector('[data-chart-visible="speed"]'),speed);assert.equal(root.querySelector('[data-chart-visible="temperature"]'),heat);
  assert.equal(window.value,'5');window.value='10';window.emit('change');
  // Then controls were never detached/recreated and their handler filters the latest GUI state.
  const plot=root.querySelector('[data-history-kind="speedplot600"]');assert.ok(plot);assert.equal(plot.querySelector('svg')?.dataset.leftS,'15');
  assert.equal(JSON.parse(plot.querySelector('[data-channel="speedKmh"]')?.dataset.points??'[]').length,1);
  assert.equal(histories.forGeneration(run.job.runId,9)[0]?.plot.speeds.length,2);
  captureHistoryDom('I12-stable-controls-latest-data',host);
});
