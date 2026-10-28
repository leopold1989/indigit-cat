# Authored body inspection (REQ-042 / DES-043)

Historical identifiers in this tool refer to the preserved
[body-tool draft archive](../../docs/archive/body-tools-uncommitted-20261025/README.md),
not to same-numbered canonical documents independently committed on main.
The neutral-master inspection/export path coexists with the sculpted studio body;
the preview explicitly uses the neutral master. Integration does not rerun or
approve the archived CFD experiments.

This extends the existing C++ display master. It does not introduce an independent vehicle model or certify a CFD boundary. `neutral_body.hpp` lists the actual Qt patches; `display_geometry.hpp` owns their authored formulas/profile parameters. Qt and the native exporter consume these together. Wheel positions/profile are shared too. Qt retains float render buffers and finite-difference normals; export samples the same analytic callbacks in double precision.

Use the verified project Python 3.12.6, Qt 6.8.3 / MinGW 13.1.0, CMake 3.31.6 and Ninja. No installation or Python packages are needed. From the existing project ASCII V: mapping (creation follows `tools/build.ps1`, may need execution permission):

```powershell
Set-Location V:\
$env:PATH = "V:/tools/qt/Tools/mingw1310_64/bin;V:/tools/qt/6.8.3/mingw_64/bin;$env:PATH"
$env:GCC_EXEC_PREFIX = 'V:/tools/qt/Tools/mingw1310_64/lib/gcc/'
tools/.venv/Scripts/cmake.exe --preset windows-mingw-debug -B build/body-refinement-req042
tools/.venv/Scripts/cmake.exe --build build/body-refinement-req042 --target vehicle_geometry_export vehicle_body_geometry_tests
tools/.venv/Scripts/python.exe -B -m tools.body_geometry export --executable V:/build/body-refinement-req042/vehicle_geometry_export.exe --profile fastback --output V:/experiments/NEW-body-inspection
tools/.venv/Scripts/python.exe -B -m unittest tools.body_geometry.test_package -v
tools/.venv/Scripts/python.exe -B -m tools.body_geometry check-binding --package V:/experiments/NEW-body-inspection --data path/to/aero.json
```

Profiles: `coupe`, `fastback`, `track`. Output must be new. A failed export leaves partial artifacts for diagnosis and never creates a success manifest. Rebuild after editing the master; CMake embeds a source fingerprint and export refuses a stale executable. Current source/package hashes are checked before data binding; the aero document is bounded and read once, then passed unchanged to the existing full CFD contract validator. A matched synthetic fixture returns `identity=match`, always `mapEligible=false`. Missing/foreign identities, old maps, source changes and tampering exit nonzero. This is an explicit offline precheck, not an automatic retrofit into legacy CLI/Qt map consumers.

Files: grouped `display.obj`, identical current-stage `surface.obj`, `surface-candidate.stl`, native build identity, configuration, quality, manifest, and three-view `inspection.svg`. OBJ groups preserve body/caps/roof/glass and FL/FR/RL/RR tires. STL loses group labels; retain the OBJ/config alongside it. Geometry ID is the actual `surface.obj` SHA256, config ID the actual `configuration.json` SHA256. The manifest records artifact and executable hashes. Hashes prove byte identity, not authority or scientific validity.

Inspection reports scale, surface area, welded topology, per-component coverage and a **2D neutral** arch-radius clearance. Weld resolution 1e-9 m is a diagnostic setting, not mesh repair. No self-intersection/solid boolean, moving clearance, displacement volume, projected reference area, cooling flow, volume mesher or solver is implemented here. Open edges are unmatched mesh edges, not a count of distinct physical holes. Underbody, wheelhouse liners, cooling passages, trim/mirrors and hubs are not completed engineering boundaries. S/G/Q, normalization/fluid and solver wheel/ground conditions remain missing.

Existing public PIV is tied to its own source geometry and cannot be overlaid as this body's measured flow. Existing box CFD and maps retain their old identities and gates. No Cd, pressure or six-component load is invented. This export does not change dynamics, brand baselines, scientific thresholds or acceptance states. Three-grid/iteration/independent experiment and cross-family review remain separate requirements.

## Sealed candidate (REQ-043 / DES-044)

`python -B -m tools.body_geometry.engineering_package --executable ABSOLUTE_EXE --baseline FROZEN_STAGE1_PROFILE_DIRECTORY --profile fastback --output NEW_DIRECTORY` builds a separately identified `sealed-candidate-1`. The supplied baseline manifest is checked and its display.obj is retained byte for byte. It does not silently regenerate or relabel that baseline. See `reproduce.ps1` for the verified existing-project build/three-profile/capture commands; its PowerShell entry performs no installation, mapping, deletion or WSL operation.

The candidate matches named roof/body rails, adds explicit cabin pillars/sills, reconstructs inherited folding caps from their original outer contours and adds fixed assumed .25m undertray / ±.64m wheelhouse webs. Original side windows receive a documented lower-sill correction. Body and four tires remain five independent closed components, with positive-volume orientation. Static tires contact Z=0; no artificial meshing gap or moving/rolling boundary is inferred. Cooling is sealed; trim/mirrors/hubs remain excluded.

`quality.json` distinguishes topology closure from finite-precision intersection checks. The BVH checks all AABB-overlapping triangle pairs without shared vertices at 1e-10m tolerance and records candidate/test counts. It excludes shared-vertex interior overlap, exact/adaptive predicates, containment and motion. Consequently full self-intersection / component collision remains `not_checked_complete`, even when the checked scope detects no intersection. A closed candidate is not automatically a ready fluid domain, CFD result, calibrated vehicle or independent scientific validation. Readback compares every OBJ/STL triangle coordinate exactly; surface/config/display identities remain separate.

## Local connector repair (sealed-candidate-2 / REQ-044)

The existing candidate-1 was later checked with installed OpenFOAM-2606. Track produced five intersection detection entries (two groups of printed coordinates), despite exit 0; all three had near-collapsed connector triangles. Preserve the original package as historical limited-check evidence. See BODY-GEOMETRY-003/004/005; never interpret the original BVH scope as a complete surface verdict.

`python -B -m tools.body_geometry.repair_package --baseline FROZEN_CANDIDATE1_PROFILE --output NEW_DIRECTORY` changes only the cabin connector triangulation. It reuses the frozen native engineering input, caps/undertray/wheelhouse construction and original component dimensions, then constrains the original window-hole and outer contours. Bounded ear clipping plus event-driven XZ empty-circle flips replaces global thin strips. The queue has a finite cap equivalent to 100 initial edge sweeps and must finish; a remaining queue is an explicit failure. No larger weld radius, component deletion, guessed dimensions or threshold change is used.

`reproduce_candidate2.ps1 -ProjectRoot ... -BaselineRoot ... -OutputRoot ...` runs the eleven Python regressions and generates all three in a fresh directory using project Python. Actual OpenFOAM checks are separate reviewed operations. The evidence includes the exact executed Bash script with frozen input SHA256 and 60s/4GiB/one-process bounds; reproduction must select new evidence directories, preserving original logs. It does not install, elevate Windows, persist PATH, or start CFD.

Configuration schema 3 includes all repair source hashes; the existing `check-binding` rejects stale/foreign identities. OBJ/STL coordinate readback, original display bytes, bounds and physical components are checked. Nonplanar connector interiors change with diagonals, so geometry/config IDs change and body volume difference is reported. The revised surface check still does not certify containment, motion/contact, a quality admission profile or real-vehicle accuracy. Remaining wheelhouse-web anisotropy is retained and reported; `solverReady` and `mapEligible` stay false.
