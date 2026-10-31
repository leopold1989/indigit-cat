import {defaultConfig,aeroForces,initialState,validateConfig,vehicleMass,MODEL,G} from './model.ts';
import type {Config,PairSample,Sample} from './model.ts';
import {canonical,getPayload,hash,inspectEnvelope,makeEnvelope,toCsv} from './records.ts';
import type {Envelope,Payload,Verdict} from './records.ts';
import {VehicleScene} from './renderer.ts';
import type {ViewMode} from './renderer.ts';
import {NativeClient, NativeError, MissingRunError} from './native-client.ts';
import type {Identity, NativeCommand, NativeRun} from './native-client.ts';
import {SessionStore} from './session-store.ts';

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
  const geometry = defaultConfig(); geometry.B = structuredClone(geometry.A);
  // An explicitly static illustration: no legacy sample or inferred native quantity is passed.
  scene.update(geometry, null, 'compare', []);
  const legacy = document.createElement('a'); legacy.href = '/?client=legacy'; legacy.textContent = '历史 TS 演示 / 记录复算'; legacy.className = 'text-button';
  button('run').parentElement?.append(legacy);
  const selector = document.createElement('select'); selector.id = 'native-config';
  const label = document.createElement('label'); label.htmlFor = selector.id; label.textContent = '注册的冻结配置';
  element('environment-fields').replaceChildren(label, selector);
  const hint = document.createElement('p'); hint.className = 'tiny'; hint.textContent = '只提交服务登记的完整模板。动态燃油、重置、映射气动和完整参数面板待后续任务。'; element('environment-fields').append(hint);
  document.querySelector('.vehicle-controls')?.setAttribute('hidden', '');
  const project = document.querySelector('.project-title h2'); if (project) project.textContent = '原生持久实验';
  const projectDetail = document.querySelector('.project-title p'); if (projectDetail) projectDetail.textContent = 'Python 服务拥有原生进程；浏览器仅读取已提交样本。';
  const scope = document.querySelector('.scope-note'); if (scope) scope.textContent = '执行完成与科学待验证可并存。缺失的量、作用点及原因保持原样。';
  document.querySelectorAll('[data-mode="tunnel"], [data-mode="trajectory"]').forEach(node=>node.setAttribute('hidden', ''));
  element('charts').hidden = true; element('tunnel-controls').hidden = true;
  element('scene-mode').textContent = '共用外形示意 · 原生运动显示待接入';
  element('scene-note').textContent = '静态外形不代表注册几何；不投影运动、力或作用点。原生数值见右侧和数据池。';
  const legend = document.querySelector('.legend'); if (legend) legend.textContent = '原生侧 A / 可选 B · 由记录决定';
  const tiny = document.querySelector('.telemetry .tiny'); if (tiny) tiny.textContent = '原始 payload.durable=false 原样保留；服务的持久 ACK 决定可显示前缀。';
  element('telemetry-title').textContent = '原生提交状态 / SI';
  element('delta-summary').textContent = '未提供的物理量保持不可用';
  const replayLabel = element('replay-bar').querySelector('span'); if(replayLabel) replayLabel.textContent='已提交前缀游标';
  const poolDetail = document.querySelector('.pool-toolbar p'); if(poolDetail) poolDetail.textContent='已提交原生记录 → 按运行读取 → 保留原始量与原因';
  button('run').textContent = '新建原生实验'; button('reset').textContent = '重新连接';
  const newExperiment = document.createElement('button'); newExperiment.id = 'native-new-experiment'; newExperiment.textContent = '返回新实验（保留历史）'; newExperiment.hidden = true;
  button('reset').after(newExperiment);
  button('play').disabled = true; button('export-json').disabled = true; button('export-csv').disabled = true;
  button('import').textContent = '旧格式独立复算'; button('import').onclick = () => { location.href = '/?client=legacy'; };
  element('pool-filter').setAttribute('hidden', '');
  const method = document.querySelector('.method'); if (method) method.textContent = '原生会话：服务冻结身份与配置，Python 持久记录精确 native payload，再发送原生 ACK。原始量的 null、frame、point 和原因保留。旧 TS 记录在独立入口重新检查，不会转换为原生身份。';
  const headings = document.querySelectorAll('thead th');
  ['运行 / 来源','身份','提交边界','原生模型','配置摘要','操作'].forEach((text,index)=>{ const th=headings[index]; if(th) th.textContent=text; });
  let client = new NativeClient(), store: SessionStore | null = null, view: NativeRun | null = null;
  let models: readonly Identity[] = [], connection = 'connecting', error = '', busy = false, epoch = 0, cursor = 0;
  let reading = false, disposed = false, missingRunId: string | null = null;
  let autoStart: string | null = null, timer: ReturnType<typeof setTimeout> | undefined;
  function failure(value: unknown): void { connection = 'error'; error = message(value); missingRunId = null; autoStart = null; clearTimeout(timer); }
  function render(): void {
    const job = view?.job, s = job?.status, samples = view?.samples ?? [], current = samples[cursor];
    const connected = connection === 'connected';
    button('run').disabled = busy || !connected || !selector.value || !!job && ['queued','ready','running','paused'].includes(job.state);
    selector.disabled = busy;
    button('pause').disabled = busy || !connected || !job || !['ready','running','paused'].includes(job.state);
    button('pause').textContent = job?.state === 'paused' ? '继续原生运行' : job?.state === 'ready' ? '开始原生运行' : '暂停原生运行';
    button('cancel').disabled = busy || !connected || !job || !['ready','running','paused'].includes(job.state);
    button('reset').disabled = busy;
    newExperiment.hidden = missingRunId === null; newExperiment.disabled = busy;
    element('status').textContent = '连接 ' + connection + ' · 生命周期 ' + (job?.state ?? '未创建') + ' · 工程 ' + (s?.engineeringValidation ?? 'pending') + ' · 科学 ' + (s?.scientificStatus ?? 'unvalidated');
    element('status-dot').className = 'dot ' + (connection === 'error' || job?.state === 'unknown' ? 'error' : job?.state === 'running' ? 'running' : '');
    element('service').textContent = 'Python / 原生进程 / 持久日志';
    element('view-title').textContent = '原生持久会话 · ' + (job?.state ?? '新实验');
    element('identity').textContent = job ? job.runId + ' · g' + (s?.generation ?? '未知') + ' · ' + (s?.identity.modelVersion ?? '等待原生准备') : '仅注册模板可提交 · 尚无原生数据';
    element('progress').textContent = s ? 'accepted ' + s.acceptedStep + ' / committed ' + s.committedStep + ' / command ' + s.lastCommandSequence : '等待原生会话';
    element('sample-count').textContent = samples.length ? samples.length + ' 个原生已提交样本 · 原始 P 哈希已核对' : '尚无已提交原生样本';
    element('cursor-time').textContent = current ? String(current.sides[0]?.motion.timeS) + ' s · step ' + current.acceptedStep : '不可用';
    const slider = element('replay'); if (slider instanceof HTMLInputElement) { slider.disabled = !samples.length; slider.max = String(Math.max(0,samples.length-1)); slider.value = String(cursor); }
    element('metrics').replaceChildren();
    if (current) for (const side of current.sides) for (const [key,title] of [['speedMps','车速 / m/s'],['positionM','路程 / m'],['accelerationMps2','加速度 / m/s²']]) {
      if (!key || !title) continue;
      const row = document.createElement('div'); row.className='metric';
      const name = document.createElement('div'); name.className='metric-label'; name.textContent=side.id+' · '+title;
      const reading = document.createElement('div'); reading.className='metric-values'; reading.dataset.quantity=side.id+'.motion.'+key;
      reading.textContent=side.motion[key] === undefined ? '不可用' : String(side.motion[key]); row.append(name,reading); element('metrics').append(row);
    }
    else element('metrics').textContent='尚无已提交样本；物理量不可用。';
    const notice = element('notice'); notice.className='notice '+(error || job?.error ? 'error' : '');
    notice.textContent = error ? '原生连接失败：'+error+(missingRunId ? '。当前服务没有该运行；可重选历史运行，或点击“返回新实验（保留历史）”。' : '。已确认前缀保持只读；点击重新连接读取同一运行。') : job?.error ? job.error+'；保留原运行，不自动重启。' : '只显示原生已提交前缀。执行状态与科学验证独立；刷新或重连不会创建新运行。';
    const records=store?.records ?? []; element('pool-count').textContent=String(records.length); element('pool-body').replaceChildren();
    for (const record of records) {
      const tr=document.createElement('tr');
      for (const value of [record.runId,'原生持久 / 只读历史',record.committedStep === null ? '等待边界' : 'step '+record.committedStep,record.identity?.modelVersion ?? '等待身份',record.identity?.configSha256 ?? '不可用']) { const td=document.createElement('td'); td.textContent=value; tr.append(td); }
      const td=document.createElement('td'), choose=document.createElement('button'); choose.textContent='读取同一运行'; choose.disabled=busy && !reading;
      choose.onclick=()=>{ clearTimeout(timer); epoch++; autoStart=null; view=null; cursor=0; missingRunId=null; error=''; store?.select(record.runId); render(); void refresh(); }; td.append(choose); tr.append(td); element('pool-body').append(tr);
    }
    element('selection-detail').textContent=view ? JSON.stringify({runId:view.job.runId,state:view.job.state,status:view.job.status,artifacts:view.artifacts.map(a=>({artifactId:a.artifactId,sha256:a.sha256,bytes:a.bytes.length}))}) : '原生历史保存在 Python 服务；浏览器只保存运行引用。尚无运行时可新建实验。';
    element('check-list').replaceChildren();
    if(current) { const pre=document.createElement('pre'); pre.className='native-raw'; pre.textContent=JSON.stringify(current,null,2); element('check-list').append(pre); }
  }
  async function refresh(): Promise<void> {
    if(busy || disposed) return;
    const token=epoch, id=store?.activeRunId; busy=true; reading=true;
    try {
      if(id) { const next=await client.read(id,view); if(token!==epoch) return; store?.accept(next);
        const follow=cursor===Math.max(0,(view?.samples.length ?? 0)-1); view=next; cursor=follow ? Math.max(0,next.samples.length-1) : Math.min(cursor,Math.max(0,next.samples.length-1));
        if(autoStart===id && next.job.state==='ready') { autoStart=null; await client.command(next.job,'start'); }
      }
      connection='connected'; error=''; missingRunId=null;
    } catch(value) { if(token===epoch) { failure(value); if(value instanceof MissingRunError && value.runId===id) missingRunId=id; } }
    finally { busy=false; reading=false; if(!disposed) { if(token!==epoch) void refresh(); else { render(); if(connection==='connected') { clearTimeout(timer); timer=setTimeout(()=>void refresh(),500); } } } }
  }
  async function connect(): Promise<void> {
    if(busy) return;
    clearTimeout(timer); epoch++; autoStart=null; missingRunId=null; busy=true; connection='connecting'; error=''; render();
    try { store=new SessionStore(localStorage); client=new NativeClient(); models=await client.connect();
      const selected=selector.value; selector.replaceChildren(); for(const model of models) { const option=document.createElement('option'); option.value=model.configId; option.textContent=model.configId+' · '+model.model; selector.append(option); }
      if(models.some(m=>m.configId===selected)) selector.value=selected;
    } catch(value) { failure(value); }
    finally { busy=false; render(); }
    if(!error) await refresh();
  }
  async function command(op: NativeCommand): Promise<void> {
    if(busy || !view || connection!=='connected') return;
    clearTimeout(timer); busy=true; render();
    try { await client.command(view.job,op); } catch(value) { failure(value); }
    finally { busy=false; }
    if(!error) await refresh(); else render();
  }
  button('run').onclick=async()=>{
    if(busy || connection!=='connected' || !store) return;
    clearTimeout(timer); epoch++; busy=true; render();
    try { const template=await client.template(selector.value), job=await client.submit(template,crypto.randomUUID()); store.select(job.runId); view=null; autoStart=job.runId; }
    catch(value) { failure(value); }
    finally { busy=false; }
    if(!error) await refresh(); else render();
  };
  button('pause').onclick=()=>void command(view?.job.state==='paused' ? 'resume' : view?.job.state==='ready' ? 'start' : 'pause');
  button('cancel').onclick=()=>void command('cancel'); button('reset').onclick=()=>void connect();
  newExperiment.onclick=()=>{
    if(busy || !store || missingRunId===null || missingRunId!==store.activeRunId) return;
    clearTimeout(timer); epoch++; autoStart=null; store.clearSelection(); view=null; cursor=0; missingRunId=null; error=''; connection='connected'; render(); void refresh();
  };
  selector.onchange=render;
  document.querySelectorAll<HTMLButtonElement>('[data-mode]').forEach(el=>{ el.onclick=()=>{
    const data=el.dataset.mode==='data'; element('data-panel').hidden=!data; element('visual-panel').hidden=data;
    document.querySelectorAll('[data-mode]').forEach(tab=>tab.classList.toggle('active',tab===el)); render();
  }; });
  element('replay').oninput=event=>{ if(event.target instanceof HTMLInputElement) { cursor=Number(event.target.value); render(); } };
  window.addEventListener('pagehide',()=>{ disposed=true; clearTimeout(timer); epoch++; scene.dispose(); });
  render(); await connect();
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
