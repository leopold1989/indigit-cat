"""Static readback of this read/plan handoff; no product imports or test execution."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

E = Path(__file__).resolve().parent
ROOT = E.parents[4]
if Path.cwd() != ROOT:
    raise RuntimeError('Explicit assigned ROOT required')
base = E.parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
tid = os.environ['CODEX_THREAD_ID']
rollout = next((Path(os.environ['USERPROFILE']) / '.codex/sessions').rglob('*' + tid + '*'))
contexts = [(i, raw) for i, raw in enumerate(rollout.read_text(encoding='utf-8').splitlines(), 1)
            if json.loads(raw).get('type') == 'turn_context']
line, context_raw = contexts[-1]
context = json.loads(context_raw)['payload']
assert context['model'] == 'gpt-6.1-sol' and context['effort'] == 'high'
assert context['collaboration_mode']['settings']['reasoning_effort'] == 'high'
(E / 'turn-context-final.raw.json').write_text(context_raw + '\n', encoding='utf-8')

before = json.loads((E / 'read-input-bindings.json').read_text(encoding='utf-8'))
after = []
for row in before['inputs']:
    raw = Path(row['path']).read_bytes()
    after.append({'path': row['path'], 'bytes': len(raw), 'sha256': sha(raw),
                  'unchangedSinceReadCapture': sha(raw) == row['sha256']})
assert all(row['unchangedSinceReadCapture'] for row in after)
(E / 'read-input-bindings-final.json').write_text(json.dumps({'kind': 'STATIC_BYTE_READBACK',
    'notAll1738PinsAudited': True, 'inputs': after}, indent=2), encoding='utf-8')

decision = base / 'authority-seal-design/decision.md'
design_evidence = base / 'authority-seal-design/evidence.json'
disposition = ROOT / '.omo/ulw-execute/three-qt-complete-physics-platform-20261031/checkpoints/controlled-runtime-completion-20261102T223931Z/parent-authority-seal-disposition.md'
design = json.loads(design_evidence.read_text(encoding='utf-8'))
assert sha(decision.read_bytes()) == design['artifactReadback']['decisionSha256']
captured = E / 'adopted-inputs'
captured.mkdir(exist_ok=False)
for source in (decision, design_evidence, disposition):
    (captured / source.name).write_bytes(source.read_bytes())

ownership = json.loads((E / 'ownership-request.json').read_text(encoding='utf-8'))
qt_paths = [row['path'] for row in ownership['requiredAdditionalQtPaths']]
assert qt_paths == ['src/cfd_job_client.cpp', 'src/cfd_job_client.hpp', 'tests/cfd_job_client_tests.cpp']
assert all((ROOT / relative).is_file() for relative in qt_paths)
assert not ownership['currentWriterReleaseObserved'] and not ownership['additionalOwnershipGranted']
cmake = (ROOT / 'CMakeLists.txt').read_text(encoding='utf-8')
assert 'add_test(NAME cfd.qt_client COMMAND vehicle_cfd_job_client_tests' in cmake

ready = {
    'status': 'SOURCE_IMPLEMENTATION_READY_TO_START',
    'phase': 'READ_PLAN_ONLY_WAITING_FOR_PARENT_WRITER_RELEASE',
    'recordedUtc': datetime.now(timezone.utc).isoformat(),
    'root': str(ROOT), 'threadId': tid, 'publicModel': context['model'], 'publicEffort': context['effort'],
    'publicTurnContext': {'path': str(rollout), 'line': line, 'sha256': sha(context_raw.encode())},
    'originalDeadlineUtc': '2026-11-03T02:39:31.191Z',
    'rootWriterReleaseObserved': False, 'implementationMayStartNow': False,
    'parentReportedFreeze': {'workload': 'actual Task15 A', 'rootPins': 1738,
                            'independentlyClaimedCleanupOrRelease': False},
    'bothContradictionsHaveAdoptedDirection': True,
    'authorityDesign': 'ReaderAuthority remains native; original bounded owned private invocation consumed once in live RunContext',
    'lifetimeDesign': 'exact N/W payload drain, explicit live C sealer, then pre-existing read-only O observes original retained handle exit',
    'sourcePlan': {'path': str(E / 'implementation-seams.md'),
                   'sha256': sha((E / 'implementation-seams.md').read_bytes())},
    'ownershipRequest': {'path': str(E / 'ownership-request.json'), 'additionalQtPaths': qt_paths,
                         'granted': False, 'initialCMakeEditNeeded': False},
    'mustImplementAfterRelease': ['original observer bind/deadline and admitted source/channel/handle provenance',
        'current configured stage/manager/HELLO-ready path with actual capability gates',
        'same-journal all-actor/cumulative resource accounting and original cancel deadline',
        'native private seal authority inspection with bounded capture/join',
        'exact payload cleanup plus live sealer retained rights and cancellation handoff',
        'full inventory, manifest/package/receipt temp no-replace/flush, charged tail and preserved claim',
        'actual readonly observer closure/public completion and explicit authoritative recovery boundary',
        'full strict continue C0-C4, real parent final usage, new registration, idempotency and crash cuts',
        'four explicit wording deltas, source/dependency/apply-rollback package and independent review'],
    'proposedTests': {'nativeProofClaimed': False, 'allStatus': 'NOT_RUN',
        'adoptedDesignIds': design['proposedFailureTests']['ids'],
        'newScopedPythonOwners': ['tools/cfd/tests/test_task20_authority_seal.py',
            'tools/cfd/tests/test_task20_observer.py', 'tools/cfd/tests/test_task20_continue.py'],
        'existingQtOwner': 'tests/cfd_job_client_tests.cpp',
        'qtValidationGrantAssumed': False},
    'laterServiceCaller': {'requiredForWholePlatform': True, 'ownershipRequestedNow': False,
        'preExistingActor': 'tools/workbench_service/application.py Application',
        'boundary': 'same live observer/final-closure/continue interfaces; no replacement writer/helper-as-observer',
        'exactConditionalPaths': ownership['laterHttpMcpCallerIntegrationGap']['conditionalFuturePaths'],
        'publicSchemaConditionalOnly': ownership['laterHttpMcpCallerIntegrationGap']['publicSchemaConditionalOnly']},
    'sourceReady': False, 'runtimeReady': False, 'fullTask20Done': False, 'fullTask25Done': False,
    'hardeningOnlyCompletionAllowed': False, 'scientificValidation': 'unvalidated',
    'independentReview': 'NOT_RUN; parent-owned permitted reviewer remains required',
    'remainingActualGates': ['current production/G2 admitted dependency/source/environment closure',
        'registry/UID/root/FD/namespace/type/growth/FSIZE and all-phase native resource proof',
        'clock allowance, original deadline, lease detection+stop+proof within 5s',
        'Windows caller original-handle/accounting/descendant/read-only scope and publication/full flush/crash proof',
        'Task25 maintainer and new exact environment grant; historic native residuals remain UNKNOWN'],
    'actionsThisPhase': {'productTestDocWrites': 0, 'productOrTestImports': 0, 'testsRun': 0,
        'builds': 0, 'nativeProbesOrCalls': 0, 'wsl': 0, 'solver': 0, 'admin': 0,
        'environmentApply': 0, 'network': 0, 'modelCalls': 0, 'nestedAgents': 0, 'gitCalls': 0},
    'writeScope': str(E),
    'readInspectionNotes': ['Wrong include/vehicle/cfd_job_client.hpp lookup refused; actual src/cfd_job_client.hpp read and requested',
        'Combined display truncation recovered by complete UTF-8 numbered decision ranges and compact full evidence JSON',
        '43 selected captured inputs unchanged; this is not an audit of all 1738 frozen pins or an A cleanup claim']
}
status_path = E / 'SOURCE_IMPLEMENTATION_READY_TO_START.json'
status_path.write_text(json.dumps(ready, indent=2) + '\n', encoding='utf-8')
invocation = {'kind': 'STATIC_ARTIFACT_READBACK_ONLY_NOT_PRODUCT_TEST',
    'argv': ['rtk', sys.executable, '-X', 'utf8', '-B',
        '.omo/evidence/three-qt-full/controlled-runtime-completion-20261102T223931Z/source-implementation-readiness/capture_readiness.py'],
    'cwd': str(ROOT), 'interpreterSha256': sha(Path(sys.executable).read_bytes()),
    'binaryObservable': {'status': ready['status'], 'rootWriterReleaseObserved': False,
        'implementationMayStartNow': False, 'completeDecisionHashMatched': True,
        'selectedInputHashesUnchanged': len(after), 'additionalQtPathsExist': 3,
        'existingCTestRegistrationFound': True, 'productTestsExecuted': 0}}
(E / 'capture-receipt.json').write_text(json.dumps(invocation, indent=2), encoding='utf-8')
required = ['WORKING.json', 'turn-context.raw.json', 'turn-context-final.raw.json',
    'read-input-bindings.json', 'read-input-bindings-final.json', 'implementation-seams.md',
    'ownership-request.json', 'SOURCE_IMPLEMENTATION_READY_TO_START.json', 'capture-receipt.json',
    'adopted-inputs/decision.md', 'adopted-inputs/evidence.json', 'adopted-inputs/parent-authority-seal-disposition.md']
bindings = []
for relative in required:
    raw = (E / relative).read_bytes()
    assert raw, relative
    bindings.append({'path': relative, 'bytes': len(raw), 'sha256': sha(raw)})
(E / 'artifact-verification.json').write_text(json.dumps({'kind': 'STATIC_NONEMPTY_HASH_READBACK',
    'allRequiredArtifactsNonempty': True, 'artifacts': bindings}, indent=2), encoding='utf-8')
print(json.dumps({'status': ready['status'], 'writerReleasePending': True, 'productWrites': 0,
    'testsRun': 0, 'artifacts': len(bindings), 'evidence': str(status_path)}))
