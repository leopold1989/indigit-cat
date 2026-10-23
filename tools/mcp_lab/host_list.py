import json
import time

import win32con
import win32event

from .contracts import canonical
from .errors import LabError
from .files import seal
from .host_config import ENTRY, NAME
from .live_launch import environment
from .native_rpc import NativeRpc


def configuration_list(argv, directory):
    raw = bytearray()
    with NativeRpc(argv + ['mcp', 'list', '--json'], directory / 'mcp-list',
                   environment(), lambda: None, wall_s=20) as rpc:
        while True:
            rpc.check()
            chunk = rpc.drain(rpc.stdout)
            raw.extend(chunk)
            rpc.errors.extend(rpc.drain(rpc.stderr))
            if len(raw) > 1048576 or len(rpc.errors) > 1048576:
                raise LabError('resource_exhausted', 'native MCP list exceeds bounded capture')
            if not chunk and win32event.WaitForSingleObject(rpc.process, 0) == win32con.WAIT_OBJECT_0:
                break
            time.sleep(.01)
        try:
            listing = json.loads(raw)
        except (ValueError, UnicodeError):
            raise LabError('host_incompatible', 'native MCP list is not JSON; bytes not retained') from None
        proof = evaluate_listing(listing)
        seal(directory / 'mcp-list.projection.json', canonical(proof))
        require_isolated(proof)
    return proof


def evaluate_listing(listing):
    entries = listing if isinstance(listing, list) else listing.get('servers', [])
    if not isinstance(entries, list) or not all(isinstance(entry, dict) and type(entry.get('enabled')) is bool for entry in entries):
        raise LabError('host_incompatible', 'native MCP list enabled-state observation is incomplete')
    selected = [entry for entry in entries if entry.get('name') == NAME]
    proof = {'targetName': NAME, 'targetCount': len(selected), 'otherEntriesRetained': False,
             'rawConfigurationRetained': False, 'generationRequested': False,
             'foreignEnabledCount': sum(entry['enabled'] for entry in entries if entry.get('name') != NAME)}
    if len(selected) == 1:
        entry = selected[0]
        transport = entry.get('transport', entry)
        proof.update(enabled=entry.get('enabled') is True, urlMatches=transport.get('url') == ENTRY['url'],
            tokenEnvMatches=transport.get('bearer_token_env_var') == ENTRY['bearer_token_env_var'])
    return proof


def require_isolated(proof):
    if proof['foreignEnabledCount'] != 0 or not all(proof.get(key) is True for key in ('enabled', 'urlMatches', 'tokenEnvMatches')):
        raise LabError('host_incompatible', 'native MCP list did not expose registered project target')
