import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,copyFile,rm} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
import path from 'node:path';
import {root,evidence,sha,json,directory,launch} from './geometry-assets.test.mjs';
import {geometryPrefix} from '../geometry-assets.mjs';

const omowrightLoader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
const browserPath='C:/Program Files/Google/Chrome/Application/chrome.exe';
const closure=['workbench/server.mjs','workbench/geometry-assets.mjs','workbench/src/renderer.ts','workbench/src/scene-tools.ts','workbench/src/geometry-loader.ts','workbench/src/model.ts','workbench/src/records.ts','workbench/contracts/physics-catalog-v1.json','workbench/package.json','workbench/package-lock.json'];
async function until(read,predicate,label){const end=Date.now()+20000;let value;while(Date.now()<end){value=await read();if(predicate(value))return value;await delay(40)}throw Error(label+': '+JSON.stringify(value));}
const harness=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>原生资源同源交付验证</title>
<style>:root{color-scheme:light dark}*{box-sizing:border-box}body{margin:0;background:light-dark(#edf1f4,#101820);color:light-dark(#162b38,#e4edf4);font:16px/1.6 system-ui,sans-serif}main{max-width:1440px;margin:auto;padding:24px}h1{font-size:24px}nav{display:flex;gap:12px;flex-wrap:wrap}button{font:inherit;padding:10px 16px;min-height:44px}button:focus-visible{outline:3px solid #54c3df}#scene{position:relative;height:640px;margin-top:20px;border:1px solid #718899;border-radius:8px;overflow:hidden}#status{display:block;min-height:52px;margin:12px 0}canvas{display:block} @media(max-width:600px){main{padding:16px}#scene{height:420px}h1{font-size:21px}}</style>
<script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js","three/addons/":"/node_modules/three/examples/jsm/"}}</script>
<main><h1>原生资源同源交付验证</h1><p>保留 NATIVE 几何 · 五个组件 · 科学验证未完成</p><nav><button id="load">加载原生车身</button><button id="bad-trust">拒绝错误身份</button><button id="missing">拒绝缺失资源</button></nav><output id="status" role="status">尚未加载资源</output><section id="scene" aria-label="原生几何视口"></section></main>
<script type="module">
import {VehicleScene} from '/dist/renderer.js';import {defaultConfig} from '/dist/model.js';
const scene=new VehicleScene(document.querySelector('#scene'));scene.update(defaultConfig(),null,'compare',[]);
window.qa={scene,events:[],errors:[],bootstrap:null,ready:true};
window.addEventListener('error',e=>qa.errors.push(String(e.error??e.message)));window.addEventListener('unhandledrejection',e=>qa.errors.push(String(e.reason)));
for(const button of document.querySelectorAll('nav button'))button.addEventListener('click',async()=>{const action=button.id;qa.events.push({action,stage:'start'});try{
 if(action==='load'){const response=await fetch('/assets/native-geometry/bootstrap.json',{cache:'no-store',credentials:'same-origin'});if(!response.ok)throw Error('bootstrap HTTP '+response.status);qa.bootstrap=await response.json();
 await scene.loadCanonicalBody({baseUrl:new URL(qa.bootstrap.baseUrl,location.origin).href,trust:qa.bootstrap.trust});
 const mechanism=await fetch(qa.bootstrap.mechanism.url,{cache:'no-store',credentials:'same-origin'});if(!mechanism.ok)throw Error('mechanism HTTP '+mechanism.status);await scene.loadMechanismAssembly(new Uint8Array(await mechanism.arrayBuffer()),qa.bootstrap.mechanism.trust);scene.setInspectionView('perspective');
 }else await scene.loadCanonicalBody({baseUrl:new URL(qa.bootstrap.baseUrl+(action==='missing'?'missing/':''),location.origin).href,trust:action==='bad-trust'?{...qa.bootstrap.trust,packageHash:'0'.repeat(64)}:qa.bootstrap.trust});
 document.querySelector('#status').textContent='已加载原生车身：19002 顶点 / 38000 三角面';qa.events.push({action,stage:'done'});
 }catch(e){document.querySelector('#status').textContent='替换已拒绝，保留已接受车身：'+e.message;qa.events.push({action,stage:'rejected',code:e.code??e.name,message:e.message});}});
document.body.dataset.ready='true';
</script></html>`;

test('real production server and frozen loader render admitted native bytes in an owned browser',{timeout:240000},async()=>{
  assert.ok(process.env.GEOMETRY_ASSET_LAUNCH_CONFIG,'Explicit real native launch-config required; no fallback');
  const config=JSON.parse(await readFile(process.env.GEOMETRY_ASSET_LAUNCH_CONFIG)),descriptor=JSON.parse(await readFile(config.WORKBENCH_GEOMETRY_ADMISSION));
  const out=await directory('production-browser'),build=path.resolve(process.env.GEOMETRY_ASSET_BUILD??path.join(root,'.omo/build/geometry-assets'),path.basename(out)),runtime=path.join(build,'workbench'),profile=path.join(build,'profile');
  await mkdir(path.join(runtime,'dist'),{recursive:true});await mkdir(profile);
  const checks=[],images=[],check=(actual,expected,scenario)=>{checks.push({scenario,actual,expected,passed:JSON.stringify(actual)===JSON.stringify(expected)});assert.deepEqual(actual,expected,scenario)};
  const sourceHashes=()=>Promise.all(closure.map(async file=>({file,sha256:sha(await readFile(path.join(root,file)))})));
  const before=await sourceHashes();await json(path.join(out,'sources-before.json'),before);
  const copied=[];
  for(const relative of ['server.mjs','geometry-assets.mjs','package.json','contracts/physics-catalog-v1.json','node_modules/three/build/three.module.js','node_modules/three/build/three.core.js','node_modules/three/examples/jsm/controls/OrbitControls.js','node_modules/three/examples/jsm/environments/RoomEnvironment.js']){
    const from=path.join(root,'workbench',relative),to=path.join(runtime,relative);await mkdir(path.dirname(to),{recursive:true});await copyFile(from,to);check(sha(await readFile(to)),sha(await readFile(from)),relative+' exact source copy');copied.push({from,to,sha256:sha(await readFile(to))});
  }
  const compiler=path.join(root,'workbench/node_modules/typescript/bin/tsc'),args=[compiler,'--target','ES2022','--module','ES2022','--moduleResolution','bundler','--lib','ES2022,DOM','--strict','--noUncheckedIndexedAccess','--skipLibCheck','--rewriteRelativeImportExtensions','--noEmitOnError','--rootDir',path.join(root,'workbench/src'),'--outDir',path.join(runtime,'dist'),...['renderer','scene-tools','geometry-loader','model','records'].map(name=>path.join(root,'workbench/src',name+'.ts'))];
  const compiled=spawnSync(process.execPath,args,{cwd:root,windowsHide:true,encoding:'utf8'});
  await json(path.join(out,'compile.command.json'),{argv:[process.execPath,...args],cwd:root,status:compiled.status,stdout:compiled.stdout,stderr:compiled.stderr,compilerSha256:sha(await readFile(compiler))});check(compiled.status,0,'frozen direct loader/renderer closure compiles');
  await writeFile(path.join(runtime,'dist/delivery-proof.html'),harness);
  const compiledFiles=[];for(const name of ['renderer','scene-tools','geometry-loader','model','records']){const file=path.join(runtime,'dist',name+'.js');compiledFiles.push({file,sha256:sha(await readFile(file))})}
  await json(path.join(out,'runtime-copy-binding.json'),{productionServerUnmodified:true,copied,compiledFiles,staticRoot:runtime,harnessSha256:sha(Buffer.from(harness))});
  let server,browser,page,snoop,failure;const cleanup={serverClosed:false,browserClosed:false,profileRemoved:false,foreignProcessKills:0};
  try{
    config.WORKBENCH_PROXY_SESSION=path.join(out,'proxy-session.json');server=await launch(out,config,path.join(runtime,'server.mjs'));
    const {loadOmowright}=await import(pathToFileURL(omowrightLoader)),{omowright}=await loadOmowright();
    browser=await omowright.connectPipe({browserPath,browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--user-data-dir='+profile],storageRoot:build,commandTimeoutMs:20000});
    const birth=spawnSync('rtk',['powershell.exe','-NoProfile','-Command',`[Diagnostics.Process]::GetProcessById(${browser.browserProcess.pid}).StartTime.ToUniversalTime().ToString('o')`],{cwd:root,encoding:'utf8',windowsHide:true});
    await json(path.join(out,'browser.command.json'),{pid:browser.browserProcess.pid,birthUtc:birth.stdout.trim(),birthExitCode:birth.status,browserPath,browserSha256:sha(await readFile(browserPath)),profile,serverUrl:server.ready.url,engine:'owned-pipe',harness:'actual byte-identical production server.mjs + compiled frozen loader, no custom HTTP server and no network mocks'});check(birth.status,0,'owned browser actual birth captured');
    page=await browser.newTab(server.ready.url+'/dist/delivery-proof.html');await omowright.emulate(page,'desktop-1440');
    await page.cdp.send('Network.enable',{},await page.resolveSessionId());snoop=omowright.createNetworkSnoop(page,{maxBodyBytes:2000000,maxEntries:100});
    await until(()=>page.evaluate(()=>document.body.dataset.ready),v=>v==='true','harness ready');
    const observe=async name=>writeFile(path.join(out,name+'.snapshot.txt'),omowright.compactSnapshot(await page.snapshot()));
    const capture=async name=>{await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const raw=await page.screenshot({type:'png'});check(raw.subarray(0,8).toString('hex'),'89504e470d0a1a0a',name+' actual PNG');const file=path.join(out,name+'.png');await writeFile(file,raw);images.push({file,sha256:sha(raw),bytes:raw.length,width:raw.readUInt32BE(16),height:raw.readUInt32BE(20)})};
    const action=async name=>{await observe('before-'+name);await page.locator('#'+name).click();return until(()=>page.evaluate(()=>qa.events.at(-1)),v=>v?.action===name&&v.stage!=='start',name+' settled')};
    await capture('empty');check(await page.evaluate(()=>qa.scene.inspectionState().identity),null,'empty renderer has no substitute geometry');
    check((await action('load')).stage,'done','actual same-origin native load');await capture('native-loaded');
    const state=await page.evaluate(()=>qa.scene.inspectionState()),body=await page.evaluate(()=>{const b=qa.scene.inspection('B').body;return {identity:b.identity,vertexCount:b.vertices.length,triangleCount:b.triangles.length,components:b.components.map(c=>c.id),solverReady:b.solverReady,mapEligible:b.mapEligible}});
    check(body.vertexCount,19002,'actual native vertex count');check(body.triangleCount,38000,'actual native triangle count');check(body.components,['closed_body','tyre_FL','tyre_FR','tyre_RL','tyre_RR'],'five actual native components');
    check(body.identity.packageHash,descriptor.trust.packageHash,'native package identity retained');check(body.identity.scientificGeometryHash,descriptor.trust.scientificGeometryHash,'scientific identity retained');check(body.identity.sourceInputSha256,descriptor.trust.sourceInputSha256,'native source identity retained');check(state.A.componentCount,5,'A canonical body installed');check(state.B.componentCount,5,'B canonical body installed');
    await json(path.join(out,'loaded-body.json'),body);await json(path.join(out,'loaded-state.json'),state);
    const exported=await page.evaluate(async()=>{const v=await qa.scene.capturePng();return {png:[...new Uint8Array(await v.png.arrayBuffer())],metadata:v.metadata}});
    await writeFile(path.join(out,'vehicle-canvas.png'),Buffer.from(exported.png));await json(path.join(out,'vehicle-canvas.png.json'),exported.metadata);
    const canvasHash=async()=>sha(Buffer.from(await page.evaluate(async()=>[...new Uint8Array(await(await qa.scene.capturePng()).png.arrayBuffer())]))),stable=await canvasHash();
    for(const name of ['bad-trust','missing']){const result=await action(name);check(result.stage,'rejected',name+' replacement rejected');const after=await page.evaluate(()=>qa.scene.inspectionState());check(after.identity,state.identity,name+' keeps accepted identity');check(after.B,state.B,name+' keeps accepted body');check(await canvasHash(),stable,name+' keeps exact rendered canvas');await capture('rejected-'+name)}
    const catalog=await page.evaluate(async()=>{const r=await fetch('/contracts/physics-catalog-v1.json',{cache:'no-store'});const b=await r.arrayBuffer();return {status:r.status,raw:[...new Uint8Array(b)]}});check(catalog.status,200,'catalog actual browser HTTP200');check(sha(Buffer.from(catalog.raw)),sha(await readFile(path.join(root,'workbench/contracts/physics-catalog-v1.json'))),'catalog browser bytes match frozen source');
    await until(()=>snoop.peek(),entries=>descriptor.files.every(f=>entries.some(e=>e.url.endsWith(geometryPrefix+f.name)&&e.status===200)),'all seven actual browser responses');
    const network=snoop.peek(),networkProof=[];
    for(const f of descriptor.files){const entry=network.find(e=>e.url.endsWith(geometryPrefix+f.name)&&e.status===200);const raw=Buffer.from(entry.body,entry.base64Encoded?'base64':'utf8');check(sha(raw),f.sha256,f.name+' CDP received exact native bytes');check(entry.requestHeaders.Authorization??null,null,f.name+' static fetch needs no bearer');networkProof.push({url:entry.url,status:entry.status,bytes:raw.length,sha256:sha(raw),headers:entry.responseHeaders})}
    await json(path.join(out,'browser-http-bindings.json'),networkProof);await json(path.join(out,'network.json'),network);
    for(const preset of ['desktop-1440','iphone-14'])for(const theme of ['light','dark']){await omowright.emulate(page,preset);await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},await page.resolveSessionId());await page.evaluate(()=>scrollTo(0,0));await capture(preset+'-'+theme);check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,preset+' '+theme+' no horizontal overflow')}
    check(await page.evaluate(()=>qa.errors),[],'no uncaught browser errors');await observe('final');await page.evaluate(()=>qa.scene.dispose());check(await page.evaluate(()=>document.querySelectorAll('canvas').length),0,'WebGL canvas disposed');
  }catch(error){failure=error;await json(path.join(out,'error.json'),{message:error.message,stack:error.stack});if(page)await writeFile(path.join(out,'failure.png'),await page.screenshot({type:'png'}));}
  finally{
    if(snoop)snoop.dispose();
    if(browser){const child=browser.browserProcess;await browser.close();await until(async()=>child.exitCode!==null||child.signalCode!==null,Boolean,'owned browser exited');cleanup.browserClosed=true;}
    if(server){await server.close();cleanup.serverClosed=true;}
    if(cleanup.browserClosed){const relative=path.relative(build,path.resolve(profile));assert.ok(relative&&!relative.startsWith('..')&&!path.isAbsolute(relative));await rm(profile,{recursive:true});cleanup.profileRemoved=true;}
    const after=await sourceHashes();await json(path.join(out,'sources-after.json'),after);check(after,before,'direct production/frozen loader closure unchanged');
    await json(path.join(out,'assertions.json'),checks);await json(path.join(out,'images.json'),images);await json(path.join(out,'browser-cleanup.json'),cleanup);
    const result={status:failure?'FAIL':'PASS',out,build,assertions:checks.length,images:images.length,fullTask16:false,scientificValidation:'unvalidated',productMainUIOwnedByParent:true};await json(path.join(out,'result.json'),result);await json(path.join(evidence,'browser-latest.json'),result);
  }
  if(failure)throw failure;
});
