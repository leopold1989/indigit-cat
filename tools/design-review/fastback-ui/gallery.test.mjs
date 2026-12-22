import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const scripts = ['samples.js','concepts.js','interactive.js','plates.js']
  .map(file=>readFileSync(new URL(file,import.meta.url),'utf8'));
const {demo,plates,samples,concepts} = runInNewContext(
  scripts.join('\n')+'\n;({demo,plates,samples,concepts})'
);

test('Each design has one matching initial plate and keyboard-addressable actions',()=>{
  assert.equal(concepts.length,10);
  assert.equal(new Set(concepts.map(x=>x.name)).size,10);
  for (const [index,concept] of concepts.entries()) {
    const id=index+1;
    for(const field of ['goal','design','try','trade','status','accept','source'])assert.ok(concept[field]);
    const initial=demo.start(id);
    const art=plates.draw(id,initial);
    assert.equal(art===plates.draw(id),true,'static export and initial state of '+id);
    assert.doesNotMatch(plates.draw(id,initial,'small',false),/data-action|data-range|tabindex/);
    assert.match(art,/role="button" tabindex="0"/);
    const seen=new Set();
    const queue=[initial];
    while (queue.length) {
      const state=queue.shift();
      const svg=plates.draw(id,state);
      assert.doesNotMatch(svg,/NaN|undefined|Infinity/);
      assert.ok(demo.description(id,state).length>0);
      for(const [,range] of svg.matchAll(/data-range="([^"]+)"/g))assert.ok(range in demo.bounds);
      for(const [,action] of svg.matchAll(/data-action="([^"]+)"/g)) {
        if(seen.has(action))continue;
        seen.add(action);
        if(action.startsWith('go'))assert.ok(concepts[Number(action.slice(2))-1]);
        else {
          const copy=structuredClone(state);
          demo.perform(id,copy,action);
          queue.push(copy);
        }
      }
    }
    assert.ok(seen.size>0);
  }
});

test('Draft cancellation, commit, undo and revision isolation',()=>{
  const s=demo.start(1);
  const run=action=>demo.perform(1,s,action);
  run('rev2');
  assert.equal(s.selected,'原版');
  run('undo');
  assert.equal(s.height,20);
  demo.set(s,'height',32);
  run('save');
  assert.equal(s.saved.height,32);
  run('span+');run('save');run('undo');
  assert.equal(s.span,1100);
  assert.equal(s.saved.height,32);
  run('angle+');run('save');run('rev2');run('undo');
  assert.equal(s.selected,'B');
  assert.equal(s.span,1200);
  run('rev3');
  assert.equal(s.angle,11);
  assert.equal(demo.start(1).saved,undefined);
});

test('Each slider respects step, Home and End and cannot overflow',()=>{
  for(const [key,[lo,hi,step]] of Object.entries(demo.bounds)) {
    const s={};
    demo.set(s,key,hi+step);assert.equal(s[key],hi);
    demo.change(s,key,'Home');assert.equal(s[key],lo);
    demo.change(s,key,1);assert.equal(s[key],lo+step);
    demo.set(s,key,lo+.4*step);assert.equal(s[key],lo);
    demo.change(s,key,-1);assert.equal(s[key],lo);
    demo.change(s,key,'End');assert.equal(s[key],hi);
  }
});

test('Re-selecting a source invalidates the previous C preview',()=>{
  const s=demo.start(5);
  demo.perform(5,s,'merge');assert.ok(s.approved);
  demo.perform(5,s,'pickSA');
  assert.ok(!s.approved);
  assert.equal(s.pickS,'A');
});

test('Every replay and wind sample is finite and drawable at its displayed time or speed',()=>{
  assert.equal(samples.replay.length,121);
  assert.equal(samples.wind.length,81);
  for (const [index,row] of samples.replay.entries()) {
    assert.equal(row[0],index/4);
    assert.ok(row.every(Number.isFinite));
    assert.doesNotMatch(plates.draw(9,{time:index}),/NaN|undefined|Infinity/);
  }
  for(const [speed,row] of samples.wind.entries()) {
    assert.equal(row[0],speed);
    assert.ok(row.every(Number.isFinite));
    for(const wing of [false,true]){
      assert.match(demo.description(8,{wind:speed,wing}),/ N$/);
      assert.ok(plates.draw(8,{wind:speed,wing}).includes(row[wing?2:1].toFixed(1)));
    }
  }
});
