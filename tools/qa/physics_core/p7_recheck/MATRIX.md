# Matrix by entry and question

Rows are questions, not votes. An entry can be numerically faithful to its own formula and still be the wrong tool for a use. Expected values are the independent formulas in `analytic_check.py` unless a row says the expected value is the other road's rerun. Actual values are this recheck's call of the unmodified library. Evidence is `results/evidence.tsv` and `results/observations.tsv`. Predecessor commits are listed in `README.md`.

All inputs below are assumed. `scientific_validation` stays `unvalidated`.

## Unique geometry source

| | |
|---|---|
| Expected | One pair. Either `L` and front fraction, with `a=(1-f)L` and `b=fL`, or `a` and `b`, with `L=a+b` and `f=b/L`. |
| Actual | `assumedExtendedDemo` stores `L=2.85 m`, `f=0.5`, `a=1.2 m`, `b=1.5 m` together. Initial front load is `7845.32 N`, which is `W/2` for 1600 kg and `g=9.80665`, and is not `W*b/(a+b)=8717.022… N`. After one accepted step the stored lateral mass is still 1500 kg. `ComponentVehicle` given `a=1.2`, `b=1.5` derives `L=2.7 m` and `f=5/9`, and rejects an asserted wheelbase of 2.85 m as `InconsistentGeometry` at `assertions.wheelbaseM`. |
| Evidence | `p4_extended_identity`, `p4_component_consistent`, `p4_component_reject` |
| Affected use | Any answer that mixes extended axle loads with lateral yaw gain, understeer, or steady `ay`. The 2 s coast in P2 uses lateral `L=2.7 m` for `ay` and extended `L=2.85 m` for the axle normals. |
| Missing data | A measured wheelbase, front fraction or axle distances, mass, and yaw inertia for one vehicle. The component fixture's 1600 kg total is sprung 1400 plus four 50 kg unsprung masses, not a reading of the extended mass. |
| Usable range | Extended rest loads are usable as that model's own half-split, including the gravity-literal rounding. Lateral `a,b` are usable as that header's own geometry. They are not usable as two views of one chassis. |
| Suggested rejection | Reject a configuration in which `a+b` and `L`, or `b/L` and `f`, are both stored and disagree. Do not pick the pair by which entry has more passing tests. |

## Low-speed numerical domain

| | |
|---|---|
| Expected | For the symmetric assumed vehicle (`m=1500`, `a=b=1.4`, `Cf=Cr=120000`, `vx=0.5`), `vy` decays as `exp(-320 t)`. One classical RK4 step of 10 ms has `R(-3.2)=1.8277333333333334` and grows. At `vx=5` the same 10 ms step has `|R|<1` and decays. The negative-real point where `R(z)=1` is `z=-2.7852935634052818`. |
| Actual | `lateral::advance` matches an independent 2DOF RK4 to the printed digit. At 0.5 m/s, `vy` goes from `0.001` to `1.8277333333333334e-3` while the exponential is `4.0762203978366214e-5`. At 5 m/s, `vy` is `7.2617557333333330e-4` against an exponential `7.2614903707369095e-4`. Speed just below 0.5 m/s throws `minimumSpeedMps`. |
| Evidence | `p1_low_speed_step`, `p1_moderate_speed_step`, `p1_below_floor`, `p1_rk4_root` |
| Affected use | Any caller of `lateral::advance`, including the extended public step, when end speed is at the 0.5 m/s floor and the public step is near 10 ms. The API accepts that corner. The floor rejection does not remove it. |
| Missing data | None for this numerical fact. The stiffness is assumed. The yaw mode was not excited here (`r` stayed 0), so this rerun does not remeasure the predecessor's full-state step limit. |
| Usable range | For this excited `vy` mode, `h` needs `|h λ|` at or inside the root. At 0.5 m/s that is about 8.70 ms, so 10 ms is outside and 5 m/s with 10 ms is inside. Real positive eigenvalues are a different failure and were not rerun. |
| Suggested rejection | Do not archive a 10 ms step at 0.5 m/s as a laterally stable sample. Either reject that step or substep only the modes whose continuous real part is not positive. Do not clamp the state. |

## Combined friction

| | |
|---|---|
| Expected | Coasting at 20 m/s and `+0.03 rad`, the linear bicycle steady `ay` is `3.0886558627264051 m/s²` and does not read the road enum. Cold `μ = 0.9 * roadFactor * grip(293.15 K)` is `0.62962544041701862` on dry and `0.075555052850042229` on ice. Dry demand sits inside `μ W`; ice demand does not. A zero steer stays at `ay=0`. The DES032-Z reduction at `Fz=1000 N`, `κ=α=0.02` is `Fz κ / sqrt((1+κ²)(1+α²))`. |
| Actual | Dry and ice extended coasts finish at the same `ay=3.0894581744515364 m/s²`, the same speed 20 m/s, and the same axle loads. The 2 s residual to the steady formula is `8.023e-4 m/s²`. Dry demand is `3757.6 N` inside the isotropic budget; ice demand is that far outside. Zero steer gives `ay=0`. `tire::evaluate` matches the closed form within `4e-15 N`. The extended coast does not call that tire. |
| Evidence | `p2_dry_coast`, `p2_ice_coast`, `p2_zero_steer`, `p2_combined_slip` |
| Affected use | Anyone reading extended `ay` as an ice or dry grip result. The road enum changes `μx` and the brake scale. With zero brake and zero drag the lateral inputs never see it. |
| Missing data | A measured ice tire, a measured `Cf`/`Cr`, and a measured load sensitivity. Wet and snow were not run. |
| Usable range | The linear coast `ay` is a small-slip bicycle result at the current speed. The isotropic `μ W` screen is a separate budget check, not a combined-slip force. The Magic Formula sample is usable only inside that coefficient reduction at `dfz=0`. |
| Suggested rejection | Do not publish extended `ay` as an ice-surface force. Do not scale `Cf` by the road factor after the lateral step and call that a coupling. Keep the linear model until one wheel wrench replaces it. |

## Motion integration

| | |
|---|---|
| Expected | On flat road, arc length is the integral of longitudinal speed. An endpoint rectangle `Σ v_end Δt` runs ahead of a trapezoid while accelerating and matches it when speed is constant. |
| Actual | Throttle 0.65, 10 ms, 2 s, initial 10 m/s: world X minus arc length is `0.0241755219137616 m`. World X minus the endpoint rectangle is `0`. Arc length minus the public-endpoint trapezoid is `-1.4035684625213207e-5 m`. The energy residual is `-2.278e-8 J`. With throttle, drag, rolling, and accessory removed, speed stays 10 m/s and world minus arc is `-6.679e-13 m`. `worldXPositionM` and `motion.worldXPositionM` match. |
| Evidence | `p5_accel`, `p5_uniform`, `results/steps_p5_accel.tsv`, `results/steps_p5_uniform.tsv` |
| Affected use | Any consumer that reads `position_x_m` as world X, and any replay tolerance of `1e-6` relative applied to the world column. The 24.176 mm gap is about 963 times that tolerance on a 25 m coordinate. |
| Missing data | The public trace has no internal microstep speeds. The `1.4e-5 m` arc-versus-trapezoid remainder is not split here into DP5 truncation and rounding. Grade projection and the turning pose were not rerun. |
| Usable range | Constant-speed flat motion: the two straight increments agree at roundoff. Accelerating flat motion: arc length is the DP5 path coordinate; world X is the endpoint rectangle. Neither number is disproved by the energy residual. |
| Suggested rejection | Do not treat energy closure as a position check. Do not rename the arc-length column to world X. A later quadrature change has to leave the grade branch, which this recheck did not remeasure, on its geometric update. |

## Reference-point transfer

| | |
|---|---|
| Expected | One coefficient wrench: `q=ρ U²/2`, `F=q A C`, `M_Q=q A L CM`, rotate source to body, then `M_G = M_Q + (p-G)×F` once. Body power is `F·v_Q + M_Q·ω`. |
| Actual | The prescribed 20 m/s fixture matches that wrench. `Fx=-240 N`. Moment transfer to the sprung CG and the total CG matches. `scientificValidated` is false, `gridQualified` is false, and the moment is still referenced to Q. Repeating the transfer was not rerun. |
| Evidence | `p3_prescribed` |
| Affected use | Any consumer that adds `r×F` again on top of a moment already moved to the CG, or that reads `scientificValidated` as the source identity. |
| Missing data | A real grid. This sample is `fixture_only`. |
| Usable range | The transfer identity holds for this rigid sample. It does not say which source was admitted when a direct force is also present; that case was not rerun. |
| Suggested rejection | Apply the moment shift once. A second application is a different account. |

## Load evidence

| | |
|---|---|
| Expected | Coefficient force uses one speed, the relative flow `U=|v_Q-w_Q|`. A non-finite density is not a load. Extended static axle load uses one front fraction. |
| Actual | Relative flow is 20 m/s. Setting only the scale speed to 40 m/s is admitted and publishes `Fx=-960 N`, four times the flow-based force. NaN density is rejected with `MissingWrench`. The prescribed sample does not become `gridQualified`. Extended front load follows `f=0.5`, not the lateral `a,b` split. |
| Evidence | `p3_scale_split`, `p3_nan_density`, `p3_prescribed`, `p4_extended_identity` |
| Affected use | Prototype coefficient admission, and any extended load that is later explained with the lateral static split. Non-finite coefficient publication, duplicate direct-plus-coefficient admission, and the planar clamp were not rerun. |
| Missing data | Distinct coarse/mid/fine grid histories from a real package. Three copied synthetic histories are not that package; this recheck did not resubmit them. |
| Usable range | A prescribed fixture with scale speed equal to the relative flow matches `F=qAC` and remains unvalidated. A scale speed that is not the flow is not a load at the flow. |
| Suggested rejection | Reject a coefficient evaluation whose scale speed is not `|v_Q-w_Q|`. Reject a second source instead of adding it or leaving the unused coefficients marked qualified. |

## Power accounts

| | |
|---|---|
| Expected | One account is one force, one moment, one point, and the rigid velocity at that point. Source power is `Σ T ω`. `(Σ T)/R * v` and `Fx v` are different conjugates when the wheel slips. Lateral and yaw kinetic energy are inside a balance only if that balance stores them. |
| Actual | Quiet coast at 20 m/s keeps source, contact, and the published residual at zero. The driven sample publishes source `31500 W`, which equals `Σ T ω`. `(T/R) v` is `30374.641496392233 W` and `Fx v` is `28038.160131151562 W`. The residual is `-7.47e-10 J`. The steered sample stores `K=115200 J = ½ m v²`. Lateral kinetic energy is `4.053 J` at the runtime mass 1600 kg and `3.800 J` at the stored lateral mass 1500 kg. Yaw kinetic energy is `11.123 J` at `Iz=2500`. The residual of the recorded channels is 0. |
| Evidence | `p6_coast`, `p6_drive`, `p6_turn` |
| Affected use | Adding source power to contact power, or treating the extended residual as whole-vehicle closure while the bicycle layer has `vy` and `r`. Planar closure was not rerun; P6 already showed that path stores lateral and yaw terms. The joule values are not a cross-model error. |
| Missing data | The side-force power along the lateral RK4, fuel or battery energy, and a guided-suspension run. Endpoint kinetic energy is not that missing power. |
| Usable range | The extended longitudinal-plus-spin residual is a closure of the channels it stores, on these short assumed runs. It is usable for those channels. It is not a vehicle energy balance once steer or crosswind makes `vy` or `r` nonzero. |
| Suggested rejection | Do not add source power, torque-equivalent force times speed, and contact force times speed. Do not add the missing lateral and yaw kinetic energy onto the residual without their conjugate power, and do not do that until mass and `Iz` have one owner. |

## Results that disagree with each other

These are disagreements between entries or between a formula and a coordinate. They are not unresolved reruns. Every representative rerun matched its independent check, and the predecessor anchors that were compared matched this rerun.

- Extended stores a chassis the component entry rejects. Both behaviors were reproduced. That does not make either geometry the vehicle.
- Dry and ice publish the same `ay`, and the ice budget is exceeded. Both statements are true of this model. The shared `ay` is not evidence that ice grip can produce it.
- The accelerating world coordinate matches an endpoint rectangle and misses the arc length by 24.176 mm, while the energy residual is about `1e-8 J`. Closing the energy row does not close the position row.
- The extended drive residual is about `1e-9 J` while three drive-side powers differ by `3461.84 W`. The turn residual is 0 while about `15 J` of lateral plus yaw kinetic energy is outside the recorded `K`. Subsystem closure and whole-vehicle closure are different claims.
- The aero coefficient formula matches the library when the speed argument is the scale speed, and it matches the relative-flow definition only when those speeds are the same. The 40 m/s case shows the library following the scale speed. Averaging `-240 N` and `-960 N` is not a resolution.
- Runtime mass during a lateral step is 1600 kg. The stored lateral mass remains 1500 kg. Lateral kinetic energy therefore has two values, `4.053 J` and `3.800 J`, for one published `vy`. Neither is in the recorded `K`.
