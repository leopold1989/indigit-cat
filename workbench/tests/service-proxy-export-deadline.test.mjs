// Actual Node proxy against a deliberately slow loopback upstream (EXEC-REV-003).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,writeFile,readFile,rm,stat} from 'node:fs/promises';
import {createInterface} from 'node:readline';
import {once} from 'node:events';
import {tmpdir} from 'node:os';
import http from 'node:http';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../../',import.meta.url));
const python=process.env.WORKBENCH_PYTHON??(process.platform==='win32'?'python':'python3');
const SLOW_MS=17000;

// Subscribe at spawn, not during teardown: an early startup failure may already
// have emitted exit before the test's ready-vs-exit race rejects. Close follows
// exit (or failed spawn) and drains stderr for the diagnostic.
function spawnTracked(command,args,options){
  const child=spawn(command,args,options);
  let stderr='',processError=null,inputError=null;
  child.stderr?.on('data',b=>{stderr=(stderr+b).slice(0,16384);});
  child.on('error',error=>{processError??=error;});
  child.stdin?.on('error',error=>{inputError??=error;});
  const terminal=new Promise(resolve=>child.once('close',(code,signal)=>resolve({code,signal,processError,inputError,stderr})));
  return {child,terminal};
}
function describeTerminal(outcome){
  return `proxy exited code=${outcome.code} signal=${outcome.signal}: ${outcome.processError?.message??''} ${outcome.inputError?.message??''} ${outcome.stderr}`;
}
async function waitForProxyReady(tracked){
  const reader=createInterface({input:tracked.child.stdout});
  try{
    const [line]=await Promise.race([once(reader,'line'),tracked.terminal.then(outcome=>{throw Error(describeTerminal(outcome));})]);
    return JSON.parse(line);
  }finally{reader.close();}
}
async function terminalWithin(tracked,ms){
  let timer;
  try{return await Promise.race([tracked.terminal,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(`proxy cleanup exceeded ${ms} ms`)),ms);})]);}
  finally{clearTimeout(timer);}
}
async function stopTracked(tracked){
  const {child}=tracked;
  if(child.pid!==undefined&&child.exitCode===null&&child.signalCode===null&&child.stdin?.writable&&!child.stdin.destroyed&&!child.stdin.writableEnded)child.stdin.end('shutdown\n');
  try{return await terminalWithin(tracked,5000);}
  catch(error){
    // Never leave our own subprocess alive if graceful cleanup failed. The
    // forced-termination path is a test failure, not a successful shutdown.
    if(child.pid!==undefined&&child.exitCode===null&&child.signalCode===null)child.kill('SIGKILL');
    await terminalWithin(tracked,5000);
    throw error;
  }
}
function spawnProxy(directory,pythonExecutable,serviceFile){
  return spawnTracked(process.execPath,[path.join(root,'workbench/server.mjs')],{cwd:root,windowsHide:true,stdio:['pipe','pipe','pipe'],env:{...process.env,PORT:'0',WORKBENCH_PYTHON:pythonExecutable,WORKBENCH_SERVICE_SESSION:serviceFile,WORKBENCH_PROXY_SESSION:path.join(directory,'proxy.json'),WORKBENCH_CONTROL_STDIN:'1'}});
}

test('export routes outlive the 15 s proxy deadline while ordinary routes keep it',{timeout:90000},async t=>{
  // Given an upstream that answers only after the former fixed 15 s proxy deadline.
  const directory=await mkdtemp(path.join(tmpdir(),'proxy-export-deadline-'));
  let tracked,readyReceived=false;
  const token='upstream-token';
  const upstream=http.createServer((req,res)=>{setTimeout(()=>{if(res.destroyed)return;res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({route:req.url}));},SLOW_MS);});
  // One ordered cleanup: preserve proxy.json until the server has unlinked it.
  // Even a startup failure still closes the upstream and removes its fixture.
  t.after(async()=>{
    try{
      if(tracked){
        const outcome=await stopTracked(tracked);
        if(readyReceived){
          assert.equal(outcome.processError,null,describeTerminal(outcome));
          assert.equal(outcome.inputError,null,describeTerminal(outcome));
          assert.equal(outcome.signal,null,describeTerminal(outcome));
          assert.equal(outcome.code,0,describeTerminal(outcome));
          assert.equal((await stat(directory)).isDirectory(),true);
          await assert.rejects(readFile(path.join(directory,'proxy.json')),{code:'ENOENT'});
          t.diagnostic('proxy cleanup: child exit0, session removed before fixture directory');
        }
      }
    }finally{
      try{upstream.closeAllConnections();await new Promise(resolve=>upstream.close(resolve));}
      finally{await rm(directory,{recursive:true,force:true});}
    }
  });
  upstream.listen(0,'127.0.0.1');await once(upstream,'listening');
  const serviceFile=path.join(directory,'service.json');await writeFile(serviceFile,JSON.stringify({url:'http://127.0.0.1:'+upstream.address().port+'/',token}));
  tracked=spawnProxy(directory,python,serviceFile);
  const ready=await waitForProxyReady(tracked);readyReceived=true;
  const session=JSON.parse(await readFile(path.join(directory,'proxy.json'),'utf8'));
  const get=route=>new Promise((resolve,reject)=>{const started=Date.now();http.get(new URL(route,ready.url),{headers:{Authorization:'Bearer '+session.token,Origin:ready.url}},res=>{const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString(),ms:Date.now()-started}));}).on('error',error=>resolve({status:0,body:error.message,ms:Date.now()-started}));});
  // When an export context and an ordinary run read cross the actual proxy concurrently.
  const [exportResult,ordinary]=await Promise.all([get('/api/v1/runs/run_a/exports'),get('/api/v1/runs/run_a')]);
  // Then the export response arrives intact after the slow upstream, and the ordinary route still ends unsuccessfully at the former 15 s deadlines.
  assert.equal(exportResult.status,200,exportResult.body);assert.deepEqual(JSON.parse(exportResult.body),{route:'/api/v1/runs/run_a/exports'});assert.ok(exportResult.ms>=SLOW_MS-100);
  assert.ok([0,502].includes(ordinary.status),JSON.stringify(ordinary));assert.ok(ordinary.ms>=14000&&ordinary.ms<SLOW_MS,String(ordinary.ms));
  t.diagnostic(JSON.stringify({python:ready.python,ordinary:{status:ordinary.status,ms:ordinary.ms},export:{status:exportResult.status,ms:exportResult.ms}}));
});

test('wrong reported version exits before ready and late cleanup reuses the terminal result',{timeout:10000},async t=>{
  const directory=await mkdtemp(path.join(tmpdir(),'proxy-version-negative-'));
  const tracked=spawnProxy(directory,process.execPath,''); // a real executable with a non-Python --version, portable negative fixture
  t.after(async()=>{try{await stopTracked(tracked);}finally{await rm(directory,{recursive:true,force:true});}});
  await assert.rejects(waitForProxyReady(tracked),/Python 3\.12\.6 required/);
  const exited=await tracked.terminal;
  assert.equal(exited.code,1);assert.equal(exited.signal,null);assert.equal(exited.processError,null);
  assert.match(exited.stderr,/Python 3\.12\.6 required/);
  assert.strictEqual(await stopTracked(tracked),exited);
  await assert.rejects(readFile(path.join(directory,'proxy.json')),{code:'ENOENT'});
});

test('invalid executable emits a deterministic spawn failure and cleanup settles',{timeout:10000},async t=>{
  const directory=await mkdtemp(path.join(tmpdir(),'proxy-spawn-negative-'));
  const tracked=spawnTracked(path.join(directory,'missing-executable'),[],{stdio:['pipe','pipe','pipe']});
  t.after(async()=>{try{await stopTracked(tracked);}finally{await rm(directory,{recursive:true,force:true});}});
  await assert.rejects(waitForProxyReady(tracked),/ENOENT/);
  const exited=await tracked.terminal;
  assert.equal(exited.processError?.code,'ENOENT');
  assert.strictEqual(await stopTracked(tracked),exited);
});

test('signal termination can be observed before cleanup without a second exit subscription',{timeout:10000},async t=>{
  const tracked=spawnTracked(process.execPath,['-e','setInterval(()=>{},1000)'],{stdio:['pipe','pipe','pipe']});
  t.after(()=>stopTracked(tracked));
  assert.equal(tracked.child.kill('SIGTERM'),true);
  const exited=await tracked.terminal;
  assert.equal(exited.code,null);assert.equal(exited.signal,'SIGTERM');assert.equal(exited.processError,null);
  assert.strictEqual(await stopTracked(tracked),exited);
});
