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

    def test_timeout_kills_child_and_writes_scenario(self) -> None:
        from tools.cfd import verify_integration as vi
        build = self.dir / 'build'
        build.mkdir()
        (build / 'CTestTestfile.cmake').write_text('# identity\n', encoding='utf-8')
        context = self.dir / 'context.json'
        context.write_text(json.dumps({'SourceRoot': str(ROOT), 'Py': sys.executable,
                                       'BuildDir': str(build), 'Ctest': 'ctest'}), encoding='utf-8')
        evidence = self.dir / 'timeout-evidence'

        class Fake:
            pid = 1
            returncode = None
            killed = False

            def communicate(self, timeout=None):
                if not self.killed:
                    raise subprocess.TimeoutExpired(cmd='ctest', timeout=timeout)
                self.returncode = -9
                return b'', b''

            def kill(self):
                self.killed = True

        fake = Fake()
        original = vi.subprocess.Popen
        previous = os.getcwd()
        vi.subprocess.Popen = lambda *args, **kwargs: fake
        try:
            os.chdir(ROOT)
            code = vi.run(context, 'viewer-real-fields', evidence)
        finally:
            vi.subprocess.Popen = original
            os.chdir(previous)
        self.assertEqual(code, 1)
        report = json.loads((evidence / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'failed')
        self.assertTrue(report['timedOut'])
        self.assertTrue(fake.killed)
        self.assertEqual(report['executedSamples'], 0)

    def test_real_pass_path_reports_ctest_count(self) -> None:
        import shutil
        ctest = shutil.which('ctest')
        build = Path(os.environ.get('CFD_QT_BUILD_DIR', 'Q:/build-cfd-r2-baseline'))
        if not ctest or not (build / 'CTestTestfile.cmake').is_file():
            self.skipTest('no real Qt build directory available')
        context = self.valid_context()
        context['BuildDir'] = str(build)
        context['Ctest'] = ctest
        response = self.run_scenario('viewer-real-fields', context)
        self.assertEqual(response.returncode, 0, response.stderr)
        report = json.loads((self.dir / 'evidence' / 'scenario.json').read_bytes())
        self.assertEqual(report['status'], 'passed_software')
        self.assertGreaterEqual(report['ctestTests'], 1)
        self.assertEqual(report['executedSamples'], 0)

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
