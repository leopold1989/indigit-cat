"""Outer single-shot supervisor for one explicitly granted Task15 case.

Run from the checkout root with the registered Python:
    python -X utf8 -B tools/task15_launch.py --context ABSOLUTE_CONTEXT

It verifies the issued grant and acquired lease, claims a once-only launch marker,
refuses when an unknown owned QA process is alive, then starts exactly the granted
argv inside one owned Job. It never retries; any failure is recorded and returned.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import three_qa as qa  # noqa: E402

OUTER_CAP_S = 11100
OWNED_MARKERS = ('three_qa.py', 'task15_launch.py', 'native-ui-integration.browser.test.mjs',
                 'vehicle_workbench_worker', 'tools.three_qa_native_ui', 'workbench/server.mjs',
                 'workbench\\server.mjs', 'native_client_qa_fixture', 'omowright')
REVIEWED_ISSUANCE_SOURCES = ('tools/three_qa.py', 'tools/three_qa_native_ui.py',
                           'workbench/tests/native-ui-integration.browser.test.mjs', 'tools/task15_launch.py')


def require_issuance_review(root: Path, record: dict, issuer: Path, candidate: str) -> dict:
    """Bind the reviewer record to all admission entrypoints, including the runtime issuer."""
    if record.get('candidateCommit') != candidate:
        raise qa.QaError('Task15 issuance review candidate changed')
    expected = record.get('reviewedLfNormalizedSha256', {})
    bindings = {}
    for name in (*REVIEWED_ISSUANCE_SOURCES, 'runtime-issuer'):
        source = issuer if name == 'runtime-issuer' else root / name
        raw = source.read_bytes()
        digest = hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest()
        if expected.get(name) != digest:
            raise qa.QaError('Task15 issuance source differs from reviewed content: ' + name)
        bindings[name] = dict(qa.identity(source), lfNormalizedSha256=digest)
    return bindings


def claim_issuance(root: Path, authorization: dict, case: str, candidate: str, phase: str) -> Path:
    """Exchange one stable user authorization ID for exactly one issuance; never release it."""
    if (not isinstance(authorization, dict) or authorization.get('case') != case
            or case not in ('happy', 'failure') or authorization.get('maxLaunches') != 1
            or authorization.get('automaticRetry') is not False
            or not isinstance(authorization.get('authorizationId'), str) or not authorization['authorizationId'].strip()
            or not isinstance(authorization.get('userMessage'), str) or not authorization['userMessage'].strip()):
        raise qa.QaError('Task15 separate single-case user authorization with stable ID required')
    key = hashlib.sha256(authorization['authorizationId'].encode('utf-8')).hexdigest()
    directory = root / '.omo' / 'evidence' / 'three-qt-full' / 'task15-issuance' / 'authorized-issuances'
    directory.mkdir(parents=True, exist_ok=True)
    marker = directory / (key + '.json')
    record = {'authorization': authorization, 'case': case, 'candidate': candidate, 'phase': phase,
              'claimedUtc': datetime.now(timezone.utc).isoformat(), 'automaticRetry': False}
    try:
        with marker.open('x', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)
    except FileExistsError as error:
        raise qa.QaError('Task15 user authorization already claimed for an issuance; no automatic retry') from error
    return marker


def granted_argv(context: dict, context_path: Path, root: Path) -> list[str]:
    """Start only the case explicitly bound into this context's packet."""
    case = qa.task15_case(context)
    return [context['tools']['python']['path'], '-X', 'utf8', '-B', str(root / 'tools' / 'three_qa.py'),
            '--task', '15', '--case', case, '--context', str(context_path)]


def load_admission(context_path: Path, cwd: Path, now: datetime | None = None) -> tuple[dict, dict, list[str]]:
    """Verify context, grant, lease and argv before anything is claimed or started."""
    if not context_path.is_absolute():
        raise qa.QaError('absolute Task15 context required')
    context = json.loads(context_path.read_bytes().decode('utf-8-sig'))
    root = Path(context['checkoutRoot']).resolve()
    if root != ROOT or cwd.resolve() != root:
        raise qa.QaError('Task15 launcher must run from the context checkout root')
    qa.reject_inactive_task15_context(context)
    argv = granted_argv(context, context_path, root)
    qa.require_task15_live_window(context, now=now, argv=argv, cwd=cwd)
    qa.require_task15_interpreter(context['tools']['python'], Path(sys.executable))
    qa.require_task15_tool(context['tools']['powershell'], 'PowerShell')
    grant, _ = qa._task15_document(context['checkpoint']['grant'], 'grant')
    if grant.get('outerLaunchSeconds') != OUTER_CAP_S:
        raise qa.QaError('Task15 grant does not register the outer launch bound')
    current = datetime.now(timezone.utc) if now is None else now
    remaining = (qa._task15_instant(context['deadline']) - current).total_seconds()
    if remaining < OUTER_CAP_S + qa.TASK15_FROZEN_RUNTIME['cleanupReserveSeconds']:
        raise qa.QaError('Task15 deadline cannot hold the outer launch bound and cleanup reserve')
    qa.require_task15_matrix_inputs(root)
    return context, grant, argv


def unknown_owned(processes: list[dict], own_pid: int, owned_roots: tuple[str, ...] = ()) -> list[dict]:
    """Processes that look like another Task15/QA run; this launcher and its ancestors are excluded."""
    parents = {row.get('ProcessId'): row.get('ParentProcessId') for row in processes}
    lineage, pid = set(), own_pid
    while pid is not None and pid not in lineage:
        lineage.add(pid)
        pid = parents.get(pid)
    markers = [marker.lower() for marker in (*OWNED_MARKERS, *owned_roots)]
    found = []
    for row in processes:
        if row.get('ProcessId') in lineage:
            continue
        text = ' '.join(str(row.get(key) or '') for key in ('CommandLine', 'ExecutablePath')).lower()
        if any(marker in text for marker in markers):
            found.append({key: row.get(key) for key in ('ProcessId', 'ExecutablePath', 'CommandLine')})
    return found


def list_processes(powershell: str) -> list[dict]:
    result = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command',
                             '[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);'
                             'Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,ExecutablePath,CommandLine'
                             ' | ConvertTo-Json -Compress'],
                            capture_output=True, timeout=60, check=False)
    if result.returncode != 0:
        raise qa.QaError('cannot enumerate processes: ' + result.stderr.decode('utf-8', 'replace')[-400:])
    rows = json.loads(result.stdout.decode('utf-8-sig'))
    return rows if isinstance(rows, list) else [rows]


def claim_launch(context: dict) -> Path:
    """Once-only marker per lease; an existing marker means this grant was already launched."""
    lease = context['checkpoint']['lease']['sha256']
    marker = Path(context['evidenceRoot']) / 'task15-outer-launches' / (lease + '.json')
    marker.parent.mkdir(parents=True, exist_ok=True)
    try:
        with marker.open('x', encoding='utf-8') as handle:
            json.dump({'lease': lease, 'grant': context['checkpoint']['grant']['sha256'],
                       'claimedUtc': datetime.now(timezone.utc).isoformat(), 'automaticRetry': False}, handle)
    except FileExistsError as error:
        raise qa.QaError('Task15 grant already launched once; a new grant and lease are required') from error
    return marker


REFUSED_EXIT = 4
SUPERVISOR_FAILURE_EXIT = 3
CHILD_FAILURE_EXIT = 5


def supervise(context: dict, argv: list[str], marker: Path, job: qa.OwnedJob | None = None,
              admission: dict | None = None) -> dict:
    """Start argv once inside the owned Job; always write a receipt once the claim exists.

    Return codes: 0 child succeeded with confirmed cleanup, 3 supervisor failure, 5 child non-zero exit."""
    stem = marker.with_suffix('')
    record = {'schema': 'task15-outer-launch-1', 'argv': argv, 'cwd': str(ROOT), 'automaticRetry': False,
              'launches': 0, 'exitCode': None, 'timedOut': False, 'cleanupConfirmed': False,
              'grant': context['checkpoint']['grant'].get('sha256'),
              'lease': context['checkpoint']['lease'].get('sha256'), 'admission': admission}
    environment = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    with contextlib.ExitStack() as stack:
        try:
            if job is not None:
                stack.enter_context(job)
            record['launcher'] = qa.identity(Path(__file__))
            deadline = qa._task15_instant(context['deadline'])
            reserve = qa.TASK15_FROZEN_RUNTIME['cleanupReserveSeconds']
            timeout = min(OUTER_CAP_S, int((deadline - datetime.now(timezone.utc)).total_seconds()) - reserve)
            record['timeoutSeconds'] = timeout
            if timeout < qa.TASK15_FROZEN_RUNTIME['outerCaseSeconds']:
                raise qa.QaError('Task15 deadline leaves less than the outer case budget')
            environment[qa.TASK15_SUPERVISOR_DEADLINE_ENV] = (
                datetime.now(timezone.utc) + timedelta(seconds=timeout)).isoformat()
            if job is None:
                job = stack.enter_context(qa.OwnedJob())
            out = stack.enter_context(open(str(stem) + '.stdout', 'xb'))
            err = stack.enter_context(open(str(stem) + '.stderr', 'xb'))
            child = subprocess.Popen(argv, cwd=ROOT, env=environment, stdout=out, stderr=err,
                                     creationflags=subprocess.CREATE_NO_WINDOW | 0x4)
            record['createdSuspended'] = True
            record['pid'] = child.pid
            try:
                job.attach(child)
                record['launches'] = 1
                record['startedUtc'] = datetime.now(timezone.utc).isoformat()
                record['birthFileTime100ns'] = job.birth(child)
                try:
                    record['exitCode'] = child.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    record['timedOut'] = True
                    job.stop()
                    record['exitCode'] = child.wait(timeout=5)
                record['activeAtRootExit'] = job.active()
                record['unexpectedActiveDescendants'] = job.settle()
                if record['unexpectedActiveDescendants']:
                    job.stop()
            finally:
                if child.poll() is None:
                    job.stop()
                    child.wait(timeout=5)
                record['ownedJobActiveAfterCleanup'] = job.active()
            record['cleanupConfirmed'] = record['ownedJobActiveAfterCleanup'] == 0 and child.returncode is not None
        except (qa.QaError, OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
            record['error'] = f'{type(error).__name__}: {error}'
            record['cleanupConfirmed'] = False
        finally:
            if record['exitCode'] is None and 'error' not in record:
                record['error'] = 'interrupted before the child exit was observed'
            record['endedUtc'] = datetime.now(timezone.utc).isoformat()
            if (record.get('error') or not record['cleanupConfirmed'] or record['timedOut']
                    or record.get('unexpectedActiveDescendants')):
                record['returnCode'], record['verdict'] = SUPERVISOR_FAILURE_EXIT, 'SUPERVISOR_FAILURE'
            elif record['exitCode'] != 0:
                record['returnCode'], record['verdict'] = CHILD_FAILURE_EXIT, 'CHILD_FAILED'
            else:
                record['returnCode'], record['verdict'] = 0, 'CHILD_SUCCEEDED'
            stack.close()
            for suffix in ('.stdout', '.stderr'):
                try:
                    if Path(str(stem) + suffix).is_file():
                        record[suffix[1:]] = qa.identity(Path(str(stem) + suffix))
                except OSError as error:
                    record[suffix[1:] + 'Error'] = str(error)
            qa.write_json(Path(str(stem) + '.receipt.json'), record)
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--context', type=Path, required=True)
    args = parser.parse_args()
    try:
        context, _, argv = load_admission(args.context, Path.cwd())
        roots = (str(Path(context['evidenceRoot']).resolve()), str(ROOT / '.omo' / 'build'))
        processes = list_processes(context['tools']['powershell']['path'])
        busy = unknown_owned(processes, os.getpid(), roots)
        if busy:
            raise qa.QaError('unknown owned QA processes are active: ' + json.dumps(busy, ensure_ascii=False)[:2000])
        admission = {'context': qa.identity(args.context), 'processScan': {'rows': len(processes), 'busy': busy}}
        job = qa.OwnedJob()
        try:
            marker = claim_launch(context)
        except BaseException:
            job.__exit__(None, None, None)
            raise
    except (qa.QaError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'REFUSED', 'launches': 0, 'reason': str(error)}, ensure_ascii=False))
        return REFUSED_EXIT
    record = supervise(context, argv, marker, job, admission)
    code = record['returnCode']
    print(json.dumps({'status': 'COMPLETED' if code == 0 else 'FAILED', 'launches': record['launches'],
                      'exitCode': record['exitCode'], 'returnCode': code, 'context': admission['context'],
                      'receipt': str(marker.with_suffix('')) + '.receipt.json'}, ensure_ascii=False))
    return code


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
