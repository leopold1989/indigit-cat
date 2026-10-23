# R3 scoped code review

SPEC: FAIL.
QUALITY: Changes requested.
codeQualityStatus: BLOCK
recommendation: REQUEST_CHANGES
blockers: [R3-H1: bind each successful result artifact to the corresponding hashed original invocation.]

Candidate: 0de9de85637679a74f50f8959c6023d80fbe9bd4; tree d7de2dd234e4093ab943085860c739338520c6e7.
Base: cd6c524284702384cf58f324718b8a2d88f0a643.
2026-10-23. Same-family development review only: 未经独立复核; scientific UNVALIDATED.

## Strengths

The seven-file delta stays in the assigned optional tooling scope. process.py:71 owns a direct Popen handle, drains bounded log prefixes and kill/waits on timeout/cancellation without selecting arbitrary PIDs. execution.py:37 publishes exclusively, preserves partial outputs and reserves replay calls separately. result_types.py:18 supplies immutable consumer records. README accurately limits completed to execution/output presence and describes trusted single-process and measured storage-limit assumptions.

## Findings

### CRITICAL

None.

### HIGH

**R3-H1 — Original invocation and successful result are not linked.**
tools/design_study/build_receipt.py:148 records only phase and argv from the hashed original invocation; :164 checks argv equality, then :166 independently accepts the command's result path/hash and success fields. It never uses the original entry's result reference.

The supplied original artifact .omo/evidence/prototype-product-ten-rounds-20261023/baseline-invocations.json explicitly assigns build to baselineBuild.json and configure to baselineConfigure.json. Replacing only commands[build].result with the real configure result's path/hash is accepted by load_build_receipt. All actual Git/source/artifact/tool/solver checks still execute; neither the original invocation artifact nor the native binary is changed.

This allows an accidentally mixed or substituted receipt to certify a successful build using a successful configure result, defeating the task's required actual-build evidence association. This finding does not require hostile-executable assumptions or signed supply-chain attestation. A local consistency checker should reject the contradiction already present in its two inputs.

Required fix: preserve and validate the original phase's result reference; resolve it under an explicit documented convention and require the supplied result artifact to be that result (with its expected hash where available), then inspect its success. Reject missing/mismatched phase-result association. Add a behavior regression that keeps real valid metadata but swaps build/configure results; it must fail before output creation. Keep installed byte-identical solver support.

### MEDIUM

None.

### LOW

None.

## Focused reproduction

Executed once from C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat with C:/Python312/python.exe and PYTHONDONTWRITEBYTECODE=1. Only the top-level receipt's parsed input is mutated in memory; other read_json calls use the original implementation. No product file or stored evidence was changed; no solver was invoked.

```python
import json
from pathlib import Path
from unittest.mock import patch
from tools.design_study import build_receipt as b

path = Path('.omo/evidence/prototype-product-ten-rounds-20261023/r3/build-receipt.json')
original = b.read_json
raw = original(path)
raw['commands'][1]['result'] = dict(raw['commands'][0]['result'])
with patch.object(b, 'read_json',
                  side_effect=lambda p: raw if p == path else original(p)):
    identity = b.load_build_receipt(
        path, Path('build/ten-rounds-baseline/vehicle_cli.exe').resolve())
print(json.dumps({
    'probe': 'build-result-replaced-with-configure-result',
    'accepted': True,
    'source_commit': identity.source_commit,
    'substituted_result': raw['commands'][1]['result']['path'],
}))
```

Observed exit 0; stdout:
```json
{"probe":"build-result-replaced-with-configure-result","accepted":true,"source_commit":"64b096ecff7ff7f79b0549c781a0a4fd67de9eb5","substituted_result":"C:/Users/leiwu/.codex/worktrees/72c1/indigit-cat/.omo/evidence/prototype-product-ten-rounds-20261023/baselineConfigure.json"}
```

## Spec, quality, security and ownership assessment

- Spec: requested command, files, reservations, native execution, existing-output protection and common failure handling are implemented. R3-H1 prevents approval of the build-proof criterion.
- Quality: explicit typed receipts and narrow boundary catches are appropriate. The new association parser has a missing semantic link, rather than a need for another broad validation layer.
- Security: reviewed direct argv execution, environment allowlist, fixed Git argument construction and nonexecution of receipt command data. No network/shell runtime was added. No arbitrary-program sandbox or descendant cleanup is claimed.
- Ownership: directory and file creation are exclusive; process cleanup targets the exact owned child. Historical receipts are preserved. Disk/CSV limits are polling detection-and-stop limits, not hard quotas, as documented.
- Focused outside-diff check: inspected planning.py because execution directory names are case IDs and identical options could otherwise collide. make_plan includes candidate_id and scenario_id in the case identity, so this suspected collision was not a finding.
- No nested delegation, product edits, fixes or broad test reruns occurred.

## Skill-perspective check

Applied previously loaded programming/SKILL.md, its Python README and remove-ai-slops/SKILL.md from C:/Users/leiwu/.codex/plugins/cache/sisyphuslabs/omo/5.1.41/skills. Explicit Python standard-library constraints override their third-party defaults.

No deletion-only/removal-pinning, prompt-prose, tautological or production-constant-only tests were identified. Tests exercise actual process behavior or clearly labeled fake solver outputs; fake tests do not constitute native proof. No new Any/cast/ignore escape hatch or unnecessary extraction/normalization was found. Build receipt parsing is required at this boundary, not gratuitous validation. R3-H1 violates the programming perspective's boundary-contract correctness: individually valid fragments are accepted despite inconsistent association. No separate slop/needless-complexity finding warrants MEDIUM.

## Evidence inspected

Reviewed task-3-brief.md, task-3-report.md and the entire review-cd6c524..0de9de8.diff package. The existing repository contract, environment and model-routing instructions remain applicable.

Evidence root: .omo/evidence/prototype-product-ten-rounds-20261023/r3/.

- root-qa.md, root-happy.json: candidate-bound real CLI exits 0, four completed native cases, each exit 0/reaped true; four rows each and flat/grade legacy identities. Native source stays 64b096ecff7ff7f79b0549c781a0a4fd67de9eb5, not Python HEAD.
- root-failure.json: existing output exits 1/output_io; independently compared all 29 before/after file records, equal.
- final-verification.json: 47 tests OK in 10.685 s, unchanged_after true. Independently hashed all seven current files against product_sha256: all match.
- root-regression.json: inspected recorded 266/266 CTest result (69.87 s), format exit 0 and audit records. These are existing execution artifacts, not reruns by this reviewer.
- final-native-observations.json, final-installed-copy.json: original solver and installed copy runs; installed run exit 0, four started cases, installed solver path retained.
- final-process-faults.json and final-cleanup.json: timeout/cancellation/nonzero/log-limit fixture receipts and cleanup record; native/fault evidence is explicitly separated.
- final-cli-timeout.json: timeout, zero started invocations, four not_started cases with replay reservations preserved.
- red.txt: eight initial tests/nine failures. red-slow-storage.txt: concrete late-spawn failure before the second deadline check.
- Actual original invocation recovery artifact and build-receipt.json were inspected for R3-H1.

## Working tree and residuals

Actual git status --short --untracked-files=all:

```text
 M .omo/notepads/prototype-product-ten-rounds-20261023.md
?? docs/evidence/EVD-030.md
```

These files are outside the delta and were untouched. Notepad: .omo/notepads/prototype-product-ten-rounds-20261023.md.

Strict type checking remains NOT-RUN. This review does not verify full recording integrity/replay (R4), portable archive verification, scientific accuracy, hostile-process confinement or parent-crash recovery. No independently new C++ build is claimed. Subsequent archive verification must not dereference the stored absolute build paths. Push remains controller-owned.

Report routing: controller confirmed the worktree has no reviewer loop state and requested this task-local artifact. No loop was created/reset. This report supersedes no R2 verdict and applies only to the candidate above.
