/* Isolated examples. Nothing here writes to a live design, storage or solver. */
const demo = (() => {
  const dims = {height:[5,80,1], span:[200,1600,10], angle:[0,30,1]};
  const bounds = {...dims,split:[15,85,1],phase:[0,720,5],wind:[0,80,1],time:[0,120,1]};
  function start(id) {
    switch(id) {
      case 1: return {height:25,span:1100,angle:10,base:20,savedSpan:1100,savedAngle:10,selected:'原版',side:false};
      case 2: return {shot:0,dark:false};
      case 3: return {height:25,span:1100,angle:10,dim:0};
      case 4: return {split:51,dual:false};
      case 5: return {pickH:'A',pickS:'B',approved:false};
      case 6: return {step:1,choice:'A'};
      case 7: return {cylinder:0,phase:45,play:false,explode:false};
      case 8: return {wind:30,wing:true};
      case 9: return {time:60,play:false};
      case 10: return {detail:0,changed:false};
      default: throw new RangeError('没有这个方案');
    }
  }
  const dirty = s => s.height!==s.base || s.span!==s.savedSpan || s.angle!==s.savedAngle;
  function set(s,key,value) {
    const [min,max,step] = bounds[key];
    s[key]=Math.max(min,Math.min(max,min+Math.round((value-min)/step)*step));
    if(key==='time'||key==='phase')s.play=false;
  }
  function change(s,key,direction){
    const [min,max,step]=bounds[key];
    set(s,key,direction==='Home'?min:direction==='End'?max:s[key]+step*direction);
  }
  function choose(s,label,height,span,angle) {
    Object.assign(s,{selected:label,base:height,height,span,angle,savedSpan:span,savedAngle:angle});
  }
  function perform(id,s,action) {
    const m=/^(height|angle|span)([+-])$/.exec(action);
    if(m) {
      const key=m[1],before=s[key];
      change(s,key,m[2]==='+'?1:-1);
      return before===s[key]?'已到演示调节范围的边界。':'';
    }
    if(/^rev[0-3]$/.test(action)){
      const i=Number(action.at(-1));
      if(dirty(s)) return '请先应用或取消当前预览，再切换版本。';
      if(i!==3) delete s.last;
      if(i===3)choose(s,'草稿',s.saved.height,s.saved.span,s.saved.angle);
      else choose(s,['原版','A','B'][i],[20,25,40][i],i===2?1200:1100,10);
      return '已切换到'+s.selected+'，其他版本保留。';
    }
    if(/^shot[012]$/.test(action)) {s.shot=+action.at(-1);return '';}
    if(/^dim[012]$/.test(action)) {s.dim=+action.at(-1);return '';}
    if(/^pick[HS][AB]$/.test(action)) {s[action.slice(0,5)]=action[5];s.approved=false;return 'C 的预览已更新，来源版本不变。';}
    if(/^step[012]$/.test(action)) {s.step=+action.at(-1);return '';}
    if(/^cyl[0-3]$/.test(action)) {s.cylinder=+action.at(-1);return '';}
    if(/^evidence[0-2]$/.test(action)) {s.detail=+action.at(-1);return '';}
    switch(action) {
      case 'side': case 'rear': s.side=action==='side';break;
      case 'save':
        if(!dirty(s))return '没有待应用的尺寸。';
        s.last={selected:s.selected,height:s.base,span:s.savedSpan,angle:s.savedAngle,saved:s.saved};
        s.saved={height:s.height,span:s.span,angle:s.angle};
        choose(s,'草稿',s.height,s.span,s.angle);
        return '尺寸已写入本页示例版本，可撤销。';
      case 'undo':
        if(dirty(s)) { choose(s,s.selected,s.base,s.savedSpan,s.savedAngle);return '已取消本次预览。'; }
        if(!s.last)return '没有可撤销的修改。';
        choose(s,s.last.selected,s.last.height,s.last.span,s.last.angle);
        s.saved=s.last.saved;delete s.last;return '已撤销上一次应用。';
      case 'nextShot': case 'prevShot': s.shot=(s.shot+(action==='nextShot'?1:2))%3;break;
      case 'light': s.dark=!s.dark;break;
      case 'dualView': case 'splitView': s.dual=action==='dualView';break;
      case 'toggleView': s.dual=!s.dual;break;
      case 'merge': case 'unmerge': s.approved=action==='merge';break;
      case 'choiceA': case 'choiceB': s.choice=action.at(-1);break;
      case 'previous': case 'next': s.step=Math.min(2,Math.max(0,s.step+(action==='next'?1:-1)));break;
      case 'explode': case 'cut': s.explode=action==='explode';break;
      case 'play':
        if(id===7 && s.phase===720)s.phase=0;
        if(id===9 && s.time===120)s.time=0;
        s.play=!s.play;break;
      case 'phaseNext': s.play=false; s.phase=(s.phase>=720?0:Math.min(720,s.phase+90));break;
      case 'wing': case 'clean':s.wing=action==='wing';break;
      case 'toggleWing':s.wing=!s.wing;break;
      case 'tick': s.play=false;s.time=Math.min(s.time+1,120);break;
      case 'mid': s.play=false;s.time=60;break;
      case 'change':s.changed=!s.changed;break;
      default:throw Error('未绑定操作 '+action);
    }
    return '';
  }
  function description(id,s) {
    switch(id){
      case 1:return s.selected+' · '+s.height+' mm / '+s.span+' mm / '+s.angle+'° · '+(dirty(s)?'预览中':'当前值');
      case 2:return ['前斜视','正侧视','后斜视'][s.shot]+' · '+(s.dark?'暗棚':'亮棚');
      case 3:return ['高度 '+s.height+' mm','跨度 '+s.span+' mm','仰角 '+s.angle+'°'][s.dim];
      case 4:return s.dual?'同镜头并排':'分割位置 '+s.split+'%';
      case 5:return '高度取 '+s.pickH+' · 跨度取 '+s.pickS+' · '+(s.approved?'已生成示例 C':'等待确认');
      case 6:return '步骤 '+(s.step+1)+' / 3 · 候选 '+s.choice;
      case 7:return '第 '+(s.cylinder+1)+' 缸 · '+s.phase+'°'+(s.play?' · 播放中':'');
      case 8:return s.wind+' m/s · '+(s.wing?'仅后翼':'无翼')+' · 阻力 '+samples.wind[s.wind][s.wing?2:1].toFixed(1)+' N';
      case 9:return samples.replay[s.time][0].toFixed(2)+' s · 回放帧 '+(s.time+1)+' / 121';
      case 10:return (s.changed?'尺寸已改，组件质量需重算':'示例版本 C')+' · '+['组件质量','尾门间隙','阻力变化'][s.detail];
    }
  }
  return {start,perform,bounds,set,change,description,dirty};
})();
