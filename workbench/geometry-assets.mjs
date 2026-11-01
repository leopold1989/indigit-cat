import {open,realpath} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import path from 'node:path';

export const geometryPrefix='/assets/native-geometry/';
export const geometryFiles=Object.freeze([
  'package.canonical.json','appearance.canonical.json','assembly.canonical.json',
  'scientific.canonical.json','vertices.f64le','triangles.u32le','assembly-manifest.json',
]);
const sha=(raw,domain)=>createHash('sha256').update(domain?Buffer.concat([Buffer.from(domain+'\0'),raw]):raw).digest('hex');
const hash=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
function requireValue(condition){if(!condition)throw new Error('Native geometry admission refused');}
function within(root,target){const relative=path.relative(root,target);return relative!==''&&!relative.startsWith('..'+path.sep)&&relative!=='..'&&!path.isAbsolute(relative);}
async function boundedRead(filename,maximum,expected){
  const file=await open(filename,'r');
  try{
    const stat=await file.stat();
    requireValue(stat.isFile()&&stat.size>0&&stat.size<=maximum&&(expected===undefined||stat.size===expected));
    const raw=Buffer.alloc(stat.size+1);let bytes=0;
    while(bytes<raw.length){const result=await file.read(raw,bytes,raw.length-bytes,bytes);if(result.bytesRead===0)break;bytes+=result.bytesRead;}
    requireValue(bytes===stat.size);
    return raw.subarray(0,bytes);
  }finally{await file.close();}
}

/** Only separately pinned local launch configuration admits a producer; HTTP never selects it. */
async function admit(descriptorPath,descriptorSha256){
  requireValue(path.isAbsolute(descriptorPath)&&hash(descriptorSha256));
  const descriptorRaw=await boundedRead(descriptorPath,65536);
  requireValue(sha(descriptorRaw)===descriptorSha256);
  const d=JSON.parse(descriptorRaw),p=d.producer,t=d.trust,m=d.mechanismTrust;
  requireValue(d.schema==='workbench-native-geometry-admission-1'&&path.isAbsolute(d.assetRoot));
  requireValue(p?.buildScope==='NATIVE'&&hash(p.executableSha256)&&hash(p.sourceFingerprint)&&hash(p.identityReceiptSha256));
  requireValue(hash(t?.packageHash)&&hash(t.scientificGeometryHash)&&hash(t.sourceInputSha256)&&hash(m?.manifestSha256)&&hash(m.sourceInputSha256)&&hash(d.outerExportPackageHash));
  requireValue(path.isAbsolute(d.identityReceipt?.path)&&d.identityReceipt.sha256===p.identityReceiptSha256);
  requireValue(Number.isSafeInteger(d.identityReceipt.bytes)&&d.identityReceipt.bytes>0&&d.identityReceipt.bytes<=65536);
  const receiptRaw=await boundedRead(d.identityReceipt.path,65536,d.identityReceipt.bytes);
  requireValue(sha(receiptRaw)===p.identityReceiptSha256);
  const identity=JSON.parse(receiptRaw);
  requireValue(identity.sourceFingerprint===p.sourceFingerprint&&identity.geometry?.packageHash===t.packageHash&&identity.geometry.scientificGeometryHash===t.scientificGeometryHash&&identity.geometry.source?.inputSha256===t.sourceInputSha256&&identity.assembly?.sourceInputSha256===m.sourceInputSha256);
  requireValue(Array.isArray(d.files)&&d.files.length===geometryFiles.length);
  const specs=new Map();let total=0;
  for(const f of d.files){
    const maximum=f?.name?.endsWith('.json')?262144:16777216;
    requireValue(geometryFiles.includes(f?.name)&&!specs.has(f.name)&&hash(f.sha256)&&Number.isSafeInteger(f.bytes)&&f.bytes>0&&f.bytes<=maximum);
    total+=f.bytes;requireValue(total<=33554432);specs.set(f.name,f);
  }
  const root=await realpath(d.assetRoot),payloads=new Map();
  for(const name of geometryFiles){
    const resolved=await realpath(path.join(root,name));requireValue(within(root,resolved));
    const f=specs.get(name),raw=await boundedRead(resolved,f.bytes,f.bytes);
    requireValue(sha(raw)===f.sha256);payloads.set(name,raw);
  }
  const pack=JSON.parse(payloads.get('package.canonical.json'));
  requireValue(pack.schema==='studio-package-1'&&sha(payloads.get('package.canonical.json'),'studio-package-1')===t.packageHash);
  const {packageHash,...nativeManifest}=identity.geometry;
  requireValue(packageHash===t.packageHash&&isDeepStrictEqual(pack.manifest,nativeManifest)&&pack.manifest.solverReady===false&&pack.manifest.mapEligible===false&&pack.manifest.scientificValidation==='unvalidated');
  requireValue(Array.isArray(pack.files)&&pack.files.length===5);
  const members=new Set();
  for(const f of pack.files){const s=specs.get(f.path);requireValue(f.path!=='package.canonical.json'&&f.path!=='assembly-manifest.json'&&s&&!members.has(f.path)&&f.byteLength===s.bytes&&f.sha256===s.sha256);members.add(f.path);}
  for(const [name,domain,expected] of [
    ['scientific.canonical.json','studio-scientific-1',t.scientificGeometryHash],
    ['assembly.canonical.json','studio-assembly-1',identity.geometry.assemblyHash],
    ['appearance.canonical.json','studio-appearance-1',identity.geometry.appearanceHash],
  ])requireValue(sha(payloads.get(name),domain)===expected);
  const mechanism=JSON.parse(payloads.get('assembly-manifest.json'));
  requireValue(sha(payloads.get('assembly-manifest.json'))===m.manifestSha256&&isDeepStrictEqual(mechanism,identity.assembly)&&mechanism.solverReady===false&&mechanism.mapEligible===false&&mechanism.scientificValidation==='blocked');
  const bootstrap={schema:'workbench-native-geometry-1',baseUrl:geometryPrefix,trust:{packageHash:t.packageHash,scientificGeometryHash:t.scientificGeometryHash,sourceInputSha256:t.sourceInputSha256},
    mechanism:{url:geometryPrefix+'assembly-manifest.json',trust:{manifestSha256:m.manifestSha256,sourceInputSha256:m.sourceInputSha256}},
    producer:{buildScope:p.buildScope,executableSha256:p.executableSha256,sourceFingerprint:p.sourceFingerprint,identityReceiptSha256:p.identityReceiptSha256},
    nativePackageHash:t.packageHash,outerExportPackageHash:d.outerExportPackageHash,solverReady:false,mapEligible:false,scientificValidation:'unvalidated',mechanismScientificValidation:'blocked'};
  payloads.set('bootstrap.json',Buffer.from(JSON.stringify(bootstrap)));
  return payloads;
}

export async function createGeometryAssetDelivery({descriptorPath,descriptorSha256}={}){
  let payloads,reason='Native geometry admission not configured';
  if(descriptorPath||descriptorSha256){try{payloads=await admit(descriptorPath,descriptorSha256);}catch{reason='Native geometry admission refused';}}
  const serveGeometryAssets=function(req,res,url){
    if(!url.pathname.startsWith(geometryPrefix))return false;
    const name=url.pathname.slice(geometryPrefix.length);
    let status,body,type='application/json; charset=utf-8';
    if(req.url.includes('?')||req.url.includes('#')){status=403;body={error:'Geometry query denied'};}
    else if(req.method!=='GET'){status=405;body={error:'Method not allowed'};}
    else if(name!=='bootstrap.json'&&!geometryFiles.includes(name)){status=404;body={error:'Not found'};}
    else if(!payloads){status=503;body={error:reason};}
    else{status=200;body=payloads.get(name);type=name.endsWith('.json')?type:'application/octet-stream';}
    res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close'});
    res.end(Buffer.isBuffer(body)?body:JSON.stringify(body));return true;
  };
  // Display admission sees the same immutable buffers that this route serves.
  serveGeometryAssets.canonicalBody=payloads?Object.freeze({
    trust:Object.freeze(JSON.parse(payloads.get('bootstrap.json')).trust),
    files:Object.freeze(geometryFiles.filter(name=>name!=='assembly-manifest.json').map(name=>Object.freeze({name,bytes:payloads.get(name).length,sha256:sha(payloads.get(name))}))),
    geometryId:JSON.parse(payloads.get('package.canonical.json')).manifest.geometryId,
  }):null;
  return serveGeometryAssets;
}
