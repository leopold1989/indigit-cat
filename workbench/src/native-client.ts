/** Read-only native telemetry projection. Original artifact bytes retain P; no physics here. */
export const API = 'workbench-api-v1';
export class NativeError extends Error {
  readonly code: string;
  constructor(code: string, message: string) { super(message); this.code = code; this.name = 'NativeError'; }
}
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
export type NativeSide = {
  readonly id: 'A' | 'B'; readonly powertrain: string;
  readonly motion: Readonly<Record<string, number>>;
  readonly extended: JsonObject | null; readonly quantities: readonly Quantity[];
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
export type NativeJob = {
  readonly runId: string; readonly state: Lifecycle; readonly status: NativeStatus | null;
  readonly artifacts: readonly ArtifactRef[]; readonly error: string | null;
  readonly process: JsonObject | null;
};
export type NativeArtifact = ArtifactRef & { readonly bytes: Uint8Array; readonly samples: readonly NativeSample[] };
export type NativeRun = { readonly job: NativeJob; readonly samples: readonly NativeSample[]; readonly artifacts: readonly NativeArtifact[] };
export type NativeCommand = 'start' | 'pause' | 'resume' | 'singleStep' | 'cancel';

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
    error: v.error === null ? null : text(v.error), process: v.process === null ? null : object(v.process)};
}
function quantity(value: unknown): Quantity {
  const v = object(value);
  return {name: text(v.name), value: v.value === null ? null : number(v.value), unit: text(v.unit), frame: text(v.frame),
    point: v.point === null ? null : text(v.point), pointUnavailableReason: text(v.pointUnavailableReason),
    meaning: text(v.meaning), unavailableReason: text(v.unavailableReason)};
}
function sample(value: unknown): NativeSample {
  const v = object(value);
  if (v.units !== 'SI' || v.durable !== false || v.scientificStatus !== 'unvalidated') throw new NativeError('InvalidType', 'Native sample authority differs');
  const sides = list(v.sides).map((side): NativeSide => {
    const s = object(side), motion: Record<string, number> = {};
    if (s.id !== 'A' && s.id !== 'B') throw new NativeError('InvalidType', 'Unknown native side');
    for (const [key, val] of Object.entries(object(s.motion))) motion[key] = number(val);
    for (const key of ['timeS', 'positionM', 'speedMps', 'accelerationMps2', 'aeroForceN', 'roadGrade']) number(motion[key]);
    return {id: s.id, powertrain: text(s.powertrain), motion, extended: s.extended === null ? null : object(s.extended), quantities: list(s.quantities).map(quantity)};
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

/** One bounded HTTP boundary. No retries or native restart on an uncertain result. */
export class NativeClient {
  private token = '';
  private readonly base: string;
  private readonly transport: typeof fetch;
  constructor(base = '', transport: typeof fetch = fetch) { this.base = base; this.transport = transport; }
  private async request(route: string, body?: unknown): Promise<unknown> {
    const transport = this.transport;
    const response = await transport(this.base + route, {method: body === undefined ? 'GET' : 'POST',
      headers: {'Content-Type': 'application/json', ...(this.token ? {Authorization: 'Bearer ' + this.token} : {})},
      ...(body === undefined ? {} : {body: JSON.stringify(body)}), signal: AbortSignal.timeout(15000), cache: 'no-store'});
    const value: unknown = await response.json();
    if (!response.ok) { const e = object(object(value).error); throw new NativeError(text(e.code), text(e.reason)); }
    return value;
  }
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
  async command(job: NativeJob, command: NativeCommand): Promise<void> {
    const s = job.status;
    if (!s) throw new NativeError('InvalidTransition', 'No native boundary is available');
    await this.request('/api/v1/runs/' + job.runId + '/command', {apiVersion: API, kind: 'command', runId: job.runId,
      idempotencyKey: crypto.randomUUID(), command, commandSequence: s.lastCommandSequence + 1,
      expectedGeneration: s.generation, expectedAcceptedStep: s.acceptedStep});
  }
  async read(runId: string, previous: NativeRun | null = null): Promise<NativeRun> {
    const route = '/api/v1/runs/' + opaque(runId);
    let response: unknown;
    try { response = await this.request(route); }
    catch (value) {
      if (value instanceof NativeError && value.code === 'MissingValue') throw new MissingRunError(runId, value.message);
      throw value;
    }
    const job = parseJob(response), s = job.status, old = previous?.job.status;
    if (job.runId !== runId) throw new NativeError('HashMismatch', 'Run response scope differs');
    if (previous && previous.job.runId !== runId) throw new NativeError('HashMismatch', 'Previous run scope differs');
    if (old && (!s || s.generation !== old.generation)) throw new NativeError('StaleGeneration', 'Native generation changed; retained prefix is read-only');
    if (s && old && (!sameIdentity(s.identity, old.identity) || s.committedStep < old.committedStep || s.acceptedStep < old.acceptedStep || s.lastCommandSequence < old.lastCommandSequence)) throw new NativeError('StaleSequence', 'Native identity or journal boundary regressed');
    const artifacts: NativeArtifact[] = [], samples: NativeSample[] = [];
    for (const ref of job.artifacts.filter(r => r.artifactId !== 'package')) {
      const cached = previous?.artifacts.find(a => a.artifactId === ref.artifactId);
      if (cached && cached.sha256 !== ref.sha256) throw new NativeError('HashMismatch', 'Committed artifact changed');
      const artifact = cached ?? await this.artifact(runId, ref);
      artifacts.push(artifact);
      for (const item of artifact.samples) {
        if (!s || item.generation !== s.generation) throw new NativeError('StaleGeneration', 'Artifact native generation differs');
        if (item.acceptedStep !== samples.length || item.acceptedStep > s.committedStep) throw new NativeError('StaleStep', 'Native prefix is not contiguous and committed');
        if (item.model !== s.identity.model || item.modelVersion !== s.identity.modelVersion || item.integrator !== s.identity.integrator) throw new NativeError('HashMismatch', 'Artifact native identity differs');
        if (samples[0] && item.coordinates !== samples[0].coordinates) throw new NativeError('HashMismatch', 'Native coordinate convention changed');
        samples.push(item);
      }
    }
    if (s && samples.length !== s.committedStep + 1) throw new NativeError('RecordingFailed', 'Committed native prefix is incomplete');
    return {job, samples, artifacts};
  }
  private async artifact(runId: string, ref: ArtifactRef): Promise<NativeArtifact> {
    const chunks: Uint8Array[] = []; let offset = 0, total: number | null = null;
    while (true) {
      const v = object(await this.request(`/api/v1/runs/${runId}/artifacts/${ref.artifactId}?offset=${offset}&limit=65536`));
      const size = integer(v.totalBytes);
      if (v.artifactId !== ref.artifactId || v.sha256 !== ref.sha256 || v.offset !== offset || size > 67108864 || (total !== null && total !== size)) throw new NativeError('HashMismatch', 'Artifact page identity/bound differs');
      total = size; const bytes = Uint8Array.from(atob(text(v.data)), c => c.charCodeAt(0));
      chunks.push(bytes); offset += bytes.length;
      if (offset > total || (v.nextOffset !== null && (v.nextOffset !== offset || bytes.length === 0))) throw new NativeError('InvalidType', 'Artifact pagination differs');
      if (v.nextOffset === null) { if (offset !== total) throw new NativeError('RecordingFailed', 'Artifact truncated'); break; }
    }
    const bytes = new Uint8Array(offset); let at = 0; for (const chunk of chunks) { bytes.set(chunk, at); at += chunk.length; }
    if (await digest(bytes) !== ref.sha256) throw new NativeError('HashMismatch', 'Native payload P differs from exact artifact bytes');
    const value: unknown = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
    const samples = list(value).map(sample);
    if (samples.length < 1 || samples.length > 128) throw new NativeError('ResourceExceeded', 'Native batch exceeds protocol bounds');
    return { ...ref, bytes, samples };
  }
}
