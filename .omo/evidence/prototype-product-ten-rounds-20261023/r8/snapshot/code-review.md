# R8A immutable report snapshot: scoped engineering review

SPEC: PASS (R8A library increment only)
QUALITY: Approved
codeQualityStatus: CLEAR
recommendation: APPROVE
blockers: []

Same-family development review only: **未经独立复核**. Science remains UNVALIDATED. Full R8 / REQ-039.8 is **not approved or complete** by this verdict. Prior round verdicts were not carried forward.

## Exact candidate and scope

- Worktree: `C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat`.
- Base: `47638a65f53a726b96627188e679cadd90e5be9f`.
- Candidate: `e2446bba2ad8f40d20918c50c4c852629da805bf`.
- Tree: `9ae7eb61da235ae228c1860a3663d9d57745872c`.
- Direct HEAD/tree checks matched. Reviewed the complete actual four-file diff: report_snapshot.py, report_data.py, test_report_snapshot.py and README.md; 403 additions. Range whitespace check exited 0.
- Read both R8A briefs, the complete final task-8a-report.md, REQ-039.8 and referenced final/root evidence. No UI behavior was inferred from library evidence.
- Actual `git status --short`: modified `.omo/notepads/prototype-product-ten-rounds-20261023.md`; untracked `docs/evidence/EVD-030.md`. These are excluded owner/user files and were preserved.

## Findings by severity

- CRITICAL: none established.
- HIGH: none established.
- MEDIUM: none established.
- LOW: none requiring action.

## SPEC review

The snapshot includes frozen definition and reconstructed plan, the original inspected index/hash, R5 target/candidate evaluation, R6 group/scenario comparisons, every explicitly declared R7 sensitivity and separate provenance/status records. Absence of targets/groups/objectives/sensitivity is retained rather than turned into success. Data is represented by frozen/slotted dataclasses and immutable nested tuples, not mutable parsed dictionaries.

Section composition uses the same CaseRecord set. Target/objective/sensitivity evidence refers to the original metric objects; comparison receives the corresponding per-case feasibility. There is no call to independent archive-facing evaluate/compare/sensitivity routines that would mix reread snapshots. The final inspection is compared with the original index and never substituted into one section. Definition identity/bytes and consumed execution/build source bindings are checked.

Invalid native records reject the snapshot, including hash mismatch, unknown native schema and refreshed-hash semantic defects. Legitimate missing, partial or failed records remain describable as incomplete/unknown without filling values or promoting feasibility/fronts/slopes. EV capability remains inapplicable/null. Metric.row remains the zero-based data row, not a physical CSV line.

Historical provenance strings are bounded text; there is no external-path dereference, URL activation or command execution. Execution, integrity, reproduction, science, independence and commercial state are separate. Commercial stays not_assessed; analyzed sensitivity does not upgrade numerical robustness. The deterministic JSON data representation is checked against 16 MiB before returning, while existing input/CSV/study budgets remain in force. The library creates/seals no files and launches no native processes.

## QUALITY and skill-perspective review

Applied the retained, fully read `programming`/Python and `remove-ai-slops` instructions to this fresh diff. No actionable violation of either perspective was identified. Project stdlib/unittest/StudyError constraints override third-party defaults. The small report-data and composition modules reuse established calculation seams rather than add a rendering framework or alter R4–R7 behavior. Local section orchestration is justified by the explicit single-index requirement and narrow no-refactor scope.

Tests exercise meaningful output and failure boundaries: shared object/hash bindings, frozen status data, absent declarations, all declared sensitivities, missing/failed/accepted-prefix cases, EV capability, hash/schema/semantic rejection, actual source changes during composition, cached-data non-authority, opaque historical text and output-size rejection. Change-window injection modifies real files rather than merely asserting inspection call counts. The size test lowers the same production cap to exercise rejection; it is not evidence of maximum-scale performance.

No deletion-only tests, prose pins or tautological behavior oracle were identified. Synthetic definition envelopes are explicitly software fixtures, not retroactively claimed native pre-run evidence. Separate retained-native drivers supply real archive composition evidence. Resource ownership remains in existing read helpers and TemporaryDirectory fixtures; no new process/service lifecycle is introduced.

## Evidence inspected and independently verified

Paths below are relative to this report directory.

- `final-source-hashes.json`: independently recomputed all 13 hashes; every value matched current bytes. All four product hashes agree with `final-verification.json` tested-source bindings. The receipt fixes the exact candidate/tree separately from native compilation provenance.
- `final-verification.json`: 10/10 targeted in 5.468 seconds; 127/127 full Python in 43.344 seconds; Ruff exit 0 and programming audit exit 0 over 50 files. Actual outputs were inspected; no redundant regression run was performed.
- `implementer-red.json`: ten missing-feature failures before implementation. `final-cleanup-and-bindings.json` before/after structures are equal. Positive/negative driver receipts are included in the independently verified hash set.
- Read the command and raw successful result of `root-library-driver-final.json`. It checks definition/plan/index identities, common index hashes, direct metric-object lineage in targets/fronts/sensitivity, and raw native last-speed values, zero-based rows, columns/frames and CSV hashes. There are 23 present native observations plus one explicit missing record across retained legacy, EV, missing-baseline and no-sensitivity studies.
- Root negative copies reject CSV/hash mismatch and unknown schema with StudyError; no snapshot is returned. Missing-baseline data remains incomplete, with unknown target and unavailable responses; no-sensitivity data stays no_declarations. Scientific/independent/commercial statuses remain unvalidated/not_independently_reviewed/not_assessed.
- Independently compared `root-before-expanded.json` and `root-after.json`: their measurement result objects are identical, including stdout, for all six trees (41 files/7 directories each). The before receipt additionally contains a stage label, so whole wrapper equality is not the purity criterion. `root-purity.json` accurately summarizes the matching measurements.
- Initial root driver assumed flat speed/frame on an uphill CSV. Its failure/diagnostic and corrected grade mapping are retained; only the checker changed. This is not counted as a product regression or browser proof.

## Declined-to-judge / remaining coverage

- **Full R8 completion:** not judged. This commit contains no HTML renderer, report CLI, exclusive output publication, styling or browser behavior. Library/JSON evidence cannot satisfy the full REQ-039.8 surface acceptance.
- **UI/security delivery contracts:** HTML escaping, inert hostile text, controlled local links, offline resources, no-overwrite behavior and actual Vessel layout/script/network QA remain required in later R8 work. Opaque strings being safe as data here is not proof that a future renderer handles them safely.
- **User-dependent design/coverage choices:** not resolved by this review. The report increment does not authorize assumptions about style or browser coverage.
- **Maximum-scale/hostile filesystem:** no maximum-size performance certification, transaction locking or external authenticity of unsigned archives. Stability checks reject observed changes but do not freeze the filesystem against a hostile concurrent actor.
- **Scientific/independent validation:** not judged or closed. No new C++ build, CTest, native replay or physical validation occurred. Original extended StepExhaustion remains unresolved; numerical reproduction stays not_checked and sensitivity robustness undetermined.
- **Unavailable tooling:** basedpyright/JSON LSP and a dedicated security scan were not run or installed. Source review and existing test/driver receipts are the engineering evidence available here.

Reviewer actions were read-only inspection and hashing plus this report. No product/status/loop/index edit, new probe, native/browser action, nested delegation, dependency install, commit, push or unrelated cleanup. Stop condition for this scoped R8A review is satisfied; full R8 remains open.
