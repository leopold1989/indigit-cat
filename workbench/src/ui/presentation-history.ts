/** Presentation buffers only. Call once per accepted host observation, never per repaint/journal row. */
export type HistoryKey = {
  readonly runId: string;
  readonly generation: number;
  readonly side: 'A' | 'B';
};
export class HistoryInputError extends Error {
  readonly field: string;
  constructor(field: string) {
    super('Invalid presentation field: ' + field);
    this.name = 'HistoryInputError';
    this.field = field;
  }
}
export class HistoryScopeError extends Error {
  constructor() {
    super('Observation differs from the bound run/generation/side');
    this.name = 'HistoryScopeError';
  }
}
type CardFields = 'speedKmh' | 'timeS' | 'distanceM';
export type CardTelemetry = Readonly<Partial<Record<CardFields, unknown>>>;
export type CardPanel120 = {
  readonly key: HistoryKey;
  readonly current: Readonly<Record<CardFields, number | undefined>>;
  readonly speedKmh: readonly number[];
  readonly lastTimeS: number | undefined;
  readonly lastSpeedKmh: number | undefined;
};
export type ThermalK = {
  readonly frontTireTemperatureK: number;
  readonly rearTireTemperatureK: number;
  readonly engineTemperatureK: number | null;
};
export type SpeedPlotTelemetry = {
  readonly timeS: unknown;
  readonly speedMps: unknown;
  readonly temperaturesK?: unknown;
  readonly engineAvailable: boolean;
};
type SpeedPoint = {readonly timeS: number; readonly speedKmh: number};
type ThermalPoint = {readonly timeS: number; readonly frontC: number; readonly rearC: number; readonly engineC: number | null};
export type SpeedPlot600 = {
  readonly key: HistoryKey;
  readonly speeds: readonly SpeedPoint[];
  readonly temperatures: readonly ThermalPoint[];
  readonly engineAvailable: boolean;
};
export type PlotControls = {
  readonly windowS: 5 | 10 | 20;
  readonly showSpeed: boolean;
  readonly showTemperature: boolean;
};
export type CardPanelView = {
  readonly unit: 'km/h';
  readonly current: CardPanel120['current'];
  readonly latestSpeedKmh: number | null;
  readonly lowerBound: number | null;
  readonly upperBound: number | null;
  readonly points: readonly {readonly index: number; readonly speedKmh: number; readonly xFraction: number}[];
};
export type SpeedPlotView = {
  readonly speedUnit: 'km/h';
  readonly temperatureUnit: '°C';
  readonly windowS: 5 | 10 | 20;
  readonly leftS: number;
  readonly rightS: number;
  readonly speedMinimumKmh: number;
  readonly speedMaximumKmh: number;
  readonly temperatureMinimumC: number;
  readonly temperatureMaximumC: number;
  readonly speeds: readonly (SpeedPoint & {readonly xFraction: number})[];
  readonly temperatures: readonly (Omit<ThermalPoint, 'engineC'> & {readonly engineC: number | null; readonly xFraction: number})[];
};
export const DEFAULT_PLOT_CONTROLS = {windowS: 20, showSpeed: true, showTemperature: true} as const;

function finite(value: unknown, field: string): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new HistoryInputError(field);
  return value;
}
function supplied(input: CardTelemetry, field: CardFields): number | undefined {
  return Object.hasOwn(input, field) ? finite(input[field], field) : undefined;
}
function matchScope(bound: HistoryKey, observed: HistoryKey): void {
  if (bound.runId !== observed.runId || bound.generation !== observed.generation || bound.side !== observed.side)
    throw new HistoryScopeError();
}
/** The caller creates a new key only after its existing session/command boundary accepts it. */
export function createCardPanel120(key: HistoryKey): CardPanel120 {
  return {key: {...key}, current: {speedKmh: undefined, timeS: undefined, distanceM: undefined},
    speedKmh: [], lastTimeS: undefined, lastSpeedKmh: undefined};
}
export function createSpeedPlot600(key: HistoryKey): SpeedPlot600 {
  return {key: {...key}, speeds: [], temperatures: [], engineAvailable: false};
}
/** Exact CardPanelBridge numeric replacement/cursor rules; fields here are Qt display units. */
export function pushCardPanel120(state: CardPanel120, key: HistoryKey, input: CardTelemetry): CardPanel120 {
  matchScope(state.key, key);
  const current = {speedKmh: supplied(input, 'speedKmh'), timeS: supplied(input, 'timeS'), distanceM: supplied(input, 'distanceM')};
  const speed = current.speedKmh, time = current.timeS;
  if (speed === undefined) return {...state, current};
  const previous = time !== undefined && state.lastTimeS !== undefined && time < state.lastTimeS ? [] : state.speedKmh;
  const history = time !== state.lastTimeS || speed !== state.lastSpeedKmh ? [...previous, speed].slice(-120) : previous;
  return {...state, current, speedKmh: history, lastTimeS: time, lastSpeedKmh: speed};
}

function thermal(value: unknown, engineAvailable: boolean): ThermalK {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) throw new HistoryInputError('temperaturesK');
  const engine = Reflect.get(value, 'engineTemperatureK');
  return {
    frontTireTemperatureK: finite(Reflect.get(value, 'frontTireTemperatureK'), 'frontTireTemperatureK'),
    rearTireTemperatureK: finite(Reflect.get(value, 'rearTireTemperatureK'), 'rearTireTemperatureK'),
    engineTemperatureK: engine === null && !engineAvailable ? null : finite(engine, 'engineTemperatureK'),
  };
}
/** Input SI stays untouched; conversion is confined to this presentation buffer. */
export function appendSpeedPlot600(state: SpeedPlot600, key: HistoryKey, input: SpeedPlotTelemetry): SpeedPlot600 {
  matchScope(state.key, key);
  const timeS = finite(input.timeS, 'timeS'), speedMps = finite(input.speedMps, 'speedMps');
  if (typeof input.engineAvailable !== 'boolean') throw new HistoryInputError('engineAvailable');
  const heat = Object.hasOwn(input, 'temperaturesK') ? thermal(input.temperaturesK, input.engineAvailable) : undefined;
  const lastTime = state.speeds.at(-1)?.timeS;
  if (timeS === lastTime) return state;
  const rewind = lastTime !== undefined && timeS < lastTime;
  const speeds = [...(rewind ? [] : state.speeds), {timeS, speedKmh: speedMps * 3.6}].slice(-600);
  const temperatures = rewind ? [] : state.temperatures;
  return {...state, speeds, temperatures: heat === undefined ? temperatures : [...temperatures, {
    timeS, frontC: heat.frontTireTemperatureK - 273.15, rearC: heat.rearTireTemperatureK - 273.15,
    engineC: heat.engineTemperatureK === null ? null : heat.engineTemperatureK - 273.15,
  }].slice(-600), engineAvailable: input.engineAvailable};
}

/** QML sample-index spacing: one sample is centered; missing current speed does not erase the trend. */
export function cardPanelView(state: CardPanel120): CardPanelView {
  const values = state.speedKmh;
  const lowerBound = values.length ? Math.min(0, ...values) : null;
  const upperBound = lowerBound === null ? null : Math.max(lowerBound + 1, ...values);
  return {unit: 'km/h' as const, current: state.current, latestSpeedKmh: values.at(-1) ?? null, lowerBound, upperBound,
    points: values.map((speedKmh, index) => ({index, speedKmh, xFraction: values.length === 1 ? 0.5 : index / (values.length - 1)}))};
}
/** Qt's full-width time axis and scales; filtering never edits either retained buffer. Clip at rendering. */
export function speedPlotView(state: SpeedPlot600, controls: PlotControls = DEFAULT_PLOT_CONTROLS): SpeedPlotView {
  const leftS = Math.max(0, (state.speeds.at(-1)?.timeS ?? 0) - controls.windowS);
  const visible = state.speeds.filter(point => point.timeS >= leftS);
  const speedMaximumKmh = Math.max(40, ...visible.map(point => point.speedKmh * 1.1));
  return {speedUnit: 'km/h', temperatureUnit: '°C', windowS: controls.windowS, leftS, rightS: leftS + controls.windowS, speedMinimumKmh: 0, speedMaximumKmh,
    temperatureMinimumC: -40, temperatureMaximumC: 180,
    speeds: controls.showSpeed ? visible.map(point => ({...point, xFraction: (point.timeS - leftS) / controls.windowS})) : [],
    temperatures: controls.showTemperature ? state.temperatures.filter(point => point.timeS >= leftS)
      .map(point => ({...point, engineC: state.engineAvailable ? point.engineC : null,
        xFraction: (point.timeS - leftS) / controls.windowS})) : []};
}
