import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {readFile,writeFile,mkdir,rm} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {createHash,randomUUID} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
import path from 'node:path';

const root=process.env.TASK16_ROOT,assets=process.env.TASK16_ASSETS,outRoot=process.env.TASK16_EVIDENCE,buildRoot=process.env.TASK16_BUILD;
assert.ok(root&&assets&&outRoot&&buildRoot,'Explicit registered task16 paths required');
const sha=raw=>createHash('sha256').update(raw).digest('hex'),json=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');
const loader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
const browserPath='C:/Program Files/Google/Chrome/Application/chrome.exe';
const sources=['workbench/src/geometry-loader.ts','workbench/src/scene-tools.ts','workbench/src/renderer.ts','workbench/src/model.ts',
  'workbench/tests/geometry-loader.test.ts','workbench/tests/geometry-loader.integration.ts','workbench/tests/geometry-loader.browser.test.mjs','workbench/package-lock.json',
  'include/vehicle/studio_geometry.hpp','src/studio_geometry.cpp','include/vehicle/studio_model.hpp','include/vehicle/studio_assembly.hpp','src/studio_assembly.cpp'];
async function until(read,predicate,label,timeout=20000){const end=Date.now()+timeout;let value;while(Date.now()<end){value=await read();if(predicate(value))return value;await delay(40);}throw Error(label+': '+JSON.stringify(value));}

async function negativePackages(native,trust){
  const result={};
  for(const kind of ['unknown','nan-transform']){
    const bytes=new Map([...native].map(([k,v])=>[k,Buffer.from(v)])),pack=JSON.parse(bytes.get('package.canonical.json')),assembly=JSON.parse(bytes.get('assembly.canonical.json'));
    if(kind==='unknown')assembly.components[0].id='engine-unavailable';else assembly.components[1].translationM[0]='000000000000f87f';
    bytes.set('assembly.canonical.json',Buffer.from(JSON.stringify(assembly)));
    const scientific=JSON.parse(bytes.get('scientific.canonical.json'));scientific.assemblyHash=sha(Buffer.concat([Buffer.from('studio-assembly-1\0'),bytes.get('assembly.canonical.json')]));
    bytes.set('scientific.canonical.json',Buffer.from(JSON.stringify(scientific)));pack.manifest.assemblyHash=scientific.assemblyHash;
    pack.manifest.scientificGeometryHash=sha(Buffer.concat([Buffer.from('studio-scientific-1\0'),bytes.get('scientific.canonical.json')]));
    for(const f of pack.files){f.sha256=sha(bytes.get(f.path));f.byteLength=bytes.get(f.path).length;}
    bytes.set('package.canonical.json',Buffer.from(JSON.stringify(pack)));
    result[kind]={bytes,trust:{...trust,scientificGeometryHash:pack.manifest.scientificGeometryHash,packageHash:sha(Buffer.concat([Buffer.from('studio-package-1\0'),bytes.get('package.canonical.json')]))}};
  }return result;
}
const harness=info=>`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>同源车身观察工具核验</title>
<style>:root{color-scheme:dark light}*{box-sizing:border-box}body{margin:0;background:#0c1622;color:#d6e3ed;font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}main{padding:16px}h1{font-size:24px;margin:0 0 12px}.controls{display:flex;flex-wrap:wrap;gap:12px;margin-bottom:12px}button,select{font:inherit;min-height:44px;padding:8px 12px;color:inherit;background:#16232c;border:1px solid #536473;border-radius:5px}button:focus-visible,select:focus-visible{outline:3px solid #e4c369;outline-offset:3px}button:disabled{opacity:.6}output{display:block;overflow-wrap:anywhere;min-height:28px}#scene{width:100%;height:64vh;min-height:360px}#peer{height:260px;margin-top:16px}@media(prefers-color-scheme:light){body{background:#f4f6f8;color:#172431}button,select{background:#fff;border-color:#6e8093}}@media(max-width:600px){body{font-size:17px}main{padding:12px}h1{font-size:22px}#scene{height:58vh;min-height:320px}.controls{gap:8px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto}}</style>
<main><h1>同源车身观察工具核验</h1><div class="controls"><label>数据包 <select id="package">${['native','bad-hash','unknown','nan-transform','missing','slow'].map(k=>'<option>'+k+'</option>').join('')}</select></label>
<label>视角 <select id="view">${['front','rear','left','right','top','perspective'].map(k=>'<option>'+k+'</option>').join('')}</select></label>${[['load','加载原生车身'],['visibility','切换右后轮'],['structure','切换结构网格'],['section','切换剖切'],['explode','切换爆炸'],['hotspots','切换热点'],['measure','测量轴距'],['flow','显示功率流'],['forces','原生力作用点'],['camera','应用视角'],['sync','同步相机'],['export','导出 PNG 元数据']].map(([id,label])=>'<button data-action="'+id+'">'+label+'</button>').join('')}</div><output id="status" role="status">待加载</output><div id="scene"></div><details><summary>相机同步核验视图</summary><div id="peer"></div></details></main>
<script type="importmap">{"imports":{"three":"/vendor/build/three.module.js","three/addons/":"/vendor/examples/jsm/"}}</script><script type="module">
import {VehicleScene} from '${info.baseline?'/baseline/renderer-before.js':'/dist/renderer.js'}';import {defaultConfig} from '/dist/model.js';
const info=${JSON.stringify(info)},scene=new VehicleScene(document.querySelector('#scene')),peer=new VehicleScene(document.querySelector('#peer')),config=defaultConfig();
scene.update(config,null,'compare',[]);peer.update(config,null,'compare',[]);
const errors=[],events=[],status=document.querySelector('#status');const toggles={};
window.qa={scene,peer,config,errors,events,picks:[],measurement:null,lastExport:null,ready:true};
document.querySelector('#scene').addEventListener('click',e=>{if(e.target.tagName==='CANVAS'){try{qa.picks.push(scene.pickBody('B',[e.clientX,e.clientY]));}catch(error){errors.push(error.message);}}});
window.addEventListener('error',e=>errors.push(String(e.error??e.message)));window.addEventListener('unhandledrejection',e=>errors.push(String(e.reason)));
for(const button of document.querySelectorAll('[data-action]'))button.addEventListener('click',async()=>{
 const action=button.dataset.action;events.push({action,stage:'start'});try{
  if(action==='load'){const name=document.querySelector('#package').value;await scene.loadCanonicalBody({baseUrl:location.origin+'/'+name+'/',trust:info.trusts[name]??info.trusts.native});
    await scene.loadMechanismAssembly(new Uint8Array(await(await fetch('/mechanism')).arrayBuffer()),info.mechanismTrust);}
  else if(action==='sync'){if(!peer.inspectionState().identity)await peer.loadCanonicalBody({baseUrl:location.origin+'/native/',trust:info.trusts.native});peer.syncCameraFrom(scene);}
  else if(action==='camera')scene.setInspectionView(document.querySelector('#view').value);
  else if(action==='forces')scene.setNativeForces('B',[info.nativeForce]);
  else if(action==='export'){const value=await scene.capturePng();qa.lastExport={png:[...new Uint8Array(await value.png.arrayBuffer())],metadata:value.metadata};}
  else{const t=scene.inspection('B');toggles[action]=!toggles[action];button.setAttribute('aria-pressed',String(toggles[action]));
   if(action==='visibility')t.setVisibility('tyre_RR',!toggles[action]);
   if(action==='structure')t.setStructure(toggles[action]);
   if(action==='section')t.setSection(toggles[action]?{axis:1,offsetM:.031,retainPositive:true}:null);
   if(action==='explode')t.setExplode(toggles[action]?1:0);
   if(action==='hotspots')t.setHotspots(toggles[action]);
   if(action==='measure')qa.measurement=t.measure({componentId:'tyre_FL',localM:[0,0,0]},{componentId:'tyre_RL',localM:[0,0,0]});
   if(action==='flow')t.setPowerFlow(toggles[action]?[{from:{componentId:'tyre_FL',localM:[0,0,0]},to:{componentId:'tyre_RL',localM:[0,0,0]},watts:info.nativePower.watts,sourceIdentity:info.nativePower.sourceIdentity}]:[]);
  }status.textContent=action==='measure'?'原始几何距离 '+qa.measurement.distanceM+' m':action==='forces'?'原生力作用点缺失：'+info.nativeForce.reason:action==='flow'?'原生功率 '+info.nativePower.watts+' W（位置仅为显示示意）':'已完成 '+button.textContent;events.push({action,stage:'done'});
 }catch(e){status.textContent='操作失败：'+e.message;events.push({action,stage:'rejected',code:e.code??e.name,message:e.message});}
});document.body.dataset.ready='true';</script></html>`;

test('canonical renderer/tools real browser happy and failure scenarios',{timeout:240000},async()=>{
  const baseline=process.env.TASK16_BASELINE==='1',out=path.join(outRoot,(baseline?'baseline-red-':'browser-')+randomUUID().slice(0,8)),build=path.join(buildRoot,path.basename(out));
  await mkdir(out);await mkdir(build);const profile=path.join(build,'profile');await mkdir(profile);
  const checks=[],actions=[],images=[],bindings=[],cleanup={browserClosed:false,profileRemoved:false,serverClosed:false},inputs=[];
  const check=(observed,expected,label)=>{const passed=JSON.stringify(observed)===JSON.stringify(expected);checks.push({scenario:label,observed,expected,passed});assert.deepEqual(observed,expected,label);};
  const hashInputs=()=>Promise.all(sources.map(async file=>({path:file,sha256:sha(await readFile(path.join(root,file)))})));
  const before=await hashInputs();await json(out+'/sources-before.json',before);
  let browser,page,server,failure;
  try{
    const manifest=JSON.parse(await readFile(path.join(assets,'manifest.json'))),trust={packageHash:manifest.packageHash,scientificGeometryHash:manifest.scientificGeometryHash,sourceInputSha256:manifest.source.inputSha256};
    const native=new Map();for(const name of ['package.canonical.json','appearance.canonical.json','assembly.canonical.json','scientific.canonical.json','vertices.f64le','triangles.u32le']){const raw=await readFile(path.join(assets,name));native.set(name,raw);inputs.push({path:path.join(assets,name),sha256:sha(raw),bytes:raw.length});}
    const negatives=await negativePackages(native,trust),trusts={native:trust,...Object.fromEntries(Object.entries(negatives).map(([k,v])=>[k,v.trust]))};
    const mechanism=await readFile(path.join(assets,'assembly-manifest.json')),mechanismTrust={manifestSha256:sha(mechanism),sourceInputSha256:JSON.parse(mechanism).sourceInputSha256};
    const forceFixture=JSON.parse(await readFile(path.join(assets,'native-force.json')));assert.equal(forceFixture.nativeQuantity.point,null);
    // Read a real accepted native snapshot for the flow annotation; no fixture power is invented.
    const powerPath=process.env.TASK16_NATIVE_POWER;assert.ok(powerPath,'Actual native power snapshot receipt required');
    const power=JSON.parse(await readFile(powerPath));assert.equal(typeof power.watts,'number');assert.ok(Number.isFinite(power.watts)&&power.sourceIdentity);
    inputs.push({path:powerPath,sha256:sha(await readFile(powerPath))});
    server=createServer(async(req,res)=>{try{
      const url=new URL(req.url,'http://127.0.0.1'),parts=url.pathname.split('/').filter(Boolean);let raw,type='application/octet-stream';
      if(url.pathname==='/'){raw=Buffer.from(harness({baseline,trusts,nativePower:power,mechanismTrust,nativeForce:forceFixture.force}));type='text/html; charset=utf-8';}
      else if(url.pathname==='/mechanism'){raw=mechanism;type='application/json';}
      else if(['native','bad-hash','unknown','nan-transform','missing','slow'].includes(parts[0])){
        const [kind,name]=parts;if(kind==='slow'&&name==='package.canonical.json')await delay(150);
        if(kind==='missing'&&name==='triangles.u32le'){res.writeHead(404);res.end('missing');return;}
        raw=(negatives[kind]?.bytes??native).get(name);if(kind==='bad-hash'&&name==='vertices.f64le'){raw=Buffer.from(raw);raw[8]^=1;}
      }else if(parts[0]==='dist'||parts[0]==='baseline'){const base=parts[0]==='dist'?path.join(buildRoot,'dist'):path.join(buildRoot,'baseline-dist');const name=parts.slice(1).join('/');if(!/^[a-z-]+\.js$/.test(name))throw Error('invalid module route');raw=await readFile(path.join(base,name));type='text/javascript';}
      else if(parts[0]==='vendor'){const vendor=path.resolve(root,'workbench/node_modules/three'),target=path.resolve(vendor,...parts.slice(1));if(!target.startsWith(vendor+path.sep))throw Error('outside vendor');raw=await readFile(target);type='text/javascript';}
      if(!raw){res.writeHead(404);res.end('absent');return;}bindings.push({route:url.pathname,bytes:raw.length,sha256:sha(raw)});res.writeHead(200,{'Content-Type':type,'Cache-Control':'no-store'});res.end(raw);
    }catch(e){res.writeHead(500);res.end(e.message);}});
    await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));const address=server.address(),url='http://127.0.0.1:'+address.port;
    const {loadOmowright}=await import(pathToFileURL(loader));const {omowright}=await loadOmowright();
    browser=await omowright.connectPipe({browserPath,browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--user-data-dir='+profile],storageRoot:build,commandTimeoutMs:20000});
    const inventory=spawnSync('rtk',['powershell.exe','-NoProfile','-Command',`Get-CimInstance Win32_Process -Filter "ProcessId = ${browser.browserProcess.pid}" | Select-Object ProcessId,ParentProcessId,CreationDate,ExecutablePath,CommandLine | ConvertTo-Json -Depth 4`],{cwd:root,encoding:'utf8',windowsHide:true});
    await json(out+'/owned-resources.json',{nodePid:process.pid,server:{host:'127.0.0.1',port:address.port},browserPid:browser.browserProcess.pid,profile,browser:{path:browserPath,sha256:sha(await readFile(browserPath))},inventory:{exitCode:inventory.status,stdout:inventory.stdout,stderr:inventory.stderr}});assert.equal(inventory.status,0);
    page=await browser.newTab(url);await omowright.emulate(page,'desktop-1440');await until(()=>page.evaluate(()=>document.body.dataset.ready),v=>v==='true','harness ready');
    const snapshot=async label=>{const tree=omowright.compactSnapshot(await page.snapshot());actions.push({action:'observe',label,tree});await writeFile(out+'/'+label+'.snapshot.txt',tree);};
    const act=async(action,value)=>{await snapshot('observe-'+actions.length);const selector=action==='package'?'#package':'[data-action="'+action+'"]';assert.ok(await page.locator(selector).boundingBox());
      actions.push({action,selector,value});if(action==='package')return page.locator(selector).selectOption(value);
      const before=await page.evaluate(()=>qa.events.length);await page.locator(selector).click();return until(()=>page.evaluate(()=>qa.events.at(-1)),v=>v&&v.stage!=='start'&&(page?true:false)&&v.action===action,'settled '+action);};
    const capture=async name=>{await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const raw=await page.screenshot({type:'png'});check(raw.subarray(0,8).toString('hex'),'89504e470d0a1a0a',name+' PNG signature');
      const file=out+'/'+name+'.png';await writeFile(file,raw);images.push({path:file,sha256:sha(raw),bytes:raw.length,width:raw.readUInt32BE(16),height:raw.readUInt32BE(20)});};
    await capture('empty');check(await page.evaluate(()=>qa.scene.inspectionState?.().geometryHash??null),null,'empty has no canonical geometry');
    const loaded=await act('load');check(loaded.stage,'done','actual native body loads');
    let state=await page.evaluate(()=>qa.scene.inspectionState());check(state.geometryHash,trust.scientificGeometryHash,'native identity loaded');check(state.A.componentCount,5,'A native components');check(state.B.componentCount,5,'B native components');await capture('native-body');
    check(await page.evaluate(()=>getComputedStyle(document.querySelector('#scene output')).display),'none','loaded asset notice is hidden under inherited output styles');
    // Coordinate-adapter check only: a disclosed display pose, not fabricated native motion.
    const poseCheck=await page.evaluate(()=>{qa.scene.update({...qa.config,grade:.1},null,'compare',[]);qa.scene.setBodyPose('B',{positionM:[0,-2.2,0],quaternionWxyz:[1,0,0,0]});
      const before=qa.scene.inspectionState().poses.B;let rejected=false;try{qa.scene.setBodyPose('B',{positionM:[NaN,0,0],quaternionWxyz:[1,0,0,0]});}catch(e){rejected=e.code==='Transform';}
      const after=qa.scene.inspectionState().poses.B;qa.scene.update(qa.config,null,'compare',[]);return {before,after,rejected};});
    const expectedPose=[1,0,0,0,0,1,0,0,0,0,1,0,0,-2.2,0,1];
    check(Math.max(...expectedPose.map((n,i)=>Math.abs(n-poseCheck.before[i])))<1e-12,true,'body-to-world pose is independent of road display parent');
    check(poseCheck.rejected,true,'NaN world pose rejects');check(poseCheck.after,poseCheck.before,'NaN world pose retains last valid transform');await json(out+'/world-pose-adapter.json',poseCheck);
    const canvasHash=async()=>sha(Buffer.from(await page.evaluate(async()=>[...new Uint8Array(await(await qa.scene.capturePng()).png.arrayBuffer())])));
    const configBefore=await page.evaluate(()=>JSON.stringify(qa.config));
    for(const tool of ['visibility','structure','section','explode','hotspots','measure','flow']){const previous=tool==='flow'?await canvasHash():null;check((await act(tool)).stage,'done',tool+' interaction');await capture(tool);
      if(tool==='flow'){const next=await canvasHash();check(next!==previous,true,'native power-flow glyph changes actual rendered pixels');await json(out+'/power-flow-render.json',{watts:power.watts,sourceIdentity:power.sourceIdentity,beforeSha256:previous,afterSha256:next});}}
    // Given rendered component hotspots. When clicked through the real pointer surface.
    const hotspot=await page.evaluate(()=>qa.scene.screenHotspots('B').find(h=>h.id==='tyre_FL'));
    await snapshot('before-hotspot-pointer');await page.mouse.click(hotspot.screen[0],hotspot.screen[1]);
    check(await page.evaluate(()=>qa.picks.at(-1)),hotspot.anchor,'actual hotspot pointer resolves original component anchor');
    state=await page.evaluate(()=>qa.scene.inspectionState());check(state.B.components.find(c=>c.id==='tyre_RR').visible,false,'actual component visibility');check(state.B.explosion,1,'actual explode');
    check(await page.evaluate(()=>qa.measurement.distanceM),2.8,'Qt original measurement');check(await page.evaluate(()=>JSON.stringify(qa.config)),configBefore,'display leaves config unchanged');check(state.geometryHash,trust.scientificGeometryHash,'display leaves scientific hash unchanged');
    const segments=await page.evaluate(()=>qa.scene.inspection('B').sectionSegments());check(segments.length>0,true,'real mesh cross section');check(segments.every(s=>s.every(p=>Math.abs(p[1]-.031)<1e-12)),true,'section world plane');await json(out+'/section-segments.json',segments);
    for(const tool of ['visibility','structure','section','explode','hotspots','flow'])await act(tool);
    check((await act('forces')).stage,'done','native force hook accepts actual unavailable-point entry');
    const forceState=await page.evaluate(()=>qa.scene.inspection('B').state());check(forceState.nativeForces,[forceFixture.force],'native force reason/source retained');check(forceState.nativeForceDisplay,[],'native null point creates no invented glyph');await capture('native-force-unavailable');
    for(const view of ['front','rear','left','right','top','perspective']){await snapshot('before-camera-'+view);await page.locator('#view').selectOption(view);check((await act('camera')).stage,'done',view+' camera');await capture('camera-'+view);}
    await snapshot('before-camera-gesture');const canvasRect=await page.locator('#scene canvas').boundingBox(),cameraBefore=await page.evaluate(()=>qa.scene.cameraState());
    await page.mouse.move(canvasRect.x+canvasRect.width*.5,canvasRect.y+canvasRect.height*.5);await page.mouse.down();await page.mouse.move(canvasRect.x+canvasRect.width*.6,canvasRect.y+canvasRect.height*.55,{steps:8});await page.mouse.up();
    await until(()=>page.evaluate(()=>qa.scene.cameraState()),s=>JSON.stringify(s)!==JSON.stringify(cameraBefore),'OrbitControls gesture changes camera');await capture('camera-drag');
    await act('camera');await page.locator('summary').click();await act('sync');
    const cameras=await page.evaluate(()=>({a:qa.scene.cameraState(),b:qa.peer.cameraState()}));
    const cameraError=Math.max(...['positionM','targetM','up'].flatMap(key=>cameras.a[key].map((n,i)=>Math.abs(n-cameras.b[key][i]))));
    await json(out+'/camera-sync.json',{cameras,maxErrorM:cameraError,tolerance:1e-12});check(cameraError<1e-12,true,'camera synchronization after gesture');
    await act('export');const exported=await page.evaluate(()=>qa.lastExport),png=Buffer.from(exported.png);check(png.subarray(0,8).toString('hex'),'89504e470d0a1a0a','canvas export PNG');
    check(exported.metadata.identity.sourceInputSha256,trust.sourceInputSha256,'PNG source identity');check(exported.metadata.geometryHash,trust.scientificGeometryHash,'PNG geometry identity');check(exported.metadata.poses.B.length,16,'PNG body pose');
    check(exported.metadata.mechanismAssembly.sourceInputSha256,mechanismTrust.sourceInputSha256,'PNG native mechanism source identity');
    await writeFile(out+'/viewport-export.png',png);await json(out+'/viewport-export.png.json',exported.metadata);
    const stable=await page.evaluate(()=>qa.scene.inspectionState());
    const beforeFailureCanvas=await canvasHash();
    for(const kind of ['bad-hash','unknown','nan-transform','missing']){await act('package',kind);const result=await act('load');check(result.stage,'rejected',kind+' load rejected');
      const after=await page.evaluate(()=>qa.scene.inspectionState());check(after.identity,stable.identity,kind+' retains last identity');check(after.B,stable.B,kind+' retains last geometry/tools');check(await canvasHash(),beforeFailureCanvas,kind+' retains exact rendered canvas');await capture('rejected-'+kind);}
    await act('package','native');await page.cdp.send('Network.enable',{},await page.resolveSessionId());
    await page.cdp.send('Network.emulateNetworkConditions',{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0},await page.resolveSessionId());
    check((await act('load')).stage,'rejected','actual browser offline rejects');check((await page.evaluate(()=>qa.scene.inspectionState())).B,stable.B,'offline retains scene');check(await canvasHash(),beforeFailureCanvas,'offline retains exact rendered canvas');await capture('rejected-offline');
    await page.cdp.send('Network.emulateNetworkConditions',{offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1},await page.resolveSessionId());
    for(const preset of ['desktop-1440','desktop-1920','iphone-14'])for(const theme of ['light','dark']){
      await omowright.emulate(page,preset==='desktop-1920'?{...omowright.DEVICE_PRESETS['desktop-1440'],width:1920,height:1080}:preset);await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme},{name:'prefers-reduced-motion',value:'reduce'}]},await page.resolveSessionId());
      await page.evaluate(()=>scrollTo(0,0));await capture(preset+'-'+theme);check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,preset+' '+theme+' no overflow');
    }
    check(await page.evaluate(()=>qa.errors),[],'no uncaught browser errors');await json(out+'/final-state.json',await page.evaluate(()=>qa.scene.inspectionState()));
    await page.evaluate(()=>{qa.scene.dispose();qa.peer.dispose();});check(await page.evaluate(()=>document.querySelectorAll('canvas').length),0,'scene cleanup removes WebGL canvases');
  }catch(e){failure=e;await json(out+'/error.json',{message:e.message,stack:e.stack});if(page)await writeFile(out+'/failure.png',await page.screenshot({type:'png'}));}
  finally{
    if(browser){const child=browser.browserProcess;await browser.close();await until(async()=>child.exitCode!==null||child.signalCode!==null,Boolean,'owned browser exit');cleanup.browserClosed=true;}
    if(server){await new Promise((resolve,reject)=>server.close(e=>e?reject(e):resolve()));cleanup.serverClosed=true;}
    if(cleanup.browserClosed){const target=path.resolve(profile),owner=path.resolve(build);assert.ok(target.startsWith(owner+path.sep));await rm(target,{recursive:true});cleanup.profileRemoved=true;}
    const after=await hashInputs();check(after,before,'direct source closure unchanged during scenario');
    await json(out+'/sources-after.json',after);await json(out+'/assertions.json',checks);await json(out+'/actions.json',actions);await json(out+'/images.json',images);await json(out+'/served-bindings.json',bindings);await json(out+'/inputs.json',inputs);await json(out+'/cleanup.json',cleanup);
    await json(out+'/result.json',{status:failure?'FAIL':'PASS',baseline,out,build,assertions:checks.length,images:images.length,fullTask16:false,scientificStatus:'unvalidated'});
    await json(outRoot+'/'+(baseline?'baseline-latest.json':'browser-latest.json'),{status:failure?'FAIL':'PASS',out});
  }
  if(failure)throw failure;
});
