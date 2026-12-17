/**
 * Offline design-review delivery.
 *
 * G11 calls exportReviewPacket, recheckReviewPacket, printReviewPacket,
 * and preflightReviewPacket. The schema is studio-design-packet-1.
 * It is not the native research package (recording_v2 or vehicle-experiment-manifest).
 *
 * The content digest is SHA-256 of sorted-key UTF-8 canonical JSON.
 * The hashed body has no timestamp added by this module.
 * An internal digest only detects consistency. It does not prove identity or physical truth.
 * Recheck runs locally: no service and no account.
 * Preflight does not execute packet text, open external resources, or overwrite the working original.
 * scientificStatus stays unvalidated.
 */

import {DESIGN_FRAME, DESIGN_SCHEMA, DesignInputError, SCIENTIFIC_STATUS, headRevision} from './revision.ts';
import type {DesignDocument, DesignRevision} from './revision.ts';
import {CHECKS_SCHEMA, MASS_LIMIT_COMPARISON, MASS_LIMIT_KG, checkFields} from './checks.ts';
import type {CheckRecord, ChecksReport} from './checks.ts';
import {REVIEW_APPROVAL, REVIEW_SCHEMA} from './review.ts';
import type {ReviewSession} from './review.ts';

export const PACKET_SCHEMA = 'studio-design-packet-1' as const;
export const PACKET_KIND = 'studio-design-review-delivery' as const;
export const PACKET_DISTINCT_FROM = 'native-research-recording-v2' as const;
export const PACKET_DIGEST_STATEMENT = '内部摘要只检测一致性，不能证明身份或物理真实性。' as const;
export const PACKET_CANONICAL = 'sorted-keys' as const;
export const PACKET_G11 = {
  export: 'exportReviewPacket',
  recheck: 'recheckReviewPacket',
  print: 'printReviewPacket',
  preflight: 'preflightReviewPacket',
} as const;

export const PACKET_REJECT_CODES = [
  'partial-write',
  'tampered-row',
  'missing-entry',
  'wrong-unit',
  'wrong-version',
  'truncated',
  'digest-mismatch',
  'external-digest-mismatch',
] as const;
export type PacketRejectCode = (typeof PACKET_REJECT_CODES)[number];

const OMISSION_KINDS = ['external-data', 'key', 'model-input', 'private-path', 'unlicensed-geometry'] as const;
type OmissionKind = (typeof OMISSION_KINDS)[number];
const DESIGN_UNITS = ['m', 'rad'] as const;
const CHECK_UNITS: Readonly<Record<string, string>> = {
  mass: 'kg',
  'mass-constraint': 'kg',
  'tailgate-clearance': 'm',
  aero: 'm2',
};
const OPEN_STATUS = new Set<string>(['unknown', 'invalid', 'stale']);
const HEX_64 = /^[0-9a-f]{64}$/;
const SAFE_ID = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;
const DECIMAL_TEXT = /^(0|[1-9][0-9]*)(\.[0-9]+)?$/;
const SCRIPT_RE = /<script|javascript:|\beval\s*\(|\bFunction\s*\(|child_process|writeFileSync|node\s+-e|\brequire\s*\(|\bimport\s*\(/i;

const ENVELOPE_KEYS = ['body', 'digest', 'distinctFrom', 'kind', 'schema', 'statement'];
const DIGEST_KEYS = ['algorithm', 'canonical', 'encoding', 'value'];
const BODY_KEYS = [
  'challenges', 'changes', 'checks', 'conditions', 'counts', 'decisions', 'distinctFrom', 'evidence',
  'geometry', 'kind', 'limits', 'lineage', 'lock', 'methods', 'notNativeResearchPackage', 'numbers',
  'omissions', 'original', 'review', 'schema', 'statement', 'texts', 'unknowns',
];
const COUNT_KEYS = [
  'challenges', 'changes', 'conditions', 'decisions', 'evidence', 'geometry', 'lineage', 'methods',
  'numbers', 'omissions', 'texts', 'unknowns',
];
const LIMIT_KEYS = [
  'accountRequired', 'approval', 'digestDetects', 'identityProven', 'physicalTruthProven',
  'scientificStatus', 'serviceRequired', 'statement',
];
const ORIGINAL_KEYS = [
  'baselineRevisionId', 'designSchema', 'frame', 'headContentIdentity', 'headLabel', 'headRevisionId', 'originalId',
];
const REVIEW_META_KEYS = ['agreement', 'conditionId', 'engineerChoice', 'included', 'mode', 'requestId', 'schema'];
const CHECKS_META_KEYS = ['contentIdentity', 'included', 'massLimitComparison', 'massLimitKg', 'revisionId', 'schema'];
const LOCK_KEYS = ['fingerprint', 'held', 'holderId', 'revisionId', 'token'];
const LINEAGE_KEYS = [
  'actorId', 'contentIdentity', 'fingerprint', 'label', 'note', 'origin', 'parentRevisionId', 'provenance',
  'revisionId', 'role', 'written',
];
const CHANGE_KEYS = ['featureId', 'fingerprint', 'id', 'label', 'parameter', 'previous', 'revisionId', 'unit', 'value', 'written'];
const CONDITION_KEYS = ['fingerprint', 'id', 'kind', 'max', 'min', 'text', 'unit'];
const NUMBER_KEYS = ['fingerprint', 'id', 'kind', 'name', 'source', 'status', 'unit', 'value'];
const EVIDENCE_KEYS = ['boundTo', 'conditionId', 'contentIdentity', 'featureId', 'fingerprint', 'id', 'omitted', 'ref', 'source'];
const CHALLENGE_KEYS = [
  'adopted', 'fingerprint', 'id', 'leftId', 'leftUnit', 'leftValue', 'parameter', 'reason', 'rightId',
  'rightUnit', 'rightValue', 'text', 'verdict',
];
const DECISION_KEYS = [
  'engineerChoice', 'fingerprint', 'id', 'kind', 'label', 'note', 'otherFromId', 'otherItemId',
  'parentRevisionId', 'proposalId', 'revisionId', 'shapeFromId',
];
const UNKNOWN_KEYS = ['fingerprint', 'id', 'item', 'status'];
const METHOD_KEYS = ['fingerprint', 'id', 'item', 'method'];
const TEXT_KEYS = ['executed', 'fingerprint', 'id', 'role', 'text'];
const GEOMETRY_KEYS = ['bytes', 'contentIdentity', 'fingerprint', 'license', 'resultId'];
const OMISSION_KEYS = ['count', 'fingerprint', 'kind'];
const TEXT_ROLES = ['summary', 'suggestion', 'objection', 'rejection', 'note', 'model-input'];
const BOUND = ['head', 'baseline', 'limit', 'review'];
const ENGINEER = ['pending', 'confirmed', 'undone'];

export class PacketInputError extends Error {
  readonly code: PacketRejectCode;
  readonly causeCode: PacketRejectCode | null;
  readonly identityProven = false as const;
  readonly physicalTruthProven = false as const;
  readonly statement = PACKET_DIGEST_STATEMENT;
  constructor(code: PacketRejectCode, message: string, causeCode: PacketRejectCode | null = null) {
    super(message);
    this.name = 'PacketInputError';
    this.code = code;
    this.causeCode = causeCode;
  }
}

export type PacketDigest = {
  readonly algorithm: 'sha256';
  readonly encoding: 'utf-8';
  readonly canonical: typeof PACKET_CANONICAL;
  readonly value: string;
};

export type PacketExportInput = {
  readonly document: DesignDocument;
  readonly review?: ReviewSession | null;
  readonly checks?: ChecksReport | null;
  readonly modelInput?: unknown;
  readonly allowModelInput?: boolean;
  readonly privatePaths?: readonly string[];
  readonly keys?: Readonly<Record<string, string>>;
  readonly externalUrls?: readonly string[];
  readonly geometry?: readonly PacketGeometryInput[];
};

export type PacketGeometryInput = {
  readonly resultId: string;
  readonly contentIdentity: string;
  readonly license: 'distribution' | 'none' | 'unspecified';
  readonly bytes?: Uint8Array;
};

export type RecheckOptions = {readonly externalDigest?: string};

export type RecheckRuntime = {
  readonly node: string;
  readonly platform: string;
  readonly arch: string;
  readonly serviceRequired: false;
  readonly accountRequired: false;
};

export type RecheckReport = {
  readonly consistent: true;
  readonly identityProven: false;
  readonly physicalTruthProven: false;
  readonly statement: typeof PACKET_DIGEST_STATEMENT;
  readonly digest: string;
  readonly externalDigest: string | null;
  readonly externalMatch: boolean | null;
  readonly code: null;
  readonly elapsedMs: number;
  readonly runtime: RecheckRuntime;
  readonly packet: ReviewPacket;
};

export type PreflightReport = {
  readonly schema: typeof PACKET_SCHEMA;
  readonly consistent: true;
  readonly identityProven: false;
  readonly physicalTruthProven: false;
  readonly executed: false;
  readonly openedResources: readonly [];
  readonly originalPreserved: true;
  readonly overwritten: false;
  readonly workingOriginalId: string | null;
  readonly packetOriginalId: string;
  readonly sameOriginal: boolean;
  readonly workingHeadRevisionId: string | null;
  readonly packetHeadRevisionId: string;
  readonly scriptLikeText: readonly string[];
  readonly statement: typeof PACKET_DIGEST_STATEMENT;
};

export type ReviewPacket = {
  readonly schema: typeof PACKET_SCHEMA;
  readonly kind: typeof PACKET_KIND;
  readonly distinctFrom: typeof PACKET_DISTINCT_FROM;
  readonly statement: typeof PACKET_DIGEST_STATEMENT;
  readonly digest: PacketDigest;
  readonly body: PacketBody;
};

export type PacketBody = {
  readonly schema: typeof PACKET_SCHEMA;
  readonly kind: typeof PACKET_KIND;
  readonly distinctFrom: typeof PACKET_DISTINCT_FROM;
  readonly notNativeResearchPackage: true;
  readonly statement: typeof PACKET_DIGEST_STATEMENT;
  readonly limits: PacketLimits;
  readonly original: PacketOriginal;
  readonly lineage: readonly PacketRow[];
  readonly changes: readonly PacketRow[];
  readonly lock: PacketRow;
  readonly conditions: readonly PacketRow[];
  readonly numbers: readonly PacketRow[];
  readonly evidence: readonly PacketRow[];
  readonly challenges: readonly PacketRow[];
  readonly decisions: readonly PacketRow[];
  readonly unknowns: readonly PacketRow[];
  readonly methods: readonly PacketRow[];
  readonly texts: readonly PacketRow[];
  readonly geometry: readonly PacketRow[];
  readonly omissions: readonly PacketRow[];
  readonly counts: Readonly<Record<string, number>>;
  readonly review: PacketReviewMeta;
  readonly checks: PacketChecksMeta;
};

export type PacketLimits = {
  readonly scientificStatus: typeof SCIENTIFIC_STATUS;
  readonly approval: typeof REVIEW_APPROVAL;
  readonly digestDetects: 'consistency-only';
  readonly identityProven: false;
  readonly physicalTruthProven: false;
  readonly serviceRequired: false;
  readonly accountRequired: false;
  readonly statement: typeof PACKET_DIGEST_STATEMENT;
};

export type PacketOriginal = {
  readonly originalId: string;
  readonly frame: typeof DESIGN_FRAME;
  readonly designSchema: typeof DESIGN_SCHEMA;
  readonly baselineRevisionId: string;
  readonly headRevisionId: string;
  readonly headLabel: string;
  readonly headContentIdentity: string;
};

export type PacketReviewMeta = {
  readonly included: boolean;
  readonly schema: typeof REVIEW_SCHEMA | null;
  readonly mode: string | null;
  readonly requestId: string | null;
  readonly conditionId: string | null;
  readonly agreement: string | null;
  readonly engineerChoice: string | null;
};

export type PacketChecksMeta = {
  readonly included: boolean;
  readonly schema: typeof CHECKS_SCHEMA | null;
  readonly revisionId: string | null;
  readonly contentIdentity: string | null;
  readonly massLimitKg: typeof MASS_LIMIT_KG | null;
  readonly massLimitComparison: typeof MASS_LIMIT_COMPARISON | null;
};

type PacketRow = Readonly<Record<string, unknown>>;
type Mutable = Record<string, unknown>;
type Tally = Record<OmissionKind, number>;
type ChoiceFields = {
  kind: string;
  label: string | null;
  shapeFromId: string | null;
  otherFromId: string | null;
  otherItemId: string | null;
  proposalId: string | null;
};
type Build = {tally: Tally; secrets: readonly string[]};

const SHA_K = new Uint32Array([
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
]);

function fail(code: PacketRejectCode, message: string, causeCode: PacketRejectCode | null = null): never {
  throw new PacketInputError(code, message, causeCode);
}

function rotr(value: number, bits: number): number {
  return (value >>> bits) | (value << (32 - bits));
}

/** SHA-256 of a JavaScript string's UTF-8 bytes. Independent checkers can use any SHA-256. */
export function sha256Utf8(text: string): string {
  const bytes = new TextEncoder().encode(text);
  const zeros = (64 - ((bytes.length + 9) % 64)) % 64;
  const total = bytes.length + 1 + zeros + 8;
  const padded = new Uint8Array(total);
  padded.set(bytes);
  padded[bytes.length] = 0x80;
  const view = new DataView(padded.buffer);
  const bits = bytes.length * 8;
  view.setUint32(total - 8, Math.floor(bits / 0x100000000));
  view.setUint32(total - 4, bits >>> 0);
  const hash = new Uint32Array([
    0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
  ]);
  const words = new Uint32Array(64);
  for (let offset = 0; offset < total; offset += 64) {
    for (let i = 0; i < 16; i += 1) words[i] = view.getUint32(offset + i * 4);
    for (let i = 16; i < 64; i += 1) {
      const older = words[i - 15] ?? 0;
      const newer = words[i - 2] ?? 0;
      const s0 = rotr(older, 7) ^ rotr(older, 18) ^ (older >>> 3);
      const s1 = rotr(newer, 17) ^ rotr(newer, 19) ^ (newer >>> 10);
      words[i] = ((words[i - 16] ?? 0) + s0 + (words[i - 7] ?? 0) + s1) >>> 0;
    }
    let a = hash[0] ?? 0;
    let b = hash[1] ?? 0;
    let c = hash[2] ?? 0;
    let d = hash[3] ?? 0;
    let e = hash[4] ?? 0;
    let f = hash[5] ?? 0;
    let g = hash[6] ?? 0;
    let h = hash[7] ?? 0;
    for (let i = 0; i < 64; i += 1) {
      const sum1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const choose = (e & f) ^ (~e & g);
      const temp1 = (h + sum1 + choose + (SHA_K[i] ?? 0) + (words[i] ?? 0)) >>> 0;
      const sum0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const majority = (a & b) ^ (a & c) ^ (b & c);
      const temp2 = (sum0 + majority) >>> 0;
      h = g;
      g = f;
      f = e;
      e = (d + temp1) >>> 0;
      d = c;
      c = b;
      b = a;
      a = (temp1 + temp2) >>> 0;
    }
    hash[0] = ((hash[0] ?? 0) + a) >>> 0;
    hash[1] = ((hash[1] ?? 0) + b) >>> 0;
    hash[2] = ((hash[2] ?? 0) + c) >>> 0;
    hash[3] = ((hash[3] ?? 0) + d) >>> 0;
    hash[4] = ((hash[4] ?? 0) + e) >>> 0;
    hash[5] = ((hash[5] ?? 0) + f) >>> 0;
    hash[6] = ((hash[6] ?? 0) + g) >>> 0;
    hash[7] = ((hash[7] ?? 0) + h) >>> 0;
  }
  return [...hash].map(part => part.toString(16).padStart(8, '0')).join('');
}

if (sha256Utf8('') !== 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
  || sha256Utf8('abc') !== 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad') {
  throw new Error('packet SHA-256 self-check failed');
}

/** Stable canonical JSON: sorted keys, no extra whitespace, UTF-8 when hashed. */
export function canonicalJson(value: unknown): string {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return JSON.stringify(value);
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) fail('missing-entry', '交付含有非有限数值。未写入。');
    return JSON.stringify(value === 0 ? 0 : value);
  }
  if (typeof value === 'undefined') fail('missing-entry', '交付含有空字段。未写入。');
  if (Array.isArray(value)) return `[${value.map(item => canonicalJson(item)).join(',')}]`;
  if (typeof value === 'object') {
    const record = value as Record<string, unknown>;
    const keys = Object.keys(record).sort();
    return `{${keys.map(key => `${JSON.stringify(key)}:${canonicalJson(record[key])}`).join(',')}}`;
  }
  fail('missing-entry', '交付含有不能编码的值。未写入。');
}

function utf8(text: string): Uint8Array {
  return new TextEncoder().encode(text);
}

function freezeDeep<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const child of Object.values(value)) freezeDeep(child);
  return Object.freeze(value);
}

function seal(row: Mutable): PacketRow {
  return {...row, fingerprint: sha256Utf8(canonicalJson(row))};
}

function emptyTally(): Tally {
  return {'external-data': 0, key: 0, 'model-input': 0, 'private-path': 0, 'unlicensed-geometry': 0};
}

function locatorKind(value: string): 'private-path' | 'external-data' | null {
  const trimmed = value.trim();
  if (/^file:/i.test(trimmed) || trimmed.startsWith('/') || trimmed.startsWith('~/') || /^[A-Za-z]:[\\/]/.test(trimmed)) {
    return 'private-path';
  }
  if (/^(https?|ftp):\/\//i.test(trimmed)) return 'external-data';
  return null;
}

function redactText(value: string, build: Build): string {
  const pathRe = /(?:\/(?:data1|home|root|Users|opt|tmp|var|etc|private)\/[^\s"'<>]*)|(?:~\/[^\s"'<>]*)|(?:[A-Za-z]:\\[^\s"'<>]*)|(?:file:\/\/[^\s"'<>]*)/g;
  const urlRe = /(?:https?|ftp):\/\/[^\s"'<>]+/gi;
  let next = value.replace(pathRe, () => {
    build.tally['private-path'] += 1;
    return '[omitted:private-path]';
  });
  next = next.replace(urlRe, () => {
    build.tally['external-data'] += 1;
    return '[omitted:external-data]';
  });
  for (const secret of build.secrets) {
    if (secret.length < 8 || !next.includes(secret)) continue;
    next = next.split(secret).join('[omitted:key]');
    build.tally.key += 1;
  }
  return next;
}

function locator(value: string, build: Build): {ref: string | null; omitted: OmissionKind | null} {
  const kind = locatorKind(value);
  if (kind) {
    build.tally[kind] += 1;
    return {ref: null, omitted: kind};
  }
  const redacted = redactText(value, build);
  if (redacted !== value) {
    const omitted = redacted.includes('[omitted:private-path]') ? 'private-path' : 'external-data';
    return {ref: null, omitted};
  }
  return {ref: redacted, omitted: null};
}

function usable(doc: DesignDocument): DesignRevision {
  try {
    const head = headRevision(doc);
    if (doc.schema !== DESIGN_SCHEMA || doc.scientificStatus !== SCIENTIFIC_STATUS || doc.frame !== DESIGN_FRAME) {
      fail('wrong-version', '设计记录的版本、坐标系或科学状态不对。未写入。');
    }
    if (locatorKind(doc.originalId)) fail('partial-write', '原件标识是私有路径。拒绝写入。');
    return head;
  } catch (error) {
    if (error instanceof PacketInputError) throw error;
    if (error instanceof DesignInputError) fail('wrong-version', `设计记录不能作为最新版本（${error.code}）。未写入。`);
    throw error;
  }
}

function assertReviewFits(doc: DesignDocument, review: ReviewSession, head: DesignRevision): void {
  if (review.schema !== REVIEW_SCHEMA || review.scientificStatus !== SCIENTIFIC_STATUS || review.approval !== REVIEW_APPROVAL) {
    fail('wrong-version', '评审记录不是 G6 的 unvalidated / not-approved 记录。未写入。');
  }
  if (!Array.isArray(review.proposals) || !Array.isArray(review.lineage)) {
    fail('missing-entry', '评审记录缺少提案或谱系。未写入。');
  }
  if (review.confirmation) {
    if (review.confirmation.revisionId !== head.revisionId) {
      fail('wrong-version', '评审确认的版本不是最新设计记录。未写入。');
    }
  } else if (review.engineerChoice === 'pending' && review.baselineRevisionId !== head.revisionId) {
    fail('wrong-version', '未确认的评审不对应最新设计记录。未写入。');
  } else if (review.engineerChoice !== 'pending' && review.engineerChoice !== 'undone') {
    fail('wrong-version', '评审的人工决定状态不能识别。未写入。');
  }
  if (review.baselineRevisionId !== doc.baselineRevisionId && !doc.revisions.some(item => item.revisionId === review.baselineRevisionId)) {
    fail('wrong-version', '评审基线不在设计谱系中。未写入。');
  }
}

function assertChecksFit(checks: ChecksReport, head: DesignRevision): void {
  if (checks.schema !== CHECKS_SCHEMA || checks.scientificStatus !== SCIENTIFIC_STATUS) {
    fail('wrong-version', '检查状态不是 G7 的 unvalidated 记录。未写入。');
  }
  if (checks.massLimitKg !== MASS_LIMIT_KG || checks.massLimitComparison !== MASS_LIMIT_COMPARISON) {
    fail('wrong-version', '质量门槛被改写。未写入。');
  }
  if (checks.revisionId !== head.revisionId || checks.contentIdentity !== head.contentIdentity) {
    fail('wrong-version', '检查状态绑定的版本不是最新设计记录。未写入。');
  }
  const current = [checks.current?.mass, checks.current?.massConstraint, checks.current?.tailgateClearance, checks.current?.aero];
  if (current.some(item => !item)) fail('missing-entry', '检查状态缺少当前四项。未写入。');
  for (const record of current) {
    if (!record) continue;
    checkFields(record);
  }
}

function readChoice(token: string | null): ChoiceFields | null {
  if (!token) return null;
  let parsed: unknown;
  try {
    parsed = JSON.parse(token);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null;
  const choice = (parsed as Record<string, unknown>).choice;
  if (!choice || typeof choice !== 'object' || Array.isArray(choice)) return null;
  const record = choice as Record<string, unknown>;
  const label = typeof record.label === 'string' ? record.label : null;
  if (record.kind === 'synthesize') {
    return {
      kind: 'synthesize',
      label,
      shapeFromId: typeof record.shapeFromId === 'string' ? record.shapeFromId : null,
      otherFromId: typeof record.otherFromId === 'string' ? record.otherFromId : null,
      otherItemId: typeof record.otherItemId === 'string' ? record.otherItemId : null,
      proposalId: null,
    };
  }
  if (record.kind === 'accept-same' || record.kind === 'accept-one') {
    return {
      kind: record.kind,
      label,
      shapeFromId: null,
      otherFromId: null,
      otherItemId: null,
      proposalId: typeof record.proposalId === 'string' ? record.proposalId : null,
    };
  }
  return null;
}

function parameterOf(revision: DesignRevision | null, featureId: string, name: string): {value: number; unit: string} | null {
  const feature = revision?.features.find(item => item.featureId === featureId);
  const parameter = feature?.parameters[name];
  return parameter ? {value: parameter.value, unit: parameter.unit} : null;
}

function isDesignUnit(unit: string): boolean {
  return (DESIGN_UNITS as readonly string[]).includes(unit);
}

function condition(id: string, kind: string, text: string, unit: string | null, min: number | null, max: number | null): PacketRow {
  return seal({id, kind, text, unit, min, max});
}

function assemble(input: PacketExportInput): ReviewPacket {
  const doc = input.document;
  const head = usable(doc);
  const review = input.review ?? null;
  const checks = input.checks ?? null;
  if (review) assertReviewFits(doc, review, head);
  if (checks) assertChecksFit(checks, head);
  const secrets: string[] = [];
  if (doc.lock && doc.lock.token.length >= 8) secrets.push(doc.lock.token);
  for (const value of Object.values(input.keys ?? {})) {
    if (typeof value === 'string' && value.length >= 8) secrets.push(value);
  }
  const build: Build = {tally: emptyTally(), secrets};
  if (doc.lock) build.tally.key += 1;
  for (const value of Object.values(input.keys ?? {})) if (typeof value === 'string') build.tally.key += 1;
  for (const path of input.privatePaths ?? []) if (path.length > 0) build.tally['private-path'] += 1;
  for (const url of input.externalUrls ?? []) if (url.length > 0) build.tally['external-data'] += 1;

  const lineage = lineageRows(doc, review, build);
  const changes = changeRows(doc, review);
  const lock = seal({
    held: doc.lock !== null,
    holderId: doc.lock?.holderId ?? null,
    revisionId: doc.lock?.revisionId ?? null,
    token: 'omitted',
  });
  const conditions = conditionRows(doc, review, checks);
  const numbers = numberRows(head, checks);
  const evidence = evidenceRows(review, checks, head, build);
  const challenges = challengeRows(review, build);
  const decisions = decisionRows(review, build);
  const unknowns = unknownRows(review, checks, build);
  const methods = methodRows(checks);
  const texts = textRows(input, review, build);
  const geometry = geometryRows(doc, input, build);
  const omissions = OMISSION_KINDS.map(kind => seal({kind, count: build.tally[kind]}));
  const counts = {
    lineage: lineage.length,
    changes: changes.length,
    conditions: conditions.length,
    numbers: numbers.length,
    evidence: evidence.length,
    challenges: challenges.length,
    decisions: decisions.length,
    unknowns: unknowns.length,
    methods: methods.length,
    texts: texts.length,
    geometry: geometry.length,
    omissions: omissions.length,
  };
  const body: PacketBody = {
    schema: PACKET_SCHEMA,
    kind: PACKET_KIND,
    distinctFrom: PACKET_DISTINCT_FROM,
    notNativeResearchPackage: true,
    statement: PACKET_DIGEST_STATEMENT,
    limits: {
      scientificStatus: SCIENTIFIC_STATUS,
      approval: REVIEW_APPROVAL,
      digestDetects: 'consistency-only',
      identityProven: false,
      physicalTruthProven: false,
      serviceRequired: false,
      accountRequired: false,
      statement: PACKET_DIGEST_STATEMENT,
    },
    original: {
      originalId: doc.originalId,
      frame: DESIGN_FRAME,
      designSchema: DESIGN_SCHEMA,
      baselineRevisionId: doc.baselineRevisionId,
      headRevisionId: head.revisionId,
      headLabel: head.label,
      headContentIdentity: head.contentIdentity,
    },
    lineage,
    changes,
    lock,
    conditions,
    numbers,
    evidence,
    challenges,
    decisions,
    unknowns,
    methods,
    texts,
    geometry,
    omissions,
    counts,
    review: {
      included: review !== null,
      schema: review ? REVIEW_SCHEMA : null,
      mode: review?.mode ?? null,
      requestId: review?.requestId ?? null,
      conditionId: review?.conditionId ?? null,
      agreement: review?.agreement ?? null,
      engineerChoice: review?.engineerChoice ?? null,
    },
    checks: {
      included: checks !== null,
      schema: checks ? CHECKS_SCHEMA : null,
      revisionId: checks?.revisionId ?? null,
      contentIdentity: checks?.contentIdentity ?? null,
      massLimitKg: checks ? MASS_LIMIT_KG : null,
      massLimitComparison: checks ? MASS_LIMIT_COMPARISON : null,
    },
  };
  const digest: PacketDigest = {
    algorithm: 'sha256',
    encoding: 'utf-8',
    canonical: PACKET_CANONICAL,
    value: sha256Utf8(canonicalJson(body)),
  };
  return freezeDeep({
    schema: PACKET_SCHEMA,
    kind: PACKET_KIND,
    distinctFrom: PACKET_DISTINCT_FROM,
    statement: PACKET_DIGEST_STATEMENT,
    digest,
    body,
  });
}

function lineageRows(doc: DesignDocument, review: ReviewSession | null, build: Build): PacketRow[] {
  const labels = new Set(doc.revisions.map(item => item.label));
  const proposals = (review?.proposals ?? []).filter(item => !labels.has(item.id));
  const baseline = doc.revisions.filter(item => item.label === 'baseline');
  const rest = doc.revisions.filter(item => item.label !== 'baseline');
  const rows: PacketRow[] = [];
  for (const revision of baseline) rows.push(revisionLine(revision, build));
  for (const proposal of proposals) {
    rows.push(seal({
      role: 'proposal',
      label: proposal.id,
      revisionId: null,
      parentRevisionId: review?.baselineRevisionId ?? null,
      contentIdentity: proposal.baselineContentIdentity,
      written: false,
      origin: proposal.source,
      provenance: 'assumed',
      actorId: proposal.source,
      note: redactText(proposal.summary, build),
    }));
  }
  for (const revision of rest) rows.push(revisionLine(revision, build));
  return rows;
}

function revisionLine(revision: DesignRevision, build: Build): PacketRow {
  return seal({
    role: 'revision',
    label: revision.label,
    revisionId: revision.revisionId,
    parentRevisionId: revision.parentRevisionId,
    contentIdentity: revision.contentIdentity,
    written: true,
    origin: revision.source.origin,
    provenance: revision.source.provenance,
    actorId: revision.source.actorId,
    note: redactText(revision.source.note, build),
  });
}

function changeRows(doc: DesignDocument, review: ReviewSession | null): PacketRow[] {
  const rows: PacketRow[] = [];
  const byId = new Map(doc.revisions.map(item => [item.revisionId, item]));
  for (const revision of doc.revisions) {
    const parent = revision.parentRevisionId ? byId.get(revision.parentRevisionId) ?? null : null;
    if (!parent) continue;
    for (const feature of revision.features) {
      const previousFeature = parent.features.find(item => item.featureId === feature.featureId);
      const names = [...new Set([...Object.keys(previousFeature?.parameters ?? {}), ...Object.keys(feature.parameters)])].sort();
      for (const name of names) {
        const after = feature.parameters[name];
        const before = previousFeature?.parameters[name] ?? null;
        if (!after) continue;
        if (before && before.value === after.value && before.unit === after.unit) continue;
        rows.push(seal({
          id: `${revision.label}:${feature.featureId}:${name}`,
          label: revision.label,
          revisionId: revision.revisionId,
          featureId: feature.featureId,
          parameter: name,
          unit: after.unit,
          previous: before ? before.value : null,
          value: after.value,
          written: true,
        }));
      }
    }
  }
  if (!review) return rows;
  const baseline = doc.revisions.find(item => item.revisionId === review.baselineRevisionId) ?? null;
  for (const proposal of review.proposals) {
    for (const change of proposal.changes) {
      if (!isDesignUnit(change.unit)) {
        continue;
      }
      const previous = parameterOf(baseline, change.featureId, change.parameter);
      rows.push(seal({
        id: `proposal:${proposal.id}:${change.id}`,
        label: proposal.id,
        revisionId: null,
        featureId: change.featureId,
        parameter: change.parameter,
        unit: change.unit,
        previous: previous?.value ?? null,
        value: change.value,
        written: false,
      }));
    }
  }
  return rows;
}

function conditionRows(doc: DesignDocument, review: ReviewSession | null, checks: ChecksReport | null): PacketRow[] {
  const rows: PacketRow[] = [
    condition('frame', 'frame', DESIGN_FRAME, null, null, null),
    condition('scientific-limit', 'scientific-limit', '科学状态保持 unvalidated。这不是物理验证。', null, null, null),
    condition('approval-limit', 'approval-limit', '批准状态保持 not-approved。', null, null, null),
  ];
  if (checks) {
    rows.push(condition('mass-limit', 'mass-limit', `质量 ≤ ${MASS_LIMIT_KG} kg。比较用精确十进制，显示舍入不是判定。`, 'kg', null, null));
    const conditionId = checks.current.mass.basis.factors.conditionId;
    rows.push(condition('condition:check', 'check-condition', `检查工况 ${conditionId}`, null, null, null));
  } else {
    rows.push(condition('checks-absent', 'check-condition', '未附检查状态，不能宣称质量门槛已满足。', null, null, null));
  }
  if (review) rows.push(condition('condition:review', 'review-condition', `评审工况 ${review.conditionId}`, null, null, null));
  for (const definition of doc.definitions) {
    for (const name of Object.keys(definition.parameters).sort()) {
      const constraint = definition.parameters[name];
      if (!constraint) continue;
      rows.push(condition(
        `constraint:${definition.id}:${name}`,
        'parameter-constraint',
        constraint.explanation,
        constraint.unit,
        constraint.min,
        constraint.max,
      ));
    }
  }
  return rows;
}

function numberRows(head: DesignRevision, checks: ChecksReport | null): PacketRow[] {
  const rows: PacketRow[] = [];
  for (const feature of head.features) {
    for (const name of Object.keys(feature.parameters).sort()) {
      const parameter = feature.parameters[name];
      if (!parameter) continue;
      rows.push(seal({
        id: `design:${feature.featureId}:${name}`,
        name,
        value: parameter.value,
        unit: parameter.unit,
        status: 'recorded',
        source: 'design',
        kind: 'parameter',
      }));
    }
  }
  if (!checks) return rows;
  for (const record of [checks.current.mass, checks.current.massConstraint, checks.current.tailgateClearance, checks.current.aero]) {
    const fields = checkFields(record);
    rows.push(seal({
      id: `check:${record.kind}`,
      name: record.kind,
      value: fields.number,
      unit: fields.unit,
      status: fields.status,
      source: 'check',
      kind: record.kind,
    }));
  }
  return rows;
}

function evidenceRows(review: ReviewSession | null, checks: ChecksReport | null, head: DesignRevision, build: Build): PacketRow[] {
  const rows: PacketRow[] = [];
  for (const proposal of review?.proposals ?? []) {
    for (const item of proposal.evidence) {
      const placed = locator(item.ref, build);
      rows.push(seal({
        id: `review:${proposal.id}:${item.id}`,
        source: 'assumed',
        ref: placed.ref,
        omitted: placed.omitted,
        contentIdentity: item.contentIdentity,
        featureId: item.featureId,
        conditionId: item.conditionId,
        boundTo: item.contentIdentity === review?.baselineContentIdentity ? 'baseline' : 'review',
      }));
    }
  }
  if (!checks) return rows;
  for (const record of [checks.current.mass, checks.current.massConstraint, checks.current.tailgateClearance, checks.current.aero]) {
    record.basis.sources.forEach((source, index) => {
      const placed = locator(source.detail, build);
      const boundTo = source.contentIdentity === head.contentIdentity ? 'head' : source.contentIdentity ? 'baseline' : 'limit';
      rows.push(seal({
        id: `check-source:${record.kind}:${source.role}:${index}`,
        source: source.source,
        ref: placed.ref,
        omitted: placed.omitted,
        contentIdentity: source.contentIdentity,
        featureId: null,
        conditionId: record.basis.conditionId,
        boundTo,
      }));
    });
  }
  return rows;
}

function challengeRows(review: ReviewSession | null, build: Build): PacketRow[] {
  if (!review) return [];
  const rows: PacketRow[] = [];
  for (const diff of review.challenge?.reasons ?? []) {
    rows.push(seal({
      id: `diff:${diff.parameter}:${diff.leftProposalId}:${diff.rightProposalId}`,
      parameter: diff.parameter,
      leftId: diff.leftProposalId,
      rightId: diff.rightProposalId,
      leftValue: diff.leftValue,
      rightValue: diff.rightValue,
      leftUnit: diff.leftUnit,
      rightUnit: diff.rightUnit,
      verdict: diff.verdict,
      reason: diff.reason,
      adopted: false,
      text: redactText(`${diff.parameter} ${diff.reason}。未平均，后到的提案不自动生效。`, build),
    }));
  }
  const objections = [...review.objections, ...(review.challenge?.objections ?? [])];
  const seen = new Set<string>();
  for (const objection of objections) {
    if (seen.has(objection.id)) continue;
    seen.add(objection.id);
    rows.push(seal({
      id: `objection:${objection.id}`,
      parameter: objection.changeId ?? 'objection',
      leftId: objection.fromProposalId,
      rightId: '',
      leftValue: null,
      rightValue: null,
      leftUnit: null,
      rightUnit: null,
      verdict: 'objection',
      reason: 'objection',
      adopted: false,
      text: redactText(objection.text, build),
    }));
  }
  return rows;
}

function decisionRows(review: ReviewSession | null, build: Build): PacketRow[] {
  if (!review) {
    return [seal({
      id: 'decision-absent',
      engineerChoice: 'pending',
      kind: 'no-review',
      label: null,
      shapeFromId: null,
      otherFromId: null,
      otherItemId: null,
      proposalId: null,
      revisionId: null,
      parentRevisionId: null,
      note: '没有附上评审记录。不能把缺少决定写成已确认。',
    })];
  }
  const rows: PacketRow[] = [];
  for (const rejection of review.rejections) {
    rows.push(seal({
      id: `reject:${rejection.proposalId}`,
      engineerChoice: review.engineerChoice,
      kind: 'reject',
      label: null,
      shapeFromId: null,
      otherFromId: null,
      otherItemId: null,
      proposalId: rejection.proposalId,
      revisionId: null,
      parentRevisionId: null,
      note: redactText(rejection.reason, build),
    }));
  }
  const choice = readChoice(review.confirmation?.previewToken ?? null);
  if (review.confirmation) {
    rows.push(seal({
      id: `confirm:${review.confirmation.label}`,
      engineerChoice: review.engineerChoice,
      kind: choice?.kind ?? 'confirmed',
      label: review.confirmation.label,
      shapeFromId: choice?.shapeFromId ?? null,
      otherFromId: choice?.otherFromId ?? null,
      otherItemId: choice?.otherItemId ?? null,
      proposalId: choice?.proposalId ?? null,
      revisionId: review.confirmation.revisionId,
      parentRevisionId: review.confirmation.parentRevisionId,
      note: redactText(`用户确认 ${review.confirmation.label}。数值保持假设，未平均，科学状态保持 unvalidated。`, build),
    }));
    if (!choice) {
      rows.push(seal({
        id: 'confirm-detail-missing',
        engineerChoice: review.engineerChoice,
        kind: 'confirmed',
        label: review.confirmation.label,
        shapeFromId: null,
        otherFromId: null,
        otherItemId: null,
        proposalId: null,
        revisionId: review.confirmation.revisionId,
        parentRevisionId: review.confirmation.parentRevisionId,
        note: '确认记录不能解析出决定细节。原始确认口令不进入交付。',
      }));
    }
  } else {
    rows.push(seal({
      id: review.engineerChoice === 'undone' ? 'decision-undone' : 'decision-pending',
      engineerChoice: review.engineerChoice,
      kind: review.engineerChoice,
      label: null,
      shapeFromId: null,
      otherFromId: null,
      otherItemId: null,
      proposalId: null,
      revisionId: null,
      parentRevisionId: review.baselineRevisionId,
      note: review.engineerChoice === 'undone'
        ? '确认已撤销。质疑和谱系仍保留。科学状态保持 unvalidated。'
        : '人工决定尚未确认。',
    }));
  }
  return rows;
}

function unknownRows(review: ReviewSession | null, checks: ChecksReport | null, build: Build): PacketRow[] {
  const rows: PacketRow[] = [];
  if (!review) {
    rows.push(seal({id: 'review-absent', item: '未附评审记录。不能把缺少的人工决定写成已确认。', status: 'unknown'}));
  }
  for (const proposal of review?.proposals ?? []) {
    for (const missing of proposal.missing) {
      rows.push(seal({
        id: `missing:${proposal.id}:${missing.id}`,
        item: redactText(missing.item, build),
        status: 'unknown',
      }));
    }
  }
  if (!checks) {
    rows.push(seal({
      id: 'checks-absent',
      item: '未附检查状态。质量、尾门间隙和气动都不能记为 0，也不能从外形推算。',
      status: 'unknown',
    }));
    return rows;
  }
  for (const record of [checks.current.mass, checks.current.massConstraint, checks.current.tailgateClearance, checks.current.aero]) {
    const fields = checkFields(record);
    if (!OPEN_STATUS.has(fields.status) && fields.number !== null) continue;
    const parts: string[] = [record.kind, fields.status];
    if (fields.invalidationReason) parts.push(fields.invalidationReason);
    if (record.reason) parts.push(record.reason);
    parts.push(...record.requiredEvidence);
    rows.push(seal({id: `check-open:${record.kind}`, item: parts.join(' '), status: fields.status}));
  }
  return rows;
}

function methodRows(checks: ChecksReport | null): PacketRow[] {
  const rows: PacketRow[] = [
    seal({
      id: 'method-design',
      item: '设计参数',
      method: '设计参数以记录中的 m 或 rad 为准。显示用的毫米和度不进入摘要字节，也不参与判定。',
    }),
    seal({
      id: 'method-text',
      item: '包内文字',
      method: '包内文字只保存。导入只做预检，不执行文字，不打开外部资源，不覆盖正在工作的原稿。',
    }),
    seal({
      id: 'method-digest',
      item: '内容摘要',
      method: '对排序键之后的 UTF-8 规范字节计算 SHA-256。内部摘要只检测一致性，不能证明身份或物理真实性。可以和独立的外部摘要对照。',
    }),
  ];
  if (!checks) {
    rows.push(seal({
      id: 'method-checks-absent',
      item: '质量、尾门间隙、气动',
      method: '未附检查状态。不把缺失记为 0，也不从外形推算 CdA。',
    }));
    return rows;
  }
  for (const record of [checks.current.mass, checks.current.massConstraint, checks.current.tailgateClearance, checks.current.aero]) {
    const fields = checkFields(record);
    rows.push(seal({id: `method:${record.kind}`, item: record.kind, method: fields.basis.method}));
  }
  return rows;
}

function textRows(input: PacketExportInput, review: ReviewSession | null, build: Build): PacketRow[] {
  const rows: PacketRow[] = [];
  for (const proposal of review?.proposals ?? []) {
    rows.push(seal({id: `summary:${proposal.id}`, role: 'summary', text: redactText(proposal.summary, build), executed: false}));
    rows.push(seal({id: `suggestion:${proposal.id}`, role: 'suggestion', text: redactText(proposal.suggestion.text, build), executed: false}));
  }
  for (const objection of review?.objections ?? []) {
    rows.push(seal({id: `objection-text:${objection.id}`, role: 'objection', text: redactText(objection.text, build), executed: false}));
  }
  for (const rejection of review?.rejections ?? []) {
    rows.push(seal({id: `rejection-text:${rejection.proposalId}`, role: 'rejection', text: redactText(rejection.reason, build), executed: false}));
  }
  if (input.modelInput !== undefined) {
    if (input.allowModelInput === true && typeof input.modelInput === 'string') {
      rows.push(seal({id: 'model-input', role: 'model-input', text: redactText(input.modelInput, build), executed: false}));
    } else {
      build.tally['model-input'] += 1;
    }
  }
  return rows;
}

function geometryRows(doc: DesignDocument, input: PacketExportInput, build: Build): PacketRow[] {
  const rows: PacketRow[] = [];
  const licensed = new Set<string>();
  for (const item of input.geometry ?? []) {
    const key = `${item.resultId}\0${item.contentIdentity}`;
    if (item.license !== 'distribution' || !SAFE_ID.test(item.resultId) || !HEX_64.test(item.contentIdentity) || locatorKind(item.resultId)) {
      build.tally[locatorKind(item.resultId) ? 'private-path' : 'unlicensed-geometry'] += 1;
      continue;
    }
    if (licensed.has(key)) continue;
    licensed.add(key);
    rows.push(seal({
      resultId: item.resultId,
      contentIdentity: item.contentIdentity,
      license: 'distribution',
      bytes: 'omitted',
    }));
  }
  for (const citation of doc.citations) {
    const key = `${citation.resultId}\0${citation.contentIdentity}`;
    if (licensed.has(key)) continue;
    build.tally['unlicensed-geometry'] += 1;
  }
  return rows;
}

export function exportReviewPacket(input: PacketExportInput): ReviewPacket {
  const packet = assemble(input);
  recheckReviewPacket(encodeReviewPacket(packet));
  return packet;
}

export function encodeReviewPacket(packet: ReviewPacket): Uint8Array {
  if (!packet || packet.schema !== PACKET_SCHEMA || packet.kind !== PACKET_KIND || packet.distinctFrom !== PACKET_DISTINCT_FROM) {
    fail('wrong-version', '这不是设计评审交付。未写入。');
  }
  if (packet.statement !== PACKET_DIGEST_STATEMENT) {
    fail('tampered-row', `结论边界被改写。${PACKET_DIGEST_STATEMENT}`);
  }
  const digest = sha256Utf8(canonicalJson(packet.body));
  if (packet.digest?.value !== digest) {
    fail('digest-mismatch', `内容字节与内置摘要不一致。${PACKET_DIGEST_STATEMENT}未写入。`);
  }
  return utf8(canonicalJson({
    body: packet.body,
    digest: packet.digest,
    distinctFrom: PACKET_DISTINCT_FROM,
    kind: PACKET_KIND,
    schema: PACKET_SCHEMA,
    statement: PACKET_DIGEST_STATEMENT,
  }));
}

function hostRuntime(): RecheckRuntime {
  const proc = (globalThis as {process?: {version?: unknown; platform?: unknown; arch?: unknown}}).process;
  return {
    node: typeof proc?.version === 'string' ? proc.version : 'unknown',
    platform: typeof proc?.platform === 'string' ? proc.platform : 'unknown',
    arch: typeof proc?.arch === 'string' ? proc.arch : 'unknown',
    serviceRequired: false,
    accountRequired: false,
  };
}

function decodeBytes(bytes: Uint8Array | string): string {
  if (typeof bytes === 'string') {
    if (bytes.length === 0) fail('truncated', '交付字节被截断。未写入。');
    return bytes;
  }
  if (!(bytes instanceof Uint8Array) || bytes.byteLength === 0) fail('truncated', '交付字节被截断。未写入。');
  try {
    return new TextDecoder('utf-8', {fatal: true}).decode(bytes);
  } catch (error) {
    if (error instanceof PacketInputError) throw error;
    fail('truncated', '交付字节被截断或不是 UTF-8。未写入。');
  }
}

function parseEnvelope(text: string): Record<string, unknown> {
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    fail('truncated', '交付字节被截断，不能组成完整记录。未写入。');
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
    fail('truncated', '交付字节不能组成完整记录。未写入。');
  }
  return parsed as Record<string, unknown>;
}

function asRecord(value: unknown, label: string): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) fail('missing-entry', `${label}不完整。未写入。`);
  return value as Record<string, unknown>;
}

function exactKeys(record: Record<string, unknown>, keys: readonly string[], label: string): void {
  for (const key of keys) {
    if (!Object.hasOwn(record, key)) fail('missing-entry', `${label}缺少 ${key}。未写入。`);
  }
  for (const key of Object.keys(record)) {
    if (!keys.includes(key)) fail('tampered-row', `${label}含有未登记字段 ${key}。未写入。`);
  }
}

function fingerprintOf(row: Record<string, unknown>, label: string): void {
  const fingerprint = row.fingerprint;
  if (typeof fingerprint !== 'string' || fingerprint.length === 0) fail('missing-entry', `${label}缺少行摘要。未写入。`);
  if (fingerprint.length < 64) fail('truncated', `${label}的行摘要被截断。未写入。`);
  if (!HEX_64.test(fingerprint)) fail('tampered-row', `${label}的行摘要不符。未写入。`);
  const copy = {...row};
  delete copy.fingerprint;
  if (sha256Utf8(canonicalJson(copy)) !== fingerprint) fail('tampered-row', `${label}已被篡改。未写入。`);
}

function hexField(value: unknown, label: string, required: boolean): string | null {
  if (value === null && !required) return null;
  if (typeof value !== 'string' || value.length === 0) fail('missing-entry', `${label}缺失。未写入。`);
  if (value.length < 64) fail('truncated', `${label}被截断。未写入。`);
  if (!HEX_64.test(value)) fail('tampered-row', `${label}不是完整标识。未写入。`);
  return value;
}

function textField(value: unknown, label: string): string {
  if (typeof value !== 'string') fail('missing-entry', `${label}缺失。未写入。`);
  return value;
}

function boolField(value: unknown, label: string): boolean {
  if (typeof value !== 'boolean') fail('missing-entry', `${label}缺失。未写入。`);
  return value;
}

function rowsOf(value: unknown, keys: readonly string[], label: string): Record<string, unknown>[] {
  if (!Array.isArray(value)) fail('missing-entry', `${label}缺失。未写入。`);
  return value.map((item, index) => {
    const row = asRecord(item, `${label}[${index}]`);
    exactKeys(row, keys, `${label}[${index}]`);
    fingerprintOf(row, `${label}[${index}]`);
    return row;
  });
}

function countField(value: unknown, label: string): number {
  if (typeof value !== 'number' || !Number.isInteger(value) || value < 0) fail('missing-entry', `${label}条目数缺失。未写入。`);
  return value;
}

function finiteOrNull(value: unknown, label: string): number | null {
  if (value === null) return null;
  if (typeof value !== 'number' || !Number.isFinite(value)) fail('tampered-row', `${label}不是有限数值。未写入。`);
  return value === 0 ? 0 : value;
}

function assertUnit(kind: string, source: string, unit: unknown, status: unknown, value: unknown, label: string): void {
  const unitText = unit === null ? null : textField(unit, `${label}单位`);
  if (source === 'design' || kind === 'parameter') {
    if (unitText !== 'm' && unitText !== 'rad') fail('wrong-unit', `${label}的单位不是 m 或 rad。未写入。`);
    if (typeof value !== 'number' || !Number.isFinite(value)) fail('tampered-row', `${label}的设计数值缺失。未写入。`);
    return;
  }
  const expected = CHECK_UNITS[kind];
  if (!expected) fail('wrong-version', `${label}的核查种类不能识别。未写入。`);
  const open = typeof status === 'string' && OPEN_STATUS.has(status);
  if (unitText === null) {
    if (!open && value !== null) fail('wrong-unit', `${label}缺少单位。未写入。`);
    if (!open && value === null && status !== 'unknown' && status !== 'invalid' && status !== 'stale') {
      fail('missing-entry', `${label}缺少数值。未写入。`);
    }
    return;
  }
  if (unitText !== expected) fail('wrong-unit', `${label}的单位不是 ${expected}。未写入。`);
  if (typeof value === 'string' && !DECIMAL_TEXT.test(value)) fail('tampered-row', `${label}的十进制文本被改写。未写入。`);
}

function assertStatement(value: unknown): void {
  if (value === undefined || value === null) fail('missing-entry', '缺少一致性声明。未写入。');
  if (value !== PACKET_DIGEST_STATEMENT) fail('tampered-row', `结论边界被改写。${PACKET_DIGEST_STATEMENT}`);
}

function assertLimits(value: unknown): void {
  const limits = asRecord(value, '结论边界');
  exactKeys(limits, LIMIT_KEYS, '结论边界');
  if (limits.scientificStatus !== SCIENTIFIC_STATUS || limits.approval !== REVIEW_APPROVAL) {
    fail('wrong-version', '科学状态或批准状态被改写。未写入。');
  }
  if (limits.digestDetects !== 'consistency-only' || limits.identityProven !== false || limits.physicalTruthProven !== false) {
    fail('tampered-row', `这份交付不能把内部摘要写成身份或物理真实性证明。${PACKET_DIGEST_STATEMENT}`);
  }
  if (limits.serviceRequired !== false || limits.accountRequired !== false) {
    fail('tampered-row', '本地复核不需要服务或账号。未写入。');
  }
  assertStatement(limits.statement);
}

function assertCounts(counts: Record<string, unknown>, body: Record<string, unknown>): void {
  exactKeys(counts, COUNT_KEYS, '条目数');
  for (const key of COUNT_KEYS) {
    const count = countField(counts[key], key);
    const list = body[key];
    if (!Array.isArray(list) || list.length !== count) fail('missing-entry', `${key}条目丢失或数目不符。未写入。`);
  }
}

function validateBody(body: Record<string, unknown>): void {
  exactKeys(body, BODY_KEYS, '正文');
  if (body.schema !== PACKET_SCHEMA || body.kind !== PACKET_KIND || body.distinctFrom !== PACKET_DISTINCT_FROM) {
    fail('wrong-version', '正文版本不是设计评审交付，或与原生研究包混在一起。未写入。');
  }
  if (body.notNativeResearchPackage !== true) fail('wrong-version', '交付没有标明它不是原生研究包。未写入。');
  assertStatement(body.statement);
  assertLimits(body.limits);
  const original = asRecord(body.original, '原件');
  exactKeys(original, ORIGINAL_KEYS, '原件');
  if (original.designSchema !== DESIGN_SCHEMA || original.frame !== DESIGN_FRAME) {
    fail('wrong-version', '原件的设计版本或坐标系不对。未写入。');
  }
  const headRevisionId = hexField(original.headRevisionId, '最新版本', true);
  const headContent = hexField(original.headContentIdentity, '最新内容身份', true);
  hexField(original.baselineRevisionId, '初版', true);
  if (typeof original.originalId !== 'string' || original.originalId.length === 0 || locatorKind(original.originalId)) {
    fail('missing-entry', '原件身份缺失。未写入。');
  }
  if (typeof original.headLabel !== 'string' || original.headLabel.length === 0) fail('missing-entry', '最新版本标签缺失。未写入。');

  const lineage = rowsOf(body.lineage, LINEAGE_KEYS, '谱系');
  const headLine = lineage.find(row => row.role === 'revision' && row.written === true && row.revisionId === headRevisionId);
  if (!headLine) fail('missing-entry', '谱系缺少最新设计版本。未写入。');
  if (headLine.label !== original.headLabel || headLine.contentIdentity !== headContent) {
    fail('tampered-row', '谱系与最新版本不一致。未写入。');
  }
  if (!lineage.some(row => row.revisionId === original.baselineRevisionId)) fail('missing-entry', '谱系缺少初版。未写入。');
  for (const row of lineage) {
    if (row.role !== 'revision' && row.role !== 'proposal') fail('tampered-row', '谱系角色不能识别。未写入。');
    hexField(row.revisionId, '谱系版本', row.written === true);
    hexField(row.contentIdentity, '谱系内容', row.role === 'revision');
    if (row.written === true && row.role !== 'revision') fail('tampered-row', '未写入的谱系被标成已写入。未写入。');
  }

  const changes = rowsOf(body.changes, CHANGE_KEYS, '变更');
  for (const row of changes) {
    const unit = textField(row.unit, '变更单位');
    if (!isDesignUnit(unit)) fail('wrong-unit', `变更 ${String(row.id)} 的单位不是 m 或 rad。未写入。`);
    finiteOrNull(row.value, '变更数值');
    if (typeof row.value !== 'number') fail('tampered-row', '变更数值缺失。未写入。');
    finiteOrNull(row.previous, '变更前数值');
    hexField(row.revisionId, '变更版本', row.written === true);
  }

  const lock = asRecord(body.lock, '锁');
  exactKeys(lock, LOCK_KEYS, '锁');
  fingerprintOf(lock, '锁');
  if (lock.token !== 'omitted') fail('tampered-row', '锁的密钥必须省略。未写入。');
  boolField(lock.held, '锁');
  if (lock.held === true) {
    if (typeof lock.holderId !== 'string' || lock.holderId.length === 0) fail('missing-entry', '锁的持有者缺失。未写入。');
    hexField(lock.revisionId, '锁绑定的版本', true);
  }

  const conditions = rowsOf(body.conditions, CONDITION_KEYS, '使用条件');
  for (const row of conditions) {
    textField(row.text, '使用条件');
    if (row.kind === 'parameter-constraint' && row.unit !== 'm' && row.unit !== 'rad') {
      fail('wrong-unit', '参数约束的单位不是 m 或 rad。未写入。');
    }
    if (row.kind === 'mass-limit' && row.unit !== 'kg') fail('wrong-unit', '质量门槛的单位不是 kg。未写入。');
  }
  if (!conditions.some(row => row.kind === 'scientific-limit' && String(row.text).includes('unvalidated'))) {
    fail('missing-entry', '使用条件缺少科学状态边界。未写入。');
  }

  const numbers = rowsOf(body.numbers, NUMBER_KEYS, '数值');
  for (const row of numbers) {
    assertUnit(String(row.kind), String(row.source), row.unit, row.status, row.value, `数值 ${String(row.id)}`);
  }

  const evidence = rowsOf(body.evidence, EVIDENCE_KEYS, '证据');
  for (const row of evidence) {
    if (typeof row.boundTo !== 'string' || !BOUND.includes(row.boundTo)) fail('tampered-row', '证据绑定不能识别。未写入。');
    if (row.omitted !== null && (typeof row.omitted !== 'string' || !(OMISSION_KINDS as readonly string[]).includes(row.omitted))) {
      fail('tampered-row', '证据省略标记不能识别。未写入。');
    }
    if (row.omitted !== null && row.ref !== null) fail('tampered-row', '已省略的证据仍带有引用。未写入。');
    if (typeof row.ref === 'string' && locatorKind(row.ref)) fail('tampered-row', '证据引用含有私有路径或外部地址。未写入。');
    hexField(row.contentIdentity, '证据内容身份', false);
  }

  const challenges = rowsOf(body.challenges, CHALLENGE_KEYS, '质疑');
  for (const row of challenges) {
    if (row.adopted !== false) fail('tampered-row', '质疑不能被写成已经采纳的数值。未写入。');
    finiteOrNull(row.leftValue, '质疑');
    finiteOrNull(row.rightValue, '质疑');
  }

  const decisions = rowsOf(body.decisions, DECISION_KEYS, '人工决定');
  if (decisions.length === 0) fail('missing-entry', '缺少人工决定。未写入。');
  for (const row of decisions) {
    if (typeof row.engineerChoice !== 'string' || !ENGINEER.includes(row.engineerChoice)) {
      fail('tampered-row', '人工决定状态不能识别。未写入。');
    }
    hexField(row.revisionId, '决定版本', false);
    hexField(row.parentRevisionId, '决定父版本', false);
  }

  rowsOf(body.unknowns, UNKNOWN_KEYS, '未知项');
  const methods = rowsOf(body.methods, METHOD_KEYS, '核查方法');
  if (!methods.some(row => String(row.method).includes(PACKET_DIGEST_STATEMENT))) {
    fail('missing-entry', '逐项核查方法缺少摘要边界。未写入。');
  }
  const texts = rowsOf(body.texts, TEXT_KEYS, '文字');
  for (const row of texts) {
    if (row.executed !== false) fail('tampered-row', '包内文字不能被标记为已执行。未写入。');
    if (typeof row.role !== 'string' || !TEXT_ROLES.includes(row.role)) fail('tampered-row', '文字角色不能识别。未写入。');
  }
  const geometry = rowsOf(body.geometry, GEOMETRY_KEYS, '几何');
  for (const row of geometry) {
    if (row.license !== 'distribution' || row.bytes !== 'omitted') {
      fail('tampered-row', '缺少分发许可的几何不能进入交付。未写入。');
    }
    hexField(row.contentIdentity, '几何内容身份', true);
    if (typeof row.resultId !== 'string' || locatorKind(row.resultId)) fail('tampered-row', '几何标识不能是路径。未写入。');
  }
  const omissions = rowsOf(body.omissions, OMISSION_KEYS, '省略');
  const seen = new Set<string>();
  for (const row of omissions) {
    if (typeof row.kind !== 'string' || !(OMISSION_KINDS as readonly string[]).includes(row.kind)) {
      fail('missing-entry', '省略种类缺失。未写入。');
    }
    if (seen.has(row.kind)) fail('tampered-row', '省略种类重复。未写入。');
    seen.add(row.kind);
    countField(row.count, '省略');
  }
  for (const kind of OMISSION_KINDS) {
    if (!seen.has(kind)) fail('missing-entry', `省略项缺少 ${kind}。未写入。`);
  }

  const review = asRecord(body.review, '评审');
  exactKeys(review, REVIEW_META_KEYS, '评审');
  if (review.included === true) {
    if (review.schema !== REVIEW_SCHEMA) fail('wrong-version', '评审模式版本不对。未写入。');
    if (typeof review.engineerChoice !== 'string' || !ENGINEER.includes(review.engineerChoice)) {
      fail('tampered-row', '评审决定状态不能识别。未写入。');
    }
  } else if (review.included !== false || review.schema !== null) {
    fail('missing-entry', '评审是否附上不明确。未写入。');
  }
  const checks = asRecord(body.checks, '检查');
  exactKeys(checks, CHECKS_META_KEYS, '检查');
  if (checks.included === true) {
    if (checks.schema !== CHECKS_SCHEMA || checks.massLimitKg !== MASS_LIMIT_KG || checks.massLimitComparison !== MASS_LIMIT_COMPARISON) {
      fail('wrong-version', '检查版本或质量门槛不对。未写入。');
    }
    if (checks.revisionId !== headRevisionId || checks.contentIdentity !== headContent) {
      fail('wrong-version', '检查状态绑定了错误版本。未写入。');
    }
  } else if (checks.included !== false || checks.schema !== null || checks.massLimitKg !== null) {
    fail('missing-entry', '检查是否附上不明确。未写入。');
  }
  assertCounts(asRecord(body.counts, '条目数'), body);
}

export function recheckReviewPacket(bytes: Uint8Array | string, options: RecheckOptions = {}): RecheckReport {
  const started = performance.now();
  const text = decodeBytes(bytes);
  const envelope = parseEnvelope(text);
  exactKeys(envelope, ENVELOPE_KEYS, '交付');
  if (envelope.schema !== PACKET_SCHEMA || envelope.kind !== PACKET_KIND || envelope.distinctFrom !== PACKET_DISTINCT_FROM) {
    fail('wrong-version', '这不是设计评审交付，或与原生研究包混在一起。未写入。');
  }
  assertStatement(envelope.statement);
  const digest = asRecord(envelope.digest, '摘要');
  exactKeys(digest, DIGEST_KEYS, '摘要');
  if (digest.algorithm !== 'sha256' || digest.encoding !== 'utf-8' || digest.canonical !== PACKET_CANONICAL) {
    fail('wrong-version', '摘要算法不是排序键 UTF-8 的 SHA-256。未写入。');
  }
  const embedded = hexField(digest.value, '内置摘要', true);
  const body = asRecord(envelope.body, '正文');
  const recomputed = sha256Utf8(canonicalJson(body));
  if (embedded !== recomputed) {
    fail('digest-mismatch', `内容字节与内置摘要不一致。${PACKET_DIGEST_STATEMENT}未写入。`);
  }
  validateBody(body);
  let externalMatch: boolean | null = null;
  if (options.externalDigest !== undefined) {
    if (!HEX_64.test(options.externalDigest)) {
      fail('external-digest-mismatch', `独立外部摘要无法对照。${PACKET_DIGEST_STATEMENT}`);
    }
    externalMatch = options.externalDigest === recomputed;
    if (!externalMatch) {
      fail('external-digest-mismatch', `独立外部摘要与内容字节不一致。内置摘要即使相符也只说明这份字节自洽，不能证明身份或物理真实性。未写入。`);
    }
  }
  const packet = freezeDeep(envelope) as ReviewPacket;
  return {
    consistent: true,
    identityProven: false,
    physicalTruthProven: false,
    statement: PACKET_DIGEST_STATEMENT,
    digest: recomputed,
    externalDigest: options.externalDigest ?? null,
    externalMatch,
    code: null,
    elapsedMs: performance.now() - started,
    runtime: hostRuntime(),
    packet,
  };
}

function render(packet: ReviewPacket): string {
  const body = packet.body;
  const lines: string[] = [
    '设计评审交付 页 1/1',
    `标识 ${body.schema}`,
    `种类 ${body.kind}`,
    '分开 不是原生研究包 recording_v2，也不是 vehicle-experiment-manifest',
    '结论边界 科学状态 unvalidated；批准 not-approved；质量 ≤ 3 kg',
    `结论边界 ${PACKET_DIGEST_STATEMENT}`,
    `原件 ${body.original.originalId} 坐标系 ${body.original.frame} 当前 ${body.original.headLabel}`,
    `原件版本 ${body.original.headRevisionId}`,
  ];
  for (const row of body.lineage) {
    lines.push(`谱系 ${String(row.label)} ${row.written === true ? '已写入' : '提案未写入'} ${String(row.origin)}`);
  }
  for (const row of body.changes) {
    lines.push(`变更 ${String(row.label)} ${String(row.parameter)} ${String(row.previous)}→${String(row.value)} ${String(row.unit)} ${row.written === true ? '已写入' : '未写入'}`);
  }
  lines.push(`锁 ${body.lock.held === true ? String(body.lock.holderId) : '未持有'} 绑定 ${body.lock.held === true ? '当前版本' : '无'}；密钥已省略`);
  for (const row of body.conditions) {
    if (row.kind === 'parameter-constraint') {
      lines.push(`使用条件 ${String(row.id)} ${String(row.min)}..${String(row.max)} ${String(row.unit)}`);
    } else {
      lines.push(`使用条件 ${String(row.text)}`);
    }
  }
  for (const row of body.numbers) {
    lines.push(`数值 ${String(row.name)} ${String(row.value)} ${String(row.unit)} ${String(row.status)}`);
  }
  for (const row of body.evidence) {
    lines.push(`证据 ${String(row.id)} ${String(row.source)} ${row.ref === null ? `省略 ${String(row.omitted)}` : String(row.ref)}`);
  }
  const omissionText = body.omissions.map(row => `${String(row.kind)} ${String(row.count)}`).join('，');
  lines.push(`证据省略 ${omissionText}`);
  if (body.challenges.length === 0) lines.push('相互质疑 无');
  for (const row of body.challenges) {
    lines.push(`相互质疑 ${String(row.parameter)} ${String(row.leftId)} ${String(row.leftValue)} ${String(row.leftUnit)} / ${String(row.rightId)} ${String(row.rightValue)} ${String(row.rightUnit)} ${String(row.reason)}`);
  }
  for (const row of body.decisions) {
    lines.push(`人工决定 ${String(row.engineerChoice)} ${String(row.kind)} ${String(row.label)} ${String(row.note)}`);
  }
  if (body.unknowns.length === 0) lines.push('未知项 无');
  for (const row of body.unknowns) lines.push(`未知项 ${String(row.status)} ${String(row.item)}`);
  for (const row of body.methods) lines.push(`逐项核查方法 ${String(row.item)} ${String(row.method)}`);
  const open = body.unknowns.map(row => String(row.id));
  const pending = body.decisions.filter(row => row.engineerChoice === 'pending').map(row => String(row.id));
  lines.push(`未决项 ${[...pending, ...open].join('；') || '无'}`);
  lines.push(`未决项 结论边界仍是 unvalidated。${PACKET_DIGEST_STATEMENT}`);
  lines.push(`摘要 sha256 ${packet.digest.value}`);
  lines.push('设计评审交付 页 1/1');
  return lines.join('\n');
}

export function printReviewPacket(packet: ReviewPacket | Uint8Array | string): string {
  const report = typeof packet === 'string' || packet instanceof Uint8Array
    ? recheckReviewPacket(packet)
    : recheckReviewPacket(encodeReviewPacket(packet));
  return render(report.packet);
}

function scriptIds(packet: ReviewPacket): string[] {
  const ids: string[] = [];
  const visit = (value: unknown, id: string | null): void => {
    if (typeof value === 'string') {
      if (SCRIPT_RE.test(value) && id) ids.push(id);
      return;
    }
    if (Array.isArray(value)) {
      for (const item of value) visit(item, id);
      return;
    }
    if (value && typeof value === 'object') {
      const record = value as Record<string, unknown>;
      const next = typeof record.id === 'string' ? record.id : id;
      for (const child of Object.values(record)) visit(child, next);
    }
  };
  visit(packet.body, null);
  return [...new Set(ids)];
}

export function preflightReviewPacket(bytes: Uint8Array | string, working: DesignDocument | null): PreflightReport {
  const beforeHead = working?.headRevisionId ?? null;
  const beforeOriginal = working?.originalId ?? null;
  const report = recheckReviewPacket(bytes);
  if (working && (working.headRevisionId !== beforeHead || working.originalId !== beforeOriginal)) {
    fail('partial-write', '预检不应改写原稿。拒绝局部写入。');
  }
  return {
    schema: PACKET_SCHEMA,
    consistent: true,
    identityProven: false,
    physicalTruthProven: false,
    executed: false,
    openedResources: [],
    originalPreserved: true,
    overwritten: false,
    workingOriginalId: working?.originalId ?? null,
    packetOriginalId: report.packet.body.original.originalId,
    sameOriginal: working ? working.originalId === report.packet.body.original.originalId : false,
    workingHeadRevisionId: working?.headRevisionId ?? null,
    packetHeadRevisionId: report.packet.body.original.headRevisionId,
    scriptLikeText: scriptIds(report.packet),
    statement: PACKET_DIGEST_STATEMENT,
  };
}

export function commitReviewPacket(bytes: Uint8Array, write: (data: Uint8Array) => void, options: RecheckOptions = {}): void {
  if (typeof write !== 'function') fail('partial-write', '没有完整的写入目标。拒绝局部写入。');
  let report: RecheckReport;
  try {
    report = recheckReviewPacket(bytes, options);
  } catch (error) {
    if (error instanceof PacketInputError) {
      fail('partial-write', `拒绝局部写入。未写出任何字节。原因：${error.code}。${PACKET_DIGEST_STATEMENT}`, error.code);
    }
    throw error;
  }
  if (report.consistent !== true || report.identityProven !== false || report.physicalTruthProven !== false) {
    fail('partial-write', '拒绝局部写入。未写出任何字节。');
  }
  const copy = new Uint8Array(bytes.byteLength);
  copy.set(bytes);
  write(copy);
}
