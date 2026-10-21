import json
import os
import socket
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from cli_support import Commands
from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_process import run_managed
from tools.mcp_lab.service_identity import active_service
from tools.mcp_lab.store import Store


def create(commands):
    created = commands.run('campaign', 'create', '--from', str(ROOT / 'tools/mcp_lab/examples/fixture-campaign.json'),
        '--name', 'G004-B fixture engineering QA, unvalidated', '--json')
    config = created['campaignFile']
    (commands.root / ('campaign-' + created['campaignId'] + '.json')).write_bytes(canonical(created))
    return config, Store(Path(config).parent / 'state.sqlite')


def batch_argv(config: str, key: str, n: int = 20):
    return ['run-batch', '--campaign', config, '--backend', 'fixture', '--max-cases', str(n),
        '--max-batches', '1', '--trigger', 'manual', '--idempotency-key', key, '--json']


def counts(store):
    with store.connect() as db:
        return {table: db.execute('SELECT count(*) FROM ' + table).fetchone()[0]
            for table in ('jobs', 'attempts', 'model_calls', 'assessments', 'budget_ledger')}


@contextmanager
def persistent_service(commands, config: str):
    store = Store(Path(config).parent / 'state.sqlite')
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    folder = commands.root / ('service-' + str(port))
    folder.mkdir()
    argv = [sys.executable, '-m', 'tools.mcp_lab', 'serve', '--campaign', config,
        '--host', '127.0.0.1', '--port', str(port), '--json']
    emergency = threading.Event()
    errors = []
    def tick():
        if emergency.is_set():
            raise LabError('cancelled', 'QA emergency cleanup after failure; no graceful-stop claim')
    def worker():
        try:
            with patch.dict(os.environ, {'PYTHONPATH': str(ROOT)}):
                run_managed(argv, folder, 'service', lambda _: None, tick, wall_s=600)
        except LabError as error:
            errors.append(error.code)
    thread = threading.Thread(target=worker, name='g004-b-service-qa')
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=.1):
                    break
            except (ConnectionRefusedError, TimeoutError):
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise AssertionError('service startup failed: ' + str(errors))
                emergency.wait(.03)
        yield active_service(store)
    finally:
        if thread.is_alive():
            try:
                commands.run('stop', '--campaign', config, '--scope', 'service', '--wait-s', '10', '--json')
            finally:
                emergency.set()
                thread.join(12)
        receipt_path = folder / 'service.process.json'
        receipt = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else None
        (folder / 'cleanup.json').write_bytes(canonical({'port': port, 'threadJoined': not thread.is_alive(),
            'errors': errors, 'receipt': receipt, 'gracefulExit': receipt is not None and receipt['nativeExitCode'] == 0}))
        if thread.is_alive() or not receipt or receipt['activeAfterCleanup'] != 0:
            raise AssertionError('service tree cleanup unconfirmed')
