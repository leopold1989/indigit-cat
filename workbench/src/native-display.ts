import * as THREE from 'three';
import {DisplayError, loadNativeDisplay, readNativeDisplay} from './display-loader.ts';
import type {DisplayBatch, DisplayGroupId, DisplayReader, DisplayRequest, DisplayTrust, NativeDisplayPacket} from './display-loader.ts';

type DisplayObject = THREE.Mesh | THREE.LineSegments | THREE.Points;
/** GPU copies of an admitted native packet. Attach root below the existing body pose, never below a wheel offset. */
export class NativeDisplay {
  readonly packet: NativeDisplayPacket;
  readonly root = new THREE.Group();
  readonly objects: readonly DisplayObject[];
  private readonly geometries: THREE.BufferGeometry[] = [];
  private readonly materials: THREE.Material[] = [];
  private readonly owners = new Map<string, THREE.Group>();
  private readonly painted: THREE.Color[] = [];
  private disposed = false;
  constructor(packet: NativeDisplayPacket) {
    this.packet=packet;this.root.name='native-qt-display';
    const objects:DisplayObject[]=[];
    const hiddenStructureOwners=new Set<DisplayGroupId>();
    // The sculpted producer masks entire structure owners when showStructure is false.
    if(packet.surface==='sculpted-scene'&&!packet.showStructure)
      for(const [owner,component] of [['engine','scene-engine'],['drivetrain','scene-drivetrain'],['suspension','scene-suspension']] as const){
        const batches=packet.batches.filter(b=>b.owner===owner);
        if(batches.length&&batches.every(b=>b.component===component&&!b.visible))hiddenStructureOwners.add(owner);
      }
    try {
      for(const batch of packet.batches){
        let owner=this.owners.get(batch.owner);
        if(!owner){owner=new THREE.Group();owner.name=batch.owner;owner.visible=!hiddenStructureOwners.has(batch.owner);this.owners.set(batch.owner,owner);this.root.add(owner);}
        let parent=owner;
        if(batch.instance){const key=batch.owner+':'+batch.instance;let instance=this.owners.get(key);
          if(!instance){instance=new THREE.Group();instance.name=batch.instance;this.owners.set(key,instance);owner.add(instance);}parent=instance;}
        const geometry=new THREE.BufferGeometry();this.geometries.push(geometry);
        geometry.setAttribute('position',new THREE.Float32BufferAttribute(batch.positions,3));
        geometry.setAttribute('normal',new THREE.Float32BufferAttribute(batch.normals,3));
        geometry.setIndex(new THREE.Uint32BufferAttribute(batch.indices,1));
        const material=this.material(batch);this.materials.push(material);
        let object:DisplayObject;
        switch(batch.primitive){
          case 'points':object=new THREE.Points(geometry,material);break;
          case 'lines':case 'line-strip':object=new THREE.LineSegments(geometry,material);break;
          case 'triangles':case 'triangle-fan':case 'quads':case 'quad-strip':object=new THREE.Mesh(geometry,material);break;
          default:{const missing:never=batch.primitive;throw new DisplayError('Format',String(missing));}
        }
        object.name=batch.component+':'+objects.length;object.visible=batch.visible||hiddenStructureOwners.has(batch.owner);
        object.matrix.fromArray(batch.matrix);object.matrixAutoUpdate=false;
        const assemblyRole=batch.nativeMaterial?.assemblyRole??'';
        object.userData={component:batch.component,canonicalPart:batch.canonicalPart,owner:batch.owner,instance:batch.instance,source:batch.source,primitive:batch.primitive,glPrimitive:batch.glPrimitive,materialClass:batch.materialClass,assemblyRole,motion:assemblyRole==='wheel-caliper'?'knuckle':''};
        parent.add(object);objects.push(object);
      }
      this.objects=Object.freeze(objects);
    }catch(error){this.dispose();throw error;}
  }
  private material(batch: DisplayBatch): THREE.Material {
    const [r,g,b,a]=batch.rgba,[sr,sg,sb]=batch.specular;
    if(r===undefined||g===undefined||b===undefined||a===undefined||sr===undefined||sg===undefined||sb===undefined)throw new DisplayError('Format','native material');
    const color=new THREE.Color().setRGB(r,g,b),common={color,opacity:a,transparent:batch.blend,side:THREE.DoubleSide};
    let material:THREE.MeshPhongMaterial | THREE.MeshPhysicalMaterial | THREE.MeshBasicMaterial | THREE.LineBasicMaterial | THREE.PointsMaterial;
    switch(batch.primitive){
      case 'points':material=new THREE.PointsMaterial({...common,size:batch.pointSize,sizeAttenuation:false});break;
      case 'lines':case 'line-strip':material=new THREE.LineBasicMaterial({...common,linewidth:batch.lineWidth});break;
      case 'triangles':case 'triangle-fan':case 'quads':case 'quad-strip':material=batch.lighting?
        (batch.materialClass==='body-paint'
          ? new THREE.MeshPhysicalMaterial({...common,metalness:.52,roughness:.34,clearcoat:.7,clearcoatRoughness:.16,envMapIntensity:.9})
          : new THREE.MeshPhongMaterial({...common,specular:new THREE.Color().setRGB(sr,sg,sb),shininess:batch.shininess}))
        :new THREE.MeshBasicMaterial(common);break;
      default:{const missing:never=batch.primitive;throw new DisplayError('Format',String(missing));}
    }
    material.userData={rgba:batch.rgba,specular:batch.specular,shininess:batch.shininess,lighting:batch.lighting,blend:batch.blend,lineWidth:batch.lineWidth,pointSize:batch.pointSize,materialClass:batch.materialClass};
    if(batch.materialClass==='body-paint')this.painted.push(material.color);
    return material;
  }
  /** Changes only the producer's explicit paint classification. Native alpha/specular and fixed materials remain intact. */
  setPaint(srgb: number): void {
    if(this.disposed)throw new DisplayError('Asset','display disposed');
    if(!Number.isInteger(srgb)||srgb<0||srgb>0xffffff)throw new DisplayError('Format','sRGB paint');
    for(const color of this.painted)color.setHex(srgb);
  }
  /** Merged groups resolve to their native owner; unavailable groups do not acquire invented geometry. */
  setVisibility(id: DisplayGroupId,visible: boolean): void {
    if(this.disposed)throw new DisplayError('Asset','display disposed');
    if(typeof visible!=='boolean')throw new DisplayError('Format','visibility');
    const group=this.packet.groups.find(g=>g.id===id),owner=group?this.owners.get(group.owner):undefined;
    if(!group||!owner||group.status==='unavailable')throw new DisplayError('Component','unavailable group '+id);
    owner.visible=visible;
  }
  state() {
    return {identity:this.packet.identity,surface:this.packet.surface,object:this.packet.object,mode:this.packet.mode,
      groups:this.packet.groups.map(g=>({...g,batchCount:this.packet.batches.filter(b=>b.canonicalPart===g.id).length,ownerVisible:this.owners.get(g.owner)?.visible??false})),
      wheelInstances:[...new Set(this.packet.batches.filter(b=>b.instance!=='').map(b=>b.instance))],
      batchCount:this.objects.length,visibleBatchCount:this.objects.filter(o=>{let p:THREE.Object3D|null=o;while(p){if(!p.visible)return false;p=p.parent;}return true;}).length,
      boundsM:this.packet.boundsM,disposed:this.disposed,solverReady:false,mapEligible:false,scientificStatus:'UNKNOWN'};
  }
  dispose(): void {
    if(this.disposed)return;this.disposed=true;this.root.removeFromParent();this.root.clear();
    this.geometries.forEach(g=>g.dispose());this.materials.forEach(m=>m.dispose());this.owners.clear();this.painted.length=0;
  }
}

/** Stable composition root. Validation and allocation finish before replacing or disposing the last valid objects. */
export class NativeDisplaySlot {
  readonly root = new THREE.Group();
  private current: NativeDisplay | null = null;
  private epoch = 0;
  private disposed = false;
  private loading: AbortController | null = null;
  get display(): NativeDisplay | null {return this.current;}
  async read(reader: DisplayReader,trust: DisplayTrust): Promise<NativeDisplayPacket['identity']> {return this.replace(()=>readNativeDisplay(reader,trust));}
  async load(request: DisplayRequest): Promise<NativeDisplayPacket['identity']> {return this.replace(signal=>loadNativeDisplay({...request,signal:AbortSignal.any([signal,...(request.signal?[request.signal]:[])])}));}
  private async replace(load: (signal: AbortSignal)=>Promise<NativeDisplayPacket>): Promise<NativeDisplayPacket['identity']> {
    if(this.disposed)throw new DisplayError('Asset','slot disposed');
    const epoch=++this.epoch;this.loading?.abort();const controller=new AbortController();this.loading=controller;
    try{
      const packet=await load(controller.signal);
      if(this.disposed||epoch!==this.epoch)throw new DisplayError('Superseded','display load');
      const candidate=new NativeDisplay(packet),previous=this.current;
      this.root.add(candidate.root);this.current=candidate;previous?.dispose();return packet.identity;
    }finally{if(epoch===this.epoch)this.loading=null;}
  }
  dispose(): void {if(this.disposed)return;this.disposed=true;this.epoch++;this.loading?.abort();this.loading=null;this.current?.dispose();this.current=null;this.root.removeFromParent();this.root.clear();}
}
