import os
import re
from pathlib import Path

from .candidate import ROOT
from .contracts import canonical
from .errors import LabError
from .guard_wire import digest
from .host_config import ENTRY, NAME, document


def isolation_overrides() -> dict[str, str]:
    """Read only server names into process flags; never return user configuration values."""
    paths = (Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'config.toml',
             ROOT / '.codex/config.toml')
    names = set()
    for path in paths:
        if path.exists():
            with path.open('rb') as stream:
                raw = stream.read(1048577)
            if len(raw) > 1048576:
                raise LabError('resource_exhausted', 'host configuration exceeds bounded input')
            servers = document(raw).get('mcp_servers', {})
            if not isinstance(servers, dict) or len(servers) > 256:
                raise LabError('config_invalid', 'host server names have unsupported shape')
            names.update(servers)
    if any(not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', name) for name in names):
        raise LabError('config_invalid', 'host server name cannot be isolated with a fixed process flag')
    return {'mcp_servers.' + name + '.enabled': 'false' for name in sorted(names) if name != NAME}


def project(response):
    """Project config/read in memory before any RPC original can retain other configuration."""
    folder = ROOT / '.codex'
    def is_project(name):
        return (isinstance(name, dict) and name.get('type') == 'project'
                and isinstance(name.get('dotCodexFolder'), str)
                and Path(name['dotCodexFolder']).absolute() == folder.absolute())
    layers = []
    for layer in response.get('layers') or []:
        if is_project(layer.get('name')):
            layers.append({'name': {'type': 'project', 'dotCodexFolder': str(folder)},
                'disabled': layer.get('disabledReason') is not None,
                'entryMatches': layer.get('config', {}).get('mcp_servers', {}).get(NAME) == ENTRY,
                'versionHash': digest(canonical(layer.get('version')))})
    origins = []
    for key, origin in response.get('origins', {}).items():
        if key == 'mcp_servers' or key == 'mcp_servers.' + NAME or key.startswith('mcp_servers.' + NAME + '.'):
            field = key.removeprefix('mcp_servers.' + NAME + '.').split('.')[0].split('[')[0]
            origins.append({'targetField': key if key in {'mcp_servers', 'mcp_servers.' + NAME} else
                ('mcp_servers.' + NAME + '.' + field if field in ENTRY else None),
                'projectOrigin': is_project(origin.get('name')),
                'versionHash': digest(canonical(origin.get('version')))})
    servers = response.get('config', {}).get('mcp_servers')
    effective = servers.get(NAME) if isinstance(servers, dict) else None
    effective_matches = effective == ENTRY or effective == ENTRY | {'environment_id': 'local'}
    difference = {'targetPresent': isinstance(effective, dict), 'registeredDefaultsOnly': effective_matches}
    if isinstance(effective, dict):
        difference['fields'] = [{'field': key, 'present': key in effective,
            'actualType': type(effective.get(key)).__name__, 'matches': effective.get(key) == value}
            for key, value in ENTRY.items()]
        difference['localEnvironmentDefault'] = effective.get('environment_id') == 'local'
        difference['unknownFieldCount'] = len(effective.keys() - (ENTRY.keys() | {'environment_id'}))
    return {'projectLayers': layers, 'targetOrigins': origins,
        'effectiveEntryMatches': effective_matches, 'effectiveEntryDiagnostic': difference,
        'foreignEnabledCount': (sum(value.get('enabled', True) is not False for key, value in servers.items() if key != NAME)
            if isinstance(servers, dict) and all(isinstance(value, dict) for value in servers.values()) else None),
        'modernMcpFeature': response.get('config', {}).get('features', {}).get('mcp_2026_07_28'),
        'projectionVersion': 'host-project-origin-1', 'otherConfigurationRetained': False}


def require_project(proof) -> None:
    fields = {item['targetField'] for item in proof['targetOrigins']}
    complete_origin = (bool(fields & {'mcp_servers', 'mcp_servers.' + NAME}) or
                       {'mcp_servers.' + NAME + '.' + key for key in ENTRY} <= fields)
    if (len(proof['projectLayers']) != 1 or proof['projectLayers'][0]['disabled'] or
            not proof['projectLayers'][0]['entryMatches'] or not proof['effectiveEntryMatches'] or
            proof['foreignEnabledCount'] != 0 or not proof['targetOrigins'] or
            not complete_origin or not all(item['projectOrigin'] and
                item['versionHash'] == proof['projectLayers'][0]['versionHash'] for item in proof['targetOrigins'])):
        raise LabError('host_incompatible', 'native config/read did not establish the enabled project MCP origin')
