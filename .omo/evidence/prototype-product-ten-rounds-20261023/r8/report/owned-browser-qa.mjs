import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import { loadOmowright } from 'file:///C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';

const [sourceArg, outputArg, scope = 'primitive'] = process.argv.slice(2);
if (!sourceArg || !outputArg) throw new Error('Expected source HTML and new evidence directory');
const source = realpathSync(sourceArg);
const output = resolve(outputArg);
if (existsSync(output)) throw new Error('Evidence directory already exists');
mkdirSync(output, { recursive: true });
const browserPath = 'C:/Users/leiwu/AppData/Local/ms-playwright/chromium_headless_shell-1237/chrome-headless-shell-win64/chrome-headless-shell.exe';
const profile = mkdtempSync(join(tmpdir(), 'indigit-r8-owned-'));
const receipt = {
  started: new Date().toISOString(), source,
  sourceSha256: createHash('sha256').update(readFileSync(source)).digest('hex'),
  browserPath, browserSha256: createHash('sha256').update(readFileSync(browserPath)).digest('hex'),
  node: process.version, engineSetting: process.env.OMO_BROWSER_ENGINE ?? null, scope,
  profile, captures: [], states: [], errors: [], network: [], cleanup: {},
};
let browser;
try {
  const { omowright: o } = await loadOmowright();
  browser = await o.connectPipe({ browserPath, browserArgs: ['--headless', '--no-first-run', `--user-data-dir=${profile}`], storageRoot: profile, spawnOptions: { windowsHide: true }, commandTimeoutMs: 15000, readinessTimeoutMs: 15000 });
  receipt.pid = browser.browserProcess?.pid;
  receipt.version = await browser.cdp.send('Browser.getVersion');
  const page = await browser.newTab('about:blank');
  const sid = await page.resolveSessionId();
  browser.cdp.on('Runtime.exceptionThrown', event => receipt.errors.push(event));
  browser.cdp.on('Network.requestWillBeSent', event => receipt.network.push({ url: event.request?.url, type: event.type }));
  await page.cdp.send('Network.enable', {}, sid);
  const frame = () => page.evaluate(() => new Promise(resolveFrame => requestAnimationFrame(() => requestAnimationFrame(resolveFrame))));
  const capture = async name => {
    await frame();
    const buffer = await page.screenshot();
    if (!buffer.subarray(0, 8).equals(Buffer.from([137,80,78,71,13,10,26,10]))) throw new Error('Invalid PNG signature');
    const file = join(output, `${name}.png`);
    writeFileSync(file, buffer, { flag: 'wx' });
    receipt.captures.push({ name, file, width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20), sha256: createHash('sha256').update(buffer).digest('hex') });
  };
  const readState = async label => {
    const state = await page.evaluate(() => ({
      title: document.title, width: innerWidth, height: innerHeight, dpr: devicePixelRatio,
      touch: navigator.maxTouchPoints, ua: navigator.userAgent,
      dark: matchMedia('(prefers-color-scheme: dark)').matches,
      reducedMotion: matchMedia('(prefers-reduced-motion: reduce)').matches,
      pageWidth: document.documentElement.scrollWidth, pageHeight: document.documentElement.scrollHeight,
      bodyFont: getComputedStyle(document.body).fontSize,
      secondaryFont: getComputedStyle(document.querySelector('.facts') ?? document.body).fontSize,
      literalChinese: document.body.innerText.includes('未校准研究原型'), replacementCharacters: document.body.innerText.includes('\ufffd'),
      scripts: document.scripts.length, injected: typeof globalThis.R8_INJECTED,
      landmarks: [...document.querySelectorAll('header,nav,main,footer')].map(e => e.tagName),
      regions: [...document.querySelectorAll('.table-region')].map(e => ({ name: e.getAttribute('aria-label'), width: e.clientWidth, scrollWidth: e.scrollWidth, tabIndex: e.tabIndex })),
      links: [...document.querySelectorAll('a')].map(e => ({ text: e.textContent, href: e.getAttribute('href'), height: e.getBoundingClientRect().height, width: e.getBoundingClientRect().width })),
      colors: ['--canvas','--panel','--ink','--muted','--link','--wash','--caution','--caution-wash','--danger','--danger-wash','--focus'].map(k => [k,getComputedStyle(document.documentElement).getPropertyValue(k).trim()]),
    }));
    receipt.states.push({ label, ...state });
    console.log(JSON.stringify({ label, width: state.width, height: state.height, dpr: state.dpr, touch: state.touch, dark: state.dark, pageWidth: state.pageWidth, pageHeight: state.pageHeight }));
  };
  const devices = [
    ['phone', 'iphone-14'],
    ['desktop', 'desktop-1440'],
    ['wide', { width:1920,height:1080,deviceScaleFactor:1,mobile:false,hasTouch:false }],
  ];
  for (const [name, device] of devices) {
    for (const theme of ['light','dark']) {
      await page.goto(pathToFileURL(source).href, { waitUntil: 'load' });
      await o.emulate(page, device);
      await page.cdp.send('Emulation.setEmulatedMedia', { features: [{ name:'prefers-color-scheme',value:theme },{ name:'prefers-reduced-motion',value:'no-preference' }] }, sid);
      await frame();
      await readState(`${name}-${theme}`);
      await capture(`${name}-${theme}-top`);
      if (scope === 'report') {
        const sections = await page.evaluate(() => [...document.querySelectorAll('main > section')].map(e => ({ id:e.id,title:e.querySelector('h2')?.textContent })));
        for (const [index, section] of sections.entries()) {
          await page.evaluate(id => document.getElementById(id).scrollIntoView(), section.id);
          await capture(`${name}-${theme}-section-${index}-${section.id}`);
        }
      }
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await capture(`${name}-${theme}-end`);
    }
  }
  await page.goto(pathToFileURL(source).href, { waitUntil: 'load' });
  await o.emulate(page, 'desktop-1440');
  await page.cdp.send('Emulation.setEmulatedMedia', { features: [{name:'prefers-color-scheme',value:'light'},{name:'prefers-reduced-motion',value:'reduce'}] }, sid);
  const snapshot = o.compactSnapshot(await page.snapshot());
  writeFileSync(join(output, 'snapshot.json'), JSON.stringify(snapshot, null, 2), { flag: 'wx' });
  receipt.keyboard = [];
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press('Tab');
    receipt.keyboard.push(await page.evaluate(() => ({ tag:document.activeElement.tagName,text:document.activeElement.textContent.slice(0,150),focus:document.activeElement.matches(':focus-visible'),outline:getComputedStyle(document.activeElement).outline,summary:document.activeElement.tagName==='SUMMARY' })));
    if (i === 0) await capture('keyboard-first-focus');
    if (receipt.keyboard.at(-1).summary) {
      await capture('summary-focus');
      await page.keyboard.press('Enter');
      receipt.detailsOpened = await page.evaluate(() => document.activeElement.parentElement.open);
      await capture('summary-open');
      await page.keyboard.press('Enter');
      receipt.detailsClosed = await page.evaluate(() => !document.activeElement.parentElement.open);
      break;
    }
  }
  await readState('reduced-motion-keyboard');
  await page.goto(pathToFileURL(source).href, { waitUntil:'load' });
  await o.emulate(page, 'iphone-14');
  await frame();
  receipt.touchSnapshot = o.compactSnapshot(await page.snapshot());
  const tap = await page.evaluate(() => {
    const e = document.querySelector('summary');
    if (!e) return null;
    e.scrollIntoView({ block:'center' });
    const r=e.getBoundingClientRect();
    return {x:r.x + Math.min(r.width/2,100),y:r.y+r.height/2};
  });
  if (tap) {
    await page.cdp.send('Input.dispatchTouchEvent', { type:'touchStart',touchPoints:[tap] }, sid);
    await page.cdp.send('Input.dispatchTouchEvent', { type:'touchEnd',touchPoints:[] }, sid);
    await frame();
    receipt.touchDisclosureOpened = await page.evaluate(() => document.querySelector('details').open);
    await capture('phone-touch-disclosure');
  }
  const scrollRegion = await page.evaluate(() => {
    const e=[...document.querySelectorAll('.table-region')].find(e=>e.scrollWidth>e.clientWidth);
    if (!e) return null;
    e.scrollIntoView({block:'center'}); e.focus();
    return {name:e.getAttribute('aria-label'),before:e.scrollLeft};
  });
  if (scrollRegion) {
    for (let i=0;i<6;i++) await page.keyboard.press('ArrowRight');
    await frame();
    receipt.horizontalKeyboard = {...scrollRegion,after:await page.evaluate(()=>document.activeElement.scrollLeft)};
    await capture('phone-horizontal-keyboard');
  }
  await page.goto(pathToFileURL(source).href, {waitUntil:'load'});
  await o.emulate(page,'desktop-1440');
  await page.evaluate(() => { document.documentElement.style.fontSize='32px'; });
  await readState('large-text-200-percent-probe-not-browser-zoom');
  await capture('large-text-top');
  if (scope === 'report') {
    await page.goto(pathToFileURL(source).href, {waitUntil:'load'});
    await o.emulate(page,'desktop-1440');
    const cliEvidence=JSON.parse(readFileSync(join(dirname(dirname(source)),'..','root-report-cli-qa.json'),'utf8'));
    const oracle=cliEvidence.artifacts.find(x=>realpathSync(x.path)===source)?.oracle;
    if(!oracle) throw new Error('Missing current source-bound metric oracle');
    const rendered=await page.evaluate(()=>[...document.querySelectorAll('#records table tbody tr')].map(row=>{
      const cell=row.cells[0];
      return {name:cell.querySelector(':scope > code')?.textContent,value:cell.querySelector('.metric-value')?.textContent,state:cell.querySelector(':scope > .badge')?.textContent,
        facts:Object.fromEntries([...cell.querySelectorAll('details .facts > div')].map(e=>[e.querySelector('dt').textContent,e.querySelector('dd').textContent]))};
    }));
    receipt.metricBinding={expected:oracle.rows.length,rendered:rendered.length,index:oracle.index_sha256,
      mismatches:oracle.rows.filter(expected=>!rendered.some(actual=>JSON.stringify(actual)===JSON.stringify(expected))),
      extra:rendered.filter(actual=>!oracle.rows.some(expected=>JSON.stringify(actual)===JSON.stringify(expected)))};
    receipt.navigationSnapshot=o.compactSnapshot(await page.snapshot());
    await page.locator('nav a[href="#comparison"]').click();
    await frame();
    receipt.sectionNavigation=await page.evaluate(()=>({hash:location.hash,top:document.querySelector('#comparison').getBoundingClientRect().top}));
    await capture('section-link-activated');
    const links = await page.evaluate(() => [...document.querySelectorAll('a.artifact-link')].map(e=>({href:e.getAttribute('href'),text:e.textContent})));
    const studyRoot=dirname(source);
    receipt.sourceLinks=links.map(link=>{
      if(!link.href.startsWith('./')) throw new Error('Non-relative source link');
      const artifact=realpathSync(join(studyRoot,decodeURIComponent(link.href.slice(2))));
      if(!artifact.startsWith(studyRoot+sep)) throw new Error('Source link escapes study');
      return {...link,file:artifact,sha256:createHash('sha256').update(readFileSync(artifact)).digest('hex')};
    });
    const sourceLink=links.find(x=>x.href.endsWith('.manifest.json')) ?? links.find(x=>x.href.endsWith('.json'));
    if(sourceLink) {
      receipt.sourceLinkExpectedUrl=new URL(sourceLink.href,pathToFileURL(source)).href;
      receipt.sourceLinkSnapshot=o.compactSnapshot(await page.snapshot());
      const selector=`a.artifact-link[href="${sourceLink.href}"]`;
      await page.locator(selector).hover();
      await capture('source-link-hover');
      await page.locator(selector).click();
      await frame();
      receipt.sourceLinkNavigation=await page.evaluate(()=>({url:location.href,text:document.body.innerText.slice(0,300)}));
      await capture('source-link-opened');
    }
  }
  receipt.sourceUnchanged = receipt.sourceSha256 === createHash('sha256').update(readFileSync(source)).digest('hex');
} catch (error) {
  receipt.failure = { name:error.name, message:error.message, stack:error.stack };
  process.exitCode = 1;
} finally {
  if (browser) {
    try { await browser.close(); receipt.cleanup.browserClosed = true; }
    catch (error) { receipt.cleanup.closeError = error.message; process.exitCode = 1; }
  }
  const realProfile = realpathSync(profile);
  const tempRoot = realpathSync(tmpdir());
  if (!realProfile.startsWith(tempRoot + sep) || dirname(realProfile) !== tempRoot || !realProfile.split(sep).at(-1).startsWith('indigit-r8-owned-') || lstatSync(profile).isSymbolicLink()) throw new Error('Unsafe profile cleanup target');
  if (receipt.cleanup.browserClosed) {
    try { rmSync(realProfile, { recursive:true }); receipt.cleanup.profileRemoved = !existsSync(realProfile); }
    catch (error) { receipt.cleanup.profileError = error.message; process.exitCode = 1; }
  }
  receipt.finished = new Date().toISOString();
  writeFileSync(join(output,'receipt.json'), JSON.stringify(receipt,null,2) + '\n', { flag:'wx' });
  console.log(JSON.stringify({ captures:receipt.captures.length, failure:receipt.failure, cleanup:receipt.cleanup }));
}
