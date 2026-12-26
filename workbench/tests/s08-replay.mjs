/** Traceable native A/B replay admission for GT405-S08. Synthetic fixtures stay in unit tests. */
import {createHash} from 'node:crypto';
import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import nativeShapes from '../../tools/workbench_service/recording_v2/data/native-shapes.json' with {type: 'json'};
import {parseJob, parseSample} from '../src/native-client.ts';
import {quaternionOrientationChanged} from './s08-sample-stats.mjs';

const SHORT_COORDINATES = 'RH_X_FORWARD_Y_LEFT_Z_UP';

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

function unitQuaternion(values, label) {
  if (!Array.isArray(values) || values.length !== 4) throw new Error(label + ' quaternion length');
  const quaternionWxyz = values.map((value, index) => finite(value, label + ' quaternion ' + index));
  if (Math.abs(Math.hypot(...quaternionWxyz) - 1) > 1e-12) throw new Error(label + ' pose quaternion is not unit');
  return quaternionWxyz;
}

function sidePose(sample, sideId) {
  const matches = sample.sides.filter(item => item.id === sideId);
  if (matches.length !== 1) throw new Error(sideId + ' side is missing or duplicated at step ' + sample.acceptedStep);
  const side = matches[0];
  const spatial = side.spatial;
  if (!spatial || !Array.isArray(spatial.positionM) || !Array.isArray(spatial.quaternionWxyz))
    throw new Error(sideId + ' spatial pose is missing at step ' + sample.acceptedStep);
  const positionM = spatial.positionM.map((value, index) => finite(value, sideId + ' position ' + index));
  if (positionM.length !== 3) throw new Error(sideId + ' pose length');
  const quaternionWxyz = unitQuaternion(spatial.quaternionWxyz, sideId);
  const timeS = finite(side.motion?.timeS, sideId + ' timeS');
  return {positionM, quaternionWxyz, timeS, available: true};
}

function admitJob(runValue) {
  const runData = record(runValue, 'TASK16_WHEEL_RUN');
  let job;
  try {
    job = parseJob(runData.job);
  } catch (error) {
    throw new Error('native job is invalid: ' + (error instanceof Error ? error.message : String(error)));
  }
  if (!job.status) throw new Error('native job status is missing');
  const rawStatus = record(runData.job.status, 'run.job.status');
  if (rawStatus.units !== 'SI') throw new Error('native job units are not SI');
  if (rawStatus.coordinates !== SHORT_COORDINATES) throw new Error('native job coordinates differ');
  return {job, status: job.status, rawStatus};
}

export function admitNativeReplay(runValue, batchValue, digests) {
  if (!Array.isArray(batchValue) || batchValue.length < 2) throw new Error('TASK16_WHEEL_BATCH must contain at least two committed frames');
  const {job, status} = admitJob(runValue);
  const runId = job.runId;
  if (batchValue.length !== status.committedStep + 1)
    throw new Error('batch length does not match the committed native prefix');
  const frames = [];
  let prefixCoordinates;
  let previousTime = -Infinity;
  for (let index = 0; index < batchValue.length; index++) {
    let sample;
    try {
      sample = parseSample(batchValue[index]);
    } catch (error) {
      throw new Error('batch[' + index + '] is not a native sample: ' + (error instanceof Error ? error.message : String(error)));
    }
    if (sample.generation !== status.generation) throw new Error('batch generation does not match the current job generation');
    if (sample.acceptedStep !== index) throw new Error('batch acceptedStep is not contiguous at ' + index);
    if (sample.acceptedStep > status.committedStep) throw new Error('batch step ' + sample.acceptedStep + ' is not committed');
    if (sample.model !== status.identity.model || sample.modelVersion !== status.identity.modelVersion || sample.integrator !== status.identity.integrator)
      throw new Error('batch model or integrator does not match the job identity');
    if (sample.units !== 'SI') throw new Error('batch units are not SI');
    if (index === 0) {
      prefixCoordinates = sample.coordinates;
      if (prefixCoordinates !== SHORT_COORDINATES && prefixCoordinates !== nativeShapes.coordinates)
        throw new Error('batch coordinates use an unsupported convention');
    } else if (sample.coordinates !== prefixCoordinates) {
      throw new Error('batch coordinates change within the committed prefix at step ' + index);
    }
    const ids = sample.sides.map(side => side.id);
    if (ids.length !== 2 || ids[0] !== 'A' || ids[1] !== 'B' || new Set(ids).size !== 2)
      throw new Error('frame ' + index + ' is missing unique sides A and B');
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
  const last = frames[frames.length - 1];
  if (last.step !== status.committedStep) throw new Error('replay does not end at the committed step');
  // Reject a stationary side before spending a foreground timing slot. This
  // qualifies source motion only; the rendered trajectory is checked separately.
  const moved = id => {
    const first = frames[0][id];
    if (frames.some(frame => frame[id].positionM.some((value, i) => value !== first.positionM[i])
      || quaternionOrientationChanged(frame[id].quaternionWxyz, first.quaternionWxyz))) return true;
    const availableWheels = frames.map(frame => frame[id].wheel).filter(wheel => wheel.kind === 'available');
    const initialWheel = availableWheels[0];
    return availableWheels.some(wheel => ['frontAngleRad', 'rearAngleRad', 'steerAngleRad']
      .some(key => wheel[key] !== initialWheel[key]));
  };
  if (!moved('A') || !moved('B')) throw new Error('replay frames must show source motion for both cars');
  return {
    kind: 's08-native-ab-replay',
    runId,
    state: job.state,
    generation: status.generation,
    committedStep: status.committedStep,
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
