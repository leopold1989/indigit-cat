import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as THREE from 'three';
import {applyLampDisplay, lampDisplayPart} from '../src/studio-assemble.ts';

test('lamp display state changes lens colour and leaves unrelated paint alone', () => {
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/head-lamp-lens'), 'head');
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/tail-lamp-guide'), 'tail');
  assert.equal(lampDisplayPart('original-sculpted-fastback-visual-v1/head-lamp-cavity'), null);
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

test('this lamp-tail evidence records visible cavities, seated exhausts and no EV tips', () => {
  const evidencePath = process.env.GT405_S06_EVIDENCE;
  if (!evidencePath)
    throw new Error('GT405_S06_EVIDENCE must name the lamp-tail.json written by this studio.display run.');
  const report = JSON.parse(readFileSync(evidencePath, 'utf8')) as {
    frames: string;
    cavities: {axial: number; oblique: number; checked: number}[];
    exhaust: number[];
    evExhaustBatches: number;
    reversed: number;
    replay: {frames: string; lamps: string[]};
  };
  assert.equal(report.frames, 'NOT_RUN');
  assert.equal(report.replay.frames, 'NOT_RUN');
  assert.deepEqual(report.replay.lamps, ['off', 'on']);
  assert.equal(report.cavities.length, 8);
  for (const cavity of report.cavities) {
    assert.ok(cavity.axial > 0 && cavity.oblique > 0, 'a lamp cavity is still hidden');
    assert.ok(cavity.checked > 0);
  }
  assert.equal(report.exhaust.length, 6);
  for (const gap of report.exhaust) assert.ok(gap < 0.004, `exhaust gap ${gap}`);
  assert.equal(report.evExhaustBatches, 0);
  assert.equal(report.reversed, 0);
});
