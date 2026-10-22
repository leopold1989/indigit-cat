# Three simulation packages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. User delegated ordinary execution choices; inline implementation keeps one writer, followed by one fresh whole-branch reviewer.

**Goal:** Actually compute and package three bounded exploratory datasets from DES-028, with truthful per-package completion and scientific limits.
**Architecture:** Independent Python stdlib modules for source parsing, shared packaging/numerics, powertrain and ride; external fixed-version OpenFOAM for real 3D fields. No C++/Qt default path edits.
**Tech Stack:** Python 3.12.6 stdlib; optional WSL Ubuntu-22.04 OpenFOAM 1912.200626-1 after registration/install/verification.
**Spec:** `docs/design/DES-028.md`, `docs/requirements/REQ-033.md`.

## Global Constraints

- SI; right-handed body X forward/Y left/Z up; every wrench declares frame/reference/units/owner.
- Provenance only official_spec/measured/calibrated/estimated/assumed. Generated origin=simulation; scientific_state=unvalidated; map_eligible=false.
- Existing frozen gates and baseline identity unchanged. No same-source calibration/validation; independent reference missing stays missing.
- Original geometry only; no manufacturer CAD. Never execute downloaded MATLAB. Third-party originals/full derived fields local only.
- One code writer. No automatic main merge. Each completed task/checkpoint committed and pushed; same-family review cannot close independent gates.
- Exclusive output creation; failures retain diagnostic state without COMPLETE. No unlimited loops, hidden tools, credential output or new scheduler.

## Review Focus

- Malformed/tampered EPA ZIP/numeric matrices, unsupported operating envelope: Task1 must reject without eval or extrapolation.
- Mixed motor/EDU power boundaries and near-zero efficiency: Task1 must conserve power and avoid double gearing losses.
- Wrong body pitch/roll force signs and gravity double counting: Task2 static/symmetric/pulse tests and energy closure.
- Mesh/body-face orientation, boundary condition and full-wrench loss: Task3 topology test and actual checkMesh/solver/field extraction, no zero-fill.
- Partial file writes, unsafe existing output and stale result re-use: every task exclusive outputs, manifests bind actual inputs/code, verify tamper rejection.

### Task 1: Common artifact contract and EPA powertrain package A

**Files:** `tools/simulation_data/{__init__,common,powertrain,__main__}.py`, `tools/simulation_data/tests/test_powertrain.py`, module README, config/source records.
**Interfaces:** `load_epa(path: Path)->dict`; `power_point(map,omega,torque,loss_scale=1.0)->dict`; `generate_powertrain(source: Path,out: Path)->dict`; common `rk4_step(rhs,t,state,h)`, `write_package(...)`, `verify_package(path)->dict`.
- [ ] Tests first: hash mismatch/oversize/ZIP member ambiguity, numeric-only parse, nonmonotone grids, interpolation hand fixture, torque envelope, zero efficiency, regeneration signs; package refuses overwrite/tampering; no completion marker on failure.
- [ ] RED `C:/Python312/python.exe -m unittest discover -s tools/simulation_data/tests -p test_powertrain.py -v` (expected missing implementation failures).
- [ ] Implement exact DES-028 A grid/6 runs and step refinement, budget closure, strict finite values, source and code hashes.
- [ ] GREEN same command; real EPA generation and repeat comparison; inspect row counts/manifest/energy report, retain all step results.
- [ ] Commit and push source/docs plus allowed summaries, not third-party maps; package path in evidence.

### Task 2: Tire and seven-DOF ride package B

**Files:** `tools/simulation_data/ride.py`, `tools/simulation_data/tests/test_ride.py`, CLI additions.
**Interfaces:** consumes common RK4/package API; produces `tire_force(fz,kappa,alpha,mu0=.9,camber=0)->tuple`, `ride_rhs(t,state,scenario,stiffness_scale)->list`, `generate_ride(out:Path)->dict`.
- [ ] Tests first: odd/opposing tire signs, combined friction bound/load sensitivity/zero load/camber rejection; zero static derivatives, pitch sign under positive ax, roll sign under positive ay, symmetric bump; closed-system decay/energy and out-of-domain rejection.
- [ ] RED focused unittest command with `-p test_ride.py`.
- [ ] Implement exact DES-028 B scan, 8 response runs, three step sizes; record forcing/energy/four-wheel channels; fail explicit on no-contact/travel/angle violation.
- [ ] GREEN focused tests and real data generation/repeat; inspect finite values, trends, convergence and closure. Commit/push checkpoint.

### Task 3: CFD package C, full delivery and final review

**Files:** `tools/simulation_data/{cfd,cfd_run}.py`, `tools/simulation_data/tests/test_cfd.py`, fixed dependency record, docs evidence/review.
**Interfaces:** common artifact validation; `make_case(path:Path,speed,beta,height,body_height,mesh_factor)->dict`, `parse_forces(path)->list`, `generate_cfd(out:Path)->dict`. CLI `cfd-prepare`, `cfd-collect`, `verify`; solver wrapper explicit executable/version/timeout/logs.
- [ ] Register optional dependency before install; verify package versions, blockMesh/checkMesh/simpleFoam and library linkage; preserve install failures.
- [ ] Tests first: 26-block/closed boundary topology, positive volumes/consistent face normals, case domain and parameters, full six wrench parse, malformed/nonfinite/empty solver outputs, missing field or mesh failure cannot mark complete.
- [ ] RED focused unittest command with `-p test_cfd.py`.
- [ ] Implement mesh/dictionaries/runner/strict collector; GREEN tests; actual one-case smoke run through checkMesh before solver before proceeding.
- [ ] Compute frozen16 conditions and coarse/fine anchor, store raw fields/logs/forces, export actual cell data. Report failed convergence honestly; do not relax acceptance gates.
- [ ] Package all three; repeat A/B, verify all manifests and source/implementation identities; full affected Python+existing CFD tests; C++/Qt gates explicit NOT-RUN if no toolchain.
- [ ] Fresh-context whole-branch review with actual diff/status; address Important/Critical via regression tests; evidence stays unvalidated/未经独立复核.
- [ ] Commit/push exact tracked deliverables, verify remote SHA; record per-package locations/status/gaps and decisions in final handoff.

## Execution ledger

The checklists above preserve the planned scope. Actual execution status follows; an unchecked original planning item must not override the evidence or imply a missing computation.

| Scope | Actual status |
|---|---|
| Task1 | Implemented, RED/GREEN, actual EPA-derived package and repeated calculation; pushed b114b2a |
| Task2 | Implemented, RED/GREEN, actual assumed tire/7DOF package and repeat; pushed7264173 |
| Task3 computation | Optional runtime installed after registration, pilot then18 real3D cases complete; strict collection and final package verified |
| Task3 software safeguards | Frozen input identity and real Linux SIGTERM regressions reproduced then fixed; pushed11226c8 |
| Final artifacts | A/B regenerated with final code and repeated, all five final packages verified; B full data and A/C indices/summaries committed separately |
| Final review | **Incomplete**: fresh reviewer hit quota after two Important findings; both fixed, but no complete report or independent gates |
| Scientific / CFD numerical admission | **Not accepted**: CFD last-two grid max difference7.07% exceeds2%, fine-case pressure initial residual0.113; independent experiments missing |

Evidence, exact final paths, manifest hashes, resource measurements and historical failures: [EVD-016](../evidence/EVD-016.md). Actual data: [results](../../tools/simulation_data/results/README.md). Final new suite: Windows26pass/1Linuxskip, WSL cancellation1pass; existingCFD68pass. C++/Qt/CTest/referenceLLVM NOT-RUN. Main/user data untouched; no automatic merge, scheduler or application integration. The plan workspace is retained because the final review is incomplete; do not mark Task3's review gate done or discard its partial record.

### Autonomous rulings and costs (chronological)

1. Inline execution with one final reviewer under user autonomy; cost: one-writer blind spots until review, no independent gate closure.
2. Three bounded generic EV / assumed7DOF / original un-wheeled box packages instead of invented real-car truth; cost: fuel, calibrated tires, hardpoints and full-car CFD remain missing.
3. Optional pinned Ubuntu OpenFOAM1912 instead of claiming historical2606 available; cost: extra optional WSL dependencies and separate2606 revalidation; default app unchanged.
4. Correct acceleration-moment signs before any B computation by right-handed r×F; cost if wrong: pitch/roll load transfer reverses; literal sign tests added.
5. Preserve/push executed artifacts with an explicitly incomplete review after reviewer quota failure; cost: unreviewed defects may remain, so no main merge or scientific admission.

No deferred Minor finding was received before review interruption. This does not mean a completed review found none.
