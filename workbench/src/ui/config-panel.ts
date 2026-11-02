import type {Identity, JsonObject} from '../native-client.ts';
import {identity, object, opaque, text} from '../native-client.ts';
import {ROADS, ScenarioPanel, scenarioEffects, scenarioUnavailable} from './scenario-panel.ts';
import type {Model, Powertrain, Preset, Road, Scenario} from './scenario-panel.ts';

export const NUMERIC_FIELDS = [
  'durationS', 'stepS', 'massKg', 'throttle', 'brake', 'initialSpeedMps', 'windMps', 'roadGrade',
  'dragAreaM2', 'steerAngleRad', 'crossWindMps', 'payloadKg', 'ambientTemperatureK', 'roadTemperatureK',
  'altitudeM', 'tirePressurePa', 'accessoryPowerW', 'initialEngineTemperatureK', 'initialTireTemperatureK',
] as const;
export type NumericField = typeof NUMERIC_FIELDS[number];
function numericRecord<T>(map:(key:NumericField)=>T):Record<NumericField,T> {
  return {durationS:map('durationS'),stepS:map('stepS'),massKg:map('massKg'),throttle:map('throttle'),brake:map('brake'),
    initialSpeedMps:map('initialSpeedMps'),windMps:map('windMps'),roadGrade:map('roadGrade'),dragAreaM2:map('dragAreaM2'),
    steerAngleRad:map('steerAngleRad'),crossWindMps:map('crossWindMps'),payloadKg:map('payloadKg'),
    ambientTemperatureK:map('ambientTemperatureK'),roadTemperatureK:map('roadTemperatureK'),altitudeM:map('altitudeM'),
    tirePressurePa:map('tirePressurePa'),accessoryPowerW:map('accessoryPowerW'),initialEngineTemperatureK:map('initialEngineTemperatureK'),
    initialTireTemperatureK:map('initialTireTemperatureK')};
}
export type Field = NumericField | 'road';
export type Selection = 'default' | 'explicit';
export type Source = {
  readonly sourceId: string; readonly provenance: 'official_spec' | 'measured' | 'calibrated' | 'estimated' | 'assumed';
  readonly reference: string; readonly sha256: string | null;
};
export type Input = {readonly value: number | Road; readonly unit: string; readonly sourceId: string; readonly selection: Selection};
export type FieldSpec = {
  readonly option: string; readonly unit: string; readonly minimum: number | null; readonly maximum: number | null;
  readonly default: number | Road; readonly extendedOnly: boolean; readonly reason: string | null;
  readonly powertrains: readonly Powertrain[];
};
export type ConfigurationFields = Readonly<Record<Field, FieldSpec>>;
export type ConfigurationDraft = {
  readonly apiVersion: 'workbench-api-v1'; readonly kind: 'configuration'; readonly requestId: string;
  readonly idempotencyKey: string; readonly templateId: string; readonly model: Model; readonly powertrain: Powertrain;
  readonly scenario: Scenario; readonly parameters: Readonly<Record<Field, Input | null>> | null;
  readonly paired: {readonly dragAreaAM2: Input; readonly dragAreaBM2: Input} | null;
  readonly dynamicConfigBase64: readonly string[] | null; readonly mappedAero: false; readonly sources: readonly Source[];
  readonly units: 'SI'; readonly coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP';
};
export type NativeReadback = {
  readonly model: Model; readonly modelVersion: string; readonly integrator: string;
  readonly sides: readonly {readonly id: 'A' | 'B'; readonly options: Readonly<Record<string, string>>}[];
  readonly dynamic: null | {readonly rawSha256: string; readonly canonicalSha256: string;
    readonly canonicalJson: string; readonly configuration: JsonObject};
};
export type FrozenConfigurationRun = JsonObject & {readonly identity: Identity};
export type ConfigurationAdmission = {
  readonly configured: true; readonly configId: string; readonly run: FrozenConfigurationRun;
  readonly inputs: JsonObject; readonly nativeReadback: NativeReadback; readonly nativeReadbackSha256: string;
  readonly initialSample: JsonObject;
  readonly validation: {readonly nativeLaunched: true; readonly simulationJobCreated: false; readonly pid: number;
    readonly cleanupConfirmed: true; readonly activeAfterCleanup: 0}; readonly scientificStatus: 'unvalidated';
};
/** The integration writer supplies authenticated HTTP only; neither callback may start a job. */
export type ConfigurationTransport = {
  readonly submit: (draft: ConfigurationDraft, signal: AbortSignal) => Promise<ConfigurationAdmission>;
  readonly read: (configId: string, signal: AbortSignal) => Promise<ConfigurationAdmission>;
};
export type ConfigurationAvailability =
  | {readonly kind: 'editable'}
  | {readonly kind: 'busy' | 'frozen' | 'unknown'; readonly reason: string};
export class ConfigurationError extends Error {
  readonly code: string; readonly field: string;
  constructor(code: string, field: string, message: string) { super(message); this.name = 'ConfigurationError'; this.code = code; this.field = field; }
}

const LABELS: Readonly<Record<NumericField, string>> = {
  durationS: '时长', stepS: '公共步长', massKg: '质量', throttle: '油门', brake: '制动', initialSpeedMps: '初速',
  windMps: '顺风 +X（沿道路）', roadGrade: '恒坡（上坡为正）', dragAreaM2: '阻力面积', steerAngleRad: '前轮转角（左正）',
  crossWindMps: '侧风 +Y', payloadKg: '载荷', ambientTemperatureK: '环境 / 路温', roadTemperatureK: '路温（跟随环境）',
  altitudeM: '海拔', tirePressurePa: '胎压（固定）', accessoryPowerW: '附件轴功率',
  initialEngineTemperatureK: '引擎初温', initialTireTemperatureK: '轮胎初温',
};
const DISPLAY: Readonly<Partial<Record<NumericField, string>>> = {
  roadGrade: '%', steerAngleRad: '°', ambientTemperatureK: '°C', roadTemperatureK: '°C',
  tirePressurePa: 'kPa', initialEngineTemperatureK: '°C', initialTireTemperatureK: '°C',
};

function finite(value: unknown, field: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new ConfigurationError('NonFinite', field, '请输入有限数值。');
  return value;
}
function list(value: unknown): readonly unknown[] {
  if (!Array.isArray(value)) throw new ConfigurationError('InvalidType', '', '原生响应数组缺失。');
  return value;
}
function hashText(value: unknown): string {
  const result = text(value);
  if (!/^[0-9a-f]{64}$/.test(result)) throw new ConfigurationError('HashMismatch', '', '原生 SHA256 无效。');
  return result;
}
export async function sha256(bytes: Uint8Array): Promise<string> {
  const copy = new Uint8Array(bytes.length); copy.set(bytes);
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', copy)), n => n.toString(16).padStart(2, '0')).join('');
}
export function parseConfigurationFields(value: unknown): ConfigurationFields {
  const fields = object(object(value)['x-configurationFields']);
  const parse = (key: Field): FieldSpec => {
    const spec = object(fields[key]);
    const powers = list(spec.powertrains).map((p): Powertrain => {
      if (p !== 'electric' && p !== 'combustion') throw new ConfigurationError('UnknownSchema', key, '未知动力类型。');
      return p;
    });
    const road = ROADS.find(r => r.id === spec.default);
    const defaultValue = key === 'road' && road ? road.id : finite(spec.default, key);
    const expectedUnits: Readonly<Record<NumericField, string>> = {
      durationS:'s',stepS:'s',massKg:'kg',throttle:'1',brake:'1',initialSpeedMps:'m/s',windMps:'m/s',roadGrade:'1',
      dragAreaM2:'m^2',steerAngleRad:'rad',crossWindMps:'m/s',payloadKg:'kg',ambientTemperatureK:'K',roadTemperatureK:'K',
      altitudeM:'m',tirePressurePa:'Pa',accessoryPowerW:'W',initialEngineTemperatureK:'K',initialTireTemperatureK:'K',
    };
    if (spec.unit !== (key === 'road' ? '1' : expectedUnits[key]) || typeof spec.extendedOnly !== 'boolean')
      throw new ConfigurationError('UnknownSchema', key, '字段单位或可用性与当前界面不兼容。');
    return {option: text(spec.option), unit: spec.unit, minimum: key === 'road' ? null : finite(spec.minimum,key),
      maximum: key === 'road' ? null : finite(spec.maximum,key), default: defaultValue, extendedOnly: spec.extendedOnly,
      reason: spec.reason === null ? null : text(spec.reason), powertrains: powers};
  };
  return {...numericRecord(parse), road: parse('road')};
}

export function parseConfigurationAdmission(value: unknown): ConfigurationAdmission {
  const v = object(value), n = object(v.nativeReadback), validation = object(v.validation), r = object(v.run);
  if (v.configured !== true || v.scientificStatus !== 'unvalidated' || validation.nativeLaunched !== true ||
      validation.simulationJobCreated !== false || validation.cleanupConfirmed !== true || validation.activeAfterCleanup !== 0 ||
      r.kind !== 'run' || r.apiVersion !== 'workbench-api-v1') throw new ConfigurationError('InvalidType', '', '配置未获原生准入或工作进程未清理。');
  const model = n.model;
  if (model !== 'legacy' && model !== 'extended' && model !== 'dynamic') throw new ConfigurationError('UnknownSchema', 'model', '未知原生模型。');
  const sides = list(n.sides).map((side): NativeReadback['sides'][number] => {
    const s = object(side), id = s.id;
    if (id !== 'A' && id !== 'B') throw new ConfigurationError('InvalidType', '', '原生侧标识无效。');
    const options: Record<string,string> = {};
    for (const [key, val] of Object.entries(object(s.options))) options[key] = text(val);
    return {id, options};
  });
  const d = n.dynamic === null ? null : object(n.dynamic);
  const configId = opaque(v.configId), runIdentity = identity(r.identity);
  if (configId !== runIdentity.configId || runIdentity.model !== model || runIdentity.modelVersion!==n.modelVersion || runIdentity.integrator!==n.integrator)
    throw new ConfigurationError('HashMismatch', '', '准入与冻结运行身份不一致。');
  return {configured:true,configId,run:{...r,identity:runIdentity},inputs:object(v.inputs),nativeReadback:{model,
    modelVersion:text(n.modelVersion),integrator:text(n.integrator),sides,
    dynamic:d===null?null:{rawSha256:hashText(d.rawSha256),canonicalSha256:hashText(d.canonicalSha256),canonicalJson:text(d.canonicalJson),configuration:object(d.configuration)}},
    nativeReadbackSha256:hashText(v.nativeReadbackSha256),initialSample:object(v.initialSample),validation:{nativeLaunched:true,
      simulationJobCreated:false,pid:finite(validation.pid,''),cleanupConfirmed:true,activeAfterCleanup:0},scientificStatus:'unvalidated'};
}

export function displayUnit(key: NumericField, spec: FieldSpec): string { return DISPLAY[key] ?? spec.unit; }
export function fromDisplay(key: NumericField, value: number): number {
  switch (key) {
    case 'roadGrade': return value / 100;
    case 'steerAngleRad': return value * Math.PI / 180;
    case 'ambientTemperatureK': case 'roadTemperatureK': case 'initialEngineTemperatureK': case 'initialTireTemperatureK': return value + 273.15;
    case 'tirePressurePa': return value * 1000;
    default: return value;
  }
}
export function toDisplay(key: NumericField, value: number): number {
  switch (key) {
    case 'roadGrade': return value * 100;
    case 'steerAngleRad': return value * 180 / Math.PI;
    case 'ambientTemperatureK': case 'roadTemperatureK': case 'initialEngineTemperatureK': case 'initialTireTemperatureK': return value - 273.15;
    case 'tirePressurePa': return value / 1000;
    default: return value;
  }
}
export function fieldUnavailable(fields: ConfigurationFields, key: Field, model: Model, power: Powertrain): string {
  if (model === 'dynamic') return '动态模型从完整文件读取；演示字段不覆盖文件。';
  const spec = fields[key];
  if ((spec.extendedOnly && model !== 'extended') || !spec.powertrains.includes(power)) return spec.reason ?? '当前模型不支持此字段。';
  return '';
}

export type ImportedConfiguration = {
  readonly name: string; readonly rawSha256: string; readonly chunks: readonly string[]; readonly configuration: JsonObject;
};
/** Keep exact complete UTF-8 bytes: no JSON reserialization before native admission. */
export async function importConfiguration(name: string, bytes: Uint8Array): Promise<ImportedConfiguration> {
  if (bytes.length === 0 || bytes.length > 65536) throw new ConfigurationError('ResourceExceeded', 'dynamic', '请选择不超过 64 KiB 的完整 JSON 文件。');
  let configuration: JsonObject;
  try { configuration = object(JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(bytes))); }
  catch (error) { if (error instanceof Error) throw new ConfigurationError('InvalidJson', 'dynamic', '文件必须是完整 UTF-8 JSON 对象：'+error.message); throw error; }
  if (configuration.schema !== 'vehicle-dynamic-fuel-config-1' && configuration.schema !== 'vehicle-dynamic-fuel-config-2')
    throw new ConfigurationError('UnknownSchema', 'dynamic', '仅接受完整动态配置 schema 1 / 2。');
  const encoded = btoa(Array.from(bytes, b => String.fromCharCode(b)).join(''));
  const chunks = encoded.match(/.{1,4096}/g);
  if (!chunks) throw new ConfigurationError('InvalidJson', 'dynamic', '动态文件为空。');
  return {name, rawSha256:await sha256(bytes), chunks, configuration};
}

/** Mutable draft only. All serialized values are SI; selection records user intent independently. */
export class ConfigurationDraftState {
  model: Model = 'extended'; powertrain: Powertrain = 'combustion'; scenario: Scenario = 'custom'; road: Road;
  roadSelection: Selection = 'default'; pair: 'single' | 'same' | 'experiment' = 'single';
  pairA = '.65'; pairB = '.65'; reference = '用户演示输入；assumed，未标定，非厂家数据';
  imported: ImportedConfiguration | null = null;
  readonly fields: ConfigurationFields;
  private readonly initialRoad: Road;
  readonly values: Record<NumericField, {value: number; selection: Selection}>;
  constructor(fields: ConfigurationFields) {
    this.fields=fields;
    const road=fields.road.default;
    if(typeof road==='number')throw new ConfigurationError('UnknownSchema','road','路面默认值必须是已发布的路面类型。');
    this.road=this.initialRoad=road;
    this.values = numericRecord(k=>({value:finite(fields[k].default,k),selection:'default'}));
  }
  edit(key: NumericField, raw: string): void {
    const value = raw.trim() === '' ? NaN : Number(raw);
    this.values[key] = {value:fromDisplay(key,value),selection:'explicit'};
    if (key === 'ambientTemperatureK') this.values.roadTemperatureK = {...this.values[key]};
    this.scenario = 'custom';
  }
  preset(preset: Preset): void {
    const reason = scenarioUnavailable(this.model,preset);
    if (reason) throw new ConfigurationError('UnsupportedCombination','scenario',reason);
    const effects = scenarioEffects(preset);
    for (const key of ['throttle','brake','initialSpeedMps','steerAngleRad','crossWindMps'] as const)
      this.values[key] = {value:effects[key],selection:'explicit'};
    this.scenario = preset;
  }
  reset(): void {
    for (const key of NUMERIC_FIELDS) this.values[key] = {value:finite(this.fields[key].default,key),selection:'default'};
    this.road=this.initialRoad; this.roadSelection='default'; this.scenario='custom'; this.pair='single'; this.imported=null;
    this.pairA='.65'; this.pairB='.65'; this.reference='用户演示输入；assumed，未标定，非厂家数据';
  }
  draft(templateId: string, key: string): ConfigurationDraft {
    opaque(templateId); opaque(key);
    if (!this.reference.trim()) throw new ConfigurationError('MissingValue','source','请填写输入来源说明。');
    const sources: readonly Source[] = [{sourceId:'configuration-input',provenance:'assumed',reference:this.reference,sha256:this.model==='dynamic'?this.imported?.rawSha256??null:null}];
    const base = {apiVersion:'workbench-api-v1',kind:'configuration',requestId:key,idempotencyKey:key,templateId,
      model:this.model,powertrain:this.powertrain,scenario:this.scenario,mappedAero:false,sources,units:'SI',coordinates:'RH_X_FORWARD_Y_LEFT_Z_UP'} as const;
    if (this.model === 'dynamic') {
      if (this.values.roadGrade.value !== 0) throw new ConfigurationError('UnsupportedCombination','roadGrade','动态模型不支持非零坡度；请切回扩展或旧版模型将坡度设为零，再选择动态模型。');
      if (this.powertrain !== 'combustion') throw new ConfigurationError('UnsupportedCombination','powertrain','动态燃油模型仅支持燃油动力。');
      if (!this.imported) throw new ConfigurationError('MissingValue','dynamic','请导入完整动态配置文件。');
      if (this.pair !== 'single') throw new ConfigurationError('UnsupportedCombination','pair','动态模型不支持此处的演示 A/B 配置。');
      return {...base,scenario:'custom',parameters:null,paired:null,dynamicConfigBase64:this.imported.chunks};
    }
    if (this.scenario !== 'custom' && scenarioUnavailable(this.model,this.scenario))
      throw new ConfigurationError('UnsupportedCombination','scenario',scenarioUnavailable(this.model,this.scenario));
    const input = (field: Field, value: number | Road, selection: Selection): Input | null => {
      if (fieldUnavailable(this.fields,field,this.model,this.powertrain)) return null;
      const spec = this.fields[field];
      if (typeof value === 'number') {
        finite(value,field);
        if (spec.minimum === null || spec.maximum === null || value < spec.minimum || value > spec.maximum)
          throw new ConfigurationError('OutOfRange',field,`${LABELS[field === 'road' ? 'massKg' : field]}超出范围 ${spec.minimum}–${spec.maximum} ${spec.unit}。`);
      }
      return {value,unit:spec.unit,sourceId:'configuration-input',selection};
    };
    const parameters = {...numericRecord(k=>input(k,this.values[k].value,this.values[k].selection)),road:input('road',this.road,this.roadSelection)};
    if (this.values.roadGrade.value !== 0 && (this.model === 'extended' && (this.values.steerAngleRad.value !== 0 || this.values.crossWindMps.value !== 0)))
      throw new ConfigurationError('UnsupportedCombination','roadGrade','非零恒坡仅支持直线：请将转角与侧风设为零。');
    let paired: ConfigurationDraft['paired'] = null;
    if (this.pair !== 'single') {
      const a = this.pair === 'same' ? this.values.dragAreaM2.value : this.pairA.trim()===''?NaN:Number(this.pairA);
      const b = this.pair === 'same' ? this.values.dragAreaM2.value : this.pairB.trim()===''?NaN:Number(this.pairB);
      const quantity = (value:number):Input => {
        finite(value,'pair'); const spec=this.fields.dragAreaM2;
        if (spec.minimum===null||spec.maximum===null||value<spec.minimum||value>spec.maximum) throw new ConfigurationError('OutOfRange','pair','A/B 阻力面积超出原生有效域。');
        return {value,unit:'m^2',sourceId:'configuration-input',selection:'explicit'};
      };
      paired={dragAreaAM2:quantity(a),dragAreaBM2:quantity(b)};
    }
    return {...base,parameters,paired,dynamicConfigBase64:null};
  }
}

function equivalent(a: unknown, b: unknown): boolean {
  if (typeof a === 'number' && typeof b === 'number') return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=1e-12*Math.max(1,Math.abs(a));
  if (Array.isArray(a)&&Array.isArray(b)) return a.length===b.length&&a.every((v,i)=>equivalent(v,b[i]));
  if (a!==null&&b!==null&&typeof a==='object'&&typeof b==='object') {
    const left=object(a),right=object(b),keys=Object.keys(left);
    return keys.length===Object.keys(right).length&&keys.every(k=>equivalent(left[k],right[k]));
  }
  return a===b;
}
/** frozenOptions omits zero grade (manifest.cpp); require the native sample rather than assuming zero. */
function nativeGradeSample(admission:ConfigurationAdmission,index:number):number {
  const side=object(list(admission.initialSample.sides)[index]);
  if(side.id!==(index===0?'A':'B'))throw new ConfigurationError('HashMismatch','roadGrade','原生坡度样本侧标识不一致。');
  return finite(object(side.motion).roadGrade,'roadGrade');
}
export async function verifyConfiguration(draft: ConfigurationDraft, admission: ConfigurationAdmission, fields: ConfigurationFields): Promise<void> {
  if (!equivalent(draft,admission.inputs) || admission.nativeReadback.model!==draft.model)
    throw new ConfigurationError('HashMismatch','','原生准入与本次草稿不一致。');
  const readback=admission.nativeReadback;
  if (draft.model==='dynamic') {
    const dynamic=readback.dynamic;
    if (!dynamic||dynamic.rawSha256!==draft.sources[0]?.sha256||await sha256(new TextEncoder().encode(dynamic.canonicalJson))!==dynamic.canonicalSha256)
      throw new ConfigurationError('HashMismatch','dynamic','动态原始字节或原生规范配置哈希不一致。');
    const imported=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob((draft.dynamicConfigBase64??[]).join('')),c=>c.charCodeAt(0))));
    if (!equivalent(imported,dynamic.configuration)||!equivalent(JSON.parse(dynamic.canonicalJson),dynamic.configuration))
      throw new ConfigurationError('HashMismatch','dynamic','完整导入字段与原生实际消费字段不一致。');
    return;
  }
  if (readback.dynamic!==null || readback.sides.length!==(draft.paired?2:1)) throw new ConfigurationError('HashMismatch','','原生模型或 A/B 数量不一致。');
  for (const [index,side] of readback.sides.entries()) {
    if (side.id!==(index===0?'A':'B')||side.options['--powertrain']!==draft.powertrain) throw new ConfigurationError('HashMismatch','powertrain','原生动力或侧标识不一致。');
    for (const field of [...NUMERIC_FIELDS,'road'] as const) {
      const input=draft.parameters?.[field]; if (!input) continue;
      const value=field==='dragAreaM2'&&draft.paired?(index===0?draft.paired.dragAreaAM2.value:draft.paired.dragAreaBM2.value):input.value;
      const native=side.options[fields[field].option];
      if(field==='roadGrade'&&native===undefined){
        if(!equivalent(nativeGradeSample(admission,index),value))throw new ConfigurationError('HashMismatch',field,'原生初始样本坡度与草稿不一致。');
        continue;
      }
      if (native===undefined||native.trim()===''||!equivalent(typeof value==='number'?Number(native):native,value))
        throw new ConfigurationError('HashMismatch',field,'原生实际消费值与草稿不一致：'+field);
    }
  }
}

function el<K extends keyof HTMLElementTagNameMap>(tag:K,content=''):HTMLElementTagNameMap[K] {
  const node=document.createElement(tag); node.textContent=content; return node;
}
/** Mount into an otherwise empty host. No persistence, polling, automatic POST or run/reset protocol. */
export class ConfigurationPanel {
  readonly element: HTMLFormElement;
  private readonly state: ConfigurationDraftState;
  private readonly abort=new AbortController();
  private readonly scenario:ScenarioPanel;
  private readonly controls=new Map<string,HTMLInputElement|HTMLSelectElement>();
  private readonly rows=new Map<NumericField,{readonly row:HTMLElement;readonly input:HTMLInputElement;readonly note:HTMLElement}>();
  private readonly status=el('output'); private readonly error=el('p'); private readonly readback=el('div');
  private readonly localError=el('span');
  private readonly imported=el('div'); private readonly source=el('input'); private readonly search=el('input');
  private readonly submitButton=el('button','核验并冻结配置'); private readonly restoreButton=el('button','恢复已核验草稿');
  private availability:ConfigurationAvailability={kind:'editable'};
  private pending:AbortController|null=null; private disposed=false; private revision=0;
  private admitted:ConfigurationAdmission|null=null; private acceptedState:ConfigurationDraftState|null=null;
  private acceptedTemplate=''; private admittedRevision=-1;
  private readonly options: {
    readonly fields:ConfigurationFields; readonly templates:readonly {readonly id:string;readonly label:string}[];
    readonly transport:ConfigurationTransport; readonly onAdmission:(admission:ConfigurationAdmission)=>void;
    readonly onDraftChange?:()=>void; readonly idPrefix?:string;
  };
  constructor(host:HTMLElement,options:ConfigurationPanel['options']) {
    this.options=options;
    this.state=new ConfigurationDraftState(options.fields);
    const prefix=options.idPrefix??'configuration'; this.element=el('form'); this.element.noValidate=true;
    this.element.className='configuration-panel'; this.element.setAttribute('aria-label','新实验配置');
    this.element.append(el('h2','新实验配置'),el('p','输入在本地保留为草稿。核验使用真实原生进程；核验完成后由运行控件显式运行。科学状态：未验证。'));
    const label=(name:string,control:HTMLInputElement|HTMLSelectElement,key:string,parent:HTMLElement)=>{
      control.id=prefix+'-'+key;control.dataset.field=key;this.controls.set(key,control);
      const l=el('label',name);l.htmlFor=control.id;const row=el('p');row.append(l,control);parent.append(row);
    };
    const select=(name:string,key:string,choices:readonly {readonly id:string;readonly label:string}[],change:(value:string)=>void)=>{
      const control=el('select'); for(const c of choices)control.add(new Option(c.label,c.id));
      label(name,control,key,this.element);control.addEventListener('change',()=>{if(this.locked())return;change(control.value);this.changed();this.paint();},{signal:this.abort.signal});return control;
    };
    select('原生注册模板','template',options.templates,()=>{});
    const model=select('求解模型','model',[{id:'extended',label:'扩展：滑移 / 热反馈 / 换挡'},{id:'legacy',label:'旧版：固定挡 / 无热状态'},{id:'dynamic',label:'动态燃油：完整文件'}],value=>{
      if(value==='extended'||value==='legacy'||value==='dynamic')this.state.model=value;
    });model.value='extended';
    select('动力类型','powertrain',[{id:'combustion',label:'燃油 · 假设直六 / 增压'},{id:'electric',label:'电动 · 假设扭矩 / 功率'}],value=>{
      if(value==='electric'||value==='combustion')this.state.powertrain=value;
    });
    this.scenario=new ScenarioPanel(this.element,{preset:p=>{if(this.locked())return;this.state.preset(p);this.changed();this.paint(true);},
      custom:()=>{if(this.locked())return;this.state.scenario='custom';this.changed();this.paint();},
      road:r=>{if(this.locked())return;this.state.road=r;this.state.roadSelection='explicit';this.changed();this.paint();}},prefix);
    for(const control of Array.from(this.scenario.element.querySelectorAll('select')))if(control.dataset.field)this.controls.set(control.dataset.field,control);
    this.search.type='search';this.search.placeholder='搜索参数 / 单位';label('筛选参数',this.search,'search',this.element);
    this.search.addEventListener('input',()=>this.filter(),{signal:this.abort.signal});
    const groups=new Map<string,HTMLElement>();
    for(const name of ['实验','环境','热 / 载荷']){const details=el('details');details.open=true;details.className='field-group';details.append(el('summary',name));this.element.append(details);groups.set(name,details);}
    const environment:readonly NumericField[]=['windMps','roadGrade','crossWindMps','ambientTemperatureK','roadTemperatureK','altitudeM','tirePressurePa'];
    const thermal:readonly NumericField[]=['payloadKg','accessoryPowerW','initialEngineTemperatureK','initialTireTemperatureK'];
    for(const key of NUMERIC_FIELDS){
      const spec=options.fields[key],row=el('div'),input=el('input');input.type='number';input.step='any';input.inputMode='decimal';
      input.min=String(toDisplay(key,finite(spec.minimum,key)));input.max=String(toDisplay(key,finite(spec.maximum,key)));
      label(LABELS[key]+' ('+displayUnit(key,spec)+')',input,key,row);
      const note=el('p');note.id=prefix+'-'+key+'-note';input.setAttribute('aria-describedby',note.id);row.append(note);
      this.rows.set(key,{row,input,note});groups.get(environment.includes(key)?'环境':thermal.includes(key)?'热 / 载荷':'实验')?.append(row);
      input.addEventListener('input',()=>{if(this.locked()||input.disabled)return;this.state.edit(key,input.value);this.changed();this.paint();},{signal:this.abort.signal});
    }
    select('对照方式','pair',[{id:'single',label:'单车'},{id:'same',label:'同物理 A/B · 仅颜色展示不同'},{id:'experiment',label:'显式参数实验 · A/B 阻力面积不同'}],value=>{
      if(value==='single'||value==='same'||value==='experiment')this.state.pair=value;
    });
    for(const [key,name]of [['pairA','A 阻力面积 (m²)'],['pairB','B 阻力面积 (m²)']]as const){const input=el('input');input.type='number';input.step='any';input.value='.65';label(name,input,key,this.element);
      input.addEventListener('input',()=>{if(this.locked())return;this.state[key]=input.value;this.changed();},{signal:this.abort.signal});}
    const file=el('input');file.type='file';file.accept='.json,application/json';label('完整动态配置（schema 1 / 2）',file,'dynamic',this.element);
    file.addEventListener('change',()=>{const selected=file.files?.[0];if(selected&&!this.locked())void this.loadFile(selected);},{signal:this.abort.signal});
    this.element.append(this.imported);
    this.source.type='text';this.source.value=this.state.reference;label('输入来源说明 · assumed（假设）',this.source,'source',this.element);
    this.source.addEventListener('input',()=>{if(this.locked())return;this.state.reference=this.source.value;this.changed();},{signal:this.abort.signal});
    this.element.append(el('p','演示：未标定的假设参数。动态文件保留每项来源元数据；实际有效域由原生解析器核验。热状态、换挡、增压与固定齿比仅按原生消费结果显示。风速、车速和 RPM 是独立物理量。六分量 CFD 映射尚未准入。'));
    this.error.id=prefix+'-error';this.error.setAttribute('role','alert');this.error.tabIndex=-1;
    this.localError.id=prefix+'-field-error';
    this.status.setAttribute('role','status');this.status.setAttribute('aria-live','polite');
    const actions=el('div');actions.className='actions';this.submitButton.type='submit';this.submitButton.className='primary';this.submitButton.dataset.action='admit';
    this.restoreButton.type='button';this.restoreButton.dataset.action='restore';actions.append(this.submitButton,this.restoreButton);
    this.restoreButton.addEventListener('click',()=>this.restore(),{signal:this.abort.signal});
    this.element.append(this.error,this.status,actions,this.readback);host.replaceChildren(this.element);
    this.element.addEventListener('submit',event=>{event.preventDefault();void this.submit();},{signal:this.abort.signal});
    this.element.addEventListener('keydown',event=>{if(event.ctrlKey&&!event.altKey&&event.key.toLowerCase()==='f'&&!this.search.disabled){event.preventDefault();this.search.focus();this.search.select();}},{signal:this.abort.signal});
    this.paint(true);
  }
  get admission():ConfigurationAdmission|null{return this.admitted;}
  get draftIsAdmitted():boolean{return this.admitted!==null&&this.admittedRevision===this.revision;}
  get draftState():{readonly model:Model;readonly powertrain:Powertrain;readonly importedSha256:string|null;
    readonly values:Readonly<Record<NumericField,{readonly value:number;readonly selection:Selection}>>}{
    return Object.freeze({model:this.state.model,powertrain:this.state.powertrain,importedSha256:this.state.imported?.rawSha256??null,
      values:Object.freeze(numericRecord(key=>Object.freeze({...this.state.values[key]})))});
  }
  private locked():string{return this.disposed?'配置面板已关闭。':this.pending?'原生核验中；请等待结果。':this.availability.kind==='editable'?'':this.availability.reason;}
  setAvailability(value:ConfigurationAvailability):void {this.availability=value;this.paint(true);}
  private changed(accepted=false):void {++this.revision;if(accepted)this.admittedRevision=this.revision;this.error.textContent='';this.localError.remove();
    for(const control of this.controls.values()){control.removeAttribute('aria-invalid');control.removeAttribute('aria-errormessage');}
    this.status.textContent='草稿已修改；尚未获得本次原生核验。';this.options.onDraftChange?.();}
  private paint(values=false):void {
    const locked=this.locked();this.element.setAttribute('aria-busy',String(!!this.pending));
    for(const [key,control]of this.controls)control.disabled=!!locked||(key==='dynamic'&&this.state.model!=='dynamic')||((key==='pairA'||key==='pairB')&&this.state.pair!=='experiment');
    for(const [key,row]of this.rows){const reason=fieldUnavailable(this.options.fields,key,this.state.model,this.state.powertrain);
      row.input.disabled=!!locked||!!reason||key==='roadTemperatureK';
      if(values||key==='roadTemperatureK')row.input.value=Number.isFinite(this.state.values[key].value)?String(toDisplay(key,this.state.values[key].value)):'';
      row.note.textContent=(locked||reason||(key==='roadTemperatureK'?'派生：与环境温度相同。':'可编辑。'))+' '+
        (this.state.values[key].selection==='default'?'初始默认':'显式输入')+` · SI ${this.options.fields[key].unit} · assumed · ${this.options.fields[key].minimum}–${this.options.fields[key].maximum}`;
    }
    this.scenario.update(this.state.model,this.state.model==='dynamic'?'custom':this.state.scenario,this.state.road,locked);
    const power=this.controls.get('powertrain');
    if(power instanceof HTMLSelectElement)for(const option of Array.from(power.options)){
      option.disabled=this.state.model==='dynamic'&&option.value==='electric';option.title=option.disabled?'动态燃油模型仅支持燃油动力。':'';
    }
    this.submitButton.disabled=!!locked||this.options.templates.length===0;this.restoreButton.disabled=!!locked||this.acceptedState===null;
    this.status.dataset.state=this.pending?'pending':this.availability.kind!=='editable'?this.availability.kind:this.error.textContent?'rejected':this.draftIsAdmitted?'accepted':'draft';
    this.status.textContent=locked||(this.error.textContent?'配置核验未通过；草稿与上次已核验配置均保留。':
      this.draftIsAdmitted?'原生核验完成 · 配置已冻结 · 未创建运行 · 科学未验证。':'草稿尚未核验；核验不会创建运行。');
  }
  private filter():void {
    const query=this.search.value.trim().toLocaleLowerCase();
    for(const [key,row]of this.rows)row.row.hidden=!!query&&!`${LABELS[key]} ${key} ${displayUnit(key,this.options.fields[key])}`.toLocaleLowerCase().includes(query);
  }
  private fail(error:unknown):void {
    if(!(error instanceof Error))throw error;
    this.error.textContent=error instanceof ConfigurationError?error.code+': '+error.message:error.name+': '+error.message;
    const field=error instanceof ConfigurationError?error.field:'';
    const control=this.controls.get(this.state.model==='dynamic'&&field==='parameters'?'dynamic':field);
    if(control&&!control.disabled){this.search.value='';this.filter();for(const details of Array.from(this.element.querySelectorAll('details')))details.open=true;
      this.localError.textContent=this.error.textContent;control.parentElement?.append(this.localError);control.setAttribute('aria-invalid','true');control.setAttribute('aria-errormessage',this.localError.id);control.focus();}
    else this.error.focus();
    this.paint();
  }
  async loadFile(file:File):Promise<boolean> {
    if(this.locked())return false;
    this.state.imported=null;this.changed();this.renderImported();const revision=this.revision;
    try{const imported=await importConfiguration(file.name,new Uint8Array(await file.arrayBuffer()));
      if(this.disposed||revision!==this.revision||this.locked())return false;
      this.state.imported=imported;this.changed();this.renderImported();return true;
    }catch(error){if(!this.disposed&&revision===this.revision)this.fail(error);return false;}
  }
  private renderImported():void {
    this.imported.replaceChildren();const imported=this.state.imported;if(!imported)return;
    this.imported.append(el('p',`已导入 ${imported.name} · 原始 SHA256 ${imported.rawSha256} · ${text(imported.configuration.schema)}。完整字段及来源已保留；核验结果见下方原生消费配置。`));
    const details=el('details');details.append(el('summary','查看完整导入字段与来源'));const pre=el('pre',JSON.stringify(imported.configuration,null,2));details.append(pre);this.imported.append(details);
  }
  restore():void {
    if(this.locked()||!this.acceptedState)return;
    const saved=this.acceptedState;this.state.model=saved.model;this.state.powertrain=saved.powertrain;this.state.scenario=saved.scenario;this.state.road=saved.road;
    this.state.roadSelection=saved.roadSelection;this.state.pair=saved.pair;this.state.pairA=saved.pairA;this.state.pairB=saved.pairB;
    this.state.reference=saved.reference;this.state.imported=saved.imported;
    for(const key of NUMERIC_FIELDS)this.state.values[key]={...saved.values[key]};
    for(const key of ['model','powertrain','pair','pairA','pairB']as const){const c=this.controls.get(key);if(c)c.value=this.state[key];}
    const template=this.controls.get('template');if(template)template.value=this.acceptedTemplate;
    this.source.value=this.state.reference;this.changed(true);this.paint(true);this.renderImported();this.status.textContent='已恢复已核验草稿；未创建运行。';
  }
  async submit():Promise<boolean> {
    const locked=this.locked();if(locked){this.fail(new ConfigurationError('InvalidTransition','',locked));return false;}
    let draft:ConfigurationDraft;
    try{draft=this.state.draft(this.controls.get('template')?.value??'',crypto.randomUUID());}
    catch(error){this.fail(error);return false;}
    const pending=new AbortController();this.pending=pending;const revision=this.revision;this.error.textContent='';
    for(const control of this.controls.values())control.removeAttribute('aria-invalid');this.paint();
    try{
      const posted=await this.options.transport.submit(draft,pending.signal);
      const admitted=await this.options.transport.read(posted.configId,pending.signal);
      if(!equivalent(posted,admitted))throw new ConfigurationError('HashMismatch','','不可变配置读回与准入回执不一致。');
      await verifyConfiguration(draft,admitted,this.options.fields);
      if(this.disposed||revision!==this.revision||this.pending!==pending)return false;
      this.admitted=admitted;this.admittedRevision=this.revision;this.acceptedTemplate=draft.templateId;
      this.acceptedState=this.cloneState();this.renderReadback(admitted);this.options.onAdmission(admitted);
      this.status.textContent='原生核验完成 · 配置已冻结 · 未创建运行 · 科学未验证。';return true;
    }catch(error){if(!this.disposed){this.pending=null;this.paint();this.fail(error);}return false;}
    finally{if(this.pending===pending)this.pending=null;if(!this.disposed)this.paint();}
  }
  private cloneState():ConfigurationDraftState {
    const copy=new ConfigurationDraftState(this.options.fields);
    copy.model=this.state.model;copy.powertrain=this.state.powertrain;copy.scenario=this.state.scenario;copy.road=this.state.road;
    copy.roadSelection=this.state.roadSelection;copy.pair=this.state.pair;copy.pairA=this.state.pairA;copy.pairB=this.state.pairB;
    copy.reference=this.state.reference;copy.imported=this.state.imported;
    for(const key of NUMERIC_FIELDS)copy.values[key]={...this.state.values[key]};return copy;
  }
  private renderReadback(admission:ConfigurationAdmission):void {
    this.readback.replaceChildren(el('h3','原生实际消费配置'),el('p',`${admission.configId} · SHA256 ${admission.nativeReadbackSha256} · 工作进程已清理；配置核验不创建作业。`));
    const table=el('table'),head=el('tr');for(const name of ['字段 / 侧','草稿 SI','原生消费值','状态 / 来源'])head.append(el('th',name));table.append(head);
    for(const side of admission.nativeReadback.sides)for(const [option,value]of Object.entries(side.options)){
      const key=([...NUMERIC_FIELDS,'road']as const).find(k=>this.options.fields[k].option===option),row=el('tr');
      const input=key?object(admission.inputs.parameters)[key]:null;
      const quantity=input===null||input===undefined?null:object(input);
      for(const content of [`${side.id} ${key?key:option}`,quantity?String(quantity.value):'—',value,quantity?`${text(quantity.selection)} · assumed`:'原生固定 / 派生 · 只读'])row.append(el('td',content));table.append(row);
    }
    admission.nativeReadback.sides.forEach((side,index)=>{if(side.options['--road-grade']!==undefined)return;
      const row=el('tr');const quantity=object(object(admission.inputs.parameters).roadGrade);
      for(const content of [`${side.id} roadGrade`,String(quantity.value),String(nativeGradeSample(admission,index)),`${text(quantity.selection)} · assumed · 原生初始样本（零坡选项省略）`])row.append(el('td',content));table.append(row);});
    if(admission.nativeReadback.sides.length){const wrap=el('div');wrap.className='table-wrap';wrap.append(table);this.readback.append(wrap);}
    const dynamic=admission.nativeReadback.dynamic;
    if(dynamic){this.readback.append(el('p',`原始 SHA256 ${dynamic.rawSha256} · 原生规范 SHA256 ${dynamic.canonicalSha256} · 全部导入字段已比较。`));
      const details=el('details');details.open=true;details.append(el('summary','原生完整规范配置与来源'),el('pre',dynamic.canonicalJson));this.readback.append(details);}
  }
  dispose():void {if(this.disposed)return;this.disposed=true;++this.revision;this.pending?.abort();this.abort.abort();this.scenario.dispose();this.element.remove();}
}
