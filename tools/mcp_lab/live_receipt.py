from dataclasses import asdict
from pathlib import Path
from collections.abc import Callable

from .contracts import canonical
from .current_routes import family as route_family, provider as route_provider
from .errors import LabError
from .files import seal, sha256
from .guard_catalog import CatalogPolicy, verify
from .guard_forward import reflected
from .guard_wire import digest, private_reflected
from .json_types import JsonObject
from .live_gateway import GatewayRegistration
from .live_meter import AppendWitness, physical_spend, validate
from .model_isolation import fixed_cli
from .model_routes import RouteReceipt
from .store_types import uid, utc


class RouteCollector:
    def __init__(self, *, call_id: str, role: str, gateway: GatewayRegistration,
                 policy: CatalogPolicy, directory: Path, config_hash: str, check: Callable[[], None]):
        gateway.check()
        verify(policy)
        self.call_id, self.role, self.gateway, self.policy = call_id, role, gateway, policy
        self.directory, self.config_hash, self.check = directory, config_hash, check
        self.witness = AppendWitness.capture(gateway.usage_path)
        self.scope: JsonObject | None = None
        self.row_hash: str | None = None
        self.outbound: JsonObject | None = None
        seal(directory / 'canonical-append-witness.json', canonical(asdict(self.witness) | {'path': str(self.witness.path)}))

    def reconcile(self, private: tuple[bytes, ...], observations: JsonObject) -> JsonObject:
        self.gateway.check()
        request_id = observations.get('gatewayRequestId')
        if not isinstance(request_id, str):
            raise LabError('billing_unknown', 'no response identifier; physical send outcome unknown')
        path = self.directory / 'canonical-usage.jsonl'
        if path.exists():
            from .guard_wire import strict
            original = path.read_bytes()
            row = strict(original)
        else:
            original, row = self.witness.collect(request_id, self.check)
            if reflected(original, private) or private_reflected(row, private):
                raise LabError('isolation_failed', 'secret_reflection')
            seal(path, original)
        observations['canonicalUsageSha256'] = digest(original)
        physical = physical_spend(row)
        observations.update(cloudPhysicalSends=physical['physicalSends'], canonicalSpend=physical['spend'],
            cloudUnknownReason=None if physical['unresolved'] == 0 else 'canonical unresolved physical sends')
        return validate(row, role=self.role, selected_model=self.gateway.selected_model(self.role))

    def accept(self, raw: bytes, private: tuple[bytes, ...], observations: JsonObject) -> None:
        self.check()
        self.gateway.check()
        verify(self.policy)
        request_id = observations.get('gatewayRequestId')
        if not isinstance(request_id, str) or observations.get('firstHopDispatches') != 1:
            raise LabError('billing_unknown', 'no sole registered response header for canonical linkage')
        original, row = self.witness.collect(request_id, self.check)
        if reflected(original, private) or private_reflected(row, private):
            raise LabError('isolation_failed', 'secret_reflection')
        seal(self.directory / 'canonical-usage.jsonl', original)
        self.row_hash = digest(original)
        physical = physical_spend(row)
        observations.update(canonicalUsageSha256=self.row_hash, cloudPhysicalSends=physical['physicalSends'],
            canonicalSpend=physical['spend'], cloudUnknownReason=None if physical['unresolved'] == 0 else 'canonical unresolved physical sends')
        scope = validate(row, role=self.role, selected_model=self.gateway.selected_model(self.role))
        self.gateway.check()
        verify(self.policy)
        self.outbound = observations['outbound']
        self.scope = scope
        seal(self.directory / 'canonical-route.json', canonical(scope | {'callId': self.call_id,
            'canonicalRowSha256': self.row_hash, 'gateway': self.gateway.projection(),
            'catalogPolicyHashes': list(self.policy.hashes), 'effectiveConfigHash': self.config_hash,
            'providerBodySha256': digest(raw), 'outbound': self.outbound}))
        observations.update(cloudPhysicalSends=scope['physicalSends'], cloudUnknownReason=None,
            canonicalUsageSha256=self.row_hash, canonicalRouteSha256=sha256(self.directory / 'canonical-route.json'))

    def receipt(self, events: Path) -> RouteReceipt:
        if self.scope is None or self.outbound is None or self.row_hash is None:
            raise LabError('identity_unknown', 'registered route collector has no accepted response')
        _, fixed = fixed_cli()
        scope = self.scope
        return RouteReceipt(uid(), self.call_id, fixed['sha256'], fixed['versionOutput'], route_provider(self.role),
            self.outbound['model'], scope['selectedModel'], scope['returnedModel'],
            route_family(self.role), 'high', scope['effectiveEffort'],
            (scope['requestId'],), sha256(events), self.row_hash,
            digest(canonical({'root': [], 'nested': [], 'total': 0})), self.config_hash, utc(),
            'registered-original-gateway-canonical-1')
