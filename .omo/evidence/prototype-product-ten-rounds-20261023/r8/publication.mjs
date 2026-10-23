import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

// One-shot evidence inventory; this does not run the product or stage Git files.
const root = path.dirname(fileURLToPath(import.meta.url));
const report = path.join(root, 'report');
const encodedOriginal = 'implementer tampered native/cases/17048d9130fbbb68d00cb324035a9228b11664e0ffaba62aced378d87434f054/result.csv';
const originalBytes = fs.readFileSync(path.join(report, encodedOriginal));
const capture = { path: encodedOriginal, bytes: originalBytes.length,
  sha256: crypto.createHash('sha256').update(originalBytes).digest('hex'),
  encoding: 'base64', data: originalBytes.toString('base64'),
  reason: 'Intentionally corrupted CSV ends with a blank line. Preserve exact bytes without weakening the Git whitespace gate; original remains locally.' };
fs.writeFileSync(path.join(report, 'original-raw-captures.json'),
  `${JSON.stringify(capture, null, 2)}\n`, { flag: 'wx' });
const selectedPng = new Set([
  ...['phone-light-top', 'phone-dark-top', 'desktop-light-top', 'desktop-dark-top',
    'wide-dark-top', 'large-text-top', 'source-link-opened', 'phone-dark-end',
    'desktop-light-end', 'keyboard-first-focus', 'phone-touch-disclosure',
    'phone-horizontal-keyboard'].map(n => `owned-report-legacy-v1/${n}.png`),
  ...['status', 'definition', 'records', 'targets', 'comparison', 'sensitivity',
    'sources'].map((n, i) => `owned-report-legacy-v1/desktop-light-section-${i}-${n}.png`),
  ...['phone-light-section-1-definition', 'phone-dark-section-2-records',
    'phone-light-section-3-targets', 'phone-dark-section-4-comparison',
    'phone-light-section-5-sensitivity', 'phone-dark-section-6-sources']
    .map(n => `owned-report-legacy-v1/${n}.png`),
  'owned-report-ev-v1/phone-dark-top.png',
  'owned-report-malicious-v1/phone-light-top.png',
  'owned-report-malicious-v1/desktop-dark-section-1-definition.png',
  'owned-report-missing-v1/desktop-light-section-5-sensitivity.png',
  'owned-report-comparison-v1/desktop-light-section-4-comparison.png',
  'owned-report-comparison-v1/desktop-dark-section-5-sensitivity.png',
]);
const published = [];
const localOnly = [];
function inventory(directory) {
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const absolute = path.join(directory, entry.name);
    if (entry.isSymbolicLink()) throw new Error(`Unexpected evidence link: ${absolute}`);
    if (entry.isDirectory()) { inventory(absolute); continue; }
    if (!entry.isFile()) throw new Error(`Unexpected evidence type: ${absolute}`);
    const relative = path.relative(report, absolute).replaceAll('\\', '/');
    const bytes = fs.readFileSync(absolute);
    const item = { path: `report/${relative}`, bytes: bytes.length,
      sha256: crypto.createHash('sha256').update(bytes).digest('hex') };
    const publish = relative !== encodedOriginal && (!relative.endsWith('.png') || selectedPng.has(relative)
      || relative.startsWith('owned-primitives-v4/')
      || relative.startsWith('owned-report-details-v1/'));
    (publish ? published : localOnly).push(item);
  }
}
inventory(report);
for (const name of selectedPng) {
  if (!published.some(item => item.path === `report/${name}`)) {
    throw new Error(`Missing selected capture: ${name}`);
  }
}
published.sort((a, b) => a.path.localeCompare(b.path));
localOnly.sort((a, b) => a.path.localeCompare(b.path));
const manifest = {
  candidate: '2812e194c20cc85b342b8b2474f5cd6f07e32aa0',
  tree: 'aa9115330de4f4ed3e5eadbce910ade232fe555a',
  purpose: 'Publish receipts/studies and durable manually inspected captures. One intentionally corrupted CSV is losslessly base64-encoded in report/original-raw-captures.json; its original and other automatic/diagnostic PNGs remain locally, hash-inventoried here. No originals deleted or silently claimed published. This inventory is not a new test run.',
  published, localOnly,
};
fs.writeFileSync(path.join(root, 'publication-manifest-v2.json'),
  `${JSON.stringify(manifest, null, 2)}\n`, { flag: 'wx' });
console.log(JSON.stringify({ published: published.length,
  publishedBytes: published.reduce((n, item) => n + item.bytes, 0),
  publishedPng: published.filter(item => item.path.endsWith('.png')).length,
  localOnlyPng: localOnly.filter(item => item.path.endsWith('.png')).length,
  encodedOriginals: 1 }));
