import * as THREE from 'three';
import {bodyPoint, componentId, GeometryError} from './geometry-loader.ts';
import type {BodyComponent, CanonicalBody, ComponentId, PointM, QuaternionWxyz} from './geometry-loader.ts';
import type {NativeDisplay, NativeDisplaySlot} from './native-display.ts';
import {FASTBACK_STUDIO_ANCHORS, hubQuaternionWxyz, knuckleCounterMatrix} from './studio-motion.ts';
import type {DisplayBatch, DisplayGroupId} from './display-loader.ts';

export type SurfaceAnchor = Readonly<{componentId: ComponentId; localM: PointM; nativeBatch?: number; displayAssetHash?: string}>;
export type InspectionId = ComponentId | DisplayGroupId;
/** Canonical engineering owner, independent of the display's separately selectable part/instance. */
export function nativeInspectionComponent(batch: Pick<DisplayBatch,'instance'>): ComponentId {return batch.instance?componentId('tyre_'+batch.instance):'closed_body';}
/** Body-to-display-world rigid pose. Caller owns any disclosed comparison lane offset. */
export type BodyPose = Readonly<{positionM: PointM; quaternionWxyz: QuaternionWxyz}>;
export type Section = Readonly<{axis: 0 | 1 | 2; offsetM: number; retainPositive: boolean}>;
export type CameraState = Readonly<{positionM: PointM; targetM: PointM; up: PointM}>;
/** Schematic annotation of supplied native power; endpoints do not resolve drivetrain/contact topology. */
export type PowerFlow = Readonly<{from: SurfaceAnchor; to: SurfaceAnchor; watts: number; sourceIdentity: string}>;
export type Measurement = Readonly<{a: SurfaceAnchor; b: SurfaceAnchor; distanceM: number; frame: 'body'; geometryHash: string; authority: 'canonical-binary64' | 'native-display-binary64' | 'mixed-binary64'}>;
/** Shown when a selectable display-furniture point is refused as an engineering measurement. */
export const DISPLAY_FURNITURE_MEASUREMENT = '展示件不可用于工程测量';
/** Native batch id and display asset hash are one anchor. Either field alone is not a canonical point. */
export const INCOMPLETE_NATIVE_ANCHOR = 'incomplete native surface anchor';
export type AvailableNativeForce = Readonly<{kind:'available'; name:string; sourceIdentity:string; pointM:PointM; vectorN:PointM; scaleMPerN?:number}> &
  (Readonly<{frame:'body'}> | Readonly<{frame:'world'; displayOffsetM?:PointM}>);
export type NativeForce = AvailableNativeForce | Readonly<{kind:'unavailable'; name:string; sourceIdentity:string; reason:string}>;
export type NativeWheelMotion = Readonly<{kind:'available'; model:'legacy'|'extended'|'dynamic'; frontAngleRad:number; rearAngleRad:number; steerAngleRad:number; sourceIdentity:string}> |
  Readonly<{kind:'unavailable'; reason:string}>;
export const FORCE_DISPLAY_SCALE_M_PER_N = .001;
const forceDisplayScale = (force:AvailableNativeForce):number => force.scaleMPerN??FORCE_DISPLAY_SCALE_M_PER_N;
const xyz = (v: THREE.Vector3): PointM => Object.freeze([v.x,v.y,v.z]);
/** Authoritative visual-surface id, same prefix rule as the display producer. Not a component, color, or "rim" substring test. */
function visualFurniture(batch: DisplayBatch): boolean {
  const part=batch.nativeMaterial?.materialPart??'';
  return part.startsWith(FASTBACK_STUDIO_ANCHORS.visualSurfaceId);
}
/** Shared engineering mesh copied into the display: shell, glass, hood, and wheel-tyre triangles.
 *  materialSolid 0 with an empty materialPart is that mesh's unset display-solid identity.
 *  Visual-v1 parts, unmarked trim, and every other batch stay selectable and are not sources. */
function engineeringDisplaySource(batch: DisplayBatch): boolean {
  const material=batch.nativeMaterial;
  if(!material||visualFurniture(batch)||material.materialPart!==''||material.materialSolid!==0||batch.primitive!=='triangles')return false;
  if(material.assemblyRole==='wheel-tyre')return batch.component==='wheel'&&batch.instance!=='';
  return material.assemblyRole===''&&(batch.component==='body-shell'||batch.component==='glass'||batch.component==='hood');
}
export function finitePoint(p: PointM): void {
  if (!Array.isArray(p) || p.length !== 3 || !p.every(Number.isFinite)) throw new GeometryError('Transform','finite point');
}
export function rigidPose(pose: BodyPose): void {
  finitePoint(pose.positionM);
  if (pose.quaternionWxyz.length !== 4 || !pose.quaternionWxyz.every(Number.isFinite) || Math.abs(Math.hypot(...pose.quaternionWxyz)-1)>1e-12)
    throw new GeometryError('Transform','unit pose quaternion');
}

/** Release Three.js bindings while the context is lost. The same CPU geometry and materials can be uploaded again. */
export function releaseSceneBindings(roots: readonly THREE.Object3D[], heldMaterials: readonly THREE.Material[] = []): void {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set(heldMaterials);
  for (const root of roots) root.traverse(object => {
    if (object instanceof THREE.Mesh || object instanceof THREE.Line || object instanceof THREE.Points || object instanceof THREE.Sprite) {
      geometries.add(object.geometry);
      for (const material of Array.isArray(object.material) ? object.material : [object.material]) materials.add(material);
    }
  });
  for (const geometry of geometries) geometry.dispose();
  for (const material of materials) material.dispose();
}

/** Display-owned copies only. The input body remains deeply frozen, in binary64. */
export class SceneTools {
  readonly body: CanonicalBody;
  readonly root = new THREE.Group();
  private readonly groups = new Map<ComponentId,THREE.Group>();
  private readonly materials: THREE.MeshPhysicalMaterial[] = [];
  private readonly geometries: THREE.BufferGeometry[] = [];
  private readonly markerGeometry = new THREE.SphereGeometry(.035,12,8);
  private readonly markerMaterial = new THREE.MeshBasicMaterial({color:0xe4c369,depthTest:false});
  private readonly markers = new Map<ComponentId,THREE.Mesh>();
  private readonly annotations = new THREE.Group();
  private readonly flows = new THREE.Group();
  private readonly forceRoot = new THREE.Group();
  private nativeForces: readonly NativeForce[] = [];
  private readonly hiddenNativeForces = new Set<string>();
  private nativeGlyphs: readonly Readonly<{force:AvailableNativeForce; arrow:THREE.ArrowHelper}>[] = [];
  private readonly ruler = new THREE.Line(new THREE.BufferGeometry(),new THREE.LineBasicMaterial({color:0xe4c369,depthTest:false}));
  private section: Section | null = null;
  private explosion = 0;
  private hotspotsVisible = false;
  private anchors: readonly SurfaceAnchor[] = [];
  private measurement: Measurement | null = null;
  private flow: readonly PowerFlow[] = [];
  private lastWorldMatrix: THREE.Matrix4 | null = null;
  private hotspotRootVisible = true;
  private disposed = false;
  private nativeSlot: NativeDisplaySlot | null = null;
  private readonly nativeMarkers = new Map<InspectionId,{marker:THREE.Mesh; anchor:SurfaceAnchor}>();
  private structure = false;
  private wheelMotion: NativeWheelMotion = Object.freeze({kind:'unavailable',reason:'尚无已提交原生样本'});
  private wheelPoseKey = '';
  private wheelTransformCalls = 0;
  private wheelChildWrites = 0;
  private wheelChildSkips = 0;
  private sampleDrawCache: {display: NativeDisplay; body: THREE.Mesh | null; rotors: {instance: string; draw: THREE.Mesh | null}[]} | null = null;
  constructor(body: CanonicalBody, paint: THREE.MeshPhysicalMaterial) {
    this.body=body;
    this.root.name = 'canonical-body';
    const positions = new THREE.Float32BufferAttribute(body.vertices.flatMap(p=>[...p]),3);
    for (const c of body.components) {
      const group = new THREE.Group(); group.name=c.id; group.position.fromArray(c.translationM);
      const [w,x,y,z]=c.quaternionWxyz; group.quaternion.set(x,y,z,w); this.groups.set(c.id,group); this.root.add(group);
      const patches = new Map<number,number[]>();
      for (const f of body.triangles) if (f.component===c.index) {
        const indices=patches.get(f.patch) ?? []; indices.push(...f.vertices); patches.set(f.patch,indices);
      }
      for (const [patch,indices] of patches) {
        const geometry=new THREE.BufferGeometry(); geometry.setAttribute('position',positions); geometry.setIndex(indices); geometry.computeVertexNormals();
        const material=paint.clone();
        if (patch===1) {material.color.setHex(0x10242e);material.metalness=.04;material.roughness=.11;material.clearcoat=.65;material.clearcoatRoughness=.09;material.envMapIntensity=.9;}
        if (patch===7) {material.color.setHex(0x0a0e12);material.metalness=0;material.roughness=.95;material.clearcoat=0;material.envMapIntensity=1;}
        material.side=THREE.DoubleSide; material.userData.patch=patch;
        const mesh=new THREE.Mesh(geometry,material);mesh.name=c.id+':'+patch;mesh.userData.componentId=c.id;mesh.castShadow=true;mesh.receiveShadow=true;
        group.add(mesh);this.materials.push(material);this.geometries.push(geometry);
      }
      const marker=new THREE.Mesh(this.markerGeometry,this.markerMaterial);marker.name=c.id+' hotspot';marker.renderOrder=10;marker.visible=false;
      if(c.id==='closed_body')marker.position.z=.45;group.add(marker);this.markers.set(c.id,marker);
    }
    this.ruler.visible=false;this.ruler.renderOrder=10;this.annotations.add(this.ruler);this.root.add(this.annotations,this.flows,this.forceRoot);
  }
  private component(id: ComponentId): BodyComponent {
    const c=this.body.components.find(c=>c.id===componentId(id));if(!c)throw new GeometryError('Component',id);return c;
  }
  private group(id: ComponentId): THREE.Group {
    const group=this.groups.get(componentId(id));if(!group)throw new GeometryError('Component',id);return group;
  }
  /** Ownership transfers only after admission. Scientific geometry remains available but is not drawn twice. */
  attachNativeDisplay(slot: NativeDisplaySlot): void {
    const display=slot.display;
    if(this.disposed||!display||display.packet.surface!=='sculpted-scene'||display.packet.object!=='body'||display.packet.mode!==0||display.packet.hoodDegrees!==0||display.packet.engineeringBodyId!==this.body.identity.geometryId||
      !display.packet.batches.some(b=>b.owner==='body')||!display.packet.groups.some(g=>g.id==='wheels'&&g.owner==='wheels'&&g.status==='separable')||
      !['FL','FR','RL','RR'].every(id=>display.packet.batches.some(b=>b.instance===id)))
      throw new GeometryError('Component','native display/body binding');
    if(this.nativeSlot===slot)return;
    this.clearMeasurement();this.clearFlows();this.flow=[];this.nativeSlot?.dispose();this.nativeSlot=slot;this.sampleDrawCache=null;this.root.add(slot.root);
    for(const group of this.groups.values())for(const child of group.children)if(child instanceof THREE.Mesh)child.visible=false;
    for(const {marker} of this.nativeMarkers.values())marker.removeFromParent();this.nativeMarkers.clear();
    for(const {id,anchor} of this.hotspots()){
      const marker=new THREE.Mesh(this.markerGeometry,this.markerMaterial);
      marker.name=id+' native hotspot';marker.renderOrder=10;marker.visible=false;this.annotations.add(marker);
      this.nativeMarkers.set(id,{marker,anchor});
    }
    this.wheelPoseKey='';
    if(this.section)this.updateClipping();
    this.setStructure(this.structure);this.setExplode(this.explosion);this.setHotspots(this.hotspotsVisible);
  }
  /** Sampling-only read-back, after the renderer has refreshed world matrices. Never scans the mesh tree per frame or forces a matrix refresh. */
  sampleNativeDrawTransforms(): {body: {drawId: string; matrix: number[]} | null; rotors: {instance: string; drawId: string | null; matrix: number[] | null}[]} {
    const display = this.nativeSlot?.display;
    if (!display) { this.sampleDrawCache = null; return {body: null, rotors: []}; }
    if (this.sampleDrawCache?.display !== display) {
      const meshes = display.draws.filter((object): object is THREE.Mesh => object instanceof THREE.Mesh);
      const matches = (object: THREE.Mesh, predicate: (batch: DisplayBatch) => boolean) => {
        const slots = object.userData.batchSlots as {batchIndex: number}[] | undefined;
        return !!slots?.some(slot => { const batch = display.packet.batches[slot.batchIndex]; return !!batch && predicate(batch); });
      };
      const body = meshes.find(object => matches(object, batch => batch.owner === 'body' && batch.component === 'body-shell')) ?? null;
      const rotors = ['FL', 'FR', 'RL', 'RR'].map(instance => ({instance, draw: meshes.find(object => matches(object, batch =>
        batch.instance === instance && batch.nativeMaterial?.assemblyRole === 'wheel-rotor' && batch.nativeMaterial.materialPart.endsWith('/brake-disc'))) ?? null}));
      this.sampleDrawCache = {display, body, rotors};
    }
    const available = (draw: THREE.Mesh | null): draw is THREE.Mesh => {
      if (!draw || !this.visible(draw) || !draw.geometry.index?.count || draw.geometry.drawRange.count === 0
        || !(Array.isArray(draw.material) ? draw.material : [draw.material]).some(material => material.visible && material.opacity > 0)) return false;
      let parent: THREE.Object3D | null = draw;
      while (parent && parent !== this.root) parent = parent.parent;
      return parent === this.root;
    };
    const {body, rotors} = this.sampleDrawCache;
    const inverseBody = this.root.matrixWorld.clone().invert();
    const relative = new THREE.Matrix4();
    return {
      body: available(body) ? {drawId: body.name, matrix: body.matrixWorld.toArray()} : null,
      rotors: rotors.map(({instance, draw}) => ({instance, drawId: draw?.name ?? null,
        matrix: available(draw) ? relative.multiplyMatrices(inverseBody, draw.matrixWorld).toArray() : null})),
    };
  }
  wheelTransformCounts(): Readonly<{calls:number; childWrites:number; childSkips:number}> {
    return {calls:this.wheelTransformCalls, childWrites:this.wheelChildWrites, childSkips:this.wheelChildSkips};
  }
  private nativeBatch(anchor: SurfaceAnchor): DisplayBatch | null {
    const listed=anchor.nativeBatch!==undefined,named=anchor.displayAssetHash!==undefined;
    if(!listed&&!named)return null;
    if(!listed||!named)throw new GeometryError('Component',INCOMPLETE_NATIVE_ANCHOR);
    const index=anchor.nativeBatch;
    if(typeof index!=='number'||!Number.isSafeInteger(index)||index<0)throw new GeometryError('Component','stale native surface anchor');
    const display=this.nativeSlot?.display,batch=display?.packet.batches[index];
    if(!batch||anchor.displayAssetHash!==display?.packet.identity.displayAssetHash||anchor.componentId!==nativeInspectionComponent(batch))throw new GeometryError('Component','stale native surface anchor');
    return batch;
  }
  private sourcePoint(anchor: SurfaceAnchor): PointM {
    finitePoint(anchor.localM);const batch=this.nativeBatch(anchor);
    return batch?xyz(new THREE.Vector3(...anchor.localM).applyMatrix4(new THREE.Matrix4().fromArray(batch.matrix))):bodyPoint(this.component(anchor.componentId),anchor.localM);
  }
  private nativeGroup(id: InspectionId): THREE.Object3D {
    const display=this.nativeSlot?.display;if(!display)throw new GeometryError('Asset','native display unavailable');
    if(id.startsWith('tyre_')){componentId(id);const group=display.root.getObjectByName(id.slice(5));if(group)return group;}
    const group=display.packet.groups.find(g=>g.id===(id==='closed_body'?'body':id));
    if(!group||group.status==='unavailable')throw new GeometryError('Component',group?.reason??String(id));
    const owner=display.root.getObjectByName(group.owner);if(!owner)throw new GeometryError('Component','native group has no geometry: '+id);return owner;
  }
  private visible(object: THREE.Object3D): boolean {let p:THREE.Object3D|null=object;while(p){if(!p.visible)return false;p=p.parent;}return true;}
  private anchor(anchor: SurfaceAnchor): THREE.Vector3 {
    finitePoint(anchor.localM);
    if(this.nativeBatch(anchor)){const object=this.nativeSlot?.display?.objects[anchor.nativeBatch??-1];if(!object)throw new GeometryError('Component','native anchor');return this.root.worldToLocal(object.localToWorld(new THREE.Vector3(...anchor.localM)));}
    return this.root.worldToLocal(this.group(anchor.componentId).localToWorld(new THREE.Vector3(...anchor.localM)));
  }
  setVisibility(id: InspectionId, visible: boolean): void {
    if(typeof visible!=='boolean')throw new GeometryError('Format','visibility');
    if(this.nativeSlot)this.nativeGroup(id).visible=visible;else this.group(componentId(id)).visible=visible;
    this.refresh();
    if(this.hotspotsVisible)this.updateHotspotMarkers();
  }
  setStructure(enabled: boolean): void {this.structure=enabled;for(const m of this.materials)m.wireframe=enabled;
    for(const object of [...(this.nativeSlot?.display?.objects??[]),...(this.nativeSlot?.display?.draws??[])]){const m=object.material;if(m instanceof THREE.MeshPhongMaterial||m instanceof THREE.MeshPhysicalMaterial||m instanceof THREE.MeshBasicMaterial)m.wireframe=enabled;}}
  setColor(color: number): void {
    if(!Number.isInteger(color)||color<0||color>0xffffff)throw new GeometryError('Format','sRGB color');
    for(const m of this.materials)if(m.userData.patch!==1&&m.userData.patch!==7)m.color.setHex(color);
    this.nativeSlot?.display?.setPaint(color);
  }
  setSection(section: Section | null): void {
    if(section && (![0,1,2].includes(section.axis)||!Number.isFinite(section.offsetM)||typeof section.retainPositive!=='boolean'))throw new GeometryError('Transform','section');
    this.refresh();
    this.section=section ? Object.freeze({...section}) : null;
    this.updateClipping();
    if(this.hotspotsVisible)this.updateHotspotMarkers();
  }
  setExplode(progress: number): void {
    if(!Number.isFinite(progress)||progress<0||progress>1)throw new GeometryError('Transform','explode [0,1]');
    this.explosion=progress;
    for(const c of this.body.components){const group=this.group(c.id);group.position.fromArray(c.translationM);
      if(c.id==='closed_body')group.position.z+=.55*progress;else{group.position.y+=Math.sign(c.translationM[1])*.42*progress;if(this.nativeSlot)group.position.x+=Math.sign(c.translationM[0])*.10*progress;}}
    const display=this.nativeSlot?.display;
    // Original VehicleScene display offsets: body lift, separate cabin lift, axle/wheel separation; structure stays assembled.
    if(display)for(const owner of display.root.children)owner.position.set(owner.name==='interior'?-.30*progress:0,0,owner.name==='body'?.55*progress:owner.name==='interior'?1.05*progress:0);
    this.updateWheelTransforms();
    this.refresh();
    this.root.updateWorldMatrix(false,true);
    this.updateHotspotMarkers();
    this.updateRuler();
    this.updateFlows();
  }
  /** Accepted native wheel angles are display inputs; unavailable data leaves a labelled static pose. */
  setWheelMotion(motion: NativeWheelMotion): void {
    if(motion.kind==='available'){
      if(![motion.frontAngleRad,motion.rearAngleRad,motion.steerAngleRad].every(Number.isFinite)||!motion.sourceIdentity.trim())
        throw new GeometryError('Transform','finite native wheel angles and source required');
    }else if(motion.kind==='unavailable'){
      if(!motion.reason.trim())throw new GeometryError('Transform','native wheel unavailable reason');
    }else{const missing:never=motion;throw new GeometryError('Transform',String(missing));}
    const previous=this.wheelMotion;
    const anglesChanged=previous.kind!==motion.kind||(previous.kind==='available'&&motion.kind==='available'&&
      (previous.frontAngleRad!==motion.frontAngleRad||previous.rearAngleRad!==motion.rearAngleRad||previous.steerAngleRad!==motion.steerAngleRad));
    this.wheelMotion=Object.freeze({...motion});
    const wheels=this.updateWheelTransforms();
    this.refresh();
    if(wheels){
      wheels.updateWorldMatrix(true,true);
      if(this.hotspotsVisible||anglesChanged)this.updateHotspotMarkers();
      this.updateRuler();
      this.updateFlows();
    }
  }
  private updateWheelTransforms(): THREE.Object3D | undefined {
    const wheels=this.nativeSlot?.display?.root.getObjectByName('wheels');if(!wheels)return;
    this.wheelTransformCalls+=1;
    const motion=this.wheelMotion,turn=2*Math.PI;
    const poseKey=JSON.stringify({motion, explosion:this.explosion, display:this.nativeSlot?.display?.packet.identity.displayAssetHash??''});
    const poseUnchanged=poseKey===this.wheelPoseKey;
    for(const instance of wheels.children){
      const c=this.component(componentId('tyre_'+instance.name)),front=instance.name.startsWith('F');
      let angle=motion.kind==='available'?(front?motion.frontAngleRad:motion.rearAngleRad)%turn:0;
      if(angle>Math.PI)angle-=turn;else if(angle< -Math.PI)angle+=turn;
      const steer=motion.kind==='available'&&front?motion.steerAngleRad:0;
      const [w, x, y, z]=hubQuaternionWxyz(steer, angle);
      const rotation=new THREE.Quaternion(x, y, z, w);
      const pivot=new THREE.Vector3(...c.translationM),offset=new THREE.Vector3(
        Math.sign(c.translationM[0])*.10*this.explosion,Math.sign(c.translationM[1])*.42*this.explosion,0);
      instance.quaternion.copy(rotation);
      instance.position.copy(offset).add(pivot).sub(pivot.clone().applyQuaternion(rotation));
      const pivotM = pivot.toArray() as [number, number, number];
      for(const child of instance.children){
        const data=child.userData as {bindMatrix?: THREE.Matrix4; motion?: string; appliedWheelKey?: string};
        if(!data.bindMatrix)data.bindMatrix=child.matrix.clone();
        if(poseUnchanged&&data.appliedWheelKey===poseKey){this.wheelChildSkips+=1;continue;}
        if(data.motion==='knuckle'){
          child.matrix.fromArray(knuckleCounterMatrix(pivotM, angle)).multiply(data.bindMatrix);
          child.matrixWorldNeedsUpdate=true;
          this.wheelChildWrites+=1;
        }else this.wheelChildSkips+=1;
        data.appliedWheelKey=poseKey;
      }
    }
    this.wheelPoseKey=poseKey;
    return wheels;
  }
  setHotspots(visible: boolean): void {
    this.hotspotsVisible=visible;
    for(const marker of this.markers.values())marker.visible=visible&&!this.nativeSlot;
    if(visible)this.updateHotspotMarkers();
    else for(const {marker} of this.nativeMarkers.values())marker.visible=false;
  }
  private updateHotspotMarkers(): void {
    const display=this.nativeSlot?.display;if(!display)return;
    if(!this.hotspotsVisible){
      // Apply the same two transforms as hotspot queries to the installed anchors.
      const inverse=this.root.matrixWorld.clone().invert();
      for(const {marker,anchor} of this.nativeMarkers.values()){
        const object=display.objects[anchor.nativeBatch??-1];if(!object?.visible)continue;
        marker.position.fromArray(anchor.localM).applyMatrix4(object.matrixWorld).applyMatrix4(inverse);
      }
      return;
    }
    this.hotspotRootVisible=this.visible(this.root);
    for(const h of this.hotspots()){
      const marker=this.nativeMarkers.get(h.id)?.marker;
      if(marker){marker.position.fromArray(h.displayM);marker.visible=h.visible;}
    }
  }
  hotspots(): readonly Readonly<{id: InspectionId; anchor: SurfaceAnchor; sourceM: PointM; displayM: PointM; visible: boolean}>[] {
    const display=this.nativeSlot?.display;
    if(display){const entries=new Map<InspectionId,number>();display.packet.batches.forEach((batch,i)=>{if(display.objects[i]?.visible&&engineeringDisplaySource(batch)){const id=batch.instance?nativeInspectionComponent(batch):batch.canonicalPart;entries.set(id,entries.get(id)??i);}});
      return [...entries].map(([id,index])=>{const batch=display.packet.batches[index],object=display.objects[index];if(!batch||!object)throw new GeometryError('Component','native hotspot');
        const [x,y,z]=batch.positions;if(x===undefined||y===undefined||z===undefined)throw new GeometryError('Format','native hotspot vertex');
        const anchor:SurfaceAnchor=Object.freeze({componentId:nativeInspectionComponent(batch),nativeBatch:index,displayAssetHash:display.packet.identity.displayAssetHash,localM:Object.freeze([x,y,z] satisfies PointM)});
        const displayM=xyz(this.anchor(anchor)),coordinate=displayM[this.section?.axis??0],retained=!this.section||(this.section.retainPositive?coordinate>=this.section.offsetM:coordinate<=this.section.offsetM);
        return Object.freeze({id,anchor,sourceM:this.sourcePoint(anchor),displayM,visible:this.hotspotsVisible&&this.visible(object)&&retained});});}
    return this.body.components.map(c=>{const local:PointM=Object.freeze(c.id==='closed_body'?[0,0,.45]:[0,0,0]);const anchor=Object.freeze({componentId:c.id,localM:local});
      return Object.freeze({id:c.id,anchor,sourceM:bodyPoint(c,local),displayM:xyz(this.anchor(anchor)),visible:this.hotspotsVisible&&this.group(c.id).visible});});
  }
  /** Selectable display furniture is not an engineering source. An incomplete or foreign native anchor fails closed. */
  measurementAdmission(anchor: SurfaceAnchor): 'engineering' | 'display-furniture' {
    const batch=this.nativeBatch(anchor);
    return !batch||engineeringDisplaySource(batch)?'engineering':'display-furniture';
  }
  measure(a: SurfaceAnchor,b: SurfaceAnchor): Measurement {
    if(this.measurementAdmission(a)==='display-furniture'||this.measurementAdmission(b)==='display-furniture')
      throw new GeometryError('Component',DISPLAY_FURNITURE_MEASUREMENT);
    const pa=this.sourcePoint(a),pb=this.sourcePoint(b);
    const copy=(p:SurfaceAnchor):SurfaceAnchor=>Object.freeze({...p,localM:Object.freeze([...p.localM] satisfies PointM)});
    const authority=a.nativeBatch===undefined&&b.nativeBatch===undefined?'canonical-binary64':a.nativeBatch!==undefined&&b.nativeBatch!==undefined?'native-display-binary64':'mixed-binary64';
    const result:Measurement=Object.freeze({a:copy(a),b:copy(b),distanceM:Math.hypot(pa[0]-pb[0],pa[1]-pb[1],pa[2]-pb[2]),frame:'body',geometryHash:this.body.identity.scientificGeometryHash,authority});
    this.measurement=result;this.anchors=[result.a,result.b];this.updateRuler();return result;
  }
  private updateRuler(): void {
    if(this.anchors.length!==2)return;
    this.ruler.geometry.dispose();
    this.ruler.geometry=new THREE.BufferGeometry().setFromPoints(this.anchors.map(a=>this.anchor(a)));
    this.ruler.visible=true;
  }
  clearMeasurement(): void {this.measurement=null;this.anchors=[];this.ruler.visible=false;}
  pick(ndc: readonly [number,number], camera: THREE.Camera): SurfaceAnchor | null {
    if(!ndc.every(Number.isFinite))throw new GeometryError('Transform','pick coordinates');
    this.root.updateWorldMatrix(true,true);camera.updateMatrixWorld();const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2(...ndc),camera);
    const display=this.nativeSlot?.display;
    if(display){ray.params.Line.threshold=.01;ray.params.Points.threshold=.01;const meshes=display.draws.filter(o=>this.visible(o));for(const hit of ray.intersectObjects(meshes,false)){
      const vertexIndex=hit.face?.a,index=display.batchIndexAt(hit.object, vertexIndex, hit.index),batch=display.packet.batches[index];if(!batch)throw new GeometryError('Component','native pick');
      const slot=display.batchSlot(index);
      const localRay=ray.ray.clone().applyMatrix4(hit.object.matrixWorld.clone().invert());let exact:THREE.Vector3|null=null;
      const vertex=(i:number)=>{const x=batch.positions[i*3],y=batch.positions[i*3+1],z=batch.positions[i*3+2];if(x===undefined||y===undefined||z===undefined)throw new GeometryError('Format','native pick vertex');return new THREE.Vector3(x,y,z);};
      if(hit.face){
        exact=localRay.intersectTriangle(vertex(hit.face.a-slot.vertexStart),vertex(hit.face.b-slot.vertexStart),vertex(hit.face.c-slot.vertexStart),false,new THREE.Vector3());
      }else if(hit.index!==undefined&&hit.object instanceof THREE.LineSegments){const local=hit.index-slot.indexStart,a=batch.indices[local],b=batch.indices[local+1];if(a===undefined||b===undefined)throw new GeometryError('Format','native line segment');
        const point=new THREE.Vector3();ray.ray.distanceSqToSegment(hit.object.localToWorld(vertex(a)),hit.object.localToWorld(vertex(b)),new THREE.Vector3(),point);exact=hit.object.worldToLocal(point);
      }else if(hit.index!==undefined&&hit.object instanceof THREE.Points)exact=vertex(hit.index-slot.vertexStart);
      if(!exact)continue;const p=this.root.worldToLocal(hit.object.localToWorld(exact.clone()));if(this.section){const coordinate=p.getComponent(this.section.axis);if(this.section.retainPositive?coordinate<this.section.offsetM:coordinate>this.section.offsetM)continue;}
      return Object.freeze({componentId:nativeInspectionComponent(batch),nativeBatch:index,displayAssetHash:display.packet.identity.displayAssetHash,localM:xyz(exact)});
    }return null;}
    const meshes:THREE.Object3D[]=[];for(const group of this.groups.values())if(group.visible)for(const child of group.children)if(child instanceof THREE.Mesh&&child.userData.componentId)meshes.push(child);
    for(const hit of ray.intersectObjects(meshes,false)){
      const id=componentId(hit.object.userData.componentId),group=this.group(id),face=hit.face;
      if(!face)continue;const [a,b,c]=[face.a,face.b,face.c].map(index=>this.body.vertices[index]);if(!a||!b||!c)throw new GeometryError('Format','picked triangle');
      const exact=ray.ray.clone().applyMatrix4(group.matrixWorld.clone().invert()).intersectTriangle(new THREE.Vector3(...a),new THREE.Vector3(...b),new THREE.Vector3(...c),false,new THREE.Vector3());
      if(!exact)continue;const p=this.root.worldToLocal(group.localToWorld(exact.clone()));
      if(this.section){const coordinate=[p.x,p.y,p.z][this.section.axis];if(coordinate!==undefined&&(this.section.retainPositive?coordinate<this.section.offsetM:coordinate>this.section.offsetM))continue;}
      return Object.freeze({componentId:id,localM:xyz(exact)});
    }return null;
  }
  setPowerFlow(flow: readonly PowerFlow[]): void {
    const accepted=flow.map(f=>{this.component(f.from.componentId);this.component(f.to.componentId);finitePoint(f.from.localM);finitePoint(f.to.localM);
      this.sourcePoint(f.from);this.sourcePoint(f.to);
      if(!Number.isFinite(f.watts)||!f.sourceIdentity.trim())throw new GeometryError('Format','native power/source');
      return Object.freeze({...f,from:Object.freeze({...f.from,localM:Object.freeze([...f.from.localM] satisfies PointM)}),to:Object.freeze({...f.to,localM:Object.freeze([...f.to.localM] satisfies PointM)})});});
    this.clearFlows();this.flow=Object.freeze(accepted);
    for(const f of accepted){const arrow=new THREE.ArrowHelper(new THREE.Vector3(1,0,0),new THREE.Vector3(),1,0xe4c369,.12,.05);arrow.userData.watts=f.watts;arrow.userData.sourceIdentity=f.sourceIdentity;
      for(const glyph of [arrow.line,arrow.cone]){glyph.renderOrder=20;const materials=Array.isArray(glyph.material)?glyph.material:[glyph.material];for(const m of materials)m.depthTest=false;}
      this.flows.add(arrow);}this.updateFlows();
  }
  private updateFlows(): void {
    this.flow.forEach((f,i)=>{const arrow=this.flows.children[i];if(!(arrow instanceof THREE.ArrowHelper))return;
      const a=this.anchor(f.watts<0?f.to:f.from),b=this.anchor(f.watts<0?f.from:f.to),direction=b.sub(a),length=direction.length();arrow.position.copy(a);arrow.visible=length>0&&f.watts!==0;
      if(length>0){arrow.setDirection(direction.normalize());arrow.setLength(length,Math.min(.12,length*.25),Math.min(.05,length*.15));}});
  }
  private clearFlows(): void {for(const object of [...this.flows.children]){if(object instanceof THREE.ArrowHelper)object.dispose();this.flows.remove(object);}}
  /** Presentation of supplied native wrenches only. Missing numeric points never become CG/origin defaults. */
  setNativeForces(forces: readonly NativeForce[]): void {
    const copy=(p:PointM):PointM=>{finitePoint(p);return Object.freeze([...p] satisfies PointM);};
    const accepted=forces.map((f):NativeForce=>{
      if(!f.name.trim()||!f.sourceIdentity.trim())throw new GeometryError('Format','native force identity');
      switch(f.kind){
        case 'unavailable': if(!f.reason.trim())throw new GeometryError('Format','native force unavailable reason');return Object.freeze({...f});
        case 'available': {
          const pointM=copy(f.pointM),vectorN=copy(f.vectorN);
          const magnitude=Math.hypot(...vectorN),scale=forceDisplayScale(f);
          if(!Number.isFinite(magnitude))throw new GeometryError('Transform','native force magnitude');
          if(!Number.isFinite(scale)||scale<=0)throw new GeometryError('Transform','native force scale');
          const length=magnitude*scale;
          if(!Number.isFinite(length)||(magnitude>0&&length===0))
            throw new GeometryError('Transform','native force display length');
          switch(f.frame){
            case 'body': return Object.freeze({...f,pointM,vectorN});
            case 'world': return Object.freeze({...f,pointM,vectorN,...(f.displayOffsetM?{displayOffsetM:copy(f.displayOffsetM)}:{})});
            default: {const unknownFrame:never=f;throw new GeometryError('Transform',String(unknownFrame));}
          }
        }
        default: {const unknownForce:never=f;throw new GeometryError('Format',String(unknownForce));}
      }
    });
    this.refresh();
    const previous=[...this.nativeGlyphs];
    this.nativeForces=Object.freeze(accepted);
    this.nativeGlyphs=accepted.filter((f):f is AvailableNativeForce=>f.kind==='available').map(force=>{
      const index=previous.findIndex(g=>g.force.name===force.name);
      const reusable=index<0?undefined:previous.splice(index,1)[0];
      if(reusable)return {force,arrow:reusable.arrow};
      const arrow=new THREE.ArrowHelper(new THREE.Vector3(1,0,0),new THREE.Vector3(),0,0xe4c369);
      arrow.name=force.name;
      for(const glyph of [arrow.line,arrow.cone]){glyph.renderOrder=21;const materials=Array.isArray(glyph.material)?glyph.material:[glyph.material];for(const m of materials)m.depthTest=false;}
      this.forceRoot.add(arrow);return {force,arrow};
    });
    for(const {arrow} of previous){arrow.removeFromParent();arrow.dispose();}
    this.updateNativeForces(false);
  }
  setNativeForceVisible(name:string,visible:boolean):void {
    if(visible)this.hiddenNativeForces.delete(name);
    else this.hiddenNativeForces.add(name);
    for(const {force,arrow} of this.nativeGlyphs)if(force.name===name)
      arrow.visible=visible&&force.vectorN.some(component=>component!==0);
  }
  /** Synchronize the inherited pose, including changes made by the road or car root. */
  refresh(): void {
    this.root.updateWorldMatrix(true,false);
    const poseChanged=!this.lastWorldMatrix?.equals(this.root.matrixWorld);
    if(poseChanged){
      (this.lastWorldMatrix??=new THREE.Matrix4()).copy(this.root.matrixWorld);
      this.root.updateWorldMatrix(false,true);
      if(this.section)this.updateClipping();
      this.updateNativeForces(true);
    }
    if(this.nativeSlot&&(poseChanged||(this.hotspotsVisible&&this.hotspotRootVisible!==this.visible(this.root))))this.updateHotspotMarkers();
  }
  /** Plane is defined in display body coordinates; engineering triangles are never cut or edited. */
  private updateClipping(): void {
    const normal=this.section ? new THREE.Vector3(...[0,1,2].map(i=>i===this.section?.axis?(this.section.retainPositive?1:-1):0)) : null;
    const planes=normal&&this.section?[new THREE.Plane(normal,-this.section.offsetM*(this.section.retainPositive?1:-1)).applyMatrix4(this.root.matrixWorld)]:[];
    for(const m of this.materials){if((m.clippingPlanes?.length??0)!==planes.length)m.needsUpdate=true;m.clippingPlanes=planes;}
    for(const object of [...(this.nativeSlot?.display?.objects??[]),...(this.nativeSlot?.display?.draws??[])])for(const m of Array.isArray(object.material)?object.material:[object.material]){if((m.clippingPlanes?.length??0)!==planes.length)m.needsUpdate=true;m.clippingPlanes=planes;}
  }
  private updateNativeForces(worldOnly: boolean): void {
    let inverse: THREE.Matrix4 | undefined;
    for(const {force,arrow} of this.nativeGlyphs){
      if(worldOnly&&force.frame!=='world')continue;
      const magnitude=Math.hypot(...force.vectorN);
      arrow.visible=magnitude>0&&!this.hiddenNativeForces.has(force.name);
      if(magnitude===0)continue;
      const [x,y,z]=force.vectorN;
      const point=new THREE.Vector3(...force.pointM),direction=new THREE.Vector3(x/magnitude,y/magnitude,z/magnitude);
      switch(force.frame){case 'body':break;case 'world':if(force.displayOffsetM)point.add(new THREE.Vector3(...force.displayOffsetM));inverse??=this.root.matrixWorld.clone().invert();point.applyMatrix4(inverse);direction.transformDirection(inverse);break;
        default:{const unknownFrame:never=force;throw new GeometryError('Transform',String(unknownFrame));}}
      arrow.position.copy(point);
      // ArrowHelper.setDirection snaps near the Y axis. Keep the actual native direction.
      const across=Math.hypot(direction.x,direction.z);
      if(across===0)arrow.quaternion.set(direction.y<0?1:0,0,0,direction.y<0?0:1);
      else arrow.quaternion.setFromAxisAngle(new THREE.Vector3(direction.z/across,0,-direction.x/across),Math.atan2(across,direction.y));
      const length=magnitude*forceDisplayScale(force);
      const headLength=Math.min(.2,length*.28);
      arrow.setLength(length,headLength,Math.min(.09,length*.14));
      // The default minimum shaft can extend beyond a very small arrow's native tip.
      arrow.line.scale.y=length-headLength;
      arrow.line.updateMatrix();
    }
  }
  sectionSegments(): readonly (readonly [PointM,PointM])[] {
    const section=this.section;if(!section)return [];const result:(readonly [PointM,PointM])[]=[];
    const display=this.nativeSlot?.display;
    if(display){this.root.updateWorldMatrix(true,true);display.packet.batches.forEach((batch,i)=>{const object=display.objects[i];if(!(object instanceof THREE.Mesh)||!this.visible(object))return;
      const matrix=this.root.matrixWorld.clone().invert().multiply(object.matrixWorld);
      for(let j=0;j<batch.indices.length;j+=3){const vertices=batch.indices.slice(j,j+3).map(index=>new THREE.Vector3(batch.positions[index*3],batch.positions[index*3+1],batch.positions[index*3+2]).applyMatrix4(matrix));const hits:PointM[]=[];
        for(const [a,b] of [[0,1],[1,2],[2,0]] as const){const p=vertices[a],q=vertices[b];if(!p||!q)continue;const da=p.getComponent(section.axis)-section.offsetM,db=q.getComponent(section.axis)-section.offsetM;
          if(da===0)hits.push(xyz(p));if(da*db<0)hits.push(xyz(p.clone().lerp(q,da/(da-db))));}const [a,b]=hits;if(a&&b)result.push(Object.freeze([a,b]));}});return result;}
    for(const f of this.body.triangles){const c=this.body.components[f.component];if(!c)throw new GeometryError('Component','triangle owner');
      const displayComponent={...c,translationM:xyz(this.group(c.id).position)};
      const vertices=f.vertices.map(index=>{const p=this.body.vertices[index];if(!p)throw new GeometryError('Format','vertex');return bodyPoint(displayComponent,p);});const hits:PointM[]=[];
      for(const [a,b] of [[0,1],[1,2],[2,0]] as const){const p=vertices[a],q=vertices[b];if(!p||!q)continue;const da=p[section.axis]-section.offsetM,db=q[section.axis]-section.offsetM;
        if(da===0&&!hits.some(h=>h.every((n,i)=>n===p[i])))hits.push(p);
        if(da*db<0){const t=da/(da-db);hits.push([p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1]),p[2]+t*(q[2]-p[2])]);}}
      const [a,b]=hits;if(a&&b)result.push(Object.freeze([a,b]));
    }return result;
  }
  state() {
    const display=this.nativeSlot?.display;
    const nativeDisplay=display?{...display.state(),groups:display.state().groups.map(g=>({...g,enabled:g.status!=='unavailable'&&!!display.root.getObjectByName(g.owner)})),
      paintColorsSrgb:[...new Set(display.objects.flatMap(o=>(Array.isArray(o.material)?o.material:[o.material]).flatMap(m=>m.userData.materialClass==='body-paint'&&'color' in m&&m.color instanceof THREE.Color?['#'+m.color.getHexString()]:[])))],wireframe:this.structure,
      transforms:display.root.children.flatMap(owner=>[owner,...owner.children.filter(child=>child instanceof THREE.Group)].map(group=>({owner:owner.name,instance:group===owner?'':group.name,translationM:xyz(group.position),
        quaternionWxyz:[group.quaternion.w,group.quaternion.x,group.quaternion.y,group.quaternion.z],visible:this.visible(group)})))}:null;
    const forceScales=new Set(this.nativeGlyphs.filter(({force})=>force.vectorN.some(component=>component!==0)).map(({force})=>forceDisplayScale(force)));
    const forceDisplayScaleMPerN=forceScales.size>1?null:forceScales.values().next().value??FORCE_DISPLAY_SCALE_M_PER_N;
    return {identity:this.body.identity,componentCount:this.body.components.length,canonicalSurfaceVisible:!display,nativeDisplay,section:this.section,explosion:this.explosion,hotspots:this.hotspots(),
      wheelMotion:this.wheelMotion,
      displayMaterials:this.materials.map(m=>({patch:Number(m.userData.patch),colorSrgb:'#'+m.color.getHexString(),metalness:m.metalness,roughness:m.roughness,clearcoat:m.clearcoat,clearcoatRoughness:m.clearcoatRoughness,envMapIntensity:m.envMapIntensity,wireframe:m.wireframe})),
      nativeForces:this.nativeForces,forceDisplayScaleMPerN,
      nativeForceDisplay:this.nativeGlyphs.map(g=>({name:g.force.name,pointDisplayM:xyz(g.arrow.position),visible:g.arrow.visible})),
      components:this.body.components.map(c=>({id:c.id,visible:this.nativeSlot?this.visible(this.nativeGroup(c.id)):this.group(c.id).visible,translationM:xyz(this.group(c.id).position),quaternionWxyz:c.quaternionWxyz})),
      measurement:this.measurement?{...this.measurement,label:'原始几何距离'}:null,powerFlow:this.flow,engineeringBoundaryChanged:false};
  }
  dispose(): void {
    if(this.disposed)return;this.disposed=true;this.nativeSlot?.dispose();this.sampleDrawCache=null;this.nativeMarkers.clear();this.clearFlows();this.nativeGlyphs.forEach(g=>g.arrow.dispose());this.root.removeFromParent();this.root.clear();
    this.geometries.forEach(g=>g.dispose());this.materials.forEach(m=>m.dispose());this.markerGeometry.dispose();this.markerMaterial.dispose();this.ruler.geometry.dispose();this.ruler.material.dispose();
  }
}
