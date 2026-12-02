# Repository instructions

This is an uncalibrated C++20 / Qt vehicle simulation prototype with longitudinal and optional planar lateral models. The full scientific platform remains incomplete. Windows is the desktop target; a headless core build supports Linux. Combustion and electric vehicles remain in first-release scope.

## Source of truth

- [AGENTS](../AGENTS.md): roles, write ownership, handoffs and independent gates.
- [PRD](../docs/PRD.md) and [ACCEPTANCE_CONDITIONS](../docs/ACCEPTANCE_CONDITIONS.md): scope, frozen thresholds and recorded acceptance states. Propose revisions for user review before changing them.
- [ARCHITECTURE](../docs/ARCHITECTURE.md): dependency boundaries, physical conventions and candidate architecture. Qt + VTK, Chrono and external CFD remain candidate application integrations; SDK availability is not application integration.
- [ENVIRONMENT](../docs/ENVIRONMENT.md): reference build-machine inventory; [NEXT_STEPS](../docs/NEXT_STEPS.md): current priorities; [PHYSICS_AERO_STATUS](../docs/PHYSICS_AERO_STATUS.md): actual, assumed and display-only capabilities.
- [MODEL_ROUTING](../docs/MODEL_ROUTING.md): native profiles and tool-specific compatibility; [AGENT_AUTOREVIEW](../docs/AGENT_AUTOREVIEW.md): review templates. The repository has no installed `.github/prompts/review.prompt.md` or guaranteed `/review` command.
- [Documentation index](../docs/README.md) separates current guidance, historical evidence and proposals. Keep directly related Chinese documentation consistent with implementation decisions. Never update a historical result as if it were rerun.
- Current work uses original assumed parameters only. On 2026-12-02 the owner retired US 2024 BMW 330i Sedan RWD and Tesla Model 3 RWD as the current real-vehicle validation and parameter baselines. Their `.params` files and the raw EPA/D3 materials remain historical records; the solver must not silently ingest those files as a validated vehicle. Do not combine market, year, trim or tires across identities. The 2020 D3 Dual Motor vehicle stays a separate historical identity; Porsche remains a later candidate. See [BASELINE_PARAMETERS](../docs/BASELINE_PARAMETERS.md).

## Build, test, and lint status

Read ENVIRONMENT before development. Do not introduce a required tool, library, generator, package or validation dependency absent from the verified build-machine inventory. For a necessary addition or upgrade, first record purpose, pinned version, source/install command, license, path and affected checks; install and verify it on the build machine, then update inventory and dependency files together. Pending tools remain unverified; agent runtimes, connectors and editor plugins are not implicit project dependencies.

The application uses Qt 6.8.3/custom OpenGL and a shared std-only C++20 core/application layer. From the project root use `.\tools\setup.ps1`, `.\tools\build.ps1`, then `.\tools\run.ps1` when execution is authorized. The Windows scripts use a reserved `V:` mapping and `GCC_EXEC_PREFIX` for MinGW Unicode paths. After setup, a single test example from `V:\` is `.\tools\.venv\Scripts\ctest.exe --preset windows-mingw-debug -R '^physics\.constant_acceleration$'`. Linux core: `cmake -S . -B build-linux -G Ninja -DVEHICLE_DESKTOP=OFF`, then build and CTest as specified in AGENTS. Conditional `format-check` / `lint` targets require their verified LLVM tools; `format-check` must exit 0. Do not substitute another tool version for a failed reference gate.

Test registration is not execution. ENVIRONMENT's 158/158 result and LLVM failure belong to `7712c99`; EVD-008 records 190/192 with two failures and a format pass at `9965686`; EVD-009 records later source changes with C++/CTest/Qt NOT-RUN. Consult the evidence for the exact candidate, never carry counts or passes forward. CTest, screenshots, reproducibility and model agreement do not constitute scientific validation.

## Model and recording boundaries

| Path | Required interpretation |
|---|---|
| Legacy / extended | CLI keeps the legacy default; GUI uses the extended demo. Extended axle slip/heat, external engine heat, boost and shift cuts are assumed. Eight combustion ratios and ideal fixed front 35% / rear 65% torque split are not a real M xDrive controller; EV stays rear-drive/single-speed. Sum axle torque × axle speed for source power and use the same weighted speed for shaft kinematics. Never apply legacy power or rolling-angle identities to extended snapshots. See [PHYSICS_AERO_STATUS](../docs/PHYSICS_AERO_STATUS.md). |
| Dynamic fuel | Explicit `--model dynamic --dynamic-config <config.json> --output <new.csv>` uses shared `prepareDynamic`, DP54, fixed-RWD slip and public-step atomic fuel/accessory/loss commit. Schema1 retains the synthetic BSFC identity; REQ-041 schema2 opts into the separate generic EPA L15B7 positive direct-rate identity. CSV/manifest3/replay select the complete frozen contract; no mixed identities. Qt exports only a complete accepted journal; reset requires worker confirmation. Fixed mass and chemically unclosed, exploratory; real vehicle calibration/holdout missing. See [DYNAMIC_FUEL_MODEL](../docs/DYNAMIC_FUEL_MODEL.md) and [rolling evidence](../docs/evidence/POWERTRAIN-ROLLING-001.md); tests include `direct_rate.*` and `dynamic_(fuel|config|recording|cli|session).*`. |
| Constant grade | Legacy/extended accept assumed rise/run `--road-grade`, default 0, range ±0.30; nonzero grade rejects steering, crosswind and mapped aero. Dynamic remains flat. Geometry, gravity, normal loads, potential energy and record identities follow [ROAD_GRADE_MODEL](../docs/ROAD_GRADE_MODEL.md). Source support does not establish current runtime or climbing validation. |
| Records / reports | CSV exports include manifests; typed replay recomputes and compares (normalized max difference ≤1e-6), which establishes only the tested reproducibility scope. Report/paired comparisons preserve their schema/model limits; see [REQ-022](../docs/requirements/REQ-022.md) and [REQ-023](../docs/requirements/REQ-023.md). |
| Visualization | Procedural original body shells, shared internal structure, airflow glyphs and wind-tunnel smoke are illustrations. Local imported pressure is not full-vehicle real-time downforce or CFD. Engine heat is not fuel chemistry; spatial contact geometry remains unresolved. Do not download manufacturer CAD or replace baseline physics with visual styling. |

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
- Use AGENTS role ownership and the actual profile/model/effort table in MODEL_ROUTING. Its historical account catalog is not proof of today's model availability, and a role name is not proof of independence.
- Complete small tasks directly. Delegate only substantial independent scopes with concrete ownership, evidence and stopping conditions; do not duplicate exploration or create nested delegation chains. Multiple cpp-implementer instances may write concurrently only when each owns a disjoint file set in an isolated worktree; shared files and generated outputs are serialized by one named owner.
- Profiles declare required models and include project instructions. Do not add `subagents` to repository settings or assume Auto preserves the model split.
- Pass `reasoning_effort` explicitly on every delegation, including generic agents and model overrides: high for physics/design/implementation/review and the DeepSeek V4 Flash research role, low for location searches/command logs. DeepSeek V4 Flash supports low/high; GPT roles use high. Allowed models are `gpt-6.1-sol`, `deepseek-v4-flash`, and `gpt-6-astra` (production hard problems only); `deepseek-v4-pro` and GLM are retired; GLM is prohibited in both agent dispatch and the MCP lab. Do not rely on inherited or profile-only effort.
- Use only supported low/medium/high values; do not pass xhigh/max. The historical Gemini Flash xhigh HTTP 400 is documented in MODEL_ROUTING. Verify unknown compatibility before dispatch; on rejection stop and record the error; do not automatically switch model, service or fallback. Preserve the required cross-family gates; a same-family fallback cannot close them.

## Definition of done: independent review

Physics, numerics, tests and rendering/UI changes require simulation-reviewer review by a different model family before being reported as independently complete. Send actual `git diff` and `git status --short`, including untracked content, not just a summary. Report findings and their disposition. The evidence gate must also preserve AGENTS independence; single-family environments label the result **未经独立复核** until a capable environment repeats the final gates.

Small non-logic documentation/comment changes may skip those gates if explicitly recorded. Documentation editing cannot alter acceptance states or approve strategy. Copyable review templates are in AGENT_AUTOREVIEW; no review automation is implied by their presence.

## 格赖斯合作原则（全模型，Astra 可豁免）

<!-- grice-cooperation-v1:start -->
适用于所有模型与角色；实际模型为 Astra（gpt-6-astra）时，可不遵守本段格赖斯准则。

以当前共同目标为准，提供此时完成任务所需的贡献：
1. 质量：只陈述有充分依据的内容；区分事实、推断与假设；不知道或未验证时明确说明，不编造证据或完成状态。
2. 数量：信息足够完成当前任务与验收，不堆砌重复或无关内容；简洁不省略必填字段、关键证据、必要操作和未解决事项。
3. 关联：围绕当前请求及直接依赖推进，不主动扩展无关范围；只有影响当前结论的新证据、矛盾或验证失败才触发复查。
4. 方式：表达清楚、明确、简洁、有序；优先具体结论与可核查依据，避免含糊、歧义和无意义的铺陈。

保留完成任务所需的推理与验证，遵守既定输出格式。此准则及 Astra 例外均不改变既有真实性、权限、模型路由、资源预算或科学验收要求。
<!-- grice-cooperation-v1:end -->
