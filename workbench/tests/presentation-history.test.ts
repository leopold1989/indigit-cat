import test from 'node:test';
import assert from 'node:assert/strict';
import {cardPanelView, createCardPanel120, HistoryInputError, pushCardPanel120} from '../src/ui/presentation-history.ts';
import type {CardPanel120, CardTelemetry} from '../src/ui/presentation-history.ts';

const key = {runId: 'run_card', generation: 2, side: 'A'} as const;
function populated(): CardPanel120 {
  return pushCardPanel120(createCardPanel120(key), key, {timeS: 10, speedKmh: 36, distanceM: 100});
}
test('C01 FIFO retains the last 120 host observations after 131 updates', () => {
  // Given a host-observation sequence longer than the QML trend capacity.
  const inputs = Object.freeze(Array.from({length: 131}, (_, i) => Object.freeze({timeS: i, speedKmh: i})));
  // When each host observation is delivered once.
  const state = inputs.reduce((s, input) => pushCardPanel120(s, key, input), createCardPanel120(key));
  // Then FIFO eviction differs from endpoint-preserving journal decimation.
  assert.deepEqual(state.speedKmh, Array.from({length: 120}, (_, i) => i + 11));
  assert.equal(inputs.length, 131);
});
test('C02 an identical adjacent pair does not append', () => {
  // Given an accepted speed/time pair.
  const before = populated();
  // When only distance changes at the same pair.
  const next = pushCardPanel120(before, key, {timeS: 10, speedKmh: 36, distanceM: 101});
  // Then host fields replace but the speed history does not grow.
  assert.deepEqual(next.speedKmh, [36]); assert.equal(next.current.distanceM, 101);
});
test('C03 changed speed at identical time appends unlike SpeedPlot', () => {
  // Given an accepted pair.
  const before = populated();
  // When speed changes at the same simulation time.
  const next = pushCardPanel120(before, key, {timeS: 10, speedKmh: 72});
  // Then both observations remain.
  assert.deepEqual(next.speedKmh, [36, 72]);
});
test('C04 equal speed at changed time appends', () => {
  // Given a steady speed.
  const before = populated();
  // When a later observation has the same speed.
  const next = pushCardPanel120(before, key, {timeS: 11, speedKmh: 36});
  // Then deduplication considers time too.
  assert.deepEqual(next.speedKmh, [36, 36]);
});
test('C05 deduplication is adjacent rather than a global unique set', () => {
  // Given a changed speed at an unchanged time.
  const before = pushCardPanel120(populated(), key, {timeS: 10, speedKmh: 72});
  // When the earlier pair appears again after that change.
  const next = pushCardPanel120(before, key, {timeS: 10, speedKmh: 36});
  // Then the nonadjacent repeat is a new GUI observation.
  assert.deepEqual(next.speedKmh, [36, 72, 36]);
});
test('C06 a backwards time with speed resets before appending genuine zero', () => {
  // Given an existing trend.
  const before = populated();
  // When time rewinds and speed is exactly zero.
  const next = pushCardPanel120(before, key, {timeS: 0, speedKmh: 0});
  // Then only the new zero observation remains.
  assert.deepEqual(next.speedKmh, [0]); assert.equal(next.lastTimeS, 0);
});
test('C07 a time-only rewind replaces current fields without resetting the cursor', () => {
  // Given a prior speed observation.
  const before = populated();
  // When the host supplies a backwards time without speed.
  const next = pushCardPanel120(before, key, {timeS: 0});
  // Then Qt keeps its previous trend/cursor and reports current speed/distance missing.
  assert.deepEqual(next.speedKmh, [36]); assert.equal(next.lastTimeS, 10);
  assert.equal(next.lastSpeedKmh, 36); assert.deepEqual(next.current, {timeS: 0, speedKmh: undefined, distanceM: undefined});
});
test('C08 a speed after a missing-speed refresh compares with the last speed-bearing time', () => {
  // Given a time-only update which did not advance the speed cursor.
  const before = pushCardPanel120(populated(), key, {timeS: 100});
  // When a speed-bearing update arrives at time 11.
  const next = pushCardPanel120(before, key, {timeS: 11, speedKmh: 40});
  // Then time 11 is compared with 10, not 100, and keeps the prefix.
  assert.deepEqual(next.speedKmh, [36, 40]);
});
test('C09 omitted time is distinct from numeric zero', () => {
  // Given a speed with explicitly zero time.
  const before = pushCardPanel120(createCardPanel120(key), key, {timeS: 0, speedKmh: 5});
  // When the same speed has missing time.
  const next = pushCardPanel120(before, key, {speedKmh: 5});
  // Then missing time appends and is retained as missing.
  assert.deepEqual(next.speedKmh, [5, 5]); assert.equal(next.lastTimeS, undefined);
});
test('C10 repeated missing-time speed deduplicates', () => {
  // Given one untimed speed observation.
  const before = pushCardPanel120(createCardPanel120(key), key, {speedKmh: 5});
  // When the identical untimed speed repeats.
  const next = pushCardPanel120(before, key, {speedKmh: 5});
  // Then no zero-time or duplicate observation is fabricated.
  assert.deepEqual(next.speedKmh, [5]);
});
test('C11 a valid time following missing time cannot infer a rewind', () => {
  // Given the last speed-bearing observation had no time.
  const before = pushCardPanel120(populated(), key, {speedKmh: 72});
  // When a negative but finite time accompanies the next speed.
  const next = pushCardPanel120(before, key, {timeS: -1, speedKmh: 3});
  // Then Qt has no valid previous time to compare and keeps the prefix.
  assert.deepEqual(next.speedKmh, [36, 72, 3]);
});
const invalid = [true, false, '12', '', null, undefined, NaN, Infinity, -Infinity, {}, [], 12n] as const;
for (const field of ['speedKmh', 'timeS', 'distanceM'] as const) for (const [i, value] of invalid.entries()) {
  test(`C12 ${field} invalid class ${i} rejects atomically even with rewind`, () => {
    // Given immutable accepted data and one malformed supplied numeric field.
    const before = populated(); Object.freeze(before.current); Object.freeze(before.speedKmh); Object.freeze(before);
    const input: CardTelemetry = Object.freeze({timeS: 0, speedKmh: 0, distanceM: 0, [field]: value});
    // When validation precedes both replacement and backwards-time handling.
    assert.throws(() => pushCardPanel120(before, key, input), e => e instanceof HistoryInputError && e.field === field);
    // Then the old fields, cursor and history survive intact.
    assert.deepEqual(before.current, {timeS: 10, speedKmh: 36, distanceM: 100});
    assert.deepEqual(before.speedKmh, [36]); assert.equal(before.lastTimeS, 10);
  });
}
test('C13 an empty update leaves history but displays missing current readings', () => {
  // Given an existing trend.
  const before = populated();
  // When the accepted host snapshot omits all three fields.
  const view = cardPanelView(pushCardPanel120(before, key, {}));
  // Then the current reading and the last history sample remain distinct.
  assert.equal(view.current.speedKmh, undefined); assert.equal(view.latestSpeedKmh, 36);
  assert.deepEqual(view.points.map(p => p.speedKmh), [36]);
});
test('C14 card spacing uses sample indices despite irregular or absent times', () => {
  // Given irregular host times, then an untimed speed.
  const state = [{timeS: 1, speedKmh: 2}, {timeS: 100, speedKmh: 4}, {speedKmh: 6}]
    .reduce((s, input) => pushCardPanel120(s, key, input), createCardPanel120(key));
  // When projected for QML-equivalent rendering.
  const view = cardPanelView(state);
  // Then equal index spacing and km/h values are explicit.
  assert.deepEqual(view.points.map(p => p.xFraction), [0, 0.5, 1]); assert.equal(view.unit, 'km/h');
});
test('C15 a singleton is centered and negative speeds retain a finite one-unit scale', () => {
  // Given a single reverse speed.
  const state = pushCardPanel120(createCardPanel120(key), key, {speedKmh: -5});
  // When projected.
  const view = cardPanelView(state);
  // Then the QML scale and singleton position are exact.
  assert.equal(view.points[0]?.xFraction, 0.5); assert.equal(view.lowerBound, -5); assert.equal(view.upperBound, -4);
});
test('C16 empty history has no plausible scale or latest reading', () => {
  // Given no speed observations.
  const state = createCardPanel120(key);
  // When projected.
  const view = cardPanelView(state);
  // Then null explicitly represents the QML NaN/empty sentinel.
  assert.deepEqual(view.points, []); assert.equal(view.latestSpeedKmh, null);
  assert.equal(view.lowerBound, null); assert.equal(view.upperBound, null);
});
test('C17 SI conversion occurs only in a presentation copy without modifying scientific records', () => {
  // Given a frozen SI journal plus independent artifact bytes.
  const journal = Object.freeze([Object.freeze({timeS: 2, speedMps: 10, positionM: 20})]);
  const bytes = new TextEncoder().encode(JSON.stringify(journal)), original = bytes.slice();
  const row = journal[0]; assert.ok(row);
  // When its one accepted host observation is converted for the card.
  const state = pushCardPanel120(createCardPanel120(key), key, Object.freeze({timeS: row.timeS, speedKmh: row.speedMps * 3.6, distanceM: row.positionM}));
  // Then native SI data/bytes survive and the presentation is km/h.
  assert.deepEqual(state.speedKmh, [36]); assert.equal(journal[0]?.speedMps, 10); assert.deepEqual(bytes, original);
});
