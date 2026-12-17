import {
  LANE2_ABSENT_CODE,
  LANE2_ABSENT_MESSAGE,
  PARALLEL_APPROVAL,
  PARALLEL_CONTRACT_ID,
  PARALLEL_SCIENTIFIC_VALIDATION,
  ParallelContractError,
} from './parallel-contract.ts';
import type {
  ParallelCallCounts,
  ParallelCandidate,
  ParallelChallengeRequest,
  ParallelChange,
  ParallelConstraint,
  ParallelEngagement,
  ParallelErrorContract,
  ParallelEvidenceRef,
  ParallelLaneContext,
  ParallelLaneId,
  ParallelLanePort,
  ParallelLaneRecord,
  ParallelLaneSlot,
  ParallelMissing,
  ParallelObjection,
  ParallelPhase,
  ParallelPorts,
  ParallelProposeRequest,
  ParallelResultDelivery,
  ParallelResultPhase,
  ParallelRevision,
  ParallelRunState,
  ParallelScheduler,
  ParallelSchedulerOptions,
  ParallelSealedInput,
  ParallelStatus,
  ParallelSuggestedTest,
  ParallelTaskInput,
} from './parallel-contract.ts';

const MAIN_PARTS = new Set(['main', 'main-version', 'mainVersion']);

type MutableSlot = {
  laneId: ParallelLaneId;
  original: ParallelCandidate | null;
  revision: ParallelRevision | null;
  proposeError: ParallelErrorContract | null;
  challengeError: ParallelErrorContract | null;
};

type MutableCalls = {
  propose: Record<ParallelLaneId, number>;
  challenge: Record<ParallelLaneId, number>;
};

type MutableTask<TSnapshot> = {
  requestId: string;
  designVersion: string;
  status: ParallelStatus;
  engagement: ParallelEngagement;
  phase: ParallelPhase;
  input: ParallelSealedInput<TSnapshot>;
  lane2Absence: ParallelRunState<TSnapshot>['lane2Absence'];
  authorization: Readonly<{ kind: 'single-lane' }> | null;
  cancellation: ParallelErrorContract | null;
  slots: Record<ParallelLaneId, MutableSlot>;
  ignored: ParallelErrorContract[];
  firstFailure: ParallelErrorContract | null;
  calls: MutableCalls;
  agreement: 'none' | 'both-lanes-match';
  controller: AbortController;
  expectedLanes: ParallelLaneId[];
  started: boolean;
};

type OfficialSettlement =
  | { ok: true; body: ParallelResultDelivery['body'] }
  | { ok: false; error: unknown };

export function createParallelScheduler<TSnapshot>(
  ports: ParallelPorts<TSnapshot>,
  options?: ParallelSchedulerOptions,
): ParallelScheduler<TSnapshot> {
  if (ports.lane1.laneId !== 'lane-1' || ports.lane1.available !== true) {
    throw contractError('invalid-input', '第一路端口不可用');
  }
  if (ports.lane2 !== null && ports.lane2.laneId !== 'lane-2') {
    throw contractError('invalid-input', '第二路端口标识错误');
  }

  const tasks = new Map<string, MutableTask<TSnapshot>>();
  let currentId: string | null = null;
  let sequence = 0;
  const createRequestId = options?.createRequestId ?? (() => {
    sequence += 1;
    return `parallel-${sequence}`;
  });

  function requireTask(requestId: string): MutableTask<TSnapshot> {
    const task = tasks.get(requestId);
    if (!task) throw contractError('request-id-mismatch', '请求 ID 不匹配', { requestId });
    return task;
  }

  async function execute(task: MutableTask<TSnapshot>): Promise<ParallelRunState<TSnapshot>> {
    if (task.started) throw contractError('task-active', '已有未结束的任务', taskRef(task));
    task.started = true;
    task.status = 'running';
    task.phase = 'proposing';
    await runPhase(task, 'propose');
    if (liveStatus(task.status) === 'cancelled') {
      task.phase = 'terminal';
      return project(task);
    }
    if (!originalsReady(task)) {
      task.status = proposeStatus(task);
      task.phase = 'terminal';
      refreshAgreement(task);
      return project(task);
    }
    if (task.expectedLanes.length === 2) {
      task.phase = 'challenging';
      await runPhase(task, 'challenge');
      if (liveStatus(task.status) === 'cancelled') {
        task.phase = 'terminal';
        refreshAgreement(task);
        return project(task);
      }
      task.status = challengeStatus(task);
    } else {
      task.status = 'complete';
    }
    task.phase = 'terminal';
    refreshAgreement(task);
    return project(task);
  }

  async function runPhase(task: MutableTask<TSnapshot>, phase: ParallelResultPhase): Promise<void> {
    const waits: Promise<void>[] = [];
    for (const laneId of task.expectedLanes) {
      bump(task, phase, laneId);
      const port = portFor(ports, laneId);
      const context: ParallelLaneContext = Object.freeze({
        signal: task.controller.signal,
        requestId: task.requestId,
        designVersion: task.designVersion,
      });
      let pending: Promise<ParallelResultDelivery['body']>;
      try {
        pending = phase === 'propose'
          ? port.propose(buildPropose(task, laneId), context)
          : port.challenge(buildChallenge(task, laneId), context);
      } catch (error) {
        pending = Promise.reject(error);
      }
      waits.push(Promise.resolve(pending).then(
        (body) => {
          onOfficial(task, laneId, phase, { ok: true, body });
        },
        (error: unknown) => {
          onOfficial(task, laneId, phase, { ok: false, error });
        },
      ));
    }
    await Promise.all(waits);
  }

  function onOfficial(
    task: MutableTask<TSnapshot>,
    laneId: ParallelLaneId,
    phase: ParallelResultPhase,
    settled: OfficialSettlement,
  ): void {
    if (task.status === 'cancelled') {
      task.ignored.push(errorContract('late-result', '取消后的迟到结果已忽略', {
        laneId,
        requestId: task.requestId,
        designVersion: task.designVersion,
      }));
      return;
    }
    if (!settled.ok) {
      closeOrIgnore(task, laneId, phase, errorContract('lane-failed', messageOf(settled.error), {
        laneId,
        requestId: task.requestId,
        designVersion: task.designVersion,
      }));
      return;
    }
    const problem = tryAccept(task, {
      requestId: task.requestId,
      designVersion: task.designVersion,
      laneId,
      phase,
      body: settled.body,
    });
    if (!problem) return;
    task.ignored.push(problem);
    if (problem.code === 'duplicate-result' || problem.code === 'late-result') return;
    closeOrIgnore(task, laneId, phase, problem);
  }

  return Object.freeze({
    start(input, startOptions) {
      const active = currentId === null ? undefined : tasks.get(currentId);
      if (active && !isTerminal(active.status)) {
        throw contractError('task-active', '已有未结束的任务', taskRef(active));
      }
      const mode = startOptions?.mode ?? 'dual';
      if (mode !== 'dual' && mode !== 'single-direct') {
        throw contractError('invalid-input', '调度模式无效');
      }
      const sealed = sealInput(input);
      const requestId = createRequestId();
      if (typeof requestId !== 'string' || requestId.trim() === '' || tasks.has(requestId)) {
        throw contractError('duplicate-request', '请求 ID 已存在', { requestId: typeof requestId === 'string' ? requestId : null });
      }
      const task = createTask(requestId, sealed);
      tasks.set(requestId, task);
      currentId = requestId;
      if (mode === 'dual' && !lane2Ready(ports.lane2)) {
        task.status = 'awaiting-authorization';
        task.engagement = 'blocked-absent';
        task.phase = 'awaiting-authorization';
        task.expectedLanes = [];
        task.lane2Absence = Object.freeze({ code: LANE2_ABSENT_CODE, message: LANE2_ABSENT_MESSAGE });
        return Promise.resolve(project(task));
      }
      task.engagement = mode === 'single-direct' ? 'single-direct' : 'dual';
      task.expectedLanes = mode === 'single-direct' ? ['lane-1'] : ['lane-1', 'lane-2'];
      task.lane2Absence = null;
      return execute(task);
    },

    authorizeSingleLane(requestId) {
      const task = requireTask(requestId);
      if (task.status !== 'awaiting-authorization') {
        throw contractError('unauthorized-single-lane', '当前任务不能转入单路', taskRef(task));
      }
      task.authorization = Object.freeze({ kind: 'single-lane' });
      task.engagement = 'single-authorized';
      task.expectedLanes = ['lane-1'];
      return execute(task);
    },

    cancel(request) {
      if (!isRecord(request) || typeof request.requestId !== 'string' || request.requestId.trim() === '') {
        throw contractError('invalid-input', '取消请求无效');
      }
      if (typeof request.reason !== 'string' || request.reason.trim() === '') {
        throw contractError('invalid-input', '取消原因无效');
      }
      const task = requireTask(request.requestId);
      if (isTerminal(task.status)) return project(task);
      task.status = 'cancelled';
      task.phase = 'terminal';
      task.cancellation = errorContract('cancelled', request.reason, taskRef(task));
      task.controller.abort(request.reason);
      return project(task);
    },

    receiveResult(delivery) {
      if (!isRecord(delivery) || typeof delivery.requestId !== 'string') {
        throw contractError('invalid-result', '结果封套无效');
      }
      const task = requireTask(delivery.requestId);
      if (task.status === 'cancelled') {
        task.ignored.push(errorContract('late-result', '取消后的迟到结果已忽略', {
          laneId: delivery.laneId === 'lane-1' || delivery.laneId === 'lane-2' ? delivery.laneId : null,
          requestId: task.requestId,
          designVersion: task.designVersion,
        }));
        return project(task);
      }
      const problem = tryAccept(task, delivery as ParallelResultDelivery);
      if (problem) task.ignored.push(problem);
      return project(task);
    },

    current() {
      if (currentId === null) return null;
      const task = tasks.get(currentId);
      return task ? project(task) : null;
    },

    get(requestId) {
      const task = tasks.get(requestId);
      return task ? project(task) : null;
    },
  });
}

function tryAccept<TSnapshot>(
  task: MutableTask<TSnapshot>,
  delivery: ParallelResultDelivery,
): ParallelErrorContract | null {
  const laneId = delivery.laneId;
  const base = {
    laneId: laneId === 'lane-1' || laneId === 'lane-2' ? laneId : null,
    requestId: task.requestId,
    designVersion: task.designVersion,
  };
  if (laneId !== 'lane-1' && laneId !== 'lane-2') {
    return errorContract('wrong-lane', '分路标识不匹配', base);
  }
  if (delivery.requestId !== task.requestId) {
    return errorContract('request-id-mismatch', '请求 ID 不匹配', base);
  }
  if (delivery.designVersion !== task.designVersion) {
    return errorContract('stale-design-version', '设计版本已过期', base);
  }
  if (delivery.phase !== 'propose' && delivery.phase !== 'challenge') {
    return errorContract('invalid-result', '结果阶段无效', base);
  }
  if (task.status === 'awaiting-authorization') {
    return errorContract('unauthorized-single-lane', '未授权单路', base);
  }
  if (!task.expectedLanes.includes(laneId)) {
    return errorContract('wrong-lane', '该分路不在本次调度中', base);
  }
  if (delivery.phase === 'challenge' && task.phase === 'proposing') {
    return errorContract('invalid-result', '封存前不能交换质疑', base);
  }
  const slot = mustSlot(task, laneId);
  if (delivery.phase === 'challenge' && slot.original === null) {
    return errorContract('invalid-result', '没有已封存的候选', base);
  }
  const body: unknown = delivery.body;
  if (!isRecord(body)) return errorContract('invalid-result', '结果无效', base);
  const status = body.status;
  if (status !== 'reject' && status !== 'candidate' && status !== 'revision') {
    return errorContract('invalid-result', '结果无效', base);
  }
  if (delivery.phase === 'propose' && status === 'revision') {
    return errorContract('invalid-result', '提案阶段不能接收修订', base);
  }
  if (delivery.phase === 'challenge' && status === 'candidate') {
    return errorContract('invalid-result', '质疑阶段不能覆盖原始候选', base);
  }
  if (status === 'reject') {
    if (typeof body.reason !== 'string' || body.reason.trim() === '') {
      return errorContract('invalid-result', '拒绝理由无效', base);
    }
    if (phaseDecided(slot, delivery.phase)) return errorContract('duplicate-result', '重复结果已忽略', base);
    const rejection = errorContract('lane-rejected', body.reason, base);
    writePhaseError(task, slot, delivery.phase, rejection);
    return null;
  }
  if (status === 'candidate') {
    const parsed = parseCandidate(body.candidate, laneId, task);
    if (!parsed.ok) return parsed.error;
    if (phaseDecided(slot, 'propose')) return errorContract('duplicate-result', '重复结果已忽略', base);
    slot.original = parsed.value;
    return null;
  }
  const parsed = parseRevision(body.revision, laneId, task);
  if (!parsed.ok) return parsed.error;
  if (phaseDecided(slot, 'challenge')) return errorContract('duplicate-result', '重复结果已忽略', base);
  slot.revision = parsed.value;
  return null;
}

function closeOrIgnore<TSnapshot>(
  task: MutableTask<TSnapshot>,
  laneId: ParallelLaneId,
  phase: ParallelResultPhase,
  error: ParallelErrorContract,
): void {
  const slot = mustSlot(task, laneId);
  if (phaseDecided(slot, phase)) {
    task.ignored.push(errorContract('duplicate-result', '重复结果已忽略', {
      laneId,
      requestId: task.requestId,
      designVersion: task.designVersion,
    }));
    return;
  }
  writePhaseError(task, slot, phase, error);
}

function writePhaseError<TSnapshot>(
  task: MutableTask<TSnapshot>,
  slot: MutableSlot,
  phase: ParallelResultPhase,
  error: ParallelErrorContract,
): void {
  if (phase === 'propose') slot.proposeError = error;
  else slot.challengeError = error;
  if (task.firstFailure === null) task.firstFailure = error;
}

function parseCandidate<TSnapshot>(
  value: unknown,
  laneId: ParallelLaneId,
  task: MutableTask<TSnapshot>,
): { ok: true; value: ParallelCandidate } | { ok: false; error: ParallelErrorContract } {
  const base = { laneId, requestId: task.requestId, designVersion: task.designVersion };
  if (!isRecord(value)) return { ok: false, error: errorContract('invalid-result', '候选无效', base) };
  const identity = checkIdentity(value, laneId, task);
  if (identity) return { ok: false, error: identity };
  if (typeof value.summary !== 'string' || value.summary.trim() === '') {
    return { ok: false, error: errorContract('invalid-result', '候选说明无效', base) };
  }
  const changes = parseChanges(value.changes, base);
  if (!changes.ok) return changes;
  if (changes.value.some(changeWritesMain)) {
    return { ok: false, error: errorContract('main-version-write', '不能写主版本', base) };
  }
  const missing = parseMissing(value.missing, base);
  if (!missing.ok) return missing;
  const evidenceRefs = parseEvidence(value.evidenceRefs, base);
  if (!evidenceRefs.ok) return evidenceRefs;
  const suggestedTests = parseSuggestedTests(value.suggestedTests, base);
  if (!suggestedTests.ok) return suggestedTests;
  return {
    ok: true,
    value: Object.freeze({
      requestId: task.requestId,
      designVersion: task.designVersion,
      laneId,
      summary: value.summary,
      changes: Object.freeze(changes.value),
      missing: Object.freeze(missing.value),
      evidenceRefs: Object.freeze(evidenceRefs.value),
      suggestedTests: Object.freeze(suggestedTests.value),
    }),
  };
}

function parseRevision<TSnapshot>(
  value: unknown,
  laneId: ParallelLaneId,
  task: MutableTask<TSnapshot>,
): { ok: true; value: ParallelRevision } | { ok: false; error: ParallelErrorContract } {
  const base = { laneId, requestId: task.requestId, designVersion: task.designVersion };
  if (!isRecord(value)) return { ok: false, error: errorContract('invalid-result', '修订无效', base) };
  const identity = checkIdentity(value, laneId, task);
  if (identity) return { ok: false, error: identity };
  if (value.round !== 1) return { ok: false, error: errorContract('invalid-result', '只接受一轮质疑', base) };
  if (typeof value.summary !== 'string' || value.summary.trim() === '') {
    return { ok: false, error: errorContract('invalid-result', '修订说明无效', base) };
  }
  const changes = parseChanges(value.changes, base);
  if (!changes.ok) return changes;
  if (changes.value.some(changeWritesMain)) {
    return { ok: false, error: errorContract('main-version-write', '不能写主版本', base) };
  }
  const evidenceRefs = parseEvidence(value.evidenceRefs, base);
  if (!evidenceRefs.ok) return evidenceRefs;
  const objections = parseObjections(value.objections, base);
  if (!objections.ok) return objections;
  const suggestedTests = parseSuggestedTests(value.suggestedTests, base);
  if (!suggestedTests.ok) return suggestedTests;
  return {
    ok: true,
    value: Object.freeze({
      requestId: task.requestId,
      designVersion: task.designVersion,
      laneId,
      round: 1,
      summary: value.summary,
      changes: Object.freeze(changes.value),
      evidenceRefs: Object.freeze(evidenceRefs.value),
      objections: Object.freeze(objections.value),
      suggestedTests: Object.freeze(suggestedTests.value),
    }),
  };
}

function checkIdentity<TSnapshot>(
  value: Record<string, unknown>,
  laneId: ParallelLaneId,
  task: MutableTask<TSnapshot>,
): ParallelErrorContract | null {
  const base = { laneId, requestId: task.requestId, designVersion: task.designVersion };
  if (value.requestId !== task.requestId) return errorContract('request-id-mismatch', '请求 ID 不匹配', base);
  if (value.designVersion !== task.designVersion) {
    return errorContract('stale-design-version', '设计版本已过期', base);
  }
  if (value.laneId !== laneId) return errorContract('wrong-lane', '分路标识不匹配', base);
  return null;
}

function parseChanges(
  value: unknown,
  base: { laneId: ParallelLaneId; requestId: string; designVersion: string },
): { ok: true; value: ParallelChange[] } | { ok: false; error: ParallelErrorContract } {
  if (!Array.isArray(value)) return { ok: false, error: errorContract('invalid-result', '结构化变更无效', base) };
  const changes: ParallelChange[] = [];
  for (const item of value) {
    if (!isRecord(item)) return { ok: false, error: errorContract('invalid-result', '结构化变更无效', base) };
    const { id, part, parameter, op } = item;
    if (typeof id !== 'string' || id.trim() === '') return { ok: false, error: errorContract('invalid-result', '变更编号无效', base) };
    if (typeof part !== 'string' || part.trim() === '') return { ok: false, error: errorContract('invalid-result', '变更部件无效', base) };
    if (typeof parameter !== 'string' || parameter.trim() === '') {
      return { ok: false, error: errorContract('invalid-result', '变更参数无效', base) };
    }
    if (op !== 'set' && op !== 'remove') return { ok: false, error: errorContract('invalid-result', '变更操作无效', base) };
    let unit: string | null = null;
    if (item.unit !== undefined && item.unit !== null) {
      if (typeof item.unit !== 'string' || item.unit.trim() === '') {
        return { ok: false, error: errorContract('invalid-result', '变更单位无效', base) };
      }
      unit = item.unit;
    }
    let stored: string | number | boolean | null = null;
    if (op === 'set') {
      const raw = item.value;
      if (typeof raw !== 'string' && typeof raw !== 'number' && typeof raw !== 'boolean') {
        return { ok: false, error: errorContract('invalid-result', '变更值无效', base) };
      }
      if (typeof raw === 'number' && !Number.isFinite(raw)) {
        return { ok: false, error: errorContract('invalid-result', '变更值无效', base) };
      }
      stored = raw;
    }
    changes.push(Object.freeze({
      id,
      part,
      parameter,
      unit,
      op,
      value: stored,
      assurance: 'assumption',
    }));
  }
  return { ok: true, value: changes };
}

function parseMissing(
  value: unknown,
  base: { laneId: ParallelLaneId; requestId: string; designVersion: string },
): { ok: true; value: ParallelMissing[] } | { ok: false; error: ParallelErrorContract } {
  if (value === undefined) return { ok: true, value: [] };
  if (!Array.isArray(value)) return { ok: false, error: errorContract('invalid-result', '缺失项无效', base) };
  const items: ParallelMissing[] = [];
  for (const item of value) {
    if (!isRecord(item) || typeof item.id !== 'string' || item.id.trim() === '' || typeof item.item !== 'string' || item.item.trim() === '') {
      return { ok: false, error: errorContract('invalid-result', '缺失项无效', base) };
    }
    items.push(Object.freeze({ id: item.id, item: item.item }));
  }
  return { ok: true, value: items };
}

function parseEvidence(
  value: unknown,
  base: { laneId: ParallelLaneId; requestId: string; designVersion: string },
): { ok: true; value: ParallelEvidenceRef[] } | { ok: false; error: ParallelErrorContract } {
  if (value === undefined) return { ok: true, value: [] };
  if (!Array.isArray(value)) return { ok: false, error: errorContract('invalid-result', '证据引用无效', base) };
  const items: ParallelEvidenceRef[] = [];
  for (const item of value) {
    if (!isRecord(item) || typeof item.id !== 'string' || item.id.trim() === '' || typeof item.ref !== 'string' || item.ref.trim() === '') {
      return { ok: false, error: errorContract('invalid-result', '证据引用无效', base) };
    }
    items.push(Object.freeze({ id: item.id, ref: item.ref }));
  }
  return { ok: true, value: items };
}

function parseObjections(
  value: unknown,
  base: { laneId: ParallelLaneId; requestId: string; designVersion: string },
): { ok: true; value: ParallelObjection[] } | { ok: false; error: ParallelErrorContract } {
  if (value === undefined) return { ok: true, value: [] };
  if (!Array.isArray(value)) return { ok: false, error: errorContract('invalid-result', '异议无效', base) };
  const items: ParallelObjection[] = [];
  for (const item of value) {
    if (!isRecord(item) || typeof item.id !== 'string' || item.id.trim() === '' || typeof item.text !== 'string' || item.text.trim() === '') {
      return { ok: false, error: errorContract('invalid-result', '异议无效', base) };
    }
    const changeId = item.changeId;
    if (changeId !== undefined && changeId !== null && typeof changeId !== 'string') {
      return { ok: false, error: errorContract('invalid-result', '异议无效', base) };
    }
    items.push(Object.freeze({ id: item.id, text: item.text, changeId: typeof changeId === 'string' ? changeId : null }));
  }
  return { ok: true, value: items };
}

function parseSuggestedTests(
  value: unknown,
  base: { laneId: ParallelLaneId; requestId: string; designVersion: string },
): { ok: true; value: ParallelSuggestedTest[] } | { ok: false; error: ParallelErrorContract } {
  if (value === undefined) return { ok: true, value: [] };
  if (!Array.isArray(value)) return { ok: false, error: errorContract('invalid-result', '建议测试无效', base) };
  const items: ParallelSuggestedTest[] = [];
  for (const item of value) {
    if (!isRecord(item) || typeof item.id !== 'string' || item.id.trim() === '' || typeof item.text !== 'string' || item.text.trim() === '') {
      return { ok: false, error: errorContract('invalid-result', '建议测试无效', base) };
    }
    items.push(Object.freeze({ id: item.id, text: item.text }));
  }
  return { ok: true, value: items };
}

function buildPropose<TSnapshot>(
  task: MutableTask<TSnapshot>,
  laneId: ParallelLaneId,
): ParallelProposeRequest<TSnapshot> {
  return Object.freeze({
    requestId: task.requestId,
    designVersion: task.designVersion,
    laneId,
    snapshot: task.input.snapshot,
    constraints: task.input.constraints,
    taskText: task.input.taskText,
  });
}

function buildChallenge<TSnapshot>(
  task: MutableTask<TSnapshot>,
  laneId: ParallelLaneId,
): ParallelChallengeRequest {
  const own = mustSlot(task, laneId).original;
  const peerId: ParallelLaneId = laneId === 'lane-1' ? 'lane-2' : 'lane-1';
  const peer = mustSlot(task, peerId).original;
  if (own === null || peer === null) {
    throw contractError('invalid-result', '没有已封存的候选', { laneId, requestId: task.requestId, designVersion: task.designVersion });
  }
  return Object.freeze({
    requestId: task.requestId,
    designVersion: task.designVersion,
    round: 1 as const,
    laneId,
    original: own,
    peerOriginal: peer,
  });
}

function originalsReady<TSnapshot>(task: MutableTask<TSnapshot>): boolean {
  if (task.expectedLanes.length === 0) return false;
  for (const laneId of task.expectedLanes) {
    if (mustSlot(task, laneId).original === null) return false;
  }
  return true;
}

function proposeStatus<TSnapshot>(task: MutableTask<TSnapshot>): ParallelStatus {
  return sideStatus(task, 'propose');
}

function challengeStatus<TSnapshot>(task: MutableTask<TSnapshot>): ParallelStatus {
  let revisions = 0;
  for (const laneId of task.expectedLanes) {
    if (mustSlot(task, laneId).revision !== null) revisions += 1;
  }
  if (revisions === task.expectedLanes.length) return 'complete';
  return sideStatus(task, 'challenge');
}

function sideStatus<TSnapshot>(task: MutableTask<TSnapshot>, phase: ParallelResultPhase): ParallelStatus {
  if (task.expectedLanes.length !== 2) return 'failed';
  let successes = 0;
  let problem: ParallelErrorContract | null = null;
  for (const laneId of task.expectedLanes) {
    const slot = mustSlot(task, laneId);
    const ok = phase === 'propose' ? slot.original !== null : slot.revision !== null;
    const error = phase === 'propose' ? slot.proposeError : slot.challengeError;
    if (ok) successes += 1;
    if (error) problem = error;
  }
  if (successes !== 1 || problem === null) return 'failed';
  return problem.code === 'lane-rejected' ? 'one-side-rejection' : 'one-side-failure';
}

function refreshAgreement<TSnapshot>(task: MutableTask<TSnapshot>): void {
  const left = mustSlot(task, 'lane-1').original;
  const right = mustSlot(task, 'lane-2').original;
  if (left && right && canonicalCandidate(left) === canonicalCandidate(right)) task.agreement = 'both-lanes-match';
  else task.agreement = 'none';
}

function canonicalCandidate(candidate: ParallelCandidate): string {
  return JSON.stringify({ summary: candidate.summary, changes: candidate.changes, missing: candidate.missing });
}

function changeWritesMain(change: ParallelChange): boolean {
  return MAIN_PARTS.has(change.part) || MAIN_PARTS.has(change.parameter) || change.part.startsWith('main-version/');
}

function sealInput<TSnapshot>(input: ParallelTaskInput<TSnapshot>): ParallelSealedInput<TSnapshot> {
  if (!isRecord(input)) throw contractError('invalid-input', '输入无效');
  const { designVersion, taskText, snapshot, constraints } = input;
  if (typeof designVersion !== 'string' || designVersion.trim() === '') throw contractError('invalid-input', '设计版本无效');
  if (typeof taskText !== 'string' || taskText.trim() === '') throw contractError('invalid-input', '任务说明无效');
  if (!isRecord(snapshot) && !Array.isArray(snapshot)) throw contractError('invalid-input', '设计快照无效');
  let clonedSnapshot: TSnapshot;
  let clonedConstraints: unknown;
  try {
    clonedSnapshot = structuredClone(snapshot) as TSnapshot;
    clonedConstraints = structuredClone(constraints);
  } catch {
    throw contractError('invalid-input', '设计快照不能封存');
  }
  if (!Array.isArray(clonedConstraints)) throw contractError('invalid-input', '约束无效');
  const sealedConstraints: ParallelConstraint[] = [];
  for (const item of clonedConstraints) {
    if (!isRecord(item) || typeof item.id !== 'string' || item.id.trim() === '' || typeof item.statement !== 'string' || item.statement.trim() === '') {
      throw contractError('invalid-input', '约束无效');
    }
    sealedConstraints.push(Object.freeze({ id: item.id, statement: item.statement }));
  }
  deepFreeze(clonedSnapshot);
  return Object.freeze({
    designVersion,
    snapshot: clonedSnapshot,
    constraints: Object.freeze(sealedConstraints),
    taskText,
  });
}

function createTask<TSnapshot>(requestId: string, input: ParallelSealedInput<TSnapshot>): MutableTask<TSnapshot> {
  return {
    requestId,
    designVersion: input.designVersion,
    status: 'running',
    engagement: 'dual',
    phase: 'proposing',
    input,
    lane2Absence: null,
    authorization: null,
    cancellation: null,
    slots: {
      'lane-1': emptySlot('lane-1'),
      'lane-2': emptySlot('lane-2'),
    },
    ignored: [],
    firstFailure: null,
    calls: {
      propose: { 'lane-1': 0, 'lane-2': 0 },
      challenge: { 'lane-1': 0, 'lane-2': 0 },
    },
    agreement: 'none',
    controller: new AbortController(),
    expectedLanes: [],
    started: false,
  };
}

function project<TSnapshot>(task: MutableTask<TSnapshot>): ParallelRunState<TSnapshot> {
  const lane1 = viewSlot(mustSlot(task, 'lane-1'));
  const lane2 = viewSlot(mustSlot(task, 'lane-2'));
  const records: readonly ParallelLaneRecord[] = Object.freeze([
    Object.freeze({ laneId: 'lane-1', original: lane1.original, revision: lane1.revision }),
    Object.freeze({ laneId: 'lane-2', original: lane2.original, revision: lane2.revision }),
  ]);
  const calls: ParallelCallCounts = Object.freeze({
    propose: Object.freeze({
      'lane-1': task.calls.propose['lane-1'] ?? 0,
      'lane-2': task.calls.propose['lane-2'] ?? 0,
    }),
    challenge: Object.freeze({
      'lane-1': task.calls.challenge['lane-1'] ?? 0,
      'lane-2': task.calls.challenge['lane-2'] ?? 0,
    }),
  });
  return Object.freeze({
    contractId: PARALLEL_CONTRACT_ID,
    requestId: task.requestId,
    designVersion: task.designVersion,
    status: task.status,
    engagement: task.engagement,
    phase: task.phase,
    input: task.input,
    lane2Absence: task.lane2Absence,
    authorization: task.authorization,
    cancellation: task.cancellation,
    slots: Object.freeze({ 'lane-1': lane1, 'lane-2': lane2 }),
    records,
    ignored: Object.freeze(task.ignored.slice()),
    firstFailure: task.firstFailure,
    calls,
    challengeRounds: 1 as const,
    agreement: task.agreement,
    scientificValidation: PARALLEL_SCIENTIFIC_VALIDATION,
    approval: PARALLEL_APPROVAL,
    mainVersionWritten: false as const,
  });
}

function viewSlot(slot: MutableSlot): ParallelLaneSlot {
  return Object.freeze({
    laneId: slot.laneId,
    original: slot.original,
    revision: slot.revision,
    proposeError: slot.proposeError,
    challengeError: slot.challengeError,
  });
}

function emptySlot(laneId: ParallelLaneId): MutableSlot {
  return { laneId, original: null, revision: null, proposeError: null, challengeError: null };
}

function mustSlot<TSnapshot>(task: MutableTask<TSnapshot>, laneId: ParallelLaneId): MutableSlot {
  const slot = task.slots[laneId];
  if (!slot) throw contractError('invalid-result', '分路槽位缺失', { laneId, requestId: task.requestId, designVersion: task.designVersion });
  return slot;
}

function bump<TSnapshot>(task: MutableTask<TSnapshot>, phase: ParallelResultPhase, laneId: ParallelLaneId): void {
  const table = task.calls[phase];
  table[laneId] = (table[laneId] ?? 0) + 1;
}

function phaseDecided(slot: MutableSlot, phase: ParallelResultPhase): boolean {
  if (phase === 'propose') return slot.original !== null || slot.proposeError !== null;
  return slot.revision !== null || slot.challengeError !== null;
}

function portFor<TSnapshot>(ports: ParallelPorts<TSnapshot>, laneId: ParallelLaneId): ParallelLanePort<TSnapshot> {
  const port = laneId === 'lane-1' ? ports.lane1 : ports.lane2;
  if (port === null || port.available !== true) {
    throw contractError('lane-absent', LANE2_ABSENT_MESSAGE, { laneId });
  }
  return port;
}

function lane2Ready<TSnapshot>(port: ParallelLanePort<TSnapshot> | null): port is ParallelLanePort<TSnapshot> {
  return port !== null && port.available === true && port.laneId === 'lane-2';
}

function isTerminal(status: ParallelStatus): boolean {
  return status !== 'awaiting-authorization' && status !== 'running';
}

/** Cancel mutates status while a phase is awaiting ports. The annotation stops TS from freezing the previous literal. */
function liveStatus(status: ParallelStatus): ParallelStatus {
  return status;
}

function taskRef<TSnapshot>(task: MutableTask<TSnapshot>): { requestId: string; designVersion: string; laneId: null } {
  return { requestId: task.requestId, designVersion: task.designVersion, laneId: null };
}

function messageOf(error: unknown): string {
  if (error instanceof Error && error.message.trim() !== '') return error.message;
  if (typeof error === 'string' && error.trim() !== '') return error;
  return '分路失败';
}

function contractError(
  code: ParallelErrorContract['code'],
  message: string,
  extra?: { laneId?: ParallelLaneId | null; requestId?: string | null; designVersion?: string | null },
): ParallelContractError {
  return new ParallelContractError(errorContract(code, message, extra));
}

function errorContract(
  code: ParallelErrorContract['code'],
  message: string,
  extra?: { laneId?: ParallelLaneId | null; requestId?: string | null; designVersion?: string | null },
): ParallelErrorContract {
  return Object.freeze({
    code,
    message,
    laneId: extra?.laneId ?? null,
    requestId: extra?.requestId ?? null,
    designVersion: extra?.designVersion ?? null,
  });
}

function deepFreeze<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const key of Object.keys(value)) {
    deepFreeze((value as Record<string, unknown>)[key]);
  }
  return Object.freeze(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
