import functools
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

VEHICLE_CLI = 'vehicle_cli'
CODEX_CLI = 'codex_cli'


def _file_status(path):
    if not path.exists():
        return 'missing'
    if not path.is_file():
        return 'invalid'
    return 'present'


def _vehicle_cli_path():
    configured = os.environ.get('VEHICLE_CLI_BINARY')
    if configured:
        return Path(configured)
    candidates = (
        ROOT / 'build' / 'vehicle_cli.exe',
        ROOT / 'build-mac-qt-default-sdk' / 'vehicle_cli',
        ROOT / 'build-mac' / 'vehicle_cli',
    )
    return next((path for path in candidates if path.is_file()), candidates[0])


def _codex_cli_path():
    if 'LOCALAPPDATA' not in os.environ:
        return None
    identity = json.loads((ROOT / 'tools' / 'mcp_lab' / 'codex-cli.json').read_bytes())
    return Path(os.environ['LOCALAPPDATA']) / identity['localAppDataRelativePath']


def status(name):
    if name == VEHICLE_CLI:
        return _file_status(_vehicle_cli_path())
    if name == CODEX_CLI:
        path = _codex_cli_path()
        if path is None:
            return 'missing'
        return _file_status(path)
    raise KeyError('unknown dependency: ' + name)


def missing_reason(name):
    if name == CODEX_CLI and 'LOCALAPPDATA' not in os.environ:
        return 'LOCALAPPDATA not set; fixed Codex CLI cannot be located; NOT-RUN'
    if name == VEHICLE_CLI:
        return 'vehicle_cli absent in clean checkout or VEHICLE_CLI_BINARY; NOT-RUN'
    return 'missing dependency ' + name + ' in clean checkout; NOT-RUN'


def require(testcase, *names, reason=None):
    for name in names:
        state = status(name)
        if state == 'missing':
            testcase.skipTest(reason or missing_reason(name))
        if state == 'invalid':
            raise AssertionError('dependency ' + name + ' exists but is not a regular file; fail rather than skip')


def require_archive(testcase, relative, reason=None):
    state = _file_status(ROOT / relative)
    if state == 'missing':
        testcase.skipTest(reason or 'archived original absent: ' + relative + '; NOT-RUN')
    if state == 'invalid':
        raise AssertionError('archived original exists but is not a regular file: ' + relative)


def requires(*names, reason=None):
    def decorate(test):
        @functools.wraps(test)
        def wrapper(self, *args, **kwargs):
            require(self, *names, reason=reason)
            return test(self, *args, **kwargs)
        return wrapper
    return decorate


def requires_archive(relative, reason=None):
    def decorate(test):
        @functools.wraps(test)
        def wrapper(self, *args, **kwargs):
            require_archive(self, relative, reason=reason)
            return test(self, *args, **kwargs)
        return wrapper
    return decorate
