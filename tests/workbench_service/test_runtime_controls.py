# /// script
# requires-python = "==3.12.6"
# dependencies = []
# ///
"""Real HTTP/native runtime regressions; run with the fixed Python312 unittest.

Set VEHICLE_WORKER_BINARY, WORKBENCH_RUNTIME_SITE and WB_HTTP_EVIDENCE explicitly.
Faults are child-only observations/checkpoints; native physics is never replaced.
"""
# noqa: SIZE_OK — the exact lease gives runtime scenarios one integration test file.
from __future__ import annotations

import base64
from contextlib import closing
import errno
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from tests.workbench_service import test_http_api as h
from tools.workbench_service.contracts import ContractError, Record, digest, encoded, parse
from tools.workbench_service.records import Records
from tools.workbench_service.store import Store
import jsonschema
from tools.workbench_service.contracts import SCHEMA


class RuntimeTests(h.HttpTests):
    def setUp(self) -> None:
        base = Path(os.environ['WB_HTTP_EVIDENCE'])
        self.directory = base / ('runtime-' + uuid4().hex[:8])
        self.directory.mkdir(parents=True)
        (self.directory / 'scenario.json').write_bytes(encoded({'scenario': self._testMethodName}))
        self.registry, self.run = h.make_registry(self.directory, duration=2, wall=120)
        self.processes, self.assertions, self.http_counter = [], [], 0
        self.service = self.start()

    def wait(self, run_id: str, states: set[str]) -> Record:
        """Allow this 2s workload to finish within its unchanged 120s wall cap."""
        deadline = time.monotonic() + 110
        while time.monotonic() < deadline:
            job = self.request('GET', '/api/v1/runs/' + run_id)
            if job['state'] in states:
                return job
            threading.Event().wait(.05)
        self.fail(f"Runtime did not reach {states}: state={job['state']}, status={job['status']}, error={job['error']}")

    def proof(self, job: Record) -> None:
        """Compare actual native P/B/ACK bytes against every SQLite generation."""
        native = self.service.store / job['runId'] / 'native'
        wire = [json.loads(line) for line in (native / 'stdout.ndjson').read_bytes().splitlines()]
        batches = {line['batchSequence']: line for line in wire if line['kind'] == 'batch'}
        acks = {line['acknowledgedBatch']: line for line in wire if line['kind'] == 'ack'}
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            db.row_factory = sqlite3.Row
            self.check(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok', 'actual SQLite integrity')
            runs = db.execute('SELECT * FROM runs WHERE run=? ORDER BY generation', (job['runId'],)).fetchall()
            rows = db.execute('SELECT * FROM batches WHERE run=? ORDER BY generation,first', (job['runId'],)).fetchall()
        self.check(len(rows), len(batches), 'every native batch preserved on disk')
        self.check(len(rows), len(acks), 'every persisted batch positively native ACKed')
        for run in runs:
            previous, step = digest(parse(run['raw']).canonical), -1
            for row in (item for item in rows if item['generation'] == run['generation']):
                batch = batches[int(row['id'].split('_')[-1])]
                self.check(row['payload'], batch['samplesJson'].encode('utf-8'), 'original native payload bytes')
                self.check(digest(row['payload']), batch['payloadSha256'], 'P hash')
                ack = parse(row['ack']).data()
                self.check(ack['batchSha256'], digest(row['canonical']), 'ACK binds B distinct from P')
                previous = Store.chain(previous, parse(row['raw']), row['payload'])
                self.check(ack['journalSha256'], previous, 'chained generation journal')
                self.check(row['first'], step + 1, 'contiguous accepted samples')
                self.check(row['confirmed'], 1, 'positive ACK confirmation persisted')
                self.check(acks[batch['batchSequence']]['generation'], run['generation'], 'native ACK generation')
                step = row['last']
            self.check((run['committed'], run['confirmed'], run['pending']), (step, step, None), 'fully confirmed durable prefix')
            self.check(run['journal'], previous, 'SQLite final journal hash')
        self.check(job['cleanup']['effectiveLimits']['jobMemoryBytes'], self.run['resources']['jobMemoryBytes'], 'frozen native Job memory cap')
        self.check(job['cleanup']['activeAfterCleanup'], 0, 'owned native Job empty')
        (self.directory / 'journal-proof.json').write_bytes(encoded({'runId': job['runId'],
            'generations': [dict(generation=row['generation'], committed=row['committed'], confirmed=row['confirmed'], journal=row['journal']) for row in runs],
            'batchCount': len(rows), 'nativeAckCount': len(acks), 'stdoutBytes': (native / 'stdout.ndjson').stat().st_size,
            'resources': self.run['resources'], 'cleanup': job['cleanup']}))

    def test_automatic_pause_resume_cancel_accept_observed_lower_step_but_single_step_stays_exact(self) -> None:
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'fresh native prepared')
        started = self.command(ready, 'start', 1)
        current = self.request('GET', '/api/v1/runs/' + ready['runId'])
        self.check(current['status']['acceptedStep'] > started['status']['acceptedStep'], True, 'automatic native step makes supplied snapshot stale')
        paused = self.command(started, 'pause', 2)
        self.check(paused['state'], 'paused', 'stale automatic lifecycle intent pauses at current boundary')
        frozen = self.request('GET', '/api/v1/runs/' + ready['runId'])
        self.check(frozen['status']['acceptedStep'], paused['status']['acceptedStep'], 'paused reads do not step')
        stepped = self.command(paused, 'singleStep', 3)
        self.check(stepped['status']['acceptedStep'], paused['status']['acceptedStep'] + 1, 'exactly one native step')
        self.check(self.command(paused, 'singleStep', 3), stepped, 'same intent returns original observation')
        rejected = self.command(paused, 'singleStep', 4, expected=409)
        self.check(rejected['error']['code'], 'StaleStep', 'new stale step intent rejected')
        resumed = self.command(stepped, 'resume', 4)
        self.request('GET', '/api/v1/runs/' + ready['runId'])
        cancelled = self.command(resumed, 'cancel', 5)
        self.check(cancelled['state'], 'cancelled', 'stale automatic cancel remains usable')
        self.proof(cancelled)

    def test_paired_two_seconds_completes_above_generic_rpc_total_with_originals_and_caps(self) -> None:
        self.service.close()
        registry = json.loads(self.registry.read_bytes())
        entry = registry['entries'][0]
        entry['prepare']['paired'] = {'dragAreaAM2': .65, 'dragAreaBM2': .8}
        entry['run']['domain']['paired'] = True
        entry['run']['identity']['configSha256'] = digest(encoded(entry['prepare']))
        self.run = entry['run']
        self.registry.write_bytes(encoded(registry))
        self.service = self.start(self.directory / 'paired-store')
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'actual paired native preparation')
        self.command(ready, 'start', 1)
        completed = self.wait(ready['runId'], {'completed', 'unknown', 'failed'})
        self.check(completed['state'], 'completed', 'paired2s finishes instead of generic RPC exhaustion')
        self.check((completed['status']['acceptedStep'], completed['status']['committedStep']), (2000, 2000), 'all 2001 paired public-grid samples')
        self.proof(completed)
        package = self.service.store / completed['packageName']
        self.check(Records.read_package(package)['confirmedStep'], 2000, 'reopened sealed native package')

    def test_reset_ack_publishes_next_generation_retains_old_artifact_and_replays_current_prefix(self) -> None:
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        old = self.command(ready, 'singleStep', 1)
        old_ref = old['artifacts'][0]
        reset = self.command(old, 'reset', 2)
        ack = parse(encoded(reset['reset'])).data()
        jsonschema.Draft202012Validator(SCHEMA).validate(ack)
        self.check((ack['parentGeneration'], ack['generation'], ack['acceptedStep'], ack['committedStep']), (1, 2, 0, 0), 'typed reset generation and zero boundary')
        self.check((ack['durable'], ack['nativeAcknowledged']), (True, True), 'reset acknowledged after durable native ACK')
        self.check(reset['state'], 'ready', 'reset is idle, never automatic resume')
        self.check(self.command(old, 'reset', 2), reset, 'reset retry returns identical persisted acknowledgment')
        stale = self.command(old, 'singleStep', 3, expected=409)
        self.check(stale['error']['code'], 'StaleGeneration', 'old generation cannot advance replacement')
        original = self.request('GET', '/api/v1/runs/' + old['runId'] + '/artifacts/' + old_ref['artifactId'])
        self.check(digest(base64.b64decode(original['data'])), old_ref['sha256'], 'old generation original remains addressable')
        stepped = self.command(reset, 'singleStep', 3)
        cancelled = self.command(stepped, 'cancel', 4)
        self.proof(cancelled)
        replay = self.request('POST', '/api/v1/runs/' + old['runId'] + '/replay', {'idempotencyKey': 'reset-generation-replay'})
        replayed = self.wait(replay['runId'], {'cancelled', 'unknown'})
        self.check(replayed['replay']['result'], 'pass', 'replay compares current generation only')

    def test_reset_idempotency_survives_restart_without_any_automatic_native_launch(self) -> None:
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        reset = self.command(ready, 'reset', 1)
        self.service.close()
        self.service = self.start()
        retry = self.command(ready, 'reset', 1)
        self.check(retry, reset, 'durable reset response survives restart')
        restored = self.request('GET', '/api/v1/runs/' + ready['runId'])
        self.check((restored['state'], restored['status']['generation']), ('unknown', 2), 'restart preserves generation and requires explicit action')
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            self.check(db.execute('SELECT count(*) FROM runs').fetchone()[0], 2, 'GET and reset retry create no replacement generation')

    def test_restart_requires_an_actual_seal_before_reporting_completion(self) -> None:
        self.service.close()
        self.registry, self.run = h.make_registry(self.directory, duration=.025, wall=35)
        store = self.directory / 'sealing-store'
        fault_directory = self.directory / 'before-package-rename'
        fault_directory.mkdir()
        with patch.dict(os.environ, {'WB_RUNTIME_FAULT': 'before-package-rename'}):
            self.service = h.Process(fault_directory, self.registry, store, launcher=__name__)
        self.processes.append(self.service)
        ready = self.wait(self.submit('interrupted-seal')['runId'], {'ready'})
        self.command(ready, 'start', 1)
        self.check(self.service.child.wait(timeout=20), 79, 'service exited at real package rename boundary')
        self.check(self.service.close()['rootExitConfirmed'], True, 'interrupted service process exited')
        interrupted_run = ready['runId']
        self.check(list((store / 'packages').glob('*.wbpkg')), [], 'crash precedes package publication')
        self.check(len(list((store / 'packages').glob('*.partial'))), 1, 'staged package reached the rename boundary')
        journal = store / interrupted_run / 'native/stdout.ndjson'
        original = journal.read_bytes()
        with closing(sqlite3.connect(store / 'workbench-records-v1.sqlite3')) as db:
            state, observation = db.execute('SELECT state,observation FROM application_jobs WHERE id=?',
                                            (interrupted_run,)).fetchone()
        self.check((state, json.loads(observation)['status']['recordingStatus']), ('completed', 'recording'),
                   'interruption occurs after final native ACK but before sealing')

        self.service = self.start(store)
        restored = self.request('GET', '/api/v1/runs/' + interrupted_run)
        self.check(restored['state'], 'unknown', 'restart cannot claim completion without the seal')
        self.check((restored['status']['acceptedStep'], restored['status']['committedStep']), (25, 25),
                   'restart retains the actual fully acknowledged native prefix')
        self.check(restored['status']['seal'], None, 'there is no published seal after interruption')
        self.check(journal.read_bytes(), original, 'interrupted original native journal remains exact')
        self.proof(restored)

        ready = self.wait(self.submit('sealed-before-restart')['runId'], {'ready'})
        self.command(ready, 'start', 1)
        sealed = self.wait(ready['runId'], {'completed'})
        self.service.close()
        self.service = self.start(store)
        reopened = self.request('GET', '/api/v1/runs/' + ready['runId'])
        self.check(reopened, sealed, 'normal sealed observation survives restart exactly')
        package = store / reopened['packageName']
        self.check((reopened['status']['recordingStatus'], digest(package.read_bytes())),
                   ('sealed', reopened['status']['seal']['sha256']), 'normal sealed package identity remains exact')
        self.check(Records.read_package(package)['confirmedStep'], 25, 'reopened package retains its full verified prefix')
        self.check(journal.read_bytes(), original, 'subsequent service restart did not relaunch interrupted run')

    def test_invalid_transition_future_snapshot_sequence_and_malformed_commands_do_not_mutate_native(self) -> None:
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        rejected = self.command(ready, 'resume', 1, expected=409)
        self.check(rejected['error']['code'], 'InvalidTransition', 'resume requires paused state')
        value = {'apiVersion': 'workbench-api-v1', 'kind': 'command', 'runId': ready['runId'],
            'idempotencyKey': 'future-intent', 'command': 'singleStep', 'commandSequence': 1,
            'expectedGeneration': 1, 'expectedAcceptedStep': 100}
        route = '/api/v1/runs/' + ready['runId'] + '/command'
        rejected = self.request('POST', route, value, expected=409)
        self.check(rejected['error']['code'], 'StaleStep', 'future boundary never accepted')
        self.request('POST', route, dict(value, command='invented'), expected=400)
        duplicate = encoded(dict(value, expectedAcceptedStep=0)).replace(b'"expectedGeneration":1', b'"expectedGeneration":1,"expectedGeneration":1')
        self.request('POST', route, duplicate, expected=400)
        advanced = self.command(ready, 'advance', 1)
        rejected = self.command(advanced, 'reset', 2, expected=409)
        self.check(rejected['error']['code'], 'InvalidTransition', 'running reset requires explicit pause')
        paused = self.command(advanced, 'pause', 2)
        stale = self.command(paused, 'singleStep', 2, expected=409)
        self.check(stale['error']['code'], 'StaleSequence', 'a distinct intent cannot reuse command sequence')
        cancelled = self.command(paused, 'cancel', 3)
        self.proof(cancelled)

    def test_small_frozen_storage_budget_stops_streaming_without_suppressing_failure(self) -> None:
        self.service.close()
        registry = json.loads(self.registry.read_bytes())
        # The v2 reservation includes 1 MiB plus the original frames before an ACK.
        # This budget admits a sample prefix and exercises exhaustion during streaming.
        registry['entries'][0]['run']['resources']['packageBytes'] = 2 * 1048576
        self.run = registry['entries'][0]['run']
        self.registry.write_bytes(encoded(registry))
        self.service = self.start(self.directory / 'budget-store')
        ready = self.wait(self.submit()['runId'], {'ready', 'unknown'})
        self.check(ready['state'], 'ready', 'small frozen budget admits initial native sample')
        self.command(ready, 'start', 1)
        unknown = self.wait(ready['runId'], {'unknown', 'completed'})
        self.check(unknown['state'], 'unknown', 'frozen storage exhaustion cannot claim completed')
        self.check('budget' in unknown['error'], True, 'storage exhaustion remains explicit')
        self.check(unknown['status']['acceptedStep'] < 2000, True, 'stream stops before exceeding frozen workload')
        self.check(unknown['cleanup']['activeAfterCleanup'], 0, 'exhausted native Job cleaned')
        native = self.service.store / ready['runId'] / 'native'
        replies = [json.loads(line) for line in (native / 'stdout.ndjson').read_bytes().splitlines()]
        acknowledged = [reply['acceptedStep'] for reply in replies if reply['kind'] == 'ack']
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            confirmed, = db.execute('SELECT confirmed FROM runs WHERE run=?', (ready['runId'],)).fetchone()
        self.check(bool(acknowledged and acknowledged[-1] > 0), True, 'stream retained a nonempty native ACK prefix')
        self.check((confirmed, unknown['status']['acceptedStep']), (acknowledged[-1], acknowledged[-1]),
                   'frozen exhaustion retains the actual confirmed prefix')
        self.check(list((self.service.store / 'packages').glob('*.wbpkg')), [], 'exhausted run leaves no sealed package')

    def test_frozen_storage_budget_refuses_the_initial_v2_reservation(self) -> None:
        self.service.close()
        registry = json.loads(self.registry.read_bytes())
        registry['entries'][0]['run']['resources']['packageBytes'] = 262144
        self.run = registry['entries'][0]['run']
        self.registry.write_bytes(encoded(registry))
        self.service = self.start(self.directory / 'initial-budget-store')
        run_id = self.submit()['runId']
        unknown = self.wait(run_id, {'ready', 'unknown', 'completed'})
        self.check(unknown['state'], 'unknown', 'v2 storage reservation cannot admit first batch')
        self.check('recording-disk-reservation-budget' in unknown['error'], True, 'first reservation refused explicitly')
        native = self.service.store / run_id / 'native'
        sent = [json.loads(line) for line in (native / 'stdin.ndjson').read_bytes().splitlines()]
        replies = [json.loads(line) for line in (native / 'stdout.ndjson').read_bytes().splitlines()]
        self.check([reply['acceptedStep'] for reply in replies if reply['kind'] == 'batch'], [0],
                   'original native prepare batch retained at the initial boundary')
        self.check(any(command['op'] == 'ack' for command in sent), False, 'failed initial reservation sends no ACK')
        self.check(any(reply['kind'] == 'ack' for reply in replies), False, 'failed initial reservation receives no ACK')
        with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
            confirmed, = db.execute('SELECT confirmed FROM runs WHERE run=?', (run_id,)).fetchone()
        self.check(confirmed, None, 'no false confirmation persisted')
        self.check(unknown['artifacts'], [], 'no artifact advertised for failed initial reservation')
        self.check(list((self.service.store / 'packages').glob('*.wbpkg')), [], 'initial refusal leaves no sealed package')
        self.check(unknown['cleanup']['rootExitConfirmed'], True, 'refused native root exit confirmed')
        self.check(unknown['cleanup']['activeAfterCleanup'], 0, 'refused native Job empty')

    def test_dirty_native_binary_is_refused_before_http_admission_or_job_creation(self) -> None:
        registry = json.loads(self.registry.read_bytes())
        binary = self.directory / 'dirty-worker.exe'
        shutil.copyfile(registry['binary'], binary)
        with binary.open('ab') as stream:
            stream.write(b'\nintentional-owned-binary-tamper\n')
        registry['binary'] = str(binary)
        dirty = self.directory / 'dirty-registry.json'
        dirty.write_bytes(encoded(registry))
        store = self.directory / 'dirty-store'
        argv = [str(h.PYTHON), '-X', 'utf8', '-B', '-m', 'tools.workbench_service', '--registry', str(dirty), '--store', str(store)]
        result = subprocess.run(argv, cwd=h.ROOT, env=os.environ, input=b'shutdown\n', capture_output=True, timeout=15)
        (self.directory / 'dirty-service.stdout').write_bytes(result.stdout)
        (self.directory / 'dirty-service.stderr').write_bytes(result.stderr)
        (self.directory / 'dirty-service.json').write_bytes(encoded({'argv': argv, 'exitCode': result.returncode,
            'frozenBinarySha256': registry['binarySha256'], 'actualBinarySha256': digest(binary.read_bytes())}))
        self.check(result.returncode != 0, True, 'dirty binary cannot start trusted service')
        self.check(b'HashMismatch' in result.stderr, True, 'actual binary hash failure remains loud')
        self.check((store / 'session.json').exists(), False, 'dirty binary exposes no HTTP session')
        self.check(list(store.glob('run_*')), [], 'dirty binary starts no native job')

    def test_failed_reset_or_lost_native_ack_keeps_public_old_generation_and_prefix(self) -> None:
        for fault, status in (('before-reset-ack', 503), ('lost-reset-ack', 503),
                ('wrong-reset-ack-generation', 507), ('hung-reset-ack', 503)):
            with self.subTest(fault=fault):
                self.service.close()
                directory = self.directory / fault
                directory.mkdir()
                with patch.dict(os.environ, {'WB_RUNTIME_FAULT': fault}):
                    self.service = h.Process(directory, self.registry, directory / 'store', launcher=__name__)
                self.processes.append(self.service)
                ready = self.wait(self.submit(fault)['runId'], {'ready', 'unknown'})
                old = self.command(ready, 'singleStep', 1)
                started = time.monotonic()
                self.command(old, 'reset', 2, expected=status)
                self.check(time.monotonic() - started <= 5, True, 'reset failure and native cleanup stay bounded')
                unknown = self.wait(old['runId'], {'unknown'})
                self.check((unknown['status']['generation'], unknown['status']['acceptedStep']), (1, 1), 'failed reset does not publish new generation')
                self.check(unknown['artifacts'], old['artifacts'], 'failed reset retains client-visible original history')
                self.check(unknown.get('reset'), None, 'failure has no success reset acknowledgment')
                with closing(sqlite3.connect(self.service.store / 'workbench-records-v1.sqlite3')) as db:
                    rows = db.execute('SELECT generation,committed,confirmed,pending FROM runs ORDER BY generation').fetchall()
                    self.check(rows[0][:3], (1, 1, 1), 'old confirmed prefix unchanged')
                    self.check(rows[1][:3], (2, 0, None), 'unconfirmed reset initial sample retained separately')
                    self.check(rows[1][3] is not None, True, 'lost acknowledgment remains pending')
                self.check(unknown['cleanup']['activeAfterCleanup'], 0, 'failed reset owned native process cleaned')


def load_tests(loader: unittest.TestLoader, tests: unittest.TestSuite, pattern: str | None) -> unittest.TestSuite:
    return unittest.TestSuite(RuntimeTests(name) for name in RuntimeTests.__dict__ if name.startswith('test_'))


def fault_service() -> None:
    """Inject failures only in this owned service child after real native work."""
    from tools.workbench_service import application as app
    from tools.workbench_service.__main__ import main
    from tools.mcp_lab.errors import LabError
    original = app.Worker.receive
    original_drain = app.Worker.drain

    def drain(worker, handle):
        if (os.environ['WB_RUNTIME_FAULT'] == 'hung-reset-ack' and handle == worker.stdout
                and worker.generation == 2 and worker.records and worker.records[0].get('op') == 'ack'):
            # Hold this owned response channel unread. The real native child
            # still receives the command; the production deadline must revoke it.
            (worker.directory / 'injected-held-ack.json').write_bytes(encoded({'seq': worker.sequence, 'op': 'ack', 'channel': 'held unread until production timeout'}))
            return b''
        return original_drain(worker, handle)

    def receive(worker):
        response = original(worker)
        if (os.environ['WB_RUNTIME_FAULT'] == 'wrong-reset-ack-generation' and response.get('kind') == 'ack'
                and response['generation'] == 2):
            corrupted = dict(response, generation=3)
            (worker.directory / 'injected-wrong-ack.json').write_bytes(encoded({'native': response, 'observed': corrupted}))
            return corrupted
        if (os.environ['WB_RUNTIME_FAULT'] == 'lost-reset-ack' and response.get('kind') == 'ack'
                and response['generation'] == 2):
            (worker.directory / 'injected-lost-ack.json').write_bytes(encoded(response))
            raise LabError('recording_failed', 'Injected loss after actual native reset ACK before confirmation')
        return response

    class FaultStore(Store):
        def __init__(self, directory):
            super().__init__(directory, checkpoint=self.barrier)

        def barrier(self, stage):
            if os.environ['WB_RUNTIME_FAULT'] == 'before-package-rename' and stage == 'before_rename':
                os._exit(79)
            if os.environ['WB_RUNTIME_FAULT'] == 'before-reset-ack' and stage == 'before_ack':
                with self.connect() as db:
                    reset = db.execute('SELECT 1 FROM runs WHERE generation=2 AND committed=0').fetchone()
                if reset:
                    raise OSError(errno.ENOSPC, 'Injected persistence ACK boundary failure')

    app.Worker.receive = receive
    app.Worker.drain = drain
    app.Store = FaultStore
    main()


if __name__ == '__main__':
    fault_service()
