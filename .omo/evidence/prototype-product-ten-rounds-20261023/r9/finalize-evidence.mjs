import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';

const root = process.cwd();
const base = '.omo/evidence/prototype-product-ten-rounds-20261023/r9';
const evidence = path.join(root, base);
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const read = file => JSON.parse(fs.readFileSync(path.join(evidence, file), 'utf8'));
const write = (file, data) => fs.writeFileSync(path.join(evidence, file), JSON.stringify(data, null, 2) + '\n', {flag:'wx'});
const source = read('source-binding.json');
const current = execFileSync('git', ['rev-parse', 'HEAD'], {encoding:'utf8', windowsHide:true}).trim();
assert.equal(current, source.head);
for (const [file, digest] of Object.entries(source.files)) assert.equal(hash(path.join(root, file)), digest, file);
const reviewSource = path.join(root, '.superpowers/sdd/prototype-product-ten-rounds-20261023/task-9-review.md');
assert.equal(hash(reviewSource), '37673332535f82eb58578d46c3f18c9d623ae42b087a348c7c3eb64fcb79c182');
fs.copyFileSync(reviewSource, path.join(evidence, 'review.md'), fs.constants.COPYFILE_EXCL);
const cli = read('root-cli-attempt-2/receipt.json');
const browser = read('browser-attempt-3/receipt.json');
const suite = read('final-verification-1/receipt.json');
assert(cli.passed && browser.passed && suite.passed);
assert(cli.checks.every(item => item.pass) && browser.checks.every(item => item.pass));
const ref = file => ({path:file, sha256:hash(path.join(evidence, file))});
const common = {candidate:source.head, tree:source.tree, sourceAggregate:source.aggregate_sha256, scientificValidation:'unvalidated', independentReview:'not_independently_reviewed'};
write('happy.json', {...common, verdict:'pass', cli:ref('root-cli-attempt-2/receipt.json'), browser:ref('browser-attempt-3/receipt.json'), manual:ref('manual-qa.md'), movedStudies:cli.bundles.map(item => ({name:item.name, verifyStatus:item.verified.status, nativeReplay:item.replay.state, consumed:item.replay.invocations_consumed, remaining:item.replay.invocations_remaining, emptyLockPreserved:item.lockedTree['replays/lock/']})), observedCommands:cli.commands.length, browserCaptures:browser.captures.length});
write('failure.json', {...common, verdict:'pass', rejectionEvidence:ref('root-cli-attempt-2/receipt.json'), rejectionCommands:cli.commands.filter(item => item.exitCode !== 0).map(item => ({label:item.label, exitCode:item.exitCode})), priorFailure:ref('root-cli-attempt-1/receipt.json'), deterministicRedGreen:ref('implementation/revision-1-verification.json'), noBudgetRefund:true});
write('regression.json', {...common, verdict:'pass', fullPython:ref('final-verification-1/full-python.json'), sourceBinding:ref('source-binding.json'), actualNativeReplayCount:12, freshNativeBuild:false, historicalSolver:cli.solver, developmentReview:ref('review.md'), codeQualityStatus:'CLEAR', manualQa:ref('manual-qa.md'), browserCleanup:browser.cleanup, cliCleanup:cli.cleanup, delivery:'delivery.json records the separately observed branch push; not yet fabricated here'});
const selected = [];
function include(relative) {
  const file = path.join(evidence, relative);
  const info = fs.lstatSync(file);
  assert(!info.isSymbolicLink());
  if (info.isDirectory()) {
    for (const name of fs.readdirSync(file).sort()) include(relative + '/' + name);
  } else {
    assert(info.isFile());
    assert(!/\.(exe|dll|zip|cad)$/i.test(relative));
    selected.push({path:base + '/' + relative, size_bytes:info.size, sha256:hash(file)});
  }
}
for (const name of ['bind-source.mjs','precommit-binding.json','source-binding.json','prepare-evidence.mjs','finalize-evidence.mjs','manual-qa.md','review.md','happy.json','failure.json','regression.json','implementation','root-cli-qa.mjs','root-cli-attempt-1','root-cli-attempt-2','replay-diagnostic.mjs','final-verification.mjs','final-verification-1','portable-report-browser-qa.mjs','browser-attempt-1/receipt.json','browser-attempt-2/receipt.json','browser-attempt-3']) include(name);
selected.sort((a,b) => a.path.localeCompare(b.path));
write('publication-manifest.json', {...common, generatedAt:new Date().toISOString(), files:selected, excludes:['publication-manifest.json self-reference','duplicate browser-attempt-2 PNGs','owned temporary trees','native binaries','raw external data'], emptyDirectories:'See original JSON inventories, because Git stores files rather than empty directories.'});
console.log(JSON.stringify({selected:selected.length, bytes:selected.reduce((n,item)=>n+item.size_bytes,0), candidate:source.head, verdict:'pass'}));
