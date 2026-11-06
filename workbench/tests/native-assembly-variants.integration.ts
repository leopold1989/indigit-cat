/** Replay externally pinned native manifests and historical Qt sidecars. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {readMechanismAssembly} from '../src/geometry-loader.ts';

const root=resolve(dirname(fileURLToPath(import.meta.url)),'..','..');
const sha=(value:Uint8Array|string)=>createHash('sha256').update(value).digest('hex');
function required(name:string):string {const value=process.env[name];assert.ok(value,`Required explicit environment: ${name}`);return value;}
function record(value:unknown):Record<string,unknown> {assert.ok(value&&typeof value==='object'&&!Array.isArray(value));return Object.fromEntries(Object.entries(value));}
async function pinned(directory:string,name:string,pin:string):Promise<Record<string,unknown>> {
  const expected=required(pin);assert.match(expected,/^[0-9a-f]{64}$/);
  const bytes=await readFile(join(directory,name));assert.equal(sha(bytes),expected,`${name} differs from its external pin`);
  return record(JSON.parse(bytes.toString('utf8')));
}
async function sourceHash(name:string):Promise<string> {return sha(await readFile(join(root,...name.split('/'))));}
async function fingerprints():Promise<{display:string;mechanism:string}> {
  const displayFiles=['include/vehicle/studio_display.hpp','src/studio_display.cpp','src/studio_display_export.cpp',
    'include/vehicle/display_parts.hpp','include/vehicle/studio_model.hpp','include/vehicle/studio_geometry.hpp','src/studio_geometry.cpp',
    'include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp','include/vehicle/neutral_body.hpp',
    'src/model_studio.cpp','src/vehicle_scene.cpp','src/model_studio.hpp','src/vehicle_scene.hpp','CMakeLists.txt'];
  const mechanismFiles=['include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp','include/vehicle/studio_model.hpp'];
  const displayHashes=await Promise.all(displayFiles.map(sourceHash)),mechanismHashes=await Promise.all(mechanismFiles.map(sourceHash));
  return {display:sha(displayFiles.map((name,index)=>name+':'+displayHashes[index]+';').join('')),
    mechanism:sha(mechanismHashes.join(':'))};
}

test('real producer variants preserve their identities and limited audit states',async()=>{
  const directory=resolve(required('TASK16_QT_VARIANTS'));
  const report=await pinned(directory,'studio-qa.json','TASK16_QT_REPORT_SHA256');
  const ev=await pinned(directory,'ev-bay.png.json','TASK16_QT_EV_SHA256');
  const missing=await pinned(directory,'engine-missing-geometry.png.json','TASK16_QT_MISSING_SHA256');
  assert.equal(report.passed,true);assert.ok(Array.isArray(report.captures));
  const sources=await fingerprints(),results:Record<string,unknown>={};
  for(const [name,state] of [['ev-bay',ev],['engine-missing-geometry',missing]] as const){
    const captures=report.captures.filter(value=>record(value).name===name);
    assert.equal(captures.length,1,`${name} must be a unique Qt capture`);
    const native=record(state.mechanismAssembly),captured=record(record(captures[0]).state);
    assert.deepEqual(native,captured.mechanismAssembly,`${name} sidecar differs from Qt report`);
    assert.equal(state.nativeDisplaySourceInputSha256,sources.display);
    assert.equal(native.nativeMaterialSourceInputSha256,sources.display);
    assert.equal(native.sourceInputSha256,sources.mechanism);
    assert.equal(native.instantiated,false);assert.deepEqual(state.mechanismJoints,[]);
    const bytes=new TextEncoder().encode(JSON.stringify(native));
    const trust={manifestSha256:sha(bytes),sourceInputSha256:sources.mechanism};
    const actual=await readMechanismAssembly(bytes,trust);
    await assert.rejects(readMechanismAssembly(bytes,{...trust,manifestSha256:'0'.repeat(64)}),{code:'Hash'});
    assert.equal(actual.assemblyHash,native.assemblyHash);
    assert.equal(actual.nativeMaterial?.sourceInputSha256,sources.display);
    assert.equal(actual.scientificValidation,'blocked');assert.equal(actual.solverReady,false);assert.equal(actual.mapEligible,false);
    if(name==='ev-bay'){
      assert.equal(state.object,1);assert.equal(state.engineId,'original-electric-bay-display-v1');assert.equal(state.firingOrder,null);
      assert.equal(actual.nativeMaterial?.powertrainFamily,'electric-bay');
      assert.equal(actual.mechanismGeometryAvailable,true);
      assert.equal(actual.engine720SolidCollision,'PASS');assert.equal(actual.hoodPowerPackaging,'PASS');
      assert.deepEqual(actual.nominalGeometry?.engineCycleAudit,native.engineCycleAudit);
      assert.deepEqual(actual.nominalGeometry?.hoodPackagingAudit,native.hoodPackagingAudit);
    }else{
      assert.equal(state.object,2);assert.equal(actual.nativeMaterial?.powertrainFamily,'i4');
      assert.equal(actual.mechanismGeometryAvailable,false);
      assert.equal(actual.engine720SolidCollision,'UNKNOWN');assert.equal(actual.hoodPowerPackaging,'UNKNOWN');
      assert.equal(actual.nominalGeometry,null);
      assert.equal(state.nativeDisplayBatches,0);assert.equal(state.nativeDisplayBufferSha256,'');
    }
    results[name]={reencodedSidecarSha256:sha(JSON.stringify(state)),
      derivedManifestSha256:trust.manifestSha256,assemblyHash:actual.assemblyHash,
      powertrainFamily:actual.nativeMaterial?.powertrainFamily,mechanismGeometryAvailable:actual.mechanismGeometryAvailable,
      instantiated:native.instantiated,engine720SolidCollision:actual.engine720SolidCollision,
      hoodPowerPackaging:actual.hoodPowerPackaging,nominalGeometryPresent:actual.nominalGeometry!==null};
  }
  const nativeDirectory=resolve(required('TASK16_NATIVE_VARIANTS'));
  const failureDirectory=join(nativeDirectory,'failure');
  const receipt=await pinned(failureDirectory,'receipt.json','TASK16_NATIVE_RECEIPT_SHA256');
  assert.equal(receipt.passed,true);assert.equal(receipt.longRodCollisionExposed,true);
  assert.equal(receipt.missingGeometryNoFakeSolids,true);assert.equal(receipt.solverReady,false);
  for(const [name,pin] of [['verified-long-rod.manifest.json','TASK16_NATIVE_FAIL_SHA256'],
    ['verified-missing.manifest.json','TASK16_NATIVE_MISSING_SHA256']] as const){
    const expected=required(pin);assert.match(expected,/^[0-9a-f]{64}$/);
    const bytes=Uint8Array.from(await readFile(join(failureDirectory,name)));
    assert.equal(sha(bytes),expected,`${name} differs from its external pin`);
    const native=record(JSON.parse(new TextDecoder().decode(bytes)));
    assert.equal(native.sourceInputSha256,sources.mechanism);assert.equal(native.nativeMaterialSourceInputSha256,sources.display);
    const actual=await readMechanismAssembly(bytes,{manifestSha256:expected,sourceInputSha256:sources.mechanism});
    await assert.rejects(readMechanismAssembly(bytes,{manifestSha256:'0'.repeat(64),sourceInputSha256:sources.mechanism}),{code:'Hash'});
    assert.equal(actual.assemblyHash,native.assemblyHash);assert.equal(actual.nativeMaterial?.powertrainFamily,'i4');
    assert.equal(actual.hoodPowerPackaging,'UNKNOWN');assert.equal(actual.nominalGeometry,null);
    assert.equal(actual.scientificValidation,'blocked');assert.equal(actual.solverReady,false);assert.equal(actual.mapEligible,false);
    if(name==='verified-long-rod.manifest.json'){
      assert.equal(actual.mechanismGeometryAvailable,true);assert.equal(actual.engine720SolidCollision,'FAIL');
      assert.ok(Array.isArray(native.diagnosticClearances));
      const clearance=native.diagnosticClearances.map(record).find(value=>value.pair==='piston-to-valve');
      assert.ok(clearance);const lowerBound=clearance.lowerBoundM;
      assert.equal(typeof lowerBound,'number');if(typeof lowerBound!=='number')throw new TypeError('clearance');
      assert.ok(lowerBound<0);
    }else{
      assert.equal(actual.mechanismGeometryAvailable,false);assert.equal(actual.engine720SolidCollision,'UNKNOWN');
      assert.deepEqual(native.diagnosticClearances,[]);
    }
    results[name]={manifestSha256:expected,assemblyHash:actual.assemblyHash,
      mechanismGeometryAvailable:actual.mechanismGeometryAvailable,engine720SolidCollision:actual.engine720SolidCollision,
      hoodPowerPackaging:actual.hoodPowerPackaging,nominalGeometryPresent:false};
  }
  const evidence=resolve(required('TASK16_VARIANT_EVIDENCE'));await mkdir(evidence,{recursive:true});
  await writeFile(join(evidence,'result.json'),JSON.stringify({
    status:'PASS',scope:'Current TypeScript replay of two pinned historical Qt sidecars and two separately generated native failure manifests',
    reportSha256:required('TASK16_QT_REPORT_SHA256'),evSidecarSha256:required('TASK16_QT_EV_SHA256'),
    missingSidecarSha256:required('TASK16_QT_MISSING_SHA256'),nativeReceiptSha256:required('TASK16_NATIVE_RECEIPT_SHA256'),
    sources,results,
    scientificValidation:false,wholeTaskAcceptance:false,
  },null,2)+'\n',{flag:'wx'});
});
