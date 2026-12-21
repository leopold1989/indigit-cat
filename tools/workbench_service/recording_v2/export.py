"""Actor-only numeric export stages native rows and requires native final manifest bytes."""
from __future__ import annotations
from contextlib import closing
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
import hashlib
import os
from pathlib import Path
import sqlite3
from uuid import uuid4
from .ledger import Ledger
from .manifest import closed_manifest
from .wire import Json, PAGE, Rejected, closed, decode, digest, encode, integer, text, storage_bytes


@dataclass(frozen=True, slots=True)
class Expected:
    generation: int
    accepted: int
    command: int
    journal: str


@dataclass(frozen=True, slots=True)
class Intent:
    run: str
    side: str
    expected: Expected
    export_id: str | None = None


@dataclass(frozen=True, slots=True)
class Staged:
    run: str
    generation: int
    side: str
    directory: Path
    boundary_raw: bytes
    template: bytes
    csv_sha256: str
    csv_bytes: int
    rows: int
    check: Callable[[], None]
    progress: Callable[[], None]


def offline_check() -> None:
    """Offline tests only; RecordingBridge always supplies the worker's frozen check."""


def boundary(ledger: Ledger, run: str, generation: int) -> tuple[bytes, dict[str, Json]]:
    with closing(sqlite3.connect(ledger.path)) as db:
        row = db.execute('SELECT raw FROM boundaries WHERE run=? AND generation=?', (run, generation)).fetchone()
    if row is None:
        raise Rejected('missing-live-actor-boundary')
    return row[0], closed(decode(row[0]), 'generation acceptedStep committedStep confirmedStep lastCommandSequence journalSha256 status error pending resetPending')


def stage(ledger: Ledger, intent: Intent, check: Callable[[], None] = offline_check, *,
          progress: Callable[[], None] | None = None) -> Staged:
    check()
    check_progress = check if progress is None else progress
    run, side, expected = intent.run, intent.side, intent.expected
    if side not in ('A', 'B'):
        raise Rejected('unsupported-side')
    raw, state = boundary(ledger, run, expected.generation)
    for key in ['generation', 'acceptedStep', 'committedStep', 'confirmedStep', 'lastCommandSequence']:
        integer(state[key])
    if type(state['resetPending']) is not bool:
        raise Rejected('reset-pending-type')
    if state['error'] is not None and not isinstance(state['error'], str):
        raise Rejected('error-type')
    if (state['generation'] != expected.generation or state['acceptedStep'] != expected.accepted
            or state['lastCommandSequence'] != expected.command or state['journalSha256'] != expected.journal
            or state['committedStep'] != expected.accepted or state['confirmedStep'] != expected.accepted
            or state['pending'] is not None or state['resetPending'] or state['error'] not in (None, '')
            or state['status'] not in ('ready', 'paused', 'completed')):
        raise Rejected('stale-pending-failed-or-unstable')
    with closing(sqlite3.connect(ledger.path)) as db:
        row = db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (run, expected.generation)).fetchone()
        ack_row = db.execute('SELECT ACK FROM batches WHERE run=? AND generation=? ORDER BY first DESC LIMIT 1', (run, expected.generation)).fetchone()
    if ack_row is None or decode(ack_row[0])['journalSha256'] != state['journalSha256']:
        raise Rejected('current-journal-drift')
    if row is None or ledger.origin(run, expected.generation, 'input.json').read_bytes() != row[0]:
        raise Rejected('frozen-input-drift')
    request = decode(row[0])
    if not isinstance(request, dict) or not isinstance(request['timing'], dict) or not isinstance(request['resources'], dict):
        raise Rejected('frozen-input')
    duration, step = request['timing']['durationS'], request['timing']['stepS']
    if not isinstance(duration, dict) or not isinstance(step, dict):
        raise Rejected('frozen-timing')
    last = int((Decimal(str(duration['value'])) / Decimal(str(step['value']))).to_integral_value(rounding=ROUND_CEILING))
    if state['status'] == 'completed' and expected.accepted != last:
        raise Rejected('incomplete-completed-prefix')
    budget = integer(request['resources']['packageBytes'])
    if not 0 < budget <= 2147483648:
        raise Rejected('frozen-package-budget')
    export_id = intent.export_id or uuid4().hex
    if len(export_id) != 32 or any(c not in '0123456789abcdef' for c in export_id):
        raise Rejected('export-id')
    directory = ledger.directory / 'export-staging' / export_id
    directory.mkdir(parents=True)
    target = directory / (side + '.csv.partial')
    count, size, sha, reference, last_item = 0, 0, hashlib.sha256(), None, None
    pending = bytearray()
    try:
        with target.open('xb', buffering=0) as stream, closing(ledger.originals(run, expected.generation)) as items:
            def append_pending() -> None:
                nonlocal size
                check_progress()
                # Include previous unbuffered appends and outside writes in this charge.
                if storage_bytes(ledger.budget_root, ledger.public_store) + len(pending) > budget:
                    raise Rejected('package-budget')
                if stream.write(pending) != len(pending):
                    raise Rejected('short-csv-write')
                size += len(pending)
                sha.update(pending)
                pending.clear()

            for item in items:
                check_progress()
                actual = next((s for s in item.sides if s.side_id == side), None)
                if actual is None:
                    raise Rejected('unsupported-side')
                manifest = decode(actual.manifest)
                if not isinstance(manifest, dict):
                    raise Rejected('manifest')
                if manifest['model'] == 'dynamic' and (state['status'] != 'completed' or expected.accepted != last or side != 'A'):
                    raise Rejected('dynamic-completed-only')
                if not actual.qt_status_supported:
                    raise Rejected('qt-pre-pause-accepted-status-missing-no-inference')
                chunks = actual.rows
                if reference is None:
                    reference = actual
                    chunks = (actual.header,) + chunks
                elif actual.header != reference.header or actual.columns != reference.columns or actual.metadata != reference.metadata:
                    raise Rejected('header-schema-source-unit-frame-point-drift')
                for chunk in chunks:
                    check_progress()
                    pending.extend(chunk)
                    if len(pending) >= PAGE:
                        append_pending()
                count += item.count
                last_item = actual
            if pending:
                append_pending()
            stream.flush()
            os.fsync(stream.fileno())
            if count != expected.accepted + 1 or last_item is None:
                raise Rejected('row-prefix')
    except (OSError, Rejected):
        target.unlink(missing_ok=True)
        directory.rmdir()
        raise
    return Staged(run, expected.generation, side, directory, raw, last_item.manifest, sha.hexdigest(), size, count,
                  check, check_progress)


def publish(ledger: Ledger, staged: Staged, native_manifest: bytes) -> Path:
    """native_manifest is the actor's original finalized pipe bytes, never HTTP data."""
    staged.check()
    current_raw, state = boundary(ledger, staged.run, staged.generation)
    if current_raw != staged.boundary_raw:
        raise Rejected('state-drift-during-finalization')
    with closing(ledger.originals(staged.run, staged.generation)) as items:
        for _ in items:
            staged.progress()
    value, template = decode(native_manifest), decode(staged.template)
    if not isinstance(value, dict) or not isinstance(template, dict):
        raise Rejected('native-manifest')
    closed_manifest(value, {'modelVersion': template['model_version']})
    template.update(csv_file=staged.side + '.csv', csv_bytes=staged.csv_bytes, csv_sha256=staged.csv_sha256)
    if template['model'] == 'dynamic':
        template['csv_rows'] = staged.rows
    else:
        prior_events, events = template['events'], value['events']
        if not isinstance(prior_events, list) or not isinstance(events, list) or events[:len(prior_events)] != prior_events:
            raise Rejected('native-audit-prefix-drift')
        for event in events[len(prior_events):]:
            if event['accepted_step'] != state['acceptedStep'] or event['command'] not in ('Start', 'Pause'):
                raise Rejected('native-audit-post-prefix-boundary')
        template['events'] = events
    if encode(value) != encode(template):
        raise Rejected('native-manifest-byte-type-identity')
    source = staged.directory / (staged.side + '.csv.partial')
    sha = hashlib.sha256()
    with source.open('rb') as stream:
        while chunk := stream.read(PAGE):
            staged.progress()
            sha.update(chunk)
    if source.stat().st_size != staged.csv_bytes or sha.hexdigest() != staged.csv_sha256:
        raise Rejected('staged-byte-tamper')
    manifest_path = staged.directory / (staged.side + '.csv.manifest.json')
    final = staged.directory / (staged.side + '.csv')
    manifest_partial = staged.directory / 'manifest.partial'
    origin = staged.directory / 'manifest.native-source'
    receipt = {'format': 'qt-csv-export-receipt-1', 'runId': staged.run, 'generation': staged.generation,
               'sideId': staged.side, 'csvSha256': staged.csv_sha256, 'csvBytes': staged.csv_bytes,
               'manifestSha256': digest(native_manifest), 'rows': staged.rows,
               'completeness': 'complete' if state['status'] == 'completed' else 'partial',
               'scientificStatus': 'unvalidated', 'boundarySha256': digest(staged.boundary_raw),
               'journalSha256': state['journalSha256'], 'provenance': ledger.provenance(staged.run, staged.generation)}
    with closing(sqlite3.connect(ledger.path)) as db:
        request = decode(db.execute('SELECT raw FROM inputs WHERE run=? AND generation=?', (staged.run, staged.generation)).fetchone()[0])
    budget = integer(request['resources']['packageBytes'])
    receipt_raw = encode(receipt)
    if origin.exists() and origin.read_bytes() != native_manifest:
        raise Rejected('native-manifest-origin-drift')
    staged.progress()
    used = storage_bytes(ledger.budget_root, ledger.public_store)
    if used + 2 * len(native_manifest) + len(receipt_raw) > budget:
        raise Rejected('publication-package-budget')
    with origin.open('xb') as stream:
        stream.write(native_manifest)
        stream.flush()
        os.fsync(stream.fileno())
    with manifest_partial.open('xb') as stream:
        stream.write(native_manifest)
        stream.flush()
        os.fsync(stream.fileno())
    staged.check()
    os.rename(source, final)
    os.rename(manifest_partial, manifest_path)
    target = staged.directory / 'export-receipt.json'
    with target.open('xb') as stream:
        stream.write(receipt_raw)
        stream.flush()
        os.fsync(stream.fileno())
    staged.check()
    if boundary(ledger, staged.run, staged.generation)[0] != staged.boundary_raw:
        raise Rejected('state-drift-before-publication')
    published = ledger.directory / 'exports' / staged.directory.name
    published.parent.mkdir(exist_ok=True)
    os.rename(staged.directory, published)  # One same-volume directory commit publishes the file set.
    return published / target.name
