import * as THREE from 'three';
import {bodyPoint, componentId, GeometryError} from './geometry-loader.ts';
import type {BodyComponent, CanonicalBody, ComponentId, PointM, QuaternionWxyz} from './geometry-loader.ts';

export type SurfaceAnchor = Readonly<{componentId: ComponentId; localM: PointM}>;
/** Body-to-display-world rigid pose. Caller owns any disclosed comparison lane offset. */
export type BodyPose = Readonly<{positionM: PointM; quaternionWxyz: QuaternionWxyz}>;
export type Section = Readonly<{axis: 0 | 1 | 2; offsetM: number; retainPositive: boolean}>;
export type CameraState = Readonly<{positionM: PointM; targetM: PointM; up: PointM}>;
/** Schematic annotation of supplied native power; endpoints do not resolve drivetrain/contact topology. */
export type PowerFlow = Readonly<{from: SurfaceAnchor; to: SurfaceAnchor; watts: number; sourceIdentity: string}>;
export type Measurement = Readonly<{a: SurfaceAnchor; b: SurfaceAnchor; distanceM: number; frame: 'body'; geometryHash: string}>;
export type AvailableNativeForce = Readonly<{kind:'available'; name:string; sourceIdentity:string; pointM:PointM; vectorN:PointM}> &
  (Readonly<{frame:'body'}> | Readonly<{frame:'world'; displayOffsetM?:PointM}>);
export type NativeForce = AvailableNativeForce | Readonly<{kind:'unavailable'; name:string; sourceIdentity:string; reason:string}>;
export const FORCE_DISPLAY_SCALE_M_PER_N = .001;
const xyz = (v: THREE.Vector3): PointM => Object.freeze([v.x,v.y,v.z]);
export function finitePoint(p: PointM): void {
  if (!Array.isArray(p) || p.length !== 3 || !p.every(Number.isFinite)) throw new GeometryError('Transform','finite point');
}
export function rigidPose(pose: BodyPose): void {
  finitePoint(pose.positionM);
  if (pose.quaternionWxyz.length !== 4 || !pose.quaternionWxyz.every(Number.isFinite) || Math.abs(Math.hypot(...pose.quaternionWxyz)-1)>1e-12)
    throw new GeometryError('Transform','unit pose quaternion');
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
  private nativeGlyphs: readonly Readonly<{force:AvailableNativeForce; arrow:THREE.ArrowHelper}>[] = [];
  private readonly ruler = new THREE.Line(new THREE.BufferGeometry(),new THREE.LineBasicMaterial({color:0xe4c369,depthTest:false}));
  private section: Section | null = null;
  private explosion = 0;
  private hotspotsVisible = false;
  private anchors: readonly SurfaceAnchor[] = [];
  private measurement: Measurement | null = null;
  private flow: readonly PowerFlow[] = [];
  private annotationsDirty = true;
  private disposed = false;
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
  private anchor(anchor: SurfaceAnchor): THREE.Vector3 {
    finitePoint(anchor.localM); this.root.updateWorldMatrix(true,true);
    return this.root.worldToLocal(this.group(anchor.componentId).localToWorld(new THREE.Vector3(...anchor.localM)));
  }
  setVisibility(id: ComponentId, visible: boolean): void {this.group(id).visible=visible;}
  setStructure(enabled: boolean): void {for(const m of this.materials)m.wireframe=enabled;}
  setColor(color: number): void {
    if(!Number.isInteger(color)||color<0||color>0xffffff)throw new GeometryError('Format','sRGB color');
    for(const m of this.materials)if(m.userData.patch!==1&&m.userData.patch!==7)m.color.setHex(color);
  }
  setSection(section: Section | null): void {
    if(section && (![0,1,2].includes(section.axis)||!Number.isFinite(section.offsetM)||typeof section.retainPositive!=='boolean'))throw new GeometryError('Transform','section');
    this.section=section ? Object.freeze({...section}) : null;this.refresh();
  }
  setExplode(progress: number): void {
    if(!Number.isFinite(progress)||progress<0||progress>1)throw new GeometryError('Transform','explode [0,1]');
    this.explosion=progress;this.annotationsDirty=true;
    for(const c of this.body.components){const group=this.group(c.id);group.position.fromArray(c.translationM);
      if(c.id==='closed_body')group.position.z+=.55*progress;else group.position.y+=Math.sign(c.translationM[1])*.42*progress;}
    this.refresh();
  }
  setHotspots(visible: boolean): void {this.hotspotsVisible=visible;for(const marker of this.markers.values())marker.visible=visible;}
  hotspots(): readonly Readonly<{id: ComponentId; anchor: SurfaceAnchor; sourceM: PointM; displayM: PointM; visible: boolean}>[] {
    return this.body.components.map(c=>{const local:PointM=Object.freeze(c.id==='closed_body'?[0,0,.45]:[0,0,0]);const anchor=Object.freeze({componentId:c.id,localM:local});
      return Object.freeze({id:c.id,anchor,sourceM:bodyPoint(c,local),displayM:xyz(this.anchor(anchor)),visible:this.hotspotsVisible&&this.group(c.id).visible});});
  }
  measure(a: SurfaceAnchor,b: SurfaceAnchor): Measurement {
    finitePoint(a.localM);finitePoint(b.localM);const pa=bodyPoint(this.component(a.componentId),a.localM),pb=bodyPoint(this.component(b.componentId),b.localM);
    const copy=(p:SurfaceAnchor):SurfaceAnchor=>Object.freeze({componentId:p.componentId,localM:Object.freeze([...p.localM] satisfies PointM)});
    const result=Object.freeze({a:copy(a),b:copy(b),distanceM:Math.hypot(pa[0]-pb[0],pa[1]-pb[1],pa[2]-pb[2]),frame:'body' as const,geometryHash:this.body.identity.scientificGeometryHash});
    this.measurement=result;this.anchors=[result.a,result.b];this.annotationsDirty=true;this.refresh();return result;
  }
  clearMeasurement(): void {this.measurement=null;this.anchors=[];this.ruler.visible=false;}
  pick(ndc: readonly [number,number], camera: THREE.Camera): SurfaceAnchor | null {
    if(!ndc.every(Number.isFinite))throw new GeometryError('Transform','pick coordinates');
    this.root.updateWorldMatrix(true,true);camera.updateMatrixWorld();const ray=new THREE.Raycaster();ray.setFromCamera(new THREE.Vector2(...ndc),camera);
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
      if(!Number.isFinite(f.watts)||!f.sourceIdentity.trim())throw new GeometryError('Format','native power/source');
      return Object.freeze({...f,from:Object.freeze({...f.from,localM:Object.freeze([...f.from.localM] satisfies PointM)}),to:Object.freeze({...f.to,localM:Object.freeze([...f.to.localM] satisfies PointM)})});});
    this.clearFlows();this.flow=Object.freeze(accepted);
    for(const f of accepted){const arrow=new THREE.ArrowHelper(new THREE.Vector3(1,0,0),new THREE.Vector3(),1,0xe4c369,.12,.05);arrow.userData.watts=f.watts;arrow.userData.sourceIdentity=f.sourceIdentity;
      for(const glyph of [arrow.line,arrow.cone]){glyph.renderOrder=20;const materials=Array.isArray(glyph.material)?glyph.material:[glyph.material];for(const m of materials)m.depthTest=false;}
      this.flows.add(arrow);}this.refresh();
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
          if(!Number.isFinite(Math.hypot(...vectorN)))throw new GeometryError('Transform','native force magnitude');
          switch(f.frame){
            case 'body': return Object.freeze({...f,pointM,vectorN});
            case 'world': return Object.freeze({...f,pointM,vectorN,...(f.displayOffsetM?{displayOffsetM:copy(f.displayOffsetM)}:{})});
            default: {const unknownFrame:never=f;throw new GeometryError('Transform',String(unknownFrame));}
          }
        }
        default: {const unknownForce:never=f;throw new GeometryError('Format',String(unknownForce));}
      }
    });
    this.nativeGlyphs.forEach(g=>g.arrow.dispose());this.forceRoot.clear();this.nativeForces=Object.freeze(accepted);
    this.nativeGlyphs=accepted.filter((f):f is AvailableNativeForce=>f.kind==='available').map(force=>{
      const arrow=new THREE.ArrowHelper(new THREE.Vector3(1,0,0),new THREE.Vector3(),0,0xe4c369);
      for(const glyph of [arrow.line,arrow.cone]){glyph.renderOrder=21;const materials=Array.isArray(glyph.material)?glyph.material:[glyph.material];for(const m of materials)m.depthTest=false;}
      this.forceRoot.add(arrow);return {force,arrow};});this.refresh();
  }
  /** Plane is defined in display body coordinates; engineering triangles are never cut or edited. */
  refresh(): void {
    this.root.updateWorldMatrix(true,true);
    const normal=this.section ? new THREE.Vector3(...[0,1,2].map(i=>i===this.section?.axis?(this.section.retainPositive?1:-1):0)) : null;
    const planes=normal&&this.section?[new THREE.Plane(normal,-this.section.offsetM*(this.section.retainPositive?1:-1)).applyMatrix4(this.root.matrixWorld)]:[];
    for(const m of this.materials){if((m.clippingPlanes?.length??0)!==planes.length)m.needsUpdate=true;m.clippingPlanes=planes;}
    if(this.annotationsDirty&&this.anchors.length===2){this.ruler.geometry.dispose();this.ruler.geometry=new THREE.BufferGeometry().setFromPoints(this.anchors.map(a=>this.anchor(a)));this.ruler.visible=true;}
    this.annotationsDirty=false;
    this.flow.forEach((f,i)=>{const arrow=this.flows.children[i];if(!(arrow instanceof THREE.ArrowHelper))return;
      const a=this.anchor(f.watts<0?f.to:f.from),b=this.anchor(f.watts<0?f.from:f.to),direction=b.sub(a),length=direction.length();arrow.position.copy(a);arrow.visible=length>0&&f.watts!==0;
      if(length>0){arrow.setDirection(direction.normalize());arrow.setLength(length,Math.min(.12,length*.25),Math.min(.05,length*.15));}});
    const inverse=this.root.matrixWorld.clone().invert();
    for(const {force,arrow} of this.nativeGlyphs){const magnitude=Math.hypot(...force.vectorN);arrow.visible=magnitude>0;if(magnitude===0)continue;
      const point=new THREE.Vector3(...force.pointM),direction=new THREE.Vector3(...force.vectorN).normalize();
      switch(force.frame){case 'body':break;case 'world':if(force.displayOffsetM)point.add(new THREE.Vector3(...force.displayOffsetM));point.applyMatrix4(inverse);direction.transformDirection(inverse);break;
        default:{const unknownFrame:never=force;throw new GeometryError('Transform',String(unknownFrame));}}
      arrow.position.copy(point);arrow.setDirection(direction);const length=magnitude*FORCE_DISPLAY_SCALE_M_PER_N;arrow.setLength(length,Math.min(.2,length*.28),Math.min(.09,length*.14));
    }
  }
  sectionSegments(): readonly (readonly [PointM,PointM])[] {
    const section=this.section;if(!section)return [];const result:(readonly [PointM,PointM])[]=[];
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
    return {identity:this.body.identity,componentCount:this.body.components.length,section:this.section,explosion:this.explosion,hotspots:this.hotspots(),
      displayMaterials:this.materials.map(m=>({patch:Number(m.userData.patch),colorSrgb:'#'+m.color.getHexString(),metalness:m.metalness,roughness:m.roughness,clearcoat:m.clearcoat,clearcoatRoughness:m.clearcoatRoughness,envMapIntensity:m.envMapIntensity,wireframe:m.wireframe})),
      nativeForces:this.nativeForces,forceDisplayScaleMPerN:FORCE_DISPLAY_SCALE_M_PER_N,
      nativeForceDisplay:this.nativeGlyphs.map(g=>({name:g.force.name,pointDisplayM:xyz(g.arrow.position),visible:g.arrow.visible})),
      components:this.body.components.map(c=>({id:c.id,visible:this.group(c.id).visible,translationM:xyz(this.group(c.id).position),quaternionWxyz:c.quaternionWxyz})),
      measurement:this.measurement?{...this.measurement,label:'原始几何距离'}:null,powerFlow:this.flow,engineeringBoundaryChanged:false};
  }
  dispose(): void {
    if(this.disposed)return;this.disposed=true;this.clearFlows();this.nativeGlyphs.forEach(g=>g.arrow.dispose());this.root.removeFromParent();this.root.clear();
    this.geometries.forEach(g=>g.dispose());this.materials.forEach(m=>m.dispose());this.markerGeometry.dispose();this.markerMaterial.dispose();this.ruler.geometry.dispose();this.ruler.material.dispose();
  }
}
