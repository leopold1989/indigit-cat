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

const designGlassPart = 'original-sculpted-fastback-design-surface-v1/glass';
const designGlassIdentity = {
  assemblyRole: '', materialPart: designGlassPart, materialSolid: 1,
  constructionInstance: '', constructionCell: '',
};
const producerGlass = batch({
  component: 'glass', canonicalPart: 'cabin', owner: 'cabin', source: 'src/model_studio.cpp#glass',
  materialClass: 'native-fixed', rgba: [0.09, 0.16, 0.21, 0.9].map(Math.fround),
  specular: [0.55, 0.57, 0.60, 1].map(Math.fround), shininess: 80, blend: true,
  nativeMaterial: designGlassIdentity,
});
const innerGlass = batch({
  ...producerGlass,
  positions: [0, 0, 0.004, 0, 1, 0.004, 1, 0, 0.004],
  normals: [0, 0, -1, 0, 0, -1, 0, 0, -1],
});
const mirrorLens = batch({
  materialClass: 'native-fixed', rgba: [0.10, 0.14, 0.16, 0.70].map(Math.fround),
  specular: producerGlass.specular, shininess: 96, blend: true,
  nativeMaterial: {
    assemblyRole: 'visual-surface', materialPart: 'original-sculpted-fastback-visual-v1/mirror-lens',
    materialSolid: 6, constructionInstance: '', constructionCell: '',
  },
  positions: [0, 0, -0.25, 1, 0, -0.25, 0, 1, -0.25],
});

function glassPacket(batches: readonly DisplayBatch[], presentation: NativeDisplayPacket['presentation'], appearance: NativeDisplayPacket['appearance'] = 'A'): NativeDisplayPacket {
  return {batches, presentation, appearance} as NativeDisplayPacket;
}

function assertPhong(
  material: THREE.Material | undefined, authored: DisplayBatch,
  opacity = authored.rgba[3], specular = authored.specular, shininess = authored.shininess,
): asserts material is THREE.MeshPhongMaterial {
  assert.ok(material instanceof THREE.MeshPhongMaterial);
  assert.deepEqual(material.color.toArray(), authored.rgba.slice(0, 3));
  assert.deepEqual(material.specular.toArray(), specular.slice(0, 3));
  assert.equal(material.shininess, shininess);
  assert.equal(material.opacity, opacity);
  assert.equal(material.transparent, true);
  assert.equal(material.depthWrite, false);
  assert.equal(material.depthTest, true);
  assert.equal(material.side, THREE.DoubleSide);
  assert.equal(material.blending, THREE.NormalBlending);
}

test('marked design glazing preserves two walls and the mirror behind them', () => {
  const assembly = assembleStudio(glassPacket([producerGlass, innerGlass, mirrorLens], 'design'));
  try {
    assert.deepEqual(assembly.geometries.map(geometry => geometry.index?.count), [6, 3]);
    const glass = assembly.materials[0];
    assert.ok(glass instanceof THREE.MeshPhongMaterial);
    assertPhong(glass, producerGlass, glass.opacity, [0.18, 0.22, 0.24], 72);
    assertPhong(assembly.materials[1], mirrorLens);

    assembly.root.updateMatrixWorld(true);
    const ray = new THREE.Raycaster(new THREE.Vector3(0.2, 0.2, 1), new THREE.Vector3(0, 0, -1));
    const hits = ray.intersectObject(assembly.root);
    assert.deepEqual(hits.map(hit => hit.object.userData.materialPart), [
      designGlassPart, designGlassPart, mirrorLens.nativeMaterial?.materialPart,
    ]);
    near(hits.map(hit => hit.distance), [0.996, 1, 1.25]);
    const contribution = (1 - glass.opacity) ** 2;
    assert.ok(Math.abs(contribution - 0.6724) < 1e-12,
      `two glass walls leave ${contribution} of the background contribution, expected 0.6724 (alpha ${glass.opacity})`);
  } finally {
    disposeAssembly(assembly);
  }
});

test('single, hidden, mismatched and historical glass keep the old design finish', async (t) => {
  const singleWall = batch({
    ...producerGlass, primitive: 'quads', glPrimitive: 7, vertexCount: 4, indexCount: 6,
    positions: [0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0],
    normals: [0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2, 0, 2, 3],
  });
  const noMatchingWalls = [
    ['one marked triangle batch', [producerGlass]],
    ['one wall hidden', [producerGlass, batch({...innerGlass, visible: false})]],
    ['second marker absent', [producerGlass, batch({...innerGlass, nativeMaterial: null})]],
    ['second solid differs', [producerGlass, batch({...innerGlass, nativeMaterial: {...designGlassIdentity, materialSolid: 2}})]],
    ['second part differs', [producerGlass, batch({...innerGlass, nativeMaterial: {
      ...designGlassIdentity, materialPart: 'original-sculpted-fastback-visual-v1/glass',
    }})]],
    ['second material differs', [producerGlass, batch({...innerGlass, specular: [0.44, 0.46, 0.48, 1]})]],
    ['second topology count differs', [producerGlass, batch({
      ...innerGlass, vertexCount: 6, indexCount: 6,
      positions: [...innerGlass.positions, ...producerGlass.positions],
      normals: [...innerGlass.normals, ...producerGlass.normals], indices: [0, 1, 2, 3, 4, 5],
    })]],
    ['historical quadrangle wall', [singleWall]],
  ] as const;
  for (const [name, batches] of noMatchingWalls) {
    await t.test(name, () => {
      const assembly = assembleStudio(glassPacket(batches, 'design'));
      try {
        assert.equal(assembly.geometries.reduce((sum, geometry) => sum + (geometry.index?.count ?? 0), 0),
          batches.reduce((sum, authored) => sum + authored.indexCount, 0));
        for (const material of assembly.materials) {
          assertPhong(material, producerGlass, producerGlass.rgba[3], [0.18, 0.22, 0.24], 72);
        }
      } finally {
        disposeAssembly(assembly);
      }
    });
  }});

test('paired design glazing and equal-valued unmarked glass keep distinct materials', () => {
  const unmarked = batch({...innerGlass, nativeMaterial: null});
  const walls = [producerGlass, innerGlass];
  for (const [ordered, pairedIndex] of [[walls.concat(unmarked), 0], [[unmarked, ...walls], 1]] as const) {
    const assembly = assembleStudio(glassPacket(ordered, 'design'));
    try {
      assert.equal(assembly.materials.length, 2, 'different glazing treatments must assemble separately');
      assert.equal(assembly.geometries[pairedIndex]?.index?.count, 6);
      assert.equal(assembly.geometries[1 - pairedIndex]?.index?.count, 3);
      assertPhong(assembly.materials[pairedIndex], producerGlass, 0.18, [0.18, 0.22, 0.24], 72);
      assertPhong(assembly.materials[1 - pairedIndex], unmarked, unmarked.rgba[3], [0.18, 0.22, 0.24], 72);
    } finally {
      disposeAssembly(assembly);
    }
  }
});
test('20 design and faithful round trips restore producer glazing, mirror and body paint', () => {
  const paintA = batch({
    component: 'body-shell', canonicalPart: 'body', owner: 'body', source: 'src/model_studio.cpp#body-shell',
    materialClass: 'body-paint', rgba: [0.08, 0.4, 0.48, 1], specular: [0.49, 0.54, 0.60, 1], shininess: 56,
  });
  const paintB = batch({...paintA, rgba: [0.52, 0.22, 0.08, 1]});
  const unlitGlass = batch({...producerGlass, lighting: false});
  for (let cycle = 0; cycle < 20; cycle++) {
    const appearance = cycle % 2 === 0 ? 'A' : 'B';
    const paint = appearance === 'A' ? paintA : paintB;
    const batches = [producerGlass, innerGlass, mirrorLens, unlitGlass, paint];
    for (const presentation of ['design', undefined] as const) {
      const assembly = assembleStudio(glassPacket(batches, presentation, appearance));
      const scene = new THREE.Scene();
      scene.add(assembly.root);
      let disposals = 0;
      for (const resource of [...assembly.geometries, ...assembly.materials]) {
        resource.addEventListener('dispose', () => disposals++);
      }
      try {
        assert.deepEqual(assembly.geometries.map(geometry => geometry.index?.count), [6, 3, 3, 3]);
        const glazing = assembly.geometries[0];
        assert.deepEqual(Array.from(glazing?.index?.array ?? []), [0, 1, 2, 3, 4, 5]);
        assert.deepEqual(Array.from(glazing?.getAttribute('position').array ?? []),
          [...producerGlass.positions, ...innerGlass.positions].map(Math.fround));

        const [glass, mirror, unlit, body] = assembly.materials;
        assert.ok(glass instanceof THREE.MeshPhongMaterial);
        assertPhong(mirror, mirrorLens);
        assert.ok(unlit instanceof THREE.MeshBasicMaterial);
        assert.equal(unlit.opacity, unlitGlass.rgba[3]);
        assert.deepEqual(unlit.color.toArray(), unlitGlass.rgba.slice(0, 3));
        assert.ok(body instanceof THREE.MeshPhysicalMaterial || body instanceof THREE.MeshPhongMaterial);
        for (const mode of ['clay', 'paint'] as const) {
          for (const material of assembly.materials) applyReviewFinish(material, mode);
          assert.deepEqual(body.color.toArray(), mode === 'clay' ? new THREE.Color(0xb7b8b4).toArray() : paint.rgba.slice(0, 3));
          if (presentation === undefined) assertPhong(glass, producerGlass);
          else assertPhong(glass, producerGlass, 0.18, [0.18, 0.22, 0.24], 72);
          assertPhong(mirror, mirrorLens);
        }
        if (presentation === undefined) {
          assert.ok(body instanceof THREE.MeshPhongMaterial);
          assert.deepEqual(body.specular.toArray(), paint.specular.slice(0, 3));
          assert.equal(body.shininess, paint.shininess);
          assert.equal(body.opacity, 1);
        } else {
          assert.ok(body instanceof THREE.MeshPhysicalMaterial);
        }
      } finally {
        disposeAssembly(assembly);
      }
      assert.equal(disposals, 8);
      assert.equal(scene.children.length, 0);
      assert.equal(assembly.root.children.length, 0);
    }
  }
});
