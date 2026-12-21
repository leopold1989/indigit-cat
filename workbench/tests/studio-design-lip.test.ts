import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {
  LIP_SECTION_STRIDE,
  LipRefusal,
  assertLipNormalContinuity,
  assertLipTriangles,
  bindOriginalRearLip,
  buildLipDisplay,
  lipInstallCurve,
  lipInstallDefinition,
  originalRearLocatingBasis,
  syntheticInstallCurve,
} from '../src/studio-design/lip.ts';
import type {LipDisplay} from '../src/studio-design/lip.ts';
import type {LipScalars, Vec3} from '../src/studio-design/lip.ts';

const demo = (heightM: number, spanM: number, filletM = 0.001, angleRad = 0): LipScalars =>
  Object.freeze({heightM, spanM, angleRad, filletM});

function refusal(code: string): (error: unknown) => boolean {
  return error => error instanceof LipRefusal && error.code === code;
}

function vertex(lip: LipDisplay, station: number, section: number): Vec3 {
  const index = station * LIP_SECTION_STRIDE + section;
  const x = lip.positionsM[index * 3];
  const y = lip.positionsM[index * 3 + 1];
  const z = lip.positionsM[index * 3 + 2];
  assert.ok(x !== undefined && y !== undefined && z !== undefined);
  return [x, y, z];
}

function dist(a: Vec3, b: Vec3): number {
  return Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
}

function extentY(lip: LipDisplay): number {
  return lip.boundsM.max[1] - lip.boundsM.min[1];
}

function maxZ(lip: LipDisplay): number {
  let z = -Infinity;
  for (let i = 2; i < lip.positionsM.length; i += 3) z = Math.max(z, lip.positionsM[i] ?? -Infinity);
  return z;
}

function minX(lip: LipDisplay): number {
  let x = Infinity;
  for (let i = 0; i < lip.positionsM.length; i += 3) x = Math.min(x, lip.positionsM[i] ?? Infinity);
  return x;
}

function noseRadius(lip: LipDisplay): number {
  const station = lip.middleStation;
  const ids = lip.noseSectionIndices;
  const a = vertex(lip, station, ids[0] ?? 0);
  const mid = vertex(lip, station, ids[Math.floor(ids.length / 2)] ?? 0);
  const b = vertex(lip, station, ids[ids.length - 1] ?? 0);
  const ab = dist(a, mid);
  const bc = dist(mid, b);
  const ca = dist(b, a);
  const area = 0.5 * Math.hypot(
    (mid[1] - a[1]) * (b[2] - a[2]) - (mid[2] - a[2]) * (b[1] - a[1]),
    (mid[2] - a[2]) * (b[0] - a[0]) - (mid[0] - a[0]) * (b[2] - a[2]),
    (mid[0] - a[0]) * (b[1] - a[1]) - (mid[1] - a[1]) * (b[0] - a[0]),
  );
  assert.ok(area > 1e-12, 'nose samples are not collinear');
  const radius = ab * bc * ca / (4 * area);
  for (const section of ids) {
    const point = vertex(lip, station, section);
    assert.ok(Math.abs(dist(point, circumcenter(a, mid, b)) - radius) < 1e-5);
  }
  return radius;
}

function circumcenter(a: Vec3, b: Vec3, c: Vec3): Vec3 {
  const ab = [b[0] - a[0], b[1] - a[1], b[2] - a[2]] as const;
  const ac = [c[0] - a[0], c[1] - a[1], c[2] - a[2]] as const;
  const abLen = ab[0] ** 2 + ab[1] ** 2 + ab[2] ** 2;
  const acLen = ac[0] ** 2 + ac[1] ** 2 + ac[2] ** 2;
  const abxac = [
    ab[1] * ac[2] - ab[2] * ac[1],
    ab[2] * ac[0] - ab[0] * ac[2],
    ab[0] * ac[1] - ab[1] * ac[0],
  ] as const;
  const denom = 2 * (abxac[0] ** 2 + abxac[1] ** 2 + abxac[2] ** 2);
  const o = [
    (abxac[1] * (ab[2] * acLen - ac[2] * abLen) - abxac[2] * (ab[1] * acLen - ac[1] * abLen)) / denom,
    (abxac[2] * (ab[0] * acLen - ac[0] * abLen) - abxac[0] * (ab[2] * acLen - ac[2] * abLen)) / denom,
    (abxac[0] * (ab[1] * acLen - ac[1] * abLen) - abxac[1] * (ab[0] * acLen - ac[0] * abLen)) / denom,
  ];
  return [a[0] + o[0], a[1] + o[1], a[2] + o[2]];
}

test('original rear datum is the authored deck and refuses an untrusted bind', () => {
  const basis = originalRearLocatingBasis();
  assert.equal(basis.contract, 'neutral-body-patches-1');
  assert.equal(basis.bodyId, 'original-sculpted-fastback-display-v1');
  assert.equal(basis.engineeringBodyId, 'original-sculpted-fastback-engineering-v2');
  assert.equal(basis.frame, 'right-handed X forward Y left Z up');
  assert.equal(basis.rearCapXM, -2.35);
  assert.equal(basis.lipRootXM, -2.34);
  assert.equal(basis.curve.points.length, 33);
  const mid = basis.curve.points[16];
  assert.ok(mid);
  assert.ok(Math.abs(mid.positionM[0] + 2.34) < 1e-12);
  assert.ok(Math.abs(mid.positionM[1]) < 1e-12);
  assert.ok(Math.abs(mid.positionM[2] - 0.910988284910095) < 1e-12);
  assert.ok(mid.direction[1] > 0.9);
  assert.ok(basis.curveLengthM > 1.6 && basis.curveLengthM < 1.7);
  assert.equal(lipInstallDefinition.solverReady, false);
  assert.equal(lipInstallDefinition.mapEligible, false);
  assert.equal(lipInstallDefinition.drag, 'not-inferred');
  assert.deepEqual(lipInstallDefinition.installPoint.direction.includes('unit tangent'), true);
  const bound = bindOriginalRearLip(JSON.parse(JSON.stringify(basis)), demo(0.025, 0.8));
  assert.equal(bound.boundToOriginalRear, true);
  assert.equal(bound.datumContract, 'neutral-body-patches-1');
  assert.equal(bound.solverReady, false);
  assert.equal(bound.mapEligible, false);
  assert.equal(bound.drag, 'not-inferred');
  assert.equal(bound.mass, 'not-inferred');
  assert.equal(bound.solidEligibility, 'not-inferred');
  bound.release();
  assert.throws(() => bindOriginalRearLip(null, demo(0.025, 0.8)), refusal('untrusted-datum'));
  assert.throws(() => bindOriginalRearLip({}, demo(0.025, 0.8)), refusal('untrusted-datum'));
  assert.throws(() => bindOriginalRearLip(syntheticInstallCurve(1.2), demo(0.025, 0.8)), refusal('untrusted-datum'));
  const shifted = JSON.parse(JSON.stringify(basis)) as {curve: {points: {positionM: number[]}[]}};
  const moved = shifted.curve.points[16];
  assert.ok(moved);
  moved.positionM[1] = 0.01;
  assert.throws(() => bindOriginalRearLip(shifted, demo(0.025, 0.8)), refusal('untrusted-datum'));
});

test('geometry checks without WebGL: two heights and two spans edit vertices, not a mesh scale', () => {
  const curve = syntheticInstallCurve(1.6, [-2.34, -0.8, 0.9]);
  const h25 = buildLipDisplay(curve, demo(0.025, 0.70));
  const h40 = buildLipDisplay(curve, demo(0.040, 0.70));
  const narrow = buildLipDisplay(curve, demo(0.025, 0.50));
  const wide = buildLipDisplay(curve, demo(0.025, 1.10));
  try {
    assert.ok(Math.abs(maxZ(h25) - 0.925) < 1e-6);
    assert.ok(Math.abs(maxZ(h40) - 0.940) < 1e-6);
    assert.ok(Math.abs(maxZ(h40) - maxZ(h25) - 0.015) < 1e-6);
    assert.ok(Math.abs(minX(h25) - minX(h40)) < 1e-6);
    assert.ok(Math.abs(extentY(h25) - extentY(h40)) < 1e-4);
    const root25 = vertex(h25, h25.middleStation, 0);
    const root40 = vertex(h40, h40.middleStation, 0);
    assert.ok(Math.abs(root25[2] - 0.901) < 1e-6);
    assert.ok(Math.abs(root40[2] - root25[2]) < 1e-6);
    assert.equal(h25.mesh.scale.x, 1);
    assert.equal(h25.mesh.scale.y, 1);
    assert.equal(h25.mesh.scale.z, 1);
    assert.equal(h25.material.map, null);
    assert.equal(h25.material.displacementMap, null);
    assert.equal(h25.material.bumpMap, null);
    assert.equal(h25.material.normalMap, null);
    assert.equal(h25.material.side, THREE.FrontSide);
    assert.ok(h25.material.shininess > 0);
    assert.ok(h25.material.specular.r > 0);
    const crown = h25.noseSectionIndices[0] ?? 0;
    const crownId = h25.middleStation * LIP_SECTION_STRIDE + crown;
    const nz = h25.normalsM[crownId * 3 + 2];
    assert.ok(nz !== undefined && nz > 0.3);
    assert.ok(Math.abs((extentY(wide) - extentY(narrow)) - 0.60) < 1e-3);
    assert.ok(Math.abs(minX(wide) - minX(narrow)) < 1e-6);
    assert.ok(Math.abs(maxZ(wide) - maxZ(narrow)) < 1e-6);
    assert.ok(Math.abs(noseRadius(h25) - 0.001) < 1e-5);
    assert.ok(noseRadius(h25) >= 0.0005);
    const attribute = h25.mesh.geometry.getAttribute('position');
    assert.ok(attribute);
    let gpuZ = -Infinity;
    for (let i = 0; i < attribute.count; i++) gpuZ = Math.max(gpuZ, attribute.getZ(i));
    assert.ok(Math.abs(gpuZ - maxZ(h25)) < 1e-5);
    assertLipTriangles(h25.positionsM, h25.indices);
    assert.ok(assertLipNormalContinuity(h25.normalsM, h25.indices, 0.55) <= h25.maxNormalJumpRad + 1e-12);
    const angled = buildLipDisplay(curve, demo(0.025, 0.70, 0.001, 0.3));
    try {
      const section = 4;
      assert.ok(Math.abs(maxZ(angled) - 0.925) < 1e-6);
      assert.ok(Math.abs(vertex(angled, angled.middleStation, section)[2] - vertex(h25, h25.middleStation, section)[2]) > 1e-4);
    } finally { angled.release(); }
    const editable = buildLipDisplay(curve, demo(0.033, 0.70));
    try { assert.ok(Math.abs(maxZ(editable) - 0.933) < 1e-6); }
    finally { editable.release(); }
    assert.notEqual(h25.id, h40.id);
    assert.equal(h25.mesh.userData.solverReady, false);
    assert.equal(h25.mesh.userData.mapEligible, false);
    assert.equal(h25.boundToOriginalRear, false);
  } finally {
    h25.release();
    h40.release();
    narrow.release();
    wide.release();
  }
});

test('minimum fillet is a real nose radius and a larger fillet changes it', () => {
  const curve = syntheticInstallCurve(1.2, [-2.34, -0.6, 0.9]);
  const small = buildLipDisplay(curve, demo(0.025, 0.5, 0.0005));
  const large = buildLipDisplay(curve, demo(0.025, 0.5, 0.002));
  try {
    assert.ok(Math.abs(noseRadius(small) - 0.0005) < 1e-5);
    assert.ok(Math.abs(noseRadius(large) - 0.002) < 1e-5);
    assert.ok(noseRadius(large) - noseRadius(small) > 0.001);
  } finally {
    small.release();
    large.release();
  }
});

test('repeated points, short baseline, invalid fillet, non-finite values, direction and normal jumps are refused', () => {
  const long = syntheticInstallCurve(1.2, [-2.34, -0.6, 0.9]);
  const points = long.points.map(point => ({positionM: [...point.positionM] as Vec3, direction: [...point.direction] as Vec3}));
  const duplicate = points[4];
  assert.ok(duplicate);
  points.splice(4, 0, {positionM: [...duplicate.positionM], direction: [...duplicate.direction]});
  assert.throws(() => lipInstallCurve(points), refusal('repeated-point'));
  assert.throws(() => syntheticInstallCurve(0.05), refusal('short-baseline'));
  assert.throws(() => buildLipDisplay(long, demo(0.025, 0.1)), refusal('short-baseline'));
  assert.throws(() => buildLipDisplay(long, demo(0.025, 0.6, 0.0004)), refusal('invalid-fillet'));
  assert.throws(() => buildLipDisplay(long, demo(0.025, 0.6, 0.024)), refusal('invalid-fillet'));
  assert.throws(() => buildLipDisplay(long, demo(Number.NaN, 0.6)), refusal('non-finite'));
  assert.throws(() => lipInstallCurve([
    {positionM: [-2.34, 0, 0.9], direction: [0, 1, 0]},
    {positionM: [-2.34, 0.5, Number.POSITIVE_INFINITY], direction: [0, 1, 0]},
  ]), refusal('non-finite'));
  assert.throws(() => lipInstallCurve([
    {positionM: [-2.34, -0.4, 0.9], direction: [0, -1, 0]},
    {positionM: [-2.34, 0.4, 0.9], direction: [0, -1, 0]},
  ]), refusal('direction'));
  assert.throws(() => lipInstallCurve([
    {positionM: [-2.34, -0.4, 0.9], direction: [1, 0, 0]},
    {positionM: [-2.04, -0.4, 0.9], direction: [0, 1, 0]},
    {positionM: [-2.04, 0.2, 0.9], direction: [0, 1, 0]},
  ]), refusal('normal-jump'));
  assert.throws(() => assertLipTriangles(new Float64Array([0, 0, 0, 1, 0, 0, 2, 0, 0]), new Uint32Array([0, 1, 2])), refusal('degenerate-triangle'));
  assert.throws(() => assertLipNormalContinuity(
    new Float64Array([0, 0, 1, 0, 0, 1, 0, 0, -1]),
    new Uint32Array([0, 1, 2]),
    0.55,
  ), refusal('normal-jump'));
});

test('repeated resize, version switch and unload retire meshes and leave a shared material untouched', () => {
  const shared = new THREE.MeshPhongMaterial({color: 0x112233, shininess: 7});
  const sharedHex = shared.color.getHex();
  const sharedShininess = shared.shininess;
  const sharedVersion = shared.version;
  const sharedId = shared.uuid;
  const scene = new THREE.Scene();
  const curve = syntheticInstallCurve(1.4, [-2.34, -0.7, 0.9]);
  const lip = buildLipDisplay(curve, demo(0.025, 0.6));
  scene.add(lip.mesh);
  const seen: THREE.BufferGeometry[] = [lip.currentGeometry];
  lip.resize({heightM: 0.040});
  seen.push(lip.currentGeometry);
  lip.resize({spanM: 0.8});
  seen.push(lip.currentGeometry);
  lip.setHighlight([0.9, 0.8, 0.7], 80);
  lip.setVersion(2);
  seen.push(lip.currentGeometry);
  lip.setVersion(3, demo(0.030, 0.7, 0.0012));
  seen.push(lip.currentGeometry);
  assert.equal(scene.children.length, 1);
  assert.equal(scene.children[0], lip.mesh);
  assert.equal(lip.versionId, 3);
  assert.equal(lip.material.shininess, 80);
  assert.equal(lip.mesh.scale.x, 1);
  for (const geometry of seen.slice(0, -1)) {
    assert.equal(geometry.getAttribute('position'), undefined);
    assert.ok(lip.retiredGeometryIds.includes(geometry.uuid));
    assert.notEqual(geometry.uuid, lip.geometryId);
  }
  let disposals = 0;
  lip.material.addEventListener('dispose', () => { disposals += 1; });
  lip.currentGeometry.addEventListener('dispose', () => { disposals += 1; });
  lip.release();
  lip.release();
  lip.release();
  assert.equal(disposals, 2);
  assert.equal(lip.releasedPart, true);
  assert.equal(lip.mesh.parent, null);
  assert.equal(scene.children.length, 0);
  assert.equal(lip.solverReady, false);
  assert.equal(lip.mapEligible, false);
  assert.throws(() => lip.resize({heightM: 0.025}), refusal('released'));
  assert.equal(shared.uuid, sharedId);
  assert.equal(shared.color.getHex(), sharedHex);
  assert.equal(shared.shininess, sharedShininess);
  assert.equal(shared.version, sharedVersion);
  shared.dispose();
});

function upperPatchIndices(lip: LipDisplay, eye: THREE.Vector3): number[] {
  const crown = lip.noseSectionIndices[0];
  const source = lip.currentGeometry.getIndex();
  const positions = lip.currentGeometry.getAttribute('position');
  assert.ok(source !== null && crown !== undefined);
  // The central half-span of the upper skin, from the root to the nose crown.
  // Select by section and span before checking winding, so reversed faces cannot be skipped.
  const halfStations = Math.floor((lip.stations.length - 1) / 4);
  const inPatch = (index: number): boolean =>
    Math.abs(Math.floor(index / LIP_SECTION_STRIDE) - lip.middleStation) <= halfStations &&
    index % LIP_SECTION_STRIDE <= crown;
  const patch: number[] = [];
  const a = new THREE.Vector3();
  const ab = new THREE.Vector3();
  const ac = new THREE.Vector3();
  const toEye = new THREE.Vector3();
  for (let i = 0; i < source.count; i += 3) {
    const ia = source.getX(i), ib = source.getX(i + 1), ic = source.getX(i + 2);
    if (!inPatch(ia) || !inPatch(ib) || !inPatch(ic)) continue;
    patch.push(ia, ib, ic);
    a.fromBufferAttribute(positions, ia);
    ab.fromBufferAttribute(positions, ib).sub(a);
    ac.fromBufferAttribute(positions, ic).sub(a);
    const normal = ab.cross(ac);
    assert.ok(normal.z > 0 && normal.dot(toEye.copy(eye).sub(a)) > 0,
      'upper skin product winding faces up and toward the camera');
  }
  assert.ok(patch.length > 0, 'product indices include a central upper skin');
  return patch;
}

test('real WebGL render is recorded apart from the geometry checks', t => {
  if (typeof document === 'undefined') {
    t.skip('NOT_RUN real WebGL render: document is not defined');
    return;
  }
  const canvas = document.createElement('canvas');
  // Match Three r180's context attributes and own the context even if construction fails.
  const gl = canvas.getContext('webgl2', {antialias: false, alpha: true});
  assert.ok(gl, 'WebGL2 context is available');
  const loseContext = gl.getExtension('WEBGL_lose_context');
  assert.ok(loseContext, 'WebGL2 context can be explicitly released');
  let renderer: THREE.WebGLRenderer | undefined;
  try {
    const activeRenderer = new THREE.WebGLRenderer({canvas, context: gl, antialias: false, alpha: false});
    renderer = activeRenderer;
    const curve = syntheticInstallCurve(1.2, [-2.34, -0.6, 0.9]);
    const lip = buildLipDisplay(curve, demo(0.040, 0.8));
    try {
      activeRenderer.setSize(64, 64, false);
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0x000000);
      scene.add(new THREE.AmbientLight(0xffffff, 0.2));
      const light = new THREE.DirectionalLight(0xffffff, 2);
      light.position.set(0, -1, 2);
      scene.add(light, lip.mesh);
      const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 10);
      camera.up.set(0, 1, 0);
      camera.position.set(-2.2, 0, 1.3);
      camera.lookAt(-2.34, 0, 0.94);
      const renderPixels = (label: string): Uint8Array => {
        const pixels = new Uint8Array(64 * 64 * 4);
        activeRenderer.render(scene, camera);
        gl.readPixels(0, 0, 64, 64, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
        assert.equal(gl.getError(), gl.NO_ERROR, label + ' renders and reads without GL errors');
        return pixels;
      };
      const litPixels = (pixels: Uint8Array): number =>
        pixels.filter((red, index) => index % 4 === 0 && red > 0).length;
      const rgbDiffers = (a: Uint8Array, b: Uint8Array): boolean =>
        a.some((value, index) => index % 4 !== 3 && value !== b[index]);

      assert.equal(lip.material.side, THREE.FrontSide, 'product material draws the outward side');
      const front = renderPixels('complete lip front');
      assert.ok(litPixels(front) > 0, 'outward lip surface produces lit pixels');
      lip.setHighlight([1, 1, 1], 8);
      const highlighted = renderPixels('complete lip highlighted');
      assert.ok(rgbDiffers(front, highlighted), 'specular highlight changes the render');
      lip.material.side = THREE.BackSide;
      const back = renderPixels('complete lip back');
      assert.ok(litPixels(back) > 0, 'the full lip also presents lit pixels on its back side');
      // Opposite skin can project to the same pixels on the full mesh.
      assert.ok(rgbDiffers(highlighted, back), 'switching full lip sides changes the RGB readback');

      const patch = new THREE.Uint32BufferAttribute(upperPatchIndices(lip, camera.position), 1);
      const patchGeometry = lip.currentGeometry.clone();
      try {
        patchGeometry.setIndex(patch);
        lip.mesh.geometry = patchGeometry;
        const coverage = (side: THREE.Side, label: string): number => {
          lip.material.side = side;
          return litPixels(renderPixels(label));
        };
        assert.ok(coverage(THREE.FrontSide, 'upper skin front') > 0, 'upper skin front is visible');
        assert.equal(coverage(THREE.BackSide, 'upper skin back'), 0, 'upper skin back is culled');
        assert.ok(coverage(THREE.DoubleSide, 'double-sided upper skin') > 0, 'double-sided upper skin is visible');

        for (let i = 0; i < patch.count; i += 3) {
          const second = patch.getX(i + 1);
          patch.setX(i + 1, patch.getX(i + 2));
          patch.setX(i + 2, second);
        }
        patch.needsUpdate = true;
        assert.equal(coverage(THREE.FrontSide, 'reversed upper skin front'), 0, 'reversed upper skin front is culled');
        assert.ok(coverage(THREE.BackSide, 'reversed upper skin back') > 0, 'reversed upper skin back is visible');
        assert.ok(coverage(THREE.DoubleSide, 'double-sided reversed upper skin') > 0, 'double-sided reversed skin is visible');

        patchGeometry.setDrawRange(0, 0);
        assert.equal(coverage(THREE.FrontSide, 'empty upper skin front'), 0, 'no front pixels without triangles');
        assert.equal(coverage(THREE.BackSide, 'empty upper skin back'), 0, 'no back pixels without triangles');
      } finally {
        lip.mesh.geometry = lip.currentGeometry;
        patchGeometry.dispose();
      }
    } finally {
      lip.release();
    }
  } finally {
    try { renderer?.dispose(); }
    finally { loseContext.loseContext(); }
  }
});
