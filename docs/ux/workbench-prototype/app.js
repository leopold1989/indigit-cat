'use strict';
const $=id=>document.getElementById(id);
const n=x=>Number(x);
let applied={mass:1200,torque:25,spring:40000,damper:2000}, index=0,timer=null;
const speeds=[0,0.7,1.3,2.1,2.8,3.6,4.3,5.1,5.8,6.6,7.3,8.0,8.7];
const pitches=[0,0.18,0.49,0.67,0.72,0.63,0.55,0.49,0.51,0.53,0.51,0.50,0.50];
function view(name){document.querySelectorAll('.view').forEach(p=>p.hidden=p.id!==name);document.querySelectorAll('[data-view]').forEach(b=>{b.classList.toggle('active',b.dataset.view===name);b.setAttribute('aria-pressed',String(b.dataset.view===name));});if(name==='overview')requestAnimationFrame(draw);}
document.querySelectorAll('[data-view],[data-jump]').forEach(b=>b.addEventListener('click',()=>view(b.dataset.view||b.dataset.jump)));
const sceneBase='../../../tools/design-review/';const scenes={concept:['assets/neutral-vehicle-concept.png','外形预览'],side:['scene-side-preview.png','侧向姿态参考'],wind:['scene-tunnel-preview.png','风洞示意参考']};
document.querySelectorAll('[data-scene]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-scene]').forEach(x=>x.classList.toggle('active',x===b));const [url,title]=scenes[b.dataset.scene];$('scene-image').src=sceneBase+url;$('scene-title').textContent=title;}));
function status(text){$('side-status').textContent=text;$('footer-status').textContent=text;}
function paint(){ $('time').textContent=(index*.1).toFixed(2);$('speed').textContent=speeds[index].toFixed(1);$('pitch').textContent=pitches[index].toFixed(2);$('playhead').textContent=index+' / 12';draw();}
function stop(text='暂停'){if(timer!==null)clearInterval(timer);timer=null;$('run').textContent=index>=12?'重新播放':'播放示例';status(text);}
$('run').addEventListener('click',()=>{if(timer!==null){stop();return;}if(index>=12)index=0;status('示例播放中');$('run').textContent='暂停';paint();timer=setInterval(()=>{index++;paint();if(index===12)stop('示例完成');},360);});
$('reset').addEventListener('click',()=>{stop('就绪');index=0;paint();});
function draft(){ $('draft-tag').textContent='未应用';$('form-message').textContent='参数草稿待应用。';}
Object.keys(applied).forEach(k=>$(k).addEventListener('input',draft));
function base(){for(const k of Object.keys(applied))$('base-'+k).textContent=String(applied[k]);$('comp-mass').textContent=applied.mass;$('comp-mass-b').textContent=applied.mass;$('comp-spring').textContent=applied.spring;}
$('parameters').addEventListener('submit',e=>{e.preventDefault();if(!e.currentTarget.reportValidity())return;applied=Object.fromEntries(Object.keys(applied).map(k=>[k,n($(k).value)]));base();$('draft-tag').textContent='已应用';$('form-message').textContent='示例草稿已应用，未触发真实求解。';stop('配置已应用');});
$('discard').addEventListener('click',()=>{for(const k of Object.keys(applied))$(k).value=applied[k];$('draft-tag').textContent='已应用';$('form-message').textContent='已撤回草稿。';});
$('compare-refresh').addEventListener('click',()=>{const input=$('compare-spring');if(!input.reportValidity())return;$('compare-msg').textContent='B 方案后弹簧刚度 '+input.value+' N/m；与 A 方案差 '+(n(input.value)-applied.spring)+' N/m。待真实求解。';});
$('theme').addEventListener('click',()=>{const dark=document.body.classList.toggle('dark');$('theme').textContent=dark?'浅色':'深色';draw();});
function draw(){const canvas=$('chart');if(canvas.offsetWidth<1)return;const rect=canvas.getBoundingClientRect();const dpr=devicePixelRatio||1;canvas.width=Math.round(rect.width*dpr);canvas.height=Math.round(rect.height*dpr);const g=canvas.getContext('2d');g.scale(dpr,dpr);const w=rect.width,h=rect.height,p=34,right=w-36;const cs=getComputedStyle(document.body);const color=k=>cs.getPropertyValue(k).trim();g.strokeStyle=color('--border');g.fillStyle=color('--muted');g.font='11px Consolas';for(let i=0;i<4;i++){const y=12+i*(h-34)/3;g.beginPath();g.moveTo(p,y);g.lineTo(right,y);g.stroke();g.fillText((10-i*10/3).toFixed(1),2,y+3);g.fillText((1-i/3).toFixed(1),right+4,y+3);}for(let i=0;i<=12;i+=3){const x=p+i*(right-p)/12;g.fillText((i*.1).toFixed(1),x-7,h-6);}const plot=(series,max,ink)=>{g.strokeStyle=ink;g.lineWidth=2;g.beginPath();series.forEach((v,i)=>{const x=p+i*(right-p)/12,y=12+(1-v/max)*(h-34);i?g.lineTo(x,y):g.moveTo(x,y)});g.stroke()};plot(speeds,10,color('--accent'));plot(pitches,1,'#6c7c86');const x=p+index*(right-p)/12;g.strokeStyle=color('--muted');g.setLineDash([3,4]);g.beginPath();g.moveTo(x,10);g.lineTo(x,h-23);g.stroke();g.setLineDash([]);}
new ResizeObserver(draw).observe($('chart'));base();paint();view('overview');