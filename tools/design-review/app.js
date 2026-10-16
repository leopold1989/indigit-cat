'use strict';

// Offline design preview: these keyframes are illustration, never solver output.
const frames = [
  {time: 0, speed: 0, distance: 0}, {time: 2, speed: 22.6, distance: 6.3},
  {time: 4, speed: 49.1, distance: 26.2}, {time: 6, speed: 72.4, distance: 65.8},
  {time: 8, speed: 92.3, distance: 110.7}, {time: 10, speed: 109.5, distance: 166.8},
  {time: 12, speed: 117.3, distance: 230.4}
];
let frameIndex = 3;
let playback = null;
const playButton = document.querySelector('#play');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
const chart = document.querySelector('#speed-chart');

function paintChart() {
  // Match the SVG coordinate space to CSS pixels, keeping labels readable on phones.
  const width = Math.max(240, chart.getBoundingClientRect().width);
  const height = 160;
  const bounds = {left: 40, right: width - 16, top: 18, bottom: 128};
  const x = time => bounds.left + time / 12 * (bounds.right - bounds.left);
  const y = speed => bounds.bottom - speed / 120 * (bounds.bottom - bounds.top);
  const line = frames.map((frame, index) => `${index ? 'L' : 'M'}${x(frame.time)} ${y(frame.speed)}`).join(' ');
  const grid = [0, 40, 80, 120].map(value => `<path d="M${bounds.left} ${y(value)}H${bounds.right}"/>`).join('');
  const yLabels = [0, 40, 80, 120].map(value => `<text x="${bounds.left - 9}" y="${y(value) + 4}" text-anchor="end">${value}</text>`).join('');
  const xLabels = [0, 3, 6, 9, 12].map(value => `<text x="${x(value)}" y="152" text-anchor="${value === 0 ? 'start' : value === 12 ? 'end' : 'middle'}">${value === 12 ? '12 s' : value}</text>`).join('');
  const current = frames[frameIndex];
  chart.setAttribute('viewBox', `0 0 ${width} ${height}`);
  chart.innerHTML = `<g class="chart-grid">${grid}</g><g class="chart-labels">${yLabels}${xLabels}</g><path class="chart-fill" d="${line} L${x(12)} ${bounds.bottom} L${bounds.left} ${bounds.bottom} Z"/><path class="chart-line" d="${line}"/><path id="chart-cursor" class="chart-cursor" d="M${x(current.time)} ${bounds.top}V${bounds.bottom}"/><circle id="chart-current" cx="${x(current.time)}" cy="${y(current.speed)}" r="3.5" fill="#73e0c3" data-time="${current.time}" data-speed="${current.speed}"/>`;
}

function paintFrame() {
  const frame = frames[frameIndex];
  document.querySelector('#speed-value').textContent = frame.speed.toFixed(1);
  document.querySelector('#time-value').textContent = frame.time.toFixed(3);
  document.querySelector('#distance-value').textContent = frame.distance.toFixed(1);
  paintChart();
}
function stopPlayback(label = '示例已暂停') {
  clearInterval(playback);
  playback = null;
  playButton.textContent = '▷ 播放界面演示';
  document.querySelector('#demo-state').textContent = label;
}
function selectTab(button, tabs) {
  tabs.forEach(tab => {
    const selected = tab === button;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex = selected ? 0 : -1;
    document.getElementById(tab.getAttribute('aria-controls')).hidden = !selected;
  });
}
document.querySelectorAll('[role="tablist"]').forEach(list => {
  const tabs = [...list.querySelectorAll('[role="tab"]')];
  tabs.forEach((button, index) => {
    button.addEventListener('click', () => {
      selectTab(button, tabs);
      if (list.classList.contains('workspace-tabs') && button.id !== 'tab-lab') stopPlayback();
    });
    button.addEventListener('keydown', event => {
      const offset = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
      if (!offset && event.key !== 'Home' && event.key !== 'End') return;
      event.preventDefault();
      const target = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + offset + tabs.length) % tabs.length;
      tabs[target].click();
      tabs[target].focus();
    });
  });
});
function reflectMotionPreference() {
  if (reducedMotion.matches) {
    stopPlayback('减少动画模式 · 可单步查看示例');
    playButton.disabled = true;
    playButton.title = '尊重系统减少动画设置；仍可使用单步示例';
  } else {
    playButton.disabled = false;
    playButton.title = '';
    stopPlayback();
  }
}
playButton.addEventListener('click', () => {
  if (playback) return stopPlayback();
  if (reducedMotion.matches) return;
  playButton.textContent = 'Ⅱ 暂停界面演示';
  document.querySelector('#demo-state').textContent = '正在播放预置示例';
  if (frameIndex === frames.length - 1) frameIndex = 0;
  paintFrame();
  playback = setInterval(() => {
    frameIndex += 1;
    paintFrame();
    if (frameIndex === frames.length - 1) stopPlayback('预置示例播放结束');
  }, 850);
});
document.querySelector('#step').addEventListener('click', () => {
  stopPlayback();
  frameIndex = (frameIndex + 1) % frames.length;
  paintFrame();
});
document.querySelector('#reset').addEventListener('click', () => {
  stopPlayback();
  frameIndex = 0;
  paintFrame();
});
reducedMotion.addEventListener('change', reflectMotionPreference);
reflectMotionPreference();
paintFrame();
new ResizeObserver(paintChart).observe(chart);

const tasks = [
  {title:'代码状态与工程复核记录', pass:true, action:false, detail:'历史任务已交付 PR #13 状态核对与 <span class="nb"><span class="nb">REV-004</span></span> 工程复核记录。基线代码现已包含 <span class="nb">ee1da6d</span>；GitHub PR 页面当前状态未查。', next:'历史工程记录不等于当前 HEAD 或科学验收。', link:'reviews/REV-004.md'},
  {title:'原始文件恢复与散列核对', pass:true, action:true, detail:'五个原始文件字节恢复及散列核对已有交付，关闭原件 hash 不符的当前阻塞。', next:'数据身份、参数转录、许可与整车验证仍需分别核准。', link:'NEXT_STEPS.md'},
  {title:'数据校验入口与失败场景', pass:true, action:false, detail:'data.* 正常散列与篡改、缺失、清单错误等工程校验入口及历史输出已交付。', next:'本次没有重跑 CTest，不声称当前工作树通过。', link:'NEXT_STEPS.md'},
  {title:'声明边界与灰名单草案', pass:true, action:true, detail:'黑 / 灰 / 白名单及“区间一致（未验证）”声明草案已交付；文本尚待签批。', next:'用户逐项签批；不能用方向批准代替文本生效。', link:'requirements/prd-revision-drafts/ACC-REV-002-graylist.md'},
  {title:'D3 代理车方法预登记', pass:true, action:true, detail:'D3 四试验盘点、2020 AWD 代理车方法与能力缺口交接已落盘。未运行真实对照。', next:'补必要接口、数据身份及授权；不能转作 2024 RWD 基线验证。', link:'evidence/EVD-005-proxy-method.md'},
  {title:'替代参数任务', pass:false, action:true, detail:'G2–G6 未获逐项签批，任务尚未启动。', next:'由用户在灰名单批准栏逐项留痕；当前保持未启动。', link:'requirements/prd-revision-drafts/ACC-REV-002-graylist.md'},
  {title:'固定源码中性包与工程证据', pass:true, action:true, detail:'历史固定源码包与 <span class="nb">148/148</span> CTest、导出 / 重放等工程证据已交付；只对其固定源码和场景有效。', next:'format-check 既有失败 / <span class="nb">issue #14</span> 仍开放；本次未构建或重新测量。', link:'NEXT_STEPS.md'},
  {title:'许可账本与干净机交接', pass:true, action:true, detail:'许可账本与操作交接完成。干净 Windows：NOT-RUN；许可证仍待核。', next:'取得环境与权限后补验收证据；安装包产生过不等于发布放行。', link:'evidence/status-change-drafts/LICENSE-LEDGER-001.md'},
  {title:'数据请求与 EPA 缺口清单', pass:true, action:true, detail:'数据请求草案与 EPA 缺口复查表已完成；请求保持 DRAFT / UNSENT。', next:'外部联系需单独授权；不声称已获反馈或数据许可。', link:'evidence/status-change-drafts/DATA-REQUEST-001.md'},
  {title:'数据止损与事实纠偏', pass:true, action:true, detail:'数据缺失止损安排及事实纠偏已记录；未放宽冻结门槛。', next:'待用户审阅创业备选草案，逐项判断下一批投入。', link:'NEXT_STEPS.md'},
  {title:'外部 CFD 任务工程需求', pass:true, action:true, detail:'资源清单与失败契约需求已形成文档；未实现或执行 CFD 科学运行。', next:'<span class="nb"><span class="nb">REQ-017</span></span> 仍为草案；真实三网格 AeroMap 科学证据缺失。', link:'requirements/REQ-017.md'},
  {title:'证据卡字段与声明边界', pass:true, action:true, detail:'证据卡模板补齐“区间一致（未验证）”字段与 ≤5% 边界。', next:'G11 文本仍待用户签批；不代签科学验证。', link:'evidence/TEMPLATE.md'}
];
const taskContainer = document.querySelector('#tasks');
tasks.forEach((task, index) => {
  const detail = document.createElement('details');
  detail.className = 'task';
  detail.dataset.pass = String(task.pass);
  detail.dataset.action = String(task.action);
  // Content is a fixed, reviewed local snapshot, with no remote input.
  detail.innerHTML = `<summary><span class="task-id">${String(index + 1).padStart(2,'0')}</span><span class="task-title">${task.title}</span><span class="task-status ${task.pass ? '' : 'pending'}">${task.pass ? 'PASS' : 'NOT-STARTED'}</span></summary><div class="task-content"><p>${task.detail}</p><p class="next-action">后续：${task.next}</p><a href="../../docs/${task.link}">核对文档出处 →</a></div>`;
  taskContainer.append(detail);
});
document.querySelectorAll('[data-filter]').forEach(button => {
  button.addEventListener('click', () => {
    document.querySelectorAll('[data-filter]').forEach(item => {
      item.classList.toggle('selected', item === button);
      item.setAttribute('aria-pressed', String(item === button));
    });
    let count = 0;
    document.querySelectorAll('.task').forEach(task => {
      const filter = button.dataset.filter;
      const visible = filter === 'all' || (filter === 'pass' && task.dataset.pass === 'true') || (filter === 'pending' && task.dataset.pass === 'false') || (filter === 'action' && task.dataset.action === 'true');
      task.hidden = !visible;
      if (visible) count += 1;
    });
    document.querySelector('#task-count').textContent = `${count} 项`;
  });
});

const options = [
  ['工程质量','先形成可检查的可靠演示基础。','缩小候选版本范围，只保留有工程证据的功能；固定提交、配置和依赖。','桌面部署受阻时，先交付内部 CLI 与可复现记录；桌面验收继续开放。'],
  ['状态与证据','结论只覆盖可以取得的证据。','原日志取不回时标记证据不可取得，重跑当前交付必要的检查。','检查也不能执行时保留“未测”，从本期承诺中移出该能力。'],
  ['内测包','先核对环境、许可与使用价值。','无干净 Windows 时，由负责人远程演示并访谈；不计独立安装成功。','再分发权不明时仅带自建假设案例；软件依赖许可仍须核查。'],
  ['真实对照','证据目标收敛到数据支持的范围。','独立公开参考案例先做子系统或明确工况对照，不转为基线车验证。','与有授权数据的实验室合作，提供导入、实验管理与复现能力。'],
  ['燃油主线','真实油耗预测继续等待地图证据。','公开可追溯地图可建立独立教学案例，保留原地图身份。','地图仍缺失时仅保留 assumed 教学机械量与参数变化；真实油耗不可用。'],
  ['CFD','工程工具与车辆气动研究分别交付。','用许可明确的通用案例检查任务、资源、取消与失败路径；范围限 <span class="nb"><span class="nb">REQ-017</span></span>。','环境或预算不足时只做可检查接口与失败路径，真实求解保持未执行。'],
  ['首家试用','先确认真实任务与采用意愿。','机构流程慢时邀请教师或实验负责人做需求访谈；外联需另行授权。','若认可流程但不用车型模型，探索客户自带数据与复现服务。'],
  ['D3 双电机代理车','限制新增模型投入，保留数据身份。','先做数据质量、通道、单位、时基与来源工程切片，不算 <span class="nb"><span class="nb">REQ-016</span></span> 整体完成。','若仍需大量新增模型，暂存数据与方案，寻找适配现有燃油能力的参考。']
];
options.forEach(([title, lead, b, c], index) => {
  const article = document.createElement('article');
  article.className = 'panel option';
  article.innerHTML = `<div class="option-number">OPTION ${String(index + 1).padStart(2,'0')} / DRAFT</div><h3>${title}</h3><p>${lead}</p><details><summary>展开预备方案 B / C</summary><p><strong>方案 B</strong><br>${b}</p><p><strong>方案 C</strong><br>${c}</p><a href="../../docs/NEXT_STEPS.md">原文与适用条件 →</a></details>`;
  document.querySelector('#options').append(article);
});

const dialog = document.querySelector('#record-dialog');
document.querySelector('#record-info').addEventListener('click', () => dialog.showModal());
document.querySelectorAll('.dialog-close,.dialog-done').forEach(button => button.addEventListener('click', () => dialog.close()));
document.addEventListener('visibilitychange', () => { if (document.hidden) stopPlayback(); });
