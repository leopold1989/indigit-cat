/** Reader for studioGeometryPayloads, never a geometry generator. SI, X forward/Y left/Z up. */
export type PointM = readonly [number, number, number];
export type QuaternionWxyz = readonly [number, number, number, number];
export type ComponentId = 'closed_body' | 'tyre_FL' | 'tyre_FR' | 'tyre_RL' | 'tyre_RR';
export type BodyComponent = Readonly<{id: ComponentId; index: number; role: string; translationM: PointM; quaternionWxyz: QuaternionWxyz}>;
export type BodyTriangle = Readonly<{vertices: readonly [number, number, number]; component: number; patch: number}>;
export type GeometryTrust = Readonly<{packageHash: string; scientificGeometryHash: string; sourceInputSha256: string}>;
export type CanonicalBody = Readonly<{
  identity: GeometryTrust & Readonly<{geometryId: string; assemblyHash: string; appearanceHash: string}>;
  components: readonly BodyComponent[]; vertices: readonly PointM[]; triangles: readonly BodyTriangle[];
  solverReady: false; mapEligible: false;
}>;
export type GeometryRequest = Readonly<{baseUrl: string; trust: GeometryTrust; signal?: AbortSignal}>;
export type MechanismTrust = Readonly<{manifestSha256: string; sourceInputSha256: string}>;
export type MechanismGeometryStatus = 'UNKNOWN' | 'PASS' | 'FAIL';
export type MechanismGeometryAudit = Readonly<{
  domain: 'DES-056-task8-nominal-3'; phaseDomainDegrees: readonly [0,720]; hoodDomainDegrees: readonly [0,65];
  sourceInputSha256: string; passed: boolean; status: MechanismGeometryStatus; detail: string;
  candidates: number; certifiedCells: number; subdivisions: number;
  fixedMaterialPairs: number; fixedTriangleTests: number; fixedContainmentTests: number;
  minimumCertifiedGapM: number; movingComponent: string; fixedComponent: string; witnessDegrees: number;
  witnessMoving: readonly PointM[]; witnessFixed: readonly PointM[]; witnessNominal: readonly PointM[];
}>;
export type MechanismAssembly = Readonly<{
  assemblyId: string; assemblyHash: string; sourceInputSha256: string; manifestSha256: string;
  state: 'display-inspection-v1' | 'studio-closed-hood-assembled-v1'; engineMode: number; hoodDegrees: number; crankRadians: number;
  mechanismGeometryAvailable: boolean; solverReady: false; mapEligible: false;
  engine720SolidCollision: MechanismGeometryStatus; hoodPowerPackaging: MechanismGeometryStatus; scientificValidation: 'blocked';
  nativeMaterial: Readonly<{sourceInputSha256: string; mechanismHash: string; powertrainFamily: 'i4' | 'electric-bay'}> | null;
  nominalGeometry: Readonly<{domain: 'DES-056-task8-nominal-3'; classification: 'nominal-engineering-only'; engineCycleAudit: MechanismGeometryAudit; hoodPackagingAudit: MechanismGeometryAudit}> | null;
}>;
export type PayloadReader = (name: string) => Promise<Uint8Array<ArrayBuffer>>;
type GeometryErrorCode = 'Format' | 'Hash' | 'Component' | 'Transform' | 'Asset' | 'Superseded';
export class GeometryError extends Error {
  readonly code: GeometryErrorCode;
  readonly field: string;
  constructor(code: GeometryErrorCode, field: string) {
    super(`${code}: ${field}`); this.name = 'GeometryError';this.code=code;this.field=field;
  }
}
const encoder = new TextEncoder();
const decoder = new TextDecoder('utf-8', {fatal: true});
const ids: readonly ComponentId[] = ['closed_body', 'tyre_FL', 'tyre_FR', 'tyre_RL', 'tyre_RR'];
export function componentId(value: unknown): ComponentId {
  switch (value) {
    case 'closed_body': case 'tyre_FL': case 'tyre_FR': case 'tyre_RL': case 'tyre_RR': return value;
    default: throw new GeometryError('Component', String(value));
  }
}
function record(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new GeometryError('Format', 'object');
  return Object.fromEntries(Object.entries(value));
}
function array(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new GeometryError('Format', 'array'); return value;
}
function string(value: unknown): string {
  if (typeof value !== 'string') throw new GeometryError('Format', 'string'); return value;
}
function integer(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) throw new GeometryError('Format', 'count/index'); return value;
}
function equal(actual: unknown, expected: unknown, field: string): void {
  if (actual !== expected) throw new GeometryError('Format', field);
}
function parse(bytes: Uint8Array): Record<string, unknown> {
  try { return record(JSON.parse(decoder.decode(bytes))); }
  catch (error) { if (error instanceof GeometryError) throw error; throw new GeometryError('Format', 'JSON/UTF-8'); }
}
export async function payloadHash(bytes: Uint8Array<ArrayBuffer>, domain?: string): Promise<string> {
  const prefix = domain === undefined ? new Uint8Array() : encoder.encode(domain + '\0');
  const input = new Uint8Array(prefix.length + bytes.length); input.set(prefix); input.set(bytes, prefix.length);
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', input)), b => b.toString(16).padStart(2, '0')).join('');
}
async function requireHash(bytes: Uint8Array<ArrayBuffer>, expected: unknown, domain?: string): Promise<void> {
  if (await payloadHash(bytes, domain) !== string(expected)) throw new GeometryError('Hash', domain ?? 'payload');
}
function floatHex(value: unknown): number {
  const hex = string(value);
  if (!/^[0-9a-f]{16}$/.test(hex)) throw new GeometryError('Transform', 'binary64 hex');
  const bytes = Uint8Array.from(hex.match(/../g) ?? [], part => parseInt(part, 16));
  const n = new DataView(bytes.buffer).getFloat64(0, true);
  if (!Number.isFinite(n) || Object.is(n, -0)) throw new GeometryError('Transform', 'finite normalized binary64'); return n;
}
function point(values: readonly number[]): PointM {
  const [x, y, z] = values;
  if (values.length !== 3 || x === undefined || y === undefined || z === undefined) throw new GeometryError('Format', 'point');
  return Object.freeze([x, y, z]);
}
function component(value: unknown): BodyComponent {
  const c = record(value), id = componentId(c.id), index = integer(c.index);
  equal(ids[index], id, 'component index'); equal(c.parent, 'body-B', 'component parent'); equal(c.instantiated, true, 'instantiated');
  equal(c.version, 'original-sculpted-fastback-engineering-v2', 'component version');
  const q = array(c.quaternionWxyz).map(floatHex), [w, x, y, z] = q;
  if (q.length !== 4 || w === undefined || x === undefined || y === undefined || z === undefined || Math.abs(Math.hypot(w,x,y,z)-1) > 1e-12)
    throw new GeometryError('Transform', 'rigid unit quaternion');
  const role = string(c.role); equal(role, id === 'closed_body' ? 'external-packaging-boundary' : 'external-tyre-surface', 'component role');
  return Object.freeze({id, index, role, translationM: point(array(c.translationM).map(floatHex)), quaternionWxyz: Object.freeze([w,x,y,z] satisfies QuaternionWxyz)});
}
function counted(bytes: Uint8Array, stride: number, expected: unknown): DataView {
  if (bytes.length < 8) throw new GeometryError('Format', 'truncated count');
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), count = view.getBigUint64(0, true);
  if (count !== BigInt(integer(expected)) || count * BigInt(stride) + 8n !== BigInt(bytes.length)) throw new GeometryError('Format', 'payload length/count');
  return view;
}
/** A trusted package hash must come from native admission, not from the fetched package itself. */
export async function readCanonicalBody(reader: PayloadReader, inputTrust: GeometryTrust): Promise<CanonicalBody> {
  const trust = Object.freeze({...inputTrust});
  const packageBytes = Uint8Array.from(await reader('package.canonical.json')); await requireHash(packageBytes, trust.packageHash, 'studio-package-1');
  const pack = parse(packageBytes), manifest = record(pack.manifest); equal(pack.schema, 'studio-package-1', 'package schema');
  equal(manifest.schema, 2, 'manifest schema'); equal(manifest.geometryId, 'original-sculpted-fastback-engineering-v2', 'geometry ID');
  equal(manifest.profile, 'DES-056-task7-indexed-1', 'geometry profile'); equal(manifest.producer, 'vehicle::studio::makeStudioGeometry', 'producer');
  equal(manifest.engineeringState, 'closed', 'engineering state'); equal(manifest.teachingTransformsApplied, false, 'teaching transforms');
  equal(manifest.solverReady, false, 'solver readiness'); equal(manifest.mapEligible, false, 'map eligibility');
  equal(manifest.scientificValidation, 'unvalidated', 'scientific validation');
  equal(record(manifest.source).inputSha256, trust.sourceInputSha256, 'source identity');
  equal(record(manifest.build).geometryInputSha256, trust.sourceInputSha256, 'build source identity');
  equal(manifest.scientificGeometryHash, trust.scientificGeometryHash, 'scientific identity');
  const names = ['appearance.canonical.json','assembly.canonical.json','scientific.canonical.json','triangles.u32le','vertices.f64le'];
  const files = array(pack.files), payloads = new Map<string, Uint8Array<ArrayBuffer>>();
  equal(files.length, names.length, 'file count');
  await Promise.all(files.map(async value => {
    const f = record(value), name = string(f.path);
    if (!names.includes(name) || payloads.has(name)) throw new GeometryError('Asset', name);
    payloads.set(name, new Uint8Array());
    const raw = Uint8Array.from(await reader(name)); equal(raw.length, integer(f.byteLength), 'file length ' + name); await requireHash(raw, f.sha256); payloads.set(name, raw);
  }));
  const get = (name: string): Uint8Array<ArrayBuffer> => {const raw = payloads.get(name); if (!raw?.length) throw new GeometryError('Asset', name); return raw;};
  await requireHash(get('scientific.canonical.json'), trust.scientificGeometryHash, 'studio-scientific-1');
  await requireHash(get('assembly.canonical.json'), manifest.assemblyHash, 'studio-assembly-1');
  await requireHash(get('appearance.canonical.json'), manifest.appearanceHash, 'studio-appearance-1');
  const scientific = parse(get('scientific.canonical.json')), assembly = parse(get('assembly.canonical.json'));
  equal(scientific.schema, 'studio-scientific-1', 'scientific schema'); equal(scientific.geometryId, manifest.geometryId, 'scientific geometry');
  equal(scientific.inputSha256, trust.sourceInputSha256, 'scientific source'); equal(scientific.assemblyHash, manifest.assemblyHash, 'scientific assembly');
  equal(scientific.profile, manifest.profile, 'scientific profile');
  for (const [key, name] of [['vertices','vertices.f64le'],['triangles','triangles.u32le']] as const) {
    const descriptor = record(scientific[key]); equal(descriptor.path, name, key + ' path'); equal(descriptor.byteLength, get(name).length, key + ' bytes'); await requireHash(get(name), descriptor.sha256);
  }
  equal(assembly.schema, 'studio-assembly-1', 'assembly schema'); equal(assembly.state, 'studio-closed-hood-assembled-v1', 'assembly state');
  equal(assembly.frame, 'right-handed B; X forward; Y left; Z up; column vectors; SI m', 'assembly frame');
  equal(assembly.teachingTransformsApplied, false, 'assembly teaching transforms'); equal(floatHex(assembly.hoodDegrees), 0, 'closed hood');
  const components = array(assembly.components).map(component).sort((a,b) => a.index-b.index);
  equal(components.length, ids.length, 'component count'); equal(new Set(components.map(c=>c.id)).size, ids.length, 'unique components');
  const vertexCount = integer(manifest.vertexCount), triangleCount = integer(manifest.triangleCount);
  const v = counted(get('vertices.f64le'), 24, vertexCount), t = counted(get('triangles.u32le'), 20, triangleCount);
  const vertices: PointM[] = [], triangles: BodyTriangle[] = [], owners = new Map<number, number>();
  for (let i=0;i<vertexCount;i++) {
    const xyz = [0,1,2].map(j => v.getFloat64(8+i*24+j*8, true));
    if (xyz.some(n=>!Number.isFinite(n) || Object.is(n,-0))) throw new GeometryError('Format', 'finite normalized vertex'); vertices.push(point(xyz));
  }
  for (let i=0;i<triangleCount;i++) {
    const a=t.getUint32(8+i*20,true), b=t.getUint32(12+i*20,true), c=t.getUint32(16+i*20,true), index=t.getUint32(20+i*20,true), patch=t.getUint32(24+i*20,true);
    if (index>=components.length || patch>7 || [a,b,c].some(n=>n>=vertexCount) || new Set([a,b,c]).size!==3) throw new GeometryError('Component', 'triangle indices/patch');
    if ((index===0 && patch===7) || (index>0 && patch!==7)) throw new GeometryError('Component', 'triangle role');
    for (const n of [a,b,c]) {const owner=owners.get(n); if (owner!==undefined && owner!==index) throw new GeometryError('Component', 'cross-component vertex'); owners.set(n,index);}
    triangles.push(Object.freeze({vertices:Object.freeze([a,b,c] satisfies readonly [number,number,number]),component:index,patch}));
  }
  if (new Set(triangles.map(f=>f.component)).size!==ids.length || owners.size!==vertexCount) throw new GeometryError('Component', 'empty component/orphan vertex');
  return Object.freeze({identity:Object.freeze({...trust,geometryId:string(manifest.geometryId),assemblyHash:string(manifest.assemblyHash),appearanceHash:string(manifest.appearanceHash)}),
    components:Object.freeze(components),vertices:Object.freeze(vertices),triangles:Object.freeze(triangles),solverReady:false,mapEligible:false});
}
export async function loadCanonicalBody(request: GeometryRequest): Promise<CanonicalBody> {
  const base = new URL(request.baseUrl); if (!base.pathname.endsWith('/')) base.pathname += '/';
  const signal = AbortSignal.any([AbortSignal.timeout(15000), ...(request.signal ? [request.signal] : [])]);
  return readCanonicalBody(async name => {
    try {
      const response = await fetch(new URL(name,base),{signal,cache:'no-store',credentials:'same-origin'});
      if (!response.ok) throw new GeometryError('Asset', `${name} HTTP ${response.status}`);
      return new Uint8Array(await response.arrayBuffer());
    } catch (error) {if (error instanceof GeometryError) throw error; throw new GeometryError('Asset', `${name}: ${error instanceof Error ? error.message : String(error)}`);}
  }, request.trust);
}
function geometryStatus(value: unknown): MechanismGeometryStatus {
  switch(value){case 'UNKNOWN':case 'PASS':case 'FAIL':return value;default:throw new GeometryError('Format','geometry audit status');}
}
function nativeHash(value: unknown): string {
  const hash=string(value);if(!/^[0-9a-f]{64}$/.test(hash))throw new GeometryError('Hash','mechanism identity');return hash;
}
function finite(value: unknown): number {
  if(typeof value!=='number'||!Number.isFinite(value))throw new GeometryError('Format','finite audit value');return value;
}
function geometryAudit(value: unknown,status: MechanismGeometryStatus,source: string,witnessMaximumDegrees: 720 | 65): MechanismGeometryAudit {
  const a=record(value);
  equal(a.domain,'DES-056-task8-nominal-3','audit domain');equal(a.sourceInputSha256,source,'audit source');equal(a.status,status,'audit status');equal(a.passed,status==='PASS','audit result');
  for(const [key,expected] of [['phaseDomainDegrees',720],['hoodDomainDegrees',65]] as const){
    const bounds=array(a[key]);equal(bounds.length,2,'audit bounds');equal(bounds[0],0,'audit lower bound');equal(bounds[1],expected,'audit upper bound');
  }
  const witnessDegrees=finite(a.witnessDegrees),candidates=integer(a.candidates),certifiedCells=integer(a.certifiedCells);
  if(witnessDegrees<0||witnessDegrees>witnessMaximumDegrees)throw new GeometryError('Format','audit witness domain');
  if(status==='PASS'&&(candidates===0||certifiedCells===0))throw new GeometryError('Format','PASS audit requires certified candidates');
  const witness=(value: unknown):readonly PointM[]=>{
    const triangle=array(value).map(v=>point(array(v).map(finite)));equal(triangle.length,3,'audit witness triangle');return Object.freeze(triangle);
  };
  return Object.freeze({domain:'DES-056-task8-nominal-3',phaseDomainDegrees:Object.freeze([0,720] as const),hoodDomainDegrees:Object.freeze([0,65] as const),
    sourceInputSha256:source,passed:status==='PASS',status,detail:string(a.detail),
    candidates,certifiedCells,subdivisions:integer(a.subdivisions),
    fixedMaterialPairs:integer(a.fixedMaterialPairs),fixedTriangleTests:integer(a.fixedTriangleTests),fixedContainmentTests:integer(a.fixedContainmentTests),
    minimumCertifiedGapM:finite(a.minimumCertifiedGapM),movingComponent:string(a.movingComponent),fixedComponent:string(a.fixedComponent),witnessDegrees,
    witnessMoving:witness(a.witnessMoving),witnessFixed:witness(a.witnessFixed),witnessNominal:witness(a.witnessNominal)});
}
/** Native manifests carry no solids. Nominal geometry audits never establish scientific validation. */
export async function readMechanismAssembly(inputBytes: Uint8Array<ArrayBuffer>, inputTrust: MechanismTrust): Promise<MechanismAssembly> {
  const bytes=Uint8Array.from(inputBytes),trust=Object.freeze({...inputTrust});
  await requireHash(bytes,trust.manifestSha256);const m=parse(bytes);
  equal(m.schema,'studio-mechanism-assembly-1','mechanism schema');equal(m.assemblyId,'original-i4-vehicle-assembly-v1','mechanism ID');
  equal(m.sourceInputSha256,trust.sourceInputSha256,'mechanism source');equal(m.units,'m,rad','mechanism units');equal(m.frame,'body:X-forward,Y-left,Z-up','mechanism frame');
  equal(m.solverReady,false,'mechanism solver');equal(m.mapEligible,false,'mechanism map');equal(m.provenance,'assumed','mechanism provenance');
  const engine720SolidCollision=geometryStatus(m.engine720SolidCollision),hoodPowerPackaging=geometryStatus(m.hoodPowerPackaging);
  equal(m.scientificValidation,'blocked','mechanism validation');
  let nativeMaterial:MechanismAssembly['nativeMaterial']=null,nominalGeometry:MechanismAssembly['nominalGeometry']=null;
  if(['nativeMaterialSourceInputSha256','mechanismHash','powertrainFamily'].some(key=>Object.hasOwn(m,key))){
    const powertrainFamily=m.powertrainFamily;
    if(powertrainFamily!=='i4'&&powertrainFamily!=='electric-bay')throw new GeometryError('Format','powertrain family');
    nativeMaterial=Object.freeze({sourceInputSha256:nativeHash(m.nativeMaterialSourceInputSha256),mechanismHash:nativeHash(m.mechanismHash),powertrainFamily});
  }
  if(['nominalDomain','hoodAuditState','engineCycleAudit','hoodPackagingAudit'].some(key=>Object.hasOwn(m,key))){
    if(!nativeMaterial)throw new GeometryError('Format','native material identity required for geometry audit');
    equal(m.nominalDomain,'DES-056-task8-nominal-3','nominal domain');equal(m.hoodAuditState,'nominal-engineering-only','audit classification');
    nominalGeometry=Object.freeze({domain:'DES-056-task8-nominal-3',classification:'nominal-engineering-only',
      engineCycleAudit:geometryAudit(m.engineCycleAudit,engine720SolidCollision,nativeMaterial.sourceInputSha256,720),
      hoodPackagingAudit:geometryAudit(m.hoodPackagingAudit,hoodPowerPackaging,nativeMaterial.sourceInputSha256,65)});
  }
  if(!nominalGeometry&&(engine720SolidCollision==='PASS'||hoodPowerPackaging==='PASS'))throw new GeometryError('Format','PASS requires native nominal geometry audits');
  if(!nativeMaterial&&(engine720SolidCollision!=='UNKNOWN'||hoodPowerPackaging!=='UNKNOWN'))throw new GeometryError('Format','legacy manifest has no geometry audit');
  const state=m.state,engineMode=integer(m.engineMode),hoodDegrees=m.hoodDegrees,crankRadians=m.crankRadians;
  if((state!=='display-inspection-v1'&&state!=='studio-closed-hood-assembled-v1')||engineMode>3||typeof m.mechanismGeometryAvailable!=='boolean'
    ||typeof hoodDegrees!=='number'||!Number.isFinite(hoodDegrees)||hoodDegrees<0||hoodDegrees>65
    ||typeof crankRadians!=='number'||!Number.isFinite(crankRadians)||crankRadians<0||crankRadians>=4*Math.PI
    ||(state==='studio-closed-hood-assembled-v1'&&(hoodDegrees!==0||engineMode!==0)))throw new GeometryError('Transform','mechanism state');
  const assemblyHash=nativeHash(m.assemblyHash);
  if(nativeMaterial){
    const identityBytes=encoder.encode(nativeMaterial.mechanismHash+nativeMaterial.sourceInputSha256+String.fromCharCode(nativeMaterial.powertrainFamily==='electric-bay'?1:0));
    await requireHash(identityBytes,assemblyHash,'studio-nominal-vehicle-assembly-2');
  }
  return Object.freeze({...trust,assemblyId:string(m.assemblyId),assemblyHash,state,engineMode,hoodDegrees,crankRadians,mechanismGeometryAvailable:m.mechanismGeometryAvailable,
    solverReady:false,mapEligible:false,engine720SolidCollision,hoodPowerPackaging,scientificValidation:'blocked',nativeMaterial,nominalGeometry});
}
/** Local component point -> immutable engineering body point, independent of display explosion. */
export function bodyPoint(component: BodyComponent, local: PointM): PointM {
  const [w,x,y,z]=component.quaternionWxyz, [px,py,pz]=local, [dx,dy,dz]=component.translationM;
  const tx=2*(y*pz-z*py),ty=2*(z*px-x*pz),tz=2*(x*py-y*px);
  return Object.freeze([px+w*tx+y*tz-z*ty+dx,py+w*ty+z*tx-x*tz+dy,pz+w*tz+x*ty-y*tx+dz]);
}
