# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B qa_contracts_pure.py ROOT CORRECTION_DIR
"""Targeted pure evidence/source-gate/resource/tool regressions; no runtime launch."""
from pathlib import Path
import copy
import hashlib
import importlib.util
import json
import sys
import unittest
from unittest.mock import patch

ROOT, CORRECTION = (Path(v).resolve() for v in sys.argv[1:])
OUT = CORRECTION / 'pure-v2'
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('r3_qa_contract_candidate', CORRECTION / 'candidate/tools/three_qa.py')
qa = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = qa
spec.loader.exec_module(qa)
sys.modules['tools.three_qa'] = qa
import tools
tools.three_qa = qa
spec_ui = importlib.util.spec_from_file_location('r3_ui_contract_candidate', CORRECTION / 'candidate/tools/three_qa_native_ui.py')
ui = importlib.util.module_from_spec(spec_ui)
sys.modules[spec_ui.name] = ui
spec_ui.loader.exec_module(ui)
FIXTURE = json.loads((OUT / 'contract-fixture.json').read_bytes())
HASHES = {name: hashlib.sha256((CORRECTION / 'candidate' / name).read_bytes()).hexdigest() for name in (
    'tools/three_qa.py', 'tools/three_qa_native_ui.py', 'workbench/tests/native-ui-integration.browser.test.mjs')}
OBSERVATIONS = []


class ContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = copy.deepcopy(FIXTURE)

    def validate(self) -> None:
        ui.verify_domain_artifacts(self.data['scope'], {'slots': self.data['slots'], 'checks': self.data['checks'], 'documents': self.data['docs']})

    def reject(self) -> None:
        with self.assertRaises(qa.QaError) as caught:
            self.validate()
        OBSERVATIONS.append({'scenario': self.id(), 'observed': type(caught.exception).__name__, 'diagnostic': str(caught.exception)})

    def test_row_specific_content_contract_is_accepted(self) -> None:
        self.validate()

    def test_blanket_fixture_artifacts_rejected(self) -> None:
        self.data['docs'] = {name: {'fixture': True} for name in self.data['docs']}
        self.reject()

    def test_reused_happy_row_artifact_rejected(self) -> None:
        happy = [s for s in self.data['slots'] if s['domain'] == 'happy']
        happy[1]['artifact']['path'] = happy[0]['artifact']['path']
        self.reject()

    def test_wrong_observed_row_identity_rejected(self) -> None:
        slot = self.data['slots'][0]
        self.data['docs'][slot['artifact']['path']]['scenarios'][0]['observed']['id'] = 'other-row'
        self.reject()

    def test_wrong_ledger_scenario_rejected(self) -> None:
        self.data['slots'][0]['scenario'] = 'invented'
        self.reject()

    def test_wrong_named_assertion_boundary_rejected(self) -> None:
        self.data['checks'][0]['boundary']['acceptedStep'] = 99
        self.reject()

    def test_missing_model_scenario_assertion_rejected(self) -> None:
        slot = self.data['slots'][0]
        document = self.data['docs'][slot['artifact']['path']]
        document['assertionNames'].pop()
        slot['assertionNames'] = document['assertionNames'][:]
        self.reject()

    def test_wrong_shared_domain_observation_rejected(self) -> None:
        slot = next(s for s in self.data['slots'] if s['domain'] == 'input-range')
        self.data['docs'][slot['artifact']['path']]['rows'][0]['binaryObservable']['after']['id'] = 'other-row'
        self.reject()

    def test_shared_assertion_cannot_claim_unmeasured_equal_values(self) -> None:
        slot = next(s for s in self.data['slots'] if s['domain'] == 'input-range')
        check = next(c for c in self.data['checks'] if c['name'] == slot['assertionNames'][-1])
        check.update(observed=99, expected=99)
        self.reject()

    def test_fabricated_model_availability_rejected(self) -> None:
        slot = next(s for s in self.data['slots'] if s['domain'] == 'model-availability')
        self.data['docs'][slot['artifact']['path']]['domains'][0]['binaryObservable']['cell']['available'] = 'true'
        self.reject()

    def test_current_exact_source_gate_is_accepted(self) -> None:
        self.assertEqual(qa.validate_source_gate({'candidate': {'sources': HASHES}}, {'verdict': 'SOURCE_APPROVE', 'acceptedSources': HASHES}), HASHES)

    def test_old_r2_delta_verdict_is_not_combined_approval(self) -> None:
        with self.assertRaises(qa.QaError):
            qa.validate_source_gate({'candidate': {'sources': HASHES}}, {'verdict': 'SOURCE_APPROVE_R2_DELTA_ONLY', 'acceptedSources': HASHES})

    def test_changed_source_hash_is_rejected(self) -> None:
        altered = dict(HASHES, **{'tools/three_qa.py': 'a' * 64})
        with self.assertRaises(qa.QaError):
            qa.validate_source_gate({'candidate': {'sources': HASHES}}, {'verdict': 'SOURCE_APPROVE', 'acceptedSources': altered})

    def test_additional_accepted_source_cannot_hide_review_scope(self) -> None:
        altered = dict(HASHES, **{'other.py': 'a' * 64})
        with self.assertRaises(qa.QaError):
            qa.validate_source_gate({'candidate': {'sources': HASHES}}, {'verdict': 'SOURCE_APPROVE', 'acceptedSources': altered})

    def test_missing_resource_is_QaError_not_KeyError(self) -> None:
        gate = {'verdict': 'SOURCE_APPROVE', 'acceptedSources': HASHES}
        registry = {'binary': str(ROOT / '.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe'), 'binarySha256': '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a', 'entries': [{'run': {'profile': 'interactive-1', 'identity': {'binarySha256': '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a'}, 'resources': {}, 'timing': {'durationS': {'value': 600}}}}]}
        settings = {'mode': 'current-shipping', 'phase': 'current-candidate-task15-acceptance-20261103T091437Z', 'sourceApproval': 'SOURCE_APPROVE', 'applicationMax': 7, 'admissionMax': 9, 'solverWallS': 540, 'outerCaseS': 600, 'jobMemoryBytes': 2147483648, 'cadenceObservations': 611, 'cadenceIntervalMs': 250, 'corpusApplications': 6}
        for name in ('registry', 'assets', 'sourceGate', 'observer'):
            settings[name] = {'path': str(OUT / (name + '.json')), 'sha256': 'a' * 64, 'bytes': 1}
        context = {'candidate': {'sources': HASHES}, 'firstClock': '2026-11-03T09:14:37.158Z', 'deadline': '2026-11-03T13:14:37.158Z', 'task14_15': {'reuseReferenceRelease': False, 'shipping': settings}}
        def read(target):
            return json.dumps(gate if target.name == 'sourceGate.json' else registry).encode()
        with patch.object(qa, 'require_file'), patch.object(Path, 'read_bytes', read), patch.object(qa, 'identity', lambda p: {'sha256': HASHES[p.relative_to(ROOT).as_posix()]}):
            with self.assertRaises(qa.QaError):
                qa.current_shipping(ROOT, context)

    def test_RTK_wrapper_is_rejected_before_process_allocation(self) -> None:
        runner = qa.Runner.__new__(qa.Runner)
        runner.context = {'tools': {'rtk': {'path': 'C:/pure/rtk.CMD'}}, 'env': {}}
        runner.root, runner.directory, runner.environment = ROOT, OUT, {}
        runner.report = {'task': 15, 'commands': []}
        with patch.object(qa, 'identity', return_value={'path': 'C:/pure/node.exe', 'sha256': 'a' * 64, 'bytes': 1}), patch.object(qa, 'require_file'), patch.object(qa, 'OwnedJob', side_effect=AssertionError('runtime allocation forbidden')):
            with self.assertRaises(qa.QaError):
                runner.command(['C:/pure/node.exe'])


suite = unittest.defaultTestLoader.loadTestsFromTestCase(ContractTests)
result = unittest.TextTestRunner(verbosity=2, failfast=True).run(suite)
record = {'testsRun': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors), 'skipped': len(result.skipped),
    'passed': result.wasSuccessful(), 'observations': OBSERVATIONS, 'fixtureScope': 'pure contract objects only; no synthetic DOM/native PASS', 'runtimeLaunches': 0}
(OUT / 'PYTHON_CONTRACT_PROOF.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
raise SystemExit(0 if result.wasSuccessful() else 1)
