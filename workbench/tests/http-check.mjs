// Run against an already started local server; does not open or drive a browser.
// node tests/http-check.mjs http://127.0.0.1:4173 <optional-evidence-directory>
import assert from 'node:assert/strict';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import path from 'node:path';
import http from 'node:http';
import {defaultConfig, simulate} from '../dist/model.js';
import {canonical, getPayload, hash, makeEnvelope, toCsv} from '../dist/records.js';

const base = process.argv[2] ?? 'http://127.0.0.1:4173';
const output = process.argv[3] && path.resolve(process.argv[3]);
assert.ok(['127.0.0.1', 'localhost'].includes(new URL(base).hostname), 'local service only');
const results = [];
async function check(name, work) {
  const start = performance.now();
  const detail = await work();
  results.push({name, status:'passed', elapsedMs:performance.now()-start, detail});
  process.stderr.write(`PASS ${name}\n`);
}
async function request(route, init={}) {
  return fetch(base+route, {...init, signal:AbortSignal.timeout(70000)});
}
async function validate(envelope) {
  const response=await request('/api/validate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(envelope)});
  assert.equal(response.status,200);
  return response.json();
}
const c=defaultConfig();
const samples=simulate(c);
const envelope=await makeEnvelope(c,samples,'http-default-20261030','completed');
const last=samples.at(-1);
let health;
await check('health and exact runtime',async()=>{
  const r=await request('/api/health');assert.equal(r.status,200);health=await r.json();
  assert.equal(health.status,'ok');assert.equal(health.python,'Python 3.12.6');
  assert.equal(health.model,'generic-awd-1.0.0');assert.match(health.cfd,/not-integrated/);return health;
});
await check('real compiled application assets',async()=>{
  for(const route of ['/', '/style.css','/dist/main.js','/dist/solver-worker.js','/dist/renderer.js','/node_modules/three/build/three.module.js']){
    const r=await request(route);assert.equal(r.status,200,route);assert.ok((await r.text()).length>20);
  }
  assert.equal((await request('/reference.py')).status,404);
  assert.equal((await request('/dist/missing.js')).status,404);
  assert.equal((await request('/',{method:'POST'})).status,405);
  return {served:6, nonpublicSource:404, missing:404, unsupportedMethod:405};
});
await check('default 30 s complete paired record accepted by HTTP Python replay',async()=>{
  const v=await validate(envelope);assert.equal(v.status,'accepted');assert.ok(v.checks.every(x=>x.passed));
  return {pairs:samples.length,finalSpeedA:last.A.v,finalSpeedB:last.B.v,deltaBMinusAKmh:(last.B.v-last.A.v)*3.6,configHash:getPayload(envelope).configHash,sha256:envelope.sha256,maxReferenceError:v.maxReferenceError,checks:v.checks};
});
await check('serialized JSON export/reload and CSV preserve record data',async()=>{
  let read=JSON.parse(JSON.stringify({...envelope,review:{status:'accepted',checks:[]}}));
  if(output){await mkdir(output,{recursive:true});const p=path.join(output,'default.workbench.json');await writeFile(p,JSON.stringify(read,null,2));read=JSON.parse(await readFile(p,'utf8'));}
  const v=await validate(read);assert.equal(v.status,'accepted');assert.deepEqual(getPayload(read),getPayload(envelope));
  const csv=toCsv(getPayload(read));assert.equal(csv.trim().split('\n').length,2+2*samples.length);assert.match(csv,/v\[m\/s\]/);
  if(output)await writeFile(path.join(output,'default.samples.csv'),csv);
  return {validation:v.status,pairs:samples.length,csvDataRows:2*samples.length,scope:'filesystem serialization and HTTP reload; browser download/file-picker not covered'};
});
await check('120 s half-step energy roundoff regression through HTTP',async()=>{
  const long=defaultConfig();long.duration=120;long.dt=.005;
  const e=await makeEnvelope(long,simulate(long),'http-long-energy-20261030','completed');
  const v=await validate(e);assert.equal(v.status,'accepted');
  return {status:v.status,pairs:2401,dt:.005,maxReferenceError:v.maxReferenceError};
});
await check('cancelled prefix remains quarantined',async()=>{
  const partial=await makeEnvelope(c,samples.slice(0,8),'http-cancel-20261030','cancelled');
  const v=await validate(partial);assert.equal(v.status,'quarantined');return {status:v.status,pairs:8};
});
await check('bad hash cannot inherit an accepted historic review',async()=>{
  const v=await validate({...envelope,sha256:'0'.repeat(64),review:{status:'accepted',checks:[]}});assert.equal(v.status,'rejected');return v;
});
for(const [name,mutate] of [
  ['resigned displacement jump rejected by independent dynamics',p=>{p.samples[7].A.x+=12;}],
  ['duplicate timestamp rejected',p=>{p.samples[7].A.t=p.samples[6].A.t;}],
  ['old model identity rejected',p=>{p.model='legacy-cpp';}]
])await check(name,async()=>{
  const p=getPayload(envelope);mutate(p);const payloadJson=canonical(p);
  const v=await validate({...envelope,payloadJson,sha256:await hash(payloadJson)});assert.equal(v.status,'rejected');return v;
});
await check('foreign origin blocked before validation',async()=>{
  const r=await request('/api/validate',{method:'POST',headers:{Origin:'https://example.invalid','Content-Type':'application/json'},body:JSON.stringify(envelope)});assert.equal(r.status,403);return {httpStatus:r.status};
});
await check('UTF-8 JSON transport split within Chinese code point',async()=>{
  const short=defaultConfig();short.duration=1;
  const e=await makeEnvelope(short,simulate(short),'http-utf8-20261030','completed');
  e.review={status:'quarantined',checks:[{code:'history',passed:false,detail:'中文旧审查不授予接受'}]};
  const bytes=Buffer.from(JSON.stringify(e),'utf8'), split=bytes.indexOf(Buffer.from('中文'))+1;
  assert.ok(split>1);
  const response=await new Promise((resolve,reject)=>{
    const req=http.request(base+'/api/validate',{method:'POST',headers:{'Content-Type':'application/json'},timeout:70000},res=>{
      const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString('utf8')}));
    });
    req.on('error',reject);req.on('timeout',()=>req.destroy(new Error('HTTP check timed out')));
    req.write(bytes.subarray(0,split));setTimeout(()=>req.end(bytes.subarray(split)),25);
  });
  assert.equal(response.status,200);const v=JSON.parse(response.body);assert.equal(v.status,'accepted');return {status:v.status,splitInsideUtf8:true};
});
const report={executedAt:new Date().toISOString(),base,node:process.version,health,scope:'HTTP and filesystem integration; no browser interactions',passed:results.length,results};
if(output)await writeFile(path.join(output,'http-check.json'),JSON.stringify(report,null,2)+'\n');
console.log(JSON.stringify(report,null,2));
