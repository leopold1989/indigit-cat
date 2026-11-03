# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B prepare_final_context.py ROOT UI_EVIDENCE
"""Metadata-only final context after authorized exact application; no runtime launch."""
from pathlib import Path
import importlib.util
import json
import sys

root, ui = (Path(v).resolve() for v in sys.argv[1:])
out = ui / 'final-execution'
rev = ui / 'revision-03'
normal = ui / 'execution-preparation/scoped-normalization'
sys.path.insert(0, str(root))
spec = importlib.util.spec_from_file_location('applied_task15_metadata', root / 'tools/three_qa.py')
qa = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = qa
spec.loader.exec_module(qa)
application = json.loads((ui / 'APPLICATION_RECEIPT.json').read_bytes())
assert application['status'] == 'APPLIED_EXACT3_READBACK_CONFIRMED'
review_path = rev / 'review/adversarial-verify.json'
review_raw = review_path.read_bytes()
review = json.loads(review_raw)
assert review['verdict'] == 'SOURCE_APPROVE' and review['readyForRootApplication'] is True and not review['blockers']
accepted = {row['path']: row['sha256'] for row in review['scope']['combinedCandidate']}
source = qa.source_inventory(root)
for name, expected in accepted.items():
    assert source[name] == expected
native = {name: value for name, value in source.items() if Path(name).suffix in qa.NATIVE_SUFFIXES or name in ('CMakeLists.txt', 'CMakePresets.json')}
registered_native = json.loads((normal / 'CURRENT_NATIVE_INVENTORY_207.json').read_bytes())
assert native == registered_native and len(native) == 207
qa.write_json(out / 'current-full-source-inventory.after-apply.json', source)
qa.write_json(out / 'current-native-inventory207.after-apply.json', native)
(out / 'APPROVED_REVIEW22.snapshot.json').write_bytes(review_raw)
review_binding = qa.identity(out / 'APPROVED_REVIEW22.snapshot.json')
source_gate = {'schema': 'task15-reviewed-adapter-source-gate-1', 'verdict': 'SOURCE_APPROVE', 'acceptedSources': accepted,
    'reviewEvidence': review_binding, 'originalReviewerReport': str(review_path), 'originalReviewerVerdict': review['verdict'],
    'reviewerModel': review['reviewModel'], 'combinedPureProof': qa.identity(rev / 'COMBINED_PURE_READY.json'),
    'scope': 'Exact three adapter hashes; native171/current207 remain separately authoritative', 'runtimeApproval': False}
qa.write_json(out / 'source-gate.json', source_gate)
partial = json.loads((ui / 'execution-preparation/execution-context.partial.json').read_bytes())
context = dict(partial)
context['schema'] = 'three-qa-context-1'
context.pop('status', None)
context['preparationStatus'] = 'ACTUAL_POST_APPLICATION_CONTEXT_READY_PARENT_RUNTIME_GRANT_HELD'
context['executionAllowed'] = False
context['candidate'] = {'head': context['head'], 'sources': source}
context['candidateInventory'] = qa.identity(out / 'current-full-source-inventory.after-apply.json')
context['applicationReceipt'] = qa.identity(ui / 'APPLICATION_RECEIPT.json')
context['reviewedSourceGate'] = qa.identity(out / 'source-gate.json')
context['evidenceRoot'] = str(ui / 'execution')
context['native'] = {'receipt': qa.identity(normal / 'native-build-binding.scoped.proposal.json')}
context['tools'] = {name: value for name, value in partial['tools'].items() if name != 'rtk'}
rtk = json.loads((ui / 'execution-preparation/PARENT_RTK_EXE_BINDING.json').read_bytes())
context['tools']['rtk'] = {'path': rtk['canonicalPath'], 'bytes': rtk['bytes'], 'sha256': rtk['sha256']}
context['tools']['powershell'] = qa.identity(Path('C:/Windows/System32/WindowsPowerShell/v1.0/powershell.exe'))
context['rtkRegistrationEvidence'] = qa.identity(ui / 'execution-preparation/PARENT_RTK_EXE_BINDING.json')
origin_packet = json.loads((root / '.omo/evidence/three-qt-full/native-signed-zero-repair-20261103T063030Z/native-build-unit.packet.json').read_bytes())
context['driveMappings'] = origin_packet['driveMappings']
context.pop('driveMappingsDeclaredByParent', None)
context.pop('driveMappingFreshReadback', None)
context['env'] = {'WORKBENCH_RUNTIME_SITE': origin_packet['runtimeSite']}
registry = json.loads((ui / 'execution-preparation/cadence-registry.proposal.json').read_bytes())
recipe = json.loads((normal / 'native-build-binding.scoped.proposal.json').read_bytes())
registry['runtimeDlls'] = recipe['runtimeDlls']
qa.write_json(out / 'cadence-registry.json', registry)
shipping = dict(partial['task14_15']['shipping'], sourceApproval='SOURCE_APPROVE', sourceGate=qa.identity(out / 'source-gate.json'),
    registry=qa.identity(out / 'cadence-registry.json'))
context['task14_15'] = dict(partial['task14_15'], shipping=shipping)
context['authorization'] = {'parentLease': None, 'parentGrant': None, 'consumed': False, 'oldGrantsReusable': False,
    'stopFirstFailure': True, 'automaticRetry': False, 'sourceApplicationAuthorizedAndComplete': True, 'runtimeAuthorized': False}
context.pop('missingDependencies', None)
context['scientificStatus'] = 'unvalidated'
qa.validate_source_gate(context, source_gate)
qa.write_json(out / 'execution-context.json', context)
qa.write_json(out / 'POST_APPLICATION_CONTEXT_RECEIPT.json', {'status': 'CONCRETE_CONTEXT_READY_RUNTIME_HELD',
    'sourceCount': len(source), 'nativeCurrentCount': len(native), 'historicalProducerCount': len(recipe['sources']),
    'acceptedSources': accepted, 'context': qa.identity(out / 'execution-context.json'),
    'sourceGate': qa.identity(out / 'source-gate.json'), 'registry': qa.identity(out / 'cadence-registry.json'),
    'runtimeLaunches': 0, 'sourceApplicationComplete': True, 'runtimeAuthorized': False})
print(json.dumps({'status': 'CONCRETE_CONTEXT_READY_RUNTIME_HELD', 'sources': len(source), 'native207': len(native), 'producer171': len(recipe['sources'])}))
