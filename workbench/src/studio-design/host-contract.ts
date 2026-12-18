/**
 * Replaceable host boundary for studio design tasks.
 * Offline development does not use a private key or a paid call.
 * This module does not pin a vendor, a model name, or a reasoning tier.
 * A real online host call is never reported as passed.
 */

import type {ParallelLaneId} from './parallel-contract.ts';

export const HOST_SCHEMA = 'studio-design-host-1' as const;
export const HOST_EXPORT_SCHEMA = 'studio-design-host-export-1' as const;
export const HOST_REPLY_SCHEMA = 'studio-design-host-reply-1' as const;
export const HOST_FRAGMENT_SCHEMA = 'studio-design-host-fragment-1' as const;
export const HOST_SCIENTIFIC_VALIDATION = 'unvalidated' as const;
export const HOST_APPROVAL = 'not-approved' as const;
export const HOST_ONLINE = 'NOT_RUN' as const;

export const HOST_REJECT_CODES = [
  'disconnected',
  'refused',
  'unconfirmed',
  'secret-withheld',
  'forbidden-field',
  'malicious-reply',
  'replay',
  'disconnect',
  'wrong-version',
  'request-mismatch',
  'wrong-lane',
  'cancelled',
  'duplicate-lane',
  'online-not-run',
  'not-ready',
  'invalid-reply',
] as const;

export type HostRejectCode = (typeof HOST_REJECT_CODES)[number];

export class HostBoundaryError extends Error {
  readonly code: HostRejectCode;

  constructor(code: HostRejectCode, message: string) {
    super(message);
    this.name = 'HostBoundaryError';
    this.code = code;
  }
}

export type HostConnection = 'offline-demo' | 'disconnected' | 'authorized-port' | 'exchange';

export type HostPermission = 'offline-demo' | 'authorized' | 'exchange' | 'disconnected' | 'refused' | 'absent';

export type HostReadiness =
  | 'ready'
  | 'running'
  | 'complete'
  | 'rejected'
  | 'failed'
  | 'cancelled'
  | 'absent'
  | 'disconnected'
  | 'refused';

export type HostCapability = 'propose' | 'challenge';

export type HostCost =
  | Readonly<{known: false; amount: null; currency: null; source: 'unknown'}>
  | Readonly<{known: true; amount: number; currency: string; source: 'caller-declared'}>;

export const HOST_COST_UNKNOWN: HostCost = Object.freeze({
  known: false,
  amount: null,
  currency: null,
  source: 'unknown',
});

export type HostSnapshot = Readonly<Record<string, unknown>>;

const SECRET_KEYS = new Set([
  'apikey',
  'token',
  'secret',
  'password',
  'passwd',
  'authorization',
  'privatekey',
  'credential',
  'credentials',
  'bearer',
  'accesskey',
  'secretkey',
  'sessiontoken',
  'refreshtoken',
  'clientsecret',
  'signingkey',
]);

const FORBIDDEN_KEYS = new Set([
  'exec',
  'command',
  'script',
  'eval',
  'shell',
  'spawn',
  'childprocess',
  'proxy',
  'endpoint',
  'baseurl',
  'callbackurl',
  'fetch',
  'writefile',
  'oldlab',
  'mcplab',
  'vendor',
  'model',
  'modelname',
  'reasoning',
  'reasoningtier',
  'reasoningeffort',
  'url',
  'href',
  'websocket',
  'function',
]);

const POLLUTION_KEYS = new Set(['__proto__', 'constructor', 'prototype']);

export function hostFail(code: HostRejectCode, message: string): never {
  throw new HostBoundaryError(code, message);
}

export function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function canonicalKey(key: string): string {
  return key.toLowerCase().replace(/[_-]/g, '');
}

export function keyClass(key: string): 'secret' | 'forbidden' | 'pollution' | 'ok' {
  if (POLLUTION_KEYS.has(key)) return 'pollution';
  const name = canonicalKey(key);
  if (SECRET_KEYS.has(name)) return 'secret';
  if (FORBIDDEN_KEYS.has(name)) return 'forbidden';
  return 'ok';
}

export function isSecretValue(value: string): boolean {
  if (value.includes('-----BEGIN')) return true;
  if (/^(sk|pk|rk|ak)-[A-Za-z0-9_-]{8,}$/.test(value)) return true;
  if (/^Bearer\s+\S+/i.test(value)) return true;
  if (/^AKIA[0-9A-Z]{16}$/.test(value)) return true;
  return false;
}

export function isOpenAddress(value: string): boolean {
  return /^[a-z][a-z0-9+.-]*:\/\//i.test(value) || /^wss?:\/\//i.test(value);
}

export function freezeDeep<T>(value: T): T {
  if (value === null || typeof value !== 'object' || Object.isFrozen(value)) return value;
  for (const child of Object.values(value)) freezeDeep(child);
  return Object.freeze(value);
}

export function unknownCost(): HostCost {
  return HOST_COST_UNKNOWN;
}

export function quotedCost(quote: unknown, connection: HostConnection): HostCost {
  if (connection !== 'authorized-port' || !isPlainRecord(quote)) return HOST_COST_UNKNOWN;
  const amount = quote.amount;
  const currency = quote.currency;
  if (typeof amount !== 'number' || !Number.isFinite(amount) || amount < 0) return HOST_COST_UNKNOWN;
  if (typeof currency !== 'string' || !/^[A-Z]{3}$/.test(currency)) return HOST_COST_UNKNOWN;
  return Object.freeze({known: true, amount, currency, source: 'caller-declared'});
}

export function assertLaneId(value: unknown): ParallelLaneId {
  if (value !== 'lane-1' && value !== 'lane-2') hostFail('wrong-lane', '分路标识不匹配。未发送。');
  return value;
}
