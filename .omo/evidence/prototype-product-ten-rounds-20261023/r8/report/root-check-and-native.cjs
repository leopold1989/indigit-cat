const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const {spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'../../../../..'), sourceBase=path.join(root,'.omo/evidence/prototype-product-ten-rounds-20261023');
const studies=path.join(__dirname,'root-windows-copies');
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
function inventory(dir) {
  const rows=[];
  for(const e of fs.readdirSync(dir,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))) {
    const file=path.join(dir,e.name);
    if(e.isSymbolicLink()) throw new Error('Unexpected link: '+file);
    if(e.isDirectory()) for(const r of inventory(file)) rows.push({...r,path:e.name+'/'+r.path});
    else if(e.isFile()) {const d=fs.readFileSync(file);rows.push({path:e.name,bytes:d.length,sha256:sha(d)});}
    else throw new Error('Nonregular file: '+file);
  }
  return rows;
}
function save(name,value){fs.writeFileSync(path.join(__dirname,name),JSON.stringify(value,null,2)+'\n',{flag:'wx'});}
const specs=[['legacy','r7/root native 中文 sensitivity'],['ev','r7/studies/implementer EV sensitivity'],['missing','r7/root missing baseline'],['comparison','r6/root native 中文 comparison'],['tampered','r8/snapshot/root tampered CSV'],['unknown-schema','r8/snapshot/root unknown schema']];
const copies=specs.map(([name,relative])=>{
  const source=path.join(sourceBase,relative),destination=path.join(studies,name),original=inventory(source),copied=inventory(destination);
  if(JSON.stringify(original)!==JSON.stringify(copied))throw new Error('Copy mismatch '+name);
  return{name,source,destination,files:original};
});
save('root-windows-copy-hashes.json',{copies,exactBytes:true});
const input=JSON.parse(fs.readFileSync(path.join(root,'tests/design_study/fixtures/four_cases.json'),'utf8'));
input.study_id='r8_inert_title';
input.title='离线审阅 <script>globalThis.R8_INJECTED=1</script> "quoted" & 中文';
input.candidates[0].label='基准 <img src=x onerror="globalThis.R8_INJECTED=2">';
input.baseline['mass-kg'].reference='javascript:globalThis.R8_INJECTED=3';
const inputPath=path.join(__dirname,'root-malicious-input.json');
fs.writeFileSync(inputPath,JSON.stringify(input,null,2)+'\n',{flag:'wx'});
const args=['-m','tools.design_study','run','--input',inputPath,'--solver',path.join(root,'build/ten-rounds-baseline/vehicle_cli.exe'),'--output',path.join(studies,'malicious'),'--build-receipt',path.join(sourceBase,'r3/build-receipt.json')];
const sdk='C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const env={...process.env,PYTHONDONTWRITEBYTECODE:'1',PYTHONUTF8:'1'};
const envPath=Object.keys(env).find(k=>k.toLowerCase()==='path')??'PATH';
env[envPath]=sdk+'/qt/Tools/mingw1310_64/bin;'+sdk+'/qt/6.8.3/mingw_64/bin;'+env[envPath];
env.GCC_EXEC_PREFIX=sdk+'/qt/Tools/mingw1310_64/lib/gcc/';
const run=spawnSync('C:/Python312/python.exe',args,{cwd:root,encoding:'utf8',timeout:100000,maxBuffer:8*1024*1024,env});
const receipt={executable:'C:/Python312/python.exe',args,cwd:root,exitCode:run.status,signal:run.signal,stdout:run.stdout,stderr:run.stderr,error:run.error?.message??null,inputSha256:sha(fs.readFileSync(inputPath)),note:'Fresh actual native execution for report text-injection QA, not scientific validation.'};
save('root-malicious-native-run.json',receipt);
if(run.status!==0){console.log(JSON.stringify(receipt));process.exitCode=1;}else console.log(JSON.stringify({copies:copies.map(x=>({name:x.name,files:x.files.length})),nativeExit:run.status,maliciousStudy:path.join(studies,'malicious')}));
