/**
 * Host-agnostic contracts for a dual-lane design draft schedule.
 * A later review step reads the sealed records. A later host adapter supplies the ports.
 * This module does not bind a vendor, a model name, or a reasoning tier.
 * Agreement, completion, and identical drafts are not scientific validation.
 */

export const PARALLEL_CONTRACT_ID = 'studio-design-parallel-v1' as const;

export const PARALLEL_SCIENTIFIC_VALIDATION = 'unvalidated' as const;
export type ParallelScientificValidation = typeof PARALLEL_SCIENTIFIC_VALIDATION;

export const PARALLEL_APPROVAL = 'not-approved' as const;
export type ParallelApproval = typeof PARALLEL_APPROVAL;

export const LANE2_ABSENT_CODE = 'lane-absent' as const;
export const LANE2_ABSENT_MESSAGE = '第二路缺席' as const;

export const PARALLEL_ERROR_CODES = [
  'lane-absent',
  'lane-failed',
  'lane-rejected',
  'cancelled',
  'late-result',
  'duplicate-result',
  'duplicate-request',
  'request-id-mismatch',
  'stale-design-version',
  'wrong-lane',
  'main-version-write',
  'invalid-input',
  'invalid-result',
  'unauthorized-single-lane',
  'task-active',
] as const;

export type ParallelErrorCode = (typeof PARALLEL_ERROR_CODES)[number];

export type ParallelLaneId = 'lane-1' | 'lane-2';

export type ParallelErrorContract = Readonly<{
  code: ParallelErrorCode;
  message: string;
  laneId: ParallelLaneId | null;
  requestId: string | null;
  designVersion: string | null;
}>;

export class ParallelContractError extends Error {
  readonly code: ParallelErrorCode;
  readonly laneId: ParallelLaneId | null;
  readonly requestId: string | null;
  readonly designVersion: string | null;

  constructor(contract: ParallelErrorContract) {
    super(contract.message);
    this.name = 'ParallelContractError';
    this.code = contract.code;
    this.laneId = contract.laneId;
    this.requestId = contract.requestId;
    this.designVersion = contract.designVersion;
  }
}

export type ParallelConstraint = Readonly<{
  id: string;
  statement: string;
}>;

/** Read-only generic snapshot. A later step binds real design data. */
export type ParallelTaskInput<TSnapshot> = Readonly<{
  designVersion: string;
  snapshot: TSnapshot;
  constraints: readonly ParallelConstraint[];
  taskText: string;
}>;

export type ParallelSealedInput<TSnapshot> = Readonly<{
  designVersion: string;
  snapshot: TSnapshot;
  constraints: readonly ParallelConstraint[];
  taskText: string;
}>;

export type ParallelChange = Readonly<{
  id: string;
  part: string;
  parameter: string;
  unit: string | null;
  op: 'set' | 'remove';
  value: string | number | boolean | null;
  /** Lane-supplied numbers stay assumptions. This schedule cannot raise them. */
  assurance: 'assumption';
}>;

export type ParallelMissing = Readonly<{
  id: string;
  item: string;
}>;

export type ParallelEvidenceRef = Readonly<{
  id: string;
  ref: string;
}>;

export type ParallelObjection = Readonly<{
  id: string;
  text: string;
  changeId: string | null;
}>;

export type ParallelSuggestedTest = Readonly<{
  id: string;
  text: string;
}>;

/** First submission. No peer fields and no hidden-reasoning field. */
export type ParallelCandidate = Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  summary: string;
  changes: readonly ParallelChange[];
  missing: readonly ParallelMissing[];
  evidenceRefs: readonly ParallelEvidenceRef[];
  suggestedTests: readonly ParallelSuggestedTest[];
}>;

/** Revision after both originals are sealed. The original record stays. */
export type ParallelRevision = Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  round: 1;
  summary: string;
  changes: readonly ParallelChange[];
  evidenceRefs: readonly ParallelEvidenceRef[];
  objections: readonly ParallelObjection[];
  suggestedTests: readonly ParallelSuggestedTest[];
}>;

export type ParallelProposeRequest<TSnapshot> = Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  snapshot: TSnapshot;
  constraints: readonly ParallelConstraint[];
  taskText: string;
}>;

export type ParallelChallengeRequest = Readonly<{
  requestId: string;
  designVersion: string;
  round: 1;
  laneId: ParallelLaneId;
  original: ParallelCandidate;
  peerOriginal: ParallelCandidate;
}>;

export type ParallelLaneContext = Readonly<{
  signal: AbortSignal;
  requestId: string;
  designVersion: string;
}>;

export type ParallelProposeResponse =
  | Readonly<{ status: 'candidate'; candidate: ParallelCandidate }>
  | Readonly<{ status: 'reject'; reason: string }>;

export type ParallelChallengeResponse =
  | Readonly<{ status: 'revision'; revision: ParallelRevision }>
  | Readonly<{ status: 'reject'; reason: string }>;

/** Injected async port. Availability is a property of the port, not of a named host. */
export type ParallelLanePort<TSnapshot> = Readonly<{
  laneId: ParallelLaneId;
  available: boolean;
  propose: (
    request: ParallelProposeRequest<TSnapshot>,
    context: ParallelLaneContext,
  ) => Promise<ParallelProposeResponse>;
  challenge: (
    request: ParallelChallengeRequest,
    context: ParallelLaneContext,
  ) => Promise<ParallelChallengeResponse>;
}>;

export type ParallelResultPhase = 'propose' | 'challenge';

/** One host packet. Late, duplicate, mismatched, and stale packets must not replace a sealed record. */
export type ParallelResultDelivery = Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  phase: ParallelResultPhase;
  body: ParallelProposeResponse | ParallelChallengeResponse;
}>;

export type ParallelCancelRequest = Readonly<{
  requestId: string;
  reason: string;
}>;

export type ParallelStatus =
  | 'awaiting-authorization'
  | 'running'
  | 'one-side-failure'
  | 'one-side-rejection'
  | 'failed'
  | 'cancelled'
  | 'complete';

export type ParallelEngagement =
  | 'blocked-absent'
  | 'single-direct'
  | 'single-authorized'
  | 'dual';

export type ParallelPhase = 'awaiting-authorization' | 'proposing' | 'challenging' | 'terminal';

export type ParallelLaneSlot = Readonly<{
  laneId: ParallelLaneId;
  original: ParallelCandidate | null;
  revision: ParallelRevision | null;
  proposeError: ParallelErrorContract | null;
  challengeError: ParallelErrorContract | null;
}>;

export type ParallelLaneRecord = Readonly<{
  laneId: ParallelLaneId;
  original: ParallelCandidate | null;
  revision: ParallelRevision | null;
}>;

export type ParallelCallCounts = Readonly<{
  propose: Readonly<Record<ParallelLaneId, number>>;
  challenge: Readonly<Record<ParallelLaneId, number>>;
}>;

export type ParallelRunState<TSnapshot> = Readonly<{
  contractId: typeof PARALLEL_CONTRACT_ID;
  requestId: string;
  designVersion: string;
  status: ParallelStatus;
  engagement: ParallelEngagement;
  phase: ParallelPhase;
  input: ParallelSealedInput<TSnapshot>;
  lane2Absence: Readonly<{ code: typeof LANE2_ABSENT_CODE; message: typeof LANE2_ABSENT_MESSAGE }> | null;
  authorization: Readonly<{ kind: 'single-lane' }> | null;
  cancellation: ParallelErrorContract | null;
  slots: Readonly<Record<ParallelLaneId, ParallelLaneSlot>>;
  records: readonly ParallelLaneRecord[];
  ignored: readonly ParallelErrorContract[];
  firstFailure: ParallelErrorContract | null;
  calls: ParallelCallCounts;
  challengeRounds: 1;
  agreement: 'none' | 'both-lanes-match';
  scientificValidation: ParallelScientificValidation;
  approval: ParallelApproval;
  mainVersionWritten: false;
}>;

export type ParallelStartMode = 'dual' | 'single-direct';

export type ParallelStartOptions = Readonly<{
  mode?: ParallelStartMode;
}>;

export type ParallelPorts<TSnapshot> = Readonly<{
  lane1: ParallelLanePort<TSnapshot>;
  lane2: ParallelLanePort<TSnapshot> | null;
}>;

export type ParallelSchedulerOptions = Readonly<{
  createRequestId?: () => string;
}>;

export type ParallelScheduler<TSnapshot> = Readonly<{
  start: (
    input: ParallelTaskInput<TSnapshot>,
    options?: ParallelStartOptions,
  ) => Promise<ParallelRunState<TSnapshot>>;
  authorizeSingleLane: (requestId: string) => Promise<ParallelRunState<TSnapshot>>;
  cancel: (request: ParallelCancelRequest) => ParallelRunState<TSnapshot>;
  receiveResult: (delivery: ParallelResultDelivery) => ParallelRunState<TSnapshot>;
  current: () => ParallelRunState<TSnapshot> | null;
  get: (requestId: string) => ParallelRunState<TSnapshot> | null;
}>;
