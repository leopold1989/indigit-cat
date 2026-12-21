import {defaultConfig,aeroForces,initialState,validateConfig,vehicleMass,MODEL,G} from './model.ts';
import type {Config,PairSample,Sample} from './model.ts';
import {canonical,getPayload,hash,inspectEnvelope,makeEnvelope,toCsv} from './records.ts';
import type {Envelope,Payload,Verdict} from './records.ts';
import {VehicleScene} from './renderer.ts';
import {NativeScenePanel} from './ui/native-scene-panel.ts';
import type {ViewMode} from './renderer.ts';
import {NativeClient, NativeError, MissingRunError, NativeTiming, object, text} from './native-client.ts';
import type {NativeRun,NativeSample} from './native-client.ts';
import {SessionStore} from './session-store.ts';
import {ConfigurationPanel, parseConfigurationAdmission, parseConfigurationFields} from './ui/config-panel.ts';
import type {ConfigurationAvailability} from './ui/config-panel.ts';
import {commandAvailability, NativeRunControls} from './ui/run-controls.ts';
import {renderTelemetry,reading,displayValue,TelemetryHistories,sourcePowerSample,NO_SOURCE_POWER,wheelMotionSample,NO_WHEEL_MOTION} from './ui/telemetry.ts';
import {parsePhysicsCatalog, QT_ROWS, renderPhysicsPanel} from './ui/physics-panel.ts';
import type {PhysicsCatalog, NativePointSelection} from './ui/physics-panel.ts';
import {NATIVE_FORCE_DISPLAY, nativeDisplayOffsetM, nativeForceFrameIdentity, nativeForceOverlay} from './native-force-overlay.ts';
import type {NativeForceOverlay} from './native-force-overlay.ts';
import {NativeExportPanel} from './ui/native-export.ts';

declare global {
  var nativeQaDeferredObserverEnabled:boolean|undefined;
  var nativeQaGetAcceptedView:(()=>NativeRun|null)|undefined;
}

function legacyMain(): void {
const $=<T extends HTMLElement=HTMLElement>(id:string)=>document.getElementById(id) as T;
const buttons=(id:string)=>$<HTMLButtonElement>(id);
type Mode=ViewMode|'data';
type Phase='idle'|'preparing'|'running'|'pausing'|'paused'|'resuming'|'cancelling'|'validating'|'completed'|'cancelled'|'error';
type Item={id:string;label:string;envelope:Envelope|null;payload:Payload|null;verdict:Verdict};
let draft=defaultConfig(),editCar:'A'|'B'='B',mode:Mode='compare',phase:Phase='idle';
let worker:Worker|null=null,generation=0,runId='',frozen:Config|null=null,live:PairSample[]=[];
let selected:Item|null=null,cursor=0,resetRequested=false,playTimer:ReturnType<typeof setInterval>|undefined;
const pool:Item[]=[];
const scene=new VehicleScene($('scene'));
let windSpeed=30;
const statusNames:Record<Phase,string>={idle:'就绪',preparing:'冻结参数',running:'运行中',pausing:'正在暂停',paused:'已暂停',resuming:'正在继续',cancelling:'正在取消',validating:'独立校验',completed:'已完成',cancelled:'已取消',error:'失败'};
const active=()=>['preparing','running','pausing','paused','resuming','cancelling','validating'].includes(phase);
function notice(text:string,kind=''){const el=$('notice');el.textContent=text;el.className='notice '+kind;}
function updateControls(){
  const busy=active();document.body.classList.toggle('busy',busy);
  document.querySelectorAll<HTMLInputElement|HTMLButtonElement>('.sidebar input,.sidebar button').forEach(el=>el.disabled=busy);
  buttons('run').disabled=busy||pool.length>=12;
  buttons('pause').disabled=!['running','paused'].includes(phase);buttons('pause').textContent=phase==='paused'?'▶ 继续':'Ⅱ 暂停';
  buttons('cancel').disabled=!['running','paused'].includes(phase);
  buttons('reset').disabled=['preparing','pausing','resuming','cancelling','validating'].includes(phase);
  buttons('reset').textContent=busy?'取消并重置':'重置视图';
  $('status').textContent=statusNames[phase];$('status-dot').className='dot '+(phase==='running'?'running':phase==='error'?'error':'');
  if(busy)$('view-title').textContent='当前运行 · '+statusNames[phase];
  const rec=selected?.payload;buttons('export-json').disabled=!selected?.envelope;buttons('export-csv').disabled=!rec;
  buttons('import').disabled=busy||pool.length>=12;
  const history=displayHistory();const canReplay=!busy&&history.length>1&&mode!=='tunnel';
  $<HTMLInputElement>('replay').disabled=!canReplay;buttons('play').disabled=!canReplay;
  if(pool.length>=12&&!busy)notice('数据池已满（12条）。请导出记录后刷新页面，当前记录不会被静默丢弃。');
}
type FieldDef=[string,string,number,number,number,string];
const environment:FieldDef[]=[['duration','时长',1,120,1,'s'],['initialSpeed','初始速度',0,50,1,'m/s'],['density','空气密度',.8,1.5,.005,'kg/m³'],['headwind','逆风速度',0,30,1,'m/s'],['grade','坡度 rise/run',-.15,.15,.01,'1']];
const powerFields:FieldDef[]=[['mass','裸车质量',600,3000,10,'kg'],['wheelInertia','轮组总转动惯量',0,30,.5,'kg·m²'],['wheelRadius','滚动半径',.2,.5,.01,'m'],['torque','电机转矩上限',0,1000,10,'N·m'],['power','电机功率上限',0,500000,1000,'W'],['ratio','固定传动比',2,15,.1,'1'],['efficiency','传动效率',.5,1,.01,'1'],['friction','抓地系数 μ',.2,1.4,.05,'1'],['rolling','滚阻系数',0,.04,.001,'1'],['cd','车体 Cd',0,.8,.01,'1'],['frontalArea','迎风面积',1,4,.05,'m²']];
function getPath(path:string):unknown{return path.split('.').reduce<unknown>((value,k)=>(value as Record<string,unknown>)[k],draft);}
function setPath(path:string,value:unknown){const parts=path.split('.');const last=parts.pop()!;const obj=parts.reduce<unknown>((o,k)=>(o as Record<string,unknown>)[k],draft) as Record<string,unknown>;obj[last]=value;}
function field(def:FieldDef,prefix=''):string{const [key,label,min,max,step,unit]=def,path=prefix+key;return `<div class="field"><label for="f-${path}">${label}</label><input id="f-${path}" data-path="${path}" type="number" min="${min}" max="${max}" step="${step}" value="${getPath(path)}" required><span class="unit">${unit}</span></div>`;}
function renderFields(){
  $('environment-fields').innerHTML=environment.map(d=>field(d)).join('')+'<p class="tiny">固定求解 dt 0.01 s / 输出 0.05 s<br>仅顺车轴逆风；无侧风、反向来流。</p>';
  let html='<details class="field-group" open><summary>动力 / 车身 / 轮胎</summary>'+powerFields.map(d=>field(d,editCar+'.')).join('')+'</details>';
  for(const [name,title] of [['rear','尾翼 · 1片'],['side','侧翼 · 左右各1片']] as const){
    const prefix=editCar+'.'+name+'.';
    const defs:FieldDef[]=[['area',name==='side'?'每片翼面积':'翼面积',.02,name==='side'?.3:1,.01,'m²'],['span','每片展长',name==='side'?.2:.5,name==='side'?1:2,.05,'m'],['angleDeg','下压安装角',0,12,1,'deg']];
    html+=`<details class="field-group" open><summary>${title}</summary><label class="check-field"><input type="checkbox" data-path="${prefix}enabled" ${getPath(prefix+'enabled')?'checked':''}>启用翼面</label>`+defs.map(d=>field(d,prefix)).join('')+'</details>';
  }
  $('vehicle-fields').innerHTML=html;
  for(const id of ['A','B'])buttons('edit-'+id).classList.toggle('selected',id===editCar);
  document.querySelectorAll<HTMLInputElement>('[data-path]').forEach(el=>el.addEventListener('change',()=>{
    if(active())return;
    setPath(el.dataset.path!,el.type==='checkbox'?el.checked:el.value===''?NaN:Number(el.value));
    try{validateConfig(draft);notice(selected?'草稿参数已修改；当前仍显示所选冻结记录。点击生成以运行新配置。':'草稿已更新；所有参数来源 assumed。');if(!selected)renderView();}
    catch(e){notice(String(e),'error');}
  }));updateControls();
}
function displayConfig():Config{return frozen&&active()?frozen:selected?.payload?.config??draft;}
function displayHistory():PairSample[]{return active()?live:selected?selected.payload?.samples??[]:live;}
function currentPair():PairSample|null{const history=displayHistory();return history.length?history[Math.min(cursor,history.length-1)]!:null;}
function windPair(config:Config,speed=windSpeed):{config:Config;pair:PairSample}{
  const c=structuredClone(config);c.initialSpeed=speed;c.headwind=0;
  // Rendering DTO for an anchored body: never exported as a solver time-history sample.
  const sample=(id:'A'|'B'):Sample=>{const f=aeroForces(c,c[id],speed),normalForce=vehicleMass(c[id])*G+f.downforce;return {...initialState(c),t:0,acceleration:0,driveForce:0,contactForce:0,drag:f.drag,downforce:f.downforce,rollingForce:0,gradeForce:0,normalForce,gripLimit:c[id].friction*normalForce,wheelPower:0,sourcePower:0,energyResidual:0,holdForce:f.drag,airSpeed:speed};};
  return {config:c,pair:{A:sample('A'),B:sample('B')}};
}
function fmt(value:number,digits=2):string{return value.toFixed(digits);}
function metric(label:string,a:number,b:number,digits=2,small=false){return `<div class="metric"><div class="metric-label">${label}</div><div class="metric-values ${small?'small':''}"><span class="a-color">${fmt(a,digits)}</span><span class="b-color">${fmt(b,digits)}</span></div></div>`;}
function renderView(){
  const config=displayConfig(),history=displayHistory();let pair=currentPair();
  $('visual-panel').hidden=mode==='data';$('data-panel').hidden=mode!=='data';
  try{validateConfig(config);}catch(e){notice('草稿参数无效，预览保留上一有效状态；尚未运行。'+String(e),'error');updateControls();return;}
  const p=selected?.payload;
  $('identity').textContent=p&&!active()?`${p.runId.slice(0,13)} · config ${p.configHash.slice(0,12)} · ${p.model}`:runId&&active()?`${runId.slice(0,13)} · 参数已冻结 · ${MODEL}`:`${MODEL} · RK4 · 固定 dt 0.01 s`;
  $('view-title').textContent=active()?'当前运行 · '+statusNames[phase]:selected?selected.label+' · '+({accepted:'工程接受',quarantined:'隔离审查',rejected:'拒绝'}[selected.verdict.status]):'新实验草稿';
  $('visual-panel').hidden=mode==='data';$('data-panel').hidden=mode!=='data';
  $('tunnel-controls').hidden=mode!=='tunnel';$('charts').hidden=mode==='tunnel';$('replay-bar').hidden=mode==='tunnel';
  if(mode==='tunnel'){
    try{const wind=windPair(config);pair=wind.pair;scene.update(wind.config,pair,'tunnel',[]);}catch(e){notice(String(e),'error');}
    $('scene-mode').textContent=`固定车体 / 来流 ${windSpeed.toFixed(1)} m/s`;
    $('scene-note').textContent='烟线为解析示意 · 力矢量偏置示意，1 m = 1000 N · 无压力场 / 非 CFD';
    $('telemetry-title').innerHTML='气动力估算 <span>assumed → estimated</span>';
  }else if(mode!=='data'){
    scene.update(config,pair,mode,history.slice(0,cursor+1));
    $('scene-mode').textContent=mode==='trajectory'?'直线历史位置 / 无横向动力学':'同步对比 / 真实位置差';
    $('scene-note').textContent='A/B 车道仅显示偏移 ±2.2 m；纵向差值不放大。力矢量偏置示意，1 m = 1000 N。';
    $('telemetry-title').innerHTML='瞬时状态 <span>SI</span>';
  }
  if(pair){
    const a=pair.A,b=pair.B;
    $('metrics').innerHTML=mode==='tunnel'?metric('阻力 / N',a.drag,b.drag,1)+metric('下压力 / N',a.downforce,b.downforce,1)+metric('动态压强 q / Pa',.5*config.density*windSpeed**2,.5*config.density*windSpeed**2,1,true)+metric('总等效 CdA / m²',aeroForces(config,config.A,0).cdA,aeroForces(config,config.B,0).cdA,4,true)+metric('总质量 / kg',vehicleMass(config.A),vehicleMass(config.B),1,true):metric('车速 / m/s',a.v,b.v)+metric('行驶距离 / m',a.x,b.x)+metric('空气阻力 / N',a.drag,b.drag,1,true)+metric('下压力 / N',a.downforce,b.downforce,1,true)+metric('加速度 / m/s²',a.acceleration,b.acceleration,3,true);
    $('delta-summary').textContent=`Δv ${fmt(b.v-a.v,4)} m/s · Δx ${fmt(b.x-a.x,4)} m`;
    $('cursor-time').textContent=fmt(a.t,2)+' s';
  }else{$('metrics').innerHTML=metric('车速 / m/s',0,0)+metric('总质量 / kg',vehicleMass(config.A),vehicleMass(config.B),1,true);$('cursor-time').textContent='0.00 s';$('delta-summary').textContent='Δv 0.0000 m/s · Δx 0.0000 m';}
  const slider=$<HTMLInputElement>('replay');slider.max=String(Math.max(0,history.length-1));slider.value=String(cursor);
  $('sample-count').textContent=`${history.length} 对记录点 · 输出间隔 ${config.sampleDt} s`;
  const last=history.at(-1);$('progress').textContent=last?`${fmt(last.A.t,2)} / ${config.duration.toFixed(0)} s · ${history.length} 对样本`:'等待新运行';
  if(mode!=='tunnel'&&mode!=='data')drawCharts(history,config.duration,pair?.A.t??0);
  updateControls();
}
function drawChart(canvas:HTMLCanvasElement,series:{color:string;data:{x:number;y:number}[]}[],duration:number,mark:number,symmetric=false){
  const rect=canvas.getBoundingClientRect();if(rect.width<1)return;
  const dpr=window.devicePixelRatio||1;canvas.width=Math.round(rect.width*dpr);canvas.height=Math.round(rect.height*dpr);
  const ctx=canvas.getContext('2d')!;ctx.scale(dpr,dpr);const w=rect.width,h=rect.height,L=45,R=13,T=10,B=26;
  const values=series.flatMap(s=>s.data.map(p=>p.y));let lo=0,hi=Math.max(1,...values);
  if(symmetric){const extent=Math.max(.01,...values.map(Math.abs));lo=-extent*1.15;hi=extent*1.15;}else hi*=1.12;
  const sx=(x:number)=>L+x/duration*(w-L-R),sy=(y:number)=>h-B-(y-lo)/(hi-lo)*(h-T-B);
  ctx.font='9px Segoe UI';ctx.lineWidth=1;ctx.textAlign='right';ctx.textBaseline='middle';
  for(let i=0;i<=4;i++){const y=lo+(hi-lo)*i/4,py=sy(y);ctx.strokeStyle='#233345';ctx.beginPath();ctx.moveTo(L,py);ctx.lineTo(w-R,py);ctx.stroke();ctx.fillStyle='#70869c';ctx.fillText(symmetric?y.toFixed(Math.abs(hi)<.1?3:2):y.toFixed(0),L-8,py);}
  ctx.textAlign='center';for(let i=0;i<=5;i++){const x=duration*i/5;ctx.fillStyle='#70869c';ctx.fillText(x.toFixed(duration<10?1:0)+' s',sx(x),h-10);}
  if(symmetric){ctx.strokeStyle='#577086';ctx.beginPath();ctx.moveTo(L,sy(0));ctx.lineTo(w-R,sy(0));ctx.stroke();}
  for(const s of series){ctx.strokeStyle=s.color;ctx.lineWidth=1.7;ctx.beginPath();s.data.forEach((p,i)=>{if(i===0)ctx.moveTo(sx(p.x),sy(p.y));else ctx.lineTo(sx(p.x),sy(p.y));});ctx.stroke();}
  ctx.setLineDash([3,4]);ctx.strokeStyle='#66869b';ctx.beginPath();ctx.moveTo(sx(mark),T);ctx.lineTo(sx(mark),h-B);ctx.stroke();ctx.setLineDash([]);
  if(!values.length){ctx.fillStyle='#526c83';ctx.textAlign='center';ctx.fillText('等待实际求解样本',w/2,h/2);}
}
function drawCharts(history:PairSample[],duration:number,t:number){
  drawChart($<HTMLCanvasElement>('speed-chart'),[{color:'#51d4d0',data:history.map(p=>({x:p.A.t,y:p.A.v}))},{color:'#ffa95d',data:history.map(p=>({x:p.B.t,y:p.B.v}))}],duration,t);
  drawChart($<HTMLCanvasElement>('delta-chart'),[{color:'#bd9af1',data:history.map(p=>({x:p.A.t,y:p.B.v-p.A.v}))}],duration,t,true);
}
function stopPlayback(){clearInterval(playTimer);playTimer=undefined;buttons('play').textContent='▷ 回放';}
function renderPool(){
  $('pool-count').textContent=String(pool.length);const filter=$<HTMLSelectElement>('pool-filter').value;
  const tbody=$('pool-body');tbody.replaceChildren();
  for(const item of pool.filter(i=>filter==='all'||i.verdict.status===filter)){
    const tr=document.createElement('tr');if(item===selected)tr.classList.add('selected');const p=item.payload,last=p?.samples.at(-1);
    const cols=[item.label,({accepted:'已接受',quarantined:'已隔离',rejected:'已拒绝'})[item.verdict.status],last?`${last.A.t.toFixed(2)} s / ${p!.samples.length}对`:'不可用',last?fmt(last.B.v-last.A.v,4)+' m/s':'—',p?.configHash.slice(0,12)??'—'];
    cols.forEach((text,i)=>{const td=document.createElement('td');if(i===1){const span=document.createElement('span');span.className='status-badge '+item.verdict.status;span.textContent=text;td.append(span);}else td.textContent=text;if(i===0){const small=document.createElement('small');small.textContent=p?.runId.slice(0,20)??item.verdict.checks.find(c=>!c.passed)?.detail.slice(0,55)??'';td.append(small);}tr.append(td);});
    const td=document.createElement('td'),button=document.createElement('button');button.textContent=item===selected?'已选择':'查看 / 选择';button.disabled=active();button.addEventListener('click',()=>{stopPlayback();selected=item;phase=item.verdict.status==='rejected'?'error':item.payload?.completion==='cancelled'?'cancelled':'completed';cursor=Math.max(0,(item.payload?.samples.length??1)-1);live=[];frozen=null;renderPool();renderView();if(item.verdict.status==='rejected')notice('该记录被拒绝，不能作为车辆计算结果。查看下方检查原因。','error');else notice(item.verdict.status==='accepted'?'已选择冻结记录；工程检查通过，科学状态仍 unvalidated。':'当前为隔离的部分记录，不是完成结果。');});td.append(button);tr.append(td);tbody.append(tr);
  }
  if(!tbody.children.length){const tr=document.createElement('tr'),td=document.createElement('td');td.colSpan=6;td.className='empty-row';td.textContent=pool.length?'当前筛选条件下无记录。':'尚无记录。点击“生成并校验”开始第一个实验。';tr.append(td);tbody.append(tr);}
  $('check-list').replaceChildren();
  $('selection-detail').textContent=selected?.payload?`${selected.label} · ${selected.payload.completion} · config SHA256 ${selected.payload.configHash} · 完整包 SHA256 ${selected.envelope?.sha256}。历史 review 仅作说明，导入必重新复算。`:selected?'该记录未满足准入合同，保留拒绝原因；不可绘制为正常结果。':'尚无所选结果。最多保留12条记录；刷新页面前请导出。';
  for(const c of selected?.verdict.checks??[]){const row=document.createElement('div');row.className='check '+(c.passed?'':'failed');for(const [tag,text,cls] of [['span',c.passed?'✓':'×','mark'],['code',c.code,''],['span',c.detail,'']]){const el=document.createElement(tag!);el.textContent=text!;el.className=cls!;row.append(el);}$('check-list').append(row);}
  updateControls();
}
async function verify(envelope:Envelope):Promise<Verdict>{
  const response=await fetch('/api/validate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(envelope)});
  const data=await response.json();if(!response.ok)throw new Error(data.error??`校验HTTP ${response.status}`);
  if(!['accepted','quarantined','rejected'].includes(data.status)||!Array.isArray(data.checks))throw new Error('校验服务协议错误');return data as Verdict;
}
async function ingest(envelope:Envelope,label:string,token:number):Promise<void>{
  const quick=await inspectEnvelope(envelope);let verdict=quick.verdict;
  if(verdict.status!=='rejected'){
    try{verdict=await verify(envelope);}catch(e){verdict={status:'quarantined',checks:[...quick.verdict.checks,{code:'python_reference',passed:false,detail:'独立复算未完成：'+String(e)}]};}
  }
  if(token!==generation)return;
  const item:Item={id:crypto.randomUUID(),label,envelope:{...envelope,review:verdict},payload:verdict.status==='rejected'?null:quick.payload,verdict};pool.unshift(item);selected=item;cursor=Math.max(0,(item.payload?.samples.length??1)-1);
  phase=verdict.status==='rejected'?'error':item.payload?.completion==='cancelled'?'cancelled':'completed';
  notice(verdict.status==='accepted'?'已接受：完整记录、物理恒等式及 Python 独立轨迹复算通过。科学状态仍 unvalidated。':verdict.status==='quarantined'?'已隔离：取消的部分记录或独立复算未完成；不得当作完成结果。':'已拒绝：数据未满足准入合同，请在数据池查看原因。',verdict.status==='accepted'?'success':verdict.status==='rejected'?'error':'');
  renderPool();renderView();
}
async function finish(completion:'completed'|'cancelled'){
  const token=generation,c=structuredClone(frozen!),samples=live.slice(),id=runId;
  worker?.terminate();worker=null;phase='validating';updateControls();notice('正在执行快速检查与 Python 独立全轨迹复算…');
  try{const envelope=await makeEnvelope(c,samples,id,completion);if(token!==generation)return;await ingest(envelope,completion==='completed'?'本地运行 '+new Date().toLocaleTimeString():'取消记录 '+new Date().toLocaleTimeString(),token);}
  catch(e){if(token!==generation)return;phase='error';notice('记录失败：'+String(e),'error');updateControls();}
  if(token===generation&&resetRequested){resetRequested=false;clearView();}
}
async function startRun(){
  if(active()||pool.length>=12)return;
  try{validateConfig(draft);}catch(e){notice(String(e),'error');return;}
  stopPlayback();resetRequested=false;generation++;const token=generation;phase='preparing';selected=null;live=[];cursor=0;frozen=structuredClone(draft);runId=crypto.randomUUID();updateControls();
  const configHash=await hash(canonical(frozen));if(token!==generation)return;
  worker=new Worker(new URL('./solver-worker.js',import.meta.url),{type:'module'});
  worker.onmessage=(event:MessageEvent)=>{
    const m=event.data;if(m.clientIdentity!=='legacy-ts-demo'||m.generation!==generation||m.runId!==runId)return;
    if(m.type==='started'||m.type==='sample'){live.push(m.sample as PairSample);cursor=live.length-1;if(m.type==='started'){phase='running';notice('配置已冻结 '+configHash.slice(0,12)+'。计算时钟由固定步求解器控制；窗口帧率不改变结果。');}renderView();}
    else if(m.type==='paused'){phase='paused';notice('求解器已在记录边界暂停；科学时间与样本数保持不变。');updateControls();}
    else if(m.type==='resumed'){phase='running';notice('从原求解状态继续；未重新初始化。');updateControls();}
    else if(m.type==='completed'||m.type==='cancelled'){void finish(m.type==='completed'?'completed':'cancelled');}
    else if(m.type==='error')failRun(String(m.message));
  };
  worker.onerror=e=>{if(token===generation)failRun(e.message);};
  worker.postMessage({type:'start',config:frozen,runId,generation});renderPool();renderView();
}
function failRun(message:string){
  worker?.terminate();worker=null;phase='error';generation++;resetRequested=false;
  const item:Item={id:crypto.randomUUID(),label:'求解失败',envelope:null,payload:null,verdict:{status:'rejected',checks:[{code:'solver',passed:false,detail:message+`；已产生${live.length}对前缀样本，未作为完成记录提交`}]}};
  pool.unshift(item);selected=item;live=[];frozen=null;cursor=0;notice('求解失败：'+message,'error');renderPool();renderView();
}
function clearView(){stopPlayback();worker?.terminate();worker=null;generation++;resetRequested=false;phase='idle';selected=null;live=[];frozen=null;cursor=0;runId='';notice('视图已重置；数据池中的记录保留，草稿参数保留。');renderPool();renderView();}
function download(text:string,name:string,type:string){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
buttons('run').addEventListener('click',()=>void startRun());
buttons('pause').addEventListener('click',()=>{if(phase==='running'){phase='pausing';worker?.postMessage({type:'pause'});}else if(phase==='paused'){phase='resuming';worker?.postMessage({type:'resume'});}updateControls();});
buttons('cancel').addEventListener('click',()=>{if(['running','paused'].includes(phase)){phase='cancelling';worker?.postMessage({type:'cancel'});updateControls();}});
buttons('reset').addEventListener('click',()=>{if(['running','paused'].includes(phase)){resetRequested=true;phase='cancelling';worker?.postMessage({type:'cancel'});updateControls();}else if(!active())clearView();});
for(const id of ['A','B'] as const)buttons('edit-'+id).addEventListener('click',()=>{editCar=id;renderFields();});
buttons('copy-A').addEventListener('click',()=>{if(active())return;draft.B=structuredClone(draft.A);renderFields();if(!selected)renderView();notice('已复制 A 的全部参数到 B；可用相同配置验证两车结果重合。');});
document.querySelectorAll<HTMLButtonElement>('[data-mode]').forEach(el=>el.addEventListener('click',()=>{stopPlayback();mode=el.dataset.mode as Mode;document.querySelectorAll('[data-mode]').forEach(b=>b.classList.toggle('active',b===el));renderPool();renderView();}));
$<HTMLInputElement>('replay').addEventListener('input',event=>{stopPlayback();cursor=Number((event.target as HTMLInputElement).value);renderView();});
buttons('play').addEventListener('click',()=>{if(playTimer){stopPlayback();return;}const history=displayHistory();if(cursor>=history.length-1)cursor=0;buttons('play').textContent='Ⅱ 回放';playTimer=setInterval(()=>{cursor++;if(cursor>=history.length-1){cursor=Math.max(0,history.length-1);stopPlayback();}renderView();},displayConfig().sampleDt*1000);});
$('pool-filter').addEventListener('change',renderPool);
buttons('export-json').addEventListener('click',()=>{if(selected?.envelope)download(JSON.stringify(selected.envelope,null,2),`${selected.payload?.runId??'rejected'}.workbench.json`,'application/json');});
buttons('export-csv').addEventListener('click',()=>{if(selected?.payload)download(toCsv(selected.payload),`${selected.payload.runId}.samples.csv`,'text/csv;charset=utf-8');});
buttons('import').addEventListener('click',()=>$<HTMLInputElement>('file-input').click());
$<HTMLInputElement>('file-input').addEventListener('change',async event=>{
  const input=event.target as HTMLInputElement,file=input.files?.[0];input.value='';if(!file||active()||pool.length>=12)return;
  stopPlayback();generation++;const token=generation;phase='validating';selected=null;live=[];frozen=null;cursor=0;updateControls();notice('正在重载并重新检查；不信任文件中历史 review。');
  try{if(file.size>26000000)throw new Error('导入文件超过26MB限制');const text=await file.text();if(token!==generation)return;await ingest(JSON.parse(text),file.name,token);}
  catch(e){if(token!==generation)return;phase='error';const item:Item={id:crypto.randomUUID(),label:file.name,envelope:null,payload:null,verdict:{status:'rejected',checks:[{code:'import',passed:false,detail:String(e)}]}};pool.unshift(item);selected=item;live=[];notice('导入被拒绝：'+String(e),'error');renderPool();renderView();}
});
$<HTMLInputElement>('tunnel-speed').addEventListener('change',event=>{const value=Number((event.target as HTMLInputElement).value);if(!Number.isFinite(value)||value<0||value>80){notice('风洞来流必须在0–80 m/s范围内。','error');return;}windSpeed=value;renderView();});
buttons('export-tunnel').addEventListener('click',async()=>{
  const config=structuredClone(displayConfig());validateConfig(config);const sha=await hash(canonical(config));
  const rows=[`# model=${MODEL};type=steady-aero-scan;input=assumed;output=estimated;scientificStatus=unvalidated;configSha256=${sha};frame=RH_X_FORWARD_Y_LEFT_Z_UP;headwind_override=0;not_CFD`,`# frozen_config=${canonical(config)}`,'airSpeed[m/s],vehicle,dynamicPressure[Pa],drag[N],downforce[N],equivalentCdA[m^2],totalMass[kg]'];
  for(let v=0;v<=80;v+=2){const wind=windPair(config,v);const q=.5*config.density*v*v;for(const id of ['A','B'] as const){const s=wind.pair[id];const p=config[id];rows.push([v,id,q,s.drag,s.downforce,aeroForces(wind.config,p,v).cdA,vehicleMass(p)].join(','));}}
  download(rows.join('\n')+'\n','steady-aero-'+sha.slice(0,12)+'.csv','text/csv;charset=utf-8');notice('已导出独立来流扫描：共享气动公式、冻结配置及来源随CSV保留；不属于CFD结果。');
});
window.addEventListener('resize',()=>renderView());
window.addEventListener('beforeunload',event=>{if(active()||pool.length){event.preventDefault();}});
renderFields();renderPool();renderView();
void fetch('/api/health').then(r=>r.json()).then(h=>{$('service').textContent=`${h.node} · ${h.python} · 本地复算就绪`;}).catch(()=>{$('service').textContent='本地复算服务不可用';notice('本地服务不可用，生成结果将不能被接受。','error');});
}

function element(id: string): HTMLElement {
  const value = document.getElementById(id);
  if (!value) throw new NativeError('MissingValue', 'Missing UI element: ' + id);
  return value;
}
function button(id: string): HTMLButtonElement {
  const value = element(id);
  if (!(value instanceof HTMLButtonElement)) throw new NativeError('InvalidType', 'Expected a button: ' + id);
  return value;
}
function message(value: unknown): string { return value instanceof Error ? value.message : String(value); }

async function nativeMain(): Promise<void> {
  document.body.classList.add('native-client');
  const scene = new VehicleScene(element('scene'));
  const geometryAbort=new AbortController();
  let canonicalReady=false;
  let geometryError:string|undefined,forceReadbackError:string|undefined;
  let forceFrame:{identity:string;overlay:NativeForceOverlay}|null=null;
  let appliedForces:{tools:ReturnType<VehicleScene['inspection']>;overlay:NativeForceOverlay|null}|null=null;
  const displayHost=document.createElement('section');element('replay-bar').before(displayHost);
  const displayPanel=new NativeScenePanel(displayHost,scene,element('scene'));
  const forceControls=document.createElement('fieldset');
  forceControls.className='native-display-actions';
  const forceLegend=document.createElement('legend');
  forceLegend.textContent='原生力箭头 · 各类独立比例';
  forceControls.append(forceLegend);
  const forceToggles=Object.entries(NATIVE_FORCE_DISPLAY).map(([name,style])=>{
    const input=document.createElement('input');
    input.type='checkbox';input.id='native-force-'+style.category;input.checked=true;input.disabled=true;
    const label=document.createElement('label');
    label.append(input,document.createTextNode(' '+style.label+' '+style.scaleMPerN+' m/N'));
    forceControls.append(label);
    input.addEventListener('change',()=>{
      if(!canonicalReady)return;
      for(const id of ['A','B'] as const)scene.inspection(id).setNativeForceVisible(name,input.checked);
      displayPanel.refreshNativeState();
    },{signal:geometryAbort.signal});
    return {name,input};
  });
  element('scene').parentElement?.after(forceControls);
  const timing=globalThis.nativeQaTimingEnabled?(globalThis.nativeQaTiming=new NativeTiming()):undefined;
  const client = new NativeClient('',fetch,timing);
  let store: SessionStore | null = null, panel: ConfigurationPanel | null = null, view: NativeRun | null = null;
  let catalog: PhysicsCatalog | null = null, catalogError = '', connection = 'connecting', error = '';
  let busy = false, disposed = false, cursor = 0, selectedGeneration: number | null = null, epoch = 0;
  if(globalThis.nativeQaDeferredObserverEnabled)globalThis.nativeQaGetAcceptedView=()=>disposed?null:view;
  let missingRunId: string | null = null, timer: ReturnType<typeof setTimeout> | undefined, painted = '', availability = '';
  const toolbar = button('run').parentElement;
  if (!toolbar) throw new NativeError('MissingValue', 'Native toolbar missing');
  for (const id of ['pause','cancel','reset']) button(id).hidden = true;
  button('run').textContent = '创建原生运行';
  const controlsHost = document.createElement('div'); controlsHost.id = 'native-run-controls'; toolbar.append(controlsHost);
  const reconnect = document.createElement('button'); reconnect.id = 'native-reconnect'; reconnect.textContent = '重新连接（只读）';
  const newExperiment = document.createElement('button'); newExperiment.id = 'native-new-experiment'; newExperiment.textContent = '新实验（保留历史）';
  const legacy = document.createElement('a'); legacy.href = '/?client=legacy'; legacy.textContent = '历史 TS 演示'; legacy.className = 'text-button';
  toolbar.append(reconnect,newExperiment,legacy);
  document.querySelector('.vehicle-controls')?.setAttribute('hidden','');
  const configHeading = element('environment-fields').previousElementSibling;
  if (configHeading) configHeading.textContent = '配置、场景与来源';
  const project = document.querySelector('.project-title h2'); if (project) project.textContent = '原生持久实验';
  const detail = document.querySelector('.project-title p'); if (detail) detail.textContent = '配置核验不创建运行；显式创建后由原生控制启动。';
  const scope = document.querySelector('.scope-note'); if (scope) scope.textContent = '物理来自 C++ 已提交样本；来源、有效域与缺失原因按原生读回。执行完成不代表科学验证。';
  const provenanceFooter=document.querySelector('footer span:nth-child(2)');if(provenanceFooter)provenanceFooter.textContent='来源见冻结配置 / 原始字段 · 执行完成不等于科学验证';
  element('charts').hidden = true; element('tunnel-controls').hidden = true;
  document.querySelectorAll('[data-mode="trajectory"], [data-mode="tunnel"]').forEach(node=>node.setAttribute('hidden',''));
  element('scene-mode').textContent = '共享外形示意 · 等待原生场景接入';
  element('scene-note').textContent = '静态外形不提供物理测量；原生场景与空间点接入待确认。';
  const telemetryHost = document.createElement('div'); telemetryHost.id = 'native-telemetry';
  const oldTelemetry = document.querySelector('.visual-layout > .telemetry'); oldTelemetry?.replaceWith(telemetryHost);
  const physicsHost = document.createElement('section'); physicsHost.id = 'native-physics'; element('visual-panel').append(physicsHost);
  const frozenDetails=document.createElement('details'),frozenTitle=document.createElement('summary'),frozenReadback=document.createElement('pre');
  frozenTitle.textContent='当前记录的原生冻结配置（只读）';frozenReadback.id='native-frozen-configuration';frozenReadback.className='native-raw';
  frozenDetails.append(frozenTitle,frozenReadback);physicsHost.before(frozenDetails);
  const pointStatus = document.createElement('output'); pointStatus.id = 'native-point-status'; pointStatus.setAttribute('role','status');
  physicsHost.before(pointStatus);
  const generationLabel = document.createElement('label'); generationLabel.textContent = '显示记录代 ';
  const generationSelect = document.createElement('select'); generationSelect.id = 'native-generation'; generationSelect.setAttribute('aria-label','显示记录代');
  generationLabel.append(generationSelect); element('replay-bar').prepend(generationLabel);
  button('play').hidden = true; button('export-json').disabled = true; button('export-csv').disabled = true;
  button('import').textContent = '旧格式独立复算'; button('import').onclick=()=>{location.href='/?client=legacy';};
  element('pool-filter').hidden = true;
  const method = document.querySelector('#data-panel > .method'); if (method) method.textContent = 'Python 保存精确 native P / B / ACK 与历代日志；浏览器只保存运行引用和已确认边界。原始 durable=false 与服务持久 ACK 分开。刷新、选择和断线均不提交命令。';
  const headings = element('pool-body').closest('table')?.querySelectorAll('thead th');
  ['运行 / 代','数据来源','提交边界','原生模型','配置摘要','操作'].forEach((value,index)=>{const th=headings?.[index];if(th)th.textContent=value;});
  const histories = new TelemetryHistories();
  const exportHost=document.createElement('section');exportHost.id='native-export';telemetryHost.after(exportHost);
  const exportPanel=new NativeExportPanel(exportHost,client);
  button('export-json').hidden=true;button('export-csv').hidden=true;
  const controls = new NativeRunControls(controlsHost,client,next=>{
    const started=timing?.now()??0;
    try{
    if(!store)throw new NativeError('MissingValue','SessionStore must accept before GUI history binding');
    histories.accept(store,next);
    const old=view, follow=selectedGeneration===null&&cursor===Math.max(0,(old?.samples.length??0)-1);
    view=next;
    if (old?.job.runId!==next.job.runId || old?.job.status?.generation!==next.job.status?.generation) { selectedGeneration=null;cursor=0; }
    if (follow) cursor=Math.max(0,next.samples.length-1);
    connection='connected';error='';missingRunId=null;forceReadbackError=undefined;render();schedule();
    }finally{if(timing)timing.record('render.accepted',started,timing.scope('product-refresh',next.job.runId,
      next.job.runId,next.job.status?.generation,next.job.status?.lastCommandSequence));}
  },timing);
  displayHost.addEventListener('native-display-ready',()=>{painted='';render();},{signal:geometryAbort.signal});
  function displayed(): NativeRun | null {
    if (!view || selectedGeneration===null || selectedGeneration===view.job.status?.generation) return view;
    const history=view.history?.find(h=>h.generation===selectedGeneration),s=view.job.status;
    return history&&s?{...view,job:{...view.job,status:{...s,generation:history.generation,
      acceptedStep:history.samples.at(-1)?.acceptedStep??0,committedStep:history.samples.at(-1)?.acceptedStep??0}},samples:history.samples}:null;
  }
  function live(): boolean { return !!view&&['queued','ready','running','paused'].includes(view.job.state); }
  function setAvailability(value: ConfigurationAvailability): void {
    const key=JSON.stringify(value);if(panel&&key!==availability){availability=key;panel.setAvailability(value);}
  }
  function syncNativeForces(overlay:NativeForceOverlay|null):void {
    for(const {name,input} of forceToggles)
      input.disabled=!overlay||![...overlay.A,...overlay.B].some(force=>force.name===name&&force.kind==='available');
    if(!canonicalReady)return;
    const tools=scene.inspection('A');
    if(appliedForces?.tools===tools&&appliedForces.overlay===overlay)return;
    for(const id of ['A','B'] as const){
      scene.setNativeForces(id,overlay?.[id]??[]);
      for(const {name,input} of forceToggles)scene.inspection(id).setNativeForceVisible(name,input.checked);
    }
    appliedForces={tools,overlay};
    displayPanel.refreshNativeState();
  }
  function forceSceneUnavailableReason():string|undefined {
    const readbackError=forceReadbackError??(controls.outcomeUncertain?controls.error:undefined);
    if(readbackError)return '等待确认原生运行读回 · '+readbackError;
    if(!canonicalReady)return geometryError??'等待工程几何准入。';
  }
  function selectPoint(selection: NativePointSelection | null): void {
    const unavailable=forceSceneUnavailableReason();
    const highlight=selection&&!unavailable;
    scene.setNativePoint(highlight?{side:selection.side,worldPointM:selection.pointM,name:selection.quantity,sourceIdentity:selection.runId+'/g'+selection.generation+'/step'+selection.acceptedStep}:null);
    pointStatus.textContent=selection?'原生参考点 '+selection.point+' · '+selection.frame+' · world '+JSON.stringify(selection.pointM)+' m；A/B 车道偏移仅显示。':
      unavailable?'场景力箭头和参考点高亮不可用 · '+unavailable:'选择原生力条目查看 frame、作用点与不可用原因。';
    pointStatus.dataset.sceneHighlight=highlight?'native-world-point':'unavailable';
    pointStatus.dataset.pointM=selection?JSON.stringify(selection.pointM):'null';
    displayPanel.refreshNativeState();
  }
  async function loadGeometry(): Promise<void> {
    try{
      const response=await fetch('/assets/native-geometry/bootstrap.json',{cache:'no-store',signal:AbortSignal.any([geometryAbort.signal,AbortSignal.timeout(15000)])});
      if(!response.ok)throw new NativeError('MissingValue','工程几何准入 HTTP '+response.status);
      const bootstrap=object(await response.json()),trust=object(bootstrap.trust),mechanism=object(bootstrap.mechanism),mechanismTrust=object(mechanism.trust);
      if(bootstrap.schema!=='workbench-native-geometry-1'||bootstrap.baseUrl!=='/assets/native-geometry/'||mechanism.url!=='/assets/native-geometry/assembly-manifest.json')
        throw new NativeError('UnknownSchema','工程几何只接受已发布的同源准入接口。');
      await scene.loadCanonicalBody({baseUrl:new URL(bootstrap.baseUrl,location.origin).href,
        trust:{packageHash:text(trust.packageHash),scientificGeometryHash:text(trust.scientificGeometryHash),sourceInputSha256:text(trust.sourceInputSha256)},signal:geometryAbort.signal});
      if(disposed)return;
      canonicalReady=true;
      scene.setInspectionView('perspective');
      document.body.dataset.nativeGeometry=text(trust.packageHash);
      element('scene-mode').textContent='原生工程几何 · native 样本姿态 / 检查';
      element('scene-note').textContent='A/B 为同一准入几何，比较车道仅显示偏移 Y ±2.2 m；有样本时姿态取已接受 native 减缩模型的路径和朝向，缺少姿态的一侧仅为中性静态展示，不代表车辆状态；不表示悬架/俯仰/侧倾解。力箭头取当前帧原生世界矢量。点选高亮集总模型参考点。';
      render();
      await displayPanel.loadDisplay({packageHash:text(trust.packageHash),scientificGeometryHash:text(trust.scientificGeometryHash),sourceInputSha256:text(trust.sourceInputSha256)});
      const assembly=await fetch(mechanism.url,{cache:'no-store',signal:AbortSignal.any([geometryAbort.signal,AbortSignal.timeout(15000)])});
      if(!assembly.ok)throw new NativeError('MissingValue','机构元数据 HTTP '+assembly.status);
      await scene.loadMechanismAssembly(new Uint8Array(await assembly.arrayBuffer()),
        {manifestSha256:text(mechanismTrust.manifestSha256),sourceInputSha256:text(mechanismTrust.sourceInputSha256)});
      painted='';render();
    }catch(value){
      if(disposed)return;
      element('scene-mode').textContent=canonicalReady?'原生工程几何 · 机构数据不可用':'原生工程几何 unavailable';
      element('scene-note').textContent=message(value)+'；保留已确认数据，不替换为 TS 车体或物理。';
      if(!canonicalReady){geometryError=message(value);render();}
    }
  }
  function refreshQtPresentation(shown:NativeRun):void {
    const inputs=Array.from(document.querySelectorAll<HTMLInputElement>('.configuration-panel input[type="number"]'));
    const search=document.querySelector<HTMLInputElement>('[data-field="search"]');
    const parameterState=inputs.map(input=>({field:input.dataset.field,disabled:input.disabled,value:input.value,min:input.min,max:input.max,step:input.step}));
    const draft=panel?.draftIsAdmitted?'草稿与已核验配置一致':'草稿未核验 / 尚未应用；当前记录不变';
    const stateText=element('status').textContent??'';
    const values:Readonly<Record<string,string>>={
      'QTP-0019':shown.samples.at(-1)?.sides.map(side=>side.id+' road '+displayValue(reading(shown,side.id,'motion.speedMps','m/s'))+' / shaft '+displayValue(reading(shown,side.id,'display.shaftSpeedRpm','rpm'))+' / air '+displayValue(reading(shown,side.id,'extended.relativeAirSpeedMps','m/s'))+' / wind '+displayValue(reading(shown,side.id,'configuration.windMps','m/s'))).join(' · ')??'unavailable · 无样本',
      'QTP-0033':element('scene-note').textContent??'',
      'QTP-0034':telemetryHost.querySelector('[data-qt-thermal-legend]')?.textContent??'unavailable · 尚无教学色标元数据',
      'QTP-0037':draft,
      'QTP-0040':'参数搜索 '+(search?.value??'')+' · 显示 '+inputs.filter(input=>!input.closest('.field')?.parentElement?.hidden).length+' 项；只筛选显示，参数值未改变。',
      'QTP-0115':'原生仪表 · '+(shown.job.status?.identity.model??'等待 native 身份')+' / SI',
      'QTP-0292':JSON.stringify(parameterState.map(({field,disabled})=>({field,enabled:!disabled}))),
      'QTP-0293':draft,'QTP-0294':draft,'QTP-0731':draft,'QTP-0732':draft,'QTP-0746':draft,
      'QTP-0739':JSON.stringify(parameterState.map(({field,min,max,step})=>({field,min,max,step}))),
      'QTP-0741':JSON.stringify(parameterState.map(({field,disabled})=>({field,enabled:!disabled}))),
      'QTP-0744':JSON.stringify(parameterState.map(({field,disabled})=>({field,enabled:!disabled}))),
      'QTP-0756':JSON.stringify(Array.from(document.querySelectorAll<HTMLInputElement>('.configuration-panel input[type="checkbox"],#native-scene-panel input[type="checkbox"]')).map(input=>({id:input.id,enabled:!input.matches(':disabled'),checked:input.checked}))),
      'QTP-0760':JSON.stringify(parameterState.map(({field,disabled})=>({field,enabled:!disabled}))),
      'QTP-0287':stateText,'QTP-0288':shown.job.state,'QTP-0718':stateText,'QTP-0719':shown.job.state,
    };
    for(const [id,text]of Object.entries(values)){const row=physicsHost.querySelector<HTMLElement>('[data-qt-row="'+id+'"]');
      for(const cell of Array.from(row?.querySelectorAll('td')??[]).slice(2)){cell.dataset.available='true';cell.dataset.source='shipping UI / current native run';cell.textContent=text;}
    }
  }
  function render(): void {
    if (disposed) return;
    const job=view?.job,s=job?.status,shown=displayed(),samples=shown?.samples??[],sample=samples[cursor];
    controls.setHistorical(selectedGeneration!==null);exportPanel.update({run:view,historical:selectedGeneration!==null,pending:busy||controls.commandPending!==null,uncertain:controls.outcomeUncertain||connection!=='connected'});
    controlsHost.hidden=view===null;
    document.body.dataset.connection=connection;document.body.dataset.runId=job?.runId??'';
    document.body.dataset.generation=String(s?.generation??'');document.body.dataset.committedStep=String(s?.committedStep??'');
    document.body.dataset.lifecycle=job?.state??'none';
    button('run').disabled=busy||connection!=='connected'||!panel?.draftIsAdmitted||live()||controls.outcomeUncertain;
    reconnect.disabled=busy||controls.commandPending!==null;
    newExperiment.disabled=busy||controls.commandPending!==null||(live()&&missingRunId===null&&!controls.outcomeUncertain);
    if (connection!=='connected'||controls.outcomeUncertain||job?.state==='unknown') setAvailability({kind:'unknown',reason:'原生结果未知；保留草稿和历史，先只读连接核对原运行。'});
    else if (busy||controls.commandPending!==null) setAvailability({kind:'busy',reason:'原生边界确认中；禁止并发修改。'});
    else if (live()) setAvailability({kind:'frozen',reason:'当前原生运行拥有冻结配置；重置保留配置，结束后可显式创建新实验。'});
    else setAvailability({kind:'editable'});
    element('status').textContent='连接 '+connection+' · 生命周期（已确认）'+(job?.state??'新实验')+' · 工程 '+(s?.engineeringValidation??'pending')+' · 科学 '+(s?.scientificStatus??'unvalidated');
    element('status-dot').className='dot '+(connection==='error'||job?.state==='unknown'?'error':job?.state==='running'?'running':'');
    element('service').textContent='Node → Python → C++ / 持久日志';
    element('view-title').textContent=selectedGeneration!==null?'历史代 · 只读':'当前原生实验';
    element('identity').textContent=job?job.runId+(s?' · 代 '+s.generation+' · '+s.identity.modelVersion:' · 排队中，尚无 native 身份'):'草稿尚未创建原生运行';
    frozenReadback.textContent=job?JSON.stringify({identity:s?.identity,configuration:job.configuration??null,
      source:job.configuration?'服务实际冻结配置；新实验草稿与当前记录分开。':'unavailable：服务未导出配置，不从草稿补值。'},null,2):'尚未选择原生记录。';
    element('progress').textContent=s?'accepted '+s.acceptedStep+' / committed '+s.committedStep+' / command '+s.lastCommandSequence:'等待显式创建';
    element('sample-count').textContent=samples.length+' 个已提交原生样本 · 精确 P 字节保留';
    element('cursor-time').textContent=sample?String(sample.sides[0]?.motion.timeS)+' s · 代 '+sample.generation+' / step '+sample.acceptedStep:'unavailable';
    const slider=element('replay');if(slider instanceof HTMLInputElement){slider.disabled=!samples.length;slider.max=String(Math.max(0,samples.length-1));slider.value=String(cursor);}
    const generations=view?.history??[];
    generationSelect.replaceChildren();for(const history of generations){const option=document.createElement('option');option.value=String(history.generation);option.textContent='代 '+history.generation+(history.generation===s?.generation?' · 当前':' · 历史只读');generationSelect.append(option);}
    generationSelect.value=String(selectedGeneration??s?.generation??'');generationSelect.disabled=generations.length<2||busy||controls.commandPending!==null;
    const notice=element('notice');notice.className='notice '+(error||controls.error||job?.error?'error':'');
    notice.textContent=error||controls.error||job?.error||'配置核验后，显式创建并启动原生运行。刷新与恢复只读；重置须匹配持久 ACK，历代记录保留。';
    if(controls.outcomeUncertain)notice.textContent+='；已确认前缀保持只读。可只读核对原运行，或显式新实验并保留历史；不会重发命令。';
    const sceneUnavailableReason=forceSceneUnavailableReason();
    const signature=(job?.runId??'')+'/'+sample?.generation+'/'+sample?.acceptedStep+'/'+samples.length+'/'+job?.state+'/'+catalogError+'/'+canonicalReady+'/'+sceneUnavailableReason;
    if(signature!==painted){
      painted=signature;
      if(shown&&sample){
        displayPanel.setPowerSample({A:sourcePowerSample(shown,'A',sample.acceptedStep),B:sourcePowerSample(shown,'B',sample.acceptedStep)});
        displayPanel.setWheelSamples({A:wheelMotionSample(shown,'A',sample.acceptedStep),B:wheelMotionSample(shown,'B',sample.acceptedStep)});
        const observed=histories.forGeneration(shown.job.runId,sample.generation);
        renderTelemetry(telemetryHost,shown,sample.acceptedStep,observed);
        if(canonicalReady)renderNativePoses(scene,sample);
        const nativeFocus=sample.sides.find(side=>side.spatial)?.spatial?.positionM;if(canonicalReady)scene.followNativePosition(nativeFocus??[0,0,0]);
        const identity=nativeForceFrameIdentity(shown,sample);
        if(forceFrame?.identity!==identity)forceFrame={identity,overlay:nativeForceOverlay(shown,sample)};
        const overlay=forceFrame.overlay;
        syncNativeForces(sceneUnavailableReason?null:overlay);
        if(catalog)renderPhysicsPanel(physicsHost,shown,catalog,selectPoint,sample.acceptedStep,observed,overlay,sceneUnavailableReason);
        else {physicsHost.textContent='物理公式 unavailable · '+(catalogError||'等待已发布 catalog');selectPoint(null);}
      }else{
        forceFrame=null;syncNativeForces(null);
        displayPanel.setPowerSample({A:NO_SOURCE_POWER,B:NO_SOURCE_POWER});displayPanel.setWheelSamples({A:NO_WHEEL_MOTION,B:NO_WHEEL_MOTION});
        if(canonicalReady)clearNativeScene(scene);
        telemetryHost.textContent='尚无已提交原生样本；物理量 unavailable。';physicsHost.textContent='创建原生运行后显示实际量、公式与有效域。';selectPoint(null);
      }
    }
    if(shown){const reset=commandAvailability(shown.job.state,'reset',controls.commandPending!==null,controls.outcomeUncertain);
      for(const row of QT_ROWS.filter(row=>row.kind==='reset')){
        const cells=physicsHost.querySelector('[data-qt-row="'+row.id+'"]')?.querySelectorAll('td');
        for(const cell of Array.from(cells??[]).slice(2)){cell.dataset.available=String(reset.enabled&&selectedGeneration===null);
          cell.textContent=selectedGeneration!==null?'历史代只读；不会重置所选历史。':reset.enabled?'显式重置可用；匹配持久 ACK 后切换代，历史保留。':reset.reason;}
      }
    }
    if(shown)refreshQtPresentation(shown);
    const records=store?.records??[];element('pool-count').textContent=String(records.length);element('pool-body').replaceChildren();
    for(const record of records){const tr=document.createElement('tr');
      for(const value of [record.runId+' / 代 '+record.generation,'原生持久 / 只读历史',record.committedStep===null?'等待边界':'step '+record.committedStep,record.identity?.modelVersion??'等待身份',record.identity?.configSha256??'unavailable']){const td=document.createElement('td');td.textContent=value;tr.append(td);}
      const td=document.createElement('td'),choose=document.createElement('button');choose.textContent='读取记录';choose.disabled=busy||controls.commandPending!==null||(live()&&record.runId!==job?.runId);
      choose.onclick=()=>{void selectRecord(record.runId,record.generation);};td.append(choose);tr.append(td);element('pool-body').append(tr);
    }
    element('selection-detail').textContent=view?JSON.stringify({runId:job?.runId,state:job?.state,status:s,displayGeneration:selectedGeneration??s?.generation,
      artifacts:view.artifacts.map(a=>({artifactId:a.artifactId,sha256:a.sha256,bytes:a.bytes.length})),reset:job?.reset}):'记录由 Python 持久保存；浏览器刷新不会创建作业。';
    element('check-list').replaceChildren();if(sample){const pre=document.createElement('pre');pre.className='native-raw';pre.textContent=JSON.stringify(sample,null,2);element('check-list').append(pre);}
  }
  function schedule(): void {
    clearTimeout(timer);
    if(!disposed&&connection==='connected'&&view&&['queued','running'].includes(view.job.state))timer=setTimeout(()=>void refresh(),250);
  }
  function failure(value: unknown): void {connection='error';error=message(value);forceReadbackError=error;clearTimeout(timer);}
  async function refresh(): Promise<void> {
    if(busy||disposed||controls.commandPending!==null)return;
    const id=store?.activeRunId,token=epoch;if(!id){render();return;}
    busy=true;
    try{
      if(controls.current?.job.runId===id){await controls.refresh();}
      else{const next=await client.read(id,view?.job.runId===id?view:null);if(token!==epoch||disposed)return;controls.select(next);}
      connection='connected';error='';missingRunId=null;
    }catch(value){if(token===epoch){failure(value);if(value instanceof MissingRunError&&value.runId===id)missingRunId=id;}}
    finally{busy=false;render();schedule();}
  }
  async function selectRecord(runId: string, generation: number | null): Promise<void> {
    if(busy||controls.commandPending!==null)return;
    clearTimeout(timer);++epoch;busy=true;
    try{
      const next=await client.read(runId,view?.job.runId===runId?view:null);if(disposed)return;
      controls.select(next);selectedGeneration=generation===next.job.status?.generation?null:generation;
      cursor=Math.max(0,(displayed()?.samples.length??1)-1);painted='';
    }catch(value){failure(value);if(value instanceof MissingRunError)missingRunId=runId;}
    finally{busy=false;render();schedule();}
  }
  async function connect(): Promise<void> {
    if(busy||controls.commandPending!==null)return;
    clearTimeout(timer);++epoch;busy=true;connection='connecting';error='';render();
    try{
      store??=new SessionStore(localStorage);
      const models=await client.connect();
      if(!panel){panel=new ConfigurationPanel(element('environment-fields'),{fields:parseConfigurationFields(await client.schema()),
        templates:models.map(model=>({id:model.configId,label:model.configId+' · '+model.model})),
        transport:{submit:async(draft,signal)=>parseConfigurationAdmission(await client.configure(draft,signal)),
          read:async(id,signal)=>parseConfigurationAdmission(await client.configuration(id,signal))},
        onAdmission:()=>render(),onDraftChange:()=>render()});}
      try{const response=await fetch('/contracts/physics-catalog-v1.json',{signal:AbortSignal.timeout(15000),cache:'no-store'});
        if(!response.ok)throw new NativeError('MissingValue','Physics catalog HTTP '+response.status);
        catalog=parsePhysicsCatalog(await response.json());catalogError='';painted='';
      }catch(value){catalogError=message(value);}
      connection='connected';
    }catch(value){failure(value);}
    finally{busy=false;render();}
    if(connection==='connected')await refresh();
  }
  button('run').onclick=async()=>{
    if(busy||!store||!panel?.draftIsAdmitted||!panel.admission||live()||controls.outcomeUncertain)return;
    clearTimeout(timer);++epoch;busy=true;render();
    try{const job=await client.submit(panel.admission.run,crypto.randomUUID());store.select(job.runId);view=null;selectedGeneration=null;cursor=0;painted='';}
    catch(value){failure(value);}
    finally{busy=false;render();}
    if(connection==='connected')await refresh();
  };
  reconnect.onclick=()=>void connect();
  newExperiment.onclick=()=>{
    if(busy||controls.commandPending!==null||(live()&&missingRunId===null&&!controls.outcomeUncertain))return;
    clearTimeout(timer);++epoch;store?.clearSelection();view=null;selectedGeneration=null;cursor=0;missingRunId=null;error='';forceReadbackError=undefined;painted='';
    controls.clearSelection();render();
  };

  const navigation=document.createElement('nav');navigation.id='native-workspace-navigation';navigation.className='native-display-actions';navigation.setAttribute('aria-label','工作区页面');toolbar.append(navigation);
  const pages=[['overview','实验概览','.identity-strip'],['configuration','配置','.configuration-panel'],['view','视图','#native-scene-panel'],['results','结果','#native-telemetry'],['evidence','证据','#check-list']] as const;
  const navigate=(page:typeof pages[number][0]):void=>{const destination=pages.find(p=>p[0]===page);if(!destination)return;
    const target=document.querySelector<HTMLElement>(destination[2]);if(!target)return;
    if(page==='configuration'){const sidebar=document.querySelector<HTMLElement>('.sidebar');if(sidebar)sidebar.hidden=false;workspaceToggle.setAttribute('aria-expanded','true');}
    element('data-panel').hidden=page!=='evidence';element('visual-panel').hidden=page==='evidence';
    document.body.dataset.workspacePage=page;
    for(const tab of Array.from(document.querySelectorAll<HTMLButtonElement>('[data-mode]')))tab.classList.toggle('active',tab.dataset.mode===(page==='evidence'?'data':'compare'));
    for(const control of Array.from(navigation.querySelectorAll<HTMLButtonElement>('[data-workspace-page]'))){const active=control.dataset.workspacePage===page;control.setAttribute('aria-pressed',String(active));control.classList.toggle('active',active);}
    target.tabIndex=-1;target.scrollIntoView({block:'start'});target.focus({preventScroll:true});
  };
  for(const [page,label]of pages){const pageButton=document.createElement('button');pageButton.type='button';pageButton.dataset.workspacePage=page;pageButton.textContent=label;pageButton.onclick=()=>navigate(page);navigation.append(pageButton);}
  const workspaceToggle=document.createElement('button');workspaceToggle.id='native-workspace-toggle';workspaceToggle.type='button';workspaceToggle.textContent='工作区';workspaceToggle.setAttribute('aria-expanded','true');
  workspaceToggle.onclick=()=>{const sidebar=document.querySelector<HTMLElement>('.sidebar');if(sidebar){sidebar.hidden=!sidebar.hidden;workspaceToggle.setAttribute('aria-expanded',String(!sidebar.hidden));if(!sidebar.hidden)navigate('configuration');}};navigation.append(workspaceToggle);
  const warningDetails=document.createElement('button');warningDetails.id='native-warning-details';warningDetails.type='button';warningDetails.textContent='详情';warningDetails.onclick=()=>{navigate('evidence');element('notice').tabIndex=-1;element('notice').focus();};navigation.append(warningDetails);
  const sidebarWidth=document.createElement('input');sidebarWidth.type='range';sidebarWidth.id='native-sidebar-width';sidebarWidth.min='280';sidebarWidth.max='480';sidebarWidth.step='10';sidebarWidth.value='340';sidebarWidth.setAttribute('aria-label','工作区宽度');
  sidebarWidth.oninput=()=>{document.querySelector<HTMLElement>('.workspace')?.style.setProperty('--native-sidebar-width',sidebarWidth.value+'px');};const widthLabel=document.createElement('label');widthLabel.textContent='工作区宽度 ';widthLabel.append(sidebarWidth);navigation.append(widthLabel);
  const sidebarMedia=matchMedia('(min-width:901px)');const updateSidebarWidth=()=>{sidebarWidth.disabled=!sidebarMedia.matches;sidebarWidth.title=sidebarMedia.matches?'显示宽度，不更改配置。':'窄屏采用单列布局，工作区宽度不可用。';};updateSidebarWidth();
  sidebarMedia.addEventListener('change',updateSidebarWidth,{signal:geometryAbort.signal});
  displayHost.addEventListener('native-show-configuration',()=>navigate('configuration'),{signal:geometryAbort.signal});
  const help=document.createElement('dialog');help.id='native-keyboard-help';const helpTitle=document.createElement('h2');helpTitle.textContent='键盘操作';
  const helpText=document.createElement('p');helpText.textContent='Ctrl+1 配置 · Ctrl+2 视图 · Ctrl+3 结果 · Ctrl+4 证据 · Ctrl+F 搜索参数 · F1 帮助 · Escape 关闭帮助。配置冻结时搜索与编辑不可用，显示操作不提交原生命令。';
  const closeHelp=document.createElement('button');closeHelp.type='button';closeHelp.textContent='关闭';closeHelp.onclick=()=>help.close();help.append(helpTitle,helpText,closeHelp);document.body.append(help);
  const helpButton=document.createElement('button');helpButton.id='native-help';helpButton.type='button';helpButton.textContent='键盘帮助';helpButton.onclick=()=>help.showModal();navigation.append(helpButton);
  window.addEventListener('keydown',event=>{if(event.key==='F1'){event.preventDefault();help.showModal();return;}if(!event.ctrlKey||event.altKey)return;
    const page=pages[Number(event.key)];if(page&&/^[1-4]$/.test(event.key)){event.preventDefault();navigate(page[0]);}
    if(event.key.toLowerCase()==='f'){const search=document.querySelector<HTMLInputElement>('[data-field=search]');if(search&&!search.disabled){event.preventDefault();navigate('configuration');search.focus();search.select();}}
  },{signal:geometryAbort.signal});

  controlsHost.addEventListener('native-control-state',()=>{render();schedule();});
  for(const event of ['input','change'])document.addEventListener(event,()=>queueMicrotask(()=>{if(!disposed)render();}),{signal:geometryAbort.signal});
  generationSelect.onchange=()=>{if(busy||controls.commandPending!==null){generationSelect.value=String(selectedGeneration??view?.job.status?.generation??'');return;}selectedGeneration=Number(generationSelect.value)===view?.job.status?.generation?null:Number(generationSelect.value);
    cursor=Math.max(0,(displayed()?.samples.length??1)-1);painted='';render();};
  element('replay').oninput=event=>{if(event.target instanceof HTMLInputElement){cursor=Number(event.target.value);render();}};
  document.querySelectorAll<HTMLButtonElement>('[data-mode]').forEach(tab=>{tab.onclick=()=>{
    const data=tab.dataset.mode==='data';element('data-panel').hidden=!data;element('visual-panel').hidden=data;navigate(data?'evidence':'view');
    document.querySelectorAll('[data-mode]').forEach(node=>node.classList.toggle('active',node===tab));render();};});
  window.addEventListener('pagehide',()=>{disposed=true;++epoch;clearTimeout(timer);geometryAbort.abort();help.remove();exportPanel.dispose();displayPanel.dispose();panel?.dispose();controls.dispose();scene.dispose();},{once:true});
  void loadGeometry();
  await connect();
}


if(new URLSearchParams(location.search).get('client')==='legacy') {
  document.body.dataset.clientIdentity='legacy-ts-demo';
  const badge=document.querySelector('.top-badges .badge:last-child'); if(badge) badge.textContent='历史 TS / 独立身份';
  const nativeLink=document.createElement('a'); nativeLink.href='/'; nativeLink.textContent='返回原生持久会话'; nativeLink.className='text-button'; button('run').parentElement?.append(nativeLink);
  legacyMain();
} else {
  document.body.dataset.clientIdentity='native-persistent';
  void nativeMain().catch(value=>{ element('notice').textContent='原生客户端初始化失败：'+message(value); element('notice').className='notice error'; });
}

function renderNativePoses(scene:VehicleScene,sample?:NativeSample):void {
  for(const id of ['A','B'] as const){
    const spatial=sample?.sides.find(side=>side.id===id)?.spatial;
    const position=spatial?.positionM??[0,0,0];
    scene.setBodyPose(id,{positionM:[position[0],position[1]+nativeDisplayOffsetM(id)[1],position[2]],
      quaternionWxyz:spatial?.quaternionWxyz??[1,0,0,0]});
  }
}

function clearNativeScene(scene:VehicleScene):void {
  renderNativePoses(scene);
  scene.followNativePosition([0,0,0]);

}
