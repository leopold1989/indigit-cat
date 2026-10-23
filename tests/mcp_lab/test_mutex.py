import threading
import unittest
from unittest.mock import patch

import win32con
import win32event

from mutex_support import finish_guard, thread_probe
from support import workspace
from tools.mcp_lab.candidate import Candidate
from tools.mcp_lab.contracts import canonical, parse
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.examples_build import campaign
from tools.mcp_lab.service import Backend
from tools.mcp_lab.store import Store
from tools.mcp_lab.store_types import uid
from tools.mcp_lab.windows_security import ServiceMutex
from dependencies import VEHICLE_CLI, requires


def save(root, name, facts):
    (root / (name + '.json')).write_bytes(canonical(facts))


class MutexTests(unittest.TestCase):
    def test_same_thread_distinct_objects_refuse_without_releasing_owner(self):
        root = workspace(self)
        code = None
        with ServiceMutex(root) as first:
            original = first.handle
            accepted = False
            try:
                with ServiceMutex(root):
                    accepted = True
            except LabError as error:
                code = error.code
            facts = {'nestedAccepted': accepted, 'code': code, 'ownerHandlePreserved': first.handle is original,
                     'peerWhileOwned': thread_probe(root)}
        facts['peerAfterRelease'] = thread_probe(root)
        save(root, 'same-thread', facts)
        self.assertFalse(accepted)
        self.assertEqual(code, 'backend_campaign_mismatch')
        self.assertTrue(facts['ownerHandlePreserved'])
        self.assertEqual(facts['peerWhileOwned']['result'], 'backend_campaign_mismatch')
        self.assertEqual(facts['peerAfterRelease']['result'], 'acquired')

    def test_same_object_repeat_enter_preserves_original_handle(self):
        root = workspace(self)
        guard = ServiceMutex(root)
        guard.__enter__()
        original = guard.handle
        accepted, code = False, None
        try:
            try:
                guard.__enter__()
                accepted = True
            except LabError as error:
                code = error.code
            facts = {'nestedAccepted': accepted, 'code': code, 'ownerHandlePreserved': guard.handle is original,
                     'peerWhileOwned': thread_probe(root)}
        finally:
            finish_guard(guard, original, nested=accepted)
        facts['peerAfterRelease'] = thread_probe(root)
        save(root, 'same-object', facts)
        self.assertFalse(accepted)
        self.assertEqual(code, 'backend_campaign_mismatch')
        self.assertTrue(facts['ownerHandlePreserved'])
        self.assertEqual(facts['peerAfterRelease']['result'], 'acquired')

    def test_same_object_other_thread_failure_preserves_owner_handle(self):
        root = workspace(self)
        guard = ServiceMutex(root)
        guard.__enter__()
        original = guard.handle
        try:
            facts = {'peerSameObject': thread_probe(root, guard), 'ownerHandlePreserved': guard.handle is original,
                     'peerDistinctObject': thread_probe(root)}
        finally:
            finish_guard(guard, original)
        facts['peerAfterRelease'] = thread_probe(root)
        save(root, 'same-object-peer', facts)
        self.assertTrue(facts['ownerHandlePreserved'])
        self.assertEqual(facts['peerSameObject']['result'], 'backend_campaign_mismatch')
        self.assertEqual(facts['peerDistinctObject']['result'], 'backend_campaign_mismatch')
        self.assertEqual(facts['peerAfterRelease']['result'], 'acquired')

    def test_distinct_thread_native_contention_then_reacquire(self):
        root = workspace(self)
        with ServiceMutex(root):
            held = thread_probe(root)
        released = thread_probe(root)
        save(root, 'thread-contention', {'held': held, 'released': released})
        self.assertEqual(held['result'], 'backend_campaign_mismatch')
        self.assertEqual(released['result'], 'acquired')

    def test_actual_abandoned_thread_owner_is_recoverable(self):
        root = workspace(self)
        abandoned = ServiceMutex(root)
        owners = []

        def abandon():
            abandoned.__enter__()
            owners.append(threading.get_native_id())

        owner = threading.Thread(target=abandon)
        owner.start()
        owner.join(5)
        self.assertFalse(owner.is_alive())
        observed = []
        actual_wait = win32event.WaitForSingleObject

        def wait(handle, milliseconds):
            status = actual_wait(handle, milliseconds)
            observed.append(status)
            return status

        try:
            with patch('tools.mcp_lab.windows_security.win32event.WaitForSingleObject', wait):
                with ServiceMutex(root):
                    self.assertTrue(owners)
        finally:
            abandoned.handle.Close()
            abandoned.handle = None
        released = thread_probe(root)
        save(root, 'abandoned-cleanup', {'ownerThreadIds': owners, 'waitStatuses': observed,
                                       'reacquire': released, 'ownerThreadJoined': True})
        self.assertIn(win32con.WAIT_ABANDONED, observed)
        self.assertEqual(released['result'], 'acquired')

    @requires(VEHICLE_CLI)
    def test_same_thread_two_campaign_backends_refuse_second_worker(self):
        root = workspace(self)
        candidate = Candidate.capture()
        stores = []
        ids = []
        for label in ('first', 'second'):
            folder = root / label
            folder.mkdir()
            store = Store(folder / 'state.sqlite')
            store.migrate()
            config = campaign()
            config.update(campaignId=uid(), candidateId=candidate.digest)
            store.create_campaign(parse(canonical(config), 'campaign-1'))
            stores.append(store)
            ids.append(config['campaignId'])
        second = Backend(stores[1], ids[1], candidate)
        accepted, code = False, None
        with Backend(stores[0], ids[0], candidate) as first:
            try:
                with second:
                    accepted = True
                    during = {'firstWorkerAlive': first.thread.is_alive(), 'secondWorkerAlive': second.thread.is_alive()}
            except LabError as error:
                code = error.code
                during = {'firstWorkerAlive': first.thread.is_alive(), 'secondWorkerAlive': second.thread is not None}
            during['firstLeaseOwners'] = self.db_facts(stores[0])['ownedLeases']
            during['secondLeaseOwners'] = self.db_facts(stores[1])['ownedLeases']
        before_reacquire = [self.db_facts(store) for store in stores]
        with Backend(stores[1], ids[1], candidate):
            after_first_release = True
        facts = {'secondAccepted': accepted, 'code': code, 'during': during,
                 'beforeReacquire': before_reacquire,
                 'secondAfterFirstRelease': after_first_release,
                 'databases': [self.db_facts(store) for store in stores]}
        save(root, 'backend-cleanup', facts)
        self.assertFalse(accepted)
        self.assertEqual(code, 'backend_campaign_mismatch')
        self.assertEqual(during, {'firstWorkerAlive': True, 'secondWorkerAlive': False, 'firstLeaseOwners': 1, 'secondLeaseOwners': 0})
        for data in [*before_reacquire, *facts['databases']]:
            self.assertEqual(data, {'integrity': 'ok', 'ownedLeases': 0, 'attempts': 0, 'modelCalls': 0})

    def db_facts(self, store):
        with store.connect() as db:
            return {'integrity': db.execute('PRAGMA integrity_check').fetchone()[0],
                    'ownedLeases': db.execute('SELECT count(*) FROM leases WHERE ownerId IS NOT NULL').fetchone()[0],
                    'attempts': db.execute('SELECT count(*) FROM attempts').fetchone()[0],
                    'modelCalls': db.execute('SELECT count(*) FROM model_calls').fetchone()[0]}
