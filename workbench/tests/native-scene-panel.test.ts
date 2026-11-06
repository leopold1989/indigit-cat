import test, {after} from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {independentInternalGroup,parseNativeDisplayBootstrap} from '../src/ui/native-scene-panel.ts';
const body={packageHash:'1'.repeat(64),scientificGeometryHash:'2'.repeat(64),sourceInputSha256:'3'.repeat(64)};
const trust={manifestSha256:'4'.repeat(64),displayAssetHash:'5'.repeat(64),sourceInputSha256:'6'.repeat(64)};
const bootstrap=()=>({schema:'workbench-native-display-1',body:{...body},A:{baseUrl:'/assets/native-display/A/',trust:{...trust}},B:{baseUrl:'/assets/native-display/B/',trust:{...trust,manifestSha256:'7'.repeat(64)}}});
const observed:{scenario:string;outcome:unknown}[]=[];
const out=resolve(process.env.TASK16_UI_EVIDENCE??'.omo/evidence/task-16-ui-bridge');
after(async()=>{await mkdir(out,{recursive:true});await writeFile(resolve(out,'unit-observables.json'),JSON.stringify(observed,null,2));});
test('same-origin display requests preserve independently pinned A/B identities',()=>{
  const input=bootstrap();
  const result=parseNativeDisplayBootstrap(input,body,'http://127.0.0.1:4173');
  assert.deepEqual(result,{A:{baseUrl:'http://127.0.0.1:4173/assets/native-display/A/',trust:input.A.trust},B:{baseUrl:'http://127.0.0.1:4173/assets/native-display/B/',trust:input.B.trust}});
  observed.push({scenario:'bound-A-B',outcome:result});
});
for(const key of ['packageHash','scientificGeometryHash','sourceInputSha256'] as const)test('rejects display bound to foreign '+key,()=>{
  const input=bootstrap();input.body[key]='0'.repeat(64);
  assert.throws(()=>parseNativeDisplayBootstrap(input,body,'http://127.0.0.1:4173'),{code:'InvalidType'});
  observed.push({scenario:'foreign-'+key,outcome:'REJECTED'});
});
for(const value of ['https://foreign.invalid/assets/native-display/A/','/assets/native-display/A/?path=private','/assets/native-display/B/'])test('rejects selected/foreign A URL '+value,()=>{
  const input=bootstrap();input.A.baseUrl=value;
  assert.throws(()=>parseNativeDisplayBootstrap(input,body,'http://127.0.0.1:4173'),{code:'InvalidType'});
  observed.push({scenario:'foreign-URL',outcome:'REJECTED',value});
});
test('rejects malformed B trust before either request reaches renderer',()=>{
  const input=bootstrap();input.B.trust.displayAssetHash='NaN';
  assert.throws(()=>parseNativeDisplayBootstrap(input,body,'http://127.0.0.1:4173'),{code:'InvalidType'});
  observed.push({scenario:'bad-B-trust',outcome:'REJECTED'});
});
test('rejects unknown display bootstrap schema',()=>{
  const input=bootstrap();input.schema='future';
  assert.throws(()=>parseNativeDisplayBootstrap(input,body,'http://127.0.0.1:4173'),{code:'UnknownSchema'});
  observed.push({scenario:'unknown-schema',outcome:'REJECTED'});
});
test('automatic internal visibility never changes a merged or unavailable owner',()=>{
  for(const id of ['engine','drivetrain','suspension'] as const){
    assert.equal(independentInternalGroup({id,status:'separable',enabled:true}),true);
    assert.equal(independentInternalGroup({id,status:'merged',enabled:true}),false);
    assert.equal(independentInternalGroup({id,status:'unavailable',enabled:false}),false);
    assert.equal(independentInternalGroup({id,status:'separable',enabled:false}),false);
  }
  assert.equal(independentInternalGroup({id:'body',status:'separable',enabled:true}),false);
});
