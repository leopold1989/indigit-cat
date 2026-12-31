import {designMountDiagnostic, loadNativeDisplay} from './display-loader.ts';
import {applyPresentationMount, presentationMountStep} from './studio-presentation.ts';
import type {DisplayGroup, NativeDisplayPacket} from './display-loader.ts';
import {ENGINE_MODES, HOOD_SPEEDS, TEACHING_RPM, createSession, reduceSession, requestPose} from './studio-session.ts';
import type {StudioAction, StudioPose, StudioSession} from './studio-session.ts';
import {REVIEW_CAMERAS, STRIPE_POSITIONS, StudioView, surfaceFromKey} from './studio-view.ts';
import type {ReviewShotSurface, StudioSelection, StripePosition} from './studio-view.ts';
import {adjacentVersion, STUDIO_MOUNTS} from './studio-design/editor-contract.ts';
import type {StudioEditorHooks} from './studio-design/editor-contract.ts';
import {connectManualStudio} from './studio-design/connect.ts';
import type {DesignStore} from './studio-design/editor.ts';
import {displayDegrees, displayMillimetres, formatDisplayNumber, headRevision} from './studio-design/revision.ts';
import {applyStudioPanelVisibility, closeStudioMoreMenu} from './studio-panel-visibility.ts';

const root = document.querySelector('#studio-app');
if (!(root instanceof HTMLElement)) throw new Error('缺少造型工作台根节点。');
const viewHost = required('#studio-view');
const status = requiredOutput('#studio-status');
const selection = requiredOutput('#studio-selection');
const frame = requiredOutput('#studio-frame');
const groups = required('#studio-groups');
const sessionHost = required('#studio-session');
const editorHost = required('#studio-editor');
const versionStrip = required('#studio-version-strip');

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
let bodySelection: StudioSelection | null = null;
let surface: 'paint' | 'clay' = 'paint';
let versionSignature = '';
let designNotice = '';
const abort = {current: new AbortController()};
const view = new StudioView(viewHost);
const studio = connectManualStudio({
  viewport: view,
  pointerTarget: view.dom,
  store: browserDesignStore(),
  root: document,
});
const editor = studio.editor;

function required(selector: string): HTMLElement {
  const element = document.querySelector(selector);
  if (!(element instanceof HTMLElement)) throw new Error(`缺少 ${selector}。`);
  return element;
}
function requiredOutput(selector: string): HTMLOutputElement {
  const element = document.querySelector(selector);
  if (!(element instanceof HTMLOutputElement)) throw new Error(`缺少 ${selector}。`);
  return element;
}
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
function numberField(id: string, label: string, min: number, max: number, step: number, apply: (value: number) => void): HTMLLabelElement {
  const wrap = document.createElement('label');
  wrap.htmlFor = id;
  const name = document.createElement('span');
  name.textContent = label;
  const element = document.createElement('input');
  element.type = 'number';
  element.id = id;
  element.min = String(min);
  element.max = String(max);
  element.step = String(step);
  element.inputMode = 'decimal';
  element.addEventListener('change', () => {
    if (!Number.isFinite(element.valueAsNumber)) return;
    try { apply(element.valueAsNumber); designNotice = ''; }
    catch (error) { designNotice = error instanceof Error ? error.message : String(error); }
    paint();
  });
  element.addEventListener('blur', () => {
    if (document.activeElement === element) return;
    syncDimensionField(element);
  });
  element.addEventListener('keydown', event => {
    if (event.key !== 'Enter') return;
    event.preventDefault();
    if (!Number.isFinite(element.valueAsNumber)) return;
    try {
      apply(element.valueAsNumber);
      editor.commit();
      designNotice = '尺寸已写入当前版本。';
    } catch (error) {
      designNotice = error instanceof Error ? error.message : String(error);
    }
    paint();
  });
  wrap.append(name, element);
  return wrap;
}
function setSurface(mode: 'paint' | 'clay'): void {
  surface = mode;
  view.setReviewSurface(mode);
  paint();
}
let presentation: 'design' | 'native' = 'design';
function setPresentation(next: 'design' | 'native'): void {
  presentation = next;
  void pump();
}
function act(action: StudioAction, reload = false): void {
  session = reduceSession(session, action);
  paint();
  if (reload) void pump();
}
function designAct(run: () => void, success: string): void {
  try {
    run();
    designNotice = success;
  } catch (error) {
    designNotice = error instanceof Error ? error.message : String(error);
  }
  paint();
}

const toolbar = document.createElement('div');
toolbar.className = 'studio-toolbar';
toolbar.append(
  button('studio-play', '播放', () => act({type: 'play'})),
  button('studio-pause', '暂停', () => act({type: 'pause'})),
  button('studio-reset', '重置会话', () => { hiddenOwners = []; hiddenWheels = []; act({type: 'reset'}, true); }),
  button('studio-cancel', '取消加载', () => { abort.current.abort(); abort.current = new AbortController(); dirty = false; session = reduceSession(session, {type: 'fail', message: '已取消加载。上一幅有效画面仍保留。'}); paint(); }),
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
const lamps = document.createElement('label');
const lampsInput = document.createElement('input');
lampsInput.type = 'checkbox';
lampsInput.id = 'studio-lamps';
lamps.append(lampsInput, document.createTextNode(' 开灯（展示状态，不计入电耗）'));
lampsInput.addEventListener('change', () => {
  if (lampsInput.checked && !view.lampDisplayAvailable()) {
    lampsInput.checked = false;
    view.setLampsLit(false);
    notice = '原生忠实没有可单独点亮的灯件。请回到造型展示再开灯。';
    paint();
    return;
  }
  notice = '';
  view.setLampsLit(lampsInput.checked);
  bodySelection = view.snapshot().selected;
  renderSelection();
});
const surfaceGroup = document.createElement('div');
surfaceGroup.className = 'studio-surface';
surfaceGroup.setAttribute('role', 'radiogroup');
surfaceGroup.setAttribute('aria-label', '表面。左右方向键在原漆和灰模之间切换。');
const surfacePaint = button('studio-surface-paint', '原漆', () => setSurface('paint'));
const surfaceClay = button('studio-surface-clay', '灰模', () => setSurface('clay'));
surfacePaint.setAttribute('role', 'radio');
surfaceClay.setAttribute('role', 'radio');
surfaceGroup.append(surfacePaint, surfaceClay);
surfaceGroup.addEventListener('keydown', event => {
  const next = surfaceFromKey(surface, event.key);
  if (!next) return;
  event.preventDefault();
  setSurface(next);
  (next === 'clay' ? surfaceClay : surfacePaint).focus();
});
const reviewCamera = document.createElement('select');
reviewCamera.id = 'studio-review-camera';
reviewCamera.setAttribute('aria-label', '复核镜头');
const reviewDefault = document.createElement('option');
reviewDefault.value = '';
reviewDefault.textContent = '产品镜头';
reviewCamera.append(reviewDefault);
for (const camera of REVIEW_CAMERAS) {
  const option = document.createElement('option');
  option.value = camera.id;
  option.textContent = camera.projection === 'orthographic' ? camera.id + ' · 正交' : camera.id;
  reviewCamera.append(option);
}
const reviewInspection = document.createElement('select');
reviewInspection.id = 'studio-review-inspection';
reviewInspection.setAttribute('aria-label', '测试检查');
for (const [value, text] of [['', '不额外检查'], ['silhouette', '纯黑剪影'], ['stripes', '反射条纹']] as const) {
  const option = document.createElement('option');
  option.value = value;
  option.textContent = text;
  reviewInspection.append(option);
}
const reviewStripe = document.createElement('select');
reviewStripe.id = 'studio-review-stripe';
reviewStripe.setAttribute('aria-label', '条纹位置');
for (const position of STRIPE_POSITIONS) {
  const option = document.createElement('option');
  option.value = String(position);
  option.textContent = '条纹 ' + position;
  reviewStripe.append(option);
}
const presentationGroup = document.createElement('div');
presentationGroup.className = 'studio-surface';
presentationGroup.setAttribute('role', 'radiogroup');
presentationGroup.setAttribute('aria-label', '外形。造型展示是当前车身，原生忠实恢复工程轮廓。');
const presentationDesign = button('studio-presentation-design', '造型展示', () => setPresentation('design'));
const presentationNative = button('studio-presentation-native', '原生忠实', () => setPresentation('native'));
presentationDesign.setAttribute('role', 'radio');
presentationNative.setAttribute('role', 'radio');
presentationGroup.append(presentationDesign, presentationNative);
controls.append(electric, wire, lamps, presentationGroup, surfaceGroup);
const sessionTitle = document.createElement('h2');
sessionTitle.textContent = '机构与视图';
sessionHost.append(sessionTitle, toolbar, controls);
const testTools = required('#studio-test-tools');
const testTitle = document.createElement('h2');
testTitle.textContent = '测试检查';
const testNote = document.createElement('p');
testNote.className = 'studio-note';
testNote.textContent = '剪影和条纹只在这里读取复核帧。日常表面只有原漆 / 灰模。';
testTools.append(testTitle, testNote, reviewCamera, reviewInspection, reviewStripe, button('studio-review-read', '读取复核帧', () => { void readReviewFrame(); }));

const editorTitle = document.createElement('h2');
editorTitle.textContent = '尾唇尺寸';
const editorNote = document.createElement('p');
editorNote.className = 'studio-note';
editorNote.textContent = '拖动尾唇改高度。按住 Shift 改跨度，按住 Alt 改角度。输入与拖动进入同一事务，应用后才写入版本。高度、跨度用 mm，角度用 °，记录仍是 m 和 rad。';
const editorActions = document.createElement('div');
editorActions.className = 'studio-editor-actions';
const designState = document.createElement('output');
designState.id = 'studio-design-state';
const designError = document.createElement('output');
designError.id = 'studio-design-error';
designError.setAttribute('role', 'status');
const dimensions = document.createElement('ul');
dimensions.id = 'studio-dimensions';
const file = document.createElement('input');
file.type = 'file';
file.id = 'studio-design-file';
file.accept = 'application/json,.json';
file.className = 'studio-file-input';
file.tabIndex = -1;
file.addEventListener('change', () => {
  const chosen = file.files?.[0];
  file.value = '';
  if (!chosen) return;
  const reader = new FileReader();
  reader.onload = () => designAct(() => editor.reopenText(String(reader.result ?? '')), '已从文件重新打开设计。');
  reader.onerror = () => { designNotice = '文件没有读入。当前设计未改变。'; paint(); };
  reader.readAsText(chosen);
});
const lockToggle = button('studio-design-lock', '手动锁', () => {
  if (editor.document.lock) designAct(() => editor.unlock(), '已释放手动锁。');
  else designAct(() => editor.lock(), '已取得手动锁。');
});
lockToggle.setAttribute('aria-pressed', 'false');
const commitButton = button('studio-design-commit', '应用尺寸', () => designAct(() => editor.commit(), '尺寸已写入当前版本。'));
commitButton.classList.add('studio-primary');
const more = document.createElement('details');
more.id = 'studio-design-more';
more.className = 'studio-more';
const moreSummary = document.createElement('summary');
moreSummary.textContent = '更多';
const moreMenu = document.createElement('div');
moreMenu.className = 'studio-more-menu';
const moreElements = {details: more, panel: moreMenu, trigger: moreSummary};
const fileButton = button('studio-design-file-button', '从文件打开', () => file.click());
fileButton.setAttribute('aria-controls', 'studio-design-file');
moreMenu.append(
  moreGroup('文件操作', [
    button('studio-design-save', '本地保存', () => designAct(() => { editor.saveLocal(); }, '已显式写入本地设计记录。')),
    button('studio-design-reopen', '重新打开', () => designAct(() => editor.reopenLocal(), '已从本地记录重新打开。')),
    fileButton,
  ]),
  moreGroup('候选版本', [
    button('studio-candidate-baseline', '原版', () => designAct(() => editor.chooseCandidate('baseline'), '已选择原版。')),
    button('studio-candidate-a', '候选 A · 25 mm', () => designAct(() => editor.chooseCandidate('A'), '已选择或创建候选 A。')),
    button('studio-candidate-b', '候选 B · 40 mm', () => designAct(() => editor.chooseCandidate('B'), '已选择或创建候选 B。')),
    button('studio-candidate-c', '候选 C', () => designAct(() => editor.chooseCandidate('C'), '已选择候选 C。')),
  ]),
  moreGroup('工程复核', [
    button('studio-design-synthetic', '合成夹具', () => designAct(() => editor.openSyntheticFixture(), '已打开合成夹具。这不能代替实车身验收。')),
    button('studio-design-bind', '绑定原创车尾', () => designAct(() => bindLoadedBody(), '已按当前车身身份绑定尾唇。')),
  ]),
);
more.append(moreSummary, moreMenu);
more.addEventListener('toggle', () => { if (more.open) placeMoreMenu(); });
moreSummary.addEventListener('click', () => { queueMicrotask(() => { if (more.open) placeMoreMenu(); }); });
editorActions.append(
  lockToggle,
  commitButton,
  button('studio-design-cancel', '取消尺寸', () => cancelDesignPreview('已取消未提交的尺寸。')),
  button('studio-design-undo', '撤销', () => designAct(() => editor.undo(), '已撤销到父版本。')),
  button('studio-design-redo', '重做', () => designAct(() => editor.redo(), '已重做。')),
  more,
);
editorHost.append(
  editorTitle,
  editorNote,
  numberField('studio-design-height', '高度 mm', 0, 80, 0.1, heightMm => applyTypedDimension('heightMm', heightMm)),
  numberField('studio-design-span', '跨度 mm', 50, 1600, 1, spanMm => applyTypedDimension('spanMm', spanMm)),
  numberField('studio-design-angle', '角度 °', 0, 30, 0.1, angleDeg => applyTypedDimension('angleDeg', angleDeg)),
  editorActions,
  file,
  dimensions,
  designState,
  designError,
);
placeholder(STUDIO_MOUNTS.requirements, '需求：设计两款尾唇，含安装件不超过 3 kg，保留尾门开合和尾灯区域。3 kg 是上限，不是已计算的质量。G9 可替换此占位。');
placeholder(STUDIO_MOUNTS.candidates, '候选 A 为 25 mm，候选 B 为 40 mm。G8 可在此挂载对照。占位可替换。');
placeholder(STUDIO_MOUNTS.checks, '质量、尾门间隙和气动证据均为未知。机盖动画不是尾门开合。不能从外形推断 CdA、质量或实体资格。检查结果挂载点可替换。');
placeholder(STUDIO_MOUNTS.packet, '离线评审包由 G10 挂载。当前手动模式不导出评审包。占位可替换。');
placeholder(STUDIO_MOUNTS.compare, '比较视图由 G8 挂载。当前是手动模式，画布仍可旋转和编辑。占位可替换。');
const rail = required('#studio-rail');
rail.addEventListener('scroll', () => { if (more.open) placeMoreMenu(); });
const toolbox = required('#studio-toolbox');
const panelButtons = Array.from(toolbox.querySelectorAll('button'));
const focusLayout = required('#studio-focus');
const scope = required('#studio-scope');
const guide = required('#studio-edit-guide');
const hint = required('#studio-edit-hint');
const switchBody = required('#studio-edit-native');
const pending = required('#studio-pending');
const studioModes = ['design', 'compare', 'check'] as const;
const modeTabs = studioModes.map(mode => required('#studio-mode-' + mode));
let activeMode: typeof studioModes[number] = 'design';
let activeTool = sessionHost.id;
const FOCUS_LAYOUT_KEY = 'studio-focus-layout';

function arrangeTools(): void {
  const focused = document.body.classList.contains('studio-focus');
  const design = activeMode === 'design';
  const visible = design ? [activeTool] : activeMode === 'compare'
    ? [STUDIO_MOUNTS.candidates, STUDIO_MOUNTS.requirements]
    : [STUDIO_MOUNTS.checks, STUDIO_MOUNTS.packet, STUDIO_MOUNTS.requirements];
  applyStudioPanelVisibility(Array.from(rail.querySelectorAll<HTMLElement>(':scope > section, :scope > #studio-groups')),
    focused, visible, editorHost.id, moreElements);
  toolbox.hidden = !focused || !design;
  guide.hidden = !focused || !design || activeTool !== editorHost.id;
  for (const item of panelButtons) item.setAttribute('aria-pressed', String(item.getAttribute('aria-controls') === activeTool));
  rail.scrollTop = 0;
  paintEditHint();
}

function paintEditHint(): void {
  pending.hidden = !editor.transactionOpen || !guide.hidden || !document.body.classList.contains('studio-focus');
  if (guide.hidden) return;
  const switchable = !loading && packet?.object === 'body' && packet.presentation === 'design' && !editor.partOpen;
  switchBody.hidden = !switchable;
  const instruction = loading ? '正在切换画面，请等加载结束。'
    : editor.transactionOpen ? '正在预览。应用后写入版本，Esc 取消本次尺寸修改。'
    : editor.partOpen ? (editor.document.lock ? '已存在手动锁。持锁者可修改数值后应用，或按回车提交。' : '先取得手动锁，再拖动尾唇或输入尺寸。')
    : switchable ? '造型展示只供观察。编辑尾唇需要工程轮廓。'
    : packet?.object === 'engine' ? '请在「视图」里把对象切回整车。' : editor.diagnosticText;
  const message = editor.acceptanceMode === 'synthetic-fixture' ? '合成夹具 · 仅离线复核。' + instruction : instruction;
  if (hint.textContent !== message) hint.textContent = message;
}

function revealStackedTools(): void {
  if (window.matchMedia('(max-width: 860px)').matches) rail.scrollIntoView({block: 'start'});
}
for (const item of panelButtons) item.addEventListener('click', () => {
  activeTool = item.getAttribute('aria-controls')!;
  arrangeTools();
  revealStackedTools();
});
pending.addEventListener('click', () => {
  activeTool = editorHost.id;
  setStudioMode('design');
  required('#studio-design-height').focus();
});
switchBody.addEventListener('click', () => {
  hint.focus();
  setPresentation('native');
});
scope.addEventListener('click', () => {
  const expanded = document.body.classList.toggle('studio-scope-open');
  scope.setAttribute('aria-expanded', String(expanded));
  scope.textContent = expanded ? '收起说明' : '模型说明';
});
function readFocusPreference(): boolean {
  try { return localStorage.getItem(FOCUS_LAYOUT_KEY) === 'focus'; }
  catch { return false; }
}
function writeFocusPreference(enabled: boolean): void {
  try { localStorage.setItem(FOCUS_LAYOUT_KEY, enabled ? 'focus' : 'default'); }
  catch { /* 隐私模式或配额不足时保持本次会话内的布局。 */ }
}
function editingInProgress(target: EventTarget | null): boolean {
  if (editor.transactionOpen) return true;
  return target instanceof Element && Boolean(target.closest('input, select, textarea, [contenteditable="true"]'));
}
function setFocusLayout(enabled: boolean): void {
  document.body.classList.toggle('studio-focus', enabled);
  document.body.classList.remove('studio-scope-open');
  scope.hidden = false;
  scope.setAttribute('aria-expanded', 'false');
  scope.textContent = '模型说明';
  focusLayout.setAttribute('aria-pressed', String(enabled));
  focusLayout.textContent = enabled ? '退出专注布局' : '专注布局';
  if (enabled) activeTool = editorHost.id;
  writeFocusPreference(enabled);
  arrangeTools();
}
focusLayout.addEventListener('click', () => setFocusLayout(!document.body.classList.contains('studio-focus')));
if (new URLSearchParams(location.search).get('layout') === 'focus' || readFocusPreference()) setFocusLayout(true);

modeTabs.forEach((tab, index) => {
  tab.addEventListener('click', () => setStudioMode(studioModes[index]!));
  tab.addEventListener('keydown', event => {
    const last = modeTabs.length - 1;
    const next = event.key === 'ArrowRight' ? (index + 1) % modeTabs.length
      : event.key === 'ArrowLeft' ? (index + last) % modeTabs.length
      : event.key === 'Home' ? 0 : event.key === 'End' ? last : null;
    if (next === null) return;
    event.preventDefault();
    modeTabs[next]!.focus();
    modeTabs[next]!.click();
  });
});
versionStrip.addEventListener('keydown', event => {
  if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
  const buttons = Array.from(versionStrip.querySelectorAll('button'));
  const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
  const nextIndex = adjacentVersion(buttons.length, index, event.key);
  if (nextIndex === null || nextIndex === index) return;
  event.preventDefault();
  buttons[nextIndex]?.focus();
});

function placeholder(id: string, text: string): void {
  const host = document.querySelector('#' + id);
  if (!(host instanceof HTMLElement) || host.querySelector('[data-studio-placeholder="g5"]')) return;
  const note = document.createElement('p');
  note.dataset.studioPlaceholder = 'g5';
  note.textContent = text;
  host.append(note);
}
function setStudioMode(mode: typeof studioModes[number]): void {
  activeMode = mode;
  const compare = document.querySelector('#studio-mount-compare');
  if (compare instanceof HTMLElement) compare.hidden = mode !== 'compare';
  modeTabs.forEach((tab, index) => tab.setAttribute('aria-selected', String(mode === studioModes[index])));
  if (document.body.classList.contains('studio-focus')) {
    arrangeTools();
    if (mode === 'check') revealStackedTools();
  } else if (mode === 'check') {
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
    document.querySelector('#studio-mount-checks')?.scrollIntoView({block: 'nearest', behavior: reduced ? 'auto' : 'smooth'});
  }
}
function bindLoadedBody(): void {
  if (!packet || packet.object !== 'body') throw new Error('当前没有可绑定的整车画面。设计记录未改变。');
  if (packet.presentation === 'design') {
    const diagnostic = designMountDiagnostic(packet.designSurfaceId ?? '');
    throw new Error(diagnostic ?? '造型展示面不能绑到工程尾唇挂点。已拒绝绑定。');
  }
  editor.acceptOriginalBody({engineeringBodyId: packet.engineeringBodyId});
}
function browserDesignStore(): DesignStore {
  const key = 'studio-design-revision-1';
  return {
    read: () => { try { return localStorage.getItem(key); } catch { return null; } },
    write: text => { localStorage.setItem(key, text); },
  };
}

function paintStatusLamp(): void {
  const lamp = document.querySelector('#studio-status-lamp');
  if (!(lamp instanceof HTMLElement)) return;
  const computing = loading;
  lamp.dataset.state = computing ? 'computing' : 'idle';
  lamp.setAttribute('aria-label', computing ? '计算中' : '就绪');
}
function paint(): void {
  paintStatusLamp();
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
  surfacePaint.setAttribute('aria-checked', surface === 'paint' ? 'true' : 'false');
  surfaceClay.setAttribute('aria-checked', surface === 'clay' ? 'true' : 'false');
  presentationDesign.setAttribute('aria-checked', presentation === 'design' ? 'true' : 'false');
  presentationNative.setAttribute('aria-checked', presentation === 'native' ? 'true' : 'false');
  electricInput.checked = session.electricPreferred;
  electricInput.disabled = pose.object !== 'body';
  if (!view.lampDisplayAvailable() && view.lampsAreLit()) view.setLampsLit(false);
  lampsInput.checked = view.lampsAreLit();
  lampsInput.disabled = pose.object !== 'body' || !view.lampDisplayAvailable();
  lamps.title = lampsInput.disabled && pose.object === 'body' ? '原生忠实没有可单独点亮的灯件。请回到造型展示再开灯。' : '';
  if (lampsInput.disabled && pose.object === 'body' && packet?.presentation !== 'design')
    notice = notice || '原生忠实没有可单独点亮的灯件。请回到造型展示再开灯。';
  const play = document.querySelector('#studio-play');
  if (play instanceof HTMLButtonElement) play.disabled = session.playing;
  const pause = document.querySelector('#studio-pause');
  if (pause instanceof HTMLButtonElement) pause.disabled = !session.playing;
  const shownLabel = packet?.presentation === 'design' ? (packet.presentationLabel ?? '造型展示') : '原生忠实';
  const shown = packet ? `已显示 ${packet.object === 'body' ? '整车' : '独立 I4'} · ${shownLabel} · 模式 ${ENGINE_MODES[packet.mode] ?? packet.mode} · 机盖 ${packet.hoodDegrees}° · 相位 ${(packet.crankRadians * 180 / Math.PI).toFixed(1)}° · 表面 ${surface === 'clay' ? '灰模' : '原漆'}` : '尚未显示';
  const requested = `控制 · 机盖 ${pose.hoodDeg.toFixed(1)}° · 相位 ${pose.phaseDeg.toFixed(1)}°`;
  if (!loading) status.textContent = [session.error, notice, session.playing ? '播放中' : '已暂停', requested, shown, editor.diagnosticText].filter(Boolean).join(' · ');
  const p50 = view.frameP50();
  frame.textContent = p50 === null ? '软件帧间隔：采样中（不是车辆验证）' : `软件帧间隔 p50 ${p50.toFixed(1)} ms（渲染延迟，不是车辆验证）`;
  paintDesign();
}

function paintDesign(): void {
  paintEditHint();
  const scalars = editor.snapshot().scalars;
  setNumber('#studio-design-height', displayMillimetres(scalars.heightM));
  setNumber('#studio-design-span', displayMillimetres(scalars.spanM));
  setNumber('#studio-design-angle', displayDegrees(scalars.angleRad));
  const lockButton = document.querySelector('#studio-design-lock');
  if (lockButton instanceof HTMLButtonElement) {
    const locked = Boolean(editor.document.lock);
    lockButton.setAttribute('aria-pressed', locked ? 'true' : 'false');
    lockButton.textContent = locked ? '已锁定 · 点击释放' : '手动锁';
  }
  for (const [id, enabled] of [
    ['#studio-design-commit', editor.transactionOpen],
    ['#studio-design-cancel', editor.transactionOpen],
    ['#studio-design-undo', !editor.transactionOpen],
    ['#studio-design-redo', !editor.transactionOpen],
  ] as const) {
    const control = document.querySelector(id);
    if (control instanceof HTMLButtonElement) control.disabled = !enabled;
  }
  designState.textContent = editor.diagnosticText;
  designError.textContent = editor.errorText ?? designNotice;
  dimensions.replaceChildren();
  for (const leader of editor.leaders()) {
    const item = document.createElement('li');
    const name = leader.id === 'height' ? '高度' : leader.id === 'span' ? '跨度' : '角度';
    const measured = leader.unit === 'm'
      ? formatDisplayNumber(displayMillimetres(leader.measured), leader.id === 'height' ? 1 : 0, 'mm')
      : formatDisplayNumber(displayDegrees(leader.measured), 1, 'deg');
    item.textContent = `${name} ${leader.label}，几何测量 ${measured}`;
    dimensions.append(item);
  }
  paintVersions();
  renderSelection();
}
function roundDisplay(value: number): number {
  return Math.round(value * 1000) / 1000;
}
function displayScalar(field: 'heightMm' | 'spanMm' | 'angleDeg'): number {
  const scalars = editor.snapshot().scalars;
  if (field === 'heightMm') return displayMillimetres(scalars.heightM);
  if (field === 'spanMm') return displayMillimetres(scalars.spanM);
  return displayDegrees(scalars.angleRad);
}
function applyTypedDimension(field: 'heightMm' | 'spanMm' | 'angleDeg', value: number): void {
  if (!editor.transactionOpen && Math.abs(roundDisplay(displayScalar(field)) - roundDisplay(value)) < 1e-9) return;
  if (field === 'heightMm') editor.typeDimensions({heightMm: value});
  else if (field === 'spanMm') editor.typeDimensions({spanMm: value});
  else editor.typeDimensions({angleDeg: value});
}
function setNumber(selector: string, value: number, force = false): void {
  const element = document.querySelector(selector);
  if (!(element instanceof HTMLInputElement)) return;
  if (!force && document.activeElement === element) return;
  element.value = String(roundDisplay(value));
  element.disabled = !editor.partOpen;
}
function syncDimensionField(element: HTMLInputElement): void {
  const field = element.id === 'studio-design-height' ? 'heightMm'
    : element.id === 'studio-design-span' ? 'spanMm'
    : element.id === 'studio-design-angle' ? 'angleDeg' : null;
  if (!field) return;
  setNumber('#' + element.id, displayScalar(field), true);
}
function restoreDimensionFields(): void {
  setNumber('#studio-design-height', displayScalar('heightMm'), true);
  setNumber('#studio-design-span', displayScalar('spanMm'), true);
  setNumber('#studio-design-angle', displayScalar('angleDeg'), true);
}
function cancelDesignPreview(success: string): void {
  try {
    editor.cancel();
    editor.clearSelection();
    view.clearSelection();
    bodySelection = null;
    designNotice = success;
  } catch (error) {
    designNotice = error instanceof Error ? error.message : String(error);
  }
  restoreDimensionFields();
  paint();
}
function moreGroup(title: string, items: HTMLElement[]): HTMLElement {
  const group = document.createElement('div');
  group.className = 'studio-more-group';
  group.setAttribute('role', 'group');
  group.setAttribute('aria-label', title);
  const heading = document.createElement('p');
  heading.className = 'studio-more-group-title';
  heading.textContent = title;
  group.append(heading, ...items);
  return group;
}
function placeMoreMenu(): void {
  more.classList.remove('studio-more-up');
  moreMenu.style.maxHeight = '';
  moreMenu.style.right = '0px';
  let railBox = rail.getBoundingClientRect();
  let summaryBox = moreSummary.getBoundingClientRect();
  // A layout transition or a scrolled ordinary rail can put the trigger outside
  // its viewport even while the details element is opened. Bring it into view
  // before choosing a direction, then measure the actual clipped rail.
  if (summaryBox.top < Math.max(railBox.top, 0) ||
      summaryBox.bottom > Math.min(railBox.bottom, window.innerHeight)) {
    moreSummary.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: 'instant'});
    railBox = rail.getBoundingClientRect();
    summaryBox = moreSummary.getBoundingClientRect();
  }
  const visibleTop = Math.max(railBox.top, 0);
  const visibleBottom = Math.min(railBox.bottom, window.innerHeight);
  const gap = 8;
  const below = visibleBottom - summaryBox.bottom - gap;
  const above = summaryBox.top - visibleTop - gap;
  const needed = moreMenu.scrollHeight;
  const openUp = needed > below && above > below;
  more.classList.toggle('studio-more-up', openUp);
  const available = Math.max(openUp ? above : below, 96);
  if (needed > available) moreMenu.style.maxHeight = `${Math.floor(available)}px`;
  let menuBox = moreMenu.getBoundingClientRect();
  if (menuBox.right > railBox.right) moreMenu.style.right = `${Math.ceil(menuBox.right - railBox.right)}px`;
  menuBox = moreMenu.getBoundingClientRect();
  if (menuBox.left < railBox.left) {
    const shift = railBox.left - menuBox.left;
    moreMenu.style.right = `${(Number.parseFloat(moreMenu.style.right) || 0) - shift}px`;
  }
  // Opening should reveal the first action. During a resize, keep the action
  // reached by keyboard visible inside the menu's own scrollport as well.
  const action = moreMenu.querySelector('button:focus') ?? moreMenu.querySelector('button');
  if (!(action instanceof HTMLElement)) return;
  const box = action.getBoundingClientRect();
  const menuTop = menuBox.top + moreMenu.clientTop;
  if (box.top < Math.max(visibleTop, menuTop) || box.bottom > Math.min(visibleBottom, menuTop + moreMenu.clientHeight) ||
      box.left < railBox.left || box.right > railBox.right || box.height === 0) {
    action.scrollIntoView({block: 'nearest', inline: 'nearest', behavior: 'instant'});
  }
}
function isStudioTypingTarget(target: EventTarget | null): boolean {
  return target instanceof Element && Boolean(target.closest('input, select, textarea, button, a, summary, details, [contenteditable="true"]'));
}
function closeMoreMenu(restoreFocus: boolean): boolean {
  return closeStudioMoreMenu(moreElements, restoreFocus);
}
function paintVersions(): void {
  const signature = editor.document.revisions.map(revision => `${revision.label}:${revision.revisionId}`).join('|') + '>' + editor.document.headRevisionId;
  if (signature !== versionSignature) {
    versionSignature = signature;
    versionStrip.replaceChildren();
    for (const revision of editor.document.revisions) {
      const item = document.createElement('button');
      item.type = 'button';
      item.dataset.revision = revision.label;
      item.textContent = revision.label === 'baseline' ? '原版' : revision.label;
      item.addEventListener('click', () => designAct(() => editor.chooseCandidate(revision.label), `已切换到 ${item.textContent}。`));
      versionStrip.append(item);
    }
  }
  const head = headRevision(editor.document).label;
  for (const item of Array.from(versionStrip.querySelectorAll('button'))) {
    item.setAttribute('aria-pressed', item.dataset.revision === head ? 'true' : 'false');
  }
}
function renderSelection(): void {
  if (editor.selectedFeatureId) {
    const where = editor.acceptanceMode === 'original-body' ? '原创车尾' : editor.acceptanceMode === 'synthetic-fixture' ? '合成夹具' : '未绑定';
    selection.textContent = `选中 尾部安装特征 ${editor.selectedFeatureId} · ${where} · 组 aeroTrim`;
    return;
  }
  selection.textContent = bodySelection ? `选中 ${bodySelection.component}${bodySelection.instance ? ' · ' + bodySelection.instance : ''} · 组 ${bodySelection.owner}` : '点击画面选择可见零件。';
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

function structuralKey(pose: StudioPose): string {
  return [pose.object, pose.mode, pose.electric, pose.effects, presentation].join('|');
}

async function fetchPacket(path: string, payload: unknown, signal: AbortSignal): Promise<{packet: NativeDisplayPacket; requestId: string}> {
  const response = await fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload), signal, cache: 'no-store'});
  const body: unknown = await response.json();
  if (!response.ok || !body || typeof body !== 'object') throw new Error(messageOf(body) || '显示请求失败。');
  const record = body as {id?: unknown; baseUrl?: unknown; trust?: unknown};
  if (typeof record.id !== 'string' || !/^[0-9a-f]{64}$/.test(record.id)) throw new Error('显示请求没有身份。');
  if (typeof record.baseUrl !== 'string' || !record.trust) throw new Error(messageOf(body) || '显示准入不完整。');
  const trust = record.trust as {manifestSha256?: unknown; displayAssetHash?: unknown; sourceInputSha256?: unknown};
  if (typeof trust.manifestSha256 !== 'string' || typeof trust.displayAssetHash !== 'string' || typeof trust.sourceInputSha256 !== 'string') throw new Error('显示身份不完整。');
  const packet = await loadNativeDisplay({baseUrl: new URL(record.baseUrl, location.origin).href, trust: {manifestSha256: trust.manifestSha256, displayAssetHash: trust.displayAssetHash, sourceInputSha256: trust.sourceInputSha256}, signal});
  if (packet.identity.displayAssetHash !== trust.displayAssetHash) throw new Error('显示身份不完整。');
  return {packet, requestId: record.id};
}

function pageGitSha(): string {
  const injected = typeof globalThis.GT405_GIT_SHA === 'string' ? globalThis.GT405_GIT_SHA.trim() : '';
  const query = new URLSearchParams(location.search).get('gitSha')?.trim() ?? '';
  const meta = document.querySelector('meta[name="gt405-git-sha"]')?.getAttribute('content')?.trim() ?? '';
  const sha = injected || query || meta;
  return /^[0-9a-f]{40}$/.test(sha) ? sha : '';
}

function applyLiveHood(): void {
  const hood = session.pose.object === 'body' ? session.pose.hoodDeg : 0;
  view.setHood(hood, session.pose.object === 'body' && hood > 0.1);
}

function attachDesign(pose: StudioPose, shownPacket: NativeDisplayPacket): void {
  designNotice = applyPresentationMount(editor, presentationMountStep({
    object: pose.object === 'body' ? 'body' : 'engine',
    presentation: shownPacket.presentation,
    designSurfaceId: shownPacket.designSurfaceId,
    engineeringBodyId: shownPacket.engineeringBodyId,
  }));
}

async function pump(): Promise<void> {
  if (loading) { dirty = true; return; }
  let changedPackage = false;
  loading = true;
  paint();
  try {
    do {
      dirty = false;
      const pose = requestPose(session.pose);
      const signal = abort.current.signal;
      const structural = structuralKey(pose);
      if (!packet || structural !== loadedStructural) {
        changedPackage = true;
        notice = '';
        status.textContent = '正在向原生显示导出器请求姿态…';
        const base = pose.object === 'body' ? {...pose, hoodDeg: 0} : pose;
        view.beginPackageChange();
        let admitted: {packet: NativeDisplayPacket; requestId: string};
        try {
          admitted = await fetchPacket('/api/studio/display', {...base, presentation}, signal);
        } catch (error) {
          view.cancelPackageChange();
          throw error;
        }
        if (signal.aborted || disposed) { view.cancelPackageChange(); return; }
        if (admitted.packet.object !== pose.object) {
          view.cancelPackageChange();
          throw new Error('显示包与当前对象不一致。');
        }
        packet = admitted.packet;
        view.show(packet, {requestId: admitted.requestId});
        view.setHidden(hiddenOwners, hiddenWheels);
        renderGroups();
        attachDesign(pose, packet);
        loadedStructural = structural;
        loadedPhase = base.phaseDeg;
        loadedSupport = pose.hoodDeg === 0 ? 0 : Number.NaN;
      }
      applyLiveHood();
      if (pose.object === 'body' && pose.hoodDeg > 0 && !Number.isFinite(loadedSupport)) {
        const supportPose = {...pose, hoodDeg: 0};
        loadedSupport = 0;
        const supports = await fetchPacket('/api/studio/part', {pose: {...supportPose, presentation}, component: 'hood-supports'}, signal);
        if (signal.aborted || disposed) return;
        if (loadedSupport === 0 && view.vehicleBinding()) {
          view.notePart({requestId: supports.requestId, assetHash: supports.packet.identity.displayAssetHash, component: 'hood-supports'});
          view.replaceComponents(supports.packet, ['hood-supports'], 0);
        }
      }
      if (loadedPhase !== pose.phaseDeg) {
        const phase = pose.phaseDeg;
        loadedPhase = phase;
        const movingPose = pose.object === 'body' ? {...pose, hoodDeg: 0, effects: false} : pose;
        const moving = await fetchPacket('/api/studio/part', {pose: {...movingPose, presentation}, component: 'engine-moving'}, signal);
        if (signal.aborted || disposed) return;
        if (loadedPhase === phase && view.vehicleBinding()) {
          view.notePart({requestId: moving.requestId, assetHash: moving.packet.identity.displayAssetHash, component: 'engine-moving'});
          view.replaceComponents(moving.packet, ['engine-moving']);
        }
      }
      applyLiveHood();
      notice = pose.object === 'body' ? '机盖按铰链矩阵更新' : '曲轴相位只替换运动件';
    } while (dirty && !disposed);
  } catch (error) {
    if (disposed || (error instanceof Error && error.name === 'AbortError')) return;
    session = reduceSession(session, {type: 'fail', message: error instanceof Error ? error.message : String(error)});
    notice = '上一幅有效画面仍保留。';
  } finally {
    loading = false;
    if (!disposed) {
      paint();
      // A wrapped status message can shrink the host before ResizeObserver runs in a background tab.
      if (changedPackage) view.resize();
    }
  }
}

function messageOf(value: unknown): string {
  if (!value || typeof value !== 'object' || !('error' in value)) return '';
  const error = value.error;
  return typeof error === 'string' ? error : '';
}

function saveBlob(bytes: Uint8Array, type: string, filename: string): void {
  const copy = new Uint8Array(bytes.byteLength);
  copy.set(bytes);
  const url = URL.createObjectURL(new Blob([copy], {type}));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

async function readReviewFrame(): Promise<void> {
  const cameraId = reviewCamera.value;
  if (!cameraId) {
    status.textContent = '未改产品镜头。选择复核镜头后再读取画布。';
    return;
  }
  const binding = view.vehicleBinding();
  if (!packet || !binding || binding.object !== 'body') {
    status.textContent = view.admission().phase === 'loading' ? '显示包正在载入。' : '没有已载入的整车，不能读取画布。';
    return;
  }
  const gitSha = pageGitSha();
  if (!gitSha) {
    status.textContent = '没有完整提交标识。请用采集入口打开页面。';
    return;
  }
  const chosen = reviewInspection.value;
  const shot: ReviewShotSurface = chosen === 'silhouette' || chosen === 'stripes' ? chosen : surface === 'clay' ? 'matte-clay' : 'product-paint';
  const stripe = Number(reviewStripe.value);
  const stripePosition: StripePosition = stripe === 1 || stripe === 2 ? stripe : 0;
  const result = await view.captureReviewFrame({
    cameraId, expectedRequestId: binding.requestId, expectedAssetHash: binding.assetHash,
    gitSha, surface: shot, stripePosition,
  });
  if (!('record' in result)) {
    status.textContent = result.reason;
    return;
  }
  const stem = `review-${result.record.camera}-${result.record.surface}${result.record.stripePosition === null ? '' : '-' + result.record.stripePosition}`;
  saveBlob(result.png, 'image/png', stem + '.png');
  saveBlob(result.rgba, 'application/octet-stream', stem + '.rgba');
  saveBlob(new TextEncoder().encode(JSON.stringify(result.record, null, 2) + '\n'), 'application/json', stem + '.json');
  status.textContent = `复核帧 ${result.record.camera} · RGBA ${result.record.imageSha256} · PNG ${result.record.pngSha256} · 绘制 ${result.record.drawCalls} · 三角 ${result.record.triangles}。这是画布读数，不是页面截图。`;
}

view.dom.addEventListener('click', event => {
  if (editor.pick(event.clientX, event.clientY)) {
    bodySelection = null;
    paint();
    return;
  }
  editor.clearSelection();
  bodySelection = view.pick(event.clientX, event.clientY);
  paint();
});
window.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    if (closeMoreMenu(true)) {
      event.preventDefault();
      return;
    }
    if (editor.transactionOpen) {
      cancelDesignPreview('已取消未提交的尺寸。');
      return;
    }
    editor.clearSelection();
    view.clearSelection();
    bodySelection = null;
    if (document.body.classList.contains('studio-focus') && !editingInProgress(event.target)) {
      setFocusLayout(false);
      focusLayout.focus();
    }
    paint();
  }
  if (event.key === ' ' && !isStudioTypingTarget(event.target)) {
    event.preventDefault();
    act(session.playing ? {type: 'pause'} : {type: 'play'});
  }
});
const resizeView = () => view.resize();
const onResize = () => {
  resizeView();
  if (more.open) placeMoreMenu();
};
const onVisibility = () => { if (!document.hidden) view.resize(); };
const viewObserver = new ResizeObserver(resizeView);
viewObserver.observe(viewHost);
const moreObserver = new ResizeObserver(() => { if (more.open) placeMoreMenu(); });
moreObserver.observe(rail);
moreObserver.observe(moreSummary);
window.addEventListener('resize', onResize);
document.addEventListener('visibilitychange', onVisibility);
window.addEventListener('pagehide', () => {
  disposed = true;
  viewObserver.disconnect();
  moreObserver.disconnect();
  window.removeEventListener('resize', onResize);
  document.removeEventListener('visibilitychange', onVisibility);
  abort.current.abort();
  studio.dispose();
  view.dispose();
}, {once: true});
editor.subscribeVersion(() => { if (!disposed) paintDesign(); });
editor.subscribeSelection(() => { if (!disposed) paintDesign(); });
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
renderSelection();
void pump();

declare global {
  var GT405_GIT_SHA: string | undefined;
  var studioQa: {snapshot: () => unknown} | undefined;
  var studioDesign: {mounts: typeof STUDIO_MOUNTS; hooks: StudioEditorHooks} | undefined;
}
globalThis.studioQa = {snapshot: () => ({playing: session.playing, error: session.error, pose: session.pose, displayed: {object: session.pose.object, mode: session.pose.mode, hoodDeg: session.pose.hoodDeg, phaseDeg: session.pose.phaseDeg}, status: status.textContent, selection: selection.textContent, surface, view: view.snapshot(), packet: packet ? {object: packet.object, mode: packet.mode, hoodDegrees: packet.hoodDegrees, crankRadians: packet.crankRadians, engineeringBodyId: packet.engineeringBodyId, appearance: packet.appearance, solverReady: packet.solverReady, mapEligible: packet.mapEligible, scientificStatus: packet.scientificStatus} : null, design: editor.snapshot()})};
globalThis.studioDesign = {mounts: STUDIO_MOUNTS, hooks: studio.hooks};
