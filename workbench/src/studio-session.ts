/** Display-session clock for poses the native model-studio producer already accepts. Not a vehicle solver. */

export const TEACHING_RPM = [5, 15, 30] as const;
export const HOOD_SPEEDS = [10, 20, 40] as const;
export const ENGINE_MODES = ['装配', '检视', '剖切', '爆炸'] as const;
export type TeachingRpm = (typeof TEACHING_RPM)[number];
export type HoodSpeed = (typeof HOOD_SPEEDS)[number];
export type StudioObject = 'body' | 'engine';
export type StudioClock = 'hood' | 'cycle';
export type StudioPose = Readonly<{
  object: StudioObject;
  mode: 0 | 1 | 2 | 3;
  phaseDeg: number;
  hoodDeg: number;
  electric: boolean;
  effects: boolean;
}>;

export class StudioInputError extends Error {
  readonly code: string;
  constructor(code: string, message: string) {
    super(message);
    this.name = 'StudioInputError';
    this.code = code;
  }
}

export type StudioSession = Readonly<{
  pose: StudioPose;
  playing: boolean;
  clock: StudioClock;
  rpm: TeachingRpm;
  hoodSpeed: HoodSpeed;
  hoodDirection: 1 | -1;
  electricPreferred: boolean;
  error: string | null;
}>;

export type StudioAction =
  | {type: 'play'}
  | {type: 'pause'}
  | {type: 'reset'}
  | {type: 'tick'; elapsedS: number}
  | {type: 'hood'; degrees: number}
  | {type: 'phase'; degrees: number}
  | {type: 'mode'; mode: number}
  | {type: 'object'; object: StudioObject}
  | {type: 'electric'; enabled: boolean}
  | {type: 'clock'; clock: StudioClock}
  | {type: 'rpm'; rpm: number}
  | {type: 'hoodSpeed'; degPerS: number}
  | {type: 'fail'; message: string}
  | {type: 'clear-error'};

export const defaultPose: StudioPose = Object.freeze({
  object: 'body', mode: 0, phaseDeg: 30, hoodDeg: 0, electric: false, effects: false,
});

export function createSession(): StudioSession {
  return {pose: defaultPose, playing: false, clock: 'hood', rpm: 15, hoodSpeed: 20, hoodDirection: 1, electricPreferred: false, error: null};
}

function finite(value: number, code: string, message: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new StudioInputError(code, message);
  return value;
}

/** Same wrap as vehicle::studio::advanceTeaching for non-negative inputs. */
export function wrap720(degrees: number): number {
  const value = finite(degrees, 'phase', '曲轴相位必须是有限角度。');
  const wrapped = value % 720;
  return wrapped < 0 ? wrapped + 720 : wrapped;
}

export function teachingAdvance(degrees: number, elapsedS: number, rpm: number, step = false): number {
  if (!Number.isFinite(degrees) || !Number.isFinite(elapsedS) || elapsedS < 0 || (rpm !== 5 && rpm !== 15 && rpm !== 30))
    throw new StudioInputError('teaching-rpm', '教学时钟只接受 5 / 15 / 30 RPM 和非负有限时间。这不是车辆求解转速。');
  const cycle = 120 / rpm;
  const base = wrap720(degrees);
  const delta = step ? 90 : (elapsedS % cycle) * rpm * 6;
  const next = (base + delta) % 720;
  return next < 0 ? next + 720 : next;
}

export function quantizeHood(degrees: number): number {
  const value = finite(degrees, 'hood-domain', '机盖角度必须是有限值。');
  if (value < 0 || value > 65) throw new StudioInputError('hood-domain', '机盖角度必须在 0–65°。');
  if (value >= 62.5) return 65;
  return Math.round(value / 5) * 5;
}

export function quantizePhase(degrees: number): number {
  const value = wrap720(degrees);
  const snapped = Math.round(value / 15) * 15;
  return snapped >= 720 ? 0 : snapped;
}

function modeOf(value: number): 0 | 1 | 2 | 3 {
  if (value !== 0 && value !== 1 && value !== 2 && value !== 3) throw new StudioInputError('mode', '显示模式只接受装配 0、检视 1、剖切 2、爆炸 3。');
  return value;
}

/** Pose actually sent to the producer. Body stays assembled; I4 owns the four modes and cannot carry a hood angle. */
export function requestPose(pose: StudioPose): StudioPose {
  if (pose.object === 'body') {
    if (pose.mode !== 0) throw new StudioInputError('mode-on-body', '检视、剖切和爆炸只属于独立 I4，整车视图保持装配。');
    return {object: 'body', mode: 0, phaseDeg: quantizePhase(pose.phaseDeg), hoodDeg: quantizeHood(pose.hoodDeg), electric: pose.electric, effects: false};
  }
  if (pose.object !== 'engine') throw new StudioInputError('object', '视图只接受整车或独立 I4。');
  if (pose.hoodDeg !== 0) throw new StudioInputError('hood-on-engine', '机盖角度只属于整车视图；独立 I4 的机盖必须为 0。');
  return {object: 'engine', mode: modeOf(pose.mode), phaseDeg: quantizePhase(pose.phaseDeg), hoodDeg: 0, electric: false, effects: pose.effects};
}

function rpmOf(value: number): TeachingRpm {
  if (value !== 5 && value !== 15 && value !== 30) throw new StudioInputError('teaching-rpm', '教学转速只接受 5、15 或 30 RPM。这不是车辆求解转速。');
  return value;
}

function hoodSpeedOf(value: number): HoodSpeed {
  if (value !== 10 && value !== 20 && value !== 40) throw new StudioInputError('hood-speed', '机盖显示速度只接受 10、20 或 40 °/s。');
  return value;
}

export function reduceSession(state: StudioSession, action: StudioAction): StudioSession {
  try {
    switch (action.type) {
      case 'clear-error':
        return {...state, error: null};
      case 'fail':
        return {...state, playing: false, error: action.message};
      case 'pause':
        return {...state, playing: false};
      case 'reset':
        return createSession();
      case 'play':
        if (state.clock === 'hood' && state.pose.object === 'engine')
          return {...state, playing: false, error: '机盖播放只在整车视图可用。'};
        return {...state, playing: true, error: null};
      case 'clock':
        if (action.clock !== 'hood' && action.clock !== 'cycle') throw new StudioInputError('clock', '播放目标只接受机盖或教学循环。');
        return {...state, clock: action.clock, error: null};
      case 'rpm':
        return {...state, rpm: rpmOf(action.rpm), error: null};
      case 'hoodSpeed':
        return {...state, hoodSpeed: hoodSpeedOf(action.degPerS), error: null};
      case 'electric':
        if (typeof action.enabled !== 'boolean') throw new StudioInputError('electric', '机舱种类必须是布尔值。');
        return {...state, electricPreferred: action.enabled, pose: {...state.pose, electric: action.enabled}, error: null};
      case 'object': {
        if (action.object === 'engine')
          return {...state, clock: state.clock === 'hood' ? 'cycle' : state.clock, pose: {...state.pose, object: 'engine', hoodDeg: 0, effects: true}, error: null};
        if (action.object === 'body')
          return {...state, pose: {...state.pose, object: 'body', mode: 0, effects: false, electric: state.electricPreferred}, error: null};
        throw new StudioInputError('object', '视图只接受整车或独立 I4。');
      }
      case 'mode': {
        const mode = modeOf(action.mode);
        if (state.pose.object !== 'engine') return {...state, error: '检视、剖切和爆炸只属于独立 I4，整车视图保持装配。'};
        return {...state, pose: {...state.pose, mode}, error: null};
      }
      case 'hood': {
        if (state.pose.object !== 'body') return {...state, error: '机盖角度只属于整车视图。'};
        return {...state, pose: {...state.pose, hoodDeg: quantizeHood(action.degrees)}, error: null};
      }
      case 'phase':
        return {...state, pose: {...state.pose, phaseDeg: quantizePhase(action.degrees)}, error: null};
      case 'tick': {
        if (!state.playing) return state;
        const elapsed = finite(action.elapsedS, 'tick', '播放步长必须是有限时间。');
        if (elapsed < 0) throw new StudioInputError('tick', '播放步长不能为负。');
        const step = elapsed;
        if (state.clock === 'hood') {
          if (state.pose.object !== 'body') return {...state, playing: false, error: '机盖播放只在整车视图可用。'};
          let hood = state.pose.hoodDeg + state.hoodDirection * state.hoodSpeed * step;
          let direction = state.hoodDirection;
          if (hood >= 65) { hood = 65; direction = -1; }
          else if (hood <= 0) { hood = 0; direction = 1; }
          return {...state, hoodDirection: direction, pose: {...state.pose, hoodDeg: hood}, error: null};
        }
        return {...state, pose: {...state.pose, phaseDeg: teachingAdvance(state.pose.phaseDeg, step, state.rpm)}, error: null};
      }
      default: {
        const unknown: never = action;
        return {...state, error: '未知会话操作：' + String(unknown)};
      }
    }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {...state, playing: false, error: message};
  }
}
