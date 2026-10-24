import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const evidence = path.join(root, '.omo/evidence/prototype-product-ten-rounds-20261023/r9');
const scratch = 'C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-implementer.Vt0Jc3';
const privateRoot = path.join(root, '.superpowers/sdd/prototype-product-ten-rounds-20261023');
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const copy = (source, destination) => {
  fs.copyFileSync(source, destination, fs.constants.COPYFILE_EXCL);
  assert.equal(hash(source), hash(destination));
  return {source, destination: path.relative(evidence, destination).replaceAll('\\', '/'), sha256: hash(destination), bytes: fs.statSync(destination).size};
};
const target = path.join(evidence, 'implementation');
fs.mkdirSync(target);
const records = [];
for (const name of ['pin.json', 'red-cli.json', 'green-initial.json', 'implementer-verification.json', 'final-source-hashes.json', 'revision-1-verification.json', 'revision-1-source-hashes.json', 'implementer-native-qa.py']) records.push(copy(path.join(scratch, name), path.join(target, name)));
for (const name of ['task-9-brief.md', 'task-9-report.md']) records.push(copy(path.join(privateRoot, name), path.join(target, name)));
records.push(copy(path.join(privateRoot, 'review-93de684..fcbf4c0.diff'), path.join(target, 'product.diff')));
fs.writeFileSync(path.join(target, 'copy-receipt.json'), JSON.stringify({copiedAt: new Date().toISOString(), files: records, historicalEvidence: ['implementer-verification.json', 'final-source-hashes.json'], finalEvidence: ['revision-1-verification.json', 'revision-1-source-hashes.json'], note: 'Earlier 176-test and native diagnostics belong to the earlier candidate. Root final 180-test/CLI/browser evidence binds the final 21 files. Owned temporary trees remain local until final cleanup.'}, null, 2) + '\n', {flag:'wx'});
console.log(JSON.stringify({copied: records.length, bytes: records.reduce((sum, item) => sum + item.bytes, 0), destination: target}));
