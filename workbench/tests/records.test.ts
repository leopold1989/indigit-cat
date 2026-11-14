import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {defaultConfig,simulate} from '../src/model.ts';
import {canonical,getPayload,hash,inspectEnvelope,makeEnvelope,toCsv} from '../src/records.ts';
import type {Envelope,Payload} from '../src/records.ts';
async function fixture(){const c=defaultConfig();c.duration=1;return makeEnvelope(c,simulate(c),'test-run-00000001','completed');}
async function mutate(change:(p:Payload)=>void){const env=await fixture(),p=getPayload(env);change(p);env.payloadJson=canonical(p);env.sha256=await hash(env.payloadJson);return env;}
function reference(env:Envelope){const result=spawnSync(process.env.WORKBENCH_PYTHON??(process.platform==='win32'?'python':'python3'),['reference.py'],{input:JSON.stringify(env),encoding:'utf8',cwd:new URL('..',import.meta.url),windowsHide:true});assert.equal(result.status,0,result.stderr);return JSON.parse(result.stdout);}
test('complete JSON roundtrip preserves every value, identity and CSV rows',async()=>{const env=await fixture(),read=JSON.parse(JSON.stringify(env)),result=await inspectEnvelope(read);assert.equal(result.verdict.status,'accepted');assert.deepEqual(result.payload,getPayload(env));assert.equal(reference(read).status,'accepted');const csv=toCsv(result.payload!);assert.equal(csv.trim().split('\n').length,2+result.payload!.samples.length*2);assert.ok(csv.includes('v[m/s]'));});
test('cancelled prefix is quarantined in both implementations',async()=>{const c=defaultConfig();c.duration=1;const env=await makeEnvelope(c,simulate(c).slice(0,8),'cancel-run-0000001','cancelled');assert.equal((await inspectEnvelope(env)).verdict.status,'quarantined');assert.equal(reference(env).status,'quarantined');});
test('bad digest is rejected; historical review cannot grant acceptance',async()=>{const env=await fixture();env.sha256='0'.repeat(64);env.review={status:'accepted',checks:[]};assert.equal((await inspectEnvelope(env)).verdict.status,'rejected');assert.equal(reference(env).status,'rejected');});
test('missing, null, repeated time, units, old model, config and sample count rejected',async()=>{
  const mutations:[string,(p:any)=>void][]=[['missing',p=>delete p.samples[1].A.v],['null',p=>p.samples[1].A.v=null],['time',p=>p.samples[1].A.t=0],['units',p=>p.units.v='km/h'],['model',p=>p.model='legacy'],['config',p=>p.config.A.mass=1600],['sample-count',p=>p.samples.pop()],['empty',p=>p.samples=[]],['extra',p=>p.unexpected=1]];
  for(const [name,change]of mutations){const env=await mutate(change);assert.equal((await inspectEnvelope(env)).verdict.status,'rejected',name);assert.equal(reference(env).status,'rejected',name);}
});
test('re-signed x jump passes fast identities but independent dynamics rejects it',async()=>{const env=await mutate(p=>p.samples[7]!.A.x+=12);assert.equal((await inspectEnvelope(env)).verdict.status,'accepted','fast-check scope only');const verdict=reference(env);assert.equal(verdict.status,'rejected');assert.ok(verdict.checks.some((c:{passed:boolean})=>!c.passed));});
test('configuration canonical hash stable across object property insertion order',async()=>{const c=defaultConfig();assert.equal(await hash(canonical(c)),await hash(canonical(Object.fromEntries(Object.entries(c).reverse()))));});
test('non-finite values cannot be serialized and imported nonstandard NaN fails',async()=>{assert.throws(()=>canonical({v:NaN}));assert.throws(()=>canonical({v:Infinity}));const env=await fixture();env.payloadJson=env.payloadJson.replace('"acceleration":','"acceleration":NaN,"bad":');env.sha256=await hash(env.payloadJson);assert.equal((await inspectEnvelope(env)).verdict.status,'rejected');assert.equal(reference(env).status,'rejected');});
test('120 s half-step replay accepts roundoff in near-zero energy residual but rejects corruption',async()=>{
  const c=defaultConfig();c.duration=120;c.dt=.005;
  const samples=simulate(c),env=await makeEnvelope(c,samples,'long-energy-000001','completed');
  assert.equal((await inspectEnvelope(env)).verdict.status,'accepted');
  const replay=reference(env);assert.equal(replay.status,'accepted',JSON.stringify(replay));
  const partial=await makeEnvelope(c,samples.slice(0,2300),'long-cancel-000001','cancelled');
  assert.equal(reference(partial).status,'quarantined');
  const p=getPayload(env);p.samples[2198]!.A.energyResidual+=1;
  const payloadJson=canonical(p),bad={...env,payloadJson,sha256:await hash(payloadJson)};
  assert.equal((await inspectEnvelope(bad)).verdict.status,'rejected','1 J residual corruption must fail');
  assert.equal(reference(bad).status,'rejected');
});
