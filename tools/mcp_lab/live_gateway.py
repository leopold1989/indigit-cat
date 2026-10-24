import json
import os
import tomllib
import re
import socket
from dataclasses import dataclass
from pathlib import Path

from .errors import LabError
from .current_routes import ROLES, provider as role_provider, selected_model
from .files import sha256
from .guard_identity import listener, tcp_rows
from .json_types import JsonObject


BUN_SHA256 = '15277c59ccd6c6c20f8dc9716c2b59c1776320d606b6a8658f70be8799519ca4'


def route_projection() -> JsonObject:
    config = json.loads((Path.home() / '.opencodex/config.json').read_bytes())
    providers = config['providers']
    result = {}
    for name in ('opencode-go', 'deepseek'):
        provider = providers[name]
        result[name] = {key: provider.get(key) for key in ('adapter', 'authMode', 'baseUrl', 'responsesPath')}
    del providers, config
    expected = {'opencode-go': {'adapter': 'openai-chat', 'authMode': 'key',
        'baseUrl': 'https://opencode.ai/zen/go/v1', 'responsesPath': None},
        'deepseek': {'adapter': 'openai-responses', 'authMode': 'key', 'baseUrl': 'https://api.deepseek.com',
        'responsesPath': '/responses'}}
    if result != expected:
        raise LabError('identity_mismatch', 'registered non-secret gateway route changed')
    return result


@dataclass(frozen=True, slots=True)
class GatewayRegistration:
    identity: JsonObject
    package_root: Path
    source_hashes: tuple[tuple[str, str], ...]
    usage_path: Path
    routes: JsonObject

    @classmethod
    def capture(cls) -> 'GatewayRegistration':
        codex_root = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex')))
        config = tomllib.loads((codex_root / 'config.toml').read_text(encoding='utf-8'))
        base_url, provider = config.get('openai_base_url'), config.get('model_provider')
        del config
        if base_url != 'http://127.0.0.1:10100/v1' or provider not in (None, 'openai'):
            raise LabError('identity_mismatch', 'original provider or first-hop registration changed')
        identity = listener(10100)
        if identity['executableHash'] != BUN_SHA256:
            raise LabError('identity_mismatch', 'original gateway runtime hash differs')
        root = Path(os.environ['APPDATA']) / 'npm/node_modules/@bitkyc08/opencodex'
        package = json.loads((root / 'package.json').read_bytes())
        if (package.get('name'), package.get('version')) != ('@bitkyc08/opencodex', '2.88.0'):
            raise LabError('identity_mismatch', 'original gateway package differs')
        names = ('package.json', 'src/cli/index.ts', 'src/config/paths.ts', 'src/usage/log.ts',
                 'src/server/request-log.ts', 'src/server/index/startup-warnings.ts',
                 'src/server/index/serve-options.ts', 'src/server/relay.ts',
                 'src/lib/request-execution-budget.ts', 'src/lib/upstream-retry.ts',
                 'src/server/inference/context.ts', 'src/server/responses/core.ts',
                 'src/server/responses/request-spend.ts', 'src/server/responses/request-send-budget.ts',
                 'src/server/responses/request-transport.ts', 'src/server/responses/core-normalize.ts',
                 'src/server/responses/request-prepare.ts', 'src/server/safe-response-headers.ts',
                 'src/server/responses/codex-ws-metadata.ts', 'src/server/responses/codex-ws-exchange.ts')
        hashes = tuple((name, sha256(root / name)) for name in names)
        return cls(identity, root, hashes, Path.home() / '.opencodex/usage.jsonl', route_projection())

    def check(self) -> None:
        actual = listener(10100)
        if any(actual[key] != self.identity[key] for key in ('pid', 'creationFileTime', 'executableHash')):
            raise LabError('identity_mismatch', 'original gateway listener changed')
        if any(sha256(self.package_root / name) != digest for name, digest in self.source_hashes):
            raise LabError('identity_mismatch', 'original gateway source registration changed')
        if route_projection() != self.routes:
            raise LabError('identity_mismatch', 'original gateway route registration changed')

    def selected_model(self, role: str) -> str:
        if role not in ROLES:
            raise LabError('identity_unknown', 'unregistered live role')
        return selected_model(role)

    def projection(self) -> JsonObject:
        # The CLI's first hop is the registered local gateway on the openai
        # compatible interface.  That is not the identity of the model that
        # finally answers: each role has its own upstream provider, and the
        # two must never be conflated in a receipt or a projection.
        return {'firstHopProviderId': 'openai', 'firstHop': 'http://127.0.0.1:10100/v1',
                'roleProviders': {role: role_provider(role) for role in ROLES},
                'listener': self.identity, 'packageRoot': str(self.package_root),
                'sourceHashes': dict(self.source_hashes), 'canonicalUsagePath': str(self.usage_path),
                'canonicalUsageContentsRead': False, 'gatewayOwnedByTask': False, 'routes': self.routes}


@dataclass(frozen=True, slots=True)
class OriginalTarget:
    registration: GatewayRegistration
    port: int = 10100

    def check(self) -> None:
        if self.port != 10100:
            raise LabError('identity_mismatch', 'original target port changed')
        self.registration.check()

    def verify_connection(self, connection: socket.socket) -> None:
        remote, local = connection.getpeername(), connection.getsockname()
        matches = [row for row in tcp_rows() if row[:4] == (remote[0], remote[1], local[0], local[1]) and row[5] == 5]
        if len(matches) != 1 or matches[0][4] != self.registration.identity['pid']:
            raise LabError('identity_mismatch', 'original accepted socket owner differs from registered listener')
        self.check()

    def response_headers(self, response, observations: JsonObject) -> None:
        values = [value for key, value in response.headers if key == b'x-opencodex-request-id']
        if len(values) != 1 or re.fullmatch(rb'ocx-[0-9a-f]{32}', values[0]) is None:
            raise LabError('billing_unknown', 'original response request identifier unavailable')
        observations['gatewayRequestId'] = values[0].decode('ascii')
