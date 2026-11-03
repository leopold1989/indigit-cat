# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B task15_validator_pure.py ROOT REVISION_DIR NORMALIZATION_DIR
"""Pure validator negatives: immutable historical bytes plus an in-memory filesystem."""
from pathlib import Path
import ast
import copy
import hashlib
import importlib.util
import json
import os
import sys
import unittest
from unittest.mock import patch

ROOT, REVISION_INPUT, NORMALIZATION = (Path(value).resolve() for value in sys.argv[1:])
REVISION = Path(__file__).resolve().parents[1] / 'corrections-01'
if REVISION_INPUT != REVISION.parent:
    raise SystemExit('Pass revision-03 parent; this helper targets corrections-01 only')
sys.path.insert(0, str(ROOT))
CANDIDATE = REVISION / 'candidate/tools/three_qa.py'
SPEC = importlib.util.spec_from_file_location('task15_revision3_candidate', CANDIDATE)
qa = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = qa
SPEC.loader.exec_module(qa)
BASE_RECIPE = json.loads((NORMALIZATION / 'native-build-binding.scoped.proposal.json').read_bytes())
GLOBAL = json.loads(Path(BASE_RECIPE['currentNativeInventory']['path']).read_bytes())
PACKET = json.loads(Path(BASE_RECIPE['qualifiedProducer']['packet']['path']).read_bytes())
SCOPE = json.loads(Path(BASE_RECIPE['qualifiedProducer']['buildScope']['path']).read_bytes())
MEMORY = {}
OBSERVATIONS = []


def key(value: Path | str) -> str:
    return os.path.normcase(str(Path(value).resolve()))


def cache_bindings(value) -> None:
    if isinstance(value, dict):
        if {'path', 'sha256', 'bytes'} <= value.keys():
            MEMORY[key(value['path'])] = Path(value['path']).read_bytes()
        else:
            for child in value.values():
                cache_bindings(child)
    elif isinstance(value, list):
        for child in value:
            cache_bindings(child)


cache_bindings(BASE_RECIPE)
cache_bindings(SCOPE)
for name in GLOBAL:
    MEMORY[key(ROOT / name)] = (ROOT / name).read_bytes()


class ScopedValidatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.recipe = copy.deepcopy(BASE_RECIPE)
        self.memory = dict(MEMORY)
        self.names = list(GLOBAL)
        patches = [patch.object(Path, 'read_bytes', lambda target: self.memory[key(target)]),
            patch.object(Path, 'is_file', lambda target: key(target) in self.memory),
            patch.object(qa, 'native_inventory', lambda root: {
                name: hashlib.sha256(self.memory[key(root / name)]).hexdigest() for name in self.names})]
        for replacement in patches:
            replacement.start()
            self.addCleanup(replacement.stop)

    def reject(self) -> None:
        # When the registered boundary validator reads the mutated fixture, then it must reject.
        with self.assertRaises(qa.QaError) as captured:
            qa.require_task15_native_sources(ROOT, self.recipe)
        OBSERVATIONS.append({'scenario': self.id(), 'observable': type(captured.exception).__name__,
            'diagnostic': str(captured.exception), 'outcome': 'rejected'})

    def json_value(self, binding):
        return json.loads(self.memory[key(binding['path'])])

    def rebind_json(self, binding, value) -> None:
        raw = (json.dumps(value, ensure_ascii=False) + '\n').encode('utf-8')
        self.memory[key(binding['path'])] = raw
        binding.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())

    def test_exact_historical171_and_separate_current207_are_accepted(self) -> None:
        # Given the actual preserved bytes, when validated entirely in memory, then no rejection.
        qa.require_task15_native_sources(ROOT, self.recipe)
        OBSERVATIONS.append({'scenario': self.id(), 'observable': 'returned without exception',
            'producer': 171, 'current': 207, 'binaries': 5, 'outcome': 'accepted pure fixture'})

    def test_missing_producer_name_rejected(self) -> None:
        self.recipe['sources'].pop('src/workbench_worker.cpp')
        self.reject()

    def test_additional_producer_name_rejected(self) -> None:
        self.recipe['sources']['invented.cpp'] = 'a' * 64
        self.reject()

    def test_same_count_arbitrary_producer_subset_rejected(self) -> None:
        self.recipe['sources'].pop('src/workbench_worker.cpp')
        self.recipe['sources']['qml/Card.qml'] = GLOBAL['qml/Card.qml']
        self.reject()

    def test_all36_current_only_files_cannot_become_historical_producer(self) -> None:
        self.recipe['sources'].update(GLOBAL)
        self.reject()

    def test_declared_producer_hash_changed_rejected(self) -> None:
        self.recipe['sources']['src/workbench_worker.cpp'] = 'f' * 64
        self.reject()

    def test_current_native_source_bytes_changed_rejected(self) -> None:
        self.memory[key(ROOT / 'src/workbench_worker.cpp')] += b'\n// changed fixture\n'
        self.reject()

    def test_current_native_header_bytes_changed_rejected(self) -> None:
        self.memory[key(ROOT / 'include/vehicle/workbench_session.hpp')] += b'\n// changed fixture\n'
        self.reject()

    def test_substituted_packet_path_with_identical_bytes_rejected(self) -> None:
        binding = self.recipe['qualifiedProducer']['packet']
        alternate = REVISION / 'pure/alternate-packet.json'
        self.memory[key(alternate)] = self.memory[key(binding['path'])]
        binding['path'] = str(alternate)
        self.reject()

    def test_changed_packet_content_even_when_rebound_rejected(self) -> None:
        binding = self.recipe['qualifiedProducer']['packet']
        value = self.json_value(binding)
        value['nativeSourceBindings'].pop()
        self.rebind_json(binding, value)
        self.reject()

    def test_substituted_binary_manifest_even_when_rebound_rejected(self) -> None:
        binding = self.recipe['qualifiedProducer']['binaryManifest']
        value = self.json_value(binding)
        value[0]['sha256'] = 'f' * 64
        self.rebind_json(binding, value)
        self.reject()

    def test_changed_actual_five_target_build_argv_rejected(self) -> None:
        binding = self.recipe['qualifiedProducer']['buildReceipt']
        value = self.json_value(binding)
        value['argv'][-1] = 'unqualified_target'
        self.rebind_json(binding, value)
        self.reject()

    def test_missing_fifth_binary_target_rejected(self) -> None:
        self.recipe['binaries'].pop('vehicle_dynamic_production_tests')
        self.reject()

    def test_additional_binary_target_rejected(self) -> None:
        self.recipe['binaries']['unqualified_target'] = copy.deepcopy(next(iter(self.recipe['binaries'].values())))
        self.reject()

    def test_changed_current_worker_binary_bytes_rejected(self) -> None:
        self.memory[key(self.recipe['binaries']['vehicle_workbench_worker']['path'])] += b'changed'
        self.reject()

    def test_changed_current_fifth_binary_bytes_rejected(self) -> None:
        self.memory[key(self.recipe['binaries']['vehicle_dynamic_production_tests']['path'])] += b'changed'
        self.reject()

    def test_missing_global_inventory_name_even_when_rebound_rejected(self) -> None:
        binding = self.recipe['currentNativeInventory']
        value = self.json_value(binding)
        value.pop('qml/Card.qml')
        self.rebind_json(binding, value)
        self.reject()

    def test_same_count_global_name_substitution_rejected(self) -> None:
        binding = self.recipe['currentNativeInventory']
        value = self.json_value(binding)
        value['qml/Invented.qml'] = value.pop('qml/Card.qml')
        self.rebind_json(binding, value)
        self.reject()

    def test_current_global_file_addition_rejected(self) -> None:
        self.names.append('include/vehicle/unregistered.hpp')
        self.memory[key(ROOT / self.names[-1])] = b'fixture'
        self.reject()

    def test_current_global_file_removal_rejected(self) -> None:
        self.names.remove('qml/Card.qml')
        self.reject()

    def test_changed_current_only_qml_source_rejected(self) -> None:
        self.memory[key(ROOT / 'qml/Card.qml')] += b'\n// changed fixture\n'
        self.reject()

    def test_changed_current_only_preset_rejected(self) -> None:
        self.memory[key(ROOT / 'CMakePresets.json')] += b' '
        self.reject()

    def test_changed_compile_commands_bytes_rejected(self) -> None:
        self.memory[key(self.recipe['currentMetadata']['compileCommands']['path'])] += b' '
        self.reject()

    def test_changed_cmake_cache_bytes_rejected(self) -> None:
        self.memory[key(self.recipe['currentMetadata']['cmakeCache']['path'])] += b' '
        self.reject()

    def test_changed_compile_commands_digest_declaration_rejected(self) -> None:
        self.recipe['compileCommandsSha256'] = 'f' * 64
        self.reject()

    def test_historical_compile_database_hash_claim_rejected(self) -> None:
        self.recipe['currentMetadata']['historicalCompileCommandsShaClaim'] = True
        self.reject()

    def test_current_observation_cannot_be_backdated_even_when_rebound(self) -> None:
        binding = self.recipe['qualifiedProducer']['buildScope']
        value = self.json_value(binding)
        value['currentOnlyMetadata']['compileCommands']['historicallyCapturedHashAvailable'] = True
        self.rebind_json(binding, value)
        self.reject()

    def test_current_snapshot_bytes_drift_rejected(self) -> None:
        binding = SCOPE['currentOnlyMetadata']['compileCommands']['snapshot']
        self.memory[key(binding['path'])] += b' '
        self.reject()

    def test_historical_source_snapshot_append_rejected(self) -> None:
        binding = self.recipe['qualifiedProducer']['sourceRecordSnapshot']
        value = self.json_value(binding)
        value['originalRecords'].append({'path': 'qml/Card.qml', 'sha256': GLOBAL['qml/Card.qml'], 'bytes': 1})
        self.rebind_json(binding, value)
        self.reject()


suite = unittest.defaultTestLoader.loadTestsFromTestCase(ScopedValidatorTests)
result = unittest.TextTestRunner(verbosity=2, failfast=True).run(suite)
proof = {'scope': 'Pure validation only; no native/service/browser/probe/HTTP/build launch',
    'fixture': 'Preserved producer/metadata/binary bytes read once, then an isolated in-memory filesystem',
    'candidatePath': str(CANDIDATE), 'candidateSha256': hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(), 'testsRun': result.testsRun,
    'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
    'observations': OBSERVATIONS, 'passed': result.wasSuccessful(), 'runtimeLaunches': 0}
(REVISION / 'pure-v2/NATIVE_SCOPE_EXPLICIT_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
raise SystemExit(0 if result.wasSuccessful() else 1)
