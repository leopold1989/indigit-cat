# TASK-006 implementation and evidence ledger

Baseline: origin/main `b86f4ce`; claim: `68cc746` on codex/tasks.
Executor: LEIWU / Codex (GPT). No provider, solver or subagent execution.
Scope: tools/mcp_lab and tests/mcp_lab only. Scientific status unvalidated;
未经独立复核. TASK-007 test layering is outside this task.

## Plan and contract decisions

Apply test-driven-development, systematic-debugging, writing-plans and
executing-plans inline, as authorized by the heartbeat. This ledger lives
inside the task write scope instead of the skills' default docs directory.

1. R2/R4: guard_schema.py remains the single control vocabulary. Deny actual
   hosted tool call types and the additional_tools key at every extension
   depth, while allowing ordinary prose. Preserve the existing guard-wire
   negative assertions. Add tests before the fix, record RED then GREEN.
2. R1/R3: schedule_gate.py binds receipts to a freshly prepared generation
   and pending operation ID. Replay returns the original acceptance result
   without changing any gate/epoch. Stale or different operations cannot
   overwrite pause/uninstall. Fixture receipts record simulation only.
   Imported host receipts require the complete desired object, target thread,
   host version and matching host operation identity; retain their original
   bytes/hash. Query distinguishes fixture/imported evidence from independently
   verified native evidence (which this offline task cannot supply).
3. R5: work_limits.py requires fixture_sealed for fixture origins and settled
   for live origins, retaining case/input/run/campaign/batch/role/stage and
   ledger settlement bindings. Pure SQLite tests synthesize ledger records;
   no external dispatch occurs. Reject unknown/dispatched/mismatched origins.
4. R6: dynamic challenge items explicitly select frozen templateId d1 or d2;
   never infer one from parameters. Existing non-dynamic challenges retain
   their mode-powertrain mapping. Update generated schema, fixtures and wire
   conversion consistently; add real parse/seal/expansion tests.
5. Run affected offline tests, then the whole unittest suite. Keep raw RED
   evidence and report every remaining failing method and dependency limit.
   Review actual diff/status and push only codex/result-TASK-006. Mark the
   task done only if all task acceptance conditions are met.

Review focus: replay across generations and actions; cross-automation receipts;
missing host identity; nested tool objects in terminal output; live receipts
without settlement; wrong dynamic template/mode and wire schema compatibility.

## Execution

- Queue refreshed without discarding modifications; TASK-002 untouched.
- Result worktree created separately and pull --rebase origin main returned
  'Already up to date'. Python 3.12.6 runtime installation uses the existing
  requirements-win-cp312.lock with --require-hashes in an ignored local venv.

## Delivered changes and commits

| Finding | Commit | Regression evidence |
|---|---|---|
| R1, R3 | `4a74744` | test_task006_schedule.py: identical byte replay, pause/uninstall, pending operation/generation, automation/thread mismatch, complete desired identity, original receipt bytes, fixture isolation and unverified import disclosure |
| R2, R4 | `3311691` | test_task006_guard.py: 22 tool call/output/approval types, nested dict/list depths 0/1/8/32, added/done and created/in_progress/completed boundaries; complete transcripts; additional_tools key and type; ordinary prose remains allowed |
| R5 | `eb91fd7` | test_task006_work.py: actual Store.submit admission for settled A/B synthetic live calls and fixture_sealed fixture calls; reject unknown/dispatched, wrong backend/role/stage/batch/campaign, empty call list, absent settlement and changed receipt hash |
| R6 | `ad9346f` | test_task006_dynamic.py: d1 and d2 through actual domain parse, hashed parsed.json seals and expansion; reject missing/mismatched dynamic template; wire conversion and legacy/extended compatibility |

The final evidence commit also moves one R1 assertion after the replay
comparison so baseline RED demonstrates the replay defect before checking the
new epochId return field. No test or negative assertion was deleted. The
existing R4 guard-wire negative test is unchanged. The existing schedule fixture
test now explicitly **denies** hostApplied/registered and asserts fixture basis
and verified=false, as R3 requires. Existing native wire version assertions
remain exact assertions, updated for the explicit contract revision.

Wire version is now model-wire-nullable-3 / model-wire-to-domain-2. Challenge
templateId is required in strict wire JSON; null maps to domain omission for
non-dynamic modes, whereas dynamic domain input requires explicit d1/d2. New
schemas/prompts do not retroactively update an existing frozen candidate;
fresh campaign freezing and native integration verification remain necessary.
Schedule receipts similarly require a fresh prepare generation and returned
operationId. Imported host receipts are local evidence with verified=false,
not proof that this task queried or changed a real automation host.

## Actual verification (2026-10-22, Windows / LEIWU)

All commands ran in the dedicated result worktree. `PY` below denotes
`./experiments/mcp-lab-runtime/.venv/Scripts/python.exe` (Python 3.12.6).

| Command | Exit | Actual result / artifact |
|---|---:|---|
| git fetch origin, queue fast-forward, claim commit/push | 0 | Claim `68cc746`; no reset/clean/force-push; no changes to TASK-002 |
| git pull --rebase origin main | 0 | Already up to date; baseline `b86f4ce` |
| PY -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes --no-cache-dir --timeout 15 --retries 0 --progress-bar off -r tools/mcp_lab/requirements-win-cp312.lock | 0 | 29 existing locked packages installed in worktree venv after normal native approval escalation; host packages/configuration unchanged |
| PY -m pip check | 0 | No broken requirements found |
| PY tests/mcp_lab/task006_baseline.py | 1 | 20 test methods against immutable baseline: 326 failure and 6 error records including subtests; raw red-baseline-python312.txt.gz retained |
| targeted unittest suite listed below | 0 | 45 methods, 0 failures/errors; green-offline-python312.txt |
| PY tests/mcp_lab/task006_verify.py | 1 | 166 methods attempted: 163 pass, 3 dependency failures, 0 errors/skips; broad-offline-python312.txt and broad-offline-summary.json |
| git diff --check | 0 | No whitespace errors at verification time |

The initial sandboxed dependency install stalled and was stopped; the bounded
retry exited 1 with files.pythonhosted.org ReadTimeoutError. The same locked
install succeeded after normal command escalation. No protection was disabled.
Earlier Python 3.14.3 diagnostic RED/GREEN logs are also retained under
task006_evidence; these are **not** the reference-runtime result. The initial
3.14 discovery includes two import problems (wrong parse_sse test import,
incompatible preinstalled MCP); those were resolved before the 3.12 baseline
and final checks. The baseline script extracts only committed tools/mcp_lab
into a TemporaryDirectory and runs the new tests there; it never checks out,
resets or edits the result worktree.

Raw failing unittest logs contain trailing spaces emitted by unittest itself.
The staged whitespace check first exited 2 on those logs. They are stored as
lossless .txt.gz files rather than trimming the evidence; red-archive-hashes.json
records the original and compressed SHA256 values. No failure output was edited.

Exact targeted invocation (PowerShell):

```powershell
$env:PYTHONPATH = "$PWD;$PWD/tests/mcp_lab"
./experiments/mcp-lab-runtime/.venv/Scripts/python.exe -c "import unittest; f=open('tests/mcp_lab/task006_evidence/green-offline-python312.txt','w',encoding='utf-8'); result=unittest.TextTestRunner(stream=f,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(['test_task006_dynamic','test_task006_guard','test_task006_schedule','test_task006_work','test_model_wire','test_guard_wire'])); f.close(); print('tests',result.testsRun,'failures',len(result.failures),'errors',len(result.errors)); raise SystemExit(not result.wasSuccessful())"
```

## Unmet validation and handoff

The broader verification failures are retained as failures, not hidden or
converted to passes:

- test_report.ReportTests.test_rebuild_equivalent_facts_and_rejects_missing_or_forged
- test_report_publication.PublicationTests.test_completed_cli_exposes_as_of_report_and_terminal_rebuild
- test_report_publication.PublicationTests.test_resume_cannot_change_frozen_fixture_backend

All three fail at campaign creation with exit=7 / recording_failed because
`build/vehicle_cli.exe` does not exist in this dedicated worktree. No solver
was launched. Another 178 collected methods were NOT-RUN outside the audited
offline inventory; their exact IDs are in broad-offline-summary.json. This
includes the existing CLI-based schedule and native wire integration checks.
No full-suite pass, native-host result, live provider result, CTest/format
result or scientific validation is claimed. Changing global test layering is
TASK-007 and was not performed here.

TASK-006 remains **claimed**, with repairs delivered for review but the full
affected-test acceptance unconfirmed. To close it, provide an approved matching
native CLI inside this dedicated clone/result worktree and run the outstanding
authorized integration checks in a suitable environment; failures must remain
visible until resolved. Do not obtain tools from another agent's worktree or
modify the primary checkout. Provider/solver/host execution needs an applicable
authorization; none was inferred for this heartbeat.

The implementation diff was inspected directly, including the new test bodies
and generated challenge schema. The task explicitly forbids subagents, so no
reviewer/provider was invoked. This is self-review only: **未经独立复核**,
scientific **unvalidated**. The explicit numbered repair task supplies the
implementation requirement; no new REQ/DES/EVD or frozen acceptance/status
document was written outside the task scope. Independent project gates remain
open.
