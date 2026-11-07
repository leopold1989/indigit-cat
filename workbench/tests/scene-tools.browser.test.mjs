// Current production index/main. Native publications are explicit inputs, never fabricated successful cars.
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,copyFile,cp,realpath} from 'node:fs/promises';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {createInterface} from 'node:readline';
import {createHash,randomUUID} from 'node:crypto';
import path from 'node:path';
import net from 'node:net';
import {setTimeout as delay} from 'node:timers/promises';
import {drive,pngValid} from './browser-driver.mjs';

const sha=raw=>createHash('sha256').update(raw).digest('hex');
const json=(file,value)=>writeFile(file,JSON.stringify(value,null,2)+'\n');
const wait=async read=>{
  const end=Date.now()+15000;
  while(!await read()){if(Date.now()>=end)throw Error('owned resource readiness deadline');await delay(50);}
};
const metadata='JSON.parse(document.querySelector("#native-display-metadata").textContent)';
const expect=(name,expression,equals=true)=>({kind:'expect',name,expression,equals});
const click=selector=>({kind:'click',selector});
const ready=(name,expression)=>({kind:'wait',name,expression});
const clickPoint=expression=>({kind:'click-point',expression});
const change=(selector,value)=>expect('change '+selector,`(()=>{
  const e=document.querySelector(${JSON.stringify(selector)});if(!e)return false;
  e.value=${JSON.stringify(String(value))};e.dispatchEvent(new Event('change',{bubbles:true}));return true;
})()`);
const changeExpect=(selector,value,name,expression,equals=true)=>expect(name,`(()=>{
  const e=document.querySelector(${JSON.stringify(selector)});if(!e)throw Error("missing "+${JSON.stringify(selector)});
  e.value=${JSON.stringify(String(value))};e.dispatchEvent(new Event('change',{bubbles:true}));
  return (${expression});
})()`,equals);
function rayPickCandidates(manifest,binary){
  const batch=manifest.batches.find(value=>value.canonicalPart==='body'&&value.owner==='body'&&value.visible&&value.primitive==='triangles');
  if(!batch)throw Error('visible native body triangle batch missing');
  const {vertexByteOffset,vertexStride,indexByteOffset}=manifest.buffer,triangleCount=batch.indexCount/3,samples=Math.min(128,triangleCount);
  return Array.from({length:samples},(_,i)=>{
    const triangle=Math.floor(i*(triangleCount-1)/Math.max(1,samples-1))*3,m=batch.matrix;
    return [0,1,2].map(vertex=>{
      const index=binary.readUInt32LE(indexByteOffset+(batch.indexStart+triangle+vertex)*4),
        local=[0,1,2].map(axis=>binary.readDoubleLE(vertexByteOffset+(batch.vertexStart+index)*vertexStride+axis*8));
      return [m[0]*local[0]+m[4]*local[1]+m[8]*local[2]+m[12],
        m[1]*local[0]+m[5]*local[1]+m[9]*local[2]+m[13],
        m[2]*local[0]+m[6]*local[1]+m[10]*local[2]+m[14]];
    });
  });
}
function rayPickExpression(rayPickPoints){return `(()=>{
  const state=${metadata},canvas=document.querySelector(".scene-wrap canvas");canvas?.scrollIntoView({block:"center"});
  const r=canvas?.getBoundingClientRect();
  if(!r)throw Error("native canvas missing");
  const sub=(a,b)=>a.map((v,i)=>v-b[i]),dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0),
    forward=state.camera.targetM.map((v,i)=>v-state.camera.positionM[i]),length=Math.hypot(...forward);
  if(!(length>0))throw Error("invalid camera direction");
  for(let i=0;i<forward.length;i++)forward[i]/=length;
  const right=[forward[1]*state.camera.up[2]-forward[2]*state.camera.up[1],forward[2]*state.camera.up[0]-forward[0]*state.camera.up[2],forward[0]*state.camera.up[1]-forward[1]*state.camera.up[0]],
    rightLength=Math.hypot(...right);
  if(!(rightLength>0))throw Error("invalid camera right");
  for(let i=0;i<right.length;i++)right[i]/=rightLength;
  const up=[right[1]*forward[2]-right[2]*forward[1],right[2]*forward[0]-right[0]*forward[2],right[0]*forward[1]-right[1]*forward[0]],
    tangent=Math.tan(39*Math.PI/360),aspect=r.width/r.height,m=state.poses.A,points=${JSON.stringify(rayPickPoints)};
  let best=null;
  for(const triangle of points){
    const projected=triangle.map(local=>{
      const [x,y,z0]=local,z=z0+.55*state.A.explosion,
        point=[m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14]],
        relative=sub(point,state.camera.positionM),depth=dot(relative,forward);
      if(!(depth>0))return null;
      const ndcX=dot(relative,right)/(depth*tangent*aspect),ndcY=dot(relative,up)/(depth*tangent);
      return {x:r.left+(ndcX+1)*r.width/2,y:r.top+(1-ndcY)*r.height/2};
    });
    if(projected.some(p=>!p||p.x<r.left||p.x>r.right||p.y<r.top||p.y>r.bottom))continue;
    const [a,b,c]=projected,area=Math.abs((b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x));
    if(!best||area>best.area)best={x:(a.x+b.x+c.x)/3,y:(a.y+b.y+c.y)/3,area};
  }
  if(!best||!(best.area>0))throw Error("visible native triangle is outside canvas");
  return {x:best.x,y:best.y};
})()`;}

function actions(selected,negative,bodyTrust,rayPickPoints,nativePower){
  const firstPointAfterExplosion=`(()=>{
    const h=${metadata}.A.hotspots.find(value=>value.visible);
    if(!h)throw Error("visible native hotspot missing");
    task16.firstSource=h.sourceM;
    document.querySelector('[data-display-action="anchor-'+h.id+'"]').click();
    return ${metadata}.A.explosion===0&&${metadata}.B.explosion===0&&
      document.querySelector("#native-explode").value==="0"&&
      ${metadata}.A.measurement===null&&document.querySelector("#native-measurement").textContent.includes("已选 1/2 点");
  })()`;
  const secondPointAfterExplosion=`(()=>{
    const h=${metadata}.A.hotspots.find(value=>value.visible&&
      Math.hypot(...value.sourceM.map((n,i)=>n-task16.firstSource[i]))>1e-6);
    if(!h)throw Error("second distinct native hotspot missing");
    document.querySelector('[data-display-action="anchor-'+h.id+'"]').click();
    return ${metadata}.A.measurement?.authority==="native-display-binary64"&&
      ${metadata}.A.measurement.distanceM===task16.distance&&
      !document.querySelector("#native-power").checked&&${metadata}.A.powerFlow.length===0;
  })()`;
  const rows=[
    ready('actual shipping native display ready','document.querySelector("#native-scene-panel")?.dataset.displayReady==="true"'),
    ...(nativePower?[
      expect('restore only the owned native run',`(()=>{
        localStorage.setItem('vector-native-sessions-v1',${JSON.stringify(JSON.stringify(nativePower.index))});
        location.reload();return true;
      })()`),
      ready('owned native run and display restored',`document.body?.dataset.runId===${JSON.stringify(nativePower.runId)}&&
        document.body?.dataset.committedStep===${JSON.stringify(String(nativePower.step))}&&
        document.querySelector("#native-scene-panel")?.dataset.displayReady==="true"`),
      expect('committed telemetry clears empty placeholder',`(()=>{
        const host=document.querySelector('#native-telemetry');
        return !!host?.querySelector('[data-telemetry-root]')&&!host.textContent.includes('尚无已提交原生样本');
      })()`),
    ]:[]),
    expect('default native client','document.body.dataset.clientIdentity','native-persistent'),
    expect('save immutable baseline',`(()=>{
      window.task16={initial:${metadata},run:JSON.stringify({runId:document.body.dataset.runId,generation:document.body.dataset.generation,
        step:document.body.dataset.committedStep,storage:JSON.stringify(localStorage)})};return true;
    })()`),
    expect('same native geometry A/B',`${metadata}.A.nativeDisplay.identity.displayGeometryHash===${metadata}.B.nativeDisplay.identity.displayGeometryHash`),
    expect('independently admitted scientific identity',`${metadata}.identity.scientificGeometryHash`,bodyTrust.scientificGeometryHash),
    expect('display comparison lanes',`[${metadata}.poses.A.slice(12,15),${metadata}.poses.B.slice(12,15)]`,nativePower?
      [[nativePower.positionM[0],nativePower.positionM[1]+2.2,nativePower.positionM[2]],
        nativePower.B?[nativePower.B.positionM[0],nativePower.B.positionM[1]-2.2,nativePower.B.positionM[2]]:[0,-2.2,0]]:
      [[0,2.2,0],[0,-2.2,0]]),
    expect('native forces never guessed',`${metadata}.A.nativeForceDisplay.length===0&&${metadata}.B.nativeForceDisplay.length===0`),
    expect('open actual controls','(()=>{document.querySelector("#native-scene-panel").open=true;return true})()'),
  ];
  if(selected==='happy'){
    rows.push({kind:'screenshot',name:'initial-shipping',selector:'.scene-wrap'});
    for(const mode of [1,2,0]){
      rows.push(click('[data-display-action="inspection-'+mode+'"]'),
        expect('display preset '+mode,`${metadata}.A.nativeDisplay.wireframe===${mode!==0}&&${metadata}.A.engineeringBoundaryChanged===false`));
    }
    for(const id of ['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior']){
      rows.push(expect('toggle available group '+id,`(()=>{
        const e=document.querySelector('[data-display-group="${id}"]');if(!e)return false;
        if(e.disabled)return ${metadata}.A.nativeDisplay.groups.find(g=>g.id==="${id}").status==="unavailable";
        const before=${metadata},previous=before.A.nativeDisplay.groups.find(g=>g.id==="${id}").ownerVisible;
        e.click();const changed=${metadata}.A.nativeDisplay.groups.find(g=>g.id==="${id}").ownerVisible!==previous;
        const after=${metadata},internal=["engine","drivetrain","suspension"].includes("${id}");
        const actual= !internal||["A","B"].every(side=>{
          const group=before[side].nativeDisplay.groups.find(g=>g.id==="${id}");
          return !previous&&group.batchCount>0&&after[side].nativeDisplay.visibleBatchCount===
            before[side].nativeDisplay.visibleBatchCount+group.batchCount;
        });
        document.querySelector('[data-display-group="${id}"]').click();
        return changed&&actual&&["A","B"].every(side=>${metadata}[side].nativeDisplay.visibleBatchCount===before[side].nativeDisplay.visibleBatchCount)&&
          ${metadata}.A.nativeDisplay.groups.find(g=>g.id==="${id}").ownerVisible===previous;
      })()`));
    }
    rows.push(click('#native-hotspots'));
    for(const id of ['engine','drivetrain','suspension']){
      rows.push(expect('internal hotspot follows actual group visibility '+id,`(()=>{
        const group=document.querySelector('[data-display-group="${id}"]');
        if(!group||group.disabled||group.checked)return false;
        const visible=()=>${metadata};
        const shown=state=>["A","B"].every(side=>state[side].hotspots.some(h=>h.id==="${id}"&&h.visible));
        if(shown(visible())||document.querySelector('[data-display-action="anchor-${id}"]'))return false;
        group.click();
        const enabled=shown(visible())&&!!document.querySelector('[data-display-action="anchor-${id}"]');
        document.querySelector('[data-display-group="${id}"]').click();
        return enabled&&!shown(visible())&&!document.querySelector('[data-display-action="anchor-${id}"]');
      })()`));
    }
    rows.push(click('#native-hotspots'));
    rows.push(change('#native-section-axis','0'),
      changeExpect('#native-section-offset',.8,'Qt X positive section reveals actual native structure on both sides',`(()=>{
        const state=${metadata},ids=["engine","drivetrain","suspension"];
        return ["A","B"].every(side=>{
          const display=state[side].nativeDisplay,initial=task16.initial[side].nativeDisplay;
          const groups=ids.map(id=>display.groups.find(g=>g.id===id));
          return JSON.stringify(state[side].section)===JSON.stringify({axis:0,offsetM:.8,retainPositive:true})&&
            groups.every(g=>g?.enabled&&g.ownerVisible&&g.batchCount>0)&&
            display.visibleBatchCount===initial.visibleBatchCount+groups.reduce((sum,g)=>sum+g.batchCount,0);
        })&&ids.every(id=>document.querySelector('[data-display-group="'+id+'"]').checked);
      })()`),
      {kind:'screenshot',name:'section-qt-x-positive',selector:'.scene-wrap'},
      click('[data-display-group="engine"]'),
      expect('section allows manually hiding an internal group',`${metadata}.A.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===false&&
        ${metadata}.B.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===false`),
      changeExpect('#native-section-offset',.85,'editing active section preserves manual group choice',`${metadata}.A.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===false&&
        ${metadata}.B.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===false`),
      changeExpect('#native-section-axis','none','closing section preserves manual group choice',`${metadata}.A.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===false`),
      changeExpect('#native-section-axis','0','reopening section restores available structure',`${metadata}.A.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===true&&
        ${metadata}.B.nativeDisplay.groups.find(g=>g.id==="engine").ownerVisible===true`),
      click('[data-display-action="inspection-0"]'),
      expect('appearance preset resets section offset control',`document.querySelector("#native-section-offset").value==="0"&&
        ${metadata}.A.section===null&&${metadata}.B.section===null`),
      click('#native-wireframe'),expect('actual native wireframe',`${metadata}.A.nativeDisplay.wireframe`),
      click('#native-wireframe'),
      expect('mutual exclusion note is accessible',`(()=>{
        const note=document.querySelector("#native-section-explode-note");
        return note?.textContent.includes("互斥")&&["#native-explode","#native-section-axis"].every(
          selector=>document.querySelector(selector)?.getAttribute("aria-describedby")===note.id);
      })()`),
      changeExpect('#native-section-axis','2','section reaches both sides',`${metadata}.A.section?.axis===2&&${metadata}.B.section?.axis===2`),
      changeExpect('#native-explode',.6,'explosion clears section on both sides',`${metadata}.A.explosion===.6&&${metadata}.B.explosion===.6&&
        ${metadata}.A.section===null&&${metadata}.B.section===null&&document.querySelector("#native-section-axis").value==="none"`),
      change('#native-section-offset',.5),
      click('#native-section-positive'),
      expect('inactive section offset retains explosion',`${metadata}.A.explosion===.6&&${metadata}.B.explosion===.6&&
        ${metadata}.A.section===null&&${metadata}.B.section===null`),
      click('#native-section-positive'),
      changeExpect('#native-section-axis','2','section collapses both sides',`${metadata}.A.explosion===0&&${metadata}.B.explosion===0&&
        ${metadata}.A.section?.axis===2&&${metadata}.B.section?.axis===2&&document.querySelector("#native-explode").value==="0"`),
      expect('SI section plane',`${metadata}.A.section`,{axis:2,offsetM:.5,retainPositive:true}),
      expect('both sides use same SI section',`${metadata}.B.section`,{axis:2,offsetM:.5,retainPositive:true}),
      click('#native-section-positive'),expect('section negative half-space',`${metadata}.A.section.retainPositive===false&&${metadata}.B.section.retainPositive===false`),
      click('#native-section-positive'),
      {kind:'screenshot',name:'section',selector:'.scene-wrap'},
      changeExpect('#native-section-axis','none','raycast test disables screen-hotspot shortcut',`${metadata}.A.hotspots.length>0&&${metadata}.A.hotspots.every(h=>!h.visible)`),
      clickPoint(rayPickExpression(rayPickPoints)),
      expect('actual canvas click selects native surface','document.querySelector("#native-measurement").textContent.includes("已选 1/2 点")'),
      click('[data-display-action="clear-measurement"]'),
      click('#native-hotspots'),expect('choose two real native hotspots',`(()=>{
        const hot=${metadata}.A.hotspots.filter(h=>h.visible),a=hot[0],
          b=a&&hot.find(h=>Math.hypot(...h.sourceM.map((n,i)=>n-a.sourceM[i]))>1e-6);
        if(!a||!b)throw Error("distinct native hotspots missing: "+JSON.stringify(hot));
        for(const h of [a,b])document.querySelector('[data-display-action="anchor-'+h.id+'"]').click();
        const m=${metadata}.A.measurement;
        if(!m)throw Error("native measurement missing: "+document.querySelector("#native-display-status").textContent);
        return m.authority==="native-display-binary64"&&m.distanceM>0;
      })()`));
    if(nativePower){
      const identity=(step,side='A')=>nativePower.runId+'/g'+nativePower.generation+'/step'+step+'/'+side+'/sourcePowerW';
      const replay=step=>expect('select committed step '+step,`(()=>{
        const e=document.querySelector('#replay');e.value=${JSON.stringify(String(step))};
        e.dispatchEvent(new Event('input',{bubbles:true}));return true;
      })()`);
      rows.push(
        expect('nonzero source power enables schematic','!document.querySelector("#native-power").disabled'),
        expect('nonzero source power readback',`document.querySelector("#native-power-status").textContent.includes(${JSON.stringify(String(nativePower.watts)+' W')})`),
        click('#native-power'),
        expect('arrow binds exact committed source',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.watts,identity(nativePower.step)]]),
        {kind:'screenshot',name:'power-active',selector:'.scene-wrap'},
        change('#native-pick-side','B'));
      if(nativePower.B){
        rows.push(
          expect('B waits for its own schematic endpoints',`document.querySelector("#native-power").disabled&&document.querySelector("#native-power-status").textContent.includes(${JSON.stringify(String(nativePower.B.watts)+' W')})`),
          expect('side switch clears previous arrow',`${metadata}.A.powerFlow.length===0&&${metadata}.B.powerFlow.length===0`),
          expect('choose two real B-side native hotspots',`(()=>{
            const hot=${metadata}.B.hotspots.filter(h=>h.visible),a=hot[0],
              b=a&&hot.find(h=>Math.hypot(...h.sourceM.map((n,i)=>n-a.sourceM[i]))>1e-6);
            if(!a||!b)throw Error("distinct B native hotspots missing: "+JSON.stringify(hot));
            for(const h of [a,b])document.querySelector('[data-display-action="anchor-'+h.id+'"]').click();
            const m=${metadata}.B.measurement;
            return m?.authority==="native-display-binary64"&&m.distanceM>0;
          })()`),
          expect('B uses its own committed source',`${metadata}.B.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.B.watts,identity(nativePower.step,'B')]]),
          expect('A remains clear after B selection',`${metadata}.A.powerFlow.length===0`),
          {kind:'screenshot',name:'power-paired-b',selector:'.scene-wrap'});
      }else{
        rows.push(
          expect('missing B power explicitly unavailable','document.querySelector("#native-power").disabled&&document.querySelector("#native-power-status").textContent.includes("B 侧在此样本中不可用")'),
          expect('missing B clears both arrows',`${metadata}.A.powerFlow.length===0&&${metadata}.B.powerFlow.length===0`));
      }
      rows.push(changeExpect('#native-pick-side','A','A restores its own committed arrow',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.watts,identity(nativePower.step)]]),
        replay(0),
        expect('zero replay binds step zero',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[0,identity(0)]]),
        {kind:'screenshot',name:'power-zero',selector:'.scene-wrap'});
      if(nativePower.B){
        rows.push(changeExpect('#native-pick-side','B','B zero replay binds its own step zero',`${metadata}.B.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[0,identity(0,'B')]]),
          replay(nativePower.step),
          expect('B replay returns to its own nonzero power',`${metadata}.B.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.B.watts,identity(nativePower.step,'B')]]),
          change('#native-pick-side','A'));
      }else rows.push(replay(nativePower.step));
      rows.push(
        expect('replay returns to committed nonzero power',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.watts,identity(nativePower.step)]]),
        changeExpect('#native-section-axis','1','section retains selected native power',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.watts,identity(nativePower.step)]]),
        expect('save selected source measurement',`(()=>{task16.distance=${metadata}.A.measurement.distanceM;return true})()`),
        changeExpect('#native-explode',.2,'explosion clears both measurements and native power',`${metadata}.A.section===null&&${metadata}.A.explosion===.2&&
          ${metadata}.B.explosion===.2&&${metadata}.A.measurement===null&&${metadata}.B.measurement===null&&
          ${metadata}.A.powerFlow.length===0&&${metadata}.B.powerFlow.length===0&&
          !document.querySelector("#native-power").checked&&document.querySelector("#native-power").disabled`),
        expect('first new point collapses explosion',firstPointAfterExplosion),
        expect('second new point restores source measurement only',secondPointAfterExplosion),
        click('#native-power'),
        expect('power requires explicit reactivation after explosion',`${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity])`,[[nativePower.watts,identity(nativePower.step)]]),
        changeExpect('#native-section-axis','2','section restores assembly and native power',`${metadata}.A.explosion===0&&${metadata}.B.explosion===0&&
          JSON.stringify(${metadata}.A.powerFlow.map(f=>[f.watts,f.sourceIdentity]))===${JSON.stringify(JSON.stringify([[nativePower.watts,identity(nativePower.step)]]))}`),
        change('#native-section-axis','none'),
        click('#native-power'),
        expect('disabling power clears arrows',`${metadata}.A.powerFlow.length===0&&${metadata}.B.powerFlow.length===0`),
        {kind:'screenshot',name:'power-cleared',selector:'.scene-wrap'});
    }else{
      rows.push(expect('missing native power stays unavailable','document.querySelector("#native-power").disabled&&document.querySelector("#native-power-status").textContent.includes("尚无已提交原生样本")'),
        expect('missing native power creates no arrows',`${metadata}.A.powerFlow.length===0&&${metadata}.B.powerFlow.length===0`));
    }
    rows.push(expect('save original measurement',`(()=>{task16.distance=${metadata}.A.measurement.distanceM;return true})()`),
      changeExpect('#native-explode',.6,'explosion clears source measurement',`${metadata}.A.explosion===.6&&${metadata}.B.explosion===.6&&
        ${metadata}.A.measurement===null&&${metadata}.B.measurement===null`),
      {kind:'screenshot',name:'exploded',selector:'.scene-wrap'});
    if(!nativePower)rows.push(
      click('#native-hotspots'),
      expect('exploded canvas pick has no hotspot shortcut',`${metadata}.A.hotspots.every(h=>!h.visible)`),
      clickPoint(rayPickExpression(rayPickPoints)),
      expect('exploded canvas surface pick restores assembled view',`(()=>{
        const state=${metadata},selection=document.querySelector("#native-measurement").textContent;
        if(state.A.explosion!==0||state.B.explosion!==0||!selection.includes("已选 1/2 点"))
          throw Error(JSON.stringify({A:state.A.explosion,B:state.B.explosion,selection,
            status:document.querySelector("#native-display-status").textContent}));
        return true;
      })()`),
      click('[data-display-action="clear-measurement"]'),click('#native-hotspots'),change('#native-explode',.6));
    rows.push(
      expect('selecting a first point restores assembled view',firstPointAfterExplosion),
      expect('selecting a second point uses original coordinates',secondPointAfterExplosion),
      expect('A paint is display-only',`(()=>{
        const e=document.querySelector("#native-paint-A");e.value="#336699";e.dispatchEvent(new Event("input",{bubbles:true}));
        return ${metadata}.A.nativeDisplay.paintColorsSrgb.includes("#336699")&&${metadata}.identity.scientificGeometryHash===task16.initial.identity.scientificGeometryHash;
      })()`));
    rows.push(expect('B paint is separate display state',`(()=>{
      const e=document.querySelector("#native-paint-B");e.value="#996633";e.dispatchEvent(new Event("input",{bubbles:true}));
      return ${metadata}.B.nativeDisplay.paintColorsSrgb.includes("#996633")&&${metadata}.A.nativeDisplay.paintColorsSrgb.includes("#336699");
    })()`),change('#native-pick-side','B'),change('#native-pick-side','A'));
    for(const view of ['front','rear','left','right','top','perspective']){
      rows.push(click('[data-display-action="camera-'+view+'"]'),
        expect('finite camera '+view,`${metadata}.camera.positionM.every(Number.isFinite)`));
    }
    rows.push(click('[data-display-action="camera-sync"]'),
      expect(nativePower?'committed native power remains available':'no accepted native power invented','document.querySelector("#native-power").disabled',!nativePower),
      click('[data-display-action="export"]'),
      ready('same-frame export links ready','document.querySelectorAll("#native-export-links a").length===2'),
      expect('exported blob metadata identity',`(async()=>{
        const e=document.querySelector('#native-export-links a[download="native-inspection.json"]');
        const data=await(await fetch(e.href)).json();
        return data.geometryHash===task16.initial.geometryHash&&data.poses.A.length===16&&data.poses.B.length===16&&
          data.A.measurement.distanceM===task16.distance&&data.packaging==="UNKNOWN";
      })()`),
      click('#native-export-links a[download="native-inspection.png"]'),
      click('#native-export-links a[download="native-inspection.json"]'),
      {kind:'screenshot',name:'exported-shipping',selector:'.scene-wrap'});
  }else{
    for(const kind of ['unknown','nan-transform','wrong-hash','missing','offline']){
      const diagnostic={'unknown':'Component','nan-transform':'Format','wrong-hash':'Hash','missing':'HTTP 404','offline':'Task16 injected offline'}[kind];
      rows.push(expect('install transport fault '+kind,`(()=>{
        task16.before=${metadata};task16.originalFetch=window.fetch;
        const fault=${JSON.stringify(kind)},negative=${JSON.stringify(negative)};
        window.fetch=async function(input,options){
          const url=String(input);
          if(url.endsWith("/assets/native-display/bootstrap.json")){
            if(fault==="offline")throw new TypeError("Task16 injected offline");
            const response=await Reflect.apply(task16.originalFetch,window,[input,options]),data=await response.json();
            if(fault==="wrong-hash")data.B.trust.manifestSha256="0".repeat(64);
            if(negative[fault])data.B.trust=negative[fault].trust;
            return Response.json(data);
          }
          if(url.endsWith("/assets/native-display/B/display.json")&&negative[fault])return new Response(negative[fault].manifest);
          if(url.endsWith("/assets/native-display/B/display.bin")&&fault==="missing")return new Response("",{status:404});
          return Reflect.apply(task16.originalFetch,window,[input,options]);
        };return true;
      })()`),click('[data-display-action="reload"]'),
      ready('explicit rejection '+kind,'document.querySelector("#native-display-status").textContent.includes("unavailable")'),
      expect('specific fault diagnosed '+kind,`(()=>{
        const text=document.querySelector("#native-display-status").textContent;
        if(!text.includes(${JSON.stringify(diagnostic)}))throw Error("unexpected rejection: "+text);return true;
      })()`),
      expect('last valid scene retained '+kind,`JSON.stringify(${metadata})===JSON.stringify(task16.before)`),
      {kind:'screenshot',name:'reject-'+kind,selector:'.scene-wrap'},
      expect('restore transport '+kind,'(()=>{window.fetch=task16.originalFetch;return true})()'));
    }
    rows.push(changeExpect('#native-section-axis','0','failure baseline has active section',`${metadata}.A.section?.axis===0&&${metadata}.B.section?.axis===0`),
      changeExpect('#native-section-offset',20,'invalid section offset preserves both sides',`document.querySelector("#native-display-status").textContent.includes("失败")&&
        ${metadata}.A.section?.axis===0&&${metadata}.A.section.offsetM===0&&
        ${metadata}.B.section?.axis===0&&${metadata}.B.section.offsetM===0`),
      change('#native-explode',2),
      expect('invalid display input diagnosed','document.querySelector("#native-display-status").textContent.includes("失败")'),
      expect('invalid explosion preserves active section',`${metadata}.A.explosion===task16.initial.A.explosion&&
        ${metadata}.B.explosion===task16.initial.B.explosion&&${metadata}.A.section?.axis===0&&
        ${metadata}.B.section?.axis===0&&document.querySelector("#native-section-axis").value==="0"`),
      change('#native-section-axis','none'));
  }
  rows.push(expect('scientific identity invariant',`${metadata}.identity.scientificGeometryHash===task16.initial.identity.scientificGeometryHash`),
    expect('inspection never creates or changes experiment',`JSON.stringify({runId:document.body.dataset.runId,generation:document.body.dataset.generation,
      step:document.body.dataset.committedStep,storage:JSON.stringify(localStorage)})===task16.run`));
  return rows;
}

test(`task16 ${process.env.THREE_QA_CASE} actual shipping inspection`,async()=>{
  const root=path.resolve(process.env.TASK16_ROOT),out=path.resolve(process.env.TASK16_EVIDENCE),
    build=path.resolve(process.env.TASK16_BUILD),contextFile=path.resolve(process.env.THREE_QA_CONTEXT);
  const contextRaw=await readFile(contextFile),context=JSON.parse(contextRaw),selected=process.env.THREE_QA_CASE;
  assert.ok(['happy','failure'].includes(selected));
  assert.equal(context.checkoutRoot,root);assert.equal(context.schema,'three-qa-context-1');
  const binding=context.task16.launchConfig,launchRaw=await readFile(binding.path);
  assert.equal(sha(launchRaw),binding.sha256);assert.equal(launchRaw.length,binding.bytes);
  const config=JSON.parse(launchRaw),descriptor=JSON.parse(await readFile(config.WORKBENCH_DISPLAY_ADMISSION));
  assert.equal(sha(await readFile(config.WORKBENCH_DISPLAY_ADMISSION)),config.WORKBENCH_DISPLAY_ADMISSION_SHA256);
  await mkdir(build,{recursive:false});
  const runtime=path.join(build,'workbench');await mkdir(runtime);
  for(const name of ['server.mjs','geometry-assets.mjs','native-display-assets.mjs','index.html','style.css','contracts/physics-catalog-v1.json']){
    const target=path.join(runtime,name);await mkdir(path.dirname(target),{recursive:true});await copyFile(path.join(root,'workbench',name),target);
  }
  for(const name of ['build','examples/jsm'])await cp(path.join(root,'workbench/node_modules/three',name),path.join(runtime,'node_modules/three',name),{recursive:true});
  const argv=[path.join(root,'workbench/node_modules/typescript/bin/tsc'),'-p',path.join(root,'workbench/tsconfig.json'),'--outDir',path.join(runtime,'dist')];
  const compile=spawnSync(process.execPath,argv,{cwd:root,windowsHide:true,encoding:'utf8',timeout:120000});
  await json(path.join(out,'compile.json'),{argv:[process.execPath,...argv],exitCode:compile.status,stdout:compile.stdout,stderr:compile.stderr});
  assert.equal(compile.status,0,compile.stdout+compile.stderr);
  const negative={};
  const manifest=JSON.parse(await readFile(path.join(descriptor.assetRoot,'payload-B/display.json'))),
    binary=await readFile(path.join(descriptor.assetRoot,'payload-B/display.bin'));
  const rayPickPoints=rayPickCandidates(manifest,binary);
  for(const kind of ['unknown','nan-transform']){
    const m=structuredClone(manifest);
    if(kind==='unknown')m.batches[0].component='unadmitted-component';else m.batches[0].matrix[0]='NaN';
    delete m.displayAssetHash;const prefix=JSON.stringify(m).slice(0,-1),
      asset=sha(Buffer.concat([Buffer.from('studio-display-1\0'+prefix),binary])),
      raw=prefix+',"displayAssetHash":'+JSON.stringify(asset)+'}';
    negative[kind]={manifest:raw,trust:{...descriptor.B,manifestSha256:sha(Buffer.from(raw)),displayAssetHash:asset}};
  }
  const env={...process.env,...config,PORT:'0',WORKBENCH_CONTROL_STDIN:'1',
    WORKBENCH_PROXY_SESSION:path.join(out,'proxy-session.json')};
  const powerSession=process.env.TASK16_POWER_SERVICE_SESSION;
  if(powerSession){
    assert.equal(selected,'happy');
    const relative=path.relative(await realpath(out),await realpath(powerSession));
    assert.ok(relative&&!relative.startsWith('..')&&!path.isAbsolute(relative),'native service must belong to this evidence directory');
    env.WORKBENCH_SERVICE_SESSION=powerSession;
  }
  else delete env.WORKBENCH_SERVICE_SESSION;
  let child,closed=false,readyInfo,failure,cleanup={confirmed:false},experiment='not_requested';
  const stdout=[],stderr=[];
  try{
    child=spawn(process.execPath,[path.join(runtime,'server.mjs')],{cwd:root,env,windowsHide:true,stdio:['pipe','pipe','pipe']});
    child.stdout.on('data',data=>stdout.push(data));child.stderr.on('data',data=>stderr.push(data));
    const lines=createInterface({input:child.stdout});
    let timer;
    try{readyInfo=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),
      once(child,'exit').then(([code])=>{throw Error('shipping server exited '+code);}),
      new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('shipping server readiness deadline')),15000);})]);}
    finally{clearTimeout(timer);lines.close();}
    const servedInputs=[];
    for(const route of ['/','/dist/main.js','/dist/renderer.js','/dist/scene-tools.js','/dist/geometry-loader.js','/dist/ui/native-scene-panel.js',
      '/assets/native-geometry/bootstrap.json','/assets/native-display/bootstrap.json']){
      const response=await fetch(readyInfo.url+route);assert.equal(response.status,200,route);
      const raw=Buffer.from(await response.arrayBuffer());servedInputs.push({route,bytes:raw.length,sha256:sha(raw)});
      if(route==='/')assert.deepEqual(raw,await readFile(path.join(root,'workbench/index.html')));
      if(route.startsWith('/dist/'))assert.deepEqual(raw,await readFile(path.join(runtime,route.slice(1))));
    }
    await json(path.join(out,'served-inputs.json'),servedInputs);
    const browser={...context.tools.browser,version:context.task16.browserVersion};
    let nativePower=null,nativeVerification=null;
    if(powerSession){
      const {NativeClient}=await import('../src/native-client.ts'),client=new NativeClient(readyInfo.url);
      const identities=await client.connect();assert.equal(identities.length,1);
      experiment='requested';
      const job=await client.submit(await client.template(identities[0].configId),randomUUID());
      experiment='confirmed';
      let native;
      await wait(async()=>{native=await client.read(job.runId,native??null);return ['ready','unknown','failed'].includes(native.job.state);});
      assert.equal(native.job.state,'ready');
      const processIdentity=native.job.process;
      await client.command(native.job,'start');
      await wait(async()=>{native=await client.read(job.runId,native);return ['completed','unknown','failed'].includes(native.job.state);});
      assert.equal(native.job.state,'completed');assert.equal(native.job.status.scientificStatus,'unvalidated');
      assert.equal(native.job.status.durable,true);assert.equal(native.samples.length,native.job.status.committedStep+1);
      const paired=process.env.TASK16_POWER_PAIR==='1';
      if(paired){
        const sides=native.job.configuration?.sides;
        assert.ok(Array.isArray(sides));assert.deepEqual(sides.map(side=>side.id),['A','B']);
        for(const [index,id] of ['A','B'].entries()){
          const expected=Number(process.env['TASK16_POWER_DRAG_'+id]);
          assert.ok(Number.isFinite(expected)&&expected>0,'explicit paired input required');
          assert.equal(Number(sides[index].options['--drag-area-m2']),expected,'native '+id+' CdA readback differs');
        }
      }
      assert.deepEqual(native.samples[0].sides.map(side=>side.id),paired?['A','B']:['A']);
      assert.deepEqual(native.samples.at(-1).sides.map(side=>side.id),paired?['A','B']:['A']);
      const source=(sample,id)=>sample.sides.find(side=>side.id===id)?.quantities.filter(q=>q.name==='sourcePowerW');
      const observe=id=>{
        const first=source(native.samples[0],id),last=source(native.samples.at(-1),id);
        assert.equal(first?.length,1);assert.equal(first[0].unit,'W');assert.equal(first[0].value,0);
        assert.equal(last?.length,1);assert.equal(last[0].unit,'W');assert.ok(Number.isFinite(last[0].value)&&last[0].value>0);
        const positionM=native.samples.at(-1).sides.find(side=>side.id===id)?.spatial?.positionM;
        assert.ok(positionM&&positionM.length===3&&positionM.every(Number.isFinite));
        return {initial:first[0],final:last[0],watts:last[0].value,positionM};
      };
      const a=observe('A'),b=paired?observe('B'):null;
      if(b)assert.notEqual(a.watts,b.watts,'the two actual native values must distinguish side selection');
      const status=native.job.status;
      nativePower={runId:job.runId,generation:status.generation,step:status.committedStep,watts:a.watts,
        positionM:a.positionM,B:b,
        index:{version:1,activeRunId:job.runId,records:[{runId:job.runId,identity:status.identity,generation:status.generation,
          committedStep:status.committedStep,lastCommandSequence:status.lastCommandSequence}]}};
      const artifacts=[];
      for(const artifact of native.artifacts){
        const file=path.join(out,artifact.artifactId+'.payload.json');
        await writeFile(file,artifact.bytes);
        artifacts.push({path:file,bytes:artifact.bytes.length,sha256:sha(artifact.bytes),expectedSha256:artifact.sha256});
        assert.equal(artifacts.at(-1).sha256,artifact.sha256);
      }
      await json(path.join(out,'native-power-run.json'),{scope:'assumed local software input; no scientific validation',
        job:native.job,processIdentity,initial:a.initial,final:a.final,pairedB:b,nativePower,artifacts});
      nativeVerification={client,before:native};
    }
    await drive({checkoutRoot:root,evidenceDirectory:path.join(out,'browser'),context:{path:contextFile,sha256:sha(contextRaw)},
      candidate:context.candidate,browser,url:readyInfo.url+'/',servedInputs,downloads:selected==='happy',
      actions:actions(selected,negative,descriptor.body,rayPickPoints,nativePower),
      scope:nativePower?'Task16 shipping scene with one assumed '+(nativePower.B?'paired':'single')+' native run; whole-task acceptance remains OPEN':
        'Task16 actual shipping scene only; no native run; whole-task acceptance remains OPEN'});
    if(nativeVerification){
      const {client,before}=nativeVerification,after=await client.read(before.job.runId,before);
      assert.equal(after.job.state,'completed');
      assert.deepEqual(after.job.status,before.job.status);
      assert.deepEqual(after.job.artifacts,before.job.artifacts);
      await json(path.join(out,'native-after-display.json'),{state:after.job.state,status:after.job.status,
        artifacts:after.job.artifacts,scope:'readback after display-only interaction; not scientific validation'});
    }
    if(selected==='happy'){
      const downloads=path.join(out,'browser/downloads');
      await wait(()=>readFile(path.join(downloads,'native-inspection.png')).then(pngValid,()=>false));
      await wait(()=>readFile(path.join(downloads,'native-inspection.json')).then(raw=>{try{return !!JSON.parse(raw).identity;}catch{return false;}},()=>false));
      const png=await readFile(path.join(downloads,'native-inspection.png')),
        meta=JSON.parse(await readFile(path.join(downloads,'native-inspection.json')));
      assert.equal(meta.geometryHash,descriptor.body.scientificGeometryHash);assert.equal(meta.poses.A.length,16);
      const measurement=meta.A.measurement;assert.equal(measurement.authority,'native-display-binary64');
      const originalPoint=anchor=>{
        const batch=manifest.batches[anchor.nativeBatch],m=batch.matrix,[x,y,z]=anchor.localM;
        assert.ok(batch);assert.equal(anchor.displayAssetHash,descriptor.A.displayAssetHash);
        return [m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14]];
      };
      const a=originalPoint(measurement.a),b=originalPoint(measurement.b),expected=Math.hypot(...a.map((v,i)=>v-b[i]));
      assert.ok(Math.abs(expected-measurement.distanceM)<=1e-12);
      assert.ok(pngValid(png));await json(path.join(out,'downloads.json'),{png:{bytes:png.length,sha256:sha(png)},metadata:meta});
      await json(path.join(out,'native-measurement.json'),{a,b,expected,observed:measurement.distanceM,toleranceM:1e-12,
        scope:'native batch local-to-body double precision; excludes comparison-lane and exploded display offsets'});
    }
  }catch(error){failure=error;}
  finally{
    if(child){
      if(child.exitCode===null){
        const exited=once(child,'exit');child.stdin.end('shutdown\n');
        let timer;try{await Promise.race([exited,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('owned server shutdown deadline')),12000);})]);}
        catch(error){child.kill();failure??=error;}
        finally{clearTimeout(timer);}
      }
      if(child.exitCode===null)await wait(()=>Promise.resolve(child.exitCode!==null||child.signalCode!==null));
      closed=child.exitCode===0;
      let portClosed=true;
      if(readyInfo)portClosed=await new Promise(resolve=>{const s=net.connect(Number(new URL(readyInfo.url).port),'127.0.0.1');s.on('connect',()=>{s.destroy();resolve(false);});s.on('error',()=>resolve(true));});
      const tokenRemoved=await readFile(env.WORKBENCH_PROXY_SESSION).then(()=>false,e=>e.code==='ENOENT');
      cleanup={confirmed:closed&&portClosed&&tokenRemoved,pid:child.pid,exitCode:child.exitCode,portClosed,tokenRemoved};
    }
    await writeFile(path.join(out,'server.stdout'),Buffer.concat(stdout));await writeFile(path.join(out,'server.stderr'),Buffer.concat(stderr));
    await json(path.join(out,'scene-result.json'),{status:failure||!cleanup.confirmed?'FAIL':'PASS',entry:'/',
      experimentCreated:experiment==='confirmed'?true:experiment==='not_requested'?false:null,experimentRequest:experiment,
      serverCleanup:cleanup,error:failure?.stack,wholeTaskAcceptance:false});
  }
  if(failure)throw failure;
  assert.equal(cleanup.confirmed,true);
});
