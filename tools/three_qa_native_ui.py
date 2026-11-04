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
import math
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

TASK15_NODE_HEAP_MIB = 16384


def browser_json_numbers(value):
    """Project JSON numbers to the binary64 representation actually decoded by the browser."""
    from tools import three_qa as qa

    if type(value) in (int, float):
        try:
            number = float(value)
        except OverflowError as error:
            raise qa.QaError('Observer JSON number exceeds finite binary64') from error
        if not math.isfinite(number):
            raise qa.QaError('Observer JSON number exceeds finite binary64')
        return number
    if isinstance(value, dict):
        return {key: browser_json_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [browser_json_numbers(item) for item in value]
    return value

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


def audit(store: Path, views_file: Path, output: Path, *, task15: bool = False) -> None:
    """Compare browser prefixes with exact native P, separate ACK and each SQLite generation."""
    from tools.workbench_service.contracts import digest, parse
    from tools.workbench_service.store import Store
    from tools.three_qa import QaError, write_json
    views = json.loads(views_file.read_bytes())
    checks, artifacts, sample_authority = [], [], {}

    def check(name: str, observed, expected) -> None:
        passed = observed == expected
        captured = {'sha256': digest(observed), 'bytes': len(observed)} if isinstance(observed, bytes) else observed
        authority = {'sha256': digest(expected), 'bytes': len(expected)} if isinstance(expected, bytes) else expected
        checks.append({'name': name, 'observed': captured, 'expected': authority, 'passed': passed})
        if not passed:
            write_json(output, {'runIds': run_ids, 'assertions': checks, 'incomplete': True, 'failed': name})
            raise QaError('native UI journal mismatch: ' + name)

    run_ids = sorted({entry['view']['job']['runId'] for entry in views})
    check('actual observed native runs', bool(run_ids), True)
    with closing(sqlite3.connect((store / 'workbench-records-v1.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        check('SQLite integrity', db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        for run_id in run_ids:
            if task15:
                destination = output.parent / 'native-originals' / run_id
                destination.mkdir(parents=True, exist_ok=False)
                for name in ('stdin.ndjson', 'stdout.ndjson', 'store-ack.ndjson'):
                    source = store / run_id / 'native' / name
                    raw = source.read_bytes()
                    check(run_id + ' nonempty original ' + name, bool(raw), True)
                    saved = destination / name
                    saved.write_bytes(raw)
                    artifacts.append({'path': str(saved), 'source': str(source), 'sha256': digest(raw), 'bytes': len(raw)})
            wire_raw = (store / run_id / 'native/stdout.ndjson').read_bytes().splitlines(keepends=True)
            wire = [json.loads(raw) for raw in wire_raw]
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
                if task15:
                    private_path = store / run_id / 'recording-v2/recording-v2.sqlite3'
                    check(prefix + ' v2 original supplement ledger exists', private_path.is_file(), True)
                    with closing(sqlite3.connect(private_path.as_uri() + '?mode=ro', uri=True)) as private:
                        private.row_factory = sqlite3.Row
                        check(prefix + ' v2 schema', private.execute('PRAGMA user_version').fetchone()[0], 3)
                        check(prefix + ' private SQLite integrity', private.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                        original_input = private.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (run_id, number)).fetchone()
                        check(prefix + ' exact public/private frozen input', original_input['raw'], generation['raw'])
                        check(prefix + ' retained private frozen input', (private_path.parent / run_id / str(number) / 'input.json').read_bytes(), generation['raw'])
                        retained = private.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run_id, number)).fetchall()
                        check(prefix + ' v2 batch count', len(retained), len(rows))
                        from tools.workbench_service.recording_v2.supplement import parse as supplement
                        from tools.workbench_service.recording_v2.wire import Scope, reassemble
                        for public, original in zip(rows, retained, strict=True):
                            check(prefix + ' exact v2 P', original['P'], public['payload'])
                            check(prefix + ' exact v2 B', original['B'], public['raw'])
                            check(prefix + ' exact v2 ACK', original['ACK'], public['ack'])
                            check(prefix + ' v2 native confirmation', original['confirmed'], 1)
                            scope = Scope(**json.loads(original['scope']))
                            supplement(original['S'], original['P'], scope)
                            native_frames = [(raw, value) for raw, value in zip(wire_raw, wire, strict=True)
                                if value.get('generation') == number]
                            batch_frames = [raw for raw, value in native_frames if value['kind'] == 'batch' and value['batchSequence'] == scope.batch]
                            ack_frames = [raw for raw, value in native_frames if value['kind'] == 'ack' and value['acknowledgedBatch'] == scope.batch]
                            check(prefix + ' one original native B frame', len(batch_frames), 1)
                            check(prefix + ' exact original native B frame', batch_frames[0], original['NB'])
                            check(prefix + ' one original native ACK frame', len(ack_frames), 1)
                            check(prefix + ' exact original native ACK frame', ack_frames[0], original['NACK'])
                            pages = [raw for raw, value in native_frames if value['kind'] == 'recording' and value['batchSequence'] == scope.batch]
                            check(prefix + ' original S reconstructed from native pages', reassemble(pages, scope), original['S'])
                            native_ack = json.loads(original['NACK'])
                            check(prefix + ' native ACK binds original S', native_ack['recordingSha256'], digest(original['S']))
                            original_root = private_path.parent / run_id / str(number)
                            for label in ('B', 'P', 'S', 'ACK', 'NB', 'NACK'):
                                check(prefix + ' retained original ' + label, (original_root / (str(scope.batch) + '.' + label)).read_bytes(), original[label])
                check(prefix + ' final journal digest', generation['journal'], journal)
                check(prefix + ' gapless samples', [s['acceptedStep'] for s in samples], list(range(generation['committed'] + 1)))
                for sample in samples:
                    sample_authority[(run_id, number, sample['acceptedStep'])] = sample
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
        if task15:
            check('exact application journal inventory', sorted(row[0] for row in db.execute('SELECT id FROM application_jobs')), run_ids)
            history = json.loads((output.parent / 'cadence611.accepted-history.json').read_bytes())
            key, distinct = history['key'], {'A': set(), 'B': set()}
            check('accepted-observation capture complete', history['incomplete'], None)
            for entry in history['entries']:
                authority = sample_authority[(entry['runId'], entry['generation'], entry['step'])]
                check('actual observation model', entry['model'], authority['model'])
                check('actual observation side inventory', [s['id'] for s in entry['sides']], [s['id'] for s in authority['sides']])
                for side in entry['sides']:
                    original = next(s for s in authority['sides'] if s['id'] == side['id'])
                    check('actual observation exact SI motion', side['motion'], original['motion'])
                    check('actual observation powertrain', side['powertrain'], original['powertrain'])
                    if side['heat'] is not None:
                        extended = original['extended']
                        check('actual observation front tire K', side['heat']['frontK'], extended['axles'][0]['tireTemperatureK'])
                        check('actual observation rear tire K', side['heat']['rearK'], extended['axles'][1]['tireTemperatureK'])
                        check('actual observation engine K', side['heat']['engineK'], extended['engineTemperatureK'])
                    if (entry['runId'], entry['generation']) == (key['runId'], key['generation']):
                        distinct[side['id']].add(side['motion']['timeS'])
            for side in ('A', 'B'):
                check('611 actual native-correlated observations/' + side, len(distinct[side]) >= 611, True)
            downloads_path = output.parent / 'downloads.json'
            downloads = json.loads(downloads_path.read_bytes())
            check('actual Paused/Completed export intents', len(downloads), 3)
            check('nine actual distinct Browser download events', len({file['browserEvent']['guid'] for export in downloads for file in export['files']}), 9)
            for exported in downloads:
                receipt = exported['receipt']
                indexed = db.execute('SELECT receipt FROM recording_exports WHERE run=? AND id=?', (receipt['runId'], receipt['exportId'])).fetchone()
                check('actual export receipt indexed', json.loads(indexed['receipt']), receipt)
                native_dir = store / receipt['runId'] / 'recording-v2/exports' / receipt['exportId']
                names = {'csv': receipt['sideId'] + '.csv', 'manifest': receipt['sideId'] + '.csv.manifest.json', 'receipt': 'export-receipt.json'}
                check('three actual download files', len(exported['files']), 3)
                check('CSV/manifest/receipt types per export', sorted(file['descriptor']['artifactId'].rsplit('_', 1)[-1] for file in exported['files']), ['csv', 'manifest', 'receipt'])
                native_receipt = json.loads((native_dir / names['receipt']).read_bytes())
                intent = db.execute('SELECT boundary FROM recording_export_intents WHERE id=?', (receipt['exportId'],)).fetchone()
                check('export private/public boundary bytes', digest(intent['boundary']), receipt['boundarySha256'])
                for field in ('runId', 'generation', 'sideId', 'journalSha256', 'boundarySha256', 'completeness'):
                    check('independent native export field ' + field, native_receipt[field], receipt[field])
                check('native exported row count', native_receipt['rows'], receipt['acceptedStep'] + 1)
                for file in exported['files']:
                    descriptor = file['descriptor']; label = descriptor['artifactId'].rsplit('_', 1)[-1]
                    original = (native_dir / names[label]).read_bytes()
                    check('actual saved download/native original bytes ' + descriptor['artifactId'], Path(file['savedPath']).read_bytes(), original)
                    check('actual independent API/native original bytes ' + descriptor['artifactId'], Path(file['independentPath']).read_bytes(), original)
                    check('actual native export digest ' + descriptor['artifactId'], digest(original), descriptor['sha256'])
                    check('actual native export length ' + descriptor['artifactId'], len(original), descriptor['bytes'])
                    check('actual completed download event ' + descriptor['artifactId'], file['progress']['state'], 'completed')
                    check('actual saved-file hash recorded ' + descriptor['artifactId'], file['savedSha256'], digest(original))
                    check('actual saved-file length recorded ' + descriptor['artifactId'], file['savedBytes'], len(original))
                check('original native manifest bytes', (native_dir / names['manifest']).read_bytes(), (native_dir / 'manifest.native-source').read_bytes())
    write_json(output, {'runIds': run_ids, 'assertions': checks, 'artifacts': artifacts, 'incomplete': False, 'task15': task15,
        'scope': 'Task15 original P/B/ACK/S/export and public/private SQLite' if task15 else 'Task14 original P/B/ACK/public SQLite',
        'scientificStatus': 'unvalidated'})


def verify_domain_artifacts(scope: JsonObject, bundle: JsonObject) -> None:
    """Bind every domain slot to its actual row artifact and measured boundary."""
    from tools.three_qa import QaError
    rows = {row['id']: row for row in scope['rows']}
    slots, checks, documents = bundle['slots'], bundle['checks'], bundle['documents']
    expected = {(row['id'], domain) for row in scope['rows'] for domain in ['happy', *row['rejectionDomains']]}
    if len(slots) != 533 or {(s['id'], s['domain']) for s in slots} != expected:
        raise QaError('Domain content requires exact original533 keys')
    for slot in slots:
        document, row_id = documents[slot['artifact']['path']], slot['id']
        if slot['domain'] == 'happy':
            content = dict(document, binaryObservable=document.get('scenarios'))
            row = rows[row_id]
            if (document.get('id') != row_id or document.get('domain') != 'happy'
                    or document.get('feature') != row['feature'] or document.get('source') != row['source']
                    or sorted(s['label'] for s in document.get('scenarios', [])) != ['dynamic-bsfc', 'dynamic-rate', 'extended-ev', 'extended-ice', 'legacy-ev', 'legacy-ice']):
                raise QaError('Happy artifact is not the actual original row/model corpus')
            for scenario in document['scenarios']:
                if (scenario['observed']['id'] != row_id or len(scenario['observed']['cells']) != 2
                        or not scenario['runId'] or type(scenario['generation']) is not int or scenario['generation'] < 1
                        or type(scenario['acceptedStep']) is not int or scenario['acceptedStep'] < 0
                        or scenario['model'] != scenario['label'].split('-')[0]
                        or scenario['modelApplicable'] != ('presentation' in row['models'] or scenario['model'] in row['models'])
                        or any(cell.get('available') not in ('true', 'false') or not isinstance(cell.get('text'), str) or not cell['text'] or not isinstance(cell.get('outputs'), list) for cell in scenario['observed']['cells'])
                        or not any(name.startswith(row_id + ': ' + scenario['label'] + ' ') for name in document['assertionNames'])):
                    raise QaError('Happy row scenario boundary/assertions missing')
        elif slot['domain'] == 'model-availability':
            content = next((p for p in document.get('domains', []) if (p['id'], p['domain']) == (row_id, slot['domain'])), None)
            if document.get('id') != row_id or content is None:
                raise QaError('Model-availability artifact row mismatch')
            observed = content['binaryObservable']
            cell = observed['cell']
            if len(content['assertionNames']) != 1 or cell.get('available') != 'false' or not ('unavailable' in cell['text'] or (cell['outputs'] and all(o.get('value') == 'null' and o.get('unavailableReason') for o in cell['outputs']))):
                raise QaError('Model availability artifact contains fabricated availability')
            if observed.get('rowId') != row_id or not any(s['runId'] == observed['runId'] and s['generation'] == observed['generation'] and s['acceptedStep'] == observed['acceptedStep'] and s['observed']['id'] == row_id and observed['cell'] in s['observed']['cells'] for s in document['scenarios']):
                raise QaError('Model availability is not bound to the observed row/cell')
        else:
            content = next((p for p in document.get('rows', []) if (p['id'], p['domain']) == (row_id, slot['domain'])), None)
            if document.get('domain') != slot['domain'] or content is None or document['scenario'] != content['scenario']:
                raise QaError('Rejection artifact row/domain/scenario mismatch')
            observed = content['binaryObservable']
            before = next(p for p in document['before']['rows'] if p['id'] == row_id)
            after = next(p for p in document['after']['rows'] if p['id'] == row_id)
            required = [row_id + ': ' + slot['domain'] + ' ' + label for label in (
                'retained actual numeric/null outputs', 'frozen/read-only output cannot edit solver inputs',
                'invalid/display event retains native identity/time/sequence', 'no mutation request')]
            if (observed.get('before') != before or observed.get('after') != after
                    or observed.get('runId') != document['after']['runId'] or not observed.get('runId')
                    or observed.get('boundary') != document['after']['job'] or document['before']['job'] != document['after']['job']
                    or type(observed['boundary'].get('generation')) is not int or type(observed['boundary'].get('acceptedStep')) is not int
                    or sorted(content['assertionNames']) != sorted(required)):
                raise QaError('Rejection row boundary/required assertions mismatch')
            measurements = [([c['outputs'] for c in observed['after']['cells']], [c['outputs'] for c in observed['before']['cells']]),
                (observed['after']['editable'], 0), (document['after']['job'], document['before']['job']), (document['after']['posts'], document['before']['posts'])]
            for name, measured in zip(required, measurements, strict=True):
                check = next(c for c in checks if c['name'] == name)
                if (check.get('observed'), check.get('expected')) != measured:
                    raise QaError('Named assertion does not measure its artifact row/domain')
        if (any(content.get(key) != slot.get(key) for key in ('id', 'domain', 'scenario', 'invocation', 'binaryObservable', 'assertionNames'))
                or not content.get('scenario') or not content.get('invocation') or not slot['assertionNames']
                or (slot['domain'] != 'happy' and content.get('passed') is not True)):
            raise QaError('Ledger claim differs from actual artifact contents')
        for name in slot['assertionNames']:
            check = next((c for c in checks if c['name'] == name), None)
            if not name.startswith(row_id + ':') or check is None or check.get('passed') is not True or 'observed' not in check or 'expected' not in check or check['observed'] != check['expected']:
                raise QaError('Actual named row assertion absent or inconsistent')
            observed = next(s for s in document['scenarios'] if name.startswith(row_id + ': ' + s['label'] + ' ')) if slot['domain'] == 'happy' else slot['binaryObservable']
            expected_boundary = {'rowId': row_id, 'runId': observed['runId'], 'generation': observed.get('boundary', observed)['generation'], 'acceptedStep': observed.get('boundary', observed)['acceptedStep']}
            expected_boundary['scenario' if slot['domain'] == 'happy' else 'domain'] = observed['label'] if slot['domain'] == 'happy' else slot['domain']
            if check.get('boundary') != expected_boundary:
                raise QaError('Named assertion belongs to another observed row boundary')


def require_task15_matrix_card(card: JsonObject, root: Path) -> None:
    """Require both historical input paths in the source card, not provenance."""
    from tools import task15_scope, three_qa as qa
    if Path(card['root']).resolve() != root.resolve() or not isinstance(card.get('inputs'), list):
        raise qa.QaError('Task15 matrix source card has a foreign root or missing inputs')
    for relative in (task15_scope.ORIGINAL_SCOPE, task15_scope.ORIGINAL_INVENTORY):
        records = [row for row in card['inputs'] if isinstance(row, dict) and row.get('path') == relative.as_posix()]
        if len(records) != 1 or records[0].get('sha256') != qa.identity(root / relative)['sha256']:
            raise qa.QaError('Task15 matrix source card lacks exact input: ' + relative.as_posix())


def acceptance(directory: Path, task: int, case: str, first_clock: str | None = None) -> list[TestObservation]:
    """Require the delivered real scenario, current artifacts, cleanup and journal proof."""
    from tools import three_qa as qa
    result = json.loads((directory / 'result.json').read_bytes())
    checks = json.loads((directory / 'assertions.json').read_bytes())
    cleanup = json.loads((directory / 'cleanup.json').read_bytes())
    images = json.loads((directory / 'images.json').read_bytes())
    journal = json.loads((directory / 'native.audit.json').read_bytes())
    card = json.loads((directory / 'source-lease-bound-card.json').read_bytes())
    if task == 15:
        require_task15_matrix_card(card, qa.ROOT)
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
    if task == 15:
        scope = json.loads((qa.ROOT / '.omo/evidence/three-qt-full/core-20261102T065702Z/task-15/original-row-scope.json').read_bytes())
        expected = {(row['id'], domain) for row in scope['rows'] for domain in ['happy', *row['rejectionDomains']]}
        domains = json.loads((directory / 'domain-coverage.json').read_bytes())
        slots = domains.get('slots', [])
        if (domains.get('rows') != 157 or domains.get('rejectionDomains') != 376 or domains.get('totalSlots') != 533
                or len(slots) != 533 or {(s['id'], s['domain']) for s in slots} != expected):
            raise qa.QaError('Current shipping157/376 ledger incomplete or substituted')
        documents = {}
        for slot in slots:
            qa.owned_path(directory, Path(slot['artifact']['path']))
            qa.require_file(slot['artifact'])
            documents[slot['artifact']['path']] = json.loads(Path(slot['artifact']['path']).read_bytes())
            if (slot.get('passed') is not True or not slot.get('scenario') or not slot.get('invocation') or not slot.get('binaryObservable')
                    or not slot.get('assertionNames') or any(not name.startswith(slot['id'] + ':') or
                        not any(c['name'] == name and c['passed'] is True for c in checks) for name in slot['assertionNames'])):
                raise qa.QaError('Current shipping domain has no actual direct proof')
        verify_domain_artifacts(scope, {'slots': slots, 'checks': checks, 'documents': documents})
        shipping = json.loads((directory / 'shipping-summary.json').read_bytes())
        if (shipping.get('mode') != 'current-shipping' or shipping.get('incomplete') is not False
                or shipping.get('phase') != qa.task15_phase(first_clock)
                or shipping.get('cadenceDistinct', 0) < 611 or shipping.get('downloadFiles') != 9
                or {key: shipping.get('downloadMetric', {}).get(key) for key in ('exportIntents', 'fileTypesPerExport', 'browserDownloadEvents', 'savedFiles')} != {'exportIntents': 3, 'fileTypesPerExport': 3, 'browserDownloadEvents': 9, 'savedFiles': 9}
                or (shipping.get('applications'), shipping.get('admissions')) != (7, 9)
                or result.get('fullTask15') is not True or journal.get('task15') is not True or journal.get('incomplete') is not False):
            raise qa.QaError('Current shipping cadence/download/journal/launch evidence incomplete')
        matrix = shipping.get('matrixScenarios', [])
        expected_matrix = {(w, h, theme, zoom) for w, h in [(1366, 900), (1920, 1080)] for theme in ('light', 'dark') for zoom in (1, 2)}
        if len(matrix) != 8 or {(m['width'], m['height'], m['theme'], m['zoom']) for m in matrix} != expected_matrix:
            raise qa.QaError('Exact genuine-zoom matrix absent')
        for entry in matrix:
            base, actual, zoom = entry['base'], entry['actual'], entry['zoom']
            if (abs(actual['dpr'] / base['dpr'] - zoom) >= .02 or abs(base['width'] / actual['width'] - zoom) >= .03
                    or abs(base['height'] / actual['height'] - zoom) >= .03 or abs(actual['scale'] - 1) >= .01):
                raise qa.QaError('DPR emulation or page scale cannot prove genuine browser zoom')
        originals = json.loads((directory / 'original-response-verification.json').read_bytes())
        if not originals['verified'] or originals['verified'] != len(originals['index']) or len(originals['records']) != originals['verified']:
            raise qa.QaError('Independent original/observer response inventory incomplete')
        index = {row['id']: row for row in originals['index']}
        faults = {row['id']: row for row in originals['faults']}
        if len(index) != len(originals['index']) or len({r['shippingId'] for r in originals['records']}) != len(index):
            raise qa.QaError('Duplicate response correlation id')
        for record in originals['records']:
            original = index[record['shippingId']]
            source = directory / 'raw-proxy' / (original['id'] + '.response.bin')
            qa.require_file({'path': str(source), 'sha256': original['sha256'], 'bytes': original['bytes']})
            delivered = faults.get(original['id'], {'path': str(source), 'sha256': original['sha256'], 'bytes': original['bytes']})
            qa.owned_path(directory, Path(delivered['path']))
            qa.require_file({key: delivered[key] for key in ('path', 'bytes', 'sha256')})
            if (record.get('previewOnly') or record.get('bodyDeferred') is not False
                    or record['responseBodySha256'] != delivered['sha256'] or record['responseBodyBytes'] != delivered['bytes']
                    or browser_json_numbers(record['response']) != browser_json_numbers(json.loads(Path(delivered['path']).read_bytes()))):
                raise qa.QaError('Preview, missing or substituted original response')
        for artifact in journal['artifacts']:
            qa.owned_path(directory, Path(artifact['path']))
            qa.require_file({key: artifact[key] for key in ('path', 'bytes', 'sha256')})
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
    if task == 15 and case != qa.task15_case(runner.context):
        raise qa.QaError('Task15 execution case does not match the packet')
    if task == 15 and 'uiBuildRoot' not in runner.context.get('task14_15', {}):
        raise qa.QaError('Task15 requires a fresh registered uiBuildRoot; historical build fallback prohibited')
    owner = (qa.owned_path(runner.root / '.omo/build', Path(runner.context['task14_15']['uiBuildRoot']))
        if task in (14, 15) and 'uiBuildRoot' in runner.context.get('task14_15', {})
        else runner.root / '.omo/build/resume-20261101T051725Z/task-14-15-ui-integration')
    counts = runner.directory / 'node-assertions'
    counts.mkdir()
    diagnostic = runner.context.get('task14_15', {})
    if task == 15:
        settings = qa.current_shipping(runner.root, runner.context)
        matrices = qa.require_task15_matrix_inputs(runner.root)
        module = settings['observer']
        qa.require_file(module)
        if Path(module['path']).resolve() != (runner.root / 'workbench/tests/native-observer-capture.mjs').resolve():
            raise qa.QaError('Current registered observer helper required')
        runner.environment.update(TASK15_RUN_MODE='current-shipping', TASK15_ADAPTER_SOURCE_UNIT='0',
            THREE_QA_CONTEXT=runner.report['context']['path'], TASK15_TIMING='0',
            THREE_QA_ENTRY_ARGV=json.dumps(sys.orig_argv, ensure_ascii=False),
            TASK15_MATRIX_BINDINGS=json.dumps(list(matrices.values()), ensure_ascii=False),
            TASK15_DEFERRED_OBSERVER_MODULE=module['path'], TASK15_DEFERRED_OBSERVER_SHA256=module['sha256'])
        runner.report['task15MatrixInputs'] = matrices
        variant = 'current-shipping'
    else:
        variant = diagnostic.get('diagnosticVariant', 'A')
    if task != 15 and (variant not in ('A', 'B') or (variant == 'B' and (case != 'happy' or diagnostic.get('timingDiagnostic') is not True))):
        raise qa.QaError('Only the preregistered Task15 happy timing variant B is supported')
    if variant == 'B':
        module = diagnostic['deferredObserverModule']
        qa.require_file(module)
        if Path(module['path']).resolve() != (runner.root / 'workbench/tests/native-observer-capture.mjs').resolve():
            raise qa.QaError('Shipping observer must bind the repository helper; historical diagnostic helpers are immutable controls only')
        runner.environment.update(TASK15_DEFERRED_OBSERVER_MODULE=module['path'], TASK15_DEFERRED_OBSERVER_SHA256=module['sha256'])
    runner.environment.update(VEHICLE_WORKER_BINARY=runner.native('vehicle_workbench_worker'),
        TASK15_DIAGNOSTIC_VARIANT=variant,
        TASK15_TIMING='0' if task == 15 else '0',
        THREE_QA_NODE_ASSERTIONS=str(counts), THREE_QA_CASE=case, THREE_QA_TASK=str(task),
        TASK14_15_ROOT=str(runner.root), TASK14_15_BUILD=str(owner), TASK14_15_EVIDENCE=str(runner.directory),
        TASK14_15_NATIVE_BINDING=runner.context['native']['receipt']['path'],
        TASK14_OPENED_AT=runner.context.get('firstClock', ''),
        TASK14_DEADLINE=runner.context.get('deadline', ''),
        TASK15_OPENED_AT=runner.context['firstClock'] if task == 15 else runner.context.get('firstClock', '2026-11-02T08:21:37.711Z'),
        TASK15_DEADLINE=runner.context['deadline'] if task == 15 else runner.context.get('deadline', '2026-11-02T12:21:37.711Z'))
    if task == 15:
        marker = qa.consume_task15_lease(runner.context, runner.directory)
        runner.report['task15LeaseConsumed'] = qa.identity(marker)
        runner.environment['TASK15_LEASE_MARKER'] = str(marker)
    # EXEC-REV-009: run 9 aborted with a V8 OOM in the harness after the terminal independent read. Task15 gets
    # heap headroom on the 64 GiB reference machine and a Node diagnostic report on any fatal error (inherited by the test child).
    node_flags = [f'--max-old-space-size={TASK15_NODE_HEAP_MIB}', '--report-on-fatalerror', '--report-compact',
        f'--report-directory={runner.directory}'] if task == 15 else []
    raw = runner.command([runner.context['tools']['node']['path'], *node_flags, '--import', './workbench/tests/browser-driver.mjs',
        '--test', '--test-reporter=tap', 'workbench/tests/native-ui-integration.browser.test.mjs'],
        timeout=qa.TASK15_FROZEN_RUNTIME['outerCaseSeconds'] if task == 15 else 600,
        job_memory_bytes=qa.TASK15_FROZEN_RUNTIME['harnessJobMemoryBytes'] if task == 15 else None)
    runner.report['tests'].append(qa.node_acceptance(raw.decode('utf-8'), counts))
    runner.check('exact delivered main scenario', [r['name'] for r in qa.tap_tests(raw.decode('utf-8'))],
        [f'task{task} {case} actual default native main'])
    latest = json.loads((runner.directory / 'browser-latest.json').read_bytes())
    directory = qa.owned_path(runner.directory, Path(latest['out']))
    result = json.loads((directory / 'result.json').read_bytes())
    runner.extra_artifact_roots.append(qa.owned_path(owner, Path(result['build'])))
    runner.command([runner.context['tools']['python']['path'], '-X', 'utf8', '-B', '-m', 'tools.three_qa_native_ui',
        '--audit-shipping' if task == 15 else '--audit', result['store'], str(directory / 'views.json'), str(directory / 'native.audit.json')])
    runner.report['tests'].extend(acceptance(directory, task, case, runner.context.get('firstClock')))
    images = json.loads((directory / 'images.json').read_bytes())
    screenshot = {'path': str(qa.owned_path(directory, Path(images[0]['path']))),
        'sha256': images[0]['sha256'], 'bytes': images[0]['bytes']}
    runner.report.update(ui=True, screenshot=screenshot,
        screenshotChecks=len(images), behaviorAssertions=result['behaviorAssertions'], scientificValidation='unvalidated')
    runner.report['cleanup']['nativeUi'] = json.loads((directory / 'cleanup.json').read_bytes())


if __name__ == '__main__':
    match sys.argv[1:]:
        case ['--audit-shipping', store, views, output]:
            audit(Path(store).resolve(), Path(views).resolve(), Path(output).resolve(), task15=True)
        case ['--audit', store, views, output]:
            audit(Path(store).resolve(), Path(views).resolve(), Path(output).resolve())
        case ['--wait-owned', owned]:
            wait_owned(Path(owned).resolve())
        case ['--cleanup', owned, output]:
            cleanup(Path(owned).resolve(), Path(output).resolve())
        case _:
            raise SystemExit('Expected --audit STORE VIEWS OUTPUT, --wait-owned OWNED, or --cleanup OWNED OUTPUT')
