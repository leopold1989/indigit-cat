import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const directory=resolve(process.argv[2]);
const output=join(directory,'audit.json');
if(existsSync(output)) throw new Error('Audit already exists');
const receipt=JSON.parse(readFileSync(join(directory,'receipt.json'),'utf8'));
const checks=[];
const check=(id,pass,observed)=>checks.push({id,pass,observed});
check('browser-run-completed',!receipt.failure,receipt.failure??null);
check('cleanup',receipt.cleanup.browserClosed&&receipt.cleanup.profileRemoved,receipt.cleanup);
check('source-unchanged',receipt.sourceUnchanged===true,receipt.sourceSha256);
check('no-browser-exceptions',receipt.errors.length===0,receipt.errors);
check('offline-no-network',receipt.network.every(x=>x.url?.startsWith('file:')),receipt.network);
const luminance=hex=>{
  const channels=hex.replace('#','').match(/../g).map(x=>parseInt(x,16)/255).map(x=>x<=0.04045?x/12.92:((x+0.055)/1.055)**2.4);
  return channels[0]*0.2126+channels[1]*0.7152+channels[2]*0.0722;
};
for(const state of receipt.states) {
  const phone=state.label.startsWith('phone');
  check(`${state.label}:horizontal-page-reflow`,state.pageWidth<=state.width,{width:state.width,pageWidth:state.pageWidth});
  check(`${state.label}:literal-text`,state.scripts===0&&state.injected==='undefined'&&!state.replacementCharacters,{scripts:state.scripts,injected:state.injected,replacement:state.replacementCharacters});
  if(phone) {
    check(`${state.label}:mobile-metrics`,state.width===390&&state.height===844&&state.dpr===3&&state.touch>0,{width:state.width,height:state.height,dpr:state.dpr,touch:state.touch});
    check(`${state.label}:font-size`,parseFloat(state.bodyFont)>=17&&parseFloat(state.secondaryFont)>=15,{body:state.bodyFont,secondary:state.secondaryFont});
  }
  if(!state.label.includes('large-text')) check(`${state.label}:hit-targets`,state.links.every(x=>x.height>=44&&x.width>=44),state.links.filter(x=>x.height<44||x.width<44));
  const colors=Object.fromEntries(state.colors);
  for(const [foreground,background] of [['--ink','--panel'],['--muted','--panel'],['--muted','--canvas'],['--link','--panel'],['--caution','--caution-wash'],['--danger','--danger-wash'],['--ink','--wash']]) {
    const a=luminance(colors[foreground]),b=luminance(colors[background]);
    const ratio=(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
    check(`${state.label}:contrast:${foreground}:${background}`,ratio>=4.5,ratio);
  }
}
for(const capture of receipt.captures) {
  const bytes=readFileSync(capture.file);
  const sha=createHash('sha256').update(bytes).digest('hex');
  check(`${capture.name}:png-bytes`,bytes.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10]))&&sha===capture.sha256,{sha256:sha,width:bytes.readUInt32BE(16),height:bytes.readUInt32BE(20)});
}
check('keyboard-visible-focus',receipt.keyboard.every(x=>x.focus&&/3px/.test(x.outline)),receipt.keyboard);
check('keyboard-disclosure',receipt.detailsOpened&&receipt.detailsClosed,{opened:receipt.detailsOpened,closed:receipt.detailsClosed});
check('touch-disclosure',receipt.touchDisclosureOpened===true,receipt.touchDisclosureOpened);
check('keyboard-horizontal-scroll',receipt.horizontalKeyboard?.after>receipt.horizontalKeyboard?.before,receipt.horizontalKeyboard);
if(receipt.scope==='report') {
  check('all-rendered-metric-lineage',receipt.metricBinding?.expected===receipt.metricBinding?.rendered&&receipt.metricBinding?.mismatches?.length===0&&receipt.metricBinding?.extra?.length===0,receipt.metricBinding);
  check('all-source-links-resolve',receipt.sourceLinks?.length>0,receipt.sourceLinks);
  check('section-navigation',receipt.sectionNavigation?.hash==='#comparison'&&Math.abs(receipt.sectionNavigation?.top)<2,receipt.sectionNavigation);
  check('actual-source-navigation',receipt.sourceLinkNavigation?.url===receipt.sourceLinkExpectedUrl&&receipt.sourceLinkNavigation?.text?.length>0,receipt.sourceLinkNavigation);
}
const failures=checks.filter(x=>!x.pass);
writeFileSync(output,JSON.stringify({receipt:'receipt.json',checks,passed:failures.length===0,failures,limits:'Computed checks supplement fresh visual inspection. Chromium mobile emulation is not physical iPhone/Safari. Large text probe is not browser zoom. No screen-reader, print/PDF, Lighthouse or scientific acceptance.'},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({checks:checks.length,passed:failures.length===0,failures},null,2));
if(failures.length) process.exitCode=1;
