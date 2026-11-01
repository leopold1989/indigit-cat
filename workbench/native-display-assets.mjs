import {open,realpath} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import path from 'node:path';

export const displayPrefix='/assets/native-display/';
export const displayFiles=Object.freeze(['A/display.json','A/display.bin','B/display.json','B/display.bin']);
const sha=raw=>createHash('sha256').update(raw).digest('hex');
const hash=value=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
function requireValue(condition){if(!condition)throw Error('Native display admission refused');}
async function boundedRead(filename,maximum,expected){
  requireValue(Number.isSafeInteger(maximum)&&maximum>0);
  const file=await open(filename,'r');
  try{
    const stat=await file.stat();requireValue(stat.isFile()&&stat.size>0&&stat.size<=maximum&&(expected===undefined||stat.size===expected));
    const raw=Buffer.alloc(stat.size+1);let bytes=0;
    while(bytes<raw.length){const r=await file.read(raw,bytes,raw.length-bytes,bytes);if(!r.bytesRead)break;bytes+=r.bytesRead;}
    requireValue(bytes===stat.size);return raw.subarray(0,bytes);
  }finally{await file.close();}
}
async function member(root,name,maximum,spec){
  requireValue(typeof name==='string'&&!name.includes('\\')&&!name.split('/').some(p=>p==='..'||p==='')&&!path.isAbsolute(name));
  const resolved=await realpath(path.join(root,name)),relative=path.relative(root,resolved);
  requireValue(relative!==''&&relative!=='..'&&!relative.startsWith('..'+path.sep)&&!path.isAbsolute(relative));
  if(spec)requireValue(hash(spec.sha256)&&Number.isSafeInteger(spec.bytes)&&spec.bytes>0&&spec.bytes<=maximum);
  const raw=await boundedRead(resolved,maximum,spec?.bytes);if(spec)requireValue(sha(raw)===spec.sha256);return raw;
}
async function admit({descriptorPath,descriptorSha256,canonicalBody}){
  requireValue(canonicalBody&&path.isAbsolute(descriptorPath)&&hash(descriptorSha256));
  const descriptorRaw=await boundedRead(descriptorPath,65536);requireValue(sha(descriptorRaw)===descriptorSha256);
  const d=JSON.parse(descriptorRaw);requireValue(d.schema==='workbench-native-display-admission-1'&&path.isAbsolute(d.assetRoot));
  requireValue(isDeepStrictEqual(d.body,canonicalBody.trust));
  const root=await realpath(d.assetRoot),identityRaw=await member(root,'identity.json',65536,d.identity),identity=JSON.parse(identityRaw);
  requireValue(hash(identity.sourceInputSha256)&&identity.scientificStatus==='UNKNOWN');
  const p=d.producer;requireValue(p?.buildScope==='NATIVE'&&p.sourceInputSha256===identity.sourceInputSha256);
  for(const [name,expected] of [['vehicle_studio_display_export.exe',p.executableSha256],['vehicle_desktop.exe',p.qtExecutableSha256]]){
    const spec=identity.binaries?.[name];requireValue(spec?.sha256===expected&&hash(expected));await member(root,'bin/'+name,67108864,spec);
  }
  requireValue(Array.isArray(d.sourceFiles)&&d.sourceFiles.length>0&&d.sourceFiles.length<=32);
  const sources=new Map();let sourceBytes=0;
  for(const s of d.sourceFiles){requireValue(!sources.has(s.path));sourceBytes+=s.bytes;requireValue(sourceBytes<=8388608);await member(root,'source/'+s.path,4194304,s);sources.set(s.path,s.sha256);}
  const inputs=identity.sourceFingerprintInputPaths;requireValue(Array.isArray(inputs)&&inputs.length>0&&inputs.length<=32&&new Set(inputs).size===inputs.length&&inputs.every(n=>sources.has(n)));
  requireValue(sha(Buffer.from(inputs.map(n=>n+':'+sources.get(n)+';').join('')))===p.sourceInputSha256);
  const runtime=JSON.parse(await member(root,'qt-proof/native-start.json',65536,d.qtReceipt));
  requireValue(runtime.binarySha256===p.qtExecutableSha256&&runtime.sourceInputSha256===p.sourceInputSha256&&runtime.qtVersion==='6.8.3'&&runtime.compiler==='13.1.0');
  // These are actual Qt scientific sidecars, compared to current served buffers,
  // including their source/parameter lineage, not a claimed HTTP body hash.
  for(const f of canonicalBody.files)await member(root,'qt-proof/'+f.name,16777216,f);
  requireValue(Array.isArray(d.files)&&d.files.length===4);
  const specs=new Map();let total=0;
  for(const f of d.files){const maximum=f?.name?.endsWith('.json')?4194304:16777216;
    requireValue(displayFiles.includes(f?.name)&&!specs.has(f.name)&&hash(f.sha256)&&Number.isSafeInteger(f.bytes)&&f.bytes>0&&f.bytes<=maximum);
    total+=f.bytes;requireValue(total<=41943040);specs.set(f.name,f);
  }
  const payloads=new Map(),slots={};
  const {readNativeDisplay}=await import('./dist/display-loader.js');
  for(const slot of ['A','B']){
    for(const name of ['display.json','display.bin']){const key=slot+'/'+name;payloads.set(key,await member(root,'payload-'+slot+'/'+name,name.endsWith('.json')?4194304:16777216,specs.get(key)));}
    const trust=d[slot];requireValue(hash(trust?.manifestSha256)&&hash(trust.displayAssetHash)&&trust.sourceInputSha256===p.sourceInputSha256&&trust.manifestSha256===specs.get(slot+'/display.json').sha256);
    const packet=await readNativeDisplay(async name=>payloads.get(slot+'/'+name),trust);
    requireValue(packet.appearance===slot&&packet.engineeringBodyId===canonicalBody.geometryId&&packet.surface==='sculpted-scene'&&packet.object==='body');
    slots[slot]={baseUrl:displayPrefix+slot+'/',trust};
  }
  const a=JSON.parse(payloads.get('A/display.json')),b=JSON.parse(payloads.get('B/display.json'));
  requireValue(payloads.get('A/display.bin').equals(payloads.get('B/display.bin'))&&a.displayAssemblyHash===b.displayAssemblyHash);
  payloads.set('bootstrap.json',Buffer.from(JSON.stringify({schema:'workbench-native-display-1',...slots,body:canonicalBody.trust,
    producer:{...p,identityReceiptSha256:d.identity.sha256,qtReceiptSha256:d.qtReceipt.sha256},scientificStatus:'UNKNOWN',completeCollision:'UNKNOWN',sweepStatus:'UNKNOWN',solverReady:false,mapEligible:false})));
  return payloads;
}
export async function createNativeDisplayAssetDelivery(options={}){
  let payloads,reason='Native display admission not configured';
  if(options.descriptorPath||options.descriptorSha256){try{payloads=await admit(options);}catch{reason='Native display admission refused';}}
  return function serveNativeDisplay(req,res,url){
    if(!url.pathname.startsWith(displayPrefix))return false;
    const name=url.pathname.slice(displayPrefix.length);let status,body,type='application/json; charset=utf-8';
    if(req.url.includes('?')||req.url.includes('#')){status=403;body={error:'Display query denied'};}
    else if(req.method!=='GET'){status=405;body={error:'Method not allowed'};}
    else if(name!=='bootstrap.json'&&!displayFiles.includes(name)){status=404;body={error:'Not found'};}
    else if(!payloads){status=503;body={error:reason};}
    else{status=200;body=payloads.get(name);if(name.endsWith('.bin'))type='application/octet-stream';}
    res.writeHead(status,{'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close'});res.end(Buffer.isBuffer(body)?body:JSON.stringify(body));return true;
  };
}
