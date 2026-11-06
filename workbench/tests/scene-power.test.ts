import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {SceneTools} from '../src/scene-tools.ts';
import type {CanonicalBody} from '../src/geometry-loader.ts';

test('power arrows retain supplied values and reverse or hide for negative and zero power',()=>{
  const body:CanonicalBody={
    identity:{geometryId:'fixture',packageHash:'a',scientificGeometryHash:'b',sourceInputSha256:'c',assemblyHash:'d',appearanceHash:'e'},
    components:[{id:'closed_body',index:0,role:'body',translationM:[0,0,0],quaternionWxyz:[1,0,0,0]}],
    vertices:[[0,0,0],[1,0,0],[0,1,0]],triangles:[{vertices:[0,1,2],component:0,patch:0}],
    solverReady:false,mapEligible:false,
  };
  const paint=new THREE.MeshPhysicalMaterial(),tools=new SceneTools(body,paint);
  const flow={from:{componentId:'closed_body',localM:[0,0,0]},to:{componentId:'closed_body',localM:[1,0,0]},
    watts:540,sourceIdentity:'unit-run/g9/step1/A/sourcePowerW'} as const;
  const arrow=()=>{
    let result:THREE.ArrowHelper|undefined;
    tools.root.traverse(node=>{if(node instanceof THREE.ArrowHelper)result=node;});
    assert.ok(result);
    return result;
  };
  try{
    tools.setPowerFlow([flow]);
    assert.equal(tools.state().powerFlow[0]?.watts,540);
    assert.equal(arrow().visible,true);
    assert.deepEqual(arrow().position.toArray(),[0,0,0]);
    assert.ok(new THREE.Vector3(0,1,0).applyQuaternion(arrow().quaternion).distanceTo(new THREE.Vector3(1,0,0))<1e-12);
    tools.setPowerFlow([{...flow,watts:-300}]);
    assert.equal(arrow().visible,true);
    assert.deepEqual(arrow().position.toArray(),[1,0,0]);
    assert.ok(new THREE.Vector3(0,1,0).applyQuaternion(arrow().quaternion).distanceTo(new THREE.Vector3(-1,0,0))<1e-12);
    tools.setPowerFlow([{...flow,watts:0}]);
    assert.equal(tools.state().powerFlow[0]?.watts,0);
    assert.equal(arrow().visible,false);
    tools.setPowerFlow([]);
    assert.deepEqual(tools.state().powerFlow,[]);
  }finally{tools.dispose();paint.dispose();}
});
