'use strict';

// All grids in this file are self-written assumed software fixtures. Pinned
// metadata simulates registration only; these are never measured evidence.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const SmokeFlow = require('../smoke_flow.js');

function fixture(x = [0, 1], z = [0, 1], velocity = () => [2, 0]) {
  const values = z.flatMap(b => x.map(a => velocity(a, b)));
  return {
    schema: 'mean-flow-2d-1', scientificState: 'unvalidated', map_eligible: false,
    frame: 'source_xz', units: {position: 'm', velocity: 'm/s'}, y_m: 0,
    source: {
      id: '10.17028/rd.lboro.12881213.v1;file=24605960',
      sha256: '25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc',
      member: 'FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat',
      url: 'https://ndownloader.figshare.com/files/24605960',
      license: 'CC-BY-NC-4.0', authors: ['Varney', 'Passmore', 'Wittmeier', 'Kuthada'],
      provenance: 'measured',
    }, x, z, u: values.map(v => v[0]), w: values.map(v => v[1]),
    valid: values.map(() => true),
  };
}

function near(actual, expected) {
  assert.ok(Math.abs(actual - expected) <= 1e-12, `${actual} != ${expected}`);
}

test('uniform, reverse and stagnant RK2 preserve speed signs and elapsed time', () => {
  for (const [speed, expected] of [[2, 0.4], [-2, 0], [0, 0.2]]) {
    const result = SmokeFlow.advance(SmokeFlow.validatePackage(fixture(undefined, undefined,
      () => [speed, 0])), {x: 0.2, z: 0.5}, 0.1);
    near(result.point.x, expected); near(result.point.z, 0.5); near(result.elapsed, 0.1);
    assert.equal(result.reason, 'complete');
  }
});

test('single-step midpoint RK2 yields hand-calculated linear-field x=0.221', () => {
  const field = SmokeFlow.validatePackage(fixture(undefined, undefined, x => [x, 0]));
  const result = SmokeFlow.advance(field, {x: 0.2, z: 0.5}, 0.1);
  near(result.point.x, 0.221); near(result.elapsed, 0.1);
});

test('nonuniform bilinear interpolation and exact outer edges never extrapolate', () => {
  const field = SmokeFlow.validatePackage(fixture([0, 0.5, 2], [0, 2, 3],
    (x, z) => [1 + 2 * x + 3 * z + x * z, x - 2 * z]));
  const value = SmokeFlow.sample(field, 1, 1);
  near(value.u, 7); near(value.w, -1);
  near(SmokeFlow.sample(field, 2, 3).u, 20);
  assert.equal(SmokeFlow.sample(field, -1e-10, 1), null);
  assert.equal(SmokeFlow.sample(field, 1, 3.01), null);
  assert.equal(SmokeFlow.sample(field, NaN, 0), null);
});

test('every invalid corner prevents interpolation', () => {
  for (let index = 0; index < 4; index++) {
    const value = fixture();
    value.valid[index] = false; value.u[index] = value.w[index] = null;
    assert.equal(SmokeFlow.sample(SmokeFlow.validatePackage(value), 0.5, 0.5), null);
  }
});

test('diagonal transport stops at mask and never connects across it', () => {
  const value = fixture([0, 1, 2, 3, 4], [0, 1, 2, 3, 4], () => [1, 1]);
  value.valid[12] = false; value.u[12] = value.w[12] = null;
  const result = SmokeFlow.advance(SmokeFlow.validatePackage(value), {x: 0.2, z: 0.2}, 3);
  assert.equal(result.reason, 'invalid');
  assert.ok(result.point.x < 1 && result.point.z < 1);
  assert.ok(result.elapsed < 0.8);
  for (const point of result.path) assert.ok(point.x < 1 && point.z < 1);
});

test('off-midpoint diagonal crossing cannot bypass an invalid cell with valid endpoints', () => {
  const value = fixture([0, 1, 2], [0, 1, 2], () => [1, 1]);
  value.valid[2] = false; value.u[2] = value.w[2] = null;
  const field = SmokeFlow.validatePackage(value);
  // Start, RK2 midpoint (1.04,1), and end (1.09,1.05) all sample valid.
  // The segment still enters cell x=[1,2],z=[0,1] before its midpoint.
  assert.ok(SmokeFlow.sample(field, 0.99, 0.95));
  assert.ok(SmokeFlow.sample(field, 1.04, 1));
  assert.ok(SmokeFlow.sample(field, 1.09, 1.05));
  const result = SmokeFlow.advance(field, {x: 0.99, z: 0.95}, 0.1);
  assert.equal(result.reason, 'invalid'); near(result.elapsed, 0);
  assert.equal(result.path.length, 0);
});

test('domain exit and 128-step budget report only accepted elapsed time', () => {
  const outside = SmokeFlow.advance(SmokeFlow.validatePackage(fixture()), {x: 0.9, z: 0.5}, 1);
  assert.equal(outside.reason, 'invalid'); near(outside.elapsed, 0);
  const field = SmokeFlow.validatePackage(fixture([0, 0.01, 100], [0, 100], () => [1, 0]));
  const budget = SmokeFlow.advance(field, {x: 1, z: 1}, 1);
  assert.equal(budget.reason, 'budget'); near(budget.elapsed, 0.32); near(budget.point.x, 1.32);
  assert.equal(budget.path.length, 128);
});

test('accepted curved substeps go around a mask even when the endpoint chord crosses it', () => {
  const axis = [-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1];
  const value = fixture(axis, axis, (x, z) => [-z, x]);
  value.valid[40] = false; value.u[40] = value.w[40] = null;
  const field = SmokeFlow.validatePackage(value), start = {x: 0.75, z: 0};
  const result = SmokeFlow.advance(field, start, 2.8);
  assert.equal(result.reason, 'complete');
  assert.ok(result.path.length > 32);
  assert.equal(SmokeFlow.sample(field, (start.x + result.point.x) / 2,
    (start.z + result.point.z) / 2), null);
  let previous = start;
  for (const point of result.path) {
    assert.ok(Math.hypot(point.x - previous.x, point.z - previous.z) <= 0.0625 + 1e-12);
    assert.ok(SmokeFlow.sample(field, (point.x + previous.x) / 2, (point.z + previous.z) / 2));
    previous = point;
  }
});

test('validated field caches cannot be invalidated by mutations of caller-owned arrays', () => {
  const value = fixture(), field = SmokeFlow.validatePackage(value);
  value.u[0] = 999; value.x[1] = 0; value.valid[0] = false;
  assert.equal(SmokeFlow.sample(field, 0.5, 0.5).u, 2);
  assert.throws(() => {field.validCells.push(999);});
});

test('validator rejects corrupted states, identities, shapes, units and numeric budgets', () => {
  const mutations = [
    v => v.scientificState = 'validated', v => v.map_eligible = true,
    v => v.source.provenance = 'assumed', v => v.source.sha256 = 'fake',
    v => v.source.license = 'CC0', v => v.source.authors.reverse(),
    v => v.source.url = 'https://elsewhere.invalid', v => v.source.member = 'else.dat',
    v => v.schema = 'other', v => v.frame = 'body', v => v.units.velocity = 'km/h',
    v => v.y_m = 1, v => v.u.pop(), v => v.valid[0] = 1,
    v => v.valid[0] = false, v => v.u[0] = null, v => v.w[0] = Infinity,
    v => v.u[0] = NaN, v => v.u[0] = 1e6 + 1, v => v.x[1] = 1e6 + 1,
    v => v.x[1] = 0, v => v.x[1] = 1e-13, v => v.z = [0],
    v => v.x = Array(75001).fill(0),
  ];
  for (const mutate of mutations) {
    const value = fixture(); mutate(value);
    assert.throws(() => SmokeFlow.validatePackage(value));
  }
});

test('advance rejects nonfinite and negative inputs without propagating NaN', () => {
  const field = SmokeFlow.validatePackage(fixture());
  for (const dt of [NaN, Infinity, -1, '0.1']) {
    assert.throws(() => SmokeFlow.advance(field, {x: 0.2, z: 0.5}, dt));
  }
  assert.throws(() => SmokeFlow.advance(field, {x: Infinity, z: 0.5}, 0.1));
  near(SmokeFlow.advance(field, {x: 0.2, z: 0.5}, 0).elapsed, 0);
});

test('nonfinite intermediate time-step calculation stops with a diagnostic', () => {
  const field = SmokeFlow.validatePackage(fixture(undefined, undefined, () => [Number.MIN_VALUE, 0]));
  assert.throws(() => SmokeFlow.advance(field, {x: 0.2, z: 0.5}, 0.1), /有限/);
});

// Only browser primitives are doubled. The real UI script, validation and RK2
// execute; assertions observe text, disabled controls and Canvas operations.
function viewer(reduced = false, geometry = {width: 1100, height: 560}) {
  const elements = new Map();
  let pending = new Map(), next = 1;
  const lines = [], frames = [], dots = [], plotRects = [], annotations = [];
  const observers = [];
  let rootFont = 16;
  function context(primary = false) {
    return {clearRect() {if (primary) {frames.push([]); dots.push([]);}},
      fillRect(x, z, width, height) {if (primary) dots.at(-1).push([x, z, width, height]);},
      drawImage() {},
      measureText(text) {const size = parseFloat(this.font) || 14;
        return {width: text.length * size * 0.6,
          actualBoundingBoxAscent: size * 0.8, actualBoundingBoxDescent: size * 0.2};},
      fillText(text, x, z) {if (!primary) annotations.push({text, x, z,
        font: parseFloat(this.font) || 14, align: this.textAlign || 'start',
        ...this.measureText(text)});},
      beginPath() {this.segments = 0;}, moveTo() {},
      lineTo() {this.segments++;}, stroke() {if (primary) {
        lines.push(this.segments); frames[frames.length - 1].push(this.segments);
      }},
      save() {}, restore() {}, rect(x, z, width, height) {
        if (!primary) plotRects.push([x, z, width, height]);
      }, clip() {}, setLineDash() {}};
  }
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      id, textContent: '', disabled: false, value: id === 'speed' ? '0.02' : '',
      files: [], width: 1100, height: 560, clientWidth: 1100,
      listeners: {}, addEventListener(name, fn) {this.listeners[name] = fn;},
      getContext: () => context(true), getBoundingClientRect: () => geometry,
      setAttribute(name, value) {this[name] = value;},
    });
    return elements.get(id);
  }
  const document = {hidden: false, listeners: {}, documentElement: element('root'),
    getElementById: element,
    createElement: () => ({width: 0, height: 0, getContext: () => context()}),
    addEventListener(name, fn) {this.listeners[name] = fn;}};
  const window = {devicePixelRatio: 1, matchMedia: () => ({matches: reduced}),
    listeners: {}, addEventListener(name, fn) {this.listeners[name] = fn;}};
  const sandbox = {document, window, SmokeFlow, console, TextEncoder, JSON, Math,
    getComputedStyle: () => ({fontSize: `${rootFont}px`}),
    ResizeObserver: class {constructor(callback) {observers.push(callback);} observe() {}},
    MutationObserver: class {constructor(callback) {observers.push(callback);} observe() {}},
    requestAnimationFrame(fn) {const id = next++; pending.set(id, fn); return id;},
    cancelAnimationFrame(id) {pending.delete(id);}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../smoke_viewer.js'), 'utf8'), sandbox);
  return {element, document, lines, frames, dots, plotRects, annotations,
    resize(width, height) {Object.assign(geometry, {width, height}); window.listeners.resize();},
    enlargeFont(size) {rootFont = size; for (const callback of observers) callback();},
    event(id, name = 'click') {return element(id).listeners[name]();},
    load(value) {element('file').files = [{size: 100, text: async () => JSON.stringify(value)}];
      return this.event('file', 'change');},
    frame(time) {const callbacks = pending; pending = new Map();
      for (const callback of callbacks.values()) callback(time);},
  };
}

function assertSquareSourceProjection(ui, cssWidth, cssHeight) {
  const canvas = ui.element('flow');
  assert.ok(canvas.width >= 1 && canvas.width <= 1600);
  assert.ok(canvas.height >= 1 && canvas.height <= 900);
  const [left, top, width, height] = ui.plotRects.at(-1);
  // The fixture spans exactly1m on X and Z. Observe the actual projected
  // rectangle, then apply the browser's bitmap-to-CSS display factors.
  const displayedX = width * cssWidth / canvas.width;
  const displayedZ = height * cssHeight / canvas.height;
  // If both bitmap dimensions round the same scaled CSS rectangle, each has
  // at most0.5px error: |W*Bh-H*Bw| <= (W+H)/2. This tolerance follows only
  // from integer raster rounding; it is not a flow/scientific threshold.
  const rounding = width * (cssWidth + cssHeight) / (2 * canvas.width * canvas.height);
  assert.ok(Math.abs(displayedX - displayedZ) <= rounding,
    `one metre displays as ${displayedX}px X versus ${displayedZ}px Z; raster allowance ${rounding}px`);
  assert.ok([left, top, width, height].every(Number.isFinite));
  assert.ok(width > 0 && height > 0 && left >= 0 && top >= 0);
  assert.ok(left + width <= canvas.width && top + height <= canvas.height);
  assert.ok(ui.dots.at(-1).every(dot => dot.every(Number.isFinite)));
}

test('UI preserves source aspect at a320px viewport with CSS height below240px', async () => {
  const ui = viewer(true, {width: 282.8, height: 217.538});
  await ui.load(fixture());
  assertSquareSourceProjection(ui, 282.8, 217.538);
});

test('UI preserves source aspect when resizing into an oversized capped canvas', async () => {
  const ui = viewer(true);
  await ui.load(fixture());
  ui.resize(4000, 1000);
  assertSquareSourceProjection(ui, 4000, 1000);
});

test('UI separates the Z title from the top tick and keeps narrow annotations readable', async () => {
  const ui = viewer(true, {width: 267.8125, height: 206});
  await ui.load(fixture());
  const title = ui.annotations.findLast(label => label.text === 'Z (m)');
  const tick = ui.annotations.findLast(label => label.text === '1.000');
  assert.ok(title.z + title.actualBoundingBoxDescent < tick.z - tick.actualBoundingBoxAscent,
    'Z title and highest tick need separate measured text rows');
  assert.ok(title.font * 206 / ui.element('flow').height >= 13.9,
    'bitmap expansion must preserve at least the intended14 CSS-pixel type');
  assertSquareSourceProjection(ui, 267.8125, 206);
});

test('UI redraws paused annotations at200percent root text without a window resize', async () => {
  const ui = viewer(true); await ui.load(fixture());
  const before = ui.annotations.findLast(label => label.text === 'Z (m)');
  ui.enlargeFont(32);
  const after = ui.annotations.findLast(label => label.text === 'Z (m)');
  assert.ok(after.font >= before.font * 1.99, 'paused canvas must follow root font enlargement');
  assertSquareSourceProjection(ui, 1100, 560);
  const tick = ui.annotations.findLast(label => label.text === '1.000');
  assert.ok(after.z + after.actualBoundingBoxDescent < tick.z - tick.actualBoundingBoxAscent);
});

test('UI remains empty until import, reduced-motion pauses, reset is deterministic', async () => {
  const ui = viewer(true);
  assert.equal(ui.element('pause').disabled, true);
  await ui.load(fixture());
  assert.match(ui.element('status').textContent, /暂停/);
  assert.equal(ui.element('pause').disabled, false);
  assert.match(ui.element('source').textContent, /Varney.*Passmore/);
  const initial = ui.element('clock').textContent;
  const initialSeeds = ui.dots.at(-1);
  ui.frame(0); ui.frame(1000);
  assert.equal(ui.element('clock').textContent, initial);
  ui.event('pause'); ui.frame(2000); ui.frame(3000);
  assert.notEqual(ui.element('clock').textContent, initial);
  ui.event('reset');
  assert.equal(ui.element('clock').textContent, initial);
  assert.deepEqual(ui.dots.at(-1), initialSeeds);
});

test('UI caps long frames, freezes paused/hidden time and bounds particles and trails', async () => {
  const ui = viewer();
  await ui.load(fixture([0, 100], [0, 100], () => [1, 0]));
  ui.frame(0); ui.frame(100000);
  assert.match(ui.element('clock').textContent, /0\.001000/);
  ui.event('pause'); const paused = ui.element('clock').textContent;
  ui.frame(200000); assert.equal(ui.element('clock').textContent, paused);
  ui.event('pause'); ui.frame(210000); ui.frame(210016);
  ui.document.hidden = true; ui.document.listeners.visibilitychange();
  const hidden = ui.element('clock').textContent;
  ui.frame(300000); assert.equal(ui.element('clock').textContent, hidden);
  ui.document.hidden = false; ui.document.listeners.visibilitychange();
  for (let i = 0; i < 50; i++) ui.frame(310000 + 16 * i);
  assert.match(ui.element('counts').textContent, /400 粒子/);
  assert.ok(Math.max(...ui.lines) <= 31);
  assert.ok(ui.lines.some(value => value === 31));
  assert.ok(ui.frames.every(frame => frame.length <= 800));
});

test('UI draws bounded accepted substep paths rather than connecting only frame endpoints', async () => {
  const ui = viewer();
  const axis = [-1, -0.75, -0.5, -0.25, 0, 0.25, 0.5, 0.75, 1];
  const value = fixture(axis, axis, (x, z) => [-10000 * z, 10000 * x]);
  value.valid[40] = false; value.u[40] = value.w[40] = null;
  await ui.load(value); ui.frame(0); ui.frame(100);
  assert.ok(ui.frames.at(-1).some(length => length === 31));
  assert.ok(ui.frames.at(-1).every(length => length <= 31));
});

test('UI rejects invalid playback rates without advancing', async () => {
  const ui = viewer(); await ui.load(fixture());
  for (const rate of ['NaN', 'Infinity', '0', '0.051']) {
    ui.element('speed').value = rate; ui.event('speed', 'input');
    assert.match(ui.element('error').textContent, /0\.005/);
  }
});

test('UI generations prevent stale reads and import errors clear the old field', async () => {
  const ui = viewer(); let resolve;
  ui.element('file').files = [{size: 100, text: () => new Promise(done => resolve = done)}];
  const old = ui.event('file', 'change');
  await ui.load(fixture());
  resolve('{broken'); await old;
  assert.equal(ui.element('error').textContent, '');
  await ui.load({schema: 'bad'});
  assert.equal(ui.element('pause').disabled, true);
  assert.equal(ui.element('source').textContent, '');
  assert.match(ui.element('error').textContent, /.+/);
  const clock = ui.element('clock').textContent; ui.frame(1); ui.frame(100);
  assert.equal(ui.element('clock').textContent, clock);
});

test('UI ignores stale successful reads after a newer rejected file selection', async () => {
  const ui = viewer(); let resolve;
  ui.element('file').files = [{size: 100, text: () => new Promise(done => resolve = done)}];
  const old = ui.event('file', 'change');
  await ui.load({schema: 'bad'});
  resolve(JSON.stringify(fixture())); await old;
  assert.equal(ui.element('pause').disabled, true);
  assert.equal(ui.element('source').textContent, '');
  assert.match(ui.element('error').textContent, /失败/);
});

test('UI stops playback for a valid package with no interpolable cells', async () => {
  const ui = viewer(), value = fixture();
  value.valid.fill(false); value.u.fill(null); value.w.fill(null);
  await ui.load(value); ui.frame(0); ui.frame(1000);
  assert.match(ui.element('status').textContent, /没有可插值/);
  assert.match(ui.element('counts').textContent, /0 粒子/);
  assert.match(ui.element('clock').textContent, /0\.000000/);
});

test('UI refuses oversized files before reading and displays budget truncation', async () => {
  const ui = viewer();
  ui.element('file').files = [{size: 12 * 1024 * 1024 + 1,
    text() {assert.fail('oversized read');}}];
  await ui.event('file', 'change');
  assert.match(ui.element('error').textContent, /12 MiB/);
  await ui.load(fixture([0, 1e-6, 100], [0, 100], () => [1, 0]));
  ui.frame(0); ui.frame(100);
  assert.match(ui.element('status').textContent, /预算/);
  assert.match(ui.element('clock').textContent, /0\.000032/);
});
