import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const project = process.cwd();
const output = resolve(process.argv[2]);
if (existsSync(output)) throw new Error('Verification output must be new');
mkdirSync(output, { recursive:true });
const owned = mkdtempSync('C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ/r9-final-');
const hash = path => createHash('sha256').update(readFileSync(path)).digest('hex');
function git(...args) {
  const r=spawnSync('git',args,{cwd:project,encoding:'utf8',windowsHide:true});
  if(r.status!==0) throw new Error(r.stderr);
  return r.stdout;
}
const paths = [...new Set(git('ls-files','-z','--cached','--others','--exclude-standard','--','tools/design_study','tests/design_study').split('\0').filter(Boolean))].sort();
const snapshot = () => Object.fromEntries(paths.map(path=>[path,hash(path)]));
const receipt = { started:new Date().toISOString(), project, owned, head:git('rev-parse','HEAD').trim(), status:git('status','--short'), sources:snapshot(), commands:[], passed:false };
const env = { ...process.env, PYTHONDONTWRITEBYTECODE:'1', PYTHONIOENCODING:'utf-8', TMP:owned, TEMP:owned, TMPDIR:owned };
try {
  for(const [name,argv] of [
    ['full-python',['C:/Python312/python.exe','-m','unittest','discover','-s','tests/design_study','-v']],
    ['diff-check',['git','diff','--check']],
  ]) {
    const started=new Date().toISOString();
    const r=spawnSync(argv[0],argv.slice(1),{cwd:project,env,encoding:'utf8',windowsHide:true,timeout:600000,maxBuffer:16777216});
    const result={name,argv,cwd:project,started,finished:new Date().toISOString(),exitCode:r.status,stdout:r.stdout,stderr:r.stderr,error:r.error?.message};
    const file=join(output,name+'.json');
    writeFileSync(file,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
    receipt.commands.push({name,path:file,sha256:hash(file),exitCode:r.status});
    if(r.status!==0||r.error) throw new Error(name+' failed');
  }
  if(JSON.stringify(receipt.sources)!==JSON.stringify(snapshot())) throw new Error('Source bytes changed during verification');
  receipt.passed=true;
} catch(error) { receipt.failure={message:error.message,stack:error.stack};process.exitCode=1; }
finally {
  receipt.finished=new Date().toISOString();
  receipt.cleanup={testTempRoot:owned,retainedForEvidence:true,synchronousChildrenFinished:true,sourceBytecodeDisabled:true};
  writeFileSync(join(output,'receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({passed:receipt.passed,commands:receipt.commands,failure:receipt.failure,owned}));
}
