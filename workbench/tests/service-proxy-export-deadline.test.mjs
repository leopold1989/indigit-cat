// Actual Node proxy against a deliberately slow loopback upstream (EXEC-REV-003).
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {createInterface} from 'node:readline';
import {once} from 'node:events';
import {tmpdir} from 'node:os';
import http from 'node:http';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root=fileURLToPath(new URL('../../',import.meta.url));
const python=process.env.WORKBENCH_PYTHON??(process.platform==='win32'?'python':'python3');
const SLOW_MS=17000;

test('export routes outlive the 15 s proxy deadline while ordinary routes keep it',{timeout:90000},async t=>{
  // Given an upstream that answers only after the former fixed 15 s proxy deadline.
  const directory=await mkdtemp(path.join(tmpdir(),'proxy-export-deadline-'));t.after(()=>rm(directory,{recursive:true,force:true}));
  const token='upstream-token';
  const upstream=http.createServer((req,res)=>{setTimeout(()=>{if(res.destroyed)return;res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify({route:req.url}));},SLOW_MS);});
  upstream.listen(0,'127.0.0.1');await once(upstream,'listening');t.after(()=>{upstream.closeAllConnections();upstream.close();});
  const serviceFile=path.join(directory,'service.json');await writeFile(serviceFile,JSON.stringify({url:'http://127.0.0.1:'+upstream.address().port+'/',token}));
  const child=spawn(process.execPath,[path.join(root,'workbench/server.mjs')],{cwd:root,windowsHide:true,stdio:['pipe','pipe','pipe'],env:{...process.env,PORT:'0',WORKBENCH_PYTHON:python,WORKBENCH_SERVICE_SESSION:serviceFile,WORKBENCH_PROXY_SESSION:path.join(directory,'proxy.json'),WORKBENCH_CONTROL_STDIN:'1'}});
  let stderr='';child.stderr.on('data',b=>{stderr+=b;});
  t.after(async()=>{if(child.exitCode!==null||child.signalCode!==null)return;const exited=once(child,'exit');child.stdin.end('shutdown\n');await exited;});
  const [line]=await Promise.race([once(createInterface({input:child.stdout}),'line'),once(child,'exit').then(([code])=>{throw Error('proxy exited '+code+': '+stderr);})]);
  const ready=JSON.parse(line),session=JSON.parse(await readFile(path.join(directory,'proxy.json'),'utf8'));
  const get=route=>new Promise((resolve,reject)=>{const started=Date.now();http.get(new URL(route,ready.url),{headers:{Authorization:'Bearer '+session.token,Origin:ready.url}},res=>{const chunks=[];res.on('data',b=>chunks.push(b));res.on('end',()=>resolve({status:res.statusCode,body:Buffer.concat(chunks).toString(),ms:Date.now()-started}));}).on('error',error=>resolve({status:0,body:error.message,ms:Date.now()-started}));});
  // When an export context and an ordinary run read cross the actual proxy concurrently.
  const [exportResult,ordinary]=await Promise.all([get('/api/v1/runs/run_a/exports'),get('/api/v1/runs/run_a')]);
  // Then the export response arrives intact after the slow upstream, and the ordinary route still ends unsuccessfully at the former 15 s deadlines.
  assert.equal(exportResult.status,200,exportResult.body);assert.deepEqual(JSON.parse(exportResult.body),{route:'/api/v1/runs/run_a/exports'});assert.ok(exportResult.ms>=SLOW_MS-100);
  assert.ok([0,502].includes(ordinary.status),JSON.stringify(ordinary));assert.ok(ordinary.ms>=14000&&ordinary.ms<SLOW_MS,String(ordinary.ms));
});
