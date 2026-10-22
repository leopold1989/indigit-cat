/* Source-X/Z mean-field tracing only. No force or vehicle integration. */
(function (root) {
  'use strict';
  const SOURCE = {
    id: '10.17028/rd.lboro.12881213.v1;file=24605960',
    sha256: '25a150c29bfc0c978b4d4a4d54157b8ed870c2869b12e588253f51c195f2b7dc',
    member: 'FlowField_Mean/FASTBACK_Y=0_FlowField_Mean.dat',
    url: 'https://ndownloader.figshare.com/files/24605960',
    license: 'CC-BY-NC-4.0', authors: ['Varney', 'Passmore', 'Wittmeier', 'Kuthada'],
    provenance: 'measured',
  };

  function requireValue(condition, message) {
    if (!condition) throw new Error(message);
  }
  function keys(value, expected) {
    requireValue(value !== null && typeof value === 'object' && !Array.isArray(value)
      && Object.keys(value).length === expected.length
      && expected.every(key => Object.hasOwn(value, key)), '包字段缺失或不受支持');
  }
  function bounded(value) {
    return typeof value === 'number' && Number.isFinite(value) && Math.abs(value) <= 1e6;
  }

  function validatePackage(value) {
    keys(value, ['schema', 'source', 'scientificState', 'map_eligible', 'frame', 'units',
      'y_m', 'x', 'z', 'u', 'w', 'valid']);
    requireValue(value.schema === 'mean-flow-2d-1'
      && value.scientificState === 'unvalidated' && value.map_eligible === false
      && value.frame === 'source_xz' && value.y_m === 0, '包 schema / 科学状态 / 坐标系不符');
    keys(value.units, ['position', 'velocity']);
    requireValue(value.units.position === 'm' && value.units.velocity === 'm/s', '包单位不符');
    keys(value.source, Object.keys(SOURCE));
    for (const [key, expected] of Object.entries(SOURCE)) {
      requireValue(key === 'authors'
        ? Array.isArray(value.source.authors) && value.source.authors.length === 4
          && expected.every((name, index) => value.source.authors[index] === name)
        : value.source[key] === expected, `未登记来源字段：${key}`);
    }
    requireValue(Array.isArray(value.x) && Array.isArray(value.z)
      && value.x.length >= 2 && value.z.length >= 2
      && value.x.length * value.z.length <= 150000, '网格尺寸须为 2×2 至 150000 节点');
    let minSpacing = Infinity;
    for (const axis of [value.x, value.z]) {
      for (let i = 0; i < axis.length; i++) {
        requireValue(bounded(axis[i]), '坐标须有限且绝对值不超过 1e6');
        if (i) {
          const spacing = axis[i] - axis[i - 1];
          requireValue(spacing >= 1e-12, '坐标轴须递增，间距至少 1e-12');
          minSpacing = Math.min(minSpacing, spacing);
        }
      }
    }
    const count = value.x.length * value.z.length;
    requireValue(['u', 'w', 'valid'].every(key => Array.isArray(value[key])
      && value[key].length === count), '速度 / mask 数组长度不符');
    let maxSpeed = 0, validCount = 0;
    for (let i = 0; i < count; i++) {
      requireValue(typeof value.valid[i] === 'boolean', 'valid 必须为布尔值');
      if (value.valid[i]) {
        requireValue(bounded(value.u[i]) && bounded(value.w[i]), '有效速度须有限且绝对值不超过 1e6');
        maxSpeed = Math.max(maxSpeed, Math.hypot(value.u[i], value.w[i]));
        validCount++;
      } else requireValue(value.u[i] === null && value.w[i] === null, '无效速度必须为 null');
    }
    const nx = value.x.length, nz = value.z.length, validCells = [], cellValid = [];
    for (let iz = 0; iz < nz - 1; iz++) {
      for (let ix = 0; ix < nx - 1; ix++) {
        const index = iz * nx + ix;
        const valid = [index, index + 1, index + nx, index + nx + 1]
          .every(i => value.valid[i]);
        cellValid.push(valid);
        if (valid) validCells.push(index);
      }
    }
    // Own immutable snapshots: caller mutations cannot invalidate cached bounds.
    const field = {...value, minSpacing, maxSpeed, validCount,
      validCells: Object.freeze(validCells), cellValid: Object.freeze(cellValid),
      source: Object.freeze({...SOURCE, authors: Object.freeze([...SOURCE.authors])}),
      units: Object.freeze({...value.units})};
    for (const key of ['x', 'z', 'u', 'w', 'valid']) field[key] = Object.freeze([...value[key]]);
    return Object.freeze(field);
  }

  function locate(axis, value) {
    if (!Number.isFinite(value) || value < axis[0] || value > axis[axis.length - 1]) return -1;
    let low = 0, high = axis.length - 1;
    while (high - low > 1) {
      const middle = (low + high) >> 1;
      if (axis[middle] <= value) low = middle;
      else high = middle;
    }
    return low;
  }

  function sample(field, x, z) {
    const ix = locate(field.x, x), iz = locate(field.z, z), nx = field.x.length;
    if (ix < 0 || iz < 0 || !field.cellValid[iz * (nx - 1) + ix]) return null;
    const tx = (x - field.x[ix]) / (field.x[ix + 1] - field.x[ix]);
    const tz = (z - field.z[iz]) / (field.z[iz + 1] - field.z[iz]);
    const index = iz * nx + ix;
    function interpolate(values) {
      const a = values[index] * (1 - tx) + values[index + 1] * tx;
      const b = values[index + nx] * (1 - tx) + values[index + nx + 1] * tx;
      return a * (1 - tz) + b * tz;
    }
    const u = interpolate(field.u), w = interpolate(field.w);
    requireValue(Number.isFinite(u) && Number.isFinite(w), '插值结果非有限');
    return {u, w};
  }

  function segmentClear(field, a, b) {
    const nx = field.x.length;
    function validAt(x, z) {
      const ix = locate(field.x, x), iz = locate(field.z, z);
      return ix >= 0 && iz >= 0 && field.cellValid[iz * (nx - 1) + ix];
    }
    const ax = locate(field.x, a.x), az = locate(field.z, a.z);
    const bx = locate(field.x, b.x), bz = locate(field.z, b.z);
    if (ax < 0 || az < 0 || bx < 0 || bz < 0
      || !field.cellValid[az * (nx - 1) + ax] || !field.cellValid[bz * (nx - 1) + bx]) return false;
    // A rectangle is convex: staying in one validated cell needs no further
    // interpolation or boundary checks. Only boundary crossings use the cuts.
    if (ax === bx && az === bz) return true;
    const cuts = [0, 1];
    for (const [axis, key] of [[field.x, 'x'], [field.z, 'z']]) {
      if (a[key] === b[key]) continue;
      const first = locate(axis, Math.min(a[key], b[key]));
      const last = locate(axis, Math.max(a[key], b[key]));
      for (let i = first + 1; i <= last; i++) {
        cuts.push((axis[i] - a[key]) / (b[key] - a[key]));
      }
    }
    cuts.sort((a, b) => a - b);
    // Boundary samples are deliberately conservative where an invalid cell is
    // touched. Interval midpoints prevent diagonal shortcuts across mask cells.
    for (let i = 1; i < cuts.length; i++) {
      for (const t of [cuts[i], (cuts[i - 1] + cuts[i]) / 2]) {
        if (!validAt(a.x + (b.x - a.x) * t, a.z + (b.z - a.z) * t)) return false;
      }
    }
    return true;
  }

  function advance(field, point, dt) {
    requireValue(point && Number.isFinite(point.x) && Number.isFinite(point.z)
      && typeof dt === 'number' && Number.isFinite(dt) && dt >= 0, '示踪输入须有限，dt 不得为负');
    let current = {x: point.x, z: point.z}, elapsed = 0;
    const path = [];
    const result = reason => ({point: current, elapsed, reason, path});
    if (!sample(field, current.x, current.z)) return result('invalid');
    if (field.maxSpeed === 0 || dt === 0) {
      elapsed = dt;
      return result('complete');
    }
    const maxStep = field.minSpacing / (4 * field.maxSpeed);
    requireValue(Number.isFinite(maxStep) && maxStep > 0, '示踪步长中间结果须为有限正数');
    for (let step = 0; step < 128 && elapsed < dt; step++) {
      const h = Math.min(dt - elapsed, maxStep);
      requireValue(h > 0 && elapsed + h > elapsed, '示踪步长不能以有限精度推进');
      const start = sample(field, current.x, current.z);
      const middle = {x: current.x + start.u * h / 2, z: current.z + start.w * h / 2};
      const velocity = sample(field, middle.x, middle.z);
      if (!velocity || !segmentClear(field, current, middle)) return result('invalid');
      const end = {x: current.x + velocity.u * h, z: current.z + velocity.w * h};
      requireValue(Number.isFinite(end.x) && Number.isFinite(end.z), '示踪结果非有限');
      if (!segmentClear(field, middle, end) || !segmentClear(field, current, end)) return result('invalid');
      current = end; elapsed += h; path.push(current);
    }
    return result(elapsed < dt ? 'budget' : 'complete');
  }

  const api = Object.freeze({validatePackage, sample, advance});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.SmokeFlow = api;
})(globalThis);
