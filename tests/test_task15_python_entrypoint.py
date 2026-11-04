"""Task15 tool binding fixtures; no browser, worker, service or runtime grant."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from tools import task15_launch, three_qa as qa


def write_task15_checkpoint(directory: Path, first_clock: str, deadline: str, *,
                            grant: dict | bytes | None = None, lease: dict | None = None,
                            context: dict | None = None) -> dict:
    """Write a synthetic issued grant and acquired lease; they authorize nothing outside fixtures."""
    base = {'firstClock': first_clock, 'deadline': deadline, 'evidenceRoot': str(directory / 'evidence'),
            'task14_15': {'shipping': {'case': 'happy'}}}
    base.update(context or {})
    grant_document = {'schema': 'copilot-runtime-grant-1', 'decision': 'issued', 'task': 15, 'case': 'happy',
                      'runtimeAuthorized': True, 'oldGrantsReusable': False, 'automaticRetry': False,
                      'firstClock': first_clock, 'deadline': deadline, 'owner': 'synthetic-fixture-owner',
                      'runtime': dict(qa.TASK15_FROZEN_RUNTIME), 'requestId': qa.TASK15_GRANT_REQUEST_ID,
                      'argv': list(sys.orig_argv), 'cwd': str(Path.cwd().resolve()),
                      'outputRoot': base['evidenceRoot'], 'packet': {'sha256': qa.task15_packet_sha256(base)}}
    grant_path = directory / 'grant.json'
    if isinstance(grant, bytes):
        grant_path.write_bytes(grant)
    else:
        grant_document.update(grant or {})
        qa.write_json(grant_path, grant_document)
    grant_identity = qa.identity(grant_path)
    lease_document = {'schema': 'copilot-runtime-lease-1', 'status': 'ACQUIRED',
                      'owner': 'synthetic-fixture-owner', 'consumed': False, 'runtimeAuthorized': True,
                      'firstClock': first_clock, 'deadlineUtc': deadline,
                      'grant': {'sha256': grant_identity['sha256'], 'bytes': grant_identity['bytes']}}
    lease_document.update(lease or {})
    lease_path = directory / 'lease.json'
    qa.write_json(lease_path, lease_document)
    lease_identity = qa.identity(lease_path)
    return dict(base, checkpoint={'schema': 'task15-checkpoint-1', 'phase': qa.task15_phase(first_clock),
                                  'firstClock': first_clock, 'deadline': deadline,
                                  'grant': {'path': str(grant_path), 'bytes': grant_identity['bytes'],
                                            'sha256': grant_identity['sha256']},
                                  'lease': {'path': str(lease_path), 'bytes': lease_identity['bytes'],
                                            'sha256': lease_identity['sha256']}},
                authorization={'parentGrant': grant_identity['sha256'], 'parentLease': lease_identity['sha256']})


class Task15TimeWindowTests(unittest.TestCase):
    first_clock = '2026-11-04T02:00:00.000Z'
    deadline = '2026-11-04T06:00:00.000Z'

    def setUp(self) -> None:
        argv_patch = patch.object(sys, 'orig_argv', [sys.executable, 'tools\\three_qa.py', '--task', '15', '--case', 'happy'])
        argv_patch.start()
        self.addCleanup(argv_patch.stop)
        self.start = datetime(2026, 11, 4, 2, 0, tzinfo=timezone.utc)
        self.end = datetime(2026, 11, 4, 6, 0, tzinfo=timezone.utc)
        temporary = tempfile.TemporaryDirectory(prefix='task15-checkpoint-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline)

    @classmethod
    def settings(cls) -> dict:
        return {'mode': 'current-shipping', 'case': 'happy', 'phase': qa.task15_phase(cls.first_clock),
                'sourceApproval': 'SOURCE_APPROVE', 'applicationMax': 7, 'admissionMax': 9,
                'solverWallS': 3600, 'outerCaseS': 10800, 'jobMemoryBytes': 2147483648,
                'cadenceObservations': 611, 'cadenceIntervalMs': 250, 'corpusApplications': 6}

    def test_phase_is_derived_from_the_registered_start(self) -> None:
        self.assertEqual(qa.task15_phase('2026-11-03T09:14:37.158Z'),
                         'current-candidate-task15-acceptance-20261103T091437Z')
        self.assertEqual(self.context['checkpoint']['phase'], 'current-candidate-task15-acceptance-20261104T020000Z')

    def test_checkpoint_window_is_start_inclusive_and_deadline_exclusive(self) -> None:
        for now in (self.start, self.end - timedelta(microseconds=1)):
            with self.subTest(now=now):
                qa.require_task15_live_window(self.context, now)
        for now in (self.start - timedelta(microseconds=1), self.end,
                    self.end + timedelta(microseconds=1)):
            with self.subTest(now=now), self.assertRaisesRegex(qa.QaError, 'checkpoint'):
                qa.require_task15_live_window(self.context, now)

    def test_historical_inverted_unbounded_or_mismatched_clocks_fail(self) -> None:
        cases = {
            'missing': {},
            'old-window': write_task15_checkpoint(self.directory, '2026-11-03T09:14:37.158Z',
                                                  '2026-11-03T13:14:37.158Z'),
            'inverted': write_task15_checkpoint(self.directory, self.deadline, self.first_clock),
            'over-four-hours': write_task15_checkpoint(self.directory, self.first_clock, '2026-11-04T06:00:00.001Z'),
            'context-start-differs': dict(self.context, firstClock='2026-11-04T02:00:01.000Z'),
            'context-deadline-differs': dict(self.context, deadline='2026-11-04T05:00:00.000Z'),
            'wrong-phase': dict(self.context, checkpoint=dict(self.context['checkpoint'],
                                phase='current-candidate-task15-acceptance-20261103T091437Z')),
            'unformatted-clock': dict(self.context, firstClock='2026-11-04T02:00:00Z',
                                      checkpoint=dict(self.context['checkpoint'], firstClock='2026-11-04T02:00:00Z')),
        }
        for name, context in cases.items():
            with self.subTest(name), self.assertRaisesRegex(qa.QaError, 'phase clock'):
                qa.require_task15_live_window(context, self.start)

    def test_grant_identity_owner_and_budget_must_match(self) -> None:
        grant_cases = {
            'request-not-issued': {'decision': 'not_issued', 'runtimeAuthorized': False},
            'failure-case': {'case': 'failure'},
            'reusable': {'oldGrantsReusable': True},
            'retry': {'automaticRetry': True},
            'other-deadline': {'deadline': '2026-11-04T05:00:00.000Z'},
            'no-owner': {'owner': ''},
            'over-memory': {'runtime': dict(qa.TASK15_FROZEN_RUNTIME, jobMemoryBytes=2147483649)},
            'extra-worker': {'runtime': dict(qa.TASK15_FROZEN_RUNTIME, nativeWorkers=17)},
            'longer-outer': {'runtime': dict(qa.TASK15_FROZEN_RUNTIME, outerCaseSeconds=10801)},
            'boolean-as-int': {'runtime': dict(qa.TASK15_FROZEN_RUNTIME, stopFirstUnexpectedFailure=1)},
            'missing-budget': {'runtime': {k: v for k, v in qa.TASK15_FROZEN_RUNTIME.items() if k != 'maxCases'}},
        }
        for name, grant in grant_cases.items():
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, grant=grant)
            with self.subTest(name), self.assertRaisesRegex(qa.QaError, 'grant'):
                qa.require_task15_live_window(context, self.start)

    def test_lease_must_be_acquired_unconsumed_and_bound_to_this_grant(self) -> None:
        lease_cases = {'not-acquired': {'status': 'NOT_ACQUIRED'}, 'consumed': {'consumed': True},
                       'other-owner': {'owner': 'another-owner'}, 'unauthorized': {'runtimeAuthorized': False},
                       'other-grant': {'grant': {'sha256': 'a' * 64, 'bytes': 1}},
                       'other-deadline': {'deadlineUtc': '2026-11-04T05:00:00.000Z'}}
        for name, lease in lease_cases.items():
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, lease=lease)
            with self.subTest(name), self.assertRaisesRegex(qa.QaError, 'lease'):
                qa.require_task15_live_window(context, self.start)

    def test_failure_requires_matching_packet_grant_and_exact_case_argv(self) -> None:
        argv = [*sys.orig_argv[:-1], 'failure']
        context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline,
                                          context={'task14_15': {'shipping': {'case': 'failure'}}},
                                          grant={'case': 'failure', 'argv': argv})
        qa.require_task15_live_window(context, self.start, argv=argv)
        with self.assertRaisesRegex(qa.QaError, 'does not name this request'):
            qa.require_task15_live_window(context, self.start)
        for packet_case, grant_case in (('failure', 'happy'), ('happy', 'failure')):
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline,
                                              context={'task14_15': {'shipping': {'case': packet_case}}},
                                              grant={'case': grant_case})
            with self.subTest(packet_case=packet_case), self.assertRaisesRegex(qa.QaError, 'case-bound grant'):
                qa.require_task15_live_window(context, self.start)
        for case in (None, 'corpus', '', [], True):
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline,
                                              context={'task14_15': {'shipping': {'case': case}}})
            with self.subTest(case=case), self.assertRaisesRegex(qa.QaError, 'explicit'):
                qa.require_task15_live_window(context, self.start)

    def test_argv_cannot_hide_a_different_or_duplicate_case_even_when_granted(self) -> None:
        for argv in ([*sys.orig_argv[:-1], 'failure'], [*sys.orig_argv, '--case', 'happy'],
                     [*sys.orig_argv, '--case=failure'], sys.orig_argv[:-2], [*sys.orig_argv[:-1]]):
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline,
                                              grant={'argv': argv})
            with self.subTest(argv=argv), self.assertRaisesRegex(qa.QaError, 'argv case'):
                qa.require_task15_live_window(context, self.start, argv=argv)

    def test_changed_or_unbound_grant_bytes_are_refused_at_use_time(self) -> None:
        mismatched = dict(self.context, authorization={'parentGrant': 'b' * 64,
                                                       'parentLease': self.context['authorization']['parentLease']})
        with self.assertRaisesRegex(qa.QaError, 'context authorization'):
            qa.require_task15_live_window(mismatched, self.start)
        relative = copy.deepcopy(self.context)
        relative['checkpoint']['grant']['path'] = 'grant.json'
        with self.assertRaisesRegex(qa.QaError, 'grant binding'):
            qa.require_task15_live_window(relative, self.start)
        grant_path = Path(self.context['checkpoint']['grant']['path'])
        grant_path.write_bytes(grant_path.read_bytes().replace(b'synthetic-fixture-owner', b'synthetic-fixture-ownes'))
        with self.assertRaisesRegex(qa.QaError, 'grant bytes changed'):
            qa.require_task15_live_window(self.context, self.start)

    def test_handoff_grant_request_is_not_accepted_as_a_grant(self) -> None:
        request = (qa.ROOT / 'codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104'
                   / 'task15.grant-request.json')
        context = copy.deepcopy(self.context)
        context['checkpoint']['grant'] = {'path': str(request), **{k: v for k, v in qa.identity(request).items()
                                                                  if k in ('bytes', 'sha256')}}
        context['authorization']['parentGrant'] = context['checkpoint']['grant']['sha256']
        with self.assertRaisesRegex(qa.QaError, 'grant'):
            qa.require_task15_live_window(context, self.start)
        held = copy.deepcopy(self.context)
        lease_request = request.with_name('task15.lease-request.json')
        held['checkpoint']['lease'] = {'path': str(lease_request), **{k: v for k, v in qa.identity(lease_request).items()
                                                                     if k in ('bytes', 'sha256')}}
        held['authorization']['parentLease'] = held['checkpoint']['lease']['sha256']
        with self.assertRaisesRegex(qa.QaError, 'lease is not an acquired'):
            qa.require_task15_live_window(held, self.start)

    def test_millisecond_variants_and_invalid_dates_of_old_clocks_fail(self) -> None:
        for first, end in (('2026-11-03T09:14:37.000Z', '2026-11-03T13:14:37.000Z'),
                           ('2026-11-02T08:21:37.999Z', '2026-11-02T12:21:37.999Z')):
            context = write_task15_checkpoint(self.directory, first, end)
            with self.subTest(first), self.assertRaisesRegex(qa.QaError, 'no old grant/clock reuse'):
                qa.require_task15_live_window(context, datetime.fromisoformat(first.replace('Z', '+00:00')))
        context = write_task15_checkpoint(self.directory, '2026-02-30T02:00:00.000Z', '2026-02-30T06:00:00.000Z')
        with self.assertRaisesRegex(qa.QaError, 'invalid calendar instant'):
            qa.require_task15_live_window(context, self.start)
        for clock in (['2026-11-04T02:00:00.000Z'], '２０２６-11-04T02:00:00.000Z', None):
            with self.subTest(clock=clock), self.assertRaisesRegex(qa.QaError, 'phase clock'):
                qa.require_task15_live_window(dict(self.context, firstClock=clock), self.start)

    def test_grant_must_name_this_request_argv_cwd_output_root_and_packet(self) -> None:
        cases = {'other-request': {'requestId': 'task15-windows-other'}, 'no-request': {'requestId': None},
                 'other-argv': {'argv': [*sys.orig_argv, '--extra']}, 'no-argv': {'argv': None},
                 'other-cwd': {'cwd': str(self.directory)}, 'relative-cwd': {'cwd': 'relative'},
                 'other-output': {'outputRoot': str(self.directory / 'other-evidence')},
                 'other-packet': {'packet': {'sha256': '0' * 64}}, 'no-packet': {'packet': None}}
        for name, grant in cases.items():
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, grant=grant)
            with self.subTest(name), self.assertRaisesRegex(qa.QaError, 'does not name this request'):
                qa.require_task15_live_window(context, self.start)
        context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline,
                                          context={'tools': {'browser': {'sha256': 'a' * 64}}})
        qa.require_task15_live_window(context, self.start)
        for name, changed, kwargs in (
                ('changed-packet', dict(context, tools={'browser': {'sha256': 'b' * 64}}), {}),
                ('other-actual-argv', context, {'argv': ['python', 'other.py']}),
                ('other-actual-cwd', context, {'cwd': self.directory})):
            with self.subTest(name), self.assertRaisesRegex(qa.QaError, 'does not name this request'):
                qa.require_task15_live_window(changed, self.start, **kwargs)

    def test_invalid_or_missing_grant_bytes_raise_qa_errors(self) -> None:
        context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, grant=b'{\xff}')
        with self.assertRaisesRegex(qa.QaError, 'not UTF-8 JSON'):
            qa.require_task15_live_window(context, self.start)
        Path(context['checkpoint']['grant']['path']).unlink()
        with self.assertRaisesRegex(qa.QaError, 'grant unreadable'):
            qa.require_task15_live_window(context, self.start)

    def test_frozen_budget_and_request_id_equal_the_handoff_request(self) -> None:
        request = json.loads((qa.ROOT / 'codex/tasks/copilot-three-qt-20261103/runtime-prerequisites-20261104'
                              / 'task15.grant-request.json').read_bytes())
        # EXEC-REV-001 then EXEC-REV-004 (user-authorized 2026-11-04) revise these two keys of the historical request;
        # EXEC-REV-009 adds the separate harness Job bound.
        revised = dict(request['runtimeProposal'], outerCaseSeconds=10800, solverWallSeconds=3600,
                       harnessJobMemoryBytes=34359738368)
        self.assertEqual(json.dumps(qa.TASK15_FROZEN_RUNTIME, sort_keys=True), json.dumps(revised, sort_keys=True))
        self.assertEqual(qa.TASK15_GRANT_REQUEST_ID, request['requestId'])

    def test_inner_node_timeout_ends_before_the_outer_case_budget(self) -> None:
        source = (qa.ROOT / 'workbench/tests/native-ui-integration.browser.test.mjs').read_text(encoding='utf-8')
        inner = re.search(r'actual default native main`,\{timeout:task===15\?(\d+):600000\}', source)
        self.assertIsNotNone(inner)
        self.assertLess(int(inner.group(1)), qa.TASK15_FROZEN_RUNTIME['outerCaseSeconds'] * 1000)
        self.assertLessEqual(qa.TASK15_FROZEN_RUNTIME['outerCaseSeconds'] + qa.TASK15_FROZEN_RUNTIME['cleanupReserveSeconds'],
                             task15_launch.OUTER_CAP_S)

    def test_lease_is_refused_when_the_supervisor_deadline_cannot_hold_the_case(self) -> None:
        run = self.directory / 'run'
        now = self.start + timedelta(seconds=1)
        early = (now + timedelta(seconds=10829)).isoformat()
        with patch.dict(os.environ, {qa.TASK15_SUPERVISOR_DEADLINE_ENV: early}):
            with self.assertRaisesRegex(qa.QaError, 'cannot fit'):
                qa.consume_task15_lease(self.context, run, now)
        self.assertFalse(qa.task15_lease_marker(self.context).exists())
        enough = (now + timedelta(seconds=10830)).isoformat()
        with patch.dict(os.environ, {qa.TASK15_SUPERVISOR_DEADLINE_ENV: enough}):
            self.assertTrue(qa.consume_task15_lease(self.context, run, now).exists())

    def test_lease_is_consumed_once_and_only_when_the_full_case_fits(self) -> None:
        run = self.directory / 'run'
        late = self.end - timedelta(seconds=10829)
        with self.assertRaisesRegex(qa.QaError, 'cannot fit'):
            qa.consume_task15_lease(self.context, run, late)
        with self.assertRaisesRegex(qa.QaError, 'cannot fit'):
            qa.consume_task15_lease(self.context, run, self.start - timedelta(seconds=1))
        marker = qa.consume_task15_lease(self.context, run, self.end - timedelta(seconds=10830))
        self.assertEqual(marker, qa.task15_lease_marker(self.context))
        record = json.loads(marker.read_bytes())
        self.assertEqual((record['lease'], record['runDirectory']),
                         (self.context['checkpoint']['lease']['sha256'], str(run.resolve())))
        with self.assertRaisesRegex(qa.QaError, 'already consumed'):
            qa.consume_task15_lease(self.context, run, self.start)

    def test_postflight_requires_both_markers_to_name_this_run(self) -> None:
        run = self.directory / 'run'
        marker = qa.consume_task15_lease(self.context, run, self.start)
        consumed = qa.identity(marker)
        with self.assertRaisesRegex(qa.QaError, 'Node admission marker missing'):
            qa.require_task15_consumption(self.context, consumed, run)
        lease = self.context['checkpoint']['lease']['sha256']
        admission = marker.with_name(lease + '.node.json')
        admission.write_text(json.dumps({'lease': lease, 'runDirectory': str(run)}), encoding='utf-8')
        self.assertEqual(qa.require_task15_consumption(self.context, consumed, run), qa.identity(admission))
        with self.assertRaisesRegex(qa.QaError, 'do not name this lease and run'):
            qa.require_task15_consumption(self.context, consumed, self.directory / 'other-run')
        admission.write_text(json.dumps({'lease': '0' * 64, 'runDirectory': str(run)}), encoding='utf-8')
        with self.assertRaisesRegex(qa.QaError, 'do not name this lease and run'):
            qa.require_task15_consumption(self.context, consumed, run)
        other = self.directory / 'copy.json'
        other.write_bytes(marker.read_bytes())
        with self.assertRaisesRegex(qa.QaError, 'not the marker of this checkpoint'):
            qa.require_task15_consumption(self.context, qa.identity(other), run)
        marker.write_bytes(marker.read_bytes() + b' ')
        with self.assertRaisesRegex(qa.QaError, 'stale'):
            qa.require_task15_consumption(self.context, consumed, run)

    def test_expired_current_shipping_refuses_before_file_bindings(self) -> None:
        context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, context={'task14_15': {
            'reuseReferenceRelease': False, 'shipping': dict(self.settings(), registry={})}})
        end = self.end

        class ExpiredClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return end

        with patch.object(qa, 'datetime', ExpiredClock), \
                patch.object(qa, 'require_file', side_effect=AssertionError('expired checkpoint reached a file binding')) as require_file:
            with self.assertRaisesRegex(qa.QaError, 'checkpoint'):
                qa.current_shipping(qa.ROOT, context)
            require_file.assert_not_called()

    def test_live_shipping_refuses_missing_matrix_before_file_bindings(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-missing-matrix-') as directory:
            context = write_task15_checkpoint(self.directory, self.first_clock, self.deadline, context={'task14_15': {
                'reuseReferenceRelease': False, 'shipping': dict(self.settings(), registry={})}})
            start = self.start

            class LiveClock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return start

            with patch.object(qa, 'datetime', LiveClock), \
                    patch.object(qa, 'require_file', side_effect=AssertionError('file binding reached')) as require_file:
                with self.assertRaisesRegex(qa.QaError, 'Task15 matrix'):
                    qa.current_shipping(Path(directory), context)
                require_file.assert_not_called()

    def test_live_current_shipping_keeps_source_and_resource_guards(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-live-fixture-') as directory:
            root = Path(directory)
            sources = {}
            for name in ('tools/three_qa.py', 'tools/three_qa_native_ui.py',
                         'workbench/tests/native-ui-integration.browser.test.mjs'):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'non-executable candidate fixture')
                sources[name] = qa.identity(target)['sha256']
            worker_sha = '98808da0b76b7722ae7a10ee2e8490b56f5bf31a54d4f06ee8c0f27ba4684d9a'
            resources = {'solverConcurrency': 1, 'queueLimit': 2, 'maxCasesPerBatch': 1, 'batchWallS': 3600,
                         'solverWallS': 3600, 'jobMemoryBytes': 2147483648, 'packageBytes': 2147483648,
                         'cancelGraceS': 5}
            registry = {'binary': str(root / '.omo/build/native-signed-zero-20261103/vehicle_workbench_worker.exe'),
                        'binarySha256': worker_sha, 'entries': [{'run': {'profile': 'interactive-1',
                        'identity': {'binarySha256': worker_sha}, 'resources': resources,
                        'timing': {'durationS': {'value': 600}}}}]}
            gate_path = root / 'gate.json'
            registry_path = root / 'registry.json'
            qa.write_json(gate_path, {'verdict': 'SOURCE_APPROVE', 'acceptedSources': sources})
            qa.write_json(registry_path, registry)
            assets_path = root / 'assets.fixture'
            observer_path = root / 'observer.fixture'
            assets_path.write_bytes(b'asset fixture')
            observer_path.write_bytes(b'observer fixture')
            settings = dict(self.settings(), sourceGate=qa.identity(gate_path), registry=qa.identity(registry_path),
                            assets=qa.identity(assets_path), observer=qa.identity(observer_path))
            def issued() -> dict:
                return write_task15_checkpoint(self.directory, self.first_clock, self.deadline, context={
                    'candidate': {'sources': sources}, 'task14_15': {'reuseReferenceRelease': False, 'shipping': settings}})
            context = issued()
            start = self.start

            class LiveClock(datetime):
                @classmethod
                def now(cls, tz=None):
                    return start

            with patch.object(qa, 'datetime', LiveClock), patch.object(qa, 'require_task15_matrix_inputs'):
                self.assertEqual(qa.current_shipping(root, context), settings)
                resources['jobMemoryBytes'] += 1
                qa.write_json(registry_path, registry)
                settings['registry'] = qa.identity(registry_path)
                with self.assertRaisesRegex(qa.QaError, 'does not name this request'):
                    qa.current_shipping(root, context)
                context = issued()
                with self.assertRaisesRegex(qa.QaError, 'resource cap'):
                    qa.current_shipping(root, context)
                resources['jobMemoryBytes'] -= 1
                resources['batchWallS'] = 1800
                qa.write_json(registry_path, registry)
                settings['registry'] = qa.identity(registry_path)
                context = issued()
                with self.assertRaisesRegex(qa.QaError, 'solverWallS exceeds batchWallS'):
                    qa.current_shipping(root, context)
                resources['batchWallS'] = 3600
                qa.write_json(registry_path, registry)
                settings['registry'] = qa.identity(registry_path)
                context = issued()
                (root / 'tools/three_qa.py').write_bytes(b'modified candidate fixture')
                with self.assertRaisesRegex(qa.QaError, 'actual candidate changed'):
                    qa.current_shipping(root, context)


class Task15InactiveAuthorizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = {
            'executionAllowed': True,
            'authorization': {
                'runtimeAuthorized': True,
                'consumed': False,
                'stopFirstFailure': True,
                'automaticRetry': False,
                'oldGrantsReusable': False,
                'parentGrant': 'synthetic-grant-reference',
                'parentLease': 'synthetic-lease-reference',
            },
        }

    def test_explicitly_inactive_or_incomplete_context_is_rejected(self) -> None:
        qa.reject_inactive_task15_context(self.context)
        mutations = [
            ('executionAllowed', False),
            ('executionAllowed', 1),
            ('authorization', None),
        ]
        for key, value in mutations:
            context = copy.deepcopy(self.context)
            context[key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(qa.QaError, 'authorization'):
                qa.reject_inactive_task15_context(context)
        for key, value in (('runtimeAuthorized', False), ('consumed', True),
                           ('stopFirstFailure', False), ('automaticRetry', True),
                           ('oldGrantsReusable', True),
                           ('parentGrant', None), ('parentLease', None)):
            context = copy.deepcopy(self.context)
            context['authorization'][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(qa.QaError, 'authorization'):
                qa.reject_inactive_task15_context(context)
        for key in self.context['authorization']:
            context = copy.deepcopy(self.context)
            del context['authorization'][key]
            with self.subTest(missing=key), self.assertRaisesRegex(qa.QaError, 'authorization'):
                qa.reject_inactive_task15_context(context)

    def test_bundled_historical_context_cannot_authorize_execution(self) -> None:
        historical = (qa.ROOT / 'codex' / 'tasks' / 'copilot-three-qt-20261103' / 'evidence' / '66'
                      / '662f8416dd0ab530c9d6ab6714a4c0329eb94984ea1dd1413a4a2695f622db94.json')
        context = json.loads(historical.read_bytes())
        self.assertIs(context['executionAllowed'], False)
        self.assertIsNone(context['authorization']['parentGrant'])
        self.assertIsNone(context['authorization']['parentLease'])
        with self.assertRaisesRegex(qa.QaError, 'authorization'):
            qa.reject_inactive_task15_context(context)

    def test_preflight_refuses_inactive_context_before_bindings_or_commands(self) -> None:
        runner = object.__new__(qa.Runner)
        runner.context = copy.deepcopy(self.context)
        runner.context['executionAllowed'] = False
        runner.report = {'task': 15}
        with patch.object(qa, 'require_file') as require_file, \
                patch.object(qa, 'current_shipping') as shipping, \
                patch.object(runner, 'command') as command:
            with self.assertRaisesRegex(qa.QaError, 'authorization'):
                runner.preflight()
            require_file.assert_not_called()
            shipping.assert_not_called()
            command.assert_not_called()


class RegisteredToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task15-entry-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.python = self.root / 'python.exe'
        self.node = self.root / 'node.exe'
        self.python.write_bytes(b'python fixture, never executed')
        self.node.write_bytes(b'node fixture, never executed')
        self.python_binding = qa.identity(self.python)
        self.node_binding = qa.identity(self.node)

    def test_registered_tools_require_exact_executable_bytes(self) -> None:
        self.assertEqual(qa.require_task15_tool(self.python_binding, 'Python'), self.python.resolve())
        self.assertEqual(qa.require_task15_tool(self.node_binding, 'Node'), self.node.resolve())
        qa.require_task15_interpreter(self.python_binding, self.python)
        self.python.write_bytes(b'changed fixture, never executed')
        with self.assertRaises(qa.QaError):
            qa.require_task15_interpreter(self.python_binding, self.python)

    def test_missing_malformed_or_aliased_bindings_are_refused(self) -> None:
        bad = [
            None,
            {},
            dict(self.python_binding, path='python.exe'),
            dict(self.python_binding, path=str(self.root / 'not-an-executable.txt')),
            dict(self.python_binding, bytes=True),
            dict(self.python_binding, bytes=float(self.python_binding['bytes'])),
            dict(self.python_binding, bytes=0),
            dict(self.python_binding, sha256='0' * 64),
            dict(self.python_binding, sha256='not-a-hash'),
            dict(self.python_binding, extra='unregistered'),
        ]
        for binding in bad:
            with self.subTest(binding=binding), self.assertRaises(qa.QaError):
                qa.require_task15_tool(binding, 'Python')

    def test_same_bytes_at_another_interpreter_path_do_not_match(self) -> None:
        other = self.root / 'other.exe'
        other.write_bytes(self.python.read_bytes())
        with self.assertRaises(qa.QaError):
            qa.require_task15_interpreter(self.python_binding, other)

    def runner(self, task: int = 15) -> qa.Runner:
        project = self.root / 'project'
        project.mkdir(exist_ok=True)
        (project / 'src').mkdir(exist_ok=True)
        (project / 'src' / 'candidate.cpp').write_bytes(b'candidate fixture')
        receipt = self.root / 'native-receipt.json'
        qa.write_json(receipt, {'sourceRoot': str(project), 'sources': {}})
        context = self.root / f'context-{task}.json'
        qa.write_json(context, {'schema': 'three-qa-context-1', 'checkoutRoot': str(project),
            'evidenceRoot': str(project / '.omo' / 'evidence'),
            'head': 'fixture-head', 'branch': 'fixture-branch', 'driveMappings': {},
            'executionAllowed': True,
            'authorization': {'runtimeAuthorized': True, 'consumed': False, 'stopFirstFailure': True,
                              'automaticRetry': False, 'oldGrantsReusable': False,
                              'parentGrant': 'synthetic-grant-reference',
                              'parentLease': 'synthetic-lease-reference'},
            'candidate': {'sources': qa.source_inventory(project)},
            'tools': {'python': self.python_binding, 'node': self.node_binding,
                      'git': self.node_binding},
            'native': {'receipt': qa.identity(receipt)}})
        return qa.Runner(context, task, 'happy')

    def test_preflight_binds_task15_to_current_tools_and_rechecks_after_drift(self) -> None:
        runner = self.runner()
        def fake_command(argv, **_kwargs):
            if argv[1] == 'rev-parse':
                return b'fixture-head'
            if argv[1] == 'branch':
                return b'fixture-branch'
            return b''
        with patch.object(qa, 'ROOT', runner.root), patch.object(qa, 'PYTHON', self.root / 'old-python.exe'), \
                patch.object(qa, 'NODE', self.root / 'old-node.exe'), \
                patch.object(Path, 'cwd', return_value=runner.root), patch.object(sys, 'executable', str(self.python)), \
                patch.object(qa, 'current_shipping') as shipping, \
                patch.object(qa, 'consume_task15_lease') as consume, \
                patch.object(qa, 'require_task15_native_sources'), patch.object(qa, 'drive_mappings', return_value={}), \
                patch.object(runner, 'command', side_effect=fake_command) as command:
            runner.preflight()
            self.assertTrue(runner.report['bindingChecks'][0]['completed'])
            qa.write_json(self.root / 'preflight-report.json', runner.report)
            self.assertEqual(command.call_count, 3)
            self.assertEqual(shipping.call_count, 1)
            consume.assert_not_called()
            self.node.write_bytes(b'node altered, never executed')
            with self.assertRaises(qa.QaError):
                runner.preflight('postflight ')
            self.assertEqual(command.call_count, 3)
            consume.assert_not_called()

    def test_preflight_rejects_wrong_interpreter_before_shipping_or_commands(self) -> None:
        runner = self.runner()
        other = self.root / 'other.exe'
        other.write_bytes(self.python.read_bytes())
        with patch.object(qa, 'ROOT', runner.root), patch.object(Path, 'cwd', return_value=runner.root), \
                patch.object(sys, 'executable', str(other)), patch.object(qa, 'current_shipping') as shipping, \
                patch.object(runner, 'command') as command:
            with self.assertRaises(qa.QaError):
                runner.preflight()
            shipping.assert_not_called()
            command.assert_not_called()

    def test_non_task15_preflight_keeps_the_fixed_interpreter(self) -> None:
        runner = self.runner(14)
        with patch.object(qa, 'ROOT', runner.root), patch.object(qa, 'PYTHON', self.root / 'old-python.exe'), \
                patch.object(Path, 'cwd', return_value=runner.root), patch.object(sys, 'executable', str(self.python)), \
                patch.object(runner, 'command') as command:
            with self.assertRaisesRegex(qa.QaError, 'actual fixed interpreter'):
                runner.preflight()
            command.assert_not_called()

    def test_native_ui_propagates_original_python_argv_before_any_node_launch(self) -> None:
        from tools import three_qa_native_ui
        runner = self.runner()
        module = runner.root / 'workbench' / 'tests' / 'native-observer-capture.mjs'
        module.parent.mkdir(parents=True)
        module.write_bytes(b'fixture observer, never imported')
        runner.context.update(firstClock='fixture-start', deadline='fixture-deadline',
                              task14_15={'uiBuildRoot': str(runner.root / '.omo' / 'build' / 'ui'),
                                         'shipping': {'case': 'happy'}})
        matrices = {'domainScope': {'path': 'scope.json', 'bytes': 1, 'sha256': 'a' * 64},
                    'taskInventory': {'path': 'inventory.json', 'bytes': 1, 'sha256': 'b' * 64}}
        with patch.object(qa, 'current_shipping', return_value={'observer': qa.identity(module)}), \
                patch.object(qa, 'require_task15_matrix_inputs', return_value=matrices), \
                patch.object(runner, 'native', return_value='fixture-worker.exe'), \
                patch.object(runner, 'command', side_effect=qa.QaError('stop before node launch')) as command:
            marker = runner.directory / 'consumed.json'
            marker.write_bytes(b'{}')
            with patch.object(qa, 'consume_task15_lease', return_value=marker) as consume, \
                    self.assertRaisesRegex(qa.QaError, 'stop before node launch'):
                three_qa_native_ui.execute(runner, 15, 'happy')
            command.assert_called_once()
            consume.assert_called_once_with(runner.context, runner.directory)
        self.assertEqual(runner.environment['TASK15_LEASE_MARKER'], str(marker))
        self.assertEqual(runner.report['task15LeaseConsumed'], qa.identity(marker))
        self.assertEqual(json.loads(runner.environment['THREE_QA_ENTRY_ARGV']), sys.orig_argv)
        self.assertEqual(json.loads(runner.environment['TASK15_MATRIX_BINDINGS']), list(matrices.values()))
        self.assertEqual(runner.report['task15MatrixInputs'], matrices)

    def test_native_ui_rejects_cross_case_before_consuming_or_launching(self) -> None:
        from tools import three_qa_native_ui
        runner = self.runner()
        runner.context['task14_15'] = {'shipping': {'case': 'happy'}}
        with patch.object(qa, 'consume_task15_lease') as consume, \
                patch.object(runner, 'command') as command:
            with self.assertRaisesRegex(qa.QaError, 'execution case'):
                three_qa_native_ui.execute(runner, 15, 'failure')
            consume.assert_not_called()
            command.assert_not_called()

    def test_acceptance_requires_both_matrix_inputs_in_the_bound_source_card(self) -> None:
        from tools import task15_scope, three_qa_native_ui
        project = self.root / 'matrix-card'
        inputs = []
        for relative in (task15_scope.ORIGINAL_SCOPE, task15_scope.ORIGINAL_INVENTORY):
            target = project / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(str(relative).encode('utf-8'))
            inputs.append({'path': relative.as_posix(), 'sha256': qa.identity(target)['sha256']})
        card = {'root': str(project), 'inputs': inputs}
        three_qa_native_ui.require_task15_matrix_card(card, project)
        for changed in (
                {'root': str(self.root), 'inputs': inputs},
                {'root': str(project), 'inputs': inputs[:1]},
                {'root': str(project), 'inputs': [*inputs, inputs[0]]}):
            with self.subTest(card=changed), self.assertRaises(qa.QaError):
                three_qa_native_ui.require_task15_matrix_card(changed, project)
        (project / task15_scope.ORIGINAL_INVENTORY).write_bytes(b'changed during run')
        with self.assertRaises(qa.QaError):
            three_qa_native_ui.require_task15_matrix_card(card, project)


class DirectScriptTests(unittest.TestCase):
    def test_invalid_scenario_is_rejected_without_pythonpath_or_runtime(self) -> None:
        environment = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
        environment.pop('PYTHONPATH', None)
        result = subprocess.run([sys.executable, '-s', '-B', str(qa.ROOT / 'tools' / 'three_qa.py'),
                                 '--task', '15', '--case', '__software_only__', '--context', str(qa.ROOT)],
                                cwd=qa.ROOT, env=environment, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=15, check=False)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'], 'FAIL')
        self.assertIn('unknown scenario', json.loads(result.stdout)['reason'])

    def test_list_still_lists_tasks_without_opening_a_context(self) -> None:
        environment = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
        environment.pop('PYTHONPATH', None)
        result = subprocess.run([sys.executable, '-s', '-B', str(qa.ROOT / 'tools' / 'three_qa.py'), '--list'],
                                cwd=qa.ROOT, env=environment, capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=15, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), qa.registry())

    def test_direct_script_rejects_shadowed_tools_before_import(self) -> None:
        with tempfile.TemporaryDirectory(prefix='task15-pythonpath-') as directory:
            foreign = Path(directory) / 'tools'
            foreign.mkdir()
            marker = Path(directory) / 'imported'
            (foreign / '__init__.py').write_text(
                f"from pathlib import Path\nPath({str(marker)!r}).touch()\n", encoding='utf-8')
            environment = dict(os.environ, PYTHONPATH=directory, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([sys.executable, '-s', '-B', str(qa.ROOT / 'tools' / 'three_qa.py'),
                                     '--task', '15', '--case', '__software_only__', '--context', str(qa.ROOT)],
                                    cwd=qa.ROOT, env=environment, capture_output=True, text=True,
                                    encoding='utf-8', errors='replace', timeout=15, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Repository tools package is shadowed', result.stderr)
            self.assertFalse(marker.exists())


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell entrypoint')
class WindowsEntrypointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix='task15-wrapper-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.context = self.root / 'context.json'
        self.python = Path(sys.executable).resolve()
        self.binding = qa.identity(self.python)
        self.powershell = Path(os.environ['SystemRoot']) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
        self.wrapper = qa.ROOT / 'tools' / 'three-qa.ps1'
        self.write_context(self.binding)

    def write_context(self, binding) -> None:
        self.context.write_text(json.dumps({'tools': {'python': binding}}), encoding='utf-8')

    def invoke(self, *, task: int = 15, with_binding: bool = True,
               executable: Path | None = None, digest: str | None = None) -> subprocess.CompletedProcess:
        argv = [str(self.powershell), '-NoProfile', '-NonInteractive', '-File', str(self.wrapper),
                '-Task', str(task), '-Case', '__software_only__', '-Context', str(self.context)]
        if with_binding:
            argv += ['-PythonExecutable', str(executable or self.python),
                     '-PythonSha256', digest if digest is not None else self.binding['sha256']]
        environment = dict(os.environ)
        environment.pop('PYTHONPATH', None)
        return subprocess.run(argv, cwd=qa.ROOT, env=environment, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=15, check=False)

    def test_bound_interpreter_reaches_only_invalid_scenario_rejection(self) -> None:
        result = self.invoke()
        self.assertEqual(result.returncode, 2, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'FAIL')
        self.assertIn('unknown scenario', response['reason'])

    def test_utf8_bom_context_keeps_the_same_binding(self) -> None:
        self.context.write_bytes(b'\xef\xbb\xbf' + self.context.read_bytes())
        result = self.invoke()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('unknown scenario', json.loads(result.stdout)['reason'])

    def test_missing_or_changed_explicit_identity_never_launches(self) -> None:
        other = self.root / 'other.exe'
        other.write_bytes(b'not an executable')
        for kwargs in ({'with_binding': False}, {'executable': other}, {'digest': '0' * 64},
                       {'digest': 'A' * 64}):
            with self.subTest(kwargs=kwargs):
                result = self.invoke(**kwargs)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('unknown scenario', result.stdout + result.stderr)
                self.assertIn('Task15', result.stderr)

    def test_changed_malformed_and_noninteger_context_bindings_refuse(self) -> None:
        bad = [
            None,
            dict(self.binding, bytes=True),
            dict(self.binding, bytes=float(self.binding['bytes'])),
            dict(self.binding, bytes=self.binding['bytes'] + 1),
            dict(self.binding, sha256='0' * 64),
            dict(self.binding, path='python.exe'),
            dict(self.binding, extra='unregistered'),
        ]
        for binding in bad:
            with self.subTest(binding=binding):
                self.write_context(copy.deepcopy(binding))
                result = self.invoke()
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('unknown scenario', result.stdout + result.stderr)
                self.assertIn('Task15', result.stderr)

    def test_changed_python_bytes_are_rejected_even_when_size_matches(self) -> None:
        executable = self.root / 'fixture.exe'
        executable.write_bytes(b'original')
        binding = qa.identity(executable)
        self.write_context(binding)
        executable.write_bytes(b'modified')
        result = self.invoke(executable=executable, digest=binding['sha256'])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Task15 Python bytes differ', result.stderr)
        self.assertNotIn('unknown scenario', result.stdout + result.stderr)

    def test_context_is_locked_until_the_python_child_exits(self) -> None:
        project = self.root / 'isolated-project'
        tools = project / 'tools'
        tools.mkdir(parents=True)
        wrapper = tools / 'three-qa.ps1'
        shutil.copyfile(self.wrapper, wrapper)
        ready, release = self.root / 'ready', self.root / 'release'
        (tools / 'three_qa.py').write_text(
            'import pathlib, sys, time\n'
            'assert "__software_only__" in sys.argv\n'
            f'ready = pathlib.Path({str(ready)!r})\n'
            f'release = pathlib.Path({str(release)!r})\n'
            'ready.write_text("ready")\n'
            'deadline = time.monotonic() + 10\n'
            'while not release.exists() and time.monotonic() < deadline:\n'
            '    time.sleep(0.02)\n'
            'sys.exit(2 if release.exists() else 3)\n', encoding='utf-8')
        argv = [str(self.powershell), '-NoProfile', '-NonInteractive', '-File', str(wrapper),
                '-Task', '15', '-Case', '__software_only__', '-Context', str(self.context),
                '-PythonExecutable', str(self.python), '-PythonSha256', self.binding['sha256']]
        environment = dict(os.environ)
        environment.pop('PYTHONPATH', None)
        child = subprocess.Popen(argv, cwd=project, env=environment, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, encoding='utf-8', errors='replace')
        try:
            deadline = time.monotonic() + 8
            while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), 'isolated Python fixture did not start')
            with self.assertRaises(PermissionError):
                descriptor = os.open(self.context, os.O_WRONLY)
                os.close(descriptor)
            release.write_text('done', encoding='utf-8')
            stdout, stderr = child.communicate(timeout=10)
            self.assertEqual(child.returncode, 2, stdout + stderr)
            descriptor = os.open(self.context, os.O_WRONLY)
            os.close(descriptor)
        finally:
            release.touch(exist_ok=True)
            if child.poll() is None:
                try:
                    child.communicate(timeout=12)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.communicate(timeout=10)

    def test_task14_preserves_its_existing_fixed_entrypoint(self) -> None:
        result = self.invoke(task=14, with_binding=False)
        if qa.PYTHON.is_file():
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('unknown scenario', json.loads(result.stdout)['reason'])
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Fixed Python missing', result.stderr)


if __name__ == '__main__':
    unittest.main()
