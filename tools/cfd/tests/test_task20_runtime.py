"""Nonprivileged task20 components; synthetic facts never prove native authority."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
import uuid

from tools.cfd import contracts, job, linux_job
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_authority import REQUIRED_ROLES, match_entry, read_runtime_policy
from tools.cfd.task20_configuration import parse_configuration, review_bundle, unit_argv
from tools.cfd.task20_protocol import Deadline, Owner, ReadyGate, guest_deadline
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
        self.assertEqual(result.end, 907177.75)
        self.assertEqual(result.remaining(900005), 7172.75)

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

    def test_aggregate_96mib_and_manager_extra_byte_fail_before_target_creation(self):
        logs = SharedLogs(self.writer, 4096)
        logs.allocate(1024)
        with self.assertRaises(contracts.ContractError):logs.append('native', 'oversized', b'x' * 4097)
        self.assertFalse((self.writer.root / 'oversized').exists())
        logs.append('manager', 'manager.log', b'x' * 1024)
        with self.assertRaises(contracts.ContractError):logs.append('manager', 'extra', b'x')
        self.assertFalse((self.writer.root / 'extra').exists())

    def test_claim_handle_rejects_concurrent_modification_until_scope_exits(self):
        if os.name != 'nt':self.skipTest('Windows sharing semantics')
        with job.claim(self.root, {'nonce': self.nonce}):
            with self.assertRaises(OSError):(self.root / 'active.claim').write_bytes(b'replace')
        self.assertFalse((self.root / 'active.claim').exists())
