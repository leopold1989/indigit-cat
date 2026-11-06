/** Explicit native-only replay: pin the published admission outside its asset directory. */
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {isAbsolute,join,resolve} from 'node:path';
import type {Object3D} from 'three';
import {readNativeDisplay} from '../src/display-loader.ts';
import type {DisplayTrust} from '../src/display-loader.ts';
import {NativeDisplay} from '../src/native-display.ts';

const sha=(value:Uint8Array|string)=>createHash('sha256').update(value).digest('hex');
function required(name:string):string {const value=process.env[name];assert.ok(value,`Required explicit environment: ${name}`);return value;}
function record(value:unknown):Record<string,unknown> {assert.ok(value&&typeof value==='object'&&!Array.isArray(value));return Object.fromEntries(Object.entries(value));}
function text(value:unknown):string {assert.equal(typeof value,'string');if(typeof value!=='string')throw new TypeError('string');return value;}
function trust(value:unknown):DisplayTrust {
  const r=record(value);
  return {manifestSha256:text(r.manifestSha256),displayAssetHash:text(r.displayAssetHash),sourceInputSha256:text(r.sourceInputSha256)};
}
function visible(object:Object3D|undefined):boolean {
  assert.ok(object);
  for(let parent:Object3D|null=object;parent;parent=parent.parent)if(!parent.visible)return false;
  return true;
}

test('actual admitted A/B batches retain initial visibility and reveal owned structure',async()=>{
  const file=resolve(required('TASK16_DISPLAY_ADMISSION')),expected=required('TASK16_DISPLAY_ADMISSION_SHA256');
  assert.match(expected,/^[0-9a-f]{64}$/);
  const raw=await readFile(file);assert.equal(sha(raw),expected,'externally pinned admission bytes');
  const admission=record(JSON.parse(raw.toString('utf8')));assert.equal(admission.schema,'workbench-native-display-admission-1');
  const assets=text(admission.assetRoot);assert.ok(isAbsolute(assets));
  const evidence=resolve(required('TASK16_REPLAY_EVIDENCE'));
  const sides:Record<string,unknown>={};
  for(const id of ['A','B'] as const){
    const identity=trust(admission[id]),directory=join(assets,'payload-'+id);
    const packet=await readNativeDisplay(async name=>Uint8Array.from(await readFile(join(directory,name))),identity);
    assert.equal(packet.surface,'sculpted-scene');assert.equal(packet.showStructure,false);
    const before=sha(JSON.stringify(packet)),display=new NativeDisplay(packet);
    try{
      assert.equal(display.objects.length,packet.batches.length);
      packet.batches.forEach((batch,index)=>assert.equal(visible(display.objects[index]),batch.visible,id+' initial effective visibility '+index));
      const initial=display.state().visibleBatchCount,groups:Record<string,number>={};
      for(const group of ['engine','drivetrain','suspension'] as const){
        const indices=packet.batches.flatMap((batch,index)=>batch.owner===group?[index]:[]);
        assert.ok(indices.length>0&&indices.every(index=>!packet.batches[index]?.visible));
        display.setVisibility(group,true);
        assert.equal(display.state().visibleBatchCount,initial+indices.length);
        assert.ok(indices.every(index=>visible(display.objects[index])));
        display.setVisibility(group,false);
        assert.equal(display.state().visibleBatchCount,initial);
        assert.ok(indices.every(index=>!visible(display.objects[index])));
        groups[group]=indices.length;
      }
      assert.equal(sha(JSON.stringify(packet)),before,'producer packet unchanged');
      sides[id]={batches:packet.batches.length,initialVisible:initial,groups,...identity};
    }finally{display.dispose();}
  }
  await mkdir(evidence,{recursive:true});
  await writeFile(join(evidence,'result.json'),JSON.stringify({
    status:'PASS',scope:'actual admitted A/B packets; effective visibility software replay',
    admissionSha256:expected,sides,scientificValidation:false,wholeTaskAcceptance:false,
  },null,2)+'\n');
});
