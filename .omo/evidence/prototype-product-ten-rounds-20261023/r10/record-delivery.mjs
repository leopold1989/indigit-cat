import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync,spawnSync} from 'node:child_process';

const base='.omo/evidence/prototype-product-ten-rounds-20261023/r10';
const main='C:/Users/leiwu/indigit-cat';
const branch='codex/prototype-product-r9-r10-20261024';
const expected='86c5794d1133a7f3036c62697fd932a07a427f51';
const source=JSON.parse(fs.readFileSync(path.join(base,'source-binding.json'),'utf8'));
const hash=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const git=(cwd,...args)=>execFileSync('git',args,{cwd,encoding:'utf8',windowsHide:true}).trim();
assert.equal(git(main,'branch','--show-current'),'main');
assert.equal(git(main,'rev-parse','HEAD'),expected);
assert.equal(git(process.cwd(),'rev-parse','HEAD'),expected);
const remote=git(main,'ls-remote','--heads','origin','main',branch);
assert(remote.split('\n').length===2&&remote.split('\n').every(line=>line.startsWith(expected+'\t')));
assert.equal(git(main,'diff','--name-only',source.candidate,expected,'--','CMakeLists.txt','CMakePresets.json','src','include','adapters','cmake','tests','tools/design_study'),'');
const output=path.join(base,'main-delivery-1');fs.mkdirSync(output);
const receipt={observedAt:new Date().toISOString(),candidate:source.candidate,deliveredCommit:expected,remote,branch,main,productGitTreeUnchanged:true,commands:[],preservation:{},verified:false};
const python='C:/Python312/python.exe';
const env={...process.env,PATH:'C:/Windows/System32;C:/Windows;C:/Program Files/Git/cmd',PYTHONPATH:main,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8'};
try{
  for(const kind of ['help','ice-sealed','ev-sealed','ice-repacked','ev-repacked']){
    const argv=kind==='help'?['-m','tools.design_study','--help']:['-m','tools.design_study','verify','--bundle',path.join(main,base,'installed-attempt-1',kind+'-bundle')];
    const r=spawnSync(python,argv,{cwd:main,env,encoding:'utf8',windowsHide:true,timeout:60000,maxBuffer:1048576});
    const record={label:kind,argv:[python,...argv],cwd:main,exitCode:r.status,stdout:r.stdout,stderr:r.stderr,timedOut:r.error?.code==='ETIMEDOUT'};
    const file=path.join(output,kind+'.json');fs.writeFileSync(file,JSON.stringify(record,null,2)+'\n',{flag:'wx'});
    receipt.commands.push({label:kind,artifact:'main-delivery-1/'+kind+'.json',sha256:hash(file),exitCode:r.status});
    assert(r.status===0&&!r.error,kind);
    if(kind!=='help')assert.equal(JSON.parse(r.stdout).status,'verified');
  }
  const old=JSON.parse(fs.readFileSync('.omo/evidence/prototype-product-ten-rounds-20261023/r9/delivery.json','utf8'));
  for(const name of ['oldDraft','mainEvidence']){const item=old.preservation[name];assert.equal(hash(item.path),item.sha256);receipt.preservation[name]={...item,unchanged:true};}
  const raw=path.join(main,'car-data/Mean Results');let count=0,bytes=0;
  function scan(directory){for(const e of fs.readdirSync(directory,{withFileTypes:true})){const file=path.join(directory,e.name);assert(!e.isSymbolicLink());if(e.isDirectory())scan(file);else{assert(e.isFile());count++;bytes+=fs.statSync(file).size;}}}
  scan(raw);assert.equal(count,105);assert.equal(bytes,306013281);
  assert.equal(git(main,'ls-files','--','car-data/Mean Results'),'');
  receipt.preservation.rawData={path:raw,files:count,bytes,untracked:true,neverStaged:true,comparison:'same count and total bytes as initial preservation inventory; no content-equality claim beyond untouched scope'};
  receipt.mainStatus=git(main,'status','--short');
  receipt.verified=true;
}catch(error){receipt.failure={message:error.message,stack:error.stack};process.exitCode=1;}
finally{receipt.finished=new Date().toISOString();receipt.independentReview='not_independently_reviewed';receipt.scientificValidation='unvalidated';fs.writeFileSync(path.join(base,'delivery.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({verified:receipt.verified,deliveredCommit:expected,commands:receipt.commands.length,preservation:receipt.preservation,failure:receipt.failure}));}
