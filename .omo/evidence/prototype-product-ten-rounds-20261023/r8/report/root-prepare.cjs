const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {spawnSync} = require('node:child_process');

const root = path.resolve(__dirname, '../../../../..');
const evidence = path.resolve(__dirname);
const studies = path.join(evidence, 'root-studies-normal-node');
const sourceBase = path.join(root, '.omo/evidence/prototype-product-ten-rounds-20261023');
const sha = data => crypto.createHash('sha256').update(data).digest('hex');
function inventory(dir) {
  const rows = [];
  for (const entry of fs.readdirSync(dir, {withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))) {
    const file = path.join(dir, entry.name);
    if (entry.isSymbolicLink()) throw new Error('Link in QA source: ' + file);
    if (entry.isDirectory()) for (const row of inventory(file)) rows.push({...row,path:entry.name+'/'+row.path});
    else if (entry.isFile()) {const data=fs.readFileSync(file); rows.push({path:entry.name,bytes:data.length,sha256:sha(data)});}
    else throw new Error('Nonregular QA source: '+file);
  }
  return rows;
}
function save(name, value) {
  fs.writeFileSync(path.join(evidence,name),JSON.stringify(value,null,2)+'\n',{flag:'wx'});
}
if (!fs.existsSync(path.join(root,'tools/design_study/cli.py'))) throw new Error('Wrong task root');
if (fs.existsSync(studies)) throw new Error('Refusing existing QA destination');
fs.mkdirSync(studies);
const specs = [
  ['legacy', 'r7/root native 中文 sensitivity'],
  ['ev', 'r7/studies/implementer EV sensitivity'],
  ['missing', 'r7/root missing baseline'],
  ['comparison', 'r6/root native 中文 comparison'],
  ['tampered', 'r8/snapshot/root tampered CSV'],
  ['unknown-schema', 'r8/snapshot/root unknown schema'],
];
const copies = [];
for (const [name,relative] of specs) {
  const source = path.join(sourceBase,relative), destination = path.join(studies,name);
  const before=inventory(source);
  console.log('Preparing preserved copy:',name);
  fs.cpSync(path.relative(root,source),path.relative(root,destination),{recursive:true,errorOnExist:true,force:false,dereference:false});
  const after=inventory(source), copied=inventory(destination);
  if (JSON.stringify(before)!==JSON.stringify(after)||JSON.stringify(before)!==JSON.stringify(copied)) throw new Error('QA copy mismatch '+name);
  copies.push({name,source,destination,files:before});
}
save('root-copy-receipt.json',{copies,sourcePreserved:true});
const input=JSON.parse(fs.readFileSync(path.join(root,'tests/design_study/fixtures/four_cases.json'),'utf8'));
input.study_id='r8_inert_title';
input.title='离线审阅 <script>globalThis.R8_INJECTED=1</script> "quoted" & 中文';
input.candidates[0].label='基准 <img src=x onerror="globalThis.R8_INJECTED=2">';
input.baseline['mass-kg'].reference='javascript:globalThis.R8_INJECTED=3';
const inputPath=path.join(evidence,'root-malicious-input.json');
fs.writeFileSync(inputPath,JSON.stringify(input,null,2)+'\n',{flag:'wx'});
const args=['-m','tools.design_study','run','--input',inputPath,'--solver',path.join(root,'build/ten-rounds-baseline/vehicle_cli.exe'),'--output',path.join(studies,'malicious'),'--build-receipt',path.join(sourceBase,'r3/build-receipt.json')];
const sdk='C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const childEnv={...process.env,PYTHONDONTWRITEBYTECODE:'1',PYTHONUTF8:'1',PATH:sdk+'/qt/Tools/mingw1310_64/bin;'+sdk+'/qt/6.8.3/mingw_64/bin;'+process.env.PATH,GCC_EXEC_PREFIX:sdk+'/qt/Tools/mingw1310_64/lib/gcc/'};
const run=spawnSync('C:/Python312/python.exe',args,{cwd:root,encoding:'utf8',timeout:100000,maxBuffer:8*1024*1024,env:childEnv});
const receipt={executable:'C:/Python312/python.exe',args,cwd:root,exitCode:run.status,signal:run.signal,stdout:run.stdout,stderr:run.stderr,error:run.error?.message??null,inputSha256:sha(fs.readFileSync(inputPath)),note:'Fresh actual native execution for report text-injection QA, not scientific validation.'};
save('root-malicious-native-run.json',receipt);
if (run.status!==0) {console.log(JSON.stringify(receipt));process.exitCode=1;} else console.log(JSON.stringify({copies:copies.map(x=>({name:x.name,files:x.files.length})),nativeExit:run.status,maliciousStudy:path.join(studies,'malicious')}));
