"""Verify current owned bytes and record the bounded unresolved handoff."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

E = Path(__file__).resolve().parent
ROOT = E.parents[3]
if ROOT != Path.cwd():
    raise RuntimeError('Explicit assigned ROOT required')
P = E / 'source-package'
manifest = json.loads((P / 'manifest.json').read_text(encoding='utf-8'))
for row in manifest['paths']:
    assert hashlib.sha256((ROOT / row['path']).read_bytes()).hexdigest() == row['afterSha256']
    assert hashlib.sha256((P / 'after' / row['path']).read_bytes()).hexdigest() == row['afterSha256']
head = subprocess.run(['rtk', 'git', '--no-optional-locks', 'rev-parse', 'HEAD'], cwd=ROOT,
    capture_output=True, check=True, timeout=10).stdout.decode().strip()
assert head == manifest['baseHead']
status = subprocess.run(['rtk', 'git', '--no-optional-locks', 'status', '--short'], cwd=ROOT,
    capture_output=True, check=True, timeout=10)
(E / 'final-worktree-status.txt').write_bytes(status.stdout)
route = json.loads((E / 'turn-context.raw.json').read_text(encoding='utf-8'))['payload']
assert route['model'] == 'gpt-6.1-sol' and route['effort'] == 'high'
assert os.environ['CODEX_THREAD_ID'] == '01a19e6b-380c-7cb1-af1c-8fa47bf2735a'
gate = json.loads((E / 'source-gate/observations.json').read_text(encoding='utf-8'))
assert gate['status'] == 'UNRESOLVED_CONTRACT' and not gate['sourceReady']
for folder, count in [('final-components', 141), ('writer-dispatch-local', 26)]:
    receipt = json.loads((E / folder / 'invocation.json').read_text(encoding='utf-8'))
    raw = (E / folder / 'stderr.log').read_text(encoding='utf-8')
    assert receipt['exit'] == 0 and f'Ran {count} tests' in raw and '\nOK\n' in raw
    assert 'skipped=' not in raw and '... skipped' not in raw
for case, count in [('happy', 19), ('failure', 40)]:
    receipt = json.loads((E / ('registered-local-' + case) / 'receipt.json').read_text(encoding='utf-8'))
    assert receipt['exit'] == 0 and len(receipt['tests']) == count
    assert all(t['outcome'] == 'passed' and t['assertions'] > 0 for t in receipt['tests'])
for path in ('same-test-red-green/receipt.json', 'package-verification/receipt.json'):
    assert json.loads((E / path).read_text(encoding='utf-8'))['passed']

runtime = {'kind': 'incomplete-current-production-runtime-review', 'runtimeReady': False,
    'environmentApplyReady': False, 'sourceReady': False, 'applied': False,
    'backend': 'fresh DynamicUser + root-private persistent finite ext4 image; no UID1000/tmpfs fallback',
    'registeredPolicyPath': '/etc/vehicle-cfd/runtime-policy.json', 'maintainer': 'UNRESOLVED / unassigned',
    'sourceManifest': 'manifest.json', 'dependencyClosure': '../current-source-closure.json',
    'targetDependencies': 'UNRESOLVED: current interpreter, stdlib/extensions/build source, ELF/NSS and runtime resources not verified',
    'versionSelectionInSource': 'OpenCFD v2606 / package 2606.0~rc2-1; installed current identity UNVERIFIED',
    'productionCase': 'UNRESOLVED: approved case/geometry/config/input/source/capacity identities',
    'ownedObjectTemplates': ['/var/lib/vehicle-cfd-owned/<fresh-runId>',
        '/var/lib/vehicle-cfd-owned/<fresh-runId>/payload.img',
        '/var/lib/vehicle-cfd-owned/<fresh-runId>/payload.fs',
        '/var/lib/vehicle-cfd-owned/<fresh-runId>/controller-root',
        'cfdr2<runId-hex>.slice', 'cfdmgr<runId-hex>.service', 'cfdjob<runId-hex>.service',
        '%LOCALAPPDATA%/vehicle-cfd-offline-service/<runId>'],
    'ownedObjectsCreated': [],
    'allowedStageArgvShape': ['/usr/lib/openfoam/openfoam2606/platforms/linux64GccDPInt32Opt/bin/<blockMesh|checkMesh|simpleFoam>', '-case', '/job/case'],
    'stageHashes': 'UNRESOLVED: no current target capture authorized',
    'rootManagerEntryShape': ['/usr/bin/python3.12', '-I', '-S', '-B',
        '/mnt/c/' + str(ROOT).replace('\\', '/')[3:] + '/tools/cfd/linux_job.py', 'manager', '--job', '<approved-frozen-production-job>'],
    'capacityAndClockFacts': {k: 'UNRESOLVED' for k in ('P', 'N_actual', 'f', 'd', 'blockBytes',
        'C_linux', 'L', 'W', 'mkfsFeatures', 'growthApiClosure', 'allWriterFDs', 'clockError', 'stopProofBound')},
    'rollback': ['pin original run/generation/nonce, boot, PID birth, InvocationID and cgroup inode',
        'stop only rechecked owned members; retain unknown ownership on any missing proof',
        'prove recursive exit and helper/thread/FD/namespace closure; preserve all unique raw/partial/image and charges',
        'ordinary unmount only original mountID; detach only original backing loop after readback',
        'release only owned units/slice after their own empty proofs; revoke only the exact owned registry entry'],
    'forbiddenRollback': ['force/lazy unmount', 'detach-all', 'PID/UID/name sweep', 'recursive chown',
        'delete raw or pending charges', 'shared controller change', 'WSL shutdown'],
    'environmentApplyArgv': None,
    'reason': 'No executable production environment apply/rollback can be frozen while these actual values and contract decisions are unresolved.'}
(P / 'runtime-review.json').write_text(json.dumps(runtime, indent=2) + '\n', encoding='utf-8')
(P / 'README.md').write_text('''# Source increment only

Status: UNRESOLVED_CONTRACT; SOURCE_READY=false; runtimeReady=false.
This is the nine-file source hardening increment, not full Task20 or an environment apply package.
`manifest.json` pins every before/after byte sequence; `review.diff` contains the complete owned diff.
No Task15 file, Git index, branch, main, runtime policy or environment object is written by this package.

The adjacent `source_apply_rollback.py` performs hash-checked source copies only. From the assigned ROOT,
invoke `rtk C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe -X utf8 -B <bundle>/source_apply_rollback.py --root <absolute-source-copy> --mode apply`
or `--mode rollback`. Apply requires every preimage; rollback requires every postimage. Conflicts stop before writes.
The current working ROOT already contains the postimages; no package apply was run against it.
Private-copy verification proved apply, exact rollback, unrelated-file preservation and conflict refusal.
Source replacement is atomic per file, not an all-files crash transaction.

`runtime-review.json` lists the remaining actual production inputs, owner objects and rollback restrictions.
Its templates are deliberately not executable environment commands. No missing value is a fixture measurement.
Authority handoff and live sealing-coordinator cleanup semantics need explicit contract resolution.
Real G2/Task25 evidence, environment authorization, fresh independent review and scientific acceptance remain future.
''', encoding='utf-8')
archive = E / 'source-increment-review-v2.zip'
with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED) as bundle:
    files = sorted(p for p in P.rglob('*') if p.is_file()) + [E / 'source_apply_rollback.py', E / 'current-source-closure.json']
    for path in files:
        bundle.write(path, path.relative_to(E).as_posix())
with zipfile.ZipFile(archive) as bundle:
    assert bundle.testzip() is None
    for path in files:
        assert bundle.read(path.relative_to(E).as_posix()) == path.read_bytes()
    assert bundle.read('current-source-closure.json')
    assert json.loads(bundle.read('source-package/runtime-review.json'))['dependencyClosure'] == '../current-source-closure.json'

remaining_g2 = ['admitted current production case/configuration and source/environment binding',
    'conditional/dynamic imports and resources; exact interpreter/stdlib/extension and builtin/frozen build-source authority',
    'ELF DT_NEEDED/unloaded-extension/NSS closure and pending inventory uncertainty',
    'actual Linux exit/residual evidence; historic unknowns remain unknown; no old grants replayed']
remaining_25 = ['maintainer assignment and new explicit hash/argv-bound environment authorization',
    'protected registry ownership/ACL and fresh actual DynamicUser UID/GID/MainPID/birth/InvocationID/root-FD identity',
    'actual finite image/inode/block/directory limits, all-writer FSIZE/type/growth/FD confinement',
    'aggregate CPU/memory/swap/OOM/log/disk accounting across initialization/manager/native/export/cleanup',
    'original clock/deadline proof; lease detection plus stop and recursive proof within 5s',
    'owned process/thread/FD/namespace closure, retained raw, ordinary owned unmount/detach/release',
    'Windows exclusive writer/alias-free no-replace publication and full flush-chain/crash proof',
    'memory/output/log overrun, bridge death, UID reuse, clock/lease failure, busy cleanup and ENOSPC native scenarios']
claim = {'status': 'UNRESOLVED_CONTRACT', 'fullTask20Done': False, 'sourceReady': False,
    'runtimeReady': False, 'fullTask25Done': False, 'scientificValidation': 'unvalidated',
    'independentReview': 'NOT_RUN; parent-owned fresh permitted reviewer remains required',
    'head': head, 'model': route['model'], 'effort': route['effort'],
    'ownedSourceIncrementVerified': True, 'ownedFiles': manifest['paths'],
    'unresolvedContracts': gate['unresolvedContracts'], 'remainingG2': remaining_g2,
    'remainingTask25': remaining_25,
    'remainingTask20Software': ['public configured start remains guarded',
        'public continue does not publish/execute a checked child; complete cumulative CPU/output chain remains unwired',
        'full original cleanup including disappeared-group all-birth/FD/namespace proof remains unresolved',
        'full seal/authority/active-coordinator handoff and current production dispatch remain unwired'],
    'actualActions': {'openfoamSolverLaunches': 0, 'wslLaunches': 0, 'nativeBuilds': 0,
        'browserLaunches': 0, 'adminOperations': 0, 'installs': 0, 'environmentApplies': 0,
        'networkCalls': 0, 'modelCalls': 0, 'nestedAgents': 0, 'gitWrites': 0},
    'validation': {'sameTestsRED_GREEN': 7, 'componentAndContractTests': 141,
        'additionalLocalWriterAndDispatchTests': 26, 'registeredLocalHappy': 19,
        'registeredLocalFailure': 40, 'sourcePackageScenarios': 3,
        'fullThreeQaHarness': 'NOT_RUN', 'nativeRuntimeProof': 'NOT_RUN',
        'excludedTests': 'Windows symlink-privilege tests and real CTest/build dispatch paths were not invoked; no completion claimed for them'},
    'attempts': {'failedImplementationAttemptsAfterRED': 0,
        'retainedSetupFailures': ['wrong evidence-runner ROOT (baseline/)',
            'Windows long cwd for local Python child (baseline-correct-root/)'],
        'repeatFailureSignature': False, 'deadline': '2026-11-03T02:39:31.191Z'},
    'cleanup': {'ownTemporaryFixtureDirectories': 'removed after copied evidence',
        'localChildJoins': 'captured by component receipts', 'historicNativeResiduals': 'UNKNOWN; not probed',
        'nativeAllClean': False},
    'package': {'path': str(archive), 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        'sourceApplyRollbackVerifiedOnPrivateCopy': True, 'environmentApplyReady': False}}
(E / 'DoneClaim.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
(E / 'SOURCE_READY.json').write_text(json.dumps({'status': claim['status'], 'sourceReady': False,
    'runtimeReady': False, 'fullTask20Done': False, 'doneClaim': str(E / 'DoneClaim.json'),
    'blockingContracts': gate['unresolvedContracts'], 'sourceHashes': manifest['paths']}, indent=2) + '\n', encoding='utf-8')
commands = []
for name in ('final-components', 'writer-dispatch-local'):
    receipt = json.loads((E / name / 'invocation.json').read_text(encoding='utf-8'))
    commands.append({'scenario': name, 'kind': 'actual direct child argv; outer shell used rtk',
                     'argv': receipt['argv'], 'cwd': receipt['cwd'], 'artifact': name + '/invocation.json'})
for script in ('verify_red_green.py', 'run_registered_local.py', 'source_gate.py', 'verify_source_package.py'):
    commands.append({'scenario': script, 'kind': 'exact outer shell invocation',
        'argv': ['rtk', sys.executable, '-X', 'utf8', '-B',
                 '.omo/evidence/three-qt-full/controlled-runtime-completion-20261102T223931Z/' + script],
        'cwd': str(ROOT)})
(E / 'commands.json').write_text(json.dumps(commands, indent=2), encoding='utf-8')
(E / 'EvidenceLedger.md').write_text('''# Evidence ledger

All paths below are relative to this attempt. `commands.json` and each invocation receipt contain the exact argv and explicit assigned ROOT cwd.

| Criterion/scenario | Exact invocation | Binary observable | Captured artifact |
| --- | --- | --- | --- |
| Same seven regression methods against exact before/after source | commands.json: verify_red_green.py; both phase argv are also in receipt | RED nonzero; GREEN zero; same test hash/argv; 7 tests, no skip | same-test-red-green/receipt.json; RED.stderr.log; GREEN.stderr.log |
| Current original-deadline/cumulative slots, zero cap, missing-group unknown, extra seal payload | final-components/invocation.json argv | exit=0; 141 tests; no skip; raw assertions retained | final-components/stderr.log; components/ |
| Fixed adapter dispatch and real local Python output/export pipeline | Same final-components argv | installed-source/version mismatches refuse; real Python children join; required bytes/hash assertions pass; no actual OpenFOAM | final-components/components/test_fresh_outputs*/invocation-*.json; final-components/stderr.log |
| Public missing capability, forged approved JSON and unknown owner | commands.json: run_registered_local.py, failure; each command has exact raw receipt | handler exit=0; 40 assertion-bearing components; actual well-shaped start exit3/solverLaunches0; malformed JSON exit2; unrelated Python child survives cancel | registered-local-failure/receipt.json; command-*.json; components/ |
| Registered local happy components and finite preparation | commands.json: run_registered_local.py, happy | handler exit=0; 19 assertion-bearing components; applyReady/runtimeReady=false | registered-local-happy/receipt.json; prepared-bundle/qa-observations.json |
| Additional local writer/race/no-replace and dispatch refusals | writer-dispatch-local/invocation.json argv | exit=0; 26 tests; no skip; excluded privileged symlink and real CTest paths not invoked | writer-dispatch-local/stderr.log; components/ |
| Protected-reader transport and live coordinator contract probes | commands.json: source_gate.py | decoded JSON refuses; live coordinator receipt refuses; synthetic declared-exited toggle accepts; sourceReady=false | source-gate/observations.json; exact source excerpts; synthetic-inputs/ |
| Reviewable source apply/rollback/conflict | commands.json: verify_source_package.py; exact three child argv in receipt | apply0; rollback0; conflict nonzero before changes; every expected hash and unrelated sentinel preserved | package-verification/receipt.json |
| Current source hashes and archive | finalize_evidence.py; source-package/manifest.json | all 9 current postimage hashes match; original HEAD unchanged; archive readback exact | artifact-verification.json; source-package/manifest.json; source-increment-review-v2.zip |
| Actual own public route | WORKING.json plus raw current turn_context | own threadId; model gpt-6.1-sol; effort high | turn-context.raw.json; WORKING.json |

Full production dispatch, complete continuation CPU/output chain, full cleanup/seal, native G2/Task25 and science are NOT completed. The full three-qa harness was not invoked; the actual registered Task20 handler was driven locally. Simulated Linux observations never become kernel evidence. Baseline runner ROOT and long-cwd setup failures are retained, followed by the successful 117-test baseline and source-bound RED/GREEN. No implementation failure/repeated signature followed GREEN.
''', encoding='utf-8')
(E / 'DoneClaim.md').write_text('''# Bounded Task20 source handoff

**UNRESOLVED_CONTRACT — SOURCE_READY=false. Full Task20, G2, Task25 and scientific acceptance remain unmet.**

Verified source increment: original absolute deadline through snapshot/stages/export; attachable host block start/end with cumulative wall/slots; zero solver cap refusal; disappeared cgroup retains unknown ownership; exact seal inventory rejects unlisted/aliased payload. Nine owned files changed, with before/after SHA256 and a complete review diff. Public configured start/continue guards remain intact.

The identical seven new regressions are RED on original bytes and GREEN on current bytes. Final component/contract tests: 141/141. Additional local writer/dispatch: 26/26. Registered local happy/failure handlers: 19/40 assertion-bearing components. Source apply/rollback/conflict scenarios: 3/3 in a private copy. See [EvidenceLedger](EvidenceLedger.md) for exact invocations and artifacts.

Two concrete contracts block complete wiring:

1. `inspect_runtime` returns decoded native authority; the full receipt checker accepts only an in-process protected-reader origin. A trusted host authority handoff or a protected-reader verification location must be specified without promoting JSON to capability.
2. `checked_cleanup` requires the Windows coordinator PID/birth to have exited; accepted S3/S6 keep it and its writer alive through commit. The exited payload-writer set and the live sealing coordinator/claim/receipt handles need a precise lifecycle rule.

The executable software probes and exact source excerpts are in [source-gate/observations.json](source-gate/observations.json). No guard was removed to hide either gap. Complete continuation accounting/publication, full cleanup/seal and production dispatch remain undelivered. [DoneClaim.json](DoneClaim.json) lists every remaining G2/Task25 gap and action count.

The current review bundle is [source-increment-review-v2.zip](source-increment-review-v2.zip), with source apply/rollback, hashes and incomplete runtime review. The first archive is retained as superseded: its runtime-review relative closure pointer was incorrect and the closure was not included. V2 fixes and verifies both. This is a source-only increment; no executable production environment apply is claimed. Maintainer, current target dependency closure, actual capacity/UID/FD/filter/limits/clock/cleanup/flush/crash originals and fresh independent review remain unresolved.

Actual WSL/OpenFOAM/native-build/browser/admin/install/environment/network/model/nested-agent/Git-write actions: zero. Existing Task15 and other workers' files were outside this write set. Own temporary fixtures were copied into evidence then removed; historical native residuals remain UNKNOWN. No spent grant or old probe/driver was replayed.
''', encoding='utf-8')
required = ['DoneClaim.json', 'SOURCE_READY.json', 'turn-context.raw.json', 'source-package/manifest.json',
    'source-package/review.diff', 'source-package/runtime-review.json', 'same-test-red-green/receipt.json',
    'same-test-red-green/RED.stderr.log', 'same-test-red-green/GREEN.stderr.log',
    'final-components/invocation.json', 'final-components/stderr.log', 'writer-dispatch-local/invocation.json',
    'registered-local-happy/receipt.json', 'registered-local-failure/receipt.json',
    'source-gate/observations.json', 'package-verification/receipt.json', 'source-increment-review-v2.zip',
    'DoneClaim.md', 'EvidenceLedger.md', 'commands.json']
bindings = []
for relative in required:
    raw = (E / relative).read_bytes()
    assert raw, relative
    bindings.append({'path': relative, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
(E / 'artifact-verification.json').write_text(json.dumps({'allRequiredArtifactsNonempty': True,
    'currentSourceMatchesPackage': True, 'headUnchanged': True, 'artifacts': bindings}, indent=2), encoding='utf-8')
print(json.dumps({'status': claim['status'], 'sourceReady': False, 'artifactCount': len(bindings),
    'doneClaim': str(E / 'DoneClaim.json'), 'package': str(archive)}))
