import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, lstatSync, mkdirSync, readFileSync, realpathSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { gzipSync } from 'node:zlib';

const [configArg] = process.argv.slice(2);
if (!configArg) throw new Error('Expected explicit final-candidate build configuration JSON');
const config = JSON.parse(readFileSync(configArg, 'utf8'));
const project = realpathSync(process.cwd());
const build = resolve(project, config.buildDirectory);
const evidence = resolve(project, config.evidenceDirectory);
const sdk = 'C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const tools = { cmake:sdk+'/.venv/Scripts/cmake.exe', ctest:sdk+'/.venv/Scripts/ctest.exe', ninja:sdk+'/.venv/Scripts/ninja.exe', cxx:sdk+'/qt/Tools/mingw1310_64/bin/g++.exe', format:sdk+'/llvm/bin/clang-format.exe' };
const hash = path => createHash('sha256').update(readFileSync(path)).digest('hex');
const check = (pass, reason) => { if (!pass) throw new Error(reason); };
check(build.startsWith(project + sep + 'build' + sep), 'Build must be a new owned project build child');
check(evidence.startsWith(project + sep + '.omo' + sep + 'evidence' + sep), 'Evidence must belong to project evidence');
check(!existsSync(build) && !existsSync(evidence), 'Build and evidence output must be new');
check(Array.isArray(config.extraConfigureArgs) && config.extraConfigureArgs.every(arg => typeof arg === 'string' && arg.startsWith('-D') && !/CMAKE_(HOME_DIRECTORY|INSTALL_PREFIX|CXX_COMPILER|MAKE_PROGRAM)/.test(arg)), 'Only explicit non-location CMake definitions accepted');
const git = (...args) => {
  const r=spawnSync('git',args,{cwd:project,encoding:'utf8',windowsHide:true});
  check(r.status===0,'git '+args.join(' ')+' failed: '+r.stderr); return r.stdout.trim();
};
const sourceCommit=git('rev-parse','HEAD'), sourceTree=git('rev-parse','HEAD^{tree}');
check(sourceCommit===config.expectedCommit,'Candidate commit changed before native build');
const native=['CMakeLists.txt','CMakePresets.json','src','include','adapters','tests','cmake'];
check(git('diff','--name-only',sourceCommit,'--',...native)==='', 'Native inputs changed after candidate freeze');
check(git('ls-files','--others','--exclude-standard','--',...native)==='', 'Untracked native inputs are not receipted');
mkdirSync(evidence,{recursive:true});
mkdirSync(dirname(build),{recursive:true});
check(realpathSync(dirname(build))===resolve(project,'build'),'Build parent resolves elsewhere');
const env={...process.env,PATH:sdk+'/qt/Tools/mingw1310_64/bin;'+(process.env.PATH??''),GCC_EXEC_PREFIX:sdk+'/qt/Tools/mingw1310_64/lib/gcc/',PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8'};
const receipt={started:new Date().toISOString(),sourceCommit,sourceTree,project,build,evidence,config:realpathSync(configArg),configSha256:hash(configArg),tools:[],commands:[],passed:false,scope:'fresh headless Windows build/CTest/format and installed package; not Qt UI or scientific validation'};
function writeJson(path,value){writeFileSync(path,JSON.stringify(value,null,2)+'\n',{flag:'wx'});}
function command(phase,argv,timeout=600000){
  const started=new Date().toISOString();
  const result=spawnSync(argv[0],argv.slice(1),{cwd:project,env,encoding:'utf8',windowsHide:true,timeout,maxBuffer:16777216});
  const raw={exitCode:result.status,stdout:result.stdout??'',stderr:result.stderr??'',timedOut:result.error?.code==='ETIMEDOUT'};
  const resultName=phase+'-result.json',path=join(evidence,resultName);
  writeJson(path,raw);
  const record={phase,argv,cwd:project,started,finished:new Date().toISOString(),result:resultName,result_sha256:hash(path),exitCode:result.status,error:result.error?.message};
  receipt.commands.push(record);
  console.log(JSON.stringify({phase,exitCode:result.status,result:path,outputBytes:Buffer.byteLength(raw.stdout)+Buffer.byteLength(raw.stderr)}));
  check(result.status===0&&!result.error,'Native phase failed: '+phase);
  return record;
}
try {
  for(const [name,path] of Object.entries(tools)){
    const result=spawnSync(path,['--version'],{encoding:'utf8',windowsHide:true,timeout:15000});
    check(result.status===0,'Tool unavailable: '+name);
    receipt.tools.push({name,path,sha256:hash(path),version:result.stdout.split(/\r?\n/)[0],measurement:'current_measurement'});
  }
  const configure=[tools.cmake,'-S',project.replaceAll('\\','/'),'-B',build.replaceAll('\\','/'),'-G','Ninja','-DCMAKE_BUILD_TYPE=Debug','-DVEHICLE_DESKTOP=OFF','-DCMAKE_CXX_COMPILER='+tools.cxx,'-DCMAKE_MAKE_PROGRAM='+tools.ninja,'-DCLANG_FORMAT_EXE='+tools.format,...config.extraConfigureArgs];
  const configureRecord=command('configure',configure);
  check(realpathSync(build)===build&&!lstatSync(build).isSymbolicLink(),'Build root changed or redirected');
  const buildRecord=command('build',[tools.cmake,'--build',build.replaceAll('\\','/'),'--parallel','4']);
  const solver=join(build,'vehicle_cli.exe');
  check(existsSync(solver)&&statSync(solver).isFile(),'Current built native solver missing');
  check(git('rev-parse','HEAD')===sourceCommit&&git('diff','--name-only',sourceCommit,'--',...native)==='','Candidate moved during native build');
  const invocationPath=join(evidence,'invocations.json');
  writeJson(invocationPath,{schema:'vehicle-cli-build-invocations-1',source_commit:sourceCommit,source_tree:sourceTree,resolved_argv:[configureRecord,buildRecord].map(({phase,argv,result,result_sha256})=>({phase,argv,result,result_sha256}))});
  const artifact=path=>({path:path.replaceAll('\\','/'),sha256:hash(path)});
  const buildReceipt={schema:'vehicle-cli-build-receipt-1',source_root:project.replaceAll('\\','/'),source_commit:sourceCommit,source_tree:sourceTree,solver_sha256:hash(solver),build_directory:build.replaceAll('\\','/'),commands:[configureRecord,buildRecord].map(({phase,argv,result})=>({phase,argv,cwd:project.replaceAll('\\','/'),result:artifact(join(evidence,result))})),tools:receipt.tools.filter(t=>['cmake','ninja','cxx'].includes(t.name)),artifacts:[solver,join(build,'CMakeCache.txt'),join(build,'build.ninja')].map(artifact),invocation_record:artifact(invocationPath),provenance:'operator_record_not_attestation'};
  const buildReceiptPath=join(evidence,'build-receipt.json');
  writeJson(buildReceiptPath,buildReceipt);
  receipt.buildReceipt={path:buildReceiptPath,sha256:hash(buildReceiptPath),solver:artifact(solver)};
  const installLayout=join(build,'install-layout');
  check(!existsSync(installLayout)&&dirname(installLayout)===realpathSync(build),'Package test recursive target must be newly owned build/install-layout');
  receipt.packageTestDeletionScope={path:installLayout,initiallyAbsent:true,validatedBuild:realpathSync(build)};
  command('ctest',[tools.ctest,'--test-dir',build.replaceAll('\\','/'),'--output-on-failure'],1200000);
  const ctestLog=join(build,'Testing','Temporary','LastTest.log');
  const ctestBytes=readFileSync(ctestLog);
  const archivedLog=join(evidence,'LastTest.log.gz');
  writeFileSync(archivedLog,gzipSync(ctestBytes,{level:9}),{flag:'wx'});
  receipt.ctestLog={path:ctestLog,sha256:hash(ctestLog),archive:archivedLog,archive_sha256:hash(archivedLog),pythonSummaries:[...ctestBytes.toString('utf8').matchAll(/Ran (\d+) tests? in ([0-9.]+)s/g)].map(match=>({tests:Number(match[1]),seconds:Number(match[2])}))};
  command('format',[tools.cmake,'--build',build.replaceAll('\\','/'),'--target','format-check']);
  const installed=join(build,'installed-root-qa');
  check(!existsSync(installed)&&dirname(installed)===realpathSync(build),'Root QA install prefix must be a new owned build child');
  command('install',[tools.cmake,'--install',build.replaceAll('\\','/'),'--prefix',installed.replaceAll('\\','/')]);
  receipt.installed={path:installed,solver:artifact(join(installed,'bin','vehicle_cli.exe'))};
  check(receipt.installed.solver.sha256===hash(solver),'Installed solver differs from measured original');
  check(git('rev-parse','HEAD')===sourceCommit&&git('diff','--name-only',sourceCommit,'--',...native)==='','Final candidate native source changed');
  receipt.passed=true;
} catch(error){
  receipt.failure={message:error.message,stack:error.stack};process.exitCode=1;
} finally {
  receipt.finished=new Date().toISOString();
  receipt.cleanup={ownedBuildRetained:build,ownedEvidenceRetained:evidence,sdkModified:false,mappedDriveChanged:false,sourceCheckoutChanged:false,backgroundServicesStarted:false};
  writeJson(join(evidence,'receipt.json'),receipt);
  console.log(JSON.stringify({passed:receipt.passed,build,evidence,failure:receipt.failure}));
}
