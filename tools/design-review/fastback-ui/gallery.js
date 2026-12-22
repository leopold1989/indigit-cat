const $ = id => document.getElementById(id);
const num = i => String(i).padStart(2,'0');
const ids=concepts.map((_,i)=>i+1);
const states=ids.map(demo.start);
let active=1,mode='tour',timer=0,dragging=null;
const panel=$('canvas');
const frozen=(n,key)=>'<span class="thumb" aria-hidden="true" inert>'+plates.draw(n,demo.start(n),key+n,false)+'</span>';
const guide=(title,text)=>'<h3>'+title+'</h3><p>'+text+'</p>';
const current=()=>states[active-1];
const note=message=>{$('notice').textContent=message||''};
const label=(n)=>num(n)+'  '+concepts[n-1].name;

$('list').innerHTML=ids.map(n=>'<button type="button" data-id="'+n+'">'+frozen(n,'nav')+'<span class="label"><small><span>'+num(n)+'</span>　'+concepts[n-1].group+'</small><b>'+concepts[n-1].name+'</b></span></button>').join('');
for (const pane of ['lhs','rhs']) {
  $(pane).innerHTML=ids.map(n=>'<option value="'+n+'">'+label(n)+'</option>').join('');
  $(pane).addEventListener('change',()=>pair(pane));
}
$('rhs').value='4';

function inspect(n) {
  const c=concepts[n-1];
  return frozen(n,'compare')+'<h2>'+c.goal+'</h2><p class="description">'+c.look+'　·　预计改动量'+c.level+'</p><p><b>操作</b>'+c.try+'</p><p><b>取舍</b>'+c.trade+'</p><p><b>边界</b>'+c.status+'</p><button data-id="'+n+'">试用 '+num(n)+' →</button>';
}
function pair(changed) {
  if($('lhs').value===$('rhs').value) $(changed==='rhs'?'lhs':'rhs').value=String(Number($(changed).value)%10+1);
  $('left').innerHTML=inspect(+$('lhs').value);
  $('right').innerHTML=inspect(+$('rhs').value);
}
function stop() {
  clearInterval(timer);timer=0;
  if(current().play)current().play=false;
  dragging=null;
}
function switchMode(name) {
  stop();
  mode=name;
  for(const item of ['tour','all','pair'])$(item).setAttribute('aria-pressed',String(item===mode));
  $('rail').hidden=mode!=='tour';
  document.body.classList.toggle('tour',mode==='tour');
  $('single').hidden=mode!=='tour';$('overview').hidden=mode!=='all';$('compare').hidden=mode!=='pair';
  if(mode==='all' && !$('tiles').children.length) {
    $('tiles').innerHTML=ids.map(n=>'<button class="tile" data-id="'+n+'">'+frozen(n,'tile')+'<span class="head"><span class="order">'+num(n)+'</span><b>'+concepts[n-1].name+'</b></span><span class="description">'+concepts[n-1].goal+'</span></button>').join('');
  }
  if(mode==='pair') {
    $('lhs').value=String(active);
    if($('lhs').value===$('rhs').value)$('rhs').value=active===1?'4':'1';
    pair('lhs');
  }
  if(mode==='tour')render();
}
function openPlate(n,link=true) {
  stop();
  active=n;
  const c=concepts[n-1];
  document.title=label(n)+' · 数字汽车界面提案';
  $('title').textContent=c.name;
  document.querySelector('.order').textContent=num(n);
  $('tag').textContent=c.tag;
  $('instruction').textContent=c.try;
  for(const item of $('list').children)item.setAttribute('aria-current',String(+item.dataset.id===n));
  note('');
  panel.classList.remove('zoom');$('zoom').textContent='放大';$('zoom').setAttribute('aria-pressed','false');
  switchMode('tour');
  $('inputs').innerHTML=controls();
  refreshControls();
  const nav=$('list').children[n-1];
  if($('list').scrollWidth>$('list').clientWidth) $('list').scrollLeft=nav.offsetLeft-$('list').clientWidth/2+nav.offsetWidth/2;
  if(link && location.hash!=='#'+num(n))history.replaceState(null,'','#'+num(n));
}
function focusKey(element) {
  return element?.dataset?.action ? ['action',element.dataset.action] : element?.dataset?.range ? ['range',element.dataset.range] : null;
}
function render() {
  const s=current(), old=focusKey(document.activeElement);
  const ranges=[...panel.querySelectorAll('[data-range]')];
  const order=ranges.indexOf(document.activeElement);
  panel.innerHTML=plates.draw(active,s,'live');
  if(old && !dragging) {
    const next=old[0]==='range'?panel.querySelectorAll('[data-range]')[order]:panel.querySelector('[data-action="'+old[1]+'"]');
    (next||$('more')).focus({preventScroll:true});
  }
  refreshControls();
}
function controls(){
  const b=(key,v)=>'<button data-run="'+key+'">'+v+'</button>';
  const slider=(key,name,num=false)=>{
    const [min,max,step]=demo.bounds[key];
    const type=num?'type="number" required':'type="range"';
    return '<label>'+name+'<input data-set="'+key+'" '+type+' min="'+min+'" max="'+max+'" step="'+step+'" value="'+current()[key]+'"></label>';
  };
  switch(active) {
    case 1:return slider('height','高度 mm',true)+b('save','应用')+b('undo','回退');
    case 2:return b('prevShot','上一镜头')+b('nextShot','下一镜头')+b('light','明暗');
    case 3:return slider('height','高度 mm',true)+slider('span','跨度 mm',true)+slider('angle','仰角 °',true);
    case 4:return slider('split','分割 %')+b('toggleView','切换布局');
    case 5:return b('pickHA','高度 A')+b('pickHB','高度 B')+b('merge','确认 C');
    case 6:return b('step0','从头开始')+b('choiceB','选 B')+b('step2','看限制');
    case 7:return slider('phase','相位 °')+b('play','播放')+b('phaseNext','前进 90°');
    case 8:return slider('wind','来流 m/s')+b('toggleWing','切换后翼');
    case 9:return slider('time','帧索引')+b('play','播放')+b('tick','下一帧');
    case 10:return b('evidence0','质量')+b('evidence1','间隙')+b('evidence2','阻力')+b('change','模拟改尺寸');
  }
}
function refreshControls(){
  const s=current();
  for(const input of $('inputs').querySelectorAll('input')){
    if(input!==document.activeElement || input.type==='range') input.value=s[input.dataset.set]??'';
    if(input.dataset.set==='split')input.disabled=!!s.dual;
  }
  for(const b of $('inputs').querySelectorAll('button')) {
    if(b.dataset.run==='play') b.textContent=s.play?'暂停':'播放';
    if(b.dataset.run==='change') b.textContent=s.changed?'还原示例':'模拟改尺寸';
    if(b.dataset.run==='merge'||b.dataset.run==='unmerge'){
      b.dataset.run=s.approved?'unmerge':'merge'; b.textContent=s.approved?'撤销 C':'确认 C';
    }
  }
  $('readout').textContent=demo.description(active,s);
}
function animate(){
  clearInterval(timer);
  const s=current(), engine=active===7;
  if(!s.play)return;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  timer=setInterval(()=>{
    if(engine) s.phase=Math.min(s.phase+(reduced?45:5),720);
    else s.time=Math.min(s.time+1,120);
    if(engine?s.phase>=720:s.time>=120)stop();
    render();
  },reduced?450:engine?64:250);
}
function run(action) {
  if(action.startsWith('go')) {openPlate(+action.slice(2));return;}
  if(action==='save' && !readNumber($('inputs').querySelector('[data-set="height"]')))return;
  note(demo.perform(active,current(),action));
  if(active===7||active===9)animate();
  render();
}
function setValue(key,value) {
  if(!Number.isFinite(value))return;
  if(key==='phase'||key==='time')clearInterval(timer);
  demo.set(current(),key,value);
  note('');render();
}
function jump(dir) {openPlate((active-1+dir+10)%10+1);}
function reset() {
  stop();states[active-1]=demo.start(active);openPlate(active);note('已还原本套示例。');
}
panel.addEventListener('click',e=>{
  const action=e.target.closest('[data-action]');
  if(action)run(action.dataset.action);
});
function slide(e){
  if(!dragging || dragging.pointer!==e.pointerId)return;
  const {key,box}=dragging;
  const [lo,hi]=demo.bounds[key];
  const ratio=Math.max(0,Math.min(1,(e.clientX-box.left)/box.width));
  setValue(key,key==='split'?100*ratio:lo+ratio*(hi-lo));
}
panel.addEventListener('pointerdown',e=>{
  const target=e.target.closest('[data-range]');if(!target||e.button!==0)return;
  e.preventDefault();panel.setPointerCapture(e.pointerId);
  dragging={key:target.dataset.range,box:target.getBoundingClientRect(),pointer:e.pointerId};
  slide(e);
});
panel.addEventListener('pointermove',slide);
for(const type of ['pointerup','pointercancel','lostpointercapture'])panel.addEventListener(type,()=>{dragging=null});
$('inputs').addEventListener('input',e=>{
  if(e.target.type==='range')setValue(e.target.dataset.set,e.target.valueAsNumber);
});
function readNumber(el){
  if(!el.validity.valid){
    note('请输入 '+el.min+' 至 '+el.max+' 之间、步长为 '+el.step+' 的数值，已保留原值。');
    return false;
  }
  if(active===3)current().dim=['height','span','angle'].indexOf(el.dataset.set);
  setValue(el.dataset.set,el.valueAsNumber);
  return true;
}
$('inputs').addEventListener('change',e=>{
  if(e.target.type==='number')readNumber(e.target);
});
document.addEventListener('click',e=>{
  const target=e.target.closest('button[data-id],button[data-run]');
  if(!target)return;
  if(target.dataset.id) {
    const overview=mode!=='tour';openPlate(+target.dataset.id);
    if(overview)window.scrollTo(0,0);
  } else run(target.dataset.run);
});
document.addEventListener('keydown',e=>{
  if($('dialog').open||mode!=='tour'||e.altKey||e.ctrlKey||e.metaKey||e.isComposing)return;
  if(e.target.matches('input,select,textarea')) {
    if(e.target.type!=='number')return;
    if(e.key==='Enter'){
      e.preventDefault();
      if(active===1)run('save'); else readNumber(e.target);
    } else if(e.key==='Escape'){
      e.preventDefault();
      if(active===1&&demo.dirty(current()))run('undo');
      else note('');
      e.target.value=current()[e.target.dataset.set];
    }
    return;
  }
  const range=e.target.closest('[data-range]'),action=e.target.closest('[data-action]');
  if(range && ['ArrowRight','ArrowUp','ArrowLeft','ArrowDown','Home','End'].includes(e.key)){
    e.preventDefault();const key=range.dataset.range;
    demo.change(current(),key,['Home','End'].includes(e.key)?e.key:['ArrowRight','ArrowUp'].includes(e.key)?1:-1);
    clearInterval(timer);note('');render();return;
  }
  if((e.key==='Enter'||e.key===' ')&&action){e.preventDefault();run(action.dataset.action);return;}
  if(e.key==='Escape') {
    if(current().play)run('play');
    else if(panel.classList.contains('zoom'))$('zoom').click();
    else if(active===1 && demo.dirty(current()))run('undo');
    return;
  }
  if(e.target.matches('button,a'))return;
  if(e.key==='Enter'&&active===1)run('save');
  if(e.key===' '&&[7,9].includes(active)){e.preventDefault();run('play');}
  if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
    const sign=e.key==='ArrowRight'?1:-1;
    if(active===9)setValue('time',current().time+sign);
    else if(active===2)run(sign===1?'nextShot':'prevShot');
    else jump(sign);
  }
});
function dialog(title,html){
  stop();if(mode==='tour')render();
  $('dt').textContent=title;$('inside').innerHTML=html;
  $('dialog').showModal();$('dialog').scrollTop=0;
}
$('close').onclick=()=>$('dialog').close();
$('more').onclick=()=>{
  const c=concepts[active-1];
  dialog(label(active),'<p>'+c.goal+'</p>'+guide('为什么改',c.problem)+guide('操作方式',c.design)+guide('取舍 · 预计改动量'+c.level,c.trade)+guide('怎么验证',c.accept)+guide('当前范围',c.status)+guide('参考',c.source));
};
$('research').onclick=()=>dialog('设计依据与建议组合',
  guide('先解决最常见的操作','在 1037 × 921 的工作室窗口里，现有首屏先显示播放、机盖、曲轴等控件，尾唇输入不在首屏。建议 01 做主布局，04 负责比较，09 用于实验回放，10 负责核对依据。')+
  guide('交互与视觉','以车身和数据为第一层。石墨灰用于三维画布，暖白用来评车，浅色表格用来读证据。选中状态同时显示边框、文字或图标。拖动操作也保留按钮或数值输入。')+
  guide('主线与演示的分界','基线为 main · cc88636e。工作室已增加可切换的专注布局，十张图是独立概念演示。图中车身是基于原创模型的概念渲染。风洞和双车示例只读取通用车体模型的离线输出，未与尾唇几何联算。')+
  '<h3>参考资料</h3><ul>'+
  '<li><a href="https://docs.blender.org/manual/en/latest/interface/window_system/workspaces.html" target="_blank" rel="noopener">Blender · 工作区</a>　按任务组合工具，保留项目上下文。</li>'+
  '<li><a href="https://help.autodesk.com/cloudhelp/2026/ENU/Alias-Interface-and-General-Tasks/files/GUID-56AB3624-1EE1-4814-8B8F-2538781D5AEA.html" target="_blank" rel="noopener">Autodesk Alias · 就近操作</a>　让工具靠近正在观察的模型。</li>'+
  '<li><a href="https://cad.onshape.com/help/Content/Document/compare.htm" target="_blank" rel="noopener">Onshape · 版本比较</a>　把图形滑块与差值表并列。</li>'+
  '<li><a href="https://www.mathworks.com/help/simulink/ug/replay-data-in-the-simulation-data-inspector.html" target="_blank" rel="noopener">MathWorks · 回放</a>　用同一游标关联多张图和瞬时数值。</li>'+
  '<li><a href="https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements.html" target="_blank" rel="noopener">W3C · 拖动替代操作</a>　支持点击定位、加减键和数值输入。</li></ul>');
for(const key of ['tour','all','pair'])$(key).onclick=()=>switchMode(key);
$('prev').onclick=()=>jump(-1);$('next').onclick=()=>jump(1);$('reset').onclick=reset;
$('zoom').onclick=()=>{
  const expanded=panel.classList.toggle('zoom');
  $('zoom').textContent=expanded?'适应窗口':'放大';$('zoom').setAttribute('aria-pressed',String(expanded));
};
document.addEventListener('visibilitychange',()=>{if(document.hidden && current().play){stop();render();}});
function readHash(){const n=Number(location.hash.slice(1));openPlate(ids.includes(n)?n:1,false);}
window.addEventListener('hashchange',readHash);
readHash();
