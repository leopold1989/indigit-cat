"""Task13 real application fixture and independent read-only journal/OS audit.

The registration is assumed software input, never calibrated vehicle evidence.
Run through the fixed Python with PYTHONNOUSERSITE=1 and WORKBENCH_RUNTIME_SITE.
"""
# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
from __future__ import annotations

from contextlib import closing
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Final

from tools.workbench_service.__main__ import configure_runtime

configure_runtime(Path(os.environ['WORKBENCH_RUNTIME_SITE']))

import win32api
import win32con
import win32event

from tests.workbench_service.test_http_api import make_registry
from tools.mcp_lab.json_types import JsonObject
from tools.mcp_lab.process_identity import process_identity
from tools.workbench_service.contracts import digest, encoded, parse
from tools.workbench_service.store import Store

KEYS: Final = ('pid', 'creationFileTime', 'executableHash')


def observe(pid: int) -> JsonObject:
    """Bind a live OS handle to its creation time and actual executable bytes."""
    with closing(win32api.OpenProcess(0x100000 | 0x1000, False, pid)) as handle:
        observed = process_identity(pid, int(handle), allow_unknown_image=True)
        return dict(observed, creationFileTime=str(observed['creationFileTime']))


def inventory(root: int) -> list[JsonObject]:
    """Enumerate only descendants of our live root; never persist foreign identities."""
    class Entry(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                    ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                    ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD),
                    ('exe', wintypes.WCHAR * 260)]
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    api.Process32FirstW.argtypes = api.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = api.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    parents: dict[int, int] = {}
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(entry)
        available = api.Process32FirstW(snapshot, ctypes.byref(entry))
        while available:
            parents[entry.pid] = entry.parent
            available = api.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        api.CloseHandle(snapshot)
    owned = {root}
    while more := {pid for pid, parent in parents.items() if parent in owned} - owned:
        owned.update(more)
    result = []
    for pid in sorted(owned):
        try:
            result.append(dict(observe(pid), parentPid=parents.get(pid)))
        except win32api.error as error:
            if error.winerror != 87 or pid == root:
                raise
            result.append({'pid': pid, 'parentPid': parents.get(pid), 'state': 'absent_before_handle_open',
                           'creationFileTime': None, 'executableHash': None,
                           'reason': 'OS snapshot child exited before OpenProcess; never targeted for termination'})
    return result


def kill(binding: JsonObject) -> JsonObject:
    """Terminate the exact already registered native worker handle, rejecting PID reuse."""
    expected = Path(os.environ['VEHICLE_WORKER_BINARY']).resolve()
    with closing(win32api.OpenProcess(0x100000 | 0x1000 | 1, False, binding['pid'])) as handle:
        actual = process_identity(binding['pid'], int(handle))
        actual['creationFileTime'] = str(actual['creationFileTime'])
        assert all(actual[key] == binding[key] for key in KEYS)
        assert Path(actual['executable']).resolve() == expected
        win32api.TerminateProcess(handle, 73)
        assert win32event.WaitForSingleObject(handle, 5000) == win32con.WAIT_OBJECT_0
        return dict(actual, ownedHandleExited=True, injectedExitCode=73)


def audit(directory: Path, exported: Path) -> JsonObject:
    """Compare exported client samples with original native P, public B/ACK and SQLite."""
    view = json.loads(exported.read_bytes())
    job, observed = view['job'], view['samples']
    run_id, generation = job['runId'], job['status']['generation']
    checks: list[JsonObject] = []

    def check(actual, expected, name: str) -> None:
        checks.append({'name': name, 'passed': actual == expected,
                       'observed': actual, 'expected': expected})
        assert actual == expected, name

    with closing(sqlite3.connect((directory / 'workbench-records-v1.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        check(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok', 'SQLite integrity')
        run = db.execute('SELECT * FROM runs WHERE run=? AND generation=?', (run_id, generation)).fetchone()
        rows = db.execute('SELECT * FROM batches WHERE run=? AND generation=? ORDER BY first', (run_id, generation)).fetchall()
    check(json.loads(run['raw'])['identity'], job['status']['identity'], 'frozen request identity')
    check(run['committed'], job['status']['committedStep'], 'SQLite committed prefix')
    check(run['confirmed'], run['committed'], 'public ACK confirmed prefix')
    check(run['pending'], None, 'no unresolved pending batch')
    wire = [json.loads(line) for line in (directory / run_id / 'native/stdout.ndjson').read_bytes().splitlines()]
    batches = [row for row in wire if row['kind'] == 'batch']
    acks = [row for row in wire if row['kind'] == 'ack']
    check(len(rows), len(batches), 'native batch count equals SQLite')
    check(len(acks), len(rows), 'native positive ACK count')
    samples, journal = [], parse(run['raw']).sha256
    for row, native, native_ack in zip(rows, batches, acks, strict=True):
        raw_p = native['samplesJson'].encode('utf-8')
        public, ack = parse(row['raw']), json.loads(row['ack'])
        check(digest(row['payload']), digest(raw_p), 'original P bytes hash')
        check(row['payload'] == raw_p, True, 'P bytes untouched')
        check(native['payloadSha256'], digest(raw_p), 'native P declared hash')
        check(public.data()['durable'], False, 'public batch before ACK is nondurable')
        check(ack['durable'], True, 'public durable ACK separate from P')
        check(ack['batchSha256'], digest(row['canonical']), 'public ACK binds B')
        check(ack['batchSha256'] != digest(raw_p), True, 'B identity is distinct from P')
        journal = Store.chain(journal, public, raw_p)
        check(ack['journalSha256'], journal, 'exact journal hash chain')
        check(native_ack['acknowledgedBatch'], native['batchSequence'], 'native ACK binds batch')
        check(row['confirmed'], 1, 'native ACK confirmation persisted')
        samples.extend(json.loads(raw_p))
    check(journal, run['journal'], 'final SQLite journal identity')
    check(samples, observed, 'client samples equal actual committed native P')
    check([s['acceptedStep'] for s in samples], list(range(run['committed'] + 1)), 'gapless rendered prefix')
    check(all(s['durable'] is False for s in samples), True, 'raw native durable false retained')
    check(all(s['scientificStatus'] == 'unvalidated' for s in samples), True, 'no science promotion')
    return {'runId': run_id, 'generation': generation, 'committedStep': run['committed'],
            'journalSha256': journal, 'assertions': checks, 'scope': 'process crash/software only; no power-loss/science claim'}


def main() -> None:
    match sys.argv[1:]:  # noqa: MATCH_OK -- CLI shapes fail explicitly.
        case ['--fixture', target]:
            directory = Path(target).resolve()
            registry, run = make_registry(directory)
            print(json.dumps({'registry': str(registry), 'configId': run['identity']['configId']}))
        case ['--inventory', pid]:
            print(json.dumps(inventory(int(pid))))
        case ['--kill', binding]:
            print(json.dumps(kill(json.loads(Path(binding).read_bytes()))))
        case ['--audit', store, exported, output]:
            result = audit(Path(store).resolve(), Path(exported))
            Path(output).write_bytes(encoded(result))
            print(json.dumps({'runId': result['runId'], 'assertions': len(result['assertions']), 'artifact': output}))
        case _:
            raise SystemExit('Expected --fixture, --inventory, --kill or --audit')


if __name__ == '__main__':
    main()
