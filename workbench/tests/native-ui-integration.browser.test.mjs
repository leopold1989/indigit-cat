// Actual default index/main, Node proxy, Python service, C++ worker and durable store.
import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {readFile,writeFile,mkdir,cp,rm,readdir,mkdtemp,access} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';
import path from 'node:path';
import net from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';

const root=process.env.TASK14_15_ROOT??fileURLToPath(new URL('../../',import.meta.url));
const evidence=process.env.TASK14_15_EVIDENCE??await mkdtemp(path.join(tmpdir(),'native-main-qa-'));
const buildRoot=process.env.TASK14_15_BUILD??path.join(evidence,'build');
const selected=process.env.THREE_QA_CASE??'happy', task=Number(process.env.THREE_QA_TASK??15);
const python='C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe';
const loader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const json=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');
async function until(read,predicate,label,ms=20000){const end=Date.now()+ms;let value;while(Date.now()<end){value=await read();if(predicate(value))return value;await delay(30);}throw Error(label+': '+JSON.stringify(value));}
async function portClosed(port){return new Promise(resolve=>{const socket=net.connect({host:'127.0.0.1',port});socket.setTimeout(1000,()=>{socket.destroy();resolve(false);});socket.on('connect',()=>{socket.destroy();resolve(false);});socket.on('error',()=>resolve(true));});}

test(`task${task} ${selected} actual default native main`,{timeout:240000},async()=>{
  const id=randomUUID().slice(0,8),out=path.resolve(evidence,'browser-'+id),build=path.resolve(buildRoot,'b-'+id);
  await mkdir(out,{recursive:true});await mkdir(build,{recursive:true});
  const checks=[],images=[],actions=[],commands=[],resources=[],owned=[],views=[],nativePids=new Set();
  const check=(actual,expected,name,kind='behavior')=>{const passed=JSON.stringify(actual)===JSON.stringify(expected);checks.push({name,kind,observed:actual,expected,passed});assert.deepEqual(actual,expected,name);};
  const env={...process.env,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',PYTHONIOENCODING:'utf-8',
    WORKBENCH_RUNTIME_SITE:process.env.WORKBENCH_RUNTIME_SITE??'D:/数字汽车/experiments/mcp-lab-runtime/.venv/Lib/site-packages',
    VEHICLE_WORKER_BINARY:process.env.VEHICLE_WORKER_BINARY??root+'/.omo/build/final-F3/native/vehicle_workbench_worker.exe'};
  function sync(label,argv){const r=spawnSync('rtk',argv,{cwd:root,env,windowsHide:true,encoding:'utf8',timeout:45000,maxBuffer:16*1024*1024});
    commands.push({label,invocation:['rtk',...argv],cwd:root,exitCode:r.status,stdout:r.stdout,stderr:r.stderr,error:r.error?.message});assert.equal(r.status,0,label+': '+r.stderr+r.stdout);return r.stdout;}
  const py=(label,args)=>JSON.parse(sync(label,[python,'-X','utf8','-B','-m','tests.workbench_service.native_client_qa_fixture',...args]));
  async function register(pid,label){owned.push({label,identities:py(label,['--inventory',String(pid)])});await json(out+'/owned-processes.json',owned);}
  async function launch(label,argv,extra={}){
    const child=spawn('rtk',argv,{cwd:root,env:{...env,...extra},windowsHide:true,stdio:['pipe','pipe','pipe']});let stdout='',stderr='',exited=false,exitCode;
    child.stdout.on('data',b=>stdout+=b);child.stderr.on('data',b=>stderr+=b);child.once('exit',code=>{exitCode=code;exited=true;});
    const resource={label,child,ready:null,closed:false,async close(){if(this.closed)return;this.closed=true;if(!exited)child.stdin.end('shutdown\n');await until(async()=>exited,Boolean,label+' shutdown',15000);
      await writeFile(out+'/'+label+'.stdout',stdout);await writeFile(out+'/'+label+'.stderr',stderr);
      const receipt={label,pid:child.pid,exitCode,portClosed:this.ready?await portClosed(Number(new URL(this.ready.url).port)):true,
        tokenRemoved:this.ready?await access(this.ready.sessionFile).then(()=>false,e=>{if(e.code==='ENOENT')return true;throw e;}):true};
      await json(out+'/'+label+'.cleanup.json',receipt);check(receipt.exitCode,0,label+' orderly exit','cleanup');check(receipt.portClosed,true,label+' port closed','cleanup');check(receipt.tokenRemoved,true,label+' credentials removed','cleanup');return receipt;}};
    resources.unshift(resource);const lines=createInterface({input:child.stdout});
    resource.ready=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),once(child,'exit').then(([code])=>{throw Error(label+' early exit '+code+stderr);}),delay(12000).then(()=>{throw Error(label+' readiness timeout '+stderr);})]);
    lines.close();commands.push({label,invocation:['rtk',...argv],pid:child.pid,ready:resource.ready});await register(child.pid,label);return resource;
  }
  const inputFiles=['workbench/src/main.ts','workbench/src/native-client.ts','workbench/src/session-store.ts','workbench/src/ui/run-controls.ts',
    'workbench/src/renderer.ts','workbench/src/geometry-loader.ts','workbench/src/scene-tools.ts','workbench/src/model.ts','workbench/src/records.ts',
    'workbench/src/ui/config-panel.ts','workbench/src/ui/scenario-panel.ts','workbench/src/ui/telemetry.ts','workbench/src/ui/physics-panel.ts',
    'workbench/server.mjs','workbench/geometry-assets.mjs','workbench/native-display-assets.mjs','workbench/src/ui/native-scene-panel.ts','workbench/src/native-display.ts','workbench/src/display-loader.ts','workbench/index.html','workbench/style.css','workbench/contracts/physics-catalog-v1.json','workbench/contracts/workbench-api-v1.schema.json',
    'workbench/package-lock.json','workbench/tests/native-ui-integration.browser.test.mjs',
    'tools/three_qa_native_ui.py','tools/mcp_lab/process_identity.py','tools/mcp_lab/native_process.py','tools/mcp_lab/native_rpc.py',...(await readdir(root+'/tools/workbench_service')).filter(n=>n.endsWith('.py')).map(n=>'tools/workbench_service/'+n)];
  const inputs=()=>Promise.all(inputFiles.map(async name=>({path:name,sha256:sha(await readFile(path.join(root,name)))})));
  const before=await inputs();await json(out+'/inputs-before.json',before);
  let browser,page,profile,service,proxy,failure,browserClosed=false,ownedCleanupConfirmed=false,nativeSources=[];const cleanup=[];
  try{
    const binding=JSON.parse(await readFile(process.env.TASK14_15_NATIVE_BINDING??root+'/.omo/evidence/three-qt-full/exec-20261031T075655Z/final/F3/native-build-binding.json','utf8'));
    nativeSources=Array.isArray(binding.sources)?binding.sources:Object.entries(binding.sources).map(([name,sha256])=>({path:path.resolve(binding.sourceRoot??root,name),sha256}));
    const products=binding.binaries??binding.binary;
    const nativeProducts=binding.identities?.filter(i=>/vehicle_workbench_worker|CMakeCache|compile_commands/.test(i.path))??Object.entries(products).map(([name,value])=>typeof value==='string'?{path:name,sha256:value}:value);
    const bound=[];for(const item of [...nativeSources,...nativeProducts,...(binding.runtimeDlls??[])]){
      const actual=sha(await readFile(item.path));check(actual,item.sha256,'native source/binary closure '+item.path,'binding');bound.push({...item,actualSha256:actual});}await json(out+'/native-binding.json',bound);
    const receiptBindings=[];
    async function verifyReceipt(value){if(!value||typeof value!=='object')return;
      if(typeof value.path==='string'&&typeof value.sha256==='string'){const raw=await readFile(value.path);check(sha(raw),value.sha256,'native recipe artifact '+value.path,'binding');
        if(value.bytes!==undefined)check(raw.length,value.bytes,'native recipe artifact size '+value.path,'binding');receiptBindings.push(value);return;}
      for(const child of Object.values(value))await verifyReceipt(child);}
    await verifyReceipt(binding);await json(out+'/native-recipe-artifacts.json',receiptBindings);await json(out+'/native-receipt.snapshot.json',binding);
    if(binding.headerSourceBinding){const headers=JSON.parse(await readFile(binding.headerSourceBinding,'utf8')),headerChecks=[];
      for(const [file,expected]of Object.entries(headers)){const actual=sha(await readFile(file));check(actual,expected,'actual native header/source dependency '+file,'binding');headerChecks.push({path:file,sha256:actual});}
      await json(out+'/native-header-binding.json',headerChecks);}
    if(binding.compilerProgram)check(sha(await readFile(binding.compilerProgram.path)),binding.compilerProgram.sha256,'actual native compiler bytes','binding');
    if(typeof binding.build==='string'){check(sha(await readFile(binding.build+'/CMakeCache.txt')),binding.cmakeCacheSha256,'actual native CMake cache','binding');
      check(sha(await readFile(binding.build+'/compile_commands.json')),binding.compileCommandsSha256,'actual native compile commands','binding');}
    await json(out+'/source-lease-bound-card.json',{task:'14-15-ui-integration',root,head:sync('head',['git','rev-parse','HEAD']).trim(),
      branch:sync('branch',['git','branch','--show-current']).trim(),original14Start:task===14?'2026-11-01T17:05:06.258Z':'2026-11-01T05:35:07.782Z',original15Start:'2026-11-01T05:22:19.503Z',deadline:task===14?'2026-11-01T21:05:06.258Z':'2026-11-01T09:22:19.503Z',clockReset:false,inputs:before,nativeBinding:out+'/native-binding.json'});
    sync('compile-main',[process.execPath,root+'/workbench/node_modules/typescript/bin/tsc','-p',root+'/workbench/tsconfig.json','--outDir',build+'/dist']);
    for(const name of ['server.mjs','geometry-assets.mjs','native-display-assets.mjs','index.html','style.css','reference.py'])await cp(root+'/workbench/'+name,build+'/'+name);
    await cp(root+'/workbench/contracts',build+'/contracts',{recursive:true});await cp(root+'/workbench/node_modules/three',build+'/node_modules/three',{recursive:true});await json(build+'/package.json',{type:'module'});
    const fixture=py('fixture',['--fixture',build]);
    const registered=JSON.parse(await readFile(fixture.registry,'utf8'));for(const dll of registered.runtimeDlls)check(sha(await readFile(dll.path)),dll.sha256,'actual registered runtime bytes '+dll.path,'binding');
    await json(out+'/native-registry.json',registered);
    service=await launch('service',[python,'-X','utf8','-B','-m','tools.workbench_service','--registry',fixture.registry,'--store',build+'/store']);
    const displayLaunch=JSON.parse(await readFile(root+'/.omo/evidence/three-qt-full/resume-20261101T051725Z/task-16-server-bridge/configured-launch.json','utf8'));
    const assetLaunch=JSON.parse(await readFile(displayLaunch.launchConfig,'utf8'));
    check(sha(await readFile(assetLaunch.WORKBENCH_DISPLAY_ADMISSION)),assetLaunch.WORKBENCH_DISPLAY_ADMISSION_SHA256,'separately pinned native display admission','binding');
    const admissionBytes=await readFile(assetLaunch.WORKBENCH_GEOMETRY_ADMISSION);check(sha(admissionBytes),assetLaunch.WORKBENCH_GEOMETRY_ADMISSION_SHA256,'independently pinned local geometry admission','binding');
    await json(out+'/asset-launch-binding.json',{descriptor:assetLaunch.WORKBENCH_GEOMETRY_ADMISSION,sha256:sha(admissionBytes),scope:'separately admitted NATIVE geometry product; not a ROOT build or native run geometry binding'});
    proxy=await launch('proxy',[process.execPath,build+'/server.mjs'],{...assetLaunch,PORT:'0',WORKBENCH_PYTHON:python,WORKBENCH_CONTROL_STDIN:'1',WORKBENCH_SERVICE_SESSION:service.ready.sessionFile,WORKBENCH_PROXY_SESSION:build+'/proxy-session.json'});
    const {loadOmowright}=await import(pathToFileURL(loader));const {omowright}=await loadOmowright();
    profile=build+'/profile';await mkdir(profile);browser=await omowright.connectPipe({browserPath:'C:/Program Files/Google/Chrome/Application/chrome.exe',
      browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--user-data-dir='+profile],storageRoot:build,commandTimeoutMs:20000});
    await register(browser.browserProcess.pid,'browser');page=await browser.newTab('about:blank');
    await page.cdp.send('Page.addScriptToEvaluateOnNewDocument',{source:`window.nativeQaTraffic=[];window.nativeQaAssets=[];window.nativeQaErrors=[];
      const originalFetch=window.fetch;window.fetch=async function(input,init){const route=String(input);const record={route,method:init?.method??'GET',body:init?.body?JSON.parse(init.body):null};
        const response=await originalFetch.apply(this,arguments);if(route.startsWith('/api/v1/')&&!route.endsWith('/session')){record.status=response.status;record.response=await response.clone().json();window.nativeQaTraffic.push(record);}
        const pathname=new URL(route,location.origin).pathname;if(pathname.startsWith('/assets/native-geometry/')||pathname==='/contracts/physics-catalog-v1.json'){
          const bytes=await response.clone().arrayBuffer();record.pathname=pathname;record.status=response.status;record.bytes=bytes.byteLength;
          record.sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(n=>n.toString(16).padStart(2,'0')).join('');window.nativeQaAssets.push(record);}
        if(window.nativeQaResetFault&&route.endsWith('/command')&&init?.body&&JSON.parse(init.body).command==='reset'){
          const value=await response.json();window.nativeQaResetHeld=true;await new Promise(resolve=>{window.nativeQaReleaseReset=resolve;});
          value.reset.idempotencyKey='stale_cached_intent';return new Response(JSON.stringify(value),{status:response.status,headers:response.headers});}return response;};
      addEventListener('error',e=>nativeQaErrors.push(String(e.error??e.message)));addEventListener('unhandledrejection',e=>nativeQaErrors.push(String(e.reason)));`},await page.resolveSessionId());
    await omowright.emulate(page,'desktop-1440');await page.goto(proxy.ready.url);
    const state=()=>page.evaluate(()=>({connection:document.body.dataset.connection,lifecycle:document.body.dataset.lifecycle,runId:document.body.dataset.runId,generation:Number(document.body.dataset.generation),step:Number(document.body.dataset.committedStep),
      config:!!document.querySelector('.configuration-panel'),runDisabled:document.querySelector('#run')?.disabled,notice:document.querySelector('#notice')?.textContent,
      error:document.querySelector('.configuration-panel [role=alert]')?.textContent,configState:document.querySelector('.configuration-panel output')?.dataset.state,
      focused:document.activeElement?.getAttribute('data-field'),posts:nativeQaTraffic.filter(t=>t.method==='POST').length,errors:nativeQaErrors}));
    await until(state,s=>s.connection==='connected'&&s.config,'actual main ready');
    await until(()=>page.evaluate(()=>document.body.dataset.nativeGeometry),v=>typeof v==='string'&&v.length===64,'actual main loads admitted canonical geometry');
    const observe=async label=>{const tree=omowright.compactSnapshot(await page.snapshot());await writeFile(out+'/'+label+'.snapshot.txt',tree);actions.push({action:'observe',label,tree});};
    const act=async(kind,selector,value)=>{await observe('observe-'+actions.length);const box=await page.locator(selector).boundingBox();assert.ok(box,'observed target '+selector);actions.push({action:kind,selector,value,box});
      if(kind==='fill')await page.locator(selector).fill(value);else if(kind==='select')await page.locator(selector).selectOption(value);else if(kind==='file')await page.locator(selector).setInputFiles(value);else if(kind==='press')await page.locator(selector).press(value);else await page.locator(selector).click();};
    const field=name=>'[data-field="'+name+'"]';
    const capture=async name=>{await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const raw=await page.screenshot({type:'png'});assert.equal(raw.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
      const file=out+'/'+name+'.png';await writeFile(file,raw);const viewport=await page.evaluate(()=>({width:innerWidth,height:innerHeight,dpr:devicePixelRatio,overflow:document.documentElement.scrollWidth>innerWidth,sidebarOverflow:document.querySelector('.sidebar').scrollWidth>document.querySelector('.sidebar').clientWidth}));
      images.push({name,path:file,sha256:sha(raw),bytes:raw.length,width:raw.readUInt32BE(16),height:raw.readUInt32BE(20),viewport});check(viewport.overflow,false,name+' primary content reflows','visual');check(viewport.sidebarOverflow,false,name+' configuration diagnostics stay inside sidebar','visual');};
    const traffic=()=>page.evaluate(()=>nativeQaTraffic);
    const admit=async label=>{const count=(await traffic()).filter(t=>t.method==='POST'&&t.route==='/api/v1/configurations').length;await act('click','[data-action=admit]');
      await until(state,s=>s.configState==='accepted'||!!s.error,label+' admission settles');const s=await state();check(s.error,'',label+' no admission error');
      const records=await traffic(),posts=records.filter(t=>t.method==='POST'&&t.route==='/api/v1/configurations');check(posts.length,count+1,label+' exactly one admission POST');
      const posted=posts.at(-1);check(posted.status,200,label+' actual native admission');check(posted.response.validation.simulationJobCreated,false,label+' admission creates no job');
      const readback=records.findLast(t=>t.route==='/api/v1/configurations/'+posted.response.configId);check(readback?.response,posted.response,label+' immutable GET equals POST');
      await json(out+'/'+label+'.admission.json',posted);return posted.response;};
    const readView=async label=>{const view=await page.evaluate(async()=>{const {NativeClient}=await import('/dist/native-client.js');const c=new NativeClient();await c.connect();return c.read(document.body.dataset.runId);});
      const pid=view.job.process?.pid;if(typeof pid==='number'&&!nativePids.has(pid)&&['ready','running','paused'].includes(view.job.state)){await register(pid,'native-'+view.job.runId);nativePids.add(pid);}
      views.push({label,view});await json(out+'/'+label+'.view.json',view);return view;};
    const cmd=async(command,expected)=>{await act('click','[data-command="'+command+'"]');await until(state,s=>s.lifecycle===expected,command+' acknowledged lifecycle');
      await until(()=>page.evaluate(()=>document.querySelector('#native-run-controls section').getAttribute('aria-busy')),v=>v==='false','control confirmation settled');};
    check((await state()).posts,0,'default main initialization has zero POSTs');check((await state()).runDisabled,true,'unadmitted draft cannot create a run');await capture('main-initial');
    await until(()=>page.evaluate(()=>document.querySelector('#native-display-status')?.textContent),v=>v?.includes('显示已核验')||v?.includes('unavailable'),'display admission settles');
    await json(out+'/display-controls.json',await page.evaluate(()=>({status:document.querySelector('#native-display-status')?.textContent,groups:Array.from(document.querySelectorAll('[data-display-group]')).map(c=>({group:c.dataset.displayGroup,disabled:c.disabled,checked:c.checked,label:c.parentElement?.textContent,title:c.title})),metadata:document.querySelector('#native-display-metadata')?.textContent})));
    await page.evaluate(()=>document.querySelector('#native-scene-panel').scrollIntoView());await capture('task14-native-display-controls');
    await json(out+'/presentation-dependency.json',await page.evaluate(()=>({
      nativeDisplayStatus:document.querySelector('#native-display-status')?.textContent,
      nativeGroups:Array.from(document.querySelectorAll('[data-display-group]')).map(e=>e.dataset.displayGroup),
      airflowControlPresent:Array.from(document.querySelectorAll('#native-scene-panel input,#native-scene-panel button,#native-scene-panel select')).some(e=>/airflow|smoke|tunnel/i.test(e.id+' '+e.getAttribute('data-field')+' '+e.getAttribute('data-display-action'))),
      visibleText:document.querySelector('#native-scene-panel')?.innerText.slice(0,5000),
      affectedRows:['QTP-0504','QTP-0749','QTP-0755'],
      scope:'Native admission and separately labeled illustrative display controls; no CFD or scientific claim.'
    })));

    if(task===14&&selected!=='corpus'){
      const noNavPosts=(await state()).posts;
      for(const [id,pageName,target]of [['QTP-0016','overview','.identity-strip'],['QTP-0025','configuration','.configuration-panel'],['QTP-0026','view','#native-scene-panel'],['QTP-0027','results','#native-telemetry'],['QTP-0028','evidence','#check-list']]){
        await page.evaluate(()=>scrollTo(0,0));await act('click','[data-workspace-page="'+pageName+'"]');
        check(await page.evaluate(()=>document.body.dataset.workspacePage),pageName,id+': actual selected workspace page');
        check(await page.evaluate(selector=>document.activeElement===document.querySelector(selector),target),true,id+': focus restored to actual content');
        await json(out+'/'+id+'.navigation.json',await page.evaluate(()=>({page:document.body.dataset.workspacePage,focus:document.activeElement?.id||document.activeElement?.className,text:document.activeElement?.textContent.slice(0,1000)})));await capture(id+'-navigation');
      }
      await page.evaluate(()=>scrollTo(0,0));await act('click','#native-workspace-toggle');
      check(await page.evaluate(()=>document.querySelector('.sidebar').hidden),true,'QTP-0017: workspace sidebar actually hides');await capture('QTP-0017-hidden');await act('click','#native-workspace-toggle');
      check(await page.evaluate(()=>document.querySelector('.sidebar').hidden),false,'QTP-0017: workspace sidebar restores');
      await act('press','[data-field=massKg]','Control+f');check((await state()).focused,'search','QTP-0176: global shortcut focuses enabled search');
      await act('fill','[data-field=search]','pressure');const filtered=await page.evaluate(()=>Array.from(document.querySelectorAll('.configuration-panel .field-group input[type=number]')).filter(c=>c.getClientRects().length>0).map(c=>c.dataset.field));
      check(filtered,['tirePressurePa'],'QTP-0039: search actually filters parameter rows');await capture('QTP-0039-filter');await act('fill','[data-field=search]','');
      for(const [key,pageName]of [['1','configuration'],['2','view'],['3','results'],['4','evidence']]){await act('press','#native-workspace-toggle','Control+'+key);check(await page.evaluate(()=>document.body.dataset.workspacePage),pageName,'QTP-0175: Ctrl+'+key+' selects '+pageName);}
      await act('press','#native-workspace-toggle','F1');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),true,'QTP-0177: F1 opens real help dialog');await capture('QTP-0177-help');
      await act('press','#native-keyboard-help button','Escape');check(await page.evaluate(()=>document.querySelector('#native-keyboard-help').open),false,'QTP-0177: Escape dismisses help');
      for(const id of ['QTP-0016','QTP-0017','QTP-0025','QTP-0026','QTP-0027','QTP-0028','QTP-0039','QTP-0175','QTP-0176','QTP-0177'])check((await state()).posts,noNavPosts,id+': navigation and keyboard have zero POSTs');
      await page.evaluate(()=>scrollTo(0,0));await act('click','[data-workspace-page=configuration]');
    }

    if(task===14&&selected==='happy'){
      await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');
      for(const preset of ['acceleration','coast','brake','turn','crosswind']){await act('select',field('scenario'),preset);await admit('preset-'+preset);}
      await act('select',field('scenario'),'acceleration');
      for(const road of ['dry','wet','snow','ice']){await act('select',field('road'),road);const a=await admit('road-'+road);check(a.nativeReadback.sides[0].options['--road'],road,'native consumed road '+road);}
      for(const [model,power]of [['extended','electric'],['legacy','electric'],['legacy','combustion']]){await act('select',field('model'),model);await act('select',field('powertrain'),power);const a=await admit(model+'-'+power);check(a.nativeReadback.model,model,'native model '+model);}
      await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');
      const edits={durationS:'2',stepS:'0.01',massKg:'1650',throttle:'0.45',brake:'0.05',initialSpeedMps:'7',windMps:'3',roadGrade:'5',dragAreaM2:'0.72',
        payloadKg:'50',ambientTemperatureK:'25',altitudeM:'100',accessoryPowerW:'100',initialEngineTemperatureK:'60',initialTireTemperatureK:'25',tirePressurePa:'280'};
      for(const [name,value] of Object.entries(edits))await act('fill',field(name),value);
      const explicit=await admit('explicit-units');
      for(const [name,value] of Object.entries({durationS:2,stepS:.01,massKg:1650,throttle:.45,brake:.05,initialSpeedMps:7,windMps:3,roadGrade:.05,dragAreaM2:.72,payloadKg:50,
        ambientTemperatureK:298.15,roadTemperatureK:298.15,altitudeM:100,accessoryPowerW:100,initialEngineTemperatureK:333.15,initialTireTemperatureK:298.15,tirePressurePa:280000}))
        check(explicit.inputs.parameters[name].value,value,'actual SI input '+name);
      check(explicit.nativeReadback.sides[0].options['--tire-pressure-pa'],'280000','QTP-0070: actual native pressure consumes independent 280 kPa input');
      check(explicit.inputs.parameters.massKg.selection,'explicit','explicit default intent survives native admission');
      await act('fill',field('roadGrade'),'0');await act('fill',field('steerAngleRad'),'3');await act('fill',field('crossWindMps'),'4');
      const planar=await admit('explicit-planar');check(planar.inputs.parameters.crossWindMps.value,4,'independent native sidewind');
      check(planar.inputs.parameters.steerAngleRad.value,3*Math.PI/180,'steering degrees convert exactly once');
      await act('fill',field('steerAngleRad'),'0');await act('fill',field('crossWindMps'),'0');
      for(const mode of ['same','experiment']){await act('select',field('pair'),mode);if(mode==='experiment'){await act('fill',field('pairA'),'0.4');await act('fill',field('pairB'),'0.9');}
        const a=await admit('pair-'+mode);check(a.nativeReadback.sides.map(s=>Number(s.options['--drag-area-m2'])),mode==='same'?[.72,.72]:[.4,.9],'actual A/B native consumption '+mode);}
      await act('select',field('pair'),'single');
      const original=await readFile(root+'/tests/data/dynamic-d1.json');
      for(const version of [1,2,'optionals']){let bytes=original;
        if(version===2){const c=JSON.parse(original.toString('utf8').replaceAll('des004-synthetic-only','generic-rwd-epa-honda-l15b7-tier2-rate-v1'));c.schema='vehicle-dynamic-fuel-config-2';
          const rate=c.fuelModel.bsfc;delete c.fuelModel.bsfc;delete rate.bsfcKgJ;rate.fuelRateKgS=[.001,.002,.003,.005];rate.source.originalUnits='rad/s;N*m;K;kg/s';rate.source.siUnits=rate.source.originalUnits;c.fuelModel.directRate=rate;bytes=Buffer.from(JSON.stringify(c)+'\n');}
        if(version==='optionals'){const c=JSON.parse(original.toString('utf8')),back=JSON.parse(await readFile(root+'/tests/data/dynamic-d2.json','utf8'));
          c.fuelModel.dfco=back.fuelModel.dfco;c.dfcoControl=back.dfcoControl;
          const source={...c.fuelModel.bsfc.source,siUnits:'rad/s;W;K;kg/s',originalUnits:'rad/s;W;K;kg/s'};
          c.fuelModel.idle={idleSpeedRadS:61,accessoryAxisW:[0,500],fuelRateKgS:[.0002,.0003],temperatureK:[330,365],source};bytes=Buffer.from(JSON.stringify(c)+'\n');}
        const file=build+'/dynamic-'+version+'.json';await writeFile(file,bytes);await act('select',field('model'),'dynamic');await act('file',field('dynamic'),file);
        await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),value=>value.includes(sha(bytes)),'dynamic raw hash visible');
        const a=await admit('dynamic-'+version);check(a.nativeReadback.dynamic.rawSha256,sha(bytes),'actual dynamic raw bytes '+version);
        const leaves=[];const visit=(input,observed,pointer='')=>{if(input!==null&&typeof input==='object'){for(const [key,value]of Object.entries(input))visit(value,observed[key],pointer+'/'+key);}
          else{check(observed,input,'actual native dynamic leaf '+version+pointer);leaves.push({pointer,input,observed,passed:observed===input});}};
        visit(JSON.parse(bytes.toString('utf8')),a.nativeReadback.dynamic.configuration);await json(out+'/dynamic-'+version+'.leaves.json',leaves);
      }
    }
    if(task===14&&process.env.TASK14_CORPUS_MODULE){const corpus=await import(pathToFileURL(process.env.TASK14_CORPUS_MODULE));await corpus.run({page,act,field,admit,state,until,check,capture,json,build,out});}
    await act('select',field('model'),'extended');await act('select',field('powertrain'),'combustion');await act('fill',field('durationS'),'20');await act('fill',field('stepS'),'0.001');
    const admission=await admit('lifecycle-base');check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,0,'all configuration activity creates no run');
    if(task===14&&selected==='failure'){
      await act('fill',field('roadGrade'),'5');await act('select',field('model'),'dynamic');
      const dynamicGradeFile=build+'/dynamic-grade.json';await writeFile(dynamicGradeFile,await readFile(root+'/tests/data/dynamic-d1.json'));
      await act('file',field('dynamic'),dynamicGradeFile);await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),v=>v.includes('已导入'),'dynamic grade source imported');
      await act('click','[data-action=admit]');await until(state,s=>s.configState==='accepted'||!!s.error,'dynamic grade decision');
      await capture('dynamic-grade-decision');await json(out+'/dynamic-grade-state.json',await state());
      check((await state()).configState,'rejected','QTP-0063: nonzero grade cannot silently enter the dynamic model');
      check((await state()).runDisabled,true,'QTP-0063: rejected dynamic grade cannot create a job');
      await act('select',field('model'),'extended');await act('fill',field('roadGrade'),'0');await act('click','[data-action=restore]');
      const beforePosts=(await state()).posts;
      await act('fill',field('massKg'),'');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'invalid numeric draft sends no POST');check((await state()).focused,'massKg','invalid numeric focuses labelled field');
      check((await state()).runDisabled,true,'changed invalid draft cannot use retained admission');await capture('invalid-mass-keyboard-focus');
      await act('click','[data-action=restore]');check((await state()).runDisabled,false,'explicit restore recovers admitted draft without POST');
      await act('fill',field('roadGrade'),'5');await act('fill',field('steerAngleRad'),'2');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'grade plus steering rejects before transport');check((await state()).focused,'roadGrade','grade plus steering focuses slope error');await capture('invalid-grade-steering');
      await act('click','[data-action=restore]');
      await act('fill',field('roadGrade'),'5');await act('fill',field('crossWindMps'),'4');await act('click','[data-action=admit]');
      check((await state()).posts,beforePosts,'grade plus sidewind rejected without POST');check(Boolean((await state()).error),true,'invalid combination has a visible diagnosis');
      await act('click','[data-action=restore]');
      const rejected=await page.evaluate(async inputs=>{const {NativeClient}=await import('/dist/native-client.js');const c=new NativeClient();await c.connect();const results=[];
        for(const kind of ['missing-unit','mapped-aero']){const draft=structuredClone(inputs);draft.requestId=crypto.randomUUID();draft.idempotencyKey=crypto.randomUUID();
          if(kind==='missing-unit')delete draft.parameters.massKg.unit;else {draft.mappedAero=true;draft.parameters.roadGrade.value=.05;}
          try{await c.configure(draft,AbortSignal.timeout(15000));results.push({kind,accepted:true});}catch(error){results.push({kind,code:error.code});}}
        return results;},admission.inputs);
      check(rejected.every(row=>typeof row.code==='string'&&row.code.length>0),true,'actual service rejects malformed unit and unsupported mapped input');
      check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,0,'invalid configuration cases create zero jobs');await json(out+'/configuration-rejections.json',rejected);
      await act('select',field('model'),'dynamic');
      const nanRaw=(await readFile(root+'/tests/data/dynamic-d1.json','utf8')).replace(/("massKg"\s*:\s*)[0-9.]+/,'$1NaN');assert.ok(nanRaw.includes(':NaN')||nanRaw.includes(': NaN'));
      const nanFile=build+'/nonfinite-dynamic.json';await writeFile(nanFile,nanRaw);await act('file',field('dynamic'),nanFile);
      await until(state,s=>s.error.includes('InvalidJson'),'NaN file visible rejection');check((await state()).focused,'dynamic','nonfinite JSON focuses imported file');await capture('invalid-dynamic-nan');
      const noUnits=JSON.parse(await readFile(root+'/tests/data/dynamic-d1.json','utf8'));delete noUnits.chassis.source.siUnits;
      const noUnitsFile=build+'/missing-units-dynamic.json';await writeFile(noUnitsFile,JSON.stringify(noUnits));await act('file',field('dynamic'),noUnitsFile);
      await until(()=>page.evaluate(()=>document.querySelector('.configuration-panel').textContent),v=>v.includes('missing-units-dynamic.json'),'missing-unit source imported');
      await act('click','[data-action=admit]');await until(state,s=>!!s.error,'native missing-unit rejection visible');
      check((await state()).configState,'rejected','actual native missing-unit error marks draft rejected');
      check(await page.evaluate(()=>document.activeElement?.id),'configuration-error','actual native rejection focuses visible alert');
      check((await state()).runDisabled,true,'missing-unit source cannot create a native job');check((await state()).error.includes('InvalidInput: prepareDynamic: dynamic JSON: missing field: siUnits'),true,'QTP-0728: actual native unit diagnostic reaches visible UI');await capture('invalid-dynamic-missing-units');
      await act('click','[data-action=restore]');

    }
    const countsScript="import json,sqlite3,sys;from pathlib import Path;db=sqlite3.connect(Path(sys.argv[1]).as_uri()+'?mode=ro',uri=True);print(json.dumps({'integrity':db.execute('PRAGMA integrity_check').fetchone()[0],'counts':{table:db.execute('SELECT count(*) FROM '+table).fetchone()[0] for table in ('application_jobs','runs','batches')}}));db.close()";
    const zeroJobs=JSON.parse(sync('zero-job-audit',[python,'-X','utf8','-B','-c',countsScript,build+'/store/workbench-records-v1.sqlite3']));
    check(zeroJobs,{integrity:'ok',counts:{application_jobs:0,runs:0,batches:0}},'actual SQLite has zero jobs/runs/batches after admission and invalid drafts');await json(out+'/zero-jobs.audit.json',zeroJobs);
    await act('click','#run');await until(state,s=>s.lifecycle==='ready','actual native run ready');const ready=await readView('ready');check(ready.job.configuration,admission.nativeReadback,'created run consumes admitted immutable configuration');
    check(ready.job.status.identity.binarySha256,sha(await readFile(env.VEHICLE_WORKER_BINARY)),'run identity matches actual selected native worker bytes');
    check(ready.job.process.executableHash,ready.job.status.identity.binarySha256,'actual native process executable matches frozen run');
    check(await page.evaluate(()=>document.querySelector('[data-field=massKg]').disabled),true,'live run locks configuration');
    if(task===14){
      const frozenPosts=(await state()).posts;
      const locked=await page.evaluate(()=>Array.from(document.querySelectorAll('.configuration-panel input,.configuration-panel select,.configuration-panel button')).filter(c=>!c.disabled).map(c=>c.getAttribute('data-field')??c.getAttribute('data-action')));
      check(locked,[],'Task14 frozen run disables every configuration editor and admission action');
      await act('press','[data-action=refresh]','Tab');
      check((await state()).posts,frozenPosts,'Task14 frozen keyboard attempt creates no new job or configuration');
      await capture('task14-frozen-configuration');

      if(selected!=='corpus'){
      const activeDisplayBefore=await readView('active-presentation-before');
      await page.evaluate(()=>document.querySelector('#native-airflow').scrollIntoView({block:'center'}));await act('click','#native-airflow');await act('click','#native-airflow');
      const activeDisplayAfter=await readView('active-presentation-after');check(activeDisplayAfter.job.status,activeDisplayBefore.job.status,'QTP-0504: live-ready display toggle preserves native status');
      await cmd('cancel','cancelled');
      // Long display matrix uses the sealed journal so the frozen wall budget is not consumed by screenshots.
      const displayBefore=await readView('presentation-before');
      const protocolFile=build+'/store/'+displayBefore.job.runId+'/native/stdout.ndjson';
      const protocolBefore=sha(await readFile(protocolFile));
      const metadata=()=>page.evaluate(()=>JSON.parse(document.querySelector('#native-display-metadata').textContent));
      await page.evaluate(()=>document.querySelector('[data-display-action=camera-sync]').scrollIntoView({block:'center'}));await act('click','[data-display-action=camera-sync]');
      const displayMetadataBefore=await metadata();await json(out+'/presentation-before.metadata.json',displayMetadataBefore);
      const protectedState=s=>({geometryHash:s.geometryHash,identity:s.identity,A:s.A,B:s.B,poses:s.poses,forceMode:s.forceMode,mechanismAssembly:s.mechanismAssembly});
      for(const [flag,ids]of [['tunnel',['QTP-0749','QTP-0755']],['airflow',['QTP-0504','QTP-0755']],['smokeOnly',['QTP-0755']],['thermal',['QTP-0755']]]){
        await page.evaluate(selector=>document.querySelector(selector).scrollIntoView({block:'center'}),'#native-'+flag);
        await act('click','#native-'+flag);const displayed=await metadata();
        for(const id of ids){check(displayed.illustration.flags[flag],true,id+': '+flag+' actual checked display state');const geometryState=s=>flag==='smokeOnly'?JSON.parse(JSON.stringify(protectedState(s),(key,value)=>key==='visible'||key==='visibleBatchCount'?undefined:value)):protectedState(s);check(geometryState(displayed),geometryState(displayMetadataBefore),id+': '+flag+' preserves native geometry/pose/inspection apart from requested visibility');}
        await json(out+'/presentation-'+flag+'.metadata.json',displayed);await capture('presentation-'+flag+'-controls');
        await page.evaluate(()=>document.querySelector('#scene').scrollIntoView({block:'center'}));await capture('presentation-'+flag+'-scene');
        await page.evaluate(selector=>document.querySelector(selector).scrollIntoView({block:'center'}),'#native-'+flag);await act('click','#native-'+flag);
        check((await metadata()).illustration.flags[flag],false,'QTP-0755: '+flag+' clears independently');
      }
      for(const group of ['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior']){
        const id='QTP-'+String(490+['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior'].indexOf(group)).padStart(4,'0');
        const selector='[data-display-group="'+group+'"]';await page.evaluate(s=>document.querySelector(s).scrollIntoView({block:'center'}),selector);
        const original=await page.evaluate(s=>document.querySelector(s).checked,selector);await act('click',selector);
        check((await metadata()).A.nativeDisplay.groups.find(g=>g.id===group).ownerVisible,!original,id+': exact native owner visibility toggles');
        await json(out+'/'+id+'.visible.metadata.json',await metadata());await capture(id+'-visibility');await act('click',selector);
        check((await metadata()).A.nativeDisplay.groups.find(g=>g.id===group).ownerVisible,original,id+': visibility restores without changing identity');
      }
      await page.evaluate(()=>document.querySelector('#native-presentation-mode').scrollIntoView({block:'center'}));await act('select','#native-presentation-mode','real');
      for(const flag of ['tunnel','airflow','smokeOnly','thermal'])check(await page.evaluate(s=>document.querySelector(s).matches(':disabled'),'#native-'+flag),true,'QTP-0755: real data mode disables '+flag);
      check((await metadata()).illustration.visible,false,'QTP-0755: real data mode has zero synthetic replacement layer');
      await json(out+'/presentation-real.metadata.json',await metadata());await capture('presentation-real-rejection');
      const noDisplayPosts=(await state()).posts;await act('press','#native-presentation-mode','Tab');check((await state()).posts,noDisplayPosts,'QTP-0755: disabled display keyboard creates no POST');
      await act('select','#native-presentation-mode','illustrative');
      if(process.env.TASK14_EXTRA_MODULE){const extra=await import(pathToFileURL(process.env.TASK14_EXTRA_MODULE));await extra.run({page,act,state,check,capture,json,out,metadata});}
      const displayAfter=await readView('presentation-after');
      check(displayAfter.job.status,displayBefore.job.status,'QTP-0755: idle display actions preserve native step/time/journal identity');
      check(displayAfter.job.configuration,displayBefore.job.configuration,'QTP-0755: display actions preserve exact native configuration');
      check(sha(await readFile(protocolFile)),protocolBefore,'QTP-0755: display actions preserve exact native protocol bytes');
      check(protectedState(await metadata()),protectedState(displayMetadataBefore),'QTP-0755: all display actions restore protected scene state');
      await json(out+'/presentation-invariants.json',{protocolFile,protocolSha256Before:protocolBefore,protocolSha256After:sha(await readFile(protocolFile)),before:displayBefore.job.status,after:displayAfter.job.status});

      }
      if(selected==='corpus')await cmd('cancel','cancelled');await readView('task14-cancelled');
      check((await traffic()).filter(t=>t.route==='/api/v1/runs'&&t.method==='POST').length,1,'Task14 explicit create and cancel owns exactly one real native job');
    }else if(selected==='failure'){
      const prefix=await readView('failure-parent'),oldSequence=prefix.job.status.lastCommandSequence;
      await page.evaluate(()=>{window.nativeQaResetFault='old-key-held';});
      await act('click','[data-command=reset]');await until(()=>page.evaluate(()=>window.nativeQaResetHeld),Boolean,'actual reset response held at HTTP boundary');
      check((await state()).generation,prefix.job.status.generation,'held reset ACK cannot switch generation early');
      check(await page.evaluate(()=>document.querySelector('[data-command=singleStep]').disabled),true,'held response blocks duplicate commands');await capture('held-reset-retains-prefix');
      await page.evaluate(()=>nativeQaReleaseReset());await until(state,s=>s.notice.includes('Reset response does not match'),'mismatched reset remains uncertain');
      check((await state()).generation,prefix.job.status.generation,'unmatched ACK never switches visible generation');check((await state()).step,prefix.job.status.committedStep,'unmatched ACK never clears visible prefix');
      check(await page.evaluate(()=>document.querySelector('[data-command=singleStep]').disabled),true,'uncertain reset blocks further mutations');await capture('unmatched-reset-retains-prefix');
      const authoritative=await readView('published-reset-not-accepted');check(authoritative.job.status.generation,prefix.job.status.generation+1,'real backend reset occurred once');check(authoritative.job.status.lastCommandSequence,oldSequence+1,'real backend sequence advanced once');
      await act('click','[data-action=refresh]');await until(state,s=>s.notice.includes('generation changed'),'readback cannot invent a reset confirmation');
      check((await state()).generation,prefix.job.status.generation,'GET with cached ACK retains old view');
      await page.evaluate(async()=>{window.nativeQaResetFault=null;const {NativeClient}=await import('/dist/native-client.js');const c=new NativeClient();await c.connect();const r=await c.read(document.body.dataset.runId);await c.command(r.job,'cancel');});
    }else{
      await cmd('reset','ready');const resetReady=await readView('ready-reset');check(resetReady.job.status.generation,ready.job.status.generation+1,'ready reset changes generation only after ACK');
      check(resetReady.job.process.pid,ready.job.process.pid,'ready reset retains the original owned native process');
      check(resetReady.history.map(h=>h.generation),[1,2],'ready reset retains old generation');
      await cmd('start','running');await cmd('pause','paused');const paused=await readView('paused');
      await cmd('singleStep','paused');const stepped=await readView('stepped');check(stepped.job.status.acceptedStep,paused.job.status.acceptedStep+1,'single step advances exactly one accepted boundary');
      await cmd('reset','ready');const resetPaused=await readView('paused-reset');check(resetPaused.history.map(h=>h.generation),[1,2,3],'paused reset retains all history');
      check(resetPaused.job.process.pid,ready.job.process.pid,'paused reset retains the original owned native process');
      await cmd('start','running');await cmd('pause','paused');await cmd('resume','running');await cmd('cancel','cancelled');const cancelled=await readView('cancelled');
      check(cancelled.job.status.scientificStatus,'unvalidated','cancelled native execution does not promote science');
      await page.evaluate(()=>document.querySelector('#native-telemetry').scrollIntoView());await capture('native-telemetry');
      const reading=await page.evaluate(()=>{const e=document.querySelector('#native-telemetry output[data-quantity="speedMps"]');return e?{value:e.dataset.value,step:Number(e.dataset.acceptedStep),generation:Number(e.dataset.generation)}:null;});
      check(Number(reading.value),cancelled.samples.find(s=>s.acceptedStep===reading.step).sides[0].motion.speedMps,'HUD speed is the selected exact native value');
      const trace=await page.evaluate(()=>JSON.parse(document.querySelector('#native-telemetry g[data-side="A"]').getAttribute('data-points')));
      check(trace.every(point=>{const sample=cancelled.samples.find(s=>s.acceptedStep===point.acceptedStep);return sample&&point.timeS===sample.sides[0].motion.timeS&&point.value===sample.sides[0].motion.speedMps;}),true,'every displayed chart point matches an exact native sample');
      check(trace.at(-1).acceptedStep,cancelled.samples.at(-1).acceptedStep,'chart endpoint is the current committed native step');
      const forceChoice=await page.evaluate(()=>Array.from(document.querySelector('#native-physics select').options).find(option=>option.value.startsWith('A:'))?.value);
      assert.ok(forceChoice,'actual native force is offered');const displayPosts=(await state()).posts;
      await act('select','#native-physics select',forceChoice);const selectedForce=await page.evaluate(()=>({...document.querySelector('#native-physics > section > div output').dataset}));
      const nativeForce=cancelled.samples.find(sample=>sample.acceptedStep===Number(selectedForce.acceptedStep)).sides[0].quantities.find(q=>q.name===forceChoice.slice(2));
      check(selectedForce.value,nativeForce.value===null?'null':String(nativeForce.value),'selected force retains exact native scalar or null');
      check(selectedForce.frame,nativeForce.frame,'selected force retains native frame');check(selectedForce.point,nativeForce.point??'null','selected force retains semantic point without inferred coordinates');
      check(selectedForce.pointUnavailableReason,nativeForce.pointUnavailableReason,'selected force retains native missing-point reason');
      check(await page.evaluate(()=>document.querySelector('#native-point-status').dataset.sceneHighlight),'unavailable','unresolved native numeric point has no invented scene highlight');
      check((await state()).posts,displayPosts,'chart and force selection never send a native command');
      await page.evaluate(()=>document.querySelector('#native-physics').scrollIntoView());await capture('native-force-interpretation');
      await act('select','#native-generation','1');check(await page.evaluate(()=>document.querySelector('#native-telemetry output').dataset.generation),'1','old generation remains selectable and read only');
      await act('select','#native-generation','3');
      check((await traffic()).filter(row=>row.method==='POST'&&row.route==='/api/v1/runs').length,1,'the entire lifecycle including resets creates exactly one native job');
      await json(out+'/traffic-before-reload.json',await traffic());await page.goto(proxy.ready.url);await until(state,s=>s.connection==='connected'&&s.lifecycle==='cancelled','reload restores cancelled native run');
      check((await state()).posts,0,'reload/reconnect never POSTs');check((await state()).runId,cancelled.job.runId,'reload preserves native run ID');
      check(await page.evaluate(()=>JSON.parse(localStorage.getItem('vector-native-sessions-v1')).records.map(r=>r.generation)),[1,2,3],'reload preserves every confirmed generation reference');
      const restored=await readView('restored');check(restored.samples,cancelled.samples,'reload preserves exact committed native samples');
    }
    for(const viewport of ['desktop-1440','iphone-14'])for(const theme of ['dark','light']){
      await omowright.emulate(page,viewport);await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},await page.resolveSessionId());
      await page.evaluate(()=>scrollTo(0,0));await capture(viewport+'-'+theme+'-top');await page.evaluate(()=>document.querySelector('#native-telemetry').scrollIntoView());await capture(viewport+'-'+theme+'-telemetry');
      await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight));await capture(viewport+'-'+theme+'-end');}
    await omowright.emulate(page,'desktop-1440');await page.cdp.send('Emulation.setDeviceMetricsOverride',{width:720,height:450,deviceScaleFactor:2,mobile:false},await page.resolveSessionId());await page.evaluate(()=>scrollTo(0,0));await capture('desktop-200-percent-reflow');
    check((await state()).errors,[],'actual main has no uncaught browser errors');await json(out+'/traffic-final.json',await traffic());await json(out+'/final-state.json',await state());
    const catalog=await page.evaluate(()=>({formulas:document.querySelectorAll('[data-formula]').length,text:document.querySelector('#native-physics').textContent,pointStatus:document.querySelector('#native-point-status').textContent,
      nativeGeometry:document.body.dataset.nativeGeometry}));
    check(catalog.formulas>0,true,'actual default main mounts published formula catalog');check(catalog.nativeGeometry.length,64,'actual default main retains admitted native geometry identity');await json(out+'/catalog-state.json',catalog);
    const assets=await page.evaluate(()=>nativeQaAssets),descriptor=JSON.parse(admissionBytes.toString('utf8'));
    for(const file of descriptor.files){const observed=assets.findLast(row=>row.pathname==='/assets/native-geometry/'+file.name);
      check(observed?.status,200,'actual main fetched admitted asset '+file.name);check(observed?.sha256,file.sha256,'actual main asset bytes '+file.name);check(observed?.bytes,file.bytes,'actual main asset byte count '+file.name);}
    const observedCatalog=assets.findLast(row=>row.pathname==='/contracts/physics-catalog-v1.json');check(observedCatalog?.sha256,sha(await readFile(root+'/workbench/contracts/physics-catalog-v1.json')),'actual main catalog bytes match accepted source');
    await json(out+'/asset-http.json',assets);
    const inventoryFile=root+'/.omo/ulw-execute/three-qt-complete-physics-platform-20261031/assignments/tasks14-15-source-scope.json';
    const inventoryBytes=await readFile(inventoryFile),inventory=JSON.parse(inventoryBytes.toString('utf8'));
    const observedRows=await page.evaluate(()=>Array.from(document.querySelectorAll('#native-physics [data-qt-row]')).map(row=>({id:row.dataset.qtRow,
      cells:Array.from(row.querySelectorAll('td')).slice(2).map(cell=>({available:cell.dataset.available,text:cell.textContent,
        outputs:Array.from(cell.querySelectorAll('output')).map(output=>({...output.dataset}))}))})));
    await json(out+'/qt-dom-observations.json',observedRows);
    const required=task===14?inventory.rows14:inventory.rows15;
    const criteria=required.map(row=>{const observation=observedRows.find(o=>o.id===row.id);
      return {id:row.id,feature:row.feature,source:row.source,scenario:`task${task} ${selected} actual default main`,
        invocation:`rtk node --test workbench/tests/native-ui-integration.browser.test.mjs (THREE_QA_TASK=${task}, THREE_QA_CASE=${selected})`,
        binaryObservable:observation??{configurationPanelMounted:true,fullQtRowBinding:'pending independent original-row acceptance'},
        artifact:out+'/qt-dom-observations.json',passed:false,
        reason:observation?'Actual row presentation captured; original Qt behavior/source/scene acceptance remains open and is not inferred from mounted text.':'Original row requires its exact host capability/evidence; no row is removed or marked not applicable as done.'};});
    await json(out+'/coverage.json',{task,case:selected,inventory:{path:inventoryFile,sha256:sha(inventoryBytes)},criteria,
      scopedBehaviorAssertions:checks.filter(c=>c.kind==='behavior'&&c.passed).length,fullTaskClosed:false});
    if(task===14&&process.env.TASK14_DISPOSE_MODULE){const disposeScenario=await import(pathToFileURL(process.env.TASK14_DISPOSE_MODULE));await disposeScenario.run({page,state,check,json,out});}
  }catch(error){failure=error;await json(out+'/error.json',{message:error.message,stack:error.stack});if(page){await writeFile(out+'/failure.snapshot.txt',omowrightSafe(await page.snapshot()));await json(out+'/traffic-at-failure.json',await page.evaluate(()=>window.nativeQaTraffic??[]));await writeFile(out+'/failure.png',await page.screenshot({type:'png'}));}}
  finally{
    if(browser){try{const child=browser.browserProcess;await register(child.pid,'browser-before-close');if(page)await page.goto('about:blank',{waitUntil:'commit'});await browser.close();await until(async()=>child.exitCode!==null||child.signalCode!==null,Boolean,'browser exit',15000);browserClosed=true;}catch(error){failure??=error;cleanup.push({label:'browser',error:error.message});}}
    for(const resource of resources){try{cleanup.push(await resource.close());}catch(error){failure??=error;cleanup.push({label:resource.label,error:error.message});}}
    if(owned.length){try{sync('wait-owned-exit',[python,'-X','utf8','-B','-m','tools.three_qa_native_ui','--wait-owned',out+'/owned-processes.json']);sync('owned-cleanup-audit',[python,'-X','utf8','-B','-m','tools.three_qa_native_ui','--cleanup',out+'/owned-processes.json',out+'/owned-cleanup.json']);
      ownedCleanupConfirmed=JSON.parse(await readFile(out+'/owned-cleanup.json','utf8')).confirmed===true;}catch(error){failure??=error;}}
    else ownedCleanupConfirmed=true;
    if(profile&&browserClosed&&ownedCleanupConfirmed){const target=path.resolve(profile);assert.ok(target.startsWith(path.resolve(build)+path.sep));await rm(target,{recursive:true});}
    const after=await inputs();await json(out+'/inputs-after.json',after);checks.push({name:'declared source bytes stable through actual scenario',kind:'binding',observed:after,expected:before,passed:JSON.stringify(after)===JSON.stringify(before)});
    if(JSON.stringify(after)!==JSON.stringify(before))failure??=Error('Candidate source bytes changed during scenario; fresh final binding required');
    const nativeAfter=[];for(const source of nativeSources){const actual=sha(await readFile(source.path));nativeAfter.push({...source,actualSha256:actual});
      const passed=actual===source.sha256;checks.push({name:'native source stable after actual scenario '+source.path,kind:'binding',observed:actual,expected:source.sha256,passed});if(!passed)failure??=Error('Native source closure changed during scenario; fresh integrated build required');}
    await json(out+'/native-binding-after.json',nativeAfter);
    await json(out+'/commands.json',commands);await json(out+'/actions.json',actions);await json(out+'/assertions.json',checks);await json(out+'/images.json',images);await json(out+'/views.json',views);
    await json(out+'/cleanup.json',{confirmed:(!browser||browserClosed)&&ownedCleanupConfirmed&&cleanup.every(r=>r.exitCode===0&&r.portClosed&&r.tokenRemoved),browserClosed,
      profileRemoved:!profile||browserClosed,ownedCleanupConfirmed,resources:cleanup});
    await json(out+'/result.json',{task,case:selected,status:failure?'FAIL':'PASS',totalAssertions:checks.length,behaviorAssertions:checks.filter(c=>c.kind==='behavior').length,screenshotChecks:images.length,runIds:[...new Set(views.map(v=>v.view.job.runId))],store:build+'/store',out,build,
      fullTask14:false,fullTask15:false,scientificStatus:'unvalidated'});await json(path.resolve(evidence,'browser-latest.json'),{out,build,status:failure?'FAIL':'PASS'});
  }
  if(failure)throw failure;
});
function omowrightSafe(value){return JSON.stringify(value,null,2);}
