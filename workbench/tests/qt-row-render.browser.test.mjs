import test from 'node:test';
import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {readFile, writeFile, mkdir, rm, stat} from 'node:fs/promises';
import {createServer} from 'node:http';
import {randomUUID, createHash} from 'node:crypto';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../../',import.meta.url));
const execute=promisify(execFile);
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');

// These are deliberately distinct software fixtures, not vehicle measurements.
function fixture(model,powertrain,missing=false) {
  const sample=step=>({generation:9,acceptedStep:step,model,sides:['A','B'].map((id,index)=>({
    id,powertrain,motion:{timeS:step/100},extended:null,
    quantities:['driveForceN','brakeForceN','rollingForceN','driveTorqueOverRadiusN','brakeTorqueOverRadiusN','rollingTorqueOverRadiusN'].flatMap((name,i)=>{
      if(missing&&id==='B'&&i>=3)return [];
      const value=missing&&i>=3?null:[111.5+index+step,0,-31.25-index,333.75+index+step,0,-45.5-index][i];
      return [{name,value,unit:'N',frame:'body X',point:null,pointUnavailableReason:'spatial contact unresolved',meaning:name,
        unavailableReason:value===null?'controlled missing native quantity':''}];
    })
  }))});
  return {job:{runId:model+'-'+powertrain+(missing?'-missing':''),state:'paused',status:{generation:9,committedStep:5,identity:{model}}},samples:[sample(4),sample(5)]};
}

test('Qt cells render the selected native quantity on both sides for extended and legacy models',async()=>{
  // Given real browser DOM, compiled production modules and distinct native-shaped inputs.
  const id=randomUUID(),build=path.join(root,'.omo/build/task-15-correction-2','regression-'+id);
  const out=process.env.QT_ROW_EVIDENCE_DIR??path.join(root,'.omo/evidence/three-qt-full/exec-20261031T075655Z/task-15/modules-correction-2','regression-'+id);
  const profile=path.join(build,'profile'),compiled=path.join(build,'compiled');
  const browser=process.env.QT_ROW_BROWSER??'C:/Program Files/Google/Chrome/Application/chrome.exe';
  await mkdir(profile,{recursive:true});await mkdir(out,{recursive:true});
  const cases=['extended','legacy'].flatMap(model=>['combustion','electric'].map(powertrain=>({run:fixture(model,powertrain)})));
  cases.push({run:fixture('extended','electric'),step:4},{run:fixture('extended','electric',true)});
  const pageScript=`import {renderPhysicsPanel} from '/compiled/ui/physics-panel.js';
    const cases=${JSON.stringify(cases)},results=[];
    for(const c of cases){const host=document.querySelector('#physics');
      renderPhysicsPanel(host,c.run,{domain:'software regression',formulas:[],sources:{}} ,()=>{},c.step);
      results.push([...host.querySelectorAll('[data-qt-row]')].filter(tr=>['QTP-0238','QTP-0240','QTP-0241'].includes(tr.dataset.qtRow)).map(tr=>({id:tr.dataset.qtRow,binding:tr.children[1].textContent,cells:[...tr.children].slice(2).map(td=>({available:td.dataset.available,text:td.textContent,...td.querySelector('output').dataset}))})));
    }
    document.querySelector('#result').textContent=encodeURIComponent(JSON.stringify(results));`;
  const server=createServer(async(req,res)=>{
    const files={'/':'<!doctype html><meta charset="utf-8"><div id="physics"></div><pre id="result"></pre><script type="module" src="/scenario.js"></script>','/scenario.js':pageScript};
    if(req.url in files){res.setHeader('Content-Type',req.url==='/'?'text/html':'text/javascript');res.end(files[req.url]);return;}
    if(!/^\/compiled\/[a-z0-9/-]+\.js$/i.test(req.url)){res.writeHead(404);res.end();return;}
    try{res.setHeader('Content-Type','text/javascript');res.end(await readFile(path.join(build,req.url)));}
    catch(error){if(error.code!=='ENOENT')throw error;res.writeHead(404);res.end();}
  });
  let port,processExited=false;
  try {
    const compileArgs=['node',path.join(root,'workbench/node_modules/typescript/bin/tsc'),'-p',path.join(root,'workbench/tsconfig.json'),'--outDir',compiled];
    const compilation=await execute('rtk',compileArgs,{cwd:root,windowsHide:true,timeout:30000});
    await writeFile(path.join(out,'compile.json'),JSON.stringify({invocation:['rtk',...compileArgs],cwd:root,exitCode:0,...compilation},null,2));
    await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));port=server.address().port;
    const args=['--headless=new','--no-first-run','--no-default-browser-check','--user-data-dir='+profile,'--dump-dom','--virtual-time-budget=10000','http://127.0.0.1:'+port];
    // When the actual renderer builds cells in Chromium (no fake DOM or mapper assertion).
    const result=await execute(browser,args,{cwd:root,windowsHide:true,timeout:30000,maxBuffer:4*1024*1024});processExited=true;
    await writeFile(path.join(out,'actual-dom.html'),result.stdout);await writeFile(path.join(out,'browser.stderr'),result.stderr);
    await writeFile(path.join(out,'invocation.json'),JSON.stringify({browser,args,cwd:root,browserSha256:sha(await readFile(browser)),sourceSha256:sha(await readFile(path.join(root,'workbench/src/ui/physics-panel.ts'))),compiledSha256:sha(await readFile(path.join(compiled,'ui/physics-panel.js')))},null,2));
    const match=result.stdout.match(/<pre id="result">([^<]+)<\/pre>/);assert.ok(match,'browser completed actual render');
    const actual=JSON.parse(decodeURIComponent(match[1]));await writeFile(path.join(out,'actual-cells.json'),JSON.stringify(actual,null,2));
    await writeFile(path.join(out,'inputs.json'),JSON.stringify(cases,null,2));
    // Then each cell agrees with the selected sample, including null reasons and metadata.
    const failures=[];
    for(const [i,c]of cases.entries()){
      const sample=c.step===undefined?c.run.samples.at(-1):c.run.samples.find(s=>s.acceptedStep===c.step);
      const names=sample.model==='legacy'?['driveForceN','brakeForceN','rollingForceN']:['driveTorqueOverRadiusN','brakeTorqueOverRadiusN','rollingTorqueOverRadiusN'];
      assert.equal(actual[i].length,3);
      for(const [rowIndex,row]of actual[i].entries())for(const [sideIndex,cell]of row.cells.entries()){
        const side=sample.sides[sideIndex],name=names[rowIndex],q=side.quantities.find(q=>q.name===name),value=q?.value??null;
        const reason=q?.unavailableReason??'Native field not exported/applicable at this committed sample';
        const expected={available:String(value!==null),text:value===null?'unavailable · '+reason:String(value)+' N',runId:c.run.job.runId,generation:'9',acceptedStep:String(sample.acceptedStep),side:side.id,quantity:name,value:String(value),unit:'N',frame:q?.frame??'unavailable',point:'null',pointUnavailableReason:q?.pointUnavailableReason??'Native quantity not exported at this sample',unavailableReason:reason,source:'native sample: quantity.'+name+'; parameter provenance is not exported by this contract'};
        for(const [key,want]of Object.entries(expected))if(cell[key]!==want)failures.push({case:i,row:row.id,side:side.id,key,want,actual:cell[key]});
        if(row.binding!=='quantity.'+name)failures.push({case:i,row:row.id,key:'binding',want:'quantity.'+name,actual:row.binding});
      }
    }
    await writeFile(path.join(out,'assertions.json'),JSON.stringify({cells:36,failures,passed:failures.length===0},null,2));
    assert.deepEqual(failures,[],'rendered values and native identities must agree; evidence: '+out);
  } finally {
    await new Promise(resolve=>server.close(resolve));
    assert.equal(path.dirname(profile),build);await rm(profile,{recursive:true});
    await writeFile(path.join(out,'cleanup.json'),JSON.stringify({processExited,serverClosed:!server.listening,port,profileRemoved:await stat(profile).then(()=>false,error=>{if(error.code==='ENOENT')return true;throw error;})},null,2));
  }
});
