import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as THREE from 'three';
import {applyLampDisplay, applySelectionHighlight, assembleStudio, captureSelectionLook, lampDisplayPart, restoreSelectionLook} from '../src/studio-assemble.ts';
import type {DisplayBatch, NativeDisplayPacket} from '../src/display-loader.ts';

type Cavity = {part: string; end: string; side: string; axial: number; oblique: number; checked: number};
type LampEvidence = {
  frames: string;
  presentation: string;
  curve: string;
  displayGeometryHash: string;
  displayAssetHash: string;
  cavities: Cavity[];
  exhaust: number[];
  evExhaustBatches: number;
  reversed: number;
  checkedFaces: number;
  replay: {frames: string; lamps: string[]};
};

const HEX = /^[0-9a-f]{64}$/;

export function validateLampEvidence(report: LampEvidence, expected?: {displayGeometryHash: string; displayAssetHash: string}): void {
  assert.equal(report.frames, 'NOT_RUN');
  assert.equal(report.replay.frames, 'NOT_RUN');
  assert.deepEqual(report.replay.lamps, ['off', 'on']);
  assert.equal(report.presentation, 'design');
  assert.equal(report.curve, 'A');
  assert.match(report.displayGeometryHash, HEX);
  assert.match(report.displayAssetHash, HEX);
  if (expected) {
    assert.equal(report.displayGeometryHash, expected.displayGeometryHash);
    assert.equal(report.displayAssetHash, expected.displayAssetHash);
  }
  assert.ok(Number.isInteger(report.checkedFaces) && report.checkedFaces > 0);
  assert.equal(report.reversed, 0);
  assert.equal(report.evExhaustBatches, 0);
  const roles = new Set<string>();
  for (const cavity of report.cavities) {
    assert.ok(cavity.part.includes(cavity.end === 'front' ? 'head-lamp-cavity' : 'tail-lamp-cavity'));
    assert.ok(cavity.side === 'left' || cavity.side === 'right');
    assert.ok(Number.isInteger(cavity.checked) && cavity.checked > 0);
    assert.ok(Number.isInteger(cavity.axial) && cavity.axial > 0 && cavity.axial <= cavity.checked);
    assert.ok(Number.isInteger(cavity.oblique) && cavity.oblique > 0 && cavity.oblique <= cavity.checked);
    roles.add(`${cavity.end}:${cavity.side}`);
  }
  assert.deepEqual([...roles].sort(), ['front:left', 'front:right', 'rear:left', 'rear:right']);
  assert.ok(report.exhaust.length >= 2);
  for (const gap of report.exhaust) {
    assert.ok(Number.isFinite(gap) && gap >= 0 && gap < 0.002, `exhaust gap ${gap}`);
  }
}

test('lamp display state changes lens colour and leaves unrelated paint alone', () => {
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/head-lamp-lens'), 'head');
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/tail-lamp-guide'), 'tail');
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/head-lamp-cavity'), null);
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/head-lamp'), null);
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/tail-lamp'), null);
  const lens = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  const paint = new THREE.MeshPhongMaterial({color: 0x94a3b0});
  applyLampDisplay(lens, 'original-sculpted-fastback-visual-v1/head-lamp-lens', true);
  applyLampDisplay(paint, 'original-sculpted-fastback-design-surface-v1/shell', true);
  assert.notEqual(lens.color.getHex(), 0xb0c0c8);
  assert.ok(lens.emissiveIntensity > 0 && lens.emissiveIntensity < 1);
  assert.equal(paint.color.getHex(), 0x94a3b0);
  applyLampDisplay(lens, 'original-sculpted-fastback-visual-v1/head-lamp-lens', false);
  assert.equal(lens.color.getHex(), 0xb0c0c8);
});

test('same material does not merge a lit lens with a grille or a legacy lamp batch', () => {
  const identity = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
  const make = (part: string): DisplayBatch => ({
    nativeMaterial: {assemblyRole: 'visual-surface', materialPart: part, materialSolid: 1, constructionInstance: '', constructionCell: ''},
    component: 'trim', canonicalPart: 'aeroTrim', owner: 'aeroTrim', instance: '', source: 'src/model_studio.cpp#trim',
    primitive: 'triangles', glPrimitive: 4, visible: true, vertexStart: 0, vertexCount: 3, indexStart: 0, indexCount: 3,
    matrix: identity, rgba: [0.7, 0.76, 0.8, 1], specular: [0.2, 0.2, 0.2, 1], materialClass: 'native-fixed',
    shininess: 40, lighting: true, blend: false, lineWidth: 1, pointSize: 1,
    positions: [0, 0, 0, 1, 0, 0, 0, 1, 0], normals: [0, 0, 1, 0, 0, 1, 0, 0, 1], indices: [0, 1, 2],
  });
  const packet = {appearance: 'A', batches: [
    make(''),
    make('original-sculpted-fastback-visual-v1/head-lamp'),
    make('original-sculpted-fastback-visual-v1/head-lamp-lens'),
    make('original-sculpted-fastback-visual-v1/head-lamp-guide'),
  ]} as unknown as NativeDisplayPacket;
  const assembly = assembleStudio(packet);
  const parts = assembly.root.children.flatMap(owner => owner.children).map(child => String(child.userData.materialPart ?? ''));
  assert.equal(parts.filter(part => part.endsWith('/head-lamp-lens')).length, 1);
  assert.equal(parts.filter(part => part === '').length, 1);
  assert.equal(parts.filter(part => part.endsWith('/head-lamp')).length, 1);
  const lens = assembly.root.children.flatMap(owner => owner.children).find(child => String(child.userData.materialPart).endsWith('/head-lamp-lens'));
  const grille = assembly.root.children.flatMap(owner => owner.children).find(child => String(child.userData.materialPart) === '');
  assert.ok(lens && grille && lens !== grille);
  assert.ok('material' in lens && 'material' in grille && lens.material !== grille.material);
});

test('setLampsLit restores the current selection, applies the new lamp look, then highlights once', () => {
  const viewSource = readFileSync(new URL('../src/studio-view.ts', import.meta.url), 'utf8');
  const mainSource = readFileSync(new URL('../src/studio-main.ts', import.meta.url), 'utf8');
  assert.match(viewSource, /setLampsLit\(enabled: boolean\): void \{\s*const selected = this\.selected;[\s\S]*if \(selected\) this\.restore\(selected\);[\s\S]*this\.selected = null;[\s\S]*this\.applyLamps\(\);[\s\S]*if \(selected\) this\.highlight\(selected\);/);
  assert.match(mainSource, /view\.setLampsLit\(lampsInput\.checked\);\s*bodySelection = view\.snapshot\(\)\.selected;\s*renderSelection\(\);/);
  assert.match(mainSource, /view\.clearSelection\(\);\s*bodySelection = null;/);
});

test('a lamp switch clears the saved selection look before the new state is stored', () => {
  const lens = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  const part = 'original-sculpted-fastback-visual-v1/head-lamp-lens';
  applyLampDisplay(lens, part, true);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  applyLampDisplay(lens, part, false);
  assert.equal(lens.emissiveIntensity, 1);
  assert.equal(lens.color.getHex(), 0xb0c0c8);
  applyLampDisplay(lens, part, true);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  applyLampDisplay(lens, part, false);
  assert.equal(lens.emissiveIntensity, 1);
});

test('selection restores the latest lamp look, including a switch made while selected', () => {
  const lens = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  const part = 'original-sculpted-fastback-visual-v1/head-lamp-lens';
  applyLampDisplay(lens, part, true);
  const lit = {color: lens.color.clone(), emissive: lens.emissive.clone(), intensity: lens.emissiveIntensity};
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  assert.equal(lens.emissiveIntensity, lit.intensity);
  assert.ok(lens.color.equals(lit.color));
  assert.ok(lens.emissive.equals(lit.emissive));

  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  applyLampDisplay(lens, part, false);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  assert.equal(lens.emissiveIntensity, 1);
  assert.equal(lens.color.getHex(), 0xb0c0c8);

  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  applyLampDisplay(lens, part, true);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  assert.equal(lens.emissiveIntensity, 0.45);

  applyLampDisplay(lens, part, false);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  assert.equal(lens.emissiveIntensity, 0.55);
  restoreSelectionLook(lens);
  applyLampDisplay(lens, part, true);
  captureSelectionLook(lens);
  applySelectionHighlight(lens);
  restoreSelectionLook(lens);
  assert.equal(lens.emissiveIntensity, 0.45);

  const reloaded = new THREE.MeshPhongMaterial({color: 0xb0c0c8});
  applyLampDisplay(reloaded, part, true);
  captureSelectionLook(reloaded);
  applySelectionHighlight(reloaded);
  restoreSelectionLook(reloaded);
  assert.equal(reloaded.emissiveIntensity, 0.45);
});

test('lamp evidence rejects over-count, negative gap, repeated role, and a foreign identity', () => {
  const good: LampEvidence = {
    frames: 'NOT_RUN', presentation: 'design', curve: 'A',
    displayGeometryHash: 'a'.repeat(64), displayAssetHash: 'b'.repeat(64),
    cavities: [
      {part: 'head-lamp-cavity', end: 'front', side: 'left', axial: 8, oblique: 8, checked: 8},
      {part: 'head-lamp-cavity', end: 'front', side: 'right', axial: 8, oblique: 8, checked: 8},
      {part: 'tail-lamp-cavity', end: 'rear', side: 'left', axial: 8, oblique: 8, checked: 8},
      {part: 'tail-lamp-cavity', end: 'rear', side: 'right', axial: 8, oblique: 8, checked: 8},
    ],
    exhaust: [0.0006, 0.0006], evExhaustBatches: 0, reversed: 0, checkedFaces: 12,
    replay: {frames: 'NOT_RUN', lamps: ['off', 'on']},
  };
  validateLampEvidence(good);
  assert.throws(() => validateLampEvidence({...good, cavities: good.cavities.map(c => ({...c, axial: 9}))}));
  assert.throws(() => validateLampEvidence({...good, exhaust: [-1, 0.0006]}));
  assert.throws(() => validateLampEvidence({...good, cavities: Array.from({length: 8}, () => good.cavities[0]!)}));
  assert.throws(() => validateLampEvidence({...good, presentation: 'native', curve: 'B', checkedFaces: 0, displayAssetHash: 'nope'}));
  assert.throws(() => validateLampEvidence({...good, checkedFaces: 0.25}));
  assert.throws(() => validateLampEvidence({...good, exhaust: [0.0035, 0.0006]}));
  const expected = {displayGeometryHash: good.displayGeometryHash, displayAssetHash: good.displayAssetHash};
  validateLampEvidence(good, expected);
  assert.throws(() => validateLampEvidence({...good, displayGeometryHash: 'c'.repeat(64)}, expected));
  assert.throws(() => validateLampEvidence({...good, displayAssetHash: 'd'.repeat(64)}, expected));
});

test('this lamp-tail evidence records visible cavities, seated exhausts and no EV tips', () => {
  const evidencePath = process.env.GT405_S06_EVIDENCE;
  if (!evidencePath)
    throw new Error('GT405_S06_EVIDENCE must name the lamp-tail.json written by this studio.display run.');
  const report = JSON.parse(readFileSync(evidencePath, 'utf8')) as LampEvidence;
  const packageRoot = process.env.GT405_S06_PACKAGE;
  if (!packageRoot)
    throw new Error('GT405_S06_PACKAGE must name the design A package from this same run.');
  const manifest = JSON.parse(readFileSync(`${packageRoot}/display.json`, 'utf8')) as {displayGeometryHash: string; displayAssetHash: string; presentation: string; designCurve: string};
  if (manifest.presentation !== 'design' || manifest.designCurve !== 'A')
    throw new Error('GT405_S06_PACKAGE is not the design A package.');
  validateLampEvidence(report, manifest);
});
