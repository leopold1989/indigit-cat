import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as THREE from 'three';
import {assembleStudio, applyLampDisplay, applyReviewFinish, applySelectionHighlight, captureSelectionLook, disposeAssembly, PaintReview, restoreSelectionLook} from '../src/studio-assemble.ts';
import {NativeDisplay} from '../src/native-display.ts';
import {CALIBRATED_LIGHTS, PRODUCT_LIGHTS, createWheelContacts} from '../src/studio-view.ts';
import {STUDIO_PAINT, finishKind} from '../src/display-finish.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';

const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

function batch(over: Partial<DisplayBatch> & Pick<DisplayBatch, 'materialClass' | 'rgba'>): DisplayBatch {
  return {
    nativeMaterial: over.nativeMaterial ?? null,
    component: over.component ?? 'trim',
    canonicalPart: over.canonicalPart ?? 'aeroTrim',
    owner: over.owner ?? 'aeroTrim',
    instance: over.instance ?? '',
    source: 'src/model_studio.cpp#trim',
    primitive: 'triangles', glPrimitive: 4, visible: true,
    vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
    matrix: identity, specular: over.specular ?? [0.2, 0.2, 0.2, 1], shininess: over.shininess ?? 40,
    lighting: true, blend: over.blend ?? false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
    ...over,
  };
}

function packet(batches: DisplayBatch[], presentation?: 'design'): NativeDisplayPacket {
  return presentation ? {batches, appearance: 'A', presentation} as unknown as NativeDisplayPacket : {batches, appearance: 'A'} as unknown as NativeDisplayPacket;
}

test('omitted presentation stays faithful and explicit design uses studio paint', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1], shininess: 100});
  const studio = assembleStudio(packet([paint], 'design'));
  const native = assembleStudio(packet([paint]));
  const studioPaint = studio.materials[0];
  const nativePaint = native.materials[0];
  assert.ok(studioPaint instanceof THREE.MeshPhysicalMaterial);
  assert.equal(studioPaint.metalness, STUDIO_PAINT.metalness);
  assert.equal(studioPaint.roughness, STUDIO_PAINT.roughness);
  assert.equal(studioPaint.clearcoat, STUDIO_PAINT.clearcoat);
  assert.ok(studioPaint.clearcoatRoughness !== studioPaint.roughness);
  assert.ok(nativePaint instanceof THREE.MeshPhongMaterial);
  assert.equal(nativePaint.shininess, 100);
  assert.ok(Math.abs(nativePaint.color.r - 0.58) < 1e-12);
  disposeAssembly(studio);
  disposeAssembly(native);
});

test('native display restores producer shininess instead of a shared PBR paint', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1], shininess: 100, specular: [0.55, 0.57, 0.60, 1]});
  const display = new NativeDisplay({
    identity: {manifestSha256: 'a', displayAssetHash: 'b', sourceInputSha256: 'c', displayGeometryHash: 'd', displayAssemblyHash: 'e', displayAppearanceHash: 'f'},
    surface: 'model-studio', object: 'body', mode: 0, crankRadians: 0, hoodDegrees: 0, electric: false, awd: false,
    neutralTrack: true, showStructure: false, effects: false, appearance: 'A', engineeringBodyId: 'fixture',
    groups: [], wheelInstances: [], batches: [paint], boundsM: {min: [0, 0, 0], max: [1, 1, 1]},
    solverReady: false, mapEligible: false, scientificStatus: 'UNKNOWN', completeCollision: 'UNKNOWN', sweepStatus: 'UNKNOWN',
  } as unknown as NativeDisplayPacket);
  const material = display.objects[0]?.material;
  assert.ok(material instanceof THREE.MeshPhongMaterial);
  assert.equal(material.shininess, 100);
  display.dispose();
});

test('clamps and engine bolts stay fixed while wheel finishes stay distinct', () => {
  const rim = batch({component: 'wheel', instance: 'FL', materialClass: 'native-fixed', rgba: [0.52, 0.57, 0.60, 1], nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'original-sculpted-fastback-visual-v1/rim', materialSolid: 1, constructionInstance: '', constructionCell: ''}});
  const disc = batch({component: 'wheel', instance: 'FL', materialClass: 'native-fixed', rgba: [0.42, 0.43, 0.44, 1], nativeMaterial: {assemblyRole: 'wheel-rotor', materialPart: 'original-sculpted-fastback-visual-v1/brake-disc', materialSolid: 1, constructionInstance: '', constructionCell: ''}});
  const tyre = batch({component: 'wheel', instance: 'FL', materialClass: 'native-fixed', rgba: [0.03, 0.03, 0.03, 1], nativeMaterial: {assemblyRole: 'wheel-tyre', materialPart: 'engineering-tyre', materialSolid: 1, constructionInstance: '', constructionCell: ''}});
  const glass = batch({component: 'glass', canonicalPart: 'cabin', owner: 'body', materialClass: 'native-fixed', rgba: [0.09, 0.16, 0.21, 0.9], blend: true});
  const clamp = batch({component: 'interior', materialClass: 'native-fixed', rgba: [0.52, 0.57, 0.60, 1], nativeMaterial: {assemblyRole: 'visual-surface', materialPart: 'original-sculpted-fastback-visual-v1/clamp-0', materialSolid: 1, constructionInstance: '', constructionCell: ''}});
  const bolt = batch({component: 'engine-static', materialClass: 'native-fixed', rgba: [0.52, 0.57, 0.60, 1], nativeMaterial: {assemblyRole: 'visual-surface', materialPart: 'block-bolt', materialSolid: 1, constructionInstance: '', constructionCell: ''}});
  assert.equal(finishKind(rim), 'rim');
  assert.equal(finishKind(disc), 'disc');
  assert.equal(finishKind(tyre), 'rubber');
  assert.equal(finishKind(glass), 'glass');
  assert.equal(finishKind(clamp), 'fixed');
  assert.equal(finishKind(bolt), 'fixed');
  const assembly = assembleStudio(packet([rim, disc, tyre, glass, clamp, bolt], 'design'));
  const rimMat = assembly.materials[0], discMat = assembly.materials[1], tyreMat = assembly.materials[2], glassMat = assembly.materials[3];
  const clampMat = assembly.materials[4], boltMat = assembly.materials[5];
  assert.ok(rimMat instanceof THREE.MeshPhongMaterial && discMat instanceof THREE.MeshPhongMaterial && tyreMat instanceof THREE.MeshPhongMaterial && glassMat instanceof THREE.MeshPhongMaterial);
  assert.ok(clampMat instanceof THREE.MeshPhongMaterial && boltMat instanceof THREE.MeshPhongMaterial);
  assert.ok(rimMat.shininess > discMat.shininess);
  assert.ok(tyreMat.shininess < discMat.shininess);
  assert.equal(clampMat.userData.finish, 'fixed');
  assert.equal(boltMat.userData.finish, 'fixed');
  assert.notEqual(clampMat, rimMat);
  assert.equal(glassMat.transparent, true);
  disposeAssembly(assembly);
});

test('lit lens and guide keep different intensities', () => {
  const lens = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  const guide = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  applyLampDisplay(lens, 'original-sculpted-fastback-visual-v1/head-lamp-lens', true);
  applyLampDisplay(guide, 'original-sculpted-fastback-visual-v1/head-lamp-guide', true);
  assert.ok(guide.emissiveIntensity > lens.emissiveIntensity);
});

test('calibrated lights differ from the previous rig and contact shadows fade at the edge', () => {
  assert.notDeepEqual(CALIBRATED_LIGHTS.roof.position, PRODUCT_LIGHTS.roof.position);
  assert.ok(CALIBRATED_LIGHTS.rim.intensity < PRODUCT_LIGHTS.rim.intensity);
  const contacts = createWheelContacts([]);
  const material = contacts[0]?.material;
  assert.ok(material instanceof THREE.MeshBasicMaterial && material.map);
  const data = material.map.image.data as Uint8Array;
  const size = material.map.image.width as number;
  const center = ((Math.floor(size / 2) * size + Math.floor(size / 2)) * 4) + 3;
  assert.ok((data[center] ?? 0) > (data[3] ?? 0));
  const map = material.map;
  for (const mesh of contacts) (mesh.material as THREE.Material).dispose();
  contacts[0]?.geometry.dispose();
  map.dispose();
});

test('native clay changes Phong paint and restores producer channels', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1], shininess: 100, specular: [0.55, 0.57, 0.60, 1]});
  const glass = batch({component: 'glass', canonicalPart: 'cabin', owner: 'body', materialClass: 'native-fixed', rgba: [0.09, 0.16, 0.21, 0.9], blend: true});
  const assembly = assembleStudio(packet([paint, glass]));
  const paintMaterial = assembly.materials[0];
  const glassMaterial = assembly.materials[1];
  assert.ok(paintMaterial instanceof THREE.MeshPhongMaterial && glassMaterial instanceof THREE.MeshPhongMaterial);
  const color = paintMaterial.color.clone(), specular = paintMaterial.specular.clone(), shininess = paintMaterial.shininess;
  const glassColor = glassMaterial.color.clone();
  const review = new PaintReview();
  review.setSurface('clay');
  review.apply(assembly.materials);
  assert.notEqual(paintMaterial.color.getHex(), color.getHex());
  assert.equal(paintMaterial.color.getHex(), 0xb7b8b4);
  assert.ok(paintMaterial.specular.r < specular.r);
  assert.equal(glassMaterial.color.r, glassColor.r);
  review.setSurface('paint');
  review.apply(assembly.materials);
  assert.ok(Math.abs(paintMaterial.color.r - color.r) < 1e-12);
  assert.ok(Math.abs(paintMaterial.specular.g - specular.g) < 1e-12);
  assert.equal(paintMaterial.shininess, shininess);
  disposeAssembly(assembly);
});

test('twenty PaintReview cycles restore float paint channels', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1]});
  const assembly = assembleStudio(packet([paint], 'design'));
  const material = assembly.materials[0];
  assert.ok(material instanceof THREE.MeshPhysicalMaterial);
  const before = material.color.clone();
  const roughness = material.roughness;
  const review = new PaintReview();
  for (let i = 0; i < 20; i++) {
    review.setSurface('clay');
    review.apply(assembly.materials);
    applyReviewFinish(material, 'clay');
    review.setSurface('paint');
    review.apply(assembly.materials);
  }
  assert.ok(Math.abs(material.color.r - before.r) < 1e-12);
  assert.ok(Math.abs(material.color.g - before.g) < 1e-12);
  assert.ok(Math.abs(material.color.b - before.b) < 1e-12);
  assert.equal(material.roughness, roughness);
  assert.equal(material.metalness, STUDIO_PAINT.metalness);
  disposeAssembly(assembly);
});

test('setReviewSurface restores the current selection before applying clay or paint', () => {
  const viewSource = readFileSync(new URL('../src/studio-view.ts', import.meta.url), 'utf8');
  assert.match(viewSource, /setReviewSurface\(mode: ReviewSurfaceMode\): void \{\s*const selected = this\.selected;[\s\S]*if \(selected\) this\.restore\(selected\);[\s\S]*this\.selected = null;[\s\S]*this\.paintReview\.setSurface\(mode\);[\s\S]*this\.applyReview\(\);[\s\S]*if \(selected\) this\.highlight\(selected\);/);
});

test('selection restore after a surface switch matches a direct clay or paint change', () => {
  const paint = batch({component: 'body-shell', canonicalPart: 'body', owner: 'body', materialClass: 'body-paint', rgba: [0.58, 0.64, 0.69, 1]});
  for (const presentation of ['design', undefined] as const) {
    const direct = assembleStudio(packet([paint], presentation));
    const stacked = assembleStudio(packet([paint], presentation));
    const directMaterial = direct.materials[0]!;
    const stackedMaterial = stacked.materials[0]!;
    applyReviewFinish(directMaterial, 'clay');
    captureSelectionLook(stackedMaterial);
    applySelectionHighlight(stackedMaterial);
    restoreSelectionLook(stackedMaterial);
    applyReviewFinish(stackedMaterial, 'clay');
    captureSelectionLook(stackedMaterial);
    applySelectionHighlight(stackedMaterial);
    restoreSelectionLook(stackedMaterial);
    assert.ok('color' in directMaterial && 'color' in stackedMaterial && directMaterial.color instanceof THREE.Color && stackedMaterial.color instanceof THREE.Color);
    assert.ok(Math.abs(directMaterial.color.r - stackedMaterial.color.r) < 1e-12);
    applyReviewFinish(directMaterial, 'paint');
    captureSelectionLook(stackedMaterial);
    applySelectionHighlight(stackedMaterial);
    restoreSelectionLook(stackedMaterial);
    applyReviewFinish(stackedMaterial, 'paint');
    captureSelectionLook(stackedMaterial);
    applySelectionHighlight(stackedMaterial);
    restoreSelectionLook(stackedMaterial);
    assert.ok(Math.abs(directMaterial.color.r - stackedMaterial.color.r) < 1e-12);
    disposeAssembly(direct);
    disposeAssembly(stacked);
  }
});
