import copy
import json
import re
import tomllib
from pathlib import Path
from typing import Final

from .candidate import ROOT
from .contracts import canonical
from .errors import LabError
from .files import seal, sha256
from .guard_wire import digest
from .guard_catalog import check_ancestors
from .host_file import LockedConfig
from .store_types import uid
from .windows_security import protect_directory

NAME: Final = 'vehicle_lab_req029'
TOOLS: Final = ('capabilities', 'submit_case', 'get_job', 'cancel_job', 'get_artifact', 'replay_case', 'submit_assessment')
ENTRY: Final = {'url': 'http://127.0.0.1:8765/mcp', 'bearer_token_env_var': 'VEHICLE_LAB_MCP_TOKEN',
    'enabled': True, 'enabled_tools': list(TOOLS), 'startup_timeout_sec': 20, 'tool_timeout_sec': 15}


def document(raw: bytes):
    try:
        return tomllib.loads(raw.decode('utf8'))
    except (UnicodeError, tomllib.TOMLDecodeError) as error:
        raise LabError('config_invalid', 'project TOML could not be parsed; values omitted') from error


def merged(raw: bytes) -> bytes:
    original = document(raw)
    if 'mcp_servers' in original and not isinstance(original['mcp_servers'], dict):
        raise LabError('config_invalid', 'project mcp_servers must be a TOML table')
    body = '\n[mcp_servers.vehicle_lab_req029]\n' + ''.join(
        key + ' = ' + json.dumps(value, separators=(',', ':')) + '\n' for key, value in ENTRY.items())
    if NAME not in original.get('mcp_servers', {}):
        result = raw + body.encode()
    else:
        lines, kept, active, found = raw.decode('utf8').splitlines(True), [], False, False
        for line in lines:
            if re.match(r'^\s*\[', line):
                active = bool(re.fullmatch(r'\s*\[\s*mcp_servers\s*\.\s*(?:vehicle_lab_req029|"vehicle_lab_req029")(?:\s*\..*)?\s*\]\s*(?:#.*)?', line.rstrip()))
                if active and not found:
                    kept.append(body)
                    found = True
            if not active:
                kept.append(line)
        if not found:
            raise LabError('config_invalid', 'project namespace requires an explicit TOML table')
        result = ''.join(kept).encode('utf8')
    parsed = document(result)
    if parsed.get('mcp_servers', {}).get(NAME) != ENTRY:
        raise LabError('config_invalid', 'project namespace merge did not match registered entry')
    others = []
    for value in (original, parsed):
        other = copy.deepcopy(value)
        other.get('mcp_servers', {}).pop(NAME, None)
        if other.get('mcp_servers') == {}:
            other.pop('mcp_servers')
        others.append(other)
    if others[0] != others[1]:
        raise LabError('config_invalid', 'project namespace edit would change unrelated TOML semantics')
    return result


def active(store, campaign_id: str):
    with store.connect() as db:
        row = db.execute("SELECT bodyJson FROM events WHERE entityId=? AND type='host_config_intent' ORDER BY seq DESC LIMIT 1", (campaign_id,)).fetchone()
        if row is None:
            return None
        prior = json.loads(row[0])
        restored = [json.loads(item[0])['receiptId'] for item in db.execute(
            "SELECT bodyJson FROM events WHERE entityId=? AND type='host_config_restored'", (campaign_id,))]
        return None if prior['receiptId'] in restored else prior


def configure(store, campaign_id: str, *, project: Path = ROOT):
    project = project.absolute()
    path = project / '.codex/config.toml'
    with store.connect() as db:
        store._campaign(db, campaign_id)
    prior = active(store, campaign_id)
    if prior is not None and not path.exists():
        raise LabError('idempotency_conflict', 'active project config was removed; refusing to recreate it')
    with LockedConfig(path, create=True) as target:
        before = target.read()
        prior = active(store, campaign_id)
        if prior:
            if prior['configPath'] != str(path) or digest(before) != prior['afterHash']:
                raise LabError('idempotency_conflict', 'active host config differs; reconcile protected backup first')
            return prior | {'configured': True, 'reused': True}
        after = merged(before)
        receipt_id = uid()
        folder = store.path.parent / 'host-config' / receipt_id
        check_ancestors(folder.absolute(), Path(folder.absolute().anchor))
        protect_directory(folder)
        seal(folder / 'before.toml', before)
        seal(folder / 'after.toml', after)
        receipt = {'receiptId': receipt_id, 'campaignId': campaign_id, 'configPath': str(path),
            'beforeHash': digest(before), 'afterHash': digest(after), 'originalExisted': target.existed,
            'entryHash': digest(canonical(ENTRY)), 'backupDirectory': str(folder.absolute()), 'tokenLiteralWritten': False}
        seal(folder / 'receipt.json', canonical(receipt))
        with store.connect(transaction=True) as db:
            store._campaign(db, campaign_id)
            store._event(db, campaign_id, 'host_config_intent', receipt)
        target.replace(receipt['beforeHash'], after)
        with store.connect(transaction=True) as db:
            store._event(db, campaign_id, 'host_config_applied', {'receiptId': receipt_id, 'afterHash': receipt['afterHash']})
    return receipt | {'configured': True, 'reused': False}


def verify_configuration(store, campaign_id: str, *, project: Path = ROOT):
    prior = active(store, campaign_id)
    if prior is None or prior['configPath'] != str(project.absolute() / '.codex/config.toml'):
        raise LabError('host_incompatible', 'project host configuration has no matching durable receipt')
    with LockedConfig(Path(prior['configPath'])) as target:
        raw = target.read()
        if digest(raw) != prior['afterHash'] or document(raw).get('mcp_servers', {}).get(NAME) != ENTRY:
            raise LabError('idempotency_conflict', 'project host configuration changed since setup')
    return prior


def restore(store, campaign_id: str, *, project: Path = ROOT):
    prior = active(store, campaign_id)
    if prior is None:
        return {'restored': True, 'changed': False}
    if prior['configPath'] != str(project.absolute() / '.codex/config.toml'):
        raise LabError('path_forbidden', 'restore receipt belongs to another project')
    backup = store.path.parent / 'host-config' / prior['receiptId'] / 'before.toml'
    check_ancestors(backup.absolute(), Path(backup.absolute().anchor))
    if sha256(backup) != prior['beforeHash']:
        raise LabError('artifact_corrupt', 'protected host config backup changed')
    with LockedConfig(Path(prior['configPath'])) as target:
        if digest(target.read()) != prior['afterHash']:
            raise LabError('idempotency_conflict', 'project changed since configure; restore refused')
        if prior['originalExisted']:
            target.replace(prior['afterHash'], backup.read_bytes())
        else:
            target.remove_on_close()
    with store.connect(transaction=True) as db:
        store._event(db, campaign_id, 'host_config_restored', {'receiptId': prior['receiptId']})
    return {'restored': True, 'changed': True, 'receiptId': prior['receiptId'], 'originalExisted': prior['originalExisted']}
