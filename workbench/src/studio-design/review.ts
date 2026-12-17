/**
 * Review sealed proposals before one of them enters the revision log.
 *
 * Manual, single-assistant, parallel, and synthesis sessions share compare,
 * reject, preview, and confirm. This module does not draw a UI or open a port.
 * Checkable diffs and reasons are exchanged only after both proposals are sealed.
 * Free text is stored. It is never executed, written to a file, or applied as a constraint.
 * Unverified numbers stay assumptions. scientificStatus stays unvalidated.
 * The same parameter with two values is a choice: this module does not average,
 * and the later proposal does not win.
 */

import {
  DESIGN_SCHEMA,
  SCIENTIFIC_STATUS,
  apply,
  citationState,
  headContentIdentity,
  headRevision,
  preview,
  undo,
} from './revision.ts';
import type {DesignDocument, DesignRevision, EditSource, LockAuth, ParameterEdit, Proposal} from './revision.ts';
import {PARALLEL_APPROVAL, PARALLEL_CONTRACT_ID, PARALLEL_SCIENTIFIC_VALIDATION} from './parallel-contract.ts';
import type {ParallelChange, ParallelLaneId, ParallelRunState} from './parallel-contract.ts';

export const REVIEW_SCHEMA = 'studio-design-review-1' as const;
export const REVIEW_SCIENTIFIC_STATUS = 'unvalidated' as const;
export const REVIEW_APPROVAL = 'not-approved' as const;
export const REVIEW_MODES = ['manual', 'single-assistant', 'parallel', 'synthesis'] as const;
export const REVIEW_VERDICTS = ['same', 'conflict', 'incomparable', 'evidence-gap', 'stale'] as const;
export const REVIEW_SOURCES = ['manual', 'single-assistant', 'lane-1', 'lane-2'] as const;

export type ReviewMode = (typeof REVIEW_MODES)[number];
export type ReviewVerdict = (typeof REVIEW_VERDICTS)[number];
export type ReviewSource = (typeof REVIEW_SOURCES)[number];
export type ReviewRole = 'shape' | 'other';

export type ReviewRejectCode =
  | 'unsealed'
  | 'forged-source'
  | 'stale-revision'
  | 'stale-evidence'
  | 'evidence-gap'
  | 'incomparable'
  | 'conflict-unresolved'
  | 'duplicate'
  | 'rejected'
  | 'preview-required'
  | 'preview-mismatch'
  | 'already-confirmed'
  | 'illegal-field'
  | 'incomplete'
  | 'not-finite';

export class ReviewInputError extends Error {
  readonly code: ReviewRejectCode;
  constructor(code: ReviewRejectCode, message: string) {
    super(message);
    this.name = 'ReviewInputError';
    this.code = code;
  }
}

export type ReviewChange = {
  readonly id: string;
  readonly featureId: string;
  readonly partId: string;
  readonly parameter: string;
  readonly value: number;
  readonly unit: string;
  readonly role: ReviewRole;
  readonly assurance: 'assumption';
};

export type ReviewEvidence = {
  readonly id: string;
  readonly ref: string;
  readonly contentIdentity: string;
  readonly featureId: string;
  readonly conditionId: string;
};

export type ReviewMissing = {readonly id: string; readonly item: string};

export type ReviewSuggestion = {
  readonly id: string;
  readonly text: string;
  readonly featureId: string;
  readonly conditionId: string;
};

export type ReviewProposal = {
  readonly id: string;
  readonly mode: ReviewMode;
  readonly source: ReviewSource;
  readonly requestId: string;
  readonly baselineRevisionId: string;
  readonly baselineContentIdentity: string;
  readonly designVersion: string;
  readonly featureId: string;
  readonly conditionId: string;
  readonly partId: string;
  readonly changes: readonly ReviewChange[];
  readonly evidence: readonly ReviewEvidence[];
  readonly missing: readonly ReviewMissing[];
  readonly suggestion: ReviewSuggestion;
  readonly summary: string;
  readonly sealed: boolean;
  readonly rejected: boolean;
  readonly rejectionReason: string | null;
  readonly fingerprint: string | null;
};

export type ReviewObjection = {
  readonly id: string;
  readonly fromProposalId: string;
  readonly text: string;
  readonly changeId: string | null;
};

/** Challenge-round numbers kept for the record. They are not edits and cannot win. */
export type ReviewNotedChange = {
  readonly laneId: ParallelLaneId;
  readonly parameter: string;
  readonly unit: string | null;
  readonly value: number | null;
  readonly assurance: 'assumption';
};

export type ReviewDiff = {
  readonly featureId: string;
  readonly conditionId: string;
  readonly parameter: string;
  readonly leftProposalId: string;
  readonly rightProposalId: string;
  readonly leftValue: number | null;
  readonly rightValue: number | null;
  readonly leftUnit: string | null;
  readonly rightUnit: string | null;
  readonly leftOrigin: 'proposal' | 'baseline' | 'absent';
  readonly rightOrigin: 'proposal' | 'baseline' | 'absent';
  readonly verdict: ReviewVerdict;
  readonly choiceRequired: boolean;
  readonly reason: string;
  readonly evidenceGap: boolean;
};

export type ReviewLockReport = {
  readonly verdict: 'clear' | 'conflict' | 'missing';
  readonly choiceRequired: boolean;
  readonly reason: 'lock-matches' | 'lock-conflict' | 'lock-missing';
};

export type ReviewComparison = {
  readonly verdict: ReviewVerdict;
  readonly featureId: string;
  readonly conditionId: string;
  readonly diffs: readonly ReviewDiff[];
  readonly choiceRequired: boolean;
  readonly duplicateSameValue: boolean;
  readonly averaged: false;
  readonly lastWriterWins: false;
  readonly resolution: 'unresolved';
  readonly scientificStatus: typeof REVIEW_SCIENTIFIC_STATUS;
  readonly lock: ReviewLockReport;
};

export type ReviewChallenge = {
  readonly requestId: string;
  readonly featureId: string;
  readonly conditionId: string;
  readonly leftId: string;
  readonly rightId: string;
  readonly objections: readonly ReviewObjection[];
  readonly reasons: readonly ReviewDiff[];
  readonly notedChanges: readonly ReviewNotedChange[];
  readonly exchangedAfterSeal: true;
};

export type ReviewLineageEntry = {
  readonly kind: 'open' | 'seal' | 'exchange' | 'reject' | 'preview' | 'confirm' | 'undo';
  readonly proposalIds: readonly string[];
  readonly baselineRevisionId: string;
  readonly revisionId: string | null;
  readonly note: string;
};

export type ReviewRejection = {readonly proposalId: string; readonly reason: string};

export type ReviewConfirmation = {
  readonly previewToken: string;
  readonly revisionId: string;
  readonly label: string;
  readonly parentRevisionId: string;
};

export type ReviewSession = {
  readonly schema: typeof REVIEW_SCHEMA;
  readonly mode: ReviewMode;
  readonly requestId: string;
  readonly featureId: string;
  readonly conditionId: string;
  readonly baselineRevisionId: string;
  readonly baselineContentIdentity: string;
  readonly designVersion: string;
  readonly proposals: readonly ReviewProposal[];
  readonly objections: readonly ReviewObjection[];
  readonly notedChanges: readonly ReviewNotedChange[];
  readonly rejections: readonly ReviewRejection[];
  readonly challenge: ReviewChallenge | null;
  readonly lineage: readonly ReviewLineageEntry[];
  readonly seals: Readonly<Record<string, string>>;
  readonly scientificStatus: typeof REVIEW_SCIENTIFIC_STATUS;
  readonly approval: typeof REVIEW_APPROVAL;
  readonly agreement: 'none' | 'both-lanes-match';
  readonly engineerChoice: 'pending' | 'confirmed' | 'undone';
  readonly confirmation: ReviewConfirmation | null;
  readonly g1Written: boolean;
};

export type ReviewChoice =
  | {
      readonly kind: 'synthesize';
      readonly shapeFromId: string;
      readonly otherFromId: string;
      readonly otherItemId: string;
      readonly label: string;
    }
  | {readonly kind: 'accept-same'; readonly proposalId: string; readonly label: string}
  | {readonly kind: 'accept-one'; readonly proposalId: string; readonly label: string};

export type ReviewPreview = {
  readonly token: string;
  readonly baseRevisionId: string;
  readonly contentIdentity: string;
  readonly label: string;
  readonly edits: readonly ParameterEdit[];
  readonly revision: DesignRevision;
  readonly choice: ReviewChoice;
  readonly scientificStatus: typeof REVIEW_SCIENTIFIC_STATUS;
  readonly challenge: ReviewChallenge | null;
};

export type ReviewReplay = {
  readonly accepted: false;
  readonly code: 'stale-revision' | 'duplicate' | 'forged-source' | 'rejected';
  readonly session: ReviewSession;
  readonly document: DesignDocument;
  readonly scientificStatus: typeof REVIEW_SCIENTIFIC_STATUS;
};

export type ReviewParallelBinding = {
  readonly featureId: string;
  readonly partId: string;
  readonly conditionId: string;
  readonly parts: readonly string[];
  readonly parameterRoles?: Readonly<Record<string, ReviewRole>>;
};

type OpenInput = {
  readonly requestId: string;
  readonly featureId: string;
  readonly conditionId: string;
  readonly designVersion: string;
};

type DraftedChoice = {
  readonly g1: Proposal;
  readonly edits: readonly ParameterEdit[];
  readonly revision: DesignRevision;
  readonly token: string;
  readonly label: string;
  readonly challenge: ReviewChallenge | null;
};

const ID_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;
const PARAM_TEXT = /^[A-Za-z][A-Za-z0-9]{0,31}$/;
const UNIT_TEXT = /^[A-Za-z][A-Za-z0-9/]{0,15}$/;
const HEX_64 = /^[0-9a-f]{64}$/;
const LABEL_TEXT = /^[A-Za-z][A-Za-z0-9]{0,15}$/;
const PROPOSAL_KEYS = [
  'id', 'mode', 'source', 'requestId', 'baselineRevisionId', 'baselineContentIdentity', 'designVersion',
  'featureId', 'conditionId', 'partId', 'changes', 'evidence', 'missing', 'suggestion', 'summary', 'provenance',
];
const CHANGE_KEYS = ['id', 'featureId', 'partId', 'parameter', 'value', 'unit', 'role', 'assurance'];
const EVIDENCE_KEYS = ['id', 'ref', 'contentIdentity', 'featureId', 'conditionId'];
const MISSING_KEYS = ['id', 'item'];
const SUGGESTION_KEYS = ['id', 'text', 'featureId', 'conditionId'];
const BLOCKED_KEYS = ['scientificStatus', 'approval', 'exec', 'command', 'script', 'writeFile', 'constraints', 'evaluated'];

function fail(code: ReviewRejectCode, message: string): never {
  throw new ReviewInputError(code, message);
}

function canonical(value: unknown): string {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return JSON.stringify(value);
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) fail('not-finite', '非有限数值不能进入评审。未改版本。');
    return JSON.stringify(value === 0 ? 0 : value);
  }
  if (Array.isArray(value)) return `[${value.map(item => canonical(item)).join(',')}]`;
  if (typeof value === 'object') {
    const record = value as Record<string, unknown>;
    const keys = Object.keys(record).sort();
    return `{${keys.map(key => `${JSON.stringify(key)}:${canonical(record[key])}`).join(',')}}`;
  }
  fail('incomplete', '评审记录含有不能编码的值。未改版本。');
}

function freezeDeep<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const child of Object.values(value)) freezeDeep(child);
  return Object.freeze(value);
}

function asRecord(value: unknown, message: string): Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) fail('incomplete', message);
  return value as Record<string, unknown>;
}

function assertExactKeys(record: Record<string, unknown>, keys: readonly string[], label: string): void {
  const present = Object.keys(record);
  for (const key of keys) {
    if (!Object.hasOwn(record, key)) fail('incomplete', `${label}缺少 ${key}。未改版本。`);
  }
  for (const key of present) {
    if (BLOCKED_KEYS.includes(key)) fail('illegal-field', `${label}含有不能执行或不能覆盖约束的字段 ${key}。未改版本。`);
    if (!keys.includes(key)) fail('illegal-field', `${label}含有非法字段 ${key}。未改版本。`);
  }
}

function text(value: unknown, pattern: RegExp, code: ReviewRejectCode, message: string): string {
  if (typeof value !== 'string' || !pattern.test(value)) fail(code, message);
  return value;
}

function prose(value: unknown, label: string, max: number, allowEmpty: boolean): string {
  if (typeof value !== 'string' || value.length > max || (!allowEmpty && value.trim().length === 0)) {
    fail('incomplete', `${label}缺失或过长。未改版本。`);
  }
  if ([...value].some(char => (char.codePointAt(0) ?? 0) < 0x20)) {
    fail('incomplete', `${label}含有控制字符。自由文本不会执行。未改版本。`);
  }
  return value;
}

function hex64(value: unknown, label: string): string {
  return text(value, HEX_64, 'incomplete', `${label}不是完整的版本或内容标识。未改版本。`);
}

function finite(value: unknown, label: string): number {
  if (typeof value !== 'number') fail('incomplete', `${label}必须是数值。未改版本。`);
  if (!Number.isFinite(value)) fail('not-finite', `${label}不是有限数值。未改版本。`);
  return value === 0 ? 0 : value;
}

function modeOf(value: unknown): ReviewMode {
  if (value !== 'manual' && value !== 'single-assistant' && value !== 'parallel' && value !== 'synthesis') {
    fail('illegal-field', '评审模式必须是手动、单助手、并行或合成。未改版本。');
  }
  return value;
}

function sourceOf(value: unknown): ReviewSource {
  if (value !== 'manual' && value !== 'single-assistant' && value !== 'lane-1' && value !== 'lane-2') {
    fail('forged-source', '提案来源必须是手动、单助手或已封存分路。未改版本。');
  }
  return value;
}

function sourceFits(mode: ReviewMode, source: ReviewSource): boolean {
  if (mode === 'manual') return source === 'manual';
  if (mode === 'single-assistant') return source === 'single-assistant';
  if (mode === 'parallel') return source === 'lane-1' || source === 'lane-2';
  return true;
}

function assertDocument(doc: DesignDocument): void {
  if (!doc || doc.schema !== DESIGN_SCHEMA || doc.scientificStatus !== SCIENTIFIC_STATUS) {
    fail('illegal-field', '科学状态只能是 unvalidated。未改版本。');
  }
  headRevision(doc);
}

function fingerprintOf(proposal: ReviewProposal): string {
  return canonical({
    baselineContentIdentity: proposal.baselineContentIdentity,
    baselineRevisionId: proposal.baselineRevisionId,
    changes: proposal.changes,
    conditionId: proposal.conditionId,
    designVersion: proposal.designVersion,
    evidence: proposal.evidence,
    featureId: proposal.featureId,
    id: proposal.id,
    missing: proposal.missing,
    partId: proposal.partId,
    requestId: proposal.requestId,
    source: proposal.source,
    suggestion: proposal.suggestion,
    summary: proposal.summary,
  });
}

function readChange(value: unknown, featureId: string, partId: string): ReviewChange {
  const record = asRecord(value, '参数变更不完整。未改版本。');
  for (const key of Object.keys(record)) {
    if (BLOCKED_KEYS.includes(key) || !CHANGE_KEYS.includes(key)) {
      fail('illegal-field', `参数变更含有不能执行的字段 ${key}。未改版本。`);
    }
  }
  for (const key of CHANGE_KEYS) {
    if (key !== 'assurance' && !Object.hasOwn(record, key)) fail('incomplete', `参数变更缺少 ${key}。未改版本。`);
  }
  if (Object.hasOwn(record, 'assurance') && record.assurance !== 'assumption') {
    fail('forged-source', '未经验证的数值只能保留为假设。未改版本。');
  }
  const role = record.role;
  if (role !== 'shape' && role !== 'other') fail('illegal-field', '参数角色必须是外形或其他。未改版本。');
  const changeFeature = text(record.featureId, ID_TEXT, 'incomplete', '参数变更的特征标识不完整。未改版本。');
  const changePart = text(record.partId, ID_TEXT, 'incomplete', '参数变更的部件标识不完整。未改版本。');
  if (changeFeature !== featureId || changePart !== partId) {
    fail('incomparable', '一份提案只能包含同一特征、同一部件的参数变更。未改版本。');
  }
  return {
    id: text(record.id, ID_TEXT, 'incomplete', '参数变更编号不完整。未改版本。'),
    featureId: changeFeature,
    partId: changePart,
    parameter: text(record.parameter, PARAM_TEXT, 'illegal-field', '参数名非法。未改版本。'),
    value: finite(record.value, '参数变更'),
    unit: text(record.unit, UNIT_TEXT, 'incomplete', '参数变更缺少单位。未改版本。'),
    role,
    assurance: 'assumption',
  };
}

function readEvidence(value: unknown): ReviewEvidence {
  const record = asRecord(value, '证据指向不完整。未改版本。');
  assertExactKeys(record, EVIDENCE_KEYS, '证据指向');
  return {
    id: text(record.id, ID_TEXT, 'incomplete', '证据编号不完整。未改版本。'),
    ref: prose(record.ref, '证据指向', 200, false),
    contentIdentity: hex64(record.contentIdentity, '证据所依据的几何'),
    featureId: text(record.featureId, ID_TEXT, 'incomplete', '证据的特征标识不完整。未改版本。'),
    conditionId: text(record.conditionId, ID_TEXT, 'incomplete', '证据的工况标识不完整。未改版本。'),
  };
}

function readMissing(value: unknown): ReviewMissing {
  const record = asRecord(value, '缺失项不完整。未改版本。');
  assertExactKeys(record, MISSING_KEYS, '缺失项');
  return {
    id: text(record.id, ID_TEXT, 'incomplete', '缺失项编号不完整。未改版本。'),
    item: prose(record.item, '缺失项', 500, false),
  };
}

function readSuggestion(value: unknown, featureId: string, conditionId: string): ReviewSuggestion {
  const record = asRecord(value, '可测试建议不完整。未改版本。');
  assertExactKeys(record, SUGGESTION_KEYS, '可测试建议');
  const suggestionFeature = text(record.featureId, ID_TEXT, 'incomplete', '建议的特征标识不完整。未改版本。');
  const suggestionCondition = text(record.conditionId, ID_TEXT, 'incomplete', '建议的工况标识不完整。未改版本。');
  if (suggestionFeature !== featureId || suggestionCondition !== conditionId) {
    fail('incomparable', '可测试建议必须指向提案的特征和工况。未改版本。');
  }
  return {
    id: text(record.id, ID_TEXT, 'incomplete', '建议编号不完整。未改版本。'),
    text: prose(record.text, '可测试建议', 500, false),
    featureId: suggestionFeature,
    conditionId: suggestionCondition,
  };
}

export function createReviewProposal(input: unknown): ReviewProposal {
  const record = asRecord(input, '提案不完整。未改版本。');
  assertExactKeys(record, PROPOSAL_KEYS, '提案');
  if (record.provenance !== 'assumed') fail('forged-source', '未经验证的数值只能保留为假设，不能伪造来源等级。未改版本。');
  const mode = modeOf(record.mode);
  const source = sourceOf(record.source);
  if (!sourceFits(mode, source)) fail('forged-source', '提案来源与评审模式不一致。未改版本。');
  const featureId = text(record.featureId, ID_TEXT, 'incomplete', '提案缺少特征。未改版本。');
  const conditionId = text(record.conditionId, ID_TEXT, 'incomplete', '提案缺少工况。未改版本。');
  const partId = text(record.partId, ID_TEXT, 'incomplete', '提案缺少部件。未改版本。');
  if (!Array.isArray(record.changes) || record.changes.length === 0) fail('incomplete', '提案至少要有一项参数变更。未改版本。');
  if (!Array.isArray(record.evidence)) fail('incomplete', '提案缺少证据指向。未改版本。');
  if (!Array.isArray(record.missing)) fail('incomplete', '提案缺少缺失项。未改版本。');
  const changes = record.changes.map(item => readChange(item, featureId, partId));
  const seen = new Set<string>();
  const changeIds = new Set<string>();
  for (const change of changes) {
    if (changeIds.has(change.id)) fail('illegal-field', `参数变更 ${change.id} 重复。未改版本。`);
    changeIds.add(change.id);
    const key = `${change.featureId}\0${change.parameter}`;
    if (seen.has(key)) fail('illegal-field', `参数 ${change.parameter} 在同一提案中重复。未改版本。`);
    seen.add(key);
  }
  return freezeDeep({
    id: text(record.id, ID_TEXT, 'incomplete', '提案编号不完整。未改版本。'),
    mode,
    source,
    requestId: text(record.requestId, ID_TEXT, 'incomplete', '提案缺少请求 ID。未改版本。'),
    baselineRevisionId: hex64(record.baselineRevisionId, '基线版本'),
    baselineContentIdentity: hex64(record.baselineContentIdentity, '基线几何'),
    designVersion: text(record.designVersion, ID_TEXT, 'incomplete', '提案缺少设计版本。未改版本。'),
    featureId,
    conditionId,
    partId,
    changes,
    evidence: record.evidence.map(readEvidence),
    missing: record.missing.map(readMissing),
    suggestion: readSuggestion(record.suggestion, featureId, conditionId),
    summary: prose(record.summary, '提案说明', 2000, true),
    sealed: false,
    rejected: false,
    rejectionReason: null,
    fingerprint: null,
  });
}

function assertCurrentBaseline(doc: DesignDocument, revisionId: string, contentIdentity: string): void {
  const head = headRevision(doc);
  if (head.revisionId !== revisionId || head.contentIdentity !== contentIdentity) {
    fail('stale-revision', '提案的基线版本或几何已过期。未改版本。');
  }
}

function assertBound(doc: DesignDocument, proposal: ReviewProposal, input: OpenInput): void {
  if (proposal.requestId !== input.requestId || proposal.designVersion !== input.designVersion) {
    fail('forged-source', '提案的请求 ID 或设计版本与评审不一致。未改版本。');
  }
  assertCurrentBaseline(doc, proposal.baselineRevisionId, proposal.baselineContentIdentity);
}

function openSession(args: {
  readonly mode: ReviewMode;
  readonly input: OpenInput;
  readonly doc: DesignDocument;
  readonly proposals: readonly ReviewProposal[];
  readonly objections?: readonly ReviewObjection[];
  readonly notedChanges?: readonly ReviewNotedChange[];
  readonly seals?: Readonly<Record<string, string>>;
  readonly agreement?: 'none' | 'both-lanes-match';
}): ReviewSession {
  assertDocument(args.doc);
  const head = headRevision(args.doc);
  const ids = new Set<string>();
  for (const proposal of args.proposals) {
    if (ids.has(proposal.id)) fail('illegal-field', `提案 ${proposal.id} 重复。未改版本。`);
    ids.add(proposal.id);
    assertBound(args.doc, proposal, args.input);
  }
  return freezeDeep({
    schema: REVIEW_SCHEMA,
    mode: args.mode,
    requestId: args.input.requestId,
    featureId: args.input.featureId,
    conditionId: args.input.conditionId,
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: args.input.designVersion,
    proposals: args.proposals,
    objections: args.objections ?? [],
    notedChanges: args.notedChanges ?? [],
    rejections: [],
    challenge: null,
    lineage: [{
      kind: 'open',
      proposalIds: args.proposals.map(item => item.id),
      baselineRevisionId: head.revisionId,
      revisionId: null,
      note: '打开评审。未改版本。',
    }],
    seals: args.seals ?? {},
    scientificStatus: REVIEW_SCIENTIFIC_STATUS,
    approval: REVIEW_APPROVAL,
    agreement: args.agreement ?? 'none',
    engineerChoice: 'pending',
    confirmation: null,
    g1Written: false,
  });
}

function readOpen(input: unknown): OpenInput & {readonly proposals?: unknown; readonly proposal?: unknown} {
  const record = asRecord(input, '评审输入不完整。未改版本。');
  return {
    requestId: text(record.requestId, ID_TEXT, 'incomplete', '评审缺少请求 ID。未改版本。'),
    featureId: text(record.featureId, ID_TEXT, 'incomplete', '评审缺少特征。未改版本。'),
    conditionId: text(record.conditionId, ID_TEXT, 'incomplete', '评审缺少工况。未改版本。'),
    designVersion: text(record.designVersion, ID_TEXT, 'incomplete', '评审缺少设计版本。未改版本。'),
    proposals: record.proposals,
    proposal: record.proposal,
  };
}

export function openManualReview(doc: DesignDocument, input: unknown): ReviewSession {
  const opened = readOpen(input);
  if (!Array.isArray(opened.proposals) || opened.proposals.length !== 2) {
    fail('incomplete', '手动评审需要两份提案。未改版本。');
  }
  const proposals = opened.proposals.map(item => {
    if (!isProposal(item)) fail('incomplete', '手动评审的提案无效。未改版本。');
    if (item.source !== 'manual') fail('forged-source', '手动评审不接受伪造的分路来源。未改版本。');
    return item;
  });
  const left = proposals[0];
  const right = proposals[1];
  if (!left || !right) fail('incomplete', '手动评审需要两份提案。未改版本。');
  return openSession({mode: 'manual', input: opened, doc, proposals: [left, right]});
}

export function openSingleAssistantReview(doc: DesignDocument, input: unknown): ReviewSession {
  const opened = readOpen(input);
  if (!isProposal(opened.proposal)) fail('incomplete', '单助手评审的提案无效。未改版本。');
  if (opened.proposal.source !== 'single-assistant') fail('forged-source', '单助手评审的来源不一致。未改版本。');
  return openSession({mode: 'single-assistant', input: opened, doc, proposals: [opened.proposal]});
}

export function openSynthesisReview(doc: DesignDocument, input: unknown): ReviewSession {
  const opened = readOpen(input);
  if (!Array.isArray(opened.proposals) || opened.proposals.length !== 2) {
    fail('incomplete', '合成评审需要两份已封存提案。未改版本。');
  }
  const proposals = opened.proposals.map(item => {
    if (!isProposal(item)) fail('incomplete', '合成评审的提案无效。未改版本。');
    if (!item.sealed || !item.fingerprint) fail('unsealed', '合成评审只能接收两边都已封存的提案。未交换差异。');
    return item;
  });
  const left = proposals[0];
  const right = proposals[1];
  if (!left || !right) fail('incomplete', '合成评审需要两份已封存提案。未改版本。');
  const seals: Record<string, string> = {};
  for (const proposal of [left, right]) {
    if (fingerprintOf(proposal) !== proposal.fingerprint) fail('forged-source', '封存指纹与提案内容不一致。未改版本。');
    seals[sealKey(proposal)] = proposal.fingerprint;
  }
  return openSession({mode: 'synthesis', input: opened, doc, proposals: [left, right], seals});
}

function isProposal(value: unknown): value is ReviewProposal {
  if (value === null || typeof value !== 'object') return false;
  const record = value as Record<string, unknown>;
  return !Object.hasOwn(record, 'schema') && typeof record.id === 'string' && Array.isArray(record.changes) && typeof record.source === 'string';
}

function sealKey(proposal: ReviewProposal): string {
  return proposal.source === 'lane-1' || proposal.source === 'lane-2' ? proposal.source : proposal.id;
}

export function sealProposal(session: ReviewSession, proposalId: string): ReviewSession {
  assertSession(session);
  const proposal = session.proposals.find(item => item.id === proposalId);
  if (!proposal) fail('incomplete', '没有这份提案可以封存。未改版本。');
  if (proposal.rejected) fail('rejected', '已拒绝的提案不能再封存。未改版本。');
  if (proposal.sealed) return session;
  const fingerprint = fingerprintOf(proposal);
  const sealed = freezeDeep({...proposal, sealed: true, fingerprint});
  return nextSession(session, {
    proposals: session.proposals.map(item => item.id === proposalId ? sealed : item),
    seals: {...session.seals, [sealKey(proposal)]: fingerprint},
  }, {kind: 'seal', note: `封存提案 ${proposalId}。未交换差异，未改版本。`});
}

export function admitProposal(session: ReviewSession, proposal: ReviewProposal): ReviewSession {
  assertSession(session);
  if (session.confirmation) fail('already-confirmed', '已经确认过一次。不能再追加提案。未改版本。');
  if (proposal.requestId !== session.requestId || proposal.designVersion !== session.designVersion) {
    fail('forged-source', '追加提案的请求或设计版本与封存记录不一致。未改版本。');
  }
  if (!sourceFits(session.mode === 'synthesis' ? proposal.mode : session.mode, proposal.source) && session.mode !== 'synthesis') {
    fail('forged-source', '追加提案的来源与评审模式不一致。未改版本。');
  }
  if (session.proposals.some(item => item.id === proposal.id)) fail('duplicate', '同一提案重复提交。未改版本。');
  if (session.proposals.some(item => sameChangeSet(item, proposal))) {
    fail('duplicate', '相同数值的提案重复提交。不会再次写入，也不会平均。未改版本。');
  }
  if (proposal.source === 'lane-1' || proposal.source === 'lane-2') {
    const expected = session.seals[proposal.source];
    if (!expected || fingerprintOf(proposal) !== expected) {
      fail('forged-source', '分路提案与已封存记录不一致。未改版本。');
    }
  }
  fail('duplicate', '已封存的评审不接受追加或重复提案。不会再次写入，也不会平均。未改版本。');
}

function sameChangeSet(left: ReviewProposal, right: ReviewProposal): boolean {
  return left.featureId === right.featureId
    && left.conditionId === right.conditionId
    && canonical(left.changes) === canonical(right.changes);
}

function assertSession(session: ReviewSession): void {
  if (!session || session.schema !== REVIEW_SCHEMA || session.scientificStatus !== REVIEW_SCIENTIFIC_STATUS || session.approval !== REVIEW_APPROVAL) {
    fail('illegal-field', '评审的科学状态只能是 unvalidated。未改版本。');
  }
}

function nextSession(session: ReviewSession, patch: Partial<ReviewSession>, lineage: {kind: ReviewLineageEntry['kind']; note: string; revisionId?: string | null}): ReviewSession {
  const proposals = patch.proposals ?? session.proposals;
  return freezeDeep({
    ...session,
    ...patch,
    scientificStatus: REVIEW_SCIENTIFIC_STATUS,
    approval: REVIEW_APPROVAL,
    lineage: [...session.lineage, {
      kind: lineage.kind,
      proposalIds: proposals.map(item => item.id),
      baselineRevisionId: session.baselineRevisionId,
      revisionId: lineage.revisionId ?? null,
      note: lineage.note,
    }],
  });
}

function requirePair(session: ReviewSession): readonly [ReviewProposal, ReviewProposal] {
  const left = session.proposals[0];
  const right = session.proposals[1];
  if (session.proposals.length !== 2 || !left || !right || !left.sealed || !right.sealed) {
    fail('unsealed', '两边封存后才能交换差异与理由。未交换。');
  }
  return [left, right];
}

function storedParameter(doc: DesignDocument, featureId: string, parameter: string): {readonly value: number; readonly unit: string} | null {
  const feature = headRevision(doc).features.find(item => item.featureId === featureId);
  if (!feature) return null;
  return feature.parameters[parameter] ?? null;
}

function evidenceState(proposal: ReviewProposal, doc: DesignDocument): 'ok' | 'stale' | 'gap' {
  const headIdentity = headContentIdentity(doc);
  if (proposal.evidence.length === 0) return 'gap';
  let ok = false;
  let stale = false;
  for (const item of proposal.evidence) {
    if (item.featureId !== proposal.featureId || item.conditionId !== proposal.conditionId) continue;
    if (item.ref.startsWith('citation:')) {
      const resultId = item.ref.slice('citation:'.length);
      if (!ID_TEXT.test(resultId)) {
        stale = true;
        continue;
      }
      const cited = citationState(doc, resultId);
      if (cited === 'stale') stale = true;
      else if (cited === 'current' && item.contentIdentity === headIdentity) ok = true;
      else if (cited === 'missing') ok = false;
      else stale = true;
      continue;
    }
    if (item.contentIdentity !== headIdentity || item.contentIdentity !== proposal.baselineContentIdentity) stale = true;
    else ok = true;
  }
  if (stale) return 'stale';
  if (!ok) return 'gap';
  return 'ok';
}

function lockReport(doc: DesignDocument, auth: LockAuth | null): ReviewLockReport {
  if (!doc.lock) return {verdict: 'missing', choiceRequired: true, reason: 'lock-missing'};
  if (!auth || doc.lock.holderId !== auth.holderId || doc.lock.token !== auth.lockToken) {
    return {verdict: 'conflict', choiceRequired: true, reason: 'lock-conflict'};
  }
  return {verdict: 'clear', choiceRequired: false, reason: 'lock-matches'};
}

export function compareProposals(session: ReviewSession, doc: DesignDocument, auth: LockAuth | null = null): ReviewComparison {
  assertSession(session);
  assertDocument(doc);
  const [left, right] = requirePair(session);
  const lock = lockReport(doc, auth);
  const comparable = left.featureId === right.featureId
    && left.conditionId === right.conditionId
    && left.featureId === session.featureId
    && left.conditionId === session.conditionId;
  if (!comparable) {
    return comparison('incomparable', session, [{
      featureId: session.featureId,
      conditionId: session.conditionId,
      parameter: 'feature',
      leftProposalId: left.id,
      rightProposalId: right.id,
      leftValue: null,
      rightValue: null,
      leftUnit: null,
      rightUnit: null,
      leftOrigin: 'absent',
      rightOrigin: 'absent',
      verdict: 'incomparable',
      choiceRequired: true,
      reason: 'feature-or-condition-differs',
      evidenceGap: false,
    }], lock, false);
  }
  const head = headRevision(doc);
  const geometryStale = left.baselineRevisionId !== head.revisionId
    || right.baselineRevisionId !== head.revisionId
    || left.baselineContentIdentity !== head.contentIdentity
    || right.baselineContentIdentity !== head.contentIdentity;
  const leftEvidence = evidenceState(left, doc);
  const rightEvidence = evidenceState(right, doc);
  const parameters = [...new Set([...left.changes.map(item => item.parameter), ...right.changes.map(item => item.parameter)])].sort();
  const diffs: ReviewDiff[] = [];
  for (const parameter of parameters) {
    const leftChange = left.changes.find(item => item.parameter === parameter) ?? null;
    const rightChange = right.changes.find(item => item.parameter === parameter) ?? null;
    const baseline = storedParameter(doc, left.featureId, parameter);
    if (!baseline || !parameter) {
      diffs.push(diff(left, right, parameter, null, null, 'absent', 'absent', 'incomparable', true, 'feature-or-condition-differs', false));
      continue;
    }
    const leftOrigin = leftChange ? 'proposal' : 'baseline';
    const rightOrigin = rightChange ? 'proposal' : 'baseline';
    const leftValue = leftChange ? leftChange.value : baseline.value;
    const rightValue = rightChange ? rightChange.value : baseline.value;
    const leftUnit = leftChange ? leftChange.unit : baseline.unit;
    const rightUnit = rightChange ? rightChange.unit : baseline.unit;
    const evidenceGap = (leftChange !== null && leftEvidence === 'gap') || (rightChange !== null && rightEvidence === 'gap');
    if (geometryStale || (leftChange && leftEvidence === 'stale') || (rightChange && rightEvidence === 'stale')) {
      diffs.push(diff(left, right, parameter, leftValue, rightValue, leftOrigin, rightOrigin, 'stale', true, geometryStale ? 'geometry-invalidated' : 'stale-evidence', evidenceGap, leftUnit, rightUnit));
      continue;
    }
    const unitMismatch = (leftChange !== null && leftChange.unit !== baseline.unit)
      || (rightChange !== null && rightChange.unit !== baseline.unit)
      || leftUnit !== rightUnit;
    if (unitMismatch) {
      diffs.push(diff(left, right, parameter, leftValue, rightValue, leftOrigin, rightOrigin, 'conflict', true, 'units-differ', evidenceGap, leftUnit, rightUnit));
      continue;
    }
    if (leftValue !== rightValue) {
      diffs.push(diff(left, right, parameter, leftValue, rightValue, leftOrigin, rightOrigin, 'conflict', true, 'values-differ', evidenceGap, leftUnit, rightUnit));
      continue;
    }
    if (evidenceGap) {
      diffs.push(diff(left, right, parameter, leftValue, rightValue, leftOrigin, rightOrigin, 'evidence-gap', true, 'evidence-missing', true, leftUnit, rightUnit));
      continue;
    }
    diffs.push(diff(left, right, parameter, leftValue, rightValue, leftOrigin, rightOrigin, 'same', false, 'duplicate-same-value', false, leftUnit, rightUnit));
  }
  const verdict = overall(diffs);
  const duplicateSameValue = verdict === 'same' && diffs.some(item => item.reason === 'duplicate-same-value' && item.leftOrigin === 'proposal' && item.rightOrigin === 'proposal');
  return comparison(verdict, session, diffs, lock, duplicateSameValue);
}

function diff(
  left: ReviewProposal,
  right: ReviewProposal,
  parameter: string,
  leftValue: number | null,
  rightValue: number | null,
  leftOrigin: ReviewDiff['leftOrigin'],
  rightOrigin: ReviewDiff['rightOrigin'],
  verdict: ReviewVerdict,
  choiceRequired: boolean,
  reason: string,
  evidenceGap: boolean,
  leftUnit: string | null = null,
  rightUnit: string | null = null,
): ReviewDiff {
  return {
    featureId: left.featureId,
    conditionId: left.conditionId,
    parameter,
    leftProposalId: left.id,
    rightProposalId: right.id,
    leftValue,
    rightValue,
    leftUnit,
    rightUnit,
    leftOrigin,
    rightOrigin,
    verdict,
    choiceRequired,
    reason,
    evidenceGap,
  };
}

function overall(diffs: readonly ReviewDiff[]): ReviewVerdict {
  if (diffs.some(item => item.verdict === 'incomparable')) return 'incomparable';
  if (diffs.some(item => item.verdict === 'stale')) return 'stale';
  if (diffs.some(item => item.verdict === 'conflict')) return 'conflict';
  if (diffs.some(item => item.verdict === 'evidence-gap')) return 'evidence-gap';
  return 'same';
}

function comparison(verdict: ReviewVerdict, session: ReviewSession, diffs: readonly ReviewDiff[], lock: ReviewLockReport, duplicateSameValue: boolean): ReviewComparison {
  const choiceRequired = verdict !== 'same' || lock.choiceRequired;
  return freezeDeep({
    verdict,
    featureId: session.featureId,
    conditionId: session.conditionId,
    diffs,
    choiceRequired,
    duplicateSameValue,
    averaged: false,
    lastWriterWins: false,
    resolution: 'unresolved',
    scientificStatus: REVIEW_SCIENTIFIC_STATUS,
    lock,
  });
}

export function exchange(session: ReviewSession, doc: DesignDocument, auth: LockAuth | null = null): {readonly session: ReviewSession; readonly comparison: ReviewComparison} {
  const comparison = compareProposals(session, doc, auth);
  const [left, right] = requirePair(session);
  const challenge: ReviewChallenge = {
    requestId: session.requestId,
    featureId: session.featureId,
    conditionId: session.conditionId,
    leftId: left.id,
    rightId: right.id,
    objections: session.objections,
    reasons: comparison.diffs,
    notedChanges: session.notedChanges,
    exchangedAfterSeal: true,
  };
  return {
    comparison,
    session: nextSession(session, {challenge}, {kind: 'exchange', note: '两边已封存，交换可核查的差异与理由。自由文本不执行。未改版本。'}),
  };
}

export function rejectProposal(session: ReviewSession, proposalId: string, reason: string): ReviewSession {
  assertSession(session);
  const proposal = session.proposals.find(item => item.id === proposalId);
  if (!proposal) fail('incomplete', '没有这份提案可以拒绝。未改版本。');
  if (proposal.rejected) fail('duplicate', '这份提案已经拒绝。未改版本。');
  const stored = prose(reason, '拒绝理由', 500, false);
  const rejected = freezeDeep({...proposal, rejected: true, rejectionReason: stored});
  return nextSession(session, {
    proposals: session.proposals.map(item => item.id === proposalId ? rejected : item),
    rejections: [...session.rejections, {proposalId, reason: stored}],
  }, {kind: 'reject', note: `拒绝提案 ${proposalId}。理由只保留为记录，不执行。未改版本。`});
}

function mustProposal(session: ReviewSession, id: string): ReviewProposal {
  const proposal = session.proposals.find(item => item.id === id);
  if (!proposal) fail('incomplete', '选择指向了不存在的提案。未改版本。');
  if (!proposal.sealed) fail('unsealed', '未封存的提案不能进入版本。未改版本。');
  if (proposal.rejected) fail('rejected', '已拒绝的提案不能进入版本。未改版本。');
  return proposal;
}

function assertFresh(proposal: ReviewProposal, doc: DesignDocument): void {
  const head = headRevision(doc);
  if (proposal.baselineRevisionId !== head.revisionId || proposal.baselineContentIdentity !== head.contentIdentity) {
    fail('stale-revision', '提案基于已过期的版本或几何。过期提案不会覆盖后来的修改。未改版本。');
  }
  if (evidenceState(proposal, doc) === 'stale') {
    fail('stale-evidence', '证据相对当前几何已失效。需要明确选择，不能自动采用。未改版本。');
  }
}

function assertEvidenced(proposal: ReviewProposal, doc: DesignDocument): void {
  const state = evidenceState(proposal, doc);
  if (state === 'stale') fail('stale-evidence', '证据已失效。未改版本。');
  if (state === 'gap') fail('evidence-gap', '缺少可核查的证据指向。未改版本。');
}

function toEdit(change: ReviewChange): ParameterEdit {
  return {featureId: change.featureId, parameter: change.parameter, value: change.value, unit: change.unit};
}

function sortEdits(edits: readonly ParameterEdit[]): ParameterEdit[] {
  return [...edits].sort((left, right) => {
    if (left.featureId !== right.featureId) return left.featureId < right.featureId ? -1 : 1;
    if (left.parameter !== right.parameter) return left.parameter < right.parameter ? -1 : 1;
    return 0;
  });
}

function verdictCode(verdict: ReviewVerdict): ReviewRejectCode {
  if (verdict === 'stale') return 'stale-evidence';
  if (verdict === 'evidence-gap') return 'evidence-gap';
  if (verdict === 'incomparable') return 'incomparable';
  return 'conflict-unresolved';
}

function selectEdits(session: ReviewSession, doc: DesignDocument, choice: ReviewChoice, auth: LockAuth): ParameterEdit[] {
  if (choice.kind === 'accept-one') {
    if (session.mode !== 'single-assistant' || session.proposals.length !== 1) {
      fail('conflict-unresolved', '并列提案不能整份采用后到的一侧。请拒绝，或明确挑选外形参数和另一项。未改版本。');
    }
    const proposal = mustProposal(session, choice.proposalId);
    assertFresh(proposal, doc);
    assertEvidenced(proposal, doc);
    return sortEdits(proposal.changes.map(toEdit));
  }
  const compared = compareProposals(session, doc, auth);
  if (choice.kind === 'accept-same') {
    if (compared.verdict !== 'same') fail(verdictCode(compared.verdict), '只有两边相同的数值才能按一次确认写入。未平均，未改版本。');
    const proposal = mustProposal(session, choice.proposalId);
    assertFresh(proposal, doc);
    assertEvidenced(proposal, doc);
    return sortEdits(proposal.changes.map(toEdit));
  }
  if (compared.verdict === 'incomparable') fail('incomparable', '特征和工况不同，不能合成。未改版本。');
  if (compared.verdict === 'stale') fail('stale-evidence', '几何依赖已失效或证据过期，不能合成。未改版本。');
  const shape = mustProposal(session, choice.shapeFromId);
  const other = mustProposal(session, choice.otherFromId);
  if (shape.id === other.id) fail('illegal-field', '合成需要两份不同的提案。未改版本。');
  const shapeChanges = shape.changes.filter(item => item.role === 'shape');
  if (shapeChanges.length === 0) fail('incomplete', 'A 没有可挑选的外形参数。未改版本。');
  const extra = other.changes.find(item => item.id === choice.otherItemId);
  if (!extra) fail('incomplete', 'B 没有这项可供挑选。未改版本。');
  if (shapeChanges.some(item => item.featureId === extra.featureId && item.parameter === extra.parameter)) {
    fail('conflict-unresolved', '同一参数的不同取值必须显式二选一，不能平均，也不能让后到的提案生效。未改版本。');
  }
  assertFresh(shape, doc);
  assertFresh(other, doc);
  assertEvidenced(shape, doc);
  assertEvidenced(other, doc);
  return sortEdits([...shapeChanges, extra].map(toEdit));
}

function choiceNote(choice: ReviewChoice): string {
  if (choice.kind === 'synthesize') {
    return `评审确认 ${choice.label}：外形参数来自 ${choice.shapeFromId}，另一项 ${choice.otherItemId} 来自 ${choice.otherFromId}。未平均。数值保持假设。`;
  }
  if (choice.kind === 'accept-same') {
    return `评审确认 ${choice.label}：采用 ${choice.proposalId} 的相同数值一次。未重复写入，未平均。数值保持假设。`;
  }
  return `评审确认 ${choice.label}：采用 ${choice.proposalId}。数值保持假设。`;
}

function draftChoice(session: ReviewSession, doc: DesignDocument, choice: ReviewChoice, auth: LockAuth): DraftedChoice {
  assertSession(session);
  assertDocument(doc);
  if (session.confirmation) fail('already-confirmed', '一次预览只能确认一次。未再次改版本。');
  if (!LABEL_TEXT.test(choice.label) || choice.label === 'baseline') fail('illegal-field', '新版本标签必须是字母开头的短名称。未改版本。');
  if (session.proposals.length === 2 && session.challenge === null) {
    fail('unsealed', '先交换两边封存后的差异，再预览。未改版本。');
  }
  const edits = selectEdits(session, doc, choice, auth);
  if (edits.length === 0) fail('incomplete', '没有可写入的参数。未改版本。');
  const seen = new Set<string>();
  for (const edit of edits) {
    const key = `${edit.featureId}\0${edit.parameter}`;
    if (seen.has(key)) fail('conflict-unresolved', '同一参数被选择了两次。未平均，未改版本。');
    seen.add(key);
  }
  const head = headRevision(doc);
  if (head.revisionId !== session.baselineRevisionId || head.contentIdentity !== session.baselineContentIdentity) {
    fail('stale-revision', '当前版本已经变了。旧提案不能覆盖它。未改版本。');
  }
  const origin: EditSource['origin'] = choice.kind === 'accept-one' && session.mode === 'single-assistant' ? 'agent' : 'manual';
  const source: EditSource = {origin, provenance: 'assumed', actorId: auth.holderId, note: choiceNote(choice)};
  const g1: Proposal = {
    baseRevisionId: head.revisionId,
    holderId: auth.holderId,
    lockToken: auth.lockToken,
    label: choice.label,
    source,
    edits,
  };
  const revision = preview(doc, g1);
  const token = canonical({
    baseRevisionId: g1.baseRevisionId,
    choice,
    contentIdentity: head.contentIdentity,
    edits,
    label: choice.label,
  });
  return {g1, edits, revision, token, label: choice.label, challenge: session.challenge};
}

export function previewChoice(session: ReviewSession, doc: DesignDocument, choice: ReviewChoice, auth: LockAuth): {readonly session: ReviewSession; readonly preview: ReviewPreview} {
  const drafted = draftChoice(session, doc, choice, auth);
  const previewResult: ReviewPreview = {
    token: drafted.token,
    baseRevisionId: drafted.g1.baseRevisionId,
    contentIdentity: headContentIdentity(doc),
    label: drafted.label,
    edits: drafted.edits,
    revision: drafted.revision,
    choice,
    scientificStatus: REVIEW_SCIENTIFIC_STATUS,
    challenge: drafted.challenge,
  };
  return {
    preview: freezeDeep(previewResult),
    session: nextSession(session, {}, {kind: 'preview', note: `预览 ${choice.label}。尚未确认，未改版本。`}),
  };
}

export function confirmChoice(session: ReviewSession, doc: DesignDocument, previewed: ReviewPreview, auth: LockAuth): {readonly session: ReviewSession; readonly document: DesignDocument} {
  if (!session.lineage.some(entry => entry.kind === 'preview')) {
    fail('preview-required', '必须先预览，再由用户确认一次。未改版本。');
  }
  const drafted = draftChoice(session, doc, previewed.choice, auth);
  if (drafted.token !== previewed.token || drafted.revision.revisionId !== previewed.revision.revisionId) {
    fail('preview-mismatch', '确认与预览不一致。A、B 和当前版本都不变。');
  }
  const document = apply(doc, drafted.g1);
  if (document.scientificStatus !== SCIENTIFIC_STATUS) fail('illegal-field', '科学状态只能是 unvalidated。');
  const confirmed = nextSession(session, {
    confirmation: {
      previewToken: drafted.token,
      revisionId: drafted.revision.revisionId,
      label: drafted.label,
      parentRevisionId: drafted.g1.baseRevisionId,
    },
    engineerChoice: 'confirmed',
    g1Written: true,
  }, {kind: 'confirm', note: '用户确认一次。数值仍是假设，科学状态保持 unvalidated。', revisionId: drafted.revision.revisionId});
  return {session: confirmed, document};
}

export function undoConfirmation(session: ReviewSession, doc: DesignDocument, auth: LockAuth): {readonly session: ReviewSession; readonly document: DesignDocument} {
  assertSession(session);
  assertDocument(doc);
  if (!session.confirmation) fail('incomplete', '没有已确认的评审可以撤销。未改版本。');
  if (headRevision(doc).revisionId !== session.confirmation.revisionId) {
    fail('stale-revision', '当前版本不是这次确认写入的版本。未改版本。');
  }
  const document = undo(doc, auth);
  if (document.scientificStatus !== SCIENTIFIC_STATUS) fail('illegal-field', '科学状态只能是 unvalidated。');
  const parent = session.confirmation.parentRevisionId;
  return {
    document,
    session: nextSession(session, {confirmation: null, engineerChoice: 'undone', g1Written: false}, {
      kind: 'undo',
      note: '确认后撤销。质疑记录和血缘仍保留。科学状态保持 unvalidated。',
      revisionId: parent,
    }),
  };
}

export function replayProposal(session: ReviewSession, doc: DesignDocument, proposal: ReviewProposal): ReviewReplay {
  assertSession(session);
  assertDocument(doc);
  const refused = (code: ReviewReplay['code']): ReviewReplay => freezeDeep({
    accepted: false,
    code,
    session,
    document: doc,
    scientificStatus: REVIEW_SCIENTIFIC_STATUS,
  });
  if (proposal.rejected) return refused('rejected');
  if (proposal.requestId !== session.requestId || proposal.designVersion !== session.designVersion) return refused('forged-source');
  if ((proposal.source === 'lane-1' || proposal.source === 'lane-2') && session.seals[proposal.source] && fingerprintOf(proposal) !== session.seals[proposal.source]) {
    return refused('forged-source');
  }
  const head = headRevision(doc);
  if (proposal.baselineRevisionId !== head.revisionId || proposal.baselineContentIdentity !== head.contentIdentity) {
    return refused('stale-revision');
  }
  if (session.proposals.some(item => sameChangeSet(item, proposal) || item.id === proposal.id)) return refused('duplicate');
  return refused('duplicate');
}

function assertSealedRun(state: ParallelRunState<unknown>): void {
  if (!state || state.contractId !== PARALLEL_CONTRACT_ID) fail('illegal-field', '这不是双路调度的封存结果。未改版本。');
  if (state.scientificValidation !== PARALLEL_SCIENTIFIC_VALIDATION || state.approval !== PARALLEL_APPROVAL) {
    fail('forged-source', '分路一致或完成不能改变科学状态。未改版本。');
  }
  if (state.mainVersionWritten !== false) fail('illegal-field', '调度结果不能写主版本。未改版本。');
  if (state.engagement !== 'dual' || state.status !== 'complete' || state.phase !== 'terminal') {
    fail('unsealed', '两边封存后才能交换差异与理由。未交换。');
  }
  if (!Array.isArray(state.records) || state.records.length < 2) fail('unsealed', '两边封存后才能交换差异与理由。未交换。');
}

function laneOriginal(state: ParallelRunState<unknown>, laneId: ParallelLaneId) {
  const record = state.records.find(item => item.laneId === laneId);
  if (!record || record.original === null) fail('unsealed', '两边封存后才能交换差异与理由。未交换。');
  return record;
}

function laneChange(change: ParallelChange, binding: ReviewParallelBinding, featureId: string): ReviewChange {
  if (!binding.parts.includes(change.part)) fail('incomparable', '封存变更的部件不在本次评审的特征中。未改版本。');
  if (change.op !== 'set' || typeof change.value !== 'number' || !Number.isFinite(change.value)) {
    fail('illegal-field', '封存变更必须是有限数值的设置。自由文本和删除不能执行。未改版本。');
  }
  if (change.assurance !== 'assumption') fail('forged-source', '分路数值不能提升为已验证。未改版本。');
  const role = binding.parameterRoles?.[change.parameter] ?? 'shape';
  if (role !== 'shape' && role !== 'other') fail('illegal-field', '参数角色必须是外形或其他。未改版本。');
  return {
    id: text(change.id, ID_TEXT, 'illegal-field', '封存变更编号非法。未改版本。'),
    featureId,
    partId: binding.partId,
    parameter: text(change.parameter, PARAM_TEXT, 'illegal-field', '封存变更的参数名非法。未改版本。'),
    value: change.value === 0 ? 0 : change.value,
    unit: text(change.unit, UNIT_TEXT, 'incomplete', '封存变更缺少单位。未改版本。'),
    role,
    assurance: 'assumption',
  };
}

export function openParallelReview<TSnapshot>(doc: DesignDocument, state: ParallelRunState<TSnapshot>, binding: ReviewParallelBinding): ReviewSession {
  assertDocument(doc);
  assertSealedRun(state);
  text(binding.featureId, ID_TEXT, 'incomplete', '评审绑定缺少特征。未改版本。');
  text(binding.partId, ID_TEXT, 'incomplete', '评审绑定缺少部件。未改版本。');
  text(binding.conditionId, ID_TEXT, 'incomplete', '评审绑定缺少工况。未改版本。');
  if (!Array.isArray(binding.parts) || binding.parts.length === 0) fail('incomplete', '评审绑定缺少部件对照。未改版本。');
  const head = headRevision(doc);
  const objections: ReviewObjection[] = [];
  const notedChanges: ReviewNotedChange[] = [];
  const proposals: ReviewProposal[] = [];
  const seals: Record<string, string> = {};
  for (const laneId of ['lane-1', 'lane-2'] as const) {
    const record = laneOriginal(state, laneId);
    const candidate = record.original;
    if (!candidate || candidate.requestId !== state.requestId || candidate.designVersion !== state.designVersion || candidate.laneId !== laneId) {
      fail('forged-source', '封存候选与调度请求不一致。未改版本。');
    }
    const suggestionSource = candidate.suggestedTests[0];
    if (!suggestionSource) fail('incomplete', '封存提案缺少可测试建议。未改版本。');
    const proposalId = laneId === 'lane-1' ? 'A' : 'B';
    const built = createReviewProposal({
      id: proposalId,
      mode: 'parallel',
      source: laneId,
      requestId: state.requestId,
      baselineRevisionId: head.revisionId,
      baselineContentIdentity: head.contentIdentity,
      designVersion: state.designVersion,
      featureId: binding.featureId,
      conditionId: binding.conditionId,
      partId: binding.partId,
      changes: candidate.changes.map(item => laneChange(item, binding, binding.featureId)),
      evidence: candidate.evidenceRefs.map(item => ({
        id: item.id,
        ref: item.ref,
        contentIdentity: head.contentIdentity,
        featureId: binding.featureId,
        conditionId: binding.conditionId,
      })),
      missing: candidate.missing.map(item => ({id: item.id, item: item.item})),
      suggestion: {
        id: suggestionSource.id,
        text: suggestionSource.text,
        featureId: binding.featureId,
        conditionId: binding.conditionId,
      },
      summary: candidate.summary,
      provenance: 'assumed',
    });
    const sealed = freezeDeep({...built, sealed: true, fingerprint: fingerprintOf(built)});
    seals[laneId] = sealed.fingerprint ?? fingerprintOf(built);
    proposals.push(sealed);
    const revision = record.revision;
    if (revision) {
      for (const objection of revision.objections) {
        objections.push({id: objection.id, fromProposalId: proposalId, text: objection.text, changeId: objection.changeId});
      }
      for (const change of revision.changes) {
        notedChanges.push({
          laneId,
          parameter: change.parameter,
          unit: change.unit,
          value: typeof change.value === 'number' && Number.isFinite(change.value) ? change.value : null,
          assurance: 'assumption',
        });
      }
    }
  }
  const left = proposals[0];
  const right = proposals[1];
  if (!left || !right) fail('unsealed', '两边封存后才能交换差异与理由。未交换。');
  const agreement = state.agreement === 'both-lanes-match' ? 'both-lanes-match' : 'none';
  return openSession({
    mode: 'parallel',
    input: {requestId: state.requestId, featureId: binding.featureId, conditionId: binding.conditionId, designVersion: state.designVersion},
    doc,
    proposals: [left, right],
    objections,
    notedChanges,
    seals,
    agreement,
  });
}
