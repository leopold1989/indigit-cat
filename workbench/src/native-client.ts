/** Read-only native telemetry projection. Original artifact bytes retain P; no physics here. */
export const API = 'workbench-api-v1';
export class NativeError extends Error {
  readonly code: string;
  constructor(code: string, message: string) { super(message); this.code = code; this.name = 'NativeError'; }
}
const transportFailures=new WeakSet<object>();
/** True only for a rejection raised by the fetch transport itself (e.g. a network refusal); the rejection identity is unchanged. */
export function isTransportFailure(error:unknown):boolean{return typeof error==='object'&&error!==null&&transportFailures.has(error);}
export class MissingRunError extends NativeError {
  readonly runId: string;
  constructor(runId: string, reason: string) { super('MissingValue', reason); this.runId = runId; this.name = 'MissingRunError'; }
}
export type JsonObject = { readonly [key: string]: unknown };
export type Identity = {
  readonly model: string; readonly modelVersion: string; readonly integrator: string;
  readonly configId: string; readonly configSha256: string; readonly geometrySha256: string;
  readonly backendVersion: string; readonly binarySha256: string;
};
export type Quantity = {
  readonly name: string; readonly value: number | null; readonly unit: string;
  readonly frame: string; readonly point: string | null; readonly pointUnavailableReason: string;
  readonly meaning: string; readonly unavailableReason: string;
};
export type NativePoint = readonly [number,number,number];
export type NativeSpatial = {readonly positionM:NativePoint; readonly quaternionWxyz:readonly [number,number,number,number];
  readonly forces:readonly {readonly name:string;readonly pointM:NativePoint;readonly vectorN:NativePoint}[]};
export type NativeSide = {
  readonly id: 'A' | 'B'; readonly powertrain: string;
  readonly motion: Readonly<Record<string, number>>;
  readonly extended: JsonObject | null; readonly quantities: readonly Quantity[];
  readonly spatial?: NativeSpatial;
  readonly display?: {readonly speedKmh:number;readonly shaftSpeedRpm:number};
};
export type NativeSample = {
  readonly generation: number; readonly acceptedStep: number; readonly status: string;
  readonly model: string; readonly modelVersion: string; readonly integrator: string;
  readonly units: 'SI'; readonly coordinates: string; readonly scientificStatus: 'unvalidated';
  readonly durable: false; readonly sides: readonly NativeSide[];
};
const STATES = ['queued', 'ready', 'running', 'paused', 'completed', 'cancelled', 'failed', 'unknown'] as const;
export type Lifecycle = typeof STATES[number];
export type NativeStatus = {
  readonly generation: number; readonly acceptedStep: number; readonly committedStep: number;
  readonly lastCommandSequence: number; readonly identity: Identity; readonly durable: boolean;
  readonly recordingStatus: string; readonly engineeringValidation: string; readonly scientificStatus: string;
};
export type ArtifactRef = { readonly artifactId: string; readonly sha256: string };
export type ResetAck = {
  readonly runId: string; readonly idempotencyKey: string; readonly commandSequence: number;
  readonly parentGeneration: number; readonly parentAcceptedStep: number; readonly parentJournalSha256: string;
  readonly generation: number; readonly acceptedStep: 0; readonly committedStep: 0;
  readonly journalSha256: string; readonly durable: true; readonly nativeAcknowledged: true;
};
export type NativeJob = {
  readonly runId: string; readonly state: Lifecycle; readonly status: NativeStatus | null;
  readonly artifacts: readonly ArtifactRef[]; readonly error: string | null;
  readonly process: JsonObject | null;
  readonly reset?: ResetAck;
  readonly configuration?: JsonObject;
};
export type NativeArtifact = ArtifactRef & { readonly bytes: Uint8Array; readonly samples: readonly NativeSample[] };
export type NativeGeneration = {readonly generation: number; readonly samples: readonly NativeSample[]; readonly artifacts: readonly NativeArtifact[]};
export type NativeRun = { readonly job: NativeJob; readonly samples: readonly NativeSample[]; readonly artifacts: readonly NativeArtifact[];
  readonly history?: readonly NativeGeneration[]; readonly resetConfirmation?: CommandReceipt };
export type NativeCommand = 'start' | 'pause' | 'resume' | 'singleStep' | 'cancel' | 'reset';
export type CommandIntent = {readonly runId: string; readonly command: NativeCommand; readonly idempotencyKey: string;
  readonly commandSequence: number; readonly expectedGeneration: number; readonly expectedAcceptedStep: number};
export type CommandReceipt =
  | {readonly kind: 'native'; readonly intent: CommandIntent; readonly job: NativeJob}
  | {readonly kind: 'queuedCancel'; readonly intent: CommandIntent & {readonly command: 'cancel';
      readonly commandSequence: 1; readonly expectedGeneration: 0; readonly expectedAcceptedStep: 0}; readonly job: NativeJob};

function isObject(value: unknown): value is JsonObject { return typeof value === 'object' && value !== null && !Array.isArray(value); }
export function object(value: unknown): JsonObject {
  if (!isObject(value)) throw new NativeError('InvalidType', 'Expected an object');
  return value;
}
export function text(value: unknown): string {
  if (typeof value !== 'string') throw new NativeError('InvalidType', 'Expected text');
  return value;
}
function number(value: unknown): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new NativeError('NonFinite', 'Expected a finite number');
  return value;
}
export function integer(value: unknown): number {
  const result = number(value);
  if (!Number.isSafeInteger(result) || result < 0) throw new NativeError('InvalidType', 'Expected a safe nonnegative integer');
  return result;
}
function list(value: unknown): readonly unknown[] {
  if (!Array.isArray(value)) throw new NativeError('InvalidType', 'Expected an array');
  return value;
}
export function opaque(value: unknown): string {
  const result = text(value);
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/.test(result)) throw new NativeError('UnsafePath', 'Expected an opaque identifier');
  return result;
}
function sha(value: unknown): string {
  const result = text(value);
  if (!/^[0-9a-f]{64}$/.test(result)) throw new NativeError('HashMismatch', 'Expected SHA256');
  return result;
}
export function identity(value: unknown): Identity {
  const v = object(value);
  return {model: text(v.model), modelVersion: text(v.modelVersion), integrator: text(v.integrator),
    configId: opaque(v.configId), configSha256: sha(v.configSha256), geometrySha256: sha(v.geometrySha256),
    backendVersion: text(v.backendVersion), binarySha256: sha(v.binarySha256)};
}
export function sameIdentity(a: Identity, b: Identity): boolean { return JSON.stringify(a) === JSON.stringify(b); }
function api(value: unknown, kind: string): JsonObject {
  const v = object(value);
  if (v.apiVersion !== API || v.kind !== kind) throw new NativeError('UnknownSchema', 'Native API version or document kind differs');
  return v;
}
function status(value: unknown): NativeStatus {
  const v = api(value, 'status');
  if (v.units !== 'SI' || v.coordinates !== 'RH_X_FORWARD_Y_LEFT_Z_UP' || typeof v.durable !== 'boolean') throw new NativeError('InvalidType', 'Native status units/frame/durability differ');
  const acceptedStep = integer(v.acceptedStep), committedStep = integer(v.committedStep);
  if (committedStep > acceptedStep) throw new NativeError('StaleStep', 'Committed prefix exceeds acceptance');
  return {generation: integer(v.generation), acceptedStep, committedStep, lastCommandSequence: integer(v.lastCommandSequence),
    identity: identity(v.identity), durable: v.durable, recordingStatus: text(v.recordingStatus),
    engineeringValidation: text(v.engineeringValidation), scientificStatus: text(v.scientificStatus)};
}
export function parseJob(value: unknown): NativeJob {
  const v = object(value), state = STATES.find(s => s === v.state);
  if (!state) throw new NativeError('InvalidType', 'Unknown native lifecycle');
  return {runId: opaque(v.runId), state, status: v.status === null ? null : status(v.status),
    artifacts: list(v.artifacts).map(ref => { const r = object(ref); return {artifactId: opaque(r.artifactId), sha256: sha(r.sha256)}; }),
    error: v.error === null ? null : text(v.error), process: v.process === null ? null : object(v.process),
    ...(v.configuration === undefined || v.configuration === null ? {} : {configuration: object(v.configuration)}),
    ...(v.reset === undefined || v.reset === null ? {} : {reset: resetAck(v.reset)})};
}
function resetAck(value: unknown): ResetAck {
  const v = api(value, 'resetAck');
  if (v.durable !== true || v.nativeAcknowledged !== true || v.acceptedStep !== 0 || v.committedStep !== 0)
    throw new NativeError('UnknownOutcome', 'Reset is not durably acknowledged at step zero');
  const parentGeneration = integer(v.parentGeneration), generation = integer(v.generation);
  if (generation !== parentGeneration + 1) throw new NativeError('StaleGeneration', 'Reset generation does not follow its parent');
  return {runId: opaque(v.runId), idempotencyKey: opaque(v.idempotencyKey), commandSequence: integer(v.commandSequence),
    parentGeneration, parentAcceptedStep: integer(v.parentAcceptedStep), parentJournalSha256: sha(v.parentJournalSha256),
    generation, acceptedStep: 0, committedStep: 0, journalSha256: sha(v.journalSha256), durable: true, nativeAcknowledged: true};
}
/** A GET receipt alone cannot authorize moving a retained view to another generation. */
export function confirmsReset(receipt: CommandReceipt | undefined, parent: {readonly runId: string; readonly generation: number;
  readonly committedStep: number; readonly acceptedStep?: number; readonly lastCommandSequence?: number}, next: NativeJob): boolean {
  const intent = receipt?.intent, ack = receipt?.job.reset, s = next.status;
  return receipt?.kind === 'native' && !!intent && !!ack && !!s && intent.command === 'reset' && intent.runId === parent.runId &&
    next.runId === parent.runId && receipt?.job.runId === parent.runId && ack.runId === parent.runId &&
    intent.expectedGeneration === parent.generation && intent.expectedAcceptedStep >= parent.committedStep &&
    (parent.acceptedStep === undefined || intent.expectedAcceptedStep === parent.acceptedStep) &&
    (parent.lastCommandSequence === undefined || intent.commandSequence === parent.lastCommandSequence + 1) &&
    ack.parentGeneration === intent.expectedGeneration && ack.parentAcceptedStep === intent.expectedAcceptedStep &&
    ack.idempotencyKey === intent.idempotencyKey && ack.commandSequence === intent.commandSequence &&
    ack.durable === true && ack.nativeAcknowledged === true && s.durable &&
    ack.generation === parent.generation + 1 && s.generation === ack.generation &&
    s.lastCommandSequence >= ack.commandSequence && next.reset?.journalSha256 === ack.journalSha256 &&
    next.reset.idempotencyKey === ack.idempotencyKey;
}
/** Validate both the POST outcome and its subsequent readback before replacing retained data. */
export function assertCommandOutcome(previous: NativeJob, receipt: CommandReceipt, next: NativeJob): void {
  const {intent} = receipt, old = previous.status, now = next.status;
  if (intent.runId !== previous.runId || next.runId !== previous.runId || receipt.job.runId !== previous.runId)
    throw new NativeError('UnknownOutcome', 'Command response scope differs');
  if (receipt.kind === 'queuedCancel') {
    if (previous.state !== 'queued' || old !== null || next.state !== 'cancelled' || now !== null ||
        next.process !== null || next.artifacts.length !== 0 || next.reset !== undefined)
      throw new NativeError('UnknownOutcome', 'Queued cancellation has no matching service readback');
    return;
  }
  if (!old || !now || intent.expectedGeneration !== old.generation || intent.expectedAcceptedStep !== old.acceptedStep ||
      intent.commandSequence !== old.lastCommandSequence + 1 || !sameIdentity(now.identity, old.identity) || !now.durable ||
      now.committedStep !== now.acceptedStep || now.lastCommandSequence !== intent.commandSequence)
    throw new NativeError('UnknownOutcome', 'Command response has no matching durable boundary');
  if (intent.command === 'reset') {
    if (!confirmsReset(receipt, {runId: previous.runId, generation: old.generation, committedStep: old.committedStep,
        acceptedStep: old.acceptedStep, lastCommandSequence: old.lastCommandSequence}, next) ||
        next.state !== 'ready' || now.acceptedStep !== 0 || now.committedStep !== 0)
      throw new NativeError('UnknownOutcome', 'Reset response does not match this explicit intent');
    return;
  }
  if (now.generation !== old.generation || now.acceptedStep < old.acceptedStep || now.committedStep < old.committedStep)
    throw new NativeError('StaleGeneration', 'Command response regressed its retained boundary');
  let matches: boolean;
  switch (intent.command) {
    case 'start': matches = previous.state === 'ready' && (next.state === 'running' || next.state === 'completed') && now.acceptedStep > old.acceptedStep; break;
    case 'resume': matches = previous.state === 'paused' && (next.state === 'running' || next.state === 'completed') && now.acceptedStep > old.acceptedStep; break;
    case 'pause': matches = previous.state === 'running' && next.state === 'paused'; break;
    case 'singleStep': matches = (previous.state === 'ready' || previous.state === 'paused') &&
      (next.state === 'paused' || next.state === 'completed') && now.acceptedStep === old.acceptedStep + 1; break;
    case 'cancel': matches = (previous.state === 'ready' || previous.state === 'running' || previous.state === 'paused') && next.state === 'cancelled'; break;
    default: { const unreachable: never = intent.command; throw new NativeError('InvalidTransition', String(unreachable)); }
  }
  if (!matches) throw new NativeError('UnknownOutcome', 'Command response contradicts ' + intent.command + ' postcondition');
  const confirmed = receipt.job.status;
  if (confirmed && (now.acceptedStep < confirmed.acceptedStep || now.committedStep < confirmed.committedStep))
    throw new NativeError('StaleStep', 'Command readback regressed its receipt');
}
function quantity(value: unknown): Quantity {
  const v = object(value);
  return {name: text(v.name), value: v.value === null ? null : number(v.value), unit: text(v.unit), frame: text(v.frame),
    point: v.point === null ? null : text(v.point), pointUnavailableReason: text(v.pointUnavailableReason),
    meaning: text(v.meaning), unavailableReason: text(v.unavailableReason)};
}
function nativePoint(value:unknown):NativePoint {
  const values=list(value);if(values.length!==3)throw new NativeError('InvalidType','Native point requires three SI coordinates');
  return [number(values[0]),number(values[1]),number(values[2])];
}
function spatial(value:unknown):NativeSpatial {
  const v=object(value),q=list(v.quaternionWxyz);
  if(q.length!==4)throw new NativeError('InvalidType','Native pose requires WXYZ');
  const quaternionWxyz:readonly [number,number,number,number]=[number(q[0]),number(q[1]),number(q[2]),number(q[3])];
  if(Math.abs(Math.hypot(...quaternionWxyz)-1)>1e-12)throw new NativeError('InvalidType','Native pose quaternion is not unit');
  const rawForces=list(v.forces);
  if(rawForces.length>256)throw new NativeError('ResourceExceeded','Native spatial force list exceeds contract bound');
  const forces=rawForces.map(raw=>{const force=object(raw);return {name:text(force.name),pointM:nativePoint(force.pointM),vectorN:nativePoint(force.vectorN)};});
  if(new Set(forces.map(f=>f.name)).size!==forces.length)throw new NativeError('InvalidType','Repeated native force reference');
  return {positionM:nativePoint(v.positionM),quaternionWxyz,forces};
}
export function parseSample(value: unknown): NativeSample {
  return sample(value);
}
function sample(value: unknown): NativeSample {
  const v = object(value);
  if (v.units !== 'SI' || v.durable !== false || v.scientificStatus !== 'unvalidated') throw new NativeError('InvalidType', 'Native sample authority differs');
  const sides = list(v.sides).map((side): NativeSide => {
    const s = object(side), motion: Record<string, number> = {};
    if (s.id !== 'A' && s.id !== 'B') throw new NativeError('InvalidType', 'Unknown native side');
    for (const [key, val] of Object.entries(object(s.motion))) motion[key] = number(val);
    for (const key of ['timeS', 'positionM', 'speedMps', 'accelerationMps2', 'aeroForceN', 'roadGrade']) number(motion[key]);
    return {id: s.id, powertrain: text(s.powertrain), motion, extended: s.extended === null ? null : object(s.extended), quantities: list(s.quantities).map(quantity),
      ...(s.spatial===undefined?{}:{spatial:spatial(s.spatial)}),
      ...(s.display===undefined?{}:{display:{speedKmh:number(object(s.display).speedKmh),shaftSpeedRpm:number(object(s.display).shaftSpeedRpm)}})};
  });
  if (sides.length < 1 || sides.length > 2 || sides[0]?.id !== 'A' || (sides.length === 2 && sides[1]?.id !== 'B')) throw new NativeError('InvalidType', 'Native sides must be A then optional B');
  return {generation: integer(v.generation), acceptedStep: integer(v.acceptedStep), status: text(v.status),
    model: text(v.model), modelVersion: text(v.modelVersion), integrator: text(v.integrator), units: 'SI',
    coordinates: text(v.coordinates), scientificStatus: 'unvalidated', durable: false, sides};
}
export async function digest(bytes: Uint8Array): Promise<string> {
  const copy = new Uint8Array(bytes.length); copy.set(bytes);
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', copy))).map(x => x.toString(16).padStart(2, '0')).join('');
}

export const EXPORT_API='workbench-export-v1';
export const NATIVE_REQUEST_TIMEOUT_MS=15000;
// Export context/create/read re-verify the whole original recording server-side (EXEC-REV-003).
export const EXPORT_REQUEST_TIMEOUT_MS=310000;
export const EXPORT_LIMITS={fileBytes:64*1024*1024,bundleBytes:192*1024*1024,pageBytes:65536,pages:4096}as const;
export type ExportContext={readonly runId:string;readonly generation:number;readonly expectedAcceptedStep:number;readonly expectedCommandSequence:number;readonly expectedJournalSha256:string;readonly identity:Identity;readonly sideIds:readonly ('A'|'B')[];readonly eligible:boolean;readonly reason:string|null};
export type ExportIntent={readonly apiVersion:typeof EXPORT_API;readonly kind:'nativeExport';readonly runId:string;readonly generation:number;readonly sideId:'A'|'B';readonly expectedAcceptedStep:number;readonly expectedCommandSequence:number;readonly expectedJournalSha256:string;readonly idempotencyKey:string};
export type ExportDescriptor={readonly artifactId:string;readonly sha256:string;readonly bytes:number;readonly mediaType:'text/csv'|'application/json'};
export type ExportReceipt={readonly runId:string;readonly generation:number;readonly sideId:'A'|'B';readonly exportId:string;readonly acceptedStep:number;readonly commandSequence:number;readonly journalSha256:string;readonly boundarySha256:string;readonly completeness:'complete'|'partial';readonly artifacts:readonly ExportDescriptor[]};
export type ExportFile={readonly descriptor:ExportDescriptor;readonly bytes:Uint8Array};
function exportDocument(value:unknown,kind:string):JsonObject {
  const v=object(value);if(v.apiVersion!==EXPORT_API||v.kind!==kind)throw new NativeError('UnknownSchema','Native export extension differs');
  return v;
}
function exportScience(v:JsonObject):void {if(v.scientificStatus!=='unvalidated')throw new NativeError('InvalidType','Export scientific status differs');}
export function parseExportContext(value:unknown):ExportContext {
  const v=exportDocument(value,'nativeExportContext');exportScience(v);
  const sideIds=list(v.sideIds).map((side):'A'|'B'=>{if(side!=='A'&&side!=='B')throw new NativeError('InvalidType','Unknown export side');return side;});
  if(!sideIds.length||sideIds.length>2||new Set(sideIds).size!==sideIds.length||typeof v.eligible!=='boolean'||(v.reason!==null&&(typeof v.reason!=='string'||v.reason.length>2048)))throw new NativeError('InvalidType','Invalid export eligibility');
  return {runId:opaque(v.runId),generation:integer(v.generation),expectedAcceptedStep:integer(v.expectedAcceptedStep),expectedCommandSequence:integer(v.expectedCommandSequence),expectedJournalSha256:sha(v.expectedJournalSha256),identity:identity(v.identity),sideIds,eligible:v.eligible,reason:v.reason};
}
export function exportIntent(context:ExportContext,sideId:'A'|'B',key:string):ExportIntent {
  if(!context.eligible||!context.sideIds.includes(sideId))throw new NativeError('InvalidTransition',context.reason??'Export side not eligible');
  if(!/^[A-Za-z0-9_.-]{1,128}$/.test(key))throw new NativeError('InvalidType','Invalid export idempotency key');
  return {apiVersion:EXPORT_API,kind:'nativeExport',runId:context.runId,generation:context.generation,sideId,expectedAcceptedStep:context.expectedAcceptedStep,expectedCommandSequence:context.expectedCommandSequence,expectedJournalSha256:context.expectedJournalSha256,idempotencyKey:key};
}
export function parseExportReceipt(value:unknown):ExportReceipt {
  const v=exportDocument(value,'nativeExportReceipt');exportScience(v);
  const exportId=text(v.exportId);if(!/^[a-f0-9]{32}$/.test(exportId)||(v.sideId!=='A'&&v.sideId!=='B')||(v.completeness!=='complete'&&v.completeness!=='partial'))throw new NativeError('InvalidType','Invalid native export receipt');
  const artifacts=list(v.artifacts).map((raw):ExportDescriptor=>{const a=object(raw),bytes=integer(a.bytes);if(bytes<1||bytes>EXPORT_LIMITS.fileBytes)throw new NativeError('ResourceExceeded','Browser export limit64MiB per file exceeded');if(a.mediaType!=='text/csv'&&a.mediaType!=='application/json')throw new NativeError('InvalidType','Export media type differs');return {artifactId:opaque(a.artifactId),sha256:sha(a.sha256),bytes,mediaType:a.mediaType};});
  const expected=[['csv','text/csv'],['manifest','application/json'],['receipt','application/json']]as const;
  if(artifacts.length!==3||artifacts.reduce((n,a)=>n+a.bytes,0)>EXPORT_LIMITS.bundleBytes||expected.some(([suffix,type])=>!artifacts.some(a=>a.artifactId==='export_'+exportId+'_'+suffix&&a.mediaType===type)))throw new NativeError('HashMismatch','Expected exact CSV, native manifest and provenance descriptors');
  return {runId:opaque(v.runId),generation:integer(v.generation),sideId:v.sideId,exportId,acceptedStep:integer(v.acceptedStep),commandSequence:integer(v.commandSequence),journalSha256:sha(v.journalSha256),boundarySha256:sha(v.boundarySha256),completeness:v.completeness,artifacts};
}
export function assertExportReceipt(receipt:ExportReceipt,intent:ExportIntent):void {
  if(receipt.runId!==intent.runId||receipt.generation!==intent.generation||receipt.sideId!==intent.sideId||receipt.acceptedStep!==intent.expectedAcceptedStep||receipt.commandSequence!==intent.expectedCommandSequence||receipt.journalSha256!==intent.expectedJournalSha256)throw new NativeError('HashMismatch','Native export receipt CAS identity differs');
}

export type NativeTimingOwner = 'product-refresh' | 'product-command' | 'command-readback' | 'test-observer';
export type NativeTimingScope = {readonly owner:NativeTimingOwner; readonly requestId:string; readonly parentRequestId:string;
  readonly correlationId:string; readonly runId:string; readonly generation:number; readonly commandSequence:number};
type NativeTimingRecord = NativeTimingScope & {readonly stage:string; readonly startedMs:number; readonly durationMs:number;
  readonly bytes:number; readonly pages:number; readonly outcome:'ok'|'error'};

/** Optional Task15 diagnostic only: fixed metadata buffer, no payloads or live I/O. */
export class NativeTiming {
  private readonly records:NativeTimingRecord[]=[];
  private dropped=0;
  private sequence=0;
  private readonly clock:()=>number;
  private readonly clockId:string;
  constructor(clock:()=>number=()=>performance.now()){this.clock=clock;this.clockId=crypto.randomUUID();}
  now():number{return this.clock();}
  scope(owner:NativeTimingOwner,correlationId:string,runId='',generation=0,commandSequence=0,parentRequestId=''):NativeTimingScope {
    return {owner,requestId:this.clockId+':b'+(++this.sequence),parentRequestId:parentRequestId.slice(0,80),correlationId:correlationId.slice(0,512),
      runId:runId.slice(0,128),generation,commandSequence};
  }
  record(stage:string,startedMs:number,scope:NativeTimingScope,bytes=0,pages=0,outcome:'ok'|'error'='ok'):void {
    if(this.records.length===8192){++this.dropped;return;}
    this.records.push({...scope,stage:stage.slice(0,80),startedMs,durationMs:this.now()-startedMs,bytes,pages,outcome});
  }
  snapshot():{clock:string;clockId:string;limit:number;dropped:number;records:NativeTimingRecord[]} {
    return {clock:'performance.now (this realm only)',clockId:this.clockId,limit:8192,dropped:this.dropped,records:this.records.map(r=>({...r}))};
  }
}
declare global {
  var nativeQaTimingEnabled:boolean|undefined;
  var nativeQaTiming:NativeTiming|undefined;
}

/** One bounded HTTP boundary. No retries or native restart on an uncertain result. */
export class NativeClient {
  private token = '';
  private readonly base: string;
  private readonly transport: typeof fetch;
  private readonly timing:NativeTiming|undefined;
  private readonly timingOwner:NativeTimingOwner;
  constructor(base = '', transport: typeof fetch = fetch, timing?:NativeTiming, timingOwner:NativeTimingOwner='product-refresh') {
    this.base = base; this.transport = transport;this.timing=timing;this.timingOwner=timingOwner;
  }
  private async measured<T>(stage:string,scope:NativeTimingScope|undefined,work:()=>Promise<T>,bytes=0,pages=0):Promise<T> {
    const timing=this.timing;if(!timing||!scope)return work();
    const started=timing.now();let outcome:'ok'|'error'='error';
    try{const result=await work();outcome='ok';return result;}
    finally{timing.record(stage,started,scope,bytes,pages,outcome);}
  }
  private async request(route: string, body?: unknown, signal?: AbortSignal, parent?:NativeTimingScope, timeoutMs:number=NATIVE_REQUEST_TIMEOUT_MS): Promise<unknown> {
    const transport = this.transport;
    const scope=this.timing?.scope(parent?.owner??this.timingOwner,parent?.correlationId??route,parent?.runId,
      parent?.generation,parent?.commandSequence,parent?.requestId);
    const response = await this.measured('request.fetch',scope,()=>transport(this.base + route, {method: body === undefined ? 'GET' : 'POST',
      headers: {'Content-Type': 'application/json', ...(this.token ? {Authorization: 'Bearer ' + this.token} : {}),
        ...(scope?{'X-Task15-Request-Id':scope.requestId,'X-Task15-Owner':scope.owner,'X-Task15-Correlation-Id':scope.correlationId}:{})},
      ...(body === undefined ? {} : {body: JSON.stringify(body)}), signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(timeoutMs)]) : AbortSignal.timeout(timeoutMs), cache: 'no-store'})
      .catch((error:unknown)=>{if(error instanceof TypeError)transportFailures.add(error);throw error;}));
    const value: unknown = await this.measured('response.parse',scope,()=>response.json());
    if (!response.ok) { const e = object(object(value).error); throw new NativeError(text(e.code), text(e.reason)); }
    return value;
  }
  async schema(): Promise<JsonObject> { return object(await this.request('/api/v1/schema')); }
  async discoverExport(signal?:AbortSignal):Promise<void> {
    const schema=object(await this.request('/api/v1/schema',undefined,signal)),extension=object(schema['x-nativeExport']);
    if(extension.version!==EXPORT_API||extension.route!=='/api/v1/runs/{runId}/exports'||extension.scientificStatus!=='unvalidated')throw new NativeError('UnknownSchema','Native export schema extension unavailable');
  }
  async exportContext(runId:string,signal?:AbortSignal):Promise<ExportContext> {
    const context=parseExportContext(await this.request('/api/v1/runs/'+opaque(runId)+'/exports',undefined,signal,undefined,EXPORT_REQUEST_TIMEOUT_MS));
    if(context.runId!==runId)throw new NativeError('HashMismatch','Export context run differs');return context;
  }
  async createExport(intent:ExportIntent,signal?:AbortSignal):Promise<ExportReceipt> {
    const receipt=parseExportReceipt(await this.request('/api/v1/runs/'+opaque(intent.runId)+'/exports',intent,signal,undefined,EXPORT_REQUEST_TIMEOUT_MS));assertExportReceipt(receipt,intent);return receipt;
  }
  async readExport(runId:string,exportId:string,signal?:AbortSignal):Promise<ExportReceipt> {
    if(!/^[a-f0-9]{32}$/.test(exportId))throw new NativeError('InvalidType','Invalid export identifier');
    const receipt=parseExportReceipt(await this.request('/api/v1/runs/'+opaque(runId)+'/exports/'+exportId,undefined,signal,undefined,EXPORT_REQUEST_TIMEOUT_MS));
    if(receipt.runId!==runId||receipt.exportId!==exportId)throw new NativeError('HashMismatch','Immutable export identity differs');return receipt;
  }
  async exportBytes(receipt:ExportReceipt,descriptor:ExportDescriptor,signal?:AbortSignal):Promise<Uint8Array> {
    if(!receipt.artifacts.some(a=>a.artifactId===descriptor.artifactId&&a.sha256===descriptor.sha256&&a.bytes===descriptor.bytes&&a.mediaType===descriptor.mediaType))throw new NativeError('HashMismatch','Export descriptor not in receipt');
    if(descriptor.bytes<1||descriptor.bytes>EXPORT_LIMITS.fileBytes)throw new NativeError('ResourceExceeded','Browser export file exceeds64MiB');
    const output=new Uint8Array(descriptor.bytes);let offset=0;
    for(let page=0;page<EXPORT_LIMITS.pages;page++){
      signal?.throwIfAborted();
      const limit=Math.min(EXPORT_LIMITS.pageBytes,descriptor.bytes-offset);
      const v=exportDocument(await this.request('/api/v1/runs/'+opaque(receipt.runId)+'/artifacts/'+opaque(descriptor.artifactId)+'?offset='+offset+'&limit='+limit,undefined,signal),'nativeExportPage');
      signal?.throwIfAborted();
      if(v.runId!==receipt.runId||v.generation!==receipt.generation||v.exportId!==receipt.exportId||v.artifactId!==descriptor.artifactId||v.sha256!==descriptor.sha256||v.mediaType!==descriptor.mediaType||v.offset!==offset||v.totalBytes!==descriptor.bytes)throw new NativeError('HashMismatch','Export page identity/offset/total differs');
      const data=text(v.data);if(data.length>87384||!data.length||!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(data))throw new NativeError('InvalidType','Malformed bounded Base64 export page');
      const decoded=atob(data);if(btoa(decoded)!==data)throw new NativeError('InvalidType','Noncanonical Base64 export page');
      if(decoded.length<1||decoded.length>limit||offset+decoded.length>output.length)throw new NativeError('RecordingFailed','Export page byte length/progress differs');
      output.set(Uint8Array.from(decoded,c=>c.charCodeAt(0)),offset);offset+=decoded.length;
      if(v.nextOffset===null){if(offset!==descriptor.bytes)throw new NativeError('RecordingFailed','Native export truncated');if(await digest(output)!==descriptor.sha256)throw new NativeError('HashMismatch','Native export exact bytes hash differs');return output;}
      if(integer(v.nextOffset)!==offset||offset>=descriptor.bytes)throw new NativeError('InvalidType','Native export pagination does not progress');
    }
    throw new NativeError('ResourceExceeded','Native export page count exceeded');
  }
  async configure(draft: unknown, signal: AbortSignal): Promise<unknown> { return this.request('/api/v1/configurations', draft, signal); }
  async configuration(configId: string, signal: AbortSignal): Promise<unknown> { return this.request('/api/v1/configurations/' + opaque(configId), undefined, signal); }
  async connect(): Promise<readonly Identity[]> {
    this.token = text(object(await this.request('/api/v1/session')).token);
    const capabilities = api(await this.request('/api/v1/capabilities'), 'capabilities');
    const schema = object(await this.request('/api/v1/schema'));
    const run = object(object(schema.$defs).run), properties = object(run.properties);
    if (object(properties.apiVersion).const !== API) throw new NativeError('UnknownSchema', 'Service schema differs');
    return list(capabilities.nativeModels).map(identity);
  }
  async template(configId: string): Promise<JsonObject> {
    const value = api(await this.request('/api/v1/templates/' + opaque(configId)), 'run');
    if (identity(value.identity).configId !== configId) throw new NativeError('HashMismatch', 'Template identity differs');
    return value;
  }
  async submit(template: JsonObject, key: string): Promise<NativeJob> {
    api(template, 'run');
    return parseJob(await this.request('/api/v1/runs', {...template, requestId: key, idempotencyKey: key}));
  }
  async command(job: NativeJob, command: NativeCommand): Promise<CommandReceipt> {
    const s = job.status;
    if (job.state === 'queued' && command === 'cancel' && s === null) {
      // Public schema requires these sentinels; they assert no native generation or ACK.
      const intent = {runId: job.runId, command: 'cancel', idempotencyKey: crypto.randomUUID(),
        commandSequence: 1, expectedGeneration: 0, expectedAcceptedStep: 0} as const;
      const next = parseJob(await this.request('/api/v1/runs/' + opaque(job.runId) + '/command', {apiVersion: API, kind: 'command', ...intent},undefined,
        this.timing?.scope('product-command',intent.idempotencyKey,job.runId,0,1)));
      const receipt: CommandReceipt = {kind: 'queuedCancel', intent, job: next};
      assertCommandOutcome(job, receipt, next);
      return receipt;
    }
    if (!s) throw new NativeError('InvalidTransition', 'No native boundary is available');
    if (command === 'reset' && (!s.durable || s.acceptedStep !== s.committedStep)) throw new NativeError('UnknownOutcome', 'Reset parent prefix is not fully durable');
    const intent: CommandIntent = {runId: job.runId,
      idempotencyKey: crypto.randomUUID(), command, commandSequence: s.lastCommandSequence + 1,
      expectedGeneration: s.generation, expectedAcceptedStep: s.acceptedStep};
    const next = parseJob(await this.request('/api/v1/runs/' + opaque(job.runId) + '/command', {apiVersion: API, kind: 'command', ...intent},undefined,
      this.timing?.scope('product-command',intent.idempotencyKey,job.runId,s.generation,intent.commandSequence)));
    const receipt: CommandReceipt = {kind: 'native', intent, job: next};
    assertCommandOutcome(job, receipt, next);
    return receipt;
  }
  async read(runId: string, previous: NativeRun | null = null, confirmation?: CommandReceipt): Promise<NativeRun> {
    const route = '/api/v1/runs/' + opaque(runId);
    const scope=this.timing?.scope(this.timingOwner==='test-observer'?'test-observer':confirmation?'command-readback':this.timingOwner,
      confirmation?.intent.idempotencyKey??route,runId,previous?.job.status?.generation,confirmation?.intent.commandSequence);
    return this.measured('read.total',scope,async()=>{
    let response: unknown;
    try { response = await this.request(route,undefined,undefined,scope); }
    catch (value) {
      if (value instanceof NativeError && value.code === 'MissingValue') throw new MissingRunError(runId, value.message);
      throw value;
    }
    const job = parseJob(response), s = job.status, old = previous?.job.status;
    // The request scope describes the retained/intent boundary; hydration observes the new generation.
    const hydrationScope=scope&&s?{...scope,generation:s.generation,commandSequence:s.lastCommandSequence}:scope;
    if(hydrationScope)this.timing?.record('read.observed-boundary',this.timing.now(),hydrationScope);
    if (job.runId !== runId) throw new NativeError('HashMismatch', 'Run response scope differs');
    if (previous && previous.job.runId !== runId) throw new NativeError('HashMismatch', 'Previous run scope differs');
    if (confirmation) {
      if (!previous) throw new NativeError('UnknownOutcome', 'Command readback requires its retained parent');
      assertCommandOutcome(previous.job, confirmation, job);
    }
    const reset = old && confirmsReset(confirmation, {runId, generation: old.generation, committedStep: old.committedStep,
      acceptedStep: old.acceptedStep, lastCommandSequence: old.lastCommandSequence}, job);
    if (old && (!s || (s.generation !== old.generation && !reset))) throw new NativeError('StaleGeneration', 'Native generation changed without a matching explicit reset; retained prefix is read-only');
    if (s && old && (!sameIdentity(s.identity, old.identity) || (!reset && (s.committedStep < old.committedStep || s.acceptedStep < old.acceptedStep)) || s.lastCommandSequence < old.lastCommandSequence)) throw new NativeError('StaleSequence', 'Native identity or journal boundary regressed');
    for (const artifact of previous?.artifacts ?? []) if (!job.artifacts.some(ref => ref.artifactId === artifact.artifactId && ref.sha256 === artifact.sha256))
      throw new NativeError('RecordingFailed', 'A retained native artifact disappeared');
    const artifacts: NativeArtifact[] = [], samples: NativeSample[] = [];
    const partitions = new Map<number, {samples: NativeSample[]; artifacts: NativeArtifact[]}>();
    for (const ref of job.artifacts.filter(r => r.artifactId !== 'package')) {
      const cached = previous?.artifacts.find(a => a.artifactId === ref.artifactId);
      if (cached && cached.sha256 !== ref.sha256) throw new NativeError('HashMismatch', 'Committed artifact changed');
      const artifact = cached ?? await this.artifact(runId, ref,hydrationScope);
      artifacts.push(artifact);
      const generation = artifact.samples[0]?.generation;
      if (generation === undefined || !s || generation > s.generation) throw new NativeError('StaleGeneration', 'Artifact generation is outside the observed run');
      const partition = partitions.get(generation) ?? {samples: [], artifacts: []};
      partition.artifacts.push(artifact); partitions.set(generation, partition);
      for (const item of artifact.samples) {
        if (item.generation !== generation) throw new NativeError('StaleGeneration', 'Native batch mixes generations');
        if (item.acceptedStep !== partition.samples.length || (generation === s.generation && item.acceptedStep > s.committedStep)) throw new NativeError('StaleStep', 'Native prefix is not contiguous and committed');
        if (item.model !== s.identity.model || item.modelVersion !== s.identity.modelVersion || item.integrator !== s.identity.integrator) throw new NativeError('HashMismatch', 'Artifact native identity differs');
        if (partition.samples[0] && item.coordinates !== partition.samples[0].coordinates) throw new NativeError('HashMismatch', 'Native coordinate convention changed');
        partition.samples.push(item);
        if (generation === s.generation) samples.push(item);
      }
    }
    if (s && samples.length !== s.committedStep + 1) throw new NativeError('RecordingFailed', 'Committed native prefix is incomplete');
    return {job, samples, artifacts, history: Array.from(partitions, ([generation, partition]) => ({generation, ...partition})),
      ...(reset && confirmation ? {resetConfirmation: confirmation} : {})};
    });
  }
  private async artifact(runId: string, ref: ArtifactRef,scope?:NativeTimingScope): Promise<NativeArtifact> {
    const chunks: Uint8Array[] = []; let offset = 0, total: number | null = null;
    while (true) {
      const v = object(await this.request(`/api/v1/runs/${runId}/artifacts/${ref.artifactId}?offset=${offset}&limit=65536`,undefined,undefined,scope));
      const size = integer(v.totalBytes);
      if (v.artifactId !== ref.artifactId || v.sha256 !== ref.sha256 || v.offset !== offset || size > 67108864 || (total !== null && total !== size)) throw new NativeError('HashMismatch', 'Artifact page identity/bound differs');
      total = size;const decodeStarted=this.timing?.now()??0;
      const bytes = Uint8Array.from(atob(text(v.data)), c => c.charCodeAt(0));
      if(scope)this.timing?.record('artifact.decode',decodeStarted,scope,bytes.length,1);
      chunks.push(bytes); offset += bytes.length;
      if (offset > total || (v.nextOffset !== null && (v.nextOffset !== offset || bytes.length === 0))) throw new NativeError('InvalidType', 'Artifact pagination differs');
      if (v.nextOffset === null) { if (offset !== total) throw new NativeError('RecordingFailed', 'Artifact truncated'); break; }
    }
    const bytes = new Uint8Array(offset); let at = 0; for (const chunk of chunks) { bytes.set(chunk, at); at += chunk.length; }
    if (await this.measured('artifact.hash',scope,()=>digest(bytes),bytes.length) !== ref.sha256) throw new NativeError('HashMismatch', 'Native payload P differs from exact artifact bytes');
    const samples = await this.measured('artifact.parse',scope,async()=>{
      const value: unknown = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));return list(value).map(sample);
    },bytes.length);
    if (samples.length < 1 || samples.length > 128) throw new NativeError('ResourceExceeded', 'Native batch exceeds protocol bounds');
    return { ...ref, bytes, samples };
  }
}
