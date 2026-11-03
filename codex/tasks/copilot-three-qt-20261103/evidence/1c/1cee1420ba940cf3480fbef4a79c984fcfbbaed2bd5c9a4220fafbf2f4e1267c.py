# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B prepare_context.py ROOT UI_EVIDENCE
"""Prepare only static Task15 inputs; never starts a worker, service, browser or build."""
from pathlib import Path
import importlib.util
import json
import sys

root, evidence = (Path(value).resolve() for value in sys.argv[1:])
out = evidence / 'execution-preparation'
out.mkdir(exist_ok=True)
sys.path.insert(0, str(root))
spec = importlib.util.spec_from_file_location('task15_offline_candidate', evidence / 'candidate/tools/three_qa.py')
qa = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = qa
spec.loader.exec_module(qa)
from tools.workbench_service.contracts import encoded, digest, parse

freeze = json.loads((evidence / 'FROZEN_SOURCE_BINDINGS.json').read_bytes())
packet_path = root / '.omo/evidence/three-qt-full/native-signed-zero-repair-20261103T063030Z/native-build-unit.packet.json'
packet = json.loads(packet_path.read_bytes())
source = qa.source_inventory(root)
prospective = dict(source)
for entry in freeze:
    prospective[entry['path']] = entry['candidateSha256']
native_sources = {item['path']: item['sha256'] for item in packet['nativeSourceBindings']}
current_native = {name: value for name, value in source.items() if Path(name).suffix in qa.NATIVE_SUFFIXES or name in ('CMakeLists.txt', 'CMakePresets.json')}
if native_sources != current_native:
    raise SystemExit('Current native source differs from the qualified build packet; parent qualification required')
qa.write_json(out / 'prospective-source-inventory.json', prospective)
qa.write_json(out / 'current-source-inventory.json', source)
qa.write_json(out / 'drive-mappings.json', qa.drive_mappings())

worker = root / '.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe'
if qa.identity(worker)['sha256'] != '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a':
    raise SystemExit('Qualified worker byte mismatch')
build = worker.parent
compiler = Path('V:/tools/qt/Tools/mingw1310_64/bin/g++.exe')
runtime = [qa.identity(compiler.parent / name) for name in ('libstdc++-6.dll', 'libgcc_s_seh-1.dll', 'libwinpthread-1.dll')]
receipt = {'schema': 'task15-normalized-native-build-binding-1', 'normalizationOnly': True,
    'qualificationAcceptance': 'PENDING_PARENT', 'sourceRoot': str(root), 'buildRoot': str(build), 'build': str(build),
    'buildType': 'Debug', 'sources': native_sources, 'compiler': qa.identity(compiler),
    'compilerProgram': qa.identity(compiler), 'binaries': {'vehicle_workbench_worker': qa.identity(worker)},
    'runtimeDlls': runtime, 'cmakeCacheSha256': digest((build / 'CMakeCache.txt').read_bytes()),
    'compileCommandsSha256': digest((build / 'compile_commands.json').read_bytes()),
    'originPacket': qa.identity(packet_path),
    'preservedQualificationReadback': qa.identity(out / 'QUALIFIED_NATIVE_BINDINGS_READBACK.json')}
qa.write_json(out / 'native-build-binding.proposal.json', receipt)

launch_ref = root / '.omo/evidence/three-qt-full/resume-20261101T051725Z/task-16-server-bridge/configured-launch.json'
launch = json.loads(launch_ref.read_bytes())
assets = json.loads(Path(launch['launchConfig']).read_bytes())
asset_checks = []
for label in ('GEOMETRY', 'DISPLAY'):
    target = Path(assets['WORKBENCH_' + label + '_ADMISSION'])
    binding = qa.identity(target)
    if binding['sha256'] != assets['WORKBENCH_' + label + '_ADMISSION_SHA256']:
        raise SystemExit('Asset admission byte mismatch')
    asset_checks.append(binding)
    descriptor = json.loads(target.read_bytes())
    for item in descriptor['files']:
        asset = Path(descriptor['assetRoot']) / item['name']
        actual = qa.identity(asset)
        if (actual['sha256'], actual['bytes']) != (item['sha256'], item['bytes']):
            raise SystemExit('Asset payload byte mismatch: ' + str(asset))
        asset_checks.append(actual)
qa.write_json(out / 'asset-launch.json', assets)
qa.write_json(out / 'ASSET_BINDINGS_READBACK.json', {'bindings': asset_checks, 'scope': 'Existing separately admitted native geometry/display; no current solver geometry-build claim'})
geometry = json.loads(Path(assets['WORKBENCH_GEOMETRY_ADMISSION']).read_bytes())
prepare = {'model': 'legacy', 'units': 'SI', 'parameters': {'durationS': 600, 'stepS': .001,
    'powertrain': 'electric', 'throttle': .3, 'massKg': 1500, 'roadGrade': 0}}
run = {'apiVersion': 'workbench-api-v1', 'kind': 'run', 'requestId': 'task15-shipping-cadence-seed',
    'idempotencyKey': 'task15-shipping-cadence-seed', 'profile': 'interactive-1',
    'resources': {'solverConcurrency': 1, 'queueLimit': 2, 'maxCasesPerBatch': 1, 'batchWallS': 1800,
        'solverWallS': 540, 'jobMemoryBytes': 2147483648, 'packageBytes': 2147483648, 'cancelGraceS': 5},
    'caseCount': 1, 'identity': {'model': 'legacy', 'modelVersion': 'assumed-1d-v0.1', 'integrator': 'implicit-midpoint',
        'configId': 'assumed-task15-shipping-cadence', 'configSha256': digest(encoded(prepare)),
        'geometrySha256': geometry['trust']['scientificGeometryHash'], 'backendVersion': 'cpp-shared-1', 'binarySha256': qa.identity(worker)['sha256']},
    'timing': {'durationS': {'value': 600, 'unit': 's'}, 'stepS': {'value': .001, 'unit': 's'}},
    'domain': {'powertrain': 'electric', 'paired': False, 'roadGrade': {'value': 0, 'unit': '1'},
        'steerAngleRad': {'value': 0, 'unit': 'rad'}, 'crossWindMps': {'value': 0, 'unit': 'm/s'},
        'mappedAero': False, 'applicableIdentity': 'assumed-demo-only'}, 'seed': 17,
    'sources': [{'sourceId': 'qt-demo', 'provenance': 'assumed', 'reference': 'Existing Config parameter bridge; synthetic QA, uncalibrated; separately admitted body identity', 'sha256': None}],
    'units': 'SI', 'coordinates': 'RH_X_FORWARD_Y_LEFT_Z_UP'}
parse(encoded(run))
registry = {'binary': str(worker), 'binarySha256': qa.identity(worker)['sha256'], 'runtimeDlls': runtime, 'entries': [{'run': run, 'prepare': prepare}]}
qa.write_json(out / 'cadence-registry.proposal.json', registry)
tools = {name: qa.identity(Path(value)) for name, value in {
    'python': str(qa.PYTHON), 'node': str(qa.NODE), 'git': 'C:/Program Files/Git/cmd/git.exe',
    'rtk': 'C:/Users/94720/AppData/Roaming/npm/rtk.CMD', 'browser': 'C:/Program Files/Google/Chrome/Application/chrome.exe'}.items()}
context = {'schema': 'three-qa-context-1', 'executionAllowed': False, 'preparationStatus': 'PENDING_PARENT_SOURCE_REVIEW_TRANSFER_AND_LEASE',
    'checkoutRoot': str(root), 'evidenceRoot': str(evidence / 'execution'), 'head': '0b3cab9964d7afb35cd43d32b2f2fa466ce40136',
    'branch': 'feat/three-workbench-20261030', 'firstClock': '2026-11-03T09:14:37.158Z', 'deadline': '2026-11-03T13:14:37.158Z',
    'candidate': {'head': '0b3cab9964d7afb35cd43d32b2f2fa466ce40136', 'sources': prospective}, 'tools': tools,
    'toolVersionObservations': {'python': '3.12.6', 'node': '24.20.0', 'git': '2.38.1.windows.1', 'browser': 'NOT_LAUNCHED'},
    'driveMappings': qa.drive_mappings(), 'env': {'WORKBENCH_RUNTIME_SITE': packet['runtimeSite']},
    'native': {'receipt': qa.identity(out / 'native-build-binding.proposal.json')},
    'task14_15': {'reuseReferenceRelease': False, 'nativeBuildRoot': str(build),
        'uiBuildRoot': str(root / '.omo/build/current-candidate-task15-acceptance-20261103T091437Z/ui'),
        'shipping': {'mode': 'current-shipping', 'phase': 'current-candidate-task15-acceptance-20261103T091437Z',
            'sourceApproval': 'PENDING_FLASH_HIGH_REVIEW', 'sourceGate': None,
            'applicationMax': 7, 'admissionMax': 9, 'solverWallS': 540, 'outerCaseS': 600,
            'jobMemoryBytes': 2147483648, 'cadenceObservations': 611, 'cadenceIntervalMs': 250, 'corpusApplications': 6,
            'registry': qa.identity(out / 'cadence-registry.proposal.json'), 'assets': qa.identity(out / 'asset-launch.json'),
            'observer': qa.identity(root / 'workbench/tests/native-observer-capture.mjs')}},
    'thirdModel': 'disabled', 'scientificStatus': 'unvalidated'}
qa.write_json(out / 'execution-context.proposal.json', context)
qa.write_json(out / 'PREPARATION_RESULT.json', {'status': 'PREPARED_NOT_AUTHORIZED', 'sourceCount': len(source),
    'nativeSourceCount': len(native_sources), 'assetFilesVerified': len(asset_checks), 'nativeWorkerSha256': qa.identity(worker)['sha256'],
    'nativeBrowserServiceHttpBuildLaunches': 0, 'rootPythonApplied': False})
print(json.dumps({'status': 'PREPARED_NOT_AUTHORIZED', 'sources': len(source), 'nativeSources': len(native_sources), 'assetBindings': len(asset_checks)}))
