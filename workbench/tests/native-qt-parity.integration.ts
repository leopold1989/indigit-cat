/** Bounded Qt/Three comparison of one pinned sample and display packet, not pixel or Task16 acceptance. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {isAbsolute,join,resolve} from 'node:path';
import * as THREE from 'three';
import {componentId,readCanonicalBody} from '../src/geometry-loader.ts';
import type {GeometryTrust,PointM} from '../src/geometry-loader.ts';
import type {DisplayTrust} from '../src/display-loader.ts';
import {NativeDisplaySlot} from '../src/native-display.ts';
import {SceneTools} from '../src/scene-tools.ts';
import type {SurfaceAnchor} from '../src/scene-tools.ts';

const hash=(raw:Uint8Array)=>createHash('sha256').update(raw).digest('hex');
function required(name:string):string {
  const value=process.env[name];assert.ok(value,`Required explicit environment: ${name}`);return value;
}
function object(value:unknown):Record<string,unknown> {
  assert.ok(value&&typeof value==='object'&&!Array.isArray(value),'expected object');
  return Object.fromEntries(Object.entries(value));
}
function array(value:unknown):unknown[] {assert.ok(Array.isArray(value),'expected array');return value;}
function text(value:unknown):string {assert.equal(typeof value,'string');if(typeof value!=='string')throw new TypeError('string');return value;}
function numeric(value:unknown):number {
  assert.equal(typeof value,'number');if(typeof value!=='number'||!Number.isFinite(value))throw new TypeError('finite number');return value;
}
function numbers(value:unknown,length:number):number[] {
  const result=array(value).map(numeric);assert.equal(result.length,length);return result;
}
function point(value:unknown):PointM {
  const [x,y,z]=numbers(value,3);assert.ok(x!==undefined&&y!==undefined&&z!==undefined);return [x,y,z];
}
async function pinned(name:string):Promise<{path:string;raw:Buffer;sha256:string}> {
  const path=resolve(required(name)),expected=required(name+'_SHA256'),raw=await readFile(path);
  assert.match(expected,/^[0-9a-f]{64}$/);assert.equal(hash(raw),expected,`${name} externally pinned bytes`);
  return {path,raw,sha256:expected};
}
function json(raw:Uint8Array):unknown {return JSON.parse(Buffer.from(raw).toString('utf8'));}
function geometryTrust(value:unknown):GeometryTrust {
  const r=object(value);return {packageHash:text(r.packageHash),scientificGeometryHash:text(r.scientificGeometryHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function displayTrust(value:unknown):DisplayTrust {
  const r=object(value);return {manifestSha256:text(r.manifestSha256),displayAssetHash:text(r.displayAssetHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function pngSize(raw:Buffer):number[] {
  assert.ok(raw.length>=45&&raw.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])));
  assert.equal(raw.toString('ascii',12,16),'IHDR');
  const size=[raw.readUInt32BE(16),raw.readUInt32BE(20)];assert.ok(size.every(n=>n>0));return size;
}
function near(a:readonly number[],b:readonly number[],label:string):number {
  assert.equal(a.length,b.length,label);const error=Math.max(...a.map((value,i)=>Math.abs(value-(b[i]??NaN))));
  assert.ok(Number.isFinite(error)&&error<1e-10,`${label}: ${error}`);return error;
}
function quaternionMatrix(transform:Record<string,unknown>):THREE.Matrix4 {
  const [x,y,z]=numbers(transform.translationM,3),[w,qx,qy,qz]=numbers(transform.quaternionWxyz,4);
  assert.ok(x!==undefined&&y!==undefined&&z!==undefined&&w!==undefined&&qx!==undefined&&qy!==undefined&&qz!==undefined);
  return new THREE.Matrix4().compose(new THREE.Vector3(x,y,z),new THREE.Quaternion(qx,qy,qz,w),new THREE.Vector3(1,1,1));
}

test('one committed legacy sample uses the same Qt packet and Three transforms',async()=>{
  const [geometryFile,displayFile,inputFile,batchFile,qtFile,threeFile,qtPng,threePng,
    qtPlainPng,threePlainPng,threePlainFile,webglDeltaFile]=await Promise.all([
    pinned('TASK16_GEOMETRY_ADMISSION'),pinned('TASK16_DISPLAY_ADMISSION'),pinned('TASK16_MATCHED_STATE'),
    pinned('TASK16_MATCHED_BATCH'),pinned('TASK16_QT_CAPTURE'),pinned('TASK16_THREE_CAPTURE'),
    pinned('TASK16_QT_PNG'),pinned('TASK16_THREE_PNG'),pinned('TASK16_QT_UNSECTIONED_PNG'),
    pinned('TASK16_THREE_UNSECTIONED_PNG'),pinned('TASK16_THREE_UNSECTIONED_CAPTURE'),pinned('TASK16_WEBGL_CLIP_DELTA'),
  ]);
  const geometry=object(json(geometryFile.raw)),display=object(json(displayFile.raw)),input=object(json(inputFile.raw)),
    qt=object(json(qtFile.raw)),three=object(json(threeFile.raw)),batch=array(json(batchFile.raw));
  assert.equal(geometry.schema,'workbench-native-geometry-admission-1');assert.equal(display.schema,'workbench-native-display-admission-1');
  assert.equal(input.schema,'task16-qt-matched-state-1');assert.equal(qt.schema,'task16-qt-matched-capture-1');
  const source=object(input.source),motion=object(input.motion),inputDisplay=object(input.display),qtPacket=object(qt.packet);
  assert.equal(source.model,'legacy');assert.equal(source.powertrain,'combustion');assert.equal(source.batchSha256,batchFile.sha256);
  assert.equal(qt.inputSha256,inputFile.sha256);assert.deepEqual(qt.source,source);assert.deepEqual(qt.motion,motion);
  const sample=batch.map(object).find(row=>row.generation===source.generation&&row.acceptedStep===source.step);
  assert.ok(sample);assert.equal(sample.model,'legacy');assert.equal(sample.status,'completed');assert.equal(qt.snapshotStatus,'completed');
  const side=array(sample.sides).map(object).find(value=>value.id==='A');
  assert.ok(side);assert.equal(side.powertrain,source.powertrain);
  const nativeMotion=object(side.motion),negativeZeroFields=Object.entries(nativeMotion)
    .filter(([,value])=>Object.is(value,-0)).map(([name])=>name).sort();
  const jsonMotion=Object.fromEntries(Object.entries(nativeMotion).map(([name,value])=>[name,Object.is(value,-0)?0:value]));
  assert.deepEqual(jsonMotion,motion);assert.deepEqual(input.motionNegativeZeroFields,negativeZeroFields);
  assert.deepEqual(qt.motionNegativeZeroFields,negativeZeroFields);
  const fieldOrder=array(qt.motionFieldOrder).map(text),ordered=Buffer.alloc(fieldOrder.length*8);
  assert.deepEqual([...fieldOrder].sort(),Object.keys(nativeMotion).sort());
  fieldOrder.forEach((name,index)=>ordered.writeDoubleLE(numeric(nativeMotion[name]),index*8));
  assert.equal(qt.motionBinary64LittleEndianSha256,hash(ordered),'actual Qt snapshot fields must match all native binary64 values');
  const a=object(three.A),native=object(a.nativeDisplay),identity=object(native.identity),wheel=object(a.wheelMotion);
  const expectedSource=`${text(source.runId)}/g${numeric(source.generation)}/step${numeric(source.step)}/A/wheel-motion`;
  assert.equal(wheel.kind,'available');assert.equal(wheel.model,'legacy');assert.equal(wheel.sourceIdentity,expectedSource);
  assert.equal(wheel.frontAngleRad,motion.wheelAngleRad);assert.equal(wheel.rearAngleRad,motion.wheelAngleRad);assert.equal(wheel.steerAngleRad,0);
  assert.equal(identity.manifestSha256,inputDisplay.manifestSha256);assert.equal(qtPacket.manifestSha256,inputDisplay.manifestSha256);
  assert.equal(qtPacket.binarySha256,inputDisplay.binarySha256);assert.equal(qtPacket.sourceInputSha256,inputDisplay.sourceInputSha256);
  assert.equal(identity.sourceInputSha256,inputDisplay.sourceInputSha256);
  assert.equal(three.geometryHash,inputDisplay.scientificGeometryHash);
  const actualDisplay=object(qt.actualDisplay),inspection=object(actualDisplay.section),section=object(a.section);
  assert.equal(actualDisplay.sculptedBody,true);assert.equal(actualDisplay.electric,false);
  assert.equal(actualDisplay.neutralBody,true);assert.equal(actualDisplay.showStructure,true);
  assert.deepEqual(section,input.section);assert.equal(inspection.section,true);assert.equal(inspection.sectionAxis,section.axis);
  assert.equal(inspection.sectionOffsetM,section.offsetM);assert.equal(inspection.sectionRetainPositive,section.retainPositive);
  assert.equal(qt.snapshotBytesUnchanged,true);assert.equal(qt.scientificStatus,'unvalidated');
  const plainThree=object(json(threePlainFile.raw)),plainA=object(plainThree.A),plainB=object(plainThree.B),
    threeB=object(three.B),webglDelta=object(json(webglDeltaFile.raw)),qtDelta=object(qt.renderSectionExperiment);
  assert.equal(plainA.section,null);assert.equal(plainB.section,null);
  assert.deepEqual(plainThree.camera,three.camera);assert.deepEqual(plainThree.poses,three.poses);
  assert.equal(plainThree.geometryHash,three.geometryHash);
  for(const [plain,cut] of [[plainA,a],[plainB,threeB]]){
    assert.ok(plain&&cut);assert.deepEqual(plain.wheelMotion,cut.wheelMotion);
    const plainDisplay=object(plain.nativeDisplay),cutDisplay=object(cut.nativeDisplay);
    for(const key of ['groups','transforms','visibleBatchCount'])assert.deepEqual(plainDisplay[key],cutDisplay[key],key);
  }
  assert.equal(qtDelta.unsectionedPngSha256,qtPlainPng.sha256);assert.equal(qtDelta.rgbThreshold,16);
  assert.ok(numeric(qtDelta.changedPixels)>=100);assert.equal(webglDelta.rgbThreshold,16);
  assert.ok(numeric(webglDelta.changedPixels)>=100);
  assert.equal(webglDelta.sectionedPngSha256,threePng.sha256);
  assert.equal(webglDelta.unsectionedPngSha256,threePlainPng.sha256);

  const geometryRoot=text(geometry.assetRoot),displayRoot=text(display.assetRoot);
  assert.ok(isAbsolute(geometryRoot)&&isAbsolute(displayRoot));assert.deepEqual(display.body,geometry.trust);
  const body=await readCanonicalBody(async name=>Uint8Array.from(await readFile(join(geometryRoot,name))),geometryTrust(geometry.trust));
  const slot=new NativeDisplaySlot(),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  try{
    await slot.read(async name=>Uint8Array.from(await readFile(join(displayRoot,'payload-A',name))),displayTrust(display.A));
    const packet=slot.display?.packet;assert.ok(packet);assert.equal(packet.identity.manifestSha256,inputDisplay.manifestSha256);
    assert.equal(packet.identity.displayGeometryHash,inputDisplay.binarySha256);
    assert.equal(packet.batches.length,qtPacket.batchCount);assert.equal(packet.batches.length,native.batchCount);
    const counts=object(qtPacket.canonicalBatchCounts),groups=array(native.groups).map(object);
    for(const group of groups){
      const id=text(group.id),actual=packet.batches.filter(b=>b.canonicalPart===id).length;
      assert.equal(group.batchCount,actual,id+' Three packet batch count');assert.equal(counts[id]??0,actual,id+' Qt-linked packet batch count');
    }
    assert.deepEqual(groups.filter(g=>g.status==='merged').map(g=>g.id).sort(),['aeroTrim','cabin']);
    tools.attachNativeDisplay(slot);
    for(const id of ['engine','drivetrain','suspension'] as const)tools.setVisibility(id,true);
    tools.setWheelMotion({kind:'available',model:'legacy',frontAngleRad:numeric(motion.wheelAngleRad),
      rearAngleRad:numeric(motion.wheelAngleRad),steerAngleRad:0,sourceIdentity:expectedSource});
    tools.setSection({axis:0,offsetM:.8,retainPositive:true});
    const actualTransforms=array(native.transforms).map(object),qtParts=array(object(qt.partState).parts).map(object);
    const row=(owner:string,instance='')=>{
      const found=qtParts.find(p=>p.canonicalPart===owner&&p.instance===instance);assert.ok(found,owner+' '+instance);return found;
    };
    const transform=(owner:string,instance='')=>{
      const found=actualTransforms.find(p=>p.owner===owner&&p.instance===instance);assert.ok(found,owner+' '+instance);return found;
    };
    let maxMatrixDifference=0;
    for(const owner of ['body','interior','engine','drivetrain','suspension']){
      const expected=numbers(row(owner).matrix,16),observed=quaternionMatrix(transform(owner)).toArray();
      maxMatrixDifference=Math.max(maxMatrixDifference,near(observed,expected,'owner '+owner));
    }
    for(const id of ['FL','FR','RL','RR']){
      const expected=numbers(row('wheels',id).matrix,16),observed=quaternionMatrix(transform('wheels',id)).toArray();
      maxMatrixDifference=Math.max(maxMatrixDifference,near(observed,expected,'wheel '+id));
      const incorrect=[...observed];incorrect[12]=(incorrect[12]??0)+.001;
      assert.throws(()=>near(incorrect,expected,'deliberately different transform'));
    }
    const pose=new THREE.Matrix4().fromArray(numbers(object(three.poses).A,16));
    const spatial=object(side.spatial),position=point(spatial.positionM),posePosition=new THREE.Vector3().setFromMatrixPosition(pose);
    near(posePosition.toArray(),[position[0],position[1]+2.2,position[2]],'disclosed A comparison lane');
    tools.root.matrix.copy(pose);tools.root.matrixAutoUpdate=false;tools.root.updateWorldMatrix(true,true);
    const live=slot.display;assert.ok(live);
    let comparedVertices=0,maxWorldDifference=0,retained=0,removed=0;
    for(let i=0;i<packet.batches.length;i++){
      const item=packet.batches[i],mesh=live.objects[i];assert.ok(item&&mesh);
      const rowId=item.owner==='wheels'?row('wheels',item.instance):row(item.owner),
        qtMatrix=new THREE.Matrix4().fromArray(numbers(rowId.matrix,16)),
        sourceMatrix=new THREE.Matrix4().fromArray([...item.matrix]);
      for(const index of new Set([0,Math.floor(item.vertexCount/2),item.vertexCount-1])){
        const x=item.positions[3*index],y=item.positions[3*index+1],z=item.positions[3*index+2];
        assert.ok(x!==undefined&&y!==undefined&&z!==undefined);
        const local=new THREE.Vector3(x,y,z),bodyPoint=local.clone().applyMatrix4(sourceMatrix).applyMatrix4(qtMatrix),
          world=bodyPoint.clone().applyMatrix4(pose),observed=local.clone().applyMatrix4(mesh.matrixWorld);
        maxWorldDifference=Math.max(maxWorldDifference,near(observed.toArray(),world.toArray(),'world vertex '+i));
        if(bodyPoint.x>=.8)retained++;else removed++;
        comparedVertices++;
      }
    }
    assert.ok(retained>0&&removed>0,'the chosen section must exercise both half-spaces');
    const measurement=object(qt.sourceMeasurement),anchors=array(measurement.measureAnchors).map(object);
    assert.equal(anchors.length,2);
    const toAnchor=(entry:Record<string,unknown>):SurfaceAnchor=>{
      assert.equal(entry.canonicalPart,'wheels');
      const id=componentId('tyre_'+text(entry.instance)),component=body.components.find(c=>c.id===id);assert.ok(component);
      const [w,x,y,z]=component.quaternionWxyz;
      const local=new THREE.Vector3(...point(entry.source)).sub(new THREE.Vector3(...component.translationM))
        .applyQuaternion(new THREE.Quaternion(x,y,z,w).invert()).toArray();
      return {componentId:id,localM:point(local)};
    };
    const first=anchors[0],second=anchors[1];assert.ok(first&&second);
    const threeMeasurement=tools.measure(toAnchor(first),toAnchor(second));
    near([threeMeasurement.distanceM],[numeric(measurement.measureDistanceM)],'same source hotspot distance');
    assert.equal(threeMeasurement.authority,'canonical-binary64');
    const qtSize=pngSize(qtPng.raw),threeSize=pngSize(threePng.raw),viewport=object(qt.viewport);
    assert.deepEqual(pngSize(qtPlainPng.raw),qtSize);assert.deepEqual(pngSize(threePlainPng.raw),threeSize);
    assert.deepEqual(webglDelta.viewport,threeSize);
    assert.equal(viewport.pngSha256,qtPng.sha256);assert.ok(qtSize[0]&&qtSize[1]&&threeSize[0]&&threeSize[1]);
    const evidence=resolve(required('TASK16_PARITY_EVIDENCE'));await mkdir(evidence,{recursive:true});
    await writeFile(join(evidence,'result.json'),JSON.stringify({
      status:'PASS',scope:'one actual Qt VehicleScene capture and one same-frame shipping Three capture at the same admitted packet, native sample and X section; CPU transform/point comparison and separate bounded regional pixel-change evidence',
      source,inputs:{geometryAdmission:geometryFile.sha256,displayAdmission:displayFile.sha256,state:inputFile.sha256,
        nativeBatch:batchFile.sha256,qtState:qtFile.sha256,threeState:threeFile.sha256,qtPng:qtPng.sha256,threePng:threePng.sha256,
        qtUnsectionedPng:qtPlainPng.sha256,threeUnsectionedPng:threePlainPng.sha256,
        threeUnsectionedState:threePlainFile.sha256,webglClipDelta:webglDeltaFile.sha256},
      packetBatchCount:packet.batches.length,comparedVertices,retained,removed,maxMatrixDifference,maxWorldDifferenceM:maxWorldDifference,
      sourceHotspotDistanceM:threeMeasurement.distanceM,qtPngSize:qtSize,threePngSize:threeSize,
      sectionPixelDeltas:{qt:qtDelta,three:webglDelta},
      qtCamera:qt.camera,threeCamera:three.camera,
      limitations:['Camera, projection, layout, shading and image pixels are not matched.',
        'Qt partState bounds/counts use the generic diagnostics and are not treated as actual sculpted draw counts.',
        'Each renderer shows a controlled regional pixel change; this is not complete GPU clipping conformance.',
        'The hotspot comparison uses shared original coordinates, not two identical surface-ray picks.',
        'Packet counts are from the Qt-linked producer and Three admission, not a GPU draw-call census.',
        'The Qt capture uses the real VehicleScene widget in a test host, not the complete main window.',
        'This is not full Task16, deployment, independent review or scientific validation.'],
    },null,2)+'\n',{flag:'wx'});
  }finally{tools.dispose();slot.dispose();paint.dispose();}
});
