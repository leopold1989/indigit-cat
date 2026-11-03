import test from 'node:test';
import assert from 'node:assert/strict';
import {QT_ROWS,observeQtRow} from '../src/ui/physics-panel.ts';
import type {NativeRun} from '../src/native-client.ts';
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
