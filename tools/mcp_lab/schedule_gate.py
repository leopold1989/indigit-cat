import hashlib
import json
import math
import sys
import time
from pathlib import Path

from .contracts import canonical
from .errors import LabError
from .json_types import JsonObject


def _now() -> float:
    return time.time()


def stable_name(campaign_id: str) -> str:
    return f"vehicle-mcp-lab-{campaign_id}"


def _uid() -> str:
    from .store import uid
    return uid()


def _latest(store, entity: str, kind: str) -> JsonObject | None:
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type=? ORDER BY seq DESC LIMIT 1",
                         (entity, kind)).fetchone()
    return json.loads(row[0]) if row else None


def _latest_in_db(db, entity: str, kind: str) -> JsonObject | None:
    row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type=? ORDER BY seq DESC LIMIT 1",
                     (entity, kind)).fetchone()
    return json.loads(row[0]) if row else None


def _gate(store, campaign_id: str) -> JsonObject:
    return _latest(store, campaign_id, 'schedule_gate') or {'enabled': False, 'hostApplied': False,
        'requestedAction': None, 'automationId': None, 'reason': 'no local schedule gate yet'}


def _record_gate(store, campaign_id: str, body: JsonObject) -> None:
    with store.connect(transaction=True) as db:
        store._event(db, campaign_id, 'schedule_gate', body)


def _config(store) -> JsonObject:
    return json.loads((store.path.parent / 'campaign.json').read_bytes())


def _prompt(campaign_path: Path, backend: str) -> str:
    absolute = campaign_path.resolve()
    return (
        "有界定时工程运行：使用固定 Python 解释器在绝对工作目录执行 "
        f"'schedule tick --campaign {absolute} --backend {backend} --now system --json'，"
        "仅启动一个有限批次；先检查持久暂停/取消/unknown 且不自动恢复，保持第三模型禁用，"
        "报告退出原因；不改源码、不安装依赖、不派发其它代理。"
    )


def _application(campaign_id: str, interval: int, config: JsonObject, campaign_path: Path) -> JsonObject:
    backend = 'live' if config['liveEnabled'] else 'fixture'
    cwd = Path(__file__).resolve().parents[2]
    argv = [sys.executable, '-m', 'tools.mcp_lab', 'schedule', 'tick', '--campaign',
        str(campaign_path.resolve()), '--backend', backend, '--now', 'system', '--json']
    prompt = _prompt(campaign_path, backend)
    policy = {'maxBatches': config['schedule']['maxBatches'], 'maxCases': config['schedule']['maxCases'],
        'intervalMinutes': interval, 'timezone': config['schedule']['timezone'], 'thirdModelDisabled': True}
    return {'name': stable_name(campaign_id), 'kind': config['schedule']['kind'], 'destination': 'thread',
        'status': 'ACTIVE', 'intervalMinutes': interval, 'cwd': str(cwd), 'python': sys.executable,
        'argv': argv, 'prompt': prompt,
        'promptHash': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
        'policyHash': hashlib.sha256(canonical(policy)).hexdigest()}


def prepare(store, campaign_id: str, interval: int) -> JsonObject:
    if interval != 30:
        raise LabError('config_invalid', 'interval-minutes must be 30 (frozen campaign-1 schedule)')
    config = _config(store)
    if config['schedule']['kind'] != 'codex-heartbeat':
        raise LabError('config_invalid', 'schedule kind is not codex-heartbeat')
    if config['models']['audit']['enabled'] is not False:
        raise LabError('isolation_failed', 'third model must remain disabled')
    campaign_path = store.path.parent / 'campaign.json'
    application = _application(campaign_id, interval, config, campaign_path)
    generation_id, operation_id = _uid(), _uid()
    desired = {'generationId': generation_id, 'intervalMinutes': interval, 'timezone': config['schedule']['timezone'],
        'maxCases': config['schedule']['maxCases'], 'maxBatches': config['schedule']['maxBatches'],
        'promptHash': application['promptHash'], 'policyHash': application['policyHash'],
        'prompt': application['prompt'], 'cwd': application['cwd'], 'argv': application['argv'],
        'name': application['name']}
    with store.connect(transaction=True) as db:
        store._event(db, campaign_id, 'schedule_desired', desired)
        prior_epoch = _latest_in_db(db, campaign_id, 'schedule_epoch')
        if prior_epoch is None or prior_epoch['intervalMinutes'] != interval:
            store._event(db, campaign_id, 'schedule_epoch', {'epochId': _uid(), 'basisUnix': _now(),
                'intervalMinutes': interval, 'periodHash': application['policyHash'], 'reason': 'prepared'})
        automation = _latest_in_db(db, campaign_id, 'schedule_gate')
        store._event(db, campaign_id, 'schedule_gate', {'enabled': True, 'requestedAction': 'prepare',
            'hostApplied': False, 'automationId': automation['automationId'] if automation else None,
            'registered': False, 'generationId': generation_id, 'operationId': operation_id,
            'reason': 'desired registered; native registration pending'})
    return {'desired': desired, 'nativeApplication': application | {
        'generationId': generation_id, 'operationId': operation_id}, 'registered': False,
        'automationId': None, 'hostApplied': False, 'requiresHostAction': True, 'nativeAction': 'create'}


def query(store, campaign_id: str) -> JsonObject:
    gate = _gate(store, campaign_id)
    desired = _latest(store, campaign_id, 'schedule_desired')
    epoch = _latest(store, campaign_id, 'schedule_epoch')
    slots = []
    with store.connect() as db:
        for row in db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='schedule_slot_claimed' ORDER BY seq DESC",
                              (campaign_id,)):
            slots.append(json.loads(row[0]))
        status = store._campaign(db, campaign_id)
    latest_receipt = _latest(store, campaign_id, 'schedule_receipt')
    imported = bool(gate.get('receiptId'))
    basis = 'imported_host_receipt' if imported else 'fixture_receipt' if latest_receipt and latest_receipt['fixture'] else 'none'
    return {'campaignId': campaign_id, 'gate': gate, 'desired': desired, 'epoch': epoch, 'slots': slots,
        'campaignStatus': status['status'], 'nativeEvidence': {'available': imported,
            'basisType': basis, 'verified': False, 'receiptId': gate.get('receiptId'),
            'reason': 'local imported receipt only; native host state has not been independently queried'},
        'hostApplied': bool(gate.get('hostApplied')), 'registered': bool(gate.get('registered'))}


def _handoff(store, campaign_id: str, action: str, enabled: bool, *, extra: JsonObject | None = None) -> JsonObject:
    with store.connect(transaction=True) as db:
        gate = _latest_in_db(db, campaign_id, 'schedule_gate') or {}
        gate = {**gate, 'enabled': enabled, 'requestedAction': action, 'hostApplied': False,
            'operationId': _uid(), 'receiptAccepted': False,
            'reason': f'local schedule gate {action} requested; native action pending'}
        if action == 'uninstall':
            gate['uninstalled'] = True
        if extra:
            gate = {**gate, **extra}
        store._event(db, campaign_id, 'schedule_gate', gate)
    return {'gate': gate, 'hostApplied': False, 'requiresHostAction': True, 'nativeAction': action}


def pause(store, campaign_id: str) -> JsonObject:
    return _handoff(store, campaign_id, 'pause', False)


def resume(store, campaign_id: str) -> JsonObject:
    gate = _gate(store, campaign_id)
    if gate.get('uninstalled'):
        raise LabError('paused', 'uninstalled schedule gate requires a fresh prepare')
    with store.connect() as db:
        status = store._campaign(db, campaign_id)
    if status['status'] == 'stopped':
        raise LabError('paused', 'stopped campaign is not resumed by schedule')
    return _handoff(store, campaign_id, 'resume', True)


def uninstall(store, campaign_id: str) -> JsonObject:
    return _handoff(store, campaign_id, 'uninstall', False)


def accept_receipt(store, campaign_id: str, receipt_path: Path) -> JsonObject:
    try:
        from .contracts import decode
        raw = receipt_path.read_bytes()
        receipt = decode(raw)
    except (OSError, UnicodeError, ValueError, LabError) as error:
        raise LabError('config_invalid', 'native schedule receipt is not valid JSON') from error
    if not isinstance(receipt, dict):
        raise LabError('config_invalid', 'native schedule receipt must be an object')
    required = ('automationId', 'action', 'status')
    if not all(isinstance(receipt.get(key), str) and receipt[key].strip() for key in required):
        raise LabError('config_invalid', 'native schedule receipt missing automationId/action/status')
    action = receipt['action']
    if action not in {'create', 'pause', 'resume', 'uninstall'}:
        raise LabError('config_invalid', 'native receipt action is not a schedule action')
    expected_status = 'ACTIVE' if action in {'create', 'resume'} else 'PAUSED' if action == 'pause' else 'INACTIVE'
    if receipt['status'] != expected_status:
        raise LabError('identity_mismatch', f'native receipt status should be {expected_status} for {action}')
    fixture = receipt.get('fixture', False)
    if type(fixture) is not bool:
        raise LabError('config_invalid', 'fixture must be a boolean')
    first_trigger = receipt.get('firstTrigger')
    if first_trigger is not None and (type(first_trigger) not in {int, float} or not math.isfinite(first_trigger)):
        raise LabError('config_invalid', 'firstTrigger must be a finite timestamp')
    raw_hash = hashlib.sha256(raw).hexdigest()
    with store.connect(transaction=True) as db:
        # Check before the pending action: byte-identical replay is a read-only
        # lookup even after pause/uninstall or a new generation has been prepared.
        prior = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='schedule_receipt' AND json_extract(bodyJson,'$.rawSha256')=?",
                           (campaign_id, raw_hash)).fetchone()
        if prior:
            return json.loads(prior[0])['result']
        desired = _latest_in_db(db, campaign_id, 'schedule_desired')
        gate = _latest_in_db(db, campaign_id, 'schedule_gate') or {}
        if desired is None:
            raise LabError('config_invalid', 'schedule desired missing; run prepare first')
        for key in ('name', 'promptHash', 'policyHash'):
            if receipt.get(key) is not None and receipt[key] != desired[key]:
                raise LabError('identity_mismatch', f'native receipt {key} differs from prepared desired')
        pending_action = 'create' if gate.get('requestedAction') == 'prepare' else gate.get('requestedAction')
        if (action != pending_action or gate.get('receiptAccepted') or
                not gate.get('generationId') or receipt.get('generationId') != gate['generationId'] or
                not gate.get('operationId') or receipt.get('operationId') != gate['operationId']):
            raise LabError('identity_mismatch', 'receipt differs from pending action/generation/operation')
        if action != 'create' and receipt['automationId'] != gate.get('automationId'):
            raise LabError('identity_mismatch', 'receipt differs from registered automation identity')
        if not fixture:
            if (any(receipt.get(key) != desired[key] for key in ('name', 'promptHash', 'policyHash')) or
                    receipt.get('desired') != desired):
                raise LabError('identity_mismatch', 'host receipt requires the complete prepared desired identity')
            if not all(isinstance(receipt.get(key), str) and receipt[key].strip()
                       for key in ('targetThreadId', 'hostVersion')):
                raise LabError('identity_mismatch', 'host receipt requires target thread and host version')
            expected_operation = {'id': gate['operationId'], 'action': action,
                'automationId': receipt['automationId'], 'targetThreadId': receipt['targetThreadId']}
            if receipt.get('hostOperation') != expected_operation:
                raise LabError('identity_mismatch', 'host operation does not bind this receipt')
            if action != 'create' and receipt['targetThreadId'] != gate.get('targetThreadId'):
                raise LabError('identity_mismatch', 'host receipt target thread changed')
        receipt_id = _uid()
        db.execute('INSERT INTO schedule_receipts(receiptId,automationId,bodyHash,bodyJson) VALUES(?,?,?,?)',
                   (receipt_id, receipt['automationId'], raw_hash, raw))
        result = {'receiptId': receipt_id, 'action': action, 'hostApplied': not fixture,
            'registered': not fixture and action != 'uninstall', 'automationId': receipt['automationId'],
            'basisType': 'fixture_receipt' if fixture else 'imported_host_receipt', 'verified': False}
        if fixture:
            store._event(db, campaign_id, 'schedule_fixture_gate', {'action': action,
                'simulatedEnabled': action in {'create', 'resume'}, 'receiptId': receipt_id})
        else:
            store._event(db, campaign_id, 'schedule_gate', {**gate, 'enabled': action in {'create', 'resume'},
                'requestedAction': action, 'hostApplied': True, 'registered': action != 'uninstall',
                'automationId': receipt['automationId'], 'targetThreadId': receipt['targetThreadId'],
                'uninstalled': action == 'uninstall', 'receiptId': receipt_id, 'receiptAccepted': True,
                'reason': f'imported host {action} receipt accepted; native state unverified'})
        if action == 'create' and not fixture:
            basis = first_trigger if first_trigger is not None else _now()
            epoch = _latest_in_db(db, campaign_id, 'schedule_epoch') or {'intervalMinutes': desired['intervalMinutes']}
            result['epochId'] = _uid()
            store._event(db, campaign_id, 'schedule_epoch', {'epochId': result['epochId'], 'basisUnix': float(basis),
                'intervalMinutes': epoch['intervalMinutes'], 'periodHash': desired['policyHash'],
                'reason': 'imported host registration; unverified'})
        store._event(db, campaign_id, 'schedule_receipt', {'receiptId': receipt_id, 'rawSha256': raw_hash,
            'fixture': fixture, 'generationId': gate['generationId'], 'operationId': gate['operationId'], 'result': result})
    return result


def _slot_key(epoch: JsonObject) -> str:
    interval = epoch['intervalMinutes']
    ordinal = max(0, int((_now() - epoch['basisUnix']) // (interval * 60)))
    return f"{epoch['epochId']}:{ordinal:010d}"


def _latest_slot(store, campaign_id: str, slot_key: str) -> JsonObject | None:
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='schedule_slot_claimed' AND json_extract(bodyJson,'$.slotKey')=? ORDER BY seq DESC LIMIT 1",
                         (campaign_id, slot_key)).fetchone()
    return json.loads(row[0]) if row else None


def db_unresolved(store, campaign_id: str) -> bool:
    with store.connect() as db:
        return bool(db.execute("SELECT 1 FROM model_calls WHERE state IN ('dispatched','unknown')").fetchone())


def tick(store, campaign_id: str, backend: str) -> JsonObject:
    gate = _gate(store, campaign_id)
    if not gate.get('enabled'):
        raise LabError('paused', 'schedule local gate disabled; tick requires prepare/resume')
    config = _config(store)
    if config['models']['audit']['enabled'] is not False:
        raise LabError('isolation_failed', 'third model must remain disabled')
    with store.connect() as db:
        status = store._campaign(db, campaign_id)
    if status['status'] in {'paused', 'stopping', 'stopped'}:
        raise LabError('paused', f'schedule tick does not auto-resume {status["status"]} campaign')
    if db_unresolved(store, campaign_id):
        raise LabError('billing_unknown', 'unknown model dispatch prevents schedule tick')
    epoch = _latest(store, campaign_id, 'schedule_epoch')
    if epoch is None:
        raise LabError('paused', 'schedule epoch missing; run prepare first')
    slot_key = _slot_key(epoch)
    prior = _latest_slot(store, campaign_id, slot_key)
    if prior is not None:
        return {'state': 'skipped_overlap', 'reason': 'schedule_slot_already_claimed', 'slotKey': slot_key,
            'activeRunId': prior['runId'], 'workStarted': False, 'slot': prior}
    from types import SimpleNamespace
    from .scheduler import run as run_batch
    args = SimpleNamespace(campaign=store.path.parent / 'campaign.json', backend=backend,
        max_cases=config['schedule']['maxCases'], max_batches=config['schedule']['maxBatches'],
        trigger='heartbeat', idempotency_key='schedule:' + hashlib.sha256(slot_key.encode()).hexdigest()[:32],
        checkpoint=None)
    result = run_batch(store, campaign_id, args)
    if result.get('workStarted') is False:
        return {**result, 'slotKey': slot_key, 'reason': result.get('reason', 'skipped_overlap')}
    claim = {'slotKey': slot_key, 'epochId': epoch['epochId'], 'runId': result['runId'], 'claimedAt': _now()}
    with store.connect(transaction=True) as db:
        if db.execute("SELECT 1 FROM events WHERE entityId=? AND type='schedule_slot_claimed' AND json_extract(bodyJson,'$.slotKey')=?",
                      (campaign_id, slot_key)).fetchone():
            raise LabError('idempotency_conflict', 'schedule slot claimed concurrently')
        store._event(db, campaign_id, 'schedule_slot_claimed', claim)
    return {**result, 'slotKey': slot_key, 'slotClaimed': True, 'workStarted': True}
