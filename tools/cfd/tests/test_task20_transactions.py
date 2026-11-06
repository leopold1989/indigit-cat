"""Actual disk component transactions; sync callbacks are explicit fixtures."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_configuration import parse_configuration
from tools.cfd.task20_execution import stop_original
from tools.cfd.task20_protocol import Deadline
from tools.cfd.task20_transactions import (checked_cleanup, external_receipt, freeze_seal, prepare_continue,
                                           finalize_receipt, publish_prepared, publish_seal, verify_inventory)
from tools.cfd.tests.test_job_contract import fixture, preserved_root
from tools.cfd.tests.test_task20_runtime import config_fixture


def _publish_to_empty_target(source: Path, target: Path) -> None:
    if target.exists():
        raise FileExistsError(target)
    source.rename(target)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.root = preserved_root(self._testMethodName)
        self.path, self.parent = fixture(self.root)

    def test_empty_target_fixture_preserves_existing_file_or_directory(self):
        for kind in ('file', 'directory'):
            with self.subTest(kind=kind):
                source = self.root / (kind + '.partial')
                source.mkdir()
                (source / 'raw').write_bytes(b'new')
                target = self.root / kind
                if kind == 'file':
                    target.write_bytes(b'old')
                    original = target
                else:
                    target.mkdir()
                    original = target / 'raw'
                    original.write_bytes(b'old')
                with self.assertRaises(FileExistsError):
                    _publish_to_empty_target(source, target)
                self.assertEqual(original.read_bytes(), b'old')
                self.assertEqual((source / 'raw').read_bytes(), b'new')

    def test_production_linux_publication_stays_unavailable(self):
        source = self.root / 'native.partial'
        source.mkdir()
        (source / 'raw').write_bytes(b'unpublished')
        target = self.root / 'native'
        with patch.object(job.os, 'name', 'posix'), self.assertRaises(job.ServiceFailure) as caught:
            job.rename_no_replace(source, target)
        self.assertEqual(caught.exception.code, 3)
        self.assertIn('not selected', caught.exception.reason)
        self.assertFalse(target.exists())
        self.assertEqual((source / 'raw').read_bytes(), b'unpublished')

    def continuation(self):
        child = deepcopy(self.parent)
        child.update(parentRunId=self.parent['runId'], runId=str(uuid.uuid4()), generation=1)
        child['budget'].update(cumulativeWall_s=150, cumulativeSolverCalls=3)
        facts = {'opId': str(uuid.uuid4()), 'nonce': str(uuid.uuid4()), 'parentJournalHash': 'a' * 64,
                 'parentUsageRef': 'parent-usage', 'parentCleanupRef': 'parent-cleanup',
                 'inputInventoryHash': 'b' * 64, 'policySnapshotHash': 'c' * 64,
                 'finalUsage': {'cumulativeWall_s': 150, 'cumulativeSolverCalls': 3,
                                'cumulativeCpu_s': 33, 'cumulativeOutput_bytes': 940},
                 'cleanupConfirmed': True, 'pending_bytes': 0}
        return child, facts

    def test_continue_carries_history_without_parent_change(self):
        child, facts = self.continuation()
        original = contracts.encoded(self.parent)
        intent = prepare_continue(self.parent, child, facts)
        self.assertEqual(intent['parentRunId'], self.parent['runId'])
        self.assertEqual(intent['runId'], child['runId'])
        self.assertEqual(contracts.encoded(self.parent), original)

    def test_continue_unknown_pending_and_reset_refuse(self):
        for mode in ('pending', 'cleanup', 'reset', 'generation'):
            with self.subTest(mode=mode):
                child, facts = self.continuation()
                match mode:
                    case 'pending':facts['pending_bytes'] = 1
                    case 'cleanup':facts['cleanupConfirmed'] = False
                    case 'reset':child['budget']['cumulativeSolverCalls'] = 0
                    case 'generation':child['generation'] = 0
                with self.assertRaises(contracts.ContractError):prepare_continue(self.parent, child, facts)

    def test_continue_missing_cpu_or_output_metric_is_unknown(self):
        # Given: a clean parent chain whose final accounting omits one metric.
        for metric in ('cumulativeCpu_s', 'cumulativeOutput_bytes'):
            with self.subTest(metric=metric):
                child, facts = self.continuation()
                del facts['finalUsage'][metric]
                original = contracts.encoded(self.parent)
                # When / Then: omission cannot publish a continuation intent.
                with self.assertRaises(contracts.ContractError):
                    prepare_continue(self.parent, child, facts)
                self.assertEqual(contracts.encoded(self.parent), original)

    def test_child_publish_is_same_op_idempotent(self):
        child, facts = self.continuation()
        intent = prepare_continue(self.parent, child, facts)
        writer = job.LogicalWriter(self.root / 'child.partial', 100000, 1000, child['runId'], 1, facts['nonce'])
        synchronizations = []
        target = self.root / 'child'
        # This fixture exercises transaction state with an empty target only;
        # it does not claim to implement the production filesystem race guard.
        publish_prepared(writer, intent, (target, _publish_to_empty_target, lambda p: synchronizations.append(str(p))))
        self.assertFalse((self.root / 'child.partial').exists())
        self.assertEqual(json.loads((target / 'continue-intent.json').read_bytes()), intent)
        journal = (target / 'journal.jsonl').read_bytes()
        publish_prepared(writer, intent, (target, job.rename_no_replace, lambda p: self.fail('idempotent retry must not publish')))
        self.assertEqual((target / 'journal.jsonl').read_bytes(), journal)
        self.assertEqual(len(synchronizations), 2)

    def test_child_publish_refuses_conflicting_existing_directory(self):
        child, facts = self.continuation()
        intent = prepare_continue(self.parent, child, facts)
        writer = job.LogicalWriter(self.root / 'child.partial', 100000, 1000, child['runId'], 1, facts['nonce'])
        writer.write('raw', b'prepared')
        target = self.root / 'child'
        target.mkdir()
        original = contracts.encoded({'another': 'operation'})
        (target / 'continue-intent.json').write_bytes(original)
        before_usage = writer.usage()
        with self.assertRaises(contracts.ContractError):
            publish_prepared(writer, intent, (
                target, _publish_to_empty_target,
                lambda _: self.fail('conflicting existing publication must not sync or publish')))
        self.assertEqual(writer.usage(), before_usage)
        self.assertEqual((writer.root / 'raw').read_bytes(), b'prepared')
        self.assertEqual((target / 'continue-intent.json').read_bytes(), original)

    def test_full_inventory_refuses_missing_and_extra(self):
        payload = self.root / 'payload'
        payload.mkdir()
        (payload / 'raw').write_bytes(b'field')
        inventory = [{'path': 'raw', 'bytes': 5, 'sha256': contracts.digest(b'field')}]
        verify_inventory(payload, inventory)
        (payload / 'extra').write_bytes(b'unmetered')
        with self.assertRaises(contracts.ContractError):verify_inventory(payload, inventory)

    def test_seal_publish_reopens_same_meter(self):
        control_art = next(a for a in self.parent['outputArtifacts'] if a['role'] == 'job_control')
        control = json.loads((self.root / control_art['path']).read_bytes())
        control.update(lifecycleState='sealing', completeness='partial', sealRef=None)
        raw = contracts.encoded(control)
        (self.root / control_art['path']).write_bytes(raw)
        control_art.update(bytes=len(raw), sha256=contracts.digest(raw))
        self.parent.update(execution='failed', recording='sealed')
        nonce = str(uuid.uuid4())
        writer = job.LogicalWriter(self.root / 'spool', 200000, 1000, self.parent['runId'], 0, nonce)
        for art in self.parent['inputArtifacts'] + self.parent['outputArtifacts']:
            writer.write('package.partial/' + art['path'], (self.root / art['path']).read_bytes())
        raw = freeze_seal(writer, self.parent, writer.root / 'package.partial')
        source_manifest = (writer.root / 'package.partial/manifest.tmp').read_bytes()
        before_usage = writer.usage()
        target = writer.root / 'sealed'
        for kind in ('file', 'directory'):
            with self.subTest(existing_target=kind):
                if kind == 'file':
                    target.write_bytes(b'pre-existing')
                    original = target.read_bytes()
                else:
                    target.mkdir()
                    (target / 'sentinel').write_bytes(b'pre-existing')
                    original = (target / 'sentinel').read_bytes()
                with self.assertRaises(contracts.ContractError):
                    publish_seal(writer, raw, (_publish_to_empty_target, lambda _: None),
                                 (Deadline(200, 0), lambda: 100))
                self.assertEqual((writer.root / 'package.partial/manifest.tmp').read_bytes(), source_manifest)
                self.assertEqual(target.read_bytes() if kind == 'file' else (target / 'sentinel').read_bytes(),
                                 original)
                if kind == 'file':
                    target.unlink()
                else:
                    (target / 'sentinel').unlink()
                    target.rmdir()
                self.assertEqual(writer.usage(), before_usage)
        result = publish_seal(writer, raw, (_publish_to_empty_target, lambda _: None), (Deadline(200, 0), lambda: 100))
        self.assertFalse(result['executionVerified'])
        receipt = external_receipt(raw, self.parent, 'b' * 64, control['policySnapshotHash'])
        writer.write('external.seal.json', contracts.encoded(receipt))
        reopened = job.LogicalWriter(writer.root, 200000, 1000, self.parent['runId'], 0, nonce, create=False)
        self.assertEqual(reopened.usage(), writer.usage())
        checked = job.verify_external_seal(writer.root / 'sealed/manifest.json', writer.root / 'external.seal.json')
        self.assertTrue(checked['bytesVerified'])
        self.assertFalse(checked['executionVerified'])

    def test_self_verified_cleanup_boolean_is_not_proof(self):
        with self.assertRaises(contracts.ContractError):checked_cleanup({'verified': True}, {}, self.root)

    def test_full_receipt_cannot_use_unbound_approval(self):
        writer=job.LogicalWriter(self.root/'final',200000,1000,self.parent['runId'],0,str(uuid.uuid4()))
        for art in self.parent['inputArtifacts']+self.parent['outputArtifacts']:
            writer.write('sealed/'+art['path'],(self.root/art['path']).read_bytes())
        writer.write('sealed/manifest.json',contracts.encoded(self.parent))
        before=writer.usage()
        with self.assertRaises(contracts.ContractError) as caught:
            finalize_receipt(writer,{'verified':True},(Deadline(200,0),lambda:100))
        self.assertEqual(caught.exception.code,'RuntimeBlocked')
        self.assertEqual(writer.usage(),before)

    def test_shared_group_refuses_before_signal(self):
        config = parse_configuration(contracts.encoded(config_fixture(self.parent['runId'])), dict(job.MAXIMA))
        with self.assertRaises(contracts.ContractError) as caught:
            stop_original(config, {'cgroupPath': '/sys/fs/cgroup/system.slice', 'unitName': 'other.service'}, Deadline(200, 0))
        self.assertEqual(caught.exception.code, 'OwnershipOrRecoveryUnknown')

    def test_claim_is_charged_in_existing_journal(self):
        run, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        owner = {'nonce': nonce, 'pid': 123}
        with self.assertRaises(RuntimeError):
            with job.claim(self.root, owner, writer_factory=lambda stream: job.LogicalWriter(
                    self.root / 'metered', 100000, 1000, run, 0, nonce,
                    service_handles={'service-control/active.claim': stream})) as writer:
                raw = contracts.encoded(owner)
                self.assertEqual(writer.paths['service-control/active.claim'], (len(raw), contracts.digest(raw)))
                actual = sum(p.stat().st_size for p in writer.root.rglob('*') if p.is_file()) + len(raw)
                self.assertEqual(writer.usage()['logicalLive_bytes'], actual)
                raise RuntimeError('keep persistent claim; no automatic reclaim')
        self.assertEqual((self.root / 'active.claim').read_bytes(), contracts.encoded(owner))

    def test_successful_sealer_preserves_original_charged_claim_in_place(self):
        # Given: the only live sealer holds the actual exclusive claim.
        run, nonce = str(uuid.uuid4()), str(uuid.uuid4())
        owner = {'runId': run, 'generation': 0, 'nonce': nonce, 'pid': 123}
        with job.claim(self.root, owner, preserve_record=True, writer_factory=lambda stream: job.LogicalWriter(
                self.root / 'preserved', 100000, 1000, run, 0, nonce,
                service_handles={'service-control/active.claim': stream})) as writer:
            identity = (self.root / 'active.claim').stat().st_ino
            original_charge = writer.paths['service-control/active.claim']
            writer.write('control/final-tail.json', contracts.encoded({'phase': 'write_closed'}))
            final = writer.close_writes()
        # When: another coordinator tries to start after this sealer exits scope.
        with self.assertRaises(job.ServiceFailure):
            with job.claim(self.root, {'nonce': 'not-an-authorized-reconcile'}):
                self.fail('retained claim was automatically reclaimed')
        # Then: exact original inode/bytes/charge remain; no move/unlink/refund.
        self.assertEqual((self.root / 'active.claim').stat().st_ino, identity)
        self.assertEqual((self.root / 'active.claim').read_bytes(), contracts.encoded(owner))
        self.assertEqual(original_charge, (len(contracts.encoded(owner)), contracts.digest(contracts.encoded(owner))))
        self.assertEqual(final['pendingReserved_bytes'], 0)

    def test_sealing_routes_and_final_write_closure_do_not_reopen_payload(self):
        # Given: actual previously written payload and a finite sealing route.
        writer = job.LogicalWriter(self.root / 'sealed-routes', 100000, 1000, str(uuid.uuid4()), 0, str(uuid.uuid4()))
        writer.write('raw', b'original')
        writer.restrict_to_sealing({'control/tail.jsonl'})
        # When / Then: even the original writer cannot append payload after S3.
        with self.assertRaises(job.ServiceFailure):
            writer.write('raw', b'changed', append=True)
        writer.write('control/tail.jsonl', contracts.encoded({'phase': 'closed'}))
        writer.close_writes()
        with self.assertRaises(job.ServiceFailure):
            writer.write('control/tail.jsonl', b'late', append=True)
        self.assertEqual((writer.root / 'raw').read_bytes(), b'original')

    def test_manifest_temp_is_not_published_until_no_replace_step(self):
        # Given: a real precommit payload, unchanged source fixture and byte freeze.
        control_art = next(a for a in self.parent['outputArtifacts'] if a['role'] == 'job_control')
        control = contracts.strict_json((self.root / control_art['path']).read_bytes())
        control.update(lifecycleState='sealing', completeness='partial', sealRef=None)
        raw = contracts.encoded(control)
        (self.root / control_art['path']).write_bytes(raw)
        control_art.update(bytes=len(raw), sha256=contracts.digest(raw))
        writer = job.LogicalWriter(self.root / 'manifest-temp', 200000, 1000, self.parent['runId'], 0, str(uuid.uuid4()))
        for art in self.parent['inputArtifacts'] + self.parent['outputArtifacts']:
            writer.write('package.partial/' + art['path'], (self.root / art['path']).read_bytes())
        # When: freezing only, before the no-replace publication capability.
        frozen = freeze_seal(writer, self.parent, writer.root / 'package.partial')
        # Then: no final manifest or success marker exists early.
        self.assertEqual((writer.root / 'package.partial/manifest.tmp').read_bytes(), frozen)
        self.assertFalse((writer.root / 'package.partial/manifest.json').exists())

    def test_96mib_multi_stream_request_cannot_exceed_cap(self):
        writer = job.LogicalWriter(self.root / 'logs', 83886080, 1000, str(uuid.uuid4()), 0, str(uuid.uuid4()))
        logs = SharedLogs(writer, 67108864)
        logs.allocate(8192)
        chunk = b'x' * 8388608
        accepted, rejected = 0, 0
        for index in range(12):
            try:
                logs.append('native', f'rank{index // 2}.{index % 2}.raw', chunk)
                accepted += 1
            except contracts.ContractError as error:
                self.assertEqual(error.code, 'LogBudgetExceeded')
                rejected += 1
        self.assertEqual((accepted, rejected), (7, 5))
        self.assertEqual(logs.charged['native'], 58720256)
        self.assertLessEqual(sum(logs.charged.values()), 67108864)
