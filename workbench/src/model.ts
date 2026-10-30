/** SI; right-handed body X forward, Y left, Z up. All inputs assumed. */
export const MODEL = 'generic-awd-1.0.0';
export const SOLVER = 'rk4-fixed-1.0.0';
export type Wing = { enabled: boolean; area: number; span: number; angleDeg: number };
export type Vehicle = {
  mass: number; wheelInertia: number; wheelRadius: number; torque: number;
  power: number; ratio: number; efficiency: number; friction: number;
  rolling: number; cd: number; frontalArea: number; rear: Wing; side: Wing;
};
export type Config = {
  duration: number; dt: number; sampleDt: number; initialSpeed: number;
  density: number; headwind: number; grade: number; A: Vehicle; B: Vehicle;
};
export type State = { x: number; v: number; driveEnergy: number; dragEnergy: number; rollingEnergy: number; gradeEnergy: number };
export type Sample = State & {
  t: number; acceleration: number; driveForce: number; contactForce: number;
  drag: number; downforce: number; rollingForce: number; gradeForce: number;
  normalForce: number; gripLimit: number; wheelPower: number; sourcePower: number;
  energyResidual: number; holdForce: number; airSpeed: number;
};
export type PairSample = { A: Sample; B: Sample };
export const BODY = { length: 4.5, width: 1.8, height: 1.35, rearX: -1.65, rearZ: 1.48, sideX: 0.35, sideZ: 0.52 } as const;
export const G = 9.80665;
export const WING = { oswald: 0.82, profileCd: 0.018, arealMass: 5, supportMass: 1.5 } as const;
const base: Vehicle = { mass: 1450, wheelInertia: 6, wheelRadius: .33, torque: 320, power: 180000, ratio: 9, efficiency: .92, friction: .65, rolling: .012, cd: .29, frontalArea: 2.15, rear: { enabled: false, area: .42, span: 1.6, angleDeg: 8 }, side: { enabled: false, area: .1, span: .45, angleDeg: 6 } };
export function defaultConfig(): Config {
  const c: Config = { duration: 30, dt: .01, sampleDt: .05, initialSpeed: 0, density: 1.225, headwind: 0, grade: 0, A: structuredClone(base), B: structuredClone(base) };
  c.B.rear.enabled = true; c.B.side.enabled = true; return c;
}
function exactKeys(o: unknown, keys: string[], path: string): asserts o is Record<string, unknown> {
  if (!o || typeof o !== 'object' || Array.isArray(o) || Object.keys(o).sort().join('|') !== [...keys].sort().join('|')) throw new Error(`${path}: 字段缺失或未知字段`);
}
function range(v: unknown, lo: number, hi: number, path: string): void {
  if (typeof v !== 'number' || !Number.isFinite(v) || v < lo || v > hi) throw new Error(`${path}: 必须为有限数值，范围 ${lo}…${hi}`);
}
export function validateConfig(input: unknown): asserts input is Config {
  exactKeys(input, ['duration','dt','sampleDt','initialSpeed','density','headwind','grade','A','B'], 'config');
  for (const [key, lo, hi] of [['duration',1,120],['dt',.001,.02],['sampleDt',.02,.2],['initialSpeed',0,50],['density',.8,1.5],['headwind',0,30],['grade',-.15,.15]] as const) range(input[key],lo,hi,key);
  const c = input as unknown as Config;
  if (Math.abs(c.sampleDt/c.dt-Math.round(c.sampleDt/c.dt))>1e-9 || Math.abs(c.duration/c.sampleDt-Math.round(c.duration/c.sampleDt))>1e-9) throw new Error('时间间隔必须是整数倍：sampleDt/dt 与 duration/sampleDt');
  for (const id of ['A','B'] as const) {
    const v = c[id];
    exactKeys(v,['mass','wheelInertia','wheelRadius','torque','power','ratio','efficiency','friction','rolling','cd','frontalArea','rear','side'],id);
    for(const [key,lo,hi] of [['mass',600,3000],['wheelInertia',0,30],['wheelRadius',.2,.5],['torque',0,1000],['power',0,500000],['ratio',2,15],['efficiency',.5,1],['friction',.2,1.4],['rolling',0,.04],['cd',0,.8],['frontalArea',1,4]] as const) range(v[key],lo,hi,`${id}.${key}`);
    for(const name of ['rear','side'] as const) {
      const w=v[name]; exactKeys(w,['enabled','area','span','angleDeg'],`${id}.${name}`);
      if(typeof w.enabled!=='boolean') throw new Error(`${id}.${name}.enabled: 需要布尔值`);
      range(w.area,.02,name==='rear'?1:.3,`${id}.${name}.area`);
      range(w.span,name==='rear'?.5:.2,name==='rear'?2:1,`${id}.${name}.span`);
      range(w.angleDeg,0,12,`${id}.${name}.angleDeg`);
      if(w.span*w.span/w.area < 1 || w.span*w.span/w.area > 16) throw new Error(`${id}.${name}: 展弦比必须在1…16教学范围内`);
    }
  }
}
export function wingCoefficients(w: Wing): { cl: number; cd: number; aspect: number } {
  const aspect=w.span*w.span/w.area;
  const cl=2*Math.PI*(w.angleDeg*Math.PI/180)/(1+2/(WING.oswald*aspect));
  return {cl,cd:WING.profileCd+cl*cl/(Math.PI*WING.oswald*aspect),aspect};
}
export function vehicleMass(v: Vehicle): number {
  return v.mass+(v.rear.enabled?v.rear.area*WING.arealMass+WING.supportMass:0)+(v.side.enabled?2*(v.side.area*WING.arealMass+WING.supportMass):0);
}
export function initialState(c: Config): State { return {x:0,v:c.initialSpeed,driveEnergy:0,dragEnergy:0,rollingEnergy:0,gradeEnergy:0}; }
export function aeroForces(c:Config,p:Vehicle,speed:number):{drag:number;downforce:number;airSpeed:number;cdA:number} {
  const airSpeed=speed+c.headwind,q=.5*c.density*airSpeed*airSpeed;
  let cdA=p.cd*p.frontalArea,clA=0;
  for(const [w,count] of [[p.rear,1],[p.side,2]] as const) if(w.enabled) {const f=wingCoefficients(w);cdA+=count*w.area*f.cd;clA+=count*w.area*f.cl;}
  return {drag:q*cdA,downforce:q*clA,airSpeed,cdA};
}
export function evaluate(c: Config, p: Vehicle, s: State, t: number): Sample {
  const mass=vehicleMass(p), j=p.wheelInertia/(p.wheelRadius*p.wheelRadius), effective=mass+j;
  const speed=Math.max(0,s.v), {airSpeed,drag,downforce}=aeroForces(c,p,speed);
  const theta=Math.atan(c.grade), normalForce=mass*G*Math.cos(theta)+downforce;
  const rollingForce=p.rolling*normalForce, gradeForce=mass*G*Math.sin(theta), resistance=drag+rollingForce+gradeForce;
  const torqueForce=p.torque*p.ratio*p.efficiency/p.wheelRadius;
  const command=p.power===0?0:Math.min(torqueForce,speed>1e-10?p.power*p.efficiency/speed:torqueForce);
  const gripLimit=p.friction*normalForce;
  let driveForce=command, acceleration=(command-resistance)/effective, holdForce=0;
  let contactForce=command-j*acceleration;
  if(contactForce>gripLimit) { acceleration=(gripLimit-resistance)/mass; driveForce=gripLimit+j*acceleration; contactForce=gripLimit; }
  if(driveForce < -1e-8 || contactForce < -gripLimit-1e-8) throw new Error('超出无滑移牵引模型范围（所需驱动力/负向抓地不可实现）');
  if(speed<=1e-10 && acceleration<0) { holdForce=resistance-driveForce; acceleration=0; contactForce=resistance; if(contactForce>gripLimit+1e-8) throw new Error('驻车所需接地力超出抓地范围'); }
  const wheelPower=driveForce*speed;
  return {...s,v:speed,t,acceleration,driveForce,contactForce,drag,downforce,rollingForce,gradeForce,normalForce,gripLimit,wheelPower,sourcePower:wheelPower/p.efficiency,energyResidual:s.driveEnergy-s.dragEnergy-s.rollingEnergy-s.gradeEnergy-.5*effective*(speed*speed-c.initialSpeed*c.initialSpeed),holdForce,airSpeed};
}
const stateKeys: (keyof State)[]=['x','v','driveEnergy','dragEnergy','rollingEnergy','gradeEnergy'];
function derivative(c:Config,p:Vehicle,s:State):State {
  const f=evaluate(c,p,s,0);
  return {x:f.v,v:f.acceleration,driveEnergy:f.wheelPower,dragEnergy:f.drag*f.v,rollingEnergy:f.rollingForce*f.v,gradeEnergy:f.gradeForce*f.v};
}
function offset(s:State,d:State,h:number):State { const out={...s}; for(const k of stateKeys) out[k]+=d[k]*h; return out; }
export function step(c:Config,p:Vehicle,s:State):State {
  const h=c.dt, a=derivative(c,p,s), b=derivative(c,p,offset(s,a,h/2)), d=derivative(c,p,offset(s,b,h/2)), e=derivative(c,p,offset(s,d,h));
  const out={...s}; for(const k of stateKeys) out[k]+=h*(a[k]+2*b[k]+2*d[k]+e[k])/6;
  if(out.v < -1e-8) throw new Error('车辆在子步内停止：当前不支持倒车/停车事件，请降低坡度或提高动力');
  for(const value of Object.values(out)) if(!Number.isFinite(value)) throw new Error('求解产生非有限值');
  if(out.v>100) throw new Error('车速超过100m/s教学模型域');
  return out;
}
export function simulate(c:Config):PairSample[] {
  validateConfig(c); let a=initialState(c),b=initialState(c); const out:PairSample[]=[];
  const n=Math.round(c.duration/c.sampleDt), sub=Math.round(c.sampleDt/c.dt);
  for(let i=0;i<=n;i++) { out.push({A:evaluate(c,c.A,a,i*c.sampleDt),B:evaluate(c,c.B,b,i*c.sampleDt)}); if(i<n) for(let k=0;k<sub;k++) {a=step(c,c.A,a);b=step(c,c.B,b);} }
  return out;
}
