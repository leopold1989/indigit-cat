import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';

const base=process.cwd();
const evidence=resolve('.omo/evidence/prototype-product-ten-rounds-20261023/r8/report');
const output=join(evidence,'root-report-cli-qa.json');
if(existsSync(output)) throw new Error('Refusing to replace prior QA');
const hash=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
function tree(root,prefix='') {
  const entries={};
  for(const entry of readdirSync(root,{withFileTypes:true})) {
    const relative=prefix+entry.name;
    const path=join(root,entry.name);
    if(entry.isSymbolicLink()) throw new Error('Unexpected reparse in QA copy');
    if(entry.isDirectory()) Object.assign(entries,tree(path,relative+'/'));
    else entries[relative]={sha256:hash(path),bytes:statSync(path).size};
  }
  return entries;
}
const receipt={started:new Date().toISOString(),purpose:'Actual report CLI over retained real native studies; no new native launch',results:[],libraryReads:[],artifacts:[],passed:false};
const oracleCode=`import json,sys
from pathlib import Path
from tools.design_study.report_snapshot import compose_report_snapshot
s=compose_report_snapshot(Path(sys.argv[1]))
def show(v):
    return '缺失' if v is None else str(v)
rows=[]
for case in s.records.cases:
    for m in case.metrics:
        rows.append(dict(name=m.name,value=show(m.value)+' '+m.unit,state=str(m.state),facts={
            'case_id':m.case_id,'column':show(m.column),'data row (zero-based)':show(m.row),
            'actual endpoint / s':show(m.end_time_s),'reduction':m.method,
            'frame / mechanical meaning':m.frame,'CSV SHA-256':show(m.csv_sha256),'reason':m.reason}))
print(json.dumps(dict(index_sha256=s.index_sha256,rows=rows),ensure_ascii=True))`;
function invoke(args) {
  const argv=['-m','tools.design_study',...args];
  const child=spawnSync('C:/Python312/python.exe',argv,{cwd:base,env:{...process.env,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1'},encoding:'utf8',timeout:60000});
  const result={argv:['C:/Python312/python.exe',...argv],exit:child.status,stdout:child.stdout,stderr:child.stderr,error:child.error?.message};
  receipt.results.push(result);
  return result;
}
function requireThat(condition,reason) { if(!condition) throw new Error(reason); }
try {
  for(const name of ['legacy','ev','missing','comparison','malicious']) {
    const study=join(evidence,'root-windows-copies',name);
    const before=tree(study);
    const file='review 中文.html';
    const path=join(study,file);
    const result=invoke(['report','--study',study,'--output',path]);
    requireThat(result.exit===0,`${name} generation failed: ${result.stderr}`);
    const artifact=JSON.parse(result.stdout).artifact;
    const after=tree(study);
    requireThat(artifact.sha256===hash(path),`${name} receipt hash mismatch`);
    delete after[file];
    requireThat(JSON.stringify(before)===JSON.stringify(after),`${name} original bytes changed`);
    const html=readFileSync(path,'utf8');
    requireThat(html.includes('未校准研究原型')&&!html.includes('\ufffd'),`${name} UTF8 text corrupt`);
    const oracleArgs=['-c',oracleCode,study];
    const oracle=spawnSync('C:/Python312/python.exe',oracleArgs,{cwd:base,env:{...process.env,PYTHONUTF8:'1',PYTHONDONTWRITEBYTECODE:'1'},encoding:'utf8',timeout:60000});
    receipt.libraryReads.push({argv:['C:/Python312/python.exe',...oracleArgs],exit:oracle.status,stdout:oracle.stdout,stderr:oracle.stderr});
    requireThat(oracle.status===0,`${name} oracle read failed`);
    receipt.artifacts.push({name,path,sha256:hash(path),bytes:statSync(path).size,sourceBefore:before,sourceUnchanged:true,oracle:JSON.parse(oracle.stdout)});
    const protectedTree=tree(study);
    const repeated=invoke(['report','--study',study,'--output',path]);
    requireThat(repeated.exit!==0,`${name} overwrite accepted`);
    requireThat(JSON.stringify(protectedTree)===JSON.stringify(tree(study)),`${name} overwrite mutated tree`);
  }
  for(const name of ['tampered','unknown-schema']) {
    const study=join(evidence,'root-windows-copies',name);
    const before=tree(study);
    const result=invoke(['report','--study',study,'--output',join(study,'must-not-exist.html')]);
    requireThat(result.exit!==0,`${name} invalid input accepted`);
    requireThat(JSON.stringify(before)===JSON.stringify(tree(study)),`${name} rejected tree mutated`);
  }
  const help=invoke(['report','--help']);
  requireThat(help.exit===0,'help failed');
  receipt.passed=true;
} catch(error) {
  receipt.failure={message:error.message,stack:error.stack}; process.exitCode=1;
} finally {
  receipt.finished=new Date().toISOString();
  writeFileSync(output,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({passed:receipt.passed,artifacts:receipt.artifacts.map(x=>({name:x.name,path:x.path,bytes:x.bytes})),failure:receipt.failure,commands:receipt.results.length}));
}
