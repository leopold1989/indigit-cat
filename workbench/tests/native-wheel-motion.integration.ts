/** Pinned packet replay: CPU transforms and picking only, not a Qt or WebGL acceptance test. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {isAbsolute,join,resolve} from 'node:path';
import * as THREE from 'three';
import {readCanonicalBody} from '../src/geometry-loader.ts';
import type {GeometryTrust,PointM} from '../src/geometry-loader.ts';
import type {DisplayBatch,DisplayTrust} from '../src/display-loader.ts';
import {NativeDisplaySlot} from '../src/native-display.ts';
import {SceneTools} from '../src/scene-tools.ts';
import type {NativeWheelMotion,SurfaceAnchor} from '../src/scene-tools.ts';
import {wheelMotionSample} from '../src/ui/telemetry.ts';
import type {NativeRun} from '../src/native-client.ts';

const sha=(value:Uint8Array|string)=>createHash('sha256').update(value).digest('hex');
function required(name:string):string {const value=process.env[name];assert.ok(value,`Required explicit environment: ${name}`);return value;}
function record(value:unknown):Record<string,unknown> {
  assert.ok(value&&typeof value==='object'&&!Array.isArray(value));return Object.fromEntries(Object.entries(value));
}
function text(value:unknown):string {assert.equal(typeof value,'string');if(typeof value!=='string')throw new TypeError('string');return value;}
async function pinned(pathName:string,hashName:string):Promise<{value:unknown;sha256:string}> {
  const file=resolve(required(pathName)),expected=required(hashName);
  assert.match(expected,/^[0-9a-f]{64}$/);const bytes=await readFile(file);
  assert.equal(sha(bytes),expected,`${pathName} externally pinned bytes`);
  return {value:JSON.parse(bytes.toString('utf8')),sha256:expected};
}
function geometryTrust(value:unknown):GeometryTrust {
  const r=record(value);return {packageHash:text(r.packageHash),scientificGeometryHash:text(r.scientificGeometryHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function displayTrust(value:unknown):DisplayTrust {
  const r=record(value);return {manifestSha256:text(r.manifestSha256),displayAssetHash:text(r.displayAssetHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function sourcePoint(batch:DisplayBatch,local:PointM):PointM {
  const [x,y,z]=local,m=batch.matrix;
  return [m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14]];
}
function expectedPoint(point:PointM,pivot:PointM,spin:number,steer:number,explode:number):PointM {
  const [x,y,z]=point.map((n,i)=>n-pivot[i]),cs=Math.cos(spin),ss=Math.sin(spin),ct=Math.cos(steer),st=Math.sin(steer);
  const rx=cs*x+ss*z,rz=-ss*x+cs*z;
  return [pivot[0]+Math.sign(pivot[0])*.10*explode+ct*rx-st*y,
    pivot[1]+Math.sign(pivot[1])*.42*explode+st*rx+ct*y,pivot[2]+rz];
}
function near(actual:readonly number[],expected:readonly number[],message:string):number {
  assert.equal(actual.length,expected.length);
  const error=Math.max(...actual.map((n,i)=>Math.abs(n-expected[i])));
  assert.ok(Number.isFinite(error)&&error<1e-9,`${message}: ${error}`);
  return error;
}

test('pinned native wheels follow accepted angles and retain inspection semantics',async()=>{
  const geometryInput=await pinned('TASK16_GEOMETRY_ADMISSION','TASK16_GEOMETRY_ADMISSION_SHA256');
  const displayInput=await pinned('TASK16_DISPLAY_ADMISSION','TASK16_DISPLAY_ADMISSION_SHA256');
  const runInput=await pinned('TASK16_WHEEL_RUN','TASK16_WHEEL_RUN_SHA256');
  const batchInput=await pinned('TASK16_WHEEL_BATCH','TASK16_WHEEL_BATCH_SHA256');
  const geometry=record(geometryInput.value),display=record(displayInput.value),runData=record(runInput.value);
  assert.equal(geometry.schema,'workbench-native-geometry-admission-1');assert.equal(display.schema,'workbench-native-display-admission-1');
  const geometryRoot=text(geometry.assetRoot),displayRoot=text(display.assetRoot);
  assert.ok(isAbsolute(geometryRoot)&&isAbsolute(displayRoot));
  const bodyTrust=geometryTrust(geometry.trust);assert.deepEqual(display.body,bodyTrust);
  const body=await readCanonicalBody(async name=>Uint8Array.from(await readFile(join(geometryRoot,name))),bodyTrust);
  const bodyBefore=sha(JSON.stringify(body));
  assert.ok(Array.isArray(batchInput.value)&&batchInput.value.length>0);
  const run:NativeRun={job:runData.job,samples:batchInput.value,artifacts:[]};
  const committed=run.samples.at(-1);assert.ok(committed);assert.equal(committed.acceptedStep,150);
  assert.equal(committed.generation,1);assert.equal(committed.model,'legacy');
  const legacy={A:wheelMotionSample(run,'A',committed.acceptedStep),B:wheelMotionSample(run,'B',committed.acceptedStep)};
  for(const id of ['A','B'] as const){
    const side=committed.sides.find(side=>side.id===id),motion=legacy[id];assert.ok(side);assert.equal(motion.kind,'available');
    assert.equal(motion.model,'legacy');assert.equal(motion.frontAngleRad,side.motion.wheelAngleRad);
    assert.equal(motion.rearAngleRad,side.motion.wheelAngleRad);assert.equal(motion.steerAngleRad,0);
    assert.equal(motion.sourceIdentity,run.job.runId+'/g1/step150/'+id+'/wheel-motion');
  }
  assert.notEqual(legacy.A.frontAngleRad,legacy.B.frontAngleRad,'retained native A/B inputs must differ');

  const paint=new THREE.MeshPhysicalMaterial(),harnesses=new Map<'A'|'B',{tools:SceneTools;slot:NativeDisplaySlot;before:string}>();
  const harness=(id:'A'|'B')=>{const value=harnesses.get(id);assert.ok(value);return value;};
  let testedVertices=0,maxError=0;
  const synthetic={
    A:{kind:'available',model:'extended',frontAngleRad:.37,rearAngleRad:-.72,steerAngleRad:.23,sourceIdentity:'synthetic/g2/step4/A/wheel-motion'},
    B:{kind:'available',model:'extended',frontAngleRad:.81,rearAngleRad:-.33,steerAngleRad:-.14,sourceIdentity:'synthetic/g2/step4/B/wheel-motion'},
  } as const;
  try{
    for(const id of ['A','B'] as const){
      const slot=new NativeDisplaySlot(),tools=new SceneTools(body,paint),directory=join(displayRoot,'payload-'+id);
      harnesses.set(id,{tools,slot,before:''});
      await slot.read(async name=>Uint8Array.from(await readFile(join(directory,name))),displayTrust(display[id]));
      assert.ok(slot.display);assert.equal(slot.display.packet.appearance,id);harness(id).before=sha(JSON.stringify(slot.display.packet));
      tools.attachNativeDisplay(slot);tools.root.position.set(4,id==='A'?2.2:-2.2,.3);
      tools.root.quaternion.setFromEuler(new THREE.Euler(.17,-.21,.35,'XYZ'));
      tools.setWheelMotion(synthetic[id]);
    }

    for(const explode of [0,.5,1]){
      for(const id of ['A','B'] as const){
        const {tools,slot}=harness(id),native=slot.display;assert.ok(native);
        tools.setExplode(explode);tools.root.updateWorldMatrix(true,true);
        const inverse=tools.root.matrixWorld.clone().invert();
        for(let i=0;i<native.packet.batches.length;i++){
          const batch=native.packet.batches[i],object=native.objects[i];assert.ok(batch&&object);
          if(!batch.instance)continue;
          const component=body.components.find(c=>c.id==='tyre_'+batch.instance);assert.ok(component);
          const front=batch.instance.startsWith('F'),spin=front?synthetic[id].frontAngleRad:synthetic[id].rearAngleRad;
          const steer=front?synthetic[id].steerAngleRad:0,matrix=inverse.clone().multiply(object.matrixWorld);
          for(let index=0;index<batch.vertexCount;index++){
            const local:PointM=[batch.positions[index*3],batch.positions[index*3+1],batch.positions[index*3+2]];
            const expected=expectedPoint(sourcePoint(batch,local),component.translationM,spin,steer,explode);
            const actual=new THREE.Vector3(...local).applyMatrix4(matrix).toArray();
            maxError=Math.max(maxError,near(actual,expected,id+' '+batch.instance));testedVertices++;
          }
        }
        for(const instance of ['FL','FR','RL','RR']){
          const component=body.components.find(c=>c.id==='tyre_'+instance);assert.ok(component);
          const group=native.root.getObjectByName(instance);assert.ok(group);
          const pivot=new THREE.Vector3(...component.translationM).applyQuaternion(group.quaternion).add(group.position).toArray();
          near(pivot,expectedPoint(component.translationM,component.translationM,0,0,explode),id+' pivot '+instance);
        }
      }
    }
    assert.equal(testedVertices,2*3*49928);

    const a=harness('A').tools,b=harness('B').tools,beforeB=JSON.stringify(b.state().wheelMotion);
    a.setWheelMotion(legacy.A);assert.equal(JSON.stringify(b.state().wheelMotion),beforeB,'A update must not affect B');
    b.setWheelMotion(legacy.B);
    for(const id of ['A','B'] as const){
      const {tools,slot}=harness(id),native=slot.display;assert.ok(native);
      const motion=legacy[id];assert.equal(motion.kind,'available');tools.setExplode(0);
      const group=native.root.getObjectByName('FL');assert.ok(group);
      near([group.quaternion.w,group.quaternion.x,group.quaternion.y,group.quaternion.z],
        [Math.cos(motion.frontAngleRad/2),0,Math.sin(motion.frontAngleRad/2),0],id+' actual legacy angle');
      tools.setHotspots(true);
      for(const axis of [0,1,2] as const)for(const retainPositive of [true,false]){
        const offsetM=[1.4,.86,.35][axis],sign=retainPositive?1:-1;tools.setSection({axis,offsetM,retainPositive});
        tools.root.updateWorldMatrix(true,true);
        for(let i=0;i<native.packet.batches.length;i++){
          const batch=native.packet.batches[i],object=native.objects[i];assert.ok(batch&&object);if(!batch.instance)continue;
          const component=body.components.find(c=>c.id==='tyre_'+batch.instance);assert.ok(component);
          const local:PointM=[batch.positions[0],batch.positions[1],batch.positions[2]];
          const expected=expectedPoint(sourcePoint(batch,local),component.translationM,motion.frontAngleRad,0,0);
          const material=Array.isArray(object.material)?object.material[0]:object.material,plane=material?.clippingPlanes?.[0];
          assert.ok(plane instanceof THREE.Plane);
          const actual=plane.distanceToPoint(new THREE.Vector3(...local).applyMatrix4(object.matrixWorld));
          assert.ok(Math.abs(actual-sign*(expected[axis]-offsetM))<1e-9,'rotated wheel clipping plane');
        }
      }
      tools.setSection(null);
    }

    const {tools,slot,before}=harness('A'),native=slot.display;assert.ok(native);
    tools.setWheelMotion(synthetic.A);tools.setExplode(0);
    for(const group of native.packet.groups)if(group.id!=='wheels'&&group.status!=='unavailable')tools.setVisibility(group.id,false);
    for(const instance of ['FR','RL','RR'] as const)tools.setVisibility('tyre_'+instance,false);
    tools.root.updateWorldMatrix(true,true);
    let target:THREE.Vector3|null=null,normal:THREE.Vector3|null=null;
    for(let i=0;i<native.packet.batches.length&&!target;i++){
      const batch=native.packet.batches[i],object=native.objects[i];
      if(!batch||!(object instanceof THREE.Mesh)||batch.instance!=='FL'||!object.visible||batch.indices.length<3)continue;
      const points=batch.indices.slice(0,3).map(index=>new THREE.Vector3(batch.positions[index*3],batch.positions[index*3+1],batch.positions[index*3+2]).applyMatrix4(object.matrixWorld));
      const [p,q,r]=points;if(!p||!q||!r)continue;
      const n=q.clone().sub(p).cross(r.clone().sub(p));if(n.length()<1e-8)continue;
      target=p.clone().add(q).add(r).multiplyScalar(1/3);normal=n.normalize();
    }
    assert.ok(target&&normal,'visible nondegenerate FL triangle');
    const camera=new THREE.PerspectiveCamera(35,1,.01,20);
    camera.position.copy(target).addScaledVector(normal,2);camera.up.set(0,0,1);
    if(Math.abs(normal.z)>.95)camera.up.set(0,1,0);
    camera.lookAt(target);camera.updateMatrixWorld(true);
    const picked=tools.pick([0,0],camera);assert.ok(picked);assert.equal(picked.componentId,'tyre_FL');
    const hotspot=tools.hotspots().find(h=>h.id==='tyre_FL'&&h.visible);assert.ok(hotspot);
    const pickedBatch=native.packet.batches[picked.nativeBatch??-1];assert.ok(pickedBatch);
    const point=sourcePoint(pickedBatch,picked.localM),other=hotspot.sourceM;
    const measurement=tools.measure(picked,hotspot.anchor);
    near([measurement.distanceM],[Math.hypot(...point.map((v,i)=>v-other[i]))],'original binary64 measurement');
    const beforeDistance=measurement.distanceM;
    tools.setPowerFlow([{from:hotspot.anchor,to:picked,watts:100,sourceIdentity:'synthetic-power'}]);
    tools.setWheelMotion({...synthetic.A,frontAngleRad:-.9});
    assert.equal(tools.state().measurement?.distanceM,beforeDistance,'original geometry distance is not a displayed ruler length');
    const movedHotspot=tools.hotspots().find(h=>h.id==='tyre_FL'&&h.visible);assert.ok(movedHotspot);
    let arrow:THREE.ArrowHelper|undefined;
    tools.root.traverse(node=>{if(node instanceof THREE.ArrowHelper&&node.userData.sourceIdentity==='synthetic-power')arrow=node;});
    assert.ok(arrow);near(arrow.position.toArray(),movedHotspot.displayM,'power endpoint follows rotated hotspot');
    assert.notDeepEqual(hotspot.displayM,movedHotspot.displayM,'hotspot follows wheel');

    const available=tools.state().wheelMotion;
    assert.throws(()=>tools.setWheelMotion({...synthetic.A,frontAngleRad:NaN}),{code:'Transform'});
    assert.deepEqual(tools.state().wheelMotion,available,'invalid angle must not partially commit');
    tools.setWheelMotion({kind:'unavailable',reason:'selected side absent'});
    assert.equal(tools.state().wheelMotion.kind,'unavailable');
    const front=native.root.getObjectByName('FL');assert.ok(front);
    near([front.quaternion.w,front.quaternion.x,front.quaternion.y,front.quaternion.z],[1,0,0,0],'unavailable clears stale rotation');
    assert.equal(sha(JSON.stringify(native.packet)),before,'native input packet is immutable');

    const replacement=new NativeDisplaySlot();
    await replacement.read(async name=>Uint8Array.from(await readFile(join(displayRoot,'payload-A',name))),displayTrust(display.A));
    tools.setWheelMotion(synthetic.A);tools.attachNativeDisplay(replacement);
    const reloaded=replacement.display?.root.getObjectByName('FL');assert.ok(reloaded);
    assert.deepEqual(tools.state().wheelMotion,synthetic.A);
    assert.notEqual(reloaded.quaternion.y,0,'reloaded native packet receives current motion');

    for(const id of ['A','B'] as const){
      const {slot,before}=harness(id);
      if(slot.display)assert.equal(sha(JSON.stringify(slot.display.packet)),before,'native input packet is immutable');
    }
    assert.equal(sha(JSON.stringify(body)),bodyBefore,'canonical body is immutable');
    const output=resolve(required('TASK16_WHEEL_EVIDENCE'));await mkdir(output,{recursive:true});
    await writeFile(join(output,'result.json'),JSON.stringify({
      status:'PASS',scope:'CPU replay of pinned native geometry, retained legacy samples and synthetic extended angles; no Qt/WebGL execution.',
      geometryAdmissionSha256:geometryInput.sha256,displayAdmissionSha256:displayInput.sha256,
      nativeRunSha256:runInput.sha256,nativeBatchSha256:batchInput.sha256,
      retainedNativeRunId:run.job.runId,retainedNativeGeneration:committed.generation,retainedNativeStep:committed.acceptedStep,
      legacy,synthetic,testedVertices,maxBodyCoordinateDifferenceM:maxError,
      actualQtCompared:false,actualWebGLRendered:false,wholeTaskAcceptance:false,scientificValidation:false,
    },null,2)+'\n',{flag:'wx'});
  }finally{for(const entry of harnesses.values()){entry.tools.dispose();entry.slot.dispose();}paint.dispose();}
});
