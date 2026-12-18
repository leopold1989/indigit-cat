# PHYS-CORE-1218-P7 receipt

scientific_validation: unvalidated
study_identity: not an RD72 study
whole_vehicle_acceptance: no
identity_ready: True
product_tree_single: True
digest_gaps: 0

Execution status is whether this recheck finished. Physical judgment is per row in `evidence.tsv`. A reproduced counterexample is an execution success and a physical failure of that use.

## Recompute counts

| predecessor | counterexample reruns | normal-control reruns | extra domain controls |
|---|---:|---:|---:|
| P1 | 1 | 1 | 1 |
| P2 | 1 | 3 | 0 |
| P3 | 1 | 1 | 1 |
| P4 | 2 | 1 | 0 |
| P5 | 1 | 1 | 0 |
| P6 | 2 | 1 | 0 |

## Per-item judgments

- `p1_rk4_root` independent_analytic: AGREE. expected -2.7852935634052818e+00, actual -2.7852935634052818e+00, abs 0.0000000000000000e+00. largest negative root of R(z)=1 for classical RK4; predecessor receipt is the comparison, not a library call
- `p1_low_speed_step` independent_analytic: AGREE. expected 1.8277333333333336e-03, actual 1.8277333333333334e-03, abs -2.1684043449710089e-19. symmetric scalar RK4 factor versus an independent 2DOF RK4
- `p1_low_speed_step` implementation_rerun: REPRODUCED. expected 1.8277333333333334e-03, actual 1.8277333333333334e-03, abs 0.0000000000000000e+00. lateral::advance versus independent RK4; the library is not the reference
- `p1_low_speed_step` independent_analytic: REPRODUCED. expected 4.0762203978366214e-05, actual 1.8277333333333334e-03, abs 1.7869711293549671e-03. continuous decay versus one RK4 step with |R|>1
- `p1_moderate_speed_step` independent_analytic: AGREE. expected 7.2617557333333330e-04, actual 7.2617557333333330e-04, abs 0.0000000000000000e+00. symmetric scalar RK4 factor versus an independent 2DOF RK4
- `p1_moderate_speed_step` implementation_rerun: REPRODUCED. expected 7.2617557333333330e-04, actual 7.2617557333333330e-04, abs 0.0000000000000000e+00. lateral::advance versus independent RK4; the library is not the reference
- `p1_moderate_speed_step` independent_analytic: REPRODUCED. expected 7.2614903707369095e-04, actual 7.2617557333333330e-04, abs 2.6536259642353371e-08. same vehicle and step at 5 m/s, |R|<1, state decays
- `p1_below_floor` implementation_rerun: REPRODUCED. expected 1.0000000000000000e+00, actual 1.0000000000000000e+00, abs 0.0000000000000000e+00. speed just below 0.5 m/s is already rejected; this is a domain control, not the amplification case
- `p2_ice_coast` implementation_rerun: REPRODUCED. expected 3.0894581744515364e+00, actual 3.0894581744515364e+00, abs 0.0000000000000000e+00. coasting Dry and Ice publish the same ay; expected equality is the other road's rerun, not an ice measurement
- `p2_dry_coast` independent_analytic: NEAR_STEADY. expected 3.0886558627264051e+00, actual 3.0894581744515364e+00, abs 8.0231172513123283e-04. constant-speed bicycle steady ay at the initial speed; K=2.9629629629629650e-03. Transient residual is not a failed recompute
- `p2_dry_coast` independent_analytic: AGREE. expected 6.2962544041701862e-01, actual 6.2962544041701862e-01, abs 0.0000000000000000e+00. mu = friction * road factor * cold grip envelope; temperature held at the 293.15 K factory start
- `p2_dry_coast` independent_analytic: REPRODUCED. expected 9.8792261204248880e+03, actual 4.9431330791224582e+03, abs -4.9360930413024298e+03. inside isotropic mu*weight; screen is not a tire measurement
- `p2_ice_coast` independent_analytic: AGREE. expected 7.5555052850042229e-02, actual 7.5555052850042229e-02, abs 0.0000000000000000e+00. mu = friction * road factor * cold grip envelope; temperature held at the 293.15 K factory start
- `p2_ice_coast` independent_analytic: REPRODUCED. expected 1.1855071344509865e+03, actual 4.9431330791224582e+03, abs 3.7576259446714716e+03. outside isotropic mu*weight; screen is not a tire measurement
- `p2_zero_steer` implementation_rerun: REPRODUCED. expected 0.0000000000000000e+00, actual 0.0000000000000000e+00, abs 0.0000000000000000e+00. zero steer on the same coast setup stays at ay=0
- `p2_combined_slip` independent_analytic: AGREE. expected 1.9992003198720514e+01, actual 1.9992003198720511e+01, abs -3.5527136788005009e-15. closed form Fz*slip/sqrt((1+k^2)(1+a^2)) for the DES032-Z reduction; this entry is not the extended ice tire
- `p3_prescribed` independent_analytic: AGREE. expected -2.4000000000000000e+02, actual -2.4000000000000000e+02, abs 0.0000000000000000e+00. coefficient wrench, source-to-body rotation, and Q-to-CG moment transfer; worst absolute component error 0.000e+00; scientificValidated stays false
- `p3_scale_split` independent_analytic: REPRODUCED. expected -2.4000000000000000e+02, actual -9.6000000000000000e+02, abs -7.2000000000000000e+02. relative flow 2.0000000000000000e+01 m/s would give -2.4000000000000000e+02 N; scale speed gives -9.6000000000000000e+02 N. Actual follows the scale speed
- `p3_nan_density` implementation_rerun: REPRODUCED. expected 1.0000000000000000e+00, actual 1.0000000000000000e+00, abs 0.0000000000000000e+00. non-finite density is rejected; the scale-speed split above is not rejected
- `p4_extended_identity` independent_analytic: REPRODUCED. expected 7.8453199999999997e+03, actual 7.8453199999999997e+03, abs 0.0000000000000000e+00. extended front load matches W/2; lateral a,b imply 8.7170222222222201e+03 N. Stored lateral mass stays 1500.0 after a step. Wheelbase gap 1.4999999999999991e-01 m
- `p4_component_consistent` independent_analytic: REPRODUCED. expected 2.7000000000000002e+00, actual 2.7000000000000002e+00, abs 0.0000000000000000e+00. ComponentVehicle derives L=a+b and f=b/L. This fixture is not the extended demo
- `p4_component_reject` implementation_rerun: REPRODUCED. expected 1.0000000000000000e+00, actual 1.0000000000000000e+00, abs 0.0000000000000000e+00. asserting wheelbase 2.85 m on a=1.2, b=1.5 is rejected at assertions.wheelbaseM
- `p5_accel` independent_analytic: REPRODUCED. expected 2.4175521913761600e-02, actual 2.4175521913761600e-02, abs 0.0000000000000000e+00. accelerating public steps: world X matches the endpoint rectangle and not the arc length; world-arc=2.4175521913761600e-02 m, world-rectangle=0.0000000000000000e+00 m, arc-trapezoid=-1.4035684625213207e-05 m
- `p5_accel` implementation_rerun: AGREE. expected 0.0000000000000000e+00, actual 0.0000000000000000e+00, abs 0.0000000000000000e+00. worldXPositionM and motion.worldXPositionM
- `p5_uniform` independent_analytic: REPRODUCED. expected 0.0000000000000000e+00, actual -6.6791017161449417e-13, abs -6.6791017161449417e-13. zero-resistance coast: world increment and arc increment agree at roundoff; world-arc=-6.6791017161449417e-13 m, world-rectangle=0.0000000000000000e+00 m, arc-trapezoid=6.6791017161449417e-13 m
- `p5_uniform` implementation_rerun: AGREE. expected 0.0000000000000000e+00, actual 0.0000000000000000e+00, abs 0.0000000000000000e+00. worldXPositionM and motion.worldXPositionM
- `p6_coast` independent_analytic: REPRODUCED. expected 0.0000000000000000e+00, actual 0.0000000000000000e+00, abs 0.0000000000000000e+00. no drive, drag, or rolling: source, contact, and residual stay at roundoff. This is subsystem closure
- `p6_drive` independent_analytic: REPRODUCED. expected 3.1499999999999996e+04, actual 3.1499999999999996e+04, abs 0.0000000000000000e+00. published source matches sum(T*omega)=3.1499999999999996e+04 W; (T/R)*v=3.0374641496392233e+04 W; Fx*v=2.8038160131151562e+04 W. Spread 3.461840e+03 W. Do not add them
- `p6_turn` independent_analytic: REPRODUCED. expected 1.1520000000000000e+05, actual 1.1520000000000000e+05, abs 0.0000000000000000e+00. recorded K matches 1/2 m v^2. Lateral KE 4.053036e+00 J at runtime mass and 3.799722e+00 J at the stored lateral mass; yaw KE 1.112325e+01 J. Neither is inside recorded K. Residual 0.000000e+00 J
- `p1_low_speed_step` receipt_agreement: AGREE. expected 1.8277333333333334e-03, actual 1.8277333333333334e-03, abs 0.0000000000000000e+00. P1 one-step receipt; predecessor number, not an independent truth
- `p3_prescribed` receipt_agreement: AGREE. expected -2.4000000000000000e+02, actual -2.4000000000000000e+02, abs 0.0000000000000000e+00. P3 prescribed Fx; predecessor number, not an independent truth
- `p3_scale_split` receipt_agreement: AGREE. expected -9.6000000000000000e+02, actual -9.6000000000000000e+02, abs 0.0000000000000000e+00. P3 scale-speed Fx; predecessor number, not an independent truth
- `p4_extended_identity` receipt_agreement: AGREE. expected 7.8453199999999997e+03, actual 7.8453199999999997e+03, abs 0.0000000000000000e+00. P4 initial front load; predecessor number, not an independent truth
- `p5_accel` receipt_agreement: AGREE. expected 2.4175521913761600e-02, actual 2.4175521913761600e-02, abs 0.0000000000000000e+00. P5 10 ms world-arc gap; predecessor number, not an independent truth
- `p2_dry_coast` receipt_agreement: AGREE. expected 3.0894581744515364e+00, actual 3.0894581744515364e+00, abs 0.0000000000000000e+00. P2 2 s coast ay; predecessor number, not an independent truth
- `p6_drive` receipt_agreement: AGREE. expected 3.1499999999999996e+04, actual 3.1499999999999996e+04, abs 0.0000000000000000e+00. P6 drive source power; predecessor number, not an independent truth

## Open questions

- No second platform, compiler, or floating-point format was executed. Cross-platform identity is unknown.
- No measured ice tire, cornering stiffness, load sensitivity, or grid package was supplied. scientific_validation stays unvalidated.
- P5 grade projection and the turning pose were not rerun. The straight-line pair is the representative check.
- P6's public-step trapezoid integral was not recomputed. The endpoint power split and the published residual were.
- P3's non-finite coefficient publication, duplicate-source admission, and planar clamp were not rerun. The scale-speed split and the NaN-density rejection were.
- Dynamic fuel, seven-degree suspension, Wet, and Snow were not run. There is no demo dynamic-fuel default.
- Extended stores two geometries. This recheck does not choose which pair is the vehicle.
- Runtime lateral mass is 1600 kg while the stored lateral mass remains 1500 kg. Lateral kinetic energy therefore has two possible masses.
- This recheck is not a whole-vehicle scientific acceptance and not an RD72 study.
