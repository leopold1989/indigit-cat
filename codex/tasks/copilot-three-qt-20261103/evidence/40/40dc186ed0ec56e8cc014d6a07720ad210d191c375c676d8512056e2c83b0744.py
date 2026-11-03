"""Real loopback HTTP/native/store tests; fixed Python, no native substitutes.

Run: Python312/python.exe -X utf8 -B -m unittest tests.workbench_service.test_http_api -v
Set WB_HTTP_EVIDENCE and VEHICLE_WORKER_BINARY to retain full direct evidence.
"""
# noqa: SIZE_OK — direct scenario helpers and tests are one assigned file.
from __future__ import annotations

from contextlib import closing
import copy
import base64
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, UTC
import unittest
from uuid import uuid4

from tools.workbench_service.__main__ import configure_runtime

configure_runtime(Path(os.environ['WORKBENCH_RUNTIME_SITE']))

import win32api
import win32con
import win32process

from tools.workbench_service.contracts import Record, digest, encoded, parse
from tools.mcp_lab.process_identity import process_identity
from tests.workbench_service.test_contracts import RUN

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path('C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe')


def make_registry(directory: Path, *, duration: float = .03, wall: int = 30, queue: int = 2) -> tuple[Path, Record]:
    """A visibly assumed local config, bound to actual native executable bytes."""
    binary = Path(os.environ.get('VEHICLE_WORKER_BINARY', ROOT / '.omo/build/task-9-qa/vehicle_workbench_worker.exe')).resolve()
    run = copy.deepcopy(RUN)
    prepare = {'model': 'legacy', 'units': 'SI', 'parameters': {'durationS': duration,
        'stepS': .001, 'powertrain': 'electric', 'throttle': .3, 'massKg': 1500,
        'roadGrade': 0}}
    run['identity'].update(configId='assumed-task11-electric', configSha256=digest(encoded(prepare)),
        binarySha256=digest(binary.read_bytes()))
    run['timing']['durationS']['value'] = duration
    run['resources'].update(solverWallS=wall, queueLimit=queue)
    path = directory / 'registry.json'
    runtime = Path('D:/数字汽车/tools/qt/Tools/mingw1310_64/bin')
    dlls = [{'path': str(runtime / name), 'sha256': digest((runtime / name).read_bytes())}
        for name in ('libstdc++-6.dll', 'libgcc_s_seh-1.dll', 'libwinpthread-1.dll')]
    path.write_bytes(encoded({'binary': str(binary), 'binarySha256': digest(binary.read_bytes()),
        'runtimeDlls': dlls, 'entries': [{'run': run, 'prepare': prepare}]}))
    return path, run


class Process:
    def __init__(self, directory: Path, registry: Path, store: Path, *, launcher: str = 'tools.workbench_service'):
        self.directory, self.store = directory, store
        self.stderr = (directory / 'service.stderr.txt').open('wb')
        self.stdout = (directory / 'service.stdout.txt').open('wb')
        self.argv = [str(PYTHON), '-X', 'utf8', '-B', '-m', launcher,
            '--registry', str(registry), '--store', str(store)]
        self.child = subprocess.Popen(self.argv, cwd=ROOT, env=dict(os.environ, PYTHONNOUSERSITE='1'),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.stderr)
        ready: list[bytes] = []
        def read() -> None:
            ready.append(self.child.stdout.readline())
        thread = threading.Thread(target=read)
        thread.start()
        thread.join(10)
        if thread.is_alive() or not ready or not ready[0]:
            self.child.kill()
            self.child.wait(5)
            self.stderr.close()
            self.stdout.close()
            raise AssertionError('Service readiness failed: ' + (directory / 'service.stderr.txt').read_text(encoding='utf-8'))
        self.stdout.write(ready[0])
        self.stdout.flush()
        self.ready = json.loads(ready[0])
        self.credentials = json.loads(Path(self.ready['sessionFile']).read_bytes())
        self.port = int(self.credentials['url'].rsplit(':', 1)[1])
        self.identity = process_identity(self.child.pid, int(self.child._handle))
        (directory / 'service-command.json').write_bytes(encoded({'argv': self.argv, 'cwd': str(ROOT), **self.identity}))

    def close(self) -> Record:
        if self.child.poll() is None:
            self.child.stdin.write(b'shutdown\n')
            self.child.stdin.flush()
        out, _ = self.child.communicate(timeout=12)
        self.stdout.write(out)
        self.stdout.close()
        self.stderr.close()
        with socket.socket() as probe:
            port_closed = probe.connect_ex(('127.0.0.1', self.port)) != 0
        receipt = {**self.identity, 'exitCode': self.child.returncode, 'rootExitConfirmed': self.child.returncode is not None,
            'port': self.port, 'portClosed': port_closed,
            'tokenRemoved': not Path(self.ready['sessionFile']).exists()}
        # Real Windows rename exercises the DB cleanup path after service exit.
        db = self.store / 'workbench-records-v1.sqlite3'
        if db.exists():
            renamed = db.with_suffix('.cleanup-probe')
            db.rename(renamed)
            renamed.rename(db)
            receipt['databaseRenameAfterExit'] = True
        (self.directory / 'cleanup.json').write_bytes(encoded(receipt))
        return receipt


class ExportRouteTests(unittest.TestCase):
    """Real HTTP routing/body/auth gates and actor methods; no socket/native launch."""
    def test_export_routes_when_body_and_method_are_rejected_before_native(self) -> None:
        from tests.workbench_service.recording_v2.fixtures import actor_fixture
        from tests.workbench_service.recording_v2.test_bridge import BridgeTests
        from tools.workbench_service.http_api import Rejected
        from tools.workbench_service.contracts import ContractError
        directory = Path(os.environ['RECORDING_EVIDENCE_DIR']) / 'http-route-gates'
        directory.mkdir()
        app, capture = actor_fixture(directory)
        route = '/api/v1/runs/' + capture.run + '/exports'
        with self.assertRaises(Rejected) as method:
            BridgeTests.route(self, app, 'PUT', route)
        self.assertEqual(method.exception.status, 405)
        with self.assertRaises(Rejected) as body:
            BridgeTests.route(self, app, 'POST', route, b'x' * 1048577)
        self.assertEqual(body.exception.status, 413)
        context = BridgeTests.route(self, app, 'GET', route)
        request = BridgeTests.intent(self, context)
        with self.assertRaises(ContractError):
            BridgeTests.route(self, app, 'POST', route, encoded(dict(request, complete=True)))
        self.assertEqual(app.worker.calls, [])
        (directory / 'http-route-observations.json').write_bytes(encoded({'method':405,'body':413,
            'callerAuthorityRefused':True,'nativeCalls':0,'scope':'in-process real Handler/actor; no listening socket'}))


class HttpTests(unittest.TestCase):
    def test_happy_export_when_real_native_ready_prefix_and_bytes_are_downloaded(self) -> None:
        """Parent native lease only: real HTTP, worker, durable stores and CSV bytes."""
        import base64
        job = self.submit('native-csv-export')
        self.wait(job['runId'], {'ready'})
        route = '/api/v1/runs/' + job['runId'] + '/exports'
        context = self.request('GET', route)
        value = {key:context[key] for key in ('runId','generation','expectedAcceptedStep','expectedCommandSequence','expectedJournalSha256')}
        value.update(apiVersion='workbench-export-v1',kind='nativeExport',sideId='A',idempotencyKey='download-native-csv')
        receipt = self.request('POST', route, value)
        self.check(receipt['completeness'], 'partial', 'Ready is an explicit native prefix')
        self.check(self.request('POST', route, value), receipt, 'HTTP export retry has one immutable outcome')
        for reference in receipt['artifacts']:
            parts, offset = [], 0
            while True:
                page = self.request('GET', '/api/v1/runs/' + job['runId'] + '/artifacts/' + reference['artifactId'] + '?offset=' + str(offset) + '&limit=65536')
                self.check(page['exportId'], receipt['exportId'], 'immutable native export page identity')
                raw = base64.b64decode(page['data'], validate=True)
                parts.append(raw)
                offset += len(raw)
                if page['nextOffset'] is None:
                    break
                self.check(page['nextOffset'], offset, 'bounded native byte page progress')
            raw = b''.join(parts)
            self.check(digest(raw), reference['sha256'], 'real native CSV/manifest/provenance download hash')
            (self.directory / (reference['artifactId'] + '.download')).write_bytes(raw)

    def setUp(self) -> None:
        case = 'failure' if 'failure' in self._testMethodName else 'happy'
        base = Path(os.environ.get('WB_HTTP_EVIDENCE', ROOT / '.omo/evidence/task-11-http'))
        self.directory = base / case / (self._testMethodName + '-' + uuid4().hex[:8])
        self.directory.mkdir(parents=True)
        self.registry, self.run = make_registry(self.directory)
        self.processes: list[Process] = []
        self.assertions: list[Record] = []
        self.http_counter = 0
        self.service = self.start()

    def start(self, store: Path | None = None) -> Process:
        directory = self.directory / ('process-' + str(len(self.processes)))
        directory.mkdir()
        process = Process(directory, self.registry, store or self.directory / 'store')
        self.processes.append(process)
        return process

    def tearDown(self) -> None:
        for process in self.processes:
            if not process.stdout.closed:
                receipt = process.close()
                self.check(receipt['exitCode'], 0, 'service exit')
                self.check(receipt['portClosed'], True, 'owned port closed')
                self.check(receipt['tokenRemoved'], True, 'session revoked')
        for store in {process.store for process in self.processes}:
            with closing(sqlite3.connect(store / 'workbench-records-v1.sqlite3')) as db:
                count = db.execute("SELECT count(*) FROM application_jobs WHERE state NOT IN ('completed','cancelled','failed','unknown')").fetchone()[0]
                self.check(count, 0, 'shutdown leaves no nonterminal jobs')
        (self.directory / 'assertions.json').write_bytes(encoded(self.assertions))

    def check(self, actual, expected, scenario: str) -> None:
        self.assertions.append({'scenario': scenario,
            'actual': {'sha256': digest(actual), 'bytes': len(actual)} if isinstance(actual, bytes) else actual,
            'expected': {'sha256': digest(expected), 'bytes': len(expected)} if isinstance(expected, bytes) else expected,
            'passed': actual == expected})
        self.assertEqual(actual, expected, scenario)

    def request(self, method: str, path: str, payload: Record | bytes | None = None,
                *, headers: Record | None = None, expected: int = 200) -> Record:
        raw = payload if isinstance(payload, bytes) else encoded(payload) if payload is not None else None
        outgoing = {'Authorization': 'Bearer ' + self.service.credentials['token'],
            'Origin': self.service.credentials['url'], 'Content-Type': 'application/json', **(headers or {})}
        outgoing = {key: value for key, value in outgoing.items() if value is not None}
        self.http_counter += 1
        started = datetime.now(UTC).isoformat()
        clock = time.monotonic()
        stem = self.directory / f'http-{self.http_counter:03d}'
        Path(str(stem) + '.request.json').write_bytes(encoded({'method': method, 'path': path,
            'startedUtc': started, 'headers': outgoing, 'body': raw.decode('utf-8') if raw else None}))
        with closing(http.client.HTTPConnection('127.0.0.1', self.service.port, timeout=20)) as client:
            client.request(method, path, raw, outgoing)
            response = client.getresponse()
            body = response.read()
            Path(str(stem) + '.response.json').write_bytes(encoded({'status': response.status,
                'statusLine': f'HTTP/{response.version // 10}.{response.version % 10} {response.status} {response.reason}',
                'elapsedMs': (time.monotonic() - clock) * 1000,
                'headers': dict(response.getheaders()), 'body': body.decode('utf-8')}))
        self.check(response.status, expected, method + ' ' + path)
        result = json.loads(body)
        if response.status >= 400:
            parse(body)
        return result

    def submit(self, key: str = 'first') -> Record:
        run = dict(self.run, requestId=key, idempotencyKey=key)
        return self.request('POST', '/api/v1/runs', run)

    def wait(self, run_id: str, states: set[str]) -> Record:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            job = self.request('GET', '/api/v1/runs/' + run_id)
            if job['state'] in states:
                return job
            threading.Event().wait(.02)
        self.fail('Job did not reach ' + str(states) + ': ' + json.dumps(job))

    def command(self, job: Record, command: str, sequence: int, *, expected: int = 200) -> Record:
        status = job['status']
        value = {'apiVersion': 'workbench-api-v1', 'kind': 'command', 'runId': job['runId'],
            'idempotencyKey': command + str(sequence), 'command': command, 'commandSequence': sequence,
            'expectedGeneration': status['generation'] if status else 0,
            'expectedAcceptedStep': status['acceptedStep'] if status else 0}
        return self.request('POST', '/api/v1/runs/' + job['runId'] + '/command', value, expected=expected)

    def test_happy_http_lifecycle_when_native_ack_commits_and_cancel_replays(self) -> None:
        # Given an approved frozen run through the actual loopback HTTP boundary.
        prepared = self.request('POST', '/api/v1/prepare', self.run)
        self.check(prepared['nativeLaunched'], False, 'prepare has no native side effects')
        job = self.submit()
        ready = self.wait(job['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'real native prepare')
        artifact = self.request('GET', '/api/v1/runs/' + job['runId'] + '/artifacts/' + ready['artifacts'][0]['artifactId'])
        self.check(digest(base64.b64decode(artifact['data'])), ready['artifacts'][0]['sha256'], 'discoverable original native artifact')
        # When manual advancement, pause, step and cancellation cross HTTP.
        advanced = self.command(ready, 'advance', 1)
        paused = self.command(advanced, 'pause', 2)
        self.check(paused['state'], 'paused', 'native pause')
        stepped = self.command(paused, 'singleStep', 3)
        self.check(stepped['status']['acceptedStep'], paused['status']['acceptedStep'] + 1, 'one native step')
        started = time.monotonic()
        cancelled = self.command(stepped, 'cancel', 4)
        self.check(time.monotonic() - started <= 5, True, 'cancel within five-second grace')
        self.check(cancelled['state'], 'cancelled', 'native cancel')
        self.check(cancelled['cleanup']['activeAfterCleanup'], 0, 'native Job empty')
        replay = self.request('POST', '/api/v1/runs/' + job['runId'] + '/replay', {'idempotencyKey': 'replay-1'})
        replayed = self.wait(replay['runId'], {'cancelled', 'unknown', 'failed'})
        self.check(replayed['replay']['result'], 'pass', 'actual native replay matches prefix')
        # Then exact native bytes, public ACK, native ACK and frozen input coexist.
        dbpath = self.service.store / 'workbench-records-v1.sqlite3'
        with closing(sqlite3.connect(dbpath)) as db:
            rows = db.execute('SELECT payload,ack,canonical,confirmed FROM batches WHERE run=? ORDER BY first', (job['runId'],)).fetchall()
            self.check(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok', 'journal integrity')
            self.check(db.execute('SELECT raw FROM runs WHERE run=?', (job['runId'],)).fetchone()[0], encoded(dict(self.run, requestId='first', idempotencyKey='first')), 'exact frozen input')
        wire = [json.loads(line) for line in (self.service.store / job['runId'] / 'native/stdout.ndjson').read_bytes().splitlines()]
        batches = [line for line in wire if line['kind'] == 'batch']
        acks = [line for line in wire if line['kind'] == 'ack']
        self.check(len(rows), len(batches), 'every accepted batch persisted')
        self.check(len(rows), len(acks), 'every disk batch positively native-ACKed')
        for row, batch, ack in zip(rows, batches, acks, strict=True):
            self.check(digest(row[0]), batch['payloadSha256'], 'native P binds original bytes')
            self.check(row[0], batch['samplesJson'].encode('utf-8'), 'original UTF-8 payload untouched')
            self.check(json.loads(row[1])['batchSha256'], digest(row[2]), 'public ACK binds B')
            self.check(json.loads(row[1])['batchSha256'] != digest(row[0]), True, 'B differs from P')
            self.check(ack['acknowledgedBatch'], batch['batchSequence'], 'native ACK binds native batch')
            self.check(row[3], 1, 'confirmation persisted after native ACK')

    def test_happy_queue_and_completion_when_single_native_slot_is_occupied(self) -> None:
        # Given an occupied native slot and a second queued submission.
        first = self.wait(self.submit('one')['runId'], {'ready', 'unknown'})
        second = self.submit('two')
        self.check(self.request('GET', '/api/v1/runs/' + second['runId'])['state'], 'queued', 'second job stays queued')
        # When cancellation releases the first slot and the second starts.
        self.command(first, 'cancel', 1)
        ready = self.wait(second['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'queued job owns released slot')
        self.command(ready, 'start', 1)
        completed = self.wait(second['runId'], {'completed', 'unknown'})
        # Then actual completion has a sealed package and a distinct real PID.
        self.check(completed['state'], 'completed', 'native completion')
        self.check(completed['status']['recordingStatus'], 'sealed', 'confirmed full prefix sealed')
        self.check(first['process']['pid'] != completed['process']['pid'], True, 'distinct native processes')
        artifact = self.request('GET', '/api/v1/runs/' + second['runId'] + '/artifacts/package?limit=31')
        self.check(artifact['nextOffset'], 31, 'bounded artifact chunk')
        replay = self.request('POST', '/api/v1/runs/' + second['runId'] + '/replay', {'idempotencyKey': 'full-replay'})
        replayed = self.wait(replay['runId'], {'completed', 'unknown'})
        self.check(replayed['replay']['result'], 'pass', 'real complete native replay')

    def test_failure_auth_paths_nonfinite_and_body_when_no_native_launch_authorized(self) -> None:
        # Given no jobs, exercise actual rejected HTTP messages.
        cases = [({'Authorization': 'Bearer wrong'}, 401), ({'Origin': 'http://evil.invalid'}, 403), ({'Host': 'evil.invalid'}, 403)]
        # When unauthorized headers or untrusted input cross the boundary.
        for headers, status in cases:
            self.request('POST', '/api/v1/runs', self.run, headers=headers, expected=status)
        for field in ('executable', 'absolutePath', 'configPath'):
            self.request('POST', '/api/v1/runs', dict(self.run, **{field: 'C:/Windows/win.ini'}), expected=400)
        self.request('POST', '/api/v1/runs', encoded(self.run).replace(b'"seed":17', b'"seed":NaN'), expected=400)
        self.request('POST', '/api/v1/runs', b' ' * 1048577, expected=413)
        self.request('POST', '/api/v1/runs', b'{}', headers={'Transfer-Encoding': 'chunked'}, expected=400)
        self.request('GET', '/api/v1/runs/x/artifacts/..%2f..%2fWindows', expected=403)
        # Then the durable store proves zero jobs, batches and processes.
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            self.check(db.execute('SELECT count(*) FROM application_jobs').fetchone()[0], 0, 'rejections create no jobs')
            self.check(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0, 'rejections create no journal')
        self.check(list(self.service.store.glob('run_*')), [], 'rejections launch no native processes')

    def test_failure_resource_override_when_registered_limits_are_frozen(self) -> None:
        # Given a trusted 30-second deadline and two-entry queue.
        for index, changes in enumerate(({'solverWallS': 900}, {'queueLimit': 128},
                                        {'solverWallS': 900, 'queueLimit': 128})):
            altered = copy.deepcopy(self.run)
            altered.update(requestId=f'override-{index}', idempotencyKey=f'override-{index}')
            altered['resources'].update(changes)
            # When either admission endpoint receives valid but untrusted limits.
            for route in ('/api/v1/prepare', '/api/v1/runs'):
                with self.subTest(changes=changes, route=route):
                    result = self.request('POST', route, altered, expected=422)
                    self.check(result['error']['code'], 'HashMismatch', 'resource override typed error')
                    self.check(result['error']['pointer'], '/resources', 'resource override pointer')
        # Then rejection has no durable job, batch, or native-process side effects.
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            self.check(db.execute('SELECT count(*) FROM application_jobs').fetchone()[0], 0, 'resource overrides create no jobs')
            self.check(db.execute('SELECT count(*) FROM batches').fetchone()[0], 0, 'resource overrides create no journal')
        self.check(list(self.service.store.glob('run_*')), [], 'resource overrides launch no native processes')

    def test_failure_idempotency_conflict_busy_and_stale_when_slot_held(self) -> None:
        # Given a held native slot and stable idempotency scope.
        first = self.submit('one')
        ready = self.wait(first['runId'], {'ready', 'unknown'})
        # When retries, conflicting input and queue overflow reach real HTTP.
        self.check(self.submit('one')['runId'], first['runId'], 'submission retry deduplicated')
        altered = copy.deepcopy(self.run)
        altered.update(requestId='different', idempotencyKey='one')
        self.request('POST', '/api/v1/runs', altered, expected=409)
        self.submit('two')
        self.submit('three')
        self.request('POST', '/api/v1/runs', dict(self.run, requestId='four', idempotencyKey='four'), expected=429)
        stepped = self.command(ready, 'singleStep', 1)
        self.command(ready, 'pause', 2, expected=409)
        self.request('GET', '/api/v1/runs/' + first['runId'] + '/artifacts/batch_1?limit=65537', expected=429)
        # Then one slot remains owned and idempotent command cannot step twice.
        self.check(self.command(ready, 'singleStep', 1)['status']['acceptedStep'], stepped['status']['acceptedStep'], 'command retry returns cached observation')
        self.check(self.request('GET', '/api/v1/runs/' + first['runId'])['process']['pid'], ready['process']['pid'], 'busy requests spawn no second worker')
        self.command(stepped, 'cancel', 2)

    def test_failure_crash_timeout_restart_when_native_identity_becomes_unknown(self) -> None:
        # Given a real native process with its durable initial accepted prefix.
        first = self.wait(self.submit('crash')['runId'], {'ready', 'unknown'})
        handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, first['process']['pid'])
        try:
            # When the actual native process is killed externally.
            win32process.TerminateProcess(handle, 91)
        finally:
            handle.Close()
        self.command(first, 'singleStep', 1, expected=503)
        unknown = self.wait(first['runId'], {'unknown'})
        self.check(unknown['cleanup']['rootExitConfirmed'], True, 'crashed native root exit observed')
        self.check(unknown['cleanup']['activeAfterCleanup'], 0, 'crashed native Job empty')
        old_token = self.service.credentials['token']
        self.service.close()
        self.service = self.start()
        # Then restart does not resume the unknown job and rotates credentials.
        restored = self.request('GET', '/api/v1/runs/' + first['runId'])
        self.check(restored['state'], 'unknown', 'no automatic resume after restart')
        self.check(self.service.credentials['token'] != old_token, True, 'per-start session rotation')

    def test_failure_timeout_when_native_job_exceeds_its_frozen_wall_budget(self) -> None:
        # Given a trusted one-second wall limit and an actual native prepared job.
        self.service.close()
        self.registry, self.run = make_registry(self.directory, wall=1)
        self.service = self.start(self.directory / 'timeout-store')
        first = self.wait(self.submit('timeout')['runId'], {'ready', 'unknown'})
        self.check(first['state'], 'ready', 'native started before wall deadline')
        # When the actual wall budget expires while the job owns the slot.
        unknown = self.wait(first['runId'], {'unknown'})
        # Then the process tree is terminated and no automatic continuation occurs.
        self.check('deadline' in unknown['error'], True, 'actual deadline failure retained')
        self.check(unknown['cleanup']['rootExitConfirmed'], True, 'timed out native exit confirmed')
        self.check(unknown['cleanup']['activeAfterCleanup'], 0, 'timed out Job empty')
        self.check(self.request('GET', '/api/v1/runs/' + first['runId'])['state'], 'unknown', 'timeout does not autoresume')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--fixture':
        directory = Path(sys.argv[2])
        directory.mkdir(parents=True, exist_ok=True)
        registry, run = make_registry(directory)
        (directory / 'run.json').write_bytes(encoded(run))
        print(json.dumps({'registry': str(registry), 'run': str(directory / 'run.json')}))
    else:
        unittest.main()
