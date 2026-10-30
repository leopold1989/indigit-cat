import test from 'node:test';
import assert from 'node:assert/strict';
import {Worker} from 'node:worker_threads';
import {setTimeout as delay} from 'node:timers/promises';
import {defaultConfig,simulate} from '../src/model.ts';
function waitFor(worker:Worker,type:string):Promise<any>{return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{worker.off('message',listener);reject(new Error('Timeout waiting for '+type));},5000);function listener(m:any){if(m.type===type){clearTimeout(timer);worker.off('message',listener);resolve(m);}else if(m.type==='error'){clearTimeout(timer);worker.off('message',listener);reject(new Error(m.message));}}worker.on('message',listener);worker.once('error',reject);});}
test('real worker acknowledges pause, preserves time, resumes and cancels at output boundary',async()=>{
  const worker=new Worker(new URL('./worker-adapter.mjs',import.meta.url));
  try{
    await waitFor(worker,'ready');const config=defaultConfig();config.duration=1;const received:any[]=[];worker.on('message',m=>received.push(m));
    const started=waitFor(worker,'started');worker.postMessage({type:'start',config,generation:41,runId:'worker-run-00001'});await started;
    await waitFor(worker,'sample');const paused=waitFor(worker,'paused');worker.postMessage({type:'pause'});const ack=await paused;assert.equal(ack.generation,41);assert.equal(ack.runId,'worker-run-00001');
    const count=received.filter(m=>m.type==='sample').length,last=received.filter(m=>m.type==='sample').at(-1).sample.A.t;await delay(100);assert.equal(received.filter(m=>m.type==='sample').length,count,'pause must stop solver time');
    const resumed=waitFor(worker,'resumed');worker.postMessage({type:'resume'});await resumed;const next=await waitFor(worker,'sample');assert.ok(Math.abs(next.sample.A.t-last-config.sampleDt)<1e-12);
    const cancelled=waitFor(worker,'cancelled');worker.postMessage({type:'cancel'});await cancelled;const frozen=received.length;await delay(80);assert.equal(received.length,frozen);assert.ok(!received.some(m=>m.type==='completed'));
  }finally{await worker.terminate();}
});
test('repeat worker runs are deterministic and carry distinct identity without dropped output',async()=>{
  const config=defaultConfig();config.duration=1;const expected=simulate(config);
  for(const generation of [5,6]){
    const worker=new Worker(new URL('./worker-adapter.mjs',import.meta.url));
    try{await waitFor(worker,'ready');const samples:any[]=[];worker.on('message',m=>{if(m.type==='sample'||m.type==='started'){assert.equal(m.generation,generation);assert.equal(m.runId,'repeat-run-'+generation);samples.push(m.sample);}});const completed=waitFor(worker,'completed');worker.postMessage({type:'start',config,generation,runId:'repeat-run-'+generation});await completed;assert.deepEqual(samples,expected);}finally{await worker.terminate();}
  }
});
