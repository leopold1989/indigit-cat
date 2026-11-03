import test from 'node:test';
import assert from 'node:assert/strict';
import {appendSpeedPlot600, createSpeedPlot600, HistoryInputError, speedPlotView} from '../src/ui/presentation-history.ts';
import type {SpeedPlot600, SpeedPlotTelemetry} from '../src/ui/presentation-history.ts';

const key = {runId: 'run_plot', generation: 3, side: 'B'} as const;
const heat = Object.freeze({frontTireTemperatureK: 300, rearTireTemperatureK: 310, engineTemperatureK: 350});
const observation = (timeS: number): SpeedPlotTelemetry => ({timeS, speedMps: 10, temperaturesK: heat, engineAvailable: true});
function populated(): SpeedPlot600 {
  return appendSpeedPlot600(createSpeedPlot600(key), key, observation(10));
}
test('S01 601 successful host observations retain FIFO tail600 without journal decimation', () => {
  // Given 601 immutable host presentations.
  const inputs = Object.freeze(Array.from({length: 601}, (_, i) => Object.freeze(observation(i))));
  // When delivered once each.
  const state = inputs.reduce((s, input) => appendSpeedPlot600(s, key, input), createSpeedPlot600(key));
  // Then both buffers retain every observation from 1 through 600, not an endpoint sample of 0 through 600.
  assert.deepEqual(state.speeds.map(p => p.timeS), Array.from({length: 600}, (_, i) => i + 1));
  assert.deepEqual(state.temperatures.map(p => p.timeS), Array.from({length: 600}, (_, i) => i + 1));
  assert.equal(inputs.length, 601);
});
test('S02 equal time ignores changed speed, temperature and engine availability', () => {
  // Given an accepted ICE thermal observation.
  const before = populated();
  // When the same time is presented with different values and availability.
  const next = appendSpeedPlot600(before, key, {timeS: 10, speedMps: 99, temperaturesK: {...heat, engineTemperatureK: 500}, engineAvailable: false});
  // Then the original sample and availability remain, matching Qt early return.
  assert.deepEqual(next.speeds, [{timeS: 10, speedKmh: 36}]);
  assert.equal(next.temperatures[0]?.engineC, 350 - 273.15); assert.equal(next.engineAvailable, true);
});
test('S03 later time with equal speed appends', () => {
  // Given an accepted speed.
  const before = populated();
  // When a later observation is identical apart from time.
  const next = appendSpeedPlot600(before, key, observation(11));
  // Then time-only dedup accepts it.
  assert.deepEqual(next.speeds.map(p => p.timeS), [10, 11]);
});
test('S04 backwards time clears both buffers before appending', () => {
  // Given speed and thermal histories.
  const before = populated();
  // When a new observation rewinds to zero without extended temperatures.
  const next = appendSpeedPlot600(before, key, {timeS: 0, speedMps: 0, engineAvailable: false});
  // Then old thermal data is cleared too; genuine zero is retained.
  assert.deepEqual(next.speeds, [{timeS: 0, speedKmh: 0}]); assert.deepEqual(next.temperatures, []);
});
test('S05 absent extended data does not fabricate temperatures or discard earlier heat', () => {
  // Given one supported thermal observation.
  const before = populated();
  // When the next observation has no extended data.
  const next = appendSpeedPlot600(before, key, {timeS: 11, speedMps: 12, engineAvailable: false});
  // Then speed grows, thermal history stays separate, and the engine channel is hidden.
  assert.equal(next.speeds.length, 2); assert.deepEqual(next.temperatures, before.temperatures);
  assert.equal(speedPlotView(next).temperatures[0]?.engineC, null);
});
test('S06 thermal FIFO is independent of speed FIFO', () => {
  // Given 600 thermal observations followed by 599 speed-only observations.
  let before = createSpeedPlot600(key);
  for (let i = 0; i < 600; ++i) before = appendSpeedPlot600(before, key, observation(i));
  for (let i = 600; i < 1199; ++i) before = appendSpeedPlot600(before, key, {timeS: i, speedMps: 10, engineAvailable: false});
  // When one more speed-only observation arrives.
  const next = appendSpeedPlot600(before, key, {timeS: 1199, speedMps: 10, engineAvailable: false});
  // Then temperature retention is not tied to speed eviction or the active display window.
  assert.deepEqual(next.speeds.map(p => p.timeS), Array.from({length: 600}, (_, i) => 600 + i));
  assert.deepEqual(next.temperatures.map(p => p.timeS), Array.from({length: 600}, (_, i) => i));
});
const invalid = [true, false, '12', '', null, undefined, NaN, Infinity, -Infinity, {}, [], 12n] as const;
for (const field of ['timeS', 'speedMps'] as const) for (const [i, value] of invalid.entries()) {
  test(`S07 ${field} invalid class ${i} rejects before rewind`, () => {
    // Given a retained prefix and an invalid required numeric field.
    const before = populated(); Object.freeze(before.speeds); Object.freeze(before.temperatures); Object.freeze(before);
    const input = Object.freeze({...observation(0), [field]: value});
    // When parsed at the presentation boundary.
    assert.throws(() => appendSpeedPlot600(before, key, input), e => e instanceof HistoryInputError && e.field === field);
    // Then failed observations consume no history slot and cannot clear either prefix.
    assert.deepEqual(before.speeds, [{timeS: 10, speedKmh: 36}]); assert.equal(before.temperatures.length, 1);
  });
}
for (const field of ['frontTireTemperatureK', 'rearTireTemperatureK', 'engineTemperatureK'] as const) for (const [i, value] of invalid.entries()) {
  test(`S08 ${field} invalid class ${i} rejects the whole observation`, () => {
    // Given an invalid supplied thermal field plus otherwise valid speed/time.
    const before = populated(), input = Object.freeze({...observation(0), temperaturesK: Object.freeze({...heat, [field]: value})});
    // When the observation is offered.
    assert.throws(() => appendSpeedPlot600(before, key, input), e => e instanceof HistoryInputError && e.field === field);
    // Then no partially accepted speed or thermal rewind is observable.
    assert.equal(before.speeds[0]?.timeS, 10); assert.equal(before.temperatures[0]?.timeS, 10);
  });
}
for (const [i, temperaturesK] of [null, undefined, false, [], {}, {frontTireTemperatureK: 300, rearTireTemperatureK: 310}].entries()) {
  test(`S09 malformed or incomplete supplied extended temperatures ${i} reject`, () => {
    // Given explicit malformed extended data, distinct from omitted extended data.
    const before = populated();
    // When supplied at a later time.
    assert.throws(() => appendSpeedPlot600(before, key, {...observation(11), temperaturesK}), HistoryInputError);
    // Then the retained speed prefix stays unchanged.
    assert.deepEqual(before.speeds.map(p => p.timeS), [10]);
  });
}
test('S10 default view is twenty seconds and early data uses the full window width', () => {
  // Given a successful observation at two seconds.
  const state = appendSpeedPlot600(createSpeedPlot600(key), key, observation(2));
  // When projected without an explicit window selection.
  const view = speedPlotView(state);
  // Then Qt displays 0..20 s, placing t=2 at 10% of the width.
  assert.equal(view.windowS, 20); assert.equal(view.leftS, 0); assert.equal(view.rightS, 20);
  assert.equal(view.speeds[0]?.xFraction, 0.1);
});
for (const [windowS, first] of [[5, 20], [10, 15], [20, 5]] as const) {
  test(`S11 window ${windowS} is an inclusive display filter with full retained history`, () => {
    // Given 26 successful host observations.
    const state = Array.from({length: 26}, (_, i) => i).reduce((s, i) => appendSpeedPlot600(s, key, observation(i)), createSpeedPlot600(key));
    Object.freeze(state.speeds); Object.freeze(state.temperatures); Object.freeze(state);
    // When selecting a display window.
    const view = speedPlotView(state, {windowS, showSpeed: true, showTemperature: true});
    // Then the left boundary is included and neither scientific sampling nor buffers change.
    assert.deepEqual(view.speeds.map(p => p.timeS), Array.from({length: 26 - first}, (_, i) => first + i));
    assert.equal(view.temperatures[0]?.timeS, first); assert.equal(state.speeds.length, 26); assert.equal(state.temperatures.length, 26);
  });
}
test('S12 channel toggles hide display only and preserve the Qt scale', () => {
  // Given a fast observation which determines the left scale.
  const state = appendSpeedPlot600(createSpeedPlot600(key), key, {...observation(10), speedMps: 20});
  // When both channels are hidden.
  const view = speedPlotView(state, {windowS: 5, showSpeed: false, showTemperature: false});
  // Then buffers remain intact and scale still derives from the retained window.
  assert.deepEqual(view.speeds, []); assert.deepEqual(view.temperatures, []); assert.equal(view.speedMaximumKmh, 72 * 1.1);
  assert.equal(state.speeds[0]?.speedKmh, 72); assert.equal(state.temperatures.length, 1);
});
test('S13 SI conversion is explicit and thermal values remain unclamped for clipping', () => {
  // Given frozen SI native fields including temperature beyond the display range.
  const input = Object.freeze({...observation(1), temperaturesK: Object.freeze({...heat, engineTemperatureK: 500})});
  // When recorded and projected as presentation data.
  const view = speedPlotView(appendSpeedPlot600(createSpeedPlot600(key), key, input));
  // Then speed is km/h, heat is Celsius, native input stays SI, and clipping belongs to the renderer.
  assert.equal(view.speeds[0]?.speedKmh, 36); assert.equal(view.temperatures[0]?.frontC, 300 - 273.15);
  assert.equal(view.temperatures[0]?.engineC, 500 - 273.15); assert.equal(input.speedMps, 10);
  assert.equal(input.temperaturesK.engineTemperatureK, 500); assert.equal(view.temperatureMinimumC, -40); assert.equal(view.temperatureMaximumC, 180);
  assert.equal(view.speedUnit, 'km/h'); assert.equal(view.temperatureUnit, '°C');
});
test('S14 native journal and artifact bytes survive GUI capacity, repeated views and window changes', () => {
  // Given 2001 frozen scientific samples but only three successful GUI observations.
  const journal = Object.freeze(Array.from({length: 2001}, (_, i) => Object.freeze({timeS: i / 100, speedMps: i, acceptedStep: i})));
  const bytes = new TextEncoder().encode(JSON.stringify(journal)), original = bytes.slice();
  const selected = [journal[0], journal[1000], journal[2000]]; let state = createSpeedPlot600(key);
  // When the host presents that sparse sequence and display controls repeatedly reproject it.
  for (const row of selected) {assert.ok(row); state = appendSpeedPlot600(state, key, {...row, engineAvailable: false});}
  for (let i = 0; i < 100; ++i) speedPlotView(state, {windowS: i % 2 ? 5 : 20, showSpeed: true, showTemperature: false});
  // Then observation count is three, with no backfill/decimation or journal truncation.
  assert.deepEqual(state.speeds.map(p => p.timeS), [0, 10, 20]); assert.equal(journal.length, 2001);
  assert.equal(journal[1000]?.speedMps, 1000); assert.deepEqual(bytes, original);
});
test('S15 unsupported engine visibility hides old engine values without fabricating zero', () => {
  // Given a later successful observation with engine availability disabled.
  const state = appendSpeedPlot600(populated(), key, {...observation(11), engineAvailable: false});
  // When projected.
  const view = speedPlotView(state);
  // Then tire channels survive while the stored engine values remain available only in history.
  assert.deepEqual(view.temperatures.map(p => p.engineC), [null, null]);
  assert.equal(view.temperatures[0]?.frontC, 300 - 273.15); assert.equal(state.temperatures[0]?.engineC, 350 - 273.15);
});
for (const field of ['timeS', 'speedMps'] as const) {
  test(`S16 omitted required ${field} is rejected rather than appended as zero`, () => {
    // Given a raw JavaScript observation with one required field omitted.
    const before = populated(), input = field === 'timeS' ? {speedMps: 10, engineAvailable: false} : {timeS: 11, engineAvailable: false};
    // When the untrusted payload crosses the runtime boundary.
    assert.throws(() => Reflect.apply(appendSpeedPlot600, undefined, [before, key, input]), e => e instanceof HistoryInputError && e.field === field);
    // Then no missing/zero sample was appended.
    assert.deepEqual(before.speeds.map(p => p.timeS), [10]);
  });
}
test('S17 malformed data at duplicate time is rejected at the input boundary', () => {
  // Given a valid last observation and an explicitly invalid new thermal field at the same time.
  const before = populated();
  // When the malformed duplicate is offered.
  assert.throws(() => appendSpeedPlot600(before, key, {...observation(10), temperaturesK: {frontTireTemperatureK: true}}), HistoryInputError);
  // Then typed input validation cannot be bypassed by time deduplication.
  assert.equal(before.engineAvailable, true); assert.equal(before.speeds.length, 1);
});
test('S18 empty view retains Qt axis defaults without fabricating a sample', () => {
  // Given no successful host observations.
  const state = createSpeedPlot600(key);
  // When projected with defaults.
  const view = speedPlotView(state);
  // Then the axes have Qt defaults and both channels remain empty.
  assert.equal(view.leftS, 0); assert.equal(view.rightS, 20); assert.equal(view.speedMaximumKmh, 40);
  assert.deepEqual(view.speeds, []); assert.deepEqual(view.temperatures, []);
});
test('S19 native EV unavailable engine null preserves both real tire channels', () => {
  // Given the native worker EV/unsupported-engine representation, with genuine tire temperatures.
  const temperaturesK = Object.freeze({...heat, engineTemperatureK: null});
  const input = Object.freeze({...observation(1), temperaturesK, engineAvailable: false});
  // When an accepted host observation is appended and projected.
  const state = appendSpeedPlot600(createSpeedPlot600(key), key, input), view = speedPlotView(state);
  // Then tire histories survive and no numeric engine placeholder/zero is fabricated.
  assert.equal(view.temperatures[0]?.frontC, 300 - 273.15); assert.equal(view.temperatures[0]?.rearC, 310 - 273.15);
  assert.equal(state.temperatures[0]?.engineC, null); assert.equal(view.temperatures[0]?.engineC, null);
  assert.equal(input.temperaturesK.engineTemperatureK, null);
});
