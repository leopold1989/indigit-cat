// Package the same gallery without file or network dependencies.
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const [output]=process.argv.slice(2);
const source=name=>new URL(name,import.meta.url);
// Git checkouts can use LF or CRLF. Keep the standalone deliverable byte-identical.
const read=name=>readFileSync(source(name),'utf8').replaceAll('\r\n','\n');
if(!output || !output.endsWith('.html') || resolve(output)===fileURLToPath(source('index.html'))) {
  throw Error('Use node bundle.mjs <output.html> and keep the source index.html intact');
}
const assets=Object.fromEntries(['rear','side','front'].map(name=>
  [name,readFileSync(source('art/'+name+'.png')).toString('base64')]
));
const boot=`const offlineArt=Object.fromEntries(Object.entries(${JSON.stringify(assets)}).map(([name,encoded])=>{
  const bytes=Uint8Array.from(atob(encoded),char=>char.charCodeAt(0));
  return [name,URL.createObjectURL(new Blob([bytes],{type:'image/png'}))];
}));`;
const html=read('index.html')
  .replace('<link rel="stylesheet" href="review.css">',()=>'<style>\n'+read('review.css')+'\n</style>')
  .replace(/<script src="([a-z]+\.js)"><\/script>/g,(_,file)=>{
    let code=read(file);
    if(file==='plates.js') {
      code=boot+'\n'+code.replace(`href="art/'+name+'.png"`,`href="'+offlineArt[name]+'"`);
    }
    return '<script>\n'+code+'\n</script>';
  });
if(/<script src=|<link rel="stylesheet"|href="art\//.test(html) || !html.includes('offlineArt[name]')) {
  throw Error('The gallery still references external files');
}
writeFileSync(output,html);
console.log('Bundled three illustrations and all ten proposals.');
