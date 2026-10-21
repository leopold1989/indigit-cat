import json
import socket
import sqlite3
from pathlib import Path

import win32api
import win32con
import win32event

from .candidate import ROOT
from .contracts import canonical
from .errors import LabError
from .json_types import JsonObject
from .process_identity import process_identity
from .windows_security import ServiceMutex


def audit(path: Path) -> JsonObject:
    identities = {}
    ports = set()
    commands = []
    legacy_children = []
    campaigns = set()
    for file in path.rglob('*'):
        if not file.is_file():
            continue
        if file.name.endswith('.stdout'):
            raw = file.read_bytes()
            if raw.startswith(b'{'):
                data = json.loads(raw)
                if 'campaignFile' in data:
                    campaigns.add(Path(data['campaignFile']).resolve().parent)
        if file.suffix != '.json':
            continue
        if file.name.endswith('.process.json'):
            data = json.loads(file.read_bytes())
            commands.append({'receipt': str(file), 'argv': data['argv'], 'complete': data['complete'],
                             'activeAfterCleanup': data['activeAfterCleanup'], 'rootExitConfirmed': data['rootExitConfirmed']})
            for item in data.get('controlledIdentities', []):
                identities[(item['pid'], int(item['creationFileTime']))] = item
            if 'pid' in data:
                identities[(data['pid'], int(data['creationFileTime']))] = data
        if file.name == 'atomic-create-cleanup.json':
            data = json.loads(file.read_bytes())['childIdentity']
            identities[(data['pid'], int(data['creationFileTime']))] = data
        if file.name in {'tcp-cleanup.json', 'cleanup.json'}:
            data = json.loads(file.read_bytes())
            if 'port' in data:
                ports.add(data['port'])
            if 'ownedPids' in data:
                if data['alive']:
                    raise LabError('process_exit_unconfirmed', f'worker join failed: {file}')
                legacy_children.extend({'pid': pid, 'joinReceipt': str(file)} for pid in data['ownedPids'])
    observed = []
    for (pid, created), identity in identities.items():
        item = {'pid': pid, 'creationFileTime': created, 'executableHash': identity.get('executableHash')}
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION | win32con.SYNCHRONIZE, False, pid)
        except win32api.error as error:
            if error.winerror != 87:
                raise
            item['state'] = 'absent'
        else:
            try:
                actual = process_identity(pid, int(handle), allow_unknown_image=True)
                if actual['creationFileTime'] != created:
                    item.update(state='reused_unowned_not_touched', observed=actual)
                elif win32event.WaitForSingleObject(handle, 0) == win32con.WAIT_OBJECT_0:
                    item['state'] = 'exited'
                else:
                    raise LabError('process_exit_unconfirmed', f'owned identity remains active: {pid}/{created}')
            finally:
                handle.Close()
        observed.append(item)
    for port in ports:
        with socket.socket() as probe:
            probe.settimeout(.2)
            if probe.connect_ex(('127.0.0.1', port)) == 0:
                raise LabError('process_exit_unconfirmed', f'owned QA TCP port remains open: {port}')
    database_facts = []
    destination = path / 'cli-campaign-databases'
    destination.mkdir(exist_ok=True)
    for folder in sorted(campaigns):
        if (ROOT / 'experiments/mcp-lab').resolve() not in folder.parents:
            raise LabError('path_forbidden', 'CLI campaign evidence escaped expected experiment root')
        with sqlite3.connect(folder / 'state.sqlite') as db:
            facts = {'campaign': str(folder), 'integrity': db.execute('PRAGMA integrity_check').fetchone()[0],
                     'runningAttempts': db.execute("SELECT count(*) FROM attempts WHERE state='running'").fetchone()[0],
                     'ownedLeases': db.execute('SELECT count(*) FROM leases WHERE ownerId IS NOT NULL').fetchone()[0],
                     'modelCalls': db.execute('SELECT count(*) FROM model_calls').fetchone()[0]}
            with sqlite3.connect(destination / (folder.name + '.sqlite')) as backup:
                db.backup(backup)
        if facts['integrity'] != 'ok' or any(facts[k] for k in ('runningAttempts', 'ownedLeases', 'modelCalls')):
            raise LabError('process_exit_unconfirmed', f'CLI execution database cleanup differs: {facts}')
        if list((folder / 'credentials').glob('*')):
            raise LabError('auth_forbidden', 'owned CLI test credential remains')
        database_facts.append(facts)
    with ServiceMutex(ROOT / 'experiments/mcp-lab'):
        mutex = 'reacquired-and-released'
    result = {'identities': observed, 'activeOwnedIdentities': 0, 'ports': sorted(ports), 'listeningOwnedPorts': 0,
              'storeChildren': legacy_children, 'storeJoinAlive': [], 'cliDatabases': database_facts,
              'globalServiceMutex': mutex, 'nativeCommands': commands}
    (path / 'resource-cleanup.json').write_bytes(canonical(result))
    return result
