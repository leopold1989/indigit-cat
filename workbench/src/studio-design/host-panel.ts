/**
 * Usage panel for both lanes: capabilities, permission, and readiness.
 * Offline demo and disconnected stay labeled. One return is not shown as two lanes.
 */

import {HOST_ONLINE, HOST_SCHEMA, HOST_SCIENTIFIC_VALIDATION, freezeDeep} from './host-contract.ts';
import type {HostCapability, HostConnection, HostCost, HostPermission, HostReadiness} from './host-contract.ts';
import {LANE2_ABSENT_CODE, LANE2_ABSENT_MESSAGE} from './parallel-contract.ts';
import type {ParallelEngagement, ParallelLaneId, ParallelPhase, ParallelStatus} from './parallel-contract.ts';

export type HostLanePanel = Readonly<{
  laneId: ParallelLaneId;
  capabilities: readonly HostCapability[];
  permission: HostPermission;
  readiness: HostReadiness;
  independent: true;
  absence: Readonly<{code: typeof LANE2_ABSENT_CODE; message: typeof LANE2_ABSENT_MESSAGE}> | null;
}>;

export type HostActionState = Readonly<{
  enabled: boolean;
  sends: boolean;
  reason: string | null;
}>;

export type HostUsagePanel = Readonly<{
  schema: typeof HOST_SCHEMA;
  connection: HostConnection;
  realOnlineHost: typeof HOST_ONLINE;
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
  lanes: readonly HostLanePanel[];
  actions: Readonly<{
    directEdit: HostActionState;
    singleLane: HostActionState;
    dualLane: HostActionState;
    cancel: HostActionState;
    crossChallenge: HostActionState & Readonly<{rounds: 1; issued: number}>;
  }>;
  cost: HostCost;
  requestId: string | null;
  designVersion: string | null;
  status: ParallelStatus | 'idle';
  phase: ParallelPhase | 'idle';
  engagement: ParallelEngagement | null;
  confirmed: boolean;
  disguisedSingleReturn: false;
}>;

export type HostPanelInput = Readonly<{
  connection: HostConnection;
  cost: HostCost;
  confirmed: boolean;
  requestId: string | null;
  designVersion: string | null;
  status: ParallelStatus | 'idle';
  phase: ParallelPhase | 'idle';
  engagement: ParallelEngagement | null;
  running: boolean;
  challengeIssued: number;
  lanes: Readonly<Record<ParallelLaneId, Readonly<{
    attached: boolean;
    refused: boolean;
    permission: HostPermission;
    capabilities: readonly HostCapability[];
    expected: boolean;
    outcome: 'idle' | 'running' | 'complete' | 'rejected' | 'failed' | 'cancelled';
  }>>>;
}>;

export function buildHostPanel(input: HostPanelInput): HostUsagePanel {
  const lane1 = laneView('lane-1', input);
  const lane2 = laneView('lane-2', input);
  const connected = input.connection !== 'disconnected';
  const lane1Ready = lane1.permission !== 'refused' && lane1.permission !== 'absent' && lane1.permission !== 'disconnected';
  const lane2Ready = lane2.permission !== 'refused' && lane2.permission !== 'absent' && lane2.permission !== 'disconnected';
  const panel: HostUsagePanel = {
    schema: HOST_SCHEMA,
    connection: input.connection,
    realOnlineHost: HOST_ONLINE,
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
    lanes: [lane1, lane2],
    actions: {
      directEdit: {enabled: true, sends: false, reason: null},
      singleLane: {
        enabled: connected && input.confirmed && lane1Ready && !input.running,
        sends: true,
        reason: !connected ? '未连接' : lane1.permission === 'refused' ? '这一路已拒绝' : input.confirmed ? null : '还没有确认片段',
      },
      dualLane: {
        enabled: connected && input.confirmed && lane1Ready && lane2Ready && !input.running,
        sends: true,
        reason: !lane2Ready ? LANE2_ABSENT_MESSAGE : lane1.permission === 'refused' ? '这一路已拒绝' : input.confirmed ? null : '还没有确认片段',
      },
      cancel: {enabled: input.running, sends: false, reason: input.running ? null : '没有进行中的调用'},
      crossChallenge: {
        enabled: connected && lane1Ready && lane2Ready,
        sends: true,
        rounds: 1,
        issued: input.challengeIssued,
        reason: lane1Ready && lane2Ready ? '封存后只进行一轮交叉质疑' : '两路都准备好之后才交叉质疑',
      },
    },
    cost: input.cost,
    requestId: input.requestId,
    designVersion: input.designVersion,
    status: input.status,
    phase: input.phase,
    engagement: input.engagement,
    confirmed: input.confirmed,
    disguisedSingleReturn: false,
  };
  return freezeDeep(panel);
}

function laneView(laneId: ParallelLaneId, input: HostPanelInput): HostLanePanel {
  const lane = input.lanes[laneId];
  let readiness: HostReadiness = 'ready';
  if (lane.refused || lane.permission === 'refused') readiness = 'refused';
  else if (lane.permission === 'disconnected') readiness = 'disconnected';
  else if (!lane.attached || lane.permission === 'absent') readiness = 'absent';
  else if (lane.outcome === 'cancelled') readiness = 'cancelled';
  else if (lane.outcome === 'rejected') readiness = 'rejected';
  else if (lane.outcome === 'failed') readiness = 'failed';
  else if (lane.outcome === 'complete') readiness = 'complete';
  else if (lane.outcome === 'running') readiness = 'running';
  return {
    laneId,
    capabilities: lane.capabilities.slice(),
    permission: lane.permission,
    readiness,
    independent: true,
    absence: laneId === 'lane-2' && readiness === 'absent'
      ? {code: LANE2_ABSENT_CODE, message: LANE2_ABSENT_MESSAGE}
      : null,
  };
}
