import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {displayHash,readNativeDisplay,loadNativeDisplay,DisplayError} from '../src/display-loader.ts';

// Rejection fixtures only. Positive replay requires the explicit native integration invocation.
const zero='0'.repeat(64),trust={manifestSha256:zero,displayAssetHash:zero,sourceInputSha256:zero};
test('unadmitted manifest rejects before requesting native binary',async()=>{
  // Given a manifest that was not admitted by the native producer.
  const bytes=new TextEncoder().encode('{}'),requested:string[]=[];
  // When the consumer pins a different manifest identity.
  await assert.rejects(readNativeDisplay(async name=>{requested.push(name);return bytes;},trust),{code:'Hash',field:'manifest'});
  // Then no binary or display object can be accepted.
  assert.deepEqual(requested,['display.json']);
});
test('invalid UTF8 rejects even with a matching manifest hash',async()=>{
  // Given invalid manifest encoding with its exact byte hash.
  const bytes=new Uint8Array([255,254]),expected={...trust,manifestSha256:await displayHash(bytes)};
  // When manifest parsing crosses the input boundary.
  await assert.rejects(readNativeDisplay(async()=>bytes,expected),{code:'Format',field:'JSON/UTF-8'});
  // Then no native packet is returned.
});
test('unsupported schema rejects without native geometry',async()=>{
  // Given a foreign manifest with a matching byte root.
  const bytes=new TextEncoder().encode('{"schema":"foreign"}'),expected={...trust,manifestSha256:await displayHash(bytes)};
  // When the schema is parsed.
  await assert.rejects(readNativeDisplay(async()=>bytes,expected),{code:'Format',field:'schema'});
  // Then the foreign geometry is rejected.
});
test('missing HTTP manifest reports transport failure',async()=>{
  // Given a real, isolated endpoint with no display asset.
  const server=createServer((_req,res)=>{res.writeHead(404);res.end();});await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{const address=server.address();assert.ok(address&&typeof address==='object');
    // When the consumer requests the missing manifest.
    await assert.rejects(loadNativeDisplay({baseUrl:`http://127.0.0.1:${address.port}/`,trust}),e=>e instanceof DisplayError&&e.code==='Asset'&&e.field==='display.json: HTTP 404');
    // Then the actual HTTP status remains observable.
  }finally{await new Promise<void>((resolve,reject)=>server.close(e=>e?reject(e):resolve()));}
});
test('cancelled transport cannot become a successful packet',async()=>{
  // Given an already cancelled caller and a real endpoint.
  const server=createServer((_req,res)=>{res.writeHead(404);res.end();});await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{const address=server.address();assert.ok(address&&typeof address==='object');
    // When transport starts with the cancelled signal.
    await assert.rejects(loadNativeDisplay({baseUrl:`http://127.0.0.1:${address.port}/`,trust,signal:AbortSignal.abort()}),{code:'Asset'});
    // Then no default native scene is produced.
  }finally{await new Promise<void>((resolve,reject)=>server.close(e=>e?reject(e):resolve()));}
});
test('invalid asset URL reports a typed transport error',async()=>{
  // Given an invalid caller URL.
  // When URL construction occurs at the transport boundary.
  await assert.rejects(loadNativeDisplay({baseUrl:'http://[invalid',trust}),{code:'Asset'});
  // Then the caller receives an explicit typed failure, never a substitute display.
});
