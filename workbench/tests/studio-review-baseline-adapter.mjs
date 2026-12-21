/**
 * Read the four original product-paint frames with 792af392's own StudioView and loader.
 * This file does not call captureReviewFrame, setReviewUserDistance, or other S02-only APIs,
 * and it does not treat the current build as that older build.
 *
 * Cameras, the display request, device pixel ratio, and lights match the review contract.
 * The adapter sets that version's renderer and camera, then calls render and readPixels.
 */
export const BASELINE_COMMIT = '792af392595c990ed01a33997a928387ee027de6';

export const BASELINE_REQUEST = Object.freeze({
  object: 'body', mode: 0, phaseDeg: 0, hoodDeg: 0, electric: false, effects: false,
});

export const BASELINE_CANVAS = Object.freeze({width: 1280, height: 720, devicePixelRatio: 1, fovDeg: 28, near: 0.05, far: 500});

export const BASELINE_LIGHTS = Object.freeze({
  hemisphere: Object.freeze({sky: 0xd7e7f6, ground: 0x1b242e, intensity: 0.72}),
  roof: Object.freeze({color: 0xf7f4ee, intensity: 1.15, position: Object.freeze([0.4, -0.2, 8])}),
  side: Object.freeze({color: 0xd5e2f0, intensity: 0.72, position: Object.freeze([0.2, 7.5, 2.4])}),
  rim: Object.freeze({color: 0x8eb7e8, intensity: 0.55, position: Object.freeze([-7.2, 1.2, 2.6])}),
});

/** The four original shots. Positions are the review cameras hero, wheel, roof, and hidden. */
export const BASELINE_REVIEW_CAMERAS = Object.freeze([
  Object.freeze({id: 'hero', position: Object.freeze([4.95, -4.85, 2.32]), target: Object.freeze([0, 0, 0.71]), hideWheels: false}),
  Object.freeze({id: 'wheel', position: Object.freeze([1.68, -2.18, 0.54]), target: Object.freeze([1.4, -0.85, 0.4]), hideWheels: false}),
  Object.freeze({id: 'roof', position: Object.freeze([-1.97, -3, 1.63]), target: Object.freeze([-0.82, -0.6, 1.1]), hideWheels: false}),
  Object.freeze({id: 'hidden', position: Object.freeze([3.2, -4.75, 1.95]), target: Object.freeze([0, 0, 0.71]), hideWheels: true}),
]);

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(bytes) {
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) c = CRC_TABLE[(c ^ bytes[i]) & 255] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function adler32(bytes) {
  let a = 1;
  let b = 0;
  for (let i = 0; i < bytes.length; i += 1) {
    a = (a + bytes[i]) % 65521;
    b = (b + a) % 65521;
  }
  return ((b << 16) | a) >>> 0;
}

function pngChunk(type, data) {
  const out = new Uint8Array(12 + data.length);
  const view = new DataView(out.buffer);
  view.setUint32(0, data.length);
  out[4] = type.charCodeAt(0);
  out[5] = type.charCodeAt(1);
  out[6] = type.charCodeAt(2);
  out[7] = type.charCodeAt(3);
  out.set(data, 8);
  view.setUint32(8 + data.length, crc32(out.subarray(4, 8 + data.length)));
  return out;
}

function zlibStore(data) {
  const blocks = [Uint8Array.of(0x78, 0x01)];
  let offset = 0;
  if (data.length === 0) blocks.push(Uint8Array.of(1, 0, 0, 0xff, 0xff));
  while (offset < data.length) {
    const size = Math.min(65535, data.length - offset);
    const block = new Uint8Array(5 + size);
    block[0] = offset + size >= data.length ? 1 : 0;
    block[1] = size & 255;
    block[2] = (size >> 8) & 255;
    const complement = size ^ 0xffff;
    block[3] = complement & 255;
    block[4] = (complement >> 8) & 255;
    block.set(data.subarray(offset, offset + size), 5);
    blocks.push(block);
    offset += size;
  }
  const tail = new Uint8Array(4);
  new DataView(tail.buffer).setUint32(0, adler32(data));
  blocks.push(tail);
  const length = blocks.reduce((sum, block) => sum + block.length, 0);
  const zlib = new Uint8Array(length);
  let cursor = 0;
  for (const block of blocks) { zlib.set(block, cursor); cursor += block.length; }
  return zlib;
}

/** Same PNG bytes as the candidate encoder: top-down rows, one filter byte, stored zlib. */
export function encodeReviewPng(rgba, width, height) {
  if (width < 1 || height < 1 || rgba.length !== width * height * 4) throw new Error('RGBA 长度与画布不一致。');
  const rowBytes = width * 4;
  const raw = new Uint8Array(height * (1 + rowBytes));
  for (let y = 0; y < height; y += 1) {
    const src = (height - 1 - y) * rowBytes;
    const dest = y * (1 + rowBytes);
    raw[dest] = 0;
    raw.set(rgba.subarray(src, src + rowBytes), dest + 1);
  }
  const ihdr = new Uint8Array(13);
  const header = new DataView(ihdr.buffer);
  header.setUint32(0, width);
  header.setUint32(4, height);
  ihdr[8] = 8;
  ihdr[9] = 6;
  const signature = Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10);
  const parts = [signature, pngChunk('IHDR', ihdr), pngChunk('IDAT', zlibStore(raw)), pngChunk('IEND', new Uint8Array())];
  const png = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let cursor = 0;
  for (const part of parts) { png.set(part, cursor); cursor += part.length; }
  return png;
}

export function assessBaselineModule(viewModule, loaderModule) {
  if (!viewModule || !loaderModule) return {ok: false, reason: '原始编译产物没有 StudioView 或 loader。'};
  const studio = viewModule.StudioView;
  if (typeof viewModule.captureReviewFrame === 'function' || typeof viewModule.captureDetailNear === 'function' || typeof viewModule.requiredReviewShots === 'function' || typeof viewModule.setReviewUserDistance === 'function') {
    return {ok: false, reason: '加载到的不是 792af392 的编译产物，不能把它当成原始对照。'};
  }
  if (typeof studio === 'function' && typeof studio.prototype?.captureReviewFrame === 'function') {
    return {ok: false, reason: '这是本阶段的 StudioView，不能把它当成 792af392。'};
  }
  if (typeof studio !== 'function') return {ok: false, reason: '原始编译产物没有 StudioView。'};
  if (typeof loaderModule.loadNativeDisplay !== 'function') return {ok: false, reason: '原始编译产物没有 loadNativeDisplay。'};
  return {ok: true, reason: ''};
}

function moduleHref(moduleBase, name) {
  return new URL(name, new URL(moduleBase, location.origin)).href;
}

function applyKnownLights(scene) {
  const hemisphere = scene?.children?.find(child => child.isHemisphereLight);
  const directional = scene?.children?.filter(child => child.isDirectionalLight) ?? [];
  if (!hemisphere || directional.length < 3) return {ok: false, reason: '原始视图缺少既有工作室灯光。'};
  hemisphere.color.setHex(BASELINE_LIGHTS.hemisphere.sky);
  hemisphere.groundColor.setHex(BASELINE_LIGHTS.hemisphere.ground);
  hemisphere.intensity = BASELINE_LIGHTS.hemisphere.intensity;
  const spec = [BASELINE_LIGHTS.roof, BASELINE_LIGHTS.side, BASELINE_LIGHTS.rim];
  for (let index = 0; index < 3; index += 1) {
    const light = directional[index];
    const item = spec[index];
    light.color.setHex(item.color);
    light.intensity = item.intensity;
    light.position.set(item.position[0], item.position[1], item.position[2]);
  }
  return {ok: true, reason: ''};
}

async function sha256Hex(bytes) {
  const copy = new Uint8Array(bytes.byteLength);
  copy.set(bytes);
  const digest = await crypto.subtle.digest('SHA-256', copy);
  return [...new Uint8Array(digest)].map(byte => byte.toString(16).padStart(2, '0')).join('');
}

function gpuName(gl) {
  const ext = gl.getExtension('WEBGL_debug_renderer_info');
  const value = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  return typeof value === 'string' && value.trim() ? value : 'unavailable';
}

async function renderShot(view, shot, gitSha, packet, requestId, notes) {
  const camera = view.camera;
  const renderer = view.renderer;
  const controls = view.controls;
  if (!camera || !renderer || typeof renderer.render !== 'function' || typeof renderer.getContext !== 'function' || !view.scene) {
    return {ok: false, reason: '原始 StudioView 没有可设置的 renderer 或 camera。'};
  }
  if (typeof view.setHidden !== 'function') return {ok: false, reason: '原始 StudioView 没有 setHidden，hidden 帧不能拍。'};
  view.setHidden(shot.hideWheels ? ['wheels'] : [], []);
  if (typeof view.setWireframe === 'function') view.setWireframe(false);
  if (typeof view.setReviewSurface === 'function') view.setReviewSurface('paint');
  camera.up.set(0, 0, 1);
  camera.fov = BASELINE_CANVAS.fovDeg;
  camera.aspect = BASELINE_CANVAS.width / BASELINE_CANVAS.height;
  camera.near = BASELINE_CANVAS.near;
  camera.far = BASELINE_CANVAS.far;
  camera.zoom = 1;
  camera.position.set(shot.position[0], shot.position[1], shot.position[2]);
  if (controls?.target?.set) controls.target.set(shot.target[0], shot.target[1], shot.target[2]);
  camera.lookAt(shot.target[0], shot.target[1], shot.target[2]);
  camera.updateProjectionMatrix();
  if (typeof controls?.update === 'function') controls.update();
  if (typeof view.updateDetail === 'function') view.updateDetail();
  else if (!notes.includes('原始 StudioView 没有 updateDetail，近景可见性保持 show 之后的状态。')) notes.push('原始 StudioView 没有 updateDetail，近景可见性保持 show 之后的状态。');
  renderer.setPixelRatio(BASELINE_CANVAS.devicePixelRatio);
  renderer.setSize(BASELINE_CANVAS.width, BASELINE_CANVAS.height, false);
  const gl = renderer.getContext();
  if (!gl || gl.isContextLost()) return {ok: false, reason: 'WebGL 上下文已丢失。'};
  renderer.clear();
  renderer.render(view.scene, camera);
  const width = gl.drawingBufferWidth;
  const height = gl.drawingBufferHeight;
  if (width !== BASELINE_CANVAS.width || height !== BASELINE_CANVAS.height) return {ok: false, reason: '画布尺寸不是 1280×720。'};
  const pixels = new Uint8Array(width * height * 4);
  gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
  const png = encodeReviewPng(pixels, width, height);
  const info = renderer.info?.render ?? {};
  const record = {
    status: 'captured', kind: 'frame', gitSha, assetHash: packet.identity.displayAssetHash,
    requestId, camera: shot.id, lightMode: 'studio-default', surface: 'product-paint', stripePosition: null,
    gpu: gpuName(gl),
    canvas: {width: BASELINE_CANVAS.width, height: BASELINE_CANVAS.height, devicePixelRatio: BASELINE_CANVAS.devicePixelRatio},
    drawCalls: Number(info.calls) || 0, triangles: Number(info.triangles) || 0,
    imageSha256: await sha256Hex(pixels), pngSha256: await sha256Hex(png), imageEncoding: 'rgba8',
  };
  return {ok: true, record, rgba: pixels, png};
}

/**
 * Import the baseline dist's StudioView and loader, render the four original frames, and return them.
 * The page posts the bytes. A missing piece returns ok:false and does not invent pixels.
 */
export async function captureOriginalFrames({moduleBase, gitSha, host}) {
  if (typeof location === 'undefined' || typeof fetch !== 'function') {
    return {ok: false, reason: '没有浏览器页面，不能读取原始画布。', frames: [], notes: []};
  }
  if (gitSha !== BASELINE_COMMIT) return {ok: false, reason: '原始对照提交不是 792af392595c990ed01a33997a928387ee027de6。', frames: [], notes: []};
  let viewModule;
  let loaderModule;
  try {
    viewModule = await import(moduleHref(moduleBase, 'studio-view.js'));
    loaderModule = await import(moduleHref(moduleBase, 'display-loader.js'));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {ok: false, reason: '原始编译产物无法加载。' + message, frames: [], notes: []};
  }
  const gate = assessBaselineModule(viewModule, loaderModule);
  if (!gate.ok) return {ok: false, reason: gate.reason, frames: [], notes: []};
  const response = await fetch('/api/studio/display', {
    method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(BASELINE_REQUEST),
  });
  if (!response.ok) return {ok: false, reason: '显示请求失败。', frames: [], notes: []};
  const admission = await response.json();
  const packet = await loaderModule.loadNativeDisplay({
    baseUrl: new URL(admission.baseUrl, location.origin).href,
    trust: admission.trust,
  });
  if (!packet?.identity?.displayAssetHash || packet.surface !== 'model-studio' || packet.object !== 'body') {
    return {ok: false, reason: '原始页面没有渲染 model-studio 整车。', frames: [], notes: []};
  }
  const view = new viewModule.StudioView(host);
  const notes = [];
  const frames = [];
  try {
    if (typeof view.show !== 'function') return {ok: false, reason: '原始 StudioView 没有 show。', frames: [], notes};
    if (typeof view.setNavigationEnabled === 'function') view.setNavigationEnabled(false);
    if (view.renderer && typeof view.renderer.setAnimationLoop === 'function') view.renderer.setAnimationLoop(null);
    view.show(packet);
    const lights = applyKnownLights(view.scene);
    if (!lights.ok) return {ok: false, reason: lights.reason, frames: [], notes};
    for (const shot of BASELINE_REVIEW_CAMERAS) {
      const rendered = await renderShot(view, shot, gitSha, packet, admission.id, notes);
      if (!rendered.ok) return {ok: false, reason: rendered.reason, frames: [], notes};
      frames.push({record: rendered.record, rgba: rendered.rgba, png: rendered.png});
    }
    return {
      ok: true, reason: '', frames, notes,
      rendered: {
        surface: packet.surface, object: packet.object,
        displayAssetHash: packet.identity.displayAssetHash,
        sourceInputSha256: packet.identity.sourceInputSha256 ?? null,
        requestId: admission.id,
      },
    };
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return {ok: false, reason: '原始帧未完成。' + message, frames: [], notes};
  } finally {
    if (typeof view.dispose === 'function') view.dispose();
  }
}
