import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {spawnSync, execFileSync} from 'node:child_process';

const config = JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const root = fs.realpathSync(process.cwd());
const build = path.resolve(config.buildDirectory);
const evidence = path.resolve(config.evidenceDirectory);
assert(build.startsWith(root+path.sep+'build'+path.sep));
assert(evidence.startsWith(root+path.sep+'.omo'+path.sep+'evidence'+path.sep));
assert(!fs.existsSync(build)&&!fs.existsSync(evidence));
assert.equal(execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',windowsHide:true}).trim(),config.expectedCommit);
const sdk='C:/Users/leiwu/.codex/worktrees/f671/indigit-cat/tools';
const cmake=sdk+'/.venv/Scripts/cmake.exe';
const env={...process.env,PATH:sdk+'/qt/Tools/mingw1310_64/bin;'+process.env.PATH,GCC_EXEC_PREFIX:sdk+'/qt/Tools/mingw1310_64/lib/gcc/'};
fs.mkdirSync(evidence,{recursive:true});
const installed=path.join(build,'installed-native-only');
const receipt={started:new Date().toISOString(),candidate:config.expectedCommit,build,installed,commands:[],passed:false,scope:'Explicitly disabled Python discovery, optional study flags left at their OFF defaults; fresh native CLI configure/build/install.'};
const hash=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
function run(phase,argv,environment=env){
  const result=spawnSync(argv[0],argv.slice(1),{cwd:root,env:environment,encoding:'utf8',windowsHide:true,timeout:600000,maxBuffer:16777216});
  const record={phase,argv,exitCode:result.status,stdout:result.stdout,stderr:result.stderr,timedOut:result.error?.code==='ETIMEDOUT',error:result.error?.message};
  fs.writeFileSync(path.join(evidence,phase+'.json'),JSON.stringify(record,null,2)+'\n',{flag:'wx'});
  receipt.commands.push({phase,exitCode:result.status,artifact:phase+'.json',sha256:hash(path.join(evidence,phase+'.json'))});
  console.log(JSON.stringify({phase,exitCode:result.status}));
  assert(result.status===0&&!result.error,phase+' failed');
}
try {
  run('configure',[cmake,'-S',root.replaceAll('\\','/'),'-B',build.replaceAll('\\','/'),'-G','Ninja','-DCMAKE_BUILD_TYPE=Debug','-DVEHICLE_DESKTOP=OFF','-DBUILD_TESTING=OFF','-DCMAKE_CXX_COMPILER='+sdk+'/qt/Tools/mingw1310_64/bin/g++.exe','-DCMAKE_MAKE_PROGRAM='+sdk+'/.venv/Scripts/ninja.exe','-DCMAKE_DISABLE_FIND_PACKAGE_Python3=TRUE']);
  const cache=fs.readFileSync(path.join(build,'CMakeCache.txt'),'utf8');
  assert(cache.includes('VEHICLE_ENABLE_DESIGN_STUDY_TESTS:BOOL=OFF')&&cache.includes('VEHICLE_INSTALL_DESIGN_STUDY:BOOL=OFF'));
  receipt.optionalFlags='both defaults OFF';
  run('build',[cmake,'--build',build.replaceAll('\\','/'),'--target','vehicle_cli','--parallel','4']);
  assert(!fs.existsSync(installed));
  run('install',[cmake,'--install',build.replaceAll('\\','/'),'--prefix',installed.replaceAll('\\','/')]);
  assert(!fs.existsSync(path.join(installed,'share/vehicle/tools/design_study')));
  run('installed-help',[path.join(installed,'bin/vehicle_cli.exe'),'--help'],{...process.env,PATH:'C:/Windows/System32;C:/Windows'});
  receipt.solver={path:path.join(installed,'bin/vehicle_cli.exe'),sha256:hash(path.join(installed,'bin/vehicle_cli.exe'))};
  receipt.passed=true;
}catch(error){receipt.failure={message:error.message,stack:error.stack};process.exitCode=1;}
finally{
  receipt.finished=new Date().toISOString();receipt.cleanup={ownedBuildRetained:build,sharedSdkModified:false,mappedDriveModified:false,synchronousChildrenFinished:true};
  fs.writeFileSync(path.join(evidence,'receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({passed:receipt.passed,evidence,failure:receipt.failure}));
}
