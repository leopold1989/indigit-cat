// Task-owned real browser -> unchanged Node proxy -> Python actor -> F3 C++ worker.
// No HTTP stubs, TS physics, shared dist, dependency installation, or automatic job creation.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFile,writeFile,mkdir,copyFile,rm,access,readdir} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import {isDeepStrictEqual} from 'node:util';
import net from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';

const root=path.resolve(process.env.TASK14_ROOT??new URL('../..',import.meta.url).pathname);
const outRoot=process.env.TASK14_EVIDENCE,buildRoot=process.env.TASK14_BUILD,python=process.env.TASK14_PYTHON;
assert.ok(outRoot&&buildRoot&&python&&process.env.TASK14_OMOWRIGHT_LOADER,'Explicit task-owned paths and existing QA tools required');
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const json=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');

async function until(read,predicate,label,timeout=20000){
  const end=Date.now()+timeout;let value;
  while(Date.now()<end){value=await read();if(predicate(value))return value;await delay(40);}
  throw Error(label+': '+JSON.stringify(value));
}
async function portClosed(port){return new Promise(resolve=>{const socket=net.connect({host:'127.0.0.1',port});
  socket.setTimeout(1000,()=>{socket.destroy();resolve(false);});socket.on('connect',()=>{socket.destroy();resolve(false);});socket.on('error',()=>resolve(true));});}

const harnessScript=`
import {ConfigurationPanel,ConfigurationError,parseConfigurationFields,parseConfigurationAdmission} from './dist/ui/config-panel.js';
const session=await(await fetch('/api/v1/session')).json();
const traffic=[],admissions=[],errors=[];
async function request(route,body,signal=AbortSignal.timeout(20000)){
  const method=body===undefined?'GET':'POST';const entry={method,route,...(body===undefined?{}:{body}),at:new Date().toISOString()};traffic.push(entry);
  const response=await fetch(route,{method,headers:{Authorization:'Bearer '+session.token,'Content-Type':'application/json'},...(body===undefined?{}:{body:JSON.stringify(body)}),signal,cache:'no-store'});
  const value=await response.json();entry.status=response.status;entry.response=value;
  if(!response.ok){const e=value.error;throw new ConfigurationError(e?.code??'Transport',e?.pointer?.split('/').at(-1)??'',e?.reason??'HTTP '+response.status);}
  return value;
}
const schema=await request('/api/v1/schema'),capabilities=await request('/api/v1/capabilities');
const panel=new ConfigurationPanel(document.querySelector('#config'),{fields:parseConfigurationFields(schema),
  templates:capabilities.nativeModels.map(m=>({id:m.configId,label:m.configId})),
  transport:{submit:async(draft,signal)=>parseConfigurationAdmission(await request('/api/v1/configurations',draft,signal)),
    read:async(id,signal)=>parseConfigurationAdmission(await request('/api/v1/configurations/'+id,undefined,signal))},
  onAdmission:admission=>admissions.push(admission)});
window.addEventListener('error',e=>errors.push(String(e.error??e.message)));
window.addEventListener('unhandledrejection',e=>errors.push(String(e.reason)));
window.qa={panel,traffic,admissions,errors,request};document.body.dataset.ready='true';
`;
const harnessStyle=`
body{font-size:16px;line-height:1.6}main{max-width:960px;margin:auto;padding:24px}
.configuration-panel{display:grid;gap:16px}.configuration-panel h2{font-size:24px}.configuration-panel h3{font-size:18px}
.configuration-panel p{overflow-wrap:anywhere}.configuration-panel label{display:block;margin-bottom:8px;font-weight:600}
.configuration-panel input,.configuration-panel select{max-width:100%;width:100%;min-height:44px;padding:8px;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:4px}
.configuration-panel button{min-height:44px}.configuration-panel details{padding:16px;border:1px solid var(--line);border-radius:4px}
.configuration-panel summary{cursor:pointer;font-weight:600}.configuration-panel details>div{padding:12px 0}
.configuration-panel details>div>p{font-size:14px;color:var(--muted)}.configuration-panel pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}
.configuration-panel output{display:block}.configuration-panel [role=alert]{color:var(--red)}.configuration-panel .actions{flex-wrap:wrap;gap:12px}
.configuration-panel table{font-size:14px}.configuration-panel td,.configuration-panel th{overflow-wrap:anywhere;max-width:280px}
@media(prefers-color-scheme:light){:root{color-scheme:light;--bg:#f7f9fc;--panel:#fff;--line:#bac6d3;--muted:#536579;--text:#162330;--red:#a8293b;--cyan:#087d7a}}
@media(max-width:600px){body{font-size:17px}main{padding:16px}.configuration-panel details>div>p{font-size:15px}.configuration-panel button{flex:1}.configuration-panel .table-wrap{max-width:100%;overflow:auto}}
@media(prefers-reduced-motion:reduce){button{transition:none}}
`;

async function scenario(manual=false){
  const id=randomUUID().slice(0,8),out=path.resolve(outRoot,'browser-'+id),build=path.resolve(buildRoot,'browser-'+id);
  await mkdir(out,{recursive:false});await mkdir(build,{recursive:false});
  const commands=[],checks=[],actions=[],images=[],owned=[],resources=[];
  const check=(observed,expected,label)=>{checks.push({scenario:label,observed,expected,passed:isDeepStrictEqual(observed,expected)});assert.deepEqual(observed,expected,label);};
  const env={...process.env,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8'};
  function sync(label,argv){const start=new Date().toISOString();const r=spawnSync('rtk',argv,{cwd:root,env,encoding:'utf8',windowsHide:true,maxBuffer:16*1024*1024,timeout:30000});
    const record={label,invocation:['rtk',...argv],cwd:root,start,exitCode:r.status,stdout:r.stdout,stderr:r.stderr,error:r.error?.message};commands.push(record);
    assert.equal(r.status,0,label+': '+r.stderr+r.stdout);return r.stdout;}
  const py=(label,args)=>JSON.parse(sync(label,[python,'-X','utf8','-B','-m','tests.workbench_service.native_client_qa_fixture',...args]));
  async function register(pid,label){const observed=py(label,['--inventory',String(pid)]);owned.push({label,identities:observed});await json(out+'/owned-processes.json',owned);return observed;}
  async function launch(label,argv,extra={}){
    const child=spawn('rtk',argv,{cwd:root,env:{...env,...extra},windowsHide:true,stdio:['pipe','pipe','pipe']});
    let stdout='',stderr='',exitCode=null,exited=false;child.stdout.on('data',b=>stdout+=b);child.stderr.on('data',b=>stderr+=b);child.once('exit',code=>{exitCode=code;exited=true;});
    const lines=createInterface({input:child.stdout});
    const ready=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),once(child,'exit').then(([code])=>{throw Error(label+' early exit '+code+': '+stderr);}),delay(12000).then(()=>{throw Error(label+' readiness timeout '+stderr);})]);
    lines.close();const resource={label,child,ready,async close(){if(!exited)child.stdin.end('shutdown\n');await until(async()=>exited,Boolean,label+' graceful exit',15000);
      await writeFile(out+'/'+label+'.stdout',stdout);await writeFile(out+'/'+label+'.stderr',stderr);
      const receipt={label,pid:child.pid,exitCode,port:Number(new URL(ready.url).port),portClosed:await portClosed(Number(new URL(ready.url).port)),
        tokenRemoved:await access(ready.sessionFile).then(()=>false,e=>{if(e.code==='ENOENT')return true;throw e;})};
      await json(out+'/'+label+'.cleanup.json',receipt);check(receipt.exitCode,0,label+' exits');check(receipt.portClosed,true,label+' port closed');check(receipt.tokenRemoved,true,label+' token removed');return receipt;}};
    resources.unshift(resource);commands.push({label,invocation:['rtk',...argv],cwd:root,pid:child.pid,ready});await register(child.pid,label);return resource;
  }
  let browser,page,failure,profile,service,proxy,browserClosed=false;const cleanup=[];
  const inputPaths=['workbench/src/ui/config-panel.ts','workbench/src/ui/scenario-panel.ts','workbench/tests/config-panel.test.ts',
    'workbench/tests/config-panel.browser.test.mjs','workbench/src/native-client.ts','workbench/src/records.ts','workbench/src/model.ts',
    'workbench/server.mjs','workbench/style.css','workbench/package-lock.json','workbench/contracts/workbench-api-v1.schema.json',
    'workbench/contracts/qt-parity-v1.json','tests/data/dynamic-d1.json','tests/data/dynamic-d2.json','tests/dynamic_production_tests.cpp','tests/workbench_service/native_client_qa_fixture.py',
    'tests/workbench_service/test_http_api.py','tests/workbench_service/test_contracts.py',
    ...(await readdir(root+'/tools/workbench_service')).filter(n=>n.endsWith('.py')).map(n=>'tools/workbench_service/'+n)];
  const inputs=async()=>Promise.all(inputPaths.map(async p=>({path:p,sha256:sha(await readFile(root+'/'+p))})));
  const inputsBefore=await inputs();await json(out+'/inputs-before.json',inputsBefore);
  try{
    const bindingPath=root+'/.omo/evidence/three-qt-full/exec-20261031T075655Z/final/F3/native-build-binding.json';
    const binding=JSON.parse(await readFile(bindingPath,'utf8')),bound=[];
    for(const item of [...binding.sources,...binding.identities.filter(i=>/vehicle_workbench_worker|CMakeCache|compile_commands/.test(i.path)),...binding.runtimeDlls]){
      const actual=sha(await readFile(item.path));check(actual,item.sha256,'binding '+item.path);bound.push({path:item.path,actualSha256:actual,expectedSha256:item.sha256});}
    await json(out+'/native-binding.json',bound);
    sync('compile',[process.execPath,root+'/workbench/node_modules/typescript/bin/tsc','--target','ES2022','--module','ES2022','--moduleResolution','bundler','--lib','ES2022,DOM','--strict','--noUncheckedIndexedAccess','--skipLibCheck','--rewriteRelativeImportExtensions','--noEmitOnError','--rootDir',root+'/workbench/src','--outDir',build+'/dist',root+'/workbench/src/ui/config-panel.ts',root+'/workbench/src/ui/scenario-panel.ts',root+'/workbench/src/records.ts']);
    await copyFile(root+'/workbench/server.mjs',build+'/server.mjs');await copyFile(root+'/workbench/style.css',build+'/style.css');
    await writeFile(build+'/package.json','{"type":"module"}\n');
    await writeFile(build+'/index.html','<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>配置核验 · 组件测试</title><link rel="stylesheet" href="/style.css"><style>'+harnessStyle+'</style></head><body><main id="config"></main><script type="module">'+harnessScript+'</script></body></html>');
    const fixture=py('registry',['--fixture',build]);
    service=await launch('service',[python,'-X','utf8','-B','-m','tools.workbench_service','--registry',fixture.registry,'--store',build+'/store']);
    proxy=await launch('proxy',[process.execPath,build+'/server.mjs'],{PORT:'0',WORKBENCH_PYTHON:python,WORKBENCH_CONTROL_STDIN:'1',WORKBENCH_SERVICE_SESSION:service.ready.sessionFile,WORKBENCH_PROXY_SESSION:build+'/proxy-session.json'});
    const {loadOmowright}=await import(pathToFileURL(process.env.TASK14_OMOWRIGHT_LOADER));const {omowright}=await loadOmowright();
    profile=build+'/profile';await mkdir(profile);
    browser=await omowright.connectPipe({browserPath:'C:/Program Files/Google/Chrome/Application/chrome.exe',browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--user-data-dir='+profile],storageRoot:build,commandTimeoutMs:20000});
    await register(browser.browserProcess.pid,'browser');page=await browser.newTab(proxy.ready.url);await omowright.emulate(page,'desktop-1440');
    await until(()=>page.evaluate(()=>document.body.dataset.ready),v=>v==='true','component ready');
    const snapshot=async label=>{const tree=omowright.compactSnapshot(await page.snapshot());actions.push({action:'observe',label,tree});await writeFile(out+'/'+label+'.snapshot.txt',tree);return tree;};
    const state=()=>page.evaluate(()=>({admissions:qa.admissions.length,busy:qa.panel.element.getAttribute('aria-busy'),error:qa.panel.element.querySelector('[role=alert]').textContent,
      focused:document.activeElement?.getAttribute('data-field'),status:qa.panel.element.querySelector('output').textContent,posts:qa.traffic.filter(t=>t.method==='POST').length,errors:qa.errors}));
    const act=async(kind,selector,value)=>{await snapshot('observe-'+actions.length);const target=await page.locator(selector).boundingBox();assert.ok(target,'observed control '+selector);actions.push({action:kind,selector,value,target});
      if(kind==='fill')await page.locator(selector).fill(value);else if(kind==='select')await page.locator(selector).selectOption(value);else if(kind==='file')await page.locator(selector).setInputFiles(value);else if(kind==='press')await page.locator(selector).press(value);else await page.locator(selector).click();};
    const field=key=>'[data-field="'+key+'"]';
    const capture=async name=>{await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const bytes=await page.screenshot({type:'png'});assert.equal(bytes.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
      const file=out+'/'+name+'.png';await writeFile(file,bytes);const viewport=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio,mobile:matchMedia('(pointer:coarse)').matches,overflow:document.documentElement.scrollWidth>innerWidth}));
      images.push({name,path:file,bytes:bytes.length,sha256:sha(bytes),pngWidth:bytes.readUInt32BE(16),pngHeight:bytes.readUInt32BE(20),viewport});check(viewport.overflow,false,name+' primary content has no horizontal overflow');return file;};
    const configure=async name=>{const before=(await state()).admissions;await act('click','[data-action=admit]');
      const result=await until(state,s=>s.busy==='false'&&(s.admissions>before||s.error),name+' settles');check(result.error,'',name+' no error');check(result.admissions,before+1,name+' one admission');
      const admission=await page.evaluate(()=>qa.admissions.at(-1));check(admission.validation.simulationJobCreated,false,name+' creates no job');check(admission.validation.cleanupConfirmed,true,name+' native cleaned');
      await json(out+'/'+name+'.admission.json',admission);await json(out+'/'+name+'.traffic.json',await page.evaluate(()=>qa.traffic));return admission;};
    await snapshot('initial');await capture('desktop-initial');
    if(manual){
      console.log(JSON.stringify({manualReady:true,out,url:proxy.ready.url,snapshot:await snapshot('manual-initial')}));
      const lines=createInterface({input:process.stdin});
      for await(const line of lines){const command=JSON.parse(line);if(command.action==='stop')break;let result;
        if(command.action==='observe')result={snapshot:await snapshot(command.name??'manual-observe'),state:await state()};
        else if(command.action==='capture')result={path:await capture(command.name??'manual')};
        else if(command.action==='state')result=await state();
        else if(command.action==='admit'){const a=await configure(command.name??'manual-admission');result={configId:a.configId,nativeReadbackSha256:a.nativeReadbackSha256};}
        else if(command.action==='emulate'){await omowright.emulate(page,command.preset);result={preset:command.preset};}
        else{await act(command.action,command.selector,command.value);result=await state();}
        console.log(JSON.stringify({manualResult:result}));}
      lines.close();
    }else{
      // Given the actual same-origin component. When all initial values are admitted.
      const initial=await configure('defaults');check(initial.inputs.parameters.massKg.selection,'default','initial mass provenance');
      // Then editing that same default keeps intent distinct without changing physics.
      await act('fill',field('massKg'),'1600');const explicit=await configure('explicit-default');
      check(explicit.inputs.parameters.massKg.selection,'explicit','explicit equal mass provenance');check(explicit.nativeReadback,initial.nativeReadback,'equal input same physics');
      const restorePosts=(await state()).posts;await act('fill',field('massKg'),'1900');
      check(await page.evaluate(()=>qa.panel.draftIsAdmitted),false,'changed draft invalidates run eligibility');
      await act('click','[data-action=restore]');check(await page.locator(field('massKg')).inputValue(),'1600','restore applies accepted draft');
      check(await page.evaluate(()=>qa.panel.draftIsAdmitted),true,'restored draft regains admission eligibility');check((await state()).posts,restorePosts,'restore has no POST');
      await act('press',field('massKg'),'Control+f');check((await state()).focused,'search','scoped Ctrl+F focuses search');
      await act('fill',field('search'),'质量');check(await page.evaluate(()=>[...qa.panel.element.querySelectorAll('input[type=number][data-field]')].filter(e=>!e.closest('[hidden]')).map(e=>e.dataset.field)),['massKg','pairA','pairB'],'search filters numeric form rows');
      await act('fill',field('search'),'');
      await act('fill',field('source'),'Task14 browser assumption experiment; no manufacturer or calibration claim');
      // Given every applicable scalar. When changed through actual labelled input controls.
      const changed={durationS:'.008',stepS:'.002',massKg:'1850',throttle:'.4',brake:'.2',initialSpeedMps:'10',windMps:'7',dragAreaM2:'.8',
        payloadKg:'175',ambientTemperatureK:'30',altitudeM:'1600',tirePressurePa:'280',accessoryPowerW:'2500',initialEngineTemperatureK:'60',initialTireTemperatureK:'40'};
      for(const [key,value]of Object.entries(changed))await act('fill',field(key),value);
      const scalars=await configure('all-scalars');
      const expected={'--duration':.008,'--step-s':.002,'--mass-kg':1850,'--throttle':.4,'--brake':.2,'--initial-speed':10,'--wind':7,'--drag-area-m2':.8,
        '--payload':175,'--ambient-k':303.15,'--road-temperature-k':303.15,'--altitude':1600,'--tire-pressure-pa':280000,'--accessory':2500,'--initial-engine-temperature-k':333.15,'--initial-tire-temperature-k':313.15};
      for(const [option,value]of Object.entries(expected))check(Number(scalars.nativeReadback.sides[0].options[option]),value,'native scalar '+option);
      check(scalars.inputs.sources[0].reference,'Task14 browser assumption experiment; no manufacturer or calibration claim','edited source reference preserved');
      await act('fill',field('steerAngleRad'),'4');await act('fill',field('crossWindMps'),'8');const lateral=await configure('lateral-fields');
      check(Number(lateral.nativeReadback.sides[0].options['--steer-rad']),4*Math.PI/180,'edited steering converted to native radians once');
      check(Number(lateral.nativeReadback.sides[0].options['--crosswind']),8,'edited crosswind native m/s');
      await act('fill',field('steerAngleRad'),'0');await act('fill',field('crossWindMps'),'0');
      // Then each longitudinal grade sign is native-consumed; lateral combinations reject locally.
      for(const grade of ['10','-10']){await act('fill',field('roadGrade'),grade);const admission=await configure('grade-'+(grade.startsWith('-')?'down':'up'));check(Number(admission.nativeReadback.sides[0].options['--road-grade']),Number(grade)/100,'grade exact SI');}
      const posts=(await state()).posts;await act('fill',field('crossWindMps'),'1');await act('click','[data-action=admit]');
      check((await state()).focused,'roadGrade','invalid combination focuses grade');check((await state()).posts,posts,'invalid grade has no POST');await capture('invalid-grade-focus');
      check(await page.evaluate(()=>{const input=document.querySelector('[data-field=roadGrade]'),message=document.getElementById(input.getAttribute('aria-errormessage'));return !!message&&message.parentElement===input.parentElement&&message.textContent.includes('UnsupportedCombination');}),true,'grade error is beside focused control');
      await act('fill',field('crossWindMps'),'0');await act('fill',field('roadGrade'),'0');
      // Given five presets. When each is selected, Then its actual SI effects reach C++.
      const presets=[['acceleration',[.65,0,0,0,0]],['coast',[0,0,0,0,0]],['brake',[0,.7,27.7777777778,0,0]],['turn',[0,0,18,4*Math.PI/180,0]],['crosswind',[.35,0,0,0,12]]];
      for(const [name,values]of presets){await act('select',field('scenario'),name);const admitted=await configure('preset-'+name);
        check(['--throttle','--brake','--initial-speed','--steer-rad','--crosswind'].map(k=>Number(admitted.nativeReadback.sides[0].options[k])),values,'native exact preset '+name);}
      const customPosts=(await state()).posts;await act('select',field('scenario'),'custom');check(await page.locator(field('scenario')).inputValue(),'custom','custom selection persists');check((await state()).posts,customPosts,'custom selection never submits');
      await act('select',field('scenario'),'acceleration');
      // Given four roads. When selected, Then the native enum agrees.
      for(const road of ['dry','wet','snow','ice']){await act('select',field('road'),road);const admitted=await configure('road-'+road);check(admitted.nativeReadback.sides[0].options['--road'],road,'native road '+road);}
      // Given both powers and demo models. When selected, Then unsupported fields stay null.
      for(const [model,power]of [['extended','electric'],['legacy','electric'],['legacy','combustion']]){
        await act('select',field('model'),model);await act('select',field('powertrain'),power);const admitted=await configure(model+'-'+power);
        check(admitted.nativeReadback.model,model,'actual model '+model);check(admitted.nativeReadback.sides[0].options['--powertrain'],power,'actual power '+power);
        if(model==='legacy')check(admitted.inputs.parameters.road,null,'legacy unsupported road null');
        if(power==='electric')check(admitted.inputs.parameters.initialEngineTemperatureK,null,'EV no engine state');}
      await act('select',field('model'),'extended');
      // Given same-physics geometry/color comparison and labelled parameter experiment.
      for(const [mode,areas]of [['same',[.8,.8]],['experiment',[.4,.9]]]){await act('select',field('pair'),mode);
        if(mode==='experiment'){await act('fill',field('pairA'),'.4');await act('fill',field('pairB'),'.9');}
        const admitted=await configure('pair-'+mode);check(admitted.nativeReadback.sides.map(s=>Number(s.options['--drag-area-m2'])),areas,'native pair '+mode);}
      await act('select',field('pair'),'single');
      // Given complete schema1/schema2 files. When imported, Then every supplied leaf is native-read back.
      const original=await readFile(root+'/tests/data/dynamic-d1.json');
      for(const version of [1,2,'optionals']){let bytes=original;
        if(version===2){const c=JSON.parse(original.toString('utf8').replaceAll('des004-synthetic-only','generic-rwd-epa-honda-l15b7-tier2-rate-v1'));c.schema='vehicle-dynamic-fuel-config-2';const rate=c.fuelModel.bsfc;delete c.fuelModel.bsfc;delete rate.bsfcKgJ;rate.fuelRateKgS=[.001,.002,.003,.005];rate.source.originalUnits='rad/s;N*m;K;kg/s';rate.source.siUnits=rate.source.originalUnits;c.fuelModel.directRate=rate;bytes=Buffer.from(JSON.stringify(c)+'\n');}
        if(version==='optionals'){const c=JSON.parse(original.toString('utf8')),back=JSON.parse(await readFile(root+'/tests/data/dynamic-d2.json','utf8'));
          c.fuelModel.dfco=back.fuelModel.dfco;c.dfcoControl=back.dfcoControl;
          // Exact assumed optional idle fixture from dynamic_production_tests.cpp::canonical.
          const source={...c.fuelModel.bsfc.source,siUnits:'rad/s;W;K;kg/s',originalUnits:'rad/s;W;K;kg/s'};
          c.fuelModel.idle={idleSpeedRadS:61,accessoryAxisW:[0,500],fuelRateKgS:[.0002,.0003],temperatureK:[330,365],source};bytes=Buffer.from(JSON.stringify(c)+'\n');}
        const file=build+'/dynamic-'+version+'.json';await writeFile(file,bytes);await act('select',field('model'),'dynamic');await act('file',field('dynamic'),file);
        await until(()=>page.evaluate(()=>qa.panel.draftState.importedSha256),v=>v===sha(bytes),'dynamic file loaded');const admitted=await configure('dynamic-'+version);
        check(admitted.nativeReadback.dynamic.rawSha256,sha(bytes),'dynamic raw bytes '+version);check(sha(admitted.nativeReadback.dynamic.canonicalJson),admitted.nativeReadback.dynamic.canonicalSha256,'canonical hash '+version);
        const leaves=[];const visit=(a,b,pointer='')=>{if(a!==null&&typeof a==='object'){for(const [key,value]of Object.entries(a))visit(value,b[key],pointer+'/'+key);}else{check(b,a,'native dynamic leaf '+version+pointer);leaves.push({pointer,input:a,native:b,passed:b===a});}};
        visit(JSON.parse(bytes.toString('utf8')),admitted.nativeReadback.dynamic.configuration);await json(out+'/dynamic-'+version+'.leaves.json',leaves);await capture('dynamic-'+version+'-consumed');}
      // Given invalid complete dynamic imports. When C++ parses them, Then rejection is visible and no admission is added.
      for(const kind of ['grade','source-unit']){const config=JSON.parse(original.toString('utf8'));
        if(kind==='grade')config.chassis.base.roadGrade=.1;else config.chassis.source.siUnits='wrong';
        const bytes=Buffer.from(JSON.stringify(config)),file=build+'/invalid-'+kind+'.json';await writeFile(file,bytes);await act('file',field('dynamic'),file);
        await until(()=>page.evaluate(()=>qa.panel.draftState.importedSha256),v=>v===sha(bytes),'invalid dynamic bytes loaded');const before=(await state()).admissions;
        await act('click','[data-action=admit]');const result=await until(state,s=>s.busy==='false'&&!!s.error,'actual dynamic parser rejection');
        check(result.admissions,before,'invalid dynamic '+kind+' no admission');check(result.error.includes('UnsupportedCombination'),true,'C++ rejection surfaced '+kind);await capture('native-invalid-'+kind);}
      // Given authenticated malformed API drafts. When the real HTTP boundary sees them, Then it rejects without a job.
      const rejectedHttp=await page.evaluate(async input=>{const cases=[];const missing=structuredClone(input);delete missing.parameters.massKg.unit;cases.push(missing);
        const mapped=structuredClone(input);mapped.mappedAero=true;cases.push(mapped);const path=structuredClone(input);path.configPath='C:/Windows/win.ini';cases.push(path);
        const results=[];for(const body of cases){body.requestId=crypto.randomUUID();body.idempotencyKey=crypto.randomUUID();try{await qa.request('/api/v1/configurations',body);results.push({status:200});}catch(e){results.push({status:qa.traffic.at(-1).status,code:e.code});}}return results;},explicit.inputs);
      check(rejectedHttp.map(r=>r.status),[400,400,400],'malformed unit/mapped/path HTTP 400');check(rejectedHttp.every(r=>typeof r.code==='string'&&r.code.length>0),true,'malformed HTTP errors typed');await json(out+'/malformed-http.json',rejectedHttp);
      const countsScript="import json,sqlite3,sys;from pathlib import Path;db=sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True);print(json.dumps({'integrity':db.execute('PRAGMA integrity_check').fetchone()[0],'counts':{table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('application_jobs','runs','batches')}}));db.close()";
      const beforeJobs=JSON.parse(sync('no-admission-jobs',[python,'-X','utf8','-B','-c',countsScript,build+'/store/workbench-records-v1.sqlite3']));
      check(beforeJobs,{integrity:'ok',counts:{application_jobs:0,runs:0,batches:0}},'all admissions and invalid drafts create zero jobs/records/batches');await json(out+'/zero-jobs-audit.json',beforeJobs);
      // Given a valid admission. When reloaded, Then only GET is sent, with no new run/configuration.
      const beforeReload=(await page.evaluate(()=>qa.traffic.filter(t=>t.method==='POST'))).length;await json(out+'/traffic-before-reload.json',await page.evaluate(()=>qa.traffic));
      await page.goto(proxy.ready.url);await until(()=>page.evaluate(()=>document.body.dataset.ready),v=>v==='true','reloaded component ready');check((await state()).posts,0,'reload no automatic POST');check((await state()).admissions,0,'reload no inferred accepted config');
      // Given an invalid blank numeric input. When submitted, Then transport remains untouched and focus is actionable.
      await act('fill',field('massKg'),'');await act('click','[data-action=admit]');check((await state()).posts,0,'blank input no POST');check((await state()).focused,'massKg','blank input focuses mass');await capture('invalid-mass-focus');await act('fill',field('massKg'),'1600');
      // Given the parent marks a run frozen/unknown. When scripts attempt edits/submission, Then no POST or draft mutation occurs.
      for(const kind of ['frozen','busy','unknown']){await page.evaluate(({kind})=>qa.panel.setAvailability({kind,reason:'当前原生运行配置已冻结；等待确认。'}),{kind});const old=await page.evaluate(()=>qa.panel.draftState.values.massKg.value);
        check(await page.evaluate(()=>document.querySelector('[data-field=massKg]').disabled),true,kind+' disables input');await page.evaluate(()=>{const e=document.querySelector('[data-field=massKg]');e.value='1900';e.dispatchEvent(new Event('input',{bubbles:true}));});
        check(await page.evaluate(()=>qa.panel.draftState.values.massKg.value),old,kind+' ignores stale input');check(await page.evaluate(()=>qa.panel.submit()),false,kind+' rejects submit');check((await state()).posts,0,kind+' no POST');await capture('locked-'+kind);}
      await page.evaluate(()=>qa.panel.setAvailability({kind:'editable'}));
      // Given a real service slot occupied by a Ready native job. When configuration is submitted, Then server 409 is visible.
      const beforeBusy=await configure('busy-base');const job=await page.evaluate(async admission=>qa.request('/api/v1/runs',{...admission.run,requestId:crypto.randomUUID(),idempotencyKey:crypto.randomUUID()}),beforeBusy);
      await until(()=>page.evaluate(async id=>qa.request('/api/v1/runs/'+id),job.runId),r=>r.state==='ready','actual busy slot ready');
      await act('fill',field('massKg'),'1750');const busyBefore=(await state()).admissions;await act('click','[data-action=admit]');
      const rejected=await until(state,s=>s.busy==='false'&&!!s.error,'busy rejection');check(rejected.admissions,busyBefore,'busy refuses new admission');check(rejected.error.includes('InvalidTransition'),true,'actual HTTP busy error shown');await capture('native-busy-error');
      check(await page.evaluate(()=>qa.panel.element.querySelector('output').dataset.state),'rejected','server rejection clears pending presentation state');
      const ready=await page.evaluate(async id=>qa.request('/api/v1/runs/'+id),job.runId);check(ready.configuration,beforeBusy.nativeReadback,'busy original frozen configuration unchanged');
      await page.evaluate(async ready=>qa.request('/api/v1/runs/'+ready.runId+'/command',{apiVersion:'workbench-api-v1',kind:'command',runId:ready.runId,idempotencyKey:crypto.randomUUID(),command:'cancel',commandSequence:ready.status.lastCommandSequence+1,expectedGeneration:ready.status.generation,expectedAcceptedStep:ready.status.acceptedStep}),ready);
      await until(()=>page.evaluate(async id=>qa.request('/api/v1/runs/'+id),job.runId),r=>r.state==='cancelled','busy run cancelled');
      await json(out+'/busy-readback.json',{job,ready});
      // Given unchanged browser inputs. When desktop/mobile and both themes render, Then captures retain readable content.
      for(const viewport of ['desktop-1440','iphone-14'])for(const theme of ['dark','light']){
        await omowright.emulate(page,viewport);await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},await page.resolveSessionId());
        await page.evaluate(()=>scrollTo(0,0));await capture(viewport+'-'+theme+'-top');await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight));await capture(viewport+'-'+theme+'-end');}
      check((await state()).errors,[],'no browser runtime errors');await json(out+'/post-count-summary.json',{beforeReload,afterReload:(await state()).posts});
      // Given an admission in flight. When the host disposes its component, Then no late callback or UI resurrection occurs.
      const beforeDispose=(await state()).admissions;check(await page.evaluate(async()=>{const promise=qa.panel.submit();qa.panel.dispose();return await promise;}),false,'disposed in-flight submission not accepted');
      check(await page.evaluate(()=>document.querySelectorAll('.configuration-panel').length),0,'dispose removes component');check((await state()).admissions,beforeDispose,'dispose has no late admission callback');
    }
    await json(out+'/traffic-final.json',await page.evaluate(()=>qa.traffic));await json(out+'/browser-final-state.json',await state());
    await snapshot('final');await register(browser.browserProcess.pid,'browser-final');
  }catch(error){failure=error;await json(out+'/error.json',{message:error.message,stack:error.stack});if(page){await writeFile(out+'/failure.snapshot.txt',await page.snapshot().then(s=>JSON.stringify(s),e=>String(e)));
      await json(out+'/traffic-at-failure.json',await page.evaluate(()=>window.qa?.traffic??[]));}}
  finally{
    if(browser){const child=browser.browserProcess;
      try{await browser.close();await until(async()=>child.exitCode!==null||child.signalCode!==null,Boolean,'browser process exits',15000);browserClosed=true;}
      catch(error){if(!(error instanceof Error))throw error;failure??=error;cleanup.push({label:'browser',error:error.message});}}
    for(const r of resources){try{cleanup.push(await r.close());}catch(error){if(!(error instanceof Error))throw error;failure??=error;cleanup.push({label:r.label,error:error.message});}}
    if(profile&&browserClosed){const resolved=path.resolve(profile);assert.ok(resolved.startsWith(path.resolve(build)+path.sep));await rm(resolved,{recursive:true});}
    const inputsAfter=await inputs();await json(out+'/inputs-after.json',inputsAfter);
    const unchanged=JSON.stringify(inputsAfter)===JSON.stringify(inputsBefore);checks.push({scenario:'declared actual input set unchanged during scenario',observed:unchanged,expected:true,passed:unchanged});
    if(!unchanged&&!failure)failure=Error('Declared actual input set changed during scenario');
    await json(out+'/commands.json',commands);await json(out+'/actions.json',actions);await json(out+'/assertions.json',checks);await json(out+'/images.json',images);
    await json(out+'/cleanup.json',{browserClosed,profileRemoved:!!profile&&browserClosed,resources:cleanup,ownedProcessIdentity:out+'/owned-processes.json'});
    await json(out+'/result.json',{status:failure?'FAIL':'PASS',manual,assertions:checks.length,images:images.length,out,build,scientificStatus:'unvalidated',fullTask14:false});
    await json(path.resolve(outRoot,manual?'manual-latest.json':'browser-latest.json'),{out,build,status:failure?'FAIL':'PASS'});
  }
  if(failure)throw failure;
}

if(process.argv.includes('--manual'))await scenario(true);
else test('configuration component real browser/native admission scenarios',{timeout:600000},()=>scenario(false));
