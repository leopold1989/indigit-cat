"""Original deadlines and fail-closed completion; software evidence only."""
from __future__ import annotations

from pathlib import Path
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

from tools.cfd import contracts, job, linux_job
from tools.cfd.task20_protocol import Deadline
from tools.cfd.tests import test_job as job_tests
from tools.cfd.tests.test_job_contract import preserved_root


class OriginalDeadlineTests(unittest.TestCase):
    def test_block_preparation_consumes_original_deadline_and_history(self) -> None:
        # Given: parsing/preparation already consumed 18 seconds of a 30s block.
        events = []
        tick = 118.0
        # When: the block attaches to its original host clock.
        budget = job.BlockBudget(wall_s=30, solver_s=10, log_bytes=50, grace_s=5,
            reserve_s=6, cumulative_wall_s=143, cumulative_slots=2, record=events.append,
            clock=lambda: tick, started=100.0, deadline=130.0)
        budget.reserve_solver()
        tick = 120.0
        # Then: neither the failed slot nor preparation time can disappear.
        self.assertEqual(budget.before_stage(), 4.0)
        self.assertEqual(budget.history()['cumulativeWall_s'], 163.0)
        self.assertEqual(budget.history()['cumulativeSolverCalls'], 3)
        self.assertEqual(len(events), 1)

    def test_extended_or_nonfinite_original_deadline_refuses(self) -> None:
        # Given: a caller tries to extend the block beyond the frozen request.
        for end in (131.0, float('nan'), float('inf')):
            with self.subTest(end=end), self.assertRaises(job.ServiceFailure):
                # When / Then: construction refuses before a durable event.
                job.BlockBudget(wall_s=30, solver_s=10, log_bytes=50, grace_s=5,
                    reserve_s=6, cumulative_wall_s=0, cumulative_slots=0,
                    record=lambda _: self.fail('invalid block wrote history'),
                    clock=lambda: 118.0, started=100.0, deadline=end)

    def test_supervisor_rejects_expired_original_end_before_any_guard_or_launch(self) -> None:
        # Given: all preparation finished after the original guest end.
        with patch.object(linux_job.time, 'monotonic', return_value=200.0):
            supervisor = linux_job.OwnedSupervisor(cgroup=None, storage=None, programs={},
                case_root=Path('unused'), output_root=Path('unused'), block_wall_s=30,
                block_deadline_s=199.0, solver_wall_s=10, log_bytes=50,
                stop_seal_reserve_s=6, cancel_grace_s=5, journal=lambda _: None,
                cancelled=lambda: False, lease_valid=lambda: True,
                mesh_verdict=lambda _: False, verify_generated_case=lambda: self.fail('late stage'),
                trusted_environment={})
            # When: the production stage entry is invoked.
            with self.assertRaises(contracts.ContractError) as caught:
                supervisor.run_stage('blockMesh')
        # Then: no resource observation or program can reopen a window.
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertEqual(supervisor.deadline, 199.0)

    def test_snapshot_expiry_preserves_sources_without_creating_case(self) -> None:
        # Given: source and destination are real local directories.
        root = preserved_root('snapshot-original-end')
        source = root / 'source'
        source.mkdir()
        (source / 'raw').write_bytes(b'original')
        target = root / 'native'
        target.mkdir()
        storage = SimpleNamespace(root=target, verify=lambda: {})
        # When: snapshot begins after the granted absolute end.
        with patch.object(linux_job.time, 'monotonic', return_value=200.0):
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job.snapshot_inputs({}, {}, source, storage_guard=storage,
                                          quiet=True, deadline_s=199.0)
        # Then: no write precedes the original time check.
        self.assertEqual(caught.exception.code, 'BlockBudgetExceeded')
        self.assertFalse((target / 'case').exists())
        self.assertEqual((source / 'raw').read_bytes(), b'original')


class NativeBoundaryTests(unittest.TestCase):
    def test_zero_solver_cap_refuses_before_inspection_or_native_writes(self) -> None:
        # Given: a cap-zero job reaches the private native execution boundary.
        value = {'budget': dict(job.MAXIMA, solverCalls=0)}
        with patch.object(linux_job, 'inspect_configured', side_effect=AssertionError('cap-zero inspected')):
            # When / Then: neither supplied authority nor readiness can create a slot.
            with self.assertRaises(contracts.ContractError) as caught:
                linux_job.execute_configured(value, {}, Path.cwd())
        self.assertEqual(caught.exception.code, 'RuntimeBlocked')

    def test_missing_original_cgroup_cannot_prove_unknown_descendants_empty(self) -> None:
        # Given: the old supervisor birth is gone, but every descendant is unknown.
        root = preserved_root('missing-original-group')
        boot = root / 'boot'
        boot.write_text('same-boot', encoding='utf-8')
        run = str(uuid.uuid4())
        nonce = uuid.UUID(run).hex
        owner = {'event': 'owner', 'jobId': str(uuid.uuid4()), 'runId': run, 'generation': 0,
            'nonce': str(uuid.uuid4()), 'uid': 61234, 'sessionId': 1, 'pid': 123, 'startTicks': 456,
            'pgid': 1, 'bootId': 'same-boot', 'cgroupPath': '/sys/fs/cgroup/cfdr2' + nonce
            + '.slice/cfdjob' + nonce + '.service/supervisor', 'cgroupInode': 789,
            'unitName': 'cfdjob' + nonce + '.service', 'unitInvocationId': 'same-invocation',
            'storage': {}, 'confinement': {}}
        def local_path(value: str) -> Path:
            if str(value) == '/proc/sys/kernel/random/boot_id':
                return boot
            return root / str(value).lstrip('/')
        with patch.object(linux_job, 'Path', side_effect=local_path), patch.object(
                linux_job, 'process_identity', side_effect=FileNotFoundError('original birth gone')):
            # When: only an inactive manager and absent group can be observed.
            result = linux_job.inspect_native_cleanup(owner, {'nonce': owner['nonce']}, owner,
                query=lambda _: b'InvocationID=same-invocation\nActiveState=inactive\nLoadState=loaded\nControlGroup=\n',
                deadline=Deadline(time.monotonic() + 5, 0))
        # Then: no release or complete result follows from absence alone.
        self.assertFalse(result['controlledEmpty'])
        self.assertFalse(result['groupEmpty'])
        self.assertEqual(result['signalsSent'], 0)


class SealInventoryTests(unittest.TestCase):
    def test_external_receipt_refuses_unlisted_retained_payload(self) -> None:
        # Given: a byte-valid partial manifest plus one unlisted original field.
        fixture = job_tests.SealBytesTests()
        fixture.setUp()
        (fixture.root / 'unlisted-field.raw').write_bytes(b'must not silently disappear')
        # When / Then: checking the receipt must refuse incomplete inventory.
        with self.assertRaises((contracts.ContractError, job.ServiceFailure)):
            job.verify_external_seal(fixture.path, fixture.receipt)
        self.assertEqual((fixture.root / 'unlisted-field.raw').read_bytes(), b'must not silently disappear')
