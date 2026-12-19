#!/usr/bin/env node
/** 20-round resource self-check. Foreground Vessel items stay NOT_RUN without a posted page result. */
import {existsSync} from 'node:fs';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import {readNativeDisplay, displayHash} from '../src/display-loader.ts';

const evidence = path.resolve(process.env.S08_EVIDENCE || '/data1/gt405/S08-evidence');
const packages = [
  ['design-A', '/data1/gt405/S07-evidence/packages/design-A'],
  ['native-A', '/data1/gt405/S07-evidence/packages/native-A'],
  ['design-A-ice', '/data1/gt405/S07-evidence/packages/design-A-ice'],
  ['sculpted', '/data1/gt405/S07-evidence/packages/sculpted'],
];

async function load(directory) {
  const manifest = new Uint8Array(await readFile(path.join(directory, 'display.json')));
  const binary = new Uint8Array(await readFile(path.join(directory, 'display.bin')));
  const text = new TextDecoder().decode(manifest);
  const parsed = JSON.parse(text);
  const marker = ',"displayAssetHash":';
  const cut = text.lastIndexOf(marker);
  const prefix = new TextEncoder().encode('studio-display-1\0' + text.slice(0, cut));
  const joined = new Uint8Array(prefix.length + binary.length);
  joined.set(prefix); joined.set(binary, prefix.length);
  return readNativeDisplay(async name => name === 'display.json' ? manifest : binary, {
    manifestSha256: await displayHash(manifest), displayAssetHash: await displayHash(joined), sourceInputSha256: parsed.sourceInputSha256,
  });
}

const loaded = [];
for (const [name, directory] of packages) loaded.push({name, packet: await load(directory)});

let disposed = 0;
const rounds = [];
for (let round = 1; round <= 20; round++) {
  const live = [];
  for (const item of loaded) {
    const studio = assembleStudio(item.packet);
    const native = new NativeDisplay(item.packet);
    for (const object of [...native.objects, ...native.draws]) object.geometry.addEventListener('dispose', () => { disposed += 1; });
    live.push({studio, native});
  }
  for (const item of live) { disposeAssembly(item.studio); item.native.dispose(); }
  rounds.push({round, heapUsed: process.memoryUsage().heapUsed});
}

const stale = {kept: false, reason: ''};
const slot = new NativeDisplaySlot();
try {
  await slot.read(async () => { throw new Error('controlled load failure'); }, loaded[0].packet.identity).catch(() => {});
  stale.kept = slot.display === null;
  stale.reason = 'failed first load leaves display null';
} finally { slot.dispose(); }

const report = {
  rounds: rounds.length,
  disposedGeometries: disposed,
  firstHeap: rounds[0]?.heapUsed,
  lastHeap: rounds[19]?.heapUsed,
  stale,
  foregroundListeners: 'NOT_RUN',
  foregroundRaf: 'NOT_RUN',
  vessel: 'Open tests/s08-lifecycle.html from the sampler --serve origin, or run the Node path above. Listener and rAF counts need a foreground page.',
  commands: [
    'cd /data1/gt405/S08/workbench',
    'npm run build',
    'node tests/s08-lifecycle-check.mjs',
  ],
};
await mkdir(evidence, {recursive: true});
const out = path.join(evidence, 'lifecycle-20.json');
if (existsSync(out) && process.env.S08_REPLACE !== '1') {
  console.log(JSON.stringify({kept: out, note: 'existing lifecycle evidence was not overwritten'}, null, 2));
} else {
  await writeFile(out, JSON.stringify(report, null, 2));
  console.log(JSON.stringify({wrote: out, disposed, stale, heapDelta: (report.lastHeap ?? 0) - (report.firstHeap ?? 0)}, null, 2));
}
void pathToFileURL;
