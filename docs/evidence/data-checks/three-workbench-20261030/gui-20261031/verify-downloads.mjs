// Source-only audit of GUI-downloaded files. Does not drive a browser or call a service.
// Run: node <this-file>; writes only downloaded-data-audit.json beside this script.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile, writeFile, stat} from 'node:fs/promises';
import {dirname, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';

const scriptPath=fileURLToPath(import.meta.url);
const evidenceDir=dirname(scriptPath);
const repository=resolve(evidenceDir,'../../vehicle-three-workbench');
const outputPath=resolve(evidenceDir,'downloaded-data-audit.json');
const uiDiffBase='eab609c66febc86e5ef63a4740dfd2785823e5e7';
const finalSourceCandidate='4c1a971fb8a82b4baf4fe18b08541ff362661b9a';
const hash=bytes=>createHash('sha256').update(bytes).digest('hex');
function canonical(v){
  if(v===null||typeof v==='string'||typeof v==='boolean')return JSON.stringify(v);
  if(typeof v==='number'){assert.ok(Number.isFinite(v),'canonical number must be finite');return JSON.stringify(v);}
  if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
  assert.equal(typeof v,'object','canonical input type');
  return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
}
function git(args){
  const r=spawnSync('git',args,{cwd:repository,encoding:'utf8',maxBuffer:4*1024*1024});
  assert.equal(r.status,0,JSON.stringify({args,status:r.status,stderr:r.stderr}));
  return r.stdout;
}
const startedAt=new Date().toISOString();
const captured=new Map();
const results=[];
async function check(name,work){
  const start=performance.now();
  try{
    const details=await work();
    if(details?.optionalAbsent)return;
    if(details?.skipReason){results.push({name,status:'skipped',reason:details.skipReason});return;}
    results.push({name,status:'passed',elapsedMs:performance.now()-start,...details});
  }catch(error){
    results.push({name,status:'failed',elapsedMs:performance.now()-start,error:error instanceof Error?error.message:String(error)});
  }
}
async function capture(name,optional=false){
  const path=resolve(evidenceDir,name);
  try{
    const before=await stat(path),bytes=await readFile(path),after=await stat(path);
    assert.equal(after.size,before.size,name+' size changed during read');
    assert.equal(after.mtimeMs,before.mtimeMs,name+' modified during read');
    const item={path,bytes,text:bytes.toString('utf8'),sha256:hash(bytes),sizeBytes:bytes.length,lastModifiedUtc:after.mtime.toISOString()};
    captured.set(name,item);return item;
  }catch(error){
    if(optional&&error.code==='ENOENT'){
      results.push({name:'optional input '+name,status:'skipped',reason:'File absent at audit time; no waiting and no substituted data.'});
      return null;
    }
    throw error;
  }
}
const expectedFile=await capture('expected.json');
const expected=JSON.parse(expectedFile.text);
const model=await import(pathToFileURL(resolve(repository,'workbench/src/model.ts')).href);
const records=await import(pathToFileURL(resolve(repository,'workbench/src/records.ts')).href);
const fields=Object.keys(records.UNITS).sort();
const cachedReferences=new Map();
function reference(config){
  const key=canonical(config);
  if(!cachedReferences.has(key))cachedReferences.set(key,model.simulate(config));
  return cachedReferences.get(key);
}
function compareSamples(actual,wanted,label,{prefix=false,tolerance=0}={}){
  assert.ok(Array.isArray(actual),label+' actual samples');
  if(prefix)assert.ok(actual.length>=1&&actual.length<wanted.length,label+' strict complete prefix');
  else assert.equal(actual.length,wanted.length,label+' sample count');
  let values=0,differentValues=0,maxAbsoluteDifference=0,maxScaledDifference=0,worst=null;
  for(let i=0;i<actual.length;i++){
    assert.deepEqual(Object.keys(actual[i]).sort(),['A','B'],label+' paired keys '+i);
    for(const id of ['A','B']){
      assert.deepEqual(Object.keys(actual[i][id]).sort(),fields,label+' sample fields '+i+'/'+id);
      for(const key of fields){
        const a=actual[i][id][key],b=wanted[i][id][key];
        assert.equal(typeof a,'number');assert.ok(Number.isFinite(a));
        const absolute=Math.abs(a-b);
        const scale=key==='energyResidual'?Math.max(1,...['driveEnergy','dragEnergy','rollingEnergy','gradeEnergy'].map(k=>Math.abs(wanted[i][id][k]))):Math.max(1,Math.abs(b));
        const scaled=absolute/scale;
        values++;if(a!==b)differentValues++;
        if(absolute>maxAbsoluteDifference)maxAbsoluteDifference=absolute;
        if(scaled>maxScaledDifference){maxScaledDifference=scaled;worst={index:i,vehicle:id,field:key,actual:a,reference:b,absoluteDifference:absolute,scale};}
      }
    }
  }
  assert.ok(maxScaledDifference<=tolerance,label+' numerical mismatch: '+JSON.stringify(worst));
  return {pairs:actual.length,fieldsPerVehicle:fields.length,comparedValues:values,differentValues,exactlyEqual:differentValues===0,tolerance,maxAbsoluteDifference,maxScaledDifference,worst};
}
const payloads=new Map();
const envelopes=new Map();
const definitions=[
  ['default.workbench.json','default30s','completed',false],
  ['power120.workbench.json','Bpower120000W30s','completed',false],
  ['power120-repeat.workbench.json','Bpower120000W30s','completed',false],
  ['cancelled.workbench.json','Bpower120000W30s','cancelled',false],
  ['preserved-20261030.workbench.json','default30s','completed',false],
  ['final-equal.workbench.json',null,'completed',true],
  ['final-power120.workbench.json','Bpower120000W30s','completed',true],
  ['final-default.workbench.json','default30s','completed',true],
  ['final-default-repeat.workbench.json','default30s','completed',true]
];
for(const [name,caseName,completion,optional] of definitions){
  await check('envelope '+name,async()=>{
    const file=await capture(name,optional);if(!file)return {optionalAbsent:true};
    const envelope=JSON.parse(file.text),p=JSON.parse(envelope.payloadJson);
    assert.equal(hash(envelope.payloadJson),envelope.sha256,'payload SHA-256');
    assert.equal(canonical(p),envelope.payloadJson,'canonical payload bytes');
    assert.equal(hash(canonical(p.config)),p.configHash,'canonical config SHA-256');
    assert.equal(p.completion,completion);
    const fresh=await records.inspectEnvelope(envelope);
    assert.equal(fresh.verdict.status,completion==='cancelled'?'quarantined':'accepted','fresh local contract check');
    assert.ok(fresh.verdict.checks.every(c=>c.passed));
    const sourceSamples=reference(p.config);
    const comparison=compareSamples(p.samples,sourceSamples,name,{prefix:completion==='cancelled'});
    const samplesHash=hash(canonical(p.samples));
    let frozenExpected=null;
    if(caseName){
      const exp=expected.cases[caseName];
      assert.equal(canonical(p.config),exp.canonicalConfig,'independent expected inputs');
      assert.equal(p.configHash,exp.configHash,'expected config hash');
      assert.equal(hash(canonical(sourceSamples)),exp.canonicalSamplesSha256,'expected full source trajectory hash');
      if(completion==='completed'){
        assert.equal(samplesHash,exp.canonicalSamplesSha256,'downloaded samples match frozen expectations');
        assert.equal(canonical(p.samples.at(-1)),canonical(exp.sourceFinal),'all final fields match source oracle');
        assert.equal(canonical(p.samples.at(-1)),canonical(exp.independentPythonFinal),'all final fields match independent Python oracle');
      }
      frozenExpected={case:caseName,configHash:exp.configHash,fullTrajectorySamplesSha256:exp.canonicalSamplesSha256,scope:completion==='cancelled'?'Exact prefix of current TS full trajectory whose hash matches independently recorded expectation':'Exact full trajectory hash plus all final fields match expected.json'};
    }
    if(name==='final-equal.workbench.json'){
      assert.equal(canonical(p.config.A),canonical(p.config.B),'final A/B configurations equal');
      for(const pair of p.samples)assert.equal(canonical(pair.A),canonical(pair.B),'final A/B every field equal');
    }
    payloads.set(name,p);envelopes.set(name,envelope);
    return {file:{path:file.path,bytes:file.sizeBytes,sha256:file.sha256},runId:p.runId,createdAt:p.createdAt,completion:p.completion,configHash:p.configHash,payloadSha256:envelope.sha256,canonicalSamplesSha256:samplesHash,pairs:p.samples.length,lastTime:p.samples.at(-1).A.t,final:p.samples.at(-1),comparison,frozenExpected,freshLocalVerdict:fresh.verdict,recordedHistoricalReview:{status:envelope.review?.status??null,maxReferenceError:envelope.review?.maxReferenceError??null,trustedForAcceptance:false}};
  });
}
await check('repeat power120 has distinct identity and identical samples',async()=>{
  const a=payloads.get('power120.workbench.json'),b=payloads.get('power120-repeat.workbench.json');
  assert.ok(a&&b,'both power downloads audited');assert.notEqual(a.runId,b.runId);
  assert.equal(a.configHash,b.configHash);assert.equal(canonical(a.config),canonical(b.config));
  const comparison=compareSamples(a.samples,b.samples,'repeat equality');
  assert.notEqual(envelopes.get('power120.workbench.json').sha256,envelopes.get('power120-repeat.workbench.json').sha256);
  return {runIds:[a.runId,b.runId],configHash:a.configHash,comparison,envelopeHashesDiffer:true};
});
await check('preserved old default has identical numerical samples',async()=>{
  const a=payloads.get('default.workbench.json'),b=payloads.get('preserved-20261030.workbench.json');
  assert.ok(a&&b,'both default downloads audited');assert.notEqual(a.runId,b.runId);
  assert.equal(a.configHash,b.configHash);assert.equal(canonical(a.config),canonical(b.config));
  return {runIds:[a.runId,b.runId],createdAt:[a.createdAt,b.createdAt],configHash:a.configHash,comparison:compareSamples(a.samples,b.samples,'old default equality'),historicalReviewNotUsed:true};
});
await check('power-only edit preserves A and cancelled prefix',async()=>{
  const baseline=payloads.get('default.workbench.json'),power=payloads.get('power120.workbench.json'),cancelled=payloads.get('cancelled.workbench.json');
  assert.ok(baseline&&power&&cancelled);
  const modified=structuredClone(baseline.config);modified.B.power=120000;
  assert.equal(canonical(modified),canonical(power.config));
  assert.equal(canonical(baseline.samples.map(p=>p.A)),canonical(power.samples.map(p=>p.A)));
  assert.equal(canonical(cancelled.config),canonical(power.config));
  const prefix=compareSamples(cancelled.samples,power.samples,'cancelled vs complete actual download',{prefix:true});
  return {onlyChangedInput:'B.power 180000 -> 120000 W',unchangedATrajectory:true,cancelledPrefix:prefix};
});
for(const [finalName,earlierName] of [
  ['final-power120.workbench.json','power120.workbench.json'],
  ['final-default.workbench.json','default.workbench.json'],
  ['final-default-repeat.workbench.json','default.workbench.json']
])await check('final candidate matches earlier numeric download '+finalName,async()=>{
  if(!captured.has(finalName))return {skipReason:finalName+' absent at audit time; no waiting or substituted data.'};
  const final=payloads.get(finalName),earlier=payloads.get(earlierName);
  assert.ok(final&&earlier,'both envelopes passed their own complete audits');
  assert.equal(final.configHash,earlier.configHash);
  assert.equal(canonical(final.config),canonical(earlier.config));
  return {finalSourceCandidate,files:[finalName,earlierName],runIds:[final.runId,earlier.runId],configHash:final.configHash,comparison:compareSamples(final.samples,earlier.samples,finalName+' vs '+earlierName)};
});
await check('two final default runs have distinct runIds and identical samples',async()=>{
  const names=['final-default.workbench.json','final-default-repeat.workbench.json'];
  if(names.some(name=>!captured.has(name)))return {skipReason:'At least one final default download absent at audit time; no waiting or substituted data.'};
  const a=payloads.get(names[0]),b=payloads.get(names[1]);assert.ok(a&&b);
  assert.notEqual(a.runId,b.runId,'independent final default run identity');
  assert.notEqual(envelopes.get(names[0]).sha256,envelopes.get(names[1]).sha256,'independent envelope identity');
  assert.equal(a.configHash,b.configHash);assert.equal(canonical(a.config),canonical(b.config));
  return {finalSourceCandidate,files:names,runIds:[a.runId,b.runId],configHash:a.configHash,envelopeHashesDiffer:true,comparison:compareSamples(a.samples,b.samples,'two final default runs')};
});

function csvLines(text){
  assert.ok(!text.includes('\r')||!text.replaceAll('\r\n','').includes('\r'),'no lone CR separators');
  assert.ok(text.endsWith('\n'),'CSV trailing newline');
  return text.replaceAll('\r\n','\n').slice(0,-1).split('\n');
}
function close(a,b,label,tolerance=1e-12){
  assert.ok(Number.isFinite(a)&&Number.isFinite(b),label+' finite values');
  const diff=Math.abs(a-b),scaled=diff/Math.max(1,Math.abs(b));
  assert.ok(scaled<=tolerance,label+': '+a+' != '+b);
  return {absoluteDifference:diff,scaledDifference:scaled};
}
await check('wind-default CSV complete scan and square scaling',async()=>{
  const file=await capture('wind-default.csv'),lines=csvLines(file.text);
  assert.equal(lines.length,85,'three header lines plus 82 data rows');
  assert.equal(lines[2],'airSpeed[m/s],vehicle,dynamicPressure[Pa],drag[N],downforce[N],equivalentCdA[m^2],totalMass[kg]');
  assert.ok(lines[0].includes('type=steady-aero-scan;input=assumed;output=estimated;scientificStatus=unvalidated;'));
  assert.ok(lines[0].includes('headwind_override=0;not_CFD'));
  assert.ok(lines[1].startsWith('# frozen_config='));
  const configText=lines[1].slice('# frozen_config='.length),config=JSON.parse(configText);
  assert.equal(canonical(config),configText);const configHash=hash(configText);
  assert.ok(lines[0].includes('configSha256='+configHash+';'));
  assert.equal(configHash,expected.cases.default30s.configHash);
  const windConfig=structuredClone(config);windConfig.headwind=0;
  const rows=[];let maxAbsoluteDifference=0,maxScaledDifference=0;
  for(let i=0;i<82;i++){
    const cols=lines[i+3].split(',');assert.equal(cols.length,7);
    const speed=2*Math.floor(i/2),id=i%2===0?'A':'B';
    assert.equal(Number(cols[0]),speed);assert.equal(cols[1],id);
    const actual=cols.slice(2).map(Number),aero=model.aeroForces(windConfig,windConfig[id],speed);
    const wanted=[.5*config.density*speed*speed,aero.drag,aero.downforce,aero.cdA,model.vehicleMass(config[id])];
    for(let k=0;k<actual.length;k++){
      const difference=close(actual[k],wanted[k],i+'/'+id+'/'+k,0);
      maxAbsoluteDifference=Math.max(maxAbsoluteDifference,difference.absoluteDifference);maxScaledDifference=Math.max(maxScaledDifference,difference.scaledDifference);
    }
    rows.push({speedMps:speed,vehicle:id,qPa:actual[0],dragN:actual[1],downforceN:actual[2],cdAM2:actual[3],massKg:actual[4]});
  }
  const selected=rows.filter(r=>[0,30,60].includes(r.speedMps));
  for(const row of selected){
    const exp=expected.windTunnel.find(r=>r.windSpeedMps===row.speedMps);
    for(const [a,b,key] of [[row.qPa,exp.qPa,'q'],[row.dragN,exp[row.vehicle].drag,'drag'],[row.downforceN,exp[row.vehicle].downforce,'downforce'],[row.cdAM2,exp[row.vehicle].cdA,'CdA']])close(a,b,'expected '+row.speedMps+'/'+row.vehicle+'/'+key,0);
  }
  const scaling={};
  for(const id of ['A','B']){
    const zero=rows.find(r=>r.vehicle===id&&r.speedMps===0),low=rows.find(r=>r.vehicle===id&&r.speedMps===30),high=rows.find(r=>r.vehicle===id&&r.speedMps===60);
    assert.equal(zero.qPa,0);assert.equal(zero.dragN,0);assert.equal(zero.downforceN,0);
    for(const row of rows.filter(r=>r.vehicle===id)){
      assert.equal(row.cdAM2,zero.cdAM2);assert.equal(row.massKg,zero.massKg);
      close(row.qPa,low.qPa*(row.speedMps/30)**2,'q square '+id+'/'+row.speedMps);
      close(row.dragN,low.dragN*(row.speedMps/30)**2,'drag square '+id+'/'+row.speedMps);
      close(row.downforceN,low.downforceN*(row.speedMps/30)**2,'downforce square '+id+'/'+row.speedMps);
    }
    assert.equal(high.qPa/low.qPa,4);assert.equal(high.dragN/low.dragN,4);
    if(id==='B')assert.equal(high.downforceN/low.downforceN,4);
    else assert.ok(rows.filter(r=>r.vehicle===id).every(r=>r.downforceN===0));
    scaling[id]={q60over30:high.qPa/low.qPa,drag60over30:high.dragN/low.dragN,downforce60over30:id==='A'?null:high.downforceN/low.downforceN,cdAConstant:true,massConstant:true};
  }
  return {file:{path:file.path,bytes:file.sizeBytes,sha256:file.sha256},configHash,headerLines:3,dataRows:82,speedStart:0,speedEnd:80,speedStep:2,exactSourceComparison:{maxAbsoluteDifference,maxScaledDifference},selectedRows:selected,scaling,zeroADownforceRatio:'undefined; all A downforce values are zero',notCFD:true};
});
await check('final wind CSV equals earlier audited scan byte for byte',async()=>{
  const file=await capture('final-wind-default.csv',true);if(!file)return {optionalAbsent:true};
  const earlier=captured.get('wind-default.csv');assert.ok(earlier,'earlier wind CSV captured');
  assert.ok(file.bytes.equals(earlier.bytes),'all bytes, headers, frozen config, and 82 scan rows identical');
  const earlierCheck=results.find(r=>r.name==='wind-default CSV complete scan and square scaling');
  assert.equal(earlierCheck?.status,'passed','earlier identical scan passed full numeric and square-scaling audit');
  return {finalSourceCandidate,file:{path:file.path,bytes:file.sizeBytes,sha256:file.sha256},earlierFile:{path:earlier.path,sha256:earlier.sha256},byteIdentical:true,dataRows:82,configHash:earlierCheck.configHash,numericAndScalingCheck:earlierCheck.name};
});

await check('final samples CSV metadata and every exported numeric cell',async()=>{
  const file=await capture('final-samples.csv',true);if(!file)return {optionalAbsent:true};
  const p=payloads.get('final-equal.workbench.json');assert.ok(p,'matching final equal envelope available and audited');
  const lines=csvLines(file.text),keys=Object.keys(records.UNITS);
  const expectedHeader='# schema='+p.schema+';model='+p.model+';runId='+p.runId+';configSha256='+p.configHash+';scientificStatus=unvalidated;completion='+p.completion;
  assert.equal(lines[0],expectedHeader);
  assert.equal(lines[1],['vehicle',...keys.map(k=>k+'['+records.UNITS[k]+']')].join(','));
  assert.equal(lines.length,2+2*p.samples.length);
  let comparedValues=0,maxAbsoluteDifference=0,maxScaledDifference=0,differentRoundedValues=0;
  for(let i=0;i<p.samples.length;i++)for(const [offset,id] of ['A','B'].entries()){
    const cols=lines[2+2*i+offset].split(',');assert.equal(cols.length,keys.length+1);assert.equal(cols[0],id);
    for(let k=0;k<keys.length;k++){
      const raw=p.samples[i][id][keys[k]],text=cols[k+1];
      assert.equal(text,raw.toPrecision(16),'CSV serialization '+i+'/'+id+'/'+keys[k]);
      const parsed=Number(text),difference=close(parsed,raw,'CSV numeric '+i+'/'+id+'/'+keys[k],1e-14);
      comparedValues++;if(parsed!==raw)differentRoundedValues++;
      maxAbsoluteDifference=Math.max(maxAbsoluteDifference,difference.absoluteDifference);maxScaledDifference=Math.max(maxScaledDifference,difference.scaledDifference);
    }
  }
  assert.equal(file.text,records.toCsv(p),'exact current serializer bytes');
  return {file:{path:file.path,bytes:file.sizeBytes,sha256:file.sha256},runId:p.runId,configHash:p.configHash,headerLines:2,dataRows:2*p.samples.length,comparedValues,exactSerializerBytes:true,differentRoundedValues,maxAbsoluteDifference,maxScaledDifference,rounding:'CSV preserves exactly toPrecision(16) strings; numerical comparisons allow 1e-14 relative to max(1,abs(reference)).'};
});

const sourceIdentity={};
for(const name of ['src/main.ts','style.css','src/model.ts','src/records.ts','src/solver-worker.ts','reference.py','src/renderer.ts','server.mjs'])sourceIdentity[name]=hash(await readFile(resolve(repository,'workbench',name)));
const head=git(['rev-parse','HEAD']).trim();
const status=git(['status','--short']);
const uiDiff=git(['diff',uiDiffBase,'--','workbench/src/main.ts','workbench/style.css']);
await check('final UI diff leaves numerical source unchanged',async()=>{
  const coreNames=['src/model.ts','src/records.ts','src/solver-worker.ts','reference.py'];
  for(const name of coreNames)assert.equal(sourceIdentity[name],expected.repository.sourceSha256[name],name+' SHA unchanged since expected oracle');
  const diff=git(['diff',uiDiffBase,'--',...coreNames.map(n=>'workbench/'+n),'workbench/src/renderer.ts','workbench/server.mjs']);
  assert.equal(diff,'','no source delta in model/record/worker/reference/renderer/server');
  const candidateDiff=git(['diff',finalSourceCandidate,'--','workbench']);
  assert.equal(candidateDiff,'','current workbench matches committed final source candidate');
  const changedNames=git(['diff','--name-only',uiDiffBase,'--','workbench']).trim().split('\n').sort();
  assert.deepEqual(changedNames,['workbench/src/main.ts','workbench/style.css']);
  const numericDiff=git(['diff','--numstat',uiDiffBase,'--','workbench']).trim().split('\n');
  assert.deepEqual(numericDiff,['2\t2\tworkbench/src/main.ts','1\t1\tworkbench/style.css'],'exactly three added and three removed UI lines');
  assert.ok(uiDiff.length>0,'fixed pre-UI baseline retains committed UI diff');
  const main=await readFile(resolve(repository,'workbench/src/main.ts'),'utf8');
  assert.ok(main.includes("selected=item;phase=item.verdict.status==='rejected'?'error':item.payload?.completion==='cancelled'?'cancelled':'completed';cursor="),'record selection phase synchronization');
  assert.ok(main.includes("el.addEventListener('click',()=>{stopPlayback();mode=el.dataset.mode as Mode;"),'mode switch stops playback');
  return {implementationBase:uiDiffBase,finalSourceCandidate,currentWorkbenchMatchesFinalCommit:true,changedFiles:changedNames,numstat:numericDiff,coreSourceHashesUnchanged:true,uiDiffSha256:hash(uiDiff),sourceReview:{selectionPhase:'main.ts:131 synchronizes phase to selected record, using the existing ingest mapping',modePlayback:'main.ts:192 stops recorded playback before mode changes; does not pause the solver Worker',mobileLayout:'style.css max-width:760px shows telemetry and lays out two metric columns',numericOrChartCalculationChanges:false,existingWordingIssue:'A completed record quarantined because Python is unavailable is described as a partial record when reselected; it remains quarantined, not accepted.'}};
});
await check('all audited input files remained unchanged during audit',async()=>{
  for(const [name,item] of captured)assert.equal(hash(await readFile(item.path)),item.sha256,name+' changed after read');
  return {files:captured.size};
});
const summary={passed:results.filter(r=>r.status==='passed').length,failed:results.filter(r=>r.status==='failed').length,skipped:results.filter(r=>r.status==='skipped').length};
const report={schema:'gui-download-file-audit-1',startedAt,finishedAt:new Date().toISOString(),status:summary.failed?'failed':'passed',scope:'Read-only audits of files copied from actual GUI downloads, numerical replay from current TypeScript source, frozen expectation comparisons, and source diff inspection. This script does not prove browser button, picker, visualization, or layout behavior and does not replace GUI evidence.',scientificStatus:'unvalidated',independence:'Independent SHA-256/canonicalization and full-field comparisons; frozen expected.json includes the separately implemented Python oracle. Same-family file/source audit is not cross-family scientific review.',execution:{command:[process.execPath,scriptPath],reproduce:'node "'+scriptPath+'"',cwd:process.cwd(),nodeVersion:process.version,scriptSha256:hash(await readFile(scriptPath)),outputPath,exitCode:summary.failed?1:0,networkCalls:0,browserInteractions:0,serviceOperations:0},repository:{path:repository,head,finalSourceCandidate,uiDiffBase,statusShort:status,sourceSha256:sourceIdentity,uiDiff,uiDiffSha256:hash(uiDiff)},inputs:Object.fromEntries([...captured].map(([name,item])=>[name,{path:item.path,bytes:item.sizeBytes,sha256:item.sha256,lastModifiedUtc:item.lastModifiedUtc}])),summary,results};
await writeFile(outputPath,JSON.stringify(report,null,2)+'\n','utf8');
console.log(JSON.stringify({outputPath,outputSha256:hash(await readFile(outputPath)),scriptSha256:report.execution.scriptSha256,status:report.status,summary,checks:results.map(({name,status,error})=>({name,status,...(error?{error}:{})})),inputSha256:Object.fromEntries([...captured].map(([name,item])=>[name,item.sha256]))},null,2));
process.exitCode=summary.failed?1:0;
