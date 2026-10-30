import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { BODY, wingCoefficients } from './model.ts';
import type { Config, PairSample, Sample, Vehicle, Wing } from './model.ts';

export type ViewMode = 'compare' | 'trajectory' | 'tunnel';

// Native right-handed SI coordinates: X forward, Y left, Z up. Lane offsets
// are a display arrangement, never a lateral state or an amplified x gap.
const LANE = 2.2;
const FORCE_SCALE = 1 / 1000;
const COLORS = { A: 0x59cdd5, B: 0xf1a568, drag: 0xe4c369, down: 0xb8a1ed };
const BACKWARD = new THREE.Vector3(-1, 0, 0);
const DOWN = new THREE.Vector3(0, 0, -1);
type Car = {
  root: THREE.Group;
  wheels: THREE.Group[];
  rear: THREE.Group;
  rearSupports: THREE.Mesh[];
  side: THREE.Group[];
  rearSurface: THREE.Mesh;
  sideSurfaces: THREE.Mesh[];
  drag: THREE.ArrowHelper;
  down: THREE.ArrowHelper[];
  badge: THREE.Sprite;
};
type Section = readonly [x: number, halfWidth: number, bottom: number, top: number];

/** Smooth, original cross-section loft; shared by A and B, not imported CAD. */
function shell(sections: readonly Section[]): THREE.BufferGeometry {
  const positions: number[] = [], indices: number[] = [];
  const ring = 16;
  for (const [x, width, bottom, top] of sections) {
    for (let j = 0; j < ring; j++) {
      const angle = j * 2 * Math.PI / ring;
      const y = Math.sign(Math.cos(angle)) * Math.pow(Math.abs(Math.cos(angle)), .55);
      const z = Math.sign(Math.sin(angle)) * Math.pow(Math.abs(Math.sin(angle)), .65);
      positions.push(x, width * y, (top + bottom) / 2 + (top - bottom) / 2 * z);
    }
  }
  for (let i = 0; i < sections.length - 1; i++) {
    for (let j = 0; j < ring; j++) {
      const a = i * ring + j, b = i * ring + (j + 1) % ring;
      indices.push(a, b, a + ring, b, b + ring, a + ring);
    }
  }
  // A separate centre closes each end without stretching the side faces.
  for (const end of [0, sections.length - 1]) {
    const [x, , bottom, top] = sections[end]!;
    const centre = positions.length / 3;
    positions.push(x, 0, (bottom + top) / 2);
    for (let j = 0; j < ring; j++) {
      const a = end * ring + j, b = end * ring + (j + 1) % ring;
      if (end === 0) indices.push(centre, b, a);
      else indices.push(centre, a, b);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

/** Renderer only: all motion is set by immutable samples in update(). */
export class VehicleScene {
  private readonly scene = new THREE.Scene();
  private readonly camera = new THREE.PerspectiveCamera(39, 1, .05, 30000);
  private readonly roadFrame = new THREE.Group();
  private readonly road = new THREE.Group();
  private readonly tunnel = new THREE.Group();
  private readonly airflow = new THREE.Group();
  private readonly cube = new THREE.BoxGeometry(1, 1, 1);
  private readonly shellGeometry = shell([
    [-BODY.length / 2, .60, .43, .65], [-2.08, .81, .32, .78],
    [-1.55, BODY.width / 2, .29, .84], [-.65, .90, .28, .83],
    [.65, .90, .28, .77], [1.55, .85, .32, .70],
    [2.10, .74, .38, .63], [BODY.length / 2, .56, .44, .56],
  ]);
  private readonly glassGeometry = shell([
    [-1.45, .62, .77, .80], [-1.02, .66, .78, 1.12],
    [-.45, .65, .79, BODY.height], [.20, .61, .78, 1.33],
    [.77, .62, .76, 1.02], [1.10, .63, .74, .77],
  ]);
  private readonly tireGeometry = new THREE.CylinderGeometry(1, 1, .20, 32);
  private readonly rimGeometry = new THREE.CylinderGeometry(.56, .56, .212, 20);
  private readonly dark = new THREE.MeshStandardMaterial({ color: 0x151e28, roughness: .78 });
  private readonly metal = new THREE.MeshStandardMaterial({ color: 0x8795a3, metalness: .65, roughness: .35 });
  private readonly rubber = new THREE.MeshStandardMaterial({ color: 0x10141a, roughness: .94 });
  private readonly glass = new THREE.MeshPhysicalMaterial({ color: 0x132838, metalness: .35, roughness: .18, clearcoat: .8 });
  private readonly wingMaterial = new THREE.MeshStandardMaterial({ color: 0x455867, metalness: .62, roughness: .37 });
  private readonly cars: Record<'A' | 'B', Car>;
  private readonly trails: Record<'A' | 'B', THREE.Line>;
  private readonly roadSurface: THREE.Mesh;
  private readonly roadEdges: THREE.Mesh[] = [];
  private readonly dashes: THREE.InstancedMesh;
  private readonly scaleMarker = new THREE.Group();
  private readonly matrix = new THREE.Matrix4();
  private readonly matrixPosition = new THREE.Vector3();
  private readonly matrixRotation = new THREE.Quaternion();
  private readonly matrixScale = new THREE.Vector3(2.8, .055, .012);
  private readonly focus = new THREE.Vector3();
  private readonly previousFocus = new THREE.Vector3();
  private readonly offset = new THREE.Vector3();
  private readonly textures: THREE.Texture[] = [];
  private renderer: THREE.WebGLRenderer | null = null;
  private controls: OrbitControls | null = null;
  private resizeObserver: ResizeObserver | null = null;
  private frame = 0;
  private disposed = false;
  private failed = false;
  private hasFocus = false;
  private mode: ViewMode = 'compare';
  private pair: PairSample | null = null;
  private historyEnd = 0;
  private historyStart = 0;
  private roadKey = '';
  private warning: HTMLDivElement | null = null;
  private readonly fitButton: HTMLButtonElement;
  private readonly previousPosition: string;

  constructor(private readonly host: HTMLElement) {
    this.previousPosition = host.style.position;
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    this.camera.up.set(0, 0, 1);
    this.scene.background = new THREE.Color(0x0d1620);
    this.scene.add(this.roadFrame);
    this.roadFrame.add(this.road, this.tunnel);

    const ambient = new THREE.HemisphereLight(0xc4e3f3, 0x30323a, 2.2);
    ambient.position.set(0, 0, 8);
    this.scene.add(ambient);
    const key = new THREE.DirectionalLight(0xe6f2ff, 3.2);
    key.position.set(4, -7, 11);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0x6d9cb8, 1.8);
    fill.position.set(-4, 6, 4);
    this.scene.add(fill);

    this.cars = { A: this.makeCar('A'), B: this.makeCar('B') };
    this.roadFrame.add(this.cars.A.root, this.cars.B.root);
    this.trails = { A: this.makeTrail(COLORS.A), B: this.makeTrail(COLORS.B) };
    this.roadFrame.add(this.trails.A, this.trails.B);
    const surface = new THREE.MeshStandardMaterial({ color: 0x202c39, roughness: .97 });
    this.roadSurface = this.box(this.road, surface, 0, 0, -.045, 160, 10.4, .08);
    const lineMaterial = new THREE.MeshBasicMaterial({ color: 0x8494a2 });
    for (const y of [-4.65, 4.65]) this.roadEdges.push(this.box(this.road, lineMaterial, 0, y, .003, 160, .045, .01));
    // 2,100 instances cover the validated 120 s * 100 m/s model domain.
    this.dashes = new THREE.InstancedMesh(this.cube, new THREE.MeshBasicMaterial({ color: 0x526575 }), 2100);
    this.dashes.count = 0;
    this.dashes.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.dashes.frustumCulled = false;
    this.road.add(this.dashes);
    this.road.add(this.scaleMarker);
    this.box(this.scaleMarker, lineMaterial, 0, 4.98, .015, 5, .025, .015);
    for (const x of [-2.5, 2.5]) this.box(this.scaleMarker, lineMaterial, x, 4.98, .02, .025, .20, .02);
    const scaleLabel = this.label('5 m', '#b5c3cf', .75, .32);
    scaleLabel.position.set(0, 5.35, .15);
    this.scaleMarker.add(scaleLabel);
    this.makeTunnel();
    this.tunnel.visible = false;
    this.trails.A.visible = false;
    this.trails.B.visible = false;

    this.fitButton = document.createElement('button');
    this.fitButton.type = 'button';
    this.fitButton.textContent = '适配视图';
    this.fitButton.title = '适配当前车辆或完整历史轨迹；拖动旋转，滚轮缩放';
    this.fitButton.style.cssText = 'position:absolute;right:12px;top:12px;z-index:2;padding:6px 10px;border:1px solid #536473;border-radius:5px;background:#16232ce8;color:#d6e3ed;font:12px sans-serif;cursor:pointer';
    this.fitButton.addEventListener('click', this.fitView);
    host.append(this.fitButton);

    try {
      this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: 'high-performance' });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.15;
      const canvas = this.renderer.domElement;
      canvas.style.cssText = 'display:block;width:100%;height:100%;touch-action:none';
      canvas.setAttribute('role', 'img');
      canvas.setAttribute('aria-label', '三维车辆场景：X向前、Y向左、Z向上。拖动旋转，滚轮缩放。');
      canvas.addEventListener('webglcontextlost', this.contextLost);
      canvas.addEventListener('webglcontextrestored', this.contextRestored);
      host.prepend(canvas);
      this.controls = new OrbitControls(this.camera, canvas);
      this.controls.enableDamping = true;
      this.controls.dampingFactor = .08;
      this.controls.minDistance = 3;
      this.controls.maxDistance = 24000;
      this.controls.maxPolarAngle = Math.PI * .49;
      this.controls.screenSpacePanning = false;
      this.resizeObserver = new ResizeObserver(this.resize);
      this.resizeObserver.observe(host);
      this.resize();
      this.fitView();
      this.frame = requestAnimationFrame(this.draw);
    } catch (error) {
      this.fail(`三维渲染不可用：${error instanceof Error ? error.message : String(error)}。请使用支持 WebGL 2 的浏览器和图形驱动；数据计算状态请查看工作台。`);
    }
  }

  private box(parent: THREE.Object3D, material: THREE.Material, x: number, y: number, z: number, sx: number, sy: number, sz: number): THREE.Mesh {
    const mesh = new THREE.Mesh(this.cube, material);
    mesh.position.set(x, y, z);
    mesh.scale.set(sx, sy, sz);
    parent.add(mesh);
    return mesh;
  }

  private label(text: string, color: string, width: number, height: number): THREE.Sprite {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 64;
    const context = canvas.getContext('2d');
    if (context) {
      context.fillStyle = '#101d29';
      context.fillRect(0, 0, 128, 64);
      context.strokeStyle = color;
      context.lineWidth = 3;
      context.strokeRect(2, 2, 124, 60);
      context.fillStyle = color;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      context.font = '600 36px sans-serif';
      context.fillText(text, 64, 34);
    }
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    this.textures.push(texture);
    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false, toneMapped: false }));
    sprite.scale.set(width, height, 1);
    sprite.renderOrder = 5;
    return sprite;
  }

  private makeCar(id: 'A' | 'B'): Car {
    const root = new THREE.Group();
    const paint = new THREE.MeshPhysicalMaterial({ color: COLORS[id], roughness: .32, metalness: .45, clearcoat: .55 });
    root.add(new THREE.Mesh(this.shellGeometry, paint), new THREE.Mesh(this.glassGeometry, this.glass));
    // Roof and sills leave a single uninterrupted, generic glasshouse.
    this.box(root, paint, -.12, 0, 1.335, .72, 1.04, .025);
    for (const y of [-.855, .855]) this.box(root, this.dark, 0, y, .32, 3.85, .055, .09);
    const headlight = new THREE.MeshStandardMaterial({ color: 0xe4f4ff, emissive: 0xb9ddec, emissiveIntensity: .65 });
    const taillight = new THREE.MeshStandardMaterial({ color: 0xed655e, emissive: 0xb83935, emissiveIntensity: .45 });
    for (const y of [-.45, .45]) {
      this.box(root, headlight, 2.21, y, .545, .04, .28, .045);
      this.box(root, taillight, -2.22, y, .60, .035, .27, .045);
    }
    const wheels: THREE.Group[] = [];
    for (const x of [-1.40, 1.40]) for (const y of [-.79, .79]) {
      const wheel = new THREE.Group();
      wheel.position.set(x, y, .33);
      const tire = new THREE.Mesh(this.tireGeometry, this.rubber);
      const rim = new THREE.Mesh(this.rimGeometry, this.metal);
      wheel.add(tire, rim);
      // Fixed spokes make rolling visible; x/r is taken from the sample.
      for (let i = 0; i < 5; i++) {
        const spoke = this.box(wheel, this.dark, 0, Math.sign(y) * .108, 0, .91, .008, .075);
        spoke.rotation.y = i * Math.PI / 5;
      }
      root.add(wheel);
      wheels.push(wheel);
    }
    const rear = new THREE.Group();
    rear.position.set(BODY.rearX, 0, BODY.rearZ);
    const rearSurface = this.box(rear, this.wingMaterial, 0, 0, 0, 1, 1, .035);
    const rearSupports: THREE.Mesh[] = [];
    for (const y of [-.48, .48]) rearSupports.push(this.box(rear, this.dark, .02, y, -.32, .065, .045, .64));
    root.add(rear);
    const side: THREE.Group[] = [], sideSurfaces: THREE.Mesh[] = [];
    for (const sign of [-1, 1]) {
      const mount = new THREE.Group();
      mount.position.set(BODY.sideX, sign * 1.125, BODY.sideZ);
      sideSurfaces.push(this.box(mount, this.wingMaterial, 0, 0, 0, 1, 1, .028));
      root.add(mount);
      side.push(mount);
    }
    const drag = new THREE.ArrowHelper(BACKWARD, new THREE.Vector3(0, 0, 2.05), 1, COLORS.drag, .17, .075);
    root.add(drag);
    const down: THREE.ArrowHelper[] = [];
    for (let i = 0; i < 3; i++) {
      const arrow = new THREE.ArrowHelper(DOWN, new THREE.Vector3(), 1, COLORS.down, .17, .075);
      root.add(arrow);
      down.push(arrow);
    }
    const badge = this.label(id, `#${COLORS[id].toString(16)}`, .64, .32);
    badge.position.set(1.25, 0, 1.72);
    root.add(badge);
    return { root, wheels, rear, rearSupports, side, rearSurface, sideSurfaces, drag, down, badge };
  }

  private makeTrail(color: number): THREE.Line {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(6001 * 3), 3).setUsage(THREE.DynamicDrawUsage));
    geometry.setDrawRange(0, 0);
    const line = new THREE.Line(geometry, new THREE.LineBasicMaterial({ color, transparent: true, opacity: .88 }));
    line.frustumCulled = false;
    return line;
  }

  private makeTunnel(): void {
    const structural = new THREE.MeshStandardMaterial({ color: 0x3b4c59, metalness: .45, roughness: .6 });
    this.box(this.tunnel, this.dark, 0, 0, -.13, 17, 8, .22);
    for (const x of [-7.5, 7.5]) {
      for (const y of [-3.7, 3.7]) this.box(this.tunnel, structural, x, y, 2.3, .12, .12, 4.6);
      this.box(this.tunnel, structural, x, 0, 4.6, .12, 7.5, .12);
    }
    for (const y of [-3.7, 3.7]) this.box(this.tunnel, structural, 0, y, 4.6, 15, .10, .10);
    const gridPoints: number[] = [];
    for (let y = -3.5; y <= 3.5; y += .5) gridPoints.push(7.55, y, .05, 7.55, y, 4.5);
    for (let z = .1; z <= 4.5; z += .5) gridPoints.push(7.55, -3.5, z, 7.55, 3.5, z);
    const grid = new THREE.BufferGeometry();
    grid.setAttribute('position', new THREE.Float32BufferAttribute(gridPoints, 3));
    this.tunnel.add(new THREE.LineSegments(grid, new THREE.LineBasicMaterial({ color: 0x3a5566, transparent: true, opacity: .45 })));
    // Analytic guide curves, deliberately static and uniform in colour. They
    // are not a velocity/pressure field and have no input into the solver.
    const flowPoints: number[] = [];
    for (const y of [-2.6, -1.7, -.85, 0, .85, 1.7, 2.6]) for (const baseZ of [.65, 1.55, 2.55]) {
      const height = (x: number): number => baseZ + Math.exp(-Math.pow(x / 2.5, 4)) * Math.exp(-Math.pow(y / 1.3, 4)) * Math.max(0, 1.78 - baseZ);
      for (let i = 0; i < 64; i++) {
        const x = 7 - 14 * i / 64, next = 7 - 14 * (i + 1) / 64;
        flowPoints.push(x, y, height(x), next, y, height(next));
      }
    }
    const flow = new THREE.BufferGeometry();
    flow.setAttribute('position', new THREE.Float32BufferAttribute(flowPoints, 3));
    this.airflow.add(new THREE.LineSegments(flow, new THREE.LineBasicMaterial({ color: 0x6c9cb2, transparent: true, opacity: .32, depthWrite: false })));
    for (const y of [-2.6, 0, 2.6]) this.airflow.add(new THREE.ArrowHelper(BACKWARD, new THREE.Vector3(6.4, y, 2.55), .7, 0x769eb3, .16, .09));
    this.tunnel.add(this.airflow);
  }

  update(config: Config, pair: PairSample | null, mode: ViewMode, history: PairSample[]): void {
    if (this.disposed) return;
    const changedMode = mode !== this.mode;
    this.mode = mode;
    this.pair = pair;
    // x is distance along the road. This rotation maps it to true world
    // horizontal/height coordinates and keeps the camera Z-up.
    this.roadFrame.rotation.y = mode === 'tunnel' ? 0 : -Math.atan(config.grade);
    this.road.visible = mode !== 'tunnel';
    this.tunnel.visible = mode === 'tunnel';
    this.airflow.visible = mode === 'tunnel' && (pair?.B.airSpeed ?? 0) > 0;
    this.cars.A.root.visible = mode !== 'tunnel';
    for (const id of ['A', 'B'] as const) {
      const car = this.cars[id], sample = pair?.[id] ?? null;
      const x = mode === 'tunnel' ? 0 : sample?.x ?? 0;
      car.root.position.set(x, mode === 'tunnel' ? 0 : id === 'A' ? LANE : -LANE, 0);
      this.updateCar(car, config[id], sample, config.density, x, mode === 'tunnel');
      this.trails[id].visible = mode === 'trajectory';
      if (mode === 'trajectory') this.updateTrail(id, history);
    }
    this.historyStart = history.length ? Math.min(history[0]!.A.x, history[0]!.B.x) : 0;
    const last = history[history.length - 1];
    this.historyEnd = last ? Math.max(last.A.x, last.B.x) : Math.max(pair?.A.x ?? 0, pair?.B.x ?? 0);
    const a = pair?.A.x ?? 0, b = pair?.B.x ?? 0;
    const centre = mode === 'tunnel' ? 0 : mode === 'trajectory' ? (this.historyStart + this.historyEnd) / 2 : (a + b) / 2;
    this.focus.set(centre, 0, .7).applyAxisAngle(new THREE.Vector3(0, 1, 0), this.roadFrame.rotation.y);
    if (this.hasFocus && this.controls && !changedMode) {
      this.offset.subVectors(this.focus, this.previousFocus);
      this.camera.position.add(this.offset);
      this.controls.target.add(this.offset);
    }
    this.previousFocus.copy(this.focus);
    this.hasFocus = true;
    if (mode !== 'tunnel') {
      const span = mode === 'trajectory' ? this.historyEnd - this.historyStart : Math.abs(a - b);
      this.updateRoad(centre, Math.max(160, span + 40));
    }
    if (changedMode) this.fitView();
  }

  private updateCar(car: Car, vehicle: Vehicle, sample: Sample | null, density: number, x: number, tunnel: boolean): void {
    for (const wheel of car.wheels) {
      wheel.position.z = vehicle.wheelRadius;
      wheel.scale.set(vehicle.wheelRadius, 1, vehicle.wheelRadius);
      wheel.rotation.y = tunnel ? 0 : x / vehicle.wheelRadius;
    }
    car.rear.visible = vehicle.rear.enabled;
    this.updateWing(car.rearSurface, vehicle.rear);
    car.rearSupports.forEach((support, index) => {
      support.position.y = (index === 0 ? -1 : 1) * Math.min(.48, vehicle.rear.span * .3);
    });
    car.side.forEach((mount, index) => {
      mount.visible = vehicle.side.enabled;
      mount.position.y = (index === 0 ? -1 : 1) * (BODY.width / 2 + vehicle.side.span / 2);
      this.updateWing(car.sideSurfaces[index]!, vehicle.side);
    });
    this.forceArrow(car.drag, sample?.drag ?? 0);
    const q = sample ? .5 * density * sample.airSpeed * sample.airSpeed : 0;
    const rearForce = vehicle.rear.enabled ? q * vehicle.rear.area * wingCoefficients(vehicle.rear).cl : 0;
    const sideForce = vehicle.side.enabled ? q * vehicle.side.area * wingCoefficients(vehicle.side).cl : 0;
    for (let i = 0; i < 3; i++) {
      const arrow = car.down[i]!, force = i === 0 ? rearForce : sideForce;
      this.forceArrow(arrow, force);
      const mount = i === 0 ? car.rear : car.side[i - 1]!;
      arrow.position.copy(mount.position);
      // The head ends at its wing; the drag vector is raised above the body.
      // This is the disclosed positional offset, not a force/length change.
      arrow.position.z += force * FORCE_SCALE + .06;
    }
  }

  private updateWing(surface: THREE.Mesh, wing: Wing): void {
    surface.scale.x = wing.area / wing.span;
    surface.scale.y = wing.span;
    // Inverted wing: positive incidence lowers the forward (+X) edge.
    surface.rotation.y = THREE.MathUtils.degToRad(wing.angleDeg);
  }

  private forceArrow(arrow: THREE.ArrowHelper, newtons: number): void {
    arrow.visible = newtons > 0;
    if (newtons > 0) {
      const length = newtons * FORCE_SCALE;
      arrow.setLength(length, Math.min(.20, length * .28), Math.min(.09, length * .14));
    }
  }

  private updateTrail(id: 'A' | 'B', history: PairSample[]): void {
    const trail = this.trails[id];
    let position = trail.geometry.getAttribute('position') as THREE.BufferAttribute;
    if (history.length > position.count) {
      const capacity = 2 ** Math.ceil(Math.log2(history.length));
      const old = trail.geometry;
      trail.geometry = new THREE.BufferGeometry();
      position = new THREE.BufferAttribute(new Float32Array(capacity * 3), 3).setUsage(THREE.DynamicDrawUsage);
      trail.geometry.setAttribute('position', position);
      old.dispose();
    }
    for (let i = 0; i < history.length; i++) position.setXYZ(i, history[i]![id].x, id === 'A' ? LANE : -LANE, .025);
    position.needsUpdate = true;
    trail.geometry.setDrawRange(0, history.length);
  }

  private updateRoad(centre: number, length: number): void {
    const anchor = Math.round(centre / 10) * 10;
    const extent = Math.ceil(length / 10) * 10;
    const key = `${anchor}:${extent}`;
    this.scaleMarker.position.x = centre;
    if (this.roadKey === key) return;
    this.roadKey = key;
    this.roadSurface.position.x = anchor;
    this.roadSurface.scale.x = extent;
    for (const edge of this.roadEdges) { edge.position.x = anchor; edge.scale.x = extent; }
    const start = Math.ceil((anchor - extent / 2) / 6) * 6;
    const count = Math.floor(extent / 6);
    this.dashes.count = count;
    for (let i = 0; i < count; i++) {
      this.matrixPosition.set(start + i * 6, 0, .005);
      this.matrix.compose(this.matrixPosition, this.matrixRotation, this.matrixScale);
      this.dashes.setMatrixAt(i, this.matrix);
    }
    this.dashes.instanceMatrix.needsUpdate = true;
  }

  private readonly fitView = (): void => {
    if (!this.controls) return;
    const delta = this.mode === 'trajectory' ? this.historyEnd - this.historyStart : Math.abs((this.pair?.A.x ?? 0) - (this.pair?.B.x ?? 0));
    const halfX = (delta + BODY.length + 2) / 2;
    const radius = this.mode === 'tunnel' ? 5.7 : Math.hypot(halfX, 3.5, 1.1);
    const verticalHalf = THREE.MathUtils.degToRad(this.camera.fov / 2);
    const limitingHalf = Math.min(verticalHalf, Math.atan(Math.tan(verticalHalf) * this.camera.aspect));
    const distance = radius / Math.sin(limitingHalf);
    this.offset.set(.63, -.92, .64).normalize().multiplyScalar(distance);
    this.camera.position.copy(this.focus).add(this.offset);
    this.controls.target.copy(this.focus);
    this.controls.update();
  };

  private readonly resize = (): void => {
    if (!this.renderer || this.disposed) return;
    const width = Math.max(1, this.host.clientWidth), height = Math.max(1, this.host.clientHeight);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(width, height, false);
  };

  private readonly draw = (): void => {
    if (this.disposed || this.failed || !this.renderer) return;
    try {
      this.controls?.update();
      this.renderer.render(this.scene, this.camera);
      this.frame = requestAnimationFrame(this.draw);
    } catch (error) {
      this.fail(`三维渲染已停止：${error instanceof Error ? error.message : String(error)}`);
    }
  };

  private readonly contextLost = (event: Event): void => {
    event.preventDefault();
    this.fail('WebGL 图形上下文丢失，三维显示已暂停。等待浏览器恢复；当前画面不代表继续计算。');
  };

  private readonly contextRestored = (): void => {
    if (this.disposed) return;
    this.failed = false;
    this.warning?.remove();
    this.warning = null;
    this.fitButton.disabled = false;
    this.resize();
    this.frame = requestAnimationFrame(this.draw);
  };

  private fail(message: string): void {
    this.failed = true;
    cancelAnimationFrame(this.frame);
    this.fitButton.disabled = true;
    if (!this.warning) {
      this.warning = document.createElement('div');
      this.warning.setAttribute('role', 'alert');
      this.warning.style.cssText = 'position:absolute;inset:54px 18px auto;padding:16px;border:1px solid #a26b4d;border-radius:6px;background:#271d1bf5;color:#f3d5c0;font:14px/1.7 sans-serif;z-index:3';
      this.host.append(this.warning);
    }
    this.warning.textContent = message;
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.resizeObserver?.disconnect();
    this.controls?.dispose();
    this.fitButton.removeEventListener('click', this.fitView);
    this.fitButton.remove();
    this.warning?.remove();
    const geometries = new Set<THREE.BufferGeometry>();
    const materials = new Set<THREE.Material>();
    this.scene.traverse(object => {
      if (object instanceof THREE.Mesh || object instanceof THREE.Line || object instanceof THREE.Sprite) {
        if ('geometry' in object) geometries.add(object.geometry);
        const list = Array.isArray(object.material) ? object.material : [object.material];
        for (const material of list) materials.add(material);
      }
      if (object instanceof THREE.InstancedMesh) object.dispose();
    });
    geometries.forEach(geometry => geometry.dispose());
    materials.forEach(material => material.dispose());
    this.textures.forEach(texture => texture.dispose());
    if (this.renderer) {
      const canvas = this.renderer.domElement;
      canvas.removeEventListener('webglcontextlost', this.contextLost);
      canvas.removeEventListener('webglcontextrestored', this.contextRestored);
      this.renderer.dispose();
      canvas.remove();
    }
    this.scene.clear();
    this.host.style.position = this.previousPosition;
  }
}
