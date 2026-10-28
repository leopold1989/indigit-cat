// Offline artifact sanity check only. Does not compile/run Qt or physics.
const fs = require('fs'), vm = require('vm'), path = require('path');
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, 'design-review/scene-upgrade.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const context = new Proxy({}, {get: (o,k) => o[k] || (()=>{})});
const elements = {};
const element = id => elements[id] ||= {
    value: id==='grade'?'0':id==='mode'?'road':'', checked:false,
    clientWidth:1400,clientHeight:650,getContext:()=>context,
    addEventListener:()=>{},setPointerCapture:()=>{}
};
const sandbox = {console,Math,URLSearchParams,location:{search:''},devicePixelRatio:1,window:{},
    document:{getElementById:element,querySelectorAll:()=>[]}};
vm.createContext(sandbox);
vm.runInContext(script, sandbox, {timeout:5000});
const result = vm.runInContext(`({count:mesh.length,finite:mesh.every(f=>f.p.every(p=>[p.x,p.y,p.z].every(Number.isFinite)))})`, sandbox);
if(result.count<1000 || !result.finite) throw Error('Invalid source mesh: '+JSON.stringify(result));
for(const grade of [-30,0,30]) for(const mode of ['road','tunnel']) {
    elements.grade.value=String(grade);elements.mode.value=mode;
    vm.runInContext('draw()', sandbox, {timeout:5000});
}
console.log('Offline source-geometry artifact sanity: '+result.count+' finite shell quads; road/tunnel at -30/0/+30%. Not Qt verification.');
