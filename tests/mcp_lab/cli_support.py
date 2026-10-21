import json
import os
import socket
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from tools.mcp_lab.candidate import ROOT
from tools.mcp_lab.contracts import canonical
from tools.mcp_lab.errors import LabError
from tools.mcp_lab.native_process import run_managed


class Commands:
    def __init__(self, root: Path):
        self.root = root
        self.sequence = 0

    def run(self, *arguments: str, expected: int = 0):
        self.sequence += 1
        folder = self.root / f'cli-{self.sequence:02d}-{arguments[0]}'
        folder.mkdir()
        argv = [sys.executable, '-m', 'tools.mcp_lab', *arguments]
        with patch.dict(os.environ, {'PYTHONPATH': str(ROOT)}):
            receipt = run_managed(argv, folder, 'cli', lambda _: None, lambda: None, wall_s=120)
        (folder / 'command.json').write_bytes(canonical({'argv': argv, 'cwd': str(folder),
            'exitCode': receipt['nativeExitCode'], 'expectedExitCode': expected,
            'stdout': 'cli.stdout', 'stderr': 'cli.stderr'}))
        if receipt['nativeExitCode'] != expected:
            raise AssertionError(f'{arguments}: exit={receipt["nativeExitCode"]}; {folder.joinpath("cli.stderr").read_text()}')
        output = folder / ('cli.stdout' if expected == 0 else 'cli.stderr')
        raw = output.read_bytes()
        return json.loads(raw) if raw.startswith(b'{') else {'stderr': raw.decode('utf-8')}


@contextmanager
def cli_server(commands: Commands, campaign: str, credential: str):
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    folder = commands.root / 'serve-process'
    folder.mkdir()
    argv = [sys.executable, '-m', 'tools.mcp_lab', 'serve', '--campaign', campaign,
            '--host', '127.0.0.1', '--port', str(port), '--token-file', credential]
    stop = threading.Event()
    failures = []

    def tick():
        if stop.is_set():
            raise LabError('cancelled', 'QA ends foreground service by terminating its controlled Job; no graceful-stop claim')

    def work():
        try:
            run_managed(argv, folder, 'serve', lambda _: None, tick, wall_s=120)
        except LabError as error:
            if error.code != 'cancelled':
                failures.append(str(error))

    with patch.dict(os.environ, {'PYTHONPATH': str(ROOT)}):
        thread = threading.Thread(target=work)
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while True:
                if failures or not thread.is_alive():
                    raise AssertionError(f'foreground server exited: {failures}')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.1):
                        break
                except (ConnectionRefusedError, TimeoutError):
                    if time.monotonic() >= deadline:
                        raise
                    stop.wait(.05)
            yield f'http://127.0.0.1:{port}/mcp'
        finally:
            stop.set()
            thread.join(12)
            receipt = json.loads((folder / 'serve.process.json').read_bytes()) if not thread.is_alive() else None
            (folder / 'cleanup.json').write_bytes(canonical({'port': port, 'threadJoined': not thread.is_alive(),
                'failures': failures, 'receipt': receipt, 'shutdownMode': 'controlled Job termination; G004 graceful stop not_run'}))
            if thread.is_alive() or failures or receipt['activeAfterCleanup'] != 0 or not receipt['rootExitConfirmed']:
                raise AssertionError('CLI foreground service cleanup not confirmed')
            with socket.socket() as probe:
                if probe.connect_ex(('127.0.0.1', port)) == 0:
                    raise AssertionError('owned TCP port remains open after Job cleanup')
