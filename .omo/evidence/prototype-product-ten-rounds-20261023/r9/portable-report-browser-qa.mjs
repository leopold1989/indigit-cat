import { createHash } from 'node:crypto';
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import { loadOmowright } from 'file:///C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills/browser/scripts/omowright.mjs';

const [cliReceiptArg, outputArg] = process.argv.slice(2);
if (!cliReceiptArg || !outputArg) throw new Error('Expected root CLI receipt and new browser evidence output');
const cli = JSON.parse(readFileSync(cliReceiptArg, 'utf8'));
if (!cli.passed) throw new Error('Cannot validate a failing bundle candidate');
const output = resolve(outputArg);
if (existsSync(output)) throw new Error('Browser evidence must be new');
mkdirSync(output, { recursive: true });
const ownedParent = realpathSync('C:/Users/leiwu/AppData/Local/Temp/indigit-r9-r10.e4jFYJ');
const profile = mkdtempSync(join(ownedParent, 'r9-browser-'));
const browserPath = 'C:/Users/leiwu/AppData/Local/ms-playwright/chromium_headless_shell-1237/chrome-headless-shell-win64/chrome-headless-shell.exe';
const hash = file => createHash('sha256').update(readFileSync(file)).digest('hex');
const receipt = { started: new Date().toISOString(), purpose: 'Transport/integration acceptance of byte-identical R8 offline reports inside moved R9 bundles; not a new UI redesign or scientific validation', cliReceipt: realpathSync(cliReceiptArg), cliReceiptSha256: hash(cliReceiptArg), profile, browserPath, browserSha256: hash(browserPath), engineSetting: process.env.OMO_BROWSER_ENGINE ?? null, captures: [], pages: [], errors: [], requests: [], checks: [], cleanup: {}, passed: false };
const check = (label, pass, detail) => { receipt.checks.push({ label, pass, detail }); if (!pass) throw new Error(label); };
let browser;
try {
  const { omowright: o } = await loadOmowright();
  browser = await o.connectPipe({ browserPath, browserArgs: ['--headless', '--no-first-run', '--user-data-dir=' + profile], storageRoot: profile, spawnOptions: { windowsHide: true }, commandTimeoutMs: 15000, readinessTimeoutMs: 15000 });
  receipt.version = await browser.cdp.send('Browser.getVersion');
  receipt.pid = browser.browserProcess?.pid;
  const page = await browser.newTab('about:blank');
  const sid = await page.resolveSessionId();
  browser.cdp.on('Runtime.exceptionThrown', event => receipt.errors.push(event));
  browser.cdp.on('Network.requestWillBeSent', event => receipt.requests.push({ url: event.request?.url, type: event.type }));
  await page.cdp.send('Network.enable', {}, sid);
  const frame = () => page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
  async function capture(name) {
    await frame();
    const data = await page.screenshot();
    check(name + ': PNG signature', data.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])), null);
    const file = join(output, name + '.png');
    writeFileSync(file, data, { flag: 'wx' });
    const state = await page.evaluate(() => ({ width: innerWidth, height: innerHeight, dpr: devicePixelRatio, x: scrollX, y: scrollY }));
    const width = data.readUInt32BE(16), height = data.readUInt32BE(20);
    check(name + ': actual device pixel dimensions', width === Math.round(state.width * state.dpr) && height === Math.round(state.height * state.dpr), { pngWidth:width, pngHeight:height, ...state });
    receipt.captures.push({ name, file, pngWidth:width, pngHeight:height, sha256: hash(file), ...state });
  }
  const devices = [['phone','iphone-14'], ['desktop','desktop-1440'], ['wide',{ width:1920,height:1080,deviceScaleFactor:1,mobile:false,hasTouch:false }]];
  for (const bundle of cli.bundles) {
    const root = realpathSync(bundle.sealed);
    const htmlPaths = Object.keys(bundle.sealedTree).filter(path => !path.includes('/') && path.endsWith('.html'));
    check(bundle.name + ': exactly the authored report retained', htmlPaths.length === 1, htmlPaths);
    const file = join(root, htmlPaths[0]), before = hash(file), url = pathToFileURL(file).href;
    const report = { name: bundle.name, file, sha256: before, states: [], links: [] };
    receipt.pages.push(report);
    check(bundle.name + ': archived report byte match', bundle.sealedTree[htmlPaths[0]].sha256 === before, null);
    for (const [deviceName, device] of devices) {
      for (const theme of ['light','dark']) {
        await page.goto(url, { waitUntil:'load' });
        await o.emulate(page, device);
        await page.cdp.send('Emulation.setEmulatedMedia', { features: [{ name:'prefers-color-scheme',value:theme }, { name:'prefers-reduced-motion',value:'reduce' }] }, sid);
        await frame();
        const state = await page.evaluate(() => ({ title:document.title,width:innerWidth,height:innerHeight,dpr:devicePixelRatio,touch:navigator.maxTouchPoints,dark:matchMedia('(prefers-color-scheme: dark)').matches,pageWidth:document.documentElement.scrollWidth,scripts:document.scripts.length,scientificLimit:document.body.innerText.includes('未校准研究原型'),replacement:document.body.innerText.includes('\ufffd'),landmarks:[...document.querySelectorAll('header,nav,main,footer')].map(e=>e.tagName) }));
        report.states.push({ device:deviceName,theme,...state });
        check(bundle.name + ' ' + deviceName + ' ' + theme + ': report text and overflow', state.scientificLimit && !state.replacement && state.pageWidth <= state.width && state.scripts === 0 && state.dark === (theme === 'dark'), state);
        if (deviceName === 'phone') check(bundle.name + ': true mobile emulation', state.width === 390 && state.dpr === 3 && state.touch > 0, state);
        const prefix = bundle.name + '-' + deviceName + '-' + theme;
        await capture(prefix + '-top');
        if (deviceName === 'desktop' && theme === 'light') {
          report.sections = await page.evaluate(() => [...document.querySelectorAll('main > section')].map(e => ({ id:e.id,title:e.querySelector('h2')?.textContent })));
          for (const [index, section] of report.sections.entries()) {
            await page.evaluate(id => document.getElementById(id).scrollIntoView(), section.id);
            await capture(prefix + '-section-' + index);
          }
        }
        await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
        await capture(prefix + '-end');
      }
    }
    await page.goto(url, { waitUntil:'load' });
    await o.emulate(page, 'desktop-1440');
    report.snapshot = o.compactSnapshot(await page.snapshot());
    const observed = await page.evaluate(() => [...document.querySelectorAll('a.artifact-link')].map(e=>({text:e.textContent,href:e.getAttribute('href')})));
    for (const link of observed) {
      check(bundle.name + ': source link relative', link.href.startsWith('./'), link);
      const target = realpathSync(join(root, decodeURIComponent(link.href.slice(2))));
      check(bundle.name + ': source link contained in bundle', target.startsWith(root + sep), { target });
      const relativePath = target.slice(root.length + 1).split(sep).join('/');
      check(bundle.name + ': source link hash bound', bundle.sealedTree[relativePath]?.sha256 === hash(target), { relativePath });
      report.links.push({ ...link,target,sha256:hash(target) });
    }
    const nav = await page.evaluate(() => document.querySelector('nav a[href="#comparison"]')?.getAttribute('href'));
    check(bundle.name + ': comparison navigation exists', nav === '#comparison', null);
    await page.locator('nav a[href="#comparison"]').click();
    await frame();
    report.navigation = await page.evaluate(() => ({ hash:location.hash,top:document.querySelector('#comparison').getBoundingClientRect().top }));
    check(bundle.name + ': section navigation works', report.navigation.hash === '#comparison' && report.navigation.top >= 0 && report.navigation.top < 900, report.navigation);
    await capture(bundle.name + '-navigation');
    await page.goto(url, { waitUntil:'load' });
    await o.emulate(page, 'iphone-14');
    report.touchSnapshot = o.compactSnapshot(await page.snapshot());
    const touch = await page.evaluate(() => { const e=document.querySelector('summary'); if(!e)return null; e.scrollIntoView({block:'center'}); const r=e.getBoundingClientRect(); return {x:r.x+Math.min(r.width/2,100),y:r.y+r.height/2}; });
    check(bundle.name + ': metric disclosure available', touch !== null, null);
    await page.cdp.send('Input.dispatchTouchEvent', { type:'touchStart',touchPoints:[touch] }, sid);
    await page.cdp.send('Input.dispatchTouchEvent', { type:'touchEnd',touchPoints:[] }, sid);
    await frame();
    check(bundle.name + ': touch opens disclosure', await page.evaluate(() => document.querySelector('details').open), null);
    await capture(bundle.name + '-touch-disclosure');
    await page.goto(url, { waitUntil:'load' });
    await o.emulate(page, 'desktop-1440');
    const sourceLink = observed.find(link=>link.href.endsWith('.manifest.json')) ?? observed.find(link=>link.href.endsWith('.json'));
    check(bundle.name + ': native source link available', Boolean(sourceLink), null);
    report.sourceSnapshot = o.compactSnapshot(await page.snapshot());
    await page.locator('a.artifact-link[href="' + sourceLink.href + '"]').click();
    await frame();
    report.openedSource = await page.evaluate(() => ({ url:location.href,text:document.body.innerText.slice(0,300) }));
    check(bundle.name + ': actual source navigation', report.openedSource.url === new URL(sourceLink.href,url).href && report.openedSource.text.length > 0, report.openedSource);
    await capture(bundle.name + '-source-opened');
    check(bundle.name + ': report remained byte-identical', hash(file) === before, null);
  }
  check('No JavaScript runtime exceptions', receipt.errors.length === 0, receipt.errors);
  check('Offline report made no HTTP requests', !receipt.requests.some(x=>/^https?:/i.test(x.url ?? '')), receipt.requests);
  receipt.passed = true;
} catch (error) {
  receipt.failure = { message:error.message,stack:error.stack }; process.exitCode = 1;
} finally {
  if (browser) {
    try { await browser.close(); receipt.cleanup.browserClosed = true; }
    catch (error) { receipt.cleanup.closeError = error.message; process.exitCode = 1; }
  }
  const current = realpathSync(profile);
  if (dirname(current) !== ownedParent || !current.startsWith(ownedParent + sep + 'r9-browser-') || lstatSync(profile).isSymbolicLink()) throw new Error('Unsafe browser profile cleanup target');
  if (receipt.cleanup.browserClosed) {
    rmSync(current, { recursive:true });
    receipt.cleanup.profileRemoved = !existsSync(current);
  }
  receipt.finished = new Date().toISOString();
  writeFileSync(join(output, 'receipt.json'), JSON.stringify(receipt,null,2) + '\n', { flag:'wx' });
  console.log(JSON.stringify({ passed:receipt.passed,pages:receipt.pages.length,captures:receipt.captures.length,failure:receipt.failure,cleanup:receipt.cleanup }));
}
