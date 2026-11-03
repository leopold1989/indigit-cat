import {writeFileSync as shippingWrite,appendFileSync as shippingAppend} from 'node:fs';
import {createHash as shippingHash} from 'node:crypto';
const shippingTraceRoot="C:/Users/94720/Documents/Codex/2026-10-31/task/vehicle-three-workbench/.omo/evidence/three-qt-full/current-candidate-task15-acceptance-20261103T091437Z/ui/static";let shippingCount=0,shippingBytes=0;
function shippingOriginal(req,status,body,payload){
  const id=req.headers['x-task15-shipping-id'];if(typeof id!=='string'||!/^[bn][a-f0-9]{32}_[0-9]+$/.test(id))throw Error('Shipping correlation missing');
  if(++shippingCount>4096||(shippingBytes+=payload.length)>268435456||payload.length>1048576)throw Error('Shipping raw-response budget exceeded');
  const digest=b=>shippingHash('sha256').update(b).digest('hex');
  shippingWrite(shippingTraceRoot+'/'+id+'.response.bin',payload,{flag:'wx'});
  shippingWrite(shippingTraceRoot+'/'+id+'.request.bin',body,{flag:'wx'});
  shippingAppend(shippingTraceRoot+'/index.ndjson',JSON.stringify({id,route:req.url,method:req.method,status,requestBytes:body.length,requestSha256:digest(body),bytes:payload.length,sha256:digest(payload)})+'\n');return id;
}
import http from 'node:http';
import {readFile,writeFile,unlink,realpath} from 'node:fs/promises';
import {randomBytes,timingSafeEqual} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {spawn,spawnSync} from 'node:child_process';
import {inspectEnvelope} from './dist/records.js';
import {createGeometryAssetDelivery} from './geometry-assets.mjs';
const root=fileURLToPath(new URL('.',import.meta.url));
const port=Number(process.env.PORT??4173);
const sessionToken=randomBytes(32).toString('base64url');
const sessionFile=process.env.WORKBENCH_PROXY_SESSION;
const service=process.env.WORKBENCH_SERVICE_SESSION?JSON.parse(await readFile(process.env.WORKBENCH_SERVICE_SESSION,'utf8')):null;
const geometryAssets=await createGeometryAssetDelivery({descriptorPath:process.env.WORKBENCH_GEOMETRY_ADMISSION,descriptorSha256:process.env.WORKBENCH_GEOMETRY_ADMISSION_SHA256});
let displayAssets;
if(service){const u=new URL(service.url);if(u.protocol!=='http:'||u.hostname!=='127.0.0.1'||u.username||u.password||u.pathname!=='/'||u.search||u.hash||!u.port||typeof service.token!=='string')throw new Error('Loopback service descriptor required');}
let authority,origin;
const fail=(res,status,code,reason)=>json(res,status,{apiVersion:'workbench-api-v1',kind:'error',error:{code,pointer:'',reason,retryable:false,evidenceRefs:[]}});
function authenticated(req){const actual=Buffer.from(req.headers.authorization??'');const expected=Buffer.from('Bearer '+sessionToken);return actual.length===expected.length&&timingSafeEqual(actual,expected);}
async function discard(req,limit){
  if(req.readableEnded||(!req.headers['content-length']&&!req.headers['transfer-encoding']))return;
  await new Promise(resolve=>{let bytes=0;const finish=()=>{clearTimeout(timer);req.pause();resolve();};const timer=setTimeout(finish,1000);req.on('data',chunk=>{bytes+=chunk.length;if(bytes>limit)finish();});req.once('end',finish);req.once('error',finish);req.resume();});
}
async function proxy(req,res){
  if(!authenticated(req)){await discard(req,1114112);return fail(res,401,'UnsafePath','Session token denied');}
  if(!service)return fail(res,503,'ExecutionFailed','Native service not configured');
  if(req.headers['transfer-encoding'])return fail(res,400,'InvalidType','Chunked transfer denied');
  let body=Buffer.alloc(0);
  if(req.method==='POST'){
    const length=req.headers['content-length'];
    if(!/^[0-9]{1,10}$/.test(length??''))return fail(res,411,'InvalidType','Content-Length required');
    if(Number(length)>1048576){
      // Discard only a bounded window before closing so Windows can deliver 413
      // without resetting a peer that already sent its body. Nothing is parsed.
      await discard(req,1114112);
      return fail(res,413,'ResourceExceeded','Body exceeds 1 MiB');
    }
    const chunks=[];let total=0;for await(const chunk of req){total+=chunk.length;if(total>1048576)return fail(res,413,'ResourceExceeded','Body exceeds 1 MiB');chunks.push(chunk);}
    body=Buffer.concat(chunks);if(body.length!==Number(length))return fail(res,400,'InvalidJson','Incomplete body');
  }else if(req.method!=='GET')return fail(res,405,'UnsupportedCombination','Method denied');
  await new Promise(resolve=>{
    const headers={Authorization:'Bearer '+service.token,Origin:service.url,'Content-Type':'application/json'};
    if(req.method==='POST')headers['Content-Length']=String(body.length);
    const upstream=http.request(new URL(req.url,service.url),{method:req.method,headers,timeout:15000},response=>{
      let chunks=[],bytes=0;response.on('data',chunk=>{bytes+=chunk.length;if(bytes>1048576){upstream.destroy(new Error('Upstream response bound'));return;}chunks.push(chunk);});
      response.on('end',()=>{if(!res.headersSent){const payload=Buffer.concat(chunks),shippingId=shippingOriginal(req,response.statusCode,body,payload);res.writeHead(response.statusCode,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Connection':'close','X-Task15-Observer-Body-Bytes':String(payload.length),'X-Task15-Shipping-Id':shippingId});res.end(payload);}resolve();});
      response.on('error',()=>{if(!res.headersSent)fail(res,502,'ExecutionFailed','Upstream response failed');resolve();});
    });
    upstream.on('timeout',()=>upstream.destroy(new Error('Upstream deadline')));
    upstream.on('error',()=>{if(!res.headersSent)fail(res,502,'ExecutionFailed','Native service unavailable');resolve();});
    upstream.end(body);
  });
}
const python=process.env.WORKBENCH_PYTHON??'python';
const version=spawnSync(python,['--version'],{encoding:'utf8',windowsHide:true});
if(version.status!==0||!version.stdout.trim().startsWith('Python 3.12.6')) throw new Error('Python 3.12.6 required; set WORKBENCH_PYTHON to the verified executable.');
let validating=false;
function json(res,status,value){res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'});res.end(JSON.stringify(value));}
function reference(envelope){return new Promise((resolve,reject)=>{
  const child=spawn(python,[path.join(root,'reference.py')],{cwd:root,windowsHide:true,stdio:['pipe','pipe','pipe']});
  let output='',error='';const timeout=setTimeout(()=>{child.kill();reject(new Error('Python独立校验超时'));},60000);
  child.on('error',e=>{clearTimeout(timeout);reject(e);});
  child.stdout.on('data',data=>{output+=data;if(output.length>1000000){child.kill();reject(new Error('校验输出超限'));}});
  child.stderr.on('data',data=>{error+=data;});
  child.on('close',code=>{clearTimeout(timeout);if(code!==0)reject(new Error(`Python校验失败(${code}): ${error.slice(0,500)}`));else {try{resolve(JSON.parse(output));}catch{reject(new Error('Python校验输出不是JSON'));}}});
  child.stdin.on('error',()=>{});child.stdin.end(JSON.stringify(envelope));
});}
const server=http.createServer(async(req,res)=>{
  try{
    res.setHeader('Connection','close');
    if(req.headers.host!==authority){await discard(req,26000001);return fail(res,403,'UnsafePath','Host denied');}
    if(req.headers.origin&&req.headers.origin!==origin){await discard(req,26000001);return fail(res,403,'UnsafePath','Origin denied');}
    if(req.url.includes('..')||req.url.includes('%')||req.url.includes('\\')||!req.url.startsWith('/')||req.url.startsWith('//'))return fail(res,403,'UnsafePath','Path denied');
    const url=new URL(req.url,origin);
    if(geometryAssets(req,res,url))return;
    if(url.pathname.startsWith('/assets/native-display/')){
      displayAssets??=import('./native-display-assets.mjs').then(({createNativeDisplayAssetDelivery})=>createNativeDisplayAssetDelivery({descriptorPath:process.env.WORKBENCH_DISPLAY_ADMISSION,descriptorSha256:process.env.WORKBENCH_DISPLAY_ADMISSION_SHA256,canonicalBody:geometryAssets.canonicalBody}));
      return (await displayAssets)(req,res,url);
    }
    if(req.method==='GET'&&url.pathname==='/api/v1/session'&&!url.search)return json(res,200,{token:sessionToken});
    if(url.pathname.startsWith('/api/v1/'))return await proxy(req,res);
    if(req.method==='GET'&&url.pathname==='/api/health')return json(res,200,{status:'ok',node:process.version,python:version.stdout.trim(),model:'generic-awd-1.0.0',cfd:'not-integrated-controlled-solver-blocked'});
    if(req.method==='POST'&&url.pathname==='/api/validate'){
      if(req.headers.origin&&req.headers.origin!==origin)return json(res,403,{error:'Origin denied'});
      if(validating)return json(res,409,{error:'另一个数据包正在校验，请稍后重试'});
      validating=true;
      try{
        const chunks=[];let bytes=0;for await(const chunk of req){bytes+=chunk.length;if(bytes>26000000)return json(res,413,{error:'数据包超过26MB限制'});chunks.push(chunk);}
        const envelope=JSON.parse(Buffer.concat(chunks).toString('utf8'));const basic=await inspectEnvelope(envelope);
        if(basic.verdict.status==='rejected')return json(res,200,basic.verdict);
        const independent=await reference(envelope);
        return json(res,200,{...independent,checks:[...basic.verdict.checks,...independent.checks]});
      }finally{validating=false;}
    }
    if(req.method!=='GET')return json(res,405,{error:'Method not allowed'});
    const pathname=decodeURIComponent(url.pathname);
    const physicsCatalog=pathname==='/contracts/physics-catalog-v1.json'&&!req.url.includes('?')&&!req.url.includes('#');
    if(!(physicsCatalog||pathname==='/'||pathname==='/index.html'||pathname==='/style.css'||pathname.startsWith('/dist/')||pathname.startsWith('/node_modules/three/build/')||pathname.startsWith('/node_modules/three/examples/jsm/')))return json(res,404,{error:'Not found'});
    const target=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));
    if(!target.startsWith(root)||(!physicsCatalog&&!['.html','.css','.js'].includes(path.extname(target))))return json(res,403,{error:'Path denied'});
    const resolved=await realpath(target);if(!resolved.startsWith(root))return fail(res,403,'UnsafePath','Path denied');
    const content=await readFile(resolved);res.writeHead(200,{'Content-Type':physicsCatalog?'application/json; charset=utf-8':({'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8'})[path.extname(target)],'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(content);
  }catch(e){if(!res.headersSent)json(res,e?.code==='ENOENT'?404:500,{error:e instanceof Error?e.message:String(e)});else res.end();}
});
server.maxConnections=32;server.requestTimeout=5000;server.headersTimeout=5000;server.timeout=15000;
server.listen(port,'127.0.0.1',async()=>{
  authority='127.0.0.1:'+server.address().port;origin='http://'+authority;
  if(sessionFile)await writeFile(sessionFile,JSON.stringify({url:origin,token:sessionToken}),{flag:'wx',mode:0o600});
  console.log(JSON.stringify({url:origin,sessionFile:sessionFile??null,python:version.stdout.trim()}));
});
let stopping=false;
async function shutdown(){if(stopping)return;stopping=true;server.close(async()=>{if(sessionFile)await unlink(sessionFile);process.exitCode=0;});server.closeIdleConnections();}
process.on('SIGINT',shutdown);process.on('SIGTERM',shutdown);
if(process.env.WORKBENCH_CONTROL_STDIN==='1'){process.stdin.setEncoding('utf8');process.stdin.on('data',data=>{if(data.trim()==='shutdown')void shutdown();});process.stdin.on('end',()=>void shutdown());}
