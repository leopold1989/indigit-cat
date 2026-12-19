#!/usr/bin/env node
/** 20-round resource self-check. Package paths must be explicit. Foreground Vessel items stay NOT_RUN without a posted page result. */
import {existsSync} from 'node:fs';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {NativeDisplay, NativeDisplaySlot} from '../src/native-display.ts';
import {assembleStudio, disposeAssembly} from '../src/studio-assemble.ts';
import {readNativeDisplay, displayHash} from '../src/display-loader.ts';

const args = process.argv.slice(2);
function flag(name, fallback = '') {
  const index = args.indexOf(name);
  return index >= 0 ? String(args[index + 1] ?? '') : fallback;
}

function required(flagName, envName) {
  const value = flag(flagName, process.env[envName] || '');
  if (!value) {
    console.error('必须显式传入真实包路径。');
    console.error('用法: node tests/s08-lifecycle-check.mjs --evidence <dir> --design-a <pkg> --native-a <pkg> --ice <pkg> --sculpted <pkg>');
    console.error('或设置 S08_EVIDENCE S08_PACKAGE_DESIGN_A S08_PACKAGE_NATIVE_A S08_PACKAGE_ICE S08_PACKAGE_SCULPTED');
    process.exit(1);
  }
  return path.resolve(value);
}

const evidence = required('--evidence', 'S08_EVIDENCE');
const packages = [
  ['design-A', required('--design-a', 'S08_PACKAGE_DESIGN_A')],
  ['native-A', required('--native-a', 'S08_PACKAGE_NATIVE_A')],
  ['design-A-ice', required('--ice', 'S08_PACKAGE_ICE')],
  ['sculpted', required('--sculpted', 'S08_PACKAGE_SCULPTED')],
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
  const trust = {
    manifestSha256: await displayHash(manifest), displayAssetHash: await displayHash(joined), sourceInputSha256: parsed.sourceInputSha256,
  };
  const packet = await readNativeDisplay(async name => name === 'display.json' ? manifest : binary, trust);
  return {packet, trust, reader: async name => name === 'display.json' ? manifest : binary};
}

const loaded = [];
for (const [name, directory] of packages) loaded.push({name, directory, ...(await load(directory))});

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

const first = loaded[0];
const slot = new NativeDisplaySlot();
const stale = {kept: false, failedKept: false, staleKept: false, identity: null, reason: ''};
try {
  await slot.read(first.reader, first.trust);
  const mounted = slot.display?.packet.identity.displayAssetHash ?? null;
  stale.identity = mounted;
  await slot.read(async () => { throw new Error('controlled load failure'); }, first.trust).catch(() => {});
  stale.failedKept = slot.display?.packet.identity.displayAssetHash === mounted;
  const second = loaded[1];
  let releaseSlow = () => {};
  const gate = new Promise(resolve => { releaseSlow = resolve; });
  const delayed = async (name) => {
    await gate;
    return first.reader(name);
  };
  const staleLoad = slot.read(delayed, first.trust).then(() => 'committed', error => error);
  await slot.read(second.reader, second.trust);
  const afterNewer = slot.display?.packet.identity.displayAssetHash ?? null;
  releaseSlow();
  await staleLoad;
  stale.staleKept = slot.display?.packet.identity.displayAssetHash === afterNewer && afterNewer === second.packet.identity.displayAssetHash;
  stale.kept = Boolean(mounted) && stale.failedKept && stale.staleKept;
  stale.reason = stale.kept ? 'failed load kept the mounted display; a stale load did not overwrite the newer valid display' : 'mounted display was overwritten';
} finally { slot.dispose(); }

if (!stale.kept) {
  console.error(JSON.stringify(stale, null, 2));
  process.exit(1);
}

const report = {
  rounds: rounds.length,
  disposedGeometries: disposed,
  firstHeap: rounds[0]?.heapUsed,
  lastHeap: rounds[19]?.heapUsed,
  stale,
  packages: packages.map(([name, directory]) => ({name, directory})),
  foregroundListeners: 'NOT_RUN',
  foregroundRaf: 'NOT_RUN',
  vessel: 'Open tests/s08-lifecycle.html from the sampler --serve origin. Listener and rAF counts need a foreground page.',
  commands: [
    'cd <workbench>',
    'npm run build',
    'node tests/s08-lifecycle-check.mjs --evidence <dir> --design-a <design-A> --native-a <native-A> --ice <design-A-ice> --sculpted <sculpted>',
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
void fileURLToPath;
