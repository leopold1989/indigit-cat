/**
 * Independent compare module for G11 to wire.
 * Fills #studio-mount-compare and #studio-mount-candidates.
 * Does not import connect.ts, does not call chooseCandidate, and does not write the design document.
 *
 *   createCompareReview({ root: document, hooks: editor.hooks(), reducedMotion })
 *
 * Original, A, B, and synthesized C share one camera, scale, orientation, section plane, and clip range.
 * Side-by-side only moves the split. Overlay keeps both meshes in the same design coordinates.
 */

import {STUDIO_MOUNTS, navigationDamping} from './editor-contract.ts';
import type {SelectionDetail, StudioCameraSnapshot, VersionDetail} from './editor-contract.ts';
import {CompareScene} from './compare-scene.ts';
import type {PaneSnapshot} from './compare-scene.ts';
import {
  COMPARE_LAYOUTS,
  COMPARE_SCHEMA,
  COMPARE_SCIENTIFIC_STATUS,
  COMPARE_SLOTS,
  clampSplit,
  diffSlots,
  evidenceChange,
  splitFromPointer,
  splitRatio,
  visualAcceptance,
  walkReviewItems,
} from './compare-diff.ts';
import type {
  CompareAnomaly,
  CompareLayout,
  CompareMeasures,
  CompareSlot,
  CompareSlotId,
  CompareViewState,
  EvidenceRow,
  VisualAcceptance,
} from './compare-diff.ts';
import {CompareRefusal, defaultCompareView, normalizeView, viewFromSnapshot} from './compare-diff.ts';
import type {ChecksReport} from './checks.ts';
import type {ReviewComparison, ReviewProposal} from './review.ts';

export {
  COMPARE_INTERFACE_NOTES,
  COMPARE_LAYOUTS,
  COMPARE_SCHEMA,
  COMPARE_SCIENTIFIC_STATUS,
  COMPARE_SLOTS,
  NEXT_EVIDENCE,
  CompareRefusal,
  defaultCompareView,
  diffSlots,
  evidenceChange,
  exactMassDelta,
  geometryResidualM,
  slotFromRevision,
  visualAcceptance,
  walkReviewItems,
} from './compare-diff.ts';
export type {
  CompareAnomaly,
  CompareBinding,
  CompareLayout,
  CompareMeasures,
  CompareSlot,
  CompareSlotId,
  CompareViewState,
  EvidenceRow,
  MeasureDelta,
  VisualAcceptance,
} from './compare-diff.ts';
export {CompareScene} from './compare-scene.ts';
export type {PaneSnapshot} from './compare-scene.ts';

export type CompareHooks = {
  subscribeSelection?(listener: (detail: SelectionDetail) => void): () => void;
  subscribeVersion?(listener: (detail: VersionDetail) => void): () => void;
  cameraSnapshot?(): StudioCameraSnapshot;
  jumpToCheck?(checkId: string): void;
};

export type CompareSelection = {
  readonly featureId: string;
  readonly partId: string | null;
  readonly parameter: string | null;
  readonly source: 'anomaly' | 'sync' | 'hook';
};

export type CompareAsyncRequest = {
  readonly slotId: CompareSlotId;
  readonly originalId: string;
  readonly featureId: string;
  readonly partId: string;
  readonly contentIdentity?: string | null;
};

export type CompareSettleResult = {
  readonly applied: boolean;
  readonly isolated: boolean;
};

export type CompareEvent = {
  type: string;
  key: string;
  clientX: number;
  clientY: number;
  target: CompareElement | null;
  defaultPrevented: boolean;
  preventDefault(): void;
};

export interface CompareElement {
  readonly realm: 'memory' | 'dom';
  id: string;
  hidden: boolean;
  textContent: string;
  tabIndex: number;
  readonly dataset: Record<string, string>;
  readonly style: {transition: string};
  readonly width: number;
  readonly height: number;
  setAttribute(name: string, value: string): void;
  getAttribute(name: string): string | null;
  append(...children: CompareElement[]): void;
  replaceChildren(...children: CompareElement[]): void;
  remove(): void;
  querySelector(selector: string): CompareElement | null;
  querySelectorAll(selector: string): CompareElement[];
  addEventListener(type: string, listener: (event: CompareEvent) => void): void;
  removeEventListener(type: string, listener: (event: CompareEvent) => void): void;
  dispatch(event: CompareEvent): void;
  getBoundingClientRect(): {left: number; top: number; width: number; height: number};
  focus(): void;
  createChild(tag: string): CompareElement;
  childCount(): number;
}

export type CompareRoot = {querySelector(selector: string): unknown};

export type CompareReviewOptions = {
  readonly root?: CompareRoot | null;
  readonly hooks?: CompareHooks | null;
  readonly reducedMotion?: boolean;
};

const BRAND = Symbol('compare-element');

export class CompareReview {
  readonly schema = COMPARE_SCHEMA;
  readonly scientificStatus = COMPARE_SCIENTIFIC_STATUS;
  readonly mounts = Object.freeze({
    compare: STUDIO_MOUNTS.compare,
    candidates: STUDIO_MOUNTS.candidates,
  });
  readonly scene: CompareScene;
  private view: CompareViewState;
  private readonly slots = new Map<CompareSlotId, CompareSlot>();
  private readonly pending = new Map<number, CompareAsyncRequest>();
  private readonly listeners: {element: CompareElement; type: string; fn: (event: CompareEvent) => void}[] = [];
  private readonly hookUnsubs: (() => void)[] = [];
  private readonly reducedMotion: boolean;
  private generation = 0;
  private disposed = false;
  private syncing = false;
  private dragging = false;
  private layout: CompareLayout = 'single';
  private split = 0.5;
  private pair: {left: CompareSlotId; right: CompareSlotId} = {left: 'A', right: 'B'};
  private active: CompareSlotId = 'original';
  private focusPane: 'left' | 'right' = 'left';
  private measures: CompareMeasures | null = null;
  private evidenceRows: readonly EvidenceRow[] | null = null;
  private anomalyRows: readonly CompareAnomaly[] = [];
  private currentSelection: CompareSelection | null = null;
  private comparePanel: CompareElement | null = null;
  private candidatePanel: CompareElement | null = null;
  private readonly hooks: CompareHooks | null;

  constructor(options: CompareReviewOptions = {}) {
    this.reducedMotion = options.reducedMotion ?? detectReducedMotion();
    this.hooks = options.hooks ?? null;
    this.scene = new CompareScene(this.reducedMotion);
    this.view = defaultCompareView();
    if (this.hooks?.cameraSnapshot) this.view = viewFromSnapshot(this.view, this.hooks.cameraSnapshot());
    this.scene.applyView(this.view);
    this.attach(options.root ?? null);
    this.bindHooks();
    this.paint();
  }

  slot(id: CompareSlotId): CompareSlot | null {
    return this.slots.get(id) ?? null;
  }

  viewState(): CompareViewState {
    return this.view;
  }

  layoutMode(): CompareLayout {
    return this.layout;
  }

  splitValue(): number {
    return this.split;
  }

  measuresState(): CompareMeasures | null {
    return this.measures;
  }

  evidenceState(): readonly EvidenceRow[] | null {
    return this.evidenceRows;
  }

  anomalyState(): readonly CompareAnomaly[] {
    return this.anomalyRows;
  }

  selection(): CompareSelection | null {
    return this.currentSelection;
  }

  setSlot(slot: CompareSlot): void {
    this.guard();
    this.assertInstall(slot);
    this.invalidateAsync();
    this.slots.set(slot.id, slot);
    this.scene.install(slot);
    this.syncScene();
    this.paint();
  }

  compare(leftId: CompareSlotId, rightId: CompareSlotId): CompareMeasures {
    this.guard();
    const left = this.requireSlot(leftId);
    const right = this.requireSlot(rightId);
    const measures = diffSlots(left, right);
    this.measures = measures;
    this.paint();
    return measures;
  }

  setChecks(leftId: CompareSlotId, left: ChecksReport, rightId: CompareSlotId, right: ChecksReport): readonly EvidenceRow[] {
    this.guard();
    const rows = evidenceChange(left, right, this.requireSlot(leftId), this.requireSlot(rightId));
    this.evidenceRows = rows;
    this.paint();
    return rows;
  }

  setReview(comparison: ReviewComparison, proposals: readonly ReviewProposal[]): readonly CompareAnomaly[] {
    this.guard();
    this.anomalyRows = walkReviewItems(comparison, proposals);
    this.paint();
    return this.anomalyRows;
  }

  locate(anomalyId: string): CompareSelection {
    this.guard();
    const anomaly = this.anomalyRows.find(item => item.id === anomalyId);
    if (!anomaly) throw new CompareRefusal('incomplete', '没有这项差异。选择未改变。');
    if (!anomaly.locatable || !anomaly.partId) {
      throw new CompareRefusal('identity-mismatch', '两侧零件身份不一致。拒绝定位，选择未改变。');
    }
    const selection: CompareSelection = {
      featureId: anomaly.featureId,
      partId: anomaly.partId,
      parameter: anomaly.parameter,
      source: 'anomaly',
    };
    this.syncing = true;
    try {
      this.applySelection(selection);
      if (this.hooks?.jumpToCheck && /^[A-Za-z][A-Za-z0-9._:-]{0,79}$/.test(anomaly.parameter)) {
        this.hooks.jumpToCheck(anomaly.parameter);
      }
    } finally {
      this.syncing = false;
    }
    return selection;
  }

  selectFeature(featureId: string, partId: string | null, source: CompareSelection['source'] = 'sync'): CompareSelection {
    this.guard();
    const selection: CompareSelection = {featureId, partId, parameter: null, source};
    this.applySelection(selection);
    return selection;
  }

  setLayout(layout: CompareLayout): void {
    this.guard();
    if (!COMPARE_LAYOUTS.includes(layout)) throw new CompareRefusal('incomplete', '布局只能是单幅、并排或叠加。');
    const previous = this.layout;
    this.layout = layout;
    try {
      this.assertVisiblePair();
    } catch (error) {
      this.layout = previous;
      throw error;
    }
    this.syncScene();
    this.paint();
  }

  setPair(left: CompareSlotId, right: CompareSlotId): void {
    this.guard();
    const previous = this.pair;
    this.pair = {left, right};
    try {
      this.assertVisiblePair();
    } catch (error) {
      this.pair = previous;
      throw error;
    }
    this.invalidateAsync();
    this.syncScene();
    this.paint();
  }

  setSplit(ratio: number): void {
    this.guard();
    this.split = clampSplit(ratio);
    this.syncScene();
    this.paint();
  }

  setView(input: CompareViewState): void {
    this.guard();
    const next = normalizeView(input);
    this.view = next;
    this.scene.applyView(next);
    this.paint();
  }

  show(id: CompareSlotId): void {
    this.guard();
    if (!COMPARE_SLOTS.includes(id)) throw new CompareRefusal('incomplete', '没有这个比较槽。');
    this.active = id;
    this.invalidateAsync();
    this.syncScene();
    this.paint();
  }

  beginAsync(request: CompareAsyncRequest): number {
    this.guard();
    if (!COMPARE_SLOTS.includes(request.slotId)) throw new CompareRefusal('incomplete', '异步请求的槽无效。');
    this.generation += 1;
    const token = this.generation;
    this.pending.set(token, request);
    return token;
  }

  settleAsync(token: number, slot: CompareSlot): CompareSettleResult {
    this.guard();
    const request = this.pending.get(token);
    if (!request || token !== this.generation) return {applied: false, isolated: true};
    if (
      slot.id !== request.slotId
      || slot.binding.originalId !== request.originalId
      || slot.binding.featureId !== request.featureId
      || slot.binding.partId !== request.partId
      || (request.contentIdentity && slot.binding.contentIdentity !== request.contentIdentity)
    ) {
      throw new CompareRefusal('identity-mismatch', '异步结果的身份与请求不一致。结果已隔离，未装入。');
    }
    this.pending.delete(token);
    this.slots.set(slot.id, slot);
    this.scene.install(slot);
    this.syncScene();
    this.paint();
    return {applied: true, isolated: false};
  }

  async settleWhen(token: number, incoming: Promise<CompareSlot>): Promise<CompareSettleResult> {
    const slot = await incoming;
    return this.settleAsync(token, slot);
  }

  panes(): PaneSnapshot {
    return this.scene.snapshot();
  }

  designPositions(id: CompareSlotId): Float64Array | null {
    return this.scene.designPositions(id);
  }

  geometryId(id: CompareSlotId): string | null {
    return this.scene.geometryId(id);
  }

  disposedGeometryIds(): readonly string[] {
    return this.scene.disposedGeometryIds();
  }

  selectedSlot(id: CompareSlotId): boolean {
    return this.scene.selected(id);
  }

  resources(): {readonly liveMeshes: number; readonly disposedGeometries: number; readonly partListeners: number; readonly renderer: 'none'} {
    return this.scene.resources();
  }

  listenerCount(): number {
    return this.listeners.length + this.scene.resources().partListeners;
  }

  visualStatus(): VisualAcceptance {
    return visualAcceptance();
  }

  motion(): {readonly reduced: boolean; readonly damping: boolean; readonly transition: string} {
    return {
      reduced: this.reducedMotion,
      damping: navigationDamping(this.reducedMotion),
      transition: this.reducedMotion ? 'none' : 'transform 160ms linear',
    };
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    this.invalidateAsync();
    for (const item of this.listeners) item.element.removeEventListener(item.type, item.fn);
    this.listeners.length = 0;
    for (const unsubscribe of this.hookUnsubs) unsubscribe();
    this.hookUnsubs.length = 0;
    this.scene.dispose();
  }

  private assertInstall(slot: CompareSlot): void {
    if (this.layout === 'single') return;
    const otherId = this.pair.left === slot.id ? this.pair.right : this.pair.right === slot.id ? this.pair.left : null;
    const other = otherId ? this.slots.get(otherId) : null;
    if (other) diffSlots(slot, other);
  }

  private assertVisiblePair(): void {
    if (this.layout === 'single') return;
    const left = this.slots.get(this.pair.left);
    const right = this.slots.get(this.pair.right);
    if (left && right) diffSlots(left, right);
  }

  private applySelection(selection: CompareSelection): void {
    this.currentSelection = selection;
    this.scene.select(selection.featureId);
    this.paint();
  }

  private invalidateAsync(): void {
    this.generation += 1;
    this.pending.clear();
  }

  private requireSlot(id: CompareSlotId): CompareSlot {
    const slot = this.slots.get(id);
    if (!slot) throw new CompareRefusal('incomplete', `比较槽 ${id} 还没有提案。未计算差异。`);
    return slot;
  }

  private syncScene(): void {
    const rect = this.comparePanel?.getBoundingClientRect();
    this.scene.setFrame(this.layout, this.split, this.pair, this.active, rect?.width ?? 800, rect?.height ?? 400);
    this.scene.applyView(this.view);
  }

  private attach(root: CompareRoot | null): void {
    if (!root) return;
    const compare = asElement(root.querySelector(`#${STUDIO_MOUNTS.compare}`));
    const candidates = asElement(root.querySelector(`#${STUDIO_MOUNTS.candidates}`));
    if (compare) this.comparePanel = this.ensurePanel(compare);
    if (candidates) this.candidatePanel = this.ensurePanel(candidates);
  }

  private ensurePanel(mount: CompareElement): CompareElement {
    for (const placeholder of mount.querySelectorAll('[data-studio-placeholder="g5"]')) placeholder.remove();
    let panel = mount.querySelector('[data-compare-root="true"]');
    if (!panel) {
      panel = mount.createChild('div');
      panel.setAttribute('data-compare-root', 'true');
      panel.style.transition = this.motion().transition;
      mount.append(panel);
      this.listen(panel, 'click', event => this.onClick(event));
      this.listen(panel, 'keydown', event => this.onKey(event));
      this.listen(panel, 'pointerdown', event => this.onPointerDown(event));
      this.listen(panel, 'pointermove', event => this.onPointerMove(event));
      this.listen(panel, 'pointerup', () => { this.dragging = false; });
    }
    return panel;
  }

  private bindHooks(): void {
    if (this.hooks?.subscribeSelection) {
      this.hookUnsubs.push(this.hooks.subscribeSelection(detail => {
        if (this.disposed || this.syncing || !detail.featureId) return;
        this.syncing = true;
        try {
          this.applySelection({featureId: detail.featureId, partId: detail.partId, parameter: null, source: 'hook'});
        } finally {
          this.syncing = false;
        }
      }));
    }
    if (this.hooks?.subscribeVersion) {
      this.hookUnsubs.push(this.hooks.subscribeVersion(() => {
        if (this.disposed) return;
      }));
    }
  }

  private listen(element: CompareElement, type: string, fn: (event: CompareEvent) => void): void {
    element.addEventListener(type, fn);
    this.listeners.push({element, type, fn});
  }

  private onClick(event: CompareEvent): void {
    const target = event.target;
    if (!target) return;
    const slot = target.getAttribute('data-compare-slot');
    const layout = target.getAttribute('data-compare-layout');
    const anomaly = target.getAttribute('data-compare-anomaly');
    if (slot && isSlot(slot)) this.activate(slot);
    else if (layout && isLayout(layout)) this.setLayout(layout);
    else if (anomaly) this.locate(anomaly);
  }

  private onKey(event: CompareEvent): void {
    const target = event.target;
    const slot = target?.getAttribute('data-compare-slot');
    const anomaly = target?.getAttribute('data-compare-anomaly');
    if ((event.key === 'Enter' || event.key === ' ') && anomaly) {
      event.preventDefault();
      this.locate(anomaly);
      return;
    }
    if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && slot && isSlot(slot)) {
      event.preventDefault();
      const index = COMPARE_SLOTS.indexOf(slot);
      const next = COMPARE_SLOTS[event.key === 'ArrowDown' ? Math.min(COMPARE_SLOTS.length - 1, index + 1) : Math.max(0, index - 1)];
      if (next) this.activate(next);
      return;
    }
    if (target?.getAttribute('data-compare-role') === 'split') {
      const next = splitRatio(this.split, event.key);
      if (next !== this.split) {
        event.preventDefault();
        this.setSplit(next);
      }
    }
  }

  private onPointerDown(event: CompareEvent): void {
    if (event.target?.getAttribute('data-compare-role') !== 'split') return;
    this.dragging = true;
    this.moveSplit(event);
  }

  private onPointerMove(event: CompareEvent): void {
    if (!this.dragging) return;
    this.moveSplit(event);
  }

  private moveSplit(event: CompareEvent): void {
    const rect = this.comparePanel?.getBoundingClientRect();
    if (!rect) return;
    this.setSplit(splitFromPointer(event.clientX, rect.left, rect.width));
  }

  private activate(id: CompareSlotId): void {
    this.guard();
    const previousActive = this.active;
    const previousPair = this.pair;
    const previousFocus = this.focusPane;
    if (this.layout === 'single') this.active = id;
    else if (this.focusPane === 'left') {
      this.pair = {...this.pair, left: id};
      this.focusPane = 'right';
    } else {
      this.pair = {...this.pair, right: id};
      this.focusPane = 'left';
    }
    try {
      this.assertVisiblePair();
    } catch (error) {
      this.active = previousActive;
      this.pair = previousPair;
      this.focusPane = previousFocus;
      throw error;
    }
    this.invalidateAsync();
    this.syncScene();
    this.paint();
  }

  private paint(): void {
    if (this.disposed) return;
    this.paintCompare();
    this.paintCandidates();
  }

  private paintCompare(): void {
    const panel = this.comparePanel;
    if (!panel) return;
    panel.style.transition = this.motion().transition;
    const readout = panel.createChild('div');
    readout.setAttribute('data-compare-role', 'readout');
    readout.textContent = this.readoutText();
    const split = panel.createChild('button');
    split.setAttribute('type', 'button');
    split.setAttribute('data-compare-role', 'split');
    split.setAttribute('role', 'slider');
    split.setAttribute('aria-valuemin', '15');
    split.setAttribute('aria-valuemax', '85');
    split.setAttribute('aria-valuenow', String(Math.round(this.split * 100)));
    split.tabIndex = 0;
    split.textContent = `分割线 ${Math.round(this.split * 100)}% ‖`;
    split.setAttribute('aria-label', split.textContent);
    const list = panel.createChild('ol');
    list.setAttribute('data-compare-role', 'anomalies');
    for (const anomaly of this.anomalyRows) {
      const item = panel.createChild('li');
      const button = panel.createChild('button');
      button.setAttribute('type', 'button');
      button.setAttribute('data-compare-anomaly', anomaly.id);
      button.tabIndex = 0;
      button.textContent = anomaly.text;
      button.setAttribute('aria-label', anomaly.text);
      item.append(button);
      list.append(item);
    }
    panel.replaceChildren(readout, split, list);
  }

  private paintCandidates(): void {
    const panel = this.candidatePanel;
    if (!panel) return;
    panel.style.transition = this.motion().transition;
    const children: CompareElement[] = [];
    for (const id of COMPARE_SLOTS) {
      const button = panel.createChild('button');
      button.setAttribute('type', 'button');
      button.setAttribute('data-compare-slot', id);
      button.tabIndex = 0;
      button.textContent = slotButtonText(id, this.slots.get(id) ?? null);
      button.setAttribute('aria-label', button.textContent);
      if (id === this.active) button.setAttribute('aria-current', 'true');
      children.push(button);
    }
    for (const layout of COMPARE_LAYOUTS) {
      const button = panel.createChild('button');
      button.setAttribute('type', 'button');
      button.setAttribute('data-compare-layout', layout);
      button.tabIndex = 0;
      button.textContent = layoutLabel(layout);
      button.setAttribute('aria-label', button.textContent);
      if (layout === this.layout) button.setAttribute('aria-pressed', 'true');
      children.push(button);
    }
    panel.replaceChildren(...children);
  }

  private readoutText(): string {
    const lines = [
      this.reducedMotion ? '减弱动效：开' : '减弱动效：关',
      `布局 ${layoutLabel(this.layout)}`,
      `科学状态 unvalidated`,
      this.selection() ? `选择 ${this.currentSelection?.featureId ?? ''} ${this.currentSelection?.partId ?? ''} ${this.currentSelection?.parameter ?? ''}` : '选择 无',
    ];
    if (this.measures) {
      lines.push(this.measures.height.text, this.measures.span.text, this.measures.angle.text);
      lines.push(this.measures.meshCompared
        ? `= 几何设计坐标最大差 ${this.measures.geometryMaxM} m`
        : '= 未提供网格，不从相机生成差异');
    }
    for (const row of this.evidenceRows ?? []) lines.push(`${row.symbol} ${row.text}`);
    for (const anomaly of this.anomalyRows) lines.push(anomaly.text);
    return lines.join('\n');
  }

  private guard(): void {
    if (this.disposed) throw new CompareRefusal('released', '比较已关闭。');
  }
}

export function createCompareReview(options: CompareReviewOptions = {}): CompareReview {
  return new CompareReview(options);
}

export function createHeadlessCompareHost(): CompareRoot & {readonly root: CompareElement} {
  const root = new MemoryElement('div');
  root.width = 800;
  root.height = 400;
  const compare = new MemoryElement('div');
  compare.setAttribute('id', STUDIO_MOUNTS.compare);
  compare.width = 800;
  compare.height = 400;
  const placeholder = new MemoryElement('p');
  placeholder.setAttribute('data-studio-placeholder', 'g5');
  placeholder.textContent = '比较占位';
  const keep = new MemoryElement('span');
  keep.setAttribute('data-keep', 'compare');
  keep.textContent = 'keep-compare';
  compare.append(placeholder, keep);
  const candidates = new MemoryElement('section');
  candidates.setAttribute('id', STUDIO_MOUNTS.candidates);
  const candidatePlaceholder = new MemoryElement('p');
  candidatePlaceholder.setAttribute('data-studio-placeholder', 'g5');
  candidatePlaceholder.textContent = '候选占位';
  candidates.append(candidatePlaceholder);
  const requirements = new MemoryElement('section');
  requirements.setAttribute('id', STUDIO_MOUNTS.requirements);
  const requirementPlaceholder = new MemoryElement('p');
  requirementPlaceholder.setAttribute('data-studio-placeholder', 'g5');
  requirementPlaceholder.textContent = '需求占位';
  requirements.append(requirementPlaceholder);
  root.append(compare, candidates, requirements);
  return {root, querySelector: selector => root.querySelector(selector)};
}

function slotButtonText(id: CompareSlotId, slot: CompareSlot | null): string {
  const name = id === 'original' ? '原版' : id === 'C' ? '合成 C' : id;
  if (!slot) return `${name} 未装入`;
  const height = Math.round(slot.heightM * 1000);
  const span = Math.round(slot.spanM * 1000);
  const angle = Math.round(slot.angleRad * 180 / Math.PI);
  return `${name} ${slot.label} 高度 ${height} mm 跨度 ${span} mm 角度 ${angle} deg`;
}

function layoutLabel(layout: CompareLayout): string {
  if (layout === 'single') return '单幅 1';
  if (layout === 'side-by-side') return '并排 ‖';
  return '叠加 ⧉';
}

function isSlot(value: string): value is CompareSlotId {
  return (COMPARE_SLOTS as readonly string[]).includes(value);
}

function isLayout(value: string): value is CompareLayout {
  return (COMPARE_LAYOUTS as readonly string[]).includes(value);
}

function detectReducedMotion(): boolean {
  const media = typeof globalThis.matchMedia === 'function' ? globalThis.matchMedia('(prefers-reduced-motion: reduce)') : null;
  return media?.matches ?? false;
}

function asElement(value: unknown): CompareElement | null {
  if (typeof globalThis.HTMLElement === 'function' && value instanceof HTMLElement) return new DomCompareElement(value);
  if (value instanceof MemoryElement) return value;
  return null;
}

class MemoryElement implements CompareElement {
  readonly realm = 'memory' as const;
  readonly [BRAND] = true;
  id = '';
  hidden = false;
  textContent = '';
  tabIndex = 0;
  readonly dataset: Record<string, string> = {};
  readonly style = {transition: ''};
  width = 800;
  height = 400;
  parent: MemoryElement | null = null;
  private readonly attributes = new Map<string, string>();
  private readonly children: MemoryElement[] = [];
  private readonly listeners = new Map<string, Set<(event: CompareEvent) => void>>();

  readonly tag: string;

  constructor(tag: string) {
    this.tag = tag;
  }

  setAttribute(name: string, value: string): void {
    this.attributes.set(name, value);
    if (name === 'id') this.id = value;
    if (name === 'hidden') this.hidden = value !== 'false';
    if (name.startsWith('data-')) {
      const key = name.slice(5).replace(/-([a-z])/g, (_match, char: string) => char.toUpperCase());
      this.dataset[key] = value;
    }
  }

  getAttribute(name: string): string | null {
    return this.attributes.get(name) ?? null;
  }

  append(...children: CompareElement[]): void {
    for (const child of children) {
      if (!(child instanceof MemoryElement)) throw new CompareRefusal('incomplete', '无头挂载点只能接收内存节点。');
      child.remove();
      child.parent = this;
      this.children.push(child);
    }
  }

  replaceChildren(...children: CompareElement[]): void {
    for (const child of this.children) child.parent = null;
    this.children.length = 0;
    this.append(...children);
  }

  remove(): void {
    if (!this.parent) return;
    const index = this.parent.children.indexOf(this);
    if (index >= 0) this.parent.children.splice(index, 1);
    this.parent = null;
  }

  querySelector(selector: string): CompareElement | null {
    for (const child of this.children) {
      if (child.matches(selector)) return child;
      const nested = child.querySelector(selector);
      if (nested) return nested;
    }
    return null;
  }

  querySelectorAll(selector: string): CompareElement[] {
    const found: CompareElement[] = [];
    for (const child of this.children) {
      if (child.matches(selector)) found.push(child);
      found.push(...child.querySelectorAll(selector));
    }
    return found;
  }

  addEventListener(type: string, listener: (event: CompareEvent) => void): void {
    const set = this.listeners.get(type) ?? new Set<(event: CompareEvent) => void>();
    set.add(listener);
    this.listeners.set(type, set);
  }

  removeEventListener(type: string, listener: (event: CompareEvent) => void): void {
    this.listeners.get(type)?.delete(listener);
  }

  dispatch(event: CompareEvent): void {
    const set = this.listeners.get(event.type);
    if (set) for (const listener of [...set]) listener(event);
    if (!event.defaultPrevented && this.parent) this.parent.dispatch(event);
  }

  getBoundingClientRect(): {left: number; top: number; width: number; height: number} {
    return {left: 0, top: 0, width: this.width, height: this.height};
  }

  focus(): void {}

  createChild(tag: string): CompareElement {
    const child = new MemoryElement(tag);
    child.width = this.width;
    child.height = this.height;
    return child;
  }

  childCount(): number {
    return this.children.length;
  }

  private matches(selector: string): boolean {
    if (selector.startsWith('#')) return this.id === selector.slice(1);
    const match = /^\[([^\]=]+)(?:="([^"]*)")?\]$/.exec(selector);
    if (!match) return false;
    const name = match[1];
    if (!name) return false;
    const actual = this.getAttribute(name);
    if (match[2] === undefined) return actual !== null;
    return actual === match[2];
  }
}

class DomCompareElement implements CompareElement {
  readonly realm = 'dom' as const;
  private readonly wrapped = new Map<(event: CompareEvent) => void, EventListener>();

  readonly element: HTMLElement;

  constructor(element: HTMLElement) {
    this.element = element;
  }

  get id(): string { return this.element.id; }
  set id(value: string) { this.element.id = value; }
  get hidden(): boolean { return this.element.hidden; }
  set hidden(value: boolean) { this.element.hidden = value; }
  get textContent(): string { return this.element.textContent ?? ''; }
  set textContent(value: string) { this.element.textContent = value; }
  get tabIndex(): number { return this.element.tabIndex; }
  set tabIndex(value: number) { this.element.tabIndex = value; }
  get dataset(): Record<string, string> { return this.element.dataset as unknown as Record<string, string>; }
  get style(): {transition: string} { return this.element.style; }
  get width(): number { return this.element.getBoundingClientRect().width || 800; }
  get height(): number { return this.element.getBoundingClientRect().height || 400; }

  setAttribute(name: string, value: string): void { this.element.setAttribute(name, value); }
  getAttribute(name: string): string | null { return this.element.getAttribute(name); }

  append(...children: CompareElement[]): void {
    for (const child of children) {
      if (!(child instanceof DomCompareElement)) throw new CompareRefusal('incomplete', '浏览器挂载点只能接收 DOM 节点。');
      this.element.append(child.element);
    }
  }

  replaceChildren(...children: CompareElement[]): void {
    const nodes = children.map(child => {
      if (!(child instanceof DomCompareElement)) throw new CompareRefusal('incomplete', '浏览器挂载点只能接收 DOM 节点。');
      return child.element;
    });
    this.element.replaceChildren(...nodes);
  }

  remove(): void { this.element.remove(); }

  querySelector(selector: string): CompareElement | null {
    const found = this.element.querySelector(selector);
    return found instanceof HTMLElement ? new DomCompareElement(found) : null;
  }

  querySelectorAll(selector: string): CompareElement[] {
    return Array.from(this.element.querySelectorAll(selector)).flatMap(node => node instanceof HTMLElement ? [new DomCompareElement(node)] : []);
  }

  addEventListener(type: string, listener: (event: CompareEvent) => void): void {
    const wrapped: EventListener = event => {
      const targetNode = event.target instanceof HTMLElement ? new DomCompareElement(event.target) : this;
      const compareEvent: CompareEvent = {
        type,
        key: 'key' in event && typeof event.key === 'string' ? event.key : '',
        clientX: 'clientX' in event && typeof event.clientX === 'number' ? event.clientX : 0,
        clientY: 'clientY' in event && typeof event.clientY === 'number' ? event.clientY : 0,
        target: targetNode,
        defaultPrevented: false,
        preventDefault() {
          this.defaultPrevented = true;
          event.preventDefault();
        },
      };
      listener(compareEvent);
    };
    this.wrapped.set(listener, wrapped);
    this.element.addEventListener(type, wrapped);
  }

  removeEventListener(type: string, listener: (event: CompareEvent) => void): void {
    const wrapped = this.wrapped.get(listener);
    if (!wrapped) return;
    this.element.removeEventListener(type, wrapped);
    this.wrapped.delete(listener);
  }

  dispatch(event: CompareEvent): void {
    this.element.dispatchEvent(new Event(event.type, {bubbles: true}));
  }

  getBoundingClientRect(): {left: number; top: number; width: number; height: number} {
    const rect = this.element.getBoundingClientRect();
    return {left: rect.left, top: rect.top, width: rect.width || 800, height: rect.height || 400};
  }

  focus(): void { this.element.focus(); }

  createChild(tag: string): CompareElement {
    return new DomCompareElement(this.element.ownerDocument.createElement(tag));
  }

  childCount(): number { return this.element.childElementCount; }
}
