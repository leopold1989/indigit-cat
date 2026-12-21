import assert from 'node:assert/strict';
import test from 'node:test';
import * as THREE from 'three';
import type {CanonicalBody} from '../src/geometry-loader.ts';
import {parseSample} from '../src/native-client.ts';
import type {NativePoint, NativeRun, NativeSample, NativeSide, NativeSpatial, Quantity} from '../src/native-client.ts';
import {nativeForceOverlay} from '../src/native-force-overlay.ts';
import {FORCE_DISPLAY_SCALE_M_PER_N, SceneTools} from '../src/scene-tools.ts';

const body: CanonicalBody = {
  identity: {geometryId: 'force-coordinate-fixture', packageHash: 'a', scientificGeometryHash: 'b',
    sourceInputSha256: 'c', assemblyHash: 'd', appearanceHash: 'e'},
  components: [{id: 'closed_body', index: 0, role: 'body', translationM: [0, 0, 0], quaternionWxyz: [1, 0, 0, 0]}],
  vertices: [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
  triangles: [{vertices: [0, 1, 2], component: 0, patch: 0}],
  solverReady: false,
  mapEligible: false,
};

function arrows(tools: SceneTools): THREE.ArrowHelper[] {
  const result: THREE.ArrowHelper[] = [];
  tools.root.traverse(node => { if (node instanceof THREE.ArrowHelper) result.push(node); });
  return result;
}

test('a small nonzero force ends at the disclosed scale, even near the helper up axis', () => {
  const paint = new THREE.MeshPhysicalMaterial();
  const tools = new SceneTools(body, paint);
  const vectorN = [0.0000001, 0.0001, 0.0000002] as const;
  try {
    tools.setNativeForces([{kind: 'available', name: 'coordinate fixture', sourceIdentity: 'fixture/g1/step0',
      frame: 'world', pointM: [0, 0, 0], vectorN}]);
    const [arrow] = arrows(tools);
    assert.ok(arrow?.visible);
    assert.equal(tools.state().forceDisplayScaleMPerN, 0.001);
    const tip = arrow.cone.getWorldPosition(new THREE.Vector3());
    const shaftEnd = arrow.line.localToWorld(new THREE.Vector3(0, 1, 0));
    const expected = new THREE.Vector3(...vectorN).multiplyScalar(FORCE_DISPLAY_SCALE_M_PER_N);
    assert.ok(shaftEnd.length() <= expected.length(), `shaft ${shaftEnd.length()} m extends past ${expected.length()} m force arrow`);
    assert.ok(tip.distanceTo(expected) < 1e-13, `tip ${tip.toArray()} m does not match ${expected.toArray()} m`);
  } finally {
    tools.dispose();
    paint.dispose();
  }
});

const gravityName = 'gravityWorldZForceN';
const aeroName = 'aeroLongitudinalForceN';
const gravityThroughRoad = 'gravityAlongRoadForceN';
const normal = 'normalForceN';
const torque = 'shaftTorqueNm';
const coordinates = 'RH_X_FORWARD_Y_LEFT_Z_UP';
const gravityScale = 0.00005;
const aeroScale = 0.01;

function quantity(name: string, value: number, frame: string): Quantity {
  return {name, value, unit: 'N', frame, point: 'lumped CG', pointUnavailableReason: '',
    meaning: 'controlled reference fixture', unavailableReason: ''};
}

const gravity = quantity(gravityName, -15690.64, 'world Z');
const aero = quantity(aeroName, -24, 'body +X');
const pose: Omit<NativeSpatial,'forces'> = {positionM: [11, 3, 2], quaternionWxyz: [Math.SQRT1_2, 0, 0, Math.SQRT1_2]};

function force(name: string, vectorN: NativePoint, pointM: NativePoint = [12, 3.5, 2.25]) {
  return {name, pointM, vectorN};
}

function side(id: NativeSide['id'], quantities: readonly Quantity[], forces?: NativeSpatial['forces']): NativeSide {
  return {id, powertrain: 'combustion', motion: {timeS: 0.003, positionM: 11, speedMps: 3,
    accelerationMps2: 0, aeroForceN: -24, roadGrade: 0}, extended: null, quantities,
    ...(forces && {spatial: {...pose, forces}})};
}

function sample(sides: readonly NativeSide[], acceptedStep = 3, generation = 2): NativeSample {
  return {generation, acceptedStep, status: 'paused', model: 'extended', modelVersion: 'controlled',
    integrator: 'controlled', units: 'SI', coordinates, scientificStatus: 'unvalidated', durable: false, sides};
}

function run(samples: readonly NativeSample[], runId = 'committed-run'): NativeRun {
  return {job: {runId, state: 'paused', status: null, artifacts: [], error: null, process: null}, samples, artifacts: []};
}

test('only the selected committed prefix object supplies each side and name', () => {
  const older = parseSample(sample([side('A', [{...gravity, value: -42}], [force(gravityName, [0, 0, -42])])], 2));
  const current = parseSample(sample([
    side('A', [gravity, aero], [force(aeroName, [-14.4, 0, -19.2]), force(gravityName, [0, 0, -15690.64])]),
    side('B', [{...aero, value: 40}], [force(aeroName, [0, 32, 24], [11.5, 4, 2.25])]),
  ]));
  const recorded = run([older, current]);
  const before = structuredClone(recorded);
  const mapped = nativeForceOverlay(recorded, current);
  assert.deepEqual(mapped.A.map(entry => [entry.kind, entry.name]), [['available', gravityName], ['available', aeroName]]);
  assert.deepEqual(mapped.B.map(entry => [entry.kind, entry.name]), [['available', aeroName]]);
  const [aeroA, aeroB] = [mapped.A.find(entry => entry.name === aeroName), mapped.B[0]];
  assert.ok(aeroA?.kind === 'available' && aeroA.quantity && aeroB?.kind === 'available' && aeroB.quantity);
  assert.deepEqual([aeroA.recordIdentity, aeroA.category, aeroA.frame, aeroA.quantity.value, aeroA.quantity.frame,
    aeroA.quantity.unit, aeroA.quantity.point, aeroA.pointM, aeroA.vectorN, aeroA.displayOffsetM, aeroA.scaleMPerN],
  ['committed-run/g2/step3/A/aeroLongitudinalForceN', 'aero', 'world', -24, 'body +X', 'N', 'lumped CG',
    [12, 3.5, 2.25], [-14.4, 0, -19.2], [0, 2.2, 0], aeroScale]);
  assert.deepEqual([aeroB.recordIdentity, aeroB.quantity.value, aeroB.pointM, aeroB.vectorN, aeroB.displayOffsetM],
    ['committed-run/g2/step3/B/aeroLongitudinalForceN', 40, [11.5, 4, 2.25], [0, 32, 24], [0, -2.2, 0]]);
  const gravityA = mapped.A.find(entry => entry.name === gravityName);
  assert.ok(gravityA?.kind === 'available');
  assert.deepEqual([gravityA.category, gravityA.scaleMPerN, gravityA.vectorN], ['gravity', gravityScale, [0, 0, -15690.64]]);
  const olderMapped = nativeForceOverlay(recorded, older);
  assert.deepEqual(olderMapped.B, []);
  assert.equal(olderMapped.A[0]?.recordIdentity, 'committed-run/g2/step2/A/gravityWorldZForceN');
  for (const unrelated of [structuredClone(current), {...current, generation: 1}, {...current, acceptedStep: 7}])
    assert.deepEqual(nativeForceOverlay(recorded, unrelated), {A: [], B: []});
  assert.deepEqual(nativeForceOverlay(run([], 'different-run'), current), {A: [], B: []});
  assert.deepEqual(recorded, before);
});

test('unavailable or unsupported records preserve their reading and contribute no arrow', () => {
  const cases: readonly {label: string; quantities: readonly Quantity[]; forces?: NativeSpatial['forces']; reason: RegExp}[] = [
    {label: 'old prefix without spatial', quantities: [gravity], reason: /spatial|作用点/i},
    {label: 'different spatial name', quantities: [gravity], forces: [force(aeroName, [-24, 0, 0])], reason: /spatial|作用点/i},
    {label: 'missing model reference point', quantities: [{...gravity, point: null, pointUnavailableReason: 'native point unavailable'}],
      forces: [force(gravityName, [0, 0, -15690.64])], reason: /native point unavailable/},
    {label: 'unavailable native reading', quantities: [{...gravity, value: null, unavailableReason: 'native reading unavailable'}],
      forces: [force(gravityName, [0, 0, -15690.64])], reason: /native reading unavailable/},
    {label: 'nonfinite scalar', quantities: [{...gravity, value: Infinity}], forces: [force(gravityName, [0, 0, -5])], reason: /finite|非有限/i},
    {label: 'nonfinite point', quantities: [gravity], forces: [force(gravityName, [0, 0, -5], [0, Infinity, 0])], reason: /finite|非法|无效/i},
    {label: 'nonfinite vector', quantities: [gravity], forces: [force(gravityName, [0, NaN, -5])], reason: /finite|非法|无效/i},
    {label: 'zero vector', quantities: [aero], forces: [force(aeroName, [0, 0, 0])], reason: /zero|零/i},
    {label: 'duplicate quantity', quantities: [gravity, gravity], forces: [force(gravityName, [0, 0, -5])], reason: /ambiguous|重复|歧义/i},
    {label: 'duplicate spatial entry', quantities: [gravity], forces: [force(gravityName, [0, 0, -5]), force(gravityName, [0, 0, -6])],
      reason: /ambiguous|重复|歧义/i},
    {label: 'already represented projection', quantities: [quantity(gravityThroughRoad, -30, 'road tangent +t')],
      forces: [force(gravityThroughRoad, [-30, 0, 0])], reason: /projection|投影/i},
    {label: 'unadmitted load semantics', quantities: [quantity(normal, 200, 'world Z')],
      forces: [force(normal, [0, 0, 200])], reason: /未获准/},
    {label: 'torque has different units', quantities: [{...quantity(torque, 45, 'shaft'), unit: 'N*m'}],
      forces: [force(torque, [45, 0, 0])], reason: /N\*m|torque|力矩|扭矩/i},
    {label: 'wrong unit on recognized force name', quantities: [{...gravity, unit: 'kN'}],
      forces: [force(gravityName, [0, 0, -5])], reason: /单位不是 N/},
  ];
  for (const item of cases) {
    const selected = sample([side('A', item.quantities, item.forces), side('B', [gravity], [force(gravityName, [0, 0, -15690.64])])]);
    const mapped = nativeForceOverlay(run([selected]), selected);
    assert.equal(mapped.A.some(entry => entry.kind === 'available'), false, item.label);
    const entry = mapped.A.find(entry => entry.name === item.quantities[0]?.name);
    assert.ok(entry?.kind === 'unavailable', item.label);
    assert.match(entry.reason, item.reason, item.label);
    assert.deepEqual(entry.quantity, item.quantities[0], item.label);
    assert.match(entry.recordIdentity, /\/g2\/step3\/A\//, item.label);
    assert.equal(mapped.B[0]?.kind, 'available', item.label);
  }
  const orphan = sample([side('A', [], [force(gravityName, [0, 0, -15690.64])])]);
  const orphanEntry = nativeForceOverlay(run([orphan]), orphan).A[0];
  assert.ok(orphanEntry?.kind === 'unavailable');
  assert.match(orphanEntry.reason, /缺少同侧同名原生量/);
  assert.equal(orphanEntry.quantity, null);
  const unsupportedCoordinates = {...sample([side('A', [gravity], [force(gravityName, [0, 0, -15690.64])])]), coordinates: 'unknown'};
  assert.equal(nativeForceOverlay(run([unsupportedCoordinates]), unsupportedCoordinates).A.some(entry => entry.kind === 'available'), false);
});

test('parsed gravity retains its source and refuses contradictory or unsupported spatial semantics', () => {
  const rawGravity = {...gravity, value: -500};
  const vectorN: NativePoint = [0, 0, -500];
  const reference: NativePoint = [12, 3.5, 2.25];
  const fromWire = (vector: NativePoint, changes: Partial<Quantity> = {}, wireCoordinates = coordinates) =>
    parseSample({...sample([side('A', [{...rawGravity, ...changes}], [force(gravityName, vector, reference)])]),
      coordinates: wireCoordinates});
  const map = (selected: NativeSample) => nativeForceOverlay(run([selected]), selected).A[0];

  const valid = fromWire(vectorN);
  const available = map(valid);
  assert.ok(available?.kind === 'available');
  assert.notDeepEqual(reference, valid.sides[0]?.spatial?.positionM);
  assert.deepEqual(available.pointM, reference);
  assert.deepEqual(available.vectorN, vectorN);

  const cases = [
    {label: 'horizontal vector for world Z gravity', selected: fromWire([-500, 0, 0]), reason: /不一致/},
    {label: 'world Z vector with a different scalar magnitude', selected: fromWire([0, 0, -499]), reason: /不一致/},
    {label: 'world Z vector with the opposite sign', selected: fromWire([0, 0, 500]), reason: /不一致/},
    {label: 'unadmitted sample coordinate convention', selected: fromWire(vectorN, {}, 'body Y up'), reason: /坐标.*未获准/},
    {label: 'unadmitted gravity scalar frame', selected: fromWire(vectorN, {frame: 'body +X'}), reason: /坐标.*未获准/},
    {label: 'unadmitted point semantics', selected: fromWire(vectorN, {point: 'tire contact patch'}), reason: /作用点.*未获准/},
    {label: 'zero force retains its zero-vector reason', selected: fromWire([0, 0, 0], {value: 0}), reason: /矢量为零/},
  ];
  const results = cases.map(({selected}) => map(selected));
  assert.deepEqual(results.map((entry, index) => [cases[index]?.label, entry?.kind]),
    cases.map(({label}) => [label, 'unavailable']));
  for (const [index, item] of cases.entries()) {
    const entry = results[index];
    assert.ok(entry?.kind === 'unavailable', item.label);
    assert.match(entry.reason, item.reason, item.label);
    assert.deepEqual(entry.quantity, item.selected.sides[0]?.quantities[0], item.label);
    assert.equal(entry.recordIdentity, 'committed-run/g2/step3/A/gravityWorldZForceN', item.label);
  }
});

test('scene places both raw forces in world once and replaces visible state by frame', () => {
  const first = sample([
    side('A', [gravity, aero], [force(gravityName, [0, 0, -15690.64]), force(aeroName, [-14.4, 0, -19.2])]),
    side('B', [{...aero, value: 40}], [force(aeroName, [0, 32, 24], [11.5, 4, 2.25])]),
  ]);
  const next = sample([side('A', [{...aero, value: 3}], [force(aeroName, [0, 0, 3], [14, 4.5, 2.5])])], 4);
  const recorded = run([first, next]);
  const mapped = nativeForceOverlay(recorded, first);
  const paint = new THREE.MeshPhysicalMaterial();
  const toolsA = new SceneTools(body, paint);
  const toolsB = new SceneTools(body, paint);
  const distance = (point: THREE.Vector3, expected: NativePoint) => point.distanceTo(new THREE.Vector3(...expected));
  const worldTip = (arrow: THREE.ArrowHelper) => arrow.cone.getWorldPosition(new THREE.Vector3());
  try {
    for (const [tools, lane, entries] of [[toolsA, 2.2, mapped.A], [toolsB, -2.2, mapped.B]] as const) {
      // The vehicle is translated and yawed 90 degrees. The reference points and force vectors are already world-relative.
      tools.root.position.set(11, 3 + lane, 2);
      tools.root.quaternion.set(0, 0, Math.SQRT1_2, Math.SQRT1_2);
      tools.setNativeForces(entries);
    }
    assert.equal(arrows(toolsA).length, 2);
    assert.equal(arrows(toolsB).length, 1);
    const gravityA = arrows(toolsA).find(arrow => distance(worldTip(arrow), [12, 5.7, 1.465468]) < 1e-12);
    const aeroA = arrows(toolsA).find(arrow => distance(worldTip(arrow), [11.856, 5.7, 2.058]) < 1e-12);
    const [aeroB] = arrows(toolsB);
    assert.ok(gravityA?.visible && aeroA?.visible && aeroB?.visible);
    assert.ok(distance(gravityA.getWorldPosition(new THREE.Vector3()), [12, 5.7, 2.25]) < 1e-12);
    assert.ok(distance(aeroA.getWorldPosition(new THREE.Vector3()), [12, 5.7, 2.25]) < 1e-12);
    assert.ok(distance(aeroB.getWorldPosition(new THREE.Vector3()), [11.5, 1.8, 2.25]) < 1e-12);
    assert.ok(distance(worldTip(aeroB), [11.5, 2.12, 2.49]) < 1e-12);
    const stateA = toolsA.state();
    assert.equal(stateA.forceDisplayScaleMPerN, null);
    assert.deepEqual(stateA.nativeForces.flatMap(entry => entry.kind === 'available' ? [[entry.name, entry.scaleMPerN]] : []),
      [[gravityName, gravityScale], [aeroName, aeroScale]]);
    assert.equal(toolsB.state().forceDisplayScaleMPerN, aeroScale);
    for (const entry of stateA.nativeForceDisplay) {
      assert.deepEqual(Object.keys(entry).sort(), ['name', 'pointDisplayM', 'visible']);
      assert.equal(entry.visible, true);
    }

    toolsA.setNativeForceVisible(aeroName, false);
    toolsA.refresh();
    assert.equal(aeroA.visible, false);
    assert.equal(gravityA.visible, true);
    assert.equal(aeroB.visible, true);
    assert.equal(toolsA.state().forceDisplayScaleMPerN, null);
    assert.ok(arrows(toolsA).includes(aeroA));
    assert.deepEqual(toolsA.state().nativeForces, mapped.A);
    toolsA.setNativeForceVisible(aeroName, true);
    assert.equal(aeroA.visible, true);

    const watchMaterials = (arrow: THREE.ArrowHelper) => {
      const materials = [arrow.line.material, arrow.cone.material] as const;
      const disposals = [0, 0];
      materials[0].addEventListener('dispose', () => { disposals[0] += 1; });
      materials[1].addEventListener('dispose', () => { disposals[1] += 1; });
      return {materials, disposals};
    };
    const gravityResources = watchMaterials(gravityA);
    const aeroResourcesA = watchMaterials(aeroA);
    const aeroResourcesB = watchMaterials(aeroB);
    toolsA.setNativeForces(nativeForceOverlay(recorded, next).A);
    assert.equal(gravityA.parent, null);
    assert.deepEqual(gravityResources.disposals, [1, 1]);
    assert.deepEqual(toolsA.state().nativeForces.map(entry => entry.name), [aeroName]);
    assert.equal(toolsA.state().nativeForces[0]?.sourceIdentity, 'committed-run/g2/step4');
    const [updated] = arrows(toolsA);
    assert.ok(updated?.visible);
    assert.equal(updated, aeroA);
    assert.equal(updated.line.material, aeroResourcesA.materials[0]);
    assert.equal(updated.cone.material, aeroResourcesA.materials[1]);
    assert.deepEqual(aeroResourcesA.disposals, [0, 0]);
    assert.ok(distance(updated.getWorldPosition(new THREE.Vector3()), [14, 6.7, 2.5]) < 1e-12);
    assert.ok(distance(worldTip(updated), [14, 6.7, 2.53]) < 1e-12);
    const updatedState = toolsA.state();
    assert.equal(updatedState.forceDisplayScaleMPerN, aeroScale);

    const forceWithOverflowingLength = {kind: 'available', name: 'overflow', sourceIdentity: 'fixture',
      frame: 'world', pointM: [0, 0, 0], vectorN: [2, 0, 0], scaleMPerN: Number.MAX_VALUE} as const;
    assert.throws(() => toolsA.setNativeForces([forceWithOverflowingLength]), /native force display length/);
    assert.deepEqual(toolsA.state().nativeForces, updatedState.nativeForces);
    assert.deepEqual(arrows(toolsA), [updated]);
    assert.deepEqual(aeroResourcesA.disposals, [0, 0]);

    toolsA.setNativeForces([]);
    assert.deepEqual(arrows(toolsA), []);
    assert.deepEqual(toolsA.state().nativeForces, []);
    assert.equal(toolsA.state().forceDisplayScaleMPerN, 0.001);
    assert.equal(updated.parent, null);
    assert.deepEqual(aeroResourcesA.disposals, [1, 1]);
    assert.deepEqual(gravityResources.disposals, [1, 1]);
    assert.deepEqual(arrows(toolsB), [aeroB]);
    assert.deepEqual(aeroResourcesB.disposals, [0, 0]);
    assert.ok(distance(worldTip(aeroB), [11.5, 2.12, 2.49]) < 1e-12);
  } finally {
    toolsA.dispose();
    toolsB.dispose();
    paint.dispose();
  }
});
