import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';

const base = '.omo/evidence/prototype-product-ten-rounds-20261023/r10';
const digest = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const read = name => JSON.parse(fs.readFileSync(path.join(base,name),'utf8'));
const write = (name,value) => fs.writeFileSync(path.join(base,name),JSON.stringify(value,null,2)+'\n',{flag:'wx'});
const ref = name => ({path:name,sha256:digest(path.join(base,name))});
const source = read('source-binding.json');
const expectedReviewHash = process.argv[2];
assert(/^[a-f0-9]{64}$/.test(expectedReviewHash));
assert.equal(execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',windowsHide:true}).trim(),source.candidate);
for(const [file,hash] of Object.entries(source.files)) assert.equal(digest(file),hash,file);
const review = '.superpowers/sdd/prototype-product-ten-rounds-20261023/task-10-review.md';
assert.equal(digest(review),expectedReviewHash);
assert(fs.readFileSync(review,'utf8').includes(source.candidate));
fs.copyFileSync(review,path.join(base,'review.md'),fs.constants.COPYFILE_EXCL);
const native=read('native-attempt-1/receipt.json'), defaults=read('native-only-attempt-1/receipt.json');
const cli=read('installed-attempt-1/receipt.json'), browser=read('browser-attempt-1/receipt.json');
assert(native.passed&&defaults.passed&&cli.passed&&browser.passed);
assert(cli.checks.every(x=>x.pass)&&browser.checks.every(x=>x.pass));
assert(native.commands.every(x=>x.exitCode===0)&&defaults.commands.every(x=>x.exitCode===0));
const ctest=read('native-attempt-1/ctest-result.json');
assert(ctest.stdout.includes('100% tests passed, 0 tests failed out of 250'));
assert.equal(native.ctestLog.pythonSummaries[0].tests,185);
const common={candidate:source.candidate,tree:source.tree,sourceAggregate:source.aggregateSha256,scientificValidation:'unvalidated',independentReview:'not_independently_reviewed',commercialReadiness:'not_assessed'};
write('happy.json',{...common,verdict:'pass',installed:ref('installed-attempt-1/receipt.json'),manual:ref('manual-qa.md'),browser:ref('browser-attempt-1/receipt.json'),actualNativeRunCases:12,actualNativeReplays:12,commands:cli.commands.length,checks:cli.checks.length,bundles:cli.bundles.map(b=>({name:b.name,status:b.verified.status,replay:b.replay.state,consumed:b.reverified.replay_consumed,remaining:b.reverified.replay_remaining})),delivery:'Separate delivery.json records observed remote publication; not presumed here.'});
write('failure.json',{...common,verdict:'pass',receipt:ref('installed-attempt-1/receipt.json'),negativeCommands:cli.commands.filter(c=>c.exitCode!==0).map(c=>({label:c.label,exitCode:c.exitCode,artifact:c.artifact})),deterministicRedGreen:ref('implementation/implementer-verification.json'),notes:ref('preparation-notes.md')});
write('regression.json',{...common,verdict:'pass',native:ref('native-attempt-1/receipt.json'),nativeOnly:ref('native-only-attempt-1/receipt.json'),ctestEntries:250,pythonTests:185,pythonSeconds:native.ctestLog.pythonSummaries[0].seconds,ctestLog:ref('native-attempt-1/LastTest.log.gz'),freshNativeBuild:true,solver:native.installed.solver,review:ref('review.md'),codeQualityStatus:'WATCH',nonblockingFinding:'R10-L1: retained fresh-prefix CMake developer warning; no product change required by reviewer',browserCleanup:browser.cleanup,manual:ref('qa-lane.json')});
write('review-lane.json',{...common,lane:'gateReview',by:'study_r2_review',verdict:'APPROVE',review:ref('review.md'),context:'Existing seat reused after fresh-agent cap rejection; same-family supplementary engineering review, not independent science gate.'});
const files=[];
function include(relative){const file=path.join(base,relative);const stat=fs.lstatSync(file);assert(!stat.isSymbolicLink());if(stat.isDirectory()){for(const entry of fs.readdirSync(file).sort())include(relative?relative+'/'+entry:entry);}else{assert(stat.isFile());assert(!/\.(exe|dll|zip|cad)$/i.test(relative));files.push({path:base+'/'+relative,size_bytes:stat.size,sha256:digest(file)});}}
for(const name of fs.readdirSync(base).sort()) if(name!=='publication-manifest.json') include(name);
for(const name of ['record-delivery.mjs','delivery.json']){const file='.omo/evidence/prototype-product-ten-rounds-20261023/r9/'+name;files.push({path:file,size_bytes:fs.statSync(file).size,sha256:digest(file)});}
write('publication-manifest.json',{...common,files,created:new Date().toISOString(),excludes:['manifest self-reference','native binaries and build trees','owned temporary directories','raw external data','unrelated user drafts'],emptyDirectories:'Git stores files; original command and bundle inventories record any empty directories.'});
console.log(JSON.stringify({candidate:source.candidate,files:files.length,bytes:files.reduce((n,x)=>n+x.size_bytes,0),reviewSha256:expectedReviewHash}));
