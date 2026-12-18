# PHYS-CORE-1218-P4 geometry map

Audit only. `scientific_validation: unvalidated`. Not an RD72 study identity. No solver, header, default, root CMake, or CI change.

Baseline `3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a`. Toolchain: g++ 13.3.0, CMake 3.28.3, Ninja 1.11.1. Out-of-tree build: `/data1/physics-audit/P4-evidence/build`. Probe log SHA-256 `93b25e85d77144d1ff1553e733bd2e90315a1e1dbbc325a15c44a03b9294ccff` (`p4_geometry_probe.txt`). The same text is `results.txt`.

## Commands

```bash
cmake -S /data1/physics-audit/P4 -B /data1/physics-audit/P4-evidence/build -G Ninja -DVEHICLE_DESKTOP=OFF
ninja -C /data1/physics-audit/P4-evidence/build vehicle_component_tests vehicle_extended_tests vehicle_lateral_tests
ctest --test-dir /data1/physics-audit/P4-evidence/build --output-on-failure --no-tests=error \
  -R '^(component\.geometry|component\.mass_partition|component\.inconsistent_geometry|extended\.load_transfer|lateral\.steady_gain_understeer)$'
/data1/physics-audit/P4/tools/qa/physics_core/p4_geometry/run.sh
```

`run.sh` configures only the probe and links the already built `libvehicle_core.a`. The reference arithmetic is in `probe.cpp`. It does not call the library as the truth of a static load or a yaw gain.

## Actual `assumedExtendedDemo` reads

Electric and combustion share one chassis. The factory resets `base` to `Config{}` and then sets the requested powertrain. Combustion keeps `frontDriveTorqueFraction = 0.35`. Electric overwrites it to `0`.

| field | read | role |
|---|---|---|
| `base.massKg` | 1600 kg | primitive |
| `payloadKg` | 0 kg | mass only, no mount |
| `wheelbaseM` | 2.85 m | primitive longitudinal length |
| `cgHeightM` | 0.50 m | primitive |
| `frontStaticLoadFraction` | 0.50 | primitive static split |
| `lateralAssumed.massKg` | 1500 kg | header default, not the configured mass |
| `lateralAssumed.yawInertiaKgM2` | 2500 kg·m² | primitive fitted inertia |
| `lateralAssumed.frontAxleToCgM` | 1.2 m | primitive |
| `lateralAssumed.rearAxleToCgM` | 1.5 m | primitive |
| `Cf`, `Cr` | 60000 N/rad | primitive |

`DynamicFuelConfig` is not produced by this factory and has no demo defaults. Its validator requires lateral mass equal to base mass and does not require `a + b = L`.

## What runtime overwrites

- Stored together, and both used: `wheelbaseM`, `frontStaticLoadFraction`, and lateral `a`, `b`. Nothing copies one pair onto the other.
- At a lateral step with speed ≥ 0.5 m/s, `extended.cpp` assigns `params.massKg = totalMass` on a local copy. After one such step the stored lateral mass is still 1500 kg.
- At rest the lateral layer does not run, so that mass copy does not occur during initialization.
- Desktop reset replaces `base`, payload, and a few environment fields from the UI. It does not replace wheelbase, front fraction, or lateral `a`, `b`. That path was read, not executed (`VEHICLE_DESKTOP=OFF`).
- `prototype_dynamics.cpp` copies an assembly into `MechanicalReference`. It does not write `ExtendedConfig` or `lateral::Parameters`.
- `payloadKg` adds mass. It does not carry a mount. This audit does not invent one.

## Same time, not the same geometry

Level, at rest, no external moment. `m = 1600 kg`, `g = 9.80665 m/s² = 196133/20000`. Weight `W = 392266/25 = 15690.64 N`.

| identity | source | L | front fraction | a | b | front load | rear load |
|---|---|---|---|---|---|---|---|
| extended fields | actual read | 57/20 = 2.85 m | 1/2 | implied 57/40 = 1.425 m | 1.425 m | `W/2 = 7845.32 N` | 7845.32 N |
| lateral fields | actual read | implied 27/10 = 2.7 m | implied 5/9 | 6/5 = 1.2 m | 3/2 = 1.5 m | `W·5/9 = 8717.0222… N` | `W·4/9 = 6973.6177… N` |

Gap: `0.15 m` of wheelbase and `1/18` of front fraction. Front-load gap `196133/225 = 871.7022… N`.

Initialized axle loads, both powertrains, are the binary evaluation of `1600 * 9.80665 * 0.5`. That binary half-split matches exactly. Absolute distance from the decimal `7845.32 N` is `1/3435973836800 N` (`2.910383045673370361328125e-13 N`), the rounding of the gravity literal. Left and right wheels are equal, so the published initial roll moment is zero. Those loads do not match the lateral `a`, `b` set.

Inversion: `a = (1 - f) L`, `b = f L`. The pair `L = 2.7 m`, `f = 5/9` returns `a = 1.2 m`, `b = 1.5 m` (consistent). The stored pair `L = 2.85 m`, `f = 0.5` together with `a = 1.2 m`, `b = 1.5 m` does not (inconsistent).

`ComponentVehicle` derives `L = a + b` and `f = b/L` (`DES031`). With `a = 1.2`, `b = 1.5` its own derived assertion is accepted. Asserting `2.85 m` or `0.5` is rejected as `InconsistentGeometry`. The derived binary values are `2.7000000000000002 m` and `0.55555555555555547`, because `1.2` is not a binary-exact tenth. The decimal row above is the reference; the component double is a separate read.

## Synthetic assembly

Same parts, pack of 200 kg at `x = 0`, `+0.5 m`, and `-0.5 m`. Wheels fixed at `x = ±1.5 m`. Total mass 1600 kg. Axle loads are static moments in this probe; the assembly does not publish them. Parallel-axis `Izz` and the first moments match the library with absolute error 0 on these dyadic inputs.

| placement | mass | CG x | a | b | front load | Izz | steady yaw gain from geometry alone |
|---|---|---|---|---|---|---|---|
| center | 1600 kg | 0 | 1.5 m | 1.5 m | 7845.32 N | 3333/2 = 1666.5 kg·m² | cannot be determined |
| fore | 1600 kg | +1/16 = 0.0625 m | 1.4375 m | 1.5625 m | 196133/24 = 8172.2083… N | 6841/4 = 1710.25 kg·m² | cannot be determined |
| aft | 1600 kg | −0.0625 m | 1.5625 m | 1.4375 m | 4511059/600 = 7518.4316… N | 1710.25 kg·m² | cannot be determined |

Fore and aft are mirrors, so `Izz` matches and the loads swap. Against the centered pack, `Izz` rises by `175/4 = 43.75 kg·m²`. Missing pack position (`elements.pack.localCgM`) or inertia (`elements.pack.inertia`) is `MissingParameter`: those quantities cannot be determined. Cornering stiffness is not on the assembly, so constant-speed yaw gain cannot be determined from the assembly. An assumed overlay `Cf = Cr = 60000 N/rad` at 20 m/s, not a derived result, gives `20/3`, `180/31`, and `180/23` rad⁻¹·s⁻¹. Steady gain does not use `Izz`.

`payloadKg = 200` has no mount. CG shift, load redistribution, and the yaw-inertia contribution cannot be determined. The extended solver still keeps front fraction 0.5 and scales both axle loads with 1800 kg (binary front load `8825.9849999999988 N`, decimal reference `8825.985 N`). That is the solver's assumption, not a recovered position.

## Minimal map

Do not select a new default.

| quantity | identity source | depends on | direction | contradiction | old recordings |
|---|---|---|---|---|---|
| `L`, front fraction | `ExtendedConfig` header defaults | nothing | primitive fitted inputs | not checked against `a`, `b` | `--wheelbase-m`, `--front-static-load-fraction`; omitted fields replay the header |
| `a`, `b` | `lateral::Parameters` | nothing | primitive | not checked against `L`, `f` | `--front-axle-to-cg-m`, `--rear-axle-to-cg-m` |
| lateral mass | header 1500 kg | replaced locally by `base.massKg + payloadKg` when the lateral step runs | copy, not stored | dynamic fuel rejects a mismatch; extended does not | `--lateral-mass-kg` |
| yaw inertia | lateral header 2500 kg·m² | not the assembly | primitive fitted | not linked | `--yaw-inertia-kg-m2` |
| component `a`, `b` | supplied geometry | nothing | `a,b → L, f` | redundant `L` or `f` rejected | canonical hash, not the extended demo |
| assembly CG, `Izz` | catalog mass plus mounts | position and inertia both required | parts → CG, inertia; axle loads need contact positions | missing mount or inertia stops the assembly | not written into extended |
| `payloadKg` | mass scalar | no mount | cannot derive a position | do not infer one | `--payload` |

A candidate unification would treat one pair as real geometry and the other as derived. Two numerical effects at `m = 1600 kg`, `Cf = Cr = 60000 N/rad`, `v = 20 m/s`, `h = 0.5 m`, not a choice:

- Keep `L = 2.85 m`, `f = 0.5`. Then `a = b = 1.425 m`, `K = 0`, yaw gain `400/57 = 7.017543859649122807…`, front load stays `7845.32 N`.
- Keep `a = 1.2 m`, `b = 1.5 m`. Then `L = 2.7 m`, `f = 5/9`, front load `8717.0222… N`, rear `6973.6177… N`, yaw gain `5400/1049 = 5.147759771210676835…`.
- Front-load difference `871.7022… N`. Yaw-gain difference `111800/59793 = 1.869784088438445972…` per radian-second.
- Longitudinal transfer per 1 m/s² changes from `16000/57 N` to `8000/27 N`, difference `8000/513 N`.
- Using the stored lateral mass 1500 kg instead of the runtime 1600 kg changes the current-geometry gain from `5400/1049` to `1800/343`, difference `36000/359807 ≈ 0.100053639868040366` in magnitude.

Changing either header default would change replay of recordings that omitted that field. Recordings that stored the field explicitly would not. This audit does not change defaults and does not rewrite recordings.

## Tests and judgment

| test | result |
|---|---|
| `component.geometry` | passed |
| `component.mass_partition` | passed |
| `component.inconsistent_geometry` | passed |
| `extended.load_transfer` | passed |
| `lateral.steady_gain_understeer` | passed |

CTest log SHA-256 `0cda6c577dadffd3143f9cf0a3f43c358726955de546d9abd1242bf52722f8aa`.

Execution status: the probe and those five tests completed. Physical geometry identity: failed, and the contradiction is reproduced. The extended rest loads match that model's own fraction up to the gravity-literal rounding. They do not match lateral `a`, `b`.

Not run: the rest of CTest, RD72, the desktop UI, a dynamic-fuel numerical case (there is no demo default to read), and any new integrator.
