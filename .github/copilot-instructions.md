# Repository instructions

This engineering prototype connects vehicle design questions to reproducible experiments. The C++20 core provides native models and replay. Python tools plan and inspect studies. The Three.js workbench hosts interactive experiments and a separate teaching studio. Qt remains a desktop reference. Product parameters are original and assumed. Scientific validation is incomplete.

## Source of truth

- [AGENTS](../AGENTS.md) defines role ownership, handoffs and conditions for independent claims.
- [PRD](../docs/PRD.md) and [ACCEPTANCE_CONDITIONS](../docs/ACCEPTANCE_CONDITIONS.md): scope, frozen thresholds and recorded acceptance states. Propose revisions for user review before changing them.
- [ARCHITECTURE](../docs/ARCHITECTURE.md): dependency boundaries, physical conventions and candidate architecture. Qt + VTK, Chrono and external CFD remain candidate application integrations; SDK availability is not application integration.
- [ENVIRONMENT](../docs/ENVIRONMENT.md): reference build-machine inventory; [NEXT_STEPS](../docs/NEXT_STEPS.md): prior study results and budget limits; [PHYSICS_AERO_STATUS](../docs/PHYSICS_AERO_STATUS.md): actual, assumed and display-only capabilities.
- [MODEL_ROUTING](../docs/MODEL_ROUTING.md) separates task requirements from runtime profiles. [AGENT_AUTOREVIEW](../docs/AGENT_AUTOREVIEW.md) provides an optional record template.
- [Documentation index](../docs/README.md) separates current guidance, historical evidence and proposals. Keep directly related Chinese documentation consistent with implementation decisions. Never update a historical result as if it were rerun.
- Current work uses original assumed parameters only. On 2026-12-02 the owner retired US 2024 BMW 330i Sedan RWD and Tesla Model 3 RWD as the current real-vehicle validation and parameter baselines. Their `.params` files and the raw EPA/D3 materials remain historical records; the solver must not silently ingest those files as a validated vehicle. Do not combine market, year, trim or tires across identities. The 2020 D3 Dual Motor vehicle stays a separate historical identity; Porsche remains a later candidate. See [BASELINE_PARAMETERS](../docs/BASELINE_PARAMETERS.md).

## Build, test, and lint status

Read ENVIRONMENT before development. Do not introduce a required tool, library, generator, package or validation dependency absent from the verified build-machine inventory. For a necessary addition or upgrade, first record purpose, pinned version, source/install command, license, path and affected checks; install and verify it on the build machine, then update inventory and dependency files together. Pending tools remain unverified; agent runtimes, connectors and editor plugins are not implicit project dependencies.

Use the [local build guide](../docs/LOCAL_BUILD_GUIDE.md) for the task at hand. The [Python study tool](../tools/design_study/README.md#rd72) uses the standard library. Its optional install component and its CTest registration have separate switches. The [workbench](../docs/THREE_WORKBENCH.md) has its own locked frontend dependencies. Linux and Mac are [alternative reference environments](../docs/REFERENCE_ENVIRONMENT.md). Windows packaging is deferred.

The Qt 6.8.3 reference desktop uses custom OpenGL. After checking the reserved `V:` mapping, use `.\tools\setup.ps1` and `.\tools\build.ps1`. A single test example from `V:\` is `.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^physics\.constant_acceleration$'`. Conditional `format-check` and `lint` targets require verified LLVM tools. Use [clang-format 18.1.3](../docs/ENVIRONMENT.md#format-windows) for the repository gate and require exit 0. Record baseline failures with the exact candidate and tool version.

Test registration is not execution. ENVIRONMENT's 158/158 result and LLVM failure belong to `7712c99`; EVD-008 records 190/192 with two failures and a format pass at `9965686`; EVD-009 records later source changes with C++/CTest/Qt NOT-RUN. Consult the evidence for the exact candidate, never carry counts or passes forward. CTest, screenshots, reproducibility and model agreement do not constitute scientific validation.

## Model and recording boundaries

| Path | Required interpretation |
|---|---|
| Legacy / extended | CLI keeps the legacy default; GUI uses the extended demo. Extended axle slip/heat, external engine heat, boost and shift cuts are assumed. Eight combustion ratios and ideal fixed front 35% / rear 65% torque split are not a real M xDrive controller; EV stays rear-drive/single-speed. Sum axle torque × axle speed for source power and use the same weighted speed for shaft kinematics. Never apply legacy power or rolling-angle identities to extended snapshots. See [PHYSICS_AERO_STATUS](../docs/PHYSICS_AERO_STATUS.md). |
| Dynamic fuel | Explicit `--model dynamic --dynamic-config <config.json> --output <new.csv>` uses shared `prepareDynamic`, DP54, fixed-RWD slip and public-step atomic fuel/accessory/loss commit. Schema1 retains the synthetic BSFC identity; REQ-041 schema2 opts into the separate generic EPA L15B7 positive direct-rate identity. CSV/manifest3/replay select the complete frozen contract; no mixed identities. Qt exports only a complete accepted journal; reset requires worker confirmation. Fixed mass and chemically unclosed, exploratory; real vehicle calibration/holdout missing. See [DYNAMIC_FUEL_MODEL](../docs/DYNAMIC_FUEL_MODEL.md) and [rolling evidence](../docs/evidence/POWERTRAIN-ROLLING-001.md); tests include `direct_rate.*` and `dynamic_(fuel\|config\|recording\|cli\|session).*`. |
| Constant grade | Legacy/extended accept assumed rise/run `--road-grade`, default 0, range ±0.30; nonzero grade rejects steering, crosswind and mapped aero. Dynamic remains flat. Geometry, gravity, normal loads, potential energy and record identities follow [ROAD_GRADE_MODEL](../docs/ROAD_GRADE_MODEL.md). Source support does not establish current runtime or climbing validation. |
| Records / reports | CSV exports include manifests; typed replay recomputes and compares (normalized max difference ≤1e-6), which establishes only the tested reproducibility scope. Report/paired comparisons preserve their schema/model limits; see [REQ-022](../docs/requirements/REQ-022.md) and [REQ-023](../docs/requirements/REQ-023.md). |
| Visualization | Procedural original body shells, shared internal structure, airflow glyphs and wind-tunnel smoke are illustrations. Local imported pressure is not full-vehicle real-time downforce or CFD. Engine heat is not fuel chemistry; spatial contact geometry remains unresolved. Do not download manufacturer CAD or replace baseline physics with visual styling. |
| Design studies | `preview` launches no solver. `road-load` reads checked native records and writes JSON or offline HTML. Imported browser records and teaching displays have separate contracts. The [RD72 pilot](https://github.com/leopold1989/indigit-cat/issues/117) used all 24 authorized calls. Preserve its records and do not rerun it. |

Non-monotone refinement at piecewise torque/power transitions and synthetic refinement at roundoff remain explicitly UNVALIDATED. The full prior implementation notes and examples are preserved in the [pre-organization contract](../docs/archive/2026-10-18/original/.github/copilot-instructions.md); current model documents govern their applicable scope.

## Architecture boundaries

- Keep the C++ domain independent of Qt, VTK, Chrono, storage formats and OS APIs. The application owns experiment lifecycle; adapters integrate external libraries; entry points assemble dependencies.
- Desktop and headless execution share the simulation application layer. UI consumes immutable snapshots and sends commands; it never owns mutable solver state.
- Separate interactive reduced dynamics, high-fidelity multibody solving, offline CFD and recorded-state replay. Do not equate modes or infer scientific accuracy from rendering quality.
- CFD produces validated, versioned aerodynamic maps for dynamics. Do not run CFD inside a physics step or imply transient two-way coupling.

## Physical and data conventions

- Internal quantities use SI. World/body coordinates are right-handed, Z up; body X forward, Y left. Serialized attitude is body-to-world quaternion `[w,x,y,z]`.
- Every force/moment has a frame, application/reference point and unit. Convert third-party conventions in adapters. Gravity, contact, suspension and tire forces each have one owner and are applied once.
- Physics time is independent of render time. Trial/rejected solver steps must not commit fuel, charge or accumulated energy twice.
- Display buffers may discard obsolete snapshots; scientific recording applies backpressure or fails explicitly, never silently discards samples.
- Scientific runs freeze configuration and reject unauthorized out-of-domain models. Exploratory changes require timestamped events and visible validity warnings.
- Persist model/backend versions, parameter provenance, units, frames, solver settings, seeds, hashes and validation status with every experiment.
- Provenance is exactly `official_spec`, `measured`, `calibrated`, `estimated` or `assumed`, independent of validation status. Missing values stay missing; do not fabricate manufacturer data or infer a full model from acceleration or a single drag coefficient.
- Missing calibration and failed computation never become plausible defaults. Separate execution completion from scientific validation; preserve all frozen thresholds and documented limitations.

## Native agent routing

- Prefer repository-native profiles over the installed OMO port. Do not invoke OpenCode-only category tools, continuation loops or stale plugin roles.
- Record the objective, assignee or role, input, owned paths, acceptance checks and deliverables in the issue. Leave model names and versions out of issue requirements. When requested, record observed model and effort in the execution receipt, using `unknown` for unavailable metadata.
- Complete small tasks directly. Delegate only substantial independent scopes with concrete ownership, evidence and stopping conditions; do not duplicate exploration or create nested delegation chains. Multiple cpp-implementer instances may write concurrently only when each owns a disjoint file set in an isolated worktree; shared files and generated outputs are serialized by one named owner.
- Check the actual runtime and permissions before delegation. Do not add unverified subagent settings. Archived instructions and closed issues do not grant current execution authority.
- Assign responsibilities, capabilities and access. Leave model selection and reasoning settings to the authorized runtime. Apply [AGENTS §1.2](../AGENTS.md#12-沟通与交接) to every role.
- If the runtime rejects a call, preserve the reason. Never silently switch models or services. Honor the [retired routes and disabled lab](../docs/MODEL_ROUTING.md#4-模型家族与最终把关).

<a id="definition-of-done-independent-review"></a>

## Engineering delivery and scientific claims

Run the applicable acceptance checks. Record the exact revision, changed paths, commands, exits, artifacts, failures and unexecuted steps. Independent review is required only when explicitly requested. Keep analytical comparisons, native replay and code review separate.

If an independent conclusion is explicitly requested, follow [AGENTS §5](../AGENTS.md#5-独立性规则). Supply the actual diff, status and relevant untracked content. Report any shared model family or missing independence. Public accuracy claims and scientific status changes still require applicable evidence. Documentation changes cannot approve a strategy or change acceptance states.
