import test from 'node:test';
import assert from 'node:assert/strict';
import {hoodSupportAnchor, hoodSupportLiveTop, retargetHoodStrutPoint} from '../src/studio-motion.ts';

test('live hood retarget keeps the lower strut joint fixed and moves the upper joint', () => {
  const bottom = hoodSupportAnchor(-1);
  const restTop: [number, number, number] = [1.630483870967742, -0.5810060918587008, 0.85731714145537];
  const liveTop = hoodSupportLiveTop(restTop, 0, 32);
  const movedBottom = retargetHoodStrutPoint(bottom, -1, restTop, liveTop);
  const movedTop = retargetHoodStrutPoint(restTop, -1, restTop, liveTop);
  assert.ok(Math.hypot(movedBottom[0] - bottom[0], movedBottom[1] - bottom[1], movedBottom[2] - bottom[2]) < 1e-12);
  assert.ok(Math.hypot(movedTop[0] - liveTop[0], movedTop[1] - liveTop[1], movedTop[2] - liveTop[2]) < 1e-9);
  assert.ok(Math.hypot(liveTop[0] - restTop[0], liveTop[1] - restTop[1], liveTop[2] - restTop[2]) > 0.02);
});
