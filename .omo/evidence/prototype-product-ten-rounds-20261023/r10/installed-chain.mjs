import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync, execFileSync} from 'node:child_process';

const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const project = fs.realpathSync(process.cwd());
const installed = fs.realpathSync(config.installedRoot);
const moduleRoot = path.join(installed, 'share/vehicle');
const solver = path.join(installed, 'bin/vehicle_cli.exe');
const evidence = path.resolve(config.evidenceDirectory);
const parent = fs.realpathSync('C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ');
assert(!fs.existsSync(evidence));
assert(evidence.startsWith(project + path.sep + '.omo' + path.sep + 'evidence' + path.sep));
const owned = fs.mkdtempSync(path.join(parent, 'r10-installed-'));
fs.mkdirSync(evidence, {recursive:true});
const hash = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const git = (...args) => execFileSync('git', args, {cwd:project,encoding:'utf8',windowsHide:true}).trim();
assert.equal(git('rev-parse','HEAD'), config.expectedCommit);
const python = 'C:/Python312/python.exe';
const env = {...process.env, PATH:'C:/Windows/System32;C:/Windows;C:/Program Files/Git/cmd', PYTHONPATH:moduleRoot, PYTHONNOUSERSITE:'1', PYTHONDONTWRITEBYTECODE:'1', PYTHONIOENCODING:'utf-8', TEMP:owned, TMP:owned, TMPDIR:owned};
const receipt = {started:new Date().toISOString(), project, candidate:config.expectedCommit, tree:git('rev-parse','HEAD^{tree}'), installed, moduleRoot, solver:{path:solver,sha256:hash(solver)}, buildReceipt:{path:config.buildReceipt,sha256:hash(config.buildReceipt)}, owned, commands:[], checks:[], bundles:[], passed:false};
const write = (file, value) => fs.writeFileSync(file, JSON.stringify(value,null,2)+'\n', {flag:'wx'});
const check = (label, pass, detail) => {receipt.checks.push({label,pass,detail}); assert(pass,label);};
function tree(root, prefix='') {
  const result = {};
  for (const entry of fs.readdirSync(root,{withFileTypes:true}).sort((a,b)=>a.name.localeCompare(b.name))) {
    const name = prefix + entry.name, file = path.join(root,entry.name);
    assert(!entry.isSymbolicLink());
    if (entry.isDirectory()) {result[name+'/']={directory:true};Object.assign(result,tree(file,name+'/'));}
    else {assert(entry.isFile()); result[name]={bytes:fs.statSync(file).size,sha256:hash(file)};}
  }
  return result;
}
function invoke(label, args, expected=0, options={}) {
  const argv = options.raw ? args : ['-m','tools.design_study',...args];
  const started = new Date().toISOString();
  const result = spawnSync(python,argv,{cwd:owned,env:{...env,...options.env},encoding:'utf8',windowsHide:true,timeout:180000,maxBuffer:16777216});
  const record = {label,argv:[python,...argv],cwd:owned,environment:{PATH:options.env?.PATH??env.PATH,PYTHONPATH:moduleRoot,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1'},started,finished:new Date().toISOString(),exitCode:result.status,stdout:result.stdout,stderr:result.stderr,timedOut:result.error?.code==='ETIMEDOUT',error:result.error?.message};
  const output = 'command-'+String(receipt.commands.length+1).padStart(2,'0')+'.json';
  write(path.join(evidence,output),record);
  receipt.commands.push({...record,artifact:output,sha256:hash(path.join(evidence,output))});
  check(label+': expected exit',result.status===expected&&!result.error,{observed:result.status,expected,artifact:output});
  return options.plain ? result.stdout : result.stdout.trim() ? JSON.parse(result.stdout) : null;
}
function rights(study, name) {
  const declaration = {redistribution:'granted',basis:'original_content',authority:'indigit-cat authored synthetic example and acceptance output operator',terms:'Permission to redistribute these original assumed software examples and generated acceptance records. Not manufacturer measurements or independently validated data.'};
  const entries = tree(study);
  const wrappers = new Set(['bundle.json','bundle-rights.json','RECONSTRUCT.txt']);
  const result = {schema:'longitudinal-design-rights-1',study_identity:JSON.parse(fs.readFileSync(path.join(study,'execution.json'),'utf8')).study_identity,operator:'indigit-cat root acceptance operator',metadata_rights:declaration,artifacts:Object.entries(entries).filter(([name,value])=>!value.directory&&!wrappers.has(name)).map(([name,value])=>({path:name,size_bytes:value.bytes,sha256:value.sha256,...declaration}))};
  const file = path.join(owned,name+'-rights.json'); write(file,result); return file;
}
try {
  receipt.installedBefore = tree(installed);
  const help = invoke('installed-cli-help',['--help'],0,{plain:true});
  check('installed help exposes complete workflow', ['validate','plan','run','inspect','evaluate','compare','sensitivity','report','bundle','verify','replay'].every(command=>help.includes(command)), null);
  const originCode = "import importlib,json,pathlib,pkgutil,tools.design_study as p; root=pathlib.Path(p.__file__).resolve().parent; modules={m.name:str(pathlib.Path(importlib.import_module(p.__name__+'.'+m.name).__file__).resolve()) for m in pkgutil.iter_modules(p.__path__) if m.name!='__main__'}; print(json.dumps({'root':str(root),'modules':modules}))";
  const origins = invoke('installed-module-origins',['-c',originCode],0,{raw:true});
  check('all imported modules belong to installed package',path.resolve(origins.root)===path.join(moduleRoot,'tools/design_study')&&Object.values(origins.modules).every(file=>path.resolve(file).startsWith(path.join(moduleRoot,'tools/design_study')+path.sep)),origins);
  for (const example of config.examples) {
    const input = path.join(moduleRoot,'tools/design_study/examples',example.file);
    const definition = JSON.parse(fs.readFileSync(input,'utf8'));
    const selection = definition.sensitivities[0];
    check(example.name+': explicit nonempty frozen analysis',definition.targets.length>0&&definition.objectives.length>0&&Boolean(selection),{input,sha256:hash(input),selection});
    const validated = invoke(example.name+'-validate',['validate','--input',input]);
    const plan = invoke(example.name+'-plan',['plan','--input',input]);
    check(example.name+': six planned cases',validated.case_count===6&&plan.cases.length===6,{validated,caseIds:plan.cases.map(item=>item.case_id)});
    const study = path.join(owned,example.name+'-study');
    const run = invoke(example.name+'-run',['run','--input',input,'--solver',solver,'--output',study,'--build-receipt',config.buildReceipt]);
    check(example.name+': installed native execution',run.status==='completed'&&run.invocations_started===6&&run.scientific_validation==='unvalidated',run);
    const index = invoke(example.name+'-inspect-seal',['inspect','--study',study,'--seal']);
    check(example.name+': complete six records',index.complete&&index.cases.length===6,index.cases.map(item=>({id:item.case_id,status:item.status})));
    const evaluation = invoke(example.name+'-evaluate',['evaluate','--study',study]);
    check(example.name+': actual positive target evaluation',evaluation.candidates.length>0&&evaluation.candidates.every(item=>item.feasibility.feasible),{candidates:evaluation.candidates.length});
    const comparison = invoke(example.name+'-compare',['compare','--study',study]);
    check(example.name+': actual finite comparison',comparison.status==='compared',comparison.status);
    const sensitivity = invoke(example.name+'-sensitivity',['sensitivity','--study',study,'--group',selection.group_id,'--parameter',selection.parameter,'--metric',selection.metric,'--declaration',selection.id]);
    check(example.name+': actual sensitivity analysis',sensitivity.analysis.state==='analyzed',sensitivity.analysis.state);
    const report = path.join(study,'review 中文.html');
    const rendered = invoke(example.name+'-report',['report','--study',study,'--output',report]);
    check(example.name+': actual report hash',rendered.artifact.sha256===hash(report),rendered.artifact);
    const sealed = path.join(evidence,example.name+'-sealed-bundle');
    const bundle = invoke(example.name+'-bundle',['bundle','--study',study,'--output',sealed,'--rights',rights(study,example.name)]);
    check(example.name+': fresh bundle slots and limits',bundle.status==='verified'&&bundle.replay_consumed===0&&bundle.replay_remaining===6&&bundle.scientific_validation==='unvalidated'&&bundle.numerical_reproduction==='not_checked',bundle);
    const verify = invoke(example.name+'-verify',['verify','--bundle',sealed],0,{env:{PATH:''}});
    check(example.name+': verification without native tools',verify.status==='verified',verify.status);
    const sealedTree = tree(sealed), moved = path.join(owned,example.name+'-moved');
    fs.cpSync(sealed,moved,{recursive:true,errorOnExist:true,force:false});
    const replay = invoke(example.name+'-replay',['replay','--study',moved,'--solver',solver]);
    check(example.name+': six native replay successes',replay.state==='reproduced'&&replay.invocations_consumed===6&&replay.invocations_remaining===0&&replay.scientific_validation==='unvalidated', {state:replay.state,consumed:replay.invocations_consumed,remaining:replay.invocations_remaining});
    const spentTree = tree(moved);
    invoke(example.name+'-stale-seal-rejected',['verify','--bundle',moved],2,{env:{PATH:''}});
    check(example.name+': stale verification preserves spent ledger',JSON.stringify(tree(moved))===JSON.stringify(spentTree),null);
    const repacked = path.join(evidence,example.name+'-repacked-bundle');
    const repackage = invoke(example.name+'-repackage',['bundle','--study',moved,'--output',repacked,'--rights',rights(moved,example.name+'-updated')]);
    check(example.name+': repackaging preserves spent budget',repackage.status==='verified'&&repackage.replay_consumed===6&&repackage.replay_remaining===0,repackage);
    const reverified = invoke(example.name+'-repacked-verify',['verify','--bundle',repacked],0,{env:{PATH:''}});
    check(example.name+': updated package verifies without tools or refund',reverified.status==='verified'&&reverified.replay_consumed===6&&reverified.replay_remaining===0&&reverified.scientific_validation==='unvalidated',reverified);
    check(example.name+': static sealed original preserved',JSON.stringify(tree(sealed))===JSON.stringify(sealedTree),null);
    const reportBefore = hash(report);
    invoke(example.name+'-report-overwrite-rejected',['report','--study',study,'--output',report],1);
    check(example.name+': report bytes preserved',hash(report)===reportBefore,null);
    receipt.bundles.push({name:example.name,sealed,sealedTree,moved,study,verified:verify,replay,repacked,repackage,reverified});
  }
  const input = path.join(moduleRoot,'tools/design_study/examples',config.examples[0].file);
  const wrongDirectory = path.join(owned,'wrong-solver');fs.mkdirSync(wrongDirectory);
  const wrongSolver = path.join(wrongDirectory,'vehicle_cli.exe');
  fs.writeFileSync(wrongSolver,Buffer.concat([fs.readFileSync(solver),Buffer.from('owned wrong hash test')]),{flag:'wx'});
  const wrongOutput = path.join(owned,'wrong-solver-output');
  invoke('wrong-solver-rejected',['run','--input',input,'--solver',wrongSolver,'--output',wrongOutput,'--build-receipt',config.buildReceipt],2);
  check('wrong solver cannot create study',!fs.existsSync(wrongOutput),null);
  const existing = path.join(owned,'existing-user-output');fs.mkdirSync(existing);fs.writeFileSync(path.join(existing,'sentinel.txt'),'keep user bytes',{flag:'wx'});
  const sentinel = tree(existing);
  invoke('existing-study-rejected',['run','--input',input,'--solver',solver,'--output',existing,'--build-receipt',config.buildReceipt],1);
  check('existing output preserved',JSON.stringify(tree(existing))===JSON.stringify(sentinel),sentinel);
  const damaged = path.join(owned,'missing-artifact-bundle');fs.cpSync(receipt.bundles[0].sealed,damaged,{recursive:true,errorOnExist:true,force:false});
  const csv = Object.keys(tree(damaged)).find(name=>name.endsWith('.csv'));
  const missing = path.resolve(damaged,csv);assert(missing.startsWith(owned+path.sep));fs.unlinkSync(missing);
  const damagedBefore = tree(damaged);
  invoke('missing-artifact-rejected',['verify','--bundle',damaged],2,{env:{PATH:''}});
  check('failed verification is read-only',JSON.stringify(tree(damaged))===JSON.stringify(damagedBefore),{missing});
  check('installed package unchanged',JSON.stringify(tree(installed))===JSON.stringify(receipt.installedBefore),null);
  check('candidate commit unchanged',git('rev-parse','HEAD')===config.expectedCommit,null);
  receipt.passed=true;
} catch (error) {receipt.failure={message:error.message,stack:error.stack};process.exitCode=1;}
finally {
  receipt.finished=new Date().toISOString();
  receipt.cleanup={synchronousChildrenFinished:true,ownedFixtureRootRetained:owned,sourceStudyDeleted:false,sdkModified:false,packageModified:false};
  write(path.join(evidence,'receipt.json'),receipt);
  console.log(JSON.stringify({passed:receipt.passed,commands:receipt.commands.length,checks:receipt.checks.length,bundles:receipt.bundles.length,evidence,failure:receipt.failure}));
}
