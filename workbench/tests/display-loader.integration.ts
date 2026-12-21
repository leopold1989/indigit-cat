/** Explicit native-only scenario: node tests/display-loader.integration.ts. Required inputs are documented in the evidence handoff. */
import assert from 'node:assert/strict';
import {readFile,mkdir,writeFile} from 'node:fs/promises';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {createServer} from 'node:http';
import type {Object3D} from 'three';
import type {DisplayTrust,DisplayReader,NativeDisplayPacket} from '../src/display-loader.ts';

function required(name:string):string {const v=process.env[name];assert.ok(v,`Required explicit environment: ${name}`);return resolve(v);}
function record(v:unknown):Record<string,unknown>{assert.ok(v&&typeof v==='object'&&!Array.isArray(v));return v;}
function list(v:unknown):unknown[]{assert.ok(Array.isArray(v));return v;}
function text(v:unknown):string{assert.equal(typeof v,'string');if(typeof v!=='string')throw new TypeError('string');return v;}
function number(v:unknown):number{assert.equal(typeof v,'number');if(typeof v!=='number')throw new TypeError('number');return v;}
function trust(v:unknown):DisplayTrust{const r=record(v);return {manifestSha256:text(r.manifestSha256),displayAssetHash:text(r.displayAssetHash),sourceInputSha256:text(r.sourceInputSha256)};}
const sha=(b:Uint8Array|string)=>createHash('sha256').update(b).digest('hex');
const inputs=required('NATIVE_DISPLAY_INPUTS'),modules=required('NATIVE_DISPLAY_MODULE_DIR'),evidence=required('NATIVE_DISPLAY_EVIDENCE_DIR');
await mkdir(evidence,{recursive:true});
const loader:typeof import('../src/display-loader.ts')=await import(pathToFileURL(join(modules,'display-loader.js')).href);
const display:typeof import('../src/native-display.ts')=await import(pathToFileURL(join(modules,'native-display.js')).href);
const scientific:typeof import('../src/geometry-loader.ts')=await import(pathToFileURL(join(modules,'geometry-loader.js')).href);
const checks:Record<string,unknown>={},startedAt=new Date().toISOString();
const reader=(id:string):DisplayReader=>async name=>new Uint8Array(await readFile(join(inputs,id,name)));
const trustA=trust(JSON.parse(await readFile(join(inputs,'A/trust.json'),'utf8'))),trustB=trust(JSON.parse(await readFile(join(inputs,'B/trust.json'),'utf8')));
const rawA=await readFile(join(inputs,'A/display.json')),rawB=await readFile(join(inputs,'B/display.json')),binaryA=await readFile(join(inputs,'A/display.bin')),binaryB=await readFile(join(inputs,'B/display.bin'));
const rawManifest=record(JSON.parse(rawA.toString('utf8'))),witness=record(JSON.parse(await readFile(join(inputs,'published-point-witness.json'),'utf8')));
const scientificNames=['package.canonical.json','appearance.canonical.json','assembly.canonical.json','scientific.canonical.json','vertices.f64le','triangles.u32le'];
const scienceFiles=await Promise.all(scientificNames.map(async name=>({name,bytes:await readFile(join(inputs,'scientific',name))})));
const scienceHashes=()=>Object.fromEntries(scienceFiles.map(f=>[f.name,sha(f.bytes)]));
const sciencePackage=record(JSON.parse(scienceFiles.find(f=>f.name==='package.canonical.json')?.bytes.toString('utf8')??'')),sm=record(sciencePackage.manifest),source=record(sm.source);
const scienceTrust={packageHash:await scientific.payloadHash(new Uint8Array(await readFile(join(inputs,'scientific/package.canonical.json'))),'studio-package-1'),scientificGeometryHash:text(sm.scientificGeometryHash),sourceInputSha256:text(source.inputSha256)};
const scientificBody=await scientific.readCanonicalBody(async name=>new Uint8Array(await readFile(join(inputs,'scientific',name))),scienceTrust);
const beforeScience=JSON.stringify(scientificBody),beforeScienceHashes=scienceHashes();
const slot=new display.NativeDisplaySlot();let a:InstanceType<typeof display.NativeDisplay>|undefined,b:InstanceType<typeof display.NativeDisplay>|undefined;
try {
  // Given independently published native packet bytes with externally pinned roots.
  const packet=await loader.readNativeDisplay(reader('A'),trustA),alternate=await loader.readNativeDisplay(reader('B'),trustB);
  // When those actual Qt streams are replayed by the production component.
  a=new display.NativeDisplay(packet);b=new display.NativeDisplay(alternate);
  // Then every group, wheel, vertex, normal, index, matrix and style matches the actual native bytes.
  assert.equal(packet.batches.length,3284);assert.equal(packet.groups.length,8);assert.equal(a.objects.length,packet.batches.length);
  assert.deepEqual(a.state().wheelInstances,['FL','FR','RL','RR']);assert.equal(a.state().visibleBatchCount,packet.batches.filter(v=>v.visible).length);
  const data=new DataView(binaryA.buffer,binaryA.byteOffset,binaryA.byteLength),buffer=record(rawManifest.buffer),nativeBatches=list(rawManifest.batches);
  let vertexAssertions=0,indexAssertions=0;
  for(let i=0;i<packet.batches.length;i++){
    const batch=packet.batches[i],object=a.objects[i],native=record(nativeBatches[i]);assert.ok(batch&&object);
    let effectiveVisible=true;for(let parent:Object3D|null=object;parent;parent=parent.parent)effectiveVisible&&=parent.visible;
    assert.deepEqual(object.matrix.elements,native.matrix);assert.equal(effectiveVisible,native.visible);
    assert.deepEqual(object.userData,{component:batch.component,canonicalPart:batch.canonicalPart,owner:batch.owner,instance:batch.instance,source:batch.source,primitive:batch.primitive,glPrimitive:batch.glPrimitive,materialClass:batch.materialClass,assemblyRole:batch.nativeMaterial?.assemblyRole??'',motion:batch.nativeMaterial?.assemblyRole==='wheel-caliper'?'knuckle':''});
    const position=object.geometry.getAttribute('position'),normal=object.geometry.getAttribute('normal'),index=object.geometry.index;assert.ok(index);
    for(let k=0;k<batch.vertexCount*3;k++){
      const offset=(batch.vertexStart+Math.floor(k/3))*48+(k%3)*8,p=data.getFloat64(offset,true),n=data.getFloat64(offset+24,true);
      assert.equal(batch.positions[k],p);assert.equal(batch.normals[k],n);assert.equal(position.array[k],Math.fround(p));assert.equal(normal.array[k],Math.fround(n));vertexAssertions+=4;
    }
    for(let k=0;k<batch.indexCount;k++){const expected=data.getUint32(number(buffer.indexByteOffset)+(batch.indexStart+k)*4,true);assert.equal(batch.indices[k],expected);assert.equal(index.array[k],expected);indexAssertions+=2;}
    const material=Array.isArray(object.material)?object.material[0]:object.material;assert.ok(material);
    assert.deepEqual(material.userData,{rgba:batch.rgba,specular:batch.specular,shininess:batch.shininess,lighting:batch.lighting,blend:batch.blend,lineWidth:batch.lineWidth,pointSize:batch.pointSize,materialClass:batch.materialClass});
    assert.equal(material.opacity,batch.rgba[3]);assert.equal(material.transparent,batch.blend);
    assert.ok(Object.isFrozen(batch)&&Object.isFrozen(batch.matrix)&&Object.isFrozen(batch.positions)&&Object.isFrozen(batch.normals)&&Object.isFrozen(batch.indices));
  }
  checks.actualNativeReplay={batches:packet.batches.length,groups:packet.groups,wheelInstances:a.state().wheelInstances,vertexAssertions,indexAssertions,visibleBatches:a.state().visibleBatchCount,boundsM:packet.boundsM};
  // Given the producer's independent original Qt seat transform and binary offset.
  const batch=packet.batches[number(witness.batchIndex)];assert.ok(batch);assert.equal(batch.component,witness.component);
  // When a binary64 local point is transformed without inferred wheel/axis offsets.
  const bodyPoint=loader.displayBodyPoint(batch,number(witness.vertexIndex));
  // Then the independent original Qt witness agrees to double precision.
  assert.deepEqual(batch.matrix,witness.matrix);assert.deepEqual(batch.positions.slice(0,3),witness.localPoint);
  const expected=list(witness.independentExpectedBodyPoint).map(number);bodyPoint.forEach((n,i)=>assert.ok(Math.abs(n-(expected[i]??Infinity))<1e-14));
  // Original Qt cabin() submits T(.10-.18,-.38,.85) followed by RY(-12 degrees).
  const local=list(witness.localPoint).map(number),lx=local[0],ly=local[1],lz=local[2];assert.ok(lx!==undefined&&ly!==undefined&&lz!==undefined);
  const radians=-12*Math.PI/180,cos=Math.cos(radians),sin=Math.sin(radians),fromOriginalQt=[.10-.18+cos*lx+sin*lz,-.38+ly,.85-sin*lx+cos*lz];
  bodyPoint.forEach((n,i)=>assert.ok(Math.abs(n-(fromOriginalQt[i]??Infinity))<1e-14));
  assert.equal(sha(binaryA),witness.binarySha256);checks.originalQtWitness={scenario:witness.scenario,batchIndex:witness.batchIndex,bodyPoint,expected,independentlyComputedFromOriginalQt:fromOriginalQt,maxErrorM:Math.max(...bodyPoint.map((n,i)=>Math.abs(n-(fromOriginalQt[i]??Infinity))))};
  // Given independently exported native A/B appearances.
  const beforePacket=JSON.stringify(packet),beforeCoordinates=sha(JSON.stringify(packet.batches.map(v=>[v.positions,v.normals,v.indices,v.matrix])));
  // When comparing A/B and applying a consumer paint selection.
  assert.deepEqual(binaryA,binaryB);assert.equal(packet.identity.displayAssemblyHash,alternate.identity.displayAssemblyHash);
  let changed=0;for(let i=0;i<packet.batches.length;i++){const x=packet.batches[i],y=alternate.batches[i];assert.ok(x&&y);assert.deepEqual(x.matrix,y.matrix);const {rgba:xc,...xr}=x,{rgba:yc,...yr}=y;assert.deepEqual(xr,yr);if(JSON.stringify(xc)!==JSON.stringify(yc)){assert.equal(x.materialClass,'body-paint');changed++;}}
  const colors=a.objects.map(o=>{const m=Array.isArray(o.material)?o.material[0]:o.material;assert.ok(m&&'color' in m);return JSON.stringify(m.color);});a.setPaint(0x23a8bd);
  // Then only explicitly painted materials change; actual scientific identity/input and packet data remain byte-identical.
  let changedConsumer=0;a.objects.forEach((o,i)=>{const m=Array.isArray(o.material)?o.material[0]:o.material;assert.ok(m&&'color' in m);if(JSON.stringify(m.color)!==colors[i]){assert.equal(packet.batches[i]?.materialClass,'body-paint');changedConsumer++;}});
  assert.equal(changed,13);assert.equal(changedConsumer,13);assert.equal(JSON.stringify(packet),beforePacket);assert.equal(sha(JSON.stringify(packet.batches.map(v=>[v.positions,v.normals,v.indices,v.matrix]))),beforeCoordinates);
  assert.equal(JSON.stringify(scientificBody),beforeScience);assert.deepEqual(scienceHashes(),beforeScienceHashes);checks.paintOnly={nativeChangedBatches:changed,consumerChangedBatches:changedConsumer,geometryBytesIdentical:true,assemblyHash:packet.identity.displayAssemblyHash,scientificIdentity:scientificBody.identity,scientificObjectSha256:sha(beforeScience),scientificInputHashes:beforeScienceHashes};
  // Given merged native group relationships.
  // When cabin visibility is changed.
  a.setVisibility('cabin',false);
  // Then the real body owner is hidden, without an invented cabin solid.
  assert.equal(a.root.getObjectByName('body')?.visible,false);assert.equal(a.root.getObjectByName('cabin'),undefined);a.setVisibility('body',true);checks.mergedVisibility=true;
  // Given a committed real native scene.
  await slot.read(reader('A'),trustA);const retained=slot.display;assert.ok(retained);const retainedObjects=[...retained.objects];
  const rejectionChecks:Record<string,unknown>={};
  async function rejected(name:string,reader:DisplayReader,expected:DisplayTrust,code:string,field?:string):Promise<void>{
    // When one malformed replacement attempts admission.
    await assert.rejects(slot.read(reader,expected),e=>e instanceof loader.DisplayError&&e.code===code&&(field===undefined||e.field===field));
    // Then exactly the same last valid objects remain attached.
    assert.equal(slot.display,retained);assert.deepEqual(slot.display?.objects,retainedObjects);assert.equal(retained?.root.parent,slot.root);rejectionChecks[name]={rejected:true,lastValidObjectIdentityRetained:true};
  }
  async function malformed(name:string,edit:(m:Record<string,unknown>,bytes:Uint8Array<ArrayBuffer>)=>void,code:string,field?:string):Promise<void>{
    const m=record(JSON.parse(rawA.toString('utf8'))),binary=Uint8Array.from(binaryA);edit(m,binary);const d=record(m.buffer);d.sha256=sha(binary);m.displayGeometryHash=d.sha256;delete m.displayAssetHash;
    const prefix=JSON.stringify(m),asset=sha(Buffer.concat([Buffer.from('studio-display-1\0'+prefix.slice(0,-1)),binary])),manifest=Buffer.from(prefix.slice(0,-1)+',"displayAssetHash":'+JSON.stringify(asset)+'}');
    await rejected(name,async n=>Uint8Array.from(n==='display.json'?manifest:binary),{...trustA,manifestSha256:sha(manifest),displayAssetHash:asset},code,field);
  }
  await rejected('wrong manifest hash',reader('A'),{...trustA,manifestSha256:'0'.repeat(64)},'Hash');
  await rejected('missing binary',async n=>{if(n==='display.bin')throw new loader.DisplayError('Asset','missing binary');return reader('A')(n);},trustA,'Asset');
  await malformed('NaN position',(_m,bytes)=>new DataView(bytes.buffer).setFloat64(0,NaN,true),'Format','finite display vertex/normal');
  await malformed('infinite normal',(_m,bytes)=>new DataView(bytes.buffer).setFloat64(24,Infinity,true),'Format','finite display vertex/normal');
  await malformed('zero normal',(_m,bytes)=>{const v=new DataView(bytes.buffer);[24,32,40].forEach(o=>v.setFloat64(o,0,true));},'Format','nonzero normal');
  await malformed('out of bounds index',(m,bytes)=>new DataView(bytes.buffer).setUint32(number(record(m.buffer).indexByteOffset),0xffffffff,true),'Format','index out of bounds');
  await malformed('wrong native topology',(m,bytes)=>new DataView(bytes.buffer).setUint32(number(record(m.buffer).indexByteOffset),1,true),'Format','native topology indices');
  await malformed('wrong stride',m=>{record(m.buffer).vertexStride=24;},'Format','vertex stride');
  await malformed('wrong offset',m=>{record(m.buffer).indexByteOffset=8;},'Format','index offset');
  await malformed('wrong count',m=>{record(m.buffer).vertexCount=1;},'Format','index offset');
  await malformed('undeclared bounds',m=>{m.boundsM={min:[0,0,0],max:[0,0,0]};},'Format','unsupported manifest.boundsM');
  await malformed('undeclared buffer bounds',m=>{record(m.buffer).bounds={min:[0,0,0],max:[0,0,0]};},'Format','unsupported buffer.bounds');
  await malformed('unknown component',m=>{record(list(m.batches)[0]).component='invented-inline4';},'Component');
  await malformed('unknown owner',m=>{record(list(m.batches)[0]).owner='invented';},'Component');
  await malformed('unknown wheel',m=>{const w=list(m.batches).map(record).find(b=>b.component==='wheel');assert.ok(w);w.instance='fifth-wheel';},'Component');
  await malformed('nonfinite matrix',m=>{list(record(list(m.batches)[0]).matrix)[0]=null;},'Format','finite number');
  await malformed('nonaffine matrix',m=>{list(record(list(m.batches)[0]).matrix)[3]=1;},'Format','affine matrix');
  await malformed('singular normal matrix',m=>{list(record(list(m.batches)[0]).matrix)[0]=0;},'Transform','invertible normal matrix');
  await malformed('nonfinite transformed bounds',m=>{const x=list(record(list(m.batches)[0]).matrix);x[12]=1e300;},'Transform','finite bounds');
  await malformed('invalid alpha',m=>{list(record(list(m.batches)[0]).rgba)[3]=2;},'Format','material range');
  const network=createServer((_q,r)=>{r.writeHead(503);r.end();});await new Promise<void>(r=>network.listen(0,'127.0.0.1',r));let port=0;
  try{const addr=network.address();assert.ok(addr&&typeof addr==='object');port=addr.port;await assert.rejects(slot.load({baseUrl:`http://127.0.0.1:${port}`,trust:trustA}),{code:'Asset'});assert.equal(slot.display,retained);rejectionChecks.HTTP503={rejected:true,lastValidObjectIdentityRetained:true,port};}
  finally{network.closeAllConnections();await new Promise<void>((resolve,reject)=>network.close(e=>e?reject(e):resolve()));}
  checks.atomicRejections=rejectionChecks;
  // Given committed GPU resources and a subsequent valid native B replacement.
  let geometryDisposals=0,materialDisposals=0;for(const o of retained.objects){o.geometry.addEventListener('dispose',()=>geometryDisposals++);const ms=Array.isArray(o.material)?o.material:[o.material];for(const m of ms)m.addEventListener('dispose',()=>materialDisposals++);}
  // When the real replacement commits.
  await slot.read(reader('B'),trustB);
  // Then each old GPU resource is disposed exactly once, and the new scene is owned by the slot.
  assert.equal(geometryDisposals,retained.objects.length);assert.equal(materialDisposals,retained.objects.length);assert.equal(retained.root.parent,null);retained.dispose();assert.equal(geometryDisposals,retained.objects.length);
  const final=slot.display;assert.ok(final);let finalDisposed=0;for(const o of final.objects)o.geometry.addEventListener('dispose',()=>finalDisposed++);slot.dispose();slot.dispose();assert.equal(finalDisposed,final.objects.length);assert.equal(slot.root.children.length,0);await assert.rejects(slot.read(reader('A'),trustA),{code:'Asset'});
  checks.ownedDisposal={oldGeometries:geometryDisposals,oldMaterials:materialDisposals,newGeometries:finalDisposed,slotEmpty:true,HTTPListenerClosed:!network.listening};
  // Given a pending valid native read.
  const late=new display.NativeDisplaySlot();let release:(()=>void)|undefined;const gate=new Promise<void>(r=>{release=r;});const pending=late.read(async n=>{await gate;return reader('A')(n);},trustA);late.dispose();assert.ok(release);release();
  // When completion arrives after disposal.
  await assert.rejects(pending,{code:'Superseded'});
  // Then no disposed slot receives new GPU objects.
  assert.equal(late.display,null);assert.equal(late.root.children.length,0);checks.disposedPendingLoadRejected=true;
  // Given an older native read that completes after a newer valid B read.
  const racing=new display.NativeDisplaySlot();let releaseOld:(()=>void)|undefined;const oldGate=new Promise<void>(r=>{releaseOld=r;});const old=racing.read(async n=>{await oldGate;return reader('A')(n);},trustA);
  // When the newer read commits before the old bytes arrive.
  await racing.read(reader('B'),trustB);const newest=racing.display;assert.ok(releaseOld);releaseOld();await assert.rejects(old,{code:'Superseded'});
  // Then the newer native B display is retained exactly.
  assert.equal(racing.display,newest);assert.equal(newest?.packet.appearance,'B');racing.dispose();checks.supersededLoadRetainsNewest=true;
  // Given an owned live HTTP request that has not returned a manifest.
  let observed:(()=>void)|undefined,connectionClosed:(()=>void)|undefined;const observedRequest=new Promise<void>(r=>{observed=r;}),closedRequest=new Promise<void>(r=>{connectionClosed=r;});
  const hanging=createServer((req,_res)=>{observed?.();req.on('close',()=>connectionClosed?.());});await new Promise<void>(r=>hanging.listen(0,'127.0.0.1',r));const aborting=new display.NativeDisplaySlot();
  try{const addr=hanging.address();assert.ok(addr&&typeof addr==='object');const pendingHTTP=aborting.load({baseUrl:`http://127.0.0.1:${addr.port}`,trust:trustA});const rejectedHTTP=assert.rejects(pendingHTTP,{code:'Asset'});await observedRequest;
    // When the owner is disposed during transport.
    aborting.dispose();await rejectedHTTP;
    // Then its owned request closes and no display/GPU object is committed.
    await Promise.race([closedRequest,new Promise<never>((_r,reject)=>{const timer=setTimeout(()=>reject(new Error('owned HTTP request did not close')),2000);closedRequest.then(()=>clearTimeout(timer),reject);})]);assert.equal(aborting.display,null);assert.equal(aborting.root.children.length,0);checks.disposalAbortsOwnedTransport=true;
  }finally{aborting.dispose();hanging.closeAllConnections();await new Promise<void>((resolve,reject)=>hanging.close(e=>e?reject(e):resolve()));}
  const afterScienceHashes=Object.fromEntries(await Promise.all(scientificNames.map(async name=>[name,sha(await readFile(join(inputs,'scientific',name)))])));assert.deepEqual(afterScienceHashes,beforeScienceHashes);
  checks.immutableScientificInputs={before:beforeScienceHashes,after:afterScienceHashes,objectUnchanged:JSON.stringify(scientificBody)===beforeScience};
  await writeFile(join(evidence,'assertions.json'),JSON.stringify({passed:true,startedAt,finishedAt:new Date().toISOString(),inputHashes:{manifestA:sha(rawA),manifestB:sha(rawB),binaryA:sha(binaryA),binaryB:sha(binaryB)},checks},null,2));
  console.log(JSON.stringify({passed:true,scenario:'actual native Qt display consumer',checks:Object.keys(checks),artifact:join(evidence,'assertions.json')}));
}catch(error){await writeFile(join(evidence,'failure.json'),JSON.stringify({passed:false,startedAt,error:error instanceof Error?{name:error.name,message:error.message,stack:error.stack}:String(error),checks},null,2));throw error;}
finally{slot.dispose();a?.dispose();b?.dispose();}
