"""Task14/15 actual-main adapter and independent multi-generation journal audit."""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
# Run: fixed Python -X utf8 -B -m tools.three_qa_native_ui --audit STORE VIEWS OUTPUT
from __future__ import annotations

from contextlib import closing, ExitStack
import json
from pathlib import Path
import sqlite3
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tools.three_qa import Runner, TestObservation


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
            try:
                actual = observe(expected['pid'])
            except win32api.error as error:
                if error.winerror != 87:
                    raise
                observations.append({'expected': expected, 'state': 'absent'})
            else:
                same_generation = str(actual['creationFileTime']) == str(expected['creationFileTime'])
                exited = actual.get('imageProcessExitConfirmed') is True
                observations.append({'expected': expected, 'actual': actual,
                    'state': 'owned_exited_handle' if same_generation and exited else 'active_owned' if same_generation else 'reused_foreign_not_touched'})
    active = sum(row['state'] == 'active_owned' for row in observations)
    write_json(output, {'confirmed': active == 0, 'activeOwnedCount': active, 'observations': observations})
    if active:
        raise QaError('registered native UI resources remain active')


def wait_owned(owned_file: Path) -> None:
    """Wait on handles for registered generations; never act on reused or foreign PIDs."""
    from tests.workbench_service.native_client_qa_fixture import process_identity
    import win32api
    import win32event
    import time
    from tools.three_qa import QaError
    with ExitStack() as stack:
        handles = []
        for group in json.loads(owned_file.read_bytes()):
            for expected in group['identities']:
                if expected.get('state') == 'absent_before_handle_open':
                    continue
                try:
                    handle = stack.enter_context(closing(win32api.OpenProcess(0x100000 | 0x1000, False, expected['pid'])))
                except win32api.error as error:
                    if error.winerror != 87:
                        raise
                    continue
                actual = process_identity(expected['pid'], int(handle), allow_unknown_image=True)
                if str(actual['creationFileTime']) == str(expected['creationFileTime']):
                    handles.append(handle)
        deadline = time.monotonic() + 15
        for first in range(0, len(handles), 64):
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            if win32event.WaitForMultipleObjects(handles[first:first + 64], True, remaining) != win32event.WAIT_OBJECT_0:
                raise QaError('registered process generation did not exit within the owned shutdown wait')


def execute(runner: Runner, task: int, case: str) -> None:
    """Run the actual delivered browser test under the unmodified global pre/postflight."""
    from tools import three_qa as qa
    owner = (qa.owned_path(runner.root / '.omo/build', Path(runner.context['task14_15']['uiBuildRoot']))
        if task == 14 and 'uiBuildRoot' in runner.context.get('task14_15', {})
        else runner.root / '.omo/build/resume-20261101T051725Z/task-14-15-ui-integration')
    counts = runner.directory / 'node-assertions'
    counts.mkdir()
    runner.environment.update(VEHICLE_WORKER_BINARY=runner.native('vehicle_workbench_worker'),
        THREE_QA_NODE_ASSERTIONS=str(counts), THREE_QA_CASE=case, THREE_QA_TASK=str(task),
        TASK14_15_ROOT=str(runner.root), TASK14_15_BUILD=str(owner), TASK14_15_EVIDENCE=str(runner.directory),
        TASK14_15_NATIVE_BINDING=runner.context['native']['receipt']['path'])
    raw = runner.command([runner.context['tools']['node']['path'], '--import', './workbench/tests/browser-driver.mjs',
        '--test', '--test-reporter=tap', 'workbench/tests/native-ui-integration.browser.test.mjs'], timeout=240)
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
