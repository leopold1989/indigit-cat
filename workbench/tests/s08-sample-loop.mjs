/** Single-loop S08 sampler. Pauses only the sampling instance. Does not replace global rAF or fake time. */

export function createAbortState(release = () => {}) {
  return {reason: '', reject: null, raf: 0, release};
}

export function bindAbort(canvas, abortState, release, env = globalThis) {
  const doc = env.document;
  const win = env.window ?? env;
  const fail = reason => {
    if (abortState.reason) return;
    abortState.reason = reason;
    if (typeof abortState.reject === 'function') abortState.reject(new Error(reason));
  };
  const onHide = () => { if (doc.visibilityState !== 'visible') fail('document.visibilityState is not visible'); };
  const onBlur = () => fail('the Vessel page does not have focus');
  const onResize = () => fail('canvas size changed');
  const onLost = event => { event.preventDefault?.(); fail('WebGL context lost'); };
  doc.addEventListener('visibilitychange', onHide);
  win.addEventListener('blur', onBlur);
  win.addEventListener('resize', onResize);
  canvas.addEventListener('webglcontextlost', onLost);
  abortState.release = () => {
    doc.removeEventListener('visibilitychange', onHide);
    win.removeEventListener('blur', onBlur);
    win.removeEventListener('resize', onResize);
    canvas.removeEventListener('webglcontextlost', onLost);
    if (abortState.raf) {
      (env.cancelAnimationFrame ?? cancelAnimationFrame)(abortState.raf);
      abortState.raf = 0;
    }
    release();
  };
}

function ordinaryFrame(frame) {
  return {
    rendered: true,
    calls: frame.calls,
    triangles: frame.triangles,
    geometries: frame.geometries,
    textures: frame.textures,
    programs: frame.programs,
    drawingBufferWidth: frame.drawingBufferWidth,
    drawingBufferHeight: frame.drawingBufferHeight,
    camera: frame.camera ?? frame.pose?.camera ?? null,
    hoodDeg: frame.hoodDeg ?? frame.pose?.hoodDeg ?? frame.pose?.hood ?? null,
    visibleSupports: frame.visibleSupports ?? frame.pose?.visibleSupports ?? null,
    supportDeg: frame.supportDeg ?? frame.pose?.supportDeg ?? null,
    detailNear: frame.detailNear ?? null,
  };
}

export function recordLoop(durationMs, onFrame, abortState, clock = globalThis) {
  const schedule = clock.requestAnimationFrame?.bind(clock) ?? requestAnimationFrame;
  const cancel = clock.cancelAnimationFrame?.bind(clock) ?? cancelAnimationFrame;
  return new Promise((resolve, reject) => {
    abortState.reject = reject;
    const timestamps = [];
    const trajectory = [];
    const frames = [];
    let origin = null;
    const tick = now => {
      abortState.raf = 0;
      try {
        if (abortState.reason) throw new Error(abortState.reason);
        if (origin === null) origin = now;
        const elapsed = now - origin;
        if (!(elapsed >= 0)) throw new Error('motion time is negative before the first real frame');
        const frame = onFrame(elapsed);
        timestamps.push(now);
        trajectory.push(frame.pose);
        frames.push(ordinaryFrame(frame));
        if (timestamps.length < 2 || now - timestamps[0] < durationMs) abortState.raf = schedule(tick);
        else resolve({timestamps, trajectory, frames});
      } catch (error) {
        reject(error);
      }
    };
    if (abortState.reason) {
      reject(new Error(abortState.reason));
      return;
    }
    abortState.raf = schedule(tick);
  }).finally(() => {
    if (abortState.raf) {
      cancel(abortState.raf);
      abortState.raf = 0;
    }
    abortState.reject = null;
  });
}

export async function withSampledScene(scene, load, run, abortState) {
  try {
    await load(scene);
    if (abortState.reason) throw new Error(abortState.reason);
    scene.beginSampling();
    return await run(scene);
  } finally {
    try { scene.endSampling?.(); }
    finally { abortState.release(); }
  }
}
