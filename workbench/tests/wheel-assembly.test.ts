import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {hubQuaternionWxyz, knuckleCounterMatrix, wheelAboutCenter, wheelCenterFor} from '../src/studio-motion.ts';

const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function apply(matrix: readonly number[], point: readonly [number, number, number]): [number, number, number] {
  const [x, y, z] = point;
  return [
    (matrix[0] ?? 0) * x + (matrix[4] ?? 0) * y + (matrix[8] ?? 0) * z + (matrix[12] ?? 0),
    (matrix[1] ?? 0) * x + (matrix[5] ?? 0) * y + (matrix[9] ?? 0) * z + (matrix[13] ?? 0),
    (matrix[2] ?? 0) * x + (matrix[6] ?? 0) * y + (matrix[10] ?? 0) * z + (matrix[14] ?? 0),
  ];
}

function wheelBatch(role: string, instance: 'FL' | 'FR' | 'RL' | 'RR'): DisplayBatch {
  return {
    nativeMaterial: {assemblyRole: role, materialPart: 'original-sculpted-fastback-visual-v1/' + role, materialSolid: 1, constructionInstance: '', constructionCell: ''},
    component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance,
    source: 'src/model_studio.cpp#wheel', primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3, matrix: identity,
    rgba: [0.52, 0.57, 0.60, 1], specular: [0.2, 0.2, 0.2, 1], materialClass: 'native-fixed', shininess: 40,
    lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 0.1, 0, 0, 0, 0.1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
  };
}

test('wheel roles keep separate objects when the material matches', () => {
  const packet = {batches: [
    wheelBatch('wheel-rotor', 'FR'),
    wheelBatch('wheel-caliper', 'FR'),
    wheelBatch('wheel-tread', 'FR'),
    wheelBatch('wheel-tyre', 'FR'),
    wheelBatch('wheel-rotor', 'FR'),
  ]} as unknown as NativeDisplayPacket;
  const assembly = assembleStudio(packet);
  const fr = assembly.root.getObjectByName('wheels')?.children.filter(child => child.userData.instance === 'FR') ?? [];
  const roles = fr.map(child => String(child.userData.assemblyRole)).sort();
  assert.deepEqual(roles, ['wheel-caliper', 'wheel-rotor', 'wheel-tread', 'wheel-tyre']);
  assert.equal(fr.find(child => child.userData.assemblyRole === 'wheel-caliper')?.userData.motion, 'knuckle');
  assert.equal(fr.find(child => child.userData.assemblyRole === 'wheel-tread')?.userData.detail, 'near');
  assert.equal(fr.find(child => child.userData.assemblyRole === 'wheel-rotor')?.userData.motion, '');
  assert.equal(fr.find(child => child.userData.assemblyRole === 'wheel-rotor')?.userData.detail, '');
  disposeAssembly(assembly);
});

test('steer 0.25 rad and spin 0 to 1.2 rad keep the caliper off the rotor', () => {
  const steer = 0.25;
  const pose = (instance: 'FR' | 'RR', role: 'wheel-caliper' | 'wheel-rotor', spin: number, steerAngle: number) => {
    const front = instance.startsWith('F');
    const appliedSteer = front ? steerAngle : 0;
    const appliedSpin = role === 'wheel-caliper' ? 0 : spin;
    return wheelAboutCenter(wheelCenterFor(instance), appliedSteer, appliedSpin, identity);
  };
  const center = wheelCenterFor('FR');
  const sample: [number, number, number] = [center[0] + 0.11, center[1], center[2] + 0.05];
  const caliperRest = apply(pose('FR', 'wheel-caliper', 0, steer), sample);
  const caliperSpun = apply(pose('FR', 'wheel-caliper', 1.2, steer), sample);
  assert.ok(Math.hypot(caliperRest[0] - caliperSpun[0], caliperRest[1] - caliperSpun[1], caliperRest[2] - caliperSpun[2]) < 1e-9);
  const rotorRest = apply(pose('FR', 'wheel-rotor', 0, steer), sample);
  const rotorSpun = apply(pose('FR', 'wheel-rotor', 1.2, steer), sample);
  assert.ok(Math.hypot(rotorRest[0] - rotorSpun[0], rotorRest[2] - rotorSpun[2]) > 1e-3);
  const rear = wheelCenterFor('RR');
  const rearSample: [number, number, number] = [rear[0], rear[1] + 0.04, rear[2] + 0.08];
  const rearHeld = apply(pose('RR', 'wheel-caliper', 1.2, steer), rearSample);
  const rearStill = apply(wheelAboutCenter(rear, 0, 0, identity), rearSample);
  assert.ok(Math.hypot(rearHeld[0] - rearStill[0], rearHeld[1] - rearStill[1], rearHeld[2] - rearStill[2]) < 1e-12);
  const frontStraight = apply(pose('FR', 'wheel-caliper', 0, 0), sample);
  assert.ok(Math.hypot(caliperRest[0] - frontStraight[0], caliperRest[1] - frontStraight[1], caliperRest[2] - frontStraight[2]) > 1e-4);
  const unavailable = apply(wheelAboutCenter(center, 0, 0, identity), sample);
  assert.ok(Math.hypot(unavailable[0] - frontStraight[0], unavailable[1] - frontStraight[1], unavailable[2] - frontStraight[2]) < 1e-12);
  const [w, x, y, z] = hubQuaternionWxyz(steer, 1.2);
  const pivot = new THREE.Vector3(...center);
  const group = new THREE.Group();
  group.quaternion.set(x, y, z, w);
  group.position.copy(pivot).sub(pivot.clone().applyQuaternion(group.quaternion));
  const caliper = new THREE.Object3D();
  caliper.matrixAutoUpdate = false;
  caliper.matrix.fromArray(knuckleCounterMatrix(center, 1.2));
  group.add(caliper);
  group.updateWorldMatrix(true, true);
  const world = new THREE.Vector3(...sample).applyMatrix4(caliper.matrixWorld);
  const steeredOnly = apply(wheelAboutCenter(center, steer, 0, identity), sample);
  assert.ok(Math.hypot(world.x - steeredOnly[0], world.y - steeredOnly[1], world.z - steeredOnly[2]) < 1e-8);
});
