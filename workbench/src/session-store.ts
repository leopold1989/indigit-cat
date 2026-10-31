import {identity, integer, NativeError, object, opaque, sameIdentity} from './native-client.ts';
import type {Identity, NativeRun} from './native-client.ts';

export type SessionRecord = { readonly runId: string; readonly identity: Identity | null; readonly generation: number | null; readonly committedStep: number | null };
type SessionIndex = { readonly version: 1; readonly activeRunId: string | null; readonly records: readonly SessionRecord[] };
export interface SessionStorage { getItem(key: string): string | null; setItem(key: string, value: string): void; }
const KEY = 'vector-native-sessions-v1';

/** Browser stores only run references/boundaries; Python owns all journal bytes. */
export class SessionStore {
  private index: SessionIndex;
  private readonly storage: SessionStorage;
  constructor(storage: SessionStorage) {
    this.storage = storage;
    const raw = storage.getItem(KEY);
    if (raw === null) { this.index = {version: 1, activeRunId: null, records: []}; return; }
    const v = object(JSON.parse(raw));
    if (v.version !== 1 || !Array.isArray(v.records)) throw new NativeError('UnknownSchema', 'Saved native session index has an unsupported version');
    const records = v.records.map((entry: unknown): SessionRecord => {
      const e = object(entry);
      return {runId: opaque(e.runId), identity: e.identity === null ? null : identity(e.identity),
        generation: e.generation === null ? null : integer(e.generation), committedStep: e.committedStep === null ? null : integer(e.committedStep)};
    });
    const activeRunId = v.activeRunId === null ? null : opaque(v.activeRunId);
    if (activeRunId && !records.some(r => r.runId === activeRunId)) throw new NativeError('MissingValue', 'Saved active run is absent');
    this.index = {version: 1, activeRunId, records};
  }
  get activeRunId(): string | null { return this.index.activeRunId; }
  get records(): readonly SessionRecord[] { return this.index.records; }
  clearSelection(): void {
    this.save({version: 1, activeRunId: null, records: this.records});
  }
  select(runId: string): void {
    opaque(runId);
    const records = this.records.some(r => r.runId === runId) ? this.records : [...this.records, {runId, identity: null, generation: null, committedStep: null}];
    this.save({version: 1, activeRunId: runId, records});
  }
  accept(run: NativeRun): void {
    const s = run.job.status, previous = this.records.find(r => r.runId === run.job.runId);
    if (previous?.generation !== null && previous?.generation !== undefined && s?.generation !== previous.generation) throw new NativeError('StaleGeneration', 'Saved native generation differs');
    if (previous?.identity && (!s || !sameIdentity(previous.identity, s.identity))) throw new NativeError('HashMismatch', 'Saved native identity differs');
    if (previous?.committedStep !== null && previous?.committedStep !== undefined && (!s || s.committedStep < previous.committedStep)) throw new NativeError('StaleSequence', 'Saved committed prefix regressed');
    const record = {runId: run.job.runId, identity: s?.identity ?? null, generation: s?.generation ?? null, committedStep: s?.committedStep ?? null};
    this.save({version: 1, activeRunId: run.job.runId, records: [...this.records.filter(r => r.runId !== run.job.runId), record]});
  }
  private save(value: SessionIndex): void { this.storage.setItem(KEY, JSON.stringify(value)); this.index = value; }
}
