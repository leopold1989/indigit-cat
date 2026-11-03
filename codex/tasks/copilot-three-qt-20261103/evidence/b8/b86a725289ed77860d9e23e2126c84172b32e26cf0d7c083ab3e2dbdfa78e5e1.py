"""Exercise unresolved authority/cleanup seams; no native proof is fabricated."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
if Path.cwd() != ROOT:
    raise RuntimeError('Explicit assigned ROOT required')
sys.path.insert(0, str(ROOT))
from tools.cfd import contracts, task20_authority as authority
from tools.cfd.task20_transactions import checked_cleanup
from tools.cfd.tests.test_job_contract import artifact

E = Path(__file__).resolve().parent / 'source-gate'
E.mkdir(exist_ok=False)
results = {'status': 'UNRESOLVED_CONTRACT', 'sourceReady': False,
           'syntheticBoundaryOnly': True, 'actualRuntimeProof': False, 'runtimeReady': False,
           'solverLaunches': 0, 'observations': []}
raw = contracts.encoded({'configId': 'synthetic reader-output shape only'})
# This deliberately simulates the already-returned in-process reader object.
# It is never used by a launcher, registry install, or full completion receipt.
reader = authority.ReaderAuthority(raw, authority._READER_ORIGIN)
results['observations'].append({'scenario': 'in-process reader versus serialization',
    'inProcessReadable': authority.require_reader_authority(reader) == contracts.strict_json(raw)})
for label, value in [('decoded bridge JSON', contracts.strict_json(raw)),
                     ('new origin object', authority.ReaderAuthority(raw, authority._ReaderOrigin()))]:
    try:
        authority.require_reader_authority(value)
    except contracts.ContractError as error:
        results['observations'].append({'scenario': label, 'refused': True, 'diagnostic': error.diagnostic()})
    else:
        raise AssertionError('The protected-reader gate unexpectedly accepted serialized authority')

with tempfile.TemporaryDirectory(prefix='t20gate-') as temporary:
    root = Path(temporary).resolve()
    if not root.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError('Unsafe fixture cleanup scope')
    identity = {'jobId': '4bafc5f3-9d31-4fcf-8c9b-95b38c499be5',
                'runId': '19038035-859a-4504-8c68-c845e4f39281', 'generation': 0,
                'nonce': 'ab214325-3a90-47ac-91b7-b8b851015da7'}
    windows = dict(identity, writersStopped=True, openWritableHandles=0,
        exclusiveWriterScope=True, aliasFree=True, root=str(root.parent), rootFileId='fixture-root',
        volumeId='fixture-volume', executableSha256='1' * 64, pid=4242, creationTime_100ns=1234)
    documents = {'native': {'controlledEmpty': True, 'originalBirthAlive': False,
                            'unitReadback': {'InvocationID': 'fixture'}},
                 'windows': windows, 'inventory': {'artifacts': []},
                 'process': {'pid': 4242, 'creationTime_100ns': 1234, 'exitConfirmed': False},
                 'thread': {'joined': True}, 'resources': {'complete': True}}
    artifacts = {name: artifact(root, name + '.json', contracts.encoded(data),
        'windows_writer_proof' if name == 'windows' else name) for name, data in documents.items()}
    receipt = dict(identity, nativeProofRef='native', windowsOwnerRef='windows', inventoryRef='inventory',
        processReceiptsRefs=['process'], threadReceiptsRefs=['thread'], resourceRefs=['resources'],
        reason='synthetic contract probe; no native execution or capability evidence')
    (root / 'receipt.json').write_bytes(contracts.encoded(receipt))
    try:
        checked_cleanup(receipt, artifacts, root)
    except contracts.ContractError as error:
        results['observations'].append({'scenario': 'live sealing coordinator',
            'exitConfirmed': False, 'refused': True, 'diagnostic': error.diagnostic()})
    else:
        raise AssertionError('A live coordinator unexpectedly satisfied every-process-exited cleanup')
    # A semantic toggle, not real exit evidence: the existing checker accepts
    # the same fixture only when its coordinator is declared already exited.
    documents['process']['exitConfirmed'] = True
    artifacts['process'] = artifact(root, 'process.json', contracts.encoded(documents['process']), 'process')
    checked_cleanup(receipt, artifacts, root)
    results['observations'].append({'scenario': 'same synthetic coordinator declared exited',
        'fixtureCheckerAccepted': True, 'actualExitProven': False})
    shutil.copytree(root, E / 'synthetic-inputs')

sources = []
for relative, names in [('tools/cfd/job.py', ('inspect_runtime', 'configured_action', 'verify_external_seal')),
                        ('tools/cfd/task20_authority.py', ('require_reader_authority', 'read_runtime_policy')),
                        ('tools/cfd/task20_transactions.py', ('checked_cleanup', 'finalize_receipt'))]:
    path = ROOT / relative
    text = path.read_text(encoding='utf-8')
    lines = text.splitlines()
    for node in ast.parse(text).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            snippet = '\n'.join(f'{i + 1}: {lines[i]}' for i in range(node.lineno - 1, node.end_lineno))
            target = E / (path.stem + '-' + node.name + '.txt')
            target.write_text(snippet + '\n', encoding='utf-8')
            sources.append({'path': relative, 'sha256': contracts.digest(path.read_bytes()),
                            'function': node.name, 'line': node.lineno, 'artifact': str(target)})
results['sources'] = sources
results['unresolvedContracts'] = [
    {'id': 'T20-AUTHORITY-HANDOFF', 'producer': 'job.inspect_runtime nativeFacts.authority: decoded Record',
     'consumer': 'finalize_receipt -> validate_runtime_authorization -> require_reader_authority: in-process ReaderAuthority singleton origin',
     'requiredDecision': 'Specify a trusted host authority handoff with equivalent provenance/freshness, or place full verification at the protected reader. No decoded JSON is promoted to authority.'},
    {'id': 'T20-SEAL-COORDINATOR-LIFETIME', 'acceptedRequirement': 'runtime binding proposal section 6 S3/S6: coordinator remains alive through final same-writer commit',
     'currentRequirement': 'checked_cleanup requires a matching Windows PID/birth receipt, and every process receipt exitConfirmed=true',
     'requiredDecision': 'Define the exited payload-writer set versus the still-live sealing coordinator and its held claim/receipt handles. Do not invent an exited coordinator or silently exempt it.'}]
(E / 'observations.json').write_bytes(contracts.encoded(results))
print(json.dumps({'status': results['status'], 'artifact': str(E / 'observations.json'),
                  'actualRuntimeProof': False, 'sourceReady': False}))
