# PHYS-CORE-1218-P7 clean-checkout recheck

Execution of this recheck finished. `scientific_validation` stays `unvalidated`. This is not an RD72 study and it is not a whole-vehicle scientific acceptance. No product solver, header, root CMake, CI workflow, or historical evidence file was edited. P1–P6 histories were not merged into this branch.

The numerical receipt is `results/receipt.md`. The compact row table is `results/evidence.tsv`. The engineering matrix is `MATRIX.md`. The ordered follow-ups are `UNIFICATION.md`.

## What was checked

Each predecessor is one commit on top of baseline `3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a`. The remote branch SHA matches that commit. `src` and `include` have the same git tree ids on the baseline and on all six commits (`72cebab2…` and `2f139e60…`). The only commit difference is that predecessor's own `tools/qa/physics_core/` directory. Evidence digests in those commits match the files they name. P6's observation blob is outside git; its recorded SHA-256 matches the file still present under `/data1/physics-audit/P6-evidence/observations/`.

| id | issue | commit | branch | execution on that delivery |
|---|---|---|---|---|
| P1 | #398 | `8284c8f6658a130d77ef9c7ec6e566414c970087` | `physics-audit/p1-lateral-stability` | PASS |
| P2 | #399 | `f9ef614769fc6474027fec0f34ca72579c3e4502` | `physics-audit/p2-combined-grip` | PASS |
| P3 | #400 | `8ade96f68016d16ca7beaa9f367548e278192a83` | `physics-audit/p3-aero-admission` | PASS |
| P4 | #401 | `4b78de3af8e2532e987434293f5a28e647fe9021` | `physics-audit/p4-geometry` | PASS |
| P5 | #402 | `d57bb8948ff36585215d382a277b7a6c667153da` | `physics-audit/p5-trajectory` | PASS |
| P6 | #403 | `48900f0652f809ce135c0014846dfebefce9f22d` | `physics-audit/p6-power-balance` | PASS |

Those PASS marks are execution of the predecessor delivery. Several of them reproduce a physical or contract failure. This recheck does not tick those issues' checkboxes.

This host is Linux, g++ 13.3.0, CMake 3.28.3, Ninja 1.11.1. `CMAKE_BUILD_TYPE` is unset, as in the predecessor probe builds. The rerun uses binary64. No second operating system or compiler was run, so cross-platform identity is unknown. Python's float is also binary64; that is not an independent precision check.

The shared library was built once from this worktree after `identity_check.py` showed the product blobs match. The probe then calls that library. It does not copy six source trees. A rerun of `lateral::advance`, `ExtendedExperiment`, `tire::evaluate`, `admitPrototypeAero`, `assumedExtendedDemo`, or `ComponentVehicle` is reported separately from the formulas in `analytic_check.py`. That Python file does not import the vehicle library. Agreement with a published predecessor number is a third column, `receipt_agreement`, and is not used as the analytic truth.

Inputs are not one vehicle. P1's counterexample sets mass 1500 kg, axle distances 1.4 m, and cornering stiffness 120000 N/rad. Extended cases start from `assumedExtendedDemo` (mass 1600 kg, wheelbase 2.85 m, front fraction 0.5, lateral `a,b` = 1.2 m and 1.5 m, `Cf,Cr` = 60000 N/rad) and then change speed, steer, throttle, drag, and road. The component control is a separate mathematical fixture given `a=1.2`, `b=1.5`. The aero sample is the prescribed fixture, not the extended drag area.

## Recompute counts

| predecessor | counterexample reruns | normal-control reruns | extra domain controls |
|---|---:|---:|---:|
| P1 | 1 | 1 | 1 |
| P2 | 1 | 3 | 0 |
| P3 | 1 | 1 | 1 |
| P4 | 2 | 1 | 0 |
| P5 | 1 | 1 | 0 |
| P6 | 2 | 1 | 0 |

Every representative counterexample and every normal control reproduced. Seven predecessor anchor numbers agreed with this rerun at the receipt tolerance, including the low-speed lateral step, the 2 s coast `ay`, both aero forces, the extended front load, the 24.176 mm world-arc gap, and the 31500 W source power. Nothing in that list was decided by counting how many entries agree.

## Rerun

From this checkout:

```sh
bash tools/qa/physics_core/p7_recheck/run_recheck.sh
```

The script writes identity JSON, the out-of-tree build, and the probe output under `/data1/physics-audit/P7-evidence/`. It refreshes `results/`. Override the evidence directory with `P7_EVIDENCE`.

Equivalent pieces:

```sh
python3 tools/qa/physics_core/p7_recheck/identity_check.py /data1/physics-audit/P7-evidence/identity.json
cmake -S . -B /data1/physics-audit/P7-evidence/build -G Ninja -DVEHICLE_DESKTOP=OFF
ninja -C /data1/physics-audit/P7-evidence/build vehicle_core
cmake -S tools/qa/physics_core/p7_recheck -B /data1/physics-audit/P7-evidence/probe-build -G Ninja \
  -DVEHICLE_ROOT="$PWD" -DVEHICLE_BUILD=/data1/physics-audit/P7-evidence/build
ninja -C /data1/physics-audit/P7-evidence/probe-build
/data1/physics-audit/P7-evidence/probe-build/p7_recheck_probe /data1/physics-audit/P7-evidence/observations
python3 tools/qa/physics_core/p7_recheck/analytic_check.py \
  /data1/physics-audit/P7-evidence/observations \
  /data1/physics-audit/P7-evidence/identity.json \
  tools/qa/physics_core/p7_recheck/results
```

`identity_check.py` exits 2 if a commit, parent, product tree, or remote branch is not the delivery above. Digest gaps are printed and do not by themselves fail that gate.

## Not run

Full CTest, RD72, grade-world and turning pose from P5, P3's non-finite coefficient publication and duplicate-source cases beyond NaN density, dynamic fuel, the seven-degree suspension, Wet, Snow, and any second platform. The yaw mode of the P1 counterexample was not given a nonzero initial rate in this rerun; only `vy` was excited.
