import json
import re
from pathlib import Path

from .errors import LabError
from .guard_catalog import SLUGS, apply
from .model_isolation import fixed_cli, generation_environment


def environment() -> dict[str, str]:
    selected = generation_environment()
    selected['NO_PROXY'] = '127.0.0.1,localhost,::1'
    return selected


def arguments(role: str, directory: Path, base_url: str) -> list[str]:
    from .current_routes import require_live_routes
    require_live_routes()
    if role not in SLUGS or not directory.is_absolute():
        raise LabError('config_invalid', 'native launch role or directory invalid')
    if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/[0-9a-f]{64}/v1', base_url):
        raise LabError('isolation_failed', 'native launch requires private exact loopback guard')
    cli, _ = fixed_cli()
    argv = [str(cli), 'exec', '--strict-config', '--ignore-user-config', '--ignore-rules',
        '--model', SLUGS[role], '--sandbox', 'read-only', '--ephemeral', '--skip-git-repo-check',
        '--json', '--output-schema', str(directory / 'schema.json'),
        '--output-last-message', str(directory / 'response.txt'), '-C', str(directory)]
    values = {'model_provider': '"openai"', 'openai_base_url': json.dumps(base_url),
        'model_reasoning_effort': '"high"', 'features.shell_tool': 'false', 'features.apps': 'false',
        'features.multi_agent': 'false', 'features.plugins': 'false',
        'features.unbounded_connection_retries': 'false', 'features.mcp_2026_07_28': 'false',
        'features.enable_request_compression': 'false', 'features.code_mode_host': 'false',
        'web_search': '"disabled"', 'mcp_servers': '{}'}
    for key, value in values.items():
        argv += ['-c', key + '=' + value]
    return apply(argv + ['-'], directory / 'catalog-policy/catalog.effective.json')
