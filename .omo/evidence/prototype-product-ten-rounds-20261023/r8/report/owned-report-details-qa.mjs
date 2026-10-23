import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdirSync,mkdtempSync,readFileSync,realpathSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {loadOmowright} from 'file:///C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';

const root=resolve('.omo/evidence/prototype-product-ten-rounds-20261023/r8/report');
const output=join(root,'owned-report-details-v1');
if(existsSync(output)) throw new Error('Refusing to replace evidence');
mkdirSync(output);
const profile=mkdtempSync(join(tmpdir(),'indigit-r8-owned-'));
const browserPath='C:/Users/leiwu/AppData/Local/ms-playwright/chromium_headless_shell-1237/chrome-headless-shell-win64/chrome-headless-shell.exe';
const hash=path=>createHash('sha256').update(readFileSync(path)).digest('hex');
const receipt={started:new Date().toISOString(),browserPath,browserSha256:hash(browserPath),profile,states:[],captures:[],errors:[],cleanup:{},passed:false};
let browser;
try {
  const {omowright:o}=await loadOmowright();
  browser=await o.connectPipe({browserPath,browserArgs:['--headless','--no-first-run',`--user-data-dir=${profile}`],storageRoot:profile,spawnOptions:{windowsHide:true},commandTimeoutMs:15000,readinessTimeoutMs:15000});
  receipt.version=await browser.cdp.send('Browser.getVersion');
  const page=await browser.newTab('about:blank');
  const sid=await page.resolveSessionId();
  browser.cdp.on('Runtime.exceptionThrown',event=>receipt.errors.push(event));
  const frame=()=>page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
  async function capture(name) {
    await frame();
    const png=await page.screenshot();
    if(!png.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))) throw new Error('Invalid PNG');
    const file=join(output,name+'.png');
    writeFileSync(file,png,{flag:'wx'});
    receipt.captures.push({name,file,width:png.readUInt32BE(16),height:png.readUInt32BE(20),sha256:hash(file)});
  }
  for(const name of ['legacy','ev','missing']) {
    const source=realpathSync(join(root,'root-windows-copies',name,'review 中文.html'));
    const before=hash(source);
    for(const [device,theme] of [['desktop-1440','dark'],['iphone-14','light']]) {
      await page.goto(pathToFileURL(source).href,{waitUntil:'load'});
      await o.emulate(page,device);
      await page.cdp.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-color-scheme',value:theme}]},sid);
      await frame();
      const snapshot=o.compactSnapshot(await page.snapshot());
      const point=await page.evaluate(()=>{
        const summary=document.querySelector('#records table tbody tr details > summary');
        if(!summary) throw new Error('Metric disclosure missing');
        summary.scrollIntoView({block:'center',inline:'center'});
        const r=summary.getBoundingClientRect();
        return {x:r.x+r.width/2,y:r.y+r.height/2};
      });
      await page.cdp.send('Input.dispatchMouseEvent',{type:'mousePressed',...point,button:'left',clickCount:1},sid);
      await page.cdp.send('Input.dispatchMouseEvent',{type:'mouseReleased',...point,button:'left',clickCount:1},sid);
      await frame();
      const state=await page.evaluate(()=>{
        const details=document.querySelector('#records table tbody tr details');
        const values=[...details.querySelectorAll('.facts > div')].map(e=>({name:e.querySelector('dt').textContent,value:e.querySelector('dd').textContent,visible:e.getBoundingClientRect().height>0}));
        const data={open:details.open,values,pageWidth:document.documentElement.scrollWidth,viewport:innerWidth};
        details.scrollIntoView({block:'start',inline:'center'});
        return data;
      });
      if(!state.open||state.values.length!==8||state.values.some(x=>!x.visible)||state.pageWidth>state.viewport) throw new Error('Metric disclosure not usable');
      receipt.states.push({name,device,theme,source,sha256:before,point,snapshot,...state});
      await capture(name+'-'+device+'-lineage');
      await page.evaluate(()=>{
        const details=document.querySelector('#records table tbody tr details');
        [...details.querySelectorAll('.facts > div')].find(e=>e.querySelector('dt').textContent==='CSV SHA-256').scrollIntoView({block:'center',inline:'center'});
      });
      await capture(name+'-'+device+'-lineage-end');
    }
    if(before!==hash(source)) throw new Error('Report source changed');
  }
  if(receipt.errors.length) throw new Error('Browser runtime exception');
  receipt.passed=true;
} catch(error) {
  receipt.failure={message:error.message,stack:error.stack}; process.exitCode=1;
} finally {
  if(browser) {
    try {await browser.close();receipt.cleanup.browserClosed=true;}
    catch(error) {receipt.cleanup.closeError=error.message;process.exitCode=1;}
  }
  const actual=realpathSync(profile),temp=realpathSync(tmpdir());
  if(!actual.startsWith(temp+sep)||dirname(actual)!==temp||!actual.split(sep).at(-1).startsWith('indigit-r8-owned-')||lstatSync(profile).isSymbolicLink()) throw new Error('Unsafe profile cleanup');
  if(receipt.cleanup.browserClosed) {rmSync(actual,{recursive:true});receipt.cleanup.profileRemoved=!existsSync(profile);}
  receipt.finished=new Date().toISOString();
  writeFileSync(join(output,'receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({passed:receipt.passed,states:receipt.states.length,captures:receipt.captures.length,failure:receipt.failure,cleanup:receipt.cleanup}));
}
