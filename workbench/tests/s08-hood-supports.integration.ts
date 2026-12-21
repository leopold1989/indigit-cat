/** Compare retargeted 0° supports with a producer 32° hood-supports package. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {join, resolve} from 'node:path';
import {displayHash, readNativeDisplay} from '../src/display-loader.ts';
import type {NativeDisplayPacket} from '../src/display-loader.ts';
import {assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import {captureHoodSupportRest, retargetHoodSupports} from '../src/studio-view.ts';

function required(name: string): string {
  const value = process.env[name];
  assert.ok(value, `${name} must name a hood-supports package`);
  return resolve(value);
}

async function load(directory: string): Promise<NativeDisplayPacket> {
  const manifest = new Uint8Array(await readFile(join(directory, 'display.json')));
  const binary = new Uint8Array(await readFile(join(directory, 'display.bin')));
  const text = new TextDecoder().decode(manifest);
  const parsed = JSON.parse(text) as {sourceInputSha256: string};
  const cut = text.lastIndexOf(',"displayAssetHash":');
  assert.ok(cut >= 0);
  const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
  const joined = new Uint8Array(prefix.length + binary.length);
  joined.set(prefix);
  joined.set(binary, prefix.length);
  return readNativeDisplay(async name => name === 'display.json' ? manifest : binary, {
    manifestSha256: await displayHash(manifest),
    displayAssetHash: await displayHash(joined),
    sourceInputSha256: parsed.sourceInputSha256,
  });
}

function topCenters(packet: NativeDisplayPacket): Array<[number, number, number]> {
  return packet.batches
    .filter(batch => batch.nativeMaterial?.assemblyRole === 'support-strut' && batch.primitive === 'triangle-fan')
    .map(batch => [batch.positions[0] ?? 0, batch.positions[1] ?? 0, batch.positions[2] ?? 0] as [number, number, number])
    .filter(point => Math.hypot(point[0] - 1.48, Math.abs(point[1]) - 0.5, point[2] - 0.815) > 0.02);
}

test('0° supports retargeted to 32° match the producer 32° upper joints', async () => {
  const rest = await load(required('S08_HOOD_SUPPORTS_0'));
  const live = await load(required('S08_HOOD_SUPPORTS_32'));
  assert.equal(rest.hoodDegrees, 0);
  assert.equal(live.hoodDegrees, 32);
  const assembly = assembleStudio(rest);
  try {
    captureHoodSupportRest(assembly.root, 0);
    retargetHoodSupports(assembly.root, 32);
    const expected = topCenters(live);
    assert.equal(expected.length, 2);
    const actual: Array<[number, number, number]> = [];
    for (const owner of assembly.root.children) for (const child of owner.children) {
      if (String(child.userData.assemblyRole ?? '') !== 'support-strut') continue;
      const position = (child as {geometry: {getAttribute: (name: string) => {count: number; getX: (i: number) => number; getY: (i: number) => number; getZ: (i: number) => number}}}).geometry.getAttribute('position');
      for (const want of expected) {
        let best = Infinity;
        let found: [number, number, number] | null = null;
        for (let i = 0; i < position.count; i++) {
          const point: [number, number, number] = [position.getX(i), position.getY(i), position.getZ(i)];
          const distance = Math.hypot(point[0] - want[0], point[1] - want[1], point[2] - want[2]);
          if (distance < best) { best = distance; found = point; }
        }
        if (found && best < 0.002) actual.push(found);
      }
    }
    assert.equal(actual.length, 2);
  } finally {
    disposeAssembly(assembly);
  }
});
