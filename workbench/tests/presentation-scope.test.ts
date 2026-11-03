import test from 'node:test';
import assert from 'node:assert/strict';
import {appendSpeedPlot600, createCardPanel120, createSpeedPlot600, HistoryScopeError, pushCardPanel120} from '../src/ui/presentation-history.ts';
import type {HistoryKey} from '../src/ui/presentation-history.ts';
import {TelemetryHistories} from '../src/ui/telemetry.ts';
import {NativeRunControls} from '../src/ui/run-controls.ts';
import {writeFileSync} from 'node:fs';
import type {NativeJob, NativeRun, NativeSample, ResetAck} from '../src/native-client.ts';

// Read-only real boundary modules. These URLs work at both workbench/tests and out/tests depths.
const {API, NativeClient, NativeError, digest}: typeof import('../src/native-client.ts') =
  await import(new URL('../src/native-client.ts', import.meta.url).href);
const {SessionStore}: typeof import('../src/session-store.ts') =
  await import(new URL('../src/session-store.ts', import.meta.url).href);
const key: HistoryKey = {runId: 'run_scope', generation: 1, side: 'A'};
const telemetry = {timeS: 1, speedMps: 10, engineAvailable: false} as const;
class MemoryStorage {
  private value: string | null = null;
  getItem(): string | null {return this.value;}
  setItem(_key: string, value: string): void {this.value = value;}
}
async function fixture() {
  const identity = {model: 'legacy', modelVersion: 'fixture', integrator: 'fixture', configId: 'config',
    configSha256: 'a'.repeat(64), geometrySha256: 'b'.repeat(64), backendVersion: 'fixture', binarySha256: 'c'.repeat(64)};
  const sample = (generation: number, acceptedStep: number): NativeSample => ({generation, acceptedStep, status: 'paused',
    model: 'legacy', modelVersion: 'fixture', integrator: 'fixture', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP',
    scientificStatus: 'unvalidated', durable: false, sides: [{id: 'A', powertrain: 'electric', extended: null, quantities: [],
      motion: {timeS: acceptedStep, speedMps: 10, positionM: acceptedStep * 10, accelerationMps2: 0, aeroForceN: 0, roadGrade: 0}}]});
  const artifacts = await Promise.all([[sample(1, 0), sample(1, 1)], [sample(2, 0)]].map(async (samples, i) => {
    const bytes = new TextEncoder().encode(JSON.stringify(samples));
    return {artifactId: 'batch_' + i, sha256: await digest(bytes), bytes, samples};
  }));
  const job = (generation: number, step: number, sequence: number): NativeJob => ({runId: key.runId, state: 'ready',
    status: {generation, acceptedStep: step, committedStep: step, lastCommandSequence: sequence, identity, durable: true,
      recordingStatus: 'recording', engineeringValidation: 'pending', scientificStatus: 'unvalidated'},
    artifacts: generation === 1 ? artifacts.slice(0, 1) : artifacts, error: null, process: null});
  const previous: NativeRun = {job: job(1, 1, 3), samples: artifacts[0]?.samples ?? [], artifacts: artifacts.slice(0, 1)};
  let current = previous.job, posts = 0;
  const wire = (j: NativeJob) => ({...j, status: {...j.status, apiVersion: API, kind: 'status', units: 'SI', coordinates: 'RH_X_FORWARD_Y_LEFT_Z_UP'},
    ...(j.reset ? {reset: {...j.reset, apiVersion: API, kind: 'resetAck'}} : {})});
  // Synthetic in-memory transport only: no socket, service, native worker or solver.
  const transport: typeof fetch = async (input, init) => {
    if (init?.method === 'POST') {
      ++posts; const request: unknown = JSON.parse(String(init.body));
      assert.ok(typeof request === 'object' && request !== null && 'idempotencyKey' in request && 'commandSequence' in request);
      assert.equal(Reflect.get(request, 'command'), 'reset');
      const reset: ResetAck = {runId: key.runId, idempotencyKey: String(request.idempotencyKey), commandSequence: Number(request.commandSequence),
        parentGeneration: 1, parentAcceptedStep: 1, parentJournalSha256: 'd'.repeat(64), generation: 2, acceptedStep: 0, committedStep: 0,
        journalSha256: 'e'.repeat(64), durable: true, nativeAcknowledged: true};
      current = {...job(2, 0, 4), reset}; return Response.json(wire(current));
    }
    assert.equal(init?.method, 'GET');
    const artifact = artifacts.find(a => String(input).includes('/artifacts/' + a.artifactId + '?'));
    if (artifact) return Response.json({...artifact, totalBytes: artifact.bytes.length, offset: 0, nextOffset: null,
      data: btoa(String.fromCharCode(...artifact.bytes))});
    assert.equal(String(input), '/api/v1/runs/' + key.runId);
    return Response.json(wire(current));
  };
  return {client: new NativeClient('', transport), previous, posts: () => posts};
}
for (const changed of [{...key, runId: 'other'}, {...key, generation: 2}, {...key, side: 'B' as const}]) {
  test(`B01 mismatched scope ${JSON.stringify(changed)} cannot append or reset either buffer`, () => {
    // Given two buffers bound to the original run/generation/side.
    const card = pushCardPanel120(createCardPanel120(key), key, {timeS: 10, speedKmh: 36});
    const plot = appendSpeedPlot600(createSpeedPlot600(key), key, {...telemetry, timeS: 10});
    // When an observation with a different scope and backwards time is offered.
    assert.throws(() => pushCardPanel120(card, changed, {timeS: 0, speedKmh: 0}), HistoryScopeError);
    assert.throws(() => appendSpeedPlot600(plot, changed, {...telemetry, timeS: 0}), HistoryScopeError);
    // Then a key mismatch does not authorize a reset.
    assert.deepEqual(card.speedKmh, [36]); assert.equal(plot.speeds[0]?.timeS, 10);
  });
}
test('B02 same-time A/B histories remain isolated', () => {
  // Given independent states for A and B.
  const bKey = {...key, side: 'B'} as const, a = createCardPanel120(key), b = createCardPanel120(bKey);
  // When each side presents a different speed at the same time.
  const aNext = pushCardPanel120(a, key, {timeS: 1, speedKmh: 36}), bNext = pushCardPanel120(b, bKey, {timeS: 1, speedKmh: 72});
  // Then neither capacity nor dedup state crosses sides.
  assert.deepEqual(aNext.speedKmh, [36]); assert.deepEqual(bNext.speedKmh, [72]); assert.deepEqual(a.speedKmh, []);
});
test('B03 binding copies the key instead of retaining caller-mutable identity', () => {
  // Given a mutable integration-local key.
  const mutable = {...key}, card = createCardPanel120(mutable), plot = createSpeedPlot600(mutable);
  // When the caller reuses that object for a new selection.
  mutable.generation = 2;
  // Then the original histories remain bound to generation 1.
  assert.equal(card.key.generation, 1); assert.equal(plot.key.generation, 1);
});
test('B04 existing SessionStore refuses an unconfirmed generation despite an extra confirmation flag', async () => {
  // Given a persisted parent and a valid wire reset which has not completed client readback.
  const {client, previous} = await fixture(), memory = new MemoryStorage(), store = new SessionStore(memory); store.accept(previous);
  const card = pushCardPanel120(createCardPanel120(key), key, {timeS: 1, speedKmh: 36});
  const receipt = await client.command(previous.job, 'reset'), unconfirmed = {job: receipt.job, samples: [], artifacts: [], confirmed: true};
  const saved = memory.getItem();
  // When an integration first offers that unconfirmed object to the existing authority boundary.
  assert.throws(() => store.accept(unconfirmed), NativeError);
  // Then saved generation and the old presentation prefix remain untouched.
  assert.equal(memory.getItem(), saved); assert.deepEqual(card.speedKmh, [36]); assert.equal(card.key.generation, 1);
});
test('B05 a GET reset acknowledgement alone cannot authorize presentation reset', async () => {
  // Given a completed POST whose explicit intent receipt is withheld from readback.
  const {client, previous, posts} = await fixture(); await client.command(previous.job, 'reset');
  const plot = appendSpeedPlot600(createSpeedPlot600(key), key, telemetry);
  // When ordinary readback sees another generation without the receipt.
  await assert.rejects(() => client.read(key.runId, previous), {code: 'StaleGeneration'});
  // Then no extra POST or candidate reset occurred.
  assert.equal(posts(), 1); assert.equal(plot.key.generation, 1); assert.equal(plot.speeds.length, 1);
});
test('B06 explicit receipt/readback plus SessionStore acceptance permits a separately bound new generation', async () => {
  // Given accepted old-generation histories and original scientific artifact bytes.
  const {client, previous, posts} = await fixture(), memory = new MemoryStorage(), store = new SessionStore(memory); store.accept(previous);
  const card = pushCardPanel120(createCardPanel120(key), key, {timeS: 1, speedKmh: 36});
  const oldBytes = previous.artifacts[0]?.bytes.slice();
  // When the existing client verifies intent/ACK/readback, and the store accepts it before any new binding.
  const receipt = await client.command(previous.job, 'reset'), next = await client.read(key.runId, previous, receipt); store.accept(next);
  const record = store.records.at(-1); assert.ok(record); assert.equal(record.generation, 2);
  assert.ok(record.generation !== null);
  const newKey: HistoryKey = {runId: record.runId, generation: record.generation, side: 'A'};
  const newCard = pushCardPanel120(createCardPanel120(newKey), newKey, {timeS: 0, speedKmh: 36});
  // Then old history/journal survive, while the confirmed generation has its own initial trend.
  assert.equal(posts(), 1); assert.deepEqual(store.records.map(r => r.generation), [1, 2]);
  assert.equal(card.key.generation, 1); assert.deepEqual(card.speedKmh, [36]); assert.equal(newCard.key.generation, 2);
  assert.deepEqual(newCard.speedKmh, [36]); assert.deepEqual(next.artifacts[0]?.bytes, oldBytes);
  assert.deepEqual(next.history?.map(g => [g.generation, g.samples.length]), [[1, 2], [2, 1]]);
});

test('IReset01 actual GUI binding keeps the old history through POST and receipt-less GET, then retains both confirmed generations',async()=>{
  // Given the unchanged real client/store with synthetic transport and an accepted GUI history.
  const {client,previous,posts}=await fixture(),store=new SessionStore(new MemoryStorage()),histories=new TelemetryHistories();
  histories.accept(store,previous);const before=histories.forGeneration(key.runId,1)[0];assert.ok(before);
  // When reset POST completes but verified readback has not, then the actual receipt is supplied.
  const receipt=await client.command(previous.job,'reset');
  assert.equal(histories.forGeneration(key.runId,1)[0],before);assert.equal(histories.forGeneration(key.runId,2).length,0);
  await assert.rejects(()=>client.read(key.runId,previous),{code:'StaleGeneration'});
  assert.equal(histories.forGeneration(key.runId,1)[0],before);
  const next=await client.read(key.runId,previous,receipt);histories.accept(store,next);
  // Then confirmation creates a separate zero-time observation without clearing/relabeling the old one or journal.
  assert.equal(posts(),1);assert.equal(histories.forGeneration(key.runId,1)[0],before);
  assert.equal(histories.forGeneration(key.runId,2)[0]?.plot.speeds[0]?.timeS,0);
  assert.deepEqual(next.artifacts[0]?.bytes,previous.artifacts[0]?.bytes);
  assert.deepEqual(store.records.map(r=>r.generation),[1,2]);
});

test('IReset02 real controls retain GUI history while reset POST and verified readback are independently held',async t=>{
  // Given the production controls/client/store/binding and a minimal non-rendering DOM seam.
  class ControlNode {
    textContent='';className='';type='';disabled=false;title='';readonly dataset:Record<string,string>={};
    readonly children:ControlNode[]=[];readonly attributes=new Map<string,string>();
    append(...nodes:ControlNode[]):void{this.children.push(...nodes);}
    replaceChildren(...nodes:ControlNode[]):void{this.children.length=0;this.append(...nodes);}
    addEventListener():void{}
    setAttribute(name:string,value:string):void{this.attributes.set(name,value);}
    dispatchEvent():boolean{return true;}
    remove():void{}
  }
  const old=Reflect.get(globalThis,'document');Reflect.set(globalThis,'document',{createElement:()=>new ControlNode()});
  t.after(()=>{if(old===undefined)Reflect.deleteProperty(globalThis,'document');else Reflect.set(globalThis,'document',old);});
  const {client,previous,posts}=await fixture(),store=new SessionStore(new MemoryStorage()),histories=new TelemetryHistories();
  let releasePost:(()=>void)|undefined,releaseRead:(()=>void)|undefined,enteredRead:(()=>void)|undefined;
  const postGate=new Promise<void>(resolve=>{releasePost=resolve;}),readGate=new Promise<void>(resolve=>{releaseRead=resolve;}),readEntered=new Promise<void>(resolve=>{enteredRead=resolve;});
  const controls=new NativeRunControls(document.createElement('div'),{
    command:async(...args)=>{await postGate;return client.command(...args);},
    read:async(...args)=>{enteredRead?.();await readGate;return client.read(...args);},
  },run=>histories.accept(store,run));t.after(()=>controls.dispose());controls.select(previous);
  const before=histories.forGeneration(key.runId,1)[0],phases:unknown[]=[];
  const capture=(phase:string)=>phases.push({phase,pending:controls.commandPending,posts:posts(),records:store.records.map(r=>r.generation),oldRetained:histories.forGeneration(key.runId,1)[0]===before,newGenerationCount:histories.forGeneration(key.runId,2).length});
  // When both asynchronous stages are held by explicit gates, then released in order.
  const executing=controls.execute('reset');capture('POST held');
  assert.equal(controls.commandPending,'reset');assert.equal(histories.forGeneration(key.runId,1)[0],before);
  assert.equal(histories.forGeneration(key.runId,2).length,0);assert.equal(posts(),0);
  assert.ok(releasePost);releasePost();await readEntered;capture('readback held');
  assert.equal(posts(),1);assert.equal(controls.commandPending,'reset');assert.equal(histories.forGeneration(key.runId,1)[0],before);
  assert.equal(histories.forGeneration(key.runId,2).length,0);assert.deepEqual(store.records.map(r=>r.generation),[1]);
  assert.ok(releaseRead);releaseRead();assert.equal(await executing,true);capture('confirmed acceptance');
  // Then the real callback creates only the accepted new tuple, retaining old history and scientific records.
  assert.equal(controls.commandPending,null);assert.equal(histories.forGeneration(key.runId,1)[0],before);
  assert.equal(histories.forGeneration(key.runId,2).length,1);assert.deepEqual(store.records.map(r=>r.generation),[1,2]);
  if(process.env.HISTORY_UI_EVIDENCE)writeFileSync(process.env.HISTORY_UI_EVIDENCE+'/IReset02-held-phases.unit.json',JSON.stringify({surface:'synthetic transport and non-rendering DOM unit, not real native QA',phases},null,2));
});
