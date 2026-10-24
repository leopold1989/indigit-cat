import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {gzipSync, gunzipSync} from 'node:zlib';
import {execFileSync} from 'node:child_process';

const prefix = '.omo/evidence/prototype-product-ten-rounds-20261023/r9/';
const manifestPath = prefix + 'publication-manifest.json';
const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
manifest.archivedInputs = [];
for (const name of ['implementation/product.diff', 'implementation/task-9-brief.md']) {
  const original = prefix + name;
  const bytes = fs.readFileSync(original);
  const compressed = gzipSync(bytes, {level:9});
  const archive = original + '.gz';
  fs.writeFileSync(archive, compressed, {flag:'wx'});
  assert.deepEqual(gunzipSync(compressed), bytes);
  const record = manifest.files.find(item => item.path === original);
  assert.equal(record.sha256, hash(bytes));
  manifest.archivedInputs.push({original, original_sha256:record.sha256, original_bytes:record.size_bytes, archive, reason:'Preserve exact raw review input including diff context markers/brief terminal blank lines without weakening repository whitespace gates.'});
  record.path = archive;
  record.sha256 = hash(compressed);
  record.size_bytes = compressed.length;
  execFileSync('git', ['restore', '--staged', '--', original], {windowsHide:true});
}
const script = prefix + path.basename(import.meta.filename);
manifest.files.push({path:script, sha256:hash(fs.readFileSync(script)), size_bytes:fs.statSync(script).size});
manifest.files.sort((a,b) => a.path.localeCompare(b.path));
manifest.excludes.push('uncompressed review diff and brief retained locally; exact bytes published as gzip');
manifest.publicationAdjustments = ['Initial Git argv exceeded the Windows command length; staging uses an explicit NUL-delimited stdin pathspec.', 'Raw diff context markers and the original brief terminal blank lines trigger git diff --check as newly added text. Gzip preserves original bytes and hashes without changing source or weakening whitespace rules.'];
fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');
execFileSync('git', ['add', '-f', '--pathspec-from-file=-', '--pathspec-file-nul'], {input:[...manifest.files.map(item=>item.path),manifestPath].join('\0')+'\0',windowsHide:true});
console.log(JSON.stringify({selected:manifest.files.length, bytes:manifest.files.reduce((n,item)=>n+item.size_bytes,0), archives:manifest.archivedInputs.map(item=>item.archive)}));
