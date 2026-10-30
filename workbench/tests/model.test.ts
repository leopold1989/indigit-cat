import test from 'node:test';
import assert from 'node:assert/strict';
import {defaultConfig,evaluate,initialState,simulate,step,validateConfig,vehicleMass,wingCoefficients,G} from '../src/model.ts';
import type {Config} from '../src/model.ts';
function fixture():Config{const c=defaultConfig();c.duration=5;c.A.rear.enabled=false;c.A.side.enabled=false;c.A.rolling=0;c.A.cd=0;c.A.friction=1.4;c.A.power=500000;c.A.torque=50;c.B=structuredClone(c.A);return c;}
function close(a:number,b:number,rel=1e-10){assert.ok(Math.abs(a-b)<=rel*Math.max(1,Math.abs(b)),`${a} != ${b}`);}
test('constant wheel force closed form includes wheel inertia',()=>{
  const c=fixture(),p=c.A,M=p.mass+p.wheelInertia/p.wheelRadius**2,F=p.torque*p.ratio*p.efficiency/p.wheelRadius;
  const last=simulate(c).at(-1)!.A;close(last.v,F*c.duration/M);close(last.x,F*c.duration**2/(2*M));close(last.driveEnergy,.5*M*last.v**2);close(last.energyResidual,0,1e-7);
});
test('zero drive coasts with analytic quadratic drag',()=>{
  const c=fixture();c.initialSpeed=30;c.A.torque=0;c.A.power=0;c.A.cd=.4;c.B=structuredClone(c.A);
  const M=c.A.mass+c.A.wheelInertia/c.A.wheelRadius**2,k=.5*c.density*c.A.cd*c.A.frontalArea;
  const last=simulate(c).at(-1)!.A;close(last.v,c.initialSpeed/(1+k*c.initialSpeed*c.duration/M),2e-10);close(last.x,M/k*Math.log(1+k*c.initialSpeed*c.duration/M),2e-10);
});
test('constant force plus quadratic drag has tanh solution',()=>{
  const c=fixture();c.A.cd=.4;c.B=structuredClone(c.A);const p=c.A,M=p.mass+p.wheelInertia/p.wheelRadius**2,F=p.torque*p.ratio*p.efficiency/p.wheelRadius,k=.5*c.density*p.cd*p.frontalArea;
  const last=simulate(c).at(-1)!.A;close(last.v,Math.sqrt(F/k)*Math.tanh(Math.sqrt(F*k)*c.duration/M),1e-10);close(last.x,M/k*Math.log(Math.cosh(Math.sqrt(F*k)*c.duration/M)),1e-10);
});
test('constant wheel power closed form and transmitted mechanical power limit',()=>{
  const c=fixture();c.initialSpeed=25;c.A.torque=1000;c.A.power=40000;c.B=structuredClone(c.A);const p=c.A,M=p.mass+p.wheelInertia/p.wheelRadius**2,P=p.power*p.efficiency;
  const last=simulate(c).at(-1)!.A,v=Math.sqrt(c.initialSpeed**2+2*P*c.duration/M);close(last.v,v);close(last.x,M*(v**3-c.initialSpeed**3)/(3*P));close(last.sourcePower,p.power);
});
test('RK4 step refinement converges on analytic drag case',()=>{
  const c=fixture();c.duration=10;c.initialSpeed=50;c.A.mass=600;c.A.cd=.8;c.A.frontalArea=4;c.A.torque=0;c.A.power=0;c.B=structuredClone(c.A);c.sampleDt=.2;
  const M=c.A.mass+c.A.wheelInertia/c.A.wheelRadius**2,k=.5*c.density*c.A.cd*c.A.frontalArea,target=c.initialSpeed/(1+k*c.initialSpeed*c.duration/M);
  c.dt=.02;const coarse=Math.abs(simulate(c).at(-1)!.A.v-target);c.dt=.01;const fine=Math.abs(simulate(c).at(-1)!.A.v-target);assert.ok(fine<coarse/4,`coarse=${coarse}, fine=${fine}`);
});
test('traction limit applies to contact force, not generalized wheel drive',()=>{
  const c=fixture();c.A.torque=1000;c.A.friction=.3;c.A.wheelInertia=25;c.A.rolling=.02;c.A.cd=.4;c.initialSpeed=12;const f=evaluate(c,c.A,initialState(c),0),m=vehicleMass(c.A),j=c.A.wheelInertia/c.A.wheelRadius**2;
  close(f.contactForce,f.gripLimit);assert.ok(f.driveForce>f.contactForce);close((m+j)*f.acceleration,f.driveForce-f.drag-f.rollingForce-f.gradeForce);close(m*f.acceleration,f.contactForce-f.drag-f.rollingForce-f.gradeForce);assert.ok(f.sourcePower<=c.A.power+1e-8);
});
test('all default samples obey SI force, power, energy and actual contact bound',()=>{
  const c=defaultConfig(),all=simulate(c);assert.equal(all.length,601);
  for(const pair of all)for(const id of ['A','B'] as const){const s=pair[id],m=vehicleMass(c[id]),j=c[id].wheelInertia/c[id].wheelRadius**2;assert.ok(Math.abs(s.contactForce)<=s.gripLimit+1e-8);assert.ok(s.sourcePower<=c[id].power+1e-7);close((m+j)*s.acceleration,s.driveForce-s.drag-s.rollingForce-s.gradeForce+s.holdForce,1e-8);assert.ok(Math.abs(s.energyResidual)<.02);}
});
test('identical A/B parameters remain identical with no visual or numerical offset',()=>{const c=defaultConfig();c.B=structuredClone(c.A);for(const p of simulate(c))assert.deepEqual(p.A,p.B);});
test('wings alter coefficients, mass, drag, downforce and actual trajectory',()=>{
  const c=defaultConfig();const end=simulate(c).at(-1)!;assert.ok(end.B.drag>end.A.drag);assert.ok(end.B.downforce>0);assert.ok(vehicleMass(c.B)>vehicleMass(c.A));assert.ok(end.B.v<end.A.v);assert.ok(Math.abs(end.B.v-end.A.v)>.1);
  const f=wingCoefficients(c.B.rear);const high={...c.B.rear,angleDeg:12};assert.ok(wingCoefficients(high).cl>f.cl);assert.ok(wingCoefficients(high).cd>f.cd);
});
test('downforce can improve ideal traction while increasing aero resistance',()=>{
  const c=defaultConfig();c.initialSpeed=25;c.A.friction=.3;c.A.torque=1000;c.A.power=500000;c.B=structuredClone(c.A);c.B.rear.enabled=true;c.B.rear.angleDeg=12;
  const a=evaluate(c,c.A,initialState(c),0),b=evaluate(c,c.B,initialState(c),0);assert.ok(b.downforce>a.downforce);assert.ok(b.drag>a.drag);assert.ok(b.acceleration>a.acceleration);
});
test('density, headwind, uphill grade and wheel inertia have expected effects',()=>{
  const c=fixture();c.initialSpeed=15;c.A.cd=.3;const base=evaluate(c,c.A,initialState(c),0);
  const dense=structuredClone(c);dense.density=1.5;assert.ok(evaluate(dense,dense.A,initialState(dense),0).drag>base.drag);
  const wind=structuredClone(c);wind.headwind=10;assert.ok(evaluate(wind,wind.A,initialState(wind),0).acceleration<base.acceleration);
  const hill=structuredClone(c);hill.grade=.1;assert.ok(evaluate(hill,hill.A,initialState(hill),0).acceleration<base.acceleration);
  const heavy=structuredClone(c);heavy.A.wheelInertia=30;assert.ok(evaluate(heavy,heavy.A,initialState(heavy),0).acceleration<base.acceleration);
  close(evaluate(hill,hill.A,initialState(hill),0).gradeForce,vehicleMass(hill.A)*G*Math.sin(Math.atan(.1)));
});
test('zero drive at rest uses named holding constraint without power or motion',()=>{const c=fixture();c.A.torque=0;c.A.power=0;c.grade=.1;c.B=structuredClone(c.A);const last=simulate(c).at(-1)!.A;assert.equal(last.v,0);assert.equal(last.x,0);assert.equal(last.sourcePower,0);assert.ok(last.holdForce>0);});
test('boundary input failures are explicit; unsupported fields never default',()=>{
  const mutations=[(c:any)=>c.A.mass=NaN,(c:any)=>delete c.A.power,(c:any)=>c.headwind=-1,(c:any)=>c.B.rear.angleDeg=13,(c:any)=>c.A.efficiency=0,(c:any)=>c.sampleDt=.053,(c:any)=>c.unknown=1,(c:any)=>c.A.side.span=.2,(c:any)=>c.duration=121];
  for(const mutate of mutations){const c=defaultConfig();mutate(c);assert.throws(()=>validateConfig(c));}
});
test('out-of-domain non-rolling grip and stopping cannot silently clamp',()=>{
  const c=fixture();c.initialSpeed=.01;c.grade=.15;c.A.torque=0;c.A.power=0;c.B=structuredClone(c.A);assert.throws(()=>simulate(c),/停止/);
  const extreme=fixture();extreme.initialSpeed=100;extreme.headwind=30;extreme.A.cd=.8;extreme.A.frontalArea=4;extreme.A.wheelInertia=30;extreme.A.wheelRadius=.2;extreme.A.friction=.2;extreme.A.torque=0;extreme.A.power=0;assert.throws(()=>evaluate(extreme,extreme.A,initialState(extreme),0),/模型范围/);
});
