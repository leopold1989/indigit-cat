import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';
import {DESIGN_SURFACE_MOUNT, designMountDiagnostic} from '../src/display-loader.ts';
import {GeometryError} from '../src/geometry-loader.ts';
import type {CanonicalBody, ComponentId, PointM} from '../src/geometry-loader.ts';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {DISPLAY_FURNITURE_MEASUREMENT, SceneTools} from '../src/scene-tools.ts';
import {poseId, validateStudioPose} from '../studio-service.mjs';

const designId = DESIGN_SURFACE_MOUNT;
const hash = 'a'.repeat(64);

test('a design asset that is not the frozen mount is refused', () => {
  assert.equal(designMountDiagnostic(designId), null);
  assert.match(designMountDiagnostic('original-sculpted-fastback-design-curve-b-v1') ?? '', /设计挂点不匹配/);
  assert.match(designMountDiagnostic('') ?? '', /已拒绝绑定/);
});

test('omitted presentation is the historical native packet and explicit design stays separate', () => {
  const body = {object: 'body' as const, mode: 0 as const, phaseDeg: 0, hoodDeg: 0, electric: false, effects: false};
  assert.deepEqual(validateStudioPose({...body}), {...body});
  assert.deepEqual(validateStudioPose({...body, presentation: 'design'}), {...body, presentation: 'design'});
  assert.equal(poseId(body), poseId({...body, presentation: 'native'}));
  assert.notEqual(poseId(body), poseId({...body, presentation: 'design'}));
  assert.throws(() => validateStudioPose({...body, presentation: 'clay'}), /展示只接受/);
});

test('engineering measurement does not read the design shell', () => {
  const digest = 'cd'.repeat(32);
  const component = (id: ComponentId, index: number, translationM: PointM) => ({
    id, index, role: id === 'closed_body' ? 'external-packaging-boundary' : 'external-tyre-surface', translationM, quaternionWxyz: [1, 0, 0, 0] as const,
  });
  const body: CanonicalBody = {
    identity: {packageHash: 'ab'.repeat(32), scientificGeometryHash: digest, sourceInputSha256: 'ef'.repeat(32), geometryId: 'original-sculpted-fastback-engineering-v2', assemblyHash: '11'.repeat(32), appearanceHash: '22'.repeat(32)},
    components: [component('closed_body', 0, [0, 0, 0]), component('tyre_FL', 1, [1.4, 0.86, 0.35]), component('tyre_FR', 2, [1.4, -0.86, 0.35]), component('tyre_RL', 3, [-1.4, 0.86, 0.35]), component('tyre_RR', 4, [-1.4, -0.86, 0.35])],
    vertices: [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
    triangles: [{vertices: [0, 1, 2], component: 0, patch: 0}],
    solverReady: false, mapEligible: false,
  };
  const material = (part: string) => ({assemblyRole: '', materialPart: part, materialSolid: part ? 1 : 0, constructionInstance: '', constructionCell: ''});
  const batch = (componentName: DisplayBatch['component'], part: string, positions: number[]): DisplayBatch => ({
    nativeMaterial: material(part), component: componentName, canonicalPart: componentName === 'wheel' ? 'wheels' : 'body', owner: componentName === 'wheel' ? 'wheels' : 'body',
    instance: componentName === 'wheel' ? 'FL' : '', source: 'src/model_studio.cpp#' + componentName, primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3, matrix: [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
    rgba: [0.2, 0.2, 0.2, 1], specular: [0, 0, 0, 1], materialClass: 'body-paint', shininess: 8, lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions, normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
  });
  const packet: NativeDisplayPacket = {
    identity: {manifestSha256: hash, displayAssetHash: hash, sourceInputSha256: hash, displayGeometryHash: hash, displayAssemblyHash: hash, displayAppearanceHash: hash},
    surface: 'sculpted-scene', object: 'body', mode: 0, crankRadians: 0, hoodDegrees: 0, electric: false, awd: false, neutralTrack: true,
    showStructure: false, effects: false, appearance: 'A', engineeringBodyId: body.identity.geometryId,
    presentation: 'design', presentationLabel: '造型展示', designSurfaceId: designId, designCurve: 'A',
    groups: [
      {id: 'body', owner: 'body', status: 'separable', reason: 'fixture'},
      {id: 'cabin', owner: 'body', status: 'merged', reason: 'fixture'},
      {id: 'wheels', owner: 'wheels', status: 'separable', reason: 'fixture'},
      {id: 'engine', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'drivetrain', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'suspension', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'aeroTrim', owner: '', status: 'unavailable', reason: 'fixture'},
      {id: 'interior', owner: '', status: 'unavailable', reason: 'fixture'},
    ],
    wheelInstances: ['FL', 'FR', 'RL', 'RR'],
    batches: [
      batch('body-shell', designId + '/shell', [0, 0, 0.8, 0.4, 0, 0.8, 0, 0.2, 0.8]),
      batch('wheel', '', [0, 0, 0.9, 0.1, 0, 0.9, 0, 0.1, 0.9]),
      batch('wheel', '', [2, 0, 0, 2.1, 0, 0, 2, 0.1, 0]),
      batch('wheel', '', [3, 0, 0, 3.1, 0, 0, 3, 0.1, 0]),
      batch('wheel', '', [4, 0, 0, 4.1, 0, 0, 4, 0.1, 0]),
    ],
    boundsM: {min: [0, 0, 0], max: [1, 1, 1]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  };
  packet.batches[1] = {...packet.batches[1], instance: 'FL', canonicalPart: 'wheels', owner: 'wheels', nativeMaterial: {...packet.batches[1].nativeMaterial!, assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0}};
  packet.batches[2] = {...packet.batches[2], instance: 'FR', canonicalPart: 'wheels', owner: 'wheels', nativeMaterial: {...packet.batches[2].nativeMaterial!, assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0}};
  packet.batches[3] = {...packet.batches[3], instance: 'RL', canonicalPart: 'wheels', owner: 'wheels', nativeMaterial: {...packet.batches[3].nativeMaterial!, assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0}};
  packet.batches[4] = {...packet.batches[4], instance: 'RR', canonicalPart: 'wheels', owner: 'wheels', nativeMaterial: {...packet.batches[4].nativeMaterial!, assemblyRole: 'wheel-tyre', materialPart: '', materialSolid: 0}};
  const tools = new SceneTools(body, new THREE.MeshPhysicalMaterial());
  const display = new NativeDisplay(packet);
  const root = new THREE.Group();
  root.add(display.root);
  const slot = {display, root, dispose() { display.dispose(); }} as unknown as NativeDisplaySlot;
  tools.attachNativeDisplay(slot);
  const shell = {componentId: 'closed_body' as const, nativeBatch: 0, displayAssetHash: hash, localM: [0, 0, 0.8] as const};
  assert.equal(tools.measurementAdmission(shell), 'display-furniture');
  assert.throws(() => tools.measure(shell, {componentId: 'tyre_FL', nativeBatch: 1, displayAssetHash: hash, localM: [0, 0, 0.9]}), (error: unknown) => error instanceof GeometryError && error.field === DISPLAY_FURNITURE_MEASUREMENT);
});
