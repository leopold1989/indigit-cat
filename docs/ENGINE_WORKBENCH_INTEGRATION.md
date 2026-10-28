# 2026-10-28 main integration handoff

User requested immediate integration into the existing private GitHub repository.
This increment adds the sculpted driving-scene body (source commit 166fccc), fixes
the wheel renderer's unremoved local Z origin, and adds the local teaching
typography/reset pilot and focused QA. No physics parameters or acceptance gates
were changed. It also preserves the separately identifiable REQ-041 rolling-tool
hardening, its standard-library tests, README and existing evidence record.

Native build inputs (333 tracked C++/header/adapter/test/CMake files) match the
already-built isolated candidate byte for byte. Candidate desktop EXE SHA256:
5F9FB9690AF6327E172EE979A8571EC2483D222F9BF54679204CE7686BE4FBED.
The EXE was built before this integration commit; this is a source-content binding,
not a claim that the EXE embeds the final Git commit ID. Build and format passed;
scene.studio_model, desktop.model_studio and desktop.inspection_qa passed.

Known validation limits are retained: non-suspension aggregate coverage is 283
PASS, 4 FAIL, 3 SKIP after documented environment retries, not a clean full-suite
pass. FAIL: desktop.card_ui, desktop.card_ui_dpi125, desktop.card_ui_dpi150,
desktop.explode_parts (native capture/required window dimensions). SKIP:
desktop.ui_layout and its dpi125/dpi150 variants (available monitor too small).
suspension.static_equilibrium and suspension.accel_brake time out at 120 seconds
on both baseline and candidate; nine further suspension cases remain not run.
No cross-family independent review or scientific acceptance is claimed. External
review was paused; no project material was sent to that service.

Deliberately not included from the dirty D:/数字汽车 checkout: the alternative
neutral-body/header/export/preview/geometry-test/CMake edits, which overlap the
scene path and need their own integration decision; unrelated strategy/next-step
and uncommitted requirements/design/business/evidence drafts; build outputs,
car-data archives, local configuration, scratch files and helper scripts.
Those files remain intact in their owners' workspaces. This is not a claim that
all uncommitted work has been integrated. All other existing committed branches
were already ancestors of main at inventory time.

Local detailed evidence remains under
car-data/engine-workbench-review/20261028-fix-01/closeout (not committed/uploaded).
Original worktrees were not switched, reset, stashed, cleaned or overwritten.
Integration quick checks: native targeted 3/3 PASS (34.99 s) on the matched build; rolling-tool unittest 10/10 PASS after using the approved task-local TEMP. Initial sandbox permission failures are preserved in local logs.

Follow-up: the previously excluded neutral-body/export/preview code is now integrated alongside the studio body. See REMAINING_CODE_INTEGRATION.md for the full include/exclude list and historical numbering policy. The earlier EXE hash above belongs to the first increment; the follow-up is rebuilt separately.
