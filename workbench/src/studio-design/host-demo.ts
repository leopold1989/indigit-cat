/**
 * Local dual-port demo. Both lanes are independent and labeled offline.
 * This does not read a key, open a socket, or mark an online call as passed.
 */

import {HOST_ONLINE, HOST_SCIENTIFIC_VALIDATION} from './host-contract.ts';
import type {HostSnapshot} from './host-contract.ts';
import {createHostBoundary} from './host-boundary.ts';
import type {HostBoundary, HostLaneHandlers, HostRun} from './host-boundary.ts';
import type {HostUsagePanel} from './host-panel.ts';
import type {HostExportEnvelope} from './host-exchange.ts';
import type {ParallelLaneId, ParallelProposeRequest} from './parallel-contract.ts';

const TASK = '比较同一工况下的两项高度';

export function createOfflineDemoHandlers(): Readonly<{lane1: HostLaneHandlers; lane2: HostLaneHandlers}> {
  return {
    lane1: handlersFor('lane-1', 0.025, 0.04),
    lane2: handlersFor('lane-2', 0.03, 0.041),
  };
}

export async function runOfflineDualDemo(options?: Readonly<{createRequestId?: () => string}>): Promise<Readonly<{
  boundary: HostBoundary;
  panel: HostUsagePanel;
  run: HostRun;
  exports: readonly HostExportEnvelope[];
  realOnlineHost: typeof HOST_ONLINE;
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
}>> {
  const handlers = createOfflineDemoHandlers();
  const boundary = createHostBoundary({
    attachment: {kind: 'offline-demo', lane1: handlers.lane1, lane2: handlers.lane2},
    createRequestId: options?.createRequestId,
  });
  const draft = {
    designVersion: 'dv-1',
    taskText: TASK,
    constraints: [{id: 'keep', statement: '保持登记范围'}],
    snapshot: {lip: {heightM: 0.02}, note: '只留在本地的说明'},
  };
  const preview = boundary.preview(draft, {paths: ['lip.heightM']});
  if (preview.cost.known !== false || preview.cost.amount !== null || preview.sendable !== true) {
    throw new Error('离线演示的费用必须保持未知，并且只在确认后可发送。');
  }
  boundary.confirm(draft, {paths: ['lip.heightM']});
  const run = await boundary.start('dual');
  return Object.freeze({
    boundary,
    panel: run.panel,
    run,
    exports: run.exports,
    realOnlineHost: HOST_ONLINE,
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
  });
}

function handlersFor(laneId: ParallelLaneId, proposed: number, revised: number): HostLaneHandlers {
  return {
    propose(request: ParallelProposeRequest<HostSnapshot>) {
      if (request.laneId !== laneId) return Promise.reject(new Error('端口与分路不一致'));
      return Promise.resolve({
        status: 'candidate' as const,
        candidate: {
          requestId: request.requestId,
          designVersion: request.designVersion,
          laneId: request.laneId,
          summary: `离线演示 ${laneId} 的独立候选`,
          changes: [height(proposed)],
          missing: [{id: 'mass', item: '质量未知'}],
          evidenceRefs: [{id: 'e1', ref: `local:${laneId}`}],
          suggestedTests: [{id: 'gap', text: '核对尾门开合间隙'}],
        },
      });
    },
    challenge(request) {
      if (request.laneId !== laneId || request.round !== 1) return Promise.reject(new Error('质疑范围无效'));
      if (request.peerOriginal.laneId === laneId) return Promise.reject(new Error('不能把同一返回当作两路'));
      return Promise.resolve({
        status: 'revision' as const,
        revision: {
          requestId: request.requestId,
          designVersion: request.designVersion,
          laneId: request.laneId,
          round: 1 as const,
          summary: `离线演示 ${laneId} 的一轮质疑`,
          changes: [height(revised)],
          evidenceRefs: [{id: 'e1', ref: `local:${laneId}`}],
          objections: [{id: 'o1', text: '后到的数值不能直接获胜', changeId: 'height'}],
          suggestedTests: [{id: 'gap', text: '核对尾门开合间隙'}],
        },
      });
    },
  };
}

function height(value: number) {
  return {
    id: 'height',
    part: 'rear-deck',
    parameter: 'heightM',
    unit: 'm',
    op: 'set' as const,
    value,
    assurance: 'assumption' as const,
  };
}
