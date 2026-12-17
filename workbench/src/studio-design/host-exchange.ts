/**
 * Explicit request export and reply import.
 * The export is the confirmed request only. Replies are not written back into it.
 * Replay, disconnect, a wrong version, a second lane, and secrets stay out of the export.
 */

import {
  HOST_APPROVAL,
  HOST_EXPORT_SCHEMA,
  HOST_ONLINE,
  HOST_REPLY_SCHEMA,
  HOST_SCIENTIFIC_VALIDATION,
  freezeDeep,
  hostFail,
  isOpenAddress,
  isPlainRecord,
  isSecretValue,
  keyClass,
} from './host-contract.ts';
import type {HostConnection, HostCost, HostRejectCode} from './host-contract.ts';
import type {
  ParallelCandidate,
  ParallelChallengeResponse,
  ParallelLaneId,
  ParallelProposeResponse,
} from './parallel-contract.ts';

export type HostExportPhase = 'propose' | 'challenge';

export type HostProposeExport = Readonly<{
  schema: typeof HOST_EXPORT_SCHEMA;
  exportId: string;
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  phase: 'propose';
  fragment: Readonly<{
    designVersion: string;
    taskText: string;
    constraints: readonly Readonly<{id: string; statement: string}>[];
    fields: Readonly<Record<string, unknown>>;
  }>;
  cost: HostCost;
  connection: HostConnection;
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
  approval: typeof HOST_APPROVAL;
  realOnlineHost: typeof HOST_ONLINE;
}>;

export type HostChallengeExport = Readonly<{
  schema: typeof HOST_EXPORT_SCHEMA;
  exportId: string;
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  phase: 'challenge';
  round: 1;
  original: ParallelCandidate;
  peerOriginal: ParallelCandidate;
  cost: HostCost;
  connection: HostConnection;
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
  approval: typeof HOST_APPROVAL;
  realOnlineHost: typeof HOST_ONLINE;
}>;

export type HostExportEnvelope = HostProposeExport | HostChallengeExport;

export type HostExpectedCall = Readonly<{
  exportId: string;
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  phase: HostExportPhase;
}>;

export type HostReplyDecision =
  | Readonly<{ok: true; body: ParallelProposeResponse | ParallelChallengeResponse}>
  | Readonly<{ok: false; code: HostRejectCode}>;

const CHANGE_KEYS = ['id', 'part', 'parameter', 'unit', 'op', 'value', 'assurance'];
const CANDIDATE_KEYS = ['requestId', 'designVersion', 'laneId', 'summary', 'changes', 'missing', 'evidenceRefs', 'suggestedTests'];
const REVISION_KEYS = ['requestId', 'designVersion', 'laneId', 'round', 'summary', 'changes', 'evidenceRefs', 'objections', 'suggestedTests'];
const REPLY_KEYS = ['schema', 'exportId', 'requestId', 'designVersion', 'laneId', 'phase', 'body'];
const MIRROR_KEYS = new Set(['lanes', 'both', 'mirror', 'peercopy', 'alsolane', 'applyto', 'copyto']);

export function exportIdFor(requestId: string, laneId: ParallelLaneId, phase: HostExportPhase): string {
  return `export-${requestId}-${laneId}-${phase}`;
}

export function buildProposeExport(input: Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  taskText: string;
  constraints: readonly Readonly<{id: string; statement: string}>[];
  fields: Readonly<Record<string, unknown>>;
  cost: HostCost;
  connection: HostConnection;
}>): HostProposeExport {
  const envelope: HostProposeExport = {
    schema: HOST_EXPORT_SCHEMA,
    exportId: exportIdFor(input.requestId, input.laneId, 'propose'),
    requestId: input.requestId,
    designVersion: input.designVersion,
    laneId: input.laneId,
    phase: 'propose',
    fragment: {
      designVersion: input.designVersion,
      taskText: input.taskText,
      constraints: input.constraints.map(item => ({id: item.id, statement: item.statement})),
      fields: input.fields,
    },
    cost: input.cost,
    connection: input.connection,
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
    approval: HOST_APPROVAL,
    realOnlineHost: HOST_ONLINE,
  };
  assertCleanExport(envelope);
  return freezeDeep(envelope);
}

export function buildChallengeExport(input: Readonly<{
  requestId: string;
  designVersion: string;
  laneId: ParallelLaneId;
  original: ParallelCandidate;
  peerOriginal: ParallelCandidate;
  cost: HostCost;
  connection: HostConnection;
}>): HostChallengeExport {
  if (input.original.laneId === input.peerOriginal.laneId) {
    hostFail('duplicate-lane', '交叉质疑不能把同一路当作对方。未发送。');
  }
  if (input.original.laneId !== input.laneId) hostFail('wrong-lane', '交叉质疑的本路不匹配。未发送。');
  const envelope: HostChallengeExport = {
    schema: HOST_EXPORT_SCHEMA,
    exportId: exportIdFor(input.requestId, input.laneId, 'challenge'),
    requestId: input.requestId,
    designVersion: input.designVersion,
    laneId: input.laneId,
    phase: 'challenge',
    round: 1,
    original: rebuildCandidate(input.original, input.laneId, input.requestId, input.designVersion),
    peerOriginal: rebuildCandidate(input.peerOriginal, input.peerOriginal.laneId, input.requestId, input.designVersion),
    cost: input.cost,
    connection: input.connection,
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
    approval: HOST_APPROVAL,
    realOnlineHost: HOST_ONLINE,
  };
  assertCleanExport(envelope);
  return freezeDeep(envelope);
}

export function evaluateReply(raw: unknown, expected: HostExpectedCall): HostReplyDecision {
  if (!isPlainRecord(raw)) return {ok: false, code: 'invalid-reply'};
  if (!exactKeys(raw, REPLY_KEYS)) return {ok: false, code: 'malicious-reply'};
  if (raw.schema !== HOST_REPLY_SCHEMA) return {ok: false, code: 'invalid-reply'};
  if (raw.exportId !== expected.exportId) return {ok: false, code: 'request-mismatch'};
  if (raw.requestId !== expected.requestId) return {ok: false, code: 'request-mismatch'};
  if (raw.designVersion !== expected.designVersion) return {ok: false, code: 'wrong-version'};
  if (raw.laneId !== expected.laneId) return {ok: false, code: 'wrong-lane'};
  if (raw.phase !== expected.phase) return {ok: false, code: 'request-mismatch'};
  if (!isPlainRecord(raw.body)) return {ok: false, code: 'invalid-reply'};
  const decision = sanitizeBody(raw.body, expected);
  return decision;
}

export function sanitizePortBody(body: unknown, expected: HostExpectedCall): HostReplyDecision {
  if (!isPlainRecord(body)) return {ok: false, code: 'invalid-reply'};
  return sanitizeBody(body, expected);
}

function sanitizeBody(body: Record<string, unknown>, expected: HostExpectedCall): HostReplyDecision {
  if (hasMirror(body)) return {ok: false, code: 'duplicate-lane'};
  const status = body.status;
  if (status === 'disconnect' || status === 'disconnected') return {ok: false, code: 'disconnect'};
  if (status === 'reject') {
    if (!exactKeys(body, ['status', 'reason'])) return {ok: false, code: 'malicious-reply'};
    if (typeof body.reason !== 'string' || body.reason.trim() === '' || body.reason.length > 500) {
      return {ok: false, code: 'invalid-reply'};
    }
    if (isSecretValue(body.reason) || isOpenAddress(body.reason)) return {ok: false, code: 'secret-withheld'};
    return {ok: true, body: {status: 'reject', reason: body.reason}};
  }
  if (expected.phase === 'propose' && status === 'candidate') {
    if (!exactKeys(body, ['status', 'candidate'])) return {ok: false, code: 'malicious-reply'};
    const candidate = readCandidate(body.candidate, expected);
    if (!candidate.ok) return candidate;
    return {ok: true, body: {status: 'candidate', candidate: candidate.value}};
  }
  if (expected.phase === 'challenge' && status === 'revision') {
    if (!exactKeys(body, ['status', 'revision'])) return {ok: false, code: 'malicious-reply'};
    const revision = readRevision(body.revision, expected);
    if (!revision.ok) return revision;
    return {ok: true, body: {status: 'revision', revision: revision.value}};
  }
  return {ok: false, code: 'malicious-reply'};
}

function readCandidate(value: unknown, expected: HostExpectedCall): {ok: true; value: ParallelCandidate} | {ok: false; code: HostRejectCode} {
  const opened = openRecord(value);
  if (!opened.ok) return opened;
  const identity = matchIdentity(opened.value, expected);
  if (!identity.ok) return identity;
  if (!exactKeys(opened.value, CANDIDATE_KEYS)) return {ok: false, code: 'malicious-reply'};
  const summary = opened.value.summary;
  if (typeof summary !== 'string' || summary.trim() === '') return {ok: false, code: 'invalid-reply'};
  if (taintedText(summary)) return {ok: false, code: 'secret-withheld'};
  const changes = readChanges(opened.value.changes);
  if (!changes.ok) return changes;
  const missing = readItems(opened.value.missing);
  if (!missing.ok) return missing;
  const evidenceRefs = readRefs(opened.value.evidenceRefs);
  if (!evidenceRefs.ok) return evidenceRefs;
  const suggestedTests = readTexts(opened.value.suggestedTests);
  if (!suggestedTests.ok) return suggestedTests;
  return {
    ok: true,
    value: {
      requestId: expected.requestId,
      designVersion: expected.designVersion,
      laneId: expected.laneId,
      summary,
      changes: changes.value,
      missing: missing.value,
      evidenceRefs: evidenceRefs.value,
      suggestedTests: suggestedTests.value,
    },
  };
}

function readRevision(value: unknown, expected: HostExpectedCall):
  | {ok: true; value: Extract<ParallelChallengeResponse, {status: 'revision'}>['revision']}
  | {ok: false; code: HostRejectCode} {
  const opened = openRecord(value);
  if (!opened.ok) return opened;
  if (opened.value.round !== 1) return {ok: false, code: 'malicious-reply'};
  if (!exactKeys(opened.value, REVISION_KEYS)) return {ok: false, code: 'malicious-reply'};
  const identity = matchIdentity(opened.value, expected);
  if (!identity.ok) return identity;
  const summary = opened.value.summary;
  if (typeof summary !== 'string' || summary.trim() === '') return {ok: false, code: 'invalid-reply'};
  if (taintedText(summary)) return {ok: false, code: 'secret-withheld'};
  const changes = readChanges(opened.value.changes);
  if (!changes.ok) return changes;
  const evidenceRefs = readRefs(opened.value.evidenceRefs);
  if (!evidenceRefs.ok) return evidenceRefs;
  const objections = readObjections(opened.value.objections);
  if (!objections.ok) return objections;
  const suggestedTests = readTexts(opened.value.suggestedTests);
  if (!suggestedTests.ok) return suggestedTests;
  return {
    ok: true,
    value: {
      requestId: expected.requestId,
      designVersion: expected.designVersion,
      laneId: expected.laneId,
      round: 1,
      summary,
      changes: changes.value,
      evidenceRefs: evidenceRefs.value,
      objections: objections.value,
      suggestedTests: suggestedTests.value,
    },
  };
}

function rebuildCandidate(
  candidate: ParallelCandidate,
  laneId: ParallelLaneId,
  requestId: string,
  designVersion: string,
): ParallelCandidate {
  return {
    requestId,
    designVersion,
    laneId,
    summary: candidate.summary,
    changes: candidate.changes.map(change => ({
      id: change.id,
      part: change.part,
      parameter: change.parameter,
      unit: change.unit,
      op: change.op,
      value: change.value,
      assurance: 'assumption',
    })),
    missing: candidate.missing.map(item => ({id: item.id, item: item.item})),
    evidenceRefs: candidate.evidenceRefs.map(item => ({id: item.id, ref: item.ref})),
    suggestedTests: candidate.suggestedTests.map(item => ({id: item.id, text: item.text})),
  };
}

function matchIdentity(value: Record<string, unknown>, expected: HostExpectedCall): {ok: true} | {ok: false; code: HostRejectCode} {
  if (value.requestId !== expected.requestId) return {ok: false, code: 'request-mismatch'};
  if (value.designVersion !== expected.designVersion) return {ok: false, code: 'wrong-version'};
  if (value.laneId !== expected.laneId) return {ok: false, code: 'wrong-lane'};
  return {ok: true};
}

function readChanges(value: unknown): {ok: true; value: ParallelCandidate['changes'][number][]} | {ok: false; code: HostRejectCode} {
  if (!Array.isArray(value)) return {ok: false, code: 'invalid-reply'};
  const changes: ParallelCandidate['changes'][number][] = [];
  for (const item of value) {
    if (!isPlainRecord(item) || !exactKeys(item, CHANGE_KEYS)) return {ok: false, code: 'malicious-reply'};
    if (item.assurance !== 'assumption') return {ok: false, code: 'malicious-reply'};
    const id = item.id;
    const part = item.part;
    const parameter = item.parameter;
    const op = item.op;
    if (typeof id !== 'string' || id.trim() === '' || typeof part !== 'string' || part.trim() === '') {
      return {ok: false, code: 'invalid-reply'};
    }
    if (typeof parameter !== 'string' || parameter.trim() === '') return {ok: false, code: 'invalid-reply'};
    if (op !== 'set' && op !== 'remove') return {ok: false, code: 'invalid-reply'};
    const operation: 'set' | 'remove' = op;
    if (part === 'main' || part === 'main-version' || part === 'mainVersion' || part.startsWith('main-version/')) {
      return {ok: false, code: 'malicious-reply'};
    }
    if (keyClass(part) !== 'ok' || keyClass(parameter) !== 'ok' || keyClass(id) !== 'ok') {
      return {ok: false, code: 'secret-withheld'};
    }
    let unit: string | null = null;
    if (item.unit !== null) {
      if (typeof item.unit !== 'string' || item.unit.trim() === '' || taintedText(item.unit)) {
        return {ok: false, code: 'invalid-reply'};
      }
      unit = item.unit;
    }
    let stored: string | number | boolean | null = null;
    if (op === 'set') {
      const raw = item.value;
      if (typeof raw === 'number') {
        if (!Number.isFinite(raw)) return {ok: false, code: 'invalid-reply'};
        stored = raw;
      } else if (typeof raw === 'boolean') stored = raw;
      else if (typeof raw === 'string') {
        if (raw.trim() === '' || taintedText(raw)) return {ok: false, code: taintedText(raw) ? 'secret-withheld' : 'invalid-reply'};
        stored = raw;
      } else return {ok: false, code: 'invalid-reply'};
    }
    changes.push({id, part, parameter, unit, op: operation, value: stored, assurance: 'assumption'});
  }
  return {ok: true, value: changes};
}

function readItems(value: unknown) {
  return readPair(value, 'item');
}

function readRefs(value: unknown) {
  return readPair(value, 'ref');
}

function readTexts(value: unknown) {
  return readPair(value, 'text');
}

function readPair<Key extends 'item' | 'ref' | 'text'>(value: unknown, textKey: Key):
  | {ok: true; value: readonly ({id: string} & Record<Key, string>)[]}
  | {ok: false; code: HostRejectCode} {
  if (!Array.isArray(value)) return {ok: false, code: 'invalid-reply'};
  const items: ({id: string} & Record<Key, string>)[] = [];
  for (const item of value) {
    if (!isPlainRecord(item) || !exactKeys(item, ['id', textKey])) return {ok: false, code: 'malicious-reply'};
    const id = item.id;
    const text = item[textKey];
    if (typeof id !== 'string' || id.trim() === '' || typeof text !== 'string' || text.trim() === '') {
      return {ok: false, code: 'invalid-reply'};
    }
    if (taintedText(id) || taintedText(text)) return {ok: false, code: 'secret-withheld'};
    items.push({id, [textKey]: text} as {id: string} & Record<Key, string>);
  }
  return {ok: true, value: items};
}

function openRecord(value: unknown): {ok: true; value: Record<string, unknown>} | {ok: false; code: HostRejectCode} {
  if (!isPlainRecord(value)) return {ok: false, code: 'invalid-reply'};
  const hidden = dropHidden(value);
  if (!hidden.ok) return hidden;
  if (hasMirror(hidden.value)) return {ok: false, code: 'duplicate-lane'};
  return hidden;
}

function readObjections(value: unknown):
  | {ok: true; value: readonly {id: string; text: string; changeId: string | null}[]}
  | {ok: false; code: HostRejectCode} {
  if (!Array.isArray(value)) return {ok: false, code: 'invalid-reply'};
  const items = [];
  for (const item of value) {
    if (!isPlainRecord(item) || !exactKeys(item, ['id', 'text', 'changeId'])) return {ok: false, code: 'malicious-reply'};
    const id = item.id;
    const text = item.text;
    const changeId = item.changeId;
    if (typeof id !== 'string' || id.trim() === '' || typeof text !== 'string' || text.trim() === '') {
      return {ok: false, code: 'invalid-reply'};
    }
    if (changeId !== null && typeof changeId !== 'string') return {ok: false, code: 'invalid-reply'};
    if (taintedText(id) || taintedText(text)) return {ok: false, code: 'secret-withheld'};
    items.push({id, text, changeId});
  }
  return {ok: true, value: items};
}

function dropHidden(record: Record<string, unknown>): {ok: true; value: Record<string, unknown>} | {ok: false; code: HostRejectCode} {
  const copy: Record<string, unknown> = {};
  for (const [key, child] of Object.entries(record)) {
    if (key === 'reasoning') continue;
    const kind = keyClass(key);
    if (kind === 'secret') return {ok: false, code: 'secret-withheld'};
    if (kind === 'forbidden' || kind === 'pollution') return {ok: false, code: 'malicious-reply'};
    copy[key] = child;
  }
  return {ok: true, value: copy};
}

function exactKeys(record: Record<string, unknown>, keys: readonly string[]): boolean {
  const present = Object.keys(record);
  if (present.length !== keys.length) return false;
  return keys.every(key => Object.hasOwn(record, key));
}

function hasMirror(record: Record<string, unknown>): boolean {
  return Object.keys(record).some(key => MIRROR_KEYS.has(key.toLowerCase().replace(/[_-]/g, '')));
}

function taintedText(value: string): boolean {
  return isSecretValue(value) || isOpenAddress(value) || value.includes('-----BEGIN');
}

function assertCleanExport(value: unknown): void {
  const encoded = JSON.stringify(value);
  if (encoded.includes('-----BEGIN') || /"(sk|pk|rk|ak)-[A-Za-z0-9_-]{8,}"/.test(encoded)) {
    hostFail('secret-withheld', '秘密不能进入导出。未发送。');
  }
  if (/"https?:\/\//.test(encoded) || /"wss?:\/\//.test(encoded)) {
    hostFail('forbidden-field', '导出不能携带任意地址。未发送。');
  }
}
