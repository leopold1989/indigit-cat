"""Candidate exec isolation configuration; flags alone never prove zero tools."""
import json
import os
from pathlib import Path

from .errors import LabError
from .files import sha256
from .json_types import JsonObject


def fixed_cli() -> tuple[Path, JsonObject]:
    identity = json.loads((Path(__file__).parent / 'codex-cli.json').read_bytes())
    path = Path(os.environ['LOCALAPPDATA']) / identity['localAppDataRelativePath']
    if not path.is_file():
        raise LabError('dependency_missing', 'fixed CLI executable missing; explicit re-registration required')
    if sha256(path) != identity['sha256']:
        raise LabError('identity_mismatch', 'fixed CLI executable hash changed')
    return path, identity


def role_directory(campaign_id: str, call_id: str) -> Path:
    from uuid import UUID
    if any(str(UUID(value)) != value for value in (campaign_id, call_id)):
        raise LabError('config_invalid', 'role directory requires canonical UUID identities')
    path = Path(os.environ['LOCALAPPDATA']) / 'VehicleMcpLab' / campaign_id / call_id
    repo = Path(__file__).resolve().parents[2]
    if repo == path.resolve() or repo in path.resolve().parents:
        raise LabError('isolation_failed', 'role directory is inside repository')
    return path


def generation_environment() -> dict[str, str]:
    """Keep OS essentials only; CODEX_HOME location is retained, never auth bytes."""
    allowed = {'SYSTEMROOT', 'WINDIR', 'SYSTEMDRIVE', 'COMSPEC', 'PATH', 'PATHEXT', 'TEMP', 'TMP',
               'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'HOMEDRIVE', 'HOMEPATH', 'CODEX_HOME',
               'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMDATA', 'NUMBER_OF_PROCESSORS', 'OS'}
    return {key: value for key, value in os.environ.items() if key.upper() in allowed}


def exec_argv(cli: Path, model: str, directory: Path, schema: Path, response: Path,
              *, loopback_port: int) -> list[str]:
    """Diagnostic-only provider override; never used as a live provider route."""
    from .current_routes import is_retired
    if not isinstance(model, str) or not model.strip() or is_retired(model):
        raise LabError('isolation_failed', 'missing or retired model rejected before diagnostic launch')
    if type(loopback_port) is not int or not 1 <= loopback_port <= 65535:
        raise LabError('config_invalid', 'invalid loopback port')
    if not directory.is_absolute() or schema.parent != directory or response.parent != directory:
        raise LabError('isolation_failed', 'schema and response must be inside role directory')
    overrides = ['model_reasoning_effort="high"', 'features.shell_tool=false', 'features.apps=false',
                 'features.multi_agent=false', 'features.plugins=false', 'features.unbounded_connection_retries=false',
                 'features.mcp_2026_07_28=false', 'web_search="disabled"', 'mcp_servers={}',
                 'model_provider="lab_loopback"', 'model_providers.lab_loopback.name="Offline loopback diagnostic"',
                 f'model_providers.lab_loopback.base_url="http://127.0.0.1:{loopback_port}/v1"',
                 'model_providers.lab_loopback.wire_api="responses"',
                 'model_providers.lab_loopback.requires_openai_auth=false',
                 'model_providers.lab_loopback.request_max_retries=0',
                 'model_providers.lab_loopback.stream_max_retries=0',
                 'model_providers.lab_loopback.stream_idle_timeout_ms=5000']
    argv = [str(cli), 'exec', '--strict-config', '--ignore-user-config', '--ignore-rules',
            '--model', model, '--sandbox', 'read-only', '--ephemeral', '--skip-git-repo-check',
            '--json', '--output-schema', str(schema), '--output-last-message', str(response), '-C', str(directory)]
    for override in overrides:
        argv += ['-c', override]
    return argv + ['-']


def inspect_request(request: JsonObject) -> JsonObject:
    tools = request.get('tools')
    reasoning = request.get('reasoning')
    def leaves(value):
        if not isinstance(value, list):
            return None
        count = 0
        for tool in value:
            if not isinstance(tool, dict):
                return None
            if tool.get('type') == 'namespace':
                nested = leaves(tool.get('tools'))
                if nested is None:
                    return None
                count += nested
            elif tool.get('type') in {'function', 'custom', 'web_search', 'web_search_preview', 'file_search',
                                      'code_interpreter', 'computer', 'computer_use_preview', 'image_generation', 'mcp', 'tool_search'}:
                count += 1
            else:
                return None
        return count

    root_count = leaves(tools) if 'tools' in request else 0
    inputs = request.get('input')
    nested_count = 0 if isinstance(inputs, list) else None
    for item in inputs if isinstance(inputs, list) else []:
        if not isinstance(item, dict):
            nested_count = None
            break
        if item.get('type') == 'additional_tools':
            count = leaves(item.get('tools'))
            if count is None:
                nested_count = None
                break
            nested_count += count
        elif item.get('type') not in {None, 'message', 'function_call', 'function_call_output', 'custom_tool_call', 'custom_tool_call_output'}:
            nested_count = None
            break
    total = None if root_count is None or nested_count is None else root_count + nested_count
    return {'source': 'loopback-wire', 'scope': 'diagnostic-only; not live route identity',
            'configuredModel': request.get('model'), 'requestedReasoning': reasoning,
            'tools': tools, 'toolsFieldPresent': 'tools' in request, 'rootToolCount': root_count,
            'nestedToolCount': nested_count, 'toolCount': total,
            'toolInventoryScope': 'root tools and input additional_tools namespace leaves; unknown variants stay unknown',
            'isolationStatus': 'candidate_empty' if total == 0 else 'isolation_failed',
            'returnedModel': None, 'effectiveEffort': None, 'family': 'unknown'}
