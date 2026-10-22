/* Ordinary scripts work under file://; all file text stays local. */
(function () {
  'use strict';
  const byId = id => document.getElementById(id);
  const canvas = byId('flow'), ctx = canvas.getContext('2d');
  const file = byId('file'), pause = byId('pause'), reset = byId('reset');
  const speed = byId('speed'), status = byId('status'), error = byId('error');
  const clock = byId('clock'), counts = byId('counts'), source = byId('source');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const backdrop = document.createElement('canvas'), background = backdrop.getContext('2d');
  const mask = document.createElement('canvas'), maskContext = mask.getContext('2d');
  const particleLimit = 800, defaultParticles = 400;
  let field = null, particles = [], playing = false, generation = 0;
  let raf = null, previous = null, time = 0, budget = false, transform = null;
  let backdropWidth = 0, backdropHeight = 0;
  let annotationFont = 14;

  function setStatus() {
    let message = '请选择本地 flow.json（最大 12 MiB）';
    if (field) message = !field.validCells.length ? '载入完成，但没有可插值的有效单元'
      : document.hidden ? '页面隐藏，示踪已暂停'
      : !playing ? '已暂停；可继续示踪' : budget ? '播放中 · 步数预算截断，仅累计实际推进时间'
        : '播放中 · 二维定常平均场示踪';
    if (status.textContent !== message) status.textContent = message;
    pause.textContent = playing ? '暂停示踪' : '继续示踪';
    pause.setAttribute('aria-pressed', String(playing));
    for (const control of [pause, reset, speed]) control.disabled = !field;
    clock.textContent = `示踪时间 ${time.toFixed(6)} s`;
  }

  function stopFrame() {
    if (raf !== null) cancelAnimationFrame(raf);
    raf = null; previous = null;
  }

  function schedule() {
    if (field && playing && !document.hidden && raf === null) raf = requestAnimationFrame(frame);
  }

  function seed(index, cycle = 0) {
    const cell = field.validCells[(index * 7919 + cycle * 104729) % field.validCells.length];
    const ix = cell % field.x.length, iz = Math.floor(cell / field.x.length);
    const fx = 0.05 + ((index * 37 + cycle * 13) % 997) / 997 * 0.9;
    const fz = 0.05 + ((index * 71 + cycle * 23) % 991) / 991 * 0.9;
    const point = {x: field.x[ix] + (field.x[ix + 1] - field.x[ix]) * fx,
      z: field.z[iz] + (field.z[iz + 1] - field.z[iz]) * fz};
    return {point, trail: [point], cycle};
  }

  function resetParticles() {
    stopFrame(); time = 0; budget = false;
    particles = field && field.validCells.length
      ? Array.from({length: Math.min(defaultParticles, particleLimit)}, (_, i) => seed(i)) : [];
    if (field) counts.textContent = `有效 ${field.validCount} / 无效 ${field.valid.length - field.validCount} 点 · ${particles.length} 粒子 · 每条最多 32 尾点`;
    setStatus(); draw(); schedule();
  }

  function clear() {
    stopFrame(); field = null; particles = []; playing = false; time = 0; budget = false;
    transform = null; backdropWidth = 0; source.textContent = ''; error.textContent = '';
    counts.textContent = '未载入数据'; setStatus(); draw();
  }

  function project(point) {
    return {x: transform.left + (point.x - field.x[0]) * transform.scale,
      z: transform.bottom - (point.z - field.z[0]) * transform.scale};
  }

  function buildBackdrop() {
    backdrop.width = canvas.width; backdrop.height = canvas.height;
    mask.width = canvas.width; mask.height = canvas.height;
    backdropWidth = canvas.width; backdropHeight = canvas.height;
    background.fillStyle = '#0b1520';
    background.fillRect(0, 0, canvas.width, canvas.height);
    if (!field) return;
    const dx = field.x[field.x.length - 1] - field.x[0];
    const dz = field.z[field.z.length - 1] - field.z[0];
    background.font = `${annotationFont}px system-ui`;
    const metrics = background.measureText('0.000');
    const ascent = metrics.actualBoundingBoxAscent || annotationFont * 0.8;
    const descent = metrics.actualBoundingBoxDescent || annotationFont * 0.2;
    const line = Math.max(annotationFont, ascent + descent), gap = line / 2;
    const tickWidth = Math.max(...[field.x[0], field.x.at(-1), field.z[0], field.z.at(-1)]
      .map(value => background.measureText(value.toFixed(3)).width));
    // Independent measured rows for the title, ticks and X caption. The same
    // scale still projects both physical axes; these are display margins only.
    const marginLeft = Math.min(tickWidth + 2 * gap, canvas.width * 0.6);
    const marginRight = Math.min(tickWidth / 2 + gap, canvas.width * 0.2);
    const marginTop = Math.min(line + 3 * gap, canvas.height * 0.3);
    const marginBottom = Math.min(2 * line + 3 * gap, canvas.height * 0.4);
    const availableWidth = canvas.width - marginLeft - marginRight;
    const availableHeight = canvas.height - marginTop - marginBottom;
    const scale = Math.min(availableWidth / dx, availableHeight / dz);
    const width = dx * scale, height = dz * scale;
    transform = {scale, left: marginLeft + (availableWidth - width) / 2,
      bottom: marginTop + (availableHeight + height) / 2};
    const left = transform.left, top = transform.bottom - height;
    // Build the mask once per field/size. No node/grid scan occurs per frame.
    background.fillStyle = '#344657'; background.fillRect(left, top, width, height);
    background.save(); background.beginPath(); background.rect(left, top, width, height); background.clip();
    background.strokeStyle = '#6d8091'; background.lineWidth = 1;
    background.beginPath();
    for (let x = left - height; x < left + width; x += 12) {
      background.moveTo(x, top + height); background.lineTo(x + height, top);
    }
    background.stroke(); background.restore();
    // Cache an opaque invalid-region overlay too: stroke width/antialiasing
    // cannot put visible smoke outside the valid interpolation cells.
    maskContext.drawImage(backdrop, left, top, width, height, left, top, width, height);
    background.fillStyle = '#122231';
    for (const cell of field.validCells) {
      const ix = cell % field.x.length, iz = Math.floor(cell / field.x.length);
      const p = project({x: field.x[ix], z: field.z[iz + 1]});
      const cellWidth = (field.x[ix + 1] - field.x[ix]) * scale;
      const cellHeight = (field.z[iz + 1] - field.z[iz]) * scale;
      background.fillRect(p.x, p.z, cellWidth, cellHeight);
      maskContext.clearRect(p.x, p.z, cellWidth, cellHeight);
    }
    background.strokeStyle = '#b6c8d9'; background.lineWidth = 1;
    background.beginPath(); background.moveTo(left, top); background.lineTo(left, top + height);
    background.lineTo(left + width, top + height); background.stroke();
    background.fillStyle = '#e0eaf4'; background.textAlign = 'left';
    background.fillText('Z (m)', gap, gap + ascent);
    background.textAlign = 'center';
    background.fillText('X (m)', left + width / 2, top + height + 2 * gap + line + ascent);
    const xIntervals = Math.max(1, Math.min(4, Math.floor(width / (tickWidth + 2 * gap))));
    for (let i = 0; i <= xIntervals; i++) {
      const x = field.x[0] + dx * i / xIntervals;
      background.fillText(x.toFixed(3), left + width * i / xIntervals, top + height + gap + ascent);
    }
    background.textAlign = 'right';
    const zIntervals = Math.max(1, Math.min(4, Math.floor(height / (line + gap))));
    for (let i = 0; i <= zIntervals; i++) {
      const z = field.z[0] + dz * i / zIntervals;
      background.fillText(z.toFixed(3), left - gap,
        top + height - height * i / zIntervals + (ascent - descent) / 2);
    }
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const cssWidth = Math.max(1, rect.width), cssHeight = Math.max(1, rect.height);
    // Apply buffer bounds with one scale: independent axis clamps would stretch
    // source metres when the bitmap is displayed at its CSS aspect ratio.
    const scale = Math.min(1600 / cssWidth, 900 / cssHeight,
      Math.max(1, 240 / cssWidth, 240 / cssHeight));
    const width = Math.max(1, Math.round(cssWidth * scale));
    const height = Math.max(1, Math.round(cssHeight * scale));
    const rootSize = parseFloat(getComputedStyle(document.documentElement).fontSize);
    // Convert intended CSS-pixel type to bitmap units even when the common
    // buffer scale expands a narrow canvas or caps a large one.
    const font = (Number.isFinite(rootSize) && rootSize > 0 ? rootSize * 0.875 : 14)
      * height / cssHeight;
    if (canvas.width !== width || canvas.height !== height || annotationFont !== font) {
      canvas.width = width; canvas.height = height; backdropWidth = 0;
      annotationFont = font;
    }
    draw();
  }

  function draw() {
    if (backdropWidth !== canvas.width || backdropHeight !== canvas.height) buildBackdrop();
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(backdrop, 0, 0);
    if (!field) {
      ctx.fillStyle = '#d6e3ef'; ctx.font = '16px system-ui';
      ctx.fillText('选择本地 flow.json 后显示源 X/Z 流场', 28, 54);
      ctx.fillText('X / Z: m · u_mean / w_mean: m/s', 28, 84);
      return;
    }
    ctx.strokeStyle = '#edf5ff'; ctx.fillStyle = '#edf5ff'; ctx.lineWidth = 1.1;
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    for (const particle of particles) {
      if (particle.trail.length === 1) {
        const p = project(particle.point); ctx.globalAlpha = 0.65;
        ctx.fillRect(p.x - 0.6, p.z - 0.6, 1.2, 1.2);
        continue;
      }
      ctx.globalAlpha = 0.75; ctx.beginPath();
      for (let i = 0; i < particle.trail.length; i++) {
        const p = project(particle.trail[i]);
        if (!i) ctx.moveTo(p.x, p.z); else ctx.lineTo(p.x, p.z);
      }
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    ctx.drawImage(mask, 0, 0);
  }

  function frame(timestamp) {
    raf = null;
    if (!field || !playing || document.hidden) {previous = null; return;}
    const wallDt = previous === null ? 0 : Math.min(0.05, Math.max(0, (timestamp - previous) / 1000));
    previous = timestamp;
    const rate = Number(speed.value);
    if (!Number.isFinite(rate) || rate < 0.005 || rate > 0.05) {invalidRate(); return;}
    let elapsed = 0; budget = false;
    try {
      if (wallDt > 0) {
        particles = particles.map((particle, index) => {
          const result = SmokeFlow.advance(field, particle.point, wallDt * rate);
          elapsed = Math.max(elapsed, result.elapsed);
          budget = budget || result.reason === 'budget';
          if (result.reason === 'invalid') return seed(index, particle.cycle + 1);
          particle.point = result.point;
          // Accepted endpoints retain the curved substep route. Rejected points
          // are never appended; recycling starts a new disconnected trail.
          for (const point of result.path) {
            particle.trail.push(point);
            if (particle.trail.length > 32) particle.trail.shift();
          }
          return particle;
        });
        time += elapsed;
      }
      setStatus(); draw(); schedule();
    } catch (failure) {fail(failure);}
  }

  function fail(failure) {
    clear(); error.textContent = `加载或示踪失败：${failure.message}`;
    status.textContent = '失败；旧场已清空，请重新选择本地包';
  }

  function install(value) {
    const validated = SmokeFlow.validatePackage(value);
    field = validated; playing = !reducedMotion && field.validCells.length > 0; backdropWidth = 0;
    source.textContent = `来源：${field.source.id}\n作者：${field.source.authors.join(' · ')}\n`
      + `成员：${field.source.member}\n原件 SHA256：${field.source.sha256}\n`
      + `许可：${field.source.license} · provenance=${field.source.provenance}\n`
      + `来源 URL（仅文字，不请求）：${field.source.url}\n本地包，未独立验真；完整源 ZIP 未独立验真。`;
    resetParticles();
  }

  file.addEventListener('change', async () => {
    const current = ++generation;
    const selected = file.files[0]; clear();
    if (!selected) return;
    status.textContent = '正在读取与校验本地包…';
    try {
      if (selected.size > 12 * 1024 * 1024) throw new Error('文件超过 12 MiB 上限');
      const text = await selected.text();
      if (current !== generation) return;
      if (new TextEncoder().encode(text).length > 12 * 1024 * 1024) throw new Error('文件超过 12 MiB 上限');
      install(JSON.parse(text));
    } catch (failure) {if (current === generation) fail(failure);}
  });
  pause.addEventListener('click', () => {
    if (!field) return;
    playing = !playing; stopFrame(); setStatus(); schedule();
  });
  reset.addEventListener('click', () => {if (field) resetParticles();});
  function invalidRate() {
    error.textContent = '慢放倍率须为 0.005–0.05 之间的有限数字';
    playing = false; stopFrame(); setStatus();
  }
  speed.addEventListener('input', () => {
    const value = Number(speed.value);
    if (!Number.isFinite(value) || value < 0.005 || value > 0.05) invalidRate();
    else {error.textContent = ''; previous = null;}
  });
  document.addEventListener('visibilitychange', () => {stopFrame(); setStatus(); schedule();});
  window.addEventListener('resize', resize);
  // Native size/font changes also occur on paused pages without a window
  // resize. Both observers reuse the bounded buffer/cache invalidation path.
  const sizeObserver = new ResizeObserver(resize);
  sizeObserver.observe(canvas); sizeObserver.observe(document.documentElement);
  const fontObserver = new MutationObserver(resize);
  fontObserver.observe(document.documentElement, {attributes: true, attributeFilter: ['style', 'class']});
  clear(); resize();
  const embedded = byId('flow-data').textContent.trim();
  if (embedded && !embedded.startsWith('<!--')) {
    try {
      if (new TextEncoder().encode(embedded).length > 12 * 1024 * 1024) throw new Error('包超过 12 MiB 上限');
      install(JSON.parse(embedded));
    } catch (failure) {fail(failure);}
  }
})();
