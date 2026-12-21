import test from 'node:test';
import assert from 'node:assert/strict';
import {bindAbort, createAbortState, recordLoop, withSampledScene} from './s08-sample-loop.mjs';

function createClock() {
  let now = 0;
  let next = 1;
  const pending = new Map();
  return {
    performance: {now: () => now},
    requestAnimationFrame(cb) {
      const id = next++;
      pending.set(id, cb);
      return id;
    },
    cancelAnimationFrame(id) { pending.delete(id); },
    pendingCount() { return pending.size; },
    async flush(step = 16) {
      now += step;
      const callbacks = [...pending.values()];
      pending.clear();
      for (const cb of callbacks) cb(now);
      await Promise.resolve();
    },
  };
}

function fakeScene() {
  return {
    renders: 0,
    lodUpdates: 0,
    poses: [],
    loop: 'product',
    beginSampling() { this.loop = 'paused'; },
    endSampling() { this.loop = 'product'; },
    renderSampleFrame() {
      this.lodUpdates += 1;
      this.renders += 1;
      return {
        calls: 4, triangles: 12, geometries: 3, textures: 2, programs: 1,
        drawingBufferWidth: 1920, drawingBufferHeight: 1080,
        camera: {x: this.poses.length, y: 0, z: 1, targetX: 0, targetY: 0, targetZ: 0},
        detailNear: true,
      };
    },
    applyPose(pose) { this.poses.push(pose); },
  };
}

function fakeEnv() {
  const listeners = new Map();
  const canvasListeners = new Map();
  return {
    listeners,
    env: {
      document: {
        visibilityState: 'visible',
        addEventListener(name, fn) { listeners.set(name, fn); },
        removeEventListener(name) { listeners.delete(name); },
      },
      window: {
        addEventListener(name, fn) { listeners.set('win:' + name, fn); },
        removeEventListener(name) { listeners.delete('win:' + name); },
      },
      cancelAnimationFrame() {},
    },
    canvas: {
      addEventListener(name, fn) { canvasListeners.set(name, fn); },
      removeEventListener(name) { canvasListeners.delete(name); },
    },
  };
}

test('each pose input submits one product frame, includes LOD, and leaves no sampler loop', async () => {
  const clock = createClock();
  const scene = fakeScene();
  const abortState = createAbortState(() => {});
  scene.beginSampling();
  assert.equal(scene.loop, 'paused');
  const sampled = recordLoop(32, elapsed => {
    scene.applyPose(elapsed);
    const frame = scene.renderSampleFrame();
    return {pose: {camera: frame.camera, elapsed}, ...frame};
  }, abortState, clock);
  await clock.flush();
  await clock.flush();
  await clock.flush();
  const result = await sampled;
  assert.equal(result.trajectory[0].elapsed, 0);
  assert.ok(result.trajectory.every(item => item.elapsed >= 0));
  assert.equal(scene.poses[0], 0);
  assert.equal(scene.poses.length, scene.renders);
  assert.equal(scene.lodUpdates, scene.renders);
  assert.equal(result.frames.length, scene.renders);
  assert.ok(result.frames.every(frame => frame.programs === 1 && frame.geometries === 3 && frame.detailNear === true));
  assert.equal(clock.pendingCount(), 0);
  scene.endSampling();
  assert.equal(scene.loop, 'product');
});

test('sampling lifecycle covers construct-then-load, hide, exceptions and cleanup', async () => {
  const {listeners, env, canvas} = fakeEnv();

  const released = [];
  const scene = fakeScene();
  scene.dispose = () => { released.push('dispose'); scene.loop = 'disposed'; };
  const abortState = createAbortState(() => scene.dispose());
  bindAbort(canvas, abortState, abortState.release, env);
  await assert.rejects(() => withSampledScene(scene, async () => { throw new Error('load failed'); }, async () => 'nope', abortState), /load failed/);
  assert.deepEqual(released, ['dispose']);
  assert.equal(listeners.size, 0);

  const hidden = fakeEnv();
  const hiddenScene = fakeScene();
  hiddenScene.dispose = () => { hiddenScene.loop = 'disposed'; };
  const hiddenAbort = createAbortState(() => hiddenScene.dispose());
  bindAbort(hidden.canvas, hiddenAbort, hiddenAbort.release, hidden.env);
  const clock = createClock();
  const pending = withSampledScene(hiddenScene, async () => {}, async () => recordLoop(1000, () => {
    const frame = hiddenScene.renderSampleFrame();
    return {pose: {camera: frame.camera}, ...frame};
  }, hiddenAbort, clock), hiddenAbort);
  await clock.flush();
  hidden.env.document.visibilityState = 'hidden';
  hidden.listeners.get('visibilitychange')();
  await assert.rejects(pending, /visibilityState/);
  assert.equal(hiddenScene.loop, 'disposed');
  assert.equal(clock.pendingCount(), 0);

  const boomEnv = fakeEnv();
  const boom = fakeScene();
  boom.dispose = () => { boom.loop = 'disposed'; };
  const boomAbort = createAbortState(() => boom.dispose());
  bindAbort(boomEnv.canvas, boomAbort, boomAbort.release, boomEnv.env);
  await assert.rejects(() => withSampledScene(boom, async () => {}, async () => { throw new Error('sample exploded'); }, boomAbort), /sample exploded/);
  assert.equal(boom.loop, 'disposed');

  const blur = fakeEnv();
  const blurScene = fakeScene();
  const blurAbort = createAbortState(() => { blurScene.loop = 'disposed'; });
  bindAbort(blur.canvas, blurAbort, blurAbort.release, blur.env);
  const blurClock = createClock();
  const blurred = recordLoop(1000, () => {
    const frame = blurScene.renderSampleFrame();
    return {pose: {camera: frame.camera}, ...frame};
  }, blurAbort, blurClock);
  blur.listeners.get('win:blur')();
  await assert.rejects(blurred, /focus/);
  blurAbort.release();
});
