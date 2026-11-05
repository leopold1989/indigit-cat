import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {setImmediate} from 'node:timers/promises';
import path from 'node:path';
import * as THREE from 'three';
import {bodyPoint,GeometryError,payloadHash,readCanonicalBody,readMechanismAssembly} from '../src/geometry-loader.ts';
import type {GeometryTrust,PayloadReader,PointM} from '../src/geometry-loader.ts';
import {SceneTools} from '../src/scene-tools.ts';

// Native exports are prerequisites, never replaced by a synthetic successful body.
const assets=process.env.TASK16_ASSETS;
assert.ok(assets,'TASK16_ASSETS must name an actual studioGeometryPayloads export directory');
const directory=assets;
const manifest=JSON.parse(await readFile(path.join(directory,'manifest.json'),'utf8'));
const trust:GeometryTrust={packageHash:manifest.packageHash,scientificGeometryHash:manifest.scientificGeometryHash,sourceInputSha256:manifest.source.inputSha256};
const reader:PayloadReader=async name=>Uint8Array.from(await readFile(path.join(directory,name)));
const ledger:unknown[]=[];
const record=(scenario:string,observable:unknown)=>ledger.push({scenario,observable});
async function actualMechanism(){
  const file=process.env.TASK16_MECHANISM_FILE;
  assert.ok(file,'TASK16_MECHANISM_FILE must name an actual studioAssemblyManifest export');
  const bytes=Uint8Array.from(await readFile(file)),native=JSON.parse(new TextDecoder().decode(bytes));
  return {bytes,native,trust:{manifestSha256:await payloadHash(bytes),sourceInputSha256:native.sourceInputSha256}};
}
test.after(async()=>{if(process.env.TASK16_EVIDENCE){await mkdir(process.env.TASK16_EVIDENCE,{recursive:true});await writeFile(path.join(process.env.TASK16_EVIDENCE,'node-assertions.json'),JSON.stringify(ledger,null,2));}});

test('native package preserves every indexed binary64 coordinate and triangle',async()=>{
  // Given the actual C++ package and separately exported decimal inspection data.
  const expected=JSON.parse(await readFile(path.join(directory,'geometry.float64.json'),'utf8'));
  const body=await readCanonicalBody(reader,trust);
  // Then exact values and component/patch indices survive parsing without Float32 rounding.
  assert.deepEqual(body.vertices,expected.verticesFloat64);
  assert.deepEqual(body.triangles.map(f=>[...f.vertices,f.component,f.patch]),expected.indexedTriangles);
  assert.deepEqual(body.components.map(c=>c.id),['closed_body','tyre_FL','tyre_FR','tyre_RL','tyre_RR']);
  assert.equal(Object.isFrozen(body.vertices[0]),true);
  record('native indexed buffers',{vertices:body.vertices.length,triangles:body.triangles.length,components:body.components,identity:body.identity,exact:true});
});
test('native admission pins cannot change while package loading is suspended',async()=>{
  const selected={...trust},expected={...trust};
  const loading=readCanonicalBody(reader,selected);
  selected.packageHash='0'.repeat(64);selected.scientificGeometryHash='0'.repeat(64);selected.sourceInputSha256='0'.repeat(64);
  const body=await loading;
  for(const key of ['packageHash','scientificGeometryHash','sourceInputSha256'] as const)assert.equal(body.identity[key],expected[key]);
  record('native admission snapshot',{identity:body.identity,callerMutationIgnored:true});
});
test('an unadmitted root cannot be replaced with a valid pin during loading',async()=>{
  const selected={...trust,packageHash:'0'.repeat(64)},requested:string[]=[];
  const loading=readCanonicalBody(async name=>{requested.push(name);return reader(name);},selected);
  selected.packageHash=trust.packageHash;
  await assert.rejects(loading,{code:'Hash'});
  assert.deepEqual(requested,['package.canonical.json']);
  record('initial wrong pin retained',{rejected:true,requested});
});
test('native member bytes cannot change between hashing and geometry construction',async()=>{
  const expected=JSON.parse(await readFile(path.join(directory,'geometry.float64.json'),'utf8'));
  const vertices=await reader('vertices.f64le'),delivered=Promise.withResolvers<void>(),release=Promise.withResolvers<void>();
  const loading=readCanonicalBody(async name=>{
    if(name==='scientific.canonical.json')await release.promise;
    if(name==='vertices.f64le'){delivered.resolve();return vertices;}
    return reader(name);
  },trust);
  await delivered.promise;await setImmediate();
  vertices.fill(0);release.resolve();
  const body=await loading;
  assert.deepEqual(body.vertices,expected.verticesFloat64);
  record('native payload snapshot',{vertices:body.vertices.length,callerMutationIgnored:true});
});
test('mechanism admission snapshots native bytes and pins before asynchronous hashing',async()=>{
  const {bytes:original,native,trust:expected}=await actualMechanism();
  const selected={...expected},bytes=Uint8Array.from(original);
  const loading=readMechanismAssembly(bytes,selected);
  bytes.fill(0);selected.manifestSha256='0'.repeat(64);selected.sourceInputSha256='0'.repeat(64);
  const assembly=await loading;
  assert.equal(assembly.assemblyHash,native.assemblyHash);
  assert.equal(assembly.manifestSha256,expected.manifestSha256);
  assert.equal(assembly.sourceInputSha256,expected.sourceInputSha256);
  assert.equal(assembly.solverReady,false);assert.equal(assembly.mapEligible,false);
  record('native mechanism admission snapshot',{assembly,callerMutationIgnored:true});
});
test('verified nominal geometry retains actual native certificates without scientific approval',async()=>{
  const input=await actualMechanism(),assembly=await readMechanismAssembly(input.bytes,input.trust);
  assert.equal(assembly.engine720SolidCollision,input.native.engine720SolidCollision);
  assert.equal(assembly.hoodPowerPackaging,input.native.hoodPowerPackaging);
  assert.equal(assembly.nativeMaterial?.sourceInputSha256,input.native.nativeMaterialSourceInputSha256);
  assert.deepEqual(assembly.nominalGeometry?.engineCycleAudit,input.native.engineCycleAudit);
  assert.deepEqual(assembly.nominalGeometry?.hoodPackagingAudit,input.native.hoodPackagingAudit);
  assert.equal(Object.isFrozen(assembly.nominalGeometry?.engineCycleAudit.witnessMoving[0]),true);
  assert.equal(assembly.scientificValidation,'blocked');assert.equal(assembly.solverReady,false);assert.equal(assembly.mapEligible,false);
  record('native nominal geometry, not scientific validation',{assembly});
});
for(const audit of ['engineCycleAudit','hoodPackagingAudit'] as const){
  for(const kind of ['negative-witness','excess-witness','zero-candidates','zero-certified-cells'] as const)test('rejects contradictory nominal certificate: '+audit+' '+kind,async()=>{
    const input=await actualMechanism(),native=input.native;
    const maximum=audit==='engineCycleAudit'?720:65;
    if(kind==='negative-witness')native[audit].witnessDegrees=-1;
    if(kind==='excess-witness')native[audit].witnessDegrees=maximum+1;
    if(kind==='zero-candidates')native[audit].candidates=0;
    if(kind==='zero-certified-cells')native[audit].certifiedCells=0;
    const bytes=new TextEncoder().encode(JSON.stringify(native)),expected={...input.trust,manifestSha256:await payloadHash(bytes)};
    await assert.rejects(readMechanismAssembly(bytes,expected),{code:'Format',field:kind.endsWith('witness')?'audit witness domain':'PASS audit requires certified candidates'});
    record('reject contradictory certificate '+audit+' '+kind,{rejected:true,syntheticMutation:true});
  });
  for(const degrees of [0,audit==='engineCycleAudit'?720:65])test('accepts synthetic certificate boundary: '+audit+' '+degrees,async()=>{
    const input=await actualMechanism(),native=input.native;
    native[audit].witnessDegrees=degrees;
    const bytes=new TextEncoder().encode(JSON.stringify(native)),expected={...input.trust,manifestSha256:await payloadHash(bytes)};
    const assembly=await readMechanismAssembly(bytes,expected);
    assert.equal(assembly.nominalGeometry?.[audit].witnessDegrees,degrees);
    assert.equal(assembly.scientificValidation,'blocked');assert.equal(assembly.solverReady,false);
    record('synthetic certificate boundary '+audit+' '+degrees,{accepted:true,syntheticMutation:true,notProducerEvidence:true});
  });
  for(const status of ['FAIL','UNKNOWN'] as const)test('preserves synthetic incomplete certificate: '+audit+' '+status,async()=>{
    const input=await actualMechanism(),native=input.native;
    native[audit].status=status;native[audit].passed=false;native[audit].candidates=0;native[audit].certifiedCells=0;
    native[audit==='engineCycleAudit'?'engine720SolidCollision':'hoodPowerPackaging']=status;
    const bytes=new TextEncoder().encode(JSON.stringify(native)),expected={...input.trust,manifestSha256:await payloadHash(bytes)};
    const assembly=await readMechanismAssembly(bytes,expected);
    assert.equal(assembly.nominalGeometry?.[audit].status,status);
    assert.equal(assembly.nominalGeometry?.[audit].passed,false);
    assert.equal(assembly.scientificValidation,'blocked');assert.equal(assembly.mapEligible,false);
    record('synthetic incomplete certificate '+audit+' '+status,{accepted:true,syntheticMutation:true,notProducerEvidence:true});
  });
}
for(const kind of ['source','domain','bounds','status','passed','missing-audit','missing-material','bad-count','nonfinite-witness','solver-ready','assembly-hash','material-hash','powertrain'])test('rejects rehashed malformed nominal geometry certificate: '+kind,async()=>{
  const input=await actualMechanism(),native=input.native;
  if(kind==='source')native.engineCycleAudit.sourceInputSha256='0'.repeat(64);
  if(kind==='domain')native.nominalDomain='unapproved-domain';
  if(kind==='bounds')native.hoodPackagingAudit.hoodDomainDegrees=[0,90];
  if(kind==='status')native.engine720SolidCollision='invented';
  if(kind==='passed')native.engineCycleAudit.passed=false;
  if(kind==='missing-audit')delete native.hoodPackagingAudit;
  if(kind==='missing-material')delete native.nativeMaterialSourceInputSha256;
  if(kind==='bad-count')native.engineCycleAudit.candidates=-1;
  if(kind==='nonfinite-witness')native.hoodPackagingAudit.witnessMoving[0][0]='NaN';
  if(kind==='solver-ready')native.solverReady=true;
  if(kind==='assembly-hash')native.assemblyHash='0'.repeat(64);
  if(kind==='material-hash')native.mechanismHash='0'.repeat(64);
  if(kind==='powertrain')native.powertrainFamily='electric-bay';
  const bytes=new TextEncoder().encode(JSON.stringify(native)),expected={...input.trust,manifestSha256:await payloadHash(bytes)};
  await assert.rejects(readMechanismAssembly(bytes,expected),GeometryError);
  record('reject nominal certificate '+kind,{rejected:true});
});
test('every transformed triangle corner matches the actual Qt submission',async()=>{
  // Given Qt-submitted coordinates, including body patch ownership and tyre translations.
  const qtDirectory=process.env.TASK16_QT_ASSETS;
  assert.ok(qtDirectory,'TASK16_QT_ASSETS must name actual model-studio Qt export artifacts');
  const qtSourceBytes=Uint8Array.from(await readFile(path.join(qtDirectory,'engineering-coordinates.float64.json')));
  const sourceBytes=await reader('geometry.float64.json');
  assert.deepEqual(qtSourceBytes,sourceBytes,'Qt and native exports must use identical canonical coordinates');
  const qtBytes=Uint8Array.from(await readFile(path.join(qtDirectory,'qt-submitted-coordinates.float64.json')));
  const qt=JSON.parse(new TextDecoder().decode(qtBytes));
  const body=await readCanonicalBody(reader,trust),actual:Record<string,PointM[]>={};
  // When indexed local vertices are transformed by their native assembly component.
  for(const f of body.triangles){const c=body.components[f.component];assert.ok(c);
    const key=f.component===0?'body-part-'+(f.patch===2?2:f.patch===1?1:0):c.id;
    for(const index of f.vertices){const v=body.vertices[index];assert.ok(v);(actual[key]??=[]).push(bodyPoint(c,v));}}
  // Then all 114000 submitted corners agree exactly, including component/world ownership.
  assert.deepEqual(actual,qt);record('Qt submitted world coordinates',{corners:Object.values(actual).reduce((n,a)=>n+a.length,0),groups:Object.fromEntries(Object.entries(actual).map(([k,v])=>[k,v.length])),exact:true,
    nativeCoordinatesSha256:await payloadHash(sourceBytes),qtCoordinatesSha256:await payloadHash(qtSourceBytes),qtSubmittedSha256:await payloadHash(qtBytes),newQtExecution:false});
});
test('A/B colors and all display edits leave the engineering package unchanged',async()=>{
  // Given one frozen body shared by two real Three inspection objects.
  const body=await readCanonicalBody(reader,trust),before=JSON.stringify(body),paint=new THREE.MeshPhysicalMaterial();
  const a=new SceneTools(body,paint),b=new SceneTools(body,paint);
  try{
    // When only presentation state changes.
    a.setColor(0x23a8bd);b.setColor(0xd5762a);a.setStructure(true);a.setVisibility('tyre_RR',false);
    a.setExplode(1);a.setHotspots(true);a.setSection({axis:1,offsetM:.031,retainPositive:true});
    // Then both instances still refer to the same immutable geometry and scientific identity.
    assert.equal(a.body,b.body);assert.equal(JSON.stringify(body),before);
    assert.equal(a.state().displayMaterials.find(m=>m.patch===0)?.colorSrgb,'#23a8bd');assert.equal(b.state().displayMaterials.find(m=>m.patch===0)?.colorSrgb,'#d5762a');
    assert.equal(a.state().engineeringBoundaryChanged,false);
    record('display/scientific separation',{sameBody:a.body===b.body,immutable:true,identity:body.identity,a:a.state(),b:b.state()});
  }finally{a.dispose();b.dispose();paint.dispose();}
});
test('measurement ignores explosion and uses Qt tyre-centre distances',async()=>{
  const body=await readCanonicalBody(reader,trust),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  try{
    // Given source wheel centres from assembly; when their display positions separate.
    tools.setExplode(1);
    const result=tools.measure({componentId:'tyre_FL',localM:[0,0,0]},{componentId:'tyre_RL',localM:[0,0,0]});
    // Then original geometry distance is 2.8m and source coordinates remain native.
    assert.equal(result.distanceM,2.8);assert.equal(result.geometryHash,trust.scientificGeometryHash);
    assert.deepEqual(tools.state().components.find(c=>c.id==='tyre_FL')?.translationM,[1.4,1.28,.35]);
    record('Qt measurement and explode',{result,exploded:tools.state().components});
  }finally{tools.dispose();paint.dispose();}
});
test('section follows displayed components after explosion without changing source geometry',async()=>{
  const body=await readCanonicalBody(reader,trust),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  try{
    // Given a plane above every source vertex. When the body is lifted by its Qt display offset.
    const sourceTop=Math.max(...body.vertices.map(p=>p[2])),offsetM=sourceTop+.25;
    tools.setSection({axis:2,offsetM,retainPositive:true});assert.equal(tools.sectionSegments().length,0);
    tools.setExplode(1);
    // Then actual displayed triangles intersect that plane, while the source remains below it.
    const segments=tools.sectionSegments();assert.ok(segments.length>0);assert.ok(segments.every(s=>s.every(p=>Math.abs(p[2]-offsetM)<1e-12)));
    assert.equal(Math.max(...body.vertices.map(p=>p[2])),sourceTop);record('exploded section',{sourceTop,offsetM,segments:segments.length,sourceUnchanged:true});
  }finally{tools.dispose();paint.dispose();}
});

// Re-sign mutated negative packages so semantic guards, rather than only byte hashes, must reject them.
async function malformed(kind:string){
  const pack=JSON.parse(new TextDecoder().decode(await reader('package.canonical.json'))),bytes=new Map<string,Uint8Array<ArrayBuffer>>();
  for(const f of pack.files)bytes.set(f.path,await reader(f.path));
  const json=(name:string)=>JSON.parse(new TextDecoder().decode(bytes.get(name)));
  const put=(name:string,value:unknown)=>bytes.set(name,new TextEncoder().encode(JSON.stringify(value)));
  const assembly=json('assembly.canonical.json');
  if(kind==='unknown')assembly.components[0].id='invented-engine';
  if(kind==='nan-transform')assembly.components[1].translationM[0]='000000000000f87f';
  if(kind==='rotation')assembly.components[1].quaternionWxyz[0]='0000000000000040';
  if(kind==='frame')assembly.frame='left-handed centimetres';
  if(kind==='duplicate')assembly.components[4]=structuredClone(assembly.components[1]);
  put('assembly.canonical.json',assembly);
  const vertices=bytes.get('vertices.f64le');assert.ok(vertices);
  if(kind==='nan-vertex')new DataView(vertices.buffer).setFloat64(8,NaN,true);
  if(kind==='negative-zero')new DataView(vertices.buffer).setFloat64(8,-0,true);
  const triangles=bytes.get('triangles.u32le');assert.ok(triangles);
  if(kind==='bad-index')new DataView(triangles.buffer).setUint32(8,0xffffffff,true);
  if(kind==='bad-patch')new DataView(triangles.buffer).setUint32(24,7,true);
  const scientific=json('scientific.canonical.json');
  for(const [key,name]of [['vertices','vertices.f64le'],['triangles','triangles.u32le']]){const raw=bytes.get(name);assert.ok(raw);scientific[key].sha256=await payloadHash(raw);scientific[key].byteLength=raw.length;}
  scientific.assemblyHash=await payloadHash(bytes.get('assembly.canonical.json')??new Uint8Array(),'studio-assembly-1');
  put('scientific.canonical.json',scientific);pack.manifest.assemblyHash=scientific.assemblyHash;
  const scientificGeometryHash=await payloadHash(bytes.get('scientific.canonical.json')??new Uint8Array(),'studio-scientific-1');pack.manifest.scientificGeometryHash=scientificGeometryHash;
  for(const f of pack.files){const raw=bytes.get(f.path);assert.ok(raw);f.sha256=await payloadHash(raw);f.byteLength=raw.length;}
  const raw=new TextEncoder().encode(JSON.stringify(pack));bytes.set('package.canonical.json',raw);
  return {reader:async(name:string)=>{const b=bytes.get(name);assert.ok(b);return b;},trust:{...trust,scientificGeometryHash,packageHash:await payloadHash(raw,'studio-package-1')}};
}
for(const kind of ['unknown','nan-transform','rotation','frame','duplicate','nan-vertex','negative-zero','bad-index','bad-patch'])test('rejects rehashed malformed native package: '+kind,async()=>{
  // Given a deliberately corrupted real package with valid byte hashes; when parsed.
  const bad=await malformed(kind);
  // Then semantic corruption rejects rather than entering the renderer.
  await assert.rejects(readCanonicalBody(bad.reader,bad.trust),GeometryError);record('reject '+kind,{rejected:true});
});
test('rejects wrong root hash, truncated member and missing asset',async()=>{
  await assert.rejects(readCanonicalBody(reader,{...trust,packageHash:'0'.repeat(64)}),{code:'Hash'});
  await assert.rejects(readCanonicalBody(async name=>name==='vertices.f64le'?(await reader(name)).slice(0,16):reader(name),trust),GeometryError);
  await assert.rejects(readCanonicalBody(async name=>{if(name==='triangles.u32le')throw new GeometryError('Asset',name);return reader(name);},trust),{code:'Asset'});
  record('hash/truncated/missing',{rejected:true});
});
test('invalid tool commands leave previous display state intact',async()=>{
  const body=await readCanonicalBody(reader,trust),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  try{
    tools.setExplode(.5);const before=JSON.stringify(tools.state());
    // Runtime string comes from an external control, independently of the compile-time ID union.
    const invoke=Reflect.get(tools,'setVisibility');assert.throws(()=>Reflect.apply(invoke,tools,['engine',false]),{code:'Component'});
    assert.throws(()=>tools.setSection({axis:0,offsetM:NaN,retainPositive:true}),{code:'Transform'});
    assert.throws(()=>tools.setExplode(2),{code:'Transform'});assert.equal(JSON.stringify(tools.state()),before);
    record('tool command atomic rejection',{unchanged:true});
  }finally{tools.dispose();paint.dispose();}
});
for(const name of ['long-rod.manifest.json','missing.manifest.json'])test('exact legacy studioAssemblyManifest retains unresolved solid status: '+name,async()=>{
  // Given actual native mechanism bytes. When bound by independent byte and source hashes.
  const legacyDirectory=process.env.TASK16_LEGACY_ASSETS;
  assert.ok(legacyDirectory,'TASK16_LEGACY_ASSETS must name actual native assembly failure artifacts');
  const bytes=Uint8Array.from(await readFile(path.join(legacyDirectory,name))),native=JSON.parse(new TextDecoder().decode(bytes));
  const expected={manifestSha256:await payloadHash(bytes),sourceInputSha256:native.sourceInputSha256};
  const assembly=await readMechanismAssembly(bytes,expected);
  // Then a display manifest cannot become a solver-ready geometry asset.
  assert.equal(assembly.assemblyHash,native.assemblyHash);assert.equal(assembly.solverReady,false);assert.equal(assembly.mapEligible,false);
  assert.equal(assembly.engine720SolidCollision,'UNKNOWN');assert.equal(assembly.hoodPowerPackaging,'UNKNOWN');
  assert.equal(assembly.nativeMaterial,null);assert.equal(assembly.nominalGeometry,null);
  assert.equal(assembly.mechanismGeometryAvailable,native.mechanismGeometryAvailable);
  if(name==='missing.manifest.json')assert.equal(assembly.mechanismGeometryAvailable,false);
  await assert.rejects(readMechanismAssembly(bytes,{...expected,sourceInputSha256:'0'.repeat(64)}),GeometryError);
  record('native legacy mechanism manifest '+name,{assembly,exactByteSha256:expected.manifestSha256,realProducerBytes:true,newNativeExecution:false});
});
test('actual native unresolved application point draws no guessed force glyph',async()=>{
  const body=await readCanonicalBody(reader,trust),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  try{
    // Given a real accepted native scalar whose spatial point is explicitly null.
    const fixture=JSON.parse(new TextDecoder().decode(await reader('native-force.json')));assert.equal(fixture.nativeQuantity.point,null);
    tools.setNativeForces([fixture.force]);
    // Then its exact unavailability reason survives, without inventing a CG/origin arrow.
    assert.deepEqual(tools.state().nativeForces,[fixture.force]);assert.deepEqual(tools.state().nativeForceDisplay,[]);
    record('native missing force point',{force:fixture.force,glyphs:0,pointDefaultInvented:false});
  }finally{tools.dispose();paint.dispose();}
});
test('force coordinate adapter preserves source points and discloses world display offsets',async()=>{
  const body=await readCanonicalBody(reader,trust),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint),before=JSON.stringify(body);
  try{
    // This is a display-coordinate contract input, explicitly NOT a native physics/force claim.
    tools.root.position.set(10,5,1);tools.root.rotation.z=Math.PI/2;
    tools.setNativeForces([{kind:'available',name:'coordinate-adapter-only',sourceIdentity:'assumed-coordinate-test-not-native-physics',frame:'world',pointM:[11,5,1],displayOffsetM:[0,2,0],vectorN:[0,0,-1000]}]);
    const state=tools.state(),point=state.nativeForceDisplay[0]?.pointDisplayM;assert.ok(point);
    assert.ok(Math.max(...point.map((n,i)=>Math.abs(n-([2,-1,0][i]??NaN))))<1e-12);
    assert.equal(state.forceDisplayScaleMPerN,.001);assert.equal(JSON.stringify(body),before);
    const accepted=JSON.stringify(state),invoke=Reflect.get(tools,'setNativeForces');
    assert.throws(()=>Reflect.apply(invoke,tools,[[{kind:'available',name:'invalid-point',sourceIdentity:'negative-input',frame:'body',pointM:null,vectorN:[0,0,-1000]}]]),{code:'Transform'});
    assert.equal(JSON.stringify(tools.state()),accepted);
    record('force adapter, not physics',{state,invalidPointRetainsPrevious:true,engineeringBoundaryUnchanged:true});
  }finally{tools.dispose();paint.dispose();}
});
