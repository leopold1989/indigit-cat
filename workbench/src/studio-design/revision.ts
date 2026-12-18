/**
 * Serializable, replayable design revision log.
 *
 * Manual edits and agent suggestions both enter through preview and apply.
 * Length is stored in metres and angle in radians. Display scale helpers do not write the document.
 * Camera and hover sit on the view and are excluded from content identity.
 * scientificStatus remains unvalidated. This module does not name a vehicle feature.
 */

export const DESIGN_SCHEMA = 'studio-design-revision-1' as const;
export const DESIGN_FRAME = 'RH_X_FORWARD_Y_LEFT_Z_UP' as const;
export const SCIENTIFIC_STATUS = 'unvalidated' as const;
export const EDIT_ORIGINS = ['baseline', 'manual', 'agent'] as const;
export const PROVENANCE_LEVELS = ['official_spec', 'measured', 'calibrated', 'estimated', 'assumed'] as const;
export const PARAMETER_UNITS = ['m', 'rad'] as const;

export type DesignRejectCode =
  | 'stale-revision'
  | 'unknown-schema'
  | 'lock-conflict'
  | 'lock-required'
  | 'illegal-field'
  | 'out-of-range'
  | 'not-finite'
  | 'unit-mismatch'
  | 'incomplete'
  | 'identity-mismatch'
  | 'undo-empty'
  | 'redo-empty'
  | 'unknown-revision';

export class DesignInputError extends Error {
  readonly code: DesignRejectCode;
  constructor(code: DesignRejectCode, message: string) {
    super(message);
    this.name = 'DesignInputError';
    this.code = code;
  }
}

export type ParameterUnit = (typeof PARAMETER_UNITS)[number];
export type ParameterConstraint = {
  readonly unit: ParameterUnit;
  readonly min: number;
  readonly max: number;
  readonly explanation: string;
};
export type FeatureDefinition = {
  readonly id: string;
  readonly parameters: Readonly<Record<string, ParameterConstraint>>;
};
export type DesignParameter = {readonly value: number; readonly unit: ParameterUnit};
export type EditSource = {
  readonly origin: string;
  readonly provenance: string;
  readonly actorId: string;
  readonly note: string;
};
export type DesignFeature = {
  readonly featureId: string;
  readonly partId: string;
  readonly definitionId: string;
  readonly parameters: Readonly<Record<string, DesignParameter>>;
};
export type DesignRevision = {
  readonly revisionId: string;
  readonly parentRevisionId: string | null;
  readonly label: string;
  readonly features: readonly DesignFeature[];
  readonly source: EditSource;
  readonly contentIdentity: string;
};
export type DesignLock = {readonly holderId: string; readonly revisionId: string; readonly token: string};
export type DesignCamera = {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly targetX: number;
  readonly targetY: number;
  readonly targetZ: number;
};
export type DesignView = {readonly camera: DesignCamera | null; readonly hoverFeatureId: string | null};
export type GeometryCitation = {readonly resultId: string; readonly contentIdentity: string};
export type DesignDocument = {
  readonly schema: typeof DESIGN_SCHEMA;
  readonly frame: typeof DESIGN_FRAME;
  readonly scientificStatus: typeof SCIENTIFIC_STATUS;
  readonly originalId: string;
  readonly baselineRevisionId: string;
  readonly definitions: readonly FeatureDefinition[];
  readonly revisions: readonly DesignRevision[];
  readonly headRevisionId: string;
  readonly redo: readonly string[];
  readonly lock: DesignLock | null;
  readonly view: DesignView;
  readonly citations: readonly GeometryCitation[];
};
export type FeatureDraft = {
  readonly featureId: string;
  readonly partId: string;
  readonly definitionId: string;
  readonly parameters: Readonly<Record<string, {readonly value: number; readonly unit: string}>>;
};
export type BaselineInput = {
  readonly originalId: string;
  readonly label: string;
  readonly definitions: readonly FeatureDefinition[];
  readonly features: readonly FeatureDraft[];
  readonly source: EditSource;
};
export type ParameterEdit = {
  readonly featureId: string;
  readonly parameter: string;
  readonly value: number;
  readonly unit: string;
};
export type Proposal = {
  readonly baseRevisionId: string;
  readonly holderId: string;
  readonly lockToken: string;
  readonly label: string;
  readonly source: EditSource;
  readonly edits: readonly ParameterEdit[];
};
export type LockAuth = {readonly holderId: string; readonly lockToken: string};
export type ReplayStep =
  | {readonly op: 'baseline'; readonly input: BaselineInput}
  | {readonly op: 'lock'; readonly holderId: string; readonly token: string}
  | {readonly op: 'unlock'; readonly token: string}
  | {readonly op: 'apply'; readonly baseLabel: string; readonly holderId: string; readonly lockToken: string; readonly label: string; readonly source: EditSource; readonly edits: readonly ParameterEdit[]}
  | {readonly op: 'undo'; readonly holderId: string; readonly lockToken: string}
  | {readonly op: 'redo'; readonly holderId: string; readonly lockToken: string}
  | {readonly op: 'select'; readonly label: string; readonly holderId: string; readonly lockToken: string}
  | {readonly op: 'view'; readonly view: DesignView}
  | {readonly op: 'cite'; readonly resultId: string};

const EMPTY_VIEW: DesignView = {camera: null, hoverFeatureId: null};
const ID_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;
const PARAM_TEXT = /^[A-Za-z][A-Za-z0-9]{0,31}$/;
const HEX_64 = /^[0-9a-f]{64}$/;

function fail(code: DesignRejectCode, message: string): never {
  throw new DesignInputError(code, message);
}

function canonical(value: unknown): string {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return JSON.stringify(value);
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) fail('not-finite', '非有限数值不能进入设计记录。未应用任何字段。');
    return JSON.stringify(value === 0 ? 0 : value);
  }
  if (Array.isArray(value)) return `[${value.map(item => canonical(item)).join(',')}]`;
  if (typeof value === 'object') {
    const entries = Object.keys(value).sort();
    return `{${entries.map(key => `${JSON.stringify(key)}:${canonical((value as Record<string, unknown>)[key])}`).join(',')}}`;
  }
  fail('incomplete', '设计记录含有不能编码的值。未应用任何字段。');
}

const SHA_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

function rotr(value: number, bits: number): number {
  return (value >>> bits) | (value << (32 - bits));
}

function sha256Hex(text: string): string {
  const bytes = new TextEncoder().encode(text);
  const zeros = (64 - ((bytes.length + 9) % 64)) % 64;
  const total = bytes.length + 1 + zeros + 8;
  const padded = new Uint8Array(total);
  padded.set(bytes);
  padded[bytes.length] = 0x80;
  const view = new DataView(padded.buffer);
  const bits = bytes.length * 8;
  view.setUint32(total - 8, Math.floor(bits / 0x100000000));
  view.setUint32(total - 4, bits >>> 0);
  const hash = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ]);
  const words = new Uint32Array(64);
  for (let offset = 0; offset < total; offset += 64) {
    for (let i = 0; i < 16; i += 1) words[i] = view.getUint32(offset + i * 4);
    for (let i = 16; i < 64; i += 1) {
      const s0 = rotr(words[i - 15] ?? 0, 7) ^ rotr(words[i - 15] ?? 0, 18) ^ ((words[i - 15] ?? 0) >>> 3);
      const s1 = rotr(words[i - 2] ?? 0, 17) ^ rotr(words[i - 2] ?? 0, 19) ^ ((words[i - 2] ?? 0) >>> 10);
      words[i] = ((words[i - 16] ?? 0) + s0 + (words[i - 7] ?? 0) + s1) >>> 0;
    }
    let a = hash[0] ?? 0;
    let b = hash[1] ?? 0;
    let c = hash[2] ?? 0;
    let d = hash[3] ?? 0;
    let e = hash[4] ?? 0;
    let f = hash[5] ?? 0;
    let g = hash[6] ?? 0;
    let h = hash[7] ?? 0;
    for (let i = 0; i < 64; i += 1) {
      const sum1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const choose = (e & f) ^ (~e & g);
      const temp1 = (h + sum1 + choose + (SHA_K[i] ?? 0) + (words[i] ?? 0)) >>> 0;
      const sum0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const majority = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (sum0 + majority) >>> 0;
      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }
    hash[0] = ((hash[0] ?? 0) + a) >>> 0;
    hash[1] = ((hash[1] ?? 0) + b) >>> 0;
    hash[2] = ((hash[2] ?? 0) + c) >>> 0;
    hash[3] = ((hash[3] ?? 0) + d) >>> 0;
    hash[4] = ((hash[4] ?? 0) + e) >>> 0;
    hash[5] = ((hash[5] ?? 0) + f) >>> 0;
    hash[6] = ((hash[6] ?? 0) + g) >>> 0;
    hash[7] = ((hash[7] ?? 0) + h) >>> 0;
  }
  return [...hash].map(part => part.toString(16).padStart(8, '0')).join('');
}

if (sha256Hex('') !== 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
  || sha256Hex('abc') !== 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad') {
  throw new Error('SHA-256 self-check failed');
}

function freezeDeep<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const child of Object.values(value)) freezeDeep(child);
  return Object.freeze(value);
}

function asRecord(value: unknown, code: DesignRejectCode, message: string): Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) fail(code, message);
  return value as Record<string, unknown>;
}

function exactRecord(value: unknown, keys: readonly string[], label: string): Record<string, unknown> {
  const record = asRecord(value, 'incomplete', `${label}不完整。未应用任何字段。`);
  const present = new Set(Object.keys(record));
  for (const key of keys) {
    if (!present.has(key)) fail('incomplete', `${label}缺少 ${key}。未应用任何字段。`);
  }
  for (const key of present) {
    if (!keys.includes(key)) fail('illegal-field', `${label}含有非法字段 ${key}。未应用任何字段。`);
  }
  return record;
}

function text(value: unknown, pattern: RegExp, code: DesignRejectCode, message: string): string {
  if (typeof value !== 'string' || !pattern.test(value)) fail(code, message);
  return value;
}

function noteText(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length > 500 || [...value].some(char => (char.codePointAt(0) ?? 0) < 0x20)) {
    fail('incomplete', `${label}的说明缺失或含有控制字符。未应用任何字段。`);
  }
  return value;
}

function finiteNumber(value: unknown, code: DesignRejectCode, message: string): number {
  if (typeof value !== 'number') fail('incomplete', message);
  if (!Number.isFinite(value)) fail(code, message);
  return value === 0 ? 0 : value;
}

function byText(left: string, right: string): number {
  if (left < right) return -1;
  if (left > right) return 1;
  return 0;
}

function definitionTable(definitions: readonly FeatureDefinition[]): Map<string, FeatureDefinition> {
  return new Map(definitions.map(definition => [definition.id, definition]));
}

function readConstraint(value: unknown, name: string): ParameterConstraint {
  const record = exactRecord(value, ['unit', 'min', 'max', 'explanation'], `参数 ${name} 的约束`);
  if (record.unit !== 'm' && record.unit !== 'rad') {
    fail('unit-mismatch', `参数 ${name} 的登记单位必须是 m 或 rad。显示单位不能写入约束。未创建记录。`);
  }
  const min = finiteNumber(record.min, 'not-finite', `参数 ${name} 的下界必须是有限数值。未创建记录。`);
  const max = finiteNumber(record.max, 'not-finite', `参数 ${name} 的上界必须是有限数值。未创建记录。`);
  if (min > max) fail('incomplete', `参数 ${name} 的范围下界大于上界。未创建记录。`);
  if (typeof record.explanation !== 'string' || record.explanation.trim().length === 0 || record.explanation.length > 1000
    || [...record.explanation].some(char => (char.codePointAt(0) ?? 0) < 0x20)) {
    fail('incomplete', `参数 ${name} 的范围缺少解释。未创建记录。`);
  }
  return {unit: record.unit, min, max, explanation: record.explanation};
}

function readDefinition(value: unknown): FeatureDefinition {
  const record = exactRecord(value, ['id', 'parameters'], '特征定义');
  const id = text(record.id, ID_TEXT, 'incomplete', '特征定义标识不完整。未创建记录。');
  const parameters = asRecord(record.parameters, 'incomplete', `特征定义 ${id} 缺少参数表。未创建记录。`);
  const names = Object.keys(parameters);
  if (names.length === 0) fail('incomplete', `特征定义 ${id} 没有参数。未创建记录。`);
  const stored: Record<string, ParameterConstraint> = {};
  for (const name of [...names].sort(byText)) {
    if (!PARAM_TEXT.test(name)) fail('illegal-field', `特征定义 ${id} 含有非法参数名 ${name}。未创建记录。`);
    stored[name] = readConstraint(parameters[name], name);
  }
  return {id, parameters: stored};
}

function readDefinitions(value: unknown): FeatureDefinition[] {
  if (!Array.isArray(value) || value.length === 0) fail('incomplete', '至少要登记一个特征定义。未创建记录。');
  const definitions = value.map(readDefinition).sort((left, right) => byText(left.id, right.id));
  const ids = new Set<string>();
  for (const definition of definitions) {
    if (ids.has(definition.id)) fail('illegal-field', `特征定义 ${definition.id} 重复登记。未创建记录。`);
    ids.add(definition.id);
  }
  return definitions;
}

function readSource(value: unknown, allowed: readonly string[]): EditSource {
  const record = exactRecord(value, ['origin', 'provenance', 'actorId', 'note'], '编辑来源');
  if (typeof record.origin !== 'string' || !allowed.includes(record.origin)) {
    fail('illegal-field', `编辑来源必须是 ${allowed.join('、')}。未应用任何字段。`);
  }
  if (typeof record.provenance !== 'string' || !(PROVENANCE_LEVELS as readonly string[]).includes(record.provenance)) {
    fail('illegal-field', '参数来源必须是 official_spec、measured、calibrated、estimated 或 assumed。未应用任何字段。');
  }
  return {
    origin: record.origin,
    provenance: record.provenance,
    actorId: text(record.actorId, ID_TEXT, 'incomplete', '编辑来源缺少操作者标识。未应用任何字段。'),
    note: noteText(record.note, '编辑来源'),
  };
}

function readParameter(value: unknown, constraint: ParameterConstraint, name: string): DesignParameter {
  const record = exactRecord(value, ['value', 'unit'], `参数 ${name}`);
  if (typeof record.unit !== 'string' || record.unit.length === 0) {
    fail('unit-mismatch', `参数 ${name} 缺少单位。长度只接受 m，角度只接受 rad。未应用任何字段。`);
  }
  if (record.unit !== constraint.unit) {
    fail('unit-mismatch', `参数 ${name} 的单位必须是 ${constraint.unit}。长度只接受 m，角度只接受 rad。未应用任何字段。`);
  }
  const number = finiteNumber(record.value, 'not-finite', `参数 ${name} 不是有限数值。未应用任何字段。`);
  if (number < constraint.min || number > constraint.max) {
    fail('out-of-range', `参数 ${name} 超出登记范围 [${constraint.min}, ${constraint.max}] ${constraint.unit}。${constraint.explanation} 未应用任何字段。`);
  }
  return {value: number, unit: constraint.unit};
}

function readFeature(value: unknown, definitions: readonly FeatureDefinition[]): DesignFeature {
  const record = exactRecord(value, ['featureId', 'partId', 'definitionId', 'parameters'], '特征');
  const featureId = text(record.featureId, ID_TEXT, 'incomplete', '特征标识不完整。未应用任何字段。');
  const partId = text(record.partId, ID_TEXT, 'incomplete', '部件标识不完整。未应用任何字段。');
  const definitionId = text(record.definitionId, ID_TEXT, 'incomplete', '特征定义标识不完整。未应用任何字段。');
  const definition = definitionTable(definitions).get(definitionId);
  if (!definition) fail('illegal-field', `特征 ${featureId} 使用了未登记的定义 ${definitionId}。未应用任何字段。`);
  const incoming = asRecord(record.parameters, 'incomplete', `特征 ${featureId} 的参数不完整。未应用任何字段。`);
  const expected = Object.keys(definition.parameters);
  const present = Object.keys(incoming);
  for (const name of expected) {
    if (!Object.hasOwn(incoming, name)) fail('incomplete', `特征 ${featureId} 缺少参数 ${name}。未应用任何字段。`);
  }
  for (const name of present) {
    if (!Object.hasOwn(definition.parameters, name)) fail('illegal-field', `字段 ${name} 不在特征定义 ${definitionId} 中。未应用任何字段。`);
  }
  const parameters: Record<string, DesignParameter> = {};
  for (const name of [...expected].sort(byText)) {
    const constraint = definition.parameters[name];
    if (!constraint) fail('incomplete', `特征定义 ${definitionId} 缺少参数 ${name}。未应用任何字段。`);
    parameters[name] = readParameter(incoming[name], constraint, name);
  }
  return {featureId, partId, definitionId, parameters};
}

function readFeatures(value: unknown, definitions: readonly FeatureDefinition[]): DesignFeature[] {
  if (!Array.isArray(value) || value.length === 0) fail('incomplete', '版本至少要有一个特征。未应用任何字段。');
  const features = value.map(item => readFeature(item, definitions)).sort((left, right) => byText(left.featureId, right.featureId));
  const ids = new Set<string>();
  for (const feature of features) {
    if (ids.has(feature.featureId)) fail('illegal-field', `特征标识 ${feature.featureId} 重复。未应用任何字段。`);
    ids.add(feature.featureId);
  }
  return features;
}

function geometryPayload(originalId: string, features: readonly DesignFeature[]): unknown {
  return {
    features: features.map(feature => ({
      definitionId: feature.definitionId,
      featureId: feature.featureId,
      parameters: feature.parameters,
      partId: feature.partId,
    })),
    frame: DESIGN_FRAME,
    originalId,
    schema: DESIGN_SCHEMA,
  };
}

function contentIdentity(originalId: string, features: readonly DesignFeature[]): string {
  return sha256Hex(canonical(geometryPayload(originalId, features)));
}

function revisionIdentity(originalId: string, parentRevisionId: string | null, label: string, source: EditSource, features: readonly DesignFeature[]): string {
  return sha256Hex(canonical({
    features: geometryPayload(originalId, features),
    frame: DESIGN_FRAME,
    label,
    originalId,
    parentRevisionId,
    schema: DESIGN_SCHEMA,
    source: {actorId: source.actorId, note: source.note, origin: source.origin, provenance: source.provenance},
  }));
}

function makeRevision(originalId: string, parentRevisionId: string | null, label: string, source: EditSource, features: readonly DesignFeature[]): DesignRevision {
  return {
    revisionId: revisionIdentity(originalId, parentRevisionId, label, source, features),
    parentRevisionId,
    label,
    features,
    source,
    contentIdentity: contentIdentity(originalId, features),
  };
}

function emptyDocumentShell(originalId: string, definitions: readonly FeatureDefinition[], revision: DesignRevision): DesignDocument {
  return freezeDeep({
    schema: DESIGN_SCHEMA,
    frame: DESIGN_FRAME,
    scientificStatus: SCIENTIFIC_STATUS,
    originalId,
    baselineRevisionId: revision.revisionId,
    definitions,
    revisions: [revision],
    headRevisionId: revision.revisionId,
    redo: [],
    lock: null,
    view: EMPTY_VIEW,
    citations: [],
  });
}

export function createBaseline(input: BaselineInput): DesignDocument {
  const record = exactRecord(input, ['originalId', 'label', 'definitions', 'features', 'source'], '初版');
  const originalId = text(record.originalId, ID_TEXT, 'incomplete', '原件标识不完整。未创建记录。');
  if (record.label !== 'baseline') fail('illegal-field', '初版标签必须是 baseline。未创建记录。');
  const definitions = readDefinitions(record.definitions);
  const source = readSource(record.source, ['baseline']);
  const features = readFeatures(record.features, definitions);
  return emptyDocumentShell(originalId, definitions, makeRevision(originalId, null, 'baseline', source, features));
}

function assertUsable(doc: DesignDocument): DesignRevision {
  if (!doc || doc.schema !== DESIGN_SCHEMA) fail('unknown-schema', `文档版本不是 ${DESIGN_SCHEMA}。未应用任何字段。`);
  if (doc.scientificStatus !== SCIENTIFIC_STATUS) fail('illegal-field', '科学状态只能是 unvalidated。未应用任何字段。');
  const head = doc.revisions.find(revision => revision.revisionId === doc.headRevisionId);
  if (!head) fail('unknown-revision', '当前版本不在记录中。未应用任何字段。');
  if (contentIdentity(doc.originalId, head.features) !== head.contentIdentity) {
    fail('identity-mismatch', '当前版本的内容身份与几何不一致。未应用任何字段。');
  }
  if (doc.lock && doc.lock.revisionId !== doc.headRevisionId) {
    fail('lock-conflict', '锁绑定的版本不是当前版本。未应用任何字段。');
  }
  return head;
}

export function headRevision(doc: DesignDocument): DesignRevision {
  return assertUsable(doc);
}

export function headContentIdentity(doc: DesignDocument): string {
  return headRevision(doc).contentIdentity;
}

export function revisionByLabel(doc: DesignDocument, label: string): DesignRevision {
  assertUsable(doc);
  const revision = doc.revisions.find(item => item.label === label);
  if (!revision) fail('unknown-revision', `没有标签为 ${label} 的版本。未应用任何字段。`);
  return revision;
}

export function parameterOf(revision: DesignRevision, featureId: string, name: string): DesignParameter {
  const feature = revision.features.find(item => item.featureId === featureId);
  if (!feature) fail('illegal-field', `特征 ${featureId} 不在该版本中。未应用任何字段。`);
  const parameter = feature.parameters[name];
  if (!parameter) fail('illegal-field', `字段 ${name} 不在特征 ${featureId} 中。未应用任何字段。`);
  return parameter;
}

function requireLock(doc: DesignDocument, holderId: string, token: string): DesignLock {
  if (!doc.lock) fail('lock-required', '应用、撤销、重做和切换版本需要当前版本的锁。未应用任何字段。');
  const holder = text(holderId, ID_TEXT, 'incomplete', '锁的持有者标识不完整。未应用任何字段。');
  const presented = text(token, ID_TEXT, 'incomplete', '锁令牌不完整。未应用任何字段。');
  if (doc.lock.holderId !== holder || doc.lock.token !== presented) {
    fail('lock-conflict', '锁由其他持有者占用，或令牌不一致。未应用任何字段。');
  }
  return doc.lock;
}

function retarget(doc: DesignDocument, headRevisionId: string, redo: readonly string[], lock: DesignLock): DesignDocument {
  return freezeDeep({...doc, headRevisionId, redo: [...redo], lock: {...lock, revisionId: headRevisionId}});
}

export function acquireLock(doc: DesignDocument, holderId: string, token: string): DesignDocument {
  assertUsable(doc);
  const holder = text(holderId, ID_TEXT, 'incomplete', '锁的持有者标识不完整。未改变版本。');
  const presented = text(token, ID_TEXT, 'incomplete', '锁令牌不完整。未改变版本。');
  if (doc.lock) {
    if (doc.lock.holderId === holder && doc.lock.token === presented) return doc;
    fail('lock-conflict', '锁由其他持有者占用，或令牌不一致。未改变版本。');
  }
  return freezeDeep({...doc, lock: {holderId: holder, revisionId: doc.headRevisionId, token: presented}});
}

export function releaseLock(doc: DesignDocument, token: string): DesignDocument {
  assertUsable(doc);
  if (!doc.lock) fail('lock-required', '当前没有锁可以释放。未改变版本。');
  const presented = text(token, ID_TEXT, 'incomplete', '锁令牌不完整。未改变版本。');
  if (doc.lock.token !== presented) fail('lock-conflict', '锁令牌不一致，不能释放。未改变版本。');
  return freezeDeep({...doc, lock: null});
}

function readEdits(value: unknown, features: readonly DesignFeature[], definitions: readonly FeatureDefinition[]): ParameterEdit[] {
  if (!Array.isArray(value) || value.length === 0) fail('incomplete', '编辑至少要包含一个字段。未应用任何字段。');
  const seen = new Set<string>();
  const edits: ParameterEdit[] = [];
  for (const item of value) {
    const record = exactRecord(item, ['featureId', 'parameter', 'value', 'unit'], '字段编辑');
    const featureId = text(record.featureId, ID_TEXT, 'incomplete', '字段编辑缺少特征标识。未应用任何字段。');
    const parameter = text(record.parameter, PARAM_TEXT, 'illegal-field', '字段编辑含有非法参数名。未应用任何字段。');
    const key = `${featureId}\0${parameter}`;
    if (seen.has(key)) fail('illegal-field', `字段 ${parameter} 在同一次编辑中重复。未应用任何字段。`);
    seen.add(key);
    const feature = features.find(candidate => candidate.featureId === featureId);
    if (!feature) fail('illegal-field', `特征 ${featureId} 不在当前版本中。未应用任何字段。`);
    const definition = definitionTable(definitions).get(feature.definitionId);
    if (!definition) fail('illegal-field', `特征 ${featureId} 的定义不在登记表中。未应用任何字段。`);
    const constraint = definition.parameters[parameter];
    if (!constraint) fail('illegal-field', `字段 ${parameter} 不在特征定义 ${feature.definitionId} 中。未应用任何字段。`);
    const checked = readParameter({value: record.value, unit: record.unit}, constraint, parameter);
    edits.push({featureId, parameter, value: checked.value, unit: checked.unit});
  }
  return edits;
}

function featuresAfterEdits(features: readonly DesignFeature[], edits: readonly ParameterEdit[]): DesignFeature[] {
  return features.map(feature => {
    const mine = edits.filter(edit => edit.featureId === feature.featureId);
    if (mine.length === 0) return feature;
    const parameters = {...feature.parameters};
    for (const edit of mine) parameters[edit.parameter] = {value: edit.value, unit: edit.unit as ParameterUnit};
    return {...feature, parameters};
  });
}

function draftRevision(doc: DesignDocument, proposal: Proposal): DesignRevision {
  const head = assertUsable(doc);
  const record = exactRecord(proposal, ['baseRevisionId', 'holderId', 'lockToken', 'label', 'source', 'edits'], '提案');
  requireLock(doc, String(record.holderId), String(record.lockToken));
  const baseRevisionId = text(record.baseRevisionId, HEX_64, 'incomplete', '提案缺少所基于的版本标识。未应用任何字段。');
  if (baseRevisionId !== doc.headRevisionId) {
    fail('stale-revision', `提案基于旧版本 ${baseRevisionId}，当前版本是 ${doc.headRevisionId}。未应用任何字段。`);
  }
  const label = text(record.label, /^[A-Za-z][A-Za-z0-9]{0,15}$/, 'illegal-field', '新版本标签必须是字母开头的短名称。未应用任何字段。');
  if (label === 'baseline' || doc.revisions.some(revision => revision.label === label)) {
    fail('illegal-field', `版本标签 ${label} 已存在或保留给初版。未应用任何字段。`);
  }
  const source = readSource(record.source, ['manual', 'agent']);
  const edits = readEdits(record.edits, head.features, doc.definitions);
  const features = readFeatures(featuresAfterEdits(head.features, edits), doc.definitions);
  return makeRevision(doc.originalId, head.revisionId, label, source, features);
}

export function preview(doc: DesignDocument, proposal: Proposal): DesignRevision {
  return freezeDeep(draftRevision(doc, proposal));
}

export function apply(doc: DesignDocument, proposal: Proposal): DesignDocument {
  const revision = draftRevision(doc, proposal);
  const lock = doc.lock;
  if (!lock) fail('lock-required', '应用编辑需要当前版本的锁。未应用任何字段。');
  return freezeDeep({
    ...doc,
    revisions: [...doc.revisions, revision],
    headRevisionId: revision.revisionId,
    redo: [],
    lock: {holderId: lock.holderId, revisionId: revision.revisionId, token: lock.token},
  });
}

export function undo(doc: DesignDocument, auth: LockAuth): DesignDocument {
  const head = assertUsable(doc);
  const lock = requireLock(doc, auth.holderId, auth.lockToken);
  if (head.parentRevisionId === null) fail('undo-empty', '初版不能再撤销。未改变版本。');
  if (!doc.revisions.some(revision => revision.revisionId === head.parentRevisionId)) {
    fail('unknown-revision', '父版本不在记录中。未改变版本。');
  }
  return retarget(doc, head.parentRevisionId, [head.revisionId, ...doc.redo], lock);
}

export function redo(doc: DesignDocument, auth: LockAuth): DesignDocument {
  assertUsable(doc);
  const lock = requireLock(doc, auth.holderId, auth.lockToken);
  const nextId = doc.redo[0];
  if (nextId === undefined) fail('redo-empty', '没有可重做的版本。未改变版本。');
  const next = doc.revisions.find(revision => revision.revisionId === nextId);
  if (!next || next.parentRevisionId !== doc.headRevisionId) {
    fail('unknown-revision', '重做目标不是当前版本的子版本。未改变版本。');
  }
  return retarget(doc, next.revisionId, doc.redo.slice(1), lock);
}

export function selectRevision(doc: DesignDocument, label: string, auth: LockAuth): DesignDocument {
  assertUsable(doc);
  const lock = requireLock(doc, auth.holderId, auth.lockToken);
  const revision = revisionByLabel(doc, label);
  if (revision.revisionId === doc.headRevisionId && doc.redo.length === 0) return doc;
  return retarget(doc, revision.revisionId, [], lock);
}

function readCamera(value: unknown): DesignCamera {
  const record = exactRecord(value, ['x', 'y', 'z', 'targetX', 'targetY', 'targetZ'], '相机');
  return {
    x: finiteNumber(record.x, 'not-finite', '相机坐标必须是有限数值。未改变版本。'),
    y: finiteNumber(record.y, 'not-finite', '相机坐标必须是有限数值。未改变版本。'),
    z: finiteNumber(record.z, 'not-finite', '相机坐标必须是有限数值。未改变版本。'),
    targetX: finiteNumber(record.targetX, 'not-finite', '相机目标必须是有限数值。未改变版本。'),
    targetY: finiteNumber(record.targetY, 'not-finite', '相机目标必须是有限数值。未改变版本。'),
    targetZ: finiteNumber(record.targetZ, 'not-finite', '相机目标必须是有限数值。未改变版本。'),
  };
}

export function setView(doc: DesignDocument, view: DesignView): DesignDocument {
  const head = assertUsable(doc);
  const record = exactRecord(view, ['camera', 'hoverFeatureId'], '视图');
  const camera = record.camera === null ? null : readCamera(record.camera);
  let hoverFeatureId: string | null = null;
  if (record.hoverFeatureId !== null) {
    hoverFeatureId = text(record.hoverFeatureId, ID_TEXT, 'illegal-field', '悬停目标不是有效的特征标识。未改变版本。');
    if (!head.features.some(feature => feature.featureId === hoverFeatureId)) {
      fail('illegal-field', '悬停目标不在当前版本的特征中。未改变版本。');
    }
  }
  const next: DesignView = {camera, hoverFeatureId};
  if (canonical(next) === canonical(doc.view)) return doc;
  return freezeDeep({...doc, view: next});
}

export function citeResult(doc: DesignDocument, resultId: string): DesignDocument {
  const head = assertUsable(doc);
  const id = text(resultId, ID_TEXT, 'incomplete', '结果标识不完整。未改变版本。');
  const next = {resultId: id, contentIdentity: head.contentIdentity};
  const existing = doc.citations.find(citation => citation.resultId === id);
  if (existing && existing.contentIdentity === next.contentIdentity) return doc;
  const citations = [...doc.citations.filter(citation => citation.resultId !== id), next]
    .sort((left, right) => byText(left.resultId, right.resultId));
  return freezeDeep({...doc, citations});
}

export function citationState(doc: DesignDocument, resultId: string): 'current' | 'stale' | 'missing' {
  const head = assertUsable(doc);
  const citation = doc.citations.find(item => item.resultId === resultId);
  if (!citation) return 'missing';
  return citation.contentIdentity === head.contentIdentity ? 'current' : 'stale';
}

export function saveDocument(doc: DesignDocument): string {
  assertUsable(doc);
  return canonical(doc);
}

function expectHex(value: unknown, label: string): string {
  if (typeof value !== 'string' || !HEX_64.test(value)) fail('incomplete', `${label}不是完整的内容标识。未打开记录。`);
  return value;
}

export function reopenDocument(json: string): DesignDocument {
  if (typeof json !== 'string' || json.length === 0) fail('incomplete', '记录是空的。未打开记录。');
  let parsed: unknown;
  try {
    parsed = JSON.parse(json);
  } catch {
    fail('incomplete', '记录不是 JSON。未打开记录。');
  }
  const record = asRecord(parsed, 'incomplete', '记录不完整。未打开记录。');
  if (record.schema !== DESIGN_SCHEMA) fail('unknown-schema', `文档版本不是 ${DESIGN_SCHEMA}。未打开记录。`);
  if (canonical(parsed) !== json) fail('incomplete', '记录不是规范 JSON。未打开记录。');
  if (record.frame !== DESIGN_FRAME) fail('illegal-field', `坐标系必须是 ${DESIGN_FRAME}。未打开记录。`);
  if (record.scientificStatus !== SCIENTIFIC_STATUS) fail('illegal-field', '科学状态只能是 unvalidated。未打开记录。');
  exactRecord(parsed, [
    'schema', 'frame', 'scientificStatus', 'originalId', 'baselineRevisionId', 'definitions', 'revisions',
    'headRevisionId', 'redo', 'lock', 'view', 'citations',
  ], '设计记录');
  const originalId = text(record.originalId, ID_TEXT, 'incomplete', '原件标识不完整。未打开记录。');
  const definitions = readDefinitions(record.definitions);
  if (!Array.isArray(record.revisions) || record.revisions.length === 0) fail('incomplete', '记录缺少版本。未打开记录。');
  const revisions: DesignRevision[] = [];
  for (const item of record.revisions) {
    const revision = exactRecord(item, ['revisionId', 'parentRevisionId', 'label', 'features', 'source', 'contentIdentity'], '版本');
    const parentRevisionId = revision.parentRevisionId === null
      ? null
      : expectHex(revision.parentRevisionId, '父版本');
    const label = text(revision.label, /^(baseline|[A-Za-z][A-Za-z0-9]{0,15})$/, 'illegal-field', '版本标签非法。未打开记录。');
    const source = readSource(revision.source, parentRevisionId === null ? ['baseline'] : ['manual', 'agent']);
    const features = readFeatures(revision.features, definitions);
    const rebuilt = makeRevision(originalId, parentRevisionId, label, source, features);
    if (rebuilt.revisionId !== revision.revisionId || rebuilt.contentIdentity !== revision.contentIdentity) {
      fail('identity-mismatch', '保存的版本身份与几何重算不一致。未打开记录。');
    }
    revisions.push(rebuilt);
  }
  const labels = new Set<string>();
  const ids = new Set<string>();
  const roots = revisions.filter(revision => revision.parentRevisionId === null);
  if (roots.length !== 1 || roots[0]?.label !== 'baseline') fail('incomplete', '记录必须恰好有一个初版。未打开记录。');
  for (const revision of revisions) {
    if (ids.has(revision.revisionId) || labels.has(revision.label)) fail('illegal-field', '版本标识或标签重复。未打开记录。');
    ids.add(revision.revisionId);
    labels.add(revision.label);
    if (revision.parentRevisionId !== null && !ids.has(revision.parentRevisionId) && !revisions.some(item => item.revisionId === revision.parentRevisionId)) {
      fail('unknown-revision', '父版本缺失。未打开记录。');
    }
  }
  const visiting = new Set<string>();
  const visit = (id: string): void => {
    if (visiting.has(id)) fail('incomplete', '版本父链成环。未打开记录。');
    visiting.add(id);
    const revision = revisions.find(item => item.revisionId === id);
    if (!revision) fail('unknown-revision', '版本缺失。未打开记录。');
    if (revision.parentRevisionId !== null) visit(revision.parentRevisionId);
    visiting.delete(id);
  };
  for (const revision of revisions) visit(revision.revisionId);
  const baselineRevisionId = expectHex(record.baselineRevisionId, '初版标识');
  const headRevisionId = expectHex(record.headRevisionId, '当前版本');
  if (baselineRevisionId !== roots[0]?.revisionId) fail('identity-mismatch', '初版标识与根版本不一致。未打开记录。');
  if (!ids.has(headRevisionId)) fail('unknown-revision', '当前版本不在记录中。未打开记录。');
  if (!Array.isArray(record.redo)) fail('incomplete', '重做栈不完整。未打开记录。');
  const redo = record.redo.map(item => expectHex(item, '重做版本'));
  let cursor = headRevisionId;
  for (const redoId of redo) {
    const revision = revisions.find(item => item.revisionId === redoId);
    if (!revision || revision.parentRevisionId !== cursor) fail('incomplete', '重做栈与父版本不一致。未打开记录。');
    cursor = redoId;
  }
  let lock: DesignLock | null = null;
  if (record.lock !== null) {
    const lockRecord = exactRecord(record.lock, ['holderId', 'revisionId', 'token'], '锁');
    lock = {
      holderId: text(lockRecord.holderId, ID_TEXT, 'incomplete', '锁的持有者标识不完整。未打开记录。'),
      revisionId: expectHex(lockRecord.revisionId, '锁版本'),
      token: text(lockRecord.token, ID_TEXT, 'incomplete', '锁令牌不完整。未打开记录。'),
    };
    if (lock.revisionId !== headRevisionId) fail('lock-conflict', '锁绑定的版本不是当前版本。未打开记录。');
  }
  const viewRecord = exactRecord(record.view, ['camera', 'hoverFeatureId'], '视图');
  const view: DesignView = {
    camera: viewRecord.camera === null ? null : readCamera(viewRecord.camera),
    hoverFeatureId: viewRecord.hoverFeatureId === null
      ? null
      : text(viewRecord.hoverFeatureId, ID_TEXT, 'illegal-field', '悬停目标不是有效的特征标识。未打开记录。'),
  };
  const head = revisions.find(revision => revision.revisionId === headRevisionId);
  if (!head) fail('unknown-revision', '当前版本不在记录中。未打开记录。');
  if (view.hoverFeatureId !== null && !head.features.some(feature => feature.featureId === view.hoverFeatureId)) {
    fail('illegal-field', '悬停目标不在当前版本的特征中。未打开记录。');
  }
  if (!Array.isArray(record.citations)) fail('incomplete', '引用表不完整。未打开记录。');
  const citations: GeometryCitation[] = [];
  for (const item of record.citations) {
    const citation = exactRecord(item, ['resultId', 'contentIdentity'], '几何引用');
    citations.push({
      resultId: text(citation.resultId, ID_TEXT, 'incomplete', '结果标识不完整。未打开记录。'),
      contentIdentity: expectHex(citation.contentIdentity, '被引用的几何'),
    });
  }
  citations.sort((left, right) => byText(left.resultId, right.resultId));
  const document = freezeDeep({
    schema: DESIGN_SCHEMA,
    frame: DESIGN_FRAME,
    scientificStatus: SCIENTIFIC_STATUS,
    originalId,
    baselineRevisionId,
    definitions,
    revisions,
    headRevisionId,
    redo,
    lock,
    view,
    citations,
  });
  if (saveDocument(document) !== json) fail('identity-mismatch', '打开后的规范记录与输入不一致。未打开记录。');
  return document;
}

export function replay(steps: readonly ReplayStep[]): DesignDocument {
  if (!Array.isArray(steps) || steps.length === 0 || steps[0]?.op !== 'baseline') {
    fail('incomplete', '重放必须以初版开始。未创建记录。');
  }
  let doc: DesignDocument | null = null;
  for (const step of steps) {
    if (step.op === 'baseline') {
      if (doc) fail('illegal-field', '重放只能创建一个初版。未继续重放。');
      doc = createBaseline(step.input);
      continue;
    }
    if (!doc) fail('incomplete', '重放还没有初版。未继续重放。');
    if (step.op === 'lock') doc = acquireLock(doc, step.holderId, step.token);
    else if (step.op === 'unlock') doc = releaseLock(doc, step.token);
    else if (step.op === 'apply') {
      doc = apply(doc, {
        baseRevisionId: revisionByLabel(doc, step.baseLabel).revisionId,
        holderId: step.holderId,
        lockToken: step.lockToken,
        label: step.label,
        source: step.source,
        edits: step.edits,
      });
    } else if (step.op === 'undo') doc = undo(doc, step);
    else if (step.op === 'redo') doc = redo(doc, step);
    else if (step.op === 'select') doc = selectRevision(doc, step.label, step);
    else if (step.op === 'view') doc = setView(doc, step.view);
    else doc = citeResult(doc, step.resultId);
  }
  if (!doc) fail('incomplete', '重放没有产生记录。未创建记录。');
  return doc;
}

function displayFinite(value: unknown, label: string): number {
  return finiteNumber(value, 'not-finite', `显示换算的 ${label} 必须是有限数值。这不写入设计记录。`);
}

/** Display scale only. The returned millimetres are not a stored design unit. */
export function displayMillimetres(metres: number): number {
  return displayFinite(metres, 'm') * 1000;
}

/** Display scale only. The returned degrees are not a stored design unit. */
export function displayDegrees(radians: number): number {
  return displayFinite(radians, 'rad') * 180 / Math.PI;
}

/** Convert a display entry to metres before submit. Apply still rejects unit mm. */
export function metresFromDisplayMillimetres(millimetres: number): number {
  return displayFinite(millimetres, 'mm') / 1000;
}

/** Convert a display entry to radians before submit. Apply still rejects unit deg. */
export function radiansFromDisplayDegrees(degrees: number): number {
  return displayFinite(degrees, 'deg') * Math.PI / 180;
}

/** Rounded display text. The text is not written back into a revision. */
export function formatDisplayNumber(value: number, fractionDigits: number, suffix: string): string {
  const number = displayFinite(value, suffix);
  if (!Number.isInteger(fractionDigits) || fractionDigits < 0 || fractionDigits > 9) {
    fail('incomplete', '显示小数位必须是 0 到 9 的整数。这不写入设计记录。');
  }
  if (!/^[A-Za-z][A-Za-z0-9/]*$/.test(suffix)) fail('illegal-field', '显示后缀无效。这不写入设计记录。');
  return `${number.toFixed(fractionDigits)} ${suffix}`;
}
