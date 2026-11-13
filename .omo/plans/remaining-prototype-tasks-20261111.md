# remaining-prototype-tasks-20261111 - Work Plan

## TL;DR (For humans)
<!-- Fill this LAST, after the detailed plan below is written, so it summarizes the REAL plan. -->
<!-- Plain English for a non-engineer: NO file paths, NO todo numbers, NO wave/agent/tool names. -->

**Who this is for and what changes for them:** Prototype designers and the next implementer get a closed record of work already on disk, then the missing electrical, thermal, aero, and session pieces, without a surprise merge to main.

**What you'll get:** Checkbox closure for landed tasks, then new assumed-fixture ports for battery, heat, and aero, then a joint session. Later waves add CLI, studies, Qt, and delivery only after that session exists.

**Why this approach:** Code for tasks 7-13 is already on main, so those boxes close by review, not rewrite. New code starts from the task 14 branch and is not merged until you ask.

**What it will NOT do:** It will not merge to main, will not claim scientific acceptance, and will not add product scope outside the existing 36-task plan.

**Effort:** XL
<!-- Effort is exactly ONE band, never hours/days. Quick = single edit, minutes of agent work; Short = one focused change, a few files; Medium = multi-file feature in one session; Large = several waves, one long session; XL = multi-session or architectural work. A written duration is rewritten to a band. -->
**Risk:** High - later tasks share the mechanical core, and a false checkbox would hide missing evidence.
**Decisions to sanity-check:** Stay off main; close landed boxes by review; implement 15 and 17 in parallel.

Your next move: execution is already authorized by ulw-execute. Full execution detail follows below.

---

> TL;DR (machine): XL / High; close landed boxes, then implement tasks 15-36 from the task14 branch without merging or science claims.

## Scope
### Affected user and ideal state
**Affected user:** A prototype designer comparing power and attitude, and the next implementer who must not rediscover finished work.

| Row | Statement | Reason |
| --- | --- | --- |
| IS-1 | Open checkboxes match reality: landed work is closed only with evidence, missing work is implemented | A stale open box causes repeat work; a false close hides a gap |
| IS-2 | Task 14 remains unmerged until an explicit merge request | The user forbade merging |
| IS-3 | Battery, thermal, and aero ports exist before any CLI or Qt prototype session | Later waves consume the joint session |
| GAP-1 | 33 implementation rows and F1-F4 are open; only tasks 1, 4, and 14 are checked | Counted from the source plan on 2026-11-11 |
| GAP-2 | Tasks 7-13 have sources and tests on main f76472d but unchecked boxes | Landed code is not closed evidence |
| GAP-3 | Tasks 15-36 have no implementation files | New work |
| GAP-4 | Task 14 lives only on codex/prototype-powertrain-task14 | Must be the base, not main |

### Must have
- Base every new commit on codex/prototype-powertrain-task14, currently 84d3249, never on a merge to main.
- Close tasks 7-13 by read-only evidence audit. Do not rewrite their product code unless a failing acceptance test proves a defect.
- Implement tasks 15 and 17 as new files. Task 16 starts only after 15. Task 18 starts only after 15, 16, and 17.
- Keep scientific_acceptance=EXCLUDED. Use assumed fixtures only.
- Agent-executed happy and failure QA for every todo, with evidence under .omo/evidence/remaining-prototype-tasks-20261111/.

### Must NOT have (guardrails, anti-slop, scope boundaries)
- Do not merge, push, or retarget main.
- Do not invent real EPA maps, battery measurements, or scientific acceptance.
- Do not reimplement tasks 7-14.
- Do not edit the source automotive plan except to record a confirmed checkbox after adversarial verify.

## Verification strategy
> Zero human intervention - all verification is agent-executed.
- Test decision: tests-after for new C++ ports; review-only for landed tasks. Framework: existing CTest binaries in the task worktree.
- Evidence: .omo/evidence/remaining-prototype-tasks-20261111/task-<N>/

## Execution strategy
### Parallel execution waves
- Wave 1: todos 1-6. Audits are read-only. Implementation todos 5 and 6 use disjoint new files and separate worktrees.
- Wave 2: todo 7 after 5 lands.
- Wave 3: todo 8 after 5, 6, and 7 land.
- Waves 4-8: todos 9-13 in order.

### Dependency matrix
| Todo | Depends on | Blocks | Can parallelize with |
| --- | --- | --- | --- |
| 1 | none | none | 2, 3, 4, 5, 6 |
| 2 | none | none | 1, 3, 4, 5, 6 |
| 3 | none | none | 1, 2, 4, 5, 6 |
| 4 | none | none | 1, 2, 3, 5, 6 |
| 5 | none on this branch | 7, 8 | 1, 2, 3, 4, 6 |
| 6 | none | 8 | 1, 2, 3, 4, 5 |
| 7 | 5 | 8 | none |
| 8 | 5, 6, 7 | 9 | none |
| 9 | 8 | 10, 11 | none |
| 10 | 9 | 11 | none |
| 11 | 10 | 12 | none |
| 12 | 11 | 13 | none |
| 13 | 12 | none | none |

## Todos
> Implementation + Test = ONE todo. Never separate.
<!-- APPEND TASK BATCHES BELOW THIS LINE WITH edit/apply_patch - never rewrite the headers above. -->

- [x] 1. Close landed catalog and assembly evidence
  - Recommended task executor category: deep-low
  - What to do / Must NOT do: Read-only audit of source-plan tasks 7 and 8 on main f76472d. Write evidence only. Do not edit product code and do not merge.
  - Closes: GAP-2
  - Parallelization: Wave 1 | Blocked by: none | Blocks: none
  - References: include/vehicle/prototype_catalog.hpp; src/prototype_catalog.cpp; tests/prototype_catalog_tests.cpp; include/vehicle/prototype_assembly.hpp; src/prototype_assembly.cpp; tests/prototype_assembly_tests.cpp; .omo/plans/automotive-prototype-design-20261023.md tasks 7-8
  - Acceptance criteria: Evidence file records the exact ctest commands for prototype_catalog and prototype_assembly, their exit codes, and whether each source-plan QA happy and failure case is present. No product diff.
  - QA scenarios: happy = ctest -R '^prototype_catalog\.|^prototype_assembly\.' exit 0; failure = a missing test name is recorded as unmet, not invented. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-1/
  - Commit: Y | docs(evidence): audit landed catalog and assembly

- [x] 2. Close landed layout, constraints, and design-space evidence
  - Recommended task executor category: deep-low
  - What to do / Must NOT do: Read-only audit of source-plan tasks 9, 10, and 11. Do not edit product code and do not merge.
  - Closes: GAP-2
  - Parallelization: Wave 1 | Blocked by: none | Blocks: none
  - References: include/vehicle/prototype_layout.hpp; include/vehicle/prototype_constraints.hpp; include/vehicle/prototype_design_space.hpp; tests/prototype_layout_tests.cpp; tests/prototype_constraints_tests.cpp; tests/prototype_space_tests.cpp
  - Acceptance criteria: Evidence records ctest exit codes for prototype_layout, prototype_constraints, and prototype_space, plus present or missing QA names. No product diff.
  - QA scenarios: happy = those three ctest regexes exit 0; failure = missing selector recorded as unmet. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-2/
  - Commit: Y | docs(evidence): audit landed layout constraints and space

- [x] 3. Close landed definition and dynamics evidence
  - Recommended task executor category: deep-low
  - What to do / Must NOT do: Read-only audit of source-plan tasks 12 and 13. Do not edit product code and do not merge.
  - Closes: GAP-2
  - Parallelization: Wave 1 | Blocked by: none | Blocks: none
  - References: include/vehicle/prototype_definition.hpp; include/vehicle/prototype_dynamics.hpp; tests/prototype_import_tests.cpp; tests/prototype_drive_tests.cpp
  - Acceptance criteria: Evidence records ctest exit codes for prototype_import and prototype_drive.coupled_pitch if registered, and states whether the Mac sequential harness is required. No product diff.
  - QA scenarios: happy = registered prototype_import and prototype_drive tests exit 0; failure = unregistered name recorded as unmet. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-3/
  - Commit: Y | docs(evidence): audit landed definition and dynamics

- [x] 4. Audit open document tasks 2, 3, 5, and 6
  - Recommended task executor category: writing
  - What to do / Must NOT do: Read REQ-038, DES-035, DES-037, DES-038, and EVD-038. Map each to source-plan tasks 2, 3, 5, and 6. Do not edit those docs and do not claim they are accepted.
  - Closes: GAP-1
  - Parallelization: Wave 1 | Blocked by: none | Blocks: none
  - References: docs/requirements/REQ-038.md; docs/design/DES-035.md; docs/design/DES-037.md; docs/design/DES-038.md; docs/evidence/EVD-038.md; .omo/plans/automotive-prototype-design-20261023.md tasks 2, 3, 5, 6
  - Acceptance criteria: Evidence says for each of tasks 2, 3, 5, and 6 whether the planned output file exists and whether an adversarial review file exists. Missing review is unmet, not a pass.
  - QA scenarios: happy = existing file path listed with sha256; failure = absent adversarial-review.json listed as unmet. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-4/
  - Commit: Y | docs(evidence): audit open prototype document tasks

- [x] 5. Implement battery DC, SOC, and limited regen
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan task 15 on a worktree from codex/prototype-powertrain-task14. New files only plus the minimum CMake registration. Assumed fixtures only. Do not merge to main and do not claim science.
  - Closes: GAP-3
  - Parallelization: Wave 1 | Blocked by: none for code, because tasks 12 and 14 are present on the branch | Blocks: 7, 8
  - References: .omo/plans/automotive-prototype-design-20261023.md task 15; docs/design/DES-035.md; include/vehicle/prototype_powertrain.hpp; src/prototype_powertrain.cpp
  - Acceptance criteria: ctest -R '^prototype_electrical\.' exits 0, including energy_cycle and reject_infeasible. Wheel work is not stored as battery DC inventory.
  - QA scenarios: happy = prototype_electrical.energy_cycle exit 0; failure = prototype_electrical.reject_infeasible exit 0 and rejects free energy. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-5/
  - Commit: Y | feat(electrical): integrate battery and regen limits

- [x] 6. Gate prototype aerodynamic wrenches
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan task 17 in a separate worktree from the same branch. Do not edit task 15 files. Assumed fixtures only. Do not merge.
  - Closes: GAP-3
  - Parallelization: Wave 1 | Blocked by: none | Blocks: 8
  - References: .omo/plans/automotive-prototype-design-20261023.md task 17; docs/design/DES-036.md; include/vehicle/prototype_dynamics.hpp
  - Acceptance criteria: ctest -R '^prototype_aero\.' exits 0, including wrench_transform and reject_unconverged.
  - QA scenarios: happy = prototype_aero.wrench_transform exit 0; failure = prototype_aero.reject_unconverged exit 0. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-6/
  - Commit: Y | feat(aero): gate prototype aerodynamic wrenches

- [x] 7. Constrain continuous prototype power
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan task 16 only after todo 5 has landed on the integration branch. Do not invent a 0.1 percent temperature gate.
  - Closes: GAP-3
  - Parallelization: Wave 2 | Blocked by: 5 | Blocks: 8
  - References: .omo/plans/automotive-prototype-design-20261023.md task 16; docs/design/DES-035.md; docs/evidence/EVD-038.md cooling applicability note
  - Acceptance criteria: ctest -R '^prototype_thermal\.' exits 0. Temperature 0.1 percent remains unresolved, not passed.
  - QA scenarios: happy = prototype_thermal.continuous_limit exit 0; failure = prototype_thermal.rollback exit 0. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-7/
  - Commit: Y | feat(thermal): constrain continuous prototype power

- [x] 8. Manage immutable prototype sessions
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan task 18 only after todos 5, 6, and 7 have landed. One joint solver. Do not merge.
  - Closes: GAP-3
  - Parallelization: Wave 3 | Blocked by: 5, 6, 7 | Blocks: 9
  - References: .omo/plans/automotive-prototype-design-20261023.md task 18; include/vehicle/dynamic_application.hpp
  - Acceptance criteria: ctest -R '^prototype_(session|recording)\.' exits 0.
  - QA scenarios: happy = prototype_session.run_replay exit 0; failure = prototype_session.cancel_atomic exit 0. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-8/
  - Commit: Y | feat(application): manage immutable prototype sessions

- [x] 9. Expose prototype CLI and replay
  - Recommended task executor category: unspecified-high
  - What to do / Must NOT do: Implement source-plan task 19 only after todo 8. Do not change legacy CLI meaning.
  - Closes: GAP-3
  - Parallelization: Wave 4 | Blocked by: 8 | Blocks: 10, 11
  - References: .omo/plans/automotive-prototype-design-20261023.md task 19; src/headless.cpp
  - Acceptance criteria: prototype CLI happy and failure commands in the source plan exit as specified.
  - QA scenarios: happy = replay difference <= 1e-6; failure = unknown field leaves old output bytes unchanged. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-9/
  - Commit: Y | feat(cli): expose prototype runs and replay

- [x] 10. Bound multi-scenario prototype studies
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan tasks 20 and 21 only after todo 9. Budget is charged before launch.
  - Closes: GAP-3
  - Parallelization: Wave 5 | Blocked by: 9 | Blocks: 11
  - References: .omo/plans/automotive-prototype-design-20261023.md tasks 20-21
  - Acceptance criteria: ctest -R '^prototype_(study|search)\.' exits 0.
  - QA scenarios: happy = study cases match single runs; failure = budget cancel does not reset counters. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-10/
  - Commit: Y | feat(study): bound prototype studies and search

- [x] 11. Deliver uncertainty, measurement, and report package
  - Recommended task executor category: unspecified-high
  - What to do / Must NOT do: Implement source-plan tasks 22, 23, and 24 only after todo 10. Do not invent confidence intervals from missing covariance.
  - Closes: GAP-3
  - Parallelization: Wave 6 | Blocked by: 10 | Blocks: 12
  - References: .omo/plans/automotive-prototype-design-20261023.md tasks 22-24
  - Acceptance criteria: each source-plan QA command listed in those three tasks exits as specified.
  - QA scenarios: happy = report package replays; failure = missing covariance does not emit a confidence interval. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-11/
  - Commit: Y | feat(report): package uncertainty and next measurement

- [x] 12. Add Qt, teaching, and MCP surfaces
  - Recommended task executor category: visual-engineering
  - What to do / Must NOT do: Implement source-plan tasks 25-29 only after todo 11. Same kernel as CLI. Do not merge.
  - Closes: GAP-3
  - Parallelization: Wave 7 | Blocked by: 11 | Blocks: 13
  - References: .omo/plans/automotive-prototype-design-20261023.md tasks 25-29
  - Acceptance criteria: source-plan QA for tasks 25-29 recorded with exit codes. Qt SDK failure is a harness gap, not a fake pass.
  - QA scenarios: happy = one real Qt or recorded SDK-unavailable receipt; failure = malformed prototype config does not overwrite old output. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-12/
  - Commit: Y | feat(ui): expose prototype design surfaces

- [x] 13. Finish surrogate decision and delivery audit
  - Recommended task executor category: deep-high
  - What to do / Must NOT do: Implement source-plan tasks 30-36 as evidence and gates, not as a scientific acceptance claim. Do not merge.
  - Closes: GAP-1, GAP-3
  - Parallelization: Wave 8 | Blocked by: 12 | Blocks: none
  - References: .omo/plans/automotive-prototype-design-20261023.md tasks 30-36
  - Acceptance criteria: each of tasks 30-36 has an evidence directory stating pass, unmet, or harness-blocked. None says scientific acceptance passed.
  - QA scenarios: happy = one end-to-end assumed ICE and EV scenario exits 0 if the session exists; failure = surrogate without an admission card is rejected. Evidence .omo/evidence/remaining-prototype-tasks-20261111/task-13/
  - Commit: Y | docs(delivery): audit remaining prototype gates

## Final verification wave
> Runs in parallel after ALL todos. ALL must APPROVE. Surface results and wait for the user's explicit okay before declaring complete.
- [~] F1. Plan compliance audit — gap: source-plan status audit completed; tasks 30-36, Qt automation, and rejected document reviews remain visible
- [x] F2. Code quality review
- [~] F3. Real manual QA — gap: ICE/EV assumed CLI and in-process Qt checks passed; external AX, full MCP flow, and deployment remain unmet
- [~] F4. Ideal-state fidelity — gap: ideal state unmet; scientific acceptance excluded

## Commit strategy
- Commit on codex/prototype-powertrain-task14 or a wave branch cut from it.
- Never merge or push to main in this plan.
- Evidence commits are allowed. Product commits use the source-plan commit subjects.

## Success criteria
> One row per IS row. The plan is complete only when every IS row has a delivering todo and a proving QA scenario; F4 checks the delivered behavior against these rows 1:1, and a shortfall becomes new `- [ ] N.` rows, never a note.
| IS | Delivering todo(s) | Proving QA scenario | Evidence |
| --- | --- | --- | --- |
| IS-1 | 1, 2, 3, 4, 13 | audit evidence states pass or unmet, never a false pass | .omo/evidence/remaining-prototype-tasks-20261111/task-1/ |
| IS-2 | 5 | branch base is task14 and main remains f76472d | .omo/evidence/remaining-prototype-tasks-20261111/task-5/ |
| IS-3 | 5, 6, 7, 8 | prototype_electrical, prototype_aero, prototype_thermal, and prototype_session tests exit 0 | .omo/evidence/remaining-prototype-tasks-20261111/task-8/ |
