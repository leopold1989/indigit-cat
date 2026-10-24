import json
import os
import socket
import time
import tomllib
from pathlib import Path

import h11

from .contracts import canonical
from .current_routes import CURRENT_ROUTES, ROLES
from .errors import LabError
from .files import seal, sha256
from .guard_http import deadline_check, receive, send
from .guard_identity import listener
from .guard_capture import CaptureSpec, capture
from .model_isolation import fixed_cli, generation_environment


def observe(directory: Path) -> None:
    codex_root = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex')))
    config = tomllib.loads((codex_root / 'config.toml').read_text(encoding='utf-8'))
    projection = {key: config.get(key) for key in ('openai_base_url', 'model', 'model_provider')}
    del config
    if projection['openai_base_url'] != 'http://127.0.0.1:10100/v1':
        raise LabError('identity_mismatch', 'original first hop changed; no request made')
    before = listener(10100)
    deadline = time.monotonic() + 5
    with socket.create_connection(('127.0.0.1', 10100), timeout=1) as connection:
        connection.settimeout(.1)
        protocol = h11.Connection(h11.CLIENT, max_incomplete_event_size=32768)
        send(connection, protocol, h11.Request(method=b'GET', target=b'/healthz',
            headers=[(b'host', b'127.0.0.1:10100'), (b'connection', b'close')]))
        send(connection, protocol, h11.EndOfMessage())
        response = receive(connection, protocol, lambda: deadline_check(deadline), eof_required=True)
    after = listener(10100)
    if before != after or response.start.status_code != 200:
        raise LabError('identity_mismatch', 'original health listener changed or health failed')
    health = json.loads(response.body)
    health_projection = {key: health.get(key) for key in ('ok', 'service', 'version', 'pid')}
    package_root = Path(os.environ['APPDATA']) / 'npm/node_modules/@bitkyc08/opencodex'
    package = json.loads((package_root / 'package.json').read_bytes())
    script = package_root / 'src/cli/index.ts'
    cli, fixed = fixed_cli()
    result = capture(CaptureSpec((str(cli), 'login', 'status'), directory, 'login-status', 15))
    raw = (result.stdout + result.stderr).decode('utf-8', errors='replace').lower()
    login = {'exitCode': result.receipt.get('nativeExitCode'), 'chatgpt': 'chatgpt' in raw,
             'apiKey': 'api key' in raw or 'api_key' in raw, 'rawOutputRetained': False,
             'processIdentity': result.receipt, 'exitConfirmed': result.receipt['rootExitConfirmed']}
    if not result.receipt['complete']:
        raise LabError('deadline_exceeded', 'original login metadata capture failed')
    del raw, result
    result = capture(CaptureSpec((before['executable'], '--version'), directory, 'bun-version', 10))
    if not result.receipt['complete']:
        raise LabError('deadline_exceeded', 'original gateway runtime metadata capture failed')
    bun = {'exitCode': result.receipt.get('nativeExitCode'), 'version': result.stdout.decode('ascii', errors='strict').strip(),
           'processIdentity': result.receipt, 'exitConfirmed': result.receipt['rootExitConfirmed']}
    catalog_path = codex_root / 'models.json'
    catalog = json.loads(catalog_path.read_bytes())
    models = catalog.get('models', []) if isinstance(catalog, dict) else catalog
    targets = {CURRENT_ROUTES[role]['slug'] for role in ROLES}
    selected = [{key: item.get(key) for key in ('slug', 'tool_mode', 'experimental_supported_tools', 'default_reasoning_level')}
                for item in models if item.get('slug') in targets]
    seal(directory / 'original-metadata.json', canonical({'configuration': projection, 'listenerBefore': before,
        'listenerAfter': after, 'health': health_projection, 'healthStatus': 200, 'healthRequest': 'GET /healthz; no auth',
        'package': {key: package.get(key) for key in ('name', 'version', 'license')}, 'scriptSha256': sha256(script),
        'bun': bun, 'fixedCliSha256': fixed['sha256'], 'login': login,
        'catalogSha256': sha256(catalog_path), 'catalogCount': len(models), 'catalogTargets': selected,
        'generationDispatches': 0, 'sharedConfigChanged': False, 'gatewayRestarted': False,
        'originalAuthCompatibility': 'unproven: login and health do not bind exec broker/catalog/workspace forwarding',
        'liveRouteIdentity': 'not_run', 'usageRead': False}))
