"""Real original AF_PIPE client with a worker-free sealer cancel endpoint."""
import json
import subprocess
import sys
import threading
import time
import unittest
import uuid

from tools.cfd import contracts, job
from tools.cfd.task20_accounting import SharedLogs
from tools.cfd.task20_cancel import CancelEndpoint
from tools.cfd.task20_protocol import Deadline, Owner
from tools.cfd.tests.test_job_contract import preserved_root


class CancelEndpointTests(unittest.TestCase):
    def test_original_client_cancels_after_sealing_without_new_server_thread(self):
        # Given: original server and client are created before the S3 boundary.
        root = preserved_root('cancel-sealer')
        owner = Owner(str(uuid.uuid4()), str(uuid.uuid4()), 0, str(uuid.uuid4()))
        writer = job.LogicalWriter(root / 'run', 500000, 1000, owner.run_id, 0, owner.nonce)
        logs = SharedLogs(writer, 64000)
        logs.allocate(60000)
        cancelled = []
        endpoint = CancelEndpoint(owner, Deadline(time.monotonic() + 12, 0), logs,
                                  lambda: cancelled.append(time.monotonic()))
        script = ('import sys,json;from multiprocessing.connection import Client;'
            'sys.stdin.buffer.read(1);o=json.loads(sys.argv[2]);'
            'c=Client(sys.argv[1],family="AF_PIPE",authkey=o["nonce"].encode());'
            'c.send_bytes((json.dumps(dict(action="cancel",**o))+"\\n").encode());'
            'print(c.recv_bytes().decode(),flush=True);c.close()')
        argv = [sys.executable, '-I', '-S', '-B', '-c', script, endpoint.path, json.dumps(owner.frame())]
        client = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        original_handle = endpoint.handle
        original_threads = {t.ident for t in threading.enumerate()}
        writer.restrict_to_sealing({endpoint.log_path})
        try:
            # When: real stdlib Client authenticates and sends original cancel.
            client.stdin.write(b'x'); client.stdin.flush()
            end = time.monotonic() + 10
            while client.poll() is None and time.monotonic() < end:
                endpoint.poll()
                time.sleep(.001)
            out, err = client.communicate(timeout=2)
            # Then: the same endpoint records cancel; no replacement worker.
            self.assertEqual(client.returncode, 0, err)
            reply = contracts.strict_json(out)
            self.assertTrue(reply['accepted'])
            self.assertEqual(len(cancelled), 1)
            self.assertEqual(endpoint.handle, original_handle)
            self.assertEqual({t.ident for t in threading.enumerate()}, original_threads)
            self.assertGreater(logs.charged['manager'], 0)
            (root / 'result.json').write_bytes(contracts.encoded({'argv': argv, 'reply': reply,
                'sameHandle': True, 'newServerThreads': 0, 'cancelCount': len(cancelled), 'actualRuntimeProof': False}))
        finally:
            endpoint.close()
            if client.poll() is None:
                client.kill()
            client.wait(timeout=2)
            for stream in (client.stdin, client.stdout, client.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
