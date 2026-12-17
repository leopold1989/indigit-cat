/**
 * Confirms the necessary fragment before anything is sent.
 * Unselected fields stay local. Secret and command fields cannot be confirmed.
 * Unknown cost stays unknown. Preview does not send.
 */

import {
  HOST_FRAGMENT_SCHEMA,
  HOST_SCIENTIFIC_VALIDATION,
  HostBoundaryError,
  freezeDeep,
  hostFail,
  isOpenAddress,
  isPlainRecord,
  isSecretValue,
  keyClass,
  quotedCost,
  unknownCost,
} from './host-contract.ts';
import type {HostConnection, HostCost} from './host-contract.ts';
import type {ParallelConstraint, ParallelLaneId} from './parallel-contract.ts';

const ID_TEXT = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$/;
const MAX_PATHS = 32;
const MAX_DEPTH = 8;
const MAX_TEXT = 2000;

export type HostDraft = Readonly<{
  designVersion: string;
  taskText: string;
  constraints: readonly ParallelConstraint[];
  snapshot: unknown;
}>;

export type HostFragmentSelection = Readonly<{
  paths: readonly string[];
}>;

export type HostConfirmedFragment = Readonly<{
  schema: typeof HOST_FRAGMENT_SCHEMA;
  designVersion: string;
  taskText: string;
  constraints: readonly ParallelConstraint[];
  fields: Readonly<Record<string, unknown>>;
  paths: readonly string[];
  withheldKeys: readonly string[];
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
}>;

export type HostScopePreview = Readonly<{
  schema: typeof HOST_FRAGMENT_SCHEMA;
  designVersion: string;
  paths: readonly string[];
  lanes: readonly ParallelLaneId[];
  phase: 'propose';
  challengeRounds: 1;
  fieldCount: number;
  cost: HostCost;
  confirmed: false;
  sendable: boolean;
  blocked: HostBoundaryError['code'] | null;
  withheldKeys: readonly string[];
  connection: HostConnection;
  realOnlineHost: 'NOT_RUN';
  scientificValidation: typeof HOST_SCIENTIFIC_VALIDATION;
}>;

type Collected = {
  fields: Record<string, unknown>;
  withheldKeys: string[];
  blocked: HostBoundaryError['code'] | null;
};

export function previewScope(
  draft: HostDraft,
  selection: HostFragmentSelection,
  options: Readonly<{connection: HostConnection; lanes: readonly ParallelLaneId[]; costQuote?: unknown}>,
): HostScopePreview {
  const collected = collect(draft, selection, false);
  const paths = cleanPaths(selection);
  return freezeDeep({
    schema: HOST_FRAGMENT_SCHEMA,
    designVersion: typeof draft.designVersion === 'string' ? draft.designVersion : '',
    paths,
    lanes: options.lanes.slice(),
    phase: 'propose',
    challengeRounds: 1,
    fieldCount: paths.length,
    cost: quotedCost(options.costQuote, options.connection),
    confirmed: false,
    sendable: collected.blocked === null && paths.length > 0,
    blocked: collected.blocked,
    withheldKeys: collected.withheldKeys,
    connection: options.connection,
    realOnlineHost: 'NOT_RUN',
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
  });
}

export function confirmFragment(draft: HostDraft, selection: HostFragmentSelection): HostConfirmedFragment {
  const collected = collect(draft, selection, true);
  if (collected.blocked !== null) {
    hostFail(collected.blocked, '该片段不能发送。未发送。');
  }
  const designVersion = requireId(draft.designVersion, '设计版本无效。未发送。');
  const taskText = requireText(draft.taskText, '任务说明无效。未发送。');
  const constraints = requireConstraints(draft.constraints);
  const paths = cleanPaths(selection);
  if (paths.length === 0) hostFail('unconfirmed', '还没有确认要发送的片段。未发送。');
  return freezeDeep({
    schema: HOST_FRAGMENT_SCHEMA,
    designVersion,
    taskText,
    constraints,
    fields: collected.fields,
    paths,
    withheldKeys: collected.withheldKeys,
    scientificValidation: HOST_SCIENTIFIC_VALIDATION,
  });
}

function collect(draft: HostDraft, selection: HostFragmentSelection, strict: boolean): Collected {
  const withheld = new Set<string>();
  const fields: Record<string, unknown> = {};
  let blocked: HostBoundaryError['code'] | null = null;
  const paths = Array.isArray(selection?.paths) ? selection.paths : [];
  if (!isPlainRecord(draft.snapshot) && !Array.isArray(draft.snapshot)) {
    return {fields, withheldKeys: [], blocked: 'unconfirmed'};
  }
  noteWithheld(draft.snapshot, '', withheld);
  for (const path of paths) {
    if (typeof path !== 'string') {
      blocked = blocked ?? 'unconfirmed';
      continue;
    }
    try {
      const parts = splitPath(path);
      const value = readPath(draft.snapshot, parts);
      assertExportable(value, path);
      insertPath(fields, parts, cloneJson(value));
    } catch (error) {
      const code = error instanceof HostBoundaryError ? error.code : 'forbidden-field';
      if (strict) throw error;
      blocked = blocked ?? code;
    }
  }
  if (paths.length === 0) blocked = blocked ?? 'unconfirmed';
  return {fields, withheldKeys: [...withheld], blocked};
}

function noteWithheld(value: unknown, prefix: string, withheld: Set<string>): void {
  if (!isPlainRecord(value)) return;
  for (const key of Object.keys(value)) {
    const kind = keyClass(key);
    if (kind === 'secret' || kind === 'forbidden' || kind === 'pollution') withheld.add(key);
    else noteWithheld(value[key], prefix, withheld);
  }
}

function cleanPaths(selection: HostFragmentSelection): string[] {
  if (!Array.isArray(selection?.paths)) return [];
  return selection.paths.filter((path): path is string => typeof path === 'string' && path.trim() !== '');
}

function splitPath(path: string): string[] {
  const parts = path.split('.');
  if (parts.length === 0 || parts.length > MAX_DEPTH || parts.some(part => part.length === 0)) {
    hostFail('forbidden-field', '片段路径无效。未发送。');
  }
  return parts;
}

function readPath(snapshot: unknown, parts: readonly string[]): unknown {
  let cursor: unknown = snapshot;
  for (const part of parts) {
    const kind = keyClass(part);
    if (kind === 'pollution' || kind === 'forbidden') hostFail('forbidden-field', '片段含有不能发送的字段。未发送。');
    if (kind === 'secret') hostFail('secret-withheld', '秘密不能进入发送片段。未发送。');
    if (!isPlainRecord(cursor) || !Object.hasOwn(cursor, part)) {
      hostFail('unconfirmed', '确认的片段不在快照中。未发送。');
    }
    cursor = cursor[part];
  }
  return cursor;
}

function assertExportable(value: unknown, path: string): void {
  if (value === null || typeof value === 'boolean') return;
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) hostFail('forbidden-field', '片段含有非有限数值。未发送。');
    return;
  }
  if (typeof value === 'string') {
    if (value.length > MAX_TEXT || [...value].some(char => (char.codePointAt(0) ?? 0) < 0x20)) {
      hostFail('forbidden-field', '片段文本不能发送。未发送。');
    }
    if (isSecretValue(value)) hostFail('secret-withheld', '秘密不能进入发送片段。未发送。');
    if (isOpenAddress(value)) hostFail('forbidden-field', '片段不能携带任意地址。未发送。');
    if (path.length > MAX_TEXT) hostFail('forbidden-field', '片段路径过长。未发送。');
    return;
  }
  if (Array.isArray(value)) {
    if (value.length > MAX_PATHS) hostFail('forbidden-field', '片段列表过长。未发送。');
    for (const item of value) assertExportable(item, path);
    return;
  }
  if (isPlainRecord(value)) {
    const keys = Object.keys(value);
    if (keys.length > MAX_PATHS) hostFail('forbidden-field', '片段字段过多。未发送。');
    for (const key of keys) {
      const kind = keyClass(key);
      if (kind === 'secret') hostFail('secret-withheld', '秘密不能进入发送片段。未发送。');
      if (kind !== 'ok') hostFail('forbidden-field', '片段含有不能发送的字段。未发送。');
      assertExportable(value[key], `${path}.${key}`);
    }
    return;
  }
  hostFail('forbidden-field', '片段含有不能编码的值。未发送。');
}

function insertPath(root: Record<string, unknown>, parts: readonly string[], value: unknown): void {
  let cursor = root;
  for (let index = 0; index < parts.length - 1; index += 1) {
    const part = parts[index];
    if (part === undefined) hostFail('forbidden-field', '片段路径无效。未发送。');
    const existing = cursor[part];
    if (existing === undefined) {
      const next: Record<string, unknown> = {};
      cursor[part] = next;
      cursor = next;
    } else if (isPlainRecord(existing)) {
      cursor = existing;
    } else {
      hostFail('forbidden-field', '片段路径冲突。未发送。');
    }
  }
  const leaf = parts[parts.length - 1];
  if (leaf === undefined || Object.hasOwn(cursor, leaf)) hostFail('forbidden-field', '片段路径冲突。未发送。');
  cursor[leaf] = value;
}

function cloneJson(value: unknown): unknown {
  return JSON.parse(JSON.stringify(value));
}

function requireId(value: unknown, message: string): string {
  if (typeof value !== 'string' || !ID_TEXT.test(value)) hostFail('unconfirmed', message);
  return value;
}

function requireText(value: unknown, message: string): string {
  if (typeof value !== 'string' || value.trim() === '' || value.length > MAX_TEXT) hostFail('unconfirmed', message);
  if ([...value].some(char => (char.codePointAt(0) ?? 0) < 0x20)) hostFail('forbidden-field', '任务说明含有控制字符。未发送。');
  if (isSecretValue(value) || isOpenAddress(value)) hostFail('secret-withheld', '任务说明含有不能发送的秘密或地址。未发送。');
  return value;
}

function requireConstraints(value: unknown): ParallelConstraint[] {
  if (!Array.isArray(value) || value.length === 0 || value.length > MAX_PATHS) {
    hostFail('unconfirmed', '约束无效。未发送。');
  }
  const constraints: ParallelConstraint[] = [];
  for (const item of value) {
    if (!isPlainRecord(item)) hostFail('unconfirmed', '约束无效。未发送。');
    const id = item.id;
    const statement = item.statement;
    if (typeof id !== 'string' || !ID_TEXT.test(id)) hostFail('unconfirmed', '约束编号无效。未发送。');
    if (typeof statement !== 'string' || statement.trim() === '' || statement.length > 500) {
      hostFail('unconfirmed', '约束说明无效。未发送。');
    }
    if (isSecretValue(statement) || isOpenAddress(statement)) hostFail('secret-withheld', '约束含有不能发送的秘密或地址。未发送。');
    const extra = Object.keys(item).filter(key => key !== 'id' && key !== 'statement');
    if (extra.length > 0) hostFail('forbidden-field', '约束含有不能发送的字段。未发送。');
    constraints.push({id, statement});
  }
  return constraints;
}
