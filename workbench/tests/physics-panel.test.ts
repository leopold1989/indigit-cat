import test from 'node:test';
import assert from 'node:assert/strict';
import {QT_ROWS,observeQtRow,renderPhysicsPanel} from '../src/ui/physics-panel.ts';
import type {NativePointSelection} from '../src/ui/physics-panel.ts';
import type {NativeRun,NativeSample} from '../src/native-client.ts';
import {createCardPanel120,createSpeedPlot600,pushCardPanel120} from '../src/ui/presentation-history.ts';
const run:NativeRun={job:{runId:'readback',state:'paused',status:null,artifacts:[],error:null,process:null,configuration:{model:'extended',sides:[{id:'A',options:{'--mass-kg':'1731','--wind':'-4.25','--road-grade':'0.1'},parameters:{totalMassKg:1779}}],dynamic:null}},samples:[],artifacts:[]};
function row(id:string){const value=QT_ROWS.find(r=>r.id===id);assert.ok(value);return value;}
test('Qt provenance reads consumed configuration instead of generic unavailable text',()=>{
  const before=JSON.stringify(run);
  const mass=observeQtRow(row('QTP-0192'),run,'A');
  assert.equal(mass.available,true);assert.match(mass.text,/1731/);assert.match(mass.text,/assumed/);
  assert.match(observeQtRow(row('QTP-0202'),run,'A').text,/-4.25/);
  assert.match(observeQtRow(row('QTP-0205'),run,'A').text,/1779/);
  assert.equal(JSON.stringify(run),before);
});
test('a missing side or missing native option never borrows A or a draft value',()=>{
  assert.equal(observeQtRow(row('QTP-0192'),run,'B').available,false);
  assert.equal(observeQtRow(row('QTP-0219'),run,'A').available,false);
});
test('recording rows reflect the durable journal, not a native-placeholder zero',()=>{
  const observed=observeQtRow(row('QTP-0283'),run,'A');
  assert.equal(observed.available,false);
  assert.match(observed.text,/unavailable|缺失|确认/);
});

test('recording diagnostics use the selected durable native prefix and survive failed lifecycle',()=>{
  const sample={generation:3,acceptedStep:0,status:'paused',model:'dynamic',modelVersion:'test',integrator:'test',units:'SI',coordinates:'RH',scientificStatus:'unvalidated',durable:false,sides:[{id:'A',powertrain:'combustion',motion:{timeS:2},extended:{fuel:{generation:17}},quantities:[]}]} as const;
  const recorded:NativeRun={...run,samples:[sample],job:{...run.job,state:'failed',error:'disk full',status:{generation:3,acceptedStep:1,committedStep:0,lastCommandSequence:9,durable:false,recordingStatus:'failed',engineeringValidation:'pending',scientificStatus:'unvalidated',identity:{model:'dynamic',modelVersion:'test',integrator:'test',configId:'fixture',configSha256:'a'.repeat(64),geometrySha256:'b'.repeat(64),backendVersion:'test',binarySha256:'c'.repeat(64)}}}};
  assert.equal(observeQtRow(row('QTP-0283'),recorded,'A').text,'1 committed samples');
  assert.match(observeQtRow(row('QTP-0282'),recorded,'A').text,/fuel generation 17/);
  assert.match(observeQtRow(row('QTP-0286'),recorded,'A').text,/recordingFailed true.*disk full/);
  assert.match(observeQtRow(row('QTP-0334'),recorded,'A').text,/stable false.*accepted 1 \/ committed 0/);
});
test('history trace rows require matching real GUI state instead of treating descriptive labels as implemented charts',()=>{
  // Given an A-only retained Card and SpeedPlot scope, separate from an empty scientific record.
  const key={runId:run.job.runId,generation:3,side:'A'}as const;
  const history={key,card:pushCardPanel120(createCardPanel120(key),key,{speedKmh:36}),plot:createSpeedPlot600(key),acceptedStep:0,engineUnavailableReason:'unsupported'};
  const sample={generation:3,acceptedStep:0,status:'paused',model:'extended',modelVersion:'test',integrator:'test',units:'SI',coordinates:'RH',scientificStatus:'unvalidated',durable:false,sides:[]}as const;
  const selected={...run,samples:[sample]};
  // When the four actual chart rows are projected with and without matching history.
  for(const id of ['QTP-0161','QTP-0165','QTP-0166','QTP-0770']){
    assert.equal(observeQtRow(row(id),selected,'A').available,false);
    assert.equal(observeQtRow(row(id),selected,'B',0,[history]).available,false);
    assert.equal(observeQtRow(row(id),selected,'A',0,[{...history,key:{...key,generation:4}}]).available,false);
    // Then only the real matching scope is available; no B or different-generation chart is fabricated.
    assert.equal(observeQtRow(row(id),selected,'A',0,[history]).available,true);
  }
});

// Drive the existing panel's change callback without a renderer, server, or browser.
class PanelNode {
  readonly tag: string;
  children: PanelNode[] = [];
  attributes = new Map<string,string>();
  dataset: Record<string,string> = {};
  change?: () => void;
  value = '';
  ownText = '';

  constructor(tag: string) { this.tag = tag; }

  get textContent(): string { return this.ownText + this.children.map(child => child.textContent).join(''); }
  set textContent(value: string) { this.ownText = value; this.children = []; }
  get options(): PanelNode[] { return this.children; }
  append(...nodes: PanelNode[]) { this.children.push(...nodes); }
  replaceChildren(...nodes: PanelNode[]) { this.children = nodes; }
  setAttribute(name: string, value: string) { this.attributes.set(name, value); }
  addEventListener(event: string, callback: () => void) { assert.equal(event, 'change'); this.change = callback; }
  querySelector(selector: string) {
    assert.equal(selector, 'select[aria-label="选择力或力矩"]');
    return this.find(node => node.tag === 'select' && node.attributes.get('aria-label') === '选择力或力矩');
  }
  find(predicate: (node: PanelNode) => boolean): PanelNode | undefined {
    if (predicate(this)) return this;
    for (const child of this.children) {
      const match = child.find(predicate);
      if (match) return match;
    }
  }
}

test('selected native force preserves its world reading when scene highlighting is unavailable', () => {
  const quantity = {name: 'aeroLongitudinalForceN', value: -24, unit: 'N', frame: 'body +X', point: 'lumped CG',
    pointUnavailableReason: '', meaning: 'longitudinal endpoint aero load', unavailableReason: ''} as const;
  const sample: NativeSample = {generation: 3, acceptedStep: 4, status: 'paused', model: 'extended', modelVersion: 'test',
    integrator: 'test', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP', scientificStatus: 'unvalidated', durable: false,
    sides: [{id: 'A', powertrain: 'ev', motion: {}, extended: null, quantities: []},
    {id: 'B', powertrain: 'ev', motion: {}, extended: null, quantities: [quantity], spatial: {
      positionM: [8, 2, 1], quaternionWxyz: [1, 0, 0, 0],
      forces: [{name: quantity.name, pointM: [8, 2, 1], vectorN: [-24, 0, 0]}],
    }}],
  };
  const recorded: NativeRun = {...run, samples: [sample]};
  const selection: (NativePointSelection | null)[] = [];
  const host = new PanelNode('div');
  const documentBefore = Object.getOwnPropertyDescriptor(globalThis, 'document');
  Object.defineProperty(globalThis, 'document', {value: {createElement: (tag: string) => new PanelNode(tag)}, configurable: true});
  try {
    const selectedReading = () => host.find(node => node.dataset.nativeForceName === quantity.name);
    const selectedOption = () => host.querySelector('select[aria-label="选择力或力矩"]');
    const render = (step: number, sceneUnavailableReason?: string) => renderPhysicsPanel(host as unknown as HTMLElement, recorded,
      {schemaVersion: 'fixture', domain: 'Controlled replay fixture', formulas: [], sources: {}}, point => selection.push(point),
      step, [], undefined, sceneUnavailableReason);
    render(4);
    const select = selectedOption();
    const option = 'B:' + quantity.name;
    assert.ok(select?.options.some(candidate => candidate.value === option));
    select.value = option;
    select.change?.();
    const point = selection.at(-1);
    assert.ok(point);
    assert.deepEqual([point.runId, point.generation, point.acceptedStep, point.side, point.point, point.pointM, point.vectorN],
      ['readback', 3, 4, 'B', 'lumped CG', [8, 2, 1], [-24, 0, 0]]);
    assert.match(host.textContent, /-24 N/);
    assert.match(host.textContent, /m\s*\/\s*N/, 'an available native force needs a disclosed m/N arrow scale');
    const reading = selectedReading();
    assert.ok(reading);
    assert.match(reading.textContent, /0\.01 m\/N.*0\.24 m/);
    assert.equal(reading.dataset.highlightPoint, 'lumped CG');
    const raw = reading.find(node => node.tag === 'output');
    assert.ok(raw);

    const notReady = '测试场景尚未通过几何完整性检查';
    render(4, notReady);
    assert.equal(selectedOption()?.value, option);
    assert.equal(selection.at(-1), null);
    const blocked = selectedReading();
    assert.ok(blocked);
    assert.equal(blocked.dataset.highlightPoint, undefined);
    assert.ok(blocked.textContent.includes(notReady));
    assert.doesNotMatch(blocked.textContent, /场景高亮 native 数值参考点/);
    assert.match(blocked.textContent, /native world point \/ m \[8,2,1\].*vector \/ N \[-24,0,0\]/);
    const blockedRaw = blocked.find(node => node.tag === 'output');
    assert.equal(blockedRaw?.textContent, '-24 N');
    assert.deepEqual(blockedRaw?.dataset, raw.dataset);

    render(4);
    assert.equal(selectedOption()?.value, option);
    assert.deepEqual(selection.at(-1), point);
    assert.equal(selectedReading()?.dataset.highlightPoint, 'lumped CG');
    assert.ok(!(selectedReading()?.textContent ?? '').includes(notReady));

    render(5);
    assert.equal(selection.at(-1), null);
    assert.equal(selectedOption()?.options.some(candidate => candidate.value === option), false);
    assert.equal(selectedReading(), undefined);
  } finally {
    if (documentBefore) Object.defineProperty(globalThis, 'document', documentBefore);
    else Reflect.deleteProperty(globalThis, 'document');
  }
});
