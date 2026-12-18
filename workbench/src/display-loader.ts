/** Actual native Qt primitive packets. Display identity is separate from scientific surface identity. */
export type DisplayGroupId = 'body' | 'cabin' | 'wheels' | 'engine' | 'drivetrain' | 'suspension' | 'aeroTrim' | 'interior';
export type DisplayPrimitive = 'points' | 'lines' | 'line-strip' | 'triangles' | 'triangle-fan' | 'quads' | 'quad-strip';
export type DisplayComponent = typeof components[number];
export type DisplayPoint = readonly [number, number, number];
export type DisplayGroup = Readonly<{id: DisplayGroupId; owner: DisplayGroupId | ''; status: 'separable' | 'merged' | 'unavailable'; reason: string}>;
export type DisplayTrust = Readonly<{manifestSha256: string; displayAssetHash: string; sourceInputSha256: string}>;
export type DisplayReader = (name: 'display.json' | 'display.bin') => Promise<Uint8Array<ArrayBuffer>>;
export type DisplayRequest = Readonly<{baseUrl: string; trust: DisplayTrust; signal?: AbortSignal}>;
export type DisplayBatch = Readonly<{
  nativeMaterial: Readonly<{assemblyRole:string; materialPart:string; materialSolid:number; constructionInstance:string; constructionCell:string}> | null;
  component: DisplayComponent; canonicalPart: DisplayGroupId; owner: DisplayGroupId; instance: '' | 'FL' | 'FR' | 'RL' | 'RR'; source: string;
  primitive: DisplayPrimitive; glPrimitive: number; visible: boolean; vertexStart: number; vertexCount: number; indexStart: number; indexCount: number;
  matrix: readonly number[]; rgba: readonly number[]; specular: readonly number[]; materialClass: 'body-paint' | 'native-fixed';
  shininess: number; lighting: boolean; blend: boolean; lineWidth: number; pointSize: number;
  positions: readonly number[]; normals: readonly number[]; indices: readonly number[];
}>;
export type NativeDisplayPacket = Readonly<{
  identity: DisplayTrust & Readonly<{displayGeometryHash: string; displayAssemblyHash: string; displayAppearanceHash: string}>;
  surface: 'sculpted-scene' | 'model-studio'; object: 'body' | 'engine'; mode: number; crankRadians: number; hoodDegrees: number;
  electric: boolean; awd: boolean; neutralTrack: boolean; showStructure: boolean; effects: boolean; appearance: 'A' | 'B'; engineeringBodyId: string;
  presentation?: 'native' | 'design'; presentationLabel?: string; designSurfaceId?: string; designCurve?: 'A' | 'B';
  groups: readonly DisplayGroup[]; wheelInstances: readonly string[]; batches: readonly DisplayBatch[];
  boundsM: Readonly<{min: DisplayPoint; max: DisplayPoint}>;
  solverReady: false; mapEligible: false; scientificStatus: 'UNKNOWN'; completeCollision: 'UNKNOWN'; sweepStatus: 'UNKNOWN';
}>;
export class DisplayError extends Error {
  readonly code: 'Format' | 'Hash' | 'Component' | 'Transform' | 'Asset' | 'Superseded';
  readonly field: string;
  constructor(code: DisplayError['code'], field: string) {
    super(`${code}: ${field}`); this.name = 'DisplayError';this.code=code;this.field=field;
  }
}
/** Frozen production mount for GT405-S03. Curve B and any other id are refused. */
export const DESIGN_SURFACE_MOUNT = 'original-sculpted-fastback-design-surface-v1';
export function designMountDiagnostic(id: string): string | null {
  if (id === DESIGN_SURFACE_MOUNT) return null;
  return `设计挂点不匹配：资产 ${id || '（空）'} 不是已冻结的造型面 ${DESIGN_SURFACE_MOUNT}。已拒绝绑定。`;
}
const groupIds = ['body','cabin','wheels','engine','drivetrain','suspension','aeroTrim','interior'] as const;
const components = ['body-shell','glass','hood','trim','interior','wheel','engine-static','engine-moving','engine-bay','electric-bay','hood-inner','hood-supports','scene-engine','scene-drivetrain','scene-suspension'] as const;
const encoder = new TextEncoder(), decoder = new TextDecoder('utf-8', {fatal:true});
function fail(field: string): never {throw new DisplayError('Format',field);}
function record(v: unknown): Record<string,unknown> {if(!v || typeof v!=='object' || Array.isArray(v))fail('object');return Object.fromEntries(Object.entries(v));}
function array(v: unknown): unknown[] {if(!Array.isArray(v))fail('array');return v;}
function string(v: unknown): string {if(typeof v!=='string')fail('string');return v;}
function bool(v: unknown): boolean {if(typeof v!=='boolean')fail('boolean');return v;}
function finite(v: unknown): number {if(typeof v!=='number'||!Number.isFinite(v))fail('finite number');return v;}
function integer(v: unknown): number {const n=finite(v);if(!Number.isSafeInteger(n)||n<0)fail('unsigned safe integer');return n;}
function equal(a: unknown,b: unknown,field: string): void {if(a!==b)fail(field);}
function keys(value: Record<string,unknown>,allowed: readonly string[],field: string): void {for(const key of Object.keys(value))if(!allowed.includes(key))fail('unsupported '+field+'.'+key);}
function hash(v: unknown): string {const s=string(v);if(!/^[0-9a-f]{64}$/.test(s))throw new DisplayError('Hash','SHA256');return s;}
function vector(v: unknown,n: number): readonly number[] {const a=array(v).map(finite);equal(a.length,n,'vector length');return Object.freeze(a);}
function point(x: number,y: number,z: number): DisplayPoint {return Object.freeze([x,y,z]);}
function groupId(v: unknown): DisplayGroupId {switch(v){case 'body':case 'cabin':case 'wheels':case 'engine':case 'drivetrain':case 'suspension':case 'aeroTrim':case 'interior':return v;default:throw new DisplayError('Component',String(v));}}
function componentId(v: unknown): DisplayComponent {switch(v){case 'body-shell':case 'glass':case 'hood':case 'trim':case 'interior':case 'wheel':case 'engine-static':case 'engine-moving':case 'engine-bay':case 'electric-bay':case 'hood-inner':case 'hood-supports':case 'scene-engine':case 'scene-drivetrain':case 'scene-suspension':return v;default:throw new DisplayError('Component',String(v));}}
function primitive(v: unknown): DisplayPrimitive {switch(v){case 'points':case 'lines':case 'line-strip':case 'triangles':case 'triangle-fan':case 'quads':case 'quad-strip':return v;default:fail('primitive');}}
function wheel(v: unknown): DisplayBatch['instance'] {switch(v){case '':case 'FL':case 'FR':case 'RL':case 'RR':return v;default:throw new DisplayError('Component','wheel instance');}}
export async function displayHash(bytes: Uint8Array<ArrayBuffer>): Promise<string> {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
}
async function requireHash(bytes: Uint8Array<ArrayBuffer>,expected: string,field: string): Promise<void> {if(await displayHash(bytes)!==hash(expected))throw new DisplayError('Hash',field);}
/** Native binary64 local-to-body point; no presentation pose, float32 rounding or inferred wheel offset. */
export function displayBodyPoint(batch: DisplayBatch, index: number): DisplayPoint {
  if(!Number.isSafeInteger(index)||index<0||index>=batch.vertexCount)throw new DisplayError('Transform','vertex index');
  const x=batch.positions[index*3],y=batch.positions[index*3+1],z=batch.positions[index*3+2],m=batch.matrix;
  if(x===undefined||y===undefined||z===undefined)throw new DisplayError('Transform','vertex');
  const at=(i:number):number=>{const n=m[i];if(n===undefined)throw new DisplayError('Transform','matrix');return n;};
  return point(at(0)*x+at(4)*y+at(8)*z+at(12),at(1)*x+at(5)*y+at(9)*z+at(13),at(2)*x+at(6)*y+at(10)*z+at(14));
}
function topology(p: DisplayPrimitive,n: number): Readonly<{gl: number; count: number; index: (j:number)=>number}> {
  switch(p){
    case 'points':return {gl:0,count:n,index:j=>j};
    case 'lines':if(n%2)fail('line vertex count');return {gl:1,count:n,index:j=>j};
    case 'line-strip':if(n<2)fail('line-strip vertex count');return {gl:3,count:2*(n-1),index:j=>Math.floor(j/2)+j%2};
    case 'triangles':if(n%3)fail('triangle vertex count');return {gl:4,count:n,index:j=>j};
    case 'triangle-fan':if(n<3)fail('fan vertex count');return {gl:6,count:3*(n-2),index:j=>j%3===0?0:Math.floor(j/3)+j%3};
    case 'quads':if(n%4)fail('quad vertex count');return {gl:7,count:n/4*6,index:j=>Math.floor(j/6)*4+([0,1,2,0,2,3][j%6]??fail('quad index'))};
    case 'quad-strip':if(n<4||n%2)fail('strip vertex count');return {gl:8,count:(n/2-1)*6,index:j=>Math.floor(j/6)*2+([0,1,3,0,3,2][j%6]??fail('strip index'))};
    default:{const missing:never=p;return missing;}
  }
}
/** Admission pins exact manifest bytes externally before parsing; never trust a fetched self-declared root. */
export async function readNativeDisplay(reader: DisplayReader, inputTrust: DisplayTrust): Promise<NativeDisplayPacket> {
  const trust=Object.freeze({...inputTrust}),manifestBytes=Uint8Array.from(await reader('display.json'));
  await requireHash(manifestBytes,trust.manifestSha256,'manifest');
  let text:string,m:Record<string,unknown>;
  try{text=decoder.decode(manifestBytes);m=record(JSON.parse(text));}catch(error){if(error instanceof DisplayError)throw error;throw new DisplayError('Format','JSON/UTF-8');}
  equal(m.schema,'native-studio-display-1','schema');equal(m.sourceInputSha256,hash(trust.sourceInputSha256),'source identity');
  keys(m,['schema','surface','object','mode','crankRadians','hoodDegrees','electric','awd','neutralTrack','showStructure','effects','appearance','sourceInputSha256','engineeringBodyId','presentation','presentationLabel','designSurfaceId','designCurve','scientificStatus','completeCollision','sweepStatus','solverReady','mapEligible','classification','units','frame','normalTransform','groups','wheelInstances','buffer','batches','displayGeometryHash','displayAssemblyHash','displayAppearanceHash','displayAssetHash'],'manifest');
  const presentationFields = ['presentation','presentationLabel','designSurfaceId','designCurve'] as const;
  const presented = presentationFields.some(key => key in m);
  let presentation: 'design' | undefined;
  if (presented) {
    if (m.presentation !== 'design' || m.presentationLabel !== '造型展示' || m.designCurve !== 'A' || m.designSurfaceId !== DESIGN_SURFACE_MOUNT)
      throw new DisplayError('Asset', designMountDiagnostic(typeof m.designSurfaceId === 'string' ? m.designSurfaceId : '') ?? '设计挂点不匹配。已拒绝绑定。');
    presentation = 'design';
  }
  equal(m.units,'metre','units');equal(m.frame,'right-handed X forward Y left Z up','frame');equal(m.normalTransform,'inverse transpose of batch matrix, normalize','normal transform');
  for(const key of ['scientificStatus','completeCollision','sweepStatus'])equal(m[key],'UNKNOWN',key);
  equal(m.solverReady,false,'solverReady');equal(m.mapEligible,false,'mapEligible');
  const surface=m.surface,object=m.object,appearance=m.appearance;
  if(surface!=='sculpted-scene'&&surface!=='model-studio')fail('surface');if(object!=='body'&&object!=='engine')fail('object');if(appearance!=='A'&&appearance!=='B')fail('appearance');
  const mode=integer(m.mode),crankRadians=finite(m.crankRadians),hoodDegrees=finite(m.hoodDegrees);if(mode>3||hoodDegrees<0||hoodDegrees>65)fail('native state');
  const groups=array(m.groups).map((value):DisplayGroup=>{const g=record(value),id=groupId(g.id),owner=g.owner===''?'':groupId(g.owner),status=g.status;
    keys(g,['id','owner','status','reason'],'group');
    if(status!=='separable'&&status!=='merged'&&status!=='unavailable')fail('group status');
    if((status==='unavailable')!==(owner==='')||(status==='separable'&&owner!==id)||(status==='merged'&&owner===id))throw new DisplayError('Component','group relationship');
    return Object.freeze({id,owner,status,reason:string(g.reason)});});
  equal(groups.length,8,'eight native groups');equal(new Set(groups.map(g=>g.id)).size,8,'unique groups');
  for(const id of groupIds)if(!groups.some(g=>g.id===id))throw new DisplayError('Component',id);
  for(const g of groups)if(g.status==='merged'&&!groups.some(o=>o.id===g.owner&&o.status==='separable'))throw new DisplayError('Component','merged owner unavailable');
  const wheelInstances=array(m.wheelInstances).map(string);equal(JSON.stringify(wheelInstances),JSON.stringify(['FL','FR','RL','RR']),'native wheel IDs');
  const b=record(m.buffer);equal(b.file,'display.bin','binary file');equal(b.byteOrder,'little-endian','byte order');equal(b.vertexType,'Float64','vertex type');equal(b.indexType,'Uint32','index type');equal(b.vertexStride,48,'vertex stride');equal(b.vertexByteOffset,0,'vertex offset');
  keys(b,['file','byteOrder','vertexType','vertexStride','vertexByteOffset','vertexCount','indexType','indexByteOffset','indexCount','byteLength','sha256'],'buffer');
  const vertexCount=integer(b.vertexCount),indexCount=integer(b.indexCount),indexByteOffset=integer(b.indexByteOffset),byteLength=integer(b.byteLength);
  equal(indexByteOffset,vertexCount*48,'index offset');equal(byteLength,indexByteOffset+indexCount*4,'byte length/counts');if(!vertexCount||!indexCount)fail('empty packet');
  const binary=Uint8Array.from(await reader('display.bin'));equal(binary.length,byteLength,'actual binary length');
  await requireHash(binary,hash(b.sha256),'binary');equal(m.displayGeometryHash,b.sha256,'display geometry identity');
  equal(m.displayAssetHash,hash(trust.displayAssetHash),'trusted display identity');
  const marker=',"displayAssetHash":',cut=text.lastIndexOf(marker);if(cut<0||text.slice(cut)!==marker+JSON.stringify(trust.displayAssetHash)+'}')fail('final native asset hash field');
  const prefix=encoder.encode('studio-display-1\0'+text.slice(0,cut)),joined=new Uint8Array(prefix.length+binary.length);joined.set(prefix);joined.set(binary,prefix.length);
  await requireHash(joined,trust.displayAssetHash,'native display asset');
  const view=new DataView(binary.buffer),min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];let nextVertex=0,nextIndex=0;
  const batches=array(m.batches).map((value):DisplayBatch=>{
    const v=record(value),component=componentId(v.component);
    const materialKeys=['assemblyRole','materialPart','materialSolid','constructionInstance','constructionCell'];
    keys(v,['component','canonicalPart','owner','instance','source',...materialKeys,'primitive','glPrimitive','visible','vertexStart','vertexCount','indexStart','indexCount','matrix','rgba','specular','materialClass','shininess','lighting','blend','lineWidth','pointSize'],'batch');
    // Historical packets have no material diagnostics; a partial new identity is not legacy.
    const nativeMaterial=materialKeys.some(key=>key in v)?Object.freeze({
      assemblyRole:string(v.assemblyRole),materialPart:string(v.materialPart),materialSolid:integer(v.materialSolid),
      constructionInstance:string(v.constructionInstance),constructionCell:string(v.constructionCell),
    }):null;
    const canonicalPart=groupId(v.canonicalPart),owner=groupId(v.owner),instance=wheel(v.instance),source=string(v.source),g=groups.find(g=>g.id===canonicalPart);
    if(!g||g.owner!==owner||g.status==='unavailable'||(instance!==''&&canonicalPart!=='wheels')||(canonicalPart==='wheels'&&instance===''))throw new DisplayError('Component','batch owner/instance');
    const sourceFile=component.startsWith('scene-')?'src/vehicle_scene.cpp#':'src/model_studio.cpp#';equal(source,sourceFile+component,'native source binding');
    const expectedPart=component==='wheel'?'wheels':component==='glass'?'cabin':component==='trim'?'aeroTrim':component==='interior'?'interior':component==='scene-drivetrain'?'drivetrain':component==='scene-suspension'?'suspension':component.includes('engine')||component==='electric-bay'?'engine':'body';equal(canonicalPart,expectedPart,'native component group');
    const vertexStart=integer(v.vertexStart),count=integer(v.vertexCount),indexStart=integer(v.indexStart),indicesCount=integer(v.indexCount);
    equal(vertexStart,nextVertex,'contiguous vertex range');equal(indexStart,nextIndex,'contiguous index range');if(!count||vertexStart+count>vertexCount||indexStart+indicesCount>indexCount)fail('batch range');nextVertex+=count;nextIndex+=indicesCount;
    const p=primitive(v.primitive),t=topology(p,count);equal(v.glPrimitive,t.gl,'GL primitive');equal(indicesCount,t.count,'topology index count');
    const matrix=vector(v.matrix,16);for(const i of [3,7,11])equal(matrix[i],0,'affine matrix');equal(matrix[15],1,'affine matrix');
    const at=(i:number):number=>matrix[i]??fail('matrix');
    const determinant=at(0)*(at(5)*at(10)-at(6)*at(9))-at(4)*(at(1)*at(10)-at(2)*at(9))+at(8)*(at(1)*at(6)-at(2)*at(5));
    if(!Number.isFinite(determinant)||determinant===0)throw new DisplayError('Transform','invertible normal matrix');
    const rgba=vector(v.rgba,4),specular=vector(v.specular,4);if([...rgba,...specular].some(n=>n<0||n>1))fail('material range');
    const materialClass=v.materialClass;if(materialClass!=='body-paint'&&materialClass!=='native-fixed')fail('material class');
    const shininess=finite(v.shininess),lineWidth=finite(v.lineWidth),pointSize=finite(v.pointSize);if(shininess<0||shininess>128||lineWidth<=0||pointSize<=0)fail('material/width');
    const positions:number[]=[],normals:number[]=[],indices:number[]=[];
    for(let i=0;i<count;i++)for(let k=0;k<6;k++){const n=view.getFloat64((vertexStart+i)*48+k*8,true);if(!Number.isFinite(n)||!Number.isFinite(Math.fround(n)))fail('finite display vertex/normal');(k<3?positions:normals).push(n);}
    for(let i=0;i<count;i++)if(Math.hypot(normals[i*3]??0,normals[i*3+1]??0,normals[i*3+2]??0)<1e-12)fail('nonzero normal');
    for(let j=0;j<indicesCount;j++){const n=view.getUint32(indexByteOffset+(indexStart+j)*4,true);if(n>=count)fail('index out of bounds');equal(n,t.index(j),'native topology indices');indices.push(n);}
    const batch=Object.freeze({component,canonicalPart,owner,instance,source,nativeMaterial,primitive:p,glPrimitive:t.gl,visible:bool(v.visible),vertexStart,vertexCount:count,indexStart,indexCount:indicesCount,
      matrix,rgba,specular,materialClass,shininess,lighting:bool(v.lighting),blend:bool(v.blend),lineWidth,pointSize,positions:Object.freeze(positions),normals:Object.freeze(normals),indices:Object.freeze(indices)});
    for(let i=0;i<count;i++){const p=displayBodyPoint(batch,i);p.forEach((n,k)=>{if(!Number.isFinite(n)||!Number.isFinite(Math.fround(n)))throw new DisplayError('Transform','finite bounds');min[k]=Math.min(min[k]??Infinity,n);max[k]=Math.max(max[k]??-Infinity,n);});}
    return batch;
  });
  equal(nextVertex,vertexCount,'covered vertices');equal(nextIndex,indexCount,'covered indices');
  return Object.freeze({identity:Object.freeze({...trust,displayGeometryHash:hash(m.displayGeometryHash),displayAssemblyHash:hash(m.displayAssemblyHash),displayAppearanceHash:hash(m.displayAppearanceHash)}),
    surface,object,appearance,mode,crankRadians,hoodDegrees,electric:bool(m.electric),awd:bool(m.awd),neutralTrack:bool(m.neutralTrack),showStructure:bool(m.showStructure),effects:bool(m.effects),engineeringBodyId:string(m.engineeringBodyId),
    ...(presentation === 'design' ? {presentation, presentationLabel: '造型展示' as const, designSurfaceId: DESIGN_SURFACE_MOUNT, designCurve: 'A' as const} : {}),
    groups:Object.freeze(groups),wheelInstances:Object.freeze(wheelInstances),batches:Object.freeze(batches),boundsM:Object.freeze({min:point(min[0]??fail('bounds'),min[1]??fail('bounds'),min[2]??fail('bounds')),max:point(max[0]??fail('bounds'),max[1]??fail('bounds'),max[2]??fail('bounds'))}),
    solverReady:false,mapEligible:false,scientificStatus:'UNKNOWN',completeCollision:'UNKNOWN',sweepStatus:'UNKNOWN'});
}
/** One attempt, explicit HTTP failures and bounded cancellation; rejected loads never fabricate geometry. */
export async function loadNativeDisplay(request: DisplayRequest): Promise<NativeDisplayPacket> {
  try{
    const base=new URL(request.baseUrl,globalThis.location?.href),signal=AbortSignal.any([AbortSignal.timeout(30000),...(request.signal?[request.signal]:[])]);
    signal.throwIfAborted();
    const packet=await readNativeDisplay(async name=>{const response=await fetch(new URL(name,base.href.endsWith('/')?base.href:base.href+'/'),{signal,cache:'no-store'});if(!response.ok)throw new DisplayError('Asset',`${name}: HTTP ${response.status}`);return new Uint8Array(await response.arrayBuffer());},request.trust);
    signal.throwIfAborted();return packet;
  }
  catch(error){if(error instanceof DisplayError)throw error;if(error instanceof Error)throw new DisplayError('Asset',error.message);throw error;}
}
