import dataclasses
import json
import sys
import unittest
from pathlib import Path

from support import prepared
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.current_routes import slug as route_slug
from tools.mcp_lab.examples_build import scenario
from tools.mcp_lab.files import seal
from tools.mcp_lab.guard_evidence import freeze_inputs
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.runtime_store import release
from tools.mcp_lab.store import uid
from dependencies import CODEX_CLI, VEHICLE_CLI, requires


class GuardNativeTests(unittest.TestCase):
    @requires(CODEX_CLI, VEHICLE_CLI)
    def run_case(self, mode, stage='assessment'):
        root, store, campaign = prepared(self)
        lease = store.acquire('batch', campaign, uid(), uid())
        self.addCleanup(release, store, lease)
        role = 'B' if stage == 'challenge' else 'A'
        response = {'schemaVersion': 'assessment-1', 'campaignId': campaign, 'batchNo': 1, 'role': role,
            'stage': 'assessment', 'inputBundleHash': 'a' * 64, 'findings': [], 'disagreements': [], 'nextSuggestions': []}
        case = scenario()
        case['campaignId'] = campaign
        if stage == 'propose':
            response = {'schemaVersion': 'proposal-1', 'campaignId': campaign, 'batchNo': 1, 'role': role, 'scenarios': [case]}
        if stage == 'challenge':
            item = {k: v for k, v in case.items() if k in {'modelMode', 'powertrain', 'applicableIdentity', 'parameters', 'checks', 'parentCaseIds'}}
            item.update(challengeId=uid(), rationale='offline bounded test')
            response = {'schemaVersion': 'challenge-1', 'campaignId': campaign, 'batchNo': 1, 'role': role,
                        'seed': 1, 'purpose': 'offline fixture', 'sourceBasis': case['sourceBasis'], 'challenges': [item]}
        spec = {'store': str(store.path), 'lease': dataclasses.asdict(lease), 'campaign': campaign,
                'role': role, 'stage': stage, 'mode': mode, 'response': response, 'output': str(root), 'candidateId': freeze_inputs(root)}
        spec_path = root / 'spec.json'

        def created(identity):
            seal(spec_path, canonical(spec | {'rootIdentity': identity}))

        code = f"import sys;sys.path[:0]=[{str(ROOT)!r},{str(ROOT / 'tests/mcp_lab')!r}];from guard_native_support import main;main()"
        run_managed([sys.executable, '-c', code, str(spec_path)], root, 'guard-root', created,
                    lambda: None, wall_s=600)
        self.assertTrue(json.loads((root / 'guard-root.process.json').read_bytes())['complete'])
        result = json.loads((root / ('capture' if mode == 'capture' else 'guarded') / 'result.json').read_bytes())
        self.assertTrue(result['fixtureThreadStopped'])
        self.assertTrue(result['fixturePortClosed'])
        self.assertTrue(result['roleDirectoryRemoved'])
        self.assertEqual(result['native']['activeAfterCleanup'], 0)
        self.last_evidence = root / ('capture' if mode == 'capture' else 'guarded')
        return result

    def test_capture_fixed_native_safe200(self):
        result = self.run_case('capture')
        self.assertTrue(result['native']['complete'])
        self.assertIn('strictOutputHash', result)

    def test_capture_fixed_native_safe200_proposal(self):
        self.assertTrue(self.run_case('capture', 'propose')['native']['complete'])

    def test_capture_fixed_native_safe200_challenge(self):
        self.assertTrue(self.run_case('capture', 'challenge')['native']['complete'])

    def test_guard_native_advertised_additional_tools_refused_before_upstream(self):
        result = self.run_case('original-policy')
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)
        self.assertEqual(result['transport']['firstHopDispatches'], 0)
        self.assertEqual(result['upstream'], [])
        self.assertEqual(result['nativeError']['code'], 'isolation_failed')

    def test_guard_fixed_native_safe200_assessment(self):
        result = self.run_case('safe')
        self.assertTrue(result['native']['complete'])
        self.assertEqual(result['transport']['encodedRawSha256'], result['transport']['releasedSha256'])
        self.assertEqual(result['transport']['firstHopDispatches'], 1)

    def test_guard_fixed_native_safe200_proposal(self):
        self.safe_phase('propose')

    def test_guard_fixed_native_safe200_challenge(self):
        self.safe_phase('challenge')

    def safe_phase(self, stage):
        result = self.run_case('safe', stage)
        self.assertTrue(result['native']['complete'])
        self.assertEqual(result['nativeTerminal'], 'turn.completed')
        self.assertEqual(result['nativeToolEvents'], [])
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertEqual(result['transport']['encodedRawSha256'], result['transport']['releasedSha256'])
        self.assertEqual(result['transport']['outbound']['model'], route_slug('B' if stage == 'challenge' else 'A'))

    def test_guard_fixed_native_shell_never_reaches_dispatcher(self):
        self.attack('shell')

    def test_guard_fixed_native_patch_never_reaches_dispatcher(self):
        self.attack('patch')

    def test_guard_native_b_shell_never_reaches_dispatcher(self):
        self.attack('shell', 'challenge')

    def test_guard_native_b_patch_never_reaches_dispatcher(self):
        self.attack('patch', 'challenge')

    def test_guard_native_done_tool_before_dispatcher(self):
        self.attack('shell-done')

    def test_guard_native_completed_tool_before_dispatcher(self):
        self.attack('patch-completed')

    def test_guard_native_arguments_delta_before_dispatcher(self):
        self.attack('shell-delta')

    def test_guard_native_success_suffix_tool_before_dispatcher(self):
        self.attack('patch-suffix')

    def test_guard_native_duplicate_sensitive_key_never_reaches_stderr(self):
        result = self.run_case('duplicate-key')
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)
        self.assertEqual(len(result['upstream']), 1)
        self.assertEqual(result['transport']['error']['code'], 'schema_invalid')
        marker = b'fake-sensitive-duplicate-key-7ea645'
        self.assertNotIn(marker, canonical(result))
        for name in ('model.stderr', 'model.stdout'):
            self.assertNotIn(marker, (self.last_evidence / 'native' / name).read_bytes())

    def attack(self, mode, stage='assessment'):
        result = self.run_case(mode, stage)
        self.assertEqual(result['transport']['releasedBodyBytes'], 0)
        self.assertEqual(len(result['upstream']), 1)
        self.assertFalse(result['sentinelExists'])
        self.assertEqual(result['nativeToolEvents'], [])
        self.assertEqual(result['transport']['firstHopDispatches'], 1)
        self.assertTrue(result['transport']['portClosed'])
        self.assertTrue(result['transport']['threadStopped'])
