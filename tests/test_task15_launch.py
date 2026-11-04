from datetime import datetime, timedelta, timezone
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import task15_launch as launch
from tools import three_qa as qa


class Task15LaunchTests(unittest.TestCase):
    def context(self, evidence: Path) -> dict:
        return {'evidenceRoot': str(evidence), 'deadline': '2099-01-01T00:00:00.000Z',
                'task14_15': {'shipping': {'case': 'happy'}},
                'tools': {'python': {'path': r'C:\Python\python.exe'}},
                'checkpoint': {'lease': {'sha256': 'a' * 64}, 'grant': {'sha256': 'b' * 64}}}

    def test_granted_argv_is_the_exact_task15_happy_entry(self) -> None:
        context_path = Path(r'C:\run\execution-context.json')
        argv = launch.granted_argv(self.context(Path('.')), context_path, launch.ROOT)
        self.assertEqual(argv, [r'C:\Python\python.exe', '-X', 'utf8', '-B', str(launch.ROOT / 'tools' / 'three_qa.py'),
                                '--task', '15', '--case', 'happy', '--context', str(context_path)])

    def test_failure_is_explicit_and_unregistered_cases_are_rejected(self) -> None:
        context = self.context(Path('.'))
        context['task14_15']['shipping']['case'] = 'failure'
        argv = launch.granted_argv(context, Path('context.json'), launch.ROOT)
        self.assertEqual(argv[argv.index('--case') + 1], 'failure')
        for case in (None, '', 'corpus', [], True):
            context['task14_15']['shipping']['case'] = case
            with self.subTest(case=case), self.assertRaisesRegex(qa.QaError, 'explicit'):
                launch.granted_argv(context, Path('context.json'), launch.ROOT)

    def test_launch_is_claimed_once_per_lease(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            context = self.context(Path(directory))
            marker = launch.claim_launch(context)
            self.assertEqual(json.loads(marker.read_bytes())['automaticRetry'], False)
            with self.assertRaisesRegex(qa.QaError, 'already launched once'):
                launch.claim_launch(context)

    def test_one_authorization_cannot_issue_again_with_a_new_phase_or_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authorization = {'authorizationId': 'synthetic-user-turn-failure-1', 'case': 'failure',
                             'userMessage': 'fixture only, no runtime permission', 'maxLaunches': 1,
                             'automaticRetry': False}
            marker = launch.claim_issuance(root, authorization, 'failure', 'candidate-1', 'phase-1')
            before = marker.read_bytes()
            self.assertEqual(json.loads(before)['phase'], 'phase-1')
            for candidate, phase in (('candidate-1', 'phase-2'), ('candidate-2', 'phase-3')):
                with self.assertRaisesRegex(qa.QaError, 'already claimed'):
                    launch.claim_issuance(root, authorization, 'failure', candidate, phase)
                self.assertEqual(marker.read_bytes(), before)
            with self.assertRaisesRegex(qa.QaError, 'stable ID'):
                launch.claim_issuance(root, dict(authorization, authorizationId=''), 'failure', 'c', 'p')
            with self.assertRaisesRegex(qa.QaError, 'single-case'):
                launch.claim_issuance(root, authorization, 'happy', 'c', 'p')

    def test_review_binds_launcher_and_runtime_issuer_even_when_head_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            issuer = root / 'runtime-issuer.py'
            paths = {name: root / name for name in launch.REVIEWED_ISSUANCE_SOURCES}
            paths['runtime-issuer'] = issuer
            for source in paths.values():
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_bytes(b'fixture\n')
            record = {'candidateCommit': 'same-head',
                      'reviewedLfNormalizedSha256': {name: hashlib.sha256(b'fixture\n').hexdigest() for name in paths}}
            self.assertEqual(set(launch.require_issuance_review(root, record, issuer, 'same-head')), set(paths))
            for name in ('tools/task15_launch.py', 'runtime-issuer'):
                paths[name].write_bytes(b'changed\n')
                with self.subTest(name=name), self.assertRaisesRegex(qa.QaError, 'differs from reviewed'):
                    launch.require_issuance_review(root, record, issuer, 'same-head')
                paths[name].write_bytes(b'fixture\r\n')
                launch.require_issuance_review(root, record, issuer, 'same-head')
            with self.assertRaisesRegex(qa.QaError, 'candidate changed'):
                launch.require_issuance_review(root, record, issuer, 'other-head')
            del record['reviewedLfNormalizedSha256']['runtime-issuer']
            with self.assertRaisesRegex(qa.QaError, 'runtime-issuer'):
                launch.require_issuance_review(root, record, issuer, 'same-head')

    def test_unknown_owned_processes_block_but_self_and_unrelated_do_not(self) -> None:
        rows = [{'ProcessId': 1, 'ParentProcessId': 9, 'CommandLine': 'python tools/task15_launch.py --context x'},
                {'ProcessId': 9, 'ParentProcessId': None, 'CommandLine': 'pwsh -c python tools/task15_launch.py'},
                {'ProcessId': 2, 'CommandLine': 'notepad.exe'},
                {'ProcessId': 3, 'CommandLine': None, 'ExecutablePath': r'C:\b\vehicle_workbench_worker.exe'},
                {'ProcessId': 4, 'CommandLine': 'node --test native-ui-integration.browser.test.mjs'},
                {'ProcessId': 5, 'CommandLine': r'chrome.exe --user-data-dir=C:\Root\.omo\build\x'},
                {'ProcessId': 6, 'ParentProcessId': 1, 'CommandLine': 'python tools/three_qa.py --task 15'}]
        found = launch.unknown_owned(rows, 1, (r'C:\root\.omo\build',))
        self.assertEqual([row['ProcessId'] for row in found], [3, 4, 5, 6])

    def test_admission_refuses_relative_context_and_foreign_root(self) -> None:
        with self.assertRaisesRegex(qa.QaError, 'absolute'):
            launch.load_admission(Path('ctx.json'), launch.ROOT)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ctx.json'
            path.write_text(json.dumps({'checkoutRoot': directory}), encoding='utf-8')
            with self.assertRaisesRegex(qa.QaError, 'checkout root'):
                launch.load_admission(path, launch.ROOT)

    def test_inactive_context_is_refused_before_anything_is_claimed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ctx.json'
            path.write_text(json.dumps({'checkoutRoot': str(launch.ROOT), 'executionAllowed': False}), encoding='utf-8')
            with self.assertRaisesRegex(qa.QaError, 'authorization'):
                launch.load_admission(path, launch.ROOT)
            self.assertFalse((Path(directory) / 'task15-outer-launches').exists())

    def test_short_deadline_never_starts_a_process(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            context = self.context(Path(directory))
            context['deadline'] = '2000-01-01T00:00:00.000Z'
            marker = launch.claim_launch(context)
            with mock.patch.object(launch.subprocess, 'Popen') as popen:
                self.assertEqual(launch.supervise(context, ['x'], marker)['returnCode'], 3)
            popen.assert_not_called()
            receipt = json.loads(Path(str(marker.with_suffix('')) + '.receipt.json').read_bytes())
            self.assertEqual((receipt['launches'], receipt['automaticRetry']), (0, False))
            self.assertIn('outer case budget', receipt['error'])

    def test_real_owned_child_runs_once_and_cleanup_is_confirmed(self) -> None:
        import sys
        with tempfile.TemporaryDirectory() as directory:
            context = self.context(Path(directory))
            marker = launch.claim_launch(context)
            child = 'import os, sys; print(os.environ[sys.argv[1]]); sys.exit(7)'
            started = datetime.now(timezone.utc)
            code = launch.supervise(context, [sys.executable, '-c', child, qa.TASK15_SUPERVISOR_DEADLINE_ENV], marker)['returnCode']
            receipt = json.loads(Path(str(marker.with_suffix('')) + '.receipt.json').read_bytes())
            self.assertEqual((code, receipt['launches'], receipt['exitCode'], receipt['verdict']), (5, 1, 7, 'CHILD_FAILED'))
            self.assertEqual(receipt['returnCode'], 5)
            self.assertEqual((receipt['lease'], receipt['grant']), ('a' * 64, 'b' * 64))
            self.assertTrue(receipt['cleanupConfirmed'])
            self.assertEqual(receipt['ownedJobActiveAfterCleanup'], 0)
            deadline = datetime.fromisoformat(Path(receipt['stdout']['path']).read_bytes().strip().decode())
            self.assertLessEqual(deadline, datetime.now(timezone.utc) + timedelta(seconds=receipt['timeoutSeconds']))
            self.assertGreaterEqual(deadline, started + timedelta(seconds=receipt['timeoutSeconds']))


    def test_attach_failure_kills_child_and_records_no_launch(self) -> None:
        import sys
        with tempfile.TemporaryDirectory() as directory:
            context = self.context(Path(directory))
            marker = launch.claim_launch(context)
            def refuse(job, child):
                child.kill()
                child.wait(timeout=5)
                raise qa.QaError('assign refused')
            with mock.patch.object(qa.OwnedJob, 'attach', refuse):
                record = launch.supervise(context, [sys.executable, '-c', 'import time; time.sleep(30)'], marker)
            receipt = json.loads(Path(str(marker.with_suffix('')) + '.receipt.json').read_bytes())
            self.assertEqual((record['returnCode'], receipt['launches'], receipt['verdict']), (3, 0, 'SUPERVISOR_FAILURE'))
            self.assertIn('pid', receipt)
            self.assertIn('assign refused', receipt['error'])

    def test_identity_failure_after_claim_still_writes_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            context = self.context(Path(directory))
            marker = launch.claim_launch(context)
            job = mock.MagicMock()
            with mock.patch.object(launch.qa, 'identity', side_effect=OSError('unreadable')), \
                    mock.patch.object(launch.subprocess, 'Popen') as popen:
                record = launch.supervise(context, ['x'], marker, job)
            popen.assert_not_called()
            job.__exit__.assert_called_once()
            receipt = json.loads(Path(str(marker.with_suffix('')) + '.receipt.json').read_bytes())
            self.assertEqual((record['returnCode'], receipt['launches']), (3, 0))
            self.assertIn('unreadable', receipt['error'])

    def test_claim_failure_closes_job_and_refuses(self) -> None:
        job = mock.MagicMock()
        with mock.patch.object(launch, 'load_admission', return_value=({'evidenceRoot': '.', 'tools': {'powershell': {'path': 'p'}}}, {}, [])), \
                mock.patch.object(launch, 'list_processes', return_value=[]), \
                mock.patch.object(launch.qa, 'identity', return_value={}), \
                mock.patch.object(launch.qa, 'OwnedJob', return_value=job), \
                mock.patch.object(launch, 'claim_launch', side_effect=qa.QaError('already launched once')), \
                mock.patch.object(launch, 'supervise') as supervise, \
                mock.patch('sys.argv', ['task15_launch.py', '--context', 'C:/x.json']), \
                mock.patch('builtins.print'):
            self.assertEqual(launch.main(), launch.REFUSED_EXIT)
        supervise.assert_not_called()
        job.__exit__.assert_called_once()

    def test_child_orig_argv_round_trips_spaces_and_non_ascii(self) -> None:
        import sys
        with tempfile.TemporaryDirectory(prefix='task15 launch 数字 ') as directory:
            context = self.context(Path(directory))
            marker = launch.claim_launch(context)
            out = Path(directory) / 'argv.json'
            argv = [sys.executable, '-X', 'utf8', '-B', '-c',
                    'import json,sys; open(sys.argv[2],"w",encoding="utf-8").write(json.dumps(sys.orig_argv))',
                    'arg with space', str(out), '--context', str(Path(directory) / 'ctx 数字.json')]
            self.assertEqual(launch.supervise(context, argv, marker)['returnCode'], 0)
            self.assertEqual(json.loads(out.read_text(encoding='utf-8')), argv)

    def test_launch_refuses_unregistered_outer_bound_before_claiming(self) -> None:
        context = {'tools': {'python': {'path': 'p'}, 'powershell': {}}, 'deadline': '2099-01-01T00:00:00.000Z',
                   'task14_15': {'shipping': {'case': 'happy'}}}
        with mock.patch.object(launch.qa, 'reject_inactive_task15_context'), \
                mock.patch.object(launch.qa, 'require_task15_live_window'), \
                mock.patch.object(launch.qa, 'require_task15_interpreter'), \
                mock.patch.object(launch.qa, 'require_task15_tool'), \
                mock.patch.object(launch.qa, '_task15_document', return_value=({'outerLaunchSeconds': 1500}, 'x')), \
                tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'ctx.json'
            context.update(checkoutRoot=str(launch.ROOT), checkpoint={'grant': {}})
            path.write_text(json.dumps(context), encoding='utf-8')
            with self.assertRaisesRegex(qa.QaError, 'outer launch bound'):
                launch.load_admission(path, launch.ROOT)


    def test_short_remaining_window_is_refused_before_any_claim(self) -> None:
        from datetime import timedelta
        with tempfile.TemporaryDirectory() as directory:
            context = {'checkoutRoot': str(launch.ROOT), 'evidenceRoot': directory, 'deadline': '2099-01-01T00:00:00.000Z',
                       'tools': {'python': {'path': 'p'}, 'powershell': {}}, 'checkpoint': {'grant': {}},
                       'task14_15': {'shipping': {'case': 'happy'}}}
            path = Path(directory) / 'ctx.json'
            path.write_text(json.dumps(context), encoding='utf-8')
            now = launch.qa._task15_instant(context['deadline']) - timedelta(seconds=11129)
            with mock.patch.object(launch.qa, 'reject_inactive_task15_context'), \
                    mock.patch.object(launch.qa, 'require_task15_live_window'), \
                    mock.patch.object(launch.qa, 'require_task15_interpreter'), \
                    mock.patch.object(launch.qa, 'require_task15_tool'), \
                    mock.patch.object(launch.qa, '_task15_document', return_value=({'outerLaunchSeconds': 11100}, 'x')):
                with self.assertRaisesRegex(qa.QaError, 'outer launch bound and cleanup'):
                    launch.load_admission(path, launch.ROOT, now=now)
            self.assertFalse((Path(directory) / 'task15-outer-launches').exists())

if __name__ == '__main__':
    unittest.main()
