/** Explicit actual native producer input; mutations below are rejection fixtures only. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {readNativeDisplay} from '../src/display-loader.ts';
import * as THREE from 'three';
import {assembleStudio, disposeAssembly, PaintReview} from '../src/studio-assemble.ts';

const directory=process.env.TASK16_DISPLAY_ASSETS;
assert.ok(directory,'TASK16_DISPLAY_ASSETS must explicitly select an actual native payload directory');
const manifest=await readFile(path.join(directory,'display.json')),binary=await readFile(path.join(directory,'display.bin')),
  original=JSON.parse(manifest.toString()),sha=(bytes:Uint8Array|string)=>createHash('sha256').update(bytes).digest('hex');
async function load(value:typeof original){
  delete value.displayAssetHash;const prefix=JSON.stringify(value).slice(0,-1),
    hash=sha(Buffer.concat([Buffer.from('studio-display-1\0'+prefix),binary])),
    raw=Buffer.from(prefix+',"displayAssetHash":'+JSON.stringify(hash)+'}');
  return readNativeDisplay(async name=>new Uint8Array(name==='display.json'?raw:binary),
    {manifestSha256:sha(raw),displayAssetHash:hash,sourceInputSha256:original.sourceInputSha256});
}
test('current native packet retains all immutable material diagnostics without inventing validation',async()=>{
  const packet=await readNativeDisplay(async name=>new Uint8Array(name==='display.json'?manifest:binary),
    {manifestSha256:sha(manifest),displayAssetHash:original.displayAssetHash,sourceInputSha256:original.sourceInputSha256});
  assert.equal(packet.batches.length,original.batches.length);
  for(let i=0;i<packet.batches.length;i++){
    const batch=packet.batches[i],native=original.batches[i];assert.ok(batch);
    assert.deepEqual(batch.nativeMaterial,{assemblyRole:native.assemblyRole,materialPart:native.materialPart,
      materialSolid:native.materialSolid,constructionInstance:native.constructionInstance,constructionCell:native.constructionCell});
    assert.ok(Object.isFrozen(batch.nativeMaterial));
  }
  assert.equal(packet.scientificStatus,'UNKNOWN');assert.equal(packet.solverReady,false);assert.equal(packet.mapEligible,false);
});
for(const [field,value] of [['assemblyRole',3],['materialPart',null],['materialSolid',-1],
  ['materialSolid',.5],['constructionInstance',false],['constructionCell',{}]] as const){
  test(`rehashed native material field rejects ${field}=${JSON.stringify(value)}`,async()=>{
    const altered=structuredClone(original);altered.batches[0][field]=value;
    await assert.rejects(load(altered),{code:'Format'});
  });
}
test('partial new material identity cannot masquerade as legacy',async()=>{
  const altered=structuredClone(original);delete altered.batches[0].materialSolid;
  await assert.rejects(load(altered),{code:'Format'});
});
test('actual native bytes stripped of all diagnostic fields are explicitly legacy, not material evidence',async()=>{
  const altered=structuredClone(original);
  for(const batch of altered.batches)for(const key of ['assemblyRole','materialPart','materialSolid','constructionInstance','constructionCell'])delete batch[key];
  const packet=await load(altered);
  assert.ok(packet.batches.every(b=>b.nativeMaterial===null));assert.equal(packet.scientificStatus,'UNKNOWN');
});
test('selected production packet keeps native Phong or design clearcoat and reversible clay',async()=>{
  const packet=await readNativeDisplay(async name=>new Uint8Array(name==='display.json'?manifest:binary),
    {manifestSha256:sha(manifest),displayAssetHash:original.displayAssetHash,sourceInputSha256:original.sourceInputSha256});
  const assembly=assembleStudio(packet);
  const paints=assembly.materials.filter(material=>material.userData.materialClass==='body-paint');
  const fixed=assembly.materials.filter(material=>material.userData.materialClass!=='body-paint');
  assert.ok(paints.length>0);
  const fixedBefore=fixed.map(material=>'color' in material && material.color instanceof THREE.Color ? material.color.clone() : null);
  if(packet.presentation==='design'){
    assert.ok(paints.every(material=>material instanceof THREE.MeshPhysicalMaterial && material.clearcoat>0));
  }else{
    assert.equal(packet.presentation, undefined);
    assert.ok(paints.every(material=>material instanceof THREE.MeshPhongMaterial));
    const authored=new Set(packet.batches.filter(batch=>batch.materialClass==='body-paint').map(batch=>batch.shininess));
    assert.ok(authored.size>0);
    assert.ok(paints.every(material=>material instanceof THREE.MeshPhongMaterial && authored.has(material.shininess)));
  }
  const before=paints.map(material=>'color' in material && material.color instanceof THREE.Color ? material.color.clone() : null);
  const review=new PaintReview();
  review.setSurface('clay');
  review.apply(assembly.materials);
  for(let i=0;i<paints.length;i++){
    const material=paints[i], saved=before[i];
    assert.ok(saved && 'color' in material && material.color instanceof THREE.Color);
    assert.equal(material.color.getHex(), 0xb7b8b4);
    assert.ok(Math.abs(material.color.r-saved.r)>1e-4 || Math.abs(material.color.g-saved.g)>1e-4 || Math.abs(material.color.b-saved.b)>1e-4);
  }
  review.setSurface('paint');
  review.apply(assembly.materials);
  for(let i=0;i<paints.length;i++){
    const material=paints[i], saved=before[i];
    assert.ok(saved && 'color' in material && material.color instanceof THREE.Color);
    assert.ok(Math.abs(material.color.r-saved.r)<1e-12 && Math.abs(material.color.g-saved.g)<1e-12 && Math.abs(material.color.b-saved.b)<1e-12);
  }
  for(let i=0;i<fixed.length;i++){
    const material=fixed[i], saved=fixedBefore[i];
    if(saved && 'color' in material && material.color instanceof THREE.Color){
      assert.ok(Math.abs(material.color.r-saved.r)<1e-12 && Math.abs(material.color.g-saved.g)<1e-12 && Math.abs(material.color.b-saved.b)<1e-12);
    }
  }
  disposeAssembly(assembly);
});
