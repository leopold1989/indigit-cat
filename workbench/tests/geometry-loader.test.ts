import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {GeometryError,loadCanonicalBody,payloadHash,readCanonicalBody} from '../src/geometry-loader.ts';
import {finitePoint,rigidPose} from '../src/scene-tools.ts';

// Boundary rejections only. Successful native geometry belongs to the explicitly selected integration suite.
const hash='0'.repeat(64),trust={packageHash:hash,scientificGeometryHash:hash,sourceInputSha256:hash};
test('wrong root hash rejects before any package member is requested',async()=>{
  // Given bytes that have never been admitted by the native producer.
  const bytes=new TextEncoder().encode('{}'),requested:string[]=[];
  // When the caller supplies a different trusted root.
  await assert.rejects(readCanonicalBody(async name=>{requested.push(name);return bytes;},trust),{code:'Hash'});
  // Then no geometry/member fetch occurs.
  assert.deepEqual(requested,['package.canonical.json']);
});
test('changing caller trust after starting a read cannot admit a previously wrong root',async()=>{
  const bytes=new TextEncoder().encode('{}'),selected={...trust},requested:string[]=[];
  const validRoot=await payloadHash(bytes,'studio-package-1');
  const loading=readCanonicalBody(async name=>{requested.push(name);return bytes;},selected);
  selected.packageHash=validRoot;
  await assert.rejects(loading,{code:'Hash'});
  assert.deepEqual(requested,['package.canonical.json']);
});
test('invalid UTF8 rejects even when its byte root matches',async()=>{
  const bytes=new Uint8Array([255,254,253]);
  const expected={...trust,packageHash:await payloadHash(bytes,'studio-package-1')};
  await assert.rejects(readCanonicalBody(async()=>bytes,expected),{code:'Format'});
});
test('unsupported package schema rejects without constructing geometry',async()=>{
  const bytes=new TextEncoder().encode(JSON.stringify({schema:'foreign-package',manifest:{}}));
  const expected={...trust,packageHash:await payloadHash(bytes,'studio-package-1')};
  await assert.rejects(readCanonicalBody(async()=>bytes,expected),{code:'Format',field:'package schema'});
});
test('missing HTTP package rejects with the actual transport status',async()=>{
  // Given a real ephemeral HTTP endpoint with no package asset.
  const server=createServer((_req,res)=>{res.writeHead(404);res.end();});
  await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{
    const address=server.address();assert.ok(address&&typeof address==='object');
    await assert.rejects(loadCanonicalBody({baseUrl:'http://127.0.0.1:'+address.port+'/',trust}),error=>error instanceof GeometryError&&error.code==='Asset'&&error.field.includes('HTTP 404'));
  }finally{await new Promise<void>((resolve,reject)=>server.close(error=>error?reject(error):resolve()));}
});
test('cancelled package request never becomes an asset success',async()=>{
  const server=createServer((_req,res)=>{res.writeHead(404);res.end();});
  await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{const address=server.address();assert.ok(address&&typeof address==='object');
    await assert.rejects(loadCanonicalBody({baseUrl:'http://127.0.0.1:'+address.port+'/',trust,signal:AbortSignal.abort()}),{code:'Asset'});
  }finally{await new Promise<void>((resolve,reject)=>server.close(error=>error?reject(error):resolve()));}
});
test('nonfinite point and nonrigid pose reject at the display boundary',()=>{
  assert.throws(()=>finitePoint([NaN,0,0]),{code:'Transform'});
  assert.throws(()=>rigidPose({positionM:[0,0,0],quaternionWxyz:[2,0,0,0]}),{code:'Transform'});
});
