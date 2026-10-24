import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {gzipSync} from 'node:zlib';

const base = '.omo/evidence/prototype-product-ten-rounds-20261023/r10';
const binding = JSON.parse(fs.readFileSync(path.join(base,'source-binding.json'),'utf8'));
const git = (...args) => execFileSync('git',args,{windowsHide:true});
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
assert.equal(git('rev-parse','HEAD').toString().trim(),binding.candidate);
const output = path.join(base,'implementation');
if(fs.existsSync(output)) assert.equal(fs.readdirSync(output).length,0,'Only the empty, owned failed preparation directory may be reused');
else fs.mkdirSync(output);
const child = 'C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r10-implementer.vzjuwk';
const report = '.superpowers/sdd/prototype-product-ten-rounds-20261023/task-10-report.md';
const copies = [
  [report,'report.md','f6113e23debcea36de79e33d4909a7d087910498b8566c335fe3842abeb28527'],
  [path.join(child,'implementer-verification.json'),'implementer-verification.json','2420d5d57b83ba6b1c03cbf1368a58b51dbcfc59416f04e62cff7af7988a55bf'],
  [path.join(child,'final-source-hashes.json'),'initial-source-hashes.json','8a400a486ed355d6e3f8399b01815c8c493dce9556d89a2c8e401d67fc14e289'],
  [path.join(child,'doc-revision-source-hashes.json'),'doc-revision-source-hashes.json','f80810f5bcee3fc3371c0e6822910f0588a4a27d4026b9f98f6c65524ce03c24'],
  [path.join(child,'doc-revision-verification.json'),'doc-revision-verification.json','a9b5d2677d0e0fd9d43fd588e19d3dba9c15268b81060cfbdaf55af66a5da2d6']
];
for(const [source,name,expected] of copies){assert.equal(hash(source),expected);fs.copyFileSync(source,path.join(output,name),fs.constants.COPYFILE_EXCL);}
for(const [name,args] of [
  ['r10-product.diff.gz',['diff','--no-ext-diff','910e97cd96fa9ee88baa2ea633bc0aa5a13f2b3f','78e39741dfaa3a3351b4677d309cf9e9c7dc90e4','--','CMakeLists.txt','tests','tools/design_study']],
  ['branch-product.diff.gz',['diff','--no-ext-diff',binding.upstream,binding.candidate,'--','CMakeLists.txt','tests','tools/design_study']],
  ['status.txt.gz',['status','--short']]
])fs.writeFileSync(path.join(output,name),gzipSync(git(...args),{level:9}),{flag:'wx'});
console.log(JSON.stringify({candidate:binding.candidate,copied:copies.length,diffArchives:3,output}));
