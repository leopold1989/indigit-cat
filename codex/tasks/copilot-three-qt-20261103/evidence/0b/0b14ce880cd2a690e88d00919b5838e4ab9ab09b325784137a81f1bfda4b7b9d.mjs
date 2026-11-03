import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
process.env.TASK15_ADAPTER_SOURCE_UNIT='1';process.env.TASK14_15_ROOT="C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench";
const a=await import("file:///C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/revision-03/corrections-01/candidate/workbench/tests/native-ui-integration.browser.test.mjs");
const root="C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench",out="C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/revision-03/corrections-01/pure-v2",candidate="C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/revision-03/corrections-01/candidate";
const sha=b=>createHash('sha256').update(b).digest('hex');
const rows=JSON.parse(await readFile(root+'/.omo/evidence/three-qt-full/core-20261102T065702Z/task-15/original-row-scope.json')).rows;
const labels=['extended-ice','extended-ev','legacy-ice','legacy-ev','dynamic-bsfc','dynamic-rate'];
const docs={},slots=[],checks=[];
const cell={available:'false',text:'unavailable: pure contract fixture only',outputs:[]};
const boundary=(id,domain,scenario)=>({rowId:id,runId:'pure_'+(scenario??'shared'),generation:1,acceptedStep:2,...(scenario?{scenario}:{domain})});
const snapshot={runId:'pure_shared',job:{generation:1,acceptedStep:2,committedStep:2},posts:0,rows:rows.map(row=>({id:row.id,editable:0,cells:[structuredClone(cell),structuredClone(cell)]}))};
for(const row of rows){
  const file=out+'/virtual/'+row.id+'.json',scenarios=labels.map(label=>({label,runId:'pure_'+label,generation:1,acceptedStep:2,model:label.split('-')[0],modelApplicable:row.models.includes('presentation')||row.models.includes(label.split('-')[0]),observed:{id:row.id,cells:[structuredClone(cell),structuredClone(cell)]},host:{unitFixtureOnly:true}}));
  const names=scenarios.map(s=>row.id+': '+s.label+' measured-row-contract');
  for(const [index,name]of names.entries())checks.push({name,passed:true,observed:2,expected:2,boundary:boundary(row.id,null,scenarios[index].label)});
  docs[file]={id:row.id,domain:'happy',feature:row.feature,source:row.source,scenario:'six case pure contract fixture',invocation:'pure-check-only',scenarios,domains:[],assertionNames:names};
  slots.push({id:row.id,domain:'happy',scenario:docs[file].scenario,invocation:docs[file].invocation,binaryObservable:scenarios,assertionNames:names,artifact:{path:file},passed:true});
  for(const domain of row.rejectionDomains){
    if(domain==='model-availability'){
      const name=row.id+': model-availability measured-cell-contract',s=scenarios[0],entry={id:row.id,domain,scenario:'pure unsupported side',invocation:'pure-check-only',binaryObservable:{rowId:row.id,runId:s.runId,generation:1,acceptedStep:2,cell:structuredClone(cell)},assertionNames:[name],passed:true};
      docs[file].domains.push(entry);checks.push({name,passed:true,observed:true,expected:true,boundary:{rowId:row.id,runId:s.runId,generation:1,acceptedStep:2,domain}});slots.push({...entry,artifact:{path:file}});
    }else{
      const domainFile=out+'/virtual/domain-'+domain+'.json';docs[domainFile]??={domain,scenario:'pure '+domain+' boundary contract',before:structuredClone(snapshot),after:structuredClone(snapshot),rows:[]};
      const old=snapshot.rows.find(r=>r.id===row.id),names=['retained actual numeric/null outputs','frozen/read-only output cannot edit solver inputs','invalid/display event retains native identity/time/sequence','no mutation request'].map(label=>row.id+': '+domain+' '+label);
      const observed={before:structuredClone(old),after:structuredClone(old),runId:snapshot.runId,boundary:structuredClone(snapshot.job)};
      const entry={id:row.id,domain,scenario:docs[domainFile].scenario,invocation:'pure-check-only',binaryObservable:observed,assertionNames:names,passed:true};
      docs[domainFile].rows.push(entry);const values=[[[],[]],0,snapshot.job,0];for(const [index,name]of names.entries())checks.push({name,passed:true,observed:structuredClone(values[index]),expected:structuredClone(values[index]),boundary:boundary(row.id,domain)});
      slots.push({...entry,artifact:{path:domainFile}});
    }
  }
}
function pack(value){const artifacts=new Map(Object.entries(value.docs).map(([file,doc])=>[file,Buffer.from(JSON.stringify(doc))]));for(const slot of value.slots){const bytes=artifacts.get(slot.artifact.path);Object.assign(slot.artifact,{bytes:bytes.length,sha256:sha(bytes)});}return artifacts;}
const fixture={docs,slots,checks};pack(fixture);await writeFile(out+'/contract-fixture.json',JSON.stringify({scope:{rows},...fixture}));
const verify=value=>a.verifyDomainLedger(rows,value.slots,value.checks,pack(value));
test('actual per-row/domain content contract accepts a fully bound pure fixture',()=>assert.deepEqual(verify(structuredClone(fixture)),{rows:157,rejectionDomains:376,totalSlots:533}));
const reject=(name,mutate)=>test(name,()=>{const value=structuredClone(fixture);mutate(value);assert.throws(()=>verify(value));});
reject('blanket fixture:true artifact cannot prove all533 slots',v=>{for(const file of Object.keys(v.docs))v.docs[file]={fixture:true};});
reject('reusing a valid happy row artifact for another row is rejected',v=>{const happy=v.slots.filter(s=>s.domain==='happy');happy[1].artifact.path=happy[0].artifact.path;});
reject('swapped observed row identity is rejected even with refreshed artifact hash',v=>{v.docs[v.slots[0].artifact.path].scenarios[0].observed.id='QTP-other';});
reject('ledger scenario cannot differ from the actual artifact scenario',v=>{v.slots[0].scenario='invented';});
reject('ledger boundary cannot differ from the actual row observation',v=>{v.slots[0].binaryObservable[0].acceptedStep=99;});
reject('required assertion cannot be borrowed from another boundary',v=>{v.checks[0].boundary.acceptedStep=99;});
reject('missing assertion for one model scenario is rejected',v=>{const doc=v.docs[v.slots[0].artifact.path];doc.assertionNames.pop();v.slots[0].assertionNames=[...doc.assertionNames];});
reject('same count domain key substitution is rejected',v=>{v.slots[1].domain='invented';});
reject('model availability must contain the measured unavailable cell',v=>{const slot=v.slots.find(s=>s.domain==='model-availability');v.docs[slot.artifact.path].domains[0].binaryObservable.cell={available:'true',text:'0',outputs:[]};});
reject('shared rejection artifact must contain its exact row observation',v=>{const slot=v.slots.find(s=>s.domain==='input-range');const doc=v.docs[slot.artifact.path];doc.rows[0].binaryObservable.after.id='QTP-other';});
reject('shared rejection names must measure the captured values',v=>{const slot=v.slots.find(s=>s.domain==='input-range');const check=v.checks.find(c=>c.name===slot.assertionNames.at(-1));check.observed=check.expected=100;});
const state=()=>({entries:[],bytes:0,identityBytes:0,lastIdentity:null,incomplete:null,maxCount:2048,maxBytes:8*1024*1024});
const observed={runId:'r',generation:1,step:2,sequence:3,sides:[{id:'A',motion:{timeS:2,speedMps:5}}],deliveryEvidence:{held:[],negative:[]}};
test('new object copies of one byte-identical observation do not consume the cap',()=>{const s=state();for(let i=0;i<3000;i++)a.recordShippingObservation(s,structuredClone(observed),{side:'A',channel:'speed',value:5});assert.equal(s.entries.length,1);assert.equal(s.incomplete,null);});
test('same-step changed channel content is retained',()=>{const s=state();a.recordShippingObservation(s,observed,{speed:5});a.recordShippingObservation(s,observed,{speed:6});assert.equal(s.entries.length,2);});
test('stale A after changed B is retained rather than globally deduplicated',()=>{const s=state();for(const speed of [5,6,5])a.recordShippingObservation(s,observed,{speed});assert.equal(s.entries.length,3);});
test('negative-zero channel change is not hidden',()=>{const s=state();a.recordShippingObservation(s,observed,{value:-0});a.recordShippingObservation(s,observed,{value:0});assert.equal(s.entries.length,2);});
test('negative/stale delivery evidence changes are retained at the same step',()=>{const s=state();a.recordShippingObservation(s,observed,{speed:5});const changed=structuredClone(observed);changed.deliveryEvidence.negative.push({id:'fault1'});a.recordShippingObservation(s,changed,{speed:5});assert.equal(s.entries.length,2);});
test('2048 distinct observation limit remains enforced',()=>{const s=state();for(let i=0;i<2049;i++)a.recordShippingObservation(s,{...observed,step:i},{value:i});assert.equal(s.entries.length,2048);assert.ok(s.incomplete);});
test('8MiB charge includes retained identity bytes and cannot overflow',()=>{const s=state();a.recordShippingObservation(s,observed,{value:'x'.repeat(8*1024*1024)});assert.equal(s.entries.length,0);assert.ok(s.incomplete);assert.ok(s.bytes<=s.maxBytes);});
const hashes={};for(const name of ['tools/three_qa.py','tools/three_qa_native_ui.py','workbench/tests/native-ui-integration.browser.test.mjs'])hashes[name]=sha(await readFile(candidate+'/'+name));
const context={firstClock:'2026-11-03T09:14:37.158Z',deadline:'2026-11-03T13:14:37.158Z',candidate:{sources:hashes}};
test('source gate accepts only the current exact source hash set',()=>assert.deepEqual(a.validateSourceGate(context,{verdict:'SOURCE_APPROVE',acceptedSources:hashes}),hashes));
test('old r2 source approval cannot approve current r3 hashes',()=>assert.throws(()=>a.validateSourceGate(context,{verdict:'SOURCE_APPROVE_R2_DELTA_ONLY',acceptedSources:hashes}),a.ShippingInputError));
test('one changed accepted source hash is rejected',()=>assert.throws(()=>a.validateSourceGate(context,{verdict:'SOURCE_APPROVE',acceptedSources:{...hashes,'tools/three_qa.py':'a'.repeat(64)}}),a.ShippingInputError));
test('missing source hash is rejected',()=>{const incomplete={...hashes};delete incomplete['tools/three_qa.py'];assert.throws(()=>a.validateSourceGate(context,{verdict:'SOURCE_APPROVE',acceptedSources:incomplete}),a.ShippingInputError);});
test('shipping clock uses current validated context when TASK15 vars are absent',()=>assert.equal(a.sourceLeaseClock({task:15,shipping:true,context,env:{}}).original15Start,context.firstClock));
test('shipping clock rejects contradictory old TASK15 values',()=>assert.throws(()=>a.sourceLeaseClock({task:15,shipping:true,context,env:{TASK15_OPENED_AT:'2026-11-02'}}),a.ShippingInputError));
test('Task14 clock behavior remains on the original environment branch',()=>assert.deepEqual(a.sourceLeaseClock({task:14,shipping:false,context:null,env:{TASK14_OPENED_AT:'old14',TASK14_DEADLINE:'end14'}}),{original14Start:'old14',original15Start:'2026-11-02T08:21:37.711Z',deadline:'end14'}));
const toolBytes=Buffer.from('pure executable bytes'),tool={path:'C:/pure/chrome.exe',bytes:toolBytes.length,sha256:sha(toolBytes)};
test('registered executable bytes and path are required at use',()=>assert.equal(a.verifyToolBinding(tool,tool.path,toolBytes),tool.path));
test('a different executable path is rejected',()=>assert.throws(()=>a.verifyToolBinding(tool,'C:/other/chrome.exe',toolBytes),a.ShippingInputError));
test('changed launcher bytes are rejected',()=>assert.throws(()=>a.verifyToolBinding(tool,tool.path,Buffer.from('changed')),a.ShippingInputError));
test('an RTK shim is rejected as actual binary qualification',()=>assert.throws(()=>a.verifyToolBinding({...tool,path:'C:/pure/rtk.CMD'},'C:/pure/rtk.CMD',toolBytes),a.ShippingInputError));
const exports=[],starts=[],progress=new Map();for(let i=0;i<3;i++){const receipt={exportId:'export'+i,runId:'run'+i,generation:1,acceptedStep:2,sideId:'A',artifacts:[]},files=[];for(const type of ['csv','manifest','receipt']){const descriptor={artifactId:'export_'+i+'_'+type,bytes:10,sha256:'a'.repeat(64),mediaType:type==='csv'?'text/csv':'application/json'},guid=i+'-'+type,event={guid,suggestedFilename:guid},done={guid,state:'completed'};receipt.artifacts.push(descriptor);starts.push(event);progress.set(guid,done);files.push({descriptor,savedSha256:descriptor.sha256,savedBytes:descriptor.bytes,browserEvent:event,progress:done,suggestedFilename:guid});}exports.push({receipt,files});}
test('three export intents require exactly nine typed saved-file events',()=>{const result=a.verifyDownloadMetric(exports,starts,progress);assert.equal(result.browserDownloadEvents,9);assert.equal(result.exportIntents,3);assert.equal(result.fileTypesPerExport,3);});
test('three total browser events cannot certify three complete exports',()=>assert.throws(()=>a.verifyDownloadMetric(exports,starts.slice(0,3),progress)));
test('missing CSV type cannot be hidden by duplicated manifest',()=>{const changed=structuredClone(exports);changed[0].files[0].descriptor.artifactId='export_0_manifest';assert.throws(()=>a.verifyDownloadMetric(changed,starts,progress));});
test('a canceled Browser download cannot certify saved bytes',()=>{const changed=new Map(progress);changed.set(starts[0].guid,{guid:starts[0].guid,state:'canceled'});assert.throws(()=>a.verifyDownloadMetric(exports,starts,changed));});
test('wrong saved SHA cannot certify native-file equality',()=>{const changed=structuredClone(exports);changed[0].files[0].savedSha256='b'.repeat(64);assert.throws(()=>a.verifyDownloadMetric(changed,starts,progress));});
const shippingContext={...context,task14_15:{reuseReferenceRelease:false,shipping:{mode:'current-shipping',phase:'current-candidate-task15-acceptance-20261103T091437Z',applicationMax:7,admissionMax:9,solverWallS:540,sourceApproval:'SOURCE_APPROVE',outerCaseS:600,jobMemoryBytes:2147483648,cadenceObservations:611,cadenceIntervalMs:250,corpusApplications:6}}};
test('missing registry resource yields the typed shipping error',()=>assert.throws(()=>a.validateShippingSelection(shippingContext,a.CURRENT_WORKER_SHA,{binary:root+'/.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe',binarySha256:a.CURRENT_WORKER_SHA,entries:[{run:{profile:'interactive-1',identity:{binarySha256:a.CURRENT_WORKER_SHA},resources:{}}}]}),a.ShippingInputError));
