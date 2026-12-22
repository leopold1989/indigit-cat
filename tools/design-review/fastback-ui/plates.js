/* Offline design plates, drawn in logical pixels on a 1440 × 900 artboard.
   The controls in the plates share their actions with the accessible HTML controls. */
const plates = (() => {
  const palette = {
    graphite: ['#111417','#1c2024','#2c3237','#424b52','#f6f8f9','#acb6bd','#d3fa78','#192409'],
    paper: ['#f6f4ef','#ffffff','#eae7df','#d2cdc3','#222521','#63655f','#ab3d20','#ffffff'],
    draft: ['#e8eff4','#ffffff','#dae5f0','#b6c8d8','#142f49','#466177','#1152b8','#ffffff'],
    violet: ['#eeedf5','#ffffff','#e6e6f2','#cdcddd','#202036','#615f78','#5944bc','#ffffff'],
    ocean: ['#07171d','#102730','#183942','#32535b','#effcfa','#9abdc4','#69eadb','#082226'],
    coal: ['#131416','#1c1f23','#2e3136','#43484e','#f5f5f6','#b9bec6','#ffb45b','#25180d'],
    report: ['#f1f4f3','#ffffff','#e3ece8','#c8d7d0','#122f28','#526b61','#066852','#ffffff']
  };
  const icons = {
    cube:'M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5M12 12v10M8 4l9 5',
    layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
    sliders:'M3 5h5m4 0h9M3 12h11m4 0h3M3 19h3m4 0h11M8 3h4v4H8zM14 10h4v4h-4zM6 17h4v4H6z',
    compare:'M4 4h6v16H4zM14 4h6v16h-6zM12 2v20',
    chart:'M3 4v16h18M6 15l5-6 4 3 6-8',
    maximize:'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6',
    close:'M5 5l14 14M19 5 5 19', check:'m4 12 5 5L20 6',
    undo:'M9 4 3 10l6 6M3 10h11a6 6 0 0 1 6 6v3',
    arrow:'M3 12h18m-7-7 7 7-7 7', back:'M21 12H3m7-7-7 7 7 7',
    eye:'M2 12q10-16 20 0-10 16-20 0zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    spin:'M6 6a8 8 0 1 1-1 11M5 2v5h5',
    file:'M5 2h9l5 5v15H5zM14 2v6h5M8 13h8M8 17h6',
    search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
    pin:'M12 22V12M6 12h12l-3-4V3H9v5z',
    frame:'M8 4h8M8 20h8M4 8v8M20 8v8M7 12h10M12 7v10',
    play:'M6 4 20 12 6 20Z', pause:'M7 4v16M17 4v16', next:'M4 4 16 12 4 20ZM20 4v16',
    lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3',
    ruler:'M2 16 16 2l6 6L8 22zM6 12l3 3m1-7 3 3m1-7 3 3',
    wind:'M2 7h11c5 0 3-7-1-4M2 12h17c4 0 4-6 1-6M2 17h12c4 0 3 6-1 4',
    info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 16v-5M12 7v.4',
    fork:'M6 8v8M18 8v2c0 5-12 1-12 6M9 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    camera:'M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0',
    light:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0'
  };
  const themes = ['graphite','paper','draft','ocean','violet','paper','coal','ocean','graphite','report'];
  const wheels = {rear:0.5,front:0.5,side:0.375};
  const escape = str => String(str).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
  const seq = (count,fn) => Array.from({length:count},(_,i)=>fn(i)).join('');
  const fixed = (v,d=1) => Number(v).toFixed(d);
  const sign = (v,d=1) => (v>0?'+':'') + fixed(v,d);
  const box = (x,y,w,h,c,r=0,stroke='none',sw=1,op=1) =>
    '<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'" stroke="'+stroke+'" stroke-width="'+sw+'" opacity="'+op+'"/>';
  const line = (x,y,u,v,c,w=1,op=1,dash='') =>
    '<path d="M'+x+' '+y+'L'+u+' '+v+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" opacity="'+op+'" stroke-dasharray="'+(dash||'none')+'"/>';
  const path = (data,col='none',stroke='none',w=1,op=1) =>
    '<path d="'+data+'" fill="'+col+'" stroke="'+stroke+'" stroke-width="'+w+'" opacity="'+op+'" stroke-linecap="round" stroke-linejoin="round"/>';
  const dot = (x,y,r,c,s='none',w=1,op=1) => '<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'" stroke="'+s+'" stroke-width="'+w+'" opacity="'+op+'"/>';
  const group = (x,y,inner,k=1) => '<g transform="translate('+x+' '+y+') scale('+k+')">'+inner+'</g>';
  const icon = (name,x,y,c,size=20) => group(x-size/2,y-size/2,path(icons[name],'none',c,1.8),size/24);
  const txt = (x,y,s,n,c,weight=400,anchor='start',spacing=0,family='') =>
    '<text x="'+x+'" y="'+y+'" dominant-baseline="central" font-size="'+n+'" font-weight="'+weight+'" fill="'+c+'" text-anchor="'+anchor+'" letter-spacing="'+spacing+'"'+(family?' font-family="'+family+'"':'')+'>'+escape(s)+'</text>';
  const mono = (x,y,s,n,c,weight=500,anchor='start',space=0) => txt(x,y,s,n,c,weight,anchor,space,'Consolas, Courier New, Microsoft YaHei, monospace');
  const linear = (id,a,b,vertical=true) => '<linearGradient id="'+id+'" x1="0" y1="0" x2="'+(vertical?0:1)+'" y2="'+(vertical?1:0)+'"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'"/></linearGradient>';
  const radial = (id,a,b,opacity=1) => '<radialGradient id="'+id+'"><stop stop-color="'+a+'"/><stop offset="1" stop-color="'+b+'" stop-opacity="'+opacity+'"/></radialGradient>';
  const logo = (x,y,c) => group(x,y,path('M0 23 10 0h7L7 23zM12 23 22 0h7L19 23zM24 23l6-13 4 13z',c));
  const grid = (x,y,w,h,step,c,opacity=.38) => seq(Math.floor(w/step)+1,i=>line(x+i*step,y,x+i*step,y+h,c,1,opacity))+seq(Math.floor(h/step)+1,i=>line(x,y+i*step,x+w,y+i*step,c,1,opacity));
  const first = ['Fastback · 尾唇编辑','Fastback · 造型审阅','Fastback · 尺寸标注','Fastback · 版本比较','Fastback · 合并版本','Fastback · 操作引导','独立直四 · 机构教学','通用车体 · 风洞估算','通用双车 · 回放','Fastback · 证据复核'];

  function draw(id, state={}, prefix='plate'+id, interactive=true) {
    const tag = (action,inner,label,attributes='') => !interactive||!action?inner:'<g data-action="'+action+'" role="button" tabindex="0" aria-label="'+escape(label)+'" '+attributes+'>'+inner+'</g>';
    let [bg,panel,soft,edge,ink,muted,accent,contrast] = palette[themes[id-1]];
    const url = name=>'url(#'+prefix+name+')';
    let defs=radial(prefix+'shadow','#000000','#000000',0)+
      linear(prefix+'metal','#f6f7fa','#89909a')+linear(prefix+'alloy','#646b76','#d1d4d8',false);
    const paint = (name,x,y,w,shadow=.55) => {
      const h=w*wheels[name];
      return (shadow?'<ellipse cx="'+(x+w*.5)+'" cy="'+(y+h*(name==='side' ? .91 : .83))+'" rx="'+w*.51+'" ry="'+w*(name==='side' ? .035 : .08)+'" opacity="'+shadow+'" fill="'+url('shadow')+'"/>':'')+
        '<image x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" preserveAspectRatio="xMidYMid meet" href="art/'+name+'.png"/>';
    };
    const wordmark=(x,y,c=ink,highlight=accent)=>logo(x,y-11,highlight)+txt(x+47,y,'indigit',22,c,650,'start',-.8)+txt(x+117,y,'/ cat',21,c,400,'start',-.6);
    const small = (x,y,s,c=muted,anchor='start') => mono(x,y,s,14,c,600,anchor,1.2);
    const pill = (x,y,w,s,c=accent,fill=soft,h=30) => box(x,y,w,h,fill,h/2)+txt(x+w/2,y+h/2,s,14,c,600,'middle');
    const button = (x,y,w,s,action,primary=false,ic='',h=44) => tag(action,
      box(x,y,w,h,primary?accent:panel,7,primary?accent:edge)+
      (ic?icon(ic,x+22,y+h/2,primary?contrast:ink,18):'')+
      txt(x+w/2+(ic?11:0),y+h/2,s,16,primary?contrast:ink,600,'middle'),s);
    const steps = (x,y,w,labels,selected,actions,h=44) => {
      const a=(w-8)/labels.length;
      return box(x,y,w,h,soft,8)+labels.map((s,i)=>tag(actions[i],
        box(x+4+i*a,y+4,a,h-8,selected===i?panel:'transparent',5,selected===i?edge:'none')+
        txt(x+4+(i+.5)*a,y+h/2,s,16,selected===i?accent:muted,selected===i?650:500,'middle'),s,'aria-pressed="'+(i===selected)+'"')).join('');
    };
    const cross = (x,y,c=muted) => line(x-6,y,x+6,y,c)+line(x,y-6,x,y+6,c);
    const keyval = (x,y,w,k,v,c=ink) => txt(x,y,k,16,muted)+txt(x+w,y,v,17,c,600,'end');
    const track = (x,y,w,f,col=accent) => box(x,y-2,w,4,edge,2)+box(x,y-2,w*f,4,col,2)+dot(x+w*f,y,8,panel,col,3);
    const range = (x,y,w,h,key,label,min,max,value) => !interactive ? '' :
      '<g data-range="'+key+'" tabindex="0" role="slider" aria-label="'+label+'" aria-valuemin="'+min+'" aria-valuemax="'+max+'" aria-valuenow="'+value+'">'+box(x,y,w,h,'transparent',3)+'</g>';
    const crop = (key,x,y,w,h,body,r=0) => {
      defs+='<clipPath id="'+prefix+key+'">'+box(x,y,w,h,'white',r)+'</clipPath>';
      return '<g clip-path="'+url(key)+'">'+body+'</g>';
    };
    const foot = (s,end='输入为假设值   /   科学未验证') => line(0,855,1440,855,edge)+dot(33,878,4,accent)+txt(48,878,s,14,muted)+txt(1410,878,end,14,muted,500,'end');
    const stageGrid=(x,y,w,h,c) => crop('grid',x,y,w,h,
      seq(50,i=>line(x+w*.48,y-h*.7,x+(i-24)*w/8+w*.5,y+h,c,1,.25))+
      seq(12,i=>line(x,y+Math.pow((i+1)/12,1.7)*h,x+w,y+Math.pow((i+1)/12,1.7)*h,c,1,.27)));
    const axis=(x,y)=>line(x,y,x-29,y-9,'#dd826a',2)+line(x,y,x-16,y+24,'#80c6a4',2)+line(x,y,x,y-31,'#7aaefb',2)+mono(x-41,y-12,'X',13,'#eb9a83')+mono(x-27,y+30,'Y',13,'#87d2ab')+mono(x-4,y-43,'Z',13,'#99c1ff')+dot(x,y,4,muted);
    let out=box(0,0,1440,900,bg);
    const put=(...parts)=>{out+=parts.join('')};
    const st=state;
    const val=st.height??25;
    const nav = (labels,actions,selected,x=490,step=108,y=35) => labels.map((s,i)=>tag(actions[i],
      box(x+i*step-step*.46,y-23,step*.92,46,'transparent')+txt(x+i*step,y,s,17,i===selected?ink:muted,i===selected?650:400,'middle')+
      (i===selected?box(x+i*step-24,y+30,48,3,accent,1):''),s)).join('');
    const chipIcon=(x,y,ic,act,label,selected=false)=>tag(act,box(x,y,44,44,selected?accent:panel,8,selected?accent:edge)+icon(ic,x+22,y+22,selected?contrast:ink,22),label);
    const mark = (x,y,head,sub,c=accent) => dot(x,y,6,c)+txt(x+17,y,head,16,ink,600)+txt(x+17,y+28,sub,14,muted);
    const stepper = (x,y,w,label,value,unit,key,active) => {
      const c=active?accent:edge;
      return txt(x,y+23,label,16,muted)+box(x+w-211,y,211,46,bg,6,c)+
        tag(key+'-',box(x+w-211,y,43,46,'transparent')+txt(x+w-190,y+22,'−',22,ink,500,'middle'),'减小'+label)+
        mono(x+w-117,y+23,value,20,ink,600,'end')+txt(x+w-104,y+23,unit,15,muted)+
        tag(key+'+',box(x+w-43,y,43,46,'transparent')+txt(x+w-21,y+22,'+',21,ink,500,'middle'),'增大'+label);
    };

    if (id===1) {
      const base=st.base??20, span=st.span??1100, angle=st.angle??10, draft=val!==base||span!==(st.savedSpan??1100)||angle!==(st.savedAngle??10);
      const ref=st.selected||'原版';
      defs+=radial(prefix+'studio','#414852','#15191d');
      put(box(0,0,1440,72,panel),wordmark(26,35),line(205,22,205,50,edge),txt(230,35,'造型工作室',18,ink,600),
        nav(['设计','比较','检查'],['go1','go4','go10'],0,601,111),
        pill(1098,20,118,'科学未验证','#fed090','#393228',32),button(1235,14,171,'实验工作台','go9',false,'chart'),
        box(0,72,1080,662,url('studio')),stageGrid(0,362,1080,372,'#69737b'),line(0,72,1440,72,edge),
        small(32,110,'FASTBACK  /  01'),txt(32,148,'工程轮廓',25,ink,620),
        steps(754,95,296,['后斜视','正侧视','尺寸图'],st.side?1:0,['rear','side','go3']),
        box(23,225,60,275,panel,12,edge),seq(5,i=>chipIcon(31,235+i*52,['cube','ruler','compare','fork','file'][i],['go2','go3','go4','go5','go10'][i],['造型','尺寸图','比较','版本','依据'][i])),
        st.side?paint('side',100,257,924):paint('rear',102,187,932,.86));
      if(!st.side) {
        const half=span*.096, rise=val*.4, lean=rise*Math.sin(angle*Math.PI/180);
        const x1=850-half,x2=850+half,y1=402+half*.11,y2=402-half*.11;
        const tip=399-rise;
        put(path('M'+x1+' '+y1+' Q850 394 '+x2+' '+y2+' l'+lean+' -'+rise+' Q'+(850+lean)+' '+(394-rise)+' '+(x1+lean)+' '+(y1-rise)+'Z',accent,accent,1.6,.94),
          line(850+lean,tip,908,275,accent,1.5),line(908,275,1006,275,accent,1.5),dot(850+lean,tip,5,bg,accent,2.5),
          tag('go3',box(875,227,145,40,'#222925',6,accent)+txt(947,247,'尾唇  '+val+' mm',16,accent,600,'middle'),'打开尺寸图'));
      } else {
        const x=136-val*Math.sin(angle*Math.PI/180);
        put(path('M136 418L'+x+' '+(418-val)+' 218 418Z',accent),line(x,418-val,174,269,accent,1.5),dot(x,418-val,5,bg,accent,2),txt(164,249,'尾唇  '+val+' mm',17,accent,600));
      }
      put(st.side?'':axis(65,671),pill(435,674,220,'尾唇  /  选择尺寸进行预览',ink,panel,36),
        box(1080,72,360,784,panel),line(1080,72,1080,856,edge),steps(1100,94,320,['视图','尾唇','零件','复核'],1,['go2','go1','go7','go10']),
        txt(1105,188,'尾唇尺寸',24,ink,650),icon('lock',1335,187,accent,17),txt(1351,187,'手动锁',15,accent,550),
        txt(1105,230,ref+'    /    '+(draft?'修改待应用':'已写入示例版本'),16,draft?'#f7c584':muted),
        line(1104,260,1416,260,edge),
        stepper(1105,292,310,'高度',val,'mm','height',true),track(1113,369,292,(val-5)/75),
        range(1113,348,292,42,'height','尾唇高度，毫米',5,80,val),
        stepper(1105,410,310,'跨度',span,'mm','span'),stepper(1105,476,310,'仰角',angle,'°','angle'),
        keyval(1105,573,310,'相对当前高度',sign(val-base,0)+' mm',accent),
        line(1105,609,1415,609,edge),icon('info',1116,645,muted,18),
        txt(1135,645,'改动尺寸后需重新检查证据。',16,muted),
        txt(1135,675,'造型展示面不参与挂点计算。',16,muted),
        button(1105,763,100,draft?'取消':'撤销','undo',false,'undo',52),button(1216,763,199,draft?'应用尺寸':'查看版本',draft?'save':'go5',true,draft?'check':'fork',52),
        box(0,734,1080,122,panel),line(0,734,1080,734,edge),small(30,775,'HISTORY'),txt(30,807,'版本',19,ink,600));
      const revisions=[['原版',20],['A',25],['B',40]];
      if(st.saved)revisions.push(['草稿',st.saved.height]);
      revisions.forEach(([label,height],i)=>{
        const x=152+i*213, active=label===ref;
        put(tag('rev'+i,box(x,756,201,78,active?'#2c3524':soft,8,active?accent:edge)+paint('rear',x+8,771,95,0)+txt(x+114,781,label,17,active?accent:ink,600)+mono(x+114,810,height+' mm',15,muted),'选择'+label));
      });
      put(foot('概念渲染  ·  尾唇尺寸仅为示意','Enter  应用尺寸      /      Esc  取消预览'));
    }
    if (id===2) {
      const shot=st.shot||0, dark=st.dark, car=['front','side','rear'][shot];
      if(dark) [bg,panel,soft,edge,ink,muted,accent,contrast]=['#151517','#242428','#343439','#545357','#ffffff','#c1c0c1','#ffa075','#231e19'];
      defs+=linear(prefix+'wall',dark?'#36363b':'#e7e3da',dark?'#161719':'#fcfbf7')+radial(prefix+'pool',dark?'#6a6564':'#ffffff',dark?'#33302e':'#ebe9e1',0);
      put(box(0,0,1440,900,url('wall')),box(0,46,1440,726,url('pool')),
        wordmark(46,47),line(228,32,228,61,edge),txt(251,47,'造型审阅',18,ink,600),
        chipIcon(1189,24,'light','light','切换摄影棚明暗'),button(1250,24,142,'返回设计','go1',false,'back'),
        small(49,148,'FORM STUDY     /     0'+(shot+1)),txt(45,212,'Fastback',72,ink,610,'start',-3),
        txt(49,271,['前斜视  ·  赤铜','正侧视  ·  钛银','后斜视  ·  钛银'][shot],19,muted,500),
        txt(1390,153,'0'+(shot+1),44,ink,300,'end'),line(1345,193,1390,193,muted),small(1390,223,'03',muted,'end'),
        line(0,555,1440,555,edge,1,.3),shot===1?paint(car,149,273,1140,.45):paint(car,202,164,1060,dark ? .9 : .48),
        chipIcon(46,443,'back','prevShot','上一镜头'),chipIcon(1347,443,'arrow','nextShot','下一镜头'),
        small(47,776,'CAMERA'),txt(47,809,'审阅镜头',18,ink,600),small(1391,778,'DISPLAY ONLY',muted,'end'),txt(1391,809,'切换镜头与配色，保留设计版本',16,muted,500,'end'));
      ['前斜视','正侧视','后斜视'].forEach((title,i)=>{
        const x=415+208*i, active=i===shot;
        put(tag('shot'+i,box(x,744,194,84,active?panel:'none',12,active?accent:edge,active?2:1)+paint(['front','side','rear'][i],x+10,i===1?767:760,104,.25)+txt(x+150,786,title,16,active?accent:muted,550,'middle'),title));
      });
      put(foot('原创车身概念图   /   三个固定镜头','造型展示    ·    不作为工程测量依据'));
    }
    if (id===3) {
      const span=st.span??1100, angle=st.angle??10, dim=st.dim||0;
      const display=[val,span,angle][dim],name=['高度','跨度','仰角'][dim],unit=dim===2?'°':' mm',key=['height','span','angle'][dim];
      const deep='#152e47';
      put(box(0,0,1440,76,deep),wordmark(28,37,'#fff','#87c6ff'),line(210,23,210,53,'#496078'),txt(232,38,'工程图板',19,'#ffffff',650),
        mono(735,38,'FASTBACK    /    BODY    /    REAR LIP',15,'#bed6eb',400,'middle',1.4),button(1257,16,152,'返回工作室','go1',false,'back'),
        grid(0,76,1440,632,24,'#aec7d8',.29),grid(0,76,1440,632,120,'#a7bfcf',.28),
        box(34,102,276,41,panel,4,edge),icon('ruler',57,123,accent),txt(79,123,'右侧视图    /    尺寸示意',16,ink,600),
        small(1397,123,'FB · LIP     /     01 — 03',muted,'end'),
        paint('side',129,181,1170,.16));
      const lx=174,ly=371;
      put(path('M175 375 L'+(177+angle/3)+' '+(ly-val*.82)+' L250 373Z','#428be6',accent,2),dot(lx,ly-val*.82,5,panel,accent,2),
        line(lx,ly-val*.82,114,250,accent,1.6),line(114,250,311,250,accent,1.6),
        tag('dim0',box(114,206,191,42,accent,4)+txt(210,227,'尾唇高   '+val+' mm',17,contrast,650,'middle'),'标注高度'),
        line(369,486,369,662,muted,1,.75,'6 5'),line(1105,486,1105,662,muted,1,.75,'6 5'),
        line(369,628,1105,628,muted),line(363,635,375,621,muted,2),line(1099,635,1111,621,muted,2),
        box(589,605,296,46,bg,3),txt(737,628,'展示模型轴距   2 800 mm',17,ink,600,'middle'),
        cross(369,488,muted),cross(1105,488,muted),small(43,682,'VIEW  01 / 侧向'),txt(1401,681,'标注来自参数记录，图形不按比例',15,muted,500,'end'),
        box(0,708,1440,192,panel),line(0,708,1440,708,edge),txt(39,750,'尾唇标注',19,ink,650),
        steps(38,782,309,['高度','跨度','仰角'],dim,['dim0','dim1','dim2']),
        line(374,736,374,829,edge),small(403,751,'SECTION    A—A'),txt(402,804,name+'   '+display+unit,25,accent,650));
      if (dim===1) {
        const half=span/1600*122;
        put(path('M590 797 Q723 778 856 797 L849 819 Q723 799 597 819Z',soft,muted,1.6),line(723-half,780,723+half,780,accent,5),
          ...[-1,1].map(s=>line(723+s*half,748,723+s*half,804,accent,1.3)),line(723-half,756,723+half,756,accent,1.5));
      } else {
        const tip=796-val*.67-angle*.42;
        put(path('M602 789 Q670 800 779 792 L846 818 L624 818Z',soft,muted,1.5),
          path('M626 793 Q708 789 785 '+tip+' L784 793Z','#8cbcf9',accent,2),
          line(803,tip,803,793,accent,1.5),line(796,tip,811,tip,accent),line(796,793,811,793,accent));
      }
      put(stepper(897,760,298,'调整',display,unit,key,true),button(1222,760,180,'预览差异','go4',true,'compare',46),
          foot('正交参考   /   显示 mm 与 °   /   内部记录 m 与 rad','原创 Fastback    ·    假设参数，科学未验证'));
    }

    if (id===4) {
      const f=(st.split??51)/100, boundary=Math.round(48+1344*f), both=st.dual===true;
      const amber='#ffc07c';
      defs+=linear(prefix+'left','#263f4b','#0a1e26')+linear(prefix+'right','#3a4148','#172429');
      put(wordmark(39,38),line(222,24,222,52,edge),txt(244,38,'版本比较',19,ink,600),
        steps(552,16,336,['滑动对照','左右并排'],both?1:0,['splitView','dualView']),
        icon('lock',1113,39,accent,18),txt(1133,39,'镜头同步',16,ink),button(1254,16,149,'合成版本','go5',true,'fork'),
        line(0,80,1440,80,edge),txt(48,128,'尾唇差异',26,ink,650),small(204,131,'REAR LIP   /   DETAIL'),txt(1392,128,'同一工程轮廓   ·   高度示意放大',16,muted,450,'end'));
      const detail = b=>{
        const c=b?amber:accent;
        const head=b?40:25;
        const shift=(head-25)*2.2;
        return box(40,166,1364,492,url(b?'right':'left'))+
          paint('rear',-1322,-168,2820,0)+
          path('M531 537 Q827 489 1339 452 L1337 '+(425-shift)+' Q848 '+(462-shift)+' 531 '+(504-shift)+'Z',c,'none',1,.76)+
          path('M531 '+(504-shift)+' Q837 '+(459-shift)+' 1337 '+(425-shift),'none',c,3)+
          path('M531 537 Q827 489 1339 452','none','#182129',1);
      };
      if (both) {
        for (let i=0;i<2;i++) {
          const xx=48+i*680, tone=i?amber:accent;
          put(crop('duo'+i,xx,167,664,480,box(xx,167,664,480,url(i?'right':'left'))+
            paint('rear',xx-140,236,810,0)+path('M'+(xx+(i?381:391))+' 439 l'+(i?246:226)+' -24 v-'+(i?21:11)+' l-'+(i?246:226)+' 23Z',tone,tone,1.5,.95),12));
        }
      } else {
        put(crop('frame',48,167,1344,480,crop('l',48,167,boundary-48,480,detail(false))+crop('r',boundary,167,1392-boundary,480,detail(true)),10));
      }
      put(box(74,191,155,46,bg,6),dot(96,214,6,accent),mono(115,214,'A   25 mm',18,ink,700),
        box(1212,191,155,46,bg,6),dot(1235,214,6,amber),mono(1253,214,'B   40 mm',18,ink,700));
      if (!both) {
        put(line(boundary,167,boundary,647,'#fff',2),dot(boundary,406,25,'#f4fafb'),
          path('M'+(boundary-6)+' 400l-6 6 6 6m12-12 6 6-6 6','none',bg,2.5),
          box(boundary-32,598,64,30,bg,5),mono(boundary,613,Math.round(f*100)+'%',15,ink,600,'middle'),
          range(48,167,1344,480,'split','对照分割线，百分比',15,85,Math.round(f*100)));
      }
      put(small(49,706,'B − A',accent),txt(49,748,'差值',24,ink,650),line(229,697,229,810,edge));
      [['高度','+15','mm','25  →  40'],['跨度','+100','mm','1 100  →  1 200'],['仰角','0','°','10°  →  10°']].forEach(([key,v,u,sub],i)=>{
        const x=280+285*i;
        put(txt(x,705,key,16,muted),mono(x,752,v,36,i===2?ink:amber,650),txt(x+v.length*21+11,758,u,18,muted),mono(x,800,sub,16,ink));
      });
      put(button(1122,729,269,'查看尺寸依据','go3',false,'ruler',50),
        foot(both?'左右使用同一镜头   ·   切换布局不改写版本':'拖动分割线或使用方向键   ·   15% – 85%','示意轮廓    /    不推断风阻或尾门间隙'));
    }
    if (id===5) {
      const h=st.pickH??'A', s=st.pickS??'B', hv=h==='A'?25:40, sv=s==='A'?1100:1200;
      const approved=st.approved;
      const left=45, right=924;
      put(box(0,0,1440,75,panel),wordmark(34,37),txt(255,37,'造型工作室    /    版本合成',18,ink,600),
        button(1104,15,143,'查看差异','go4',false,'compare'),button(1261,15,144,'设计画布','go1',false,'cube'),line(0,74,1440,74,edge),
        small(46,126,'VERSION TREE    /    FASTBACK',accent),txt(44,179,'从 A 和 B 中挑选尺寸',33,ink,650),
        txt(46,227,'保留两个来源版本。确认后另存为 C。',17,muted),
        box(left,267,838,508,panel,18,edge),grid(65,287,798,462,24,soft,.5));
      const run=(d,ok)=>path(d,'none',ok?accent:'#c4c3d5',ok?2.8:1.8);
      put(run('M214 523H250Q274 523 274 499V403Q274 378 300 378H338',1),
        run('M214 523H250Q274 523 274 547V640Q274 664 300 664H338',1),
        run('M533 378H559Q586 378 586 402V499Q586 523 611 523H650',h==='A'||s==='A'),
        run('M533 664H559Q586 664 586 640V547Q586 523 611 523H650',h==='B'||s==='B'));
      const node=(x,y,w,label,v,sub,fill=panel,stroke=edge) => box(x,y,w,156,fill,12,stroke,stroke===accent?2:1.2)+
        txt(x+16,y+23,label,17,ink,650)+paint('side',x+12,y+46,w-24,.32)+mono(x+w/2,y+126,v,16,ink,600,'middle')+txt(x+w/2,y+177,sub,15,muted,500,'middle');
      put(node(68,445,155,'原版','20 / 1100','只读来源'),node(324,300,207,'A     低尾唇','25 / 1100','手动候选'),node(324,586,207,'B     加高加长','40 / 1200','示例候选'),
        node(644,445,208,'C     '+(approved?'已确认':'预览'),hv+' / '+sv,'高度 / 跨度   mm','#f4f1ff',accent),
        dot(274,523,5,accent),dot(586,523,5,accent),
        box(right,112,469,701,panel,16,edge),icon('fork',967,157,accent,24),txt(996,157,'选择字段来源',23,ink,650),
        pill(1250,140,115,approved?'示例已确认':'待确认',accent,soft,34),line(953,202,1363,202,edge));
      [['尾唇高度','25 mm','40 mm',h,'pickH'],['尾唇跨度','1 100 mm','1 200 mm',s,'pickS']].forEach(([k,a,b,choice,key],i)=>{
        const y=240+144*i;
        put(txt(957,y,k,17,ink,600),txt(1361,y,'采用 '+choice,15,accent,600,'end'));
        [a,b].forEach((v,j)=>{
          const x=957+210*j, selected=choice===(j?'B':'A');
          put(tag(key+(j?'B':'A'),box(x,y+28,194,65,selected?'#f4f2ff':panel,8,selected?accent:edge,selected?2:1)+
            dot(x+23,y+60,8,panel,selected?accent:muted,1.6)+(selected?dot(x+23,y+60,4.5,accent):'')+
            mono(x+43,y+60,(j?'B':'A')+'  '+v,17,ink,600),k+'取'+(j?'B':'A')));
        });
      });
      put(line(954,519,1363,519,edge),keyval(959,556,401,'仰角','共同值  10°'),keyval(959,604,401,'尾门间隙 / 阻力','未知','#8b5620'),
        box(954,651,408,55,soft,8),txt(972,678,approved?'已生成 C 的预览副本，来源仍可查看。':'每个尺寸只能选一个来源。',16,ink,450),
        button(954,733,408,approved?'撤销本次合成':'确认并生成版本 C',approved?'unmerge':'merge',true,approved?'undo':'check',53),
        foot('演示文档   /   原版、A、B、C 使用同一组假设参数','合成后需重新核对证据   ·   科学未验证'));
    }
    if (id===6) {
      const step=st.step??1;
      const labels=['明确任务','选择尾唇','核对限制'];
      const left='#2b332e', light='#ecede5', cue='#ec976b';
      put(box(0,0,394,900,left),wordmark(40,45,'#faf7ef',cue),small(41,150,'GUIDED STUDY    /    01',cue),
        txt(40,212,'第一次改尾唇',33,'#faf8f1',650),txt(42,266,'从原创车身开始，分三步练习。',17,'#c8d1c4'));
      labels.forEach((label,i)=>{
        const y=360+104*i, current=i===step;
        put(i<2?line(64,y+25,64,y+79,'#657267',1.3):'',tag('step'+i,box(30,y-32,325,68,'transparent')+dot(64,y,23,current?cue:left,current?cue:'#869488',1.5)+
          (i<step?icon('check',64,y,cue):mono(64,y,'0'+(i+1),16,current?left:'#c9d2c6',600,'middle'))+txt(110,y,label,21,current?'#fffdf7':'#c9d2c6',current?650:450),label));
      });
      put(line(40,773,350,773,'#596457'),txt(40,809,'练习不会覆盖本地设计记录。',16,'#c9d2c6'),txt(40,844,'假设参数   /   科学未验证',15,'#c9d2c6'),
        small(451,55,'FASTBACK   /   教学示例'),button(1226,30,164,'自由设计','go1',false,'cube'),
        txt(450,142,['这次要检查什么？','先选一款尾唇','哪些结论还缺依据？'][step],36,ink,650),
        txt(451,205,['安装件计入 3 kg 上限。还要保留尾门开合和尾灯区域。','两款尾唇来自同一个原版。切换时先看高度，再看跨度。','质量计算示例只对应 C。当前候选仍需独立的间隙与阻力证据。'][step],18,muted),
        box(450,256,932,321,light,16),dot(947,418,134,'#dfe3d7'),paint('side',562,274,721,.34));
      const b=st.choice==='B';
      put(dot(592,392,8,accent,'#fff',3),line(592,392,553,333,accent,2),line(553,333,494,333,accent,2),
        txt(488,309,step===0?'安装位置':(b?'40 mm':'25 mm'),17,accent,650),small(1353,541,'SIDE    /    01',muted,'end'));
      if (step===1) {
        ['A','B'].forEach((v,i)=>{
          const picked=i===Number(b),x=450+i*474;
          put(tag('choice'+v,box(x,603,458,117,picked?'#fff8f1':panel,12,picked?accent:edge,picked?2:1)+dot(x+34,641,10,panel,picked?accent:muted,1.5)+(picked?dot(x+34,641,6,accent):'')+
            txt(x+60,642,v+(i?'    加高并加长':'    仅改变高度'),20,ink,600)+txt(x+60,686,i?'高度 40 mm   ·   跨度 1 200 mm':'高度 25 mm   ·   跨度 1 100 mm',17,muted),'选择方案'+v));
        });
      } else {
        put(box(450,605,932,113,panel,10,edge));
        (step===0?[['基准高度','20 mm'],['基准跨度','1 100 mm'],['仰角','10°']]:[['选中版本',b?'候选 B':'候选 A'],['尾门间隙','未知'],['阻力变化','未知']]).forEach(([a,v],i)=>{
          put(txt(480+306*i,634,a,16,muted),txt(480+306*i,677,v,23,ink,600));
        });
      }
      put(line(450,767,1382,767,edge),button(450,795,143,step?'上一步':'回到设计',step?'previous':'go1',false,'back',53),
        mono(916,821,(step+1)+' / 3',16,muted,500,'middle'),button(1174,795,208,['开始选择','核对限制','查看证据示例'][step],step===2?'go10':'next',true,'arrow',53));
    }

    if (id===7) {
      const phase=st.phase??45, sel=st.cylinder??0, explode=st.explode?1:0;
      defs+=radial(prefix+'back','#323438','#17191c')+
        '<linearGradient id="'+prefix+'piston"><stop stop-color="#464a51"/><stop offset=".18" stop-color="#d9dce0"/><stop offset=".44" stop-color="#fcfdff"/><stop offset=".84" stop-color="#9a9ea4"/><stop offset="1" stop-color="#535963"/></linearGradient>'+
        '<linearGradient id="'+prefix+'rod"><stop stop-color="#3b3c40"/><stop offset=".3" stop-color="#aba6a2"/><stop offset=".78" stop-color="#817d77"/><stop offset="1" stop-color="#313036"/></linearGradient>';
      put(wordmark(36,38),line(218,22,218,52,edge),txt(238,37,'机构教学',18,ink,600),
        steps(545,15,346,['剖切示意','分解示意'],explode,['cut','explode']),button(1236,15,168,'返回造型','go1',false,'back'),
        box(0,78,1040,644,url('back')),grid(0,78,1040,644,40,'#464649',.22),line(0,77,1440,77,edge),
        small(38,115,'I4   /   SECTION',accent),txt(36,163,'直列四缸',32,ink,650),txt(202,167,'曲柄连杆机构',17,muted),
        box(1040,78,400,644,panel),line(1040,78,1040,722,edge),
        small(1074,119,'INSPECTOR',accent),txt(1073,173,'第 '+(sel+1)+' 缸',30,ink,650),pill(1298,154,107,'教学示意',accent,'#413321',34),
        steps(1073,221,333,['01','02','03','04'],sel,['cyl0','cyl1','cyl2','cyl3']),
        keyval(1074,320,328,'曲轴相位',phase+'°',accent),keyval(1074,375,328,'同相活塞',sel===0||sel===3?'1  /  4':'2  /  3'),
        line(1074,422,1405,422,edge),txt(1074,463,'看哪里',18,ink,650),
        txt(1074,508,'移动相位游标，观察活塞的相对',17,muted),txt(1074,538,'位置。第 1、4 缸同步，第 2、3 缸',17,muted),txt(1074,568,'与它们相差半圈。',17,muted),
        button(1074,634,330,'相位前进 90°','phaseNext',true,'next',52));
      const steel=url('piston'), darkSteel=url('rod');
      put(box(86,559,850,60,darkSteel,14,'#161718',3),box(64,566,40,46,steel,4),box(925,557,47,63,steel,5),
        box(85,301-explode*68,869,213,'#28292a',14,'#757476',1.5,.47));
      for(let i=0;i<4;i++){
        const x=204+i*211, a=(phase+([1,2].includes(i)?180:0))*Math.PI/180, c=i===sel?accent:'#b1b9c3';
        const q=55*Math.sin(a), xx=x+q, yy=589-55*Math.cos(a);
        const y=yy-Math.sqrt(188*188-q*q)-explode*50;
        const rodY=y+explode*50;
        put(line(x,226,x,663,c,1,.36,'6 6'),dot(x,589,70,'#34363a',i===sel?accent:'#575a5f',1.5),dot(x,589,58,'none','#76787b',1),
          dot(x,589,33,darkSteel,'#141414',4),dot(x,589,19,'#28292b','#8d9195',2),
          line(x,589,xx,yy,'#a4a4a4',26),dot(xx,yy,30,darkSteel,'#27282a',4),
          line(x,rodY,xx,yy,'#101113',30),line(x,rodY,xx,yy,'#adaeaf',25),line(x,rodY,xx,yy,'#5f6265',16),
          line(x-6,rodY,xx-6,yy,'#dbdcdd',2),dot(xx,yy,19,'#202328','#b5b7b8',5),dot(xx,yy,12,darkSteel),
          box(x-77,301-explode*68,10,210,steel,1),box(x+67,301-explode*68,10,210,steel,1),
          box(x-60,y-64,120,113,steel,9,i===sel?accent:'#202124',i===sel?3:1.5),
          box(x-60,y-57,120,5,i===sel?accent:'#313539',1),
          box(x-60,y-44,120,5,'#26292b',1),box(x-60,y-31,120,7,'#454649',1),
          box(x-43,y+37,86,13,'#323335',3),dot(x,y+5,21,'#52575e','#f4f4f4',2),dot(x,y+5,13,steel,'#17191d',3),
          tag('cyl'+i,box(x-95,191,190,486,'transparent')+dot(x,231-explode*24,17,i===sel?accent:soft,i===sel?accent:edge)+mono(x,231-explode*24,'0'+(i+1),16,i===sel?contrast:ink,650,'middle'),'检视第'+(i+1)+'缸'));
      }
      put(box(0,722,1440,132,panel),line(0,722,1440,722,edge),
        chipIcon(35,754,st.play?'pause':'play','play',st.play?'暂停':'播放',true),mono(107,775,phase+'°',32,ink,650),
        track(264,778,1128,phase/720),seq(9,i=>line(264+i*141,788,264+i*141,796,muted)+mono(264+i*141,816,i*90+'°',15,muted,500,'middle')),
        range(264,747,1128,61,'phase','曲轴相位，度',0,720,phase),
        foot('教学剖面   /   曲柄投影示意，尺寸不按比例','相位控制仅用于讲解   ·   不代表发动机实测'));
    }
    if (id===8) {
      const speed=st.wind??30, wing=st.wing!==false;
      const sample=samples.wind[speed],drag=sample[wing?2:1], force=wing?sample[3]:0;
      defs+=radial(prefix+'tunnel','#15404b','#07171d')+linear(prefix+'sil','#38616d','#122a34');
      put(wordmark(31,37),line(210,23,210,53,edge),txt(232,38,'实验工作台',18,ink,600),
        nav(['双车回放','风洞估算','造型复核'],['go9','go8','go10'],1,599,142),pill(1178,21,222,'解析示意   /   未接入 CFD','#f8cf8f','#393129',34),
        line(0,74,1440,74,edge),box(0,75,1047,628,url('tunnel')),grid(0,76,1047,626,42,'#418495',.13),
        small(38,116,'STEADY FLOW   /   01',accent),txt(38,160,'稳态来流扫描',29,ink,650),txt(262,163,'通用车体   ·   固定姿态',17,muted),
        icon('wind',826,134,accent,25),mono(852,133,speed+' m/s',24,accent,600),line(967,174,820,174,accent,1.5),path('M832 167l-14 7 14 7','none',accent,1.5));
      const profile='M112 505 L129 437 Q181 427 238 410 L354 340 Q394 319 465 318 L533 319 Q590 320 686 402 Q704 417 790 423 Q899 432 933 465 L935 507 L902 527 L866 530 A80 80 0 0 0 706 535 L365 535 A80 80 0 0 0 205 526 L146 522Z';
      put(line(70,583,975,583,'#4d7b82',2),path(profile,url('sil'),'#9ccdd0',2.3),
        path('M255 414L372 346Q398 334 466 334H528Q577 334 668 413Z','#0d222b','#5b909b',1.5),
        path('M458 333l-8 80m155 0 17 109M336 414l28 29M190 436l69-7 405-1 161 14','none','#6c99a4',1.5),
        path('M735 456l172 7 13 18-94-7Z','#9bcbce'),path('M129 451l94-9-12 16-85 8Z','#e79470'),
        ...[285,786].map(x=>dot(x,513,70,bg,'#86bac5',2)+dot(x,513,52,'#23444f','#8bb5bf',1.6)+seq(10,i=>line(x,513,x+Math.sin(i*.628)*49,513+Math.cos(i*.628)*49,'#779eab',4))+dot(x,513,14,bg,'#c3e0dc',2)));
      if(wing)put(path('M158 431l13-53h-5l-20 56M121 373l92 12-5-11-88-10Z',accent),line(150,366,111,305,accent,1.5));
      if(speed>0) put(crop('streams',0,205,1047,443,seq(12,i=>{
        const y=240+i*16.5,k=i/11;
        const d='M1064 '+y+' C886 '+y+' 812 '+(y+7)+' 727 '+(y-17-46*k)+' S551 '+(y-33-115*k)+' 435 '+(y-29-113*k)+' S232 '+(y-28-37*k)+' -18 '+(y+6-18*k);
        return path(d,'none',i%4===0?'#9bfff1':'#39cad3',i%4===0?1.9:1.1,.23+speed*.006)+
          '<path d="'+d+'" fill="none" stroke="#abfff3" opacity=".9" stroke-width="1.8" stroke-dasharray="'+(10+speed*.52)+' '+(94+i*4)+'" stroke-dashoffset="'+i*63+'"/>';
      })));
      if(wing)put(box(66,264,91,44,bg,6,edge),txt(111,286,'后翼',17,accent,600,'middle'));
      put(box(1047,75,393,628,panel),line(1047,75,1047,703,edge),small(1077,118,'CONDITIONS'),txt(1077,166,'翼面配置',21,ink,650),
        steps(1077,198,333,['无翼','仅后翼'],wing?1:0,['clean','wing']),
        keyval(1077,284,332,'空气密度','1.225 kg/m³'),keyval(1077,333,332,'后翼攻角',wing?'8°':'未启用'),line(1077,379,1409,379,edge),
        txt(1077,421,'气动阻力',17,muted),mono(1074,474,fixed(drag),44,ink,650),txt(1310,480,'N',18,muted),
        txt(1077,546,'下压力',17,muted),mono(1074,598,fixed(force),44,accent,650),txt(1310,605,'N',18,muted),
        txt(1077,663,'低阶公式估算   ·   无表面压力场',16,muted),
        box(0,703,1440,152,panel),line(0,703,1440,703,edge),small(39,742,'AIR SPEED'),mono(37,795,speed+' m/s',34,ink,650),
        track(265,778,1112,speed/80),seq(9,i=>line(265+i*139,794,265+i*139,803,muted)+mono(265+i*139,823,i*10,15,muted,500,'middle')),
        range(265,741,1112,68,'wind','来流速度，米每秒',0,80,speed),
        foot('烟线只表示来流方向   /   力值读取独立的通用车体示例','输入 assumed    ·    输出 estimated    ·    科学未验证'));
    }

    if(id===9) {
      const idx=st.time??60, [time,a,b,ax,bx]=samples.replay[idx], blue='#83b9ff', green=accent;
      const left=344,right=1378,w=right-left,cursor=left+idx/120*w, dv=b-a,dx=bx-ax;
      put(wordmark(28,39),line(211,24,211,53,edge),txt(232,38,'实验工作台',18,ink,600),
        nav(['双车回放','风洞估算','造型复核'],['go9','go8','go10'],0,599,142),pill(1216,21,182,'低阶模型   ·   未验证','#ffcf8d','#392f21',34),
        line(0,76,1440,76,edge),box(0,77,265,778,panel),line(265,77,265,855,edge),
        small(28,119,'RUN    /    01',green),txt(27,168,'减重 50 kg',26,ink,650),txt(28,210,'仅改变 B 车质量',16,muted),
        line(28,246,237,246,edge),txt(28,281,'共同条件',17,ink,600),
        keyval(28,325,207,'初速','0 m/s'),keyval(28,369,207,'坡度','0 %'),keyval(28,413,207,'翼面','均关闭'),line(28,447,236,447,edge),
        mark(36,486,'A   基准车','1 450 kg',blue),mark(36,564,'B   对比车','1 400 kg',green),
        line(28,626,237,626,edge),small(28,668,'SAMPLE'),txt(28,706,'每 0.25 s 取一帧',16,ink),txt(28,744,'回放帧  '+(idx+1)+' / 121',15,muted),
        txt(28,814,'单挡电驱   ·   直线',16,muted));
      [['当前时刻',fixed(time,2),'s',ink],['A 车速',fixed(a,2),'m/s',blue],['B 车速',fixed(b,2),'m/s',green],['位置差 B − A',sign(dx,2),'m',ink]].forEach(([k,v,u,c],i)=>{
        const x=311+i*284;
        put(txt(x,120,k,16,muted),mono(x,170,v,34,c,600),txt(x+v.length*19+14,175,u,16,muted),i===3?'':line(x+241,113,x+241,189,edge));
      });
      put(line(296,217,1405,217,edge),txt(307,253,'车速',18,ink,600),mono(357,254,'m/s',15,muted),
        line(1070,253,1110,253,blue,3),txt(1122,253,'A 基准',15,ink),line(1222,253,1262,253,green,3,1,'8 4'),txt(1275,253,'B 减重',15,ink));
      const curve=(y,h,limit,steps,series,showLabels)=>{
        const px=(i)=>left+i/120*w, py=v=>y+h-h*v/limit;
        for(let i=0;i<=steps;i++) {
          const yy=y+i/steps*h;
          put(line(left,yy,right,yy,edge,1,.6),mono(left-15,yy,fixed(limit*(1-i/steps),limit===1?1:0),14,muted,500,'end'));
        }
        for(let i=0;i<=6;i++){
          const x=left+i*w/6;
          put(line(x,y,x,y+h,edge,1,.42));
          if(showLabels) put(mono(x,y+h+26,i*5+' s',14,muted,500,'middle'));
        }
        for(const [measure,color,dash] of series){
          const d=samples.replay.map((row,i)=>(i?'L':'M')+fixed(px(i),2)+' '+fixed(py(measure(row)),2)).join('');
          if(series.length===1) {
            defs+=linear(prefix+'area','#384a2a','#181e17');
            put(path(d+'L'+right+' '+(y+h)+'H'+left+'Z',url('area'),'none',1,.58));
          }
          put('<path d="'+d+'" fill="none" stroke="'+color+'" stroke-width="3.1" stroke-dasharray="'+dash+'"/>',dot(cursor,py(measure(samples.replay[idx])),5.5,bg,color,2.5));
        }
        put(line(cursor,y,cursor,y+h,'#f6f6f6',1.3,.86,'4 5'),range(left,y,w,h,'time','时间采样点',0,120,idx));
      };
      curve(293,172,70,5,[[r=>r[1],blue,'none'],[r=>r[2],green,'10 5']],false);
      put(txt(307,516,'车速差  B − A',18,ink,600),mono(456,517,'m/s',15,muted),mono(1379,516,sign(dv,3)+' m/s',19,accent,600,'end'));
      curve(554,132,1,5,[[r=>r[2]-r[1],green,'none']],true);
      put(line(296,749,1406,749,edge),chipIcon(305,780,st.play?'pause':'play','play',st.play?'暂停':'播放',true),
        chipIcon(360,780,'next','tick','前进一个采样点'),mono(430,802,fixed(time,2)+' / 30.00 s',16,ink),track(613,802,765,idx/120),
        range(613,778,765,49,'time','时间采样点',0,120,idx),foot('点击任一曲线同步查看两车读数    /    ← → 逐帧','generic-awd-1.0.0   ·   假设输入，估算输出'));
    }
    if (id===10) {
      const details=st.detail??0, changed=!!st.changed;
      const brown='#8c510f',bronze='#fff1d8';
      put(box(0,0,1440,74,panel),wordmark(30,37),line(218,22,218,52,edge),txt(242,37,'证据复核',18,ink,600),
        nav(['设计','比较','检查'],['go1','go4','go10'],2,608,115),button(1190,15,215,changed?'还原示例版本':'模拟修改尺寸','change',false,changed?'undo':'ruler'),
        line(0,74,1440,74,edge),
        small(44,120,'REVIEW    /    FASTBACK     /    '+(changed?'DRAFT':'C'),accent),
        txt(42,180,changed?'尺寸已改，原证据不再适用':'三项检查中，两项缺少证据',34,ink,650),txt(44,235,'尾唇高度 '+(changed?'30':'25')+' mm     /     跨度 1 200 mm     /     仰角 10°',17,muted),
        paint('rear',1046,84,298,.3),line(42,276,1395,276,edge),
        txt(46,319,'检查项',18,ink,650),txt(305,319,'当前值',16,muted),txt(497,319,'状态',16,muted),
        box(754,301,642,508,panel,12,edge));
      const items=[['组件质量','含安装件 ≤ 3 kg',changed?'—':'3.00 kg',changed?'需重算':'示例可算'],['尾门间隙','保留开合空间','—','缺少证据'],['阻力变化','相对原版','—','缺少证据']];
      items.forEach(([a,b,val,state],i)=>{
        const y=354+i*116,current=details===i,okay=i===0&&!changed;
        put(tag('evidence'+i,box(42,y,674,104,current?'#e1eee8':panel,9,current?accent:edge,current?1.7:1)+
          txt(68,y+34,a,19,ink,600)+txt(68,y+72,b,15,muted)+mono(303,y+52,val,20,ink,600)+pill(492,y+35,114,state,okay?accent:brown,okay?'#cde6da':bronze,34)+
          icon('arrow',674,y+52,current?accent:muted,20),a+'的依据','aria-pressed="'+current+'"'));
      });
      put(icon('info',54,749,muted),txt(74,748,'“未知”不按零值处理。计算完成也不代表科学验证通过。',16,muted),
        icon('file',800,350,accent,24),txt(828,349,['组件质量依据','尾门间隙依据','阻力变化依据'][details],23,ink,650),
        pill(1239,332,124,changed?'当前草稿':'示例版本 C',accent,soft,34),line(788,390,1360,390,edge));
      if(details===0 && !changed){
        put(keyval(791,432,565,'实体体积  ·  假设','0.001 m³'),keyval(791,484,565,'材料密度  ·  假设','2 700 kg/m³'),
          keyval(791,536,565,'安装件质量  ·  假设','0.30 kg'),box(789,582,571,65,soft,7),
          mono(1075,615,'0.001 × 2700 + 0.30 = 3.00 kg',22,accent,600,'middle'),
          txt(791,695,'达到示例上限，未留余量。体积来自演示输入，',16,muted),txt(791,726,'并非从当前造型测得。',16,muted));
      } else {
        const info=[
          ['原计算仅属于 C','尺寸从 25 mm 改为 30 mm。','需要新版本的实体体积、材料与安装件依据。','原版本保留，不复用其质量结论。'],
          ['缺少开启轨迹','当前版本没有尾门开合全过程的几何记录。','需检查尾唇与尾门、尾灯区域的最小间隙。','机盖开合动画不能替代尾门运动。'],
          ['缺少同工况结果','当前版本没有同几何、同条件的阻力对照。','需补充可追溯的测量或经核对的计算记录。','通用车体的烟线不能用于推断本车阻力。']
        ][details];
        put(box(787,428,570,72,bronze,8),icon('info',816,464,brown,22),txt(843,464,info[0],21,brown,600),
          txt(789,549,info[1],18,ink),txt(789,602,info[2],18,ink),txt(789,679,info[3],17,muted),
          button(789,724,185,'回到版本对照','go4',false,'back'));
      }
      put(foot('示例复核   /   假设输入   ·   未经科学验证','离线评审    /    不发送数据'));
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 900" width="1440" height="900" role="group" aria-label="'+escape(first[id-1])+'" font-family="Segoe UI, Microsoft YaHei, PingFang SC, sans-serif"><title>'+first[id-1]+'</title><defs>'+defs+'</defs>'+out+'</svg>';
  }
  return {draw};
})();
