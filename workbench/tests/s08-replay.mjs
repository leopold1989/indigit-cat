/** Traceable native A/B replay admission for GT405-S08. Synthetic fixtures stay in unit tests. */
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';

export function sha256Bytes(bytes) {
  return createHash('sha256').update(bytes).digest('hex');
}

function record(value, label) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(label + ' must be an object');
  return value;
}

function finite(value, label) {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new Error(label + ' is not finite');
  return value;
}

function wheelMotionFromSample(runId, sample, sideId) {
  const side = sample.sides.find(item => item.id === sideId);
  if (!side) return {kind: 'unavailable', reason: sideId + ' 侧在此样本中不可用'};
  const motion = side.motion || {};
  const timeS = motion.timeS, wheelAngleRad = motion.wheelAngleRad;
  const needed = ['positionM', 'speedMps', 'roadAngleRad', 'roadGrade'];
  if (![timeS, wheelAngleRad, ...needed.map(key => motion[key])].every(value => typeof value === 'number' && Number.isFinite(value)) || timeS < 0)
    return {kind: 'unavailable', reason: '原生运动快照缺少有限的轮角或姿态字段'};
  const sourceIdentity = runId + '/g' + sample.generation + '/step' + sample.acceptedStep + '/' + sideId + '/wheel-motion';
  if (sample.model === 'legacy') {
    if (side.extended !== null) return {kind: 'unavailable', reason: 'legacy 样本包含不一致的 extended 轮组'};
    return {kind: 'available', model: 'legacy', frontAngleRad: wheelAngleRad, rearAngleRad: wheelAngleRad, steerAngleRad: 0, sourceIdentity};
  }
  if (sample.model !== 'extended' && sample.model !== 'dynamic')
    return {kind: 'unavailable', reason: '未知原生轮组模型：' + sample.model};
  const axles = side.extended?.axles, steer = side.extended?.steerAngleRad;
  if (!Array.isArray(axles) || axles.length !== 2 || typeof steer !== 'number' || !Number.isFinite(steer))
    return {kind: 'unavailable', reason: '原生样本缺少前后轴或转向角'};
  const front = axles[0]?.wheelAngleRad, rear = axles[1]?.wheelAngleRad;
  if (typeof front !== 'number' || !Number.isFinite(front) || typeof rear !== 'number' || !Number.isFinite(rear))
    return {kind: 'unavailable', reason: '原生前后轴轮角缺失或不是有限值'};
  return {kind: 'available', model: sample.model, frontAngleRad: front, rearAngleRad: rear, steerAngleRad: steer, sourceIdentity};
}

function sidePose(sample, sideId) {
  const side = sample.sides.find(item => item.id === sideId);
  if (!side) throw new Error(sideId + ' side is missing at step ' + sample.acceptedStep);
  const spatial = side.spatial;
  if (!spatial || !Array.isArray(spatial.positionM) || !Array.isArray(spatial.quaternionWxyz))
    throw new Error(sideId + ' spatial pose is missing at step ' + sample.acceptedStep);
  const positionM = spatial.positionM.map((value, index) => finite(value, sideId + ' position ' + index));
  const quaternionWxyz = spatial.quaternionWxyz.map((value, index) => finite(value, sideId + ' quaternion ' + index));
  if (positionM.length !== 3 || quaternionWxyz.length !== 4) throw new Error(sideId + ' pose length');
  const timeS = finite(side.motion?.timeS, sideId + ' timeS');
  return {positionM, quaternionWxyz, timeS, available: true};
}

export function admitNativeReplay(runValue, batchValue, digests) {
  const runData = record(runValue, 'TASK16_WHEEL_RUN');
  if (!Array.isArray(batchValue) || batchValue.length < 2) throw new Error('TASK16_WHEEL_BATCH must contain at least two committed frames');
  const job = record(runData.job, 'run.job');
  const runId = String(job.runId || '');
  if (!runId) throw new Error('run.job.runId is missing');
  const frames = [];
  let previousTime = -Infinity;
  for (let index = 0; index < batchValue.length; index++) {
    const sample = record(batchValue[index], 'batch[' + index + ']');
    if (sample.acceptedStep !== index) throw new Error('batch acceptedStep is not contiguous at ' + index);
    const sides = Array.isArray(sample.sides) ? sample.sides : [];
    if (!sides.some(side => side.id === 'A') || !sides.some(side => side.id === 'B'))
      throw new Error('frame ' + index + ' is missing side A or B');
    const A = sidePose(sample, 'A');
    const B = sidePose(sample, 'B');
    if (A.timeS !== B.timeS) throw new Error('frame ' + index + ' A/B timeS differ');
    if (!(A.timeS > previousTime) && index > 0) throw new Error('replay time is not strictly increasing at step ' + index);
    previousTime = A.timeS;
    const wheelA = wheelMotionFromSample(runId, sample, 'A');
    const wheelB = wheelMotionFromSample(runId, sample, 'B');
    frames.push({
      step: sample.acceptedStep,
      timeS: A.timeS,
      generation: sample.generation,
      A: {...A, wheel: wheelA, laneOffsetM: 2.2},
      B: {...B, wheel: wheelB, laneOffsetM: -2.2},
    });
  }
  const moved = frames.some(frame =>
    frame.A.positionM.some((value, i) => value !== frames[0].A.positionM[i]) ||
    frame.B.positionM.some((value, i) => value !== frames[0].B.positionM[i]) ||
    (frame.A.wheel.kind === 'available' && frames[0].A.wheel.kind === 'available' && frame.A.wheel.frontAngleRad !== frames[0].A.wheel.frontAngleRad) ||
    (frame.B.wheel.kind === 'available' && frames[0].B.wheel.kind === 'available' && frame.B.wheel.frontAngleRad !== frames[0].B.wheel.frontAngleRad));
  if (!moved) throw new Error('replay frames do not change either car pose or wheel angle');
  return {
    kind: 's08-native-ab-replay',
    runId,
    generation: frames[0].generation,
    frameCount: frames.length,
    runSha256: digests.runSha256,
    batchSha256: digests.batchSha256,
    replaySha256: sha256Bytes(digests.runSha256 + '\0' + digests.batchSha256),
    frames,
  };
}

export async function loadPinnedReplay(runPath, runSha256, batchPath, batchSha256) {
  if (!runPath || !batchPath) throw new Error('TASK16_WHEEL_RUN and TASK16_WHEEL_BATCH paths are required');
  if (!/^[0-9a-f]{64}$/.test(runSha256 || '') || !/^[0-9a-f]{64}$/.test(batchSha256 || ''))
    throw new Error('TASK16_WHEEL_RUN_SHA256 and TASK16_WHEEL_BATCH_SHA256 must be pinned');
  const runBytes = await readFile(resolve(runPath));
  const batchBytes = await readFile(resolve(batchPath));
  const actualRun = sha256Bytes(runBytes);
  const actualBatch = sha256Bytes(batchBytes);
  if (actualRun !== runSha256) throw new Error('TASK16_WHEEL_RUN digest mismatch');
  if (actualBatch !== batchSha256) throw new Error('TASK16_WHEEL_BATCH digest mismatch');
  return admitNativeReplay(JSON.parse(runBytes.toString('utf8')), JSON.parse(batchBytes.toString('utf8')), {
    runSha256: actualRun, batchSha256: actualBatch,
  });
}

export function replayFrameAtTime(replay, timeS) {
  const frames = replay.frames;
  if (!frames.length) throw new Error('replay has no frames');
  if (timeS <= frames[0].timeS) return frames[0];
  const last = frames[frames.length - 1];
  if (timeS >= last.timeS) return last;
  let lo = 0, hi = frames.length - 1;
  while (lo + 1 < hi) {
    const mid = (lo + hi) >> 1;
    if (frames[mid].timeS <= timeS) lo = mid;
    else hi = mid;
  }
  return frames[lo];
}
