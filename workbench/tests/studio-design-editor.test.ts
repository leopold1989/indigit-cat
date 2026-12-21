import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {fileURLToPath} from 'node:url';
import * as THREE from 'three';
import {connectManualStudio} from '../src/studio-design/connect.ts';
import {
  EDITOR_INTERFACE_NOTES,
  STUDIO_LAYOUT,
  STUDIO_MOUNTS,
  adjacentVersion,
  navigationDamping,
  pixelRatioFor,
} from '../src/studio-design/editor-contract.ts';
import type {DesignViewport} from '../src/studio-design/editor-contract.ts';
import {
  DesignEditor,
  EditorRefusal,
  baselineRearLipDocument,
  contentIdentityOf,
  memoryDesignStore,
} from '../src/studio-design/editor.ts';
import {LIP_BODY_ID, LIP_ENGINEERING_BODY_ID, LipRefusal} from '../src/studio-design/lip-basis.ts';
import {REAR_LIP_DEFINITION} from '../src/studio-design/revision-lip.ts';
import {
  DesignInputError,
  acquireLock,
  createBaseline,
  headRevision,
  parameterOf,
  saveDocument,
} from '../src/studio-design/revision.ts';
import type {DimensionLeader} from '../src/studio-design/editor-leaders.ts';

const root = fileURLToPath(new URL('..', import.meta.url));

function leader(leaders: readonly DimensionLeader[], id: DimensionLeader['id']): DimensionLeader {
  const found = leaders.find(item => item.id === id);
  assert.ok(found, id);
  return found;
}

function viewport(): DesignViewport & {readonly root: THREE.Group; hits: number; navigation: boolean} {
  const rootGroup = new THREE.Group();
  return {
    root: rootGroup,
    hits: 0,
    navigation: true,
    addDesignObject(object) { rootGroup.add(object); },
    removeDesignObject(object) { rootGroup.remove(object); },
    cameraSnapshot: () => ({x: 4, y: -6, z: 1.5, targetX: -1.6, targetY: 0, targetZ: 0.8}),
    raycast() { this.hits += 1; return true; },
    setNavigationEnabled(enabled: boolean) { this.navigation = enabled; },
  };
}

function editorWith(target: EventTarget = new EventTarget()) {
  const store = memoryDesignStore();
  const view = viewport();
  const editor = new DesignEditor({viewport: view, pointerTarget: target, store});
  return {editor, store, view, target};
}

test('layout keeps a three-quarter canvas, a right rail, a version strip, and narrow, keyboard, and reduced-motion paths', () => {
  const css = readFileSync(new URL('../studio.css', import.meta.url), 'utf8');
  const html = readFileSync(new URL('../studio.html', import.meta.url), 'utf8');
  assert.equal(STUDIO_LAYOUT.canvasFr, 3);
  assert.equal(STUDIO_LAYOUT.railFr, 1);
  assert.match(css, /grid-template-columns:\s*minmax\(0,\s*3fr\)\s*minmax\(220px,\s*1fr\)/);
  assert.match(css, /grid-template-areas:\s*"modes modes"\s*"stage rail"\s*"versions versions"/);
  assert.match(css, /@media \(max-width:\s*860px\)/);
  assert.match(css, /@media \(prefers-reduced-motion:\s*reduce\)/);
  assert.match(css, /button:focus-visible/);
  for (const id of Object.values(STUDIO_MOUNTS)) assert.match(html, new RegExp(`id="${id}"`));
  assert.equal(pixelRatioFor(3), 2);
  assert.equal(pixelRatioFor(1.25), 1.25);
  assert.equal(pixelRatioFor(Number.NaN), 1);
  assert.equal(navigationDamping(true), false);
  assert.equal(navigationDamping(false), true);
  assert.equal(adjacentVersion(4, 1, 'ArrowRight'), 2);
  assert.equal(adjacentVersion(4, 0, 'ArrowLeft'), 0);
  assert.equal(adjacentVersion(4, 1, 'Enter'), null);
  assert.match(EDITOR_INTERFACE_NOTES.join('\n'), /0\.05/);
  assert.match(EDITOR_INTERFACE_NOTES.join('\n'), /0\.20/);
});

const [desktop = '', ...mediaQueries] = readFileSync(new URL('../studio.css', import.meta.url), 'utf8')
  .replace(/\/\*[\s\S]*?\*\//g, '')
  .split(/(?=@media\b)/);

const desktopHost = desktop.match(/(?:^|})\s*#studio-view\s*\{([^{}]*)\}/)?.[1] ?? '';

test('desktop canvas takes its layout size from the host', () => {
  const canvas = desktop.match(/(?:^|})\s*#studio-view(?:\s*>\s*|\s+)canvas\s*\{([^{}]*)\}/)?.[1] ?? '';
  assert.match(canvas, /(?:^|;)\s*position\s*:\s*absolute\s*(?:;|$)/,
    'drawing-buffer size must not contribute to the desktop grid');
  assert.match(desktopHost, /(?:^|;)\s*position\s*:\s*relative\s*(?:;|$)/);
  assert.match(desktopHost, /(?:^|;)\s*aspect-ratio\s*:\s*2(?:\.0+)?(?:\s*\/\s*1(?:\.0+)?)?\s*(?:;|$)/,
    'the desktop host supplies its preferred 2:1 ratio');
  assert.match(canvas, /(?:^|;)\s*inset\s*:\s*0(?:px)?(?:\s+0(?:px)?){0,3}\s*(?:;|$)/);
  assert.match(canvas, /(?:^|;)\s*width\s*:\s*100%\s*(?:;|$)/);
  assert.match(canvas, /(?:^|;)\s*height\s*:\s*100%\s*(?:;|$)/);
});

test('desktop stage keeps the viewport inside its assigned column', () => {
  const stage = desktop.match(/(?:^|})\s*\.studio-stage\s*\{([^{}]*)\}/)?.[1] ?? '';
  assert.match(stage, /(?:^|;)\s*grid-template-columns\s*:\s*minmax\(\s*0(?:px)?\s*,\s*1fr\s*\)\s*(?:;|$)/,
    'the stage column can shrink to the width assigned by the outer grid');
  assert.match(desktopHost, /(?:^|;)\s*min-width\s*:\s*0(?:px)?\s*(?:;|$)/,
    'the preferred aspect ratio cannot set a minimum host width');
});

test('narrow stage reserves the canvas minimum before following content', () => {
  const narrow = mediaQueries.find(query => /^@media\s*\(\s*max-width\s*:\s*860px\s*\)/.test(query)) ?? '';
  const stage = narrow.match(/(?:^|[{}])\s*\.studio-stage\s*\{([^{}]*)\}/)?.[1] ?? '';
  const host = narrow.match(/(?:^|[{}])\s*#studio-view\s*\{([^{}]*)\}/)?.[1] ?? '';
  const minHeight = desktopHost.match(/(?:^|;)\s*min-height\s*:\s*([^;]+)/)?.[1]?.replace(/\s/g, '');
  const rows = stage.match(/(?:^|;)\s*grid-template-rows\s*:\s*([^;]+)/)?.[1]?.replace(/\s/g, '');
  assert.ok(minHeight, 'the host defines a minimum height');
  assert.ok(rows?.startsWith(`max(${minHeight},68vh)`) || rows?.startsWith(`max(68vh,${minHeight})`) ||
    rows?.startsWith(`minmax(${minHeight},68vh)`), 'the first narrow track respects the host minimum when 68vh is shorter');
  assert.match(host, /(?:^|;)\s*aspect-ratio\s*:\s*auto\s*(?:;|$)/,
    'the narrow stage controls height independently of the desktop aspect ratio');
});

test('25 mm and 40 mm share one transaction with drag and typed span and angle, then undo, redo, save, and reopen', () => {
  const {editor, store} = editorWith();
  editor.openSyntheticFixture();
  assert.equal(editor.acceptanceMode, 'synthetic-fixture');
  assert.match(editor.diagnosticText, /合成夹具/);
  assert.match(editor.diagnosticText, /不能代替实车身验收/);
  assert.equal(editor.lip()?.boundToOriginalRear, false);
  assert.equal(editor.lip()?.solverReady, false);
  assert.equal(editor.lip()?.mapEligible, false);
  assert.equal(editor.document.scientificStatus, 'unvalidated');
  assert.equal(editor.selectedFeatureId, 'rear-lip-1');
  assert.equal(editor.leaders().length, 3);
  const before = saveDocument(editor.document);
  const identity = contentIdentityOf(editor.document);
  assert.throws(() => editor.dragBy('height', 5), (error: unknown) => error instanceof DesignInputError && error.code === 'lock-required');
  assert.equal(saveDocument(editor.document), before);
  editor.lock();
  const locked = saveDocument(editor.document);
  editor.dragBy('height', 5);
  editor.typeDimensions({heightMm: 25, spanMm: 1200, angleDeg: 12});
  assert.equal(saveDocument(editor.document), locked);
  assert.equal(editor.transactionOpen, true);
  assert.equal(contentIdentityOf(editor.document), identity);
  editor.commit();
  assert.equal(editor.document.revisions.length, 2);
  assert.equal(headRevision(editor.document).label, 'e1');
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'spanM').value, 1.2);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'angleRad').value, 12 * Math.PI / 180);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'filletM').value, 0.002);
  const at25 = editor.leaders();
  assert.ok(Math.abs(leader(at25, 'height').measured - 0.025) < 1e-3);
  assert.ok(Math.abs(leader(at25, 'span').measured - 1.2) < 1e-3);
  assert.match(leader(at25, 'height').label, /25\.0 mm/);
  assert.match(leader(at25, 'angle').label, /12\.0 deg/);
  const angleAt12 = leader(at25, 'angle').to;
  editor.typeDimensions({angleDeg: 18});
  const moved = leader(editor.leaders(), 'angle').to;
  assert.ok(Math.abs(angleAt12[0] - moved[0]) + Math.abs(angleAt12[2] - moved[2]) > 1e-4);
  editor.cancel();
  assert.equal(saveDocument(editor.document), saveDocument(editor.document));
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'angleRad').value, 12 * Math.PI / 180);
  assert.equal(editor.transactionOpen, false);
  editor.typeDimensions({heightMm: 40});
  editor.commit();
  assert.equal(editor.document.revisions.length, 3);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.04);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'spanM').value, 1.2);
  assert.ok(Math.abs(leader(editor.leaders(), 'height').measured - 0.04) < 1e-3);
  assert.match(leader(editor.leaders(), 'height').label, /40\.0 mm/);
  assert.notEqual(contentIdentityOf(editor.document), identity);
  editor.undo();
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.025);
  editor.redo();
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.04);
  const saved = editor.saveLocal();
  assert.equal(store.read(), saved);
  editor.undo();
  editor.undo();
  assert.equal(headRevision(editor.document).label, 'baseline');
  editor.reopenLocal();
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.04);
  assert.equal(editor.document.scientificStatus, 'unvalidated');
  const kept = saveDocument(editor.document);
  assert.equal(contentIdentityOf(editor.document), contentIdentityOf(editor.document));
  assert.doesNotThrow(() => editor.cameraSnapshot());
  assert.equal(saveDocument(editor.document), kept);
  editor.jumpToCheck('mass-unknown');
  assert.equal(editor.activeCheck, 'mass-unknown');
  assert.equal(editor.selectedFeatureId, 'rear-lip-1');
  assert.equal(saveDocument(editor.document), kept);
});

test('a foreign lock refuses drag, cancel restores geometry, and a bad file does not replace the design', () => {
  const {editor} = editorWith();
  editor.openSyntheticFixture();
  editor.lock();
  editor.typeDimensions({heightMm: 25});
  const during = editor.lip()?.geometryId;
  editor.cancel();
  assert.notEqual(editor.lip()?.geometryId, during);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.02);
  assert.ok(Math.abs(leader(editor.leaders(), 'height').measured - 0.02) < 1e-3);
  const lockedByOther = acquireLock(baselineRearLipDocument(), 'agent-a', 'other-lock');
  editor.reopenText(saveDocument(lockedByOther));
  const foreign = saveDocument(editor.document);
  assert.throws(() => editor.dragBy('height', 5), (error: unknown) => error instanceof DesignInputError && error.code === 'lock-conflict');
  assert.throws(() => editor.typeDimensions({heightMm: 40}), (error: unknown) => error instanceof DesignInputError && error.code === 'lock-conflict');
  assert.equal(saveDocument(editor.document), foreign);
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.02);
  assert.throws(() => editor.reopenText('not-json'), (error: unknown) => error instanceof DesignInputError && error.code === 'incomplete');
  assert.throws(() => editor.reopenText('{"schema":"studio-design-revision-1"}'), (error: unknown) => error instanceof DesignInputError);
  const other = createBaseline({
    originalId: 'other-body',
    label: 'baseline',
    definitions: [REAR_LIP_DEFINITION],
    features: editor.document.revisions[0]?.features ?? [],
    source: editor.document.revisions[0]?.source ?? {origin: 'baseline', provenance: 'assumed', actorId: 'designer', note: 'x'},
  });
  assert.throws(() => editor.reopenText(saveDocument(other)), (error: unknown) => error instanceof EditorRefusal && error.code === 'identity');
  const tampered = JSON.parse(foreign) as {revisions: {features: {parameters: {heightM: {value: number}}}[]}[]};
  const height = tampered.revisions[0]?.features[0]?.parameters.heightM;
  assert.ok(height);
  height.value = 0.04;
  assert.throws(() => editor.reopenText(JSON.stringify(tampered)), (error: unknown) => error instanceof DesignInputError);
  assert.equal(saveDocument(editor.document), foreign);
  editor.reopenText(foreign);
  assert.equal(saveDocument(editor.document), foreign);
});

test('mesh-illegal values inside the revision range and an incompatible body do not overwrite the design', () => {
  const {editor} = editorWith();
  editor.openSyntheticFixture();
  editor.lock();
  const before = saveDocument(editor.document);
  const geometry = editor.lip()?.geometryId;
  assert.throws(() => editor.typeDimensions({spanMm: 100}), (error: unknown) => error instanceof LipRefusal && error.code === 'short-baseline');
  assert.throws(() => editor.typeDimensions({heightMm: 0}), (error: unknown) => error instanceof LipRefusal && error.code === 'parameter');
  assert.throws(() => editor.typeDimensions({angleDeg: 40}), (error: unknown) => error instanceof DesignInputError && error.code === 'out-of-range');
  assert.equal(saveDocument(editor.document), before);
  assert.equal(editor.lip()?.geometryId, geometry);
  assert.throws(() => editor.acceptOriginalBody({engineeringBodyId: 'other-car', displayBodyId: LIP_BODY_ID}), (error: unknown) => error instanceof EditorRefusal && error.code === 'identity');
  assert.equal(saveDocument(editor.document), before);
  assert.equal(editor.acceptanceMode, 'unbound');
  assert.equal(editor.lip(), null);
  editor.openSyntheticFixture();
  const syntheticIdentity = contentIdentityOf(editor.document);
  editor.acceptOriginalBody({engineeringBodyId: LIP_ENGINEERING_BODY_ID, displayBodyId: LIP_BODY_ID});
  assert.equal(contentIdentityOf(editor.document), syntheticIdentity);
  assert.equal(editor.acceptanceMode, 'original-body');
  assert.equal(editor.lip()?.boundToOriginalRear, true);
  assert.equal(editor.lip()?.solverReady, false);
  assert.equal(editor.selectedFeatureId, 'rear-lip-1');
  assert.equal(editor.leaders().length, 3);
  assert.match(editor.diagnosticText, /原创车尾/);
  const previewBefore = saveDocument(editor.document);
  const preview = editor.applyPreview({
    baseRevisionId: headRevision(editor.document).revisionId,
    holderId: 'designer',
    lockToken: 'edit-lock',
    label: 'A',
    source: {origin: 'manual', provenance: 'assumed', actorId: 'designer', note: '预览 25 mm，不写入。'},
    edits: [{featureId: 'rear-lip-1', parameter: 'heightM', value: 0.025, unit: 'm'}],
  });
  assert.equal(preview.label, 'A');
  assert.equal(parameterOf(preview, 'rear-lip-1', 'heightM').value, 0.025);
  assert.equal(saveDocument(editor.document), previewBefore);
  let versions = 0;
  let selections = 0;
  const stopVersion = editor.subscribeVersion(() => { versions += 1; });
  const stopSelection = editor.subscribeSelection(() => { selections += 1; });
  editor.chooseCandidate('A');
  assert.ok(versions >= 1);
  assert.ok(selections >= 1);
  stopVersion();
  stopSelection();
  assert.equal(headRevision(editor.document).label, 'A');
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.025);
  editor.chooseCandidate('B');
  assert.equal(parameterOf(headRevision(editor.document), 'rear-lip-1', 'heightM').value, 0.04);
  const withCandidates = saveDocument(editor.document);
  assert.throws(() => editor.chooseCandidate('C'), (error: unknown) => error instanceof EditorRefusal && error.code === 'check');
  assert.equal(saveDocument(editor.document), withCandidates);
});

test('repeated open and close drops temporary geometry and listeners, and manual mode runs without later panels', () => {
  const target = new EventTarget();
  const view = viewport();
  const store = memoryDesignStore();
  const connected = connectManualStudio({viewport: view, pointerTarget: target, store, fixture: 'synthetic'});
  assert.deepEqual(connected.foundMounts.present, []);
  assert.equal(connected.foundMounts.absent.length, Object.values(STUDIO_MOUNTS).length);
  const editor = connected.editor;
  const first = editor.lip();
  assert.ok(first);
  assert.ok(editor.listenerCount() >= 3);
  assert.equal(view.root.children.length, 1);
  const shared = new THREE.MeshPhongMaterial({color: 0x112233, shininess: 4});
  const sharedHex = shared.color.getHex();
  const sharedShininess = shared.shininess;
  let seen = 0;
  target.dispatchEvent(pointer('pointerdown', 8, 12));
  assert.equal(view.hits, 1);
  editor.closePart();
  assert.equal(first.releasedPart, true);
  assert.equal(first.mesh.parent, null);
  assert.equal(editor.listenerCount(), 0);
  assert.equal(editor.lip(), null);
  assert.equal(view.root.children.length, 0);
  target.addEventListener('pointerdown', () => { seen += 1; });
  target.dispatchEvent(pointer('pointerdown', 8, 12));
  assert.equal(seen, 1);
  assert.equal(view.hits, 1);
  editor.openPart();
  const second = editor.lip();
  assert.ok(second);
  assert.notEqual(second.id, first.id);
  assert.equal(second.releasedPart, false);
  editor.closePart();
  assert.equal(second.releasedPart, true);
  assert.equal(editor.listenerCount(), 0);
  assert.equal(shared.color.getHex(), sharedHex);
  assert.equal(shared.shininess, sharedShininess);
  const before = saveDocument(editor.document);
  connected.hooks.cameraSnapshot();
  assert.equal(saveDocument(editor.document), before);
  connected.dispose();
  assert.throws(() => editor.openSyntheticFixture(), (error: unknown) => error instanceof EditorRefusal && error.code === 'released');
  assert.equal(saveDocument(editor.document), before);
  assert.equal(root.includes('workbench') || root.endsWith('workbench/'), true);
});

function pointer(type: string, x: number, y: number): Event {
  const event = new Event(type, {bubbles: true, cancelable: true});
  Object.defineProperty(event, 'clientX', {value: x});
  Object.defineProperty(event, 'clientY', {value: y});
  Object.defineProperty(event, 'altKey', {value: false});
  Object.defineProperty(event, 'shiftKey', {value: false});
  Object.defineProperty(event, 'pointerId', {value: 1});
  return event;
}
