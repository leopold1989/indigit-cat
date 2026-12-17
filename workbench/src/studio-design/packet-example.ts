/**
 * Minimal reproducible review delivery for the next issue.
 *
 * Call `prototypeReviewDelivery()`.
 * Recheck the bytes locally, then print one page:
 * `recheckReviewPacket(delivery.bytes)` and `printReviewPacket(delivery.bytes)`.
 * Preflight with the working document does not overwrite it.
 * scientificStatus stays unvalidated. These numbers are assumed editor inputs.
 */

import {checkFields, screenRevision} from './checks.ts';
import type {ChecksReport, ScreenInput} from './checks.ts';
import {encodeReviewPacket, exportReviewPacket, printReviewPacket} from './packet.ts';
import type {ReviewPacket} from './packet.ts';
import {
  confirmChoice,
  createReviewProposal,
  exchange,
  openManualReview,
  previewChoice,
  sealProposal,
} from './review.ts';
import type {ReviewSession} from './review.ts';
import {acquireLock, createBaseline, headRevision} from './revision.ts';
import type {DesignDocument, DesignRevision} from './revision.ts';
import {REAR_LIP_DEFINITION} from './revision-lip.ts';

const FEATURE = 'rear-lip-1';
const PART = 'rear-deck';
const CONDITION = 'cruise';
const REQUEST = 'req-packet-1';
const DESIGN = 'dv-packet-1';
const AUTH = {holderId: 'designer', lockToken: 'edit-lock'};

export const SAMPLE_SENSITIVE = {
  privatePath: '/data1/studio/G10-evidence/do-not-copy.stl',
  keyName: 'apiKey',
  keyValue: 'sk-packet-test-key-should-not-appear',
  externalUrl: 'https://example.invalid/not-opened.bin',
  modelInput: 'MODEL_INPUT_NOT_ALLOWED_9f3a',
  unlicensedGeometryId: 'mesh-unlicensed-1',
  unlicensedContentIdentity: 'cd'.repeat(32),
  licensedGeometryId: 'mesh-licensed-1',
  licensedContentIdentity: 'ab'.repeat(32),
  geometryByteSentinel: 'GEOMETRY_BYTES_SHOULD_NOT_APPEAR',
} as const;

export type ReviewDelivery = {
  readonly document: DesignDocument;
  readonly review: ReviewSession;
  readonly checks: ChecksReport;
  readonly packet: ReviewPacket;
  readonly bytes: Uint8Array;
  readonly page: string;
};

function baselineDocument(): DesignDocument {
  return acquireLock(createBaseline({
    originalId: 'original-sculpted-fastback-display-v1',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: FEATURE,
      partId: PART,
      definitionId: 'rear-lip',
      parameters: {
        heightM: {value: 0.02, unit: 'm'},
        spanM: {value: 1.1, unit: 'm'},
        angleRad: {value: Math.PI / 18, unit: 'rad'},
        filletM: {value: 0.002, unit: 'm'},
      },
    }],
    source: {
      origin: 'baseline',
      provenance: 'assumed',
      actorId: 'designer',
      note: '初版尾唇，参数为 assumed 编辑初值，不是测量。',
    },
  }), AUTH.holderId, AUTH.lockToken);
}

function proposalInput(doc: DesignDocument, summary: string, id: string, changes: readonly Record<string, unknown>[]) {
  const head = headRevision(doc);
  return {
    id,
    mode: 'manual',
    source: 'manual',
    requestId: REQUEST,
    baselineRevisionId: head.revisionId,
    baselineContentIdentity: head.contentIdentity,
    designVersion: DESIGN,
    featureId: FEATURE,
    conditionId: CONDITION,
    partId: PART,
    changes,
    evidence: [{
      id: `e-${id}`,
      ref: `local:${id}`,
      contentIdentity: head.contentIdentity,
      featureId: FEATURE,
      conditionId: CONDITION,
    }],
    missing: [{id: 'roughness', item: '表面粗糙度未知'}],
    suggestion: {id: 'gap', text: '核对尾门开合间隙。这段文字只保存，不执行。', featureId: FEATURE, conditionId: CONDITION},
    summary,
    provenance: 'assumed',
  };
}

function screenInput(current: DesignRevision): ScreenInput {
  return {
    conditionId: CONDITION,
    parts: [{
      partId: 'panel-1',
      materialId: 'alum',
      volumeKind: 'solid-material',
      volumeM3: '0.001',
      volumeUnit: 'm3',
      volumeUncertaintyM3: null,
      densityKgPerM3: '2700',
      densityUnit: 'kg/m3',
      densityUncertaintyKgPerM3: null,
      source: 'assumed',
      revisionId: current.revisionId,
      contentIdentity: current.contentIdentity,
    }],
    fasteners: {
      present: true,
      massKg: '0.3',
      massUnit: 'kg',
      uncertaintyKg: null,
      source: 'assumed',
      revisionId: current.revisionId,
      contentIdentity: current.contentIdentity,
    },
    motion: {kind: 'absent'},
    aero: {kind: 'absent'},
  };
}

/** One offline delivery: baseline, proposals A and B, confirmed C, and the G7 screen of C. */
export function prototypeReviewDelivery(options?: {
  readonly summary?: string;
  readonly allowModelInput?: boolean;
  readonly includeSampleOmissions?: boolean;
}): ReviewDelivery {
  const doc = baselineDocument();
  const summary = options?.summary ?? '候选 A 与 B 在同一工况下分歧。数值保持假设。';
  const left = createReviewProposal(proposalInput(doc, summary, 'A', [
    {id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.025, unit: 'm', role: 'shape'},
  ]));
  const right = createReviewProposal(proposalInput(doc, '候选 B 提高高度并加长展向。数值保持假设。', 'B', [
    {id: 'height', featureId: FEATURE, partId: PART, parameter: 'heightM', value: 0.04, unit: 'm', role: 'shape'},
    {id: 'span', featureId: FEATURE, partId: PART, parameter: 'spanM', value: 1.2, unit: 'm', role: 'other'},
  ]));
  const opened = openManualReview(doc, {
    requestId: REQUEST,
    featureId: FEATURE,
    conditionId: CONDITION,
    designVersion: DESIGN,
    proposals: [left, right],
  });
  const sealed = sealProposal(sealProposal(opened, 'A'), 'B');
  const exchanged = exchange(sealed, doc, AUTH);
  const choice = {kind: 'synthesize' as const, shapeFromId: 'A', otherFromId: 'B', otherItemId: 'span', label: 'C'};
  const previewed = previewChoice(exchanged.session, doc, choice, AUTH);
  const confirmed = confirmChoice(previewed.session, doc, previewed.preview, AUTH);
  const current = headRevision(confirmed.document);
  const checks = screenRevision(current, screenInput(current));
  const mass = checkFields(checks.current.mass);
  if (mass.number !== '3' || mass.unit !== 'kg' || mass.status !== 'computable') {
    throw new Error('示例质量筛查不是 0.001 m³ × 2700 kg/m³ + 0.3 kg = 3 kg。');
  }
  const include = options?.includeSampleOmissions !== false;
  const packet = exportReviewPacket({
    document: confirmed.document,
    review: confirmed.session,
    checks,
    ...(include ? {
      privatePaths: [SAMPLE_SENSITIVE.privatePath],
      keys: {[SAMPLE_SENSITIVE.keyName]: SAMPLE_SENSITIVE.keyValue},
      externalUrls: [SAMPLE_SENSITIVE.externalUrl],
      modelInput: SAMPLE_SENSITIVE.modelInput,
      allowModelInput: options?.allowModelInput === true,
      geometry: [
        {
          resultId: SAMPLE_SENSITIVE.licensedGeometryId,
          contentIdentity: SAMPLE_SENSITIVE.licensedContentIdentity,
          license: 'distribution' as const,
          bytes: new TextEncoder().encode(SAMPLE_SENSITIVE.geometryByteSentinel),
        },
        {
          resultId: SAMPLE_SENSITIVE.unlicensedGeometryId,
          contentIdentity: SAMPLE_SENSITIVE.unlicensedContentIdentity,
          license: 'none' as const,
        },
      ],
    } : {}),
  });
  const bytes = encodeReviewPacket(packet);
  return {
    document: confirmed.document,
    review: confirmed.session,
    checks,
    packet,
    bytes,
    page: printReviewPacket(bytes),
  };
}
