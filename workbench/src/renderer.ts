import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { BODY, wingCoefficients } from './model.ts';
import type { Config, PairSample, Sample, Vehicle } from './model.ts';
import {loadCanonicalBody, readMechanismAssembly, GeometryError} from './geometry-loader.ts';
import type {CanonicalBody, GeometryRequest, PointM, MechanismAssembly, MechanismTrust} from './geometry-loader.ts';
import {SceneTools, rigidPose, finitePoint, releaseSceneBindings} from './scene-tools.ts';
import type {BodyPose, CameraState, NativeForce} from './scene-tools.ts';
import {NativeDisplaySlot} from './native-display.ts';
import type {DisplayRequest, NativeDisplayPacket} from './display-loader.ts';

export type NativePointHighlight = Readonly<{side:'A'|'B';worldPointM:PointM;sourceIdentity:string;name:string}>;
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
  tools: SceneTools | null;
  nativeForceMode: boolean;
  paint: THREE.MeshPhysicalMaterial;
  drag: THREE.ArrowHelper;
  down: THREE.ArrowHelper[];
  badge: THREE.Sprite;
};

/** Renderer only: all motion is set by immutable samples in update(). */
export class VehicleScene {
  private readonly scene = new THREE.Scene();
  private readonly nativePointMarker = new THREE.Mesh(new THREE.SphereGeometry(.075,16,12),new THREE.MeshBasicMaterial({color:COLORS.drag,depthTest:false}));
  private nativePoint:NativePointHighlight|null=null;
  private readonly camera = new THREE.PerspectiveCamera(39, 1, .05, 30000);
  private readonly roadFrame = new THREE.Group();
  private readonly road = new THREE.Group();
  private readonly tunnel = new THREE.Group();
  private readonly airflow = new THREE.Group();
  private readonly cube = new THREE.BoxGeometry(1, 1, 1);
  private readonly dark = new THREE.MeshPhysicalMaterial({ color: 0x0a0f14, metalness: .12, roughness: .62, clearcoat: .25, clearcoatRoughness: .4, envMapIntensity: .5 });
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
  private readonly keyLight = new THREE.DirectionalLight(0xfff1dd, 1.95);
  private readonly keyTarget = new THREE.Object3D();
  private environmentTexture: THREE.Texture | null = null;
  private environmentTarget: THREE.WebGLRenderTarget | null = null;
  private renderer: THREE.WebGLRenderer | null = null;
  private controls: OrbitControls | null = null;
  private resizeObserver: ResizeObserver | null = null;
  private frame = 0;
  private sampling = false;
  private disposed = false;
  private failed = false;
  private contextUnavailable = false;
  private contextEpoch = 0;
  private hasFocus = false;
  private mode: ViewMode = 'compare';
  private pair: PairSample | null = null;
  private historyEnd = 0;
  private historyStart = 0;
  private roadKey = '';
  private warning: HTMLDivElement | null = null;
  private readonly fitButton: HTMLButtonElement;
  private readonly previousPosition: string;
  private readonly assetStatus = document.createElement('output');
  private body: CanonicalBody | null = null;
  private mechanism: MechanismAssembly | null = null;
  private loadEpoch = 0;
  private loading: AbortController | null = null;


  // These static motifs are presentation only; coordinates come from admitted display bounds.
  private readonly illustration = new THREE.Group();
  private readonly illustrationFlags = {tunnel:false,airflow:false,smokeOnly:false,thermal:false};
  private illustrationMode: 'illustrative' | 'real' = 'illustrative';
  private readonly illustrationLabel = document.createElement('output');
  setIllustrationMode(mode: 'illustrative' | 'real'): void {
    if(mode!=='illustrative'&&mode!=='real')throw new GeometryError('Format','presentation mode');
    this.illustrationMode=mode;
    if(mode==='real')for(const key of Object.keys(this.illustrationFlags))Reflect.set(this.illustrationFlags,key,false);
    this.refreshIllustration();
  }
  setIllustration(flag: 'tunnel' | 'airflow' | 'smokeOnly' | 'thermal', enabled: boolean): void {
    if(!Object.hasOwn(this.illustrationFlags,flag)||typeof enabled!=='boolean')throw new GeometryError('Format','presentation flag');
    if(this.disposed||!this.body||!this.inspection('B').state().nativeDisplay)throw new GeometryError('Asset','admitted native display required');
    if(this.illustrationMode==='real')throw new GeometryError('Asset','real data mode forbids illustrative layers');
    this.illustrationFlags[flag]=enabled;this.refreshIllustration();
  }
  private refreshIllustration(): void {
    this.illustration.visible=this.illustrationMode==='illustrative'&&Object.values(this.illustrationFlags).some(Boolean);
    for(const child of this.illustration.children)child.visible=child.name==='thermal'?this.illustrationFlags.thermal:child.name==='tunnel'?this.illustrationFlags.tunnel:this.illustrationFlags.airflow||this.illustrationFlags.smokeOnly;
    for(const id of ['A','B'] as const){const tools=this.cars[id].tools;if(tools)tools.root.visible=!this.illustrationFlags.smokeOnly;}
    this.illustrationLabel.hidden=!this.illustration.visible;
  }
  private buildIllustration(): void {
    for(const key of Object.keys(this.illustrationFlags))Reflect.set(this.illustrationFlags,key,false);
    this.illustration.traverse(o=>{if(o instanceof THREE.Line){o.geometry.dispose();const materials=Array.isArray(o.material)?o.material:[o.material];for(const m of materials)m.dispose();}});
    this.illustration.clear();
    const bounds=this.inspection('B').state().nativeDisplay?.boundsM;if(!bounds)return;
    const [x0,y0,z0]=bounds.min,[x1,y1,z1]=bounds.max;
    const length=x1-x0,width=y1-y0,height=z1-z0,margin=width*.25;
    const lines=(name:string,points:number[],color:number)=>{const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(points,3));const line=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({color,transparent:true,opacity:.55,depthWrite:false}));line.name=name;this.illustration.add(line);};
    const frame:number[]=[],flow:number[]=[],thermal:number[]=[];
    for(const x of [x0-length*.6,x1+length*.6])for(const y of [y0-margin,y1+margin])frame.push(x,y,z0,x,y,z1+height*.5);
    for(const z of [z0,z1+height*.5])for(const y of [y0-margin,y1+margin])frame.push(x0-length*.6,y,z,x1+length*.6,y,z);
    for(const y of [y0-margin,y1+margin])for(const z of [.35,.8,1.3]){
      for(let i=0;i<24;i++){const x=x0-length*.6+length*2.2*i/24,next=x0-length*.6+length*2.2*(i+1)/24;flow.push(x,y,z0+height*z,next,y,z0+height*z);}
    }
    // A categorical warm motif, never temperature, pressure, or a CFD field.
    for(const z of [.25,.5,.75])thermal.push(x0,y0-margin,z0+height*z,x1,y0-margin,z0+height*z);
    lines('tunnel',frame,0x3a5566);lines('airflow',flow,0x6c9cb2);lines('thermal',thermal,0xe4a168);
    this.refreshIllustration();
  }

  constructor(private readonly host: HTMLElement) {
    this.previousPosition = host.style.position;
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    this.camera.up.set(0, 0, 1);
    this.scene.background = this.gradientBackground();
    this.scene.fog = new THREE.FogExp2(0x0a1219, .0085);
    this.scene.add(this.roadFrame);
    this.roadFrame.add(this.road, this.tunnel);

    // Soft studio fill from the sky, a warm key with a moving shadow frustum and a cool rim.
    const ambient = new THREE.HemisphereLight(0xd9ecff, 0x1a222b, .75);
    ambient.position.set(0, 0, 8);
    this.scene.add(ambient, this.keyTarget);
    this.keyLight.position.set(6, -8, 14);
    this.keyLight.castShadow = true;
    this.keyLight.shadow.mapSize.set(2048, 2048);
    this.keyLight.shadow.camera.near = 1;
    this.keyLight.shadow.camera.far = 70;
    this.keyLight.shadow.camera.left = -18;
    this.keyLight.shadow.camera.right = 18;
    this.keyLight.shadow.camera.top = 18;
    this.keyLight.shadow.camera.bottom = -18;
    this.keyLight.shadow.bias = -.0004;
    this.keyLight.shadow.normalBias = .015;
    this.keyLight.target = this.keyTarget;
    this.scene.add(this.keyLight);
    const rim = new THREE.DirectionalLight(0x77b8ff, 1.5);
    rim.position.set(-7, 8, 6);
    this.scene.add(rim);
    const fill = new THREE.DirectionalLight(0x8ecfff, .55);
    fill.position.set(-3, -6, 4);
    this.scene.add(fill);

    this.cars = { A: this.makeCar('A'), B: this.makeCar('B') };
    this.roadFrame.add(this.cars.A.root, this.cars.B.root);
    this.trails = { A: this.makeTrail(COLORS.A), B: this.makeTrail(COLORS.B) };
    this.roadFrame.add(this.trails.A, this.trails.B);
    const surface = new THREE.MeshStandardMaterial({ map: this.asphaltTexture(), color: 0x2b3540, roughness: .93, metalness: .05 });
    this.roadSurface = this.box(this.road, surface, 0, 0, -.045, 160, 10.4, .08);
    this.roadSurface.receiveShadow = true;
    const lineMaterial = new THREE.MeshStandardMaterial({ color: 0xb9c7d2, roughness: .55, emissive: 0x2c3a44, emissiveIntensity: .35 });
    for (const y of [-4.65, 4.65]) this.roadEdges.push(this.box(this.road, lineMaterial, 0, y, .003, 160, .045, .01));
    // 2,100 instances cover the validated 120 s * 100 m/s model domain.
    this.dashes = new THREE.InstancedMesh(this.cube, new THREE.MeshStandardMaterial({ color: 0x93a8b8, roughness: .6, emissive: 0x26343e, emissiveIntensity: .3 }), 2100);
    this.dashes.count = 0;
    this.dashes.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.dashes.frustumCulled = false;
    this.road.add(this.dashes);
    this.road.add(this.scaleMarker);
    this.box(this.scaleMarker, lineMaterial, 0, 4.98, .015, 5, .025, .015);
    for (const x of [-2.5, 2.5]) this.box(this.scaleMarker, lineMaterial, x, 4.98, .02, .025, .20, .02);
    const scaleLabel = this.label('5 m', '#b5c3cf', .62, .26);
    scaleLabel.position.set(0, 5.35, .15);
    this.scaleMarker.add(scaleLabel);
    this.cars.B.root.add(this.illustration);
    this.illustrationLabel.id='illustrative-scene-label';this.illustrationLabel.className='illustrative-scene-label';
    this.illustrationLabel.textContent='示意 / 非CFD · 静态流线与暖色符号；无速度、压力或温度量纲';this.illustrationLabel.hidden=true;host.append(this.illustrationLabel);
    this.makeTunnel();
    this.tunnel.visible = false;
    this.trails.A.visible = false;
    this.trails.B.visible = false;

    this.assetStatus.setAttribute('role','status');
    this.assetStatus.style.cssText='position:absolute;left:12px;bottom:12px;right:12px;color:#d6e3ed;background:#16232ce8;font:14px/1.5 sans-serif;padding:8px;pointer-events:none';
    this.assetStatus.textContent='车身资产未加载；请加载经原生身份核准的同源数据包。';
    host.append(this.assetStatus);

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
      this.renderer.localClippingEnabled = true;
      this.renderer.outputColorSpace = THREE.SRGBColorSpace;
      this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
      this.renderer.toneMappingExposure = 1.02;
      this.renderer.shadowMap.enabled = true;
      this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      // Studio image-based lighting: reflections and metal response without any external asset.
      this.installEnvironment(this.renderer);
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

  private canvasTexture(width: number, height: number, draw: (context: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (context) draw(context);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    this.textures.push(texture);
    return texture;
  }

  /** Vertical studio gradient; no external HDRI or downloaded asset is used. */
  private gradientBackground(): THREE.CanvasTexture {
    return this.canvasTexture(8, 512, context => {
      const gradient = context.createLinearGradient(0, 0, 0, 512);
      gradient.addColorStop(0, '#0c1622');
      gradient.addColorStop(.46, '#14212d');
      gradient.addColorStop(.8, '#0b131b');
      gradient.addColorStop(1, '#05090d');
      context.fillStyle = gradient;
      context.fillRect(0, 0, 8, 512);
    });
  }

  private asphaltTexture(): THREE.CanvasTexture {
    const texture = this.canvasTexture(256, 256, context => {
      context.fillStyle = '#242e38';
      context.fillRect(0, 0, 256, 256);
      for (let i = 0; i < 4200; i++) {
        const shade = 24 + Math.floor(Math.random() * 30);
        context.fillStyle = `rgba(${shade},${shade + 5},${shade + 10},${.2 + Math.random() * .4})`;
        context.fillRect(Math.random() * 256, Math.random() * 256, 1.5, 1.5);
      }
    });
    texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
    texture.repeat.set(26, 2);
    texture.anisotropy = 4;
    return texture;
  }

  private contactShadowTexture(): THREE.CanvasTexture {
    return this.canvasTexture(128, 128, context => {
      const gradient = context.createRadialGradient(64, 64, 10, 64, 64, 62);
      gradient.addColorStop(0, 'rgba(0,0,0,.55)');
      gradient.addColorStop(.55, 'rgba(0,0,0,.30)');
      gradient.addColorStop(1, 'rgba(0,0,0,0)');
      context.fillStyle = gradient;
      context.fillRect(0, 0, 128, 128);
    });
  }

  private makeCar(id: 'A' | 'B'): Car {
    const root = new THREE.Group();
    const paint = new THREE.MeshPhysicalMaterial({
      color: id === 'A' ? 0x23a8bd : 0xd5762a, metalness: .08, roughness: .46,
      clearcoat: 1, clearcoatRoughness: .14, envMapIntensity: .62,
    });
    // No substitute body is drawn while the native canonical package is absent.
    root.visible=false;
    const drag = new THREE.ArrowHelper(BACKWARD,new THREE.Vector3(0,0,2.05),1,COLORS.drag,.17,.075);
    root.add(drag);
    const down: THREE.ArrowHelper[]=[];
    for(let i=0;i<3;i++){const arrow=new THREE.ArrowHelper(DOWN,new THREE.Vector3(),1,COLORS.down,.17,.075);root.add(arrow);down.push(arrow);}
    const badge=this.label(id, '#'+COLORS[id].toString(16),.46,.23);badge.position.set(1.32,0,1.64);root.add(badge);
    return {root,tools:null,nativeForceMode:false,paint,drag,down,badge};
  }

  /** Atomic replacement: failed/offline/superseded loads leave both last valid instances intact. */
  async loadCanonicalBody(request: GeometryRequest): Promise<CanonicalBody['identity']> {
    if(this.disposed)throw new GeometryError('Asset','scene disposed');
    const epoch=++this.loadEpoch;this.loading?.abort();const controller=new AbortController();this.loading=controller;
    this.assetStatus.hidden=false;this.assetStatus.style.display='block';this.assetStatus.textContent='正在核验同源车身数据包…';
    try {
      const signal=AbortSignal.any([controller.signal,...(request.signal?[request.signal]:[])]);
      const body=await loadCanonicalBody({...request,signal});
      if(this.disposed||epoch!==this.loadEpoch)throw new GeometryError('Superseded','body load');
      const a=new SceneTools(body,this.cars.A.paint);let b:SceneTools;
      try{b=new SceneTools(body,this.cars.B.paint);}catch(error){a.dispose();throw error;}
      for(const [id,tools] of [['A',a],['B',b]] as const){const car=this.cars[id];car.tools?.dispose();car.tools=tools;car.root.add(tools.root);car.root.visible=id==='B'||this.mode!=='tunnel';}
      this.body=body;this.assetStatus.hidden=true;this.assetStatus.style.display='none';return body.identity;
    }catch(error){
      if(epoch===this.loadEpoch&&!this.disposed){this.assetStatus.textContent='车身加载失败：'+(error instanceof Error?error.message:String(error))+(this.body?'；保留上次有效场景。':'；未绘制替代车壳。');}
      throw error;
    }finally{if(epoch===this.loadEpoch)this.loading=null;}
  }

  async loadMechanismAssembly(bytes: Uint8Array<ArrayBuffer>, trust: MechanismTrust): Promise<MechanismAssembly> {
    const assembly=await readMechanismAssembly(bytes,trust);
    if(this.disposed)throw new GeometryError('Asset','scene disposed');
    this.mechanism=assembly;return assembly;
  }

  /** Both verified Qt displays replace the actual inspection meshes together, under the existing body poses. */
  async loadNativeDisplay(requests: Readonly<Record<'A' | 'B',DisplayRequest>>): Promise<Readonly<Record<'A' | 'B',NativeDisplayPacket['identity']>>> {
    if(this.disposed||!this.body)throw new GeometryError('Asset','canonical body required before native display');
    const body=this.body,epoch=++this.loadEpoch;this.loading?.abort();const controller=new AbortController();this.loading=controller;
    const slots={A:new NativeDisplaySlot(),B:new NativeDisplaySlot()},candidates:SceneTools[]=[];
    try{
      const load=(id:'A'|'B')=>slots[id].load({...requests[id],signal:AbortSignal.any([controller.signal,...(requests[id].signal?[requests[id].signal]:[])])});
      const [A,B]=await Promise.all([load('A'),load('B')]);
      if(this.disposed||epoch!==this.loadEpoch||body!==this.body)throw new GeometryError('Superseded','native display load');
      const a=slots.A.display?.packet,b=slots.B.display?.packet;
      if(!a||!b||a.appearance!=='A'||b.appearance!=='B'||A.displayGeometryHash!==B.displayGeometryHash||A.displayAssemblyHash!==B.displayAssemblyHash||a.identity.sourceInputSha256!==b.identity.sourceInputSha256)
        throw new GeometryError('Component','A/B must share native geometry and assembly');
      for(const id of ['A','B'] as const){const tools=new SceneTools(body,this.cars[id].paint);candidates.push(tools);tools.attachNativeDisplay(slots[id]);}
      for(const [i,id] of (['A','B'] as const).entries()){const tools=candidates[i];if(!tools)throw new GeometryError('Asset','native candidate');const car=this.cars[id];
        car.tools?.dispose();car.tools=tools;car.root.add(tools.root);car.nativeForceMode=true;car.drag.visible=false;for(const arrow of car.down)arrow.visible=false;}
      this.buildIllustration();
      this.assetStatus.hidden=true;this.assetStatus.style.display='none';return {A,B};
    }catch(error){controller.abort();for(const tools of candidates)tools.dispose();slots.A.dispose();slots.B.dispose();throw error;}
    finally{if(epoch===this.loadEpoch)this.loading=null;}
  }

  inspection(id: 'A' | 'B'): SceneTools {
    const tools=this.cars[id].tools;if(!tools)throw new GeometryError('Asset','canonical body not loaded');return tools;
  }
  setNativeForces(id: 'A' | 'B', forces: readonly NativeForce[]): void {
    this.inspection(id).setNativeForces(forces);const car=this.cars[id];car.nativeForceMode=true;car.drag.visible=false;for(const arrow of car.down)arrow.visible=false;
  }
  setBodyPose(id: 'A' | 'B', pose: BodyPose): void {
    rigidPose(pose);const root=this.cars[id].root,[w,x,y,z]=pose.quaternionWxyz;
    const world=new THREE.Matrix4().compose(new THREE.Vector3(...pose.positionM),new THREE.Quaternion(x,y,z,w),new THREE.Vector3(1,1,1));
    if(root.parent){root.parent.updateWorldMatrix(true,false);world.premultiply(root.parent.matrixWorld.clone().invert());}
    world.decompose(root.position,root.quaternion,root.scale);this.cars[id].tools?.refresh();
  }
  followNativePosition(point:PointM):void {
    finitePoint(point);
    const next=new THREE.Vector3(...point),delta=next.clone().sub(this.focus);
    this.camera.position.add(delta);this.controls?.target.add(delta);this.focus.copy(next);
  }
  setNativePoint(selection:NativePointHighlight|null):void {
    if(selection)finitePoint(selection.worldPointM);
    this.nativePoint=selection?{...selection,worldPointM:[...selection.worldPointM]}:null;
    this.nativePointMarker.visible=selection!==null;
    if(selection){
      this.nativePointMarker.name='native force point '+selection.name;
      this.nativePointMarker.position.set(selection.worldPointM[0],selection.worldPointM[1]+(selection.side==='A'?LANE:-LANE),selection.worldPointM[2]);
      this.nativePointMarker.renderOrder=100;this.scene.add(this.nativePointMarker);
    }
  }
  cameraState(): CameraState {return {positionM:this.camera.position.toArray(),targetM:this.controls?.target.toArray()??[0,0,0],up:this.camera.up.toArray()};}
  setCameraState(state: CameraState): void {
    finitePoint(state.positionM);finitePoint(state.targetM);finitePoint(state.up);
    if(new THREE.Vector3(...state.positionM).distanceTo(new THREE.Vector3(...state.targetM))<.05||Math.abs(Math.hypot(...state.up)-1)>1e-12)
      throw new GeometryError('Transform','camera distance/up');
    const controls=this.controls,damping=controls?.enableDamping;
    // Explicit presets/sync replace the previous gesture, including its residual damping.
    if(controls){controls.enableDamping=false;controls.update();}
    this.camera.position.fromArray(state.positionM);this.camera.up.fromArray(state.up);controls?.target.fromArray(state.targetM);controls?.update();
    if(controls&&damping!==undefined)controls.enableDamping=damping;
  }
  setInspectionView(view: 'front' | 'rear' | 'left' | 'right' | 'top' | 'perspective'): void {
    const offsets:Record<typeof view,PointM>={front:[10,0,2],rear:[-10,0,2],left:[0,10,2],right:[0,-10,2],top:[0,0,12],perspective:[8,-12,8]};
    const offset=offsets[view];if(!offset)throw new GeometryError('Transform','camera preset');
    const target=this.focus;this.setCameraState({positionM:[target.x+offset[0],target.y+offset[1],target.z+offset[2]],targetM:target.toArray(),up:view==='top'?[1,0,0]:[0,0,1]});
  }
  syncCameraFrom(scene: VehicleScene): void {const state=scene.cameraState();scene.setCameraState(state);this.setCameraState(scene.cameraState());}
  screenHotspots(id: 'A' | 'B') {
    if(!this.renderer)throw new GeometryError('Asset','WebGL unavailable');
    const tools=this.inspection(id),rect=this.renderer.domElement.getBoundingClientRect();this.camera.updateMatrixWorld();
    return tools.hotspots().map(h=>{const p=tools.root.localToWorld(new THREE.Vector3(...h.displayM)).project(this.camera);
      return {...h,screen:[rect.left+(p.x+1)*rect.width/2,rect.top+(1-p.y)*rect.height/2] as const,visible:h.visible&&this.cars[id].root.visible&&p.z>=-1&&p.z<=1};});
  }
  pickBody(id: 'A' | 'B', client: readonly [number,number]) {
    if(!this.renderer)throw new GeometryError('Asset','WebGL unavailable');
    const hotspot=this.screenHotspots(id).find(h=>h.visible&&Math.hypot(h.screen[0]-client[0],h.screen[1]-client[1])<=14);
    if(hotspot)return hotspot.anchor;
    const rect=this.renderer.domElement.getBoundingClientRect();
    return this.inspection(id).pick([(client[0]-rect.left)/rect.width*2-1,1-(client[1]-rect.top)/rect.height*2],this.camera);
  }
  sampleCanvas(): {width: number; height: number; drawingBufferWidth: number; drawingBufferHeight: number; pixelRatio: number} {
    const canvas = this.renderer?.domElement;
    const gl = this.renderer?.getContext();
    return {width: canvas?.clientWidth ?? 0, height: canvas?.clientHeight ?? 0, drawingBufferWidth: gl?.drawingBufferWidth ?? 0, drawingBufferHeight: gl?.drawingBufferHeight ?? 0, pixelRatio: this.renderer?.getPixelRatio() ?? 0};
  }
  sampleFrame(): {calls: number; triangles: number; geometries: number; textures: number; programs: number} {
    const info = this.renderer?.info;
    return {calls: info?.render.calls ?? 0, triangles: info?.render.triangles ?? 0, geometries: info?.memory.geometries ?? 0, textures: info?.memory.textures ?? 0, programs: info?.programs?.length ?? 0};
  }
  beginSampling(): void {
    if (this.disposed) return;
    this.sampling = true;
    cancelAnimationFrame(this.frame);
    this.frame = 0;
  }
  endSampling(): void {
    this.sampling = false;
    if (!this.disposed && !this.failed && this.renderer && this.frame === 0) this.frame = requestAnimationFrame(this.draw);
  }
  samplingActive(): boolean { return this.sampling && !this.disposed; }
  animationLoopActive(): boolean { return !this.disposed && !this.failed && !this.sampling && this.frame !== 0; }
  renderSampleFrame(): {calls: number; triangles: number; geometries: number; textures: number; programs: number; drawingBufferWidth: number; drawingBufferHeight: number; camera: CameraState} {
    if (!this.renderer) return {calls: 0, triangles: 0, geometries: 0, textures: 0, programs: 0, drawingBufferWidth: 0, drawingBufferHeight: 0, camera: this.cameraState()};
    if (this.contextUnavailable) throw new GeometryError('Asset','WebGL context lost');
    this.controls?.update();
    this.cars.A.tools?.refresh(); this.cars.B.tools?.refresh();
    this.renderer.render(this.scene, this.camera);
    const canvas = this.sampleCanvas();
    return {...this.sampleFrame(), drawingBufferWidth: canvas.drawingBufferWidth, drawingBufferHeight: canvas.drawingBufferHeight, camera: this.cameraState()};
  }
  /** Read the actual scene/draw transforms after renderSampleFrame; visibility flags do not attest pixels or occlusion. */
  sampleCarPose(id: 'A' | 'B'): {positionM: [number, number, number]; quaternionWxyz: [number, number, number, number]; display: ReturnType<SceneTools['sampleNativeDrawTransforms']>} {
    const car = this.cars[id];
    const root = car.root;
    return {positionM: [root.position.x, root.position.y, root.position.z], quaternionWxyz: [root.quaternion.w, root.quaternion.x, root.quaternion.y, root.quaternion.z],
      display: car.tools?.sampleNativeDrawTransforms() ?? {body: null, rotors: []}};
  }
  sampleRender(): {calls: number; triangles: number; geometries: number; textures: number; programs: number; drawingBufferWidth: number; drawingBufferHeight: number; camera: CameraState} {
    return this.renderSampleFrame();
  }
  sampleGpu(): string {
    const gl = this.renderer?.getContext();
    if (!gl) return 'unavailable';
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const value = ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    return typeof value === 'string' && value.trim() ? value : 'unavailable';
  }
  inspectionState() {
    this.scene.updateMatrixWorld(true);
    return {pointHighlight:this.nativePoint?{...this.nativePoint,displayOffsetM:[0,this.nativePoint.side==='A'?LANE:-LANE,0],displayPointM:this.nativePointMarker.position.toArray(),frame:'world'}:null,geometryHash:this.body?.identity.scientificGeometryHash??null,identity:this.body?.identity??null,camera:this.cameraState(),mode:this.mode,
      A:this.cars.A.tools?.state()??null,B:this.cars.B.tools?.state()??null,mechanismAssembly:this.mechanism,
      illustration:{mode:this.illustrationMode,flags:{...this.illustrationFlags},visible:this.illustration.visible,layerVisibility:this.illustration.children.map(c=>({name:c.name,visible:c.visible})),boundsM:this.cars.B.tools?.state().nativeDisplay?.boundsM??null,label:'示意 / 非CFD',clock:false},
      forceMode:{A:this.cars.A.nativeForceMode?'native':'legacy',B:this.cars.B.nativeForceMode?'native':'legacy'},
      poses:{A:this.cars.A.root.matrixWorld.toArray(),B:this.cars.B.root.matrixWorld.toArray()},assetStatus:this.assetStatus.hidden?'ready':this.assetStatus.textContent};
  }
  async capturePng(): Promise<Readonly<{png: Blob; metadata: ReturnType<VehicleScene['inspectionState']>}>> {
    const renderer=this.renderer,epoch=this.contextEpoch;
    if(!this.body||!renderer||this.failed||this.disposed||renderer.getContext().isContextLost())throw new GeometryError('Asset','valid rendered body required');
    this.cars.A.tools?.refresh();this.cars.B.tools?.refresh();
    renderer.render(this.scene,this.camera);const metadata=this.inspectionState();
    const png=await new Promise<Blob>((resolve,reject)=>renderer.domElement.toBlob(blob=>blob?resolve(blob):reject(new GeometryError('Asset','PNG encoding')),'image/png'));
    if(this.disposed||this.failed||this.contextEpoch!==epoch||renderer.getContext().isContextLost())throw new GeometryError('Asset','WebGL context invalidated the captured frame');
    return {png,metadata};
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
    this.cars.A.root.visible = this.body !== null && mode !== 'tunnel';
    for (const id of ['A', 'B'] as const) {
      const car = this.cars[id], sample = pair?.[id] ?? null;
      const x = mode === 'tunnel' ? 0 : sample?.x ?? 0;
      car.root.quaternion.identity();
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
    // Keep the shadow frustum and the warm key over the viewed cars.
    this.keyTarget.position.copy(this.focus);
    this.keyLight.position.set(this.focus.x + 6, this.focus.y - 8, this.focus.z + 14);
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
    if(car.nativeForceMode)return;
    this.forceArrow(car.drag, sample?.drag ?? 0);
    const q = sample ? .5 * density * sample.airSpeed * sample.airSpeed : 0;
    const rearForce = vehicle.rear.enabled ? q * vehicle.rear.area * wingCoefficients(vehicle.rear).cl : 0;
    const sideForce = vehicle.side.enabled ? q * vehicle.side.area * wingCoefficients(vehicle.side).cl : 0;
    for (let i = 0; i < 3; i++) {
      const arrow = car.down[i]!, force = i === 0 ? rearForce : sideForce;
      this.forceArrow(arrow, force);
      arrow.position.set(i===0?BODY.rearX:BODY.sideX,i===0?0:(i===1?-1:1)*(BODY.width/2+vehicle.side.span/2),i===0?BODY.rearZ:BODY.sideZ);
      // The head ends at its wing; the drag vector is raised above the body.
      // This is the disclosed positional offset, not a force/length change.
      arrow.position.z += force * FORCE_SCALE + .06;
    }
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
    this.camera.up.set(0,0,1);
    const delta = this.mode === 'trajectory' ? this.historyEnd - this.historyStart : Math.abs((this.pair?.A.x ?? 0) - (this.pair?.B.x ?? 0));
    const halfX = (delta + BODY.length + 1.0) / 2;
    const radius = this.mode === 'tunnel' ? 5.4 : Math.hypot(halfX, 3.0, 1.0);
    const verticalHalf = THREE.MathUtils.degToRad(this.camera.fov / 2);
    const limitingHalf = Math.min(verticalHalf, Math.atan(Math.tan(verticalHalf) * this.camera.aspect));
    const distance = radius / Math.sin(limitingHalf);
    this.offset.set(.63, -.92, .64).normalize().multiplyScalar(distance);
    this.camera.position.copy(this.focus).add(this.offset);
    this.setCameraState({positionM:this.camera.position.toArray(),targetM:this.focus.toArray(),up:[0,0,1]});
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
      this.cars.A.tools?.refresh();this.cars.B.tools?.refresh();
      this.renderer.render(this.scene, this.camera);
      this.frame = this.sampling ? 0 : requestAnimationFrame(this.draw);
    } catch (error) {
      this.fail(`三维渲染已停止：${error instanceof Error ? error.message : String(error)}`);
    }
  };

  private readonly contextLost = (event: Event): void => {
    event.preventDefault();
    if (this.disposed || !this.renderer?.getContext().isContextLost()) return;
    this.contextUnavailable = true;
    this.contextEpoch++;
    this.fail('WebGL 图形上下文丢失，三维显示已暂停。等待浏览器恢复；当前画面不代表继续计算。');
    releaseSceneBindings([this.scene]);
    this.dashes.dispose();
    for (const texture of this.textures) texture.dispose();
    this.releaseEnvironment();
    this.keyLight.shadow.dispose();
    this.keyLight.shadow.map = null;
    this.keyLight.shadow.mapPass = null;
  };

  private readonly contextRestored = (): void => {
    if (this.disposed || !this.contextUnavailable || !this.renderer || this.renderer.getContext().isContextLost()) return;
    try {
      this.installEnvironment(this.renderer);
      if (this.renderer.getContext().isContextLost()) return;
    } catch (error) {
      this.fail(`WebGL 图形资源恢复失败：${error instanceof Error ? error.message : String(error)}`);
      return;
    }
    this.contextUnavailable = false;
    this.failed = false;
    this.warning?.remove();
    this.warning = null;
    this.fitButton.disabled = false;
    this.resize();
    this.frame = this.sampling ? 0 : requestAnimationFrame(this.draw);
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

  private installEnvironment(renderer: THREE.WebGLRenderer): void {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    try {
      this.environmentTarget = pmrem.fromScene(room, .04);
      this.environmentTexture = this.environmentTarget.texture;
      this.scene.environment = this.environmentTexture;
    } finally {
      room.dispose();
      pmrem.dispose();
    }
  }

  private releaseEnvironment(): void {
    this.scene.environment = null;
    this.environmentTarget?.dispose();
    this.environmentTarget = null;
    this.environmentTexture = null;
  }

  dispose(): void {
    if (this.disposed) return;
    this.disposed = true;this.sampling = false;this.loadEpoch++;this.loading?.abort();
    for(const car of Object.values(this.cars)){car.tools?.dispose();car.paint.dispose();}
    this.assetStatus.remove();this.illustrationLabel.remove();
    if(!this.nativePointMarker.parent){this.nativePointMarker.geometry.dispose();this.nativePointMarker.material.dispose();}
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
    this.releaseEnvironment();
    this.keyLight.shadow.map?.dispose();
    this.keyLight.shadow.map = null;
    this.keyLight.dispose();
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
