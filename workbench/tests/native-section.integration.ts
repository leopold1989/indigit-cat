/** Explicit replay of pinned native geometry; this does not execute Qt or WebGL. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {isAbsolute,join,resolve} from 'node:path';
import * as THREE from 'three';
import {readCanonicalBody} from '../src/geometry-loader.ts';
import type {GeometryTrust} from '../src/geometry-loader.ts';
import {NativeDisplaySlot} from '../src/native-display.ts';
import type {DisplayTrust} from '../src/display-loader.ts';
import {SceneTools} from '../src/scene-tools.ts';

const sha=(value:Uint8Array|string)=>createHash('sha256').update(value).digest('hex');
function required(name:string):string {
  const value=process.env[name];assert.ok(value,`Required explicit environment: ${name}`);return value;
}
function record(value:unknown):Record<string,unknown> {
  assert.ok(value&&typeof value==='object'&&!Array.isArray(value));return Object.fromEntries(Object.entries(value));
}
function text(value:unknown):string {assert.equal(typeof value,'string');if(typeof value!=='string')throw new TypeError('string');return value;}
async function pinned(pathName:string,hashName:string):Promise<{value:Record<string,unknown>;sha256:string}> {
  const file=resolve(required(pathName)),expected=required(hashName);
  assert.match(expected,/^[0-9a-f]{64}$/);
  const raw=await readFile(file);assert.equal(sha(raw),expected,`${pathName} externally pinned bytes`);
  return {value:record(JSON.parse(raw.toString('utf8'))),sha256:expected};
}
function geometryTrust(value:unknown):GeometryTrust {
  const r=record(value);
  return {packageHash:text(r.packageHash),scientificGeometryHash:text(r.scientificGeometryHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function displayTrust(value:unknown):DisplayTrust {
  const r=record(value);
  return {manifestSha256:text(r.manifestSha256),displayAssetHash:text(r.displayAssetHash),sourceInputSha256:text(r.sourceInputSha256)};
}

test('pinned native sections retain the body half-space across sides and rigid poses',async()=>{
  const geometry=await pinned('TASK16_GEOMETRY_ADMISSION','TASK16_GEOMETRY_ADMISSION_SHA256');
  const display=await pinned('TASK16_DISPLAY_ADMISSION','TASK16_DISPLAY_ADMISSION_SHA256');
  assert.equal(geometry.value.schema,'workbench-native-geometry-admission-1');
  assert.equal(display.value.schema,'workbench-native-display-admission-1');
  const geometryRoot=text(geometry.value.assetRoot),displayRoot=text(display.value.assetRoot);
  assert.ok(isAbsolute(geometryRoot)&&isAbsolute(displayRoot),'native asset roots must be absolute');
  const bodyTrust=geometryTrust(geometry.value.trust);
  assert.deepEqual(display.value.body,bodyTrust,'display admission must bind the same canonical geometry');
  const body=await readCanonicalBody(async name=>Uint8Array.from(await readFile(join(geometryRoot,name))),bodyTrust);
  const bodyBefore=sha(JSON.stringify(body));
  const offsets=[.8,.031,.5] as const,results:Record<string,unknown>={};
  let sharedNativeState:Record<string,unknown>|null=null;
  const sharedScenarios=new Map<string,unknown>();

  for(const side of ['A','B'] as const){
    const trust=displayTrust(display.value[side]),directory=join(displayRoot,'payload-'+side);
    const slot=new NativeDisplaySlot(),paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
    const parent=new THREE.Group();parent.add(tools.root);
    try{
      await slot.read(async name=>Uint8Array.from(await readFile(join(directory,name))),trust);
      const native=slot.display;assert.ok(native);
      const packet=native.packet,packetBefore=sha(JSON.stringify(packet));
      assert.equal(packet.engineeringBodyId,body.identity.geometryId);
      assert.equal(packet.surface,'sculpted-scene');
      assert.equal(packet.showStructure,false);
      assert.equal(packet.appearance,side);
      const nativeState={displayGeometryHash:packet.identity.displayGeometryHash,
        displayAssemblyHash:packet.identity.displayAssemblyHash,sourceInputSha256:packet.identity.sourceInputSha256,
        surface:packet.surface,object:packet.object,mode:packet.mode,crankRadians:packet.crankRadians,
        hoodDegrees:packet.hoodDegrees,electric:packet.electric,awd:packet.awd,neutralTrack:packet.neutralTrack,
        showStructure:packet.showStructure,effects:packet.effects,engineeringBodyId:packet.engineeringBodyId};
      if(sharedNativeState)assert.deepEqual(nativeState,sharedNativeState,'A/B must share geometry and native state');
      else sharedNativeState=nativeState;
      tools.attachNativeDisplay(slot);
      for(const id of ['engine','drivetrain','suspension'] as const)tools.setVisibility(id,true);

      const scenarios:Record<string,unknown>={};
      const segmentsByAxis=new Map<number,string>();
      const laneClassification=new Map<string,unknown>();
      for(const pose of ['lane','rotated'] as const){
        tools.root.position.set(pose==='lane'?0:7,side==='A'?2.2:-2.2,pose==='lane'?0:.3);
        tools.root.quaternion.setFromEuler(pose==='lane'
          ? new THREE.Euler(0,0,0) : new THREE.Euler(.17,-.21,.35,'XYZ'));
        for(const axis of [0,1,2] as const)for(const retainPositive of [true,false]){
          const offsetM=offsets[axis],sign=retainPositive?1:-1;
          tools.setSection({axis,offsetM,retainPositive});
          assert.deepEqual(tools.state().section,{axis,offsetM,retainPositive});
          let maxError=0,vertices=0,retained=0,clipped=0,onPlane=0;
          for(let index=0;index<packet.batches.length;index++){
            const batch=packet.batches[index],object=native.objects[index];
            assert.ok(batch&&object,`native batch/object ${index}`);
            const materials=Array.isArray(object.material)?object.material:[object.material];
            assert.equal(materials.length,1);
            const plane=materials[0]?.clippingPlanes?.[0];
            assert.ok(plane instanceof THREE.Plane,`native clipping plane ${index}`);
            assert.equal(materials[0]?.clippingPlanes?.length,1);
            const m=batch.matrix,point=new THREE.Vector3();
            const mx=m[axis],my=m[axis+4],mz=m[axis+8],translation=m[axis+12];
            assert.ok(mx!==undefined&&my!==undefined&&mz!==undefined&&translation!==undefined);
            for(let vertex=0;vertex<batch.vertexCount;vertex++){
              const x=batch.positions[vertex*3],y=batch.positions[vertex*3+1],z=batch.positions[vertex*3+2];
              assert.ok(x!==undefined&&y!==undefined&&z!==undefined);
              const expected=sign*(mx*x+my*y+mz*z+translation-offsetM);
              const actual=plane.distanceToPoint(point.set(x,y,z).applyMatrix4(object.matrixWorld));
              assert.ok(Number.isFinite(expected)&&Number.isFinite(actual),'finite half-space distance');
              maxError=Math.max(maxError,Math.abs(actual-expected));
              if(expected>1e-8){retained++;assert.ok(actual>0);}
              else if(expected< -1e-8){clipped++;assert.ok(actual<0);}
              else onPlane++;
              vertices++;
            }
          }
          assert.ok(vertices>0&&retained>0&&clipped>0,'non-vacuous native half-space');
          assert.ok(maxError<1e-9,`body/world plane disagreement: ${maxError}`);
          const result:Record<string,unknown>={axis,offsetM,retainPositive,vertices,retained,clipped,onPlane,maxError};
          const direction=`${axis}-${retainPositive?'positive':'negative'}`;
          const classification={vertices,retained,clipped,onPlane};
          if(pose==='lane')laneClassification.set(direction,classification);
          else assert.deepEqual(classification,laneClassification.get(direction),'rigid pose changes no body classification');
          if(pose==='lane'){
            const segments=tools.sectionSegments();
            assert.ok(segments.length>0,`visible native triangle intersections for axis ${axis}`);
            assert.ok(segments.every(segment=>segment.every(point=>Math.abs(point[axis]-offsetM)<1e-9)));
            const segmentHash=sha(JSON.stringify(segments));
            if(retainPositive)segmentsByAxis.set(axis,segmentHash);
            else assert.equal(segmentHash,segmentsByAxis.get(axis),'flipping the retained side changes no intersection geometry');
            result.visibleTriangleSegments=segments.length;
            result.segmentSha256=segmentHash;
          }
          const key=`${pose}-${direction}`,comparable={...classification,
            ...(pose==='lane'?{visibleTriangleSegments:result.visibleTriangleSegments,segmentSha256:result.segmentSha256}:{})};
          if(side==='A')sharedScenarios.set(key,comparable);
          else assert.deepEqual(comparable,sharedScenarios.get(key),'A/B geometry and section classifications differ');
          scenarios[key]=result;
        }
      }
      tools.setSection(null);
      assert.ok(native.objects.every(object=>(Array.isArray(object.material)?object.material:[object.material])
        .every(material=>(material.clippingPlanes?.length??0)===0)),'disabling section removes native planes');
      assert.equal(sha(JSON.stringify(packet)),packetBefore,'display packet remains immutable');
      results[side]={trust,batches:packet.batches.length,packetSha256:packetBefore,scenarios};
    }finally{tools.dispose();slot.dispose();paint.dispose();}
  }
  assert.equal(sha(JSON.stringify(body)),bodyBefore,'canonical body remains immutable');
  const evidence=resolve(required('TASK16_SECTION_EVIDENCE'));await mkdir(evidence,{recursive:true});
  await writeFile(join(evidence,'result.json'),JSON.stringify({
    status:'PASS',
    scope:'Pinned native packets, CPU-side Three plane and triangle-section replay; no Qt or WebGL execution.',
    geometryAdmissionSha256:geometry.sha256,displayAdmissionSha256:display.sha256,
    bodyIdentity:body.identity,bodySha256:bodyBefore,sharedNativeState,results,
    actualQtSectionCompared:false,actualWebGLRendered:false,wholeTaskAcceptance:false,scientificValidation:false,
  },null,2)+'\n',{flag:'wx'});
});
