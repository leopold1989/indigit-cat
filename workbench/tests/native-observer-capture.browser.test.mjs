import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const config=JSON.parse(await readFile(process.argv[2],'utf8'));
if(process.env.H15_OWNED_SUPERVISOR!==config.nonce)throw Error('Parent hash-bound owned supervisor required');
assert.equal(path.resolve(process.cwd()),path.resolve(config.root));
const out=config.runtime;await mkdir(out,{recursive:true});
let artifactBytes=0;
const json=async(name,value)=>{const text=JSON.stringify(value,null,2)+'\n',bytes=Buffer.byteLength(text);if(bytes>1048576||(artifactBytes+=bytes)>4194304)throw Error('Finite fixture evidence byte bound exceeded');return writeFile(path.join(out,name),text);};
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const body=Buffer.from(JSON.stringify({nonce:config.nonce,text:'independent UTF8 汉字 '+ 'observer lifetime '.repeat(1800)}));
assert.ok(body.length<65536);
const oldBytes=await readFile(config.old.path),newBytes=await readFile(config.candidate.path);
assert.equal(sha(oldBytes),config.old.sha256);assert.equal(sha(newBytes),config.candidate.sha256);
let requests=[],payloadRequests=0,servedBytes=0,overflow=false,browser=null,page=null,failure=null,port=null;
const server=http.createServer((req,res)=>{
  requests.push({url:req.url,method:req.method});
  let bytes,type='application/javascript';
  if(req.method!=='GET'||requests.length>16){overflow=true;res.writeHead(429);res.end();return;}
  if(req.url==='/') {bytes=Buffer.from('<!doctype html><title>H15 transport fixture</title><main id="ready">Owned transport fixture ready</main>');type='text/html';}
  else if(req.url==='/old.mjs')bytes=oldBytes;
  else if(req.url==='/new.mjs')bytes=newBytes;
  else if(/^\/api\/v1\/runs\/(old-timeout|old-noabort|new-timeout|new-noabort)$/.test(req.url)){
    if(++payloadRequests>4){overflow=true;res.writeHead(429);res.end();return;}
    bytes=body;type='application/json';
  }else {res.writeHead(404,{'Connection':'close'});res.end();return;}
  servedBytes+=bytes.length;if(servedBytes>524288){overflow=true;res.writeHead(429);res.end();return;}
  res.writeHead(200,{'Content-Type':type,'Content-Length':String(bytes.length),'X-Task15-Observer-Body-Bytes':String(bytes.length),'Cache-Control':'no-store','Connection':'close'});res.end(bytes);
});
try{
  server.listen(0,'127.0.0.1');await once(server,'listening');port=server.address().port;
  await json('listener.json',{pid:process.pid,host:'127.0.0.1',port,payloadBytes:body.length,payloadSha256:sha(body)});
  const {loadOmowright}=await import(pathToFileURL(config.loader.path));const {omowright}=await loadOmowright();
  browser=await omowright.connectPipe({browserPath:config.chrome.path,browserArgs:['--headless','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--disable-default-apps','--disable-domain-reliability','--disable-features=OptimizationHints,MediaRouter','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--user-data-dir='+config.profile],storageRoot:config.profile,dialogPolicy:{accept:false}});
  await json('browser-ownership-request.json',{pid:browser.browserProcess.pid,executable:config.chrome.path});
  const ackDeadline=performance.now()+10000;
  for(;;){try{const ack=JSON.parse(await readFile(path.join(out,'browser-owned-ack.json'),'utf8'));assert.equal(ack.pid,browser.browserProcess.pid);break;}catch(error){if(performance.now()>ackDeadline)throw Error('No retained verified browser process handle acknowledgement',{cause:error});await new Promise(r=>setTimeout(r,25));}}
  page=await browser.newTab('http://127.0.0.1:'+port+'/');
  assert.equal(await page.evaluate(()=>document.querySelector('#ready')?.textContent),'Owned transport fixture ready');
  const result=await page.evaluate(async()=>{
    const old=await import('/old.mjs'),fresh=await import('/new.mjs');
    const controls=[['old-timeout',old,true],['old-noabort',old,false],['new-timeout',fresh,true],['new-noabort',fresh,false]];
    return await Promise.all(controls.map(async([name,module,timed])=>{
      const records=[],traffic=new module.DeferredTraffic(records,{maxCount:8,maxBytes:524288,maxResponseBytes:65536});
      const signal=timed?AbortSignal.timeout(15000):new AbortController().signal;
      const init={method:'GET',signal},begin=performance.now();let rawReadError=null,rawPumpFinishedMs=null;
      const readBody=traffic.readBody.bind(traffic);traffic.readBody=async(...args)=>{try{const bytes=await readBody(...args);rawPumpFinishedMs=performance.now()-begin;return bytes;}catch(error){rawReadError={name:error.name,message:error.message,sameObjectAsSignalReason:error===signal.reason,signalAbortedAtReadFailure:signal.aborted,atMs:performance.now()-begin};throw error;}};
      const response=await fetch('/api/v1/runs/'+name,init),returned=traffic.capture('/api/v1/runs/'+name,init,response);
      const product=await returned.json(),productAt=performance.now(),before=traffic.stats();
      if(timed&&!signal.aborted)await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Original 15s signal did not fire within 17s fixture observation bound')),17000);signal.addEventListener('abort',()=>{clearTimeout(timer);resolve();},{once:true});});
      const terminalAt=performance.now();let error=null;
      try{await traffic.flush({terminalConfirmed:true});}catch(e){error={name:e.name,message:e.message};}
      return {name,responseIdentity:response===returned,originalSignalIdentity:init.signal===signal,status:response.status,product,signalAborted:signal.aborted,signalReason:signal.reason?{name:signal.reason.name,message:signal.reason.message}:null,productMs:productAt-begin,terminalMs:terminalAt-begin,finishedMs:performance.now()-begin,before,stats:traffic.stats(),records,error,rawReadError,rawPumpFinishedMs};
    }));
  });
  await json('browser-observations.json',result);
  const expected=JSON.parse(body.toString('utf8'));
  for(const row of result){assert.equal(row.responseIdentity,true);assert.equal(row.originalSignalIdentity,true);assert.deepEqual(row.product,expected);assert.equal(row.status,200);}
  const old=result.find(r=>r.name==='old-timeout');
  const checks=[];checks.push({name:'OLD original timeout reproduces delayed clone failure',passed:old.signalAborted&&old.signalReason?.name==='TimeoutError'&&old.rawReadError?.name==='TimeoutError'&&old.rawReadError?.signalAbortedAtReadFailure===true&&!!old.error,observed:old.error});
  const oldNormal=result.find(r=>r.name==='old-noabort');checks.push({name:'OLD clone is valid before abort',passed:!oldNormal.error&&oldNormal.records[0]?.responseBodySha256===sha(body)&&oldNormal.stats.drained===1});
  for(const row of result.filter(r=>r.name.startsWith('new-'))){
    const passed=!row.error&&!row.stats.incomplete&&row.stats.drained===1&&row.stats.pumped===1&&row.stats.pendingPumps===0&&row.stats.activePumps===0&&row.records[0]?.responseBodySha256===sha(body)&&row.records[0]?.responseBodyBytes===body.length&&JSON.stringify(row.records[0]?.response)===JSON.stringify(expected);
    checks.push({name:row.name+' exact independent server bytes and zero pending work',passed,observed:row.stats});
  }
  checks.push({name:'exactly four payload requests without overflow',passed:payloadRequests===4&&!overflow});
  await json('assertions.json',checks);assert.ok(checks.every(c=>c.passed),'Transport mechanism unresolved or candidate failed; no retry');
}catch(error){failure={name:error.name,message:error.message,stack:error.stack};await json('error.json',failure);}
finally{
  let browserClosed=!browser,listenerClosed=false;
  if(browser){try{await browser.close();const end=performance.now()+5000;while(browser.browserProcess.exitCode===null&&browser.browserProcess.signalCode===null&&performance.now()<end)await new Promise(r=>setTimeout(r,20));browserClosed=browser.browserProcess.exitCode!==null||browser.browserProcess.signalCode!==null;}catch(error){failure??={message:error.message};}}
  server.closeAllConnections();await new Promise(resolve=>server.close(resolve));listenerClosed=!server.listening;
  const after={old:sha(await readFile(config.old.path)),candidate:sha(await readFile(config.candidate.path))};
  const stable=after.old===config.old.sha256&&after.candidate===config.candidate.sha256;
  await json('transport-result.json',{status:!failure&&browserClosed&&listenerClosed&&stable?'PASS':'FAIL_OR_UNRESOLVED',failure,requests,payloadRequests,servedBytes,overflow,port,browserClosed,listenerClosed,sourceStable:stable,after,profileCleanup:'outer retained-handle supervisor only',nativeInvocations:0,automaticRetries:0});
  if(failure||!browserClosed||!listenerClosed||!stable)process.exitCode=1;
}
