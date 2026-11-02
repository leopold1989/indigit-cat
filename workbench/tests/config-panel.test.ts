import test, {after} from 'node:test';
import assert from 'node:assert/strict';
import {readFile, mkdir, mkdtemp, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {ConfigurationDraftState, ConfigurationError, NUMERIC_FIELDS, fieldUnavailable, fromDisplay,
  importConfiguration, parseConfigurationAdmission, parseConfigurationFields, toDisplay, verifyConfiguration} from '../src/ui/config-panel.ts';
import {scenarioEffects, scenarioUnavailable} from '../src/ui/scenario-panel.ts';

const schemaBytes=await readFile(new URL('../contracts/workbench-api-v1.schema.json',import.meta.url));
const fields=parseConfigurationFields(JSON.parse(schemaBytes.toString('utf8')));
const observations:{readonly scenario:string;readonly observed:unknown}[]=[];
const record=(scenario:string,observed:unknown)=>observations.push({scenario,observed});
function unitAdmission(draft:ReturnType<ConfigurationDraftState['draft']>){
  const options=Object.fromEntries(([...NUMERIC_FIELDS,'road'] as const).map(key=>[fields[key].option,String(draft.parameters?.[key]?.value)]));
  options['--powertrain']='combustion';
  return {configured:true,configId:'unit',run:{apiVersion:'workbench-api-v1',kind:'run',identity:{model:'extended',modelVersion:'unit',integrator:'unit',
    configId:'unit',configSha256:'0'.repeat(64),geometrySha256:'0'.repeat(64),backendVersion:'unit',binarySha256:'0'.repeat(64)}},
    inputs:draft,nativeReadback:{model:'extended',modelVersion:'unit',integrator:'unit',sides:[{id:'A',options}],dynamic:null},
    nativeReadbackSha256:'0'.repeat(64),initialSample:{sides:[{id:'A',motion:{roadGrade:0}}]},
    validation:{nativeLaunched:true,simulationJobCreated:false,pid:1,cleanupConfirmed:true,activeAfterCleanup:0},scientificStatus:'unvalidated'};
}
after(async()=>{
  const directory=process.env.TASK14_UNIT_EVIDENCE ?? await mkdtemp(join(tmpdir(),'config-panel-test-'));
  await mkdir(directory,{recursive:true});
  await writeFile(directory+'/observations.json',JSON.stringify({schemaSha256:createHash('sha256').update(schemaBytes).digest('hex'),observations},null,2));
});

for(const [field,input,expected]of [
  ['roadGrade',12,.12],['steerAngleRad',4,4*Math.PI/180],['ambientTemperatureK',30,303.15],
  ['roadTemperatureK',30,303.15],['initialEngineTemperatureK',60,333.15],['initialTireTemperatureK',40,313.15],
  ['tirePressurePa',280,280000],['initialSpeedMps',18,18],['windMps',7,7],
] as const)test(`${field} converts display input to native SI once`,()=>{
  // Given an independently specified Qt display quantity.
  const state=new ConfigurationDraftState(fields);
  // When the user edits the labelled display control.
  state.edit(field,String(input));const draft=state.draft('template','unit-conversion');
  // Then the wire carries SI and explicit provenance, never a second conversion.
  assert.equal(draft.parameters?.[field]?.value,expected);
  assert.equal(draft.parameters?.[field]?.selection,'explicit');
  assert.ok(Math.abs(toDisplay(field,fromDisplay(field,input))-input)<1e-10);
  record(field,{display:input,wire:draft.parameters?.[field]});
});

for(const [preset,expected]of [
  ['acceleration',[.65,0,0,0,0]],['coast',[0,0,0,0,0]],['brake',[0,.7,27.7777777778,0,0]],
  ['turn',[0,0,18,4*Math.PI/180,0]],['crosswind',[.35,0,0,0,12]],
]as const)test(`${preset} applies the exact five Qt effects and preserves independent wind`,()=>{
  // Given independent longitudinal wind and a fresh extended draft.
  const state=new ConfigurationDraftState(fields);state.edit('windMps','7');
  // When the user applies one preset.
  state.preset(preset);const draft=state.draft('template','preset');
  // Then all five exact SI effects are serialized; wind is not fabricated from speed.
  const actual=(['throttle','brake','initialSpeedMps','steerAngleRad','crossWindMps'] as const).map(k=>draft.parameters?.[k]?.value);
  assert.deepEqual(actual,expected);assert.equal(draft.parameters?.windMps?.value,7);
  assert.equal(draft.scenario,preset);assert.equal(scenarioEffects(preset).throttle,expected[0]);record(preset,{actual,wind:7});
});

test('an explicit value equal to default retains a distinct selection',()=>{
  // Given default mass at 1600 kg.
  const state=new ConfigurationDraftState(fields);const initial=state.draft('template','default');
  // When the user enters exactly 1600.
  state.edit('massKg','1600');const explicit=state.draft('template','explicit');
  // Then values agree while intent stays different.
  assert.equal(initial.parameters?.massKg?.selection,'default');assert.equal(explicit.parameters?.massKg?.selection,'explicit');
  assert.equal(explicit.parameters?.massKg?.value,initial.parameters?.massKg?.value);record('equal-default',{initial:initial.parameters?.massKg,explicit:explicit.parameters?.massKg});
});

for(const raw of ['', 'NaN', 'Infinity', '-Infinity', '299', '5001'])test(`mass rejects ${JSON.stringify(raw)} without a serialized fallback`,()=>{
  // Given an invalid external numeric edit.
  const state=new ConfigurationDraftState(fields);state.edit('massKg',raw);
  // When the component attempts to construct a request.
  // Then the exact field is rejected before transport.
  assert.throws(()=>state.draft('template','invalid'),(e:unknown)=>e instanceof ConfigurationError&&e.field==='massKg');record('invalid-mass-'+raw,{rejected:true});
});

test('environment temperature updates the derived road temperature once',()=>{
  // Given the shared Qt environment/road control.
  const state=new ConfigurationDraftState(fields);
  // When it is edited to -10 Celsius.
  state.edit('ambientTemperatureK','-10');const p=state.draft('template','temperature').parameters;
  // Then both native quantities are equal SI inputs with explicit intent.
  assert.equal(p?.ambientTemperatureK?.value,263.15);assert.deepEqual(p?.roadTemperatureK,p?.ambientTemperatureK);record('temperature',p?.ambientTemperatureK);
});

for(const model of ['legacy','extended']as const)for(const powertrain of ['electric','combustion']as const)test(`${model}/${powertrain} serializes only supported fields`,()=>{
  // Given a model/power selection.
  const state=new ConfigurationDraftState(fields);state.model=model;state.powertrain=powertrain;
  // When the complete request is constructed.
  const draft=state.draft('template','availability');
  // Then unavailable fields are explicit null with a concrete visible reason.
  assert.equal(draft.parameters?.initialEngineTemperatureK===null,model==='legacy'||powertrain==='electric');
  assert.equal(draft.parameters?.road===null,model==='legacy');
  assert.ok(model==='extended'&&powertrain==='combustion'||fieldUnavailable(fields,'initialEngineTemperatureK',model,powertrain));
  assert.equal(Object.keys(draft.parameters??{}).length,20);record(model+'/'+powertrain,draft.parameters);
});

for(const field of ['steerAngleRad','crossWindMps']as const)test(`nonzero grade rejects ${field}`,()=>{
  // Given grade and a lateral input in the same extended draft.
  const state=new ConfigurationDraftState(fields);state.edit('roadGrade','10');state.edit(field,'1');
  // When the draft is submitted for construction.
  // Then the grade control is the actionable validation target.
  assert.throws(()=>state.draft('template','grade'),(e:unknown)=>e instanceof ConfigurationError&&e.field==='roadGrade');record('grade/'+field,{rejected:true});
});

test('unsupported presets do not quietly become a different physical scenario',()=>{
  // Given legacy and dynamic model limits.
  const state=new ConfigurationDraftState(fields);state.model='legacy';
  // When a turn preset is requested.
  // Then it rejects without changing the draft.
  assert.throws(()=>state.preset('turn'),ConfigurationError);assert.equal(state.scenario,'custom');
  assert.ok(scenarioUnavailable('dynamic','acceleration'));record('unsupported-preset',{model:state.model,scenario:state.scenario});
});

test('same-physics A/B duplicates one drag input and explicit experiment preserves distinct A/B',()=>{
  // Given same-physics display mode and a distinct parameter experiment.
  const same=new ConfigurationDraftState(fields);same.pair='same';same.edit('dragAreaM2','.8');
  const experiment=new ConfigurationDraftState(fields);experiment.pair='experiment';experiment.pairA='.4';experiment.pairB='.9';
  // When both drafts are constructed.
  const a=same.draft('template','same'),b=experiment.draft('template','experiment');
  // Then color-only mode has identical physics and the experiment is explicit.
  assert.equal(a.paired?.dragAreaAM2.value,.8);assert.equal(a.paired?.dragAreaBM2.value,.8);
  assert.equal(b.paired?.dragAreaAM2.value,.4);assert.equal(b.paired?.dragAreaBM2.value,.9);record('pairs',{same:a.paired,experiment:b.paired});
});

test('complete dynamic import retains original whitespace, source metadata, and raw hash',async()=>{
  // Given the repository complete schema1 file with extra legal whitespace.
  const raw=Buffer.concat([await readFile(new URL('../../tests/data/dynamic-d1.json',import.meta.url)),Buffer.from('\n  ')]);
  // When the exact bytes are imported.
  const imported=await importConfiguration('source.json',raw);
  // Then base64 recovers every byte and hash identifies those bytes, not JSON reserialization.
  assert.deepEqual(Buffer.from(imported.chunks.join(''),'base64'),raw);
  assert.equal(imported.rawSha256,createHash('sha256').update(raw).digest('hex'));
  assert.ok(imported.chunks.every(c=>c.length<=4096));assert.deepEqual(imported.configuration,JSON.parse(raw.toString('utf8')));
  record('dynamic-bytes',{sha256:imported.rawSha256,bytes:raw.length,chunks:imported.chunks.length});
});

test('dynamic model refuses electric power rather than relabelling it',()=>{
  // Given explicit electric selection.
  const state=new ConfigurationDraftState(fields);state.model='dynamic';state.powertrain='electric';
  // When the request is constructed.
  // Then no unsupported dynamic/EV request is emitted.
  assert.throws(()=>state.draft('template','dynamic-ev'),(e:unknown)=>e instanceof ConfigurationError&&e.field==='powertrain');record('dynamic-ev',{rejected:true});
});

for(const bytes of [new Uint8Array(),new Uint8Array(65537),new TextEncoder().encode('{"schema":"unknown"}')])test(`dynamic import rejects invalid size/schema (${bytes.length} bytes)`,async()=>{
  // Given an invalid external file.
  // When imported at the file boundary.
  // Then it fails before any native call.
  await assert.rejects(()=>importConfiguration('invalid.json',bytes),ConfigurationError);record('invalid-file-'+bytes.length,{rejected:true});
});

test('wrong native consumed mass is rejected even if request echo is correct',async()=>{
  // Given a deliberately inconsistent unit fixture; it is not native admission evidence.
  const state=new ConfigurationDraftState(fields);state.edit('durationS','.006');const draft=state.draft('template','unit-readback');
  const raw=unitAdmission(draft);raw.nativeReadback.sides[0].options['--mass-kg']='1700';
  // When native consumption is compared to the draft, not its echo.
  // Then a different mass cannot be admitted as matching.
  await assert.rejects(()=>verifyConfiguration(draft,parseConfigurationAdmission(raw),fields),(e:unknown)=>e instanceof ConfigurationError&&e.field==='massKg');record('native-mismatch',{rejected:true});
});

test('omitted native zero-grade option requires its actual initial sample',async()=>{
  // Given the documented native omission and an explicit native initial sample.
  const draft=new ConfigurationDraftState(fields).draft('template','zero-grade'),raw=unitAdmission(draft);
  delete raw.nativeReadback.sides[0].options['--road-grade'];
  // When readback is compared.
  await verifyConfiguration(draft,parseConfigurationAdmission(raw),fields);
  // Then the actual native sample is accepted without filling a missing option.
  record('omitted-zero-grade',{observedSample:raw.initialSample.sides[0].motion.roadGrade,optionAbsent:true});
});
test('omitted grade with a mismatching sample is rejected',async()=>{
  // Given a zero-grade draft and a distinct native sample.
  const draft=new ConfigurationDraftState(fields).draft('template','wrong-grade'),raw=unitAdmission(draft);
  delete raw.nativeReadback.sides[0].options['--road-grade'];raw.initialSample.sides[0].motion.roadGrade=.1;
  // When consumption is compared.
  // Then the component cannot replace the wrong native sample with default zero.
  await assert.rejects(()=>verifyConfiguration(draft,parseConfigurationAdmission(raw),fields),ConfigurationError);record('mismatched-grade-sample',{rejected:true});
});
test('omitted grade without a native sample cannot be inferred',async()=>{
  // Given no option and no native sample.
  const draft=new ConfigurationDraftState(fields).draft('template','missing-grade'),raw=unitAdmission(draft);
  delete raw.nativeReadback.sides[0].options['--road-grade'];raw.initialSample.sides=[];
  // When consumption is compared.
  // Then a missing observation rejects instead of becoming a physical value.
  await assert.rejects(()=>verifyConfiguration(draft,parseConfigurationAdmission(raw),fields));record('missing-grade-sample',{rejected:true});
});

test('missing authoritative field units refuse schema initialization',()=>{
  // Given an incompatible service schema.
  const raw=JSON.parse(schemaBytes.toString('utf8'));delete raw['x-configurationFields'].massKg.unit;
  // When it crosses the UI schema boundary.
  // Then the panel cannot silently choose a unit.
  assert.throws(()=>parseConfigurationFields(raw),ConfigurationError);record('missing-unit',{rejected:true});
});

test('all numeric controls use finite published bounds and supported SI units',()=>{
  // Given current published schema fields.
  // When each control reads its authority.
  const bounds=NUMERIC_FIELDS.map(k=>({field:k,min:fields[k].minimum,max:fields[k].maximum,unit:fields[k].unit}));
  // Then each generated numeric control has a bounded editable domain.
  assert.equal(bounds.length,19);assert.ok(bounds.every(b=>Number.isFinite(b.min)&&Number.isFinite(b.max)&&Number(b.min)<Number(b.max)));record('all-bounds',bounds);
});

test('reset restores schema defaults and draft provenance while retaining model and powertrain',async()=>{
  // Given alternate authoritative defaults and a fully edited draft.
  const schema=JSON.parse(schemaBytes.toString('utf8'));
  schema['x-configurationFields'].road.default='wet';schema['x-configurationFields'].massKg.default=1750;
  const alternate=parseConfigurationFields(schema),state=new ConfigurationDraftState(alternate);
  const initialRoad=state.road;
  state.model='legacy';state.powertrain='electric';state.edit('massKg','1900');state.edit('ambientTemperatureK','40');
  state.preset('brake');state.road='dry';state.roadSelection='explicit';state.pair='experiment';
  state.pairA='.4';state.pairB='.9';state.reference='changed';
  state.imported=await importConfiguration('source.json',await readFile(new URL('../../tests/data/dynamic-d1.json',import.meta.url)));
  // When all draft inputs are reset.
  state.reset();
  // Then published defaults, initial pair inputs and source are restored without changing model/power.
  const observed={initialRoad,road:state.road,roadSelection:state.roadSelection,scenario:state.scenario,
    pair:state.pair,pairA:state.pairA,pairB:state.pairB,reference:state.reference,imported:state.imported,
    model:state.model,powertrain:state.powertrain,values:state.values,source:state.draft('template','reset').sources[0]};
  record('reset-alternate-schema',observed);
  assert.deepEqual(observed,{initialRoad:'wet',road:'wet',roadSelection:'default',scenario:'custom',
    pair:'single',pairA:'.65',pairB:'.65',reference:'用户演示输入；assumed，未标定，非厂家数据',imported:null,
    model:'legacy',powertrain:'electric',
    values:Object.fromEntries(NUMERIC_FIELDS.map(key=>[key,{value:alternate[key].default,selection:'default'}])),
    source:{sourceId:'configuration-input',provenance:'assumed',reference:'用户演示输入；assumed，未标定，非厂家数据',sha256:null}});
});


test('switching a nonzero-grade draft to dynamic refuses silent grade omission',async()=>{
  const state=new ConfigurationDraftState(fields);state.edit('roadGrade','5');state.model='dynamic';
  state.imported=await importConfiguration('dynamic.json',await readFile(new URL('../../tests/data/dynamic-d1.json',import.meta.url)));
  assert.throws(()=>state.draft('template','dynamic-grade'),(error:unknown)=>error instanceof ConfigurationError&&error.field==='roadGrade');
  record('dynamic-grade-switch',{grade:.05,rejected:true});
});
