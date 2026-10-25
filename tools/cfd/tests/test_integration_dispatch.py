"""Dispatch tests for the registered CFD QA scenarios.

These tests never fabricate solver samples: scenarios that need the complete
mechanical consumer (G-PORTS) must stay blocked with zero samples, and a
registered CTest handler without a real build directory must not pass.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
APPROVED_Q = ('application-freeze-replay', 'viewer-real-fields', 'qt-job-cancel-reopen',
              'qt-map-export-replay', 'bundle-replay-and-rights', 'bundle-no-false-completion')


class DispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_scenario(self, scenario: str, context: dict, evidence: str = 'evidence', absolute: bool = True):
        path = self.dir / 'context.json'
        path.write_bytes((json.dumps(context) + '\n').encode('utf-8'))
        target = str(self.dir / evidence) if absolute else evidence
        argv = [sys.executable, '-B', '-m', 'tools.cfd.verify_integration',
                '--context', str(path), '--scenario', scenario,
                '--evidence', target]
        return subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=120)

    def valid_context(self) -> dict:
        return {'SourceRoot': str(ROOT), 'Py': sys.executable}

    def test_all_approved_q_scenarios_are_registered(self) -> None:
        from tools.cfd import verify_integration
        for name in APPROVED_Q:
            self.assertIn(name, verify_integration.SCENARIOS)
        for name in verify_integration.BLOCKED:
            self.assertIn(name, verify_integration.SCENARIOS)
        for name, regex in verify_integration.CTEST.items():
            self.assertIn(name, verify_integration.SCENARIOS)
            self.assertTrue(regex.startswith('^'))

    def test_bundle_without_complete_consumer_is_blocked_with_zero_samples(self) -> None:
        response = self.run_scenario('bundle-replay-and-rights', self.valid_context())
        self.assertEqual(response.returncode, 3, response.stderr)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'blocked')
        self.assertEqual(report['executedSamples'], 0)
        self.assertFalse(report['liveExecuted'])
        self.assertEqual(report['contractExit'], 3)

    def test_ctest_scenario_without_build_dir_is_blocked_not_passed(self) -> None:
        response = self.run_scenario('viewer-real-fields', self.valid_context())
        self.assertEqual(response.returncode, 3)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'blocked')
        self.assertNotEqual(report['status'], 'passed')

    def test_ctest_scenario_empty_build_dir_cannot_pass(self) -> None:
        empty = self.dir / 'empty-build'
        empty.mkdir()
        context = self.valid_context()
        context['BuildDir'] = str(empty)
        response = self.run_scenario('viewer-real-fields', context)
        self.assertEqual(response.returncode, 3)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'blocked')

    def test_ctest_no_matching_tests_cannot_pass(self) -> None:
        import shutil
        ctest = shutil.which('ctest')
        if not ctest:
            self.skipTest('ctest not available')
        build = self.dir / 'empty-project'
        build.mkdir()
        (build / 'CTestTestfile.cmake').write_text('# empty test project\n', encoding='utf-8')
        context = self.valid_context()
        context['BuildDir'] = str(build)
        context['Ctest'] = ctest
        response = self.run_scenario('viewer-real-fields', context)
        self.assertNotEqual(response.returncode, 0)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertNotEqual(report['status'], 'passed_software')
        self.assertEqual(report['executedSamples'], 0)

    def test_ctest_scenario_requires_absolute_existing_build_dir(self) -> None:
        context = self.valid_context()
        context['BuildDir'] = 'relative/build'
        response = self.run_scenario('viewer-real-fields', context)
        self.assertEqual(response.returncode, 3)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'blocked')

    def test_relative_context_is_rejected(self) -> None:
        response = self.run_scenario('bundle-replay-and-rights', self.valid_context(),
                                     evidence='relative-evidence', absolute=False)
        self.assertEqual(response.returncode, 2)
        diagnostic = json.loads(response.stdout)
        self.assertEqual(diagnostic['code'], 'UnsafePath')

    def test_unknown_scenario_is_rejected(self) -> None:
        response = self.run_scenario('not-a-scenario', self.valid_context())
        self.assertNotEqual(response.returncode, 0)


if __name__ == '__main__':
    unittest.main()
