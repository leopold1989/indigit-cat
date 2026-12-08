import test from 'node:test';
import assert from 'node:assert/strict';
import {createSession, defaultPose, quantizeHood, quantizePhase, reduceSession, requestPose, teachingAdvance, StudioInputError} from '../src/studio-session.ts';
import {hoodMatrix, matricesMatch} from '../src/studio-motion.ts';

test('hood hinge matrix matches the native producer at 0, 5, 32 and 65 degrees', () => {
  assert.ok(matricesMatch(hoodMatrix(0), [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]));
  assert.ok(matricesMatch(hoodMatrix(5), [0.99619469809174555, 0, 0.08715574274765818, 0, 0, 1, 0, 0, -0.08715574274765818, 0, 0.99619469809174555, 0, 0.088116376943002672, 0, -0.085221079430351176, 1]));
  assert.ok(matricesMatch(hoodMatrix(32), [0.84804809615642585, 0, 0.5299192642332049, 0, 0, 1, 0, 0, -0.5299192642332049, 0, 0.84804809615642596, 0, 0.66715148792847678, 0, -0.39365797618235443, 1]));
  assert.ok(matricesMatch(hoodMatrix(65), [0.42261826174069927, 0, 0.90630778703665005, 0, 0, 1, 0, 0, -0.90630778703665005, 0, 0.42261826174069927, 0, 1.4648648643142481, 0, -0.36640149089087504, 1]));
  assert.throws(() => hoodMatrix(66), /0–65/);
});

test('teaching clock matches the native 5/15/30 RPM advance', () => {
  assert.equal(teachingAdvance(0, 1, 15), 90);
  assert.equal(teachingAdvance(700, 1, 15), 70);
  assert.equal(teachingAdvance(10, 0, 15, true), 100);
  assert.equal(teachingAdvance(0, 2, 30), 360);
  assert.throws(() => teachingAdvance(0, 1, 10), StudioInputError);
  assert.throws(() => teachingAdvance(0, -1, 15), StudioInputError);
});

test('hood and phase requests stay on the producer domain', () => {
  assert.equal(quantizeHood(0), 0);
  assert.equal(quantizeHood(32), 30);
  assert.equal(quantizeHood(65), 65);
  assert.throws(() => quantizeHood(65.01), StudioInputError);
  assert.equal(quantizePhase(720), 0);
  assert.equal(quantizePhase(7), 0);
  assert.equal(quantizePhase(8), 15);
  const body = requestPose({...defaultPose, hoodDeg: 32, phaseDeg: 30, effects: true, mode: 0});
  assert.equal(body.effects, false);
  assert.equal(body.hoodDeg, 30);
  assert.throws(() => requestPose({...defaultPose, mode: 2}), StudioInputError);
  assert.deepEqual(requestPose({object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: true, effects: true}), {object: 'engine', mode: 2, phaseDeg: 90, hoodDeg: 0, electric: false, effects: true});
  assert.throws(() => requestPose({object: 'engine', mode: 0, phaseDeg: 0, hoodDeg: 32, electric: false, effects: false}), StudioInputError);
});

test('session play, pause, reset and rejected controls stay explicit', () => {
  let state = createSession();
  state = reduceSession(state, {type: 'play'});
  assert.equal(state.playing, true);
  state = reduceSession(state, {type: 'tick', elapsedS: 0.5});
  assert.equal(state.pose.hoodDeg, 10);
  state = reduceSession(state, {type: 'pause'});
  const paused = state.pose.hoodDeg;
  state = reduceSession(state, {type: 'tick', elapsedS: 1});
  assert.equal(state.pose.hoodDeg, paused);
  state = reduceSession(state, {type: 'object', object: 'engine'});
  assert.equal(state.pose.object, 'engine');
  assert.equal(state.pose.hoodDeg, 0);
  assert.equal(state.clock, 'cycle');
  state = reduceSession(state, {type: 'mode', mode: 2});
  assert.equal(state.pose.mode, 2);
  state = reduceSession(state, {type: 'play'});
  state = reduceSession(state, {type: 'tick', elapsedS: 1});
  assert.equal(state.pose.phaseDeg, 120);
  state = reduceSession(state, {type: 'hood', degrees: 30});
  assert.match(state.error ?? '', /整车/);
  assert.equal(state.pose.hoodDeg, 0);
  state = reduceSession(state, {type: 'reset'});
  assert.deepEqual(state.pose, defaultPose);
  assert.equal(state.playing, false);
  assert.equal(state.error, null);
  state = reduceSession(state, {type: 'rpm', rpm: 12});
  assert.match(state.error ?? '', /5、15 或 30/);
  state = reduceSession(state, {type: 'object', object: 'body'});
  state = reduceSession(state, {type: 'mode', mode: 3});
  assert.match(state.error ?? '', /独立 I4/);
  assert.equal(state.pose.mode, 0);
});
