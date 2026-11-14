import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn,spawnSync} from 'node:child_process';
import {mkdir,readFile,writeFile,rename} from 'node:fs/promises';
import {createInterface} from 'node:readline';
import {once} from 'node:events';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomUUID} from 'node:crypto';

const root=fileURLToPath(new URL('../../',import.meta.url));
const python=process.env.WORKBENCH_PYTHON??(process.platform==='win32'?'python':'python3');
const evidence=process.env.WB_HTTP_EVIDENCE??path.join(root,'.omo/evidence/task-11-proxy');
const env={...process.env,PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1'};

async function launch(directory,label,argv,environment=env){
  const child=spawn(argv[0],argv.slice(1),{cwd:root,env:environment,windowsHide:true,stdio:['pipe','pipe','pipe']});
  let stdout='',stderr='';child.stdout.on('data',b=>{stdout+=b;});child.stderr.on('data',b=>{stderr+=b;});
  const lines=createInterface({input:child.stdout});
  const ready=await Promise.race([once(lines,'line').then(([line])=>JSON.parse(line)),once(child,'exit').then(([code])=>{throw new Error(label+' exited '+code+': '+stderr);}),new Promise((_,reject)=>{const timer=setTimeout(()=>reject(new Error(label+' readiness deadline')),10000);timer.unref();})]);
  await writeFile(path.join(directory,label+'.command.json'),JSON.stringify({argv,cwd:root,pid:child.pid,ready},null,2));
  return {child,ready,async close(){
    const exited=once(child,'exit');child.stdin.end('shutdown\n');
    const [code]=await Promise.race([exited,new Promise((_,reject)=>{const timer=setTimeout(()=>{child.kill();reject(new Error(label+' cleanup timeout'));},12000);timer.unref();})]);
    await writeFile(path.join(directory,label+'.stdout.txt'),stdout);await writeFile(path.join(directory,label+'.stderr.txt'),stderr);
    const port=Number(new URL(ready.url).port);const portClosed=await new Promise(resolve=>{const socket=net.connect({host:'127.0.0.1',port});socket.on('connect',()=>{socket.destroy();resolve(false);});socket.on('error',()=>resolve(true));});
    const receipt={pid:child.pid,exitCode:code,port,portClosed};await writeFile(path.join(directory,label+'.cleanup.json'),JSON.stringify(receipt,null,2));
    assert.equal(code,0);assert.equal(portClosed,true);
  }};
}

async function setup(t,scenario){
  const directory=path.join(evidence,scenario.startsWith('failure')?'failure':'happy','proxy-'+scenario+'-'+randomUUID());
  await mkdir(directory,{recursive:true});
  const fixtureArgs=[python,'-X','utf8','-B','-m','tests.workbench_service.test_http_api','--fixture',directory];
  const fixture=spawnSync(fixtureArgs[0],fixtureArgs.slice(1),{cwd:root,env,windowsHide:true,encoding:'utf8'});
  await writeFile(path.join(directory,'fixture-command.json'),JSON.stringify({argv:fixtureArgs,cwd:root,status:fixture.status,stdout:fixture.stdout,stderr:fixture.stderr},null,2));assert.equal(fixture.status,0,fixture.stderr);
  const paths=JSON.parse(fixture.stdout);const run=JSON.parse(await readFile(paths.run));
  const service=await launch(directory,'python',[python,'-X','utf8','-B','-m','tools.workbench_service','--registry',paths.registry,'--store',path.join(directory,'store')]);
  t.after(()=>service.close());
  const proxy=await launch(directory,'node',[process.execPath,path.join(root,'workbench/server.mjs')],{...env,PORT:'0',WORKBENCH_PYTHON:python,WORKBENCH_SERVICE_SESSION:service.ready.sessionFile,WORKBENCH_PROXY_SESSION:path.join(directory,'proxy-session.json'),WORKBENCH_CONTROL_STDIN:'1'});
  // LIFO hooks are not guaranteed across node versions; explicitly close Node first.
  let count=0;const assertions=[];
  t.after(async()=>{await proxy.close();await writeFile(path.join(directory,'assertions.json'),JSON.stringify(assertions,null,2));});
  const session=JSON.parse(await readFile(path.join(directory,'proxy-session.json')));
  async function request(method,url,payload=null,extra={},expected=200){
    const body=payload===null?null:Buffer.isBuffer(payload)?payload:Buffer.from(JSON.stringify(payload));
    const headers={Authorization:'Bearer '+session.token,Origin:proxy.ready.url,'Content-Type':'application/json',...(body?{'Content-Length':String(body.length)}:{}),...extra};
    for(const key of Object.keys(headers))if(headers[key]===undefined)delete headers[key];
    const result=await new Promise((resolve,reject)=>{const req=http.request(new URL(url,proxy.ready.url),{method,headers},res=>{const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,headers:res.headers,raw:Buffer.concat(chunks).toString()}));});req.on('error',reject);req.end(body);});
    await writeFile(path.join(directory,`http-${++count}.json`),JSON.stringify({request:{method,url,headers,body:body?.toString()},response:result},null,2));
    assertions.push({scenario:method+' '+url,actual:result.status,expected,passed:result.status===expected});assert.equal(result.status,expected,result.raw);return JSON.parse(result.raw);
  }
  async function wait(runId,states){for(let i=0;i<200;i++){const value=await request('GET','/api/v1/runs/'+runId);if(states.includes(value.state))return value;await new Promise(resolve=>setTimeout(resolve,10));}throw new Error('Job deadline');}
  async function command(job,command,seq){return request('POST','/api/v1/runs/'+job.runId+'/command',{apiVersion:'workbench-api-v1',kind:'command',runId:job.runId,idempotencyKey:command+seq,command,commandSequence:seq,expectedGeneration:job.status.generation,expectedAcceptedStep:job.status.acceptedStep});}
  return {request,wait,command,run,directory,assertions};
}

test('native lifecycle and replay cross the actual same-origin Node proxy',async t=>{
  // Given actual Python application, native executable and thin Node listener.
  const x=await setup(t,'happy-native');
  const prepared=await x.request('POST','/api/v1/prepare',x.run);assert.equal(prepared.nativeLaunched,false);
  const job=await x.request('POST','/api/v1/runs',x.run);let current=await x.wait(job.runId,['ready','unknown']);assert.equal(current.state,'ready');
  // When commands pass through Node to the one Python job owner.
  current=await x.command(current,'advance',1);current=await x.command(current,'pause',2);assert.equal(current.state,'paused');
  const step=current.status.acceptedStep;current=await x.command(current,'singleStep',3);assert.equal(current.status.acceptedStep,step+1);
  current=await x.command(current,'cancel',4);assert.equal(current.state,'cancelled');assert.equal(current.cleanup.activeAfterCleanup,0);
  const replay=await x.request('POST','/api/v1/runs/'+job.runId+'/replay',{idempotencyKey:'proxy-replay'});const replayed=await x.wait(replay.runId,['cancelled','unknown']);
  // Then real recomputation and persisted positive ACKs are observable.
  assert.equal(replayed.replay.result,'pass');assert.notEqual(current.process.pid,replayed.process.pid);
  const proof=await readFile(path.join(x.directory,'store',job.runId,'native/store-ack.ndjson'),'utf8');assert.ok(proof.trim().length>0);
  x.assertions.push({scenario:'native replay, distinct PID, durable ACK file',passed:true,sourcePid:current.process.pid,replayPid:replayed.process.pid,artifact:'store/'+job.runId+'/native/store-ack.ndjson'});
});

test('proxy rejects token Origin Host traversal oversized and chunked requests',async t=>{
  // Given no submitted jobs in a real service.
  const x=await setup(t,'failure-boundaries');
  // When each rejected request reaches the actual Node HTTP listener.
  for(const [headers,status] of [[{Authorization:'Bearer bad'},401],[{Origin:'http://evil.invalid'},403],[{Host:'evil.invalid'},403]])await x.request('POST','/api/v1/runs',x.run,headers,status);
  await x.request('GET','/api/v1/runs/a/artifacts/%2e%2e%2fprivate',null,{},403);
  await x.request('POST','/api/v1/runs',Buffer.alloc(1048577,32),{},413);
  await x.request('POST','/api/v1/runs',Buffer.from('{}'),{'Transfer-Encoding':'chunked','Content-Length':undefined},400);
  const nonfinite=Buffer.from(JSON.stringify(x.run).replace('"seed":17','"seed":NaN'));const rejected=await x.request('POST','/api/v1/runs',nonfinite,{},400);assert.equal(rejected.error.code,'NonFinite');
  // Then nothing in the store indicates a native process was launched.
  const {readdir}=await import('node:fs/promises');assert.equal((await readdir(path.join(x.directory,'store'))).some(name=>name.startsWith('run_')),false);
  x.assertions.push({scenario:'rejections launch no native process',passed:true});
});

test('legacy validate remains restricted to its original record schema',async t=>{
  // Given a versioned native run request, which is not a legacy envelope.
  const x=await setup(t,'happy-legacy-separation');
  // When it is sent to the retained old validation endpoint.
  const result=await x.request('POST','/api/validate',x.run);
  // Then legacy validation rejects it without creating a native job.
  assert.equal(result.status,'rejected');assert.equal(result.apiVersion,undefined);
  const {readdir}=await import('node:fs/promises');assert.equal((await readdir(path.join(x.directory,'store'))).some(name=>name.startsWith('run_')),false);
  x.assertions.push({scenario:'old schema rejected native v1 request without launch',passed:true});
});
