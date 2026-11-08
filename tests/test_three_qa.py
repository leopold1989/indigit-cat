"""Candidate/receipt rejection tests; temporary fixtures are software evidence only."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# noqa: SIZE_OK -- the four-file boundary keeps harness regressions together.
# Run: fixed Python -B -m unittest tests.test_three_qa
# with PYTHONNOUSERSITE=1 and registered WORKBENCH_RUNTIME_SITE.
from __future__ import annotations

import copy
import ast
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

from tools import three_qa as qa


def fixture_directory(test: unittest.TestCase, prefix: str) -> Path:
    """Retain requested evidence; otherwise isolate and remove the fixture."""
    if base := os.environ.get('THREE_QA_TEST_EVIDENCE'):
        Path(base).mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    temporary = tempfile.TemporaryDirectory(prefix=prefix)
    test.addCleanup(temporary.cleanup)
    return Path(temporary.name)


class VerdictTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.evidence = self.directory / 'evidence.bin'
        self.evidence.write_bytes(b'real observable')
        self.good = {'exitCode': 0, 'timedOut': False, 'assertions': [
            {'name': 'actual comparison', 'passed': True, 'expected': 1, 'observed': 1}],
            'tests': [{'name': 'case', 'assertions': 1, 'outcome': 'passed'}],
            'artifacts': [qa.identity(self.evidence)], 'cleanup': {'confirmed': True}}

    def test_accept_when_assertions_artifacts_and_exit_are_real(self) -> None:
        # Given actual artifact bytes; When validating; Then fully observed execution passes.
        self.assertEqual(qa.verdict(self.good), 'PASS')

    def test_reject_when_stdout_pass_but_zero_assertions(self) -> None:
        # Given a successful liar; When validating; Then prose cannot certify it.
        result = dict(self.good, assertions=[], tests=[], stdout='PASS PASS PASS')
        self.assertNotEqual(qa.verdict(result), 'PASS')

    def test_reject_when_process_fails_despite_passing_assertions(self) -> None:
        # Given completed assertions; When the process fails; Then reject.
        self.assertNotEqual(qa.verdict(dict(self.good, exitCode=7)), 'PASS')

    def test_reject_when_timeout_or_cleanup_unknown(self) -> None:
        # Given incomplete ownership evidence; When validating; Then reject.
        for mutation in ({'timedOut': True}, {'cleanup': {'confirmed': False}}):
            with self.subTest(mutation=mutation):
                self.assertNotEqual(qa.verdict(dict(self.good, **mutation)), 'PASS')

    def test_reject_when_any_assertion_fails_or_test_is_skipped(self) -> None:
        # Given mixed results; When validating; Then no majority/skip pass.
        for mutation in ({'assertions': [{'name': 'bad', 'passed': False}]},
                         {'tests': [{'name': 'skipped', 'assertions': 1, 'outcome': 'skipped'}]},
                         {'tests': [{'name': 'empty', 'assertions': 0, 'outcome': 'passed'}]}):
            with self.subTest(mutation=mutation):
                self.assertNotEqual(qa.verdict(dict(self.good, **mutation)), 'PASS')

    def test_reject_when_artifact_missing_changed_or_empty(self) -> None:
        # Given pinned bytes; When deleted/truncated/replaced; Then stale proof fails.
        for value in (b'', b'tampered', None):
            with self.subTest(value=value):
                if value is None:
                    self.evidence.unlink(missing_ok=True)
                else:
                    self.evidence.write_bytes(value)
                self.assertNotEqual(qa.verdict(self.good), 'PASS')

    def test_reject_when_ui_screenshot_empty_or_not_png(self) -> None:
        # Given a UI receipt; When its screenshot is empty/non-PNG; Then reject.
        for value in (b'', b'PASS screenshot'):
            with self.subTest(value=value):
                self.evidence.write_bytes(value)
                receipt = dict(self.good, ui=True, screenshot=qa.identity(self.evidence))
                self.assertNotEqual(qa.verdict(receipt), 'PASS')

    def test_png_requires_positive_dimensions_and_complete_image_data(self) -> None:
        # Given CDP-format RGB bytes; When adjudicated; Then malformed images fail.
        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        def png(width: int, height: int) -> bytes:
            return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00')) + chunk(b'IEND', b''))
        valid = png(1, 1)
        for label, raw, expected in [('width', png(0, 1), 'FAIL'), ('height', png(1, 0), 'FAIL'),
                                    ('header', valid[:33], 'FAIL'), ('truncated', valid[:-8], 'FAIL'),
                                    ('bad-data', valid.replace(b'IDAT', b'FAIL'), 'FAIL'), ('valid', valid, 'PASS')]:
            with self.subTest(label=label):
                self.evidence.write_bytes(raw)
                binding = qa.identity(self.evidence)
                receipt = dict(self.good, artifacts=[binding], ui=True, screenshot=binding)
                self.assertEqual(qa.verdict(receipt), expected)


class BindingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'src').mkdir()
        (self.root / 'src/a.cpp').write_text('current source', encoding='utf-8')
        self.sources = qa.source_inventory(self.root)
        self.binary = self.root / 'current.exe'
        self.binary.write_bytes(b'current native binary')

    def test_reject_when_source_hash_stale_or_new_source_unregistered(self) -> None:
        # Given a source snapshot; When bytes or inventory changes; Then reject.
        (self.root / 'src/a.cpp').write_text('changed', encoding='utf-8')
        self.assertRaises(qa.QaError, qa.require_sources, self.root, self.sources)
        (self.root / 'src/a.cpp').write_text('current source', encoding='utf-8')
        (self.root / 'src/new.cpp').write_text('new', encoding='utf-8')
        self.assertRaises(qa.QaError, qa.require_sources, self.root, self.sources)

    def test_reject_when_missing_or_stale_binary(self) -> None:
        # Given a binary binding; When replaced/missing; Then fail before launch.
        pinned = qa.identity(self.binary)
        self.binary.write_bytes(b'old binary')
        self.assertRaises(qa.QaError, qa.require_file, pinned)
        self.binary.unlink()
        self.assertRaises(qa.QaError, qa.require_file, pinned)

    def test_reject_when_native_build_sources_differ(self) -> None:
        # Given a genuine old build origin; When native source differs; Then no relabelling.
        old = copy.deepcopy(self.sources)
        old['src/a.cpp'] = '0' * 64
        self.assertRaises(qa.QaError, qa.require_native_sources, self.root, old)

    def test_reject_when_unknown_or_empty_scenario(self) -> None:
        # Given invalid case names; When resolving; Then no successful fallback.
        for name in ('', 'PASS', 'skipped', 'not-a-scenario'):
            with self.subTest(name=name):
                self.assertRaises(qa.QaError, qa.resolve_case, 1, name)

    def test_registry_enumerates_all_36_and_downstream_is_nonzero(self) -> None:
        # Given planned names; When resolving an undelivered task; Then NOT_IMPLEMENTED.
        self.assertEqual({r['task'] for r in qa.registry()}, set(range(1, 37)))
        self.assertEqual(len(qa.registry()), 72)
        directory = fixture_directory(self, 'registry-cli-')
        argv = [str(qa.PYTHON), '-X', 'utf8', '-B', str(qa.ROOT / 'tools/three_qa.py'), '--task', '6', '--case', 'happy']
        invocation = argv
        child = subprocess.run(invocation, cwd=qa.ROOT, env=dict(os.environ, PYTHONNOUSERSITE='1'),
                               capture_output=True, timeout=30, check=False,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        (directory / 'stdout.json').write_bytes(child.stdout)
        (directory / 'stderr.log').write_bytes(child.stderr)
        qa.write_json(directory / 'command.json', {'argv': argv, 'invocation': invocation, 'cwd': str(qa.ROOT),
                      'exitCode': child.returncode, 'binary': qa.identity(qa.PYTHON)})
        self.assertEqual(child.returncode, 3)
        self.assertEqual(json.loads(child.stdout)['status'], 'NOT_IMPLEMENTED')

    def test_reject_when_neutral_relabelled_as_studio(self) -> None:
        # Given old neutral bytes but a studio label; When admitting; Then source wins.
        native = {'master': 'neutral_body.hpp', 'solverReady': False}
        self.assertRaises(qa.QaError, qa.require_studio, dict(native, bodyId='original-sculpted-fastback-display-v1'))

    def test_reject_when_evidence_cleanup_path_escapes_owner(self) -> None:
        # Given a relative traversal; When resolving an owned path; Then refuse.
        self.assertRaises(qa.QaError, qa.owned_path, self.root, self.root / '../foreign')


class AssertionAdapterTests(unittest.TestCase):
    def test_studio_native_arguments_remain_relative_in_unicode_checkout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "\u6570\u5b57\u6c7d\u8f66"
            (root / 'tests/data').mkdir(parents=True)
            qa.write_json(root / 'tests/data/dynamic-d1.json', {'chassis': {'base': {}}})
            for case in ('happy', 'failure'):
                runner = object.__new__(qa.Runner)
                runner.root = root
                runner.directory = root / '.omo' / case
                runner.directory.mkdir(parents=True)
                runner.extra_artifact_roots = []
                runner.environment = {}
                runner.context = {'tools': {'python': {'path': str(qa.PYTHON)}}}
                runner.report = {'commands': [], 'assertions': [], 'tests': []}
                invocations = []

                def command(argv, **kwargs):
                    invocations.append(argv)
                    if '--model-studio-qa-dir' in argv:
                        qt = root / argv[-1]
                        qt.mkdir()
                        (qt / 'assembly-0-phase-0-ui.png').write_bytes(b'argv fixture only')
                    if '--assertions' in argv:
                        qa.write_json(Path(argv[-1]), [])
                    if '--dynamic-config' in argv:
                        stderr = runner.directory / (str(len(invocations)) + '.stderr')
                        stderr.write_text('unknown field', encoding='utf-8')
                        runner.report['commands'].append({'exitCode': 2, 'stderr': qa.identity(stderr)})
                    return b''

                with patch.object(runner, 'native', return_value='bound.exe'), \
                        patch.object(runner, 'command', side_effect=command), \
                        patch.object(qa, 'studio_test_names', return_value=()), \
                        patch.object(runner, 'check'):
                    runner.studio(8, case)
                for argv in invocations:
                    if argv[0] != 'bound.exe':
                        continue
                    positions = [argv.index(flag) + 1 for flag in
                                 ('--dynamic-config', '--output', '--model-studio-qa-dir') if flag in argv]
                    if len(argv) == 2:
                        positions.append(1)
                    for index in positions:
                        path = Path(argv[index])
                        self.assertFalse(path.is_absolute())
                        self.assertNotIn('..', path.parts)
                        self.assertTrue((root / path).resolve().is_relative_to(root.resolve()))
                        self.assertTrue(str(path).isascii())

    def test_studio_scenarios_partition_real_artifact_methods(self) -> None:
        # Given the actual artifact method inventory; When selecting 7/8 cases;
        # Then every method belongs to one nonempty partition, while 14 is refused.
        for task, module, name in [(7, 'studio_geometry_qa_test', 'GeometryTests'),
                                  (8, 'studio_assembly_qa_test', 'AssemblyTests')]:
            suite = unittest.defaultTestLoader.loadTestsFromName('tests.' + module + '.' + name)
            actual = {test.id() for test in suite}
            happy, failure = qa.studio_test_names(task, 'happy'), qa.studio_test_names(task, 'failure')
            self.assertEqual(set(happy) | set(failure), actual)
            self.assertEqual(set(happy) & set(failure), set())
            self.assertTrue(happy)
            self.assertTrue(failure)
            self.assertEqual(qa.availability(task), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('IMPLEMENTED', 0))
        self.assertRaises(qa.QaError, qa.studio_test_names, 7, '')
        self.assertRaises(qa.QaError, qa.studio_test_names, 13, 'happy')

    def test_service_scenarios_partition_actual_http_methods(self) -> None:
        # Given the shipped HTTP methods; when selecting central task11 cases;
        # then every real method is selected once and the next task stays refused.
        tree = ast.parse((qa.ROOT / 'tests/workbench_service/test_http_api.py').read_text(encoding='utf-8'))
        methods = {node.name for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'HttpTests'
                   for node in cls.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')}
        actual = {'tests.workbench_service.test_http_api.HttpTests.' + name for name in methods}
        happy, failure = qa.service_test_names('happy'), qa.service_test_names('failure')
        self.assertEqual(set(happy) | set(failure), actual)
        self.assertEqual(set(happy) & set(failure), set())
        self.assertEqual(len(happy), 3)
        self.assertEqual(len(failure), 5)
        self.assertEqual(qa.availability(11), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('IMPLEMENTED', 0))

    def test_verification_scenarios_partition_actual_unit_and_native_methods(self) -> None:
        # Given actual loader inventories; when selecting task12; then every
        # method is covered exactly once and future task14 stays refused.
        from tests.workbench_service.test_verification import HappyTests, FailureTests
        from tests.workbench_service.test_verification_native import NativeTests
        happy = qa.verification_test_names('happy')
        failure = qa.verification_test_names('failure')
        actual = {f'{cls.__module__}.{cls.__name__}.{name}' for cls in (HappyTests, FailureTests, NativeTests)
                  for name in unittest.defaultTestLoader.getTestCaseNames(cls)}
        self.assertEqual(set(happy) | set(failure), actual)
        self.assertEqual(set(happy) & set(failure), set())
        self.assertEqual(len(set(happy)), len(happy))
        self.assertEqual(len(set(failure)), len(failure))
        self.assertEqual(qa.availability(12), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('IMPLEMENTED', 0))

    def test_worker_scenarios_partition_real_subprocess_suite_without_omissions(self) -> None:
        # Given the current native subprocess suite; When selecting cases;
        # Then every actual method is selected once, with task14 still refused.
        from tests.workbench_worker_test import WorkerTest
        happy = qa.worker_test_names('happy')
        failure = qa.worker_test_names('failure')
        actual = {f'{WorkerTest.__module__}.WorkerTest.{name}'
                  for name in unittest.defaultTestLoader.getTestCaseNames(WorkerTest)}
        self.assertEqual(set(happy) | set(failure), actual)
        self.assertEqual(set(happy) & set(failure), set())
        self.assertEqual(len(happy), 9)
        self.assertEqual(len(failure), 14)
        self.assertEqual(qa.availability(9), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('IMPLEMENTED', 0))

    def test_record_scenarios_partition_actual_tests_without_omissions(self) -> None:
        # Given the real record corpus; When selecting both scenarios; Then
        # each method executes in exactly one case, including the native repro.
        from tests.workbench_service.test_records import RecordsTests
        happy = set(qa.record_test_names('happy'))
        failure = set(qa.record_test_names('failure'))
        actual = {f'{RecordsTests.__module__}.RecordsTests.{name}'
                  for name in unittest.defaultTestLoader.getTestCaseNames(RecordsTests)}
        self.assertEqual(happy | failure, actual)
        self.assertEqual(happy & failure, set())
        self.assertEqual(len(happy), 5)
        self.assertEqual(len(failure), 14)
        self.assertIn('tests.workbench_service.test_records.RecordsTests.test_captured_native_coordinates_preserve_original_bytes', happy)
        self.assertIn('tests.workbench_service.test_records.RecordsTests.test_crash_boundaries_external_kill_and_reopen', failure)

    def test_owned_job_terminates_real_descendant_tree_on_timeout(self) -> None:
        # Given a suspended root which spawns a child; When its owning Job is
        # terminated; Then both disappear according to OS Job accounting.
        directory = fixture_directory(self, 'process-timeout-')
        fixture = directory / 'spawn.py'
        fixture.write_text("import subprocess,sys,time\np=subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(60)'])\nprint(p.pid,flush=True)\ntime.sleep(60)\n", encoding='utf-8')
        with (directory / 'stdout').open('xb') as out, (directory / 'stderr').open('xb') as err:
            with qa.OwnedJob() as job:
                with subprocess.Popen([sys.executable, '-B', str(fixture)], stdout=out, stderr=err,
                                      creationflags=subprocess.CREATE_NO_WINDOW | 0x4) as child:
                    job.attach(child)
                    birth = job.birth(child)
                    try:
                        child.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        active_before = job.active()
                        job.stop()
                        child.wait(timeout=5)
                    else:
                        self.fail('injected process unexpectedly completed')
                    receipt = {'pid': child.pid, 'birthFileTime100ns': birth, 'activeBefore': active_before, 'activeAfter': job.active(),
                               'exitCode': child.returncode, 'rootBinary': qa.identity(Path(sys.executable)),
                               'stdout': qa.identity(directory / 'stdout'), 'stderr': qa.identity(directory / 'stderr')}
                    qa.write_json(directory / 'cleanup.json', receipt)
                    self.assertGreaterEqual(active_before, 2)
                    self.assertEqual(job.birth(child), birth)
                    self.assertEqual(receipt['activeAfter'], 0)
                    self.assertNotEqual(child.returncode, 0)

    def test_actual_node_empty_case_cannot_pass_acceptance_adapter(self) -> None:
        # Given a hand-authored no-op Node test; When the actual adapter runs;
        # Then TAP pass with zero assert calls is rejected, with raw proof retained.
        directory = fixture_directory(self, 'node-zero-assertions-')
        fixture = directory / 'empty.test.mjs'
        fixture.write_text("import test from 'node:test'; test('empty',()=>{});\n", encoding='utf-8')
        environment = dict(os.environ, THREE_QA_NODE_ASSERTIONS=str(directory))
        argv = [str(qa.NODE), '--import', './workbench/tests/browser-driver.mjs', '--test', '--test-reporter=tap', str(fixture)]
        child = subprocess.run(argv, cwd=qa.ROOT, env=environment, capture_output=True, timeout=30, check=False,
                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        (directory / 'stdout.tap').write_bytes(child.stdout)
        (directory / 'stderr.log').write_bytes(child.stderr)
        qa.write_json(directory / 'command.json', {'argv': argv, 'cwd': str(qa.ROOT), 'exitCode': child.returncode,
                      'environmentOverrides': {'THREE_QA_NODE_ASSERTIONS': str(directory)}, 'binary': qa.identity(qa.NODE)})
        self.assertEqual(child.returncode, 0)
        self.assertEqual(len(qa.tap_tests(child.stdout.decode('utf-8'))), 1)
        self.assertTrue(list(directory.glob('assertions-*.json')))
        self.assertRaises(qa.QaError, qa.node_acceptance, child.stdout.decode('utf-8'), directory)

    def test_tap_rejects_zero_skip_failure_and_missing_plan(self) -> None:
        # Given invalid raw TAP; When counting actual test outcomes; Then reject.
        for raw in ('PASS', 'TAP version 13\n1..0\n',
                    'TAP version 13\nok 1 - skipped # SKIP\n1..1\n',
                    'TAP version 13\nnot ok 1 - failed\n1..1\n', 'ok 1 - orphan\n'):
            with self.subTest(raw=raw):
                self.assertRaises(qa.QaError, qa.tap_tests, raw)

    def test_tap_counts_actual_completed_test_records(self) -> None:
        # Given completed TAP; When parsed; Then exact tests survive as assertions.
        rows = qa.tap_tests('TAP version 13\nok 1 - real comparison\n1..1\n# pass 1\n')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['name'], 'real comparison')

    def test_unittest_counts_assertions_and_detects_noop_skip_failure(self) -> None:
        # Given real TestCases; When the adapter executes; Then empty/skip/error cannot pass.
        class Cases(unittest.TestCase):
            def test_actual(self):
                self.assertEqual(2 + 2, 4)
            def test_empty(self):
                print('PASS')
            @unittest.skip('injected skip')
            def test_skipped(self):
                self.assertTrue(True)
            def test_failure(self):
                self.assertEqual(1, 2)
        result = qa.run_unittest(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
        outcomes = {r['name'].split('.')[-1]: r for r in result}
        self.assertGreater(outcomes['test_actual']['assertions'], 0)
        self.assertEqual(outcomes['test_empty']['assertions'], 0)
        self.assertEqual(outcomes['test_skipped']['outcome'], 'skipped')
        self.assertEqual(outcomes['test_failure']['outcome'], 'failed')

    def test_real_failed_process_with_pass_stdout_is_not_success(self) -> None:
        # Given a real child process; When it prints PASS and exits7; Then exit remains7.
        process = subprocess.run([sys.executable, '-B', '-c', "print('PASS'); raise SystemExit(7)"],
                                 capture_output=True, timeout=10, check=False)
        self.assertEqual(process.returncode, 7)
        self.assertIn(b'PASS', process.stdout)


class NativeClientAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = fixture_directory(self, 'native-client-adapter-')
        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00')) + chunk(b'IEND', b''))
        screenshot = self.directory / 'actual.png'
        screenshot.write_bytes(png)
        self.image = dict(qa.identity(screenshot), width=1, height=1)
        self.result = {'case': 'happy', 'status': 'PASS', 'behaviorAssertions': 1,
                       'screenshotChecks': 1, 'runIds': ['run_real']}
        qa.write_json(self.directory / 'result.json', self.result)
        qa.write_json(self.directory / 'assertions.json', [{'name': 'observed behavior', 'passed': True}])
        qa.write_json(self.directory / 'images.json', [self.image])
        qa.write_json(self.directory / 'cleanup.json', {'confirmed': True, 'profileRemoved': True})
        qa.write_json(self.directory / 'native.audit.json', {'runId': 'run_real',
                      'assertions': [{'name': 'P matches journal', 'passed': True}]})

    def test_accepts_bound_png_metadata_and_separates_behavior_from_image_checks(self) -> None:
        # Given independent behavior/image/journal records; When admitted;
        # Then image metadata does not become behavior assertions or break binding.
        rows = qa.native_client_acceptance(self.directory, 'happy')
        self.assertEqual([row['assertions'] for row in rows], [1, 1])
        self.assertEqual(qa.availability(13), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(15), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(20), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(19), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(16), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(25), ('IMPLEMENTED', 0))
        self.assertTrue(all(qa.availability(n) == ('NOT_IMPLEMENTED', 3) for n in range(17, 37) if n not in (19, 20, 25)))

    def test_rejects_wrong_case_and_missing_or_unrelated_journal_even_with_pass_text(self) -> None:
        # Given plausible PASS output; When case/run identity is wrong or absent;
        # Then no other test or historical journal can fill the missing scenario.
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'failure')
        qa.write_json(self.directory / 'native.audit.json', {'runId': 'run_old',
                      'assertions': [{'passed': True}]})
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'happy')
        (self.directory / 'native.audit.json').unlink()
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'happy')

    def test_rejects_failing_behavior_unknown_cleanup_and_corrupt_screenshot(self) -> None:
        # Given independently mutable proof classes; When one breaks; Then refuse.
        qa.write_json(self.directory / 'assertions.json', [{'passed': False}])
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'happy')
        qa.write_json(self.directory / 'assertions.json', [{'passed': True}])
        qa.write_json(self.directory / 'cleanup.json', {'confirmed': False, 'profileRemoved': True})
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'happy')
        qa.write_json(self.directory / 'cleanup.json', {'confirmed': True, 'profileRemoved': True})
        Path(self.image['path']).write_bytes(b'PASS but not an image')
        self.assertRaises(qa.QaError, qa.native_client_acceptance, self.directory, 'happy')


class NativeUiAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        # All rows, artifacts and measurements below are synthetic software fixtures.
        NativeClientAdapterTests.setUp(self)
        from tools import task15_scope, three_qa_native_ui as ui
        self.ui = ui
        self.source = self.directory / 'main.ts'
        self.source.write_text('owned current source', encoding='utf-8')
        fixture_path = Path(__file__).resolve().parents[1] / task15_scope.FIXTURE
        fixture = json.loads(fixture_path.read_bytes())
        scope, checks = fixture['scope'], fixture['checks']
        self.matrix_paths = (task15_scope.ORIGINAL_SCOPE, task15_scope.ORIGINAL_INVENTORY)
        scope_path, original = (self.directory / path for path in self.matrix_paths)
        for target in (scope_path, original):
            target.parent.mkdir(parents=True, exist_ok=True)
        qa.write_json(scope_path, scope)
        qa.write_json(original, {'rows14': [{'id': 'QTP-TEST14'}], 'rows15': scope['rows']})
        card = {'root': str(self.directory), 'inputs': [{'path': 'main.ts', 'sha256': qa.identity(self.source)['sha256']}]}
        card['inputs'].extend({'path': relative.as_posix(), 'sha256': qa.identity(self.directory / relative)['sha256']}
                              for relative in self.matrix_paths)
        qa.write_json(self.directory / 'source-lease-bound-card.json', card)
        qa.write_json(self.directory / 'result.json', dict(self.result, task=15, fullTask15=True,
                      behaviorAssertions=len(checks)))
        qa.write_json(self.directory / 'native.audit.json', {'runIds': ['run_real'], 'assertions': [{'passed': True}],
                      'task15': True, 'incomplete': False, 'artifacts': []})
        qa.write_json(self.directory / 'catalog-state.json', {'formulas': 1})
        qa.write_json(self.directory / 'assertions.json', checks)
        artifacts = self.directory / 'synthetic-row-artifacts'
        artifacts.mkdir()
        bindings = {}
        for index, (old_path, document) in enumerate(fixture['docs'].items()):
            target = artifacts / f'{index}.json'
            qa.write_json(target, document)
            bindings[old_path] = qa.identity(target)
        slots = copy.deepcopy(fixture['slots'])
        for slot in slots:
            slot['artifact'] = bindings[slot['artifact']['path']]
        qa.write_json(self.directory / 'domain-coverage.json',
                      {'rows': 157, 'rejectionDomains': 376, 'totalSlots': 533, 'slots': slots})
        happy = {slot['id']: slot for slot in slots if slot['domain'] == 'happy'}
        self.coverage = {'task': 15, 'case': 'happy', 'inventory': {'path': str(original), 'sha256': qa.identity(original)['sha256']},
            'criteria': [{'id': row['id'], 'passed': True, 'assertionNames': happy[row['id']]['assertionNames'],
                          'artifact': happy[row['id']]['artifact']} for row in scope['rows']]}
        qa.write_json(self.directory / 'coverage.json', self.coverage)
        matrix = []
        for width, height in ((1366, 900), (1920, 1080)):
            for theme in ('light', 'dark'):
                for zoom in (1, 2):
                    matrix.append({'width': width, 'height': height, 'theme': theme, 'zoom': zoom,
                        'base': {'dpr': 1, 'width': width, 'height': height},
                        'actual': {'dpr': zoom, 'width': width / zoom, 'height': height / zoom, 'scale': 1}})
        qa.write_json(self.directory / 'shipping-summary.json', {'mode': 'current-shipping', 'incomplete': False,
                      'phase': 'current-candidate-task15-acceptance-20261104T020000Z', 'cadenceDistinct': 611,
                      'downloadFiles': 9, 'downloadMetric': {'exportIntents': 3, 'fileTypesPerExport': 3,
                      'browserDownloadEvents': 9, 'savedFiles': 9}, 'applications': 7, 'admissions': 9,
                      'matrixScenarios': matrix})
        raw_proxy = self.directory / 'raw-proxy'
        raw_proxy.mkdir()
        response = raw_proxy / 'synthetic.response.bin'
        response.write_bytes(b'{"synthetic":true}')
        response_identity = qa.identity(response)
        qa.write_json(self.directory / 'original-response-verification.json', {'verified': 1, 'faults': [],
                      'index': [{'id': 'synthetic', 'sha256': response_identity['sha256'], 'bytes': response_identity['bytes']}],
                      'records': [{'shippingId': 'synthetic', 'bodyDeferred': False, 'response': {'synthetic': True},
                                   'responseBodySha256': response_identity['sha256'], 'responseBodyBytes': response_identity['bytes']}]})
        self.first_clock = '2026-11-04T02:00:00.000Z'
        patched_root = patch.object(qa, 'ROOT', self.directory)
        patched_root.start()
        self.addCleanup(patched_root.stop)

    def test_owned_wait_handles_repeated_identity_without_omitting_other_process(self) -> None:
        # Given repeated inventory observations of the same owned PID/birth.
        from types import SimpleNamespace
        owned = self.directory / 'owned-processes.json'
        one = {'pid': 11, 'creationFileTime': 'birth-11'}
        two = {'pid': 22, 'creationFileTime': 'birth-22'}
        qa.write_json(owned, [{'identities': [one, one, two]}])
        opened, waited = [], set()

        class Handle:
            def __init__(self, pid):
                self.pid, self.closed = pid, False
            def __int__(self):
                return self.pid
            def close(self):
                self.closed = True

        def open_process(_flags, _inherit, pid):
            handle = Handle(pid)
            opened.append(handle)
            return handle

        def wait_all(handles, _all, _remaining):
            identities = [int(handle) for handle in handles]
            if len(identities) != len(set(identities)):
                raise OSError(87, 'WaitAll cannot contain the same kernel process twice')
            waited.update(identities)
            return 0

        api = SimpleNamespace(OpenProcess=open_process, error=OSError)
        events = SimpleNamespace(WaitForMultipleObjects=wait_all, WaitForSingleObject=lambda handle, timeout: 0, WAIT_OBJECT_0=0)
        identity = SimpleNamespace(process_identity=lambda pid, _handle, **_options: {'creationFileTime': 'birth-' + str(pid)})
        with patch.dict(sys.modules, {'win32api': api, 'win32event': events,
                'tests.workbench_service.native_client_qa_fixture': identity}):
            self.ui.wait_owned(owned)
        # Then the actual WaitAll precondition holds, every owner was waited and handles closed.
        self.assertEqual(waited, {11, 22})
        self.assertTrue(opened and all(handle.closed for handle in opened))

    def test_actual_artifacts_admit_only_the_exact_task_and_case(self) -> None:
        # Given independently retained behavior, image, source and journal fixtures.
        # When the task/case match, Then admit them; another case cannot reuse proof.
        self.assertEqual(len(self.ui.acceptance(self.directory, 15, 'happy', self.first_clock)), 2)
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 14, 'happy', self.first_clock)
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'failure', self.first_clock)
        # A different, absent or historical opening clock cannot reuse the retained phase.
        for clock in ('2026-11-04T03:00:00.000Z', None, '2026-11-03T09:14:37.158Z'):
            with self.subTest(clock=clock):
                self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', clock)

    def test_missing_catalog_or_full_coverage_refuses_partial_completion(self) -> None:
        # Given a successful local scenario; When full coverage or catalog is absent.
        # Then reject instead of promoting a scoped run into full Task14/15 completion.
        (self.directory / 'coverage.json').unlink()
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', self.first_clock)
        qa.write_json(self.directory / 'coverage.json', self.coverage)
        qa.write_json(self.directory / 'catalog-state.json', {'formulas': 0})
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', self.first_clock)

    def test_matrix_card_rejects_missing_or_changed_original_input(self) -> None:
        card_path = self.directory / 'source-lease-bound-card.json'
        card = json.loads(card_path.read_bytes())
        for relative in self.matrix_paths:
            with self.subTest(path=relative):
                missing = dict(card, inputs=[row for row in card['inputs'] if row['path'] != relative.as_posix()])
                qa.write_json(card_path, missing)
                with self.assertRaisesRegex(qa.QaError, 'matrix source card'):
                    self.ui.acceptance(self.directory, 15, 'happy', self.first_clock)
                qa.write_json(card_path, card)
                target = self.directory / relative
                original = target.read_bytes()
                target.write_bytes(b'changed matrix')
                with self.assertRaisesRegex(qa.QaError, 'matrix source card'):
                    self.ui.acceptance(self.directory, 15, 'happy', self.first_clock)
                target.write_bytes(original)

    def test_browser_image_path_normalization_preserves_exact_byte_validation(self) -> None:
        # Given browser paths using URL-style separators on Windows.
        images_file = self.directory / 'images.json'
        images = json.loads(images_file.read_bytes())
        for image in images:
            image['path'] = Path(image['path']).as_posix()
        qa.write_json(images_file, images)
        self.assertEqual(len(self.ui.acceptance(self.directory, 15, 'happy', self.first_clock)), 2)
        # When bytes change, the normalized path must still reject stale proof.
        Path(images[0]['path']).write_bytes(b'changed PNG bytes')
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', self.first_clock)

    def test_stale_source_or_unconfirmed_journal_refuses_retagged_evidence(self) -> None:
        # Given current captured source and a declared passing result.
        # When bytes drift or the journal audit fails, Then no retagged PASS is admitted.
        original = self.source.read_bytes()
        self.source.write_bytes(b'changed source')
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', self.first_clock)
        self.source.write_bytes(original)
        qa.write_json(self.directory / 'native.audit.json', {'runIds': ['run_real'], 'assertions': [{'passed': False}]})
        self.assertRaises(qa.QaError, self.ui.acceptance, self.directory, 15, 'happy', self.first_clock)


class DeliveredDispatchTests(unittest.TestCase):
    def test_task16_cleanup_failure_survives_central_finalization(self) -> None:
        from tools import three_qa_scene
        directory = fixture_directory(self, 'dispatch-scene-cleanup-')
        context = directory / 'context.json'
        qa.write_json(context, {'checkoutRoot': str(directory), 'evidenceRoot': str(directory / '.omo/runs')})
        runner = qa.Runner(context, 16, 'happy')

        def invoked(actual_runner, actual_case):
            actual_runner.check('fixture dispatch reached', True)
            actual_runner.report['tests'].append({'name': 'cleanup fixture', 'assertions': 1, 'outcome': 'passed'})
            actual_runner.report['cleanup']['confirmed'] = False

        with patch.object(runner, 'preflight'), patch.object(three_qa_scene, 'run', side_effect=invoked):
            code = runner.execute(16, 'happy')
        self.assertEqual(code, 1)
        self.assertFalse(runner.report['cleanup']['confirmed'])
        self.assertEqual(runner.report['status'], 'FAIL')

    def test_task19_and20_dispatch_exact_delivered_helper_for_both_cases(self) -> None:
        # Given the real Runner with isolated metadata and imported helper modules.
        from tools import three_qa_geometry, three_qa_cfd
        for task, module in ((19, three_qa_geometry), (20, three_qa_cfd)):
            for case in ('happy', 'failure'):
                with self.subTest(task=task, case=case):
                    directory = fixture_directory(self, f'dispatch-{task}-{case}-')
                    metadata = directory / '.omo'
                    metadata.mkdir()
                    context = metadata / 'context.json'
                    qa.write_json(context, {'checkoutRoot': str(directory), 'evidenceRoot': str(metadata / 'runs')})
                    runner = qa.Runner(context, task, case)
                    seen = []
                    def invoked(actual_runner, actual_case):
                        self.assertIs(actual_runner, runner)
                        self.assertEqual(actual_case, case)
                        seen.append(actual_case)
                        actual_runner.check('actual helper dispatch reached', True)
                        actual_runner.report['tests'].append({'name': 'routing fixture only', 'assertions': 2, 'outcome': 'passed'})
                    # When the real task match dispatches through the helper seam.
                    with patch.object(runner, 'preflight'), patch.object(module, 'run', side_effect=invoked):
                        code = runner.execute(task, case)
                    # Then exactly the selected helper/case executed; this is no native QA claim.
                    self.assertEqual(seen, [case])
                    self.assertEqual(code, 0)
                    self.assertEqual(qa.availability(task), ('IMPLEMENTED', 0))


class Task20AdapterTests(unittest.TestCase):
    def test_helper_uses_running_cli_exception_class(self) -> None:
        # Given either import or CLI execution; When loading the helper; Then
        # its exceptions belong to the same canonical module as the executor.
        from tools import three_qa_cfd
        entry = sys.modules['__main__']
        self.assertIs(three_qa_cfd.qa, qa)
        if Path(getattr(entry, '__file__', '')).resolve() == Path(qa.__file__).resolve():
            self.assertIs(qa, entry)
            self.assertIs(three_qa_cfd.qa.QaError, entry.QaError)

    def test_task20_delegates_both_cases_and_retains_helper_failure(self) -> None:
        # Given the existing helper raises a QA failure; When central task20
        # dispatches each case; Then delegation and the canonical FAIL survive.
        from tools import three_qa_cfd
        root = fixture_directory(self, 'central-cfd-')
        context = root / 'context.json'
        qa.write_json(context, {'checkoutRoot': str(root), 'evidenceRoot': str(root / '.omo/runs')})
        for case in ('happy', 'failure'):
            with self.subTest(case=case):
                runner = qa.Runner(context, 20, case)
                with patch.object(runner, 'preflight'), patch.object(three_qa_cfd, 'run',
                        side_effect=qa.QaError('injected helper rejection', 'CFD_REJECTED')) as helper:
                    code = runner.execute(20, case)
                helper.assert_called_once_with(runner, case)
                self.assertEqual(qa.availability(20), ('IMPLEMENTED', 0))
                self.assertEqual(code, 1)
                self.assertEqual(runner.report['status'], 'FAIL')
                self.assertEqual(runner.report['errorCode'], 'CFD_REJECTED')


class PostflightTests(unittest.TestCase):
    def test_after_preflight_drift_rejected_for_each_binding_class(self) -> None:
        # Given owned file/metadata copies; When one changes in the scenario;
        # Then the real Runner and verdict reject it after successful preflight.
        for kind in ('stable', 'input', 'tool', 'receipt', 'binary', 'compiler', 'build', 'configure',
                     'derived', 'context', 'source', 'native-source', 'HEAD', 'mapping'):
            with self.subTest(kind=kind):
                root = fixture_directory(self, 'postflight-' + kind + '-')
                (root / 'src').mkdir()
                source = root / 'src/test.txt'
                source.write_text('owned source')
                native_source = root / 'src/test.cpp'
                native_source.write_text('owned native source')
                metadata = root / '.omo/fixture'
                metadata.mkdir(parents=True)
                bindings = {}
                for name in ('input', 'tool', 'binary', 'compiler', 'configure', 'build', 'derived'):
                    file = metadata / name
                    file.write_text('owned ' + name)
                    bindings[name] = qa.identity(file)
                head = metadata / 'HEAD'
                head.write_text('1' * 40)
                maps = metadata / 'maps.json'
                qa.write_json(maps, ['owned original mapping'])
                recipe = metadata / 'native.json'
                qa.write_json(recipe, {'sourceRoot': str(root), 'sources': qa.native_inventory(root),
                              'compiler': bindings['compiler'], 'configure': bindings['configure'],
                              'build': bindings['build'], 'binaries': {'fixture': bindings['binary']}})
                context = metadata / 'context.json'
                qa.write_json(context, {'schema': 'three-qa-context-1', 'checkoutRoot': str(root),
                    'evidenceRoot': str(root / '.omo/runs'), 'head': head.read_text(), 'branch': 'fixture',
                    'candidate': {'sources': qa.source_inventory(root)},
                    'tools': {'python': qa.identity(qa.PYTHON), 'node': qa.identity(qa.NODE),
                              'git': bindings['tool'], 'rtk': bindings['tool']},
                    'inputs': {'fixture': bindings['input']}, 'native': {'receipt': qa.identity(recipe)},
                    'derivedFrom': [bindings['derived']], 'driveMappings': json.loads(maps.read_text())})
                runner = qa.Runner(context, 1, 'happy')
                targets = {name: Path(binding['path']) for name, binding in bindings.items()}
                targets.update(receipt=recipe, context=context, source=source,
                               **{'native-source': native_source, 'HEAD': head, 'mapping': maps})
                def action(case: str) -> None:
                    runner.check('after preflight reached', True)
                    if kind != 'stable':
                        targets[kind].write_text('["changed"]' if kind == 'mapping' else 'changed')
                def git_read(argv, **kwargs) -> bytes:
                    # Only OS metadata reads are projected onto owned copies.
                    return (head.read_bytes() if argv[1] == 'rev-parse' else b'fixture' if argv[1] == 'branch' else b'')
                with patch.object(qa, 'ROOT', root), patch.object(Path, 'cwd', return_value=root), \
                     patch.object(qa, 'drive_mappings', side_effect=lambda: json.loads(maps.read_text())), \
                     patch.object(runner, 'command', side_effect=git_read), patch.object(runner, 'baseline', side_effect=action):
                    code = runner.execute(1, 'happy')
                self.assertTrue(any(row['name'] == 'after preflight reached' for row in runner.report['assertions']))
                self.assertEqual(code, 0 if kind == 'stable' else 1)
                self.assertEqual(runner.report['status'], 'PASS' if kind == 'stable' else 'FAIL')
                if kind != 'stable':
                    diagnostic = ('assertion failed: postflight HEAD' if kind == 'HEAD' else
                                  'assertion failed: postflight drive mapping identity' if kind == 'mapping' else
                                  'candidate source inventory changed: src/test.txt' if kind == 'source' else
                                  'native build source inventory differs from current primary candidate' if kind == 'native-source' else
                                  'missing, empty or stale file: ' + str(targets[kind]))
                    self.assertEqual(runner.report['error'], diagnostic)



class Task14ReleaseReuseTests(unittest.TestCase):
    """Metadata guard fixtures only; these bytes are never executed as a worker."""
    def setUp(self) -> None:
        self.owner = fixture_directory(self, 'task14-release-')
        self.primary = self.owner / 'primary'
        self.origin = self.owner / 'vehicle-three-reference'
        for root in (self.primary, self.origin):
            (root / 'src').mkdir(parents=True)
        (self.primary / 'src/input.cpp').write_bytes(b'int input = 7;\r\n')
        (self.origin / 'src/input.cpp').write_bytes(b'int input = 7;\n')
        self.worker = self.origin / '.omo/build/repair-20261101T110827Z/20-runtime-completion/native/vehicle_workbench_worker.exe'
        self.worker.parent.mkdir(parents=True)
        self.worker.write_bytes(b'owned metadata guard fixture, never executed')
        self.recipe = self.owner / 'receipt.json'
        self.document = {'sourceRoot': str(self.origin), 'sources': qa.native_inventory(self.origin),
            'binaries': {'vehicle_workbench_worker': qa.identity(self.worker)}}
        qa.write_json(self.recipe, self.document)
        self.binding = qa.identity(self.recipe)
        self.receipt_pin = patch.object(qa, 'TASK14_RELEASE_RECEIPT_SHA256', self.binding['sha256'])
        self.worker_pin = patch.object(qa, 'TASK14_RELEASE_WORKER_SHA256', qa.identity(self.worker)['sha256'])
        self.receipt_pin.start()
        self.worker_pin.start()
        self.addCleanup(self.receipt_pin.stop)
        self.addCleanup(self.worker_pin.stop)

    def test_task14_reuse_accepts_only_newline_equivalent_content(self) -> None:
        self.assertEqual(qa.require_task14_release(self.primary, self.binding), str(self.worker.resolve()))
        (self.primary / 'src/input.cpp').write_bytes(b'int input = 8;\r\n')
        self.assertRaisesRegex(qa.QaError, 'source content changed', qa.require_task14_release, self.primary, self.binding)

    def test_task14_reuse_rejects_extra_or_changed_origin_native_source(self) -> None:
        (self.primary / 'src/extra.cpp').write_bytes(b'int extra;')
        self.assertRaisesRegex(qa.QaError, 'inventory changed', qa.require_task14_release, self.primary, self.binding)
        (self.primary / 'src/extra.cpp').unlink()
        (self.origin / 'src/input.cpp').write_bytes(b'int input = 9;\n')
        self.assertRaisesRegex(qa.QaError, 'native build source inventory', qa.require_task14_release, self.primary, self.binding)

    def test_task14_reuse_rejects_changed_worker_and_stale_receipt(self) -> None:
        self.worker.write_bytes(b'changed executable bytes')
        self.assertRaisesRegex(qa.QaError, 'missing, empty or stale file', qa.require_task14_release, self.primary, self.binding)
        self.recipe.write_bytes(b'changed receipt bytes')
        self.assertRaisesRegex(qa.QaError, 'missing, empty or stale file', qa.require_task14_release, self.primary, self.binding)

    def test_task14_reuse_rejects_foreign_worker_path_even_with_same_bytes(self) -> None:
        foreign = self.owner / 'foreign.exe'
        foreign.write_bytes(self.worker.read_bytes())
        self.document['binaries']['vehicle_workbench_worker'] = qa.identity(foreign)
        qa.write_json(self.recipe, self.document)
        binding = qa.identity(self.recipe)
        with patch.object(qa, 'TASK14_RELEASE_RECEIPT_SHA256', binding['sha256']):
            self.assertRaisesRegex(qa.QaError, 'worker path or identity', qa.require_task14_release, self.primary, binding)

    def test_task20_cannot_opt_into_task14_reference_reuse(self) -> None:
        context = self.owner / 'context.json'
        qa.write_json(context, {'checkoutRoot': str(self.primary), 'evidenceRoot': str(self.primary / '.omo/evidence'),
            'native': {'receipt': self.binding}, 'task14_15': {'reuseReferenceRelease': True}})
        runner = qa.Runner(context, 20, 'happy')
        self.assertRaisesRegex(qa.QaError, 'native origin is primary', runner.native, 'vehicle_workbench_worker')

    def release_runner(self, task: int) -> qa.Runner:
        context = self.owner / 'context.json'
        qa.write_json(context, {'schema': 'three-qa-context-1', 'checkoutRoot': str(self.primary),
            'evidenceRoot': str(self.primary / '.omo/evidence'), 'head': 'fixture', 'branch': 'fixture',
            'candidate': {'sources': qa.source_inventory(self.primary)}, 'driveMappings': {},
            'tools': {'python': qa.identity(qa.PYTHON), 'node': qa.identity(qa.NODE),
                      'git': self.binding},
            'native': {'receipt': self.binding}, 'task14_15': {'reuseReferenceRelease': True}})
        return qa.Runner(context, task, 'happy')

    def test_preflight_accepts_reference_release_when_task14(self) -> None:
        runner = self.release_runner(14)
        with patch.object(qa, 'ROOT', self.primary), \
             patch.object(Path, 'cwd', return_value=self.primary), \
             patch.object(qa, 'drive_mappings', return_value={}), \
             patch.object(runner, 'command', return_value=b'fixture'):
            runner.preflight()
        self.assertTrue(runner.report['bindingChecks'][0]['completed'])
        self.assertEqual(runner.report['nativeBuildOrigin'],
            'authorized reference Release; not a current ROOT native build')

    def test_task15_reference_metadata_cannot_bypass_runtime_authorization(self) -> None:
        runner = self.release_runner(15)
        with patch.object(runner, 'command') as command, \
             self.assertRaisesRegex(qa.QaError, 'runtime authorization'):
            runner.preflight()
        command.assert_not_called()
        self.assertNotIn('bindingChecks', runner.report)

    def test_native_lookup_returns_pinned_worker_when_task14_or_task15(self) -> None:
        # Given the authorized reference fixture; When looking up the worker;
        # Then both tasks receive exactly the pinned origin binary and receipt.
        for task in (14, 15):
            with self.subTest(task=task):
                runner = self.release_runner(task)
                self.assertEqual(runner.native('vehicle_workbench_worker'), str(self.worker.resolve()))
                self.assertEqual(runner.report['nativeBuild'], self.binding)
                self.assertEqual(runner.report['binaries'], [qa.identity(self.worker)])

    def test_reference_reuse_rejects_other_binary_when_task14_or_task15(self) -> None:
        # Given worker-only authorization; When requesting another executable;
        # Then neither task can use the reference Release to launch it.
        for task in (14, 15):
            with self.subTest(task=task):
                runner = self.release_runner(task)
                self.assertRaises(qa.QaError, runner.native, 'vehicle_cli')
                self.assertEqual(runner.report['commands'], [])




class Task15RootBuildTests(unittest.TestCase):
    """Owned metadata guard fixtures; no fixture executable is launched."""
    def setUp(self) -> None:
        self.owner = fixture_directory(self, 'task15-root-build-')
        self.root = self.owner / 'primary'
        (self.root / 'src').mkdir(parents=True)
        (self.root / 'src/input.cpp').write_bytes(b'int task15_input = 7;')
        self.build = self.root / '.omo/build/task-9-qa/core-20261102T065702Z/task15/fresh'
        self.build.mkdir(parents=True)
        self.worker = self.build / 'vehicle_workbench_worker.exe'
        self.worker.write_bytes(b'non-executable owned metadata fixture')
        self.compiler = self.owner / 'compiler.fixture'
        self.compiler.write_bytes(b'compiler identity fixture')
        self.recipe = self.owner / 'native-receipt.json'
        self.document = {'sourceRoot': str(self.root), 'sources': qa.native_inventory(self.root),
            'buildRoot': str(self.build), 'buildType': 'Release', 'compiler': qa.identity(self.compiler),
            'binaries': {'vehicle_workbench_worker': qa.identity(self.worker)}}
        qa.write_json(self.recipe, self.document)

    def runner(self, task: int, build: Path | None = None) -> qa.Runner:
        context = self.owner / ('context-' + str(task) + '.json')
        qa.write_json(context, {'checkoutRoot': str(self.root), 'evidenceRoot': str(self.root / '.omo/evidence'),
            'native': {'receipt': qa.identity(self.recipe)},
            'task14_15': {'nativeBuildRoot': str(self.build if build is None else build)}})
        return qa.Runner(context, task, 'happy')

    def test_fresh_generic_release_is_usable_by_affected9_not_shipping15(self) -> None:
        runner = self.runner(9)
        self.assertEqual(runner.native('vehicle_workbench_worker'), str(self.worker))
        self.assertEqual(runner.report['commands'], [])
        runner = self.runner(15)
        with self.assertRaisesRegex(qa.QaError, 'qualified producer proof'):
            runner.native('vehicle_workbench_worker')
        self.assertEqual(runner.report['commands'], [])

    def test_task15_missing_or_wrong_type_producer_is_an_explicit_rejection(self) -> None:
        for value in (None, {}, [], 'qualified', True):
            with self.subTest(value=value):
                document = dict(self.document, qualifiedProducer=value)
                qa.write_json(self.recipe, document)
                runner = self.runner(15)
                with self.assertRaisesRegex(qa.QaError, 'qualified producer proof'):
                    runner.native('vehicle_workbench_worker')
                self.assertEqual(runner.report['commands'], [])

    def test_task14_can_use_exact_registered_frozen_task15_release(self) -> None:
        runner = self.runner(14)
        self.assertEqual(runner.native('vehicle_workbench_worker'), str(self.worker))
        self.assertEqual(runner.report['commands'], [])

    def test_task14_registration_rejects_foreign_root_debug_and_changed_recipe(self) -> None:
        for directory in (self.root / '.omo/build', self.owner / 'foreign',
                          self.root / '.omo/build/task-9-qa/core-20261102T065702Z/task8'):
            with self.subTest(directory=directory):
                self.assertRaises(qa.QaError, self.runner(14, directory).native, 'vehicle_workbench_worker')
        for mutation in ({'buildType': 'Debug'}, {'buildRoot': str(self.build.parent)}):
            with self.subTest(mutation=mutation):
                qa.write_json(self.recipe, dict(self.document, **mutation))
                self.assertRaises(qa.QaError, self.runner(14).native, 'vehicle_workbench_worker')

    def test_task14_registration_rejects_changed_native_input(self) -> None:
        (self.root / 'src/input.cpp').write_bytes(b'int task15_input = 8;')
        self.assertRaises(qa.QaError, self.runner(14).native, 'vehicle_workbench_worker')

    def test_task15_registration_cannot_expand_to_shared_or_foreign_roots(self) -> None:
        for directory in (self.root / '.omo/build', self.owner / 'foreign',
                          self.root / '.omo/build/core-20261102T065702Z/task15',
                          self.root / '.omo/build/task-9-qa/core-20261102T065702Z/task8'):
            with self.subTest(directory=directory):
                self.assertRaises(qa.QaError, self.runner(15, directory).native, 'vehicle_workbench_worker')

    def test_task15_release_rejects_changed_native_input_or_recipe_build_root(self) -> None:
        self.document['buildRoot'] = str(self.build.parent)
        qa.write_json(self.recipe, self.document)
        self.assertRaises(qa.QaError, self.runner(15).native, 'vehicle_workbench_worker')
        self.document['buildRoot'] = str(self.build)
        qa.write_json(self.recipe, self.document)
        (self.root / 'src/input.cpp').write_bytes(b'int task15_input = 8;')
        self.assertRaises(qa.QaError, self.runner(15).native, 'vehicle_workbench_worker')


class H14RecorderRegressionTests(unittest.TestCase):
    def test_recorded_pass_matches_actual_strict_assertion_for_captured_pairs_and_controls(self) -> None:
        directory = fixture_directory(self, 'h14-recorder-')
        source = Path(os.environ.get('H14_RECORDER_SOURCE',
            str(qa.ROOT / 'workbench/tests/native-ui-integration.browser.test.mjs')))
        # This permanent seed preserves the exact QTP-0536 captured key order and values.
        captured = [{'name': 'QTP-0536 captured chassis.base',
            'observed': {'brake': 0.01, 'dragAreaM2': 0.12, 'durationS': 0.18, 'frictionCoefficient': 0.79,
                'massKg': 1453, 'rollingCoefficient': 0.001, 'stepS': 0.002, 'throttle': 0.42,
                'wheelRadiusM': 0.315, 'windMps': 1.2},
            'expected': {'massKg': 1453, 'wheelRadiusM': 0.315, 'dragAreaM2': 0.12,
                'rollingCoefficient': 0.001, 'frictionCoefficient': 0.79, 'durationS': 0.18,
                'stepS': 0.002, 'throttle': 0.42, 'brake': 0.01, 'windMps': 1.2}}]
        if captured_path := os.environ.get('H14_CAPTURED_PAIRS'):
            captured = json.loads(Path(captured_path).read_bytes())
        pairs = directory / 'captured-pairs.json'
        qa.write_json(pairs, captured)
        script = directory / 'recorder-regression.mjs'
        script.write_text("""import assert from 'node:assert/strict';
import {isDeepStrictEqual} from 'node:util';
import {readFile,writeFile} from 'node:fs/promises';
const pairs=JSON.parse(await readFile(process.argv[2],'utf8'));
const source=await readFile(process.argv[3],'utf8');
const line=source.split('\\n').find(s=>s.includes('const check=(actual,expected,name,'));
assert.ok(line,'exercise the actual production recorder body');
const observations=[];
function exercise(observed,expected,name,equal){
  const checks=[];
  const check=Function('checks','assert','isDeepStrictEqual',line+';return check;')(checks,assert,isDeepStrictEqual);
  let threw=false;
  try{check(observed,expected,name);}catch(error){assert.equal(error.code,'ERR_ASSERTION');threw=true;}
  assert.equal(checks.length,1,'exactly one actual recorder entry');
  const row=checks[0];
  observations.push({name,recordedPassed:row.passed,actualStrictAssertionPassed:!threw,
    expectedEqual:equal,passed:row.passed===equal&&(!threw)===equal});
}
for(const pair of pairs)exercise(pair.observed,pair.expected,pair.name,true);
exercise({massKg:1453},{massKg:1454},'changed value',false);
exercise({massKg:1453},{massKg:'1453'},'changed numeric type',false);
exercise({samples:[1,2]},{samples:[2,1]},'changed array order',false);
exercise({value:1,unit:'m'},{value:1,unit:'kg'},'changed unit',false);
exercise(Object.assign(Object.create(null),{massKg:1453}),{massKg:1453},'different prototype',false);
exercise({value:-0},{value:0},'signed zero remains strict',false);
const failures=observations.filter(r=>!r.passed);
await writeFile(process.argv[4],JSON.stringify({sourceLine:line,capturedPairs:pairs.length,
  controls:6,observations,failures:failures.length},null,2)+'\\n');
console.log(JSON.stringify({capturedPairs:pairs.length,controls:6,failures:failures.length}));
assert.equal(failures.length,0,JSON.stringify(failures));
""", encoding='utf-8')
        argv = ['rtk', str(qa.NODE), str(script), str(pairs), str(source), str(directory / 'observed.json')]
        result = subprocess.run(argv, cwd=qa.ROOT, capture_output=True, timeout=30, check=False)
        (directory / 'stdout.txt').write_bytes(result.stdout)
        (directory / 'stderr.txt').write_bytes(result.stderr)
        qa.write_json(directory / 'invocation.json', {'argv': argv, 'exitCode': result.returncode,
            'source': qa.identity(source), 'capturedInput': qa.identity(pairs), 'timeoutSeconds': 30})
        self.assertEqual(result.returncode, 0, result.stdout.decode('utf-8') + result.stderr.decode('utf-8'))


class H14CleanupRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        from types import SimpleNamespace
        from tools import three_qa_native_ui
        self.ui = three_qa_native_ui
        self.directory = fixture_directory(self, 'h14-cleanup-')
        self.owned = self.directory / 'owned.json'
        self.opened, self.terminated, self.waited = [], [], []
        self.births = {11: '101', 22: '202', 33: '303', 44: '50'}
        self.active = {11, 22, 33, 44}

        class Handle:
            def __init__(handle, pid):
                handle.pid, handle.closed = pid, False
            def __int__(handle):
                return handle.pid
            def close(handle):
                handle.closed = True

        def open_process(flags, inherit, pid):
            handle = Handle(pid)
            self.opened.append(handle)
            return handle

        def wait_all(handles, wait_all, timeout):
            self.waited.extend(int(h) for h in handles)
            return 258 if any(int(h) in self.active for h in handles) else 0

        def terminate(handle, code):
            self.terminated.append(int(handle))
            self.active.discard(int(handle))

        self.api = SimpleNamespace(OpenProcess=open_process, TerminateProcess=terminate, error=OSError)
        self.events = SimpleNamespace(WaitForMultipleObjects=wait_all,
            WaitForSingleObject=lambda h, timeout: 258 if int(h) in self.active else 0,
            WAIT_OBJECT_0=0, WAIT_TIMEOUT=258)
        self.fixture = SimpleNamespace(process_identity=lambda pid, handle, **options:
            {'pid': pid, 'creationFileTime': self.births[pid]},
            observe=lambda pid: {'pid': pid, 'creationFileTime': self.births[pid],
                'imageProcessExitConfirmed': pid not in self.active})
        modules = patch.dict(sys.modules, {'win32api': self.api, 'win32event': self.events,
            'tests.workbench_service.native_client_qa_fixture': self.fixture})
        modules.start()
        self.addCleanup(modules.stop)

    def test_owned_root_and_late_updater_exit_without_touching_reused_or_external(self) -> None:
        root = {'pid': 11, 'creationFileTime': '101', 'ownership': 'root'}
        late = {'pid': 22, 'creationFileTime': '202', 'ownership': 'verified_descendant',
                'executable': 'GoogleUpdater/updater.exe'}
        reused = {'pid': 33, 'creationFileTime': '300', 'ownership': 'verified_descendant'}
        external = {'pid': 44, 'creationFileTime': '50', 'ownership': 'external_preexisting'}
        qa.write_json(self.owned, [{'identities': [root, root, late, reused, external]}])
        self.ui.wait_owned(self.owned)
        self.assertEqual(set(self.terminated), {11, 22})
        self.assertEqual(self.active, {33, 44})
        self.assertNotIn(33, self.waited)
        self.assertTrue(all(h.closed for h in self.opened))
        receipt = json.loads((self.directory / 'owned-wait.json').read_bytes())
        self.assertTrue(receipt['confirmed'])
        self.assertEqual(receipt['graceMs'], 15000)
        self.assertEqual({r['state'] for r in receipt['observations']},
            {'terminated_owned', 'reused_foreign_not_touched', 'external_preexisting'})
        self.ui.cleanup(self.owned, self.directory / 'cleanup-audit.json')
        self.assertTrue(json.loads((self.directory / 'cleanup-audit.json').read_bytes())['confirmed'])

    def test_timeout_names_the_active_verified_generation_and_retains_failure_receipt(self) -> None:
        expected = {'pid': 22, 'creationFileTime': '202', 'ownership': 'verified_descendant',
                    'executable': 'late-child.exe'}
        qa.write_json(self.owned, [{'label': 'browser-before-close', 'identities': [expected]}])
        self.api.TerminateProcess = lambda handle, code: self.terminated.append(int(handle))
        with self.assertRaisesRegex(qa.QaError, '22.*202.*late-child'):
            self.ui.wait_owned(self.owned)
        receipt = json.loads((self.directory / 'owned-wait.json').read_bytes())
        self.assertFalse(receipt['confirmed'])
        self.assertEqual(receipt['activeIdentities'], [expected])
        self.assertTrue(all(h.closed for h in self.opened))

    def test_unknown_ownership_is_never_killed_or_reported_clean(self) -> None:
        expected = {'pid': 22, 'creationFileTime': '202', 'ownership': 'unknown'}
        qa.write_json(self.owned, [{'identities': [expected]}])
        with self.assertRaisesRegex(qa.QaError, 'UNKNOWN'):
            self.ui.wait_owned(self.owned)
        self.assertEqual(self.terminated, [])
        self.assertEqual(self.opened, [])
        with self.assertRaises(qa.QaError):
            self.ui.cleanup(self.owned, self.directory / 'cleanup-audit.json')
        self.assertFalse(json.loads((self.directory / 'cleanup-audit.json').read_bytes())['confirmed'])

    def test_inaccessible_handle_retains_unknown_receipt(self) -> None:
        class AccessDenied(OSError):
            winerror = 5
        self.api.error = AccessDenied
        def deny(flags, inherit, pid):
            raise AccessDenied('injected access denied')
        self.api.OpenProcess = deny
        expected = {'pid': 22, 'creationFileTime': '202', 'ownership': 'verified_descendant'}
        qa.write_json(self.owned, [{'identities': [expected]}])
        with self.assertRaisesRegex(qa.QaError, 'UNKNOWN'):
            self.ui.wait_owned(self.owned)
        receipt = json.loads((self.directory / 'owned-wait.json').read_bytes())
        self.assertFalse(receipt['confirmed'])
        self.assertEqual(receipt['unknownIdentities'], [expected])
        self.assertEqual(self.terminated, [])

    def test_failed_wait_retains_unknown_without_termination(self) -> None:
        qa.write_json(self.owned, [{'identities': [
            {'pid': 22, 'creationFileTime': '202', 'ownership': 'verified_descendant'}]}])
        self.events.WaitForMultipleObjects = lambda handles, wait_all, timeout: -1
        with self.assertRaisesRegex(qa.QaError, 'UNKNOWN'):
            self.ui.wait_owned(self.owned)
        receipt = json.loads((self.directory / 'owned-wait.json').read_bytes())
        self.assertFalse(receipt['confirmed'])
        self.assertEqual(receipt['observations'][0]['graceWaitResult'], -1)
        self.assertEqual(self.terminated, [])


class H14InventoryRegressionTests(unittest.TestCase):
    def test_observe_checks_exit_even_when_executable_remains_queryable(self) -> None:
        from unittest.mock import Mock
        from tests.workbench_service import native_client_qa_fixture as fixture
        directory = fixture_directory(self, 'h14-observe-')
        with patch.object(fixture.win32api, 'OpenProcess', return_value=Mock(__int__=lambda handle: 11)), \
                patch.object(fixture, 'process_identity', return_value={
                    'pid': 11, 'creationFileTime': '101', 'executable': 'queryable.exe'}), \
                patch.object(fixture.win32event, 'WaitForSingleObject', return_value=0) as wait:
            exited = fixture.observe(11)
            self.assertTrue(exited['imageProcessExitConfirmed'])
            wait.return_value = 258
            alive = fixture.observe(11)
            self.assertFalse(alive['imageProcessExitConfirmed'])
        qa.write_json(directory / 'observe.json', {'exited': exited, 'alive': alive})

    def test_inventory_binds_parent_birth_and_rejects_reused_root(self) -> None:
        from unittest.mock import Mock
        from tests.workbench_service import native_client_qa_fixture as fixture
        directory = fixture_directory(self, 'h14-inventory-')
        entries = iter([(11, 1), (22, 11), (33, 11), (44, 33)])
        births = {11: '101', 22: '202', 33: '50', 44: '60'}
        kernel = Mock()
        kernel.CreateToolhelp32Snapshot.return_value = 99

        def next_entry(snapshot, pointer):
            row = next(entries, None)
            if row is None:
                return False
            pointer._obj.pid, pointer._obj.parent = row
            return True

        kernel.Process32FirstW.side_effect = next_entry
        kernel.Process32NextW.side_effect = next_entry
        with patch.object(fixture.ctypes, 'WinDLL', return_value=kernel), \
                patch.object(fixture.win32event, 'WaitForSingleObject', return_value=258), \
                patch.object(fixture, 'process_identity', side_effect=lambda pid, handle, **options:
                    {'pid': pid, 'creationFileTime': births[pid]}), \
                patch.object(fixture.win32api, 'OpenProcess') as open_process:
            open_process.side_effect = lambda flags, inherit, pid: Mock(__int__=lambda handle: pid)
            result = fixture.inventory(11, '101')
            self.assertEqual({r['pid']: r['ownership'] for r in result},
                {11: 'root', 22: 'verified_descendant', 33: 'external_preexisting', 44: 'external_preexisting'})
            qa.write_json(directory / 'inventory.json', result)
            entries = iter([(11, 1), (22, 11), (33, 11), (44, 33)])
            with patch.object(fixture.win32event, 'WaitForSingleObject', return_value=0):
                expired = fixture.inventory(11, '101')
            self.assertEqual(next(r for r in expired if r['pid'] == 22)['ownership'], 'unknown')
            qa.write_json(directory / 'exited-parent-inventory.json', expired)
            with self.assertRaisesRegex(qa.QaError, 'root.*generation'):
                fixture.inventory(11, '100')


class Task14OwnedShutdownTests(unittest.TestCase):
    def test_waits_only_for_registered_process_generations(self) -> None:
        from tools import three_qa_native_ui
        from tests.workbench_service.native_client_qa_fixture import inventory
        import win32event
        directory = fixture_directory(self, 'task14-owned-wait-')
        command = ['rtk', str(qa.PYTHON), '-X', 'utf8', '-B', '-c',
            'import sys;print("ready",flush=True);sys.stdin.readline()']
        with subprocess.Popen(command, cwd=qa.ROOT, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(), 'ready')
                identities = inventory(child.pid)
                owned = directory / 'owned.json'
                changed = copy.deepcopy(identities)
                for item in changed:
                    if item.get('creationFileTime') is not None:
                        item['creationFileTime'] = str(int(item['creationFileTime']) + 1)
                qa.write_json(owned, [{'identities': changed}])
                with patch.object(win32event, 'WaitForMultipleObjects') as wait:
                    three_qa_native_ui.wait_owned(owned)
                    wait.assert_not_called()
                self.assertIsNone(child.poll())
                qa.write_json(owned, [{'identities': identities}])
                actual_wait = win32event.WaitForMultipleObjects
                def release_and_wait(handles, all_handles, timeout):
                    child.stdin.close()
                    return actual_wait(handles, all_handles, timeout)
                with patch.object(win32event, 'WaitForMultipleObjects', side_effect=release_and_wait) as wait:
                    three_qa_native_ui.wait_owned(owned)
                    self.assertEqual(wait.call_count, 1)
                self.assertEqual(child.wait(timeout=10), 0)
                qa.write_json(directory / 'observed.json', {'command': command,
                    'registeredGenerations': identities, 'reusedGenerationIgnored': True,
                    'actualOwnedHandlesExited': True, 'exitCode': child.returncode})
            finally:
                if not child.stdin.closed:
                    child.stdin.close()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=10)


class Task15TimingTests(unittest.TestCase):
    """Timing metadata tests only: no native, service, build or browser launch."""
    def test_local_clock_bound_and_explicit_post_scenario_flush(self) -> None:
        from tools.three_qa_native_ui import Task15Timing, TimingContext
        directory = fixture_directory(self, 'task15-timing-buffer-')
        output = directory / 'timing.json'
        clock = [10.0]
        trace = Task15Timing(lambda: clock[0])
        metadata = TimingContext(requestId='s1', correlationId='command-1', runId='run_real',
            generation=3, commandSequence=8, deadlineS=40, frozenWallS=30)
        with trace.span('native.call', metadata):
            self.assertFalse(output.exists())
            clock[0] = 12.0
        first = trace.snapshot()['records'][0]
        self.assertEqual(first['durationMs'], 2000)
        self.assertEqual(first['remainingWallMs'], 28000)
        self.assertEqual(first['frozenWallS'], 30)
        for _ in range(8194):
            trace.record('native.message', 12, metadata)
        snapshot = trace.snapshot()
        self.assertEqual(len(snapshot['records']), 8192)
        self.assertEqual(snapshot['dropped'], 3)
        snapshot['records'][0]['runId'] = 'mutated-copy'
        self.assertEqual(trace.snapshot()['records'][0]['runId'], 'run_real')
        trace.flush(output)
        self.assertEqual(json.loads(output.read_bytes())['dropped'], 3)

    def test_real_wrapper_boundaries_forward_results_errors_and_restore_methods(self) -> None:
        from concurrent.futures import Future
        from email.message import Message
        from tests.workbench_service.native_client_qa_fixture import task15_service_timing
        from tools.workbench_service import application as app, http_api
        from tools.workbench_service.contracts import ContractError
        directory = fixture_directory(self, 'task15-timing-wrappers-')
        output = directory / 'timing-service.json'
        worker = app.Worker.__new__(app.Worker)
        worker.directory = directory / 'run_real' / 'native'
        worker.resources = {'solverWallS': 30}
        worker.run_deadline = 40.0
        worker.generation, worker.sequence = 3, 134
        response = {'kind': 'ack', 'seq': 135, 'generation': 4, 'samplesJson': '[{"real":0}]'}
        failure = ContractError('StaleSequence', '', 'controlled exact exception')
        owner = app.Application.__new__(app.Application)
        raw = json.dumps({'idempotencyKey': 'original-key', 'expectedGeneration': 3, 'commandSequence': 8}).encode()
        handler = http_api.Handler.__new__(http_api.Handler)
        handler.command, handler.path = 'POST', '/api/v1/runs/run_real/command'
        handler.headers = Message()
        for key, value in [('X-Task15-Request-Id', 'b42'), ('X-Task15-Owner', 'product-command'),
                           ('X-Task15-Correlation-Id', 'original-key')]:
            handler.headers[key] = value

        def native(actual, operation, fields=None):
            self.assertIs(actual, worker)
            if operation == 'reject':
                raise failure
            actual.sequence += 1
            return actual.message()

        def dispatch(actual, call):
            self.assertIs(actual, owner)
            self.assertEqual(call.raw, raw)
            return worker.call('ack')

        def invoke(actual, operation, run_id='', payload=b''):
            return actual._dispatch(app.Call(operation, run_id, payload, Future()))

        with patch.object(app.Worker, 'call', native), patch.object(app.Worker, 'message', return_value=response), \
                patch.object(app.Application, 'invoke', invoke), patch.object(app.Application, '_dispatch', dispatch), \
                patch.object(http_api.Handler, '_handle', lambda actual: owner.invoke('command', 'run_real', raw)):
            saved_call, saved_invoke, saved_dispatch = app.Call, app.Application.invoke, app.Application._dispatch
            with task15_service_timing(output) as trace:
                trace.clock = lambda: 12.0
                self.assertIs(handler._handle(), response)
                self.assertFalse(output.exists())
                with self.assertRaises(ContractError) as observed:
                    worker.call('reject')
                self.assertIs(observed.exception, failure)
                rows = trace.snapshot()['records']
                correlated = [row for row in rows if row['stage'] in ('actor.queue', 'actor.dispatch', 'native.message')]
                self.assertEqual({row['correlationId'] for row in correlated}, {'original-key'})
                self.assertEqual(len({row['requestId'] for row in correlated}), 1)
                self.assertEqual({row['requestId'] for row in correlated}, {'b42'})
                self.assertEqual({row['owner'] for row in correlated}, {'product-command'})
                self.assertTrue(any(row['kind'] == 'ack' and row['bytes'] == 12 for row in rows))
                self.assertTrue(any(row['stage'] == 'native.message' and row['generation'] == 4 for row in rows))
                self.assertTrue(any(row['stage'] == 'native.call' and row['outcome'] == 'error' for row in rows))
            self.assertIs(app.Call, saved_call)
            self.assertIs(app.Application.invoke, saved_invoke)
            self.assertIs(app.Application._dispatch, saved_dispatch)
        self.assertTrue(output.stat().st_size > 0)

    def test_wrapper_unwinds_and_flushes_the_original_failure(self) -> None:
        from tests.workbench_service.native_client_qa_fixture import task15_service_timing
        from tools.workbench_service import application as app
        directory = fixture_directory(self, 'task15-timing-exception-')
        output = directory / 'timing-service.json'
        original = app.Application.invoke
        failure = RuntimeError('owned source-only test failure')
        with self.assertRaises(RuntimeError) as observed:
            with task15_service_timing(output):
                raise failure
        self.assertIs(observed.exception, failure)
        self.assertIs(app.Application.invoke, original)
        self.assertEqual(json.loads(output.read_bytes())['records'], [])

    def test_dual_body_and_trace_write_failure_keeps_primary_identity_and_traceback(self) -> None:
        from tests.workbench_service.native_client_qa_fixture import task15_service_timing
        from tools.workbench_service import application as app
        import traceback
        directory = fixture_directory(self, 'task15-timing-dual-failure-')
        primary, cause = RuntimeError('sentinel-original'), LookupError('original cause')
        original_method = app.Application.invoke
        original_traceback = original_context = None
        try:
            with task15_service_timing(directory):  # A directory is a real invalid file-write target.
                try:
                    raise primary from cause
                except RuntimeError:
                    original_traceback, original_context = primary.__traceback__, primary.__context__
                    raise
        except (RuntimeError, OSError) as observed:
            notes = getattr(observed, '__notes__', [])
            qa.write_json(directory / 'observed.json', {
                'caughtType': type(observed).__name__, 'sameObject': observed is primary,
                'sameTracebackObject': observed.__traceback__ is original_traceback,
                'sameCause': observed.__cause__ is cause, 'sameContext': observed.__context__ is original_context,
                'tracebackFrames': [frame.name for frame in traceback.extract_tb(observed.__traceback__)],
                'notes': notes, 'traceOutputIsDirectory': directory.is_dir(), 'timingEvidenceComplete': False,
                'wrapperRestored': app.Application.invoke is original_method})
            self.assertIs(observed, primary)
            self.assertIs(observed.__traceback__, original_traceback)
            self.assertIs(observed.__cause__, cause)
            self.assertIs(observed.__context__, original_context)
            self.assertTrue(observed.__suppress_context__)
            self.assertTrue(any('timing trace incomplete' in note and 'PermissionError' in note for note in notes))
            self.assertIs(app.Application.invoke, original_method)
        else:
            self.fail('The primary body failure must propagate')

    def test_trace_write_failure_without_body_failure_still_fails(self) -> None:
        from tests.workbench_service.native_client_qa_fixture import task15_service_timing
        from tools.workbench_service import application as app
        directory = fixture_directory(self, 'task15-timing-flush-only-')
        original = app.Application.invoke
        with self.assertRaises(PermissionError) as observed:
            with task15_service_timing(directory):
                pass
        self.assertIs(app.Application.invoke, original)
        qa.write_json(directory / 'observed.json', {'caughtType': type(observed.exception).__name__,
            'bodySucceeded': True, 'timingEvidenceComplete': False, 'wrapperRestored': True})

    def test_trace_write_failure_is_not_suppressed_by_an_ambient_caller_exception(self) -> None:
        from tests.workbench_service.native_client_qa_fixture import task15_service_timing
        directory = fixture_directory(self, 'task15-timing-ambient-failure-')
        try:
            raise RuntimeError('already handled outside the managed body')
        except RuntimeError:
            with self.assertRaises(PermissionError) as observed:
                with task15_service_timing(directory):
                    pass
        qa.write_json(directory / 'observed.json', {'caughtType': type(observed.exception).__name__,
            'bodySucceeded': True, 'ambientCallerExceptionHandled': True, 'timingEvidenceComplete': False})


if __name__ == '__main__':
    unittest.main()
