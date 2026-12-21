import type {NativePoint, NativeRun, NativeSample, NativeSide, Quantity} from './native-client.ts';
import type {AvailableNativeForce, NativeForce} from './scene-tools.ts';

export const NATIVE_FORCE_DISPLAY = {
  gravityWorldZForceN: {category:'gravity', label:'重力', scaleMPerN:0.00005},
  aeroLongitudinalForceN: {category:'aero', label:'纵向气动力', scaleMPerN:0.01},
} as const;

type ForceName = keyof typeof NATIVE_FORCE_DISPLAY;
type Reference = Readonly<{pointM:NativePoint; vectorN:NativePoint}>;
type ForceReading = Readonly<{
  recordIdentity:string;
  category:'gravity'|'aero'|'other';
  quantity:Quantity|null;
}>;
export type NativeForceOverlayEntry = ForceReading & (
  (AvailableNativeForce & Readonly<{frame:'world'; displayOffsetM:NativePoint; scaleMPerN:number}>)
  | (Extract<NativeForce,{kind:'unavailable'}> & Readonly<{reference?:Reference}>)
);
export type NativeForceOverlay = Readonly<Record<NativeSide['id'],readonly NativeForceOverlayEntry[]>>;

const nativeWorldFrames = new Set([
  'RH_X_FORWARD_Y_LEFT_Z_UP',
  'right-handed world Z up; body X forward, Y left; grade uses road tangent/normal; flat extended uses body longitudinal velocity and yaw-only world path; scalar projections are not 3D wrenches',
]);
const aeroScalarFrames = new Set(['road tangent +t','body +X (longitudinal reduction)','body +X']);

export function nativeDisplayOffsetM(side:NativeSide['id']):NativePoint {
  return [0,side==='A'?2.2:-2.2,0];
}

export function nativeForceFrameIdentity(run:NativeRun,sample:NativeSample):string {
  return run.job.runId+'/g'+sample.generation+'/step'+sample.acceptedStep;
}

function styleFor(name:string) {
  return Object.hasOwn(NATIVE_FORCE_DISPLAY,name)?NATIVE_FORCE_DISPLAY[name as ForceName]:undefined;
}

function pointIsFinite(point:NativePoint):boolean {
  return point.length===3&&point.every(Number.isFinite);
}

function sideForces(side:NativeSide,sourceIdentity:string,worldFrame:boolean):readonly NativeForceOverlayEntry[] {
  const names=new Set(side.quantities.filter(q=>q.unit==='N'||q.unit==='N*m'||styleFor(q.name)).map(q=>q.name));
  for(const force of side.spatial?.forces??[])names.add(force.name);
  return Array.from(names,name=>{
    const quantities=side.quantities.filter(q=>q.name===name);
    const quantity=quantities[0]??null;
    const style=styleFor(name);
    const entry={name,sourceIdentity,recordIdentity:sourceIdentity+'/'+side.id+'/'+name,category:style?.category??'other',quantity} as const;
    const unavailable=(reason:string,reference?:Reference):NativeForceOverlayEntry=>
      ({...entry,kind:'unavailable',reason,...(reference?{reference}:{})});
    if(quantities.length>1)return unavailable('同侧同名原生量重复，空间绑定有歧义。');
    if(!quantity)return unavailable('缺少同侧同名原生量及单位。');
    if(quantity.unit==='N*m')return unavailable(quantity.unavailableReason||'原生扭矩 N·m 无普通力箭头。');
    if(quantity.unit!=='N')return unavailable('原生量的单位不是 N。');
    if(quantity.unavailableReason || quantity.value===null)return unavailable(quantity.unavailableReason||'原生量不可用。');
    if(!Number.isFinite(quantity.value))return unavailable('原生标量为非有限值。');
    if(quantity.pointUnavailableReason || !quantity.point || quantity.point==='not applicable')
      return unavailable(quantity.pointUnavailableReason||'缺少原生语义参考点。');

    if(style&&quantity.point!=='lumped CG')return unavailable('原生作用点语义未获准，需使用集总 CG 参考点。');
    if((style?.category==='gravity'&&quantity.frame!=='world Z')||
      (style?.category==='aero'&&!aeroScalarFrames.has(quantity.frame)))
      return unavailable('原生标量坐标未获准。');

    const projection=name==='gravityAlongRoadForceN';
    if(!worldFrame)return unavailable('原生样本坐标约定未获准。');
    const spatial=side.spatial?.forces.filter(force=>force.name===name)??[];
    if(spatial.length>1)return unavailable('同侧同名原生空间记录重复，空间绑定有歧义。');
    const reference=spatial[0];
    if(!reference)return unavailable('缺少同帧原生数值作用点和世界矢量。');
    if(!pointIsFinite(reference.pointM)||!pointIsFinite(reference.vectorN))
      return unavailable('原生空间记录含非法坐标或矢量。');
    const magnitude=Math.hypot(...reference.vectorN);
    if(!Number.isFinite(magnitude))return unavailable('原生力矢量模长为非有限值。');
    if(projection)return unavailable('沿路重力是同一重力的投影，仅保留原生读数和参考点。',reference);
    if(!style)return unavailable('该空间量未获准绘制力箭头。');
    if(magnitude===0)return unavailable('原生世界力矢量为零。',reference);
    if(style.category==='gravity'){
      const [x,y,z]=reference.vectorN;
      // The native publisher serializes the same gravity scalar as the world Z component.
      if(x!==0||y!==0||z!==quantity.value)return unavailable('原生世界 Z 重力矢量与标量不一致。');
    }
    if(magnitude*style.scaleMPerN===0)return unavailable('原生力矢量长度低于显示数值范围。',reference);
    return {...entry,kind:'available',frame:'world',pointM:reference.pointM,vectorN:reference.vectorN,
      displayOffsetM:nativeDisplayOffsetM(side.id),scaleMPerN:style.scaleMPerN};
  });
}

/** Project only the exact selected object in a verified native run, with sides keyed by native ID. */
export function nativeForceOverlay(run:NativeRun,sample:NativeSample):NativeForceOverlay {
  const result:Record<NativeSide['id'],readonly NativeForceOverlayEntry[]>={A:[],B:[]};
  if(!run.samples.includes(sample))return result;
  const sourceIdentity=nativeForceFrameIdentity(run,sample);
  const worldFrame=nativeWorldFrames.has(sample.coordinates);
  for(const side of sample.sides)result[side.id]=sideForces(side,sourceIdentity,worldFrame);
  return result;
}
