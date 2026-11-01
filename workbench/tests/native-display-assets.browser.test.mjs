import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,copyFile,rm} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {setTimeout as delay} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import path from 'node:path';
import {prepare,start,evidence,build} from './native-display-assets.test.mjs';
import {root,sha,json} from './geometry-assets.test.mjs';

const loader='C:/Users/94720/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';
const browserPath='C:/Program Files/Google/Chrome/Application/chrome.exe';
const harness=`<!doctype html><html lang="en"><meta charset="utf-8"><title>Native display endpoint proof</title><script type="importmap">{"imports":{"three":"/node_modules/three/build/three.module.js"}}</script><body><main><h1>Native display endpoint proof</h1><output id="status">HTTP admission probe ready</output><canvas width="960" height="640" aria-label="Native display endpoint QA canvas"></canvas></main></body></html>`;
export async function runBrowserProof(){
  const f=await prepare('browser'),profile=path.join(build,path.basename(f.out),'profile');await mkdir(profile,{recursive:true});
  for(const name of ['three.module.js','three.core.js']){const target=path.join(f.runtime,'node_modules/three/build',name);await mkdir(path.dirname(target),{recursive:true});await copyFile(path.join(root,'workbench/node_modules/three/build',name),target);}
  await writeFile(path.join(f.runtime,'dist/display-proof.html'),harness);
  let server,browser,page,error;const cleanup={serverClosed:false,browserClosed:false,profileRemoved:false,foreignProcessKills:0};
  try{
    server=await start(f,{...f.config,WORKBENCH_PROXY_SESSION:path.join(f.out,'session.json')});
    const {loadOmowright}=await import(pathToFileURL(loader)),{omowright}=await loadOmowright();
    browser=await omowright.connectPipe({browserPath,browserArgs:['--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--user-data-dir='+profile],storageRoot:path.dirname(profile),commandTimeoutMs:30000});
    const birth=spawnSync('rtk',['powershell.exe','-NoProfile','-Command',`[Diagnostics.Process]::GetProcessById(${browser.browserProcess.pid}).StartTime.ToUniversalTime().ToString('o')`],{cwd:root,windowsHide:true,encoding:'utf8'});
    await json(path.join(f.out,'browser.command.json'),{pid:browser.browserProcess.pid,birthUtc:birth.stdout.trim(),birthStatus:birth.status,browserPath,browserSha256:sha(await readFile(browserPath)),profile,server:server.ready.url,engine:'owned-pipe',productionServerUnmodified:true});assert.equal(birth.status,0);
    page=await browser.newTab(server.ready.url+'/dist/display-proof.html');await omowright.emulate(page,'desktop-1440');
    await writeFile(path.join(f.out,'before.snapshot.txt'),omowright.compactSnapshot(await page.snapshot()));
    const result=await page.evaluate(async()=>{
      const {NativeDisplaySlot}=await import('/dist/native-display.js'),THREE=await import('/node_modules/three/build/three.module.js');
      const digest=async raw=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',raw))].map(n=>n.toString(16).padStart(2,'0')).join('');
      const response=await fetch('/assets/native-display/bootstrap.json',{cache:'no-store'});if(response.status!==200)throw Error('bootstrap '+response.status);const bootstrap=await response.json();
      const bodyResponse=await fetch('/assets/native-geometry/bootstrap.json',{cache:'no-store'}),body=await bodyResponse.json();
      const slot=new NativeDisplaySlot(),states=[],responses=[],rejections=[];
      const scene=new THREE.Scene();scene.background=new THREE.Color(0x202830);scene.add(slot.root,new THREE.AmbientLight(0xffffff,2));const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(3,-4,7);scene.add(light);
      const canvas=document.querySelector('canvas'),renderer=new THREE.WebGLRenderer({canvas,preserveDrawingBuffer:true});renderer.setSize(960,640,false);
      const camera=new THREE.PerspectiveCamera(40,960/640,0.01,100);camera.up.set(0,0,1);camera.position.set(7,-8,4);camera.lookAt(0,0,0.7);
      for(const appearance of ['A','B']){
        await slot.load({baseUrl:new URL(bootstrap[appearance].baseUrl,location.origin).href,trust:bootstrap[appearance].trust});states.push({appearance,state:slot.display.state()});renderer.render(scene,camera);
        for(const name of ['display.json','display.bin']){const r=await fetch(bootstrap[appearance].baseUrl+name,{cache:'no-store'}),raw=await r.arrayBuffer();responses.push({name:appearance+'/'+name,status:r.status,bytes:raw.byteLength,sha256:await digest(raw),type:r.headers.get('Content-Type'),cache:r.headers.get('Cache-Control'),nosniff:r.headers.get('X-Content-Type-Options')});}
      }
      const accepted=slot.display,before=accepted.state();
      for(const scenario of ['bad-trust','unknown','query','encoded']){
        try{
          if(scenario==='query'||scenario==='encoded')await slot.read(async name=>{const r=await fetch(scenario==='encoded'?'/assets/native-display/%42/'+name:bootstrap.B.baseUrl+name+'?file=private');if(!r.ok)throw Error('HTTP '+r.status);return new Uint8Array(await r.arrayBuffer());},bootstrap.B.trust);
          else await slot.load({baseUrl:new URL(bootstrap.B.baseUrl+(scenario==='unknown'?'missing/':''),location.origin).href,trust:scenario==='bad-trust'?{...bootstrap.B.trust,manifestSha256:'0'.repeat(64)}:bootstrap.B.trust});
          throw Error('unexpected acceptance');
        }catch(e){if(e.message==='unexpected acceptance')throw e;rejections.push({scenario,code:e.code??e.name,message:e.message,sameObject:slot.display===accepted,sameState:JSON.stringify(slot.display.state())===JSON.stringify(before)});}
      }
      renderer.render(scene,camera);window.qa={slot,renderer,scene,camera};document.querySelector('#status').textContent='A/B accepted; four replacements rejected; scientific UNKNOWN';
      const gl=renderer.getContext(),pixels=new Uint8Array(960*640*4);gl.readPixels(0,0,960,640,gl.RGBA,gl.UNSIGNED_BYTE,pixels);const colors=new Set();for(let i=0;i<pixels.length;i+=4)colors.add(pixels.slice(i,i+4).join(','));
      return {bootstrap,body:body.trust,states,responses,rejections,renderedColors:colors.size,webglError:gl.getError(),actualUI:false};
    });
    await json(path.join(f.out,'browser-observables.json'),result);
    assert.deepEqual(result.bootstrap.body,result.body);assert.deepEqual(result.body,f.d.body);
    for(const spec of f.d.files){const r=result.responses.find(r=>r.name===spec.name);assert.equal(r.status,200);assert.equal(r.bytes,spec.bytes);assert.equal(r.sha256,spec.sha256);assert.equal(r.cache,'no-store');assert.equal(r.nosniff,'nosniff');}
    for(const row of result.states){assert.equal(row.state.identity.manifestSha256,f.d[row.appearance].manifestSha256);assert.equal(row.state.identity.displayAssetHash,f.d[row.appearance].displayAssetHash);assert.equal(row.state.scientificStatus,'UNKNOWN');assert.ok(row.state.batchCount>0);}
    assert.equal(result.rejections.length,4);assert.ok(result.rejections.every(r=>r.sameObject&&r.sameState));assert.ok(result.renderedColors>20);assert.equal(result.webglError,0);
    const png=await page.screenshot({type:'png'});assert.equal(png.subarray(0,8).toString('hex'),'89504e470d0a1a0a');await writeFile(path.join(f.out,'native-http-browser.png'),png);
    await writeFile(path.join(f.out,'after.snapshot.txt'),omowright.compactSnapshot(await page.snapshot()));
    const disposed=await page.evaluate(()=>{qa.slot.dispose();qa.renderer.dispose();qa.renderer.forceContextLoss();return {display:qa.slot.display,children:qa.slot.root.children.length}});assert.deepEqual(disposed,{display:null,children:0});await json(path.join(f.out,'gpu-cleanup.json'),disposed);
  }catch(e){error=e;await json(path.join(f.out,'error.json'),{message:e.message,stack:e.stack});}
  finally{
    if(browser){const child=browser.browserProcess;await browser.close();const end=Date.now()+15000;while(child.exitCode===null&&child.signalCode===null&&Date.now()<end)await delay(40);cleanup.browserClosed=child.exitCode!==null||child.signalCode!==null;assert.equal(cleanup.browserClosed,true);cleanup.browserExitCode=child.exitCode;}
    if(server){await server.close();cleanup.serverClosed=true;}
    if(cleanup.browserClosed){const relative=path.relative(build,path.resolve(profile));assert.ok(relative&&!relative.startsWith('..')&&!path.isAbsolute(relative));await rm(profile,{recursive:true});cleanup.profileRemoved=true;}
    await json(path.join(f.out,'browser-cleanup.json'),cleanup);await json(path.join(f.out,'result.json'),{status:error?'FAIL':'PASS',out:f.out,packageRoot:f.d.assetRoot,sourceInputSha256:f.d.producer.sourceInputSha256,scientificStatus:'UNKNOWN',fullTask16:false,actualUI:false});
    await json(path.join(evidence,'browser-latest.json'),{status:error?'FAIL':'PASS',out:f.out});
  }
  if(error)throw error;return f.out;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href){
  try{console.log('PASS',await runBrowserProof());process.exit(0);}catch(error){console.error(error);process.exit(1);}
}
