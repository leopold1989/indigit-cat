import test from 'node:test';
import assert from 'node:assert/strict';
import { createParallelScheduler, ParallelContractError } from '../src/studio-design/parallel.ts';
import type {
  ParallelChallengeRequest,
  ParallelChallengeResponse,
  ParallelChange,
  ParallelLaneContext,
  ParallelLaneId,
  ParallelLanePort,
  ParallelProposeRequest,
  ParallelProposeResponse,
  ParallelResultDelivery,
  ParallelRunState,
  ParallelScheduler,
} from '../src/studio-design/parallel.ts';

type LipSnapshot = { lip: { heightMm: number }; note: string };

const TASK_TEXT = '设计两款尾唇，保留尾门开合和尾灯区域';
const PROPOSE_KEYS = ['constraints', 'designVersion', 'laneId', 'requestId', 'snapshot', 'taskText'];
const CONTEXT_KEYS = ['designVersion', 'requestId', 'signal'];
const CHALLENGE_KEYS = ['designVersion', 'laneId', 'original', 'peerOriginal', 'requestId', 'round'];

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

async function settle(): Promise<void> {
  await new Promise((resolve) => setImmediate(resolve));
}

function heightChange(value: number, assurance: 'assumption' | 'validated' = 'assumption'): ParallelChange {
  return {
    id: 'height',
    part: 'rear-lip',
    parameter: 'height',
    unit: 'mm',
    op: 'set',
    value,
    assurance,
  };
}

function candidateFor(
  request: ParallelProposeRequest<unknown>,
  summary: string,
  options?: { changes?: readonly ParallelChange[]; reasoning?: string; requestId?: string; designVersion?: string },
): ParallelProposeResponse {
  const candidate = {
    requestId: options?.requestId ?? request.requestId,
    designVersion: options?.designVersion ?? request.designVersion,
    laneId: request.laneId,
    summary,
    changes: options?.changes ?? [heightChange(25)],
    missing: [{ id: 'mass', item: '质量未知' }],
    evidenceRefs: [] as const,
    suggestedTests: [] as const,
    reasoning: options?.reasoning,
  };
  return { status: 'candidate', candidate } as ParallelProposeResponse;
}

function revisionFor(request: ParallelChallengeRequest, summary: string): ParallelChallengeResponse {
  return {
    status: 'revision',
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1,
      summary,
      changes: [heightChange(40)],
      evidenceRefs: [{ id: 'e1', ref: 'local:mass-unknown' }],
      objections: [{ id: 'o1', text: '质量未知', changeId: 'height' }],
      suggestedTests: [{ id: 't1', text: '核对尾门开合间隙' }],
    },
  };
}

function inputFor(snapshot: LipSnapshot = { lip: { heightMm: 25 }, note: 'original' }, designVersion = 'dv-1') {
  return {
    designVersion,
    snapshot,
    constraints: [{ id: 'mass', statement: '含安装件不超过 3 kg' }],
    taskText: TASK_TEXT,
  };
}

function assertUnvalidated(state: ParallelRunState<unknown>): void {
  assert.equal(state.scientificValidation, 'unvalidated');
  assert.equal(state.approval, 'not-approved');
  assert.equal(state.mainVersionWritten, false);
  assert.equal(state.contractId, 'studio-design-parallel-v1');
  assert.equal(state.challengeRounds, 1);
  walk(state);
}

function walk(value: unknown): void {
  if (typeof value === 'string') {
    assert.notEqual(value, 'validated');
    assert.notEqual(value, 'approved');
    assert.notEqual(value, 'scientific-pass');
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) walk(item);
    return;
  }
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      assert.notEqual(key, 'reasoning');
      assert.notEqual(key, 'validated');
      walk(item);
    }
  }
}

function port(handlers: {
  propose: ParallelLanePort<LipSnapshot>['propose'];
  challenge?: ParallelLanePort<LipSnapshot>['challenge'];
  lane2Available?: boolean;
}): { lane1: ParallelLanePort<LipSnapshot>; lane2: ParallelLanePort<LipSnapshot> } {
  const challenge = handlers.challenge ?? ((request: ParallelChallengeRequest) => Promise.resolve(revisionFor(request, `revised-${request.laneId}`)));
  const make = (laneId: ParallelLaneId, available: boolean): ParallelLanePort<LipSnapshot> => ({
    laneId,
    available,
    propose: handlers.propose,
    challenge,
  });
  return { lane1: make('lane-1', true), lane2: make('lane-2', handlers.lane2Available ?? true) };
}

test('barrier: both lanes start before either proposal returns', { timeout: 5000 }, async () => {
  let entered = 0;
  let open!: () => void;
  let both!: () => void;
  const hold = new Promise<void>((resolve) => { open = resolve; });
  const started = new Promise<void>((resolve) => { both = resolve; });
  const events: string[] = [];
  const requests: Partial<Record<ParallelLaneId, ParallelProposeRequest<LipSnapshot>>> = {};
  const contexts: Partial<Record<ParallelLaneId, ParallelLaneContext>> = {};
  const ports = port({
    async propose(request, context) {
      requests[request.laneId] = request;
      contexts[request.laneId] = context;
      events.push(`propose-start:${request.laneId}`);
      entered += 1;
      if (entered === 2) both();
      await hold;
      events.push(`propose-end:${request.laneId}`);
      return candidateFor(request, request.laneId, { reasoning: 'hidden chain' });
    },
    challenge(request) {
      events.push(`challenge:${request.laneId}`);
      assert.deepEqual(Object.keys(request).sort(), CHALLENGE_KEYS);
      assert.equal(request.round, 1);
      assert.equal(request.peerOriginal.laneId === request.laneId, false);
      assert.equal(Object.hasOwn(request, 'reasoning'), false);
      return Promise.resolve(revisionFor(request, `revised-${request.laneId}`));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const snapshot = { lip: { heightMm: 25 }, note: 'original' };
  const constraints = [{ id: 'mass', statement: '含安装件不超过 3 kg' }];
  const pending = scheduler.start({ designVersion: 'dv-1', snapshot, constraints, taskText: TASK_TEXT });
  await started;
  assert.equal(entered, 2);
  assert.deepEqual(events, ['propose-start:lane-1', 'propose-start:lane-2']);
  const mid = scheduler.current();
  assert.ok(mid);
  assert.equal(mid.phase, 'proposing');
  assert.equal(mid.status, 'running');
  assert.equal(mid.engagement, 'dual');
  assert.equal(mid.slots['lane-1'].original, null);
  assert.equal(mid.slots['lane-2'].original, null);
  assert.deepEqual(mid.calls.propose, { 'lane-1': 1, 'lane-2': 1 });
  assert.deepEqual(mid.calls.challenge, { 'lane-1': 0, 'lane-2': 0 });
  const left = requests['lane-1'];
  const right = requests['lane-2'];
  assert.ok(left && right && contexts['lane-1'] && contexts['lane-2']);
  assert.deepEqual(Object.keys(left).sort(), PROPOSE_KEYS);
  assert.deepEqual(Object.keys(right).sort(), PROPOSE_KEYS);
  assert.deepEqual(Object.keys(contexts['lane-1']).sort(), CONTEXT_KEYS);
  assert.equal(left.snapshot, right.snapshot);
  assert.equal(left.constraints, right.constraints);
  assert.equal(left.taskText, right.taskText);
  assert.equal(left.taskText, TASK_TEXT);
  assert.equal(left.snapshot, mid.input.snapshot);
  assert.equal(left.snapshot.lip.heightMm, 25);
  assert.equal(Object.isFrozen(left), true);
  assert.equal(Object.isFrozen(left.snapshot), true);
  assert.equal(Object.isFrozen(left.snapshot.lip), true);
  assert.equal(contexts['lane-1'].signal.aborted, false);
  assert.throws(() => { left.snapshot.lip.heightMm = 1; }, TypeError);
  assert.throws(() => scheduler.start(inputFor()), (error: unknown) => error instanceof ParallelContractError && error.code === 'task-active');
  open();
  const done = await pending;
  assert.equal(done.status, 'complete');
  assert.equal(done.engagement, 'dual');
  assert.equal(done.slots['lane-1'].original?.summary, 'lane-1');
  assert.equal(done.slots['lane-2'].original?.summary, 'lane-2');
  assert.equal(done.slots['lane-1'].revision?.summary, 'revised-lane-1');
  assert.equal(done.records[0]?.original?.summary, 'lane-1');
  assert.equal(done.records[0]?.revision?.summary, 'revised-lane-1');
  assert.equal(Object.hasOwn(done.slots['lane-1'].original ?? {}, 'reasoning'), false);
  assert.equal(done.calls.challenge['lane-1'], 1);
  assert.equal(done.calls.challenge['lane-2'], 1);
  const challengeAt = events.findIndex((item) => item.startsWith('challenge'));
  const end1 = events.indexOf('propose-end:lane-1');
  const end2 = events.indexOf('propose-end:lane-2');
  assert.ok(end1 >= 0 && end2 >= 0 && challengeAt > end1 && challengeAt > end2);
  assert.equal(done.slots['lane-1'].revision?.evidenceRefs[0]?.ref, 'local:mass-unknown');
  assert.equal(done.slots['lane-1'].revision?.objections[0]?.text, '质量未知');
  assert.equal(done.slots['lane-1'].revision?.suggestedTests[0]?.text, '核对尾门开合间隙');
  assertUnvalidated(done);
});

test('reverse completion seals each lane on its own record', { timeout: 5000 }, async () => {
  const boxes = {
    'lane-1': deferred<string>(),
    'lane-2': deferred<string>(),
  };
  const events: string[] = [];
  const peers: string[] = [];
  const ports = port({
    propose(request) {
      events.push(`start:${request.laneId}`);
      const box = boxes[request.laneId];
      return box.promise.then((summary) => {
        events.push(`end:${request.laneId}`);
        return candidateFor(request, summary);
      });
    },
    challenge(request) {
      events.push(`challenge:${request.laneId}`);
      peers.push(`${request.laneId}->${request.peerOriginal.summary}`);
      return Promise.resolve(revisionFor(request, `revised-${request.laneId}`));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const pending = scheduler.start(inputFor());
  await settle();
  assert.deepEqual(events, ['start:lane-1', 'start:lane-2']);
  boxes['lane-2'].resolve('finished-first');
  await settle();
  const mid = scheduler.current();
  assert.ok(mid);
  assert.equal(mid.slots['lane-2'].original?.summary, 'finished-first');
  assert.equal(mid.slots['lane-1'].original, null);
  assert.equal(events.includes('challenge:lane-1'), false);
  boxes['lane-1'].resolve('finished-second');
  const done = await pending;
  assert.equal(done.slots['lane-1'].original?.summary, 'finished-second');
  assert.equal(done.slots['lane-2'].original?.summary, 'finished-first');
  assert.equal(done.slots['lane-1'].revision?.summary, 'revised-lane-1');
  assert.equal(done.slots['lane-2'].revision?.summary, 'revised-lane-2');
  assert.deepEqual(peers.sort(), ['lane-1->finished-first', 'lane-2->finished-second']);
  const challengeAt = events.findIndex((item) => item.startsWith('challenge'));
  assert.ok(challengeAt > events.indexOf('end:lane-1') && challengeAt > events.indexOf('end:lane-2'));
  assert.equal(done.status, 'complete');
  assertUnvalidated(done);
});

test('caller mutation does not change the snapshot already given to the lanes', { timeout: 5000 }, async () => {
  let open!: () => void;
  let both!: () => void;
  let entered = 0;
  const hold = new Promise<void>((resolve) => { open = resolve; });
  const started = new Promise<void>((resolve) => { both = resolve; });
  let published: ParallelProposeResponse | null = null;
  const ports = port({
    async propose(request) {
      entered += 1;
      if (entered === 2) both();
      await hold;
      const response = candidateFor(request, `sealed-${request.laneId}`);
      if (request.laneId === 'lane-1') published = response;
      return response;
    },
  });
  const scheduler = createParallelScheduler(ports);
  const snapshot: LipSnapshot = { lip: { heightMm: 25 }, note: 'original' };
  const constraints = [{ id: 'mass', statement: '含安装件不超过 3 kg' }];
  const body = { designVersion: 'dv-1', snapshot, constraints, taskText: TASK_TEXT };
  const pending = scheduler.start(body);
  snapshot.lip.heightMm = 99;
  snapshot.note = 'mutated';
  constraints[0]!.statement = 'mutated constraint';
  constraints.push({ id: 'extra', statement: 'added late' });
  body.taskText = 'rewritten task';
  body.designVersion = 'dv-mutated';
  await started;
  open();
  const done = await pending;
  const original = done.slots['lane-1'].original;
  assert.ok(original);
  assert.equal(done.input.snapshot.lip.heightMm, 25);
  assert.equal(done.input.snapshot.note, 'original');
  assert.equal(done.input.taskText, TASK_TEXT);
  assert.equal(done.input.designVersion, 'dv-1');
  assert.equal(done.input.constraints.length, 1);
  assert.equal(done.input.constraints[0]?.statement, '含安装件不超过 3 kg');
  assert.equal(original.summary, 'sealed-lane-1');
  assert.equal(done.designVersion, 'dv-1');
  if (published && published.status === 'candidate') published.candidate.summary = 'tampered';
  assert.equal(scheduler.current()?.slots['lane-1'].original?.summary, 'sealed-lane-1');
  assert.throws(() => { done.input.snapshot.lip.heightMm = 40; }, TypeError);
  assertUnvalidated(done);
});

test('the first lane failure keeps the other sealed candidate', { timeout: 5000 }, async () => {
  const boxes = {
    'lane-1': deferred<ParallelProposeResponse>(),
    'lane-2': deferred<ParallelProposeResponse>(),
  };
  const signals: Partial<Record<ParallelLaneId, AbortSignal>> = {};
  let challengeCalls = 0;
  const ports = port({
    propose(request, context) {
      signals[request.laneId] = context.signal;
      return boxes[request.laneId].promise;
    },
    challenge() {
      challengeCalls += 1;
      return Promise.reject(new Error('challenge should not run'));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const pending = scheduler.start(inputFor(undefined, 'dv-fail'));
  await settle();
  const lane2Request = { requestId: scheduler.current()?.requestId ?? '', designVersion: 'dv-fail', laneId: 'lane-2' as const, snapshot: inputFor().snapshot, constraints: inputFor().constraints, taskText: TASK_TEXT };
  boxes['lane-2'].resolve(candidateFor(lane2Request, 'kept-side'));
  await settle();
  boxes['lane-1'].reject(new Error('sensor offline'));
  const done = await pending;
  assert.equal(done.status, 'one-side-failure');
  assert.equal(done.engagement, 'dual');
  assert.equal(done.slots['lane-2'].original?.summary, 'kept-side');
  assert.equal(done.slots['lane-1'].original, null);
  assert.equal(done.slots['lane-1'].proposeError?.code, 'lane-failed');
  assert.equal(done.slots['lane-1'].proposeError?.message, 'sensor offline');
  assert.equal(done.firstFailure?.message, 'sensor offline');
  assert.equal(done.calls.propose['lane-1'], 1);
  assert.equal(done.calls.propose['lane-2'], 1);
  assert.equal(done.calls.challenge['lane-1'], 0);
  assert.equal(challengeCalls, 0);
  assert.equal(signals['lane-2']?.aborted, false);
  assert.equal(done.approval, 'not-approved');
  assertUnvalidated(done);
});

test('an explicit rejection is not retried or approved', { timeout: 5000 }, async () => {
  const boxes = {
    'lane-1': deferred<ParallelProposeResponse>(),
    'lane-2': deferred<ParallelProposeResponse>(),
  };
  let proposals = 0;
  const ports = port({
    propose(request) {
      proposals += 1;
      return boxes[request.laneId].promise;
    },
  });
  const scheduler = createParallelScheduler(ports);
  const pending = scheduler.start(inputFor());
  await settle();
  const current = scheduler.current();
  assert.ok(current);
  const lane2Request: ParallelProposeRequest<LipSnapshot> = {
    requestId: current.requestId,
    designVersion: current.designVersion,
    laneId: 'lane-2',
    snapshot: current.input.snapshot,
    constraints: current.input.constraints,
    taskText: current.input.taskText,
  };
  boxes['lane-2'].resolve(candidateFor(lane2Request, 'still-kept'));
  await settle();
  boxes['lane-1'].resolve({ status: 'reject', reason: '约束不足' });
  const done = await pending;
  assert.equal(done.status, 'one-side-rejection');
  assert.equal(done.slots['lane-1'].original, null);
  assert.equal(done.slots['lane-1'].proposeError?.code, 'lane-rejected');
  assert.equal(done.slots['lane-1'].proposeError?.message, '约束不足');
  assert.equal(done.slots['lane-2'].original?.summary, 'still-kept');
  assert.equal(proposals, 2);
  assert.equal(done.calls.propose['lane-1'], 1);
  assert.equal(done.calls.challenge['lane-1'], 0);
  assert.equal(done.calls.challenge['lane-2'], 0);
  assertUnvalidated(done);
});

test('results that arrive after cancel do not seal', { timeout: 5000 }, async () => {
  const boxes = new Map<string, ReturnType<typeof deferred<void>>>();
  const signals = new Map<string, AbortSignal>();
  const ports = port({
    propose(request, context) {
      signals.set(`${request.requestId}:${request.laneId}`, context.signal);
      const box = deferred<void>();
      boxes.set(`${request.requestId}:${request.laneId}`, box);
      return box.promise.then(() => candidateFor(request, `payload-${request.laneId}`));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const first = scheduler.start(inputFor(undefined, 'dv-a'));
  await settle();
  const cancelledId = scheduler.current()?.requestId;
  assert.ok(cancelledId);
  const cancelled = scheduler.cancel({ requestId: cancelledId, reason: '用户取消' });
  assert.equal(cancelled.status, 'cancelled');
  assert.equal(cancelled.cancellation?.code, 'cancelled');
  assert.equal(signals.get(`${cancelledId}:lane-1`)?.aborted, true);
  assert.equal(signals.get(`${cancelledId}:lane-2`)?.aborted, true);
  const second = scheduler.start(inputFor({ lip: { heightMm: 40 }, note: 'newer' }, 'dv-b'));
  await settle();
  boxes.get(`${cancelledId}:lane-1`)?.resolve();
  boxes.get(`${cancelledId}:lane-2`)?.resolve();
  const oldDone = await first;
  assert.equal(oldDone.status, 'cancelled');
  assert.equal(oldDone.slots['lane-1'].original, null);
  assert.equal(oldDone.slots['lane-2'].original, null);
  assert.equal(oldDone.ignored.some((item) => item.code === 'late-result'), true);
  const newerId = scheduler.current()?.requestId;
  assert.ok(newerId);
  assert.notEqual(newerId, cancelledId);
  boxes.get(`${newerId}:lane-1`)?.resolve();
  boxes.get(`${newerId}:lane-2`)?.resolve();
  const newer = await second;
  assert.equal(newer.status, 'complete');
  assert.equal(newer.designVersion, 'dv-b');
  assert.equal(newer.slots['lane-1'].original?.summary, 'payload-lane-1');
  assert.equal(newer.input.snapshot.note, 'newer');
  assert.equal(JSON.stringify(newer.records).includes('payload-lane-1'), true);
  assert.equal(scheduler.get(cancelledId)?.slots['lane-1'].original, null);
  const replay = scheduler.receiveResult({
    requestId: cancelledId,
    designVersion: 'dv-a',
    laneId: 'lane-1',
    phase: 'propose',
    body: candidateFor({
      requestId: cancelledId,
      designVersion: 'dv-a',
      laneId: 'lane-1',
      snapshot: newer.input.snapshot,
      constraints: newer.input.constraints,
      taskText: TASK_TEXT,
    }, 'after-cancel'),
  });
  assert.equal(replay.slots['lane-1'].original, null);
  assert.equal(scheduler.current()?.slots['lane-1'].original?.summary, 'payload-lane-1');
  assertUnvalidated(newer);
});

test('an old request does not overwrite a newer task', { timeout: 5000 }, async () => {
  const ids = ['req-v1', 'req-v2', 'req-v2'];
  let index = 0;
  const ports = port({
    propose(request) {
      return Promise.resolve(candidateFor(request, `kept-${request.designVersion}`));
    },
  });
  const scheduler = createParallelScheduler(ports, {
    createRequestId: () => {
      const id = ids[index];
      index += 1;
      if (!id) throw new Error('missing request id');
      return id;
    },
  });
  const first = await scheduler.start(inputFor(undefined, 'dv-1'));
  const second = await scheduler.start(inputFor({ lip: { heightMm: 40 }, note: 'newer' }, 'dv-2'));
  assert.equal(first.slots['lane-1'].original?.summary, 'kept-dv-1');
  assert.equal(second.slots['lane-1'].original?.summary, 'kept-dv-2');
  assert.equal(second.slots['lane-2'].original?.summary, 'kept-dv-2');

  const replayOld = scheduler.receiveResult(delivery(first, 'lane-1', 'propose', candidateFor(requestOf(first, 'lane-1'), 'replay-v1')));
  assert.equal(replayOld.slots['lane-1'].original?.summary, 'kept-dv-1');
  assert.equal(replayOld.ignored.at(-1)?.code, 'duplicate-result');
  assert.equal(scheduler.current()?.requestId, 'req-v2');
  assert.equal(scheduler.current()?.slots['lane-1'].original?.summary, 'kept-dv-2');

  const stale = scheduler.receiveResult({
    requestId: 'req-v2',
    designVersion: 'dv-1',
    laneId: 'lane-2',
    phase: 'propose',
    body: candidateFor(requestOf(second, 'lane-2'), 'stale-overwrite', { designVersion: 'dv-1' }),
  });
  assert.equal(stale.slots['lane-2'].original?.summary, 'kept-dv-2');
  assert.equal(stale.ignored.some((item) => item.code === 'stale-design-version'), true);
  assert.equal(JSON.stringify(scheduler.current()?.records).includes('stale-overwrite'), false);

  const wrongId = scheduler.receiveResult({
    requestId: 'req-v2',
    designVersion: 'dv-2',
    laneId: 'lane-1',
    phase: 'propose',
    body: candidateFor(requestOf(second, 'lane-1'), 'wrong-id', { requestId: 'req-v1' }),
  });
  assert.equal(wrongId.slots['lane-1'].original?.summary, 'kept-dv-2');
  assert.equal(wrongId.ignored.some((item) => item.code === 'request-id-mismatch'), true);
  assert.equal(scheduler.get('req-v1')?.slots['lane-1'].original?.summary, 'kept-dv-1');

  const duplicateRevision = scheduler.receiveResult(delivery(
    second,
    'lane-1',
    'challenge',
    { status: 'revision', revision: { ...revisionFor(challengeOf(second, 'lane-1'), 'replacement').revision } },
  ));
  assert.equal(duplicateRevision.slots['lane-1'].revision?.summary, 'revised-lane-1');
  assert.equal(duplicateRevision.ignored.at(-1)?.code, 'duplicate-result');

  const before = JSON.stringify(scheduler.current());
  assert.throws(
    () => scheduler.receiveResult(delivery(second, 'lane-1', 'propose', candidateFor(requestOf(second, 'lane-1'), 'missing'), 'req-missing')),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'request-id-mismatch',
  );
  assert.equal(JSON.stringify(scheduler.current()), before);
  assert.throws(
    () => scheduler.start(inputFor(undefined, 'dv-3')),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'duplicate-request',
  );
  assert.equal(scheduler.get('req-v2')?.slots['lane-2'].original?.summary, 'kept-dv-2');
  assertUnvalidated(second);
  assertUnvalidated(scheduler.current() ?? second);
});

test('a stale lane packet does not replace the lane that already sealed the current version', { timeout: 5000 }, async () => {
  const boxes = {
    'lane-1': deferred<ParallelProposeResponse>(),
    'lane-2': deferred<ParallelProposeResponse>(),
  };
  const ports = port({
    propose(request) {
      return boxes[request.laneId].promise;
    },
    challenge() {
      return Promise.reject(new Error('no exchange without two seals'));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const pending = scheduler.start(inputFor(undefined, 'dv-2'));
  await settle();
  const current = scheduler.current();
  assert.ok(current);
  boxes['lane-2'].resolve(candidateFor(requestOf(current, 'lane-2'), 'newer-lane'));
  await settle();
  assert.equal(scheduler.current()?.slots['lane-2'].original?.summary, 'newer-lane');
  boxes['lane-1'].resolve(candidateFor(requestOf(current, 'lane-1'), 'older-lane', { designVersion: 'dv-0' }));
  const done = await pending;
  assert.equal(done.slots['lane-2'].original?.summary, 'newer-lane');
  assert.equal(done.slots['lane-1'].original, null);
  assert.equal(done.slots['lane-1'].proposeError?.code, 'stale-design-version');
  assert.equal(JSON.stringify(done.records).includes('older-lane'), false);
  assert.equal(done.status, 'one-side-failure');
  assert.equal(done.calls.challenge['lane-2'], 0);
  assertUnvalidated(done);
});

test('agreement of both lanes does not create a scientific validation status', { timeout: 5000 }, async () => {
  let fetches = 0;
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (() => {
    fetches += 1;
    return Promise.reject(new Error('network is not used'));
  }) as typeof fetch;
  try {
    const shared = [heightChange(25, 'validated')];
    const ports = port({
      propose(request) {
        return Promise.resolve(candidateFor(request, 'same-proposal', { changes: shared, reasoning: 'hidden chain of thought' }));
      },
      challenge(request) {
        assert.equal(request.peerOriginal.summary, 'same-proposal');
        assert.equal(request.original.changes[0]?.assurance, 'assumption');
        return Promise.resolve(revisionFor(request, 'revised-same'));
      },
    });
    const scheduler = createParallelScheduler(ports);
    const done = await scheduler.start(inputFor());
    assert.equal(done.status, 'complete');
    assert.equal(done.engagement, 'dual');
    assert.equal(done.agreement, 'both-lanes-match');
    assert.equal(done.slots['lane-1'].original?.summary, 'same-proposal');
    assert.equal(done.slots['lane-2'].original?.summary, 'same-proposal');
    assert.equal(done.slots['lane-1'].original?.changes[0]?.assurance, 'assumption');
    assert.equal(done.slots['lane-1'].revision?.summary, 'revised-same');
    assert.notEqual(done.slots['lane-1'].original, done.slots['lane-1'].revision);
    assert.equal(Object.hasOwn(done.slots['lane-1'].original ?? {}, 'reasoning'), false);
    assert.equal(fetches, 0);
    assertUnvalidated(done);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('lane 2 absence enters single-lane only after authorization', { timeout: 5000 }, async () => {
  let calls = 0;
  const lane1: ParallelLanePort<LipSnapshot> = {
    laneId: 'lane-1',
    available: true,
    propose(request) {
      calls += 1;
      return Promise.resolve(candidateFor(request, 'only-lane-1'));
    },
    challenge() {
      calls += 1;
      return Promise.reject(new Error('no peer'));
    },
  };
  const lane2: ParallelLanePort<LipSnapshot> = {
    laneId: 'lane-2',
    available: false,
    propose() {
      calls += 1;
      return Promise.reject(new Error('absent lane called'));
    },
    challenge() {
      calls += 1;
      return Promise.reject(new Error('absent lane called'));
    },
  };
  const scheduler = createParallelScheduler({ lane1, lane2 });
  const blocked = await scheduler.start(inputFor());
  assert.equal(blocked.status, 'awaiting-authorization');
  assert.equal(blocked.engagement, 'blocked-absent');
  assert.equal(blocked.lane2Absence?.code, 'lane-absent');
  assert.equal(blocked.lane2Absence?.message, '第二路缺席');
  assert.equal(calls, 0);
  assert.throws(
    () => scheduler.start(inputFor()),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'task-active',
  );
  assert.throws(
    () => scheduler.authorizeSingleLane('other-request'),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'request-id-mismatch',
  );
  assert.equal(calls, 0);
  const authorized = await scheduler.authorizeSingleLane(blocked.requestId);
  assert.equal(authorized.status, 'complete');
  assert.equal(authorized.engagement, 'single-authorized');
  assert.equal(authorized.authorization?.kind, 'single-lane');
  assert.equal(authorized.lane2Absence?.message, '第二路缺席');
  assert.equal(authorized.slots['lane-1'].original?.summary, 'only-lane-1');
  assert.equal(authorized.slots['lane-2'].original, null);
  assert.deepEqual(authorized.calls.propose, { 'lane-1': 1, 'lane-2': 0 });
  assert.equal(authorized.calls.challenge['lane-1'], 0);
  assert.equal(calls, 1);
  assert.throws(
    () => scheduler.authorizeSingleLane(blocked.requestId),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'unauthorized-single-lane',
  );
  assert.equal(calls, 1);
  assertUnvalidated(authorized);

  let nullCalls = 0;
  const nullScheduler = createParallelScheduler({
    lane1: {
      ...lane1,
      propose(request) {
        nullCalls += 1;
        return Promise.resolve(candidateFor(request, 'after-null'));
      },
    },
    lane2: null,
  });
  const waiting = await nullScheduler.start(inputFor());
  assert.equal(waiting.lane2Absence?.message, '第二路缺席');
  assert.equal(nullCalls, 0);
  const cancelled = nullScheduler.cancel({ requestId: waiting.requestId, reason: '不要单路' });
  assert.equal(cancelled.status, 'cancelled');
  assert.throws(
    () => nullScheduler.authorizeSingleLane(waiting.requestId),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'unauthorized-single-lane',
  );
  assert.equal(nullCalls, 0);
});

test('direct single-lane does not call the second port', async () => {
  let lane2Calls = 0;
  const ports = port({
    propose(request) {
      assert.equal(request.laneId, 'lane-1');
      return Promise.resolve(candidateFor(request, 'direct'));
    },
  });
  ports.lane2 = {
    ...ports.lane2,
    propose() {
      lane2Calls += 1;
      return Promise.reject(new Error('direct mode called lane 2'));
    },
  };
  const scheduler = createParallelScheduler(ports);
  const done = await scheduler.start(inputFor(), { mode: 'single-direct' });
  assert.equal(done.status, 'complete');
  assert.equal(done.engagement, 'single-direct');
  assert.equal(done.lane2Absence, null);
  assert.equal(done.slots['lane-1'].original?.summary, 'direct');
  assert.equal(done.slots['lane-2'].original, null);
  assert.equal(done.calls.propose['lane-2'], 0);
  assert.equal(done.calls.challenge['lane-1'], 0);
  assert.equal(lane2Calls, 0);
  assertUnvalidated(done);
});

test('a main-version change is refused and a finished schedule does not roll back', { timeout: 5000 }, async () => {
  const ports = port({
    propose(request) {
      if (request.laneId === 'lane-1') {
        return Promise.resolve(candidateFor(request, 'writes-main', {
          changes: [{ id: 'commit', part: 'main-version', parameter: 'body', unit: null, op: 'set', value: 'C', assurance: 'assumption' }],
        }));
      }
      return Promise.resolve(candidateFor(request, 'draft-only'));
    },
    challenge() {
      return Promise.reject(new Error('main write must not reach exchange'));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const done = await scheduler.start(inputFor());
  assert.equal(done.status, 'one-side-failure');
  assert.equal(done.mainVersionWritten, false);
  assert.equal(done.slots['lane-1'].original, null);
  assert.equal(done.slots['lane-1'].proposeError?.code, 'main-version-write');
  assert.equal(done.slots['lane-2'].original?.summary, 'draft-only');
  assert.equal(done.input.snapshot.note, 'original');
  const kept = scheduler.cancel({ requestId: done.requestId, reason: '完成后取消' });
  assert.equal(kept.status, 'one-side-failure');
  assert.equal(kept.slots['lane-2'].original?.summary, 'draft-only');
  assert.equal(kept.cancellation, null);
  assertUnvalidated(kept);
});

test('a challenge failure keeps both original records', { timeout: 5000 }, async () => {
  let proposals = 0;
  const ports = port({
    propose(request) {
      proposals += 1;
      return Promise.resolve(candidateFor(request, `original-${request.laneId}`));
    },
    challenge(request) {
      if (request.laneId === 'lane-1') return Promise.reject(new Error('challenge broke'));
      return Promise.resolve(revisionFor(request, 'revision-lane-2'));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const done = await scheduler.start(inputFor());
  assert.equal(done.status, 'one-side-failure');
  assert.equal(done.slots['lane-1'].original?.summary, 'original-lane-1');
  assert.equal(done.slots['lane-2'].original?.summary, 'original-lane-2');
  assert.equal(done.slots['lane-1'].revision, null);
  assert.equal(done.slots['lane-2'].revision?.summary, 'revision-lane-2');
  assert.equal(done.slots['lane-1'].challengeError?.message, 'challenge broke');
  assert.equal(proposals, 2);
  assert.equal(done.calls.propose['lane-1'], 1);
  assert.equal(done.calls.challenge['lane-1'], 1);
  assert.equal(done.calls.challenge['lane-2'], 1);
  assertUnvalidated(done);
});

test('a wrong cancel id does not cancel the running schedule', { timeout: 5000 }, async () => {
  let open!: () => void;
  const hold = new Promise<void>((resolve) => { open = resolve; });
  const signals: AbortSignal[] = [];
  const ports = port({
    async propose(request, context) {
      signals.push(context.signal);
      await hold;
      return candidateFor(request, request.laneId);
    },
  });
  const scheduler = createParallelScheduler(ports);
  const pending = scheduler.start(inputFor());
  await settle();
  assert.throws(
    () => scheduler.cancel({ requestId: 'not-the-request', reason: 'wrong' }),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'request-id-mismatch',
  );
  assert.equal(scheduler.current()?.status, 'running');
  assert.equal(signals.every((signal) => signal.aborted === false), true);
  open();
  const done = await pending;
  assert.equal(done.status, 'complete');
  assertUnvalidated(done);
});

test('uncloneable input fails before either lane is called', () => {
  let calls = 0;
  const ports = port({
    propose() {
      calls += 1;
      return Promise.reject(new Error('should not run'));
    },
  });
  const scheduler = createParallelScheduler(ports);
  const snapshot = { lip: { heightMm: 25 }, note: 'original', fn() { return 1; } };
  assert.throws(
    () => scheduler.start({ designVersion: 'dv-1', snapshot, constraints: inputFor().constraints, taskText: TASK_TEXT }),
    (error: unknown) => error instanceof ParallelContractError && error.code === 'invalid-input',
  );
  assert.equal(calls, 0);
  assert.equal(scheduler.current(), null);
});

function requestOf(state: ParallelRunState<LipSnapshot>, laneId: ParallelLaneId): ParallelProposeRequest<LipSnapshot> {
  return {
    requestId: state.requestId,
    designVersion: state.designVersion,
    laneId,
    snapshot: state.input.snapshot,
    constraints: state.input.constraints,
    taskText: state.input.taskText,
  };
}

function challengeOf(state: ParallelRunState<LipSnapshot>, laneId: ParallelLaneId): ParallelChallengeRequest {
  const original = state.slots[laneId].original;
  const peer = state.slots[laneId === 'lane-1' ? 'lane-2' : 'lane-1'].original;
  assert.ok(original && peer);
  return { requestId: state.requestId, designVersion: state.designVersion, round: 1, laneId, original, peerOriginal: peer };
}

function delivery(
  state: ParallelRunState<LipSnapshot>,
  laneId: ParallelLaneId,
  phase: ParallelResultDelivery['phase'],
  body: ParallelResultDelivery['body'],
  requestId = state.requestId,
): ParallelResultDelivery {
  return { requestId, designVersion: state.designVersion, laneId, phase, body };
}
