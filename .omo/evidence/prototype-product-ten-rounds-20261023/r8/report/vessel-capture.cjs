// Task-owned QA helper. The installed Vessel connector is not a product dependency.
const fs=require('node:fs'), path=require('node:path'), crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {createRequire}=require('node:module');
const pkg='C:/Users/leiwu/AppData/Roaming/npm/node_modules/@quanta-intellect/vessel-browser';
const vesselRequire=createRequire(pkg+'/package.json');
const {Client}=vesselRequire('@modelcontextprotocol/client');
const {StdioClientTransport}=vesselRequire('@modelcontextprotocol/client/stdio');
const [fileArg,label]=process.argv.slice(2);
if(!fileArg||!label||!/^[a-z0-9-]+$/.test(label))throw new Error('Usage: vessel-capture.cjs report.html label');
const report=path.resolve(fileArg), taskRoot=path.resolve(__dirname,'../../../../..');
if(!report.startsWith(taskRoot+path.sep)||!fs.statSync(report).isFile())throw new Error('Report must be a task-owned file');
const output=path.join(__dirname,'vessel-'+label);
fs.mkdirSync(output);
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
const receipt={report,label,sourceSha256:sha(fs.readFileSync(report)),actions:[],captures:[],temporaryScreenshots:[],cleanup:{tabClosed:false,connectionClosed:false},acceptedNotRun:['true mobile/phone emulation','DPR emulation','touch input','full light/dark viewport matrix']};
const client=new Client({name:'study-r8-vessel-qa',version:'1.0'},{capabilities:{}});
let ownedTab;
const textOf=result=>result.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');
async function call(name,args={}) {
  const result=await client.callTool({name,arguments:args});
  const text=textOf(result);
  receipt.actions.push({name,args,text});
  if(result.isError||/^Error[: ]/.test(text)||text.includes('\nException:'))throw new Error(name+': '+text);
  return result;
}
async function evaluate(expression) {
  const text=textOf(await call('vessel_devtools_execute_js',{expression:'JSON.stringify('+expression+')'}));
  return JSON.parse(text.replace(/^\[string\]\s*/,''));
}
async function frame(){await evaluate('(async()=>{await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return true;})()');}
async function shot(name) {
  const result=await call('screenshot');
  const item=result.content.find(x=>x.type==='image'&&x.mimeType==='image/png');
  if(!item)throw new Error('Screenshot returned no PNG');
  const data=Buffer.from(item.data,'base64');
  if(data.subarray(0,8).toString('hex')!=='89504e470d0a1a0a')throw new Error('Incorrect screenshot signature');
  const destination=path.join(output,name+'.png');
  fs.writeFileSync(destination,data,{flag:'wx'});
  const capture={name,path:destination,bytes:data.length,sha256:sha(data),width:data.readUInt32BE(16),height:data.readUInt32BE(20)};
  receipt.captures.push(capture);
  const temporary=textOf(result).match(/Saved to:\s*([^\r\n]+)/)?.[1];
  if(temporary)receipt.temporaryScreenshots.push(temporary.trim());
}
async function main(){
  try {
    await client.connect(new StdioClientTransport({command:'C:/Program Files/nodejs/node.exe',args:[pkg+'/scripts/mcp-stdio-proxy.js'],stderr:'pipe'}));
    const created=textOf(await call('create_tab',{url:'about:blank'}));
    ownedTab=created.match(/Created tab\s+([^\s]+)/)?.[1];
    if(!ownedTab)throw new Error('Cannot identify task-owned tab for cleanup');
    receipt.ownedTab=ownedTab;
    await call('switch_tab',{tabId:ownedTab});
    await call('vessel_devtools_network_log',{});
    await call('vessel_devtools_get_errors',{});
    await call('navigate',{url:pathToFileURL(report).href});
    await frame();
    receipt.dom=await evaluate(`({title:document.title,bodyText:document.body.innerText,viewport:{width:innerWidth,height:innerHeight,dpr:devicePixelRatio},theme:{dark:matchMedia('(prefers-color-scheme:dark)').matches,light:matchMedia('(prefers-color-scheme:light)').matches},documentHeight:document.documentElement.scrollHeight,scrollWidth:document.documentElement.scrollWidth,scriptCount:document.scripts.length,injected:globalThis.R8_INJECTED??null,images:[...document.images].map(x=>x.src),links:[...document.querySelectorAll('a')].map(x=>({text:x.textContent,href:x.getAttribute('href')})),headings:[...document.querySelectorAll('h1,h2,h3')].map(x=>({tag:x.tagName,text:x.textContent,id:x.id})),landmarks:{main:document.querySelectorAll('main').length,nav:document.querySelectorAll('nav').length},resources:performance.getEntriesByType('resource').map(x=>({name:x.name,type:x.initiatorType}))})`);
    const height=receipt.dom.documentHeight, step=Math.max(100,receipt.dom.viewport.height-80);
    if(height/step>80)throw new Error('Capture budget exceeded; inspect layout first');
    for(let y=0,i=0;y<height;y+=step,i++) {
      await evaluate(`(()=>{scrollTo(0,${y});return {x:scrollX,y:scrollY};})()`);
      await frame();
      await shot('page-'+String(i).padStart(3,'0'));
    }
    await evaluate('(()=>{scrollTo(0,document.documentElement.scrollHeight);return {x:scrollX,y:scrollY};})()');
    await frame();await shot('scroll-end');
    await evaluate('(()=>{scrollTo(0,0);document.activeElement?.blur();return true;})()');
    await call('press_key',{key:'Tab'});
    receipt.keyboard=await evaluate(`(()=>{const e=document.activeElement,s=getComputedStyle(e),r=e.getBoundingClientRect();return {tag:e.tagName,text:e.textContent,href:e.getAttribute('href'),outline:s.outline,focusVisible:e.matches(':focus-visible'),rect:{x:r.x,y:r.y,width:r.width,height:r.height}};})()`);
    await shot('keyboard-focus');
    receipt.network=textOf(await call('vessel_devtools_network_log',{}));
    receipt.errors=textOf(await call('vessel_devtools_get_errors',{}));
    receipt.finalSourceSha256=sha(fs.readFileSync(report));
    if(receipt.sourceSha256!==receipt.finalSourceSha256)throw new Error('Report changed during capture');
    receipt.status='CAPTURED_NOT_YET_VISUALLY_REVIEWED';
  } catch(error) {
    receipt.status='FAILED';receipt.failure=error.stack??String(error);process.exitCode=1;
  } finally {
    if(ownedTab){try{receipt.cleanup.closeResult=textOf(await call('close_tab',{tabId:ownedTab}));receipt.cleanup.tabClosed=receipt.cleanup.closeResult.includes('Closed tab '+ownedTab);}catch(error){receipt.cleanup.tabError=String(error);process.exitCode=1;}}
    try{await client.close();receipt.cleanup.connectionClosed=true;}catch(error){receipt.cleanup.connectionError=String(error);process.exitCode=1;}
    fs.writeFileSync(path.join(output,'receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
    console.log(JSON.stringify({status:receipt.status,captures:receipt.captures.length,receipt:path.join(output,'receipt.json'),cleanup:receipt.cleanup,failure:receipt.failure??null}));
  }
}
main();
