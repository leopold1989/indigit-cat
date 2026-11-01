import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,copyFile,truncate,chmod,unlink} from 'node:fs/promises';
import {randomUUID} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import {root,sha,json,launch} from './geometry-assets.test.mjs';
import {displayFiles,displayPrefix} from '../native-display-assets.mjs';

function ownedRoot(name){const value=process.env[name];assert.ok(value&&path.isAbsolute(value),name+' must be an explicit absolute owned output root');return path.normalize(value);}
export const evidence=ownedRoot('DISPLAY_ASSET_EVIDENCE');
export const build=ownedRoot('DISPLAY_ASSET_BUILD');
export async function prepare(label){
  assert.ok(process.env.NATIVE_DISPLAY_PACKAGE,'NATIVE_DISPLAY_PACKAGE must explicitly select the immutable publication');
  assert.match(process.env.NATIVE_DISPLAY_PINS_SHA256??'',/^[a-f0-9]{64}$/,'Externally fixed publication pins SHA256 required');
  const run=label+'-'+randomUUID(),out=path.join(evidence,run),runtime=path.join(build,run,'workbench');await mkdir(out,{recursive:true});await mkdir(path.join(runtime,'dist'),{recursive:true});
  const copies=[];
  for(const name of ['server.mjs','geometry-assets.mjs','native-display-assets.mjs','contracts/physics-catalog-v1.json']){const source=path.join(root,'workbench',name),target=path.join(runtime,name);await mkdir(path.dirname(target),{recursive:true});await copyFile(source,target);copies.push({source,target,sha256:sha(await readFile(target))});}
  const compiler=path.join(root,'workbench/node_modules/typescript/bin/tsc'),args=[compiler,'--target','ES2022','--module','ES2022','--moduleResolution','bundler','--lib','ES2022,DOM','--strict','--noUncheckedIndexedAccess','--skipLibCheck','--rewriteRelativeImportExtensions','--noEmitOnError','--rootDir',path.join(root,'workbench/src'),'--outDir',path.join(runtime,'dist'),path.join(root,'workbench/src/records.ts'),path.join(root,'workbench/src/display-loader.ts'),path.join(root,'workbench/src/native-display.ts')];
  const result=spawnSync(process.execPath,args,{cwd:root,windowsHide:true,encoding:'utf8'});await json(path.join(out,'compile.json'),{argv:[process.execPath,...args],cwd:root,status:result.status,stdout:result.stdout,stderr:result.stderr,copies});assert.equal(result.status,0,result.stdout+result.stderr);
  const packageRoot=path.resolve(process.env.NATIVE_DISPLAY_PACKAGE),identityRaw=await readFile(path.join(packageRoot,'identity.json')),qtRaw=await readFile(path.join(packageRoot,'qt-proof/native-start.json')),identity=JSON.parse(identityRaw);
  const pinsRaw=await readFile(path.join(packageRoot,'external-pins.json'));assert.equal(sha(pinsRaw),process.env.NATIVE_DISPLAY_PINS_SHA256,'fixed external publication pins');const pins=JSON.parse(pinsRaw);
  const geometryConfig=JSON.parse(await readFile(path.join(root,'.omo/evidence/three-qt-full/resume-20261101T051725Z/task-16-asset-delivery/launch-config.json'))),geometry=JSON.parse(await readFile(geometryConfig.WORKBENCH_GEOMETRY_ADMISSION));
  const d={schema:'workbench-native-display-admission-1',assetRoot:packageRoot,body:geometry.trust,identity:{bytes:identityRaw.length,sha256:sha(identityRaw)},qtReceipt:{bytes:qtRaw.length,sha256:sha(qtRaw)},producer:{buildScope:'NATIVE',sourceInputSha256:identity.sourceInputSha256,executableSha256:identity.binaries['vehicle_studio_display_export.exe'].sha256,qtExecutableSha256:identity.binaries['vehicle_desktop.exe'].sha256},sourceFiles:[],files:[]};
  for(const s of identity.sourceSnapshot){const raw=await readFile(path.join(packageRoot,'source',s.path)),expected='freshSha256' in s?s.freshSha256:s.sha256;assert.equal(sha(raw),expected);d.sourceFiles.push({path:s.path,bytes:raw.length,sha256:expected});}
  for(const slot of ['A','B']){const raw=await readFile(path.join(packageRoot,'payload-'+slot,'display.json')),m=JSON.parse(raw);d[slot]={manifestSha256:sha(raw),displayAssetHash:m.displayAssetHash,sourceInputSha256:m.sourceInputSha256};for(const name of ['display.json','display.bin']){const raw=await readFile(path.join(packageRoot,'payload-'+slot,name));d.files.push({name:slot+'/'+name,bytes:raw.length,sha256:sha(raw)});}}
  for(const slot of ['A','B']){assert.equal(d[slot].manifestSha256,pins['manifest'+slot+'Sha256']);assert.equal(d[slot].displayAssetHash,pins['displayAssetHash'+slot]);assert.equal(d[slot].sourceInputSha256,pins.sourceInputSha256);}
  assert.equal(d.producer.executableSha256,pins.producerExecutableSha256);assert.equal(d.producer.qtExecutableSha256,pins.qtExecutableSha256);
  const descriptor=path.join(out,'admission.json');await json(descriptor,d);
  const config={...geometryConfig,WORKBENCH_DISPLAY_ADMISSION:descriptor,WORKBENCH_DISPLAY_ADMISSION_SHA256:sha(await readFile(descriptor))};await json(path.join(out,'launch-config.json'),config);
  await json(path.join(out,'candidate.json'),{packageRoot,externalPinsSha256:sha(pinsRaw),sourceInputSha256:identity.sourceInputSha256,identitySha256:d.identity.sha256,producer:d.producer,files:d.files,developmentPackage:identity.sourceInputSha256.startsWith('f7fb4c'),fullTask16:false,scientificStatus:'UNKNOWN'});
  return {out,runtime,d,config};
}
export async function start(f,config=f.config,out=f.out){await mkdir(out,{recursive:true});return launch(out,{WORKBENCH_DISPLAY_ADMISSION:'',WORKBENCH_DISPLAY_ADMISSION_SHA256:'',...config},path.join(f.runtime,'server.mjs'));}
const direct=process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href;
if(direct){
test('production HTTP serves pinned A/B and binds bootstrap to actual canonical bytes',async t=>{
  const f=await prepare('http-success'),server=await start(f);t.after(()=>server.close());
  const b=JSON.parse((await server.request(displayPrefix+'bootstrap.json',200)).raw),geometry=JSON.parse((await server.request('/assets/native-geometry/bootstrap.json',200)).raw);
  assert.equal(b.schema,'workbench-native-display-1');assert.deepEqual(b.body,geometry.trust);assert.deepEqual(b.producer.sourceInputSha256,f.d.producer.sourceInputSha256);assert.equal(b.producer.buildScope,'NATIVE');assert.equal(b.scientificStatus,'UNKNOWN');assert.equal(b.solverReady,false);assert.equal(b.mapEligible,false);
  for(const slot of ['A','B'])assert.deepEqual(b[slot],{baseUrl:displayPrefix+slot+'/',trust:f.d[slot]});
  for(const spec of f.d.files){const response=await server.request(displayPrefix+spec.name,200),[slot,name]=spec.name.split('/');assert.deepEqual(response.raw,await readFile(path.join(f.d.assetRoot,'payload-'+slot,name)));assert.equal(sha(response.raw),spec.sha256);assert.equal(response.headers['cache-control'],'no-store');assert.equal(response.headers['x-content-type-options'],'nosniff');assert.match(response.headers['content-type'],spec.name.endsWith('.json')?/^application\/json/:/^application\/octet-stream/);}
  for(const name of ['package.canonical.json','scientific.canonical.json','vertices.f64le','triangles.u32le','assembly.canonical.json','appearance.canonical.json'])assert.deepEqual((await server.request('/assets/native-geometry/'+name,200)).raw,await readFile(path.join(f.d.assetRoot,'qt-proof',name)));
  assert.equal(sha((await server.request('/contracts/physics-catalog-v1.json',200)).raw),sha(await readFile(path.join(root,'workbench/contracts/physics-catalog-v1.json'))));
  await server.request('/api/v1/runs',401);const token=JSON.parse((await server.request('/api/v1/session',200)).raw).token;await server.request('/api/v1/runs',503,{headers:{Authorization:'Bearer '+token}});
});
test('production HTTP rejects path/query/host/origin/method selection and absent admission',async t=>{
  const f=await prepare('http-boundaries'),server=await start(f,{WORKBENCH_DISPLAY_ADMISSION:'',WORKBENCH_DISPLAY_ADMISSION_SHA256:''});t.after(()=>server.close());
  for(const name of ['bootstrap.json',...displayFiles])await server.request(displayPrefix+name,503);
  for(const name of ['unknown.json','A/private.exe','C/display.bin','A/nested/display.json'])await server.request(displayPrefix+name,404);
  for(const name of ['A/display.bin?','A/display.bin?path=private','bootstrap.json#','%41/display.bin','A/../display.bin','A%2fdisplay.bin'])await server.request(displayPrefix+name,403);
  await server.request(displayPrefix+'bootstrap.json',403,{headers:{Host:'foreign.invalid'}});await server.request(displayPrefix+'bootstrap.json',403,{headers:{Origin:'http://foreign.invalid'}});
  for(const method of ['POST','HEAD','DELETE'])await server.request(displayPrefix+'bootstrap.json',405,{method});
});
test('production HTTP refuses stale, malformed, tampered, oversized and mismatched admissions',async()=>{
  const f=await prepare('http-rejections');
  for(const scenario of ['hash','malformed','oversized-descriptor','body-mismatch','producer','source','qt-receipt','missing','manifest-cap','binary-cap','negative-cap','unknown-file','duplicate-file','geometry-unconfigured']){
    const out=path.join(f.out,scenario);await mkdir(out,{recursive:true});const descriptor=path.join(out,'admission.json'),d=structuredClone(f.d);let raw;
    if(scenario==='body-mismatch')d.body.packageHash='0'.repeat(64);
    if(scenario==='producer')d.producer.buildScope='ROOT';
    if(scenario==='source')d.producer.sourceInputSha256='0'.repeat(64);
    if(scenario==='qt-receipt')d.qtReceipt.sha256='0'.repeat(64);
    if(scenario==='missing')d.assetRoot=path.join(out,'absent');
    if(scenario==='manifest-cap')d.files[0].bytes=4194305;
    if(scenario==='binary-cap')d.files[1].bytes=16777217;
    if(scenario==='negative-cap')d.files[1].bytes=-1;
    if(scenario==='unknown-file')d.files[0].name='A/private.exe';
    if(scenario==='duplicate-file')d.files[1]=d.files[0];
    raw=scenario==='malformed'?Buffer.from('{'):scenario==='oversized-descriptor'?Buffer.alloc(65537,32):Buffer.from(JSON.stringify(d));await writeFile(descriptor,raw);
    const config={...f.config,WORKBENCH_DISPLAY_ADMISSION:descriptor,WORKBENCH_DISPLAY_ADMISSION_SHA256:scenario==='hash'?'0'.repeat(64):sha(raw)};
    if(scenario==='geometry-unconfigured'){config.WORKBENCH_GEOMETRY_ADMISSION='';config.WORKBENCH_GEOMETRY_ADMISSION_SHA256='';}
    const server=await start(f,config,out);try{for(const name of ['bootstrap.json',...displayFiles]){const response=await server.request(displayPrefix+name,503);assert.equal(response.raw.includes(Buffer.from(f.d.assetRoot)),false);}}finally{await server.close();}
  }
});
test('production cache stays immutable and rejects changed/nonfinite payloads on a fresh launch',async()=>{
  const f=await prepare('http-tamper'),local=path.join(f.out,'package');await mkdir(local,{recursive:true});
  const identity=JSON.parse(await readFile(path.join(f.d.assetRoot,'identity.json')));
  const names=['identity.json','qt-proof/native-start.json',...['vehicle_studio_display_export.exe','vehicle_desktop.exe'].map(n=>'bin/'+n),...identity.sourceSnapshot.map(s=>'source/'+s.path),...['package.canonical.json','scientific.canonical.json','vertices.f64le','triangles.u32le','assembly.canonical.json','appearance.canonical.json'].map(n=>'qt-proof/'+n),...displayFiles.map(n=>'payload-'+n)];
  for(const n of names){const dest=path.join(local,n);await mkdir(path.dirname(dest),{recursive:true});await copyFile(path.join(f.d.assetRoot,n),dest);await chmod(dest,0o600);}
  const d=structuredClone(f.d);d.assetRoot=local;const descriptor=path.join(f.out,'local-admission.json');await json(descriptor,d);const config={...f.config,WORKBENCH_DISPLAY_ADMISSION:descriptor,WORKBENCH_DISPLAY_ADMISSION_SHA256:sha(await readFile(descriptor))};
  const file=path.join(local,'payload-A/display.bin'),original=await readFile(file),server=await start(f,config,path.join(f.out,'cache'));
  try{await server.request(displayPrefix+'bootstrap.json',200);const changed=Buffer.from(original);changed[0]^=1;await writeFile(file,changed);assert.deepEqual((await server.request(displayPrefix+'A/display.bin',200)).raw,original);}finally{await server.close();}
  for(const scenario of ['tamper','nonfinite','truncated','oversized-file','missing-file','malformed-manifest','nonfinite-json','foreign-body','source-copy']){
    await writeFile(file,original);const draft=structuredClone(d),out=path.join(f.out,scenario);await mkdir(out,{recursive:true});
    if(scenario==='tamper'){const changed=Buffer.from(original);changed[0]^=1;await writeFile(file,changed);}
    if(scenario==='truncated')await truncate(file,original.length-1);
    if(scenario==='oversized-file')await truncate(file,16777217);
    if(scenario==='missing-file')await unlink(file);
    if(scenario==='malformed-manifest'||scenario==='nonfinite-json'){
      const manifest=path.join(local,'payload-A/display.json'),raw=scenario==='malformed-manifest'?Buffer.from('{'):Buffer.from((await readFile(manifest,'utf8')).replace(/"crankRadians":[^,]+/, '"crankRadians":1e999'));
      await writeFile(manifest,raw);draft.files[0]={name:'A/display.json',bytes:raw.length,sha256:sha(raw)};draft.A.manifestSha256=sha(raw);
    }
    if(scenario==='foreign-body')await writeFile(path.join(local,'qt-proof/vertices.f64le'),Buffer.from('foreign'));
    if(scenario==='source-copy')await writeFile(path.join(local,'source',identity.sourceSnapshot[0].path),Buffer.from('foreign'));
    if(scenario==='nonfinite'){
      const changed=Buffer.from(original);changed.writeDoubleLE(NaN,0);await writeFile(file,changed);
      const manifest=path.join(local,'payload-A/display.json'),m=JSON.parse(await readFile(manifest));m.buffer.sha256=sha(changed);m.displayGeometryHash=sha(changed);delete m.displayAssetHash;
      const text=JSON.stringify(m),asset=createAssetHash(text,changed);const raw=Buffer.from(text.slice(0,-1)+',"displayAssetHash":"'+asset+'"}');await writeFile(manifest,raw);
      draft.A={...draft.A,manifestSha256:sha(raw),displayAssetHash:asset};draft.files[0]={name:'A/display.json',bytes:raw.length,sha256:sha(raw)};draft.files[1].sha256=sha(changed);
      const {readNativeDisplay}=await import(pathToFileURL(path.join(f.runtime,'dist/display-loader.js')));
      let rejection;try{await readNativeDisplay(async name=>readFile(path.join(local,'payload-A',name)),draft.A);}catch(error){rejection={code:error.code,message:error.message};}
      await json(path.join(out,'finite-validation.json'),{binarySha256:sha(changed),manifestSha256:sha(raw),pinnedEnvelopeValid:true,rejection});assert.equal(rejection?.code,'Format');assert.match(rejection.message,/finite/);
    }
    const admission=path.join(out,'admission.json');await json(admission,draft);const s=await start(f,{...config,WORKBENCH_DISPLAY_ADMISSION:admission,WORKBENCH_DISPLAY_ADMISSION_SHA256:sha(await readFile(admission))},out);
    try{await s.request(displayPrefix+'bootstrap.json',503);}finally{await s.close();}
    // Restore only this test's private copy before the next independent scenario.
    for(const n of ['payload-A/display.json','qt-proof/vertices.f64le','source/'+identity.sourceSnapshot[0].path]){await copyFile(path.join(f.d.assetRoot,n),path.join(local,n));await chmod(path.join(local,n),0o600);}
  }
});
}
function createAssetHash(text,binary){return sha(Buffer.concat([Buffer.from('studio-display-1\0'+text.slice(0,-1)),binary]));}
