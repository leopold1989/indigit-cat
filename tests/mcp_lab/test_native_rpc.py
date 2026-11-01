import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import win32api
import win32job

from support import workspace
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.live_launch import environment
from tools.mcp_lab.native_rpc import NativeRpc

ECHO = 'import sys,json\nfor line in sys.stdin:\n v=json.loads(line);print(json.dumps({"id":v["id"],"result":{"ok":True}}),flush=True)'


class NativeRpcTests(unittest.TestCase):
    def test_exiting_owned_children_cannot_crash_process_observation(self):
        root = workspace(self)
        script = '''
import json, os, site, sys, time
from pathlib import Path
site.addsitedir(sys.argv[2])
import win32con, win32event, win32job
from tools.mcp_lab.native_process import observe
from tools.mcp_lab.native_rpc import NativeRpc
root = Path(sys.argv[1])
with (root / 'observer-ledger.ndjson').open('w', encoding='utf8', buffering=1) as ledger:
    for index in range(128):
        rpc = NativeRpc([sys.executable, '-I', '-c', 'pass'], root / str(index),
                        dict(os.environ), lambda: None, wall_s=12)
        with rpc:
            ledger.write(json.dumps({'created': rpc.receipt}) + '\\n')
            deadline = time.monotonic() + 2
            while win32job.QueryInformationJobObject(rpc.job, win32job.JobObjectBasicAccountingInformation)['ActiveProcesses']:
                observe(rpc.job, rpc.identities)
                assert time.monotonic() < deadline, 'owned short-lived child did not exit'
        assert rpc.receipt['cleanupConfirmed'], rpc.receipt
        ledger.write(json.dumps({'cleanup': rpc.receipt}) + '\\n')
print(json.dumps({'sessions': 128, 'cleanupConfirmed': True}))
'''
        argv = [sys.executable, '-s', '-X', 'faulthandler', '-c', script,
                str(root), str(Path(win32api.__file__).resolve().parents[1])]
        with (root / 'observer.stdout').open('wb') as stdout, (root / 'observer.stderr').open('wb') as stderr:
            result = subprocess.run(argv, env=dict(os.environ, PYTHONNOUSERSITE='1'),
                                    stdout=stdout, stderr=stderr, timeout=90, check=False)
        (root / 'observer.result.json').write_text(json.dumps({'argv': argv, 'exitCode': result.returncode}), encoding='utf8')
        self.assertEqual(result.returncode, 0, (root / 'observer.stderr').read_text(encoding='utf8'))
        self.assertEqual(json.loads((root / 'observer.stdout').read_bytes()), {'sessions': 128, 'cleanupConfirmed': True})

    def rpc(self, script=ECHO, wall_s=12):
        return NativeRpc([sys.executable, '-I', '-c', script], workspace(self) / 'rpc',
                         environment(), lambda: None, wall_s=wall_s)

    def closed(self, rpc, *, unknown=False):
        receipt = json.loads((rpc.directory / 'app-server.process.json').read_bytes())
        self.assertTrue(receipt['rootExitConfirmed'])
        self.assertTrue(receipt['writersJoined'])
        self.assertEqual(receipt['activeAfterCleanup'], 0)
        self.assertEqual(receipt['registeredHandleCount'], receipt['registeredHandlesClosed'])
        self.assertTrue(all(item['exitConfirmed'] for item in receipt['controlledIdentities']))
        self.assertEqual(receipt['cleanupInformationUnknown'], unknown)
        with self.assertRaises(win32api.error) as gone:
            win32job.OpenJobObject(4, False, receipt['jobObjectName'])
        self.assertEqual(gone.exception.winerror, 2)
        return receipt

    def test_real_stdio_request_and_eof_close_without_model_turn(self):
        rpc = self.rpc()
        with rpc:
            self.assertEqual(rpc.request('initialize', {}), {'ok': True})
            with self.assertRaises(LabError):
                rpc.send({'id': 2, 'method': 'turn/start', 'params': {}})
        receipt = self.closed(rpc)
        self.assertTrue(receipt['complete'])

    def test_information_query_fault_still_closes_job_handles_and_writers_but_stays_unknown(self):
        rpc = self.rpc()
        original = win32job.QueryInformationJobObject
        scope = {'armed': False}
        def query(handle, information):
            if scope['armed'] and information == win32job.JobObjectBasicAccountingInformation:
                scope['armed'] = False
                raise win32api.error(5, 'QueryInformationJobObject', 'injected information failure')
            return original(handle, information)
        with patch('win32job.QueryInformationJobObject', side_effect=query):
            with self.assertRaises(LabError) as failure:
                with rpc:
                    rpc.request('initialize', {})
                    scope['armed'] = True
        self.assertEqual(failure.exception.code, 'process_exit_unconfirmed')
        receipt = self.closed(rpc, unknown=True)
        self.assertFalse(receipt['complete'])
        self.assertTrue(any(fault['winerror'] == 5 for fault in receipt['cleanupFaults']))

    def test_native_deadline_preserves_primary_error_after_actual_process_tree_termination(self):
        rpc = self.rpc('import time;time.sleep(60)', wall_s=6)
        with self.assertRaises(LabError) as failure:
            with rpc:
                rpc.request('initialize', {})
        self.assertEqual(failure.exception.code, 'deadline_exceeded')
        receipt = self.closed(rpc)
        self.assertFalse(receipt['complete'])
        self.assertTrue(receipt['cleanupConfirmed'])
        self.assertEqual(receipt['primaryErrorCode'], 'deadline_exceeded')

    def test_wrong_response_id_is_denied_with_real_child_cleanup(self):
        rpc = self.rpc('import sys,json\nfor line in sys.stdin:print(json.dumps({"id":99,"result":{}}),flush=True)')
        with self.assertRaises(LabError) as failure:
            with rpc:
                rpc.request('initialize', {})
        self.assertEqual(failure.exception.code, 'host_incompatible')
        self.closed(rpc)

    def test_evidence_failure_preserves_primary_error_after_real_job_and_pipe_cleanup(self):
        from tools.mcp_lab.files import seal
        rpc = self.rpc()
        def record(path, raw):
            if path.name == 'rpc.json':
                raise LabError('recording_failed', 'injected evidence failure')
            return seal(path, raw)
        with patch('tools.mcp_lab.native_rpc_cleanup.seal', side_effect=record):
            with self.assertRaises(LabError) as failure:
                with rpc:
                    rpc.request('initialize', {})
                    raise LabError('cancelled', 'primary cancellation')
        self.assertEqual(failure.exception.code, 'cancelled')
        receipt = self.closed(rpc, unknown=True)
        self.assertFalse(receipt['complete'])
        self.assertEqual(receipt['primaryErrorCode'], 'cancelled')
        self.assertFalse((rpc.directory / 'rpc.json').exists())
        self.assertTrue(any(fault['phase'] == 'seal-rpc-original' for fault in receipt['cleanupFaults']))

    def test_nonzero_native_exit_cannot_complete_successful_rpc(self):
        rpc = self.rpc(ECHO + '\nsys.exit(7)')
        with self.assertRaises(LabError) as failure:
            with rpc:
                self.assertEqual(rpc.request('initialize', {}), {'ok': True})
        self.assertEqual(failure.exception.code, 'host_incompatible')
        receipt = self.closed(rpc)
        self.assertTrue(receipt['cleanupConfirmed'])
        self.assertEqual(receipt['nativeExitCode'], 7)
        self.assertFalse(receipt['complete'])
