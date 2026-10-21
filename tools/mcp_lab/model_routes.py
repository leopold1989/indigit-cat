"""Route receipts require the registered original gateway collector, never caller JSON."""
from dataclasses import dataclass

from .errors import LabError
from .json_types import JsonObject


@dataclass(frozen=True, slots=True)
class RouteReceipt:
    receipt_id: str
    call_id: str
    cli_exe_hash: str
    cli_version: str
    provider_id: str
    configured_model: str
    selected_model: str | None
    returned_model: str | None
    family: str
    requested_effort: str
    effective_effort: str | None
    provider_request_ids: tuple[str, ...]
    runtime_event_artifact_hash: str
    provider_receipt_hash: str | None
    tool_inventory_hash: str | None
    effective_config_hash: str
    verified_at: str
    verifier_version: str


def verify_route(observation, *, events=None) -> RouteReceipt:
    from .live_receipt import RouteCollector
    if not isinstance(observation, RouteCollector) or events is None:
        raise LabError('identity_unknown', 'caller JSON, body and fixture cannot establish a registered live route')
    return observation.receipt(events)
