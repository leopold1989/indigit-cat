"""Task14/15 actual-main adapter and independent multi-generation journal audit."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# noqa: SIZE_OK -- the four registered QA paths keep actual-main acceptance and owned cleanup together.
# Run: fixed Python -X utf8 -B -m tools.three_qa_native_ui --audit STORE VIEWS OUTPUT
from __future__ import annotations

from contextlib import closing, ExitStack, contextmanager
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from tools.mcp_lab.json_types import JsonObject

if TYPE_CHECKING:
    from tools.three_qa import Runner, TestObservation


@dataclass(slots=True)
class TimingContext:
    """Mutable metadata for one measured operation; never retains a payload."""
    requestId: str = ''
    owner: str = ''
    correlationId: str = ''
    runId: str = ''
    generation: int = 0
    commandSequence: int = 0
    nativeSequence: int = 0
    operation: str = ''
    kind: str = ''
    bytes: int = 0
    deadlineS: float | None = None
    frozenWallS: float | None = None


class Task15Timing:
    """Fixed-size fixture diagnostic. Flush explicitly after service shutdown only."""
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.lock = threading.Lock()
        self.records: list[JsonObject] = []
        self.dropped = self.sequence = 0

    def request_id(self) -> str:
        with self.lock:
            self.sequence += 1
            return 's' + str(self.sequence)

    def record(self, stage: str, started: float, context: TimingContext, outcome: str = 'ok') -> None:
        ended = self.clock()
        with self.lock:
            if len(self.records) == 8192:
                self.dropped += 1
                return
            fields = asdict(context)
            fields = {key: value[:512] if isinstance(value, str) else value for key, value in fields.items()}
            self.records.append(dict(fields, stage=stage[:80], startedMs=started * 1000,
                durationMs=(ended - started) * 1000, outcome=outcome,
                remainingWallMs=None if context.deadlineS is None else (context.deadlineS - ended) * 1000))

    @contextmanager
    def span(self, stage: str, context: TimingContext) -> Iterator[TimingContext]:
        started, outcome = self.clock(), 'error'
        try:
            yield context
            outcome = 'ok'
        finally:
            self.record(stage, started, context, outcome)

    def snapshot(self) -> JsonObject:
        with self.lock:
            return {'clock': 'time.monotonic (service process only)', 'limit': 8192,
                'dropped': self.dropped, 'records': [dict(row) for row in self.records]}

    def flush(self, output: Path) -> None:
        output.write_text(json.dumps(self.snapshot(), ensure_ascii=True, indent=2) + '\n', encoding='utf-8')


def audit(store: Path, views_file: Path, output: Path) -> None:
    """Compare browser prefixes with exact native P, separate ACK and each SQLite generation."""
    from tools.workbench_service.contracts import digest, parse
    from tools.workbench_service.store import Store
    from tools.three_qa import QaError, write_json
    views = json.loads(views_file.read_bytes())
    checks = []

    def check(name: str, observed, expected) -> None:
        passed = observed == expected
        checks.append({'name': name, 'observed': observed, 'expected': expected, 'passed': passed})
        if not passed:
            raise QaError('native UI journal mismatch: ' + name)

    run_ids = sorted({entry['view']['job']['runId'] for entry in views})
    check('actual observed native runs', bool(run_ids), True)
    with closing(sqlite3.connect((store / 'workbench-records-v1.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        check('SQLite integrity', db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        for run_id in run_ids:
            wire = [json.loads(raw) for raw in (store / run_id / 'native/stdout.ndjson').read_bytes().splitlines()]
            generations = db.execute('SELECT * FROM runs WHERE run=? ORDER BY generation', (run_id,)).fetchall()
            check(run_id + ' persisted generations', bool(generations), True)
            for generation in generations:
                number = generation['generation']
                rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run_id, number)).fetchall()
                batches = [row for row in wire if row['kind'] == 'batch' and row['generation'] == number]
                acks = [row for row in wire if row['kind'] == 'ack' and row['generation'] == number]
                prefix = run_id + '/g' + str(number)
                check(prefix + ' exact native/SQLite batch count', len(rows), len(batches))
                check(prefix + ' positive native ACK count', len(acks), len(rows))
                check(prefix + ' committed/confirmed boundary', generation['committed'], generation['confirmed'])
                check(prefix + ' no pending batch', generation['pending'], None)
                samples, journal = [], parse(generation['raw']).sha256
                for row, native, native_ack in zip(rows, batches, acks, strict=True):
                    raw = native['samplesJson'].encode('utf-8')
                    check(prefix + ' original P bytes', row['payload'] == raw, True)
                    check(prefix + ' P digest', digest(raw), native['payloadSha256'])
                    public, ack = parse(row['raw']), json.loads(row['ack'])
                    check(prefix + ' pre-ACK public batch durable false', public.data()['durable'], False)
                    check(prefix + ' service ACK durable true', ack['durable'], True)
                    check(prefix + ' ACK binds B', ack['batchSha256'], digest(row['canonical']))
                    journal = Store.chain(journal, public, raw)
                    check(prefix + ' journal hash chain', ack['journalSha256'], journal)
                    check(prefix + ' native ACK binds batch', native_ack['acknowledgedBatch'], native['batchSequence'])
                    check(prefix + ' native ACK pending samples', native_ack['pendingSamples'], 0)
                    check(prefix + ' native ACK confirmation durable', row['confirmed'], 1)
                    samples.extend(json.loads(raw))
                check(prefix + ' final journal digest', generation['journal'], journal)
                check(prefix + ' gapless samples', [s['acceptedStep'] for s in samples], list(range(generation['committed'] + 1)))
                check(prefix + ' raw payload authority unchanged', all(s['durable'] is False and s['scientificStatus'] == 'unvalidated' for s in samples), True)
                for entry in views:
                    view = entry['view']
                    if view['job']['runId'] != run_id:
                        continue
                    reset = view['job'].get('reset')
                    if reset is not None and reset['generation'] == number:
                        parent = db.execute('SELECT * FROM runs WHERE run=? AND generation=?',
                            (run_id, reset['parentGeneration'])).fetchone()
                        check(prefix + ' reset has real parent journal', parent is not None, True)
                        check(prefix + ' reset parent generation', reset['parentGeneration'] + 1, number)
                        check(prefix + ' reset parent exact committed step', reset['parentAcceptedStep'], parent['committed'])
                        check(prefix + ' reset parent journal hash', reset['parentJournalSha256'], parent['journal'])
                        check(prefix + ' reset new initial journal hash', reset['journalSha256'], json.loads(rows[0]['ack'])['journalSha256'])
                        check(prefix + ' reset durably and natively acknowledged', reset['durable'] is True and reset['nativeAcknowledged'] is True, True)
                        check(prefix + ' command counter survives reset', view['job']['status']['lastCommandSequence'] >= reset['commandSequence'] > 0, True)
                    histories = view.get('history', [{'generation': view['job']['status']['generation'], 'samples': view['samples']}])
                    for history in histories:
                        if history['generation'] == number:
                            check(prefix + ' exact browser prefix ' + entry['label'], history['samples'], samples[:len(history['samples'])])
    write_json(output, {'runIds': run_ids, 'assertions': checks, 'scope': 'exact browser/native/SQLite software evidence; no scientific validation'})


def acceptance(directory: Path, task: int, case: str) -> list[TestObservation]:
    """Require the delivered real scenario, current artifacts, cleanup and journal proof."""
    from tools import three_qa as qa
    result = json.loads((directory / 'result.json').read_bytes())
    checks = json.loads((directory / 'assertions.json').read_bytes())
    cleanup = json.loads((directory / 'cleanup.json').read_bytes())
    images = json.loads((directory / 'images.json').read_bytes())
    journal = json.loads((directory / 'native.audit.json').read_bytes())
    card = json.loads((directory / 'source-lease-bound-card.json').read_bytes())
    if (result['task'] != task or result['case'] != case or result['status'] != 'PASS' or not checks
            or result['behaviorAssertions'] != sum(c.get('kind', 'behavior') == 'behavior' for c in checks) or any(c['passed'] is not True for c in checks)
            or cleanup['confirmed'] is not True or cleanup['profileRemoved'] is not True
            or not journal['assertions'] or any(c['passed'] is not True for c in journal['assertions'])
            or sorted(journal['runIds']) != sorted(result['runIds'])):
        raise qa.QaError('native UI actual scenario/journal/cleanup incomplete')
    if not images or len(images) != result['screenshotChecks']:
        raise qa.QaError('native UI fresh captures absent')
    for image in images:
        target = qa.owned_path(directory, Path(image['path']))
        qa.require_file({'path': str(target), 'sha256': image['sha256'], 'bytes': image['bytes']})
        if not qa.png_valid(target.read_bytes()):
            raise qa.QaError('native UI capture corrupt')
    for source in card['inputs']:
        if qa.identity(Path(card['root']) / source['path'])['sha256'] != source['sha256']:
            raise qa.QaError('native UI source binding changed: ' + source['path'])
    catalog = json.loads((directory / 'catalog-state.json').read_bytes())
    if catalog['formulas'] < 1:
        raise qa.QaError('actual main physics catalog is not delivered')
    coverage_file = directory / 'coverage.json'
    if not coverage_file.is_file():
        raise qa.QaError('native UI full Task14/15 coverage remains open; no inferred completion')
    coverage = json.loads(coverage_file.read_bytes())
    inventory_path = Path(coverage['inventory']['path'])
    expected_inventory = qa.ROOT / '.omo/ulw-execute/three-qt-complete-physics-platform-20261031/assignments/tasks14-15-source-scope.json'
    if inventory_path.resolve() != expected_inventory.resolve():
        raise qa.QaError('native UI coverage does not use the original task inventory')
    if qa.identity(inventory_path)['sha256'] != coverage['inventory']['sha256']:
        raise qa.QaError('native UI original inventory binding changed')
    inventory = json.loads(inventory_path.read_bytes())
    expected_ids = [row['id'] for row in inventory['rows14' if task == 14 else 'rows15']]
    if [row['id'] for row in coverage['criteria']] != expected_ids:
        raise qa.QaError('native UI original coverage rows missing or replaced')
    if coverage['task'] != task or coverage['case'] != case or not coverage['criteria'] or any(c['passed'] is not True for c in coverage['criteria']):
        raise qa.QaError('native UI full criterion coverage is incomplete')
    for criterion in coverage['criteria']:
        names = criterion.get('assertionNames', [])
        if not names or any(not name.startswith(criterion['id'] + ':') or not any(c['name'] == name and c['passed'] is True for c in checks) for name in names):
            raise qa.QaError('native UI row has no actual direct scenario assertions: ' + criterion['id'])
        qa.owned_path(directory, Path(criterion['artifact']['path']))
        qa.require_file(criterion['artifact'])
    return [{'name': f'task{task} {case} actual default main', 'assertions': len(checks), 'outcome': 'passed'},
            {'name': 'native P/B/ACK/SQLite generations', 'assertions': len(journal['assertions']), 'outcome': 'passed'}]


def cleanup(owned_file: Path, output: Path) -> None:
    """Check registered PID generations read-only; never target reused or foreign processes."""
    from tests.workbench_service.native_client_qa_fixture import observe
    import win32api
    from tools.three_qa import QaError, write_json
    observations = []
    for group in json.loads(owned_file.read_bytes()):
        for expected in group['identities']:
            if expected.get('state') == 'absent_before_handle_open':
                observations.append({'expected': expected, 'state': 'already_absent'})
                continue
            if expected.get('ownership') in ('external_preexisting', 'unknown'):
                observations.append({'expected': expected, 'state': expected['ownership']})
                continue
            try:
                actual = observe(expected['pid'])
            except (win32api.error, OSError) as error:
                observations.append({'expected': expected, 'state': 'absent' if getattr(error, 'winerror', None) == 87 else 'unknown',
                                     'error': str(error)})
            else:
                same_generation = str(actual['creationFileTime']) == str(expected['creationFileTime'])
                exited = actual.get('imageProcessExitConfirmed') is True
                observations.append({'expected': expected, 'actual': actual,
                    'state': 'owned_exited_handle' if same_generation and exited else 'active_owned' if same_generation else 'reused_foreign_not_touched'})
    active = sum(row['state'] == 'active_owned' for row in observations)
    unknown = sum(row['state'] == 'unknown' for row in observations)
    write_json(output, {'confirmed': active == 0 and unknown == 0, 'activeOwnedCount': active,
                        'unknownCount': unknown, 'observations': observations})
    if active or unknown:
        raise QaError('registered native UI resources remain active or UNKNOWN')


def wait_owned(owned_file: Path) -> None:
    """Keep the 15s grace, then stop verified owners through the same retained handles."""
    from tests.workbench_service.native_client_qa_fixture import process_identity
    import win32api
    import win32event
    import time
    from tools.three_qa import QaError, write_json
    observations = []
    with ExitStack() as stack:
        handles = []
        seen: set[tuple[int, str]] = set()
        for group in json.loads(owned_file.read_bytes()):
            for expected in group['identities']:
                if expected.get('state') == 'absent_before_handle_open':
                    continue
                identity = (expected['pid'], str(expected['creationFileTime']))
                if identity in seen:
                    continue
                seen.add(identity)
                row = {'expected': expected, 'state': 'unknown'}
                observations.append(row)
                if expected.get('ownership') in ('external_preexisting', 'unknown'):
                    row['state'] = expected['ownership']
                    continue
                can_terminate = expected.get('ownership') in ('root', 'verified_descendant')
                try:
                    handle = stack.enter_context(closing(win32api.OpenProcess(
                        0x100000 | 0x1000 | int(can_terminate), False, expected['pid'])))
                    actual = process_identity(expected['pid'], int(handle), allow_unknown_image=True)
                except (win32api.error, OSError) as error:
                    row.update(state='absent' if getattr(error, 'winerror', None) == 87 else 'unknown', error=str(error))
                    continue
                row['actual'] = actual
                if str(actual['creationFileTime']) == str(expected['creationFileTime']):
                    handles.append((handle, row, can_terminate))
                else:
                    row['state'] = 'reused_foreign_not_touched'
        deadline = time.monotonic() + 15
        for first in range(0, len(handles), 64):
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            batch = handles[first:first + 64]
            try:
                result = win32event.WaitForMultipleObjects([h for h, _, _ in batch], True, remaining)
                for _, row, _ in batch:
                    row['graceWaitResult'] = result
                    if result not in (win32event.WAIT_OBJECT_0, 258):
                        row['waitError'] = 'unexpected grace wait result: ' + str(result)
            except (win32api.error, OSError) as error:
                for _, row, _ in batch:
                    row['waitError'] = str(error)
        terminating = []
        for handle, row, can_terminate in handles:
            if 'waitError' in row:
                continue
            if win32event.WaitForSingleObject(handle, 0) == win32event.WAIT_OBJECT_0:
                row['state'] = 'owned_exited_handle'
            elif can_terminate:
                try:
                    win32api.TerminateProcess(handle, 73)
                    row['terminationRequested'] = True
                except (win32api.error, OSError) as error:
                    row['terminationError'] = str(error)
                terminating.append((handle, row))
            else:
                row['state'] = 'active_owned'
        deadline = time.monotonic() + 5
        for handle, row in terminating:
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            row['state'] = ('terminated_owned' if win32event.WaitForSingleObject(handle, remaining) == win32event.WAIT_OBJECT_0
                            else 'active_owned')
        active = [r['expected'] for r in observations if r['state'] == 'active_owned']
        unknown = [r['expected'] for r in observations if r['state'] == 'unknown']
        write_json(owned_file.with_name('owned-wait.json'), {'confirmed': not active and not unknown,
            'graceMs': 15000, 'terminationWaitMs': 5000, 'activeIdentities': active,
            'unknownIdentities': unknown, 'observations': observations})
        if active or unknown:
            raise QaError('owned shutdown active verified identities / UNKNOWN: ' +
                          json.dumps({'active': active, 'unknown': unknown}))


def execute(runner: Runner, task: int, case: str) -> None:
    """Run the actual delivered browser test under the unmodified global pre/postflight."""
    from tools import three_qa as qa
    if task == 15 and 'uiBuildRoot' not in runner.context.get('task14_15', {}):
        raise qa.QaError('Task15 requires a fresh registered uiBuildRoot; historical build fallback prohibited')
    owner = (qa.owned_path(runner.root / '.omo/build', Path(runner.context['task14_15']['uiBuildRoot']))
        if task in (14, 15) and 'uiBuildRoot' in runner.context.get('task14_15', {})
        else runner.root / '.omo/build/resume-20261101T051725Z/task-14-15-ui-integration')
    counts = runner.directory / 'node-assertions'
    counts.mkdir()
    diagnostic = runner.context.get('task14_15', {})
    variant = diagnostic.get('diagnosticVariant', 'A')
    if variant not in ('A', 'B') or (variant == 'B' and (task != 15 or case != 'happy' or diagnostic.get('timingDiagnostic') is not True)):
        raise qa.QaError('Only the preregistered Task15 happy timing variant B is supported')
    if variant == 'B':
        module = diagnostic['deferredObserverModule']
        qa.require_file(module)
        if Path(module['path']).resolve() != (runner.root / 'workbench/tests/native-observer-capture.mjs').resolve():
            raise qa.QaError('Shipping observer must bind the repository helper; historical diagnostic helpers are immutable controls only')
        runner.environment.update(TASK15_DEFERRED_OBSERVER_MODULE=module['path'], TASK15_DEFERRED_OBSERVER_SHA256=module['sha256'])
    runner.environment.update(VEHICLE_WORKER_BINARY=runner.native('vehicle_workbench_worker'),
        TASK15_DIAGNOSTIC_VARIANT=variant,
        TASK15_TIMING='1' if task == 15 and runner.context.get('task14_15', {}).get('timingDiagnostic') is True else '0',
        THREE_QA_NODE_ASSERTIONS=str(counts), THREE_QA_CASE=case, THREE_QA_TASK=str(task),
        TASK14_15_ROOT=str(runner.root), TASK14_15_BUILD=str(owner), TASK14_15_EVIDENCE=str(runner.directory),
        TASK14_15_NATIVE_BINDING=runner.context['native']['receipt']['path'],
        TASK14_OPENED_AT=runner.context.get('firstClock', ''),
        TASK14_DEADLINE=runner.context.get('deadline', ''),
        TASK15_OPENED_AT=runner.context.get('firstClock', '2026-11-02T08:21:37.711Z'),
        TASK15_DEADLINE=runner.context.get('deadline', '2026-11-02T12:21:37.711Z'))
    raw = runner.command([runner.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
        '--test', '--test-reporter=tap', 'workbench/tests/native-ui-integration.browser.test.mjs'], timeout=600)
    runner.report['tests'].append(qa.node_acceptance(raw.decode('utf-8'), counts))
    runner.check('exact delivered main scenario', [r['name'] for r in qa.tap_tests(raw.decode('utf-8'))],
        [f'task{task} {case} actual default native main'])
    latest = json.loads((runner.directory / 'browser-latest.json').read_bytes())
    directory = qa.owned_path(runner.directory, Path(latest['out']))
    result = json.loads((directory / 'result.json').read_bytes())
    runner.extra_artifact_roots.append(qa.owned_path(owner, Path(result['build'])))
    runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', '-m', 'tools.three_qa_native_ui',
        '--audit', result['store'], str(directory / 'views.json'), str(directory / 'native.audit.json')])
    runner.report['tests'].extend(acceptance(directory, task, case))
    images = json.loads((directory / 'images.json').read_bytes())
    screenshot = {'path': str(qa.owned_path(directory, Path(images[0]['path']))),
        'sha256': images[0]['sha256'], 'bytes': images[0]['bytes']}
    runner.report.update(ui=True, screenshot=screenshot,
        screenshotChecks=len(images), behaviorAssertions=result['behaviorAssertions'], scientificValidation='unvalidated')
    runner.report['cleanup']['nativeUi'] = json.loads((directory / 'cleanup.json').read_bytes())


if __name__ == '__main__':
    match sys.argv[1:]:
        case ['--audit', store, views, output]:
            audit(Path(store).resolve(), Path(views).resolve(), Path(output).resolve())
        case ['--wait-owned', owned]:
            wait_owned(Path(owned).resolve())
        case ['--cleanup', owned, output]:
            cleanup(Path(owned).resolve(), Path(output).resolve())
        case _:
            raise SystemExit('Expected --audit STORE VIEWS OUTPUT, --wait-owned OWNED, or --cleanup OWNED OUTPUT')
