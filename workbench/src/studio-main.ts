import {loadNativeDisplay} from './display-loader.ts';
import type {DisplayGroup, NativeDisplayPacket} from './display-loader.ts';
import {ENGINE_MODES, HOOD_SPEEDS, TEACHING_RPM, createSession, reduceSession, requestPose} from './studio-session.ts';
import type {StudioAction, StudioPose, StudioSession} from './studio-session.ts';
import {StudioView} from './studio-view.ts';
import type {StudioSelection} from './studio-view.ts';

const root = document.querySelector('#studio-app');
if (!(root instanceof HTMLElement)) throw new Error('缺少造型工作台根节点。');

const viewHost = document.createElement('div');
viewHost.id = 'studio-view';
const status = document.createElement('output');
status.id = 'studio-status';
status.setAttribute('role', 'status');
const selection = document.createElement('output');
selection.id = 'studio-selection';
const frame = document.createElement('output');
frame.id = 'studio-frame';
const groups = document.createElement('div');
groups.id = 'studio-groups';
let session: StudioSession = createSession();
let packet: NativeDisplayPacket | null = null;
let hiddenOwners: string[] = [];
let hiddenWheels: string[] = [];
let loading = false;
let dirty = false;
let disposed = false;
let notice = '';
let loadedStructural = '';
let loadedPhase = Number.NaN;
let loadedSupport = Number.NaN;
let abort = new AbortController();
const view = new StudioView(viewHost);

function button(id: string, label: string, run: () => void): HTMLButtonElement {
  const element = document.createElement('button');
  element.type = 'button';
  element.id = id;
  element.textContent = label;
  element.addEventListener('click', run);
  return element;
}
function select(id: string, label: string, options: readonly (readonly [string, string])[], run: (value: string) => void): HTMLLabelElement {
  const wrap = document.createElement('label');
  wrap.textContent = label + ' ';
  const element = document.createElement('select');
  element.id = id;
  for (const [value, text] of options) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = text;
    element.append(option);
  }
  element.addEventListener('change', () => run(element.value));
  wrap.append(element);
  return wrap;
}
function slider(id: string, label: string, min: number, max: number, step: number, run: (value: number) => void): HTMLLabelElement {
  const wrap = document.createElement('label');
  wrap.htmlFor = id;
  const name = document.createElement('span');
  name.textContent = label;
  const element = document.createElement('input');
  element.type = 'range';
  element.id = id;
  element.min = String(min);
  element.max = String(max);
  element.step = String(step);
  element.addEventListener('input', () => { if (element.value !== '' && Number.isFinite(element.valueAsNumber)) run(element.valueAsNumber); });
  wrap.append(name, element);
  return wrap;
}

function act(action: StudioAction, reload = false): void {
  session = reduceSession(session, action);
  paint();
  if (reload) void pump();
}

const toolbar = document.createElement('div');
toolbar.className = 'studio-toolbar';
toolbar.append(
  button('studio-play', '播放', () => act({type: 'play'})),
  button('studio-pause', '暂停', () => act({type: 'pause'})),
  button('studio-reset', '重置会话', () => { hiddenOwners = []; hiddenWheels = []; act({type: 'reset'}, true); }),
  button('studio-cancel', '取消加载', () => {
    abort.abort();
    abort = new AbortController();
    dirty = false;
    notice = '未完成的请求可重试。';
    session = reduceSession(session, {type: 'fail', message: '已取消加载。'});
    paint();
  }),
  button('studio-retry', '重试', () => { session = reduceSession(session, {type: 'clear-error'}); void pump(); }),
  button('studio-reset-view', '重置视图', () => view.resetCamera(packet)),
);
const controls = document.createElement('div');
controls.className = 'studio-controls';
controls.append(
  select('studio-object', '对象', [['body', '整车'], ['engine', '独立 I4']], value => act({type: 'object', object: value === 'engine' ? 'engine' : 'body'}, true)),
  select('studio-mode', 'I4 模式', ENGINE_MODES.map((label, mode) => [String(mode), label] as const), value => act({type: 'mode', mode: Number(value)}, true)),
  select('studio-clock', '播放', [['hood', '机盖开合'], ['cycle', '教学循环']], value => act({type: 'clock', clock: value === 'cycle' ? 'cycle' : 'hood'})),
  select('studio-rpm', '教学转速', TEACHING_RPM.map(rpm => [String(rpm), rpm + ' RPM'] as const), value => act({type: 'rpm', rpm: Number(value)})),
  select('studio-hood-speed', '机盖速度', HOOD_SPEEDS.map(speed => [String(speed), speed + ' °/s'] as const), value => act({type: 'hoodSpeed', degPerS: Number(value)})),
  slider('studio-hood', '机盖 0–65°', 0, 65, 5, degrees => act({type: 'hood', degrees}, true)),
  slider('studio-phase', '曲轴相位 0–720°', 0, 720, 15, degrees => act({type: 'phase', degrees}, true)),
);
const electric = document.createElement('label');
const electricInput = document.createElement('input');
electricInput.type = 'checkbox';
electricInput.id = 'studio-electric';
electric.append(electricInput, document.createTextNode(' 电机舱示意（整车显示，不是动力基线）'));
electricInput.addEventListener('change', () => act({type: 'electric', enabled: electricInput.checked}, true));
const wire = document.createElement('label');
const wireInput = document.createElement('input');
wireInput.type = 'checkbox';
wireInput.id = 'studio-wireframe';
wire.append(wireInput, document.createTextNode(' 线框'));
wireInput.addEventListener('change', () => view.setWireframe(wireInput.checked));
controls.append(electric, wire);
const sidebar = document.createElement('aside');
sidebar.append(toolbar, controls, groups, selection);
const stage = document.createElement('section');
stage.className = 'studio-stage';
stage.append(viewHost, status, frame);
root.append(sidebar, stage);

function paint(): void {
  const pose = session.pose;
  const object = document.querySelector('#studio-object');
  const mode = document.querySelector('#studio-mode');
  const clock = document.querySelector('#studio-clock');
  const rpm = document.querySelector('#studio-rpm');
  const hoodSpeed = document.querySelector('#studio-hood-speed');
  const hood = document.querySelector('#studio-hood');
  const phase = document.querySelector('#studio-phase');
  if (object instanceof HTMLSelectElement && document.activeElement !== object) object.value = pose.object;
  if (mode instanceof HTMLSelectElement) { mode.disabled = pose.object !== 'engine'; if (document.activeElement !== mode) mode.value = String(pose.mode); }
  if (clock instanceof HTMLSelectElement && document.activeElement !== clock) clock.value = session.clock;
  if (rpm instanceof HTMLSelectElement && document.activeElement !== rpm) rpm.value = String(session.rpm);
  if (hoodSpeed instanceof HTMLSelectElement && document.activeElement !== hoodSpeed) hoodSpeed.value = String(session.hoodSpeed);
  if (hood instanceof HTMLInputElement) { hood.disabled = pose.object !== 'body'; if (document.activeElement !== hood) hood.value = String(pose.hoodDeg); }
  if (phase instanceof HTMLInputElement && document.activeElement !== phase) phase.value = String(pose.phaseDeg);
  electricInput.checked = session.electricPreferred;
  electricInput.disabled = pose.object !== 'body';
  const play = document.querySelector('#studio-play');
  if (play instanceof HTMLButtonElement) play.disabled = session.playing;
  const pause = document.querySelector('#studio-pause');
  if (pause instanceof HTMLButtonElement) pause.disabled = !session.playing;
  const displayed = view.displayed;
  const shown = displayed ? `已显示 ${displayed.object === 'body' ? '整车' : '独立 I4'} · 模式 ${ENGINE_MODES[displayed.mode] ?? displayed.mode} · 机盖 ${Number(displayed.hoodDeg.toFixed(1))}° · 相位 ${displayed.phaseDeg.toFixed(1)}°` : '尚未显示';
  const requested = `控制 · 机盖 ${pose.hoodDeg.toFixed(1)}° · 相位 ${pose.phaseDeg.toFixed(1)}°`;
  if (!loading) status.textContent = [session.error, notice, session.playing ? '播放中' : '已暂停', requested, shown].filter(Boolean).join(' · ');
  const p50 = view.frameP50();
  frame.textContent = p50 === null ? '软件帧间隔：采样中（不是车辆验证）' : `软件帧间隔 p50 ${p50.toFixed(1)} ms（渲染延迟，不是车辆验证）`;
}

function renderGroups(): void {
  groups.replaceChildren();
  const title = document.createElement('h2');
  title.textContent = '零件显示';
  groups.append(title);
  for (const group of packet?.groups ?? []) {
    const row = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.dataset.group = group.id;
    input.checked = group.status !== 'unavailable' && !hiddenOwners.includes(group.owner || group.id);
    input.disabled = group.status !== 'separable';
    input.addEventListener('change', () => {
      const owner = group.owner || group.id;
      hiddenOwners = input.checked ? hiddenOwners.filter(id => id !== owner) : [...hiddenOwners, owner];
      view.setHidden(hiddenOwners, hiddenWheels);
    });
    row.append(input, document.createTextNode(` ${labelGroup(group)} · ${group.status}`));
    const reason = document.createElement('small');
    reason.textContent = group.reason;
    row.append(reason);
    groups.append(row);
  }
  if (packet?.wheelInstances.length) {
    const wheels = document.createElement('div');
    wheels.className = 'studio-wheels';
    for (const id of packet.wheelInstances) {
      const row = document.createElement('label');
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.dataset.wheel = id;
      input.checked = !hiddenWheels.includes(id);
      input.addEventListener('change', () => {
        hiddenWheels = input.checked ? hiddenWheels.filter(wheel => wheel !== id) : [...hiddenWheels, id];
        view.setHidden(hiddenOwners, hiddenWheels);
      });
      row.append(input, document.createTextNode(' 车轮 ' + id));
      wheels.append(row);
    }
    groups.append(wheels);
  }
}

function labelGroup(group: DisplayGroup): string {
  const names: Record<string, string> = {body: '车身', cabin: '玻璃座舱', wheels: '车轮', engine: '机舱 / 发动机', drivetrain: '传动', suspension: '悬架', aeroTrim: '饰件', interior: '座舱内件'};
  return names[group.id] ?? group.id;
}

function showSelection(value: StudioSelection | null): void {
  selection.textContent = value ? `选中 ${value.component}${value.instance ? ' · ' + value.instance : ''} · 组 ${value.owner}` : '点击画面选择可见零件。';
}

function structuralKey(pose: StudioPose): string {
  return [pose.object, pose.mode, pose.electric, pose.effects].join('|');
}

async function fetchPacket(path: string, payload: unknown, signal: AbortSignal): Promise<NativeDisplayPacket> {
  const response = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload), signal, cache: 'no-store'});
  const body: unknown = await response.json();
  if (!response.ok || !body || typeof body !== 'object') throw new Error(messageOf(body) || '显示请求失败。');
  const record = body as {baseUrl?: unknown; trust?: unknown};
  if (typeof record.baseUrl !== 'string' || !record.trust) throw new Error(messageOf(body) || '显示准入不完整。');
  const trust = record.trust as {manifestSha256?: unknown; displayAssetHash?: unknown; sourceInputSha256?: unknown};
  if (typeof trust.manifestSha256 !== 'string' || typeof trust.displayAssetHash !== 'string' || typeof trust.sourceInputSha256 !== 'string') throw new Error('显示身份不完整。');
  return loadNativeDisplay({baseUrl: new URL(record.baseUrl, location.origin).href, trust: {manifestSha256: trust.manifestSha256, displayAssetHash: trust.displayAssetHash, sourceInputSha256: trust.sourceInputSha256}, signal});
}

function applyLiveHood(): void {
  const hood = session.pose.object === 'body' ? session.pose.hoodDeg : 0;
  view.setHood(hood, session.pose.object === 'body' && hood > 0.1);
}

async function pump(): Promise<void> {
  if (loading) { dirty = true; return; }
  loading = true;
  const signal = abort.signal;
  let pending = '显示包';
  paint();
  try {
    do {
      dirty = false;
      const pose = requestPose(session.pose);
      const structural = structuralKey(pose);
      if (!packet || structural !== loadedStructural) {
        pending = '显示包';
        notice = '';
        status.textContent = '正在向原生显示导出器请求姿态…';
        const base = pose.object === 'body' ? {...pose, hoodDeg: 0} : pose;
        const next = await fetchPacket('/api/studio/display', base, signal);
        if (signal.aborted || disposed) return;
        view.show(next);
        packet = next;
        view.setHidden(hiddenOwners, hiddenWheels);
        renderGroups();
        loadedStructural = structural;
        loadedPhase = base.phaseDeg;
        loadedSupport = pose.hoodDeg === 0 ? 0 : Number.NaN;
      }
      applyLiveHood();
      if (pose.object === 'body' && pose.hoodDeg > 0 && loadedSupport !== pose.hoodDeg) {
        pending = '机盖撑杆';
        const supports = await fetchPacket('/api/studio/part', {pose, component: 'hood-supports'}, signal);
        if (signal.aborted || disposed) return;
        view.replaceComponents(supports, ['hood-supports'], pose.hoodDeg);
        loadedSupport = pose.hoodDeg;
      }
      if (loadedPhase !== pose.phaseDeg) {
        const movingPose = pose.object === 'body' ? {...pose, hoodDeg: 0, effects: false} : pose;
        pending = '发动机运动件';
        const moving = await fetchPacket('/api/studio/part', {pose: movingPose, component: 'engine-moving'}, signal);
        if (signal.aborted || disposed) return;
        view.replaceComponents(moving, ['engine-moving']);
        loadedPhase = pose.phaseDeg;
      }
      applyLiveHood();
      notice = pose.object === 'body' ? '机盖按铰链矩阵更新' : '曲轴相位只替换运动件';
    } while (dirty && !disposed);
  } catch (error) {
    if (disposed || signal.aborted || (error instanceof Error && error.name === 'AbortError')) return;
    session = reduceSession(session, {type: 'fail', message: error instanceof Error ? error.message : String(error)});
    notice = `${pending}未更新，可重试。`;
  } finally {
    loading = false;
    paint();
    // Cancel clears dirty. Only a new request during abort can set it again.
    if (signal.aborted && dirty && !disposed) void pump();
  }
}

function messageOf(value: unknown): string {
  if (!value || typeof value !== 'object' || !('error' in value)) return '';
  const error = value.error;
  return typeof error === 'string' ? error : '';
}

view.dom.addEventListener('click', event => showSelection(view.pick(event.clientX, event.clientY)));
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') { view.clearSelection(); showSelection(null); }
  if (event.key === ' ' && !(event.target instanceof HTMLInputElement) && !(event.target instanceof HTMLSelectElement)) {
    event.preventDefault();
    act(session.playing ? {type: 'pause'} : {type: 'play'});
  }
});
window.addEventListener('resize', () => view.resize());
new ResizeObserver(() => view.resize()).observe(viewHost);
window.addEventListener('pagehide', () => { disposed = true; abort.abort(); view.dispose(); }, {once: true});
let last = performance.now();
function tick(now: number): void {
  if (disposed) return;
  const elapsed = Math.min(0.25, (now - last) / 1000);
  last = now;
    if (session.playing) {
    const before = requestPose(session.pose);
    session = reduceSession(session, {type: 'tick', elapsedS: elapsed});
    applyLiveHood();
    let after = before;
    try { after = requestPose(session.pose); } catch (error) { status.textContent = error instanceof Error ? error.message : String(error); }
    if (before.hoodDeg !== after.hoodDeg || before.phaseDeg !== after.phaseDeg || before.object !== after.object || before.mode !== after.mode) void pump();
    paint();
  }
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);
setInterval(() => { if (!disposed) frame.textContent = view.frameP50() === null ? frame.textContent : `软件帧间隔 p50 ${view.frameP50()!.toFixed(1)} ms（渲染延迟，不是车辆验证）`; }, 1000);
paint();
showSelection(null);
void pump();

declare global {
  var studioQa: {snapshot: () => unknown} | undefined;
}
globalThis.studioQa = {snapshot: () => ({
  playing: session.playing, error: session.error, pose: session.pose, displayed: view.displayed,
  status: status.textContent, selection: selection.textContent, view: view.snapshot(),
  packet: packet ? {
    object: packet.object, mode: packet.mode, hoodDegrees: packet.hoodDegrees, crankRadians: packet.crankRadians,
    engineeringBodyId: packet.engineeringBodyId, solverReady: packet.solverReady, mapEligible: packet.mapEligible,
    scientificStatus: packet.scientificStatus,
  } : null,
})};
