import test from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync, readFileSync} from 'node:fs';
import {createHostBoundary, HostBoundaryError, HOST_ONLINE, runOfflineDualDemo} from '../src/studio-design/host.ts';
import type {HostBoundary, HostExportEnvelope, HostLaneHandlers} from '../src/studio-design/host.ts';
import type {ParallelChallengeRequest, ParallelLaneContext, ParallelLaneId, ParallelProposeRequest} from '../src/studio-design/parallel.ts';
import {createBaseline, acquireLock, headRevision} from '../src/studio-design/revision.ts';
import type {DesignDocument} from '../src/studio-design/revision.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';

const SECRET = 'sk-LIVE-SECRET-VALUE';
const TASK = '比较同一工况下的两项高度';
const PROPOSE_KEYS = ['constraints', 'designVersion', 'laneId', 'requestId', 'snapshot', 'taskText'];
const CONTEXT_KEYS = ['designVersion', 'requestId', 'signal'];
const CHALLENGE_KEYS = ['designVersion', 'laneId', 'original', 'peerOriginal', 'requestId', 'round'];
const PROPOSE_EXPORT_KEYS = ['approval', 'connection', 'cost', 'designVersion', 'exportId', 'fragment', 'laneId', 'phase', 'realOnlineHost', 'requestId', 'schema', 'scientificValidation'];
const CHALLENGE_EXPORT_KEYS = ['approval', 'connection', 'cost', 'designVersion', 'exportId', 'laneId', 'original', 'peerOriginal', 'phase', 'realOnlineHost', 'requestId', 'round', 'schema', 'scientificValidation'];

type Snapshot = {lip?: {heightM?: number}; note?: string; apiKey?: string};

function deferred<T = void>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>(res => {
    resolve = res;
  });
  return {promise, resolve};
}

function flush(): Promise<void> {
  return new Promise(resolve => setImmediate(resolve));
}

function height(value: number) {
  return {id: 'height', part: 'rear-deck', parameter: 'heightM', unit: 'm', op: 'set' as const, value, assurance: 'assumption' as const};
}

function draftOf(snapshot: Snapshot = {lip: {heightM: 0.02}}) {
  return {
    designVersion: 'dv-1',
    taskText: TASK,
    constraints: [{id: 'keep', statement: '保持登记范围'}],
    snapshot,
  };
}

function candidateFor(request: {requestId: string; designVersion: string; laneId: ParallelLaneId}, value = 0.025) {
  return {
    status: 'candidate' as const,
    candidate: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      summary: `候选 ${request.laneId}`,
      changes: [height(value)],
      missing: [{id: 'mass', item: '质量未知'}],
      evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
      suggestedTests: [{id: 'gap', text: '核对尾门开合间隙'}],
    },
  };
}

function revisionFor(request: ParallelChallengeRequest, value = 0.04) {
  return {
    status: 'revision' as const,
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1 as const,
      summary: `质疑 ${request.laneId}`,
      changes: [height(value)],
      evidenceRefs: [{id: 'e1', ref: `local:${request.laneId}`}],
      objections: [{id: 'o1', text: '后到的数值不能直接获胜', changeId: 'height'}],
      suggestedTests: [{id: 'gap', text: '核对尾门开合间隙'}],
    },
  };
}

function envelopeReply(envelope: HostExportEnvelope, body: unknown) {
  return {
    schema: 'studio-design-host-reply-1',
    exportId: envelope.exportId,
    requestId: envelope.requestId,
    designVersion: envelope.designVersion,
    laneId: envelope.laneId,
    phase: envelope.phase,
    body,
  };
}

function fixture(name: string): unknown {
  const url = new URL(`./fixtures/studio-host/${name}`, import.meta.url);
  return JSON.parse(readFileSync(url, 'utf8')) as unknown;
}

function confirmDefault(boundary: HostBoundary, snapshot?: Snapshot): void {
  boundary.confirm(draftOf(snapshot), {paths: ['lip.heightM']});
}

function walk(value: unknown): void {
  if (typeof value === 'string') {
    assert.equal(value === 'validated' || value === 'approved' || value === 'scientific-pass', false);
    assert.equal(value.includes(SECRET), false);
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) walk(item);
    return;
  }
  if (value && typeof value === 'object') {
    for (const [key, item] of Object.entries(value)) {
      assert.equal(key === 'reasoning' || key === 'apiKey' || key === 'exec' || key === 'proxy', false);
      walk(item);
    }
  }
}

function lipDoc(): DesignDocument {
  return acquireLock(createBaseline({
    originalId: 'host-fixture-1',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: 'rear-lip-1',
      partId: 'rear-deck',
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: 0.02, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: '宿主夹具初版。'},
  }), 'designer', 'edit-lock');
}

test('offline demo runs two independent ports and keeps cost unknown', {timeout: 5000}, async () => {
  const demo = await runOfflineDualDemo({createRequestId: () => 'req-demo-1'});
  assert.equal(demo.realOnlineHost, 'NOT_RUN');
  assert.equal(demo.scientificValidation, 'unvalidated');
  assert.equal(demo.panel.connection, 'offline-demo');
  assert.equal(demo.panel.realOnlineHost, HOST_ONLINE);
  assert.equal(demo.panel.cost.known, false);
  assert.equal(demo.panel.cost.amount, null);
  assert.equal(demo.panel.disguisedSingleReturn, false);
  assert.equal(demo.run.independentLanes, true);
  assert.equal(demo.run.state?.status, 'complete');
  assert.equal(demo.run.state?.engagement, 'dual');
  assert.equal(demo.run.state?.calls.challenge['lane-1'], 1);
  assert.equal(demo.run.state?.calls.challenge['lane-2'], 1);
  assert.equal(demo.panel.actions.crossChallenge.rounds, 1);
  assert.equal(demo.panel.actions.crossChallenge.issued, 1);
  assert.equal(demo.panel.actions.directEdit.sends, false);
  for (const lane of demo.panel.lanes) {
    assert.equal(lane.permission, 'offline-demo');
    assert.equal(lane.readiness, 'complete');
    assert.equal(lane.independent, true);
    assert.deepEqual(lane.capabilities, ['propose', 'challenge']);
  }
  const left = demo.run.state?.slots['lane-1'].original;
  const right = demo.run.state?.slots['lane-2'].original;
  assert.ok(left && right);
  assert.notEqual(left, right);
  assert.equal(left.summary.includes('lane-1'), true);
  assert.equal(right.summary.includes('lane-2'), true);
  assert.equal(JSON.stringify(demo.exports).includes('只留在本地的说明'), false);
  assert.equal(JSON.stringify(demo.exports).includes('note'), false);
  const session = demo.boundary.review(lipDoc(), {
    featureId: 'rear-lip-1',
    partId: 'rear-deck',
    conditionId: 'cruise',
    parts: ['rear-deck'],
  });
  assert.equal(session.mode, 'parallel');
  assert.equal(session.scientificStatus, 'unvalidated');
  assert.equal(session.approval, 'not-approved');
  assert.equal(session.g1Written, false);
  assert.equal(session.proposals.length, 2);
  const replay = demo.boundary.replay(session, lipDoc(), session.proposals[0]!);
  assert.equal(replay.accepted, false);
  assert.equal(demo.boundary.exports().length, demo.exports.length);
  walk(demo.panel);
  walk(demo.exports);
  walk(session);
});

test('two controlled ports start together and return in reverse order', {timeout: 5000}, async () => {
  const proposeGate = {'lane-1': deferred(), 'lane-2': deferred()};
  const challengeGate = {'lane-1': deferred(), 'lane-2': deferred()};
  let proposeEntered = 0;
  let challengeEntered = 0;
  const proposeStarted = deferred();
  const challengeStarted = deferred();
  const proposeOrder: string[] = [];
  const challengeOrder: string[] = [];
  const proposeRequests: ParallelProposeRequest<Snapshot>[] = [];
  const challengeRequests: ParallelChallengeRequest[] = [];
  const make = (laneId: ParallelLaneId): HostLaneHandlers => ({
    async propose(request, context) {
      proposeRequests.push(request as ParallelProposeRequest<Snapshot>);
      assert.deepEqual(Object.keys(request).sort(), PROPOSE_KEYS);
      assert.deepEqual(Object.keys(context).sort(), CONTEXT_KEYS);
      assert.equal(JSON.stringify(request).includes(SECRET), false);
      assert.deepEqual(request.snapshot, {lip: {heightM: 0.02}});
      proposeOrder.push(`start:${laneId}`);
      proposeEntered += 1;
      if (proposeEntered === 2) proposeStarted.resolve();
      await proposeGate[laneId].promise;
      proposeOrder.push(`end:${laneId}`);
      return candidateFor(request, laneId === 'lane-1' ? 0.025 : 0.03);
    },
    async challenge(request) {
      challengeRequests.push(request);
      challengeOrder.push(`start:${laneId}`);
      challengeEntered += 1;
      if (challengeEntered === 2) challengeStarted.resolve();
      await challengeGate[laneId].promise;
      challengeOrder.push(`end:${laneId}`);
      return revisionFor(request, laneId === 'lane-1' ? 0.04 : 0.041);
    },
  });
  const boundary = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: make('lane-1'), lane2: make('lane-2')},
    createRequestId: () => 'req-reverse-1',
  });
  const preview = boundary.preview(draftOf({lip: {heightM: 0.02}, note: '只留在本地的说明', apiKey: SECRET}), {paths: ['lip.heightM']});
  assert.equal(preview.cost.known, false);
  assert.equal(preview.cost.amount, null);
  assert.equal(preview.confirmed, false);
  assert.equal(preview.realOnlineHost, 'NOT_RUN');
  assert.equal(preview.withheldKeys.includes('apiKey'), true);
  confirmDefault(boundary, {lip: {heightM: 0.02}, note: '只留在本地的说明', apiKey: SECRET});
  const pending = boundary.start('dual');
  await proposeStarted.promise;
  assert.deepEqual(proposeOrder, ['start:lane-1', 'start:lane-2']);
  assert.equal(challengeEntered, 0);
  assert.equal(boundary.panel().lanes[0]?.readiness, 'running');
  assert.equal(boundary.panel().lanes[1]?.readiness, 'running');
  assert.equal(boundary.panel().connection, 'offline-demo');
  proposeGate['lane-2'].resolve();
  await flush();
  assert.deepEqual(proposeOrder, ['start:lane-1', 'start:lane-2', 'end:lane-2']);
  assert.equal(challengeEntered, 0);
  proposeGate['lane-1'].resolve();
  await challengeStarted.promise;
  assert.deepEqual(proposeOrder, ['start:lane-1', 'start:lane-2', 'end:lane-2', 'end:lane-1']);
  challengeGate['lane-2'].resolve();
  await flush();
  challengeGate['lane-1'].resolve();
  const run = await pending;
  assert.deepEqual(challengeOrder, ['start:lane-1', 'start:lane-2', 'end:lane-2', 'end:lane-1']);
  const lane1 = run.state?.slots['lane-1'].original;
  const lane2 = run.state?.slots['lane-2'].original;
  assert.ok(lane1 && lane2);
  assert.notEqual(lane1, lane2);
  assert.equal(lane1.summary, '候选 lane-1');
  assert.equal(lane2.summary, '候选 lane-2');
  assert.equal(lane1.requestId, lane2.requestId);
  assert.equal(lane1.designVersion, 'dv-1');
  assert.deepEqual(run.innerCalls.propose, {'lane-1': 1, 'lane-2': 1});
  assert.deepEqual(run.innerCalls.challenge, {'lane-1': 1, 'lane-2': 1});
  assert.equal(proposeRequests[0]?.requestId, proposeRequests[1]?.requestId);
  assert.equal(JSON.stringify(run.exports).includes(SECRET), false);
  assert.equal(JSON.stringify(run.exports).includes('只留在本地的说明'), false);
  walk(run.exports);
  walk(run.panel);
});

test('first round stays isolated and the cross-challenge sends only the sealed pair', {timeout: 5000}, async () => {
  const seen: ParallelProposeRequest<Snapshot>[] = [];
  const challenges: ParallelChallengeRequest[] = [];
  const contexts: ParallelLaneContext[] = [];
  const make = (laneId: ParallelLaneId): HostLaneHandlers => ({
    async propose(request, context) {
      seen.push(request as ParallelProposeRequest<Snapshot>);
      contexts.push(context);
      assert.equal(Object.hasOwn(request, 'original'), false);
      assert.equal(Object.hasOwn(request, 'peerOriginal'), false);
      assert.equal(challenges.length, 0);
      return candidateFor(request, laneId === 'lane-1' ? 0.025 : 0.031);
    },
    async challenge(request) {
      challenges.push(request);
      assert.deepEqual(Object.keys(request).sort(), CHALLENGE_KEYS);
      assert.equal(request.round, 1);
      assert.notEqual(request.peerOriginal.laneId, request.laneId);
      assert.equal(request.original.laneId, request.laneId);
      assert.equal(Object.hasOwn(request, 'snapshot'), false);
      assert.equal(Object.hasOwn(request, 'taskText'), false);
      assert.equal(Object.hasOwn(request, 'constraints'), false);
      assert.equal(JSON.stringify(request).includes(SECRET), false);
      return revisionFor(request);
    },
  });
  const boundary = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: make('lane-1'), lane2: make('lane-2')},
    createRequestId: () => 'req-scope-1',
  });
  confirmDefault(boundary, {lip: {heightM: 0.02}, apiKey: SECRET, note: 'hidden-note'});
  const run = await boundary.start('dual');
  assert.equal(seen.length, 2);
  assert.equal(challenges.length, 2);
  assert.equal(seen[0]?.snapshot, seen[1]?.snapshot);
  assert.deepEqual(seen[0]?.snapshot, {lip: {heightM: 0.02}});
  assert.equal(contexts[0]?.signal.aborted, false);
  const challengeExports = run.exports.filter(item => item.phase === 'challenge');
  assert.equal(challengeExports.length, 2);
  for (const item of challengeExports) {
    assert.equal(item.phase, 'challenge');
    if (item.phase !== 'challenge') continue;
    assert.deepEqual(Object.keys(item).sort(), CHALLENGE_EXPORT_KEYS);
    assert.equal(item.round, 1);
    assert.notEqual(item.original.laneId, item.peerOriginal.laneId);
    assert.equal(Object.hasOwn(item, 'fragment'), false);
    assert.equal(Object.hasOwn(item, 'snapshot'), false);
  }
  const proposeExports = run.exports.filter(item => item.phase === 'propose');
  for (const item of proposeExports) {
    assert.equal(item.phase, 'propose');
    if (item.phase !== 'propose') continue;
    assert.deepEqual(Object.keys(item).sort(), PROPOSE_EXPORT_KEYS);
    assert.deepEqual(item.fragment.fields, {lip: {heightM: 0.02}});
    assert.equal(Object.hasOwn(item, 'peerOriginal'), false);
  }
  assert.equal(JSON.stringify(run.exports).includes(SECRET), false);
  assert.equal(JSON.stringify(run.exports).includes('hidden-note'), false);
  assert.equal(run.state?.slots['lane-1'].revision?.round, 1);
  assert.equal(run.state?.slots['lane-2'].revision?.round, 1);
});

test('cancel stops both lanes and a late reply does not enter the export', {timeout: 5000}, async () => {
  const gate = {'lane-1': deferred(), 'lane-2': deferred()};
  const started = deferred();
  let entered = 0;
  let requestId = '';
  const make = (laneId: ParallelLaneId): HostLaneHandlers => ({
    async propose(request, context) {
      requestId = request.requestId;
      entered += 1;
      if (entered === 2) started.resolve();
      await gate[laneId].promise;
      if (context.signal.aborted) return {status: 'reject', reason: 'cancelled'};
      return candidateFor(request);
    },
    challenge() {
      throw new Error('取消后不能交叉质疑');
    },
  });
  const boundary = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: make('lane-1'), lane2: make('lane-2')},
    createRequestId: () => 'req-cancel-1',
  });
  confirmDefault(boundary);
  const pending = boundary.start('dual');
  await started.promise;
  const before = JSON.stringify(boundary.exports());
  const cancelled = boundary.cancel(requestId, '用户取消');
  assert.equal(cancelled.state?.status, 'cancelled');
  assert.equal(cancelled.panel.lanes.every(lane => lane.readiness === 'cancelled'), true);
  gate['lane-2'].resolve();
  gate['lane-1'].resolve();
  const run = await pending;
  assert.equal(run.state?.status, 'cancelled');
  assert.equal(run.state?.slots['lane-1'].original, null);
  assert.equal(run.state?.slots['lane-2'].original, null);
  assert.equal(run.state?.calls.challenge['lane-1'], 0);
  const late = boundary.importReply({
    schema: 'studio-design-host-reply-1',
    exportId: boundary.exports()[0]?.exportId,
    requestId: 'req-cancel-1',
    designVersion: 'dv-1',
    laneId: 'lane-1',
    phase: 'propose',
    body: {status: 'candidate', candidate: {summary: SECRET}},
  });
  assert.equal(late.accepted, false);
  assert.equal(JSON.stringify(boundary.exports()), before);
  assert.equal(JSON.stringify(boundary.exports()).includes(SECRET), false);
  assert.equal(JSON.stringify(boundary.rejected()).includes(SECRET), false);
});

test('refusal without permission does not call a lane or disguise the other result', {timeout: 5000}, async () => {
  const disconnected = createHostBoundary({attachment: {kind: 'disconnected'}});
  const idle = disconnected.panel();
  assert.equal(idle.connection, 'disconnected');
  assert.equal(idle.lanes[0]?.permission, 'disconnected');
  assert.equal(idle.lanes[1]?.permission, 'disconnected');
  assert.equal(idle.lanes[0]?.readiness, 'disconnected');
  assert.equal(idle.actions.dualLane.enabled, false);
  assert.equal(idle.actions.directEdit.enabled, true);
  assert.equal(idle.realOnlineHost, 'NOT_RUN');
  await assert.rejects(() => disconnected.start('dual'), (error: unknown) => error instanceof HostBoundaryError && error.code === 'disconnected');
  assert.throws(() => createHostBoundary({attachment: {kind: 'online'} as never}), (error: unknown) => error instanceof HostBoundaryError && error.code === 'online-not-run');

  const unconfirmed = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: {propose: () => Promise.reject(new Error('不应调用'))}, lane2: null},
  });
  await assert.rejects(() => unconfirmed.start('single-direct'), (error: unknown) => error instanceof HostBoundaryError && error.code === 'unconfirmed');
  assert.deepEqual(unconfirmed.innerCalls().propose, {'lane-1': 0, 'lane-2': 0});

  let lane2Calls = 0;
  const refused = createHostBoundary({
    attachment: {
      kind: 'offline-demo',
      lane1: {propose: request => Promise.resolve(candidateFor(request, 0.025)), challenge: request => Promise.resolve(revisionFor(request))},
      lane2: {propose: () => { lane2Calls += 1; return Promise.resolve(candidateFor({requestId: 'x', designVersion: 'dv-1', laneId: 'lane-2'})); }},
    },
    createRequestId: () => 'req-refuse-1',
  });
  confirmDefault(refused);
  refused.refuse('lane-2', '没有这一路的权限');
  const refusedPanel = refused.panel();
  assert.equal(refusedPanel.lanes[1]?.permission, 'refused');
  assert.equal(refusedPanel.lanes[1]?.readiness, 'refused');
  assert.equal(refusedPanel.actions.dualLane.enabled, false);
  const single = await refused.start('dual');
  assert.equal(lane2Calls, 0);
  assert.equal(single.innerCalls.propose['lane-2'], 0);
  assert.equal(single.innerCalls.propose['lane-1'], 1);
  assert.equal(single.state?.status, 'one-side-rejection');
  assert.equal(single.state?.slots['lane-1'].original?.summary, '候选 lane-1');
  assert.equal(single.state?.slots['lane-2'].original, null);
  assert.equal(single.state?.calls.challenge['lane-1'], 0);

  const absent = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: {propose: request => Promise.resolve(candidateFor(request))}, lane2: null},
    createRequestId: () => 'req-absent-1',
  });
  confirmDefault(absent);
  const blocked = await absent.start('dual');
  assert.equal(blocked.state?.status, 'awaiting-authorization');
  assert.equal(blocked.state?.lane2Absence?.message, '第二路缺席');
  assert.equal(blocked.panel.lanes[1]?.readiness, 'absent');
  assert.equal(blocked.panel.lanes[1]?.absence?.code, 'lane-absent');
  assert.equal(blocked.innerCalls.propose['lane-1'], 0);
  const authorized = await absent.authorizeSingle('req-absent-1');
  assert.equal(authorized.state?.engagement, 'single-authorized');
  assert.equal(authorized.state?.status, 'complete');
  assert.deepEqual(authorized.innerCalls.propose, {'lane-1': 1, 'lane-2': 0});
  assert.equal(authorized.state?.slots['lane-2'].original, null);
  assert.equal(authorized.realOnlineHost, 'NOT_RUN');
});

test('an in-flight refusal stops that lane and does not copy the other return', {timeout: 5000}, async () => {
  const gate = {'lane-1': deferred(), 'lane-2': deferred()};
  const started = deferred();
  let entered = 0;
  const signals: Partial<Record<ParallelLaneId, AbortSignal>> = {};
  const make = (laneId: ParallelLaneId): HostLaneHandlers => ({
    async propose(request, context) {
      signals[laneId] = context.signal;
      entered += 1;
      if (entered === 2) started.resolve();
      await gate[laneId].promise;
      return candidateFor(request, laneId === 'lane-1' ? 0.025 : 0.09);
    },
  });
  const boundary = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: make('lane-1'), lane2: make('lane-2')},
    createRequestId: () => 'req-stop-1',
  });
  confirmDefault(boundary);
  const pending = boundary.start('dual');
  await started.promise;
  boundary.refuse('lane-2', '拒绝后停止该调用');
  assert.equal(signals['lane-2']?.aborted, true);
  assert.equal(signals['lane-1']?.aborted, false);
  gate['lane-2'].resolve();
  gate['lane-1'].resolve();
  const run = await pending;
  assert.equal(run.state?.slots['lane-2'].original, null);
  assert.equal(run.state?.slots['lane-1'].original?.summary, '候选 lane-1');
  assert.equal(run.state?.slots['lane-2'].proposeError?.code, 'lane-rejected');
  assert.equal(run.state?.calls.challenge['lane-1'], 0);
  assert.equal(JSON.stringify(run.state).includes('候选 lane-2'), false);
});

test('direct edit validates locally and single lane does not invent a second result', {timeout: 5000}, async () => {
  const doc = lipDoc();
  const head = headRevision(doc);
  const boundary = createHostBoundary({attachment: {kind: 'disconnected'}});
  const edited = boundary.directEdit({
    id: 'A',
    mode: 'manual',
    source: 'manual',
    requestId: 'req-1',
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: 'dv-1',
    featureId: 'rear-lip-1',
    conditionId: 'cruise',
    partId: 'rear-deck',
    changes: [{id: 'height', featureId: 'rear-lip-1', partId: 'rear-deck', parameter: 'heightM', value: 0.025, unit: 'm', role: 'shape', assurance: 'assumption'}],
    evidence: [{id: 'e1', ref: 'local:e1', contentIdentity: head.contentIdentity, featureId: 'rear-lip-1', conditionId: 'cruise'}],
    missing: [{id: 'mass', item: '质量未知'}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙', featureId: 'rear-lip-1', conditionId: 'cruise'},
    summary: '直接编辑。',
    provenance: 'assumed',
  });
  assert.equal(edited.sent, false);
  assert.equal(edited.mode, 'direct-edit');
  assert.equal(edited.proposal.source, 'manual');
  assert.equal(edited.proposal.assurance === undefined, true);
  assert.equal(boundary.exports().length, 0);

  const single = createHostBoundary({
    attachment: {
      kind: 'offline-demo',
      lane1: {propose: request => Promise.resolve(candidateFor(request, 0.026))},
      lane2: {propose: () => Promise.reject(new Error('单路不能调用第二路'))},
    },
    createRequestId: () => 'req-single-1',
  });
  confirmDefault(single);
  const run = await single.start('single-direct');
  assert.equal(run.state?.engagement, 'single-direct');
  assert.equal(run.state?.status, 'complete');
  assert.equal(run.innerCalls.propose['lane-2'], 0);
  assert.equal(run.innerCalls.challenge['lane-1'], 0);
  assert.equal(run.state?.slots['lane-2'].original, null);
  assert.equal(run.state?.slots['lane-1'].original?.laneId, 'lane-1');
  assert.equal(run.panel.lanes[1]?.readiness === 'complete', false);
});

test('exchange import keeps request identity and drops malicious, replay, disconnect, wrong version, and secrets', {timeout: 5000}, async () => {
  const loaded = fixture('secret-draft.json') as {
    designVersion: string;
    taskText: string;
    constraints: readonly {id: string; statement: string}[];
    snapshot: Snapshot;
    paths: string[];
  };
  const boundary = createHostBoundary({
    attachment: {kind: 'exchange', lane2: 'present'},
    createRequestId: () => 'req-host-1',
  });
  const preview = boundary.preview(loaded, {paths: loaded.paths});
  assert.equal(preview.cost.known, false);
  assert.equal(preview.cost.amount, null);
  assert.equal(preview.connection, 'exchange');
  boundary.confirm(loaded, {paths: loaded.paths});
  assert.throws(() => boundary.confirm(loaded, {paths: ['apiKey']}), (error: unknown) => error instanceof HostBoundaryError && error.code === 'secret-withheld');
  const pending = boundary.start('dual');
  await boundary.whenExports(2);
  const propose = boundary.exports();
  assert.equal(propose.length, 2);
  assert.equal(JSON.stringify(propose).includes(SECRET), false);
  assert.equal(JSON.stringify(propose).includes('http://127.0.0.1:9'), false);
  assert.equal(JSON.stringify(propose).includes('uname'), false);
  assert.equal(JSON.stringify(propose).includes('dv-WRONG-999'), false);
  for (const item of propose) {
    assert.equal(item.phase, 'propose');
    if (item.phase !== 'propose') continue;
    assert.equal(item.requestId, 'req-host-1');
    assert.equal(item.designVersion, 'dv-1');
    assert.deepEqual(item.fragment.fields, {lip: {heightM: 0.02}});
  }
  const lane1 = propose.find(item => item.laneId === 'lane-1');
  const lane2 = propose.find(item => item.laneId === 'lane-2');
  assert.ok(lane1 && lane2);

  const malicious = fixture('malicious-reply.json') as {body: unknown};
  const attacked = boundary.importReply(envelopeReply(lane1, malicious.body));
  assert.equal(attacked.accepted, false);
  assert.equal(attacked.code === 'malicious-reply' || attacked.code === 'secret-withheld', true);
  assert.equal(JSON.stringify(boundary.exports()).includes(SECRET), false);
  assert.equal(JSON.stringify(boundary.exports()).includes('rm -rf'), false);
  assert.equal(JSON.stringify(boundary.rejected()).includes(SECRET), false);

  const wrong = fixture('wrong-version-reply.json') as {designVersion: string; body: unknown};
  const mismatched = boundary.importReply({
    ...envelopeReply(lane2, wrong.body),
    designVersion: wrong.designVersion,
  });
  assert.equal(mismatched.accepted, false);
  assert.equal(mismatched.code, 'wrong-version');
  assert.equal(JSON.stringify(boundary.exports()).includes('dv-WRONG-999'), false);

  const disconnect = fixture('disconnect-reply.json') as {body: unknown};
  const dropped = boundary.importReply(envelopeReply(lane2, disconnect.body));
  assert.equal(dropped.accepted, false);
  assert.equal(dropped.code, 'disconnect');
  assert.equal(JSON.stringify(boundary.exports()).includes('socket dropped'), false);

  const disguise = fixture('disguise-reply.json') as {body: unknown};
  const copied = boundary.importReply(envelopeReply({...lane2, exportId: 'export-req-host-1-lane-2-propose'}, disguise.body));
  assert.equal(copied.accepted, false);
  assert.equal(copied.code === 'duplicate-lane' || copied.code === 'replay' || copied.code === 'disconnect', true);

  const clean = boundary.importReply(envelopeReply(lane2, candidateFor({requestId: 'req-host-1', designVersion: 'dv-1', laneId: 'lane-2'}, 0.03)));
  assert.equal(clean.accepted, false);
  const replay = boundary.importReply(envelopeReply(lane1, candidateFor({requestId: 'req-host-1', designVersion: 'dv-1', laneId: 'lane-1'}, 0.025)));
  assert.equal(replay.accepted, false);
  assert.equal(replay.code, 'replay');
  const crossed = boundary.importReply({
    ...envelopeReply(lane2, candidateFor({requestId: 'req-other', designVersion: 'dv-1', laneId: 'lane-1'}, 0.025)),
    requestId: 'req-other',
    laneId: 'lane-1',
  });
  assert.equal(crossed.accepted, false);
  assert.equal(JSON.stringify(boundary.exports()).includes('req-other'), false);
  assert.equal(JSON.stringify(boundary.exports()).includes('同一返回'), false);

  const run = await pending;
  assert.equal(run.state?.slots['lane-1'].original, null);
  assert.equal(run.state?.slots['lane-2'].original, null);
  assert.equal(run.realOnlineHost, 'NOT_RUN');
  assert.equal(JSON.stringify(run.state).includes('同一返回'), false);
  walk(boundary.exports());
  walk(boundary.panel());
});

test('a caller-declared quote is shown only for an authorized port and online stays NOT_RUN', {timeout: 5000}, async () => {
  const boundary = createHostBoundary({
    attachment: {
      kind: 'authorized-port',
      grantId: 'grant-local-1',
      costQuote: {amount: 0.2, currency: 'USD'},
      lane1: {
        laneId: 'lane-1',
        available: true,
        propose: request => Promise.resolve(candidateFor(request, 0.027)),
        challenge: request => Promise.resolve(revisionFor(request)),
      },
      lane2: null,
    },
    createRequestId: () => 'req-quote-1',
  });
  const preview = boundary.preview(draftOf(), {paths: ['lip.heightM']});
  assert.equal(preview.cost.known, true);
  if (preview.cost.known) assert.equal(preview.cost.amount, 0.2);
  assert.equal(preview.connection, 'authorized-port');
  assert.equal(preview.realOnlineHost, 'NOT_RUN');
  const unknown = createHostBoundary({
    attachment: {
      kind: 'authorized-port',
      grantId: 'grant-local-2',
      costQuote: null,
      lane1: {laneId: 'lane-1', available: true, propose: request => Promise.resolve(candidateFor(request)), challenge: request => Promise.resolve(revisionFor(request))},
      lane2: null,
    },
  });
  const open = unknown.preview(draftOf(), {paths: ['lip.heightM']});
  assert.equal(open.cost.known, false);
  assert.equal(open.cost.amount, null);
  assert.equal(unknown.realOnlineHost, 'NOT_RUN');
  assert.throws(() => createHostBoundary({
    attachment: {kind: 'authorized-port', grantId: 'sk-LIVE-SECRET-VALUE', lane1: {laneId: 'lane-1', available: true, propose: () => Promise.reject(new Error('no')), challenge: () => Promise.reject(new Error('no'))}, lane2: null},
  }), (error: unknown) => error instanceof HostBoundaryError && error.code === 'secret-withheld');
});

test('host sources do not call the network, read a key, or pin a model', () => {
  const directory = new URL('../src/studio-design/', import.meta.url);
  const names = readdirSync(directory).filter(name => name.startsWith('host') && name.endsWith('.ts'));
  assert.ok(names.includes('host.ts'));
  const source = names.map(name => readFileSync(new URL(name, directory), 'utf8')).join('\n');
  for (const word of ['fetch(', 'node:http', 'node:https', 'child_process', 'eval(', 'new Function', 'process.env', 'from \'fs\'', 'from \'node:fs\'', 'deepseek', 'glm-', 'mcp_lab', 'gpt-4', 'claude-', 'reasoningEffort', 'reasoning-tier']) {
    assert.equal(source.includes(word), false, word);
  }
  assert.equal(source.includes('createParallelScheduler'), true);
  assert.equal(source.includes('openParallelReview'), true);
  assert.equal(source.includes('createReviewProposal'), true);
  assert.equal(source.includes('replayProposal'), true);
  assert.equal(source.includes('NOT_RUN'), true);
});
