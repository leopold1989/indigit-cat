import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from collections.abc import Callable

from .candidate import Candidate, ROOT
from .contracts import Document, canonical
from .errors import LabError
from .files import seal, sha256
from .guard_wire import digest
from .model_wire import parse_wire, receipt as conversion_receipt
from .native_process import run_managed
from .sources import approved_catalog
from .store import Lease, Store


def execute(store: Store, lease: Lease, context: Document, quota: int, folder: Path,
            prompt: bytes, *, intent_id: str, tick: Callable[[], None], preflight: str | None = None):
    from .current_routes import require_live_routes
    require_live_routes()
    data = context.data()
    ledger_stage = ('preflight/' + preflight + '/' if preflight else '') + data['stage']
    if sha256(store.path.parent / 'candidate.json') != Candidate.capture().digest:
        raise LabError('identity_mismatch', 'production candidate changed after campaign freeze')
    call_id = store.dispatch(data['campaignId'], lease, data['batchNo'], data['role'], ledger_stage, digest(prompt), intent_id)
    result_path = folder / 'call-result.json'
    if not result_path.exists():
        candidate = json.loads((store.path.parent / 'candidate.json').read_bytes())
        spec = {'store': str(store.path), 'lease': asdict(lease), 'callId': call_id, 'campaign': data['campaignId'],
            'role': data['role'], 'stage': data['stage'], 'ledgerStage': ledger_stage, 'batchNo': data['batchNo'],
            'quota': quota, 'promptHex': prompt.hex(), 'bundleHash': data.get('inputBundleHash'),
            'candidateId': digest(canonical(candidate)), 'output': str(folder)}
        seal(folder / 'live-spec.json', canonical(spec))
        bootstrap = f"import runpy,sys;sys.path.insert(0,{str(ROOT)!r});runpy.run_module('tools.mcp_lab.live_worker',run_name='__main__')"

        def created(identity):
            with store.connect(transaction=True) as db:
                store._fence(db, lease, time.time())
                store._event(db, call_id, 'live_guard_root', identity)

        cleanup_started = None

        def monitor():
            nonlocal cleanup_started
            try:
                tick()
            except LabError as error:
                with store.connect() as db:
                    state = db.execute('SELECT state FROM model_calls WHERE callId=?', (call_id,)).fetchone()[0]
                if error.code != 'paused' or state not in {'settled', 'unknown'}:
                    raise
                cleanup_started = cleanup_started or time.monotonic()
                if time.monotonic() - cleanup_started > 5:
                    raise
                store.heartbeat(lease)

        try:
            run_managed([sys.executable, '-c', bootstrap, str(folder / 'live-spec.json')], folder, 'live-root',
                        created, monitor, wall_s=295, campaign_root=store.path.parent)
        except LabError:
            if not result_path.exists():
                store.settle(call_id, lease, digest(canonical({'callId': call_id, 'rootIncomplete': True})), None,
                             'managed guard root interrupted before a complete canonical outcome')
            raise
    if not result_path.exists():
        store.settle(call_id, lease, digest(canonical({'callId': call_id, 'resultMissing': True})), None,
                     'managed guard result unavailable')
        raise LabError('billing_unknown', 'production guard result missing; call cannot be repeated')
    result = json.loads(result_path.read_bytes())
    root = json.loads((folder / 'live-root.process.json').read_bytes())
    if not root['complete'] or root['activeAfterCleanup'] != 0 or not result.get('roleDirectoryRemoved'):
        raise LabError('process_exit_unconfirmed', 'production guard root or role cleanup failed')
    if result['callId'] != call_id or not result.get('success'):
        error = result.get('error', {})
        raise LabError(error.get('code', 'billing_unknown'), error.get('message', 'production response not accepted'))
    raw = (folder / 'native/response.txt').read_bytes()
    converted = parse_wire(raw, campaign_id=data['campaignId'], batch_no=data['batchNo'], role=data['role'],
        stage=data['stage'], quota=quota, bundle_hash=data.get('inputBundleHash'), catalog=approved_catalog(store))
    response = converted.document
    if (digest(raw) != result['responseSha256'] or response.data() != result['response'] or
            conversion_receipt(converted, data['stage'], quota, call_id=call_id,
                source_binding=sha256(store.path.parent / 'candidate.json')) != result['wireConversion']):
        raise LabError('artifact_corrupt', 'production response differs from sealed worker output')
    return response, raw, result
