"""Nonprivileged task20 components; synthetic facts never prove native authority."""
from __future__ import annotations

from copy import deepcopy
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job, task20_accounting
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_authority import REQUIRED_ROLES, match_entry, read_runtime_policy
from tools.cfd.task20_configuration import parse_configuration, review_bundle, unit_argv
from tools.cfd.task20_protocol import Deadline, Owner, ReadyGate, conservative_guest_end, guest_deadline
from tools.cfd.tests.test_job_contract import preserved_root


def config_fixture(run_id: str) -> dict:
    return {'runId': run_id, 'imageBytes': 67108864, 'inodes': 128, 'blockBytes': 4096,
            'fileLimit_bytes': 8388608, 'directoryLimit_bytes': 1048576, 'externalBound_bytes': 16777216,
            'linuxPartition_bytes': 1207959552, 'windowsPartition_bytes': 134217728, 'managerLog_bytes': 1024,
            'clockError_s': .25, 'managerStopBound_s': 4,
            'dependencies': [{'path': '/usr/bin/python3.12', 'sha256': '1' * 64}]}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        self.gate = ReadyGate(self.owner, Deadline(200, 10))
        self.observed = {'DynamicUser': 'yes', 'pid': 42, 'startTicks': 123, 'uid': 61234, 'gid': 61234, 'unitInvocationId': 'fresh'}
        self.hello = {'event': 'HELLO', **self.owner.frame(), **{k: self.observed[k] for k in ('pid', 'startTicks', 'uid', 'gid', 'unitInvocationId')}}

    def test_clock_sample_uses_original_host_end_and_guest_sample(self):
        result = guest_deadline({'guestMonotonic_s': 900000}, Deadline(7300, 10), (118, 122, .25))
        self.assertLessEqual(result.end, 907177.75)
        self.assertLess(907177.75 - result.end, 1e-8)
        self.assertEqual(result.remaining(900005), result.end - 900005)

    def test_clock_translation_does_not_round_past_exact_original_cutoff(self):
        sample = 466422.4665594443
        host_end, host_received = 1281181.261963697, 1281019.2936887152
        error = 0.08553899448579969
        result = guest_deadline({'guestMonotonic_s': sample}, Deadline(host_end, 0),
                                (host_received, host_received, error))
        exact = (Fraction.from_float(sample) + Fraction.from_float(host_end)
                 - Fraction.from_float(host_received) - Fraction.from_float(error))
        self.assertLessEqual(Fraction.from_float(result.end), exact)

    def test_cancel_clock_translation_is_bounded_even_when_old_expression_rounds_up(self):
        sample = 471569.4458239462
        host_end, host_received = 471571.9027912698, 471569.44583937764
        exact = (Fraction.from_float(sample) + Fraction.from_float(host_end)
                 - Fraction.from_float(host_received))
        old = sample + host_end - host_received
        self.assertGreater(Fraction.from_float(old), exact)
        result = conservative_guest_end(sample, host_end, host_received, 0)
        self.assertLessEqual(Fraction.from_float(result), exact)
        self.assertLess(float(exact) - result, 1e-8)

    def test_expired_host_does_not_create_new_guest_window(self):
        with self.assertRaises(contracts.ContractError):
            guest_deadline({'guestMonotonic_s': 900000}, Deadline(120, 10), (118, 122, 0))

    def test_hello_ready_solver_and_earlier_ack_preserve_one_slot(self):
        self.gate.accept_hello(self.hello, self.observed)
        ready = self.gate.ownership_ready({'beforeOwner': 0, 'afterMode': 0o700, 'afterOwner': 61234, 'afterGid': 61234}, 120)
        events = []
        reserved = self.gate.reserve_solver(125, 30, events.append)
        ack = {'action': 'solver_deadline_ack', **self.owner.frame(), 'guestDeadline_s': 150}
        self.assertEqual(self.gate.accept_solver_ack(ack, reserved, 126), 150)
        self.assertEqual(ready['guestDeadline_s'], 200)
        self.assertEqual(len(events), 1)
        with self.assertRaises(contracts.ContractError):
            self.gate.reserve_solver(126, 30, events.append)

    def test_uid_reuse_wrong_birth_static_user_and_wrong_invocation_never_ready(self):
        for key, bad in (('uid', 1000), ('startTicks', 124), ('unitInvocationId', 'old'), ('nonce', str(uuid.uuid4()))):
            with self.subTest(key=key):
                hello = dict(self.hello, **{key: bad})
                gate = ReadyGate(self.owner, Deadline(200, 10))
                with self.assertRaises(contracts.ContractError):gate.accept_hello(hello, self.observed)
                self.assertFalse(gate.ready)

    def test_hello_numeric_aliases_do_not_match_observed_kernel_identity(self):
        for key in ('pid', 'startTicks', 'uid', 'gid'):
            with self.subTest(key=key):
                hello = dict(self.hello, **{key: float(self.observed[key])})
                gate = ReadyGate(self.owner, Deadline(200, 10))
                with self.assertRaises(contracts.ContractError):
                    gate.accept_hello(hello, self.observed)
                self.assertFalse(gate.hello)

    def test_no_write_permission_before_ready_and_no_ready_replay(self):
        with self.assertRaises(contracts.ContractError):self.gate.reserve_solver(125, 30, lambda _: self.fail('slot persisted before ready'))
        self.gate.accept_hello(self.hello, self.observed)
        self.gate.ownership_ready({'beforeOwner': 0, 'afterMode': 0o700, 'afterOwner': 61234, 'afterGid': 61234}, 120)
        with self.assertRaises(contracts.ContractError):self.gate.ownership_ready({'beforeOwner': 0, 'afterMode': 0o700, 'afterOwner': 61234, 'afterGid': 61234}, 121)

    def test_cancel_deadline_never_extends_original_end(self):
        result = Deadline(200, 10).cancel(198, 5)
        self.assertEqual(result.end, 200)
        self.assertEqual(Deadline(200, 10).cancel(150, 5).end, 155)


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.value = {'jobId': str(uuid.uuid4()), 'runId': str(uuid.uuid4()), 'generation': 0,
                      'inputArtifacts': [{'id': role, 'role': role, 'sha256': contracts.digest(role.encode())} for role in sorted(REQUIRED_ROLES)], 'outputArtifacts': []}
        self.artifacts = ({'sha256': 'a' * 64}, {'sha256': 'b' * 64})
        self.entry = {'configId': 'maintainer-fixture-only', **{k: self.value[k] for k in ('jobId', 'runId', 'generation')},
                      'bindingSha256': 'a' * 64, 'approvalSha256': 'b' * 64,
                      'evidence': [{'id': a['id'], 'sha256': a['sha256']} for a in self.value['inputArtifacts']]}

    def test_exact_registry_bytes_match_every_evidence_hash(self):
        raw = contracts.encoded({'entries': [self.entry]})
        proof = match_entry(raw, self.value, self.artifacts)
        self.assertEqual(proof['registrySha256'], contracts.digest(raw))
        self.assertEqual(proof['entryIndex'], 0)

    def test_self_approval_changed_hash_missing_evidence_and_duplicate_entry_rejected(self):
        for mode in ('binding', 'evidence', 'missing', 'duplicate'):
            with self.subTest(mode=mode):
                entry = deepcopy(self.entry)
                match mode:
                    case 'binding':entry['bindingSha256'] = 'c' * 64
                    case 'evidence':entry['evidence'][0]['sha256'] = 'c' * 64
                    case 'missing':entry['evidence'].pop()
                    case 'duplicate':pass
                entries = [entry, dict(entry, configId='second')] if mode == 'duplicate' else [entry]
                with self.assertRaises(contracts.ContractError):match_entry(contracts.encoded({'entries': entries}), self.value, self.artifacts)

    def test_public_authority_reader_has_no_registry_override(self):
        with self.assertRaises(contracts.ContractError):read_runtime_policy(self.value, {'approvalRef': 'supplied-approved'}, Path.cwd())


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.run = str(uuid.uuid4())
        self.raw = config_fixture(self.run)
        self.budget = dict(job.MAXIMA)

    def test_capacity_counts_image_all_inodes_external_and_copy_partition(self):
        result = parse_configuration(contracts.encoded(self.raw), self.budget)
        self.assertEqual(result.logical_bound, 1157627904)
        self.assertLessEqual(result.logical_bound, result.linux_bytes)

    def test_non_aligned_directory_real_inode_rounding_and_copy_overflow_rejected(self):
        for key, value in (('directoryLimit_bytes', 1048064), ('inodes', 100000), ('windowsPartition_bytes', 53687091200), ('clockError_s', True)):
            with self.subTest(key=key), self.assertRaises(contracts.ContractError):
                parse_configuration(contracts.encoded(dict(self.raw, **{key: value})), self.budget)

    def test_dynamic_unit_has_finite_remaining_time_fixed_filter_and_no_static_uid(self):
        config = parse_configuration(contracts.encoded(self.raw), self.budget)
        binding = {'linuxSourceRoot': '/mnt/c/frozen', 'linuxJobPath': '/mnt/c/frozen/job.json', '_budget': self.budget}
        argv = unit_argv(config, binding, 50)
        self.assertIn('--property=DynamicUser=yes', argv)
        self.assertIn('--property=RuntimeMaxSec=46s', argv)
        self.assertNotIn('--property=User=1000', argv)
        self.assertIn('--property=LimitFSIZE=8388608:8388608', argv)
        self.assertEqual(argv[-3:], ['execute', '--job', binding['linuxJobPath']])


class AccountingTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.run, self.nonce = str(uuid.uuid4()), str(uuid.uuid4())
        self.writer = job.LogicalWriter(self.root / 'spool', 200000, 1000, self.run, 0, self.nonce)

    def test_same_journal_grant_and_both_streams_reopen_without_reset(self):
        logs = SharedLogs(self.writer, 4096)
        self.assertEqual(logs.allocate(1024), {'manager_bytes': 1024, 'native_bytes': 3072, 'log_bytes': 4096})
        logs.append('manager', 'manager.stdout', b'a' * 500)
        logs.append('native', 'native.stderr', b'b' * 1000)
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        same = SharedLogs(reopened, 4096)
        self.assertEqual(same.charged, {'manager': 500, 'native': 1000})
        with self.assertRaises(contracts.ContractError):same.allocate(1024)

    def test_existing_view_cannot_allocate_a_second_grant(self):
        first = SharedLogs(self.writer, 4096)
        second = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        with self.assertRaises(contracts.ContractError) as caught:
            second.allocate(1024)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(SharedLogs(self.writer, 4096).capacities, {'manager': 1024, 'native': 3072})

    def test_existing_view_uses_current_spend_before_charge(self):
        first = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        second = SharedLogs(self.writer, 4096)
        first.charge('native', 3000)
        with self.assertRaises(contracts.ContractError) as caught:
            second.charge('native', 100)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertEqual(SharedLogs(self.writer, 4096).charged['native'], 3000)

    def test_existing_view_replays_charge_committed_before_writer_exception(self):
        first = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        second = SharedLogs(self.writer, 4096)
        original_write = self.writer.write

        def write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == first.path:
                raise OSError('injected after commit')

        with patch.object(self.writer, 'write', side_effect=write):
            with self.assertRaisesRegex(OSError, 'injected after commit'):
                first.charge('native', 3000)
        self.assertEqual(second.snapshot()[1]['native'], 3000)
        with self.assertRaises(contracts.ContractError) as caught:
            second.charge('native', 100)
        self.assertEqual(caught.exception.code, 'LogBudgetExceeded')
        self.assertEqual(first.charged['native'], 3000)
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        self.assertEqual(SharedLogs(reopened, 4096).charged['native'], 3000)

    def test_existing_view_cannot_reallocate_after_first_grant_committed_then_raised(self):
        first = SharedLogs(self.writer, 4096)
        second = SharedLogs(self.writer, 4096)
        original_write = self.writer.write

        def write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == first.path:
                raise OSError('injected after first grant')

        with patch.object(self.writer, 'write', side_effect=write):
            with self.assertRaisesRegex(OSError, 'injected after first grant'):
                first.allocate(1024)
        with self.assertRaises(contracts.ContractError) as caught:
            second.allocate(1024)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        self.assertEqual(SharedLogs(reopened, 4096).capacities, {'manager': 1024})

    def test_existing_writer_rejects_different_original_log_limit(self):
        SharedLogs(self.writer, 4096)
        with self.assertRaises(contracts.ContractError) as caught:
            SharedLogs(self.writer, 8192)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_wrong_limit_on_reopened_writer_does_not_replace_original_grant(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        logs.charge('native', 512)
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        with self.assertRaises(contracts.ContractError) as caught:
            SharedLogs(reopened, 8192)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')
        self.assertEqual(SharedLogs(reopened, 4096).snapshot(),
                         ({'manager': 1024, 'native': 3072}, {'manager': 0, 'native': 512}))

    def test_new_view_detects_changed_original_journal_bytes(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        original = self.writer.root / logs.path
        raw = original.read_bytes()
        original.write_bytes(raw.replace(b'"bytes":1024', b'"bytes":1025', 1))
        with self.assertRaises(contracts.ContractError) as caught:
            SharedLogs(self.writer, 4096)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_snapshot_detects_changed_original_journal_bytes(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        original = self.writer.root / logs.path
        raw = original.read_bytes()
        original.write_bytes(raw.replace(b'"bytes":1024', b'"bytes":1025', 1))
        with self.assertRaises(contracts.ContractError) as caught:
            logs.snapshot()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_snapshot_rejects_replaced_original_with_identical_bytes(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        original = self.writer.root / logs.path
        raw = original.read_bytes()
        original.rename(original.with_name('preserved-log-grants.jsonl'))
        original.write_bytes(raw)
        with self.assertRaises(contracts.ContractError) as caught:
            logs.snapshot()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_replay_streams_a_committed_log_journal_larger_than_one_mib(self):
        writer = job.LogicalWriter(self.root / 'large-journal', 4_000_000, 1000, self.run, 0, self.nonce)
        limit = 67108864
        row = contracts.encoded({'event': 'charge', 'stream': 'native', 'bytes': 1, 'limit': limit})
        count = 1048576 // len(row) + 1
        raw = (contracts.encoded({'event': 'grant', 'stream': 'manager', 'bytes': 1024, 'limit': limit})
               + contracts.encoded({'event': 'grant', 'stream': 'native', 'bytes': limit - 1024, 'limit': limit})
               + row * count)
        self.assertGreater(len(raw), 1048576)
        writer.write('control/log-grants.jsonl', raw)
        logs = SharedLogs(writer, limit)
        self.assertEqual(logs.snapshot()[1]['native'], count)
        reopened = job.LogicalWriter(writer.root, 4_000_000, 1000, self.run, 0, self.nonce, create=False)
        self.assertEqual(SharedLogs(reopened, limit).snapshot()[1]['native'], count)

    def test_replay_rejects_an_incomplete_last_journal_line(self):
        row = contracts.encoded({'event': 'grant', 'stream': 'manager', 'bytes': 1024, 'limit': 4096})
        self.writer.write('control/log-grants.jsonl', row.rstrip(b'\n'))
        with self.assertRaises(contracts.ContractError) as caught:
            SharedLogs(self.writer, 4096)
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_snapshot_stops_journal_replay_after_deadline(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        logs.charge('native', 10)
        original_parse = task20_accounting.strict_json
        now, parsed = [5.0], []

        def parse(raw):
            result = original_parse(raw)
            parsed.append(raw)
            now[0] = 10.0
            return result

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(task20_accounting, 'strict_json', side_effect=parse):
            with self.assertRaises(contracts.ContractError) as caught:
                logs.snapshot(deadline=Deadline(10.0, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(parsed), 1)

    def test_new_view_stops_replay_at_original_deadline_without_publishing_partial_state(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        logs.charge('native', 10)
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        original_parse = task20_accounting.strict_json
        now, parsed = [5.0], []

        def parse(raw):
            result = original_parse(raw)
            parsed.append(raw)
            now[0] = 10.0
            return result

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(task20_accounting, 'strict_json', side_effect=parse):
            with self.assertRaises(contracts.ContractError) as caught:
                SharedLogs(reopened, 4096, deadline=Deadline(10.0, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(parsed), 1)
        self.assertIsNone(reopened.log_accounting_state)
        self.assertEqual(SharedLogs(reopened, 4096).snapshot()[1]['native'], 10)

    def test_allocate_stops_changed_journal_replay_at_original_deadline(self):
        logs = SharedLogs(self.writer, 4096)
        rows = (contracts.encoded({'event': 'grant', 'stream': 'manager', 'bytes': 1024, 'limit': 4096})
                + contracts.encoded({'event': 'grant', 'stream': 'native', 'bytes': 3072, 'limit': 4096})
                + contracts.encoded({'event': 'charge', 'stream': 'native', 'bytes': 1, 'limit': 4096}))
        self.writer.write(logs.path, rows)
        original_parse = task20_accounting.strict_json
        now, parsed = [5.0], []

        def parse(raw):
            result = original_parse(raw)
            parsed.append(raw)
            now[0] = 10.0
            return result

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(task20_accounting, 'strict_json', side_effect=parse):
            with self.assertRaises(contracts.ContractError) as caught:
                logs.allocate(1024, deadline=Deadline(10.0, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(parsed), 1)
        self.assertEqual(logs.snapshot()[1]['native'], 1)

    def test_charge_stops_recovery_replay_at_original_deadline(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        original_write = self.writer.write

        def write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == logs.path:
                raise OSError('injected after commit')

        with patch.object(self.writer, 'write', side_effect=write):
            with self.assertRaisesRegex(OSError, 'injected after commit'):
                logs.charge('native', 10)
        original_parse = task20_accounting.strict_json
        now, parsed = [5.0], []

        def parse(raw):
            result = original_parse(raw)
            parsed.append(raw)
            now[0] = 10.0
            return result

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(task20_accounting, 'strict_json', side_effect=parse):
            with self.assertRaises(contracts.ContractError) as caught:
                logs.charge('native', 1, deadline=Deadline(10.0, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(parsed), 1)
        self.assertEqual(logs.snapshot()[1]['native'], 10)

    def test_committed_event_fallback_stops_replay_at_original_deadline(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        original_write = self.writer.write
        original_parse = task20_accounting.strict_json
        now, parsed = [5.0], []

        def write(path, raw, **kwargs):
            original_write(path, raw, **kwargs)
            if path == logs.path:
                extra = contracts.encoded({'event': 'charge', 'stream': 'native', 'bytes': 0, 'limit': 4096})
                original_write(path, extra, append=True, deadline=kwargs.get('deadline'))

        def parse(raw):
            result = original_parse(raw)
            parsed.append(raw)
            now[0] = 10.0
            return result

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(task20_accounting, 'strict_json', side_effect=parse), \
                patch.object(self.writer, 'write', side_effect=write):
            with self.assertRaises(contracts.ContractError) as caught:
                logs.charge('native', 1, deadline=Deadline(10.0, 0))
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(len(parsed), 1)
        self.assertEqual(logs.snapshot()[1]['native'], 1)

    def test_log_counters_are_snapshots_not_mutable_grant_state(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        capacities, charged = logs.snapshot()
        capacities['native'] = 0
        charged['native'] = 3072
        logs.capacities['manager'] = 0
        logs.charged['manager'] = 1024
        self.assertEqual(logs.snapshot(), ({'manager': 1024, 'native': 3072}, {'manager': 0, 'native': 0}))

    def test_snapshot_rejects_pending_writer(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        with self.writer.mutex:
            self.writer.poisoned = True
        with self.assertRaises(contracts.ContractError) as caught:
            logs.snapshot()
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_two_views_cannot_concurrently_allocate_two_splits(self):
        first = SharedLogs(self.writer, 4096)
        second = SharedLogs(self.writer, 4096)
        barrier = threading.Barrier(3)
        outcomes = []
        outcome_lock = threading.Lock()

        def allocate(logs):
            barrier.wait(timeout=10)
            try:
                logs.allocate(1024)
                result = 'allocated'
            except contracts.ContractError as error:
                result = error.code
            with outcome_lock:
                outcomes.append(result)

        threads = [threading.Thread(target=allocate, args=(logs,), daemon=True) for logs in (first, second)]
        for thread in threads:
            thread.start()
        barrier.wait(timeout=10)
        for thread in threads:
            thread.join(timeout=30)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual(outcomes, ['allocated', 'OwnershipOrRecoveryUnknown'])
        reopened = job.LogicalWriter(self.writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
        self.assertEqual(SharedLogs(reopened, 4096).capacities, {'manager': 1024, 'native': 3072})

    def test_two_views_cannot_concurrently_spend_the_same_remaining_grant(self):
        first = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        second = SharedLogs(self.writer, 4096)
        barrier = threading.Barrier(3)
        outcomes = []
        outcome_lock = threading.Lock()

        def append(logs, target):
            barrier.wait(timeout=10)
            try:
                logs.append('native', target, b'x' * 2000)
                result = 'written'
            except contracts.ContractError as error:
                result = error.code
            with outcome_lock:
                outcomes.append((target, result))

        threads = [threading.Thread(target=append, args=(logs, f'parallel-{index}.log'), daemon=True)
                   for index, logs in enumerate((first, second))]
        for thread in threads:
            thread.start()
        barrier.wait(timeout=10)
        for thread in threads:
            thread.join(timeout=30)
            self.assertFalse(thread.is_alive())
        self.assertCountEqual([result for _, result in outcomes], ['written', 'LogBudgetExceeded'])
        self.assertEqual(SharedLogs(self.writer, 4096).charged['native'], 2000)
        for target, result in outcomes:
            self.assertEqual((self.writer.root / target).exists(), result == 'written')

    def test_waiting_for_other_view_cannot_restart_deadline(self):
        first = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        second = SharedLogs(self.writer, 4096)
        self.assertIs(first.lock, second.lock)
        entered = threading.Event()
        failures = []
        now = [5.0]

        def charge():
            entered.set()
            try:
                second.charge('native', 1, deadline=Deadline(10.0, 0))
            except contracts.ContractError as error:
                failures.append(error)

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]):
            with first.lock:
                worker = threading.Thread(target=charge, daemon=True)
                worker.start()
                self.assertTrue(entered.wait(10))
                now[0] = 11.0
            worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertEqual([error.code for error in failures], ['BlockBudgetExceeded'])
        self.assertEqual(SharedLogs(self.writer, 4096).charged['native'], 0)

    def test_snapshot_cannot_succeed_after_waiting_past_deadline(self):
        first = SharedLogs(self.writer, 4096)
        first.allocate(1024)
        second = SharedLogs(self.writer, 4096)
        entered = threading.Event()
        outcomes = []
        now = [5.0]

        def read():
            entered.set()
            try:
                second.snapshot(deadline=Deadline(10.0, 0))
                outcomes.append('read')
            except contracts.ContractError as error:
                outcomes.append(error.code)

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]):
            with first.lock:
                worker = threading.Thread(target=read, daemon=True)
                worker.start()
                self.assertTrue(entered.wait(10))
                now[0] = 11.0
            worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, ['BlockBudgetExceeded'])

    def test_snapshot_cannot_succeed_after_waiting_for_writer_past_deadline(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        entered = threading.Event()
        outcomes = []
        now = [5.0]
        original_check = logs._check

        def check(**kwargs):
            entered.set()
            original_check(**kwargs)

        def read():
            try:
                logs.snapshot(deadline=Deadline(10.0, 0))
                outcomes.append('read')
            except contracts.ContractError as error:
                outcomes.append(error.code)

        with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                patch.object(logs, '_check', side_effect=check):
            with self.writer.mutex:
                worker = threading.Thread(target=read, daemon=True)
                worker.start()
                self.assertTrue(entered.wait(10))
                now[0] = 11.0
            worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outcomes, ['BlockBudgetExceeded'])

    def test_aggregate_96mib_and_manager_extra_byte_fail_before_target_creation(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        with self.assertRaises(contracts.ContractError):logs.append('native', 'oversized', b'x' * 4097)
        self.assertFalse((self.writer.root / 'oversized').exists())
        logs.append('manager', 'manager.log', b'x' * 1024)
        with self.assertRaises(contracts.ContractError):logs.append('manager', 'extra', b'x')
        self.assertFalse((self.writer.root / 'extra').exists())

    def test_checked_append_preserves_charge_and_stops_at_each_boundary(self):
        phases = ('before-charge', 'after-charge', 'before-target', 'during-reservation',
                  'after-data', 'after-target', 'success')
        for phase in phases:
            with self.subTest(phase=phase):
                writer = job.LogicalWriter(self.root / ('checked-' + phase), 200000, 1000,
                                           self.run, 0, self.nonce)
                logs = SharedLogs(writer, 4096)
                logs.allocate(1024)
                now = [11.0 if phase == 'before-charge' else 5.0]
                original_charge, original_write = logs._charge, writer.write
                original_checked_write = writer._checked_write

                def charge(*args, **kwargs):
                    original_charge(*args, **kwargs)
                    if phase == 'after-charge':
                        now[0] = 11.0

                def write(relative, raw, **kwargs):
                    if phase == 'before-target' and relative == 'checked.log':
                        now[0] = 11.0
                    original_write(relative, raw, **kwargs)
                    if phase == 'after-target' and relative == 'checked.log':
                        now[0] = 11.0

                def checked_write(stream, raw, **kwargs):
                    count = original_checked_write(stream, raw, **kwargs)
                    if ((phase == 'during-reservation' and b'"targetFileId":"checked.log@NEW"' in raw)
                            or (phase == 'after-data' and raw == b'abc')):
                        now[0] = 11.0
                    return count

                with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(logs, '_charge', side_effect=charge), \
                        patch.object(writer, 'write', side_effect=write), \
                        patch.object(writer, '_checked_write', side_effect=checked_write):
                    if phase == 'success':
                        logs.append('manager', 'checked.log', b'abc', deadline=Deadline(10.0, 0))
                    else:
                        with self.assertRaises(contracts.ContractError) as caught:
                            logs.append('manager', 'checked.log', b'abc', deadline=Deadline(10.0, 0))
                        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                expected_charge = 0 if phase == 'before-charge' else 3
                self.assertEqual(logs.charged['manager'], expected_charge)
                pending = phase in ('during-reservation', 'after-data')
                self.assertEqual(writer.poisoned, pending)
                target = writer.root / 'checked.log'
                self.assertEqual(target.exists(), phase in ('after-data', 'after-target', 'success'))
                if target.exists():
                    self.assertEqual(target.read_bytes(), b'abc')
                reopened = job.LogicalWriter(writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
                self.assertEqual(reopened.poisoned, pending)
                if pending:
                    self.assertGreater(reopened.pending, 0)
                    with self.assertRaises(contracts.ContractError):
                        SharedLogs(reopened, 4096)
                else:
                    self.assertEqual(SharedLogs(reopened, 4096).charged['manager'], expected_charge)

    def test_checked_remote_charge_keeps_persisted_bytes_after_deadline(self):
        for phase in ('before-charge', 'during-reservation', 'after-persist', 'success'):
            with self.subTest(phase=phase):
                writer = job.LogicalWriter(self.root / ('charge-' + phase), 200000, 1000,
                                           self.run, 0, self.nonce)
                logs = SharedLogs(writer, 4096)
                logs.allocate(1024)
                now = [11.0 if phase == 'before-charge' else 5.0]
                original_event, original_write = logs._event, writer._checked_write

                def event(kind, stream, count, **kwargs):
                    original_event(kind, stream, count, **kwargs)
                    if kind == 'charge' and phase == 'after-persist':
                        now[0] = 11.0

                def write(stream, raw, **kwargs):
                    count = original_write(stream, raw, **kwargs)
                    if phase == 'during-reservation' and b'"outcome":"reserved"' in raw:
                        now[0] = 11.0
                    return count

                with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(logs, '_event', side_effect=event), \
                        patch.object(writer, '_checked_write', side_effect=write):
                    if phase == 'success':
                        logs.charge('manager', 3, deadline=Deadline(10.0, 0))
                    else:
                        with self.assertRaises(contracts.ContractError) as caught:
                            logs.charge('manager', 3, deadline=Deadline(10.0, 0))
                        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                expected_charge = 3 if phase in ('after-persist', 'success') else 0
                self.assertEqual(logs.charged['manager'], expected_charge)
                self.assertEqual(writer.poisoned, phase == 'during-reservation')
                reopened = job.LogicalWriter(writer.root, 200000, 1000, self.run, 0, self.nonce, create=False)
                if phase == 'during-reservation':
                    self.assertTrue(reopened.poisoned)
                    self.assertGreater(reopened.pending, 0)
                    with self.assertRaises(contracts.ContractError):
                        SharedLogs(reopened, 4096)
                else:
                    self.assertEqual(SharedLogs(reopened, 4096).charged['manager'], expected_charge)

    def test_started_transaction_stops_after_cutoff_and_keeps_pending(self):
        for operation, expire_on_write in (('charge', 1), ('append', 4)):
            with self.subTest(operation=operation):
                writer = job.LogicalWriter(self.root / ('started-' + operation), 200000, 1000,
                                           self.run, 0, self.nonce)
                logs = SharedLogs(writer, 4096)
                logs.allocate(1024)
                original_write = writer._checked_write
                now, writes = [5.0], []

                def write(stream, raw, **kwargs):
                    result = original_write(stream, raw, **kwargs)
                    writes.append(len(raw))
                    if len(writes) == expire_on_write:
                        now[0] = 11.0
                    return result

                with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                        patch.object(writer, '_checked_write', side_effect=write):
                    with self.assertRaises(contracts.ContractError) as caught:
                        if operation == 'charge':
                            logs.charge('manager', 3, deadline=Deadline(10.0, 0))
                        else:
                            logs.append('manager', 'target', b'abc', deadline=Deadline(10.0, 0))
                self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
                self.assertTrue(writer.poisoned)
                self.assertGreater(writer.pending, 0)
                self.assertEqual(logs.charged['manager'], 3 if operation == 'append' else 0)
                self.assertNotIn('target', writer.paths)
                self.assertFalse((writer.root / 'target').exists())

    def test_checked_log_operation_does_not_charge_after_writer_lock_wait(self):
        for operation in ('append', 'charge'):
            with self.subTest(operation=operation):
                writer = job.LogicalWriter(self.root / ('lock-wait-' + operation), 200000, 1000,
                                           self.run, 0, self.nonce)
                logs = SharedLogs(writer, 4096)
                logs.allocate(1024)
                original_check = logs._check
                entered, failures = threading.Event(), []
                now = [5.0]

                def check(**kwargs):
                    entered.set()
                    original_check(**kwargs)

                def run():
                    try:
                        if operation == 'append':
                            logs.append('manager', 'target', b'abc', deadline=Deadline(10.0, 0))
                        else:
                            logs.charge('manager', 3, deadline=Deadline(10.0, 0))
                    except Exception as exc:
                        failures.append(exc)

                writer.mutex.acquire()
                worker = threading.Thread(target=run)
                held = True
                try:
                    with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                            patch.object(logs, '_check', side_effect=check):
                        worker.start()
                        self.assertTrue(entered.wait(3))
                        now[0] = 11.0
                        writer.mutex.release()
                        held = False
                        worker.join(3)
                finally:
                    if held:
                        writer.mutex.release()
                    if worker.ident is not None:
                        worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(len(failures), 1)
                self.assertEqual(failures[0].code, 'BlockBudgetExceeded')
                self.assertEqual(SharedLogs(writer, 4096).charged['manager'], 0)
                self.assertNotIn('target', writer.paths)

    def test_checked_log_operation_does_not_charge_after_journal_lock_wait(self):
        for operation in ('append', 'charge'):
            with self.subTest(operation=operation):
                writer = job.LogicalWriter(self.root / ('journal-lock-' + operation), 200000, 1000,
                                           self.run, 0, self.nonce)
                logs = SharedLogs(writer, 4096)
                logs.allocate(1024)
                original_check, original_write = logs._check, writer.write
                checked, proceed, writing = threading.Event(), threading.Event(), threading.Event()
                now, failures = [5.0], []

                def check(**kwargs):
                    original_check(**kwargs)
                    checked.set()
                    if not proceed.wait(3):
                        raise TimeoutError('fixture did not release journal writer')

                def write(path, raw, **kwargs):
                    if path == logs.path:
                        writing.set()
                    return original_write(path, raw, **kwargs)

                def run():
                    try:
                        if operation == 'append':
                            logs.append('manager', 'target', b'abc', deadline=Deadline(10.0, 0))
                        else:
                            logs.charge('manager', 3, deadline=Deadline(10.0, 0))
                    except Exception as exc:
                        failures.append(exc)

                worker, held = threading.Thread(target=run), False
                try:
                    with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                            patch.object(logs, '_check', side_effect=check), \
                            patch.object(writer, 'write', side_effect=write):
                        worker.start()
                        self.assertTrue(checked.wait(3))
                        writer.mutex.acquire()
                        held = True
                        proceed.set()
                        self.assertTrue(writing.wait(3))
                        now[0] = 11.0
                        writer.mutex.release()
                        held = False
                        worker.join(3)
                finally:
                    proceed.set()
                    if held:
                        writer.mutex.release()
                    if worker.ident is not None:
                        worker.join(3)
                self.assertFalse(worker.is_alive())
                self.assertEqual(len(failures), 1)
                self.assertEqual(failures[0].code, 'BlockBudgetExceeded')
                self.assertEqual(SharedLogs(writer, 4096).charged['manager'], 0)
                self.assertNotIn('target', writer.paths)

    def test_checked_append_retains_charge_without_target_after_target_lock_wait(self):
        writer = job.LogicalWriter(self.root / 'target-lock', 200000, 1000,
                                   self.run, 0, self.nonce)
        logs = SharedLogs(writer, 4096)
        logs.allocate(1024)
        original_event, original_write = logs._event, writer.write
        charged, proceed, writing = threading.Event(), threading.Event(), threading.Event()
        now, failures = [5.0], []

        def event(kind, stream, count, *, deadline=None):
            original_event(kind, stream, count, deadline=deadline)
            if kind == 'charge':
                charged.set()
                if not proceed.wait(3):
                    raise TimeoutError('fixture did not release target writer')

        def write(path, raw, **kwargs):
            if path == 'target':
                writing.set()
            return original_write(path, raw, **kwargs)

        def run():
            try:
                logs.append('manager', 'target', b'abc', deadline=Deadline(10.0, 0))
            except Exception as exc:
                failures.append(exc)

        worker, held = threading.Thread(target=run), False
        try:
            with patch.object(task20_accounting.time, 'monotonic', side_effect=lambda: now[0]), \
                    patch.object(logs, '_event', side_effect=event), \
                    patch.object(writer, 'write', side_effect=write):
                worker.start()
                self.assertTrue(charged.wait(3))
                writer.mutex.acquire()
                held = True
                proceed.set()
                self.assertTrue(writing.wait(3))
                now[0] = 11.0
                writer.mutex.release()
                held = False
                worker.join(3)
        finally:
            proceed.set()
            if held:
                writer.mutex.release()
            if worker.ident is not None:
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0].code, 'BlockBudgetExceeded')
        self.assertEqual(SharedLogs(writer, 4096).charged['manager'], 3)
        self.assertNotIn('target', writer.paths)

    def test_claim_handle_rejects_concurrent_modification_until_scope_exits(self):
        if os.name != 'nt':self.skipTest('Windows sharing semantics')
        with job.claim(self.root, {'nonce': self.nonce}):
            with self.assertRaises(OSError):(self.root / 'active.claim').write_bytes(b'replace')
        self.assertFalse((self.root / 'active.claim').exists())
