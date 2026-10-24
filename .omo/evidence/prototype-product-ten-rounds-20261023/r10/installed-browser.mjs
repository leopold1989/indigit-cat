import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const base = path.resolve('.omo/evidence/prototype-product-ten-rounds-20261023/r9/portable-report-browser-qa.mjs');
const bytes = fs.readFileSync(base);
const hash = value => crypto.createHash('sha256').update(value).digest('hex');
const publication = JSON.parse(fs.readFileSync('.omo/evidence/prototype-product-ten-rounds-20261023/r9/publication-manifest.json','utf8'));
assert.equal(hash(bytes),publication.files.find(item=>item.path.endsWith('/r9/portable-report-browser-qa.mjs')).sha256);
const source = bytes.toString('utf8');
const originalPurpose = 'Transport/integration acceptance of byte-identical R8 offline reports inside moved R9 bundles; not a new UI redesign or scientific validation';
assert(source.includes(originalPurpose));
const adapted = source.replace(originalPurpose,'Installed R10 ICE/EV workflow report and portable bundle integration acceptance; unchanged renderer, new actual native studies; not scientific validation').replaceAll('r9-browser-','r10-browser-');
await import('data:text/javascript;base64,'+Buffer.from(adapted).toString('base64'));
fs.writeFileSync(path.join(path.resolve(process.argv[3]),'driver-binding.json'),JSON.stringify({source:base,sourceSha256:hash(bytes),adaptedSourceSha256:hash(adapted),wrapperSha256:hash(fs.readFileSync(import.meta.filename)),changes:['receipt purpose','owned browser profile prefix'],note:'Reuse the already tested real-browser interaction/capture harness without mutating R9 evidence.'},null,2)+'\n',{flag:'wx'});
