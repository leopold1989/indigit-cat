# Task 16 front wheel angle A5: independent Hy4 review

Session: 01a1d321-0063-71e0-bf1f-154d63513377; ccs-opencode/hy4 high, verified in Codex turn_context.

- evidence_manifest_sha256: `60e6262866076659d7d4bd9805360e0c51a69285c673d387bb1d2cede64931a1`
- qa_sha256: `4ac906ba1c11577f3009981355c06d4364d0e63dbaf846d282bc633848f94306`

## Terminal response

APPROVE

Blockers: none. No stated success criterion fails.

实际 Hy4 路线：可用且已使用。`lazycodex-gate-reviewer` 固定 `ccs-opencode/hy4` / `high`；线程 `01a1d321-0063-71e0-bf1f-154d63513377` 的 `turn_context` 与 `thread_settings_applied` 均记录该模型和高推理强度。未使用替代模型、代理复核或委派。仅有本地线程设置与角色配置，没有额外 provider 侧运行证书。

复核结果：133 个证据哈希全部通过；从原始 CSV 独立重算复现全部 165 行差值、9 项目标、54 个选定量的最大值、52/58/108 次接受与 4/1/0 次拒绝、21/21 CTest、旧 CLI 重算及跨进程逐字节复算。九个最大值均高于筛查线并下降，无已分辨符号翻转；54 个选定量均低于冻结的 1%，最差 `9.414464612134422e-11`。

Exact scope: Task 16 源计划一行与一条新增实测说明、账本追加一条、source-plan-audit 增加一个指针、新建 `status.json`，以及归档 `hy4-review.md`、`review-verdict.json` 和既有证据文件。不改 `src/`、`tests/`、CMake、求解器设置、冻结门槛或 PRD/ACC/EVD-038。推入远端 main 仍须在批准后重新 `git ls-remote` 确认 `98468249...`，再提交并正常非强制推送。

Caveats: 不宣称全向量收敛、收敛阶或科学验收；0.1% 温度门仍为 `UNRESOLVED/missing/pass=null`；30 个比较列在两档均属舍入或恒定；逐点增大和嵌套控制不能单独隔离步长大小、放置或所有算术误差这些限制均已披露。Patch-specific code-review/manual-QA/notepad 文件缺失，`F2-code-review.json` 只显式记录技能视角与 `test_tautology`；本次直接 `remove-ai-slops` / `programming` 检查补足覆盖，属于 NOTE，不是 blocker。远程推送尚未发生，这是批准后的受控动作。

完整报告：[gate-review.md](/Users/wuray/.codex/worktrees/task16-a5-merge/project/.omo/evidence/macos-task16-a5-front-angle-20261112-gate-review.md)，SHA256 `84d8459e663e1d21bbd93f15e73b406e7df66541fbb4461adf2dd766395906e0`。除该独立报告外，本次复核未写入、提交、推送或重跑仿真。

## Full gate report

# Gate Review: Task 16 front-angle nine-target A5 and bounded remote main delivery

recommendation: APPROVE
blockers: []

Each blocker entry would name `violatedCriterion` and `evidencePointer`; no stated success criterion fails. Confidence is HIGH for the engineering artifacts, the actual Hy4 route, and the bounded pre-push authorization. This is not approval of a 0.1% temperature gate, general thermal accuracy, convergence order, universal full-vector convergence, vehicle validation, or scientific acceptance.

actualModelEffort: `ccs-opencode/hy4` / `high`. Current review thread `01a1d321-0063-71e0-bf1f-154d63513377`; parent session `01a1c837-4170-7cf0-9da5-ef496a2b8281`. `/Users/wuray/.codex/agents/lazycodex-gate-reviewer.toml:4-5` pins `model = "ccs-opencode/hy4"` and `model_reasoning_effort = "high"`. `/Users/wuray/.codex/sessions/2026/11/12/rollout-2026-11-12T20-18-37-01a1d321-0063-71e0-bf1f-154d63513377.jsonl` ordinal 1 records `agent_role=lazycodex-gate-reviewer`, ordinal 5 records `turn_context.model=ccs-opencode/hy4` and `effort=high`, and ordinal 6 records `thread_settings_applied.model=ccs-opencode/hy4`, `model_provider_id=openai`, `reasoning_effort=high`. Hy4 was available and used. No alternate model, nested reviewer, delegate, simulation rerun, CTest rerun, Git write, commit, or push was used by this reviewer. The generic model-switch boilerplate says GPT-5; the actual applied thread settings and installed role definition are Hy4 high.

scientificAcceptance: EXCLUDED.

## Artifact binding and report path

- `omo-agent-toolkit ulw-loop status --json` returned `zsh:1: command not found`; `get_goal` returned `goal=null`; no `.omo/evidence/ulw/...` directory or active `currentAttemptDir` exists in this worktree. The required fallback is `.omo/evidence/<goal>-gate-review.md`, using the task-specific label `macos-task16-a5-front-angle-20261112` and this file.
- `E = .omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-front-angle-20261112`.
- Reproduced supplied pins: `E/qa.md` = `4ac906ba1c11577f3009981355c06d4364d0e63dbaf846d282bc633848f94306`; `E/artifacts.sha256` = `60e6262866076659d7d4bd9805360e0c51a69285c673d387bb1d2cede64931a1`.
- `sha256sum -c artifacts.sha256` from `E` verified all 133 pinned artifacts. `policy.sha256` verified `docs/PRD.md`, `docs/ACCEPTANCE_CONDITIONS.md`, `docs/design/DES-062.md`, `docs/evidence/EVD-038.md`, and `docs/requirements/REQ-038.md` from the repository root. `frozen-inputs.sha256`, `recompute.sha256`, and `binaries.sha256` were checked from their correct roots and pass.
- `E/tested-base.txt` is `98468249cc685c8d3dbfc00112f68437bdc71db8` and tree `e18ccdbb6fe314d0b7de9ff5fe9bbe8b66f39c0e`. `git rev-parse HEAD HEAD^{tree}` matches both. `git status --short --branch` is a clean detached HEAD, `git diff --stat` is empty, and local `refs/remotes/origin/main` is the same base commit.
- The only file written by this gate reviewer is this mandated report. No source plan, ledger, evidence receipt, product code, test, commit, merge, push, or simulation state was changed.

## originalIntent

Continue Task 16 by investigating the two remaining front wheel-angle channels. First check whether the previous nonmonotonic differences came from output rounding or step alignment. Then choose an assumed EV case capable of resolving front-angle discretization error, run `h`, `h/2`, `h/4` on macOS with the same numeric initial state and public sampling grid, and recheck the prior seven targets. Obtain a Hy4 high review, update the source plan and ledger from measured facts, keep the frozen 1% last-two-level threshold unchanged, keep the 0.1% temperature gate unapproved, avoid scientific acceptance claims, and deliver the bounded result to remote `main`.

## desiredOutcome

A terminal APPROVE/REJECT with blockers, exact scope, and actual Hy4 route; durable conservative evidence; a Task 16 `[~]` source-plan row with an added measured-evidence bullet while preserving prior rows; one appended ledger event and one audit pointer; no production code, test, tolerance, or frozen-document change; a clean detached candidate based on `98468249cc685c8d3dbfc00112f68437bdc71db8`; and a normal non-force push to remote `main` after rechecking that the remote still sits at that base.

## userOutcomeReview

The shipped artifact under review is the pinned evidence bundle plus the bounded writeback plan, not a completed remote push. Remote delivery is still at the expected pre-approval state. The prior case is reproduced byte-for-byte, the new formal case is independently recomputable from raw CSVs, all nine requested maxima resolve and decrease above their predeclared diagnostic floors, all 54 selected quantities remain below the frozen 1% bound, and the caveats are explicit. `/private/tmp/task16-angle.dSoaKt/writeback.py` is scoped to one Task 16 row and bullet, one ledger append, one audit pointer, and `E/status.json`; it asserts the pinned manifest, report hash, exact Hy4 verdict schema, clean base/tree, prior-row preservation, 36 task marks, and unchanged `21/15/0` counts. No stated criterion fails.

### Prior diagnosis

- `prior-control/previous.sha256` and `prior-control/replayed.sha256` contain the same seven hashes as the prior raw `macos-task16-a5-coupled-20261112/H` CSVs. The scratch replay at `/private/tmp/task16-angle.dSoaKt/prior-replay/*.csv` was also hashed and matches byte-for-byte. `prior-control/prior-recompute.txt` records seven byte-identical files.
- `prior-control/prior-angle-audit.json` puts both adjacent-pair angle maxima at exactly `0.008 s` on the same public grid. Coarse/fine differences are `1513-1901` ULP and `5.91-7.43` times the `32 ULP at 1 rad` floor (`7.105427357601002e-15 rad`). The fine pair grows by `1.063264221158966%` for FL and `0.8592200925313875%` for FR. `9/12/24` accepted and `1/0/0` rejected steps reach 8 ms; the only exactly shared internal endpoint is the public `0.008 s` endpoint. This rules out a simple public-grid interpolation artifact but does not prove output rounding alone.
- `prior-control/nested-diagnostic.command.json` runs variant `8`; the diff between the prior `joint_probe.cpp` and `control_probe.cpp` shows that variant `8` changes only nominal internal initial/max steps to `.00025/divisor` while variant `0` retains the old physical inputs. `aligned-mesh.json` verifies `64/128/256` accepted steps, zero rejections, and maximum time rounding `3.469446951953614e-18 s`. `prior-control/comparison-summary.json` has zero nonmonotonic maxima and no 1% exceedance; `prior-control/differences.csv` puts fine-pair angle maxima at `6.938893903907228e-16` and `3.0531133177191805e-16` rad, both below the floor and marked roundoff-only. This shows sensitivity to internal step sizing and placement; it does not isolate size from placement or all accumulated arithmetic error.

### Formal case, pilots, and regressions

- `case.json` freezes the assumed EV case, external front torque `700/570 N*m` with `21 ms` sin-squared duration, initial front spins `20.4/20.6 rad/s`, pitch rate `0.22 rad/s`, public grid `0/4/8/12/16 ms`, nominal caps `.004/.002/.001 s`, divisors `1/2/4`, unchanged 1% limit, `UNRESOLVED/missing/pass=null` temperature gate, and `EXCLUDED` science. `joint_probe.cpp:92-100` contains the fixed selected inputs; no production code changed.
- Eight pilot variants were declared separately. Direct aggregation from `pilots/p0..p7/target-signal.json` and `comparison-summary.json` shows `p6` is the only variant with all nine targets resolved and decreasing, zero resolved sign reversals, zero nonmonotonic maximum flags, and zero 1% exceedances. `p6` has the lowest worst selected scaled difference, `9.41e-11`. `p6` comparison/difference/target files have the same hashes as the formal `H` summaries; `pilots/p6/pilot-6.command.json` and `formal.command.json` use separate runs.
- Read-only reconstruction from `H/actual-step-history.csv` reproduced `52/58/108` accepted trials, `4/1/0` embedded-error rejections, maximum accepted steps `0.00039915426454129683 / 0.0003008028424436823 / 0.00015040142122184114 s`, and the `trace-summary.json` fields exactly. These adaptive meshes do not establish an exact geometric ratio or convergence order.
- `ctest.xml` has `tests="21"` and `failures="0"`; `regressions.stdout.log` ends with `100% tests passed, 0 tests failed out of 21`. `legacy-replay.stdout.log` reports `hash_matches=1`, `structure_matches=1`, and `max_normalized_difference=0`. `recompute.txt` and `recompute.sha256` show all seven formal run artifacts byte-identical in a separate process.

### Nine target reconstruction

Direct recomputation from `H/h.csv`, `h2.csv`, and `h4.csv` reproduced every field in `H/target-signal.json`, including all sample differences and floors, with zero mismatches. `fine/floor` is the fine-pair maximum divided by its predeclared diagnostic floor.

| Target | max h-h2 | max h2-h4 | fine/floor | pointwise fine larger |
|---|---:|---:|---:|---|
| normal_fl_N | 3.21961124428e-10 | 2.0008883439e-10 | 1.1264 | 0.004 |
| normal_fr_N | 3.10592440655e-10 | 2.66481947619e-10 | 1.50016 | 0.008 |
| normal_rl_N | 4.1063685785e-10 | 3.00133251585e-10 | 1.6896 | none |
| normal_rr_N | 4.44288161816e-10 | 2.99678504234e-10 | 1.68704 | none |
| mechanical_delta_energy_J | 1.30239641294e-09 | 7.1304384619e-10 | 3.0625 | 0.004 |
| soc | 3.96849220152e-13 | 2.47024622979e-13 | 34.765625 | 0.004 |
| temperature_K | 2.36559571931e-09 | 1.48133949551e-09 | 814.375 | 0.004 |
| wheel_angle_fl_rad | 7.29971638691e-14 | 4.28823643261e-14 | 6.03515625 | 0.004,0.008 |
| wheel_angle_fr_rad | 5.91748872125e-14 | 3.49442697001e-14 | 4.91796875 | 0.004,0.008 |

All nine are `both_resolved_and_decreasing=true` and have empty `resolved_sign_reversal_s`. Pointwise fine-pair increases are disclosed. The maxima are above the screening floor, not a universal whole-vector proof.

### All 54 selected max summaries

Direct recomputation reproduced all 165 rows of `H/differences.csv` with zero mismatches using the declared formula `abs(coarse-fine)/max(abs(fine),1 SI)`. There are 55 compared columns: 54 selected quantities plus diagnostic `temperature_rise_K`, which is excluded from the frozen 1% decision. The fine pair has zero selected columns above `0.01`; worst is `thermal_boundary_J` at `9.414464612134422e-11` at `0.004 s`. `nonmonotonic_max_absolute_differences` is empty after the 32-ULP screen. Seven raw fine maxima exceed coarse maxima, but every one is roundoff-screened and therefore not a flagged max increase. Exactly 30 of the 55 comparison columns are roundoff-only or invariant on both adjacent pairs.

| Component | max abs h-h2 | max abs h2-h4 | max scaled h2-h4 | roundoff | raw direction |
|---|---:|---:|---:|---|---|
| soc | 3.96849220152e-13 | 2.47024622979e-13 | 2.47024622979e-13 | no | down-or-equal |
| temperature_K | 2.36559571931e-09 | 1.48133949551e-09 | 4.86870581259e-12 | no | down-or-equal |
| charge_C | 2.46233589074e-13 | 1.53155266247e-13 | 1.53155266247e-13 | no | down-or-equal |
| dc_net_J | 2.6645352591e-14 | 2.84217094304e-14 | 2.42467185226e-15 | yes | up |
| dc_draw_J | 2.6645352591e-14 | 2.84217094304e-14 | 2.42467185226e-15 | yes | up |
| dc_return_J | 0 | 0 | 0 | yes | down-or-equal |
| ohmic_J | 2.95256041838e-11 | 1.83604798032e-11 | 1.83604798032e-11 | no | down-or-equal |
| thermal_boundary_J | 2.84159114017e-08 | 1.7794377527e-08 | 9.41446461213e-11 | no | down-or-equal |
| heat_powertrain-source_J | 2.6645352591e-15 | 4.4408920985e-15 | 1.46081976924e-15 | yes | up |
| heat_transmission_J | 2.22044604925e-15 | 2.10942374679e-15 | 2.10942374679e-15 | yes | down-or-equal |
| heat_battery-ohmic_J | 2.95256041838e-11 | 1.83604798032e-11 | 1.83604798032e-11 | no | down-or-equal |
| x_m | 1.11022302463e-16 | 1.66533453694e-16 | 1.66533453694e-16 | yes | up |
| y_m | 8.47963525443e-21 | 8.51168850317e-22 | 8.51168850317e-22 | yes | down-or-equal |
| yaw_rad | 6.67589017378e-18 | 1.71021246007e-18 | 1.71021246007e-18 | yes | down-or-equal |
| z_s_m | 3.33066907388e-16 | 2.22044604925e-16 | 2.22044604925e-16 | yes | down-or-equal |
| roll_rad | 1.34044618264e-19 | 1.72141248556e-19 | 1.72141248556e-19 | yes | up |
| pitch_rad | 1.26417973312e-16 | 1.79543879764e-16 | 1.79543879764e-16 | yes | up |
| z_u_fl_m | 1.60982338571e-15 | 9.99200722163e-16 | 9.99200722163e-16 | yes | down-or-equal |
| z_u_fr_m | 1.55431223448e-15 | 1.33226762955e-15 | 1.33226762955e-15 | yes | down-or-equal |
| z_u_rl_m | 2.05391259556e-15 | 1.49880108324e-15 | 1.49880108324e-15 | yes | down-or-equal |
| z_u_rr_m | 2.22044604925e-15 | 1.49880108324e-15 | 1.49880108324e-15 | yes | down-or-equal |
| wheel_angle_fl_rad | 7.29971638691e-14 | 4.28823643261e-14 | 4.28823643261e-14 | no | down-or-equal |
| wheel_angle_fr_rad | 5.91748872125e-14 | 3.49442697001e-14 | 3.49442697001e-14 | no | down-or-equal |
| wheel_angle_rl_rad | 5.55111512313e-16 | 4.99600361081e-16 | 4.99600361081e-16 | yes | down-or-equal |
| wheel_angle_rr_rad | 3.05311331772e-16 | 4.4408920985e-16 | 4.4408920985e-16 | yes | up |
| vx_mps | 2.04281036531e-14 | 1.24344978758e-14 | 1.94007913971e-15 | yes | down-or-equal |
| vy_mps | 1.03424708093e-18 | 1.52366668832e-19 | 1.52366668832e-19 | yes | down-or-equal |
| yaw_radps | 7.0924779179e-16 | 4.09808092409e-16 | 4.09808092409e-16 | yes | down-or-equal |
| vz_s_mps | 2.23692592227e-15 | 1.34788014083e-15 | 1.34788014083e-15 | yes | down-or-equal |
| roll_radps | 6.53221221011e-17 | 5.36106210559e-17 | 5.36106210559e-17 | yes | down-or-equal |
| pitch_radps | 2.65620858642e-14 | 1.61259894327e-14 | 1.61259894327e-14 | no | down-or-equal |
| vz_u_fl_mps | 1.06845088332e-13 | 6.40598685209e-14 | 6.40598685209e-14 | no | down-or-equal |
| vz_u_fr_mps | 1.10259024133e-13 | 5.97577543004e-14 | 5.97577543004e-14 | no | down-or-equal |
| vz_u_rl_mps | 1.26038068871e-13 | 7.98805466218e-14 | 7.98805466218e-14 | no | down-or-equal |
| vz_u_rr_mps | 1.21569421196e-13 | 7.75490782701e-14 | 7.75490782701e-14 | no | down-or-equal |
| wheel_spin_fl_radps | 1.80691017704e-11 | 9.32587340685e-12 | 4.17405762643e-13 | no | down-or-equal |
| wheel_spin_fr_radps | 1.47579726217e-11 | 7.59925455895e-12 | 3.43985484594e-13 | no | down-or-equal |
| wheel_spin_rl_radps | 1.7763568394e-14 | 1.42108547152e-14 | 7.09080054219e-16 | yes | down-or-equal |
| wheel_spin_rr_radps | 2.84217094304e-14 | 2.13162820728e-14 | 1.06361862513e-15 | yes | down-or-equal |
| drive_J | 1.2667271676e-09 | 7.32057969799e-10 | 1.02466436608e-11 | no | down-or-equal |
| aero_J | 0 | 0 | 0 | yes | down-or-equal |
| road_tangent_J | 0 | 0 | 0 | yes | down-or-equal |
| slip_J | 2.89714918722e-11 | 1.59792179488e-11 | 1.13365428156e-11 | no | down-or-equal |
| brake_J | 0 | 0 | 0 | yes | down-or-equal |
| steer_J | 0 | 0 | 0 | yes | down-or-equal |
| road_normal_J | 0 | 0 | 0 | yes | down-or-equal |
| suspension_J | 4.17976764311e-12 | 2.2000179456e-12 | 4.25956210811e-13 | no | down-or-equal |
| radial_J | 0 | 0 | 0 | yes | down-or-equal |
| absolute_external_J | 1.2667271676e-09 | 7.32057969799e-10 | 1.02466436608e-11 | no | down-or-equal |
| normal_fl_N | 3.21961124428e-10 | 2.0008883439e-10 | 5.70850845853e-14 | no | down-or-equal |
| normal_fr_N | 3.10592440655e-10 | 2.66481947619e-10 | 7.60268387468e-14 | no | down-or-equal |
| normal_rl_N | 4.1063685785e-10 | 3.00133251585e-10 | 1.29869526959e-13 | no | down-or-equal |
| normal_rr_N | 4.44288161816e-10 | 2.99678504234e-10 | 1.29672706439e-13 | no | down-or-equal |
| mechanical_delta_energy_J | 1.30239641294e-09 | 7.1304384619e-10 | 1.24809923171e-11 | no | down-or-equal |

## Criteria trace

| ID | Criterion | Finding | evidencePointer |
|---|---|---|---|
| SC1 | Prior nonmonotonic difference checked for rounding or step alignment without overclaiming causality | PASS | `E/prior-control/previous.sha256`, `E/prior-control/replayed.sha256`, `E/prior-control/prior-angle-audit.json`, `E/prior-roundoff.json`, `E/prior-control/aligned-mesh.json`, `E/prior-control/nested-diagnostic.command.json` |
| SC2 | Separate pilot selection; assumed EV case with same numeric initial state, public grid, and real `h/h2/h4` refinement on macOS; prior seven rechecked | PASS | `E/case.json`, `E/joint_probe.cpp`, `E/pilots/*`, `E/H/h.csv`, `E/H/h2.csv`, `E/H/h4.csv`, `E/H/actual-step-history.csv`, `E/toolchain.txt` |
| SC3 | Nine maxima resolve and decrease above floors; no resolved sign flips; pointwise increases disclosed; all 54 selected quantities below unchanged 1%; no full-vector/order/science claim | PASS | `E/H/target-signal.json`, `E/H/differences.csv`, `E/H/comparison-summary.json`, `E/qa.md`, direct reconstruction above |
| SC4 | 0.1% temperature gate stays `UNRESOLVED/missing/pass=null`; 1% threshold not relaxed; frozen docs unchanged; science `EXCLUDED` | PASS | `E/case.json`, `E/policy.sha256`, `docs/ACCEPTANCE_CONDITIONS.md:91`, `docs/PRD.md:197`, `docs/evidence/EVD-038.md:53,68-72`, `E/ctest.xml` |
| SC5 | Actual accepted/rejected trials, 21/21 regressions, exact legacy replay, and byte-identical repeat | PASS | `E/H/trace-summary.json`, `E/ctest.xml`, `E/regressions.stdout.log`, `E/legacy-replay.stdout.log`, `E/recompute.txt`, `E/recompute.sha256` |
| SC6 | Hy4 high route, no alternate model or delegate | PASS | role TOML and current session rollout ordinals 1, 5, 6 cited above |
| SC7 | Scoped source plan, ledger, audit pointer, and status/evidence updates from measured facts; previous rows preserved; no code | PASS as authorization, pending post-approval execution | `/private/tmp/task16-angle.dSoaKt/writeback.py`, `.omo/plans/automotive-prototype-design-20261023.md:366-379`, `.omo/ulw-execute/ledger.jsonl` last line, `.omo/evidence/remaining-prototype-tasks-20261111/source-plan-audit/status.json` |
| SC8 | Clean detached candidate at base; normal non-force push to remote `main` after verifying remote still at base | PASS as planned route, pending post-approval execution | `E/tested-base.txt`, `git rev-parse HEAD HEAD^{tree}`, `git status --short --branch`, `git show-ref refs/remotes/origin/main`, task brief |
| SC9 | Skill-perspective check, direct overfit/slop pass, and code-review coverage | PASS with NOTE | `remove-ai-slops/SKILL.md`, `programming/SKILL.md`, `programming/references/testing/README.md`, `junk-classes.md`, `F2-code-review.json:20-25,43`, direct pass below |

## directSkillPass

- Loaded `omo:remove-ai-slops` and `omo:programming` in full, plus the programming testing authoring gate and junk-class table. Applied their criteria directly; report coverage did not replace this pass.
- Candidate diff is empty (`git diff --stat`), no production code, test, or manifest is changed, and no new test declaration exists. Therefore there are no excessive or useless added tests, deletion-only tests, tests that merely verify a requested removal, tautological tests, deletion certificates, cannot-fail assertions, mock echoes, source greps, copied inventories, capability restatements, input transcripts, implementation mirrors, test-only production seams, unnecessary production extraction, parsing, or normalization in the shipped delta.
- The evidence-only Python scripts use independent raw CSV oracles, predeclared floors, exact hash checks, and explicit typed rejection paths. `writeback.py`'s `digest`, `load`, and `git` helpers are used multiple times in a standalone evidence script, not production code. `compare_joint.py`'s metadata set and `SCALE=1` implement the frozen comparison contract, not an ad hoc post-run normalization. `target-signal.py` derives floors from pinned prior-roundoff data and raw CSV values, not from the output being classified. No `.only`, `.skip`, fixed sleep, self-comparison, or lower-bound cardinality appeared in the reviewed evidence scripts.
- `programming` findings that create maintenance burden, false confidence, or scope drift: none in the candidate. No mutation proof was run because this review is read-only and no tests or simulations were rerun.
- Code-review report coverage: `F2-code-review.json:20-25` explicitly records `remove_ai_slops: consulted`, `programming: consulted`, and `high_confidence_violation: false`; `:43` records `test_tautology`. That report belongs to an earlier base/head and does not enumerate every overfit/slop class. No patch-specific `code-review.md`, `manual-qa.md`, review verdict, Hy4 report, status, or notepad exists in `E`; `E/qa.md` is the manual QA matrix and `F3-manual-qa.json` is an older F3 artifact. The evidence directory was read before deciding. The direct pass supplies the missing patch-specific coverage, so incomplete report enumeration is a NOTE, not a blocker.

## Adversarial classes

- Misleading success: disproved by all 133 manifest checks, raw-CSV reconstruction, actual trial history, command receipts, and explicit roundoff/nonmonotonic disclosures.
- Stale state: base commit/tree, clean detached HEAD, local `origin/main`, frozen-document hashes, and the last ledger hash were checked from live artifacts.
- Acceptance inflation: 1% remains frozen, 0.1% temperature remains unresolved, science remains excluded, and `RUN_NINE_TARGETS_RESOLVED_FULL_VECTOR_LIMITED` withholds universal full-vector convergence and convergence order.
- Scope drift: `writeback.py` changes one row plus one bullet, appends one ledger entry, adds one audit key and one status file. It asserts invertibility and unchanged task counts. No `src/`, `include/`, `adapters/`, `tests/`, `CMakeLists.txt`, `tools/`, or frozen `docs/` write occurs.
- Model substitution: actual applied thread settings are Hy4 high. No delegate or alternate model was used.
- Dirty worktree/force push: candidate is clean; `.gitignore:22` ignores `/.omo/`, so ignored evidence requires exact force-add, but no blanket add or force push is proposed. The post-approval push must be ordinary `HEAD:refs/heads/main` after a fresh remote check.

## Exact scope and post-approval route

1. Archive this terminal report as `E/hy4-review.md` and create `E/review-verdict.json` with `model=ccs-opencode/hy4`, `effort=high`, `verdict=APPROVE`, `blockers=[]`, `joint_thermal_A5=RUN_NINE_TARGETS_RESOLVED_FULL_VECTOR_LIMITED`, exact `temperature_gate`, `scientific_acceptance=EXCLUDED`, `report_sha256` of the archived report, `evidence_manifest_sha256=60e6262866076659d7d4bd9805360e0c51a69285c673d387bb1d2cede64931a1`, and `qa_sha256=4ac906ba1c11577f3009981355c06d4364d0e63dbaf846d282bc633848f94306`.
2. On the clean detached base, run the bounded `writeback.py` with `E`. It asserts base/tree, clean tracked state, all three hash manifests, review fields, nine resolved targets, no 1% exceedance, no nonmonotonic flags, 30 roundoff/invariant columns, prior ledger event/hash, and 36 task marks with `21/15/0` counts.
3. Add only `E/hy4-review.md`, `E/review-verdict.json`, `E/status.json`, the pinned evidence files, the changed source plan, appended ledger, and audit pointer. Keep previous rows and other evidence intact. Do not edit product code, tests, solver settings, or frozen thresholds.
4. Recheck `git ls-remote origin refs/heads/main` equals `98468249cc685c8d3dbfc00112f68437bdc71db8`; commit the detached candidate; push normally without force; verify the resulting remote SHA.

## checkedArtifactPaths

- All 133 files pinned by `E/artifacts.sha256`, especially `E/qa.md`, `E/case.json`, `E/prior-roundoff.json`, `E/joint_probe.cpp`, `E/joint_trace.inc`, `E/compare_joint.py`, `E/target-signal.py`, `E/verify_trace.py`, `E/compile-probe.py`, `E/receipt.py`, all `E/H/*` raw CSV/JSON files, all `E/pilots/p0..p7/*`, all `E/prior-control/*`, `E/ctest.xml`, `E/regressions.stdout.log`, `E/legacy-replay.stdout.log`, `E/repeat.command.json`, `E/recompute.txt`, `E/recompute.sha256`, `E/binaries.sha256`, `E/frozen-inputs.sha256`, `E/policy.sha256`, `E/tested-base.txt`, and `E/toolchain.txt`.
- Prior raw case: `.omo/evidence/remaining-prototype-tasks-20261111/macos-task16-a5-coupled-20261112/H/*`, with replay hashes compared to `/private/tmp/task16-angle.dSoaKt/prior-replay/*.csv`.
- Plans, audits, and reports: `.omo/plans/automotive-prototype-design-20261023.md`, `.omo/plans/remaining-prototype-tasks-20261111.md`, `.omo/ulw-execute/ledger.jsonl`, `.omo/evidence/remaining-prototype-tasks-20261111/source-plan-audit/status.json`, `.omo/evidence/remaining-prototype-tasks-20261111/F2-code-review.json`, `.omo/evidence/remaining-prototype-tasks-20261111/F3-manual-qa.json`, `.omo/evidence/macos-task16-a5-coupled-20261112-gate-review.md`, and `.omo/notepads/prototype-product-ten-rounds-20261023.md` (stale and unrelated to this goal).
- Frozen docs: `docs/PRD.md`, `docs/ACCEPTANCE_CONDITIONS.md`, `docs/design/DES-062.md`, `docs/evidence/EVD-038.md`, and `docs/requirements/REQ-038.md`.
- Writeback and route: `/private/tmp/task16-angle.dSoaKt/writeback.py`, `/Users/wuray/.codex/agents/lazycodex-gate-reviewer.toml`, current Codex rollout JSONL, `git status`, `git show-ref`, and `git rev-parse`.
- Skills: `/Users/wuray/.codex/plugins/cache/sisyphuslabs/omo/5.1.69/skills/remove-ai-slops/SKILL.md`, `/Users/wuray/.codex/plugins/cache/sisyphuslabs/omo/5.1.69/skills/programming/SKILL.md`, and `programming/references/testing/{README.md,junk-classes.md}`.

## exactEvidenceGaps

1. No ULW loop plan, `currentAttemptDir`, active goal ID, or task-specific notepad path exists; `omo-agent-toolkit` is unavailable and `get_goal` is null. The fallback report path is used. Input gap, not a stated-criterion failure.
2. `E/hy4-review.md`, `E/review-verdict.json`, `E/status.json`, a patch-specific code-review report, a patch-specific manual-QA file, and a task-specific notepad are absent. `E/qa.md` is the QA matrix. These are intended post-approval artifacts, not current-state proof.
3. `E/artifacts.sha256` currently has the supplied SHA `60e626...` and pins 133 files; it does not pin the future Hy4 report, verdict, or status files. If the manifest is changed to include them, its SHA changes and `review-verdict.json` must bind that final SHA. If it remains unchanged, bind the supplied SHA and retain separate review/verdict/status hashes.
4. `writeback.py` requires `evidence_manifest_sha256` and `report_sha256` exactly; it does not itself assert `qa_sha256`, although the verdict should still record it for consistency with the supplied pin and prior workflow.
5. The source plan row/bullet, audit pointer, ledger append, and `status.json` are not yet applied. Dry-run inspection confirms the old row occurs once, the transform is invertible, 36 task marks stay `21/15/0`, and the last ledger hash matches the live source plan. These are post-approval scoped writes.
6. Remote push has not occurred. Local `refs/remotes/origin/main` is the named base, but a fresh `git ls-remote`, commit, normal non-force push, and remote SHA verification remain after approval.
7. No provider-side Hy4 runtime certificate exists beyond applied Codex thread settings and the installed role configuration.
8. No simulations, CTests, or mutation proofs were rerun by this reviewer; numerical conclusions come from raw-artifact reconstruction, checksum checks, and read-only Git inspection.

Terminal verdict: APPROVE.
