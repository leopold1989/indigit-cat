import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,copyFile,cp,rm} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {createHash,randomUUID} from 'node:crypto';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import path from 'node:path';
import {launch} from './geometry-assets.test.mjs';
const root=fileURLToPath(new URL('../../',import.meta.url));
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const json=(p,v)=>writeFile(p,JSON.stringify(v,null,2));
const own=path.join(root,'.omo/evidence/three-qt-full/resume-20261101T051725Z/task-16-ui-bridge');
const build=path.join(root,'.omo/build/resume-20261101T051725Z/task-16-ui-bridge');
export async function runMainProof(){
  assert.ok(process.env.TASK16_UI_LAUNCH_CONFIG,'Explicit approved publication launch config required');
  const config=JSON.parse(await readFile(process.env.TASK16_UI_LAUNCH_CONFIG));
  const descriptor=JSON.parse(await readFile(config.WORKBENCH_DISPLAY_ADMISSION));
  assert.equal(descriptor.producer.sourceInputSha256,'197cedf9b505452ea7e5b13e8b0a458644c3d094dd224fc04481196d8a503425');
  assert.equal(sha(await readFile(path.join(descriptor.assetRoot,'SEAL.json'))),'85a5001461a9cfac9d355de1bb06c45408134497afbef71d6f731cb6d3a2f041');
  for(const [id,manifestHash,assetHash] of [['A','8d8f51eccae0027a8f31db043874a3c73b973c86236103499fddfb82d40b46bd','9ad0ee5ef697974c9273962d97a67591b05b5b406c1b26c8074ac0cc19c46a72'],['B','aec3d8c17fcecfd1d9bd86f68c228eea7c10a31c704dd2c0cd208a687e208844','82434ad52953a0b49aa1e900feae899941f5a052a93d9bdfe8e7346b52cd99d4']]){assert.equal(sha(await readFile(path.join(descriptor.assetRoot,'payload-'+id,'display.json'))),manifestHash);assert.equal(descriptor[id].manifestSha256,manifestHash);assert.equal(descriptor[id].displayAssetHash,assetHash);assert.equal(sha(await readFile(path.join(descriptor.assetRoot,'payload-'+id,'display.bin'))),'7315375f34f4f6cb31d2c8daca260a6bedf6bc55f474b60af5437eef6c39915d');}
  const run='main-'+randomUUID(),out=path.join(own,run),runtime=path.join(build,run,'workbench'),profile=path.join(build,run,'profile');
  await mkdir(out,{recursive:true});await mkdir(runtime,{recursive:true});await mkdir(profile);
  const copies=[];
  for(const name of ['server.mjs','geometry-assets.mjs','native-display-assets.mjs','index.html','style.css','contracts/physics-catalog-v1.json']){
    const source=path.join(root,'workbench',name),target=path.join(runtime,name);await mkdir(path.dirname(target),{recursive:true});await copyFile(source,target);copies.push({name,sha256:sha(await readFile(source)),copiedSha256:sha(await readFile(target))});
  }
  for(const name of ['build','examples/jsm'])await cp(path.join(root,'workbench/node_modules/three',name),path.join(runtime,'node_modules/three',name),{recursive:true});
  const argv=['node',path.join(root,'workbench/node_modules/typescript/bin/tsc'),'-p',path.join(root,'workbench/tsconfig.json'),'--outDir',path.join(runtime,'dist')];
  const compiled=spawnSync('rtk',argv,{cwd:root,windowsHide:true,encoding:'utf8'});
  await json(path.join(out,'compile.command.json'),{argv:['rtk',...argv],cwd:root,exitCode:compiled.status,stdout:compiled.stdout,stderr:compiled.stderr});assert.equal(compiled.status,0,compiled.stdout+compiled.stderr);
  const sources={};for(const name of ['main.ts','ui/native-scene-panel.ts','renderer.ts','scene-tools.ts','display-loader.ts','native-display.ts','geometry-loader.ts'])sources[name]=sha(await readFile(path.join(root,'workbench/src',name)));
  await json(path.join(out,'candidate.json'),{sources,copies,compiledMain:sha(await readFile(path.join(runtime,'dist/main.js'))),sourceInputSha256:descriptor.producer.sourceInputSha256,actualUI:true,entry:'/',noSurrogate:true});
  let server,browser,page,failure;const observations=[],screenshots=[],cleanup={foreignKills:0};
  const check=(name,observed,expected)=>{observations.push({name,observed,expected,passed:JSON.stringify(observed)===JSON.stringify(expected)});assert.deepEqual(observed,expected,name);};
  try{
    server=await launch(out,{...config,WORKBENCH_PROXY_SESSION:path.join(out,'session.json')},path.join(runtime,'server.mjs'));
    const loader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
    const {loadOmowright}=await import(pathToFileURL(loader)),{omowright}=await loadOmowright();
    const browserPath='C:/Program Files/Google/Chrome/Application/chrome.exe';
    browser=await omowright.connectPipe({browserPath,browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--user-data-dir='+profile],storageRoot:path.dirname(profile),commandTimeoutMs:30000});
    const birth=spawnSync('rtk',['powershell.exe','-NoProfile','-Command','[Diagnostics.Process]::GetProcessById('+browser.browserProcess.pid+').StartTime.ToUniversalTime().ToString(\'o\')'],{cwd:root,windowsHide:true,encoding:'utf8'});
    await json(path.join(out,'browser.command.json'),{pid:browser.browserProcess.pid,birthUtc:birth.stdout.trim(),birthExitCode:birth.status,binary:browserPath,binarySha256:sha(await readFile(browserPath)),profile,server:server.ready.url});assert.equal(birth.status,0);
    page=await browser.newTab(server.ready.url+'/');await omowright.emulate(page,'desktop-1440');
    const wait=async(expression)=>{const end=Date.now()+25000;while(!await page.evaluate(expression)){if(Date.now()>end)throw Error('main readiness deadline: '+expression);await delay(75);}};
    await wait(()=>document.querySelector('#native-scene-panel')?.dataset.displayReady==='true');
    const state=()=>page.evaluate(()=>JSON.parse(document.querySelector('#native-display-metadata').textContent));
    const snapshot=async(name)=>{await writeFile(path.join(out,name+'.snapshot.txt'),omowright.compactSnapshot(await page.snapshot()));};
    const shot=async(name)=>{const raw=await page.screenshot({type:'png'});assert.equal(raw.subarray(0,8).toString('hex'),'89504e470d0a1a0a');await writeFile(path.join(out,name+'.png'),raw);screenshots.push({path:name+'.png',bytes:raw.length,sha256:sha(raw)});};
    const click=async(selector)=>{await snapshot('before-action');await page.evaluate(s=>document.querySelector(s)?.scrollIntoView({block:'center'}),selector);await page.locator(selector).click();};
    const change=async(selector,value)=>{await snapshot('before-action');await page.evaluate(({selector,value})=>{const e=document.querySelector(selector);e.value=value;e.dispatchEvent(new Event('change',{bubbles:true}));},{selector,value});};
    const initial=await state();await json(path.join(out,'default-state.json'),initial);
    check('default-shipping-client',await page.evaluate(()=>document.body.dataset.clientIdentity),'native-persistent');
    check('new-publication-source',initial.A.nativeDisplay.identity.sourceInputSha256,descriptor.producer.sourceInputSha256);
    check('A-B-scientific-identity',initial.A.identity,initial.B.identity);
    check('A-B-display-geometry',initial.A.nativeDisplay.identity.displayGeometryHash,initial.B.nativeDisplay.identity.displayGeometryHash);
    check('all-eight-native-groups',initial.A.nativeDisplay.groups.length,8);
    check('default-internals-hidden',initial.A.nativeDisplay.groups.filter(g=>['engine','drivetrain','suspension'].includes(g.id)).every(g=>!g.ownerVisible),true);
    check('merged-cabin-body-owner',initial.A.nativeDisplay.groups.find(g=>g.id==='cabin').owner,'body');
    check('native-force-mode',initial.forceMode,{A:'native',B:'native'});
    check('A-comparison-lane-metres',initial.poses.A.slice(12,15),[0,2.2,0]);check('B-comparison-lane-metres',initial.poses.B.slice(12,15),[0,-2.2,0]);
    check('no-guessed-force-glyphs',initial.A.nativeForceDisplay.length,0);
    const scientific=JSON.stringify({identity:initial.identity,A:initial.A.identity,B:initial.B.identity});
    const runState=await page.evaluate(()=>({runId:document.body.dataset.runId,generation:document.body.dataset.generation,step:document.body.dataset.committedStep,storage:JSON.stringify(localStorage)}));
    for(const theme of ['dark','light']){await omowright.emulate(page,{width:1440,height:1000,deviceScaleFactor:1,mobile:false,hasTouch:false});await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme}]},await page.resolveSessionId());await page.evaluate(()=>document.querySelector('.scene-wrap').scrollIntoView({block:'center'}));await shot('default-1440-'+theme);await page.evaluate(()=>document.querySelector('#native-scene-panel').scrollIntoView());await shot('controls-1440-'+theme);}
    for(const id of ['engine','drivetrain','suspension'])await click('[data-display-group='+id+']');await page.evaluate(()=>document.querySelector('.scene-wrap').scrollIntoView({block:'center'}));await shot('internal-show');await json(path.join(out,'internal-state.json'),await state());
    for(const g of initial.A.nativeDisplay.groups.filter(g=>g.enabled)){const before=(await state()).A.nativeDisplay.groups.find(row=>row.id===g.id).ownerVisible;await click('[data-display-group='+g.id+']');check('group-toggle-'+g.id,(await state()).A.nativeDisplay.groups.find(row=>row.id===g.id).ownerVisible,!before);await click('[data-display-group='+g.id+']');}
    await click('#native-wireframe');check('wireframe-actual-native',(await state()).A.nativeDisplay.wireframe,true);await click('#native-wireframe');
    await change('#native-section-axis','2');await change('#native-section-offset','0.5');check('section-body-SI',(await state()).A.section,{axis:2,offsetM:.5,retainPositive:true});await shot('section');await change('#native-section-axis','none');
    await click('#native-hotspots');
    const buttons=await page.evaluate(()=>Array.from(document.querySelectorAll('#native-anchor-buttons button')).map(e=>e.dataset.displayAction));assert.ok(buttons.length>=2);
    await click('[data-display-action='+buttons[0]+']');await click('[data-display-action='+buttons[1]+']');
    const measured=(await state()).A.measurement;assert.ok(measured.distanceM>0);check('measurement-authority',measured.authority,'native-display-binary64');
    const manifest=JSON.parse(await readFile(path.join(descriptor.assetRoot,'payload-A/display.json')));
    const qtPath=path.join(descriptor.assetRoot,'qt-proof/body-front.png.display.json'),qtBinaryPath=path.join(descriptor.assetRoot,'qt-proof/body-front.png.display.bin');
    const qtRaw=await readFile(qtPath),qtManifest=JSON.parse(qtRaw),qtBinary=await readFile(qtBinaryPath),nativeBinary=await readFile(path.join(descriptor.assetRoot,'payload-A/display.bin'));
    const seat=manifest.batches[1626],qtSeat=qtManifest.batches.find(batch=>batch.component==='interior'&&batch.vertexCount===128&&Math.abs(batch.matrix[12]+.08)<1e-12&&batch.matrix[13]===-.38);assert.ok(qtSeat);check('actual-Qt-seat-matrix',seat.matrix,qtSeat.matrix);
    const point=(m,binary,batch)=>[0,1,2].map(i=>binary.readDoubleLE(m.buffer.vertexByteOffset+(batch.vertexStart*m.buffer.vertexStride)+i*8));
    check('actual-Qt-seat-binary64-vertex',point(manifest,nativeBinary,seat),point(qtManifest,qtBinary,qtSeat));
    const sourcePath=path.join(descriptor.assetRoot,'source/src/studio_display.cpp'),sourceBytes=await readFile(sourcePath),sourceText=sourceBytes.toString();assert.ok(sourceText.includes('glTranslated(x - .18, s * .38, .85)')&&sourceText.includes('glRotated(-12, 0, 1, 0)'));
    const angle=-12*Math.PI/180,local=point(manifest,nativeBinary,seat),original=[.10-.18+Math.cos(angle)*local[0]+Math.sin(angle)*local[2],-.38+local[1],.85-Math.sin(angle)*local[0]+Math.cos(angle)*local[2]];
    const mapped=[seat.matrix[0]*local[0]+seat.matrix[4]*local[1]+seat.matrix[8]*local[2]+seat.matrix[12],seat.matrix[1]*local[0]+seat.matrix[5]*local[1]+seat.matrix[9]*local[2]+seat.matrix[13],seat.matrix[2]*local[0]+seat.matrix[6]*local[1]+seat.matrix[10]*local[2]+seat.matrix[14]];check('source-proven-Qt-once-transform',mapped.every((v,i)=>Math.abs(v-original[i])<1e-12),true);
    await copyFile(path.join(descriptor.assetRoot,'qt-proof/body-front-native.png'),path.join(out,'actual-Qt-body-front.png'));await json(path.join(out,'source-Qt-comparison.json'),{sourcePath,sourceSha256:sha(sourceBytes),qtPath,qtManifestSha256:sha(qtRaw),qtBinarySha256:sha(qtBinary),sameSeatMatrix:true,sameSeatBinary64Vertex:true,local,original,mapped,packaging:'UNKNOWN',scope:'same original seat geometry/transform in model-studio Qt and sculpted-scene; full visual scene parity separate'});
    const transform=anchor=>{const m=manifest.batches[anchor.nativeBatch].matrix,[x,y,z]=anchor.localM;return [m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14]];};
    const a=transform(measured.a),b=transform(measured.b),expected=Math.hypot(...a.map((v,i)=>v-b[i]));assert.ok(Math.abs(measured.distanceM-expected)<1e-12);await json(path.join(out,'binary64-measurement.json'),{measured,independentNativeBatchPoints:[a,b],expected,toleranceM:1e-12});
    await click('[data-display-action='+buttons[0]+']');check('third-point-starts-new-measurement',(await state()).A.measurement,null);await click('[data-display-action='+buttons[1]+']');
    await change('#native-explode','0.6');check('explode-display-only',(await state()).A.explosion,.6);check('measurement-independent-of-explode',(await state()).A.measurement.distanceM,measured.distanceM);await shot('explode');
    await click('[data-display-action=clear-measurement]');await change('#native-explode','0');
    const canvas=await page.evaluate(()=>{const e=document.querySelector('#scene canvas');e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height};});
    let picked=false;const pickGrid=Array.from({length:90},(_,i)=>[(i%10+1)/11,(Math.floor(i/10)+1)/10]);for(const [x,y] of pickGrid){await page.mouse.click(canvas.x+canvas.width*x,canvas.y+canvas.height*y);if(await page.evaluate(()=>document.querySelector('#native-measurement').textContent.includes('1/2'))){picked=true;break;}}
    check('real-canvas-pick',picked,true);
    check('power-explicit-unavailable',await page.evaluate(()=>document.querySelector('#native-power').disabled),true);
    await page.evaluate(()=>{const e=document.querySelector('#native-paint-A');e.value='#336699';e.dispatchEvent(new Event('input',{bubbles:true}));});check('actual-paint-color',(await state()).A.nativeDisplay.paintColorsSrgb,['#336699']);
    for(const view of ['front','rear','left','right','top','perspective']){await click('[data-display-action=camera-'+view+']');const c=(await state()).camera;assert.ok(c.positionM.every(Number.isFinite));observations.push({name:'camera-'+view,passed:true,observed:c});}
    await click('[data-display-action=camera-sync]');
    await page.evaluate(()=>{window.capturedBlobs=[];const original=URL.createObjectURL;URL.createObjectURL=function(blob){const url=original.call(this,blob);capturedBlobs.push({url,blob});return url;};});
    const downloadDir=path.join(out,'downloads');await mkdir(downloadDir);await page.cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloadDir});
    await click('[data-display-action=export]');await wait(()=>window.capturedBlobs.length===2);
    await click('#native-export-links a[download="native-inspection.png"]');await click('#native-export-links a[download="native-inspection.json"]');
    for(const name of ['native-inspection.png','native-inspection.json']){const deadline=Date.now()+10000;while(!await readFile(path.join(downloadDir,name)).then(b=>b.length>0,()=>false)){if(Date.now()>deadline)throw Error('download deadline '+name);await delay(50);}}
    const exports=await page.evaluate(async()=>Promise.all(window.capturedBlobs.map(async({blob})=>{const bytes=new Uint8Array(await blob.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.slice(i,i+8192));return {type:blob.type,data:btoa(s)};})));
    for(const item of exports)await writeFile(path.join(out,item.type==='image/png'?'export.png':'export.json'),Buffer.from(item.data,'base64'));
    for(const [actual,saved] of [['native-inspection.png','export.png'],['native-inspection.json','export.json']])check('actual-browser-download-'+actual,sha(await readFile(path.join(downloadDir,actual))),sha(await readFile(path.join(out,saved))));
    const exported=JSON.parse(await readFile(path.join(out,'export.json'),'utf8'));check('export-scientific-hash',exported.geometryHash,initial.geometryHash);check('export-packaging-UNKNOWN',exported.packaging,'UNKNOWN');assert.ok(exported.poses.A.length===16);
    const beforeFailure=await state();
    for(const fault of ['body-mismatch','bad-hash','missing','offline']){
      await page.evaluate(fault=>{window.originalFetch=window.fetch;window.fetch=async function(input,options){const url=String(input);if(url==='/assets/native-display/bootstrap.json'){if(fault==='offline')throw new TypeError('QA offline');const r=await originalFetch(input,options);const data=await r.json();if(fault==='body-mismatch')data.body.packageHash='0'.repeat(64);if(fault==='bad-hash')data.B.trust.manifestSha256='0'.repeat(64);return new Response(JSON.stringify(data),{status:200});}if(fault==='missing'&&url.includes('/assets/native-display/')&&url.endsWith('display.bin'))return new Response('',{status:404});return originalFetch(input,options);};},fault);
      await click('[data-display-action=reload]');await wait(()=>document.querySelector('#native-display-status').textContent.includes('unavailable'));
      check('retain-last-good-'+fault,await state(),beforeFailure);await snapshot('failure-'+fault);await page.evaluate(()=>{window.fetch=window.originalFetch;});
    }
    const final=await state();check('scientific-identities-invariant',JSON.stringify({identity:final.identity,A:final.A.identity,B:final.B.identity}),scientific);check('display-does-not-create-run',await page.evaluate(()=>({runId:document.body.dataset.runId,generation:document.body.dataset.generation,step:document.body.dataset.committedStep,storage:JSON.stringify(localStorage)})),runState);
    for(const theme of ['dark','light']){await omowright.emulate(page,{width:390,height:844,deviceScaleFactor:1,mobile:false,hasTouch:false});await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme}]},await page.resolveSessionId());await page.evaluate(()=>document.querySelector('#native-scene-panel').scrollIntoView());await shot('controls-390-'+theme);check('no-page-overflow-390-'+theme,await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await page.evaluate(()=>scrollTo(0,document.body.scrollHeight));await shot('end-390-'+theme);}
    await page.evaluate(()=>{document.querySelector('[data-display-action=reload]').focus();});check('keyboard-focus',await page.evaluate(()=>document.activeElement.dataset.displayAction),'reload');
    await json(path.join(out,'final-state.json'),final);await snapshot('final');
    for(const item of copies.filter(item=>['index.html','style.css','contracts/physics-catalog-v1.json'].includes(item.name))){const response=await fetch(server.ready.url+'/'+(item.name==='index.html'?'':item.name));check('served-shipping-byte-'+item.name,sha(Buffer.from(await response.arrayBuffer())),item.sha256);}
    const compiledBytes=await readFile(path.join(runtime,'dist/main.js'));check('served-actual-main',sha(Buffer.from(await (await fetch(server.ready.url+'/dist/main.js')).arrayBuffer())),sha(compiledBytes));
    await page.goto('about:blank',{waitUntil:'commit'});await server.close();server=null;
    const unavailableOut=path.join(out,'no-assets');await mkdir(unavailableOut);server=await launch(unavailableOut,{},path.join(runtime,'server.mjs'));await page.goto(server.ready.url+'/');await wait(()=>document.querySelector('#scene-mode')?.textContent.includes('unavailable'));
    check('startup-no-assets-explicit-unavailable',await page.evaluate(()=>document.querySelector('#native-display-status').textContent.includes('unavailable')),true);check('startup-tools-disabled',await page.evaluate(()=>document.querySelector('#native-scene-panel fieldset').disabled),true);await shot('startup-no-assets');await snapshot('startup-no-assets');
  }catch(error){failure=error;await json(path.join(out,'error.json'),{message:error.message,stack:error.stack});}
  finally{
    if(page){try{await page.goto('about:blank',{waitUntil:'commit'});}catch(error){cleanup.navigationError=error.message;}} 
    if(browser){const child=browser.browserProcess;await browser.close();const end=Date.now()+10000;while(child.exitCode===null&&child.signalCode===null&&Date.now()<end)await delay(30);cleanup.browserExited=child.exitCode!==null||child.signalCode!==null;cleanup.browserExitCode=child.exitCode;assert.equal(cleanup.browserExited,true);}
    if(server)await server.close();cleanup.serverClosed=true;
    if(cleanup.browserExited){const rel=path.relative(build,profile);assert.ok(rel&&!rel.startsWith('..')&&!path.isAbsolute(rel));await rm(profile,{recursive:true});cleanup.profileRemoved=true;}
    await json(path.join(out,'observations.json'),observations);await json(path.join(out,'screenshots.json'),screenshots);await json(path.join(out,'owned-cleanup.json'),cleanup);
    const result={status:failure?'FAIL':'PASS',out,actualUI:true,entry:'/',sources,assertions:observations.length,screenshots:screenshots.length,fullTask16:false,scientificStatus:'UNKNOWN',independentReview:'PENDING',error:failure?.message};await json(path.join(out,'result.json'),result);await json(path.join(own,'browser-latest.json'),result);
  }
  if(failure)throw failure;return out;
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url){try{console.log('PASS',await runMainProof());process.exit(0);}catch(error){console.error(error);process.exit(1);}}
