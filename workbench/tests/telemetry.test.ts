import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {chartPoints, displayValue, nativeValue, reading} from '../src/ui/telemetry.ts';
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
  const expected=parity.rows.filter((r:{domain:string})=>r.domain==='explanation').map((r:{id:string})=>r.id).sort();
  // Then no row is missing or duplicated; configuration rows remain explicitly blocked.
  assert.equal(expected.length,157);assert.deepEqual(QT_ROWS.map(r=>r.id).sort(),expected);assert.equal(new Set(QT_ROWS.map(r=>r.id)).size,157);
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
