import http from 'node:http';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {spawn,spawnSync} from 'node:child_process';
import {inspectEnvelope} from './dist/records.js';
const root=fileURLToPath(new URL('.',import.meta.url));
const port=Number(process.env.PORT??4173);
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
    const url=new URL(req.url,'http://127.0.0.1');
    if(req.method==='GET'&&url.pathname==='/api/health')return json(res,200,{status:'ok',node:process.version,python:version.stdout.trim(),model:'generic-awd-1.0.0',cfd:'not-integrated-controlled-solver-blocked'});
    if(req.method==='POST'&&url.pathname==='/api/validate'){
      if(req.headers.origin&&!['http://127.0.0.1:'+port,'http://localhost:'+port].includes(req.headers.origin))return json(res,403,{error:'Origin denied'});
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
    if(!(pathname==='/'||pathname==='/index.html'||pathname==='/style.css'||pathname.startsWith('/dist/')||pathname.startsWith('/node_modules/three/build/')||pathname.startsWith('/node_modules/three/examples/jsm/')))return json(res,404,{error:'Not found'});
    const target=path.resolve(root,'.'+(pathname==='/'?'/index.html':pathname));
    if(!target.startsWith(root)||!['.html','.css','.js'].includes(path.extname(target)))return json(res,403,{error:'Path denied'});
    const content=await readFile(target);res.writeHead(200,{'Content-Type':({'.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8'})[path.extname(target)],'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});res.end(content);
  }catch(e){if(!res.headersSent)json(res,e?.code==='ENOENT'?404:500,{error:e instanceof Error?e.message:String(e)});else res.end();}
});
server.listen(port,'127.0.0.1',()=>console.log(`Vehicle Workbench http://127.0.0.1:${port} | ${version.stdout.trim()} | CFD not integrated`));
