/**
 * Authorized-host boundary. Ports and checks come from the G3 scheduler and the G6 review.
 * Calls start only after the user confirms a fragment. Refusal stops that lane.
 * No network call, proxy, command, or old-lab fallback is performed here.
 */

import {createParallelScheduler} from './parallel.ts';
import type {
  ParallelCandidate,
  ParallelChallengeRequest,
  ParallelLaneContext,
  ParallelLaneId,
  ParallelLanePort,
  ParallelProposeRequest,
  ParallelRunState,
  ParallelScheduler,
} from './parallel.ts';
import {createReviewProposal, openParallelReview, replayProposal} from './review.ts';
import type {ReviewParallelBinding, ReviewProposal, ReviewReplay, ReviewSession} from './review.ts';
import type {DesignDocument} from './revision.ts';
import {
  HOST_ONLINE,
  HOST_SCIENTIFIC_VALIDATION,
  freezeDeep,
  hostFail,
  isPlainRecord,
  isSecretValue,
  keyClass,
  quotedCost,
  unknownCost,
} from './host-contract.ts';
import type {HostCapability, HostConnection, HostCost, HostPermission, HostRejectCode, HostSnapshot} from './host-contract.ts';
import {confirmFragment, previewScope} from './host-fragment.ts';
import type {HostConfirmedFragment, HostDraft, HostFragmentSelection, HostScopePreview} from './host-fragment.ts';
import {
  buildChallengeExport,
  buildProposeExport,
  evaluateReply,
  exportIdFor,
  sanitizePortBody,
} from './host-exchange.ts';
import type {HostExportEnvelope, HostReplyDecision} from './host-exchange.ts';
import {buildHostPanel} from './host-panel.ts';
import type {HostUsagePanel} from './host-panel.ts';

export type HostLaneHandlers = Readonly<{
  propose: ParallelLanePort<HostSnapshot>['propose'];
  challenge?: ParallelLanePort<HostSnapshot>['challenge'];
}>;

export type HostAttachment =
  | Readonly<{kind: 'disconnected'}>
  | Readonly<{kind: 'offline-demo'; lane1: HostLaneHandlers; lane2: HostLaneHandlers | null}>
  | Readonly<{kind: 'exchange'; lane2: 'present' | 'absent'}>
  | Readonly<{
      kind: 'authorized-port';
      grantId: string;
      costQuote?: Readonly<{amount: number; currency: string}> | null;
      lane1: ParallelLanePort<HostSnapshot>;
      lane2: ParallelLanePort<HostSnapshot> | null;
    }>;

export type HostBoundaryOptions = Readonly<{
  attachment: HostAttachment;
  createRequestId?: () => string;
}>;

export type HostCallCounts = Readonly<{
  propose: Readonly<Record<ParallelLaneId, number>>;
  challenge: Readonly<Record<ParallelLaneId, number>>;
}>;

export type HostRejection = Readonly<{
  code: HostRejectCode;
  exportId: string | null;
  requestId: string | null;
  designVersion: string | null;
  laneId: ParallelLaneId | null;
}>;

export type HostRun = Readonly<{
  state: ParallelRunState<HostSnapshot> | null;
  panel: HostUsagePanel;
  exports: readonly HostExportEnvelope[];
  rejected: readonly HostRejection[];
  innerCalls: HostCallCounts;
  realOnlineHost: typeof HOST_ONLINE;
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
  independentLanes: boolean;
}>;

type PendingReply = {
  expected: {
    exportId: string;
    requestId: string;
    designVersion: string;
    laneId: ParallelLaneId;
    phase: 'propose' | 'challenge';
  };
  resolve: (body: HostReplyDecision) => void;
};

type MutableCounts = {
  propose: Record<ParallelLaneId, number>;
  challenge: Record<ParallelLaneId, number>;
};

const ATTACHMENT_KEYS: Readonly<Record<string, readonly string[]>> = {
  disconnected: ['kind'],
  'offline-demo': ['kind', 'lane1', 'lane2'],
  exchange: ['kind', 'lane2'],
  'authorized-port': ['kind', 'grantId', 'lane1', 'lane2', 'costQuote'],
};

const GRANT_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;

export type HostBoundary = Readonly<{
  realOnlineHost: typeof HOST_ONLINE;
  preview: (draft: HostDraft, selection: HostFragmentSelection) => HostScopePreview;
  confirm: (draft: HostDraft, selection: HostFragmentSelection) => HostConfirmedFragment;
  panel: () => HostUsagePanel;
  start: (entry: 'dual' | 'single-direct') => Promise<HostRun>;
  authorizeSingle: (requestId: string) => Promise<HostRun>;
  cancel: (requestId: string, reason: string) => HostRun;
  refuse: (laneId: ParallelLaneId, reason: string) => HostUsagePanel;
  directEdit: (input: unknown) => Readonly<{mode: 'direct-edit'; sent: false; proposal: ReviewProposal}>;
  review: (doc: DesignDocument, binding: ReviewParallelBinding) => ReviewSession;
  replay: (session: ReviewSession, doc: DesignDocument, proposal: ReviewProposal) => ReviewReplay;
  importReply: (reply: unknown) => Readonly<{accepted: boolean; code: HostRejectCode | 'accepted'}>;
  exports: () => readonly HostExportEnvelope[];
  rejected: () => readonly HostRejection[];
  whenExports: (count: number) => Promise<void>;
  fragment: () => HostConfirmedFragment | null;
  innerCalls: () => HostCallCounts;
}>;

export function createHostBoundary(options: HostBoundaryOptions): HostBoundary {
  assertAttachment(options);
  const attachment = options.attachment;
  const connection = connectionOf(attachment);
  const cost = costOf(attachment);
  const refused = new Map<ParallelLaneId, string>();
  const laneAbort: Record<ParallelLaneId, AbortController> = {
    'lane-1': new AbortController(),
    'lane-2': new AbortController(),
  };
  const exports: HostExportEnvelope[] = [];
  const rejected: HostRejection[] = [];
  const consumed = new Set<string>();
  const pendings = new Map<string, PendingReply>();
  const exportWaiters: {count: number; resolve: () => void}[] = [];
  const innerCalls: MutableCounts = {
    propose: {'lane-1': 0, 'lane-2': 0},
    challenge: {'lane-1': 0, 'lane-2': 0},
  };
  let confirmed: HostConfirmedFragment | null = null;
  let scheduler: ParallelScheduler<HostSnapshot> | null = null;
  let lastState: ParallelRunState<HostSnapshot> | null = null;

  function notifyExports(): void {
    for (const waiter of exportWaiters.splice(0)) {
      if (exports.length >= waiter.count) waiter.resolve();
      else exportWaiters.push(waiter);
    }
  }

  function rememberRejection(code: HostRejectCode, laneId: ParallelLaneId | null, requestId: string | null, designVersion: string | null, exportId: string | null): void {
    rejected.push(Object.freeze({code, exportId, requestId, designVersion, laneId}));
  }

  function pushExport(envelope: HostExportEnvelope): void {
    exports.push(envelope);
    notifyExports();
  }

  function lanePermission(laneId: ParallelLaneId): HostPermission {
    if (refused.has(laneId)) return 'refused';
    if (attachment.kind === 'disconnected') return 'disconnected';
    if (laneId === 'lane-2' && !lane2Attached(attachment)) return 'absent';
    if (attachment.kind === 'offline-demo') return 'offline-demo';
    if (attachment.kind === 'exchange') return 'exchange';
    return 'authorized';
  }

  function capabilitiesFor(laneId: ParallelLaneId): readonly HostCapability[] {
    if (lanePermission(laneId) === 'disconnected' || lanePermission(laneId) === 'absent') return [];
    return ['propose', 'challenge'];
  }

  function outcomeFor(laneId: ParallelLaneId, state: ParallelRunState<HostSnapshot> | null): HostPanelInputLane['outcome'] {
    if (!state || state.engagement === 'blocked-absent') return 'idle';
    const participates = state.engagement === 'dual' || laneId === 'lane-1';
    if (!participates) return 'idle';
    if (state.status === 'cancelled') return 'cancelled';
    const slot = state.slots[laneId];
    if (state.phase === 'proposing') return 'running';
    if (state.phase === 'challenging' && slot.revision === null && slot.challengeError === null && slot.original !== null) return 'running';
    if (slot.proposeError?.code === 'lane-rejected' || slot.challengeError?.code === 'lane-rejected') return 'rejected';
    if (slot.proposeError || slot.challengeError) return 'failed';
    if (slot.revision !== null || slot.original !== null) return 'complete';
    return 'idle';
  }

  function panel(): HostUsagePanel {
    const state = scheduler?.current() ?? lastState;
    const phaseRunning = state?.status === 'running';
    return buildHostPanel({
      connection,
      cost,
      confirmed: confirmed !== null,
      requestId: state?.requestId ?? null,
      designVersion: confirmed?.designVersion ?? state?.designVersion ?? null,
      status: state?.status ?? 'idle',
      phase: state?.phase ?? 'idle',
      engagement: state?.engagement ?? null,
      running: phaseRunning,
      challengeIssued: exports.some(item => item.phase === 'challenge') ? 1 : 0,
      lanes: {
        'lane-1': {
          attached: attachment.kind !== 'disconnected',
          refused: refused.has('lane-1'),
          permission: lanePermission('lane-1'),
          capabilities: capabilitiesFor('lane-1'),
          expected: true,
          outcome: outcomeFor('lane-1', state),
        },
        'lane-2': {
          attached: lane2Attached(attachment),
          refused: refused.has('lane-2'),
          permission: lanePermission('lane-2'),
          capabilities: capabilitiesFor('lane-2'),
          expected: state?.engagement === 'dual',
          outcome: outcomeFor('lane-2', state),
        },
      },
    });
  }

  function counts(): HostCallCounts {
    return freezeDeep({
      propose: {...innerCalls.propose},
      challenge: {...innerCalls.challenge},
    });
  }

  function runView(state: ParallelRunState<HostSnapshot> | null): HostRun {
    lastState = state;
    const independent = !(state && sameReturn(state));
    return freezeDeep({
      state,
      panel: panel(),
      exports: exports.slice(),
      rejected: rejected.slice(),
      innerCalls: counts(),
      realOnlineHost: HOST_ONLINE,
      scientificValidation: HOST_SCIENTIFIC_VALIDATION,
      independentLanes: independent,
    });
  }

  async function dispatch(
    laneId: ParallelLaneId,
    phase: 'propose' | 'challenge',
    request: ParallelProposeRequest<HostSnapshot> | ParallelChallengeRequest,
    context: ParallelLaneContext,
    invoke: (() => Promise<unknown>) | null,
  ): Promise<unknown> {
    const reason = refused.get(laneId);
    if (reason) return {status: 'reject', reason};
    if (context.signal.aborted || laneAbort[laneId].signal.aborted) {
      return {status: 'reject', reason: '调用已停止'};
    }
    const exportId = exportIdFor(request.requestId, laneId, phase);
    const expected = {
      exportId,
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId,
      phase,
    };
    if (phase === 'propose') {
      const propose = request as ParallelProposeRequest<HostSnapshot>;
      if (!isPlainRecord(propose.snapshot)) hostFail('forbidden-field', '发送片段无效。未发送。');
      pushExport(buildProposeExport({
        requestId: propose.requestId,
        designVersion: propose.designVersion,
        laneId,
        taskText: propose.taskText,
        constraints: propose.constraints,
        fields: propose.snapshot,
        cost,
        connection,
      }));
    } else {
      const challenge = request as ParallelChallengeRequest;
      pushExport(buildChallengeExport({
        requestId: challenge.requestId,
        designVersion: challenge.designVersion,
        laneId,
        original: challenge.original,
        peerOriginal: challenge.peerOriginal,
        cost,
        connection,
      }));
    }
    const linked = AbortSignal.any([context.signal, laneAbort[laneId].signal]);
    let decision: HostReplyDecision;
    try {
      decision = await Promise.race([
        takeBody(invoke, expected, linked),
        aborted(linked),
      ]);
    } catch (error) {
      if (linked.aborted || refused.has(laneId)) {
        const stopped = refused.get(laneId) ?? '调用已停止';
        rememberRejection(refused.has(laneId) ? 'refused' : 'cancelled', laneId, request.requestId, request.designVersion, exportId);
        return {status: 'reject', reason: stopped};
      }
      throw error;
    }
    if (linked.aborted || refused.has(laneId)) {
      rememberRejection(refused.has(laneId) ? 'refused' : 'cancelled', laneId, request.requestId, request.designVersion, exportId);
      return {status: 'reject', reason: refused.get(laneId) ?? '调用已停止'};
    }
    if (!decision.ok) {
      rememberRejection(decision.code, laneId, request.requestId, request.designVersion, exportId);
      return {status: 'reject', reason: decision.code};
    }
    return decision.body;
  }

  function takeBody(
    invoke: (() => Promise<unknown>) | null,
    expected: PendingReply['expected'],
    signal: AbortSignal,
  ): Promise<HostReplyDecision> {
    if (invoke === null) {
      return new Promise(resolve => {
        pendings.set(expected.exportId, {expected, resolve});
        signal.addEventListener('abort', () => {
          const pending = pendings.get(expected.exportId);
          if (!pending) return;
          pendings.delete(expected.exportId);
          consumed.add(expected.exportId);
          resolve({ok: false, code: 'cancelled'});
        }, {once: true});
      });
    }
    const laneId = expected.laneId;
    const phase = expected.phase;
    innerCalls[phase][laneId] += 1;
    return Promise.resolve()
      .then(() => invoke())
      .then(body => sanitizePortBody(body, expected));
  }

  function wrap(laneId: ParallelLaneId, handlers: HostLaneHandlers | ParallelLanePort<HostSnapshot> | 'exchange'): ParallelLanePort<HostSnapshot> {
    return {
      laneId,
      available: true,
      propose(request, context) {
        const invoke = handlers === 'exchange' ? null : () => handlers.propose(request, linkedContext(context, laneId));
        return dispatch(laneId, 'propose', request, context, invoke) as Promise<Awaited<ReturnType<ParallelLanePort<HostSnapshot>['propose']>>>;
      },
      challenge(request, context) {
        const invoke = handlers === 'exchange'
          ? null
          : () => (handlers.challenge ?? defaultChallenge)(request, linkedContext(context, laneId));
        return dispatch(laneId, 'challenge', request, context, invoke) as Promise<Awaited<ReturnType<ParallelLanePort<HostSnapshot>['challenge']>>>;
      },
    };
  }

  function linkedContext(context: ParallelLaneContext, laneId: ParallelLaneId): ParallelLaneContext {
    return Object.freeze({
      signal: AbortSignal.any([context.signal, laneAbort[laneId].signal]),
      requestId: context.requestId,
      designVersion: context.designVersion,
    });
  }

  function ports(): {lane1: ParallelLanePort<HostSnapshot>; lane2: ParallelLanePort<HostSnapshot> | null} {
    if (attachment.kind === 'disconnected') hostFail('disconnected', '宿主未连接。未发送。');
    if (attachment.kind === 'offline-demo') {
      return {
        lane1: wrap('lane-1', attachment.lane1),
        lane2: attachment.lane2 ? wrap('lane-2', attachment.lane2) : null,
      };
    }
    if (attachment.kind === 'exchange') {
      return {
        lane1: wrap('lane-1', 'exchange'),
        lane2: attachment.lane2 === 'present' ? wrap('lane-2', 'exchange') : null,
      };
    }
    const lane2 = attachment.lane2 && attachment.lane2.available === true && attachment.lane2.laneId === 'lane-2'
      ? wrap('lane-2', attachment.lane2)
      : null;
    return {lane1: wrap('lane-1', attachment.lane1), lane2};
  }

  function ensureScheduler(): ParallelScheduler<HostSnapshot> {
    if (scheduler) return scheduler;
    scheduler = createParallelScheduler(ports(), {createRequestId: options.createRequestId});
    return scheduler;
  }

  function requireFragment(): HostConfirmedFragment {
    if (!confirmed) hostFail('unconfirmed', '还没有确认要发送的片段。未发送。');
    return confirmed;
  }

  function taskInput(fragment: HostConfirmedFragment) {
    return {
      designVersion: fragment.designVersion,
      snapshot: fragment.fields,
      constraints: fragment.constraints,
      taskText: fragment.taskText,
    };
  }

  return Object.freeze({
    realOnlineHost: HOST_ONLINE,

    preview(draft, selection) {
      const lanes: ParallelLaneId[] = lane2Attached(attachment) ? ['lane-1', 'lane-2'] : ['lane-1'];
      return previewScope(draft, selection, {
        connection,
        lanes,
        costQuote: attachment.kind === 'authorized-port' ? attachment.costQuote ?? null : null,
      });
    },

    confirm(draft, selection) {
      confirmed = confirmFragment(draft, selection);
      return confirmed;
    },

    panel,

    async start(entry) {
      if (attachment.kind === 'disconnected') hostFail('disconnected', '宿主未连接。调用已拒绝。');
      if (entry !== 'dual' && entry !== 'single-direct') hostFail('not-ready', '入口无效。未发送。');
      if (entry === 'single-direct' && refused.has('lane-1')) hostFail('refused', '这一路已拒绝。调用已停止。');
      if (entry === 'dual' && refused.has('lane-1') && refused.has('lane-2')) hostFail('refused', '两路都已拒绝。调用已停止。');
      const fragment = requireFragment();
      const current = ensureScheduler();
      const state = await current.start(taskInput(fragment), {mode: entry === 'dual' ? 'dual' : 'single-direct'});
      return runView(state);
    },

    async authorizeSingle(requestId) {
      if (attachment.kind === 'disconnected') hostFail('disconnected', '宿主未连接。调用已拒绝。');
      if (refused.has('lane-1')) hostFail('refused', '这一路已拒绝。调用已停止。');
      const current = ensureScheduler();
      const state = await current.authorizeSingleLane(requestId);
      return runView(state);
    },

    cancel(requestId, reason) {
      if (!scheduler) hostFail('not-ready', '没有可取消的调用。');
      const state = scheduler.cancel({requestId, reason});
      return runView(state);
    },

    refuse(laneId, reason) {
      if (laneId !== 'lane-1' && laneId !== 'lane-2') hostFail('wrong-lane', '分路标识不匹配。');
      if (typeof reason !== 'string' || reason.trim() === '') hostFail('refused', '拒绝理由无效。调用已停止。');
      refused.set(laneId, reason);
      laneAbort[laneId].abort(reason);
      rememberRejection('refused', laneId, lastState?.requestId ?? null, confirmed?.designVersion ?? null, null);
      return panel();
    },

    directEdit(input) {
      const proposal = createReviewProposal(input);
      return Object.freeze({mode: 'direct-edit' as const, sent: false as const, proposal});
    },

    review(doc, binding) {
      if (!lastState) hostFail('not-ready', '还没有封存的双路结果。未改版本。');
      return openParallelReview(doc, lastState, binding);
    },

    replay(session, doc, proposal) {
      const before = exports.length;
      const result = replayProposal(session, doc, proposal);
      if (exports.length !== before) exports.length = before;
      rememberRejection('replay', null, proposal.requestId, proposal.designVersion, null);
      return result;
    },

    importReply(reply) {
      const exportId = isPlainRecord(reply) && typeof reply.exportId === 'string' ? reply.exportId : null;
      if (exportId && consumed.has(exportId)) {
        rememberRejection('replay', null, null, null, exportId);
        return Object.freeze({accepted: false, code: 'replay' as const});
      }
      const pending = exportId ? pendings.get(exportId) : undefined;
      if (!pending) {
        const code: HostRejectCode = exportId && exports.some(item => item.exportId === exportId) ? 'replay' : 'request-mismatch';
        rememberRejection(code, null, null, null, exportId);
        return Object.freeze({accepted: false, code});
      }
      const decision = evaluateReply(reply, pending.expected);
      if (!decision.ok && (decision.code === 'wrong-version' || decision.code === 'wrong-lane' || decision.code === 'request-mismatch')) {
        rememberRejection(decision.code, pending.expected.laneId, pending.expected.requestId, pending.expected.designVersion, pending.expected.exportId);
        return Object.freeze({accepted: false, code: decision.code});
      }
      pendings.delete(exportId ?? pending.expected.exportId);
      consumed.add(pending.expected.exportId);
      if (!decision.ok) {
        rememberRejection(decision.code, pending.expected.laneId, pending.expected.requestId, pending.expected.designVersion, pending.expected.exportId);
      }
      pending.resolve(decision);
      return Object.freeze({accepted: decision.ok, code: decision.ok ? 'accepted' as const : decision.code});
    },

    exports() {
      return freezeDeep(exports.slice());
    },

    rejected() {
      return freezeDeep(rejected.slice());
    },

    whenExports(count) {
      if (exports.length >= count) return Promise.resolve();
      return new Promise(resolve => {
        exportWaiters.push({count, resolve});
      });
    },

    fragment() {
      return confirmed;
    },

    innerCalls: counts,
  });
}

type HostPanelInputLane = {
  outcome: 'idle' | 'running' | 'complete' | 'rejected' | 'failed' | 'cancelled';
};

function connectionOf(attachment: HostAttachment): HostConnection {
  if (attachment.kind === 'disconnected') return 'disconnected';
  if (attachment.kind === 'offline-demo') return 'offline-demo';
  if (attachment.kind === 'exchange') return 'exchange';
  return 'authorized-port';
}

function costOf(attachment: HostAttachment): HostCost {
  if (attachment.kind !== 'authorized-port') return unknownCost();
  return quotedCost(attachment.costQuote ?? null, 'authorized-port');
}

function lane2Attached(attachment: HostAttachment): boolean {
  if (attachment.kind === 'offline-demo') return attachment.lane2 !== null;
  if (attachment.kind === 'exchange') return attachment.lane2 === 'present';
  if (attachment.kind === 'authorized-port') {
    return attachment.lane2 !== null && attachment.lane2.available === true && attachment.lane2.laneId === 'lane-2';
  }
  return false;
}

function sameReturn(state: ParallelRunState<HostSnapshot>): boolean {
  const left = state.records.find(item => item.laneId === 'lane-1')?.original ?? null;
  const right = state.records.find(item => item.laneId === 'lane-2')?.original ?? null;
  if (!left || !right) return false;
  return left === right;
}

function defaultChallenge(request: ParallelChallengeRequest): Promise<{status: 'revision'; revision: {
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  round: 1;
  summary: string;
  changes: ParallelCandidate['changes'];
  evidenceRefs: ParallelCandidate['evidenceRefs'];
  objections: readonly {id: string; text: string; changeId: string | null}[];
  suggestedTests: ParallelCandidate['suggestedTests'];
}}> {
  const first = request.original.changes[0];
  return Promise.resolve({
    status: 'revision',
    revision: {
      requestId: request.requestId,
      designVersion: request.designVersion,
      laneId: request.laneId,
      round: 1,
      summary: `${request.laneId} 保持一轮质疑`,
      changes: first ? [{...first, assurance: 'assumption'}] : [],
      evidenceRefs: request.original.evidenceRefs.map(item => ({id: item.id, ref: item.ref})),
      objections: [{id: 'o1', text: '只保留一轮质疑', changeId: first?.id ?? null}],
      suggestedTests: request.original.suggestedTests.map(item => ({id: item.id, text: item.text})),
    },
  });
}

function aborted(signal: AbortSignal): Promise<never> {
  if (signal.aborted) return Promise.reject(Object.assign(new Error('aborted'), {name: 'AbortError'}));
  return new Promise((_, reject) => {
    signal.addEventListener('abort', () => {
      reject(Object.assign(new Error('aborted'), {name: 'AbortError'}));
    }, {once: true});
  });
}

function assertAttachment(options: HostBoundaryOptions): void {
  if (!isPlainRecord(options) || !isPlainRecord(options.attachment)) hostFail('forbidden-field', '宿主附件无效。未连接。');
  walkForbidden(options, '附件');
  const kind = String(options.attachment.kind);
  if (kind === 'online' || kind === 'proxy' || kind === 'lab' || kind === 'old-lab' || kind === 'mcp-lab') {
    hostFail('online-not-run', '真实在线宿主未运行。未连接。');
  }
  const allowed = ATTACHMENT_KEYS[kind];
  if (!allowed) hostFail('online-not-run', '这种宿主不能接入。真实在线调用未运行。');
  const present = Object.keys(options.attachment);
  for (const key of present) {
    if (!allowed.includes(key)) hostFail('forbidden-field', '宿主附件含有不能接入的字段。未连接。');
  }
  for (const key of allowed) {
    if (key === 'costQuote') continue;
    if (!Object.hasOwn(options.attachment, key)) hostFail('not-ready', '宿主附件不完整。未连接。');
  }
  if (options.attachment.kind === 'authorized-port') {
    const grantId = options.attachment.grantId;
    if (typeof grantId !== 'string' || !GRANT_TEXT.test(grantId) || isSecretValue(grantId)) {
      hostFail('secret-withheld', '授权标识不能是秘密。未连接。');
    }
  }
}

function walkForbidden(value: unknown, label: string): void {
  if (Array.isArray(value)) {
    for (const item of value) walkForbidden(item, label);
    return;
  }
  if (!isPlainRecord(value)) return;
  for (const [key, child] of Object.entries(value)) {
    const kind = keyClass(key);
    if (kind === 'secret') hostFail('secret-withheld', `${label}含有秘密。未连接。`);
    if (kind === 'forbidden' || kind === 'pollution') hostFail('forbidden-field', `${label}含有不能接入的字段。未连接。`);
    if (typeof child === 'function') continue;
    walkForbidden(child, label);
  }
}
