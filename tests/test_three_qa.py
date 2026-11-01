"""Candidate/receipt rejection tests; temporary fixtures are software evidence only."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# noqa: SIZE_OK -- the four-file boundary keeps harness regressions together.
# Run: fixed Python -B -m unittest tests.test_three_qa (PYTHONNOUSERSITE=1).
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
        self.assertEqual(qa.availability(14), ('NOT_IMPLEMENTED', 3))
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
        self.assertEqual(len(happy), 2)
        self.assertEqual(len(failure), 5)
        self.assertEqual(qa.availability(11), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('NOT_IMPLEMENTED', 3))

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
        self.assertEqual(qa.availability(14), ('NOT_IMPLEMENTED', 3))

    def test_worker_scenarios_partition_real_subprocess_suite_without_omissions(self) -> None:
        # Given the unchanged native subprocess suite; When selecting cases;
        # Then every actual method is selected once, with task14 still refused.
        from tests.workbench_worker_test import WorkerTest
        happy = qa.worker_test_names('happy')
        failure = qa.worker_test_names('failure')
        actual = {f'{WorkerTest.__module__}.WorkerTest.{name}'
                  for name in unittest.defaultTestLoader.getTestCaseNames(WorkerTest)}
        self.assertEqual(set(happy) | set(failure), actual)
        self.assertEqual(set(happy) & set(failure), set())
        self.assertEqual(len(happy), 4)
        self.assertEqual(len(failure), 12)
        self.assertEqual(qa.availability(9), ('IMPLEMENTED', 0))
        self.assertEqual(qa.availability(14), ('NOT_IMPLEMENTED', 3))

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
        self.assertEqual(len(failure), 13)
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
                    self.assertEqual(job.birth(child), birth)
                    self.assertGreaterEqual(active_before, 2)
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
        self.assertTrue(all(qa.availability(n) == ('NOT_IMPLEMENTED', 3) for n in range(14, 37) if n != 20))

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


if __name__ == '__main__':
    unittest.main()
