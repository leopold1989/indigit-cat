import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync, readdirSync} from 'node:fs';
import {resolve, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {defaultConfig, validateConfig} from '../src/model.ts';
import {NATIVE_FORCE_DISPLAY} from '../src/native-force-overlay.ts';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const contractFile = process.env.QTP_CONTRACT ?? resolve(root, 'workbench/contracts/qt-parity-v1.json');
const text = (file: string): string => readFileSync(resolve(root, file), 'utf8');
type ObjectValue = {readonly [key: string]: unknown};
function object(value: unknown): ObjectValue {
  assert.ok(value !== null && typeof value === 'object' && !Array.isArray(value), 'expected object');
  return value;
}
function array(value: unknown): readonly unknown[] { assert.ok(Array.isArray(value), 'expected array'); return value; }
function string(value: unknown): string { assert.ok(typeof value === 'string' && value.trim().length > 0, 'empty/missing string'); return value; }
type Item = {readonly key: string; readonly file: string; readonly line: number; readonly kind: string; readonly token: string; readonly anchor: string};

// Scan the actual production surfaces, not a copied list of control names.
// Desktop's other ranges are native QA drivers, not additional user controls.
export function inventory(): readonly Item[] {
  const items: Item[] = [];
  const add = (file: string, line: number, kind: string, token: string, anchor: string): void => {
    const key = `${file}:${line}:${kind}:${token}`;
    if (!items.some(item => item.key === key)) items.push({key, file, line, kind, token, anchor: anchor.trim()});
  };
  const files = ['src/desktop.cpp', 'src/paired_window.cpp', 'src/model_studio.cpp', 'src/vehicle_scene.hpp',
    'src/vehicle_scene.cpp', 'src/card_panel_bridge.hpp', 'src/card_panel_bridge.cpp',
    'adapters/dynamic/dynamic_config.cpp', 'src/manifest.cpp', 'src/paired_experiment.cpp', 'workbench/src/main.ts', 'workbench/src/renderer.ts', 'workbench/index.html', 'workbench/src/ui/run-controls.ts', 'workbench/src/ui/config-panel.ts',
    ...readdirSync(resolve(root, 'qml')).filter(file => file.endsWith('.qml')).map(file => `qml/${file}`)];
  const desktopRanges: readonly (readonly [number,number])[] = [
    [reviewedLine(desktopSource, '// Presentation-only panel: it starts the explicit Python CLI'), reviewedLine(desktopSource, 'refreshTimer_->start(33);')],
    [reviewedLine(desktopSource, 'tunnelDialog_->activateWindow();')+1, reviewedLine(desktopSource, 'void useView(int view)')-1],
    [reviewedLine(desktopSource, 'void updateModelControls()'), Infinity],
  ];
  const pairFile = 'src/paired_window.cpp';
  const pairStart = reviewedLine(pairFile, 'frozen.common.extended.base = frozen.common.config;');
  const pairEnd = reviewedLine(pairFile, 'PairedWindow::PairedWindow(')-2;
  const dynamicFile = 'adapters/dynamic/dynamic_config.cpp';
  const dynamicStart = reviewedLine(dynamicFile, 'void metadata(Fields& f, fuel::Metadata& m)');
  const dynamicEnd = reviewedLine(dynamicFile, '"direct-rate config has no idle/DFCO capability"');
  const forceToggleLine = reviewedLine(mainSource,forceToggleEntry);
  for (const file of files) {
    const lines = text(file).split(/\r?\n/);
    const first=file==='src/model_studio.cpp'?reviewedLine(file,'class StudioView final'):file==='src/vehicle_scene.cpp'?reviewedLine(file,'void VehicleScene::keyPressEvent('):1;
    const last=file==='src/model_studio.cpp'?reviewedLine(file,'void renderDisplayPacket(')-1:lines.length;
    lines.forEach((line, index) => {
      const n = index + 1;
      if (file === desktopSource && !desktopRanges.some(([start,end]) => n >= start && n <= end)) return;
      if (file === pairFile && (n < pairStart || n > pairEnd)) return;
      if ((file === 'src/model_studio.cpp' || file === 'src/vehicle_scene.cpp') && (n < first || n > last)) return;
      if (file === 'src/vehicle_scene.hpp' && !(n >= 64 && n <= 150)) return;
      if (file === 'src/manifest.cpp') {
        for (const m of line.matchAll(/\b(RunRequest parseOptions|ReplayResult replay|--stage-aeromap)/g)) add(file,n,'native-operation',string(m[1]),line);
        if (line.includes('require each other and exactly one')) add(file,n,'native-operation','mapped-binding',line);
        return;
      }
      if (file === 'src/paired_experiment.cpp') {
        for (const m of line.matchAll(/void (validatePairRequests|exportPairBundle)|void PairedExperiment::(\w+)\(/g)) add(file,n,'native-operation',string(m[1] ?? m[2]),line);
        return;
      }
      if (file.endsWith('.cpp')) {
        for (const m of line.matchAll(/void\s+(?:VehicleScene::)?(mousePressEvent|mouseMoveEvent|mouseReleaseEvent|wheelEvent)\(/g)) add(file,n,'pointer-action',string(m[1]),line);
        for (const m of line.matchAll(/connect\(\s*([^,]+),\s*&Q(?:PushButton|AbstractButton|CheckBox|ComboBox|DoubleSpinBox|Slider|LineEdit|Shortcut|TabBar|TabWidget|Splitter|Dialog)::(\w+)/g)) add(file,n,'action',`${m[1]?.trim()}.${m[2]}`,line);
        for (const m of line.matchAll(/(\w+)\s*=\s*(?:new Q(?:ComboBox|DoubleSpinBox|Slider|LineEdit|CheckBox|PushButton|PlainTextEdit|TextEdit|Label)\b|spin\()/g)) add(file,n,'field',string(m[1]),line);
        for (const m of line.matchAll(/(?:addTab|workspacePage|parameterPage)\([^;]*?QStringLiteral\("([^"]+)"\)/g)) add(file,n,'tab',string(m[1]),line);
        if (/->addItems\(|->addItem\(|cameraButton\(QStringLiteral|preset\(QStringLiteral/.test(line)) {
          for (const m of line.matchAll(/QStringLiteral\("([^"]+)"\)|"(coupe|fastback|track|Coupe|Fastback|Track)"/g)) add(file,n,'choice',string(m[1] ?? m[2]),line);
        }
        for (const m of line.matchAll(/\.arg\(((?:state|e|d|v)\.[\w.[\]]+)/g)) add(file,n,'readout',string(m[1]),line);
        for (const m of line.matchAll(/row\(QStringLiteral\("([^"]+)"\)/g)) add(file,n,'ledger',string(m[1]),line);
        for (const m of line.matchAll(/snapshot\["([^"]+)"\]/g)) add(file,n,'telemetry',string(m[1]),line);
        for (const m of line.matchAll(/Qt::Key_(\w+)/g)) add(file,n,'key',string(m[1]),line);
      }
      if (file === 'src/vehicle_scene.hpp' && !line.trim().startsWith('//')) {
        if (!line.includes('(')) for (const m of line.matchAll(/\b(?:bool|double|int)\s+(\w+)\s*=|,\s*(\w+)\s*=/g)) add(file,n,'scene-field',string(m[1] ?? m[2]),line);
        for (const m of line.matchAll(/\b(?:void|bool|QString|QStringList|QJsonObject|QJsonArray|CameraState)\s+(\w+)\(/g)) add(file,n,'scene-operation',string(m[1]),line);
      }
      if (file === dynamicFile && n >= dynamicStart && n <= dynamicEnd) {
        for (const m of line.matchAll(/\.(?:field|fixed|child|optional)\("([^"]+)"|\b[N|S]\((\w+)\);/g)) add(file,n,'dynamic-field',string(m[1] ?? m[2]),line);
      }
      if (file === 'src/card_panel_bridge.cpp') {
        for (const m of line.matchAll(/name == "([^"]+)"|action == "([^"]+)"|std::pair\{"([^"]+)"|\{"(crosswind|mass|throttle|brake|grade|smokeOnly|structure|thermal)"/g)) add(file,n,'bridge-operation',string(m[1] ?? m[2] ?? m[3] ?? m[4]),line);
        if (/const QStringList (?:global|local|parts)/.test(line)) for (const m of line.matchAll(/"([^"]+)"/g)) add(file,n,'bridge-payload',string(m[1]),line);
      }
      if (file === 'src/card_panel_bridge.hpp') for (const m of line.matchAll(/Q_INVOKABLE\s+\w+\s+(\w+)|Q_PROPERTY\(\w+\s+(\w+)/g)) add(file,n,'bridge-api',string(m[1] ?? m[2]),line);
      if (file.startsWith('qml/')) {
        for (const m of line.matchAll(/\b(on[A-Z]\w*|Keys\.onPressed)\s*:/g)) add(file,n,'qml-handler',string(m[1]),line);
        for (const m of line.matchAll(/\b(?:key|action):"([^"]+)"/g)) add(file,n,'qml-repeater',string(m[1]),line);
        for (const m of line.matchAll(/(?:send|bridge\.(?:command|number|flag))\("([^"]+)"/g)) add(file,n,'qml-operation',string(m[1]),line);
        for (const m of line.matchAll(/\b(?:panel|card)\.(?:ui|selected)\.(\w+)/g)) add(file,n,'qml-readout',string(m[1]),line);
        for (const m of line.matchAll(/objectName:\s*"([^"]+)"/g)) add(file,n,'qml-field',string(m[1]),line);
        if (/model:\s*\["X","Y","Z"\]/.test(line)) for (const axis of ['X','Y','Z']) add(file,n,'qml-repeater',axis,line);
        if (/readonly property var parts:/.test(line)) add(file,n,'qml-readout','parts',line);
      }
      if (file === 'workbench/src/main.ts') {
        if (/addEventListener\(/.test(line)) {
          if (n === forceToggleLine) {
            for (const token of forceToggleTokens) add(file,n,'three-action',token,line);
          } else add(file,n,'three-action',line.trim().split('.addEventListener')[0] ?? line,line);
        }
        for (const m of line.matchAll(/((?:button|element)\('[^']+'\)|\w+)\.(onclick|onchange|oninput)\s*=/g)) add(file,n,'three-action',`${m[1]}.${m[2]}`,line);
        if (/const (?:environment|powerFields|defs):/.test(line)) for (const m of line.matchAll(/\['([^']+)'\s*,/g)) add(file,n,'three-field',string(m[1]),line);
        if (/\['rear','尾翼/.test(line)) { add(file,n,'three-field','rear.enabled',line); add(file,n,'three-field','side.enabled',line); }
      }
      if (file === rendererSource && /addEventListener\(/.test(line)) {
        const receiver = line.trim().split('.addEventListener')[0] ?? line;
        const event = line.match(/\.addEventListener\('([^']+)'/)?.[1];
        add(file,n,'three-action',event ? receiver+'.'+event : receiver,line);
      }
      if (file === 'workbench/src/ui/run-controls.ts') {
        for(const command of line.matchAll(/\{command:'([^']+)'/g)) add(file,n,'three-action','native.'+string(command[1]),line);
        if(line.includes("this.refreshButton.addEventListener('click'"))add(file,n,'three-action','native.refresh',line);
      }
      if (file === 'workbench/src/ui/config-panel.ts' && line.includes("select('原生注册模板','template'"))add(file,n,'three-action','configuration.template',line);
      if (file === 'workbench/index.html') {
        for (const m of line.matchAll(/data-mode="([^"]+)"/g)) add(file,n,'three-tab',string(m[1]),line);
        for (const m of line.matchAll(/<(?:button|input|select|canvas)[^>]*\bid="([^"]+)"/g)) add(file,n,'three-control',string(m[1]),line);
      }
    });
  }
  return items;
}

function checkSources(value: unknown): void {
  const c = object(value), rows = array(c.rows), ids = new Set<string>(), covered = new Set<string>();
  assert.ok(rows.length > 0, 'empty matrix');
  for (const raw of rows) {
    const row = object(raw), id = string(row.id);
    assert.match(id,/^QTP-\d{4}$/); assert.ok(!ids.has(id),`duplicate ${id}`); ids.add(id);
    string(row.feature); string(row.domain); array(row.models).forEach(string);
    const source = object(row.source), file = string(source.file), n = source.line;
    assert.ok(typeof n === 'number' && Number.isInteger(n) && n > 0);
    assert.equal(text(file).split(/\r?\n/)[n-1]?.trim(), string(source.anchor), `${id}: stale source`);
    for (const rawBinding of array(object(row.native).bindings)) {
      const binding=object(rawBinding),line=binding.line; assert.ok(typeof line==='number');
      assert.equal(sourceLine(string(binding.file),line).trim(),string(binding.anchor),`${id}: stale binding`);
    }
    for (const key of array(row.covers)) covered.add(string(key));
    const native = object(row.native); string(native.command); string(native.snapshot); string(native.binding); string(native.bounds);
    assert.ok(['ui-only','implemented-native','existing-historical'].includes(string(native.status)));
    assert.doesNotMatch(string(native.command),/new Q\w+|(?:QObject::)?connect\(/,'constructor/signal is not an application command');
    assert.doesNotMatch(string(native.bounds),/source-declared enum\/state\/typed schema/,'generic placeholder bounds');
    if (native.status === 'ui-only') assert.deepEqual(array(row.models),['presentation'],'UI-only must not advertise model-wide support');
    const three = object(row.three); string(three.entry);
    assert.ok(['planned/unimplemented','existing-historical'].includes(string(three.status)));
    if (three.status === 'planned/unimplemented') assert.match(string(three.entry),/^planned\/unimplemented:/);
    if (three.status === 'existing-historical') {
      const coordinate = string(three.entry).match(/^(.+):(\d+)$/);
      assert.ok(coordinate, `${id}: invalid Three entry coordinate`);
      const entryFile = string(coordinate[1]), entryLine = Number(coordinate[2]);
      assert.ok(Number.isSafeInteger(entryLine) && entryLine > 0, `${id}: invalid Three entry line`);
      const anchor = text(entryFile).split(/\r?\n/)[entryLine-1]?.trim();
      assert.ok(anchor, `${id}: missing Three entry line`);
      assert.equal(anchor, source.anchor, `${id}: stale Three entry anchor`);
      assert.equal(entryFile, file, `${id}: unrelated Three entry file`);
      assert.equal(entryLine, n, `${id}: unrelated Three entry line`);
    }
    const api = object(row.api); string(api.operation);
    assert.ok(['planned/unimplemented','existing-historical','client-only'].includes(string(api.status)));
    for (const outcome of ['happy','reject']) {
      const scenario = object(object(row.assertions)[outcome]);
      string(scenario.given); string(scenario.when); string(scenario.then);
    }
    assert.ok(array(row.rejectionDomains).length > 0, `${id}: missing rejection domain`);
    const tasks = array(row.tasks); assert.ok(tasks.length > 0);
    for (const task of tasks) assert.ok(typeof task === 'number' && Number.isInteger(task) && task >= 4 && task <= 36, `${id}: invalid task`);
    const tests = object(row.tests); assert.equal(tests.contract,'source coverage');
    assert.equal(tests.status,'planned/unimplemented'); assert.match(string(tests.delivery),new RegExp(`^task-${tasks[0]}/${id}/`));
  }
  for (const raw of array(c.sourceMappings)) {
    const mapping=object(raw), key=string(mapping.key);
    assert.ok(/:(?:choice|bridge-api|qml-handler|field):/.test(key)||/:action:(?:combo|number|button)\./.test(key),'user actions cannot be hidden as plumbing');
    string(mapping.reason);
    assert.ok(array(mapping.capabilities).length>0);
    for(const id of array(mapping.capabilities)) assert.ok(ids.has(string(id)),`uncovered source action/field/tab: removed mapped capability ${String(id)}`);
    covered.add(key);
  }
  for (const item of inventory()) assert.ok(covered.has(item.key),`uncovered source action/field/tab: ${item.key}`);
  const expected = new Set(inventory().map(item=>item.key));
  for (const key of covered) assert.ok(expected.has(key),`fictional source coverage: ${key}`);
  for (const domain of ['model','environment','lifecycle','explanation','records','paired','inspection','studio','tunnel','cfd','historical-three','usability']) {
    assert.ok(rows.some(raw=>object(raw).domain === domain),`missing minimum domain ${domain}`);
  }
  for (const raw of rows) {
    const row=object(raw);
    if (row.domain === 'paired' && object(row.native).status !== 'ui-only') assert.deepEqual(array(row.models),['legacy','extended'],'paired only legacy/extended');
    if (row.domain === 'paired') assert.ok(!array(row.models).includes('dynamic'),'paired only legacy/extended');
    if (row.domain === 'historical-three') assert.deepEqual(array(row.models),['generic-awd-1.0.0'],'historical identity mixed');
    if (array(row.models).includes('dynamic')) assert.ok(array(row.rejectionDomains).includes('dynamic-identity-domain'), 'dynamic restrictions missing');
    const taskByDomain: Readonly<Record<string,number>>={model:14,environment:14,lifecycle:13,explanation:15,records:23,paired:18,inspection:16,studio:17,tunnel:22,cfd:20,'historical-three':18,usability:14};
    assert.ok(array(row.tasks).includes(taskByDomain[string(row.domain)]),`${String(row.id)}: missing domain task route`);
  }
  for (const raw of array(c.sources)) {
    const source=object(raw);
    // The reviewed text pins use CRLF. Match those bytes on LF checkouts too.
    const bytes=text(string(source.file)).replace(/\r?\n/g,'\r\n');
    assert.equal(createHash('sha256').update(bytes).digest('hex'),source.sha256,`candidate hash changed: ${String(source.file)}`);
    if(source.file==='workbench/src/renderer.ts') {
      assert.equal(source.baselineSha256,object(c.candidate).protectedRendererSha256,'immutable renderer baseline changed');
    }
  }
}

// These executable policies describe admission boundaries; they do not run a
// native solver or establish numerical/scientific acceptance.
function admitted(value: unknown, input: ObjectValue): boolean {
  const rule = object(value), op = string(rule.op);
  switch(op) {
    case 'all': return array(rule.rules).every(r=>admitted(r,input));
    case 'any': return array(rule.rules).some(r=>admitted(r,input));
    case 'eq': return input[string(rule.field)] === rule.value;
    case 'in': return array(rule.values).includes(input[string(rule.field)]);
    case 'range': { const n=input[string(rule.field)]; return typeof n==='number' && Number.isFinite(n) && typeof rule.min==='number' && typeof rule.max==='number' && n>=rule.min && n<=rule.max; }
    default: assert.fail(`unknown admission operator ${op}`);
  }
}
function policies(c: ObjectValue): void {
  const domains=object(c.domains);
  // Inputs below come from the independently read native guards/tests, not
  // from the matrix's own examples or counts.
  const cases: readonly [string,ObjectValue,boolean][] = [
    ['paired',{model:'legacy',steer:0,crosswind:0,aeromap:false,stopAfter:false},true],
    ['paired',{model:'extended',steer:0,crosswind:0,aeromap:false,stopAfter:false},true],
    ['paired',{model:'dynamic',steer:0,crosswind:0,aeromap:false,stopAfter:false},false],
    ['paired',{model:'extended',steer:.01,crosswind:0,aeromap:false,stopAfter:false},false],
    ['paired',{model:'extended',steer:0,crosswind:1,aeromap:false,stopAfter:false},false],
    ['paired',{model:'extended',steer:0,crosswind:0,aeromap:true,stopAfter:false},false],
    ['paired',{model:'legacy',steer:0,crosswind:0,aeromap:false,stopAfter:true},false],
    ['grade',{model:'extended',grade:.1,steer:0,crosswind:0,aeromap:false},true],
    ['grade',{model:'legacy',grade:-.3,steer:0,crosswind:0,aeromap:false},true],
    ['grade',{model:'extended',grade:.1,steer:.01,crosswind:0,aeromap:false},false],
    ['grade',{model:'extended',grade:.1,steer:0,crosswind:1,aeromap:false},false],
    ['grade',{model:'extended',grade:.1,steer:0,crosswind:0,aeromap:true},false],
    ['grade',{model:'dynamic',grade:.1,steer:0,crosswind:0,aeromap:false},false],
    ['grade',{model:'legacy',grade:.30001,steer:0,crosswind:0,aeromap:false},false],
    ['dynamic',{schema:1,identity:'des004-synthetic-only',mode:'Overrun',grade:0,aeromap:false,powertrain:'combustion',drive:'fixed-rwd',idleDfco:true},true],
    ['dynamic',{schema:2,identity:'generic-rwd-epa-honda-l15b7-tier2-rate-v1',mode:'FiredCoupled',grade:0,aeromap:false,powertrain:'combustion',drive:'fixed-rwd',idleDfco:false},true],
    ['dynamic',{schema:2,identity:'des004-synthetic-only',mode:'FiredCoupled',grade:0,aeromap:false,powertrain:'combustion',drive:'fixed-rwd',idleDfco:false},false],
    ['dynamic',{schema:2,identity:'generic-rwd-epa-honda-l15b7-tier2-rate-v1',mode:'Overrun',grade:0,aeromap:false,powertrain:'combustion',drive:'fixed-rwd',idleDfco:false},false],
    ['dynamic',{schema:2,identity:'generic-rwd-epa-honda-l15b7-tier2-rate-v1',mode:'FiredCoupled',grade:0,aeromap:false,powertrain:'electric',drive:'fixed-rwd',idleDfco:false},false],
    ['dynamic',{schema:2,identity:'generic-rwd-epa-honda-l15b7-tier2-rate-v1',mode:'FiredCoupled',grade:0,aeromap:false,powertrain:'combustion',drive:'fixed-rwd',idleDfco:true},false],
    ['mapped',{model:'extended',grade:0,completeBinding:true,stageMap:false},true],
    ['mapped',{model:'extended',grade:0,completeBinding:true,stageMap:true},false],
    ['mapped',{model:'extended',grade:0,completeBinding:false,stageMap:false},false],
    ['mapped',{model:'dynamic',grade:0,completeBinding:true,stageMap:false},false],
  ];
  for (const [name,input,expected] of cases) assert.equal(admitted(object(domains[name]).admission,input),expected,`${name}: ${JSON.stringify(input)}`);
  const required=['paired','grade','dynamic','mapped','model-availability','ui-frozen','display-only','input-range','record-identity','cfd-runtime','dynamic-identity-domain'];
  for (const name of required) {
    const domain=object(domains[name]); string(domain.reject); assert.ok(array(domain.sources).length>0);
    for (const raw of array(domain.sources)) {
      const s=object(raw), n=s.line; assert.ok(typeof n==='number');
      assert.equal(text(string(s.file)).split(/\r?\n/)[n-1]?.trim(),s.anchor,`${name}: missing source guard`);
    }
  }
  for (const raw of array(c.rows)) for (const domain of array(object(raw).rejectionDomains)) assert.ok(domains[string(domain)],`unknown rejection domain ${String(domain)}`);
}

export function validateContract(value: unknown): void {
  const c=object(value); assert.equal(c.schema,'qt-parity-v1');
  checkSources(c); policies(c); checkSemanticBindings(c);
}

type ReferenceKind = 'command'|'state'|'state-read'|'ui-state'|'ui-readback'|'ui-effect'|'artifact'|'collection-effect'|'config-field';
type BindingReference = {readonly file:string;readonly line:number;readonly expression:string;readonly kind:ReferenceKind};
type SourceRange = readonly [file:string, first:number, last:number];
const mainSource='workbench/src/main.ts', desktopSource='src/desktop.cpp', rendererSource='workbench/src/renderer.ts';
function reference(value:unknown): BindingReference {
  const r=object(value),kind=string(r.kind),line=r.line;
  assert.ok(typeof line==='number'&&Number.isInteger(line)&&line>0,'semantic reference line');
  switch(kind){
    case 'command': case 'state': case 'state-read': case 'ui-state': case 'ui-readback':
    case 'ui-effect': case 'artifact': case 'collection-effect': case 'config-field':
      return {file:string(r.file),line,expression:string(r.expression),kind};
    default: assert.fail('semantic reference kind');
  }
}
const escapePattern=(s:string):string=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const sourceLine=(file:string,n:number):string=>text(file).split(/\r?\n/)[n-1]??'';
const inside=(r:BindingReference,ranges:readonly SourceRange[]):boolean=>ranges.some(([file,first,last])=>r.file===file&&r.line>=first&&r.line<=last);

// Reviewed direct handler/helper boundaries in the pinned source, not expected
// command/snapshot prose. A reference must belong to its capability's path.
// This intentionally stays local to the four verify-1 findings.
const legacyEffects:Readonly<Record<number,readonly (readonly [number,number])[]>>={
  58:[[58,63]],135:[[135,135]],190:[[166,182]],191:[[191,191],[175,176]],
  192:[[192,192],[159,165],[148,158]],193:[[193,193],[188,188],[164,164]],
  194:[[194,194]],195:[[195,195]],196:[[196,196]],197:[[197,197]],198:[[198,198],[127,127]],
  199:[[128,142]],200:[[200,200]],201:[[201,201]],202:[[202,202]],203:[[203,208],[148,158]],
  209:[[209,209]],210:[[210,215]],216:[[76,107]],217:[[217,217]],124:[[124,124]],125:[[125,125]],
};
const controlsSource='workbench/src/ui/run-controls.ts',configSource='workbench/src/ui/config-panel.ts';
const forceToggleEntry = "input.addEventListener('change',()=>{";
const forceToggleTokens = Object.values(NATIVE_FORCE_DISPLAY).map(({category}) => 'native-force-'+category);
const forceToggleCommand = "for(const id of ['A','B'] as const)scene.inspection(id).setNativeForceVisible(name,input.checked)";
const forceToggleDisabled = 'input.disabled=!overlay';
export function reviewedLine(file:string,needle:string):number {
  const matches=text(file).split(/\r?\n/).flatMap((line,index)=>line.includes(needle)?[index+1]:[]);
  assert.equal(matches.length,1,'reviewed unique source seam '+file+'/'+needle);const line=matches[0];assert.ok(line);return line;
}
const legacyOffset=reviewedLine(mainSource,'function legacyMain(): void {')-11;
const moved=(line:number):number=>line+legacyOffset;
const clientEffects:Readonly<Record<number,readonly (readonly [number,number])[]>>=Object.fromEntries(Object.entries(legacyEffects).map(([line,ranges])=>[moved(Number(line)),ranges.map(([first,last])=>[moved(first),moved(last)] as const)]));
type NativeClientPath={readonly file:string;readonly line:number;readonly covers:readonly string[];readonly commands:readonly BindingReference[];readonly effects:readonly SourceRange[]};
type Seam={readonly file:string;readonly needle:string;readonly expression:string;readonly kind:ReferenceKind};
export const seam=(value:Seam):BindingReference=>({file:value.file,line:reviewedLine(value.file,value.needle),expression:value.expression,kind:value.kind});
const cover=(file:string,needle:string,token:string):string=>`${file}:${reviewedLine(file,needle)}:three-action:${token}`;
const range=(file:string,first:string,last=first):SourceRange=>[file,reviewedLine(file,first),reviewedLine(file,last)];
const nativePath=(value:{readonly file:string;readonly entry:string;readonly token:string;readonly commands:readonly Seam[];readonly effects:readonly SourceRange[];readonly extra?:readonly string[]}):NativeClientPath=>({
  file:value.file,line:reviewedLine(value.file,value.entry),covers:[cover(value.file,value.entry,value.token),...(value.extra??[])],commands:value.commands.map(seam),effects:value.effects});
export const nativeClientPaths:Readonly<Record<string,NativeClientPath>>={
  'QTP-0893':nativePath({file:mainSource,entry:"button('import').textContent",token:"button('import').onclick",commands:[{file:mainSource,needle:"button('import').textContent",expression:"location.href='/?client=legacy'",kind:'command'}],effects:[range(mainSource,"button('import').textContent")]}),
  'QTP-0894':nativePath({file:mainSource,entry:'choose.onclick=',token:'choose.onclick',commands:[{file:mainSource,needle:'choose.onclick=',expression:'selectRecord(record.runId,record.generation)',kind:'command'}],effects:[range(mainSource,'async function selectRecord(','async function connect('),range(mainSource,'const controls = new NativeRunControls(','function displayed()')]}),
  'QTP-0895':nativePath({file:mainSource,entry:"button('run').onclick=",token:"button('run').onclick",commands:[{file:mainSource,needle:'const job=await client.submit(',expression:'client.submit(panel.admission.run,crypto.randomUUID())',kind:'command'}],effects:[range(mainSource,'const job=await client.submit('),range(mainSource,'const controls = new NativeRunControls(','function displayed()')]}),
  'QTP-0896':nativePath({file:controlsSource,entry:"{command:'start'",token:'native.start',commands:[{file:controlsSource,needle:'const receipt=await this.client.command(',expression:'this.client.command(previous.job,action)',kind:'command'}],effects:[range(controlsSource,'private accept(','async refresh()'),range(controlsSource,'async execute(','private fail(')],extra:[
    cover(controlsSource,"{command:'start'",'native.pause'),cover(controlsSource,"{command:'start'",'native.resume'),cover(controlsSource,"{command:'singleStep'",'native.singleStep'),cover(controlsSource,"{command:'singleStep'",'native.reset'),cover(controlsSource,"this.refreshButton.addEventListener('click'",'native.refresh'),cover(mainSource,"controlsHost.addEventListener(",'controlsHost')]}),
  'QTP-0897':nativePath({file:controlsSource,entry:"{command:'singleStep'",token:'native.cancel',commands:[{file:controlsSource,needle:'const receipt=await this.client.command(',expression:'this.client.command(previous.job,action)',kind:'command'}],effects:[range(controlsSource,'private accept(','async refresh()'),range(controlsSource,'async execute(','private fail(')]}),
  'QTP-0898':nativePath({file:mainSource,entry:'reconnect.onclick=',token:'reconnect.onclick',commands:[{file:mainSource,needle:'const models=await client.connect();',expression:'client.connect',kind:'command'}],effects:[range(mainSource,'async function connect(',"button('run').onclick=")]}),
  'QTP-0899':nativePath({file:mainSource,entry:'newExperiment.onclick=',token:'newExperiment.onclick',commands:[{file:mainSource,needle:'store?.clearSelection();view=null',expression:'store?.clearSelection()',kind:'command'}],effects:[range(mainSource,'newExperiment.onclick=',"controlsHost.addEventListener(")]}),
  'QTP-0900':nativePath({file:configSource,entry:"select('原生注册模板','template'",token:'configuration.template',commands:[{file:configSource,needle:"label(name,control,key,this.element);control.addEventListener",expression:'this.changed()',kind:'command'}],effects:[range(configSource,"label(name,control,key,this.element);control.addEventListener"),range(configSource,'try{draft=this.state.draft(')]}),
  'QTP-0901':nativePath({file:mainSource,entry:"document.querySelectorAll<HTMLButtonElement>('[data-mode]').forEach(tab=>",token:'tab.onclick',commands:[{file:mainSource,needle:"node.classList.toggle('active',node===tab)",expression:'render()',kind:'command'}],effects:[range(mainSource,"const data=tab.dataset.mode==='data'","node.classList.toggle('active',node===tab)")]}),
  'QTP-0902':nativePath({file:mainSource,entry:"element('replay').oninput=",token:"element('replay').oninput",commands:[{file:mainSource,needle:"element('replay').oninput=",expression:'render()',kind:'command'}],effects:[range(mainSource,"element('replay').oninput="),range(mainSource,'const job=view?.job,'),range(mainSource,'generationSelect.onchange=',"element('replay').oninput=")],extra:[cover(mainSource,'generationSelect.onchange=','generationSelect.onchange')]}),
  'QTP-0903':nativePath({file:mainSource,entry:"window.addEventListener('pagehide'",token:'window',commands:[{file:mainSource,needle:"displayHost.addEventListener('native-display-ready'",expression:'render()',kind:'command'},{file:mainSource,needle:"window.addEventListener('pagehide'",expression:'scene.dispose()',kind:'command'}],effects:[range(mainSource,"displayHost.addEventListener('native-display-ready'"),range(mainSource,"window.addEventListener('pagehide'")],extra:[cover(mainSource,"displayHost.addEventListener('native-display-ready'",'displayHost')]}),
  'QTP-0905':nativePath({file:mainSource,entry:forceToggleEntry,token:forceToggleTokens[0]!,
    extra:forceToggleTokens.slice(1).map(token=>cover(mainSource,forceToggleEntry,token)),
    commands:[{file:mainSource,needle:forceToggleCommand,expression:'scene.inspection(id).setNativeForceVisible(name,input.checked)',kind:'command'}],
    effects:[range(mainSource,forceToggleDisabled)]}),
};

const rendererControls = {
  'QTP-0686': {registration:"this.fitButton.addEventListener('click'",token:'this.fitButton.click',handler:'fitView'},
  'QTP-0687': {registration:"canvas.addEventListener('webglcontextlost'",token:'canvas.webglcontextlost',handler:'contextLost'},
  'QTP-0688': {registration:"canvas.addEventListener('webglcontextrestored'",token:'canvas.webglcontextrestored',handler:'contextRestored'},
} as const;

function historicalEntry(row:ObjectValue): {readonly file:string;readonly line:number} {
  const source=object(row.source),file=string(source.file),line=source.line;
  assert.ok(typeof line==='number');
  if(file!=='workbench/index.html')return {file,line};
  const key=string(array(row.covers)[0]),token=key.split(':').at(-1);assert.ok(token);
  const code=text(mainSource).split(/\r?\n/);
  const needle=row.kind==='three-tab'?"'[data-mode]'":token.startsWith('edit-')?"buttons('edit-'+id)":`('${token}')`;
  const index=code.findIndex(s=>s.includes('addEventListener')?s.split('.addEventListener')[0]?.includes(needle):s.includes('drawChart(')&&s.includes(needle));
  assert.ok(index>=0,`semantic DOM handler missing: ${token}`);
  return {file:mainSource,line:index+1};
}
function checkSemanticBindings(c:ObjectValue):void {
  const rows=array(c.rows).map(object);
  const critical=['src/desktop.cpp:645:field:identity_','src/desktop.cpp:656:field:statusLabel_','qml/CardPanel.qml:42:qml-handler:onClicked'];
  for(const key of critical){
    const owners=rows.filter(r=>array(r.covers).includes(key));
    assert.equal(owners.length,1,`semantic capability must own ${key}`);
    const owner=owners[0];assert.ok(owner);
    const s=object(owner.source);assert.equal(`${String(s.file)}:${String(s.line)}`,key.split(':').slice(0,2).join(':'),'semantic unrelated capability mapping');
    assert.ok(!array(c.sourceMappings).some(m=>object(m).key===key),'semantic readback/action cannot be plumbing');
  }
  const classic=rows.find(r=>array(r.covers).includes(critical[2]));assert.ok(classic);
  const declaration=array(c.sourceMappings).map(object).find(m=>m.key==='src/card_panel_bridge.hpp:45:bridge-api:showClassic');assert.ok(declaration);
  assert.deepEqual(declaration.capabilities,[classic.id],'semantic bridge declaration owner');
  for(const row of rows){
    const native=object(row.native),source=object(row.source),file=string(source.file),line=source.line;
    const pointerHandlers:Readonly<Record<string,string>>={'QTP-0335':'mousePressEvent','QTP-0336':'mouseMoveEvent','QTP-0337':'wheelEvent'};
    const rendererControl = rendererControls[String(row.id) as keyof typeof rendererControls];
    if (rendererControl) {
      const owner = reviewedLine(rendererSource,rendererControl.registration);
      assert.deepEqual({file,line},{file:rendererSource,line:owner},'semantic renderer event ownership');
      assert.deepEqual(row.covers,[cover(rendererSource,rendererControl.registration,rendererControl.token)],'semantic renderer event coverage');
      assert.equal(native.command,'this.'+rendererControl.handler,'semantic renderer event handler');
    }
    const required=native.status==='existing-historical'||String(row.id) in nativeClientPaths||String(row.id) in pointerHandlers||(file===mainSource&&typeof line==='number'&&line>=moved(234))||critical.some(k=>array(row.covers).includes(k))||array(row.covers).includes('src/desktop.cpp:640:field:choose_');
    if(!required)continue;
    assert.ok(typeof line==='number');
    const b=object(native.semantic),kind=string(b.kind),entry=object(b.entry),entryLine=entry.line;
    assert.ok(typeof entryLine==='number');
    const commands=array(b.commands).map(reference),observables=array(b.observables).map(reference);
    assert.ok(commands.length>0&&observables.length>0,'semantic empty references');
    assert.ok(commands.every(r=>r.kind==='command')&&observables.every(r=>r.kind!=='command'),'semantic command/observable roles');
    let commandRanges:readonly SourceRange[]=[],effectRanges:readonly SourceRange[]=[];
    switch(kind){
      case 'qt-pointer': {
        const handler=pointerHandlers[String(row.id)];assert.ok(handler,'semantic Studio pointer capability');
        assert.equal(file,'src/model_studio.cpp');
        assert.equal(line,reviewedLine(file,`void ${handler}(`),'semantic Studio pointer handler ownership');
        assert.deepEqual(entry,{file,line});
        const next=text(file).split(/\r?\n/).findIndex((code,index)=>index>=line&&code.trim()==='}');
        assert.ok(next>=line,'semantic Studio handler end');
        // mouseMoveEvent has an inner button guard; include its trailing pointer update.
        const last=handler==='mouseMoveEvent'?reviewedLine(file,'void wheelEvent(')-1:next+1;
        commandRanges=[[file,line,last]];effectRanges=commandRanges;break;
      }
      case 'native-client': {
        const path=nativeClientPaths[String(row.id)];assert.ok(path,'semantic native client control');
        assert.equal(file,path.file);assert.deepEqual(entry,{file,line});
        assert.equal(native.status,'ui-only','native adapter is not full model parity');assert.deepEqual(row.models,['presentation'],'native adapter is not full model parity');
        assert.equal(line,path.line,'semantic native handler belongs to another capability');
        assert.deepEqual(row.covers,path.covers,'semantic native control ownership');
        assert.deepEqual(commands,path.commands,'semantic native command belongs to another capability');
        commandRanges=path.commands.map(r=>[r.file,r.line,r.line]);effectRanges=path.effects;
        break;
      }
      case 'config-field': {
        assert.equal(row.kind,'three-field');assert.equal(file,mainSource);assert.deepEqual(entry,{file,line});
        commandRanges=[[mainSource,moved(60),moved(60)]];effectRanges=[[mainSource,line,line]];
        const paths=array(b.paths).map(string);assert.ok(paths.length>0);
        const tokens=array(row.covers).map(k=>string(k).split(':').at(-1));
        const definitions=sourceLine(file,line);
        for(const p of paths){
          let value:unknown=defaultConfig();for(const part of p.split('.'))value=object(value)[part];
          assert.ok(typeof value==='number'||typeof value==='boolean',`semantic nonexistent Config field ${p}`);
          const leaf=p.split('.').at(-1);assert.ok(leaf);
          const token=leaf==='enabled'?p.split('.').slice(1).join('.'):leaf;
          assert.deepEqual(tokens,[token],'semantic field mapped to unrelated source control');
          assert.ok(definitions.includes(`['${leaf}'`)||(leaf==='enabled'&&definitions.includes(`['${p.split('.')[1]}'`)),'semantic field definition mismatch');
          if(p.includes('.'))assert.match(sourceLine(mainSource,moved(50)),/field\(d,editCar\+'\.'\)/);
          if(p.split('.').length===3)assert.match(sourceLine(mainSource,moved(52)),/editCar\+'\.'\+name\+'\.'/);
        }
        assert.deepEqual(observables.map(r=>r.expression),paths.map(p=>'draft.'+p),'semantic draft readback mismatch');
        assert.ok(commands.every(r=>r.expression==='setPath'),'semantic field setter mismatch');
        break;
      }
      case 'event': {
        assert.equal(native.status,'existing-historical');
        assert.deepEqual(entry,historicalEntry(row),'semantic handler belongs to another capability');
        if(entry.file===rendererSource){
          const fit=reviewedLine(rendererSource,"this.fitButton.addEventListener('click'"),lost=reviewedLine(rendererSource,"canvas.addEventListener('webglcontextlost'"),restored=reviewedLine(rendererSource,"canvas.addEventListener('webglcontextrestored'");
          const ranges:Readonly<Record<number,readonly [number,number]>>={
            [fit]:[reviewedLine(rendererSource,'private readonly fitView ='),reviewedLine(rendererSource,'private readonly resize =')-2],
            [lost]:[reviewedLine(rendererSource,'private readonly contextLost ='),reviewedLine(rendererSource,'private readonly contextRestored =')-2],
            [restored]:[reviewedLine(rendererSource,'private readonly contextRestored ='),reviewedLine(rendererSource,'private fail(message:')-2]};
          const range=ranges[entryLine];assert.ok(range,'semantic renderer entry');
          commandRanges=[[rendererSource,entryLine,entryLine]];effectRanges=[[rendererSource,...range],
            ...(entryLine===lost?[[rendererSource,reviewedLine(rendererSource,'private fail(message:'),reviewedLine(rendererSource,'private installEnvironment(')-2] satisfies SourceRange]:[]),
            ...(entryLine===fit?[[rendererSource,reviewedLine(rendererSource,'  setCameraState('),reviewedLine(rendererSource,'  setInspectionView(')-2] satisfies SourceRange]:[])];
          const handler=sourceLine(rendererSource,entryLine).match(/, this\.(\w+)\)/)?.[1];assert.ok(handler);
          assert.ok(sourceLine(rendererSource,range[0]).includes(` ${handler} =`),'semantic renderer dispatch');
        }else{
          const ranges=clientEffects[entryLine];assert.ok(ranges,'semantic client entry');
          const originalLine=entryLine-legacyOffset;
          const last=originalLine===58?moved(63):originalLine===203?moved(208):originalLine===210?moved(215):entryLine;
          commandRanges=[[mainSource,entryLine,last]];effectRanges=ranges.map(([first,last])=>[mainSource,first,last]);
          if(originalLine===190){assert.match(sourceLine(mainSource,moved(190)),/=>void startRun\(\)/);assert.match(sourceLine(mainSource,moved(166)),/function startRun\(\)/);}
        }
        break;
      }
      case 'qt-readback': {
        assert.equal(file,desktopSource);assert.ok(line===645||line===656);assert.deepEqual(entry,{file,line});
        const widget=sourceLine(file,line).match(/(\w+_) = new QLabel/)?.[1];assert.ok(widget);
        const setter=line===645?735:801;
        commandRanges=[[file,setter,setter]];effectRanges=commandRanges;
        assert.deepEqual(commands.map(r=>r.expression),[`${widget}->setText`],'semantic readback writer');
        assert.deepEqual(observables.map(r=>r.expression),[`${widget}->text()`],'semantic readback target');
        break;
      }
      case 'qt-action':
        assert.equal(file,desktopSource);assert.equal(line,640);assert.deepEqual(entry,{file,line:669});
        assert.match(sourceLine(file,669),/connect\(choose_, &QPushButton::clicked/);
        commandRanges=[[file,670,679]];effectRanges=[[file,708,739]];
        assert.match(sourceLine(file,708),/bool selectJobFile\(/);break;
      case 'qml-action':
        assert.equal(file,'qml/CardPanel.qml');assert.equal(line,42);assert.deepEqual(entry,{file,line});
        assert.equal(commands[0]?.expression,sourceLine(file,line).match(/onClicked:\s*(\S+)\s*}/)?.[1],'semantic QML handler mismatch');
        assert.match(sourceLine('src/card_panel_bridge.cpp',259),/CardPanelBridge::showClassic\(\)/);
        assert.match(sourceLine('src/card_panel_bridge.cpp',267),/callback = bindings_\.showClassic/);
        assert.match(sourceLine('src/card_panel_bridge.cpp',269),/callback\(\)/);
        assert.match(sourceLine(desktopSource,1907),/bindings.showClassic =/);
        commandRanges=[[file,line,line]];effectRanges=[[desktopSource,1909,1910]];break;
      default: assert.fail('semantic unsupported binding kind');
    }
    for(const r of [...commands,...observables]){
      assert.ok(inside(r,r.kind==='command'?commandRanges:effectRanges),`semantic reference outside capability path: ${String(row.id)} ${r.expression}`);
      const code=sourceLine(r.file,r.line),escaped=escapePattern(r.expression);
      if(r.kind==='command'&&kind==='event'&&code.includes('.addEventListener(')){
        const callback=code.slice(code.indexOf('.addEventListener(')).replace(/^\.addEventListener\([^,]+,\s*/,'');
        assert.ok(callback.includes(r.expression),'semantic command is not in the event callback');
      }
      switch(r.kind){
        case 'config-field':break; // Parsed against defaultConfig and the exact field template above.
        case 'ui-readback':assert.ok(code.includes(r.expression.replace('->text()','->setText').replace('->currentIndex()','->setCurrentIndex')),'semantic readback setter missing');break;
        case 'state':assert.match(code,new RegExp(`(?<![\\w.])${escaped}\\s*(?:=(?!=)|\\+\\+)`),'semantic state is not written on this path');break;
        case 'ui-state':assert.match(code,new RegExp(`${escaped}(?:\\s*=|\\.(?:copy|set|fromArray)\\()`),'semantic UI state is not written on this path');break;
        case 'artifact':assert.ok(code.includes('download(')&&code.includes(r.expression),'semantic artifact not downloaded');break;
        case 'command':case 'state-read':case 'ui-effect':case 'collection-effect':assert.ok(code.includes(r.expression),'semantic expression absent from source');break;
        default: {const unreachable:never=r.kind;assert.fail(`semantic kind ${unreachable}`);}
      }
    }
    assert.equal(native.command,commands.map(r=>r.expression).join('; '),'semantic command differs from executable source references');
    assert.equal(native.snapshot,observables.map(r=>`${r.kind}: ${r.expression}`).join('; '),'semantic snapshot differs from observable source references');
  }
}
const load=(): unknown => JSON.parse(readFileSync(contractFile,'utf8'));
for (const entry of ['workbench/src/main.ts:43','workbench/src/renderer.ts:193','workbench/src/main.ts:999999','workbench/src/nonexistent-entry.ts:1','planned/unimplemented: hidden historical coordinate']) test(`rejects incorrect Three entry ${entry}`,()=>{
  // Given a historical field with a false coordinate; When validating; Then source resolution rejects it.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0661');assert.ok(row);
  const changed={...row,three:{...object(row.three),entry}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/Three entry|ENOENT/);
});
test('full matrix covers current production sources with unique IDs and task/test routes',()=>{
  // Given the on-disk candidate; When parsing its matrix; Then all sources and domains are covered.
  validateContract(load());
});
test('rejects missing reset action when the source still connects it',()=>{
  // Given a matrix with the desktop reset connection removed; When validating; Then coverage fails.
  const c=object(structuredClone(load())); const rows=array(c.rows);
  const reset=inventory().find(i=>i.file==='src/desktop.cpp'&&i.kind==='action'&&i.token==='reset.clicked'); assert.ok(reset);
  const altered={...c,rows:rows.filter(r=>!array(object(r).covers).includes(reset.key))};
  assert.ok(altered.rows.length<rows.length); assert.throws(()=>validateContract(altered),/uncovered source action/);
});
test('rejects fictional dynamic paired support',()=>{
  // Given a paired row advertising dynamic; When validating; Then the native-only pair set fails.
  const c=object(structuredClone(load())); const rows=array(c.rows); const i=rows.findIndex(r=>object(r).domain==='paired'); assert.ok(i>=0);
  const altered={...c,rows:rows.map((r,n)=>n===i?{...object(r),models:['legacy','extended','dynamic']}:r)};
  assert.throws(()=>validateContract(altered),/paired only legacy/);
});
for (const [file,kind,token] of [
  ['qml/CardPanel.qml','qml-repeater','reset'],
  ['qml/PartCard.qml','qml-operation','spinRate'],
  ['src/card_panel_bridge.cpp','bridge-operation','grade'],
  ['workbench/index.html','three-control','import'],
] as const) test(`rejects removed ${file}/${token} while the real source retains it`,()=>{
  // Given one removed real control mapping; When validating; Then that source seam is uncovered.
  const c=object(structuredClone(load())), rows=array(c.rows);
  const entry=inventory().find(i=>i.file===file&&i.kind===kind&&i.token===token); assert.ok(entry);
  const remaining=rows.filter(r=>!array(object(r).covers).includes(entry.key)); assert.ok(remaining.length<rows.length);
  assert.throws(()=>validateContract({...c,rows:remaining}),/uncovered source action/);
});
test('rejects missing rejection-domain metadata',()=>{
  // Given a real row without its rejection domains; When validating; Then admission information is mandatory.
  const c=object(structuredClone(load())), rows=array(c.rows); assert.ok(rows[0]);
  assert.throws(()=>validateContract({...c,rows:[{...object(rows[0]),rejectionDomains:[]},...rows.slice(1)]}),/missing rejection domain/);
});
test('rejects empty and missing matrix data',()=>{
  // Given absent or empty data; When validating; Then no vacuous pass is possible.
  for (const value of [null,{},[],{schema:'qt-parity-v1'}, {...object(load()),rows:[]}]) assert.throws(()=>validateContract(value));
});
test('source additions cannot silently escape the coverage scanner',()=>{
  // Given the current scanner; When reading live sources; Then the independently known entry seams exist.
  const items=inventory();
  for (const [file,token] of [['src/desktop.cpp','reset.clicked'],['src/paired_window.cpp','reset.clicked'],['src/model_studio.cpp','cycle.valueChanged'],['src/model_studio.cpp','save.clicked'],['qml/CardPanel.qml','reset'],['qml/PartCard.qml','spinRate'],['workbench/index.html','trajectory'],[mainSource,"button('run').onclick"],[controlsSource,'native.cancel'],[configSource,'configuration.template'],[mainSource,"element('replay').oninput"]]) {
    assert.ok(items.some(i=>i.file===file&&i.token===token),`scanner lost ${file}/${token}`);
  }
});
test('historical Three configuration domain still rejects actual invalid inputs',()=>{
  // Given the real old model; When configuring invalid inputs; Then its own validator rejects them.
  const valid=defaultConfig(); validateConfig(valid);
  for (const invalid of [{...valid,headwind:-1},{...valid,grade:.151},{...valid,duration:121},{...valid,A:{...valid.A,mass:NaN}},{...valid,steerAngleRad:.1}]) assert.throws(()=>validateConfig(invalid));
});
test('desktop numeric field bindings name the actual native applied config field',()=>{
  // Given resetSession assignments in the source; When reading their parity rows; Then each binding names that applied field.
  const c=object(load()), rows=array(c.rows), code=text('src/desktop.cpp');
  for(const match of code.matchAll(/(?:config|extended->)\.?([A-Za-z]+)\s*=\s*(\w+_)->value\(\)/g)) {
    const field=string(match[1]),widget=string(match[2]);
    const entry=inventory().find(i=>i.file==='src/desktop.cpp'&&i.kind==='field'&&i.token===widget); assert.ok(entry);
    const matching=rows.filter(r=>array(object(r).covers).includes(entry.key)); assert.ok(matching.length>0);
    assert.ok(matching.some(r=>string(object(object(r).native).binding).includes(field)),`incorrect applied binding for ${widget}/${field}`);
  }
});

for(const id of ['QTP-0002','QTP-0668','QTP-0714'])for(const member of ['command','snapshot'])test(`rejects replaced ${member} on ${id}`,()=>{
  // Given the reviewed row with a nonexistent reference; When validating; Then its source binding rejects it.
  const c=object(structuredClone(load())),row=array(c.rows).map(object).find(r=>r.id===id);assert.ok(row);
  const changed={...row,native:{...object(row.native),[member]:'unrelatedCapability()'}};
  assert.throws(()=>validateContract({...c,rows:array(c.rows).map(r=>object(r).id===id?changed:r)}),new RegExp(`semantic ${member} differs`));
});
test('rejects a real reset handler attributed to run even when its reference text agrees',()=>{
  // Given clearView really exists; When run points at reset's handler; Then source ownership rejects it.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0668');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const changed={...row,native:{...native,command:'clearView()',semantic:{...semantic,commands:[{file:mainSource,line:moved(193),expression:'clearView()',kind:'command'}]}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic reference outside capability path/);
});
test('rejects a real wind-speed field attributed to the run snapshot',()=>{
  // Given windSpeed really exists; When run claims the tunnel control's field; Then its source path differs.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0668');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const changed={...row,native:{...native,snapshot:'state: windSpeed',semantic:{...semantic,observables:[{file:mainSource,line:moved(209),expression:'windSpeed',kind:'state'}]}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic reference outside capability path/);
});
test('rejects a real Config field belonging to another generated control',()=>{
  // Given torque is a valid field; When the mass control claims it; Then the field template and coverage disagree.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0868');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const changed={...row,native:{...native,snapshot:'config-field: draft.A.torque',semantic:{...semantic,paths:['A.torque'],observables:[{file:mainSource,line:moved(44),expression:'draft.A.torque',kind:'config-field'}]}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic field mapped to unrelated source control/);
});
for(const key of ['src/desktop.cpp:645:field:identity_','src/desktop.cpp:656:field:statusLabel_','qml/CardPanel.qml:42:qml-handler:onClicked'])test(`rejects unrelated capability ownership of ${key}`,()=>{
  // Given coverage is still complete; When the fact is moved to jobPath/root; Then semantic ownership rejects it.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object);
  const target=key.startsWith('qml/')?'QTP-0712':'QTP-0001';
  const changed=rows.map(r=>({...r,covers:[...array(r.covers).filter(k=>k!==key),...(r.id===target?[key]:[])]}));
  assert.throws(()=>validateContract({...c,rows:changed}),/semantic unrelated capability mapping/);
});
test('rejects a missing native handler while the current default client still exposes it',()=>{
  // Given the live native submit control; When its mapping is removed; Then coverage fails.
  const c=object(structuredClone(load())),entry=inventory().find(i=>i.token==="button('run').onclick");assert.ok(entry);
  const rows=array(c.rows).filter(r=>!array(object(r).covers).includes(entry.key));
  assert.throws(()=>validateContract({...c,rows}),/uncovered source action/);
});
test('rejects native submit attributed to the real cancel command',()=>{
  // Given a real cancel call; When native submit claims that command; Then handler ownership rejects it.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0895');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const cancel=nativeClientPaths['QTP-0897'];assert.ok(cancel);
  const changed={...row,native:{...native,command:cancel.commands.map(r=>r.expression).join('; '),semantic:{...semantic,commands:cancel.commands}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic native command belongs to another capability/);
});
test('rejects native submit claiming the real historical tunnel state',()=>{
  // Given an existing historical state; When native submit claims it as its snapshot; Then its path differs.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object),row=rows.find(r=>r.id==='QTP-0895');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const changed={...row,native:{...native,snapshot:'state: windSpeed',semantic:{...semantic,observables:[{file:mainSource,line:moved(209),expression:'windSpeed',kind:'state'}]}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic reference outside capability path/);
});
test('rejects a stale renderer candidate hash while preserving its immutable baseline',()=>{
  // Given the real protected renderer; When only its current identity is false; Then byte identity rejects it.
  const c=object(structuredClone(load())),sources=array(c.sources).map(object);
  const changed=sources.map(s=>s.file===rendererSource?{...s,sha256:'0'.repeat(64)}:s);
  assert.throws(()=>validateContract({...c,sources:changed}),/candidate hash changed/);
});
test('rejects exchanged real Studio press and wheel handlers with complete source coverage',()=>{
  // Given two genuine source paths; When their capability IDs are exchanged; Then ownership fails.
  const c=object(structuredClone(load())),rows=array(c.rows).map(object);
  const press=rows.find(r=>r.id==='QTP-0335'),wheel=rows.find(r=>r.id==='QTP-0337');assert.ok(press&&wheel);
  const changed=rows.map(r=>r===press?{...press,source:wheel.source,covers:wheel.covers,native:wheel.native}:r===wheel?{...wheel,source:press.source,covers:press.covers,native:press.native}:r);
  assert.throws(()=>validateContract({...c,rows:changed}),/semantic Studio pointer handler ownership/);
});
test('rejects a Studio pointer read claimed as a state write',()=>{
  const c=object(structuredClone(load())),rows=array(c.rows).map(object);
  const row=rows.find(r=>r.id==='QTP-0336');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic),observables=array(semantic.observables).map(object);
  const changed=observables.map(ref=>ref.expression==='last_'?{...ref,line:reviewedLine('src/model_studio.cpp','const auto d = e->position() - last_;')}:ref);
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?{...row,native:{...native,semantic:{...semantic,observables:changed}}}:r)}),/semantic state is not written on this path/);
});

test('rejects exchanging WebGL loss and restoration with complete event coverage',()=>{
  const c=object(load()),rows=array(c.rows).map(object);
  const lost=rows.find(row=>row.id==='QTP-0687'),restored=rows.find(row=>row.id==='QTP-0688');
  assert.ok(lost&&restored);
  function exchange(row:ObjectValue,other:ObjectValue):ObjectValue {
    return {...row,source:other.source,covers:other.covers,native:other.native,three:other.three};
  }
  const changed=rows.map(row=>row===lost?exchange(lost,restored):row===restored?exchange(restored,lost):row);
  assert.throws(()=>validateContract({...c,rows:changed}),/semantic renderer event ownership/);
});

test('rejects attributing the constructor frame to WebGL restoration',()=>{
  const c=object(load()),rows=array(c.rows).map(object);
  const row=rows.find(r=>r.id==='QTP-0688');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const line=text(rendererSource).split(/\r?\n/).findIndex(value=>value.trim()==='this.frame = requestAnimationFrame(this.draw);')+1;
  assert.ok(line>0&&line<reviewedLine(rendererSource,'private readonly contextRestored ='));
  const observables=array(semantic.observables).map(object)
    .map(ref=>ref.expression==='this.frame'?{...ref,line}:ref);
  const changed={...row,native:{...native,semantic:{...semantic,observables}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic reference outside capability path/);
});

for (const category of ['gravity','aero']) test('rejects unowned native force toggle '+category,()=>{
  const c=object(load()),rows=array(c.rows).map(object);
  const row=rows.find(r=>r.id==='QTP-0905');assert.ok(row);
  const key=cover(mainSource,forceToggleEntry,'native-force-'+category);
  assert.ok(array(row.covers).includes(key));
  const changed={...row,covers:array(row.covers).filter(covered=>covered!==key)};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),
    new RegExp('uncovered source action/field/tab: .*native-force-'+category));
});

test('rejects a native force toggle claimed by the experiment reset control',()=>{
  const c=object(load()),rows=array(c.rows).map(object);
  const toggle=rows.find(r=>r.id==='QTP-0905'),reset=rows.find(r=>r.id==='QTP-0899');
  assert.ok(toggle&&reset);
  const [gravity,aero]=array(toggle.covers);
  const changed=rows.map(row=>row===toggle?{...row,covers:[aero]}:row===reset?{...row,covers:[...array(row.covers),gravity]}:row);
  assert.throws(()=>validateContract({...c,rows:changed}),/semantic native control ownership/);
});

test('rejects attributing automatic overlay sync to the native force toggle',()=>{
  const c=object(load()),rows=array(c.rows).map(object);
  const row=rows.find(r=>r.id==='QTP-0905');assert.ok(row);
  const native=object(row.native),semantic=object(native.semantic);
  const line=reviewedLine(mainSource,'for(const {name,input} of forceToggles)scene.inspection(id).setNativeForceVisible(');
  const commands=array(semantic.commands).map(object).map(ref=>({...ref,line}));
  const changed={...row,native:{...native,semantic:{...semantic,commands}}};
  assert.throws(()=>validateContract({...c,rows:rows.map(r=>r===row?changed:r)}),/semantic native command belongs to another capability/);
});
