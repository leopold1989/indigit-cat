> HISTORICAL SNAPSHOT / 历史原文：`.github/copilot-instructions.md` @ `8752261`. [归档说明](../../README.md)。仅调整 Markdown 相对链接以适配存放路径，不表示当前状态或新的授权。

# Repository instructions

This repository now contains an uncalibrated M0 C++ longitudinal desktop prototype; the full scientific platform remains a blueprint. Development must use C++. The target is a Windows desktop platform for scientific vehicle dynamics and 3D visualization, with future Linux support. Both combustion and electric vehicles are in the first-release scope.

## Source of truth

- `docs/PRD.md` defines scope, simulation modes, measurable acceptance requirements, milestones, and unresolved inputs.
- `docs/ARCHITECTURE.md` defines proposed technology choices, dependency boundaries, physical conventions, experiment formats, and validation strategy.
- `docs/MODEL_ROUTING.md` documents the repository-native agent roles, model assignments, verified catalog snapshot, and CLI compatibility limits.
- `docs/ENVIRONMENT.md` lists the fresh-machine dependencies and setup for a new agent machine; `docs/NEXT_STEPS.md` is the current prioritized plan; `docs/PHYSICS_AERO_STATUS.md` states what is real vs assumed vs cosmetic; `docs/AGENT_AUTOREVIEW.md` explains how cross-model review is triggered.
- These documents are written in Chinese. Keep directly related documentation consistent when implementation decisions change.
- Technology selections are candidates pending M0 prototypes. The recommended desktop route is Qt 6 + VTK; the proposed scientific backend is Project Chrono, with external CFD execution through a separately configured environment.
- Baseline vehicle candidates are BMW 330i and rear-wheel-drive Tesla Model 3. Freeze model year, market, trim, and tires before assembling parameters; Porsche is a later extension candidate.

## Build, test, and lint status

Read `docs/ENVIRONMENT.md` before development: it is the reference build-machine inventory. Use its verified tools and project-local paths. Do not introduce a required tool, library, generator, package, or validation dependency absent from that machine. If a new or upgraded dependency is necessary, first record purpose, pinned version, source/install command, license, path, and affected checks; install and verify it on the build machine, then update the inventory and dependency files together before making the project depend on it. Pending tools remain unverified. Agent-bundled runtimes, connectors, and editor plugins are not implicit project dependencies.

The current prototype uses Qt 6.8.3/custom OpenGL and a pure C++20 longitudinal kernel shared by desktop and headless entry points. Run `.\tools\setup.ps1`, then `.\tools\build.ps1`, then `.\tools\run.ps1` from the project root. The build script uses a reserved `V:` project mapping and `GCC_EXEC_PREFIX` to work around MinGW Unicode SDK paths. After setup, run `.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^physics\.constant_acceleration$'` from `V:\` for one real test. Build and test counts are versioned evidence: `docs/ENVIRONMENT.md` records 158/158 CTest for baseline `7712c99`; that result does not cover later changes. Consult the current build registration and per-change evidence before reporting a current count. REQ-022/023 add test definitions that remain NOT-RUN; source registration is not execution. On Linux the core builds without Qt via `cmake -S . -B build-linux -G Ninja -DVEHICLE_DESKTOP=OFF`. Optional `format-check`/`lint` targets exist (require clang-format/clang-tidy); `format-check` must exit 0. The reference LLVM 23.1.3 gate has a recorded failure in `docs/ENVIRONMENT.md`; an auxiliary check with another tool version does not close it. CLI and desktop exports write `<csv>.manifest.json` through the shared std-only `include/vehicle/manifest.hpp`; `vehicle_cli --replay <manifest>` recomputes and compares (normalized max difference <= 1e-6), which is reproducibility, not validation. MSVC, GoogleTest, VTK, Chrono, HDF5, and CFD commands in architecture section 11.2 remain future plans. CTest success is not vehicle validation; non-monotone refinement at a piecewise torque/power transition is explicitly reported as unvalidated.

The opt-in `DynamicFuelConfig` uses the shared DP54 backend for fixed-RWD slip dynamics and fuel/accessory/loss quadrature with public-step atomic commit. Its explicit production entry is `--model dynamic --dynamic-config <synthetic.json> --output <new.csv>` through shared `prepareDynamic`, synchronous new CSV and manifest3 typed replay. Qt explicitly imports the same synthetic configuration into `DynamicInteractiveSession`, displays immutable snapshots and exports only a complete accepted journal; reset retains the frozen identity and must be confirmed by the worker. It is exploratory, fixed-mass and chemically unclosed; defaults stay unchanged. Missing real maps stay missing; synthetic refinement at roundoff is explicitly UNVALIDATED. See `docs/DYNAMIC_FUEL_MODEL.md`; use `-R '^dynamic_(fuel|config|recording|cli|session)\.'` for its tests.

REQ-019 / DES-011 adds source support for assumed constant road grade in legacy/extended (`--road-grade`, rise/run, default zero, bounded to +/-0.30), with shared road geometry, gravity projection, normal loads, potential energy and separate nonzero-grade CSV/model identities. Nonzero grade rejects steering, crosswind and mapped aero combinations; dynamic remains flat and rejects grade inputs. The Qt wind-tunnel view and envelope-aware airflow are display-only, not CFD. This increment has not been built or CTest-run under the user's no-build instruction; historical record compatibility, runtime/performance and cross-family final review remain pending. See `docs/ROAD_GRADE_MODEL.md` and `docs/evidence/DOWNLOAD-MANIFEST-001.md`; the data list is metadata-only, with no external payload downloaded.

The opt-in `ExtendedExperiment` adds assumed axle-group longitudinal slip, tire heat/grip feedback, an external assumed engine heat source, phenomenological boost/shift torque cuts and environmental factors. Combustion now uses eight assumed ratios and ideal fixed front35%/rear65% torque splitting, not a real M xDrive controller/differential; EV remains rear-drive single-speed. Sum axle torque*axle speed for source power and use the same weighted speed for ideal shaft kinematics. GUI defaults to this demo; CLI defaults to the unchanged legacy model and requires `--model extended`. Run CTest with `-R '^extended\.'` for extended cases. Do not apply legacy power/rolling-angle identities to extended snapshots. Engine heat is not fuel chemistry, airflow glyphs are not CFD, and contact spatial coordinates remain unresolved. Original approximate G80 M3-inspired visuals use no downloaded BMW assets or manufacturer CAD and do not replace BMW 330i / Tesla Model 3 first-release baselines.

## Architecture boundaries

- Keep the C++ domain independent of Qt, VTK, Chrono, storage formats, and OS APIs. The application owns experiment lifecycle; adapters integrate external libraries; entry points assemble dependencies.
- Desktop and headless execution must share the simulation application layer. UI consumes immutable snapshots and sends commands; it never owns mutable solver state.
- Separate interactive reduced-order dynamics, high-fidelity multibody solving, offline CFD, and recorded-state replay. Do not equate these modes or claim scientific accuracy from rendering quality.
- CFD produces validated, versioned aerodynamic maps consumed by dynamics. Do not run CFD inside a physics step or imply transient two-way coupling.

## Physical and data conventions

- Internal quantities use SI. World and body coordinates are right-handed with Z up; body X is forward and Y is left. Serialized attitude is a body-to-world quaternion in `[w,x,y,z]` order.
- Every force and moment has an explicit frame, application/reference point, and unit. Convert third-party conventions in adapters. Gravity, contact, suspension, and tire forces must each have one owner, never be applied twice.
- Physics time is independent of render time. Model evaluations must support trial/rejected solver steps without committing fuel, charge, or accumulated energy twice.
- Display buffers may discard obsolete snapshots; scientific recording must apply backpressure or fail explicitly, never silently discard samples.
- Scientific runs freeze configuration and reject unauthorized out-of-domain models. Exploratory parameter changes require timestamped events and visible validity warnings.
- Persist model/backend versions, parameter provenance, units, frames, solver settings, seeds, data hashes, and validation status with every experiment.
- Parameter provenance uses `official_spec`, `measured`, `calibrated`, `estimated`, or `assumed`, independently of validation status. Do not invent missing manufacturer data or infer a complete model from acceleration figures or a single drag coefficient.
- Missing calibration or failed computation must not become plausible default values. Keep execution completion distinct from scientific validation.
- Preserve the PRD's acceptance thresholds and documented limitations; revise the documents explicitly before changing scope or validation criteria.

## Native agent routing

- Prefer the repository-native agents over the installed OMO port. Do not invoke OpenCode-only category tools, OMO continuation loops, or stale plugin roles for this project.
- `vehicle-lead` is the GPT-6.1 Sol main orchestrator. Route requirements to `requirements-analyst` and independent evidence/status proposals to `twin-validation-pm` (both Grok 4.7); their native profiles are registered. Opus is unavailable in the current verified catalog and must not be implied by a role name.
- Use `vehicle-lead` for coordination, `physics-architect` for substantial physical/numerical design, `cpp-implementer` for bounded implementation, `reference-researcher` for verified sources, `code-explorer` for complex location searches, `simulation-reviewer` for independent substantive review, and `build-runner` for actual validation commands.
- Complete small tasks directly. Delegate only substantial independent scopes, provide concrete ownership/evidence/stopping conditions, and do not duplicate delegated exploration or create nested delegation chains.
- Agent profiles declare their own required models and include project instructions. Do not write `subagents` into repository settings or assume Auto preserves the role-specific model split.
- Pass `reasoning_effort` explicitly on every task call, including generic agents and calls with a `model` override: high for physical design, implementation, and independent review; medium for source research; low for location searches and command logs. Never inherit the parent session's effort or rely on profile-only declarations; the installed CLI did not reliably apply them in smoke checks.
- Keep delegated effort within low/medium/high and the selected model's supported values; do not pass xhigh/max. In particular, `gemini-3.8-flash` rejected xhigh with HTTP 400 and terminated the Copilot Actions job. When switching models, explicitly select a compatible effort rather than carrying over the previous model's setting. If compatibility is unknown, verify it before dispatch instead of retrying an unsupported model/effort pair. If the current tool rejects the explicit effort (even one listed in earlier logs), use a compatible model from the role table in `docs/MODEL_ROUTING.md`, preserving cross-family review; do not remove the explicit effort to fall back to inheritance.
- Multi-model agreement is not scientific verification. Acceptance still requires the PRD's analytic, numerical, and experimental evidence.

## Definition of done: independent review

- Any change to physics, numerics, tests, or the rendering/UI must be reviewed by `simulation-reviewer` (a different model family) before it is reported as done. Do not rely on implementer self-check.
- The reviewer must receive the actual `git diff` (and `git status` for untracked files), not a summary.
- Report the review outcome and how each finding was addressed in the final message. "Models agree" is not validation; the PRD's analytic, numerical, and experimental evidence still governs acceptance.
- Small, non-logic tasks (docs-only, comments) may skip review; say so explicitly when skipped.
- See `docs/AGENT_AUTOREVIEW.md` for the ready-to-use `/review` prompt and the full-automation options.
