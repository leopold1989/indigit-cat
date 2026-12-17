import {LIP_BODY_ID, LIP_ENGINEERING_BODY_ID, LipRefusal} from './lip-basis.ts';
import type {LipDisplay, LipScalars} from './lip.ts';
import {REAR_LIP_DEFINITION} from './revision-lip.ts';
import {
  DesignInputError,
  acquireLock,
  apply,
  createBaseline,
  displayDegrees,
  displayMillimetres,
  headContentIdentity,
  headRevision,
  metresFromDisplayMillimetres,
  preview,
  radiansFromDisplayDegrees,
  redo,
  releaseLock,
  reopenDocument,
  saveDocument,
  selectRevision,
  undo,
} from './revision.ts';
import type {DesignDocument, DesignParameter, DesignRevision, EditSource, Proposal} from './revision.ts';
import {
  MANUAL_HOLDER_ID,
  MANUAL_LOCK_TOKEN,
  REAR_FEATURE_ID,
  REAR_OWNER,
  REAR_PART_ID,
} from './editor-contract.ts';
import type {
  DesignAcceptance,
  DesignViewport,
  SelectionDetail,
  StudioCameraSnapshot,
  StudioEditorHooks,
  VersionDetail,
} from './editor-contract.ts';
import {EditorPart} from './editor-part.ts';
import type {PartKind} from './editor-part.ts';
import type {DimensionLeader} from './editor-leaders.ts';

export type DesignStore = {
  read(): string | null;
  write(text: string): void;
};

export type BodyIdentity = {
  readonly engineeringBodyId: string;
  readonly displayBodyId?: string;
};

export type DisplayEdit = {
  readonly heightMm?: number;
  readonly spanMm?: number;
  readonly angleDeg?: number;
};

export type DragAxis = 'height' | 'span' | 'angle';

type Draft = {heightM: number; spanM: number; angleRad: number};
type PointerDrag = {axis: DragAxis; start: number; client: number};

const MANUAL_SOURCE: EditSource = Object.freeze({
  origin: 'manual',
  provenance: 'assumed',
  actorId: MANUAL_HOLDER_ID,
  note: '手动编辑高度、跨度或角度。数值为 assumed，不是测量。',
});

const ORIGINAL_DIAGNOSTIC = '已绑定原创车尾安装特征。科学状态 unvalidated。这不是车辆验证。';
const SYNTHETIC_DIAGNOSTIC = '合成夹具 · 离线复核 · 不能代替实车身验收。solverReady=false，科学状态 unvalidated。';
const UNBOUND_DIAGNOSTIC = '尚未绑定原创车身。无原生展示素材时保留此诊断。合成夹具需显式打开，不能代替实车身验收。';
const IDENTITY_DIAGNOSTIC = '原车身份不兼容，已拒绝绑定。当前设计未覆盖。';

export class EditorRefusal extends Error {
  readonly code: 'identity' | 'released' | 'transaction' | 'check';
  constructor(code: 'identity' | 'released' | 'transaction' | 'check', message: string) {
    super(message);
    this.name = 'EditorRefusal';
    this.code = code;
  }
}

export function memoryDesignStore(initial: string | null = null): DesignStore {
  let text = initial;
  return {
    read: () => text,
    write: value => { text = value; },
  };
}

export function baselineRearLipDocument(): DesignDocument {
  return createBaseline({
    originalId: LIP_BODY_ID,
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: [{
      featureId: REAR_FEATURE_ID,
      partId: REAR_PART_ID,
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
      actorId: MANUAL_HOLDER_ID,
      note: '初版尾唇，参数为 assumed 编辑初值，不是测量。',
    },
  });
}

export class DesignEditor {
  private doc: DesignDocument;
  private draft: Draft | null = null;
  private drag: PointerDrag | null = null;
  private acceptance: DesignAcceptance = 'unbound';
  private diagnostic = UNBOUND_DIAGNOSTIC;
  private error: string | null = null;
  private selected = false;
  private activeCheckId: string | null = null;
  private lastKind: PartKind | null = null;
  private disposed = false;
  private readonly selectionListeners = new Set<(detail: SelectionDetail) => void>();
  private readonly versionListeners = new Set<(detail: VersionDetail) => void>();
  private readonly holderId: string;
  private readonly lockToken: string;
  private readonly store: DesignStore;
  private readonly viewport: DesignViewport | null;
  private readonly part: EditorPart;
  private readonly hookApi: StudioEditorHooks = {
    subscribeSelection: listener => this.subscribeSelection(listener),
    subscribeVersion: listener => this.subscribeVersion(listener),
    cameraSnapshot: () => this.cameraSnapshot(),
    chooseCandidate: label => this.chooseCandidate(label),
    applyPreview: proposal => this.applyPreview(proposal),
    jumpToCheck: checkId => this.jumpToCheck(checkId),
  };

  constructor(options: {
    document?: DesignDocument;
    store?: DesignStore;
    viewport?: DesignViewport | null;
    pointerTarget?: EventTarget | null;
    holderId?: string;
    lockToken?: string;
  } = {}) {
    this.doc = options.document ?? baselineRearLipDocument();
    this.store = options.store ?? memoryDesignStore();
    this.viewport = options.viewport ?? null;
    this.holderId = options.holderId ?? MANUAL_HOLDER_ID;
    this.lockToken = options.lockToken ?? MANUAL_LOCK_TOKEN;
    this.part = new EditorPart(this.viewport, options.pointerTarget ?? null, {
      down: event => this.onPointerDown(event),
      move: event => this.onPointerMove(event),
      up: () => this.onPointerUp(),
    });
  }

  get document(): DesignDocument { return this.doc; }
  get acceptanceMode(): DesignAcceptance { return this.acceptance; }
  get diagnosticText(): string { return this.diagnostic; }
  get errorText(): string | null { return this.error; }
  get transactionOpen(): boolean { return this.draft !== null; }
  get selectedFeatureId(): string | null { return this.selected ? REAR_FEATURE_ID : null; }
  get activeCheck(): string | null { return this.activeCheckId; }
  get partOpen(): boolean { return this.part.isOpen; }

  hooks(): StudioEditorHooks { return this.hookApi; }

  lip(): LipDisplay | null { return this.part.current; }

  leaders(): readonly DimensionLeader[] { return this.part.leaders(); }

  listenerCount(): number { return this.part.listenerCount(); }

  subscribeSelection(listener: (detail: SelectionDetail) => void): () => void {
    this.selectionListeners.add(listener);
    return () => this.selectionListeners.delete(listener);
  }

  subscribeVersion(listener: (detail: VersionDetail) => void): () => void {
    this.versionListeners.add(listener);
    return () => this.versionListeners.delete(listener);
  }

  lock(): void {
    this.guard();
    if (this.draft) this.refuse('transaction', '请先提交或取消当前尺寸事务。锁和设计都未改变。');
    const next = acquireLock(this.doc, this.holderId, this.lockToken);
    this.doc = next;
    this.error = null;
  }

  unlock(): void {
    this.guard();
    if (this.draft) this.refuse('transaction', '请先提交或取消当前尺寸事务。锁和设计都未改变。');
    this.doc = releaseLock(this.doc, this.lockToken);
    this.error = null;
  }

  dragBy(axis: DragAxis, delta: number): void {
    const before = saveDocument(this.doc);
    try {
      this.ensureTransaction();
      const live = this.liveScalars();
      if (axis === 'height') this.stageDisplay({heightMm: displayMillimetres(live.heightM) + delta});
      else if (axis === 'span') this.stageDisplay({spanMm: displayMillimetres(live.spanM) + delta});
      else this.stageDisplay({angleDeg: displayDegrees(live.angleRad) + delta});
      this.assertUnchanged(before);
      this.error = null;
    } catch (error) {
      this.fail(error);
    }
  }

  typeDimensions(fields: DisplayEdit): void {
    const before = saveDocument(this.doc);
    try {
      this.stageDisplay(fields);
      this.assertUnchanged(before);
      this.error = null;
    } catch (error) {
      this.fail(error);
    }
  }

  commit(): void {
    this.guard();
    if (!this.draft) return;
    const before = this.doc;
    const draft = this.draft;
    const head = scalarsOf(this.doc);
    const edits: Proposal['edits'][number][] = [];
    if (Math.abs(head.heightM - draft.heightM) > 1e-12) edits.push({featureId: REAR_FEATURE_ID, parameter: 'heightM', value: draft.heightM, unit: 'm'});
    if (Math.abs(head.spanM - draft.spanM) > 1e-12) edits.push({featureId: REAR_FEATURE_ID, parameter: 'spanM', value: draft.spanM, unit: 'm'});
    if (Math.abs(head.angleRad - draft.angleRad) > 1e-12) edits.push({featureId: REAR_FEATURE_ID, parameter: 'angleRad', value: draft.angleRad, unit: 'rad'});
    if (edits.length === 0) {
      this.draft = null;
      this.finishPointer();
      this.syncPart(head);
      return;
    }
    try {
      const next = apply(this.doc, {
        baseRevisionId: headRevision(this.doc).revisionId,
        holderId: this.holderId,
        lockToken: this.lockToken,
        label: this.nextLabel(),
        source: {...MANUAL_SOURCE, actorId: this.holderId},
        edits,
      });
      this.doc = next;
      this.draft = null;
      this.finishPointer();
      this.syncPart(scalarsOf(this.doc));
      this.error = null;
      this.emitVersion();
    } catch (error) {
      this.doc = before;
      this.draft = null;
      this.finishPointer();
      try { this.syncPart(scalarsOf(before)); } catch { /* the mesh stays on the last build that succeeded */ }
      this.fail(error);
    }
  }

  cancel(): void {
    this.guard();
    if (!this.draft) return;
    this.draft = null;
    this.finishPointer();
    if (this.part.isOpen) this.syncPart(scalarsOf(this.doc));
    this.error = null;
    this.emitSelection();
  }

  undo(): void { this.step(document => undo(document, {holderId: this.holderId, lockToken: this.lockToken})); }

  redo(): void { this.step(document => redo(document, {holderId: this.holderId, lockToken: this.lockToken})); }

  saveLocal(): string {
    this.guard();
    const json = saveDocument(this.doc);
    this.store.write(json);
    this.error = null;
    return json;
  }

  reopenLocal(): void {
    const json = this.store.read();
    if (json === null || json.length === 0) {
      this.fail(new DesignInputError('incomplete', '本地没有设计记录。当前设计未改变。'));
    }
    this.reopenText(json);
  }

  reopenText(json: string): void {
    this.guard();
    const before = this.doc;
    const beforeDraft = this.draft;
    let opened: DesignDocument;
    try {
      opened = reopenDocument(json);
    } catch (error) {
      this.doc = before;
      this.draft = beforeDraft;
      this.fail(error);
    }
    if (opened.originalId !== LIP_BODY_ID) {
      this.doc = before;
      this.draft = beforeDraft;
      this.fail(new EditorRefusal('identity', '原车身份与当前设计不兼容。未覆盖当前设计。'));
    }
    this.doc = opened;
    this.draft = null;
    this.finishPointer();
    try {
      if (this.part.isOpen) this.syncPart(scalarsOf(opened));
    } catch (error) {
      this.doc = before;
      this.draft = beforeDraft;
      try { if (this.part.isOpen) this.syncPart(this.scalarsFor(before, beforeDraft)); } catch { /* keep the refusal */ }
      this.fail(error);
    }
    this.error = null;
    this.emitVersion();
    this.emitSelection();
  }

  acceptOriginalBody(identity: BodyIdentity): void {
    this.guard();
    const before = saveDocument(this.doc);
    const engineeringOk = identity.engineeringBodyId === LIP_ENGINEERING_BODY_ID;
    const displayOk = identity.displayBodyId === undefined || identity.displayBodyId === LIP_BODY_ID;
    const documentOk = this.doc.originalId === LIP_BODY_ID;
    if (!engineeringOk || !displayOk || !documentOk) {
      this.diagnostic = IDENTITY_DIAGNOSTIC;
      this.dropVisual(true);
      this.assertUnchanged(before);
      this.fail(new EditorRefusal('identity', IDENTITY_DIAGNOSTIC));
    }
    if (this.acceptance === 'original-body' && this.part.isOpen) {
      this.diagnostic = ORIGINAL_DIAGNOSTIC;
      this.error = null;
      this.selectInstalled();
      return;
    }
    this.lastKind = 'original';
    try {
      this.part.open('original', this.liveScalars());
    } catch (error) {
      this.acceptance = 'unbound';
      this.fail(error);
    }
    this.acceptance = 'original-body';
    this.diagnostic = ORIGINAL_DIAGNOSTIC;
    this.error = null;
    this.assertUnchanged(before);
    this.selectInstalled();
  }

  openSyntheticFixture(): void {
    this.guard();
    const before = saveDocument(this.doc);
    this.lastKind = 'synthetic';
    try {
      this.part.open('synthetic', this.liveScalars());
    } catch (error) {
      this.acceptance = 'unbound';
      this.fail(error);
    }
    this.acceptance = 'synthetic-fixture';
    this.diagnostic = SYNTHETIC_DIAGNOSTIC;
    this.error = null;
    this.assertUnchanged(before);
    this.selectInstalled();
  }

  openPart(): void {
    this.guard();
    if (this.part.isOpen) return;
    if (this.lastKind === 'original') this.acceptOriginalBody({engineeringBodyId: LIP_ENGINEERING_BODY_ID, displayBodyId: LIP_BODY_ID});
    else if (this.lastKind === 'synthetic') this.openSyntheticFixture();
    else this.fail(new EditorRefusal('released', '没有可重新打开的尾唇。当前设计未改变。'));
  }

  closePart(): void {
    if (this.disposed) return;
    this.diagnostic = UNBOUND_DIAGNOSTIC;
    this.dropVisual(false);
  }

  chooseCandidate(label: string): void {
    this.guard();
    if (this.draft) this.fail(new EditorRefusal('transaction', '请先提交或取消当前尺寸事务。当前设计未改变。'));
    const before = this.doc;
    try {
      if (label === 'baseline' || this.doc.revisions.some(revision => revision.label === label)) {
        this.doc = selectRevision(this.doc, label, {holderId: this.holderId, lockToken: this.lockToken});
      } else if (label === 'A' || label === 'B') {
        const heightM = label === 'A' ? 0.025 : 0.04;
        this.doc = apply(this.doc, {
          baseRevisionId: headRevision(this.doc).revisionId,
          holderId: this.holderId,
          lockToken: this.lockToken,
          label,
          source: {
            origin: 'manual',
            provenance: 'assumed',
            actorId: this.holderId,
            note: label === 'A' ? '候选 A 使用演示高度 25 mm。' : '候选 B 使用演示高度 40 mm。',
          },
          edits: [{featureId: REAR_FEATURE_ID, parameter: 'heightM', value: heightM, unit: 'm'}],
        });
      } else if (label === 'C') {
        throw new EditorRefusal('check', '候选 C 需要逐项合成，当前手动模式不自动创建。当前设计未改变。');
      } else {
        throw new DesignInputError('unknown-revision', `没有标签为 ${label} 的版本。未应用任何字段。`);
      }
      if (this.part.isOpen) this.syncPart(scalarsOf(this.doc));
      this.error = null;
      this.emitVersion();
      this.emitSelection();
    } catch (error) {
      this.doc = before;
      if (this.part.isOpen) {
        try { this.syncPart(scalarsOf(before)); } catch { /* mesh follows the last successful build */ }
      }
      this.fail(error);
    }
  }

  applyPreview(proposal: Proposal): DesignRevision {
    this.guard();
    const before = saveDocument(this.doc);
    try {
      const revision = preview(this.doc, proposal);
      this.assertUnchanged(before);
      return revision;
    } catch (error) {
      this.assertUnchanged(before);
      this.fail(error);
    }
  }

  jumpToCheck(checkId: string): void {
    this.guard();
    if (!/^[A-Za-z][A-Za-z0-9._:-]{0,79}$/.test(checkId)) {
      this.fail(new EditorRefusal('check', '检查标识无效。当前设计未改变。'));
    }
    if (!this.part.isOpen) this.fail(new EditorRefusal('released', '没有可定位的尾唇。当前设计未改变。'));
    const before = saveDocument(this.doc);
    this.activeCheckId = checkId;
    this.selectInstalled();
    this.assertUnchanged(before);
  }

  cameraSnapshot(): StudioCameraSnapshot {
    return this.viewport?.cameraSnapshot() ?? this.doc.view.camera ?? {
      x: 5.2, y: -3.4, z: 2.2, targetX: 0.4, targetY: 0, targetZ: 0.7,
    };
  }

  pick(clientX: number, clientY: number): boolean {
    if (!this.part.isOpen || !this.viewport) return false;
    if (!this.viewport.raycast(clientX, clientY, this.part.object)) return false;
    this.selectInstalled();
    return true;
  }

  clearSelection(): void {
    this.selected = false;
    this.activeCheckId = null;
    this.part.highlight(false);
    this.emitSelection();
  }

  snapshot(): {
    acceptance: DesignAcceptance;
    diagnostic: string;
    error: string | null;
    transactionOpen: boolean;
    label: string;
    contentIdentity: string;
    originalId: string;
    scientificStatus: 'unvalidated';
    selectedFeatureId: string | null;
    activeCheckId: string | null;
    listenerCount: number;
    boundToOriginalRear: boolean;
    scalars: LipScalars;
    leaders: readonly DimensionLeader[];
    revisionCount: number;
  } {
    const head = headRevision(this.doc);
    return {
      acceptance: this.acceptance,
      diagnostic: this.diagnostic,
      error: this.error,
      transactionOpen: this.draft !== null,
      label: head.label,
      contentIdentity: head.contentIdentity,
      originalId: this.doc.originalId,
      scientificStatus: this.doc.scientificStatus,
      selectedFeatureId: this.selected ? REAR_FEATURE_ID : null,
      activeCheckId: this.activeCheckId,
      listenerCount: this.part.listenerCount(),
      boundToOriginalRear: this.part.current?.boundToOriginalRear ?? false,
      scalars: this.liveScalars(),
      leaders: this.part.isOpen ? this.part.leaders() : [],
      revisionCount: this.doc.revisions.length,
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.dropVisual(true);
    this.selectionListeners.clear();
    this.versionListeners.clear();
  }

  private stageDisplay(fields: DisplayEdit): void {
    this.ensureTransaction();
    const draft = this.draft;
    if (!draft) return;
    const next: Draft = {
      heightM: fields.heightMm === undefined ? draft.heightM : metresFromDisplayMillimetres(fields.heightMm),
      spanM: fields.spanMm === undefined ? draft.spanM : metresFromDisplayMillimetres(fields.spanMm),
      angleRad: fields.angleDeg === undefined ? draft.angleRad : radiansFromDisplayDegrees(fields.angleDeg),
    };
    this.assertRange('heightM', next.heightM);
    this.assertRange('spanM', next.spanM);
    this.assertRange('angleRad', next.angleRad);
    const scalars: LipScalars = {...scalarsOf(this.doc), ...next};
    this.part.resize(scalars);
    this.draft = next;
    this.emitSelection();
  }

  private ensureTransaction(): void {
    this.guard();
    if (!this.part.isOpen) throw new EditorRefusal('released', '部件已卸载。当前设计未改变。');
    if (this.draft) return;
    this.assertOwnLock();
    const scalars = scalarsOf(this.doc);
    this.draft = {heightM: scalars.heightM, spanM: scalars.spanM, angleRad: scalars.angleRad};
  }

  private assertOwnLock(): void {
    const lock = this.doc.lock;
    if (!lock) throw new DesignInputError('lock-required', '直接拖动和输入尺寸需要手动锁。当前设计未改变。');
    if (lock.holderId !== this.holderId || lock.token !== this.lockToken || lock.revisionId !== this.doc.headRevisionId) {
      throw new DesignInputError('lock-conflict', '锁由其他持有者占用，或不是当前版本。当前设计未改变。');
    }
  }

  private assertRange(name: 'heightM' | 'spanM' | 'angleRad', value: number): void {
    const constraint = REAR_LIP_DEFINITION.parameters[name];
    if (!constraint) throw new DesignInputError('incomplete', `尾唇定义缺少 ${name}。未应用任何字段。`);
    if (value < constraint.min || value > constraint.max) {
      throw new DesignInputError('out-of-range', `参数 ${name} 超出登记范围 [${constraint.min}, ${constraint.max}] ${constraint.unit}。${constraint.explanation} 未应用任何字段。`);
    }
  }

  private step(change: (document: DesignDocument) => DesignDocument): void {
    this.guard();
    if (this.draft) this.fail(new EditorRefusal('transaction', '请先提交或取消当前尺寸事务。当前设计未改变。'));
    const before = this.doc;
    try {
      this.doc = change(before);
      if (this.part.isOpen) this.syncPart(scalarsOf(this.doc));
      this.error = null;
      this.emitVersion();
      this.emitSelection();
    } catch (error) {
      this.doc = before;
      if (this.part.isOpen) {
        try { this.syncPart(scalarsOf(before)); } catch { /* unchanged document */ }
      }
      this.fail(error);
    }
  }

  private syncPart(scalars: LipScalars): void {
    if (!this.part.isOpen) return;
    this.part.resize(scalars);
    if (this.selected) this.part.highlight(true);
  }

  private scalarsFor(document: DesignDocument, draft: Draft | null): LipScalars {
    const base = scalarsOf(document);
    if (!draft) return base;
    return {...base, heightM: draft.heightM, spanM: draft.spanM, angleRad: draft.angleRad};
  }

  private liveScalars(): LipScalars {
    return this.scalarsFor(this.doc, this.draft);
  }

  private selectInstalled(): void {
    this.selected = true;
    this.part.highlight(true);
    this.emitSelection();
  }

  private dropVisual(forgetKind: boolean): void {
    this.draft = null;
    this.finishPointer();
    this.part.close();
    this.selected = false;
    this.acceptance = 'unbound';
    if (forgetKind) this.lastKind = null;
    this.emitSelection();
  }

  private finishPointer(): void {
    this.drag = null;
    this.viewport?.setNavigationEnabled?.(true);
  }

  private onPointerDown(event: Event & {clientX?: number; clientY?: number; altKey?: boolean; shiftKey?: boolean; pointerId?: number}): void {
    if (!this.part.isOpen || !this.viewport) return;
    if (typeof event.clientX !== 'number' || typeof event.clientY !== 'number') return;
    if (!this.viewport.raycast(event.clientX, event.clientY, this.part.object)) return;
    event.preventDefault();
    event.stopPropagation();
    try {
      this.ensureTransaction();
    } catch (error) {
      this.setError(error);
      this.emitSelection();
      return;
    }
    const axis: DragAxis = event.altKey ? 'angle' : event.shiftKey ? 'span' : 'height';
    const live = this.liveScalars();
    const start = axis === 'height' ? displayMillimetres(live.heightM) : axis === 'span' ? displayMillimetres(live.spanM) : displayDegrees(live.angleRad);
    this.drag = {axis, start, client: axis === 'angle' ? event.clientX : event.clientY};
    this.viewport.setNavigationEnabled?.(false);
    const target = event.target;
    if (target && 'setPointerCapture' in target && typeof target.setPointerCapture === 'function' && typeof event.pointerId === 'number') {
      try { target.setPointerCapture(event.pointerId); } catch { /* the canvas may already own the pointer */ }
    }
    this.selectInstalled();
  }

  private onPointerMove(event: Event & {clientX?: number; clientY?: number}): void {
    if (!this.drag || !this.draft) return;
    if (typeof event.clientX !== 'number' || typeof event.clientY !== 'number') return;
    const delta = this.drag.axis === 'angle' ? (event.clientX - this.drag.client) * 0.15 : (this.drag.client - event.clientY) * 0.2;
    const value = this.drag.start + delta;
    try {
      if (this.drag.axis === 'height') this.stageDisplay({heightMm: value});
      else if (this.drag.axis === 'span') this.stageDisplay({spanMm: value});
      else this.stageDisplay({angleDeg: value});
      this.error = null;
    } catch (error) {
      this.setError(error);
    }
  }

  private onPointerUp(): void {
    if (!this.drag) return;
    this.drag = null;
    this.viewport?.setNavigationEnabled?.(true);
  }

  private nextLabel(): string {
    for (let index = 1; index < 1000; index += 1) {
      const label = `e${index}`;
      if (!this.doc.revisions.some(revision => revision.label === label)) return label;
    }
    throw new DesignInputError('illegal-field', '手动版本标签已用尽。未应用任何字段。');
  }

  private emitSelection(): void {
    const detail = this.selectionDetail();
    for (const listener of this.selectionListeners) listener(detail);
  }

  private emitVersion(): void {
    const head = headRevision(this.doc);
    const detail: VersionDetail = {
      label: head.label,
      revisionId: head.revisionId,
      contentIdentity: head.contentIdentity,
      headRevisionId: this.doc.headRevisionId,
      scientificStatus: 'unvalidated',
    };
    for (const listener of this.versionListeners) listener(detail);
  }

  private selectionDetail(): SelectionDetail {
    return {
      featureId: this.selected ? REAR_FEATURE_ID : null,
      partId: this.selected ? REAR_PART_ID : null,
      owner: this.selected ? REAR_OWNER : null,
      boundToOriginalRear: this.selected ? this.part.current?.boundToOriginalRear ?? false : false,
      checkId: this.activeCheckId,
      acceptance: this.acceptance,
    };
  }

  private assertUnchanged(before: string): void {
    if (saveDocument(this.doc) !== before) throw new Error('设计记录在拒绝路径上被改写。');
  }

  private guard(): void {
    if (this.disposed) throw new EditorRefusal('released', '编辑器已关闭。');
  }

  private setError(error: unknown): void {
    this.error = error instanceof Error ? error.message : String(error);
  }

  private refuse(code: EditorRefusal['code'], message: string): never {
    this.fail(new EditorRefusal(code, message));
  }

  private fail(error: unknown): never {
    this.setError(error);
    throw error;
  }
}

function parameter(parameters: Readonly<Record<string, DesignParameter>>, name: string): number {
  const item = parameters[name];
  if (!item) throw new DesignInputError('incomplete', `尾唇缺少参数 ${name}。未应用任何字段。`);
  return item.value;
}

function scalarsOf(document: DesignDocument): LipScalars {
  const feature = headRevision(document).features.find(item => item.featureId === REAR_FEATURE_ID);
  if (!feature) throw new DesignInputError('illegal-field', '当前版本没有尾唇特征。未应用任何字段。');
  return {
    heightM: parameter(feature.parameters, 'heightM'),
    spanM: parameter(feature.parameters, 'spanM'),
    angleRad: parameter(feature.parameters, 'angleRad'),
    filletM: parameter(feature.parameters, 'filletM'),
  };
}

export function contentIdentityOf(document: DesignDocument): string {
  return headContentIdentity(document);
}
