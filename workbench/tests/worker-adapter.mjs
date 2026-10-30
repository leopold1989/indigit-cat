import {parentPort} from 'node:worker_threads';
globalThis.self={postMessage:message=>parentPort.postMessage(message),onmessage:null};
await import('../src/solver-worker.ts');
parentPort.on('message',message=>globalThis.self.onmessage({data:message}));
parentPort.postMessage({type:'ready'});
