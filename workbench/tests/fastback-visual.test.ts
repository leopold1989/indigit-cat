import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {applyReviewFinish, assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {FASTBACK_STUDIO_ANCHORS, hoodMatrix, hubQuaternionWxyz, knuckleCounterMatrix, matricesMatch, wheelAboutCenter, wheelCenterFor} from '../src/studio-motion.ts';

const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function apply(matrix: readonly number[], point: readonly [number, number, number]): [number, number, number] {
  const [x, y, z] = point;
  return [
    (matrix[0] ?? 0) * x + (matrix[4] ?? 0) * y + (matrix[8] ?? 0) * z + (matrix[12] ?? 0),
    (matrix[1] ?? 0) * x + (matrix[5] ?? 0) * y + (matrix[9] ?? 0) * z + (matrix[13] ?? 0),
    (matrix[2] ?? 0) * x + (matrix[6] ?? 0) * y + (matrix[10] ?? 0) * z + (matrix[14] ?? 0),
  ];
}

function near(actual: readonly number[], expected: readonly number[], tolerance = 1e-9): void {
  assert.equal(actual.length, expected.length);
  for (let i = 0; i < actual.length; i++) assert.ok(Math.abs((actual[i] ?? 0) - (expected[i] ?? 0)) < tolerance, `${actual} vs ${expected}`);
}

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'materialClass' | 'rgba'>): DisplayBatch {
  return {
    nativeMaterial: over.nativeMaterial ?? null,
    component: over.component ?? 'trim',
    canonicalPart: over.canonicalPart ?? 'aeroTrim',
    owner: over.owner ?? 'aeroTrim',
    instance: over.instance ?? '',
    source: 'src/model_studio.cpp#trim',
    primitive: 'triangles',
    glPrimitive: 4,
    visible: true,
    vertexStart: 0,
    vertexCount: 3,
    indexStart: 0,
    indexCount: 3,
    matrix: identity,
    specular: [0.2, 0.2, 0.2, 1],
    shininess: 40,
    lighting: true,
    blend: false,
    lineWidth: 1,
    pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0],
    normals: [0, 0, 1, 0, 0, 1, 0, 0, 1],
    indices: [0, 1, 2],
    ...over,
  };
}

test('studio fastback anchors stay on the checked wheel centres', () => {
  const anchors = FASTBACK_STUDIO_ANCHORS;
  assert.equal(anchors.visualSurfaceId, 'original-sculpted-fastback-visual-v1');
  assert.equal(anchors.wheelX * 2, anchors.wheelbaseM);
  assert.equal(anchors.wheelY * 2, anchors.trackM);
  assert.equal(anchors.wheelbaseM, 2.8);
  assert.equal(anchors.trackM, 1.72);
  assert.equal(anchors.wheelRadiusM, 0.35);
  assert.equal(anchors.wheelCenterZ, 0.35);
  assert.equal(anchors.stationSpanM, 4.7);
  assert.deepEqual(wheelCenterFor('FL'), [1.4, 0.86, 0.35]);
  assert.deepEqual(wheelCenterFor('FR'), [1.4, -0.86, 0.35]);
  assert.deepEqual(wheelCenterFor('RL'), [-1.4, 0.86, 0.35]);
  assert.deepEqual(wheelCenterFor('RR'), [-1.4, -0.86, 0.35]);
  assert.throws(() => wheelCenterFor('XX'), /未知轮实例/);
  assert.ok(matricesMatch(hoodMatrix(0), identity));
});

test('rotor spin and caliper steer stay on the supplied sample', () => {
  const steer = 0.23, spin = -0.61;
  const expected = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), steer)
    .multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), spin));
  const [w, x, y, z] = hubQuaternionWxyz(steer, spin);
  near([w, x, y, z], [expected.w, expected.x, expected.y, expected.z]);
  const center = wheelCenterFor('FL');
  const sample: [number, number, number] = [center[0] + 0.12, center[1], center[2] + 0.04];
  near(apply(wheelAboutCenter(center, 0, 0, identity), center), center);
  near(apply(wheelAboutCenter(center, steer, spin, identity), center), center);
  const spun = apply(wheelAboutCenter(center, steer, spin, identity), sample);
  const held = apply(wheelAboutCenter(center, steer, 0, identity), sample);
  assert.ok(Math.hypot(spun[0] - sample[0], spun[2] - sample[2]) > 1e-3, 'rotor sample did not leave its rest position');
  assert.ok(Math.hypot(spun[0] - held[0], spun[1] - held[1], spun[2] - held[2]) > 1e-3, 'caliper followed the rotor spin');
  const pivot = new THREE.Vector3(...center);
  const group = new THREE.Group();
  group.quaternion.set(x, y, z, w);
  group.position.copy(pivot).sub(pivot.clone().applyQuaternion(group.quaternion));
  const caliper = new THREE.Object3D();
  caliper.matrixAutoUpdate = false;
  caliper.matrix.fromArray(knuckleCounterMatrix(center, spin));
  group.add(caliper);
  group.updateWorldMatrix(true, true);
  const world = new THREE.Vector3(...sample).applyMatrix4(caliper.matrixWorld);
  near(world.toArray(), held, 1e-8);
  assert.throws(() => hubQuaternionWxyz(Number.NaN, 0), /有限值/);
});

test('paint isolation, clay review and repeated assemble do not leak', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1]});
  const glass = batch({component: 'glass', canonicalPart: 'cabin', owner: 'body', materialClass: 'native-fixed', rgba: [0.09, 0.16, 0.21, 0.9], blend: true});
  const caliper = batch({
    component: 'wheel', canonicalPart: 'wheels', owner: 'wheels', instance: 'FL', materialClass: 'native-fixed',
    rgba: [0.08, 0.4, 0.56, 1], source: 'src/model_studio.cpp#wheel',
    nativeMaterial: {assemblyRole: 'wheel-caliper', materialPart: 'original-sculpted-fastback-visual-v1/caliper', materialSolid: 1, constructionInstance: '', constructionCell: ''},
  });
  const packet = {batches: [paint, glass, caliper], presentation: 'design'} as unknown as NativeDisplayPacket;
  const loads = [];
  for (let i = 0; i < 3; i++) {
    const assembly = assembleStudio(packet);
    loads.push(assembly.geometries.length);
    const paintMaterial = assembly.materials[0];
    const glassMaterial = assembly.materials[1];
    const caliperObject = assembly.root.getObjectByName('wheel:FL');
    assert.ok(paintMaterial instanceof THREE.MeshPhysicalMaterial);
    assert.ok(glassMaterial instanceof THREE.MeshPhongMaterial);
    assert.equal(caliperObject?.userData.motion, 'knuckle');
    const glassBefore = glassMaterial.color.getHex();
    const paintBefore = paintMaterial.color.getHex();
    paintMaterial.color.setHex(0x224466);
    assert.equal(glassMaterial.color.getHex(), glassBefore);
    applyReviewFinish(paintMaterial, 'clay');
    applyReviewFinish(glassMaterial, 'clay');
    assert.equal(paintMaterial.color.getHex(), 0xb7b8b4);
    assert.equal(paintMaterial.metalness, 0);
    assert.equal(glassMaterial.color.getHex(), glassBefore);
    applyReviewFinish(paintMaterial, 'paint');
    assert.equal(paintMaterial.color.getHex(), paintBefore);
    assert.ok(paintMaterial.clearcoat > 0);
    disposeAssembly(assembly);
    assert.equal(assembly.root.parent, null);
  }
  assert.deepEqual(loads, [3, 3, 3]);
});
