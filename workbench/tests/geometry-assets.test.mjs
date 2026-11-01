import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {mkdir,readFile,writeFile,copyFile,truncate,unlink,symlink} from 'node:fs/promises';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import {geometryFiles,geometryPrefix} from '../geometry-assets.mjs';

export const root=fileURLToPath(new URL('../../',import.meta.url));
export const evidence=process.env.GEOMETRY_ASSET_EVIDENCE??path.join(root,'.omo/evidence/geometry-assets');
export const sha=raw=>createHash('sha256').update(raw).digest('hex');
export const json=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');
export async function directory(label){const out=path.join(evidence,label+'-'+randomUUID());await mkdir(out,{recursive:true});return out;}
export async function launch(out,config={},serverPath=path.join(root,'workbench/server.mjs')){
  const argv=[process.execPath,serverPath],env={...process.env,PORT:'0',WORKBENCH_PYTHON:'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe',WORKBENCH_CONTROL_STDIN:'1'};
  for(const key of ['WORKBENCH_GEOMETRY_ADMISSION','WORKBENCH_GEOMETRY_ADMISSION_SHA256','WORKBENCH_SERVICE_SESSION','WORKBENCH_PROXY_SESSION'])delete env[key];
  Object.assign(env,config);
  const child=spawn(argv[0],argv.slice(1),{cwd:root,env,windowsHide:true,stdio:['pipe','pipe','pipe']});
  let stdout='',stderr='';child.stdout.on('data',b=>stdout+=b);child.stderr.on('data',b=>stderr+=b);
  const birth=spawnSync('rtk',['powershell.exe','-NoProfile','-Command',`[Diagnostics.Process]::GetProcessById(${child.pid}).StartTime.ToUniversalTime().ToString('o')`],{cwd:root,windowsHide:true,encoding:'utf8'});
  const lines=createInterface({input:child.stdout});let ready;
  try{ready=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),once(child,'exit').then(([code])=>{throw Error('production server exit '+code+': '+stderr)}),new Promise((_,reject)=>{const timer=setTimeout(()=>reject(Error('server readiness deadline')),15000);timer.unref()})]);}
  catch(error){if(child.exitCode===null){child.kill();await once(child,'exit');}await json(path.join(out,'startup-failed.json'),{argv,cwd:root,pid:child.pid,birth,stdout,stderr,error:error.message});throw error;}
  await json(path.join(out,'server.command.json'),{argv,cwd:root,pid:child.pid,birthUtc:birth.stdout.trim(),birthExitCode:birth.status,ready,configuredAdmission:config.WORKBENCH_GEOMETRY_ADMISSION??null});
  let sequence=0;const requests=[];
  return {child,ready,requests,async request(url,expected,{method='GET',headers={}}={}){
    const response=await new Promise((resolve,reject)=>{const req=http.request({hostname:'127.0.0.1',port:new URL(ready.url).port,path:url,method,headers},res=>{const parts=[];res.on('data',b=>parts.push(b));res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,raw:Buffer.concat(parts)}))});req.on('error',reject);req.end()});
    const artifact=path.join(out,`http-${++sequence}.body`);await writeFile(artifact,response.raw);
    requests.push({method,url,status:response.status,expected,passed:response.status===expected,headers:response.headers,bytes:response.raw.length,sha256:sha(response.raw),artifact});
    await json(path.join(out,'http.json'),requests);assert.equal(response.status,expected,url+': '+response.raw.toString().slice(0,250));return response;
  },async close(){
    const exited=once(child,'exit');child.stdin.end('shutdown\n');
    const [exitCode]=await Promise.race([exited,new Promise((_,reject)=>{const timer=setTimeout(()=>{child.kill();reject(Error('owned server cleanup deadline'))},12000);timer.unref()})]);
    const port=Number(new URL(ready.url).port),portClosed=await new Promise(resolve=>{const socket=net.connect(port,'127.0.0.1');socket.on('connect',()=>{socket.destroy();resolve(false)});socket.on('error',()=>resolve(true))});
    const sessionRemoved=!config.WORKBENCH_PROXY_SESSION||await readFile(config.WORKBENCH_PROXY_SESSION).then(()=>false,e=>e.code==='ENOENT');
    await writeFile(path.join(out,'server.stdout'),stdout);await writeFile(path.join(out,'server.stderr'),stderr);
    await json(path.join(out,'cleanup.json'),{pid:child.pid,birthUtc:birth.stdout.trim(),exitCode,port,portClosed,sessionRemoved,foreignProcessKills:0});
    assert.equal(exitCode,0);assert.equal(portClosed,true);assert.equal(sessionRemoved,true);assert.equal(birth.status,0);assert.match(birth.stdout.trim(),/^2026-/);
  }};
}

const direct=process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href;
if(direct){
test('unconfigured production route refuses native files and preserves static/API guards',async t=>{
  const out=await directory('default-boundaries'),server=await launch(out);t.after(()=>server.close());
  for(const name of ['bootstrap.json',...geometryFiles])await server.request(geometryPrefix+name,503);
  const catalog=await server.request('/contracts/physics-catalog-v1.json',200);
  assert.equal(sha(catalog.raw),sha(await readFile(path.join(root,'workbench/contracts/physics-catalog-v1.json'))));
  assert.match(catalog.headers['content-type'],/^application\/json/);assert.equal(catalog.headers['cache-control'],'no-store');assert.equal(catalog.headers['x-content-type-options'],'nosniff');
  for(const url of ['/contracts/unknown.json','/contracts/physics-catalog-v1.json?path=private','/contracts/physics-catalog-v1.json?','/contracts/physics-catalog-v1.json#','/assets/native-geometry/manifest.json','/assets/native-geometry/export-manifest.json','/assets/native-geometry/nested/vertices.f64le','/assets/native-geometry/private.exe'])await server.request(url,404);
  for(const url of ['/assets/native-geometry/../server.mjs','/assets/native-geometry/%76ertices.f64le','/assets/native-geometry/vertices.f64le?root=private','/assets/native-geometry/vertices.f64le?','/assets/native-geometry/vertices.f64le#private','/assets/native-geometry/vertices.f64le#'])await server.request(url,403);
  await server.request(geometryPrefix+'bootstrap.json',403,{headers:{Origin:'http://evil.invalid'}});
  await server.request(geometryPrefix+'bootstrap.json',403,{headers:{Host:'evil.invalid'}});
  for(const method of ['POST','HEAD','DELETE'])await server.request(geometryPrefix+'bootstrap.json',405,{method});
  await server.request('/api/v1/runs',401);
  await server.request('/api/v1/runs',503,{headers:{Authorization:'Bearer '+JSON.parse((await server.request('/api/v1/session',200)).raw).token}});
});

test('invalid local descriptors never publish a bootstrap or leak local paths',async()=>{
  const out=await directory('default-admission'),descriptor=path.join(out,'descriptor.json');
  for(const [label,raw,pin] of [['bad-pin',Buffer.from('{}'),'0'.repeat(64)],['invalid-schema',Buffer.from('{"schema":"unadmitted"}'),null],['oversized',Buffer.alloc(65537,32),null],['malformed',Buffer.from('{'),null]]){
    const caseOut=path.join(out,label);await mkdir(caseOut);await writeFile(descriptor,raw);
    const server=await launch(caseOut,{WORKBENCH_GEOMETRY_ADMISSION:descriptor,WORKBENCH_GEOMETRY_ADMISSION_SHA256:pin??sha(raw)});
    try{const result=await server.request(geometryPrefix+'bootstrap.json',503);assert.equal(JSON.parse(result.raw).error,'Native geometry admission refused');assert.equal(result.raw.includes(Buffer.from(out)),false);}
    finally{await server.close();}
  }
});

if(process.env.GEOMETRY_ASSET_LAUNCH_CONFIG){
test('explicit native admission ships all seven exact raw native files through production HTTP',async t=>{
  const config=JSON.parse(await readFile(process.env.GEOMETRY_ASSET_LAUNCH_CONFIG)),descriptor=JSON.parse(await readFile(config.WORKBENCH_GEOMETRY_ADMISSION));
  const out=await directory('native-http');config.WORKBENCH_PROXY_SESSION=path.join(out,'session.json');
  const server=await launch(out,config);t.after(()=>server.close());
  const bootstrap=await server.request(geometryPrefix+'bootstrap.json',200),b=JSON.parse(bootstrap.raw);
  assert.deepEqual(b.trust,descriptor.trust);assert.deepEqual(b.mechanism.trust,descriptor.mechanismTrust);
  assert.equal(b.nativePackageHash,descriptor.trust.packageHash);assert.notEqual(b.nativePackageHash,b.outerExportPackageHash);
  assert.equal(b.producer.buildScope,'NATIVE');assert.equal(b.scientificValidation,'unvalidated');assert.equal(b.solverReady,false);assert.equal(b.mapEligible,false);
  assert.equal(bootstrap.raw.includes(Buffer.from(descriptor.assetRoot)),false);assert.equal(bootstrap.raw.includes(Buffer.from('C:\\')),false);
  for(const f of descriptor.files){const response=await server.request(geometryPrefix+f.name,200);assert.deepEqual(response.raw,await readFile(path.join(descriptor.assetRoot,f.name)));assert.equal(response.raw.length,f.bytes);assert.equal(sha(response.raw),f.sha256);assert.equal(response.headers['cache-control'],'no-store');assert.equal(response.headers['x-content-type-options'],'nosniff');assert.match(response.headers['content-type'],f.name.endsWith('.json')?/^application\/json/:/^application\/octet-stream/);}
  await server.request('/api/v1/runs',401);
  const f=descriptor.files.find(f=>f.name==='vertices.f64le'),original=await readFile(path.join(descriptor.assetRoot,f.name));
  const changed=Buffer.from(original);changed[8]^=1;
  try{await writeFile(path.join(descriptor.assetRoot,f.name),changed);const cached=await server.request(geometryPrefix+f.name,200);assert.deepEqual(cached.raw,original);await json(path.join(out,'immutable-cache.json'),{changedDiskSha256:sha(changed),servedSha256:sha(cached.raw),admittedSha256:f.sha256,wrongBytesPresented:false});}
  finally{await writeFile(path.join(descriptor.assetRoot,f.name),original);}
});

test('actual native admission rejects changed/missing/oversized/escaped assets and false producer identity',async()=>{
  const originalConfig=JSON.parse(await readFile(process.env.GEOMETRY_ASSET_LAUNCH_CONFIG)),original=JSON.parse(await readFile(originalConfig.WORKBENCH_GEOMETRY_ADMISSION));
  const out=await directory('native-rejections');
  for(const scenario of ['trusted-hash','changed-before-start','missing','oversized','escape-junction','producer-receipt','native-vs-outer','unlisted-file','aggregate-bound','unknown-asset']){
    const caseOut=path.join(out,scenario),assetRoot=path.join(caseOut,'assets');await mkdir(assetRoot,{recursive:true});
    const d=structuredClone(original);d.assetRoot=assetRoot;
    for(const f of d.files)await copyFile(path.join(original.assetRoot,f.name),path.join(assetRoot,f.name));
    const target=path.join(assetRoot,'vertices.f64le');
    if(scenario==='trusted-hash')d.files.find(f=>f.name==='vertices.f64le').sha256='0'.repeat(64);
    if(scenario==='changed-before-start'){const raw=await readFile(target);raw[8]^=1;await writeFile(target,raw);}
    if(scenario==='missing')await unlink(target);
    if(scenario==='oversized')await truncate(target,16777217);
    if(scenario==='escape-junction'){await unlink(target);const outside=path.join(caseOut,'outside');await mkdir(outside);await symlink(outside,target,process.platform==='win32'?'junction':'dir');}
    if(scenario==='producer-receipt')d.producer.sourceFingerprint='0'.repeat(64);
    if(scenario==='native-vs-outer')d.trust.packageHash=d.outerExportPackageHash;
    if(scenario==='unlisted-file')d.files.push({name:'private.txt',bytes:1,sha256:'0'.repeat(64)});
    if(scenario==='aggregate-bound'){for(const f of d.files)if(!f.name.endsWith('.json'))f.bytes=16777216;d.files[0].bytes=262144;}
    if(scenario==='unknown-asset')d.files[0].name='unadmitted.canonical.json';
    const descriptorPath=path.join(caseOut,'descriptor.json');await json(descriptorPath,d);
    const server=await launch(caseOut,{WORKBENCH_GEOMETRY_ADMISSION:descriptorPath,WORKBENCH_GEOMETRY_ADMISSION_SHA256:sha(await readFile(descriptorPath))});
    try{await server.request(geometryPrefix+'bootstrap.json',503);await server.request(geometryPrefix+'vertices.f64le',503);await server.request(geometryPrefix+'private.txt',404);}
    finally{await server.close();}
  }
});
}
}
